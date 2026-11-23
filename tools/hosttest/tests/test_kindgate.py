"""rc gate 3 (Davide 23/11 "this must not happen again", after 4.2 rc6's drawn-friendly bug; MC 23/11): tools/kindgate.py's
exhaustive table - every play-off kind (gp_ko.kind 1..13 + the type-2 flag) x every site that reads or sets a kind
(gplay*.c / gp*.[ch] functions, the C modules' C_KPORT / C_KFR / O_KIND lines, the asm stubs' gp_ko.kind compares) -
matches the sources: no kind unnamed, no site missing / extra / with another line count, every cell classified once.
Red twins on a temp copy of the sources: a new K_ in gplay.c, a guard line dropped (rc6's own K_FR line in gp_draw_c),
a new guard in a new function, an asm compare with a new kind number, and a table row missing one cell - each FAILs."""
import copy
import os
import shutil
import tempfile

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ROOT = os.path.dirname(TOOLS)


def _kg():
    import importlib
    import sys
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    return importlib.import_module('kindgate')


def test_kindgate():
    kg = _kg()
    probs = kg.check(ROOT)
    if probs:
        return False, f'{len(probs)} problems: ' + ' | '.join(probs[:6])
    return True, 'kind x site table complete: %d sites, %d cells (%d handled, %d default)' % kg.cells()


def _copy(dst):
    os.makedirs(os.path.join(dst, 'tools'))
    for f in os.listdir(TOOLS):
        if f.endswith(('.c', '.h', '.py')) and os.path.isfile(os.path.join(TOOLS, f)):
            shutil.copy(os.path.join(TOOLS, f), os.path.join(dst, 'tools', f))


def _edit(root, f, old, new):
    p = os.path.join(root, 'tools', f)
    s = open(p).read()
    assert s.count(old) == 1, (f, old)
    open(p, 'w').write(s.replace(old, new))


def test_kindgate_red_twins():
    kg = _kg()
    twins = [
        ('new K_ kind', 'gplay.c', 'enum { K_FR = 13 };', 'enum { K_FR = 13, K_NEW = 14 };', 'K_NEW'),
        ('rc6 guard dropped', 'gplay.c', '    if (k->kind == K_FR) return 0x10;', '', 'gplay.c:gp_draw_c'),
        ('guard in a new function', 'gplay.c', 'u32 gp_draw_c(void) {',
         'u32 gp_new_c(void) { return GP_ST.ko[0].kind == K_SC; }\nu32 gp_draw_c(void) {', 'gplay.c:gp_new_c'),
        ('asm compare, new kind number', 'gplay.py', 'cmp byte [GP_ST + ST_KO + 6], 13    ;',
         'cmp byte [GP_ST + ST_KO + 6], 14    ;', "with 14"),
        ('py KINDS new kind', 'gplay.py', "'stage_title': 8}", "'stage_title': 8, 'derby': 9}", "'derby'"),
    ]
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, f, old, new, want in twins:
            root = os.path.join(tmp, str(len(out)))
            _copy(root)
            _edit(root, f, old, new)
            probs = kg.check(root)
            if not any(want in p for p in probs):
                return False, f'red twin "{name}" not caught (want {want!r}): {probs[:3]}'
            out.append(name)
        saved = copy.deepcopy(kg.TABLE)                          # a row missing one cell
        try:
            del kg.TABLE['gplay.c:gp_draw_c']['D'][11]
            probs = kg.check(ROOT)
        finally:
            kg.TABLE.clear()
            kg.TABLE.update(saved)
        if not any('gp_draw_c: cells missing' in p for p in probs):
            return False, f'red twin "cell missing" not caught: {probs[:3]}'
        out.append('cell missing')
    return True, f'{len(out)} red twins caught: ' + ', '.join(out)
