"""4.3 (MC 24/11): a release dir carries every modver.RELEASE_ON switch (DBEDIT, STARS, DBSC: default ON in the release
recipe, buildrel.sh). For each of the 8 exes: its build.log section has the switch's link line and its obj4 band holds
bytes. buildrel.sh runs it after the exe checks (a FAIL aborts the build); NAME=0 in the environment exempts NAME (an
explicit off). Red twin: a release dir built without them FAILs.

    python3 tools/relon.py c/RELxx            -> exit 0 OK / 1 FAIL
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
EXES = [f'{d}/{e}.EXE' for d in ('SWOS', 'gog') for e in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN')]


def sections(log_text):
    """{exe relative path: its build.log section} ('OK .../SWOS/ITALIAN.EXE' ends a section, as obj4check)"""
    out, cur = {}, []
    for ln in log_text.splitlines():
        m = re.match(r'OK (.*/(SWOS|gog)/[A-Z]+\.EXE)$', ln.strip())
        if m:
            out[m.group(2) + '/' + os.path.basename(m.group(1))] = '\n'.join(cur)
            cur = []
            continue
        cur.append(ln)
    return out


def check(rel, env=None):
    import le
    import modver
    import swreg
    env = os.environ if env is None else env
    want = [v for v in modver.RELEASE_ON if env.get(v) != '0']
    logp = os.path.join(rel, 'build.log')
    sec = sections(open(logp, errors='replace').read()) if os.path.exists(logp) else {}
    bad, out = [], []
    for x in EXES:
        p = os.path.join(rel, x)
        if not os.path.exists(p):
            bad.append(f'{x}: missing')
            continue
        o4 = le.LE(p).obj_bytes(4)
        for v in want:
            b = modver.RELEASE_ON_BAND[v]
            at, end = getattr(swreg, b + '_AT'), getattr(swreg, b + '_END')
            if not re.search(modver.RELEASE_ON_LOG[v], sec.get(x, '')):
                bad.append(f'{x}: {v} not linked (no build.log line)')
            elif not any(o4[at:min(end, len(o4))]):
                bad.append(f'{x}: {v} band {b} {at:#x}..{end:#x} empty')
    out.append(f'relon {rel}: {", ".join(want) or "none"} required ({", ".join(v + "=0" for v in modver.RELEASE_ON if v not in want) or "no explicit off"}); '
               + ('OK, 8 exes' if not bad else f'FAIL, {len(bad)} finding(s)'))
    return not bad, '\n'.join(out + ['  ' + b for b in bad])


if __name__ == '__main__':
    ok, rep = check(sys.argv[1])
    print(rep)
    sys.exit(0 if ok else 1)
