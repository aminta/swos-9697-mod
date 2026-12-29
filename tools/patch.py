"""Build patched ITALIAN.EXE + DATA/TEAM.020 into c/SWOS (DOSBox-X install).

Patches:
 1. teamsCountryNumbers[20] (Italy) -> ITALY_BASE, so Italy can hold >51 teams
    without its global team numbers overlapping Latvia's (someLeaguesTable,
    2000 entries, keeps per-team promotion/relegation deltas by global number).
 2. Italian league structure rebuilt with 4 divisions (A, B, C1, C2) inside the
    zero-filled slack at the end of the code object; italyTable's fixup is
    retargeted there and the object's virtual size is grown to cover it.
 3. TEAM.020: non-league teams become C1, placeholders fill C1/C2 to 18 each.
"""
import os
import re
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from le import LE
from lepatch import LEPatch, add_object, add_object_page
import c1c2
import cafcups
import countries
import historic
import kitcolors
import shirtnum
import weeks
import purple
import blond
import xtra
import xleft
import pgroups
import engine
import menunum
import avgprice
import opsign
import subcard
import dribble
import joyfix
import fmtpage
import menumusic
import longtable
import mkseason
import careerworld
import bigtables
import worldpool
import benchnum
import split
import statecup
import nsl97
import nz97
import finals97
import mls97
import arg97
import lib97
import sacups
import trailer
import menulevels
import menutab
import nasmcave
from strpool import StrPool

ROOT = os.path.join(os.path.dirname(__file__), '..')
ITALY = 20
SLOW = False               # 4.2 MATCH SPEED (slow.py) PARKED (Davide 13/11 via Regia, MC ok): judder on Android - the
                           # doubled frames show, and SPEED.CFG keeps a level across runs. Off in every build: no row,
                           # no GameLoop hook, SPEED.CFG never read (slow.assert_off). A module constant on purpose: no
                           # env var can turn it on in a release. PERS2 imports it (one switch for both builds).
ITALY_BASE = 1850          # free global numbers: ~1794..1999
OBJ1_NEW_VSIZE = 0xa6000     # + five added pages (lepatch.add_object_page)
OBJ3_ARENA = 0x1000 * __import__('swreg').OBJ3_MAX_PAGES   # (0x20000 = 32 pages until 4.2 x3all, MC 16/11)
                             # 4.0.6 obj3 (mod code after obj2, CONVENTIONS 23): its file pages (mod pages, then the C
                             # engine's code, PLAN §19 step O) stay below this; the engine arena + spec buffer go here,
                             # zero-filled (vsize only, the engine zeroes it: DOS/4GW does not)
OBJ3_PAGES = __import__('swreg').OBJ3_GP3[1] // 0x1000   # (31 = 15 + the GP3 band's 16, 4.2 x3all; 15 from 4.2, MC 14/11: >= 256 B obj3 room per language, asserted below) obj3+0: benchx (the long benches), code + data; then (4.0.6) kittrain, squadnum, mk_keep,
                             # oppl, cpucards, whitehair, finance, kbd2, stoppage, xleft, usc_snap (bteam, then ctview:
                             # the COPPE CONTINENTALI view, <= 0x1200; then option C's builder, ctgame; then gkinj, s1, bteam, cpurefill, ffp, edteam (the chain's end); 13 for every branch, the Integratore 03/11; 14 from 4.0.6 I10p: keytext (after kbfirst) + edteam (after ffp), 04/11); the LAST page (LT3_AT): zones' ring +
                             # bskip, longtable, mainbtn in a build with gplay (patched before the chain: gplay's room)
LT3_AT = __import__('swreg').OBJ3_LT   # (0xE000, PINNED - 4.2 x3all: was 0x1000 * OBJ3_PAGES - 0x1000)
assert LT3_AT + 0x1000 == __import__('swreg').OBJ3_GP3[0] and 0x1000 * OBJ3_PAGES <= OBJ3_ARENA
LT3_FLOOR, LT3_FLOOR_TEST = 256, 64   # obj3 low chain's room before LT3_AT: 256 B in a release exe (MC 14/11); 64 B in a build with
                             # a test switch (modver.is_test(): TEST_VARS / *_FORCE - BPLACE_FORCE's bplace.force sits on
                             # the chain's end, 131 B), never a release exe (MC 29/11, row 23 item 5 case A)


def lt3_floor(test):
    return LT3_FLOOR_TEST if test else LT3_FLOOR


def lt3_room_ok(left, test):
    """The obj3 low chain's floor check: left = LT3_AT - st_end; test = modver.is_test() of the build."""
    return left >= lt3_floor(test)
GP3_AT, GP3_END = __import__('swreg').OBJ3_GP3   # (4.2 x3all: the GP3 band after the longtable page: gplay.c; ctgame's scratch
                             # CG_BSS, vsize only, follows at 0x1000 * OBJ3_PAGES - Shaved's condition-2 exception, MC 16/11)
assert GP3_END == 0x1000 * OBJ3_PAGES
SA_CAVE = 0xa1000            # first added page: South American cups
WORLD_CAVE = 0xa2000         # second added page: new countries, CAF cups (Roadmap 2)
NZ_CAVE = 0xa4000            # fourth added page (2.1): NSSL shoot-out (the world cave may grow into page 3)
FIN_CAVE = 0xa4300           # 2.1: finals series (finals97.fin_pre)
FINALS = True                # NSL / NSSL play-offs, option B: native 4-club type-1 cup (session 28s)
ARG_CAVE = 0xa4400           # 2.1: Argentina Apertura/Clausura, aggregate, promedio (arg97)
CAREER_CAVE = 0xa6000        # 6th + 7th added pages (3.1: two; three with several worlds: cave_pages), only in builds
                             # with a historic career world (careerworld.py)
CAREER_DATA = 0xa8000        # 8th + 9th added pages (same builds; after the cave): the career packs' structs (mkseason)
HIST2_PAGE = 0x1000          # 3.2: one more page after the others (0xa6000, or 0xaa000 with a world): tourney packs'
                             # contests and the ESCI fix (historic.patch; the world cave was nearly full)
ARG_FROZEN = 0xa5fe0          # 4.2 (MC 13/11): the arg cave is closed at its 4.0 end (32 B left, no growth since 4.0):
                              # nothing new goes there - new obj1 code moves out to obj4's OBJ1MV band (swreg.OBJ1MV_AT),
                              # as obj2's page freeze; every obj1 claim updates internal/handoff/obj1-room.md
ARG_LOAD_HOOK = True

LEAGUES_OLD = bytes.fromhex('3c00144020150000000202033512')
TEAM_BASES = struct.pack('<16H', 0, 16, 26, 44, 60, 72, 86, 102, 114, 207, 207, 221, 233, 245, 287, 333)

# (teams, promoted, playoff teams, relegated, relegation playoff, playoff data)
DIVISIONS = [
    (18, 0, 0, 4, 0, 0),   # Serie A
    (20, 4, 0, 4, 0, 0),   # Serie B
    (18, 4, 0, 4, 0, 0),   # Serie C1
    (18, 4, 0, 0, 0, 0),   # Serie C2
]
TEAM_SIZE = 684

# per exe language: file, Champions Cup name (locates STR_BASE), displayed names, string pool fill order
# (the pool is first-fit: the order makes the names fit the few free string slots)
LANGS = {
    'it': dict(exe='ITALIAN.EXE', int=b'COPPA INTERCONTINENTALE', order=('LIB', 'SUP', 'CON', 'C1', 'C2', 'INT')),
    'en': dict(exe='ENGLISH.EXE', int=b'INTERCONTINENTAL CUP', order=('INT', 'LIB', 'SUP', 'CON', 'C1', 'C2')),
    'de': dict(exe='GERMAN.EXE', int=b'WELTPOKAL', reuse=('INT',),        # the game's own 'WELTPOKAL' string
               order=('CON', 'C1', 'LIB', 'SUP', 'C2')),
    'fr': dict(exe='FRENCH.EXE', int=b'COUPE INTERCONTINENTALE', order=('INT', 'LIB', 'CON', 'SUP', 'C1', 'C2')),
}


# Short contest names (the 2nd name dword: career schedule, fixtures lists; the game's own are <= 13 characters, e.g.
# 'C.D. COP EURO'). Suggested by Playaveli: long names overlapped on the career main screen.
SHORT = {sacups.LIB_ID: b'COPA LIB.', sacups.SUP_ID: b'SUPERCOPA', sacups.CON_ID: b'COPA CONMEBOL',
         cafcups.CAFCL_ID: b'CAF CL', cafcups.CAFCWC_ID: b'CAF CWC', cafcups.CAFCUP_ID: b'CAF CUP',
         cafcups.CCC_ID: b'CONCACAF CUP', cafcups.ACC_ID: b'ASIAN CC', cafcups.ACWC_ID: b'ASIAN CWC'}
SHORT_INT = {'it': b'COPPA INTERC.', 'en': b'INTERC. CUP', 'fr': b'COUPE INTERC.', 'de': None}   # WELTPOKAL is short




def short_names(p, area, lang):
    """Second name dword of the SA, CAF, CONCACAF and Asian cups -> a short name in the new obj2 page."""
    short = dict(SHORT)
    short[sacups.INT_ID] = SHORT_INT[lang]
    n = 0
    for cid, off in sacups.NAME_SITES + cafcups.NAME_SITES:
        name = short.get(cid)
        if name is None:
            continue
        assert len(name) <= 13, name
        p.put(1, off + 4, struct.pack('<I', area.add(name + b'\0') - sacups.STR_BASE))
        n += 1
    print(f'exe: short names for {n} cups')


def patch_italy(p, pool):
    """Italy's global team base and 4-division league structure. Returns cave end."""
    CAVE = (p.le.obj(1).vsize + 15) & ~15       # slack after obj1's code (ITA 0xa09c9 -> 0xa09d0, ENG 0xa0b79 -> 0xa0b80)
    d2 = p.le.obj_bytes(2)

    # 1. Italy's global team number base
    tb = d2.find(TEAM_BASES)
    assert tb >= 0 and d2.count(TEAM_BASES) == 1
    p.put(2, tb + ITALY * 2, struct.pack('<H', ITALY_BASE))

    # 2. league structure
    lo = d2.find(LEAGUES_OLD)
    assert lo >= 0 and d2.count(LEAGUES_OLD) == 1
    chairman = d2.find(b'SERIE A\0') - struct.unpack_from('<I', d2, lo + 26)[0]
    assert d2.find(b'SERIE B\0') - struct.unpack_from('<I', d2, lo + 34)[0] == chairman
    sacups.STR_BASE = chairman                  # base of all league/contest name offsets, same in every language

    n = len(DIVISIONS)
    names_at = 10 + 3 + 6 * n + 1
    hdr = bytearray(d2[lo:lo + 10])
    hdr[5] = names_at - 5
    hdr[9] = n
    body = bytes(hdr) + d2[lo + 10:lo + 13]
    for div in DIVISIONS:
        body += bytes(div)
    body += b'\0'
    name_ptrs = [struct.unpack_from('<I', d2, lo + 26)[0], struct.unpack_from('<I', d2, lo + 34)[0]]
    for name in (b'SERIE C1', b'SERIE C2'):
        name_ptrs.append(pool.add(name) - chairman)
    for ptr in name_ptrs:
        body += struct.pack('<II', ptr, ptr)
    blob = body
    assert not any(p.le.obj_bytes(1)[CAVE:CAVE + len(blob)])
    p.put(1, CAVE, blob)

    # retarget italyTable -> obj1:CAVE
    refs = [f for f in p.le.fixups() if f[3] == 2 and f[4] == lo]
    assert len(refs) == 1, refs
    p.retarget(refs[0][0], refs[0][1], 1, CAVE)
    print(f'exe: Italy base {ITALY_BASE}, leagues @ obj1+{CAVE:#x} ({len(blob)} bytes)')
    return CAVE + len(blob)


def remap_italian_cup_teams(p, remap):
    """Euro cup team lists name Italian clubs by TEAM.020 index; follow the re-sort."""
    d2 = p.le.obj_bytes(2)
    n = 0
    for hdr in (sacups.EUROCUP_HDR, sacups.CWC_HDR, sacups.UEFA_HDR):
        off = sacups.unique(d2, hdr)
        size = 7 + d2[off + 7] + 2 * d2[off + (15 if d2[off + 1] == 2 else 10)]
        for k in range(off + 7 + d2[off + 7], off + size, 2):
            if d2[k] == ITALY:
                p.put(2, k + 1, bytes((remap[d2[k + 1]],)))
                n += 1
    print(f'exe: {n} Italian clubs in euro cup lists remapped')


def cave_pages():
    """obj1 pages of the career world code (CAREER_CAVE): 3 (several worlds' tables, then 3.3.3's team cache switch
    in every big-world build overflowed 2)."""
    cp = 4                                             # (4.0.1: +1 page, cave relief: instcheck + the shirt numbers)
    mkseason.CAREER_CAVE_SIZE = 0x1000 * cp
    return cp


LT_SPACE = []
OBJ1FREE = []                                   # [start, end) in obj1 (4.2 x3all: swreg.OBJ1FREE_PAGES of gplay's pages)
OBJ1MV_ON = [False]                             # 4.2: modules moved out of obj1 to obj4 swreg.OBJ1MV_AT (MC 13/11)
R17_ON = [False]                                 # 4.2 row-17 hint (r17.py): career-world builds
OBJ1MV_NEXT = [None]                            # (the band's next free offset)
LR_ROOM = []                                    # 4.0.5 lpreal: [start, end] after simdraw on the coefficients page
LG_ROOM = []                                    # 4.0.5 lgreal: [start, end] after longtable / mainbtn


def lgreal_bss():
    import lgreal
    return lgreal.BSS_SIZE
CAREER_END = [None]                # the career cave's end after its code (4.0.1: the shirt numbers follow it)


def patch_exe(src, dst, remap, lang='it'):
    __import__('gphooks').reset()                # (4.2: the gplay hook registry, per exe)
    __import__('tempmark').reset()               # (MC 17/11: the TEMP markers of this exe)
    engine.CALL_AT.clear()                       # (4.3 MODOPT fix: the routine / item addresses are per exe - a second
    engine.ITEM_AT.clear()                       #  patch_exe in one process (test_styles, test_difficulty) bound the
                                                 #  trailer's slots to the first exe's addresses at trailer.patch, never late)
    del engine.LATE[:]                           # (MC 30/11, 43-tmdc must-fix B: the late callback dwords are per exe -
                                                 #  a second patch_exe in one process starts from none; asserted empty below)
    careerworld.set_ext_room(bigtables.ext_room())    # (4.3 option C: SEL_ROOM grows by BX + UX; 0 = today's builds)
    CAREER_END[0] = None
    LT_SPACE.clear()
    LR_ROOM.clear()
    LG_ROOM.clear()
    grown = dst + '.tmp'
    data = open(src, 'rb').read()
    worlds = bool(mkseason.worlds())
    nasmcave.NO_WORLD[0] = not worlds                  # (4.2.x: no-world test builds - lp36 - stub W_GT)
    if worlds:                                         # 4.0.5: DATA\\KITFIX.DAT beside the exe (careerworld w_kits)
        import kitfix
        nkf = kitfix.gen(os.path.join(os.path.dirname(os.path.abspath(dst)), 'DATA'))
        print(f'exe: career club kits refresh: {nkf} shipped pairs in DATA\\KITFIX.DAT' if nkf is not None else
              'exe: career club kits refresh: no team files beside the exe (no KITFIX.DAT)')
    if worlds:                                         # 4.0.6: DATA\\BAGE.nnn, the B teams' links + birth years (bteam.py)
        import bteam
        print('exe: B-team call-ups data: ' + bteam.write(os.path.join(os.path.dirname(os.path.abspath(dst)), 'DATA')))
    import dugout                                      # 4.1: the long dugouts as PITCHA-E / SWCPICHA-E beside the exe (benchx)
    print('exe: long dugouts: ' + dugout.gen(os.path.dirname(os.path.abspath(dst))))
    mkseason.register_states()                         # the career worlds' state championships (statespec.py)
    import statespec
    statespec.register_test()                          # STATESPEC_TEST=1: a world-0 test state (harness)
    if statespec.TEST or statespec.TEST2 or any(e['states'] for e in statecup.ENTRIES if e['world']):
        engine.save_item('SR', statespec.SR_SIZE, world_only=not (statespec.TEST or statespec.TEST2))      # (statespec.ko_patch: the states' rankings, the last fixed
        engine.save_item('SB', 32, world_only=not (statespec.TEST or statespec.TEST2))                     # knockout round and its winners)
        engine.after_load('st_ovr')                    # (statespec.ov_patch: ripool's overrides on the state lists)
    import lp36
    lpb = bool(mkseason.league_phase_cups() or mkseason.league_phase_worlds() or lp36.FIXTURES)
    lpb += bool(mkseason.league_phase_worlds())   # (+1 more: the UEFA coefficients, uefacoef)
    lpb += 4 * bool(mkseason.league_phase_worlds())   # (+4: the UEFA qualifying rounds, uefaq: C code + glue)
    xtra_on = bool(mkseason.xtra_files() or os.environ.get('XTRA_HOOK'))
    sc_on = bool(mkseason.worlds()) and any(pk.meta.get('id', '').startswith('world-2026-27-') for pk in mkseason.packs())
    if sc_on:                                    # 4.0.5 national supercups: the cups' winners / finalists (supercup.py)
        import supercup
        engine.save_item('SC', supercup.SC_SIZE)   # 4.3 slot-4 item 2 (MC 28/11): any world - a 1996-97 career's UEFA Super Cup (SC_U) survives a load
    if xtra_on:
        engine.save_item('XS', xtra.XS_SIZE, world_only=True)    # 4.0.2 the XTRA players bought from other clubs (xtra.py)
        engine.save_item('XL', xleft.XL_SIZE, world_only=True)   # 4.0.6 the XTRA players who left their club, XS's overflow (xleft.py)
        if worlds:
            import bteam
            engine.save_item('BU', bteam.BU_SIZE, world_only=True)   # 4.0.6 the B-team call-ups (bteam.py)
        engine.save_item('CR', 1, world_only=True)               # 4.0.6 the CPU replacements switch (cpurefill.py: 0 = invented)
        engine.save_item('TR', 1)                                # 4.2.x trial players (trial.py: bits 0-3 role, bit 4 QUALITA'+ off)
        engine.save_item('T3', 1)                                # 4.2.y PRIMAVERA (t3.c T3_ITEM: the last signing's period code)
        engine.after_load('tr_load')
        engine.after_new('tr_new')
    engine.save_item('CC', 4)                    # 4.0.6 the OPTIONS rows 'CPU red cards', 'CPU injuries' (cpucards.py: 0 = ON;
    engine.after_load('cc_load')                 # the session's value kept by a load / a new career)
    engine.after_new('cc_new')
    engine.save_item('GI', 2)                    # 4.0.6 the OPTIONS row 'goalkeeper injuries' (gkinj.py: 0 = ON; the session's
    engine.after_load('gk_load')                 # value kept by a load / a new career)
    engine.after_new('gk_new')
    import difficulty
    if difficulty.knobs():                       # 42-diff: the OPTIONS row DIFFICULTY (difficulty.py: DF_W's low byte, 0 =
        engine.save_item('DF', 1)                # NORMAL; a save without it loads NORMAL; the session's level kept by a
        engine.after_load('df_load')             # load / a new career as cpucards)
        engine.after_new('df_new')
        import takers                            # 4.2 takers (MC 15/11 option 1): the career club's lists, 9 x {file index + 1,
        engine.save_item('TK', takers.TK_SV_SIZE)   # name hash}; an old save / a stale pick = the original taker
        engine.before_save('tk_save')            # (tk_load: from setpieces' sp_load_j, TKUI_AT + 0)
    import gameplay                              # 4.2 GAMEPLAY (Davide 15/11): the mask's state, 5 B (gameplay.py: GM_W + the parked
    if gameplay.on():                            # CPU cards / injuries / keeper injuries while ORIGINALE)
        engine.save_item('GM', gameplay.GM_SIZE)
        engine.after_load('gm_load')
        engine.after_new('gm_new')
    import swe
    import sreg                                  # 4.2 N7: SWC1 + the club registry's section 'IT' (0 dormant: no
    swe.SWC1_SIZE = swe.SWC1_BASE + sreg.section_bytes()   # registry shape, 32 B as before; the trailer's room sums it)
    engine.save_item('SWC1', swe.SWC1_SIZE, grow=True)   # engine P: the engine's state (swe.c SWC1: a versioned header,
    engine.before_save('swe_st_save')            # then sections; older, shorter versions load - grow)
    engine.after_load('swe_st_load')
    if swe.SWC1_SIZE > swe.SWC1_BASE:            # (MC 13/11: a registry shape - swe.c SWC1_BSS - writes the new
        engine.after_new('swe_st_new')           # career's world byte at once; dormant: not registered, same bytes)
    if os.environ.get('EN_RETIRE_PROBE'):        # (test builds only: a load-only item, hosttest test_swc1)
        engine.retire_item('RPRB', 4)
    import finance
    engine.save_item('FF', finance.FF_SIZE)      # 4.0.6 financial fair play (ffp.py: finance's FF_ST; a save without it:
    engine.after_new('ff_new')                   # the rule OFF, a new career: ON)
    bigtables.ON[0] = bigtables.needed()         # a world numbering its clubs 2000+ (World 5.0; 4.0's world 0)
    bigtables.MOVED.clear()
    pg_tabs = mkseason.parallel_tables() + engine.parallel_tables()   # parallel groups (worlds' packs; world 0: engine)
    rs_tabs = mkseason.reserve_tables() + engine.reserve_tables()     # reserves below the lowest level (gplay.c)
    if rs_tabs:                                        # their queues (RS_STATE) in the .CAR engine block: cleared on
        import gplay as gp_mod                         # a new career or an old save (init 0: seeded from the pool)
        engine.save_item('RS', gp_mod.RS_SIZE, world_only=not engine.reserve_tables())
    ri_tabs = mkseason.off_pools()              # off-file pools: identity swaps (gplay.c ri_season, ripool.py)
    if ri_tabs:                                        # their identity map + queue (RI_STATE) in the engine block
        import ripool
        engine.save_item('RI', ripool.RI_SIZE, world_only=True)
    lr_tabs = mkseason.lrank_tables() if mkseason.worlds() else []   # 4.2 S1.3: tie-breaker lists (lrank.py)
    import gplay as gp_mod
    gp_mod.GP_PAGES = gp_mod.GP_PAGES0 + 1       # (4.2 S1.3: the play-off matches' specs and uefa_fin: gplay's pages
                                                # were full; the gplay -> obj4 move at the 4.2 rebase frees it)
    dp_tabs = mkseason.dplay_tables() if mkseason.worlds() else []   # Italian play-offs (dplay.py)
    lpb += 2 * bool(dp_tabs)                           # (+2: their code pages, before the extra one)
    gp_tabs = (mkseason.gplay_tables() if mkseason.worlds() else []) + engine.gplay_tables()   # knockout play-offs
    if gp_tabs and mkseason.worlds():                  # the played ones' state (GP_ST) in the .CAR engine block, its
        import gplay as gp_mod                         # contest pointers back after a load (gp_sync)
        engine.save_item('GP', gp_mod.GP_ST_SIZE, world_only=not engine.gplay_tables())
        engine.save_item('WN', gp_mod.WN_SIZE)         # 4.0.1 the WINNERS page's last season (WN_ST, gp_season)
        engine.save_item('F1', gp_mod.F1_SIZE, world_only=True)   # 4.0.5 the FASE 1 page's phase-1 table (F1_ST)
        engine.save_item('CF', gp_mod.CF_SIZE)         # 4.0.1 cupsf: the clubs' last-season places (CF_ST, cf_cap_c)
        if gp_mod.cf_twins():                          # 4.2 rc4 cf_italy: a second league file's places (CB_ST; S7 Italy
            engine.save_item('CB', gp_mod.CB_SIZE)     # 102 / 144) - only with a two-file league (MC 22/11: conditional)
        engine.save_item('CN', gp_mod.CN_SIZE, world_only=True)   # 4.0.5 the career club's last-season division name
        if mkseason.second_table()[0]:
            engine.save_item('BQ', gp_mod.BQ_SIZE, world_only=True)   # 4.0.6 may each B team go up (SEC_BQ, zones)
        engine.after_load('gp_sync')
        if __import__('frnd').on():                # rc2 (MC 21/11): the friendlies' FR_ST (in SC_ST, world-only) also as
            engine.save_item('FS', 12)                 # 'FS' in every world - a 1996-97 career reloaded in its preseason
            engine.save_item('FG', __import__('frnd').FG_SIZE)                  # 4.3 (Convergence, Enzo 25/11; MC 26/11 4 B): the friendlies' scores (frstep.c FR_FG)
            engine.before_save('fr_presave')           # played the installed friendly natively (frstep.c FR_SV)
            engine.after_load('fr_postload')
        gp_mod.GS_ON[0] = False
        if any(t[2] in gp_mod.T2_SPECS for t in gp_tabs):   # (a group contest played: the early tables beyond 2)
            engine.save_item('GS', gp_mod.GS_SIZE, world_only=not engine.gplay_tables())
            gp_mod.GS_ON[0] = True
        if mkseason.cupd_tables():                     # (the Coppa Italia Serie D's state)
            engine.save_item('CD', gp_mod.CD_SIZE, world_only=True)
    gp_on = bool((gp_tabs or pg_tabs or rs_tabs or ri_tabs) and mkseason.worlds())         # (gplay.c also holds the parallel groups' fix)
    import gplay as gp_mod
    lpb += gp_mod.GP_PAGES * gp_on                     # (its pages, after dplay's: C + glue + specs)
    xtra_pg = bool((xtra_on or pg_tabs or rs_tabs or ri_tabs or bigtables.ON[0]) and mkseason.worlds())   # (+1: an extra code page in a build with worlds,
    xpg = (2 + bool(xtra_on)) * xtra_pg               # (2 pages: xtra + pgroups + bigtables filled one in the full
    lpb += xpg                                         # world 2026-27; whose world cave is full)
    ri_pg = 2 * bool(ri_tabs and mkseason.worlds())    # (+2: the off-file pools' code + table, up to 8 files)
    lpb += ri_pg
    cos_pg = 1                                         # (+1, the top one: purple + blond + menunum + avgprice + the
    lpb += cos_pg                                      # FORMAT page: every build; without worlds too, e.g. PROTO36)
    cdp = mkseason.career_data_pages() - 2 if worlds else 0   # a big world: a 3rd career data page and a 2nd
    h2 = HIST2_PAGE * min(1 + cdp, 2)                          # historic page (its cups' fixed draws; 4.0.5: at most 2 -
                                                               # the World 2026-27's extra career data pages had made it 4,
                                                               # 1 used: obj1 back to 237 pages, SWOS++'s limit, CONVENTIONS 22)
    cp = cave_pages()                                          # career world code: 2 pages, 3 with several worlds
    sp_tabs = (mkseason.splits() if worlds else []) + engine.split_tables()   # mid-season splits (worlds; world 0)
    sp_pg = split.pages(sp_tabs) if worlds else 0      # (own pages after all the others)
    if sp_tabs:                                        # 4.0.1: split's head-to-head / 'keep' block left the DIY (the
        engine.save_item('SH', split.SH_SIZE, world_only=not engine.split_tables())   # weeks reach 104 days): the
        engine.after_process('sp_migrate')             # career league's in 'SH'; a 4.0 save's state moved at the load
    if mkseason.league_phase_worlds():
        engine.after_process('uc_chk')                 # 4.1: a damaged UEFA coefficient block re-seeded at the load
    ss_on = any(st.get('table') is not None for *_, sp in sp_tabs for st in sp.get('stages') or [])
    import gplay                                       # (also imported below: the banks need it here)
    if ss_on:                                          # stage tables (GP_SS, gplay.c gp_stage: Argentina's Apertura /
        w0_ss = any(st.get('table') is not None for *_, sp in engine.split_tables() for st in sp.get('stages') or [])
        engine.save_item('SS', gplay.SS_ITEM, world_only=not w0_ss)   # Clausura / annual, the MLS season) in the .CAR
        gplay.SS_BANKS[:] = gplay.ss_banks(sp_tabs)    # 4.0.1: the other leagues' banks, item 'SS2' (4.0 saves: absent,
        if gplay.SS_BANKS[0] > 1:                      # zeroed at load; 'SS' = bank 0 as in 4.0)
            engine.save_item('SS2', gplay.SS_ITEM, world_only=not w0_ss)   # (one bank: the career league's; the others
                                                                            # are transient)
    else:
        gplay.SS_BANKS[:] = [1, None]
    pr_on = any(t and any(po.get('kind') == 'promedio' for po in pk.league.get('ko_playoffs') or [])
                for pk in mkseason.packs() if pk.world is not None and pk.league for t in [True])
    if pr_on:                                          # Argentina's promedio history (gplay.c PR_STATE)
        engine.save_item('PR', 4 + 48 * 8, world_only=True)
    sc_pg = int(bool(statecup.ENTRIES))                # state championships (statecup.py): one page after split's
    sc_pg += statespec.SIM_PAGES * int(any(e['world'] and e['states'] for e in statecup.ENTRIES))   # (statesim.c)
    import conti                                       # the other confederations' cups (conti.c): own pages after
    ct_pg = conti.PAGES * int(bool(mkseason.league_phase_worlds() and conti.enabled()))   # statecup's, a save item
    if ct_pg:
        engine.save_item('CT', conti.ST_SIZE, world_only=True)
        engine.save_item('CE', conti.ED_SIZE, world_only=True)          # (phase B: the edition being played, conti.c CT_ED)
        engine.after_new('ct_new')                                      # (4.0.6 B2: season 1's edition, conti.ct_new)
        engine.after_load('ct_load')                                    # (B2 M3: an older season-1 save: built at load)
        import uesum                                                    # 4.1 S2b: RIEPILOGO's earlier knockout stages
        engine.save_item('US', uesum.REC_SIZE, world_only=True)         # (uesum.c US_REC; a save without it: zeroed)
        import uprize                                                   # 4.1 RC3: the UEFA prizes paid (uprize.c UP;
        engine.save_item('UP', uprize.UP_SIZE, world_only=True)         # a save without it: zeroed = an older save,
        engine.after_new('up_new')                                      # what is reached counts as paid)
    import lrank
    import swe
    swe.OBJ4_PAGES = max(swe.OBJ4_BASE, lrank.TAB_AT // 0x1000 + 1) \
        if lr_tabs or ct_pg else swe.OBJ4_BASE  # (4.2 AFC mode: + LR_TAB's own page, the 11th - MC 11/11 option b;
                                                # P7: conti linked = lrank's band too, even with no tie-breaker list)
    import swreg
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.BOX_END + 0xFFF) // 0x1000)   # 4.2 shirtbox: se_unsh at the 13th page's top
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.SLOW_END + 0xFFF) // 0x1000)   # 4.2 slow (MC 12/11, 23bis exception): page 13
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.KITS_END + 0xFFF) // 0x1000)   # 4.2 kits (MC 12/11): page 16 + KEEPKIT's 17th
    if os.environ.get('DIFF_TC') and os.environ.get('DIFF_TRACE'):    # (DIFF_TC test builds: the counters' page)
        import difficulty as _df
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.DIFF_TC_END // 0x1000))   # (swreg data, MC 17/11)
    swe.SWEFILE = True                                 # (4.2 KEEPKIT.DAT, kits.py: the engine's file layer, page 18)
    if xtra_on:                                        # 4.2.y T3 PRIMAVERA (MC 12/11, 23bis): its own page, the 14th
                                                       # (the pages between stay zero)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.T3_END + 0xFFF) // 0x1000)
    import difficulty
    if difficulty.on():                                # 42-diff: difficulty's 2 KB on page 15 (MC 12/11)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.DIFF_END + 0xFFF) // 0x1000)
    if difficulty.knobs():                             # 4.2 DIFF2 (MC 14/11): the OPTIONS rows' overflow band
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.DIFF2_END + 0xFFF) // 0x1000)
    import setpieces
    if setpieces.on():                                 # 4.2 set pieces (MC 14/11): the SETPIECE band, page 0x16 (no new page)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.SETPIECE_END + 0xFFF) // 0x1000, (swreg.SPX_END + 0xFFF) // 0x1000)
    import trhead
    if trhead.on():                                    # 4.2 POSITION TRAITS (1)-(3): the TRHD band (TRHD_RUOLI until GP_RUOLI)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.TRHD_END // 0x1000))
    import gkengine
    if gkengine.on():                                  # 4.3 keeper skills (GKSK=1): the GKSK band in the 4.3 spare
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.GKSK_END // 0x1000))
    import gameplay
    if gameplay.on() and gameplay.roles():             # 4.3 GAMEPLAY page 2 + the pages' strings: the GPX band (MC 26/11)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.GPX_END // 0x1000))
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.BENCHX_END // 0x1000))   # 4.3 (Panchina 1/12, g47 red: test_difftrace_*): benchx links its BENCHX band
    #   (obj4+0x34B00..0x35000, bx_info / bx_frcar / FR_TAB) in EVERY build; a test build with the 4.3 release switches cleared ended obj4 before it (p.get TypeError)
    import styles
    if styles.on():                                    # 4.3 CPU playing styles (STYLE=1): the STYLE band (MC 23/11)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.STYLE_END // 0x1000))
    import spmeter
    if spmeter.on():                                   # 4.2 set pieces M3: the corner meter, test builds only (SP_METER)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.SP_METER_END // 0x1000))   # (swreg data, MC 17/11; ceiling: STYLE 23/11)
    import stars                                       # 4.3 custom-team STARS editor (MC 19/11): obj4 STARS band, STARS=1 only
    if stars.on():
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.STARS_END // 0x1000))
    import dbedx                                       # 4.3 DATABASE editor's db_ovl (DBEDIT=1 only): obj4 DBED band
    if dbedx.on():
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.DBED_END // 0x1000))
        engine.save_item('DB', dbedx.DB_ITEM)          # (step 3b: n + FNV of the career's <save>.DBE; paid by SEL_ROOM,
        engine.after_new('db_new')                     #  bigtables.room_items; the addresses bound by dbedx.patch,
        engine.before_save('db_save')                  #  trailer.late)
        engine.after_load('db_load')
    import dbsc                                        # 4.3 DB editor SCREEN (DBSC=1 only, implies DBEDIT=1): obj4 DBSC band
    dbsc.require()                                     # (MC 24/11: and STARS=1)
    if dbsc.on():
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.DBSC_END // 0x1000))
    import s7swap
    if s7swap.on():                                    # 4.2 S7: s7_load reads the two league files (the file layer)
        swe.SWEFILE = True
    import s6sea
    if s6sea.on():                                     # 4.2 S6 (MC 16/11): world seasons' band after TKUI (0x1E pages)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, s6sea.page_end() // 0x1000)
    import frnd
    if frnd.on():                                      # 4.2 friendlies (frnd.py): FRSS.DAT through the file layer, the
        swe.SWEFILE = True                             # FRND band's pages
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.FRND_END + 0xFFF) // 0x1000)
    import kc50                                        # 4.3 KC50 kit colours K2 (KC50=1): obj4 KC50 band, the file layer,
    kc50.prepare()                                     # save item 'KC' (SEL_ROOM: bigtables.room_items), save / load hooks
    import mkthook                                     # 4.3 the CPU market's hooks (MC 13/11): page 20, needs the file layer
    mkthook.prepare()
    if os.environ.get('ENGINE_LATE_RED'):              # (MC 30/11 red twin of the LATE assert: an after_season name nobody
        assert __import__('modver').is_test(), 'ENGINE_LATE_RED: test builds only'   # binds -> sacups leaves its dword late)
        engine.after_season('late_red')
    if mkthook.on():
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, mkthook.page_end() // 0x1000)
    import swefile
    if swefile.on():                                   # 4.2 file layer (MC 12/11): page 18, only when linked
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, swefile.page_end() // 0x1000)
    if s7swap.on():                                    # 4.2 S7 swap builder + the registry library (MC 13/11): pages 18-19,
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, s7swap.page_end() // 0x1000)   # only with a registry shape
    import cdkn
    if cdkn.on():                                      # 4.2 S2 knockouts (MC 14/11): the CDKN band's pages, CD_KN builds only
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, cdkn.page_end() // 0x1000)
    import fpad
    if fpad.on():                                      # 4.2 fixture port P2 (fpad.py, test builds until a producer): its
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.FPORT_END + 0xFFF) // 0x1000)   # band; explicit init (MC 14/11):
        engine.after_new('fp_new')                     # a new career and a load arm it, the next calendar step inits
        engine.after_process('fp_load')
        engine.save_item('FP', fpad.SAVE_SIZE, world_only=True)   # P5 (MC option A): the port's queue + the tie in
        engine.before_save('fp_save')                  # progress with the career (fpsave.c fp_save / fpad.c fresh's load)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.FPORT2_END + 0xFFF) // 0x1000)   # (P5: fpsave.c's band, MC 15/11)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.FPML_END + 0xFFF) // 0x1000)     # (fpml.c: the mini-league producer)
    OBJ1MV_ON[0] = bool(mkseason.worlds())             # 4.2 OBJ1MV (MC 13/11): every build with worlds (shirtedit +
    if OBJ1MV_ON[0]:                                   # instcheck; the SEASON WINNERS page when fmtpage has it)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.OBJ1MV_END + 0xFFF) // 0x1000)   # (its band's pages, out of obj1)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.SESTRIP_END + 0xFFF) // 0x1000)   # (4.2 B1: shirtedit's strip band, MC 15/11)
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.PRACTICE_END // 0x1000))   # 4.2 set-piece practice (MC 14/11: the last band)
    import dplay as _dps
    if _dps.s3_b_mask() or _dps.s3_c_mask():                 # 4.2 S3 step 2: cuprule.c's band (S3 builds only)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, (swreg.S3C_END + 0xFFF) // 0x1000)
    if gplay.gplx_on():                                # 4.2 GPLX (MC 15/11): gplx.c's band (builds with worlds)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.GPLX_END // 0x1000))
    R17_ON[0] = bool(mkseason.worlds())                  # 4.2 row-17 hint (r17.py, MC 15/11: a release band): only with career worlds
    if R17_ON[0]:                                        # (long benches: the lists have more than 16 places)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.R17_END // 0x1000))
    if setpieces.on():                                 # 4.2 takers UI (Shaved 15/11, 42-tkui): the TKUI band
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.TKUI_END // 0x1000))
    import frchoose                                    # 4.2 friendlies chooser (FRCH band, MC 16/11)
    if frchoose.on():
        fr_end = swreg.FRCH_END if __import__('frnd').on() else frchoose.band(True)[1]   # (swreg data, MC 17/11)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-fr_end // 0x1000))
    import trrb
    if trrb.on():                                      # 4.2 position traits (4) (MC 16/11): the TRRB band (ceiling page 0x1F)
        swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, trrb.page_end() // 0x1000)
    import tcache                                      # 4.2 team cache bound (MC 16/11): its code in obj3's chain (option A);
    tcache.register()                                  # here: the load's count check (after_process), the refs reset
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.COS4_END // 0x1000))   # 4.3 COS4 (zones.py's code, MC 22/11): every build
    swe.OBJ4_PAGES = sreg.obj4_pages(swe.OBJ4_PAGES)   # (4.2 N7 / 42-s7import: + the old-save import's band, SREG2)
    if lr_tabs:                                        # (the career league's head-to-head block)
        engine.save_item('LR', lrank.LR_SIZE, world_only=True)
        import swreg                                   # 4.2: a groups stage's state (engine ST, sr_stled.c; A1's room)
        engine.save_item('ST', swreg.ST_SIZE, world_only=True)
    import controls                                    # 4.0.2: the CONTROLS page (controls.py): code + its data pages, the
    ctl_pg = 1 + controls.DATA_PAGES                   # last pages (obj1: obj2's page count stays 4.0's, see controls.patch)
    import namespr                                     # 4.0.5: 14-character match names (namespr.py), after them
    ctl_pg += namespr.PAGES
    for _ in range((6 + cp + 2 + cdp + h2 // HIST2_PAGE - 1 if worlds else 6) + lpb + sp_pg + sc_pg + ct_pg + ctl_pg):  # (+1: the UEFA league phase's page, lp36)
        data = add_object_page(data, 1)
    mkseason.CAREER_CAVE[0] = CAREER_CAVE if worlds else None
    mkseason.CAREER_DATA[0] = CAREER_DATA + 0x1000 * (cp - 2) if worlds else None
    bigw = worlds and any(careerworld.big(w) for w in mkseason.world_defs())   # euro 128: obj2 tail + .CAR W1 block
    while True:                    # obj2: zero pages over the old BSS/stack tail, then one free page
        data = add_object_page(data, 2)
        le2 = LE(data)
        if (le2.obj(2).npages - 1) * le2.page_size >= le2.obj(2).vsize:
            break
    o2pages = 2 if worlds else 1   # career packs: one more obj2 page (their strings; two with several worlds)
    if worlds:
        data = add_object_page(data, 2)
    if mkseason.multi_ns():
        o2pages += 1
        data = add_object_page(data, 2)
    o2pages += 1                                     # the FORMAT page's menu and texts (fmtpage.py) and the zones'
    data = add_object_page(data, 2)                  # menu copy (zones.py): every build shape (a world-less season /
                                                     # tourney pack build too: its one page was full, classic_groups)
    nclubs = max((sum(len(pk.clubs) for pk in w) for w in mkseason.worlds().values()), default=0)
    for _ in range(max(0, -(-(nclubs - 1600) // 500))):   # a world of more than 1600 clubs (5.0, ~1850): its
        o2pages += 1                                     # strings + uefacoef's seeding table, one page per 500 more
        data = add_object_page(data, 2)
    for _ in range(-(-len(historic.draw_table()) // 0x1000) if mkseason.multi_ns() else 0):   # several worlds: draws in obj2
        o2pages += 1
        data = add_object_page(data, 2)
    if mkseason.league_phase_cups() or mkseason.league_phase_worlds():   # UEFA league phase: the draw's buffers
        o2pages += 2
        data = add_object_page(data, 2)
        data = add_object_page(data, 2)
    if mkseason.league_phase_worlds():          # simulated results' score table (simdraw.py, 3 KB)
        o2pages += 1
        data = add_object_page(data, 2)
    if mkseason.league_phase_worlds():          # 4.0's World 2026-27 adds: state fixture calendars (lp36 fx_patch),
        o2pages += 2                            # play-off round names / title specs' strings (gplay), the MLS (area
        data = add_object_page(data, 2)         # full with TM_MLS_EXACT or TM_TITLE)
        data = add_object_page(data, 2)
    if statespec.TEST or statespec.TEST2:       # STATESPEC_TEST builds (harness): the test state + zones' menu copy
        o2pages += 1                            # (world 0's area was full)
        data = add_object_page(data, 2)
    if bigtables.ON[0]:                         # the two tables of LIMIT global numbers (bigtables.retarget)
        o2pages += 2
        data = add_object_page(data, 2)
        data = add_object_page(data, 2)
    data = add_object(data)                          # obj3 after obj2 (obj1 <= 237 for SWOS++,
    for _ in range(OBJ3_PAGES):                      # obj2 = 213 for old saves: CONVENTIONS 20 / 22 / 23), benchx's
        data = add_object_page(data, 3)              # pages first
    assert LE(data).obj(3).npages * 0x1000 <= OBJ3_ARENA
    import swe                                       # (engine step O: obj4 after obj3, the engine's alone,
    data = add_object(data)                          # CONVENTIONS 23bis; linked by swe.patch below)
    for _ in range(swe.OBJ4_PAGES):
        data = add_object_page(data, 4)
    open(grown, 'wb').write(data)
    p = LEPatch(grown)
    os.remove(grown)
    o2 = p.le.obj(2)
    obj2_free = (o2.npages - o2pages) * p.le.page_size  # the free pages: above the stack top (ESP = old vsize)
    import obj2tail                        # 5.0 NT piece 2 (MC 15/11): the tail's first bytes are named claims (bigtables' NT tables),
    obj2tail.reset()                       # the BSS chain starts after them; no claim (every 4.x build) = no shift
    tail0 = obj2_free + o2pages * p.le.page_size
    nt_pre = obj2tail.plan(bigtables.tail_sizes())
    careerworld.BSS[0] = tail0 + nt_pre if bigw else None
    assert o2.vsize <= obj2_free and p.le.esp_obj == 2 and p.le.esp <= obj2_free
    if bigw:
        careerworld.big_team_buffer(p)     # world 2025-26: countries above 93 clubs (Italy A + B + C)
    import glob as _glob                   # (any team file above the game's 64000 B, e.g. 4.0's Italy of 146 clubs:
    tsz = max((os.path.getsize(f) for f in _glob.glob(os.path.join(os.path.dirname(dst), 'DATA', 'TEAM.*'))), default=0)
    assert tsz <= 64000 or bigw and tsz <= careerworld.TFB_SIZE - 14, \
        f'a team file of {tsz} B: above 64000 needs the big team buffer (a big world in the build), at most ' \
        f'{careerworld.TFB_SIZE - 14}'          # the big team buffer, which a big world in the build brings)
    kitcolors.patch(p)             # automatic home/away kit choice (DaniSwos's analysis)
    import homefirst
    homefirst.patch(p)             # 4.0.5: the career fixture list home team first (Davide)
    cfg = LANGS[lang]
    sacups.NAMES[sacups.INT_ID] = cfg['int']
    d2 = p.le.obj_bytes(2)
    lo = d2.find(LEAGUES_OLD)
    pool = StrPool(p, lang, d2.find(b'SERIE A\0') - struct.unpack_from('<I', d2, lo + 26)[0])
    names = {'LIB': sacups.NAMES[sacups.LIB_ID], 'SUP': sacups.NAMES[sacups.SUP_ID], 'CON': sacups.NAMES[sacups.CON_ID],
             'C1': b'SERIE C1', 'C2': b'SERIE C2', 'INT': cfg['int']}
    for k in cfg.get('reuse', ()):  # names the exe already has: point at them, write nothing
        pool.reuse(names[k])
    for k in cfg['order']:          # packs the free slots
        pool.add(names[k])
    remap_italian_cup_teams(p, remap)
    cave = patch_italy(p, pool)
    assert cave <= SA_CAVE
    area = countries.Obj2Area(p, obj2_free, obj2_free + o2pages * p.le.page_size)
    if bigtables.ON[0]:
        assert bigw, 'a world numbering clubs 2000+ is a big world (careerworld.big)'
        bigtables.retarget(p, area, tail0)             # before every user of someLeaguesTable / leaguesTableCopy
    menutab.patch(p, area)                      # 4.0: the team-choice list of > 10 competitions (Italy 2026-27: 14)
    world, caf = cafcups.structs(p, area, WORLD_CAVE)
    world = countries.patch(p, lang, area, world, cafcups.continents(caf))
    fin_end, fin_pre = finals97.code(p, FIN_CAVE)  # 2.1: NSL/NSSL finals (lib_pre calls fin_pre)
    fin_end = finals97.rec_guard(p, fin_end)      # 2.5: season record of a club not in its cup (Perth Glory)
    fin_end = finals97.cal_rounds(p, fin_end)     # 2.5: NSL/NSSL play-offs: semi-finals AND final get dates
    world, lib_pre = lib97.patch(p, world, fin_pre)  # Libertadores 1997: bye, real calendar (hist_draw calls lib_pre)
    world, pack_leagues = mkseason.patch(p, lang, area, world)   # season packs (2.6: DDR 1988-89), CLASSIC SEASONS
    hist2 = OBJ1_NEW_VSIZE + (0x1000 * (cp + 2 + cdp) if worlds else 0)
    lp = None
    if mkseason.league_phase_cups() or mkseason.league_phase_worlds() or lp36.FIXTURES:   # UEFA league phase (lp36), fixture contests
        import lp36
        lp_end, lp_chk, lp_draw = lp36.patch(p, hist2 + h2, mkseason.league_phase_cups(), area, lang,
                                             mkseason.league_phase_worlds())
        assert lp_end <= hist2 + h2 + 0x1000, hex(lp_end)
        lp = (lp_chk, lp_draw)
    world = historic.patch(p, lang, area, world, lib_pre, pack_leagues, cave2=hist2, lp=lp, cave2_size=h2)
    nz_end = nz97.shootout(p, NZ_CAVE)            # 2.1: NSSL shoot-out after every draw, +1 point to its winner
    arg_end = arg97.patch(p, area, sacups.STR_BASE, ARG_CAVE, nz97.SITE_B, os.path.join(ROOT, 'orig/DATA'))   # 2.1: Apertura / Clausura
    info = cafcups.career_info(caf)
    if mkseason.league_phase_worlds():          # UEFA qualifying ties of the career club (uefaq): 3 contests in the
        import uefaq                            # slot-3 chain (D7 / E092F after the CAF / CONCACAF ones)
        q = uefaq.structs(p, area, lang, hist2 + h2 + 0x2000 + uefaq.STRUCTS_AT)
        uefaq.D7_BASE[0] = 6 + len(info['structs'])     # (sacups: D7 / E092F = 6 + index in the chain)
        info['structs'] += q
        info['kinds'] += [0, 1, 2]
    if ct_pg:                                   # the other confederations' contests: after uefaq's in the slot-3 chain
        ct_at = hist2 + h2 + 0x1000 * (lpb + sp_pg + sc_pg)
        ct_code, cq, ck = conti.structs(p, area, lang, ct_at)
        conti.D7_BASE[0] = 6 + len(info['structs'])     # (sacups: D7 / E092F = 6 + index in the chain)
        info['conti_from'] = len(info['structs'])
        info['structs'] += cq
        info['kinds'] += ck
    info['new_career_ptr'] = world              # dword filled below: sacups is assembled before the trailer code
    info['ic_worlds'] = conti.ic_worlds() if ct_pg else set()   # 4.2: the worlds whose Intercontinental conti plays
    world += 4
    cave = sacups.patch(p, pool, SA_CAVE, info)
    arg97.late(p)                               # 2.1: Argentina aggregate table before sacups' qualifiers
    short_names(p, area, lang)
    nsl97.patch(p, area, sacups.STR_BASE)       # 2.1: Australia 1996-97 (14-club NSL), team bases moved
    nz97.patch(p, area, sacups.STR_BASE)        # 2.1: New Zealand 1996-97 (NSSL + 3 regions)
    nsl97.cup(p, area, sacups.STR_BASE)         # 2.1: NSL Cup 1996-97, real clubs and bracket
    mls97.patch(p)                              # 2.1: MLS 1997, 4 games per pair
    if FINALS:                                  # 2.5: option B (native 4-club play-off); slot4_type is NOT needed
        finals97.structs(p, area, sacups.STR_BASE)
    world, new_career = trailer.patch(p, world, sacups.SAVE_ITEMS[0] + [(base, 32) for base, _ in info['q']]
                                      + arg97.ARG_ITEMS, tails=bigw)
    if worlds:
        end = careerworld.late(p, careerworld.LABELS['end'], nasmcave)
        if bigw:
            end = careerworld.patch_tails(p, end, nasmcave)
        import globnum
        import guests
        end = worldpool.patch(p, end, nasmcave, [(w['n'], w['pool'][0]) for w in mkseason.world_defs() if w['pool']],
                              guests.alloc().get(guests.POOL),   # (4.0 hotfix: the pool clubs' team file 190)
                              globnum.exe_split())               # (S7-G: a league over two files, else None)
        end = benchnum.patch(p, end, nasmcave, [w['n'] for w in mkseason.world_defs() if w['squad_numbers']])
        import shirtedit                          # 4.0.2: editable shirt numbers on the team screen (pins the team
        import instcheck                          # through benchnum's hooks); 4.0.1 instcheck: a world's missing files
        assert OBJ1MV_ON[0], 'OBJ1MV: worlds without the band (patch.py OBJ1MV_ON)'   # -> a message, not DOS. 4.2
        cc = shirtedit.patch(p, swreg.OBJ1MV_CC, obj=4, lang=lang)                   # (MC 13/11): both in obj4's OBJ1MV band
        cc = instcheck.place(p, cc, lang, obj=4)                          # (the career cave overflowed with S7)
        print(f'exe: OBJ1MV career-cave modules obj4+{swreg.OBJ1MV_CC:#x}..{cc:#x} ({swreg.OBJ1MV_END - cc} B left to {swreg.OBJ1MV_END:#x})')
        assert swreg.OBJ1MV_END - cc >= 256, ('OBJ1MV: under 256 B left (MC 15/11 floor)', swreg.OBJ1MV_END - cc)
        import fillfix
        end = fillfix.patch(p, end, nasmcave)     # 4.0.5: the menu texture reloaded after a job-offer letter
        assert end <= CAREER_CAVE + mkseason.CAREER_CAVE_SIZE, hex(end)
        CAREER_END[0] = end
        print(f'exe: career cave end {end:#x} (limit {CAREER_CAVE + mkseason.CAREER_CAVE_SIZE:#x})')
    p.add_ptr(1, info['new_career_ptr'], 1, new_career)
    if ARG_LOAD_HOOK:
        arg_end = arg97.load_hook(p, arg_end)     # 2.1: Apertura/Clausura names after loading a career
        careerworld.ns_load(p, arg97.LOAD_CALL[0])   # several worlds: the save's namespace before the trailer
    arg_end = finals97.rec_playoff(p, arg_end)    # 2.5: the play-off winner is the champion in the record (FIN cave full)
    arg_end = careerworld.euro_draw(p, arg_end, nasmcave)   # 2.7.x: no same-country ties in rounds 1-2 of the
                                                  # European cups of a career (1996-97 CWC / UEFA, worlds)
    lib97.chain_adv(p)                           # national-cup byes before the round advance's draw (euro_draw's hook)
    arg_end = kitcolors.button(p, arg_end, lang, area, CAREER_END)   # KITS button + SELECT KITS menu (pre-match
                                                  # screen; 4.0.5 SEMPRE's code in the career cave)
    if mkseason.league_phase_worlds():          # UEFA coefficients of a league-phase world (own page after lp36's)
        import uefacoef
        import lp36
        a0 = sacups.regs(p.le.obj_bytes(1))['A0']
        s36 = lp36._sites(p)
        cs = {'tmd': careerworld.LABELS['sites']['tmd'], 'tcn': countries.tables(p)[1], 'diy': s36['DIY'],
              'diycopy': s36['DIYCOPY'], 'qual': careerworld._qual_sites(p.le.obj_bytes(1), p), 'a0': a0,
              'lp_ord': lp36.LABELS['LP_ORD'], 'area': area}
        uc_end = uefacoef.patch(p, hist2 + h2 + 0x1000, mkseason.world_defs(), cs)
        import simdraw                          # simulated results: real draws and goals (World 2026-27)
        uc_end = simdraw.patch(p, uc_end, area, careerworld.LABELS['sites']['gametype'], careerworld.LABELS['w_lpw'],
                               historic._coin_sites(p, historic._draw_call(p)[1])['rand2'])
        assert uc_end <= hist2 + h2 + 0x2000, hex(uc_end)
        LR_ROOM[:] = [uc_end, hist2 + h2 + 0x2000]   # 4.0.5: lpreal's code (the real season-1 league phases), at zones' time
        import uefaq                            # UEFA qualifying rounds (C code, tools/uefaq.c; 4 pages)
        cs['bss'] = careerworld.BSS[0]
        cs['lceu'] = mkseason.league_cup_europe_files()
        cs['sel'] = sacups.SEL_ADDR[0]
        cs.update(sacups.SITES)
        uq_end = uefaq.patch(p, hist2 + h2 + 0x2000, hist2 + h2 + 0x2000 + uefaq.STRUCTS_AT, cs)
        import rnames                           # the real round names (league phase, round of 16 ...): in uefaq's
        lp_ids = [p.get(o, a, 1)[0] for o, a in careerworld.SITES['euro']]          # pages, before its structs
        rnames.patch(p, uq_end, hist2 + h2 + 0x2000 + uefaq.STRUCTS_AT, lang, area, lp_ids, mkseason.numbered_cups())
        careerworld.BSS_SIZE = (careerworld.B_UQ + careerworld.UQ_BSS + careerworld.UQ_RECS * 684 + 0xFFF) & ~0xFFF
    if dp_tabs:                                 # Italian play-offs (C, tools/dplay.c; own 2 pages,
        import dplay                            # its .bss after the career BSS)
        dp_at = hist2 + h2 + 0x1000 * (lpb - cos_pg - 2 - gp_mod.GP_PAGES * gp_on - xpg - ri_pg)
        dplay.patch(p, dp_at, dp_at + 0x2000, dp_tabs, careerworld.BSS[0] + careerworld.BSS_SIZE, area)
        careerworld.BSS_SIZE += 0x1000
    if gp_on:                                   # knockout play-offs (C, tools/gplay.c; chained after dplay's hooks)
        import gplay                            # and the parallel groups' season-end fix (pg_season, pgroups.py)
        gp_at = hist2 + h2 + 0x1000 * (lpb - cos_pg - gplay.GP_PAGES - xpg - ri_pg)
        gl_end = gp_at + 0x1000 * (gplay.GP_PAGES - __import__('swreg').OBJ1FREE_PAGES)   # (4.2 x3all: gplay's obj1 pages = the glue's, then
        OBJ1FREE[:] = [gl_end, gp_at + 0x1000 * gplay.GP_PAGES]            #  swreg's OBJ1FREE band, free in place)
        gp_end = gplay.patch(p, gp_at, gl_end, gp_tabs, careerworld.BSS[0] + careerworld.BSS_SIZE, area, lang,
                             c_room=(3, GP3_AT, GP3_END))        # (4.2 x3all: gplay.c in obj3's GP3 band)
        LT_SPACE[:] = [(gp_end + 15) & ~15, gl_end]              # (4.0: longtable's code after gplay's)
        if rs_tabs:
            engine.ITEM_AT['RS'] = gplay.LABELS['RS_STATE']
        if ri_tabs:
            engine.ITEM_AT['RI'] = gplay.LABELS['RI_STATE']
        if ss_on:
            engine.ITEM_AT['SS'] = gplay.LABELS['GP_SS']
            if 'SS2' in engine.SAVE_ITEMS:
                o_, a_ = gplay.LABELS['GP_SS']
                engine.ITEM_AT['SS2'] = (o_, a_ + gplay.SS_ITEM)
        if pr_on:
            engine.ITEM_AT['PR'] = gplay.LABELS['PR_STATE']
        engine.ITEM_AT['GP'] = gplay.LABELS['GP_ST']    # (the played play-offs' state; its pointers after a load)
        engine.ITEM_AT['WN'] = gplay.LABELS['WN_ST']    # (the WINNERS page's last season)
        engine.ITEM_AT['F1'] = gplay.LABELS['F1_ST']    # (4.0.5: the FASE 1 page)
        engine.ITEM_AT['CF'] = gplay.LABELS['CF_ST']    # (cupsf: the clubs' last-season places)
        if 'CB' in engine.SAVE_ITEMS:
            engine.ITEM_AT['CB'] = gplay.LABELS['CB_ST']    # (rc4 cf_italy: the second file's places)
        if 'BQ' in engine.SAVE_ITEMS:
            engine.ITEM_AT['BQ'] = gplay.LABELS['SEC_BQ']
        engine.ITEM_AT['CN'] = gplay.LABELS['CN_ST']    # (4.0.5: winners.py's last-season fallback title)
        if 'GS' in engine.SAVE_ITEMS:
            engine.ITEM_AT['GS'] = gplay.LABELS['GP_GS']
        if 'CD' in engine.SAVE_ITEMS:
            engine.ITEM_AT['CD'] = gplay.LABELS['CD_ST']
        engine.CALL_AT['gp_sync'] = (1, gplay.LABELS['gp_sync'])
        pgroups.relax_file_check(p)             # (moves of several divisions: cseg_9487A's per-file sum check)
        careerworld.BSS_SIZE += gplay.GP_BSS
    if ri_tabs:                                 # the off-file pool's buffers (Italy's file as read, the pool's file)
        import ripool
        ri_bss = careerworld.BSS[0] + careerworld.BSS_SIZE
        careerworld.BSS_SIZE += (ripool.bss_need(ri_tabs) + 0xFFF) & ~0xFFF
    if ct_pg:                                   # conti.c's .bss (the other confederations' cups)
        ct_bss = careerworld.BSS[0] + careerworld.BSS_SIZE
        careerworld.BSS_SIZE += conti.BSS
    assert cave <= WORLD_CAVE, hex(cave)
    print(f'exe: caves: world end {world:#x} (limit {NZ_CAVE:#x}), arg end {arg_end:#x} (limit {OBJ1_NEW_VSIZE:#x})')
    intl_x = bool(xtra_pg and LT_SPACE)          # 4.2 OBJ1MV step 4 (MC 13/11): the intl contests list (224 B) on the
    if not intl_x:                               # extra pages after supercup, so the world cave keeps >= 512 B (obj1-room.md)
        world = cafcups.intl_list(p, caf, world)
    print(f'exe: world cave end {world:#x}: {NZ_CAVE - world} B left (to {NZ_CAVE:#x})')
    assert arg_end <= ARG_FROZEN, (f'arg cave frozen at {ARG_FROZEN:#x} (MC 13/11): new obj1 code goes to obj4 OBJ1MV '
                                   f'(swreg.OBJ1MV_AT) or a ledgered region (internal/handoff/obj1-room.md)', hex(arg_end))
    num_bss = tail0 + nt_pre + (careerworld.BSS_SIZE if bigw else 0)
    if CAREER_END[0] is not None:                # 4.0.1: with worlds, in the career cave (the world cave is full)
        CAREER_END[0] = shirtnum.patch(p, (CAREER_END[0] + 3) & ~3, num_bss)
        assert CAREER_END[0] <= CAREER_CAVE + mkseason.CAREER_CAVE_SIZE, hex(CAREER_END[0])
        print(f'exe: career cave end {CAREER_END[0]:#x} with the shirt numbers')
    else:
        world = shirtnum.patch(p, world, num_bss)    # 3.2.5: shirt numbers 17..99 over the players (built from the digits)
    weeks.patch(p)                               # 3.2.7: career weeks 128+ (mod cups outside Europe) in the job offers
    if gp_on and arg97.LABELS.get('GP_AFTER') and 'gp_after' in gplay.LABELS:   # 4.0: arg_load's call after a load
        p.put(1, arg97.LABELS['GP_AFTER'], struct.pack('<I', 0))
        p.add_ptr(1, arg97.LABELS['GP_AFTER'], 1, gplay.LABELS['gp_after'])
    cos = hist2 + h2 + 0x1000 * (lpb - 1) if cos_pg else world   # (worlds: their own page)
    cos = purple.patch(p, area, cos)            # 3.3.0: kit colour 10 = purple (palette entry 12 when no maroon; in
                                                # the cosmetics page with worlds: the world cave is full, 2026-27)
    import teamstab
    assert menunum.NEWBASE + 88 == blond.NEW3 and blond.NEW3 + 202 <= shirtnum.NEWBASE + 3072 // 4
    bald_bss = num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE + fmtpage.BSS_SIZE + teamstab.BSS_SIZE
    bl_at = hist2 + h2 + 0x1000 * (lpb + sp_pg + sc_pg + ct_pg) + 0x2200   # 4.0.3: blond's code (bald: longer; the
    ns_at0 = hist2 + h2 + 0x1000 * (lpb + sp_pg + sc_pg + ct_pg + ctl_pg - namespr.PAGES)   # (namespr's pages, below:
    art_at = namespr.layout(ns_at0)[1] + namespr.CAP * namespr.DATA                            # the shaved art in their tail)
    bl_end = blond.patch(p, area, bl_at, num_bss + shirtnum.BSS_SIZE, shirtnum.spr_index(p), bald_bss, art_at)   # cos-
                                                         # metics
    assert bl_end <= bl_at + 0xE00, hex(bl_end)          # cave is full) in controls' last data page, after its data
    cos = menunum.patch(p, cos, num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE)   # 3.3.4: menu numbers 17..99
    cos = avgprice.patch(p, cos)                 # 3.3.4: average player price >= 1 (divide error, 1984-85 Iceland)
    opsign.patch(p)                              # 4.2: the season-end opinion's ratio signed (cdq)
    subcard.patch(p)                             # 4.2 (Marco): a booked player on a carried yellow can be substituted
    dribble.patch(p)                             # 4.2 DRIBBLING test (DRIBBLE_TEST=1 only; calm-match-study.md)
    import devname                               # 4.0.2: DOS device names (CON, PRN, AUX ...) refused as save names
    devname.patch(p, lang)
    joyfix.patch(p)                              # 4.0.1: ReadSetupDat -> VerifyJoypadControls (no pad + controls != 1 = frozen menus)
    import suroom                                # 4.0.6 (MiSTer panel H1): the save-under stack 32 KB more room (the
    suroom.patch(p)                              # wide bench-menu rows overflowed it into the next area)
    import careerseed                            # (CAREER_SEED test builds only: a career's draw pinned)
    careerseed.patch(p)
    import offerforce                            # (OFFER_FORCE test builds only: every transfer offer accepted)
    offerforce.patch(p)
    import fullgfx                               # 4.0.2: full graphics always (no half mode from SETUP.DAT's speed)
    fullgfx.patch(p)
    cos = menumusic.patch(p, cos)                # 3.3.6: menu music when the main menu opens (SWOS++ options load late)
    cos = fmtpage.patch(p, cos, lang, area, num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE,
                         careerworld.SITES if worlds else None,   # FORMAT page (5.0); 4.0.1 its VINCITORI entry
                         wn=bool(worlds and LT_SPACE and xtra_pg))   # (winners.py on the extra pages)
    cos = menulevels.patch(p, cos, area, lang)   # 4.0: team choice of a league with levels of groups: level, then group
    import titlelegs                             # 4.0: the French match titles' leg words (40-character titles)
    titlelegs.patch(p, area, lang)
    import frhdr                                 # 4.1: the French team-pick header short enough for ' - <world>'
    frhdr.patch(p, lang)
    import zones                                 # 4.0: zone colours in the league tables (light blue, green, ...)
    zones.RING = None                            # (per exe: a release build patches the four languages in one run)
    xp = hist2 + h2 + 0x1000 * (lpb - cos_pg - ri_pg - xpg) if xtra_pg else None   # (the extra pages)
    xtra_at = xp                                                 # (where their code starts)
    eu_room = None                                               # 4.2: euro's own room [start, end, obj]
    lt_room = None                                               # zones' ring + bskip, longtable + mainbtn: in obj3's
    lt_obj = 1                                                   # last page with gplay (4.0.6: gplay's room for its
    if LT_SPACE:                                                 # own code), else at the extra pages' start (their
        lt_room, lt_obj = [LT3_AT, LT3_AT + 0x1000], 3           # code follows), else the cosmetics page as before
    elif xtra_pg:
        lt_room = [xp, xp + 0x1000 * xpg]
    zones.BSKIP_LAB = None
    if lt_room:
        lt_room[0] = zones.ring_patch(p, lt_room[0], lt_obj)
        if worlds:                               # 4.0.6: qualifying places skip the B teams that may not qualify
            lt_room[0] = zones.bskip_patch(p, lt_room[0], area, lt_obj)
    import swreg                                 # 4.3 (MC 22/11, 43-cos2): zones' code in obj4's COS4 band, out of obj1's full
    zn_end = zones.patch(p, swreg.COS4_AT, area, lang,   # cosmetics page (obj1 237 pages, CONVENTIONS 22), every build
                         [e if os.sep in e else os.path.join(mkseason.PACKS, e) for e in mkseason.ENABLED],
                         num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE, fmtpage.BSS_SIZE,
                         careerworld.SITES if worlds else None, obj=4)   # (the FORMAT page's buffer, shared)
    assert zn_end + swreg.COS4_FLOOR <= swreg.COS4_END, ('COS4: zones past its band floor', hex(zn_end), hex(swreg.COS4_END))
    print(f'exe: COS4 obj4+{swreg.COS4_AT:#x}..{zn_end:#x}: {swreg.COS4_END - zn_end} B left (floor {swreg.COS4_FLOOR})')
    assert zn_end <= swreg.CAVG_STUB, ('COS4: zones into cavg0\'s stub', hex(zn_end))
    assert zn_end <= swreg.HEAL_STUB, ('COS4: zones into heal\'s routine', hex(zn_end))
    import cavg0                                 # 4.3.1 (MC 6424): a sold reserve's replacement, no division by 0
    cv_end = cavg0.patch(p, swreg.CAVG_STUB, obj=4)
    assert cv_end + 16 <= swreg.CAVG_STUB_STOP, ('cavg0: no 16 B margin', hex(cv_end))
    if LR_ROOM:                                  # 4.0.5: the real UEFA league phases of a world's first season
        import lpreal
        lpreal.patch(p, LR_ROOM[0], LR_ROOM[1], area, num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE,
                     fmtpage.BSS_SIZE)
    import mainbtn
    mainbtn.SETTING[0] = None                    # (per exe: the registry's pointer to the world switch's byte)
    mainbtn.OMM[0] = None                        # (per exe: the 'Original main menu' byte)
    if lt_room:
        lt_end_ = longtable.patch(p, (lt_room[0] + 15) & ~15, area, lang, lt_obj)
        if worlds and any(pk.meta.get('id', '').startswith('world-2026-27-') for pk in mkseason.packs()):
            import mainbtn                               # 4.0: the green main-menu button (W-modes: the world switch)
            w27 = min(pk.world for pk in mkseason.packs() if pk.meta.get('id', '').startswith('world-2026-27-'))
            w84 = [pk.world for pk in mkseason.packs() if pk.meta.get('id', '').startswith('europe-1984-85-')]
            lt_end_ = mainbtn.patch(p, (lt_end_ + 15) & ~15, lang, mkseason.WMENU + w27, obj=lt_obj,
                                    wid84=mkseason.WMENU + min(w84) if w84 else None)   # (W-modes: the world switch)
            if careerworld.SITES.get('natflag'):     # 4.0.3: CAREER 2026-27's coach nationalities (careerworld nat_init)
                p.add_ptr(1, careerworld.SITES['natflag'], *mainbtn.FLAG[0])
        assert lt_end_ <= lt_room[1], (f'longtable + mainbtn: {lt_end_ - lt_room[0]} B from obj{lt_obj}+{lt_room[0]:#x}, '
                                       f'past the room end obj{lt_obj}+{lt_room[1]:#x} ({"obj3 last page: OBJ3_PAGES + 1" if LT_SPACE else "the extra pages"})')
        if LT_SPACE:                                     # (in obj3: lgreal gets gplay's whole free tail)
            LG_ROOM[:] = LT_SPACE
            eu_room = [(lt_end_ + 15) & ~15, lt_room[1], lt_obj]   # 4.2 (MC 10/11): euro on obj3's last page, after
                                                         # longtable + mainbtn (gplay's tail too small for lgreal + euro)
        elif xtra_pg:                                    # (in the extra pages: their code after it, lgreal on the
            xtra_at = (lt_end_ + 15) & ~15               # split page's tail)
            LG_ROOM[:] = [xtra_at, xtra_at]
        else:
            LG_ROOM[:] = [(lt_end_ + 15) & ~15, lt_room[1]]   # 4.0.5 lgreal's code (after split.patch: its hooks)
        print(f'exe: longtable code obj{lt_obj}+{lt_room[0]:#x}..{lt_end_:#x} (free to {lt_room[1]:#x}: {lt_room[1] - lt_end_} B left)'
              + (f'; gplay free obj1+{LT_SPACE[0]:#x}..{LT_SPACE[1]:#x}: {LT_SPACE[1] - LT_SPACE[0]} B' if LT_SPACE else ''))
    else:
        cos = longtable.patch(p, cos, area, lang)                # 4.0: tables over 24 clubs scroll (ARG / MLS 30: no drawing past the screen)
    if cos_pg:
        assert cos <= hist2 + h2 + 0x1000 * lpb, (hex(cos), "the cosmetics chain past its room", hex(hist2 + h2 + 0x1000 * lpb))
    else:
        world = cos
    if xtra_pg:                                                  # extended career squads (packs with "extra";
        xe = xtra.patch(p, xtra_at) if xtra_on else xtra_at      # XTRA_HOOK=1: test builds): DATA\XTRA.nnn players;
        if xtra_on:
            import xbrowse                                       # 4.0.2: the extras in the club browse (a 2nd page)
            xe = xbrowse.patch(p, xe, lang)                # the extra page in a build with worlds, with the
        ri = None
        if ri_tabs:                                              # the off-file pool (Eccellenza): its own page
            rp = hist2 + h2 + 0x1000 * (lpb - cos_pg - ri_pg)
            re_, ri = ripool.patch(p, rp, ri_bss, ri_tabs)
            assert re_ <= rp + 0x1000 * ri_pg, hex(re_)
        if pg_tabs or rs_tabs or ri_tabs:                        # parallel groups' / reserves' season end (pgroups.py)
            xe = pgroups.patch(p, (xe + 15) & ~15, pg_tabs, gplay.LABELS['pg_season'], rs_tabs, gplay.LABELS['rs_season'],
                               ri=ri, cd={'CD_SEASON': gplay.LABELS['cd_season'], 'CD_TAB': (1, gplay.LABELS['CD_TAB']),
                                          'CD_DT': (1, gplay.LABELS['CD_DT'])} if 'CD_DT' in gplay.LABELS else None)
            gplay.link_reserve(p, ri)                            # (the reserves: gp_sack's tables)
        if bigtables.ON[0]:                                      # the .CAR's 2000 bytes <-> the moved tables,
            xe = bigtables.hooks(p, (xe + 15) & ~15)             # numbers 2000+ (after every finder of the tables)
        if fmtpage.WN:                                           # the WINNERS page (fmtpage's VINCITORI entry): 4.2 in
            import winners                                       # obj4's OBJ1MV band (MC 13/11: the extra pages full)
            assert OBJ1MV_ON[0], 'winners: OBJ1MV band not given its obj4 pages (OBJ1MV_ON vs fmtpage wn=)'
            OBJ1MV_NEXT[0] = winners.patch(p, swreg.OBJ1MV_AT, lang, careerworld.SITES)
            print(f'exe: OBJ1MV winners obj4+{swreg.OBJ1MV_AT:#x}..{OBJ1MV_NEXT[0]:#x} ({swreg.OBJ1MV_CC - OBJ1MV_NEXT[0]} B left to OBJ1MV_CC {swreg.OBJ1MV_CC:#x})')
        w27s = [pk.world for pk in mkseason.packs() if pk.meta.get('id', '').startswith('world-2026-27-')] if worlds else []
        if w27s and not os.environ.get('QUIETEND_OFF'):  # (QUIETEND_OFF=1: a control build for the identical-results check)
            import quietend                              # 4.0.1: the other countries' competitions simulated unseen at
            xe = quietend.patch(p, (xe + 15) & ~15, min(w27s), lang)   # the season end + a progress line (World 2026-27)
        if sc_on:                                        # 4.0.5: the season end's cup winners / finalists (supercups)
            xe = supercup.patch(p, xe)
        if intl_x:                                       # 4.2 OBJ1MV step 4: the intl contests list (dd + fixups)
            xe = cafcups.intl_list(p, caf, (xe + 3) & ~3)
        assert xe <= xp + 0x1000 * xpg, hex(xe)
        print(f'exe: extra pages obj1+{xp:#x}..{xe:#x} (free to {xp + 0x1000 * xpg:#x}: {xp + 0x1000 * xpg - xe} B left)')
        if LT_SPACE:                                     # 4.2 (MC 13/11): lgreal on the extra pages' tail, after supercup
            LG_ROOM[:] = [(xe + 15) & ~15, xp + 0x1000 * xpg]   # (OBJ1MV freed them; gplay's tail stays gplay's: it grows
                                                         # with the engine work, the real S7 pack left lgreal 4 B there)
    elif xtra_on:
        world = xtra.patch(p, world)
        import xbrowse
        world = xbrowse.patch(p, world, lang)
    assert not fmtpage.WN or xtra_pg, 'VINCITORI: no extra pages'
    assert not sc_on or xtra_pg, 'supercups: no extra pages'
    assert world <= NZ_CAVE and nz_end <= FIN_CAVE and fin_end <= ARG_CAVE and arg_end <= OBJ1_NEW_VSIZE, \
        (hex(world), hex(nz_end), hex(fin_end), hex(arg_end))
    careerworld.ns_xtra(p, xtra.LABELS['XTRA_NAMEP'] if xtra_on else None)   # several worlds: XTWn.nnn names
    mkseason.ns_emit(p)                          # several worlds: the namespaces' rows, the base one static
    eu_end = None
    if sp_pg:                                    # World 2026-27: mid-season splits (split.py), after lpb's pages
        sp_at = hist2 + h2 + 0x1000 * lpb
        sp_end = split.patch(p, sp_at, nasmcave, sp_tabs)
        assert sp_end <= sp_at + 0x1000 * sp_pg, (hex(sp_at), hex(sp_end), sp_pg)
        if LG_ROOM:                              # 4.0.5: the real league calendars of a world's first season
            import lgreal
            lg_end = lgreal.patch(p, LG_ROOM[0], LG_ROOM[1], num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE,
                                  fmtpage.BSS_SIZE, num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE +
                                  fmtpage.BSS_SIZE + teamstab.BSS_SIZE + blond.BSS2_SIZE,
                                  alt=[(sp_end + 15) & ~15, sp_at + 0x1000 * sp_pg])   # (rc19: gplay's preview filled LG_ROOM)
            import euro                          # 4.1 RC3 (Enzo, Davide): money in euros in the euro worlds (World
            lg_in = LG_ROOM[0] <= lg_end <= LG_ROOM[1]   # 2026-27), its own room (4.2), else after lgreal in its room
            lg_lim = LG_ROOM[1] if lg_in else sp_at + 0x1000 * sp_pg
            eu_at = lg_end if lg_in else LG_ROOM[0]
            if 'WCUR' in careerworld.LABELS:
                if eu_room:
                    eu_end = euro.patch(p, eu_room[0], eu_room[1], (1, careerworld.LABELS['WCUR']), obj=eu_room[2])
                else:
                    eu_end = euro.patch(p, eu_at, LG_ROOM[1], (1, careerworld.LABELS['WCUR']))
            rooms = [('lgreal', 1, lg_end, lg_lim)] + ([('euro', eu_room[2] if eu_room else 1, eu_end,
                                                         eu_room[1] if eu_room else LG_ROOM[1])] if eu_end else [])
            print('exe: rooms left: ' + ', '.join(f'{n} obj{o} {lim - e} B (to {lim:#x})' for n, o, e, lim in rooms))
            for n, o, e, lim in rooms:                   # (MC 10/11: every room >= 64 B in every language x CD/GOG)
                assert lim - e >= 64, (f'{n}: {lim - e} B left in obj{o} (< 64: MC 10/11)', hex(e), hex(lim))
    if worlds:                                   # (MC 09/11: never a silent skip - a build with a euro world has the euro)
        import euro
        assert not euro.euro_worlds() or eu_end or os.environ.get('EURO_OPTIONAL'), \
            f'euro: worlds {sorted(euro.euro_worlds())} in the build but no euro patch (gplay tail / split page / WCUR missing)'
    if sc_pg:                                    # state championships in career / Season slot 1 (statecup.py)
        sc_at = hist2 + h2 + 0x1000 * (lpb + sp_pg)
        sc_end = statecup.test_contest(p, sc_at) if statecup.TEST else sc_at   # (STATECUP_TEST=1 builds)
        sc_end = statespec.test_contest(p, sc_end) if statespec.TEST or statespec.TEST2 else sc_end   # (STATESPEC_TEST=1 / 2 builds)
        sc_end = lp36.fx_patch(p, sc_end, area)    # fixture contests (cross-group round robins) on this page
        sc_end = statecup.slot_types(p, sc_end)
        statecup.cup_end_types(p)
        sc_end = statecup.patch(p, sc_end)
        sc_end = statespec.ko_patch(p, sc_end)     # careers' state knockouts + the played state's ranking ('SB', 'SR')
        assert sc_end <= sc_at + 0x1000, hex(sc_end)
        if sc_pg > 1:
            statespec.sim_patch(p, sc_at + 0x1000)  # statesim.c: every state's stage 1 + relegation at the season end
    if ct_pg:                                    # the other confederations' cups (conti.c): after statecup's pages
        conti.patch(p, ct_code, ct_at + 0x1000 * ct_pg, ct_bss, area)
    ctl_at = hist2 + h2 + 0x1000 * (lpb + sp_pg + sc_pg + ct_pg)   # 4.0.2: OPTIONS > CONTROLS (keys, device, calibration,
    ctl_end = controls.patch(p, ctl_at, lang)                     # SETUP.DAT)
    ns_at = ctl_at + 0x1000 * (ctl_pg - namespr.PAGES)            # 4.0.5: the match names' sprites (namespr.py)
    ns_end = namespr.patch(p, ns_at, lang)
    assert ns_at == ns_at0 and ns_end <= art_at, (hex(ns_end), hex(art_at))   # (namespr's CAP x DATA: the art's floor)
    blond.art_patch(p, ns_at + 0x1000 * namespr.PAGES)            # 4.0.5: the shaved art in namespr's spare tail
    namespr.long_patch(p, ns_at + 0x1000 * namespr.PAGES)         # 4.1 (Marco): whole surnames up to 14 (VAN NISTELROOY),
                                                                  # the top of that tail, after the art
    import numcol                                      # 4.0.5 (Marco): the squad lists' number column 1 px wider
    numcol.patch(p)
    import subsnum                               # 4.0.2: two-digit numbers in the in-match bench list (names +6 px)
    ctl_end = subsnum.patch(p, ctl_end)
    import tailzero                              # 4.0.2: the stub that zeroes obj2's tail at startup (written below,
    tz_at = (ctl_end + 15) & ~15                 # once the tail's size is known; the cosmetics page is full)
    ctl_end = tz_at + tailzero.SIZE
    ctl_end = blond.unch_patch(p, (ctl_end + 15) & ~15)   # 4.0.2 MALEN: the darkblond sets in half / EGA mode
    import modver                                # 4.0.5: 'MOD <version>' on the main menu (Davide, support)
    ctl_end = modver.patch(p, (ctl_end + 15) & ~15, lang, mainbtn.OMM[0])
    import scorint                               # 4.0.5: the international cups' goals column on CAPO CANNONIERI
    ctl_end = scorint.patch(p, (ctl_end + 15) & ~15, lang)   # NAZIONALE (Luigi: TOT larger than the columns)
    import goalslot                              # 4.0.5: slot-4 / domestic slot-3 goals in LEGA / COP1 / COP2, never
    ctl_end = goalslot.patch(p, (ctl_end + 15) & ~15, lang)  # in +37 (the form / trial mark)
    import bplace                                # 4.0.5 (Davide): a level tie won by the better placed says so on its
    ctl_end = bplace.patch(p, (ctl_end + 15) & ~15, lang)    # result line (PASSA %a (MIGL. PIAZZ.))
    assert ctl_end <= ctl_at + 0x1000, hex(ctl_end)        # (the code page; controls' data pages follow it)
    import benchx                                # 4.1: a bench of up to 15 (block 1: the in-match teams of 26)
    bn_end = benchx.patch(p, 0, ns_at, lang)     # (4.0.6: in obj3)
    import kittrain                              # 4.0.6 (Marco): SELECT KITS in a training game (A / B: one name),
    bn_end = kittrain.patch(p, (bn_end + 15) & ~15)   # obj3 right after benchx
    import squadnum                              # 4.0.6 (Marco): editable shirt numbers on the club's squad screen
    bn_end = squadnum.patch(p, (bn_end + 15) & ~15)   # (shirtedit's editor), obj3 after kittrain
    import golesc                                # 4.3 (Davide 21/11, row 65): the squad screen's GOL page shows ESCI, ESC leaves it
    bn_end = golesc.patch(p, (bn_end + 15) & ~15)     # obj3 after squadnum
    import mklist                                # 4.0.6 (Enzo): the market list keeps its page after an offer,
    bn_end = mklist.patch(p, (bn_end + 15) & ~15)     # obj3 after squadnum
    import oppl                                  # 4.0.6 (Davide): the opponent squad, read only, in the in-match bench
    bn_end = oppl.patch(p, (bn_end + 15) & ~15)       # menu (UP on the coach), obj3 after mk_keep
    import formwide                              # 4.0.6 (Marco, B2): the bench menu rows 14 px wider (card left of the
    bn_end = formwide.patch(p, (bn_end + 15) & ~15)   # face, the injury cross its own column), obj3 after oppl
    assert bn_end <= LT3_AT, hex(bn_end)
    import cpucards                              # 4.0.6 (Davide): the CPU's cards / injuries by the human rules, two
    cc_end = cpucards.patch(p, (bn_end + 15) & ~15, lang)    # OPTIONS rows (ON by default), in obj3 after oppl
    cpucards.force(p)                                        # (CARDS_FORCE test builds only: last-man fouls forced)
    cpucards.force_inj(p)                                    # (INJ_FORCE test builds only: every tackle injures)
    assert cc_end <= LT3_AT, hex(cc_end)
    wh_end = blond.late_patch(p, (cc_end + 15) & ~15)        # 4.0.6: white hair - blond's palette route + tables in
    assert wh_end <= LT3_AT, hex(wh_end)        # obj3 after cpucards
    import finance                               # 4.0.6 (Nicola): TV / commercial income with every match charge +
    fi_end = finance.patch(p, (wh_end + 15) & ~15, lang)     # the gate wrap fix, in obj3 after whitehair
    assert fi_end <= LT3_AT, hex(fi_end)
    import kbd2                                  # 4.0.6 CONTROLS B (Marco): player 2's own key set on one keyboard,
    kb_end = kbd2.patch(p, (fi_end + 15) & ~15, lang)        # in obj3 after finance (bteam next: (kb_end + 15) & ~15)
    assert kb_end <= LT3_AT, hex(kb_end)
    import kbfirst                               # 4.0.6 fix A (Davide 04/11): a held keyboard direction beats the stick's
    kb_end = kbfirst.patch(p, (kb_end + 15) & ~15)           # axis (menus, player 1), in obj3 after kbd2
    assert kb_end <= LT3_AT, hex(kb_end)
    import keytext                               # 4.0.6 (Marco): - . / ' ? + ( ) : , in typed names (the exe language's
    kb_end = keytext.patch(p, (kb_end + 15) & ~15, lang)     # keyboard, SHIFT layer, arrows move the cursor), obj3
    assert kb_end <= LT3_AT, hex(kb_end)                     # after kbfirst (chained onto kbd2's kb_set)
    import joyname                               # 4.2 (Gianfranco 14/11): names with the joystick only (UP / DOWN cycle
    kb_end = joyname.patch(p, (kb_end + 15) & ~15, lang)     # the letter, FIRE confirms), obj3 after keytext
    assert kb_end <= LT3_AT, hex(kb_end)
    import stoppage                              # 4.0.6 (Davide + Marco): stoppage time, the clock's "+N", 45+2 goals;
    st_end = stoppage.patch(p, (kb_end + 15) & ~15, lang,    # in obj3 after kbd2 (bteam between them when merged)
                            stoppage.career_worlds(), stoppage.pack_files())
    assert st_end <= LT3_AT, hex(st_end)
    if xtra_on:                                  # 4.0.6 (Enzo): XTRA players who left their club never come back with it,
        st_end = xleft.patch(p, (st_end + 15) & ~15)         # in obj3 after stoppage
        assert st_end <= LT3_AT, hex(st_end)
    if sc_on:                                    # 4.0.6 the UEFA Super Cup: the holders' snapshot at the season end,
        st_end = supercup.patch_usc(p, (st_end + 15) & ~15)   # obj3 after xleft
        assert st_end <= LT3_AT, hex(st_end)
    if 'X3' in gplay.LABELS:                          # 4.2 X3 (MC 16/11, CONVENTIONS 23): gplay3.c (sc_done), out of gplay's
        st_end = gplay.x3_patch(p, (st_end + 15) & ~15)      # full obj1 pages, in obj3 after usc_snap
        assert st_end <= LT3_AT, hex(st_end)
    import stadium                               # 4.0.6 (Davide 02/11): the home club's stadium name (a final: its
    st_end = stadium.patch(p, (st_end + 15) & ~15)           # venue) on the versus screen, in obj3 after usc_snap
    assert st_end <= LT3_AT, hex(st_end)
    st_end = tcache.patch(p, (st_end + 15) & ~15)            # 4.2 team cache bound (every build; before ctgame, its caller)
    assert st_end <= LT3_AT, hex(st_end)
    import ctview                                # 4.0.6 COPPE CONTINENTALI (Gianmarco): the other confederations'
    if conti.enabled() and fmtpage.WN and 'CV9_VIS' in gplay.LABELS:   # cups viewed, the obj3 chain's end (<= 0x1800)
        st_end = ctview.patch(p, (st_end + 15) & ~15, lang, 0x1000 * OBJ3_PAGES)
        assert st_end <= LT3_AT, hex(st_end)
        import ctgame                            # 4.0.6 option C: the builder after the view (its zero-fill
        st_end = ctgame.patch(p, (st_end + 15) & ~15, 0x1000 * OBJ3_PAGES, lang)   # scratch above the file pages)
        assert st_end <= LT3_AT, hex(st_end)
        cg_bss = ctgame.CG_BSS
    else:
        cg_bss = 0
    import gkinj                                 # 4.0.6 (Davide): goalkeeper injuries after a match (an OPTIONS row,
    st_end = gkinj.patch(p, (st_end + 15) & ~15, lang)       # ON by default), the obj3 chain's end
    import fpmlv                                 # 4.2 mini-leagues (the Supercoppa Serie C): the views' room in obj3's
    if fpmlv.on():                               # chain (linked after fpad.patch: lane 1's fp_ml_* are known only then)
        st_end = fpmlv.reserve(p, (st_end + 15) & ~15)
        assert st_end <= LT3_AT, hex(st_end)
    import slow                                  # 4.2 EXPERIMENTAL (Davide 12/11): MATCH SPEED 100/90/80/70 % (an OPTIONS
    if SLOW:                                     # row after gkinj's; GameLoop's @@flip_it; SPEED.CFG), obj4 page 13 -
        slow.patch(p, lang)                      # PARKED 13/11 (SLOW = False): nothing of it linked, asserted
    else:
        slow.assert_off(p)
    import namefit                               # 4.2 names-fit (Marco (b) step 2): menu names cut by pixels, obj4 page 13
    namefit.patch(p)
    import practice                              # 4.2 set-piece practice: squadMenu's sites before bteam copies it
    practice.sites(p)
    import difficulty                            # 42-diff: selectable difficulty + DRIBBLING (DIFF_TEST only for now)
    difficulty.patch(p, lang)
    import setpieces                             # 4.2 set pieces 1+2 (SP_TEST only until the OPTIONS row)
    setpieces.patch(p, lang)
    import takers                                # 4.2 set-piece takers (A)(B)(C): the TAKERS band (after setpieces' SPB)
    takers.patch(p, lang)
    import gameplay                              # 4.2 GAMEPLAY: the page + the row's handlers (after difficulty / setpieces)
    st_end = gameplay.patch(p, lang, (st_end + 15) & ~15) or st_end   # (with the RUOLI row: the page image in obj3, the chain's end)
    import trhead                                # 4.2 POSITION TRAITS (1)-(3): the TRHD band + the two header distance
    trhead.patch(p, lang)                        # compares (after setpieces: its labels and CEIL sites)
    import hdtap                                 # 4.3 HEADERS DOUBLE TAP: the HDTT band, 2 obj1 `call UpdatePlayers` + trhead's slot 0
    hdtap.patch(p, lang)                         # (after trhead: its jump table; after gameplay: GP_HDTAP)
    import unlock                                # 4.3 receiver unlock (Marco): PASSES band, sites P + F; ON = SP_OK (after setpieces)
    unlock.patch(p, lang)
    import gkengine                              # 4.3 keeper skills: the GKSK band + 4 obj1 sites (after setpieces' SPB, gameplay's GP_GKSK)
    gkengine.patch(p, lang)
    import trrb                                  # 4.2 position traits (4): RB / LB half out-of-position loss (after gameplay:
    trrb.patch(p)                                # it reads GP_RUOLI; the TRRB band, three `call` sites in obj1)
    import styles                                # 4.3 CPU playing styles phase 1: the STYLE band + KICK / bu_opp / H2 / K6 x5 (after difficulty + buildup)
    styles.patch(p, lang)
    import spmeter                               # (M3 corner meter: SP_METER test builds only, after difficulty's df_frame)
    spmeter.patch(p, lang)
    assert not difficulty.LABELS.get('df_add') or setpieces.LABELS.get('sp_add') or setpieces.LABELS.get('sp_tabg'), \
        'the OPTIONS rows need the SETPIECE band linked (MC 14/11)'
    if ct_pg:                                    # 4.0.6 B2: the season-1 edition's block (conti.c CT_S1 -> it)
        st_end = conti.s1_patch(p, (st_end + 15) & ~15)
    assert st_end <= LT3_AT, hex(st_end)
    if xtra_on and worlds:                       # 4.0.6 B-team call-ups (Davide 02/11 + 03/11): the runtime at the obj3
        import bteam                             # chain's end (after ctview / ctgame)
        bt_at = (st_end + 15) & ~15
        st_end = bteam.patch(p, bt_at, lang=lang)
        assert st_end <= LT3_AT, hex(st_end)
        if st_end - bt_at > 0x1200:
            print(f'exe: WARNING bteam {st_end - bt_at} B > 0x1200 (Regia: tell the Integratore)')
    if xtra_on:                                  # 4.0.6 (Davide 03/11): the CPU replacements switch (ACQUISTA GIOCATORE, World
        import cpurefill                         # 2026-27): an extra of the seller instead of the invented player; the
        import trial                             # (4.2.x trial players: code in obj4 TRIAL_AT, page 13 - MC 12/11 -, its
                                                 #  buttons in cpurefill's obj3 copy; the obj3 chain's end unchanged)
        cpurefill.EXTRA.clear()
        st_end = trial.patch(p, (st_end + 15) & ~15, lang, cpurefill)
        import t3                                # (4.2.y PRIMAVERA: obj4 page 14, its button in cpurefill's copy)
        t3.patch(p, lang, cpurefill)
        st_end = cpurefill.patch(p, (st_end + 15) & ~15, lang)   # obj3 chain's end (Integratore 03/11)
        assert st_end <= LT3_AT, hex(st_end)
    import ffp                                   # 4.0.6 (Marco): financial fair play - the season-start check, the
    st_end = ffp.patch(p, (st_end + 15) & ~15, lang)         # purchase block, the chairman's memo; obj3 chain's end
    assert st_end <= LT3_AT, hex(st_end)
    import edteam                                # 4.0.6 (Marco): EDIT CUSTOM TEAMS - ten looks on the face button, the
    st_end = edteam.patch(p, (st_end + 15) & ~15)            # number box (shirtedit's); the obj3 chain's end
    assert st_end <= LT3_AT, hex(st_end)
    import sella                                 # 4.0.6 (Davide, Francesco): outgoing offers rule A - a buyer only if the
    import bstrip                                # player would be among its N best; the obj3 chain's end
    import modver                                # (4.1 RC1: a TEST build whose switches' code leaves the chain too little
    sl_at = (st_end + 15) & ~15                  #  room - IT obj3 had 96 B left - puts sella on the longtable page's free
    sl_need = ((sl_at + sella.patch(p, sl_at, dry=True) + 15) & ~15) + bstrip.size(p)   # tail; release builds never
    lt3_tail = (lt_end_ + 15) & ~15 if lt_room and lt_obj == 3 else None                # move: same bytes)
    if sl_need > LT3_AT and modver.is_test() and lt3_tail is not None:
        sl_end = sella.patch(p, lt3_tail)
        assert sl_end <= LT3_AT + 0x1000, hex(sl_end)
        print(f'exe: TEST build: sella on the longtable page obj3+{lt3_tail:#x}..{sl_end:#x} (chain needed {sl_need:#x})')
    else:
        st_end = sella.patch(p, sl_at)
        assert st_end <= LT3_AT, hex(st_end)
    st_end = bstrip.patch(p, (st_end + 15) & ~15)            # 4.0.6 (Francesco): the bench info strip - skills + value
    assert st_end <= LT3_AT, hex(st_end)                     # of the bench player / the two in a change; the chain's end
    st_end = bplace.force(p, (st_end + 15) & ~15)            # (BPLACE_FORCE test builds only: such ties forced; in
    assert st_end <= LT3_AT, hex(st_end)                     # obj3 since 4.0.6: the obj1 controls page is full)
    import b1drop                                # 4.2 (Marco): a CPU club buying our player drops its least valuable bench
    if lt3_tail is not None:                     # player; on the longtable page's tail (after sella when a TEST build
        b1_at = sl_end if sl_need > LT3_AT and modver.is_test() else lt3_tail   # put it there)
        if eu_end and eu_room and eu_room[2] == 3:   # 4.3: euro (placed before) fills the page from lt3_tail: b1 after it
            b1_at = max(b1_at, eu_end)
        b1_end = b1drop.patch(p, b1_at, LT3_AT + 0x1000)
        assert b1_end <= LT3_AT + 0x1000, hex(b1_end)
    else:
        st_end = b1drop.patch(p, (st_end + 15) & ~15)
        assert st_end <= LT3_AT, hex(st_end)
    print(f'exe: obj3 end {st_end:#x} ({LT3_AT - st_end} B left before the longtable page obj3+{LT3_AT:#x})')
    assert lt3_room_ok(LT3_AT - st_end, modver.is_test()), (f'obj3: < {lt3_floor(modver.is_test())} B left before the longtable page (MC 14/11: claim room in internal/handoff/obj1-room.md)', hex(st_end))
    p.set_vsize(3, 0x1000 * OBJ3_PAGES + cg_bss, bss=cg_bss)
    assert 0x1000 * OBJ3_PAGES + cg_bss <= OBJ3_ARENA
    p.set_vsize(1, OBJ1_NEW_VSIZE + (0x1000 * (cp + 2 + cdp) if worlds else 0) + h2 + 0x1000 * (lpb + sp_pg + sc_pg + ct_pg + ctl_pg))
    import teamstab                              # 4.0.2: teamsTable for 256 team ordinals (Serie D choice colours)
    teamstab.patch(p, num_bss + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE + fmtpage.BSS_SIZE)
    tail = (careerworld.BSS_SIZE if bigw else 0) + shirtnum.BSS_SIZE + blond.BSS_SIZE + menunum.BSS_SIZE + fmtpage.BSS_SIZE \
        + teamstab.BSS_SIZE + blond.BSS2_SIZE + (lgreal_bss() if LG_ROOM else 0)   # obj2 tail (4.0.3: the second
                                                # pair of variant sets; 4.0.5 lgreal's LGB last)
    if bigw:                                     # 4.3: the big cache's STAGE sits above the END of the whole tail
        assert tail <= careerworld.B_STAGE, (f'obj2 tail consumers end at {tail:#x} > careerworld.B_STAGE {careerworld.B_STAGE:#x}: '
                                             'raise B_STAGE (a file I/O buffer, nothing saved points into it)')
        print(f'exe: obj2 tail: consumers end {tail:#x}, {careerworld.B_STAGE - tail:#x} B before the stage '
              f'(stage {careerworld.STAGE_SIZE:#x} B at BSS+{careerworld.B_STAGE:#x})')
        tail = careerworld.B_STAGE + careerworld.STAGE_SIZE
    p.set_vsize(2, tail0 + nt_pre + tail, bss=tail + nt_pre)
    p.set_base_after(3)                          # (obj3's header base above obj2's final end)
    swe.LANG[0] = lang
    s4_end = swe.patch(p)                        # (obj4: the engine, its base above obj3's)
    practice.patch(p, lang)                      # (obj4 PRACTICE band: needs swe.c's PR_WORK)
    if setpieces.on():                           # (the practice gate: PR_WORK's place, known only after swe.patch)
        setpieces.late(p)
    import ctview
    if ctview.CR_PTRS.get('usok'):               # 4.1 S2a: STAT > RIEPILOGO of a world's UEFA cup, obj4 after swe.c
        import uesum
        uesum.patch(p, s4_end, lang, usc=sc_on)    # (sc_on: supercup's usc_snap keeps the holders)
        if 'US' in engine.SAVE_ITEMS:            # (4.1 S2b: its save item, trailer.late binds it)
            engine.ITEM_AT['US'] = uesum.LABELS['US_REC']
        if 'UP' in engine.SAVE_ITEMS:
            import uprize
            engine.ITEM_AT['UP'] = uprize.LABELS['UP_ST']
            engine.CALL_AT['up_new'] = uprize.LABELS['up_new'][:2]
        if gp_on:                                # (4.2 S1.3: gplay's UEFA-finalist rule reads it)
            gp_mod.link_usrec(p, uesum.LABELS['US_REC'])
    elif 'US' in engine.SAVE_ITEMS:              # (a test build with conti but no ctview: the item a zero block in
        import swreg                             # uesum's free page, saved and loaded as it is)
        import uesum
        p.put(4, swreg.UESUM_AT, bytes(uesum.REC_SIZE))
        engine.ITEM_AT['US'] = (4, swreg.UESUM_AT)
        if 'UP' in engine.SAVE_ITEMS:            # (4.1 RC3: the prizes' item the same way, no code; a new career's
            import uprize                        #  callback a ret)
            ua = swreg.UESUM_AT + ((uesum.REC_SIZE + 3) & ~3)
            p.put(4, ua, bytes(uprize.UP_SIZE) + b'\xc3')
            engine.ITEM_AT['UP'] = (4, ua)
            engine.CALL_AT['up_new'] = (4, ua + uprize.UP_SIZE)
    if ct_pg:                                    # 4.1.1: conti's ranking + the 4.1 season-1 data, obj4's 5th page top
        conti.d4_patch(p)
    if lr_tabs or conti.LABELS.get('syms'):      # 4.2 S1.3: the tie-breaker lists, obj4+lrank.LR_AT (after the
        lrank.patch(p, lr_tabs, split.ST, split.MAGIC)     # obj1 hooks it chains onto: split's sp_res, lp36's lp_sort)
        if lr_tabs and gp_mod:                  # (4.3 GPLAY_FORCE test builds: gp_forcecfb's head-to-head swap)
            gp_mod.link_lrblk(p, lrank.LABELS['LR_BLK'])
        if lr_tabs:                             # (4.2 P7 fix: conti linked in a world with no tie-breaker list - a user
            engine.ITEM_AT['LR'] = lrank.LABELS['LR_BLK']   # world, 11 self-built scenarios - links lrank with an
                                                # empty LR_TAB, so ct_place's band follows it: lrank's hooks find no
                                                # entry (lrank.c mine() = 0, the game's own order) and no LR / ST item)
        if conti.LABELS.get('syms'):            # (4.2 P7: conti's group placement -> ct_place, its own band)
            conti.sdraw_patch(p, lrank.ct_patch(p))
        if lr_tabs:
            import swreg
            assert swreg.ST_AT + swreg.ST_SIZE <= lrank.LR_AT, ('ST', hex(swreg.ST_AT), hex(lrank.LR_AT))
            p.put(4, swreg.ST_AT, bytes(swreg.ST_SIZE))
            engine.ITEM_AT['ST'] = (4, swreg.ST_AT)
            print(f'exe: engine item ST (live state, {swreg.ST_SIZE} B) obj4+{swreg.ST_AT:#x}..{swreg.ST_AT + swreg.ST_SIZE:#x}')   # (obj4check: its page is used, MC 15/11)
            assert swreg.ST_AT + swreg.ST_SIZE <= swreg.SREG_AT, ('ST / SREG', hex(swreg.ST_AT), hex(swreg.SREG_AT))
    assert not conti.LABELS.get('syms') or 'ct_place' in lrank.LABELS, ('4.2 P7: conti linked without ct_place (lrank\'s '
                                                     'band): every group draw would be refused')
    import sreg                                  # 4.2 N7: the club registry (dormant without a shape: nothing linked)
    sreg_end = sreg.patch(p, swe.LABELS)
    if sreg_end is not None and s7swap.on():     # 4.2 S7: the season-end swap builder (s7swap.py; pg_fix's S7_PTR)
        import gplay
        import ripool
        import swefile
        s7swap.patch(p, swe.LABELS, sreg.LABELS, gplay.LABELS, pgroups.LABELS, swefile.LABELS, ripool.LABELS)
        sreg.patch_import(p, swe.LABELS, s7swap.LABELS)  # 42-s7import: the old-save import (SREG2, SREG_FN[4])
    import fpad                                  # 4.2 fixture port P2: fpad.c at obj4+FPORT_AT (dormant: nothing)
    import gplay
    if fpad.patch(p, swe.LABELS, gplay.LABELS) is not None and fpad.ml_rows():   # 4.2 mini-leagues: lane 2's views and
        import winners                           # trophies (fpmlv.c, obj3) against the producer just linked - FP_MLDONE,
        mpk, mlg, _row = fpad.ml_rows()[0]       # the fixtures' calendar names, the WINNERS source 'N'
        mbn = mpk.meta.get('button_names') or {}
        fpmlv.patch(p, mlg, lang, area, (mbn.get(lang) or mpk.meta.get('button') or '').upper(), fpad.LABELS,
                    gplay.LABELS, fpad.LABELS['FP_MLDONE'], winners.LABELS.get('WN_MLP'))
        import gphooks                           # (the management record's line: gplay.c gp_rlines_c's hook -> fpv_rline_c,
        gphooks.register('GP_PRLINE', 'nazionali', fpmlv.LABELS['fpv_rline_c'][:2])   # no next dword: the chain's end)
    import frnd                                  # 4.2 friendlies: frstep.c at obj4+FRND_AT, FRND first on the port's hooks
    frnd.patch(p, swe.LABELS, gplay.LABELS)      # (after fpad: its fp_step / fp_leg chained; dormant: nothing)
    import frchoose
    if frchoose.on() and (frnd.LABELS or not frnd.on()):   # 4.2 friendlies chooser: the page in FRCH, AFTER FRND (its
        frchoose.patch(p, lang, pick=frnd.LABELS or None)  # fr_pick / fr_level / fr_given: one copy of the pick; FRND off:
                                                           # the interim own pick; FRND dormant (no gplay): no caller, no page)
    import gphooks                               # 4.2 (MC 17/11): every gplay hook chain wired once, one fixup per site
    if gphooks.REG:
        print(f'exe: gplay hooks: {gphooks.summary()}')
    gphooks.link(p, gplay.LABELS)
    if sreg_end is not None:
        assert sreg_end <= lrank.LR_AT, ('sreg past LR_AT', hex(sreg_end), hex(lrank.LR_AT))
    if cdkn.on():                                # 4.2 S2 knockouts: the Coppa D's rounds 0-1 by the engine (gplay.c GP_CDKN)
        import gplay
        cdkn.patch(p, swe.LABELS, gplay.LABELS)
    benchx.link_w27(p)                           # (4.0.6 step 2.5: the friendlies' long bench by SWE_W27)
    import kits                                  # 4.2 K2 keepers + R1 referee (after swe: swe_match_w27)
    kits.patch(p)
    import stars                                 # 4.3 STARS editor (obj4 STARS band; STARS=1 only, never in a 4.2 build)
    stars.patch(p)
    import dbedx                                 # 4.3 DATABASE editor's db_ovl (obj4 DBED band; DBEDIT=1 only): LAST on
    dbedx.patch(p, swe.LABELS)                   # LoadTeamFile's SETGLOBALS chain (after ripool / s7swap)
    import dbsc                                  # 4.3 DB editor screen (obj4 DBSC band; DBSC=1 only): after dbedx
    dbsc.patch(p, lang)                          # (dbo_load_main) and fmtpage (WN: ESCI, ShowMenu)
    import modopt                                # 4.3 MODOPT.DAT (row 115): in SETPIECE after set pieces (after swe:
    modopt.patch(p, lang)                        # the file layer; after controls: joyfix's boot call, OPTIONS onDraw)
    import kc50                                  # 4.3 KC50 K2 (obj4 KC50 band; KC50=1 only): after careerworld (w_write),
    kc50.patch(p, os.path.join(os.path.dirname(os.path.abspath(dst)), 'DATA'))   # trailer (EN_FOUND), swefile; KC_FILES from this DATA
    if R17_ON[0]:
        import r17                               # 4.2 the row-17 hint ("+13"), after benchx (its counts) and kits
        r17.patch(p)
    practice.link_kits(p)                        # (4.2 practice: pr_pmm's kg_cancel site, after kits.py)
    tailzero.patch(p, tz_at, tail0, (tail + nt_pre + 3) & ~3, nasmcave,   # (DOS/4GW: not zeroed;
                   0x1000 * OBJ3_PAGES, (cg_bss + 3) & ~3)                  # 4.0.6: obj3's tail too)
    o1n, o2n = p.le.obj(1).npages, p.le.obj(2).npages
    print(f'exe: object pages: obj1 {o1n} (SWOS++ limit 237 with the harness page in obj1, CONVENTIONS 22), obj2 {o2n}, '
          f'obj3 {p.le.obj(3).npages}, obj4 {p.le.obj(4).npages}'
          + ('' if o1n <= 237 else '  WARNING: obj1 over 237 pages: SWOS++ PLAY MATCH can stall'))
    p.add_flags(1, 0x2)            # writable: season end rewrites the SA cup team lists in the cave
    split.late(p)                                # split's after-stage routines (engine.after_stage)
    import heal                                  # 4.3.1 (MC 6478): David's doubled team number. No room in obj1 for one more
    if heal.on() and worlds and 'mkt_prevslot' in engine.AFTER_LOAD:     # after_load call: in front of mkt_prevslot's
        hs = careerworld.sel_sites(p, sacups.regs(p.le.obj_bytes(1))['A0'] - 32)
        nxt = engine.CALL_AT.get('mkt_prevslot')
        assert nxt and any(n == 'mkt_prevslot' for _, n, _ in trailer.INFO['late']), 'heal: mkt_prevslot not late'
        hl_end = heal.patch(p, swreg.HEAL_STUB, (2, hs['selptr']), trailer.INFO['NUMSEL'], nxt)
        assert hl_end <= swreg.HEAL_STUB_STOP, ('heal: past its room', hex(hl_end))
        engine.CALL_AT['mkt_prevslot'] = (4, swreg.HEAL_STUB)   # (trailer.late points the load's call at it)
    trailer.late(p)                              # the engine block's late addresses (RS_STATE ...)
    print(f'exe: tcache: {tcache.check(p)} callers bound to its obj3 code')   # (every caller's dword: MC 16/11)
    s7swap.late(p)                               # 4.2 S7: WSITES + their resolved bytes (engine items bound now)
    import uefaname
    print(f'exe: UEFA cup name fixed in {uefaname.patch(p)} strings (the original exes: EUFA)')   # 4.1.2 (Marco)
    import typofix
    print(f'exe: the original exe\'s typos fixed in {typofix.patch(p, lang)} strings (typofix.FIXES)')   # 4.2 (Davide: PAREGGI)
    if gp_on:                                    # 4.2 x3all: gplay's ONE bound-dword table (the glue's GP_CT -> gplay.c in obj3's
        gn, gleft = gplay.bound_check(p)         # GP3 band, gplay.c's GP_SCDONE -> gplay3.c's sc_done), every slot bound in its room
        print(f'exe: gplay bound dwords: {gn} slots bound (GP_CT -> gplay.c obj3+{GP3_AT:#x}..{GP3_END:#x}, {gleft} B left; GP_SCDONE -> sc_done)')
        f0, f1 = OBJ1FREE                        # (MC 16/11: the pages gplay.c left, free IN PLACE - obj1 not shifted)
        import frview                            # 4.3 (Enzo 25/11): REGISTRO GESTIONE's TO BE PLAYED for a bye club
        import mrecbye                           # (mrecbye) and the four friendlies' view (frview)
        sw = __import__('swreg')                 # (MC 26/11: swreg.OBJ1FREE_USE walked - each sub-band zero before its owner
        import nzscorers                         # (4.3 Enzo 25/11: the NZ championship's scorers, after mrecbye's code)
        own = {'MRECBYE': lambda a, b: nzscorers.patch(p, a if os.environ.get('MRECBYE_NOHOOK') else    # links, then
               mrecbye.patch(p, a, lang, lib97.LABELS['bye_find']), b),               # exactly its owner's bytes; past the last all zero)
               'FRVIEW': lambda a, b: frview.patch(p, a, b) if frnd.LABELS and not os.environ.get('FRVIEW_NOHOOK') and frview.linkable() else a}
        assert [n for n, _, _ in sw.OBJ1FREE_USE] == list(own), ('OBJ1FREE_USE: an owner without its module', own)
        for name, o, ln in sw.OBJ1FREE_USE:
            a0 = f0 + o
            assert not any(p.get(1, a0, ln)), f'OBJ1FREE {name}: not free before its owner'
            a1 = own[name](a0, a0 + ln)
            assert a1 + 256 <= a0 + ln, (f'OBJ1FREE {name}: < 256 B left', hex(a1 - a0))   # (MC 26/11: >= 256)
            assert not any(p.get(1, a1, a0 + ln - a1)), f'OBJ1FREE {name}: bytes past its owner\'s end'
            print(f'exe: OBJ1FREE {name} obj1+{a0:#x}: {a1 - a0} B of {ln} ({a0 + ln - a1} B left)')
        import fvtl                              # 4.3.1 (MC 6177, Antonino): VIS. SQUADRE of the friendlies (uncached opponents);
        st_end = fvtl.patch(p, (st_end + 15) & ~15, LT3_AT)   # after frview; code at the obj3 low chain's end
        assert st_end <= LT3_AT, hex(st_end)
        f0 += sw.OBJ1FREE_USE[-1][1] + sw.OBJ1FREE_USE[-1][2]   # (the rest of the band: free in place)
        assert not any(p.get(1, f0, f1 - f0)), ('OBJ1FREE: not free', hex(f0), hex(f1))
        print(f'exe: OBJ1FREE obj1+{f0:#x}..{f1:#x}: {f1 - f0} B free in place ({(f1 - f0) // 0x1000} pages, swreg.OBJ1FREE_PAGES)')
    else:                                        # (MC 26/11: mrecbye only in gp_on builds - every release build holds
        bc = mkseason.bye_cups()                 #  World 2026-27's knockout ties = gp_on; test builds without gplay keep
        print(f'exe: mrecbye not linked (no gplay pages, no OBJ1FREE): the record as 4.2'   # 4.2's record)
              + (f' - {len(bc)} cup(s) with byes in this test build' if bc else ''))
    __import__('gphooks').check(p)               # 4.2: every gplay hook site still leads to what gphooks.link wired
    if __import__('frnd').on():
        __import__('frnd').check(p)              # 4.2 friendlies: the season hook, GP_PSTEP / GP_PLEG, fi_gate's dword
    __import__('tempmark').check()               # MC 17/11: a release build with a TEMP-* block linked is REFUSED here
    import mkthook
    assert not engine.LATE, ('engine: late callback dwords never bound (engine.bind)', engine.LATE)   # (MC 30/11: every
                                                 #  late slot bound before the exe is written; red twin ENGINE_LATE_RED)
    mkthook.check_pages(p)                       # (4.3: market linked => no empty obj4 page in a release)
    delta, shift = p.save(dst)
    import le as _le, lepatch as _lp, swreg as _sr   # 4.2 (MC 17/11): obj4's file pages end at its highest LINKED byte
    raw = open(dst, 'rb').read()                  # (put() or a C .bss: LEPatch.hi), never at a band END; vsize unchanged
    _l = _le.LE(dst)
    if len(_l.objs) == 4:
        n4, keep = _l.obj(4).npages, -(-p.hi.get(4, 0) // 0x1000)
        raw, k = _lp.trim_tail(raw, 4, keep)
        if k:
            open(dst, 'wb').write(raw)
        lo, hi4 = (n4 - k) * 0x1000, n4 * 0x1000
        cut = [n for a, b, n in _sr.bands() if a < hi4 and b > lo] if k else []
        print(f'exe: obj4 file pages {n4} -> {n4 - k} (highest linked byte obj4+{p.hi.get(4, 0):#x}; '
              f'bands in the dropped pages, none linked: {", ".join(cut) or "none"})')
    print(f'exe: LE padding {_lp.le_padding(raw)} B (lepatch.le_padding, floor {_lp.LE_FLOOR}; data pages +{shift:#x} vs the original exe, '
          f'+{_lp.ALIGN:#x} per realign)')   # (MC 17/11: the one measure, final exe)
    dd = os.path.join(os.path.dirname(os.path.abspath(dst)), 'DATA')
    if os.path.isdir(dd):                        # (the neutral finals' strings: exact in this exe / its DATA)
        print(f'exe: stadium venues: {stadium.vcheck_exe(dst, lang, dd)} {lang} strings found')
        import frstr, frtext                     # 4.2 friendlies: DATA\\FRSS.DAT, every world's club strengths (frstr.py;
        if frtext.on():                          # read from this exe's tables + the DATA beside it) - only with FRND linked
            fri = frstr.gen(dst, dd, log=lambda t: print('exe: ' + t))
            print('exe: friendlies strength table: ' + ('no world\'s team files beside the exe (no FRSS.DAT)' if not fri else
                  'DATA\\FRSS.DAT ' + ', '.join(f'world {w}: {i[0]} files {i[1]} clubs' for w, i in sorted(fri.items()))))
        else:
            print('exe: friendlies strength table: FRND not linked (no FRSS.DAT)')
    print(f'exe: fixups +{delta} bytes, data pages moved {shift:#x}, caves used up to obj1+{cave:#x} / +{world:#x}')
    if os.environ.get('HOSTTEST_SYMS'):           # (tools/hosttest: every module's labels, (obj, offset) or obj1
        hosttest_syms(dst)                       # offsets, next to the exe - the exe itself unchanged)


def hosttest_syms(dst):
    import json
    import sys as _sys
    out = {}
    for name, mod in list(_sys.modules.items()):
        ours = mod is not None and getattr(mod, '__file__', '') and \
            os.path.dirname(os.path.abspath(mod.__file__)) == os.path.dirname(os.path.abspath(__file__))
        lab = getattr(mod, 'LABELS', None) if ours else None
        sy = getattr(mod, 'SYMS', None) if ours else None       # (uefaq.SYMS: the game's sites, CAL / CAL_CUR...)
        if not isinstance(lab, dict) and not isinstance(sy, dict):
            continue
        d = {}
        items = list(lab.items()) if isinstance(lab, dict) else []
        items += [('SYMS.' + k, v) for k, v in sy.items()] if isinstance(sy, dict) else []
        for k, v in list(items):                 # (one level down: e.g. conti.LABELS['syms'], the C symbols)
            if isinstance(v, dict):
                items += [(f'{k}.{kk}', vv) for kk, vv in v.items()]
        for k, v in items:
            if isinstance(v, int) and not isinstance(v, bool):
                d[k] = [0, v]                   # (a bare int: an obj1 offset for asm labels; check per use)
            elif k == 'X3ALL_CT' and name == 'gplay':   # (4.2 x3all: [[GP_CT slot (obj1), C symbol (obj3)], ...])
                d[k] = [list(x) for x in v]
            elif isinstance(v, tuple) and len(v) == 2 and all(isinstance(x, int) for x in v):
                d[k] = list(v)
        for k in dir(mod):                       # module constants: TIE = [obj1 offset], ...
            v = getattr(mod, k)
            if k.isupper() and isinstance(v, list) and len(v) == 1 and isinstance(v[0], int):
                d.setdefault('@' + k, [0, v[0]])
        if d:
            out[name] = d
    import srcstamp                             # (MC 16/11: the source this build was made from - the harness
    out['_src'] = srcstamp.as_syms(srcstamp.stamp())   #  refuses it for any other tree, swostest build_stale)
    json.dump(out, open(os.path.splitext(dst)[0] + '.syms.json', 'w'), indent=0, sort_keys=True)
    print(f'exe: hosttest symbols {sum(len(v) for v in out.values())} in {len(out)} modules')


def team(rec, ordinal, league, name=None):
    r = bytearray(rec)
    r[1] = ordinal
    struct.pack_into('>H', r, 2, ITALY_BASE + ordinal)
    r[25] = league
    if name:
        r[5:22] = name.encode('latin1').ljust(17, b'\0')[:17]
    return bytes(r)


def team_fix(data, header=True):
    """3.3.0: every team file the build writes: purple clubs (purple.recolor), blond players (blond.faces)."""
    return blond.faces(purple.recolor(data, header)[0], header)[0]


TEAM020_OUT = [None]


def patch_teams(src, dst):
    d = open(src, 'rb').read()
    n = struct.unpack('>H', d[:2])[0]
    recs = [d[2 + i * TEAM_SIZE:2 + (i + 1) * TEAM_SIZE] for i in range(n)]
    by_name = {r[5:22].split(b'\0')[0].decode('latin1'): r for r in recs}
    nonleague = [r for r in recs if r[25] == 4]
    rng = random.Random(1997)
    out = [r for r in recs if r[25] in (0, 1)]
    used = {r[76 + k * 38 + 3:76 + k * 38 + 26].split(b'\0')[0].decode('latin1') for r in out for k in range(16)}
    clubs = [(t, 2, None, by_name[t]) for t in c1c2.EXISTING_C1] + [(t, 3, None, by_name[t]) for t in c1c2.EXISTING_C2]
    clubs += [(t, 2, k, None) for t, k in c1c2.NEW_C1.items()] + [(t, 3, k, None) for t, k in c1c2.NEW_C2.items()]
    for name, league, kit, base in clubs:     # all C1/C2 clubs: real 1996-97 squads (c1c2_rosters.py)
        rec, fillers = c1c2.real_team(nonleague, name, league, kit, rng, used, base)
        out.append(rec)
        if fillers:
            print(f'TEAM.020: {name}: {len(fillers)} player(s) not in the 1996-97 source, kept/random {fillers}')
    out.sort(key=lambda r: r[5:22])
    out = [team(r, i, r[25]) for i, r in enumerate(out)]
    counts = [sum(1 for r in out if r[25] == lg) for lg in range(4)]
    assert counts == [18, 20, 18, 18] and len(out) <= 93, counts
    open(dst, 'wb').write(team_fix(struct.pack('>H', len(out)) + b''.join(out)))   # 3.3.0: purple clubs
    TEAM020_OUT[0] = dst                         # (MC 17/11: the TEAM.020 THIS run wrote - sacups reads it, never c/SWOS's)
    print(f'TEAM.020: {len(out)} teams, A/B/C1/C2 = {counts}')
    new_idx = {r[5:22]: i for i, r in enumerate(out)}
    return {i: new_idx[r[5:22]] for i, r in enumerate(recs) if r[5:22] in new_idx}

def hist_base(n):
    """First global number of a historic file (historic.BASE shared; season pack files have their own)."""
    b = mkseason.base_of(n)
    return historic.BASE if b is None else b


def write_new_teams(src_dir, dst_dir):
    """Team files of the new countries (africa.py); checks their global numbers against every other team file."""
    import africa, asia, namerica, glob
    files = {**africa.build(src_dir), **asia.build(src_dir), **namerica.build(src_dir)}
    taken = {}
    tcn = {n: c['base'] for n, c in countries.COUNTRIES.items() if 'base' in c}
    d2 = LE(os.path.join(ROOT, 'orig/ENGLISH.EXE')).obj_bytes(2)
    bases = list(struct.unpack_from('<256H', d2, d2.find(struct.pack('<6H', 0, 16, 26, 44, 60, 72))))
    for n, (_, b) in nsl97.BASE_MOVES.items():        # 2.1: NZ and Bolivia moved (room for Australia and NZ)
        bases[n] = b
    for f in sorted(glob.glob(os.path.join(src_dir, 'TEAM.0[0-9][0-9]'))):
        n = int(f[-3:])
        if n in files or n in (20, nsl97.FILE, nz97.FILE, mls97.FILE):
            continue
        d = open(f, 'rb').read()
        for i in range(struct.unpack('>H', d[:2])[0]):   # the game recomputes it: base[team byte 0] + team byte 1
            r = d[2 + i * TEAM_SIZE:]
            taken[bases[r[0]] + r[1]] = n
    italy = struct.unpack('>H', open(os.path.join(dst_dir, 'TEAM.020'), 'rb').read(2))[0]   # written by patch_teams
    for g in range(ITALY_BASE, ITALY_BASE + italy):
        taken[g] = 20
    for g in range(sacups.MARK3_GLOBAL, sacups.MARK3_GLOBAL + 3):   # career mark 'S3' + balance (1.2; lists in the
        taken[g] = 'S3'                                             # .CAR trailer, 1730..1846 free again)
    for g in (careerworld.WORLD_BYTE, careerworld.WORLD_BYTE + 1):   # career packs: world byte + balance
        taken[g] = 'world'
    hist = historic.build_teams(src_dir)
    ntf = {f for f, _, _ in bigtables.nt_files()}
    extf = {f for f, _, _, _ in bigtables.ext_files()}   # (4.3: the extension clubs' files: globals EXT_BASE.. - up to LIMIT_ALL)      # (5.0: the NT files' globals are 2409.. - up to LIMIT_ALL; every club file's below LIMIT_CLUBS)
    for n, data in list(files.items()) + list(hist.items()):
        k = struct.unpack('>H', data[:2])[0]
        base = tcn.get(n) or hist_base(n)
        for g in range(base, base + k):
            assert g < (bigtables.limit_all() if n in ntf or n in extf else bigtables.LIMIT_CLUBS if mkseason.worlds() and bigtables.needed() else 2000) and \
                (mkseason.shares_base(n) or mkseason.career_file(n) or g not in taken), (n, g, taken.get(g))
            assert not (mkseason.career_file(n) and sacups.SAVED_GLOBAL <= g <= sacups.MARK3_GLOBAL + 2), \
                (n, g, f'world clubs must skip the reserved global numbers {sacups.SAVED_GLOBAL}..{sacups.MARK3_GLOBAL + 2} '
                 '(the saved SA block, the world byte, the career mark: someLeaguesTable)')
            if n not in hist:
                taken[g] = n
        open(os.path.join(dst_dir, 'TEAM.%03d' % n), 'wb').write(team_fix(data))
        print(f'TEAM.{n:03d}: {k} teams, global numbers {base}..{base + k - 1}')
    for mod in (nsl97, nz97, mls97):                  # 2.1: Australia (54 records), New Zealand (40), MLS 1997
        data = mod.build(src_dir)
        for i in range(struct.unpack('>H', data[:2])[0]):
            r = data[2 + i * TEAM_SIZE:]
            g = bases[r[0]] + r[1]
            assert g < 2000 and g not in taken, (mod.FILE, g, taken.get(g))   # word +2 is recomputed by the game
            taken[g] = mod.FILE
        open(os.path.join(dst_dir, 'TEAM.%03d' % mod.FILE), 'wb').write(team_fix(data))
    print(f'TEAM.{nsl97.FILE:03d}/{nz97.FILE:03d}/{mls97.FILE:03d}: Australia and New Zealand 1996-97, MLS 1997')
    for name, data in mkseason.rs_files().items():     # off-file pools (ripool.py): their clubs' records
        k = struct.unpack('>H', data[:2])[0]
        assert 0 < k <= 95, (name, k)
        open(os.path.join(dst_dir, name), 'wb').write(team_fix(data))
        print(f'{name}: {k} off-file pool clubs')
    for name, data in mkseason.pool_xtra_shipped().items():   # 4.3: the off-file pools' players past slot 15 (XP<w><file>.DAT; market builds only, MC 20/11)
        open(os.path.join(dst_dir, name), 'wb').write(data)
        print(f'{name}: up to {data[2]} more players for {struct.unpack(">H", data[:2])[0]} pool clubs')
    for name, data in mkseason.xtra_files().items():   # extended career squads: players beyond 16 (xtra.py)
        open(os.path.join(dst_dir, name), 'wb').write(data)
        print(f'{name}: up to {data[2]} more players for {struct.unpack(">H", data[:2])[0]} clubs')
    import careerworld as cw_                         # (a big world: teamFileBuffer is careerworld's TFB_SIZE one,
    tfb = (cw_.TFB_SIZE - 14 if any(cw_.big(w) for w in mkseason.world_defs())   # 257 clubs: the
           else 106496)                               # 4.0 build's TMW5.102 = Italy 2026-27's 256)
    import guests
    for name, data in guests.team_files().items():      # the continental cups' guest clubs (guests.py: their globals
        k = struct.unpack('>H', data[:2])[0]             # alias 1996-97 files the world never loads, guests.alloc)
        open(os.path.join(dst_dir, name), 'wb').write(team_fix(data))
        if name.endswith('.%03d' % guests.POOL):
            print(f'{name}: {k} foreign-market pool clubs, global number {struct.unpack(">H", data[4:6])[0]}')
            continue
        print(f'{name}: {k} guest clubs, global numbers {struct.unpack(">H", data[4:6])[0]}..'
              f'{struct.unpack(">H", data[4:6])[0] + k - 1}')
    for name, data in mkseason.ns_team_files().items():   # several worlds: the team files of a namespace of its own
        k = struct.unpack('>H', data[:2])[0]
        assert k * TEAM_SIZE + 2 <= tfb, (name, k)
        open(os.path.join(dst_dir, name), 'wb').write(team_fix(data))   # (3.3.0 purple clubs, blond players)
        print(f'{name}: {k} teams')
    for name, data in mkseason.world_files().items():  # career packs: first-season European clubs of each world
        open(os.path.join(dst_dir, name), 'wb').write(team_fix(data, header=False))
        print(f'{name}: {len(data) // TEAM_SIZE} European clubs')
    for n in purple.VANILLA_FILES:                    # 3.3.0: original team files whose purple clubs wore maroon
        data, k = purple.recolor(open(os.path.join(src_dir, 'TEAM.%03d' % n), 'rb').read())
        assert k, n
        open(os.path.join(dst_dir, 'TEAM.%03d' % n), 'wb').write(blond.faces(data)[0])
    print(f'purple clubs: TEAM.{", ".join("%03d" % n for n in purple.VANILLA_FILES)} recoloured')
    import fmtgame                                    # 5.0 / 4.0: the FORMAT page's texts (fmtpage.py), per world
    items = [x for e in mkseason.ENABLED for x in fmtgame.from_pack(e if os.sep in e else os.path.join(mkseason.PACKS, e))] + fmtgame.world_items() + fmtgame.conti_items() + fmtgame.EXTRA
    import frtext                                     # 4.2 friendlies: their FORMAT page, world 0 + the build's career worlds
    if frtext.on():                                   # (only with FRND linked: the slot-4 contest named LABEL)
        items += frtext.format_items([0] + sorted({w['n'] for w in mkseason.world_defs()} - {0}))
    for name, k in fmtgame.write(dst_dir, items):
        print(f'{name}: FORMAT pages of {k} competitions')
    import zones                                      # 4.0: the league tables' zone colours, per world
    for name, k in zones.write(dst_dir, [e if os.sep in e else os.path.join(mkseason.PACKS, e) for e in mkseason.ENABLED]):
        print(f'{name}: zone colours of {k} league tables')
    import lpreal                                     # 4.0.5: the real league-phase fixtures of a world's first season
    for name, k in lpreal.write(dst_dir):
        print(f'{name}: real league-phase fixtures of {k} contests')
    import lgreal                                     # 4.0.5: the real league calendars of a world's first season
    for name, k in lgreal.write(dst_dir):
        print(f'{name}: real league calendars of {k} leagues')
    import stadium                                    # 4.0.6: the World 2026-27 stadium names + neutral finals
    sg = stadium.gen(dst_dir)
    if sg:
        print(f'STADTMW5.DAT: stadiums of {sg[0]} clubs, {sg[1]} venue rows')
    rename_clubs(src_dir, dst_dir)
    for f in sorted(os.listdir(src_dir)):             # 4.0.6: white-haired players in the original files too (the
        q = os.path.join(dst_dir, f)                  # build's DATA starts as their copy; byte 25 bit 2 is an OR:
        if re.fullmatch(r'TEAM\.\d{3}', f) and os.path.exists(q):   # a file written above stays as team_fix made it)
            data, hit = blond.white(open(q, 'rb').read())
            if hit:
                open(q, 'wb').write(data)
                print(f'{f}: white hair {", ".join(hit)}')
    import fix9697                                    # 4.3: single 1996-97 players corrected (packs/fixes-9697.tsv, each
    k = fix9697.apply(dst_dir)                        # row with its second source; after every team file is written;
    if k[0] or k[1]:                                  # required = the rows of the 1996-97 files this DATA holds)
        print(f'1996-97 player fixes: {k[0]} rows required, {k[1]} applied, {k[2]} of files this build does not write / a pack wrote')
    hx = mkseason.hist_xi()                           # (MC 30/11) the historic packs' sourced real XIs -> <release>/histxi.tsv
    with open(os.path.join(dst_dir, os.pardir, os.pardir, mkseason.HISTXI_TSV), 'w', encoding='latin-1') as fo:
        fo.write('\t'.join(mkseason.HISTXI_COLS) + '\n')   # (next to build.log, never in DATA: lineupcheck reads it)
        fo.writelines('\t'.join(x[c] for c in mkseason.HISTXI_COLS) + '\n' for x in hx)
    print(f'historic real XIs (histxi.tsv): {len(hx)}')
    for w in mkseason.worlds():                       # 4.0.6: today's national team names (SERBIA ...): copies of
        for n, data in mkseason.nat_today_files(w, dst_dir).items():   # the build's final TEAM.08x, last
            name = '%s.%03d' % (mkseason.ns_stem(w).upper(), n)
            open(os.path.join(dst_dir, name), 'wb').write(data)
            print(f'{name}: national teams with today\'s names')


# 4.0 (Davide, 2026-10-18): the Milan clubs by the names they go by. Name fields are zero padded: the shorter name +
# zeros, the rest of the record unchanged. Every team file the build wrote (1996-97, the historic packs and worlds,
# which take some names from the 1996-97 records) and the original files that hold them (European cup tourneys, the
# transfer pool), all languages (the DATA files are shared).
CLUB_NAMES = {b'INTER MILAN': b'INTER', b'AC MILAN': b'MILAN', b'INTERNAZIONALE': b'INTER'}   # (the last: historic packs)
RENAMED_ORIGINALS = ('EUROCUP.TMD', 'UEFACUP.TMD', 'POOLPLYR.DAT')


def rename_names(data):
    pat = re.compile(rb'(?<![A-Z0-9 .])(' + b'|'.join(re.escape(k) for k in CLUB_NAMES) + rb')\x00')
    return pat.sub(lambda m: CLUB_NAMES[m.group(1)] + b'\0' * (len(m.group(1)) - len(CLUB_NAMES[m.group(1)]) + 1),
                   data), len(pat.findall(data))


def rename_clubs(src_dir, dst_dir):
    done = []
    for name in sorted(os.listdir(dst_dir)):
        if re.fullmatch(r'TEAM\.\d{3}|TMW\d\.\d{3}|.*\.TMD', name):
            data, k = rename_names(open(os.path.join(dst_dir, name), 'rb').read())
            if k:
                open(os.path.join(dst_dir, name), 'wb').write(data)
                done.append(f'{name} {k}')
    for name in RENAMED_ORIGINALS:
        data, k = rename_names(open(os.path.join(src_dir, name), 'rb').read())
        assert k, name
        open(os.path.join(dst_dir, name), 'wb').write(data)
        done.append(f'{name} {k}')
    print('INTER / MILAN: ' + ', '.join(done))


if __name__ == '__main__':
    import sys
    lang = sys.argv[1] if len(sys.argv) > 1 else 'it'
    exe = LANGS[lang]['exe']
    swos = os.path.join(ROOT, 'c/SWOS')
    remap = patch_teams(os.path.join(ROOT, 'orig/DATA/TEAM.020'), os.path.join(swos, 'DATA/TEAM.020'))
    write_new_teams(os.path.join(ROOT, 'orig/DATA'), os.path.join(swos, 'DATA'))
    patch_exe(os.path.join(ROOT, 'orig', exe), os.path.join(swos, exe), remap, lang)
