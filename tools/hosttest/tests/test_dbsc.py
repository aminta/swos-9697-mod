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
                  f'entries); 1984-85 -> -8 untouched; cap 2048 + 1 -> -11 untouched, own entry replaced at 2048 fits; '
                  f'DBO_N 0 over garbage -> a fresh format 3 file (lineage 0)')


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
                  f'write -> 13, the overlay kept in memory, dbs_chg 1; n 0 -> the 24-B format 3 file')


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
            if buf[4] != 3 or struct.unpack_from('<I', buf, 8)[0] != 24 + 44 * nn:
                bad.append(f'{tag}: header fmt {buf[4]} len {struct.unpack_from("<I", buf, 8)[0]}')
    finally:
        os.chdir(cwd)
    if bad:
        return False, '; '.join(bad)
    return True, (f'World 2026-27 club: {len(edited)} edited slots -> their PIDMAP pids (NOBORN taken off, '
                  f'{locs.count(0xFFFFFF)} retired skipped), header lineage / pver = PIDMAP\'s; red twins: 1996-97 club, no '
                  f'PIDMAP, world-4 PIDMAP -> pid none, lineage 0')
