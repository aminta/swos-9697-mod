"""MARKET.BIN: the CPU market (the engine's market/) as one blob the exe loads at career load (MC 13/11, option B;
internal/handoff/mercato-integration.md section 1b).

    python3 tools/cpumarket/mkmarketbin.py SCE_DIR OUT.BIN        # runs `make market-blob` in SCE_DIR first
    python3 tools/cpumarket/mkmarketbin.py --objs a.o b.o ... OUT.BIN

The engine's i486 objects (a section per function / item) are linked by ld.lld at 0 (sm_abi's entry table first,
--gc-sections from it: only what the table reaches), with --emit-relocs. The file:

    0  'SMKT'
    4  u16 format (FMT), u16 SM_ABI_VERSION (read from the table itself)
    8  u32 image bytes (code + read-only data + data; the table at 0)
    12 u32 .bss bytes (zeroed by the loader after the image)
    16 u32 FNV-1a of everything after the header (image + relocation table)
    20 u32 relocations
    24 u32 0, u32 0
    32 the image, then the relocations: u32 image offsets, ascending, of the dwords the loader adds its base to

Only R_386_32 sites into the image become relocations; R_386_PC32 / PLT32 inside the image are position-free and
left as linked. Any other relocation type, an R_386_32 to an absolute or undefined symbol, a symbol from outside
the objects (ld.lld fails) or an image + .bss over SM_BLOB_MAX refuse the build. Same objects = the same bytes
(test_mkmarketbin.py). OUT.syms.json (next to it): {"symbols": {name: offset}, "abi": version, ...} for the
harness and the host test."""
import json
import os
import struct
import subprocess
import sys
import tempfile

FMT = 1
MAGIC = b'SMKT'
HEADER = 32


def _blob_max():
    """SM_BLOB_MAX from the vendored swosmarket.h (tools/swce_market): the cap the exe's loader (mkthook.c) enforces,
    one home (loans 2b, MC 24/11 (a): the engine's 62 KB comes with the header's vendoring, never typed here)."""
    import re
    h = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'swce_market', 'swosmarket.h')
    m = re.search(r'^#define\s+SM_BLOB_MAX\s+\(\s*(\d+)u\s*\*\s*1024u\s*\)', open(h).read(), re.M)
    if not m:
        raise SystemExit(f'mkmarketbin: no SM_BLOB_MAX (N u * 1024u) in {h}')
    return int(m.group(1)) * 1024


BLOB_MAX = _blob_max()          # swosmarket.h SM_BLOB_MAX (the vendored header: 62 KB at ABI 11)
ABI_AT = 0                      # the entry table: the image's first bytes

SCRIPT = """
SECTIONS {
  . = 0;
  .smabi : { KEEP(*(.smabi)) }
  .text : { *(.text .text.*) }
  .rodata : { *(.rodata .rodata.*) }
  .data : { *(.data .data.*) }
  .bss (NOLOAD) : { *(.bss .bss.*) *(COMMON) }
  /DISCARD/ : { *(.comment) *(.note*) *(.llvm_addrsig) *(.eh_frame*) }
}
"""

R_386_32, R_386_PC32, R_386_PLT32 = 1, 2, 4


def fnv1a(b, h=0x811C9DC5):
    for c in b:
        h = ((h ^ c) * 0x01000193) & 0xFFFFFFFF
    return h


def _secs(o):
    assert o[:4] == b'\x7fELF' and o[4] == 1 and o[5] == 1, 'not ELF32 LSB'
    shoff, = struct.unpack_from('<I', o, 32)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', o, 46)
    secs = [dict(zip(('name', 'type', 'flags', 'addr', 'offset', 'size', 'link', 'info', 'align', 'entsize'),
                     struct.unpack_from('<10I', o, shoff + i * shentsize))) for i in range(shnum)]
    st = secs[shstrndx]
    for s in secs:
        a = st['offset'] + s['name']
        s['name'] = o[a:o.index(b'\0', a)].decode()
    return secs


def _symbols(o, secs):
    symtab = next(s for s in secs if s['type'] == 2)
    strtab = secs[symtab['link']]
    out = []
    for k in range(symtab['size'] // 16):
        name, value, size, info, other, shndx = struct.unpack_from('<IIIBBH', o, symtab['offset'] + 16 * k)
        a = strtab['offset'] + name
        out.append(dict(name=o[a:o.index(b'\0', a)].decode(), value=value, size=size, bind=info >> 4,
                        type=info & 15, shndx=shndx))
    return out


def link(objs):
    """the linked ELF's bytes (ld.lld, SCRIPT, --gc-sections, --emit-relocs)"""
    with tempfile.TemporaryDirectory() as t:
        lds, out = os.path.join(t, 'blob.ld'), os.path.join(t, 'blob.elf')
        open(lds, 'w').write(SCRIPT)
        r = subprocess.run(['ld.lld', '-m', 'elf_i386', '-static', '-nostdlib', '--no-undefined', '-T', lds,
                            '--gc-sections', '-e', 'sm_abi', '--emit-relocs', '--build-id=none', '-o', out, *objs],
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('mkmarketbin: ld.lld failed:\n' + r.stderr)
        return open(out, 'rb').read()


def build(elf):
    """(MARKET.BIN bytes, syms dict) from the linked ELF"""
    secs = _secs(elf)
    assert struct.unpack_from('<H', elf, 16)[0] == 2, 'not a linked ELF (ET_EXEC)'
    syms = _symbols(elf, secs)
    alloc = [s for s in secs if s['flags'] & 2 and s['size']]
    prog = [s for s in alloc if s['type'] != 8]
    bss = [s for s in alloc if s['type'] == 8]
    assert prog and prog[0]['name'] == '.smabi' and prog[0]['addr'] == ABI_AT, 'the entry table is not first'
    img_end = max(s['addr'] + s['size'] for s in prog)
    for s in bss:
        assert s['addr'] >= img_end, ('.bss inside the image', s['name'])
    bss_end = max([s['addr'] + s['size'] for s in bss] or [img_end])
    image = bytearray(img_end)
    for s in prog:
        image[s['addr']:s['addr'] + s['size']] = elf[s['offset']:s['offset'] + s['size']]
    by_index = {i: s for i, s in enumerate(secs)}
    rel = []
    for s in secs:
        if s['type'] == 4:
            raise SystemExit(f'mkmarketbin: RELA section {s["name"]}: refused')
        if s['type'] != 9:
            continue
        tgt = by_index[s['info']]
        if not (tgt['flags'] & 2):
            continue                                    # (relocations of debug / non-allocated sections)
        for k in range(s['size'] // 8):
            off, info = struct.unpack_from('<II', elf, s['offset'] + 8 * k)
            typ, sym = info & 0xFF, syms[info >> 8]
            if typ in (R_386_PC32, R_386_PLT32):
                if sym['shndx'] == 0 and sym['name']:
                    raise SystemExit(f'mkmarketbin: a call out of the blob ({sym["name"]}): refused')
                continue                                # (position-free inside the image)
            if typ != R_386_32:
                raise SystemExit(f'mkmarketbin: relocation type {typ} at {tgt["name"]}+{off:#x}: refused')
            if sym['shndx'] in (0, 0xFFF1):
                raise SystemExit(f'mkmarketbin: R_386_32 to an absolute / undefined symbol {sym["name"]!r}: refused')
            site = off                                  # (ET_EXEC: r_offset is the address)
            assert tgt['addr'] <= site <= tgt['addr'] + tgt['size'] - 4, ('relocation outside its section', hex(site))
            val, = struct.unpack_from('<I', image, site)
            assert val < bss_end, ('R_386_32 value outside the blob', hex(site), hex(val))
            rel.append(site)
    rel = sorted(set(rel))
    nbss = bss_end - img_end
    if img_end + nbss > BLOB_MAX:
        raise SystemExit(f'mkmarketbin: image {img_end} + .bss {nbss} B > SM_BLOB_MAX {BLOB_MAX}')
    abi, size = struct.unpack_from('<II', image, ABI_AT)
    body = bytes(image) + b''.join(struct.pack('<I', r) for r in rel)
    head = MAGIC + struct.pack('<HHIIIIII', FMT, abi, img_end, nbss, fnv1a(body), len(rel), 0, 0)
    assert len(head) == HEADER
    names = {s['name']: s['value'] for s in syms
             if s['bind'] == 1 and s['shndx'] not in (0, 0xFFF1) and s['name']}
    return head + body, dict(format=FMT, abi=abi, abi_size=size, image=img_end, bss=nbss, relocations=len(rel),
                             fnv=f'{fnv1a(body):08x}', symbols=dict(sorted(names.items())))


def objects(sce):
    r = subprocess.run(['make', '-s', '-C', sce, 'market-blob'], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('mkmarketbin: make market-blob failed:\n' + r.stdout + r.stderr)
    return [os.path.join(sce, l.strip()) for l in open(os.path.join(sce, 'build/market_blob/objects.txt')) if l.strip()]


def write(objs, out):
    data, info = build(link(objs))
    open(out, 'wb').write(data)
    json.dump(info, open(os.path.splitext(out)[0] + '.syms.json', 'w'), indent=1)
    return data, info


def main(argv):
    if len(argv) >= 3 and argv[0] == '--objs':
        objs, out = argv[1:-1], argv[-1]
    elif len(argv) == 2:
        objs, out = objects(argv[0]), argv[1]
    else:
        raise SystemExit(__doc__)
    data, info = write(objs, out)
    print(f'{out}: {len(data)} B, ABI {info["abi"]}, image {info["image"]} B + .bss {info["bss"]} B, '
          f'{info["relocations"]} relocations, FNV {info["fnv"]} ({BLOB_MAX - info["image"] - info["bss"]} B left to '
          f'SM_BLOB_MAX)')


if __name__ == '__main__':
    main(sys.argv[1:])
