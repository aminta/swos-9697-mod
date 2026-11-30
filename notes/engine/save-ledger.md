# Career save room: ledger (engine step P0, 2026-11-04)

The career .CAR of a big world (World 2026-27, Europe 1984-85) keeps three things in careerworld's cache room
(CONVENTIONS 21):

- the team cache: SEL_N × 684 B;
- the trailer's main block;
- the engine block 'EN'.

`trailer.py` asserts that SEL_N × 684 + main + 'EN' ≤ SEL_ROOM. A new item costs 4 B (its id and length) plus its size.

**Measured on 406-i10j a25886a, release recipe (c/HTI10j, world5tm-403c13b), NACIONAL season-1 save:**
SEL_N 160 × 684 = 109440, main block 948, 'EN' block 15343 (25 items) → 125731 of SEL_ROOM 125824: **93 B left**.

**4.1 (41-selroom, 08/11), release recipe c/REL41sr (8dfa5ea + the room change, world5tm-403c16):** SEL_ROOM grows by
640 B (B_STAGE 0x7B000 → 0x7AE40, the gaps around the stage; B_UQ and everything after it unchanged). 109440 + 948 +
'EN' 15368 (26 items) = 125756 of SEL_ROOM 126464: **708 B left**, for S2b (the UEFA cups' earlier rounds). The gaps
allow at most +679 B: past this, move B_UQ and the tail after it, or fold gplay's items into SWC1 (4.2).
Old saves: the .CAR layout does not change and B_STAGE is a file I/O buffer only (no save stores an address into it):
the 8 archived saves round-trip byte for byte as on 8dfa5ea (test_roundtrip, fixtures p0_uru_load_sr / _srbase).
Edge case (pre-existing): a 3.0 .. 3.3.2 Europe 1984-85 save without BIGC and with 90 or fewer cached teams loads into
the game's 68400-B cache; a world career's whole 'EN' block fits there only up to 76 cached teams (75 with S2b's 'US',
290 B), past that save_trailer drops 'EN' at runtime, as before.
**4.1 S2b (Shaved, 08/11):** 'US' 182 B + 4 (the career club's UEFA cup's earlier knockout stages, line below) →
'EN' 15554 B (27 items): 522 B left. **S2b LP (Davide 08/11):** + the league phase's final table, 108 B → 'US' 290 B,
'EN' 15662 B (27 items): **414 B left**.
**4.3 'FG' (Convergence, MC 26/11):** the trailer's big cache save room at TC_CAP 155 (the FP floor), release recipe
world5tm-43 on 43-int 437a3bd: 21 B -> **13 B left** with 'FG' (4 + 4 B; 'EN' 19485 -> 19493 B). tcaudit over the 14
W5 saves of FG's runs: maxN 74, OTHER live 0, dependent 0, strays 0 (no save near 155). The 13 B are what any later
4.3 .CAR item has; everything else goes to sidecar files (NAME.MKT and the like).

| Item | B | Owner (module) | Since | What |
|---|---|---|---|---|
| GP | 2048 | gplay | 4.0 | play-off / title-group state (GP_ST) |
| GS | 1408 | gplay | 4.0 | stages (GS) |
| SS | 1542 | gplay / split | 4.0 | the career league's season bank |
| SS2 | 1542 | gplay / split | 4.0.5 | the second bank (Apertura / Clausura) |
| RI | 2332 | ripool | 4.0 | reserve pools |
| CE | 2260 | conti | 4.0.2 | the conti edition being played (4.0.6: pad bit 0 = B2 season 1, bit 1 = ED_G2 goals model) |
| CT | 196 | conti | 4.0.2 | conti holders / state |
| CD | 1032 | gplay (Coppa D) | 4.0.1 | Coppa Italia Serie D |
| SR | 470 | statespec | 4.0.3 | Brazilian states' rankings |
| SB | 32 | statespec | 4.0.3 | the states' knockout round |
| PR | 388 | (patch.py) | 4.0 | |
| BT_EXT | 409 | bigtables | 4.0 | big tables' extension (no clear) |
| XS | 386 | xtra | 4.0.2 | XTRA players bought |
| XL | 101 | xleft | 4.0.6 | XTRA players who left their club |
| CF | 260 | gplay (cupsf) | 4.0.1 | the clubs' last-season places |
| CB | 258 | gplay (cupsf, Shaved) | 4.2 rc4 | cf_italy (MC 21/11): the places of a SECOND league file (gplay.c struct cb_state: u8 season + 1 of the capture (0 = none), u8 file, u8 rank[256] as CF's). cf_cap_c fills CF with the first file seen in the season's final tables and CB with the second (S7 Italy: 102 A/B/C + 144 D); cf_build / sc_place / sc_rank / cf_last1 read the slot of the file they ask for (cf_ranks). CONDITIONAL (MC 22/11): saved only when the build's CF_TAB has twins (gplay.cf_twins / cupsf.twins non-empty: a league over two team files - the release's S7 Italy); a build without one (h2 shapes, FX fixtures) has no 'CB' and keeps its room (test_ledger `linked`, from build-it.log's twins line). All careers of such a build (as CF; not world_only); WSITES row as CF (WS_R, file at +1). 'CF' byte-identical: a save without CB loads it zeroed = no second file = the places as before. With its header 262 B: big cache room 283 -> **21 B left** at 155 teams (release recipe c/REL42cfb2, world5tm-h3s7rl3-supc, all 8 exes; EN 19213 -> 19475 B). **The 4.2 floor (MC 22/11): 21 B at TC_CAP 155** - the next item at 155 teams does not fit (fold items into SWC1 or move B_STAGE / B_UQ first, asked). trailer.py asserts the room >= 0 and prints it per exe |
| F1 | 248 | gplay | 4.0.5 | the FASE 1 page's table |
| SC | 204 | supercup | 4.0 | supercups (SC_ST: the national cups' winners / finalists + the UEFA Super Cup's SC_U). World careers only up to 4.2 (world_only); 4.3 (MC 28/11, slot-4 item 2, 43-slot4): saved in every career, so a 1996-97 career keeps the Super Cup holders' snapshot across a load (before: zeroed, the Super Cup skipped after a reload between CONTINUA and the first advance). Cost: 0 exe B, +208 B in a world-0 save (EN with up to 95 cached teams, was 96; world-0 careers cache 10..47). An older world-0 save: SC zeroed, as before |
| FG | 4 | frnd (frstep.c FR_FG) | 4.3 | the four friendlies' scores (a byte each: gf << 4 | ga, over 14 both shifted down to keep the outcome, XOR FFh: 00 = not played / an old save = '-'; 8 B with its header, paid by SEL_ROOM through bigtables.room_items since the 4.3 room flag 27/11: 21 B left at TC_CAP 155, c/R21), every world; the slot-4 friendlies view (Convergence, Enzo 25/11, MC design A 26/11) |
| FS | 12 | frnd (frstep.c FR_SV) | 4.2 rc2 | the friendlies' FR_ST copy, every world (SC is world-only; MC 21/11) |
| WN | 164 | gplay | 4.0.1 | the WINNERS page's last season |
| BU | 84 | bteam | 4.0.6 | B-team call-ups |
| SH | 66 | split | 4.0.1 | head-to-head / keep block |
| CN | 36 | gplay | 4.0.5 | the career club's last division name |
| BQ | 24 | gplay | 4.0.6 | may each B team go up |
| CC | 4 | cpucards | 4.0.6 | OPTIONS: CPU red cards / injuries |
| GI | 2 | gkinj | 4.0.6 | OPTIONS: goalkeeper injuries |
| CR | 1 | cpurefill | 4.0.6 | CPU replacements switch |
| FF | 21 | ffp (Integratore; state in finance.py FF_ST) | 4.0.6 (after I10j) | financial fair play: FF_ON, FF_BLOCK, FF_VALID (1 B each), FF_INC (the season's gates), FF_IPREV (last season's income), FF_FINE, FF_TVW (the season's TV credit share paid for the wages, left out of FFP's income) (dd each), FF_NCH (dw: the season's match charges, for the season-end wage bill). Plain bytes, no pointers, clear: an older save loads it zeroed = the rule OFF; a new career sets ON + VALID (after_new). With its header 25 B: **68 B left** on I10j + FFP |
| US | 290 | uesum (Shaved) | 4.1 S2b | RIEPILOGO's earlier knockout stages of the career club's own UEFA cup (uesum.c US_REC: u8 contest id, u8 ties per stage [play-offs, R16, QF, SF], u8 season stamp, 22 ties x 8 B - team words x / y, leg 1 / leg 2 / penalties as goals x << 4 | y, flags; then the league phase's final table: 36 team words + 36 u8 points, place order). Ties recorded at cseg_28E76's exit after every match, the table at lp36's lp_cb_gend; world_only (big worlds; 1984-85 carries a zero block). Clear: an older save loads it zeroed = the S2a page. With its header 294 B, on top of MC's 41-selroom (SEL_ROOM +640): **414 B left** |
| SWC1 | 32 | swe (engine P) | 4.1 | the engine's state: header (version, world, spec hash, season, flags, seed) + sections; grows by version |
| UP | 8 | uprize (Shaved) | 4.1 RC3 | the UEFA prizes already paid this season (uprize.c UP_ST); world-only; a save without it: zeroed = what is reached counts as paid (an older save); a new career: up_new |
| SWC1:IT | 0 dormant / 344 shaped | swe + sreg (Panchina N7) | 4.2 | SWC1's section 'IT' (not an item: inside SWC1, whose size grows by it): the club registry's identity map (sr_regsave: 12 B header + 10 bits a row; Italy 102 + 144 = 100 + 162 = 262 rows, MC 11/11: no pool rows, the 36 stand-ins off-file as in 4.1 -> 4 + 12 + 328 = 344 B). Dormant (0 B, SWC1 32) until a world has a registry shape (S7, piece 4); shaped Italy fits today's 506 B (162 left). Only World 2026-27 careers carry it (sreg.c's gate: SWC1's world byte = SREG_WORLD, the shape pack's 'world'); header +8 flags = sreg.c SREG_FLAGS (IMPORTED 1, PENDING 2, the pending import's season << 8). RI stays live for Italy on file 144 (MC 11/11, model (i): the RI row keeps its 2332 B, Italy's share 396 B); RB is dropped for Italy |
| LR | 404 | lrank (MC) | 4.2 S1.3 | the career league's head to head: one byte a pair of clubs (lrank.c LR_BLK, obj4); world-only; a save without it: void for that season |
| ST | 144 | swe / engine sr_stled.c (Panchina P6, MC A1) | 4.2 | a groups stage's state: 16 B key (season, purpose, entrants' FNV-1a) + groups + results, 8x4 2 legs (obj4+0x5000); world-only; absent = not started, redrawn |
| TR | 1 | trial (Mercato CPU) | 4.2.x | trial players: bits 0-3 the PROVA role (0 QUALSIASI, 1..8 = position 0..7, 9 NESSUNO = no trial players: 4.3), bit 4 QUALITA'+ off; all careers; a save without it: 0 = QUALSIASI with QUALITA'+ on |
| T3 | 1 | t3 (Mercato CPU) | 4.2.y | PRIMAVERA: the period code of the last youth signing (t3.c T3_ITEM: 1 + (currentSeasonNumber x 64 + week / 4) mod 255; 0 = none); all careers (not world_only); a save without it: 0 = none signed, the list open. With its header 5 B, as TR (MC's room note 12/11: 414 B of the .CAR fixed part left) |
| MKT0 | 8 | mkthook (Mercato CPU) | 4.3 (linked 26/11, 43-abi11) | the CPU market's career item (mkthook.c MktItem: u32 seed, u8 profile (0 REALISTICO, 1 TRANQUILLO), u8 on (0 off / DISATTIVATO or a pre-4.3 career, 1 on, 2 off after a refused NAME.MKT), u8 ageing (bit 0: the career option INVECCHIAMENTO SI, Davide 12/11 + 15/11; replaces the planned 1-B 'MK' row), u8 dirty). World 2026-27 careers only (world_only); after_new mkt_new / mkt_age_new, after_process mkt_loaded, after_load mkt_age_load. A save without it: on 0 = no market, ageing NO (Davide's default for careers from before 4.3). NAME.MKT's header keeps a copy of the ageing bit (SmMktHost.mk) and must agree. With its header 12 B. Paid by SEL_ROOM through bigtables.room_items (4.3 room flag, 27/11; MC 23/11: every 4.3 item from that ONE list, never from the cache): SEL_ROOM +30 = DB 10 + MKT0 12 + FG 8; measured on 43-room21 (off 43-int f2899ab), release recipe world5tm-43, all 8 exes (c/R21): **21 B left** at TC_CAP 155 (main 948, EN 19505); trailer.py refuses a 4.3 item saved outside room_items |
| DF | 1 | difficulty (Difficoltà) | 4.2 | OPTIONS row DIFFICULTY: DF_W's low byte (0 = NORMAL); all careers (not world_only); after_load df_load / after_new df_new keep the session's level as cpucards. A save without it loads NORMAL. With its header 5 B, as TR / T3 |
| DB | 6 | dbedit (Shaved; db_ovl Mercato CPU) | 4.3 (linked 24/11, cf95fc7) | the in-game DATABASE EDITOR's career flag (internal/handoff/dbedit-screen-43.md §11-§12, MC 23/11): u16 n (the career's overlay entries) + u32 FNV-1a of the entries in the career's SIDECAR file <save base>.DBE (the DBEDIT format, written at after_new before the first team read and on every career save, read on every load; the entries never live in the .CAR). n > 0 = the management record's DATABASE MODIFICATO line. All careers (not world_only). A save without it: n 0 = no overlay, no line. Sidecar missing / refused / hash != the item's: no overlay + dbo_rc, the line still shown. With its header 10 B. Paid by SEL_ROOM through bigtables.room_items (4.3 room flag, 27/11; MC 23/11: every 4.3 item from that ONE list, never from the cache): SEL_ROOM +30 = DB 10 + MKT0 12 + FG 8; measured on 43-room21 (off 43-int f2899ab), release recipe world5tm-43, all 8 exes (c/R21): **21 B left** at TC_CAP 155 (main 948, EN 19505); trailer.py refuses a 4.3 item saved outside room_items |
| SWC1:KC | 0 (10 B inside SWC1's 32) | kc50 (Shaved) | 4.3 (KC50=1) | the 50 kit colours' 'KC' (kitcolours50-k0.md §11; MC 28/11: a SECTION of SWC1, not an item - 0 B in obj1's world cave, 0 B of SEL_ROOM): the career club's 8 kit colour codes (+27..+30, +32..+35), 6 bits each, LSB first, as section 'KC' (u16 id 0x434B, u16 length 6, 6 B) in SWC1's 12 B section room after its 20 B header. **SWC1's section room is FULL (2 B left, MC 28/11): the next SWC1 section needs MC's ruling.** Written by kc_save, chained on swe_st_save's before_save slot (kc_bsave: CALL_AT retarget, 0 B); always written by a 4.3 save (the save itself holds family codes 0..10 only: kc_write). All careers. Load: kc_load, chained on careerworld's w_load_tail (kc_ltail: the trailer's LOAD_TAIL dword retargeted, a fixup only), so BEFORE tc_clamp: its walk is bounded by the cache's memory (NEWSEL SEL_CAP / the game's 100 records), not by the saved count (test_kc50_overcap: count 0xFFFF, no overrun, tc_clamp_sel unchanged, red twin). Step 1 (LoadTeamFile per distinct team file) on every load, then step 2 puts the codes back on careerTeam and its cached copies when SWC1 has the section; a code past KCOL.DAT's catalogue skips step 2 only (KC_EV 1). A save without it (4.2 or older): step 1 only |
| TK | 27 | takers (Difficolta') | 4.2 | set-piece TAKERS (TIRATORI SCELTI): the career club's 9 picks (free kicks, penalties, corners x 3) as {u8 file player index + 1 (0 none), u16 name hash}; all careers (not world_only); before_save tk_save copies the club's session entry, after_load tk_load restores it (a stale pick - index / name hash not matching - = the original taker). A save without it: no picks = the original takers. With its header 31 B: big cache room 479 -> **448 B left** (release recipe, world5tm-h3s, 42-int 9749ced) |
| GM | 5 | gameplay (Panchina) | 4.2 | OPTIONS: GAMEPLAY mask. GM_W word: 0 = PERSONALIZZATO (the default: every sub-switch acts as set), 1 = ORIGINALE (difficulty / dribbling / set pieces read GM_W at kick-off; the CPU cards / CPU injuries / keeper injuries live words CC_W, CC_I, GI_W are forced to 1 = OFF and the user's three values are PARKED in the 3 bytes after GM_W; going back restores them). All careers (not world_only); after_load / after_new keep the session's state (GM_SH, 8 B, as cc_load); a save without it loads PERSONALIZZATO with its own CC / GI. Costs 9 B of the trailer's room (4-B item header + 5). Measured 16/11 on the release recipe (buildrel.sh, world5tm-h3s7rl3): engine block EN 16656 -> 16665 B, big cache save room 104 -> 95 B left (c/REL42cel1 -> c/REL42gm2). Bits 7 of the parked bytes (values 0 / 1) are absolute switch bits: byte 2 bit 7 = RUOLI SI (4.2); RESERVED for 4.3 (MC 22/11, not a new item under the 43-globals gate, size unchanged, old saves = 0 = OFF): byte 3 bit 7 = downward header HOLD FIRE (header-hold-43-design.md), byte 4 bit 7 = keepers BY SKILLS (keeper-skills-43-design.md); byte 2 bits 4..6 = GAMEPLAY page 2 STILE AVVERSARI / OPPONENT STYLE (4.3 styles, STYLE=1 builds; MC 26/11): the row's value 0..7 (0 NO, 1 PER CLUB, 2..7 the six forced styles), absolute, old saves = 0 = NO; the parked CPU-cards value keeps bits 0..3, gm_rs writes bits 4..6 with and 8Fh / or (size unchanged) |
| FP | 2528 | fixture port (fpad / fpsave.c, MC option A) | 4.2 | the fixture port's queue + the tie in progress (fpsave.c fp_save, before_save; fpad.SAVE_SIZE = header + the ML block 8 + 112 + the sr_port section 20 + 48 x 49). World 2026-27 careers only (world_only), linked only when the build links the port (FPORT, the rc data's mini-leagues): the 4.2 release. A save without it: an empty port (fps_reset), the slot-4 tie plays as an ORPHAN. Row added 20/11 (rc1: the item had been saved since P5 without its ledger line; test_ledger caught it once HTPC2 linked the port) |

## Engine P (2026-11-06, branch p-persist off engine = trymerge cd4e54c)

**Re-measured on the 4.1 recipe** (406-omm, c/HTOMM): 'EN' 15368 B (26 items) + main 948 → **68 B left** of SEL_ROOM.

- **SEL_ROOM + 207 B** (0x4000 → 0x40CF over the cache): all the room between the stage's end and B_UQ, nothing
  moved (B_SEL + SEL_ROOM still 945 B below B_STAGE). A constant, not an old-save-trap change: old saves are
  smaller. The other way round, a save of this build can be up to 207 B bigger than a 4.1 exe's room (a downgrade, not
  supported).
- **SWC1** (swe.c, obj4, 32 B in v1): the engine's state, one 'EN' item that *grows*. Header 20 B: u16 version (1),
  u16 world (the career's world byte), u32 spec hash, u16 season (P 5: seasonPlaying at the save), u16 flags, u64 seed (0 until the steps that use
  them), then sections (u16 id, u16 length, bytes; id 0 ends). swe_st_save (engine.before_save) writes the header;
  swe_st_load (engine.after_load) keeps the save's version in SWC1_LOADED (0 = a save from before P) and starts a
  missing state. With its 4-B item header: **36 B → 239 B left** (HTP1).
- **Item flags in the trailer** (EN_ITEMS' third dword): bit 16 clear, **bit 17 grow** (a shorter saved length loads,
  the rest zeroed; a longer one is a newer build's: skipped, as before). **Load-only items**
  (engine.retire_item): read by id and size, never written; the save loops write EN_NS items, the load knows EN_N.
- **How the room comes back:** a step that takes a legacy item over (S1..S3: GP, GS, SS, SS2, CD, CF, WN, F1, CN, BQ)
  retires it (load-only, its import in swe_st_load when SWC1_LOADED is 0) and grows SWC1 by a section: its bytes + 4
  move from the item to SWC1, the item's own 4-B header comes free. **SWC1 ≤ the retired items + 239 B**; beyond
  that, a B_STAGE / B_UQ move (+~4 h, its own old-save gate), asked first.
- **The import path (P 3):** a load-only item with no old place (ITEM_AT) is read into its slot of swe.c's
  SWE_IMP (obj4 BSS, swe.imports()); swe.c sees -DIMPK_<name> (its found byte SWE_ENF[k] = trailer's EN_FOUND +
  EN_NS + k) and -DIMP_<name> (its slot). swe_st_load, on a save from before P only (SWC1_LOADED 0), runs
  swe_import: each retired item that was in the save becomes an SWC1 section (swc1_add; swc1_find reads one back).
  The step that retires an item adds its line there. A save with SWC1 never imports (its sections are the state).
- **Old saves' added items (P 3, test_roundtrip_old):** every item an archived save (3.3.6 .. 4.0.5) lacks comes in
  as zero, but SWC1 (started: version 1 + the career's world byte) and SH (a 4.0 save's split state moved in,
  sp_migrate) - asserted, so a new item with a non-zero old-save default needs its line here and in the test.
- Tier B: test_swc1.py (static image): the save, this build's load, shorter (grow) / longer / missing SWC1, a plain
  item of another length skipped, and (EN_RETIRE_PROBE=1 build) a load-only item read, never saved, imported as section 'RP' only into a save from
  before P (none from nothing, none over a save of P).

## The round trip (test_roundtrip.py, Tier B)

- **A save of the current build:** save(load(x)) = x, byte for byte.
- **The archived saves, 3.3.6 to 4.0.5:**
  - They are upgraded exactly once:
    - the main block, the team cache and every item they had are unchanged;
    - only the missing items are added, with their defaults;
    - in the fixed part only the game's absolute pointers are re-based to the exe, plus 4.0's split state, which `sp_migrate` moves.
  - After that they are a fixed point.
- **Step H's "5083 of 16192 B differ":** that was a byte-offset comparison of an upgraded trailer with an older one. The added items shift the later ones; item by item, nothing changes.

## Consequences for the engine (step P)

- **SWC1 cannot fit in 93 B.** Choose one of these, or both:
  - fold legacy items into SWC1 as the engine absorbs their modules: GP + GS + SS + SS2 + CD + CF + WN + F1 + CN + BQ ≈ 9.3 KB are gplay's and become the engine's. That frees what the engine state needs, as long as it stays within their sum;
  - grow SEL_ROOM by moving B_STAGE, a change of the old-save-trap class that needs its own old-save gate (done once in
    4.1 for S2b, +640 B: the gaps are used up).
- **The rule from now on:** a new item in a 4.0.x minor gets a line here, and a P import entry when the engine starts, before its sha.

## Not save room: the default world (W-modes M1, 2026-11-04)

- **SETUP.DAT +105** (1 B, config, no .CAR room): the main menu's world switch (mainbtn). 0 = World 2026-27 (also a
  105-B file: a fresh install, INSTALL.EXE, the patcher's factory file), 1 = the 1996-97 game, 2 = Europe 1984-85; a
  value the build has no world for reads as 0.
- The game reads SETUP.DAT whole into setupDatBuffer: +105 is the first of 6 padding bytes nobody references, so a
  106-B file is safe for every exe, the original included. controls' SAVE now writes 106 B and keeps it.
- The registry header's +28 (swreg v2) points at it, for the W-modes pickers.

## Not save room: the DIY contest's world, block 'WM' (W-modes M2, 2026-11-05)

- **A .DIY file's tail** (4 B, no .CAR room, no 'EN' item): `'W' 'M'`, u8 length (1), u8 the contest's world (swreg's
  world number: 4 = Europe 1984-85, 5 = World 2026-27). Mixing A: one career world per contest, plus the 1996-97 game's
  clubs. A contest of 1996-97 clubs alone writes no block, so its file is byte-identical to the game's.
- Written by obj4 after the game's SaveDIYFile (SaveContest's call, retargeted): the file is opened again and the block
  appended at its end. The game's own part (competitionFileBuffer .. the last 684-B record + 2) is unchanged.
- Read by obj4 after LoadDIYFile (LoadOldCompetitionMenu's call, retargeted). The block counts only when the file's
  size is exactly the game's part + 4 and the tag matches. Any other file (the game's, an older mod's, a preset) reads
  as world 0. An older exe loads a file with the block whole: the 4 B land past the last record and nobody reads them.
- Presets (.PRE) and seasons (.SEA) get no block in W-modes (engine P c, 2026-11-07):
  - **.SEA is SaveCareerFile's** (SaveContest's season branch calls j_SaveCareerFile): a season's save already carries
    the trailer and SWC1. SWC1's world is the career's byte only when the game type is a career (4); a season writes 0,
    since someLeaguesTable's byte is stale outside a career (it would be an earlier career's). A season's load already
    gives the base namespace back (engine_sea_ns: after a mixed friendly, WCUR = base).
  - **.PRE is the DIY file's body** (SavePresetCompetitionFile = SaveDIYFile, LoadPresetFile = LoadDIYFile). No preset
    of a career world exists yet, so a .PRE is never written with a block (no save hook: the file stays the game's).
    Its load goes through swe_diy_loaded (swe_pre_load_tramp at LoadOldCompetitionMenu's '.PRE' call): no 'WM' block,
    so the base namespace back. Before it, a preset loaded after a mixed friendly kept namespace 5 (engine_pre_ns).
  - When a world gets presets or seasons, their start sets the contest's world (SWE_CWORLD for a preset, then the
    preset save hook as the DIY one; SWC1's world for a season) - not before.

## Not save room: file 144's global numbers (S7-G, MC 11/11, option (i))

A club's global number indexes someLeaguesTable and leaguesTableCopy, and with them every save's table: a big
world's numbers 2000..2408 sit in the 80-record area (bigtables.LIMIT = 2409). World 2026-27 (world5tm-s1rank-int3)
leaves only 2283..2289 free, and S7's file 102 (Serie A + B + C, 256 -> 100 rows) gives up 192..347. File 144 (Serie
D 9 x 18 = 162 rows; the 36 stand-ins stay off-file, pool 253, as in 4.1) therefore takes two runs, from one function
(tools/globnum.py, `glob(pk, file, ordinal)`; `split(world)` gives the runs):

| file | ordinals | global numbers | rule |
|---|---|---|---|
| 144 (G144 = 192) | 0..155 (156) | 192..347 | run 1: the free numbers right after file 102's run (Serie D's 4.1 numbers) |
| 144 | 156..161 (6) | 2283..2288 | run 2: the lowest free numbers after the guest files (whose numbers stay 4.1's) |
| (free) | | 2289 | one spare |

- teamsCountryNumbers[144] = 192 (run 1). The exe gives run 2 through worldpool.wp_glob, the chain on
  SetTeamGlobalNumbers' store: in world 5's namespace (WCUR), ordinals >= 156 of file 144. uefacoef uc_g (team word ->
  global) does the same. In world 4, file 144 keeps its own one base.
- Refused, not worked around: no free numbers for both runs raises GlobError at the build.
- Old saves: the numbers 192..347 were Serie D's (file 102) in 4.1. 2283..2288 were free (no club, a 0 byte in
  someLeaguesTable). The old-save import re-keys the words (n7-s7-clubmap §3). The bytes someLeaguesTable keeps at
  192..347 are those of the 4.1 slots (102, 100..255), so the import must move them with the clubs (OPEN, import
  piece: not covered by S7-G).
- Dormant build (no league over two files): exe + DATA md5-identical to 42-s1rank 78fbf73.

## Not save room: the CPU market's sidecar NAME.MKT (4.3, Mercato CPU, 2026-11-12)

- **NAME.MKT** (the career's sidecar next to its .CAR, plan item 5): **0 B of the .CAR (EN items) and 0 B of the
  career cache.** Format 3 (ABI 8, 20/11; format 2 = ABI 7 still read, format 1 = ABI 6 is refused) = the engine's records as they are, little-endian:
  - header + scalars (~128 B): 'SMK1', format and rules versions, **the .CAR's FNV-1a** (the pairing, below), seed,
    season, profile, q0, drift, base_min, next_pid, np, nc, open, the 'MK' byte's copy (the ageing option; the .CAR's
    value wins; ABI 7: 1 = NO, 2 = SI, 0 refused), the FNV-1a of SmLeague's `played` bytes; **+114 nnew** (u16, ABI 7:
    the host's sm_note_new records in the open window); **+112 the mode byte** (MC 14/11): 0 = the full state, the
    only form today; a later form (e.g. compressed) gets its own value under the same format id, and a reader refuses
    a mode it does not know (engine f5fa11c, mkt.py);
  - `level_base` + `level_youth`: 8·nkeys B (sm_init's season-1 values; World 2026-27: 968 B);
  - players: **16·np B** (SmPlayer, retired ones dropped by sm_compact);
  - clubs: **Σ (32 + 4·n_c) B** (SmClub's 32-B head + its players' ids in arrival order);
  - **SmWin**: `SM_WIN_SAVE(nc, nkeys) = 32 + 2*nc + 4*nkeys + 4*43` B (window state: phase, kind, buyers, cursor,
    the half-done buyer's need cursor + count (kn, nn), wno, the PCG32 state, the buyers' order, the level caps, and
    the half-done buyer's needs, SM_NEED_MAX 43 x 4 B; format 2 / ABI 7, item 3b, MC 15/11: head 28 -> 32, +172 B for
    the needs); World 2026-27: **5,140 B**;
  - **SmSeasonEnd**: `SM_SE_SAVE(nkeys) = 8 + 4*nkeys` B (phase, cursor, the squad-value medians); World 2026-27:
    **492 B**.
  - **SmLeague** (the league driver, engine `market` milestone 8): `SM_LG_SAVE(nc) = 8 + 10*nc` B (phase, leg, legs
    played, cursor; per club the season's games / points / goal difference / goals for, 4 x i16, and the leg begin's
    XI sum, u16); World 2026-27: **22,268 B**. Lives from the first leg's begin to the season's tables; the host's
    `played` mask (which divisions the game plays itself) is not saved, it is set again on load;
  - **the week's block log** (only when a window is open mid-week): the CPU moves not shown yet, which
    `sm_note_move` undoes when the human wins (MC 12/11). Its bound is **ceil(nc/W) x 2*A_max x 16 B**, with W the
    window's weeks and A_max the profile's arrivals per window. World 2026-27: summer (W 8, A 8) **71 KB**, winter
    (W 4, A 2) **36 KB** at most; ~22 KB in a real summer week. The loader rejects a longer log (the fallback, never a
    crash);
  - **the game-origin store** (format 3 / ABI 8, engine f1d9d3a, MC 20/11): the players the game created at a CPU
    club (sm_note_game, SM_F_GAME), 42 B each = pid (4) + the game's 38-B record; count u16 at **+116**, at most
    SM_GAME_MAX 128 (**5,376 B**). A format-2 file reads as format 3 with no store entries; the store full: a dead
    entry is evicted (engine dc7d294, MC 20/11 Q2: a player out of the world, else a released one - he retires with
    it; 9863712, MC 21/11: the longest released first, ties by pid, SM_MORE back, the Mod's hgret), and only with every entry's player at a club is sm_note_game refused (7480151: SM_E_FULL, nothing made, the
    Mod's hgfull) - never a plain generated player. 128 by tools/cpumarket/gamecount.py over 20 seasons: LIVE
    (at a club) peak TestHuman2 115 / 122 / 113 (seeds 1-3; ~10x the realistic rate, the upper bound), TestHuman 11..12;
- **World 2026-27, measured** (oracle v3i realistic, seed 1; nc 2,226, nkeys 121):
  - season 1: np 60,680 -> ~1.25 MB;
  - season 19: np 65,094, 59,540 in squads -> 1,041,504 + 309,392 + 5,456 + 22,268 + ~1,100 = **~1.38 MB**;
  - maximum over 20 seasons: np 69,498 -> **~1.45 MB** (with SmLeague).
  The earlier "~120 KB" counted only a player-to-club map and was wrong.
- The players' LISTED / MOVED flags and the clubs' arrivals / sold_starters are in those records, saved as they are
  mid-window.
- Not saved: the engine's kept role lists. A loaded world sets `lst_np = 0` and the next step rebuilds them, with the
  same result.
- Packing (later, if MC wants a smaller file): an original player (pid < 60,680) needs only club + q + flags +
  fa_since (6 B, the rest is in the world's team files). That gives about 0.9-1.0 MB at season 19.
- **Pairing with the .CAR** (0 B in the .CAR):
  - The .MKT stores the FNV-1a of the .CAR bytes written at the same save.
  - At load the hook hashes the .CAR it just read. A missing .MKT, or a hash that differs, never mixes the two: the
    career loads with the market off for the season, a warning is shown, and the market restarts from the shipped
    world at the next season end (details in internal/handoff/mercato-integration.md).
- **The load half (tools/mktload.c, obj4 MKTLOAD; MC 13/11 S1/S3, MC 14/11):** by the 'MKT0' item's `on` byte - 1 =
  on: the .CAR read back (FNV-1a), NAME.MKT read into a fresh DPMI block; it becomes the market only when the whole
  file passed the engine's reader and the pairing (car_fnv, world 5, the human's club = careerTeam's, seed / profile
  = MKT0's, no league leg open or played until the league hooks set `played` again). Any refusal frees the block: the
  .CAR loads intact, the market is off, one box in the exe's language, `on` = 2. 2 = off, waiting for the career's next
  season end (mkt_restart: sm_init(seed, profile, S), `on` 1, a new pair at the next save); no box. 0 = no item (a 4.2
  .CAR): seed = its FNV-1a, profile 0 (REALISTICO), then as a refusal. A stale NAME.MKT is never deleted.

## Not save room: the S7 redraw's rule version in the registry's 'IT' flags (4.2, 42-redrawc, MC 15/11)
- **0 B.** SWC1 section 'IT' (the club registry, sr_regsave) keeps its size: the u16 flags at +8 had bits 0 IMPORTED, 1 PENDING
  and 8..15 the pending import's season. Bits **4..7 now hold the S7 redraw's rule version** (s7swap.c `S7RD_RULE_VER`, 1 = the
  frozen rule of 42-redraw 31db319: integer, 1/100 degree, isqrt((4 dlat)^2 + (3 dlon)^2), integer Hungarian, STAY 540). The season
  end writes it after every redraw; 0 = no redraw season end yet (a new career, a save from before the redraw, an import).
  Bits 2..3 stay free.
- Old saves: every save we have reads 0 there today (host test `test_s7redraw_saves`: 1074 .CAR under internal/ on 15/11, 177 with an 'IT',
  bits 2..7 all 0), so they redraw with rule 1 from their next season end.
- A save from a NEWER build (version > S7RD_RULE_VER): the season end keeps its groups (the crossers' place() only, no redraw,
  `S7RD_NEWER` 1) and never lowers the version; no refusal, no crash (`test_s7redraw_fallback`).
