"""4.3 rc2 (MC 648; Motore): every TEST-switch build of gplay.c fits the GP3 band (swreg.OBJ3_GP3, floor OBJ3_GP3_FLOOR) on
the release's own data. VROWS (43-vrows) left the release 1144 B above the floor; the GPLAY_FORCE builds' forcing code cost
1232 B, so the scenario builds of the rc2 tree (world_dplay_c, world_cf_*, world_po_sweep_*, world_winners_* ...) stopped
at cobj.link's limit assert (0x1ee58 > 0x1ee00) while the release built fine - nothing measured the test builds against the
release's room. Here:
  - U = the release's gplay.c end (its build.log 'exe: gplay.c obj3+0xf000..END'; GP3FIT_REL = a release dir or build.log,
    else fixroot.release_dir());
  - each gplay.c test switch alone, and the scenario combinations (dplay_case: GPLAY_FORCE + DPLAY_FORCE / CUPW; the
    KOFORCE / GFFORCE families), compiled with the build's own -D list (gplay.patch's gp_cflags, read from gplay.py and
    evaluated there) -> the object's linked bytes (alloc sections, aligned) minus the release flags' = the switch's cost;
  - U + cost <= band end - floor for every one;
  - red twin: gplay.c without 0cac681 (GP_KOSIZE for GPLAY_FORCE builds) = GPLAY_FORCE over the floor on the rc2 release."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))

# the gplay.c test switches (gplay.patch's -D list; DPLAY_* change dplay.c only, CD_FORCE cupd's tables): value for "on"
SWITCHES = {'GPLAY_FORCE': '1', 'GPLAY_FORCE_ONCE': '1', 'GP_S4FORCE': '1', 'SEC_FORCE': '1', 'GPLAY_RLFORCE': '1',
            'GPLAY_KOFORCE': '1', 'GPLAY_CHFORCE': '1', 'USC_FORCE': '1', 'GPLAY_GFFORCE': '1', 'GPLAY_UEFAF': '1',
            'GPLAY_S3DEFER': '1', 'GPLAY_GFREST': '1', 'GPLAY_GFIDX': '1', 'GPLAY_GOUT': '1', 'FRDRAW_TWIN': '1',
            'FRNM_TWIN': '1', 'VROWS_TWIN': 'leak'}
COMBOS = [('GPLAY_FORCE', 'GPLAY_FORCE_ONCE'), ('GPLAY_FORCE', 'GPLAY_KOFORCE'), ('GPLAY_FORCE', 'GPLAY_GFFORCE'),
          ('GPLAY_FORCE', 'GPLAY_GOUT'), ('GPLAY_FORCE', 'GPLAY_S3DEFER'), ('GPLAY_FORCE', 'GP_S4FORCE'),
          ('GPLAY_FORCE', 'GPLAY_UEFAF'), ('GPLAY_FORCE', 'USC_FORCE'), ('GPLAY_KOFORCE', 'GPLAY_GFFORCE', 'GPLAY_GFREST'),
          ('GPLAY_GFFORCE', 'GPLAY_GFIDX', 'GPLAY_GFREST'),
          tuple(k for k in SWITCHES if k != 'GPLAY_KOFORCE')]   # (every switch on but KOFORCE: the worst case - KOFORCE's
                                                                #  minsize on gp_season makes any set with it smaller)
MARGIN = 64             # (this measure vs cobj.link's real end: 20..36 B apart on the rc2 tree - GPLAY_FORCE 280 vs 300 B)


# the release world's data-dependent helpers (a build with worlds: gplx.c / gplay3.c out of gplay.c, S7 on - REL43rc2
# build.log 'GP_S7=1', structs 102 / 144); the S7 constants' values do not change the code's size, only immediates
REL_WORLD = dict(gplx_on=lambda: True, x3_on=lambda: True, gp_s7=lambda: 1,
                 s7_flags=lambda: ['-DS7_FA=102', '-DS7_FB=144', '-DS7_DIRS={0,0,0,0}'])


def _flags_src(src):
    """gplay.py's gp_cflags list expression (the text inside 'gp_cflags := [ ... ]')"""
    k = src.index('(gp_cflags := [') + len('(gp_cflags := ')
    depth, i = 0, k
    while True:
        c = src[i]
        if c == '[':
            depth += 1
        elif c == ']':
            depth -= 1
            if not depth:
                return src[k:i + 1]
        elif c == '#':                                  # (a comment to the line end)
            i = src.index('\n', i)
            continue
        elif c in '"\'':                                # (a string: skip to its end)
            j = i + 1
            while src[j] != c:
                j += 2 if src[j] == '\\' else 1
            i = j
        i += 1


def _size(obj):
    """the object's linked bytes: alloc PROGBITS sections, each at its alignment (cobj.link's placement)"""
    import cobj
    at = 0
    for s in cobj._elf(obj):
        if s['flags'] & 2 and s['type'] == 1 and s['size']:
            al = max(s['align'], 1)
            at = (at + al - 1) // al * al + s['size']
    return at


def _cost(gsrc, cfile, env):
    """the gplay.c object's bytes with `env` over the release environment (every test switch cleared)"""
    import cobj
    import gplay
    import modver
    keep = {k: os.environ.get(k) for k in set(modver.TEST_VARS) | set(SWITCHES) | set(env)}
    try:
        for k in keep:
            os.environ.pop(k, None)
        os.environ.update(env)
        import split
        import dplay
        ns = dict(vars(gplay), split=split, nb=1, force=int(os.environ.get('GPLAY_FORCE') or 0), lang='it', **REL_WORLD)
        m0 = dplay.s3_b_mask
        dplay.s3_b_mask = lambda: 1                      # (the release world: Serie B play-off on ko_playoffs, GP_S3SKIP 1)
        try:
            flags = eval(_flags_src(gsrc), ns)           # (the build's own -D list, in gplay's namespace)
        finally:
            dplay.s3_b_mask = m0
        return _size(cobj.compile_c(cfile, flags))
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _rel_end():
    import fixroot
    p = os.environ.get('GP3FIT_REL') or fixroot.release_dir()
    for c in (p, os.path.join(p, 'build.log'), os.path.join(p, '..', 'build.log')):
        if os.path.isfile(c):
            ends = {int(m, 16) for m in re.findall(r'exe: gplay\.c obj3\+0xf000\.\.(0x[0-9a-f]+) ', open(c, errors='replace').read())}
            assert ends, f'{c}: no "exe: gplay.c obj3+0xf000..END" line'
            return max(ends), c
    raise RuntimeError(f'GP3FIT_REL / release dir {p}: no build.log')


def _check(cfile, rel_end, lim):
    gsrc = open(os.path.join(TOOLS, 'gplay.py')).read()
    base = _cost(gsrc, cfile, {})
    rows = [((k,), _cost(gsrc, cfile, {k: v}) - base) for k, v in SWITCHES.items()]
    rows += [(c, _cost(gsrc, cfile, {k: SWITCHES[k] for k in c}) - base) for c in COMBOS]
    return [(c, d, lim - (rel_end + d)) for c, d in rows]


def test_gp3_testfit():
    import swreg
    rel_end, log = _rel_end()
    lim = swreg.OBJ3_GP3[1] - swreg.OBJ3_GP3_FLOOR
    rows = _check(os.path.join(TOOLS, 'gplay.c'), rel_end, lim)
    bad = [f'{"+".join(c)}: +{d} B -> {left} B left above the floor (< MARGIN {MARGIN})' for c, d, left in rows if left < MARGIN]
    worst = min(rows, key=lambda r: r[2])
    tw = open(os.path.join(TOOLS, 'gplay.c')).read()       # red twin: GP_KOSIZE for KOFORCE builds only (before 0cac681)
    a = '#if GP_KOFORCE || GP_FORCE '
    assert tw.count(a) == 1, 'gplay.c: the GP_KOSIZE condition changed'
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, 'gplay.c')
        open(f, 'w').write(tw.replace(a, '#if GP_KOFORCE '))
        for h in os.listdir(TOOLS):                      # (gplay.c's own includes next to it: .h, cuprule.c, gplx.c ...)
            if h.endswith(('.h', '.c')) and h != 'gplay.c':
                os.symlink(os.path.join(TOOLS, h), os.path.join(t, h))
        trow = next(r for r in _check(f, rel_end, lim) if r[0] == ('GPLAY_FORCE',))
    if trow[2] >= MARGIN:
        bad.append(f'red twin (GP_KOSIZE for KOFORCE only) NOT caught: GPLAY_FORCE +{trow[1]} B, {trow[2]} B left')
    assert not bad, bad
    return True, (f'release gplay.c end {rel_end:#x} ({log}), limit {lim:#x} '
                  f'({lim - rel_end} B above the floor); {len(rows)} switch sets fit, worst {"+".join(worst[0])} +{worst[1]} B '
                  f'({worst[2]} B left); red twin GPLAY_FORCE +{trow[1]} B, {-trow[2]} B over - caught')
