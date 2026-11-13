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
import struct
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
import mkmarketbin  # noqa: E402
import sm_run_blob as B  # noqa: E402

E = {v: k for k, v in B.MKT_ERR.items()}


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
    assert a[:4] == b'SMKT' and ia['abi'] == 2 and ia['image'] + ia['bss'] <= mkmarketbin.BLOB_MAX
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
    case('an older ABI version (1)', good[:6] + struct.pack('<H', 1) + good[8:], 'MKT_E_ABI')
    case('a newer ABI version (3)', good[:6] + struct.pack('<H', 3) + good[8:], 'MKT_E_ABI')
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
    struct.pack_into('<I', b, 32, 3)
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
    h.call(h.u32(abi + 0x58), x + 4, out, out + 4)          # (SmAbi.hash; MktCtx.w at +4)
    return h.u32(out), h.u32(out + 4)


def test_mktbin_start_exact():
    """the exe's career start on World 2026-27 (SMW5.DAT built twice: the same bytes) gives sm_run's init hashes"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    h = _host()
    r, x = h.start(_w5(), human=0, seed=1, profile=1)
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
        r, x = h.start(files, human=0, seed=1, profile=1)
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
