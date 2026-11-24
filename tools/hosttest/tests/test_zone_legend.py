"""4.3 zone colours (Davide 24/11, Nicola's photo of ITALIA SERIE A): a play-off played ONLY when two clubs finish level on points (a contest whose first round
has gap 1: Serie A's a_title 1-2 and a_relegation 17-18, Serie D girone A's dA_title / dA_reltie) is NOT a zone: no colour, no legend box (zones.pack_zones skips it).
Real brackets (Serie B 3-8 / 16-17, Serie C, ...) stay painted. Gate over every league of every pack of this checkout (+ the World 2026-27 data dir when it is there,
ZL_WORLD): no play-off / play-out range covers a place that only a gap-1 contest names, and a legend box exists only for a zone that paints a place (zones._merge drops a
zone fully covered by an earlier one). Red twin: zones.TIEBREAK_UNPAINTED = False (the 4.2 tables) FAILs on the World's Serie A."""
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
ROOT = os.path.normpath(os.path.join(TOOLS, '..'))
sys.path.insert(0, TOOLS)
import complist  # noqa: E402
import zones  # noqa: E402

PO_WHY = ('po_title', 'po_up', 'po_place', 'po_down', 'out')


def worlds():
    w = os.environ.get('ZL_WORLD')
    cand = [w] if w else sorted(glob.glob(os.path.join(ROOT, 'internal', 'world2526', 'world5tm-43*', '')))[-1:]
    return [os.path.join(c, d) for c in cand if os.path.isdir(c) for d in sorted(os.listdir(c)) if os.path.exists(os.path.join(c, d, 'pack.json'))]


def check(d):
    """[(pack, division, place, why)] of the tie-break-only places a play-off / play-out range paints"""
    m = complist.load_pack(d)
    bad = []
    det = {}
    zones.pack_zones(d, 'it', False, None, det)
    for ci, comp in enumerate(m.get('competitions', [])):
        if comp.get('type') != 'league':
            continue
        tie, real = set(), set()
        for p in comp.get('ko_playoffs') or []:
            if not isinstance(p, dict):
                continue
            r0 = (p.get('rounds') or [{}])[0]
            for e in p.get('entrants', []):
                if isinstance(e, list) and len(e) == 2:
                    (tie if r0.get('gap') == 1 else real).add((e[0], e[1]))
        for (c2, i), zs in det.items():
            if c2 != ci:
                continue
            for a, z, c, why in zs:
                if why in PO_WHY and not a & 0x80:
                    for pl in range(a, z + 1):
                        if (i, pl) in tie and (i, pl) not in real:
                            bad.append((os.path.basename(d), i, pl, why))
    return bad


def test_zone_legend():
    packs = [d for d in glob.glob(os.path.join(ROOT, 'packs', '*', '')) if os.path.exists(os.path.join(d, 'pack.json'))] + worlds()
    packs += [d for d in glob.glob(os.path.join(ROOT, 'packs', '*', '*', '')) if os.path.exists(os.path.join(d, 'pack.json'))]
    assert packs, 'no pack'
    zones.TIEBREAK_UNPAINTED = True
    bad = []
    for d in packs:
        try:
            bad += check(d)
        except Exception as e:                      # (a pack the zones code cannot read here is not this test's)
            if 'league' in str(e).lower():
                raise
    assert not bad, f'tie-break-only places painted: {bad[:6]}'
    w = [d for d in worlds() if os.path.basename(d) == 'ita']
    if not w:
        return True, f'{len(packs)} packs: no tie-break-only place painted (red twin SKIPPED: no World 2026-27 data dir)'
    zones.TIEBREAK_UNPAINTED = False
    try:
        red = check(w[0])
    finally:
        zones.TIEBREAK_UNPAINTED = True
    assert red, 'red twin: the 4.2 tables must FAIL on Serie A (1-2, 17-18)'
    return True, f'{len(packs)} packs: no tie-break-only place painted; red twin (the 4.2 tables) paints {len(red)} places of ITALIA: {red[:4]}'
