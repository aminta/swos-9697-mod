#!/usr/bin/env python3
"""KC50 K1: the kit-colour catalogue from sourced club colours (sources.csv, Panchina; hand-made samples for tooling).

Input rows: world, file, ordinal, club, role, hex, source_url, source_kind, note.
- Centres come only from OFFICIAL source kinds (brand_guide, club_site, kit_maker, federation), never from
  wikipedia_infobox (derived: clash checks and coverage only). 'sample' rows count only with --sample (tooling).
- Codes 0..10 (and pink 11 with --pink) are fixed: a colour within the merge radius of one of them IS that code.
- The rest is clustered (leader clustering by weight, weighted 6-bit centres, two passes); the top --n clusters
  become new codes 12.., the others map to their nearest kept code (listed).
- family = the nearest fixed code 0..10 (what a G1 save writes, k0.md §11).
- Display order: by family, then light to dark.

  kccat.py CSV [CSV ...] [--sample] [--n 38] [--merge T2] [--out report.md]
"""
import argparse, csv, os, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from kccal import NAMES, RGB6, redmean2  # noqa: E402

OFFICIAL = {'brand_guide', 'club_site', 'kit_maker', 'federation'}
DERIVED = {'wikipedia_infobox'}
ROLES = {'shirt', 'stripes', 'second', 'third', 'shorts', 'socks'}
T2_SHIRTS = 67009                 # k1-calibration.md
PINK6 = (63, 28, 50)              # 43-pink's entry (provisional until 43-pink merges)


def to6(h):
    v = int(h, 16)
    return tuple(round(((v >> s) & 0xFF) * 63 / 255) for s in (16, 8, 0))


def read(paths, sample):
    """-> (centre rows, derived rows, refused rows) as (club, role, rgb6, kind)."""
    cen, der, bad = [], [], []
    for p in paths:
        for r in csv.DictReader(open(p, newline='')):
            kind, role, h = r['source_kind'].strip(), r['role'].strip(), r['hex'].strip().lstrip('#')
            row = (r['club'].strip(), role, None, kind)
            if role not in ROLES or len(h) != 6 or any(c not in '0123456789abcdefABCDEF' for c in h):
                bad.append(row + ('role / hex',))
                continue
            row = (row[0], role, to6(h), kind)
            if kind in OFFICIAL or (sample and kind == 'sample'):
                if kind in OFFICIAL and not r['source_url'].strip():
                    bad.append(row + ('official kind without source_url',))
                    continue
                cen.append(row)
            elif kind in DERIVED:
                der.append(row)
            else:
                bad.append(row + (f'source_kind {kind!r}',))
    return cen, der, bad


def nearest(c, centres):
    return min(range(len(centres)), key=lambda i: (redmean2(c, centres[i]), i))


def cluster(cols, fixed, merge, n):
    """cols = [rgb6] (one per club colour). -> (absorbed {fixed code: count}, kept [(centre, weight, members)],
    dropped [(centre, weight, members, nearest code)])."""
    absorbed, rest = {}, []
    for c in cols:
        i = nearest(c, fixed)
        if redmean2(c, fixed[i]) < merge:
            absorbed[i] = absorbed.get(i, 0) + 1
        else:
            rest.append(c)
    weight = {}
    for c in rest:
        weight[c] = weight.get(c, 0) + 1
    order = sorted(weight, key=lambda c: (-weight[c], c))
    seeds = []
    for _ in range(2):                                  # pass 1: leaders; pass 2: re-assign to the weighted centres
        groups = [[s, []] for s in seeds]
        for c in order:
            near = [g for g in groups if redmean2(c, g[0]) < merge]
            if near:
                min(near, key=lambda g: (redmean2(c, g[0]), g[0]))[1].append(c)
            else:
                groups.append([c, [c]])
        groups = [g for g in groups if g[1]]
        seeds = []
        for g in groups:
            w = sum(weight[m] for m in g[1])
            seeds.append(tuple(round(sum(m[k] * weight[m] for m in g[1]) / w) for k in range(3)))
    out = sorted(((seeds[i], sum(weight[m] for m in g[1]), g[1]) for i, g in enumerate(groups)),
                 key=lambda r: (-r[1], r[0]))
    kept, dropped = out[:n], out[n:]
    allc = list(fixed) + [k[0] for k in kept]
    dropped = [d + (nearest(d[0], allc),) for d in dropped]
    return absorbed, kept, dropped


def family(c):
    """The fixed code 0..10 a G1 save writes for c: by hue, not by plain distance (plain redmean sends navy to
    purple and dark green to black). Greys by lightness; chromatic colours by the nearest chromatic code with both
    sides scaled to a max channel of 63; then red / maroon by darkness and light blue / blue by the green channel."""
    hi, lo = max(c), min(c)
    if hi - lo < 10:
        return 2 if hi < 20 else 1 if lo > 52 else 0
    up = lambda x: tuple(round(v * 63 / max(max(x), 1)) for v in x)
    chroma = [3, 4, 5, 6, 7, 8, 9, 10]
    f = min(chroma, key=lambda i: (redmean2(up(c), up(RGB6[i])), i))
    if f in (4, 6):
        f = 6 if hi < 45 else 4
    if f in (5, 7):
        f = 7 if c[1] >= 30 else 5               # sky blues (Napoli) keep light blue, navies blue
    return f


def lum(c):
    return 3 * c[0] + 6 * c[1] + c[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv', nargs='+')
    ap.add_argument('--sample', action='store_true', help="count source_kind 'sample' rows as centres (tooling)")
    ap.add_argument('--pink', action='store_true', help='code 11 = pink is fixed (after 43-pink merges)')
    ap.add_argument('--n', type=int, default=38)
    ap.add_argument('--merge', type=int, default=T2_SHIRTS // 4, help='T^2 merge radius (default T_shirts / 2)')
    ap.add_argument('--out')
    a = ap.parse_args()
    fixed = list(RGB6) + ([PINK6] if a.pink else [])
    names = list(NAMES) + (['pink'] if a.pink else [])
    cen, der, bad = read(a.csv, a.sample)
    absorbed, kept, dropped = cluster([r[2] for r in cen], fixed, a.merge, a.n)
    first = len(fixed) + (0 if a.pink else 1)          # codes 12.. (11 is pink's even before it merges)
    cat = []
    for c, w, m in kept:
        fam = family(c)
        cat.append((fam, -lum(c), c, w, len(m)))
    cat.sort()
    L = [f'# KC50 K1 catalogue (kccat.py; {", ".join(os.path.basename(p) for p in a.csv)})', '',
         f'- rows: {len(cen)} centre rows ({"official + sample" if a.sample else "official"}), {len(der)} derived '
         f'(clash checks only), {len(bad)} refused',
         f'- merge radius T^2 = {a.merge}; fixed codes 0..{len(fixed) - 1}; new codes {first}..{first + len(cat) - 1} '
         f'(cap --n {a.n})', '',
         '## Absorbed by a fixed code', '', '| code | colour | club colours |', '|---|---|---|']
    L += [f'| {i} | {names[i]} | {absorbed[i]} |' for i in sorted(absorbed)]
    L += ['', '## New codes (display order: family, then light to dark)', '',
          '| code | RGB6 | hex | family | club colours | shades merged |', '|---|---|---|---|---|---|']
    for k, (fam, _, c, w, nm) in enumerate(cat):
        hx = ''.join(f'{x * 255 // 63:02X}' for x in c)
        L.append(f'| {first + k} | {c} | {hx} | {fam} {NAMES[fam]} | {w} | {nm} |')
    if dropped:
        L += ['', '## Over the cap: mapped to the nearest kept code', '', '| RGB6 | club colours | -> code |',
              '|---|---|---|']
        L += [f'| {c} | {w} | {i if i < len(fixed) else first + i - len(fixed)} |' for c, w, _, i in dropped]
    if bad:
        L += ['', '## Refused rows', '', '| club | role | kind | why |', '|---|---|---|---|']
        L += [f'| {r[0]} | {r[1]} | {r[3]} | {r[4]} |' for r in bad]
    L += ['', '- TODO (K1): pitch-green margin (needs the pitch entries 0/7/8/9 RGBs), KCOL.DAT format.']
    out = '\n'.join(L) + '\n'
    if a.out:
        open(a.out, 'w').write(out)
    print(out)


if __name__ == '__main__':
    main()
