"""4.3 rc2 (MC 663 / 665, Mercato's MKT_E_PAIR in cf_italy): the CPU market keys a club by its HOME word (CONVENTIONS 14d:
identity = home, place = current), through s7swap.c's s7_home_key. On HT_S7_EXE (else c/S7W-ws4c: the real Italy pack,
pool idents 262..297 off the files, HOSTTEST_SYMS=1).

test_s7homekey - one season end with 9 + 9 crossings AND a pool move into the row of the first up-crosser (144's
Serie D group A winner): the pool club takes that row (ri's move, first) and then crosses up into 102 in its place.
- every row of 102 / 144 before: key = the row's own word (the spec's registry: each club on its home row);
- after the walk: every club that has a home keeps the key it had before (the market finds its OWN entry, wherever
  the walk put it); the keys of all rows are unique (0xFFFF = no key aside); the career club (selTeamNumber = the
  crossing 102 club, walkm's option B) keeps its start key;
- the pool club, now in 102: key 0xFFFF (NOKEY: no market entry - never the entry of the club whose home that row is);
- red twin: s7_home_word (xtra's / kits' identity, which returns a homeless club's current word) gives that pool club
  the home word of the down-crosser that left the row - two rows, one key: the collision s7_home_key exists for;
- no registry (s7_home_key with no world byte): the word itself; a word of another file: the word itself."""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_s7swap as t7  # noqa: E402

NONE = 0xFFFF


def test_s7homekey():
    exe = t7.EXE
    if not os.path.exists(exe) or not os.path.exists(exe[:-4] + '.syms.json'):
        return True, f'SKIP: {exe} (a shaped HOSTTEST_SYMS=1 build) missing'
    sy = json.load(open(exe[:-4] + '.syms.json')).get('s7swap', {})
    if 's7_home_key' not in sy or 'RI_MOVES' not in sy:
        return False, f'{exe}: no s7swap s7_home_key / RI_MOVES (rebuild the fixture at this tree)'
    m = t7.M(exe)
    m.w(m.at('swefile', 'swe_fopen_r'), b'\xb8\xfe\xff\xff\xff\xc3')   # (Unicorn: no DOS)
    m.fresh()
    p0, npool = struct.unpack('<HH', m.rd(m.at('s7swap', 'S7_POOL0'), 4))
    if not npool:
        return True, f'SKIP: {exe} has no pool idents (S7_NPOOL 0): build it with mkshaped.sh (the real pack)'
    key = lambda w: m.call('s7swap', 's7_home_key', w) & 0xFFFF
    hword = lambda w: m.call('s7swap', 's7_home_word', w) & 0xFFFF
    fs, word, at, rdiv, rows = t7.reg_parse(m.regb())
    errs = []
    files = [f[0] for f in fs]
    allrows = [(fi, f, o) for fi, f in enumerate(files) for o in range(rows[fi])]
    k0 = {}
    for fi, f, o in allrows:
        w = f | o << 8
        k = key(w)
        if k != w:
            errs.append(f'start: row {f}/{o} key {k:#06x} (want its own word)')
        k0[at[fi][o]] = k
    down, up = t7.crossings(fs, m.gb)
    r = up[0][1] >> 8                                   # (144's group A winner's row: the pool club takes it, then crosses)
    fb = files.index(t7.FB)
    out = at[fb][r]
    b = struct.pack('<3H', r, out, p0)
    m.w(m.at('s7swap', 'RI_MOVES'), b)
    m.w(m.at('s7swap', 'RI_NMOVES'), struct.pack('<i', 1))
    m.w(m.at('s7swap', 'RI_FRESH'), b'\1')
    car = down[0][1]                                    # the career club: the first down-crosser (102)
    m.w(m.at('s7swap', 'S7_SELTEAM'), struct.pack('<H', car))
    m.w(m.at('s7swap', 'S7_CTLEAGUE'), struct.pack('<H', 4))
    m.w(m.at('s7swap', 'S7_CTEAM'), bytes(684))
    st, nsw, ncr, _ = t7.run(m, down, up)
    if (st, nsw, ncr) != (t7.OK, 10, 18):
        return False, f'season: status {st} swaps {nsw} crossers {ncr} (want {t7.OK}, 10, 18)'
    fs1, word1, at1, _, rows1 = t7.reg_parse(m.regb())
    if word1[out] != NONE or word1[p0] & 0xFF != t7.FA:
        return False, f'the pool move: out ident {out} word {word1[out]:#06x}, pool ident {p0} word {word1[p0]:#06x} (want off the files / in 102)'
    seen, seenw, moved = {}, {}, 0
    for fi, f, o in allrows:
        w = f | o << 8
        i = at1[fi][o]
        k, h = key(w), hword(w)
        seenw.setdefault(h, []).append(w)
        if i == p0:
            if k != NONE:
                errs.append(f'pool club {p0} at {f}/{o}: key {k:#06x} (want NONE)')
            continue
        if k != k0.get(i):
            errs.append(f'ident {i} at {f}/{o}: key {k:#06x} (its start key {k0.get(i, NONE):#06x})')
        if w != word[i]:
            moved += 1
        if k != NONE:
            seen.setdefault(k, []).append(w)
    dup = {hex(k): v for k, v in seen.items() if len(v) > 1}
    if dup:
        errs.append(f's7_home_key: one key on two rows {dup}')
    sel = struct.unpack('<H', m.rd(m.at('s7swap', 'S7_SELTEAM'), 2))[0]
    if sel == car or key(sel) != car:
        errs.append(f'career club: selTeamNumber {sel:#06x} key {key(sel):#06x} (want moved, key {car:#06x})')
    red = {hex(k): v for k, v in seenw.items() if len(v) > 1}
    pw = word1[p0]
    if not red or hword(pw) == NONE:
        errs.append(f'red twin: s7_home_word gives no collision (pool club at {pw:#06x}: {hword(pw):#06x}) - the test proves nothing')
    if key(103 | 4 << 8) != 103 | 4 << 8:
        errs.append('another file\'s word: not the word itself')
    m.call('swe', 'swe_init')                          # (no world byte: no registry)
    if key(car) != car:
        errs.append(f'no registry: key {key(car):#06x} (want the word)')
    return not errs, '; '.join(errs[:6]) or (f'{moved} clubs moved (+ pool ident {p0} into 102 at {pw:#06x}): every club '
                                             f'keeps its start key, keys unique, career club {car:#06x} -> {sel:#06x} keeps '
                                             f'its key, the pool club NOKEY; red twin s7_home_word: {red}')
