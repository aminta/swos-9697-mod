"""frview's link guard (MC 26/11): a TEST build whose gplay has no vc5 FV_GO / VC_VIEW (GPLAY_FORCE, any TEST_VARS switch,
a beta tag: tempmark.is_release False) skips frview, logged (the friendlies view as 4.2); a release / RC environment
never skips: frview.linkable() lets patch() run and its assert refuses the missing FV_GO. With FV_GO present every
build links."""
import os
import sys

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)

ENVS = (({}, True), ({'MODVER_TAG': 'RC2'}, True), ({'GPLAY_FORCE': '1'}, False), ({'MODVER_TAG': 'B11'}, False),
        ({'FRVIEW_NOWORK': '1'}, False))


def test_frview_guard():
    import contextlib
    import io
    import frnd
    import frview
    import gplay
    saved_env, saved_gl, saved_fl = dict(os.environ), dict(gplay.LABELS), dict(frnd.LABELS)
    keys = {k for e, _ in ENVS for k in e} | {'MODVER_TAG', 'HOSTTEST_SYMS'}
    try:
        n = 0
        for env, rel in ENVS:
            for k in keys:
                os.environ.pop(k, None)
            os.environ.update(env)
            gplay.LABELS.clear()
            gplay.LABELS.update(FV_GO=1, VC_VIEW=2)
            if not frview.linkable():
                return False, f'{env}: FV_GO present, frview skipped'
            gplay.LABELS.clear()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ok = frview.linkable()
            if ok != rel:
                return False, f'{env}: FV_GO absent, linkable {ok} (want {rel}: a release never skips)'
            if not rel and 'frview skipped' not in out.getvalue():
                return False, f'{env}: the skip not logged'
            if rel:                                     # (the release path: patch() refuses the missing FV_GO)
                frnd.LABELS.update(FR_FG=1, FR_BUF=2)
                try:
                    frview.patch(None, 0, 0)
                    return False, f'{env}: patch() without FV_GO did not assert'
                except AssertionError as e:
                    if 'FV_GO' not in str(e):
                        return False, f'{env}: patch() asserted something else: {e}'
            n += 1
        return True, f'{n} environments: FV_GO present links in all; absent: test builds skip (logged), release / RC assert'
    finally:
        os.environ.clear()
        os.environ.update(saved_env)
        gplay.LABELS.clear()
        gplay.LABELS.update(saved_gl)
        frnd.LABELS.clear()
        frnd.LABELS.update(saved_fl)
