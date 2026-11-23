"""4.3 keeper skills (tools/gkskill.py, MC 22/11): gk_rated / gk_seed alone in Unicorn against the Python references,
the seed's twins, the one-function rule and the editor's custom-team case.

- gk_rated: ZF = 1 exactly when the 7 skill values (bytes 28..31 & 07 77 77 77) are zero, over every value pattern
  with random key bits and byte 28's high nibble;
- gk_seed: for every price 0..49 x unrated / rated: the record = the reference's; the seeded sum is within 3 of the
  price and every seeded value = the game's price path (price + 3) / 7 (so a seeded keeper plays as by price: the
  row equality itself is the engine's twin); a rated keeper is untouched; key bits / byte 28's high nibble kept;
- one function: `gk_rated:` is defined in gkskill.py only (the engine and the editor link that one);
- custom team: a rated and an unrated keeper side by side; editing the unrated one's price keeps him unrated, a skill
  edit rates (seeds) him, the rated one's price edit keeps his skills."""
import os
import random
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
import gkskill  # noqa: E402
import stars  # noqa: E402
from test_stars import M, rec_of  # noqa: E402


def zf(m, rec):
    from unicorn.x86_const import UC_X86_REG_EFLAGS
    m.call('gk_rated', rec=rec)
    return bool(m.uc.reg_read(UC_X86_REG_EFLAGS) & 0x40)


def rated_check(m):
    rng = random.Random(4361)
    bad = n = 0
    for _ in range(3000):
        r = bytearray(rng.randrange(256) for _ in range(38))
        if rng.random() < 0.5:                          # (half of them: values all zero, the other bits random)
            for i, msk in enumerate(gkskill.MASK):
                r[28 + i] &= ~msk & 0xff
        n += 1
        bad += zf(m, r) == gkskill.rated(r)
    return n, bad


def seed_check(m):
    bad, errs, n = 0, [], 0
    for price in range(50):
        for nibs in ([0] * 7, [8] * 7, [0, 0, 0, 1, 0, 0, 0], [3, 8, 7, 0, 9, 1, 0]):
            r0 = rec_of(0, nibs, price, unused=6)
            _, got = m.call('gk_seed', rec=r0)
            want = gkskill.seed(r0)
            n += 1
            if got != want:
                bad += 1
                errs.append((price, nibs, list(got[28:33]), list(want[28:33])))
            if not gkskill.rated(r0):
                v = [stars.nib_get(got, j) & 7 for j in range(7)]
                if abs(sum(v) - price) > 3 or set(v) != {min(7, (price + 3) // 7)} or got[28] >> 4 != 6 \
                        or [stars.nib_get(got, j) & 8 for j in range(7)] != [x & 8 for x in nibs]:
                    bad += 1
                    errs.append(('twin', price, nibs, v))
            elif got != r0:
                bad += 1
                errs.append(('rated touched', price, nibs))
    return n, bad, errs[:2]


def test_gk_rated_matches_reference():
    n, bad = rated_check(M())
    return not bad, f'{n} records, {bad} wrong'


def test_gk_seed_matches_reference():
    n, bad, first = seed_check(M())
    return not bad, f'{n} records (prices 0..49): seeded sum within 3 of the price, value = (price + 3) / 7, rated ' \
                    f'untouched; {bad} wrong' + (f'; first {first}' if first else '')


def test_gkskill_red_twins():
    """R4: mutants of gk_rated / gk_seed must be caught"""
    out, ok = [], True
    for a, b, why, chk in (('77777707h', '77777777h', "byte 28's high nibble counted", 'r'),
                           ('77777707h', '0FFFFFF0Fh', 'key bits counted', 'r'),
                           ('    add eax, 3\n', '', 'seed = price / 7', 's'),
                           ('    jnz .x\n', '', 'rated keeper re-seeded', 's')):
        src = gkskill.RATED_ASM + gkskill.SEED_ASM
        assert src.count(a) == 1, a
        mut = src.replace(a, b)
        rsrc, ssrc = mut.split('gk_seed:')
        gkr, gks = gkskill.RATED_ASM, gkskill.SEED_ASM
        try:
            gkskill.RATED_ASM, gkskill.SEED_ASM = rsrc, 'gk_seed:' + ssrc
            m = M()
        finally:
            gkskill.RATED_ASM, gkskill.SEED_ASM = gkr, gks
        bad = rated_check(m)[1] if chk == 'r' else seed_check(m)[1]
        ok = ok and bad > 0
        out.append(f'{why}: {bad} wrong')
    return ok, '; '.join(out)


def test_gk_rated_one_function():
    """MC 22/11: the editor and the match use the same per-keeper test - `gk_rated:` defined once, in gkskill.py"""
    hits = []
    for f in sorted(os.listdir(TOOLS)):
        if f.endswith('.py'):
            t = open(os.path.join(TOOLS, f)).read()
            hits += [f] * len(re.findall(r'^\s*gk_rated:', t, re.M))
    return hits == ['gkskill.py'], f'gk_rated: defined in {hits}'


def test_gk_custom_team_rated_and_unrated():
    m = M()
    errs = []
    a = rec_of(0, [0] * 7, 30)                          # unrated: plays by price
    b = rec_of(0, [5, 4, 3, 6, 5, 7, 6], 30)            # rated: plays by his row
    _, a1 = m.call('st_edit', ecx=-1 & 0xffffffff, edx=1, rec=a)
    if gkskill.rated(a1) or a1[32] != 31:
        errs.append(f'unrated price edit: {list(a1[28:33])}')
    _, a2 = m.call('st_edit', ecx=5, edx=1, rec=a)
    want = [4, 4, 4, 4, 4, 5, 4]                        # seed (30 + 3) / 7 = 4, then skill 5 +1; price kept
    if [stars.nib_get(a2, j) & 7 for j in range(7)] != want or a2[32] != 30:
        errs.append(f'unrated skill edit: {[stars.nib_get(a2, j) for j in range(7)]} price {a2[32]}')
    _, b1 = m.call('st_edit', ecx=-1 & 0xffffffff, edx=-1, rec=b)
    if b1[28:32] != b[28:32] or b1[32] != 29:
        errs.append(f'rated price edit: {list(b1[28:33])}')
    return not errs, '; '.join(errs) or 'unrated: price edit keeps him unrated, a skill edit seeds 4s; rated: price ' \
                                        'edit keeps his skills'
