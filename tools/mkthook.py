"""4.3 the CPU market's exe side (mkthook.c) at obj4 swreg.MKTHOOK_AT..MKTHOOK_END (pages 23-24, MC 13/11 final layout: last, after S7SWAP and OBJ1MV): MARKET.BIN's
loader, the career start (DPMI block, SMW5.DAT, PIDMAP.W5, sm_init through the table), then the hooks h1-h4.

Dormant until the market is on (swe.MARKET: World 2026-27 release builds from 4.3; MKT_TEST=1 test builds): no page,
no byte. On, it needs the engine's file layer (swefile, page 18: it sets swe.SWEFILE) and calls it through swefile's
symbols - no int 21h of its own. Pages are contiguous and a release carries no empty page (MC 13/11): check_pages()
asserts, before the exe is saved, that obj4's pages 18-24 are in use when the market is linked (S7SWAP fills
0x11800..0x15000, OBJ1MV 0x15000..0x16800; if a release ever lacks it, the hooks move down, never an empty page). MKT_TEST builds may carry an empty page
(test builds only) and link the test switch MKT_H4 (h4's check: cached record vs SmWorld; never in a release -
the build.log grep for 'MKT_H4' on the release exe is the gate)."""
import os

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mkthook.c')
TEST = os.environ.get('MKT_TEST') == '1'
LABELS = {}
FILE_LAYER = ('swe_fopen_r', 'swe_fread', 'swe_fclose')


def on():
    import swe
    return getattr(swe, 'MARKET', False) or TEST


def page_end():
    import swreg
    return (swreg.MKTHOOK_END + 0xFFF) & ~0xFFF


def prepare():
    """patch.py, before obj4 is sized: the market needs the file layer"""
    if on():
        import swe
        swe.SWEFILE = True


def patch(p):
    """links mkthook.c at obj4+MKTHOOK_AT, its file calls to swefile's (swefile.patch ran first); returns its end"""
    import cobj
    import modver
    import swefile
    import swreg
    at = swreg.MKTHOOK_AT
    assert p.le.obj(4).npages * 0x1000 >= page_end(), 'mkthook: obj4 pages (patch.py)'
    assert all(k in swefile.LABELS for k in FILE_LAYER), 'mkthook: the file layer is not linked (swefile)'
    flags = ['-I' + os.path.dirname(SRC)]
    if TEST:
        assert modver.is_test(), 'MKT_TEST: test builds only'
        flags.append('-DMKT_H4')
    ext = {k: swefile.LABELS[k] for k in FILE_LAYER}
    syms, end, bss = cobj.link(p, cobj.compile_c(SRC, flags, sections=True), at, (4, 0), externs=ext,
                               limit=swreg.MKTHOOK_END, text_obj=4,
                               roots=['mkt_load', 'mkt_start', 'mkt_stop', 'mkt_records', 'mkt_ctx', 'mkt_err', 'mkt_line'])
    assert not bss, 'mkthook.c: no .bss (its state is in .data or in the DPMI block)'
    LABELS.clear()
    LABELS.update(syms)
    print(f'exe: CPU market hooks (mkthook.c): obj4+{at:#x}..{end:#x} ({end - at} B, {swreg.MKTHOOK_END - end} B left '
          f'to MKTHOOK_END {swreg.MKTHOOK_END:#x})' + (' MKT_H4' if TEST else ''))
    return end


def check_pages(p):
    """before the save: market linked => obj4 pages 18-24 in use (no empty page in a release)"""
    import modver
    if not on() or modver.is_test():
        return
    for page in range(17, 24):                  # (0-based: pages 18-24, 0x11000..0x18000; S7 + OBJ1MV fill 0x11800..0x16800)
        assert any(p.get(4, page * 0x1000, 0x1000)), f'mkthook: obj4 page {page + 1} empty in a release (MC 13/11)'
