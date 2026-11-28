"""srcstamp.HARNESS (MC 17/11, + xfersweep MC 28/11): the files a commit may touch without changing the build stamp must
never be build inputs. Checked: no module the release recipe runs (internal/release-tools/buildrel.sh's tools/*.py,
patch.py, mkpatcher.py and everything they import from tools/, transitively) imports a HARNESS module, and buildrel.sh
names no HARNESS path. Red twin: a fake build module that imports swostest is caught."""
import os
import re
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
BUILDREL = os.path.join(os.path.expanduser('~'), 'swos-mod', 'internal', 'release-tools', 'buildrel.sh')
IMP = re.compile(r'^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))', re.M)
DIRS = ('', 'cpumarket')                        # (the import roots the build scripts put on sys.path)


def _mod_file(name):
    for d in DIRS:
        p = os.path.join(TOOLS, d, name.split('.')[0] + '.py')
        if os.path.isfile(p):
            return p
    return None


def _closure(roots, extra=None):
    seen, todo = set(), [r for r in roots if r]
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        src = extra[p] if extra and p in extra else open(p, encoding='utf-8', errors='replace').read()
        for a, b in IMP.findall(src):
            for n in ([a] if a else [x.strip().split(' ')[0] for x in b.split(',')]):
                q = _mod_file(n) if n else None
                if q:
                    todo.append(q)
    return seen


def _harness_hits(files, harness):
    rel = lambda p: os.path.relpath(p, ROOT).replace(os.sep, '/')
    return sorted(rel(p) for p in files if any(rel(p) == h or rel(p).startswith(h) for h in harness))


def test_harness_files():
    import srcstamp
    H = srcstamp.HARNESS
    errs = []
    if 'tools/xfersweep.py' not in H:
        errs.append('tools/xfersweep.py not in HARNESS')
    txt = open(BUILDREL).read() if os.path.isfile(BUILDREL) else ''
    roots = sorted({os.path.join(ROOT, m) for m in re.findall(r'tools/[\w/]+\.py', txt)} |
                   {os.path.join(TOOLS, 'patch.py'), os.path.join(TOOLS, 'mkpatcher.py')})
    roots = [r for r in roots if os.path.isfile(r)]
    if len(roots) < 5:
        errs.append(f'only {len(roots)} build roots found (buildrel.sh {"read" if txt else "missing"})')
    named = [h for h in H if h.rstrip('/') in txt]
    if named:
        errs.append(f'buildrel.sh names HARNESS paths {named}')
    files = _closure(roots)
    hits = _harness_hits(files, H)
    if hits:
        errs.append(f'build modules import HARNESS files {hits}')
    fake = os.path.join(TOOLS, '__fake_build__.py')     # (red twin: never written, its source given in memory)
    red = _harness_hits(_closure([fake], {fake: 'import os\nimport swostest\n'}), H)
    if 'tools/swostest.py' not in red:
        errs.append(f'red twin: a build module importing swostest not caught ({red})')
    return not errs, '; '.join(errs) or (f'{len(roots)} build roots, {len(files)} modules in their import closure: no '
                                         f'HARNESS file ({len(H)} entries); buildrel.sh names none; red twin caught')


if __name__ == '__main__':
    print(test_harness_files())
