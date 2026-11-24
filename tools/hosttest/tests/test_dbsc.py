"""4.3 DB editor SCREEN step 4 (tools/dbsc.c dbs_okdiff; dbedit-screen-43.md sections 4, 13, 15) on the host: the OK diff
in the exe's C == dbedit.merge(read(overlay), dbedit.diff(pristine, page)) packed, byte for byte, with dbovl.c (-DDBO_EXE)
and test_dbovl_link's shim for the game's variables.
- 400 random teams: an overlay with entries of several teams (this one's too), a page = the pristine record with random
  name / skills / price / position edits (keeper rows: name / skills only; looks too, which make no entry): DBO_BUF[:len],
  DBO_N, the result (the team's entries) == Py; dbs_chg set exactly when the bytes changed;
- the page == the pristine record (RESET TEAM): the team's entries removed, the others kept;
- the world of the file just read: tmw5 -> world 1 entries; a 1984-85 load (base world 4) -> -8, DBO_BUF untouched;
- the cap: 384 entries of other teams + 1 edit -> -11 (DBO_E_CAP), DBO_BUF / DBO_N untouched; an edit that replaces one
  of the team's own entries at 384 -> fits;
- DBO_N 0 with garbage in DBO_BUF (no / a refused file) -> a fresh format 2 file of the team's entries."""
import ctypes, os, random, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
import dbedit as D
import test_dbovl_link as LK


def _lib(basew):
    d = tempfile.mkdtemp(prefix='dbsc')
    open(os.path.join(d, 'shim.c'), 'w').write('#include <stdint.h>\n#include <stdio.h>\n' + LK.SHIM)
    out = os.path.join(d, 'l.so')
    subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-Wall', '-DDBO_EXE', '-DDBO_HOST', '-DDBO_WTPHYS',
                           '-DDBO_BUF_SZ=16912', f'-DDBO_BASEW={basew}', '-o', out, os.path.join(TOOLS, 'dbovl.c'),
                           os.path.join(TOOLS, 'dbsc.c'), os.path.join(d, 'shim.c')])
    L = ctypes.CDLL(out)
    L.dbs_okdiff.restype = ctypes.c_int32
    return L


def _team(r, f, o):
    t = bytearray(r.randrange(256) for _ in range(684))
    t[0], t[1] = f, o
    for k in range(16):
        p = 76 + 38 * k
        nl = r.choice([3, 10, 21, 22])
        t[p + 3:p + 25] = bytes(r.randrange(65, 91) for _ in range(nl)) + bytes(22 - nl)
        t[p + 26] = (t[p + 26] & 0x1F) | ((0 if k in (0, 12) else r.randrange(1, 8)) << 5)
    return t


def _edit(r, t):
    p = bytearray(t)
    for k in r.sample(range(16), r.randrange(0, 6)):
        q = 76 + 38 * k
        what = r.randrange(5)
        if what == 0:
            nl = r.randrange(1, 23)
            p[q + 3:q + 25] = bytes(r.randrange(65, 91) for _ in range(nl)) + bytes(22 - nl)
        elif what == 1:
            p[q + 28 + r.randrange(5)] ^= 1 + r.randrange(255)
        elif what == 2 and p[q + 26] >> 5:
            p[q + 26] = (p[q + 26] & 0x1F) | ((p[q + 26] >> 5) % 7 + 1) << 5
        elif what == 3:
            p[q + 25] ^= 0x40                    # (the look / age byte: never an entry)
    return p


def _entries_other(r, n, avoid):
    es, seen = [], set()
    while len(es) < n:
        e = dict(world=r.randrange(2), file=r.randrange(256), ordinal=r.randrange(256), slot=r.randrange(16),
                 pid=D.NONE_PID, guard=r.randrange(1 << 32), mask=r.choice([1, 2, 4, 3, 7]), name=bytes(22),
                 skills=bytes(r.randrange(256) for _ in range(4)), price=r.randrange(256), pos=0)
        if e['mask'] & 4:
            e['pos'] = r.randrange(1, 8)
        if (e['world'], e['file'], e['ordinal']) == avoid or D.key(e) in seen:
            continue
        seen.add(D.key(e))
        es.append(e)
    return es


def _run(L, ovl, n, page, raw, name=b'data/team.nnn'):
    buf = (ctypes.c_uint8 * 16912).in_dll(L, 'DBO_BUF')
    ctypes.memmove(buf, ovl, len(ovl))
    ctypes.c_uint16.in_dll(L, 'DBO_N').value = n
    ctypes.c_uint8.in_dll(L, 'dbs_chg').value = 0
    tn = (ctypes.c_uint8 * 16).in_dll(L, 'TEAMNAME')
    ctypes.memmove(tn, name + bytes(16 - len(name)), 16)
    rc = L.dbs_okdiff(bytes(page), bytes(raw))
    nn = ctypes.c_uint16.in_dll(L, 'DBO_N').value
    return rc, nn, bytes(buf), ctypes.c_uint8.in_dll(L, 'dbs_chg').value


def test_dbsc_okdiff():
    L = _lib(5)
    r = random.Random(4343)
    bad, ents, resets = [], 0, 0
    for it in range(400):
        f, o = r.randrange(256), r.randrange(256)
        raw = _team(r, f, o)
        world = r.randrange(2)
        page = _edit(r, raw) if it % 10 else bytearray(raw)
        old_team = D.diff(raw, _edit(r, raw), world, f, o)
        old = D.merge(_entries_other(r, r.randrange(0, 40), (world, f, o)), old_team, world, f, o)
        ovl = D.pack(old)
        new = D.merge(old, D.diff(raw, page, world, f, o), world, f, o)
        want = D.pack(new)
        rc, nn, buf, chg = _run(L, ovl, len(old), page, raw, b'data/tmw5.nnn' if world else b'data/team.nnn')
        mine = len(D.diff(raw, page, world, f, o))
        if (rc, nn, buf[:len(want)], chg) != (mine, len(new), want, int(want != ovl)):
            bad.append(f'it {it}: rc {rc} (want {mine}) n {nn} (want {len(new)}) bytes ok {buf[:len(want)] == want} chg {chg}')
            if len(bad) > 3:
                break
        ents += mine
        resets += not mine and bool(old_team)
    # 1984-85 (base world 4): -8, untouched
    L4 = _lib(4)
    raw = _team(r, 120, 3)
    ovl = D.pack(_entries_other(r, 5, (9, 9, 9)))
    LK_name = b'data/team.120'
    ctypes.c_uint8.in_dll(L4, 'WTPHYS').value = 120
    rc, nn, buf, chg = _run(L4, ovl, 5, _edit(r, raw), raw, LK_name)
    if (rc, nn, buf[:len(ovl)], chg) != (-8, 5, ovl, 0):
        bad.append(f'1984-85 load: rc {rc} n {nn} untouched {buf[:len(ovl)] == ovl} chg {chg}')
    # the cap
    raw = _team(r, 7, 7)
    page = bytearray(raw)
    page[76 + 38 * 5 + 30] ^= 1
    full = D.pack(_entries_other(r, 384, (0, 7, 7)))
    rc, nn, buf, chg = _run(L, full, 384, page, raw)
    if (rc, nn, buf[:len(full)], chg) != (-11, 384, full, 0):
        bad.append(f'cap: rc {rc} n {nn} untouched {buf[:len(full)] == full}')
    own = D.merge(_entries_other(r, 383, (0, 7, 7)), D.diff(raw, page, 0, 7, 7), 0, 7, 7)
    page2 = bytearray(page)
    page2[76 + 38 * 5 + 31] ^= 1
    want = D.pack(D.merge(own, D.diff(raw, page2, 0, 7, 7), 0, 7, 7))
    rc, nn, buf, chg = _run(L, D.pack(own), 384, page2, raw)
    if (rc, nn, buf[:len(want)]) != (1, 384, want):
        bad.append(f'cap, own entry replaced: rc {rc} n {nn} bytes ok {buf[:len(want)] == want}')
    # DBO_N 0 over garbage
    garbage = bytes(r.randrange(256) for _ in range(16 + 44 * 3))
    want = D.pack(D.diff(raw, page, 0, 7, 7))
    rc, nn, buf, chg = _run(L, garbage, 0, page, raw)
    if (rc, nn, buf[:len(want)], chg) != (1, 1, want, 1):
        bad.append(f'DBO_N 0 over garbage: rc {rc} n {nn} bytes ok {buf[:len(want)] == want} chg {chg}')
    if bad:
        return False, '; '.join(bad)
    return True, (f'400 teams: C == dbedit.merge(diff) packed ({ents} entries, {resets} resets removing the team\'s '
                  f'entries); 1984-85 -> -8 untouched; cap 384 + 1 -> -11 untouched, own entry replaced at 384 fits; '
                  f'DBO_N 0 over garbage -> a fresh format 2 file')


if __name__ == '__main__':
    print(test_dbsc_okdiff())
