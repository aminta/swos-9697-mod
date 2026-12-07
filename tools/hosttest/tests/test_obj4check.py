"""obj4check (tools/obj4check.py, MC 15/11: the 4.2 rc freeze's obj4 release-shape checker) on synthetic obj4 images
built from this checkout's swreg bands - a clean release shape PASSes, and each control is caught:
- (a) a planted all-zero page (and an --allow'ed one only reported);
- (b) a band overflow: PRACTICE filled to 100 B under its end (floor 256), and a linked extent past the file pages (a band
  past them is only info: the file ends at the highest linked byte, MC 17/11);
- (b) a log extent (a zero-filled table the build reports) counts as used;
- (c) a test-only band (CDKN) and a 4.3 reservation (MKTHOOK) with bytes in a release exe;
- the nested band rule (SLOW owns up to NAMEFIT), the log parser per exe ('OK <path>' sections, '... zero' skipped);
- --grep: a literal next to obj4 in code is a code hit with its swreg symbol, the same in a comment / docstring is a
  comment hit, a line without obj4 context is none; page-region constants of an obj4 module are listed.
HT_OBJ4_REL=<c/RELxx>: the real release dir too (report only: today's 42-int build has the zero pages the freeze packs)."""
import os
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
import obj4check as oc  # noqa: E402
import swreg  # noqa: E402

# (MC 15/11: classes come from the obj4 map only - a synthetic map with the freeze's classes, so these tests do not
# follow obj1-room.md's live edits; test_obj4check_real reads the real one)
MAP_ROWS = [('DRIB1V1', ''), ('DIFF', ''), ('KITS', ''), ('SWEFILE', ''), ('S7SWAP', ''), ('OBJ1MV', ''),
            ('SETPIECE', ''), ('FPORT', ' (test)'), ('S7GEO', ''), ('DIFF2', ''), ('SPX', ''), ('CDKN', ' (test)'),
            ('PRACTICE', ''), ('FPORT2', ' (test)'), ('S3C', ''), ('MKTHOOK', ' (4.3)'), ('MKTLOAD', ' (4.3)'),
            ('MKTAGE', ' (4.3)'), ('DRP8D', ' (4.3)'), ('S6', ' (4.3)'), ('SP_METER', ' (test)'), ('DIFF_TC', ' (test)'),
            ('STARS', ' (4.3)'),                                                                # (43-stars: 4.3, below COS4)
            ('GKSK', ' (4.3)'), ('KC50', ' (4.3)'), ('DBED', ' (4.3)'), ('STYLE', ' (4.3)'),       # (MC 23/11: A1K, A1S)
            ('COS4', ''), ('SWST', ' (4.3)'), ('NTPORT', ' (4.3)'), ('E2', ' (4.3)'),          # (26/11: MKT linked, COS4
            ('DRP8D_TC', ' (test)'), ('PRESS2_TC', ' (test)')]                                  #  a release band; 5.0 unlinked)
MAP = '## obj4 map (synthetic)\n\n| band | range | owner | linked |\n|---|---|---|---|\n' + ''.join(
    f'| {n}{c} | x | x | x |\n' for n, c in MAP_ROWS)
oc.set_map(text=MAP)
BL = oc.bands()
B = {n: (a, e) for n, a, e in BL}
# the freeze's shape (obj1-room.md Release order rule): every test-only band moved into the test region (>= 0x30000)
BLF = sorted([(n, a, e) for n, a, e in BL if oc.kind(n) != 'test-only']        # (4.2 freeze: already there in swreg)
             + [(n, a if a >= 0x30000 else 0x30000 + a, e if a >= 0x30000 else 0x30000 + e) for n, a, e in BL
                if oc.kind(n) == 'test-only'], key=lambda b: b[1])


def shape(pages, fill=()):
    """obj4 image of `pages` pages: every page non-zero (a marker byte at its start, outside every band's free room
    test), the given (start, end) ranges filled with 0x90."""
    o = bytearray(pages * 0x1000)
    for p in range(pages):
        o[p * 0x1000 + 0xFFF] = 0      # (kept zero)
    for a, e in fill:
        o[a:e] = b'\x90' * (e - a)
    return o


import modver  # noqa: E402
MKT = tuple(getattr(swreg, 'MKT_RELEASE', ())) + tuple(modver.RELEASE_ON_BAND[v] for v in modver.RELEASE_ON)
#   (26/11: a 4.3 release links the market and the RELEASE_ON switches - their bands are release ones then)


def clean(BL=BLF):
    """A release shape (the freeze's bands, BLF): every release band below OBJ4_PAGES linked with 1 KB (or less)
    used, every page non-zero. 26/11: the market linked (MKT_RELEASE bands as release ones; check with linked43=MKT)."""
    kind = lambda n: oc.kind(n, MKT)
    pages = -(-max(e for n, a, e in BL if kind(n) == 'release' and e < 0x30000) // 0x1000)   # (4.2 freeze: SREG2 last)
    fill = []
    for n, a, e in BL:
        if kind(n) != 'release' or e > pages * 0x1000:
            continue
        inner = [a2 for n2, a2, e2 in BL if n2 != n and a < a2 and e2 <= e]
        top = min(inner) if inner else e
        fill.append((a, a + min(0x400, top - a - 256 if top - a > 512 else (top - a) // 4)))
    o = shape(pages, fill)
    for p in range(pages):                              # (pages no band covers: a byte in each)
        if not any(o[p * 0x1000:(p + 1) * 0x1000]):
            hit = [n for n, a, e in BL if a < (p + 1) * 0x1000 and e > p * 0x1000]
            if not hit:
                o[p * 0x1000] = 1
    for p in range(pages):                              # (a zero page inside an unlinked band: link it lightly)
        if not any(o[p * 0x1000:(p + 1) * 0x1000]):
            for n, a, e in BL:
                if kind(n) == 'release' and a <= p * 0x1000 < e:
                    o[p * 0x1000] = 1
                    break
    return o


def test_obj4check_clean():
    o = clean()
    f, i, rows = oc.check_obj4(o, BLF, linked43=MKT)
    assert not f, f
    return True, f'{len(rows)} bands, {len(o) // 0x1000:#x} pages, 0 findings'


def test_obj4check_control_zero_page():
    o = clean()
    a, e = B['OBJ1MV']
    o[0x16000:0x17000] = bytes(0x1000)                  # (OBJ1MV's top page + nothing else there)
    f, i, _ = oc.check_obj4(o, BL)
    assert any(x.startswith('(a) zero page obj4+0x16000') for x in f), f
    f2, i2, _ = oc.check_obj4(o, BL, allow=[n for n, a2, e2 in BL if a2 < 0x17000 and e2 > 0x16000])
    assert not any('0x16000' in x for x in f2) and any('0x16000' in x and 'allowed' in x for x in i2), (f2, i2)
    return True, 'zero page 0x16000 caught; --allow reports it only'


def test_obj4check_control_overflow():
    o = clean()
    a, e = B['PRACTICE']
    o[a:e - 100] = b'\x90' * (e - 100 - a)
    f, _, _ = oc.check_obj4(o, BL)
    assert any(x.startswith('(b) band PRACTICE') and '100 B free' in x for x in f), f
    cut = (a // 0x1000 + 1) * 0x1000                    # (MC 17/11: the file ends at the highest LINKED byte - a band past
    o2 = clean()[:cut]                                  # the file pages is the norm, only its USED end must be inside)
    f2, i2, _ = oc.check_obj4(o2, BL)
    assert not any('PRACTICE' in x for x in f2) and any('band PRACTICE' in x and 'file pages end at' in x for x in i2), (f2, i2)
    f2, _, _ = oc.check_obj4(o2, BL, extents=[(a, cut + 0x40)])   # (a linked table the log reports, past the file pages)
    assert any(x.startswith('(b) band PRACTICE') and 'past the file pages' in x for x in f2), f2
    o3 = clean()
    f3, _, _ = oc.check_obj4(o3, BL, extents=[(B['KITS'][0], B['KITS'][1] - 64)])
    assert any(x.startswith('(b) band KITS') and '64 B free' in x for x in f3), f3
    return True, 'PRACTICE 100 B free caught, a band past the file end info only, a linked extent past it caught, a log extent counted (KITS 64 B)'


def test_obj4check_control_test_only():
    o = clean()
    o += bytes(max(0, B['MKTHOOK'][0] + 0x1000 - len(o), B['CDKN'][1] - len(o)))
    a, e = B['CDKN']
    o[a + 0x10] = 0xC3
    o[B['MKTHOOK'][0] + 4] = 0xC3
    f, _, _ = oc.check_obj4(o, BL)
    assert any(x.startswith('(c) test-only band CDKN') for x in f), f
    assert any(x.startswith('(c) unlinked (4.3) band MKTHOOK') for x in f), f
    return True, 'CDKN and MKTHOOK bytes caught'


def test_obj4check_nested_and_log():
    o = clean()
    _, _, rows = oc.check_obj4(o, BL)
    r = {n: (a, e) for n, k, a, e, u, fr in rows}
    if 'SLOW' in r and 'NAMEFIT' in B:
        assert r['SLOW'][1] == B['NAMEFIT'][0], r['SLOW']
    log = ('exe: x obj4+0xc000..0xc400 zero\nexe: kits obj4+0xf000..0xfda3 (3491 B), table obj4+0x10000..0x10c64\n'
           'exe: practice page obj4+0x1c800 (1860 B, 1212 B left)\nOK /x/c/R/SWOS/ITALIAN.EXE\n'
           'exe: y obj4+0x11000..0x1137d\nOK /x/c/R/gog/GERMAN.EXE\n')
    ex = oc.log_extents(log)
    assert ex['SWOS/ITALIAN.EXE'] == [(0xf000, 0xfda3), (0x10000, 0x10c64), (0x1c800, 0x1c800 + 1860)], ex
    assert ex['gog/GERMAN.EXE'] == [(0x11000, 0x1137d)], ex
    return True, 'SLOW owns up to NAMEFIT; log sections per exe, parked zero range skipped'


def test_obj4check_grep():
    P = f'{swreg.PRACTICE_AT:#X}'.replace('0X', '0x')                # (PRACTICE_AT's literal, whatever the layout)
    files = {
        'tools/a.py': f'X = 1\nsite = p.get(4, {P}, 16)\n# obj4 band at {P}\n'
                      f'def f():\n    """obj4 docstring {P}\n    more 0x1D000"""\n    return {P}\n',
        'tools/b.c': f'int x = {P}; /* obj4 0x1D400 */\n// obj4 0x1A800\n',
        'tools/c.py': f'NAME_AT = {P}                # a band kept outside swreg\nprint("obj4")\n',
    }
    hits = oc.grep_files(files)
    code = sorted((f, n, lit) for f, n, lit, s, c in hits if not c)
    com = sorted((f, n, lit) for f, n, lit, s, c in hits if c)
    assert ('tools/a.py', 2, P) in code, code
    assert ('tools/a.py', 7, P) not in code + com, (code, com)        # (no obj4 context on that line)
    assert ('tools/a.py', 3, P) in com and ('tools/a.py', 5, P) in com, com
    assert ('tools/b.c', 1, P) in code and ('tools/b.c', 1, '0x1D400') in com and ('tools/b.c', 2, '0x1A800') in com, (code, com)
    sym = {lit: s for f, n, lit, s, c in hits}
    assert 'PRACTICE_AT' in sym[P], sym
    asg = oc.grep_assign(files)
    assert ('tools/c.py', 1, P, [s for s in [sym[P]]][0]) in asg, asg
    return True, f'{len(code)} code / {len(com)} comment hits, {len(asg)} assignment'


def test_obj4check_map_classes():
    """The classes are the map's: a row's '(test)' / '(4.3)' and nothing else - the same band test-only in one map,
    release in another (MC 15/11: a CDKN reclassed by MC packs; a test-only CDKN with bytes is (c))."""
    assert oc.kind('CDKN') == 'test-only' and oc.kind('MKTAGE') == 'unlinked (4.3)' and oc.kind('KITS') == 'release'
    assert oc.kind('T3') == 'release'                                   # (outside the map)
    o = clean()
    a, e = B['FPORT']
    o += bytes(max(0, B['CDKN'][1] - len(o), e - len(o)))              # (4.2 freeze: test bands >= 0x35000)
    o[a + 0x10] = 0xC3                                                  # (control: a test switch's band linked)
    f, _, _ = oc.check_obj4(o, BL)
    assert any(x.startswith('(c) test-only band FPORT') for x in f), f
    try:
        oc.set_map(text=MAP.replace('| CDKN (test) |', '| CDKN |'))
        assert oc.kind('CDKN') == 'release'
        o2 = clean()
        o2 += bytes(max(0, B['CDKN'][1] - len(o2)))
        o2[B['CDKN'][0] + 0x10] = 0xC3
        f2, _, _ = oc.check_obj4(o2, BL)
        assert not any('(c)' in x and 'CDKN' in x for x in f2), f2
    finally:
        oc.set_map(text=MAP)
    return True, 'FPORT bytes (test) -> (c); CDKN release in the map -> no (c); classes only from the map'


def test_obj4check_real():
    rel = os.environ.get('HT_OBJ4_REL')
    if not rel:
        return True, 'SKIP: HT_OBJ4_REL not set'
    oc.set_map()
    try:
        ok, rep = oc.check_release(rel)
    finally:
        oc.set_map(text=MAP)
    lines = rep.splitlines()
    return True, f'report only ({"PASS" if ok else "FAIL"}): ' + ' | '.join(lines[:3])


def test_obj4check_static():
    """--static (MC 15/11 + 24/11): every OBJ4_PAGES line in ceiling form. Control: a synthetic checkout - a floor on an
    unaligned BOX_END 0xD080 (NOT ALIGNED), a floor on an ALIGNED KITS_END 0x11000 (FLOOR: MC 24/11 red twin, the
    SP_METER line before 43-style), a page_end() returning a raw END (NOT ALIGNED) are caught; (E + 0xFFF) // 0x1000,
    -(-E // 0x1000), E // 0x1000 + 1 and a page_end() that rounds up pass; this checkout's patch.py passes.
    MC 759 (a conditional page_end, mkthook's MKTT_END if TEST else MKTAGE_END): both arms are evaluated - green: both
    resolve under BSS_AT; red twins: the TEST arm unresolvable, the RELEASE arm unresolvable (the arm Python's lazy
    conditional would skip), an arm whose page ceiling passes BSS_AT (OVER CAP), a flag that is no bare name: all FAIL."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, 'tools'))
        w = lambda n, s: open(os.path.join(d, 'tools', n), 'w').write(s)
        w('swreg.py', 'BOX_END = 0xD080\nKITS_END = 0x11000\nPRACTICE_END = 0x1D400\nFPORT_END = 0x19000\nTAB_AT = 0x9100\n'
                      'LO_END = 0x2D800\nHI_END = 0x43C00\nOVER_END = 0x44100\nBSS_AT = 0x44000\n')
        pe = lambda r: f'def page_end():\n    import swreg\n    return ({r} + 0xFFF) & ~0xFFF    # c\n'
        w('cga.py', pe('(swreg.HI_END if TEST else swreg.LO_END)'))      # green: both arms, the test one up to BSS_AT
        w('cgb.py', pe('(swreg.NOPE_END if TEST else swreg.LO_END)'))    # red: the TEST arm unresolvable
        w('cgc.py', pe('(swreg.LO_END if TEST else swreg.NOPE_END)'))    # red: the RELEASE arm unresolvable
        w('cgd.py', pe('(swreg.OVER_END if TEST else swreg.LO_END)'))    # red: the TEST arm over BSS_AT
        w('cge.py', pe('(swreg.HI_END if os.environ.get("T") else swreg.LO_END)'))   # red: no bare flag
        w('cdkn.py', 'def page_end():\n    """x"""\n    import swreg\n    return swreg.PRACTICE_END\n')
        w('s6sea.py', 'def page_end():\n    """x"""\n    import swreg\n    return (swreg.BOX_END + 0xFFF) & ~0xFFF\n')
        w('patch.py', 'def f():\n'
                      '    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, swreg.BOX_END // 0x1000)   # c\n'
                      '    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, swreg.KITS_END // 0x1000)\n'
                      '    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, cdkn.page_end() // 0x1000)\n'
                      '    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.FPORT_END + 0xFFF) // 0x1000)\n'
                      '    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.PRACTICE_END // 0x1000))\n'
                      '    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, s6sea.page_end() // 0x1000)\n'
                      '    swe.OBJ4_PAGES = max(swe.OBJ4_BASE, swreg.TAB_AT // 0x1000 + 1)\n'
                      + ''.join(f'    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, {m}.page_end() // 0x1000)\n'
                                for m in ('cga', 'cgb', 'cgc', 'cgd', 'cge')))
        full = {n: (e, v, st) for n, e, v, st in oc.static_pages(root=d)}
        rows = {n: (v, st) for n, (e, v, st) in full.items()}
    assert rows[2] == (0xD080, 'NOT ALIGNED') and rows[3] == (0x11000, 'FLOOR') and rows[4] == (0x1D400, 'NOT ALIGNED'), rows
    assert rows[5][1] == rows[6][1] == rows[7][1] == rows[8][1] == 'rounds up', rows
    assert rows[9] == (0x44000, 'rounds up') and '[TEST=1 0x44000, TEST=0 0x2e000]' in full[9][0], full[9]
    assert rows[10] == (None, 'unresolved') and rows[11] == (None, 'unresolved'), (rows[10], rows[11])
    assert rows[12] == (0x45000, 'OVER CAP') and 'TEST=1 0x45000 > BSS_AT' in full[12][0], full[12]
    assert rows[13] == (None, 'unresolved'), rows[13]
    assert all(rows[k][1] in oc.BAD_STATIC for k in (10, 11, 12, 13)), rows
    real = oc.static_pages()
    bad = [r for r in real if r[3] in oc.BAD_STATIC]
    assert not bad, bad
    cond = [r for r in real if '[' in r[1]]
    assert cond and all('TEST=1' in r[1] and 'TEST=0' in r[1] for r in cond), cond   # (mkthook's line: both arms shown)
    return True, (f'floor on unaligned / ALIGNED END (red twin) / raw page_end caught, 4 ceiling forms pass; conditional '
                  f'page_end: both arms green, TEST / RELEASE arm unresolved + OVER CAP + non-flag test caught (MC 759); '
                  f'this checkout: {len(real)} lines, 0 bad, {len(cond)} conditional')


def test_obj4check_live_item_page():
    """MC 15/11: a zero page holding a linked item the build log reports (patch.py 'engine item ST ... obj4+A..B', the
    ledger's live zero state) is used - info, not a finding; controls: the same page with no logged item FAILs (a), and
    a log line giving a whole band's AT..END over a zero page is no live item (FAILs (a))."""
    o = clean()
    a = 0x5000
    if len(o) <= a + 0x1000:
        o += bytes(a + 0x1000 - len(o))
    o[a:a + 0x1000] = bytes(0x1000)
    lg = 'exe: engine item ST (live state, 144 B) obj4+0x5000..0x5090\nOK /x/c/R/SWOS/ITALIAN.EXE\n'
    ex, it = oc.log_extents(lg), oc.log_items(lg)
    assert it['SWOS/ITALIAN.EXE'] == {(0x5000, 0x5090)}, it
    f, i, _ = oc.check_obj4(o, BLF, ex['SWOS/ITALIAN.EXE'], items=it['SWOS/ITALIAN.EXE'])
    assert not any('0x5000' in x for x in f) and any('obj4+0x5000 used by a logged extent 0x5000..0x5090' in x for x in i), (f, i)
    f2, _, _ = oc.check_obj4(o, BLF)
    assert any(x.startswith('(a) zero page obj4+0x5000') for x in f2), f2
    a3, e3 = B['PRACTICE']                          # control 2 (MC 15/11): a log line with a whole band's range
    o3 = clean()                                    # over its zero page is no live item: still (a)
    p3 = a3 // 0x1000 * 0x1000
    o3[p3:p3 + 0x1000] = bytes(0x1000)
    ex3 = oc.log_extents(f'exe: PRACTICE band obj4+{a3:#x}..{e3:#x}\nOK /x/c/R/SWOS/ITALIAN.EXE\n')['SWOS/ITALIAN.EXE']
    f3, i3, _ = oc.check_obj4(o3, BL, ex3)
    assert any(x.startswith(f'(a) zero page obj4+{p3:#x}') for x in f3) and not any('logged extent' in x for x in i3), (f3, i3)
    return True, 'ST page used via its logged extent; without the log line it FAILs (a); a whole-band log range FAILs (a)'


def test_obj4check_market_linked():
    """43-mktbin-rb (MC 16/11): in a build whose log links the market (mkt_loaded), swreg.MKT_RELEASE bands are release
    bands - bytes allowed, the 256 B floor checked; without that log line they stay 4.3 ((c) on any byte); a 4.3 band
    outside MKT_RELEASE stays 4.3 either way (20/11: since 42-bssat the MKT bands are obj4's last, DRP8D a 4.2 band
    before them - the 'stays 4.3' witness is the map's first other 4.3 band)."""
    if not getattr(swreg, 'MKT_RELEASE', ()):
        return True, 'SKIP: no swreg.MKT_RELEASE on this branch'
    rel = MKT                                                   # (+ the RELEASE_ON bands: clean() links them, 26/11)
    on = 'exe: .CAR trailer C7 (...; after load / new: st_ovr, mkt_loaded, tr_new; before save: tk_save)\n'
    assert oc.market_linked(on) and not oc.market_linked('exe: .CAR trailer C7 (after load / new: st_ovr, tr_new)\n')
    BF = {n: (a, e) for n, a, e in BLF}                        # (clean() is the freeze's shape: test bands at 0x30000+)
    other = next(n for n, a, e in BLF if oc.kind(n) == 'unlinked (4.3)' and n not in rel)
    o = clean()
    n0 = len(o)
    o += bytes(max(0, -(-max(BF[n][1] for n in rel) // 0x1000) * 0x1000 - len(o)))

    def k_at(x):                                                # (the innermost band holding x, its class with rel linked)
        hold = [(e - a, n) for n, a, e in BLF if a <= x < e]
        return oc.kind(min(hold)[1], rel) if hold else 'release'
    for p in range(n0 // 0x1000, len(o) // 0x1000):             # (the added pages: a byte in each, where a release byte
        x = p * 0x1000 + 0x10                                   #  is allowed, outside MKTHOOK's floor test; (a) is not
        if not (BF['MKTHOOK'][0] <= x < BF['MKTHOOK'][1]) and k_at(x) == 'release':   # this test's)
            o[x] = 0x90
    a, e = BF['MKTHOOK']
    o[a:a + 0x400] = b'\x90' * 0x400
    f0, _, _ = oc.check_obj4(o, BLF)
    assert any(x.startswith('(c) unlinked (4.3) band MKTHOOK') for x in f0), f0
    f1, _, rows = oc.check_obj4(o, BLF, linked43=rel)
    assert not any('MKTHOOK' in x for x in f1 if not x.startswith('(a)')), f1
    assert not any(x.startswith('(c)') for x in f1), f1
    assert dict((n, k) for n, k, *_ in rows)['MKTHOOK'] == 'release', rows
    o[e - 0x80:e] = b'\x90' * 0x80                              # (128 B under its end: under the floor)
    f2, _, _ = oc.check_obj4(o, BLF, linked43=rel)
    assert any(x.startswith('(b) band MKTHOOK') and '0 B free' in x for x in f2), f2
    o[BF[other][0] + 4] = 0xC3
    f3, _, _ = oc.check_obj4(o, BLF, linked43=rel)
    assert any(x.startswith(f'(c) unlinked (4.3) band {other}') for x in f3), f3
    return True, f'{", ".join(rel)}: release when the market is linked (floor caught), 4.3 otherwise; {other} stays 4.3'
