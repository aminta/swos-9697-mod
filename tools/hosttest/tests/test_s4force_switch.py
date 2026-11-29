"""4.3 K_PORT slot-4 guard twin (MC 29/11): GP_S4FORCE / FPORT_NOS4 are test switches only: in modver TEST_VARS (a build with
them is labelled TEST) and BUILD_SWITCHES (buildrel clears them), and the default build compiles neither (GP_S4FORCE 0, no FP_NOS4)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)


def test_s4force_switch():
    import modver
    for v in ('GP_S4FORCE', 'FPORT_NOS4'):
        assert v in modver.TEST_VARS and v in modver.BUILD_SWITCHES, f'{v} not in modver TEST_VARS / BUILD_SWITCHES'
        old = os.environ.get(v)
        os.environ[v] = '1'
        try:
            assert modver.is_test(), f'{v} set but the build is not a test build'
        finally:
            if old is None:
                os.environ.pop(v)
            else:
                os.environ[v] = old
    g = open(os.path.join(TOOLS, 'gplay.c')).read()
    f = open(os.path.join(TOOLS, 'fpad.c')).read()
    assert '#define GP_S4FORCE 0' in g and 'FP_NOS4' in f and '#ifndef FP_NOS4' in f, 'defaults: guard in, force off'
    gp = open(os.path.join(TOOLS, 'gplay.py')).read()
    assert "GP_S4FORCE' or 0" in gp or "GP_S4FORCE') or 0" in gp, 'gplay.py: the switch is read from the environment only'
    return True, 'GP_S4FORCE / FPORT_NOS4 in TEST_VARS + BUILD_SWITCHES; default build = guard in, force 0'


if __name__ == '__main__':
    print(test_s4force_switch())
