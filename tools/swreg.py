"""The world registry (engine step W, PLAN §19 option B): a compiled manifest of the build's worlds in obj4, read by the
engine's mode-independent loader (swe.c reg_*) and, from W-modes on, by the team pickers and the preset list.

A world is the 1996-97 game itself (world 0) or a career world of the build (mkseason.worlds(): 4 = Europe 1984-85,
5 = World 2026-27 in the release recipe). Its teams are the team files of its country namespace (careerworld w_ns_set:
the rows of the 3 country tables, data/<stem>.nnn); its competitions are its packs' contests by (file, contest id).
Nothing is copied that the exe already holds: the names come from countriesTable[menu id] (mkseason's world entry)
at run time, the rows from careerworld's NSWT.

    obj4+REG_AT  'SWRG', u16 version, u8 worlds, u8 the base namespace (careerworld NSBASE; 0 = one namespace)
            +8   u32 -> WCUR (obj1; 0 = one namespace)       +12  u32 -> competitionsTable[254] (obj2)
            +16  u32 -> the CLASSIC CAREERS world table (obj1; 0 = none)   +20  u32 -> the namespace numbers
                 (careerworld NSLIST, obj1; 0 = none)   +24  u32 their count (a row = 10 B each: ct, comp, tcn)
            +28  u32 -> the default world byte (v2, W-modes: setupDatBuffer + 105, obj2, mainbtn's switch: 0 World
                 2026-27, 1 the 1996-97 game, 2 Europe 1984-85; 0 = no switch in the build)
            +32  per world REC bytes: u8 n, u8 flags (F_*), u8 its menu id (mkseason WMENU + n; 0 = world 0),
                 u8 countries, u16 first season, u8 modes (M_*), u8 competitions, 4 B team file stem,
                 u32 -> its namespace rows (obj1; 0 = the static tables), u32 -> u8 league files (countries),
                 u32 -> (u8 file, u8 contest id) per competition
            then the lists

modes = where a picker lists the world. Step W turns on only what exists today (world 0 everywhere, the career worlds
in CAREER); W-modes M2 adds M_FRIENDLY for the career worlds (the friendly / DIY pickers, swe.c), and world 0's menu
id WMENU + 0 (mkseason: the 1996-97 game's entry in their STORICO box). Presets wait for 4.1."""
import struct

REG_AT = 0x1800                         # obj4: swe.c's code + data below it, the manifest up to the object end
TEST_REGION = 0x3D400                   # (MC 27/11 43-mktx: +0x2400, the 5.0 block from 0x35000 (the 5.0 line's fixed start), BSS_AT 0x44000; MC 24/11 DBSC 2nd: +0xC00 more, BSS_AT 0x42000; MC 24/11 DBSC: +0xC00 more, BSS_AT 0x41000; MC 23/11 STYLE: +0x800 more, the test bands packed down to CDKN; MC 23/11 KC50 / DBED: the 5.0 reservations + the test region +0x1000, was 0x38000) obj4 test-only bands from here (MC A1 ruling 22/11, was 0x30000): SP_METER 0x38000..0x3A000,
                                        # DIFF_TC 0x3A000..0x3B000 (+0x200 in DIFF_TC / DIFF_D8DBG builds), DRP8D_TC, PRESS2_TC, CDKN;
                                        # the release bands, the 4.3 reservations and the 5.0 bands end below it
BSS_AT = 0x44000                        # (MC 27/11 43-mktx: was 0x42000, CDKN 0x41C00..0x43C00; MC 24/11 DBSC 0x1800: was 0x41000, CDKN 0x3F800..0x41800 crosses it; MC 24/11 DBSC option (a): was 0x40000; obj4 vsize +0x1000 each) swe.c's .bss (MC 16/11): FIXED above every band, test bands included, so neither a release-tail
                                        # growth nor a test band moves it again (it moved with OBJ4_PAGES until 4.2: TRRB / TRDR / FRND /
                                        # FRCH each +0x1000); swe.py links it here, obj4's vsize = BSS_AT + .bss (zero-filled, no file pages)
OBJ4_END = 0x2000                       # (the registry's end; swe.OBJ4_PAGES pages: 4.1 has a 3rd)
UESUM_AT = 0x2000                       # 4.1 S2a: uesum.c's page in obj4 (stays here in 4.2: usmenu took 0x3000)
USMENU_AT = 0x3000                      # 4.1 RC2: usmenu's page, the 4th (RIEPILOGO's phase menu; Regia / MC 09/11)
UPRIZE2_AT = 0x4000                     # 4.1 RC3: uprize's part 2 (value pillar, ANDAMENTO CLUB switch), the 5th page,
                                        # uprize's alone (MC 09/11; stays here in 4.2)
UPRIZE2_END = 0x4600                    # 4.2 (MC 10/11, the 4.1 merge): uprize part 2's link limit (0x42c8 used in 4.1),
                                        # under N7's SREG_DIV_AT (sreg.py asserts it)
ST_AT, ST_SIZE = 0x5000, 144             # 4.2: the engine's ledger item 'ST' (sr_stled.c: a groups stage's state;
                                        # sr_st_size(32, 8, 2) = 16 + 32 + 96), a zero block in obj4's 6th page,
                                        # under lrank.LR_AT (4.1's usmenu 0x3000 / uprize2 0x4000 / conti 0x4B00 below)
CONTI4_AT = 0x4B00                      # 4.1.1: conti's read-only data (the CONMEBOL ranking, the 4.1 season-1 lists +
CONTI4_END = 0x5000                     # winners) at the 5th page's top, above uprize part 2 (Regia / MC 10/11; 4.2 keeps
                                        # it: lrank from 0x6000)
SLOW_AT = 0xC000                        # 4.2 slow (MATCH SPEED, slow.py): obj4's 13th page, its own (MC 12/11; a
SLOW_END = 0xD000                       # CONVENTIONS 23bis exception: Davide's ok via Regia 12/11)
T3_AT = 0xD000                          # 4.2.y T3 "mini primavera" (t3.py / t3.c): obj4's 14th page, its own (MC 12/11;
T3_END = 0xE000                         # CONVENTIONS 23bis); 0xC000 = 42-slow's, 0xE000 = the conti CT spare
SWEFILE_AT = 0xB000                    # 4.2 the engine's file layer (swefile.c, MC 12/11): obj4 page 18, after Difficolta's
SWEFILE_END = 0xB500                   # page 15 (0xE000..0xF000) and Panchina's kits (0xF000..0x11000); dormant until a consumer
S7SWAP_AT = 0x11100                     # 4.2 S7 season-end swap builder (s7swap.c, Shaved; MC 13/11) + the registry library's
S7SWAP_END = 0x15200                    # one copy (sr_reg_season, sr_wmap_*: the import in SREG2 calls it here), pages 18-20 (MC 13/11: 0x14000, WSITES with the code);
# (MC 13/11: 0x15000, CF_ST + s7_home_word; obj4 0x14000..0x15000 was free; the next free obj4 room starts at 0x15000)
                                        # linked only with a registry shape (sreg.shape(), = GP_S7)
assert SWEFILE_END <= S7SWAP_AT < S7SWAP_END, 'swreg: SWEFILE_END <= S7SWAP_AT < S7SWAP_END'
OBJ1MV_AT = 0x15200                     # 4.2 obj1 relief (MC 13/11, Shaved's census): whole modules moved out of obj1's full
OBJ1MV_END = 0x16900                    # regions (237 pages frozen): winners.py (the extra pages), then instcheck + shirtedit
                                        # (the career cave); linked with the SEASON WINNERS page (worlds + gplay + extra pages)
OBJ1MV_CC = 0x15E00                     # (step 2: the career cave's shirtedit + instcheck from here; winners below it)
assert OBJ1MV_AT < OBJ1MV_CC < OBJ1MV_END, 'swreg: OBJ1MV_CC inside the band'
SETPIECE_AT = 0xB500                   # 4.2 set pieces 1+2 (setpieces.py, MC 14/11): the unused half of page 0x16 (no new
SETPIECE_END = 0xC000                  # page), linked in every build; >= SETPIECE_MIN B left (build check). MC 14/11:
                                        # +0x400 in place for set pieces §3-§5 (0x16C00 -> 0x17000), same SPB base
SETPIECE_MIN = 256                      # (MC 15/11: the release floor, as every band)
                                        # (users: setpieces.py's code, then 4.3 MODOPT.DAT after it - modopt.py, its own unit, MC 29/11)
S7GEO_AT = 0x16900                      # 4.2 Serie D geography (MC 14/11 room ruling, 42-geo-d): the geography chain's own TU (s7geo.c:
S7GEO_END = 0x17B00                     # code + neighbour table + log + the per-club coordinates), after FPORT; linked only with
                                        # GP_S7; >= 256 B left
SP_METER_AT = 0x3D400                   # (MC 17/11: the obj4 map's two test bands, one source here - spmeter.SPM_AT / SPM_END and
SP_METER_END = 0x3F400                  # difficulty.TCX_AT read them) Difficolta's M3 corner meter (SP_METER builds only; 8 KB since MC
                                        # 22/11: spmeter.LOG_AT 0x600, 43-difficolta 471c368 - the next meter feature moves LOG_AT)
DIFF_TC_AT = 0x3F400                    # Difficolta's DIFF_TC counters' page (DIFF_TC / DIFF_TRACE builds only)
DIFF_TC_END = 0x40400
DRP8D_TC_AT = 0x40600                   # (MC 19/11, test class only) drp8d linked here in DIFF_TRACE+DIFF_TC builds (43-difficolta; A1
DRP8D_TC_END = 0x41400                  #  22/11: 0x3B000..0x3B200 = TCX's overflow)
PRESS2_TC_AT = 0x41400                  # (MC 19/11, test class only) PRESS2 code + knob row in TC builds (43-difficolta; A1 22/11)
PRESS2_TC_END = 0x41C00
CDKN_AT = 0x41C00                       # 4.2 S2 knockouts (cdkn.c: the Coppa D's rounds 0-1 by the engine's sr_kn; MC 14/11, 42-cdkn):
CDKN_END = 0x43C00                      # code + const after DIFF2 (0x1A000..0x1A800, 42-drp, not merged yet), >= 256 B left at link;
                                        # its work area in swe.c's .bss (CDKN_WORK), linked only in CD_KN builds
MKTT_AT = 0x43C00                       # (MC 704 (A), test class only) MKT_TEST's probes (mkttest.c: mkt_wsnap, mkt_wvirt,
MKTT_END = 0x44000                      # mkt_test_mv, mkt_test_rc - MKT_H4 data, out of MKTLOAD): after CDKN, up to BSS_AT;
                                        # linked only in MKT_TEST builds (mkthook.test_patch), no floor
PRACTICE_AT = 0x18E80                   # 4.2 set-piece practice (Shaved, 42-practice; MC 14/11): the last 4.2 band; unlinked until 42-practice
PRACTICE_END = 0x19B00                  # is merged; 3 KB (MC 15/11, option B: +0x400 for Davide's practice fixes; the 4.3
                                        # reservations below +0x400; the release's obj4 ends inside page 0x1D); +0x200 16/11 (MC: Difficolta's
                                        # item 2, the drills' attempts / half selector ~400 B): the release chain S3C..TKUI +0x200 into page 0x1D's tail; +0x100 16/11
                                        # (MC: headroom, item 2 trimmed to 260 B = the floor) and the chain after it +0x100 again
                                        # (TKUI ends 0x1D700, OBJ4_PAGES still 0x1E), the 4.3 reservations +0x200 (unlinked)
S3C_AT = 0x19B00                        # 4.2 S3 step 2 (MC 15/11): cuprule.c, the Serie C play-off's cup place (C.U. 209/A) - ONE implementation, a
S3C_END = 0x19F00                       # state-free leaf TU called by gplay.c and dplay.c; S3 builds only; >= 256 B left (584 B used). After FPORT2 /
                                        # PRACTICE's growth (0x1D000..0x1E400, the Integratore's merges); the 4.3 chain starts at 0x1E800 (MC 15/11)
MKTHOOK_AT = 0x26100                    # 4.3 reservations only (MC 14/11: sizes 6 KB + 4 KB + 4 KB; MKTHOOK 0x1300 from 16/11 (Mercato 4289 B + floor), final addresses at 4.3 start, after
MKTHOOK_END = 0x27A60                   # the last 4.2 band): the CPU market's exe hooks (mkthook.c), then MKTLOAD (the .MKT load half),
MKTLOAD_AT = 0x27A60                    # then MKTAGE (Mercato CPU); unlinked in 4.2 (the unlinked bands go last, so a release never
MKTLOAD_END = 0x28C00                   # carries an empty page for them). DIFF2 0x1A000..0x1A400 + SPX 0x1A400..0x1A800 stay free
MKTAGE_AT = 0x28C00                     # here for 42-drp / 42-sp (their swreg lines are taken verbatim)
MKTAGE_END = 0x2D800                    # (MC 27/11 43-mktx: MKTHOOK 0x1300 -> 0x1B00 (Mercato's buy/sell items), MKTLOAD / MKTAGE +0x800, sizes kept, into the PRESS2 gap 0x2D000..0x2D800, so MKTAGE ends AT STARS (MC 27/11 2nd: a reserved gap there left obj4 page 0x2D000 all-zero below the linked STARS..GPX - mkthook.check_pages, REL43g2; Difficolta's PRESS2 0x800 comes out of SPARE43 at its merge); MKTAGE's end no longer page-aligned: every linker uses the ceiling form; 42-bssat 17/11: FPML measured 0x1A00 -> the 4.3 block +0x200, then DRP8D 0x400 -0x100; its end kept page-aligned: 0x4C00, never shrinks; MC 17/11: after the 4.2 release tail DRP8D..FPML, the end page-aligned, 0x3D00; MC 16/11: +0x2000 behind FRND 0x1000 + FRCH 0x1000, page-aligned, 0x3C00; MC 15/11: 0x20500 -> 0x21500, Mercato measured 0x205FB + floor + h3_team + sweep; +0x800 after TKUI;
STARS_AT = 0x2D800                      # 4.3 custom-team STARS editor (Shaved, MC 19/11: after PRESS2 0x2D000..0x2D800, a 4.3
STARS_END = 0x2EC00                     #  band never linked in 4.2; >= 512 B free, code + data <= 4.5 KB; stars.py)
                                        # 16/11 Mercato: page-aligned end, -0x100 after the tail shift: check_pages wants code in the
                                        # last page, the 256 B floor wants none in a 0x100 tail - both hold only at a page end;
                                        # 16/11 MC: +0x200 behind S6 (now 4.2), the end page-aligned at 0x23000: 0x2D00, room for the H3-cache sweep)
MKT_RELEASE = ('MKTHOOK', 'MKTLOAD', 'MKTAGE')   # 43-mktbin-rb only (MC 16/11): in a build that links the CPU market
                                        # (build.log: mkt_loaded) obj4check classes these 4.3 bands as release bands (256 B floor);
                                        # 42-int has no such line (unlinked there); since 4.2 (42-bssat) DRP8D is a 4.2 release band before them
GPLX_AT = 0x1A200                       # 4.2 GPLX "gplay overflow" (MC 15/11, obj1-room.md): gplx.c (gplay.c code out of the full
GPLX_END = 0x1A500                      # gplay pages: the supercups' sc_rule); a RELEASE band, >= 256 B left; temporary address after
                                        # the MKT reservations and R17 (0x22000..0x22400, Panchina), packed at the rc freeze
SESTRIP_AT = 0x1A500                    # 4.2 row 32 B1 (MC 15/11): shirtedit's number strip (se_supd / se_sshow / se_soff + buffer +
SESTRIP_END = 0x1A800                   # verb), out of OBJ1MV (A+B left 32 B there); temporary after Motore's GPLX, packed among
                                        # the release bands at the rc freeze; >= 256 B left (asserted in shirtedit.patch)
R17_AT = 0x19F00                        # 4.2 row-17 hint (r17.py, Panchina; MC 15/11): a RELEASE band, 1 KB, floor >= 256 B; this address is
R17_END = 0x1A200                       # TEMPORARY (right after the MKT size reservations): the rc-freeze packing moves it in among the release bands
DIFF2_AT = 0x17B00                      # 4.2 the difficulty family's overflow band (MC 14/11, after S7GEO 0x19000..0x1A000):
DIFF2_END = 0x18300                     # W1's cover role (w1_cov) now, set pieces §4-§5 if SETPIECE runs short; linked
DIFF2_MIN = 128                         # whenever the OPTIONS rows are; >= DIFF2_MIN B left at link (asserted)
DIFF2_SPLIT = 0x17F00                   # MC 14/11 split: DIFF2_AT..DIFF2_SPLIT = difficulty's code (link limit DIFF2_SPLIT - 128),
SPX_AT = DIFF2_SPLIT                    # SPX_AT..SPX_END = setpieces' overflow (its own unit, PC-relative from SPB: ARCADE fouls,
SPX_END = DIFF2_END                     # the §3 sideways steer, §4 takers); each side >= 128 B left on the release shape
assert DIFF2_AT < DIFF2_SPLIT == SPX_AT < SPX_END == DIFF2_END, 'swreg: DIFF2 | SPX split (MC 14/11; one block since the 4.2 freeze)'
S7_ORIG_SZ = 0x2C000                    # 4.2 S7: s7swap.c's ORIG buffers in swe.c's .bss (shaped builds only; MC 13/11):
                                        # the two league files as read (Italy: 102 = 100 records, 144 = 162: 179212 B;
                                        # s7swap.py asserts they fit)
SREG2_AT = 0x1A800                      # 4.2 N7 piece 4 / 42-s7import (MC 15/11): the old-save import (sreg.py patch_import:
SREG2_END = 0x1C900                     # sreg2.c + sreg_import.c at -Oz, ~7.5 KB + 256 floor (0x2100 since 16/11: +0x100 at its tail for
                                        # s7trap's nearest-group import, 432 B, 52 B left before); was the one page 0xB000..0xC000,
                                        # too small); only in a shaped S7 build. A release map band (obj1-room.md), packed at
                                        # the rc freeze
TKUI_AT = 0x1C900                       # 4.2 takers UI (MC 15/11, Difficolta): the TIRATORI page, the in-match CHI TIRA, the practice
TKUI_END = 0x1DD00                      # picker; a RELEASE band (0x1400: MC 15/11 +0x800; +0x200 16/11 with PRACTICE, same size, takers A1 playMatchMenu copy 1639 B + A2 TIRATORI
                                        # page ~2 KB) right after SREG2; its linker adds OBJ4_PAGES in ceiling form (-(-swreg.TKUI_END //
                                        # 0x1000) = 0x1E); the 4.3 MKT reservations follow it
assert UPRIZE2_END <= CONTI4_AT, 'uprize part 2 would cross conti / ST'   # (4.2: bands never cross)
assert CONTI4_END <= ST_AT, 'conti data would cross ST'
NAMEFIT_AT = 0xC500                     # 4.2 names-fit (namefit.py, Marco (b) step 2: menu names by pixels; MC 12/11): page 13
NAMEFIT_END = 0xC900                    # between slow (its link limit NAMEFIT_AT) and trial; code + 16 x 24 B row buffers
TRIAL_AT = 0xC900                       # 4.2.x trial players T1+T2 (trial.py's code, out of obj3: MC 12/11, REL42i13 IT obj3
TRIAL_END = 0xCF00                      # 112 B): page 13 between slow (SLOW_AT, link limit TRIAL_AT) and the shirtbox (BOX_AT)
BOX_AT = 0xCF00                         # 4.2 shirtbox (Marco's lit number box, shirtedit se_unsh): obj4's 13th page top,
BOX_END = 0xD000                        # slow's page (SLOW_AT 0xC000, its code below BOX_AT); Mercato CPU's T3 from 0xD000 (MC 12/11)
assert SLOW_AT < NAMEFIT_AT < NAMEFIT_END <= TRIAL_AT < TRIAL_END <= BOX_AT < BOX_END <= SLOW_END, \
    'page 13: slow < namefit < trial < shirtbox'
assert SLOW_END <= T3_AT < T3_END, 'page 14: T3 above page 13'
DIFF_AT = 0xE000                        # 42-diff (difficulty + DRIBBLING, difficulty.py + buildup.py): obj4's whole
DIFF_END = 0xF000                       # page 15 (MC 12/11, option a; a future CT page goes to 0xF000+). Split:
BU_AT = 0xEC80                          # difficulty 0xE000..BU_AT, the build-up v1 BU_AT..DIFF_END. The build FAILs
BU_END = DIFF_END                       # when the release shape leaves under DIFF_MARGIN B of the page. (4.2 42-drp: 0xE900 -> 0xEC00, the PERSONALIZZATO page;
                                        # 42-bssat, MC 17/11: 0xEC80 - h3s7rl3 worst IT: difficulty 0xB24 + 256 -> 348 B left, build-up 620 B + 256 -> 276 B left)
DIFF_MARGIN = 512
assert T3_END <= DIFF_AT < BU_AT < BU_END == DIFF_END <= 0x10000, 'page 15: T3 < difficulty < build-up'
SREG_AT = 0x5100                        # 4.2 N7: the club registry's code + data (sreg.py, sreg.c), after ST, under
                                        # lrank.LR_AT (MC 10/11: the band 0x5100..0x6000); linked only with a shape
SREG_DIV_AT = 0x4600                    # 4.2 N7: sreg.c's SREG_DIV (SR_REG_CLUBS bytes, 0x4600..0x4A00), above 4.1's
                                        # uprize2 (0x4000..0x42c8), under conti (CONTI4_AT 0x4B00; MC 10/11)
# (SREG2: below, after SESTRIP - 42-s7import moved it out of 0xB000..0xC000, MC 15/11)
KITS_AT = 0xF000                        # 4.2 kits (kits.py, Panchina; MC 12/11): K2 keepers + R1 referee code and the
KITS_END = 0x11100                      # sprite masks on obj4's 16th page (end asserted <= 0x10000), the KEEPKIT table
                                        # (128 x 24 B, zero-filled) on the 17th
KITS_PAGE16_END = 0x10000               # (code + masks; the 17th: KEEPKIT.DAT's 'KKST' block, table and kk_* code, MC 13/11)
KITS_NOX_AT = KITS_END - 0x20            # (4.2, MC 16/11: kitcolors' SEMPRE stubs of a build without the career cave,
                                        #  written by kits.patch; page 17's KEEPKIT code ends below it)
assert T3_END <= globals().get('DIFF_END', KITS_AT) <= KITS_AT < KITS_PAGE16_END < KITS_NOX_AT < KITS_END, 'kits: above T3 and the difficulty band'
DRIB1V1_AT = 0xC000                     # 42-drp (MC 14/11): the PERSONALIZZATO page's code + strings and W1, the 1-v-1
DRIB1V1_END = 0xC500                    # knob, in MATCH SPEED's parked room (page 13 under NAMEFIT_AT, its link limit);
assert DRIB1V1_AT == SLOW_AT and DRIB1V1_END == NAMEFIT_AT, 'the 42-drp band = slow\'s room (only with patch.SLOW off)'
assert (NAMEFIT_AT, TRIAL_AT, BOX_AT) == (0xC500, 0xC900, 0xCF00), 'page 13 bands (MC 14/11; 42-bssat MC 17/11: DRIB1V1 0x500 = h3s7rl3 worst IT 0x3C0 + 256, NAMEFIT moved up whole, TRIAL starts 0x100 later - 929 B left)'
# --- obj3 / obj1 layout (4.2 x3all, MC 16/11, Motore's names; NOT obj4 bands: no NAME_AT / NAME_END pairs here -
# obj4check / obj4pack take every such pair as an obj4 band) ---
OBJ3_MAX_PAGES = 48                     # the ONE limit of obj3's file pages (was the literal 32: patch.OBJ3_ARENA, buildrel.sh).
                                        # 32 was a convention, not a format limit: LE page-table entries are 4 B (no 5-bit index),
                                        # obj1 (237) / obj2 (213 pages) use the same lepatch / le / DOS/4GW paths, obj4's base
                                        # follows obj3's end (lepatch.set_base_after), the harness reads base3 at run time,
                                        # hosttest maps B3..B4 = 4 MB (diff_structural asserts no overlap)
OBJ3_LT = 0xE000                        # PINNED: obj3's chain 0..OBJ3_LT, the longtable page OBJ3_LT..OBJ3_LT + 0x1000
OBJ3_GP3 = (0xF000, 0x1F000)            # the GP3 band, obj3 pages 16-31: ALL of gplay.c (code + .rodata + .data), linked by the
OBJ3_GP3_FLOOR = 512                    # x3all move (until then OBJ3_PAGES 15: unused); >= OBJ3_GP3_FLOOR B left
OBJ1FREE_PAGES = 13                     # the last 13 of gplay's obj1 pages, FREE in place once gplay.c leaves obj1 (obj1 is not
                                        # shifted; patch.py prints the band and asserts it all-zero; a claim goes through MC)
OBJ1FREE_USE = (                        # OBJ1FREE's claimed sub-bands, in order: (name, offset from its start, length)
    ('MRECBYE', 0, 0x300),              # (MC 26/11: one table; patch.py walks it - each sub-band zero or exactly its
    ('FRVIEW', 0x300, 0x600),           #  owner's bytes, all zero past the last; the modules take their offsets from
)                                       #  here, never literals). Owner of both: Convergence (4.3) - MRECBYE mrecbye.py
                                        #  (Enzo's REGISTRO GESTIONE bye), FRVIEW frview.py (the four friendlies' view)
OBJ1FREE_SUB = {n: (o, ln) for n, o, ln in OBJ1FREE_USE}
assert all(a[1] + a[2] <= b[1] for a, b in zip(OBJ1FREE_USE, OBJ1FREE_USE[1:])) and \
    OBJ1FREE_USE[-1][1] + OBJ1FREE_USE[-1][2] <= OBJ1FREE_PAGES * 0x1000, 'swreg: OBJ1FREE_USE'
assert OBJ3_LT % 0x1000 == 0 and OBJ3_GP3[0] == OBJ3_LT + 0x1000 and OBJ3_GP3[1] - OBJ3_GP3[0] == 0x10000 and \
    OBJ3_GP3[1] // 0x1000 <= OBJ3_MAX_PAGES and OBJ3_GP3_FLOOR >= 256, 'swreg: obj3 layout (MC 16/11 x3all)'
MAGIC = b'SWRG'
VERSION = 2
HDR = 32
REC = 24
F_BASE, F_NS, F_XTRA = 1, 2, 4
M_FRIENDLY, M_PRESET, M_SEASON, M_CAREER = 1, 2, 4, 8        # M_FRIENDLY: friendly + the 3 DIY editors (GoGetTeamsForPlay)
SEASON_WORLDS = True                    # S6a (4.3, MC 15/11): the worlds have SEASON mode (M_SEASON; swe.c swe_sea_pre)
INFO = {}                               # (the last build's manifest, for the harness / host tests)


def worlds():
    """[(n, flags, menu id, first season, modes, stem, [league files], [(file, contest id)])] of this build"""
    import careerworld
    import mkseason
    ns = careerworld.NS.get('info')
    out = [(0, F_BASE | (F_NS if ns else 0), mkseason.WMENU if mkseason.W0_IDS else 0, 1996, M_FRIENDLY | M_PRESET | M_SEASON | M_CAREER, 'team', [], [])]
    for n, pks in sorted(mkseason.worlds().items()):
        root = [pk for pk in pks if 'world_cups' in pk.meta][0].meta['world_cups']
        files = [pk.files[pk.league['clubs']][0] for pk in pks]
        comps = [(pk.files[pk.league['clubs']][0], int(c['id'], 16)) for pk in pks for c in pk.comps if 'id' in c]
        flags = F_NS if ns else 0
        stem = mkseason.ns_stem(n)
        if stem != 'team':
            flags |= F_XTRA
        out.append((n, flags, mkseason.WMENU + n, root['start_year'], M_CAREER | M_FRIENDLY | (M_SEASON if SEASON_WORLDS else 0),
                    stem, files, comps))
    return out


def patch(p, add_ptr):
    """the manifest at obj4+REG_AT; add_ptr(off, tobj, toff) = an obj4 fixup. Returns its end."""
    import careerworld
    ws = worlds()
    ns = careerworld.NS.get('info')
    lab = careerworld.LABELS
    at = REG_AT + HDR + REC * len(ws)
    lists = bytearray()
    recs = []
    for n, flags, menu, year, modes, stem, files, comps in ws:
        assert len(files) < 256 and len(comps) < 256 and all(f < 256 and c < 256 for f, c in comps)
        fl = at + len(lists)
        lists += bytes(files)
        cl = at + len(lists)
        lists += b''.join(bytes(x) for x in comps)
        lists += bytes(-len(lists) % 4)
        recs.append((n, flags, menu, len(files), year, modes, len(comps), stem.encode(), fl, cl))
    end = at + len(lists)
    assert end <= OBJ4_END, f'world registry: {end - REG_AT:#x} B past obj4'
    base = ns['base'] if ns else 0
    p.put(4, REG_AT, MAGIC + struct.pack('<HBB', VERSION, len(ws), base) + bytes(16)
          + struct.pack('<I', len(ns['numbers']) if ns else 0) + bytes(4))
    import mainbtn
    if mainbtn.SETTING[0]:
        add_ptr(REG_AT + 28, *mainbtn.SETTING[0])
    if ns:
        add_ptr(REG_AT + 8, 1, lab['WCUR'])
    import countries
    assert countries.COMP[0]
    add_ptr(REG_AT + 12, 2, countries.COMP[0] + 4 * 254)
    if ns:
        add_ptr(REG_AT + 16, 1, ns['cworld'])
        add_ptr(REG_AT + 20, 1, ns['list_at'])
    for k, (n, flags, menu, nf, year, modes, nc, stem, fl, cl) in enumerate(recs):
        r = REG_AT + HDR + REC * k
        p.put(4, r, struct.pack('<BBBBHBB4s', n, flags, menu, nf, year, modes, nc, stem) + bytes(12))
        if ns and n:
            add_ptr(r + 12, 1, ns['rows_at'][n])
        if nf:
            add_ptr(r + 16, 4, fl)
        if nc:
            add_ptr(r + 20, 4, cl)
    p.put(4, at, bytes(lists))
    INFO.clear()
    INFO.update(worlds=ws, end=end)
    print(f'exe: world registry obj4+{REG_AT:#x}..{end:#x}: worlds ' + ', '.join(
        f'{n} ({stem}, {len(files)} countries, {len(comps)} competitions)' for n, _, _, _, _, stem, files, comps in ws))
    return end
# 4.2 rc freeze (MC 15/11, obj4pack pass 1 approved: Shaved 42-obj4pack2, internal/handoff/obj4pack-REL42op1/): the release
# bands packed in map order with no empty obj4 page - the 0xB000 page (SREG2's old one) filled first, then from KITS; the
# 4.3 reservations after the last release band; the test-only bands in the test region after SP_METER / DIFF_TC (0x3B000).
# obj4 tail, MC A1 ruling 22/11 (internal/handoff/motore-fixport-plan.md "FINAL obj4 tail"; host check test_swreg_bands):
#   4.3: PRESS2 0x2D000..0x2D800 + STARS 0x2D800..0x2EC00 (43-globals), COS4 0x2EC00..0x2F200, then the 4.3 RELEASE SPARE
#   0x2F200..0x2FC00 (0xA00: the next 4.3 band takes it before anything shifts); 5.0: SWST, NTPORT, E2; TEST_REGION 0x38000.
#   MC 23/11 (kitcolours50-k0.md (c)): GKSK 0x2F200..0x2F800, KC50 0x2F800..0x2FF00, DBED 0x2FF00..0x30C00; the 5.0
#   reservations (SWST 0x30C00.., NTPORT, E2) and the test region (TEST_REGION 0x39000, CDKN ending AT BSS_AT) +0x1000.
#   MC 23/11 STYLE 0x30C00..0x31400 (Difficolta's CPU playing styles): SWST 0x31400.., NTPORT, E2 and TEST_REGION 0x39800
#   +0x800 more; the test bands packed (the PRESS2_TC..CDKN gap taken), CDKN unchanged 0x3E000..BSS_AT.
#   MC 24/11 DBSC 0x31400..0x32000 (0xC00: the DB editor screen, obj3 chain min 368 B on 43-int 0c5a94c): SWST 0x32000..,
#   NTPORT, E2, TEST_REGION 0x3A400 and every test band +0xC00 (A1D); BSS_AT 0x40000 -> 0x41000 (CDKN 0x3EC00..0x40C00).
#   MC 24/11 (2nd) DBSC 0x31400..0x32C00 (0x1800: step 4b + import/export + pid + cap 2048): SWST 0x32C00.., NTPORT, E2,
#   TEST_REGION 0x3B000 and every test band +0xC00 more (A1E); BSS_AT 0x41000 -> 0x42000 (CDKN 0x3F800..0x41800).
#   MC 27/11 43-mktx (A1M): MKTHOOK 0x1B00, MKTLOAD / MKTAGE +0x800 into the PRESS2 gap (MKTAGE ends AT STARS), STYLE 0x1000,
#   DBSC 0x1E00, HDTT 0x400 + GPX 0x500 after DBSC, SPARE43 0x34300..0x35000 (PRESS2's 0x800 from it); the 5.0 block from 0x35000 (the 5.0 line's start, 43-int sizes),
#   TEST_REGION 0x3D400 and every test band +0x2400; BSS_AT 0x42000 -> 0x44000 (CDKN 0x41C00..0x43C00, obj4 vsize +0x2000).
#   MC 29/11 P-1 (43-tmdc, (c) + A3): MKTHOOK_END = MKTLOAD_AT 0x27C00 -> 0x27A60 (MKTHOOK 0x1960, MKTLOAD 0x11A0); the
#   MKTHOOK floor 256 for 4.3 (MKTLOAD / MKTAGE floors 256 kept); not page-aligned: both are inside obj4, linked by symbol.
COS4_AT = 0x2EC00                       # 4.3 (Shaved 43-cos2): the zones module out of the full obj1 cosmetics page, 1209 B + 256 floor
COS4_END = 0x2F200                      # (zones.py's code, out of obj1's full cosmetics page, obj1 237 pages, CONVENTIONS 22; every build)
COS4_FLOOR = 256                        # >= COS4_FLOOR B left (patch.py)
CAVG_STUB, CAVG_STUB_STOP = 0x2F180, 0x2F200     # 4.3.1 (MC 6424): cavg0.py's stub (47 B) in COS4's free tail (zones.py ends 0x2F0B9, asserted in patch.py)
HEAL_STUB, HEAL_STUB_STOP = 0x2F100, 0x2F180     # 4.3.1 (MC 6478): heal.py's routine in COS4's free tail, below cavg0's stub (zones.py's end asserted in patch.py)
GKSK_AT = 0x2F200                       # 4.3 keeper skills, the engine side (gkengine.py, Difficolta, backlog-43 row 61): the first
GKSK_END = 0x2F800                      # 0x600 of the 4.3 RELEASE SPARE (~760 B code + 304 B entries/rows + floor 256); GKSK=1 builds only (MC 23/11 OK; spare left 0x2F800..0x2FC00)
assert COS4_END == GKSK_AT < GKSK_END <= 0x2FC00, 'swreg: GKSK right after COS4'
KC50_AT = 0x2F800                       # 4.3 50 kit colours (Shaved, MC 23/11 kitcolours50-k0.md ruling (c)): kc_collect / kc_alloc /
KC50_END = 0x30400                      # kc_conf / MAP / pk_pal / the pitch remap / editors / the G1 save guard; 0xC00 (MC 28/11 re-split of
                                        # KC50 + DBED + STYLE inside 0x2F800..0x31C00, nothing outside moves; was 0x700, K2 + step 1 ~1.6 KB measured)
DBED_AT = 0x30400                       # 4.3 in-game database editor screen (Shaved, dbedit-screen-43.md; MC 23/11: STARS would keep
DBED_END = 0x31300                      # ~430 B < its 512 floor with 43-gksk); 0xF00 (MC 28/11: 2766 B used on REL43g28 + format 4 ~400 + floor; was 0xD00)
STYLE_AT = 0x31300                      # 4.3 CPU playing styles (Difficolta, MC 23/11): after DBED; 0x900 (MC 28/11: ~1009 B used IT +
STYLE_END = 0x31C00                     # floor; was 0x1000 at 0x30C00); the 5.0 block moved +0x800 with it 23/11 (+0x1800 vs A1G)
DBSC_AT = 0x31C00                       # 4.3 DB editor SCREEN (Shaved, MC 24/11: obj3 chain min 368 B on 43-int 0c5a94c, so not obj3;
DBSC_END = 0x33A00                      # (MC 27/11 43-mktx: 0x1E00, +0x600 apply-by-pid + MERGE cross-pver; STYLE 0x1000) DBED keeps loader + sidecar + overlay): 0x1800 (MC 24/11 2nd ruling: +0xC00 for 4b + import/export + pid + cap, ~1.27 KB left; SWST 0x400-aligned)
# (KC50 / DBED / STYLE / DBSC: unlinked reservations until their code; each linker raises OBJ4_PAGES in ceiling form from its own end,
#  -(-NAME_END // 0x1000), and keeps >= 512 B left at link, as TKUI / the traits bands do)
HDTT_AT = 0x33A00                       # 4.3 header tap-tap (Motore, hdtap.py; MC 26/11: HD_N=10, ~150 B + floor 256): 0x400 after DBSC
HDTT_END = 0x33E00
GPX_AT = 0x33E00                        # 4.3 GAMEPLAY extension (Motore 43-gpx: the GAMEPLAY page 2 data + MODOPT reader / writer, MC 26/11):
GPX_END = 0x34300                       # 0x500, the END of the 4.3 chain; >= 256 B left at link. SPARE43 = GPX_END..SWST_AT (0xD00; Difficolta's PRESS2 0x800 takes its start at its merge)
BENCHX_AT = 0x34B00                     # 4.3 bench code out of obj3 (Panchina: bx_* of 43-frbench-fix + 43-subinfo; MC 27/11 obj3 collision: IT obj3 at the 256 floor
BENCHX_END = 0x35000                    # after 52c7848): 0x500, the top of SPARE43 (PRESS2 keeps 0x34300..0x34B00); RELEASE class; >= 256 B left at link
PASSES_AT = 0x34300                     # 4.3 receiver unlock (Difficolta, Marco 18/11; unlock.py, the slim step-2 rule): MC 29/11: PRESS2's 4.3
PASSES_END = 0x34B00                    # reservation; PRESS2 needs a new band in 4.3.x/5.0. RELEASE class, >= 256 B left at link (<= 1792 B)
assert (PASSES_AT, PASSES_END) == (GPX_END, BENCHX_AT), 'swreg: PASSES = the SPARE43 gap between GPX and BENCHX'
SWST_AT = 0x35000                       # 5.0 E0 STATE port (swestate.c + its adapter, E1's registry reader swnt.c; MC 19/11; A1 22/11:
SWST_END = 0x36400                      # keeps 0x1400, after the 4.3 bands; MC 23/11 STYLE: its end no longer page-aligned - linkers use the ceiling form)
NTPORT_AT = 0x36400                     # 5.0 N4 the dual job's port side (ntport.c + the NT adapter, Motore; MC 22/11), floor 256
NTPORT_END = 0x37400
E2_AT = 0x37400                         # 5.0 E2 engine (swunl + swnts + swko + swntcal + swstg = 23128 B, 50-state adb5d12; MC 22/11)
E2_END = 0x3D400
assert (GKSK_END, KC50_END - KC50_AT, KC50_END, DBED_END - DBED_AT, DBED_END, STYLE_END - STYLE_AT, STYLE_END,
        DBSC_END - DBSC_AT, DBSC_END, HDTT_END - HDTT_AT, HDTT_END, GPX_END - GPX_AT, SWST_AT) == \
       (KC50_AT, 0xC00, DBED_AT, 0xF00, STYLE_AT, 0x900, DBSC_AT, 0x1E00, HDTT_AT, 0x400, GPX_AT, 0x500, 0x35000) and GPX_END <= SWST_AT \
       and (BENCHX_AT, BENCHX_END) == (GPX_END + 0x800, SWST_AT), \
    'swreg (MC 23/11, 24/11, 27/11 43-mktx, 28/11 re-split): GKSK | KC50 0xC00 | DBED 0xF00 | STYLE 0x900 | DBSC 0x1E00 | HDTT 0x400 | GPX 0x500 back to back, SPARE43 (PRESS2 0x800) + BENCHX 0x500 to the 5.0 block at 0x35000'
# New release bands (official lines): DRP8D (42-drp8d clamp, 451 B), TAKERS (Difficolta's set-piece takers), GAMEPLAY
# (reserve: the GAMEPLAY page, gameplay-menu-design.md).
# 4.2 release tail after FRCH (MC 17/11, option X: the release bands BEFORE the 4.3 reservations, so a release obj4 never
# carries an all-zero reservation page - obj4check (a); BAND_CLASS below makes the order an assert):
DRP8D_AT = 0x21100                      # Difficolta: drp8d's clamp (w1_ip reverted 17/11: 623 B + floor = 879 -> 0x400, was 0x500; MC 16/11: 0x500;
DRP8D_END = 0x21500                     # was a 0x300 4.3 reservation at 0x27000)
FPORT_AT = 0x21500                      # 4.2 the fixture port's adapter (P2; Supercoppa Serie C in 4.2, MC 16/11: a release band): sr_port.o +
FPORT_END = 0x23500                     # port_step + the slot-4 window table + the minilg scheduler; 0x2000 (Nazionali: 6072 B used today)
FPORT2_AT = 0x23500                     # the fixture port's save: fpsave.c (sr_port_save / sr_port_load + the FP item glue), its own link
FPORT2_END = 0x24700                    # unit; 0x1200 (3429 B used + FP v2 growth + floor; MC 16/11)
FPML_AT = 0x24700                       # the Supercoppa Serie C mini-league: sr_stage closure + producer (Nazionali; 0x1800 PROVISIONAL,
FPML_END = 0x26100                      # 0x1A00: Nazionali 17/11 measured 6197 B + floor -> 459 B left; final = measured + 256, only the tail after it moves - never BSS_AT)
S6_AT = 0x1DD00                         # 4.2 S6 (16/11 MC: Davide put S6a into 4.2; right after TKUI, before the 4.3 reservations; was 4.3 S6, MC 15/11, Motore 43-s6a): s6sea.c, world SEASONs' picker, its own unit out of
S6_END = 0x1DF00                        # swe.c (-Oz, 256 B floor; 161 B on the IT release recipe); unlinked until 42-s6a
# 4.2 POSITION TRAITS (MC 16/11, Davide "nothing moves out of 4.2": internal/handoff/traits-split.md), three owners, release bands at
# the 4.2 tail after S6, empty until linked (each linker raises OBJ4_PAGES in ceiling form from its own end: 0x1F once one links):
TRHD_AT = 0x1DF00                       # Mercato: trhead.py (asm) - attacking-box headers by HEADING, WHIPPED CROSS, DF header reach (0x500: 733 B + 256 floor = 989, MC 17/11)
TRHD_END = 0x1E400
TRRB_AT = 0x1E400                       # Nazionali: trrb.c - RB / LB half out-of-position loss, same side only (0x500: families() in the exe for edited tactics, MC 17/11)
TRRB_END = 0x1E900
TRDR_AT = 0x1E900                       # Difficolta: per-player dribbling on frozen drp6 (0x300); the 4.3 reservations right after it
TRDR_END = 0x1EC00
FRND_AT = 0x1EC00                       # Motore (MC 16/11): the preseason friendlies (frpick.c + frnd + the engine part), 0x1500:
FRND_END = 0x20100                      # the old TCACHE band 0x1FC00..0x1FF00 folded in (tcache lives in obj3, its callers through
                                        # tcache.ref - the band was never used) + 0x200 from MKTHOOK (MC 16/11: Motore 4818 B linked + the 1996-97
                                        # friendlies' fr_after4 ~100 B); >= 256 B left at link
FRCH_AT = 0x20100                       # 4.2 the friendlies' player-choice page (MC 16/11 ruling, session Friends Choice): 0x1000
FRCH_END = 0x21100                      # reserved, >= 256 B left at link; the 4.3 reservations right after it
FRCH_OWN_SIZE = 0x1C00                  # (MC 17/11: FRCH's ends are DATA here, read by frchoose and patch.py, never code obj4check
FRCH_PROBE_SIZE = 0x1000                # evaluates) a build WITHOUT FRND (FRND=0, test builds) links its own pick: the interim
FRCH_OWN_END = 0x21D00                  # band FRCH_AT + FRCH_OWN_SIZE; + FRCH_PROBE_SIZE with the season-start probe (FRC_PROBE=1,
FRCH_PROBE_END = 0x22D00                # test only). With FRND linked (every release build): FRCH_END.
TAKERS_AT = 0x18300                     # 0x500 (~1 KB + floor 256)
TAKERS_END = 0x18800
GAMEPLAY_AT = 0x18800                   # 0x680 reserve (MC 15/11: Panchina ~1.1 KB + floor 256; +0x80 15/11, taken from
GAMEPLAY_END = 0x18E80                  # PRACTICE's start: 480 B free on 42-int 9749ced (used to 0x19220) -> 352 B, floor 256)
assert (GAMEPLAY_END - GAMEPLAY_AT, PRACTICE_END - PRACTICE_AT) == (0x680, 0xC80) and GAMEPLAY_END == PRACTICE_AT, \
    'swreg: GAMEPLAY 0x680 | PRACTICE 0xC80, adjacent (MC 15/11: GAMEPLAY +0x80 out of PRACTICE; 16/11 PRACTICE +0x200, then +0x100 headroom)'
assert (S3C_END - S3C_AT, R17_END - R17_AT, GPLX_END - GPLX_AT, SESTRIP_END - SESTRIP_AT, SREG2_END - SREG2_AT) == \
    (0x400, 0x300, 0x300, 0x300, 0x2100) and PRACTICE_END == S3C_AT and SREG2_END == TKUI_AT, \
    'swreg: S3C..SREG2 keep their sizes, moved +0x200 as one block (MC 16/11), between PRACTICE and TKUI'
assert 0xB000 <= SWEFILE_AT < SWEFILE_END <= SETPIECE_AT < SETPIECE_END <= SLOW_AT, \
    'swreg (4.2 freeze): the 0xB000 page: SWEFILE < SETPIECE, below SLOW'
assert (TKUI_END - TKUI_AT, -(-TKUI_END // 0x1000)) == (0x1400, 0x1E) and TKUI_END < 0x1E000 and TKUI_END == S6_AT, \
    'swreg: TKUI 0x1400 (MC 15/11 +0x800), its ceiling page 0x1E (16/11: the 4.2 chain from S3C +0x200 into page 0x1D\'s tail, MC), then S6'
assert (S6_END - S6_AT, -(-S6_END // 0x1000)) == (0x200, 0x1E) and S6_END < 0x1E000 and S6_END == TRHD_AT and MKTAGE_END == STARS_AT, \
    'swreg: S6 0x200 right after TKUI, below 0x1E000 (MC 16/11), then the traits bands; MKTAGE ends AT STARS (MC 27/11 43-mktx: no reserved gap below a linked band)'
assert (TRHD_END - TRHD_AT, TRRB_END - TRRB_AT, TRDR_END - TRDR_AT, -(-TRDR_END // 0x1000)) == (0x500, 0x500, 0x300, 0x1F) and \
    TRHD_END == TRRB_AT and TRRB_END == TRDR_AT and TRDR_END == FRND_AT and FRND_END - FRND_AT == 0x1500 and -(-FRND_END // 0x1000) == 0x21 and FRND_END == FRCH_AT and \
    (FRCH_END - FRCH_AT, -(-FRCH_END // 0x1000)) == (0x1000, 0x22) and FRCH_OWN_END == FRCH_AT + FRCH_OWN_SIZE and \
    FRCH_PROBE_END == FRCH_OWN_END + FRCH_PROBE_SIZE and FRCH_END == DRP8D_AT and MKTHOOK_END - MKTHOOK_AT == 0x1960 and \
    (DRP8D_END - DRP8D_AT, FPORT_END - FPORT_AT, FPORT2_END - FPORT2_AT) == (0x400, 0x2000, 0x1200) and FPML_END == MKTHOOK_AT and \
    (MKTLOAD_END - MKTLOAD_AT, MKTAGE_END - MKTAGE_AT) == (0x11A0, 0x4C00), \
    'swreg: TRHD 0x500 | TRRB 0x500 | TRDR 0x300 | FRND 0x1500 (TCACHE folded in, MKTHOOK -0x200) | FRCH 0x1000 | MKTHOOK 0x1960 (MC 29/11 P-1: -0x1A0 to MKTLOAD 0x11A0 for (c) + A3; MKTAGE 0x4C00 kept), the 4.2 release tail after S6 (ceiling page 0x1F once the traits link, 0x21 with FRND, 0x22 with FRCH; MC 16/11), the 4.3 reservations after it'
assert DIFF_END <= KITS_AT < KITS_END <= S7SWAP_AT < S7SWAP_END <= OBJ1MV_AT < OBJ1MV_END <= S7GEO_AT < S7GEO_END <= DIFF2_AT < \
    DIFF2_END <= TAKERS_AT < TAKERS_END <= GAMEPLAY_AT < GAMEPLAY_END <= PRACTICE_AT < PRACTICE_END <= S3C_AT < S3C_END <= \
    R17_AT < R17_END <= GPLX_AT < GPLX_END <= SESTRIP_AT < SESTRIP_END <= SREG2_AT < SREG2_END <= TKUI_AT < TKUI_END <= S6_AT < S6_END <= TRHD_AT < TRHD_END <= TRRB_AT < TRRB_END <= TRDR_AT < TRDR_END <= FRND_AT < FRND_END <= \
    FRCH_AT < FRCH_END <= DRP8D_AT < DRP8D_END <= FPORT_AT < FPORT_END <= FPORT2_AT < FPORT2_END <= FPML_AT < FPML_END <= \
    MKTHOOK_AT < MKTHOOK_END <= MKTLOAD_AT < MKTLOAD_END <= MKTAGE_AT < MKTAGE_END <= STARS_AT < STARS_END <= COS4_AT, \
    'swreg (4.2 freeze): the release bands in map order, then the 4.3 reservations (obj4pack, MC 15/11)'
assert MKTAGE_END <= COS4_AT < COS4_END <= TEST_REGION, 'swreg: COS4 after the 4.3 market reservations, before the test region'
assert TEST_REGION == SP_METER_AT < SP_METER_END == DIFF_TC_AT < DIFF_TC_END <= CDKN_AT < CDKN_END <= MKTT_AT < MKTT_END \
    <= BSS_AT, 'swreg (4.2 freeze): the test-only bands after SP_METER (0x30000..0x34000) and DIFF_TC (0x34000..0x35000); MKTT last'
# --- band classes (MC 17/11, rule 0: the zero-page rule structural) -------------------------------------------------------
# every NAME_AT / NAME_END pair is an obj4 band of one class: 'release' (linked in a release exe, or a release reserve),
# '4.3' (a reservation, unlinked in 4.2) or 'test' (test-only builds). Release bands end before any 4.3 band starts, 4.3
# bands before the test region: a release obj4 never carries a reservation's all-zero page (obj4check (a)).
BAND_CLASS_43 = ('MKTHOOK', 'MKTLOAD', 'MKTAGE', 'STARS', 'COS4', 'GKSK', 'KC50', 'DBED', 'STYLE', 'DBSC', 'HDTT', 'GPX', 'BENCHX', 'PASSES')   # (COS4: linked in every 4.3 build - 43-cos2 - but after the 4.2 tail; GKSK: GKSK=1)
# NAME.MKT's host tail (engine ABI 12, MC 28/11: HOSTX after LOAN, a TLV chain {u8 tag, u16 len, bytes} of at most
# SM_MKT_HTAIL 512 B that the engine only walks): the tags are the mod's, one registry, every tag once
# (test_mktxl_tags). An exe skips a tag it does not know and keeps it at the next save.
HTAIL_TAGS = {
    'XLIST': 1,                         # 4.3 row 113 item 3: the transfer list beyond the .CAR's 5 (u16 n + 32 words)
    'XOFFR': 2,                         # (reserved: row 113 item 4, the offers list - 5.0 if room, else 5.0.x; no 4.4)
}
HTAIL_MAX = 512
# The long transfer list's squad minimum (row 113 item 3, MC 28/11 "XL_MIN revisited"): with the market on the list holds
# max(5, min(32, squad - XL_MIN)) players. 16 = 11 + the original bench of 5, one number for every competition: selling
# every listed player leaves 16, the game's own check for a bench of 5 (ShowOrHidePlayMatchButton's
# GetNumberOfAvailablePlayers(16), benchx pm_nr); with a longer bench the places past the squad are empty, as with an
# injured or suspended player (benchx bx_next: the managed club's players end at careerNumPlayers, the rest of
# 11 + max(5, bench) zeroed, substituted, position -1). Not the named substitutes of the competition: they range 0..15
# (bench2627.json; Serie A 15 would keep Italy's list at 5).
XL_MIN = 16


def mkt_flags():
    """the C side's -D names: the host tail's tags (MKT_HT_<NAME>, MKT_HT_MAX) and XL_MIN"""
    assert len(set(HTAIL_TAGS.values())) == len(HTAIL_TAGS) and all(0 < t < 256 for t in HTAIL_TAGS.values())
    return [f'-DMKT_HT_{k}={v}' for k, v in sorted(HTAIL_TAGS.items())] + [f'-DMKT_HT_MAX={HTAIL_MAX}',
                                                                            f'-DXL_MIN={XL_MIN}u']


BAND_CLASS_TEST = ('CDKN', 'SP_METER', 'DIFF_TC', 'DRP8D_TC', 'PRESS2_TC', 'MKTT')
BAND_CLASS_50 = ('SWST', 'NTPORT', 'E2')   # 5.0 (MC 19/11): never linked in 4.2 / 4.3; after the 4.3 bands, before the test region
def bands():
    g = globals()
    return sorted((g[n], g[n[:-3] + '_END'], n[:-3]) for n in g if n.endswith('_AT') and isinstance(g[n], int) and
                  isinstance(g.get(n[:-3] + '_END'), int))
def band_class(name):
    return '4.3' if name in BAND_CLASS_43 else '5.0' if name in BAND_CLASS_50 else 'test' if name in BAND_CLASS_TEST else 'release'
_b = bands()
_rel = [b for b in _b if band_class(b[2]) == 'release']
_res = [b for b in _b if band_class(b[2]) == '4.3']
_r50 = [b for b in _b if band_class(b[2]) == '5.0']
assert all(max(e for _, e, _ in _res) <= a and e <= TEST_REGION for a, e, _ in _r50), \
    ('swreg: 5.0 bands after every 4.3 reservation, before the test region (MC 19/11)', _r50)
assert DIFF_TC_END + 0x200 <= DRP8D_TC_AT and E2_END == TEST_REGION and SWST_END - SWST_AT == 0x1400 and SWST_AT % 0x400 == 0 and \
    (NTPORT_END - NTPORT_AT, E2_END - E2_AT) == (0x1000, 0x6000), \
    'swreg (A1 22/11; MC 23/11 STYLE): TCX\'s +0x200 below DRP8D_TC; E2 ends at TEST_REGION; SWST 0x1400 (its end page-aligned until STYLE)'
_tst = [b for b in _b if band_class(b[2]) == 'test']
assert max(e for _, e, _ in _rel) <= min(a for a, _, _ in _res) and max(e for _, e, _ in _res) <= TEST_REGION <= \
    min(a for a, _, _ in _tst) and max(e for _, e, _ in _b) <= BSS_AT and BSS_AT % 0x1000 == 0, \
    ('swreg: release bands < 4.3 reservations < the test region < BSS_AT (MC 17/11)',
     max(_rel, key=lambda b: b[1]), min(_res), max(_res, key=lambda b: b[1]), min(_tst))
del _b, _rel, _res, _tst, _r50

