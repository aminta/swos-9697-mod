"""DIFF_TRACE link test (MC 26/11; Convergence's finding): a DIFF_TRACE build on the release recipe's packs links.
- world build (buildrel.sh's SEASON_PACKS of world5tm-43 + RELEASE_ON + MODVER_TAG=BETA, IT CD): lp36's league phase hooks
  InitializeInGameTeamsAndStartGame's `mov eax, [A1]; mov [gameTeam1], eax` (lp_game) and removes its +1 / +6 fixups, so
  difficulty's gameTeam1 / gameTeam2 finder (DIFF_TRACE only) asserted in lepatch _find; it now takes gameTeam1 from
  lp36's GAMET1. The build must link, and difficulty.SYMS GT1 / GT2 must equal a no-world DIFF_TRACE build's (the same
  dseg words read from the unhooked site).
- red twin: the world build with lp36's GAMET1 label dropped (DT_NO_GAMET1, this test's own hook) fails the finder's
  assert (the 26/11 failure) - the fix, not a lucky layout, is what links.
SKIP when the world data (internal/world2526/world5tm-43) is not on this machine."""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
WORLD = os.path.expanduser('~/swos-mod/internal/world2526/world5tm-43')

CODE = r"""
import io, json, os, sys, contextlib
sys.path.insert(0, 'tools')
import patch, difficulty, lp36
if os.environ.get('DT_NO_GAMET1'):
    _p = lp36.patch
    def _q(*a, **k):
        r = _p(*a, **k); lp36.LABELS.pop('GAMET1', None); return r
    lp36.patch = _q
out = sys.argv[1]
os.makedirs(out + '/DATA', exist_ok=True)
with contextlib.redirect_stdout(io.StringIO()):
    r = patch.patch_teams('orig/DATA/TEAM.020', out + '/DATA/TEAM.020'); patch.write_new_teams('orig/DATA', out + '/DATA')
    patch.patch_exe('orig/ITALIAN.EXE', out + '/ITALIAN.EXE', r, 'it')
print('SYMS ' + json.dumps({k: difficulty.SYMS[k] for k in ('GT1', 'GT2', 'A1_', 'A2_')}))
"""


def packs():
    eu = sorted(os.path.join(ROOT, 'packs', 'europe-1984-85', d) for d in os.listdir(os.path.join(ROOT, 'packs', 'europe-1984-85'))
                if os.path.isdir(os.path.join(ROOT, 'packs', 'europe-1984-85', d)))
    files = [ln.split()[0].lower() for ln in open(WORLD + '.txt') if ' file ' in ln]
    return ','.join(['ddr-1988-89', 'italia-1947-48', 'world-cup-1934'] + eu + [f'{WORLD}/{f}' for f in files])


def build(world, red=False):
    env = {k: v for k, v in os.environ.items() if k not in ('SEASON_PACKS', 'DT_NO_GAMET1')}
    env.update(DIFF_TRACE='1', EURO_OPTIONAL='1')
    if world:
        env.update(SEASON_PACKS=packs(), DBEDIT='1', STARS='1', DBSC='1', MODVER_TAG='BETA')
        env.pop('EURO_OPTIONAL')
    if red:
        env['DT_NO_GAMET1'] = '1'
    out = tempfile.mkdtemp(prefix='dt-')
    r = subprocess.run([sys.executable, '-c', CODE, out], cwd=ROOT, env=env, capture_output=True, text=True)
    syms = [ln[5:] for ln in r.stdout.splitlines() if ln.startswith('SYMS ')]
    return r.returncode, json.loads(syms[0]) if syms else None, r.stderr[-600:]


def test_difftrace_build():
    if not os.path.exists(WORLD + '.txt'):
        return True, 'SKIP: world5tm-43 data not on this machine'
    with ThreadPoolExecutor(3) as ex:
        fw, fp, fr = ex.submit(build, True), ex.submit(build, False), ex.submit(build, True, True)
        (rw, sw, ew), (rp, sp, ep), (rr, _sr, er) = fw.result(), fp.result(), fr.result()
    assert rw == 0, ('world DIFF_TRACE build', ew)
    assert rp == 0, ('plain DIFF_TRACE build', ep)
    assert sw == sp, ('GT1 / GT2 differ', sw, sp)
    assert rr != 0 and 'gameTeam1 / gameTeam2' in er, ('red twin (no GAMET1) did not fail the finder', rr, er)
    return True, (f'world5tm-43 DIFF_TRACE build links (IT CD, release packs + RELEASE_ON); GT1 / GT2 {sw["GT1"]} / {sw["GT2"]} '
                  f'== the no-world build; red: lp36 GAMET1 dropped -> the gameTeam1 / gameTeam2 assert')
