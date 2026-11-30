"""4.3 the CPU market's obj4 pages (MC 20/11 ruling A): mkthook.check_pages asserts no empty page from MKTHOOK's page up
to the page of obj4's last LINKED byte (LEPatch.hi); the pages past it are trailing and patch.py's trim_tail (the one
trim, after p.save) drops them from the file. Green: MKTAGE half used, its later pages empty -> passes. Red twins: a zero
page planted BELOW the last linked byte (in MKTHOOK, in MKTAGE) -> AssertionError; a market build whose last linked byte
is below MKTAGE -> AssertionError. No exe needed (a stub of LEPatch's get / hi)."""
import os
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
import mkthook  # noqa: E402
import swe  # noqa: E402
import swreg  # noqa: E402


class _P:
    def __init__(self, hi):
        self.d = bytearray(max(mkthook.page_end(), -(-hi // 0x1000) * 0x1000))   # (MC 27/11: GPX links past MKTAGE's page)
        self.hi = {4: hi}
        for a in range(swreg.MKTHOOK_AT, hi, 0x100):        # (every linked page holds bytes)
            self.d[a] = 0x90

    def get(self, objn, off, n):
        assert objn == 4
        return self.d[off:off + n]


def _run(p):
    old, old_on = swe.MARKET, mkthook.on
    swe.MARKET = True
    mkthook.on = lambda: True                               # (cb31b1c: on() also needs World 2026-27 in the build's packs;
    env = {k: os.environ.pop(k) for k in list(os.environ) if k.endswith('_FORCE')}   # this stub IS such a market build)
    try:
        mkthook.check_pages(p)
    finally:
        swe.MARKET, mkthook.on = old, old_on
        os.environ.update(env)


def _fails(p, what):
    try:
        _run(p)
    except AssertionError as e:
        return str(e)
    raise AssertionError(f'check_pages accepted {what}')


def test_mktpages_trailing():
    hi = swreg.MKTAGE_AT + 0x2CB7                           # (the 088157a market build: mkth3 ends at obj4+0x2B0B7)
    trailing = (mkthook.page_end() - (-(-hi // 0x1000)) * 0x1000) // 0x1000
    assert trailing >= 1, 'the case needs a trailing empty page'
    _run(_P(hi))
    p = _P(hi)
    a = swreg.MKTAGE_AT + 0x1000 & ~0xFFF                   # (a whole MKTAGE page below hi)
    p.d[a:a + 0x1000] = bytes(0x1000)
    m1 = _fails(p, 'an empty MKTAGE page below the last linked byte')
    p = _P(hi)
    a = swreg.MKTHOOK_AT + 0x1000 & ~0xFFF
    p.d[a:a + 0x1000] = bytes(0x1000)
    m2 = _fails(p, 'an empty MKTHOOK page')
    m3 = _fails(_P(swreg.MKTLOAD_END - 0x100), 'a market build ending below MKTAGE')
    assert 'below the last linked byte' in m1 and 'below the last linked byte' in m2 and 'below MKTAGE' in m3, (m1, m2, m3)
    # (MC 27/11) a scenario build: DBED + DBSC off (RELEASE_ON), STYLE unlinked, GPX linked above -> the STYLE pages pass;
    # the same pages with every RELEASE_ON switch on (a release) -> refused
    ghi = swreg.GPX_AT + 0x152
    p = _P(ghi)
    for a in range(swreg.DBED_AT & ~0xFFF, swreg.GPX_AT):
        p.d[a] = 0
    for a in range(swreg.DBED_AT & ~0xFFF, swreg.DBED_AT):   # (the page's bytes below DBED: KC50 / GKSK - linked)
        p.d[a] = 0x90
    for a in range(swreg.DBSC_END & ~0xFFF, swreg.GPX_AT):   # (DBSC's last page: HDTT, GPX neighbours - keep it non-zero)
        p.d[a] = 0x90
    env = {v: os.environ.pop(v, None) for v in ('DBEDIT', 'DBSC', 'STARS')}
    try:
        os.environ['STARS'] = '1'
        _run(p)                                             # DBEDIT / DBSC unset = off: not a release
        os.environ.update(DBEDIT='1', DBSC='1')
        m4 = _fails(p, 'empty STYLE / DBED / DBSC pages with every RELEASE_ON switch on')
    finally:
        for v, x in env.items():
            os.environ.pop(v, None)
            if x is not None:
                os.environ[v] = x
    assert 'below the last linked byte' in m4, m4
    return True, f'{trailing} trailing empty page(s) accepted; empty page at obj4+{swreg.MKTAGE_AT + 0x1000 & ~0xFFF:#x} / ' \
                 f'obj4+{swreg.MKTHOOK_AT + 0x1000 & ~0xFFF:#x} below the last byte refused; end below MKTAGE refused'


def test_mktpages_load_prev():
    """mkthook.load_prev (442c44e, MC 20/11): LoadCareerFile's `call LoadFile` may lead to the original LoadFile or to
    4.2 team cache 1b+ tc_lfile (trailer.LABELS); red twin: any other target -> mktload's assert (the build FAILs)"""
    import struct
    import trailer
    site, lf0, tcl = 0x2319E, 0xA1000, 0xA3682
    d1 = bytearray(site + 16)
    d1[site] = 0xE8
    struct.pack_into('<i', d1, site + 1, lf0 - (site + 5))

    class P:
        def __init__(self, t):
            self.t = t

        def call_target(self, objn, off):
            assert (objn, off) == (1, site)
            return self.t

    old = dict(trailer.LABELS)
    try:
        trailer.LABELS.clear()
        assert mkthook.load_prev(P((1, lf0)), site, bytes(d1)) == (1, lf0)          # (no trailer: the original only)
        trailer.LABELS['tc_lfile'] = (0, tcl)
        assert mkthook.load_prev(P((1, lf0)), site, bytes(d1)) == (1, lf0)
        assert mkthook.load_prev(P((1, tcl)), site, bytes(d1)) == (1, tcl)
        bad = []
        for t in ((1, tcl + 4), (4, 0x27400), (1, lf0 + 1)):
            try:
                mkthook.load_prev(P(t), site, bytes(d1))
            except AssertionError as e:
                assert mkthook.TC_LFILE_SHA in str(e), e
                bad.append(t)
        assert len(bad) == 3, ('load_prev accepted', bad)
        trailer.LABELS.clear()
        try:
            mkthook.load_prev(P((1, tcl)), site, bytes(d1))
        except AssertionError:
            pass
        else:
            raise AssertionError('load_prev accepted tc_lfile\'s address with no trailer linked')
    finally:
        trailer.LABELS.clear()
        trailer.LABELS.update(old)
    return True, f'LoadFile + tc_lfile ({mkthook.TC_LFILE_SHA}) accepted; 3 other targets and tc_lfile without trailer refused'


def test_mktpages_fixups_over():
    """mkthook.fixups_over (66ceb5e's xtb_site used LEPatch.target, which asserts when there is NO fixup - every market
    release build FAILed at xt_block): [] for a site with no fixup; a fixup field overlapping the 5 bytes (starting 3
    before, inside, at the last byte) is reported; one ending just before / starting just after is not"""
    import struct

    class P:
        def __init__(self, at):
            self.recs = [[struct.pack('<BBhBI', 7, 0x10, a, 1, 0) for a in at]]

        def _page(self, objn, off):
            return 0, off
    xt = 0x100
    assert mkthook.fixups_over(P([]), 1, xt, 5) == []
    assert mkthook.fixups_over(P([xt - 4, xt + 5]), 1, xt, 5) == [], 'a fixup outside the 5 bytes reported'
    for a in (xt - 3, xt, xt + 4):
        assert mkthook.fixups_over(P([a]), 1, xt, 5) == [a], ('a fixup at', hex(a), 'not reported')
    return True, 'no fixup -> [] (no assert); fields at xt-3 / xt / xt+4 reported; xt-4 / xt+5 not'


def test_mktpages_layout():
    """MC 30/11: a release build (no MKT_TEST) links the market's bands exactly as swreg (mkthook.check_layout, called at
    the end of mkthook.patch with what the three links used): MKTHOOK / MKTLOAD / MKTAGE from their swreg starts to their
    swreg ends, a 256-B floor each, no test probe. Green: the P-1 layout (MKTHOOK_END = MKTLOAD_AT 0x27A60) passes.
    Red twins: an MKT_TEST build's layout (MKTLOAD + TEST_SPILL into MKTAGE, no floors) checked as a release; the same
    layout with one probe linked (mkt_wsnap); a band moved by 0x10 - each an AssertionError. An MKT_TEST build is not
    checked (release False)."""
    want = mkthook.swreg_layout()
    assert want == {'MKTHOOK': (0x26100, 0x27A60, 256), 'MKTLOAD': (0x27A60, 0x28C00, 256),
                    'MKTAGE': (0x28C00, 0x2D800, 256)}, want
    mkthook.check_layout(dict(want), {'mkt_load', 'mkt_season', 'mkt_restart'}, True)
    test = {'MKTHOOK': (swreg.MKTHOOK_AT, swreg.MKTHOOK_END, 0), 'MKTLOAD': (swreg.MKTLOAD_AT, swreg.MKTLOAD_END + 0x100, 0),
            'MKTAGE': (swreg.MKTAGE_AT + 0x100, swreg.MKTAGE_END, 0)}
    mkthook.check_layout(test, {'mkt_wsnap', 'mkt_tk'}, False)       # (an MKT_TEST build: not checked)
    reds = []
    for tag, lay, names in (('the MKT_TEST layout as a release', test, set()), ('a probe linked', dict(want), {'mkt_wsnap'}),
                            ('MKTLOAD moved by 0x10', dict(want, MKTLOAD=(0x27A70, 0x28C00, 256)), set())):
        try:
            mkthook.check_layout(lay, names, True)
        except AssertionError as e:
            reds.append(f'{tag}: {str(e)[:70]}')
            continue
        raise AssertionError(f'red twin passed: {tag}')
    return True, 'release layout = swreg (P-1); red twins FAIL: ' + ' | '.join(reds)
