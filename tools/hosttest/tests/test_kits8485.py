"""4.3 Europe 1984-85 kits, plan A (Panchina 26/11; internal/world8485/kits43.py): the clubs whose 1996-97 record the converter's match_game missed (381 'made', a RANDOM kit) now
wear the kit of their 1996-97 club (a curated alias table, or the exact same name in another file) or a deterministic kit; only kit1 / kit2 of clubs.csv changed. Sample asserts
against the original game's records (orig/DATA/TEAM.*): Internazionale = INTER MILAN's kit, FC Bayern Munchen = BAYERN MUNICH's, Dundee, Club Brugge, Dynamo Kyiv. Red twin: the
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
SAMPLE = {'Internazionale': 'INTER MILAN', 'FC Bayern München': 'BAYERN MUNICH', 'Dundee': 'DUNDEE', 'Club Brugge KV': 'CLUB BRUGES',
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
    # no club of a pack has an empty / malformed pair
    for p in glob.glob(os.path.join(PACKS, '*', 'clubs.csv')):
        for r in csv.DictReader(open(p, newline='', encoding='utf-8')):
            assert len(r['kit1'].split()) == 5 and len(r['kit2'].split()) == 5, (p, r['key'])
    return True, f'{len(SAMPLE)} sample clubs = their 1996-97 kits; red twin (4.2 random pairs of {len(OLD42)} of them) FAILs; {len(have)} clubs well formed'
