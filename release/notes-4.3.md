<!-- DRAFT 4.3 (Mercato CPU session, started 14/11 at M-b on MC's request). Not final: the market's other items
     (the transfer windows, the job change, the player ages) are added as they land. EN + IT kept in sync, and every
     gameplay / market decision also goes into README.md (EN + IT), Davide 15/11.

     DECISIONS CHECKLIST (regia checks it before the rc; [x] = in the game and in notes + README, [~] = text written,
     the feature lands later)
     [x] A' (Davide 27/11 via Regia, A'-ON; MC's ruling + Mercato's M quote): no CPU window / season-end driver in
         4.3, so the CPU MARKET and AGEING rows are NOT shown (mkthook.ROWS False); every new World 2026-27 career
         starts REALISTICO + AGEING NO (as SWOS++); a career saved with the market OFF stays off. Texts: the CPU
         market's own claims (CPU buying / selling, ageing, big clubs stay big, loans) removed; the no-6+6 limit, the
         windows and the ages kept. The removed texts are kept for the driver release in
         internal/handoff/mercato-aprime-removed-texts.md. Harness mkt_rows_absent (+ _red), mkt_oldsave_win 4.3off.
         The items below on the rows / ageing / big clubs / loans are superseded by this.
     [x] LOANS -> 5.0 (Davide 29/11, "si' confermo ... anche se avrei preferito 4.3"; backlog row 134): loans
         (straight, conditional obligation, bonuses; option B club-trained exact) come with the CPU driver in 5.0;
         README EN + IT decision line in the 4.3 market paragraph (Mercato 29/11, MC asked). No player note: nothing changes.
     [-] SUPERSEDED by A' (27/11): the row is hidden and a new World 2026-27 career starts REALISTIC (ON) + AGEING NO.
         Was: CPU MARKET / MERCATO CPU row: REALISTIC, CALM, OFF; OFF (DISATTIVATO / DESACTIVE / AUS) the default
         (Davide 14/11, M-c 2666922); the code keeps the row for the driver release (mkthook.ROWS False)
     [-] SUPERSEDED by (c) (Davide 29/11 "C si"): was "careers started before 4.3 load without the market, no message"
         (Davide 14/11, M-c)
     [x] (c) a World 2026-27 career started before 4.3 (no MKT0) loads with the market waiting (on 2, silent, no box):
         it starts at the end of the current season (the fallback's restart, PLEASE WAIT line), REALISTIC, AGEING NO;
         A3 (MC 29/11, strict): its players bought before 4.3 are claimed from their old clubs when exactly one shipped
         record in the world has the same nationality + name + position, else left as they are (Mercato 29/11)
         Q-1 (MC 29/11): its players sold before 4.3 (in no careerTeam slot) become free agents at the restart (the
         placement at the one cached club showing them: 492 B > the 476 B above the three floors - MC 29/11: SM_FA in
         4.3, the full placement with the 5.0 driver)
     [x] "DATI MERCATO CPU ASSENTI: RIPARTE A FINE STAGIONE" box only for careers with the market whose .MKT is
         missing or not theirs (Davide 14/11)
     [x] the restart at the career's next season start (box path, (c), low memory): engine.after_season -> mkt_season
         at sacups' DONE (InitializeNewSeason), on 2 only, one "preparing" line (MC 30/11; never wired before 30/11); cost at CYCLES 26800: BARI 575 ticks (31.6 s), ENZO 498 (27.4 s), so ~55-63 s on ao486 (estimate, 2x
         26800 timing; no MiSTer run yet): over the 30 s limit, accepted as a one-off behind the wait line (MC 30/11 ruling (a));
         the lazy sweep = a 4.3.x row
     [x] SWOS++: no row, the market on REALISTIC
     [~] job change (MC 16/11, h1 + H3-job): the old club keeps the human's squad (sales out; purchases need the BUY
         hook: backlog-43 rc BLOCKER), then a CPU club; a job outside the map: market on, no human (Q3);
         B team = a CPU club in 4.3 (human2 0, Q2)
     [x] wait lines SAVING / LOADING (Davide 14/11) and PREPARING MARKET for a new career (Davide 15/11), 4 languages
     [~] ageing, retirements, youngsters, contract ends of the computer's clubs (rules.py; live with the C6
         season-end hooks)
     [~] each country's season end on its own date (C6, MC 15/11): ageing, retirements, youngsters, contract ends
         and money when that country's league ends (calendar-year leagues in December); every player ages exactly
         once a career season, movers included; free agents and clubs with no league at the end of the career's own
         season; youth-team level vs the world at the end of the career's season (a country ending on another date:
         as it was at the last one; giants gate 15/11) (oracle_i C6 + C engine 9ab218d done; hooks to come)
     [~] the league driver plays each country's league at its own dates (C6 per-country legs, MC 15/11: exact
         transfer windows per country): leg 0 / leg 1 / tables per country set (engine + oracle runs lc6-; hooks
         to come)
     [-] SUPERSEDED by A' (27/11): the row is hidden, every new World 2026-27 career has AGEING NO; the row comes with
         the driver release. Was: AGEING / INVECCHIAMENTO / VIEILLISSEMENT / ALTERN row at the career start, YES / NO, default NO, fixed for the
         career, every club alike, yours too (Davide 12/11; text written 15/11, the row and your own squad's ageing +
         "retired from your squad" list are a 4.3 item at Regia, mercato-integration.md); engine: SmWorld.ageing
         0 unset = refused, 1 NO, 2 YES (MC 15/11); giants gate with NO: to measure
     [x] the big clubs stay big: YOUTH_LEVEL_MIX -0.15 (Davide 15/11); gate tools/cpumarket/giants.py: A 0 giants
         relegated, at most A_TAIL tail cases in 12 runs that come straight back; Brazil <= 3 and
         Argentina <= 2 a run (as in reality, Davide 15/11); B rel. zone <= 5, C bottom third <= 19, D top half
         >= 90%, E top 4 / median 1.25-1.31 at season 20
         RC GATE (MC 15/11): giants.py gate PASS on the rc's rules (AGEING YES); rerun after every rules.py change
         C6 rules (15/11): A 3 tail cases, all French; Davide 15/11 interim A_TAIL 3, then option 2.
     [x] option 2 (Davide 15/11, choice "B"): a top league's brand0 = half its real 2024-25 income (Brazil 2024,
         data/revenue-2425.tsv: ENG/ESP/FRA/BRA/ITA; PARMA left out, weak figures marked) and half its squad value
         (formula (a), MC 15/11: owner-funded COMO / CRUZEIRO keep their place). R2 (replace a sold starter first)
         dropped and removed: every form that kept the market alive measured as no R2. France interim sentence
         removed from README + notes. Gate with AGEING YES: PASS, 0 tail cases.
         AGEING NO (no youngsters at all): the big clubs fade a little, E 1.21-1.25 at season 20 (below 1.25),
         accepted by Davide 15/11 (B) and told in README + notes ("big CPU clubs fade ~6% over 20 seasons");
         youth renewal for NO = think-only idea, internal/cpumarket/giants/YOUTH-NO-IDEA.md
     [~] each country's own transfer windows (row 13, MC 22/11): window instances by home group, a club follows its
         home's windows (Q9 CHOSEN: clubs register with their FA), homes without pack windows the default ones
         (engine ABI 9 + oracle 82b3150; hooks to come); one CPU move a player per window of his club's country, a
         free agent at any begin (CHOSEN, MC 22/11: no club, no federation; twin test_row13_moved_other_window);
         Q5 = B (Davide 22/11 "1B"): real dates, no clip - windows open across the career's season roll, a country's
         own season end allowed mid-window (MC's C6 ruling); open groups at once 53 on 403c20 (cap 64, MC 22/11);
         one season end per country per career season asserted (oracle check_ends, red twin).
         NOT IN 4.3 (MC 26/11): CPU-CPU keeps the 4.2 rules; the in-season window driver = 4.3.x / 5.0 (owner Mercato);
         README + notes say "their own windows will come in a later version"
     [~] the player's transfer windows (Davide 26/11, MC 26/11 rulings): SMW5 format 5 (WINH per home + CODEH, from
         cal.winh), purchases outside the home's window -> the chairman's WIN_MSG (4 langs, cseg_584D7 message 2),
         weekly offers only from clubs with an open window (FIFA: the buyer's window), youth any week (BuyPlayerMenu
         exempt), mkt_win_on (default 1) for Shaved's OPZIONI row (labels PROVISIONAL: FINESTRE MERCATO / TRANSFER
         WINDOWS / FENETRES MERCATO / TRANSFERFENSTER = SI|NO ...). Twins test_cal_winh, test_mktbin_winh,
         test_mktmoves_windows / _winmsg; DOSBox mkt_win_closed + mkt_moves_lift. RELEASE GATE (MC 26/11): real
         windows (tw_apply, Panchina) - cal.py --release-gate in buildrel.sh aborts the final build on a default window
         / Italy's summer not 47..64 / Italy closed at week 48 (test_cal_release_gate)
     [x] item 1 / 7a (MC 26/11; Davide 26/11 via Regia "follow the real world"): deals with a market club write no
         entry in the game's list of CPU squad changes (careerForeignMarketPlayers; a sale of a player with cards /
         injuries still does: +27 kept) - not visible. The player's own 6 purchases + 6 sales a season and the weekly
         offers' cut-off are LIFTED with the market on (mkt_unration 1; market OFF / GAMEPLAY ORIGINALE = the
         original); squad max 30 (cseg_584D7) unchanged; the player's club has no windows (as the original; human
         windows = an option for Davide, Regia 26/11). README + notes section. Host twins test_mktmoves; DOSBox
         mkt_moves_lift (buy past the ration, squad 30 refused, DISATTIVATO red twin); 8+8 / 5 / 5 after 43-mktx
     [x] item 2 / 7c (Davide 24/11, translist-43-study.md §7c): the 2 deals between matches (timeToNegotiate) LIFTED
         with the market on (mkth3 mkt_ttn_s at the two `sub`, mkt_negot 1; market OFF / GAMEPLAY ORIGINALE = the
         original); no save change. README + notes section. Host twin test_mktmoves_negot; DOSBox mkt_negot
     [ ] 1996-97 ages from benefactor_r's table (OpenSWOS Career+ fork; measure only, internal/ages9697): credit in
         README + notes if adopted (promised by Davide 15/11); no player-visible text until Davide adopts it
     [x] Gueye fix (Tally BARI.CAR 29/11; MC + Regia scope v2, MC final 29/11): w_chg applies the CPU squads' change list
         to every rebuilt W1 (cup TMD) record (= cseg_243BD, no duplicate guard: MC 29/11); A2 = the W1 records in the
         market's sweeps (MC 29/11 P1 + J1: fresh at every load +6 ticks at CYCLES 26800, the job end's old club, all at a restart; never in the full non-fresh sweep: +250); R = a 4.2 .CAR's
         list remapped once at load through DATA\PREVSLOT.W5 (new file, 40,096 B, in the patcher; World 2026-27 only,
         marker MKT0.ageing bit 7), plus (b) the dup draw from POOL05 (seeded by team word + place). Texts: "Players you
         bought no longer reappear..." + "Careers from 4.2" (EN + IT, MC's text 29/11). Harness world_tmd_changelist,
         world_tmd_buy43 (+ red twins); host test_mktprevslot, test_mktw1 -->
## English

**SWOS 96/97 Mod 4.3 (draft)**

### What's new

#### Database editor (EDIT CUSTOM TEAMS > DATABASE)
edits the players of the real teams, 1996-97 or World 2026-27 (the main menu's world setting): names, value and skills as in EDIT CUSTOM TEAMS, and the role of an outfield player: FIRE on his role (the letters at the end of his row) gives the next of RB LB D RW LW M A. A goalkeeper stays a goalkeeper and an outfield player never becomes one. A new role changes where the player plays when ROLES is on and how the computer uses him; value, skills and stars stay the same. Every team keeps at least 2 defenders (RB LB D), 2 midfielders (RW LW M) and 2 forwards (A) among its 16: a change that would leave fewer is refused with a message, and the player goes back to his line's first role. Kits stay as they are there; team name, coach, faces and shirt numbers change as in EDIT CUSTOM TEAMS; RESET TEAM brings the team back as the game has it, and DB in the top right corner shows you are editing the database. Leaving the editor with unsaved changes asks SAVE or ABORT: SAVE writes DBEDIT.EDT in one safe step (a damaged old file is kept as DBEDIT.BAD); when 2048 players are already changed the database is full and OK says so. EXPORT, IMPORT and MERGE, in the same menu, share the database as a NAME.EDT file in the game folder: EXPORT saves it under a name you choose, IMPORT replaces your changes with the file's (after a confirmation), MERGE adds the file's changes to yours (where both change the same player, the file's version wins; if the two together pass 2048 players nothing is merged and DATABASE FULL says so). A damaged or unknown file is refused with INVALID FILE and nothing changes; the names DBEDIT and CUSTOMS are reserved (the game's own files). Under SWOS++, IMPORT and MERGE are not available (a message says so); EXPORT works.

#### Every field of a player is its own stop
in EDIT CUSTOM TEAMS and in the DATABASE editor a player's row reads, left to right, FACE, SHIRT NUMBER, NAME, STARS and ROLE, and the cursor stops on each of them: move onto one and press FIRE to change that one only. FACE gives the next look (hair and skin); NUMBER is typed or set with UP / DOWN, and a number another player already has swaps with his; NAME is typed; STARS as below; ROLE gives the next of RB LB D RW LW M A (in custom teams too, with the same rules as in the database). The TEAM NAME and the COACH can be changed in the database as well. A name needs at least one letter or digit and only the characters the game can show: otherwise INVALID NAME, and the old name comes back. Renaming a club changes its name only: its kits, its goalkeeper's kit and its history stay with it.

#### The transfer market in World 2026-27 careers
Every new World 2026-27 career now starts with the transfer market of this version: your club has no limit of 6
purchases and 6 sales, buys only in the real transfer windows, and players' ages show on screen (all below). It is
on by itself; there is nothing to choose when you start a career. The computer's clubs still trade among themselves
as in 4.2. A World 2026-27 career started before 4.3 gets it too, from the end of the season you are playing: until
then it plays as before, with no message, and at that season end the computer clubs' market is prepared, once per
career: a PLEASE WAIT: PREPARING MARKET line shows meanwhile, up to about half a minute in DOSBox and up to about a
minute on slower machines such as a MiSTer (the game is not stuck). Players you had sold before 4.3 may show up as
free agents when the market starts. Under SWOS++ it works the same way.

#### Your own transfers: no limit of 6 purchases + 6 sales, no limit of 2 deals between matches
In a World 2026-27 career your club no longer has a limit of 6 purchases and 6 sales a season: the chairman's message
refusing more purchases or sales no longer comes, and offers for your players, and players offered to you, keep
coming all season. Real football has no such count. You can also make as many deals as you like between two matches:
the original allowed two, then the chairman said there was no more time to negotiate before the next game. Your squad
still holds at most 30 players. With GAMEPLAY ORIGINAL the original limits stay.

#### A longer transfer list (asked by Enzo)
In a World 2026-27 career the players you put on the transfer list are no longer limited to 5: the list holds your
squad size minus 16, at least 5 and at most 32 (a squad of 25 lists 9, a squad of 30 lists 14), so selling all of
them still leaves you 16 players, a full team and bench. With more than 5 the list scrolls: DOWN on its last row, UP
on its first. With GAMEPLAY ORIGINAL you see 5, as in the original game; the others are kept and come back when you
switch back. The whole list is saved with the career.

#### Transfer windows
In a World 2026-27 career you can buy players only while your country's transfer window is open: summer and winter,
with the real 2026-27 dates. Outside it the chairman tells you the transfer window is closed. Offers for your players
come only from clubs whose own window is open, so you can sell abroad while the buying club's window is open (FIFA
rules: only the buying club's window counts). Youth signings are allowed in any week. The computer's clubs still trade
among themselves as in 4.2. The windows can be switched off in OPTIONS (TRANSFER WINDOWS = NO). With GAMEPLAY ORIGINAL
there are no windows, as in the original game.

#### A computer club's squad on screen
In a World 2026-27 career a computer club's squad screen shows its 16 best players by role, always with two
goalkeepers, the first one in goal; the others stay in the club and can come into the 16 later, for example when you
buy one of its players. A player keeps his place in the list while he stays; a new one, such as a player you sell to
that club, takes the place, and the shirt number, of the player he replaces. A new player in a place that was empty
takes number 1 if he is a goalkeeper and 1 is free, otherwise the first free number from 12 up. A club promoted or relegated
between Serie C and Serie D keeps its own players.

#### Friendlies and the bench (reported by Enzo De Luca)
the pre-season friendlies of a career in the World 2026-27 now use the bench of the two clubs' leagues, as the friendlies of the main menu do; an injured or suspended reserve no longer stops PLAY MATCH, he is just left out of the match. Friendlies between Serie D clubs use the Serie D bench of 9 (they played with 5 before).

#### Substitutions on the competition info screen
The substitutions line of the COMPETITION INFO screen (STATS) of a league, cup or tournament of the World 2026-27 now shows the real rule: how many players may be substituted and how many you can name on the bench (for example 5 of 15 in Serie A, 5 of 12 in the Champions League), as the match itself uses. The same screen's RELEGATED TEAMS still counts the direct relegations only (Serie A shows 2, 3 go down). Serie A's third relegation: the 18th goes down with the 19th and 20th, unless the 17th and 18th finish level on points; then they play the SERIE A RELEGATION PLAY-OFF, as in FIGC Comunicato Ufficiale 244/A: two legs and, if level on aggregate, penalties (no extra time, no away goals). It is not played when one of the two clubs is in the final of a UEFA cup: the better placed stays up.

#### Players' ages on screen
In the transfer lists, in other clubs' squads and on the offer screens, a player's age now follows his club, for
example (JUVENTUS) 31. In OPTIONS, a new row **PLAYERS COLUMN** (COLONNA GIOCATORI, COLONNE JOUEURS,
SPIELERSPALTE) switches the right-hand column of your squad, of the squad screen before a match and of the tactics list
between **VALUE** and **AGE** (VALORE / ETA', VALEUR / AGE, WERT / ALTER). You can also switch it right on your
squad screen or on the screen before a match: press FIRE on your team's name at the top (with the joystick or pad, go
up from the first player; before a match, up to the kits button and then right). It is the same setting as the row in
OPTIONS. The choice is saved with the career; a new career starts with the one set in OPTIONS. A player's age is the
one he reaches in 2026, the career's first year, and it stays the same season after season. Ages are shown in World
2026-27 careers started with 4.3, never for players whose birth year is not known or that the game itself makes up.
The age is kept in a spare byte of each player's record, so saves do not grow.

#### Opponent style (GAMEPLAY > OPPONENT STYLE, page 2; in preparation)
The computer team you play against can play a style of its own. With **NO** (the default) it plays as in the original game; **BY CLUB** gives each club its own style (in preparation); the other values give every computer opponent the same style. **LONG BALL**: long balls forward instead of short passes. **HIGH PRESS**: it closes you down fast. **COUNTER**: it wins the ball and goes forward quickly. **PHYSICAL**: the computer tackles from further away and more often from behind, so there are more fouls, and more cards. **POSSESSION**: in preparation. It works with every DRIBBLING setting, CLASSIC too. GAMEPLAY ORIGINAL, SWOS++, training games and matches without a human player keep the original game. Saved with the career; older saves load NO.

#### Player strength in EDIT CUSTOM TEAMS (idea of Gianfranco)
every player now shows his value as the game's own stars (the ones on the squad screens of friendlies and cups, half a star to five). FIRE on a player's stars (their own stop on his row) lights them: UP / DOWN raise or lower him by half a star, and his seven skills follow together, so he really plays better or worse, not just costs more. FIRE on the lit stars opens a panel with the seven skills one by one (UP / DOWN choose a skill, LEFT / RIGHT set it from 0 to 7, his key skills in yellow stay key skills); the value is always the sum of the skills, as in the original game. A goalkeeper has seven skills of his own instead (distribution, kicking, high balls, one on one, handling, diving, reflexes): his panel opens on his value, DOWN reaches his skills. The first time you change one, all seven start from his value, so he plays the same until you move them; his value stays as you set it, and once he has skills UP / DOWN on his stars move all seven by one. They count with GAMEPLAY > KEEPERS: BY SKILLS; with KEEPERS: ORIGINAL (the default) his saves follow his value, as in the original game (his kicking and passing follow his skills either way, as they always did). ENTER keeps the change, ESC undoes it. The edits are saved with the team as usual (CUSTOMS.EDT, same file format). A custom team can also be picked in a career, so an edited team is stronger there too.

#### Goalkeeper skills (idea by David; GAMEPLAY > KEEPERS: ORIGINAL / BY SKILLS, default ORIGINAL = saves by value, as in the original game)
with BY SKILLS a goalkeeper who has skills of his own plays by them instead of by his value alone: diving (speed) = how fast and how far he dives, reflexes (finishing) = how early he reacts to a shot, handling (ball control) = catches instead of parries, one on one (tackling) = point-blank saves, high balls (heading) = how high he comes for a cross (from a little lower than today at 0 to a little higher at 7), each plus the same match bonus his value gets today (+1 or +2, +1 against a player-coach). Distribution and kicking (passing, shooting) already counted in the original game, for every player and for keepers too: they do not depend on the option. A goalkeeper whose seven skills are all 0 plays by his value whatever the option, exactly as before; so do all keepers with GAMEPLAY ORIGINALE, with SWOS++ and in a training game. All keepers of the mod's own worlds and packs now have all seven at 0, like almost every keeper of the original teams: in 4.2 many of them (the 1996-97 expansions, Europe 1984-85, the historic and generated clubs) carried skill values copied by accident from the outfield ratings, which made them run faster and kick and pass farther than the original game's keepers; now they move and kick like the original ones. Keepers you rate yourself in EDIT CUSTOM TEAMS keep their skills. His value (price) never follows his skills. The choice is saved with the career (same save format: older saves load KEEPERS: ORIGINAL).

#### 1996-97 world: positions, nationalities and values of some players corrected
91 players of the original 1996-97 teams, each change checked against a second source (Wikipedia or a football statistics site); where the sources disagreed, a third one decided (national-team caps, the club's history or a statistics site), and a player stays as in the game when no third source settles it. 83 players now have the nationality they really played for, most of them British and Irish players who had the wrong one of the home nations (they now show up for the right national team); Paul Conway (Carlisle) is American. 5 positions: Dragoslav Jevric of Red Star Belgrade is a goalkeeper (the squad held his name twice; the second one is now the keeper), Benjamin Clement (Laval), Sebastian Henriksson (Orgryte) and Karapetyan (Los Angeles) are forwards, Patrick Pothuizen (NEC) is a defender. 3 values: Cafu (Palmeiras) up from 22 to 39, Alvaro Benito (Real Madrid) down from 35 to 9, Andy Gray (Leeds) down from 23 to 8; a player's value is the sum of his skills, so his skills change with it and he really plays better or worse. The full list with every source is in packs/fixes-9697.tsv.

#### Preseason friendly and play-off names after loading a career
a career saved with another version, or in another language of the game, could show a wrong name on the fixture list for a preseason friendly or a one-match play-off after you loaded it (a few letters of another name, such as "AMPEONES" or "GIORN. 1"). After loading, the game now writes these names again in the language you are playing.

#### Players you bought no longer reappear at their old cup club (World 2026-27; reported on the bug form)
players you bought no longer reappear at their old cup club after loading a career: a player bought from a club that plays a continental cup (for example Villarreal) came back to that club's list after loading, and you could buy him a second time, while the player who had taken his place was lost. Now the club keeps the player who replaced him, after every load, also in careers saved with an earlier version.

Careers from 4.2: at the first load in 4.3, the changes your transfers made to CPU clubs' squads are carried over to the 4.3 squads, so no club lists the same player twice. If the player a replacement stood in for has left that club in 4.3, the club keeps its 4.3 player. The CPU transfer market stays off in these careers, as before.

#### Friendly goals no longer count as league goals (reported by Jacopo, Gianmarco and Pietro)
the goals of the preseason friendlies were added to the league's top scorers, so the opponents' players could show up in your league's scorer list. Friendlies now count in no scorer list, as in the original game.

#### The New Zealand National League final: a clearer name (reported by Enzo)
on the fixture list the final of New Zealand's National League read "NL CHAMPIONS.", easy to take for the OFC Champions League. It now reads NATIONAL LGE.

#### MANAGEMENT RECORD: TO BE PLAYED for a cup you have not entered yet (reported by Enzo)
a club that skips the first round of a cup (a bye, such as AUCKLAND CITY in the Chatham Cup) was shown in the record as knocked out in round 1 before playing a match. It now reads TO BE PLAYED until its first match; after it, the record is the usual one (still in, or the round where it went out). A club with a first-round bye beaten later now shows the right round: knocked out in its first match, it read "KNOCKED OUT IN ROUND 1"; now it shows the round it really went out in (ROUND 2, or the quarter-final when the cup is down to its last 8). In a cup with byes, a club knocked out in round 1 now always has its cup line in the record: in 4.2 some of them (such as PETONE in the Chatham Cup) had none.

#### All four preseason friendlies in VIEW COMPETITIONS (reported by Enzo)
the friendlies entry of VIEW COMPETITIONS showed only the last friendly. It now lists the four friendlies of the season: those already played with their score, the others still to be played. A career saved with an older version shows that season's friendlies without their scores; from the next season the scores are back.

#### New Zealand National League Championship scorers (reported by Enzo)
LEADING COMPETITION GOAL SCORERS of the New Zealand NL CHAMPIONSHIP listed international cup goals (OFC, Intercontinental) of players from every loaded club, foreign ones too, instead of championship goals. It now lists only the players of the championship's clubs, with their league goals. The same applies to the Italian POULE SCUDETTO. One limit: the game has a single league goal counter, so the number also includes the season's regional league goals (NORTHERN, CENTRAL, SOUTHERN), not only the NL Championship's. The Intercontinental's top scorers list is unchanged.

#### No trial players (career; TRANSFERS > BUY PLAYER)
the TRIAL button has a tenth value, NONE (AUCUN / KEINE in the French and German games): while it is set no player joins your club on trial; players already on trial stay or leave as before. Saved with the career; a career saved with an older version starts with ANY, as before. The README now also describes the 4.2 TRIAL and QUALITY+ buttons and the YOUTH page (six boys of your club's youth team, one signing a month, no fee), which the 4.2 notes left out.

#### Set-piece takers (in preparation)
the free-kick, penalty and corner takers you pick also apply when you only coach the team (COACH: the computer plays its matches).
- **CHI TIRA? / WHO TAKES? in a match:** when your team has a free kick, a penalty or a corner and the ball is waiting for the kick, the bench key opens your line-up (the bench's own list, titled for example "CORNER: WHO TAKES?"). Pick a player with up / down and FIRE: he walks to the ball and takes this kick; the next one goes back to your takers list. FIRE on the title opens the normal bench (substitutions, formation); left / right, the bench key again or ESC close the list without changes. The game stands still while it is open. It works only with TAKERS set to CHOSEN, and only for your own team's kicks.
- **In the set-piece practices:** you choose the taker the same way when the ball is placed; he keeps taking the next attempts. Your saved takers list does not change.
- **The goalkeeper can't be chosen as a taker** (neither on the TAKERS page nor in the list).


#### Oceania, Asian and CONCACAF champions in their own cup again (thanks to Enzo)
The holders of the Oceania / Asian / CONCACAF champions cup (OFC Champions League, AFC Champions League Elite, CONCACAF Champions Cup) no longer skip it the season after playing the Intercontinental Cup. Before, the winner played only the Intercontinental the next season and lost its league place in its own cup, so a club that kept winning could play that cup only every other season; now it plays both, when its league position qualifies it. Your club and the computer's clubs alike. Holders of the Libertadores, the Sudamericana and the African cups: unchanged. Careers in progress: from the next season end.
#### A continental final you play now always counts (reported by Enzo)
When your club played a continental final and a cup of its own country started right after it (for example AUCKLAND CITY: the OFC Champions League final, then the New Zealand National League Championship), the final could be forgotten. A final you play now always counts: a LOST final no longer hands the title to your club, and the real winner is the holder next season (it plays the Intercontinental Cup and keeps its place in the cup). A won final makes your club the holder, as before. Careers in progress: from the next continental final you play (a season already over keeps what it recorded).
#### MANAGEMENT RECORD: each continental cup keeps its own result (reported by Enzo)
When a cup of your club's own country took the continental cup's place in the season (AUCKLAND CITY: the OFC Champions League final, then the New Zealand National League Championship), the record's line for the continental cup showed the result of the cup that came after it: a won final could read as lost, a lost final as WINNERS. The line now keeps the continental cup's own result (WINNERS, FINALIST, or the round your club went out in), at the season end and whenever you open MANAGEMENT RECORD, after a load too. The New Zealand Championship has a line of its own only when your club wins it; otherwise the record does not show it. Careers in progress: from the next continental cup that hands its place over in the season.
#### ROLES: a full back on his own wing (asked by Marco)
With ROLES YES a right back fielded as right winger, or a left back as left winger, loses exactly half of the skills he would lose out of position (on the other wing, in the middle or up front he loses as before); you can already see it in the player's price on the squad screen. Prices move in whole steps: the screen shows the nearest step, the match uses the exact value. It works the same on the right and on the left and for both teams, with edited tactics too (when the wing has its mirror slot on the other side).

#### A CPU club that buys your player drops a reserve, not a starter (asked by Marco)
When a CPU club buys one of your players, the player it loses to make room is now its least valuable reserve (the bench of its line-up), never a starter. Before, the player taken out could be one of the club's first eleven, and your player took his shirt. A club's reserve goalkeeper stays unless your player is a goalkeeper or the club has three. With the CPU market on, the buyer's squad keeps the change after saving and loading, in the club's league squad and in its cup squad.

#### Shirt 16 for new players (reported by David)
Young players on trial, and the reserves that fill a squad, no longer all get shirt 16: they get the lowest free number. A player you buy into a team whose shirt numbers were set with an external editor no longer takes a number another player of your squad already has: he keeps his own if it is free, otherwise he gets the lowest free one.

#### Contrasts
the 4.2 notes said that CPU defenders tackling more often would come in 4.3. That promise is withdrawn: the defenders keep pressing as in 4.2.

#### Diving headers as in the original game (Marco's report)
A diving header (the header with the stick held to the side, or with no direction) flies as in the original game again, whatever SET PIECES and ROLES say. In 4.2 SET PIECES REALISTIC / ARCADE, and ROLES YES in the opponents' penalty area, flattened it like the other headers; they now change only the ordinary jumping header.

#### Headers down with a double tap (OPTIONS -> GAMEPLAY CUSTOM)
A new row on the second GAMEPLAY CUSTOM page, HEADERS: NORMAL (as before, the default) or DOUBLE TAP. With DOUBLE TAP, press FIRE twice quickly as the high ball arrives (the first press a moment before the ball is close) to head it down: the jumping header goes down when you meet the ball in the opponents' penalty area, as a good header placer's does. The two presses must come within about a quarter of a second; one press = as before. It works with ROLES on or off, and in training games too. It is for the teams you control (not the computer's; with two players, each player's own two presses count for his own team) and for the ordinary jumping header only: the diving header (stick to the side, or no direction) and the lob (stick back) stay as they are. SWOS++ and GAMEPLAY ORIGINAL keep the original game.

#### Your options are remembered (asked by Alessio)
The choices in OPTIONS and on the GAMEPLAY CUSTOM pages (DIFFICULTY, DRIBBLING and every value of CUSTOM DRIBBLING, SET PIECES, CPU RED CARDS, CPU INJURIES, GOALKEEPER INJURIES, GAMEPLAY ORIGINAL / CUSTOM, ROLES, KEEPERS, HEADERS, OPPONENT STYLE) are kept when you quit the game: the next time you start it they are as you left them. The game keeps them in a small file, MODOPT.DAT, in the game folder, written when you change an option. Loading a career still uses the options saved with that career, as before, except the values of CUSTOM DRIBBLING, which a career does not save: those stay the ones you set last. Without MODOPT.DAT, or with a damaged one, the game starts with its usual options (delete the file to go back to them). With SWOS++ the file is kept, but the game plays as the original, as before.
#### Custom gameplay settings survive closing and reopening the game (reported by David)
Custom gameplay settings are kept after closing and reloading the game (thanks David). This is the MODOPT.DAT fix: the values of the GAMEPLAY CUSTOM pages, CUSTOM DRIBBLING included, keep their effect after you restart the game.

#### Serie D: the play-off / play-out after a last-day tie-break is played
Serie D: after a tie-break play-off on the last day, your club now plays the following play-off / play-out, and the result counts.

#### The receiver no longer stands still (Marco's report)
In the original game a short pass along the ground that stopped before your team-mate could leave him standing still, watching the ball. Now, when the ball is clearly going to stop short of him, he goes to fetch it (the game's own run to a loose ball: the nearest man chases it). It acts with GAMEPLAY CUSTOM and for the teams you control (the computer's players already meet the ball); GAMEPLAY ORIGINAL and SWOS++ keep the original game.

#### "+N" next to the last reserve
When a club has more players than fit on the squad screen, a yellow "+N" (for example "+9") shows next to the last reserve: N more players are in the squad (it is not a graphics glitch). Press FIRE on that row to scroll through them. (This has been in the game since 4.2; it was missing from the notes.)

#### Real transfer windows for every country
Real 2026-27 transfer window dates for every country (Kosovo's summer window provisional).

#### The real eleven in the historic seasons and the World Cup 1934
in CLASSIC SEASONS (Italy 1947-48, DDR 1988-89) and in the World Cup 1934 the teams start with their real eleven of the time: Italy 1947-48 and DDR 1988-89 field the players with the most league appearances of that season (Valentino Mazzola now starts for Torino), the World Cup 1934 the line-up of each nation's first match whose eleven are all in the game's squad. Each Italy 1947-48 and DDR 1988-89 eleven still fills its tactic's roles: when the most-used players leave a role short (too few defenders, midfielders or forwards), the most-used player of that role takes the place of the least-used one of a crowded role. World Cup 1934 teams line up as in a real match of the tournament, even where that eleven leaves a role short (USA one midfielder, Spain one forward). The teams are as strong as before, because a player who comes into the eleven takes over the skills of the one who leaves it; only in DDR 1988-89 Lok Leipzig and Stahl Brandenburg are a little weaker, because the players who played most that season (Halata at Lok, Gumtz and Jeske at Brandenburg, ahead of Steffen Freund) keep their own real ratings, which are lower. Where the sources of the time name a team's system, its tactic follows it: the WM ("sistema") of Torino and Internazionale plays 3-4-3, Triestina's "mezzo sistema" and Salernitana's "Vianema" play SWEEP, and the 1934 nations (Italy's "metodo", the others' 2-3-5) play 3-4-3, as SWOS has no tactic with two defenders. The other teams keep their tactic, and Juventus and Internazionale keep their eleven (their 1947-48 appearances are incomplete). Shirt numbers follow the new eleven, as teams wore them then: the goalkeeper has 1 and the others 2 to 11 in the order of their positions, from the back to the front.

#### Real line-ups in the big leagues
World 2026-27 teams line up as in the current season's real matches: besides Serie A and Serie B, the clubs of the
first divisions of England, Spain, Germany, France, Portugal and the Netherlands now start with the players who have
started most in each role in this season's league matches, on the formation they have used most, with the bench by
call-ups and minutes.

#### Starting line-ups in their real roles
Some clubs' starting line-ups now put their players in their real roles.

#### Serie C groups (World 2026-27)
The groups of Serie C are redrawn every summer again, also in careers that had several second teams (Juventus Next Gen, Milan Futuro, Inter U23...) in the same group: when the rules cannot all be kept, the game drops first 'not in the group of last season' (never two second teams in one group stays) and, with more second teams than groups, puts one in each group and places the others by geography; it no longer leaves the groups as they were.

#### Bench goalkeepers (World 2026-27)
The bench goalkeeper is the one with the most minutes played (Serie A and Serie B) and, in the other leagues, a goalkeeper from the extras who is worth at least twice the bench keeper takes his place in the squad of 16, so a real second keeper is no longer left among the extras with a very low price (for example Svilar at Roma).

#### Player skills revised (World 2026-27)
the skills of the players of England, Spain, France, Germany, Italy, the Netherlands and Portugal were revised with data from Football Manager 27 (a derived value, never copied: the total strength of a player stays the same, only how it is split between the skills changes). Coverage is complete for the top divisions of England, Spain, Italy, Germany and France; in Portugal and the Netherlands only part of the players are in the data (about two thirds and a half of the top flights), and in the lower divisions (above all Serie C and Serie D) most are missing: these players keep their old skills.

#### Shirt numbers (World 2026-27)
Shirt numbers: an outfield player whose real number was not known no longer takes the 1 of his club's goalkeeper (338 clubs had one such player, reported by Playaveli); he gets the first free number from 12 up, and two players of a club never share a number.

#### Foreign transfer list (World 2026-27)
Foreign transfer list (World 2026-27): the players you can sign from abroad at the start of a career now also come from the top leagues of the countries that are not in the world (for example Uzbekistan, Thailand, Indonesia, Vietnam, Iraq, Nigeria, Senegal), at their real values, and the pool clubs no longer have two players with the same shirt number. The list still has no stars, as in no other part of this world: the real stars already play in the clubs of the world, so the foreign players left are the second-tier and far-away ones.

#### Stadium names (World 2026-27)
153 clubs, mostly Serie D (for example Ischia, reported by Francesco Pergola), had no stadium name on the versus screen because their team-file position had changed since the list was made; the list now follows the current team files, so every club with a known ground shows it (2016 clubs).
Stadium names added for 9 more Serie D clubs.


#### 1996-97: the Intercontinental Cup and the UEFA Super Cup
the Intercontinental Cup is no longer lost when you also play the UEFA Super Cup: the Super Cup is played after it, in the first free week (as in reality: Intercontinental 26 November 1996, Super Cup 15 January and 5 February 1997). And it is no longer skipped after loading a save made between the end of the season and the first week of the next one.
#### Goalkeeper kit set by hand (reported by David)
A keeper kit chosen in SELECT KITS (this match or always) is now worn whatever the referee wears; before, a colour that clashed with the referee's shirt (for example a maroon keeper with the black referee, in a match against a yellow team) was dropped for the automatic colour. It still falls back to the automatic colour for that match only when it clashes with the other team's shirt or is the other keeper's colour; the kit you set stays stored. The automatic choice is unchanged and still avoids the referee.

#### SELECT KITS remembers ALWAYS (reported by Francesco)
In a career, once you have stored a keeper kit with ALWAYS, SELECT KITS now opens on ALWAYS at every following match, also after a season end and after loading the career. Before, the switch went back to JUST THIS MATCH at every match: the stored kit was still worn, but a change you made there counted for that match only, and the next match brought the old kit back.
#### 1984-85 world: real kits for 18 clubs
The 1984-85 world: real kits for 18 clubs from their 1984-85 season (some details provisional); 325 more clubs no longer wear a random club's kit. In all, 343 clubs have new kits against 4.2.

### Good to know
- A World 2026-27 career save now writes a second file next to the .CAR with the same name and the extension .MKT: it
  holds the transfer market's data. Keep the two files together when you copy a save.
- If the .MKT of a career is missing or does not belong to that save (for example a .CAR copied without it), the
  career still loads: a message says the CPU market data are missing, the computer's clubs keep their squads as they
  are, and the market starts again by itself at the end of the season.
- Saving or loading a World 2026-27 career started with 4.3 takes a few seconds more on a real PC or a MiSTer: a
  line at the bottom of the screen says PLEASE WAIT: SAVING or PLEASE WAIT: LOADING meanwhile (ATTENDERE in Italian,
  PATIENTEZ in French, BITTE WARTEN in German).
- Starting a new World 2026-27 career takes a few seconds too: the line says PLEASE WAIT:
  PREPARING MARKET (ATTENDERE: PREPARAZIONE MERCATO, PATIENTEZ: PREPARATION MERCATO, BITTE WARTEN: MARKT WIRD
  VORBEREITET).
- The transfer market needs at least 16 MB of memory (the DOSBox and MiSTer default). With less, the game runs
  with the market off (no windows, the limit of 6 + 6 as before), with no message; it starts by itself at a season
  end on a machine with enough memory.
- When you take a job at another club, the club you leave keeps the players you had (the ones you sold are gone).

#### Names with a real joystick
in 4.2 the stick's directions did nothing while typing a name with a real joystick or pad (MiSTer z486 / ao486, DOSBox with a joystick): only FIRE worked. Now UP / DOWN / LEFT / RIGHT work there too, as on the keyboard arrows.

#### SEASON mode: the extra cup (World 2026-27)
In SEASON mode of the World 2026-27 the calendar and VISUAL. COMPETIZ. still list the mod's extra national cup (for example the Coppa Serie C) for every club of the country, also for a club that cannot enter it (a Serie A club). The game simulates it and it does not touch your club. Hiding it is planned for 4.3.x. (The original 1996-97 SEASON is unchanged.)

#### Shirt numbers centred in the bench list
In the list of substitutes during a match, the shirt numbers are now centred in their column (before, a one-digit number sat right against the name). Two-digit numbers look as they did.

#### Kits that look alike (known limit)
The automatic kit choice accepts a pair of kits when they only share one colour, so a few matches still come out with two similar shirts: for example Inter (blue and black stripes) against Udinese in their plain blue second kit. The kit data is right (Udinese's real second kit is plain blue); the choice rule is the game's own. A better rule is planned for 4.3.x; until then you can change the kits by hand in SELECT KITS before the match.

#### Preseason friendlies: what the calendar shows (correction to the 4.2 notes)
The 4.2 notes said that the friendlies "are in the calendar". More exactly: the page PRESEASON FRIENDLIES lists all four opponents from the start. In the calendar a friendly appears only after the previous one has been played, one at a time, so at the start of the summer you see just the first.

#### Preseason friendlies: the list title in VIEW COMPETITIONS
When you open the friendlies entry in VIEW COMPETITIONS, the screen shows all four preseason friendlies and its title is now the plural, as the game's own record names it: FRIENDLIES / AMICHEVOLI / MAT. AMICAUX / TESTSPIELE (in 4.2 it said the singular, as for a single friendly). A single friendly, and the calendar, keep the singular.


## Italiano

**SWOS 96/97 Mod 4.3 (bozza)**

### Novità

#### Editor del database (MODIFICA SQUADRE > DATABASE)
modifica i giocatori delle squadre vere, 1996-97 o Mondo 2026-27 (l'impostazione del mondo nel menu principale): nomi, valore e abilità come in MODIFICA SQUADRE, e il ruolo di un giocatore di movimento: FUOCO sul suo ruolo (le lettere in fondo alla riga) dà il successivo tra TD TS D AD AS C A. Un portiere resta portiere e un giocatore di movimento non diventa mai portiere. Il nuovo ruolo cambia dove il giocatore gioca con RUOLI acceso e come lo usa il computer; valore, abilità e stelle restano gli stessi. Ogni squadra tiene almeno 2 difensori (TD TS D), 2 centrocampisti (AD AS C) e 2 attaccanti (A) tra i suoi 16: un cambio che ne lascerebbe meno viene rifiutato con un messaggio e il giocatore torna al primo ruolo del suo reparto. Le divise lì restano come sono; nome della squadra, allenatore, facce e numeri di maglia cambiano come in MODIFICA SQUADRE; RIPRISTINA riporta la squadra com'è nel gioco, e DB in alto a destra ricorda che stai modificando il database. Uscendo dall'editor con modifiche non salvate il gioco chiede SALVA o ABBANDONA: SALVA scrive DBEDIT.EDT in un solo passo sicuro (un vecchio file danneggiato resta come DBEDIT.BAD); con 2048 giocatori già modificati il database è pieno e OK lo dice. ESPORTA, IMPORTA e UNISCI, nello stesso menu, condividono il database come file NOME.EDT nella cartella del gioco: ESPORTA lo salva con un nome a tua scelta, IMPORTA sostituisce le tue modifiche con quelle del file (dopo una conferma), UNISCI aggiunge le modifiche del file alle tue (se entrambi cambiano lo stesso giocatore vince la versione del file; se insieme superano 2048 giocatori non si unisce nulla e DATABASE PIENO lo dice). Un file danneggiato o sconosciuto viene rifiutato con FILE NON VALIDO e non cambia nulla; i nomi DBEDIT e CUSTOMS sono riservati (i file del gioco). Con SWOS++, IMPORTA e UNISCI non sono disponibili (un messaggio lo dice); ESPORTA funziona.

#### Ogni campo di un giocatore è una fermata a sé
in MODIFICA SQUADRE e nell'editor del DATABASE la riga di un giocatore si legge, da sinistra a destra, FACCIA, NUMERO DI MAGLIA, NOME, STELLE e RUOLO, e il cursore si ferma su ognuno: ci vai sopra e premi FUOCO per cambiare solo quello. FACCIA dà l'aspetto successivo (capelli e pelle); il NUMERO si scrive o si cambia con SU / GIÙ, e un numero che ha già un altro giocatore si scambia con il suo; il NOME si scrive; le STELLE come sotto; il RUOLO dà il successivo tra TD TS D AD AS C A (anche nelle squadre personalizzate, con le stesse regole del database). Anche il NOME DELLA SQUADRA e l'ALLENATORE si possono cambiare nel database. Un nome deve avere almeno una lettera o una cifra e solo i caratteri che il gioco sa mostrare: altrimenti NOME NON VALIDO e torna il nome di prima. Rinominare un club cambia solo il nome: divise, divisa del portiere e storia restano sue.

#### Il mercato nelle carriere del Mondo 2026-27
Ogni nuova carriera del Mondo 2026-27 ora parte con il mercato di questa versione: la tua squadra non ha il limite di 6
acquisti e 6 cessioni, compra solo nelle finestre di mercato reali, e l'età dei giocatori si vede sullo schermo (tutto
qui sotto). È attivo da solo; quando inizi una carriera non c'è niente da scegliere. Le squadre del computer
continuano a scambiarsi giocatori come nella 4.2. Anche una carriera del Mondo 2026-27 iniziata prima della 4.3 ha
il mercato, dalla fine della stagione che stai giocando: fino ad allora va come prima, senza messaggi, e a quella fine
stagione si prepara il mercato delle squadre del computer, una volta sola per carriera: intanto compare una riga ATTENDERE: PREPARAZIONE MERCATO, fino a circa mezzo minuto in DOSBox e fino a circa un minuto sulle macchine più lente come il MiSTer (il gioco non è bloccato). I giocatori che avevi venduto prima della 4.3 possono comparire tra gli svincolati
quando parte il mercato. Con SWOS++ funziona allo stesso modo.

#### I tuoi trasferimenti: nessun limite di 6 acquisti + 6 cessioni, nessun limite di 2 trattative tra le partite
In una carriera del Mondo 2026-27 la tua squadra non ha più il limite di 6 acquisti e 6 cessioni a stagione: il
messaggio del presidente che rifiuta altri acquisti o cessioni non arriva più, e le offerte per i tuoi giocatori, e i
giocatori proposti a te, continuano ad arrivare per tutta la stagione. Nel calcio vero questo limite non esiste. Puoi
anche fare tutte le trattative che vuoi tra una partita e l'altra: l'originale ne permetteva due, poi il presidente
diceva che non c'era più tempo per trattare prima della prossima partita. La tua rosa resta di massimo 30 giocatori.
Con GAMEPLAY ORIGINALE i limiti restano quelli originali.

#### Una lista trasferimenti più lunga (richiesta di Enzo)
In una carriera del Mondo 2026-27 i giocatori che metti sul mercato non sono più al massimo 5: la lista ne tiene
quanti sono i giocatori della rosa meno 16, almeno 5 e al massimo 32 (con una rosa di 25 se ne mettono 9, con 30 se ne
mettono 14), così anche vendendoli tutti ti restano 16 giocatori, squadra e panchina. Con più di 5 la lista scorre:
GIU' sull'ultima riga, SU sulla prima. Con GAMEPLAY ORIGINALE ne vedi 5, come nel gioco originale; gli altri restano e
tornano quando lo rimetti com'era. Tutta la lista si salva con la carriera.

#### Finestre di mercato
In una carriera del Mondo 2026-27 puoi comprare giocatori solo quando è aperta la finestra di mercato del tuo paese:
estiva e invernale, con le date reali 2026-27. Fuori dalla finestra il presidente ti dice che la finestra di mercato è
chiusa. Le offerte per i tuoi giocatori arrivano solo da club con la loro finestra aperta, quindi puoi vendere
all'estero mentre la finestra del club acquirente è aperta (regole FIFA: conta solo la finestra di chi compra). I
ragazzi del settore giovanile si possono tesserare in qualsiasi settimana. Le squadre del computer continuano a
scambiarsi giocatori come nella 4.2. Le finestre si possono disattivare in OPZIONI (FINESTRE MERCATO = NO). Con
GAMEPLAY ORIGINALE non ci sono finestre, come nel gioco originale.

#### La rosa di una squadra del computer sullo schermo
In una carriera del Mondo 2026-27 la schermata della rosa di una squadra del computer mostra i suoi 16 migliori
giocatori per ruolo, sempre con due portieri, il primo in porta; gli altri restano nella squadra e possono entrare nei
16 più avanti, per esempio quando compri uno dei suoi giocatori. Un giocatore tiene il suo posto nell'elenco finché
resta; uno nuovo, come un giocatore che vendi a quella squadra, prende il posto, e il numero di maglia, di quello che
sostituisce. Un giocatore nuovo in un posto che era vuoto prende il numero 1 se è un portiere e l'1 è libero,
altrimenti il primo numero libero dal 12 in su. Una squadra promossa o retrocessa tra Serie C e Serie D tiene i suoi
giocatori.

#### L'età dei giocatori sullo schermo
Negli elenchi del mercato, nelle rose delle altre squadre e nelle schermate delle offerte, l'età di un giocatore ora
segue la sua squadra, per esempio (JUVENTUS) 31. In OPZIONI una riga nuova, **COLONNA GIOCATORI** (PLAYERS COLUMN,
COLONNE JOUEURS, SPIELERSPALTE), cambia la colonna di destra della tua rosa, della rosa prima di una partita e
dell'elenco della tattica tra **VALORE** ed **ETA'** (VALUE / AGE, VALEUR / AGE, WERT / ALTER). Puoi cambiarla anche
direttamente dalla schermata della tua rosa o da quella prima di una partita: premi FIRE sul nome della tua squadra in
alto (con joystick o pad, sali dal primo giocatore; prima di una partita, sali fino al pulsante delle maglie e poi vai a
destra). È la stessa impostazione della riga in OPZIONI. La scelta si salva con la carriera; una carriera nuova parte
con quella impostata in OPZIONI. L'età di un
giocatore è quella che compie nel 2026, il primo anno della carriera, e resta la stessa stagione dopo stagione. Le età
si vedono nelle carriere del Mondo 2026-27 iniziate con la 4.3, mai per i giocatori di cui non si conosce l'anno di
nascita o inventati dal gioco stesso. L'età sta in un byte libero della scheda di ogni giocatore, quindi i salvataggi
non crescono.

#### Stile degli avversari (GAMEPLAY > STILE AVVERSARI, pagina 2; in preparazione)
La squadra del computer contro cui giochi può avere uno stile suo. Con **NO** (quella di partenza) gioca come nel gioco originale; **PER CLUB** dà a ogni squadra il suo stile (in preparazione); gli altri valori danno a tutti gli avversari del computer lo stesso stile. **LANCIO LUNGO**: lanci lunghi in avanti invece dei passaggi corti. **PRESSING ALTO**: ti viene addosso subito. **CONTROPIEDE**: recupera palla e riparte veloce. **FISICO**: il computer entra in scivolata da più lontano e più spesso da dietro, quindi ci sono più falli, e più cartellini. **COSTRUZIONE**: in preparazione. Funziona con ogni valore di DRIBBLING, anche CLASSICO. GAMEPLAY ORIGINALE, SWOS++, gli allenamenti e le partite senza un giocatore umano restano il gioco originale. Si salva con la carriera; i salvataggi precedenti caricano NO.

#### Forza dei giocatori in MODIFICA SQUADRE (idea di Gianfranco)
ogni giocatore mostra ora il suo valore con le stelle del gioco (quelle delle schermate della rosa in amichevoli e coppe, da mezza stella a cinque). FUOCO sulle stelle di un giocatore (una fermata della sua riga) le accende: SU / GIÙ lo alzano o abbassano di mezza stella e le sue sette abilità cambiano insieme, quindi gioca davvero meglio o peggio, non costa solo di più. FUOCO sulle stelle accese apre un pannello con le sette abilità una per una (SU / GIÙ scelgono l'abilità, SINISTRA / DESTRA la portano da 0 a 7, le abilità chiave in giallo restano tali); il valore è sempre la somma delle abilità, come nel gioco originale. Un portiere ha invece sette abilità sue (rilancio, rinvio, uscite alte, uno contro uno, presa, tuffo, riflessi): il suo pannello si apre sul valore, GIÙ porta alle abilità. La prima volta che ne cambi una, tutte e sette partono dal suo valore, quindi gioca uguale finché non le sposti; il valore resta quello che hai impostato e, quando ha le sue abilità, SU / GIÙ sulle stelle le spostano tutte e sette di uno. Contano con GAMEPLAY > PORTIERI: CON ABILITA; con PORTIERI: ORIGINALI (il valore di partenza) le sue parate dipendono dal valore, come nel gioco originale (rinvii e passaggi seguono le abilità in entrambi i casi, come sempre). INVIO conferma, ESC annulla. Le modifiche si salvano con la squadra come sempre (CUSTOMS.EDT, stesso formato del file). Una squadra personalizzata si può scegliere anche in carriera, quindi una squadra modificata è più forte anche lì.

#### Abilità dei portieri (idea di David; GAMEPLAY > PORTIERI: ORIGINALI / CON ABILITA, di partenza ORIGINALI = parate in base al valore, come nel gioco originale)
scegliendo CON ABILITA un portiere che ha abilità sue gioca in base a quelle invece che solo in base al valore: tuffo (velocità) = quanto veloce e lontano si tuffa, riflessi (finalizzazione) = quanto presto reagisce al tiro, presa (controllo di palla) = blocca invece di respingere, uno contro uno (contrasto) = le parate a distanza ravvicinata, uscite alte (colpo di testa) = quanto in alto esce su un cross (da un po' più basso di oggi a 0 a un po' più alto a 7), ognuna più lo stesso bonus partita che oggi riceve il suo valore (+1 o +2, +1 contro un allenatore-giocatore). Rilancio e rinvio (passaggio, tiro) contavano già nel gioco originale, per tutti i giocatori e anche per i portieri: non dipendono dall'opzione. Un portiere con tutte e sette le abilità a 0 gioca in base al valore qualunque sia l'opzione, esattamente come prima; così tutti i portieri con GAMEPLAY ORIGINALE, con SWOS++ e in allenamento. Tutti i portieri dei mondi e dei pacchetti del mod hanno ora le sette abilità a 0, come quasi tutti i portieri delle squadre originali: nella 4.2 molti di loro (le espansioni 1996-97, Europa 1984-85, le squadre storiche e generate) avevano per errore abilità copiate dai valori dei giocatori di movimento, che li facevano correre più veloci e rinviare e passare più lontano dei portieri del gioco originale; ora si muovono e calciano come quelli originali. I portieri a cui dai tu le abilità in MODIFICA SQUADRE le tengono. Il suo valore (prezzo) non segue mai le abilità. La scelta si salva con la carriera (stesso formato: i salvataggi precedenti si caricano con PORTIERI: ORIGINALI).

#### Mondo 1996-97: ruoli, nazionalità e valori di alcuni giocatori corretti
91 giocatori delle squadre originali 1996-97, ogni modifica verificata su una seconda fonte (Wikipedia o un sito di statistiche calcistiche); dove le fonti non erano d'accordo ha deciso una terza (presenze in nazionale, la storia del club o un sito di statistiche), e un giocatore resta come nel gioco quando nessuna terza fonte basta. 83 giocatori hanno ora la nazionalità per cui hanno giocato davvero, quasi tutti britannici e irlandesi a cui era assegnata la nazione sbagliata tra Inghilterra, Scozia, Galles e le due Irlande (ora compaiono per la nazionale giusta); Paul Conway (Carlisle) è statunitense. 5 ruoli: Dragoslav Jevric della Stella Rossa è un portiere (la rosa conteneva il suo nome due volte; il secondo ora è il portiere), Benjamin Clement (Laval), Sebastian Henriksson (Orgryte) e Karapetyan (Los Angeles) sono attaccanti, Patrick Pothuizen (NEC) è un difensore. 3 valori: Cafu (Palmeiras) sale da 22 a 39, Alvaro Benito (Real Madrid) scende da 35 a 9, Andy Gray (Leeds) scende da 23 a 8; il valore di un giocatore è la somma delle sue abilità, quindi cambiano anche quelle e gioca davvero meglio o peggio. L'elenco completo con ogni fonte è in packs/fixes-9697.tsv.

#### Sostituzioni nella schermata informazioni della competizione
Nella schermata INFO SU COMPETIZIONE (STAT) di un campionato, di una coppa o di un torneo del Mondo 2026-27 la riga SOSTITUTI mostra ora la regola vera: quanti giocatori si possono sostituire e quanti ne puoi mettere in panchina (per esempio 5 DA 15 in Serie A, 5 DA 12 in Champions League), come la usa la partita. SQUADRE RETROCESSE della stessa schermata conta ancora solo le retrocessioni dirette (la Serie A mostra 2, ne scendono 3). La terza retrocessione della Serie A: la 18a scende con la 19a e la 20a, a meno che la 17a e la 18a chiudano a pari punti; allora giocano lo SPAREGGIO SALVEZZA SERIE A, come nel Comunicato Ufficiale FIGC 244/A: andata e ritorno e, in parità nel totale, i rigori (niente supplementari, niente gol in trasferta). Non si gioca se una delle due squadre è in una finale di coppa UEFA: si salva la meglio piazzata.

#### Nomi di amichevoli e spareggi dopo il caricamento di una carriera
una carriera salvata con un'altra versione, o in un'altra lingua del gioco, poteva mostrare sul calendario un nome sbagliato per un'amichevole estiva o uno spareggio in partita unica dopo il caricamento (qualche lettera di un altro nome, come "AMPEONES" o "GIORN. 1"). Dopo il caricamento il gioco riscrive ora questi nomi nella lingua in cui giochi.

#### I giocatori che hai comprato non ricompaiono più nel loro vecchio club di coppa (Mondo 2026-27; segnalato dal modulo di segnalazione)
i giocatori che hai comprato non ricompaiono più nel loro vecchio club di coppa dopo aver caricato una carriera: un giocatore comprato da un club che gioca una coppa continentale (per esempio il Villarreal) tornava nella rosa di quel club dopo il caricamento, e potevi comprarlo una seconda volta, mentre il giocatore che aveva preso il suo posto andava perso. Ora il club tiene il giocatore che lo ha sostituito, a ogni caricamento, anche nelle carriere salvate con una versione precedente.

Carriere della 4.2: al primo caricamento nella 4.3, le modifiche che i tuoi trasferimenti hanno fatto alle rose dei club CPU vengono riportate sulle rose della 4.3, così nessun club ha due volte lo stesso giocatore. Se il giocatore che un rimpiazzo sostituiva ha lasciato quel club nella 4.3, il club tiene il suo giocatore della 4.3. In queste carriere il mercato CPU resta spento, come prima.

#### I gol delle amichevoli non contano più come gol di campionato (segnalato da Jacopo, Gianmarco e Pietro)
i gol delle amichevoli estive finivano nella classifica marcatori del campionato, così i giocatori delle avversarie potevano comparire tra i marcatori del tuo campionato. Ora le amichevoli non contano in nessuna classifica marcatori, come nel gioco originale.

#### La finale della National League neozelandese: un nome più chiaro (segnalato da Enzo)
nel calendario la finale della National League neozelandese si leggeva "NL CHAMPIONS.", facile da scambiare per la OFC Champions League. Ora si legge NATIONAL LGE.

#### REGISTRO GESTIONE: DA GIOCARE per una coppa in cui non sei ancora entrato (segnalato da Enzo)
una squadra che salta il primo turno di una coppa (esente, come l'AUCKLAND CITY in Chatham Cup) leggeva "SCON ALLA FASE 1" nel registro prima ancora di giocare. Ora legge DA GIOCARE fino alla sua prima partita; dopo, il registro è quello di sempre (ANCORA IN GIOCO, o il turno in cui è uscita). Una squadra esente al primo turno ed eliminata dopo ora mostra il turno giusto: battuta alla sua prima partita leggeva "SCON ALLA FASE 1"; ora mostra il turno in cui è davvero uscita (FASE 2, o i quarti quando la coppa è alle ultime 8). In una coppa con esenti, una squadra eliminata al primo turno ha ora sempre la sua riga di coppa nel registro: in 4.2 alcune (come il PETONE in Chatham Cup) non l'avevano.

#### Tutte e quattro le amichevoli estive in VISUAL. COMPETIZ. (segnalato da Enzo)
la voce delle amichevoli in VISUAL. COMPETIZ. mostrava solo l'ultima amichevole. Ora elenca le quattro amichevoli della stagione: quelle già giocate con il risultato, le altre da giocare. Una carriera salvata con una versione precedente mostra le amichevoli di quella stagione senza risultato; dalla stagione successiva i risultati tornano.

#### Capocannonieri della National League Championship neozelandese (segnalato da Enzo)
CAPO CANNONIERI DI COMPETIZIONE della NL CHAMPIONSHIP neozelandese elencava i gol nelle coppe internazionali (OFC, Intercontinentale) dei giocatori di tutte le squadre caricate, anche straniere, invece dei gol del campionato. Ora elenca solo i giocatori delle squadre del campionato, con i loro gol in campionato. Lo stesso vale per la POULE SCUDETTO. Un limite: il gioco ha un solo contatore per i gol di campionato, quindi il numero comprende anche i gol nella lega regionale della stagione (NORTHERN, CENTRAL, SOUTHERN), non solo quelli della NL Championship. La classifica marcatori dell'Intercontinentale resta quella di sempre.

#### Nessun giocatore in prova (carriera; TRASFERIMENTI > ACQUISTA GIOCATORE)
il pulsante PROVA ha un decimo valore, NESSUNO: finché è scelto nessun giocatore arriva in prova nella tua squadra; quelli già in prova restano o se ne vanno come prima. Si salva con la carriera; una carriera salvata con una versione precedente parte con QUALSIASI, come prima. Il README ora descrive anche i pulsanti PROVA e QUALITA'+ e la pagina PRIMAVERA della 4.2 (sei ragazzi delle giovanili della tua squadra, uno al mese, senza costo di cartellino), che le note della 4.2 non citavano.

#### Tiratori dei calci piazzati (in preparazione)
i tiratori di punizioni, rigori e calci d'angolo che scegli valgono anche quando della squadra sei solo l'allenatore (ALLENA: le partite le gioca il computer).
- **CHI TIRA? in partita:** quando la tua squadra ha una punizione, un rigore o un calcio d'angolo e il pallone aspetta il tiro, il tasto della panchina apre la tua formazione (la lista della panchina, con il titolo per esempio "ANGOLO: CHI TIRA?"). Scegli un giocatore con su / giù e FUOCO: va lui sul pallone e batte questo calcio; dal successivo si torna alla tua lista dei tiratori. FUOCO sul titolo apre la panchina normale (sostituzioni, modulo); sinistra / destra, di nuovo il tasto della panchina o ESC chiudono la lista senza cambiare nulla. Mentre è aperta il gioco è fermo. Funziona solo con TIRATORI su SCELTI e solo per i calci della tua squadra.
- **Negli allenamenti sui calci piazzati:** scegli il tiratore allo stesso modo quando il pallone è piazzato; continua a tirare lui anche nei tentativi successivi. La tua lista dei tiratori salvata non cambia.
- **Il portiere non può essere scelto come tiratore** (né nella pagina TIRATORI né nella lista).


#### Le campioni di Oceania, Asia e CONCACAF di nuovo nella loro coppa (grazie a Enzo)
Chi detiene la coppa dei campioni di Oceania / Asia / CONCACAF (OFC Champions League, AFC Champions League Elite, CONCACAF Champions Cup) non la salta più nella stagione dopo aver giocato la Coppa Intercontinentale. Prima la vincitrice la stagione dopo giocava solo l'Intercontinentale e perdeva il suo posto da campionato nella propria coppa, così una squadra che continuava a vincere poteva giocare quella coppa solo una stagione sì e una no; ora le gioca tutte e due, quando la sua posizione in campionato la qualifica. Vale per la tua squadra e per quelle del computer. Chi detiene la Libertadores, la Sudamericana e le coppe africane: nessun cambiamento. Carriere in corso: dalla prossima fine stagione.
#### Una finale continentale che giochi ora conta sempre (segnalato da Enzo)
Quando il tuo club giocava una finale continentale e subito dopo partiva una coppa del suo paese (per esempio l'AUCKLAND CITY: la finale della OFC Champions League, poi la National League Championship neozelandese), la finale poteva andare persa. Una finale che giochi ora conta sempre: una finale PERSA non dà più il titolo al tuo club, e la detentrice della stagione dopo è chi l'ha vinta davvero (gioca la Coppa Intercontinentale e mantiene il suo posto nella coppa). Una finale vinta fa del tuo club il detentore, come prima. Carriere in corso: dalla prossima finale continentale che giochi (una stagione già finita tiene quello che aveva registrato).
#### REGISTRO GESTIONE: ogni coppa continentale tiene il suo risultato (segnalato da Enzo)
Quando nella stagione una coppa del paese del tuo club prendeva il posto della coppa continentale (AUCKLAND CITY: la finale della OFC Champions League, poi la National League Championship neozelandese), la riga del registro della coppa continentale mostrava il risultato della coppa venuta dopo: una finale vinta poteva risultare persa, una finale persa VINCITORI. Ora la riga tiene il risultato della coppa continentale (VINCITORI, FINALISTA o il turno in cui il tuo club è uscito), a fine stagione e ogni volta che apri REGISTRO GESTIONE, anche dopo un caricamento. La National League Championship ha una riga sua solo quando il tuo club la vince; altrimenti il registro non la mostra. Carriere in corso: dalla prossima coppa continentale che nella stagione lascia il posto a un'altra.
#### RUOLI: il terzino sulla sua fascia (chiesto da Marco)
Con RUOLI SI un terzino destro schierato da ala destra, o un terzino sinistro da ala sinistra, perde esattamente metà delle abilità che perderebbe fuori ruolo (sull'altra fascia, in mezzo al campo o da punta perde come prima); lo vedi già nel prezzo del giocatore nella schermata della squadra. Il prezzo va a scatti interi: la schermata mostra lo scatto più vicino, la partita usa il valore esatto. Vale allo stesso modo a destra e a sinistra e per tutte e due le squadre, anche con i moduli modificati (se l'ala ha il suo posto speculare sull'altro lato).

#### Un club CPU che compra un tuo giocatore toglie una riserva, non un titolare (chiesto da Marco)
Quando un club CPU compra un tuo giocatore, il giocatore che esce per fargli posto è ora la riserva di minor valore (la panchina della sua formazione), mai un titolare. Prima poteva uscire uno dei primi undici del club, e il tuo giocatore ne prendeva la maglia. Il portiere di riserva del club resta, a meno che il tuo giocatore sia un portiere o il club ne abbia tre. Con il mercato CPU acceso, la rosa dell'acquirente conserva la modifica dopo il salvataggio e il caricamento, sia nella rosa di campionato sia in quella di coppa.

#### Maglia 16 per i nuovi giocatori (segnalato da David)
I giovani in prova, e le riserve che completano una rosa, non prendono più tutti la maglia 16: prendono il numero libero più basso. Un giocatore che compri per una squadra con i numeri di maglia impostati con un editor esterno non prende più un numero che ha già un altro giocatore della tua rosa: tiene il suo se è libero, altrimenti prende il più basso libero.

#### Contrasti
le note della 4.2 dicevano che i difensori CPU sarebbero entrati in contrasto più spesso con la 4.3. La promessa è ritirata: i difensori continuano a pressare come nella 4.2.

#### Colpi di testa in tuffo come nel gioco originale (segnalazione di Marco)
Il colpo di testa in tuffo (quello con la leva tenuta di lato, o senza direzione) vola di nuovo come nel gioco originale, qualunque cosa dicano CALCI PIAZZATI e RUOLI. Nella 4.2 CALCI PIAZZATI REALISTICI / ARCADE, e RUOLI SI nell'area avversaria, lo appiattivano come gli altri colpi di testa; ora cambiano solo il normale colpo di testa in salto.

#### Colpi di testa verso il basso con il doppio tocco (OPZIONI -> GAMEPLAY PERSONALIZZATO)
Una nuova riga nella seconda pagina di GAMEPLAY PERSONALIZZATO, COLPI DI TESTA: NORMALI (come prima, la scelta iniziale) o DOPPIO TOCCO. Con DOPPIO TOCCO premi FUOCO due volte in fretta mentre arriva il pallone alto (la prima pressione un attimo prima che il pallone sia vicino) per schiacciarlo: il colpo di testa in salto va verso il basso quando colpisci il pallone nell'area avversaria, come fa un buon colpitore di testa. Le due pressioni devono arrivare entro circa un quarto di secondo; una sola pressione = come prima. Funziona con RUOLI SI o NO, e anche negli allenamenti. Vale per le squadre che guidi tu (non per il computer; in due, contano le due pressioni di ciascun giocatore per la sua squadra) e solo per il normale colpo di testa in salto: il colpo di testa in tuffo (leva di lato, o senza direzione) e il pallonetto (leva indietro) restano come sono. SWOS++ e GAMEPLAY ORIGINALE restano il gioco originale.

#### Le tue opzioni restano (chiesto da Alessio)
Le scelte in OPZIONI e nelle pagine di GAMEPLAY PERSONALIZZATO (DIFFICOLTA', DRIBBLING e tutti i valori di DRIBBLING PERSONALIZZATO, CALCI PIAZZATI, ROSSI ALLA CPU, INFORTUNI ALLA CPU, INFORTUNI PORTIERI, GAMEPLAY ORIGINALE / PERSONALIZZATO, RUOLI, PORTIERI, COLPI DI TESTA, STILE AVVERSARI) restano quando esci dal gioco: la volta dopo le ritrovi come le avevi lasciate. Il gioco le tiene in un piccolo file, MODOPT.DAT, nella cartella del gioco, scritto quando cambi un'opzione. Caricando una carriera valgono le opzioni salvate con quella carriera, come prima, tranne i valori di DRIBBLING PERSONALIZZATO, che una carriera non salva: quelli restano gli ultimi che hai scelto. Senza MODOPT.DAT, o con un file rovinato, il gioco parte con le opzioni di sempre (cancella il file per tornarci). Con SWOS++ il file resta, ma il gioco è quello originale, come prima.
#### Le impostazioni di gioco personalizzate restano dopo aver riaperto il gioco (segnalato da David)
Le impostazioni di gioco personalizzate restano dopo aver chiuso e riaperto il gioco (grazie David). È la correzione di MODOPT.DAT: i valori delle pagine GAMEPLAY CUSTOM, CUSTOM DRIBBLING compreso, mantengono il loro effetto dopo il riavvio del gioco.

#### Serie D: dopo lo spareggio dell'ultima giornata si giocano i turni successivi
Serie D: se il tuo club gioca uno spareggio per il pari merito all'ultima giornata, poi gioca anche il play-off / play-out successivo e il risultato conta.

#### Il compagno non resta più fermo (segnalazione di Marco)
Nel gioco originale un passaggio corto rasoterra che si fermava prima del tuo compagno poteva lasciarlo fermo a guardare il pallone. Ora, quando il pallone si fermerà chiaramente prima di lui, va a prenderlo (la normale corsa del gioco verso un pallone libero: ci va il giocatore più vicino). Vale con GAMEPLAY PERSONALIZZATO e per le squadre che guidi tu (i giocatori del computer vanno già incontro al pallone); GAMEPLAY ORIGINALE e SWOS++ restano il gioco originale.

#### Il "+N" accanto all'ultima riserva
Quando una squadra ha più giocatori di quanti ne entrino nello schermo della rosa, un "+N" giallo (per esempio "+9") compare accanto all'ultima riserva: ci sono altri N giocatori in rosa (non è un difetto grafico). Premi FUOCO su quella riga per scorrerli. (C'è nel gioco dalla 4.2; mancava nelle note.)

#### Finestre di mercato reali per ogni paese
Date reali delle finestre di mercato 2026-27 per ogni paese (la finestra estiva del Kosovo è provvisoria).

#### Gli undici veri nelle stagioni storiche e nel Mondiale 1934
nelle STAG. STORICHE (Italia 1947-48, DDR 1988-89) e nel Mondiale 1934 le squadre partono con i loro undici veri dell'epoca: Italia 1947-48 e DDR 1988-89 schierano i giocatori con più presenze in campionato in quella stagione (ora Valentino Mazzola è titolare nel Torino), il Mondiale 1934 la formazione della prima partita di ogni nazionale con tutti gli undici nella rosa del gioco. Ogni undici di Italia 1947-48 e DDR 1988-89 copre comunque i ruoli della sua tattica: se i giocatori con più presenze lasciano scoperto un ruolo (troppo pochi difensori, centrocampisti o attaccanti), il giocatore di quel ruolo con più presenze prende il posto di quello con meno presenze di un ruolo in eccesso. Le nazionali del Mondiale 1934 si schierano come in una partita vera del torneo, anche dove quell'undici lascia un ruolo scoperto (agli USA manca un centrocampista, alla Spagna un attaccante). Le squadre sono forti come prima, perché chi entra negli undici prende le abilità di chi ne esce; solo nella DDR 1988-89 Lok Lipsia e Stahl Brandenburg sono un po' più deboli, perché i giocatori con più presenze in quella stagione (Halata nel Lok, Gumtz e Jeske nel Brandenburg, davanti a Steffen Freund) tengono le loro valutazioni reali, che sono più basse. Dove le fonti dell'epoca dicono il modulo di una squadra, la sua tattica lo segue: il WM ("sistema") di Torino e Internazionale gioca 3-4-3, il "mezzo sistema" della Triestina e il "Vianema" della Salernitana giocano SWEEP, e le nazionali del 1934 (il "metodo" dell'Italia, il 2-3-5 delle altre) giocano 3-4-3, perché SWOS non ha tattiche con due difensori. Le altre squadre tengono la loro tattica, e Juventus e Internazionale i loro undici (le presenze 1947-48 sono incomplete). I numeri di maglia seguono i nuovi undici, come si usava allora: il portiere ha l'1 e gli altri dal 2 all'11 nell'ordine dei loro ruoli, dalla difesa all'attacco.

#### Formazioni vere nei grandi campionati
Le squadre del Mondo 2026-27 si schierano come nelle partite vere della stagione in corso: oltre a Serie A e Serie B,
i club delle prime divisioni di Inghilterra, Spagna, Germania, Francia, Portogallo e Olanda ora partono con i
giocatori più spesso titolari in ogni ruolo nelle partite di campionato di questa stagione, con il modulo che hanno
usato di più, e la panchina secondo convocazioni e minuti.

#### Titolari nei loro ruoli
Alcune squadre ora schierano i titolari nei loro ruoli reali.

#### Gironi di Serie C (Mondo 2026-27)
I gironi di Serie C vengono di nuovo rifatti ogni estate, anche nelle carriere che avevano più squadre B (Juventus Next Gen, Milan Futuro, Inter U23...) nello stesso girone: quando le regole non si possono rispettare tutte, il gioco lascia cadere per prima 'non nel girone della stagione scorsa' (non ci sono mai due squadre B nello stesso girone) e, con più squadre B che gironi, ne mette una per girone e sistema le altre per geografia; non lascia più i gironi come erano.

#### Portieri in panchina (Mondo 2026-27)
Il portiere in panchina è quello con più minuti giocati (Serie A e Serie B) e, negli altri campionati, un portiere tra gli extra che vale almeno il doppio di quello in panchina prende il suo posto tra i 16, così un vero secondo portiere non resta più tra gli extra con un prezzo bassissimo (per esempio Svilar alla Roma).

#### Abilità dei giocatori riviste (Mondo 2026-27)
le abilità dei giocatori di Inghilterra, Spagna, Francia, Germania, Italia, Olanda e Portogallo sono state riviste con i dati di Football Manager 27 (un valore derivato, mai copiato: la forza totale di un giocatore resta la stessa, cambia solo come è divisa tra le abilità). La copertura è quasi completa per le massime divisioni di Inghilterra, Spagna, Italia, Germania e Francia; in Portogallo e Olanda nei dati c'è solo una parte dei giocatori (circa due terzi e la metà della massima divisione) e nelle divisioni minori (soprattutto Serie C e Serie D) la maggior parte manca: questi giocatori tengono le abilità di prima.

#### Numeri di maglia (Mondo 2026-27)
Numeri di maglia: un giocatore di movimento di cui non si conosceva il numero vero non prende più l'1 del portiere del suo club (338 club ne avevano uno, segnalato da Playaveli); riceve il primo numero libero dal 12 in su, e due giocatori di un club non hanno mai lo stesso numero.

#### Lista degli stranieri sul mercato (Mondo 2026-27)
Lista degli stranieri sul mercato (Mondo 2026-27): i giocatori che puoi comprare dall'estero a inizio carriera ora vengono anche dai primi campionati dei paesi che non sono nel mondo (per esempio Uzbekistan, Thailandia, Indonesia, Vietnam, Iraq, Nigeria, Senegal), con i loro valori veri, e i club della lista non hanno più due giocatori con lo stesso numero di maglia. Nella lista continuano a non esserci stelle: le vere stelle giocano già nei club del mondo, quindi restano i giocatori di seconda fascia e dei paesi lontani.

#### Nomi degli stadi (Mondo 2026-27)
153 club, per lo più di Serie D (per esempio l'Ischia, segnalato da Francesco Pergola), non avevano il nome dello stadio nella schermata della partita perché la loro posizione nei file squadra era cambiata dopo aver fatto la lista; ora la lista segue i file squadra attuali, così ogni club con uno stadio noto lo mostra (2016 club).
Aggiunti i nomi degli stadi di altri 9 club di Serie D.


#### 1996-97: Coppa Intercontinentale e Supercoppa UEFA
la Coppa Intercontinentale non si perde più quando giochi anche la Supercoppa UEFA: la Supercoppa si gioca dopo, nella prima settimana libera (come nella realtà: Intercontinentale 26 novembre 1996, Supercoppa 15 gennaio e 5 febbraio 1997). E non viene più saltata dopo aver caricato un salvataggio fatto tra la fine della stagione e la prima settimana della successiva.
#### Maglia del portiere scelta a mano (segnalato da David)
La maglia del portiere scelta in SELECT KITS (solo partita o sempre) viene ora indossata qualunque colore abbia l'arbitro; prima un colore in contrasto con la maglia dell'arbitro (per esempio un portiere marrone con l'arbitro nero, contro una squadra gialla) veniva scartato a favore del colore automatico. Torna al colore automatico, solo per quella partita, soltanto se è in contrasto con la maglia dell'altra squadra o ha il colore dell'altro portiere; la maglia impostata resta memorizzata. La scelta automatica non cambia e continua a evitare il colore dell'arbitro.

#### SELEZIONA MAGLIE ricorda SEMPRE (segnalato da Francesco)
In carriera, dopo che hai memorizzato una maglia del portiere con SEMPRE, SELEZIONA MAGLIE ora si apre su SEMPRE a ogni partita successiva, anche dopo la fine della stagione e dopo aver caricato la carriera. Prima l'interruttore tornava su SOLO PARTITA a ogni partita: la maglia memorizzata veniva indossata lo stesso, ma una modifica fatta lì valeva solo per quella partita, e la partita dopo tornava la maglia vecchia.
#### Mondo 1984-85: maglie vere per 18 club
Mondo 1984-85: maglie vere per 18 club della stagione 1984-85 (alcuni dettagli provvisori); altri 325 club non vestono più la maglia di un club a caso. In tutto 343 club hanno maglie nuove rispetto alla 4.2.

### Da sapere
- Il salvataggio di una carriera del Mondo 2026-27 ora scrive accanto al .CAR un secondo file con lo stesso nome e
  l'estensione .MKT: contiene i dati del mercato. Quando copi un salvataggio, tieni insieme i due file.
- Se il .MKT di una carriera manca o non è di quel salvataggio (per esempio un .CAR copiato senza), la carriera si
  carica lo stesso: un messaggio avvisa che mancano i dati del mercato CPU, le squadre del computer restano come sono
  e il mercato riparte da solo a fine stagione.
- Salvare o caricare una carriera del Mondo 2026-27 iniziata con la 4.3 richiede qualche secondo in più su un PC vero
  o sul MiSTer: intanto una riga in fondo allo schermo dice ATTENDERE: SALVATAGGIO o ATTENDERE: CARICAMENTO (PLEASE
  WAIT in inglese, PATIENTEZ in francese, BITTE WARTEN in tedesco).
- Anche iniziare una nuova carriera del Mondo 2026-27 richiede qualche secondo: la riga
  dice ATTENDERE: PREPARAZIONE MERCATO (PLEASE WAIT: PREPARING MARKET, PATIENTEZ: PREPARATION MERCATO, BITTE WARTEN:
  MARKT WIRD VORBEREITET).
- Il mercato ha bisogno di almeno 16 MB di memoria (quella predefinita di DOSBox e del MiSTer). Con meno, il gioco va
  con il mercato spento (niente finestre, il limite di 6 + 6 come prima), senza messaggi; il mercato parte da solo a
  una fine stagione su una macchina con abbastanza memoria.
- Quando accetti un'offerta di un'altra squadra, quella che lasci tiene i giocatori che avevi (quelli che hai venduto
  non ci sono più).

#### Nomi con un joystick vero
nella 4.2 le direzioni dello stick non facevano nulla mentre si scriveva un nome con un joystick o un pad vero (MiSTer z486 / ao486, DOSBox con un joystick): funzionava solo FUOCO. Ora SU / GIÙ / SINISTRA / DESTRA funzionano anche lì, come le frecce della tastiera.

#### Modalità STAGIONE: la coppa in più (Mondo 2026-27)
Nella modalità STAGIONE del Mondo 2026-27 il calendario e VISUAL. COMPETIZ. elencano ancora la coppa nazionale in più della mod (ad esempio la Coppa Serie C) per ogni club del paese, anche per un club che non può parteciparvi (una squadra di Serie A). Il gioco la simula e non riguarda la tua squadra. Nasconderla è previsto per la 4.3.x. (La STAGIONE originale 1996-97 non cambia.)

#### Numeri di maglia centrati nella lista dei sostituti
Nella lista dei sostituti durante una partita i numeri di maglia ora sono centrati nella loro colonna (prima un numero a una cifra stava attaccato al nome). I numeri a due cifre non cambiano.

#### Maglie che si assomigliano (limite noto)
La scelta automatica delle maglie accetta due maglie che hanno in comune un solo colore, quindi qualche partita esce ancora con due maglie simili: per esempio l'Inter (strisce nere e azzurre) contro l'Udinese con la seconda maglia tutta blu. I dati delle maglie sono giusti (la seconda maglia vera dell'Udinese è tutta blu); la regola di scelta è quella del gioco. Una regola migliore è prevista per la 4.3.x; nel frattempo puoi cambiare le maglie a mano in SELEZIONA MAGLIE prima della partita.

#### Amichevoli estive: che cosa mostra il calendario (correzione alle note 4.2)
Le note 4.2 dicevano che le amichevoli "sono nel calendario". Più esattamente: la pagina AMICHEVOLI ESTIVE elenca subito tutte e quattro le avversarie. Nel calendario un'amichevole compare solo dopo che è stata giocata la precedente, una alla volta, quindi all'inizio dell'estate vedi solo la prima.

#### Amichevoli estive: il titolo della lista in VISUAL. COMPETIZ.
Quando apri la voce delle amichevoli in VISUAL. COMPETIZ., la schermata mostra tutte e quattro le amichevoli estive e il titolo ora è al plurale, come lo chiama il registro del gioco: AMICHEVOLI (FRIENDLIES / MAT. AMICAUX / TESTSPIELE nelle altre lingue); nella 4.2 diceva il singolare, come per una sola amichevole. Una singola amichevole e il calendario restano al singolare.
