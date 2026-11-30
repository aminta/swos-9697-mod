"""KC50_NOFLOOR is test-only (MC 28/11): kc50.floor refuses it in a release build (no MODVER_TAG), the release recipe
clears it (modver.BUILD_SWITCHES, not RELEASE_ON), and without it the 512-B floor holds. Red twin: the same NOFLOOR with
MODVER_TAG=TEST passes - the refusal comes from the release check, nothing else."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', '..')))


def _try(env, lim, end):
    import kc50
    keep = {k: os.environ.get(k) for k in set(env) | {'MODVER_TAG'}}
    try:
        for k in keep:
            os.environ.pop(k, None)
        os.environ.update(env)
        kc50.floor(lim, end)
        return 'ok'
    except AssertionError as e:
        return 'refused: ' + str(e)[:60]
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_kc50_nofloor():
    import modver
    bad = []
    if 'KC50_NOFLOOR' not in modver.BUILD_SWITCHES or 'KC50_NOFLOOR' in getattr(modver, 'RELEASE_ON', ()):
        bad.append('KC50_NOFLOOR: not a BUILD_SWITCH the release recipe clears')
    lim = 0x2FF00
    cases = [({}, lim - 512, 'ok'), ({}, lim - 511, 'refused'),
             ({'KC50_NOFLOOR': '1'}, lim - 100, 'refused'),                             # (a release: refused)
             ({'KC50_NOFLOOR': '1', 'MODVER_TAG': 'TEST'}, lim - 100, 'ok')]            # (red twin: a test build)
    for env, end, want in cases:
        got = _try(env, lim, end)
        if not got.startswith(want):
            bad.append(f'{env} end {lim - end} B left: {got}, want {want}')
    if bad:
        return False, '; '.join(bad)
    return True, 'floor 512 holds; NOFLOOR in a release (no MODVER_TAG) refused, cleared by the release recipe; red twin: NOFLOOR + MODVER_TAG=TEST passes'
