"""4.3 row 122 (Enzo; MC 27/11 condition: the idempotent guard + its red twin): a game-contest round is recorded in
CT_ED.f once. ct_s3out (gplay's gp_install, before slot 3 is reloaded) and ct_daily's .gk both call conti.c ct_gamein;
when the first already recorded the round, the second must change nothing. Native conti.c, the OFC + FIFA real data,
conti.test(win=True) with an NZ career club: after every ct_gamein the club's last recorded game-contest round (cup,
round) is put back into CT_SEG (kind 40h) and ct_gamein called again (nx none left, won): refused, CT_ED unchanged.
Red twin = the same source without the 'f has (cup, round)' lines: the same call records the round a second time.
Needs the private conti data (SKIP without it)."""
import contextlib
import ctypes
import io
import os
import shutil
import struct
import sys
import tempfile

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
import conti  # noqa: E402

CONFS = ['ofc', 'fifa']
GUARD = ('    for (int i = 0; i < CT_ED.nf; i++)  /* 4.3 row 122: (cup, round) recorded once (ct_s3out, then '
         'ct_daily\'s .gk) */\n        if (CT_ED.f[i].c == c && CT_ED.f[i].r == k) return 0;\n')


def _lib(red):
    if not red:
        return conti._native()
    d = tempfile.mkdtemp(prefix='s3once')
    os.mkdir(os.path.join(d, 'tools'))
    for f in os.listdir(TOOLS):
        p = os.path.join(TOOLS, f)
        if f.endswith(('.c', '.h')):
            shutil.copy(p, os.path.join(d, 'tools', f))
        elif os.path.isdir(p) and f == 'swce':
            shutil.copytree(p, os.path.join(d, 'tools', f))
    src = open(os.path.join(d, 'tools', 'conti.c')).read()
    assert src.count(GUARD) == 1, 'red twin: the guard not found once'
    open(os.path.join(d, 'tools', 'conti.c'), 'w').write(src.replace(GUARD, ''))
    root, conti.ROOT = conti.ROOT, d
    try:
        return conti._native()
    finally:
        conti.ROOT = root


def _play(L, mgr):
    lay = (ctypes.c_uint32 * 20).in_dll(L, 'CT_LAYOUT')
    o_league, NL = lay[3], lay[15]
    seg = (ctypes.c_ubyte * 72).in_dll(L, 'CT_SEG')
    ed = (ctypes.c_ubyte * 60).in_dll(L, 'CT_ED')
    got = []                                            # (step, refused, CT_ED.f unchanged)

    def hook(L_, names, step):
        if 'game contest' not in step or not ed[10]:
            return
        nf = ed[10]
        c, r = ed[12 + 3 * (nf - 1)], ed[13 + 3 * (nf - 1)]
        keep_seg, keep_ed = bytes(seg), bytes(ed)
        seg[0], seg[1], seg[2] = c, r, 0x40
        n = L.ct_gamein(0xFFFF, 0xFFFF, 1)
        got.append((step, n == 0, bytes(ed) == keep_ed))
        ctypes.memmove(seg, keep_seg, len(keep_seg))
        ctypes.memmove(ed, keep_ed, len(keep_ed))

    def pre(L_, b, clubs, season):                      # (the career club its league's champion: in the OCL)
        a = clubs[mgr - 1][1]
        tab = [struct.unpack_from('<H', b, o_league + 2 * (a * NL + l))[0] for l in range(NL)]
        tab = [mgr] + [x for x in tab if x != mgr][:NL - 1]
        for l, x in enumerate(tab):
            struct.pack_into('<H', b, o_league + 2 * (a * NL + l), x)

    with contextlib.redirect_stdout(io.StringIO()):
        conti.test(CONFS, seasons=4, L=L, pre=pre, hook=hook, win=True)
    return got


def test_conti_s3once():
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            spec, assocs, cups = conti.load(CONFS)
    except Exception as e:
        return True, f'SKIP: {e}'
    a = assocs.index('nzl')
    env = os.environ.get('CONTI_TEST_MANAGER')
    mgr = sum(18 for x in assocs[:a] if not x.startswith('g:')) + 1
    os.environ['CONTI_TEST_MANAGER'] = str(mgr)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            fix, red = _play(_lib(False), mgr), _play(_lib(True), mgr)
    finally:
        if env is None:
            os.environ.pop('CONTI_TEST_MANAGER')
        else:
            os.environ['CONTI_TEST_MANAGER'] = env
    bad = []
    if not fix:
        bad.append('no game-contest round recorded (no case)')
    bad += [f'fix: {s} recorded again' for s, refused, same in fix if not (refused and same)]
    dup = [s for s, refused, same in red if not refused and not same]
    if not dup:
        bad.append('red twin (no guard): no round recorded twice - the twin proves nothing')
    if bad:
        return False, '; '.join(bad[:6])
    return True, (f'{len(fix)} game-contest rounds over 3 seasons (OFC CL, NZ club, every game won): the repeated call '
                  f'refused, CT_ED unchanged; red (no guard) records {len(dup)}/{len(red)} again')


if __name__ == '__main__':
    print(test_conti_s3once())
