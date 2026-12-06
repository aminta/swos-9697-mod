"""4.3 the CPU market's exe side (mkthook.c) at obj4 swreg.MKTHOOK_AT..MKTHOOK_END (pages 23-24, MC 13/11 final layout: last, after S7SWAP and OBJ1MV): MARKET.BIN's
loader, the career start (DPMI block, SMW5.DAT, PIDMAP.W5, sm_init through the table), then the hooks h1-h4.
The save half (MC 13/11 S1, Q1-Q4): the 'MKT0' save item (seed, profile, on), the new career's market start
(engine.after_new: World 2026-27 only), the market stopped by any career load (engine.after_process, until the load
half reads NAME.MKT back), and SaveCareerFile's WriteFile chained through the trailer's SAVE_TAIL dword (after
careerworld's big-world tail): NAME.MKT next to a *.CAR through the file layer's atomic save.

Dormant until the market is on (swe.MARKET: World 2026-27 release builds from 4.3; MKT_TEST=1 test builds): no page,
no byte. On, it needs the engine's file layer (swefile, page 18: it sets swe.SWEFILE) and calls it through swefile's
symbols - no int 21h of its own. Pages are contiguous and a release carries no empty page (MC 13/11): check_pages()
asserts, before the exe is saved, that obj4's pages 18-24 are in use when the market is linked (S7SWAP fills
0x11800..0x15000, OBJ1MV 0x15000..0x16800; if a release ever lacks it, the hooks move down, never an empty page). MKT_TEST builds may carry an empty page
(test builds only) and link the test switch MKT_H4 (h4's check: cached record vs SmWorld; never in a release -
the build.log grep for 'MKT_H4' on the release exe is the gate)."""
import os
import struct
import re

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mkthook.c')
LOAD_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mktload.c')   # the load half (MKTLOAD band)
TEST = os.environ.get('MKT_TEST') == '1'
TEST_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mkttest.c')   # MKT_TEST's probes (MKTT band)
TEST_SPILL = 0                          # (P-1 29/11: an MKT_TEST build's MKTLOAD ended 0x100 into MKTAGE - its probes, mkt_wsnap
#                                        404 B + the ticks; MC 704 (A): those probes are mkttest.c's in the test region's MKTT
#                                        band, so no spill - the bands keep the release's starts, only their floors dropped;
#                                        a release build's layout is swreg's exactly)
TEST_DATA = ('mkt_wsnap', 'mkt_wvirt', 'mkt_test_mv', 'mkt_test_rc')   # (mkttest.c's, mktload.c's MKT_H4 externs)
LABELS = {}
FILE_LAYER = ('swe_fopen_r', 'swe_fread', 'swe_fclose', 'swe_fwrite', 'swe_save_atomic_cb')


WORLD = 5                                       # the market's world: World 2026-27 careers only (MKT0 world_only, W5.tsv)


def on():
    """linked: MKT_TEST, or swe.MARKET (every build since 43-abi11) in a build that has the World 2026-27 career world.
    A build without it (1996-97 / historic-only scenario builds, test_difficulty's, test_drp's) has no XTRA, so no xleft
    for the trade hooks, and no career the market could run in: the market stays out (no band, no MKT0, no XP5 files)."""
    import swe
    if TEST:
        return True
    if not getattr(swe, 'MARKET', False):
        return False
    import mkseason
    return WORLD in mkseason.worlds()


def page_end():
    import swreg
    return ((swreg.MKTT_END if TEST else swreg.MKTAGE_END) + 0xFFF) & ~0xFFF    # (MKTAGE, the last linked band: the NEW
    #  CAREER rows + mkth3.c, 15/11; OBJ4_PAGES; trim_tail drops the pages past the code, MC 20/11 A. MKT_TEST: up to the
    #  MKTT band, MC 704 (A))


def test_patch(p):
    """(MC 704 (A), MKT_TEST builds only) links mkttest.c - the probes mktload.c's MKT_H4 code reads and writes - at
    obj4+swreg.MKTT_AT, the test region's last band (after CDKN, up to BSS_AT): no byte of it may overlap another band
    (swreg.bands(): CDKN or any other test band), the range must be free; returns {name: (obj, offset)} for the externs"""
    import cobj
    import modver
    import swreg
    assert TEST and modver.is_test(), 'mkttest: MKT_TEST test builds only'
    a, e = swreg.MKTT_AT, swreg.MKTT_END
    assert p.le.obj(4).npages * 0x1000 >= page_end() >= e, 'mkttest: obj4 pages (patch.py)'
    hit = [(n, hex(x), hex(y)) for x, y, n in swreg.bands() if n != 'MKTT' and x < e and y > a]
    assert not hit, ('mkttest: the MKTT band overlaps', hit)
    assert not any(p.get(4, a, e - a)), 'mkttest: obj4+MKTT_AT not free'
    syms, end, bss = cobj.link(p, cobj.compile_c(TEST_SRC, [], sections=True), a, (4, 0), externs={}, limit=e,
                               text_obj=4, roots=list(TEST_DATA))
    assert not bss, 'mkttest.c: no .bss'
    hit = [(n, hex(x), hex(y)) for x, y, n in swreg.bands() if n != 'MKTT' and x < end and y > a]
    assert a < end <= e and not hit, ('mkttest: linked past MKTT / over a band', hex(end), hit)
    LINKED['MKTT'] = (a, e, 0)
    LABELS.update(syms)
    print(f'exe: CPU market test probes (mkttest.c): obj4+{a:#x}..{end:#x} ({end - a} B, {e - end} B left to MKTT_END '
          f'{e:#x}); MKT_TEST only')
    return {k: syms[k][:2] for k in TEST_DATA}


ITEM = 'MKT0'                                   # the save item {seed u32, profile u8, on u8, pad 2} (MC 13/11 S1)
MKT_SIZE = 8                                     # (its bytes: bigtables.room_items pays them, MC 23/11)
# 4.3 the NEW CAREER row (Davide 14/11, texts ok'd via Regia): the market's profile, the engine's 0 realistic / 1 calm
# Under SWOS++ the row is not added (its menus are its own) and the market still runs, with the default profile 0
# REALISTICO: a STATED choice (MC 14/11) - mkt_new_in has no SWOS++ test, mkt_profile stays 0 (harness: mkt_spp_career).
ROW = {'it': ('MERCATO CPU', 'REALISTICO', 'TRANQUILLO', 'DISATTIVATO'), 'en': ('CPU MARKET', 'REALISTIC', 'CALM', 'OFF'),
       'fr': ('MERCATO CPU', 'REALISTE', 'CALME', 'DESACTIVE'),
       'de': ('CPU-TRANSFERMARKT', 'REALISTISCH', 'RUHIG', 'AUS')}
# (M-c, Davide 14/11 via Regia: the third value OFF, the row's DEFAULT - it opens on it at every NEW CAREER flow:
#  mkt_rowseen, cleared by a career start / load; FIRE cycles REALISTICO -> TRANQUILLO -> DISATTIVATO. OFF = MKT0 on 0,
#  no market, no .MKT - as a career from before 4.3 (no MKT0): both load silently off. SWOS++: no row, mkt_profile keeps
#  its .data 0 = REALISTICO, MC 14/11)
OFF = 2                                         # (mkt_profile's OFF value; 0 / 1 = the engine's profiles)
# 4.3 A' (Davide 27/11 via Regia, on MC's ruling + Mercato's M quote): the 4.3 exe has no CPU window / season-end
# driver, so the CPU MARKET and AGEING rows would change nothing: they are NOT shown (ROWS False: MENU_ASM not linked,
# careerMenu's init / after-draw left to the game). Every new career takes PROFILE0 (REALISTICO) / ageing NO;
# careers saved with the market OFF (4.3 rows, or 4.2: no MKT0) stay off on load. The rows come back
# with the driver (4.3.x / 5.0): ROWS True, menu_patch as before. Harness: mkt_rows_absent (+ its red twin); the
# scenarios that need another profile / AGEING SI poke mkt_profile / mkt_ageing at the NEW CAREER screen.
ROWS = os.environ.get('MKT_ROWS') == '1'         # (MKT_ROWS=1: test builds only - mkt_rows_absent_red's build)
PROFILE0 = 0                                    # (A'-ON, Davide 27/11 via Regia: every new career REALISTICO + AGEING NO, as SWOS++)
# 4.3 the second NEW CAREER row (Davide 12/11 + 15/11 option 1): the ageing option, chosen at the career start, fixed for
# the career, default NO (it opens on NO at every NEW CAREER flow, as the market row on OFF); FIRE toggles. mkt_ageing:
# 0 NO, 1 SI -> MKT0's ageing byte (mktload.c mkt_new_in). Its texts as README / notes-4.3 name it.
AGE = {'it': ('INVECCHIAMENTO', 'NO', 'SI'), 'en': ('AGEING', 'NO', 'YES'), 'fr': ('VIEILLISSEMENT', 'NON', 'OUI'),
       'de': ('ALTERN', 'NEIN', 'JA')}
ROW_W = 120                                     # (the label / value boxes: START CAREER AS's, x 30 / 154, 120 wide)
NE, LBL, VAL, NEXT = 12, 8, 9, 10               # careerMenu's entries: 12; ours copy START CAREER AS (8 / 9), above
ROW_DY = 20                                     #  CHOOSE TEAM (10): y 105 + 20 = 125, the ageing row 145 (the gap to
                                                #  165; no re-pitch)
MENUSZ = 6500                                   # (g_currentMenu's size, as ffp.py / uprize.py / cpucards: the row's room check)

MENU_ASM = r"""
; ---- the NEW CAREER rows MERCATO CPU and INVECCHIAMENTO (careerMenu's entries NE / NE+1 and NE+2 / NE+3 = copies of
;      LBL / VAL, ROW_DY and 2 x ROW_DY lower): VAL -> NE+1 -> NE+3 -> NEXT; FIRE on the market value cycles mkt_profile
;      (the word the string table shows: 0 REALISTICO, 1 TRANQUILLO, 2 DISATTIVATO - the default the row opens on, once
;      per NEW CAREER flow: ROWSEEN), on the ageing value toggles mkt_ageing (0 NO - the default -, 1 SI)
mkt_mi:
    call PREV_INIT
    jmp mkt_madd
mkt_mf:
    call PREV_FIN
mkt_madd:
    pushad
    cmp byte [SWOSPP], 0FFh             ; SWOS++ running: no rows (the market runs with the default profile, REALISTICO,
    jne .x                              ;  and ageing NO)
    mov ebx, MENU_
    cmp word [ebx + 10h], NE            ; (the game's 12 entries, nothing after them: not added yet)
    jne .x
    lea edx, [ebx + 16h + NE * 38h]     ; the entries' end = the tail's start: what UnpackMenu stored after them (+12h
    mov ecx, [ebx + 12h]                ;  its end; NATIONALITY's 'ENG' text, entry 7 +26h -> tail+0, M-b 14/11;
    lea eax, [ecx + 4 * 38h]            ;  the same move as ffp.py's ff_biz / uprize.py)
    lea edi, [ebx + MENUSZ_]
    cmp eax, edi
    ja .x                               ; (no room for four more entries in g_currentMenu: MC 14/11, at run time)
    sub ecx, edx
    jb .x                               ; (an end before the entries': not this layout)
    lea esi, [edx + ecx - 1]            ; the tail moved up by the four new entries (backwards: it overlaps)
    lea edi, [esi + 4 * 38h]
    std
    rep movsb
    cld
    mov ecx, [ebx + 12h]
    lea esi, [ebx + 16h + 26h]
    mov eax, NE
.p: mov edi, [esi]                      ; each entry's text pointer into the tail: moved with it
    cmp edi, edx
    jb .q
    cmp edi, ecx
    jae .q
    add dword [esi], 4 * 38h
.q: add esi, 38h
    dec eax
    jnz .p
    mov edi, edx                        ; LBL / VAL copied twice: NE / NE+1 and NE+2 / NE+3
    lea esi, [ebx + 16h + LBL * 38h]
    mov ecx, 2 * 38h
    rep movsb
    lea esi, [ebx + 16h + LBL * 38h]
    mov ecx, 2 * 38h
    rep movsb
    lea edi, [ebx + 16h + NE * 38h]
    mov word [edi + 2], NE
    mov dword [edi + 26h], S_LBL
    add word [edi + 16h], ROW_DY
    mov word [edi + 38h + 2], NE + 1
    mov dword [edi + 38h + 26h], TAB
    mov dword [edi + 38h + 2Ah], mkt_tog
    add word [edi + 38h + 16h], ROW_DY
    mov byte [edi + 38h + 0Ah], VAL     ; VAL -> NE+1 -> NE+3 (and the skip links that were the same)
    mov byte [edi + 38h + 0Bh], NE + 3
    mov byte [edi + 38h + 12h], VAL
    mov byte [edi + 38h + 13h], NE + 3
    mov word [edi + 70h + 2], NE + 2
    mov dword [edi + 70h + 26h], S_ALBL
    add word [edi + 70h + 16h], 2 * ROW_DY
    mov word [edi + 0A8h + 2], NE + 3
    mov dword [edi + 0A8h + 26h], TAB2
    mov dword [edi + 0A8h + 2Ah], mkt_atog
    add word [edi + 0A8h + 16h], 2 * ROW_DY
    mov byte [edi + 0A8h + 0Ah], NE + 1 ; NE+1 -> NE+3 -> NEXT
    mov byte [edi + 0A8h + 0Bh], NEXT
    mov byte [edi + 0A8h + 12h], NE + 1
    mov byte [edi + 0A8h + 13h], NEXT
    lea esi, [ebx + 16h + VAL * 38h]
    mov byte [esi + 0Bh], NE + 1
    cmp byte [esi + 13h], NEXT
    jne .s
    mov byte [esi + 13h], NE + 1
.s: lea esi, [ebx + 16h + NEXT * 38h]
    cmp byte [esi + 0Ah], VAL
    jne .t
    mov byte [esi + 0Ah], NE + 3
.t: cmp byte [esi + 12h], VAL
    jne .n
    mov byte [esi + 12h], NE + 3
.n: mov word [ebx + 10h], NE + 4
    add dword [ebx + 12h], 4 * 38h
    cmp byte [ROWSEEN], 0               ; (this NEW CAREER flow's first view: the defaults, DISATTIVATO and NO)
    jne .x
    mov word [PROFILE], OFF_
    mov word [AGEING], 0
    mov byte [ROWSEEN], 1
.x: popad
    ret

mkt_tog:
    mov ax, [PROFILE]
    inc ax
    cmp ax, OFF_
    jbe .w
    xor ax, ax
.w: mov [PROFILE], ax
    jmp DRAWITEM

mkt_atog:
    xor word [AGEING], 1
    jmp DRAWITEM

align 4
TAB: dd PROFILE                         ; (type 10: the word, its first index, the strings)
    dw 0
    dd S_V0, S_V1, S_V2
TAB2: dd AGEING
    dw 0
    dd S_A0, S_A1
S_LBL: db LBL_S, 0
S_V0: db V0_S, 0
S_V1: db V1_S, 0
S_V2: db V2_S, 0
S_ALBL: db ALBL_S, 0
S_A0: db A0_S, 0
S_A1: db A1_S, 0
"""


def prepare():
    """patch.py, before obj4 is sized and before trailer.patch: the market needs the file layer; its save item and the
    new-career / load callbacks (bound late: trailer.late)"""
    if on():
        import engine
        import swe
        swe.SWEFILE = True
        engine.save_item(ITEM, MKT_SIZE, world_only=True)
        engine.after_new('mkt_new')
        engine.after_process('mkt_loaded')
        engine.after_process('mkt_xl_load')     # (item 3 7d: the transfer list from the .CAR's 5 at every load + NAME.MKT's
                                                #  HOSTX tag XLIST, read by mkt_loaded just before - after_load runs first)
        engine.after_load('mkt_prevslot')       # (R, the Gueye fix 29/11: a 4.2 .CAR's change list onto this data - before
        #                                          the load tail's w_chg and any LoadTeamFile; mktload.c. It then calls
        #                                          mkt_age_load: ONE callback, the trailer's world cave has 8 B left)
        #                                          (mkt_age_load: COLONNA GIOCATORI: MKT0's ageing bit 1 <-> the row; a new career
        engine.after_new('mkt_age_new')         #  keeps the session's value - after mkt_new, which zeroes the item)
        engine.after_season('mkt_season')       # (MC 30/11: the fallback's restart at the career's next season start - a
                                                #  waiting market (on 2) only; sacups' DONE, bound by engine.bind below)
        engine.before_save('mkt_xl_save')       # (its first 5 back into the .CAR, the rest into HOSTX, at every save;
                                                #  before the .CAR's write and mkt_saved's NAME.MKT)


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
    flags = ['-I' + os.path.dirname(SRC), '-DMKT_SITES', f'-DMKT_PROFILE0={0 if ROWS else PROFILE0}'] \
        + swreg.mkt_flags()
    assert not ROWS or (TEST and modver.is_test()), 'MKT_ROWS: MKT_TEST test builds only (4.3 A\': no rows)'
    if TEST:
        assert modver.is_test(), 'MKT_TEST: test builds only'
        flags.append('-DMKT_H4')
    red = [v for v in os.environ.get('MKT_RED', '').split(',') if v]   # (MC 30/11: red twins = THIS tree's build with a
    if red:                                                             #  red switch, e.g. MKT_RED=NOC -> -DMKT_RED_NOC)
        assert modver.is_test() and (TEST or red == ['ROWCPU']) and all(v.isalnum() and v.isupper() for v in red), \
            'MKT_RED: MKT_TEST test builds only (ROWCPU: any test build - world_cf\'s GPLAY_FORCE, 43-mktswap\'s red twin)'
        flags += [f'-DMKT_RED_{v}' for v in red]
    ext = {k: swefile.LABELS[k] for k in FILE_LAYER}
    ext.update(MKT_D0=(2, site['D0']), MKT_ACPP=p.call_target(1, site['acpp']))
    import careerworld
    import engine
    import trailer
    assert 'tails' in trailer.INFO, 'mkthook: the .CAR trailer has no SAVE_TAIL (a market build has a big world)'
    save_dd = trailer.INFO['tails'][0]
    cw = careerworld.LABELS['sites']
    ext.update(MKT_A0=(2, site['A0']), MKT_CT=(2, cw['cfb'] + 0xDB80), MKT_SAVE_PREV=p.target(1, save_dd),
               MKT_WORLD=(cw['slt'][0], cw['slt'][1] + careerworld.WORLD_BYTE))
    syms, end, bss = cobj.link(p, cobj.compile_c(SRC, flags, sections=True), at, (4, 0), externs=ext,
                               limit=swreg.MKTHOOK_END, text_obj=4,
                               roots=['mkt_load', 'mkt_start', 'mkt_stop', 'mkt_file_ok', 'mkt_ctx', 'mkt_err', 'mkt_line',
                                      'mkt_h2', 'mkt_job', 'mkt_job_team', 'mkt_item', 'mkt_profile', 'mkt_seed_force',
                                      'mkt_save_rc', 'mkt_save_tail', 'mkt_save_car', 'mkt_rowseen', 'mkt_ageing',
                                      'mkt_dpmi', 'mkt_pass', 'mkt_car', 'mkt_car_name', 'mkt_from', 'mkt_wbuf',
                                      'mkt_waitp', 'mkt_name', 'mkt_prevslot_in', 'mkt_ps_log']
                                     + (['mkt_tk', 'mkt_dfree'] if TEST else []))
    assert not bss, 'mkthook.c: no .bss (its state is in .data or in the DPMI block)'
    assert TEST or not {'mkt_tk', 'mkt_dfree'} & set(syms), 'mkthook: the tick / DPMI probes in a release build (MKT_TEST only, MC 14/11)'
    p.branch(1, site['acpp'], 0xE8, *syms['mkt_h2'][:2])    # h2: cseg_5A6A1's `call AddCareerPoolPlayer`
    p.retarget(1, save_dd, *syms['mkt_save_tail'][:2])      # SaveCareerFile's WriteFile, then NAME.MKT
    engine.ITEM_AT[ITEM] = syms['mkt_item'][:2]
    LABELS.clear()
    LABELS.update(syms)
    import swe
    assert end + (0 if TEST else 256) <= swreg.MKTHOOK_END, ('mkthook: under the 256 B floor of MKTHOOK_END (MC 14/11; '
        'MKT_TEST builds: the band end only - their tick / DPMI probes, never released, P-1 29/11)', hex(end))
    # the NEW CAREER rows (MENU_ASM: MERCATO CPU + INVECCHIAMENTO, 15/11) in MKTAGE, the band reserved for the ageing
    # item: its first bytes share MKTLOAD's last page, so no page is added while it ends there (page_end)
    mend = menu_patch(p, swreg.MKTAGE_AT + TEST_SPILL, syms, swe.LANG[0]) if ROWS else swreg.MKTAGE_AT + TEST_SPILL   # (A': no rows, 4.3)
    assert mend <= min(swreg.MKTAGE_END, page_end()), ('mkthook: the NEW CAREER rows past MKTAGE / its page', hex(mend))
    print(f'exe: CPU market hooks (mkthook.c): obj4+{at:#x}..{end:#x} ({end - at} B, {swreg.MKTHOOK_END - end} B left '
          f'to MKTHOOK_END {swreg.MKTHOOK_END:#x}); the NEW CAREER rows obj4+{swreg.MKTAGE_AT:#x}..{mend:#x} '
          f'({mend - swreg.MKTAGE_AT} B of MKTAGE\'s {swreg.MKTAGE_END - swreg.MKTAGE_AT}'
          + ('' if ROWS else f'; not shown (A\'), profile {PROFILE0}, ageing NO') + '); h2 cseg_5A6A1 '
          f'obj1+{site["acpp"]:#x}; save item {ITEM}, SAVE_TAIL -> mkt_save_tail' + (' MKT_H4' if TEST else ''))
    LINKED.clear()
    h3_patch(p, ext, flags, mend)
    LINKED['MKTHOOK'] = (at, swreg.MKTHOOK_END, 0 if TEST else 256)
    end = load_patch(p, ext, flags)
    check_layout(LINKED, set(LABELS), not TEST)
    return end


LINKED = {}             # band -> (start, end, floor) as this build linked it (MC 30/11: a release = swreg's exactly)
TEST_ROOTS = ('mkt_wsnap', 'mkt_wvirt', 'mkt_test_mv', 'mkt_test_rc', 'mkt_sweep_one', 'mkt_tk', 'mkt_dfree')


def swreg_layout():
    """the release layout (P-1, MC 29/11): each band from its swreg start to its swreg end, a 256-B floor below the end"""
    import swreg
    return {'MKTHOOK': (swreg.MKTHOOK_AT, swreg.MKTHOOK_END, 256), 'MKTLOAD': (swreg.MKTLOAD_AT, swreg.MKTLOAD_END, 256),
            'MKTAGE': (swreg.MKTAGE_AT, swreg.MKTAGE_END, 256)}


def check_layout(linked, names, release):
    """MC 30/11: a release build (no MKT_TEST) links the market's three bands exactly as swreg_layout() - no test spill,
    no band moved, every floor - and none of the test probes (TEST_ROOTS); an MKT_TEST build may spill (TEST_SPILL)"""
    if not release:
        return
    want = swreg_layout()
    assert linked == want, ('mkthook: a release\'s market layout != swreg', {k: tuple(map(hex, v)) for k, v in linked.items()},
                            {k: tuple(map(hex, v)) for k, v in want.items()})
    probes = sorted(set(names) & set(TEST_ROOTS))
    assert not probes, ('mkthook: test probes linked in a release', probes)


H3_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mkth3.c')
H3_ROOTS = ['mkt_home', 'mkt_hptr', 'mkt_records', 'mkt_locs', 'mkt_fetch', 'mkt_hpid', 'mkt_frame', 'mkt_names', 'mkt_h3_team', 'mkt_h3_file',
            'mkt_h3_load', 'mkt_h3_sweep', 'mkt_h3_sweep_w1', 'mkt_h1', 'mkt_h3job', 'mkt_job_begin', 'mkt_job_end',
            'mkt_sold', 'mkt_sale_s', 'mkt_rm_s', 'mkt_pick_s', 'mkt_buy', 'mkt_buy_end', 'mkt_sale', 'mkt_sale_pick',
            'mkt_deal_s', 'mkt_deal_b', 'mkt_xtb_s', 'mkt_xlr_s', 'mkt_xwr_s', 'mkt_age', 'mkt_age_nf',
            'mkt_age_f1', 'mkt_age_px', 'mkt_age_on', 'mkt_opt_row', 'mkt_opt_tog', 'mkt_opt_s', 'mkt_age_load',
            'mkt_age_new', 'mkt_name_tog', 'mkt_acpp_b', 'mkt_acpp_s', 'mkt_pl_s', 'mkt_sl_s', 'mkt_unration',
            'mkt_win_on', 'mkt_win_s', 'mkt_win_shut', 'mkt_offp', 'mkt_win_open', 'mkt_neg_s', 'mkt_ttn_s', 'mkt_negot', 'mkt_xl_cap_s', 'mkt_xl_rst_s', 'mkt_xl_row_s', 'mkt_xl_sel_s',
            'mkt_xl_old_s', 'mkt_xl_tmi_s', 'mkt_xl_offw_s', 'mkt_xl_rm_s', 'mkt_xl_mdir', 'mkt_xl_load', 'mkt_xl_save',
            'mkt_xl', 'mkt_xl_n', 'mkt_xl_hs', 'mkt_xh_n', 'mkt_xl_off', 'mkt_xl_on',
            'mkt_head', 'mkt_same', 'mkt_hmatch']   # (A3, (c), Q-1 29/11: mktload.c calls them)


def h3_patch(p, ext, flags, at):
    """mkth3.c (h3 + the records by pid + hpid) in MKTAGE after the NEW CAREER rows (MC 15/11), on mkthook.c's symbols,
    before mktload.c (it calls mkt_hpid). MKTAGE keeps >= 256 B free (the age on screen, MC 15/11); MKTAGE's pages past
    the code are trailing and patch.py's trim_tail drops them (MC 20/11 ruling A: check_pages asserts no empty page BELOW
    the last linked byte)"""
    import cobj
    import engine
    import swreg
    import swe
    import t3
    at = (at + 15) & ~15
    ext = dict(ext, **{k: LABELS[k][:2] for k in ('mkt_ctx', 'mkt_pass', 'mkt_file_ok', 'mkt_name')})
    ts = t3.sites(p)                            # (cseg_567B5's tail: dseg_17A184 the 8 position masks, then dseg_17A1A4
    assert ts['tpl'] == ts['tpb'] + 32, ('mkth3: the skill tables not adjacent', hex(ts['tpb']), hex(ts['tpl']))
    ext['mkt_tmpl'] = (2, ts['tpb'])            #  the 16 x 8 templates: oracle_i's TMPL_SIZE bytes from the masks)
    site = h3_site(p)
    ext['MKT_H3_PREV'] = p.call_target(1, site)  # (H3-file: cseg_243BD, or an earlier hook's - chained)
    import careerworld
    ext['MKT_TLOADED'] = (2, careerworld.LABELS['sites']['teamsloaded'])   # (H3-file's memo mark, MC 16/11)
    ext.update(sweep_sites(p))                  # (H3-cache: the team cache + currentTeam, MC 16/11)
    js = job_sites(p)                           # (h1 + H3-job, MC 16/11: the job change's two sites)
    ext.update(MKT_SEL=(2, js['sel']), MKT_JOB_PREV=p.call_target(1, js['job']), MKT_5DB56=p.call_target(1, js['tail']),
               **{k: LABELS[k][:2] for k in ('mkt_job', 'mkt_job_team', 'mkt_item')})
    if TEST:                                    # (MKT_H4: the job end's ticks in mkt_tk[8..10], MC 29/11 J1)
        ext['mkt_tk'] = LABELS['mkt_tk'][:2]
    tr = trade_sites(p)                         # (the BUY / SALE hooks: the human's own transfers into SmWorld)
    assert tr['rm_call'], 'mkth3 trade: cseg_52EA6\'s first instruction is not xleft\'s call (a market build has xleft)'
    ext.update(MKT_REGS=(2, tr['D0']), MKT_GETPLAYER=(1, tr['getplayer']), MKT_SOLD_PREV=p.call_target(1, tr['sold']),
               MKT_SALE_PREV=p.call_target(1, tr['sale']), MKT_RM_PREV=p.call_target(1, tr['rm']))
    ds = deal_sites(p)                          # (the deal's direction, MC 21/11: the two deals' one call each)
    ext.update(MKT_OFFER=(2, ds['offer']), MKT_MAIN=(2, ds['main']), MKT_DEALS_PREV=p.call_target(1, ds['sale_call']),
               MKT_DEALB_PREV=p.call_target(1, ds['buy_call']))
    xb = xtb_site(p)                            # (the XTRA block cache, MC 21/11 item 3: xt_block's entry + xcache)
    ext.update(MKT_XCACHE=(1, xb['xcache']), MKT_XTB_BODY=(1, xb['xt_block'] + 5))
    xj = xjob_site(p)                           # (the job change's XTRA block, MC 21/11 item 3: xtra_load's call xl_read)
    ext.update(MKT_XLR_PREV=p.call_target(1, xj['call']), MKT_XBLOCK=(1, xj['xblock']), MKT_XCOUNT=(1, xj['xcount']),
               MKT_XWR_PREV=p.call_target(1, xj['wage']))   # (xtra_wage's call xtra_read, MC 22/11: the extras' wage)
    ag = age_sites(p)                           # (the age on screen F1, backlog-43 row 22: namefit's market call + the
    ext['MKT_NF_PREV'] = p.call_target(1, ag['nf'])  #  club builder's `cmp A4, 0`; F2 / F3 the 3 price calls)
    ext['MKT_PX_PREV'] = p.call_target(1, ag['px'][0])
    import difficulty
    ext['MKT_DRAWITEM'] = difficulty.SYMS.get('DRAWITEM') or (1, 0)   # (COLONNA GIOCATORI's fire: DrawMenuItem)
    ext.update(name_sites(p))                   # (FIRE on the team name: g_currentMenu, the two onInits, DrawMenu)
    mv = moves_sites(p)                         # (item (1) 7a, MC 26/11: the moves budget - the counters + the deal tails)
    ext.update(MKT_NFM2=(2, mv['nfm2']), MKT_NEWN=(2, mv['newn']), MKT_JOBS=(2, mv['jobs']), MKT_LLEXT=(2, mv['llext']),
               MKT_CFMP=(2, mv['cfmp']), MKT_D2=(2, mv['D2']), MKT_PLX=(2, mv['X'][0]), MKT_SLX=(2, mv['X'][1]),
               MKT_PLY=(2, mv['Y'][0]), MKT_SLY=(2, mv['Y'][1]), MKT_PL_BODY=(1, mv['pl'] + 6), MKT_SL_BODY=(1, mv['sl'] + 6),
               MKT_ACPPB_PREV=p.call_target(1, mv['buy']), MKT_ACPPS_PREV=p.call_target(1, mv['sale']))
    ws = win_sites(p)                           # (4.3 player windows, Davide 26/11: the calendar week, message 1, the
    ext.update(MKT_CAL=(2, ws['cal']), MKT_CALCUR=(2, ws['cal_cur']), MKT_CLUBMSG=(2, ws['msg']),   #  offers' test)
               MKT_OFFP_PREV=p.call_target(1, ws['offp'][0]), MKT_BUYRET=(1, ws['buyret']))
    tn = ttn_sites(p)                           # (item (2) 7c: timeToNegotiate's two `sub`)
    ext['MKT_TTN'] = (2, tn['ttn'])
    xs = xl_sites(p)                            # (item (3) 7d: your transfer list of up to 32)
    ext.update(MKT_XLN0=(2, xs['n']), MKT_XLT0=(2, xs['t']), MKT_CNP=(2, xs['cnp']),
               MKT_TMINIT=(1, xs['tminit']), MKT_CHKN_PREV=p.call_target(1, xs['chkn']),
               MKT_OFFW_PREV=p.call_target(1, xs['offw']), MKT_FAE_PREV=p.call_target(1, xs['fae']),
               MKT_CIPS=(1, xs['cips']))
    if xs['mdir_call']:
        ext['MKT_MDIR_PREV'] = p.call_target(1, xs['mdir'])
    import gameplay
    if gameplay.on():                           # (GAMEPLAY ORIGINALE keeps the ration: GM_W 1)
        ext['MKT_GMW'] = (4, swreg.GAMEPLAY_AT + gameplay.GM_W_OFF)
    flags = flags + [f'-DMKT_OPT_SRCP={difficulty.SRCP}u', f'-DMKT_OPT_NB={difficulty.NB}u'] + \
        (['-DMKT_GM'] if gameplay.on() else []) + ([] if xs['mdir_call'] else ['-DMKT_MDIR_ORIG'])
    syms, end, bss = cobj.link(p, cobj.compile_c(H3_SRC, flags, sections=True), at, (4, 0), externs=ext,
                               limit=swreg.MKTAGE_END, text_obj=4, roots=H3_ROOTS + (['mkt_sweep_one'] if TEST else []))
    assert not bss, 'mkth3.c: no .bss'
    assert TEST or 'mkt_sweep_one' not in syms, 'mkth3: the per-club test switch in a release (MKT_TEST only, MC 16/11)'
    LINKED['MKTAGE'] = (at, swreg.MKTAGE_END, 0 if TEST else 0x100)
    assert end <= swreg.MKTAGE_END - (0 if TEST else 0x100), ('mkth3: under the 256 B floor of MKTAGE_END (MC 15/11)', hex(end))
    LABELS.update(syms)
    p.branch(1, site, 0xE8, *syms['mkt_h3_load'][:2])       # GetTeamPointer's `call cseg_243BD`, then mkt_h3_file
    p.branch(1, js['job'], 0xE8, *syms['mkt_h1'][:2])       # cseg_942F2's `call cseg_5A6A1`: h1 first (xl_job after)
    p.branch(1, js['tail'], 0xE9, *syms['mkt_h3job'][:2])   # its `jmp cseg_5DB56`: the new club, then H3-job
    p.branch(1, tr['sold'], 0xE8, *syms['mkt_sold'][:2])    # cseg_56379's tail (SOLD_SITE): BUY first, the chain after
    p.branch(1, tr['sale'], 0xE8, *syms['mkt_sale_s'][:2])  # cseg_56129's `call cseg_52EA6`: SALE, then the removal
    p.branch(1, tr['rm'], 0xE8, *syms['mkt_rm_s'][:2], 6)   # cseg_52EA6's first instruction (xleft's call): any removal
    p.remove(1, tr['pick'] + 1)                             # cseg_56129's `mov eax, A2` (its absolute address) -> call
    p.branch(1, tr['pick'], 0xE8, *syms['mkt_pick_s'][:2])  #  mkt_pick_s: the slot it overwrites, then that mov
    p.branch(1, ds['sale_call'], 0xE8, *syms['mkt_deal_s'][:2])     # OffersCommon's `call cseg_55F53`: MKT_DSALE
    p.branch(1, ds['buy_call'], 0xE8, *syms['mkt_deal_b'][:2])      # PlayerOffersOnSelect12's `call cseg_592D5`: MKT_DBUY
    p.branch(1, xb['xt_block'], 0xE9, *syms['mkt_xtb_s'][:2])       # xt_block's 5 pushes -> mkt_xtb_s (them + the rest)
    p.branch(1, xj['call'], 0xE8, *syms['mkt_xlr_s'][:2])           # xtra_load's `call xl_read` -> xl_read, mkt_h3_xjob
    p.branch(1, xj['wage'], 0xE8, *syms['mkt_xwr_s'][:2])           # xtra_wage's `call xtra_read` -> it, mkt_h3_xwage
    p.branch(1, mv['buy'], 0xE8, *syms['mkt_acpp_b'][:2])          # cseg_56615's `call AddCareerPoolPlayer` (item 1 a)
    p.branch(1, mv['sale'], 0xE8, *syms['mkt_acpp_s'][:2])         # cseg_56129's `call AddCareerPoolPlayer`
    for o, f in ((mv['pl'], 'mkt_pl_s'), (mv['sl'], 'mkt_sl_s')):  # cseg_53EF9 / cseg_53F13's `mov ax, X` (item 1 b):
        p.remove(1, o + 2)                                          #  its fixup, then `jmp mkt_pl_s / mkt_sl_s; nop`
        p.branch(1, o, 0xE9, *syms[f][:2], 6)
        assert not fixups_over(p, 1, o, 1) and fixups_over(p, 1, o + 1, 4) == [o + 1], ('moves: the counter site', hex(o))
    lang = swe.LANG[0]                                              # (the exe's language: COLONNA GIOCATORI, windows)
    for o in ws['offp']:                                            # cseg_5AB36's two `call cseg_5B3B5` (4.3 windows):
        p.branch(1, o, 0xE8, *syms['mkt_offp'][:2])                 #  -> mkt_offp: the game's test, then the club's window
    p.remove(1, ws['neg'] + 3)                                      # cseg_584D7's `cmp D0, 30` (D0's fixup) -> `call
    p.branch(1, ws['neg'], 0xE8, *syms['mkt_neg_s'][:2], 8)         #  mkt_neg_s; nop x 3`: a closed window refuses
    for o in tn['sub']:                                             # the two `sub timeToNegotiate, 1` (item 2 7c) ->
        p.remove(1, o + 3)                                          #  `call mkt_ttn_s; nop x 3`: no 2-deal limit
        p.branch(1, o, 0xE8, *syms['mkt_ttn_s'][:2], 8)
    xl_link(p, xs, syms)                                            # item (3) 7d: the list of up to 32
    p.put(*syms['mkt_win_s'][:2], b''.join(t.encode('ascii').ljust(52, b'\0') for t in WIN_MSG[lang]))
    p.branch(1, ag['nf'], 0xE8, *syms['mkt_age_nf'][:2])            # cseg_54116's ExtractSurname (namefit nf_mk): age room
    p.remove(1, ag['cmp'] + 2)                                      # its `cmp A4, 0` before the club builder (A4's address)
    p.branch(1, ag['cmp'], 0xE8, *syms['mkt_age_f1'][:2], 7)        #  -> mkt_age_f1: "(CLUB) nn", or the game's compare
    for c in ag['px']:                                              # the squad / play-match / tactics price calls
        p.branch(1, c, 0xE8, *syms['mkt_age_px'][:2])               #  -> mkt_age_px: the price, or the age (mkt_age_on)
    p.put(*syms['mkt_opt_s'][:2], b''.join(t.encode('ascii').ljust(20, b'\0') for t in (AGE_OPT[lang],) + AGE_VAL[lang]))
    agerow = difficulty.LABELS.get('df_agenop')                     #  OPTIONS row after GAMEPLAY (difficulty's df_add)
    assert bool(agerow) == bool(difficulty.age_row() and difficulty.LABELS.get('df_add')), ('mkth3: the OPTIONS row', agerow)
    if agerow:
        assert bytes(p.get(4, agerow, 5)) == b'\xc3\x90\x90\x90\x90' and difficulty.SYMS.get('DRAWITEM'), 'mkth3: df_agenop'
        p.branch(4, agerow, 0xE9, *syms['mkt_opt_row'][:2])         # df_agenop -> mkt_opt_row
    engine.CALL_AT['mkt_age_load'] = syms['mkt_age_load'][:2]
    engine.CALL_AT['mkt_age_new'] = syms['mkt_age_new'][:2]
    print(f'exe: CPU market h3 (mkth3.c): obj4+{at:#x}..{end:#x} ({end - at} B, {swreg.MKTAGE_END - end} B left to '
          f'MKTAGE_END {swreg.MKTAGE_END:#x} for the age on screen); H3-file GetTeamPointer obj1+{site:#x}; h1 '
          f'cseg_942F2 obj1+{js["job"]:#x}, H3-job jmp obj1+{js["tail"]:#x} (cseg_5DB56 callers {[hex(c) for c in js["calls"]]}); '
          f'BUY cseg_56379 obj1+{tr["sold"]:#x}, SALE cseg_56129 obj1+{tr["sale"]:#x} pick obj1+{tr["pick"]:#x}, removal cseg_52EA6 obj1+{tr["rm"]:#x}; '
          f'deals: sale obj1+{ds["sale_call"]:#x}, buy obj1+{ds["buy_call"]:#x}; XTRA blocks: xt_block obj1+{xb["xt_block"]:#x}, '
          f'job xtra_load obj1+{xj["call"]:#x}, wage xtra_wage obj1+{xj["wage"]:#x}; moves: counters obj1+{mv["pl"]:#x} / '
          f'{mv["sl"]:#x}, deal tails obj1+{mv["buy"]:#x} / {mv["sale"]:#x}' + (' (GAMEPLAY ORIGINALE: the ration)' if gameplay.on() else '') +
          f'; mkt_unration {bytes(p.get(*syms["mkt_unration"][:2], 1))[0]} (1: no 6 + 6 count with the market on, Davide 26/11)'
          f'; negotiation time obj1+{tn["sub"][0]:#x} / {tn["sub"][1]:#x}, mkt_negot {bytes(p.get(*syms["mkt_negot"][:2], 1))[0]} '
          f'(1: no 2-deal limit between matches with the market on, Davide 24/11)')
    return end


AGE_OPT = {'it': 'COLONNA GIOCATORI', 'en': 'PLAYERS COLUMN', 'fr': 'COLONNE JOUEURS', 'de': 'SPIELERSPALTE'}
AGE_VAL = {'it': ('VALORE', "ETA'"), 'en': ('VALUE', 'AGE'), 'fr': ('VALEUR', 'AGE'), 'de': ('WERT', 'ALTER')}
for _t in tuple(AGE_OPT.values()) + sum(AGE_VAL.values(), ()):     # (the OPTIONS row box, as cpucards / RUOLI: 138 px;
    assert len(_t) < 20 and all(c.isupper() or c in " '" for c in _t) and __import__('complist').px(_t) <= 138, _t   # font chars)


def name_sites(p):
    """FIRE on the team name (Davide 24/11): {'MKT_CURMENU': g_currentMenu (DrawMenu's `mov dword [A6], g_currentMenu`),
    'MKT_PMINIT': playMatchMenu's onInit (the packed header's first dword, obj2), 'MKT_SADC': SquadAfterDrawCommon
    (squadMenu's rows' after-draw: bteam shows a copy with its own onInit),
    'MKT_DRAWMENU': DrawMenu (TogglePlayerCoach's `call SetVariableButtons; jmp DrawMenu`, kitcolors.button's pattern)}"""
    import re
    import struct
    import kitcolors
    d, d2 = bytes(p.le.obj_bytes(1)), bytes(p.le.obj_bytes(2))
    rel = lambda c: c + 5 + struct.unpack_from('<i', d, c + 1)[0]
    calls = {}
    for c in range(len(d) - 5):
        if d[c] == 0xE8:
            calls.setdefault(rel(c), []).append(c)
    hits = []
    for m in re.finditer(rb'\x66\xC7\x05....\x05\x00\xE8....\x8B\x35....\x66\xC7\x46\x04\x01\x00\x66\xA1', d, re.S):
        for c in calls.get(m.start(), []):
            if d[c - 5] == 0xE8 and d[c + 5:c + 7] == b'\xff\x35':
                hits.append((m.start(), c - 5))
    assert len(hits) == 1, ('name: ShowUseMatchTeamIfTraining', hits)
    sum_, svb = hits[0]
    a6 = struct.unpack_from('<I', d, sum_ + 16)[0] + 24
    draw = {rel(c + 5) for c in calls.get(svb, []) if d[c + 5] == 0xE9}
    assert len(draw) == 1, ('name: DrawMenu after SetVariableButtons', draw)
    draw = draw.pop()
    cm = {p.target(1, draw + k + 6) for k in range(80) if d[draw + k:draw + k + 6] == b'\xc7\x05' + struct.pack('<I', a6)}
    assert d[draw:draw + 2] == b'\x8b\x35' and len(cm) == 1 and next(iter(cm))[0] == 2, ('name: g_currentMenu', cm)
    pm = [x.start() - 8 for x in re.finditer(re.escape(kitcolors.PM_MENU_HEAD), d2)]
    assert len(pm) == 1, ('name: playMatchMenu', pm)
    pmi = p.target(2, pm[0])
    import squadnum
    sadc = squadnum.sites(p)['SADC']
    assert pmi[0] == 1 and sadc[0] == 1, ('name: the onInit / SquadAfterDrawCommon', pmi, sadc)
    return {'MKT_CURMENU': next(iter(cm)), 'MKT_PMINIT': pmi, 'MKT_SADC': tuple(sadc[:2]), 'MKT_DRAWMENU': (1, draw)}


def age_sites(p):
    """the age on screen F1 (backlog-43 row 22): {'nf': cseg_54116's `call ExtractSurname` (namefit's market site: nf_mk,
    obj4 - namefit links before swe), 'cmp': the club builder's `cmp A4, 0` (83 3D A4 00, then jz short) after it}"""
    import re
    import struct
    import namefit
    s = namefit.sites(p)
    nf, a4 = s['mk'], s['regs']['A4']
    assert p.call_target(1, nf)[0] == 4, ('age: the market name call is not namefit\'s', p.call_target(1, nf))
    d1 = bytes(p.get(1, nf, 0x100))
    m = [x.start() for x in re.finditer(re.escape(b'\x83\x3d' + struct.pack('<I', a4) + b'\x00\x74'), d1)]
    assert len(m) == 1 and m[0] < 0x80, ('age: the club builder\'s cmp A4, 0', m)
    assert p.target(1, nf + m[0] + 2) == (2, a4), ('age: cmp A4 fixup', p.target(1, nf + m[0] + 2))
    r, d = s['regs'], bytes(p.le.obj_bytes(1))  # F2 / F3: the price calls `mov A1, offset fundsBuffer; mov eax, A6;
    P = lambda a: re.escape(struct.pack('<I', a))   #  mov A0, eax; call cseg_247C8; pop A0` but cseg_54116's (F1)
    px = [m.end() - 11 for m in re.finditer(b'\xc7\x05' + P(r['A1']) + b'....\xa1' + P(r['A6']) + b'\xa3' + P(r['A0'])
                                           + b'\xe8....\x8f\x05' + P(r['A0']), d, re.S) if not nf < m.start() < nf + 0x600]
    assert len(px) == 3 and len({p.call_target(1, c) for c in px}) == 1, ('age: the 3 price calls', [hex(c) for c in px])
    return {'nf': nf, 'cmp': nf + m[0], 'px': px}


def fixups_over(p, objn, off, n):
    """the single-source fixups whose 4-byte field overlaps objn:off..off+n (LEPatch.target asserts when there is none,
    so it cannot test for absence): -> [source offsets]"""
    import struct
    out = []
    for s in range(off - 3, off + n):
        gp, po = p._page(objn, s)
        if any(not r[0] & 0x20 and struct.unpack_from('<h', r, 2)[0] == po for r in p.recs[gp]):
            out.append(s)
    return out


def xtb_site(p):
    """the XTRA block cache (MC 21/11 item 3): xtra.py's xt_block (obj1; its first 5 bytes the pushes of ebx, ecx, edx,
    esi, edi, no fixup in them, no jump into them: mkt_xtb_s replays them) and its xcache (NC 4 entries of 4 + MAXE_ x 38
    B = mkth3.c's MKT_XENT)"""
    import xtra
    assert 'xt_block' in xtra.LABELS, 'mkth3 XTRA: no xtra.py in this build (a market build has it)'
    xt, xc = xtra.LABELS['xt_block'], xtra.LABELS['xcache']
    assert bytes(p.get(1, xt, 5)) == b'\x53\x51\x52\x56\x57', ('mkth3 XTRA: xt_block\'s entry', bytes(p.get(1, xt, 8)).hex())
    assert not fixups_over(p, 1, xt, 5), ('mkth3 XTRA: a fixup in xt_block\'s first 5 bytes', fixups_over(p, 1, xt, 5))
    assert (xtra.NC, xtra.ENT, xtra.MAX_EXTRA) == (4, 4 + 14 * 38, 14), ('mkth3 XTRA: xcache != MKT_XENT', xtra.NC, xtra.ENT)
    return {'xt_block': xt, 'xcache': xc}


def xjob_site(p):
    """the job change's XTRA block (MC 21/11 item 3, the job path): xtra.py's xtra_load (obj1) has one `call xl_read`
    (xleft.py retargeted its `call xtra_read` to obj3's xl_read: a market build has xleft); xblock / xcount (obj1) are the
    block it fills and its count. mkt_xlr_s chains onto that call. 'wage': xtra_wage's one `call xtra_read` (its cache
    miss; MC 22/11: mkt_xwr_s chains onto it)"""
    import xleft
    import xtra
    assert 'xl_read' in xleft.LABELS, 'mkth3 XTRA job: no xleft.py in this build (a market build has it)'
    fn, xl = xtra.LABELS['xtra_load'], (3, xleft.LABELS['xl_read'])
    b = bytes(p.get(1, fn, 0x40))
    k = [fn + i for i in range(0x40 - 4) if b[i] == 0xE8 and p.call_target(1, fn + i) == xl]
    assert len(k) == 1, ('mkth3 XTRA job: xtra_load\'s call xl_read', [hex(c) for c in k], b.hex())
    fw, xr = xtra.LABELS['xtra_wage'], (1, xtra.LABELS['xtra_read'])
    b = bytes(p.get(1, fw, 0x40))
    w = [fw + i for i in range(0x40 - 4) if b[i] == 0xE8 and p.call_target(1, fw + i) == xr]
    assert len(w) == 1, ('mkth3 XTRA wage: xtra_wage\'s call xtra_read', [hex(c) for c in w], b.hex())
    return {'call': k[0], 'wage': w[0], 'xblock': xtra.LABELS['xblock'], 'xcount': xtra.LABELS['xcount']}


def sweep_sites(p):
    """H3-cache's game data (MC 16/11): selTeamsPtr / currentTeamNumber (careerworld.sel_sites), g_numSelectedTeams
    (trailer's NUMSEL) and currentTeam - FindTeamInCache's first test: `mov ax, currentTeamNumber; cmp [D?], ax; jnz;
    mov A0, offset currentTeam` (one match in each language; IT obj2+0x18782). MKT_SW_MAX = the cache's SEL_CAP + 1"""
    import re
    import struct
    import careerworld
    import sacups
    import trailer
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    hs = careerworld.sel_sites(p, r['A0'] - 32)
    pk = lambda a: re.escape(struct.pack('<I', a))
    v = [x for x in re.finditer(rb'\xe8(.{4})\x75\x01\xc3\xcc\xe8.{4}\xe8.{4}\xcc', d1, re.S)]   # (VerifyTeamLoaded's
    assert len(v) == 1, ('mkth3 sweep: VerifyTeamLoaded', len(v))                 #  `call FindTeamInCache`, sel_sites')
    ftic = v[0].start() + 5 + struct.unpack('<i', v[0].group(1))[0]
    m = re.compile(rb'\x66\xa1' + pk(hs['ctn']) + rb'\x66\x39\x05.{4}\x75.\xc7\x05' + pk(r['A0']) + rb'(.{4})',
                   re.S).match(d1, ftic)
    assert m, ('mkth3 sweep: FindTeamInCache currentTeam', hex(ftic), d1[ftic:ftic + 24].hex())
    curt = struct.unpack('<I', m.group(1))[0]
    src = open(H3_SRC.replace('mkth3.c', 'mkthook.h')).read()
    mx = int(re.search(r'#define MKT_SW_MAX\s+(\d+)u', src).group(1))
    w1 = int(re.search(r'#define MKT_W1_MAX\s+(\d+)u', src).group(1))
    assert mx == careerworld.SEL_CAP + 1 + w1 and w1 == 128, ('mkth3 sweep: MKT_SW_MAX != SEL_CAP + 1 + 128 W1', mx, careerworld.SEL_CAP)
    assert 'wtmd' in careerworld.LABELS, 'mkth3 sweep: no W1 records (careerworld.patch_tails: a market build has a big world)'
    return {'MKT_SELP': (2, hs['selptr']), 'MKT_NSEL': trailer.INFO['NUMSEL'], 'MKT_CURN': (2, hs['ctn']),
            'MKT_CURT': (2, curt), 'MKT_WTMD': careerworld.LABELS['wtmd'],      # (A2, the Gueye fix 29/11: the W1 records
            'MKT_CFB': (2, careerworld.LABELS['sites']['cfb'])}                 #  and careerFileBuffer's word = their count)


def trade_sites(p):
    """the BUY / SALE hooks' sites in the original exe (design: Fable 16/11): sold = cseg_56379's tail `call cseg_56615`
    (xtra.find_market's: the SOLD_SITE chain - xtra, xleft, cpurefill, then ours, the first to run); getplayer = the
    game's GetPlayer, the first call of cseg_56615 (`mov D4 / D5, D0; mov D6, D1; call GetPlayer`: the record the tail
    is about to overwrite, xtra's slots 16.. included - its `call GetTeamPointer` is xtra's gp site); sale =
    cseg_56129's last call `add [..], 1; pop D1; call cseg_52EA6; ret` after its `call AddCareerPoolPlayer` (D6 = the
    buyer's team word since its entry); rm = cseg_52EA6's first instruction `mov ax, selTeamNumber` (6 bytes; xleft
    makes it `call xl_rm; nop`: rm_call, the form the hook chains onto) - cseg_52EA6 starts `mov ax, sel; mov D0, ax;
    push D1; call GetPlayer`. One match each in every language"""
    import re
    import struct
    import sacups
    import xtra
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    D0 = r['D7'] - 28
    D1, D4, D5, D6 = D0 + 4, D0 + 16, D0 + 20, D0 + 24
    pk = lambda a: re.escape(struct.pack('<I', a))
    rel = lambda o: o + 5 + struct.unpack_from('<i', d1, o + 1)[0]
    mk = xtra.find_market(d1, r)
    t = mk['sold_target']                       # cseg_56615
    m = re.compile(rb'\x66\xa1' + pk(D0) + rb'\x66\xa3' + pk(D4) + rb'\x66\xa1' + pk(D0) + rb'\x66\xa3' + pk(D5) +
                   rb'\x66\xa1' + pk(D1) + rb'\x66\xa3' + pk(D6) + rb'(\xe8....)\xa1' + pk(r['A0']), re.S).match(d1, t)
    assert m, ('mkth3 trade: cseg_56615', hex(t), d1[t:t + 44].hex())
    gp = rel(m.start(1))
    assert d1[gp:gp + 6] == b'\xff\x35' + struct.pack('<I', D1) and gp < mk['gp'] < gp + 0x60 and rel(mk['gp']) == mk['gp_target'], \
        ('mkth3 trade: GetPlayer', hex(gp), hex(mk['gp']))
    m = [x.start(1) for x in re.finditer(rb'\xe8....\x66\x83\x05....\x01\x8f\x05' + pk(D1) + rb'(\xe8....)\xc3', d1, re.S)]
    assert len(m) == 1, ('mkth3 trade: cseg_56129 tail', [hex(x) for x in m])
    sale = m[0]
    rm = rel(sale)
    assert d1[rm:rm + 2] == b'\x66\xa1' and d1[rm + 6:rm + 12] == b'\x66\xa3' + struct.pack('<I', D0) \
        and d1[rm + 12:rm + 18] == b'\xff\x35' + struct.pack('<I', D1) and d1[rm + 18] == 0xE8 and rel(rm + 18) == gp, \
        ('mkth3 trade: cseg_52EA6', hex(rm), d1[rm:rm + 24].hex())
    b = d1[sale - 0x260:sale]                   # (D6 = the buyer: cseg_56129's `push D1; mov ax, D0; mov D6, ax`, then
    e = [x.end() for x in re.finditer(rb'\xff\x35' + pk(D1) + rb'\x66\xa1' + pk(D0) + rb'\x66\xa3' + pk(D6), b, re.S)]
    assert len(e) == 1, ('mkth3 trade: cseg_56129 entry', e)     #  D6 only read - `mov ax, D6` - down to the tail)
    use = [x.start() for x in re.finditer(pk(D6), b[e[0]:], re.S)]
    assert use and all(b[e[0] + u - 2:e[0] + u] == b'\x66\xa1' for u in use), ('mkth3 trade: cseg_56129 writes D6', use)
    for o in (mk['sold'], sale):
        assert bytes(p.get(1, o, 1)) == b'\xe8', ('mkth3 trade: site rewritten by another hook', hex(o))
    # pick (MC 20/11, item 2): cseg_56129's end of its search - `cmp byte D3, 0FFh; jz <next position>` (D3 0FFh: no
    # slot of this position) then `mov eax, A2; mov A0, eax; mov eax, A3; mov A1, eax` (the copy from our record A2
    # into the chosen one A3; D1 = its slot): the `mov eax, A2`, the one place the game has chosen and not yet written
    A0 = r['A0']
    A1, A2, A3 = A0 + 4, A0 + 8, A0 + 12
    D3 = D0 + 12
    pick = [sale - 0x260 + x.start(1) for x in re.finditer(rb'\x80\x3d' + pk(D3) + rb'\xff(?:\x0f\x84....|\x74.)(\xa1' + pk(A2)
                                                       + rb')\xa3' + pk(A0) + rb'\xa1' + pk(A3) + rb'\xa3' + pk(A1), b, re.S)]
    assert len(pick) == 1 and sale - 0x260 + e[0] < pick[0] < sale, ('mkth3 trade: cseg_56129 pick', [hex(x) for x in pick])
    assert bytes(p.get(1, pick[0], 5)) == b'\xa1' + struct.pack('<I', A2) and p.target(1, pick[0] + 1) == (2, A2), \
        ('mkth3 trade: the pick site rewritten by another hook', hex(pick[0]), bytes(p.get(1, pick[0], 5)).hex())
    return {'sold': mk['sold'], 'getplayer': gp, 'sale': sale, 'rm': rm, 'rm_call': bytes(p.get(1, rm, 1)) == b'\xe8',
            'D0': D0, 'pick': pick[0]}


# 4.3 player windows (Davide 26/11): chairman message 1's two lines while a closed window refuses a purchase, per exe
# language, in the menu fonts' charset (complist.FONT; German AE / OE / UE as every mod text in the small font,
# CONVENTIONS). Each line no wider than the widest of the game's own chairman lines in that exe (test_mktmoves_winmsg)
WIN_MSG = {
    'it': ("SPIACENTI %a MA LA FINESTRA DI MERCATO", "E' CHIUSA: NESSUN ACQUISTO FINO ALLA RIAPERTURA"),
    'en': ("SORRY %a BUT THE TRANSFER WINDOW IS CLOSED", "NO PURCHASES UNTIL IT OPENS AGAIN"),
    'fr': ("DESOLE %a MAIS LE MERCATO EST FERME", "AUCUN ACHAT AVANT SA REOUVERTURE"),
    'de': ("%a, DAS TRANSFERFENSTER IST GESCHLOSSEN", "KEINE KAEUFE BIS ES WIEDER OEFFNET"),
}


def win_sites(p):
    """4.3 player windows (Davide 26/11, MC 26/11): {'cal', 'cal_cur'} the career calendar and its current entry
    (dplay's play sites, as gplay / bteam read the week), 'msg' clubMessagesTable (ChairmanMemosOnReturn's `mov A5,
    offset clubMessagesTable` after `shl D0, 3`), 'offp' cseg_5AB36's two `call cseg_5B3B5` (cseg_5B3B5 = `mov esi, A0;
    mov ax, [esi]; mov D2, ax; mov ax, selTeamNumber; cmp D2, ax; jz`: its only callers - chained after sella.py's
    sl_chk when it holds them), 'neg' cseg_584D7's `cmp D0,
    30` (then `jbe; mov currentMessage, TOO_LARGE_SQUAD; call ShowChairmanMessage`), 'buyret' BuyPlayerMenu's `call
    cseg_53EF9` + 5. One match each, every language"""
    import re
    import struct
    import dplay
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    D0, A0, A5 = r['D7'] - 28, r['D7'] + 4, r['D7'] + 4 + 4 * 5
    D2 = D0 + 8
    pk = lambda a: re.escape(struct.pack('<I', a))
    _, _, _, _, _, _, _, _, rr = dplay._sites(p)
    ps = dplay._play_sites(p, rr)
    ms = [struct.unpack('<I', m.group(1))[0] for m in re.finditer(rb'\x66\xc1\x25' + pk(D0) + rb'\x03\xc7\x05' + pk(A5)
                                                                    + rb'(.{4})', d1, re.S)]
    assert len(ms) == 1, ('windows: clubMessagesTable', ms)
    fn = [m.start() for m in re.finditer(rb'\x8b\x35' + pk(A0) + rb'\x66\x8b\x06\x66\xa3' + pk(D2) + rb'\x66\xa1.{4}\x66\x39\x05'
                                         + pk(D2) + rb'\x0f\x84', d1, re.S)]
    assert len(fn) == 1, ('windows: cseg_5B3B5', [hex(f) for f in fn])
    calls = [m.start() for m in re.finditer(rb'\xe8', d1) if m.start() + 5 + struct.unpack_from('<i', d1, m.start() + 1)[0] == fn[0]]
    assert len(calls) == 2, ('windows: cseg_5B3B5\'s callers', [hex(c) for c in calls])
    for o in calls:                                 # (chained: sella.py's rule A may hold them - the same target both)
        assert bytes(p.get(1, o, 1)) == b'\xe8' and fixups_over(p, 1, o, 5) in ([], [o + 1]), ('windows: a caller', hex(o))
    assert p.call_target(1, calls[0]) == p.call_target(1, calls[1]), ('windows: two targets', calls)
    neg = [m.start(1) for m in re.finditer(rb'(\x66\x83\x3d' + pk(D0) + rb'\x1e)\x76.\x66\xc7\x05.{4}\x02\x00\xe8', d1, re.S)]
    assert len(neg) == 1, ('windows: cseg_584D7\'s squad test', [hex(o) for o in neg])
    assert bytes(p.get(1, neg[0], 8)) == d1[neg[0]:neg[0] + 8] and fixups_over(p, 1, neg[0], 8) == [neg[0] + 3], \
        ('windows: the squad test rewritten', hex(neg[0]))
    pl = moves_sites(p)['pl']                                       # (BuyPlayerMenu: `call cseg_53EF9; cmp D2, 2; jnb`
    buy = [m.start() + 5 for m in re.finditer(rb'\xe8.{4}\x66\x83\x3d' + pk(D2) + rb'\x02\x73.\x66\xc7\x05.{4}\x01\x00',
                                              d1, re.S) if m.start() + 5 + struct.unpack_from('<i', d1, m.start() + 1)[0] == pl]
    assert len(buy) == 1, ('windows: BuyPlayerMenu\'s count', [hex(o) for o in buy])
    return {'cal': ps['cal'], 'cal_cur': ps['cal_cur'], 'msg': ms[0], 'offp': calls, 'neg': neg[0], 'buyret': buy[0]}


def xl_sites(p):
    """item (3) 7d (study translist-43-study.md §10): numPlayersOnTransferMarket n = timeToNegotiate + 2 and
    playersOnTransferMarket t = + 4 (the 5 `mov A?, offset t; mov ax, [n]` pairs asserted). Their obj1 references by
    fixup: 18 to n, 9 to t, every language. -> {'n', 't', 'caps' (4 `cmp word [n], 5` starts), 'rst' (2 `mov word [n], 0`
    starts), 'row' (TransferMarketAfterDrawCommon's `mov ax, [n]` start, after `sub word [D6], ax`), 'ref_n' / 'ref_t'
    (the other fixup sites: retargeted), 'sel' (TransferMarketCommon's `sub word [D7], ax`), 'old' (its `add word [D0], 9`),
    'ps' playerSelected, 'tminit' TransferMarketInit, 'chkn' its `call CheckNumPlayersOnTransferMarket`, 'cips'
    CheckIfPlayerSelected, 'fae' cseg_5400D's first `call cseg_53FAE`, 'offw' cseg_5A8DE's `call cseg_5A90B` (the weekly
    offers: the function that starts with `call cseg_53F13`), 'mdir' MenuProc's direction store (`mov [D6], ax`, or
    benchx's `call bx_mdir; nop`: mdir_call)}. The sites still hold the original bytes (or a call where noted)."""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    D7 = r['D7']
    D0, D6 = D7 - 28, D7 - 4
    pk = lambda a: re.escape(struct.pack('<I', a))
    rel = lambda o: o + 5 + struct.unpack_from('<i', d1, o + 1)[0]
    ttn = ttn_sites(p)['ttn']
    n, t = ttn + 2, ttn + 4
    pairs = re.findall(rb'\xc7\x05.{4}' + pk(t) + rb'\x66\xa1' + pk(n), d1, re.S)
    assert len(pairs) == 5, ('xlist: the 5 table / count pairs', len(pairs))

    def refs(a):
        out = []
        for m in re.finditer(pk(a), d1):
            try:
                if p.target(1, m.start()) == (2, a):
                    out.append(m.start())
            except AssertionError:
                pass
        return out
    rn, rt = refs(n), refs(t)
    assert len(rn) == 18 and len(rt) == 9, ('xlist: the references', len(rn), len(rt))
    caps = [o - 3 for o in rn if d1[o - 3:o] == b'\x66\x83\x3d' and d1[o + 4] == 5]
    rst = [o - 3 for o in rn if d1[o - 3:o] == b'\x66\xc7\x05' and d1[o + 4:o + 6] == b'\0\0']
    row = [o - 2 for o in rn if d1[o - 2:o] == b'\x66\xa1' and d1[o - 9:o - 2] == b'\x66\x29\x05' + struct.pack('<I', D6)]
    assert len(caps) == 4 and len(rst) == 2 and len(row) == 1, ('xlist: caps / resets / row', caps, rst, row)
    used = set(c + 3 for c in caps) | set(c + 3 for c in rst) | {row[0] + 2}
    sel = [(m.start(), struct.unpack('<I', m.group(1))[0]) for m in re.finditer(
        rb'\x66\x29\x05' + pk(D7) + rb'\x66\xa1(.{4})\x66\x39\x05' + pk(D7) + rb'\x75.\x66\xc7\x05' + pk(D7) + rb'\xff\xff', d1, re.S)]
    assert len(sel) == 1, ('xlist: TransferMarketCommon', sel)
    so, ps = sel[0]
    old = [m.start(1) for m in re.finditer(rb'\x66\x0b\xc0\x78.(\x66\x83\x05' + pk(D0) + rb'\x09)\xe8', d1[so:so + 0x60], re.S)]
    assert len(old) == 1, ('xlist: TransferMarketCommon\'s redraw', old)
    old = so + old[0]
    chk = sorted(caps)[2]                       # (CheckNum...'s cap: the function's first instruction)
    tmi = [m.start() for m in re.finditer(rb'\x66\xc7\x05.{4}\x00\x00\x66\xc7\x05' + pk(ps) + rb'\xff\xff\xe8', d1, re.S)
           if rel(m.end() - 1) == chk]
    assert len(tmi) == 1, ('xlist: TransferMarketInit', tmi)
    ci = [struct.unpack('<i', m.group(1))[0] + m.end() for m in re.finditer(     # (GiveFreeTransfer, TakeOffMarketMenu:
        rb'\x66\xc7\x05' + pk(ps) + rb'\xff\xff\xe8(?:.{4})\xe8(.{4})', d1, re.S) if rel(m.start() + 9) == chk]
    ci = {c for c in ci if ci.count(c) == 2}    #  `mov ps, -1; call CheckNum; call CheckIfPlayerSelected`; Init's 2nd call differs)
    assert len(ci) == 1, ('xlist: CheckIfPlayerSelected', ci)
    fae0 = [o - 2 for o in rn if d1[o - 3] == 0xC3 and d1[o - 2:o] == b'\x66\xa1']      # (cseg_53FAE: `mov ax, [n]` after a ret)
    assert len(fae0) == 1, ('xlist: cseg_53FAE', fae0)
    fae = [m.start() for m in re.finditer(rb'\xe8.{4}\x75.\x66\xa1' + pk(n), d1, re.S) if rel(m.start()) == fae0[0]]
    assert len(fae) == 1, ('xlist: cseg_5400D', fae)
    sl = moves_sites(p)['sl']
    offw = [m.start() for m in re.finditer(rb'\xe8', d1) if 0 <= rel(m.start()) < len(d1) - 5
            and d1[rel(m.start())] == 0xE8 and rel(rel(m.start())) == sl]
    assert len(offw) == 1, ('xlist: cseg_5A90B\'s call', [hex(o) for o in offw])
    cnp = {struct.unpack('<I', m.group(1))[0] for m in re.finditer(     # (PutPlayerOnMarketMenu's squad loop: careerNumPlayers)
        rb'\xc7\x05' + pk(D7) + rb'\x00\x00\x00\x00\x66\xa1(.{4})\x66\xa3' + pk(D7 - 20) + rb'\x66\x83\x2d' + pk(D7 - 20) + rb'\x01',
        d1, re.S)}
    assert len(cnp) == 1, ('xlist: careerNumPlayers', cnp)
    md = [x.start() + 3 for x in re.finditer(rb'\x66\x8b\x06\x66\xa3' + pk(D6) + rb'\x8b\x35' + pk(r['A0']) + rb'\x03\x35' + pk(D6), d1)]
    assert len(md) == 1, ('xlist: MenuProc\'s direction store', md)
    md = md[0]
    cur = bytes(p.get(1, md, 6))
    mcall = cur[0] == 0xE8 and cur[5] == 0x90
    assert mcall or cur == d1[md:md + 6], ('xlist: MenuProc\'s store rewritten', cur.hex())
    for o, k in [(c, 8) for c in caps] + [(c, 9) for c in rst] + [(row[0], 6), (so, 7), (old, 8)]:
        assert bytes(p.get(1, o, k)) == d1[o:o + k], ('xlist: a site rewritten by another hook', hex(o))
    for o in (tmi[0] + 18, fae[0], offw[0]):
        assert bytes(p.get(1, o, 1)) == b'\xe8', ('xlist: a call site', hex(o))
    return {'n': n, 't': t, 'cnp': next(iter(cnp)), 'caps': caps, 'rst': rst, 'row': row[0], 'sel': so, 'old': old, 'ps': ps,
            'ref_n': [o for o in rn if o not in used], 'ref_t': rt, 'tminit': tmi[0], 'chkn': tmi[0] + 18,
            'cips': next(iter(ci)), 'fae': fae[0], 'offw': offw[0], 'mdir': md, 'mdir_call': mcall}


def xl_link(p, xs, syms):
    """item (3) 7d: the stubs at xl_sites' sites and the 20 retargeted references (study §10); the save / load hooks"""
    import engine
    for o in xs['caps']:                        # `cmp word [n], 5` (8 B) -> call mkt_xl_cap_s; nop x 3
        p.remove(1, o + 3)
        p.branch(1, o, 0xE8, *syms['mkt_xl_cap_s'][:2], 8)
    for o in xs['rst']:                         # `mov word [n], 0` (9 B) -> call mkt_xl_rst_s; nop x 4
        p.remove(1, o + 3)
        p.branch(1, o, 0xE8, *syms['mkt_xl_rst_s'][:2], 9)
    p.remove(1, xs['row'] + 2)                  # AfterDraw's `mov ax, [n]` (6 B) -> call mkt_xl_row_s; nop
    p.branch(1, xs['row'], 0xE8, *syms['mkt_xl_row_s'][:2], 6)
    p.remove(1, xs['sel'] + 3)                  # TransferMarketCommon's `sub word [D7], ax` (7 B)
    p.branch(1, xs['sel'], 0xE8, *syms['mkt_xl_sel_s'][:2], 7)
    p.remove(1, xs['old'] + 3)                  # its `add word [D0], 9` (8 B)
    p.branch(1, xs['old'], 0xE8, *syms['mkt_xl_old_s'][:2], 8)
    p.branch(1, xs['chkn'], 0xE8, *syms['mkt_xl_tmi_s'][:2])
    p.branch(1, xs['offw'], 0xE8, *syms['mkt_xl_offw_s'][:2])
    p.branch(1, xs['fae'], 0xE8, *syms['mkt_xl_rm_s'][:2])
    if not xs['mdir_call']:
        p.remove(1, xs['mdir'] + 2)
    p.branch(1, xs['mdir'], 0xE8, *syms['mkt_xl_mdir'][:2], 6)
    for o in xs['ref_n']:
        p.retarget(1, o, *syms['mkt_xl_n'][:2])
    for o in xs['ref_t']:
        p.retarget(1, o, *syms['mkt_xl'][:2])
    engine.CALL_AT['mkt_xl_load'] = syms['mkt_xl_load'][:2]
    engine.CALL_AT['mkt_xl_save'] = syms['mkt_xl_save'][:2]


def ttn_sites(p):
    """item (2) 7c (Davide 24/11, translist-43-study.md §7c): timeToNegotiate (dseg_D6F24) = the one obj2 word with
    exactly two `sub word [X], 1` (66 83 2D X 01: OffersCommon's cseg_5545F, PlayerOffersOnSelect12's cseg_58072), one
    `mov word [X], 2` (cseg_2D553, after a match) and one `mov word [X], 6` (cseg_8D839, the season start). -> {'ttn':
    X, 'sub': [the two sites]}, each still the original 8 bytes with the one fixup at +3. One match in every language"""
    import collections
    import re
    import struct
    d1 = bytes(p.le.obj_bytes(1))
    subs = collections.defaultdict(list)
    for m in re.finditer(rb'\x66\x83\x2d(.{4})\x01', d1, re.S):
        subs[m.group(1)].append(m.start())
    hit = [(a, o) for a, o in subs.items() if len(o) == 2
           and len(re.findall(rb'\x66\xc7\x05' + re.escape(a) + rb'\x02\x00', d1)) == 1
           and len(re.findall(rb'\x66\xc7\x05' + re.escape(a) + rb'\x06\x00', d1)) == 1]
    assert len(hit) == 1, ('7c: timeToNegotiate', [(a.hex(), o) for a, o in hit])
    a, sub = hit[0]
    for o in sub:
        assert bytes(p.get(1, o, 8)) == d1[o:o + 8] and fixups_over(p, 1, o, 8) == [o + 3] and p.target(1, o + 3)[0] == 2, \
            ('7c: a negotiation site rewritten by another hook', hex(o), bytes(p.get(1, o, 8)).hex())
    return {'ttn': p.target(1, sub[0] + 3)[1], 'sub': sub}


def moves_sites(p):
    """item (1) 7a, the moves budget (MC 26/11): the two counters' functions and AddCareerPoolPlayer's two deal-tail
    callers in the original exe. cseg_53EF9 (purchases left) / cseg_53F13 (sales left) = `mov ax, X; mov D2, ax;
    mov ax, Y; sub D2, ax; ret` (X = this season's ration, Y = the deals made); their first instruction (6 bytes, the
    fixup of X at +2) becomes `jmp mkt_pl_s / mkt_sl_s; nop`, the original body continues at +6 (MKT_PL_BODY /
    MKT_SL_BODY). buy = cseg_56615's `call AddCareerPoolPlayer; add Y_buy, 1; ret` (the seller's invented player),
    sale = cseg_56129's `call AddCareerPoolPlayer; add Y_sale, 1; pop D1; call cseg_52EA6; ret` (our player at the
    buyer): their target the game's AddCareerPoolPlayer (h2_site's), the sites still calls (chained). jobs = dseg_D6E00
    (cseg_8D839's `mov D0, 7; mov ax, jobs; sub D0, ax`); AddCareerPoolPlayer's own variables from its body:
    numForeignMarketPlayers2, careerForeignMarketPlayers, dseg_D6E04 (this season's entries), lastLoadedExtNumber.
    One match each in every language."""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    D0 = r['D7'] - 28
    D1, D2 = D0 + 4, D0 + 8
    pk = lambda a: re.escape(struct.pack('<I', a))
    u = lambda m, k: struct.unpack('<I', m.group(k))[0]
    fn = [(x.start(), u(x, 1), u(x, 2)) for x in re.finditer(rb'\x66\xa1(.{4})\x66\xa3' + pk(D2) + rb'\x66\xa1(.{4})\x66\x29\x05'
                                                          + pk(D2) + rb'\xc3', d1, re.S)]
    assert len(fn) == 2, ('moves: the two counters\' functions', [hex(f[0]) for f in fn])
    t = h2_site(p)['target']
    rel = lambda o: o + 5 + struct.unpack_from('<i', d1, o + 1)[0]
    buy = [(x.start(1), u(x, 2)) for x in re.finditer(rb'(\xe8....)\x66\x83\x05(.{4})\x01\xc3', d1, re.S) if rel(x.start(1)) == t]
    sale = [(x.start(1), u(x, 2)) for x in re.finditer(rb'(\xe8....)\x66\x83\x05(.{4})\x01\x8f\x05' + pk(D1) + rb'\xe8....\xc3',
                                                       d1, re.S) if rel(x.start(1)) == t]
    assert len(buy) == 1 and len(sale) == 1, ('moves: the deal tails', buy, sale)
    pl = [f for f in fn if f[2] == buy[0][1]]
    sl = [f for f in fn if f[2] == sale[0][1]]
    assert len(pl) == 1 and len(sl) == 1 and pl[0] != sl[0], ('moves: the counters vs the tails', fn, buy, sale)
    jm = [u(x, 1) for x in re.finditer(rb'\x66\xc7\x05' + pk(D0) + rb'\x07\x00\x66\xa1(.{4})\x66\x29\x05' + pk(D0), d1, re.S)]
    assert len(jm) == 1, ('moves: jobs (cseg_8D839)', jm)
    m = re.compile(rb'\x66\xa1(.{4})\x66\xa3' + pk(r['D7']) + rb'.{16,120}?\xc7\x05' + pk(r['D7'] + 4 * 7) + rb'(.{4})', re.S).match(d1, t)
    assert m, ('moves: AddCareerPoolPlayer\'s head', d1[t:t + 64].hex())
    nfm2, cfmp = u(m, 1), u(m, 2)
    e = re.compile(rb'\x66\x83\x05' + pk(nfm2) + rb'\x01\x66\x83\x05(.{4})\x01\xc6\x05(.{4})\xff\xc3', re.S).search(d1, t, t + 0x120)
    assert e, ('moves: AddCareerPoolPlayer\'s tail', hex(t))
    for o, n in ((pl[0][0], 6), (sl[0][0], 6), (buy[0][0], 5), (sale[0][0], 5)):
        assert bytes(p.get(1, o, n)) == d1[o:o + n] or (n == 5 and bytes(p.get(1, o, 1)) == b'\xe8'), \
            ('moves: a site rewritten by another hook', hex(o), bytes(p.get(1, o, n)).hex())
    for o in (pl[0][0], sl[0][0]):
        assert fixups_over(p, 1, o, 6) == [o + 2] and p.target(1, o + 2)[0] == 2, ('moves: a counter\'s first instruction', hex(o))
    for o in (buy[0][0], sale[0][0]):
        assert fixups_over(p, 1, o, 5) in ([], [o + 1]), ('moves: a fixup in a tail call', hex(o), fixups_over(p, 1, o, 5))
    return {'pl': pl[0][0], 'sl': sl[0][0], 'buy': buy[0][0], 'sale': sale[0][0], 'D2': D2, 'jobs': jm[0], 'nfm2': nfm2,
            'cfmp': cfmp, 'newn': u(e, 1), 'llext': u(e, 2), 'X': (pl[0][1], sl[0][1]), 'Y': (pl[0][2], sl[0][2])}


def deal_sites(p):
    """the deal's two functions (MC 21/11, the direction hook): cseg_55F53 (a CPU club's offer accepted: the human
    sells) and cseg_592D5 (the human buys) - each `call cseg_5E2E0; mov ax, offerAmount; mov [D0], ax` (then x 3E8h:
    the money shown), then its legs
    `mov ax, [slot var]; mov [D1], ax; call <leg>` on cseg_56129 (a SALE) and cseg_56379 (a BUY: the function holding
    trade_sites' SOLD call). The main slot dseg_17A6CE = the first SALE leg's variable in the sale function = the first
    BUY leg's in the purchase (asserted equal); offerAmount the same in both. Each function has exactly one caller
    (OffersCommon / PlayerOffersOnSelect12): those calls are the sites ('sale_call', 'buy_call'), still the original
    call. One match each in every language; the variables' operands carry their obj2 fixups"""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    D0 = r['D7'] - 28
    D1 = D0 + 4
    pk = lambda a: re.escape(struct.pack('<I', a))
    rel = lambda o: o + 5 + struct.unpack_from('<i', d1, o + 1)[0]
    tr = trade_sites(p)
    e = [x.start() for x in re.finditer(rb'\xff\x35' + pk(D1) + rb'\x66\xa1' + pk(D0) + rb'\x66\xa3' + pk(D0 + 24),
                                        d1[tr['sale'] - 0x260:tr['sale']], re.S)]
    assert len(e) == 1, ('mkth3 deal: cseg_56129 entry', e)
    s56129 = tr['sale'] - 0x260 + e[0]
    fns = {}
    for m in re.finditer(rb'\xe8.{4}\x66\xa1(.{4})\x66\xa3' + pk(D0) + rb'(?=.{0,12}\xe8\x03)', d1, re.S):  # (x 3E8h next)
        legs = [(rel(m.start() + x.start(2)), struct.unpack('<I', x.group(1))[0], m.start() + x.start())
                for x in re.finditer(rb'\x66\xa1(.{4})\x66\xa3' + pk(D1) + rb'(\xe8.{4})', d1[m.start():m.start() + 0x240], re.S)]
        if any(t == s56129 for t, _, _ in legs):
            fns[m.start()] = (struct.unpack('<I', m.group(1))[0], legs)
    assert len(fns) == 2, ('mkth3 deal: the two deal functions', [hex(f) for f in fns])
    out = {}
    for f, (offer, legs) in fns.items():
        bt = {t for t, _, _ in legs if t != s56129}
        assert len(bt) == 1 and next(iter(bt)) < tr['sold'] < next(iter(bt)) + 0x300, ('mkth3 deal: BUY legs', hex(f), bt)
        sales = [v for t, v, _ in legs if t == s56129]
        buys = [v for t, v, _ in legs if t != s56129]
        nb = re.compile(rb'(\x01|\x29)\x05(.{4})', re.S).search(d1, f + 0x10, f + 0x40)   # (add / sub newBalance, eax)
        kind = 'buy' if nb and nb.group(1) == b'\x29' else 'sale'
        out[kind] = (f, offer, sales[0] if kind == 'sale' else buys[0], legs)
    assert set(out) == {'sale', 'buy'}, ('mkth3 deal: kinds', list(out))
    (fs, offs, mains, legs_s), (fb, offb, mainb, legs_b) = out['sale'], out['buy']
    assert offs == offb and mains == mainb, ('mkth3 deal: offerAmount / dseg_17A6CE differ', hex(offs), hex(offb),
                                             hex(mains), hex(mainb))
    for f, legs in ((fs, legs_s), (fb, legs_b)):
        assert p.target(1, f + 7) == (2, offs), ('mkth3 deal: offerAmount fixup', hex(f))
        for t, v, o in legs:
            assert p.target(1, o + 2) == (2, v), ('mkth3 deal: a leg variable\'s fixup', hex(o))
    site = {}
    for k, f in (('sale_call', fs), ('buy_call', fb)):
        c = [m.start() for m in re.finditer(rb'\xe8', d1) if m.start() + 5 <= len(d1) and rel(m.start()) == f]
        assert len(c) == 1, ('mkth3 deal: callers', k, [hex(x) for x in c])
        assert p.call_target(1, c[0]) == (1, f), ('mkth3 deal: the call rewritten by another hook', k, hex(c[0]))
        site[k] = c[0]
    return dict(site, sale_fn=fs, buy_fn=fb, offer=offs, main=mains)


def job_sites(p):
    """the job change's sites in the original exe (MC 16/11 Q4): job = cseg_942F2's `call cseg_5A6A1` (xleft's pattern;
    the call or an earlier hook's, chained), tail = its `mov ax, D7; mov D0, ax; jmp cseg_5DB56` jmp; cseg_5DB56 has
    exactly two callers (InitCareer's call and this jmp: a third would be a path the market does not see); sel =
    selTeamNumber, cseg_5A6A1's `mov ax, selTeamNumber; mov D0, ax; push D1; call GetPlayerAtIndex`"""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    D0, D7 = r['D7'] - 28, r['D7']
    D1 = D0 + 4
    pk = lambda a: re.escape(struct.pack('<I', a))
    m = [x.start(1) for x in re.finditer(rb'\x66\xa1' + pk(D0) + rb'\x66\xa3' + pk(D7) + rb'\x66\xa1....\x66\x0b\xc0\x75.'
                                         rb'\xff\x35' + pk(D1) + rb'\xff\x35' + pk(D7) + rb'(\xe8....)\x8f\x05' + pk(D7) +
                                         rb'\x8f\x05' + pk(D1), d1, re.S)]
    assert len(m) == 1, ('mkth3 job: cseg_942F2', m)
    job = m[0]
    t5a = job + 5 + struct.unpack_from('<i', d1, job + 1)[0]
    m = [x.start() + 12 for x in re.finditer(rb'\x66\xa1' + pk(D7) + rb'\x66\xa3' + pk(D0) + rb'\xe9', d1[job:job + 0x140])]
    assert len(m) == 1, ('mkth3 job: cseg_942F2 jmp cseg_5DB56', m)
    tail = job + m[0]
    t5d = tail + 5 + struct.unpack_from('<i', d1, tail + 1)[0]
    calls = [i for i in range(len(d1) - 5) if d1[i] in (0xE8, 0xE9) and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == t5d]
    assert len(calls) == 2 and tail in calls, ('mkth3 job: cseg_5DB56 callers (InitCareer + cseg_942F2 only)', calls)
    m = [x.group(1) for x in re.finditer(rb'\x66\xa1(....)\x66\xa3' + pk(D0) + rb'\xff\x35' + pk(D1) + rb'\xe8',
                                         d1[t5a:t5a + 0x80], re.S)]
    assert len(m) == 1, ('mkth3 job: cseg_5A6A1 selTeamNumber', m)
    for o, op in ((job, b'\xe8'), (tail, b'\xe9')):
        assert bytes(p.get(1, o, 1)) == op, ('mkth3 job: site rewritten by another hook', hex(o), bytes(p.get(1, o, 5)).hex())
    return {'job': job, 'tail': tail, 'sel': struct.unpack('<I', m[0])[0], 'calls': calls}


def ctx_off(*fields):
    """{field: offset in MktCtx, 'size_': sizeof} (i486, the exe's layout) from the compiler itself: a char array of
    offsetof + 1 per field, its size read back from clang -S (the harness / host tests: h3calls, h3done, h3rc ...)"""
    import subprocess
    import tempfile
    import cobj
    tools = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, 'ctxoff.c')
        open(src, 'w').write('#include <stddef.h>\n#include "%s/mkthook.h"\n' % tools
                             + ''.join(f'char off_{i}[offsetof(MktCtx, {f}) + 1];\n' for i, f in enumerate(fields))
                             + 'char off_size_[sizeof(MktCtx) + 1];\n')    # (off_<index>: a field may be `h.hpid`)
        s = subprocess.run(['clang', *cobj.CFLAGS, '-Wno-error', '-I' + tools, '-S', '-o', '-', src],
                           capture_output=True, text=True, check=True).stdout
    got = {m.group(1): int(m.group(2)) - 1 for m in re.finditer(r'^off_(\w+):\s*\n\s*\.zero\s+(\d+)', s, re.M)}
    return dict({f: got[str(i)] for i, f in enumerate(fields)}, size_=got['size_'])


def h3_site(p):
    """obj1 site of H3-file in the original exe: GetTeamPointer's `call cseg_243BD` - after its search loop (add [A0],
    2ACh (TeamFile); jmp short) the 15 pseudo-register pushes, the call, then pop [A6] (A6 = A0 + 24). Language-free (no
    dseg constant): one match in each exe. The site is the original call or an earlier hook's (chained)."""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    pk = lambda a: re.escape(struct.pack('<I', a))
    m = [x.start(1) for x in re.finditer(rb'\x81\x05' + pk(r['A0']) + rb'\xac\x02\x00\x00\xeb.(?:\xff\x35....){15}(\xe8....)'
                                         rb'\x8f\x05' + pk(r['A0'] + 24), d1, re.S)]
    assert len(m) == 1, ('mkthook h3: GetTeamPointer site', m)
    at = m[0]
    t = at + 5 + struct.unpack_from('<i', d1, at + 1)[0]
    assert d1[t - 1] in (0xC3, 0xFE), ('mkthook h3: cseg_243BD not after a ret / jmp', hex(t))
    cur = bytes(p.get(1, at, 5))
    assert cur == d1[at:at + 5] or cur[0] == 0xE8, ('mkthook h3: site not a call', cur.hex())
    return at


# 4.3 the load half's warning box (MC 13/11 S3; texts to Davide via Regia 14/11): the small font, <= BOX_W px
BOX = {'it': 'DATI MERCATO CPU ASSENTI: RIPARTE A FINE STAGIONE', 'en': 'CPU MARKET DATA MISSING: RESTARTS AT SEASON END',
       'fr': 'DONNEES MERCATO CPU ABSENTES: REPART EN FIN DE SAISON', 'de': 'CPU-MARKT-DATEN FEHLEN: NEUSTART ZUM SAISONENDE'}
BOX_W = 290                                     # (continueMenu's text entry: 300 wide)
WAIT = {'it': ('ATTENDERE: SALVATAGGIO', 'ATTENDERE: CARICAMENTO', 'ATTENDERE: PREPARAZIONE MERCATO'),
        'en': ('PLEASE WAIT: SAVING', 'PLEASE WAIT: LOADING', 'PLEASE WAIT: PREPARING MARKET'),
        'fr': ('PATIENTEZ: SAUVEGARDE', 'PATIENTEZ: CHARGEMENT', 'PATIENTEZ: PREPARATION MERCATO'),
        'de': ('BITTE WARTEN: SPEICHERN', 'BITTE WARTEN: LADEN', 'BITTE WARTEN: MARKT WIRD VORBEREITET')}
# (Davide 14/11 the save / load texts; the new career's (MC 14/11) proposed, to Davide via Regia. The strip: x 8 .. 312)
WAIT_W = 304
LOAD_ROOTS = ['mkt_from_mkt', 'mkt_load_car', 'mkt_restart_in', 'mkt_loaded', 'mkt_restart', 'mkt_load_name',
              'mkt_load_rc', 'mkt_load_fnv', 'mkt_msg', 'mkt_mk', 'mkt_car_hash', 'mkt_car_mem', 'mkt_car_buf',
              'mkt_load_pre', 'mkt_load_post', 'mkt_wait', 'mkt_wtxt', 'mkt_new_in', 'mkt_new', 'mkt_prevslot',
              'mkt_season']


def load_site(p):
    """obj1 offset of LoadCareerFile's `call LoadFile` (A0 = the file's name there): `mov A1, offset careerFileBuffer;
    call LoadFile; jnz; call SetZeroFlag2; jnz; call ProcessCareerFile` (trailer.py's pattern; the buffer unique to it)"""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    a1 = sacups.regs(d1)['A1']
    m = [x for x in re.finditer(rb'\xc7\x05' + re.escape(struct.pack('<I', a1)) + rb'(.{4})\xe8.{4}\x75.\xe8.{4}\x75.\xe8.{4}',
                                d1, re.S)]
    m = [x for x in m if sum(y.group(1) == x.group(1) for y in m) == 1]
    assert len(m) == 1, ('mktload: LoadCareerFile', len(m))
    at = m[0].start() + 10
    assert p.get(1, at, 1)[0] == 0xE8, 'mktload: LoadCareerFile call LoadFile'
    return at


TC_LFILE_SHA = 'be904a6'                         # (4.2 team cache 1b+: trailer.py tc_lfile; a change there = re-review)


def load_prev(p, site, d1):
    """LoadCareerFile's `call LoadFile` previous target (MC 14/11 C: the .CAR hashed right after LoadFile returns, so
    nothing may sit in between that changes the bytes). Allowed: the original LoadFile, or 4.2 team cache 1b+ tc_lfile
    (trailer.py, be904a6: LSIZE, then `jmp LoadFile` - the buffer as read; a .CAR too long for the stage is not read,
    ZF = 1 on a stale buffer, and load_trailer refuses it before EN_AFTER, so mkt_loaded never sees that hash; the next
    load's mkt_load_pre resets). Anything else asserts (MC 20/11: red twin test_mktpages_load_prev)."""
    import struct
    import trailer
    lf = p.call_target(1, site)
    tcl = trailer.LABELS.get('tc_lfile')
    assert lf == (1, site + 5 + struct.unpack_from('<i', d1, site + 1)[0]) or (tcl and lf == (1, tcl[1])), \
        ('mktload: LoadCareerFile call LoadFile already hooked by neither LoadFile nor tc_lfile (4.2 team cache 1b+, '
         f'{TC_LFILE_SHA}): the hash would see its changes - re-review (MC 20/11)', lf)
    return lf


def load_patch(p, ext, flags):
    """mktload.c at obj4+MKTLOAD_AT (MC 14/11), on mkthook.c's symbols (LABELS): mkt_from = its .MKT reader, the
    career load's callback mkt_loaded (engine.after_process), LoadCareerFile's `call LoadFile` -> mkt_load_name (the
    name), the box's text in the exe's language; returns its end"""
    import struct
    import cobj
    import engine
    import instcheck
    import sacups
    import swe
    import swefile
    import swreg
    from complist import px
    msg = BOX[swe.LANG[0]]
    import complist
    for t in BOX.values():                      # (all four at every build: font chars only, as difficulty._font_guard)
        assert px(t) <= BOX_W and len(t) < 64 and not complist.font_odd(t), ('mktload: the box text', t, px(t))
    for t in sum(WAIT.values(), ()):
        assert px(t) <= WAIT_W and len(t) < 40 and not complist.font_odd(t), ('mktload: the wait text', t, px(t))
    at = swreg.MKTLOAD_AT
    site = load_site(p)
    ins = instcheck.sites(p)
    d1 = bytes(p.le.obj_bytes(1))
    d7 = sacups.regs(d1)['D7']
    lf = load_prev(p, site, d1)
    ext = dict(ext, swe_recover=swefile.LABELS['swe_recover'])
    ext.update({k: LABELS[k][:2] for k in ('mkt_ctx', 'mkt_err', 'mkt_line', 'mkt_item', 'mkt_car', 'mkt_from',
                                           'mkt_dpmi', 'mkt_pass', 'mkt_start', 'mkt_stop', 'mkt_hpid', 'mkt_car_name',
                                           'mkt_name', 'mkt_profile', 'mkt_seed_force', 'mkt_rowseen', 'mkt_ageing',
                                           'mkt_h3_sweep', 'mkt_h3_sweep_w1', 'mkt_age_load',
                                           'mkt_prevslot_in', 'mkt_ps_log', 'mkt_head', 'mkt_same', 'mkt_hmatch',
                                           'mkt_locs', 'mkt_file_ok', 'mkt_home')})   # (+ A3's: (c) 29/11; 43-mktswap's row -> club)
    if TEST:
        ext['mkt_tk'] = LABELS['mkt_tk'][:2]
        ext.update(test_patch(p))               # (MC 704 (A): the MKT_H4 probes in the MKTT band, not in MKTLOAD)
    ext.update(MKT_LOADFILE=p.call_target(1, site), MKT_ERRTEXT=ins['ERRTEXT'], MKT_A6R=ins['A6R'],
               MKT_CONTMENU=ins['CONTMENU'], MKT_SHOWMENU=ins['SHOWMENU'], MKT_REGS=(2, d7 - 28), MKT_D1=(2, d7 - 24), MKT_A1=(2, d7 + 8),
               MKT_FONTW=(ins['CONTMENU'][0], ins['CONTMENU'][1] + instcheck.FONT_FLAG))
    import xtra
    ext.update(MKT_XTEAM=(1, xtra.LABELS['xteam']))     # (MC 22/11: mkt_loaded drops xtra_wage's cached block)
    import careerworld
    y0 = p.get(1, careerworld.LABELS['WTAB'] + careerworld.REC * (WORLD - 1) + 42, 1)[0]   # (world 5's first year
    assert y0 == careerworld.LABELS['year0'].get(WORLD), \
        ('mktload: world 5 first year - 1900 (WTAB +42) is not careerworld\'s own', y0, careerworld.LABELS['year0'])
    #  - 1900: mkt_season's base. MC 653: keyed to the world careerworld built (the release World 2026-27 = 126; world_ns's
    #  2025-26 test world = 125, its own first season = 1 there too) - the check guards the +42 offset, not the data
    ext['MKT_SEASONP'] = (2, careerworld.LABELS['sites']['season'])
    flags = flags + [f'-DMKT_Y0={y0}u']
    ext.update(MKT_NFM2=(2, careerworld.LABELS['nfm2']), MKT_CFMP=(2, careerworld.LABELS['cfmp']))   # (R: mkt_prevslot -
    #                                                                   careerworld w_chg's change list; h3's moves sites find the same)
    import quietend
    drawtext, smallt, delta, linadr, _ = quietend.draw_sites(p)
    ext.update(MKT_DRAWTEXT=(1, drawtext), MKT_SMALLT=smallt, MKT_DELTA=delta, MKT_LINADR=linadr)
    syms, end, bss = cobj.link(p, cobj.compile_c(LOAD_SRC, flags + ['-DMKT_BOX'], sections=True), at, (4, 0), externs=ext,
                               limit=swreg.MKTLOAD_END + TEST_SPILL, text_obj=4, roots=LOAD_ROOTS)
    assert not bss, 'mktload.c: no .bss'
    assert all(tuple(syms[k][:2]) == tuple(ext[k]) for k in TEST_DATA if k in syms) if TEST else \
        not set(TEST_DATA) & set(syms), \
        'mktload: the harness snapshot / forced move are mkttest.c\'s (MKT_TEST only, MC 16/11; MKTT band, MC 704 (A))'
    LINKED['MKTLOAD'] = (at, swreg.MKTLOAD_END + TEST_SPILL, 0 if TEST else 256)
    assert end + (0 if TEST else 256) <= swreg.MKTLOAD_END + TEST_SPILL, ('mktload: under the 256 B floor of MKTLOAD_END', hex(end))
    fr = LABELS['mkt_from'][:2]
    p.put(*fr, struct.pack('<I', syms['mkt_from_mkt'][1]))     # (season 0's reader: a pointer with its fixup)
    p.add_ptr(*fr, *syms['mkt_from_mkt'][:2])
    wp = LABELS['mkt_waitp'][:2]
    p.put(*wp, struct.pack('<I', syms['mkt_wait'][1]))       # (the save's wait line: mkthook.c calls it through this)
    p.add_ptr(*wp, *syms['mkt_wait'][:2])
    for k, t in enumerate(WAIT[swe.LANG[0]]):
        p.put(syms['mkt_wtxt'][0], syms['mkt_wtxt'][1] + 40 * k, t.encode('latin1') + b'\0')
    p.put(*syms['mkt_msg'][:2], msg.encode('latin1') + b'\0')
    p.branch(1, site, 0xE8, *syms['mkt_load_name'][:2])      # LoadCareerFile's `call LoadFile`: the name first
    engine.CALL_AT['mkt_loaded'] = syms['mkt_loaded'][:2]
    engine.CALL_AT['mkt_prevslot'] = syms['mkt_prevslot'][:2]
    engine.CALL_AT['mkt_new'] = syms['mkt_new'][:2]          # (engine.after_new; the new career's start lives here)
    engine.bind(p, 'mkt_season', syms['mkt_season'][:2])    # (engine.after_season: sacups' AS_CB dword, emitted before)
    LABELS.update(syms)
    print(f'exe: CPU market load half (mktload.c): obj4+{at:#x}..{end:#x} ({end - at} B, {swreg.MKTLOAD_END + TEST_SPILL - end} B '
          f'left to MKTLOAD_END {swreg.MKTLOAD_END + TEST_SPILL:#x}); LoadCareerFile call LoadFile obj1+{site:#x}; box "{msg}"')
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
    return {'acpp': at, 'target': t, 'D0': D0, 'A0': r['A0']}


def career_menu(p):
    """careerMenu (obj2, the NEW CAREER screen's packed menu): CareerMenu's `mov A6, offset careerMenu; call ShowMenu`
    after `mov A0, offset aCareer; call CheckContinueAbortPrompt; jnz` (the seed lines before it). Returns its obj2
    offset; its init / after-draw dwords are hdr+0 / hdr+4."""
    import re
    import struct
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    pk = lambda a: re.escape(struct.pack('<I', a))
    m = [x.start(2) for x in re.finditer(rb'\x66\xa3(....)\x66\xc7\x05\1\x00\x00\xc7\x05' + pk(r['A0']) + rb'....\xe8....\x75.'
                                         rb'\xc7\x05' + pk(r['A0'] + 24) + rb'(....)\xe8', d1, re.S)]
    d2 = bytes(p.le.obj_bytes(2))
    t = [p.target(1, o) for o in m]               # (a second menu has the same lines: its header 0 / 1 / x 62; ours:
    t = [x for x in t if x[0] == 2 and struct.unpack_from('<IHHH', d2, x[1] + 12) == (3, 92, 0, 120)]  # default 3, x 92)
    assert len(t) == 1, ('mkthook: careerMenu', m, t)
    return t[0][1]


def menu_patch(p, at, syms, lang):
    """the NEW CAREER row (MENU_ASM) at obj4+at, careerMenu's init / after-draw chained; returns its end"""
    import struct
    import controls
    import cpucards
    import nasmcave
    import zones
    from complist import px
    lbl, v0, v1, v2 = ROW[lang]
    albl, a0, a1 = AGE[lang]
    for t in sum(ROW.values(), ()) + sum(AGE.values(), ()):   # (all four languages at every build)
        assert px(t) <= ROW_W and all(c.isupper() or c in " -'" for c in t), ('mkthook: the rows\' text', t, px(t))
    hdr = career_menu(p)
    prev = [p.target(2, hdr + k) for k in (0, 4)]
    q = lambda t: '"' + t + '"'
    sym = {'PREV_INIT': prev[0], 'PREV_FIN': prev[1], 'SWOSPP': controls.locate(p)['SWOSPP'],
           'MENU_': zones._current_menu(p), 'DRAWITEM': (1, cpucards.find(p)['DRAWITEM']),
           'PROFILE': syms['mkt_profile'][:2], 'NE': (0, NE), 'LBL': (0, LBL), 'VAL': (0, VAL), 'NEXT': (0, NEXT),
           'ROW_DY': (0, ROW_DY), 'MENUSZ_': (0, MENUSZ), 'LBL_S': (0, q(lbl)), 'V0_S': (0, q(v0)), 'V1_S': (0, q(v1)),
           'V2_S': (0, q(v2)), 'OFF_': (0, OFF), 'ROWSEEN': syms['mkt_rowseen'][:2], 'AGEING': syms['mkt_ageing'][:2],
           'ALBL_S': (0, q(albl)), 'A0_S': (0, q(a0)), 'A1_S': (0, q(a1))}
    code, fix, rel = nasmcave.assemble_obj(MENU_ASM, at, sym, 4)
    lab = nasmcave.labels(MENU_ASM, at, sym)
    assert not any(p.get(4, at, len(code)))
    p.put(4, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(4, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(4, at + o, t_obj, t_off)
    for k, l in ((0, 'mkt_mi'), (4, 'mkt_mf')):
        p.retarget(2, hdr + k, 4, lab[l])
        p.put(2, hdr + k, struct.pack('<I', lab[l]))
    LABELS.update({k: (4, lab[k]) for k in ('mkt_mi', 'mkt_mf', 'mkt_tog', 'mkt_atog', 'TAB', 'TAB2')})
    return (at + len(code) + 3) & ~3


def check_pages(p):
    """before the save: market linked => the market's own obj4 pages (MKTHOOK_AT's page .. the page of obj4's last
    linked byte, p.hi) in use (no empty page in a release, MC 13/11). MC 20/11 ruling A: the pages past the last linked
    byte are trailing - patch.py's trim_tail (the ONE trim, after p.save) drops them from the file (vsize unchanged:
    zero-filled as .bss), so they are no longer checked here; an empty page BELOW the last linked byte still FAILs (and
    obj4check (a)). The day a band links after MKTAGE (PRESS2), MKTAGE's empty pages stop being trailing and this
    FAILs: the 4.3 freeze's obj4pack step. 16/11: the pages below MKTHOOK are the 4.2 bands' (S7SWAP / SREG2 / TKUI gaps
    of the 4.2 release itself): tools/obj4check.py rule (a) checks the whole object for their owners"""
    import modver
    import swreg
    import obj4check
    #  (engine.LATE empty: patch_exe's own assert, just before this call - MC 30/11)
    if not on() or modver.is_test():
        return
    hi = p.hi.get(4, 0)
    assert hi > swreg.MKTAGE_AT, ('mkthook: market linked, obj4\'s last linked byte below MKTAGE', hex(hi))
    # (26/11, the market linked in every build: a page whose bands are all RELEASE_ON ones switched off here - STARS
    #  above MKTAGE in a scenario build - is not a release's: the release recipe links them, relon.py refuses a release
    #  dir without one. Any other empty page below the last linked byte still asserts)
    off = {modver.RELEASE_ON_BAND[v] for v in getattr(modver, 'RELEASE_ON', ()) if os.environ.get(v, '') in ('', '0')}
    bl = obj4check.bands()
    for page in range(swreg.MKTHOOK_AT // 0x1000, -(-hi // 0x1000)):
        if any(p.get(4, page * 0x1000, 0x1000)):
            continue
        cov = [n for n, a, e in bl if a < (page + 1) * 0x1000 and e > page * 0x1000]
        if cov and all(n in off for n in cov):
            print(f'exe: obj4 page {page + 1} empty: only {", ".join(cov)} (RELEASE_ON, off in this build - not a release)')
            continue
        # (MC 27/11, Shaved stars_editor on 598df83: a scenario build with a RELEASE_ON band off - so not a release - whose
        #  empty page also holds an unlinked 4.3 reservation, e.g. DBED off + STYLE, STYLE + DBSC off, with GPX linked above.
        #  Exempt only when at least one RELEASE_ON band of the page is off: a release links them all, so this never fires
        #  there, and obj4check (a) stays the release gate for any all-zero page)
        if cov and any(n in off for n in cov) and all(n in off or swreg.band_class(n) == '4.3' for n in cov):
            print(f'exe: obj4 page {page + 1} empty: only {", ".join(cov)} (RELEASE_ON off + unlinked 4.3 reservations '
                  f'in this build - not a release)')
            continue
        raise AssertionError(f'mkthook: obj4 page {page + 1} empty below the last linked byte obj4+{hi:#x} in a release '
                             f'(MC 13/11 + 20/11)')
