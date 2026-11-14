"""4.3 MARKET.BIN (MC 13/11 option B): the blob (tools/cpumarket/mkmarketbin.py) and the exe's own loader
(tools/mkthook.c mkt_load over tools/swefile.c, linked by cobj.link) in Unicorn (tools/cpumarket/sm_run_blob.py's
Host: a read-only DOS for int 21h).
- the build is deterministic (same objects = the same bytes) and refuses what the loader could not place: a call out
  of the blob (ld.lld), a relocation type other than R_386_32 / PC32 (a -fPIC object's GOT relocations);
- the loader: the table relocated (every site = base + its linked value), the .bss zeroed, *used = image + .bss;
- every refusal is the "market off" path, never a crash: no file, a short header, a cut image or relocation table,
  a byte too many, a bad tag / format, another ABI version, a corrupt byte (FNV), relocations out of order or past
  the image (with a valid FNV), a table of another size / version (valid FNV), too little room;
- one market-check run through the blob is exact against the engine's golden (the full set: blobcheck.sh).
Needs the engine checkout (SCE_DIR, default ~/sce-wt/market): SKIP without it."""
import gzip
import os
import re
import struct
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
import mkmarketbin  # noqa: E402
import sm_run_blob as B  # noqa: E402
import oracle_i as O  # noqa: E402

E = {v: k for k, v in B.MKT_ERR.items()}
_H = open(os.path.join(TOOLS, 'swce_market', 'swosmarket.h')).read()
ABI = int(re.search(r'#define SM_ABI_VERSION (\d+)u', _H).group(1))           # (the vendored header's = the loader's)
NSZ = re.search(r'#define SM_ABI_SIZES \{(.*?)\}', _H, re.S).group(1).count('sizeof')
ABI_HASH = 8 + 2 * NSZ + 4 * 14                 # SmAbi.hash: abi, size, sz[NSZ], then init .. compact (14 pointers)
SEASON_AT = 84                                  # SmWorld.season (i486 offset; MktCtx.w at +4)


def _have():
    return os.path.isfile(os.path.join(B.SCE, 'market/sm_abi.c'))


_LOADER = None


def _host():
    global _LOADER
    if _LOADER is None:
        _LOADER = B.loader_image()
    return B.Host(B.market_bin(), _LOADER)


def _fix_fnv(b):
    b = bytearray(b)
    struct.pack_into('<I', b, 16, mkmarketbin.fnv1a(bytes(b[32:])))
    return bytes(b)


def test_mktbin_build_deterministic():
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    objs = mkmarketbin.objects(B.SCE)
    a, ia = mkmarketbin.build(mkmarketbin.link(objs))
    b, ib = mkmarketbin.build(mkmarketbin.link(list(objs)))
    assert a == b and ia == ib, 'two builds of the same objects differ'
    assert a[:4] == b'SMKT' and ia['abi'] == ABI and ia['image'] + ia['bss'] <= mkmarketbin.BLOB_MAX
    assert list(ia['symbols'])[0] == 'sm_abi' or ia['symbols']['sm_abi'] == 0
    return True, f'{len(a)} B, image {ia["image"]} + .bss {ia["bss"]}, {ia["relocations"]} relocations, FNV {ia["fnv"]}'


def test_mktbin_build_refusals():
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    objs = mkmarketbin.objects(B.SCE)
    out = []
    with tempfile.TemporaryDirectory() as t:
        for name, src, flags in (('a call out of the blob', 'int host_fn(int); int f(int x) { return host_fn(x); }', []),
                                 ('GOT relocations (-fPIC)', 'int g; int *f(void) { return &g; }', ['-fPIC'])):
            c, o = os.path.join(t, 'x.c'), os.path.join(t, 'x.o')
            open(c, 'w').write('__attribute__((used)) ' + src + '\n')
            subprocess.run(['clang', '-target', 'i686-unknown-none-elf', '-march=i486', '-ffreestanding', '-Os',
                            '-ffunction-sections', '-fdata-sections', *flags, '-c', c, '-o', o], check=True)
            try:
                elf = mkmarketbin.link(objs + [o, '--undefined=f'])      # (f kept by --gc-sections)
                mkmarketbin.build(elf)
            except SystemExit as e:
                out.append(f'{name}: refused ({str(e).splitlines()[0][:60]})')
                continue
            raise AssertionError(f'{name}: built')
    return True, '; '.join(out)


def test_mktbin_loader_ok():
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    h = _host()
    blob = open(B.market_bin(), 'rb').read()
    img, bss, _, nrel = struct.unpack_from('<IIII', blob, 8)
    h.uc.mem_write(B.ALLOC_AT, b'\xAA' * (img + bss + 64))     # (the .bss must come out zeroed)
    r, abi, used = h.load()
    assert r == 0, B.MKT_ERR.get(r, r)
    assert abi == B.ALLOC_AT and used == (img + bss + 15) & ~15, (hex(abi), used)
    mem = h.rd(B.ALLOC_AT, img)
    rel = set(struct.unpack_from(f'<{nrel}I', blob, 32 + img))
    for o in rel:
        lv, = struct.unpack_from('<I', blob, 32 + o)
        got, = struct.unpack_from('<I', mem, o)
        assert got == B.ALLOC_AT + lv, (hex(o), hex(got), hex(lv))
    plain = [o for o in range(img) if not any(r <= o < r + 4 for r in rel)]
    assert all(mem[o] == blob[32 + o] for o in plain), 'a byte outside the relocation sites changed'
    assert h.rd(B.ALLOC_AT + img, used - img) == bytes(used - img), '.bss / tail not zeroed'
    ver, size = struct.unpack_from('<II', mem, 0)
    return True, f'table at {abi:#x}: ABI {ver}, {size} B; {nrel} sites relocated, {used} B used'


def test_mktbin_loader_refusals():
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    good = open(B.market_bin(), 'rb').read()
    img, bss, _, nrel = struct.unpack_from('<IIII', good, 8)
    relat = 32 + img
    cases = []

    def case(name, data, want, cap=B.ALLOC_CAP, missing=False):
        h = _host()
        if missing:
            nm = h.put_str(b'MARKET.BIN')
            out = h.put_str(bytes(8))
            r = h.call(h.lsyms['mkt_load'], nm, B.ALLOC_AT, cap, out, out + 4)
        else:
            r, _, _ = h.load(data=data, cap=cap)
        assert r == E[want], f'{name}: {B.MKT_ERR.get(r, r)}, {want} wanted'
        cases.append(name)

    case('no file', None, 'MKT_E_OPEN', missing=True)
    case('a short header', good[:20], 'MKT_E_SHORT')
    case('the image cut', good[:32 + img // 2], 'MKT_E_SHORT')
    case('the relocations cut', good[:len(good) - 2], 'MKT_E_SHORT')
    case('a byte too many', good + b'\0', 'MKT_E_LONG')
    case('another tag', b'SMKX' + good[4:], 'MKT_E_HEAD')
    case('another format', good[:4] + struct.pack('<H', 2) + good[6:], 'MKT_E_HEAD')
    case(f'an older ABI version ({ABI - 1})', good[:6] + struct.pack('<H', ABI - 1) + good[8:], 'MKT_E_ABI')
    case(f'a newer ABI version ({ABI + 1})', good[:6] + struct.pack('<H', ABI + 1) + good[8:], 'MKT_E_ABI')
    case('an image over SM_BLOB_MAX', good[:8] + struct.pack('<I', 49 * 1024) + good[12:], 'MKT_E_HEAD')
    for at in (32 + 0x100, 32 + img - 1, relat + 4 * (nrel // 2)):
        b = bytearray(good)
        b[at] ^= 0x10
        case(f'a corrupt byte at {at:#x}', bytes(b), 'MKT_E_FNV')
    b = bytearray(good)
    r0, r1 = struct.unpack_from('<II', b, relat)
    struct.pack_into('<II', b, relat, r1, r0)
    case('relocations out of order (valid FNV)', _fix_fnv(b), 'MKT_E_REL')
    b = bytearray(good)
    struct.pack_into('<I', b, relat + 4 * (nrel - 1), img - 2)
    case('a relocation past the image (valid FNV)', _fix_fnv(b), 'MKT_E_REL')
    b = bytearray(good)
    struct.pack_into('<I', b, 32, ABI + 1)
    case('the table\'s own version (valid FNV)', _fix_fnv(b), 'MKT_E_TABLE')
    b = bytearray(good)
    struct.pack_into('<H', b, 32 + 8, struct.unpack_from('<H', b, 32 + 8)[0] + 4)
    case('another SmWorld size in the table (valid FNV)', _fix_fnv(b), 'MKT_E_TABLE')
    case('too little room', good, 'MKT_E_ROOM', cap=img)
    return True, f'{len(cases)} cases, each the "market off" code: ' + ', '.join(cases)


def test_mktbin_sm_run_exact():
    """one of market-check's runs through the blob (calm-s1, 20 seasons): trace + moves = the engine's goldens"""
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    s = os.path.join(B.SCE, 'tests/market/sample')
    with tempfile.TemporaryDirectory() as t:
        mv, tr = os.path.join(t, 'm.tsv'), os.path.join(t, 't.tsv')
        r = subprocess.run([os.path.join(TOOLS, 'cpumarket', 'sm_run_blob.sh'), os.path.join(s, 'world.smw'),
                            os.path.join(s, 'tables-calm-s1.smt'), 'calm', '1', mv, tr],
                           capture_output=True, text=True, env=dict(os.environ, SCE_DIR=B.SCE))
        assert r.returncode == 0, r.stderr[-400:]
        assert open(tr, 'rb').read() == open(os.path.join(s, 'golden-trace-calm-s1.tsv'), 'rb').read(), 'trace'
        assert open(mv, 'rb').read() == gzip.open(os.path.join(s, 'golden-moves-calm-s1.tsv.gz')).read(), 'moves'
        n = sum(1 for _ in open(mv))
    return True, f'calm-s1 through MARKET.BIN: {n} moves + the trace = the golden ({r.stderr.strip().splitlines()[-1][8:70]}...)'


# ---- the career start (mkt_start: DPMI block, MARKET.BIN, SMW5.DAT, PIDMAP.W5, sm_init through the table) ---------
WORLD = os.environ.get('CPUM_WORLD', os.path.expanduser('~/swos-mod/internal/world2526/world5tm-403c19'))
W5DATA = os.environ.get('PIDMAP_DATA', os.path.expanduser('~/swos-mod/c/PIDPROBE/SWOS/DATA'))
GOLDEN_INIT = os.path.join(B.SCE, 'build/market-world/data/golden-trace-calm-s1.tsv')
_W5 = None


def _w5():
    """{name: bytes} of the DATA files a market career start reads: MARKET.BIN, SMW5.DAT (mksmw5 over WORLD and a
    copy of W5DATA's team files with a v1 PIDMAP.W5), PIDMAP.W5"""
    global _W5
    if _W5 is None:
        import glob
        import shutil
        import mksmw5
        import pidmap
        with tempfile.TemporaryDirectory() as t:
            for f in glob.glob(os.path.join(W5DATA, '*')):
                if os.path.basename(f).upper().startswith(('TMW5.', 'XTW5.', 'RS5')):
                    shutil.copy(f, t)
            reg, _ = pidmap.update(None, pidmap.world_rows(WORLD), 5)
            open(os.path.join(t, 'PIDMAP.W5'), 'wb').write(pidmap.pidmap_bytes(reg))
            smw5, _ = mksmw5.build(WORLD, t)
            smw5b, _ = mksmw5.build(WORLD, t)
            assert smw5 == smw5b, 'SMW5.DAT: two builds of the same data differ'
            _W5 = {'MARKET.BIN': open(B.market_bin(), 'rb').read(), 'SMW5.DAT': smw5,
                   'PIDMAP.W5': open(os.path.join(t, 'PIDMAP.W5'), 'rb').read()}
            _W5['src'] = {os.path.basename(f).upper(): open(f, 'rb').read() for f in glob.glob(os.path.join(t, '*'))
                          if os.path.basename(f).upper().startswith(('TMW5.', 'XTW5.', 'RS5'))}
    return {k: v for k, v in _W5.items() if k != 'src'}


def _w5_all():
    """_w5() + the team / XTRA / pool files the record fetch reads"""
    _w5()
    return dict(_w5(), **_W5['src'])


def _have_w5():
    return _have() and os.path.isdir(WORLD) and os.path.isdir(W5DATA)


def _hash(h, x):
    abi = h.u32(x)
    out = h.put_str(bytes(8))
    h.call(h.u32(abi + ABI_HASH), x + 4, out, out + 4)      # (SmAbi.hash; MktCtx.w at +4)
    return h.u32(out), h.u32(out + 4)


def test_mktbin_start_exact():
    """the exe's career start on World 2026-27 (SMW5.DAT built twice: the same bytes) gives sm_run's init hashes"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    h = _host()
    r, x = h.start(_w5(), seed=1, profile=1)
    assert r == 0 and x, (B.MKT_ERR.get(r, r), h.u32(h.lsyms['mkt_line']))
    hp, hc = _hash(h, x)
    msg = f'init hashes {hp:08x} {hc:08x}'
    if os.path.exists(GOLDEN_INIT):
        g = open(GOLDEN_INIT).readline().split('\t')
        assert g[0] == 'init' and (int(g[3], 16), int(g[4], 16)) == (hp, hc), (g, msg)
        msg += ' = the engine\'s World 2026-27 golden (calm, seed 1)'
    else:
        msg += ' (no engine golden to compare: build/market-world)'
    assert h.dpmi_allocs == 1 and h.dpmi_block is not None
    return True, msg


def test_mktbin_start_season():
    """the fallback's restart (MC 13/11 S2): mkt_start at season 3 = oracle_i's World(start=3) init hashes (the shipped
    world, ages advanced to season 3: the clubs' money / brands move, the players do not); season 1 = start(1)'s"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for season in (1, 3):
        h = _host()
        r, x = h.start(_w5(), seed=1, profile=1, season=season)
        assert r == 0 and x, (season, B.MKT_ERR.get(r, r))
        got = _hash(h, x)
        want = O.World(1, 'calm', WORLD, start=season).hashes()
        assert got == tuple(want), (season, [f'{v:08x}' for v in got], [f'{v:08x}' for v in want])
        assert h.u32(x + 4 + SEASON_AT) == season, h.u32(x + 4 + SEASON_AT)
        out.append(f'season {season} {got[0]:08x} {got[1]:08x}')
    h = _host()
    r, _ = h.start(_w5(), seed=1, profile=1, season=0)
    assert r == E['MKT_E_INIT'], B.MKT_ERR.get(r, r)
    return True, ', '.join(out) + ' = oracle_i World(start=S); season 0: MKT_E_INIT'


def test_mktbin_start_chunks():
    """SMW5.DAT through the blob's SMW1 stream with DOS reads cut to 1, 7 and 8192 bytes (the exe feeds what each read
    returns; its own window is 4 KB): the same init hashes as whole-window reads (MC 13/11 option b)"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    files = _w5()
    got = []
    for k in (None, 8192, 7, 1):
        h = _host()
        if k:
            h.read_max['DATA\\SMW5.DAT'] = k
        r, x = h.start(files, seed=1, profile=1)
        assert r == 0 and x, (k, B.MKT_ERR.get(r, r), h.u32(h.lsyms['mkt_line']))
        got.append(_hash(h, x))
    assert len(set(got)) == 1, got
    return True, f'DOS reads of 4096 (the window), 8192, 7 and 1 bytes: the same init hashes {got[0][0]:08x} {got[0][1]:08x}'


def _records(h, c):
    """the exe's mkt_records(c): (n or MKT_E_*, where, [pid], [rec], got)"""
    where, pids, recs, got = (h.put_str(bytes(k)) for k in (4, 4 * 32, 38 * 32, 4))
    n = h.call(h.lsyms['mkt_records'], c, where, pids, recs, got)
    n = n - (1 << 32) if n >= 1 << 31 else n
    if n < 0:
        return n, 0, [], [], 0
    return (n, h.u32(where), [h.u32(pids + 4 * j) for j in range(n)],
            [h.rd(recs + 38 * j, 38) for j in range(n)], h.u32(got))


def test_mktbin_records():
    """h3's record fetch: a club's players' 38-B records by pid from the shipped team / XTRA / pool files (PIDMAP
    locs) = pidmap.record_reader's, for pool clubs, clubs with XTRA players and a spread of the rest; the club map
    entry = SMW5's"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mksmw5
    import pidmap
    files = _w5_all()
    h = _host()
    r, x = h.start(files)
    assert r == 0, B.MKT_ERR.get(r, r)
    smw5, pm = files['SMW5.DAT'], files['PIDMAP.W5']
    nc, npid = struct.unpack_from('<I', smw5, 16)[0], struct.unpack_from('<I', pm, 16)[0]
    cm = 32 + mksmw5.FILE_ENTRY * mksmw5.SLOTS
    with tempfile.TemporaryDirectory() as t:
        for k, v in _W5['src'].items():
            open(os.path.join(t, k), 'wb').write(v)
        ref = pidmap.record_reader(t, 5)
        pool = [c for c in range(nc) if smw5[cm + 4 * c] >= 128][:4]
        clubs = pool + list(range(0, nc, 97)) + [nc - 1]
        seen = {'records': 0, 'XTRA': 0, 'pool': 0, 'none': 0}
        for c in clubs:
            n, where, pids, recs, got = _records(h, c)
            assert n >= 0, (c, B.MKT_ERR.get(n, n), h.u32(h.lsyms['mkt_line']))
            code, o = struct.unpack_from('<BxH', smw5, cm + 4 * c)
            assert where == code << 16 | o, (c, hex(where))
            for j, pid in enumerate(pids):
                loc = int.from_bytes(pm[32 + 3 * pid:35 + 3 * pid], 'little') if pid < npid else 0xFFFFFF
                want = ref(loc) if loc != 0xFFFFFF else None
                assert bool(got >> j & 1) == (want is not None), (c, j, pid, hex(loc))
                if want is not None:
                    assert recs[j] == want, (c, j, pid)
                    seen['records'] += 1
                    seen['XTRA'] += (loc & 31) >= 16
                    seen['pool'] += (loc >> 16) >= 128
                else:
                    seen['none'] += 1
    assert seen['XTRA'] and seen['pool'], seen
    return True, (f"{len(clubs)} clubs: {seen['records']} records = record_reader's ({seen['XTRA']} from XTRA blocks, "
                  f"{seen['pool']} from pools), {seen['none']} without one")


def test_mktbin_records_refusals():
    """the record fetch after a half-applied update or a missing file: MKT_E_SRC (the market off), never a wrong
    record; a club past nc: MKT_E_PID"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mksmw5
    files = _w5_all()
    smw5 = files['SMW5.DAT']
    cm = 32 + mksmw5.FILE_ENTRY * mksmw5.SLOTS
    code = smw5[cm]                                             # (club 0's own team file)
    tm = f'TMW5.{101 + (code & 127):03d}' if code < 128 else f'RS5{101 + (code & 127):03d}.DAT'
    cases = []

    def case(name, want, edit=None, drop=None, c=0):
        h = _host()
        r, _ = h.start(files)
        assert r == 0
        if drop:
            del h.dos_files['DATA\\' + drop]
        if edit:
            k, at = edit
            b = bytearray(h.dos_files['DATA\\' + k])
            b[at] ^= 0x01
            h.dos_files['DATA\\' + k] = bytes(b)
        n = _records(h, c)[0]
        assert n == E[want], f'{name}: {B.MKT_ERR.get(n, n)}, {want} wanted'
        cases.append(name)

    case('SMW5 club map changed after the start', 'MKT_E_SRC', edit=('SMW5.DAT', cm + 1))
    case('SMW5 a file slot changed after the start', 'MKT_E_SRC', edit=('SMW5.DAT', 40))
    case('PIDMAP.W5 changed', 'MKT_E_SRC', edit=('PIDMAP.W5', 100))
    case(f'{tm} changed', 'MKT_E_SRC', edit=(tm, 5))
    case(f'{tm} missing', 'MKT_E_SRC', drop=tm)
    case('a club past nc', 'MKT_E_PID', c=1 << 20)
    return True, f'{len(cases)} cases: ' + ', '.join(cases)


def test_mktbin_start_refusals():
    """every bad input = an MKT_E_* code, the DPMI block given back, mkt_ctx 0"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    good = _w5()
    cases = []

    def case(name, want, edit=None, drop=None, fail_alloc=False):
        files = dict(good)
        if drop:
            del files[drop]
        if edit:
            k, at = edit
            b = bytearray(files[k])
            b[at] ^= 0x01
            files[k] = bytes(b)
        h = _host()
        h.dpmi_fail = fail_alloc
        r, x = h.start(files)
        assert r == E[want] and x == 0, f'{name}: {B.MKT_ERR.get(r, r)} (line {h.u32(h.lsyms["mkt_line"])}), {want} wanted'
        assert h.dpmi_block is None and h.dpmi_frees == h.dpmi_allocs, f'{name}: the block was not given back'
        cases.append(name)

    case('no DPMI memory', 'MKT_E_ALLOC', fail_alloc=True)
    case('no MARKET.BIN', 'MKT_E_OPEN', drop='MARKET.BIN')
    case('no SMW5.DAT', 'MKT_E_SMW', drop='SMW5.DAT')
    case('no PIDMAP.W5', 'MKT_E_SRC', drop='PIDMAP.W5')
    n = len(good['SMW5.DAT'])
    case('SMW5 another tag', 'MKT_E_SMW', edit=('SMW5.DAT', 0))
    case('SMW5 a source table byte', 'MKT_E_SMW', edit=('SMW5.DAT', 40))
    case('SMW5 a player byte', 'MKT_E_SMW', edit=('SMW5.DAT', n - 5))
    case('PIDMAP.W5 not the one SMW5 was built from', 'MKT_E_SRC', edit=('PIDMAP.W5', 100))
    b = good['SMW5.DAT']
    good2 = dict(good, **{'SMW5.DAT': b[:-1]})
    h = _host()
    r, _ = h.start(good2)
    assert r == E['MKT_E_SMW'] and h.dpmi_block is None
    cases.append('SMW5 cut by a byte')
    h = _host()
    r, _ = h.start(dict(good, **{'SMW5.DAT': b + b'\0'}))
    assert r == E['MKT_E_SMW'] and h.dpmi_block is None
    cases.append('SMW5 a byte too many')
    h = _host()
    r, _ = h.start(dict(good, **{'SMW5.DAT': b[:20]}))
    assert r == E['MKT_E_SMW'] and h.dpmi_block is None
    cases.append('SMW5 cut in its header')
    return True, f'{len(cases)} cases: ' + ', '.join(cases)


def test_mktbin_start_no_leak():
    """3 career starts in a row (a new career, a load, another load) and an exit: one block at a time, all freed
    (the DOS here refuses a 2nd 0501h before the 0502h: a leak would fail the next start)"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    h = _host()
    files = _w5()
    hashes = []
    for k in range(3):
        r, x = h.start(files, seed=1)
        assert r == 0, (k, B.MKT_ERR.get(r, r))
        hashes.append(_hash(h, x))
    h.call(h.lsyms['mkt_stop'])
    assert h.dpmi_allocs == 3 and h.dpmi_frees == 3 and h.dpmi_block is None, (h.dpmi_allocs, h.dpmi_frees)
    assert h.u32(h.lsyms['mkt_ctx']) == 0 and len(set(hashes)) == 1
    return True, '3 starts + mkt_stop: 3 x 0501h, 3 x 0502h, the same init hashes each time'


# ---- skills from q (MC 13/11, the h3 ruling): sm_q_skills / sm_gen_pos = oracle_i's = the game's cseg_56B30 ---------
ORIG = os.path.join(TOOLS, '..', 'orig')


def _tmpl(lang='ITALIAN'):
    """the exe's skill tables, found as trial.sites + t3 find them: (clamp = cseg_56B30's obj1 offset, the dseg
    registers, the 544 B: dseg_17A184's masks + dseg_17A1A4's templates, contiguous)"""
    import re
    import sacups
    import trial
    from lepatch import LEPatch
    p = LEPatch(os.path.join(ORIG, lang + '.EXE'))
    s = trial.sites(p)
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    pk = lambda a: re.escape(struct.pack('<I', a))
    ms = [m.start(1) for m in re.finditer(rb'\xc7\x05' + pk(r['A0']) + rb'(....)', d1[s['clamp']:s['clamp'] + 0x100],
                                          re.S)]
    tpl, tpb = (p.target(1, s['clamp'] + x) for x in ms[:2])
    assert tpl[0] == tpb[0] == 2 and tpl[1] == tpb[1] + 32, (tpl, tpb)
    return s['clamp'], r, bytes(p.le.obj_bytes(2)[tpb[1]:tpb[1] + O.TMPL_SIZE])


def _olds(tmpl):
    """real players from the original TEAM files: up to 3 per (position, his value's level 0..16), as pos, skills[4],
    value; a (position, level) pair no file has: that position's first player with his value set to 3 x the level
    (49 for 16), so every L0 -> L1 is covered. And the number of those filled pairs"""
    import glob
    got = {}
    for f in sorted(glob.glob(os.path.join(ORIG, 'DATA', 'TEAM.*'))):
        b = open(f, 'rb').read()
        for o in range(b[0] << 8 | b[1]):
            for sl in range(16):
                at = 2 + o * 684 + 76 + 38 * sl
                rec = b[at:at + 38]
                if len(rec) < 38 or not rec[3]:
                    continue
                pos, val = rec[26] >> 5, rec[32]
                if val <= 49:
                    got.setdefault((pos, val // 3), []).append(bytes((pos,)) + rec[28:33])
    missing = sorted(set((p, L) for p in range(8) for L in range(17)) - set(got))
    first = {p: v[0] for (p, _), v in sorted(got.items(), reverse=True)}
    for p, L in missing:
        got[(p, L)] = [first[p][:5] + bytes((min(49, 3 * L),))]
    return b''.join(b''.join(v[:3]) for _, v in sorted(got.items())), len(missing)


def test_mktbin_skills_game():
    """oracle_i.q_skills (a made player) = the game's own cseg_56B30 in Unicorn, on each original exe (IT EN FR DE):
    every price 0..49 x position 0..7 (the level price / 3, its clamp at 15 included)"""
    sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))
    import emu
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import UC_X86_REG_GDTR, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS, \
        UC_X86_REG_ESP
    from le import LE
    md5s, n = set(), 0
    for lang in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
        exe = os.path.join(ORIG, lang + '.EXE')
        clamp, r, tmpl = _tmpl(lang)
        md5s.add(mkmarketbin.fnv1a(tmpl))
        le = LE(open(exe, 'rb').read())
        b1 = 0x100000
        b2 = (b1 + le.obj(1).vsize + 0xFFFF) & ~0xFFFF
        o1, o2, _ = emu.relocate(exe, b1, b2)
        top = (b2 + le.obj(2).vsize + 0xFFFF) & ~0xFFFF
        uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0, top + 0x200000)
        uc.mem_write(b1, bytes(o1))
        uc.mem_write(b2, bytes(o2))
        gdt, stack, sent, slot = top, top + 0x100000, top + 0x1FF000, top + 0x180000
        g = bytearray(8 * 64)
        g[emu.CODE_SEL:emu.CODE_SEL + 8] = emu._desc(0, 0xFFFFF, 0x9A)
        g[emu.DATA_SEL:emu.DATA_SEL + 8] = emu._desc(0, 0xFFFFF, 0x92)
        uc.mem_write(gdt, bytes(g))
        uc.reg_write(UC_X86_REG_GDTR, (0, gdt, len(g) - 1, 0))
        for reg in (UC_X86_REG_SS, UC_X86_REG_DS, UC_X86_REG_ES):
            uc.reg_write(reg, emu.DATA_SEL)
        uc.reg_write(UC_X86_REG_CS, emu.CODE_SEL)
        uc.mem_write(sent, b'\xf4')
        d2, a3 = b2 + r['D7'] - 20, b2 + r['A0'] + 12
        for price in range(50):
            for pos in range(8):
                uc.mem_write(slot, bytes(0x80))
                uc.mem_write(slot + 0x66, bytes((pos << 5,)))
                uc.mem_write(d2, struct.pack('<H', price // 3))
                uc.mem_write(a3, struct.pack('<I', slot))
                uc.mem_write(stack - 64, struct.pack('<I', sent))
                uc.reg_write(UC_X86_REG_ESP, stack - 64)
                uc.emu_start(b1 + clamp, sent, count=100_000)
                game = bytes(uc.mem_read(slot + 0x68, 5))
                want = O.q_skills(price * 16, pos, tmpl)
                assert game == want, (lang, price, pos, game.hex(), want.hex())
                n += 1
    assert len(md5s) == 1, 'the four exes have other tables'
    return True, f'{n} cases (4 exes x 50 prices x 8 positions): the game\'s cseg_56B30 = oracle_i.q_skills; the ' \
                 f'tables the same in IT EN FR DE (FNV {md5s.pop():08x})'


def test_mktbin_skills_exact():
    """MARKET.BIN's sm_q_skills / sm_gen_pos (sm_run's SM_RUN_SKILLS through the blob) = oracle_i's, byte for byte,
    on the Italian exe's tables: every q 0..784 x position (made players); real players of the original TEAM files
    (3 per position x level of their value) x every price 0..49 (each L0 -> L1); gen_pos on every role x 27 count
    patterns x 64 pids; and the bad calls refused"""
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    _, _, tmpl = _tmpl()
    olds, nfill = _olds(tmpl)
    with tempfile.TemporaryDirectory() as t:
        tp, op, out = (os.path.join(t, n) for n in ('tmpl.bin', 'olds.bin', 'out.bin'))
        open(tp, 'wb').write(tmpl)
        open(op, 'wb').write(olds)
        r = subprocess.run([os.path.join(TOOLS, 'cpumarket', 'sm_run_blob.sh'), 'x', 'x', 'calm', '1', 'x', 'x'],
                           capture_output=True, text=True,
                           env=dict(os.environ, SCE_DIR=B.SCE, SM_RUN_SKILLS=tp, SM_RUN_SKILLS_OLD=op,
                                    SM_RUN_SKILLS_OUT=out))
        assert r.returncode == 0, r.stderr[-400:]
        got = open(out, 'rb').read()
    want = O.skills_dump(tmpl, olds)
    assert got == want, ('first difference at', next(i for i in range(min(len(got), len(want))) if got[i] != want[i])
                         if got[:len(want)] != want[:len(got)] else (len(got), len(want)))
    nold = len(olds) // 6
    return True, f'{len(got)} B = oracle_i\'s: 785 q x 8 positions, {nold} real players x 50 prices ' \
                 f'(all 136 position x level pairs; {nfill} filled with a real player\'s skills at that value), 6912 gen_pos'


# ---- h2 (MC 13/11): cseg_5A6A1's AddCareerPoolPlayer appends off for the job change's old market club -----------
SITE_EXT = {'MKT_SAVE_PREV': 0xF100, 'MKT_A0': 0xF820, 'MKT_WORLD': 0xF830, 'MKT_CT': 0xF840}   # (the other sites'
                                                        # game symbols, in the same tail: test_mktbin_save_tail)
H2_ACPP, H2_D0, H2_MARK = 0xF000, 0xF800, 0xF810       # (the image's unused tail: the game's AddCareerPoolPlayer
                                                        # stand-in, its pseudo register D0, the stand-in's call count)


def test_mktbin_h2():
    """mkt_h2 as the exe links it (-DMKT_SITES): the previous target (AddCareerPoolPlayer) runs unless the market is
    on AND a job change is recorded (mkt_job) AND D0's low word = the old club's team number (mkt_job_team); every
    register comes back as it went in (pushal / popal), on both paths"""
    img, syms, end = B.loader_image(('-DMKT_SITES',), B.ROOTS + ['mkt_h2', 'mkt_job', 'mkt_job_team'],
                                    dict(SITE_EXT, MKT_ACPP=H2_ACPP, MKT_D0=H2_D0))
    assert end <= H2_ACPP, hex(end)
    img = bytearray(img)
    img[H2_ACPP:H2_ACPP + 7] = b'\xff\x05' + struct.pack('<I', B.LOADER_AT + H2_MARK) + b'\xc3'   # inc [mark]; ret
    h = B.Host(B.market_bin(), (bytes(img), syms, end))
    w = lambda a, v: h.uc.mem_write(a, struct.pack('<I', v))
    regs = ('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')
    cases = [  # (mkt_ctx, mkt_job, mkt_job_team, D0, previous target runs)
        (0, 0, 0, 0x1234, True), (0, 3, 0x1234, 0x1234, True),           # market off
        (0x500000, 0, 0x1234, 0x1234, True),                             # no job change recorded
        (0x500000, 3, 0x1234, 0x1235, True),                             # another team
        (0x500000, 3, 0x1234, 0x1234, False), (0x500000, 3, 0x1234, 0xABCD1234, False)]   # (D0's high word ignored)
    for i, (ctx, job, team, d0, runs) in enumerate(cases):
        w(syms['mkt_ctx'], ctx), w(syms['mkt_job'], job), w(syms['mkt_job_team'], team)
        w(B.LOADER_AT + H2_D0, d0), w(B.LOADER_AT + H2_MARK, 0)
        for k, r in enumerate(regs):
            h.reg(r, 0x11110000 * (k + 1) + i)
        h.call(syms['mkt_h2'])
        assert h.u32(B.LOADER_AT + H2_MARK) == int(runs), (i, cases[i])
        assert all(h.reg(r) == (0x11110000 * (k + 1) + i) & 0xFFFFFFFF for k, r in enumerate(regs)), (i, 'registers')
    w(syms['mkt_ctx'], 0x500000)
    h.call(syms['mkt_stop'])                       # (no DPMI handle: only the state cleared)
    assert (h.u32(syms['mkt_ctx']), h.u32(syms['mkt_job']), h.u32(syms['mkt_job_team'])) == (0, 0, 0)
    return True, f'{len(cases)} cases: previous target only when not (market on, job recorded, same team); regs kept; mkt_stop clears'


def test_mktbin_h2_site():
    """h2's site on each original exe (IT EN FR DE): one `call AddCareerPoolPlayer` inside cseg_5A6A1, its target the
    game's AddCareerPoolPlayer, and not the other two callers' sites (cseg_56129, cseg_56615)"""
    import mkthook
    from lepatch import LEPatch
    out = []
    for lang in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
        p = LEPatch(os.path.join(ORIG, lang + '.EXE'))
        s = mkthook.h2_site(p)
        d1 = bytes(p.le.obj_bytes(1))
        calls = [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == s['target']]
        assert len(calls) == 3 and s['acpp'] in calls, (lang, [hex(c) for c in calls])
        out.append(f'{lang[:2]} {s["acpp"]:#x}')
    return True, 'site (1 of 3 callers): ' + ', '.join(out)


# ---- NAME.MKT v1 (MC 13/11 Q1: the engine's sm_mkt.c is the format; tools/cpumarket/mkt.py its Python reader) -----
def _host_sm_run():
    """the engine's sm_run built for this machine (cc, the engine's sources): the host-side bytes"""
    out = os.path.join(B.CACHE, 'sm_run_host')
    src = [os.path.join(B.SCE, p) for p in ('tests/market/sm_run.c', 'market/sm_market.c', 'market/sm_rules.c',
                                            'market/sm_pidmap.c', 'market/sm_smw.c', 'market/sm_skills.c',
                                            'market/sm_mkt.c', 'format/swc_format.c')]
    hdr = [os.path.join(B.SCE, p) for p in ('market/swosmarket.h', 'market/sm_rules.h', 'format/swc_format.h')]
    if not B._newer(out, src + hdr):
        tmp = out + f'.{os.getpid()}'
        subprocess.run(['cc', '-std=c99', '-O1', '-w', '-I' + os.path.join(B.SCE, 'market'),
                        '-I' + os.path.join(B.SCE, 'format'), '-o', tmp, *src], check=True)
        os.replace(tmp, out)
    return out


def test_mktbin_mkt_format():
    """NAME.MKT through both builds and the Python reader: a plain run (calm-s1 and realistic-s2, 5 seasons; plain
    keeps the retired records, so the file's sm_hash is the oracle's golden trace's) saved at its end by the host
    build and by MARKET.BIN in Unicorn: the same bytes; mkt.py: encode(parse(file)) == file, its hashes = the golden
    trace's season-end 5 line; refused by mkt.py too: another world (nc / nkeys / start year), a byte flipped, a
    truncated file"""
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    import mkt
    s = os.path.join(B.SCE, 'tests/market/sample')
    run = _host_sm_run()
    out = []
    with tempfile.TemporaryDirectory() as t:
        for tag in ('calm-s1', 'realistic-s2'):
            prof, seed = tag.split('-s')
            files = {}
            for side, cmd in (('host', [run]), ('blob', [os.path.join(TOOLS, 'cpumarket', 'sm_run_blob.sh')])):
                f = os.path.join(t, f'{side}-{tag}.MKT')
                r = subprocess.run(cmd + [os.path.join(s, 'world.smw'), os.path.join(s, f'tables-{tag}.smt'), prof, seed,
                                          '/dev/null', '/dev/null', '5'], capture_output=True, text=True,
                                   env=dict(os.environ, SCE_DIR=B.SCE, SM_RUN_PLAIN='1', SM_RUN_MKT_OUT=f))
                assert r.returncode == 0, (side, tag, r.stderr[-300:])
                files[side] = open(f, 'rb').read()
            b = files['host']
            assert files['blob'] == b, (tag, 'MARKET.BIN wrote other bytes than the host build')
            d = mkt.parse(b, nc=64)
            assert mkt.encode(d) == b, (tag, 'encode(parse)')
            hp, hc = mkt.hashes(d)
            row = [r.split('\t') for r in open(os.path.join(s, f'golden-trace-{tag}.tsv')).read().split('\n')
                   if r.startswith('season-end\t5\t')][0]
            assert (row[3], row[4]) == (f'{hp:08x}', f'{hc:08x}'), (tag, row, hex(hp), hex(hc))
            bad = 0
            for kw in ({'nc': 65}, {'nkeys': d['head']['nkeys'] + 1}, {'start_year': d['head']['start_year'] + 1}):
                try:
                    mkt.parse(b, **kw)
                except mkt.Bad:
                    bad += 1
            for x in (b[:len(b) // 2] + bytes([b[len(b) // 2] ^ 1]) + b[len(b) // 2 + 1:], b[:-1]):
                try:
                    mkt.parse(x)
                except mkt.Bad:
                    bad += 1
            assert bad == 5, (tag, bad)
            out.append(f'{tag} {len(b)} B')
    return True, ', '.join(out) + ': host = blob bytes, mkt.py round trip, hashes = the golden; 5 refusals each'


def test_mktbin_save_half():
    """the save half (MC 13/11 S1, Q1-Q4; Davide 14/11 the profile): mkt_new_in (a new career) in World 2026-27 sets the
    'MKT0' item {seed (forced), profile (the menu's), on} and starts the market with the human's club found by
    careerTeam's file / ordinal; another world: item zeroed, market off. mkt_save_car after a .CAR save writes NAME.MKT
    through the atomic save (MK$ -> MK! -> NAME): mkt.py reads it, its car_fnv = the .CAR's FNV-1a, world 5, the
    profile, seed, human, season 1, its hashes = the world in memory; not a *.CAR (a season save, no extension,
    a separator after the dot) or no market: nothing written; no .CAR to read back: MKT_E_OPEN, nothing written; a
    save under a new name gets its own .MKT, the old one untouched; a disk full mid-file: SWEF_ESHORT, the previous
    NAME.MKT untouched and no temporary file left"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mkt
    import mksmw5
    files = _w5()
    smw = files['SMW5.DAT']
    nc = struct.unpack_from('<I', smw, 16)[0]
    base = mksmw5.HEADER + mksmw5.FILE_ENTRY * mksmw5.SLOTS
    keys = [struct.unpack_from('<I', smw, base + 4 * c)[0] for c in range(nc)]
    c = next(i for i, k in enumerate(keys) if i >= 100 and (k & 0xFF) < mksmw5.NCODE and k >> 16 < 256
             and keys.count(k) == 1)
    h = _host()
    for k, v in files.items():
        h.dos_files['DATA\\' + k.upper()] = bytes(v)
    S = h.lsyms
    item = lambda: struct.unpack('<IBBH', h.rd(S['mkt_item'], 8))
    h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED1234))
    h.uc.mem_write(S['mkt_profile'], b'\x01')
    ct = h.put_str(bytes([101 + (keys[c] & 0xFF), keys[c] >> 16]))
    h.call(S['mkt_new_in'], 4, ct)
    assert item() == (0, 0, 0, 0) and not h.u32(S['mkt_ctx']), ('world 4', item())
    h.call(S['mkt_new_in'], 5, ct)
    x = h.u32(S['mkt_ctx'])
    assert x and item() == (0x5EED1234, 1, 1, 0), (B.MKT_ERR.get(h.u32(S['mkt_err'])), item())
    mem = _hash(h, x)
    save = lambda name: h.call(S['mkt_save_car'], h.put_str(name))
    car = bytes((i * 131 + 7) & 0xFF for i in range(71234))
    h.dos_files['SAVE1.CAR'] = car
    h.dos_log.clear()
    assert save(b'SAVE1.CAR') == 0
    assert h.dos_log == [('create', 'SAVE1.MK$'), ('rename', 'SAVE1.MK$', 'SAVE1.MK!'), ('rename', 'SAVE1.MK!', 'SAVE1.MKT')], h.dos_log
    b = bytes(h.dos_files['SAVE1.MKT'])
    d = mkt.parse(b, nc=nc)
    hd = d['head']
    want = dict(car_fnv=mkt.fnv1a(car), world=5, profile=1, seed=0x5EED1234, human=c + 1, season=1, open=0, nlog=0)
    assert {k: hd[k] for k in want} == want, ({k: hd[k] for k in want}, want)
    assert mkt.hashes(d) == mem and mkt.encode(d) == b, ([hex(v) for v in mkt.hashes(d)], [hex(v) for v in mem])
    assert d['hpid'] == [0xFFFFFF] * 32
    for name in (b'SAVE1.SEA', b'SAVE1', b'SAVE1.CARS', b'SAVE1.C', b'D.CAR\\X'):
        before = set(h.dos_files)
        assert save(name) == 1 and set(h.dos_files) == before, name
    assert save(b'NONE.CAR') == E['MKT_E_OPEN'] and 'NONE.MKT' not in h.dos_files
    car2 = car[::-1]
    h.dos_files['DIR\\SAVE2.CAR'] = car2
    assert save(b'dir\\save2.car') == 0
    d2 = mkt.parse(bytes(h.dos_files['DIR\\SAVE2.MKT']))
    assert d2['head']['car_fnv'] == mkt.fnv1a(car2) and bytes(h.dos_files['SAVE1.MKT']) == b
    h.dos_files['SAVE1.CAR'] = car2                       # (a save over SAVE1: the disk fills mid-file)
    h.disk_left = len(b) // 2
    r = save(b'SAVE1.CAR')
    h.disk_left = None
    assert r == -0x101, r                                  # SWEF_ESHORT
    assert bytes(h.dos_files['SAVE1.MKT']) == b and not [n for n in h.dos_files if '.MK$' in n or '.MK!' in n]
    h.dos_log.clear()
    assert save(b'SAVE1.CAR') == 0 and ('delete', 'SAVE1.MKT') in h.dos_log
    assert mkt.parse(bytes(h.dos_files['SAVE1.MKT']))['head']['car_fnv'] == mkt.fnv1a(car2)
    h.call(S['mkt_stop'])
    assert save(b'SAVE1.CAR') == 1
    h.call(S['mkt_new_in'], 5, h.put_str(bytes([250, 0])))   # (careerTeam not a club-range file: no human)
    x = h.u32(S['mkt_ctx'])
    h.dos_files['SAVE4.CAR'] = car
    assert x and save(b'SAVE4.CAR') == 0 and mkt.parse(bytes(h.dos_files['SAVE4.MKT']))['head']['human'] == 0
    return True, (f'World 2026-27: club {c} (file {101 + (keys[c] & 0xFF)} ordinal {keys[c] >> 16}) = human {c + 1}; '
                  f'NAME.MKT {len(b)} B = the world in memory (hashes {mem[0]:08x} {mem[1]:08x}); 5 non-.CAR names, '
                  f'no .CAR, new name, disk full mid-file, market off, no human: as specified')


def test_mktbin_save_tail():
    """mkt_save_tail as the exe links it (-DMKT_SITES; trailer's SAVE_TAIL -> it): SaveCareerFile's file name taken
    from A0 BEFORE the previous target (WriteFile / careerworld's tail: it may change A0), the previous target run once,
    its flags and every register returned as it left them; NAME.MKT written only when it succeeded (ZF = 1), in World
    2026-27 (world byte 5) with the market on; a failed WriteFile (ZF = 0), another world, the market off: nothing
    written, mkt_save_rc unchanged"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mkt
    img, syms, end = B.loader_image(('-DMKT_SITES',), B.ROOTS + ['mkt_save_tail', 'mkt_save_rc', 'mkt_car'],
                                    dict(SITE_EXT, MKT_ACPP=H2_ACPP, MKT_D0=H2_D0))
    assert end <= SITE_EXT['MKT_SAVE_PREV'], hex(end)
    A = {k: B.LOADER_AT + v for k, v in SITE_EXT.items()}
    img = bytearray(img)
    # the previous target: inc [mark]; mov [A0], 0 (clobbers it); test byte [zf], 1 ... sets ZF = [zf]; ret
    mark, zf = B.LOADER_AT + H2_MARK, B.LOADER_AT + H2_MARK + 4
    prev = (b'\xff\x05' + struct.pack('<I', mark) + b'\xc7\x05' + struct.pack('<I', A['MKT_A0']) + bytes(4)
            + b'\x80\x3d' + struct.pack('<I', zf) + b'\x01' + b'\xc3')       # cmp byte [zf], 1: ZF = ([zf] == 1)
    off = SITE_EXT['MKT_SAVE_PREV']
    img[off:off + len(prev)] = prev
    h = B.Host(B.market_bin(), (bytes(img), syms, end))
    for k, v in _w5().items():
        h.dos_files['DATA\\' + k.upper()] = bytes(v)
    w = lambda a, v: h.uc.mem_write(a, struct.pack('<I', v))
    r, x = h.start({})
    assert r == 0 and x
    car = bytes(range(256)) * 300
    regs = ('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')
    out = []
    for i, (world, ok, on, writes) in enumerate([(5, 1, 1, True), (5, 0, 1, False), (4, 1, 1, False), (5, 1, 0, False)]):
        name = f'T{i}.CAR'.encode()
        h.dos_files[name.decode()] = car
        w(A['MKT_A0'], h.put_str(name))
        h.uc.mem_write(A['MKT_WORLD'], bytes([world]))
        h.uc.mem_write(zf, bytes([ok]))
        w(mark, 0)
        w(syms['mkt_save_rc'], 77)
        if not on:
            w(syms['mkt_ctx'], 0)
        for k, rg in enumerate(regs):
            h.reg(rg, 0x01010000 * (k + 1) + i)
        h.call(syms['mkt_save_tail'])
        assert h.u32(mark) == 1, (i, 'previous target runs once')
        assert bool(h.reg('eflags') & 0x40) == bool(ok), (i, 'ZF as WriteFile left it')
        assert all(h.reg(rg) == (0x01010000 * (k + 1) + i) & 0xFFFFFFFF for k, rg in enumerate(regs)), (i, 'registers')
        mk = f'T{i}.MKT'
        assert (mk in h.dos_files) == writes, (i, mk)
        assert h.u32(syms['mkt_save_rc']) == (0 if writes else 77), (i, h.u32(syms['mkt_save_rc']))
        if writes:
            assert mkt.parse(bytes(h.dos_files[mk]))['head']['car_fnv'] == mkt.fnv1a(car)
        out.append(f'{"written" if writes else "none"}')
    return True, ('4 cases (ok, WriteFile failed, world 4, market off): ' + ', '.join(out)
                  + '; the name read before WriteFile clobbered A0; flags / registers kept')


def test_mktbin_menu_site():
    """the NEW CAREER row's site on each original exe (IT EN FR DE): careerMenu = the packed menu CareerMenu shows
    (default entry 3, x 92), its init / after-draw dwords code in obj1; its entries START CAREER AS (8 label, 9 the
    COACH / PLAYER-COACH string table, y 105), CHOOSE TEAM (10, y 165): the row goes at y 125 with no other entry in
    105 < y < 165 (no re-pitch); the row's texts fit 120 px in the small font, font characters only"""
    import mkthook
    from lepatch import LEPatch
    from complist import px
    out = []
    for lang, l2 in (('ITALIAN', 'it'), ('ENGLISH', 'en'), ('FRENCH', 'fr'), ('GERMAN', 'de')):
        p = LEPatch(os.path.join(ORIG, lang + '.EXE'))
        h = mkthook.career_menu(p)
        assert all(p.target(2, h + k)[0] == 1 for k in (0, 4)), lang
        d2 = bytes(p.le.obj_bytes(2))
        ys = []
        o = h + 20                                    # (the packed entries: x y w h, then their fields until dw 0)
        while struct.unpack_from('<h', d2, o)[0] != -999:
            x, y, w, hh = struct.unpack_from('<4H', d2, o)
            ys.append((x, y, w))
            o += 8
            while True:                               # (field type, its data: the game's packed entry types used here)
                t = struct.unpack_from('<H', d2, o)[0]
                o += 2
                if t == 0:
                    break
                o += {1: 0, 2: 4, 4: 2, 8: 6, 10: 6, 13: 4, 14: 6}[t]
        assert len(ys) == mkthook.NE, (lang, len(ys))
        assert ys[mkthook.LBL] == (30, 105, 120) and ys[mkthook.VAL] == (154, 105, 120) and ys[mkthook.NEXT][1] == 165, (lang, ys)
        y = 105 + mkthook.ROW_DY
        assert not [e for e in ys if 105 < e[1] < 165] and y + 11 < 165, (lang, ys)
        for t in mkthook.ROW[l2]:
            assert px(t) <= mkthook.ROW_W and re.fullmatch(r"[A-Z -]+", t), (l2, t, px(t))
        out.append(f'{lang[:2]} {h:#x}')
    return True, 'careerMenu ' + ', '.join(out) + f'; row at y {105 + mkthook.ROW_DY}, texts fit (max {max(px(t) for v in mkthook.ROW.values() for t in v)} px)'
