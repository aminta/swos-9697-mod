"""db_ovl, the load link (tools/dbovl.c -DDBO_EXE, dbedx.py; dbedit-screen-43.md section 14 step 2) on the host, with
the game's variables as a C shim: the world of the file just read and the switches.
- 'data/team.nnn' with WTPHYS < 101 -> world 0 entries; 'data/tmw5.nnn' -> world 1 entries;
- a 'team' file >= 101: base world 5 (a World-only build) -> world 1; base world 4 (1984-85) -> none (MC Q1 red twin:
  a 1984-85 load over a colliding file number stays unedited);
- DBO_N 0, DBO_RAW, DBO_KCPROBE -> the buffer untouched; DBO_MISS counts the guard misses;
- the result == dbedit.apply on the same buffer for the matching world."""
import ctypes, os, random, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
import dbedit as D

SHIM = r'''
#include <stdint.h>
uint8_t DBO_BUF[16912]; uint16_t DBO_N; uint32_t DBO_MISS; uint8_t DBO_RAW, DBO_KCPROBE;
uint8_t TEAMBUF[2 + 30 * 684]; uint8_t TEAMNAME[16] = "data/team.nnn"; uint8_t WTPHYS;
'''


def lib(basew):
    d = tempfile.mkdtemp(prefix='dbol')
    open(os.path.join(d, 'shim.c'), 'w').write(SHIM)
    out = os.path.join(d, 'l.so')
    subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-Wall', '-DDBO_EXE', '-DDBO_HOST', '-DDBO_WTPHYS',
                           f'-DDBO_BASEW={basew}', '-o', out, os.path.join(TOOLS, 'dbovl.c'), os.path.join(d, 'shim.c')])
    return ctypes.CDLL(out)


def setup(L, team, ovl, name=b'data/team.nnn', phys=20, raw=0, kc=0):
    ctypes.memmove(L.TEAMBUF if False else ctypes.addressof(ctypes.c_uint8.in_dll(L, 'TEAMBUF')), team, len(team))
    ctypes.memmove(ctypes.addressof(ctypes.c_uint8.in_dll(L, 'DBO_BUF')), ovl, len(ovl))
    ctypes.c_uint16.in_dll(L, 'DBO_N').value = struct.unpack_from('<H', ovl, 6)[0]
    ctypes.memmove(ctypes.addressof(ctypes.c_uint8.in_dll(L, 'TEAMNAME')), name + b'\0', len(name) + 1)
    ctypes.c_uint8.in_dll(L, 'WTPHYS').value = phys
    ctypes.c_uint8.in_dll(L, 'DBO_RAW').value = raw
    ctypes.c_uint8.in_dll(L, 'DBO_KCPROBE').value = kc
    ctypes.c_uint32.in_dll(L, 'DBO_MISS').value = 0


def result(L, n):
    return ctypes.string_at(ctypes.addressof(ctypes.c_uint8.in_dll(L, 'TEAMBUF')), n), ctypes.c_uint32.in_dll(L, 'DBO_MISS').value


def test_dbovl_link():
    r = random.Random(5)
    n = 6
    recs = bytearray()
    for i in range(n):
        rec = bytearray(r.randrange(256) for _ in range(D.TEAM))
        rec[0], rec[1] = 120, i
        recs += rec
    team = struct.pack('>H', n) + bytes(recs)
    es = []
    for w in (0, 1):
        for i in range(n):
            o = 2 + i * D.TEAM + D.PL0 + 2 * D.PL
            es.append(dict(world=w, file=120, ordinal=i, slot=2, guard=D.guard(team[o:o + D.PL]) if i else 1, mask=1,
                           name=(b'W%dNAME' % w)))
    ovl = D.pack(es)
    want = {w: D.apply(team, w, D.read(ovl)[1]) for w in (0, 1)}
    L4, L5 = lib(4), lib(5)
    cases = [(L4, b'data/team.nnn', 20, 0), (L4, b'data/tmw5.nnn', 120, 1), (L5, b'data/team.nnn', 120, 1),
             (L4, b'data/team.nnn', 120, None), (L5, b'data/team.nnn', 60, 0)]
    bad = []
    for L, name, phys, w in cases:
        setup(L, team, ovl, name, phys)
        L.db_ovl()
        got, miss = result(L, len(team))
        exp = (team, 0) if w is None else want[w]
        if (got, miss) != exp:
            bad.append(f'{name.decode()} phys {phys}: world {w} differs (miss {miss} vs {exp[1]})')
    for kw in (dict(raw=1), dict(kc=1)):
        setup(L4, team, ovl, b'data/team.nnn', 20, **kw)
        L4.db_ovl()
        if result(L4, len(team))[0] != team:
            bad.append(f'{kw}: buffer changed')
    setup(L4, team, D.pack([]), b'data/team.nnn', 20)
    L4.db_ovl()
    if result(L4, len(team))[0] != team:
        bad.append('DBO_N 0: buffer changed')
    if bad:
        return False, '; '.join(bad)
    return True, ('team<101 -> world 0, tmw5 -> world 1, team>=101 base 5 -> world 1, base 4 (1984-85) -> none (red twin), '
                  'raw / kc_probe / N=0 untouched; C == dbedit.apply, guard misses counted')
