"""obj3 low chain floor (MC 29/11, row 23 item 5 case A): LT3_AT - st_end >= 256 B in a release exe, >= 64 B in a build
with a test switch (modver.is_test()). Red twin: a release-shaped build at 255 B FAILs; a test build at 64 passes, at 63
fails; the switch decides through modver.is_test() (BPLACE_FORCE = the build that sits at 205 B)."""
import os
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
import modver  # noqa: E402
import patch  # noqa: E402


def test_obj3_floor_release_256():
    assert patch.lt3_room_ok(256, False)
    assert not patch.lt3_room_ok(255, False)            # the red twin: a release-shaped build at 255 FAILs
    return True, 'release: 256 ok, 255 FAILs'


def test_obj3_floor_test_64():
    assert patch.lt3_room_ok(64, True)
    assert patch.lt3_room_ok(205, True)                 # etp / etx / BPLACE_FORCE builds (205 B on 43-int)
    assert not patch.lt3_room_ok(63, True)
    return True, 'test build: 64 / 205 ok, 63 FAILs'


def test_obj3_floor_switch():
    keep = {k: os.environ.pop(k) for k in list(os.environ) if k in modver.TEST_VARS or k.endswith('_FORCE')}
    try:
        assert not modver.is_test() and not patch.lt3_room_ok(205, modver.is_test())
        os.environ['BPLACE_FORCE'] = '1'
        assert modver.is_test() and patch.lt3_room_ok(205, modver.is_test())
        return True, 'no switch: 205 FAILs; BPLACE_FORCE=1: 205 ok'
    finally:
        os.environ.pop('BPLACE_FORCE', None)
        os.environ.update(keep)
