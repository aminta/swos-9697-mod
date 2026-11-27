# Season packs

A **season pack** is a folder of plain data files (no code) describing one historic season: its clubs, squads,
league and cups. `tools/mkseason.py` compiles the packs into the mod (team files + exe tables). The compiler is
**deterministic**: the same pack always gives the same bytes. The first pack is `ddr-1988-89` (the DDR 1988-89 of
release 2.6, CLASSIC SEASONS menu).

Check a pack (validation and summary, nothing is written):

```bash
python3 tools/mkseason.py check packs/ddr-1988-89
```

The packs that go into the build are listed in `mkseason.ENABLED`.

*Italiano: [README.it.md](README.it.md).*

**A whole historic world played as a career** (several countries, divisions, European cups, many seasons)?
See [CAREERS.md](CAREERS.md).

**A historic tournament** (a World Cup, a European Championship, an old cup with groups, knockout rounds, replays) in
PRESET COMPETITION > CLASSIC TOURNEYS? See [TOURNEYS.md](TOURNEYS.md).

## Build your own season

Anyone can prepare a season and send it to us; we check it, finish the technical part and add it to a release.

1. Copy the folder [`_template`](_template) and rename it (e.g. `italy-1984-85`). It is a small valid example
   (4 league clubs, an 8-club cup): replace its rows with your data.
2. Fill `clubs.csv`, `players.csv` and `ties.csv` (Excel or any spreadsheet: save as "CSV UTF-8"), then in
   `pack.json` the button text, the competitions (names, rules, rounds) and the sources.
3. Optional, if you have Python 3: `python3 tools/mkseason.py check packs/<your folder>` tells you what is wrong.
4. Send it: open an issue on this repository with the folder zipped (or post it in the SWOS groups where we are).

You do not need to care about `files` (file numbers and global numbers), contest `id`s, `squads` and `dates_from`:
we assign them when the pack goes into the build. A spreadsheet with the same columns is fine too, and so is a
database export (e.g. Championship Manager): tell us where it comes from.

## Files

| File | Content |
|---|---|
| `pack.json` | season button text, team files, squad building, competitions and rules, which club plays which European cup |
| `clubs.csv` | one row per club |
| `players.csv` | one row per player, in squad order |
| `ties.csv` | one row per tie of every cup (the bracket) |
| `raw/` | optional: the source data as downloaded (provenance only, not read by the compiler) |

CSV files are UTF-8, comma-separated, with a header row (Excel: "CSV UTF-8").

### clubs.csv

| Column | Meaning |
|---|---|
| `key` | short unique id used by the other files (e.g. `dresden`) |
| `name` | club name as shown in the game: upper case, at most 16 characters |
| `coach` | coach's name (empty = none shown) |
| `country` | country code (`GDR`, `FRG`, `ITA`, `ESP`…: see `mkseason.COUNTRY`) |
| `file` | the team file the club goes into: a key of `files` in `pack.json` |
| `template`, `target`, `kit` | squad building, see below |
| `source` | the club's name in the source (provenance) |

The club order in each file matters: for the league file it is the order shown in the game (the final table of the
season, for instance).

### players.csv

`club` (a club key), `name`, `role` (`G` goalkeeper, `D` defender, `M` midfielder, `A` attacker). List the players in
order of importance (for instance minutes played), with 2 goalkeepers. A club gets 16 players: the compiler fills
each of the 16 squad slots with the next player of the slot's role (or of a near role when that role is used up).
`?` as a name = no known player: a filler is invented. Optional column `nat`: the player's nationality (the game's
number, e.g. 18 Italy, 15 Hungary, 68 Argentina, 76 Uruguay), else the squad's `nationality`.

### ties.csv

`competition` (a cup key of `pack.json`), `round` (1, 2, …), `home`, `away`, `winner` (club keys).

- Round 1: every tie in bracket order; a club with a **bye** (straight into round 2, like a cup holder) is a row
  with an empty `away` and itself as `winner`, after the other round-1 rows.
- Later rounds: the real ties, home club first. Every club must be a winner of the round before.
- The final has no winner (it is played in the game).

The compiler turns this into the fixed draw of every round: if the same clubs win as in reality, the game plays the
real bracket.

### tactics.csv (optional, 4.3)

The real formation of a historic pack's teams, one row per team: `club` (the clubs.csv key), `formation`, `xi`, `source`.
`formation` is the team's system as the sources of the time name it: `sistema` / `WM` / `3-2-2-3` and `metodo` / `2-3-2-3`
/ `piramide` / `2-3-5` give 3-4-3 (SWOS has no tactic with two defenders), `mezzo sistema` / `vianema` / `catenaccio` /
`libero` give SWEEP, a modern formation (`4-4-2`, `3-5-2` ...) its own tactic; empty = the team keeps its tactic. `xi` is
the starting eleven: 11 names separated by `;` (a real line-up), `apps` (the keeper and the 10 outfield players with the
most `apps` in players.csv), `order` (the same in players.csv's order, when the source lists the players by appearances);
empty = the team keeps its eleven. Only the eleven of the 16 the game holds can start. `source` is required and must name
a year (one dated source per team). Only the tactic and the line-up change (shirt numbers follow it when pack.json says
`"numbers": "place"`); a team with no row keeps everything, and the build lists it.

### pack.json

```json
{
  "format": 1,
  "id": "ddr-1988-89",
  "button": "DDR 1988-89",
  "continent": "europe",
  "sources": ["..."],
  "files": {"league": {"file": 92, "base": 1786}, "cuponly": {"file": 93, "base": 1800}, "cc": {"file": 94, "base": 1850}},
  "shared_base_files": ["cc"],
  "squads": [ ... ],
  "competitions": [ ... ],
  "season": {"league": "oberliga", "cup": "pokal", "europe": {"bfc": "cc"}, "europe_placeholder": "cc"}
}
```

- `button`: the text of the country button in CLASSIC SEASONS (same in every language).
- `numbers` (optional, from 3.3.4): `"place"` for seasons before squad numbers (before 1993-95): the starters wear
  1–11 and the substitutes 12–16. A player keeps his `number` when it fits his group and no team-mate of the
  group has it (Franco Baresi the 6 at Milan); the others get the free numbers of the group in line-up order. Used by
  every pack of the mod (DDR 1988-89, Italy 1947-48, World Cup 1934, Europe 1984-85).
- `files`: the team files of the pack (`file` = file number, TEAM.0nn) and the first **global number** of each
  (the game's id of a club, 0–1999: base + position in the file). The league must be alone in its file (the game
  counts a country's clubs from these bases), so clubs that only play the cup get a file of their own.
  `shared_base_files`: files that may reuse the same numbers (only one of them runs in a season, e.g. the foreign
  clubs of each European cup).
- `squads`: how records are built, one entry per group of files:
  - `calibrate`: each club on the record `template` (position) of a `source` team file (positions, kit, skills);
    `kit` = another record of that file for the colours; skills moved towards `target` (average player value);
    players found by name in the source keep its ratings (for the files in `reuse_ratings`). `ratings_from`
    `[{"source", "clubs"}]`: the players of those clubs found by name in another team file (or a SWOS 2020
    `CUSTOMS.EDT`) keep that record (Italy 1947-48: Torino from the 1900s Retro Pack). Optional clubs.csv `kit1` /
    `kit2` (5 numbers, as for `explicit`) set the colours.
  - `game`: each club on its own record of the 1996-97 game when it has one, else a club of its country; players
    already in the game keep their ratings.
  - `explicit`: every byte comes from the pack (no source file, nothing estimated). `clubs.csv` adds `tactic`
    (0–15), `kit1` and `kit2` (5 numbers each: kit type, shirt, stripes, shorts, socks colours; colours 0 grey, 1 white,
    2 black, 3 orange, 4 red, 5 blue, 6 maroon, 7 light blue, 8 green, 9 yellow, 10 purple from 3.3.0) and `lineup` (16
    numbers 0–15: which player takes each line-up place). From 4.2 an optional `tactic_src` says where the tactic comes from: `coach` (the coach's real formation), `record`
    (a historic database's own byte), `squad` (the squad's defender / midfielder / attacker split) or `spread` (drawn from
    the country's coaches' formations); without the column, pack.json `"tactic_src"`; a column left empty means `squad`.
    Data from before 4.2 (neither the column nor the pack key) still builds, unchecked, but a release build refuses it. Among the `squad` and
    `spread` tactics of 40 or more clubs, one tactic may not hold more than 70% (the build stops). `players.csv` lists exactly 16 players per club in record
    order and adds `position` (`G RB LB D RW LW M A`, matching the role), `number`, `nat` (the game's nationality
    number), `skin` (`light`, `dark`, `ginger`, from 3.3.0 `darkblond`: dark skin, blond hair), the 7 skills `pa ve he ta co sp fi` (passing, shooting, heading,
    tackling, ball control, speed, finishing: 0–7, a trailing `*` marks a key skill) and `price` (0–49).
    **Bigger career squads**: `"extra": 14` (1–14, so up to 30 players) in the squads entry lets a club list up to 16 + 9 players; rows 17
    and on go to `XTRA.nnn` (next to `TEAM.nnn`) and the club a human manages in a career starts with all of them
    instead of the 10 reserves the game invents for a new club (computer clubs always play with the 16 of the record).
    Numbers outside 1–99 or already used in the club get a free one from 17. An extra is never better than the
    weakest of the club's 16 (so the managed club is not favoured): keeper price capped at the lowest keeper price,
    outfield skills lowered to the lowest outfield price (price = skill sum). Extras are paid like the game's reserves
    (66% of the wage) but stay regular players: they never leave by themselves.
  - `seed`: random seed of the fillers (part of the determinism).

### Ratings: three ways, none required

1. **No ratings**: names and roles only; skills are estimated from the club's strength (`calibrate`, `game`).
2. **SWOS skills by hand**: the `explicit` columns above.
3. **From another database** (Championship Manager, SWOS 2020, anything with player ratings): a small converter
   turns it into the `explicit` columns. The compiler never depends on where the data comes from; a converter is
   just an option, used with the permission and credit of the database's authors.
- `competitions`: in order.
  - league: `id` (contest id, hex), `clubs` (its file key), `dates_from` (country whose calendar it copies),
    `games` (2 = home and away), `win_points`, `relegated`, `classic_tourney` (the league also in CLASSIC TOURNEYS; a cup or a tournament:
    [TOURNEYS.md](TOURNEYS.md)), `names`.
  - cup: `id`, `layout` (`national` or `european` contest layout), `dates_from` (national), `rounds` (one per round:
    `two_legs`, `single`, `single_et` = single match with extra time and penalties), `names`.
  - `names`: per language (`it`, `en`, `fr`, `de`, or `*` for all): `[long name, short name]`, upper case, short
    name at most 16 characters.
- `season`: what a club plays in Season mode: the `league`, the national `cup`, and in `europe` which league club
  plays which European cup (`europe_placeholder`: any of those cups, replaced at run time). No `cup` = a season with
  the league only (Italy 1947-48: no Coppa Italia from 1943 to 1958); European cups need a national cup.

### Drafts from it.wikipedia

`tools/itwiki_season.py` drafts `clubs.csv` and `players.csv` of an Italian league season from it.wikipedia: the
season page (final table, participants) and every club's season page (squad box, league appearances, coaches, kit).
`packs/<id>/itwiki.json` holds what the pages do not say (see the tool's header); the pages are cached in
`raw/itwiki`. `python3 tools/itwiki_season.py fetch packs/<id>`, then `draft packs/<id>`.

## What a contributor sends us

The minimum for a new season: the league table (clubs in final order), the squads (16+ players per club with role,
ideally ordered by appearances), the coaches, and the cup brackets with the winners. Ratings are optional (they are
calibrated from the club's strength); real ratings from another database can be used with its author's permission
and credit.

## Limits

- One national league per pack, single division (career packs may have several: [CAREERS.md](CAREERS.md)).
- Team files: we assign them. Taken today: up to 96, 97-99 (menus), 101-145 and 180-185 (Europe 1984-85),
  146-148 (tourney packs), 153-155 (nationalities); 200 and up are the worlds' menu entries. Packs may share global
  numbers, since two packs never run in the same season.
