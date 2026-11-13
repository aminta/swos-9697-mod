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
    assert a[:4] == b'SMKT' and ia['abi'] == 1 and ia['image'] + ia['bss'] <= mkmarketbin.BLOB_MAX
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
    case('another ABI version', good[:6] + struct.pack('<H', 2) + good[8:], 'MKT_E_ABI')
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
    struct.pack_into('<I', b, 32, 2)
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
