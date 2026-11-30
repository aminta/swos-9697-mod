#!/usr/bin/env python3
"""KC50 K1 (MC 23/11): the clash threshold T for kit colours by distance, calibrated on the game's own conflict tables.

Codes 0..10 keep the game's 11-row tables (kitsim variant 'C' + purple's row, tools/purple.py); a pair with a new
catalogue colour (code >= 12) clashes when redmean(a, b) < T. T is chosen so that the distance rule agrees with the
tables on the 55 original pairs, weighted by how often each pair of first-kit shirt colours meets in a league (every
pair of clubs in the same TEAM / TMW5 / XTW5 file of a release DATA dir). The pairs where the distance and the tables
disagree are listed: they keep the table (KC50 design note §3).

  kccal.py DATA_DIR [--out internal/kitcolours50/k1-calibration.md]
"""
import argparse, collections, itertools, os, struct, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import kitsim  # noqa: E402

NAMES = ['grey', 'white', 'black', 'orange', 'red', 'blue', 'maroon', 'light blue', 'green', 'yellow', 'purple']
# 6-bit VGA of the match palette entries (code -> entry 1, 2, 3, 6, 10..15; purple = purple.RGB), read from REL42rc6
RGB6 = [(38, 38, 38), (63, 63, 63), (0, 0, 0), (63, 25, 0), (63, 0, 0), (0, 0, 63), (25, 0, 8), (38, 38, 63),
        (0, 55, 0), (63, 63, 0), (24, 8, 34)]
MAROON, PURPLE = 6, 10


def tables():
    """The 11-row basic / shorts tables as the 4.3 exe has them (kitcolors variant C, then purple.py's rows)."""
    v = kitsim.variants()['C']
    out = []
    for rows in (list(v.basic), list(v.shorts)):
        rows[MAROON] |= 1 << PURPLE
        rows.append(1 << PURPLE | 1 << MAROON)
        out.append(rows)
    return out


def rgb8(c):
    return tuple(x * 255 // 63 for x in c)


def redmean2(a, b):
    """Squared 'redmean' distance on 8-bit RGB (integer-friendly: no sqrt, compare with T^2)."""
    (r1, g1, b1), (r2, g2, b2) = rgb8(a), rgb8(b)
    rm = (r1 + r2) // 2
    dr, dg, db = r1 - r2, g1 - g2, b1 - b2
    return ((512 + rm) * dr * dr >> 8) + 4 * dg * dg + ((767 - rm) * db * db >> 8)


def conflict(rows, a, b):
    return bool((rows[a] >> b) & 1 or (rows[b] >> a) & 1)


def kits(data):
    """{file: [(club, first-kit shirt colour, first-kit shorts colour)]} for every TEAM / TMW5 / XTW5 file."""
    out = {}
    for f in sorted(os.listdir(data)):
        if f.split('.')[0] not in ('TEAM', 'TMW5', 'XTW5') or not f.split('.')[-1].isdigit():
            continue
        d = open(os.path.join(data, f), 'rb').read()
        n = struct.unpack('>H', d[:2])[0]
        rows = []
        for t in range(n):
            o = 2 + t * 684
            if o + 684 > len(d):
                break
            k = d[o + 26:o + 31]                # type, shirt, stripes (2nd colour), shorts, socks (kitsim.Team)
            rows.append((d[o + 5:o + 22].split(b'\0')[0].decode('latin-1'), k[1], k[3]))
        out[f] = rows
    return out


def weights(files, part=1):
    """How often each unordered pair of colours (codes 0..10) meets: every pair of clubs in one file.
    part 1 = first-kit shirts, part 2 = first-kit shorts."""
    w = collections.Counter()
    for rows in files.values():
        for ra, rb in itertools.combinations(rows, 2):
            a, b = ra[part], rb[part]
            if a <= 10 and b <= 10 and a != b:
                w[tuple(sorted((a, b)))] += 1
    return w


def calibrate(rows, w):
    pairs = [(a, b) for a in range(11) for b in range(a + 1, 11)]
    d = {p: redmean2(RGB6[p[0]], RGB6[p[1]]) for p in pairs}
    cands = sorted(set(d.values()))
    best = None
    for i in range(len(cands) + 1):                     # T^2 between two consecutive distances (or past all)
        t2 = cands[i] if i < len(cands) else cands[-1] + 1
        agree = sum(1 for p in pairs if (d[p] < t2) == conflict(rows, *p))
        wag = sum(w[p] for p in pairs if (d[p] < t2) == conflict(rows, *p))
        key = (wag, agree, -t2)
        if best is None or key > best[0]:
            best = (key, t2)
    (wag, agree, _), t2 = best
    bad = [(p, d[p], conflict(rows, *p), w[p]) for p in pairs if (d[p] < t2) != conflict(rows, *p)]
    return t2, agree, wag, sum(w[p] for p in pairs), bad, d


def section(title, rows, other, w, t2, agree, wag, wtot, bad, d):
    lines = [f'## {title}', '',
             f'- **T^2 = {t2} (T ~ {t2 ** 0.5:.0f})**: {agree}/55 pairs agree, weighted {wag}/{wtot} '
             f'({100 * wag / max(wtot, 1):.2f} %)', '']
    if bad:
        lines += ['Disagreements: these pairs keep the table.', '',
                  '| pair | redmean | table | distance rule | meetings |', '|---|---|---|---|---|']
        for (x, y), dd, c, ww in sorted(bad, key=lambda r: (-r[3], r[0])):
            lines.append(f'| {NAMES[x]} / {NAMES[y]} | {dd ** 0.5:.0f} | {"clash" if c else "ok"} | '
                         f'{"clash" if dd < t2 else "ok"} | {ww} |')
        lines.append('')
    lines += ['| pair | redmean | table | meetings |', '|---|---|---|---|']
    for (x, y), dd in sorted(d.items(), key=lambda r: (r[1], r[0])):
        lines.append(f'| {NAMES[x]} / {NAMES[y]} | {dd ** 0.5:.0f} | {"clash" if conflict(rows, x, y) else "ok"} | '
                     f'{w[(x, y)]} |')
    return lines + ['']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('data')
    ap.add_argument('--out')
    a = ap.parse_args()
    basic, shorts = tables()
    files = kits(a.data)
    ws, wh = weights(files, 1), weights(files, 2)
    rs, rh = calibrate(basic, ws), calibrate(shorts, wh)
    x = calibrate(shorts, ws)                       # the shorts table under the shirts' weights: cross-check only
    lines = [f'# KC50 K1: clash thresholds by redmean distance (kccal.py, data {a.data})', '',
             f'- files {len(files)}, clubs {sum(len(r) for r in files.values())}; weights = first-kit colour pairs '
             f'meeting in one league file (codes 0..10, different colours): shirts {rs[3]}, shorts {rh[3]}',
             f'- **T^2 shirts = {rs[0]}** (basic table, shirt weights): {rs[1]}/55, {100 * rs[2] / max(rs[3], 1):.2f} %',
             f'- **T^2 shorts = {rh[0]}** (shorts table, shorts weights): {rh[1]}/55, {100 * rh[2] / max(rh[3], 1):.2f} %',
             f'- socks: the game has no socks rule (the similarity factor reads shirt, stripes and shorts only; '
             f'kitsim.factor D1..D3 / D5..D7), so socks use T^2 shorts.',
             f'- cross-check: the shorts table under the shirt weights gives T^2 = {x[0]}, {x[1]}/55.', '',
             'Why two thresholds (MC 23/11): the game\'s own shorts table is more tolerant than its basic table. '
             'One T (the basic one) agrees with the shorts table on far fewer pairs, so new-colour shorts would clash '
             'much more often than the game\'s own shorts do. Each part keeps its own calibrated T^2 (4 B more in the exe). '
             'The table keeps priority for codes <= 11; the distance rule decides only pairs with a new colour.', '']
    lines += section('Shirts: basic table', basic, None, ws, *rs)
    lines += section('Shorts (and socks): shorts table', shorts, None, wh, *rh)
    out = '\n'.join(lines) + '\n'
    if a.out:
        open(a.out, 'w').write(out)
    print('\n'.join(lines[:7]))
    return rs[0], rh[0]


if __name__ == '__main__':
    main()
