"""4.3 Europe 1984-85 kits, plan A (Panchina 26/11; internal/world8485/kits43.py): the clubs whose 1996-97 record the converter's match_game missed (381 'made', a RANDOM kit) now
wear the kit of their 1996-97 club (a curated alias table, or the exact same name in another file) or a deterministic kit; only kit1 / kit2 of clubs.csv changed. Sample asserts
against the original game's records (orig/DATA/TEAM.*): Internazionale = INTER MILAN's kit, Dundee, Club Brugge, Dynamo Kyiv. Red twin: the
4.2 pairs of the same clubs (random) FAIL the same check."""
import csv
import glob
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
PACKS = os.path.join(ROOT, 'packs', 'europe-1984-85')
DATA = os.path.join(ROOT, 'orig', 'DATA')
SAMPLE = {'Internazionale': 'INTER MILAN', 'Dundee': 'DUNDEE', 'Club Brugge KV': 'CLUB BRUGES',
          'Dynamo Kyiv': 'DINAMO KIEV'}
OLD42 = {'Internazionale': ('0 1 1 2 1', '0 9 9 2 9'), 'FC Bayern München': ('0 1 1 1 1', '0 4 4 4 4'), 'Dundee': ('0 3 3 2 3', '0 1 1 1 1'),
         'Club Brugge KV': ('0 1 1 2 9', '0 4 4 1 4')}


def records():
    out = {}
    for p in sorted(glob.glob(os.path.join(DATA, 'TEAM.0[0-3]?'))):
        b = open(p, 'rb').read()
        n = struct.unpack('>H', b[:2])[0]
        for k in range(n):
            r = b[2 + k * 684:2 + (k + 1) * 684]
            out.setdefault(r[5:22].split(b'\0')[0].decode('latin1'), (' '.join(map(str, r[26:31])), ' '.join(map(str, r[31:36]))))
    return out


def pairs():
    out = {}
    for p in glob.glob(os.path.join(PACKS, '*', 'clubs.csv')):
        for r in csv.DictReader(open(p, newline='', encoding='utf-8')):
            out.setdefault(r['source'], (r['kit1'], r['kit2']))
    return out


PLAN_B = [('ita', 'acmilan', ('2 4 2 1 2', '0 1 1 1 1')), ('ita', 'juventus', ('2 1 2 1 1', '1 5 9 5 9')), ('ita', 'internazionale', ('2 2 5 2 2', '0 1 1 1 1')),
          ('esp', 'realmadrid', ('0 1 1 1 1', '0 10 10 5 10')), ('esp', 'barcelona', ('2 5 6 5 5', '0 9 9 5 5')), ('frg', 'bayernmunchen', ('0 4 4 4 4', '0 1 1 1 1')),
          # plan B (a), 27/11: the 1984-85 season article kit boxes of 12 more clubs (notes/world-1984-85-kits.md)
          ('eng', 'liverpool', ('0 4 4 4 4', '0 9 9 9 9')), ('eng', 'arsenal', ('1 4 1 1 4', '0 9 9 1 1')), ('eng', 'everton', ('0 5 5 1 1', '2 3 2 2 3')),
          ('eng', 'nottinghamf', ('0 4 4 4 4', '0 9 9 9 9')), ('eng', 'manchesterutd', ('0 4 4 1 2', '0 1 1 2 1')),
          ('esp', 'atleticomadrid', ('2 4 1 5 4', '0 4 4 4 4')), ('fra', 'parissg', ('0 1 1 1 1', '0 5 5 4 1')), ('ita', 'roma', ('0 6 6 4 6', '0 1 1 1 1')),
          ('ita', 'torino', ('0 6 6 1 6', '0 1 1 6 1')), ('ita', 'sampdoria', ('0 5 5 1 5', '0 1 1 1 5')), ('ita', 'verona', ('0 5 5 5 5', '0 9 9 9 9')),
          ('ita', 'napoli', ('0 7 7 1 7', '0 1 1 1 1'))]


def bad(have, rec):
    return [f'{k}: {have.get(k)} != {rec[v]} ({v})' for k, v in SAMPLE.items() if have.get(k) != rec.get(v)]


def test_kits8485():
    if not os.path.isdir(DATA) or not os.path.isdir(PACKS):
        return True, 'SKIP: no orig/DATA or packs/europe-1984-85'
    rec, have = records(), pairs()
    miss = bad(have, rec)
    assert not miss, miss
    old = dict(have, **OLD42)
    assert bad(old, rec), 'red twin: the 4.2 (random) pairs must FAIL'
    # plan B: the big clubs' real 1984-85 kits (hand-checked, sources in notes/world-1984-85-kits.md)
    import csv as _c
    for cc, key, want in PLAN_B:
        r = next(x for x in _c.DictReader(open(os.path.join(PACKS, cc, 'clubs.csv'), newline='', encoding='utf-8')) if x['key'] == key)
        assert (r['kit1'], r['kit2']) == want, (key, r['kit1'], r['kit2'], want)
    # every kit well formed and in the game's range: type 0..3 (plain / sleeves / stripes / hoops), five fields, colours 0..10 (purple 10 is the mod's, none is used here),
    # and no club's home and away SHIRTS are purple v maroon (3.3.1: the game's automatic choice would not tell them apart)
    n = 0
    for p in glob.glob(os.path.join(PACKS, '*', 'clubs.csv')):
        for r in csv.DictReader(open(p, newline='', encoding='utf-8')):
            k1, k2 = [list(map(int, r[k].split())) for k in ('kit1', 'kit2')]
            assert len(k1) == 5 and len(k2) == 5, (p, r['key'])
            assert all(0 <= k[0] <= 3 and all(0 <= c <= 10 for c in k[1:]) for k in (k1, k2)), (p, r['key'], k1, k2)
            assert {k1[1], k2[1]} != {6, 10}, (p, r['key'], 'home / away shirts purple v maroon')
            n += 1
    return True, f'{len(SAMPLE)} sample clubs = their 1996-97 kits; red twin (4.2 random pairs of {len(OLD42)} of them) FAILs; {n} clubs: game range, no purple-vs-maroon pair'
