"""4.3 pink, pk_final (purple.py; MC review of 43-pink): the real exes' automatic kit choice in Unicorn, from the
call in InitializeInGameTeamsAndStartGame (pk_final, or the game's SetInGameTeamsPrimaryColors through kitcolors' hook
in a build without it) with two team files and isGameFriendly; the result = topTeamInGame / bottomTeamInGame (0x2A B
each) and the purple marks.

Checks (MC 22/11):
- sweep: every ordered pair (home = team 1 = top, away) of the clubs with purple / maroon / pink in a kit, in every
  team file of a release DATA dir (PK_DATA, default the newest c/REL*/SWOS/DATA), league (isGameFriendly 0) and
  friendly (1): where pk_final acts
  (its words differ from the build without it), the keeping team's words are the game's own for its kit, the other
  team has no entry 12 left unless it is the keeping colour's, every replaced part passes the basic table against the
  keeping kit; the last resort (the list's first colour, failing the table) counted -> want 0;
- competition: maroon home v pink + purple away (the game's measure meets, only entry 12 clashes), league: the home
  team keeps maroon, the away parts pass the table; friendly: pink keeps; all-specials kits: the game's own fallback;
- 4.2: pairs of clubs without purple / maroon / pink (every club in its first kit twice against a copy of itself =
  every pair clashes; every club against its copy; a seeded random sample) -> the in-game structs and marks byte-identical to the 4.2 build's.
Exes: PK_EXE (this build), PK_OFF_EXE (PKFINAL=0), PK_BASE_EXE (the branch's base); PK_ORIG the original exe of
their language (default orig/ITALIAN.EXE)."""
import glob
import os
import random
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(HERE, '..'))

B1 = 0x100000
SCR = 0x1F00000
TA, TB = SCR, SCR + 0x400
STACK = 0x1E00000
SENT = 0x1E80000
ORIG_EXE = os.environ.get('PK_ORIG') or os.path.join(TOOLS, '..', 'orig', 'ITALIAN.EXE')   # (PK_ORIG: the original
                                                                    # exe of PK_EXE's language, orig/ENGLISH.EXE ...)
PURPLE, MAROON, PINK = 10, 6, 11
PMK = (PURPLE, MAROON, PINK)
SHIRT = [1, 2, 3, 6, 10, 11, 12, 13, 14, 15, 12, 12]      # kit colour -> palette entry (purple.py's table)
ENTRY_CODE = {1: 0, 2: 1, 3: 2, 6: 3, 10: 4, 11: 5, 13: 7, 14: 8, 15: 9}



# last resorts MC accepted (22/11): no colour passes the table both ways, the result no worse than the game alone.
# (home name, away name, isGameFriendly). BELSHINA k2 (grey shirt, maroon stripes) v the historic BARCELONA k2
# (purple + white): league fr0 in the sweep, really only a friendly / DIY pairing; black kept, purple -> blue
ACCEPTED_LAST = {(b'BELSHINA', b'BARCELONA', 0), ('BELSHINA', 'BARCELONA', 0)}

def u32(d, o):
    return struct.unpack('<I', d[o:o + 4])[0]


def rel(d, o):
    return o + 5 + struct.unpack('<i', d[o + 1:o + 5])[0]


def sites():
    """obj offsets from the original exe: A0, D0 (= D7 - 28), sitpc, its single call, isGameFriendly, top / bottom,
    teamKitsSimilarity"""
    import lepatch
    import sacups
    p = lepatch.LEPatch(ORIG_EXE)
    d = p.le.obj_bytes(1)
    rg = sacups.regs(d)
    A0 = rg['A0']
    m = [x.start() for x in re.finditer(rb'\xA1....\xA3....\xA1....\xA3....(\xFF\x35....){6}\xE8', d, re.S)]
    assert len(m) == 1
    sitpc = m[0]
    assert u32(d, sitpc + 1) == A0 + 8
    meas = rel(d, sitpc + 56)
    sim = p.target(1, meas + 6)[1]
    fc = [c for c in range(len(d) - 5) if d[c] == 0xE8 and rel(d, c) == sitpc]
    assert len(fc) == 1
    fr = [x.start() for x in re.finditer(rb'\x66\xA1....\x66\x0B\xC0\x74.\x66\xC7\x05....\x04\x00\x66\xC7\x05....\x04\x00',
                                         d, re.S) if 0 < x.start() - fc[0] < 0x1000]
    assert len(fr) == 1
    h = [x.start() for x in re.finditer(rb'\x66\xF7\x05....\x02\x00\x75.\x8B\x35', d, re.S)]
    assert len(h) == 1
    a = [h[0] + x.start() for x in re.finditer(rb'\xC7\x05(....)(....)\xE8', d[h[0]:h[0] + 0x200], re.S)][:2]
    return dict(A0=A0, D7=rg['D7'], call=fc[0], friendly=p.target(1, fr[0] + 2)[1], sim=sim,
                top=p.target(1, a[0] + 6)[1], bottom=p.target(1, a[1] + 6)[1])


class Exe:
    def __init__(self, path, s):
        import emu
        from le import LE
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_MEM_WRITE
        le = LE(open(path, 'rb').read())
        al = lambda x: (x + 0xFFFF) & ~0xFFFF
        b = [B1]
        for o in le.objs[:-1]:
            b.append(al(b[-1] + max(o.vsize, o.npages * 0x1000)))
        b += [None] * (4 - len(b))
        i1, i2, l2 = emu.relocate(path, b[0], b[1], b[2], b[3])
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0, 0x2000000)
        for img, base in ((i1, b[0]), (i2, b[1]), (l2.img3, b[2]), (l2.img4, b[3])):
            if img and base:
                uc.mem_write(base, bytes(img))
        uc.mem_write(SENT, b'\xF4')
        self.b1, self.b2, self.s = b[0], b[1], s
        d1 = le.obj_bytes(1)
        assert d1[s['call']] == 0xE8
        self.entry = b[0] + rel(d1, s['call'])
        k = bytes(i2).find(b'PKMK')
        self.marks = b[1] + k + 4 if k >= 0 else None
        self.pristine = {}
        self.dirty = set()
        self.learn = 64
        self._hook = uc.hook_add(UC_HOOK_MEM_WRITE, self._w)

    def _w(self, uc, access, addr, size, value, data):
        for pg in {addr >> 12, (addr + size - 1) >> 12}:
            if pg not in self.pristine:
                self.pristine[pg] = bytes(uc.mem_read(pg << 12, 0x1000))
            self.dirty.add(pg)

    def run(self, ta, tb, friendly):
        """ta / tb: 684-byte team records (top = team 1 = home, bottom); -> (top 0x2A, bottom 0x2A, marks 2, sim 4)"""
        from unicorn.x86_const import UC_X86_REG_ESP
        uc, s, b2 = self.uc, self.s, self.b2
        for pg, data in self.pristine.items():           # (every page any run wrote, back to the exe's image)
            uc.mem_write(pg << 12, data)
        uc.mem_write(TA, bytes(ta))
        uc.mem_write(TB, bytes(tb))
        uc.mem_write(b2 + s['A0'] + 8, struct.pack('<II', TA, TB))
        uc.mem_write(b2 + s['friendly'], struct.pack('<H', friendly))
        uc.mem_write(STACK - 4, struct.pack('<I', SENT))
        uc.reg_write(UC_X86_REG_ESP, STACK - 4)
        uc.emu_start(self.entry, SENT, count=2_000_000)
        self.learn -= 1
        if self.learn == 0:                              # (the pages are learnt: no Python call per write from here)
            uc.hook_del(self._hook)
        rd = lambda o, n: bytes(uc.mem_read(b2 + o, n))
        marks = bytes(uc.mem_read(self.marks, 2)) if self.marks else b'\0\0'
        return rd(s['top'], 0x2A), rd(s['bottom'], 0x2A), marks, rd(s['sim'], 4)


def teams(data_dir):
    out = []
    # (a release DATA dir: the 1996-97 files TEAM.nnn + the World 2026-27's own TMW5.nnn - a test build writes the
    #  world into TEAM.nnn; both shapes read, so a release sweep covers the world's clubs too)
    for f in sorted(glob.glob(os.path.join(data_dir, 'TEAM.[0-9]*')) + glob.glob(os.path.join(data_dir, 'TMW[0-9].[0-9]*'))):
        d = open(f, 'rb').read()
        if len(d) < 2:
            continue
        n = struct.unpack('>H', d[:2])[0]
        if 2 + n * 684 != len(d):
            continue
        for t in range(n):
            rec = d[2 + t * 684:2 + (t + 1) * 684]
            out.append((os.path.basename(f), rec[5:22].split(b'\0')[0].decode('latin-1'), rec))
    return out


def kit(rec, k):
    return rec[26 + 5 * k:31 + 5 * k]


def has_pmk(rec):
    return any(c in PMK for k in (0, 1) for c in kit(rec, k)[1:])


def with_kits(rec, kits):
    r = bytearray(rec)
    r[26:36] = bytes(kits)
    return bytes(r)


def words(tg):
    return struct.unpack('<5H', tg[:10])


def basic_rows(path):
    """purple.py's 12-row basic conflict table of the build (the second `<12H` table the area holds = the basic one:
    found as the rows whose PURPLE / MAROON / PINK rows are P|M|K and whose first 10 rows are kitsim's C variant)"""
    import kitsim
    d = open(path, 'rb').read()
    want = list(kitsim.variants()['C'].basic)
    want[MAROON] |= 1 << PURPLE | 1 << PINK
    want += [1 << PURPLE | 1 << MAROON | 1 << PINK] * 2
    assert d.count(struct.pack('<12H', *want)) >= 1
    return want


def passes(rows, code, keep_codes):
    return all(not (rows[code] >> k & 1) and not (rows[k] >> code & 1) for k in keep_codes)


def kit_codes(k):
    """the colour codes a kit shows: shirt, stripes (= shirt on a plain shirt), shorts, socks"""
    return [k[1], k[2] if k[0] else k[1], k[3], k[4]]


def main():
    exe, off, base = (os.environ.get(k) for k in ('PK_EXE', 'PK_OFF_EXE', 'PK_BASE_EXE'))
    assert exe and off and base, 'PK_EXE / PK_OFF_EXE / PK_BASE_EXE'
    data = os.environ.get('PK_DATA') or sorted(glob.glob(os.path.join(TOOLS, '..', 'c', 'REL*', 'SWOS', 'DATA')),
                                               key=os.path.getmtime)[-1]
    s = sites()
    new, red, old = Exe(exe, s), Exe(off, s), Exe(base, s)
    rows = basic_rows(exe)
    tm = teams(data)
    errs, info = [], []

    def judge(ta, tb, fr, tag):
        """pk_final's result vs the build without it; -> 'same' / 'acted' / 'last' (the last resort) + errors"""
        a = new.run(ta, tb, fr)
        z = red.run(ta, tb, fr)
        if a == z:
            return 'same'
        sim = a[3]
        if any(x < 11 for x in sim):
            errs.append(f'{tag}: acted with a pair < 11 in the measure {list(sim)}')
        kt = (ta, tb)
        tgs = (a[0], a[1])
        own = lambda side, k: [SHIRT[c] for c in kit_codes(kit(kt[side], k))]
        match = [side for side in (0, 1) if any(list(words(tgs[side])[1:]) == own(side, k) for k in (0, 1))]
        if not match:
            errs.append(f'{tag}: neither team in its own kit {words(a[0])} {words(a[1])}')
            return 'acted'
        side = match[0] if len(match) == 1 else (0 if a[2][0] else 1)
        kk = next(kit(kt[side], k) for k in (0, 1) if list(words(tgs[side])[1:]) == own(side, k))
        keep_codes = kit_codes(kk)
        lose = 1 - side
        lw = list(words(tgs[lose])[1:])
        if 12 in lw and not any(c in PMK for c in keep_codes):
            errs.append(f'{tag}: entry 12 left on the other team {lw}')
        k = min((0, 1), key=lambda k: sum(x != y for x, y in zip(lw, own(lose, k))))     # its worn kit
        res = 'acted'
        for e, o in zip(lw, own(lose, k)):
            if e != o and (e not in ENTRY_CODE or not passes(rows, ENTRY_CODE[e], keep_codes)):
                res = 'last'
        return res

    # 1. the sweep
    pm = [(f, n, r) for f, n, r in tm if has_pmk(r)]
    count = {'same': 0, 'acted': 0, 'last': 0}
    lasts, accepted = [], []
    for fr in (0, 1):
        for i, (fa, na, ra) in enumerate(pm):
            for j, (fb, nb, rb) in enumerate(pm):
                if i == j:
                    continue
                r = judge(ra, rb, fr, f'{fa}:{na} v {fb}:{nb} fr{fr}')
                count[r] += 1
                if r == 'last':
                    (accepted if (na, nb, fr) in ACCEPTED_LAST else lasts).append(f'{na} v {nb} fr{fr}')
    info.append(f'sweep: {len(pm)} clubs with P/M/K of {len(tm)}, {sum(count.values())} pairs: {count}'
                + (f'; accepted last resorts (MC 22/11): {accepted}' if accepted else ''))
    if lasts:
        errs.append(f'last resort {len(lasts)}x: ' + ', '.join(lasts[:40]))

    # 2. the competition twin: maroon home (shirt; white shorts / socks) v pink + purple away (white shirt, pink
    #    shorts, purple socks): the game's own measure meets (maroon v white), only entry 12 clashes -> pk_final
    home = with_kits(tm[0][2], (0, 6, 6, 1, 1, 0, 6, 6, 1, 1))
    away = with_kits(tm[1][2], (0, 1, 1, 11, 10, 0, 1, 1, 11, 10))
    for fr in (0, 1):
        a = new.run(home, away, fr)
        z = red.run(home, away, fr)
        wt, wb = list(words(a[0])[1:]), list(words(a[1])[1:])
        if fr == 0:                                     # the home team keeps maroon; the away parts pass the table
            ok = wt == [12, 12, 2, 2] and 12 not in wb and a[2][0] == 2 and \
                all(e in ENTRY_CODE and passes(rows, ENTRY_CODE[e], [6, 6, 1, 1]) for e in wb[2:])
        else:                                           # a friendly: pink > maroon
            ok = wb[2] == 12 and 12 not in wt and a[2][1] & 4 and \
                all(e in ENTRY_CODE and passes(rows, ENTRY_CODE[e], [1, 1, 11, 10]) for e in wt[:2])   # (its maroon parts; white kept)
        info.append(f'competition fr{fr}: top {wt} bottom {wb} marks {tuple(a[2])} (without pk_final: '
                    f'{list(words(z[0])[1:])} / {list(words(z[1])[1:])})')
        if not ok or a == z:
            errs.append(f'competition fr{fr}: maroon home v pink + purple away: top {wt} bottom {wb} marks {tuple(a[2])}')
    # (all-specials kits: the game's own measure clashes on every pair -> its own fallback, pk_final out)
    home2 = with_kits(tm[0][2], (0, 6, 6, 6, 6, 0, 6, 6, 6, 6))
    away2 = with_kits(tm[1][2], (0, 11, 11, 10, 11, 0, 10, 10, 11, 10))
    a, z = new.run(home2, away2, 0), red.run(home2, away2, 0)
    info.append(f'all-maroon v pink + purple: the game\'s own fallback {list(words(a[1])[1:])}, pk_final '
                f'{"out" if a == z else "ACTED"}')
    if a != z:
        errs.append('all-maroon v pink + purple: pk_final acted on the game\'s own every-pair clash')

    # 3. no P/M/K: byte-identical to 4.2
    plain = [r for f, n, r in tm if not has_pmk(r)]
    rnd = random.Random(4302)
    same = [with_kits(r, kit(r, 0) * 2) for r in plain]         # (both kits = the first: v its copy, every pair
    pairs = [(r, r) for r in same] + [(r, r) for r in plain] + \
        [(rnd.choice(plain), rnd.choice(plain)) for _ in range(20000)]                        # clashes)
    diff, allc = 0, 0
    for k, (ra, rb) in enumerate(pairs):
        fr = k & 1
        a, z = new.run(ra, rb, fr), old.run(ra, rb, fr)
        allc += all(x >= 11 for x in a[3])
        if a[:3] != z[:3]:
            diff += 1
            if diff <= 5:
                errs.append(f'4.2 differs: {ra[5:22].split(bytes(1))[0]} v {rb[5:22].split(bytes(1))[0]} fr{fr}: '
                            f'{words(a[0])} {words(a[1])} vs {words(z[0])} {words(z[1])}')
    info.append(f'4.2: {len(pairs)} pairs without P/M/K ({allc} with every pair clashing), {diff} differ')
    if allc < len(plain):
        errs.append(f'4.2: only {allc} every-pair clashes (a club in one kit v its copy always clashes: {len(plain)})')
    print(('FAIL ' if errs else 'PASS ') + 'test_pkfinal ' + '; '.join(errs + info))
    return not errs


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
