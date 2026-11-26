"""4.2 C1 (calendar contract, MC 13/11): tools/cal.py, the one calendar model. Host-only (the original exe + the world
snapshot internal/world2526/world5tm-h2; no build, no DOSBox)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)

MAIN = os.path.dirname(os.path.abspath(TOOLS))
H2 = os.environ.get('HT_FPORT_WORLD') or os.path.join(MAIN, 'internal', 'world2526', 'world5tm-h2')
EXE = os.path.join(MAIN, 'orig', 'ITALIAN.EXE')


def _skip():
    if not os.path.isdir(H2) or not os.path.isfile(EXE):
        return True, f'SKIP: {H2} or {EXE} missing'
    return None


def test_cal_reserved_is_fport():
    """cal.py's reserved windows = fport's, byte for byte in the canonical JSON (one source, no copied maths)"""
    s = _skip()
    if s:
        return s
    import cal
    import fport
    a = json.dumps(fport.canonical({cc: m['reserved'] for cc, m in cal.world(H2, EXE).items()}), sort_keys=True)
    b = json.dumps(fport.canonical(fport.world(H2, EXE)), sort_keys=True)
    return a == b, f'{len(json.loads(a))} countries, reserved == fport' if a == b else 'cal reserved != fport --json'


def test_cal_world_transfer():
    """every shipped country: S known, a summer and a winter window, in career-week order without overlap, both
    inside the career season [S, S + 96)"""
    s = _skip()
    if s:
        return s
    import cal
    bad, nd = [], 0
    w = cal.world(H2, EXE)
    for cc, m in w.items():
        t = m['transfer']
        if m['S'] is None:
            continue
        if sorted(k for k, *_ in t) != ['summer', 'winter']:
            bad.append(f'{cc}: windows {t}')
            continue
        (_, b1, e1, _), (_, b2, e2, _) = t                  # (career-week order: a calendar-year league's winter
        if not (m['S'] <= b1 <= e1 < b2 <= e2 < m['S'] + 96):   # can come first)
            bad.append(f'{cc}: S {m["S"]} {t}')
        nd += sum(1 for x in t if x[3] == 'default')
    return not bad, '; '.join(bad[:5]) or f'{len(w)} countries, {nd} default windows (no data yet)'


def test_cal_window_at_and_data():
    """window_at: B and E inclusive, w = week - B, None outside; pack data overrides the default; a window ending
    before it starts, or summer overlapping winter, is refused"""
    import cal
    wins = [('summer', 56, 63, 'default'), ('winter', 96, 99, 'default')]
    cases = [(55, None), (56, ('summer', 0)), (63, ('summer', 7)), (64, None), (96, ('winter', 0)), (99, ('winter', 3)),
             (100, None)]
    bad = [f'week {x}: {cal.window_at(wins, x)} != {want}' for x, want in cases if cal.window_at(wins, x) != want]
    pk = {'id': 'zz', 'transfer_windows': {'summer': {'from': '01/07', 'to': '01/09'},
                                           'winter': {'from': '02/01+1', 'to': '02/02+1'}}}
    cal_s = cal.season_start
    cal.season_start = lambda pk, exe=None: 56
    try:
        t = cal.transfer_windows(pk)                    # (summer 01/07 = 48 opens before S 56: Q5 = B, no clip -
        if t != [('summer', 48, 64, 'data'), ('winter', 96, 104, 'data')]:   # it spans the roll)
            bad.append(f'data windows {t}')
        cy = cal.transfer_windows({'id': 'zz', 'transfer_windows': {     # (a calendar-year league seen from S 56:
            'summer': {'from': '05/01', 'to': '03/03'}, 'winter': {'from': '20/07', 'to': '11/09'}}})  # Brazil's dates)
        if cy != [('winter', 52, 66, 'data'), ('summer', 97, 112, 'data')]:
            bad.append(f'calendar-year windows {cy}')
        for tw in ({'summer': {'from': '01/09', 'to': '01/07'}},
                   {'summer': {'from': '01/07', 'to': '01/03+1'}, 'winter': {'from': '02/01+1', 'to': '02/02+1'}},
                   {'summer': {'from': '01/07', 'to': '20/08'}, 'winter': {'from': '01/05', 'to': '10/07'}}):   # (across
                                                    #  the frame's end: winter 128..146, summer next frame 144..)
            try:
                cal.transfer_windows({'id': 'zz', 'transfer_windows': tw})
                bad.append(f'not refused: {tw}')
            except AssertionError:
                pass
        d = cal.transfer_windows({'id': 'zz'})
        if d != [('summer', 56, 56 + cal.W_SUMMER - 1, 'default'), ('winter', 96, 96 + cal.W_WINTER - 1, 'default')]:
            bad.append(f'defaults {d}')
    finally:
        cal.season_start = cal_s
    return not bad, '; '.join(bad) or f'{len(cases)} lookups, data override (no clip), 3 refusals, defaults'


def test_cal_season_end():
    """4.3 per-country season end (Davide 13/11): every shipped country with a league has one - 'native' exactly when a
    reserved phase runs at the season end (E FFFFh), else the later of its last league unit and last reserved E, inside
    [S, S + 96); a calendar-year league seen from another S lands in that frame too"""
    s = _skip()
    if s:
        return s
    import cal
    bad, kinds = [], {}
    for cc, m in cal.world(H2, EXE).items():
        if m['S'] is None:
            continue
        e, src = m['end']
        kinds[src] = kinds.get(src, 0) + 1
        opn = any(x[1] == cal.OPEN for ws in m['reserved'].values() for x in ws)
        if (src == 'native') != opn:
            bad.append(f'{cc}: {src} with open phases {opn}')
        if src != 'native':
            lu = max(w for ws in m['league'].values() for w in ws)
            r = max((x[1] for ws in m['reserved'].values() for x in ws), default=-1)
            if not (m['S'] <= e < m['S'] + 96) or (e - max(lu, r)) % 96:
                bad.append(f'{cc}: end {e} ({src}), S {m["S"]}, league {lu}, reserved {r}')
    return not bad, '; '.join(bad[:5]) or f'{sum(kinds.values())} countries: {kinds}'


def test_cal_window_groups_cap():
    """row 13 (MC 22/11): the window groups (countries with the same kind / B' / E' in the career frame; Q5 = B: real
    dates, no clip - a window across the roll counts in both frames' weeks) open at once stay <= cal.WIN_OPEN_MAX, else
    cal.world refuses the world. Vectors: a synthetic world of cap + 1 countries with as many different overlapping
    windows -> refused, cap -> accepted; a window across the roll counted after it; the real windows (world5tm-403c20,
    if present) -> accepted with their most, and refused under one less (red twin of the cap)"""
    import cal

    def synth(n):
        return {f'c{i:02d}': {'S': 56, 'transfer': [('summer', 57 + i, 140, 'data'),        # (all open at 105..140)
                                                     ('winter', 145, 146, 'data')]} for i in range(n)}
    bad, facts = [], []
    m = cal.WIN_OPEN_MAX
    try:
        cal.check_open(synth(m + 1))
        bad.append(f'{m + 1} groups open at once accepted')
    except AssertionError as e:
        facts.append(f'{m + 1} refused ({e})')
    try:
        facts.append(f'{m} accepted ({cal.check_open(synth(m))})')
    except AssertionError as e:
        bad.append(f'{m} refused: {e}')
    roll = {'a': {'S': 56, 'transfer': [('summer', 140, 150, 'data')]},    # (a: 140..150 = 44..54 of the next frame)
            'b': {'S': 56, 'transfer': [('summer', 50, 60, 'data')]}}      # (b: 50..60 placed by E: 146..156)
    if cal.place(50, 60, 56) != (50, 60) or cal.frame_begin(50, 56) != 146 or cal.open_max(roll)[0] != 2:
        bad.append(f'across the roll: place {cal.place(50, 60, 56)}, open {cal.open_max(roll)}')
    if [g[3] for g in cal.groups(synth(3), 56)][:3] != [['c00'], ['c01'], ['c02']]:
        bad.append('groups not in (B, first country) order')
    real = os.path.join(MAIN, 'internal', 'world2526', 'world5tm-403c20')
    if os.path.isdir(real) and os.path.isfile(EXE):
        w = cal.world(real, EXE, check=False)
        n = cal.check_open(w)
        facts.append(f'403c20: {n} open at most, accepted')
        for s0, co in ((4, 'col'), (8, 'per')):           # (Q5 = B: Italy's January window across a South American
            it = [(b, e) for k, b, e, cs in cal.groups(w, s0) if k == 'winter' and 'ita' in cs]   #  career's roll)
            if w[co]['S'] != s0 or len(it) != 1 or not it[0][0] < s0 <= it[0][1]:
                bad.append(f'{co} S {w[co]["S"]}: Italy winter {it} not across the roll')
            else:
                facts.append(f'{co} (S {s0}): Italy winter {it[0]} across the roll')
        try:
            cal.check_open(w, n - 1)
            bad.append(f'403c20 accepted under a cap of {n - 1}')
        except AssertionError:
            facts.append(f'refused under {n - 1}')
    return not bad, '; '.join(bad) or '; '.join(facts)


    return not bad, '; '.join(bad) or f'{len(cases)} lookups, data override, 2 refusals, defaults'


MISSING_TW = set()                        # (fro found 20/11: the FSF player regulation 2024, sources CSV)
PARTIAL_TW = {}                           # (kos summer: PROVISIONAL assumption 01/07-31/08, 27/11, sources CSV status)


def test_cal_real_transfer_windows():
    """4.3 data (43-tw): with notes/data/transfer-windows-2627.json put into every country's pack in memory, no window is
    refused, every country has its real windows from the data except the documented missing ones (MISSING_TW) and the
    documented partial one (PARTIAL_TW), and every window the data gives is used (source 'data')"""
    s = _skip()
    if s:
        return s
    import cal
    data = json.load(open(os.path.join(MAIN, 'notes', 'data', 'transfer-windows-2627.json')))
    bad, ids = [], set()
    for cc in sorted(os.listdir(H2)):
        f = os.path.join(H2, cc, 'pack.json')
        if not os.path.isfile(f):
            continue
        ids.add(cc)
        pk = json.load(open(f))
        pk['dir'] = os.path.join(H2, cc)
        if cc in data:
            pk['transfer_windows'] = data[cc]
        else:
            pk.pop('transfer_windows', None)
        try:
            m = cal.country(pk, EXE)
        except AssertionError as e:
            bad.append(f'{cc}: refused {e}')
            continue
        src = {k: sr for k, _, _, sr in m['transfer']}
        want = {k: ('data' if k in data.get(cc, {}) else 'default') for k in ('summer', 'winter')}
        if src != want:
            bad.append(f'{cc}: sources {src} != {want}')
        if cc not in MISSING_TW and cc not in PARTIAL_TW and set(src.values()) != {'data'}:
            bad.append(f'{cc}: not all real windows {src}')
    for cc in sorted(ids - set(data) - MISSING_TW):
        bad.append(f'{cc}: no data and not documented as missing')
    for cc in sorted(set(data) - ids):
        bad.append(f'{cc}: in the data file but not in the world')
    return not bad, '; '.join(bad[:5]) or f'{len(ids)} countries, 0 refused, {len(ids) - len(MISSING_TW) - len(PARTIAL_TW)} full, ' \
                                           f'partial {sorted(PARTIAL_TW)}, missing {sorted(MISSING_TW)}'


def test_cal_rc_dir_windows():
    """RC gate (4.3, backlog-43 'windows re-applied to the shipped snapshot'): the data dir the release is built on
    (HT_TW_RC=<world dir>) carries the real transfer windows in every pack that has data; only the documented missing
    country (MISSING_TW) may stay on the default. Usage: tools/tw_apply.py --write is run ONCE by the data owner on a cp -RL of
    the final snapshot, as the last data step BEFORE the rc suites; the rc script only runs this test (it never rewrites
    pack.json, the shipped data must equal what the suites ran on). Skipped when HT_TW_RC is unset."""
    d = os.environ.get('HT_TW_RC')
    if not d:
        return 'skip: HT_TW_RC not set'
    data = json.load(open(os.path.join(MAIN, 'notes', 'data', 'transfer-windows-2627.json')))
    bad, n = [], 0
    for cc in sorted(os.listdir(d)):
        f = os.path.join(d, cc, 'pack.json')
        if not os.path.isfile(f):
            continue
        n += 1
        tw = json.load(open(f)).get('transfer_windows')
        if cc in data:
            if tw != data[cc]:
                bad.append(f'{cc}: windows differ from the data (default or stale)')
        elif cc not in MISSING_TW:
            bad.append(f'{cc}: no data and not documented as missing')
    assert n and not bad, f'{n} packs, ' + '; '.join(bad[:10])
    # 4.3 MUST (MC 27/11): no window of the release world on the default values (the stated provisional kos summer is data now),
    # Italy's summer window 47..64 (403c20's real one), a new career at week 48 can buy (inside it)
    s = _skip()
    if s:
        return s
    import cal
    dflt, ita = [], None
    for cc in sorted(os.listdir(d)):
        f = os.path.join(d, cc, 'pack.json')
        if not os.path.isfile(f):
            continue
        pk = json.load(open(f))
        pk['dir'] = os.path.join(d, cc)
        for k, a, b, src in cal.country(pk, EXE)['transfer']:
            if src == 'default':
                dflt.append(f'{cc} {k}')
            if cc == 'ita' and k == 'summer':
                ita = (a, b)
    assert not dflt, ('windows still on the default values', dflt[:10])
    assert ita == (47, 64) and ita[0] <= 48 <= ita[1], ('Italy summer window', ita)
    return True, f'{n} packs, no default window; Italy summer {ita}, week 48 open'
