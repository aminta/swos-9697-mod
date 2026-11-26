# Europe 1984-85 kits, 4.3 plan A (Panchina 26/11/2026)

The packs of the World Europe 1984-85 (`packs/europe-1984-85`) are hand-edited since 3.0: the converter is NOT re-run. `internal/world8485/kits43.py` patches ONLY the `kit1` / `kit2` columns of `clubs.csv`.

Before 4.3: 381 clubs (no 1996-97 record found by `match_game`, which searched only the country's own file) wore the kit of a RANDOM club of that file (Internazionale, FC Bayern München, Dundee, Club Brugge...).
Now (384 clubs patched): 30 wear the kit of their 1996-97 club through the alias table below, 9 through the exact same name in another file (Dundee, Clyde, Berwick Rangers, Zalgiris Vilnius, Bury, ...; a namesake of the same country, e.g. the second Víkingur, gets the deterministic kit), 345 a deterministic kit (the country's 1996-97 records first, then all records, ordered by a hash of the club name; never a pair another club of that country already wears).
The real kit of a club is kept even when the pair is also worn by a reserve team or by unrelated clubs (accuracy first).

## Alias table (1984-85 club -> 1996-97 record, hand-checked)

- Internazionale -> INTER MILAN
- FC Bayern München -> BAYERN MUNICH
- Bayer 04 Leverkusen -> BAYER LEVERKUSEN
- Fortuna Düsseldorf -> FORT. DUSSELDORF
- SC Fortuna Köln -> FORTUNA COLOGNE
- 1.FC Nürnberg -> NUREMBERG
- R.C.D. Español -> ESPANYOL
- Real Madrid C.F. B -> REAL MADRID B
- West Bromwich Albion -> WEST BROMWICH
- Brøndby IF -> BRONDBY
- Olympiacos -> OLYMPIAKOS
- Panachaiki -> PANAHAIKI
- Partizani Tiranë -> PARTIZANI TIRANA
- FK Zeljeznicar -> ZELEZNICAR
- Dynamo Moscow -> DINAMO MOSCOW
- Dynamo Kyiv -> DINAMO KIEV
- Legia Warszawa -> LEGIA WARSAW
- Dinamo București -> DINAMO BUCHAREST
- KRC Mechelen -> KV MECHELEN
- HNK Hajduk Split -> HAJDUK SPLIT
- SKA Karpaty Lvov -> KARPATY LVOV
- Red Boys Differdange -> RED BOYS D'DANGE
- IFK Göteborg -> IFK GOTHENBURG
- Bohemian F.C. -> BOHEMIANS
- NK Osijek -> OSIJEK
- KSV Cercle Brugge -> CERCLE BRUGES
- Club Brugge KV -> CLUB BRUGES
- HNK Rijeka -> RIJEKA
- MTK-VM SK -> MTK
- Metalist Kharkov -> METALLIST K.

## Plan B (real 1984-85 kits, one dated source URL per club): see backlog-43 row 117; the sources will be listed here per club.

Gate: `tools/hosttest/tests/test_kits8485.py` (sample clubs = their 1996-97 kits, red twin = the 4.2 random pairs).
