"""4.3 STARS editor (tools/stars.py): the obj4 routines alone in Unicorn (assembled at their band's org, every object
base 0 = flat), against the module's Python reference.

- st_rescale over every position x a spread of skill sets x every target 0..49: the record = the reference's (sums
  exact = price, each skill <= 7, key bits and the unused nibble kept, keeper: the price only, all-zero skills: the
  position's profile + its 2 keys when it has none);
- st_level = (avgTeamValues[price] - 1) >> 3 for every price; the levels' floors land on their level;
- st_step up / down walks the 10 levels and clamps at both ends;
- st_edit (panel B) for every position x skill set x skill x +-1: the record = the reference's (value 0..7 clamped,
  key bit kept, price = the sum; keeper: price +-1 in 0..49, skills untouched); red twins for it."""
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import gkskill  # noqa: E402
import stars  # noqa: E402
import swreg  # noqa: E402

ORG = swreg.STARS_AT
REC = 0x80000
STACK = 0x90000


class M:
    def __init__(self, asm=None):
        import nasmcave
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        src = f'%define NLEV {stars.NLEV}\n' + (asm or stars.ASM) + stars.data_asm() + gkskill.SEED_ASM + gkskill.RATED_ASM + 'st_halt: hlt\n'
        self.code, _, _ = nasmcave.assemble_obj(src, ORG, {}, 4)
        self.lab = nasmcave.labels(src, ORG, {})
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0, 0x100000)
        self.uc.mem_write(ORG, self.code)

    def call(self, name, eax=0, edx=0, rec=None, ecx=0):
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_ESP
        if rec is not None:
            self.uc.mem_write(REC, bytes(rec))
        sp = STACK - 4
        self.uc.mem_write(sp, struct.pack('<I', self.lab['st_halt']))
        self.uc.reg_write(UC_X86_REG_ESP, sp)
        self.uc.reg_write(UC_X86_REG_EAX, eax)
        self.uc.reg_write(UC_X86_REG_EDX, edx & 0xffffffff)
        self.uc.reg_write(UC_X86_REG_ECX, ecx)
        self.uc.reg_write(UC_X86_REG_ESI, REC)
        self.uc.emu_start(self.lab[name], self.lab['st_halt'], count=200000)
        return self.uc.reg_read(UC_X86_REG_EAX), bytearray(self.uc.mem_read(REC, 38))


def rec_of(pos, nibs, price, unused=0):
    r = bytearray(38)
    r[3:8] = b'TEST\0'
    r[26] = pos << 5 | 0x08
    r[28] = unused << 4
    for j, v in enumerate(nibs):
        stars.nib_put(r, j, v)
    r[32] = price
    return r


def cases():
    rng = random.Random(1943)
    sets = [[0] * 7, [7] * 7, [1, 0, 0, 0, 0, 0, 0], [7, 0, 0, 0, 0, 0, 0], [3, 2, 7, 7, 1, 1, 2], [8, 0, 0, 0, 0, 8, 0]]
    sets += [[rng.randrange(8) | (8 if rng.random() < 0.3 else 0) for _ in range(7)] for _ in range(14)]
    for pos in range(8):
        for nibs in sets:
            yield pos, nibs


def rescale_check(m):
    n = bad = 0
    first = None
    for pos, nibs in cases():
        for t in list(range(50)) + [60]:
            r0 = rec_of(pos, nibs, sum(x & 7 for x in nibs), unused=5)
            want = stars.rescale(r0, t)
            _, got = m.call('st_rescale', eax=t, rec=r0)
            n += 1
            v = [stars.nib_get(got, j) for j in range(7)]
            tt = min(t, 49)
            ok = got == want and got[32] == tt and (got[28] >> 4) == 5 and got[:26] == r0[:26] \
                and got[33:] == r0[33:] and (pos == 0 and got[28:32] == r0[28:32] or
                                             pos and sum(x & 7 for x in v) == tt and max(x & 7 for x in v) <= 7)
            if pos and any(nibs):                        # (real key bits are kept, also on all-zero skills)
                ok = ok and [x & 8 for x in v] == [x & 8 for x in nibs]
            if not ok:
                bad += 1
                first = first or (pos, nibs, t, list(want[28:33]), list(got[28:33]))
    return n, bad, first


MUTANTS = (('jg .take', 'jl .take', 'largest remainder reversed'), ('    jbe .c7\n', '    jmp .c7\n', 'no cap at 7'),
           ('    or edi, ebp\n', '', 'key bits ignored (profile keys over real ones)'))


def test_stars_rescale_matches_reference():
    n, bad, first = rescale_check(M())
    return not bad, f'{n} records, {bad} wrong' + (f'; first {first}' if first else '')


def test_stars_rescale_red_twins():
    """R4: each mutant of st_rescale must be caught (records differ from the reference)"""
    out, ok = [], True
    for a, b, why in MUTANTS:
        assert stars.ASM.count(a) == 1, a
        _, bad, _ = rescale_check(M(stars.ASM.replace(a, b)))
        ok = ok and bad > 0
        out.append(f'{why}: {bad} wrong')
    return ok, '; '.join(out)


def test_stars_levels_and_steps():
    m = M()
    errs = []
    for price in range(50):
        lv, _ = m.call('st_level', eax=price)
        if lv != (stars.AVG[price] - 1) >> 3:
            errs.append(f'price {price}: level {lv}')
    for k, f in enumerate(stars.FLOOR):
        if stars.level(f) != k:
            errs.append(f'floor {f} not on level {k}')
    r = rec_of(6, [3, 1, 1, 4, 1, 1, 1], 12)
    seen = []
    for d in [1] * 11 + [-1] * 11:
        _, r = m.call('st_step', edx=d, rec=r)
        seen.append(r[32])
    want = list(stars.FLOOR[4:]) + [47] * 5 + list(reversed(stars.FLOOR[:9])) + [0] * 2
    if seen != want:
        errs.append(f'steps {seen} want {want}')
    k = rec_of(0, [0] * 7, 33)
    _, k2 = m.call('st_step', edx=1, rec=k)
    if k2[32] != 34 or k2[28:32] != k[28:32]:
        errs.append(f'keeper step: {list(k2[28:33])}')
    for nibs in ([3, 0, 7, 1, 0, 2, 9], [7] * 7, [1, 0, 0, 0, 0, 0, 0]):    # (4.3) a rated keeper: values +-1, price kept
        for d in (1, -1):
            k = rec_of(0, nibs, 20, unused=5)
            _, k2 = m.call('st_step', edx=d, rec=k)
            if k2 != stars.step(k, d) or k2[32] != 20:
                errs.append(f'rated keeper {nibs} {d:+}: {list(k2[28:33])} want {list(stars.step(k, d)[28:33])}')
    return not errs, '; '.join(errs) or (f'50 prices, 10 floors, {len(seen)} steps, unrated keeper price only, '
                                         'rated keeper values +-1 price kept')


def edit_check(m):
    n = bad = 0
    first = None
    for pos, nibs in cases():
        for price in ((sum(x & 7 for x in nibs),) if pos else (0, 1, 33, 48, 49)):
            for j in range(-1 if pos == 0 else 0, 7):      # (a keeper: -1 = his price line)
                for d in (1, -1):
                    r0 = rec_of(pos, nibs, price, unused=5)
                    want = stars.edit(r0, j, d)
                    _, got = m.call('st_edit', ecx=j, edx=d, rec=r0)
                    n += 1
                    if got != want:
                        bad += 1
                        first = first or (pos, nibs, price, j, d, list(want[28:33]), list(got[28:33]))
    return n, bad, first


EDIT_MUTANTS = (('    and ebp, 8\n', '    and ebp, 0\n', 'key bit dropped'), ('    cmp ebx, 7\n    ja .x\n', '', 'no clamp at 7'),
                ('    mov [esi + 32], dl\n', '', 'price not the sum'), ('    cmp eax, 49\n    ja .x\n    mov [esi + 32], al\n',
                                                                     '    mov [esi + 32], al\n', 'keeper price past 49'))


def test_stars_edit_matches_reference():
    n, bad, first = edit_check(M())
    return not bad, f'{n} edits, {bad} wrong' + (f'; first {first}' if first else '')


def test_stars_edit_red_twins():
    out, ok = [], True
    for a, b, why in EDIT_MUTANTS:
        assert stars.ASM.count(a) == 1, a
        _, bad, _ = edit_check(M(stars.ASM.replace(a, b)))
        ok = ok and bad > 0
        out.append(f'{why}: {bad} wrong')
    return ok, '; '.join(out)
