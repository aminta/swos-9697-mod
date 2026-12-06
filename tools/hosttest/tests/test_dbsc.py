"""4.3 DB editor SCREEN step 4 (tools/dbsc.c dbs_okdiff; dbedit-screen-43.md sections 4, 13, 15) on the host: the OK diff
in the exe's C == dbedit.merge(read(overlay), dbedit.diff(pristine, page)) packed, byte for byte, with dbovl.c (-DDBO_EXE)
and test_dbovl_link's shim for the game's variables.
- 400 random teams: an overlay with entries of several teams (this one's too), a page = the pristine record with random
  name / skills / price / position edits (keeper rows: name / skills only; looks too, which make no entry): DBO_BUF[:len],
  DBO_N, the result (the team's entries) == Py; dbs_chg set exactly when the bytes changed;
- the page == the pristine record (RESET TEAM): the team's entries removed, the others kept;
- the world of the file just read: tmw5 -> world 1 entries; a 1984-85 load (base world 4) -> -8, DBO_BUF untouched;
- the cap: 2048 entries of other teams + 1 edit -> -11 (DBO_E_CAP), DBO_BUF / DBO_N untouched; an edit that replaces one
  of the team's own entries at 2048 -> fits;
- DBO_N 0 with garbage in DBO_BUF (no / a refused file) -> a fresh format 3 file of the team's entries (lineage 0)."""
import ctypes, os, random, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
import dbedit as D
import test_dbovl_link as LK


FRENAME = '''
int swe_frename(const char *a, const char *b) { remove(b); return rename(a, b) ? -2 : 0; }
'''


def _lib(basew):
    d = tempfile.mkdtemp(prefix='dbsc')
    open(os.path.join(d, 'shim.c'), 'w').write('#include <stdint.h>\n#include <stdio.h>\n' + LK.SHIM + FRENAME)
    out = os.path.join(d, 'l.so')
    subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-Wall', '-DDBO_EXE', '-DDBO_HOST', '-DDBO_WTPHYS',
                           '-DDBO_BUF_SZ=90136', f'-DDBO_BASEW={basew}', '-o', out, os.path.join(TOOLS, 'dbovl.c'),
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
    if r.random() < 0.5:                         # (clean texts; else garbage after the NUL: both sides cut it)
        t[5:22] = b'SOME CLUB'.ljust(17, b'\0')
        t[36:59] = b'A COACH'.ljust(23, b'\0')
    return t


def _edit(r, t):
    p = bytearray(t)
    for k in r.sample(range(16), r.randrange(0, 6)):
        q = 76 + 38 * k
        what = r.randrange(7)
        if what == 0:
            nl = r.randrange(1, 23)
            p[q + 3:q + 25] = bytes(r.randrange(65, 91) for _ in range(nl)) + bytes(22 - nl)
        elif what == 1:
            p[q + 28 + r.randrange(5)] ^= 1 + r.randrange(255)
        elif what == 2 and p[q + 26] >> 5:
            p[q + 26] = (p[q + 26] & 0x1F) | ((p[q + 26] >> 5) % 7 + 1) << 5
        elif what == 3:
            p[q + 25] ^= 0x40                    # (Mercato's age bits: never an entry)
        elif what == 4:                          # format 4: the look (+25 bits 0-2 / +26 bits 3-4)
            p[q + r.choice([25, 26])] ^= r.choice([1, 2, 4, 8, 16])
        elif what == 5:
            p[q + 2] = r.randrange(100)          # the shirt number
        else:
            p[q + 26] ^= 0x04                    # (+26 bits 0-2: never an entry)
    if r.random() < 0.3:                         # the coach / the team name / PIN
        nl = r.randrange(0, 23)
        p[36:59] = bytes(r.randrange(65, 91) for _ in range(nl)) + bytes(23 - nl)
    if r.random() < 0.3:
        nl = r.randrange(1, 17)
        p[5:22] = bytes(r.randrange(65, 91) for _ in range(nl)) + bytes(17 - nl)
    if r.random() < 0.3:
        p[23] ^= r.choice([0x80, 0x01])
    return p


def _entries_other(r, n, avoid):
    es, seen = [], set()
    while len(es) < n:
        e = dict(world=r.randrange(2), file=r.randrange(256), ordinal=r.randrange(256), slot=r.randrange(16),
                 pid=D.NONE_PID, guard=r.randrange(1 << 32), mask=r.choice([1, 2, 4, 3, 7]), name=bytes(22),
                 skills=bytes(r.randrange(256) for _ in range(4)), price=r.randrange(256), pos=0)
        if e['mask'] & 4:
            e['pos'] = r.randrange(1, 8)
        if r.random() < 0.1:                     # format 4 team entries of other teams
            e.update(slot=r.choice([D.S_COACH, D.S_TEAM]), mask=1, name=b'X', pin=0, cid=0)
            if e['slot'] == D.S_TEAM:
                e['mask'] = r.choice([1, 2, 3])
                e['pin'] = e['mask'] >> 1 & r.randrange(2)
                e['name'] = b'X' if e['mask'] & 1 else b''
        if (e['world'], e['file'], e['ordinal']) == avoid or D.key(e) in seen:
            continue
        seen.add(D.key(e))
        es.append(e)
    return es


def _run(L, ovl, n, page, raw, name=b'data/team.nnn'):
    buf = (ctypes.c_uint8 * 90136).in_dll(L, 'DBO_BUF')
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
    bad, ents, resets, teams = [], 0, 0, 0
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
        for k in range(nn if nn > 0 else 0):               # (MC 590: 4.3 writes cid 0 in the team entries, B50-062
            e = buf[D.HDR + 44 * k:D.HDR + 44 * k + 44]     #  backfills it; rc1's reader sees the same bytes)
            if e[3] in (0xFD, 0xFE) and e[4:7] != b'\0\0\0':
                bad.append(f'it {it}: team entry {k} slot {e[3]:#x} cid {e[4:7].hex()} (want 0)')
                break
            teams += e[3] in (0xFD, 0xFE)
    # M2: an imported format 4 team (look / number / coach / team name + PIN), OK with no change -> byte-identical
    same = 0
    for it in range(100):
        f, o = r.randrange(256), r.randrange(256)
        raw = _team(r, f, o)
        page = _edit(r, raw)
        page[5:22] = b'NEW NAME'.ljust(17, b'\0')
        page[36:59] = b'NEW COACH'.ljust(23, b'\0')
        page[23] ^= 0x80
        page[76 + 38 * 3 + 2] = (raw[76 + 38 * 3 + 2] + 1) % 100
        page[76 + 38 * 4 + 25] ^= 5
        ovl = D.pack(D.merge(_entries_other(r, r.randrange(0, 30), (0, f, o)), D.diff(raw, page, 0, f, o), 0, f, o))
        n0 = D.read(ovl)
        rc, nn, buf, chg = _run(L, ovl, len(n0[1]), page, raw)
        if n0[0] or buf[:len(ovl)] != ovl or chg or nn != len(n0[1]):
            bad.append(f'fmt-4 import + OK no change {it}: read {n0[0]} identical {buf[:len(ovl)] == ovl} chg {chg}')
            break
        same += 1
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
    full = D.pack(_entries_other(r, D.CAP, (0, 7, 7)))
    rc, nn, buf, chg = _run(L, full, D.CAP, page, raw)
    if (rc, nn, buf[:len(full)], chg) != (-11, D.CAP, full, 0):
        bad.append(f'cap: rc {rc} n {nn} untouched {buf[:len(full)] == full}')
    own = D.merge(_entries_other(r, D.CAP - 1, (0, 7, 7)), D.diff(raw, page, 0, 7, 7), 0, 7, 7)
    page2 = bytearray(page)
    page2[76 + 38 * 5 + 31] ^= 1
    want = D.pack(D.merge(own, D.diff(raw, page2, 0, 7, 7), 0, 7, 7))
    rc, nn, buf, chg = _run(L, D.pack(own), D.CAP, page2, raw)
    if (rc, nn, buf[:len(want)]) != (1, D.CAP, want):
        bad.append(f'cap, own entry replaced: rc {rc} n {nn} bytes ok {buf[:len(want)] == want}')
    # DBO_N 0 over garbage
    garbage = bytes(r.randrange(256) for _ in range(D.HDR + 44 * 3))   # (+16..+23 too: no lineage taken from it)
    want = D.pack(D.diff(raw, page, 0, 7, 7))
    rc, nn, buf, chg = _run(L, garbage, 0, page, raw)
    if (rc, nn, buf[:len(want)], chg) != (1, 1, want, 1):
        bad.append(f'DBO_N 0 over garbage: rc {rc} n {nn} bytes ok {buf[:len(want)] == want} chg {chg}')
    if bad:
        return False, '; '.join(bad)
    return True, (f'400 teams: C == dbedit.merge(diff) packed ({ents} entries, {resets} resets removing the team\'s '
                  f'entries; {teams} 0xFD / 0xFE entries all cid 0 (MC 590); '
                  f'1984-85 -> -8 untouched; cap 2048 + 1 -> -11 untouched, own entry replaced at 2048 fits; '
                  f'DBO_N 0 over garbage -> a fresh format 4 file (lineage 0); {same} imported format 4 teams (look, number, coach, '
                  f'team name + PIN) + OK with no change -> byte-identical, dbs_chg 0')


def _grp(r):
    return 2 if r >= 7 else 1 if r >= 4 else 0


def _posnext(pl, row):
    """Py model of dbs_posnext (MC 24/11): next role, floor (< 2 per DF / MF / FW group) -> the group's first role"""
    r = pl[38 * row + 26] >> 5
    if not r:
        return 0
    n, g, out = r % 7 + 1, _grp(r), 0
    if _grp(n) != g and sum(1 for k in range(16) if pl[38 * k + 26] >> 5 and _grp(pl[38 * k + 26] >> 5) == g) <= 2:
        n, out = (1, 4, 7)[g], 0x100
    pl[38 * row + 26] = (pl[38 * row + 26] & 0x1F) | n << 5
    return n | out


def test_dbsc_posnext():
    """step 4b (MC 24/11): dbs_posnext == the Py model on 3000 random squads (no reprice: only +26 bits 5..7 of the row
    change; a keeper row: nothing - the GK assert); the floor twin: the 3rd-to-last DF leaving = OK, the 2nd-to-last
    = refused (back to TD, bit 8); a lone FW stays FW (refused)."""
    L = _lib(5)
    L.dbs_posnext.restype = ctypes.c_uint32
    r = random.Random(4344)
    bad, refused = [], 0
    for it in range(3000):
        pl = bytearray(r.randrange(256) for _ in range(38 * 16))
        for k in range(16):
            pl[38 * k + 26] = (pl[38 * k + 26] & 0x1F) | (r.choice([0, 1, 2, 3, 4, 5, 6, 7, 3, 7]) << 5)
        row = r.randrange(16)
        want = bytearray(pl)
        w = _posnext(want, row)
        buf = (ctypes.c_uint8 * len(pl)).from_buffer_copy(pl)
        c = L.dbs_posnext(buf, row)
        got = bytes(buf)
        refused += bool(w & 0x100)
        diff = [i for i in range(len(pl)) if got[i] != pl[i]]
        if c != w or got != bytes(want) or any(i != 38 * row + 26 for i in diff):
            bad.append(f'it {it}: c {c:#x} py {w:#x} changed {diff[:4]}')
            break
        if not (pl[38 * row + 26] >> 5) and (c or diff):
            bad.append(f'it {it}: a keeper row changed (GK assert)')
            break
    def squad(roles):
        pl = bytearray(38 * 16)
        for k, x in enumerate(roles):
            pl[38 * k + 26] = x << 5
        return pl
    base = [0, 3, 3, 3, 4, 5, 6, 6, 7, 7, 0, 3, 6, 6, 7, 7]          # DF: 4 (rows 1 2 3 11)
    pl = squad(base)
    twin = []
    for row in (1, 2, 3):                                          # D -> AD: 4 -> 3 -> 2 DF OK, then refused
        b = (ctypes.c_uint8 * len(pl)).from_buffer_copy(pl)
        c = L.dbs_posnext(b, row)
        pl = bytearray(bytes(b))
        twin.append(c)
    if twin != [4, 4, 0x101]:
        bad.append(f'floor twin: {twin} (want [4, 4, 0x101])')
    pl = squad([0, 3, 3, 3, 4, 4, 6, 6, 7, 3, 0, 3, 6, 6, 6, 6])        # one FW: A -> TD refused, stays A
    b = (ctypes.c_uint8 * len(pl)).from_buffer_copy(pl)
    c = L.dbs_posnext(b, 8)
    if c != 0x107 or bytes(b)[38 * 8 + 26] >> 5 != 7:
        bad.append(f'lone FW: {c:#x}')
    # MC 24/11 twin: only 2 FW among the 16 (rows 8 9) + a FW at row 20 of a long squad (past the 16: not in the page)
    pl = squad([0, 3, 3, 3, 4, 5, 6, 6, 7, 7, 0, 3, 6, 6, 6, 6]) + bytes([0] * 26 + [7 << 5] + [0] * 11) * 4
    b = (ctypes.c_uint8 * len(pl)).from_buffer_copy(pl)
    c = L.dbs_posnext(b, 9)                                         # A -> TD: refused (row 20's FW does not count)
    if c != 0x107:
        bad.append(f'FW + row 20 FW: {c:#x} (want 0x107)')
    if bad:
        return False, '; '.join(bad)
    return True, (f'3000 squads: C == Py ({refused} refused by the floor), only the row\'s role bits change, keeper rows '
                  f'untouched; floor twin 4 -> 3 -> 2 DF ok, the 2nd-to-last refused (-> TD); a lone FW stays FW; 2 FW in the 16 + a FW at row 20: refused')


def test_dbsc_requires_stars():
    """MC 24/11: DBSC=1 needs STARS=1 - dbsc.require() refuses DBSC=1 STARS=0 (red twin), lets DBSC=1 STARS=1 and
    DBSC=0 through."""
    import dbsc
    out = {}
    old = {k: os.environ.get(k) for k in ('DBSC', 'STARS')}
    try:
        for d, st in (('1', '0'), ('1', '1'), ('0', '0')):
            os.environ['DBSC'], os.environ['STARS'] = d, st
            try:
                dbsc.require()
                out[(d, st)] = 'ok'
            except AssertionError as ex:
                out[(d, st)] = f'refused ({ex})'
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    good = out[('1', '0')].startswith('refused') and out[('1', '1')] == 'ok' and out[('0', '0')] == 'ok'
    return good, '; '.join(f'DBSC={d} STARS={st}: {v}' for (d, st), v in out.items())


def test_dbsc_save():
    """step 5 (dbs_save, dbovl.c dbo_save_rb; section 4 + Q6), in a scratch dir: (1) DBO_BUF after an OK diff -> SAVE:
    DBEDIT.EDT == header + n entries byte for byte, rc 0, dbs_chg 0, DBO_BUF untouched; (2) a refused DBEDIT.EDT at the
    editor start (dbs_bad): its bytes kept as DBEDIT.BAD, the new file written; (3) the write fails (DBEDIT.EDT a
    directory): rc 13, dbs_chg still 1, DBO_BUF / DBO_N kept (the overlay stays in memory); (4) an empty overlay
    (n 0): a 24-B format 3 file."""
    L = _lib(5)
    L.dbs_save.restype = ctypes.c_int32
    r = random.Random(4345)
    cwd = os.getcwd()
    d = tempfile.mkdtemp(prefix='dbsv')
    bad = []
    try:
        os.chdir(d)
        raw = _team(r, 20, 33)
        page = bytearray(raw)
        page[76 + 38 * 4 + 30] ^= 1
        rc, nn, buf, chg = _run(L, b'', 0, page, raw)
        want = buf[:D.HDR + 44 * nn]
        ctypes.c_uint8.in_dll(L, 'dbs_chg').value = 1
        rc = L.dbs_save()
        got = open('DBEDIT.EDT', 'rb').read()
        if (rc, got, ctypes.c_uint8.in_dll(L, 'dbs_chg').value) != (0, want, 0):
            bad.append(f'(1) rc {rc} file ok {got == want} chg {ctypes.c_uint8.in_dll(L, "dbs_chg").value}')
        open('DBEDIT.EDT', 'wb').write(b'GARBAGE!')
        ctypes.c_uint8.in_dll(L, 'dbs_bad').value = 1
        rc = L.dbs_save()
        if (rc, open('DBEDIT.BAD', 'rb').read(), open('DBEDIT.EDT', 'rb').read(), ctypes.c_uint8.in_dll(L, 'dbs_bad').value) \
                != (0, b'GARBAGE!', want, 0):
            bad.append(f'(2) rc {rc} BAD {open("DBEDIT.BAD", "rb").read()[:8]!r}')
        os.remove('DBEDIT.EDT')
        os.mkdir('DBEDIT.EDT')
        ctypes.c_uint8.in_dll(L, 'dbs_chg').value = 1
        before = bytes((ctypes.c_uint8 * len(want)).in_dll(L, 'DBO_BUF'))
        rc = L.dbs_save()
        after = bytes((ctypes.c_uint8 * len(want)).in_dll(L, 'DBO_BUF'))
        if (rc, ctypes.c_uint8.in_dll(L, 'dbs_chg').value, after == before, ctypes.c_uint16.in_dll(L, 'DBO_N').value) \
                != (13, 1, True, nn):
            bad.append(f'(3) rc {rc} chg {ctypes.c_uint8.in_dll(L, "dbs_chg").value} kept {after == before}')
        os.rmdir('DBEDIT.EDT')
        e = D.pack([])
        ctypes.memmove((ctypes.c_uint8 * len(e)).in_dll(L, 'DBO_BUF'), e, len(e))
        ctypes.c_uint16.in_dll(L, 'DBO_N').value = 0
        rc = L.dbs_save()
        if (rc, open('DBEDIT.EDT', 'rb').read()) != (0, e):
            bad.append(f'(4) rc {rc}')
    finally:
        os.chdir(cwd)
    if bad:
        return False, '; '.join(bad)
    return True, (f'SAVE: DBEDIT.EDT == DBO_BUF ({nn} entries), dbs_chg 0; a refused file kept as DBEDIT.BAD; a failed '
                  f'write -> 13, the overlay kept in memory, dbs_chg 1; n 0 -> the 24-B format 4 file')


if __name__ == '__main__':
    print(test_dbsc_okdiff())
    print(test_dbsc_posnext())


def _pidmap(locs, nret=0, lineage=0xA5A5A5A5, ver=3, world=5, fmt=1):
    body = b''.join(struct.pack('<I', l)[:3] for l in locs) + bytes(41 * nret)
    return (b'PIDM' + bytes((fmt, world)) + bytes(2) + struct.pack('<IHHIII', lineage, ver, 0, len(locs), nret, D.fnv(body))
            + bytes(4) + body)


def test_dbsc_pids():
    """format 3 (dbsc-format3.md): OK on a World 2026-27 club takes each edited slot's pid from PIDMAP.W5 (loc = file
    code << 16 | ordinal << 5 | slot; LOC_NOBORN taken off; retired 0xFFFFFF skipped) and the header's lineage / pver
    from it. Red twins: a 1996-97 club, no PIDMAP, a PIDMAP of another world -> pid 0xFFFFFFFF, lineage 0."""
    r = random.Random(77)
    L = _lib(5)
    L.dbs_pids.restype = ctypes.c_int32
    f, o = 120, 4
    want = {}
    locs = []
    for pid in range(400):
        roll = r.random()
        if roll < 0.15:
            locs.append(0xFFFFFF)
        else:
            ff, oo, ss = (r.randrange(118), r.randrange(40), r.randrange(30))
            locs.append(ff << 16 | oo << 5 | ss)
    slots = list(range(16))
    r.shuffle(slots)
    for s in slots:                                     # the club's 16 records at random pids (none twice)
        pid = r.randrange(400)
        while pid in want.values() or (locs[pid] != 0xFFFFFF and (locs[pid] >> 16, locs[pid] >> 5 & 0xFF) == (f - 101, o)):
            pid = r.randrange(400)
        want[s] = pid
        locs[pid] = (f - 101) << 16 | o << 5 | s | (0x8000 if s % 5 == 0 else 0)
    for pid in range(400):                              # (no other pid on the club's slots)
        if pid not in want.values() and locs[pid] != 0xFFFFFF and (locs[pid] >> 16, locs[pid] >> 5 & 0x3FF & 0xFF) == (f - 101, o):
            locs[pid] = 0xFFFFFF
    raw = _team(r, f, o)
    page = bytearray(raw)
    edited = [1, 5, 10, 15]
    for k in edited:
        page[76 + 38 * k + 28] ^= 0x11
    d = tempfile.mkdtemp(prefix='dbpid')
    cwd = os.getcwd()
    bad = []
    try:
        os.chdir(d)
        cases = (('tmw5, PIDMAP', b'data/tmw5.120', _pidmap(locs), True),
                 ('1996-97 club', b'data/team.120', _pidmap(locs), False),
                 ('no PIDMAP', b'data/tmw5.120', None, False),
                 ('PIDMAP of world 4', b'data/tmw5.120', _pidmap(locs, world=4), False))
        for tag, name, pm, has in cases:
            if os.path.exists('data\\pidmap.w5'):
                os.remove('data\\pidmap.w5')
            if pm:
                open('data\\pidmap.w5', 'wb').write(pm)
            rc, nn, buf, chg = _run(L, bytes(24), 0, page, raw, name)
            if rc != len(edited):
                bad.append(f'{tag}: rc {rc}')
                continue
            got = {buf[24 + 44 * j + 3]: struct.unpack_from('<I', buf, 24 + 44 * j + 4)[0] for j in range(nn)}
            exp = {k: (want[k] if has else 0xFFFFFFFF) for k in edited}
            lv = struct.unpack_from('<IH', buf, 16)
            if got != exp:
                bad.append(f'{tag}: pids {got} != {exp}')
            if lv != ((0xA5A5A5A5, 3) if has else (0, 0)):
                bad.append(f'{tag}: lineage / pver {lv}')
            if buf[4] != 4 or struct.unpack_from('<I', buf, 8)[0] != 24 + 44 * nn:
                bad.append(f'{tag}: header fmt {buf[4]} len {struct.unpack_from("<I", buf, 8)[0]}')
    finally:
        os.chdir(cwd)
    if bad:
        return False, '; '.join(bad)
    return True, (f'World 2026-27 club: {len(edited)} edited slots -> their PIDMAP pids (NOBORN taken off, '
                  f'{locs.count(0xFFFFFF)} retired skipped), header lineage / pver = PIDMAP\'s; red twins: 1996-97 club, no '
                  f'PIDMAP, world-4 PIDMAP -> pid none, lineage 0')


def test_dbsc_io():
    """EXPORT / IMPORT REPLACE / MERGE (dbsc-export.md): C (dbs_export / dbs_import) == a Python model on 300 random
    pairs (current DBEDIT.EDT x an imported NAME.EDT of format 1 / 2 / 3): REPLACE = the file's entries + lineage; MERGE
    = per key, the file wins, lineage = the current file's (the file's when the current is empty); DBEDIT.EDT written ==
    DBO_BUF. Refusals leave DBO_BUF + DBEDIT.EDT byte-identical: each crafted bad file (magic, format 4, pad, length,
    count, hash, order, mask, one byte too long), the editor's own name (DBEDIT.EDT), a MERGE past 2048 (-11, refused
    whole); EXPORT: the bytes == DBO_BUF, DBEDIT / CUSTOMS refused (-2), a refused DBEDIT.EDT (dbs_bad) -> -1."""
    r = random.Random(2411)
    L = _lib(5)
    for fn in ('dbs_export', 'dbs_import', 'dbs_load'):
        getattr(L, fn).restype = ctypes.c_int32
    sel = (ctypes.c_char * 80).in_dll(L, 'SELNAME')
    buf = (ctypes.c_uint8 * 90136).in_dll(L, 'DBO_BUF')
    N = lambda: ctypes.c_uint16.in_dll(L, 'DBO_N').value          # noqa: E731

    def ents(n, pool=None):
        es, seen = [], set()
        while len(es) < n:
            e = dict(world=r.randrange(2), file=r.choice(pool or [r.randrange(256)]), ordinal=r.randrange(6),
                     slot=r.randrange(16), pid=r.choice([D.NONE_PID, r.randrange(1 << 32)]), guard=r.randrange(1 << 32),
                     mask=r.choice([1, 2, 3, 4, 7]), name=b'AB', skills=bytes(r.randrange(256) for _ in range(4)),
                     price=r.randrange(256), pos=0)
            if e['mask'] & 4:
                e['pos'] = r.randrange(1, 8)
            if D.key(e) not in seen:
                seen.add(D.key(e))
                es.append(e)
        return es

    def old(f3, fmt):
        body = f3[D.HDR:]
        return b'DBOV' + struct.pack('<HHII', fmt, len(body) // D.ENT, D.HDR12 + len(body), D.fnv(body)) + body

    def setup(cur):
        open('DBEDIT.EDT', 'wb').write(cur)
        rc = L.dbs_load()
        return rc

    d = tempfile.mkdtemp(prefix='dbio')
    cwd = os.getcwd()
    bad, stats = [], [0, 0, 0]
    try:
        os.chdir(d)
        for it in range(300):
            pool = [r.randrange(256) for _ in range(3)]
            cur_e = ents(r.randrange(0, 30), pool)
            cur = D.pack(cur_e, lineage=r.choice([0, 0x11]), pver=r.choice([0, 2]))
            imp_e = [dict(e) for e in ents(r.randrange(0, 30), pool)]
            fmt = r.choice([1, 2, 3, 4, 4])
            if fmt == 1:
                imp_e = [dict(e, mask=e['mask'] & 3 or 1, pos=0) for e in imp_e]
            imp3 = D.pack(imp_e, lineage=0x22, pver=5)
            imp = imp3 if fmt == 4 else imp3[:4] + b'\3' + imp3[5:] if fmt == 3 else old(imp3, fmt)
            open('MYDB.EDT', 'wb').write(imp)
            merge = it % 2
            setup(cur)
            sel.value = b'MYDB.EDT'
            rc = L.dbs_import(merge)
            if merge:
                m = {D.key(e): e for e in cur_e}
                m.update({D.key(e): e for e in imp_e})
                lv = D.lineage(cur) if cur_e else ((0x22, 5) if fmt >= 3 else (0, 0))
                want = D.pack(list(m.values()), *lv)
            else:
                want = D.pack(imp_e, *((0x22, 5) if fmt >= 3 else (0, 0)))
            disk = open('DBEDIT.EDT', 'rb').read()
            if rc != 0 or disk != want or bytes(buf[:len(want)]) != want or N() != (len(want) - D.HDR) // D.ENT:
                bad.append(f'it {it} merge {merge} fmt {fmt}: rc {rc} disk ok {disk == want} buf ok {bytes(buf[:len(want)]) == want}')
                break
            stats[merge] += 1
        # refusals: DBO_BUF + DBEDIT.EDT untouched
        cur = D.pack(ents(20, [7, 8]))
        good = D.pack(ents(5, [7, 9]))
        crafted = {'magic': b'XBOV' + good[4:], 'format 5': good[:4] + b'\5' + good[5:], 'pad': good[:22] + b'\1' + good[23:],
                   'length': good[:8] + struct.pack('<I', len(good) + 44) + good[12:], 'count': good[:6] + b'\x09' + good[7:],
                   'hash': good[:-1] + bytes([good[-1] ^ 1]), 'too long': good + b'\0',
                   'order': _swap(good), 'mask': _mask0(good)}
        for tag, f in crafted.items():
            for merge in (0, 1):
                setup(cur)
                before = bytes(buf[:len(cur)])
                open('MYDB.EDT', 'wb').write(f)
                sel.value = b'MYDB.EDT'
                rc = L.dbs_import(merge)
                if rc != -1 or open('DBEDIT.EDT', 'rb').read() != cur or bytes(buf[:len(cur)]) != before or N() != 20:
                    bad.append(f'{tag} merge {merge}: rc {rc}')
            stats[2] += 1
        setup(cur)
        for nm in (b'DBEDIT.EDT', b'customs.edt', b'C:\\SWOS\\CUSTOMS.EDT'):   # (CUSTOMS.EDT: the game's custom teams)
            sel.value = nm
            if L.dbs_import(0) != -2 or L.dbs_export() != -2:
                bad.append(f'reserved name {nm} not refused')
        for nm in (b'DBEDITX.EDT', b'CUSTOM.EDT'):
            sel.value = nm
            if L.dbs_export() == -2:
                bad.append(f'{nm} refused as reserved')
        big = D.pack(ents(2040, list(range(30, 60))))
        setup(big)
        open('MYDB.EDT', 'wb').write(D.pack(ents(20, list(range(100, 110)))))
        sel.value = b'MYDB.EDT'
        rc = L.dbs_import(1)
        if rc != -11 or open('DBEDIT.EDT', 'rb').read() != big or N() != 2040:
            bad.append(f'merge over the cap: rc {rc} n {N()}')
        setup(cur)
        sel.value = b'OUT.EDT'
        rc = L.dbs_export()
        if rc != 0 or open('OUT.EDT', 'rb').read() != cur:
            bad.append(f'export: rc {rc}')
        open('DBEDIT.EDT', 'wb').write(b'JUNKJUNKJUNKJUNKJUNK')
        L.dbs_load()
        if L.dbs_export() != -1:
            bad.append('export of a refused DBEDIT.EDT not refused')
    finally:
        os.chdir(cwd)
    if bad:
        return False, '; '.join(bad)
    return True, (f'{stats[0]} REPLACE + {stats[1]} MERGE (formats 1/2/3): DBEDIT.EDT == DBO_BUF == the Python model; '
                  f'{stats[2]} bad files x REPLACE/MERGE refused, nothing changed; own name -2; MERGE past 2048 -11; '
                  f'EXPORT == DBO_BUF, refused DBEDIT.EDT -> -1')


def _swap(f):
    b = bytearray(f)
    H = D.HDR
    b[H:H + 44], b[H + 44:H + 88] = b[H + 44:H + 88], b[H:H + 44]
    struct.pack_into('<I', b, 12, D.fnv(bytes(b[H:])))
    return bytes(b)


def _mask0(f):
    b = bytearray(f)
    b[D.HDR + 12] = 0
    struct.pack_into('<I', b, 12, D.fnv(bytes(b[D.HDR:])))
    return bytes(b)


def test_relon():
    """MC 24/11: STARS / DBSC / DBEDIT (+ STYLE, MC 27/11) default ON in the release recipe (modver.RELEASE_ON, buildrel.sh exports NAME=1
    unless set; tools/relon.py checks every exe's link line + band bytes; obj4check counts the linked ones as release
    bands). Host side: (1) RELEASE_ON is none of BUILD_SWITCHES (buildrel would clear it); (2) obj4check.release_on_linked
    on a log with the 3 link lines -> DBED STARS DBSC, on a log without (red twin) -> none; (3) relon.sections splits a
    synthetic 8-exe log per exe; (4) buildrel.sh exports RELEASE_ON and runs relon.py. The full twin (a plain buildrel ->
    relon OK; a release dir built without them -> relon FAIL, the old obj4check -> (c) FAIL) runs on real dirs."""
    import modver
    import obj4check
    import relon
    bad = []
    if set(modver.RELEASE_ON) & set(modver.BUILD_SWITCHES) or set(modver.RELEASE_ON) != {'DBEDIT', 'STARS', 'DBSC', 'STYLE', 'GKSK'}:
        bad.append(f'(1) RELEASE_ON {modver.RELEASE_ON}')
    lines = ['exe: DATABASE editor db_ovl (4.3, DBEDIT=1): obj4+0x2ff00..0x3077c', 'exe: stars: obj4+0x2d800..0x2e37c (x)',
             'exe: DB editor screen (4.3, DBSC=1) steps: obj4+0x31400..0x329aa',
             'exe: CPU STYLES (NEUTRO): obj4+0x30c00..0x30ff1 (1009 B)',   # (STYLE in RELEASE_ON: MC 27/11)
             'exe: KEEPER SKILLS (GKSK): obj4+0x2f200 (1048 B, 488 B left); obj1 W 0x213d4']   # (GKSK: MC 28/11)
    if set(obj4check.release_on_linked('\n'.join(lines))) != {'DBED', 'STARS', 'DBSC', 'STYLE', 'GKSK'}:
        bad.append(f'(2) linked {obj4check.release_on_linked(chr(10).join(lines))}')
    if obj4check.release_on_linked('exe: something else\nOK /x/SWOS/ITALIAN.EXE'):
        bad.append('(2) red twin: no link lines -> still linked')
    log = []
    for d in ('SWOS', 'gog'):
        for e in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
            log += (lines if e != 'GERMAN' else lines[:2]) + [f'OK /r/{d}/{e}.EXE']
    sec = relon.sections('\n'.join(log))
    if len(sec) != 8 or 'DB editor screen' in sec['SWOS/GERMAN.EXE'] or 'DB editor screen' not in sec['gog/FRENCH.EXE']:
        bad.append(f'(3) sections {sorted(sec)}')
    br = open(os.path.join(os.path.dirname(TOOLS), 'internal', 'release-tools', 'buildrel.sh')).read()
    if 'RELEASE_ON' not in br or 'tools/relon.py' not in br:
        bad.append('(4) buildrel.sh: no RELEASE_ON export / relon.py run')
    return not bad, '; '.join(bad) or ('RELEASE_ON = DBEDIT STARS DBSC STYLE GKSK (not BUILD_SWITCHES); obj4check: the 5 link lines '
                                       '-> release bands, none without (red twin); relon sections 8 exes; buildrel wired')


def _spp_hooks(c):
    """SWOS++ 1.9.2.2's 4 hooks on the file dialogs (push imm32 / ret over 6 B; measured on the English exe, row 74,
    29/11), found by pattern in the ORIGINAL obj1, not by offset: FindFiles' last letter test `cmp byte [esi+1], 'C' /
    jz` (behind D P S T H), the two dialogs' `cmp D1, '.HIL'` (after `cmp D1, '.TAC' / jz`), the `cmp D1, '.TAC' /
    jz +10` before SelFilesDrawItemDescription's `mov A0, aHigh`. -> {name: (offset, original instruction length)}."""
    import re
    lt = [m.start() for m in re.finditer(rb'\x80\x7e\x01D\x74.\x80\x7e\x01P\x74.\x80\x7e\x01S\x74.\x80\x7e\x01T\x74.'
                                         rb'\x80\x7e\x01H\x74.\x80\x7e\x01C\x74.\xeb.', c, re.S)]
    hil = [m.start() for m in re.finditer(rb'\x81\x3d....CAT\.\x74.\x81\x3d....LIH\.\x75', c, re.S)]
    tac = [m.start() for m in re.finditer(rb'\x81\x3d....CAT\.\x74\x0a\xc7\x05', c, re.S)]
    assert len(lt) == 1 and len(hil) == 2 and len(tac) == 1, ('SWOS++ hook patterns', lt, hil, tac)
    return {'C test': (lt[0] + 30, 4), 'HIL 1': (hil[0] + 12, 10), 'HIL 2': (hil[1] + 12, 10), 'TAC/aHigh': (tac[0], 10)}


def _io_apply_9c73745(p, io, lab):
    """the red twin: 9c73745's FindFiles rewrite (6 x cmp al / jz, then `jmp short not_found` at +29); HIL / DSC as now."""
    t, nf = io['LT'], io['NF']
    L = t + 38
    code = bytearray([0xEB, L - (t + 2), 0x8A, 0x46, 0x01])
    for ch in b'DPSTHC':
        k = t + len(code)
        code += bytes([0x3C, ch, 0x74, L - (k + 4)])
    k = t + len(code)
    code += bytes([0xEB, (nf - (k + 2)) & 0xFF])
    code += b'\x90' * (38 - len(code))
    p.put(1, t, bytes(code))
    p.put(1, io['JZ'] + 1, bytes([t + 2 - (io['JZ'] + 2)]))
    for h in io['HIL']:
        p.remove(1, h + 2)
        p.branch(1, h, 0xE8, 4, lab['dbs_ext'], n=10)
    d = io['DSC']
    p.remove(1, d + 2)
    p.remove(1, d + 6)
    p.branch(1, d, 0xE8, 4, lab['dbs_dsc'], n=10)


def _spp_check(exe, apply):
    """io_apply on a fresh LEPatch of `exe`; every SWOS++ hook's 6 B either stay the original bytes, or hold our whole
    replacement: one `call rel32` (5 B) + nops, so +6 is an instruction boundary and nothing after +6 up to the original
    instruction's end is a half-instruction (nops only). -> list of problems."""
    import lepatch
    import dbsc
    p = lepatch.LEPatch(exe)
    c = bytes(p.le.obj_bytes(1))
    _, sym = dbsc.sites(p)
    io = dbsc.io_sites(p, sym)
    apply(p, io, {'dbs_ext': 0x100, 'dbs_dsc': 0x200})
    bad = []
    for nm, (o, n) in _spp_hooks(c).items():
        now = bytes(p.get(1, o, max(n, 6)))
        if now[:6] == c[o:o + 6]:
            continue
        if not (now[0] == 0xE8 and now[5:] == b'\x90' * (len(now) - 5)):
            bad.append(f'{nm} @{o:#x}: {c[o:o + max(n, 6)].hex()} -> {now.hex()}')
    return bad


def test_dbsc_spp_hooks():
    """MC 29/11 (row 74 GO, condition 1): io_apply vs SWOS++'s 4 dialog hooks, located by pattern in each original exe
    (it/en/fr/de): at each hook the 6 B stay original (FindFiles' 'C' test at LT+30, the .TAC test before aHigh) or are
    wholly our `call` + nops (the two '.HIL' sites). Red twin: 9c73745's io_apply (jmp short not_found at LT+29/+30)
    FAILs on the 'C' test."""
    import dbsc
    orig = os.path.join(os.path.dirname(TOOLS), 'orig')
    bad, n = [], 0
    for lang in ('ENGLISH', 'ITALIAN', 'FRENCH', 'GERMAN'):
        exe = os.path.join(orig, lang + '.EXE')
        b = _spp_check(exe, dbsc.io_apply)
        if b:
            bad.append(f'{lang}: ' + '; '.join(b))
        red = _spp_check(exe, _io_apply_9c73745)
        if not any(x.startswith('C test') for x in red):
            bad.append(f'{lang}: red twin (9c73745) passes ({red})')
        n += 1
    return not bad, '; '.join(bad) or (f'{n} exes: SWOS++ hooks found by pattern (C test, HIL x2, TAC/aHigh); io_apply leaves '
                                       f'C test + TAC original, HIL = call + nops within 6 B; red twin 9c73745 FAILs (C test)')
