"""4.3 backlog rows 122/123 (Enzo 25/11, internal/handoff/enzo-ic-ocl-diag.md): the OFC / AFC / CONCACAF champions-cup
holder plays the Intercontinental AND its own cup the next season (conti.c access(): a place in a holders' cup / round -
holders_cup() - no longer marks the club as in, so its league place in its own cup stays its own). Native conti.c, the
6 confederations' real data, conti.test(win=True): the career club (an NZ club, NZ champion every season, every game
won) and the CPU holders of the ACLE / CCC (made their league's champion each season, found season by season - a
holder is known only once the edition before has ended).
(a) seasons 2..4: the OCL holder (the career club), the ACLE and CCC holders (CPU clubs) are entrants of their own cup
    AND of the IC; red twin = the same source with the 4.2 line (`taken[k] = 1;` for every holder place): the
    alternation comes back (a holder missing from its own cup);
(b) CONMEBOL / CAF holders unchanged: CONMEBOL + CAF + FIFA alone (no OFC / AFC / CONCACAF, whose different entrants
    would move the shared random draws), CPU clubs only, random results, 6 seasons: CT_OUT and CT_ST after every season
    byte-identical, fix vs red.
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

CONFS = ['conmebol', 'concacaf', 'afc', 'caf', 'ofc', 'fifa']
FIX = 'if (!holders_cup(e[1], e[2] & 0x1F)) taken[k] = 1;'
SEASONS = 4


def _lib(red):
    if not red:
        return conti._native()
    d = tempfile.mkdtemp(prefix='icocl')
    os.mkdir(os.path.join(d, 'tools'))
    for f in os.listdir(TOOLS):                         # (the C sources and their include dirs: ctdraw.c's swce/)
        p = os.path.join(TOOLS, f)
        if f.endswith(('.c', '.h')):
            shutil.copy(p, os.path.join(d, 'tools', f))
        elif os.path.isdir(p) and f == 'swce':
            shutil.copytree(p, os.path.join(d, 'tools', f))
    src = open(os.path.join(d, 'tools', 'conti.c')).read()
    assert src.count(FIX) == 1, 'red twin: the fix line not found once'
    open(os.path.join(d, 'tools', 'conti.c'), 'w').write(src.replace(FIX, 'taken[k] = 1;'))
    root, conti.ROOT = conti.ROOT, d
    try:
        return conti._native()
    finally:
        conti.ROOT = root


def _play(L, cups, mgr, forced):
    """one conti.test run; forced[season] = club ids made their league's champion. -> per season (from 1): the holders
    (CT_ST, every cup) and the entrants (club ids, every cup) at the season's start"""
    lay = (ctypes.c_uint32 * 20).in_dll(L, 'CT_LAYOUT')
    s_in, s_st, s_out = lay[0], lay[1], lay[2]
    o_league, o_club, o_nent, o_ent = lay[3], lay[7], lay[11], lay[12]
    NL, NRD, NE = lay[15], lay[18], lay[19]
    out = []

    def ents():
        o, ib = bytes((ctypes.c_ubyte * s_out).in_dll(L, 'CT_OUT')), bytes((ctypes.c_ubyte * s_in).in_dll(L, 'CT_IN'))
        ent = []
        for c in range(len(cups)):
            ids = []
            for r in range(NRD):
                n = o[o_nent + c * NRD + r]
                ids += [struct.unpack_from('<H', ib, o_club + 12 * (x - 1))[0] if x else 0
                        for x in struct.unpack_from(f'<{n}H', o, o_ent + 2 * (c * NRD * NE + r * NE))]
            ent.append(ids)
        return ent

    def pre(L_, b, clubs, season):
        if season:                                      # (CT_OUT complete only once the season's games are over: the
            out[season - 1][1][:] = ents()             #  entrants of season - 1, read before this season end)
        for cid in [clubs[mgr - 1][0]] + forced.get(season, []):
            i = next((i for i, c in enumerate(clubs) if c[0] == cid), None)
            if i is None:
                continue
            a = clubs[i][1]
            tab = [struct.unpack_from('<H', b, o_league + 2 * (a * NL + l))[0] for l in range(NL)]
            tab = [i + 1] + [x for x in tab if x != i + 1][:NL - 1]
            for l, x in enumerate(tab):
                struct.pack_into('<H', b, o_league + 2 * (a * NL + l), x)

    def hook(L_, names, step):
        if step.endswith('start'):
            st = bytes((ctypes.c_ubyte * s_st).in_dll(L, 'CT_ST'))
            out.append(([struct.unpack_from('<H', st, 4 + 12 * c)[0] for c in range(len(cups))], []))

    with contextlib.redirect_stdout(io.StringIO()):
        conti.test(CONFS, seasons=SEASONS + 1, L=L, pre=pre, hook=hook, win=True)
    return out[:SEASONS]


def _seasons(cups, mgr, own):
    """the forced champions found season by season: the holders at season N's start become champions in season N (a fresh
    library each run: CT_ST / the edition live on in a library between conti.test runs)"""
    forced = {}
    for n in range(1, SEASONS):
        res = _play(_lib(False), cups, mgr, forced)
        forced[n] = [res[n][0][c] for c in own if res[n][0][c] not in (0, 0xFFFF)]
    return _play(_lib(False), cups, mgr, forced), forced


def _raw(L, confs, seasons):
    """(b): CT_OUT + CT_ST after every season (no career club, random results)"""
    lay = (ctypes.c_uint32 * 20).in_dll(L, 'CT_LAYOUT')
    s_st, s_out = lay[1], lay[2]
    got = []

    def pre(L_, b, clubs, season):
        got.append(bytes((ctypes.c_ubyte * s_out).in_dll(L, 'CT_OUT')) + bytes((ctypes.c_ubyte * s_st).in_dll(L, 'CT_ST')))

    with contextlib.redirect_stdout(io.StringIO()):
        conti.test(confs, seasons=seasons + 1, L=L, pre=pre)
    return got


def test_conti_icocl():
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            spec, assocs, cups = conti.load(CONFS)
    except Exception as e:                                  # (no private data: internal/conti)
        return True, f'SKIP: {e}'
    cno = {k: c for c, (f, k) in enumerate(cups)}
    own = [cno['ocl'], cno['acle'], cno['ccc']]
    ic = cno['ic']
    a = assocs.index('nzl')
    mgr = sum(18 for x in assocs[:a] if not x.startswith('g:')) + 1
    env = os.environ.get('CONTI_TEST_MANAGER')
    os.environ['CONTI_TEST_MANAGER'] = str(mgr)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            fix, forced = _seasons(cups, mgr, own)
            red = _play(_lib(True), cups, mgr, forced)
    finally:
        if env is None:
            os.environ.pop('CONTI_TEST_MANAGER')
        else:
            os.environ['CONTI_TEST_MANAGER'] = env
    bad, seen, miss_red = [], [], []
    mid = (100 + a) | 0 << 8                                # (club 1 of NZ: conti.test's ids, (100 + assoc) | k << 8)
    for n in range(1, SEASONS):
        hold, ent = fix[n]
        for c in own:
            h = hold[c]
            if h in (0, 0xFFFF):
                bad.append(f's{n + 1} {cups[c][1]}: no holder')
                continue
            seen.append(f's{n + 1} {cups[c][1]} {h:#06x}{" (career)" if h == mid else ""}')
            if h not in ent[c] or h not in ent[ic]:
                bad.append(f's{n + 1} {cups[c][1]} holder {h:#x}: own cup {h in ent[c]}, IC {h in ent[ic]}')
        rh, re_ = red[n]
        miss_red += [f's{n + 1} {cups[c][1]}' for c in own if rh[c] not in (0, 0xFFFF) and rh[c] not in re_[c]]
    if not any(h.endswith('(career)') for h in seen):
        bad.append('the career club never held the OCL (no case for (a))')
    if not miss_red:
        bad.append('red twin (4.2 access): no holder missing from its own cup - the twin proves nothing')
    os.environ.pop('CONTI_TEST_MANAGER', None)
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            bf = _raw(_lib(False), ['conmebol', 'caf', 'fifa'], 6)
            br = _raw(_lib(True), ['conmebol', 'caf', 'fifa'], 6)
    finally:
        if env is not None:
            os.environ['CONTI_TEST_MANAGER'] = env
    diff = [n for n in range(len(bf)) if bf[n] != br[n]]
    if len(bf) != 7 or diff or len(set(bf)) < 3:
        bad.append(f'(b) CONMEBOL / CAF (+ FIFA) not identical to the 4.2 access: seasons {diff} of {len(bf)}')
    if bad:
        return False, '; '.join(bad)
    return True, (f'(a) {SEASONS - 1} seasons: OCL / ACLE / CCC holders in their own cup AND the IC: {", ".join(seen)}; '
                  f'red (4.2 access) misses {", ".join(miss_red)}; (b) CONMEBOL + CAF + FIFA, 6 seasons: CT_OUT + CT_ST '
                  f'byte-identical to the 4.2 access')


if __name__ == '__main__':
    print(test_conti_icocl())
