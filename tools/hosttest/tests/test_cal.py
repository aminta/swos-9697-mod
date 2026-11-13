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
        t = cal.transfer_windows(pk)                    # (summer 01/07 = 48 opens before S 56: clipped to S)
        if t != [('summer', 56, 64, 'data'), ('winter', 96, 104, 'data')]:
            bad.append(f'data windows {t}')
        cy = cal.transfer_windows({'id': 'zz', 'transfer_windows': {     # (a calendar-year league seen from S 56:
            'summer': {'from': '05/01', 'to': '03/03'}, 'winter': {'from': '20/07', 'to': '11/09'}}})  # Brazil's dates)
        if cy != [('winter', 56, 66, 'data'), ('summer', 97, 112, 'data')]:
            bad.append(f'calendar-year windows {cy}')
        for tw in ({'summer': {'from': '01/09', 'to': '01/07'}},
                   {'summer': {'from': '01/07', 'to': '01/03+1'}, 'winter': {'from': '02/01+1', 'to': '02/02+1'}}):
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
    return not bad, '; '.join(bad) or f'{len(cases)} lookups, data override, 2 refusals, defaults'


MISSING_TW = {'fro'}                      # Faroe Islands: no FIFA calendar, no federation dates found (sources CSV)
PARTIAL_TW = {'kos': ('winter',)}         # Kosovo: only the winter window (FIFA has none; 2025-26 pattern)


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
