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

## Plan B: real 1984-85 kits of six big clubs (format: type shirt stripes shorts socks; colours 1 white 2 black 4 red 5 blue 6 maroon 9 yellow 10 purple)
Source: the kit box of each club's 1984-85 season article on en.wikipedia (raw wikitext, CC BY-SA; read only, the pattern PNGs were NOT downloaded), hand-checked against the clubs' known colours. Rule: colours come ONLY from the template's hex values; a pattern name is never evidence for a colour. Pattern type comes from the arm / shirt colours and the pattern names only.
| club | article (revid) | home | away |
|---|---|---|---|
| Internazionale | 1984-85 Inter Milan season (1385676423) | black-blue stripes, black shorts + socks (unchanged) | white (unchanged) |
| AC Milan | 1984-85 AC Milan season (1356179308) | red-black stripes, white shorts, black socks (socks fixed) | white (unchanged) |
| Juventus | 1984-85 Juventus FC season (1376650069) | white-black stripes, white shorts + socks (shorts1 / socks1 = ffffff in the box) | navy, gold sleeves + socks, blue shorts |
| Real Madrid | 1984-85 Real Madrid CF season (1377285203) | white (unchanged) | lilac shown as purple 10, blue shorts |
| FC Barcelona | 1984-85 FC Barcelona season (1367897739) | blue-garnet stripes, blue shorts + socks (unchanged) | yellow, blue shorts + socks |
| Bayern Munich | 1984-85 FC Bayern Munich season (1377865914) | all red | white (unchanged) |
Provisional: Bayern's away shirt (the article gives red details on white: kept plain white), Real's lilac (nearest game colour).

Gate: `tools/hosttest/tests/test_kits8485.py` (sample clubs = their 1996-97 kits, red twin = the 4.2 random pairs).

## Plan B (a): 12 more clubs, 27/11/2026 (Davide confirmed the PNG download in chat)

Source: the kit box of each club's 1984-85 season article on en.wikipedia (raw wikitext, CC BY-SA) AND its `Kit body` pattern PNG from Wikimedia Commons (39 files, one per directory under `internal/kitsb_png/`, never in the repo): the pattern art decides the displayed shirt colour where it is opaque (Arsenal away, Roma, Manchester United), the hex values decide the rest. Only the body patterns were downloaded; shorts / socks come from the hex values.
Clubs without a 1984-85 season article or without kit parameters stay as they were: 22 of the 40 searched (Tottenham, Manchester City and Aston Villa have the article but no kit box).

| club | article (revid) | home | away |
|---|---|---|---|
| Liverpool | 1984–85 Liverpool F.C. season (1382008819) | red, red shorts + socks | yellow (shorts + socks yellow) |
| Everton | 1984–85 Everton F.C. season (1374300465) | blue, white shorts + socks | unchanged (box has no away kit) |
| Manchester United | 1984–85 Manchester United F.C. season (1303861162) | red, white shorts, black socks | white, black shorts, white socks |
| Arsenal | 1984–85 Arsenal F.C. season (1368665003) | red, white sleeves, white shorts, red socks | yellow (pattern art), white shorts + socks per box |
| Nottingham Forest | 1984–85 Nottingham Forest F.C. season (1349379683) | all red | all yellow |
| AS Roma | 1984–85 AS Roma season (1278044376) | maroon, red shorts, maroon socks | white, white shorts + socks (box has no hex) |
| SSC Napoli | 1984–85 SSC Napoli season (1352682953) | light blue, white shorts (box has none), light-blue socks (unchanged) | white, white shorts + socks (cream e8e8d2) |
| Hellas Verona | 1984–85 Hellas Verona season (1375116675) | blue, blue shorts + socks (yellow shoulder stripes ignored) | yellow, yellow shorts + socks |
| Torino | 1984–85 Torino Calcio season (1387512258) | maroon, white shorts, maroon socks (unchanged) | white, maroon shorts, white socks |
| Sampdoria | 1984–85 UC Sampdoria season (1357253939) | blue, white shorts (box has none), blue socks | white, white shorts (box has none), blue socks |
| Atletico Madrid | 1984–85 Atlético Madrid season (1363695210) | red-white stripes, blue shorts, red socks | red (blue/white band ignored), red shorts + socks |
| Paris Saint-Germain | 1984–85 Paris Saint-Germain FC season (1378178852) | white (central red-blue band not representable), white shorts + socks | navy, red shorts, white socks |

Provisional (the box is incomplete or the game cannot draw the pattern; marked in the commit): Everton away, Arsenal away shorts / socks, Roma away, Napoli home shorts, Sampdoria shorts and away shirt, Atletico away, PSG home (central band) and away.
Gate: `tools/hosttest/tests/test_kits8485.py` PLAN_B now lists 18 clubs.

## 4.3 closing (Davide 27/11: option A)

The row closes at the 18 clubs of plan B + plan B (a), each with a dated source (revision ids above). Every other club of the world (1074 rows of `packs/europe-1984-85`) keeps its plan-A kit and is listed in `notes/world-1984-85-kits-nosource.txt` (country, pack key, name). The ~80 top-division clubs of the five big leagues that have a sourced kit box are a 5.0 (or 5.0.x) data-only item (backlog-50).
