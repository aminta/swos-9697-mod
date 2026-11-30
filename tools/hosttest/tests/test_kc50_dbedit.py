"""KC50 requires DBEDIT (MC 29/11): kc50 step 1 writes db_ovl's DBO_KCPROBE (dbedx.py, DBEDIT=1 only), so KC50=1 without
DBEDIT=1 must stop at kc50.prepare / kc50.patch with that message, not later with a bare KeyError. Red twin: the same
check with DBEDIT=1 passes - the refusal comes from the DBEDIT test, nothing else."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', '..')))


def _try(env, fn):
    keep = {k: os.environ.get(k) for k in ('KC50', 'DBEDIT')}
    try:
        for k in keep:
            os.environ.pop(k, None)
        os.environ.update(env)
        fn()
        return 'ok'
    except AssertionError as e:
        return 'refused: ' + str(e)
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_kc50_dbedit():
    import kc50
    bad = []
    cases = [({'KC50': '1'}, 'refused: KC50 requires DBEDIT'),
             ({'KC50': '1', 'DBEDIT': '1'}, 'ok')]                                 # (red twin)
    for env, want in cases:
        got = _try(env, kc50.need_dbedit)
        if not got.startswith(want):
            bad.append(f'need_dbedit {env}: {got}, want {want}')
    # patch() refuses before touching p (KC50 alone); KC50 off is a no-op that never asks for DBEDIT
    got = _try({'KC50': '1'}, lambda: kc50.patch(None, '/nonexistent'))
    if not got.startswith('refused: KC50 requires DBEDIT'):
        bad.append(f'patch KC50 alone: {got}')
    got = _try({}, lambda: kc50.patch(None, '/nonexistent'))
    if got != 'ok':
        bad.append(f'patch KC50 off: {got}')
    if bad:
        return False, '; '.join(bad)
    return True, 'KC50=1 without DBEDIT refused with "KC50 requires DBEDIT" (need_dbedit, patch); red twin KC50+DBEDIT passes; KC50 off no-op'
