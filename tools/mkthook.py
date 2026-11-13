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
    site = h2_site(p)
    flags = ['-I' + os.path.dirname(SRC), '-DMKT_SITES']
    if TEST:
        assert modver.is_test(), 'MKT_TEST: test builds only'
        flags.append('-DMKT_H4')
    ext = {k: swefile.LABELS[k] for k in FILE_LAYER}
    ext.update(MKT_D0=(2, site['D0']), MKT_ACPP=p.call_target(1, site['acpp']))
    syms, end, bss = cobj.link(p, cobj.compile_c(SRC, flags, sections=True), at, (4, 0), externs=ext,
                               limit=swreg.MKTHOOK_END, text_obj=4,
                               roots=['mkt_load', 'mkt_start', 'mkt_stop', 'mkt_records', 'mkt_ctx', 'mkt_err', 'mkt_line',
                                      'mkt_h2', 'mkt_job', 'mkt_job_team'])
    assert not bss, 'mkthook.c: no .bss (its state is in .data or in the DPMI block)'
    p.branch(1, site['acpp'], 0xE8, *syms['mkt_h2'][:2])    # h2: cseg_5A6A1's `call AddCareerPoolPlayer`
    LABELS.clear()
    LABELS.update(syms)
    print(f'exe: CPU market hooks (mkthook.c): obj4+{at:#x}..{end:#x} ({end - at} B, {swreg.MKTHOOK_END - end} B left '
          f'to MKTHOOK_END {swreg.MKTHOOK_END:#x}); h2 cseg_5A6A1 obj1+{site["acpp"]:#x}' + (' MKT_H4' if TEST else ''))
    return end


def h2_site(p):
    """obj1 site of h2 in the original exe: cseg_5A6A1's `call AddCareerPoolPlayer` (the job change's write-back loop,
    slots 15..0: and [A0+66h], 0FEh; mov [A0+71h], 0; call; dec D2; jns) - the one call of the three that h2 hooks
    (cseg_56129's and cseg_56615's stay). Its original target is checked to be AddCareerPoolPlayer (cpurefill /
    pidprobe's pattern: numForeignMarketPlayers2 * 42, after a ret); the site itself is the original call or an
    earlier hook's (chained through call_target)."""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    D0, D2 = r['D7'] - 28, r['D7'] - 20
    pk = lambda a: re.escape(struct.pack('<I', a))
    m = [x.start(1) for x in re.finditer(rb'\x80\x66\x66\xfe\x8b\x35' + pk(r['A0']) + rb'\xc6\x46\x71\x00(\xe8....)\x66\xff\x0d'
                                         + pk(D2) + rb'\x79', d1, re.S)]
    assert len(m) == 1, ('mkthook h2: cseg_5A6A1 site', m)
    at = m[0]
    t = at + 5 + struct.unpack_from('<i', d1, at + 1)[0]
    assert d1[t - 1] == 0xC3 and re.match(rb'\x66\xa1....\x66\xa3' + pk(r['D7']) + rb'\x66\xa1' + pk(r['D7']) +
                                          rb'\x66\xbb\x2a\x00', d1[t:t + 22], re.S), ('mkthook h2: AddCareerPoolPlayer', hex(t))
    cur = bytes(p.get(1, at, 5))
    assert cur == d1[at:at + 5] or cur[0] == 0xE8, ('mkthook h2: site not a call', cur.hex())
    return {'acpp': at, 'target': t, 'D0': D0}


def check_pages(p):
    """before the save: market linked => obj4 pages 18-24 in use (no empty page in a release)"""
    import modver
    if not on() or modver.is_test():
        return
    for page in range(17, 24):                  # (0-based: pages 18-24, 0x11000..0x18000; S7 + OBJ1MV fill 0x11800..0x16800)
        assert any(p.get(4, page * 0x1000, 0x1000)), f'mkthook: obj4 page {page + 1} empty in a release (MC 13/11)'
