"""4.3 (MC 30/11, 43-tmdc must-fix B): engine.LATE - the late callback dwords (sacups' AS_CB slots of engine.after_season
names, bound by engine.bind) - is per exe and empty when the exe is written.
- green: a stale entry left in engine.LATE before patch_exe (a previous exe of the same process) is cleared at its start:
  the build completes.
- red twin: ENGINE_LATE_RED=1 registers an after_season name nobody binds -> patch_exe's assert refuses the exe
  ('late callback dwords never bound', the name 'late_red' in the message) and writes no ITALIAN.EXE.
Each build runs in its own process (patch_exe twice in one process trips other per-exe checks)."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(os.path.join(HERE, '..', '..'))
ORIG = os.path.join(TOOLS, '..', 'orig')

BUILD = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
import engine, patch
out, orig, stale = sys.argv[2], sys.argv[3], sys.argv[4] == '1'
os.makedirs(os.path.join(out, 'DATA'))
if stale:
    engine.LATE.append(('call', 'stale_from_a_previous_exe', 0))
r = patch.patch_teams(os.path.join(orig, 'DATA/TEAM.020'), os.path.join(out, 'DATA/TEAM.020'))
patch.patch_exe(os.path.join(orig, 'ITALIAN.EXE'), os.path.join(out, 'ITALIAN.EXE'), r, 'it')
assert not engine.LATE, engine.LATE
print('BUILT')
'''


def _build(stale, red):
    out = os.path.join(tempfile.mkdtemp(prefix='late_'), 'SWOS')
    env = {k: v for k, v in os.environ.items() if k != 'ENGINE_LATE_RED'}
    if red:
        env['ENGINE_LATE_RED'] = '1'
    r = subprocess.run([sys.executable, '-c', BUILD, TOOLS, out, ORIG, '1' if stale else '0'], env=env,
                       capture_output=True, text=True, timeout=1800)
    return r.returncode, r.stdout[-2000:] + r.stderr[-3000:], os.path.exists(os.path.join(out, 'ITALIAN.EXE'))


def test_engine_late_stale_cleared():
    rc, log, exe = _build(stale=True, red=False)
    ok = rc == 0 and 'BUILT' in log and exe
    return ok, 'a stale LATE entry before patch_exe: cleared, the exe built' if ok else f'rc {rc}, exe {exe}: {log[-800:]}'


def test_engine_late_red_twin():
    rc, log, exe = _build(stale=False, red=True)
    ok = rc != 0 and 'late callback dwords never bound' in log and 'late_red' in log and not exe
    return ok, ('ENGINE_LATE_RED: patch_exe refuses the exe (late_red never bound), as it must' if ok else
                f'red twin did not FAIL as it must: rc {rc}, exe {exe}: {log[-800:]}')
