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
Needs the engine checkout (SCE_DIR, default ~/sce-wt/market-v43l, the vendored engine 8ab788b): SKIP without it."""
import gzip
import os
import re
import struct
from collections import Counter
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
NWIN_AT = 140                                   # SmWorld.nwin (ABI 9; i486 offset)
HUMAN_AT = 118                                  # SmWorld.human (i486; a keyed start sets it to the club + 1)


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
    case('an image over SM_BLOB_MAX', good[:8] + struct.pack('<I', mkmarketbin.BLOB_MAX + 1) + good[12:],
         'MKT_E_HEAD')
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


def test_mktbin_blob_max():
    """SM_BLOB_MAX 62 KB (MC 24/11 (a), ABI 11; 52 KB MC 22/11 (b)): the vendored header, mkmarketbin and the loader agree; a blob whose image +
    .bss is exactly SM_BLOB_MAX loads (63,488 B used), one byte more is refused (MKT_E_HEAD, the "market off" code)"""
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    hm = int(re.search(r'#define SM_BLOB_MAX\s+\((\d+)u \* 1024u\)', _H).group(1)) * 1024
    assert hm == mkmarketbin.BLOB_MAX == 62 * 1024, (hm, mkmarketbin.BLOB_MAX)
    good = open(B.market_bin(), 'rb').read()
    img = struct.unpack_from('<I', good, 8)[0]
    r, _, used = _host().load(data=good[:12] + struct.pack('<I', hm - img) + good[16:])
    assert r == 0 and used == hm, (B.MKT_ERR.get(r, r), used)
    r, _, _ = _host().load(data=good[:12] + struct.pack('<I', hm - img + 1) + good[16:])
    assert r == E['MKT_E_HEAD'], B.MKT_ERR.get(r, r)
    return True, f'image {img} B + .bss {hm - img} B = {hm} B: loaded ({used} B used); + 1 B: MKT_E_HEAD'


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
W5DATA = os.environ.get('PIDMAP_DATA', os.path.expanduser('~/swos-mod/c/PIDPROBE43/SWOS/DATA'))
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
                if os.path.basename(f).upper().startswith(('TMW5.', 'XTW5.', 'RS5', 'XP5')):
                    shutil.copy(f, t)
            reg, _ = pidmap.update(None, pidmap.world_rows(WORLD), 5)
            open(os.path.join(t, 'PIDMAP.W5'), 'wb').write(pidmap.pidmap_bytes(reg))
            import mknames
            open(os.path.join(t, 'NAMES.W5'), 'wb').write(mknames.build(WORLD)[0])
            smw5, _ = mksmw5.build(WORLD, t)
            smw5b, _ = mksmw5.build(WORLD, t)
            assert smw5 == smw5b, 'SMW5.DAT: two builds of the same data differ'
            _W5 = {'MARKET.BIN': open(B.market_bin(), 'rb').read(), 'SMW5.DAT': smw5,
                   'PIDMAP.W5': open(os.path.join(t, 'PIDMAP.W5'), 'rb').read(),
                   'NAMES.W5': open(os.path.join(t, 'NAMES.W5'), 'rb').read()}
            _W5['src'] = {os.path.basename(f).upper(): open(f, 'rb').read() for f in glob.glob(os.path.join(t, '*'))
                          if os.path.basename(f).upper().startswith(('TMW5.', 'XTW5.', 'RS5', 'XP5'))}
    return {k: v for k, v in _W5.items() if k != 'src'}


def _w5_all():
    """_w5() + the team / XTRA / pool files the record fetch reads"""
    _w5()
    return dict(_w5(), **_W5['src'])


def _have_w5():
    return _have() and os.path.isdir(WORLD) and os.path.isdir(W5DATA)


DV = 0x80                                    # (MKT0.ageing bit 7 MKT_AG_DV: the change list on this data, 4.3 Gueye R - set by
#                                              every World 2026-27 start / restart, so a 4.3 career never remaps)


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


def _snap_end(b):
    """SMW5: the snapshot's end (format 5: WINH + CODEH follow it)"""
    import mksmw5
    nc, ns = struct.unpack_from('<II', b, 16)
    return mksmw5.HEADER + mksmw5.FILE_ENTRY * mksmw5.SLOTS + 4 * (nc + mksmw5.IDX) + ns


def test_mktbin_winh():
    """4.3 player windows (MC 26/11): SMW5 format 5's WINH + CODEH = cal.winh / mksmw5.codeh over the world (one
    source), read by the exe's start into MktCtx (nh, winh, codeh); the same file as format 4 (no WINH, nh 0, its FNV
    redone) starts as before with nh 0 (every window open: the 4.2 behaviour); a format 5 file one byte short: refused"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import cal
    import mkthook
    import mksmw5
    import pidmap
    b = _w5()['SMW5.DAT']
    end = _snap_end(b)
    nh = struct.unpack_from('<I', b, 24)[0]
    w = O.World(1, 'calm', WORLD)
    hs = mksmw5.homes(w)
    assert nh == len(hs) and len(b) == end + 4 * nh + mksmw5.IDX, (nh, len(hs), len(b) - end)
    assert b[end:end + 4 * nh] == cal.winh(cal.world(WORLD), hs), 'WINH != cal.winh'
    codeh = b[end + 4 * nh:]
    off = mkthook.ctx_off('nh', 'winh', 'codeh')
    h = _host()
    r, x = h.start(_w5(), seed=1, profile=1)
    assert r == 0 and x, B.MKT_ERR.get(r, r)
    assert h.u32(x + off['nh']) == nh and bytes(h.rd(x + off['winh'], 4 * nh)) == b[end:end + 4 * nh] \
        and bytes(h.rd(x + off['codeh'], 256)) == codeh, 'the start\'s WINH / CODEH'
    hp = _hash(h, x)
    b4 = bytearray(b[:end])
    struct.pack_into('<H', b4, 4, 4)
    struct.pack_into('<I', b4, 24, 0)
    struct.pack_into('<I', b4, 8, pidmap.fnv1a(bytes(b4[32:])))
    h = _host()
    r, x = h.start(dict(_w5(), **{'SMW5.DAT': bytes(b4)}), seed=1, profile=1)
    assert r == 0 and x and h.u32(x + off['nh']) == 0, ('format 4', B.MKT_ERR.get(r, r))
    assert _hash(h, x) == hp, 'format 4: another world'
    bs = bytearray(b[:-1])
    struct.pack_into('<I', bs, 8, pidmap.fnv1a(bytes(bs[32:])))
    h = _host()
    r, x = h.start(dict(_w5(), **{'SMW5.DAT': bytes(bs)}), seed=1, profile=1)
    assert r != 0, 'a short format 5 file accepted'
    return True, f'{nh} homes: WINH = cal.winh, CODEH {sum(c != 0xFF for c in codeh)} codes; the start reads them; ' \
                 f'format 4: nh 0, same world; one byte short: {B.MKT_ERR.get(r, r)}'


def test_mktbin_start_season():
    """the fallback's restart (MC 13/11 S2): mkt_start at season 3 = oracle_i's World(start=3) init hashes (the shipped
    world, ages advanced to season 3: the clubs' money / brands move, the players do not); season 1 = start(1)'s"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    smw5 = _w5()['SMW5.DAT']                # (MC 15/11: rv + start > 1 covered: SMW5 with option 2's BRD0 table, real
    end = _snap_end(smw5)                   #  brands in it; a restart keeps the shipped table, oracle and C alike)
    k = smw5.rfind(b'BRD0', 0, end)         # (format 5: WINH + CODEH after the snapshot)
    assert O.REVENUE and k > 0, 'SMW5.DAT without BRD0: option 2 off, this case would not cover rv + start > 1'
    brd = struct.unpack_from(f'<{(end - k - 4) // 2}h', smw5, k + 4)
    nrv = sum(1 for x in brd if x != -32768)
    assert nrv > 0, 'BRD0 with no club from revenue'
    out = [f'BRD0 {nrv} clubs from revenue']
    for season, ageing in ((1, 0), (3, 0), (3, 1)):    # (MKT0's ageing byte: 0 NO - the row's default -, 1 SI; since
        h = _host()                                     #  engine 8986b80 NO freezes the ages' year: a restart's money too)
        h.uc.mem_write(h.lsyms['mkt_item'] + 6, bytes([ageing]))
        r, x = h.start(_w5(), seed=1, profile=1, season=season)
        assert r == 0 and x, (season, B.MKT_ERR.get(r, r))
        got = _hash(h, x)
        w = O.World(1, 'calm', WORLD, start=season)
        if not ageing:
            w.frozen = True                             # (oracle_i: the option after the build, its money again - as
            w.init_money()                              #  sm_init with SM_AGEING_NO from the start)
        want = w.hashes()
        assert got == tuple(want), (season, ageing, [f'{v:08x}' for v in got], [f'{v:08x}' for v in want])
        assert h.u32(x + 4 + SEASON_AT) == season, h.u32(x + 4 + SEASON_AT)
        out.append(f'season {season} ageing {"SI" if ageing else "NO"} {got[0]:08x} {got[1]:08x}')
    h = _host()
    r, _ = h.start(_w5(), seed=1, profile=1, season=0)
    assert r == E['MKT_E_NOMKT'], B.MKT_ERR.get(r, r)    # (season 0 = a loaded career's NAME.MKT: none named here)
    return True, ', '.join(out) + ' = oracle_i World(start=S) (rv + start > 1); season 0 with no NAME.MKT: MKT_E_NOMKT'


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
                loc = pidmap.pidmap_loc(pm, pid)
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
    import mksmw5                               # (MC 15/11: a format 3 SMW5 - an older patcher's - under a format 4
    import pidmap                               #  exe: MKT_E_SRC, the market off, never a lookup in the wrong layout)
    nc = struct.unpack_from('<I', b, 16)[0]
    ix = mksmw5.HEADER + mksmw5.FILE_ENTRY * mksmw5.SLOTS + 4 * nc
    body3 = b[mksmw5.HEADER:ix] + b[ix + 4 * mksmw5.IDX:]
    b3 = b'SMW5' + struct.pack('<HBBI', 3, 5, 0, pidmap.fnv1a(body3)) + b[12:mksmw5.HEADER] + body3
    h = _host()
    r, x = h.start(dict(good, **{'SMW5.DAT': b3}))
    assert r == E['MKT_E_SRC'] and x == 0 and h.dpmi_block is None, f'SMW5 format 3: {B.MKT_ERR.get(r, r)}'
    cases.append('SMW5 format 3 (MKT_E_SRC)')
    case('SMW5 a key index byte', 'MKT_E_SMW', edit=('SMW5.DAT', ix + 5))
    return True, f'{len(cases)} cases: ' + ', '.join(cases)


def test_mktbin_smw5_index():
    """SMW5 format 4's key index (MC 15/11): every club of the map found by its key, through mksmw5.lookup (the
    exe's rule); keys of no club (an ordinal past the code's, a code without clubs, a non-zero byte 1) give none"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mksmw5
    b = _w5()['SMW5.DAT']
    assert struct.unpack_from('<HB', b, 4) == (mksmw5.FMT, 5) and mksmw5.FMT == 5
    nc = struct.unpack_from('<I', b, 16)[0]
    cm = mksmw5.HEADER + mksmw5.FILE_ENTRY * mksmw5.SLOTS
    keys = [code | o << 16 for code, _, o in struct.iter_unpack('<BBH', b[cm:cm + 4 * nc])]
    for c, k in enumerate(keys):
        assert mksmw5.lookup(b, k) == c, (c, hex(k))
    codes = {k & 0xFF for k in keys}
    last = {k & 0xFF: k >> 16 for k in keys}
    miss = [k | (last[k] + 1) << 16 for k in sorted(codes)] + [k for k in range(256) if k not in codes] \
        + [keys[0] | 0x100]
    assert all(mksmw5.lookup(b, k) is None for k in miss), [hex(k) for k in miss if mksmw5.lookup(b, k) is not None]
    return True, f'{nc} clubs found by their keys, {len(miss)} keys of no club refused, {len(codes)} codes'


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
SITE_EXT = {'MKT_SAVE_PREV': 0xF100, 'MKT_LOADFILE': 0xF180, 'MKT_A0': 0xF820, 'MKT_WORLD': 0xF830, 'MKT_CT': 0xF840,
            'MKT_A1': 0xF850, 'MKT_D1': 0xF860, 'MKT_H3_PREV': 0xF200, 'MKT_TLOADED': 0xF880}   # (the other sites'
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
    src = [os.path.join(B.SCE, p) for p in ('tests/market/sm_run.c', 'market/sm_market.c', 'market/sm_rules.c',
                                            'market/sm_pidmap.c', 'market/sm_smw.c', 'market/sm_skills.c',
                                            'market/sm_mkt.c', 'format/swc_format.c')]
    hdr = [os.path.join(B.SCE, p) for p in ('market/swosmarket.h', 'market/sm_rules.h', 'format/swc_format.h')]
    out = os.path.join(B.CACHE, f'sm_run_host-{B._key(src + hdr)}')     # (by contents: the blob runner's rule, 15/11)
    if not os.path.exists(out):
        tmp = out + f'.{os.getpid()}'
        subprocess.run(['cc', '-std=c99', '-O1', '-w', '-DSM_CHECKS', '-I' + os.path.join(B.SCE, 'market'),   # (as market.mk)
                        '-I' + os.path.join(B.SCE, 'format'), '-o', tmp, *src], check=True)
        os.replace(tmp, out)
    return out


def test_mktbin_mkt_format():
    """NAME.MKT through both builds and the Python reader: a plain run (calm-s1 and realistic-s2, 5 seasons; plain
    keeps the retired records, so the file's sm_hash is the oracle's golden trace's) saved at its end by the host
    build and by MARKET.BIN in Unicorn: the same bytes; mkt.py: encode(parse(file)) == file, its hashes = the golden
    trace's season-end 5 line; refused by mkt.py too: another world (nc / nkeys / start year), a byte flipped, a
    truncated file; ABI 7 (format 2): a format-1 file, ageing 0 / 3, nnew past np, open 4. ABI 8 (format 3, MC 20/11):
    a format-2 file still read (encode(parse) == file), a game-origin entry round trip; refused: format 6, a format-2
    file with a game section, a SM_F_GAME player without his entry, an entry twice. ABI 11 (format 5: row 13's open
    records + the loans): written as format 5; the same state as format 4 and 3 still read; a loan round trip; refused:
    a loan with the switch off, a live loan whose player is not on loan, nwin 1 with no window open"""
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
            edits = [lambda x: x.__setitem__(4, 1),                      # format 1 (ABI 6): no migration
                     lambda x: x.__setitem__(25, 0),                     # ageing UNSET
                     lambda x: x.__setitem__(25, 3),
                     lambda x: x.__setitem__(slice(114, 116), b'\xff\xff'),   # nnew past np
                     lambda x: x.__setitem__(23, 4)]                     # open 4
            fixed = []
            for ed in edits:
                x = bytearray(b)
                ed(x)
                fixed.append(bytes(x[:-4]) + struct.pack('<I', mkt.fnv1a(bytes(x[:-4]))))   # (the FNV made valid: the field refuses)
            for x in [b[:len(b) // 2] + bytes([b[len(b) // 2] ^ 1]) + b[len(b) // 2 + 1:], b[:-1]] + fixed:
                try:
                    mkt.parse(x)
                except mkt.Bad:
                    bad += 1
            fix = lambda x: bytes(x[:-4]) + struct.pack('<I', mkt.fnv1a(bytes(x[:-4])))
            h5 = d['head']
            assert h5['format'] == 6 and not d['game'] and not h5['nwin'] and not d['loans'], \
                (tag, 'format 6 (ABI 12), no game entries, no open record, no loans (SM_RUN_LOANS off)')
            x = bytearray(b)
            x[4] = 4
            f4 = fix(x)
            assert mkt.encode(mkt.parse(f4)) == f4, (tag, 'a format-4 file')
            x[4] = 5
            f5 = fix(x)
            assert mkt.encode(mkt.parse(f5)) == f5, (tag, 'a format-5 file (ABI 11, no host tail)')
            tl = mkt.htail_pack([(1, bytes(66)), (9, b'abc')])     # (ABI 12: the host tail, MC 28/11)
            tb = mkt.encode(dict(d, htail=tl))
            td = mkt.parse(tb)
            assert mkt.encode(td) == tb and td['htail'] == tl and mkt.htail_items(tl) == {1: bytes(66), 9: b'abc'} \
                and struct.unpack_from('<H', tb, 126)[0] == len(tl), (tag, 'a host-tail round trip')
            tbad = mkt.encode(dict(d, htail=tl[:-1]))               # (a cut chain: the file loads, the tail is dropped)
            assert not mkt.htail_ok(mkt.parse(tbad)['htail']) and not mkt.htail_items(tl[:-1]), (tag, 'a bad tail')
            x = bytearray(tb)
            x[4] = 5
            tail5 = fix(x)                                          # (format 5 with a tail size: refused)
            f3 = mkt.encode(dict(d, head=dict(h5, format=3), win=bytes(mkt.WIN_HEAD + 2 * h5['nc']) + d['win']))
            assert mkt.encode(mkt.parse(f3)) == f3, (tag, 'a format-3 file (one every-club record, closed)')
            x = bytearray(f3)
            x[4] = 2
            f2 = fix(x)
            assert mkt.encode(mkt.parse(f2)) == f2, (tag, 'a format-2 file')
            pl = list(d['players'])
            i = next(i for i, p in enumerate(pl) if p[4] >= 0)
            par = (pl[i][4] + 1) % h5['nc']
            pl[i] = pl[i][:5] + (mkt.FA_LOAN,) + pl[i][6:]
            ln = dict(d, players=pl, head=dict(h5, loans=1), loans=[(pl[i][0], par, pl[i][4], 1, 0, 100)])
            lb = mkt.encode(ln)
            ld = mkt.parse(lb)
            assert mkt.encode(ld) == lb and ld['loans'] == ln['loans'] and lb[124] == 1, (tag, 'a loan round trip')
            lrefuse = [mkt.encode(dict(ln, head=dict(h5, loans=0))),                       # a loan, the switch off
                       mkt.encode(dict(ln, players=d['players'])),                          # live, his player not on loan
                       mkt.encode(dict(d, head=dict(h5, nwin=1)))]                         # nwin 1, no window open
            pl = list(d['players'])
            i = next(i for i, p in enumerate(pl) if p[4] >= 0)
            pl[i] = pl[i][:7] + (pl[i][7] | mkt.F_GAME,)
            g = dict(d, players=pl, game=[(pl[i][0], bytes([7, 0, 12]) + b'GAME ORIGIN'.ljust(22, b'\0') + bytes(13))])
            gb = mkt.encode(g)
            gd = mkt.parse(gb)
            assert mkt.encode(gd) == gb and gd['game'] == g['game'] and gb[116] == 1, (tag, 'a game entry round trip')
            x = bytearray(b)
            x[4] = 7
            y = bytearray(mkt.encode(dict(g, head=dict(h5, format=3), win=bytes(mkt.WIN_HEAD + 2 * h5['nc']) + d['win'])))
            y[4] = 2
            for z in [fix(x), fix(y), mkt.encode(dict(g, game=[])), mkt.encode(dict(g, game=g['game'] * 2)), tail5] \
                    + lrefuse:
                try:
                    mkt.parse(z)
                except mkt.Bad:
                    bad += 1
            assert bad == 18, (tag, bad)
            out.append(f'{tag} {len(b)} B')
    return True, ', '.join(out) + ': host = blob bytes, mkt.py round trip, hashes = the golden; format 2 read, a game entry ' \
        'round trip; formats 5 / 4 / 3 read, a loan round trip, a host-tail round trip (a cut tail: the file read, the ' \
        'tail dropped); 18 refusals each (ABI 7: format 1, ageing 0 / 3, nnew past np, ' \
        'open 4; ABI 8: format 7, format 2 + game, a game player without his entry, an entry twice; ABI 11: a loan with ' \
        'the switch off, a live loan of a player not on loan, nwin 1 closed; ABI 12: format 5 with a tail size)'


def _canon(d):
    """MC 15/11: a world's state without pids (the only value that depends on the order of the season ends): every
    club's tuple (cash, income, brand, div, level, place, nplace, streak) and its players in arrival order by (role,
    born, q, nat, flags, fa_since); the free agents as a sorted multiset; season, drift, the c6 seasons"""
    pl = d['players']
    cp = lambda p: (p[6], p[2], p[3], p[1], p[7], p[5])
    clubs = tuple((c[0], c[1], c[2], c[3], c[6], c[7], c[8], c[10], tuple(cp(pl[x]) for x in c[-1])) for c in d['clubs'])
    fa = tuple(sorted(cp(p) for p in pl if p[4] == -1))
    h = d['head']
    return (h['season'], h['drift'], tuple(d['c6_season'][:3]), clubs, fa)


def test_mktbin_c6_order():
    """C6's order test on the C engine (MC 15/11): one career season of the sample world with AAA and BBB ending as
    two slot-B groups, in both orders (the SMT2 file's two country-end events swapped; the tables from the oracle's
    league driver in integers, so they do not depend on the groups): the final worlds (NAME.MKT, SM_RUN_MKT_OUT) give
    the same canonical state, while the new players' pids differ (the only order-dependent value); both end with the
    three countries' c6 at season 1; and the oracle's own two runs agree. Then the same two files with the engine's
    league driver (SM_RUN_LEAGUE=none: every division driven, each group's legs at its own H events - the per-country
    legs, MC 15/11): the same canonical state again"""
    if not _have():
        return True, 'SKIP: no engine checkout (SCE_DIR)'
    import mkt
    import smw
    import test_oracle_i as T
    sw = T._sample_world()
    run = _host_sm_run()
    s = os.path.join(B.SCE, 'tests/market/sample')
    plan = {'AAA': 'B1', 'BBB': 'B2'}
    ev = []
    O.run(1, 1, 'calm', world=sw, quiet=True, league='int', plan=plan, events=ev)
    _, cidx = smw.snapshot(O.World(1, 'calm', sw))
    ends = [i for i, e in enumerate(ev) if e[0] == 'E' and not e[3]]
    assert len(ends) == 2 and ends[1] == ends[0] + 1 and ev[ends[0]][2] == ['AAA'] and ev[ends[1]][2] == ['BBB'], ends
    ev2 = list(ev)
    ev2[ends[0]], ev2[ends[1]] = ev[ends[1]], ev[ends[0]]
    got, drv = [], []
    with tempfile.TemporaryDirectory() as t:
        for k, e in enumerate((ev, ev2)):
            tf = os.path.join(t, f'tables-{k}.smt')
            open(tf, 'wb').write(smw.tables_bin(e, 1, cidx, True))
            for lg, out in (('', got), ('none', drv)):
                mf = os.path.join(t, f'w-{k}{lg}.MKT')
                env = dict(os.environ, SM_RUN_MKT_OUT=mf)
                if lg:
                    env['SM_RUN_LEAGUE'] = lg
                r = subprocess.run([run, os.path.join(s, 'world.smw'), tf, 'calm', '1', '/dev/null', '/dev/null', '1'],
                                   capture_output=True, text=True, env=env)
                assert r.returncode == 0, (k, lg, r.stderr[-300:])
                out.append(mkt.parse(open(mf, 'rb').read()))
    ca, cb = _canon(got[0]), _canon(got[1])
    assert ca == cb, 'the two orders: another canonical state'
    pa, pb = [p[0] for p in got[0]['players']], [p[0] for p in got[1]['players']]
    gen = sum(1 for p in got[0]['players'] if p[7] & 1)
    assert ca[2] == (1, 1, 1) and ca[0] == 2, ca[:3]
    pid_moves = sum(1 for c0, c1 in zip(got[0]['clubs'], got[1]['clubs'])
                    for x, y in zip(c0[-1], c1[-1]) if got[0]['players'][x][0] != got[1]['players'][y][0])
    assert pid_moves, 'the pids did not differ: the test proves nothing'
    st = [T.canonical(T._c6_run(1, p, league='int')[1]) for p in (plan, {'AAA': 'B2', 'BBB': 'B1'})]
    assert st[0] == st[1], 'the oracle: the two orders differ'
    assert _canon(drv[0]) == ca and _canon(drv[1]) == ca, 'the league driver per country: another canonical state'
    return True, (f'AAA, BBB ending as two slot-B groups in either order: the same canonical state ({len(pa)} / '
                  f'{len(pb)} records, {gen} generated), {pid_moves} squad places with another pid; c6 = season 1; '
                  f"the oracle agrees; the same with the engine's league driver playing each group's legs")


def _writes(h, f):
    """f() with the host's int 21h 40h calls recorded: their sizes"""
    sizes, orig = [], h._dos

    def dos():
        if (h.reg('eax') >> 8) & 0xFF == 0x40:
            sizes.append(h.reg('ecx'))
        return orig()
    h._dos = dos
    try:
        assert f() == 0
    finally:
        h._dos = orig
    return sizes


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
    files = {k: v for k, v in _w5_all().items() if k != 'src'}     # (+ the team files: mkt_hpid reads the human's)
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
    ctb, hp = _careerteam(files, c)
    ct = h.put_str(bytes(ctb))
    h.call(S['mkt_new_in'], 4, ct)
    assert item() == (0, 0, 0, 0) and not h.u32(S['mkt_ctx']), ('world 4', item())
    h.call(S['mkt_new_in'], 5, ct)
    x = h.u32(S['mkt_ctx'])
    assert x and item() == (0x5EED1234, 1, 1, DV), (B.MKT_ERR.get(h.u32(S['mkt_err'])), item())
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
    assert d['hpid'] == hp, 'hpid: careerTeam\'s slots -> PIDMAP pids (test_mktbin_hpid)'
    w = _writes(h, lambda: save(b'SAVE1.CAR'))           # (the write buffer, Regia 14/11: the same bytes, few writes)
    assert bytes(h.dos_files['SAVE1.MKT']) == b
    h.uc.mem_write(S['mkt_wbuf'], bytes(4))              # (0: every put its own write - the reference)
    w0 = _writes(h, lambda: save(b'SAVE1.CAR'))
    h.uc.mem_write(S['mkt_wbuf'], struct.pack('<I', 4096))
    assert bytes(h.dos_files['SAVE1.MKT']) == b, 'unbuffered: other bytes'
    big = [n for n in w if n > 4096]                     # (puts of a window or more written as they are; the rest
    assert big == [n for n in w0 if n > 4096], (big, w0[:3])         #  gathered: a write flushed when the next put would not fit,
    assert len(w) - len(big) <= (len(b) - sum(big)) // 3584 + len(big) + 1, len(w)   # > 7/8 of a window each)
    assert sum(w) == sum(w0) == len(b) and len(w) < len(w0) // 20, (len(w), len(w0))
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
                  f'NAME.MKT {len(b)} B = the world in memory (hashes {mem[0]:08x} {mem[1]:08x}), written in {len(w)} '
                  f'DOS writes (unbuffered {len(w0)}: the same bytes); 5 non-.CAR names, '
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
        w0 = struct.unpack('<IIII', h.rd(syms['mkt_waits'], 16))
        h.call(syms['mkt_save_tail'])
        assert struct.unpack('<IIII', h.rd(syms['mkt_waits'], 16)) == (w0[0] + writes, w0[1], w0[2], w0[3] + writes), \
            (i, 'the "saving" line only before a NAME.MKT write, the strip back after it')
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
                  + '; the name read before WriteFile clobbered A0; flags / registers kept; the "saving" line only before a write')


def _club(smw):
    """a club of World 2026-27 with a unique club-map key in the club range: (index, careerTeam's 2 bytes)"""
    import mksmw5
    nc = struct.unpack_from('<I', smw, 16)[0]
    base = mksmw5.HEADER + mksmw5.FILE_ENTRY * mksmw5.SLOTS
    keys = [struct.unpack_from('<I', smw, base + 4 * c)[0] for c in range(nc)]
    ok = [i for i, k in enumerate(keys) if i >= 100 and (k & 0xFF) < mksmw5.NCODE and k >> 16 < 256 and keys.count(k) == 1]
    return [(i, bytes([101 + (keys[i] & 0xFF), keys[i] >> 16])) for i in ok[:2]], nc


def _careerteam(files, c):
    """careerTeam (1,292 B) as a new career at club c loads it - its 76-B header's file / ordinal, the club's shipped
    records at their slots (the team record 0..15, its XTRA block 16..29) - and the hpid mkt_hpid must give: each
    slot's PIDMAP pid, SM_PID_NONE (0xFFFFFF) where no record"""
    import mksmw5
    import pidmap
    smw, pm = files['SMW5.DAT'], files['PIDMAP.W5']
    code, o = struct.unpack_from('<BxH', smw, mksmw5.HEADER + mksmw5.FILE_ENTRY * mksmw5.SLOTS + 4 * c)
    npid = struct.unpack_from('<I', pm, 16)[0]
    inv = {pidmap.pidmap_loc(pm, p): p for p in range(npid)}
    ct, want = bytearray(1292), [0xFFFFFF] * 32
    ct[0], ct[1] = 101 + (code & 127), o
    with tempfile.TemporaryDirectory() as t:
        for k, v in _W5['src'].items():
            open(os.path.join(t, k), 'wb').write(v)
        ref = pidmap.record_reader(t, 5)
        for s in range(30):
            loc = code << 16 | o << 5 | s
            r = ref(loc)
            if r:
                ct[76 + 38 * s:114 + 38 * s] = r
                want[s] = inv[loc]
    return ct, want


def _hpid(h, S, name=b'HP.CAR'):
    """the market in memory's hpid, read back through a save of its NAME.MKT"""
    import mkt
    h.dos_files[name.decode()] = b'hpid'
    assert h.call(S['mkt_save_car'], h.put_str(name)) == 0
    d = mkt.parse(bytes(h.dos_files[name.decode()[:-3] + 'MKT']))
    return d['hpid'], d['lg']


def _a3_case(red=None):
    """A3 on the host image (red: a define for the red twin's image): a World 2026-27 career at club c restarted at
    season 3 (MKT0 on 2, as an old .CAR after (c)) with careerTeam carrying, besides its own players: slot 30 = U, a
    player of another club whose identity (nat + name + position) is unique in the shipped files (bought before 4.3);
    slot 31 = A, an identity two shown records share; slot 2 = H, an identity a shown and a hidden (XTRA) record
    share; slot 1 = N, no record ('NOBODY TRIALIST'). The club's own players of slots 1 and 2 are so in no slot (sold
    before 4.3): Q-1 (MC 29/11, the SM_FA fallback) -> free agents, out of the human club, hsell 2. Returns (errors, info)"""
    import pidmap
    files = _w5_all()
    smw, pm = files['SMW5.DAT'], files['PIDMAP.W5']
    (c, _), _ = _club(smw)[0]
    ct, _ = _careerteam(files, c)
    npid = struct.unpack_from('<I', pm, 16)[0]
    with tempfile.TemporaryDirectory() as t:
        for k, v in _W5['src'].items():
            open(os.path.join(t, k), 'wb').write(v)
        ref = pidmap.record_reader(t, 5)
        recs = {}
        for f in sorted(_W5['src']):            # (every shipped record, as A3 reads them: team / XTRA / pool files)
            u = f.upper()
            if u.startswith('TMW5.') or u.startswith('RS5'):
                n = int(u[5:8]) if u.startswith('TMW5.') else int(u[3:6])
                code = n - 101 | (128 if u.startswith('RS5') else 0)
                b = _W5['src'][f]
                for o in range(struct.unpack_from('>H', b)[0]):
                    for sl in range(16):
                        r = b[2 + 684 * o + 76 + 38 * sl:2 + 684 * o + 114 + 38 * sl]
                        if r[3]:
                            recs[code << 16 | o << 5 | sl] = r
            elif u.startswith('XTW5.') or u.startswith('XP5'):
                n = int(u[5:8]) if u.startswith('XTW5.') else int(u[3:6])
                code = n - 101 | (128 if u.startswith('XP5') else 0)
                b = _W5['src'][f]
                k, e = struct.unpack_from('>HB', b)
                for o in range(k):
                    for sl in range(e):
                        r = b[3 + 38 * (o * e + sl):3 + 38 * (o * e + sl + 1)]
                        if r[3]:
                            recs[code << 16 | o << 5 | 16 + sl] = r
    inv = {}
    for p_ in range(npid):
        v = pidmap.pidmap_loc(pm, p_)
        if v != 0xFFFFFF:
            inv[v] = p_
    key = lambda r: (r[0], bytes(r[3:25]).split(b'\0')[0], r[26] & 0xE0)
    by = {}
    for loc, r in recs.items():
        by.setdefault(key(r), []).append(loc)
    own = {key(bytes(ct[76 + 38 * s:114 + 38 * s])) for s in range(30) if ct[76 + 38 * s + 3]}
    here = (ct[0] - 101) << 16 | ct[1] << 5
    pick = lambda f: next(k for k, v in sorted(by.items()) if k not in own and f(v))
    ku = pick(lambda v: len(v) == 1 and v[0] & 31 < 16 and v[0] & ~31 != here and v[0] in inv)
    ka = pick(lambda v: len(v) == 2 and all(x & 31 < 16 for x in v))
    kh = pick(lambda v: len(v) == 2 and sorted(x & 31 >= 16 for x in v) == [False, True])
    ct2 = bytearray(ct)
    for s_, k_ in ((30, ku), (31, ka), (2, kh)):
        ct2[76 + 38 * s_:114 + 38 * s_] = recs[by[k_][0]]
    nob = bytearray(ct[76 + 38:114 + 38])
    nob[3:26] = b'NOBODY TRIALIST'.ljust(23, b'\0')
    ct2[76 + 38:114 + 38] = nob
    pu = inv[by[ku][0]]
    sold = [inv[here | s_] for s_ in (1, 2)]    # (the club's own shipped players of slots 1 and 2: in no slot now)
    h = B.Host(B.market_bin(), B.loader_image((red,))) if red else _host()
    for k, v in files.items():
        if k != 'src':
            h.dos_files['DATA\\' + k.upper()] = bytes(v)
    S = h.lsyms
    h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED1234))
    h.uc.mem_write(S['mkt_item'], struct.pack('<IBBH', 0x5EED1234, 0, 2, DV))
    pct = h.put_str(bytes(ct2))
    errs = []
    r = h.call(S['mkt_restart_in'], 5, pct, 3)
    if r or not h.u32(S['mkt_ctx']):
        return [f'the restart: rc {r}, ctx {h.u32(S["mkt_ctx"])}'], ''
    lg = struct.unpack('<4H', h.rd(S['mkt_a3_log'], 8)) if 'mkt_a3_log' in S else None
    hp, _ = _hpid(h, S)
    cmo = 32 + 20 * (2 + 4 * 118)
    cu = next(i for i in range(struct.unpack_from('<I', smw, 16)[0]) if smw[cmo + 4 * i] == by[ku][0] >> 16
              and (smw[cmo + 4 * i + 2] | smw[cmo + 4 * i + 3] << 8) == (by[ku][0] >> 5 & 0xFF))
    mine, at_u = _records(h, c)[2], _records(h, cu)[2]
    if hp[30] != pu or pu not in mine or pu in at_u:
        errs.append(f'U (pid {pu}, {key(recs[by[ku][0]])[1]}) not claimed: hpid[30] {hp[30]:#x}, in the human club '
                    f'{pu in mine}, still at club {cu} {pu in at_u} (shown twice)')
    for s_, k_, tag in ((31, ka, 'A'), (2, kh, 'H')):
        ps = [inv.get(x) for x in by[k_]]
        if hp[s_] != 0xFFFFFF or any(x in mine for x in ps):
            errs.append(f'{tag} ({key(recs[by[k_][0]])[1]}, {len(ps)} records) claimed: hpid[{s_}] {hp[s_]:#x} (want NONE)')
    if hp[1] != 0xFFFFFF:
        errs.append(f'N claimed: hpid[1] {hp[1]:#x}')
    if lg is not None and lg != (1, 1, 2, 0):
        errs.append(f'mkt_a3_log {lg} (want claimed 1, none 1, ambiguous 2, rc 0)')
    import mkthook
    x = h.u32(S['mkt_ctx'])
    hsell = struct.unpack('<i', h.rd(x + mkthook.ctx_off('hsell')['hsell'], 4))[0]
    W = x + 4
    pcl = {struct.unpack_from('<I', q)[0]: struct.unpack_from('<h', q, 10)[0]
           for q in (h.rd(h.u32(W) + 16 * i, 16) for i in range(h.u32(W + 4)))}
    if any(p_ in mine or pcl.get(p_) != -1 for p_ in sold) or hsell != 2:
        errs.append(f'Q-1: the sold players {sold} at clubs {[pcl.get(p_) for p_ in sold]} (want -1, a free agent), '
                    f'in the human club {[p_ in mine for p_ in sold]}, hsell {hsell} (want 2)')
    h.call(S['mkt_stop'])
    if h.dpmi_block is not None or h.dpmi_allocs != h.dpmi_frees:
        errs.append(f'DPMI {h.dpmi_allocs} allocs, {h.dpmi_frees} frees')
    return errs, (f'U {key(recs[by[ku][0]])[1].decode()} (pid {pu}) claimed from club {cu}; A '
                  f'{key(recs[by[ka][0]])[1].decode()} x2 and H {key(recs[by[kh][0]])[1].decode()} (shown + hidden) NONE; '
                  f'N none; log {lg}; Q-1: the sold {sold} free agents, hsell {hsell}')


def test_mktbin_a3():
    """A3 (MC 29/11, strict; back with (c), Davide 29/11): the restart of an old World 2026-27 career claims a
    careerTeam player no own shipped record matched only when exactly one shipped record in the whole world (team,
    XTRA, pool files) has his nationality + name + position: U claimed (hpid, SmWorld at the human club, gone from his
    club: never shown twice); two shown homonyms (A) and a shown + a hidden one (H) stay NONE; no record (N) NONE;
    mkt_a3_log (1, 1, 2, 0); the DPMI scratch freed. A 4.3 career (every named slot matched) reads nothing: the
    restart = a fresh start (test_mktbin_load_half). Red twin -DMKT_RED_NOA3 FAILs (U at both clubs)"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    errs, info = _a3_case()
    assert not errs, errs
    rbad, _ = _a3_case('-DMKT_RED_NOA3')
    assert rbad, 'red twin -DMKT_RED_NOA3 passes'
    qbad, _ = _a3_case('-DMKT_RED_NOQ1')
    assert qbad and all(e.startswith('Q-1') for e in qbad), ('red twin -DMKT_RED_NOQ1', qbad)
    oc = []                                     # (c) and its red twin -DMKT_RED_NOC: an old .CAR (MKT0 zeroed, R rc 0)
    for red in (None, '-DMKT_RED_NOC'):
        h = B.Host(B.market_bin(), B.loader_image((red,))) if red else _host()
        S = h.lsyms
        h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED1234))
        h.uc.mem_write(S['mkt_item'], bytes(8))
        h.uc.mem_write(S['mkt_ps_log'] + 10, struct.pack('<H', 0))
        oc.append((h.call(S['mkt_load_car'], h.put_str(b'OLD.CAR'), 5, h.put_str(bytes(1292))),
                   struct.unpack('<IBBH', h.rd(S['mkt_item'], 8))))
    assert oc[0] == (2, (0x5EED1234, 0, 2, 0)), ('(c): an old .CAR waits', oc[0])
    assert oc[1][0] == 3 and oc[1][1][2] == 0, ('red twin -DMKT_RED_NOC passes', oc[1])
    return True, (info + '; red twin (-DMKT_RED_NOA3) FAILs: ' + ' | '.join(rbad) + '; red -DMKT_RED_NOQ1: ' + ' | '.join(qbad)
                  + f'; (c) an old .CAR: rc 2, on 2; red -DMKT_RED_NOC: rc {oc[1][0]}, on {oc[1][1][2]} (the market never starts)')


def test_mktbin_hpid():
    """hpid (h1-h4 step 1, MC 15/11): a new career's careerTeam slots -> the human club's pids by the shipped records
    (nationality + name, mkt_records' PIDMAP locs) = PIDMAP's pid of each slot's loc, team record and XTRA alike;
    no match -> SM_PID_NONE (a trialist, the same name of another nationality, an *ERR* slot, an empty slot); the
    scratch (SmLeague's rows) zeroed again; no human: all SM_PID_NONE; a .CAR loaded without its .MKT (and one whose
    .MKT is refused): the market waits, its restart at the next season end rebuilds hpid clean from careerTeam as
    it is then - a sold player's slot SM_PID_NONE, never the old save's pid; a team file missing (a half-applied
    install): MKT_E_SRC, the market off, no trap; a 4.2 .CAR (MKT0 on 0): no market, nothing read"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    files = _w5_all()
    (c, _), _ = _club(files['SMW5.DAT'])[0]
    nc = struct.unpack_from('<I', files['SMW5.DAT'], 16)[0]
    ct, want = _careerteam(files, c)
    n = sum(v != 0xFFFFFF for v in want)
    assert n >= 16 and any(v != 0xFFFFFF for v in want[16:]), (c, n, 'a club with XTRA players')
    trial = bytearray(ct[76:114])
    trial[3:26] = b'NOBODY TRIALIST'.ljust(23, b'\0')
    other = bytearray(ct[76 + 38:114 + 38])
    other[0] ^= 1                                       # (slot 1's name, another nationality)
    err = bytearray(ct[76 + 76:114 + 76])
    err[3:9] = b'*ERR* '
    ct2 = bytearray(ct)
    ct2[76 + 38 * 30:76 + 38 * 31] = trial
    ct2[76 + 38 * 31:76 + 38 * 32] = other
    ct2[76 + 76:114 + 76] = err                         # (slot 2: *ERR* over the name)
    want2 = list(want)
    want2[2] = 0xFFFFFF
    h = _host()
    for k, v in files.items():
        if k != 'src':
            h.dos_files['DATA\\' + k.upper()] = bytes(v)
    S = h.lsyms
    h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED1234))
    h.uc.mem_write(S['mkt_profile'], b'\x01')
    item = lambda: struct.unpack('<IBBH', h.rd(S['mkt_item'], 8))
    set_item = lambda *v: h.uc.mem_write(S['mkt_item'], struct.pack('<IBBH', *v, 0))
    out = []
    for tag, b, w in (('new career', ct, want), ('+ trialist, other nationality, *ERR*', ct2, want2)):
        h.call(S['mkt_new_in'], 5, h.put_str(bytes(b)))
        assert h.u32(S['mkt_ctx']), (tag, B.MKT_ERR.get(h.u32(S['mkt_err'])), h.u32(S['mkt_line']))
        got, lg = _hpid(h, S)
        assert got == w, (tag, [(i, hex(a), hex(e)) for i, (a, e) in enumerate(zip(got, w)) if a != e])
        assert not any(lg[len(lg) - 10 * nc:]), (tag, 'the scratch rows zeroed again')
        out.append(f'{tag}: {sum(v != 0xFFFFFF for v in got)} slots')
    h.call(S['mkt_new_in'], 5, h.put_str(bytes([250, 0]) + bytes(ct[2:])))    # (no human: all NONE)
    assert h.u32(S['mkt_ctx']) and _hpid(h, S)[0] == [0xFFFFFF] * 32
    # a .CAR without its .MKT, then one with a refused .MKT: on 2, then the restart at season 3 rebuilds hpid from the
    # careerTeam of then (slot 0 sold: empty; a trialist in 30) - not the pids of the save
    h.call(S['mkt_new_in'], 5, h.put_str(bytes(ct)))
    car = bytes((i * 7 + 3) & 0xFF for i in range(9000))
    h.dos_files['OLD.CAR'] = car
    assert h.call(S['mkt_save_car'], h.put_str(b'OLD.CAR')) == 0
    mk = bytes(h.dos_files['OLD.MKT'])
    ct3 = bytearray(ct)
    ct3[76:114] = bytes(38)
    ct3[76 + 38 * 30:76 + 38 * 31] = trial
    want3 = list(want)
    want3[0] = 0xFFFFFF
    for tag, mkf in (('no .MKT', None), ('a refused .MKT', mk[:-1])):
        h.dos_files.pop('OLD.MKT', None)
        if mkf is not None:
            h.dos_files['OLD.MKT'] = mkf
        set_item(0x5EED1234, 1, 1)
        p3 = h.put_str(bytes(ct3))
        r = h.call(S['mkt_load_car'], h.put_str(b'OLD.CAR'), 5, p3)
        assert r and not h.u32(S['mkt_ctx']) and item()[2] == 2, (tag, r, item())
        assert h.call(S['mkt_restart_in'], 5, p3, 3) == 0 and h.u32(S['mkt_ctx']) and item()[2] == 1, tag
        got, lg = _hpid(h, S)
        assert got == want3 and not any(lg[len(lg) - 10 * nc:]), (tag, [(i, hex(a), hex(e)) for i, (a, e) in enumerate(zip(got, want3)) if a != e])
        out.append(f'{tag}: restart at 3 = {sum(v != 0xFFFFFF for v in got)} slots, clean')
    # a half-applied install: the club's team file gone -> MKT_E_SRC, the market off (a new career and a restart)
    tf = next(k for k in files if k.upper() in ('TMW5.%03d' % ct[0], 'TEAM.%03d' % ct[0]))
    del h.dos_files['DATA\\' + tf.upper()]
    h.call(S['mkt_new_in'], 5, h.put_str(bytes(ct)))
    assert not h.u32(S['mkt_ctx']) and h.u32(S['mkt_err']) == E['MKT_E_SRC'] & 0xFFFFFFFF, B.MKT_ERR.get(h.u32(S['mkt_err']))
    set_item(0x5EED1234, 1, 2)
    r = h.call(S['mkt_restart_in'], 5, h.put_str(bytes(ct)), 3)
    assert r & 0xFFFFFFFF == E['MKT_E_SRC'] & 0xFFFFFFFF and not h.u32(S['mkt_ctx']) and item()[2] == 2, (r, item())
    out.append(f'{tf} missing: MKT_E_SRC, off (new career and restart)')
    set_item(0, 0, 0)                                   # (a 4.2 .CAR: MKT0 on 0, R ran on it - (c), Davide 29/11:
    h.uc.mem_write(S['mkt_ps_log'] + 10, struct.pack('<H', 0))   #  it waits, on 2, the market at its next season end)
    assert h.call(S['mkt_load_car'], h.put_str(b'OLD.CAR'), 5, h.put_str(bytes(ct))) == 2 and not h.u32(S['mkt_ctx'])
    assert item()[1:3] == (0, 2), ('(c): a 4.2 .CAR waits, REALISTIC', item())
    h.call(S['mkt_stop'])
    assert h.dpmi_block is None and h.dpmi_allocs == h.dpmi_frees
    return True, f'club {c} ({n} records, XTRA incl.): ' + '; '.join(out) + '; a 4.2 .CAR: on 2 ((c)), nothing read'


def test_mktbin_load_half():
    """the load half (MC 13/11 S1/S3, MC 14/11 (1): never half applied): a saved pair loads back (mkt_load_car: the
    .CAR's FNV-1a read back, NAME.MKT through the engine's reader into a fresh block) = the world that was saved
    (hashes, human, season) and saves again to the same bytes; every refusal leaves the market off (no block, no
    leak), MKT0.on = 2, one box, the item's seed / profile kept: a missing .MKT, a .CAR changed (FNV), a .MKT cut by a
    byte / a byte more / a byte flipped / another mode / a v3 file (rules 3, before C6; MC 15/11 Q4) / a league leg
    played, the item's seed / profile not the .MKT's,
    careerTeam another club, MARKET.BIN missing; on 0 (a DISATTIVATO career or a .CAR from before 4.3, M-c): off, rc 3,
    no box, nothing read; a new career DISATTIVATO: no market, item zeroed, no .MKT; on 2:
    off, no box, nothing read; another world / a .SEA: nothing. A good load after each refusal still works. The
    restart (mkt_restart_in at season 3): on 1, = a fresh start at 3, its next save a new pair that loads back"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mkt
    files = {k: v for k, v in _w5_all().items() if k != 'src'}     # (+ the team files: mkt_hpid)
    (c, ct), (c2, ct2) = _club(files['SMW5.DAT'])[0]
    h = _host()
    for k, v in files.items():
        h.dos_files['DATA\\' + k.upper()] = bytes(v)
    S = h.lsyms
    item = lambda: struct.unpack('<IBBH', h.rd(S['mkt_item'], 8))
    set_item = lambda *v: h.uc.mem_write(S['mkt_item'], struct.pack('<IBBH', *v, 0))
    h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED1234))
    h.uc.mem_write(S['mkt_profile'], b'\x01')
    pct, pct2 = h.put_str(bytes(_careerteam(files, c)[0])), h.put_str(bytes(_careerteam(files, c2)[0]))
    h.call(S['mkt_new_in'], 5, pct)
    x = h.u32(S['mkt_ctx'])
    assert x, B.MKT_ERR.get(h.u32(S['mkt_err']))
    assert struct.unpack('<IIII', h.rd(S['mkt_waits'], 16)) == (0, 0, 1, 1), 'a new career: the "preparing" line, the strip back'
    h.call(S['mkt_new_in'], 4, pct)
    assert struct.unpack('<IIII', h.rd(S['mkt_waits'], 16)) == (0, 0, 1, 1), 'world 4: no market, no line'
    h.call(S['mkt_new_in'], 5, pct)
    x = h.u32(S['mkt_ctx'])
    car = bytes((i * 131 + 7) & 0xFF for i in range(163689))
    h.dos_files['SAVE1.CAR'] = car
    assert h.call(S['mkt_save_car'], h.put_str(b'SAVE1.CAR')) == 0
    mk = bytes(h.dos_files['SAVE1.MKT'])
    mem = _hash(h, x)
    good = (0x5EED1234, 1, 1)
    boxes = lambda: h.u32(S['mkt_boxes'])

    def load(name, world=5, ctp=pct, it=good):
        set_item(*it)
        b0 = boxes()
        r = h.call(S['mkt_load_car'], h.put_str(name), world, ctp)
        r = r - (1 << 32) if r >= 1 << 31 else r
        assert h.u32(S['mkt_load_rc']) == r & 0xFFFFFFFF
        return r, h.u32(S['mkt_ctx']), boxes() - b0

    waits = lambda: struct.unpack('<IIII', h.rd(S['mkt_waits'], 16))

    def ok_load(tag):
        w0 = waits()
        r, x, nb = load(b'SAVE1.CAR')
        assert waits() == (w0[0], w0[1] + 1, w0[2], w0[3] + 1), (tag, 'one "loading" line, then the strip back', w0, waits())
        assert r == 0 and x and nb == 0 and item() == good + (0,), (tag, B.MKT_ERR.get(r, r), item())
        assert _hash(h, x) == mem and h.u32(S['mkt_load_fnv']) == mkt.fnv1a(car), tag
        return x

    x = ok_load('first')
    assert h.u32(x + 4 + SEASON_AT) == 1
    h.dos_files['SAVE1.MK!'] = h.dos_files.pop('SAVE1.MKT')   # (a save cut between the remove and the rename: the
    h.dos_files['SAVE1.MK$'] = b'cut'                        #  load recovers MK! as NAME.MKT, drops a stale MK$)
    ok_load('recover')
    assert bytes(h.dos_files['SAVE1.MKT']) == mk and 'SAVE1.MK!' not in h.dos_files and 'SAVE1.MK$' not in h.dos_files
    h.dos_files['SAVE1.CAR'] = car
    assert h.call(S['mkt_save_car'], h.put_str(b'SAVE1.CAR')) == 0 and bytes(h.dos_files['SAVE1.MKT']) == mk, 'save again'
    d = mkt.parse(mk)
    lg = bytearray(d['lg'])
    lg[40] = 1                                              # (a leg played: SmLeague.done[0], country 0; C6)
    leg = mkt.encode(dict(d, lg=bytes(lg)))
    mode = bytearray(mk)
    mode[112] = 1
    v3 = bytearray(mk)                                      # C6 (MC 15/11 Q4): a .MKT of rules v3 (before C6: no
    v3[6:8] = struct.pack('<H', 3)                          #  SM_F_AGED parity, the 8-B season-end head), its FNV
    v3[-4:] = struct.pack('<I', mkt.fnv1a(bytes(v3[:-4])))  #  valid: refused by the rules check -> the box, market off
    try:
        mkt.parse(bytes(v3))
        raise AssertionError('mkt.py read a v3 .MKT')
    except mkt.Bad:
        pass
    rec = bytes([1]) + bytes(mkt.WIN_HEAD4 - 1)            # (ABI 9: an open window record, phase 1, no buyers - a file
    h5 = d['head']                                          #  the engine reads; the exe keeps MKT_NWIN = 1 records)
    win1 = mkt.encode(dict(d, head=dict(h5, open=1, nwin=1), win=rec + d['win']))
    win2 = mkt.encode(dict(d, head=dict(h5, open=1, nwin=2), win=rec + rec + d['win']))
    assert mkt.parse(win2)['head']['nwin'] == 2             # (valid for the engine: only the exe's guard refuses it)
    pm = bytes(files['PIDMAP.W5'])
    cases = [('a missing .MKT', 'SAVE2.CAR', {'SAVE2.CAR': car}, {}, 'MKT_E_NOMKT'),
             ('2 open window records (MKT_NWIN 1)', 'SAVE1.CAR', {'SAVE1.MKT': win2}, {}, 'MKT_E_MKT'),
             ('a .CAR changed by a byte', 'SAVE1.CAR', {'SAVE1.CAR': car[:-1] + b'\0'}, {}, 'MKT_E_PAIR'),
             ('the .MKT cut by a byte', 'SAVE1.CAR', {'SAVE1.MKT': mk[:-1]}, {}, 'MKT_E_MKT'),
             ('the .MKT a byte more', 'SAVE1.CAR', {'SAVE1.MKT': mk + b'\0'}, {}, 'MKT_E_MKT'),
             ('a .MKT byte flipped', 'SAVE1.CAR', {'SAVE1.MKT': mk[:700000] + bytes([mk[700000] ^ 1]) + mk[700001:]}, {},
              'MKT_E_MKT'),
             ('another mode', 'SAVE1.CAR', {'SAVE1.MKT': bytes(mode)}, {}, 'MKT_E_MKT'),
             ('a v3 .MKT (rules 3, before C6)', 'SAVE1.CAR', {'SAVE1.MKT': bytes(v3)}, {}, 'MKT_E_MKT'),
             ('a league leg played', 'SAVE1.CAR', {'SAVE1.MKT': leg}, {}, 'MKT_E_LEG'),
             ('the item\'s seed', 'SAVE1.CAR', {}, {'it': (0x5EED1235, 1, 1)}, 'MKT_E_PAIR'),
             ('the item\'s profile', 'SAVE1.CAR', {}, {'it': (0x5EED1234, 0, 1)}, 'MKT_E_PAIR'),
             ('careerTeam another club', 'SAVE1.CAR', {}, {'ctp': pct2}, 'MKT_E_PAIR'),
             ('MARKET.BIN missing', 'SAVE1.CAR', {'DATA\\MARKET.BIN': None}, {}, 'MKT_E_OPEN'),
             ('PIDMAP.W5 tag', 'SAVE1.CAR', {'DATA\\PIDMAP.W5': b'X' + pm[1:]}, {}, 'MKT_E_SRC'),
             ('PIDMAP.W5 another world', 'SAVE1.CAR', {'DATA\\PIDMAP.W5': pm[:5] + b'\4' + pm[6:]}, {}, 'MKT_E_SRC'),
             ('PIDMAP.W5 another count', 'SAVE1.CAR', {'DATA\\PIDMAP.W5': pm[:16] + bytes([pm[16] ^ 1]) + pm[17:]}, {},
              'MKT_E_SRC'),
             ('no PIDMAP.W5', 'SAVE1.CAR', {'DATA\\PIDMAP.W5': None}, {}, 'MKT_E_SRC')]
    out = []
    for tag, name, edit, kw, want in cases:
        keep = {k: h.dos_files.get(k) for k in edit}
        for k, v in edit.items():
            if v is None:
                h.dos_files.pop(k, None)
            else:
                h.dos_files[k] = v
        it = kw.get('it', good)
        r, x, nb = load(name.encode(), ctp=kw.get('ctp', pct), it=it)
        assert r == E[want] and not x and nb == 1, (tag, B.MKT_ERR.get(r, r), x, nb)
        assert item() == (it[0], it[1], 2, 0), (tag, item())
        assert h.dpmi_block is None and h.dpmi_allocs == h.dpmi_frees, (tag, 'a block left')
        for k, v in keep.items():
            if v is None:
                h.dos_files.pop(k, None)
            else:
                h.dos_files[k] = v
        out.append(tag)
        ok_load(tag)
    h.dos_files['SAVE1.MKT'] = win1                       # (the guard's control: 1 open record = MKT_NWIN loads)
    r, x, nb = load(b'SAVE1.CAR')
    assert r == 0 and x and h.u32(x + 4 + SEASON_AT) and h.rd(x + 4 + NWIN_AT, 1)[0] == 1, ('1 open record', B.MKT_ERR.get(r, r))
    h.call(S['mkt_stop'])
    h.dos_files['SAVE1.MKT'] = mk
    out.append('1 open record loads (MKT_NWIN), 2 refused')
    ok_load('after the open records')
    # MC 14/11 C: the .CAR's FNV from LoadFile's buffer (mkt_car_hash), no read back: the file gone from the disk loads
    # the same; a buffer not the saved .CAR's bytes = MKT_E_PAIR; the flag is the next load's only (consumed)
    pcar = h.put_str(car)
    h.dos_files.pop('SAVE1.CAR')
    h.call(S['mkt_car_hash'], pcar, len(car))
    ok_load('the .CAR hashed in memory')
    assert h.u32(S['mkt_car_mem']) == 0
    r, x, nb = load(b'SAVE1.CAR')
    assert r == E['MKT_E_OPEN'] and not x and nb == 1, ('no hash, no file', r)  # (read back: no file there)
    h.call(S['mkt_car_hash'], pcar, len(car) - 1)
    r, x, nb = load(b'SAVE1.CAR')
    assert r == E['MKT_E_PAIR'] and not x and nb == 1 and h.u32(S['mkt_car_mem']) == 0, ('a buffer of other bytes', r)
    h.dos_files['SAVE1.CAR'] = car
    ok_load('read back again')
    # MC 14/11 D: a load checks PIDMAP.W5's header only (tag, format, world, its counts' size = SMW5's entry); a body
    # byte changed loads, and mkt_records (it reads the file whole at each use) refuses it
    h.dos_files['DATA\\PIDMAP.W5'] = pm[:-1] + bytes([pm[-1] ^ 1])
    x = ok_load('PIDMAP.W5 body: the load reads the header only')
    assert _records(h, c)[0] == E['MKT_E_SRC'], ('mkt_records on a changed PIDMAP.W5', _records(h, c)[0])
    h.dos_files['DATA\\PIDMAP.W5'] = pm
    ok_load('PIDMAP.W5 back')
    psl = lambda v: h.uc.mem_write(S['mkt_ps_log'] + 10, struct.pack('<H', v))   # (R's rc: mkt_prevslot runs first)
    a0, w0 = h.dpmi_allocs, waits()                          # on 0 + R rc 5 (M-c): a 4.3 career started DISATTIVATO:
    psl(5)                                                   #  off, silently, nothing read
    r, x, nb = load(b'SAVE1.CAR', it=(0, 0, 0))
    assert r == 3 and not x and nb == 0 and item() == (0, 0, 0, 0) and h.dpmi_allocs == a0 and waits() == w0, (r, item())
    for rc_ in (0, 1, 2, 3):                                 # on 0 + R rc 0-3 ((c), Davide 29/11): a .CAR from before
        psl(rc_)                                             #  4.3 (no MKT0) waits: on 2, REALISTIC, seeded, no box,
        a0, w0 = h.dpmi_allocs, waits()                      #  nothing read - the market at its next season end
        r, x, nb = load(b'SAVE1.CAR', it=(0, 0, 0))
        assert (r == 2 and not x and nb == 0 and item() == (0x5EED1234, 0, 2, 0) and h.dpmi_allocs == a0
                and waits() == w0), ('(c)', rc_, r, item())
    psl(5)
    # M-c: a new career DISATTIVATO (mkt_profile 2): the item zeroed (on 0), no market, no line; mkt_rowseen cleared
    h.uc.mem_write(S['mkt_profile'], struct.pack('<H', 2))
    h.uc.mem_write(S['mkt_rowseen'], b'\x01')
    a0, w0 = h.dpmi_allocs, waits()
    h.call(S['mkt_new_in'], 5, pct)
    assert (not h.u32(S['mkt_ctx']) and item() == (0, 0, 0, DV) and h.dpmi_allocs == a0 and waits() == w0
            and h.rd(S['mkt_rowseen'], 1) == b'\0'), ('DISATTIVATO', item())
    h.dos_files['SAVE9.CAR'] = car
    assert h.call(S['mkt_save_car'], h.put_str(b'SAVE9.CAR')) == 1 and 'SAVE9.MKT' not in h.dos_files, 'OFF: no .MKT'
    h.uc.mem_write(S['mkt_profile'], struct.pack('<H', 1))
    for args, want in (((b'SAVE1.CAR', 5, pct, (7, 1, 2)), 2), ((b'SAVE1.CAR', 4), 1), ((b'SAVE1.SEA',), 1)):
        a0, w0 = h.dpmi_allocs, waits()
        r, x, nb = load(*args)
        assert r == want and not x and nb == 0 and h.dpmi_allocs == a0 and waits() == w0, (args, r)
    set_item(0x5EED1234, 1, 2)                                # the restart at the next season end (season 3)
    w0 = waits()
    assert h.call(S['mkt_restart_in'], 4, pct, 3) == 1 and h.call(S['mkt_restart_in'], 5, pct, 0) == 1 and h.call(S['mkt_restart_in'], 5, pct, 1) == 1
    assert waits() == w0, ('nothing to restart: no line', w0, waits())
    assert h.call(S['mkt_restart_in'], 5, pct, 3) == 0 and item() == good + (0,)    # (a restart keeps the item's ageing byte)
    assert waits() == (w0[0], w0[1], w0[2] + 1, w0[3] + 1), ('MC 29/11: the restart - one "preparing" line over sm_init '
                                                             'and the sweeps, then the strip back', w0, waits())
    x = h.u32(S['mkt_ctx'])
    m3 = _hash(h, x)
    assert h.u32(x + 4 + SEASON_AT) == 3 and h.call(S['mkt_restart_in'], 5, pct, 4) == 1
    h2 = _host()
    r, y = h2.start(files, key=(ct[0] - 101) | ct[1] << 16, seed=0x5EED1234, profile=1, season=3)
    assert r == 0 and _hash(h2, y) == m3, 'restart = a fresh start at season 3'
    h.dos_files['SAVE3.CAR'] = car[::-1]
    assert h.call(S['mkt_save_car'], h.put_str(b'SAVE3.CAR')) == 0
    r, x, nb = load(b'SAVE3.CAR')
    assert r == 0 and x and _hash(h, x) == m3 and nb == 0, B.MKT_ERR.get(r, r)
    # MC 16/11 (memsize 8, under 16 MB): no DPMI block is no missing data - a new career there starts with on 2 and no
    # box; a good pair loaded there: MKT_E_ALLOC, on 2, no box (no "DATA MISSING"); the season end tries again: still
    # no memory -> on 2, quiet; memory back -> on 1, the market fresh at that season
    h.call(S['mkt_stop'])
    h.dpmi_fail = True
    b0 = boxes()
    h.call(S['mkt_new_in'], 5, pct)
    assert not h.u32(S['mkt_ctx']) and item() == good[:2] + (2, DV) and boxes() == b0, ('low memory new', item())
    r, x, nb = load(b'SAVE3.CAR')
    assert r == E['MKT_E_ALLOC'] and not x and nb == 0 and item() == good[:2] + (2, 0), ('low memory load', r, nb, item())
    r = h.call(S['mkt_restart_in'], 5, pct, 4)
    assert (r - (1 << 32) if r >= 1 << 31 else r) == E['MKT_E_ALLOC'] and item() == good[:2] + (2, 0) and boxes() == b0
    h.dpmi_fail = False
    assert h.call(S['mkt_restart_in'], 5, pct, 4) == 0 and item() == good + (0,) and h.u32(S['mkt_ctx'])
    h.call(S['mkt_stop'])
    assert h.dpmi_block is None and h.dpmi_allocs == h.dpmi_frees
    return True, (f'pair {len(car)} + {len(mk)} B loads back = saved (hashes {mem[0]:08x} {mem[1]:08x}), saves again '
                  f'byte-identical; {len(out)} refusals (box, off, on 2, no block): ' + ', '.join(out)
                  + '; a cut save\'s MK! recovered, MK$ dropped; on 0 + DV (a 4.3 OFF career): silent off; on 0 from before 4.3: on 2 ((c)), no box; a DISATTIVATO start: no market, no .MKT; on 2 / world 4 / .SEA: nothing read; restart at 3 = fresh, '
                  f'its pair loads back; no DPMI memory (memsize 8): new / load on 2 with no box, the season end retries; '
                  f'DPMI {h.dpmi_allocs} allocs = frees')


def test_mktbin_load_name():
    """mkt_load_name / mkt_loaded as the exe links them (-DMKT_SITES): LoadCareerFile's `call LoadFile` chained - the
    name taken from A0 first, then a jmp to the previous target (it runs once, its flags and registers reach the
    caller as it left them); mkt_loaded (engine.after_process) then loads that career's NAME.MKT by MKT_WORLD /
    MKT_CT: the saved world back"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    img, syms, end = B.loader_image(('-DMKT_SITES',), B.ROOTS + ['mkt_load_name', 'mkt_loaded', 'mkt_save_tail', 'mkt_car', 'mkt_load_pre',
                                                                'mkt_load_post'],
                                    dict(SITE_EXT, MKT_ACPP=H2_ACPP, MKT_D0=H2_D0))
    assert end <= SITE_EXT['MKT_SAVE_PREV'], hex(end)
    A = {k: B.LOADER_AT + v for k, v in SITE_EXT.items()}
    img = bytearray(img)
    mark = B.LOADER_AT + H2_MARK
    car = bytes(range(256)) * 400
    # the previous target (LoadFile's stand-in): inc [mark]; mov [A0], 0; mov [D1], len(car) (the bytes read into
    # [A1]); mov eax, 1234h; cmp dword [zfw], 1 (ZF = 1: read, by the test's word - no code rewrite: Unicorn keeps
    # translated blocks); ret
    zfw = B.LOADER_AT + 0xF870
    prev = (b'\xff\x05' + struct.pack('<I', mark) + b'\xc7\x05' + struct.pack('<I', A['MKT_A0']) + bytes(4)
            + b'\xc7\x05' + struct.pack('<II', A['MKT_D1'], len(car))
            + b'\xb8' + struct.pack('<I', 0x1234) + b'\x83\x3d' + struct.pack('<I', zfw) + b'\x01\xc3')
    off = SITE_EXT['MKT_LOADFILE']
    img[off:off + len(prev)] = prev
    h = B.Host(B.market_bin(), (bytes(img), syms, end))
    files = {k: v for k, v in _w5_all().items() if k != 'src'}     # (+ the team files: mkt_hpid)
    for k, v in files.items():
        h.dos_files['DATA\\' + k.upper()] = bytes(v)
    (c, ct), _ = _club(files['SMW5.DAT'])[0]
    h.uc.mem_write(A['MKT_CT'], ct)
    h.uc.mem_write(A['MKT_WORLD'], b'\x05')
    h.uc.mem_write(syms['mkt_seed_force'], struct.pack('<I', 77))
    h.call(syms['mkt_new_in'], 5, A['MKT_CT'])
    x = h.u32(syms['mkt_ctx'])
    mem = _hash(h, x)
    h.dos_files['C1.CAR'] = car
    assert x and h.call(syms['mkt_save_car'], h.put_str(b'C1.CAR')) == 0
    h.call(syms['mkt_stop'])
    pbuf = h.put_str(car)                       # (LoadFile's buffer: the stand-in "read" the file there)
    import mkt

    def run(zf):
        h.uc.mem_write(zfw, struct.pack('<I', zf))  # (ZF 0: a failed read)
        h.uc.mem_write(A['MKT_A0'], struct.pack('<I', h.put_str(b'C1.CAR')))
        h.uc.mem_write(A['MKT_A1'], struct.pack('<I', pbuf))
        h.uc.mem_write(A['MKT_D1'], bytes(4))
        h.uc.mem_write(mark, bytes(4))
        h.uc.mem_write(syms['mkt_load_fnv'], bytes(4))
        for k, rg in enumerate(('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')):
            h.reg(rg, 0x01010000 * (k + 1))
        h.call(syms['mkt_load_name'])
        assert h.u32(mark) == 1 and h.reg('eax') == 0x1234 and bool(h.reg('eflags') & 0x40) == zf, \
            ('the previous target, as it left', zf, h.u32(mark), hex(h.reg('eax')), hex(h.reg('eflags')))
        assert all(h.reg(rg) == 0x01010000 * (k + 1) for k, rg in enumerate(('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')))
        assert h.rd(syms['mkt_car'], 7) == b'C1.CAR\0' and not h.u32(syms['mkt_ctx'])
        assert h.u32(syms['mkt_car_mem']) == zf and h.u32(syms['mkt_load_fnv']) == (mkt.fnv1a(car) if zf else 0), \
            'MC 14/11 C: the hash of LoadFile\'s buffer, only when it read the file'

    run(False)
    run(True)
    del h.dos_files['C1.CAR']                   # (the hash from memory: the .CAR is not read back)
    xteam = B.LOADER_AT + B.MKT_SWEEP_EXT['MKT_XTEAM']
    h.uc.mem_write(xteam, b'\x65\x03')         # (xtra_wage's cached block: a team word)
    h.call(syms['mkt_loaded'])
    assert h.rd(xteam, 2) == b'\xff\xff', ('MC 22/11: mkt_loaded drops xtra_wage\'s cached block', h.rd(xteam, 2).hex())
    x = h.u32(syms['mkt_ctx'])
    assert x and h.u32(syms['mkt_load_rc']) == 0 and _hash(h, x) == mem, B.MKT_ERR.get(h.u32(syms['mkt_load_rc']))
    assert not h.u32(syms['mkt_car_mem'])
    return True, ('name from A0 before LoadFile (it clobbers A0), LoadFile once, its eax / ZF / registers kept; the .CAR '
                  'hashed from [A1] for D1 bytes only on ZF = 1 (MC 14/11 C); mkt_loaded with no .CAR on the disk: the pair back, '
                  'xtra_wage\'s cached team word dropped (0xFFFF, MC 22/11)')


def test_mktbin_season_site():
    """mkt_season as the exe links it (-DMKT_SITES; engine.after_season, sacups' DONE at every season start): on 0 / 1
    = nothing (MC 30/11: one compare); on 2 at a new career's first season (seasonPlaying = MKT_Y0 126: season 1) =
    nothing; on 2 at seasonPlaying 128 = mkt_restart_in at season 3 (the line 2 then 3, on 1, SmWorld at season 3); low
    memory (no DPMI block) = MKT_E_ALLOC at once, on 2, the line 2 then 3 (the screen back), no box, no sweep (MC 30/11:
    fails fast, stays on 2); red twin (-DMKT_Y0=127u: a base off by one) FAILs (season 2, not 3)"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    files = {k: v for k, v in _w5_all().items() if k != 'src'}
    (c, _), _ = _club(files['SMW5.DAT'])[0]
    ctb = bytes(_careerteam(files, c)[0])
    ext = dict(SITE_EXT, MKT_CT=0x70000, MKT_SEASONP=0x70800)

    def run(defines):
        img, syms, end = B.loader_image(('-DMKT_SITES',) + defines, B.ROOTS + ['mkt_season', 'mkt_restart', 'mkt_waits'],
                                        dict(ext, MKT_ACPP=H2_ACPP, MKT_D0=H2_D0))
        assert end <= SITE_EXT['MKT_SAVE_PREV'], hex(end)
        A = {k: B.LOADER_AT + v for k, v in ext.items()}
        h = B.Host(B.market_bin(), (bytes(img), syms, end))
        for k, v in files.items():
            h.dos_files['DATA\\' + k.upper()] = bytes(v)
        h.uc.mem_write(A['MKT_CT'], ctb)
        h.uc.mem_write(A['MKT_WORLD'], b'\x05')
        item = lambda: struct.unpack('<IBBH', h.rd(syms['mkt_item'], 8))
        set_item = lambda *v: h.uc.mem_write(syms['mkt_item'], struct.pack('<IBBH', *v, 0))
        waits = lambda: struct.unpack('<IIII', h.rd(syms['mkt_waits'], 16))
        sp = lambda v: h.uc.mem_write(A['MKT_SEASONP'], bytes([v]))
        errs = []
        for on in (0, 1):                               # (on 0 / 1: nothing, whatever the season)
            set_item(0x5EED1234, 1, on)
            sp(128)
            w0, a0 = waits(), h.dpmi_allocs
            h.call(syms['mkt_season'])
            if item() != (0x5EED1234, 1, on, 0) or waits() != w0 or h.dpmi_allocs != a0 or h.u32(syms['mkt_ctx']):
                errs.append(f'on {on}: touched (item {item()}, waits {w0} -> {waits()})')
        set_item(0x5EED1234, 1, 2)                      # (a new career's first season: 1 - nothing)
        sp(126)
        w0 = waits()
        h.call(syms['mkt_season'])
        if item()[2] != 2 or waits() != w0 or h.u32(syms['mkt_ctx']):
            errs.append(f'season 1 (seasonPlaying 126): restarted (item {item()}, waits {w0} -> {waits()})')
        h.dpmi_fail = True                              # (low memory: fails fast, on 2, the screen back, no box)
        sp(128)
        w0, b0 = waits(), h.u32(syms['mkt_boxes'])
        h.call(syms['mkt_season'])
        if (item()[2] != 2 or h.u32(syms['mkt_ctx']) or h.u32(syms['mkt_boxes']) != b0
                or waits() != (w0[0], w0[1], w0[2] + 1, w0[3] + 1)):
            errs.append(f'low memory: item {item()}, waits {w0} -> {waits()}, boxes +{h.u32(syms["mkt_boxes"]) - b0}')
        h.dpmi_fail = False
        w0 = waits()
        h.call(syms['mkt_season'])                      # (memory back: the restart at season 3)
        x = h.u32(syms['mkt_ctx'])
        if not x or item()[2] != 1 or waits() != (w0[0], w0[1], w0[2] + 1, w0[3] + 1):
            errs.append(f'seasonPlaying 128: no restart (ctx {x:#x}, item {item()}, waits {w0} -> {waits()})')
        elif h.u32(x + 4 + SEASON_AT) != 3:
            errs.append(f'seasonPlaying 128: restarted at season {h.u32(x + 4 + SEASON_AT)} (want 3)')
        h.call(syms['mkt_stop'])
        return errs
    errs = run(())
    assert not errs, errs
    red = run(('-DMKT_Y0=127u',))
    assert red, 'red twin (-DMKT_Y0=127u) passed'
    return True, ('on 0 / 1: nothing (no line, no memory, no market); on 2 at season 1 (seasonPlaying 126): nothing; low '
                  'memory: on 2, line 2 + 3, no box, no market; seasonPlaying 128: restart at season 3, on 1; red twin '
                  '(-DMKT_Y0=127u) FAILs: ' + ' | '.join(red))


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


def test_mktbin_h3_frame():
    """h3's frame rule (mkth3.c mkt_frame, MC 15/11 Q4) = tools/cpumarket/h3frame.py frame16: every CPU club at the
    start and after every window of the oracle's run (3 seasons, realistic), generated players hidden (h3a) and shown
    (h3b): the same 16 slots and the same nogk / empty / hidden-generated counts"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import h3frame as H
    h = _host()
    buf = h.put_str(bytes(4 * 32 * 3 + 2 * 32 + 32 + 16 + 16))
    PID, LOC, Q, ROLE, SR, OUT = buf, buf + 128, buf + 256, buf + 320, buf + 352, buf + 368
    RI = {r: k for k, r in enumerate('GDMA')}
    st = {'frames': 0, 'nogk': 0, 'empty': 0, 'gen': 0}
    loc, sr = {}, {}

    def sweep(w):
        if not loc:
            for c in w.clubs:
                for s, p in enumerate(c.players):
                    loc[p] = (c.idx, 0, s)
                sr[c.idx] = bytes(RI[w.players[c.players[s]].role] if s < len(c.players) else 0xFF for s in range(16))
        for c in w.clubs:
            if w.is_h(c.idx):
                continue
            ps = list(c.players)
            lc = lambda p: loc.get(p) if not w.players[p].gen else None
            # (the C's u24 loc: the club index as its file code, ordinal 0)
            locs = [0xFFFFFF if lc(p) is None else lc(p)[0] << 16 | lc(p)[2] for p in ps]
            h.uc.mem_write(PID, struct.pack(f'<{len(ps)}I', *ps))
            h.uc.mem_write(LOC, struct.pack(f'<{len(ps)}I', *locs))
            h.uc.mem_write(Q, struct.pack(f'<{len(ps)}H', *(w.players[p].q for p in ps)))
            h.uc.mem_write(ROLE, bytes(RI[w.players[p].role] for p in ps))
            h.uc.mem_write(SR, sr[c.idx])
            for gen in (0, 1):
                fl = h.call(h.lsyms['mkt_frame'], len(ps), PID, LOC, Q, ROLE, c.idx << 16, SR, gen, OUT) & 0xFFFFFFFF
                out = h.rd(OUT, 16)
                slots, flags = H.frame16((c.idx, 0), ps, lc, lambda p: w.players[p].q, lambda p: w.players[p].role,
                                         [None if b == 0xFF else 'GDMA'[b] for b in sr[c.idx]], bool(gen))
                want = [0xFF if p is None else ps.index(p) for p in slots]
                assert list(out) == want, (c.idx, gen, list(out), want)
                assert (fl & 0xFF, fl >> 8 & 0xFF, fl >> 16 & 0xFF) == \
                    (flags.count('nogk'), flags.count('empty'), flags.count('gen')), (c.idx, gen, hex(fl), flags)
                st['frames'] += 1
                st['nogk'] += fl & 0xFF
                st['empty'] += fl >> 8 & 0xFF
                st['gen'] += fl >> 16 & 0xFF

    ow, oi = O.World.window, O.World.__init__

    def window(self, kind, wno):
        r = ow(self, kind, wno)
        sweep(self)
        return r

    def init(self, *a, **k):
        oi(self, *a, **k)
        sweep(self)

    O.World.window, O.World.__init__ = window, init
    try:
        O.run(seasons=3, seed=1, profile='realistic', quiet=True)
    finally:
        O.World.window, O.World.__init__ = ow, oi
    return True, (f'{st["frames"]} frames (h3a + h3b) = h3frame.frame16 slot for slot; flags nogk {st["nogk"]}, empty '
                  f'{st["empty"]}, generated hidden {st["gen"]}')


def test_mktbin_h3_names():
    """h3b's names (MC 15/11 option A): mkth3.c mkt_names = oracle_i.gen_name (mknames) byte for byte, every candidate
    (mknames.gen_names: the GSKIP surname steps, then the first-name steps) and the face, for every player the oracle generates in its 20-season run (realistic, seed 1);
    every name <= 21 characters, font characters only, its surname a whole pool token ('_' joiner never split)"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mknames as N
    from complist import font_odd
    files = _w5()
    names = files['NAMES.W5']
    h = _host()
    r, x = h.start(files, seed=1, profile=1)
    assert r == 0 and x, B.MKT_ERR.get(r, r)
    gen = {}
    mp = O.World.make_player

    def make_player(self, c, *a, **k):
        p = mp(self, c, *a, **k)
        gen[p.id] = p.nat
        return p

    O.World.make_player = make_player
    try:
        O.run(seasons=20, seed=1, profile='realistic', quiet=True)
    finally:
        O.World.make_player = mp
    G, NB = N.NCAND, N.NAME_MAX + 1
    out, face, cut = (h.put_str(bytes(k)) for k in (16 * (NB * (G + N.GF) + 16), 16, 16 * ((N.NCAND + N.GF) * 16 + 1)))
    pids = sorted(gen)
    surn = {n: {N.token(names, n, False, k) for k in range(N.entry(names, n)[2])} for n in set(gen.values())}
    st = Counter()
    for b in range(0, len(pids), 16):
        ps = pids[b:b + 16]
        buf = h.put_str(struct.pack(f'<{len(ps)}I', *ps) + struct.pack(f'<{len(ps)}H', *(gen[p] for p in ps)))
        rc = h.call(h.lsyms['mkt_names'], len(ps), buf, buf + 4 * len(ps), out, face, cut) & 0xFFFFFFFF
        assert rc == 0, (ps, B.MKT_ERR.get(rc - (1 << 32) if rc >> 31 else rc, rc))
        for j, p in enumerate(ps):
            want, wf = N.gen_names(names, 1, p, gen[p])
            assert want[0] == O.gen_name(names, 1, p, gen[p])
            for k in range(G):
                got = h.rd(out + NB * (G * j + k), NB)
                assert got == want[k].encode('latin1').ljust(NB, b'\0'), (p, gen[p], k, got, want[k])
                n = want[k]
                assert 0 < len(n) <= N.NAME_MAX and not font_odd(n.replace('_', '')), (p, n)
                assert any(n == t or n.endswith(' ' + t) for t in surn[gen[p]]), (p, n)
            assert h.rd(face + j, 1)[0] == wf, (p, h.rd(face + j, 1)[0], wf)
            st['players'] += 1
            st['short'] += '. ' in want[0]
            st['surname'] += ' ' not in want[0]
            st['dup'] += len(set(want)) < G
    return True, (f'{st["players"]} generated players x {G} candidates + face = mknames.gen_name byte for byte '
                  f'({len(set(gen.values()))} nationalities; initial form {st["short"]}, surname alone {st["surname"]}, '
                  f'repeated candidates {st["dup"]})')


def test_mktbin_h3_team():
    """h3's rewrite of a CPU club's 16 (mkth3.c mkt_h3_team) = tools/cpumarket/h3team.py team() byte for byte, on the
    exe's skill tables: at the start (the shipped 16: identity) and after C windows run beside the oracle's (the same
    hashes: arrivals, fillers shown), each round on a sample of clubs (every club whose squad changed first) as
    H3-file (the shipped record) and as a sweep (the cached copy of the round before, its game bytes +27 / +33..+37
    poked); every 16: 2 goalkeepers with slot 0 one, no shirt number twice, no full name twice (MC 15/11)"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import h3team as T
    import mknames as N
    import pidmap
    import rules_i as I
    files = _w5_all()
    smw5, pm, names = files['SMW5.DAT'], files['PIDMAP.W5'], files['NAMES.W5']
    nob = pidmap.read_pidmap(pm)['noborn']      # (BORN_MISSING: loc bit 15, no age - 43-age)
    _, _, tmpl = _tmpl()
    h = _host()
    r, x = h.start(files, seed=1, profile=1)
    assert r == 0 and x, B.MKT_ERR.get(r, r)
    h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, tmpl)
    w = O.World(1, 'calm', WORLD)
    assert _hash(h, x) == tuple(w.hashes()), 'the C start != oracle_i World(1, calm)'
    abi = h.u32(x)
    sz = struct.unpack(f'<{NSZ}H', h.rd(abi + 8, 2 * NSZ))
    A, MV = x + 4 + sz[0], x + 4 + sz[0] + sz[10]          # (MktCtx: abi, w, a, mv)
    win = h.u32(abi + 8 + 2 * NSZ + 4 * 2)                 # (SmAbi.window)
    nc, npid = struct.unpack_from('<I', smw5, 16)[0], struct.unpack_from('<I', pm, 16)[0]
    cmo = 32 + 20 * (2 + 4 * 118)
    key = {}
    for c in range(nc):
        cm = smw5[cmo + 4 * c:cmo + 4 * c + 4]
        if cm[0] < 118:                                    # (team-file clubs; pool clubs are not team-loaded)
            key[c] = (cm[0], cm[2] | cm[3] << 8)
    with tempfile.TemporaryDirectory() as td:
        for k, v in files.items():
            open(os.path.join(td, k), 'wb').write(v)
        R = pidmap.record_reader(td, 5)
        ship = {}
        for c, (f, o) in key.items():
            b = files.get(f'TMW5.{101 + f:03d}')
            ship[c] = b[2 + 684 * o:2 + 684 * (o + 1)]

        def loc(p):
            if p >= npid or w.players[p].gen:
                return None
            v = pidmap.pidmap_loc(pm, p)
            return None if v == 0xFFFFFF else pidmap.unpack_loc(v)

        rec = lambda t: R(t[0] << 16 | t[1] << 5 | t[2])
        P = lambda p: (w.players[p].q, w.players[p].role, w.players[p].gen, w.players[p].nat)
        buf, srb, abuf = h.put_str(bytes(684)), h.put_str(bytes(16)), h.put_str(bytes(38))
        cache, st = {}, Counter()
        RI = {r: k for k, r in enumerate('GDMA')}
        newf = h.u32(abi + 8 + 2 * NSZ + 4 * 6)               # (SmAbi.note_new)
        tiny = min((n for n in set(p.nat for p in w.players) if n < 256 and N.entry(names, n)[2]),
                   key=lambda n: (N.entry(names, n)[2], n))           # (the smallest surname pool: clashes)
        pidb = h.put_str(bytes(4))
        for rnd, (kind, wno) in enumerate([(None, 0), (1, 3), ('new', 0), (0, 4), (1, 5), (0, 6)]):
            if kind == 'new':                  # strong generated players (the human slot borrowed for sm_note_new)
                for i, c in enumerate(sorted(key)[::max(1, len(key) // 60)][:60]):
                    for k in range(1 + i % 3):
                        role = 'GMAD'[(i + k) % 4]
                        nat = tiny if i % 4 == 0 else w.clubs[c].nat
                        q = min(I.Q_MAX16, max(w.players[p].q for p in w.clubs[c].players) + 16 * (1 + k))
                        h.uc.mem_write(x + 4 + HUMAN_AT, struct.pack('<H', c + 1))
                        rc = h.call(newf, x + 4, c, nat, 2000, RI[role], q, pidb) & 0xFFFFFFFF
                        h.uc.mem_write(x + 4 + HUMAN_AT, struct.pack('<H', 0))
                        if rc:
                            continue
                        ih = O.World.is_h
                        O.World.is_h = lambda self, cc, _c=c: cc == _c
                        try:
                            p = w.note_new(c, nat, 2000, role, q)
                        finally:
                            O.World.is_h = ih
                        assert p.id == h.u32(pidb), (p.id, h.u32(pidb))
                        st['injected'] += 1
                assert _hash(h, x) == tuple(w.hashes()), 'C note_new != oracle note_new'
                continue
            if kind is not None:
                rc = h.call(win, x + 4, kind, wno, MV, A) & 0xFFFFFFFF
                assert rc == 0, (kind, wno, rc)
                w.window(('summer', 'winter')[kind], wno)
                assert _hash(h, x) == tuple(w.hashes()), ('C window != oracle window', kind, wno)
            if kind is None:
                start = {c: set(w.clubs[c].players) for c in key}
            ch = [c for c in sorted(key) if set(w.clubs[c].players) != start[c]]
            rest = [c for c in sorted(key) if c not in set(ch)]
            pick = ch[::max(1, len(ch) // 160)][:160] + rest[::max(1, len(rest) // 40)][:40]
            for c in pick:
                sr = T.shipped_roles(ship[c])
                for mode in ('file', 'sweep'):
                    if mode == 'sweep' and c not in cache:
                        continue
                    cur = bytearray(ship[c] if mode == 'file' else cache[c])
                    if mode == 'sweep':
                        for s in range(16):
                            cur[76 + 38 * s + 27], cur[76 + 38 * s + 33] = s + 1, (s * 7 + rnd) & 255
                    h.uc.mem_write(buf, bytes(cur))
                    h.uc.mem_write(srb, bytes(0xFF if v is None else RI[v] for v in sr))
                    fl = h.call(h.lsyms['mkt_h3_team'], buf, srb) & 0xFFFFFFFF
                    assert fl < 1 << 31, (c, mode, B.MKT_ERR.get(fl - (1 << 32), fl))
                    got = h.rd(buf, 684)
                    want, flags = T.team(bytes(cur), sr, list(w.clubs[c].players), P, loc, rec, names, 1, tmpl, st,
                                         age=(w.year(w.season), lambda p: w.players[p].born,
                                              lambda p: getattr(w.players[p], 'game', False) or p in nob))
                    if got != want:
                        d = next(i for i in range(684) if got[i] != want[i])
                        raise AssertionError((rnd, c, mode, 'first diff', d, (d - 76) // 38, (d - 76) % 38,
                                              got[d], want[d]))
                    assert (fl & 0xFF, fl >> 8 & 0xFF) == (flags.count('nogk'), flags.count('empty')), (c, hex(fl), flags)
                    rs = [got[76 + 38 * s:76 + 38 * (s + 1)] for s in range(16)]
                    assert rs[0][26] >> 5 == 0 and sum(r[26] >> 5 == 0 for r in rs) >= 2, (rnd, c, 'goalkeepers')
                    assert len({r[2] for r in rs}) == 16, (rnd, c, 'shirt numbers', [r[2] for r in rs])
                    gn = {r[3:25] for r in rs if r[3]}
                    assert len(gn) == sum(1 for r in rs if r[3]), (rnd, c, 'names twice')
                    for s in range(16):                # (the age on screen: mkth3.c mkt_age = h3team.age_shown, MC rule
                        if not rs[s][3]:               #  6; the first round's H3-file records through the C)
                            continue
                        a = T.age_shown(rs[s], w.year(w.season))
                        st['aged' if a is not None else 'noage'] += 1
                        if rnd == 0 and mode == 'file':
                            h.uc.mem_write(abuf, rs[s])
                            ca = h.call(h.lsyms['mkt_age'], abuf) & 0xFFFFFFFF
                            assert ca == (0xFFFFFFFF if a is None else a), (c, s, ca, a)
                    st[mode] += 1
                    st['changed'] += got != bytes(cur)
                cache[c] = got
            st['rounds'] += 1
    assert not st['dup'], st
    assert st['age_withheld'], ('twin: no BORN_MISSING / game-origin player shown without an age', st)
    return True, (f'{st["file"]} H3-file + {st["sweep"]} sweep rewrites over {st["rounds"]} rounds (start + 4 windows) '
                  f'= h3team byte for byte ({st["changed"]} changed); {st["injected"]} strong generated players '
                  f'injected; generated shown {st["gen"]}, name fallback {st["fallback"]}, duplicates 0; age stamped '
                  f'{st["aged"]}, none {st["noage"]} ({st["age_withheld"]} BORN_MISSING / game-origin, C = Python)')


def test_mktbin_h3_fallback():
    """the clash rule's fallback (MC 15/11): in a test copy of the team files, club A's real players carry the next
    generated pid's candidates 0-3 and club B's the one after's candidates 0-5 (SMW5 rebuilt over the copy); two
    strong generated midfielders made there (sm_note_new) are shown with candidates 4 and 6 (first-name steps),
    mkt_h3_team = h3team.team byte for byte"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import h3team as T
    import mknames as N
    import mksmw5
    import pidmap
    import rules_i as I
    files = _w5_all()
    names, pm = files['NAMES.W5'], files['PIDMAP.W5']
    nob = pidmap.read_pidmap(pm)['noborn']      # (BORN_MISSING: loc bit 15, no age - 43-age)
    _, _, tmpl = _tmpl()
    w = O.World(1, 'calm', WORLD)
    smw5 = files['SMW5.DAT']
    nc, npid = struct.unpack_from('<I', smw5, 16)[0], struct.unpack_from('<I', pm, 16)[0]
    cmo = 32 + 20 * (2 + 4 * 118)
    key = {}
    for c in range(nc):
        cm = smw5[cmo + 4 * c:cmo + 4 * c + 4]
        if cm[0] < 118 and len(w.clubs[c].players) >= 18:
            key[c] = (cm[0], cm[2] | cm[3] << 8)
    ca, cb = sorted(key)[len(key) // 3], sorted(key)[2 * len(key) // 3]
    plan = [(ca, len(w.players), 4), (cb, len(w.players) + 1, 6)]      # (club, the pid it gets, its candidates taken)
    for c, pid, k in plan:
        cands = N.gen_names(names, 1, pid, w.clubs[c].nat)[0]
        assert len(set(cands)) == N.NCAND, (c, cands)
        f, o = key[c]
        b = bytearray(files[f'TMW5.{101 + f:03d}'])
        for s in range(k):                              # (slots 6.. of the shipped 16: real players renamed)
            at = 2 + 684 * o + 76 + 38 * (6 + s) + 3
            b[at:at + 22] = cands[s].encode('latin1').ljust(22, b'\0')
        files[f'TMW5.{101 + f:03d}'] = bytes(b)
    with tempfile.TemporaryDirectory() as td:
        for k, v in files.items():
            open(os.path.join(td, k), 'wb').write(v)
        files['SMW5.DAT'] = mksmw5.build(WORLD, td)[0]
        R = pidmap.record_reader(td, 5)
        h = _host()
        r, x = h.start(files, seed=1, profile=1)
        assert r == 0 and x, B.MKT_ERR.get(r, r)
        h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, tmpl)
        abi = h.u32(x)
        newf, pidb = h.u32(abi + 8 + 2 * NSZ + 4 * 6), h.put_str(bytes(4))
        buf, srb = h.put_str(bytes(684)), h.put_str(bytes(16))
        RI = {r: k for k, r in enumerate('GDMA')}

        def loc(p):
            if p >= npid or w.players[p].gen:
                return None
            v = pidmap.pidmap_loc(pm, p)
            return None if v == 0xFFFFFF else pidmap.unpack_loc(v)

        P = lambda p: (w.players[p].q, w.players[p].role, w.players[p].gen, w.players[p].nat)
        out = []
        for c, pid, k in plan:
            q = min(I.Q_MAX16, max(w.players[p].q for p in w.clubs[c].players) + 32)
            h.uc.mem_write(x + 4 + HUMAN_AT, struct.pack('<H', c + 1))
            rc = h.call(newf, x + 4, c, w.clubs[c].nat, 2000, RI['M'], q, pidb) & 0xFFFFFFFF
            h.uc.mem_write(x + 4 + HUMAN_AT, struct.pack('<H', 0))
            assert rc == 0 and h.u32(pidb) == pid, (c, rc, h.u32(pidb), pid)
            ih = O.World.is_h
            O.World.is_h = lambda self, cc, _c=c: cc == _c
            try:
                assert w.note_new(c, w.clubs[c].nat, 2000, 'M', q).id == pid
            finally:
                O.World.is_h = ih
            f, o = key[c]
            cur = files[f'TMW5.{101 + f:03d}'][2 + 684 * o:2 + 684 * (o + 1)]
            sr = T.shipped_roles(cur)
            h.uc.mem_write(buf, cur)
            h.uc.mem_write(srb, bytes(0xFF if v is None else RI[v] for v in sr))
            fl = h.call(h.lsyms['mkt_h3_team'], buf, srb) & 0xFFFFFFFF
            assert fl < 1 << 31, (c, B.MKT_ERR.get(fl - (1 << 32), fl))
            got = h.rd(buf, 684)
            st = Counter()
            want, _ = T.team(cur, sr, list(w.clubs[c].players), P, loc,
                             lambda t: R(t[0] << 16 | t[1] << 5 | t[2]), names, 1, tmpl, st,
                             age=(w.year(w.season), lambda p: w.players[p].born,
                                              lambda p: getattr(w.players[p], 'game', False) or p in nob))
            assert got == want, (c, next(i for i in range(684) if got[i] != want[i]))
            cands = N.gen_names(names, 1, pid, w.clubs[c].nat)[0]
            shown = [got[76 + 38 * s + 3:76 + 38 * s + 25].split(b'\0')[0].decode('latin1') for s in range(16)]
            assert cands[k] in shown and st['fallback'] == 1, (c, k, cands, shown, st)
            out.append(f'club {c}: candidates 0-{k - 1} taken -> {cands[k]!r} (candidate {k})')
    return True, '; '.join(out) + ' = h3team byte for byte'


H3F_MARK, H3F_ZF = 0xF890, 0xF8A0                     # (the image's tail: the previous target's calls, its ZF word;
                                                        #  teamsLoaded = SITE_EXT's MKT_TLOADED)


def test_mktbin_h3_file():
    """mkt_h3_load / mkt_h3_file as the exe links them (-DMKT_SITES; MC 16/11 memo): GetTeamPointer's `call
    cseg_243BD` chained - the previous target first (once per call; its eax / ZF and every register reach the caller
    as it left them), then the rewrite. On a real World 2026-27 team file as teamFileBuffer, a list screen asking 5
    market clubs of that file in turn, 3 times: 5 rewrites (one per team, = mkt_h3_team on the shipped record), then
    none (teamsLoaded 2 + the ordinal's bit); a reload (the shipped bytes back, teamsLoaded 1) or a clear (0): the 5
    again, the same bytes; a non-world team (file < 101): counted, never rewritten, teamsLoaded untouched; a failing
    rewrite (SMW5.DAT gone): h3rc = its MKT_E_*, nothing marked, teamsLoaded untouched; the market off (mkt_ctx 0): only
    the previous target"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    ext = dict(SITE_EXT, MKT_ACPP=H2_ACPP, MKT_D0=H2_D0)
    img, syms, end = B.loader_image(('-DMKT_SITES',), B.ROOTS + ['mkt_h3_load', 'mkt_h3_file'], ext)
    assert end <= SITE_EXT['MKT_SAVE_PREV'], hex(end)
    A = {k: B.LOADER_AT + v for k, v in ext.items()}
    mark, zfw = B.LOADER_AT + H3F_MARK, B.LOADER_AT + H3F_ZF
    img = bytearray(img)
    prev = (b'\xff\x05' + struct.pack('<I', mark) + b'\xb8' + struct.pack('<I', 0x1234)
            + b'\x83\x3d' + struct.pack('<I', zfw) + b'\x01\xc3')   # inc [mark]; mov eax, 1234h; cmp [zfw], 1; ret
    off = SITE_EXT['MKT_H3_PREV']
    img[off:off + len(prev)] = prev
    h = B.Host(B.market_bin(), (bytes(img), syms, end))
    files = _w5_all()
    _, _, tmpl = _tmpl()
    h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, tmpl)
    smw5 = files['SMW5.DAT']
    nc = struct.unpack_from('<I', smw5, 16)[0]
    cmo = 32 + 20 * (2 + 4 * 118)
    byf = {}
    for c in range(nc):
        cm = smw5[cmo + 4 * c:cmo + 4 * c + 4]
        if cm[0] < 118:
            byf.setdefault(cm[0], []).append(cm[2] | cm[3] << 8)
    r, x = h.start({k: v for k, v in files.items() if k != 'src'}, seed=1, profile=1)
    assert r == 0 and x, B.MKT_ERR.get(r, r)
    abi = h.u32(x)                                      # (one summer window first: squads that changed, as h3_team)
    sz = struct.unpack(f'<{NSZ}H', h.rd(abi + 8, 2 * NSZ))
    win = h.u32(abi + 8 + 2 * NSZ + 4 * 2)
    assert h.call(win, x + 4, 0, 1, x + 4 + sz[0] + sz[10], x + 4 + sz[0]) == 0
    f = max(byf, key=lambda k: (len(byf[k]) >= 5, -k))
    ords = sorted(byf[f])[:5]
    ship = files[f'TMW5.{101 + f:03d}']
    import mkthook
    O_ = mkthook.ctx_off('h3calls', 'h3done', 'h3rc', 'h3bits')
    buf = h.put_str(ship + bytes(16))
    rec = lambda o: buf + 2 + 684 * o
    ctr = lambda: (h.u32(x + O_['h3calls']), h.u32(x + O_['h3done']), struct.unpack('<i', h.rd(x + O_['h3rc'], 4))[0])
    tl = lambda: struct.unpack('<H', h.rd(A['MKT_TLOADED'], 2))[0]
    n = [0]

    def ask(o, zf=True):
        h.uc.mem_write(zfw, struct.pack('<I', int(zf)))
        h.uc.mem_write(A['MKT_A0'], struct.pack('<I', rec(o)))
        for k, rg in enumerate(('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')):
            h.reg(rg, 0x01010000 * (k + 1))
        m0 = h.u32(mark)
        h.call(syms['mkt_h3_load'])
        n[0] += 1
        assert h.u32(mark) == m0 + 1 and h.reg('eax') == 0x1234 and bool(h.reg('eflags') & 0x40) == zf, \
            ('the previous target once, as it left', o, zf)
        assert all(h.reg(rg) == 0x01010000 * (k + 1) for k, rg in enumerate(('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')))

    # the oracle of one rewrite: mkt_h3_team on the shipped record, sr from its positions (as mkt_h3_file)
    role = [0, 1, 1, 1, 2, 2, 2, 3]
    want = {}
    for o in ords:
        t = ship[2 + 684 * o:2 + 684 * (o + 1)]
        sr = bytes(role[t[76 + 38 * s + 26] >> 5] if t[76 + 38 * s + 3] else 0xFF for s in range(16))
        tb, sb = h.put_str(t), h.put_str(sr)
        assert h.call(h.lsyms['mkt_h3_team'], tb, sb) >= 0
        want[o] = h.rd(tb, 684)
    assert any(want[o] != ship[2 + 684 * o:2 + 684 * (o + 1)] for o in ords), 'no squad changed: the reload proves nothing'
    h.uc.mem_write(A['MKT_TLOADED'], struct.pack('<H', 1))     # (LoadTeamFile just ran)
    c0 = ctr()
    for rnd in range(3):
        for zf, o in enumerate(ords):
            ask(o, bool(zf & 1))
    c1 = ctr()
    assert c1[0] - c0[0] == 15 and c1[1] - c0[1] == 5 and c1[2] == 0 and tl() == 2, (c0, c1, tl())
    assert all(h.rd(rec(o), 684) == want[o] for o in ords), 'the rewrite != mkt_h3_team on the shipped record'
    for kind, v in (('reload', 1), ('clear', 0)):
        h.uc.mem_write(buf, ship)              # (a reload: the shipped bytes back)
        h.uc.mem_write(A['MKT_TLOADED'], struct.pack('<H', v))
        a = ctr()
        for rnd in range(2):
            for o in ords:
                ask(o)
        b = ctr()
        assert b[1] - a[1] == 5 and tl() == 2 and all(h.rd(rec(o), 684) == want[o] for o in ords), (kind, a, b)
    # a non-world team: counted, not rewritten, teamsLoaded untouched
    other = bytearray(ship[2:2 + 684])
    other[0] = 20
    ob = h.put_str(bytes(other))
    h.uc.mem_write(A['MKT_TLOADED'], struct.pack('<H', 1))
    a = ctr()
    h.uc.mem_write(A['MKT_A0'], struct.pack('<I', ob))
    h.call(syms['mkt_h3_load'])
    b = ctr()
    assert b[0] == a[0] + 1 and b[1] == a[1] and h.rd(ob, 684) == bytes(other) and tl() == 1, (a, b, tl())
    # a failing rewrite: SMW5.DAT gone
    h.uc.mem_write(buf, ship)
    sm = h.dos_files.pop('DATA\\SMW5.DAT')
    a = ctr()
    ask(ords[0])
    b = ctr()
    h.dos_files['DATA\\SMW5.DAT'] = sm
    assert b[1] == a[1] and b[2] < 0 and tl() == 1 and h.rd(rec(ords[0]), 684) == ship[2 + 684 * ords[0]:2 + 684 * (ords[0] + 1)], \
        (a, b, tl())
    err = B.MKT_ERR.get(b[2], b[2])
    # the market off: the previous target only
    h.call(h.lsyms['mkt_stop'])
    m0 = h.u32(mark)
    h.uc.mem_write(A['MKT_TLOADED'], struct.pack('<H', 1))
    ask(ords[1])
    assert h.u32(mark) == m0 + 1 and tl() == 1 and h.rd(rec(ords[1]), 684) == ship[2 + 684 * ords[1]:2 + 684 * (ords[1] + 1)]
    changed = sum(want[o] != ship[2 + 684 * o:2 + 684 * (o + 1)] for o in ords)
    return True, (f'TMW5.{101 + f:03d} ordinals {ords} ({changed} changed by the rewrite): 15 asks -> 5 rewrites, '
                  f'teamsLoaded 2; reload / clear -> the 5 again, the same bytes; a non-world team counted, untouched; '
                  f'SMW5 gone -> h3rc {err}, nothing marked; market off -> the previous target only; {n[0]} asks, '
                  f'previous target once each, eax / ZF / registers kept; MktCtx {O_["size_"]} B')


def test_mktbin_h3_sweep():
    """H3-cache (mkth3.c mkt_sweep / mkt_h3_sweep, MC 16/11; the host's cache mkt_sw_rec[0..mkt_sw_n), careerTeam's
    word mkt_sw_ct). A cache of shipped records (market clubs of the biggest team files, the human's own record, a
    non-world team, a currentTeam-like copy of a cached club):
    (A) a new career (mkt_new_in, fresh): every record = mkt_h3_team on its shipped bytes (the oracle), the human's /
        the non-world one byte-identical; the identity skips and the rewrites counted; the same bytes on the per-club
        path (mkt_sweep_one) and with fresh 0 (sr from the team files, no identity skip); MKT0.dirty 0 after;
    (B) after a summer window and the human signing a CPU club's player (sm_note_move): the sweep = the oracle on
        every record, the per-club path the same bytes; every player still in his slot keeps his 38 B byte for byte
        (the game bytes +27 / +33..+37 poked first); the human's records (its club, careerTeam's word) untouched;
    (C) a clean pair (MKT0.dirty 0) loaded: no sweep (swruns 0), h3calls 0, dirty 0; a forced CPU move between two
        cached clubs with its sweep withheld, saved with dirty 1 and loaded: the load sweeps (swruns 1), dirty 0, the
        cache = the oracle on the loaded world (the mover gone from the seller's record); the scratch zeroed after."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mkthook
    files = {k: v for k, v in _w5_all().items() if k != 'src'}
    smw5 = files['SMW5.DAT']
    _, _, tmpl = _tmpl()
    h = _host()
    for k, v in files.items():
        h.dos_files['DATA\\' + k.upper()] = bytes(v)
    S = h.lsyms
    h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, tmpl)
    O_ = mkthook.ctx_off('swruns', 'swdone', 'swskip', 'swone', 'swrc', 'h3calls')
    nc = struct.unpack_from('<I', smw5, 16)[0]
    cmo = 32 + 20 * (2 + 4 * 118)
    byf = {}
    for c in range(nc):
        cm = smw5[cmo + 4 * c:cmo + 4 * c + 4]
        if cm[0] < 118:
            byf.setdefault(cm[0], []).append((cm[2] | cm[3] << 8, c))
    ch, ctw = _club(smw5)[0][0]
    ship = lambda f, o: files[f'TMW5.{101 + f:03d}'][2 + 684 * o:2 + 684 * (o + 1)]
    pct = h.put_str(bytes(_careerteam(_w5_all(), ch)[0]))
    h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED1234))
    h.uc.mem_write(S['mkt_profile'], b'\x00')
    recs = []                                           # (record bytes, club or None)
    for f in sorted(byf, key=lambda k: (-len(byf[k]), k)):
        for o, c in sorted(byf[f]):
            if len(recs) < 150 and c != ch:
                recs.append((ship(f, o), c))
    hf, ho = ctw[0] - 101, ctw[1]
    recs.append((ship(hf, ho), None))                   # (the human's own record: careerTeam's word)
    other = bytearray(recs[0][0])
    other[0] = 20
    recs.append((bytes(other), None))                   # (a non-world team)
    recs.append((recs[0][0], recs[0][1]))               # (currentTeam: a copy of a cached club, a filled one)
    n = len(recs)
    base = h.put_str(bytes(684 * n))
    addr = [base + 684 * k for k in range(n)]
    h.uc.mem_write(S['mkt_sw_rec'], struct.pack(f'<{n}I', *addr))
    h.uc.mem_write(S['mkt_sw_n'], struct.pack('<I', n))
    h.uc.mem_write(S['mkt_sw_ct'], bytes(ctw))
    put = lambda bs: [h.uc.mem_write(a, b) for a, b in zip(addr, bs)]
    get = lambda: [h.rd(a, 684) for a in addr]
    role = [0, 1, 1, 1, 2, 2, 2, 3]
    srs = [bytes(role[t[76 + 38 * s + 26] >> 5] if t[76 + 38 * s + 3] else 0xFF for s in range(16)) for t, _ in recs]
    tb, sb = h.put_str(bytes(684)), h.put_str(bytes(16))

    def oracle(cur):                                    # (mkt_h3_team on each record, sr = its shipped roles)
        out = []
        for k, t in enumerate(cur):
            if recs[k][1] is None:
                out.append(t)
                continue
            h.uc.mem_write(tb, t)
            h.uc.mem_write(sb, srs[k])
            assert h.call(S['mkt_h3_team'], tb, sb) >= 0
            out.append(h.rd(tb, 684))
        return out

    ctr = lambda: {k: struct.unpack('<i', h.rd(x + O_[k], 4))[0] for k in ('swruns', 'swdone', 'swskip', 'swone', 'swrc')}
    item = lambda: h.rd(S['mkt_item'], 8)
    one = lambda v: h.uc.mem_write(S['mkt_sweep_one'], struct.pack('<I', v))
    ship0 = [t for t, _ in recs]
    put(ship0)
    h.call(S['mkt_new_in'], 5, pct)
    x = h.u32(S['mkt_ctx'])
    assert x, B.MKT_ERR.get(h.u32(S['mkt_err']))
    a = get()
    cA = ctr()
    assert item()[7] == 0 and cA['swruns'] == 1 and cA['swrc'] == 0 and cA['swone'] == 0, (item(), cA)
    want = oracle(ship0)
    bad = [k for k in range(n) if a[k] != want[k]]
    assert not bad, ('(A) the fresh sweep != mkt_h3_team', bad[:5])
    assert a[-3] == ship0[-3] and a[-2] == ship0[-2], '(A) the human / non-world record touched'
    unst = lambda t: bytes(b & 7 if i >= 76 and (i - 76) % 38 == 25 else b for i, b in enumerate(t))  # (the age stamp)
    assert cA['swskip'] == n - 2 and cA['swdone'] == 0 and [unst(t) for t in a] == [unst(t) for t in ship0], \
        ('(A) a new career: not all identity (but the age stamps, byte 25 bits 3-7)', cA)
    assert sum(t[76 + 38 * s + 25] >> 3 != 0 for t in a[:-3] for s in range(16)) > 0, '(A) identity clubs: no age stamp'
    abi = h.u32(x)
    note = h.u32(abi + 8 + 2 * NSZ + 4 * 5)             # (SmAbi.note_move)
    W, ps = x + 4, 16                                   # (MktCtx.w; sizeof SmPlayer)
    pls = lambda: [struct.unpack('<IHHHhHBB', h.rd(h.u32(W) + ps * i, ps)) for i in range(h.u32(W + 4))]
    pl = pls()                                          # (a fresh world made non-identity: a CPU move recs[0] -> [1])
    m0 = next(p for p in pl if p[4] == recs[0][1])
    assert h.call(note, W, m0[0], recs[1][1], 0, recs[0][1], 0) == 0
    want = oracle(ship0)
    chg = [k for k in range(n) if want[k] != ship0[k]]
    assert chg, '(A) the forced move changed no record'
    for tag, (o1, fr) in (('fresh', (0, 1)), ('per-club', (1, 1)), ('fresh 0', (0, 0)), ('per-club fresh 0', (1, 0))):
        put(ship0)
        one(o1)
        c0 = ctr()
        assert h.call(S['mkt_h3_sweep'], fr) >= 0, tag
        c1 = ctr()
        assert get() == want, ('(A)', tag, 'not mkt_h3_team', [k for k in range(n) if get()[k] != want[k]][:5])
        if fr:                                          # (the seller and the buyer: no identity; the rest skipped)
            nid = sum(recs[k][1] in (recs[0][1], recs[1][1]) for k in range(n))
            assert c1['swdone'] - c0['swdone'] == nid and c1['swskip'] - c0['swskip'] == n - 2 - nid, \
                (tag, c0, c1, chg)
    one(0)
    a = want
    changedA = len(chg)
    # (B) a window + the human's own signing
    sz = struct.unpack(f'<{NSZ}H', h.rd(abi + 8, 2 * NSZ))
    A, MV = x + 4 + sz[0], x + 4 + sz[0] + sz[10]
    r = h.call(h.u32(abi + 8 + 2 * NSZ + 4 * 2), x + 4, 0, 1, MV, A)
    assert r == 0, ('window', r - (1 << 32) if r >= 1 << 31 else r)
    cur = [bytearray(t) for t in a]
    for k, t in enumerate(cur):                         # (the game's own bytes: cards / injuries, goals, form)
        for s in range(16):
            t[76 + 38 * s + 27] = (k + s) & 0x7F
            for i in range(5):
                t[76 + 38 * s + 33 + i] = (k * 3 + s * 5 + i) & 0xFF
    cur = [bytes(t) for t in cur]
    sig = recs[5][1]
    pl = pls()
    mover = next(i for i, p in enumerate(pl) if p[4] == sig)
    assert h.call(note, W, pl[mover][0], ch, 0, sig, 0) == 0, 'the human signs'
    put(cur)
    r0 = ctr()
    assert h.call(S['mkt_h3_sweep'], 0) >= 0
    b = get()
    want = oracle(cur)
    bad = [k for k in range(n) if b[k] != want[k]]
    assert not bad, ('(B) the sweep != mkt_h3_team', bad[:5])
    put(cur)
    one(1)
    assert h.call(S['mkt_h3_sweep'], 0) >= 0 and get() == b, '(B) per-club path: other bytes'
    one(0)
    assert b[-3] == cur[-3] and b[-2] == cur[-2], '(B) the human\'s record touched'
    kept = moved = 0
    key = lambda r: (r[0], r[3:25])
    for k in range(n):
        for s in range(16):
            r0_, r1 = cur[k][76 + 38 * s:114 + 38 * s], b[k][76 + 38 * s:114 + 38 * s]
            if r0_[3] and key(r0_) == key(r1):
                assert r1 == r0_, ('(B) a staying player changed', k, s, r0_.hex(), r1.hex())
                kept += 1
            elif r0_[3]:
                moved += 1
    rB = ctr()
    # (C) loads: a clean pair, then a dirty one
    car = bytes((i * 131 + 7) & 0xFF for i in range(163689))
    h.dos_files['SW.CAR'] = car
    assert h.call(S['mkt_save_car'], h.put_str(b'SW.CAR')) == 0
    seed = struct.unpack('<I', item()[:4])[0]
    it = lambda d: h.uc.mem_write(S['mkt_item'], struct.pack('<IBBBB', seed, 0, 1, 0, d))
    it(0)
    assert h.call(S['mkt_load_car'], h.put_str(b'SW.CAR'), 5, pct) == 0
    x = h.u32(S['mkt_ctx'])
    c1 = ctr()
    assert c1['swruns'] == 0 and item()[7] == 0 and h.u32(x + O_['h3calls']) == 0 and get() == b, ('(C) clean', c1)
    W = x + 4
    pl = pls()
    sell, buy = recs[7][1], recs[9][1]
    shown = {(t[0], t[3:25]) for t in (b[7][76 + 38 * s:114 + 38 * s] for s in range(16)) if t[3]}
    mv = next(i for i, p in enumerate(pl) if p[4] == sell)
    assert h.call(note, W, pl[mv][0], buy, 0, sell, 0) == 0, 'the forced CPU move'
    h.dos_files['SW.CAR'] = car[::-1]
    assert h.call(S['mkt_save_car'], h.put_str(b'SW.CAR')) == 0
    it(1)
    assert h.call(S['mkt_load_car'], h.put_str(b'SW.CAR'), 5, pct) == 0
    x = h.u32(S['mkt_ctx'])
    c2 = ctr()
    d = get()
    want = oracle(b)
    assert c2['swruns'] == 1 and c2['swrc'] == 0 and item()[7] == 0, ('(C) dirty load', c2, item())
    bad = [k for k in range(n) if d[k] != want[k]]
    assert not bad and d[7] != b[7], ('(C) the dirty load\'s sweep != mkt_h3_team on the loaded world', bad[:5])
    base_, used_ = h.u32(x + 4 + sz[0]), h.u32(x + 4 + sz[0] + 8)
    tail = h.rd(base_ + ((used_ + 15) & ~15), 0x20000)
    assert tail == bytes(len(tail)), '(C) the sweep scratch not zeroed'
    h.call(S['mkt_stop'])
    return True, (f'{n} cached records: (A) a new career: {cA["swskip"]} identity skips, 0 rewrites; a forced CPU '
                  f'move: {changedA} changed = mkt_h3_team, the rest skipped, the same bytes per club / fresh 0; (B) window + human '
                  f'signing: {rB["swdone"] - r0["swdone"]} rewrites = mkt_h3_team, per-club the same, {kept} staying '
                  f'players byte for byte ({moved} replaced), the human\'s records untouched; (C) clean load: no sweep, '
                  f'h3calls 0, dirty 0; forced CPU move + dirty save: the load sweeps = mkt_h3_team; scratch zeroed')


H1_KNOWN_GAP = True     # (20/11: the BUY / SALE hooks landed - test_mktbin_trade plays this case THROUGH them and X is
                        #  present. This test writes careerTeam without calling the hooks, so it stays as their
                        #  control: h1's reconciliation alone releases Y and never finds X)


def test_mktbin_h1():
    """the job change (mkth3.c part 5, MC 16/11 option B): mkt_job_begin(careerTeam, the old club's team word) before
    cseg_5A6A1 = the reconciliation (careerTeam vs the human club's SmWorld players by the shipped identity: a real
    player in no careerTeam slot -> SM_FA; a slot with no / a wrong pid stays SM_PID_NONE) + mkt_job / mkt_job_team +
    dirty; mkt_job_end(the new careerTeam) after cseg_5DB56 = the new club the human (SMW5's club map), its hpid, the
    cache swept (the old club = mkt_h3_team on its shipped roles), dirty 0, mkt_job 0. Cases: the human sells Y (his
    slot cleared) and buys X (a CPU club's player into Y's freed slot), changes job: Y a free agent in SmWorld and out
    of the old club's cached record; X: H1_KNOWN_GAP (absent until the BUY hook); the new club's own record untouched;
    a save right after: the load has dirty 0 and does not sweep; a job at a club outside the map (MC Q3): the market
    stays on with human 0, one window runs, a job back into the map sets the human again"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mkthook
    files = {k: v for k, v in _w5_all().items() if k != 'src'}
    smw5 = files['SMW5.DAT']
    _, _, tmpl = _tmpl()
    h = _host()
    for k, v in files.items():
        h.dos_files['DATA\\' + k.upper()] = bytes(v)
    S = h.lsyms
    h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, tmpl)
    O_ = mkthook.ctx_off('jobs', 'hbuy', 'hsell', 'hmatch', 'jobrc', 'swruns', 'swdone', 'swrc')
    nc = struct.unpack_from('<I', smw5, 16)[0]
    cmo = 32 + 20 * (2 + 4 * 118)
    word = {}
    for c in range(nc):
        cm = smw5[cmo + 4 * c:cmo + 4 * c + 4]
        if cm[0] < 118:
            word[c] = (cm[0], cm[2] | cm[3] << 8)
    (old, otw), (new, ntw) = _club(smw5)[0]
    ship = lambda c: files[f'TMW5.{101 + word[c][0]:03d}'][2 + 684 * word[c][1]:2 + 684 * (word[c][1] + 1)]
    ct0, _ = _careerteam(_w5_all(), old)
    ct = bytearray(ct0)
    pct = h.put_str(bytes(ct))
    h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED4321))
    h.uc.mem_write(S['mkt_profile'], b'\x00')
    # the cache: the old club, the new club, CPU clubs of the old club's file
    cpu = [c for c in sorted(word) if word[c][0] == word[old][0] and c not in (old, new)][:20]
    recs = [old, new] + cpu
    n = len(recs)
    base = h.put_str(bytes(684 * n))
    addr = [base + 684 * k for k in range(n)]
    h.uc.mem_write(S['mkt_sw_rec'], struct.pack(f'<{n}I', *addr))
    h.uc.mem_write(S['mkt_sw_n'], struct.pack('<I', n))
    put = lambda k, b: h.uc.mem_write(addr[k], bytes(b))
    get = lambda k: h.rd(addr[k], 684)
    for k, c in enumerate(recs):
        put(k, ship(c))
    h.uc.mem_write(S['mkt_sw_ct'], bytes(otw))
    h.call(S['mkt_new_in'], 5, pct)
    x = h.u32(S['mkt_ctx'])
    assert x, B.MKT_ERR.get(h.u32(S['mkt_err']))
    W, ps = x + 4, 16
    rd = lambda k: struct.unpack('<i', h.rd(x + O_[k], 4))[0]
    pls = lambda: [struct.unpack('<IHHHhHBB', h.rd(h.u32(W) + ps * i, ps)) for i in range(h.u32(W + 4))]
    human = lambda: struct.unpack('<H', h.rd(W + HUMAN_AT, 2))[0]
    assert human() == old + 1, ('the start: human', human(), old)
    hp0, _ = _hpid(h, S)
    key = lambda r: (r[0], bytes(r[3:25]))
    # the human sells Y (slot ys) and buys X (CPU club cpu[0]'s slot 3) into Y's slot
    ys = next(s for s in range(16) if hp0[s] != 0xFFFFFF)
    y_rec = bytes(ct[76 + 38 * ys:114 + 38 * ys])
    y_pid = hp0[ys]
    x_rec = bytes(ship(cpu[0])[76 + 38 * 3:114 + 38 * 3])
    assert x_rec[3], 'X: an empty slot'
    ct[76 + 38 * ys:114 + 38 * ys] = x_rec
    h.uc.mem_write(pct, bytes(ct))
    c0 = {k: rd(k) for k in O_}
    r = h.call(S['mkt_job_begin'], pct, otw[0] << 8 | otw[1])
    assert r >= 0, ('mkt_job_begin', r, rd('jobrc'))
    assert h.u32(S['mkt_job']) == old + 1 and h.u32(S['mkt_job_team']) == (otw[0] << 8 | otw[1]), 'mkt_job / team'
    assert rd('hsell') - c0['hsell'] == 1, ('Y not released', rd('hsell'))
    pl = {p[0]: p for p in pls()}
    assert pl[y_pid][4] == -1, ('Y not a free agent in SmWorld', pl[y_pid])
    assert h.rd(S['mkt_item'], 8)[7] == 1, 'dirty not set by the reconciliation'
    # cseg_5A6A1: the old club's record = careerTeam's first 16 (the write-back); cseg_5DB56: the new careerTeam
    wb = bytearray(ship(old))
    wb[76:76 + 38 * 16] = ct[76:76 + 38 * 16]
    put(0, wb)
    nct, _ = _careerteam(_w5_all(), new)
    pnct = h.put_str(bytes(nct))
    new_before = get(1)
    h.uc.mem_write(S['mkt_sw_ct'], bytes(ntw))
    r = h.call(S['mkt_job_end'], pnct)
    assert r >= 0, ('mkt_job_end', r, rd('jobrc'), rd('swrc'))
    assert human() == new + 1 and rd('jobs') == 1 and h.u32(S['mkt_job']) == 0 and h.rd(S['mkt_item'], 8)[7] == 0, \
        ('after the job end', human(), rd('jobs'), h.rd(S['mkt_item'], 8).hex())
    assert get(1) == new_before, 'the new (human) club\'s record touched by the sweep'
    oldr = get(0)
    shown = {key(oldr[76 + 38 * s:114 + 38 * s]) for s in range(16) if oldr[76 + 38 * s + 3]}
    assert key(y_rec) not in shown, 'Y still in the old club\'s cached record'
    if H1_KNOWN_GAP:
        assert key(x_rec) not in shown, 'X in the old club: the BUY hook landed? set H1_KNOWN_GAP = False'
    else:
        assert key(x_rec) in shown, 'X (bought) missing from the old club after the job change'
    tb, sb = h.put_str(bytes(684)), h.put_str(bytes(16))
    role = [0, 1, 1, 1, 2, 2, 2, 3]
    sh = ship(old)
    h.uc.mem_write(tb, bytes(wb))
    h.uc.mem_write(sb, bytes(role[sh[76 + 38 * s + 26] >> 5] if sh[76 + 38 * s + 3] else 0xFF for s in range(16)))
    assert h.call(S['mkt_h3_team'], tb, sb) >= 0 and h.rd(tb, 684) == oldr, 'the old club != mkt_h3_team'
    hp1, _ = _hpid(h, S, b'HP2.CAR')
    nh = sum(v != 0xFFFFFF for v in hp1)
    assert nh >= 16, ('the new club\'s hpid', nh)
    # a save right after: clean
    car = bytes((i * 71 + 3) & 0xFF for i in range(163689))
    h.dos_files['J.CAR'] = car
    assert h.call(S['mkt_save_car'], h.put_str(b'J.CAR')) == 0
    assert h.call(S['mkt_load_car'], h.put_str(b'J.CAR'), 5, pnct) == 0
    x = h.u32(S['mkt_ctx'])
    W = x + 4
    assert rd('swruns') == 0 and h.rd(S['mkt_item'], 8)[7] == 0, ('the save after a job change: dirty load', rd('swruns'))
    # MC Q3: a job outside the map, one window, back into the map
    out = bytearray(nct)
    out[0], out[1] = 20, 3
    pout = h.put_str(bytes(out))
    assert h.call(S['mkt_job_begin'], pnct, ntw[0] << 8 | ntw[1]) >= 0
    assert h.call(S['mkt_job_end'], pout) >= 0 and h.u32(S['mkt_ctx']) == x and human() == 0, ('outside the map', human())
    abi = h.u32(x)
    sz = struct.unpack(f'<{NSZ}H', h.rd(abi + 8, 2 * NSZ))
    A, MV = x + 4 + sz[0], x + 4 + sz[0] + sz[10]
    assert h.call(h.u32(abi + 8 + 2 * NSZ + 4 * 2), W, 0, 1, MV, A) == 0, 'a window with human 0'
    assert h.call(S['mkt_job_begin'], pout, 20 << 8 | 3) >= 0 and h.u32(S['mkt_job']) == 0, 'outside: mkt_job 0'
    assert h.call(S['mkt_job_end'], pct) >= 0 and human() == old + 1, ('back into the map', human())
    h.call(S['mkt_stop'])
    return True, (f'clubs {old} -> {new}: Y released to SM_FA (hsell 1), out of the old club\'s record = mkt_h3_team; '
                  f'X {"absent (the control: no hook called here; with the hooks = test_mktbin_trade)" if H1_KNOWN_GAP else "present"}; '
                  f'human {new + 1}, new club untouched, hpid {nh} slots, dirty 0; save after: no sweep; outside the '
                  f'map: human 0, market on, a window; back: human {old + 1}')


def test_mktbin_h1_site():
    """h1 / H3-job as the exe links them (-DMKT_SITES): mkt_h1 = mkt_job_begin then the previous target (jmp: its ret
    returns to cseg_942F2), mkt_h3job = cseg_5DB56 (a call) then mkt_job_end, returning to cseg_942F2's caller; the
    market off: the previous targets only, once each; flags and every register kept on both. The sites on each
    original exe (IT EN FR DE, CD + GOG): cseg_942F2's `call cseg_5A6A1` and `jmp cseg_5DB56`, cseg_5DB56 with exactly
    two callers (InitCareer + that jmp), selTeamNumber from cseg_5A6A1 (mkthook.job_sites' asserts)"""
    import mkthook
    from lepatch import LEPatch
    JP, J5, M1, M2, SEL = 0xF300, 0xF320, 0xF8C0, 0xF8C4, 0xF8C8
    img, syms, end = B.loader_image(('-DMKT_SITES',), B.ROOTS + ['mkt_h1', 'mkt_h3job'],
                                    dict(SITE_EXT, MKT_ACPP=H2_ACPP, MKT_D0=H2_D0, MKT_JOB_PREV=JP, MKT_5DB56=J5, MKT_SEL=SEL))
    assert end <= H2_ACPP, hex(end)
    img = bytearray(img)
    for at, mk in ((JP, M1), (J5, M2)):        # (stand-ins: inc [mark]; ret)
        img[at:at + 7] = b'\xff\x05' + struct.pack('<I', B.LOADER_AT + mk) + b'\xc3'
    h = B.Host(B.market_bin(), (bytes(img), syms, end))
    w = lambda a, v: h.uc.mem_write(a, struct.pack('<I', v))
    regs = ('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')
    w(syms['mkt_ctx'], 0)
    w(syms['mkt_job'], 7), w(syms['mkt_job_team'], 0x6503)
    for i, fn in enumerate(('mkt_h1', 'mkt_h3job')):
        w(B.LOADER_AT + M1, 0), w(B.LOADER_AT + M2, 0)
        for k, r in enumerate(regs):
            h.reg(r, 0x01010000 * (k + 3) + i)
        h.call(syms[fn])
        assert (h.u32(B.LOADER_AT + M1), h.u32(B.LOADER_AT + M2)) == ((1, 0) if i == 0 else (0, 1)), (fn, 'previous target')
        assert all(h.reg(r) == (0x01010000 * (k + 3) + i) & 0xFFFFFFFF for k, r in enumerate(regs)), (fn, 'registers')
    assert (h.u32(syms['mkt_job']), h.u32(syms['mkt_job_team'])) == (7, 0x6503), 'the market off: mkt_job touched'
    out = []
    for d in ('', 'gog'):
        for lang in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
            p = LEPatch(os.path.join(ORIG, d, lang + '.EXE'))
            s = mkthook.job_sites(p)
            out.append(f'{(d + " " if d else "")}{lang[:2]} {s["job"]:#x}/{s["tail"]:#x}')
    return True, 'stubs: previous targets once, registers kept, the market off a no-op; sites ' + ', '.join(out)


# ---- the BUY / SALE hooks (mkth3.c part 6; design Fable 16/11, backlog-43's 4.3 rc BLOCKER) ------------------------
class _Trade:
    """a World 2026-27 career at club `old` on the host image, the sweep's cache = old, new and 20 CPU clubs of old's
    team file (their shipped records). The game's own steps of a purchase (cseg_56379 + its tail cseg_56615), a sale
    (cseg_56129), a removal (cseg_52EA6) and a job change are played in Python around the hooks' C entries; the oracles
    are Python's own: PIDMAP.W5 + the shipped files (rec_of / who) and mkt_h3_team on the bytes before a rewrite"""
    NONE = 0xFFFFFF
    FIELDS = ('jobs', 'hbuy', 'hsell', 'hmatch', 'jobrc', 'swruns', 'swdone', 'swrc', 'hmiss', 'trrc', 'only', 'touch',
              'rmskip', 'hnew', 'hown', 'h.hpid', 'hgone', 'hgmiss', 'hgfull', 'gpick', 'gslot', 'gpid', 'hgslot',
              'w.ngame', 'w.game_cap', 'w.game', 'hgret', 'hdir0', 'ddir', 'w.cl', 'xdone', 'xjob', 'xdup', 'xwage')

    def __init__(self, red=False):
        """red: the image built with -DMKT_RED_BUY (088157a's mkt_buy_end: the seller rewritten from SmWorld); a string:
        that red twin's define (-DMKT_RED_GAME, -DMKT_RED_SALE: e65aae3's human2 swap / buyer rewrite)"""
        import mkthook
        import pidmap
        self.all = _w5_all()
        self.files = {k: v for k, v in self.all.items() if k != 'src'}
        smw5 = self.files['SMW5.DAT']
        self.td = tempfile.TemporaryDirectory()
        for k, v in _W5['src'].items():
            open(os.path.join(self.td.name, k), 'wb').write(v)
        self.ref = pidmap.record_reader(self.td.name, 5)
        pm = self.files['PIDMAP.W5']
        self.npid = struct.unpack_from('<I', pm, 16)[0]
        self.loc = lambda p: pidmap.pidmap_loc(pm, p)
        self.O = mkthook.ctx_off(*self.FIELDS)
        self.nc = nc = struct.unpack_from('<I', smw5, 16)[0]
        cmo = 32 + 20 * (2 + 4 * 118)
        self.word = {}
        for c in range(nc):
            cm = smw5[cmo + 4 * c:cmo + 4 * c + 4]
            if cm[0] < 118:
                self.word[c] = (cm[0], cm[2] | cm[3] << 8)
        (self.old, self.otw), (self.new, self.ntw) = _club(smw5)[0]
        cpu = [c for c in sorted(self.word) if self.word[c][0] == self.word[self.old][0] and c not in (self.old, self.new)]
        self.recs = [self.old, self.new] + cpu[:20]
        _, _, self.tmpl = _tmpl()
        if isinstance(red, tuple):              # (('bin', path): another MARKET.BIN - an engine red twin - same image;
            _host()                             #  the career start reads DATA\MARKET.BIN: that one)
            self.h = h = B.Host(red[1], _LOADER)
            self.files['MARKET.BIN'] = open(red[1], 'rb').read()
        else:
            self.h = h = B.Host(B.market_bin(), B.loader_image((red if isinstance(red, str) else '-DMKT_RED_BUY',))) \
                if red else _host()
        for k, v in self.files.items():
            h.dos_files['DATA\\' + k.upper()] = bytes(v)
        self.S = h.lsyms
        h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, self.tmpl)
        n = len(self.recs)
        base = h.put_str(bytes(684 * n))
        self.addr = [base + 684 * k for k in range(n)]
        h.uc.mem_write(self.S['mkt_sw_rec'], struct.pack(f'<{n}I', *self.addr))
        h.uc.mem_write(self.S['mkt_sw_n'], struct.pack('<I', n))
        self.pct = h.put_str(bytes(1292))
        self.pnct = h.put_str(bytes(1292))
        self.tb, self.sb, self.psr = h.put_str(bytes(684)), h.put_str(bytes(16)), h.put_str(bytes(38))
        self.inv = 0

    # --- the data's own view ---------------------------------------------------------------------------------------
    key = staticmethod(lambda r: (r[0], bytes(r[3:25])))
    tw = lambda self, c: (101 + self.word[c][0]) | self.word[c][1] << 8        # (the game's team word: file | ordinal << 8)
    ship = lambda self, c: self.files[f'TMW5.{101 + self.word[c][0]:03d}'][2 + 684 * self.word[c][1]:2 + 684 * (self.word[c][1] + 1)]

    def careerteam(self, c):
        ct = bytearray(1292)
        ct[0], ct[1] = 101 + self.word[c][0], self.word[c][1]
        for s in range(30):
            r = self.ref(self.word[c][0] << 16 | self.word[c][1] << 5 | s)
            if r:
                ct[76 + 38 * s:114 + 38 * s] = r
        return ct

    def rec_of(self, pid):
        l = self.loc(pid)
        return None if l == self.NONE else self.ref(l)

    def pls(self):
        W = self.x + 4
        return {p[0]: p for p in (struct.unpack('<IHHHhHBB', self.h.rd(self.h.u32(W) + 16 * i, 16))
                                  for i in range(self.h.u32(W + 4)))}       # pid: (pid, nat, born, q, club, fa, role, flags)

    def squad(self, c):
        return sorted(p for p, v in self.pls().items() if v[4] == c)

    def who(self, c):
        """{identity: pid} of club c's SmWorld players with a shipped record; the others (generated) under None"""
        out = {None: []}
        for p in self.squad(c):
            r = self.rec_of(p)
            if r:
                out[self.key(r)] = p
            else:
                out[None].append(p)
        return out

    # --- the market's state ----------------------------------------------------------------------------------------
    cnt = lambda self, k: struct.unpack('<i', self.h.rd(self.x + self.O[k], 4))[0]
    u16 = lambda self, k: struct.unpack('<H', self.h.rd(self.x + self.O[k], 2))[0]
    hp = lambda self: list(struct.unpack('<32I', self.h.rd(self.x + self.O['h.hpid'], 128)))
    dirty = lambda self: self.h.rd(self.S['mkt_item'], 8)[7]
    human = lambda self: struct.unpack('<H', self.h.rd(self.x + 4 + HUMAN_AT, 2))[0]
    get = lambda self, k: self.h.rd(self.addr[k], 684)
    ct = lambda self: bytearray(self.h.rd(self.pct, 1292))
    slot = lambda self, s: bytes(self.h.rd(self.pct + 76 + 38 * s, 38))
    shown = lambda self, k: {self.key(t[76 + 38 * s:114 + 38 * s]) for t in (self.get(k),) for s in range(16) if t[76 + 38 * s + 3]}

    def cash(self, c):
        """SmWorld club c's cash (SmClub 160 B on i486: cash at +0)"""
        return struct.unpack('<i', self.h.rd(self.h.u32(self.x + self.O['w.cl']) + 160 * c, 4))[0]

    def poke_fa(self, pid, season):
        """SmWorld: player pid's fa_since (the season he became a free agent)"""
        W = self.x + 4
        pl, n = self.h.u32(W), self.h.u32(W + 4)
        i = next(i for i in range(n) if self.h.u32(pl + 16 * i) == pid)
        self.h.uc.mem_write(pl + 16 * i + 12, struct.pack('<H', season))

    def poke_hp(self, s, pid):
        self.h.uc.mem_write(self.x + self.O['h.hpid'] + 4 * s, struct.pack('<I', pid))

    def start(self):
        h, S = self.h, self.S
        for k, c in enumerate(self.recs):
            h.uc.mem_write(self.addr[k], self.ship(c))
        h.uc.mem_write(self.pct, bytes(self.careerteam(self.old)))
        h.uc.mem_write(S['mkt_sw_ct'], bytes(self.otw))
        h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED4321))
        h.uc.mem_write(S['mkt_profile'], b'\x00')
        h.call(S['mkt_new_in'], 5, self.pct)
        self.x = h.u32(S['mkt_ctx'])
        assert self.x and self.human() == self.old + 1, (B.MKT_ERR.get(h.u32(S['mkt_err'])), self.x and self.human())
        return self

    def window(self):
        """a summer window, then the caches swept (what the window hooks will do)"""
        h, x = self.h, self.x
        abi = h.u32(x)
        sz = struct.unpack(f'<{NSZ}H', h.rd(abi + 8, 2 * NSZ))
        assert h.call(h.u32(abi + 8 + 2 * NSZ + 4 * 2), x + 4, 0, 1, x + 4 + sz[0] + sz[10], x + 4 + sz[0]) == 0, 'window'
        assert h.call(self.S['mkt_h3_sweep'], 0) >= 0, 'the sweep after the window'

    def note(self, pid, to, frm):
        abi = self.h.u32(self.x)
        return self.h.call(self.h.u32(abi + 8 + 2 * NSZ + 4 * 5), self.x + 4, pid, to, 0, frm, 0)

    def abi(self, k, *a):
        """the engine's table entry k (5 note_move, 6 note_new, 32 note_game, 33 note_gone, 34 game_rec) on SmWorld"""
        return self.h.call(self.h.u32(self.h.u32(self.x) + 8 + 2 * NSZ + 4 * k), self.x + 4, *a)

    def grec(self, pid):
        """the game-origin store's record of pid (ABI 8 game_rec), or None"""
        a = self.abi(34, pid) & 0xFFFFFFFF
        return bytes(self.h.rd(a, 38)) if a else None

    def oracle(self, k, t):
        """mkt_h3_team on record bytes t of cache entry k, sr = its shipped roles"""
        role = [0, 1, 1, 1, 2, 2, 2, 3]
        sh = self.ship(self.recs[k])
        self.h.uc.mem_write(self.tb, bytes(t))
        self.h.uc.mem_write(self.sb, bytes(role[sh[76 + 38 * s + 26] >> 5] if sh[76 + 38 * s + 3] else 0xFF for s in range(16)))
        assert self.h.call(self.S['mkt_h3_team'], self.tb, self.sb) >= 0
        return self.h.rd(self.tb, 684)

    # --- the game's steps ------------------------------------------------------------------------------------------
    def buy(self, k, xs, hook=True, team=None, repl=None, price=0, xrec=None):
        """the human buys cache entry k's slot xs (>= 16: its shipped XTRA record): cseg_56379 flags the seller's record
        (+26 bit 2, +33..+36 0) and copies it into the lowest free careerTeam slot; [mkt_buy]; cseg_56615 writes an
        invented replacement over the seller's slot (repl: then 4.0.6 cpurefill FROM SQUAD writes that XTRA record over
        it); [mkt_buy_end on that slot]. Returns (our slot, the record, the hooks' values); self.pre = the seller's cached
        record right before mkt_buy_end. xrec (xs >= 16): the XTRA record the game shows there (an XTRA block cache
        entry's, e.g. after mkt_h3_xtra), else the shipped one"""
        h, c = self.h, self.recs[k]
        if xs < 16:
            at = self.addr[k] + 76 + 38 * xs
        else:
            at = self.psr
            h.uc.mem_write(at, xrec or self.ref(self.word[c][0] << 16 | self.word[c][1] << 5 | xs))
        r = bytearray(h.rd(at, 38))
        assert r[3], 'buy: an empty slot'
        r[26] |= 4
        r[33:37] = bytes(4)
        h.uc.mem_write(at, bytes(r))
        ct = self.ct()
        s = next(i for i in range(32) if not ct[76 + 38 * i + 3])
        h.uc.mem_write(self.pct + 76 + 38 * s, bytes(r))
        r1 = h.call(self.S['mkt_buy'], self.pct, at, self.tw(c) if team is None else team, xs, price) if hook else None
        if xs < 16:
            self.inv += 1
            g = bytearray(r)
            g[3:25] = (b'INVENTED N%d' % self.inv).ljust(22, b'\0')
            g[26] &= 0xE0
            h.uc.mem_write(at, bytes(g) if repl is None else bytes(repl))
        self.pre = self.get(k)
        r2 = h.call(self.S['mkt_buy_end'], at) if hook else None
        return s, bytes(r), (r1, r2)

    @staticmethod
    def zslot(t, y):
        """cseg_56129's search on team record t for our record y: his position's slots (empty ones too), the lowest
        value, the LAST on a tie (`cmp D3, al; jb`); none: any outfield slot (the test's stand-in for its next positions)"""
        same = [i for i in range(16) if t[76 + 38 * i + 26] >> 5 == y[26] >> 5] \
            or [i for i in range(16) if t[76 + 38 * i + 3] and t[76 + 38 * i + 26] >> 5]
        return max(i for i in same if t[76 + 38 * i + 32] == min(t[76 + 38 * j + 32] for j in same))

    def sale(self, s, k, hook=True, at=None, price=0):
        """the human sells careerTeam's slot s to cache entry k: cseg_56129's search picks the buyer's lowest-value
        player of his position (the last on a tie, as its `cmp D3, al; jb`), [mkt_sale_pick: that slot and its record,
        before the copy], writes him there (its number kept, +26 bit 2, +33..+37 0); [mkt_sale]; cseg_52EA6 [mkt_sale:
        the removal] clears our slot. at: the address of the buyer's record the game writes (default cache entry k:
        another copy of the same club for item 3's stale-copy test). self.pre = the buyer's record right before mkt_sale;
        self.pk = (the slot picked, mkt_sale_pick's value)"""
        h = self.h
        base = self.addr[k] if at is None else at
        y = bytearray(self.slot(s))
        t = h.rd(base, 684)
        b = self.zslot(t, y)
        self.pk = (b, h.call(self.S['mkt_sale_pick'], self.tw(self.recs[k]), b, base + 76 + 38 * b) if hook else None)
        y[2] = t[76 + 38 * b + 2]
        y[26] = (y[26] | 4) & 0xFE
        y[33:38] = bytes(5)
        h.uc.mem_write(base + 76 + 38 * b, bytes(y))
        self.pre = self.get(k)
        r1 = h.call(self.S['mkt_sale'], self.pct, self.tw(self.recs[k]), s, price) if hook else None
        return r1, self.free(s, hook)

    def free(self, s, hook=True):
        """cseg_52EA6: careerTeam's slot s removed ([mkt_sale] with no buyer, then the record cleared)"""
        r = self.h.call(self.S['mkt_sale'], self.pct, 0xFFFFFFFF, s, 0) if hook else None
        self.h.uc.mem_write(self.pct + 76 + 38 * s, bytes(38))
        return r

    def trialist(self, name=b'NOBODY TRIALIST'):
        """a player the game makes itself in the lowest free slot (no hook: AddTrialPlayer / the youth team)"""
        ct = self.ct()
        s = next(i for i in range(32) if not ct[76 + 38 * i + 3])
        r = bytearray(ct[76:114])
        r[3:25] = name.ljust(22, b'\0')
        r[37] = 0x9B
        self.h.uc.mem_write(self.pct + 76 + 38 * s, bytes(r))
        return s

    def job(self):
        """the job change old -> new: mkt_job_begin, cseg_5A6A1's write-back, cseg_5DB56's new careerTeam, mkt_job_end.
        Returns (the two values, the old club's record after the write-back)"""
        h, S = self.h, self.S
        r1 = h.call(S['mkt_job_begin'], self.pct, self.tw(self.old))
        wb = bytearray(self.get(0))
        wb[76:76 + 38 * 16] = self.ct()[76:76 + 38 * 16]
        h.uc.mem_write(self.addr[0], bytes(wb))
        h.uc.mem_write(self.pnct, bytes(self.careerteam(self.new)))
        h.uc.mem_write(S['mkt_sw_ct'], bytes(self.ntw))
        r2 = h.call(S['mkt_job_end'], self.pnct)
        return (r1, r2), bytes(wb)


def test_mktbin_trade():
    """the BUY / SALE hooks' C (mkt_buy / mkt_buy_end / mkt_sale), the game's steps played by _Trade:
    (A) the human buys X (a CPU club's slot < 16) and sells Y to another CPU club: X at the human club in SmWorld, his
        careerTeam slot's hpid = his pid, Y at the buyer, his slot's hpid cleared; the seller's cached record = the
        bytes the game left (its invented player kept and noted new, MC 20/11 ruling 4: no sweep), the buyer's = the
        bytes the game left too (MC 20/11 c: no sweep; its overwritten player noted gone, hgone 1), MKT0.dirty 0; a save / load in between: no sweep, hpid as saved; the job change: the reconciliation releases
        nobody, the old club's record has X and not Y;
    (A') the control, the same steps without the hooks: X absent from the old club, Y a free agent (not at the buyer);
    (B) after a window: Y sold, X bought into Y's freed slot (hpid = X's pid); a stale hpid never decides (a trialist's
        slot poked with another player's pid: removed, nothing noted; X's slot poked: X leaves, not the other); an XTRA
        player (slot >= 16) bought by name; an XTRA record SmWorld no longer has at that club: no pid, nothing noted
        (hmiss) - the resolver's own fallback on the shipped record, as no XTRA rewrite reached it (MC 21/11 item 3: in
        the exe xt_block's mkt_h3_xtra no longer shows such a record, test_mktbin_xtra); a free transfer -> SM_FA, a trialist signed in the freed slot: no pid; a seller outside the map, a
        B-team call-up with human2 0: nothing; PIDMAP.W5 gone: MKT_E_SRC, nothing changed; the job change: nobody left
        to release, the old club's record = mkt_h3_team, without the free transfer and the trialist;
    (C) the market off: every entry 0, careerTeam and the cache untouched.
    Not covered here: a generated seller player (none in this cache after one window) - the frame fallback is open."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    T = _Trade()
    h, S, N = T.h, T.S, T.NONE
    out = []

    def pick():
        """X (cache entry k, slot xs, pid) and Y (our slot, pid) of one outfield role: Y our best of it, X better than
        our worst - the frame shows X at the old club whatever its hidden players are"""
        P, hp = T.pls(), T.hp()
        for k in range(2, len(T.recs)):
            w, t = T.who(T.recs[k]), T.get(k)
            for xs in range(16):
                px = w.get(T.key(t[76 + 38 * xs:114 + 38 * xs]))
                if px is None or P[px][6] == 0:
                    continue
                mates = sorted((P[hp[s]][3], s) for s in range(16) if hp[s] != N and P[hp[s]][6] == P[px][6])
                if len(mates) >= 2 and mates[0][0] < P[px][3]:
                    return k, xs, px, mates[-1][1], hp[mates[-1][1]]
        raise AssertionError('no X / Y pair')

    def steps(hook):
        T.start()
        k, xs, px, ys, py = pick()
        kb = next(i for i in range(2, len(T.recs)) if i != k and len(T.squad(T.recs[i])) < 30)
        before = [T.get(i) for i in range(len(T.recs))]
        sx, xrec, rv = T.buy(k, xs, hook)
        yrec = T.slot(ys)
        if hook:
            assert rv == (1, 1), ('mkt_buy / mkt_buy_end', rv, T.cnt('trrc'))
            assert T.pls()[px][4] == T.old and T.hp()[sx] == px and T.cnt('hbuy') == 1 and T.cnt('hmiss') == 0, 'X not noted'
            assert T.get(k) == T.pre and T.key(xrec) not in T.shown(k), 'the seller\'s record != the game\'s'
            assert all(T.get(i) == before[i] for i in range(len(T.recs)) if i != k), 'another record touched by the buy'
            assert (T.dirty(), T.cnt('only'), T.cnt('touch'), T.cnt('swdone'), T.cnt('hnew')) == (0, 0, 0, 0, 1), \
                'dirty / only / no sweep after the buy, the invented player noted'
        rs = T.sale(ys, kb, hook)
        if hook:
            assert rs == (1, 0), ('mkt_sale, then the removal', rs)
            assert T.pls()[py][4] == T.recs[kb] and T.hp()[ys] == N and T.cnt('hsell') == 1, 'Y not at the buyer'
            assert T.get(kb) == T.pre and T.dirty() == 0 and T.cnt('swdone') == 0, 'the buyer\'s record != the game\'s'
            assert (T.cnt('hgone'), T.cnt('hgmiss')) == (1, 0), ('the overwritten player not noted gone', T.cnt('hgmiss'))
            hp1 = T.hp()
            h.dos_files['TR.CAR'] = bytes((i * 37 + 5) & 0xFF for i in range(163689))
            assert h.call(S['mkt_save_car'], h.put_str(b'TR.CAR')) == 0
            assert h.call(S['mkt_load_car'], h.put_str(b'TR.CAR'), 5, T.pct) == 0
            T.x = h.u32(S['mkt_ctx'])
            assert T.cnt('swruns') == 0 and T.hp() == hp1 and T.pls()[px][4] == T.old, 'the save / load between buy and job'
        (r1, r2), wb = T.job()
        assert r1 >= 0 and r2 >= 0 and T.human() == T.new + 1, ('the job change', r1, r2, T.cnt('jobrc'))
        sh = T.shown(0)
        P = T.pls()
        return T.key(xrec) in sh, T.key(yrec) in sh, P[px][4], P[py][4], T.cnt('hsell'), T.get(0) == T.oracle(0, wb), kb

    xin, yin, cx, cy, rel, same, kb = steps(True)
    assert xin and not yin and cx == T.old and cy == T.recs[kb] and rel == 0 and same, ('(A)', xin, yin, cx, cy, rel, same)
    out.append('(A) buy X + sell Y + save / load + job: the old club has X, not Y; Y at the buyer; nobody released at the job')
    xin, yin, cx, cy, rel, same, kb = steps(False)
    assert not xin and not yin and cx != T.old and cy == -1 and rel == 1, ('(A\') the control', xin, yin, cx, cy, rel)
    out.append('(A\') no hooks: X absent, Y a free agent')
    # (B)
    T.start()
    T.window()
    k, xs, px, ys, py = pick()
    kb = next(i for i in range(2, len(T.recs)) if i != k and len(T.squad(T.recs[i])) < 30)
    assert T.sale(ys, kb) == (1, 0) and T.pls()[py][4] == T.recs[kb]
    sx, xrec, rv = T.buy(k, xs)
    assert sx == ys and rv[0] == 1 and T.hp()[ys] == px, ('X into Y\'s freed slot', sx, ys, rv, hex(T.hp()[ys]))
    hp = T.hp()
    pz = next(hp[s] for s in range(16) if hp[s] not in (N, px))
    st = T.trialist()
    T.poke_hp(st, pz)
    n0 = T.cnt('hsell')
    assert T.free(st) == 0 and T.pls()[pz][4] == T.old and T.cnt('hsell') == n0 and T.hp()[st] == N, 'a stale hpid decided'
    T.poke_hp(ys, pz)
    assert T.free(ys) == 1 and T.pls()[px][4] == -1 and T.pls()[pz][4] == T.old, 'identity did not win over a stale hpid'
    out.append('(B) X into Y\'s freed slot; stale hpid never decides')
    xt = lambda c, s: T.ref(T.word[c][0] << 16 | T.word[c][1] << 5 | s)
    kin = next((i, s) for i in range(2, len(T.recs)) for s in range(16, 30)
               if xt(T.recs[i], s) and T.key(xt(T.recs[i], s)) in T.who(T.recs[i]))
    pe = T.who(T.recs[kin[0]])[T.key(xt(T.recs[kin[0]], kin[1]))]
    se, erec, rv = T.buy(*kin)
    assert rv[0] == 1 and T.hp()[se] == pe and T.pls()[pe][4] == T.old, ('an XTRA player bought', rv)
    gone = next(((i, s) for i in range(2, len(T.recs)) for s in range(16, 30)
                 if (i, s) != kin and xt(T.recs[i], s) and T.key(xt(T.recs[i], s)) not in T.who(T.recs[i])), None)
    if gone:
        m0, b0 = T.cnt('hmiss'), T.cnt('hbuy')
        sg, _, rv = T.buy(*gone)
        assert rv == (0, 0) and T.hp()[sg] == N and (T.cnt('hmiss'), T.cnt('hbuy')) == (m0 + 1, b0), ('XTRA left', rv)
        T.free(sg)
    out.append(f'XTRA slot {kin[1]} bought by name' + ('; an XTRA record SmWorld moved away (no rewrite on it): no pid, hmiss' if gone else ''))
    hp = T.hp()
    f = next(s for s in range(16) if hp[s] not in (N, pz, pe))
    pf, frec = hp[f], T.slot(f)
    assert T.free(f) == 1 and T.pls()[pf][4] == -1 and T.hp()[f] == N, 'the free transfer'
    st = T.trialist(b'SIGNED TRIALIST')
    assert st == f and T.hp()[st] == N
    c0 = {q: T.cnt(q) for q in ('hbuy', 'hsell', 'hmiss')}
    w0, ct0 = T.squad(T.old), bytes(T.ct())
    assert T.buy(2, 0, team=20 | 3 << 8)[2] == (0, 0), 'a seller outside the map'
    T.free(next(i for i in range(31, -1, -1) if T.ct()[76 + 38 * i + 3] and T.hp()[i] == N and i != st))
    assert h.call(S['mkt_callup'], T.pct, T.addr[3] + 76, T.tw(T.recs[3]), 0) == 0, 'a call-up with human2 0'
    pm = h.dos_files.pop('DATA\\PIDMAP.W5')
    r = h.call(S['mkt_buy'], T.pct, T.addr[4] + 76, T.tw(T.recs[4]), 0, 0)
    h.dos_files['DATA\\PIDMAP.W5'] = pm
    assert r == E['MKT_E_SRC'] and T.cnt('trrc') == r and T.squad(T.old) == w0 and T.dirty() == 0, ('PIDMAP gone', r)
    assert {q: T.cnt(q) for q in c0} == c0 and bytes(T.ct()) == ct0, 'the refusals changed something'
    n0 = T.cnt('hsell')
    (r1, r2), wb = T.job()
    sh = T.shown(0)
    assert r1 >= 0 and r2 >= 0 and T.cnt('hsell') == n0 and T.get(0) == T.oracle(0, wb), ('(B) the job change', r1, r2)
    assert T.key(frec) not in sh and (wb[0], b'SIGNED TRIALIST'.ljust(22, b'\0')) not in {(wb[0], n) for _, n in sh}, \
        'the free transfer / the trialist in the old club'
    assert pe in T.squad(T.old) and pf not in T.squad(T.old), (T.pls()[pe], T.pls()[pf], T.old)
    out.append('free transfer -> SM_FA, trialist no pid; outside the map / call-up (human2 0) / PIDMAP gone (MKT_E_SRC): '
               'nothing changed; job: nobody to release, old club = mkt_h3_team')
    # (C) the market off
    h.call(S['mkt_stop'])
    snap = (bytes(T.h.rd(T.pct, 1292)), [T.get(i) for i in range(len(T.recs))])
    assert h.call(S['mkt_buy'], T.pct, T.addr[2] + 76, T.tw(T.recs[2]), 0, 0) == 0 and h.call(S['mkt_buy_end'], T.addr[2] + 76) == 0 \
        and h.call(S['mkt_sale'], T.pct, T.tw(T.recs[2]), 0, 0) == 0 and h.call(S['mkt_sale'], T.pct, 0xFFFFFFFF, 0, 0) == 0
    assert snap == (bytes(T.h.rd(T.pct, 1292)), [T.get(i) for i in range(len(T.recs))]), 'the market off: memory touched'
    out.append('(C) market off: 0, nothing touched')
    return True, '; '.join(out)


def test_mktbin_buy_repl():
    """MC 20/11 ruling 4 - ONE rule, the game decides and the market records: after a BUY the seller's slot keeps what
    the game put there and mkt_buy_end notes it into SmWorld, never rewriting the seller from SmWorld.
    (a) a 16-man seller (its hidden players released first: 16 in SmWorld) - the game's invented player (cseg_56615) in
        the slot: noted new at the seller (sm_note_new: nat +0, role from +26, q16 = min(784, value +32 x 16), born
        BORN_MISSING + season - 1, SM_F_GEN), the slot = the game's record (not blank, not the shipped record), the
        seller 16 in SmWorld; the bought player exists once: only in the human club (SmWorld + careerTeam, no cached
        CPU record shows him);
    (b) a 17+ seller with 4.0.6 cpurefill FROM SQUAD: one of its XTRA players (in SmWorld at the seller) written over the
        invented one: he stays the seller's (no new player, hown), the slot = his record, the bought player exists once;
    (c) the red twin (-DMKT_RED_BUY, 088157a's mkt_buy_end: the seller rewritten from SmWorld) FAILs vector (a)'s checks."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import rules
    ROLE8 = (0, 1, 1, 1, 2, 2, 2, 3)

    def vec(T, xtra):
        """one purchase from a seller (xtra False: made a 16-man club; True: a 17+ club, FROM SQUAD); the failed checks"""
        P = T.pls()
        bad = []
        k = next(i for i in range(2, len(T.recs)) if len(T.who(T.recs[i])) - 1 > 16 and not T.who(T.recs[i])[None])
        c = T.recs[k]
        xt = lambda s: T.ref(T.word[c][0] << 16 | T.word[c][1] << 5 | s)
        w = T.who(c)
        hidden = [w[T.key(xt(s))] for s in range(16, 30) if xt(s) and T.key(xt(s)) in w]
        assert hidden, 'no XTRA player in SmWorld at the seller'
        if not xtra:
            for p in hidden:                            # (the hidden players released: a 16-man seller)
                assert T.note(p, -1, c) == 0
            assert len(T.squad(c)) == 16, len(T.squad(c))
        t = T.get(k)
        xs = next(s for s in range(16) if t[76 + 38 * s + 3] and T.key(t[76 + 38 * s:114 + 38 * s]) in w)
        px = w[T.key(t[76 + 38 * xs:114 + 38 * xs])]
        pe = hidden[0]
        erec = T.rec_of(pe) if xtra else None
        sq0, np0, n0 = T.squad(c), len(T.pls()), (T.cnt('hnew'), T.cnt('hown'))
        season = struct.unpack('<I', T.h.rd(T.x + 4 + SEASON_AT, 4))[0]
        sx, xrec, rv = T.buy(k, xs, repl=erec)
        P = T.pls()
        slot = T.get(k)[76 + 38 * xs:114 + 38 * xs]
        if rv != (1, 1):
            bad.append(f'hooks {rv} trrc {T.cnt("trrc")}')
        if not slot[3]:
            bad.append('the slot blank')
        if T.key(slot) == T.key(xrec):
            bad.append('the slot = the shipped (bought) record')
        if bytes(slot) != bytes(T.pre[76 + 38 * xs:114 + 38 * xs]):
            bad.append('the slot != the game\'s record')
        cached = sum(T.key(r[76 + 38 * s:114 + 38 * s]) == T.key(xrec) for r in (T.get(i) for i in range(1, len(T.recs)))
                     for s in range(16) if r[76 + 38 * s + 3])
        ours = sum(T.key(T.slot(s)) == T.key(xrec) for s in range(32) if T.slot(s)[3])
        if P[px][4] != T.old or cached or ours != 1 or T.hp()[sx] != px:
            bad.append(f'the bought player not once in the human club (SmWorld {P[px][4]}, cached {cached}, ours {ours})')
        new = sorted(set(T.squad(c)) - set(sq0))
        if xtra:
            if new or len(P) != np0 or (T.cnt('hnew'), T.cnt('hown')) != (n0[0], n0[1] + 1) or P[pe][4] != c \
                    or T.key(slot) != T.key(erec) or T.squad(c) != sorted(set(sq0) - {px}):
                bad.append(f'FROM SQUAD: new {new} hown {T.cnt("hown")} pe at {P[pe][4]}')
        else:
            g = slot
            want = (g[0], rules.BORN_MISSING + season - 1, min(784, g[32] * 16), c, ROLE8[g[26] >> 5])
            got = [(P[p][1], P[p][2], P[p][3], P[p][4], P[p][6]) for p in new]
            if got != [want] or not P[new[0]][7] & 1 or (T.cnt('hnew'), T.cnt('hown')) != (n0[0] + 1, n0[1]) \
                    or len(T.squad(c)) != 16:
                bad.append(f'the invented player not noted new at the seller: {got} want {want}, n {len(T.squad(c))}')
        if (T.dirty(), T.cnt('touch')) != (0, 0):
            bad.append(f'dirty {T.dirty()} touch {T.cnt("touch")}')
        return bad, T.cnt('swdone')

    out = []
    T = _Trade().start()
    bad, sw = vec(T, False)
    assert not bad and sw == 0, ('(a)', bad, sw)
    out.append('(a) 16-man seller: invented player noted new (q = value x 16, BORN_MISSING), slot kept, X once')
    T.start()
    bad, sw = vec(T, True)
    assert not bad and sw == 0, ('(b)', bad, sw)
    out.append('(b) 17+ seller FROM SQUAD: XTRA player kept at the seller (hown), no new player, X once')
    R = _Trade(red=True).start()
    bad, sw = vec(R, False)
    assert bad and sw == 1, ('(c) the red twin passed vector (a)', bad, sw)
    out.append(f'(c) red twin (seller rewritten from SmWorld) FAILs (a): {"; ".join(bad)}')
    R.start()
    bad, _ = vec(R, True)
    out.append(f'red twin on (b): {"; ".join(bad) if bad else "passes (the frame put the same XTRA player there)"}')
    return True, '; '.join(out)


# ---- game-origin players and the SALE's overwritten one (MC 20/11 night a / b / c) --------------------------------
def _seller16(T):
    """a cache entry k whose club c has > 16 shipped players and no generated one, made a 16-man club (its hidden XTRA
    players released to the free agents), and its shipped slot xs < 16 with player px: (k, c, xs, px)"""
    k = next(i for i in range(2, len(T.recs)) if len(T.who(T.recs[i])) - 1 > 16 and not T.who(T.recs[i])[None])
    c = T.recs[k]
    w = T.who(c)
    xt = lambda s: T.ref(T.word[c][0] << 16 | T.word[c][1] << 5 | s)
    for p in [w[T.key(xt(s))] for s in range(16, 30) if xt(s) and T.key(xt(s)) in w]:
        assert T.note(p, -1, c) == 0
    assert len(T.squad(c)) == 16, len(T.squad(c))
    t = T.get(k)
    xs = next(s for s in range(16) if t[76 + 38 * s + 3] and T.key(t[76 + 38 * s:114 + 38 * s]) in w)
    return k, c, xs, w[T.key(t[76 + 38 * xs:114 + 38 * xs])]


GAME_F = lambda r: (r[0], bytes(r[3:25]), r[25] & 7, r[26], bytes(r[28:33]))   # (nat, name, looks, position / face,
#                                                                                 skills + value; not the age stamp)


def _game_vec(T):
    """(a) + (b) on one _Trade: a purchase from a 16-man seller; the invented player noted game-origin, then three sweeps
    (the plain one, a dirty load's, the job change's). The failed checks"""
    h, S = T.h, T.S
    bad = []
    k, c, xs, px = _seller16(T)
    sq0 = set(T.squad(c))
    sx, xrec, rv = T.buy(k, xs)
    g = bytes(T.pre[76 + 38 * xs:114 + 38 * xs])         # (the game's invented record, as cseg_56615 left it)
    new = sorted(set(T.squad(c)) - sq0)
    P = T.pls()
    if rv != (1, 1) or len(new) != 1:
        return [f'the buy {rv} new {new} trrc {T.cnt("trrc")}'], None
    pg = new[0]
    if P[pg][7] & 0x41 != 0x41 or T.grec(pg) != g:
        bad.append(f'(a) the invented player not game-origin: flags {P[pg][7]:#x}, store {T.grec(pg) and T.grec(pg)[:25]}')

    def look(tag):
        at = [(i, s, T.get(i)[76 + 38 * s:114 + 38 * s]) for i in range(len(T.recs)) for s in range(16)
              if T.get(i)[76 + 38 * s + 3] and T.key(T.get(i)[76 + 38 * s:114 + 38 * s]) == T.key(g)]
        if T.pls()[pg][4] != c or len(at) != 1 or at[0][0] != k or GAME_F(at[0][2]) != GAME_F(g) \
                or at[0][2][25] >> 3:           # (43-age, MC 23/11: invented data has no age stamp)
            bad.append(f'(b) after {tag}: club {T.pls()[pg][4]} shown {[(i, s, bytes(r[3:25]).rstrip(bytes(1))) for i, s, r in at]}'
                       f', the seller\'s slot {bytes(T.get(k)[76 + 38 * xs + 3:76 + 38 * xs + 25]).rstrip(bytes(1))}')
    if h.call(S['mkt_h3_sweep'], 0) < 0:
        bad.append('sweep 1')
    look('sweep 1 (plain)')
    hm = h.rd(S['mkt_item'], 8)
    h.uc.mem_write(S['mkt_item'] + 7, b'\x01')              # (a save that caught an unswept change: its load sweeps)
    h.dos_files['GO.CAR'] = bytes((i * 29 + 3) & 0xFF for i in range(163689))
    n0 = T.cnt('swruns')
    r1 = h.call(S['mkt_save_car'], h.put_str(b'GO.CAR'))
    r2 = h.call(S['mkt_load_car'], h.put_str(b'GO.CAR'), 5, T.pct)
    T.x = h.u32(S['mkt_ctx'])
    if (r1, r2) != (0, 0) or T.cnt('swruns') != 1 or T.grec(pg) != g:
        bad.append(f'the dirty load: {r1} {r2} swruns {T.cnt("swruns")} (from {n0}) store {T.grec(pg) == g}')
    look('sweep 2 (a dirty load: NAME.MKT format 3)')
    (j1, j2), _ = T.job()
    if j1 < 0 or j2 < 0:
        bad.append(f'the job change {j1} {j2}')
    look('sweep 3 (the job change)')
    return bad, (k, c, pg, g)


def test_mktbin_game_origin():
    """MC 20/11 night (a) + (b): the game's invented player at the BUY's seller is a GAME-ORIGIN player.
    (a) mkt_buy_end calls sm_note_game (no w.human2 swap): the new player is SM_F_GEN | SM_F_GAME and the store keeps
        the game's 38-B record; the engine entries: sm_note_new on a CPU club still refused (SM_E_ARG), sm_note_game on
        a CPU club takes, on the human's club / a club past nc refused;
    (b) three sweeps (plain, a dirty load through NAME.MKT format 3, the job change): the seller's cached record shows
        him once, in the bought slot, with the game's name and fields (nat, name, position / face, skills, value) - never
        a NAMES.W5 name;
    (c) the red twin -DMKT_RED_GAME (e65aae3: human2 swap + sm_note_new, a plain SM_F_GEN) FAILs (a) and (b)."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    T = _Trade().start()
    bad, info = _game_vec(T)
    assert not bad, ('(a) / (b)', bad)
    k, c, pg, g = info
    out.append('(a) invented player = SM_F_GAME, the store = the game\'s record; (b) 3 sweeps (plain, dirty load, job): '
               'the game\'s name and fields')
    h = T.h
    sc, rc = h.put_str(bytes(4)), h.put_str(g)
    r = (T.abi(6, c, 1, 1999, 1, 300, sc), T.abi(32, T.human() - 1, rc, 1999, 1, 300, sc),
         T.abi(32, 0xFFFF, rc, 1999, 1, 300, sc), T.abi(32, c, rc, 1999, 1, 320, sc))   # (0xFFFF: past nc)
    assert r == (-1, -1, -1, 0), ('the engine entries (SM_E_ARG -1)', r)
    p2 = struct.unpack('<I', h.rd(sc, 4))[0]
    assert T.pls()[p2][4] == c and T.pls()[p2][7] & 0x40 and T.grec(p2) == g, 'sm_note_game on a CPU club'
    out.append('note_new on a CPU club SM_E_ARG; note_game: human club / past nc SM_E_ARG, a CPU club 0')
    R = _Trade(red='-DMKT_RED_GAME').start()
    bad, _ = _game_vec(R)
    assert bad, '(c) the red twin passed (a) / (b)'
    out.append(f'(c) red twin (human2 swap + note_new) FAILs: {"; ".join(bad)}')
    return True, '; '.join(out)


def _sale_vec(T, xtra):
    """(c) one sale of our outfield player Y to a CPU buyer (xtra False: made a 16-man club; True: one with hidden XTRA
    players in SmWorld, the frame's tie-break) whose overwritten slot holds a shipped player Z. The failed checks"""
    P, hp = T.pls(), T.hp()
    bad = []
    for kb in range(2, len(T.recs)):
        b = T.recs[kb]
        w = T.who(b)
        xt = lambda s: T.ref(T.word[b][0] << 16 | T.word[b][1] << 5 | s)
        hidden = [w[T.key(xt(s))] for s in range(16, 30) if xt(s) and T.key(xt(s)) in w]
        if w[None] or len(T.squad(b)) >= 30 or (xtra and not hidden):
            continue
        ys = next((s for s in range(16) if hp[s] != T.NONE and P[hp[s]][6] in (1, 2, 3)), None)
        t = T.get(kb)
        y = T.slot(ys)
        zs = T.zslot(t, y)
        pz = w.get(T.key(t[76 + 38 * zs:114 + 38 * zs]))
        if pz is not None:
            break
    else:
        raise AssertionError(f'no buyer (xtra {xtra})')
    if not xtra:
        for p in hidden:
            assert T.note(p, -1, b) == 0
    py = hp[ys]
    yk = T.key(T.slot(ys))
    g0, m0 = T.cnt('hgone'), T.cnt('hgmiss')
    rs = T.sale(ys, kb)
    P = T.pls()
    if rs != (1, 0):
        bad.append(f'mkt_sale {rs} trrc {T.cnt("trrc")}')
    if T.get(kb) != T.pre:
        bad.append('the buyer\'s record != the game\'s')
    if P[pz][4] != -2:
        bad.append(f'the overwritten player Z at {P[pz][4]} (in a club: >= 0, a free agent: -1)')
    shown = sum(T.key(r[76 + 38 * s:114 + 38 * s]) == yk for r in (T.get(i) for i in range(1, len(T.recs)))
                for s in range(16) if r[76 + 38 * s + 3])
    ours = sum(T.key(T.slot(s)) == yk for s in range(32) if T.slot(s)[3])
    if P[py][4] != b or shown != 1 or ours:
        bad.append(f'Y not once at the buyer (SmWorld {P[py][4]}, CPU cached records {shown}, careerTeam {ours})')
    if (T.cnt('hgone'), T.cnt('hgmiss')) != (g0 + 1, m0):
        bad.append(f'hgone {T.cnt("hgone") - g0} hgmiss {T.cnt("hgmiss") - m0}')
    T.window()
    P = T.pls()
    if P[pz][4] != -2:
        bad.append(f'Z back after a window: {P[pz][4]}')
    return bad


def test_mktbin_sale_gone():
    """MC 20/11 night (c): the SALE keeps the buyer's slots as cseg_56129 leaves them (our player in, no rewrite from
    SmWorld) and notes the buyer's overwritten player GONE (sm_note_gone: in no club, not a free agent - SM_RETIRED -,
    still so after a window), resolved by identity after the overwrite (mkt_gone: the buyer's SmWorld players no other
    slot shows; more than one - its hidden players - the frame's). Two buyers: a 16-man one (one candidate) and one
    with hidden XTRA players (the frame's tie-break). Y exists once: at the buyer in SmWorld and in its cached record,
    not in careerTeam. The red twin -DMKT_RED_SALE (e65aae3: the buyer rewritten from SmWorld, nothing noted gone)
    FAILs the vector."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for xtra in (False, True):
        T = _Trade().start()
        bad = _sale_vec(T, xtra)
        assert not bad, (f'(c) xtra {xtra}', bad)
        out.append(f'(c) {"a buyer with hidden players" if xtra else "a 16-man buyer"}: the game\'s slots kept, Z gone '
                   '(no club, no free agent, also after a window), Y once at the buyer')
    R = _Trade(red='-DMKT_RED_SALE').start()
    bad = _sale_vec(R, True)
    assert bad, '(c) the red twin passed'
    out.append(f'red twin (buyer rewritten from SmWorld) FAILs: {"; ".join(bad)}')
    return True, '; '.join(out)


# ---- MC's ruling on 8b03902 (20/11): the full store refused, the SALE's pick recorded, no stale copy read -----------
def _gfull_vec(T):
    """item 1a: the store filled to game_cap by sm_note_game on clubs outside the cache, then a purchase from a 16-man
    seller - the game_cap + 1-th call: refused (SM_E_FULL), hgfull 1, nothing made; the slot keeps the game's record,
    unnoted; the invented player exists once (that slot, no SmWorld player, no store entry). The failed checks"""
    h = T.h
    bad = []
    k, c, xs, px = _seller16(T)
    cap = T.u16('w.game_cap')
    rec = bytearray(T.get(k)[76:114])
    sc, rc = h.put_str(bytes(4)), h.put_str(bytes(38))
    clubs = (i for i in range(T.nc) if i not in T.recs and i + 1 != T.human())
    while T.u16('w.ngame') < cap:
        i = next(clubs)
        rec[3:25] = (b'FILLER %d' % i).ljust(22, b'\0')
        h.uc.mem_write(rc, bytes(rec))
        e = T.abi(32, i, rc, 1999, 1, 320, sc)
        assert e in (0, -1, -5), ('filling the store', i, e)        # (-1: past nc / a human club, -5: a full club)
    gs = lambda: bytes(h.rd(h.u32(T.x + T.O['w.game']), 42 * cap))
    store = gs()
    sq0, np0, n0 = set(T.squad(c)), len(T.pls()), (T.cnt('hnew'), T.cnt('hgfull'))
    sx, xrec, rv = T.buy(k, xs)
    g = bytes(T.pre[76 + 38 * xs:114 + 38 * xs])         # (the game's invented record)
    P = T.pls()
    if rv != (1, 1):
        bad.append(f'hooks {rv} trrc {T.cnt("trrc")}')
    if (T.cnt('hnew'), T.cnt('hgfull')) != (n0[0], n0[1] + 1):
        bad.append(f'not refused: hnew +{T.cnt("hnew") - n0[0]}, hgfull +{T.cnt("hgfull") - n0[1]}')
    new = sorted(set(T.squad(c)) - sq0)
    if new or len(P) != np0 or set(T.squad(c)) != sq0 - {px}:
        bad.append(f'a player made at the seller: {[(p, P[p][7]) for p in new]} (np {np0} -> {len(P)})')
    if T.get(k)[76 + 38 * xs:114 + 38 * xs] != g or not g[3]:
        bad.append('the slot != the game\'s record')
    shown = sum(T.key(r[76 + 38 * s:114 + 38 * s]) == T.key(g) for r in (T.get(i) for i in range(len(T.recs)))
                for s in range(16) if r[76 + 38 * s + 3])
    if shown != 1:
        bad.append(f'the invented player shown {shown} times')
    if T.u16('w.ngame') != cap or gs() != store:
        bad.append('the store changed')
    if P[px][4] != T.old:
        bad.append('the bought player not at the human club')
    return bad, cap


def _evict_vec(T):
    """MC 20/11 Q2, vector 1: the store filled to game_cap (clubs outside the cache), then ONE entry departs - its player
    released (a free agent: in no club or list) - and a purchase's invented player (call game_cap + 1) evicts that dead
    entry: noted (hnew +1, hgfull +0, game-origin, the store = the game's record), the released player retired with it
    (never back at a club renamed), ngame still game_cap. The failed checks"""
    bad = []
    k, c, xs, px = _seller16(T)
    cap = T.u16('w.game_cap')
    fill = _fill_store(T, T.get(k)[76:114])
    pd, cd = fill[len(fill) // 2]
    assert T.note(pd, -1, cd) == 0 and T.pls()[pd][4] == -1, 'the departing filler not released'
    sq0, n0, r0 = set(T.squad(c)), (T.cnt('hnew'), T.cnt('hgfull')), T.cnt('hgret')
    sx, xrec, rv = T.buy(k, xs)
    g = bytes(T.pre[76 + 38 * xs:114 + 38 * xs])
    P = T.pls()
    new = sorted(set(T.squad(c)) - sq0)
    if rv != (1, 1) or (T.cnt('hnew'), T.cnt('hgfull')) != (n0[0] + 1, n0[1]):
        bad.append(f'not noted: hooks {rv}, hnew +{T.cnt("hnew") - n0[0]}, hgfull +{T.cnt("hgfull") - n0[1]}')
    if T.cnt('hgret') - r0 != 1:
        bad.append(f'hgret +{T.cnt("hgret") - r0}')
    if len(new) != 1 or not P[new[0]][7] & 0x40 or T.grec(new[0]) != g:
        bad.append(f'the invented player not game-origin at the seller: {[(p, P[p][7]) for p in new]}')
    if P[pd][4] != -2 or T.grec(pd) or T.u16('w.ngame') != cap:
        bad.append(f'the dead entry not evicted: the released player at {P[pd][4]}, his entry {bool(T.grec(pd))}, '
                   f'ngame {T.u16("w.ngame")}')
    if any(not T.grec(p) for p, _ in fill if p != pd):
        bad.append('a live entry evicted')
    return bad, cap


def _fill_store(T, r):
    """the game-origin store filled to game_cap by sm_note_game on clubs outside the cache (record r renamed FILLER n):
    [(pid, club)] in store order"""
    h, rec = T.h, bytearray(r)
    sc, rc = h.put_str(bytes(4)), h.put_str(bytes(38))
    clubs = (i for i in range(T.nc) if i not in T.recs and i + 1 != T.human())
    fill = []
    while T.u16('w.ngame') < T.u16('w.game_cap'):
        i = next(clubs)
        rec[3:25] = (b'FILLER %d' % i).ljust(22, b'\0')
        h.uc.mem_write(rc, bytes(rec))
        if T.abi(32, i, rc, 1999, 1, 320, sc) == 0:
            fill.append((struct.unpack('<I', h.rd(sc, 4))[0], i))
    return fill


def _order_vec(T):
    """MC 21/11: the eviction order - four fillers released, fa_since A 3, B 1, C 2, D 1 (B's pid < D's: the tie); two
    purchases' invented players evict B (the longest released, the lower pid of the tie), then D; A and C keep their
    entries and stay free agents; hgret +2. The failed checks"""
    k, c, xs, px = _seller16(T)
    fill = _fill_store(T, T.get(k)[76:114])
    (pa, ca), (pb, cb), (pc, cc), (pd, cd) = fill[10], fill[20], fill[30], fill[40]
    for p, cl, fa in ((pa, ca, 3), (pb, cb, 1), (pc, cc, 2), (pd, cd, 1)):
        assert T.note(p, -1, cl) == 0
        T.poke_fa(p, fa)
    r0, bad, got = T.cnt('hgret'), [], []
    for step, want in enumerate((pb, pd)):
        if step:
            k, c, xs, px = _seller16(T)
        _, _, rv = T.buy(k, xs)
        P = T.pls()
        gone = [p for p in (pa, pb, pc, pd) if P[p][4] == -2]
        got.append(gone)
        if rv != (1, 1) or want not in gone or T.grec(want):
            bad.append(f'purchase {step + 1}: retired {gone}, want {want} (hooks {rv}, trrc {T.cnt("trrc")})')
    P = T.pls()
    if any(P[p][4] != -1 or not T.grec(p) for p in (pa, pc)):
        bad.append(f'A / C touched: clubs {P[pa][4]} {P[pc][4]}, entries {bool(T.grec(pa))} {bool(T.grec(pc))}')
    if T.cnt('hgret') - r0 != 2:
        bad.append(f'hgret +{T.cnt("hgret") - r0}')
    return bad, (pa, pb, pc, pd, got)


_NOEVICT = {}


def _noevict_bin():
    """MARKET.BIN with the engine's red twin -DSM_RED_NOEVICT (no eviction: a full store refuses): sm_market.c compiled
    with the blob's own command (make -n) into the cache, the other objects as built"""
    import shlex
    import mkmarketbin
    if 'bin' in _NOEVICT:
        return _NOEVICT['bin']
    objs = mkmarketbin.objects(B.SCE)
    cmd = [l for l in subprocess.run(['make', '-n', '-B', '-C', B.SCE, 'build/market_blob/sm_market.o'], capture_output=True,
                                     text=True, check=True).stdout.splitlines() if ' -c -o ' in l]
    assert len(cmd) == 1, cmd
    a = shlex.split(cmd[0])
    os.makedirs(B.CACHE, exist_ok=True)
    o = os.path.join(B.CACHE, f'sm_market-noevict.{os.getpid()}.o')
    a[a.index('-o') + 1] = o
    subprocess.run(a[:1] + ['-DSM_RED_NOEVICT'] + a[1:], cwd=B.SCE, check=True)
    out = os.path.join(B.CACHE, f'MARKET-noevict.{os.getpid()}.BIN')
    mkmarketbin.write([o if os.path.basename(x) == 'sm_market.o' else x for x in objs], out)
    os.remove(o)
    _NOEVICT['bin'] = out
    return out


def test_mktbin_game_evict():
    """MC 20/11 Q2 ((c) rejected: a player who vanishes is as bad as a rename): a full store EVICTS a dead entry before
    it refuses. Vector 1 (_evict_vec): one filler's player released -> his entry evicted (he retires with it), the
    purchase's invented player noted, hgfull +0, hgret +1. The order (MC 21/11, _order_vec): the longest released
    first, ties by pid. Vector 2 = test_mktbin_game_full's (every entry live: refused, hgfull
    +1). The red twin: MARKET.BIN built with -DSM_RED_NOEVICT (no eviction) FAILs vector 1."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    T = _Trade().start()
    bad, cap = _evict_vec(T)
    assert not bad, ('Q2 vector 1', bad)
    out.append(f'store full ({cap}), one released player: his entry evicted (he retires), the invented player noted, '
               'hgfull +0, hgret +1')
    T.start()
    bad, (pa, pb, pc, pd, got) = _order_vec(T)
    assert not bad, ('MC 21/11 order', bad)
    out.append(f'order: released fa_since A 3 / B 1 / C 2 / D 1 (tie B {pb} < D {pd}): evicted B then D, A and C kept, '
               'hgret +2')
    bin_ = _noevict_bin()
    try:
        R = _Trade(red=('bin', bin_)).start()
        bad, _ = _evict_vec(R)
    finally:
        for p in (bin_, os.path.splitext(bin_)[0] + '.syms.json'):
            if os.path.exists(p):
                os.remove(p)
        _NOEVICT.clear()
    assert bad, 'Q2: the red twin (no eviction) passed vector 1'
    out.append(f'red twin (-DSM_RED_NOEVICT) FAILs: {"; ".join(bad)}')
    return True, '; '.join(out)


def test_mktbin_game_full():
    """MC 20/11 (ruling on 8b03902, 1a): the store full - the game_cap + 1-th sm_note_game (a purchase's invented
    player) is REFUSED: SM_E_FULL, hgfull 1, no player made (never a plain generated one with a NAMES.W5 name: the
    rename bug), the seller's slot keeps the game's record unnoted - he exists once -, the store's bytes unchanged.
    The red twin -DMKT_RED_GFULL (f1d9d3a's fallback: a plain generated player) FAILs the vector. The engine's own check:
    market-check's game test (the cap + 1-th call SM_E_FULL, nothing made; no store the same)."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    T = _Trade().start()
    bad, cap = _gfull_vec(T)
    assert not bad, ('1a', bad)
    out.append(f'store full ({cap} entries): call {cap + 1} refused, hgfull 1, nothing made, the slot = the game\'s '
               'record (shown once), the store unchanged')
    R = _Trade(red='-DMKT_RED_GFULL').start()
    bad, _ = _gfull_vec(R)
    assert bad, '1a: the red twin passed'
    out.append(f'red twin (plain generated fallback) FAILs: {"; ".join(bad)}')
    return True, '; '.join(out)


ROLE8 = (0, 1, 1, 1, 2, 2, 2, 3)


def _pick_vec(T):
    """item 2: a buyer kb with hidden XTRA players; the human first buys its shipped player S (slot xs, our Y's
    position) and the game's replacement N has value 0 (game-origin, q 0: the frame of kb shows a hidden player of N's
    role instead of him); then Y is sold to kb - cseg_56129 picks N's slot (the weakest of Y's position). The pick
    records that slot and N's pid by identity; N gone (SM_RETIRED, store entry dropped), the hidden players still kb's,
    hgslot 0. The failed checks"""
    P, hp = T.pls(), T.hp()
    for kb in range(2, len(T.recs)):
        b = T.recs[kb]
        w = T.who(b)
        xt = lambda s, b=b: T.ref(T.word[b][0] << 16 | T.word[b][1] << 5 | s)
        hidden = [w[T.key(xt(s))] for s in range(16, 30) if xt(s) and T.key(xt(s)) in w]
        t = T.get(kb)
        if w[None] or len(T.squad(b)) >= 30 or not hidden:
            continue
        hit = None
        for ys in range(16):
            if hp[ys] == T.NONE or P[hp[ys]][6] not in (1, 2, 3):
                continue
            pos = T.slot(ys)[26] >> 5
            if not any(P[p][6] == ROLE8[pos] for p in hidden):
                continue
            xs = next((s for s in range(16) if t[76 + 38 * s + 3] and t[76 + 38 * s + 26] >> 5 == pos
                       and T.key(t[76 + 38 * s:114 + 38 * s]) in w), None)
            if xs is not None:
                hit = ys, xs
                break
        if hit:
            break
    else:
        raise AssertionError('no buyer with hidden players of our position\'s role')
    ys, xs = hit
    bad = []
    n = bytearray(T.get(kb)[76 + 38 * xs:114 + 38 * xs])
    n[3:25] = b'WEAK INVENTED'.ljust(22, b'\0')
    n[32] = 0
    sq0 = set(T.squad(b))
    _, _, rv = T.buy(kb, xs, repl=bytes(n))
    pn = sorted(set(T.squad(b)) - sq0)
    if rv != (1, 1) or len(pn) != 1 or not T.grec(pn[0]):
        return [f'the weak invented player not noted game-origin: {rv} {pn}'], None
    pn = pn[0]
    hid = [p for p in T.squad(b) if p != pn and T.key(T.rec_of(p) or bytes(38)) not in T.shown(kb)]
    py = T.hp()[ys]
    g0 = (T.cnt('hgone'), T.cnt('hgmiss'), T.cnt('hgslot'))
    rs = T.sale(ys, kb)
    P = T.pls()
    if T.pk[0] != xs or T.pk[1] != 1:
        bad.append(f'the game picked slot {T.pk[0]} (N at {xs}), pick hook {T.pk[1]}')
    if rs != (1, 0):
        bad.append(f'mkt_sale {rs} trrc {T.cnt("trrc")}')
    if P[pn][4] != -2 or T.grec(pn):
        bad.append(f'N (the overwritten one) at {P[pn][4]}, store entry {bool(T.grec(pn))}')
    gone = [p for p in hid if P[p][4] != b]
    if gone:
        bad.append(f'hidden players taken for him: {gone} at {[P[p][4] for p in gone]}')
    if P[py][4] != b:
        bad.append('Y not at the buyer')
    if (T.cnt('hgone') - g0[0], T.cnt('hgmiss') - g0[1], T.cnt('hgslot') - g0[2]) != (1, 0, 0):
        bad.append(f'hgone / hgmiss / hgslot +{T.cnt("hgone") - g0[0]} / +{T.cnt("hgmiss") - g0[1]} / '
                   f'+{T.cnt("hgslot") - g0[2]}')
    return bad, (kb, xs, pn, len(hid))


def test_mktbin_sale_pick():
    """MC 20/11 (ruling on 8b03902, item 2): the SALE's overwritten player from cseg_56129's own choice - mkt_sale_pick
    at its `mov eax, A2` after the search (D1 the slot, A3 + 76 its record, not yet copied), identity on the record
    itself; the frame tie-break is gone (CONVENTIONS 14a). Vector: N, the game's weak invented player at a buyer with
    hidden players (the frame shows one of those in N's place), is the one cseg_56129 overwrites: N gone, every hidden
    player kept, hgslot 0. Self-check: a pick whose record does not show our player after the copy counts hgslot.
    The red twin -DMKT_RED_PICK (8b03902's mkt_gone: the frame's tie-break after the copy) FAILs the vector. The site:
    one match, `mov eax, A2` with its fixup to A2, in the 8 original exes."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import mkthook
    from lepatch import LEPatch
    out = []
    T = _Trade().start()
    bad, info = _pick_vec(T)
    assert not bad, ('item 2', bad)
    out.append(f'N (weak invented, slot {info[1]}) overwritten at a buyer with {info[3]} hidden players: N gone, the '
               'hidden ones kept, hgone 1, hgslot 0')
    h = T.h                                     # (the self-check: a pick on a record the game then does not write)
    T.start()
    hp = T.hp()
    ys = next(s for s in range(16) if hp[s] != T.NONE and T.pls()[hp[s]][6] in (1, 2, 3))
    kb = next(i for i in range(2, len(T.recs)) if len(T.squad(T.recs[i])) < 30 and not T.who(T.recs[i])[None])
    t = T.get(kb)
    zs = T.zslot(t, T.slot(ys))
    other = next(s for s in range(16) if s != zs and t[76 + 38 * s + 3])
    s0 = T.cnt('hgslot')
    assert h.call(T.S['mkt_sale_pick'], T.tw(T.recs[kb]), other, T.addr[kb] + 76 + 38 * other) == 1
    y = bytearray(T.slot(ys))
    h.uc.mem_write(T.addr[kb] + 76 + 38 * zs, bytes(y))     # (the game writes another slot than the pick says)
    assert h.call(T.S['mkt_sale'], T.pct, T.tw(T.recs[kb]), ys, 0) == 1 and T.cnt('hgslot') == s0 + 1, \
        ('the self-check', T.cnt('hgslot') - s0)
    out.append('self-check: the pick\'s slot != the slot showing our player -> hgslot 1')
    R = _Trade(red='-DMKT_RED_PICK').start()
    bad, _ = _pick_vec(R)
    assert bad, 'item 2: the red twin passed'
    out.append(f'red twin (frame tie-break) FAILs: {"; ".join(bad)}')
    sites = []
    for d in ('', 'gog'):
        for lang in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
            p = LEPatch(os.path.join(ORIG, d, lang + '.EXE'))
            sites.append(f'{(d + " " if d else "")}{lang[:2]} {mkthook.trade_sites(p)["pick"]:#x}')
    out.append('pick site ' + ', '.join(sites))
    return True, '; '.join(out)


def _stale_reads(T, game_writes_copy):
    """item 3: buyer kb cached twice (cache entry kb + a second copy, as selTeams + currentTeam); the game writes one
    (game_writes_copy: the second, else entry kb), the other stays stale. Unicorn counts the market's reads of each
    copy from the pick to the removal's end. Returns ({copy: reads}, the stale one, the written one, failed checks)"""
    from unicorn import UC_HOOK_MEM_READ
    h = T.h
    hp, P = T.hp(), T.pls()
    ys = next(s for s in range(16) if hp[s] != T.NONE and P[hp[s]][6] in (1, 2, 3))
    kb = next(i for i in range(2, len(T.recs)) if len(T.squad(T.recs[i])) < 30 and not T.who(T.recs[i])[None])
    second = h.put_str(T.get(kb))
    n = len(T.recs)
    h.uc.mem_write(T.S['mkt_sw_rec'] + 4 * n, struct.pack('<I', second))
    h.uc.mem_write(T.S['mkt_sw_n'], struct.pack('<I', n + 1))
    wrote, stale = (second, T.addr[kb]) if game_writes_copy else (T.addr[kb], second)
    reads = {wrote: 0, stale: 0}

    def rd(uc, access, addr, size, value, data):
        for a in reads:
            if a <= addr < a + 684:
                reads[a] += 1
    hk = h.uc.hook_add(UC_HOOK_MEM_READ, rd)
    try:
        g0 = T.cnt('hgone')
        rs = T.sale(ys, kb, at=wrote)
    finally:
        h.uc.hook_del(hk)
        h.uc.mem_write(T.S['mkt_sw_n'], struct.pack('<I', n))
    bad = [] if rs == (1, 0) and T.cnt('hgone') == g0 + 1 else [f'the sale {rs}, hgone +{T.cnt("hgone") - g0}']
    return reads, stale, wrote, bad


def test_mktbin_sale_stale():
    """MC 20/11 (ruling on 8b03902, item 3): the buyer's second cached copy stays as the game leaves it (stale: its
    overwritten player still shown), provided the market never READS it. Unicorn's memory hook counts every read of each
    copy by the market's code (the Python stand-in for the game writes through mem_write: not counted) from
    mkt_sale_pick to the removal: the stale copy 0 reads, the copy the game wrote > 0 (the pick's identity + the
    self-check), with either copy the written one. The assert's own check: the red twin -DMKT_RED_PICK (8b03902's
    mkt_gone walked every cached copy) reads the stale copy. mercato-h3.md has the table of every read."""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for second in (False, True):
        T = _Trade().start()
        reads, stale, wrote, bad = _stale_reads(T, second)
        assert not bad and reads[stale] == 0 and reads[wrote] > 0, ('item 3', second, bad, reads)
        out.append(f'game writes {"the second copy" if second else "cache entry"}: stale copy 0 reads, written copy '
                   f'{reads[wrote]}')
    R = _Trade(red='-DMKT_RED_PICK').start()
    reads, stale, wrote, _ = _stale_reads(R, True)
    assert reads[stale] > 0, ('the assert never fires: the red twin did not read the stale copy', reads)
    out.append(f'red twin (mkt_gone) reads the stale copy {reads[stale]} times: the assert fires')
    return True, '; '.join(out)


# ---- the deal's direction and its fee (MC 21/11): mkt_deal at the deal's entry, mkt_leg per leg -------------------
FEE = 1234                                      # (an offerAmount: the game's unit, passed as it is)


def _deal_legs(T, kind, shared):
    """the legs of one 3-leg deal on club k, in the game's order (cseg_592D5 / cseg_55F53):
    'buy' - we buy X (k's slot xs = [dseg_17A6CE]) giving our A ([17A6D2]) and B ([17A6D4]): BUY X, SALE A, SALE B;
    'sale' - k buys our Y (our slot ys = [17A6CE]) giving its C ([17A6D2]) and D ([17A6D4]): BUY C, SALE Y, BUY D.
    shared: the part-exchange player A / C at the main player's slot number (the old ambiguity). Returns (k, main slot,
    [(leg kind, slot, pid)]) with the players' pids (SmWorld), main first among its kind"""
    hp, P = T.hp(), T.pls()
    ours = [s for s in range(16) if hp[s] != T.NONE and P[hp[s]][6] in (1, 2, 3)]
    for k in range(2, len(T.recs)):
        c = T.recs[k]
        t, w = T.get(k), T.who(c)
        if w[None] or len(T.squad(c)) > 26:
            continue
        theirs = [s for s in range(16) if t[76 + 38 * s + 3] and T.key(t[76 + 38 * s:114 + 38 * s]) in w]
        pid = lambda s: w[T.key(t[76 + 38 * s:114 + 38 * s])]
        if kind == 'buy':
            xs = next((s for s in theirs if s in ours or not shared), None)
            if xs is None:
                continue
            a = xs if shared else next(s for s in ours if s != xs)
            b = next(s for s in ours if s != a)
            return k, xs, [('buy', xs, pid(xs)), ('sale', a, hp[a]), ('sale', b, hp[b])]
        ys = next((s for s in ours if s in theirs or not shared), None)
        if ys is None:
            continue
        cs = ys if shared else next(s for s in theirs if s != ys)
        yp = T.ct()[76 + 38 * ys + 26] >> 5     # (D at another position than Y: cseg_56129 writes Y over one of the
        ds = next((s for s in theirs if s != cs and t[76 + 38 * s + 26] >> 5 != yp), None)   # buyer's same-position
        if ds is None:                          #  players - over D himself, the game would then sell Y back)
            continue
        return k, ys, [('buy', cs, pid(cs)), ('sale', ys, hp[ys]), ('buy', ds, pid(ds))]
    raise AssertionError(('no club for the deal', kind, shared))


def _deal_vec(T, kind, shared, fee=FEE):
    """one deal through the hooks' C as the sites call it: mkt_deal(direction, main slot, fee) at the entry, each leg's
    price = mkt_leg(its kind, its slot) given to mkt_buy / mkt_sale, mkt_deal(0) at the return; fee 0 = the control (no
    deal: every leg 0, the sites before MC 21/11). Returns (facts, failed checks)"""
    S = T.S
    k, main, legs = _deal_legs(T, kind, shared)
    c, hc = T.recs[k], T.old
    cash0, n0 = (T.cash(c), T.cash(hc)), {f: T.cnt(f) for f in ('hbuy', 'hsell', 'hgone', 'hgmiss', 'hmiss', 'trrc', 'hdir0')}
    if fee:
        T.h.call(S['mkt_deal'], MKT_DBUY if kind == 'buy' else MKT_DSALE, main, fee)
    got = []
    for lk, slot, pid in legs:
        price = T.h.call(S['mkt_leg'], MKT_DBUY if lk == 'buy' else MKT_DSALE, slot) if fee else 0
        got.append(price)
        if lk == 'buy':
            T.buy(k, slot, price=price)
        else:
            T.sale(slot, k, price=price)
    if fee:
        T.h.call(S['mkt_deal'], 0, 0, 0)
    P = T.pls()
    f = dict(k=k, main=main, legs=legs, fees=got, cash=(T.cash(c) - cash0[0], T.cash(hc) - cash0[1]),
             clubs=[P[p][4] for _, _, p in legs], d={x: T.cnt(x) - v for x, v in n0.items()}, hp=T.hp())
    bad = []
    want = [fee, 0, 0] if kind == 'buy' else [0, fee, 0]
    if got != want:
        bad.append(f'fees {got}, want {want} (main slot {main}, legs {[(a, s) for a, s, _ in legs]})')
    wc = (fee, -fee) if kind == 'buy' else (-fee, fee)
    if f['cash'] != wc:
        bad.append(f'cash moved {f["cash"]} (seller / buyer {c}, human {hc}), want {wc}')
    wl = [hc, c, c] if kind == 'buy' else [hc, c, hc]
    if f['clubs'] != wl:
        bad.append(f'clubs after {f["clubs"]}, want {wl}')
    if T.cnt('ddir'):
        bad.append(f'ddir {T.cnt("ddir"):#x} after the deal')
    return f, bad


MKT_DBUY, MKT_DSALE = 1, 2


def test_mktbin_deal():
    """MC 21/11: the deal's direction decides its main leg. 3-leg deals both ways (we buy X giving our A and B; a CPU
    club buys our Y giving its C and D), each with and without a part-exchange player at the main player's slot number
    (the old ambiguity): main = the right player with fee = offerAmount (the game's unit, as it is), the other legs 0;
    each player noted once (at the club the deal sends him to), the money only on the main leg (seller +fee, buyer
    -fee in SmWorld); against the control (the same legs, no deal: every price 0) hpid, hbuy / hsell / hgone / hgmiss /
    hmiss and every player's club are the same. A leg outside a deal (and after one: the direction cleared): 0 and
    hdir0 +1. Red twin -DMKT_RED_DIR (the old rule: D1 == [dseg_17A6CE], no direction) FAILs the shared-slot cases"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for kind in ('buy', 'sale'):
        for shared in (False, True):
            T, C = _Trade().start(), _Trade().start()
            f, bad = _deal_vec(T, kind, shared)
            g, gbad = _deal_vec(C, kind, shared, fee=0)
            assert not bad, (kind, shared, bad)
            PT, PC = T.pls(), C.pls()
            same = (f['clubs'] == g['clubs'] and f['hp'] == g['hp'] and PT.keys() == PC.keys()
                    and all(PT[p][4] == PC[p][4] for p in PT)
                    and {x: v for x, v in f['d'].items() if x != 'hdir0'} == {x: v for x, v in g['d'].items() if x != 'hdir0'})
            assert same, (kind, shared, 'not as the control', f['d'], g['d'])
            assert f['d']['hdir0'] == 0, (kind, shared, 'hdir0 inside the deal', f['d'])
            out.append(f'{kind}{" shared slot " + str(f["main"]) if shared else ""}: fees {f["fees"]}')
    T = _Trade().start()
    k, xs, legs = _deal_legs(T, 'buy', False)
    r = [T.h.call(T.S['mkt_leg'], MKT_DBUY, xs)]
    T.h.call(T.S['mkt_deal'], MKT_DBUY, xs, FEE)
    T.h.call(T.S['mkt_deal'], 0, 0, 0)
    r.append(T.h.call(T.S['mkt_leg'], MKT_DBUY, xs))
    assert r == [0, 0] and T.cnt('hdir0') == 2, ('a leg outside a deal / after it', r, T.cnt('hdir0'))
    out.append('outside / after a deal: 0, hdir0 +2')
    red = []
    for kind in ('buy', 'sale'):
        R = _Trade(red='-DMKT_RED_DIR').start()
        _, bad = _deal_vec(R, kind, True)
        assert bad, ('red twin -DMKT_RED_DIR passes the shared slot', kind)
        red.append(f'{kind}: {bad[0]}')
    return True, '; '.join(out) + '; red twin (-DMKT_RED_DIR) FAILs: ' + ' | '.join(red)


MKT_XENT = 4 + 14 * 38                          # (xtra.py's XTRA block cache entry: dw team, db players, db valid, 14 x 38 B)


def _xtra_vec(T):
    """MC 21/11 item 3: after a window, cache entry k's club c with >= 2 real hidden players; one of its shipped XTRA
    players P (slot ps >= 16, in SmWorld at c) moved away by SmWorld (note_move to another CPU club). An XTRA block cache
    entry as xt_block's miss leaves it (the XTRA file's block: P still at ps), valid 1 -> mkt_h3_xtra -> the human buys
    XTRA slot ps (or the first named one if ps is blank now) with the record the block shows. Returns (facts, failed)"""
    h, S, N = T.h, T.S, T.NONE
    T.start()
    T.window()
    xt = lambda c, s: T.ref(T.word[c][0] << 16 | T.word[c][1] << 5 | s)
    pick = None
    for k in range(2, len(T.recs)):
        c = T.recs[k]
        w = T.who(c)
        sh = {T.key(r) for r in (T.oracle(k, T.get(k)),) for r in [r[76 + 38 * s:114 + 38 * s] for s in range(16)] if r[3]}
        hid = [key for key in w if key is not None and key not in sh]
        xs = [s for s in range(16, 30) if xt(c, s) and T.key(xt(c, s)) in hid]
        if len(hid) >= 2 and xs:
            pick = (k, c, xs[0])
            break
    assert pick, 'no CPU club with 2+ hidden real players and an XTRA one of them'
    k, c, ps = pick
    pp = T.who(c)[T.key(xt(c, ps))]
    kb = next(i for i in range(2, len(T.recs)) if i != k and len(T.squad(T.recs[i])) < 30)
    assert T.note(pp, T.recs[kb], c) == 0 and T.pls()[pp][4] == T.recs[kb], 'SmWorld moving P away'
    tw = T.tw(c)
    e = bytearray(MKT_XENT)
    e[0], e[1], e[3] = tw & 0xFF, tw >> 8, 1
    for s in range(16, 30):
        r = xt(c, s)
        if r:
            e[4 + 38 * (s - 16):4 + 38 * (s - 15)] = r
    e[2] = sum(1 for s in range(14) if e[4 + 38 * s + 3])
    ea = h.put_str(bytes(e))
    x0 = T.cnt('xdone')
    rc = h.call(S['mkt_h3_xtra'], ea)
    e1 = bytes(h.rd(ea, MKT_XENT))
    blk = [e1[4 + 38 * s:42 + 38 * s] for s in range(14)]
    named = [T.key(r) for r in blk if r[3]]
    w = T.who(c)
    sh = {T.key(r) for r in (T.oracle(k, T.get(k)),) for r in [r[76 + 38 * s:114 + 38 * s] for s in range(16)] if r[3]}
    hid = sorted((key for key in w if key is not None and key not in sh), key=lambda key: T.squad(c).index(w[key]))
    pk = T.key(xt(c, ps))
    bad = []
    if rc < 0 or e1[3] != 2 or T.cnt('xdone') != x0 + 1 or e1[2] != len(named):
        bad.append(f'mkt_h3_xtra rc {rc}, valid {e1[3]}, players {e1[2]} (named {len(named)}), xdone +{T.cnt("xdone") - x0}')
    if pk in named:
        bad.append(f'P ({pp}, moved to {T.recs[kb]}) still in the XTRA block at slot {16 + named.index(pk)}')
    if sorted(named) != sorted(hid) or len(set(named)) != len(named):
        bad.append(f'the block shows {len(named)} players, want the {len(hid)} hidden real ones of club {c} '
                   f'(extra {len(set(named) - set(hid))}, missing {len(set(hid) - set(named))})')
    xs = ps if blk[ps - 16][3] else 16 + next(s for s in range(14) if blk[s][3])
    q = blk[xs - 16]
    pq = w.get(T.key(q))
    m0, b0 = T.cnt('hmiss'), T.cnt('hbuy')
    sx, _, rv = T.buy(k, xs, xrec=q)
    P, ct, hp = T.pls(), T.ct(), T.hp()
    if pq is None or rv[0] != 1 or hp[sx] != pq or P[pq][4] != T.old or T.cnt('hbuy') != b0 + 1 or T.cnt('hmiss') != m0:
        bad.append(f'the buy of XTRA slot {xs}: hooks {rv}, hpid {hp[sx]:#x} (want {pq}), club '
                   f'{P[pq][4] if pq in P else None} (want {T.old}), hbuy +{T.cnt("hbuy") - b0}, hmiss +{T.cnt("hmiss") - m0}')
    shows = [s for s in range(32) if ct[76 + 38 * s + 3] and T.key(ct[76 + 38 * s:114 + 38 * s]) == T.key(q)]
    if len(shows) != 1:
        bad.append(f'the bought player in careerTeam slots {shows}')
    if P[pp][4] != T.recs[kb] or any(T.key(ct[76 + 38 * s:114 + 38 * s]) == pk for s in range(32) if ct[76 + 38 * s + 3]):
        bad.append(f'P exists twice: SmWorld club {P[pp][4]} (want {T.recs[kb]}), careerTeam shows him '
                   f'{T.key(q) == pk}')
    return dict(c=c, k=k, ps=ps, pp=pp, xs=xs, pq=pq, named=len(named), hid=len(hid)), bad


def _xjob_vec(T):
    """MC 21/11 item 3, the job path (Regia 21/11): after a window, cache entry k's club c (a CPU club) with >= 2 real
    hidden players, one of its shipped XTRA players P moved away by SmWorld. The human takes the job at c: mkt_job_begin;
    cseg_5DB56 copies c's cached record into careerTeam 0..15, then xtra_load's xl_read leaves xblock = the XTRA file's
    block without the names already in 0..15, compacted (P still in it); [mkt_h3_xjob(xblock, careerTeam, n)]; the block
    -> careerTeam 16..; mkt_job_end. Also: mkt_h3_xjob outside a job change leaves the block and n as they are.
    Returns (facts, failed)"""
    h, S, N = T.h, T.S, T.NONE
    T.start()
    T.window()
    xt = lambda c, s: T.ref(T.word[c][0] << 16 | T.word[c][1] << 5 | s)
    pick = None
    for k in range(2, len(T.recs)):
        c = T.recs[k]
        w = T.who(c)
        sh = T.shown(k)
        hid = [key for key in w if key is not None and key not in sh]
        xs = [s for s in range(16, 30) if xt(c, s) and T.key(xt(c, s)) in hid]
        if len(hid) >= 2 and xs:
            pick = (k, c, xs[0])
            break
    assert pick, 'no CPU club with 2+ hidden real players and an XTRA one of them'
    k, c, ps = pick
    pk = T.key(xt(c, ps))
    pp = T.who(c)[pk]
    kb = next(i for i in range(2, len(T.recs)) if i != k and len(T.squad(T.recs[i])) < 30)
    assert T.note(pp, T.recs[kb], c) == 0 and T.pls()[pp][4] == T.recs[kb], 'SmWorld moving P away'
    nct = bytearray(1292)
    nct[:684] = T.get(k)                                        # (cseg_5DB56: the cached record, H3-file's SmWorld view)
    tw = T.tw(c)
    nct[0], nct[1] = tw & 0xFF, tw >> 8
    in16 = {T.key(nct[76 + 38 * s:114 + 38 * s]) for s in range(16) if nct[76 + 38 * s + 3]}
    fb = [r for r in (xt(c, s) for s in range(16, 30)) if r and T.key(r) not in in16]   # (xl_read: filtered, compacted)
    blk0 = b''.join(fb) + bytes(38 * (14 - len(fb)))
    bad = []
    ba, ca = h.put_str(blk0), h.put_str(bytes(nct))
    j0, d0 = T.cnt('xjob'), T.cnt('xdup')
    n = h.call(S['mkt_h3_xjob'], ba, ca, len(fb))               # (no job change in progress: untouched)
    if n != len(fb) or bytes(h.rd(ba, 38 * 14)) != blk0 or T.cnt('xjob') != j0:
        bad.append(f'outside a job change: n {n} (want {len(fb)}), block changed {bytes(h.rd(ba, 38 * 14)) != blk0}')
    h.call(S['mkt_job_begin'], T.pct, T.tw(T.old))
    wb = bytearray(T.get(0))
    wb[76:76 + 38 * 16] = T.ct()[76:76 + 38 * 16]
    h.uc.mem_write(T.addr[0], bytes(wb))                        # (cseg_5A6A1's write-back of the old club)
    n = h.call(S['mkt_h3_xjob'], ba, ca, len(fb))
    blk = [bytes(h.rd(ba + 38 * s, 38)) for s in range(14)]
    named = [T.key(r) for r in blk if r[3]]
    w = T.who(c)
    hid = [key for key in w if key is not None and key not in in16]
    if n != len(named) or any(r[3] for r in blk[n:]) or T.cnt('xjob') != j0 + 1:
        bad.append(f'mkt_h3_xjob n {n}, named {len(named)}, compacted {not any(r[3] for r in blk[n:])}, '
                   f'xjob +{T.cnt("xjob") - j0}')
    if pk in named:
        bad.append(f'P ({pp}, moved to {T.recs[kb]}) still in the new club\'s XTRA block at {16 + named.index(pk)}')
    if sorted(named) != sorted(hid) or len(set(named)) != len(named):
        bad.append(f'the block shows {len(named)} players, want the {len(hid)} hidden real ones of club {c} '
                   f'(extra {len(set(named) - set(hid))}, missing {len(set(hid) - set(named))})')
    if T.cnt('xdup') != d0:
        bad.append(f'xdup +{T.cnt("xdup") - d0}: hidden players dropped as already in careerTeam 0..15 (want 0)')
    if n and T.cnt('xjob') == j0 + 1:                           # (probe: careerTeam slot 0 = the block's first player)
        dct = bytearray(nct)
        dct[76:114] = blk[0]
        n2 = h.call(S['mkt_h3_xjob'], ba, h.put_str(bytes(dct)), n)
        if n2 != n - 1 or T.cnt('xdup') != d0 + 1:
            bad.append(f'xdup probe: a name in careerTeam 0..15 -> n {n2} (want {n - 1}), '
                       f'xdup +{T.cnt("xdup") - d0} (want 1)')
        n3 = h.call(S['mkt_h3_xjob'], ba, ca, n)                # (the block again, from the real careerTeam)
        if n3 != n or [bytes(h.rd(ba + 38 * s, 38)) for s in range(14)] != blk:
            bad.append(f'the block rewritten again: n {n3} (want {n}), same block '
                       f'{[bytes(h.rd(ba + 38 * s, 38)) for s in range(14)] == blk}')
    for s in range(min(n, 14)):
        nct[76 + 38 * (16 + s):114 + 38 * (16 + s)] = blk[s]    # (xtra_load: xblock -> careerTeam 16..)
    h.uc.mem_write(T.pnct, bytes(nct))
    h.uc.mem_write(S['mkt_sw_ct'], bytes(nct[:2]))
    r2 = h.call(S['mkt_job_end'], T.pnct)
    hp, P = T.hp(), T.pls()
    if r2 < 0 or T.human() != c + 1:
        bad.append(f'mkt_job_end {r2}, human {T.human()} (want {c + 1})')
    if any(hp[16 + s] == N or hp[16 + s] not in P or P[hp[16 + s]][4] != c for s in range(n)):
        bad.append(f'careerTeam 16..{15 + n}: hpid {[hex(hp[16 + s]) for s in range(n)]} not all players of club {c}')
    ct = bytes(h.rd(T.pnct, 1292))
    if P[pp][4] != T.recs[kb] or any(T.key(ct[76 + 38 * s:114 + 38 * s]) == pk for s in range(32) if ct[76 + 38 * s + 3]):
        bad.append(f'P exists twice: SmWorld club {P[pp][4]} (want {T.recs[kb]}), careerTeam shows him')
    return dict(c=c, ps=ps, pp=pp, n=n, file=len(fb), hid=len(hid)), bad


def test_mktbin_xjob():
    """MC 21/11 item 3, the job path (Regia 21/11): at a job change xtra_load's XTRA block (xl_read: the XTRA file's
    block) is rewritten from SmWorld by mkt_h3_xjob (exe: mkt_xlr_s chained on xtra_load's `call xl_read`) - the new
    club's hidden real players, the names already in careerTeam 0..15 out, compacted; only between mkt_job_begin and
    mkt_job_end (a new career, or no job: untouched). Vector (_xjob_vec): a shipped XTRA player P of the new club moved away
    by SmWorld -> not loaded into careerTeam 16..; the block = the club's hidden real players, each slot's hpid a player of
    the club; P exists once; xdup (names dropped as already in careerTeam 0..15) stays 0, and a probe with the block's
    first player put in careerTeam slot 0 moves it by 1 (MC 21/11). Red twin -DMKT_RED_XJOB (xblock as xl_read leaves it: the state before) FAILs: P loaded,
    twice"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    f, bad = _xjob_vec(_Trade())
    assert not bad, ('the job change XTRA rewrite', f, bad)
    r, rbad = _xjob_vec(_Trade(red='-DMKT_RED_XJOB'))
    assert rbad, ('red twin -DMKT_RED_XJOB passes', r)
    return True, (f'job at club {f["c"]}: its XTRA player {f["pp"]} (file slot {f["ps"]}) moved away -> careerTeam 16.. '
                  f'gets the {f["n"]} hidden real players (file block {f["file"]}), not him, hpid all resolved; outside '
                  f'a job untouched; red twin (-DMKT_RED_XJOB) FAILs: ' + ' | '.join(rbad))


def _w66(ct, blk, n):
    """xtra_wage's rule on careerTeam ct: {slot: paid as an extra (66%)} - its 22-B name (+3; byte 25 = looks + the 4.3 age) among the first n entries of
    the block blk (38-B records, compared one by one as xtra_wage's loop over xcount)"""
    names = [bytes(blk[38 * i + 3:38 * i + 25]) for i in range(n)]
    return {s: bytes(ct[76 + 38 * s + 3:76 + 38 * s + 25]) in names for s in range(32) if ct[76 + 38 * s + 3]}


def _xwage_vec(T, red_hx=False):
    """MC 22/11 (the extras' wage after a reload): after _xjob_vec's job at club c, xtra_wage's block = the job's (xtra_load:
    careerTeam 16..); after a save + load of the career its cache is gone (mkt_loaded) and xtra_read re-reads the XTRA file
    -> [mkt_h3_xwage]: the 66% slots must be the job's. Then (stale bits) the human sells a flagged extra Y to club d and
    takes the job at d: after a save + load the 66% slots are the job-at-d block's (Y, now at d among its 16, is not an
    extra). Then (two careers, one exe) a new career B at the first club, saved, and the two loaded in turn: A's rebuild
    every time, B untouched. red_hx: the image has no bit clears (MKT_RED_HXCLR). Returns (facts, failed)"""
    h, S, N = T.h, T.S, T.NONE
    f, bad = _xjob_vec(T)
    if bad:
        return f, ['the job: ' + ' | '.join(bad)]
    c, n = f['c'], f['n']
    xt = lambda c, s: T.ref(T.word[c][0] << 16 | T.word[c][1] << 5 | s)
    flag = lambda: {p for p, v in T.pls().items() if v[7] & 0x80}
    car = bytes((i * 71 + 3) & 0xFF for i in range(163689))

    def raw(cl):                                                # (xtra_read: the XTRA file's block of club cl)
        fb = [r for r in (xt(cl, s) for s in range(16, 30)) if r]
        return b''.join(fb) + bytes(38 * (14 - len(fb))), len(fb)

    def reload(name, ctb, save=True):                           # (SaveCareerFile + NAME.MKT, then a load of it)
        h.uc.mem_write(T.pnct, bytes(ctb))
        if save:
            h.dos_files[name.decode()] = car
            if h.call(S['mkt_save_car'], h.put_str(name)) != 0:
                return 'save'
        r = h.call(S['mkt_load_car'], h.put_str(name), 5, T.pnct)
        T.x = h.u32(S['mkt_ctx'])
        return None if r == 0 and T.x else f'load {r}'

    def after(name, ctb, cl, save=True):                        # (the load, then xtra_wage's miss on club cl)
        e = reload(name, ctb, save)
        if e:
            return None, e
        rb, rn = raw(cl)
        ba = h.put_str(rb)
        w0 = T.cnt('xwage')
        m = h.call(S['mkt_h3_xwage'], ba, T.pnct, rn)
        return (bytes(h.rd(ba, 38 * 14)), m, T.cnt('xwage') - w0), None

    ct = bytes(h.rd(T.pnct, 1292))
    job = _w66(ct, ct[76 + 38 * 16:], n)
    hp = T.hp()
    ext = {hp[16 + s] for s in range(n)}
    if flag() != ext:
        bad.append(f'the bit after the job: {len(flag())} flagged, want the {n} extras (extra {len(flag() - ext)}, '
                   f'missing {len(ext - flag())})')
    res, e = after(b'WA.CAR', ct, c)
    if e:
        return f, bad + [e]
    blk, m, dw = res
    if _w66(ct, blk, m) != job or dw != 1:
        d = [s for s in job if _w66(ct, blk, m)[s] != job[s]]
        bad.append(f'after save + load: the 66% slots differ from the job\'s at {d} (rebuilt {m}, xwage +{dw})')
    if flag() != ext:
        bad.append(f'the bit after the load: {len(flag())} flagged, want the {n} extras')
    # stale bits: sell a flagged extra Y to club d, then the job at d
    h.uc.mem_write(T.pct, ct)
    ys = next(s for s in range(16, 16 + n) if hp[s] != N)
    yp = hp[ys]
    k = next(i for i, x in enumerate(T.recs) if x == c)
    kd = next(i for i in range(2, len(T.recs)) if i != k and T.recs[i] != c and len(T.squad(T.recs[i])) < 30)
    d = T.recs[kd]
    T.sale(ys, kd)
    if T.pls()[yp][4] != d:
        return f, bad + [f'the sale: Y {yp} at club {T.pls()[yp][4]}, want {d}']
    if (yp in flag()) != red_hx:
        bad.append(f'the sale: Y {yp} still flagged as an extra')
    h.call(S['mkt_job_begin'], T.pct, T.tw(c))
    wb = bytearray(T.get(k))
    wb[76:76 + 38 * 16] = T.ct()[76:76 + 38 * 16]
    h.uc.mem_write(T.addr[k], bytes(wb))
    nct = bytearray(1292)
    nct[:684] = T.get(kd)
    tw = T.tw(d)
    nct[0], nct[1] = tw & 0xFF, tw >> 8
    in16 = {bytes(nct[76 + 38 * s + 3:76 + 38 * s + 25]) for s in range(16) if nct[76 + 38 * s + 3]}
    yname = bytes(T.rec_of(yp)[3:25]) if T.rec_of(yp) else None
    rb, rn = raw(d)
    fb = [rb[38 * i:38 * i + 38] for i in range(rn) if bytes(rb[38 * i + 3:38 * i + 25]) not in in16]
    ba, ca = h.put_str(b''.join(fb) + bytes(38 * (14 - len(fb)))), h.put_str(bytes(nct))
    n2 = h.call(S['mkt_h3_xjob'], ba, ca, len(fb))
    for s in range(min(n2, 14)):
        nct[76 + 38 * (16 + s):114 + 38 * (16 + s)] = h.rd(ba + 38 * s, 38)
    h.uc.mem_write(T.pnct, bytes(nct))
    h.uc.mem_write(S['mkt_sw_ct'], bytes(nct[:2]))
    if h.call(S['mkt_job_end'], T.pnct) < 0 or T.human() != d + 1:
        return f, bad + [f'the job at d {d}: human {T.human()}']
    if yname not in in16:
        return f, bad + [f'the vector: Y {yp} is not among club {d}\'s 16 after the sale (pick another d)']
    jd = _w66(nct, nct[76 + 38 * 16:], n2)
    res, e = after(b'WD.CAR', nct, d)
    if e:
        return f, bad + [e]
    blk, m, dw = res
    if _w66(nct, blk, m) != jd:
        ys16 = next((s for s in range(16) if bytes(nct[76 + 38 * s + 3:76 + 38 * s + 25]) == yname), None)
        bad.append(f'job at d {d}, save + load: the 66% slots differ from the job\'s at '
                   f'{[s for s in jd if _w66(nct, blk, m)[s] != jd[s]]} (Y {yp} in slot {ys16}: 66% '
                   f'{_w66(nct, blk, m).get(ys16)})')
    # two careers in one exe: B (a new career at the first club, no job) saved; A and B loaded in turn
    ctd = bytes(nct)
    T.start()
    ctb = bytes(T.careerteam(T.old))
    if reload(b'WB.CAR', ctb):
        return f, bad + ['career B: save / load']
    for name, ctx, cl, want in ((b'WD.CAR', ctd, d, jd), (b'WB.CAR', ctb, T.old, None), (b'WD.CAR', ctd, d, jd)):
        res, e = after(name, ctx, cl, False)
        if e:
            return f, bad + [f'{name}: {e}']
        blk, m, dw = res
        rb, rn = raw(cl)
        if want is None and (blk != rb or m != rn or dw):
            bad.append(f'career B ({name.decode()}): the file\'s block not kept (rebuilt {m}, xwage +{dw})')
        if want is not None and _w66(ctx, blk, m) != want:
            bad.append(f'career A ({name.decode()}) after B: the 66% slots differ from its job\'s')
    return dict(f, d=d, y=yp, n2=n2, flagged=len(ext)), bad


def _jobrc_vec(T, red=None):
    """MC 22/11 (the header is the contract: MktCtx.jobrc = the last job change error, MKT_E_*, 0 none): a job change
    old -> new that succeeds leaves jobrc 0 (the reconciliation's match count is mkt_job_begin's return, never jobrc);
    a fresh _Trade with the arena's free tail used up (a.used = a.size & ~15) -> mkt_job_begin's reconciliation fails with
    MKT_E_ROOM and jobrc holds that code. Returns (facts, failed)"""
    import mkthook
    MKT_E_ROOM = -5                                             # (mkthook.h's enum)
    T.start()
    (r1, r2), _ = T.job()
    f = {'r1': r1, 'r2': r2, 'ok_rc': T.cnt('jobrc')}
    bad = []
    if r1 < 0 or r2 < 0 or f['ok_rc'] != 0:
        bad.append(f'a successful job change (begin {r1}, end {r2}) leaves jobrc {f["ok_rc"]} (want 0)')
    U = _Trade(red=red) if red else _Trade()
    U.start()
    aa = U.x + mkthook.ctx_off('a')['a']
    size = struct.unpack('<I', U.h.rd(aa + 4, 4))[0]
    U.h.uc.mem_write(aa + 8, struct.pack('<I', size & ~15))     # (a.used = a.size rounded down to 16 - mkt_hmatch's own
                                                                #  rounding up of a.size itself would wrap: < 16 B left)
    rf = U.h.call(U.S['mkt_job_begin'], U.pct, U.tw(U.old))
    rf = rf - (1 << 32) if rf >= 1 << 31 else rf
    f.update(fail_r=rf, fail_rc=U.cnt('jobrc'))
    if rf != MKT_E_ROOM or f['fail_rc'] != MKT_E_ROOM:
        bad.append(f'the forced failure: mkt_job_begin {rf}, jobrc {f["fail_rc"]} (want {MKT_E_ROOM} both)')
    return f, bad


def test_mktbin_jobrc():
    """MC 22/11 jobrc (mkt_job_begin stored mkt_hmatch's MATCH COUNT, 25 in the DOSBox job gate, where mkthook.h says
    "the last job change error, MKT_E_*; 0 none"): fixed in the code. Vector (_jobrc_vec): a successful job change ->
    jobrc 0; the arena's free tail used up -> MKT_E_ROOM in both the return and jobrc. Red twin -DMKT_RED_JOBRC (the
    count stored as before) FAILs on the successful job"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    f, bad = _jobrc_vec(_Trade())
    assert not bad, ('jobrc', f, bad)
    r, rbad = _jobrc_vec(_Trade(red='-DMKT_RED_JOBRC'), '-DMKT_RED_JOBRC')
    assert rbad, ('red twin -DMKT_RED_JOBRC passes', r)
    return True, (f'job change begin {f["r1"]} (the match count) / end {f["r2"]}: jobrc {f["ok_rc"]}; forced failure '
                  f'{f["fail_r"]} = jobrc {f["fail_rc"]}; red twin FAILs: ' + ' | '.join(rbad))



def _asize_vec(U):
    """MC 22/11 (the free tail's wrap): mkt_start rounds the arena's size down to 16, so a free tail's start
    (used + 15) & ~15 never passes size and the free checks (mkt_hmatch's scratch, the sweep, mkt_tail) never wrap.
    Vector: a fresh _Trade (the arena as mkt_start made it: SM_MEM_BUDGET - at, at data-dependent), a.used = a.size
    (full, legal) -> mkt_job_begin's reconciliation must find no room (MKT_E_ROOM). Returns (facts, failed)"""
    import mkthook
    MKT_E_ROOM = -5
    U.start()
    aa = U.x + mkthook.ctx_off('a')['a']
    size = struct.unpack('<I', U.h.rd(aa + 4, 4))[0]
    f, bad = {'size': size, 'mod16': size % 16}, []
    if size % 16:
        bad.append(f'the arena\'s size {size} is not a multiple of 16 ({size % 16} over)')
    U.h.uc.mem_write(aa + 8, struct.pack('<I', size))                # (a.used = a.size: no byte free)
    try:
        r = U.h.call(U.S['mkt_job_begin'], U.pct, U.tw(U.old))
        r = r - (1 << 32) if r >= 1 << 31 else r
    except Exception as ex:                                         # (the red twin may write past the block)
        r = f'fault {type(ex).__name__}'
    f['r'] = r
    if r != MKT_E_ROOM:
        bad.append(f'a full arena (used = size {size}): mkt_job_begin {r} (want {MKT_E_ROOM})')
    return f, bad


def test_mktbin_asize():
    """MC 22/11 (latent: a.size - ((used + 15) & ~15) unsigned wraps to a huge free count when the rounded used passes a
    size that is not a multiple of 16): mkt_start rounds a.size down to 16 at the arena's setup, the one cause; the
    three free checks stay as they are. Vector (_asize_vec): the arena's size % 16 == 0 and a full arena -> MKT_E_ROOM.
    Red twin -DMKT_RED_ASIZE (no rounding: the size as SM_MEM_BUDGET - at gives it) FAILs - provided that size is not
    a multiple of 16 with this data (checked: else the vector is lost and the test says so)"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    f, bad = _asize_vec(_Trade())
    assert not bad, ('arena size', f, bad)
    r, rbad = _asize_vec(_Trade(red='-DMKT_RED_ASIZE'))
    assert r['mod16'], ('vector lost: the unrounded arena size is a multiple of 16 with this data', r)
    assert rbad, ('red twin -DMKT_RED_ASIZE passes', r)
    return True, (f'arena size {f["size"]} (% 16 = 0), full -> {f["r"]}; red twin (size {r["size"]}, % 16 = '
                  f'{r["mod16"]}) FAILs: ' + ' | '.join(rbad))

def test_mktbin_xwage():
    """MC 22/11 (the extras' wage after a .CAR reload): mkt_job_end flags the job's extras (careerTeam 16..: SmPlayer.flags
    SM_F_HOST, NAME.MKT keeps it); xtra_wage's re-read from the XTRA file (exe: mkt_xwr_s on its `call xtra_read`) ->
    mkt_h3_xwage rebuilds the block from the human club's flagged players. Vector (_xwage_vec): the job at c, save +
    load -> the 66% slots = the job's; Y (a flagged extra) sold to club d, job at d, save + load -> = the job-at-d
    block's (Y among d's 16: 100%); a new career B saved, A and B loaded in turn -> A's rebuild each time, B the file's
    block. Red twins: -DMKT_RED_XWAGE (3fa0132: no rebuild, the file's block) FAILs; -DMKT_RED_HXCLR (no bit clears)
    FAILs on Y"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    f, bad = _xwage_vec(_Trade())
    assert not bad, ('the extras\' wage after a reload', f, bad)
    r, rbad = _xwage_vec(_Trade(red='-DMKT_RED_XWAGE'))
    assert rbad, ('red twin -DMKT_RED_XWAGE passes', r)
    q, qbad = _xwage_vec(_Trade(red='-DMKT_RED_HXCLR'), red_hx=True)
    assert qbad, ('red twin -DMKT_RED_HXCLR passes', q)
    return True, (f'job at club {f["c"]}: {f["flagged"]} extras flagged, after save + load the 66% slots = the job\'s; '
                  f'extra {f["y"]} sold to club {f["d"]}, job there ({f["n2"]} extras): the same after save + load, him '
                  f'100%; careers A / B in turn independent. Red -DMKT_RED_XWAGE: ' + ' | '.join(rbad) +
                  '; red -DMKT_RED_HXCLR: ' + ' | '.join(qbad))


def test_mktbin_xtra():
    """MC 21/11 item 3 (a player existing twice is a visible bug): mkt_h3_xtra rewrites an XTRA block cache entry
    (xtra.py's xcache; the exe calls it from xt_block on an entry with valid 1 - a miss, or a sweep's mark) from SmWorld:
    the club's hidden real players (mkt_h3_team's frame) in arrival order, skills by q, the rest blanked. Vector
    (_xtra_vec): a shipped XTRA player P moved away by SmWorld -> the block no longer shows him and shows exactly the
    club's hidden real players; buying the XTRA slot that showed P (or the first named) resolves (hbuy +1, hpid = his pid,
    his club the human's, hmiss +0); P exists once (SmWorld at his new club, not in careerTeam). Red twin -DMKT_RED_XTRA
    (the block left as the XTRA file has it: the state before item 3) FAILs: P shown, his buy unresolved (hmiss), P twice"""
    if not _have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    f, bad = _xtra_vec(_Trade())
    assert not bad, ('the XTRA rewrite', f, bad)
    r, rbad = _xtra_vec(_Trade(red='-DMKT_RED_XTRA'))
    assert rbad, ('red twin -DMKT_RED_XTRA passes', r)
    return True, (f'club {f["c"]}: XTRA player {f["pp"]} (slot {f["ps"]}) moved away -> the block shows the {f["named"]} '
                  f'hidden real players, not him; XTRA slot {f["xs"]} bought: {f["pq"]} resolved and noted, once; '
                  f'red twin (-DMKT_RED_XTRA) FAILs: ' + ' | '.join(rbad))
