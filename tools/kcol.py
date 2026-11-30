#!/usr/bin/env python3
"""KC50: KCOL.DAT, the new kit colours' table (DATA file, shipped by the patcher; kitcolours50-k0.md §8 / §11.1).

The exe's codes 0..10 are the game's, 11 = pink (43-pink); KCOL.DAT gives the codes from FIRST (12) on: per code its
family (the fixed code 0..10 a G1 save writes for it, kitcolours50-k0.md §11.1) and its VGA RGB (6 bits each), plus
the editors' display order over EVERY code (fixed and new: by family, the fixed code first, then light to dark).

File (little-endian), 16-B header then the body:
  +0 'KCOL'   +4 u16 format 1   +6 u16 n (new codes)   +8 u8 first (12)   +9 u8 nord (= first + n: every code)
  +10 u16 0   +12 u32 FNV-1a of the body
  body: n x (family, r, g, b)   then nord x code (the display order: a permutation of 0 .. first + n - 1)
Refusals: codes OK .. E_ORDER below, checked in this order (the exe's loader the same); a refused file = no new
codes in the exe (the patcher ships KCOL.DAT together with the team files that use its codes).

  kcol.py write OUT --from-csv CSV [CSV ...] [--sample] [--pink] [--n 38]    (kccat's catalogue -> KCOL.DAT)
  kcol.py show FILE
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

MAGIC = b'KCOL'
FORMAT = 1
FIRST = 12                       # 0..10 the game's, 11 pink
CAP = 50                         # the 50 kit colours: codes 0..49
HDR = 16
OK, E_SHORT, E_MAGIC, E_FORMAT, E_FIRST, E_CAP, E_LEN, E_HASH, E_FAMILY, E_RGB, E_ORDER = range(11)
CODES = {OK: 'ok', E_SHORT: 'short', E_MAGIC: 'magic', E_FORMAT: 'format', E_FIRST: 'first code / pad', E_CAP: 'cap',
         E_LEN: 'length', E_HASH: 'hash', E_FAMILY: 'family > 10', E_RGB: 'rgb > 63', E_ORDER: 'order'}


def fnv(b, h=0x811C9DC5):
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
    return h


def pack(codes, order):
    """codes = [(family, (r, g, b))] for FIRST, FIRST + 1, ...; order = every code 0 .. FIRST + n - 1 once."""
    body = b''.join(bytes((f,) + tuple(c)) for f, c in codes) + bytes(order)
    return MAGIC + struct.pack('<HHBBHI', FORMAT, len(codes), FIRST, len(order), 0, fnv(body)) + body


def read(d):
    """-> (code, (codes, order)): the first refusal in the loader's order, never a partial table."""
    if len(d) < HDR:
        return E_SHORT, None
    if d[:4] != MAGIC:
        return E_MAGIC, None
    ver, n, first, nord, pad, h = struct.unpack_from('<HHBBHI', d, 4)
    if ver != FORMAT:
        return E_FORMAT, None
    if first != FIRST or pad:
        return E_FIRST, None
    if first + n > CAP or nord != first + n:
        return E_CAP, None
    if len(d) != HDR + 4 * n + nord:
        return E_LEN, None
    if fnv(d[HDR:]) != h:
        return E_HASH, None
    codes = []
    for k in range(n):
        f, r, g, b = d[HDR + 4 * k:HDR + 4 * k + 4]
        if f > 10:
            return E_FAMILY, None
        if max(r, g, b) > 63:
            return E_RGB, None
        codes.append((f, (r, g, b)))
    order = list(d[HDR + 4 * n:])
    if sorted(order) != list(range(nord)):
        return E_ORDER, None
    return OK, (codes, order)


def read_exe(d):
    """the exe's reader (kc50g1.c kcol_family, MC 28/11 trim) -> (code, families of codes FIRST ..) or (code, None):
    SHORT / MAGIC / FORMAT as read(); a count past CAP is E_LEN; then the hash; nothing else checked (header bytes
    8..11, RGB, order: kcol.write writes them valid, read() checks them build side); a family past 10 -> 0."""
    if len(d) < HDR:
        return E_SHORT, None
    if d[:4] != MAGIC:
        return E_MAGIC, None
    ver, n = struct.unpack_from('<HH', d, 4)
    if ver != FORMAT:
        return E_FORMAT, None
    if FIRST + n > CAP or len(d) != HDR + 5 * n + FIRST:
        return E_LEN, None
    if fnv(d[HDR:]) != struct.unpack_from('<I', d, 12)[0]:
        return E_HASH, None
    return OK, [f if f <= 10 else 0 for f in d[HDR:HDR + 4 * n:4]]


def from_catalogue(cat_rows, fixed_family):
    """kccat's kept clusters [(family, -lum, rgb6, ...)] in code order (FIRST ..) + the fixed codes' families
    [family of code 0 .. FIRST - 1] -> (codes, order): order by (family, fixed before new, light to dark)."""
    import kccat
    codes = [(r[0], r[2]) for r in cat_rows]
    keys = [(fixed_family[c], 0, 0, c) for c in range(FIRST)]
    keys += [(f, 1, -kccat.lum(rgb), FIRST + k) for k, (f, rgb) in enumerate(codes)]
    return codes, [k[3] for k in sorted(keys)]


def main():
    import argparse
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    w = sub.add_parser('write')
    w.add_argument('out')
    w.add_argument('--from-csv', nargs='+', required=True)
    w.add_argument('--sample', action='store_true')
    w.add_argument('--pink', action='store_true')
    w.add_argument('--n', type=int, default=38)
    s = sub.add_parser('show')
    s.add_argument('file')
    a = ap.parse_args()
    if a.cmd == 'show':
        rc, t = read(open(a.file, 'rb').read())
        print(f'{a.file}: {CODES[rc]}')
        if t:
            for k, (f, c) in enumerate(t[0]):
                print(f'  code {FIRST + k}: family {f}, rgb6 {c}')
            print('  order', t[1])
        return 0 if rc == OK else 1
    import kccat
    from kccal import RGB6
    fixed = list(RGB6) + [kccat.PINK6]
    cen, _, _ = kccat.read(a.from_csv, a.sample)
    _, kept, _ = kccat.cluster([r[2] for r in cen], fixed, kccat.T2_SHIRTS // 4, a.n)
    cat = sorted((kccat.family(c), -kccat.lum(c), c) for c, _, _ in kept)
    fam = list(range(11)) + [kccat.family(kccat.PINK6)]
    codes, order = from_catalogue(cat, fam)
    d = pack(codes, order)
    assert read(d)[0] == OK
    open(a.out, 'wb').write(d)
    print(f'{a.out}: {len(codes)} new codes ({FIRST}..{FIRST + len(codes) - 1}), {len(d)} B')
    return 0


if __name__ == '__main__':
    sys.exit(main())
