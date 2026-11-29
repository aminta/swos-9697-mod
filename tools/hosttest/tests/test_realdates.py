"""4.3 row 23 stage 1 (real 2026-27 match dates, MC 28-29/11): the pack 'dates' field read in one place
(fport.league_dates / league_span / last_unit), the supercup weeks with real dates (supercup.weeks: before_md1, the
+-2 move of a mid-season tie off a league day), and the readers on the snapshot with the field (HT_RD_WORLD, default
internal/world2526/world5tm-43rv-rd) vs without (world5tm-43rv: the template, unchanged). Host-only."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
import fport  # noqa: E402
import supercup  # noqa: E402

MAIN = os.path.dirname(os.path.abspath(TOOLS))
RD = os.environ.get('HT_RD_WORLD') or os.path.join(MAIN, 'internal', 'world2526', 'world5tm-43rv-rd')
RV = os.environ.get('HT_RV_WORLD') or os.path.join(MAIN, 'internal', 'world2526', 'world5tm-43rv')
SRC = ['https://example.org/official']
# (the stage-1 table, design-stage1.md section 2: country -> (MD1 unit, L))
WANT = {'eng': (61, 135), 'ger': (62, 133), 'fra': (61, 135), 'ita': (61, 135), 'esp': (59, 135)}


def _lg(**d):
    return {'key': 't', 'dates_from': 8, 'dates': dict({'src': SRC, 'acc': 'exact'}, **d)}


def _refused(lg):
    try:
        fport.league_dates(lg)
    except AssertionError as e:
        return str(e)
    return None


def test_realdates_field():
    if fport.league_dates({'key': 't', 'dates_from': 8}) is not None:
        return False, 'no field: not None'
    got = fport.league_dates(_lg(first='22/08', last='30/05+1'))
    if got != (61, 39):
        return False, f'ITA 22/08 - 30/05+1 = {got}, want (61, 39)'
    if fport.last_unit(_lg(first='22/08', last='30/05+1')) != 135:
        return False, 'last_unit != 135'
    within = fport.league_dates(_lg(first='01/08', last='30/05+1', acc='within', n=3))
    bad = {
        'no src': _lg(first='22/08', last='30/05+1', src=[]),
        'src not a URL': _lg(first='22/08', last='30/05+1', src=['lega serie a']),
        'acc unknown': _lg(first='22/08', last='30/05+1', acc='about'),
        'within without n': _lg(first='22/08', last='30/05+1', acc='within'),
        'first before 1 Aug (unit < 56)': _lg(first='24/07', last='30/05+1'),
        'first in the new year': _lg(first='10/01+1', last='30/05+1'),
        'last in the same year': _lg(first='22/08', last='20/12'),
        'last a year+ later': _lg(first='22/08', last='30/08+1'),
    }
    for name, lg in bad.items():
        if _refused(lg) is None:
            return False, f'{name}: accepted ({fport.league_dates(lg)})'
    return True, f"ITA (61, 39) / L 135, 'within' n 3 {within}, {len(bad)} bad fields refused, no field = None"


def test_realdates_supercup_weeks():
    lw = [61, 63, 65, 93, 103, 105, 135]
    cases = (
        ('template (lw None): unmoved', dict(date='22/12'), None, (93, 93)),
        ('real: mid-season 93 on a league day -> 94', dict(date='22/12'), lw, (94, 94)),
        ('real: two legs 103 / 105 -> 104 (+1) / 106 (+1)', dict(date='18/01+1', final_date='25/01+1'), lw, None),
        ('before_md1 58 < 61', dict(date='12/08', before_md1=True), lw, (58, 58)),
    )
    import split
    for name, d, w, want in cases:
        got = supercup.weeks(dict(d, key='t'), w)
        if want is None:
            w1, w2 = split.week_of(d['date']), split.week_of(d['final_date'])
            want = tuple(x if x not in lw else next(x + o for o in (1, -1, 2, -2) if x + o not in lw)
                         for x in (w1, w2))
        if got != want:
            return False, f'{name}: {got}, want {want}'
        if supercup.weeks(dict(d, key='t'), w, real=True) != (split.week_of(d['date']),
                                                              split.week_of(d.get('final_date') or d['date'])):
            return False, f'{name}: real=True moved'
    try:
        supercup.weeks({'key': 't', 'date': '22/08', 'before_md1': True}, lw)
        return False, 'before_md1 at MD1 (61) accepted'
    except AssertionError:
        pass
    return True, f'{len(cases)} entries: template unmoved, 93 -> 94, legs off league days, before_md1 kept / refused at MD1'


def _pack(world, cc):
    d = os.path.join(world, cc)
    pk = json.load(open(os.path.join(d, 'pack.json')))
    pk['dir'] = d
    return pk


def test_realdates_world():
    if not os.path.isdir(RD) or not os.path.isdir(RV):
        return True, f'SKIP: {RD} or {RV} missing'
    out = []
    for cc, (f, L) in WANT.items():
        lr, lv = fport._league(_pack(RD, cc)), fport._league(_pack(RV, cc))
        if fport.league_dates(lv) is not None:
            return False, f'{cc}: 43rv has a dates field'
        if fport.league_span(lv) != (56, 32) or fport.last_unit(lv) != 128:
            return False, f'{cc}: 43rv span {fport.league_span(lv)} (want the template (56, 32) / 128)'
        if fport.league_span(lr)[0] != f or fport.last_unit(lr) != L:
            return False, f'{cc}: rd span {fport.league_span(lr)} L {fport.last_unit(lr)}, want {f} / {L}'
        lw = supercup.lweeks(_pack(RD, cc))
        if lw[0] != f or lw[-1] != L:
            return False, f'{cc}: division-0 days {lw[0]}..{lw[-1]}, want {f}..{L}'
        out.append(f'{cc} {f}/{L}')
    nor = fport._league(_pack(RD, 'nor'))
    if fport.league_dates(nor) is not None or fport.last_unit(nor) != 128:
        return False, 'nor (control): not the template'
    return True, ', '.join(out) + '; nor (control) template 56/128; 43rv all template'


def test_realdates_no_literals():
    """design-stage1 section 1: no L_UNIT reader keeps its own 56 / 128 (the grep gate)"""
    import re
    bad = []
    for f in ('fpmlgate.py', 'supercup.py'):
        for i, line in enumerate(open(os.path.join(TOOLS, f)), 1):
            code = line.split('#')[0]
            if re.search(r'\bL_UNIT\s*=\s*\d', code) or re.search(r'last\s*==\s*128\b', code):
                bad.append(f'{f}:{i}')
    return (not bad), f'literal L_UNIT / 128: {bad}' if bad else 'fpmlgate / supercup: no literal L_UNIT or last == 128'


def test_realdates_order():
    """the build assert (MC 28-29/11): cup finals inside the season, season-end phases from L, friendlies before MD1 and
    the summer supercup. Reds: a cup struct ending 60 (= unit 156, past the next MD1 157 - room); an ITA summer
    supercup at 56 (01/08; the friendlies end at 58); the template (no 'dates') never checked"""
    if not os.path.isdir(RD) or not os.path.isdir(RV):
        return True, f'SKIP: {RD} or {RV} missing'
    for W in (RV, RD):
        for cc in list(WANT) + ['nor']:
            bad = fport.order_check(_pack(W, cc))
            if bad:
                return False, f'{os.path.basename(W)} {cc}: {bad}'
    keep = fport.cup_header_weeks
    try:
        fport.cup_header_weeks = lambda c=8, exe=None: (96, 60)
        red1 = fport.order_check(_pack(RD, 'ita'))
        none = fport.order_check(_pack(RV, 'ita'))
    finally:
        fport.cup_header_weeks = keep
    if len(red1) != 2 or not all('not inside the season' in r for r in red1) or none:
        return False, f'red cup: {red1}; template {none}'
    spec = json.load(open(supercup.DATA))
    spec['ita'] = dict(spec['ita'], date='01/08', before_md1=True)
    red2 = fport.order_check(_pack(RD, 'ita'), sc=spec)
    if len(red2) != 1 or 'friendlies [52, 54, 56, 58]' not in red2[0]:
        return False, f'red friendlies: {red2}'
    return True, f'43rv + rd x 6 countries sound; red cup: {red1[0]}; red friendlies: {red2[0]}'
