"""17a harness gaps (MC 30/11, 43-17aharn): (1) release-dir symbols - swostest.rel_syms takes c/RELxx/<STEM>.syms.json
(next to SWOS/, tools/relsyms.py) only while its _exe_md5 is the exe's; mkt_rel_dir takes SWOSTEST_BUILD when it is a
release dir; (4) one live process per run dir - claim_run refuses a dir another live process holds (17a REL43g36:
world_foreign_buy + world_national_buy shared foreign_buy_2627 under -j4). Red twins: the md5 check dropped -> a stale
sidecar accepted; the claim's lock dropped -> the second process gets the dir."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)


def _rel(tmp, exe=b'MZ release exe'):
    rel = os.path.join(tmp, 'RELT')
    os.makedirs(os.path.join(rel, 'SWOS'), exist_ok=True)
    open(os.path.join(rel, 'SWOS', 'ITALIAN.EXE'), 'wb').write(exe)
    open(os.path.join(rel, 'build.log'), 'w').write('RELT = 0000000, data x, no *_FORCE\n')
    json.dump({'mkthook': {'mkt_ctx': [4, 16]}, '_exe_md5': [-1, hashlib.md5(exe).hexdigest()]},
              open(os.path.join(rel, 'ITALIAN.syms.json'), 'w'))
    return rel, os.path.join(rel, 'SWOS')


def _holder(runs, name):
    """a child process that claims runs/name and waits for a line on stdin"""
    code = (f'import sys; sys.path.insert(0, {TOOLS!r}); import swostest as T; T.RUNS = {runs!r}; '
            f'T.claim_run({name!r}); print("held", flush=True); sys.stdin.readline()')
    p = subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == 'held'
    return p


def test_harness17a():
    import swostest as T
    errs, info = [], []
    tmp = tempfile.mkdtemp(prefix='h17a')
    old_runs, old_env = T.RUNS, dict(os.environ)
    try:
        # (1) rel_syms / mkt_rel_dir
        rel, b = _rel(tmp)
        p, why = T.rel_syms(b)
        if p != os.path.join(rel, 'ITALIAN.syms.json') or T.mkt_syms(b) != {'mkt_ctx': (4, 16)}:
            errs.append(f'green: sidecar not taken ({p}, {why})')
        open(os.path.join(b, 'ITALIAN.EXE'), 'wb').write(b'MZ rebuilt exe')     # the release rebuilt: stale sidecar
        p, why = T.rel_syms(b)
        if p or 'stale' not in (why or ''):
            errs.append(f'stale sidecar accepted ({p}, {why})')
        red = lambda b, stem='ITALIAN': (os.path.join(os.path.dirname(b), stem + '.syms.json'), None)   # md5 check dropped
        if not red(b)[0] or T.rel_syms(b)[0]:
            errs.append('red twin (no md5 check) not told apart')
        json.dump({'mkthook': {}}, open(os.path.join(b, 'ITALIAN.syms.json'), 'w'))   # a scenario build's own syms win
        if T.rel_syms(b)[0] != os.path.join(b, 'ITALIAN.syms.json'):
            errs.append('own ITALIAN.syms.json not preferred')
        os.environ.pop('MKT_BUILD', None)
        os.environ['SWOSTEST_BUILD'] = b
        if T.mkt_rel_dir() != b:
            errs.append('mkt_rel_dir: SWOSTEST_BUILD release dir not taken')
        os.remove(os.path.join(rel, 'build.log'))
        if T.mkt_rel_dir() is not None:
            errs.append('mkt_rel_dir: a dir without build.log taken as a release dir')
        info.append('rel_syms: sidecar ok, stale refused, own preferred; mkt_rel_dir: release dir only')
        # (4) claim_run
        runs = os.path.join(tmp, 'runs')
        T.RUNS = runs
        h = _holder(runs, 'shared_dir')
        try:
            try:
                T.claim_run('shared_dir')
                errs.append('a dir held by another live process was claimed')
            except T.SetupError as e:
                if 'in use by another live run' not in str(e):
                    errs.append(f'claim refusal text: {e}')
            import fcntl
            real = fcntl.flock                                 # red twin: no lock -> the second process gets the dir
            fcntl.flock = lambda *a: None
            try:
                T.claim_run('shared_dir2_red')                 # (a fresh name: the twin's claim is recorded)
                red_ok = True
            except T.SetupError:
                red_ok = False
            finally:
                fcntl.flock = real
            h2 = _holder(runs, 'shared_dir3')
            try:
                fcntl.flock = lambda *a: None
                try:
                    T.claim_run('shared_dir3')
                    twin_caught = False                        # the twin hands out a held dir: the check must see that
                except T.SetupError:
                    twin_caught = True
                finally:
                    fcntl.flock = real
            finally:
                h2.stdin.write('\n'); h2.stdin.flush(); h2.wait()
            if twin_caught or not red_ok:
                errs.append('red twin (lock dropped) not told apart')
        finally:
            h.stdin.write('\n'); h.stdin.flush(); h.wait()
        T.claim_run('shared_dir')                              # the holder ended: the dir is free again
        T.claim_run('shared_dir')                              # (the same process: its own dir, again)
        info.append('claim_run: held dir refused, free after the holder exits, same process reuses')
    finally:
        T.RUNS = old_runs
        os.environ.clear()
        os.environ.update(old_env)
        for fd in list(T.RUN_CLAIMS.values()):
            os.close(fd)
        T.RUN_CLAIMS.clear()
        shutil.rmtree(tmp, ignore_errors=True)
    return not errs, '; '.join(errs) or '; '.join(info)


if __name__ == '__main__':
    print(test_harness17a())
