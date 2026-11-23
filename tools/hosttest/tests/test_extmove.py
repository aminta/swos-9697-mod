"""4.3 option C (MC 21/11 I1, B4): an extension club's promotion / relegation is seen by the season-end logic. gplay.c built natively, a planted
one-file pool table whose slot 0 sits at an EXTENSION global (EXT_BASE + 3) and is relegated (copy[g] = 1, slt[g] = 0): ri_season must see
the move (`moved`) and the RNG seed must include the ext range. With -DRI_EXT_LO / -DRI_EXT_N (the build's flags when ext packs exist) the
season end acts; red twin = the same source WITHOUT them (today's `g < 2000` bound): `moved` stays 0, nothing happens. Control: the same
season at a classic global acts in both builds."""
import ctypes
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_cd_dt as cd  # noqa: E402
import test_ripool_cross as rc  # noqa: E402

EXT_BASE, XN = 2620, 110
EXTF = [f'-DRI_EXT_LO={EXT_BASE}', f'-DRI_EXT_N={XN}']


def _season(tag, ext, base_g):
    """The hint_case season (row 2 relegated, out 12 in 101) with slot 0 at global base_g; returns RI_NMOVES."""
    rc.BASE_G = base_g
    L = rc.s7_lib(tag, extra=EXTF if ext else [])
    reg = rc.Reg([100, 11, 12, 50])
    reg.homes = {11: rc.FILE | 2 << 8, 12: rc.FILE | 2 << 8, 50: 102 | 7 << 8}
    rc.s7_hooks(L, reg)
    rc.plant(L, [], [101, 102, 10], 2)
    t = ctypes.create_string_buffer(rc.ri_table(), 256)
    slt = (ctypes.c_int8 * 2800)()
    copy = (ctypes.c_int8 * 2800)()
    copy[base_g + 2] = 1
    ctypes.c_int32.in_dll(L, 'RI_MGR').value = 99999
    L.ri_season.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_int, ctypes.c_void_p]
    L.ri_season(ctypes.addressof(t), ctypes.addressof(slt), ctypes.addressof(copy), rc.WORLD, None)
    return ctypes.c_int.in_dll(L, 'RI_NMOVES').value


def test_ext_move_seen():
    errs = []
    n_ext = _season('x1', True, EXT_BASE + 3)
    n_cls = _season('c1', False, 192)
    n_ctl = _season('x2', True, 192)
    if n_cls == 0:
        errs.append('control: a classic relegation did nothing (the harness sees no move)')
    if n_ctl != n_cls:
        errs.append(f'control: the ext build changes a classic season ({n_ctl} vs {n_cls})')
    if n_ext != n_cls:
        errs.append(f'ext club: {n_ext} moves, a classic club {n_cls}')
    return not errs, '; '.join(errs) or f'an ext club relegated at {EXT_BASE + 3 + 2} is seen: {n_ext} move(s), same as a classic club'


def test_ext_move_red_twin():
    n = _season('r1', False, EXT_BASE + 3)
    return n == 0, f'twin (no RI_EXT flags, today\'s g < 2000 bound): {n} moves, the ext relegation is invisible'
