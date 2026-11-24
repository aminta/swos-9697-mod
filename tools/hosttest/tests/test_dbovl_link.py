"""db_ovl, the load link (tools/dbovl.c -DDBO_EXE, dbedx.py; dbedit-screen-43.md section 14 step 2) on the host, with
the game's variables as a C shim: the world of the file just read and the switches.
- 'data/team.nnn' with WTPHYS < 101 -> world 0 entries; 'data/tmw5.nnn' -> world 1 entries;
- a 'team' file >= 101: base world 5 (a World-only build) -> world 1; base world 4 (1984-85) -> none (MC Q1 red twin:
  a 1984-85 load over a colliding file number stays unedited);
- DBO_N 0, DBO_RAW, DBO_KCPROBE -> the buffer untouched; DBO_MISS counts the guard misses;
- the result == dbedit.apply on the same buffer for the matching world;
- step 3, the loader (shim file layer over stdio, in a temp dir): DBEDIT.EDT read at the first team read outside a
  career, once (DBO_SRC); no file -> DBO_RC -2, nothing applied; a refused file (hash, one byte too long) -> its code,
  nothing applied; a career (gameType 4) -> no overlay (step 3b), back outside -> the file read again; DBO_SRC 0 (the
  editor's SAVE) -> the new file read;
- step 3b, the career sidecar: db_new takes DBEDIT.EDT (item = n + FNV), db_save writes <save>.DBE (= the file's bytes,
  path kept, read back), db_load reads it and the career's team reads apply it (DBEDIT.EDT changed meanwhile: the copy
  wins); item n 0 -> none; red twins: the sidecar missing -> -2, another valid sidecar -> E_ITEM, both no overlay."""
import ctypes, os, random, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
import dbedit as D

SHIM = r'''
#include <stdint.h>
uint8_t DBO_BUF[90136]; uint16_t DBO_N; uint32_t DBO_MISS; uint8_t DBO_RAW, DBO_KCPROBE;
uint8_t TEAMBUF[2 + 30 * 684]; uint8_t TEAMNAME[16] = "data/team.nnn"; uint8_t WTPHYS;
uint8_t DBO_SRC; int DBO_RC; uint16_t GAMETYPE; int OPENS, RECOVERS;
#include <stdio.h>
static FILE *fh[8];
int swe_recover(const char *n) { RECOVERS++; return 0; }
int swe_fopen_r(const char *n) { FILE *f = fopen(n, "rb"); int k; if (!f) return -2; OPENS++;
    for (k = 1; k < 8; k++) if (!fh[k]) { fh[k] = f; return k; } fclose(f); return -4; }
int swe_fread(int h, void *b, unsigned int n) { return (int)fread(b, 1, n, fh[h]); }
int swe_fclose(int h) { fclose(fh[h]); fh[h] = 0; return 0; }
uint8_t DBO_ITEM[6]; char SELNAME[80]; int SAVES;
int swe_save_atomic(const char *n, const void *b, unsigned int len) { FILE *f = fopen(n, "wb"); if (!f) return -3;
    fwrite(b, 1, len, f); fclose(f); SAVES++; return 0; }
'''


def lib(basew, extra=(), shim2=''):
    d = tempfile.mkdtemp(prefix='dbol')
    open(os.path.join(d, 'shim.c'), 'w').write(SHIM + shim2)
    out = os.path.join(d, 'l.so')
    subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-Wall', '-DDBO_EXE', '-DDBO_HOST', '-DDBO_WTPHYS', '-DDBO_BUF_SZ=90136',
                           f'-DDBO_BASEW={basew}', *extra, '-o', out, os.path.join(TOOLS, 'dbovl.c'), os.path.join(d, 'shim.c')])
    return ctypes.CDLL(out)


RISHIM = r'''
uint8_t RI_SWAPPED[8][32]; uint16_t NUMSEL; uint8_t *SELBASEV; uint8_t DBO_SLTW;
'''


def test_dbovl_riafter():
    """section 14 step 4 (MC (ii)): db_ovl_after, after ripool's ri_after: the overlay on the career cache's records
    of the swapped slots only (RI_SWAPPED of the pooled file, the career's world), as dbedit.apply on each; an unswapped
    record, another file's, a career of another world, DBO_SRC != 2 (no career copy) -> untouched (red twins)."""
    import dbedit as D
    r = random.Random(7)
    L = lib(5, ('-DDBO_RIN=2', '-DDBO_RIF=161,120', '-DDBO_RIW=5,5'), RISHIM)
    recs = []
    for f, o in ((120, 3), (120, 4), (161, 3), (119, 3)):
        rec = bytearray(r.randrange(256) for _ in range(D.TEAM))
        rec[0], rec[1] = f, o
        recs.append(bytes(rec))
    es = []
    for rec in recs:
        g = D.guard(rec[D.PL0 + 2 * D.PL:D.PL0 + 3 * D.PL])
        es.append(dict(world=1, file=rec[0], ordinal=rec[1], slot=2, guard=g, mask=1, name=b'RIAFTER'))
    es.sort(key=D.key)
    ovl = D.pack(es)
    cache = (ctypes.c_uint8 * (D.TEAM * len(recs)))()
    bad = []

    def run(sltw, src, swapped):
        ctypes.memmove(cache, b''.join(recs), D.TEAM * len(recs))
        ctypes.memmove(ctypes.addressof(v(L, 'DBO_BUF')), ovl, len(ovl))
        v(L, 'DBO_N', ctypes.c_uint16).value = len(es)
        v(L, 'DBO_SRC').value = src
        v(L, 'DBO_SLTW').value = sltw
        v(L, 'NUMSEL', ctypes.c_uint16).value = len(recs)
        ctypes.c_void_p.in_dll(L, 'SELBASEV').value = ctypes.addressof(cache)
        sw = ctypes.addressof(v(L, 'RI_SWAPPED'))
        ctypes.memset(sw, 0, 8 * 32)
        for fi, slot in swapped:
            ctypes.memmove(sw + fi * 32 + (slot >> 3), bytes([1 << (slot & 7)]), 1)
        L.db_ovl_after()
        return [bytes(cache[D.TEAM * k:D.TEAM * (k + 1)]) for k in range(len(recs))]
    ap = lambda rec: D.apply(b'\0\1' + rec, 1, D.read(ovl)[1])[0][2:]      # noqa: E731
    got = run(5, 2, [(1, 3), (0, 3)])                           # (file 120 slot 3, file 161 slot 3 swapped)
    want = [ap(recs[0]), recs[1], ap(recs[2]), recs[3]]
    if got != want:
        bad.append('swapped slots: ' + str([k for k in range(4) if got[k] != want[k]]))
    if got[0] == recs[0]:
        bad.append('the swapped record unchanged (no edit to see)')
    if run(0, 2, [(1, 3), (0, 3)]) != recs:
        bad.append('another world: records changed')
    if run(5, 1, [(1, 3), (0, 3)]) != recs:
        bad.append('DBO_SRC 1 (no career copy): records changed')
    if run(5, 2, []) != recs:
        bad.append('nothing swapped: records changed')
    if bad:
        return False, '; '.join(bad)
    return True, 'swapped records of the career world edited as dbedit.apply; unswapped / other file / other world / no copy untouched'


def v(L, name, t=ctypes.c_uint8):
    return t.in_dll(L, name)


def setup(L, team, ovl, name=b'data/team.nnn', phys=20, raw=0, kc=0, gt=0):
    """the team buffer + DBEDIT.EDT = ovl (None: no file) in the cwd, DBO_SRC 0 (read at the next team read)"""
    ctypes.memmove(ctypes.addressof(v(L, 'TEAMBUF')), team, len(team))
    if ovl is None:
        if os.path.exists('DBEDIT.EDT'):
            os.remove('DBEDIT.EDT')
    else:
        open('DBEDIT.EDT', 'wb').write(ovl)
    v(L, 'DBO_SRC').value = 0
    v(L, 'GAMETYPE', ctypes.c_uint16).value = gt
    v(L, 'DBO_MISS', ctypes.c_uint32).value = 0
    ctypes.memmove(ctypes.addressof(ctypes.c_uint8.in_dll(L, 'TEAMNAME')), name + b'\0', len(name) + 1)
    ctypes.c_uint8.in_dll(L, 'WTPHYS').value = phys
    ctypes.c_uint8.in_dll(L, 'DBO_RAW').value = raw
    ctypes.c_uint8.in_dll(L, 'DBO_KCPROBE').value = kc
    ctypes.c_uint32.in_dll(L, 'DBO_MISS').value = 0


def result(L, n):
    return ctypes.string_at(ctypes.addressof(ctypes.c_uint8.in_dll(L, 'TEAMBUF')), n), ctypes.c_uint32.in_dll(L, 'DBO_MISS').value


def test_dbovl_link():
    old = os.getcwd()
    os.chdir(tempfile.mkdtemp(prefix='dbolf'))
    try:
        return _run()
    finally:
        os.chdir(old)


def _run():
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
    # step 3, the loader
    rc = lambda: v(L4, 'DBO_RC', ctypes.c_int).value
    opens = lambda: v(L4, 'OPENS', ctypes.c_int).value
    for ovl_bad, code, why in ((None, -2, 'no file'), (ovl[:-1] + bytes([ovl[-1] ^ 1]), D.E_HASH, 'hash'),
                               (ovl + b'\0', D.E_FLEN, 'one byte too long')):
        setup(L4, team, ovl_bad)
        L4.db_ovl()
        if (result(L4, len(team))[0], rc(), v(L4, 'DBO_N', ctypes.c_uint16).value) != (team, code, 0):
            bad.append(f'loader {why}: rc {rc()} (want {code}) or buffer changed')
    setup(L4, team, ovl)
    o0 = opens()
    L4.db_ovl()
    def setup_team():
        ctypes.memmove(ctypes.addressof(v(L4, 'TEAMBUF')), team, len(team))
        v(L4, 'DBO_MISS', ctypes.c_uint32).value = 0
    os.remove('DBEDIT.EDT')
    setup_team()
    L4.db_ovl()
    if (result(L4, len(team)), opens() - o0, rc()) != (want[0], 1, 0):
        bad.append(f'loader: not read once ({opens() - o0} opens, rc {rc()}) or result differs')
    v(L4, 'GAMETYPE', ctypes.c_uint16).value = 4                # a new career's club picker (before db_new): the file
    setup_team()
    L4.db_ovl()
    if result(L4, len(team)) != want[0] or v(L4, 'DBO_SRC').value != 1 or opens() - o0 != 1:
        bad.append('career before db_new: not the main file, or read again')
    v(L4, 'DBO_SRC').value = 2                                  # (db_load of an old .CAR: its own copy, none)
    v(L4, 'DBO_N', ctypes.c_uint16).value = 0
    setup_team()
    L4.db_ovl()
    if result(L4, len(team))[0] != team:
        bad.append('career with its own copy empty: overlay applied')
    open('DBEDIT.EDT', 'wb').write(ovl)
    v(L4, 'GAMETYPE', ctypes.c_uint16).value = 0                # back outside: the file again
    setup_team()
    L4.db_ovl()
    if result(L4, len(team)) != want[0] or opens() - o0 != 2:
        bad.append('after the career: the file not read again')
    es2 = [dict(e, name=b'SAVED') for e in es]                  # the editor's SAVE: a new file + DBO_SRC 0
    ovl2 = D.pack(es2)
    open('DBEDIT.EDT', 'wb').write(ovl2)
    v(L4, 'DBO_SRC').value = 0
    setup_team()
    L4.db_ovl()
    if result(L4, len(team)) != D.apply(team, 0, D.read(ovl2)[1]):
        bad.append('after SAVE (DBO_SRC 0): the new file not applied')
    # step 3b, the career sidecar
    L = L4
    item = lambda: bytes(ctypes.string_at(ctypes.addressof(v(L, 'DBO_ITEM')), 6))
    setsel = lambda nm: ctypes.memmove(ctypes.addressof(v(L, 'SELNAME', ctypes.c_char)), nm + b'\0', len(nm) + 1)
    open('DBEDIT.EDT', 'wb').write(ovl)
    v(L, 'GAMETYPE', ctypes.c_uint16).value = 4
    L.db_new()
    if item() != struct.pack('<HI', len(es), struct.unpack_from('<I', ovl, 12)[0]):
        bad.append(f'db_new: item {item().hex()}')
    os.makedirs('SV', exist_ok=True)
    for nm, side in ((b'CARRIERA.CAR', 'CARRIERA.DBE'), (b'SV\\X.CAR'.replace(b'\\', b'/'), 'SV/X.DBE'), (b'NOEXT', 'NOEXT.DBE')):
        setsel(nm)
        L.db_save()
        if not os.path.exists(side) or open(side, 'rb').read() != ovl or rc() != 0:
            bad.append(f'db_save {nm}: {side} missing / differs (rc {rc()})')
    setsel(b'CARRIERA.CAR')
    open('DBEDIT.EDT', 'wb').write(ovl2)                       # (the main file changed: the career keeps its copy)
    v(L, 'DBO_SRC').value = 0
    L.db_load()
    setup_team()
    L.db_ovl()
    if result(L, len(team)) != want[0] or rc() != 0:
        bad.append(f'db_load: the sidecar not applied in the career (rc {rc()})')
    keep = item()
    ctypes.memset(ctypes.addressof(v(L, 'DBO_ITEM')), 0, 6)    # an old .CAR (no item): none
    L.db_load()
    setup_team()
    L.db_ovl()
    if result(L, len(team))[0] != team:
        bad.append('item n 0: overlay applied')
    ctypes.memmove(ctypes.addressof(v(L, 'DBO_ITEM')), keep, 6)
    os.rename('CARRIERA.DBE', 'CARRIERA.BAK')                  # red twin: the sidecar missing
    L.db_load()
    setup_team()
    L.db_ovl()
    if result(L, len(team))[0] != team or rc() != -2:
        bad.append(f'sidecar missing: overlay applied or rc {rc()}')
    open('CARRIERA.DBE', 'wb').write(ovl2)                     # red twin: another valid file != the item
    L.db_load()
    setup_team()
    L.db_ovl()
    if result(L, len(team))[0] != team or rc() != 12:
        bad.append(f'sidecar != item: overlay applied or rc {rc()}')
    if bad:
        return False, '; '.join(bad)
    return True, ('team<101 -> world 0, tmw5 -> world 1, team>=101 base 5 -> world 1, base 4 (1984-85) -> none (red twin), '
                  'raw / kc_probe / N=0 untouched; C == dbedit.apply, guard misses counted; loader: no file -2, hash / too long '
                  'refused, read once, new career picker -> the file, a career with an empty copy -> none, re-read after it and after SAVE; sidecar: new / save (3 names) / load '
                  'round trip, the copy wins over a changed DBEDIT.EDT, old .CAR none, red twins missing -2 / != item 12')
