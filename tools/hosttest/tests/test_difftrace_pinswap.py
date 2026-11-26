"""DIFF_PINSWAP (MC 26/11, backlog-43 "HARNESS: pin the kick-off random stream"): the friendly's team-1 draw pinned.
Cause (DOSBox, 43-trrb aea4d17, 5 runs of trrb_arm, same build + seed): ChooseTeamsMenu's `call RandomlySwapTeams` draws
one Rand2 before every DIFF_TRACE pin, so team 1 / team 2 change run to run; runs with the same order are identical.
- structural (IT + EN: other offsets): a DIFF_TRACE + DIFF_PINSWAP build vs the plain DIFF_TRACE build: obj1 differs ONLY in
  the 5 bytes of that call; the site is `call` with a self-relative fixup to obj4 df_tswap (difficulty.LABELS); the plain
  DIFF_TRACE exe is the one without the switch (its md5 is test_difftrace_build's / 6282051's: no byte added);
- red twins: DIFF_PINSWAP without DIFF_TRACE -> refused (assert); the site already patched before difficulty -> refused
  ('site already patched': a module touching ChooseTeamsMenu fails loudly);
- release: DIFF_PINSWAP is a modver TEST_VARS + BUILD_SWITCHES name (buildrel.sh clears it; tempmark.is_release is False
  with it set, RC tag or not)."""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
ORIG = {'it': 'ITALIAN', 'en': 'ENGLISH'}

CODE = r"""
import io, json, os, sys, contextlib
sys.path.insert(0, 'tools')
import patch, difficulty
if os.environ.get('PS_PREPATCH'):              # (red twin: the swap site touched before difficulty runs)
    _p = difficulty.patch
    def _q(p, lang):
        at, _ = difficulty.swap_site(p, p.le.obj_bytes(1))
        p.put(1, at, b'\x90' * 5)
        return _p(p, lang)
    difficulty.patch = _q
out, lang, exe = sys.argv[1:4]
os.makedirs(out + '/DATA', exist_ok=True)
with contextlib.redirect_stdout(io.StringIO()):
    r = patch.patch_teams('orig/DATA/TEAM.020', out + '/DATA/TEAM.020'); patch.write_new_teams('orig/DATA', out + '/DATA')
    patch.patch_exe('orig/' + exe, out + '/X.EXE', r, lang)
print('INFO ' + json.dumps(dict(swap=difficulty.SWAP_AT[0], lab=difficulty.LABELS.get('df_tswap'))))
"""


def build(lang, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('DIFF_', 'PS_')) and k != 'SEASON_PACKS'}
    e.update(EURO_OPTIONAL='1', **env)
    out = tempfile.mkdtemp(prefix='ps-')
    r = subprocess.run([sys.executable, '-c', CODE, out, lang, ORIG[lang] + '.EXE'], cwd=ROOT, env=e, capture_output=True, text=True)
    info = [json.loads(ln[5:]) for ln in r.stdout.splitlines() if ln.startswith('INFO ')]
    return r.returncode, os.path.join(out, 'X.EXE'), info[0] if info else None, r.stderr[-500:]


def test_difftrace_pinswap():
    import lepatch
    import modver
    import tempmark
    jobs = {'it_plain': ('it', dict(DIFF_TRACE='1')), 'it_ps': ('it', dict(DIFF_TRACE='1', DIFF_PINSWAP='1')),
            'en_plain': ('en', dict(DIFF_TRACE='1')), 'en_ps': ('en', dict(DIFF_TRACE='1', DIFF_PINSWAP='1')),
            'no_trace': ('it', dict(DIFF_PINSWAP='1')), 'prepatch': ('it', dict(DIFF_TRACE='1', DIFF_PINSWAP='1', PS_PREPATCH='1'))}
    with ThreadPoolExecutor(6) as ex:
        res = {k: f.result() for k, f in {k: ex.submit(build, lang, **env) for k, (lang, env) in jobs.items()}.items()}
    lines = []
    for lang in ('it', 'en'):
        rp, xp, _ip, ep = res[f'{lang}_plain']
        rs, xs, info, es = res[f'{lang}_ps']
        assert rp == 0 and rs == 0, (lang, ep, es)
        a, b = lepatch.LEPatch(open(xp, 'rb').read()), lepatch.LEPatch(open(xs, 'rb').read())
        d1, d2 = a.le.obj_bytes(1), b.le.obj_bytes(1)
        at = info['swap']
        diff = [i for i in range(min(len(d1), len(d2))) if d1[i] != d2[i]]
        assert len(d1) == len(d2) and diff and min(diff) >= at and max(diff) < at + 5, (lang, hex(at), [hex(i) for i in diff[:8]])
        assert d2[at] == 0xE8 and b.rel_target(1, at + 1) == (4, info['lab']), (lang, b.rel_target(1, at + 1), info['lab'])
        assert a.rel_target(1, at + 1) is None and d1[at] == 0xE8, (lang, 'plain build: the original intra-obj1 call')
        lines.append(f'{lang.upper()} obj1+{at:#x}: only those 5 B differ, call -> obj4:{info["lab"]:#x} (fixup)')
    rn, _x, _i, en = res['no_trace']
    assert rn != 0 and 'DIFF_PINSWAP needs DIFF_TRACE' in en, ('no DIFF_TRACE not refused', rn, en)
    rr, _x, _i, er = res['prepatch']
    assert rr != 0 and 'site already patched' in er, ('pre-patched site not refused', rr, er)
    assert 'DIFF_PINSWAP' in modver.TEST_VARS and 'DIFF_PINSWAP' in modver.BUILD_SWITCHES, 'not a modver test switch'
    for tag in ('', 'RC1'):
        assert not tempmark.is_release({'DIFF_PINSWAP': '1', 'MODVER_TAG': tag}), ('is_release with DIFF_PINSWAP', tag)
    return True, '; '.join(lines) + ('; red: no DIFF_TRACE refused, pre-patched site refused; TEST_VARS + BUILD_SWITCHES '
                                     '(buildrel clears it, never a release)')
