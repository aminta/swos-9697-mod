"""43-mktswap (MC 666 / 669, the rc2 BLOCKER): the CPU market keys a team record's club by its occupant's HOME word
(CONVENTIONS 14d: identity = home, place = current), never by its row. An S7 crossing (Serie C <-> Serie D) puts each
club's shipped record into its new row (s7swap.c load_run's rec_copy: all but the row's own bytes 0..4, 23, 25), so the
row key gave a promoted Serie D club the relegated Serie C club's SmWorld squad, the relegated club none, and a human
career past a crossing MKT_E_PAIR at its reload. mkth3.c mkt_home(t) is the ONE row -> club step: mkt_hptr
(s7swap.py: s7_home_key) or the word itself; MKT_NOHOME (an S7 pool club with no home, a file outside 101..218) = not a
market club, no SMW5 read.
- source: no row-key arithmetic (`- 101`) left in mkthook.c / mkth3.c / mktload.c (mkthook.h's MKT_H* macros only);
  the macros used only by the listed sites, each with its MKT_NOHOME check before them (mkt_club_of: its callers');
- the 9 + 9 crossing rows of cf_italy's W84A.CAR (Shaved's row -> ident -> home walk, Unicorn on the save's own exe:
  internal/handoff/shaved-cf_italy-W84A-rows.txt) on the host market: per pair, H3-file (mkt_h3_team) and the sweep
  (mkt_h3_sweep over the cached records) - the Serie D club in the Serie C row keeps its own record (untouched: this
  host map has no Serie D file; the release's maps it, its own market squad there), the relegated Serie C club in the Serie D row shows its OWN market squad (= its squad at its home row, by name); red twin
  = the same with mkt_hptr 0 (row keying, rc2): both FAIL, the bug's proof printed per row;
- the human (mkt_job_end's mkt_club_any): a Serie D club in a Serie C row (LIGORNA in CAVESE's 102/91) keys by its
  home - the same club as at its start in 144/0 (this host map has no Serie D file: 0 both; the release map's Serie D
  clubs are market clubs: LIGORNA's own 1160, world_cf_italy asserts it in DOSBox); CAVESE in LIGORNA's 144/0 is still
  CAVESE's club; a pool club in a mapped row (home 0xFFFF) no club, its record untouched (MC 669 a);
- fit (MC 673 2): the MKT_RED=ROWCPU red twin on the release's MKTAGE room, test_mktswap_fit."""
import os
import re
import struct
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SRCS = ('mkthook.c', 'mkth3.c', 'mktload.c')
MACROS = ('MKT_HCODE', 'MKT_HORD', 'MKT_HKEY', 'MKT_HWHERE', 'MKT_HHERE')
# the sites (MC 666 a): load / new / restart / job + trade hooks (mkt_key, mkt_club_any), H3-file / xtra / trade (mkt_h3_team,
# mkt_sr_file), the sweeps (mkt_sweep), the window gate (mkt_offer_ok); mkt_club_of is called only with a mapped home
SITES = {'mkt_home', 'mkt_key', 'mkt_h3_team', 'mkt_sr_file', 'mkt_sweep', 'mkt_club_any', 'mkt_offer_ok', 'mkt_club_of',
         'mkt_home_row'}                       # (mkth3.c's MKT_RED_ROWCPU red twin only)
# cf_italy W84A.CAR's crossings (Shaved): row 102/a <-> row 144/b, each holding the other's home club
CROSS = [(52, 73), (54, 90), (55, 18), (62, 129), (73, 114), (78, 43), (86, 145), (91, 0), (94, 60)]
REL = os.environ.get('MKTSWAP_REL', os.path.expanduser('~/swos-mod/c/REL43rc2/SWOS/DATA'))   # (TMW5.144's records)
HUMAN_AT = 118


def _funcs(src):
    """{function name: body text} of a C file's top-level functions (a line at column 0 with `name(`, then `{`)"""
    out, name, body = {}, None, []
    for ln in src.splitlines():
        m = re.match(r'^[A-Za-z_][\w\s\*\(\)]*?\b(\w+)\s*\(', re.sub(r'__attribute__\(\(\w+\)\)\s*', '', ln))
        if m and not ln.startswith(('#', 'typedef', 'extern', 'struct ')) and not ln.rstrip().endswith(';'):
            if name:
                out[name] = '\n'.join(body)
            name, body = m.group(1), [ln]
        elif name:
            body.append(ln)
    if name:
        out[name] = '\n'.join(body)
    return out


def test_mktswap_source():
    """(MC 666 a / 669 b) no row key outside the helper; every MKT_H* use in a listed site, after its MKT_NOHOME check"""
    used = {}
    for f in SRCS:
        s = open(os.path.join(TOOLS, f)).read()
        code = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
        bad = [ln for ln in code.splitlines() if re.search(r'-\s*101u?\b', ln)]
        assert not bad, (f, 'row-key arithmetic outside mkthook.h MKT_H*', bad)
        for fn, body in _funcs(code).items():
            if any(m + '(' in body for m in MACROS):
                used[fn] = body
    assert set(used) <= SITES and {'mkt_key', 'mkt_h3_team', 'mkt_sweep', 'mkt_club_any'} <= set(used), sorted(used)
    for fn, body in used.items():
        if fn == 'mkt_club_of':     # (its two callers: mkt_h3_team and mkt_sweep, both after their MKT_NOHOME check)
            continue
        first = min(body.index(m + '(') for m in MACROS if m + '(' in body)
        chk = body.find('MKT_NOHOME')
        decl = re.search(r'=\s*MKT_HORD\(h\)|o = 2u \+ MKT_TEAM \* MKT_HORD\(h\)|MktCut cut = \{', body)
        assert chk >= 0, (fn, 'no MKT_NOHOME check')
        # (a macro before the check only in a declaration whose value is not used before it: mkt_club_any / mkt_sr_file)
        assert chk < first or (decl and fn in ('mkt_club_any', 'mkt_sr_file', 'mkt_home')) \
            or (fn in ('mkt_home', 'mkt_home_row') and 'MKT_NOHOME' in body.split('return')[-1]), (fn, 'MKT_H* before the check')
    calls = [fn for f in SRCS for fn, b in _funcs(re.sub(r'/\*.*?\*/', '', open(os.path.join(TOOLS, f)).read(),
                                                         flags=re.S)).items() if 'mkt_club_of(' in b and fn != 'mkt_club_of']
    assert sorted(calls) == ['mkt_h3_team', 'mkt_sweep'], calls
    h = open(os.path.join(TOOLS, 'mkthook.h')).read()
    assert '#define MKT_NOHOME      0xFFFFu' in h
    return True, f'no `- 101` in {", ".join(SRCS)}; MKT_H* in {len(used)} sites, each after MKT_NOHOME: {", ".join(sorted(used))}'


def _stub(h, pairs):
    """a cdecl s7_home_key stand-in: row word -> home word by a table (0 ends it), else the word"""
    tab = b''.join(struct.pack('<HH', r, m) for r, m in pairs) + bytes(4)
    ta = h.put_str(tab)
    asm = f"""bits 32
        mov eax, [esp + 4]
        movzx eax, ax
        mov ecx, {ta:#x}
    .l: mov edx, [ecx]
        test edx, edx
        jz .d
        cmp dx, ax
        jne .n
        shr edx, 16
        mov eax, edx
        ret
    .n: add ecx, 4
        jmp .l
    .d: ret
"""
    with tempfile.TemporaryDirectory() as t:
        open(os.path.join(t, 's.asm'), 'w').write(asm)
        subprocess.run(['nasm', '-f', 'bin', '-o', os.path.join(t, 's.bin'), os.path.join(t, 's.asm')], check=True)
        code = open(os.path.join(t, 's.bin'), 'rb').read()
    return h.put_str(code)


def _names(r):
    return [r[76 + 38 * s + 3:76 + 38 * s + 25].rstrip(b'\0').decode('latin-1') for s in range(16)
            if r[76 + 38 * s + 3]]


def _row(rec, row):
    """rec as load_run puts it into `row` (s7swap.c rec_copy: the row's bytes 0..4, 23, 25 kept)"""
    out = bytearray(rec)
    for b in (0, 1, 2, 3, 4, 23, 25):
        out[b] = row[b]
    return bytes(out)


def test_mktswap_cross():
    """(MC 666 c / d / f, 669 a) the 9 + 9 crossing rows: own squads by home; red twin = row keying (rc2)"""
    import test_mktbin as M
    import h3team as T
    import sm_run_blob as B
    if not M._have_w5() or not os.path.isfile(os.path.join(REL, 'TMW5.144')):
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build / REL43rc2 TMW5.144'
    files = M._w5_all()
    t102, t144 = files['TMW5.102'], open(os.path.join(REL, 'TMW5.144'), 'rb').read()
    rec = lambda d, o: d[2 + 684 * o:2 + 684 * (o + 1)]
    nm = lambda r: r[5:22].rstrip(b'\0').decode('latin-1')
    h = B.Host(B.market_bin(), B.loader_image())
    r, x = h.start(files, seed=1, profile=1)
    assert r == 0 and x, B.MKT_ERR.get(r, r)
    h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, M._tmpl()[2])
    abi = h.u32(x)                                     # (C windows first, as test_mktbin_h3_team: squads that moved)
    sz = struct.unpack(f'<{M.NSZ}H', h.rd(abi + 8, 2 * M.NSZ))
    A, MV = x + 4 + sz[0], x + 4 + sz[0] + sz[10]
    win = h.u32(abi + 8 + 2 * M.NSZ + 4 * 2)
    for kind, wno in ((1, 3), (0, 4), (1, 5), (0, 6)):
        assert h.call(win, x + 4, kind, wno, MV, A) == 0, (kind, wno)
    RI = {k: i for i, k in enumerate('GDMA')}
    buf, srb = h.put_str(bytes(684)), h.put_str(bytes(16))
    stub = _stub(h, [(102 | a << 8, 144 | b << 8) for a, b in CROSS] + [(144 | b << 8, 102 | a << 8) for a, b in CROSS]
                 + [(102 | 99 << 8, 0xFFFF)])          # (102/99: a pool club promoted there - no home)

    def team(r_, hptr):
        h.uc.mem_write(h.lsyms['mkt_hptr'], struct.pack('<I', hptr))
        h.uc.mem_write(buf, r_)
        h.uc.mem_write(srb, bytes(0xFF if v is None else RI[v] for v in T.shipped_roles(r_)))
        rc = h.call(h.lsyms['mkt_h3_team'], buf, srb)
        assert rc >= 0, B.MKT_ERR.get(rc, rc)
        return h.rd(buf, 684)

    lines, red = [], []
    for a, b in CROSS:
        X, D = rec(t102, a), rec(t144, b)              # (X: the Serie C club, relegated; D: the Serie D club, promoted)
        own = _names(team(X, 0))                       # (X's market squad at its home row, no crossing)
        inC, inD = _row(D, X), _row(X, D)              # (D in X's row 102/a, X in D's row 144/b)
        fixC, fixD = team(inC, stub), team(inD, stub)
        rc2C, rc2D = team(inC, 0), team(inD, 0)
        assert fixC == inC, (a, b, 'fix: the Serie D club in the Serie C row rewritten', nm(D))
        assert _names(fixD) == own, (a, b, 'fix: the relegated club in the Serie D row not its own squad', nm(X))
        moved = own != _names(X)                       # (X's squad changed in the windows: the D row's bug is visible)
        lines.append(f'row 102/{a}: holds {nm(D)}, rc2 H3 gives {nm(X) if set(_names(rc2C)) & set(own) else "?"}\'s squad, fix '
                     f'keeps {nm(D)}\'s; row 144/{b}: holds {nm(X)}, rc2 '
                     + ('its shipped 16' if rc2D == inD else '?') + f', fix {nm(X)}\'s market squad'
                     + (f' ({len(set(own) ^ set(_names(X))) // 2} moved)' if moved else ' (= shipped: no move yet)'))
        xs = set(_names(rc2C))                         # (rc2: X's SmWorld players framed on D's slot roles - by set)
        red.append((rc2C != inC and len(xs & set(own)) >= len(own) // 2 and not xs & set(_names(D)), rc2D == inD, moved))
    assert all(c and d for c, d, _ in red), ('red twin: row keying did not show the bug', red)
    assert sum(m for *_, m in red) >= 3, ('too few relegated clubs with moved squads to see the Serie D row bug', red)
    # the sweep (MC 666 a: the sweeps): the 18 crossed records cached, one non-crossed human record
    ptrs, recs = [], []
    for a, b in CROSS:
        for r_ in (_row(rec(t144, b), rec(t102, a)), _row(rec(t102, a), rec(t144, b))):
            recs.append(r_)
            ptrs.append(h.put_str(r_))
    ct = h.put_str(rec(t102, 1))
    want = {}
    for i, r_ in enumerate(recs):
        want[i] = team(r_, stub)
    for i, p in enumerate(ptrs):
        h.uc.mem_write(p, recs[i])
    h.uc.mem_write(h.lsyms['mkt_hptr'], struct.pack('<I', stub))
    h.uc.mem_write(h.lsyms['mkt_sw_rec'], struct.pack(f'<{len(ptrs)}I', *ptrs))
    h.uc.mem_write(h.lsyms['mkt_sw_n'], struct.pack('<I', len(ptrs)))
    h.uc.mem_write(h.lsyms['mkt_sw_ct'], rec(t102, 1)[:2])
    rc = h.call(h.lsyms['mkt_h3_sweep'], 0)
    assert rc >= 0, B.MKT_ERR.get(rc, rc)
    sw = [h.rd(p, 684) for p in ptrs]
    for i in range(len(ptrs)):
        assert _names(sw[i]) == _names(want[i]), (i, 'sweep != H3-file', nm(recs[i]))
    # the human (mkt_job_end -> mkt_club_any): LIGORNA in CAVESE's row = LIGORNA's club (its start's); CAVESE in LIGORNA's row = CAVESE's
    hum, hrc2 = {}, {}
    for tag, r_ in (('LIGORNA@102/91', _row(rec(t144, 0), rec(t102, 91))), ('CAVESE@144/0', _row(rec(t102, 91), rec(t144, 0))),
                    ('CAVESE@102/91', rec(t102, 91)), ('LIGORNA@144/0', rec(t144, 0)), ('pool@102/99', rec(t102, 99))):
        for hp, d in ((stub, hum), (0, hrc2)):
            h.uc.mem_write(h.lsyms['mkt_hptr'], struct.pack('<I', hp))
            h.uc.mem_write(ct, r_)
            h.call(h.lsyms['mkt_job_end'], ct)
            d[tag] = struct.unpack('<H', h.rd(x + 4 + HUMAN_AT, 2))[0]
            h.uc.mem_write(x + 4 + HUMAN_AT, struct.pack('<H', 0))
    assert hum['LIGORNA@102/91'] == hrc2['LIGORNA@144/0'] and hum['pool@102/99'] == 0, (hum, hrc2)   # (by home = its start's, no S7)
    assert hum['CAVESE@144/0'] == hrc2['CAVESE@102/91'] != 0, (hum, hrc2)   # (CAVESE's club as before the crossing)
    assert hrc2['LIGORNA@102/91'] == hrc2['CAVESE@102/91'] and hrc2['CAVESE@144/0'] == 0 and hrc2['pool@102/99'], \
        ('red twin: row keying did not give LIGORNA CAVESE\'s club', hrc2)
    pool = rec(t102, 99)
    assert team(pool, stub) == pool, 'a pool club in a mapped row rewritten'
    return True, ('; '.join(lines) + f'; sweep = H3-file on all {len(ptrs)}; human (club + 1) {hum}, row keying {hrc2}; '
                  'a pool club in 102/99 untouched')


MARGIN = 32             # (this measure vs cobj.link's real end - the sections' order and the band's 16-B start)


def _h3_size(src, extra):
    """mkth3.c's linked bytes (alloc PROGBITS sections, each at its alignment - test_gp3_testfit's _size) with the
    release build's -D list (mkthook.patch / h3_patch: the values do not change the code's size) + extra"""
    import cobj
    import difficulty
    import swreg
    flags = ['-I' + TOOLS, '-DMKT_SITES', '-DMKT_PROFILE0=0'] + swreg.mkt_flags() + \
        [f'-DMKT_OPT_SRCP={difficulty.SRCP}u', f'-DMKT_OPT_NB={difficulty.NB}u', '-DMKT_GM'] + extra
    at = 0
    for s in cobj._elf(cobj.compile_c(src, flags, sections=True)):
        if s['flags'] & 2 and s['type'] == 1 and s['size']:
            al = max(s['align'], 1)
            at = (at + al - 1) // al * al + s['size']
    return at


class _LinkP:
    """cobj.link's p for a size-only link (MC 704 (A)): no exe, the bytes and fixups dropped"""
    class le:
        page_size = 1 << 30

    def put(self, *a):
        pass

    def add_ptr(self, *a):
        pass

    def add_rel(self, *a):
        pass


class _AnyExt(dict):
    """every extern resolves (obj4 offset 0: the values do not change a section's size)"""
    def __contains__(self, k):
        return True

    def __getitem__(self, k):
        return (4, 0)


def _link_end(src, flags, at, roots):
    """the end cobj.link gives src's sections reachable from roots, linked at obj4+at (no limit: the caller compares)"""
    import cobj
    _, end, bss = cobj.link(_LinkP(), cobj.compile_c(src, flags, sections=True), at, (4, 0), externs=_AnyExt(_=(4, 0)),
                            text_obj=4, roots=roots)
    assert not bss, (src, bss)
    return end


def _mkt_test_layout(load_src, spill, data_roots):
    """(MC 704 (A)) an MKT_TEST build's three market links as mkthook.patch makes them (-DMKT_H4, MKTHOOK_AT ->
    MKTLOAD_AT -> MKTAGE_AT + spill; the same -D lists): {band: (start, end, limit)} + MKTT (mkttest.c) when the
    probes are not in load_src. Checked against the real mkt43 build's log lines (0x28b94 / 0x2d704 / 0x43da4, 6/12)"""
    import difficulty
    import mkthook
    import swreg
    base = ['-I' + TOOLS, '-DMKT_SITES', '-DMKT_PROFILE0=0'] + swreg.mkt_flags() + ['-DMKT_H4']
    h3f = base + [f'-DMKT_OPT_SRCP={difficulty.SRCP}u', f'-DMKT_OPT_NB={difficulty.NB}u', '-DMKT_GM']
    out = {'MKTLOAD': (swreg.MKTLOAD_AT, _link_end(load_src, base + ['-DMKT_Y0=126u', '-DMKT_BOX'], swreg.MKTLOAD_AT,
                                                   mkthook.LOAD_ROOTS + data_roots), swreg.MKTLOAD_END + spill),
           'MKTAGE': (swreg.MKTAGE_AT + spill, _link_end(os.path.join(TOOLS, 'mkth3.c'), h3f, swreg.MKTAGE_AT + spill,
                                                         mkthook.H3_ROOTS + ['mkt_sweep_one']), swreg.MKTAGE_END)}
    if not data_roots:
        out['MKTT'] = (swreg.MKTT_AT, _link_end(os.path.join(TOOLS, 'mkttest.c'), [], swreg.MKTT_AT,
                                                list(mkthook.TEST_DATA)), swreg.MKTT_END)
    return out


def _rel_h3_end():
    """the release's mkth3.c end: the highest 'CPU market h3 (mkth3.c): obj4+0x28c00..END' of its build.log (MKTFIT_REL =
    a release dir or its build.log, else fixroot.release_dir()'s)"""
    p = os.environ.get('MKTFIT_REL')
    if not p:
        sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))
        import fixroot
        p = os.path.dirname(fixroot.release_dir().rstrip('/'))
    log = p if p.endswith('.log') else os.path.join(p, 'build.log')
    ends = [int(m, 16) for m in re.findall(r'CPU market h3 \(mkth3\.c\): obj4\+0x[0-9a-f]+\.\.0x([0-9a-f]+)', open(log).read())]
    assert ends, ('no mkth3 line in', log)
    return max(ends), log


def test_mktswap_fit():
    """(MC 673 2) MKT_RED=ROWCPU - 43-mktswap's red twin, mkth3.c only (#ifdef MKT_RED_ROWCPU: mkt_home_row + every
    mkth3 site keyed by the row; any test build, world_cf_*'s GPLAY_FORCE ones) - fits MKTAGE on the release's room: the
    release's mkth3 end + ROWCPU's cost (mkth3.c with -DMKT_RED_ROWCPU minus without) <= MKTAGE_END - 256 (h3_patch's
    floor: a non-MKT_TEST build keeps it) - MARGIN. A release compiles none of it (REL43swp = the no-switch REL43swq, 8
    exes' md5). Red twin: ROWCPU inlined (2eafc81's mkt_home_row, not noinline) - its cf build stopped at 0x2d708."""
    import swreg
    u, log = _rel_h3_end()
    src = os.path.join(TOOLS, 'mkth3.c')
    base = _h3_size(src, [])
    cost = _h3_size(src, ['-DMKT_RED_ROWCPU']) - base
    room = swreg.MKTAGE_END - 0x100 - MARGIN
    with tempfile.TemporaryDirectory() as t:     # (the red twin: the same source with mkt_home_row inlined)
        red_src = os.path.join(t, 'mkth3.c')
        s = open(src).read()
        k = s.index('static __attribute__((noinline)) uint32_t mkt_home_row(')
        open(red_src, 'w').write(s[:k] + 'static uint32_t mkt_home_row(' + s[k + len('static __attribute__((noinline)) uint32_t mkt_home_row('):])
        for h in ('mkthook.h',):
            os.symlink(os.path.join(TOOLS, h), os.path.join(t, h))
        red = _h3_size(red_src, ['-DMKT_RED_ROWCPU']) - base
    assert u + cost <= room, (f'ROWCPU: release mkth3 end {u:#x} + {cost} B > {room:#x} (MKTAGE_END - 256 - {MARGIN})', log)
    assert u + red > room, (f'red twin: ROWCPU inlined costs {red} B, fits ({u:#x} + {red} <= {room:#x})', log)
    # (MC 704 (A)) the MKT_TEST layout, linked (cobj.link, size only): the probes in the MKTT band (mkttest.c), no spill ->
    # every band fits; MKTT inside the test region after CDKN, over no other band. Red twin: d7a5dce / fe48a24 (the
    # probes in mktload.c, TEST_SPILL 0x100) -> MKTLOAD 0x28d38 > 0x28d00 and h3 0x2d804 > 0x2d800
    import mkthook
    lay = _mkt_test_layout(os.path.join(TOOLS, 'mktload.c'), mkthook.TEST_SPILL, [])
    over = {k: (hex(e), hex(lim)) for k, (a, e, lim) in lay.items() if e > lim}
    assert mkthook.TEST_SPILL == 0 and not over, ('MKT_TEST layout: past a band end', over)
    a, e, _ = lay['MKTT']
    hit = [n for x, y, n in swreg.bands() if n != 'MKTT' and x < e and y > a]
    assert swreg.CDKN_END <= a and not hit, ('MKTT over another band', hit)
    with tempfile.TemporaryDirectory() as t:     # (the red twin: the probes' definitions back in mktload.c)
        red_src = os.path.join(t, 'mktload.c')
        s = open(os.path.join(TOOLS, 'mktload.c')).read()
        nm = lambda ln: (re.search(r'\b(mkt_\w+)', ln) or [None, None])[1]
        defs = {nm(ln): ln for ln in open(os.path.join(TOOLS, 'mkttest.c')) if ln.startswith('__attribute__')}
        assert set(defs) == set(mkthook.TEST_DATA), defs
        n = 0
        for ln in s.splitlines(True):
            if ln.startswith('extern ') and nm(ln) in defs:
                s, n = s.replace(ln, defs[nm(ln)]), n + 1
        assert n == len(defs), ('red twin: the externs in mktload.c', n)
        for h in ('mkthook.h',):
            os.symlink(os.path.join(TOOLS, h), os.path.join(t, h))
        open(red_src, 'w').write(s)
        rlay = _mkt_test_layout(red_src, 0x100, list(mkthook.TEST_DATA))
    rover = {k: (hex(e), hex(lim)) for k, (a, e, lim) in rlay.items() if e > lim}
    assert 'MKTAGE' in rover, ('red twin: the probes in MKTLOAD + TEST_SPILL 0x100 fit', rlay)
    fmt = lambda d: ', '.join(f'{k} {a:#x}..{e:#x} ({lim - e} B left)' for k, (a, e, lim) in d.items())
    return True, (f'ROWCPU cost {cost} B (noinline; inlined {red} B), release mkth3 end {u:#x} ({os.path.basename(os.path.dirname(log))}): '
                  f'{u + cost:#x} <= {room:#x} (MKTAGE_END {swreg.MKTAGE_END:#x} - 256 - {MARGIN}); red twin inlined '
                  f'{u + red:#x} > it; MKT_TEST layout linked: {fmt(lay)}; red twin (probes in mktload.c, spill 0x100): '
                  + ', '.join(f'{k} {e} > {lim}' for k, (e, lim) in rover.items()))
