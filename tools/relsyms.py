"""Release-dir symbols for the harness (MC 30/11, 17a gap: the 4.3 market scenarios SKIPPED on the release exe).

A release exe has no <EXE>.syms.json: buildrel.sh links it without HOSTTEST_SYMS (tempmark.is_release: a syms build is
not a release). The scenarios that read the exe's symbols (mkt_rel_buy / mkt_xtra_buy / mkt_job_gate: mkthook's
mkt_ctx, xtra's labels) therefore found nothing on c/RELxx/SWOS and SKIPPED.

    python3 tools/relsyms.py c/RELxx [it en fr de]      (default: it; run with the release build's environment)

rebuilds the exes of c/RELxx/SWOS from orig/ with HOSTTEST_SYMS=1 into a scratch dir (c/.relsyms-RELxx-<pid>) exactly
as buildrel.sh does: a fresh copy of orig/DATA, then bfull.py for it, en, fr, de IN THAT ORDER into it (each exe sees the
DATA its predecessors left: the IT build applies fix9697 etc. to the original values) up to the last language asked;
and only when a rebuilt exe is
byte-identical to the release's (HOSTTEST_SYMS writes the sidecar, never exe bytes - modver.py, 19/11) writes its
symbols to c/RELxx/<STEM>.syms.json: NEXT TO SWOS/, never inside it (nothing under SWOS/ changes, the patcher and
every package take SWOS/ only; mkpatcher refuses a *.syms.json in it anyway), with the release exe's md5 as
'_exe_md5' ([-1, hex], srcstamp's obj -1 shape: readers walking [obj, offset] pairs skip it). swostest.rel_syms(b)
takes it only while that md5 still matches b's exe. A rebuild that differs: 'RELSYMS FAIL' and no file (rc 1) - the
release exe is left as it is; it is harness data, the release does not depend on it.

buildrel.sh runs it after the exes (IT) and as SYMS_ONLY=1 buildrel.sh RELxx <data> for a dir built before it (from a
checkout at the dir's sha; the build's MODVER_TAG / BETA_KEEP switches are read back from its build.log: build_env).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

STEMS = {'it': 'ITALIAN', 'en': 'ENGLISH', 'fr': 'FRENCH', 'de': 'GERMAN'}
BFULL = os.path.expanduser('~/swos-mod/internal/release-tools/bfull.py')


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def build_env(rel):
    """the release build's own switches its build.log records (a dir rebuilt later, SYMS_ONLY: the caller's shell has
    not got them): MODVER_TAG (the version line: 'TEST', 'RC2'... - bytes of the exe) and BETA_KEEP's kept switches"""
    out = {}
    try:
        log = open(os.path.join(rel, 'build.log'), errors='replace').read()
    except OSError:
        return out
    m = re.search(r'\(MODVER_TAG=(\S*?): unset for the FINAL', log)
    if m and m.group(1) != 'unset':
        out['MODVER_TAG'] = m.group(1)
    m = re.search(r'^BETA_KEEP \(beta, not a release\): (.+)$', log, re.M)
    for kv in (m.group(1).split() if m else ()):
        k, _, v = kv.partition('=')
        out[k] = v
    return out


def build(rel, langs, root='.'):
    """[(ok, line)] for langs (subset of STEMS) of release dir rel"""
    order = [l for l in STEMS if l in langs]
    upto = list(STEMS)[:list(STEMS).index(order[-1]) + 1]
    tmp = os.path.join(os.path.dirname(os.path.abspath(rel)), f'.relsyms-{os.path.basename(os.path.abspath(rel))}-{os.getpid()}')
    shutil.rmtree(tmp, ignore_errors=True)
    out = []
    try:
        data = os.path.join(tmp, 'SWOS', 'DATA')
        shutil.copytree(os.path.join(root, 'orig', 'DATA'), data)
        env = dict(os.environ, HOSTTEST_SYMS='1', **build_env(rel))
        for lang in upto:
            stem = STEMS[lang]
            exe, new = os.path.join(rel, 'SWOS', stem + '.EXE'), os.path.join(tmp, 'SWOS', stem + '.EXE')
            r = subprocess.run([sys.executable, BFULL, os.path.join('orig', stem + '.EXE'), new, lang, data],
                               cwd=root, env=env, capture_output=True, text=True)
            side = os.path.splitext(new)[0] + '.syms.json'
            if lang not in order:
                if r.returncode:
                    out.append((False, f'RELSYMS FAIL {stem} (needed for the DATA of the next): rebuild rc {r.returncode}'))
                    break
                continue
            if r.returncode or not os.path.isfile(new) or not os.path.isfile(side):
                tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
                out.append((False, f'RELSYMS FAIL {stem}: the HOSTTEST_SYMS rebuild failed (rc {r.returncode}): {" | ".join(tail)[:600]}'))
                break
            if not os.path.isfile(exe):
                out.append((False, f'RELSYMS FAIL {stem}: no {exe}'))
                continue
            a, b = md5(exe), md5(new)
            if a != b:
                out.append((False, f'RELSYMS FAIL {stem}: the HOSTTEST_SYMS rebuild differs from the release exe ({b} vs {a}: '
                                   f'another tree or environment than the release build) - no syms written'))
                continue
            js = json.load(open(side))
            js['_exe_md5'] = [-1, a]
            dst = os.path.join(rel, stem + '.syms.json')
            json.dump(js, open(dst + '.tmp', 'w'))
            os.replace(dst + '.tmp', dst)
            out.append((True, f'RELSYMS OK {stem}: {dst} (exe md5 {a}, cmp-identical rebuild)'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    rel, langs = argv[0], argv[1:] or ['it']
    bad = [l for l in langs if l not in STEMS]
    if bad:
        print(f'RELSYMS FAIL: unknown language(s) {bad} (it en fr de)')
        return 2
    res = build(rel, langs)
    for ok, line in res:
        print(line, flush=True)
    return 0 if res and all(ok for ok, _ in res) and len(res) == len(set(langs)) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
