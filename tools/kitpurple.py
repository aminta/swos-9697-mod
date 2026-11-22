"""4.1 navy / dark grey -> purple fix (Davide 07/11, choice A): World 2026-27 kits picked purple (10) for navy and dark
grey sources, because purple (100,40,140) is the nearest SWOS colour to them by RGB distance.

The rule (also in internal/world2526/tmkits.colour, for future world builds), by the source colour's HSV:
- purple (10) only for hue 248..335 with saturation >= 0.2;
- saturation < 0.2 (greys): black below value 0.2, white from 0.85, grey (0) between;
- hue 195..247 (navy, blues): blue (5), light blue (7) only when light (value >= 0.85 and saturation < 0.5);
- any other colour: the nearest of the ten others by RGB distance.
(Plain RGB distance alone puts navy on maroon or green: BOCHUM 313055 -> maroon, MILLWALL 1A3256 -> green.)
One exception: MARIBOR keeps its purple (its real colour, which the sources give as a dark violet-blue).

    python3 tools/kitpurple.py AUDIT SRC DST     copy world dir SRC to DST with only the audited kit fields changed
    python3 tools/kitpurple.py --hand SRC DST    copy SRC to DST with only the HAND kit cells changed (403c15 -> 403c16)
    python3 tools/kitpurple.py --pink SRC DST    (4.3) copy SRC to DST with only the PINK_HAND cells changed (pink kits
                                                 with an official source; PINK_KEEP checked unchanged)

AUDIT = the audit's json (internal/hosttest/fixtures/kitpurple/audit.json): one row per kit that had a purple field:
{cc, key, name, kit, before, fields: [[field, hex or None, hsv, source], ...]}."""
import colorsys
import csv
import json
import os
import shutil
import sys

RGB = [(150, 150, 150), (255, 255, 255), (0, 0, 0), (255, 140, 0), (220, 0, 0), (0, 40, 180), (120, 20, 40),
       (110, 180, 240), (0, 140, 60), (255, 220, 0), (100, 40, 140)]           # (tmkits.RGB, 10 = purple)
PURPLE = 10
HUE = (248, 335)
SAT = 0.2
KEEP = {('svn', 'maribor')}                     # (cc, key): purple kept
FIELDS = ['shirt', 'stripes', 'shorts', 'socks']
# (403c16, Davide 07/11 via Regia) navy sources the old RGB rule put on maroon / green / black, outside the purple fields:
# (cc, key, kit): (before, after)
HAND = {('fra', 'marseille', 'kit2'): ('3 2 5 6 6', '3 2 5 5 5'),       # shorts + socks 2C2C3E (maroon)
        ('irl', 'stpatricks', 'kit2'): ('2 6 5 6 6', '2 6 5 5 5'),      # shorts + socks 282F45 (maroon)
        ('esp', 'valencia', 'kit2'): ('0 8 8 8 8', '0 5 5 5 5'),        # 024560 (green)
        ('eng', 'millwall', 'kit1'): ('2 2 5 2 2', '0 5 5 5 5')}        # 000f36 (black, stripes = a texture): plain navy        # kit string positions 1..4 (0 = type)


NAVY = (195, 247)


def hsv(h):
    """(hue 0..359, saturation, value) of hex h"""
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, sat, val = colorsys.rgb_to_hsv(r, g, b)
    return round(hue * 360) % 360, sat, val


def is_purple(h):
    hue, sat, _ = hsv(h)
    return HUE[0] <= hue <= HUE[1] and sat >= SAT


def colour(h):
    """the SWOS colour of hex h"""
    hue, sat, val = hsv(h)
    if sat < SAT:
        return 2 if val < 0.2 else 1 if val >= 0.85 else 0
    if NAVY[0] <= hue <= NAVY[1]:
        return 7 if val >= 0.85 and sat < 0.5 else 5
    rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    cands = range(len(RGB)) if is_purple(h) else [c for c in range(len(RGB)) if c != PURPLE]
    return min(cands, key=lambda c: sum((a - b) ** 2 for a, b in zip(rgb, RGB[c])))


def fixed(row):
    """the audited kit string under the rule: only its purple fields with a known source hex change"""
    k = row['before'].split()
    if (row['cc'], row['key']) in KEEP:
        return ' '.join(k)
    for f, h, _, _ in row['fields']:
        i = FIELDS.index(f) + 1
        if h and k[i] == str(PURPLE):
            k[i] = str(colour(h))
    if k[0] == '0' and k[2] == str(PURPLE) and k[1] != str(PURPLE):
        k[2] = k[1]                     # (a plain shirt's stripes = the shirt, as tmkits writes them)
    return ' '.join(k)


def patch(audit, src, dst):
    """copy src to dst, rewriting only the audited kit cells (audit = rows as AUDIT's; HAND as rows: --hand);
    returns [(cc, key, kit, before, after)]"""
    assert not os.path.exists(dst), dst
    shutil.copytree(src, dst, symlinks=True)
    by = {}
    for r in audit:
        by.setdefault(r['cc'], []).append(r)
    out = []
    for cc, rows in sorted(by.items()):
        f = os.path.join(dst, cc, 'clubs.csv')
        raw = open(f, 'rb').read()
        text = raw.decode('utf-8')
        lines = text.splitlines(keepends=True)
        hdr = next(csv.reader([lines[0]]))
        for r in rows:
            new = r['after'] if 'after' in r else fixed(r)
            if new == r['before']:
                continue
            hit = [i for i, ln in enumerate(lines[1:], 1) if next(csv.reader([ln]))[hdr.index('key')] == r['key']]
            assert len(hit) == 1, (cc, r['key'])
            cells = next(csv.reader([lines[hit[0]]]))
            assert cells[hdr.index(r['kit'])] == r['before'], (cc, r['key'], r['kit'])
            # (the cell is a bare 'n n n n n' with no quotes: replace that one field in place, the rest byte for byte)
            col = hdr.index(r['kit'])
            parts = lines[hit[0]].split(',')
            assert parts[col] == r['before'] and parts[:col + 1] == cells[:col + 1], (cc, r['key'], 'quoted cells before the kit')
            parts[col] = new
            lines[hit[0]] = ','.join(parts)
            out.append((cc, r['key'], r['kit'], r['before'], new))
        tmp = f + '.tmp'
        open(tmp, 'wb').write(''.join(lines).encode('utf-8'))
        os.replace(tmp, f)
    return out


PINK = 11                                       # (4.3) kit colour 11 = pink (purple.py)
PINK_BAND = ((320, 350), 0.20, 0.85)            # hue, saturation >=, value >=: CANDIDATES only (MC 22/11) - a source
                                                # colour in the band is listed, never turned pink by the rule
# (4.3, MC 22/11) pink only where an OFFICIAL source says so: (cc, key, kit): (before, after, source)
PINK_HAND = {
    ('ita', 'palermo', 'kit1'): ('0 4 4 2 4', '0 11 11 2 4',      # shirt pink, shorts black, socks unchanged
                                 'https://www.palermofc.com/en/news/puma-and-palermo-fc-present-the-new-2026-27-home-kit '
                                 '(shirt); https://eu.puma.com/pt/en/pd/palermo-calcio-26%2F27-shorts-men/786205 '
                                 '(shorts: PUMA Black)'),
    ('ita', 'juventus', 'kit2'): ('3 1 0 2 1', '3 11 0 2 1',       # the shirt only
                                  'https://www.juventus.com/en/news/articles/adidas-and-juventus-unveil-the-2026-27-away-shirt'),
    ('usa', 'intermiami', 'kit1'): ('0 1 1 1 1', '0 11 11 11 11',
                                    'https://intermiamicf.com/news/inter-miami-cf-unveils-euforia-club-s-new-2025-and-'
                                    '2026-pink-home-kit (Euforia, 2025 and 2026)'),
    ('jpn', 'cerezoosaka', 'kit1'): ('2 2 4 2 2', '2 11 4 2 2',   # the shirt only (shorts / socks: no official colour)
                                     'https://jpn.mizuno.com/ec/disp/attgrp/P2JADY0041/ (Mizuno 2026-27 home replica, '
                                     'colour 41 pink, "Cerezo pink")'),
    ('eng', 'sunderland', 'kit2'): ('0 0 0 0 0', '0 11 0 0 0',     # the shirt only (shorts / socks: no official colour)
                                    'https://www.hummel.net/sun-26-27-away-jersey-s-s-candy-pink/239282-3461.html '
                                    '(hummel 2026-27 away jersey, Candy Pink)'),
}
# in the band but NOT pink, by an official source: (cc, key, kit): (kit kept, source)
PINK_KEEP = {
    ('usa', 'stlouiscity', 'kit1'): ('0 4 4 4 4', 'https://www.stlcitysc.com/news/forever-city-red-st-louis-city-sc-'
                                                  'unveils-new-primary-kit ("Forever CITY Red", 2025 and 2026: red)'),
}


def is_pink_candidate(h):
    """a source colour in the pink band (a candidate for an official check, never pink by itself)"""
    (lo, hi), sat, val = PINK_BAND
    hue, s_, v_ = hsv(h)
    return lo <= hue <= hi and s_ >= sat and v_ >= val


def pink_rows():
    return [{'cc': c, 'key': k, 'kit': t, 'before': b, 'after': a} for (c, k, t), (b, a, _) in PINK_HAND.items()]


def hand_rows():
    return [{'cc': c, 'key': k, 'kit': t, 'before': b, 'after': a} for (c, k, t), (b, a) in HAND.items()]


if __name__ == '__main__':
    a, s, d = sys.argv[1:4]
    rows = hand_rows() if a == '--hand' else pink_rows() if a == '--pink' else json.load(open(a))
    if a == '--pink':                           # (the kept ones: their cells must still be what the source says)
        for (cc, key, kit), (want, _) in PINK_KEEP.items():
            r = list(csv.DictReader(open(os.path.join(s, cc, 'clubs.csv'))))
            assert [x[kit] for x in r if x['key'] == key] == [want], (cc, key, kit)
    for x in patch(rows, s, d):
        print(*x, sep='\t')
