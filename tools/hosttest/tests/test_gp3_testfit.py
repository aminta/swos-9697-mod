"""4.3 rc2 (MC 648 / 667; Motore): every scenario build of gplay.c fits the GP3 band (swreg.OBJ3_GP3, floor OBJ3_GP3_FLOOR)
on the release's own data. VROWS (43-vrows) left the release 1144 B above the floor; the GPLAY_FORCE builds' forcing code
cost 1232 B, so the scenario builds of the rc2 tree (world_dplay_c, world_cf_*, world_po_sweep_*, world_winners_* ...)
stopped at cobj.link's limit assert (0x1ee58 > 0x1ee00) while the release built fine - nothing measured the test builds
against the release's room. Here:
  - U = the release's gplay.c end (its build.log 'exe: gplay.c obj3+0xf000..END'; GP3FIT_REL = a release dir or build.log,
    else fixroot.release_dir()); its world data from SRC_STAMP.json (else build.log);
  - the cases are the scenarios' OWN builds (MC 667: no hand list): every scenario that reaches a swostest.build() whose
    env names a gplay.c test switch (an AST scan of swostest.py: the build sites, then every scenario that calls one,
    directly or through helpers) is called with build() / Session / world8485 stubbed - build()'s env (pack set included,
    through packs_font_safe as build() does) is captured on the release's data, no DOSBox; one that returns before its
    build (a SKIP on this data) is listed, one that stops otherwise FAILs the gate (a case it cannot see);
  - per pack set a fresh interpreter (mkseason reads SEASON_PACKS at import) evaluates gplay.patch's own -D list (gp_cflags,
    read from gplay.py, in gplay's namespace: the S7 / GPLX / S3 helpers from that pack set) for every env, every test
    switch cleared first, and compiles gplay.c per distinct -D list -> the object's linked bytes (alloc sections, aligned);
  - the release recipe (buildrel.sh's pack set on that data, no switch) the same way = the base; the base must be within
    BASE_TOL of U - 0xf000 (the measure still matches the real link);
  - U + (case - base) <= band end - floor - MARGIN for every case;
  - red twin: gplay.c without 0cac681 (GP_KOSIZE for GPLAY_FORCE builds) over the 3 worst GPLAY_FORCE cases without
    KOFORCE = one over the limit.
  The worker sets what patch.py sets before gplay's link (the gplay / split tables: S7 ko_external, GS_ON, SS_BANKS), so
  the release flags measure within ~52 B of the real link (rc2: 63828 vs 63880 B) and GPLAY_FORCE's cost as linked (300 B)."""
import ast
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))

# the gplay.c test switches a build site may name (gplay.patch's -D list); a site naming one = a band case
SWITCHES = ('GPLAY_FORCE', 'GPLAY_FORCE_ONCE', 'GP_S4FORCE', 'SEC_FORCE', 'GPLAY_RLFORCE', 'GPLAY_KOFORCE', 'GPLAY_CHFORCE',
            'USC_FORCE', 'GPLAY_GFFORCE', 'GPLAY_UEFAF', 'GPLAY_S3DEFER', 'GPLAY_GFREST', 'GPLAY_GFIDX', 'GPLAY_GOUT',
            'FRDRAW_TWIN', 'FRNM_TWIN', 'VROWS_TWIN', 'DPLAY_FORCE', 'DPLAY_CUPW', 'DPLAY_CUPF', 'LR_FORCE', 'CD_FORCE',
            'CD_KN', 'BPLACE_FORCE', 'FRND_TEST', 'S7_SIZEFORCE', 'CONTI_GPLACE')
MARGIN = 64             # (this measure vs cobj.link's real end: 20..36 B apart on the rc2 tree - GPLAY_FORCE 280 vs 300 B)
BASE_TOL = 128          # (the release flags' measured bytes vs the release's real gplay.c length: 52 B on rc2)
GP3_AT = 0xf000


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


def band_scenarios(path=None):
    """{scenario: [build sites it reaches]}: the scenarios of swostest.py that reach (directly or through helpers) a
    build() call in a function naming a gplay.c test switch"""
    tree = ast.parse(open(path or os.path.join(TOOLS, 'swostest.py')).read())
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    scen = {n for n, f in funcs.items() if any(getattr(d, 'id', None) == 'scenario' for d in f.decorator_list)}
    names = lambda f: {c.func.id for c in ast.walk(f) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
    strs = lambda f: {c.value for c in ast.walk(f) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    sites = {n for n, f in funcs.items() if strs(f) & set(SWITCHES) and 'build' in names(f)}
    calls = {n: names(f) for n, f in funcs.items()}
    reach = {n: {n} & sites for n in funcs}
    changed = True
    while changed:
        changed = False
        for n, cs in calls.items():
            new = set().union(*(reach.get(c, set()) for c in cs)) - reach[n]
            if new:
                reach[n] |= new
                changed = True
    return {n: sorted(reach[n]) for n in sorted(scen) if reach[n]}


def capture(names, data, rel_swos):
    """{scenario: ('cap', build name, env) | ('ret', result) | ('err', text)}: each scenario called with build() raising
    its arguments back (Session / world8485 stubbed: nothing runs), on the release's data"""
    import swostest as S

    class Cap(Exception):
        pass

    def stop(*a, **k):
        raise RuntimeError('reached a DOSBox session before its build')
    keep = (S.build, S.Session.__init__, S.world8485,
            {k: os.environ.get(k) for k in ('W2627REL_DATA', 'FOREIGNBUY_BUILD', 'SWOSTEST_BUILT_LOG')})
    out = {}
    try:
        S.build = lambda name, env=None, *a, **k: (_ for _ in ()).throw(Cap(name, dict(env or {})))
        S.Session.__init__ = stop
        S.world8485 = stop
        os.environ['W2627REL_DATA'] = data
        os.environ['FOREIGNBUY_BUILD'] = rel_swos       # (release_groupb_titles: its release dir)
        os.environ.pop('SWOSTEST_BUILT_LOG', None)
        for n in names:
            try:
                out[n] = ('ret', str(S.SCENARIOS[n]())[:200])
            except Cap as c:
                nm, env = c.args
                if env.get('SEASON_PACKS'):              # (as build() does)
                    env['SEASON_PACKS'] = S.packs_font_safe(env['SEASON_PACKS'])
                out[n] = ('cap', nm, env)
            except (KeyboardInterrupt, SystemExit):
                raise
            except BaseException as e:                   # (swostest.Skipped: a SKIP before its build; any other stop is
                if type(e).__name__ == 'Skipped':        #  a case the gate cannot see)
                    out[n] = ('ret', f'SKIP: {e}'[:200])
                else:
                    out[n] = ('err', f'{type(e).__name__}: {e}'[:200])
    finally:
        S.build, S.Session.__init__, S.world8485, env0 = keep
        for k, v in env0.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return out


def _clear_names():
    import modver
    return sorted(set(getattr(modver, 'BUILD_SWITCHES', ())) | set(modver.TEST_VARS) | set(SWITCHES))


def _worker():
    """(a fresh interpreter, SEASON_PACKS set) stdin: {'cfile', 'envs': [env]} -> stdout: [[flags, bytes]] per env"""
    job = json.load(sys.stdin)
    import cobj
    import gplay
    import split
    import dplay   # noqa: F401  (gp_cflags' s3 helper)
    import engine
    import mkseason
    gp_tabs = (mkseason.gplay_tables() if mkseason.worlds() else []) + engine.gplay_tables()   # (patch.py's: sets the
    gplay.GS_ON[0] = any(t[2] in gplay.T2_SPECS for t in gp_tabs)    # packs' S7 ko_external - gp_s7 - and GS_ON, as the build)
    sp_tabs = (mkseason.splits() if mkseason.worlds() else []) + engine.split_tables()   # (and the stage banks: SS_NB)
    if any(st.get('table') is not None for *_, sp in sp_tabs for st in sp.get('stages') or []):
        gplay.SS_BANKS[:] = gplay.ss_banks(sp_tabs)
    gsrc = open(os.path.join(TOOLS, 'gplay.py')).read()
    expr = _flags_src(gsrc)
    clear = set(_clear_names()) | {k for k in os.environ if '_FORCE' in k}
    flagsets = []
    for env in job['envs']:
        for k in clear:
            os.environ.pop(k, None)
        os.environ.update({k: v for k, v in env.items() if k != 'SEASON_PACKS'})
        ns = dict(vars(gplay), split=split, nb=gplay.SS_BANKS[0], force=int(os.environ.get('GPLAY_FORCE') or 0), lang='it')
        flagsets.append(eval(expr, ns))
    from concurrent.futures import ThreadPoolExecutor
    uniq = sorted({tuple(f) for f in flagsets})
    with ThreadPoolExecutor(4) as ex:
        sizes = dict(zip(uniq, ex.map(lambda f: _size(cobj.compile_c(job['cfile'], list(f))), uniq)))
    json.dump([[f, sizes[tuple(f)]] for f in flagsets], sys.stdout)


def measure(packs, envs, cfile):
    """[(flags, bytes)] per env, in a fresh interpreter with SEASON_PACKS = packs"""
    env = {k: v for k, v in os.environ.items() if k not in set(_clear_names()) and '_FORCE' not in k}
    env['SEASON_PACKS'] = packs
    r = subprocess.run([sys.executable, os.path.abspath(__file__), '--worker'], input=json.dumps({'cfile': cfile, 'envs': envs}),
                       capture_output=True, text=True, env=env, cwd=os.path.dirname(TOOLS))
    assert r.returncode == 0, f'measure worker ({len(envs)} envs): {r.stderr[-1500:]}'
    return json.loads(r.stdout)


def _release():
    """(U, build.log path, world data name, the release's SWOS dir)"""
    import fixroot
    p = os.environ.get('GP3FIT_REL') or fixroot.release_dir()
    for c in (p, os.path.join(p, 'build.log'), os.path.join(p, '..', 'build.log')):
        if os.path.isfile(c):
            txt = open(c, errors='replace').read()
            ends = {int(m, 16) for m in re.findall(r'exe: gplay\.c obj3\+0xf000\.\.(0x[0-9a-f]+) ', txt)}
            assert ends, f'{c}: no "exe: gplay.c obj3+0xf000..END" line'
            d = os.path.dirname(c)
            st = os.path.join(d, 'SRC_STAMP.json')
            data = (json.load(open(st)).get('data') or {}).get('name') if os.path.isfile(st) else None
            data = data or sorted(set(re.findall(r'world5tm-[a-z0-9-]+', txt)))[0]
            return max(ends), c, data, os.path.join(d, 'SWOS')
    raise RuntimeError(f'GP3FIT_REL / release dir {p}: no build.log')


def release_packs(data):
    """buildrel.sh's SEASON_PACKS for world data `data`"""
    root = os.path.dirname(TOOLS)
    eu = sorted(os.path.join(root, 'packs', 'europe-1984-85', x) for x in os.listdir(os.path.join(root, 'packs', 'europe-1984-85'))
                if os.path.isdir(os.path.join(root, 'packs', 'europe-1984-85', x)))
    w = os.path.join(os.path.expanduser('~'), 'swos-mod', 'internal', 'world2526', data)
    ws = [os.path.join(w, ln.split()[0].lower()) for ln in open(w + '.txt') if ' file ' in ln]
    return ','.join(['ddr-1988-89', 'italia-1947-48', 'world-cup-1934'] + eu + ws)


def cases(cap):
    """{(pack set, env without SEASON_PACKS as sorted items): [scenarios]}"""
    out = {}
    for n, r in cap.items():
        if r[0] == 'cap':
            env = r[2]
            out.setdefault((env.get('SEASON_PACKS', ''), tuple(sorted((k, v) for k, v in env.items() if k != 'SEASON_PACKS'))), []).append(n)
    return out


def check(cfile, cs, rel_packs, rel_end, lim):
    """-> (base bytes, [(scenarios, env, cost, bytes left above the floor)])"""
    base = measure(rel_packs, [{}], cfile)[0][1]
    rows = []
    for packs in sorted({p for p, _e in cs}):
        keys = [k for k in cs if k[0] == packs]
        got = measure(packs, [dict(e) for _p, e in keys], cfile)
        rows += [(cs[k], dict(k[1]), b - base, lim - (rel_end + b - base)) for k, (_f, b) in zip(keys, got)]
    return base, rows


def test_gp3_testfit():
    import swreg
    import tempfile
    if os.environ.get('HOSTTEST_RELGATE', '') in ('', '0'):   # (MC 670: ~190 s - a release-gate test, not every run)
        return True, ('SKIP: release-gate test (~190 s): HOSTTEST_RELGATE=1 (+ GP3FIT_REL=c/RELxx, the release under test) '
                      'runs it - every scenario build of gplay.c against the release room')
    rel_end, log, data, rel_swos = _release()
    lim = swreg.OBJ3_GP3[1] - swreg.OBJ3_GP3_FLOOR
    band = band_scenarios()
    cap = capture(band, data, rel_swos)
    errs = [f'{n}: {r[1]}' for n, r in cap.items() if r[0] == 'err']
    skip = sorted(n for n, r in cap.items() if r[0] == 'ret')
    cs = cases(cap)
    cfile = os.path.join(TOOLS, 'gplay.c')
    base, rows = check(cfile, cs, release_packs(data), rel_end, lim)
    bad = [f'cannot see {e}' for e in errs]
    if abs(base - (rel_end - GP3_AT)) > BASE_TOL:
        bad.append(f'the release flags measure {base} B, the release links {rel_end - GP3_AT} B: the measure no longer matches')
    bad += [f'{"/".join(s[:3])}{"..." if len(s) > 3 else ""} {e}: +{d} B -> {left} B above the floor (< MARGIN {MARGIN})'
            for s, e, d, left in rows if left < MARGIN]
    worst = sorted(rows, key=lambda r: r[3])
    tw = open(cfile).read()                     # red twin: GP_KOSIZE for KOFORCE builds only (before 0cac681)
    a = '#if GP_KOFORCE || GP_FORCE '
    assert tw.count(a) == 1, 'gplay.c: the GP_KOSIZE condition changed'
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, 'gplay.c')
        open(f, 'w').write(tw.replace(a, '#if GP_KOFORCE '))
        for h in os.listdir(TOOLS):             # (gplay.c's own includes next to it: .h, cuprule.c, gplx.c ...)
            if h.endswith(('.h', '.c')) and h != 'gplay.c':
                os.symlink(os.path.join(TOOLS, h), os.path.join(t, h))
        tcs = {}                                # (the twin moves the GPLAY_FORCE builds without KOFORCE - KOFORCE's own
        for s, e, _d, _l in [r for r in worst if r[1].get('GPLAY_FORCE') and not r[1].get('GPLAY_KOFORCE')][:3]:
            k = next(k for k, v in cs.items() if v == s)   # minsize is older: those builds stay as they are)
            tcs[k] = s
        assert tcs, 'red twin: no GPLAY_FORCE case without KOFORCE among the scenarios'
        _tb, trows = check(f, tcs, release_packs(data), rel_end, lim)
    tworst = min(trows, key=lambda r: r[3])
    if tworst[3] >= 0:
        bad.append(f'red twin (GP_KOSIZE for KOFORCE only) NOT caught: worst {tworst[0][0]} +{tworst[2]} B, {tworst[3]} B left')
    assert not bad, bad
    w = worst[0]
    return True, (f'release gplay.c end {rel_end:#x} ({log}, data {data}), limit {lim:#x} ({lim - rel_end} B above the floor); '
                  f'release flags measured {base} B vs {rel_end - GP3_AT} B linked; {len(band)} band scenarios: {len(cap) - len(skip)} '
                  f'builds captured -> {len(rows)} distinct envs, all fit; worst {w[0][0]} ({len(w[0])} scen.) {w[1]} +{w[2]} B '
                  f'({w[3]} B left); {len(skip)} return before their build on this data ({", ".join(skip[:4])}...); '
                  f'red twin: {tworst[0][0]} +{tworst[2]} B, {-tworst[3]} B over - caught')


if __name__ == '__main__' and sys.argv[1:] == ['--worker']:
    _worker()
