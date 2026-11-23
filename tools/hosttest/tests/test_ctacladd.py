"""43-acladd (backlog-43 world_conti_drop_acl_add, MC 23/11): conti.c force_in's cross mode (CONTI_FORCE '<cup>:<round>+')
and conti's obj1 band floor.
- test_ctacladd_cross: native conti.c, a Japanese career club forced into the ACL Two groups in a West entrant's
  place - CT_SDRAW_ERR rc 5 ('halves') every run, field clean (ctfield cross); red twin: plain acl2:groups, ERR 0.
- test_ctacladd_floor: conti.room_check keeps >= 512 B in the band (1,511 B measured on IT after +304 B); red twin:
  a fake +1,100 B (411 B left) and floor - 1 FAIL."""
import contextlib
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def test_ctacladd_cross():
    import ctfield
    f = io.StringIO()
    try:
        with contextlib.redirect_stdout(f):
            ctfield.test_field_cross()
    except AssertionError as e:
        return False, f'{e}; {f.getvalue()[-300:]}'
    lines = [x for x in f.getvalue().splitlines() if x.startswith('acl2:groups')]
    return True, f'{len(lines)} runs: ' + '; '.join(x.split(':', 1)[1].strip() for x in lines[:2]) + ' ...'


def test_ctacladd_floor():
    import conti
    f = io.StringIO()
    try:
        with contextlib.redirect_stdout(f):
            conti.test_room_floor()
    except AssertionError as e:
        return False, str(e)
    return True, f.getvalue().strip()
