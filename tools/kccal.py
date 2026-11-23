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
            k = d[o + 26:o + 31]
            rows.append((d[o + 5:o + 22].split(b'\0')[0].decode('latin-1'), k[2], k[3]))
        out[f] = rows
    return out


def weights(files):
    """How often each unordered pair of shirt colours (codes 0..10) meets: every pair of clubs in one file."""
    w = collections.Counter()
    for rows in files.values():
        for (_, a, _), (_, b, _) in itertools.combinations(rows, 2):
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('data')
    ap.add_argument('--out')
    a = ap.parse_args()
    basic, shorts = tables()
    files = kits(a.data)
    w = weights(files)
    t2, agree, wag, wtot, bad, d = calibrate(basic, w)
    tb2, tagree, twag, _, tbad, _ = calibrate(shorts, w)
    lines = [f'# KC50 K1: clash threshold T by redmean distance (kccal.py, data {a.data})', '',
             f'- files {len(files)}, clubs {sum(len(r) for r in files.values())}, meeting pairs counted {wtot} '
             f'(first-kit shirts, codes 0..10, different colours)',
             f'- **basic table: T^2 = {t2} (T ~ {t2 ** 0.5:.0f})**: {agree}/55 pairs agree, weighted {wag}/{wtot} '
             f'({100 * wag / max(wtot, 1):.2f} %)',
             f'- shorts table: T^2 = {tb2} (T ~ {tb2 ** 0.5:.0f}): {tagree}/55, weighted {twag}/{wtot}', '',
             '## Disagreements (basic): these pairs keep the table', '',
             '| pair | redmean | table | distance rule | meetings |', '|---|---|---|---|---|']
    for (x, y), dd, c, ww in sorted(bad, key=lambda r: -r[3]):
        lines.append(f'| {NAMES[x]} / {NAMES[y]} | {dd ** 0.5:.0f} | {"clash" if c else "ok"} | '
                     f'{"clash" if dd < t2 else "ok"} | {ww} |')
    lines += ['', '## All 55 pairs (basic)', '', '| pair | redmean | table | meetings |', '|---|---|---|---|']
    for (x, y), dd in sorted(d.items(), key=lambda r: r[1]):
        lines.append(f'| {NAMES[x]} / {NAMES[y]} | {dd ** 0.5:.0f} | {"clash" if conflict(basic, x, y) else "ok"} | '
                     f'{w[(x, y)]} |')
    out = '\n'.join(lines) + '\n'
    if a.out:
        open(a.out, 'w').write(out)
    print('\n'.join(lines[:8]))
    return t2


if __name__ == '__main__':
    main()
