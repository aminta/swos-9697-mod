# The automated test harness (tools/swostest.py) — technical guide

State: release 3.1 work, 2026-10-12. `notes/testing.md` is the work log (history, results, timings); this file is how
the harness works today and how to extend it.

## 1. What it is

A Python program that runs the real game (the IT exe under test) in a private DOSBox-X, plays it through its menus
like a player, pauses it whenever it wants to look, reads the game's memory and saves, and decides PASS / FAIL. Nobody
touches the keyboard: no window focus is needed, several runs can go at the same time.

```
python3 tools/swostest.py list                       # scenarios
python3 tools/swostest.py run [-jN] [NAME ...]       # all or some, N at a time; exit code 1 on a failure
python3 tools/swostest.py keys EXE CAR|- 'KEYS' ...  # ad-hoc key script (see the module docstring)
```

Environment: `SWOSTEST_BUILD` (dir with ITALIAN.EXE + DATA under test; else `SWOSTEST_BRANCH` = a git branch/commit to
build; else this checkout), `W8485_BUILD` (build for the 1984-85 world scenarios), `SWOSTEST_RUNS` (run dirs, default
`internal/swostest/runs`: a second suite needs its own), `TURBO=0` (real-time speed), `CORE=normal` (needed for code
breakpoints), `W84NAT_REDO=1` (remake the cached national-team saves).

## 2. How one run works

1. **Private copy.** `prepare()` copies the game (`internal/swostest/base` = c/SWOS without exes and saves) to
   `runs/<name>/SWOS`, adds the exe under test and the saves the scenario needs. `c/SWOS` is never written.
2. **Patched exe (run copy only).** `test_exe()` patches the copy: intro skipped; the menus' `call GetKey` goes to a
   *key feeder* stub on a new obj1 page. The stub types the scenario's keys one by one (scan code into keyBuffer +
   key-state flags, as the keyboard interrupt would) and waits between keys counting **GetKey calls, i.e. menu
   frames**, not seconds: loading and simulating do not eat the waits, so the same script gives the same game run.
   A special step `dump` executes `int 3`: that is a **pause**.
3. **DOSBox-X under a pseudo-terminal**, started with `-break-start`, `BPINT 3` set in its debugger, `cycles=max`,
   **turbo on** (the emulated PC runs as fast as the host allows: ~10x real time in menus). The mod's own fatal traps
   are `int 3; jmp $` too, so a crash of the game is caught as a "trap" (EIP outside the feeder page).
4. **At a pause** the runner (class `Session`):
   - dumps memory with the debugger's `MEMDUMPBIN`: all 32 MB at the first pause (to find where obj1/obj2 are in
     linear memory), then ~1 MB (feeder page + obj2) per pause, and small ranges on demand (`Result.read`);
     4.0.6+ builds have obj3 (benchx; CONVENTIONS 23), which DOS/4GW loads apart (below obj1 in DOSBox-X):
     `Result.base3` comes from an obj1 pointer into obj3, `Result.lin((obj, off))` maps any object offset, and
     benchx's variables are `Off3` offsets (`bench_switch`), so the scenarios read them the same on 4.0.5 and 4.0.6;
   - parses the current menu (`Screen`: g_currentMenu in obj2 — entries with text, invisible/disabled flags,
     left/right/up/down links, x/y/w/h);
   - writes the next keys into the feeder's script area (`SM` commands typed into the debugger), moves EIP past the
     `int 3` (`SR EIP`) and resumes (F5).
5. **Oracles**: saves written by the game (`.CAR`, parsed by `car_info`, `checkw1`), memory structures read at a
   pause (cup and group team lists, holders, flags), the outcome (pause reached / trap / timeout / DOSBox exited).
6. **Timeouts**: each Session has its own (scenario-set) timeout; `SWOSTEST_TIMEOUT_MUL=2` (or 3) scales them all when
   both Macs are saturated (load 50-250: DOSBox crawls, a dump can take minutes).
7. **Dirty RAM** (4.0.6, Davide's I8 two-row noise on the MiSTer z486): DOSBox-X starts with zeroed RAM.
   `SWOSTEST_DIRTY=5A` runs tools/dirty/DIRTY.COM before the game. It fills free conventional memory above its own
   64 KB and every free XMS block with that byte, and prints `DIRTY 5A: conv .. para, xms .. KB in .. blocks, found
   xx` into the run's DIRTY.TXT, where `found` is the block's byte before the fill. It also sets `ems=false`
   (`SWOSTEST_DIRTY_EMS=1` keeps EMS), so DOS/4GW takes XMS.
   - Measured on REL401rc3 at the first pause: 16 / 30 MB and the game's free heap hold 5Ah. The game's malloc'd
     buffers start dirty, as on real hardware.
   - What it does NOT cover: an object's BSS tail (obj2 +0xd5000.., obj3's CG_BSS) still reads 00, because DOS/4GW
     under DOSBox-X zero-fills it at load. So tail_zero's MiSTer case (REL401rc3 / 402b4 without the stub) still
     passes shirt_numbers dirty: prove BSS clearing with the in-exe fills (TAILZERO_FILL_TEST, CG_FILL_TEST) instead.
   - 4.0.6 (the I10o MiSTer panel hunt): tailzero's stub clears obj3's tail too (tail_zero checks both parts, fill 0).
     The fills take 2 hex digits (that byte) or 8 (a dword, bytes that differ as real leftovers do):
     TAILZERO_FILL_TEST = obj2's tail, TAILZERO_FILL3_TEST = obj3's (defaults to the first). A filled build is a
     test build: tail_zero FAILs on it (the negative control). E.g. TAILZERO_FILL3_TEST=A55AC33C on the I10o layout:
     the match panel (panelprobe2.py, INTER v MONZA, kick-off + two poked goals) stays clean in DOSBox-X.
8. **The shipped 12bit VHD** (MC 335, 4.3): `SWOSTEST_VHD=<a 12bit package VHD>` (e.g. the NAS's
   `Z486/media/swos9697/swos9697_mod42.vhd`) boots the game as the package ships it, in ANY scenario. The run copies
   the VHD to `<run>/C.VHD` (the source is never written) and puts this run's game into its `C:\GAME` with mtools
   (`brew install mtools`): SWS.EXE = the run's ITALIAN.EXE (the HARNESS exe: the release exe has no trap page, so
   no break is ever seen and every step times out), the build's DATA, and only the run's .CAR files (the VHD's own
   are removed). CONFIG.SYS / AUTOEXEC / RUNGAME.BAT / DOS4GW.EXE / SETUP.DAT stay the VHD's, with HIMEM + EMM386 and
   MSCDEX on the CD (IDE 2m). Then `boot c:`; the harness resumes once more at the boot-sector break (0000:7C00).
   - Under SWOSTEST_VHD a break line's selector may read `160:` (the debugger's redraw skips the '0' with a cursor
     forward), so the trap regex takes 3 or 4 hex digits there (BREAK_VHD); without the VHD it is unchanged.
   - The game writes into the VHD copy, not into `<run>/SWOS`: read a save back with `vhd_file(run, 'NAME.CAR')`.
     Checks that read `<run>/SWOS/*.CAR` fail by design.
   - `vhdprobe`: VGA start, career load (ENZO.CAR), a match day, SALVA CARRIERA MPRB, MPRB.CAR read back from the VHD
     and parsed (SWOSTEST_MEMSIZE=16: the package's PCs; SKIP without SWOSTEST_VHD). 04/12 on REL43rc1 with
     swos9697_mod42.vhd: PASS in 44 s.

## 3. Driving the game

- `press(s, screen, 'TEXT')`: finds the visible entry, computes the key path with a BFS on the menu links (skipping
  invisible entries as the game does), checks on the next pause that it is selected (a move can be taken twice),
  then fires. Every step is verified, so a dropped key is retried instead of derailing the run.
- `advance(s, stop)`: the results-only career loop Davide uses (PARTITA → VIS. RISULTATI → ESCI …): message screens,
  cup round screens, the squad screen. Special cases:
  - squad screen without VIS. RISULTATI (an injured/suspended player in the first 16): `substitute()` takes a
    frame of the screen, finds the red rows, swaps them with fit reserves (a goalkeeper for row 1). Standing rule
    (Davide, 2026-10-19): the MINIMAL line-up is the default - `substitute_min()`: an unavailable starter changes
    places with the first fit reserve the 17th row shows, nothing more (no best-reserve search, no starter brought
    back). The full selection (`SWOSTEST_LINEUP=full`: the best fit reserve of the slot's role by value, the starters
    restored when fit) only in scenarios that judge the career club's own results or strength; it cycled every
    reserve at every squad screen and was ~50-60% of a long career's pauses (world_full_arg / _eng, rc1);
  - injured goalkeeper: first the reserve goalkeeper of row 12 (the rows' positions are drawn, not menu entries);
  - the long bench (4.0.5 benchx, a bench over 5): rows 12..17 are a window on the places from 12 on, moved only by
    FIRE on the box left of row 17 (4.0.6, Marco: the name rows never scroll it; up to 4.0.5 the cursor did on rows
    12 / 17); the game swaps by place (the mark is kept while the window scrolls). So every swap goes through
    `swap_in()` / `swap_rows()`: a reserve shown on row 17 is fired FIRST, then the starter's row (rows 1..11 never
    move); a bench row only after `window_home()` (the box to window 0; `bx_window()` reads benchx's window word),
    then the box to the reserve. Up to rc14p the fixer marked the row first and came back to row 17 - the way up had
    scrolled the window back, another player went in, and careers looped for hours (world_full_eng 30/10). `substitute_min` stops as soon as VIS. RISULTATI shows (an unavailable
    bench player is left out at the kick-off), and the fixer fails after LINEUP_STUCK (3) squad screens in a row left
    by ESCI without VIS. RISULTATI. No red row but VIS. RISULTATI hidden (rc19): the first 16 places are read from
    memory (`lineup_mem`: an unmarked suspended player is fixed; no keeper in goal -> the keeper swap); a fit keeper
    and nobody unavailable = the game refuses the line-up -> an immediate FAIL ('the game refuses the line-up ...',
    rc19 world_gplay_nzchamp's NZ Grand Final), no keeper ping-pong. Scenario `bench_lineup` (BENCH_BUILD) checks the fixer and the game's swaps;
  - national team: menu without TRASFERIMENTI, PARTITA disabled until the squad is called up: `nat_callups()` adds
    players from the home leagues (enabled player rows = eligible) until "SCEGLI ALTRI 0".
- `next_season_save(s, NAME)`: season-end menu → (job offers if sacked) → CONTINUA CARRIERA → new season → save.
- `Session.poke(linear, bytes)`: writes game memory (debug switches, see §4).

## 4. Shortcuts: never wait for luck, never replay seasons

Rare events are **forced** and slow parts are **done once and saved**:

- **Debug switches poked into memory** (test run only, never in the build): the game's `dseg_17A3CE = 2` makes the
  national team of the manager's nationality offer its job at once; `dseg_C8B14` (bit per season in which a European
  national team may offer a job) set to all ones; `currentSeasonShowing` poked to start in another cycle.
  Addresses come from patterns in the exe under test (`nat_offsets`), so they follow every build and language.
- **Smallest league**: the club season before a national job is played at St. Andrews (Malta: 10 clubs, 18 matches,
  low expectations), not in a big league: the national team depends on the coach's nationality, not on the club.
- **Cached saves**: `nat_offer_save()` plays the club season once (England's offer kept, career saved at the season
  end) and keeps it in `internal/swostest/saves/<NAME>.CAR` with the exe's md5; later runs reload it. A new build
  remakes it automatically.
- **Reading at the right moment**: the season-end processing runs *after* the chairman's opinion that follows
  CONTINUA CARRIERA: read the finalists at the next career menu (`after_end`). If the manager was sacked, CONTINUA
  CARRIERA is disabled: the test enables it by a poke of the menu entry, only to let the season end run.

## 5. Scenarios (2026-10-12)

| scenario | what it proves | time |
|---|---|---|
| italy_season | Juventus 1997/98 season end: no trap, save written, next Champions Cup 16 distinct with Italian clubs | ~10 s |
| roundtrip | load/save/reload/save of a career: byte-identical | ~20 s |
| juve2_trap | known old save (E092F): the season end must not trap | ~8 s |
| world_roundtrip | world 3 (31 countries, 128 European records): two saves identical, W1 block, cups 32/32/64 | ~25 s |
| euro_draws | season end 1997/98 → 1998/99: Champions Cup holder rule, no same-country ties in rounds 1-2, both read from the cup's slot right after each draw (club in or out); the round-2 screen is info only ("screen not shown (club out)"). Red twin `EURO_DRAWS_RED=1`: round 2's first tie poked to the same team twice → FAIL | ~70 s |
| gk_view | 4.2 gkview (Frank 19/11): JUVE2F, GERMANIA 1. LIGA viewed 3x and its D.F.B. POKAL 2x from the career menu: every view the same hash (rows 0..184), the league = the same build with INFORTUNI PORTIERI OFF, GK_ROLLS / GK_HITS unchanged across the views. Red twin `GK_VIEW_RED=1` (a `GKVIEW_OFF=1` build: gk_903 rolls during the regeneration) → 'league views differ' | ~1 min |
| italy_advance | mid-season 1998/99 save → results loop with substitutions → new season → CC list | ~3 min |
| chairman_sack | 42-nosack: the game's own sacking with `Session(nosack=False)`: JUVEFIX3, the chairman's state poked to a poor result (board expects place -100, warning stage 5, timer 0; `chairman_offs`) → SEI LICENZIATO note → LA TUA CARRIERA E' FINITA + OFFERTE LAVORO → job taken, SACK1.CAR saved. Red twin `CHAIRMAN_SACK_RED=1` (nosack on): must FAIL | ~1 min |
| world8485 | Europe 1984-85: new career at Liverpool, 2 seasons (save, reload, save), checkw1 on both | ~6 min |
| world8485_nat | coach nationalities (YUG/FRG/URS/GDR in the menu); England's job (forced); call-ups at home (the world's English divisions) and abroad (the world's 32 countries); real Euro 88 qualifying groups; a national career saved mid-qualifying and reloaded (groups intact); Euro 88 = West Germany + the 7 group winners, the 8-team finals played; next cycle: Italia 90 draw (host out), the 24 (holder, host, 13 European, real others), the World Cup played, its winner becomes the holder; an East German coach gets the GDR job, squad "EAST GERMANY", call-ups from the DDR-Oberliga clubs | ~14 min (first run on a build) / ~8 min |
| classic_wc34 | 3.2 tourney pack: World Cup 1934 in CLASSIC TOURNEYS: round 1 = ties.csv, every later tie = the winners of two adjacent ties (also after replays), coin tosses, third place, final | ~30 s |
| classic_groups | 3.2 tourney pack with groups (the template, in a test build with SEASON_PACKS): 2 groups of 4, crossed semi-finals, third place, final; its round robin (5 clubs, home and away: 20 matches) | ~1 min + build |
| classic_tourneys | World Cup 1982, Mitropa Cup 1934 (real bracket also after play-offs), FA Cup 1871-72 played to the final | ~2.5 min |
| xtra_squad | extended career squads (xtra.py): new career at HAMBURG with a test DATA/XTRA.014 = 16 + 9 real players (copies of its own first 9), no invented reserves, each extra's wage 66% of his twin's, form byte untouched, 25 after save + load; HANSA ROSTOCK (no block) = 16 + 10 reserves | ~40 s |
| xtra_world30 | extended squads of the World 2026-27 (XTRA30_BUILD = the world built with TM_EXTRA=14): a career at CELLE VARAZZE (Serie D A, XTRA30_CLUB / XTRA30_PATH / XTRA30_LAST to change) starts with 30 players, slots 16..29 = its XTRA block in file order (STEFANO CHIAIA the 30th), order 0..29, wages > 0; two seasons with save + reload keep the extras | ~5 min |
| (W8485_RNG) | 4.0.5: world8485's `W8485_RNG=<6 bytes hex>` pins the game's two random generators (Rand / Rand2: seed, randXorIndex, randXorKey; rng_sites) at the career's start. Their state there follows every Rand call since the game started, i.e. DOSBox timing and the exe's load: 31/10 f1dd98f's 233 B (never executed) moved it and xtra_world30 took another season (contract not renewed, 22 players). xtra_world30 sets it by default (XTRA30_RNG, 000000000000); seasons still differ slightly between builds (emulator timing), but no longer at the start | - |
| (W8485_RNGSTEP) | 4.0.5: `W8485_RNGSTEP=<salt>` re-pins both generators at every harness pause from md5(salt:season:pause number). CareerMenu reseeds Rand from currentTick on every entry, so the start pin alone still let the exe layout choose the path (gs3 / gsOFF: CELLE VARAZZE in the play-out, contract not renewed, MODICA, 24 players). xtra_world30 sets it by default (XTRA30_RNGSTEP, 'x30'): PASS on c/REL405gs3 and c/INT405pre26 | - |
| (W8485_POKE_EARLY) | 4.3 slot-4 guard (Shaved, MC 28/11): world8485's `W8485_POKE_EARLY='o1:off:hex,o2:off:hex,...'` pokes obj1 / obj2 bytes at the team choice, right before the club's press (after W8485_RNG), so code read at the career's start sees them - e.g. sacups INT_S1[world 0] = the career club (the Intercontinental in season 1, int4_step). Logged as `[poke early]` in session.log. W8485_FILL (applied per season at the first career screen) arms state read later, e.g. the UEFA Super Cup's SC_U snapshot | - |
| xtra_market | buying players 17-30 of other clubs (XTRA30_BUILD, TM_EXTRA=14 data): CHISOLA (25) starts, the game's own market holds XTRA players (index >= 16), the home market poked with three LIGORNA extras, list + offer screens (shots), the first bought (squad +1, his name, market entry gone, sold list 'XS' = (team, 16)), save, reload (same squad, XS back), list again, match day | ~1 min |
| xtra_club_browse | the extras findable in their club (XTRA30_BUILD): LIGORNA's list in ACQ. ALTRO GIOCAT. NAZION. has the button PAG. SUCC. (entry 31), page 2 = its extras (numbers 17.., shots), the first one picked + bought from CHISOLA (squad +1, sold list, page 2 compacted, shot), a club with its block zeroed (IMPERIA, a modified XTRA file) has no button, CELLE VARAZZE (30) is refused (squad full), save + reload | ~2 min |
| kbfirst | 4.0.6 fix A (tools/kbfirst.py, Davide 04/11): a held keyboard direction beats a stick that reads off centre. No joystick (SWOSTEST_JOY=none: ReadGamePort counts g_numLoopsJoy1), the factory SETUP.DAT, then the device poked 3 and stick 1 read as held UP (numLoops 166, centre 166 / 300, min y 200: a clipped full up, no divide). DOWN held = keyboardControlFlags poked 2 (the feeder's key is released before the dump and the stick takes the cursor straight back). Menu: DOWN moves the cursor down; SWOS++'s mark poked: it stays (off there). Match (friendly, HAMBURG human = player 1): pl1Direction / the team's direction 0 -> 4, the controlled player's y grows. On the 406-i8 base it FAILs (menu y 41 -> 41, the player goes up): the original behaviour (~1.5 min) |
| xtra_cpu_refill | 4.0.6 the CPU replacements switch (tools/cpurefill.py, Davide 03/11 after Nicola's MILAN purchases) on SWOSTEST_BUILD (the release recipe, World 2026-27): a new INTER career; TRASFERIMENTI > ACQUISTA GIOCATORE: the switch (entry 8, right of ESCI) 'RIMP. CPU: INVENTATI', cr_mode 0 (the obj3 'CRFL' mark); fire -> 'RIMP. CPU: DALLA ROSA', 1. MILAN's best extra for place 11 poked onto the home market; our balance poked to 100M before each purchase (the offer is capped at it, MILAN refuses one 20% under its price); CAMARDA (place 11, A) bought through ACQ. ALTRO GIOCAT. NAZION. > SERIE A > MILAN: the CPU change list's last entry (careerForeignMarketPlayers: MILAN, index 10) = `cpurefill_pick`'s NEXT pick (the Python twin of the rule; the market one skipped), XS lists him, cr_count 1, CAMARDA in our squad; MAIGNAN (place 1, P): the goalkeeper extra. Saved (CRON.CAR), reloaded: cr_mode 1, the change list identical, MILAN's record copies in memory hold both. Then a NEW career (CARRIERA > ABBANDONA): cr_mode 0, the switch INVENTATI, CAMARDA bought -> an invented player (not one of MILAN's extras; usually a name in no data file, `cpurefill_names`: the game's generator may take first name and surname from the same player), no new XS entry, cr_count unchanged. Shots: menu_invented / menu_squad, MILAN's pages before / after / reload / invented_after | ~3 min |
| xtra_cpu_refill_labels | 4.0.6 the switch's labels, SWOSTEST_UI's exe (it / en / fr / de: SWOSTEST_BUILD a copy whose ITALIAN.EXE is that language's exe): INTER career, ACQUISTA GIOCATORE: entry 8 visible, cpurefill.TEXTS[UI] for both values, the small font's characters, <= the button's 121 px - 8, on ESCI's row right of it; shots menu_<lang>_0 / _1; it only: a real 1996-97 JUVENTUS career and a Europe 1984-85 LIVERPOOL one: the switch hidden | ~2 min |
| xtra_cpu_refill_spp | 4.0.6 the switch under SWOS++ 1.9.2.2 (SWOSTEST_UI=en, SWOSPP_BUILD = SWOSTEST_BUILD = a copy whose ITALIAN.EXE is the English release exe): INTER career, TRANSFERS > BUY PLAYER: entry 8 'CPU REPL.: INVENTED', visible; fire -> 'CPU REPL.: FROM SQUAD', cr_mode 1. No purchase (under SWOS++'s timer feed the offer's fire+right raises do not register; the promotion is the same code: xtra_cpu_refill). Shots spp_menu_0 / _1 | ~1 min |
| engine_obj4 | engine step O (CONVENTIONS 23bis): obj4 = the engine's object in the exe; DOS/4GW loads it: its header found in memory (Result.base4: 'SWOS-ENG' + self pointer), swe_init / arena / SWE_STATE pointers relocated to obj4's base, version as built, main menu up. SWOSTEST_UI=en: the same under SWOS++ 1.9.2.2 (swospp_on). Shots menu_dos4gw / menu_swospp | ~1 min |
| xtra_squad_views | a club's full squad in the squad screen (XTRA30_BUILD): VISUALIZZA MONDO > ... > SERIE A > STAT > VIS. SQUADRE > MILAN: page 1 = 16 + button PAG. SUCC. (entry 6, left of ESCI), page 2 = extras (shots), record bytes unchanged, a club with a zeroed block (PARMA) no button, the same through VISUAL. COMPETIZ. (LIGORNA), own squad afterwards normal | ~1 min |
| xtra_season | XTRA1.CAR (HAMBURG, 25) played to the season end by results (no sacking when the harness has nosack_off), next season saved: at most 32 players, the real extras still there, wages recomputed at the season start = 66% of the twins' (twins' bytes 25-37 copied in at the season end) | ~4 min |
| world_split_single | world 2026-27 (private world5tm) with the SPLITS keys (build world_split; SPLIT_BUILD reuses one): two seasons at ST. MIRREN, Scotland 33 + 5 (balance): days, matches, groups in place order, points, the career club's post-split fixtures (its group, home by the balance rule) | ~40 min |
| world_split_double | the same build at HARTBERG: Austria 22 + 10 (double round after the split) | ~40 min |
| world_split_halved | the same build at BOTOSANI: Romania 30 + 10 (6 double, 10 single, points halved rounded up, 'points before rounding' first) | ~35 min |
| world_split_h2h | the same build at PETROCUB: Moldova 21 + 10 (top 6 from half their head-to-head points; 7th-8th done) | ~40 min |
| world_split_reverse3 / _odd / _three / _none / _stages | the same build kind (all SPLITS keys) at BANGOR (NIR, reverse3), LOKOMOTIV SOFIA (Bulgaria, odd groups and rest days), VOLOS (Greece), PARDUBICE (Czech middle group stops), HIBERNIANS (Malta, 3 stages: reset, kept Opening table) | ~60 min each |
| world_odd_league | an odd-size division (ODD_BUILD, default the newest builds/w2627odd-*; ODD_TEAM, ODD_CLUBS): a season at AUCKLAND CITY (NZ 11): 22 days, 20 matches each, the next season started | ~40 min |
| world_ns | two career worlds in one exe, each with its own country namespace (build: 1984-85 + a 20-country 2025-26 test world from the private SWOS 2020 converter, FIRST_FILE=112 so its files 112-131 reuse 1984-85 numbers; XTRA hook): new careers at AEK Larnaca 2025-26 and Valletta 1984-85 (after a detour into world 5's club list) = the same team word 0x83, each with its own world's extras (XTRA.131 / XTW5.131); each save loaded after the other world's in one session: VIEW WORLD lists the right world (INGHILTERRA / ENGLAND), the season played to the end and saved, checkw1 | ~20 min |
| menu_levels_cursor | 4.0.6 (menulevels setsel, Regia 04/11): World 2026-27 (GRPA_BUILD, default builds/w2627-latest), CARRIERA 2026-27 -> SCEGLI SQUADRA -> ITALIA: SERIE D opens with the cursor on SERIE D GIRONE A, ESCI -> on SERIE D, SERIE C -> on SERIE C GIRONE A, ESCI -> on SERIE C; a career at CELLE VARAZZE, its VISUALIZZA MONDO -> ITALIA -> SERIE D: on GIRONE A, ESCI -> on SERIE D (ml_pick2); shots groups / vw_groups; IT and SWOSTEST_UI=en. Before the fix (REL406i10l): the cursor on GIRONE D / C (the levels' saved index) | ~1 min |
| menu_numbers | 3.3.4: tactics editor (MOD. TATTICA > UTN A; English MENU_PATH='EDIT TACTICS,USER_A') with LEICESTER poked to 17..32: the pitch's little numbers 12..99 are menunum's sprites 1620.., each = tens + 1 px + units of the menu's own digits (pixel-exact); screenshot | ~20 s |
| (every bench scenario) save_under | 4.0.6 MiSTer panel H1 (suroom.py): bench_sub, with the subs menu open, reads the game's save-under stack (DrawRectangle saves the back buffer under each rectangle into one region of its DOS block; the restore leaves the entry after the last one, so the table's highest end = the high-water) and FAILs when it passes the region (the live pointers [0x31684] - [0x31694] IT: 69 632 B in the original layout, 102 400 B with suroom (+32 KB)). Measured 05/11: original rows 63 432 B, formwide 70 152-70 440 B, formwide + bstrip's boxes 79 488 B; without suroom the formwide build FAILs ('save-under overflow'), the overflow wrote the next area (a 21.9 KB backup copy) and garbled the MiSTer's bottom panel after a substitution. BENCH_PANEL=1: 14 shots (1.5 s apart) after the change (<tag>panelNN). | - |
| bench_world | 4.1 panchina blocks 1-3 (tools/benchx.py): World 2026-27 build (BENCH_BUILD), a new player-coach career at CELLE VARAZZE (30 players), bx_bench poked to 15, the first match played for real ('- PARTITA -' with nop_league_int3, GIOCA PARTITA): gameMaxSubstitutes 15, the club's in-match team 26 named (11 + 15), the opponent 16 + 10 empty places, the name sprites of places 17..26 (1910.. / 1920..: 112 x 6, drawn), the bench list seen on screen; the bench cursor down to place 21 (BENCH_SUB, 12..26), down, up 6, down again (4.0.6 long dugouts: no window, bx_win stays 0) and `dugout_check` (4.0.6 two-row dugouts, Davide 03/11, dugout.py): benchY 373 (the top dugout, grown upwards: 389 - 16 x ADD) / 485, the camera at the halfway line (g_cameraY = CAM_MID - 100 = 350 +-10: both dugouts in one frame), `dugout_frame` (Davide 03/11): both dugouts whole on the screen (dugout.INK, roof cap to steps, y 352..547) and the match clock (`clock_box`: currentTimeSprite as DrawSprites places it) on the screen and off both dugouts (bx_clock: top right with the bench open), the frame = the loaded set's map (4.1 41-vandug `pitch_maps`: PITCHA-E with the long bench, `vd_check` first) but the bench sprites (the pitch found by fit), `dugout_rows`: per row (back = the coach + places 1..7 in x 27..35, front = places 8..15 in x 36..44, 3 px lower) the seated sprites end DUG_SPR (17) rows below the row's last filled seat (every place seated; BENCH_INJ's left-out places are empty seats), the other bench read in the same frame; BENCH_SUB 21 = a front-row place (the mirrored arrow), 18 = the last back-row place (exit e: he stands up in front of the front row); shot dugout; before every bench call `keeper_let_go` plays on while a keeper holds the ball (gameState 3, bench_vars GSTATE: the game's bench takes no cursor key then and the match stands still with the bench open; 03/11 tr2 runs called it on a top goal kick every time); `cam_settle` after every bench call: the bench is drawn and takes keys only once the camera is at the dugout, ~0.5 s later than with the old dugout when the ball is near the halfway line), the change made (NumSubs + 1), bx_ord = one swap in that team's half once he is on, the other half untouched; a goal poked into the record of the player who went off (now at place 21) reaches his squad record after the match; played to the career menu. SWOSTEST_MEMSIZE=8: the same in the 16-colour mode (no bench-list pixel check, no formwide subs-menu check; the save-under guard counts entries instead of bytes: EGA_FillRectangle -> cseg_98EFD copies inside video memory and keeps only 16-byte entries, two tables of 256 swapped by EGAFlip, nothing in the DOS-block region; 05/11 on m1s6: 85 IT / 83 FR, VGA 79,664 B IT / 79,488 FR of 102,400). SU_SAMPLES=n: n more dumps with the subs menu open, the highest kept. BENCH_SQUAD=2: the long lists of SQUADRA, the pre-match screen and the tactics editor (box window, marked swap while the box scrolls; 4.0.6 Marco: the name rows never scroll - down on row 17 -> the game's next entry (`wrap_reach`: ESCI / GIOCA PARTITA / ANNULL.; 4.0.6 Marco / Davide 02/11, as the original game: on the pre-match screen the player / coach line, entry 6, then down PLAY MATCH, entry 9, up back to 6 and row 17; ESCI up and UTN A / C / E left -> 6 too; entry 6 hidden by a poke (a manager): row 17 down -> 9, up -> row 17, ESCI up / UTN left -> row 17), up on row 12 -> row 11, the window kept), IT and SWOSTEST_UI=en; BENCH_VIEW=1: ViewSquad (the box only, the name rows as the game); BENCH_SAMPLE=secs: each in-match bench-cursor key through sample() (BPINT 8): a dump that never comes back gives the obj1 EIPs (02/11: such stalls were DOSBox starved under load, ~12 timer ticks in 90 s, not a game hang) 16-colour mode (SWOSTEST_MEMSIZE=8): dugout_check checks benchY and the camera only (the screen is 4 bit planes, no linear frame); a frame no pitch map fits is kept as <tag>dugout_frame.bin. Bisect knobs: BENCH_RNG=<6 bytes hex> pins both random generators at the first bench call, BENCH_DIAG=1 logs camera / benchY / the bench gating words per call, BENCH_KEYHOLD=s the cursor key's hold. 03/11: the cursor that sometimes never moved (EGA on the dynamic core, the CD original too: ega_bench_cursor) = a game bug: coming from the top half, MoveCamera's step ((delta >> 2) x 0.25 px) is 0 at 1..3 px above its target, the camera never stands still (cameraCoordinatesValid 0) and BenchCheckControls skips the keys (CD exe: camera 346 for 349, VGA). benchx's bx_camlo snaps the camera onto its target (two-row T2): ega_bench_cursor PASS on the two-row build, seeds 010203040506 / a1b2c3d4e5f6, memsize 6 / 8. DUG_OPP=1: `opp_dugout_shot` = shot <h1/h2>_both_dugouts (both benches' rows in the one frame), the second half's from play-on step DUG_OPP_K (default 40) on BENCH_HIL=1 (4.0.6 replays): an instant replay saved as a highlights scene, after the match HIGHLIGHTS played (bench 15, the name sprites) and saved / reloaded as HILB15.HIL (bench and, 4.1, the long-art bit poked off first); 4.1 41-vandug `hil_art` on both playbacks: bit 15 in pitchNumberAndType / hilPitchNumber / the VDPL log and the frame = a PITCHA-E map (the long art from the replay's own header). | ~1-3 min 4.0.6 formwide (Marco's B2, fw_rows / fw_check): every row of the subs menu and the bench list (and oppo_list's pages) with the wide geometry measured on the frame (frame span 144, one background column each side of the card, the card's shadow 1 px from the face, the name / cross gap, the right frame gap); none under SWOS++ (its own rows: formwide's hooks keep the game's x while it runs); BENCH_FWPROBE=1 books starters 2 / 3 (yellow / red, Sprite.cards) and gives starters 2 / 4 a 0x20 injury record (a steady cross) before the subs-menu shot, so the card and cross columns are on it. | BENCH_SPP=1 (Regia 05/11: a SWOS++ smoke test, SWOSTEST_UI=en): SWOS++ 1.9.2.2 installed, keys from the timer; under it press() walks one tap at a time (key:0.3) and fires on a selection still there one pause later ('fire up:0.05': its UP overwrites the latched last key), a plain fire on a grouped level (ml_pick rebuilds the list at that depth with the cursor on the same index: the UP would move it), off a dead entry (ESCI) by down / up / down (Panchina's pgrp.py); the squad / tactics window checks are left to the plain run. 04/11 (Panchina, 406-sppm): no latched last key under SWOS++ (SWOSTEST_SPP_NOLATCH), keys held SPP_HOLD (20) timer ticks, the squad screen's PLAY MATCH fire held SPP_PM_HOLD (16): under SWOS++ the long-bench squad screen takes a fire only held >= ~12 ticks (0.17 s; 4.0.5 release ~20, 4.0.5 without benches ~6-8), a shorter one is missed (the old 10/10 START / STALL); the match is played (bench, a change, the goal poke) to the career menu; the line-ups pages / name sprites are info only under SWOS++. BENCH_SPP_LATCH=1: the old latched flow. Run it WITHOUT SWOSTEST_DIRTY (Regia 05/11): with DIRTY.COM the SWOS++ timer-fed menus miss the held fire (5A, 00, EMS kept: all stall; plain bench_world keeps the DIRTY coverage) - a DOSBox-X effect to confirm on Davide's MiSTer; and alone on a Mac (load-sensitive).
| pid_order_ops | 4.3 gate, backlog-43 row 18 (tools/pidprobe.py, MC 13/11): bench_world with BENCH_SQUAD=2 on a release dir (PIDORDER_BUILD, default the suite's) under a Probe without breakpoints (snapshots of careerTeam, the team cache, currentTeam and the change list at every pause): the SQUADRA and pre-match windows with a swap past row 11, the tactics editor's swap and the match (the game's own line-up reorder; no sort control exists on these screens) change only order arrays. PASS = 0 PERMUTATION / DUPCOPY + an order change on each of the three screens + the match played; bench_world's own checks are listed, not gated. Red twin PIDORDER_RED=1: two careerTeam records swapped by a poke -> 'WHOLE-RECORD MOVE'. | ~7 min + twin 3.5 min |
| bench_world_top / bench_world_bottom | (12/11, backlog-42; named by dugout: top = the in-match top team, not checked against the fixture's home side) bench_world on a pinned career draw, the club's dugout asserted (BENCH_SIDE top / bottom: the first dugout_check's benchY, 485 = bottom): CAREER_TICK = BENCH_TICKS (top 1234: BIELLESE; bottom 4000: VALENZANA MADO, on REL42i19-en; BENCH_TICK overrides when an exe's draw moves). The career's seed is not the DOS clock: CareerInitVars (run on the club's press) sets randomSeed = currentTick (TimerProc's count, int 8), and every competition setup reseeds Rand2 from it (Randomize2: seed2 = randomSeed ^ (comp << 8 | season)), so rng_sites pokes are overwritten. `career_tick_pin` pokes currentTick before the club's press: seed = CAREER_TICK + the press's ticks (376, constant). Unpinned, the draw is still deterministic per exe + harness (3848 on i19-en in 2/2 runs 45 s apart); it moves when the harness's steps before the press change (12/11 on REL42nf0-en: DERTHONA with the old bench feed, ALESSANDRIA after 2ff5bf0). CAREER_TICK also works in plain bench_world (any pick_career(s, path, exe) caller). | ~1.5 min each |
| ega_bench_cursor | 03/11: the 16-colour bench cursor stall, game or mod: EGA_BUILD (a game folder: c/ORIGCD/SWOS = the CD ISO as it is, or a release's SWOS), DOSBox-X memsize EGA_MEMSIZE (default 8; the CD exe needs 6 or less to go to 16 colours; a release exe exits at once with 6), friendly HAMBURG v SCHALKE, both random generators pinned at kick-off (EGA_SEED), up to 10 bench calls, 3 x down on an open bench (0xb16be = 30), the cursor read. 03/11: CD original memsize 6 seeds 010203040506 / a1b2c3d4e5f6 and memsize 5 seed 0: the cursor never moves (seed 0 at 6: moves); I4 seed 0: moves. Before each call `keeper_let_go` (as bench_sub: a bench opened while a keeper holds the ball takes no key, the game's rule); each call's gameState listed. Two-row tr3 (03/11 evening): memsize 8 seeds 010203040506 / a1b2c3d4e5f6 PASS 4.1 (Integratore 08/11): each bench key only at a stoppage (gameState not 100: played on up to 60 dumps first) - the seed is poked at a wall-clock moment after the kick-off (turbo, cycles=max), so the match flow varies with the host's load (REL41s31 seed 0 gave two flows; a VD41rel run under load met no stoppage in 10 fixed-time keys, kept as internal/swostest/remote/vd41_egac); the message lists gameState at the key and after. | ~1 min |
| fin_statement | 4.0.6 finance's row on the in-season statement (tools/finance.py fi_stmt, Davide on the MiSTer: the income was credited with no row): SWOSTEST_BUILD (SWOSTEST_UI it / en / fr / de, that language's exe as ITALIAN.EXE); a new JUVENTUS career and the old save JUVEFIX3.CAR, each to the career menu after one match charge, ANDAMENTO CLUB: the label `finance.ROW[lang]` visible, font characters, within its entry, label rows apart and above CONTINUA; the row = the sponsorship x the exe's currency (lire x 2); old + total = new; the shown rows + the hidden D6B88 / bonuses = the total; screenshots `statement_new` / `statement_old` | ~1 min |
| ffp_season | 4.0.6 financial fair play (tools/ffp.py, Marco / Davide 04-05/11): a new ST. ANDREWS career (Malta, 1984-85), FFP_MODES over / off / real / oldsave: over = an FFP_FORCE=over build (the limit 0): ANDAMENTO CLUB's row (entry 22 ffp.RATIO[lang], '--' before a season; entry 23 the game's ON) above the old balance; season 1 played; at the season start the memo ffp.MEMO[lang] (raw bytes: '£', umlauts; within its rows; small font + the game's memo characters), FF_BLOCK 1, FF_FINE = half the season-end wage bill (thousands), the TV wage share (FF_TVW) counted and reset, the statement's fine row (9 / 19) and old + total = new, ACQUISTA GIOCATORE = the game's message 1; off = the switch turned OFF on ANDAMENTO CLUB (UP from CONTINUA): nothing; real = SWOSTEST_BUILD, the 40 % limit; oldsave = JUVE2F loads OFF. SWOSTEST_UI it / en / fr / de | ~4 min |
| ffp_star | 4.0.6 FFP at a big club (Davide's check): an OFFER_FORCE build of the World 2026-27 (W2627REL_DATA), a REAL MADRID career, FFP_STAR (default 1,3,6; 0 = baseline) purchases of the dearest player in ACQ. ALTRO GIOCAT. NAZION. > LALIGA > BARCELONA's list (each row's info line read; the bank poked to 500 M and put back), season 1, CONTINUA CARRIERA: the season-end W, I (FF_IPREV), over <=> FF_BLOCK, FF_FINE = half the excess; one star never sanctioned. Measured 05/11 (40 %): 0 31.9 %, 1 37.5 %, 3 40.6 % (block, fine 0.12 M) | ~5 min a case |
| stadium_versus | 4.0.6 (Davide 02/11) the stadium name on the versus screen (stadium.py), STADIUM_BUILD or the harness build (CORE=normal) + a test DATA\\STADTEAM.DAT: friendlies INTER v MILAN, FIORENTINA v ROMA (48 chars: the widest World 2026-27 name, 254 px), JUVENTUS v LAZIO (no record), INTER v MILAN from a version-2 file (33-byte names: still read); IT / EN only (the friendly menu walk); pairs of the same case because RandomlySwapTeams picks the home side; a breakpoint after VersusInit's fade-in: stadium_vs_check - the name (small font) in the text ink colours only, stadium.GAP rows under the bars' last row, centred on the title (+-1), one text line, inside the screen; no name: no title ink under the bars | ~3 min |
| stadium_world | 4.0.6 stadium names per team-file namespace (STADIUM_BUILD / BENCH_BUILD, release recipe): World 2026-27 career at ROMA, training game: STADTMW5.DAT's name on the versus screen (stadium_vs_check), STADTEAM.DAT's decoy for the same (file, ordinal) ignored | ~1 min |
| stadium_serie_d | 4.3 rc2d a Serie D club's name from the build's OWN STADTMW5.DAT (stadium_world overwrites the file): career at LASCARIS (SERIE D GIRONE A, file 144), training game: GIOVANNI SOFFIETTI on the versus screen (stadium_vs_check); red twin STADSD_TWIN: the file without that record (rc2c's) fails (STADIUM_BUILD, a release build) | ~1.5 min |
| stadium_venues | 4.0.6 neutral finals (STADIUM_BUILD, a release build with its own STADTMW5.DAT v2): World 2026-27 career at ROMA, training game; a breakpoint at st_find's end puts each case's strings into gameName / gameRound (+ currentSeasonShowing) and sets EIP back to st_find: every venue row (all 4 languages) -> its venue before the home club, wrong season / cut competition / other round -> the club, the game's '*' padding ends a string; the real strings back -> the club's name on the versus screen (stadium_vs_check; the tour: STADIUM_SHOW=k case k's venue instead, STADIUM_SHOWNAME=name that name poked into st_name; any SWOSTEST_UI incl. fr / de), the line-ups after it. All cases in one match | ~2 min |
| stadium_clublist | 4.0.6 the stadium club list (tools/stadium_tmw5_clubs.csv) against a release build's World 2026-27 data (STADIUM_BUILD, else W2627FULL): every row is that club in DATA\\TMW5.nnn (stadium.unmatched = 0), every name (clubs, venues) 1..48 characters of the game charset and at most 318 px in the small font (4.0.6 full names), DATA\\STADTMW5.DAT is there. The build itself only drops a row that is not that club (old-save builds on the released 4.0's data, world_ns's partial world) and prints the count. No DOSBox | 0 s |
| stadium_nofile | 4.0.6 (Davide 02/11: names only in World 2026-27): the build ships no DATA\\STADTEAM.DAT; friendlies INTER v MILAN with it absent, empty (0 bytes), version 1: st_find ran, no name, no title ink under the bars, the match goes on | ~3 min |
| bench_cup | 4.0.5 real benches per competition (bench2627.json + build-time fallbacks): a World 2026-27 career at RANGERS (BENCH_BUILD, BENCH_CUP_TEAM), season 1 (world8485, results only); benchx's lookup at every pre-match screen (bx_lkname / bx_lkres, W8485_HEX on obj1) logged: BENCH_CUP_WANT ('SCOZIA SCOTTISH PREMIERSHIP=9:5;SCOZIA SCOTTISH CUP=9:5') seen, no title it plays left at 5 (its UEFA qualifying tie included). bench_world: BENCH_TITLE = the title looked up at the kick-off | ~15 min |
| bench_friendly | 4.0.6 (Regia / Davide 05/11) the long bench in World 2026-27 friendlies (benchx bx_frset / bx_frpm): BENCH_FR=<cases> (default all): 'mixed' CELLE VARAZZE (Serie D, 9) - REAL MADRID (LaLiga, 12) -> 12:5, 'same' two Serie D clubs -> 9:5, 'seriea' INTER - MILAN -> 15:5 + bench_sub from place 21 (save-under guard), 'diy' = mixed with g_gameType poked 1, 'nat' ITALY - SPAIN -> the game's 2 from 5, '9697' a 1996-97 friendly -> 2 from 5; per case the pre-match bench (bx_lkres), at the kick-off gameMin/MaxSubstitutes and both in-match teams (11 + bench places: the record's 16 + the club's XTRA block, the rest empty). (B, Davide 05/11) 'mixed' / 'diy' (FR_B) also `fr_order` on the pre-match screen: the club's own order (benchx fr_find, mark 'FRTB': places 0..15 = TeamFile.playerNumbers, 16.. its XTRA players), numPlayersToShowInMenu = 16 + n, row 17 + the box shown, the box window 1..n-1, 0; a swap of row 17 (place 17) with row 2: the two places swapped, playerNumbers = the record's players in the new order (never an index >= 16), with place 12's record player poked injured (after the swap the record's 11th, on the bench on the screen) PLAY MATCH stays shown (benchx fr_a2 / fr_a1: the checks read the order; c/LB4 without them FAILs); `fr_tactics`: MOD. TATTICA (fire through the choose-tactics list), editTacticsNumPlayers = 16 + n, swap row 17 <-> row 3 and back; at the kick-off the XTRA player among the human club's starters (PlayerInfo.playerIndex), the record player he replaced on the bench. 'diycup' a real DIY cup (COMPET. PERSONAL. > COPPA, one round), '9697w' INTER - MILAN of 1996-97 picked in the 2026-27 picker -> 2 from 5 (SWE_W27 builds only, else SKIP). BENCH_BUILD = a World 2026-27 build (4.2, Regia 12/11: a build whose world registry has no world 5, e.g. the checkout's plain scenario build, gives SETUP-ERROR 'set BENCH_BUILD' for the World 2026-27 cases - never a FAIL; BENCH_FR=nat,9697,kick9697 run anywhere); BENCH_SPP=1 (SWOSTEST_UI=en, no SWOSTEST_DIRTY; run BENCH_FR=mixed,diy): a smoke test under SWOS++ 1.9.2.2 - the pre-match bench, named:used and both in-match teams, no B swaps (as bench_world's); bench_world's unlatched feed, every menu step a press() tap, a fire carried into the next menu skips that step, the DIY type screen's keys held 8 ticks (20 repeat there), PLAY MATCH held 24 / 36 / 48 ticks until it goes (36 on c/LB7en); not diycup: SWOS++'s DIY cup ROUNDS never gives 1. seriea's bench_sub calls the human's own bench (bench_sub human_key: PgDn the top team's, PgUp the bottom's, from TeamGeneralInfo.playerNumber; up to 40 calls, the cursor tried once g_inSubstitutesMenu says it is open - the game clears a bench call every frame of play, so a key lands only while play is stopped); 'seriea_top' = seriea with the human made the top team (playerNumber poked at the kick-off; BENCH_TOP=1 does the same in seriea). BENCH_DIAG: per call bench1Called / bench2Called / g_inSubstitutesMenu, shots, both TeamGeneralInfos (player / coach numbers, club, teamNumber) 4.1 (41-vandug, Marco): at every case's kick-off `vd_check` - bit 15 of pitchNumberAndType and of hilPitchNumber = gameMaxSubstitutes > 5, and benchx vd_pitch's log 'VDPL' (obj3: GMAX as ReadPitchFile ran, the bit, the load count) the same: the timing proven (the kick-off's bench, not the 5 before it) - and the kick-off frame fitted to the chosen set (`pitch_fit` over `pitch_maps`: PITCHA-E for a long bench, the game's PITCH1-5 for 5: '9697', 'nat', 'kick9697'); a bench of 5 in `dugout_check` -> `van_dugout`: benchY 389 / 485, camera y 349 +-10 (the game's 449 destination; bx_camlo's snap kept outside training), the clock not moved by bx_clock, the frame = a PITCH1-5 map. | ~1-8 min |
| bench_tap | 4.1 (Regia 06/11) the joypad's bench call (a stick / pad has no PgUp / PgDn; MiSTer players): the 'seriea' friendly (INTER - MILAN, BENCH_BUILD), both sides in turn - the human club poked the top team (playerNumber 1: player 1's tap branch), then the bottom one (player 2's). Per side and TAP_GRID (hold, gap) = 4/4 and 10/8 feeder calls: 2 openings by DOWN tapped 3 x (BenchCheckControls: the 1st tap sets subsPrevPl1/2Direction, the 2nd and 3rd count subsPl1/2TapCount to 2), no dump inside the taps; g_inSubstitutesMenu set and benchTeam (`bench_team`) = the human's TeamGeneralInfo. A try the taps do not open is checked at once with the human's own bench key: it opens -> FAIL (the taps missed a stopped moment), it does not -> play on. After each opening the own key shuts it and the next taps wait for g_cameraLeavingSubsTimer (`leave_timer`, 55 frames: BenchCheckControls skips every call while it runs) to reach 0, then TAP_LEAD (0.6 s) with no direction before the first tap (the original exe too misses 10/8 taps typed 0.05 s after a pause, 5/5); a miss counts only when play was stopped both before and after the taps (gameStatePl, gameState), else 'stopped mid-taps'. 06/11 tapprobe (Panchina): original / LB7 / RC3 open on taps alike, the tap code is the original's | ~3-6 min |
| engine_wmodes_swospp | 4.1 (Regia 05/11 + 06/11) the one-world-per-contest lock: engine_wmodes (FRIENDLY) + engine_wmodes_diy (DIY cup saved / loaded with its world) with the lock line asserted on screen (wm_lock): after INTER (2026-27) the top list and STORICO's show swe.LOCK_LINE of SWOSTEST_UI in the title bar (IT 'UN SOLO MONDO PER COMPETIZIONE', EN 'ONE WORLD PER COMPETITION', FR 'UN SEUL MONDE PAR COMPETITION', DE 'NUR EINE WELT PRO WETTBEWERB'; the text in the exe under test, fits the bar, font chars). EN: under SWOS++ 1.9.2.2 on SWOSPP_BUILD (timer feed; raw fires by spp_fire_held, wm_fire). IT / FR / DE: SWOS++ installs on ENGLISH.EXE only, so the same on SWOSTEST_BUILD without it ('SWOS++ n/a'). PASS LB7 it/en/fr/de | ~2 min |
| bench_training | 4.0.6 (Marco) a training game keeps the game's 2 from 2 (benchx bx_look skips it): a World 2026-27 career at ROMA (BENCH_BUILD, TRAIN_PATH), SQUADRA -> TRAINING (IT: PRATICA): the kick-off's gameMin / MaxSubstitutes 2 / 2, both in-match teams named in places < 16, the dugout shot (train_dugout); the training played out, then the league match: its kick-off has the real bench again (TRAIN_REAL, default 15:5, ITALIA SERIE A) | ~3 min |
| oppo_list | 4.0.6 (Davide's option b) the opponent's squad, read only, in the in-match bench menu (oppl.py): bench_world's match (BENCH_OPPL=1, release exe); UP on the coach opens it (g_subsState 5): page 0 its 11 on the pitch, DOWN its bench pages (11 a page: places 12.. not used, not sent off), UP back, nothing past either end (page / rows checked against its in-match team); FIRE / LEFT / RIGHT close it (state 0, cursor 0); both in-match teams (1704 bytes) and NumSubs unchanged; benchTeam / benchTeamGame = the bench team's own at every dump with the list open (the draw's shadow never leaks); the SWOS++ mark poked to 0B8h (what SWOS++ writes, swospp_bench) -> UP leaves it shut; every page has the opponent's name row on top (oppl_title: its frame in the list's frame colour at y 8 / 18 and the list's columns, the name's ink inside; Davide's look review); then a change as usual (bench_sub). Shots oppl_page0 / oppl_down1.. Every page also through fw_check (formwide). | ~1 min |
| bench_strip_world | 4.0.6 (Francesco) the bench info strip (bstrip.py): bench_world's match (BENCH_STRIP=1, release recipe exe); the reference = the pre-match screen's rows (the texts are one set of entries the game re-points row by row: row 17's; the box left of row 17 steps the reserves' window, every bench / reserve player through row 17, back to the first); in the match the bench cursor down through the places: per place the BSTR mirror (state 0, place, the PlayerInfo = that place's in-match player, its name) and skills / value = his squad row (names the squad rows cut short: 'M. DI BATTIS.') or, off the reference, a value with a digit + 0-3 letters (none for a keeper); FIRE on place 12: state 1, the box of the one going in (plToEnterGameIndex) and of every highlighted row (a player on the pitch, 10+ rows); 10+ boxes against the reference; both in-match teams unchanged; the SWOS++ mark poked to 0B8h: nothing drawn (shot strip_spp); then a change (bench_sub). dugout_check's pitch fit skips the strip's area (x 80..239, y < 62) in every run (the strip is in every build). IT / EN / FR / DE: SWOSTEST_UI=<l> with a build whose ITALIAN.EXE is that language's (bench_world runs ITALIAN.EXE). BENCH_SPP=1 (SWOSTEST_UI=en, alone on the Mac): nothing drawn through a whole change (the mirror's frame counters stay 0; strip_subs_menu = SWOS++'s own menu). Shots strip_b* (bench) / strip_s* (subs menu). | ~2 min |
| kits_training | 4.0.6 (Marco) SELECT KITS in a training game (kittrain.py: slots by name + team pointer): ROMA A / SQUADRA B, MAGLIE -> OK (the automatic A first / B second), SOLO PARTITA / SEMPRE hidden, the kick-off's in-match kits differ (TeamGame's worn colours), careerTeam's kits unchanged; then the league match: SELECT KITS on the club and its opponent, played | ~4 min |
| kits_s7cross | 4.3 row 116 PROOF (MC 587 / 588): the SEMPRE keeper kit (KEEPKIT.DAT v2) across an S7 crossing (UNION BRESCIA 102 -> 144), each case a NEW session loading the save: (home) a record keyed by world + HOME word is worn, KK_HCALLS > 0; (cur) RED TWIN, a record keyed by the current word is not found; (v1) a version-1 record by name is migrated once (KK_MIGR 1) and worn; (ren) careerTeam renamed after the load: still worn; (v1) the converted record holds the HOME word (MC 588 (b): no lookup before the load's restore). KS7_CASES; S7_PACK / S7_BUILD as the s7cross family |
| kits_kkv1 | 4.3 row 116 (MC 588 (c)): a version-1 KEEPKIT.DAT (4.2 / 4.3 rc1, by name) in careers with NO S7 swap: each KKV1_SAVES save loaded in a new session, two v1 records of careerTeam's name (its world + file, a decoy of the next world): the kick-off wears the right one, KK_MIGR 1, KK_HCALLS 0. Red twin KKV1_RED=1 (the decoy alone): automatic keeper. KKV1_BUILD MC 631 (2): `KKV1_KK` = a KEEPKIT.DAT the 4.3 rc1 exe wrote itself, used as it is, with `KKV1_SAVES` = rc1's save (kits_keepkit `KITS_KKCASES=uru` on `KITS_BUILD=c/REL43rc1/SWOS`; copies in internal/swostest/rc1kk-fixture): NACIONAL's SEMPRE keeper (3, 2, 2) worn, KK_MIGR 1 - PASS 06/12. |
| kits_s7kitfix | 4.3 row 116 (MC 588): KITFIX.DAT's season-end refresh across the S7 crossing: the s7cross build copied with a UNION BRESCIA record keyed by its HOME word (file 102), season 1 played (relegated 102 -> 144), the save loaded: careerTeam has the new kits. Red twin KS7KF_KEY=<hex word> (the crossed word): the old kits. S7_BUILD |
| kits_gkpage (KITS_RENAME=1) | 4.3 row 116 (MC 598): the away club renamed by a DBEDIT.EDT team-name entry (SCHALKE -> SCHALKE DBX, world 0, orig/DATA's record), the friendly against the renamed name, its keeper kit set in SELECT KITS on its own page: worn at the kick-off (kg_match by the live name). KITS_BUILD = a DBEDIT build (r116db); KITS_GKCASES=set |
| squad_numbers | 4.0.6 (Marco) editable shirt numbers on the club's squad screen (squadnum.py: shirtedit's editor there): JUVEFIX3, SQUADRA: LEFT lights row 7's number, UP = next free, typed 23 (holder swapped), ESC undoes (still on the squad screen), typed 7 + ENTER (swap, pin bit), DOWN moves, a starter <-> bench swap keeps the numbers; saved (.CAR careerTeam at 56192) + reloaded: same numbers; another club's squad (VISUAL. COMPETIZ. > SERIE A > STAT > VIS. SQUADRE > CAGLIARI): LEFT / UP / 23 change nothing. Shots squad / lit / typed23 / after / reloaded / opponent | ~1 min |
| squad_numgap | 4.0.6 (Davide 02/11, MiSTer) two-digit shirt numbers clear of the face box and the name bar (numcol.py: number column x 14, names 2 px right on the lists): a new World 2026-27 ROMA career (99, 43, 86...) on NUMGAP_BUILD (a release dir, ITALIAN.EXE = the language's exe; any SWOSTEST_UI) -> squad screen, team screen (PRATICA / TRAINING), tactics editor (MOD. TATTICA -> the first user tactic: UTN A / USER_A / UTIL A / SPIEL A): numgap_check - every row's number ink (2 / 8) keeps 1 clear column after the face box and 1 before the name bar, on all three (Davide 03/11: names +2 px on the lists); shots squad / team / tactics | ~1 min |
| edit_custom_teams | 4.0.6 (Marco) EDIT CUSTOM TEAMS looks and numbers (edteam.py): 90 MINUTES XI in the editor: FIRE on row 0's face 10 times = the ten looks in order (record byte 26 face / byte 25 bits, the button's icon each), rows 1..3 set to looks 7 / 8 / 4; the number box on order[4]: RIGHT lights it (4.0.6 RC3: the number is right of the face; et_reopen = RIGHT, LEFT, RIGHT; et_off_face before OK), UP = next free, typed 23 (holder swapped), ESC undoes, 7 + ENTER (swap, pin bit), reopen / DOWN / FIRE (look unchanged) / DOWN; OK + the save prompt (SALVA / SAVE / ENREG / SPEICH): CUSTOMS.EDT = the edited team (kept as saves/ET_CUSTOMS_<UI>.EDT). Then a friendly with the edited list (the team human: GIOCA-ALLENA's colour, A C ARTISAN the CPU): the team screen's numbers, its face icons (pixels per row: one picture per look, as many rows each - rows follow the formation), a starter <-> bench swap keeps the numbers; in the match the three players' look flags (4 / 7 / 3). Any SWOSTEST_UI (FR / DE labels: CHOISIR LES EQUIPES, MATCHS AMICAUX; DE umlaut entries = the one before ESCI). SWOSPP_BUILD (EN): the four faces only, byte 25 untouched, no match flags read. Shots editor / looks / look0..9 / lit / typed23 / after / prematch / match | ~1.5 min |
| edit_import | 4.2 (Gianfranco 14/11) EDIT CUSTOM TEAMS > IMPORT lists the default world (mainbtn mb_d0 + swe.c swe_car_pre on SELECT TEAM TO IMPORT, club teams): MONDO: 2026-27 on the main menu, IMPORT > club teams on 90 MINUTES XI = the world's list (its title's 2026-27; DE: the world's continent order), EUROPA > ITALIA > SERIE A > INTER = the 2026-27 INTER's players (the TMW5.* record), country / league bytes kept; OK + SAVE: CUSTOMS.EDT; a friendly with SQUADRE MODIFICATE, INTER human: its team screen has those players; MONDO: 1996-97: the game's list, the 1996-97 INTER (TEAM.020). Any SWOSTEST_UI; SWOSTEST_BUILD = a release dir. Shots imported / teamscreen / imported97 | ~1 min |
| squad_benchnum | 4.0.6 (Davide, RC3 on the MiSTer) a bench player's number on the long-bench squad screen: a new World 2026-27 career at CELLE VARAZZE (NUMFIX_BUILD, else the harness build; SWOSTEST_UI it / en / fr / de, that language's exe as ITALIAN.EXE), bx_bench poked to 15, SQUADRA: LEFT + 8 8 + ENTER on starter row 3, bench rows 12 / 15 (window at the top), row 12 after the box moved the window one place, row 13 after three more: only the player that row shows (careerTeam's place order + benchx's bx_sq) gets the number. RC3: with the window moved the player that many places above did (squadnum's sq_row ignored bx_sq) | ~1 min |
| edteam_right | 4.0.6 (Davide, RC3 on the MiSTer) EDIT CUSTOM TEAMS, the number reached the way it is drawn: on row 5's face RIGHT lights the number (cursor stays), 8 8 + ENTER, the next RIGHT moves to the name, LEFT back to the face, LEFT on the face opens no box. A RIGHT within DWELL (~0.3 s) of arriving on a face is a move (shirtedit's rule, as LEFT had). NUMFIX_BUILD; SWOSTEST_UI it / en / fr / de. RC3: RIGHT went to the name at once | ~15 s |
| stars_editor | 4.3 custom-team STARS editor (stars.py, backlog-43) on STARS_BUILD (else a STARS=1 harness build): EDIT CUSTOM TEAMS -> 90 MINUTES XI; entry 58 after the draw = the last row's star sprite (0x71 + level), invisible again; row 3: RIGHT on the name lights the box (cursor stays, green at x 134..161), UP UP DOWN = stars.step() each (bytes 28..32, skill sum = price), ESC = the record before the box, UP + ENTER kept, the next RIGHT moves to the kits; row 0 keeper: UP = next floor, skills unchanged; OK + SAVE: CUSTOMS.EDT = the edited team. Red twin: STARS_BUILD = a STARS-off build FAILs; panel B (FIRE on the lit box, over the first kit): skill 0 lit (yellow-green ramp), DOWN / UP = the skill, RIGHT / LEFT = stars.edit() (0..7, key kept, price = sum), ESC = the record as the panel found it, FIRE RIGHT ENTER keeps; keeper panel RIGHT / LEFT = his price; (2) stars_friendly: a friendly with the saved CUSTOMS.EDT (SQUADRE MODIFICATE, 90 MINUTES XI human v A C ARTISAN): the live team = the edited bytes 28..32, the stars template (sprite entry, 32 wide) = the last row's level, the 16 rows' star strips (shot, non-blue pixels) group exactly by stars.level of the edited prices (row -> player: gp_rows = the tactic's places + playerNumbers), player 3's level changed, the same strips vs the unedited prices FAIL (in-check red twin). SWOSPP_BUILD (SWOSTEST_UI=en, ITALIAN.EXE = the STARS English exe, alone, no SWOSTEST_DIRTY): the same under SWOS++ 1.9.2.2 (swospp_on; entry 58 = any row's level: SWOS++ redraws single rows) | ~95 s |
| stars_longname | 4.3 (Davide's MiSTer 24/11, bug 2) on STARS_BUILD: EDIT CUSTOM TEAMS -> 90 MINUTES XI, the 16 records poked (even rows long names incl. 22 letters, odd rows ROSSI, each pair one price, 8 levels), cursor on OK: the star box x 134..161 (the bar's shaded red as one colour) is identical for the same level and differs across levels (the box is opaque on the bar's background: the name is clipped there). Red twin c/REL43sdb FAILs (transparent box: letters under / around the stars) | ~25 s |
| dbsc_edit | 4.3 DB editor SCREEN step 3 (dbsc.py dbs_mcc / dbs_pos / dbs_rst) on DBSC_BUILD (a DBSC=1 STARS=1 release dir; SKIP without): 1996-97 setting, DBEDIT.EDT = dbedit_fixture's good overlay, EDIT CUSTOM TEAMS > DATABASE > ... > LAZIO: the page = LAZIO with the overlay; (1) DB marker (entry 1 shown, 'DB'), entry 20 = the language's RESET TEAM label at x 144 w 68 (width + charset); (2) FIRE on team name / coach / every reachable kit entry / the keeper's face: the page unchanged; RIGHT on a face after a pause = the move to the name, no number box; (3) FIRE on row 4's face x 7: each step the next outfield role, record = the role bits only (MC 24/11: no reprice), other rows unchanged; keeper row unchanged; (3b) role floor twin (roles poked to 4 DF): D->AD ok twice, the third refused -> TD with the language's error box, back on the page; (4) RESET TEAM = TEAM.020's LAZIO, UNDO = the overlay state; (5) OK + ABBANDONA: DBEDIT.EDT, CUSTOMS.EDT unchanged; (6) the game's editor (90 MINUTES XI): IMPORT as before, no marker, FIRE on a face = the look | ~90 s |
| dbsc_ok | 4.3 DB editor SCREEN step 4 (dbsc.py dbs_ok, dbsc.c dbs_okdiff, DBO_FORMAT 2) on DBSC_BUILD (HOSTTEST_SYMS release dir; SKIP without): LAZIO with dbedit_fixture's good overlay, a role edit on row 4; (1) OK (reached by the menu's own links, never across the name rows): dbs_okdiff -> 3, dbs_chg 1, DBO_BUF = format 2 header (n, len, FNV) + the entries a Python model of the page gives (slots 2 4 5, mask 4 = position); the picker stays open (dbs_db loop); (2) LAZIO again: the edited page; (3) RESET TEAM + OK: the page = TEAM.020's LAZIO, DBO_N 0; (4) DBEDIT.EDT on disk unchanged (the write is step 5); (5) MC 24/11 / Regia: a midfielder made a forward, OK, out of the editor through step 5's prompt (SALVA): DBEDIT.EDT == DBO_BUF, a friendly LAZIO - ROMA (3-minute, g_gameLength 0): the in-match team (TeamGeneralInfo +10 inGameTeamPtr, PlayerInfo +43 index / +46 position) has the edited row at 7, the 15 unedited rows = the record (red twin), out by the post-match ESCI, DBO_N >= 1; (6) a junk DBEDIT.EDT: ABBANDONA keeps it, no .BAD; SALVA moves it to DBEDIT.BAD, EDT = DBO_BUF; (7) a full 2048-entry file (the cap, format 3): an edit + OK shows DATABASE PIENO, the page stays, DBO_N 2048; (1) checks the format 4 header (24 B, lineage 0 on a 1996-97 club; format 4 since 4.3 M1) | ~90 s |
| edstops | 4.3 row 116 (MC 560) every field of a player row is its own cursor stop (stars.py es_init: NUM0 61, STR0 77, ROL0 93): walked by the menu's own links in EDIT CUSTOM TEAMS and in the DB editor; at each stop (face, number, name, stars, role, team name, coach) one edit changes only that field's bytes (number: + byte 23, the PIN bit); an empty / invalid team or coach name -> the language's INVALID NAME box (width + charset) and the old text back. SWOSTEST_UI it / en / fr / de. MC 603: the stick moves the cursor from the page's first frame (DOWN, then no stick move left in place). SWOSPP_BUILD (SWOSTEST_UI=en, an EN row 116 build): under SWOS++ 1.9.2.2 with bench_world's player feed (SWOSTEST_SPP_NOLATCH, keys held SPP_HOLD, SPP_STEP; EDSTOPS_SPP_LATCH=1 = the old latched feed, a probe). The latched feed NOPs MenuCheckControls' last-key test in the exe: the picker's fire on INTER was read again by the page and opened the team name's InputText (the 'frozen' page of MC 603 - a harness artifact, the release exe never has that patch: e5382c0 PASSes with the player feed). Under the player feed: the row walk by short taps (EDSTOPS_SPP_TAP, default 10 ticks; a tap that moved nothing is tapped again at a shifted phase - a run's taps all start at one phase of SWOS++'s sampling), an edit step that changed nothing tried again (noted; still nothing = FAIL), the column ends' UP / DOWN read as the entries' links (single taps moved 0 or 2 entries there). EDSTOPS_DIAG=1: es_hold / keys / links at a stuck tap or a frozen open. EDSTOPS_LONGFIRE=n (MC 621): the pick's fire on INTER held n feeder ticks / calls (across the page change, released on the edit page): the team name's text on the page at its first dump (no InputText); PASS 30 / 120, with and without SWOS++, on e065e44 MC 631 (1): `edstops_gap` on the `{mode}_edited` shot: >= 1 px of background between the COACH box and the button at its right (DB: RESET TEAM, moved to x 152, 60 px; custom: IMPORT); red twin = the shots before the move (0 px in DB, 4 languages). |
| dbsc_io | 4.3 DB editor EXPORT / IMPORT / MERGE (dbsc.py .exp / .io + the 4 .EDT dialog sites: FindFiles' letter test, the two dialogs' '.HIL' tests -> dbs_ext, SelFilesDrawItemDescription -> dbs_dsc 'DB'; dbsc.c dbs_export / dbs_import) on DBSC_BUILD (SKIP without; 4 languages via SWOSTEST_UI): DBEDIT.EDT = dbedit_fixture's good overlay, SECOND.EDT (slot 2 renamed + slot 9) and JUNK.EDT (bad FNV) in the game dir; (1) menu labels; (2) EXPORT as MYDB (the save dialog opens on its name field): MYDB.EDT == DBEDIT.EDT; (3) EXPORT as DBEDIT / (3b) CUSTOMS: the RESERVED NAME box, both files unchanged; (4) RESET; (5) IMPORT MYDB through the load dialog (lists MYDB / SECOND / JUNK; the DB label on the shot only) + the prompt: DBEDIT.EDT == good; (6) MERGE SECOND: == dbedit.pack(good with slot 2 = SECOND's + slot 9); (7) IMPORT JUNK: INVALID FILE box, DBEDIT.EDT unchanged. .CAR dialogs: roundtrip + save_devname on the same build. DBSC_SPP=1: the same build with SWOS++ installed; IMPORT / MERGE show the NOT AVAILABLE WITH SWOS++ box (no dialog, g_extension untouched) and stay on the DB menu with keys taken (red twin: timeout on 3a5791a). DBSC_NOEDT=1: no .EDT in the game dir; IMPORT / MERGE open the 0-file dialog (ABORT only) and return to the DB menu with keys taken. This is a GUARD, not a red twin: it is green on 3a5791a as well (dbs_menu .show re-shows DBS_MENU after every dialog return) | ~25 s |
| dbsc_pick_teams | 4.3 (Davide's MiSTer 24/11, bug 1) on DBSC_BUILD: SETUP.DAT world 2 (Europe 1984-85, as a 4.2 SETUP.DAT can be) then MONDO 2026-27 selected: EDITOR > DATABASE > CLUB > EUROPA lists GERMANIA (no URSS / GERMANIA OVEST), ITALIA > SERIE A no ASCOLI / AVELLINO, INTER's names = TMW5's; then 1996-97: INTER = the TEAM.0* INTER. Red twin c/REL43sdb (f4dddd5) FAILs (1984-85 countries / clubs under 2026-27: dbs_d0's list without swe_car_pre's namespace) | ~30 s |
| gk_live | 4.3 keeper skills (gkengine.py, backlog-43 row 61) in a real match: friendly HAMBURG v SCHALKE on a GKSK=1 build (GKSK_BUILD, else a harness build); at the pre-match screen the team screen's keeper (file position 0) gets rated nibbles (GK_LIVE_NIB) and GP_GKSK is poked. BY SKILLS (1): his team's shotChanceTable (+0x18) = his band row in all 5 samples, the entry = his nibbles + one match bonus (1..3, min 7), the row word by word = the game's own tables picked by gkengine.SEL, built for the header's goalieSkill. ORIGINAL (0, the red twin): the game's own tables, his entry stored but never built. SWOSPP_BUILD (flag, SWOSTEST_UI=en, GKSK_BUILD = the English GKSK exe as ITALIAN.EXE): under SWOS++ 1.9.2.2 with GP_GKSK 1 = the game's tables (SP_OK clear). PASS IT / EN / SWOS++ EN | ~1 min |
| joy_names | 4.2 (Gianfranco 14/11) names with the joystick only (joyname.py, InputTextKeyLoop's FilterKeys call): a JOYNAME_FAKE build (the stick's flags poked at jn_fake, after the 'JNFAKE' marker in obj3; read before the KEYBOARD ONLY test, so no controls poke), EDIT CUSTOM TEAMS, row 4's name opened with FIRE: (1) UP = 'A' appended, UP = 'B', RIGHT, UP, DOWN = a space, FIRE released: name + 'B' (trailing space trimmed); (2) FIRE + LEFT = backspace, UP, a long FIRE = cancel: unchanged; (3) the keyboard's UP arrow + ENTER: + 'A'; (4) a held UP repeats, ESC. Taps are dump:0.2 (shorter than JN_REP1). Any SWOSTEST_UI (the build follows it). Regressions for typed names: tac_name, tac_name_teams, edteam_right, edit_custom_teams, tac_name_swospp (SWOS++: joyname off). 4.2 (Davide's MiSTer 19/11, 05h typed with a pad): the FAKE build calls the real Joy1SetStatus and, with the fake FIRE down, leaves cl = 5 as a pad's fire does; (0) FIRE held at the open, released, a tap: name unchanged; every step's whole 23-byte field = font chars or 0; (8) keyboard X + ENTER; OK + SAVE: CUSTOMS.EDT = the edited team, all 16 name fields clean. Red twin JOYNAME_NOCLR=1 FAILs ('HENK DE SPOOK' + 05h x 9). 4.3 (Davide's MiSTer 24/11): (9) LEFT, LEFT, UP, FIRE = the second-last letter +1; (10) LEFT, LEFT, RIGHT, UP, FIRE = the last letter +1 ((1) alone passes with RIGHT ignored). The FAKE build never reads the gameport's axes: the real path (ReadGamePort before Joy1SetStatus, 4.3) is hosttest test_joyname_raw_gameport_axes (red twin: BETA_KEEP=JOYNAME_NORGP JOYNAME_NORGP=1 buildrel) | ~120 s |
| joy_names_raw | 4.3 (Davide's MiSTer 24/11, z486 / ao486 + USB stick) the REAL gameport path on JOYRAW_BUILD (release-recipe dir; SKIP without): SWOSTEST_JOY=none (port all ones: ReadGamePort counts g_numLoopsJoy1, kbfirst's trick), EDIT CUSTOM TEAMS -> 90 MINUTES XI row 4's name opened in KEYBOARD ONLY, then the stick set up held UP (numLoops L, centre x L, centre y L+300, min y L+100; raw left centred = a menu's last reading) + device 3: L 166 and L 2000 each change the name (UP appends, repeats cycle); pass rate from the repeats / BIOS ticks (~2 per tick-second here for both L: the loop's pace), L 2000 >= 50% of L 166. Red twin: a BETA_KEEP=JOYNAME_NORGP JOYNAME_NORGP=1 buildrel dir FAILs (name unchanged) | ~20 s |
| market_keep_page | 4.0.6 (Enzo) the market list keeps its page after an offer (mklist.py), release exe (foreign_exe), World 2026-27 INTER: national market (filled to 25 when under 21) ELENCA, ALTRI, row 13 -> offer -> ESCI: page 10, same found count and rows, cursor on row 13, label ALTRI; ALTRI -> page 20; a page-20 pick with the market cut to 20 under the offer -> back on page 10; foreign market (INTER: 12 players): ALTRI to page 10, a pick, ESCI -> page 10, same rows. 4.0.5: page 0, empty list. Shots nat_p2 / nat_back / nat_p3 / nat_emptied / for_page / for_back | ~2 min |
| euro_money | 4.1 RC3 (Enzo; Davide: A + per world, euro.py) money in euros in the euro worlds (World 2026-27): on a release dir (SWOSTEST_UI it / en / fr / de, that language's exe as ITALIAN.EXE) a new 2026-27 INTER career: TRASFERIMENTI (bank), the national market list (prices), a player's offer screen, ANDAMENTO CLUB and match day 1's statement; EURO_SEASON=1 (default): a 2026-27 MALTA (FLORIANA) season to its end (no-sacking poke only), every season-end screen (prize money) and season 2's ANDAMENTO CLUB; EURO_UEFA=<CL save> (41-uprize): PREMI UEFA's statement. Every money entry (9Ch in all four exes there) shows the euro letter (euro.py's template, exact pixels), never the pound; TRASFERIMENTI / ANDAMENTO CLUB amounts to <EURO_DIGITS or runs>/euro_digits_<UI>.json, equal to every other language's file there. SWOSTEST_MEMSIZE=8 (the 16-colour mode): then the career's next match played out (coached, both sides AI), EGA_graphics (obj2, ega_flag) must read ffff on an in-match dump, and ANDAMENTO CLUB after it shows the euro again. Shots eu_<screen> | ~3 min (+ ~8 min season) |
| euro_historic | 4.1 RC3 (Davide: per world) the historic worlds keep the game's currency: SWOSTEST_BUILD and EURO_REF (REL41rc2 in the same language) run the same flow - a new 2026-27 INTER career's TRASFERIMENTI (WCUR 5: the euro drawn on SWOSTEST_BUILD - only careers print money), back to the main menu, a new 1996-97 JUVENTUS career; its starting balance comes from the timer (any code change moves it), so both builds get EURO_BANK in the obj2 dwords holding it; then TRASFERIMENTI and ANDAMENTO CLUB frames byte-identical on both builds (L x2 / FF x10 / DM x2 / the pound, after the euro world's screen: the switch back); no euro letter there, ENGLISH: the pound letter. Shots eu_tr2627 / eu_h_* / ref_h_* | ~3 min |
| euro_swospp | 4.1 RC3 (Regia 09/11) the euro under SWOS++ (EN): a release EN exe with SWOS++ (tools/swospp.py, LOADER.BIN / SWOSPP.BIN from internal/swospp-test, keys from the timer, one tap at a time; World 2026-27 saved in SETUP.DAT, since the main-menu world switch does not fire reliably under SWOS++), a new 2026-27 INTER career: TRASFERIMENTI with WCUR 5 and the euro letter on its money entry (euro_look, exact pixels), never the pound | ~1 min **Needs an English-UI build: ITALIAN.EXE = ENGLISH.EXE** (cp the release SWOS dir, then `cp ENGLISH.EXE ITALIAN.EXE` in the copy, SWOSTEST_UI=en, SWOSTEST_BUILD = the copy): SWOS++ patches the English exe only, the harness feeds it the build's ITALIAN.EXE; on the plain release dir it stops at 'obj1+0xa929: unexpected bytes (exe already patched or not ENGLISH?)'. |
| skin_ab | 4.1 RC3 (Regia 09/11: Davide's skin pass on tiers A + B, data 403c18: 244 changed, 53 unticked kept) read back: SKIN_AB's faces in every TMW5 / XTW5 copy of the build's DATA - DAVID NERES / ELIEZER MAYENDA light -> dark (2), NOA LANG / LUDOVIC BLAS dark -> light (0), MAHDI CAMARA (unticked) dark as shipped - and a World 2026-27 friendly NAPOLI - INTER: NERES 2 and LANG 0 in NAPOLI's records on the team screen. Shot skin_ab_prematch | ~1 min |
| skin_venezia | 4.1 RC3 (Enzo) JOHN YEBOAH / JUAN JESUS dark (faces_fix.csv, data 403c17): JUAN JESUS face 2 in the build's DATA; a VENEZIA - INTER friendly: YEBOAH's record face 2, his team-screen face icon = ADAMS's (dark), not a light team-mate's; in the match his PlayerInfo face 2. SWOSTEST_BUILD = a 403c17 release build. Shots skin_prematch / skin_match | ~1 min |
| scorers_int | 4.0.5 INT column (tools/scorint.py): Luigi's PROVA.CAR (SCORERS_CAR) loaded on SWOSTEST_BUILD (SWOSTEST_UI it / en / fr / de), VISUAL. COMPETIZ. -> CAPO CANNONIERI NAZIONALE: every row's numbers read from the screenshot (digit shapes learnt from the rank column), LEGA + COP1 + COP2 + INT = TOT, the numbers apart, the last row = its player's record +33..+36, the others some record's; FAILs on rc19 (no INT column) | ~10 s |
| scorers_int_world | the same after a World 2026-27 career season (SCORERS_TEAM, default NAPOLI: Serie A + Champions League; world8485 W8485_SAVE_END, then loaded) | ~6 min |
| goal_slot_sc / _sc_real / _cd / _po | 4.0.5 goal counters (tools/goalslot.py): a World 2026-27 career (INTER / FIDELIS ANDRIA / MODENA forced 5th of Serie B on a DPLAY_FORCE=5 build) on GOALSLOT_BUILD up to the SUPERCOPPA / COPPA ITALIA SERIE D / PLAY-OFF results (W8485_MIDTEXT, else the season's end; _sc_real: the SUPERCOPPA ITALIANA final played for real, W8485_REALPLAY - the match engine's write-back); gs_add's ring of the remapped goal writes (both write-back sites: played and simulated matches) read from obj1 at every screen: +37 (form / trial mark) unchanged, the goals in COP1 / COP2 / LEGA, never slot 4 as the game | ~3-8 min |
| world_namefix | 4.1 (41-namefix, namespr ns_fix; Francesco's ISCHIA, Tally's CHIEVO): NAMEFIX_BUILD (a release-recipe dir, its league int 3 NOP-ed), fixtures/namefix/ISCHIAF1.CAR: its first 3 matches for real (W8485_REALN), the rest simulated, through the season end without a reload: obj2 NF_WIN (0x8000..0xCFFF) unchanged to the season end (it rewrites 0x9702.. legitimately), careerFileBuffer 108, the 32 name sprites drawn at each real match ([names]), ChainFont's window logged ([nswin]: 0xA1C0..0xCBBF on the 4.1 builds, 0x81C0.. on REL405); W84B.CAR count 108, loaded back. Baseline (no ns_fix): FAIL at kick-offs 2 / 3 | ~7 min |
| career_namefix | the same in a normal 1996-97 career (Regia): JUVEFIX3 (the coach only: realplay presses ALLENATORE after cycling ALLENA:), its next 3 SERIE A matches for real in one program run: NF_WIN at each kick-off = as on the career menu before it, names drawn. Baseline: 0 / 10004 / 10241 bytes (tmdFileBuffer's team records) | ~5 min |
| match_names14 | 4.0.5 14-character match names (namespr.py), a friendly HAMBURG v SCHALKE: 32 sprites 112 x 6 drawn, 6 long names past 80 px; VGA + EGA (memsize 8). 4.1 41-namelong (Marco): HAMBURG's PlayerInfo.shortName = n14_short (the Python twin of nl_init: RUUD VAN NISTELROOY -> 'VAN NISTELROOY', MARCO VAN BASTEN 'M. VAN BASTEN', GIO VAN BRONCKHORST keeps the cut 'G. VAN BRONCK.', 'A WWWWWWWWWWWWWW' 14 W / 14 M whole); every HAMBURG sprite = 'NN ' + n14_label (VGA: the glyph runs of that text in the game's small font, read from the dump); the widest letter / digit -> '99 ' + 14 of it <= 112 px (Text2Sprite draws nothing wider). FAILs on fa11bcc ('R. VAN NISTEL.'). SWOSTEST_UI it / en / fr / de (SWOSTEST_BUILD's ITALIAN.EXE that language's; the original of that language for the addresses). SWOSPP_BUILD (= SWOSTEST_BUILD, SWOSTEST_UI=en): under SWOS++ 1.9.2.2, VGA only, held taps | ~1-2 min |
| subs_names14 | 4.1 41-namelong: subs_numbers' run with HAMBURG also named N14_NAMES (whole surnames up to 14, 14 W / 14 M): the in-match bench list's 11 rows (bands found by the background at x 208..210), numbers right-aligned, names in one column and ending 2+ px before the position letters (x 219: 207 for 14 W). Shot shots/subs_list.png | ~20 s
| namefit_menus | 4.2 names-fit (namefit.py, Marco (b) step 2): a friendly, HAMBURG named NF_NAMES (the survey's cases, narrow I's, a trailing space); its squad screen (AMICHEVOLE) and the tactics editor (MOD. TATTICA > the first slot): the list's rows reuse one entry, so the check reads names-fit's obj4 ring (16 x 24 B): the set of its texts = namefit.model (Python twin of nf_go) of every name the game's 800Dh cut (nf_game_cut), each GetTextWidth - 1 (nf_width: the game's font in memory) <= the entry's width - 3 (76 px); the ring poked empty before the tactics editor. SWOSTEST_UI it / en / fr / de (ui_build), SWOSTEST_MEMSIZE=8 (EGA). Shots squad / tactics | ~30 s |
| namefit_lists | 4.2 names-fit, the lists that set every row in one pass: the transfer market (a new World 2026-27 career at NF_TEAM, default NAPOLI: TRASFERIMENTI > ACQUISTA GIOCATORE > VISUAL. MERCATO NAZIONALE > ELENCA; the window is shut mid-season) and CAPO CANNONIERI NAZIONALE (a save after 4 match days, W8485_MIDTEXT 'SERIE A:4', or NF_CAR). Each list opened, its last drawn row's player (nf_name) renamed NF_LONG + 'X' (22 characters), opened again: that row's text = namefit.model in the room (market: the club's right edge - '(club)' - 6; scorers: the club column - 4), in the ring. Scorers: one row template, drawn for each row in its own order: the text is checked in the ring. Shots market0/1, scorers0/1 | ~1 min (+ ~5 min without NF_CAR) |
| trhd_default | 4.2 POSITION TRAITS gate D2 (tools/trhead.py; internal/handoff/trhead-design.md). Disk half (no DOSBox): a plain build - the TRHD band empty (or past obj4's file pages), the three obj1 sites (DIST0, DIST1, HK) original. Run-time half: the switch read in a RUNNING game (`trhd_ruoli_read`: today the TRHD band's TR_RU, after the merge the byte at gameplay.gp_ruoli()) at a friendly's pre-match screen and after the kick-off, on three builds: default -> no band (None; 0 once GP_RUOLI is in the tree), RUOLI NO (`trhd_ruoli_env(False)`) -> 0, RUOLI SI -> 1. With GP_RUOLI in the tree the disk half is tools/hosttest/trhd_structural.py's and the new-career / 4.1-save reads are still to add (the scenario's result line says so) |
| trhd_headers | 4.2 POSITION TRAITS (1) gate D4: the header-direction meter by box (spmeter MODE 5, `SP_METER_MODE=5`: 240 forced jump headers through the game's own PlayerHittingJumpHeader = team x straight / lob x the man's forced FILE position A / D / M / RW x 5 spots - his attacking box, its corner edge, 1 px outside by depth and by width, his own box - x HEADING 0 / 3 / 7; entry 19 = the ball's deltaZ right after), one match an arm, 4 arms RUOLI SI / NO x CALCI PIAZZATI CLASSICI / NUOVI (TH_ARMS '1:0,1:1,0:0,0:1'). tools/tr_gate.py holds the rule: RUOLI SI = down by HEADING (-0x800 - H x 0x400) in the attacking box only (48 of 240), the original 0xA000 elsewhere, under both CALCI PIAZZATI; RUOLI NO = 0xA000 (CLASSICI) / down everywhere (NUOVI); the lob header 0x24000 always. PASS = 240 cases in every arm, none failed / dropped, the switch read in the running exe = the arm's, no classifier error. Host pre-check: `tools/hosttest/trhd_gates_host.py BUILD` (a MODE 5 build): 960 / 960 |
| trhd_dive | 4.3 diving header back to the original (setpieces.py sp_fz; Davide 26/11 via Regia): the trhd_headers meter built with `SP_METER_H5FLY=1` - the same 240 forced cases, both kinds through the game's own DoFlyingHeader (bit 1: the stick 90 degrees off his facing / no stick), 4 arms RUOLI SI / NO x CALCI PIAZZATI CLASSICI / NUOVI (TV_ARMS). tools/tr_gate.py classify_dive: the ball's deltaZ = kFlyingHeaderBallDeltaZ 0x20000 and the game's own speed (624 / 768 / 960 by HEADING 0 / 3 / 7) in every case of every arm. Red twin: the same harness in a tree with 4.2's sp_fz FAILS (0x8000 in the NUOVI arms and the RUOLI SI attacking-box cases) | ~4 matches |
| header_tt | 4.3 HEADERS DOUBLE TAP (hdtap.py; MC GO 26/11): spmeter MODE 7 (`SP_METER_MODE=7` + DIFF_TEST=3 + DIFF_TRACE + DIFF_HUMAN + DIFF_TC; `GM_HDTAP_SI=1` = the ON arms) - team 1 player-controlled (picked twice in the friendly's team list: DF_CTL alone reaches TeamFile.teamControls after the in-game init and playerNumber stays 0), player 1's input scripted per team update through DIFF_HUMAN's feeder (FIRE edges + the stick) around a pinned ball (FAR 60 px behind, NEAR 30 px from TJ-2, CONTACT 7 px from TJ+1: on the press's own update a 7 px ball can be handed to him and the press is a kick; his ballDistance written with the placement; he is the controlled player on every case update - the feeder re-sets controlledPlayer after UpdateControlledPlayer and the pin clears passingKickingPlayer: still him from an earlier kick, the game handed control to a team-mate and the press did nothing, 20% of the cases untouched before the fix, 0% after, 27/11), the game's own jump and contact; tap-tap's first press at TJ-3. 112 cases = single / tap-tap x stick forward, side, none, back / too slow (first press HD_N+1 updates before) / early (first press when the ball is already near: the jump, the second press inside it) x 4 spots (box centre, corner edge, 1 px out by depth, by width) x HEADING 0 / 7 x position A / D; 20 cases a friendly (TT_CHUNK; a case starts after 50 live frames in a row with the man PL_NORMAL; the cases come from KTAB, after the 'TTK7' tag), 8 arms (TT_ARMS hdtap:ruoli:sp). MC 27/11: a case nobody touched (a placement miss: the verdict never seen) is played again, at most 4 rounds in all (TT_ROUNDS, default 4); a case still untouched after them = SETUP-MISS, the arm FAILs, never a PASS; a replayed case with a verdict logged = HARNESS ERROR; the round-0 miss count per arm is in the result line and above ~10% the placement is fixed, not leaned on (tr_gate.first_hits keeps each case's first verdict). Early = the ball near from TJ-4 (placed on the first press's own update the press does nothing and the pair IS a tap-tap: the rule, not a bug). tr_gate.classify_tt: the deltaZ the game stores (entry 23, one frame of gravity 0xCDB later: TT_G) = texpect: tap-tap with the stick forward in the box ON = JZ - HEADING x JST in every arm; side / none = kFlyingHeaderBallDeltaZ (D9); back = the lob; else 4.2's single-press verdict; OFF arms = 4.2 everywhere. TT_RED = hdtap's HD_RED (window / box / noedge FAIL here). A human kick-off (after a goal) waits for a real key the feeder never sees: the harness presses FIRE until the first case and again when no case started for 3 dumps. After every match hdtap's state (hdtap_state, after the 'HDTT' tag): ON = the human team's S_UPD > 0, the CPU team's 0; OFF = both 0. Twins (TT_TWIN): orig = GAMEPLAY ORIGINALE poked at the pre-match (GM_W 1: the kick-off leaves SP_OK 0, the same gate SWOS++ takes - df_kick never calls sp_set under SWOS++) on an all-ON build -> all 112 cases = the original game's verdict, both S_UPD 0; cpu = CPU v CPU on an all-ON build, 6000 frames -> both S_UPD 0, no owner / latch; 2h = both teams human with player 2 idle - a team-2 restart waits for player 2's FIRE (no harness key without CONTROL2.DAT), so one round of TT_2HF (6000) frames a chunk: >= 1 case each with the arm's verdict, both S_UPD > 0, the idle team never an owner / latch / press. Training: df_kick calls sp_set in training games too (SP_OK 1) and hd_up has no training gate, so the tap-tap works there (the notes say so). away (MC 27/11) = the human on the OTHER side: the away club player-controlled by player 1, the home club the computer's (ctl (1, 2); spm_tt picks the human team by playerNumber) -> every case with the arm's verdict, the human team's S_UPD > 0, the other's 0. Host: tools/hosttest/hdtap_check.py BUILD (hd_front vs tr_hdown on identical machines, hd_up split at its own UpdatePlayers call, D8 sp_jz / sp_head one verdict; all 5 reds FAIL it; MC 27/11: t_team - the tap state is per team: hd_st's two HDS slots disjoint, hd_up never writes the other slot, the other team's slot armed for this very header never sends it down; t_train - training flag / practice KIND 0 / 1 set = the same model, no training gate of hdtap's own). tools/hosttest/hdtap_swospp.py NEW_EN REF_EN (MC 27/11, SWOS++): English builds of the tree and of HD_NOLINK=1 with SWOS++ installed as the release does (tools/swospp.py): A the 2 sites call hd_up and slot 0 jumps to hd_front (REF: UpdatePlayers / tr_hdown), B the HDTT band untouched by SWOS++ with the SP_OK gate in hd_up and hd_front, C REF vs NEW differ only in the 2 sites' rel32, slot 0's rel32 and the band, D hdtap_check on the SWOS++ exe (trhd_check's HT_ORIG=ENGLISH.EXE) | ~32 matches |
| trhd_reach | 4.2 POSITION TRAITS (3) gate D6 + D10: the header reach (spmeter MODE 6: 96 cases = team x forced FILE position D / A / RB / M of the team's 10th man, whatever his slot, x HEADING 0 / 7 x inside / outside his own box x the ball pinned 7 / 10 / 12 px from him at z 13; the game's own PlayerAttemptingJumpHeader, lastPlayerPlayed zeroed, the ball and the man pinned every frame until the game's UpdatePlayers makes him head it - result 1 - or someone else touches it - 2 - or SP_METER_WIN 24 frames pass - 0; entry 20), one match with RUOLI SI and one with NO (TR_RUOLI '1,0'). Rule (tr_gate.py): 7 px always headed, 12 px never, 10 px only with RUOLI SI by a file D with HEADING 7 inside his own box: 34 headers of 96 with SI, 32 with NO. A result 2 = not measured = FAIL: rerun with TR_SEED=x (another match, the same forced cases). Host pre-check: trhd_gates_host.py on a MODE 6 build runs the forcing frame and the game's own contact test (@@check_if_header_winded_up) for all 96 x 2; what only DOSBox shows: that the live game tests the man within the window and nobody else reaches the pinned ball |
| trhd_whip | 4.2 POSITION TRAITS (2) gate D5 + D10: forced wide kicks with 'back' held (spmeter MODE 4, `SP_METER_MODE=4`: when play is live the team's 10th man and the ball are put on a spot, his FILE position forced in his record, the game's own PlayerKickingBall then ApplyBallAfterTouch x 5 with currentAllowedDirection = the kick's direction + 4; entry 17 = the ball's deltaZ / speed right after, entry 18 = the highest z of the next SP_METER_WIN frames). 192 cases = team x side x direction (toward the centre line / the goal line) x position RW / LW / M / A x 6 spots (inside the wide zone, on its two edges, 1 px outside by x and by depth, the corner spot), 48 a match (the meter's K0B poked 0..3), 4 matches with RUOLI SI + 4 with RUOLI NO (`trhd_ruoli_env`: TRHD_RUOLI today, GM_RUOLI_SI after the merge - one place), CALCI PIAZZATI = TW_SP (0), both sides computer-played, generators pinned (as sp_corners). tools/tr_whip.py holds the rule: RUOLI SI = the whip (deltaZ TR_WDZ 0x10000, speed TR_WSP 4096) for the 32 cases RW / LW x in-zone spot x toward the centre, the game's high ball (0x20000, 2688 / 2016) in the other 160; RUOLI NO = the high ball in all 192; an untouched whip peaks at z <= 14, an untouched high ball over 30. PASS = 48 cases in every match, none failed / dropped, no classifier error. TW_RUOLI / TW_SP / TW_FRAMES / TW_PAIRING / TW_OUT. Host pre-check (no DOSBox): `tools/hosttest/trhd_whip_host.py BUILD` runs the meter's routine with the game's own two functions in Unicorn for all 192 x 2 cases |
| match_scorer14 | 4.1 41-namelong, the scorer line (Integratore: forced, on screen): friendly human HAMBURG (N14_NAMES) v SCHALKE, VGA; two HAMBURG goals forced with the ball in play (scorer_sites: lastPlayerPlayed = the sprite whose shortName is 'VAN NISTELROOY', then 14 W; lastKeeperPlayed 0; ballSprite past the goal line HAMBURG attacks, y 120 / 778); GoalScored's text sprite (team1/2Scorer1Sprite + k x 0x6E) starts with that name in the game's small font (glyph runs), lit pixels inside its 120 px; then to half time (fire on gameStatePl 102): both sprites' exact pixels found in the frame (the result's scorer list), shots scorers_1/2. SWOSTEST_UI it / en / fr / de. SC14_SERIES=n: n shots after each goal + every 20 steps | ~1-2 min

Preset competitions are driven by `play_preset(s, button)`: COMP. PREDEFINITA > TORNEI STORICI > button > TORNEO,
then VIS. RISULTATI / REPLAY / PROSS. PARTITA / PROSSIMO TURNO / TURNO RITORNO until only STAT and ESCI are left;
it returns the rounds (title, ties shown: at most 6 per screen) and the coin-toss texts.

`run -j4` runs them in parallel (own DOSBox-X and run dir each).

**IT only** (MC 11/11, 4.2 Gate B): euro_draws, world_lgreal, world_lgreal_oldsave, world_lpreal and
world_lpreal_oldsave build their own Italian exes (builds()['it'] / build(), and an old branch's build for the save):
under SWOSTEST_UI=de / fr they drive an Italian exe with that language's menu logic and fail the same on every build
(REL42i1 baseline = REL42i3). Run them in IT only; the language-sensitive euro checks are euro_money / euro_historic
(SWOSTEST_BUILD = the language copy) and euro_swospp. Under another SWOSTEST_UI they refuse at their start (it_only:
PASS with 'SKIP: ... is IT only'), never a deep FAIL. world_strmap: STM_BUILD defaults to the build under test (SWOSTEST_BUILD, a release-recipe dir: the 2026-27 world +
DATA/STRMAP41.DAT); without one, or without a 4.1 save in SWOSTEST_UI's language (suite-41rc3-L1/cgg_s2_A_<UI>.CAR,
only IT today; STM_CAR), it is a SKIP. No STM_BUILD needed, on the server too.

**Forced scenarios self-build** (4.1.1 RC2, 11/11: the trap hit twice): a scenario that forces its case with a test
switch (GPLAY_FORCE, GPLAY_GFFORCE / GFIDX / KOFORCE, CONTI_FORCE, CD_FORCE...: world_gplay_poule(_save),
world_gplay_nzgf_* except _real / _41save / _oldsave, world_conti_* force cases) builds its own exe with that switch.
Never give it the release dir through GPLAY_BUILD / SWOSTEST_BUILD / W8485_BUILD: the release exe has no switches, so
the forced case never happens and the scenario FAILs on the wrong contest (e.g. 'Poule kind 9 n 2 slot 4',
'Championship kind 0 n 0'). In a release gate run them with no *_BUILD in their env (self-built from the release
sha's tree); give the release dir only to the natural scenarios (oldsave set, s1conti, cupd_format, euro_money...).

**CONTI_FORCE=<cup>:<round>[!]**, **CONTI_FORCE2=<cup>:<round>** (conti.c, test builds only; root fix D, MC
11/11: plain and '!' are now the same). The career club is held out of the access - its own league / cup places pass
down the table, as the game does for a club already in a cup - and kept in the edition with no place (never a group
fill). When the forced round is played (ct_round, every re-run) it TAKES THE PLACE of the weakest (ranking points)
entrant of its own ASSOCIATION in that round, the round's order kept: the association counts stay exactly the data's,
so the draws test the game, not the force. A holders' cup (no access place: the Recopa, the Intercontinental, the CAF
Super Cup - no association rule): the entrant sharing the most cups with its association. Already in that cup: nothing.
No entrant of its association (e.g. a Brazilian on lib:q1, an empty round fed only by routes): the club is added as an
extra and conti.c sets CT_OUT.pad[0] = 1 (sticky for the exe run); the harness reads it at every pause (force_check,
the build dir's .conti_force marker) and the scenario ends **SETUP-ERROR** (counted as bad, never PASS or FAIL: the
scenario's set-up is wrong, pick a club of an association WITH a place in that round - lib:q1 -> a Bolivian club).
Before D a plain force was an extra entrant: one Brazilian more than the data left the Sudamericana groups with no
draw (CT_SDRAW_ERR 0x11102, rc -2).

**Field invariants** (root fix C, MC 11/11; `tools/ctfield.py`, the harness's `field_check`). At the end of every
session that has a conti edition in memory (CT_ED 'CE'; needs the exe's conti symbols: scenario builds always, a release
exe through CT_SYMS) the harness reads CT_IN / CT_OUT / CT_ST and checks, natural and forced runs alike: (1) per round,
per association, no more clubs than the data can give - that association's direct places in the round + the holder
places whose holder (CT_ST.hold) is of it (a vacant one: any association, access()'s stand-in) + the round's 'outside'
places + a group stage's unfed places (draw_groups' fill: the best club with no cup, e.g. an earlier round's loser) +
the clubs of it the feeder rounds hold (a knockout's winners / losers, a group stage's places: the spec's targets);
(2) no club twice in a round; (3) the career club enters each cup once. (1) skips season 1's edition (the S1 block:
the data's real entrant lists, not the access) and the Intercontinental (holders by slot). On a forced build the career
club in a holders' cup (D: another association by design) is a note, not a violation. A violation FAILs the scenario
(`field: ...`), a pass appends `[field: n checks, 0 violations]`. The bound is the data's: a forced extra entrant
(the pre-D hold_rec / hold_rec4 / hold_ic: one Brazilian more in the Libertadores groups) is flagged before any draw
refuses. `python3 tools/ctfield.py`: native natural seasons of every confederation + a forced one, 0 violations.
A refused group draw also dumps conti's state into the run dir (`ctsd_dump/`, `tools/ctsd_replay.py <run dir>`).

**world_zone_below** (tools/zonetest.py, 4.2 opsign, MC 12/11; ~14 min on the server, two seasons): ALDOSIVI
(Argentina, zone 2). A debugger breakpoint on the season-end opinion's own D2 - D1 (obj1 2C025h IT, found by pattern,
original bytes asserted) pokes place = scaled 4 and expected = 0 once (test only, the exe untouched; FORCE line in the
log). It runs on this checkout (signed ratio) and on ZONE_412 (default 412-zonepos 41d8668: 4.1.2 zones, the original
ratio); each opinion = _verdict with its exe's rule, and the two must differ (ALTERNA vs NON BUONA).

(4.2 rc, 16/11) The world_split_* builds copy their data (W2627REL_DATA, else the default snapshot) into `internal/swostest/world_split-<key>`, one dir per (snapshot path, its newest file time, SPLITS); it is made under a temp name and renamed, and reused while it exists. Until 16/11 all of them shared one `world_split` dir, emptied and re-copied by every build: two suites at once could build on each other's snapshot (an S7 copy under a single-world build: KeyError 'WCUR'). The dirs pile up, one per snapshot state (~7 MB each): remove old ones by hand, never one that a kept FAIL run's build points to (its builds/world_split-*/log.txt names the data dir).

## 6. Adding a scenario

1. Write `@scenario def name(): """one-line purpose"""` returning `(ok, message)`.
2. Start from a save close to the point to check (copy it into the run with the `cars` argument); if none exists,
   make it once in a helper and cache it like `nat_offer_save`.
3. Use `Session(...)`, `press`, `advance`, `next_season_save`; force rare events with `poke` (find the variable's
   address by a byte pattern in the exe, not a fixed offset).
   Every `Session` pins the chairman's no-sacking word (dseg_D6B62, `nosack_pin`) by default, so a career never
   ends on the game's own sacking by chance; opt out with `Session(..., nosack=False)` (or `SWOSTEST_NOSACK=0` for a
   run) only to test the sacking itself (`chairman_sack`). The mod's gp_sack is another path and stays on.
4. Check with `check(cond, message, errs)`; put what you saw in the message: the report is the evidence.
   A PRECONDITION of the scenario (its data, a club it picks, a forced set-up, a menu path it assumes) is
   `require(cond, message)`, never `check`: unmet, it raises SetupError and the result is SETUP-ERROR - the scenario
   is wrong, not the game (root fix A, MC 11/11).
5. Run it twice: same result (the feeder is deterministic; match results may vary between runs because game time
   leaks in, so never assert a specific score or winner).
6. Line-ups: leave the default minimal line-up (§3); set `SWOSTEST_LINEUP=full` in the scenario only when it checks
   the career club's results or strength (the full best-reserve search costs about half of a career's run time).

**World 2026-27 data for gates (MC 11/11)**: the scenarios on the 2026-27 world (world_conti_*, world_cgame_*,
world_contiview_*...) default to the old snapshot world5tm-rel40-winnames-1031; with the 4.2 gplay.c its .bss no
longer fits (`gplay.c .bss 0x80ec > GP_BSS 0x8000`: 4 stage banks). Run them with
`W2627REL_DATA=~/swos-mod/internal/world2526/world5tm-h2` (EURO_OPTIONAL=1), as the gates do.

**Results (root fix A/B/D, MC 11/11)**: `PASS`, `FAIL`, `SETUP-ERROR` (a `require()` unmet, or a CONTI_FORCE that
replaced no entrant of its association - see CONTI_FORCE), `FLAKY`. Every FAIL is re-run ALONE at once, in a fresh
process (no module caches, globals or os.environ left by earlier scenarios) and its own run dir (`<RUNS>-rerun`; the
FAIL's dirs are kept for decoding): PASS there -> `FLAKY` (the harness, the host load or the order: not a product
verdict - find its cause, do not ignore it), FAIL again -> `FAIL` with the alone line appended. Exit code 1 = a FAIL
or a SETUP-ERROR, 3 = only FLAKY, 0 = all PASS. `SWOSTEST_NO_RERUN=1`: no re-run (bisects, scenario development).

## 7. What the tests do not cover (a person still has to look)

- **Playing a match** with the joystick/keyboard: scenarios use VIS. RISULTATI (simulated results), as Davide's own
  quick loop; the match engine itself is the original game.
- **The look of the screens**: names, kits, colours, text alignment (only entry texts and red rows are read).
- **Languages at run time**: scenarios run the Italian exe; EN/FR/DE are only patched and assembled.
- **Every branch of the career**: e.g. the World Cup 1986 list exists only if one coaches a national team during
  1984-85 (as in the original game); jobs of national teams other than England and East Germany; job offers from
  clubs to a national coach; long careers beyond 1990.

## 8. Troubleshooting

- Frames (`shots/*.png`) are built from the paused game's memory, not captured from the window (since 2026-10-18:
  macOS asked for screen recording again and again): video memory at A0000 + `g_workingPalette`, 320x200, one pixel
  per game pixel (`Session.shot(tag)`; a trap writes `final.png` from its full dump). A running game cannot be read,
  so periodic shots and the `final.png` of a timeout need `SWOSTEST_SCREENCAPTURE=1` (window screencapture as before).
- `timeout` with no trap: the script went astray; `runs/<name>/session.log` lists every screen and the keys sent
  (with `SWOSTEST_SCREENCAPTURE=1`, `shots/final.png` the last screen).
- `trap at obj1+0x38B79` after `- PARTITA -` on a league / career fixture is the harness, not a game bug:
  DIYLeagueTournamentMatch starts with the game's own `int 3` (in the original exe too; harmless on a real PC or in a
  plain DOSBox), and the harness's `BPINT 3` takes it for a crash. Play a career match through GIOCA PARTITA, compare
  menu screens instead, or NOP it in a test copy (world_darkblond / NAMEFIX_BUILD: pattern CC 8B 35 .. 66 8B 46 02 66
  A3 .. 66 C7 05 .. 02 00).
- DOSBox-X windows open on screen and can take the focus: keys or a Cmd+Q meant for another application can end a
  run (`DOSBox-X ended: ...` in session.log); `SWOSTEST_NOEXIT=1` keeps DOSBox-X at the DOS prompt when the game
  exits to DOS, so its message stays on screen.
- `DOSBox-X ended: exit code 0` after a few minutes of a long run (fixed 2026-10-15): DOSBox-X's `-time-limit` counts
  EMULATED seconds; the old 14400 ran out after ~4.5 real minutes in turbo. Keep it huge (the runner kills DOSBox-X).
- `MEMDUMPBIN ...: no file`: the debugger lost a typed command (the dump is retried 3 times; if it still fails, DOSBox
  probably died: see `debugger.raw`).
- Breakpoints (`Session.bp`, `SWOSTEST_BP`) need `CORE=normal` (the dynamic core does not re-check translated code).
- Frame-by-frame trace comparisons (diff_trace) need `CORE=normal` + a fixed `CYCLES` (40000) to repeat at all, and even
  then they only hold between builds with the same per-frame code cost: a pure delay loop (DIFF_DELAY, no logic) moves
  the match, even the team order (14/11). Code added to the match loop is judged by match outcomes, not by the trace.
- Never run `config -wcd` inside DOSBox-X: it overwrote the user's DOSBox-X preferences once.
- `SWOSTEST_UI=fr` / `de` full seasons stuck at the season end's 'TERMINER LA SAISON' / 'SAISON BEENDEN' until
  2026-10-20: the label map (tools/swostest_lang.json) had no FINISCI STAGIONE for them; added (FR / DE seasons with
  save now pass). A season loop that sticks on a menu in another language: look for its label in that map first.
- Country names in another language's exe: the harness maps the labels it knows (swostest_lang.json, the 1996-97
  menus) back to Italian, so a 1996-97 country keeps its Italian name in `W8485_TEAM` (BRASILE in the EN exe), while a
  world-only one needs that language's name (NEW ZEALAND, NOUV. ZELANDE, NEUSEELAND: the pack's `button_names`).
- Exe identity across branches (4.2, MC 14/11): `lepatch.save()` keeps >= 128 B of LE padding (`LE_FLOOR`) and moves the
  data pages down 0x200 at a time when the fixup records would leave less. Two builds of the same objects can then
  differ only by the data-pages offset (header 0x80) and the zero padding: a "dormant == other build" proof compares
  the header + fixup tables + every page with le.py (not the file md5) when the padding differs between the two.
- A scenario that PASSes here and FAILs on the second Mac (remote_run.sh) with a scenario-built exe: compare the two
  builds (`md5` of `ITALIAN.EXE` and `DATA/*`). Since 2026-10-30 they are byte-identical for one commit + env:
  - every build writes `INPUTS.txt` (the files of `~/swos-mod/{internal,c,orig,ref}` it read, sha1 + size + time, and
    the dirs it listed); a build whose inputs changed (or one without the file) is not reused, the key moves on;
  - `tools/cobj.py` keeps every C object it compiles in `internal/swostest/cobj/<key>.o`; with `COBJ_REF=1` (set by
    remote_run.sh on the server) the build takes this Mac's object instead of compiling: the server's Apple clang 15
    makes other code than clang 21 here (gplay.c 901 bytes longer, the exe one page longer). An object missing there
    is compiled locally with a `COBJ WARNING` / `BUILD WARNING`, and that build (`builds/<name>-nonref-<key>`) is
    never reused;
  - remote_run.sh first pre-builds the scenarios here (`SWOSTEST_BUILD_ONLY=1`: each stops at its first game start,
    `BUILT <name>`; log in `internal/swostest/remote/.prebuild/<RUNSNAME>.log`), then syncs those builds' inputs and
    the objects to the server. `REMOTE_PREBUILD=0` skips it (then the server builds from its own copies, as before).
    A build made after a scenario's first game start is not pre-built: it gets the warning above.

## PROBE: verdicts, red twins, canaries, the scenario index (plan 5.1, 2026-11-19)

**Verdict.** The final word the runner prints on a scenario's line. There are five, plus SKIP and BUILT, which are not verdicts:
- `PASS`: the check ran and saw what it needs.
- `FAIL`: the game is wrong. A FAIL is re-run once, alone, in a fresh process. If it PASSes there, the verdict is `FLAKY`.
- `SETUP-ERROR`: a precondition of the scenario failed, not the game.
- `PROBE-ERROR`: the check itself cannot be trusted.
- `FLAKY`: the harness, the host or the run order, never the game (exit code 3).

A scenario that returns `(True, 'SKIP...')` now prints `SKIP`, never `PASS`. 240 scenarios did this before.

**Red twin** (rule R4). A variant on which the check must FAIL: a mutant build, a fixture or an environment. You declare
it under `@scenario` with `@probe.red_twin(env={...}, prepare=fn, why='...')`. The runner runs the twin first, in its own
process with run dirs `RUNS-twin`. The twin's result is cached under `internal/swostest/probe-twins/`. The cache key
covers the scenario's source, the twin, `build_key(ROOT)` and the identity of every `*_BUILD` / `*_DATA` dir. If the
twin PASSes, or gives no verdict, the scenario's verdict is `PROBE-ERROR`.
`expect='REGEX'`: the twin's FAIL line must match it, else the twin is `twin-wrong` (also `PROBE-ERROR`).
A scenario may declare several twins, one `@probe.red_twin` line per `id` (default `t1`; `probe.TWINS[name]` is the list,
in source order). Convention: `t1` = a **fixture twin**, i.e. the scenario on the current build with ONE value the check
reads broken in the twin's own process (`if probe.twin_on('X_TWIN'):`), so the FAIL comes from the check itself;
`t2` = a historical build (`probe.rel('REL405')`), which may only prove that the feature is absent there. Each twin runs
in its own process (run dirs `RUNS-twin`, `RUNS-twin-t2`), is cached under its own id, and ALL must FAIL with their own
`expect`. One twin alone, by hand: `SWOSTEST_TWIN=t1 SWOSTEST_NO_RERUN=1 SWOSTEST_RUNS=<dir> ... swostest.py run NAME`.
In a twin's process `probe.parent_runs()` is the runner's RUNS dir (an input an earlier scenario left there, e.g.
world_cgame_view's `cv_s2_<ui>.CAR`).
`SWOSTEST_PROBE=strict` turns a scenario without a twin into `PROBE-ERROR` and a SKIP into `SETUP-ERROR`; the canary run
of an rc uses it once the twins exist. `SWOSTEST_TWIN=off` (developing a scenario) skips twins; `=force` ignores the cache.

**Calendar check per language** (cal_check, backlog-43 row 88): each lane reads its own exe's obj2 offsets
(`cal_offsets` / `obj2_xlat`). Its red twins are on world_friendlies_draw, run in every lane: `calx` (another language's
offsets: 'calendar offsets'), `calpoke` (CALPOKE_TWIN: the last calendar entry's week poked to 0 in the game at the
first check: the next check FAILs 'C1 weeks out of order'; FAIL it/en/fr/de 27/11).

**Empty fixture reads and NO_FIXTURE_ROWS** (backlog-43, MC 28/11): a scenario that sees career menus but reads no
fixture-list row FAILs (`label_verdict`: the check read nothing). A scenario that by design stays between seasons (the
season-end menu -> the next season's start draws no fixture row) is listed in `NO_FIXTURE_ROWS` (today only
conti_ocl122_oldsave): its labels are reported n/a, and it FAILs if a fixture row IS read. The flag is explicit, never
inferred from "zero rows". Red twins in `test_label_verdict` (host): no flag + 0 rows -> FAIL; flag + rows -> FAIL.

**REGISTRO_HARD** (MC 28/11; True since the 4.3 REGISTRO fix): the management record's OCL line showed the next slot-3
contest's result (the REGISTRO row, credit Enzo). While the row was open, conti_ocl_gate's two "OCL WINNERS in the record"
checks were ADVISORY; with the fix (gplay's site-A freeze + gp_rg3) they FAIL again. `OCL_GATE_REC="k:code"` asks the OCL
line's own result at season k (1 WINNERS, -100 FINALIST): the REGISTRO twins (lost final -> -100; won final + NZ title lost
-> 1). Host side: `test_gp_rg3` (block 3 -> gp_rg3 -> rec_g3 in 8 exes, Unicorn cases + red twins, site A's memory diff on
the `rg3_oclnz` snapshots).

**Canaries.** The release's 12 DOSBox checks (plan 6.3) are listed in `tools/probe.py` (`CANARIES`).
`python3 tools/probe.py canaries` prints each one with its scenarios, its environment, its twin state and its gaps.

**Scenario index.** Use the index instead of grepping `swostest.py`:
`python3 tools/swostest_index.py WORD...` prints one row per scenario: name, line, canary, twin, the env vars it needs,
`self-build`, and the first line of its doc. `-show NAME` prints that one function. The index is generated from the AST
and cached by the file's md5, so it is never stale and never committed.

**Verdict file.** `python3 tools/probe.py summary FILE...` prints the counts per verdict and the non-PASS lines, 20 lines at
most. `suite_split.sh` ends with it.

## Breaking a busy game (Session.sample)

The harness pauses only at the in-exe stub's int 3 (the game asking for a key). A game that runs on without asking -
a busy loop, an endless draw, a slow season end - only ever shows as 'timeout'. `Session.sample(keys, secs)` breaks
it: it sends the keys with a breakpoint on the timer interrupt (`BPINT 8`, every tick, ~18 / s), records each tick's
EIP (obj1 offset) and runs on, for `secs` seconds.

- Returns `(hist, result)`: `hist` = `{obj1 offset: ticks}`, the session log gets a `SAMPLE obj1+..:n` line (top 12).
  `result.outcome` is 'dump' when the game reached our pause first (no hang: the ticks ended there), else 'trap' at
  the last tick with a full MEMDUMP.BIN (pseudo registers: D0 at obj2+0x315B7 ... in the original layout) for the
  post-mortem.
- The ticks slow the game ~10x: read it as a histogram (where the time goes - I/O vs compute for Davide's season-end
  profiling), not as a timing. CORE=normal gives exact EIPs. The timer breakpoint is removed afterwards and the int 3
  one re-armed, so the session goes on (a 'trap' result: as after any trap).
- Use it from a scenario's W84_HOOK at the screen before the step that hangs: navigate to the entry, then
  `hist, r = s.sample('fire dump:3', 25)` instead of the press. Map offsets to routines with ref/swos.asm (obj1
  offset + 0x101AC ~ the cseg label in most of the code: check a known site first).
- First use (2026-10-22, NZ championship, 4.0.1): the 10th match day's 25 s were spent in DrawChar /
  ConvertSpriteColors / FlipInMenu - an endless menu draw, not a fixtures loop.

## Host tests (tools/hosttest, 4.0.5 rc20+): the exe's code in an emulator, from a real snapshot
For logic bugs, seconds instead of a career run. Unicorn (x86) in internal/hosttest/.venv (`python3 -m venv` +
`pip install unicorn`, not the system Python); `python3 tools/hosttest/run.py [-k name]` re-runs itself there.
1. Build with symbols: `HOSTTEST_SYMS=1` on any build (patch.py writes ITALIAN.syms.json next to the exe: every
   module's LABELS / SYMS / C symbols, `[obj, offset]`; obj 0 = an asm label's obj1 offset). The exe is unchanged.
2. Fixtures: `python3 tools/hosttest/snapshot.py BUILD_DIR module.label OUT_DIR [--car SAVE] [--team PATH]`: a career
   (world_uru_nacional / world8485) with a breakpoint at the label; every hit dumps the whole memory (32 MB) + the obj
   bases (internal/hosttest/fixtures/<name>/<k>.bin / .json; private, not in the repo). CORE=normal.
3. Tests: tools/hosttest/tests/test_*.py, functions test_*() -> (ok, message). emu.Machine(dir, k) loads a snapshot
   (flat GDT with the game's selectors 160h / 168h), m.call('module.label') runs a routine to its return (a sentinel),
   m.read / u8 / u16 / u32 / write by symbol or linear address; INTs stop the run (InterruptError with the EIP) unless
   m.on_int[n] handles them; m.watch = [(lo, hi)] makes writes there StrayWrite (catches stray writes).
First test (test_conti): conti.py ct_prep must never put the career club's next tie in a week already reached -
the control build (rc19, before adce370) FAILS on the Libertadores q2 after a won q1 (week 56 built at week 59), the
fixed one PASSES (60). Builds c/HT19 / c/HT20 (HT_CONTROL / HT_FIX).
New code on old fixtures: `Machine(dir, k, code_from=BUILD_DIR)` relocates that build's obj1 / obj2 onto the snapshot
(LE fixups at the snapshot's bases; the snapshot's run.EXE = the exe as run, with the harness's page) and keeps the
state: bytes the game changed at run time stay; a changed byte of a named label that moved goes to its new place;
anything else = LayoutChanged (re-snapshot). test_ct_prep_overlay: the rc19 q2 snapshot + the fixed code -> week 60.
Fixtures (4.2, all of the suite's): `zsh tools/hosttest/mkfixtures.sh [world data]` from the checkout root makes the
static-image exes - one release-recipe ITALIAN.EXE (buildrel.sh's packs + world data, default world5tm-s1rank-int3,
test switches cleared) with HOSTTEST_SYMS=1, copied to c/HTW (test_registry, test_wmodes), c/HTO4 (test_swe), c/HTOMM
(test_wtphys) and c/HTPC2 (test_swc1: test_ledger checks the save ledger against today's items - rebuild after a new
save item) - and keeps the snapshot fixtures' builds (internal/hosttest/fixtures/*/N.json 'build') in
internal/hosttest/fixture-builds/<name>, internal/swostest/builds/<name> a symlink: build_cleanup removes <name>-<key>
dirs unused for 3 days (06/11 it took ht_nzchamp / nzsyms_wout12 / wnglob_syms12: test_nzgf / test_wnglob FAILed) and
cannot remove a symlink. One gone comes back from its archive on /Volumes/Backup1/swos-mod-runs (sha1 of ARCHIVED.txt
checked; the snapshots run that build's code, a rebuild would not match). No DOSBox.
Fixtures from ANY world8485-based run (e.g. a sweep config that reproduces a bug): add `HT_SNAP_LABELS=module.label,..`
(+ `HT_SNAP_OUT`, `HT_SNAP_WEEKMIN`, `HT_SNAP_MAX`) and point W8485_BUILD / the scenario's build at a HOSTTEST_SYMS
build of the same exe (e.g. c/HT19R = c/REL405rc19 byte for byte, with ITALIAN.syms.json). Scenario `ht_snapshot`
(HT_BUILD, HT_LABELS, HT_NAME, HT_SCEN, HT_TEAM...) does the same with the dumps in its run dir (remote_run brings them back).
Engine step H (PLAN §19.3, 4.0.6): test_hooks.py = one Tier B test per bridge hook of PLAN §3.6 on today's code, the
contract the engine keeps when it takes a hook over. Fixtures h_uru (a NACIONAL career, two seasons) and h_uru_load
(its season-2 load) from c/HTI4 (406-i4 b0c5e07, release recipe + HOSTTEST_SYMS=1): gp_draw, gp_cap, gp_end,
w_season_end, ct_daily, ct_prep, lp_sort, save_trailer, load_trailer. Each call returns, is deterministic (same pages on
a second run), < 1 s, and writes only pages of its golden footprint (footprint.json; `HT_REGOLD=1` rewrites it after a
deliberate change). test_save_bytes: the emulated save_trailer writes the game's own .CAR byte for byte;
test_finish_season_flag: the game's next-day scan (cseg_8EC2B) says FINISH SEASON exactly when no career-club day is
left. test_rules_lib.py (Tier A): the rules library's own `make test` (HT_ENGINE checkout). Emulator: the VGA status
port 3DAh toggles (vsync waits), INT 21h create / write into memory (m.files_written, `dos_files(root, writes=True)`),
the write hook only while m.watch has ranges. snapshot.py: --max per label; a trailer.load_* label arms before the
load's key (W84_HOOK.pre_load). Open for step P: save(load(x)) differs from x in the trailer (5083 of 16192 B after the
after-load callbacks) - classify it before P's persistence work.
Option C P1 (4.0.6, the competition screens' builder, tools/ctgame.c): `world_cgame_self` (DOSBox) - a FLAMENGO
career on CONTI_FORCE=lib:q1 + CONTI_KOWIN + CONTI_CGTEST: after every contest conti's ct_build puts in slot 3 (the
q1 / q2 / q3 ties, the group stage) cg_selftest rebuilds it with the view's builder into the scratch and compares it
with slot 3 byte for byte (CG_T through the 'CGTRPTR' block: builds, mismatches, first diff, cache count before /
after). CG_FILL=1 builds with CG_FILL_TEST=5A (the scratch filled with 5Ah first, as DOS/4GW may leave it). CG_S1: a
cached season-1 save. Tier B test_ctgame.py on fixtures cg_uru (`snapshot.py c/HTcg1/SWOS conti.ct_daily cg_uru
--car h_uru/save_s1.CAR --max 8 --every 6`: one ct_daily hit in 6 of NACIONAL's season 2): cg_replay changes no
conti state and its goals give CT_OUT's results (conti.grec_check, also CONTI_TEST_GREC=1 in `conti.py --test`);
cg_build of every drawn round (and a first tie) deterministic, < 1 s, work area + D0..A6 put back, pages outside the
scratch within the golden footprint; a full team cache -> 0, CG_ERR 4, nothing written. emu.Machine.base3: obj3 from
an obj1 pointer (run.EXE's fixups). snapshot.py --every N.

Option C P2 (the save guards: ctgame.c cg_open / cg_close / cg_guard, CG_G through the 'CGTRPTR' block's 4th dword):
`world_cgame_guard` (DOSBox, the GO/NO-GO 2 gate) - one season-1 save (CGG_S1, else season 1 on A), its season 2
played on CGG_A (the release recipe) and on CGG_B (the same + CONTI_CGVIEW=1: conti's ct_daily opens one drawn conti
round a day, does to it what the game's view does - cseg_8B71C / cseg_8B7EA - and closes it), the random state
pinned at every pause on both (W8485_RNGSTEP: CareerMenu reseeds Rand from currentTick on every entry, and B's views
cost time - unpinned, a one-tick shift moved one draw, a season-2 record's byte 0x11143, on I10h and I10i alike,
04/11): the two season-2 .CARs byte-identical, B's CG_G with views opened, no bad sum, no sticky fallback, no failed build (CGG_TEAM, default
HAMRUN SPARTANS). On the release recipe per language: the language's exe as ITALIAN.EXE in c/CGG_<A|B>_<lang>/SWOS,
SWOSTEST_UI=<lang>. B is NEVER made with buildrel.sh: it clears every modver.BUILD_SWITCHES entry, CONTI_CGVIEW too
("test switches cleared: CONTI_CGVIEW"), so its B = A (same md5) and the guard passes proving nothing (I7, 03/11).
Make B from A's release dir: copy it, then `CONTI_CGVIEW=1 MODVER_TAG=.. python3 internal/release-tools/bfull.py
orig/ITALIAN.EXE <B>/SWOS/ITALIAN.EXE it <B>/SWOS/DATA` with buildrel's SEASON_PACKS exported; check A's and B's
md5 differ. Tier B (test_ctgame.py, fixtures with ct_daily + save_trailer hits): test_cg_guard_close (the
saved state - fixed part, the cache's N records, CG_GTAB's kept and summed ranges, work area, D0..A6 - byte-identical
after open + a view's changes + close, also with the scratch 5Ah first; a saved byte changed while open -> bad sum,
sticky, the next open refused: E_GUARD 7), test_cg_guard_daily / test_cg_guard_save (a view left open at ct_daily /
save_trailer: closed first - CG_G trips 1 - and the day's state / the .CAR byte-identical to the one with no view).
What a build writes in the saved state was measured on 330 builds (the unicorn write hook): the cache count,
careerFileBuffer + 16ABCh, statespec's ST_RANK (an 'EN' item: a type-2 init sorts its table through lp36), lib97's
NC_DW; the rest (team file buffer + its name and file globals, careerworld WTPHYS / w_tcache, 32E15's club flags,
gplay's GP_SLT) is not saved and the game sets it before it reads it.

Option C P3 (the rounds in the game's own competition screen: ctview's rounds menu -> ctgame cg_view -> cseg_37B74 ->
cg_close): `world_cgame_view` (DOSBox) - on world_contiview's build and a season-2 save (CV_BUILD, CV_S2; a
mid-season one: W8485_MIDTEXT='PREMIER:31' on an ARSENAL season 2 from cv_s2): every confederation's rounds menu
(labels in the menu font, <= 144 px), each visible round opened (shot cgv_<k>_<j>; its visible texts in the font and
within their boxes - the game's hidden texts, FR's tooltips, aside), a group stage's PASSA legend pressed, ESCI back
to the rounds menu with its links (cr_init again: the game puts the menu back from its packed data, links FF),
RIEPILOGO and back; CT_SEG / CT_ED byte-identical around every view. Per language: SWOSTEST_UI=<lang> + the
language's exe as ITALIAN.EXE (the IT save is fine: the screens' names come from the exe). Tier B test_cg_view
(HT_CODE=<a newer HOSTTEST_SYMS build>: its code over the fixture's snapshots - emu.overlay now covers obj3; HT_CG
picks the fixture): every drawn round at weeks mo+1, mo+4, 250 - each tie's winner flag = conti's result, the
legs' scores the replay's, a level aggregate only with away goals / pens; a group's P = W+D+L, pts = 3W+D, the
matches played = the record's at 250, an empty slot (rows from n: a group short of a club) last in its order and
playing nothing; the close leaves the saved state byte-identical; deterministic. snapshot.py takes one hit per run
(the counter keeps the first week's hits): one run per week with --week-min (fixtures cg_w60, cg_w106).
4.0.6 continent screens (VISUALIZZA MONDO: each continent's cups as green buttons above its nations - EUROPA the
world's UEFA cups, moved from MONDO (Davide 03/11): the game's own views -, FIFA's on MONDO; ctview world_cups / cw_after, careerworld w_choose; the lists with the buttons swapped in
only around VIEW WORLD's picker - ctview cw_on / cw_off - the new career's club picker and the foreign market keep the
plain ones): world_cgame_view goes on after the COPPE CONTINENTALI part - MONDO + every continent (gwalk: the picker's
links pass through hidden entries, walk finds no path), button names in the font and within their buttons, each cup
button -> its rounds menu (title = the cup) -> every round -> RIEPILOGO (that cup only) -> ESCI to the career menu, CT
state unchanged; the foreign market's picker (ACQ. ALTRO GIOCAT. STRANIERO) first - after the game's own cup view opened from VIEW
WORLD (cseg_3AA17: a UEFA cup) the career menu's up from OFFERTE LAVORO goes into the fixture rows, on the
released 4.0.5 (runs-cgnav2-405: its loaders cseg_3ABB2 / 3ADAE set dseg_DF4F4, CheckTransfers' 'transfers closed
till the next match' flag, so TRASFERIMENTI was disabled and skipped). FIXED in 4.0.6: careerworld w_vcup puts
dseg_DF4F4 / dseg_E0052 back after that view; world_cgame_view's tr_ok asserts TRASFERIMENTI enabled and up from
entry 5 (job offers) landing on it after the load, a stock VISUAL. COMPETIZ. view and each UEFA cup from EUROPA - and, in a second session, the new
career's (CARR. STORICHE - MONDO 2026-27): no cup names on them. CV_OWN=<club> with a save of that club in a conti
round in progress (runs-cgslot3/boca_libgr_it.CAR: BOCA JUNIORS on a CONTI_FORCE=lib:groups build, after its 2nd
Libertadores match): its round shown with no ctgame view opened (CG_G[3] unchanged) = the game's slot 3. Tier B
fixture now cw_uru6 (the cg_uru2 recipe on c/HTcw6: careerworld's w_choose grew, the older snapshots' layout no
longer maps).

Option C P4 (the fallbacks: a round the game's screen can't show -> cg_view 0 -> ctview's cr_go shows version A's
page, the state as it was): Tier B test_cg_fallback (HT_CODE=c/HTcw7 or newer on cw_uru6) - each reason once on a
played knockout round, cg_view 0 with its CG_ERR, nothing left open, no bad sum, the saved state byte-identical:
E_GUEST 10 (a club in no team file of the world - CG_FCNT, ctgame.py fcnt: each file's last ordinal + a bitmap of the
files the world loads, asserted at the build against every pack club and guest; poked as an unloaded file and as an
ordinal past its file's clubs: GetTeamPointer's search of a file has no end, the game would hang), E_NOREC 11 (a played
round with no goals kept: CG_ROOM poked to 4), E_CACHE 4 (CG_NUMSEL 159; the count put back), E_GUARD 7 (CG_G[6]
sticky), E_KIND 5 (ACL Elite's league stage); plus the replay record's real use under 3/4 of its room (1437 of 3836 B:
P4 moved it to the scratch's end, CG_REC 3280h, 4 KB - it had 1852 B at 17C0h). test_cg_view accepts E_NOREC only for
a round with no record (a week past the snapshot's). DOSBox `world_cgame_fallback` (CV_BUILD = world_cgame_view's
build, CV_S2): CG_G[6] poked sticky -> each round button shows the very page RIEPILOGO shows, CG_G[3] unchanged, back
on the rounds menu with its links, CT_SEG / CT_ED unchanged; poked back -> a view again; then a new career's season
1 (CGF_TEAM, default ROMA: no 'CE' edition) - every COPPE CONTINENTALI button the page at once, VIEW WORLD's
SUDAMERICA cup the page, no view opened. `world_cgame_swospp` (SWOSTEST_UI=en, CV_BUILD = the English release exe):
world_cgame_view with SWOS++ 1.9.2.2 installed (CGV_SWOSPP: its loader files, timer keys; swospp_on asserted); the
save loaded by name - under SWOS++ the list opens on ABBANDONA and the load ends on the day's league table, ESCI ->
the chairman's note -> the career menu, 4.0.5 + SWOS++ the same; SLOW_FIRE 3 s after walk / gwalk's fire; no foreign
market part). Status 03/11: up to 13 rounds opened and closed in a row under SWOS++ (legs, aggregate, groups), but
the run does not reach its end - SWOS++'s timer-fed keys come late or twice (a view's ESCI not taken, a fire into
NEW ZEALAND's leagues): a harness limit, not a view fault seen so far.
4.0.6 ctcursor (Davide GO 05/11, variant a): the rounds menu opens on the CURRENT round - ctview.c cv_rounds' CR_SEL,
the first listed round not played yet (drawn, its month over: the summary page's rule), every one played the last
(after the final: the final, RIEPILOGO one key away); ctview cr_sel writes it into CR_MENU's initialEntry before
SHOW_MENU on both ways in (cv_open, cw_after); back from a round's view or RIEPILOGO the game keeps the entry it left.
The list is cup by cup (calendar order within a cup), so the pick is the first cup's open round. world_cgame_view
asserts every rounds menu opens on a visible round button; `world_ctcursor` (DOSBox, CV_BUILD / CV_S2 as
world_cgame_view): season 1 (new INTER career) every menu on its first round; the season-2 save on a round; the
current calendar entry's week poked to FF (restored, nothing saved) every menu and VIEW WORLD's SUDAMERICA cup on its
last round, never before the plain week's pick; shots ctc_<s1|s2|end>_<k>, ctc_world_cup.

- Host fixtures: c/S7RI-hs (default exe of test_s7rimoves / test_s7_unhint_first / test_s7load_ri_home) is a REAL-pack IT build; rebuild it per tip (`S7PACK=internal/s7pack-real/ita HOSTTEST_SYMS=1`, same shaped-build recipe as c/S7W-ws4c) or those tests FAIL with KeyError RI_FRESH / RI_HINTMAP. Its S7_PACK for DOSBox: world_s7cross_down/up and world_s7cross_winners_same need s7pack-real/ita (_same needs the CF code, which gplay links only when the Italy pack has cup_d: with the shaved pack it FAILs as 'SETUP: ... no CF code', before 15/11 it failed as CN_ST.pad[2] = 0), world_s7cross_winners / _x need s7pack-shaved/ita (without S7_PACK they SKIP. In a GATE a SKIP never counts as PASS: list SKIPs separately in every gate report, and a scenario the gate needs that comes back SKIP blocks the gate).
- s7cross pack guard + release variants (16/11, MC): world_s7cross_down/up, s7newcareer, world_s7cross_diff and world_s7cross_c20 refuse a non-real S7_PACK at the start (SETUP-ERROR 's7cross needs s7pack-real', unless S7_BUILD is given): S7_PACK must be internal/s7pack-real/ita or a file-content copy of it. world_s7cross_down_rel / world_s7cross_up_rel are the release-data variants (CONVENTIONS 17a): the world5tm-h3s7r world + its ita pack, build 's7cross_rel', W2627REL_DATA set to that world (menu names + the result line's data label); they belong in the rc suite. Recipe as the Integratore's i65: CAREER_TICK=1234. On h3s7r the h2 expectations hold (9 swaps, 18 crossers both ways, 16/11 PASS 1154 s / 1247 s): the old 'career club crossing want None' was a release exe run without GPLAY_FORCE, not a data difference.
- internal/s7pack-shaved/ita (Shaved's S7 test pack, a 13/11 copy made before cup_d and the pool file existed) has since 15/11 the real pack's Coppa Serie D (`cup_d`, same cupd.json): its builds link the CF code (cf_cap) as the release shape does. It still differs from s7pack-real/ita (left as it was, the 13/11 test shape the s7cross scenarios ran on): no `pool` file (file 253), Serie A `relegated: 0`.
- Since 42-s7import (9e46436) s7pack-shaved/ita cannot build an exe that links the old-save import (SREG2): it has no
  pool file, so no S7 RI entry (sreg2 asserts). The S7 gates (s7cross winners / _x / _same, oldsave) run with
  `S7_PACK=internal/s7pack-real/ita`, the release shape; the shaved pack stays only for host tests that read its
  clubs / groups (its import41.csv / newpool41.csv were trimmed to its 262 clubs on 15/11).

## Preseason friendlies (4.2 friendlies, skeleton: SKIP until the engine)

Scenario skeletons written 16/11 against a stub, before the gplay engine (Motore, target Tue 17): one contiguous block
in `tools/swostest.py` (next to the world_sc_* scenarios). **Every engine assumption is in the `FR` dict at the top of
the block** (FR_ST's layout in SC_ST's tail, the `FRSTPTR` exe tag, the traces FR_TRACE / FR_STR / FR_FEE / FR_CARD,
the switch FR_FORCE, the fee table, the band margin, the weeks), plus `FR_NAMES` / `FR_RECORD` (4 languages): the
real offsets drop in there. `fr_syms(exe_dir)` is the stub: None = no friendlies in the build -> `Skipped`; before any
build `fr_in_tree()` looks for the engine's source, so today no scenario builds or starts DOSBox. With the engine
present, an FR key still None is a SETUP-ERROR naming it. Every run: CAREER_TICK = FR_TICK (1234) and
W8485_RNGSTEP 'fr' (draw and generators pinned), minimal line-up, no retry. Builds: FR_BUILD (plain), FR_F1_BUILD
(GPLAY_FORCE=1 + USC_FORCE=1), FR_CARDS_BUILD (FR_FORCE), FR_REL_BUILD (a release dir); careers: FR_TEAM_ITA / _ENG /
_USC / _BRA / _OLD. `fr_check` = the common checks of one season: 4 friendly match screens, all before the first
league / cup match; opponents distinct, foreign (another team file), named on their screens, their files in DATA;
exactly 2 home + 2 away (FR_ST's flags = the calendar rows' pairing); 1 stronger / 2 similar / 1 weaker (FR_STR);
the fee per match (FR_FEE = the table, and on the balance); every slot-4 row with its own label
(slot4_label_errs), names within their bars with font characters only; the record line; no ban bit moved.
Gate: these + career_20seasons with C20_SEASONS=2 (load-hook rule: unchanged, it is part of the friendlies' gate) +
the regressions world_sc_* / world_usc / gplay_cupd*.

| scenario | what it checks | time |
|---|---|---|
| world_preseason | (4.2 friendlies, skeleton: SKIP until the engine) the natural case at a club without a supercup: LIGORNA (ITA Serie D, slot 4 shared with the Coppa D), no test switch; season 1 AND season 2 (from the save): fr_check on both | 2 seasons |
| world_preseason_uscs1 | (4.2 friendlies, skeleton: SKIP until the engine) season 1 at a UEFA Super Cup club (MC's addendum): PARIS-SG, no switch (the real 2026 pairs): all 4 friendlies, THEN the UEFA Super Cup (week 58), THEN the Trophee des Champions (59), each once; no friendly on those weeks; fr_check | 1 season |
| world_preseason_eng | (4.2 friendlies, skeleton: SKIP until the engine) ARSENAL on GPLAY_FORCE=1 + USC_FORCE=1 (world_usc's switches): season 1 = 4 friendlies then the Community Shield (59); season 2 = 4 friendlies, UEFA Super Cup (58), Shield (59): slot-4 order, nobody waits, every row its own label; fr_check on both | 2 seasons |
| world_preseason_bra | (4.2 friendlies, skeleton: SKIP until the engine) a calendar-year league: FLAMENGO, season 1, the friendlies' rows on January weeks (FR['JANUARY']), opponents from outside Brazil (non-European files in slot 4); fr_check | 1 season |
| world_preseason_8485 | (4.2 friendlies, skeleton: SKIP until the engine) the Europe 1984-85 career world (FR_WORLDS '8485', world byte 4; its own opponent table keyed by the world byte): world8485's default career LIVERPOOL, fr_check on both seasons | 2 seasons |
| world_preseason_9697 / _9697_cachefull | (4.2 friendlies, RESERVED: SKIP until the general team-cache fix) the World 1996-97 career world (FR_WORLDS '9697'); _cachefull = the team cache filled to its limit by a test switch before the season start, then the friendlies' opponents loaded (no eviction of a needed team, no exit) | - |
(The 1 / 2 / 1 strength mix is checked strictly until Mercato's part (b) publishes its edge-of-pool fallback; then FR['MIX_RULE'] quotes that rule and fr_check applies exactly it.)
| world_preseason_cards | (4.2 friendlies, skeleton: SKIP until the engine) card-restore both ways, forced: an FR_FORCE build (a red card in friendly 1) + a 1-match ban poked into careerTeam's place 16 at the first pause; cardsInjuries bits 0-1 of the first 16 read at every match screen: the red was undone (FR_CARD >= 1), nobody else banned at league match 1; the poked ban kept through the 4 friendlies and served by league match 1 | 1 season |
| world_preseason_reload | (4.2 friendlies, skeleton: SKIP until the engine) saved with a friendly built in slot 4 (W8485_MIDSAVE on FR_TRACE), loaded: slot 4 still holds it, the same 4 opponents, 4 friendlies in all, none twice; fr_check on the loaded season | ~1 season |
| world_preseason_oldsave | (4.2 friendlies, skeleton: SKIP until the engine) an INTER career's season 1 on the 4.1.2 exe (FR_OLD, c/REL412c/SWOS); this build plays its season 2 (0 or 4 friendlies: FR['OLD_SEASON2']; no hang) and season 3 from that save: 4 friendlies before league week 1, fr_check | 3 seasons |
| world_preseason_names | (4.2 friendlies, skeleton: SKIP until the engine) no game run: all 4 languages' names fit their bars (calendar label 70 px, VISUAL. COMPETIZ. button, 34-byte title, record line), font characters only; in game, per SWOSTEST_UI (run it 4 times: it, en, fr, de): the match titles, slot-4 rows, fixture list and record line in that language, no other language's name | 1 season per language |
| world_preseason_rel | (4.2 friendlies, skeleton: SKIP until the engine) the release recipe (CONVENTIONS 17a), its own name: world_preseason's season 1 on a release dir (FR_REL_BUILD, else SWOSTEST_BUILD / W8485_BUILD; W2627REL_DATA = the release's world): FR_ST from the exe's FRSTPTR tag (no syms: bands and fees reported as not checked), every opponent's team file in the release's DATA (pools); rc suite | 1 season |
| vhdprobe | MC 335 (4.3): the game booted from a shipped 12bit VHD (SWOSTEST_VHD, §2 item 8) at SWOSTEST_MEMSIZE (16): VGA start, career load (ENZO.CAR), a match day, SALVA CARRIERA MPRB, MPRB.CAR read back from the VHD copy (vhd_file) and parsed (car_info); VHDPROBE_START_ONLY=1: the start only. SKIP without SWOSTEST_VHD | ~45 s |

## Full-match frame traces (42-diff, 2026-11-13)
`diff_trace` (DIFF_TRACE builds) compares a 13000-frame match hash every 2048 frames (DIFF_CKSH) between REF (kick-off
hook only) and NEW. What the game reads from real time, and how the trace build pins it:
- InitGameRestoreTeams calls Rand before the kick-off: playerCardChance, gameRandValue, teamPlayingUp (which team plays
  up: the two teams swap in memory), teamStarting. The menus advance the generator in real time, so the trace pins both
  generators before the kick-off too. Without it a run plays one of two different matches. Two pins (13/11 hc hunt):
  df_tpre at the function's first call (the call after its 30h-byte rep movsb; IT 0x5ddb4), because 0x61aa5 and
  0x73ed3 (IT) call Rand before its own first Rand; and df_tpre2 again at that first Rand (`call Rand / and D0, 1Eh`,
  IT 0x5deed), because how many Rands run between the two depends on the build (early pin alone: hh REF 13082 frames,
  NEW 13110, every run). With the early pin only, hc diverged after frame 4096; with the late pin only, at frame
  ~240 (the teams swapped).
- The commentary: IsSamplePlaying asks AIL whether the last sample ended (audio time), then PlayCommentarySample picks
  the next one by Rand. Muted (g_muteCommentary) from df_tpre in trace builds.
- currentGameTick / lastGameTick / currentTick: one tick per frame from the kick-off (TimerProc's own increments off).
With these, hh and hc are equal over the whole match (13110 frames). Gate (MC 13/11): host test + short traces + hh full
+ hc / cc NORMAL NEW vs REF no worse than REF vs REF (DIFF_SELF=1, N >= 4 each, SWOSTEST_NO_RERUN=1); EASY+NEW is not
compared with REF (the knobs change the CPU's play) but with itself: DIFF_SELF=easy (cc EASY+NEW twice), no worse
than REF vs REF.
Open (cc hunt 13/11, MC timebox ended): cc NORMAL NEW is still deterministically not REF, with every knob / build-up
hook skipped too (DIFF_SKIP), so the cause is in what NEW has without hooks (the 'DF' item and OPTIONS rows, df_kick,
obj4 layout). Found on the way: TimerProc sets bumpBigSFrame (IT 0xa8a0e) every 2nd timer tick, which steps an animation
index (0x65109 -> 0xbdfe6) that a sprite's picture follows: a real-time input. Trace builds now set it once per frame in
df_frame (TimerProc's timerBoolean block nopped); this changed every outcome (REF 13077 / 13110 by team order) but NEW
still differs (always 13091, before frame 2048). Each result's `order` = the first team record's name at obj2 0x20a8c (IT),
which varies run to run in REF too: compare only same-order runs. Handoff: internal/handoff/42-diff-cc-hunt.md.
MC's stack-residue hypothesis (stubs writing under esp, the AI reading left-over locals) ruled out 13/11: DIFF_STKZ=n
(both trace builds zero the n bytes under esp at the kick-off) with 2048: REF vs REF equal at the same order (2/2),
NEW vs REF still not (HAMBURG / HAMBURG 13110 / 13057); and with every knob / build-up hook skipped no stub runs in
the match at all, cc still differs.
`DIFF_STOPF=n` halts at frame n and diffs obj2 word by word (REF vs NEW): the way to find the next input.
`DIFF_PAD=code,buildup` (REF + a nop band of NEW's obj4 sizes) was equal to REF in every run: code size is not a cause.
DIFF_SKIP is a comma list matched as a set ('BU' is not 'BUFRAME').
- Host fixtures (42-fixroot, MC 16/11): `zsh tools/hosttest/mkfixtures.sh` builds every fixture (HTW HTO4 HTOMM HTPC2 HTn7rf HTn7rd S7W-ws4c S7RI-hs) once per tip into c/FX-<sha>/ with a MANIFEST.json and prints `export HOSTTEST_FIXROOT=...`; with it set every test reads that root and a stale / edited fixture FAILs with the manifest message (tools/hosttest/fixroot.py); never rebuild a fixture dir in place.
- test_ctgame (the long cg_* tests: cg_view ~9 min idle) runs ONE AT A TIME across every suite on this Mac (a file lock, internal/hosttest/.ctgame.lock) with a 20-min timeout (HOSTTEST_LONG_TIMEOUT s): a timeout prints `TIMEOUT test_ctgame (> N s, load average ...)` and is neither a PASS nor a FAIL (the summary shows `N TIMEOUT`, exit 1): rerun it alone on a quiet machine (MC 16/11).
- POSITION TRAITS (1)-(3) host gates (42-trhead, 16/11; tools/trhead.py, the TRHD band; (2) the whipped cross since a4a6b7c: obj1 site HK, tr_kick from sp_kick - trhd_check t_kick / t_hk, trhd_structural + HK / KD, the control then differs at 7 sites). Builds: the release recipe, IT, `HOSTTEST_SYMS=1`;
  REF = `TRHD_RUOLI` unset (nothing linked), NEW = `TRHD_RUOLI=0` (the band in, RUOLI NO; the switch byte TR_RU is poked by the
  tests - it stands in for GP_RUOLI until that is on the integration branch). buildrel.sh clears TRHD_RUOLI (a BUILD_SWITCH).
  `tools/hosttest/trhd_structural.py REF NEW` (gate D1): byte diff (obj1 = DIST0 / DIST1 + operands to setpieces labels moved by
  the 5 B call; obj4 = TRHD, SETPIECE / SPX, and TRHD's own new page with the engine's .bss operands moved by it) + differential
  execution at 13 setpieces sites + DIST0 / DIST1, RUOLI NO equal everywhere, RUOLI SI differs at JZ / FZ / HD / DIST0 / DIST1 only.
  4.3 (HEADERS DOUBLE TAP linked through trhead's slot 0): REF = `TRHD_NOLINK=1`, NEW = `HD_NOLINK=1` (HDTT not linked, the
  HEADERS row kept; a build switch like TRHD_NOLINK, no TEST label); HDTAP OFF = today is hdtap_check's (GP_HDTAP 0 cases).
  `tools/hosttest/trhd_check.py NEW` (gate D3): the rules against a Python model (zones, the switch, the header verdict and
  deltaZ through setpieces' own stubs, the whip bonus with a planted TR_WF, the reach limit) and a substitution through the
  game's own SubstitutePlayer swap + GetPlayerPointerFromShirtNumber. Teeth: run it with another TR_RST / TR_WZ in the
  environment than the build's and it must FAIL.

## HEADERS DOUBLE TAP: HD_N (4.3, measure 26/11)
HD_N = 10 team updates (20 frames, 286 ms) between the no-op first press and the jump press (hdtap.py; MC ruling 26/11). Measure: spmeter `SP_METER_NEAR=1` (entry 22: on every PL_JUMP_HEADING entry the frames the jumper had the ball in the jump's range - ballDistance <= 2450, z >= 8), 19 forced-corner matches, 21 contacts (scratchpad hdwin.py): the ball is in range a median ~12 frames (~6 team updates) before contact; from then on ANY press with a direction IS the jump, so the first press must come before. Share of crosses with a window of >= 2 updates for the first press:

| HD_N | jump 1 update before contact | jump 2 updates before |
|---|---|---|
| 6 | 47% | 76% |
| 8 | 76% | 80% |
| 10 | 85% | 90% |

Changing HD_N is a ruling (Marco's feedback on the test build).

## GAMEPLAY page: the RUOLI row and GP_RUOLI (Panchina, 2026-11-16)
The GAMEPLAY page's 7th row is RUOLI (SI / NO, default NO = `gameplay.RUOLI_DEFAULT` 1, the one constant: Davide 16/11;
gameplay.py, `gameplay.roles()`). Every position-traits piece
(traits-split.md) reads ONE byte and nothing else:
- **GP_RUOLI** = `gameplay.gp_ruoli()` = `(4, swreg.GAMEPLAY_AT + gameplay.GP_RUOLI_OFF)` (obj4, band offset 0x19; in a
  HOSTTEST_SYMS build: `syms['gameplay']['GP_RUOLI']`). 1 = RUOLI SI and GAMEPLAY PERSONALIZZATO; 0 = RUOLI NO or
  GAMEPLAY ORIGINALE (= today's game exactly). 0 at the program's start (RUOLI NO; GM_R starts 1) and after PREDEFINITI:
  a test of a traits piece must switch it on (poke the byte to 1, or GM_R to 0 + a row / load).
- A consumer: asm `cmp byte [GP_RUOLI], 0` / `je <the original instructions>` with `'GP_RUOLI': gameplay.gp_ruoli()` in
  its nasmcave symbols (one absolute fixup per read; obj4 code that has its band base in a register reaches it with no
  fixup: `[ebp + GP_RUOLI - BAND0]`); C `*(const unsigned char *)GP_RUOLI`. Never read GM_R (the row's word, band + 0x17:
  0 SI / 1 NO) or GM_W for this.
- GP_RUOLI has NO SWOS++ gate and NO training-game gate (it is the row's state only): every consumer keeps its own
  `cmp byte [SWOSPP], 0FFh` and training-game (TRG) tests in front of its GP_RUOLI test.
- A consumer's scenario switches the traits on in one of two ways: (a) the build env **`GM_RUOLI_SI=1`** (a test build
  switch: modver TEST_VARS + BUILD_SWITCHES, 'MOD .. TEST', cleared by buildrel.sh) - the program starts with RUOLI SI
  (GM_R 0, GP_RUOLI 1, the session's bit set: a new career keeps it); nothing else changes (PREDEFINITI still gives the
  default NO, an old save still loads NO, the saved bit stays absolute); (b) at run time, poke GM_R = 0 (word, band + 0x17)
  AND GP_RUOLI = 1 (band + 0x19) - both, so the row shows what the byte says; after a career load poke again (the load
  sets them from the save). Its control run: the same build / session with GP_RUOLI 0.
- The harness: read / poke the byte at `base4 + swreg.GAMEPLAY_AT + gameplay.GP_RUOLI_OFF` (a poke forces the traits on or
  off for a match: nothing rewrites it until the page's rows, the OPTIONS row, PREDEFINITI, a load or a new career run).
  To set it as a player would: poke GM_R and GM_W (band + 0x12) and let a load / the row do the rest, or just poke the byte.
- Save: bit 7 of the GM item's byte 2 (gameplay.GM_R_BIT; the item stays 5 B), ABSOLUTE (MC 16/11): set = SI, clear = NO,
  whatever RUOLI_DEFAULT is - a save keeps its RUOLI if the default changes; a save without the bit or the item loads NO.
  The scenarios that read the 3 parked bytes (gameplay_swap `u`, gameplay_menu's trips) see 0x80 there when RUOLI is SI.
  A new career keeps the session's choice (the session copy; at the program's start = the default).
- With the row the page image (packed menu + RUOLI's string table) is in obj3 (`syms['gameplay']['GM_IMG3']`), after gkinj.
- Structural OFF: `GM_NOROLES=1` (a modver BUILD_SWITCH, cleared by buildrel.sh) builds the page without the row - the exe
  byte-identical to the one before the row existed (8 exes cmp'd on the release recipe, 16/11).
- Host tests (no DOSBox): `HT_GAMEPLAY_EXE=c/<a HOSTTEST_SYMS build>/SWOS/ITALIAN.EXE python3 tools/hosttest/run.py -k
  gp_ruoli` (+ `-k roles_row`, `-k page_image`): the start values, RUOLI x GAMEPLAY by the page row and the OPTIONS row,
  the save bit through gm_load / gm_new (a zeroed item = NO), the row's keys (gm_pg), PREDEFINITI (-k predefiniti), the
  image gm_fill builds; `-k default_change` loads this build's saves into an exe built with the other RUOLI_DEFAULT
  (`HT_GAMEPLAY_EXE_ALT`, default c/REL42rud0: an IT exe of the release recipe with RUOLI_DEFAULT = 0). Default exe c/HTO4 (SKIP until
  mkfixtures rebuilds it with the row).
- DOSBox: gameplay_menu has the RUOLI keys + the swap checks (NR = the present rows); written under the 16/11 DOSBox hold,
  first run pending.

### S7 season-end size gate (42-s7trap)
- `S7_LOG` (obj4, s7swap): byte 0 = status (1 OK, 3 STALE, 4 BAD, 5 COUNT, 6 PLACE, **13 SIZE**), 1 season, 2 swaps, 3 crossers. The harness-wide
  check in `world8485` (every hexlog of an S7 world) fails any run whose status byte 0 is 13 (until 16/11 it read byte 1: it never fired).
- `S7_SZ` (obj4, 5 bytes): [gate, kind, division, found, want]. Gate 1 = the game's own deltas leave a division off its size, gate 2 = the counts after
  the crossings; kind 1 = division size, kind 2 = an ident in two rows. `world_s7sizeforce` (S7_SIZEFORCE build switch) expects gate 1 kind 1 at every
  season end (`S7_SIZE_EXPECT`); `test_s7swap` mutants (same club twice -> SIZE gate 2; count off by one -> COUNT) prove the refusals on the host.
- ONE source of truth for a club's division: the game's own table (someLeaguesTable, bigtables SOME / s7swap's `S7_SLT`: this season's delta
  per global, in the .CAR; leaguesTableCopy = next season's while a season end runs). The registry's `rdiv` is only its cache per row (the row's
  shipped division + its delta) and is NOT in the save (sr_regsave.c: sr_reg_load leaves the SHIPPED divisions). s7swap.c rebase(.., 2) rebuilds
  it from the table (a) after every load - swe.c it_load's `SREG_FN[2]` is `s7_itload` in a shaped build (sreg_load, then rdiv from the live
  table; sreg.py s7_load_hook / s7swap.py) - and (b) at every s7_season exit, from leaguesTableCopy (accepted, refused, SIZE alike). An all-zero
  table gives the shipped divisions (the bytes of before). The old-save import needs no hook: its sr_reg_season sets rdiv = the save's divisions.
- A refusal keeps TODAY's divisions, in every season (16/11): nothing crosses and nothing moves this season, the past seasons' moves stay. Each
  league row's delta in leaguesTableCopy is set back to the LIVE one (the truth itself, not the cache: rebase(.., 1)); gate 1 too: the loaded
  state is kept as it is, never 'repaired' to the shipped one. Before the fix a refused season 2+ of a loaded career put every club back on its
  shipped division (Shaved's tc1a-g4ctl: CAMPOBASSO in girone B again, file-102 deltas all 0): size_refuse read the stale rdiv.
- `test_s7rdiv_load` (host): season 1 with crossings, sreg_save, the registry wiped, the load through the exe's own SREG_FN[2]: the registry =
  season 1's byte for byte, every league row's rdiv = the live division; the mutant (bare sreg_load) leaves the shipped rdiv; all-zero table =
  the spec's bytes; a COUNT refusal's in-struct moves reach rdiv. FAILs on any build before the hook (c/S7W-szlog, c/S7RF2 = 5a226f5).
- `test_s7refuse2` (host): season 1 with the 9 + 9 crossings and an in-struct pair, then season 2 refused at gate 1 and at gate 2, in the same
  session and after sreg_save / sreg_load: identity map and every league row's delta = season 1's. Its control (c/S7W-szlog, before the fix)
  FAILs only after the load: 16 rows back at delta 0.
- `world_s7sizeforce2` (DOSBox): `S7_SIZEFORCE` bits 8.. = act only from that season stamp on (the snapshot's stamp = seasonPlaying + 1: 127 in
  the 2026-27 world's first season, so 2 | 128 << 8 = level 2 from season 2; `S7SF_FROM`). UNION BRESCIA + GPLAY_FORCE=20 crosses 102 -> 144 in season 1, season 2 (loaded) is refused, its save is loaded again: every league
  row's delta in W84B.CAR and live after the load = W84A.CAR's (`s7_save_rows`), the loaded registry's rdiv = shipped division + live delta
  for every league row (the post-load hook in the game), selTeamNumber / D6CDC as season 2 loaded them.
  `S7_PACK=~/swos-mod/internal/s7pack-real/ita SWOSTEST_RUNS=<own dir> python3 tools/swostest.py run world_s7sizeforce2`
  A load-path change (s7_itload): before its sha goes on also career_20seasons C20_SEASONS=2 on the shaped build and the old-save trio.

## REGISTRO sacking guard (43-registro, 2026-11-29)

`registro_sack` (REGS_KO=1 lost + sacked, default / 2 won + kept): one season of a World 2026-27 career at LIGORNA
(world5tm-res1, CONTI_CONFS = conti.BUILT so the S1 freeze stays off on that test snapshot) forced 13th, its Serie D
play-out played in slot 3, so gp_sack clears [D8CAA+12] at SeasonFinished. The season's record line 3 is forced
(W8485_POKEIF: line 0's contest, result 7). Checks: no crash + save at the season-end menu (W8485_SAVE_END), [D8CAA+12]
= 0, youreSacked as forced, ko 2: the record shown (W8485_RECSHOT) and its results unchanged by the refresh. A career
GUARD (MC 29/11): in-game the sacked path does not visibly reach gp_rg3 with a 0 slot (a red without gp_rg3's ==0 test
PASSed in 3 variants); the freeze itself is proven on the host twin test_gp_rg3. Red twin t1 = a fixture:
W8485_POKE_PRESAVE (obj2 'off:hex', poked after the season end's reads, before the save) puts 2Ah in +59h.

## Taiwan's promotion play-off (42-tpe, 2026-11-19)

`world_tpe_po_stay` / `_swap` / `_reserve` / `_skip` (tpe_po): one season of a World 2026-27 career in Taiwan on a
self-built test exe (the release pack set + W2627TPE_DATA, default the private world5tm-h3s7rl3-tpetest: Taiwan's pack
with the `tfpl_po` play-off; SKIP without it).
- _stay / _swap: MING CHUAN UNIV forced 7th of the TFPL (GPLAY_FORCE=7), its one match at home won (GPLAY_KOFORCE=2) /
  lost (1).
- _skip: the reserve skip PLAYED - a test copy of Taiwan's pack (WORK/tpe_po_flag) with five of the seven Div. 2 clubs
  flagged second_of, WAN ISLAND forced last (GPLAY_FORCE=7): the 2nd eligible club, it plays the play-off away and
  wins (KOFORCE=2); the only other eligible club goes up directly.
- _reserve: the real data, TAIPEI RESERVES forced 2nd of Div. 2: nothing in slot 4, it stays; the direct place goes
  to the first eligible club. A play-off the career club is not in is simulated and keeps NO contest in GP_LOG
  (ko empty, pl_pi 0): only its moves tell its winner - hence _skip.
Checked from GP_ST / GP_LOG, GP_IN.t (HOSTTEST_SYMS) and the next season's save: the two entrants (the TFPL 7th listed
first = home, the 2nd ELIGIBLE Div. 2 club), one tie, one leg, host 0, level 1 (e.t. + penalties), the play-off's
moves (GP_LOG holds only these; the direct movers are the game's own: the save), no reserve side in the play-off or
moved up. The save's division table is read in two parts (Taiwan's globals are past 2000: bigtables.ext_off(), as
s7_division_counts). Names, under SWOSTEST_UI = it / en / fr / de (the build is that language's): the career menu's
fixture row = the pack's short name and the match screen's title = TAIWAN + the long name + the round, read from the
session's screens (label_check's fixed obj2 offsets are the Italian exe's: no [slot4row] lines in the other
languages). Never give these a release dir (forced scenarios self-build); TPE_BUILD = a ready test build,
TPE_RECHECK=1 reads a kept run dir again without a game run (scenario development only; any edit of the tree changes
the build key, so a recheck needs TPE_BUILD).


world8485 W8485_MIDSAVE inside FINISH SEASON (43-int 27/11): the career club's Serie B play-off is now played inside FINISH
SEASON (S3 glue / ko_playoffs), so the mid-season save byte is watched in the post-FINISCI advance too, and the save is made
from the career menu between the play-off legs (the pre-match screen has no way out). `w84_midsave_path(msg)` takes the
.CAR only from 'saved mid-season: <path>'; a session whose byte never held FAILs with 'no mid-season save' instead of
copying a piece of the season message. world_s3_oldsave's red twin `W8485_MIDPOST_OFF=1` (the byte not watched after
FINISCI) FAILs with that message. world_s3_oldsave PASS (runs-s3oldpath2, twin 669 s).
## Takers (B) / (C): the CHI TIRA? windows (42-takers, 2026-11-16)
**4.3 (27/11, MC-approved design): the window is the game's own bench line-up list** (g_subsState 4, its first row =
the title TK_WTXT = takers.TW_TEXTS). What changed against the notes below: the game stands still as for the bench -
`takers_open` checks gameStatePl unchanged (101 / 102) + g_inSubstitutesMenu 30 (currentGameTick keeps running, as in
the original bench); TK_WSEL = the cursor's player index (ordinal - 1, 0FFh on the title row) and the list keeps the
bench's row order (`takers_fire` walks down then up until TK_WSEL reads the player); the cursor never reaches the keeper
(all kinds - MC 26/11: no keeper taker anywhere, the A2 page refuses him too: `takers_button`'s penalty cycle); (B) opens
at attempt 2's award (gameStatePl 101 / 102), not in live play. `TAKERS_BUILD` = the release dir or its SWOS dir, built
with HOSTTEST_SYMS=1 from the tree the harness runs in (source stamp).
Eight scenarios written before the exe code (brief: internal/handoff/takers-scenarios.md). `TAKERS_BUILD` = a release
dir built with HOSTTEST_SYMS=1; unset, or a label of `TK_ONE / TK_WIN / TK_WSEL / TK_PRNEXT` not in its syms.json
(`takers` module): `SKIP: <label> not built`, never a FAIL. One run per language (`SWOSTEST_UI=it|en|fr|de`).
- `takers_prpick_fk / _pen / _cor / _esc` (B): `practice_play(kind, 'att', esc_at=4)` with a step hook
  (`PRACTICE_PROBE[1]`, every step of its loop) that opens the window once, between attempts 1 and 2 (PR_WORK NT 1,
  no award pending): keeper row refused (free kicks, corners) / taken (penalties), 2 down + fire, or ESC. The taker
  is read at each attempt's last gameStatePl 102 sample (settled, as practice_takers).
- `takers_inmatch_one / _cpu / _off`, `takers_sentoff` (C): the friendly HAMBURG - WERDER BREMEN (`takers_match`).
- `takers_inmatch_spp` (4.3, SWOSTEST_UI=en): the same friendly under SWOS++ 1.9.2.2 (`takers_match(spp=True)`: a copy
  of the release SWOS dir, its ENGLISH.EXE + SWOS++ as ITALIAN.EXE, timer keys, the friendly through the menus as
  gk_live): the takers are off there (SP_OK clear) - no window, the game's bench, the corner kicked, TK_NSW 0. GOG has no
  run of its own: its exes' obj1 and obj4 are the CD exes' byte for byte (2 original obj2 bytes differ).
- **The walk to the ball** (4.3, tk_ctl): the game sends the nearest free man to the ball (UpdatePlayerBeingPassedTo,
  passToPlayerPtr) and hands him the control there (pass_success). A swapped taker T is made that man (passToPlayerPtr,
  passingToPlayer 1, passingBall 1) and the control is parked on the keeper until T is on the ball (ballDistance 0):
  samples during the walk read ordinal 1 (the prpick probe skips them), and a pick made while the camera is on the ball
  (gameStatePl = gameState) can mean a walk of 10+ s from midfield (`takers_settle` waits 40 pauses). With no list the
  game's own man is not always slot N in a match (`takers_expect(orig=False)` = None: any man but the pick).
- **The walk's bound** (MC 27/11, `takers_walk_bound`): tk_ctl gives up (TK_GU 1: passToPlayerPtr / passingToPlayer /
  passingBall cleared, the control no longer forced, the game's own nearest man takes the kick) when T is not on the
  ball within TK_WKMAX tk_ctl passes (TK_WK; 1200 = ~34 s, ~3 x a walk from midfield) or T stops being a normal player
  (playerState != 0); both reset in live play (tk_tick). The scenario pokes TK_WK near the bound and keeps T away
  (teleported at every pause), and holds PL_DOWN on a second pick: both kicked, no hang. CPU teams (AUTOMATICO picks,
  TK_W 1) go through the same walk; TK_W 0 never (tk_gate).
- `takers_sentoff`'s second window: the cursor is the game's bench list and may stop on the sent-off man; fire there
  must be refused (TK_WIN stays 1, TK_ONE 0FFh).
What the harness does, so what the exe must honour:
- **Bench key** = `bench1Called` (top, PgDn) / `bench2Called` (bottom, PgUp) poked on a pause (`takers_open`, as
  `bench_open`), never a scancode: the window must start from those flags, read before BenchCheckControls clears them
  in play. TK_WIN 1 within 30 frames; the game stands still while it is open (gameStatePl unchanged, never 100; g_inSubstitutesMenu 30); the window keeps polling the keys
  (the feeder's waits count input calls: a loop that reads none times the run out).
- **Rows**: row k = the k-th ordinal on the pitch (keeper = row 0; sent-off players not listed), TK_WSEL = the row
  under the cursor; up / down move it, fire picks, ESC shuts the window without ending the match / the practice.
  TK_PRNEXT / TK_ONE hold the FILE index (PlayerInfo.playerIndex). A penalty pick of the keeper needs ordinal 1 in
  the hook (today (A) looks at 2..11).
- **Forced set piece in a match** (`takers_force`): a CORNER, by pr_poke's pokes (ball past the goal line at x 150 /
  520, lastTeamPlayed = the defending team) until the game awards it. No poke gives a free kick: the foul forcing is
  pr_frame's code and needs PR_KIND, which would turn the window into (B)'s. A free-kick test switch in the exe would
  let `takers_force` use it.
- **Off**: TK_W poked to 0 through `takers_state()['W_AT']`. **Sent off**: the sprite's + 6Ch = 1 (the hook's own
  test) and PlayerInfo cards = 3. **CPU side**: when both friendly teams are human the other one's playerNumber /
  playerCoachNumber are poked to 0.
- **Title** (optional until built): `takers.TW_TEXTS[lang]['fk' | 'pen' | 'cor' | 'match']` compared with the
  zero-terminated text at label `TK_WTXT`; missing: a note, no FAIL.
## Position traits (4): RB / LB half out-of-position loss (trrb, 2026-11-16)
`tools/trrb.c` / `trrb.py`, design `notes/4.2-trrb.md`. Linked in every build with the RUOLI row; all of it behind GP_RUOLI
(+ its own SWOS++ and training-game gates), so a release build needs no switch. Build switches (modver BUILD_SWITCHES,
cleared by buildrel.sh): `TRRB_OFF=1` = the exe without the module (structural OFF), `TRRB_XROW="M,D,8,50"` = one more
table row, which the build must REFUSE (trrb.check: the table is exactly trrb.APPROVED).
- Host tests (no DOSBox, ~1 min): `HT_TRRB_EXE=c/<a HOSTTEST_SYMS build>/SWOS/ITALIAN.EXE [HT_TRRB_OFF_EXE=c/<the same tree
  built with TRRB_OFF=1>/SWOS/ITALIAN.EXE] python3 tools/hosttest/run.py -k trrb`: test_trrb_grid (position x slot x tactic,
  the wing slots, in-exe families = the build's oracle and mirror symmetry over 18 tactics, RUOLI NO / SWOS++ / training = the game's price, the real hooks),
  test_trrb_user (edited tactics: mirrored / asymmetric / same-side / non-mutual / reverted edits, exe = trrb.families()),
  test_trrb_exact (the ScaleSkill hook: half the classic loss to the half point over ratio x home / away x added points
  x skills), test_trrb_adjust (whole AdjustPlayerSkills: classic / in position / RUOLI SI with the same random numbers;
  the squad screen's byte; a poked partial-mask row), test_trrb_badrow (the refusal), test_trrb_structural (the four
  calls, the band's 256 B floor; with the OFF exe: obj1 equal but 16 bytes). Default exe: the HTW fixture (SKIP
  until mkfixtures rebuilds it from a tree with trrb).
- DOSBox smoke check `trrb_match` (27/11; remote_run.sh, ~2 min; result file internal/swostest/outcome-gate/43trrb/): the exact D4 proof is the host test; the scenario only shows the traits program boots and kicks off with a forced RB line-up (both teams' ten outfield places poked to file position RB, read back in the match at team + 61 i + 0x2E; skills at +0x45..+0x4B), the GP_RUOLI poke is kept through the kick-off, every skill 0..7. It asserts NO exact / directional skill check: the kick-off randomness is not pinned (the same build + seed twice gave other skills, notes/4.2-trrb.md 'Direction of the effect').
- HARNESS GAP (MC 27/11, not for 4.3): there is no test switch that pins the kick-off random stream (AdjustPlayerSkills / ScaleSkill's remainder rounding); DIFF_TEST 3 pins only the difficulty generators. A real-match exact or directional skill check needs one (a seeding stub right before ApplyTeamTactics).
- In a DOSBox scenario: switch the traits on as above (GM_RUOLI_SI=1 or poke GP_RUOLI), field an RB in slot 5 (shirt 6)
  of a human team; the player's byte +4Dh in the team record (the squad screen's price) and his 7 skills in the game
  player header (+45h) are what the host test reads. `syms['trrb']`: `trrb_band` (state 8 B, the rows), `trrb_tf` (the slot's family: eax = slot, edi -> team), `FAM.<t>` (TRRB_FAM, the build's oracle of the 18 tactics), the hooks, `S.*`
  (the sites and the game's routines), `X.*` (the game's symbols).

## CPU styles: a real-match counter for every knob (MC 27/11)
- Any style knob that reads match state (who is the opposition, the ball, a player's state) gets a real-match ST_*
  counter, and the arm where it should act asserts it is non-zero (diff_ab with STYLE_FORCE: H2, K6, MIX, SH, SL, F2, F3,
  T1). A Unicorn test pokes a state the real game may not have at that moment: F2's first version (ba19d99) passed
  test_styles but never acted in a game (df_who at the kick-off, before InitTeamsData fills topTeamData); round 2's FI-F2
  arm showed ST_F2 = 0 in 24 matches. Fixed by the F2 move (F2 at K5's slide distance gate).
- The STYL block (STYLE_AT, 44 B): 'STYL', ST_ACT, then dwords ST_KICKS, H2, K6, BU, SH, SL, F2, F3, T1; ST_TAB at +44.
  F2 / F3 / T1 count only in test builds (no cost in a release).
