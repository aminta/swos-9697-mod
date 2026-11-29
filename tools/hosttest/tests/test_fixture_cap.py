"""max_season fixtures (MC 29/11, W2627JUV): swostest.fixture_cap reads a save's <stem>.RECIPE.json, fixture_cap_hit is
world8485's per-step check. A fake step counter (world8485's stop loop): steps 1..99 run, the 100th stops with the
message. Red: the cap ignored (a save with no RECIPE / no max_season) never stops - the counter runs past 100."""
import json
import os
import sys
import tempfile

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)


def _run(cap, limit=300):
    import swostest as T
    n = 0
    while n < limit:                        # (world8485: capn[0] += 1 at every stop() call)
        n += 1
        if T.fixture_cap_hit(n, cap):
            return n
    return None


def _save(d, name, recipe):
    car = os.path.join(d, name + '.CAR')
    open(car, 'wb').write(b'\0' * 16)
    if recipe is not None:
        json.dump(recipe, open(os.path.join(d, name + '.RECIPE.json'), 'w'))
    return car


def test_fixture_cap_steps():
    import swostest as T
    with tempfile.TemporaryDirectory() as d:
        cap = T.fixture_cap(_save(d, 'W2627JUV', {'max_season': 1, 'max_steps': 100, 'why': 'pre-4.0 dev save'}))
        if cap is None or cap[0] != 100:
            return False, f'fixture_cap: {cap}'
        if cap[1] != 'invalid fixture past season 1 (pre-4.0 dev save): W2627JUV.CAR':
            return False, f'message {cap[1]!r}'
        hit = _run(cap)
        if hit != 100 or T.fixture_cap_hit(99, cap):
            return False, f'stopped at step {hit} (want 100; 99 must run)'
        dflt = T.fixture_cap(_save(d, 'DFLT', {'max_season': 1}))
        if dflt is None or dflt[0] != 100:
            return False, f'default max_steps: {dflt}'
    return True, 'steps 1..99 run, step 100 stops: ' + cap[1]


def test_fixture_cap_red_ignored():
    import swostest as T
    with tempfile.TemporaryDirectory() as d:
        for name, rec in (('PLAIN', None), ('NOFLAG', {'file': 'NOFLAG.CAR'}), ('BAD', 'x')):
            car = _save(d, name, None if rec == 'x' else rec)
            if rec == 'x':
                open(os.path.join(d, 'BAD.RECIPE.json'), 'w').write('{not json')
            cap = T.fixture_cap(car)
            if cap is not None or _run(cap) is not None:
                return False, f'{name}: cap {cap} (a normal save must never stop)'
    return True, 'no RECIPE / no max_season / broken RECIPE: no cap, the counter runs past 300'
