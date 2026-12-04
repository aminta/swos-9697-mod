"""4.3 43-deciderfix (MC 308 / 319 / 322, Mercato's decider-lastday-43): a Serie D girone A decider played as the career
calendar's LAST career day - its then_build target (dA_playoff after dA_title, dA_playout after dA_reltie) was never
built (set_pend's "week after" advance never came) and the season end simulated it with the career club in it.
In the game (DOSBox decider_lastday, hook probe c/DLDfix7-runsB): after the decider's result only ONE calendar advance
runs (gp_adv), then the career menu, then FINISH SEASON straight to the season end - no gp_lend / gp_pre / gp_fin. So:
  - gplay.c gp_rec_c: the final with no later career day in the calendar (cal_later 0) -> pend due at THIS advance
    (pweek = the decider's week); with a later career day (the 4.0 Trofeo rule) -> the week after, as before;
  - gplay.c gp_build_c -> dec_apply: ko[0] a decided 'decider' -> its winner takes the loser's better place in GP_IN.t
    before the target is built (gp_setup's table is the game's, the decider's winner still below: run B's career club,
    winner of the 15 / 16 decider, was left out of the play-out).
gplay.c built natively (as test_gplay_thtfix), the spec from gplay.compile_spec on world5tm-43rx's ita pack, the career
calendar a real stub (count word at -4, entries slot / week / len / byte 4 / byte 6), per pair the career club winning
from EITHER place:
- green last day: gp_rec_c -> pend = target + 1, pweek = the decider's week; gp_adv_c at that week -> the target;
  gp_build_c -> GP_IN.pi[0] = the target, the career club among its entrants, pend 0.
- Trofeo twin (a later career day in the calendar): pweek = the week after; gp_adv_c at the decider's week -> 0 (pend
  kept); at the week after -> the target, built with the career club.
- red twin, the reference gplay.c (REF_COMMIT f963e2b): last day -> pweek the week after, gp_adv_c at the decider's week 0
  (no later advance: never due); built anyway at the week after (as a later advance would), the career club that won
  from the lower place is NOT among the target's entrants (the run B defect)."""
import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
FLAGS = ['-DGP_S3SKIP=1', '-DGP_S7=0', '-DSS_NB=1', '-DGP_FORCE=0', '-DGP_SPST=0', '-DGP_SPGRP=0',
         '-DGP_SPPRE=0', '-DGP_SPMAGIC=0']
REF_COMMIT = os.environ.get('DLDFIX_REF', 'f963e2b')
PREV_COMMIT = os.environ.get('DLDFIX_PREV', 'e61aaab')      # (43-deciderfix's first claim: no season-end record)
PACK = os.path.join(os.path.expanduser('~'), 'swos-mod', 'internal', 'world2526', 'world5tm-43rx', 'ita', 'pack.json')
F, DIV, SEAS, WEEK = 102, 5, 7, 130
PAIRS = (('dA_title', 'dA_playoff', 1, 2, 'loser'), ('dA_reltie', 'dA_playout', 15, 16, 'winner'))   # (source, target,
                                        # its two places, the decider's club the target takes: the title decider's
                                        # loser plays the play-off, the relegation decider's winner the play-out)
CAL = ('unsigned char cal_pre[4] __attribute__((section("__DATA,__calx"), aligned(4)));\n'   # (GP_S4CAL: its
       'unsigned char GP_S4CAL[4092] __attribute__((section("__DATA,__calx")));\n'           # count word at -4:
       'unsigned short GP_S4CUR;\n'
       'struct cup_view;\nint cup_rule(struct cup_view *v) { return -1; }\n')   # (cuprule.c, obj4: no cup place here)                     # adjacent in one section, checked at run time)


def _cc(d, srcs, out, shared=True):
    cmd = ['cc'] + (['-shared', '-fPIC'] if shared else []) + ['-O1', '-w', '-I', TOOLS] + FLAGS + ['-o', out] + srcs
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:                    # (the glue's tables, defined in asm in the exe: zeroed stubs here)
        und = sorted(set(re.findall(r'"_(\w+)", referenced from', r.stderr)))
        if not und:
            raise RuntimeError(r.stderr[-600:])
        stub = out + '.stub.c'
        open(stub, 'w').write(''.join(f'unsigned char {n}[65536];\n' for n in und))
        r = subprocess.run(cmd + [stub], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-600:])


def _lib(d, src_text, tag):
    src, cal, lib = (os.path.join(d, f'{n}{tag}{x}') for n, x in (('g', '.c'), ('cal', '.c'), ('g', '.dylib')))
    open(src, 'w').write(src_text)
    open(cal, 'w').write(CAL)
    _cc(d, [src, cal], lib)
    return ctypes.CDLL(lib)


FIELDS = (('nd', 'gp_in', 'nd'), ('n', 'gp_in', 'n'), ('t', 'gp_in', 't'), ('spec', 'gp_in', 'spec'),
          ('mgr', 'gp_in', 'mgr'), ('week', 'gp_in', 'week'), ('mdiv', 'gp_in', 'mdiv'), ('gtype', 'gp_in', 'gtype'),
          ('pi', 'gp_in', 'pi'), ('pend', 'gp_state', 'pend'), ('pweek', 'gp_state', 'pweek'), ('ko', 'gp_state', 'ko'),
          ('kn', 'gp_ko', 'n'), ('kteam', 'gp_ko', 'team'), ('kpi', 'gp_ko', 'pi'))


def _offs(d):
    """struct field offsets / sizes from the source (a probe compiled with the same flags)"""
    probe = os.path.join(d, 'probe.c')
    fs = ''.join(f'(int)__builtin_offsetof(struct {s},{f}),' for _k, s, f in FIELDS)
    open(probe, 'w').write('#define main gplay_main_unused\n#include "gplay.c"\n#undef main\n#include <stdio.h>\n'
                           'int main(void){int v[]={' + fs + '(int)sizeof(struct gp_in),(int)sizeof(struct gp_state)};'
                           'for(unsigned i=0;i<sizeof v/sizeof*v;i++)printf("%d ",v[i]);return 0;}\n')
    cal = os.path.join(d, 'calp.c')
    open(cal, 'w').write(CAL)
    exe = os.path.join(d, 'probe')
    _cc(d, [probe, cal], exe, shared=False)
    v = [int(x) for x in subprocess.run([exe], capture_output=True, text=True, check=True).stdout.split()]
    return dict(zip([k for k, _s, _f in FIELDS] + ['szin', 'szst'], v))


class Run:
    def __init__(self, L, O, spec, th):
        self.L, self.O = L, O
        self.keep = (ctypes.create_string_buffer(spec, len(spec)), ctypes.create_string_buffer(th, len(th)),
                     ctypes.create_string_buffer(12 * 64))   # (GP_NM: zeroed names, 3 dd per play-off)
        self.gin = ctypes.addressof(ctypes.c_uint8.in_dll(L, 'GP_IN'))
        self.gst = ctypes.addressof(ctypes.c_uint8.in_dll(L, 'GP_ST'))

    def b(self, base, off, n=1, v=None):
        x = {1: ctypes.c_uint8, 2: ctypes.c_uint16, 8: ctypes.c_uint64}[n].from_address(base + off)
        if v is not None:
            x.value = v
        return x.value

    def st(self):
        return self.b(self.gst, self.O['pend']), self.b(self.gst, self.O['pweek'])

    def ko0(self):
        """ko[0]: its play-off index, its entrants' team words"""
        k = self.gst + self.O['ko']
        return self.b(k, self.O['kpi']), [self.b(k, self.O['kteam'] + 2 * i, 2) for i in range(self.b(k, self.O['kn']))]

    def table(self, places):
        """the league's final tables as the game has them (the league end's capture, the season end's gp_cap again)"""
        g, O = self.gin, self.O
        for dv in range(6):
            self.b(g, O['n'] + dv, 1, 18)
            for k in range(18):         # (gp_row: team, glob, won, gf, ga, pts - 12 B; the tie's two clubs level on points)
                r = g + O['t'] + (dv * 32 + k) * 12
                ctypes.c_uint16.from_address(r).value = (F + dv) | k << 8
                ctypes.c_uint16.from_address(r + 2).value = 100 * dv + k
                pts = 80 - 3 * k if k + 1 not in places else 80 - 3 * (places[0] - 1)
                ctypes.c_uint16.from_address(r + 10).value = pts

    def order(self, places):
        """the career division's rows at the two places: their team words"""
        return [self.b(self.gin, self.O['t'] + (DIV * 32 + p - 1) * 12, 2) for p in places]

    def setup(self, places, mgr_place, later):
        L, O, g = self.L, self.O, self.gin
        ctypes.memset(g, 0, O['szin'])
        ctypes.memset(self.gst, 0, O['szst'])
        self.b(g, O['nd'], 1, 6)
        self.table(places)
        ctypes.c_uint64.from_address(g + O['spec']).value = ctypes.addressof(self.keep[0])
        mgr = (F + DIV) | (mgr_place - 1) << 8
        self.b(g, O['mgr'], 2, mgr)
        self.b(g, O['week'], 2, WEEK)
        self.b(g, O['mdiv'], 1, DIV)
        self.b(g, O['gtype'], 1, 4)
        ctypes.c_uint8.in_dll(L, 'GP_SEAS').value = SEAS
        ctypes.c_uint16.in_dll(L, 'GP_MGR').value = mgr
        ctypes.c_void_p.in_dll(L, 'GP_TH').value = ctypes.addressof(self.keep[1])
        ctypes.c_void_p.in_dll(L, 'GP_NM').value = ctypes.addressof(self.keep[2])
        cal = ctypes.c_uint8.in_dll(L, 'cal_pre')         # (the career calendar: the decider's day current; a
        assert ctypes.addressof(ctypes.c_uint8.in_dll(L, 'GP_S4CAL')) == ctypes.addressof(cal) + 4, 'calendar stub layout'
        ents = [bytes((4, WEEK + 1, 8, 0, 0, 0, 1, 0))]       # later career day - a league / cup match - or none)
        if later:
            ents.append(bytes((0, WEEK + 2, 8, 0, 0, 0, 1, 0)))
        raw = len(ents).to_bytes(2, 'little') + b'\0\0' + b''.join(ents) + bytes(8)
        ctypes.memmove(ctypes.addressof(cal), raw, len(raw))
        ctypes.c_uint16.in_dll(L, 'GP_S4CUR').value = 0
        return mgr


def _chain(L, O, spec, th, places, mgr_place, later):
    """-> (pend, pweek after the decider; [(week, gp_adv_c)] until due; ko[0] after gp_build_c; mgr)"""
    R = Run(L, O, spec, th)
    mgr = R.setup(places, mgr_place, later)
    other = (F + DIV) | ((places[1] if mgr_place == places[0] else places[0]) - 1) << 8
    assert L.gp_need() and L.gp_lend_c() & 1, 'the decider built'
    wk = ctypes.c_uint32.in_dll(L, 'GP_WK')
    wk.value = WEEK + 1                 # (the decider's day: the league's last week + 1)
    ctypes.c_uint32.in_dll(L, 'GP_K').value = 0
    ctypes.c_uint16.in_dll(L, 'GP_A').value = mgr
    ctypes.c_uint16.in_dll(L, 'GP_B').value = other
    ctypes.c_uint32.in_dll(L, 'GP_W').value = 0     # (the career club wins)
    L.gp_rec_c()
    p = R.st()
    advs, t = [], 0
    for w in (WEEK + 1, WEEK + 2):
        wk.value = w
        t = L.gp_adv_c()
        advs.append((w, t))
        if t:
            break
    ko = end = None
    if t:
        ctypes.c_uint32.in_dll(L, 'GP_BPIC').value = t - 1
        L.gp_build_c()
        ko = (R.b(R.gin, O['pi']),) + R.ko0() + (R.st()[0],)
        if hasattr(L, 'gp_season'):     # (MC 337: the season end - gp_cap recaptures every table from the game's own
            R.table(places)             # (the decider never swapped there), gp_end: gp_played_c then gp_season)
            L.gp_played_c()
            L.gp_season()
            end = R.order(places)
    return p, advs, ko, mgr, other, end


def test_gplay_lastday():
    if not os.path.exists(PACK):
        return None, f'SKIP: {PACK} missing'
    import gplay
    j = json.load(open(PACK))
    c = next(c for c in j['competitions'] if any(p.get('key') == 'dA_title' for p in c.get('ko_playoffs') or []))
    pos = c['ko_playoffs']
    keys = [p.get('key') for p in pos]
    spec = gplay.compile_spec(pos, len(c.get('divisions') or []))
    th = gplay.THEN[spec]
    d = tempfile.mkdtemp(prefix='dldlast')
    fixed = open(os.path.join(TOOLS, 'gplay.c')).read()
    ref = subprocess.run(['git', '-C', TOOLS, 'show', f'{REF_COMMIT}:tools/gplay.c'], capture_output=True, text=True,
                         check=True).stdout
    assert 'cal_later' in fixed and 'cal_later' not in ref, 'the reference / fixed gplay.c'
    open(os.path.join(d, 'gplay.c'), 'w').write(fixed)
    O = _offs(d)
    Lf, Lr = _lib(d, fixed, 'fix'), _lib(d, ref, 'ref')
    bad, rep, red = [], [], []
    for src, tgt, pa, pb, side in PAIRS:
        ti = keys.index(tgt)
        for mp in (pa, pb):             # (the career club winning from the better place / from the lower one)
            for later in (False, True):
                p, advs, ko, mgr, oth, end = _chain(Lf, O, spec, th, (pa, pb), mp, later)
                want = mgr if side == 'winner' else oth
                due = WEEK + 2 if later else WEEK + 1
                name = f'{src} won from {mp}{" + a later career day (Trofeo)" if later else " (last day)"}'
                if p != (ti + 1, due):
                    bad.append(f'{name}: pend / pweek {p}, want {(ti + 1, due)}')
                if advs[-1] != (due, ti + 1) or any(t for _w, t in advs[:-1]):
                    bad.append(f'{name}: gp_adv_c {advs}, want due at {due} only')
                if not ko or ko[0] != ti or ko[1] != ti or want not in ko[2] or ko[3] != 0 or \
                        (mgr if want == oth else oth) in ko[2]:
                    bad.append(f'{name}: built {ko}, want pi {ti} with the decider\'s {side} {want:#x} (not the other), pend 0')
                if end != [mgr, oth]:           # (the career club won: the better of the two places at the season end)
                    bad.append(f'{name}: season end order at places {pa} / {pb}: {[hex(x) for x in end or []]}, want the '
                               f'winner {mgr:#x} above the loser {oth:#x}')
            p, advs, ko, mgr, oth, _e = _chain(Lr, O, spec, th, (pa, pb), mp, False)
            want = mgr if side == 'winner' else oth
            if p != (ti + 1, WEEK + 2) or advs[0] != (WEEK + 1, 0):
                bad.append(f'red ref {src} from {mp}: {p} {advs} (want the week after, 0 at the decider\'s week)')
            if mp == pb and ko and want not in ko[2]:
                red.append(f'{src}')
        rep.append(f'{src}->{tgt}')
    Lp = _lib(d, subprocess.run(['git', '-C', TOOLS, 'show', f'{PREV_COMMIT}:tools/gplay.c'], capture_output=True,
                                text=True, check=True).stdout, 'prev')
    prev = []                           # (MC 337 red: e61aaab built the target, the season end decided the decider again)
    for src, tgt, pa, pb, side in PAIRS:
        for mp in (pa, pb):
            *_x, mgr, oth, end = _chain(Lp, O, spec, th, (pa, pb), mp, False)
            if end != [mgr, oth]:
                prev.append(f'{src} from {mp}')
    if not prev:
        bad.append(f'red {PREV_COMMIT}: the season end kept every decider\'s result (want at least one re-decided)')
    if red != ['dA_title', 'dA_reltie']:   # (the run B defect: the lower-place winner's decider read in the old order)
        bad.append(f'red ref: the target missed its decider club only for {red} (want both)')
    assert not bad, bad
    return True, (f'{" / ".join(rep)} (world5tm-43rx pack), the career club winning from either place: last day -> due '
                  f'at the decider\'s own advance, built with the club, pend 0; a later career day (Trofeo twin) -> the '
                  f'week after, then built; the target takes the title decider\'s loser / the relegation decider\'s winner; '
                  f'red ref {REF_COMMIT}: never due at the last day, and a lower-place winner\'s decider read in the old '
                  f'order ({", ".join(red)}); the season end keeps the played decider (winner above loser) - red {PREV_COMMIT}: '
                  f'decided again ({", ".join(prev)})')


if __name__ == '__main__':
    print(test_gplay_lastday())
