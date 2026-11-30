"""Season packs: historic seasons from data files (phase A, 2026-10-09).

A season pack is a folder (packs/<id>/) with no code, only data:
  pack.json    competitions, team files, rules, squad building, which club plays which European cup
  clubs.csv    key, name (SWOS, <= 16 chars), coach, country (code), file (a key of pack.json 'files'),
               template, target, kit, source (provenance: the source's club name)
  players.csv  club, name, role (G/D/M/A; '?' = no known name, a filler) — in squad order
  ties.csv     competition, round, home, away, winner — every tie of every cup; a bye is a row with no away club
               (round 1); the winner is empty in the final

The compiler is deterministic: the same pack gives the same TEAM files and the same exe bytes. It replaces the hand
written ddr89.py / euro8889.py of 2.6 (the DDR 1988-89 is now packs/ddr-1988-89, byte-identical output).

Engine facts used here (see the hex manual, chapter 17):
- teamsCountryNumbers[n] = the global number of file n's first club; the game reads it only in SetTeamGlobalNumbers
  (global = tcn[byte 0] + byte 1), so a row's base is what matters and the mod's closing entry after a pack's last own
  file is filler (an own base always wins over it: _tcn, MC 13/11); a single-league country still holds exactly its
  league, cup-only clubs in their own file ('cuponly');
- Season menu: CLASSIC SEASONS = pseudo-continent 97, listing the packs' countries;
- InitNewSeason: the country table [league, -2, cup, <European cup> or <league cup>, -1] fills slot 0, 1, 2;
  euro_slot2 swaps slot 2 for the cup of the first human-controlled club of the league that played in Europe (or skips
  it); a league cup (season.league_cup) is the game's own slot-2 contest (England 1996-97), its season end cseg_91AD0;
- cups are fixed team lists with fixed draws per round (historic.DRAWS): the real bracket if the real winners win.

Usage:
  python3 tools/mkseason.py check packs/ddr-1988-89     validate + summary
"""
import collections
import csv
import json
import complist
import globnum
import os
import random
import re
import struct
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
PACKS = os.path.join(ROOT, 'packs')
NATIONAL = 'national'                   # packs/<world>/national: the world's national teams (NationalPack)
WORLDS = ['europe-1984-85']                        # career worlds: packs/<world>/<country> (3.0: Europe 1984-85)
ENABLED = (os.environ['SEASON_PACKS'].split(',') if 'SEASON_PACKS' in os.environ else   # packs built into the mod,
           ['ddr-1988-89', 'italia-1947-48', 'world-cup-1934'] + [os.path.join(PACKS, w, c) for w in WORLDS                 # in this order
                              for c in sorted(os.listdir(os.path.join(PACKS, w)))
                              if not c.startswith('.') and c != NATIONAL])
                                        # (a name in packs/ or a path; SEASON_PACKS only for test builds)
TEAM_SIZE = 684
TF_LEAGUE = 25                          # TeamFile.league (team record offset)
UNUSED_LEAGUE = 1                       # an unused nation's league byte (the file's nations are league 0)
SEASONS = 97                            # pseudo-continent 'classic seasons' of the Season menu
SEASONS_NAMES = {'it': b'STAG. STORICHE', 'en': b'CLASSIC SEASONS', 'fr': b"SAISONS D'ANTAN", 'de': b'SAISONKLASSIKER'}
SEASONS_REC = [None]                    # obj2 offset of its countriesTable record (historic.hist_names colours it)
CAREERS = 98                            # pseudo-continent 'classic careers' of the career team selector
CAREERS_NAMES = {'it': b'STORICO', 'en': b'HISTORIC', 'fr': b'HISTORIQUE', 'de': b'HISTORISCH'}   # (W-modes M2, Davide
                                        # 2026-11-04: the purple box of the friendly / DIY / career pickers; was CARR. STORICHE)
CAREERS_REC = [None]
WCONT_KEY = {}                          # (4.0.6 P3) a continent list's menu id -> its continent key (CONT_ORDER)
WCONT_IDS = {}                          # world 2025-26: world n -> [(menu id, [country files], top level)] when the world
CONT_ORDER = ['europe', 'south_america', 'north_america', 'asia', 'africa', 'oceania']   # spans several continents
OTHER_NAMES = {'it': b'ALTRE NAZIONI', 'en': b'OTHER NATIONS', 'fr': b'AUTRES PAYS', 'de': b'WEITERE LAENDER'}
WCONT_MAX = int(os.environ.get('WCONT_MAX', 44))                             # countries a continent list of a world holds (more exits to DOS)
CONT_NAT = {'europe': 80, 'africa': 81, 'south_america': 82, 'north_america': 83, 'asia': 84, 'oceania': 85}
WMENU = 200                             # a world's entry in the CLASSIC CAREERS list: pseudo-continent 200 + world number
WORLD0_NAMES = {'it': b'MONDO 1996-97', 'en': b'WORLD 1996-97', 'fr': b'MONDE 1996-97', 'de': b'WELT 1996-97'}   # W-modes M2: the 1996-97 game's entry (WMENU + 0)
                                        # in the friendly / DIY STORICO box (TEXT PENDING: Davide's Q1-Q3 via Regia)
W0_IDS = []                             # (W-modes M2) its continents' proxies: (menu id, the game's continent 80..85)
                                        # (its countries), named by the root pack's world_cups.name
CAREER_DATA = [None]                    # obj1 pages of the career packs' structs (patch.py, only with worlds)
CAREER_DATA_SIZE = 0x2000                # grows to 3 pages for a big world (career_data_pages)


def career_data_pages():
    """obj1 pages of the career packs' structs: 2, or 3 when the worlds hold more than ~75 country packs (~105 B
    each; world 2026-27: 87)."""
    n = sum(len(pks) for pks in worlds().values())
    if not multi_ns():
        return 3 if n * 105 > 0x2000 else 2
    ns = len(worlds()) * 151 * 10 + 512         # several worlds: + the namespaces' rows (ns_emit)
    return max(2, -(-(n * 105 + ns) // 0x1000))


LEAGUE_AT = {}                          # (world, league file) -> obj1 offset of its league struct (patch)


def league_at(world, lfile, what):
    """LEAGUE_AT[(world, lfile)], refused with the key when the struct is missing (S7: a table keyed by a league
    struct - lrank, ko spec, dplay - of a file with no struct of its own yet, e.g. file B before MC's §3 glue)."""
    _need((world, lfile) in LEAGUE_AT, f'{what}: world {world} team file {lfile} has no league struct (LEAGUE_AT)')
    return LEAGUE_AT[(world, lfile)]
CAREER_CAVE = [None]                    # obj1 page of the career world code (patch.py adds it when worlds exist)
INST_STUB = [None]                      # obj1 offset of cont_check's world-files check stub (instcheck.place)
CAREER_CAVE_SIZE = 0x2000               # 3.1: two pages (patch.py; three with several worlds, cave_pages)
ROUND = {'two_legs': 0x94, 'two_legs_pens': 0x84, 'single': 0x14, 'single_et': 0x54}   # knockout round byte: two legs (away goals),
                                                                 # single match, single match + extra time/penalties
# tourney packs (3.2, CLASSIC TOURNEYS): matches of a knockout stage = the legs byte of a worldCup-layout stage (as the
# World Cup 1982 / Mitropa 1934 / FA Cup 1871-72 of historic.py). *_replay: a draw (on aggregate) is replayed, a drawn
# replay is decided by a coin toss (historic coin_draw): those tourneys use no penalties at all.
MATCHES = {'single': 0x14, 'single_et': 0x54, 'two_legs': 0x94, 'two_legs_pens': 0x84, 'single_replay': 0x00,
           'two_legs_replay': 0x80}   # (two_legs_pens: no away goals, a level aggregate straight to penalties)
REPLAY = ('single_replay', 'two_legs_replay')
UEFA_NAMES = {'cc': ('UEFA CHAMPIONS LEAGUE', 'CHAMPIONS LEAGUE'), 'cwc': ('UEFA EUROPA LEAGUE', 'EUROPA LEAGUE'),
              'uefa': ('UEFA CONFERENCE LEAGUE', 'CONF. LEAGUE')}     # a league-phase world's cups (official)
RESERVED_IDS = {0xAD, 0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xFC, 0xFD, 0xFE} | set(range(0x6c, 0x7f))   # hand-made contests (historic, finals97,
                                                                               # sacups, cafcups, Australian cup,
                                                                               # uefaq's qualifying ties 7C..7E,
                                                                               # dplay's play-offs FC..FE)
WORLD0_IDS = set(range(0xF2, 0xFA)) | {0xFF, 0xBF, 0xC0, 0x87, 0xA1, 0xA2, 0x8B} \
    | {0x2F, 0x30, 0x38, 0x4A}   # 4.0 package 7 (+ its real draws); package 6: Brazilian state championships
# contests hand-made for world 0, the original 1996-97 world (4.0: its national cups, state
                        # championships ...): refused in non-world packs (seasons, tourneys) only; the career worlds'
                        # packs may reuse them (a world career never loads world 0's contests)
AU_CUP_SIG = bytes((0xAD, 1, 0x2C, 0x28, 0x50))   # SWOS's Australian cup: layout of a 'national' cup
COUNTRY = {'ALB': 0, 'AUT': 1, 'BEL': 2, 'BUL': 3, 'CYP': 5, 'TCH': 6, 'DEN': 7, 'ENG': 8, 'FIN': 12, 'FRA': 13, 'GDR': 14,
           'FRG': 14, 'GRE': 15, 'HUN': 16, 'ISL': 17, 'IRL': 18, 'ITA': 20, 'LUX': 23, 'MLT': 24, 'NED': 25,
           'NIR': 26, 'NOR': 27, 'POL': 28, 'POR': 29, 'ROU': 30, 'URS': 31, 'SCO': 33, 'ESP': 35, 'SWE': 36,
           'SUI': 37, 'TUR': 38, 'WAL': 40, 'YUG': 41}
COUNTRY.update({'CRO': 4, 'CZE': 6, 'GER': 14, 'EST': 10, 'FRO': 11, 'ISR': 19, 'LVA': 21, 'LTU': 22, 'SMR': 32,
                'SVN': 34, 'UKR': 39, 'SRB': 41, 'BLR': 76, 'SVK': 78, 'XEU': 31, 'ALG': 42, 'ARG': 43, 'AUS': 44,
                'BOL': 45, 'BRA': 46, 'CRC': 47, 'CHI': 48, 'COL': 49, 'ECU': 50, 'SLV': 51, 'GUA': 51, 'HON': 51,
                'PAN': 51, 'JPN': 55, 'MEX': 60, 'NZL': 62, 'FIJ': 62, 'SOL': 62, 'PAR': 64, 'PER': 65, 'KSA': 67,
                'RSA': 69, 'URU': 71, 'USA': 73, 'QAT': 75, 'VEN': 77, 'EGY': 79})   # world 2025-26 (phase-0 prototype)   # code -> game country (team file whose clubs give templates)
COUNTRY.update({'RUS': 31, 'KAZ': 31, 'AZE': 31, 'ARM': 31, 'GEO': 31, 'MDA': 30, 'BIH': 41, 'KOS': 0, 'MKD': 41,
                'MNE': 41, 'AND': 35, 'GIB': 8, 'CAN': 73, 'KOR': 55, 'CHN': 55, 'IRN': 67, 'UAE': 67, 'MAR': 42,
                'TUN': 42, 'LIE': 37})                         # world 2026-27 (Transfermarkt): the countries it adds
COUNTRY.update({'SUR': 66, 'TPE': 67, 'IND': 75, 'GHA': 79})   # 5.0: never fewer countries than the original game
ROLES = 'GDMA'
BORROW = {'G': 'G', 'D': 'DMA', 'M': 'MDA', 'A': 'AMD'}   # slot role -> roles its player may come from


EXPLICIT_POS = ['G', 'RB', 'LB', 'D', 'RW', 'LW', 'M', 'A']        # player byte 26, bits 5-7
EXPLICIT_ROLE = {'G': 'G', 'RB': 'D', 'LB': 'D', 'D': 'D', 'RW': 'M', 'LW': 'M', 'M': 'M', 'A': 'A'}
EXPLICIT_SKIN = {'light': 0, 'ginger': 1, 'dark': 2, 'darkblond': 3}   # bits 3-4 (3: 3.3.0, blond.py)
EXPLICIT_SKILLS = ['pa', 've', 'he', 'ta', 'co', 'sp', 'fi']          # passing, shooting, heading, tackling, ball
                                                                      # control, speed, finishing: nibbles 1-7 of +28


def _num(row, col, lo, hi, where):
    v = (row.get(col) or '').strip()
    _need(v.isdigit() and lo <= int(v) <= hi, f'{where}: {col} must be a number {lo}..{hi}')
    return int(v)


def _nums(row, col, n, lo, hi, where):
    v = (row.get(col) or '').split()
    _need(len(v) == n and all(x.isdigit() and lo <= int(x) <= hi for x in v),
          f'{where}: {col} must be {n} numbers {lo}..{hi} separated by spaces')
    return [int(x) for x in v]

# 4.2 (Davide GO 14/11, club tactics): the starter slot roles of each tactic (record byte 24), as the original game's
# TEAM.0xx records line up for it (the most common order of the 1587 clubs, 0 G 1 RB 2 LB 3 D 4 RW 5 LW 6 M 7 A)
TACTICS = ['4-4-2', '5-4-1', '4-5-1', '5-3-2', '3-5-2', '4-3-3', '4-2-4', '3-4-3', 'SWEEP', '5-2-3', 'ATTACK', 'DEFEND']
TACTIC_SLOTS = {
    0: [0, 1, 3, 3, 2, 4, 6, 6, 5, 7, 7],      # 4-4-2   GK RB D D LB RW M M LW A A (895 of 910)
    1: [0, 1, 3, 3, 2, 4, 3, 6, 5, 6, 7],      # 5-4-1   GK RB D D LB RW D M LW M A (24 of 28)
    2: [0, 1, 3, 3, 2, 4, 6, 6, 5, 6, 7],      # 4-5-1   GK RB D D LB RW M M LW M A (37 of 40)
    3: [0, 1, 3, 3, 2, 4, 3, 6, 5, 7, 7],      # 5-3-2   GK RB D D LB RW D M LW A A (94 of 98)
    4: [0, 1, 3, 6, 2, 4, 6, 6, 5, 7, 7],      # 3-5-2   GK RB D M LB RW M M LW A A (136 of 145)
    5: [0, 1, 3, 3, 2, 4, 6, 7, 5, 7, 7],      # 4-3-3   GK RB D D LB RW M A LW A A (178 of 192)
    6: [0, 1, 3, 3, 2, 7, 4, 5, 7, 7, 7],      # 4-2-4   GK RB D D LB A RW LW A A A (3 of 5)
    7: [0, 1, 3, 6, 2, 4, 6, 7, 5, 7, 7],      # 3-4-3   GK RB D M LB RW M A LW A A (22 of 22)
    8: [0, 1, 3, 3, 2, 4, 6, 6, 5, 7, 7],      # SWEEP   as 4-4-2 (125 of 131)
    9: [0, 1, 3, 3, 2, 7, 3, 4, 7, 5, 7],      # 5-2-3   GK RB D D LB A D RW A LW A (13 of 16)
}
SLOT_POS = TACTIC_SLOTS[0]    # the game's 4-4-2 starter slots: GK RB D D LB RW M M LW A A (position bytes)
_POS_CLASS = {0: 0, 1: 1, 2: 1, 3: 1, 4: 2, 5: 2, 6: 2, 7: 3}     # GK / defender / midfielder / attacker


def slots_of(tactic):
    """The starter slot roles (position bytes) of a tactic byte; ATTACK / DEFEND / user tactics: 4-4-2's."""
    return TACTIC_SLOTS.get(tactic & 15, SLOT_POS)


# 4.2 real line-ups, flexible fit (Davide 14/11): a full-back may take a midfield slot (wing-back), a winger a forward
# slot (RW / LW count as midfielders, yet play up front in a 4-3-3 / 3-4-2-1)
FLEX_CLASS = {1: (1, 2), 2: (1, 2), 4: (2, 3), 5: (2, 3)}
FLEX_AS = {(1, 2): 4, (2, 2): 5, (4, 3): 7, (5, 3): 7}      # (position, new class) -> the position it plays as


def flex_positions(positions, tactic):
    """The XI's position bytes (11, one keeper) with the fewest FLEX_CLASS moves that fill tactic's slot classes
    (a moved RB plays as RW, LB as LW, RW / LW as A), or None when no such fill exists."""
    import itertools
    need = [sum(1 for p in slots_of(tactic) if _POS_CLASS[p] == q) for q in (1, 2, 3)]
    idx = [k for k, p in enumerate(positions) if p != 0]
    if len(idx) != 10:
        return None
    best = None
    for c in itertools.product(*[FLEX_CLASS.get(positions[k], (_POS_CLASS[positions[k]],)) for k in idx]):
        if [c.count(q) for q in (1, 2, 3)] == need:
            moves = sum(1 for k, q in zip(idx, c) if q != _POS_CLASS[positions[k]])
            if best is None or moves < best[0]:
                best = (moves, c)
    if best is None:
        return None
    out = list(positions)
    for k, q in zip(idx, best[1]):
        if q != _POS_CLASS[positions[k]]:
            out[k] = FLEX_AS[(positions[k], q)]
    return out


def _orig_shapes():
    """(lineup, positions) of every original 1996-97 record (lineupcheck.orig_shapes of orig/DATA): a world record that
    keeps one of them is the original game's own choice (the 1984-85 national teams' copies), never re-picked"""
    if not hasattr(_orig_shapes, 'c'):
        import lineupcheck
        _orig_shapes.c = lineupcheck.orig_shapes(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'orig', 'DATA'))
    return _orig_shapes.c


def auto_lineup(positions, tactic=0, pool=None):
    """16-byte lineup (record bytes 60..75) from the 16 players' position bytes (0 G 1 RB 2 LB 3 D 4 RW 5 LW 6 M 7 A,
    file order): the 11 starters take the slot roles of the tactic (slots_of: 4-4-2 = GK RB D D LB RW M M LW A A;
    exact position first, then the same class), the bench is the rest in file order. A squad of the real record order
    is not touched (it has its own). pool = the 11 indices that must start (a real XI: only the slots are chosen)."""
    assert len(positions) == 16 and (pool is None or len(set(pool)) == 11)
    cand = sorted(pool) if pool is not None else range(16)
    used, start = set(), [None] * 11
    for exact in (True, False):
        for k, want in enumerate(slots_of(tactic)):
            if start[k] is not None:
                continue
            for j in cand:
                ps = positions[j]
                if j not in used and (ps == want if exact else _POS_CLASS[ps] == _POS_CLASS[want]):
                    start[k] = j; used.add(j); break
    for k in range(11):
        if start[k] is None:
            start[k] = next(j for j in cand if j not in used); used.add(start[k])
    return start + [j for j in range(16) if j not in used]


class PackError(Exception):
    pass


# TM / press formations -> the SWOS tactic of the same shape (4.2 club tactics: the club's usual formation)
_FORMATION = {'4-4-2': 0, '4-4-1-1': 0, '4-2-2-2': 0, '4-1-2-1-2': 0, '4-3-1-2': 0, '4-1-3-2': 0,
              '5-4-1': 1, '5-3-1-1': 1, '5-2-2-1': 1,
              '4-5-1': 2, '4-1-4-1': 2, '4-2-3-1': 2, '4-3-2-1': 2, '4-4-2 double 6': 0,
              '5-3-2': 3, '5-2-1-2': 3, '5-1-2-2': 3,
              '3-5-2': 4, '3-4-1-2': 4, '3-1-4-2': 4, '3-5-1-1': 4, '3-3-2-2': 4,
              '4-3-3': 5, '4-3-3 attacking': 5, '4-3-3 defending': 5, '4-1-2-3': 5, '4-2-1-3': 5,
              '4-2-4': 6, '3-4-3': 7, '3-4-2-1': 7, '3-4-3 diamond': 7, '3-2-4-1': 7, '3-3-3-1': 7,
              '5-2-3': 9}


def tactic_of_formation(f):
    """SWOS tactic byte of a formation string ('4-2-3-1' -> 2 = 4-5-1), None when it is not one of _FORMATION."""
    f = ' '.join((f or '').replace('–', '-').split()).lower()
    return _FORMATION.get(f, _FORMATION.get(f.split(' ')[0] if f else ''))


# 4.3 historic-pack tactics (row 27, Davide 15/11; MC 27/11): the period systems -> the SWOS tactic of the nearest shape.
# SWOS has no two-back tactic: the metodo's / the pyramid's centre-half drops in as the third back (3-4-3, as the WM).
_HIST_FORMATION = {'sistema': 7, 'wm': 7, '3-2-2-3': 7, 'metodo': 7, 'ww': 7, '2-3-2-3': 7, 'piramide': 7, '2-3-5': 7,
                   'mezzo sistema': 8, 'vianema': 8, 'catenaccio': 8, 'libero': 8, 'sweeper': 8}


def tactic_of_hist(f):
    """SWOS tactic byte of a period system ('sistema', 'metodo', 'mezzo sistema' ...) or of a modern formation string"""
    k = ' '.join((f or '').replace('–', '-').split()).lower()
    return _HIST_FORMATION.get(k, tactic_of_formation(k))


def tactic_of_squad(positions, prefer=None):
    """Fallback without a known formation: the tactic (of 4-4-2, 5-4-1, 4-5-1, 5-3-2, 3-5-2, 4-3-3, 3-4-3) whose
    defender / midfielder / attacker split is nearest the squad's outfield split (16 position bytes); ties -> the
    first (4-4-2), or prefer (the coach's formation) when it is one of the nearest."""
    n = [sum(1 for p in positions if _POS_CLASS[p] == c) for c in (1, 2, 3)]
    tot = sum(n) or 1
    best = None
    for t in (0, 1, 2, 3, 4, 5, 7):
        want = [sum(1 for p in TACTIC_SLOTS[t] if _POS_CLASS[p] == c) for c in (1, 2, 3)]
        d = sum((10 * x / tot - w) ** 2 for x, w in zip(n, want))
        if best is None or d < best[0] - 1e-9 or (abs(d - best[0]) <= 1e-9 and t == prefer):
            best = (d, t)
    return best[1]


TACTIC_SHARE_MAX = 0.70      # a world / pack of explicit clubs: no tactic on more than 70% of them (the original: 57% 4-4-2)
TACTIC_SHARE_MIN_CLUBS = 40  # (small packs - a tourney, one cup - are not checked)


# where a club's tactic comes from (clubs.csv 'tactic_src', else pack.json "tactic_src", else 'squad' - a clubs.csv
# without the column and no pack key: pre-4.2 data, 'none', not checked; buildrel refuses it in a release; MC 14/11):
# coach = its coach's real formation, record = a historic database's own byte (DaniSwos 1984-85, the original files),
# squad = its squad's defender / midfielder / attacker split, spread = drawn from its country's coaches' formations
TACTIC_SRCS = ('coach', 'record', 'squad', 'spread')


def tactic_spread(tactics, where='clubs'):
    """Refuse (PackError) a set of >= TACTIC_SHARE_MIN_CLUBS clubs where one tactic holds more than TACTIC_SHARE_MAX."""
    import collections
    tactics = [t & 15 for t in tactics]
    if len(tactics) < TACTIC_SHARE_MIN_CLUBS:
        return None
    t, k = collections.Counter(tactics).most_common(1)[0]
    _need(k <= TACTIC_SHARE_MAX * len(tactics), f'{where}: {k} of {len(tactics)} clubs on tactic '
          f'{TACTICS[t] if t < len(TACTICS) else t} (> {TACTIC_SHARE_MAX:.0%}): set each club\'s real tactic')
    return t, k


def _need(cond, msg):
    if not cond:
        raise PackError(msg)


def _sn(s):
    """SWOS player name: upper case ASCII, the German sharp s as SS (NFKD would drop it)."""
    import c1c2
    return c1c2.swos_name(s.replace('ß', 'ss'))


def _bare(s):
    """Name without the Italian numbering of namesakes (FERRARIS II, MENTI II): sources do not agree on it."""
    return re.sub(r' (I{1,3}|IV|V|VI)$', '', s)


def _norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]', '', s.replace('fc', '').replace('-', ''))


def _records(data):
    return [data[2 + k * TEAM_SIZE:2 + (k + 1) * TEAM_SIZE] for k in range(struct.unpack('>H', data[:2])[0])]


def area_byte(x):
    """A level's area as gplay.c pg_season reads it: low nibble the 1st choice (A = 0), high nibble the 2nd + 1 (F none,
    E any group: a second team; + 8: never another group, 'C,B!') - 'C' -> 0xF2, 'C,B' -> 0x22, 'C,B!' -> 0xA2,
    'A,*' -> 0xE0 (4.0.5, Serie C groups)."""
    first, _, second = x.partition(',')
    ban = second.endswith('!')                  # ('A,B!': never another group - a northern club never in C)
    second = second.rstrip('!')
    return 'ABCDEFGHI'.index(first) | (0xE0 if second == '*' else
                                       ('ABCDEFGHI'.index(second) + 1 | 8 * ban) << 4 if second else 0xF0)


def _shirt_numbers(data):
    """Team file bytes with every shirt number outside 1..99 replaced by the lowest number of 1..16 its club does not
    use (record order): the mod draws 1..99 over the controlled / booked player (shirtnum.py), others not at all.
    Returns (bytes, count)."""
    d, n = bytearray(data), 0
    for k in range(struct.unpack('>H', d[:2])[0]):
        at = [2 + k * TEAM_SIZE + 76 + j * 38 + 2 for j in range(16)]
        free = sorted(set(range(1, 17)) - {d[a] for a in at})
        for a in at:
            if not 1 <= d[a] <= 99:
                d[a] = free.pop(0)
                n += 1
    return bytes(d), n


def _xtra_cap(q, r):
    """An extra player (XTRA.nnn) no better than the MEDIAN of his club's 16 (Davide 2026-10-16: the managed club
    must not be favoured; 4.3, Davide 23/11: the median, not the weakest - good players outside the 16 stay playable): goalkeeper price <=
    the median keeper price of the record; outfield skill sum and price <= the median outfield price of the record (skills scaled down in
    proportion, key-skill marks kept; price = sum). Median = the middle price, the lower of the two middle ones for an even count."""
    ps = [r[76 + j * 38:76 + (j + 1) * 38] for j in range(16)]
    gk = q[26] >> 5 == 0
    same = [p[32] for p in ps if (p[26] >> 5 == 0) == gk] or [p[32] for p in ps]
    cap = sorted(same)[(len(same) - 1) // 2]
    if gk:
        q[32] = min(q[32], cap)
        return q
    nib = [q[28] & 15] + [q[29 + i // 2] >> (4 * (1 - i % 2)) & 15 for i in range(6)]
    val = [v & 7 for v in nib]
    tot = sum(val)
    if tot > cap:                                  # scaled in proportion: the player's profile stays his own
        exact = [v * cap / tot for v in val]
        val = [int(x) for x in exact]
        for i in sorted(range(7), key=lambda i: (val[i] - exact[i], i))[:cap - sum(val)]:
            val[i] += 1
    nib = [(n & 8) | v for n, v in zip(nib, val)]
    q[28] = (q[28] & 0xF0) | nib[0]
    for i in range(3):
        q[29 + i] = nib[1 + 2 * i] << 4 | nib[2 + 2 * i]
    q[32] = min(q[32], sum(val))
    return q


def _place_numbers(data):
    """Team file bytes with the shirt numbers of the era before squad numbers (3.3.4, Davide: in 1984-85 the starters
    wore 1..11 and the substitutes 12..16, and a player kept his historic number, Franco Baresi the 6 at Milan): the
    11 starters (line-up places 1..11, record bytes 60..75) keep a number of 1..11 that no other starter wears, the 5
    substitutes one of 12..16; everyone else gets the free numbers of his group in line-up order. The game keeps it:
    SetBenchPlayersNumbers numbers the bench 12..16 and a squad-screen swap exchanges the two numbers.
    Returns (bytes, count changed)."""
    d, n = bytearray(data), 0
    for k in range(struct.unpack('>H', d[:2])[0]):
        r = 2 + k * TEAM_SIZE
        at = [r + 76 + j * 38 + 2 for j in d[r + 60:r + 76]]          # number byte of the player at each place
        for places, nums in ((range(0, 11), range(1, 12)), (range(11, 16), range(12, 17))):
            keep, used = {}, set()
            for i in places:
                if d[at[i]] in nums and d[at[i]] not in used:
                    keep[i] = d[at[i]]
                    used.add(d[at[i]])
            free = [x for x in nums if x not in used]
            for i in places:
                v = keep[i] if i in keep else free.pop(0)
                if d[at[i]] != v:
                    d[at[i]] = v
                    n += 1
    return bytes(d), n


def _csv(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class Pack:
    def __init__(self, path):
        self.path = path
        self.meta = complist.fit_titles(json.load(open(os.path.join(path, 'pack.json'), encoding='utf-8')))
        m = self.meta
        _need(m.get('format') == 1, 'pack.json: format must be 1')
        self.files = {k: (v['file'], v['base']) for k, v in m['files'].items()}
        self.clubs = {}
        for row in _csv(os.path.join(path, 'clubs.csv')):
            _need(row['key'] not in self.clubs, f"clubs.csv: duplicate key {row['key']}")
            _need(row['file'] in self.files, f"clubs.csv: {row['key']}: unknown file {row['file']}")
            _need(0 < len(row['name']) <= 16 and row['name'] == row['name'].upper(),
                  f"clubs.csv: {row['key']}: name must be 1-16 upper-case characters")
            _need(m.get('kind') == 'tourney' or row['country'] in COUNTRY,
                  f"clubs.csv: {row['key']}: unknown country code {row['country']}")
            self.clubs[row['key']] = row
        self.players = {k: [] for k in self.clubs}
        self.prows = {k: [] for k in self.clubs}
        for row in _csv(os.path.join(path, 'players.csv')):
            _need(row['club'] in self.players, f"players.csv: unknown club {row['club']}")
            _need(row['role'] in ROLES, f"players.csv: {row['club']} {row['name']}: role must be one of G D M A")
            self.players[row['club']].append((row['name'], row['role']))
            self.prows[row['club']].append(row)
        self.ties = {}
        for row in _csv(os.path.join(path, 'ties.csv')):
            for side in ('home', 'away', 'winner'):
                _need(not row[side] or row[side] in self.clubs, f"ties.csv: unknown club {row[side]}")
            self.ties.setdefault(row['competition'], []).append(row)
        # ordinal of every club in its file (csv order)
        self.where = {}
        self.slot_rated = {}                    # {club: player slots rated from the calibrate template} (_hist_rebalance)
        count = {}
        for k, c in self.clubs.items():
            n = count.get(c['file'], 0)
            self.where[k] = (self.files[c['file']][0], n)
            count[c['file']] = n + 1
        self.count = count
        self.comps = m['competitions']
        self.kind = m.get('kind', 'season')
        _need(self.kind in ('season', 'career', 'tourney'), "pack.json: kind must be 'season', 'career' or 'tourney'")
        self.world = None
        if self.kind == 'tourney':              # 3.2: CLASSIC TOURNEYS only (no league, no Season / Career entry)
            self.league, self.league_clubs, self.division, self.reserve_clubs = None, [], {}, []
            _need(self.comps and all(c['type'] in ('tourney', 'league') for c in self.comps),
                  "a tourney pack holds competitions of type 'tourney' or 'league' only")
            for c in self.comps:
                self.tourney(c) if c['type'] == 'tourney' else self.round_robin(c)     # validates
            return
        self.league = next(c for c in self.comps if c['key'] == m['season']['league'])
        roles = lroles = self.league_roles()       # (S7: a league over two team files - every 'divisions' role;
        self.shaped = len([k for k, v in m['files'].items() if 'divisions' in v]) >= 2   # Pack.shaped as 42-n7reg's)
        self.league_clubs = [k for k, c in self.clubs.items() if c['file'] in lroles]
        nd = len(self.divisions())                 # (a club of the 'reserve' (gplay loser_div 'reserve', league
        rsv = ('reserve', 'pool') if self.shaped else ('reserve',)   # 'reserve'): out of every division, = nd)
        self.division = {k: nd if self.clubs[k].get('division') in rsv else
                         int(self.clubs[k].get('division') or 0) for k in self.league_clubs}
        if self.shaped:
            self._shape_check(roles, nd)
        self.reserve_clubs = [k for k in self.league_clubs if self.division[k] == nd]
        divs = self.divisions()
        for d, dv in enumerate(divs):
            n = sum(1 for k in self.league_clubs if self.division[k] == d)
            _need(n == dv['teams'], f"{self.league['key']}: division {d + 1} has {n} clubs in clubs.csv, {dv['teams']} in pack.json")
            fx = any('fixtures' in st for st in ((dv.get('split') or {}).get('stages') or []))
            _need(n <= (split_nmax() if fx else 24), f"{self.meta['id']}: {self.league['key']}: division {d + 1} has {n} clubs: at most 24 (the game's "
                  'round-robin pairing; more = fixtures past the team list, team 0, VerifyTeamLoaded int 3 at the season end; '
                  'a split with a fixture list from day 0: up to split.NMAX)')
            import longtable                    # 4.0: the table screen (longtable.py: 24 rows shown, scrolled) - a bigger
            _need(n <= longtable.MAX, f"{self.meta['id']}: {self.league['key']}: division {d + 1} has {n} clubs: the "
                  f"league table screen shows at most {longtable.MAX} (longtable.MAX; more was drawn past the screen, over "
                  'the font and the menu sprites)')
        _need(sum(dv['teams'] for dv in divs) == len(self.league_clubs) - len(self.reserve_clubs),
              f"{self.league['key']}: clubs outside the divisions")
        rs = self.league.get('reserve')
        _need(not self.reserve_clubs or rs, f"{self.league['key']}: clubs.csv has 'reserve' clubs but no league 'reserve'")
        self.pool_key, self.pool_clubs = None, []
        if rs and rs.get('off_file'):           # the off-file pool (Eccellenza: gplay.c ri_season swaps identities):
            pool, first = rs.get('pool') or [], rs.get('first') or []   # file key 'pool' = a pseudo file
            self.pool_key = 'pool'
            self.pool_clubs = [k for k, c in self.clubs.items() if c['file'] == 'pool']
            _need('pool' in self.files and not self.reserve_clubs and self.pool_clubs and
                  set(pool) == set(self.pool_clubs) and set(first) <= set(pool) and rs.get('then', 'rotation') == 'rotation',
                  f"{self.league['key']}: an off-file reserve: files 'pool', clubs.csv rows of file 'pool' = reserve pool, "
                  "no 'reserve' division")
            _need(all(v[0] != self.files['pool'][0] for k, v in self.files.items() if k != 'pool'),
                  f"{self.league['key']}: the pool's file number must differ from every team file")
        elif rs:
            pool, first = rs.get('pool') or [], rs.get('first') or []
            _need(set(pool) == set(self.reserve_clubs) and set(first) <= set(pool) and rs.get('then', 'rotation') == 'rotation',
                  f"{self.league['key']}: reserve {{first, pool = every 'reserve' club of clubs.csv, then: 'rotation'}}")
        lowf = self.league['clubs']                 # (S7: the off-file pool swaps on the lowest level's file)
        if self.shaped:
            lowf = next(r for r in roles if len(divs) - 1 in self.meta['files'][r]['divisions'])
        self.pool_file = self.files[lowf][0] if self.pool_key else None
        st_res = [c for c in self.comps if c['type'] == 'state' and (c.get('reserve') or {}).get('off_file')]
        if st_res:                              # state championships' off-file pools (Brazil 2026: the A2 clubs)
            _need(not self.pool_key, f"{self.meta['id']}: one off-file pool kind per pack (league or states)")
            self.pool_key = 'pool'
            self.pool_clubs = [k for k, c in self.clubs.items() if c['file'] == 'pool']
            allp = [k for c in st_res for k in c['reserve'].get('pool') or []]
            _need('pool' in self.files and self.pool_clubs and sorted(allp) == sorted(self.pool_clubs),
                  f"{self.meta['id']}: state reserves: files 'pool'; every clubs.csv row of file 'pool' in exactly one "
                  "state's reserve.pool")
            sf = {self.clubs[k]['file'] for c in st_res for k in c['clubs']} - {self.league['clubs'], 'pool'}
            _need(len(sf) == 1, f"{self.meta['id']}: the states' own clubs in one team file ({sorted(sf)})")
            self.pool_file = self.files[sf.pop()][0]
            for c in st_res:
                _need(isinstance(c.get('relegated'), int) and 0 <= c['relegated'] <= len(c['reserve']['pool']),
                      f"{c['key']}: 'relegated' n (0 .. its pool's size)")
                _need(len(c['clubs']) <= 16, f"{c['key']}: at most 16 clubs in a state contest with a pool (gplay.c RO)")
            sp = m.get('state_spares') or []
            inc = {k for c in self.comps if c['type'] == 'state' for k in c['clubs']}
            _need(all(k in self.clubs and self.files.get(self.clubs[k]['file'], (None,))[0] == self.pool_file
                      and k not in inc for k in sp) and len(set(sp)) == len(sp),
                  f"{self.meta['id']}: state_spares = distinct clubs of the states' file, in no state contest")
        par = self.league.get('parallel')          # parallel groups (Serie C 3 x 20; several levels): pgroups.py
        if par:
            pars = par if isinstance(par, list) else [par]
            nxt = 1
            for q in pars:
                u, f, n = q.get('upper'), q.get('first'), q.get('count')
                _need(isinstance(f, int) and f >= nxt and (u is None or u == f - 1) and isinstance(n, int)
                      and 2 <= n <= 9 and f + n <= len(divs),
                      'league.parallel: {upper, first = upper + 1, count 2..9} (or a list of them, top-down, not '
                      'overlapping), the groups being divisions of the chain')
                nxt = f + n
            _need(isinstance(par, list) or nxt == len(divs), 'league.parallel: one level of groups must be the last '
                  'divisions (several levels: a list)')
            _need(self.league.get('playoffs') in (None, 'ita'), "league.playoffs: 'ita' (the Italian play-offs, dplay.py: "
                  'on the first level of groups, Serie C)')
            n = max(q['count'] for q in pars)
            for k in self.league_clubs:
                a = self.clubs[k].get('area') or ''
                if a == 'reserve':
                    continue
                parts = a.split('/') if '/' in a else [a]
                _need(a == '' or all(re.fullmatch(f"[{'ABCDEFGHI'[:n]}](,([{'ABCDEFGHI'[:min(n, 7)]}]!?|\\*))?", x) for x in parts)
                      and len(parts) in (1, len(pars)),
                      f"clubs.csv: {k}: area A..{'ABCDEFGHI'[n - 1]} (a group, every level) or one per level of groups "
                      f"(A/B...: {len(pars)} levels); a level may give a 2nd choice: 'C,B' (or 'A,*': any group)")
        if (self.league and len(divs) > 1 and self.league.get('playoffs') != 'ita'   # (Italy: dplay's own counts;
                and not os.environ.get('MKSEASON_NOBALANCE')):                       # harness: a build as it is)
            self._balance(divs)
        if self.league and m.get('world') is not None and len(divs) > 1:
            par = self.league.get('parallel')
            pars = {q['first']: q['count'] for q in (par if isinstance(par, list) else [par] if par else [])}
            low, d = 0, 0
            while d < len(divs):
                low, d = d, d + pars.get(d, 1)
            _need(not any(dv.get('relegated', 0) for dv in divs[low:]) or self.league.get('ko_playoffs'),
                  f"{self.meta['id']}: {self.league['key']}: the lowest level relegates ('relegated' > 0) but the league "
                  "has no 'ko_playoffs': only gplay's season end balances those moves (cseg_9487A traps); relegate "
                  "through a play-out with loser_div 'reserve', or add one ko_playoffs entry")
        for c in self.comps:
            if c['type'] == 'state':     # a state championship (statespec.py / statecup.py)
                self.state(c)            # validates
            if c['type'] == 'cup':
                self.bracket(c)          # validates
                _need(c.get('first_round', 1) in range(1, 7), f"{c['key']}: first_round 1..6 (the first round's number)")
                _need(c.get('round_names') in (None, 'numbered'),
                      f"{c['key']}: round_names 'numbered' (FA Cup style: no ROUND OF 16 name, rnames.py) or absent")
            _need(not c.get('classic_tourney') or c['type'] == 'league',
                  f"{c['key']}: classic_tourney is for leagues (a cup or a tournament: a tourney pack, see packs/README.md)")
        self.world = m.get('world')
        if self.world is not None:
            _need(self.kind == 'career' and isinstance(self.world, int) and 1 <= self.world <= 50,
                  'pack.json: world must be a number 1..50 (career packs only)')
            pl = m.get('europe_places', {})
            _need(set(pl) <= {'cc', 'cwc', 'uefa'}, 'europe_places: keys cc, cwc, uefa')
            for key, clubs in m.get('first_europe', {}).items():
                # any number of clubs per country (the real first season: a holder that is also champion, a club
                # of a country with no league); world_defs checks each cup's total = places + 1
                _need(key in ('cc', 'cwc', 'uefa'), f'first_europe.{key}: keys cc, cwc, uefa')
                for c in clubs:
                    _need(c in self.league_clubs, f'first_europe.{key}: {c} is not a league club')
        _need(m['season'].get('cup') or not m['season'].get('europe'), 'season: European cups need a national cup')
        lc = m['season'].get('league_cup')         # the league cup: the country table's slot 2 (the game's own, as
        if lc:                                     # England's 1996-97 one; the season end's cseg_91AD0)
            _need(m['season'].get('cup') and not m['season'].get('europe') and lc != m['season']['cup'],
                  'season.league_cup needs a national cup (slot 1) and no season.europe (slot 2)')
            _need(any(c['key'] == lc and c['type'] == 'cup' for c in self.comps), f'season.league_cup: no cup {lc}')
        for club, cup in m['season'].get('europe', {}).items():
            _need(club in self.league_clubs, f'season.europe: {club} is not a league club')
            _need(club in self.bracket(self.comp(cup))['clubs'], f'season.europe: {club} does not play {cup}')

    def _balance(self, divs):
        """Every level of the chain (a division, or a level of parallel groups) keeps its size at the season end: the
        clubs relegated from the level above + promoted from the one below = the level's own promoted + relegated;
        a promotion play-off ('ko_playoffs') with no entrant from winner_div sends one more club up."""
        par = self.league.get('parallel')
        pars = {q['first']: q['count'] for q in (par if isinstance(par, list) else [par] if par else [])}
        lv, d = [], 0
        while d < len(divs):
            lv.append(list(range(d, d + pars.get(d, 1))))
            d += pars.get(d, 1)
        lvl = {dv: i for i, ds in enumerate(lv) for dv in ds}
        up = [sum(divs[x].get('promoted', 0) for x in ds) for ds in lv]
        down = [sum(divs[x].get('relegated', 0) for x in ds) for ds in lv]
        extra = [0] * len(lv)                      # play-off moves: + into a level, - out of it
        for po in self.league.get('ko_playoffs') or []:
            if po.get('kind') == 'promedio':         # Argentina: 2 down from division 0 (promedio + annual table)
                extra[lvl[0]] -= 2
                extra[lvl[po.get('loser_div', 1)]] += 2
                continue
            if po.get('kind') != 'promotion':
                continue
            ents = [e for e in po['entrants'] if isinstance(e, list)]
            wd = po.get('winner_div', 0)
            if ents and not any(e[0] == wd for e in ents):
                extra[lvl[wd]] += 1
                extra[lvl[ents[0][0]]] -= 1
        for i in range(len(lv)):
            gain = (down[i - 1] if i else 0) + (up[i + 1] if i + 1 < len(lv) else 0) + extra[i]
            lose = (up[i] if i else 0) + (down[i] if i + 1 < len(lv) else 0)
            _need(gain == lose, f"{self.meta['id']}: {self.league['key']}: level {i + 1} (divisions {lv[i][0] + 1}..{lv[i][-1] + 1}) gets "
                  f"{gain} clubs at the season end and loses {lose} (promoted / relegated counts, play-offs): it "
                  'would not keep its size')

    def dplay(self):
        """dplay table: None, or (world, league id, upper, first, groups) of a league with 'playoffs': 'ita' (Serie B
        play-off / play-out and the Serie C play-off at the season end; needs 'parallel')."""
        lg = self.league
        if not lg or self.world is None or lg.get('playoffs') != 'ita' or not lg.get('parallel'):
            return None
        par = lg['parallel']
        par = par[0] if isinstance(par, list) else par     # (Serie C; Serie D below it: pgroups)
        lc = self.meta['season'].get('league_cup')        # (its winner: the Coppa Italia Serie C winner's place)
        lf = self.one_file(range(par['upper'], par['first'] + par['count']), 'dplay (Serie B / C play-offs)')
        return (self.world, int(lg['id'], 16), par['upper'], par['first'], par['count'], lf,   # (S7: div_file, one
                int(self.comp(lc)['id'], 16) if lc else 0)                                     # file for the table)

    def lrank(self):
        """lrank table (4.2 S1.3): None, or (world, league file, [(division, codes, uses the head-to-head block)]) of
        a world league whose divisions have a "tiebreak" list."""
        lg = self.league
        if not lg or self.world is None:
            return None
        import lrank
        out = []
        for d, dv in enumerate(self.divisions()):
            if 'tiebreak' not in dv:
                continue
            try:
                codes, h2h = lrank.compile_list(dv['tiebreak'], dv['teams'], f"{self.league['key']} division {d + 1}")
            except ValueError as e:
                _need(False, f"{self.meta['id']}: {e}")
            out.append((d, codes, h2h, dv['teams']))
        by = {}                                 # (S7: one table per league struct, local divisions - div_key)
        for d, *rest in out:
            f, ld = self.div_key(d)
            by.setdefault(f, []).append((ld, *rest))
        return [(self.world, f, e) for f, e in by.items()]

    def gplay(self):
        """gplay table: None, or (world, league file, spec bytes) of a world league with 'ko_playoffs'."""
        lg = self.league
        if not lg or self.world is None or not lg.get('ko_playoffs'):
            return None
        import gplay
        try:
            pos = self.po_resolved()
            gplay.check_s3_levels(self.meta['id'], pos)    # (4.2 S3: levels 6 / 7 only in the Italian pack's b_po / b_pout)
            by, self.ko_external = {}, {}       # (S7: one spec per league struct, local divisions - div_key; the
            for po in pos:                      # destinations in the other struct: {struct: [(spec entry, outcome,
                f, lp, ext = self.po_local(po)  # target div_key)]} for the season-end swap builder)
                by.setdefault(f, []).append(lp)
                for x in ext:
                    self.ko_external.setdefault(f, []).append((len(by[f]) - 1, *x))
            out = [(self.world, f, gplay.compile_spec(ps, len(self.struct_divs(f)), lg.get('names')))
                   for f, ps in by.items()]
        except (ValueError, KeyError, TypeError) as e:
            _need(False, f"{self.meta['id']}: ko_playoffs: {e}")
        return out

    def po_resolved(self):
        """The league's ko_playoffs, club entrants resolved to {'club_team', 'div'} (gplay's spec input)."""
        club = lambda e: ({'club_team': self.where[e['club']][0] | self.where[e['club']][1] << 8,
                           'div': self.division[e['club']]}
                          if isinstance(e, dict) and 'club' in e and e['club'] in self.league_clubs else e)
        return [dict(po, entrants=[club(e) for e in po.get('entrants', [])]) for po in self.league['ko_playoffs']]

    def po_keys(self):
        """[(struct file, index in that struct's spec)] per ko_playoffs entry, in gplay()'s order: the play-off number
        gplay.c counts (pidx: WN_ST 'K' / 'T', GP_ST.ko pi) - 4.2 S7, fmtgame's WINNERS sources."""
        by, out = {}, []
        for po in self.po_resolved():
            f = self.po_local(po)[0]
            out.append((f, by.get(f, 0)))
            by[f] = by.get(f, 0) + 1
        return out

    def cupd(self):
        """Coppa Italia Serie D table (cupd.py): None, or (world, team file, table, rounds, ties, names)."""
        import cupd
        return cupd.pack_table(self)

    def reserve(self):
        """Reserve table (gplay.c rs_season): None, or (world, nd = the reserve's division, the lowest level's first
        division, [(global, base division)] every league club, [globals] the pool in its first order: 'first', then
        the rest as clubs.csv lists them)."""
        rs = self.league.get('reserve') if self.league else None
        if not rs or self.world is None or rs.get('off_file'):
            return None
        divs = self.divisions()
        par = self.league.get('parallel')
        pars = {q['first']: q['count'] for q in (par if isinstance(par, list) else [par] if par else [])}
        low, d = 0, 0
        while d < len(divs):
            low, d = d, d + pars.get(d, 1)
        glob = {}
        for k in self.league_clubs:
            fl, i = self.where[k]
            glob[k] = globnum.glob(self, fl, i)
        order = list(rs.get('first') or []) + [k for k in self.reserve_clubs if k not in (rs.get('first') or [])]
        return (self.world, len(divs), low, [(glob[k], self.division[k]) for k in self.league_clubs],
                [glob[k] for k in order])

    def promedio(self):
        """gplay.c promedio's history (Argentina, ko_playoffs kind 'promedio'): None, or [(global, points y-2, matches
        y-2, points y-1, matches y-1)] from league 'promedio_history': [[club key, p, m, p, m], ...] (0 / 0 = not in
        the top flight that season: promoted clubs count only their own seasons)."""
        h = self.league.get('promedio_history') if self.league else None
        if not h or self.world is None:
            return None
        out = []
        for e in h:
            _need(isinstance(e, list) and len(e) == 5 and e[0] in self.league_clubs and all(isinstance(x, int) and
                  0 <= x < (65536 if i % 2 == 0 else 256) for i, x in enumerate(e[1:])),
                  f"{self.meta['id']}: promedio_history: [club key, points, matches, points, matches] ({e})")
            fl, i = self.where[e[0]]
            out.append((globnum.glob(self, fl, i), *e[1:]))
        return out

    def _shape_check(self, roles, nd):
        """A shaped pack's checks (S7, n7-p4.md §1-§2): the league's own file is a role; every division in exactly one
        role; every club on a role's rows, or in the off-file pool ('pool', with an 'off_file' reserve: MC 11/11, S7's
        stand-ins as in 4.1, RI's identity swaps on the lowest level's file); sreg.shape_of's order / size checks."""
        import sreg
        w = f"{self.meta['id']}: a league over {len(roles)} team files"
        _need(self.league['clubs'] in roles, f"{w}: the league's own file '{self.league['clubs']}' has no 'divisions'")
        got = sorted(d for r in roles for d in self.meta['files'][r]['divisions'])
        _need(got == list(range(nd)), f"{w}: the roles' 'divisions' must hold each division 0..{nd - 1} once ({got})")
        rs = self.league.get('reserve')
        offok = ('pool',) if rs and rs.get('off_file') else ()
        off = [k for k, c in self.clubs.items() if c['file'] not in roles + list(offok)]
        _need(not off, f"{w}: clubs off the team files ({off[:3]}): only the off-file reserve's ('pool')")
        try:
            sreg.shape_of(self)
        except AssertionError as e:
            raise PackError(f'{w}: {e}') from None

    def team_file_items(self):
        """files without the off-file pool (a pseudo file: no TEAM file, no country entry, no global numbers)."""
        return [(k, v) for k, v in self.files.items() if k != getattr(self, 'pool_key', None)]

    def _nrec(self, fl):
        """Records of team file fl in this pack (its clubs of every file key with that number)."""
        return sum(1 for k, c in self.clubs.items() if self.files.get(c['file'], (None,))[0] == fl)

    def off_pool(self):
        """Off-file pools (gplay.c ri_season, ripool.table_bytes): None, or (world, team file, pools) with pools
        ('league', low = the lowest level's first division, [(global, base division, D area)] the league's slots in
        file order, [D area] of the pool records, [pool index] the first order: 'first', then clubs.csv's order) or
        ('state', key = the state's first club's team word, relegated, [(ordinal, global, strength)] its own clubs of
        the states' file, [strength] of its pool records in its first order, [pool index] its first order). D area:
        the last letter of clubs.csv 'area' (A.. = the group of that region in the lowest level), 0xFF = none;
        strength: 1..255, the 16 players' prices against the strongest club of the state and its pool."""
        if not getattr(self, 'pool_key', None) or self.world is None:
            return None
        rs = self.league.get('reserve') if self.league else None
        if rs and rs.get('off_file'):
            divs = self.divisions()
            par = self.league.get('parallel')
            pars = {q['first']: q['count'] for q in (par if isinstance(par, list) else [par] if par else [])}
            low, d = 0, 0
            while d < len(divs):
                low, d = d, d + pars.get(d, 1)
            letters = 'ABCDEFGHIJ'
            darea = lambda k: letters.index(self.clubs[k]['area'].split('/')[-1][0]) if self.clubs[k].get('area') else 0xFF
            fl, base = self.files[self.league['clubs']]
            sp = globnum.split_file(self)   # (S7, MC 11/11 model (i): a league over two files keeps RI on file B only -
            if sp:                          #  its slots = file B's rows (the lowest level's groups), their globals
                fl, base = sp[0], globnum.base(self, sp[0])     # globnum's two runs; ripool's IDA two-run headers)
            slots = sorted((k for k in self.league_clubs if self.where[k][0] == fl), key=lambda k: self.where[k][1])
            gk = lambda k: globnum.glob(self, fl, self.where[k][1])
            _need(not sp or slots and all(self.division[k] >= low for k in slots),
                  f"{self.meta['id']}: RI on file {fl}: its rows must be the lowest level's")
            first = list(rs.get('first') or [])
            order = first + [k for k in self.pool_clubs if k not in first]
            pt = self.parallel()                # (4.0.5: each identity's areas per level of groups, ripool's IDA_TAB:
            npar = sum(1 for _, sz in pt[1] if len(sz) > 1) if pt else 0   # a slot's groups follow its identity)
            pa = {g: list(a) if isinstance(a, list) else [a] * npar for g, _, a in pt[2]} if pt else {}
            ar = lambda a: [area_byte(x) for x in a.split('/')] if '/' in a else [area_byte(a) if a else 0xFF] * npar
            ida = [pa.get(gk(k), [0xFF] * npar) for k in slots] + \
                  [ar(self.clubs[k].get('area') or '') for k in self.pool_clubs]
            return (self.world, fl, [('league', low, [(gk(k), self.division[k], darea(k)) for k in slots],
                                      [darea(k) for k in self.pool_clubs], [self.pool_clubs.index(k) for k in order],
                                      ida if npar else [])],
                    base, [], self._nrec(fl), len(self.pool_clubs))
        if not hasattr(self, '_tf'):
            self._tf = self.team_files()
        recs = dict(self._tf)
        price = lambda r: sum(r[76 + j * 38 + 32] for j in range(16))
        base = next(b for f, b in self.files.values() if f == self.pool_file)
        pools = []
        for c in self.comps:
            if c['type'] != 'state' or not (c.get('reserve') or {}).get('off_file'):
                continue
            f0, o0 = self.where[c['clubs'][0]]
            own = [k for k in c['clubs'] if self.where[k][0] == self.pool_file]
            order = list(c['reserve']['pool'])
            rp = lambda k: self.pool_data[2 + 684 * self.pool_clubs.index(k):][:684]
            raw = [price(recs[self.pool_file][2 + 684 * self.where[k][1]:][:684]) for k in own] + [price(rp(k)) for k in order]
            top = max(raw) or 1
            sc = [max(1, min(255, x * 255 // top)) for x in raw]
            pools.append(('state', f0 | o0 << 8, c['relegated'],
                          [(self.where[k][1], base + self.where[k][1], s) for k, s in zip(own, sc)],
                          sc[len(own):], [self.pool_clubs.index(k) for k in order],
                          [self.where[k][0] | self.where[k][1] << 8 for k in c['clubs']]))
        spares = [self.where[k][1] for k in self.meta.get('state_spares') or []]
        return (self.world, self.pool_file, pools, base, spares, self._nrec(self.pool_file), len(self.pool_clubs)) if pools else None

    def parallel(self):
        """pgroups table: None, or (world, [(first division, [sizes])] top-down over the chain, [(global number, base
        division, area)]) for every league club (any of them may reach a level). Area: clubs.csv 'area' (A, B, ...),
        else the club's own group, else 0xFF (the middle group of the level it goes to)."""
        par = self.league.get('parallel') if self.league else None
        if not par or self.world is None:
            return None
        pars = {q['first']: q['count'] for q in (par if isinstance(par, list) else [par])}
        divs = self.divisions()
        levels, own, d = [], {}, 0
        while d < len(divs):
            n = pars.get(d, 1)
            levels.append((d, [divs[d + g]['teams'] for g in range(n)]))
            for g in range(n):
                own[d + g] = g if n > 1 else 0xFF
            d += n
        out = []
        for k in self.league_clubs:
            c = self.clubs[k]
            fl, i = self.where[k]
            d = self.division[k]
            a = c.get('area') or ''
            out.append((globnum.glob(self, fl, i), d, [area_byte(x) for x in a.split('/')] if '/' in a else
                        area_byte(a) if a else own.get(d, 0xFF)))      # (a reserve club: division nd)
        return self.world, levels, out

    def divisions(self):
        """League divisions: pack.json 'divisions' [{teams, promoted, relegated, names}], or one division (its
        "tiebreak" list, 4.2 H2: on the league itself)."""
        lg = self.league
        if lg is None:
            return []
        if 'divisions' in lg:
            return lg['divisions']
        one = {'teams': len(self.league_clubs), 'promoted': 0, 'relegated': lg['relegated'], 'names': lg['names']}
        return [dict(one, tiebreak=lg['tiebreak']) if 'tiebreak' in lg else one]

    def state(self, c):
        """A 'state' competition (statespec.py): the compiled contest + its clubs' (file, ordinal)."""
        import statespec
        clubs = c.get('clubs') or []
        _need(clubs and all(k in self.clubs for k in clubs) and len(set(clubs)) == len(clubs),
              f"{c['key']}: clubs = distinct club keys of the pack")
        _need(self.world is not None or self.kind == 'career', f"{c['key']}: state championships in career packs")
        out = statespec.compile_state(c, len(clubs))
        out['clubs'] = [self.where[k] for k in clubs]
        out['members'] = [self.where[k][1] for k in clubs if self.clubs[k]['file'] == self.league['clubs']]
        return out

    def comp(self, key):
        return next(c for c in self.comps if c['key'] == key)

    def bracket(self, comp, rounds=None):
        """{'clubs': contest order (round 1 ties, then byes), 'draws': [perm per round], 'byes': n} from ties.csv."""
        key = comp['key']
        rows = self.ties.get(key)
        _need(rows, f'ties.csv: no ties for {key}')
        nr = max(int(r['round']) for r in rows)
        want = len(comp['rounds']) if rounds is None else rounds
        _need(nr == want, f"{key}: {nr} rounds in ties.csv, {want} in pack.json")
        by = {r: [x for x in rows if int(x['round']) == r] for r in range(1, nr + 1)}
        byes = [x['home'] for x in by[1] if not x['away']]
        _need(all(not x['away'] for x in by[1][len(by[1]) - len(byes):]), f'{key}: byes must follow the round 1 ties')
        _need(all(x['away'] for r in range(2, nr + 1) for x in by[r]), f'{key}: byes only in round 1')
        clubs = [x[s] for x in by[1] if x['away'] for s in ('home', 'away')] + byes
        _need(len(set(clubs)) == len(clubs), f'{key}: a club plays twice in round 1')
        _need(len(clubs) <= 64, f'{key}: {len(clubs)} clubs, at most 64 (a cup buffer: team words +24Dh, round list +2CDh)')
        draws, prev = [], None
        for r in range(1, nr + 1):
            ties = [x for x in by[r] if x['away']]
            if prev is None:
                draws.append(list(range(2 * len(ties))))
            else:
                perm = []
                for t in ties:
                    for s in ('home', 'away'):
                        _need(t[s] in prev, f"{key} round {r}: {t[s]} did not win round {r - 1}")
                        perm.append(prev.index(t[s]))
                _need(sorted(perm) == list(range(len(prev))), f'{key} round {r}: not every winner plays')
                draws.append(perm)
            for t in ties:
                _need(not t['winner'] or t['winner'] in (t['home'], t['away']),
                      f"{key} round {r}: winner {t['winner']} did not play {t['home']}-{t['away']}")
                _need(bool(t['winner']) == (r < nr), f'{key} round {r}: winner needed in every round but the final')
            prev = [t['winner'] for t in ties] + (byes if r == 1 else [])
        _need(len(draws[-1]) == 2, f'{key}: the last round must be the final (2 clubs)')
        return {'clubs': clubs, 'draws': draws, 'byes': len(byes)}

    # --- division -> team file (S7 glue §1, MC 11/11) ------------------------------------------------------------
    def league_roles(self):
        """The league's 'files' keys: those with 'divisions' (a league over two team files, S7), else [its own file]."""
        fs = self.meta['files']
        roles = [k for k, v in fs.items() if 'divisions' in v]
        return roles or [self.league['clubs']]

    def league_files(self):
        """The league's team file numbers (league_roles' order): file A first."""
        return [self.files[k][0] for k in self.league_roles()]

    def div_file(self, d):
        """(file, base) holding division d's clubs: the 'files' entry whose 'divisions' holds d; with no 'divisions'
        anywhere (dormant) the league file for every d. base = globnum.base (a split file: its run 1). Refused: d
        in no role, or in two."""
        _need(self.league and 0 <= d < len(self.divisions()),
              f"{self.meta['id']}: div_file({d}): not a division of the league")
        fs = self.meta['files']
        roles = [k for k, v in fs.items() if 'divisions' in v]
        hits = [k for k in roles if d in fs[k]['divisions']] if roles else [self.league['clubs']]
        _need(len(hits) == 1, f"{self.meta['id']}: division {d + 1} in {len(hits)} team files' 'divisions' {hits}")
        f = self.files[hits[0]][0]
        return f, globnum.base(self, f)

    def div_key(self, d):
        """(struct file, local division) of division d: the league struct whose tables (lrank, ko spec, split) hold it
        (MC 11/11, S7 option (a): one struct per team file, its divisions numbered from 0 in its 'divisions' order).
        Dormant: (league file, d). The one place of that policy."""
        f, _ = self.div_file(d)
        roles = [v for v in self.meta['files'].values() if 'divisions' in v]
        if not roles:
            return f, d
        dv = next(sorted(v['divisions']) for v in roles if d in v['divisions'])
        return f, dv.index(d)

    def struct_divs(self, f):
        """The league's divisions of struct f (div_key's), global indices in local order."""
        return [d for d in range(len(self.divisions())) if self.div_key(d)[0] == f]

    def po_local(self, po):
        """(struct file, po with local division indices, [(outcome, (struct file, local division))]) of a ko_playoffs
        entry (club entrants already resolved to {'club_team', 'div'}). The ENTRANTS decide the struct (MC 11/11): an
        entry whose entrants span two structs is refused (_need, with its key). A destination (winner_div / loser_div)
        in the other struct is compiled as gplay.EXTERNAL and listed (outcome 'winner' / 'loser', its div_key): the
        season-end swap builder moves that club (gplay.c's side of the marker: MC's S7 glue §3.5)."""
        import gplay
        nd = len(self.divisions())
        isdiv = lambda d: isinstance(d, int) and not isinstance(d, bool) and 0 <= d < nd
        ds, out = [], dict(po)
        kind = gplay.KINDS.get(po.get('kind'))

        def loc(d):
            ds.append(d)
            return self.div_key(d)[1] if isdiv(d) else d
        ents = []
        for e in po.get('entrants', []):
            if isinstance(e, list) and len(e) == 2:
                ents.append([loc(e[0]), e[1]])
            elif isinstance(e, dict) and 'cup_place' in e:
                c = e['cup_place']
                d, g = c.get('div'), c.get('groups')
                if isinstance(d, int) and isinstance(g, int):
                    for x in range(d, d + g):
                        loc(x)
                ents.append(dict(e, cup_place=dict(c, div=self.div_key(d)[1] if isdiv(d) else d)))
            elif isinstance(e, dict) and not ({'loser_of_previous', 'league_cup_winner'} & set(e)):
                d = loc(e.get('div', 0))                    # (gplay.compile_spec: a missing 'div' = 0)
                ents.append(dict(e, div=d) if 'div' in e else e)
            else:
                ents.append(e)
        out['entrants'] = ents
        fs = sorted({self.div_key(d)[0] for d in ds if isdiv(d)})
        if not fs:
            fs = [self.div_key(0)[0]]
        _need(len(fs) == 1, f"{self.meta['id']}: ko_playoffs {po.get('key', '?')}: entrants of divisions "
              f"{sorted({d + 1 for d in ds if isinstance(d, int)})} over league structs {fs} (S7: one struct per entry)")
        ext = []
        if any('divisions' in v for v in self.meta['files'].values()) and fs[0] != self.div_key(0)[0]:
            # (S7, MC 11/11: a struct after the league's first - file 144 - has no division 0 of the league: an absent
            # destination (compile_spec: 0) would read as its own first division. Dormant / struct A: unchanged.)
            own = sorted({d for d in ds if isdiv(d)})
            if kind == 3 and 'winner_div' not in po and len(own) == 1:
                out['winner_div'] = self.div_key(own[0])[1]     # (placement: no move - gplay.c ok = 0 for kind 3;
            #                                                     the entrants' own division, explicit)
            need = [] if kind != 1 else ['winner_div'] + (['loser_div'] if isdiv(po.get('winner_div'))
                                                          and po['winner_div'] in own else [])
            need += ['loser_div'] if kind == 4 else []
            miss = [x for x in need if x not in po]
            _need(not miss, f"{self.meta['id']}: ko_playoffs {po.get('key', '?')}: {miss} absent in the league struct "
                  f"of file {fs[0]} (S7: the default 0 would be that struct's own first division; give it)")
        for fld, outcome, kinds in (('winner_div', 'winner', (1,)), ('loser_div', 'loser', (1, 4, 7))):
            v = po.get(fld)
            if kind in kinds and isdiv(v):
                tf, tl = self.div_key(v)
                if tf == fs[0]:
                    out[fld] = tl
                else:                                   # (only the destination crosses: the season-end swap's)
                    out[fld] = gplay.EXTERNAL
                    ext.append((outcome, (tf, tl)))
        return fs[0], out, ext

    def one_file(self, divs, what):
        """The one team file of divisions divs (a table read from one file), else refused with the key."""
        fl = sorted({self.div_file(d)[0] for d in divs})
        _need(len(fl) == 1, f"{self.meta['id']}: {what}: divisions {[d + 1 for d in divs]} over team files {fl} "
              '(a table read from one team file: not split silently)')
        return fl[0]

    # --- S7 struct B: one league struct per team file (MC 11/11 §3 (a); Shaved 12/11, handoff shaved-s7ctry) --------
    def levels(self):
        """The league's levels top-down: [[global divisions]] (a level of parallel groups = one entry)."""
        par = self.league.get('parallel') if self.league else None
        pars = {q['first']: q['count'] for q in (par if isinstance(par, list) else [par] if par else [])}
        out, d = [], 0
        while d < len(self.divisions()):
            n = pars.get(d, 1)
            out.append(list(range(d, d + n)))
            d += n
        return out

    def struct_divisions(self, f):
        """The division records of league struct f (div_key's local order). Dormant: pk.divisions() unchanged.
        Shaped (B1): a struct never moves a club across the boundary itself - its last level's 'relegated' = 0 when a
        lower level lives in another struct, its first level's 'promoted' = 0 when a higher one does (the crossing =
        the season-end file <-> file swaps, MC). A level split over two structs is refused."""
        divs = self.divisions()
        if not getattr(self, 'shaped', False):
            return divs
        lv = self.levels()
        own = [x for x in lv if self.div_key(x[0])[0] == f]
        for x in lv:
            _need(len({self.div_key(d)[0] for d in x}) == 1,
                  f"{self.meta['id']}: level of divisions {[d + 1 for d in x]} over two league structs")
        _need(own and [d for x in own for d in x] == self.struct_divs(f),
              f"{self.meta['id']}: struct {f}: its divisions are not whole consecutive levels")
        first, last = lv.index(own[0]), lv.index(own[-1])
        out = []
        for d in self.struct_divs(f):
            dv = dict(divs[d])
            if last < len(lv) - 1 and d in own[-1]:
                dv['relegated'] = 0
            if first > 0 and d in own[0]:
                dv['promoted'] = 0
            out.append(dv)
        return out

    def s7_direct(self):
        """S7 (Shaved 13/11, s7-swap-plan.md piece 1): the direct crossings B1 zeroed - [(struct file, local division,
        1 up / 0 down, count)] for the swap builder (gplay.c S7_DIR); [] for an unshaped pack."""
        if not getattr(self, 'shaped', False):
            return []
        divs, out = self.divisions(), []
        for f in sorted({self.div_key(d)[0] for d in range(len(divs))}, key=lambda f: min(self.struct_divs(f))):
            for loc, (d, dv) in enumerate(zip(self.struct_divs(f), self.struct_divisions(f))):
                for up, k in ((1, 'promoted'), (0, 'relegated')):
                    n = int(divs[d].get(k) or 0)
                    if n and not dv.get(k):
                        out.append((f, loc, up, n))
        return out

    # --- TEAM files --------------------------------------------------------------------------------------------------
    def team_files(self):
        out = {}
        self.xtra = {}                                  # file number -> XTRA bytes (explicit squads with "extra")
        for sq in self.meta['squads']:
            builder = {'calibrate': self._calibrate, 'game': self._game, 'explicit': self._explicit,
                       'records': self._records}[sq['method']]
            out.update(builder(sq))
        self._hist_tactics(out)
        fixed = 0
        for k in out:
            out[k], n = _shirt_numbers(out[k])
            fixed += n
        if fixed:
            self.log(f'{fixed} shirt numbers outside 1..99 renumbered (shirtnum draws 1..99)')
        self._keepers(out)
        if self.meta.get('numbers') == 'place':
            moved = 0
            for k in out:
                out[k], n = _place_numbers(out[k])
                moved += n
            self.log(f'shirt numbers by place (1..11 starters, 12..16 bench): {moved} changed')
        for f, i in getattr(self, 'unused', ()):         # step 2.5 (Davide 2026-11-05): a nation that does not exist in
            r = bytearray(out[f])                         # the era is hidden from the friendly / DIY lists - their
            r[2 + TEAM_SIZE * i + TF_LEAGUE] = UNUSED_LEAGUE   # filter (ChooseTeamsFriendlyInitFinish) lists the file's
            out[f] = bytes(r)                             # teams of league 0 only; the career skips them (nat_table)
        if getattr(self, 'unused', ()):
            self.log(f'{len(self.unused)} unused nations: league {UNUSED_LEAGUE} (hidden from the team lists)')
        if getattr(self, 'shaped', False):              # S7 struct B (B5): a record's league byte = its LOCAL division
            nd = len(self.divisions())                  # in its file's struct (cseg_3283C keeps the records whose byte
            for k in self.league_clubs:                 # == the division; a count != the struct's size = int 3 freeze)
                d = self.division[k]
                if d < nd:
                    f, i = self.where[k]
                    _need(f in out, f"{self.meta['id']}: {k}: team file {f} not built")
                    r = bytearray(out[f])
                    r[2 + TEAM_SIZE * i + TF_LEAGUE] = self.div_key(d)[1]
                    out[f] = bytes(r)
            for f in self.league_files():
                n = (len(out[f]) - 2) // TEAM_SIZE
                got = [sum(1 for i in range(n) if out[f][2 + TEAM_SIZE * i + TF_LEAGUE] == ld)
                       for ld in range(len(self.struct_divs(f)))]
                want = [dv['teams'] for dv in self.struct_divisions(f)]
                _need(got == want and sum(want) == n, f"{self.meta['id']}: struct {f}: league-byte counts {got} "
                      f"!= its division sizes {want} ({n} records; B5: cseg_3283C's int 3)")
        self.pool_data = out.pop(self.files['pool'][0], None) if getattr(self, 'pool_key', None) else None
        self.pool_xtra = self.xtra.pop(self.files['pool'][0], None) if getattr(self, 'pool_key', None) else None
        return out                                      # (the off-file pool: rs_files)

    def _keepers(self, out):
        """(4.3 KEEPERS, MC 22/11 + Davide 23/11 1c) GKSK=1 builds: a pack's keepers are ALL unrated (every value 0, as
        the original game's: zeroed here, whatever the builder copied or stepped) unless pack.json says "keepers":
        "rated" - then every keeper must be rated (all or none: rated and price-based keepers never mix)."""
        import gkskill
        if not gkskill.data_unrated():
            return
        rated = self.meta.get('keepers')
        _need(rated in (None, 'rated'), f"{self.meta['id']}: \"keepers\" is \"rated\" or absent")
        zeroed = bad = 0
        for f in out:
            r = bytearray(out[f])
            for i in range((len(r) - 2) // TEAM_SIZE):
                for j in range(16):
                    p = 2 + TEAM_SIZE * i + 76 + 38 * j
                    q = r[p:p + 38]
                    if not gkskill.is_keeper(q):
                        continue
                    if rated:
                        bad += not gkskill.rated(q)
                    elif gkskill.unrate(q):
                        r[p:p + 38] = q
                        zeroed += 1
            out[f] = bytes(r)
        _need(not bad, f"{self.meta['id']}: \"keepers\": \"rated\" but {bad} keepers unrated (all or none, MC 22/11)")
        if zeroed:
            self.log(f'{zeroed} keepers unrated (4.3 KEEPERS: their values 0, as the original game\'s)')

    def _empty_record(self, key, template):
        c = self.clubs[key]
        r = bytearray(template)
        f, i = self.where[key]
        r[0], r[1] = f, i
        struct.pack_into('>H', r, 2, globnum.glob(self, f, i))
        r[25] = self.division.get(key, 0)              # division (0 = top)
        r[5:22] = c['name'].encode('latin1').ljust(17, b'\0')[:17]
        r[36:59] = _sn(c['coach']).encode('latin1').ljust(23, b'\0')[:23] if c['coach'] else bytes(23)
        return r

    def _pools(self, key):
        pools = {c: [] for c in ROLES}
        for who, role in self.players[key]:
            pools[role].append(who)
        return pools

    def _calibrate(self, sq):
        """Clubs on a template record of a source TEAM file (slots, roles, kit); players found in that file by name keep
        their record (only for the files in reuse_ratings), the others get the template slot's skills moved towards
        the club's target strength (average price byte). ratings_from [{source, clubs}]: the players of those clubs
        found by name in another team file (or a CUSTOMS.EDT) keep that record instead."""
        import c1c2

        def players_of(path):
            known = {}
            for r in _records(open(os.path.join(ROOT, path), 'rb').read()):
                for j in range(16):
                    p = r[76 + j * 38:76 + (j + 1) * 38]
                    known.setdefault(p[3:26].split(b'\0')[0].decode('latin1'), p)
            return known
        src = _records(open(os.path.join(ROOT, sq['source']), 'rb').read())
        known = players_of(sq['source'])
        extra = {}
        for rf in sq.get('ratings_from', []):
            other = {_bare(n): q for n, q in players_of(rf['source']).items()}
            for key in rf['clubs']:
                _need(key in self.clubs, f'ratings_from: unknown club {key}')
                extra[key] = other
        rng = random.Random(sq['seed'])
        used, fillers = set(), []
        recs = {f: [] for f in sq['files']}
        for key, c in self.clubs.items():
            if c['file'] not in sq['files']:
                continue
            t = src[int(c['template'])]
            r = self._empty_record(key, t)
            if c['kit']:
                r[26:36] = src[int(c['kit'])][26:36]
            for col, at in (('kit1', 26), ('kit2', 31)):         # optional explicit colours (as for 'explicit')
                if c.get(col):
                    r[at:at + 5] = bytes(_nums(c, col, 5, 0, 255, f'clubs.csv: {key}'))
            avg = sum(t[76 + j * 38 + 32] for j in range(16)) / 16
            step = max(-3, min(3, round((int(c['target']) - avg) / 2)))
            pools = self._pools(key)
            nat = {row['name']: row.get('nat') for row in self.prows[key]}     # optional players.csv column
            for j in range(16):
                p = 76 + j * 38
                cls = c1c2.CLASS[t[p + 26] >> 5]
                role = next((x for x in BORROW[cls] if pools[x]), None)
                who = pools[role].pop(0) if role else '?'
                if who == '?':
                    while True:
                        who = f"{rng.choice(sq['filler_first'])} {rng.choice(sq['filler_last'])}"
                        if _sn(who) not in known and who not in used:
                            break
                    fillers.append((c['name'], who))
                used.add(who)
                sname = _sn(who)
                mine = extra.get(key, {}).get(_bare(sname))
                if mine or (sname in known and c['file'] in sq['reuse_ratings']):
                    q = bytearray(mine or known[sname])
                    q[3:26] = sname.encode('latin1').ljust(23, b'\0')[:23]
                    q[2] = t[p + 2]
                    q[26] = (q[26] & 0x1f) | (t[p + 26] & 0xe0)
                    r[p:p + 38] = q
                else:
                    r[p] = int(nat[who]) if nat.get(who) else sq['nationality']
                    r[p + 3:p + 26] = sname.encode('latin1').ljust(23, b'\0')[:23]
                    c1c2.level_player(r, p, step)
                    self.slot_rated.setdefault(key, set()).add(j)     # (the template slot's skills: _hist_rebalance)
            recs[c['file']].append(bytes(r))
        self.log(f"{'+'.join(sq['files'])}: {sum(map(len, recs.values()))} clubs, invented names {fillers}")
        return {self.files[f][0]: struct.pack('>H', len(v)) + b''.join(v) for f, v in recs.items()}

    def _hist_tactics(self, out):
        """4.3 historic-pack tactics (row 27; MC 27/11): packs/<id>/tactics.csv (club, formation, xi, source) sets a club's
        tactic (record byte 24, tactic_of_hist) and its lineup (bytes 60..75: the XI on the tactic's slots, auto_lineup pool)
        - nothing else of the record. xi = 11 names (';'), or 'apps' (players.csv apps: the keeper + the 10 outfield players
        with most league appearances, of the 16 the game holds), or 'order' (the same over players.csv's order, when the
        pack's source lists the players by appearances: DDR 1988-89, weltfussball 'Einsaetze'). ONE dated source per row; a club with no row keeps today's tactic + lineup (listed)."""
        self.hist_xi = []               # (MC 30/11) the sourced real XIs this build wrote: hist_xi() -> histxi.tsv -> lineupcheck
        f_ = os.path.join(self.path, 'tactics.csv')
        if not os.path.exists(f_):
            return
        rows = {}
        for row in _csv(f_):
            w = f"tactics.csv: {row['club']}"
            _need(row['club'] in self.clubs and row['club'] not in rows, f'{w}: unknown or duplicate club')
            _need((row.get('source') or '').strip() and re.search(r'\b1[89]\d\d\b', row['source']), f'{w}: a dated source')
            rows[row['club']] = row
        kept, done, covered, uncovered, swaps, best = [], [], [], [], [], []
        for key in self.clubs:
            if key not in rows:
                kept.append(key)
                continue
            row, w = rows[key], f'tactics.csv: {key}'
            f, i = self.where[key]
            _need(f in out, f'{w}: team file {f} not built')
            b = bytearray(out[f])
            at = 2 + TEAM_SIZE * i
            r = b[at:at + TEAM_SIZE]
            if (row.get('formation') or '').strip():
                t = tactic_of_hist(row['formation'])
                _need(t is not None, f"{w}: formation {row['formation']!r}: no SWOS tactic")
                r[24] = t
            names = [bytes(r[76 + 38 * j + 3:76 + 38 * j + 26]).split(b'\0')[0].decode('latin1') for j in range(16)]
            pos = [r[76 + 38 * j + 26] >> 5 for j in range(16)]
            xi = (row.get('xi') or '').strip()
            if xi in ('apps', 'order'):         # (of the 16 the game holds: a squad over 16 keeps its template's roles)
                held = {_bare(n) for n in names}
                pr = [p for p in self.prows[key] if _bare(_sn(p['name'])) in held]
                if xi == 'apps':
                    pr.sort(key=lambda p: -int(p.get('apps') or 0))
                gk = [p for p in pr if p['role'] == 'G'][:1]
                out_ = [p for p in pr if p['role'] != 'G']
                sel = self._hist_cover(names, pos, r[24], out_, w)
                if sel != out_[:10]:
                    covered.append(key)
                pr = gk + sel
                _need(xi == 'order' or all(p.get('apps') for p in pr), f'{w}: xi apps: an XI player without players.csv apps')
                xi = [p['name'] for p in pr]
            elif xi:
                xi = [x.strip() for x in xi.split(';')]
            if xi:
                _need(len(xi) == 11, f'{w}: xi of {len(xi)} names')
                idx = []
                for x in xi:
                    j = next((j for j in range(16) if _bare(names[j]) == _bare(_sn(x)) and j not in idx), None)
                    _need(j is not None, f'{w}: XI player {x!r} not in the squad')
                    idx.append(j)
                _need(sum(1 for j in idx if pos[j] == 0) == 1, f'{w}: the XI holds {sum(1 for j in idx if pos[j] == 0)} keepers')
                miss = self._hist_missing(pos, r[24], idx)
                if miss:
                    uncovered.append(f'{key} {miss}')
                swaps.extend(f'{key}: {x}' for x in self._hist_rebalance(r, key, list(r[60:71]), idx, pos, names))
                r[60:76] = bytes(auto_lineup(pos, r[24], pool=idx))
                self.hist_xi.append(dict(file=f, club=bytes(r[5:22]).split(b'\0')[0].decode('latin1'), source=row['source'].strip(),
                                         xi=';'.join(names[j] for j in idx), kind=(row.get('xi') or '').strip()
                                         if (row.get('xi') or '').strip() in ('apps', 'order') else 'names'))
            else:
                # (MC 30/11: a formation with no sourced XI is not a real XI: the squad's best line-up for that tactic,
                #  as every generated record - lineupcheck checks it against all 16; was: today's XI on the new slots)
                r[60:76] = bytes(auto_lineup(pos, r[24]))
                best.append(key)
            b[at:at + TEAM_SIZE] = r
            out[f] = bytes(b)
            done.append(f"{key} {TACTICS[r[24]] if r[24] < len(TACTICS) else r[24]}")
        self.log(f"historic tactics (tactics.csv): {len(done)} clubs ({', '.join(done)}); today's tactic kept, no source: "
                 f"{', '.join(kept) or 'none'}; role cover fired (apps / order XI): {', '.join(covered) or 'none'}; "
                 f"explicit XI not covering its tactic's roles: {', '.join(uncovered) or 'none'}; rebalanced: "
                 f"{len([x for x in swaps if '<->' in x])} skill swaps ({'; '.join(swaps) or 'none'}); formation only, no sourced XI "
                 f"(the squad's best line-up for it): {', '.join(best) or 'none'}")
        self.hist_log = dict(covered=covered, uncovered=uncovered, swaps=swaps)

    @staticmethod
    def _hist_need(tactic):
        """{class: count} of the tactic's 10 outfield slots (1 defender / 2 midfielder / 3 attacker, _POS_CLASS)"""
        need = {}
        for x in slots_of(tactic)[1:]:
            need[_POS_CLASS[x]] = need.get(_POS_CLASS[x], 0) + 1
        return need

    def _hist_missing(self, pos, tactic, idx):
        have = {}
        for j in idx:
            have[_POS_CLASS[pos[j]]] = have.get(_POS_CLASS[pos[j]], 0) + 1
        return {'DMA'[c - 1]: n - have.get(c, 0) for c, n in self._hist_need(tactic).items() if have.get(c, 0) < n}

    def _hist_cover(self, names, pos, tactic, ranked, w):
        """MC 27/11 (b, point 13): the 10 outfield players of an apps / order XI cover the tactic's roles (its defender /
        midfielder / attacker counts, the record's position classes). ranked = the held outfield players, most-capped first;
        while a class is short, its most-capped player outside the XI replaces the XI's lowest-capped player of a class over
        its count (ties: shirt number, then name - ranked's order breaks equal apps the same way)."""
        cls = {}
        for p in ranked:
            j = next(j for j in range(16) if _bare(names[j]) == _bare(_sn(p['name'])))
            cls[p['name']] = _POS_CLASS[pos[j]]
        need = self._hist_need(tactic)
        sel = ranked[:10]
        while True:
            have = {}
            for p in sel:
                have[cls[p['name']]] = have.get(cls[p['name']], 0) + 1
            short = [c for c in sorted(need) if have.get(c, 0) < need[c]]
            if not short:
                return sel
            add = next((p for p in ranked if p not in sel and cls[p['name']] == short[0]), None)
            over = [p for p in sel if have.get(cls[p['name']], 0) > need.get(cls[p['name']], 0)]
            _need(add is not None and over, f'{w}: no held player to cover role {"DMA"[short[0] - 1]}')
            sel = [p for p in sel if p is not over[-1]] + [add]
            sel.sort(key=ranked.index)

    def _hist_rebalance(self, r, key, old, idx, pos, names):
        """MC 27/11: calibrate gave the template's skills by SLOT (its starters strongest); a historic XI starting other
        players moves them, not the history. A player who enters the XI takes the skills + price (bytes 28..32) of a
        player of his position class who leaves it, both rated from the template slot (_calibrate slot_rated: real
        ratings - reuse_ratings / ratings_from - never move); the strongest leaver first. No leaver of his class: the
        strongest outfield leaver's strength by calibrate's level step (+-1..3 on all 8 nibbles + price 2x), the leaver
        the other way. The squad's totals stay the same; the XI's slot-rated strength = the old XI's."""
        rated = self.slot_rated.get(key, set())
        sk = lambda j: sum(((r[76 + 38 * j + i] >> 4) & 7) + (r[76 + 38 * j + i] & 7) for i in range(28, 32))
        leave = [j for j in old if j not in idx and j in rated]
        out = []
        for j in idx:
            if j in old or j not in rated:
                continue
            cand = [d for d in leave if _POS_CLASS[pos[d]] == _POS_CLASS[pos[j]]]
            if cand:
                d = max(cand, key=lambda d: (sk(d), -d))
                if r[76 + 38 * j + 28:76 + 38 * j + 33] != r[76 + 38 * d + 28:76 + 38 * d + 33]:
                    a, b = 76 + 38 * j, 76 + 38 * d     # (always: the XI's slot-rated strength = the old XI's, either way)
                    r[a + 28:a + 33], r[b + 28:b + 33] = r[b + 28:b + 33], r[a + 28:a + 33]
                    out.append(f'{names[j]} <-> {names[d]}')
                leave.remove(d)
                continue
            cand = [d for d in leave if pos[d] != 0 and pos[j] != 0]   # (another outfield role: his own role's skills
            if not cand:                                                #  kept, levelled by calibrate's step towards the
                out.append(f'{names[j]} keeps his skills (no slot-rated leaver)')   # leaver's strength, the leaver
                continue                                                #  the other way: 8 nibbles x step each)
            d = max(cand, key=lambda d: (sk(d), -d))
            step = max(-3, min(3, round((sk(d) - sk(j)) / 8)))
            if step:
                import c1c2
                c1c2.level_player(r, 76 + 38 * j, step)
                c1c2.level_player(r, 76 + 38 * d, -step)
                out.append(f'{names[j]} {step:+d} / {names[d]} {-step:+d} (levelled across roles)')
            leave.remove(d)
        return out

    def _records(self, sq):
        """Whole teams from a SWOS team file (a TEAM.xxx, a SWOS 2020 CUSTOMS.EDT): clubs.csv 'record' = the team's name
        in sq['source'] (first one of that name); players, kit, tactic, lineup as there; clubs.csv name, and coach when
        given, replace that file's; kit1 / kit2 optional as for 'explicit'."""
        path = os.path.join(ROOT, sq['source'])
        _need(os.path.exists(path), f"squads: {sq['source']} not found (SWOS 2020 files go in orig/swos2020/, not in the "
                                    f"repository)")
        by = {}
        for r in _records(open(path, 'rb').read()):
            by.setdefault(r[5:22].split(b'\0')[0].decode('latin1'), r)
        recs = {f: [] for f in sq['files']}
        for key, c in self.clubs.items():
            if c['file'] not in sq['files']:
                continue
            _need(c.get('record') in by, f"clubs.csv: {key}: record {c.get('record')!r} is not a team of {sq['source']}")
            src = by[c['record']]
            r = self._empty_record(key, src)
            if not c['coach']:
                r[36:59] = src[36:59]
            for col, at in (('kit1', 26), ('kit2', 31)):
                if c.get(col):
                    r[at:at + 5] = bytes(_nums(c, col, 5, 0, 255, f'clubs.csv: {key}'))
            recs[c['file']].append(bytes(r))
        self.log(f"{'+'.join(sq['files'])}: {sum(map(len, recs.values()))} teams from {sq['source']}")
        return {self.files[f][0]: struct.pack('>H', len(v)) + b''.join(v) for f, v in recs.items()}

    def round_robin(self, c):
        """A tourney pack's league (3.2): every club of its file plays every other once (games 1) or home and away
        (games 2); clubs, id, names, win_points, games, dates_from (the country whose league calendar it copies)."""
        w = f"{c['key']}:"
        _need(c.get('clubs') in self.files, f"{w} clubs must be a key of files")
        n = self.count.get(c['clubs'], 0)
        _need(3 <= n <= 24, f'{w} 3 to 24 clubs ({n})')
        _need(c.get('games') in (1, 2), f'{w} games 1 (one match per pair) or 2 (home and away)')
        _need(isinstance(c.get('win_points'), int) and 1 <= c['win_points'] <= 9, f'{w} win_points 1..9')
        _need(isinstance(c.get('dates_from', 14), int), f'{w} dates_from: a country number')
        c.setdefault('dates_from', 14)
        _need(re.fullmatch(r'[0-9A-F]{2}', c.get('id', '')) and int(c['id'], 16) >= 0x80
              and int(c['id'], 16) not in RESERVED_IDS | WORLD0_IDS, f'{w} id: a free contest id (hex, 80..FE, see packs/README.md)')
        for lg, nm in c['names'].items():
            _need(len(nm) == 2 and all(x == x.upper() for x in nm) and len(nm[1]) <= 16 and len(nm[0]) <= 30,
                  f'{w} names.{lg}: [long name (<= 30), short name (<= 16)], upper case')
        _need(sum(1 for x in self.files.values() if x[0] == self.files[c['clubs']][0]) == 1, w)
        return n

    def tourney(self, c):
        """A CLASSIC TOURNEYS competition (worldCup layout, historic.py): {'clubs': contest order, 'stages': the 26 bytes
        from header +0Eh, 'draws': [perm], 'coin': replays decided by a coin toss}.
        pack.json: key, type 'tourney', id, clubs (a files key), names, win_points, draw ('fixed' or 'random'), stages:
          {"type": "groups", "teams": 24, "groups": 6}                 round robin, one match per pair
          {"type": "knockout", "teams": 16, "matches": "single"}      MATCHES; the last stage: knockout of 2 (final)
          {"type": "third_place", "matches": "single"}                the semi-final losers (before the final)
          "from": ["1A", "2B", ...] on the stage after a group stage: where each qualifier goes (1A = winner of group
          A); qualifiers otherwise come in the game's order (1st of every group A.., then 2nd ...).
        Order of the clubs: ties.csv round 1 when the tourney starts with a knockout and has ties (the real bracket:
        every round of ties.csv must follow from the winners), else clubs.csv order (groups: A first)."""
        key = c['key']
        w = f'{key}:'
        _need(c.get('clubs') in self.files, f"{w} clubs must be a key of files")
        _need(isinstance(c.get('win_points'), int) and 1 <= c['win_points'] <= 9, f'{w} win_points 1..9')
        _need(c.get('draw', 'fixed') in ('fixed', 'random'), f"{w} draw must be 'fixed' or 'random'")
        _need(re.fullmatch(r'[0-9A-F]{2}', c.get('id', '')) and int(c['id'], 16) >= 0x80
              and int(c['id'], 16) not in RESERVED_IDS | WORLD0_IDS, f'{w} id: a free contest id (hex, 80..FE, see packs/README.md)')
        for lg, nm in c['names'].items():
            _need(len(nm) == 2 and all(x == x.upper() for x in nm) and len(nm[1]) <= 16 and len(nm[0]) <= 30,
                  f'{w} names.{lg}: [long name (<= 30), short name (<= 16)], upper case')
        st = c.get('stages') or []
        _need(2 <= len(st) <= 6, f'{w} 2 to 6 stages (the last one the final)')
        clubs = [k for k, x in self.clubs.items() if x['file'] == c['clubs']]
        _need(len(clubs) <= (40 if os.environ.get('PROTO36') else 32), f'{w} at most 32 teams (CLASSIC TOURNEYS share 32 global numbers)')
        trip, legs, draws, coin, prev = [], [], [], None, None
        nko = sum(1 for x in st if x['type'] == 'knockout')
        ties = st[0]['type'] == 'knockout' and key in self.ties
        if ties:
            br = self.bracket(c, nko)
            _need(not br['byes'], f'{w} no byes in a tourney (every knockout round halves the teams)')
            clubs = br['clubs']
            # the game leaves a round's winners in an order of its own (replays first ...): historic hist_draw sorts
            # them by their place in the contest (flag), so each perm is relative to that order
            rows = sorted(self.ties[key], key=lambda r: int(r['round']))
            sperm, prev = [], None
            for r in range(1, nko + 1):
                tr = [x for x in rows if int(x['round']) == r]
                if prev is not None:
                    order = sorted(prev, key=clubs.index)
                    sperm.append([order.index(x[side]) for x in tr for side in ('home', 'away')])
                prev = [x['winner'] for x in tr]
            _need(sorted(clubs) == sorted(k for k, x in self.clubs.items() if x['file'] == c['clubs']),
                  f"{w} ties.csv round 1 must hold every club of {c['clubs']}")
        lp = bool(c.get('league_phase'))       # UEFA league phase (tools/lp36.py, prototype): 36 in 2 x 18, play-offs, R16
        if lp:
            _need(os.environ.get('PROTO36') and [x.get('teams') for x in st] == [36, 16, 16, 8, 4, 2]
                  and st[0].get('groups') == 2, f'{w} league_phase: stages 36 (2 groups) 16 16 8 4 2 (PROTO36 builds)')
        ko = 0
        for i, x in enumerate(st):
            t = x.get('type')
            n = x.get('teams', 2 if t == 'third_place' else None)
            sw = f'{w} stage {i + 1}:'
            _need(t in ('groups', 'knockout', 'third_place'), f'{sw} type groups, knockout or third_place')
            _need(isinstance(n, int) and n >= 2, f'{sw} teams')
            if i == 0:
                _need(n == len(clubs), f'{sw} {n} teams, {len(clubs)} clubs in {c["clubs"]}')
                _need(t != 'third_place', f'{sw} a tourney cannot start with the third place match')
            elif t == 'third_place':
                _need(prev['type'] == 'knockout' and prev['teams'] == 4 and i == len(st) - 2,
                      f'{sw} third_place comes after the semi-finals (knockout of 4), before the final')
            elif prev['type'] == 'groups':
                _need(n < prev['teams'], f'{sw} fewer teams than the group stage before')
            elif lp and i == 2:
                _need(n == 16 and prev['teams'] == 16, f'{sw} league phase: the round of 16 after the play-offs')
            else:
                last = st[i - 2] if prev['type'] == 'third_place' else prev
                _need(n * 2 == last['teams'], f'{sw} {n} teams: half of the knockout before')
            if t == 'groups':
                g = x.get('groups')
                _need(isinstance(g, int) and g >= 1 and n % g == 0 and n // g >= 2, f'{sw} groups: teams / groups >= 2')
                _need(n // g <= (36 if os.environ.get('PROTO36') else 24), f'{sw} at most 24 teams per group')
                trip += [n, g, n // g]
                legs.append(0)
            else:
                _need(x.get('matches') in MATCHES, f"{sw} matches: one of {', '.join(MATCHES)}")
                _need(t == 'third_place' or n & (n - 1) == 0, f'{sw} a knockout stage needs 2, 4, 8, 16 or 32 teams')
                trip += [n, 0xFF, n] if t == 'third_place' else [n, 0, n]
                legs.append(MATCHES[x['matches']])
                rp = x['matches'] in REPLAY
                _need(coin is None or coin == rp, f'{w} replays (coin toss) and penalties cannot be mixed in one '
                                                 f'tourney: the results screen shows the coin toss for every shoot-out')
                coin = rp
            frm = x.get('from')
            if frm is not None:
                _need(i > 0 and prev['type'] == 'groups', f'{sw} from: only on the stage after a group stage')
                g = prev['groups']
                _need(n % g == 0, f'{sw} from needs the same number of qualifiers from every group')
                labels = [f'{r}{chr(65 + k)}' for r in range(1, n // g + 1) for k in range(g)]
                _need(sorted(frm) == sorted(labels), f"{sw} from must list {' '.join(labels)} once each")
                draws.append((n, [labels.index(q) for q in frm], False))
            elif i == 0:
                draws.append((n, list(range(n)), False))   # keep the order: groups / round 1 ties as listed
            elif prev['type'] != 'groups' and c.get('draw', 'fixed') == 'fixed' and n > 2:
                draws.append((n, list(range(n)), True))    # winners by their place in the contest: tie k = W2k-W2k+1
            if t == 'knockout':
                ko += 1
            prev = dict(x, teams=n)
        _need(st[-1]['type'] == 'knockout' and st[-1]['teams'] == 2, f'{w} the last stage must be the final (knockout of 2)')
        if ties:                                # the real bracket replaces the knockout orders
            sizes = [len(pm) for pm in sperm] + [len(clubs)]
            draws = [d for d in draws if d[0] not in sizes] + [(len(clubs), list(range(len(clubs))), False)]
            draws += [(len(pm), pm, True) for pm in sperm if len(pm) > 2]
        if lp:
            draws = [(36, list(range(36)), False)]  # lp36.lp_draw keeps every later order (the play-offs from lp_gend)
        ns = [d[0] for d in draws]
        _need(len(set(ns)) == len(ns), f'{w} two stages of {ns} teams: the fixed order needs a different team count per '
                                       f'stage (or draw: random)')
        body = bytes([len(st)] + trip + [1])
        _need(len(body) <= 20, w)
        stages = body + bytes(20 - len(body)) + bytes(legs) + bytes(6 - len(legs))
        return {'clubs': clubs, 'stages': stages, 'draws': [(pm, srt) for _, pm, srt in draws], 'coin': bool(coin)}

    def _game(self, sq):
        """Clubs on the record of the same club in the 1996-97 game when there is one (name match >= 0.8 in its country),
        else on a random club of its country; players already in the game (any team file) keep their record, the others
        take the template slot's skills; '?' = a random player of the country."""
        import difflib
        import glob
        import c1c2
        rng = random.Random(sq['seed'])
        known, country_teams = {}, {}
        for f in sorted(glob.glob(os.path.join(ROOT, 'orig', 'DATA', 'TEAM.0[0-9][0-9]'))):
            recs = _records(open(f, 'rb').read())
            country_teams[int(f[-3:])] = recs
            for r in recs:
                for j in range(16):
                    p = r[76 + j * 38:76 + (j + 1) * 38]
                    known.setdefault(p[3:26].split(b'\0')[0].decode('latin1'), p)
        out, own = {}, 0
        for fk in sq['files']:
            recs = []
            for key, c in self.clubs.items():
                if c['file'] != fk:
                    continue
                teams = country_teams.get(COUNTRY[c['country']]) or country_teams[14]
                names = [t[5:22].split(b'\0')[0].decode('latin1') for t in teams]
                ratio = lambda k: difflib.SequenceMatcher(None, _norm(c['name']), _norm(names[k])).ratio()
                best = max(range(len(teams)), key=ratio)
                same = ratio(best) >= 0.8
                own += same
                t = teams[best] if same else rng.choice(teams)
                r = self._empty_record(key, t)
                pools = self._pools(key)
                filler = [p for tt in teams for p in [tt[76 + j * 38:76 + (j + 1) * 38] for j in range(16)]]
                for j in range(16):
                    p0 = 76 + j * 38
                    cls = c1c2.CLASS[t[p0 + 26] >> 5]
                    role = next((x for x in BORROW[cls] if pools[x]), None)
                    who = pools[role].pop(0) if role else '?'
                    if who == '?':
                        q = bytearray(rng.choice(filler))
                    else:
                        pname = _sn(who)
                        if pname in known:
                            q = bytearray(known[pname])
                        else:
                            q = bytearray(t[p0:p0 + 38])
                            q[3:26] = pname.encode('latin1').ljust(23, b'\0')[:23]
                    q[2] = t[p0 + 2]
                    q[26] = (q[26] & 0x1f) | (t[p0 + 26] & 0xe0)
                    r[p0:p0 + 38] = q
                recs.append(bytes(r))
            out[self.files[fk][0]] = struct.pack('>H', len(recs)) + b''.join(recs)
        self.log(f"{'+'.join(sq['files'])}: {sum(self.count[f] for f in sq['files'])} clubs, {own} on their own 1996-97 record")
        return out

    def _explicit(self, sq):
        """Every byte from the pack: clubs.csv tactic, kit1, kit2, lineup; players.csv (16 per club, in record order)
        number, position, nat, skin, the 7 skills and price (see EXPLICIT_*). squads "extra": E (1..14): rows 17..16+E
        of a club go to XTRA.nnn, the players the managed club of a career gets beyond its 16 (xtra.py)."""
        out = {}
        self._tactics = []
        extra = sq.get('extra', 0)
        _need(isinstance(extra, int) and 0 <= extra <= 14, 'squads "extra" must be 0..14')
        for fk in sq['files']:
            recs, blocks = [], {}
            for key, c in self.clubs.items():
                if c['file'] != fk:
                    continue
                r = self._empty_record(key, bytes(TEAM_SIZE))
                where = f'clubs.csv: {key}'
                r[24] = _num(c, 'tactic', 0, 15, where)
                src = (c.get('tactic_src') or '').strip() or self.meta.get('tactic_src') or \
                    ('squad' if 'tactic_src' in c else 'none')   # (no column, no pack key: pre-4.2 data - not counted)
                _need(src in TACTIC_SRCS + ('none',), f'{where}: tactic_src {src!r}: one of {", ".join(TACTIC_SRCS)}')
                self._tactics.append((r[24], src))
                for col, at in (('kit1', 26), ('kit2', 31)):
                    v = _nums(c, col, 5, 0, 255, where)
                    r[at:at + 5] = bytes(v)
                rows = self.prows[key]
                lineup = _nums(c, 'lineup', 16, 0, 15, where) if (c.get('lineup') or '').strip() else list(range(16))
                _need(sorted(lineup) == list(range(16)), f'{where}: lineup must list 0..15 once each')
                if lineup == list(range(16)):          # no explicit lineup (blank / identity): from the positions
                    ps = [EXPLICIT_POS.index(row['position']) for row in rows[:16]]
                    lineup, sl = auto_lineup(ps, r[24]), slots_of(r[24])
                    _need(sorted(lineup) == list(range(16)) and ([ps[j] for j in lineup[:11]] == sl or not all(
                        ps.count(p_) >= sl.count(p_) for p_ in set(sl))), f'{where}: auto lineup')
                r[60:76] = bytes(lineup)
                _need(16 <= len(rows) <= 16 + extra, f'players.csv: {key}: explicit squads need 16 players'
                      + (f' + at most {extra} more (squads "extra")' if extra else '') + f' ({len(rows)})')
                for j, row in enumerate(rows[:16]):
                    r[76 + j * 38:76 + (j + 1) * 38] = self._explicit_player(row)
                if self.world is not None and (c.get('lineup_src') or '').strip() != 'real':
                    # (MC 30/11, lineup_roles) a world club's generated clubs.csv line-up written before its positions were
                    # re-derived (POOL05 R / world5tm-43rv: VADUZ, MARSAXLOKK ...) is re-picked by auto_lineup when its XI
                    # starts the tactic's roles worse than the squad allows; a fitting one stays byte for byte; real XIs
                    # (lineup_src 'real') and the historic packs' hand-written line-ups are never touched
                    ps = [r[76 + 38 * j + 26] >> 5 for j in range(16)]
                    sl, best = slots_of(r[24]), auto_lineup(ps, r[24])
                    sc = lambda xi: (sum(ps[j] == w for j, w in zip(xi, sl)),
                                     sum(_POS_CLASS[ps[j]] == _POS_CLASS[w] for j, w in zip(xi, sl)))
                    if sc(list(r[60:71])) < sc(best[:11]) and (bytes(r[60:76]), bytes(ps)) not in _orig_shapes():
                        r[60:76] = bytes(best)
                        self._relined = getattr(self, '_relined', []) + [key]
                more = [_xtra_cap(bytearray(self._explicit_player(row)), r) for row in rows[16:]]
                used = {r[76 + j * 38 + 2] for j in range(16)}
                for q in more:                         # extras: numbers 1..99 (shirtnum), else a free one from 17
                    if not 1 <= q[2] <= 99 or q[2] in used:
                        q[2] = min(set(range(17, 100)) - used)
                    used.add(q[2])
                if more:
                    blocks[r[1]] = [bytes(q) for q in more]
                recs.append(bytes(r))
            out[self.files[fk][0]] = struct.pack('>H', len(recs)) + b''.join(recs)
            if blocks:                             # XTRA.nnn only for a file with extra players
                import xtra
                self.xtra[self.files[fk][0]] = xtra.build(blocks, len(recs), extra)
        # 4.2 (MC 14/11): only the tactics nobody gave (squad fallback, spread draw) may not crowd on one tactic (> 70%);
        # a coach's formation or a historic database's own byte is real data, whatever its share
        if getattr(self, '_relined', None):
            self.log(f"world line-ups re-picked (positions re-derived, XI worse than the squad allows): {', '.join(self._relined)}")
            self._relined = []
        tactic_spread([t for t, src in self._tactics if src in ('squad', 'spread')],
                      f"{self.meta['id']}: {'+'.join(sq['files'])} (squad / spread tactics)")
        n = len(self._tactics)
        k = collections.Counter(src for _, src in self._tactics)
        print(f"pack {self.meta['id']}: tactics of {n} clubs: " + ', '.join(f'{s_} {100 * k[s_] / n:.0f}%' for s_ in TACTIC_SRCS)
              + (f', no tactic_src (pre-4.2 data, not checked) {100 * k["none"] / n:.0f}%' if k['none'] else '')
              if n else '', file=sys.stderr)
        self.log(f"{'+'.join(sq['files'])}: {sum(self.count[f] for f in sq['files'])} clubs, explicit records")
        return out

    def _explicit_player(self, row):
        """38 bytes of one explicit players.csv row."""
        w = f"players.csv: {row['club']} {row['name']}"
        q = bytearray(38)
        pos = row.get('position', '')
        _need(pos in EXPLICIT_POS, f'{w}: position must be one of {" ".join(EXPLICIT_POS)}')
        _need(EXPLICIT_ROLE[pos] == row['role'], f"{w}: position {pos} is not role {row['role']}")
        _need(row.get('skin', '') in EXPLICIT_SKIN, f'{w}: skin must be one of {" ".join(EXPLICIT_SKIN)}')
        q[0] = _num(row, 'nat', 0, 255, w)
        q[2] = _num(row, 'number', 1, 255, w)
        q[3:26] = _sn(row['name']).encode('latin1').ljust(23, b'\0')[:23]
        q[26] = EXPLICIT_POS.index(pos) << 5 | EXPLICIT_SKIN[row['skin']] << 3
        nib = [0]
        for sk in EXPLICIT_SKILLS:
            v = row.get(sk, '').strip()
            key_skill = v.endswith('*')
            v = v.rstrip('*')
            _need(v.isdigit() and int(v) <= 7, f'{w}: {sk} must be 0..7 (a trailing * marks a key skill)')
            nib.append(int(v) | (8 if key_skill else 0))
        for i in range(4):
            q[28 + i] = nib[2 * i] << 4 | nib[2 * i + 1]
        q[32] = _num(row, 'price', 0, 49, w)
        import gkskill
        if gkskill.data_unrated() and (getattr(self, 'meta', None) or {}).get('keepers') != 'rated':   # (4.3 KEEPERS, 1c;
            # guests.py calls it with self None: its keepers unrated too)
            gkskill.unrate(q)
        return bytes(q)

    def log(self, s):
        print(f"pack {self.meta['id']}: {s}")

    # --- exe ---------------------------------------------------------------------------------------------------------
    def draws(self):
        """historic.DRAWS entries (contest id, permutation), cups in pack order."""
        if self.kind == 'tourney':
            return [(int(c['id'], 16), pm, srt) for c in self.comps if c['type'] == 'tourney'
                    for pm, srt in self.tourney(c)['draws']]
        return [(int(c['id'], 16), perm) for c in self.comps if c['type'] == 'cup' for perm in self.bracket(c)['draws']] \
            + [(int(c['id'], 16), pm, srt, self.state(c)['clubs'][0]) for c in self.comps if c['type'] == 'state'
               for pm, srt in self.state(c)['draws']]      # (states may share one id: filtered by their first club)

    def bye_cups(self):
        """[(contest id, world or 0, clubs, byes)] of the cups with first-round byes (lib97 BYE_TAB)."""
        return [(int(c['id'], 16), self.world or 0, len(self.bracket(c)['clubs']), self.bracket(c)['byes'])
                for c in self.comps if c['type'] == 'cup' and self.bracket(c)['byes']]

    def team_bytes(self, clubs):
        return b''.join(bytes(self.where[k]) for k in clubs)


class NationalPack(Pack):
    """A world's national teams (3.1): explicit squads only, one team file per 1996-97 national file (TEAM.080-085)
    with the same ordinals. pack.json: world, files {key: {file, base, as}} (as = the game's national file it stands
    for: the records say 'as', so global numbers and every (file, ordinal) reference stay the game's; the world's
    career loads TEAM.<file> instead of TEAM.<as>, careerworld w_tfile), squads [{files, method: explicit}]."""

    def __init__(self, path):
        self.path = path
        self.meta = m = complist.fit_titles(json.load(open(os.path.join(path, 'pack.json'), encoding='utf-8')))
        _need(m.get('format') == 1 and m.get('kind') == 'national', f'{path}: pack.json: format 1, kind national')
        self.kind, self.world = 'national', m.get('world')
        _need(isinstance(self.world, int) and 1 <= self.world <= 50, f'{path}: world must be a number 1..50')
        self.files = {k: (v['file'], v['base']) for k, v in m['files'].items()}
        self.as_file = {v['file']: v['as'] for v in m['files'].values()}
        off = {f - a for f, a in self.as_file.items()}
        _need(sorted(self.as_file.values()) == list(range(80, 86)) and len(off) == 1,
              f'{path}: files must stand for the national files 80..85, in order (as = file - constant)')
        _need(all(sq['method'] == 'explicit' for sq in m['squads']), f'{path}: squads: method explicit only')
        self.clubs, self.prows = {}, {}
        for row in _csv(os.path.join(path, 'clubs.csv')):
            _need(row['key'] not in self.clubs and row['file'] in self.files, f"clubs.csv: {row['key']}: key / file")
            _need(0 < len(row['name']) <= 16 and row['name'] == row['name'].upper(),
                  f"clubs.csv: {row['key']}: name must be 1-16 upper-case characters")
            self.clubs[row['key']], self.prows[row['key']] = row, []
        for row in _csv(os.path.join(path, 'players.csv')):
            _need(row['club'] in self.prows, f"players.csv: unknown club {row['club']}")
            self.prows[row['club']].append(row)
        self.where, self.count = {}, {}
        for k, c in self.clubs.items():
            n = self.count.get(c['file'], 0)
            self.where[k] = (self.files[c['file']][0], n)
            self.count[c['file']] = n + 1
        for k, (f, base) in self.files.items():      # (5.0, MC 15/11 D1): an NT file holds at most 255 ordinals (a team word's byte 1)
            _need(self.count.get(k, 0) <= 255, f'{path}: national file {f}: {self.count.get(k, 0)} teams (at most 255 ordinals)')
        nt = sorted((a, base, self.count.get(k, 0)) for k, (f, base) in self.files.items() for a in [self.as_file[f]]
                    if base >= 2409)                  # (5.0 D2 = G1': NT globals above the clubs' range, explicit bases, in file order)
        if nt:
            import bigtables
            _need(len(nt) == 6 and nt[0][1] >= bigtables.LIMIT_CLUBS and
                  all(nt[i][1] + nt[i][2] == nt[i + 1][1] for i in range(5)),
                  f'{path}: national files with bases >= {bigtables.LIMIT_CLUBS}: all six (80..85), contiguous in file order '
                  f'(base + count = the next base): {nt}')
            _need(nt[-1][1] + nt[-1][2] <= bigtables.LIMIT_ALL_MAX,
                  f'{path}: national globals reach {nt[-1][1] + nt[-1][2]} > {bigtables.LIMIT_ALL_MAX}')
        self.division, self.comps, self.ties = {}, [], {}
        self.nations = {}                       # nations.csv: (game file, ordinal) -> code, nat, home, unused
        self.unused = []                        # (physical file, ordinal) of its unused nations (team_files)
        np_ = os.path.join(path, 'nations.csv')
        for row in (_csv(np_) if os.path.exists(np_) else []):
            _need(row['key'] in self.clubs, f"nations.csv: unknown team {row['key']}")
            f, i = self.where[row['key']]
            self.nations[(self.as_file[f], i)] = row
            if row.get('unused') == '1':
                self.unused.append((f, i))

    def word(self, key):
        """The game's team word of a national team: file (80..85) | ordinal << 8."""
        _need(key in self.where, f"{self.path}: national: unknown team {key}")
        f, i = self.where[key]
        return self.as_file[f] | i << 8

    def competitions(self):
        """pack.json 'national' (3.1): the world's national competitions as team words, validated."""
        n = self.meta.get('national')
        if not n:
            return None
        cyc = []
        for c in n['cycles']:
            g = {}
            for k in ('wcq', 'ecq'):
                _need(len(c[k]) <= 8, f"national {c['years']}: {k}: at most 8 groups")
                g[k] = [(take, [self.word(t) for t in teams]) for take, teams in c[k]]
                for j, (take, teams) in enumerate(g[k]):
                    _need(len(teams) <= (4 if j == 7 else 6) and take <= len(teams),
                          f"national {c['years']}: {k} group {j + 1}: at most {4 if j == 7 else 6} teams, places <= teams")
            ec = 1 + sum(t for t, _ in g['ecq'])
            _need(ec == n['ec_teams'], f"national {c['years']}: European Championship: host + {ec - 1} places != {n['ec_teams']}")
            direct = [self.word(t) for t in c['wc_direct']]
            wc = 2 + sum(t for t, _ in g['wcq'])
            _need(wc + len(direct) >= n['wc_teams'] + 3,
                  f"national {c['years']}: World Cup: holder, host, {wc - 2} places, {len(direct)} direct: too few spares")
            cyc.append({'wc_host': self.word(c['wc_host']), 'ec_host': self.word(c['ec_host']), 'direct': direct, **g})
        _need(n['wc_teams'] == 24 and n['ec_teams'] == 8, 'national: wc_teams 24 and ec_teams 8 (the formats built)')
        return {'holder': self.word(n['wc_holder']), 'points': n['win_points'], 'wc_teams': n['wc_teams'],
                'ec_teams': n['ec_teams'], 'cycles': cyc}

    def nat_base(self):
        """Physical team file that stands for TEAM.080."""
        return next(f for f, a in self.as_file.items() if a == 80)

    def _empty_record(self, key, template):
        r = super()._empty_record(key, template)
        r[0] = self.as_file[r[0]]
        return r

    def divisions(self):
        return []

    def draws(self):
        return []

    def bye_cups(self):
        return []


def nationals():
    """National team packs of the career worlds (packs/<world>/national)."""
    if not hasattr(nationals, 'cache'):
        if 'SEASON_PACKS' in os.environ:        # test builds: the listed folders named 'national'
            paths = [x for x in ENABLED if os.path.basename(x.rstrip(os.sep)) == NATIONAL]
        else:
            paths = [os.path.join(PACKS, w, NATIONAL) for w in WORLDS if os.path.isdir(os.path.join(PACKS, w, NATIONAL))]
        nationals.cache = [NationalPack(x) for x in paths]
    return nationals.cache


def packs():
    if not hasattr(packs, 'cache'):
        packs.cache = [Pack(x if os.sep in x else os.path.join(PACKS, x)) for x in ENABLED
                       if os.path.basename(x.rstrip(os.sep)) != NATIONAL]
        bad = [b for pk in packs.cache for b in complist.check_titles(pk.meta, [r.get('name', '') for r in pk.clubs.values()])]
        _need(not bad, 'names the game cannot show: ' + '; '.join(bad[:10]))
        import fport                    # (4.3 row 23 build assert, MC 28/11: with real 'dates', the last matchday before
        bad = [f"{pk.meta.get('id')}: {b}" for pk in packs.cache  # every cup final, every season-end phase at L or later)
               for b in fport.order_check(dict(pk.meta, dir=pk.path))]
        _need(not bad, 'real dates out of order: ' + '; '.join(bad[:10]))
    return packs.cache


def team_files():
    """{file number: TEAM.nnn data} of the packs outside worlds and of the worlds named 'team' (ns_stem)."""
    out = {}
    for pk in packs() + nationals():
        if pk.world is None or ns_stem(pk.world) == 'team':
            out.update(pk.team_files())
    return out


def hist_xi():
    """(MC 30/11, 4.3 rc gate) the sourced real XIs the historic packs' tactics.csv put into the team files this build
    writes (Pack._hist_tactics): [{file, club, source, xi, kind}], file = 'TEAM.nnn'. patch.write_new_teams writes them
    to <release>/histxi.tsv (next to build.log, never in DATA); lineupcheck reads that list like clubs.csv lineup_src
    'real': those records are checked for their structure (the XI = these 11 names, one keeper in slot 1, a game tactic)."""
    out = []
    for pk in packs():
        if pk.world is not None and ns_stem(pk.world) != 'team':
            continue
        if not hasattr(pk, 'hist_xi'):
            pk.team_files()
        for x in pk.hist_xi:
            out.append(dict(x, file=x['file'] if isinstance(x['file'], str) else 'TEAM.%03d' % x['file']))
    return out


HISTXI_TSV = 'histxi.tsv'
HISTXI_COLS = ('file', 'club', 'kind', 'xi', 'source')


def xtra_files():
    """The XTRA files of the packs whose explicit squads have "extra" players: {name: bytes}, name = XTRA.nnn (nnn =
    the club's team file), XTWn.nnn for a world with a namespace of its own (ns_stem; careerworld w_ns_set points
    xtra.py's XTRA_NAMEP at data\\xtwN.nnn while that world is current)."""
    out = {}
    for pk in packs():
        if not hasattr(pk, 'xtra'):
            pk.team_files()
        stem = 'XTRA' if pk.world is None or ns_stem(pk.world) == 'team' else 'XTW%d' % pk.world
        for n, data in pk.xtra.items():
            out['%s.%03d' % (stem, n)] = data
    return out


def rs_files():
    """{'RS<world><league file>.DAT': records}: the off-file pools (gplay.c ri_season), TEAM format (BE count + 684-B
    records). The world byte's namespace does not matter: the name carries the world."""
    out = {}
    for pk in packs():
        if getattr(pk, 'pool_key', None) and pk.world is not None:
            if not hasattr(pk, 'pool_data'):
                pk.team_files()
            _need(pk.pool_data, f"{pk.meta['id']}: the off-file pool has no records")
            out['RS%d%03d.DAT' % (pk.world, pk.pool_file)] = pk.pool_data
    return out


def pool_xtra_shipped():
    """the XP files a BUILD ships (patch.py write_new_teams, instcheck.files, mkpatcher.world_entries): pool_xtra_files()
    only when the CPU market is linked (mkthook.on(): swe.MARKET / MKT_TEST) - its exe is their only reader (mkth3.c XP
    blocks, SMW5's file table). MC 20/11: a release never ships data no code reads, and an install never fails instcheck
    for files only the market needs. The host tools (pidmap / mksmw5 / tests) keep calling pool_xtra_files()."""
    import mkthook
    return pool_xtra_files() if mkthook.on() else {}


def pool_xtra_files():
    """{'XP<world><league file>.DAT': XTRA-format bytes}: the off-file pools' players past slot 15 (4.3 pool XTRA, MC 13/11
    option c: the pool clubs' squads of 16 + extras; the real data, no generated players). Named like the pool's RS file
    (RS<world><league file>.DAT, rs_files): ordinal k = record k of that RS file; format as XTRA (xtra.build: '>HB' clubs,
    extra per club, then extra x 38 B per club). Not a team file's XTRA: the game never opens it (the market session's
    exe reads it); one per pool pack, a pool file number alone would collide (253 in every pack)."""
    out = {}
    for pk in packs():
        if getattr(pk, 'pool_key', None) and pk.world is not None:
            if not hasattr(pk, 'pool_data'):
                pk.team_files()
            if pk.pool_xtra:
                out['XP%d%03d.DAT' % (pk.world, pk.pool_file)] = pk.pool_xtra
    return out


def off_pools():
    """gplay.c ri_season: the world leagues with an off-file pool (Pack.off_pool)."""
    return [t for pk in packs() for t in [pk.off_pool()] if t]


def ns_team_files():
    """{'TMWn.nnn': data}: the team files of the worlds with a namespace of their own (several worlds in the build)."""
    out = {}
    for pk in packs() + nationals():
        if pk.world is not None and ns_stem(pk.world) != 'team':
            for n, data in pk.team_files().items():
                out['%s.%03d' % (ns_stem(pk.world).upper(), n)] = data
    return out


def multi_ns():
    """Several career worlds in the build: each has its own country namespace (numbers 101..251 per world, swapped
    into countriesTable / competitionsTable / teamsCountryNumbers by careerworld w_ns_set)."""
    return len(worlds()) > 1


def ns_base():
    """The world whose namespace is in the exe's static tables (the lowest; its team files keep the name TEAM.nnn)."""
    return min(worlds()) if worlds() else None


def ns_stem(w):
    """Team file name stem of world w (8.3: data/<stem>.nnn): 'team' for the base world (and for a build with one
    world: old installs and saves stay valid), 'tmwN' for the other worlds of a multi-world build."""
    if not multi_ns() or w == ns_base():
        return 'team'
    _need(w <= 9, f'world {w}: team file stem tmw{w} (worlds 1..9 only)')
    return 'tmw%d' % w


def ns_files(w):
    """Team file numbers of world w (its packs and its national pack): the files named by its stem."""
    import guests
    return sorted({f for pk in packs() + nationals() if pk.world == w for _, (f, _) in pk.team_file_items()}
                  | set(guests.files() if guests.world() == w else ())   # (the guest clubs' files: guests.py)
                  | set(nat_today_files(w)))


def nat_today_names():
    """The renamed national files' names (TMWn.08x) of every world (mkpatcher's DATA list)."""
    return sorted('%s.%03d' % (ns_stem(w).upper(), f) for w in worlds() for f in nat_today_files(w))


def nat_today_files(w, src=None):
    """4.0.6 (Davide 05/11): {file: data} - a world from 2019 on with a namespace of its own and no national pack
    plays the game's national teams (TEAM.080..085); the ones whose nation changed name (careerworld.NAT_TEAM_TODAY:
    YUGOSLAVIA -> SERBIA ...) get renamed copies under the world's stem, the others stay the game's. src: the DATA
    dir to copy from - patch.py passes the build's own, after its last TEAM pass (white hair, club names...); a file
    it does not hold (a scenario's test build writes only its own files) is the game's own, orig/DATA."""
    import careerworld
    if not multi_ns() or ns_stem(w) == 'team' or any(x.world == w for x in nationals()):
        return {}
    roots = [pk for pk in worlds().get(w, []) if 'world_cups' in pk.meta]
    if not roots or roots[0].meta['world_cups'].get('start_year', 0) < 2019:
        return {}
    out = {}
    for f in range(80, 86):
        fn = os.path.join(src, 'TEAM.%03d' % f) if src else None
        if not fn or not os.path.exists(fn):
            fn = os.path.join(ROOT, 'orig', 'DATA', 'TEAM.%03d' % f)
        d = bytearray(open(fn, 'rb').read())
        n = struct.unpack('>H', d[:2])[0]
        hit = False
        for k in range(n):
            o = 2 + 684 * k + 5                           # (a record's team name, 17 bytes NUL-padded)
            nm = bytes(d[o:o + 17]).split(b'\0')[0].decode('latin-1')
            if nm in careerworld.NAT_TEAM_TODAY:
                new = careerworld.NAT_TEAM_TODAY[nm].encode('latin-1')
                _need(len(new) <= 16, f'national team name {new} over 16 characters')
                d[o:o + 17] = new.ljust(17, b'\0')
                hit = True
        if hit:
            out[f] = bytes(d)
    found = {x for f in out for x in careerworld.NAT_TEAM_TODAY.values() if x.encode() + b'\0' in out[f]}
    _need(found == set(careerworld.NAT_TEAM_TODAY.values()), f'national renames not all found: {found}')
    return out


def draws():
    """Fixed draws of the packs outside career worlds (one contest id each in the whole build)."""
    return [d for pk in packs() if pk.world is None for d in pk.draws()]


def register_states():
    """Before patch_exe sizes its pages: every world pack's state championships into statecup (cup 1 = the pack's
    first state; members = the league clubs of each state) and their cross-group calendars into lp36.FIXTURES."""
    import statecup
    import lp36
    for pk in packs():
        sts = [c for c in pk.comps if c['type'] == 'state'] if pk.world is not None else []
        if not sts:
            continue
        lfile = pk.files[pk.league['clubs']][0]
        if any(e['world'] == pk.world and e['cup1'] == int(sts[0]['id'], 16) for e in statecup.ENTRIES):
            continue                            # (patch_exe per language: once)
        entries = []
        for c in sts:
            sp = pk.state(c)
            entries.append({'id': int(c['id'], 16), 'members': sp['members'], 'struct': None,
                            'first': tuple(sp['clubs'][0])})
            if sp['fixture']:
                g, size, days, cal = sp['fixture']
                key = (int(c['id'], 16), tuple(sp['clubs'][0]))
                assert key not in lp36.FIXTURES, key
                lp36.FIXTURES[key] = (g, size, days, cal)
        firsts = [tuple(pk.state(c)['clubs'][0]) for c in sts]
        _need(len(set(firsts)) == len(firsts), f"{pk.meta['id']}: every state contest needs a different first club "
                                               f"(several share one contest id: fixtures / draws keyed by it)")
        statecup.register(pk.world, int(sts[0]['id'], 16), lfile, entries)


def world_draws():
    """{world: fixed draws of its packs}: a world's cup ids are its own (worlds never run together), so historic's
    table puts each world's draws after a filter record [1, 0, world] matched against the career's world byte."""
    out = {}
    for pk in packs():
        if pk.world is not None:
            out.setdefault(pk.world, []).extend(pk.draws())
    return out


def league_cup_europe_files():
    """uefaq: the league files of the world countries whose league cup winner takes their last UECL place
    (pack.json season 'league_cup_europe': true; England's EFL Cup)."""
    return [pk.files[pk.league['clubs']][0] for pk in packs() if pk.world is not None and pk.meta['season'].get('league_cup')
            and pk.meta['season'].get('league_cup_europe')]


def _cal_short(names):
    """(long, short) with the short fitted to the career calendar's first line, before the (C) / (F) marker."""
    sh = complist.fit_short(names[1])
    _need(complist.px(sh) <= complist.CAL_PX and all(ch in complist.FONT for ch in sh), f'cup short name {sh!r}')
    return names[0], sh


def numbered_cups():
    """rnames: the contest ids of the world cups whose rounds keep their numbers (cup 'round_names': 'numbered')."""
    return [int(c['id'], 16) for pk in packs() if pk.world is not None for c in pk.comps
            if c['type'] == 'cup' and c.get('round_names') == 'numbered']


def gplay_tables():
    """gplay: the world leagues with knockout play-offs (Pack.gplay)."""
    return [t for pk in packs() for t in pk.gplay() or []]      # (S7: one per league struct)


def lrank_tables():
    """lrank: the world leagues with tie-breaker lists (Pack.lrank)."""
    return [t for pk in packs() for t in pk.lrank() or []]      # (S7: one per league struct)


def cupd_tables():
    """cupd: the world leagues with a 'cup_d' (Pack.cupd)."""
    return [t for pk in packs() for t in [pk.cupd()] if t]


def dplay_tables():
    """dplay: the leagues of the worlds with the Italian play-offs (Pack.dplay)."""
    return [t for pk in packs() for t in [pk.dplay()] if t]


def promedio_table():
    """gplay.c GP_PROM: dw count, count x (dw global, dw points, db matches, dw points, db matches)."""
    import struct
    rows = [r for pk in packs() for t in [pk.promedio()] if t for r in t]
    _need(len(rows) <= 48, f'promedio_history: {len(rows)} clubs (at most 48, gplay.c PR_N)')
    return struct.pack('<H', len(rows)) + b''.join(struct.pack('<HHBHB', *r) for r in rows)


SECOND_RULES = {          # league 'second_teams': {'rules': code} -> (top level a B team may reach (0xFF: any; the
                          # first team's level is always a bound), play-offs allowed) - formats2627.md 'Second teams'
    'ita': (1, True),     # up to Serie B; the Serie C play-offs too
    'esp': (0xFF, False), # never into / above the first team's division; no LaLiga 2 play-off
    'ger': (2, False),    # never to the 2. Bundesliga; no relegation play-off
    'ned': (1, False),    # never to the Eredivisie; no play-offs
    'por': (0xFF, False), # never into the first team's division; no play-off (Davide 2026-10-18)
    'tpe': (0xFF, False), # Taiwan: a B team may not be promoted nor play the promotion play-off (CTFA 2025/26 TFPL regulations, Art. 27.2.3):
                          # never into the first team's division, the place passes to the next eligible club by ranking
    'nzl': (0xFF, False), # the A-League reserves: no move, never a qualifier by place (the Championship: fixed
}                         # entrants {"club": key}, never in the Grand Final)


def second_table():
    """gplay.c SEC_TAB: db countries; per country db nd, nd x db level, db n, n x (dw B global, dw first team global
    (0xFFFF: another country), db top, db flags: 1 play-offs allowed, 2 may leave the world (an off-file league pool))."""
    import struct
    out, nc = bytearray(), 0
    for pk in packs():
        st = (pk.league or {}).get('second_teams') if pk.world is not None else None
        if not st or st.get('rules') not in SECOND_RULES:
            continue
        top, po = SECOND_RULES[st['rules']]
        divs = pk.divisions()
        par = pk.league.get('parallel')
        pars = {q['first']: q['count'] for q in (par if isinstance(par, list) else [par] if par else [])}
        lv, d, l = [], 0, 0
        while d < len(divs):
            lv += [l] * pars.get(d, 1)
            d += pars.get(d, 1)
            l += 1
        glob = lambda k: globnum.glob(pk, *pk.where[k])
        sec = [(k, c['second_of']) for k, c in pk.clubs.items() if c.get('second_of')]
        rs = pk.league.get('reserve') or {}
        ex = 2 if rs.get('off_file') else 0
        rows = []
        for k, f in sec:
            _need(k in pk.league_clubs, f"{pk.meta['id']}: second team {k} not a league club")
            gf = glob(f) if f in pk.clubs and f in pk.league_clubs else 0xFFFF
            rows.append(struct.pack('<HHBBH', glob(k), gf, top, (1 if po else 0) | ex, pk.where[k][0] | pk.where[k][1] << 8))
        if not rows:
            continue
        out += bytes((len(lv),)) + bytes(lv) + bytes((len(rows),)) + b''.join(rows)
        nc += 1
    return bytes((nc,)) + bytes(out)


def reserve_tables():
    """gplay.c rs_season: the world leagues with a reserve (Pack.reserve)."""
    return [t for pk in packs() for t in [pk.reserve()] if t]


def parallel_tables():
    """pgroups: the countries of the worlds with parallel groups (Pack.parallel)."""
    return [t for pk in packs() for t in [pk.parallel()] if t]


def bye_cups():
    return [b for pk in packs() for b in pk.bye_cups()]


def state_draws():
    """[(contest id, world, round clubs N, b, first club word, g, size, codes)] of the state championships' knockout
    stages with a fixed draw (statespec.st_ko at the stage start; ST_TAB keyed by id + first club). g > 0: code = band *
    g + group (b > 0: the b last wait); g = 0: the stage after one with byes, b = its ties, size = its clubs."""
    import statespec
    out = list(statespec.ST_DRAWS)
    for pk in packs():
        if pk.world is None:
            continue
        for c in pk.comps:
            if c['type'] == 'state':
                sp = pk.state(c)
                f = sp['clubs'][0]
                out += [(int(c['id'], 16), pk.world, n, b, f[0] | f[1] << 8, g, sz, pm)
                        for n, b, g, sz, pm in sp['ko_draws']]
    return out


def league_phase_cups():
    """[(contest id, countries of the clubs in contest order)] of the tourneys with league_phase (lp36 prototype)."""
    out = []
    for pk in packs():
        for c in pk.comps:
            if pk.kind == 'tourney' and c['type'] == 'tourney' and c.get('league_phase'):
                out.append((int(c['id'], 16), [pk.clubs[k]['country'] for k in pk.tourney(c)['clubs']]))
    return out


def league_phase_worlds():
    """Contest ids (the game's cups: 0 Champions Cup, 1 Cup Winners' Cup, 2 UEFA Cup) some world plays as a league
    phase (2: the Conference League format, 6 matches)."""
    import careerworld
    return sorted({k for w in world_defs() for k, key in ((0, 'cc'), (1, 'cwc'), (2, 'uefa'))
                   if w['cups'][key][0] == careerworld.LP_ROUNDS})


def split_nmax():
    import split
    return split.NMAX


def splits():
    """Mid-season splits and per-division meetings of the career worlds (split.py): [(world, team file, division,
    clubs, spec)]. A division (or the league: its first division) may carry
      'games': 3                        a division's meetings in the season (the league struct's 'games' is one
                                        for every division; 'split' sets its own from 'after');
      'split': {'after': 33, 'home': 'balance' | 'reverse1' | 'reverse3' | 'seeded',
                'groups': [{'places': [1, 6], 'rounds': 'single' | 'double' | 'triple' | 'quadruple' | 'none',
                            'points': 'full' | 'half_up' | 'half_down' | 'reset' | 'h2h_half'}, ...], 'tiebreak': ...}
               or {'stages': [split, split, ...]} (Malta: Opening Round, Closing Round), a stage adding
               'reset': true (every figure from 0) and 'keep': 'opening' (the table before it kept in the save)
    ('after' = the match days before the split / the stage; groups = consecutive places of the table then)."""
    import split
    out = []
    rnd = {'none': 0, 'single': 1, 'double': 2, 'triple': 3, 'quadruple': 4}
    for pk in packs():
        lg = pk.league
        if pk.world is None or not lg:
            continue
        for d, dv in enumerate(pk.divisions()):
            file, dl = pk.div_key(d)            # (S7: the key = (world, struct file, local division) - div_key)
            sp = dv.get('split') or (lg.get('split') if d == 0 else None)   # (the league's: its first division)
            games = dv.get('games') if 'divisions' in lg else None
            if not sp and games is None:
                continue
            n = dv['teams']
            w = f"{pk.meta['id']} division {d + 1}"
            _need(n <= split.NMAX, f'{w}: at most {split.NMAX} clubs')
            spec = {'stages': []}
            stages = (sp.get('stages') or [sp]) if sp else []
            _need(not sp or set(sp) <= {'after', 'home', 'groups', 'tiebreak', 'title'} or set(sp) <= {'stages', 'weeks', 'title'},
                  f'{w}.split: keys after, home, groups, tiebreak (or stages, weeks)')
            rows = [k for k in pk.league_clubs if pk.division[k] == d]      # the division's table rows (team-file order)
            per = split.days_before(n, 1)
            day = None
            for i, st in enumerate(stages):
                ws = f'{w}.split' + (f'.stages[{i}]' if 'stages' in sp else '')
                if 'fixtures' in st:                # a fixture list by club (Argentina: zones, clasicos, interzonals)
                    _need(set(st) <= {'after', 'fixtures', 'zones', 'reset', 'then', 'table', 'annual', 'tiebreak', 'title'},
                          f'{ws}: keys after, fixtures, zones, reset, then, table, annual, tiebreak, title')
                    _need(st.get('tiebreak') in (None, 'wins'), f"{ws}.tiebreak: 'wins' (MLS: points, wins, then the "
                          f"game's goal difference, goals) or absent")
                    if i == 0:
                        _need(st.get('after') == 0, f'{ws}.after: 0 (a fixture list from the first day)')
                        games, day = 0, 0
                    _need(st.get('after') == day, f'{ws}.after: {day} (the previous stage ends then)')
                    fxd = []
                    for dd in st['fixtures']:
                        _need(all(isinstance(pr, list) and len(pr) == 2 and all(c in rows for c in pr) for pr in dd)
                              and len({c for pr in dd for c in pr}) == 2 * len(dd), f'{ws}.fixtures: [home, away] keys of '
                              f'the division, each club once a day ({dd})')
                        fxd.append([(rows.index(a), rows.index(b)) for a, b in dd])
                    mem = None
                    if st.get('zones'):
                        zs = st['zones']
                        _need(sorted(c for z in zs for c in z) == sorted(rows) and 2 <= len(zs) <= 4,
                              f'{ws}.zones: 2..4 lists covering the division')
                        mem = [next(g for g, z in enumerate(zs) if c in z) for c in rows]
                    if st.get('then'):
                        import engine
                        engine.after_stage(st['then'])
                    _need(st.get('table') in (None, 0, 1, 2, 3), f'{ws}.table: 0..3 (GP_SS: stage_place 4..7)')
                    spec['stages'].append({'after': day, 'fixtures': fxd, 'members': mem, 'reset': bool(st.get('reset')),
                                           'then': st.get('then'), 'table': st.get('table'),
                                           'annual': bool(st.get('annual')), 'wins': st.get('tiebreak') == 'wins',
                                           'groups': [len(z) for z in st.get('zones') or [rows]]})
                    day += len(fxd)
                    continue
                _need(set(st) <= {'after', 'home', 'groups', 'tiebreak', 'reset', 'keep', 'title', 'places',
                                  'places_snake', 'table', 'then', 'annual'},
                      f'{ws}: keys after, home, groups, tiebreak, reset, keep, places / places_snake, table, then, annual')
                _need(st.get('table') in (None, 0, 1, 2, 3), f'{ws}.table: 0..3 (GP_SS: stage_place 4..7)')
                if st.get('then'):                      # (4.0.1: a group stage's kept table and after-stage routine
                    import engine                       # too - Uruguay's Intermedio between two fixture stages)
                    engine.after_stage(st['then'])
                if i == 0:
                    _need(isinstance(st.get('after'), int) and st['after'] % per == 0 and 1 <= st['after'] // per <= 4,
                          f'{ws}.after: {per} x the meetings (1..4)')
                    games = st['after'] // per
                    day = st['after']
                _need(st.get('after') == day, f'{ws}.after: {day} (the previous stage ends then)')
                places, gs = 1, st.get('groups') or []
                expl = st.get('places')                 # explicit places per group (Uruguay's Intermedio: a snake)
                if st.get('places_snake'):              # (sugar: groups of equal size, places dealt 1 2 .. g g .. 1)
                    _need(expl is None and gs and n % len(gs) == 0, f'{ws}.places_snake: equal groups')
                    order = [k for b in range(n // len(gs)) for k in (range(len(gs)) if b % 2 == 0
                                                                    else reversed(range(len(gs))))]
                    expl = [[p + 1 for p, k in enumerate(order) if k == x] for x in range(len(gs))]
                if expl is not None:
                    _need(len(expl) == len(gs) and sorted(p for g in expl for p in g) == list(range(1, n + 1))
                          and all(g_.get('places') and g_['places'][1] - g_['places'][0] + 1 == len(e)
                                  for g_, e in zip(gs, expl)),
                          f'{ws}.places: one list per group, places 1-{n} once each; the groups keep consecutive '
                          f'places (the table is permuted at the split), each as long as its list')
                for g in gs:
                    _need(set(g) <= {'places', 'rounds', 'points', 'neutral', 'title'} and g.get('places', [0])[0] == places
                          and g['places'][1] >= places + 1, f'{ws}.groups: consecutive places from 1')
                    _need(g.get('rounds', 'single') in rnd and g.get('points', 'full') in split.POINTS,
                          f'{ws}.groups: rounds none / single / double / triple / quadruple, points '
                          + ' / '.join(split.POINTS))
                    places = g['places'][1] + 1
                _need(places == n + 1 and 1 <= len(gs) <= 4, f'{ws}.groups: 1..4 groups covering places 1-{n}')
                _need(st.get('home', 'seeded') in split.HOMES, f'{ws}.home: ' + ', '.join(split.HOMES))
                _need(st.get('keep') in (None, 'opening'), f"{ws}.keep: 'opening'")
                one = {'after': st['after'], 'groups': [g['places'][1] - g['places'][0] + 1 for g in gs],
                       'rounds': [rnd[g.get('rounds', 'single')] for g in gs],
                       'points': [g.get('points', 'full') for g in gs], 'home': st.get('home', 'seeded'),
                       'reset': bool(st.get('reset')), 'keep': st.get('keep'), 'then': st.get('then'),
                       'table': st.get('table'), 'annual': bool(st.get('annual'))}
                if expl is not None:                    # (split.entry: new place k = the old place perm[k], 0-based)
                    one['perm'] = [p - 1 for e in expl for p in e]
                spec['stages'].append(one)
                day += len(split.schedule(one['groups'], one['rounds']))
            _need(games in (1, 2, 3, 4) or (games == 0 and stages and 'fixtures' in stages[0]),
                  f'{w}.games: 1..4 meetings')
            spec['games'] = games
            days = day if stages else split.days_before(n, games)
            _need(days <= split.MAXDAYS, f'{w}: {days} match days (at most {split.MAXDAYS})')
            if sp and sp.get('weeks'):              # the days' dates ('dd/mm', a year later: 'dd/mm+1'): the weeks
                wk = sp['weeks']
                _need(len(wk) == days, f'{w}.split.weeks: one date per match day ({days})')
                spec['weeks'] = [split.week_of(x) for x in wk]
                _need(spec['weeks'] == sorted(spec['weeks']), f'{w}.split.weeks: in order')
            out.append((pk.world, file, dl, n, spec))
    keys = [x[:3] for x in out]
    _need(len(keys) == len(set(keys)), 'split: one entry per division')
    return out


def tourneys():
    """The tourney packs' competitions for historic.patch (CLASSIC TOURNEYS after the hand-made ones): [{id, names,
    win_points, file, base, stages, pairs, coin}]."""
    out = []
    for pk in packs():
        if pk.kind != 'tourney':
            continue
        for c in pk.comps:
            if c['type'] != 'tourney':
                continue                        # round robins: _tourney_leagues
            t = pk.tourney(c)
            f, base = pk.files[c['clubs']]
            out.append(dict(id=int(c['id'], 16), names=c['names'], win_points=c['win_points'], file=f, base=base,
                            stages=t['stages'], pairs=pk.team_bytes(t['clubs']), coin=t['coin']))
    return out


def file_numbers():
    return sorted(f for pk in packs() + nationals() for _, (f, _) in pk.team_file_items())


def base_of(n):
    """First global number of a pack team file named TEAM.nnn (None if n is not one)."""
    for pk in packs() + nationals():
        if pk.world is not None and ns_stem(pk.world) != 'team':
            continue
        for _, (f, b) in pk.team_file_items():
            if f == n:
                return b
    return None


def worlds():
    """Historic career worlds: {number: [career packs of that world, ENABLED order]}."""
    out = {}
    for pk in packs():
        if pk.world is not None:
            out.setdefault(pk.world, []).append(pk)
    return out


def _first_europe(pk, holders=None):
    """First-season European clubs of a world country per cup: pack.json first_europe, else the league order
    (Champions Cup first, then Cup Winners' Cup, then UEFA Cup). holders ({cup: n}, the world's root pack): it also
    fills the places the holders take from season 2 on."""
    pl, fe = dict(pk.meta.get('europe_places', {})), pk.meta.get('first_europe', {})
    if holders:
        pl = {k: pl.get(k, 0) + holders[k] for k in ('cc', 'cwc', 'uefa')}
    order = iter(sorted(pk.league_clubs, key=lambda k: pk.division[k]))   # top division first, table order
    taken = {c for v in fe.values() for c in v}
    out = {}
    for key in ('cc', 'cwc', 'uefa'):
        if key in fe:
            out[key] = fe[key]
        else:
            out[key] = []
            for _ in range(pl.get(key, 0)):
                c = next(x for x in order if x not in taken)
                taken.add(c)
                out[key].append(c)
    return out


def world_defs():
    """[{n, countries, places, cups: {key: (round bytes, [(file, ordinal)])}, clubs: {key: [(pack, club)]}, tmd}]."""
    import careerworld
    out = []
    for n, pks in sorted(worlds().items()):
        roots = [pk for pk in pks if 'world_cups' in pk.meta]
        _need(len(roots) == 1, f'world {n}: exactly one pack must have world_cups')
        wc = roots[0].meta['world_cups']
        # (S7 struct B: a league's other team file - Serie D, 144 - is a country of its own, walked at the season end
        # right after its league file: seasonEndList / WMAP; never in a continent list, places or coefficients - B2/B3)
        w = {'n': n, 'countries': [f for pk in pks for f in (pk.league_files() if getattr(pk, 'shaped', False) else
                                                             [pk.files[pk.league['clubs']][0]])],
             'places': {}, 'cups': {},
             'clubs': {}, 'tmd': 'WORLD%02d.TMD' % n, 'pool': None}
        w['squad_numbers'] = bool(roots[0].meta.get('squad_numbers'))   # benchnum.py: real numbers on the bench
        if roots[0].meta.get('pool'):                     # its foreign market (worldpool.py): POOLnn.DAT
            src = os.path.join(roots[0].path, roots[0].meta['pool'])
            _need(os.path.getsize(src) == 900 * 58, f'world {n}: pool {src}: 900 records of 58 bytes needed')
            w['pool'] = ('POOL%02d.DAT' % n, src)
        _need(isinstance(wc.get('start_year'), int) and 1900 < wc["start_year"] < 2100,
              f'world {n}: world_cups.start_year (first season, e.g. 1984) is needed')
        w['year'] = wc['start_year']
        nat = [x for x in nationals() if x.world == n]
        _need(len(nat) <= 1, f'world {n}: one national pack at most')
        w['nat'] = nat[0].nat_base() if nat else 0     # 0 = the game's national teams
        w['nations'] = nat[0].nations if nat else {}
        w['natcomp'] = nat[0].competitions() if nat else None
        w['codes'] = {pk.clubs[pk.league_clubs[0]]['country']: pk.files[pk.league['clubs']][0] for pk in pks}
        lpw = any(wc.get(k, {}).get('format') == 'league_phase' for k in ('cc', 'cwc', 'uefa'))
        # the cups' names: world_cups.<cup>.names [long, short] (the game's own when absent); a league-phase world's
        # default = UEFA's official names (English in every language), not the 1996-97 game's
        w['cupnames'] = {}
        for k in ('cc', 'cwc', 'uefa'):
            nm = wc.get(k, {}).get('names') or (UEFA_NAMES[k] if lpw else None)
            if nm:
                _need(len(nm) == 2 and len(nm[0]) <= 30 and len(nm[1]) <= 16,
                      f'world {n}: world_cups.{k}.names = [long (<= 30), short (<= 16)]')
                w['cupnames'][k] = tuple(nm)
        for pk in pks:                          # cseg_93974: the champion, the cup winner, then the top 9's next clubs
            pl = pk.meta.get('europe_places', {})
            if lpw:                             # league-phase world (careerworld.QUAL_ASM): top N, cup winner + next
                _need(pl.get('cc', 0) <= 5 and pl.get('cwc', 0) <= 3 and pl.get('uefa', 0) <= 6 and sum(pl.values()) <= 9,
                      f"{pk.meta['id']}: europe_places at most cc 5, cwc 3, uefa 6, 9 in all (the top 9 of the league)")
                continue
            _need(pl.get('cc', 0) <= 1 and pl.get('cwc', 0) <= 1 and pl.get('uefa', 0) <= 6,
                  f"{pk.meta['id']}: europe_places at most cc 1, cwc 1, uefa 6")
        # holders' places per cup: one each (the game's rule); a league-phase world (2025-26 rules): the Champions
        # League takes its holder and the Europa League winner, the Europa League the Conference League winner
        holders = {'cc': 2, 'cwc': 1, 'uefa': 0} if lpw else {'cc': 1, 'cwc': 1, 'uefa': 1}
        first = {id(pk): _first_europe(pk, holders if pk is roots[0] else None) for pk in pks}
        for key in ('cc', 'cwc', 'uefa'):
            w['places'][key] = [pk.files[pk.league['clubs']][0] for pk in pks
                                for _ in range(pk.meta.get('europe_places', {}).get(key, 0))]
            clubs = [(pk, c) for pk in pks for c in first[id(pk)][key]]
            size = len(clubs)
            _need(size == len(w['places'][key]) + holders[key],
                  f'world {n}: {key}: {size} clubs in the first season, {len(w["places"][key])} places + '
                  f'{holders[key]} holder place(s)')
            if wc.get(key, {}).get('format') == 'league_phase':     # UEFA league phase (lp36): 36 clubs, type 2
                _need(size == 36, f'world {n}: {key}: a league phase has 36 clubs ({size})')
                w['cups'][key] = (careerworld.LP_ROUNDS, [pk.where[c] for pk, c in clubs])
                w['clubs'][key] = clubs
                continue
            _need(2 <= size <= careerworld.MAX[key] and size & (size - 1) == 0,
                  f'world {n}: {key} has {size} clubs (a power of 2, at most {careerworld.MAX[key]})')
            rounds = wc.get(key, {}).get('rounds') or ['two_legs'] * (size.bit_length() - 2) + ['single']
            _need(2 ** len(rounds) == size, f'world {n}: {key}: {len(rounds)} rounds for {size} clubs')
            w['cups'][key] = (bytes(ROUND[x] for x in rounds), [pk.where[c] for pk, c in clubs])
            w['clubs'][key] = clubs
        _need(len({c for key in w['clubs'] for c in w['clubs'][key]}) == sum(len(v) for v in w['clubs'].values()),
              f'world {n}: a club is in two European cups')
        tot = sum(len(v) for v in w['clubs'].values())
        _need(tot <= careerworld.TOTAL_MAX, f'world {n}: {tot} European clubs (at most {careerworld.TOTAL_MAX})')
        # UEFA coefficients (league-phase worlds, uefacoef.py): pack.json uefa_coef = {country: 5 seasons, oldest first;
        # clubs: {club key: coefficient}}
        w['coef'] = {'countries': [], 'clubs': []}
        for pk in pks:
            uc = pk.meta.get('uefa_coef')
            if uc:
                _need(len(uc.get('country', [])) == 5, f"{pk.meta['id']}: uefa_coef.country: 5 seasons")
                w['coef']['countries'].append((pk.files[pk.league['clubs']][0], uc['country']))
                for c, v in uc.get('clubs', {}).items():
                    _need(c in pk.league_clubs, f"{pk.meta['id']}: uefa_coef: {c} is not a league club")
                    w['coef']['clubs'].append((pk.where[c], v))
        sb = {f for pk in pks if getattr(pk, 'shaped', False) for f in pk.league_files()[1:]}
        _need(not sb & ({f for key in w['places'] for f in w['places'][key]} | {f for f, _ in w['coef']['countries']}
                        | set(w['codes'].values())),
              f'world {n}: a league struct B file {sorted(sb)} has European places / coefficients / a country code (B2)')
        out.append(w)
    return out


def world_files():
    """{'WORLDnn.TMD': first-season European clubs of world nn (team-file records, the game sets word +2),
    'POOLnn.DAT': its foreign-market pool when the root pack names one (pack.json 'pool')}."""
    out = {}
    for w in world_defs():
        files = {}
        for pk in packs() + nationals():
            if pk.world == w['n']:
                files.update(pk.team_files())
        recs = []
        for key in ('cc', 'cwc', 'uefa'):
            for pk, c in w['clubs'][key]:
                f, i = pk.where[c]
                recs.append(files[f][2 + i * TEAM_SIZE:2 + (i + 1) * TEAM_SIZE])
        out[w['tmd']] = b''.join(recs)
        if w['pool']:
            import worldpool
            data = open(w['pool'][1], 'rb').read()
            split = worldpool.pool_split(data)          # (clubs of file 190: renumbered as their team file, guests.py)
            out[w['pool'][0]] = split[0] if split else data
    return out


def career_file(n):
    """True for the team files of world career packs: their clubs may reuse 1996-97 European global numbers (a world
    career never loads those files)."""
    return any(pk.world is not None and n in (f for _, (f, _) in pk.team_file_items()) for pk in packs() + nationals())


def shares_base(n):
    """True for the pack files that share their global numbers (only one of them runs in a Season)."""
    return any(pk.files[k][0] == n for pk in packs() for k in pk.meta.get('shared_base_files', []))


HOOK_ASM = '''
season_sel:                             ; replaces `call SelectTeamsFinalMenu` in the season team selector
    push dword [COMP254]
    mov dword [COMP254], SEASON_WORLD
    call SELECT
    pop dword [COMP254]
    ret

cont_check:                             ; ja target of `cmp word [D7], 85`: 97 (classic seasons) is a continent too
    cmp word [D7REG], SEASONS_N
    je CONT_WORLD
    jmp CONT_LAST

euro_slot2:                             ; replaces `mov [A0], eax` before slot 2 is loaded in InitNewSeason
    mov [A0], eax
    pushad
    mov al, [COMPCOUNTRY]
    mov edi, PACK_TAB                   ; per pack with European cups: league file, clubs, 0, 0, map, cup pointers
.p:
    cmp byte [edi], 0xff
    je .ret
    cmp [edi], al
    je .pack
    add edi, 12
    jmp .p
.pack:
    mov esi, [SELTEAMS]
    movzx ecx, word [NUMSEL]
    mov bx, [edi]                       ; bl = league file, bh = its club count
    mov ebp, [edi + 4]
.n:
    test ecx, ecx
    jz .none
    cmp byte [esi + 4], 1               ; computer-controlled
    je .skip
    cmp [esi], bl
    jne .skip
    movzx eax, byte [esi + 1]
    cmp al, bh
    jae .skip
    movzx eax, byte [ebp + eax]         ; 0 = no European cup, else 1-based index into the cup pointers
    test eax, eax
    jnz .found
.skip:
    add esi, 684
    dec ecx
    jmp .n
.found:
    mov edx, [edi + 8]
    mov eax, [edx + eax * 4 - 4]
    mov [A0], eax
.ret:
    popad
    ret
.none:
    popad
    add esp, 4
    jmp SKIP_SLOT2
'''



WMENU_ASM = '''
w_lvl:                                  ; replaces `cmp word [numSelectedTeams], 2` (SelectTeamsFinalMenu shows a
    cmp word [NST], 2                   ; country's leagues at depth 2 only): depth 3 too when the parent list is a
    je .r                               ; world of CLASSIC CAREERS (top of countryStack = WMENU + n)
    cmp word [NST], 1                   ; 4.0.1: depth 1 too for a country (careerworld w_buy: a one-continent
    jne .d3                             ; world's countries in the top list): not a continent 80..85, 97..99 nor
    cmp word [D7REG], WMENU_N           ; a world's list (>= WMENU)
    jae .nz
    cmp word [D7REG], 80
    jb .yes
    cmp word [D7REG], 86
    jb .nz
    cmp word [D7REG], 97
    jb .yes
    cmp word [D7REG], 100
    jb .nz
.yes:
    cmp eax, eax
    ret
.nz:
    or esp, esp
    ret
.d3:
    cmp word [NST], 3                   ; depth 3+: CLASSIC CAREERS > world (> continent (> OTHER NATIONS ...)) >
    jb .r                               ; country, whenever the parent list is one of a world's (id >= WMENU)
    push eax
    mov eax, [CSP]
    cmp byte [eax - 1], WMENU_N
    jb .no
    cmp eax, eax
    pop eax
    ret
.no:
    or esp, esp
    pop eax
.r:
    ret
'''


CAREER_ASM = '''
career_sel:                             ; replaces `call ChooseTeamsDialog` in SelectTeamToManage (career start)
    push dword [COMP254]
    mov dword [COMP254], CAREER_WORLD
    call CHOOSE
    pop dword [COMP254]
    ret
'''


def _level_site(p):
    """(obj1 offset of `cmp word [numSelectedTeams], 2; jnz` in SelectTeamsFinalMenu, numSelectedTeams, countryStackPtr):
    both from PushContinent (mov eax, [countryStackPtr] ... add word [numSelectedTeams], 1; ret)."""
    d1 = p.le.obj_bytes(1)
    pat = rb'\xa1(.{4})\xa3(.{4})\xa0.{4}\x8b\x35\2\x88\x06\xff\x05\2\xa1\2\xa3\1\x66\x83\x05(.{4})\x01\xc3'
    ms = list(re.finditer(pat, d1, re.S))
    assert len(ms) == 1, len(ms)
    push = ms[0].start()
    nst = p.target(1, ms[0].end() - 6)
    csp = p.target(1, push + 1)
    sites = [m.start() for m in re.finditer(rb'\x66\x83\x3d' + re.escape(ms[0].group(3)) + rb'\x02\x0f\x85', d1)]
    assert len(sites) == 1, sites
    assert d1[sites[0] + 8:sites[0] + 10] == b'\x0f\x85'        # the cmp is 8 bytes, the jnz must stay intact
    return sites[0], nst, csp


def _career_site(p):
    """(obj1 offset of `call ChooseTeamsDialog` in SelectTeamToManage, ChooseTeamsDialog): A1 = 0, D2 = 1 (club teams
    only), D3 = D4 = 0, call, ret."""
    import sacups
    d1 = p.le.obj_bytes(1)
    r = sacups.regs(d1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    pat = (rb'\xc7\x05' + pk(r['A0']) + rb'.{4}\xc7\x05' + pk(r['A0'] + 4) + rb'\x00\x00\x00\x00'
           + rb'\x66\xc7\x05' + pk(r['D7'] - 20) + rb'\x01\x00\x66\xc7\x05' + pk(r['D7'] - 16) + rb'\x00\x00'
           + rb'\x66\xc7\x05' + pk(r['D7'] - 12) + rb'\x00\x00\xe8(.{4})\xc3')
    ms = list(re.finditer(pat, d1, re.S))
    assert len(ms) == 1, len(ms)
    site = ms[0].end() - 6
    return site, site + 5 + struct.unpack('<i', ms[0].group(1))[0]


def _hook_sites(p):
    """(site of `mov [A0], eax` before slot 2, skip target, compCountryNumber, selTeamsPtr, g_numSelectedTeams, regs)."""
    import sacups
    d1 = p.le.obj_bytes(1)
    r = sacups.regs(d1)
    a0 = struct.pack('<I', r['A0'])
    a6 = struct.pack('<I', r['A0'] + 24)
    d0 = struct.pack('<I', r['D7'] - 28)
    d1_ = struct.pack('<I', r['D7'] - 24)
    d2_ = struct.pack('<I', r['D7'] - 20)
    pat = (rb'\x8b\x35' + re.escape(a6) + rb'\x8b\x06\xa3' + re.escape(a0) + rb'\x66\xc7\x05' + re.escape(d0) + rb'\x02\x00'
           + rb'\x66\xc7\x05' + re.escape(d1_) + rb'\x00\x00\x66\xc7\x05' + re.escape(d2_) + rb'\x00\x00\xff\x35' + re.escape(a6)
           + rb'\xe8.{4}\x8f\x05' + re.escape(a6) + rb'(?=\x66\xc7\x05.{4}\x00\x00\x66\xc7\x05)')
    ms = list(re.finditer(pat, d1, re.S))
    assert len(ms) == 1, len(ms)
    site = ms[0].start() + 8                                # the `a3 <A0>` (mov [A0], eax)
    assert d1[site] == 0xa3
    c = re.search(rb'\x8a\x46\x02\xa2' + re.escape(struct.pack('<I', r['D7'])) + rb'\xa2(.{4})', d1, re.S)
    t = re.search(rb'\x66\xa1(.{4})\x66\xa3' + re.escape(d0) + rb'\x66\x83\x2d' + re.escape(d0) + rb'\x01\xa1(.{4})\xa3' +
                  re.escape(a0), d1, re.S)
    return (site, ms[0].end(), struct.unpack('<I', c.group(1))[0], struct.unpack('<I', t.group(2))[0],
            struct.unpack('<I', t.group(1))[0], r)


def _league_body(p, lang, area, comp, c, lfile, divs):
    """A league struct: the calendar of the league of country dates_from (or the pack's own 'dates', row 23: fport.
    league_dates), divs [{teams, promoted, relegated, names}]."""
    import sacups
    src_c = c['dates_from']
    gobj, gtab = p.target(2, comp + 4 * src_c)
    lobj, glg = p.target(gobj, gtab)
    lg = p.le.obj_bytes(lobj)[glg:glg + 13]
    assert lg[2] == src_c, lg.hex()
    rel = []
    for dv in divs:
        dn = dv['names'].get(lang) or dv['names']['*']
        rel += [area.add(x.encode('latin1') + b'\0') - sacups.STR_BASE for x in dn]
    import fport
    first, last = fport.league_dates(c) or (lg[3], lg[4])      # (4.3 row 23: the pack's real first / last week)
    hdr = bytes((int(c['id'], 16), 0, lfile, first, last, 9 + 6 * len(divs), 0, 0, 0, len(divs), c['games'],
                 c['win_points'], 0x35))
    return hdr + b''.join(bytes((dv['teams'], dv['promoted'], 0, dv['relegated'], 0, 0)) for dv in divs) \
        + b'\0' + struct.pack(f'<{len(rel)}I', *rel)


def _tourney_leagues(p, lang, area, at, env):
    """Tourney packs' round robins (3.2): a league struct each, its team file a country of its own (record =
    CLASSIC TOURNEYS, team count closed by the next file's base). Returns (cave end, [league offsets])."""
    import countries
    import historic
    d2, ct, tcn, comp, fx2 = env
    out = []
    name = historic.NAMES[lang]
    rec = None
    for pk in packs():
        if pk.kind != 'tourney':
            continue
        for c in pk.comps:
            if c['type'] != 'league':
                continue
            f, base = pk.files[c['clubs']]
            n = pk.count[c['clubs']]
            _need(ct + 4 * f not in fx2 and ct + 4 * (f + 1) not in fx2, f"{pk.meta['id']}: country {f} or {f + 1} is used")
            if rec is None:
                rec = area.add(bytes((countries.CONTINENT['europe'],)) + name + b'\0' + name + b'\0')
            p.add_ptr(2, ct + 4 * f, 2, rec)
            p.put(2, tcn + 2 * f, struct.pack('<H', base))
            p.put(2, tcn + 2 * (f + 1), struct.pack('<H', base + n))     # a league = every club of its country
            names = c['names'].get(lang) or c['names']['*']
            body = _league_body(p, lang, area, comp, c, f, [{'teams': n, 'promoted': 0, 'relegated': 0,
                                                             'names': {'*': names}}])
            p.put(1, at, body)
            out.append(at)
            pk.log(f"exe: tourney league {names[0]} id {c['id']} @ obj1+{at:#x}, {n} clubs, file {f}")
            at = (at + len(body) + 3) & ~3
    return at, out


POOL_IDS = range(190, 200)              # pseudo-countries of the worlds' foreign-market pools (worldpool.py): no world file
NS = {}                                 # several worlds: world -> {country number: {'ct': (obj, off), 'comp': (obj, off),
NS_INFO = {}                            # 'tcn': base}} (its namespace); NS_INFO: where patch() put the tables (ns_emit)
TCN_ROLE = {}                           # (world, country) -> (role, value, pack id) of its teamsCountryNumbers row: role
                                        # 'base' (an own-base file), 'closing' (the entry after a pack's last own file),
                                        # 'shared' (a shared-base file)


def _tcn(p, env, w, n, val, role, who):
    """a teamsCountryNumbers row, independent of the pack order (MC 13/11, Shaved's S7 find: Albania's closing
    tcn[144] = 1062 overwrote the shaped Serie D's base 192 because ALB comes after ITA in the world's file list).
    The game reads the table only in SetTeamGlobalNumbers (global = tcn[byte 0] + byte 1; ref/swos.asm, its one xref),
    so a row's BASE is what matters: an own base always wins, a closing entry (the row after a pack's last own file)
    never overwrites a base, two different own bases on one row are refused. A shared-base file overwrites as before."""
    k = (w, n)
    old = TCN_ROLE.get(k)
    if old and role == 'base' and old[0] == 'base' and old[1] != val:
        _need(False, f'world {w}: teamsCountryNumbers[{n}] is the base {old[1]} of {old[2]} and {val} of {who}')
    if old and role == 'closing' and old[0] in ('base', 'shared'):
        return                                  # (a base already there: the closing entry yields)
    TCN_ROLE[k] = (role, val, who)
    _tab(p, env, w, 'tcn', n, val)


def _tab(p, env, w, kind, n, *val):
    """A country entry (kind 'ct' / 'comp' = countriesTable / competitionsTable pointer, 'tcn' = teamsCountryNumbers
    word): written into the exe, or with several worlds into world w's namespace (ns_emit writes them)."""
    d2, ct, tcn, comp, fx2 = env
    if w is None or not multi_ns():
        if kind == 'tcn':
            p.put(2, tcn + 2 * n, struct.pack('<H', val[0]))
        else:
            p.add_ptr(2, (ct if kind == 'ct' else comp) + 4 * n, *val)
        return
    import guests
    _need(n < 252 and n not in (SEASONS, CAREERS, 99) and not WMENU <= n <= WMENU + 9 and
          (n not in POOL_IDS or (n in guests.files() and w == guests.world() and kind in ('ct', 'tcn'))),
          f'world {w}: country {n} is a menu id or a pool pseudo-country')   # (191..194: the guest files, guests.py)
    row = NS.setdefault(w, {}).setdefault(n, {})
    _need(kind == 'tcn' or kind not in row, f'world {w}: country {n} is already used')
    row[kind] = val[0] if kind == 'tcn' else val


def _has_fix(p, objn, off):
    try:
        p.target(objn, off)
        return True
    except AssertionError:
        return False


def ns_emit(p):
    """Several worlds (after every other patch, before save): per world a row per namespace number (countriesTable
    and competitionsTable entries as obj-tagged offsets: bit 30 = obj1, bit 31 = obj2, 0 = none; teamsCountryNumbers
    word) = its own entry, else the build's global one; the base world's rows into the static tables."""
    if not NS_INFO:
        return
    ct, tcn, comp, nums = NS_INFO['ct'], NS_INFO['tcn'], NS_INFO['comp'], NS_INFO['numbers']

    def cur(off):
        if _has_fix(p, 2, off):
            obj, t = p.target(2, off)
            assert obj in (1, 2) and t < 1 << 30
            return obj << 30 | t
        assert bytes(p.get(2, off, 4)) == bytes(4), hex(off)
        return 0
    glob = {n: (cur(ct + 4 * n), cur(comp + 4 * n), struct.unpack('<H', bytes(p.get(2, tcn + 2 * n, 2)))[0]) for n in nums}
    p.put(1, NS_INFO['list_at'], bytes(nums))
    for w, at in NS_INFO['rows_at'].items():
        p.add_ptr(1, NS_INFO['wt_at'] + 4 * w, 1, at)
        rows = b''
        for n in nums:
            r, (gct, gcomp, gtcn) = NS[w].get(n, {}), glob[n]
            for kind, g in (('ct', gct), ('comp', gcomp)):
                _need(kind not in r or g == 0, f'world {w}: country {n} is also a global {kind} entry')
            rows += struct.pack('<IIH', r['ct'][0] << 30 | r['ct'][1] if 'ct' in r else gct,
                                r['comp'][0] << 30 | r['comp'][1] if 'comp' in r else gcomp, r.get('tcn', gtcn))
        p.put(1, at, rows)
    for n, r in NS[ns_base()].items():            # the static tables = the base world's namespace
        for kind, tab in (('ct', ct), ('comp', comp)):
            if kind in r:
                p.add_ptr(2, tab + 4 * n, *r[kind])
        if 'tcn' in r:
            p.put(2, tcn + 2 * n, struct.pack('<H', r['tcn']))
    print(f"exe: country namespaces of worlds {sorted(NS)}: {len(nums)} numbers ({nums[0]}..{nums[-1]}), "
          f"base world {ns_base()}, rows @ obj1+{min(NS_INFO['rows_at'].values()):#x}")


def _patch_pack(pk, p, lang, area, at, env):
    """One pack: country entries, competition structs, country table. Returns (cave end, info for the shared part)."""
    import countries
    import sacups
    d2, ct, tcn, comp, fx2 = env
    m = pk.meta
    lfile, _ = pk.files[pk.league['clubs']]
    button = m.get('button_names', {}).get(lang) or m['button']      # button_names: the country name per language
    rec = area.add(bytes((countries.CONTINENT[m['continent']],)) + button.encode('latin1') + b'\0'
                   + button.encode('latin1') + b'\0')
    # every pack file is a country entry (a club's country is never null); bases in teamsCountryNumbers; the entry
    # after the last own-base file is a closing filler (never read: _tcn lets any base win over it); shared-base files
    # last
    own = sorted(v for _, v in pk.team_file_items() if not shares_base(v[0]))
    for f, base in own + sorted(v for _, v in pk.team_file_items() if shares_base(v[0])):
        _need(ct + 4 * f not in fx2 and comp + 4 * f not in fx2, f'{pk.meta["id"]}: country {f} is already used')
        _tab(p, env, pk.world, 'ct', f, 2, rec)
        _tcn(p, env, pk.world, f, globnum.base(pk, f), 'shared' if shares_base(f) else 'base',
             pk.meta['id'])                                            # (S7-G: a split file's run 1)
        if (f, base) == own[-1]:
            _tcn(p, env, pk.world, f + 1, sum(globnum.runs_of(pk, f)[-1]), 'closing', pk.meta['id'])

    ptr = {}
    for c in pk.comps:
        names = c['names'].get(lang) or c['names']['*']
        if c['type'] == 'league':
            body = _league_body(p, lang, area, comp, c, lfile, pk.struct_divisions(lfile))
        elif c['type'] == 'state':                      # a state championship (statecup.py: slot 1 by the club's state)
            import statecup
            sp = pk.state(c)
            rel = [area.add(x.encode('latin1') + b'\0') - sacups.STR_BASE for x in names]
            cc = bytes(d2[sacups.unique(d2, sacups.EUROCUP_HDR):][:0x27])
            body = statecup.contest_bytes(cc, int(c['id'], 16), lfile, sp['months'], sp['meetings'], sp['points'],
                                          sp['stages'], sp['stage_bytes'], sp['clubs'], struct.pack('<II', *rel))
            statecup.set_struct(pk.world, int(c['id'], 16), (1, at), first=tuple(sp['clubs'][0]))
        else:
            br = pk.bracket(c)
            rounds = bytes(ROUND[x] for x in c['rounds'])
            if c['layout'] == 'national':
                lo = d2.find(AU_CUP_SIG)
                assert lo >= 0 and d2.count(AU_CUP_SIG) == 1
                h = bytearray(d2[lo:lo + 14])
                assert h[7] == 0 and h[5] == 0 and d2[lo + 14 + 5] == 0
                gobj, gtab = p.target(2, comp + 4 * c['dates_from'])
                gd = p.le.obj_bytes(gobj)
                k = 8
                while struct.unpack_from('<i', gd, gtab + k - 4)[0] != -2:
                    k += 4
                cobj, gcup = p.target(gobj, gtab + k)
                gc = p.le.obj_bytes(cobj)[gcup:gcup + 5]
                h[2], h[3], h[4] = lfile, gc[3], gc[4]
                h[13] = c.get('first_round', 1)  # first round name: PRIMO TURNO (the Australian cup's 2 = SECONDO TURNO:
                                                # the round name = round + [5Bh] - 1 unless quarter / semi / final);
                                                # a cup taken up later (EFL Cup from its 4th round): first_round 4
            else:
                h = bytearray(d2[sacups.unique(d2, sacups.CWC_HDR):][:14])
            h[0], h[10] = int(c['id'], 16), len(br['clubs'])
            h += rounds + b'\0'
            h[5] = len(h) - 5
            h[7] = len(h) + 8 - 7
            rel = [area.add(s.encode('latin1') + b'\0') - sacups.STR_BASE for s in names]
            body = bytes(h) + struct.pack('<II', *rel) + pk.team_bytes(br['clubs'])
        ptr[c['key']] = at
        if c['type'] == 'league' and pk.world is not None:
            LEAGUE_AT[(pk.world, lfile)] = at            # (dplay: a world's leagues share one contest id)
        p.put(1, at, body)
        at = (at + len(body) + 3) & ~3

    s = m['season']
    europe = [c['key'] for c in pk.comps if c['type'] == 'cup' and c['key'] != s.get('cup')]
    p.add_ptr(1, at, 1, ptr[s['league']])       # [league, -2, cup, <European cup>, -1]: slot 2 swapped by euro_slot2
    p.put(1, at + 4, struct.pack('<i', -2))     # no national cup (Italy 1947-48): [league, -2, -1], like Costa Rica
    table = at
    at += 8
    states = [c['key'] for c in pk.comps if c['type'] == 'state']
    if states:                                  # state championships: [league, -2, a state (statecup's cup 1: the
        p.add_ptr(1, at, 1, ptr[states[0]])     # club's own state at the slot-1 set-up), national cup, -1]
        at += 4
    if s.get('cup'):
        p.add_ptr(1, at, 1, ptr[s['cup']])
        at += 4
    if s.get('europe'):
        p.add_ptr(1, at, 1, ptr[s['europe_placeholder']])
        at += 4
    elif s.get('league_cup'):                   # [league, -2, cup, league cup, -1]
        p.add_ptr(1, at, 1, ptr[s['league_cup']])
        at += 4
    p.put(1, at, struct.pack('<i', -1))
    at += 4
    _tab(p, env, pk.world, 'comp', lfile, 1, table)
    lg = next(c for c in pk.comps if c['key'] == s['league'])
    for fb in pk.league_files()[1:] if getattr(pk, 'shaped', False) else []:
        # S7 struct B (MC 11/11 §3 (a)): the league's other team file is a club country of its own -
        # competitionsTable[fb] = [its struct (byte 2 = fb, local divisions), -2, -1]; the same contest id (a world's
        # leagues share one); countriesTable / teamsCountryNumbers above (every pack file); seasonEndList: world_defs
        _need(pk.world is not None, f"{m['id']}: a league over two team files outside a career world")
        body = _league_body(p, lang, area, comp, lg, fb, pk.struct_divisions(fb))
        p.put(1, at, body)
        LEAGUE_AT[(pk.world, fb)] = at
        sb = at
        at = (at + len(body) + 3) & ~3
        p.add_ptr(1, at, 1, sb)
        p.put(1, at + 4, struct.pack('<ii', -2, -1))
        _tab(p, env, pk.world, 'comp', fb, 1, at)
        pk.log(f"exe: S7 struct B: country {fb}, league struct @ obj1+{sb:#x} ({len(pk.struct_divs(fb))} divisions "
               f"{[dv['teams'] for dv in pk.struct_divisions(fb)]}), table @ obj1+{at:#x}")
        at += 12
    emap = bytearray(len(pk.league_clubs))
    for club, cup in s.get('europe', {}).items():
        emap[pk.league_clubs.index(club)] = europe.index(cup) + 1
    pk.log(f"exe: country {lfile}, " + ', '.join(f"{c['key']} id {c['id']} @ obj1+{ptr[c['key']]:#x}" for c in pk.comps))
    info = dict(kind=pk.kind, file=lfile, n=len(pk.league_clubs), emap=bytes(emap) if s.get('europe') else None,
                cups=[ptr[k] for k in europe], classic=[ptr[c['key']] for c in pk.comps if c.get('classic_tourney')])
    return at, info


def odd_leagues(p):
    """Allow leagues with an odd number of clubs (Italy 1947-48: 21). The league setup of Season/Career traps with
    `test byte [esi+ebx+0Dh], 1; jz ok; int 3; jmp $` (+0Dh = the division's club count, ebx = division * 6), but the
    league engine handles odd sizes (DIY leagues, World Cup 1982 groups of 3: one club rests each round, like
    historic.odd_groups). The jz becomes jmp."""
    d1 = p.le.obj_bytes(1)
    ms = list(re.finditer(rb'\x0f\xb7\x1d[\s\S]{4}\xf6\x44\x1e\x0d\x01\x74\x03\xcc\xeb\xfe', d1))
    assert len(ms) == 1, len(ms)
    p.put(1, ms[0].end() - 5, b'\xeb')
    print(f'exe: odd league sizes allowed (trap obj1+{ms[0].end() - 3:#x})')
    import oddtables                   # the game's odd pair tables are no rounds (a club twice on some days)
    oddtables.patch(p)


def patch(p, lang, area, cave):
    """Every enabled pack into the exe (countries, competitions), then the shared part: CLASSIC SEASONS button with one
    country per pack, season_sel / cont_check / euro_slot2 hook with the packs' European-cup tables.
    Returns (cave end, obj1 offsets of the leagues that are also classic tourneys)."""
    # (42-n7reg's guard 'a league over two team files has no exe side yet' dropped: 42-s7ctry's struct B is that exe side)
    import countries
    import historic
    import nasmcave
    import sacups
    ct, tcn, _, _ = countries.tables(p)
    comp = countries.COMP[0]
    NS.clear()                                 # (several worlds: this exe's namespaces; a release builds 8 exes in one run)
    TCN_ROLE.clear()
    NS_INFO.clear()
    W0_IDS.clear()
    env = (p.le.obj_bytes(2), ct, tcn, comp, {f[1] for f in p.le.fixups() if f[0] == 2})
    ids = {}                                   # a league id may be shared by the packs of one career world, and
    for pk in packs():                         # every world has its own ids (worlds never run together: their cups'
        for c in pk.comps:                     # fixed draws are filtered by the career's world byte, world_draws)
            owner = ('world', pk.world) if pk.world is not None and c['type'] == 'league' else ('pack', pk.meta['id'])
            scope = pk.world                   # None = seasons / tourneys / no-world careers: unique in the build
            users = ids.setdefault(c['id'], {})
            _need(all(s2 is not None and scope is not None and s2 != scope or o == owner for s2, o in users.items())
                  and users.get(scope, owner) == owner, f"contest id {c['id']} used twice")
            users[scope] = owner
            _need(int(c['id'], 16) not in RESERVED_IDS | (WORLD0_IDS if pk.world is None else set()),
                  f"contest id {c['id']} is used by the mod")
    at, infos = cave, []
    cat = CAREER_DATA[0]                       # career packs: own obj1 pages (a world of 30 countries needs ~5 KB)
    for pk in packs():
        if pk.kind == 'tourney':                # historic.patch: CLASSIC TOURNEYS
            continue
        if pk.world is not None:
            cat, info = _patch_pack(pk, p, lang, area, cat, env)
        else:
            at, info = _patch_pack(pk, p, lang, area, at, env)
        infos.append(info)
    for nk in nationals():                      # 5.0 NT (D2 = G1'): explicit NT bases -> the world's teamsCountryNumbers[80..85] (the records
        nt = sorted((nk.as_file[f], base, nk.count.get(key, 0)) for key, (f, base) in nk.files.items() if base >= 2409)
        if nt:                                  # say 'as' 80..85: global = tcn[as] + ordinal) and the closing row 86 = the end, so base +
            for a, base, _ in nt:               # ordinal and count = tcn[n + 1] - tcn[n] both hold; the 1996-97 / 1984-85 worlds: no NT
                _tcn(p, env, nk.world, a, base, 'base', nk.meta['id'])   # pack with a base >= 2409, nothing here
            _tcn(p, env, nk.world, 86, nt[-1][1] + nt[-1][2], 'closing', nk.meta['id'])
        infos.append(info)
    import guests
    if guests.files():                          # the guest clubs' files (guests.py): a country label, a global base
        bases = guests.alloc()                  # each - no country / league entry
        for n in guests.files():
            cont, names = guests.LABELS[n]
            label = names.get(lang) or names['*']
            rec = area.add(bytes((countries.CONTINENT[cont],)) + label + b'\0' + label + b'\0')
            _need(env[1] + 4 * n not in env[4], f'guests: country {n} is already used')
            _tab(p, env, guests.world(), 'ct', n, 2, rec)
            _tab(p, env, guests.world(), 'tcn', n, bases[n])
    if multi_ns():                              # several worlds: their namespaces' rows (filled by ns_emit)
        nums = sorted(set().union(*NS.values()))
        NS_INFO.update(ct=ct, tcn=tcn, comp=comp, numbers=nums, list_at=cat, rows_at={})
        cat = (cat + len(nums) + 3) & ~3
        NS_INFO['wt_at'] = cat                  # dd per world number: its rows (0 = not in the build)
        cat += 4 * (max(worlds()) + 1)
        for w in sorted(NS):
            NS_INFO['rows_at'][w] = cat
            cat += 10 * len(nums)
        cat = (cat + 3) & ~3
    if cat is not None:
        _need(cat <= CAREER_DATA[0] + 0x1000 * career_data_pages(), f'career packs overflow their pages ({cat:#x})')
    at, tleagues = _tourney_leagues(p, lang, area, at, env)
    if any(dv['teams'] % 2 for pk in packs() for dv in pk.divisions()) or \
            any(pk.count[c['clubs']] % 2 for pk in packs() if pk.kind == 'tourney' for c in pk.comps if c['type'] == 'league') or \
            any(len(rd.get('members') or []) % 2 and len(rd['members']) >= 5 for pk in packs() if pk.league
                for po in pk.league.get('ko_playoffs') or [] for rd in po.get('rounds') or [] if 'group' in rd):
        odd_leagues(p)                  # (4.0.1: a played group of an odd size >= 5 - New Zealand's championship of
                                        # 11 as the game's type 2 - uses the same pair tables: real rounds with a rest)

    # Season: CLASSIC SEASONS after the continents (pseudo-continent 97: [-1] + the pack countries + FF; the game reads a
    # country list only for 80..85, so that check also accepts 97). The season selector runs on a world table
    # [worldCup, -1] + continents + 97, swapped in like historic.hist_preset.
    fx2 = env[4]
    assert ct + 4 * SEASONS not in fx2 and comp + 4 * SEASONS not in fx2
    srec = area.add(bytes((countries.CONTINENT['europe'],)) + SEASONS_NAMES[lang] + b'\0' + SEASONS_NAMES[lang] + b'\0')
    SEASONS_REC[0] = srec
    p.add_ptr(2, ct + 4 * SEASONS, 2, srec)
    stab = at
    lst = struct.pack('<i', -1) + bytes(i['file'] for i in infos if i['kind'] == 'season') + b'\xff'
    p.put(1, at, lst)
    at = (at + len(lst) + 3) & ~3
    p.add_ptr(2, comp + 4 * SEASONS, 1, stab)
    wobj, world = p.target(2, comp + 4 * 254)
    wd = p.le.obj_bytes(wobj)
    conts = wd[world + 8:wd.index(b'\xff', world + 8)]
    sworld = at
    p.add_ptr(1, at, *p.target(wobj, world))
    p.put(1, at + 4, b'\xff' * 4 + conts + bytes((SEASONS, 0xff)))
    at = (at + 8 + len(conts) + 2 + 3) & ~3
    careers = [i['file'] for i in infos if i['kind'] == 'career']
    wmenus = []
    if careers:                                 # career team selector: CLASSIC CAREERS (98) after the continents
        assert ct + 4 * CAREERS not in fx2 and comp + 4 * CAREERS not in fx2
        crec = area.add(bytes((countries.CONTINENT['europe'],)) + CAREERS_NAMES[lang] + b'\0' + CAREERS_NAMES[lang] + b'\0')
        CAREERS_REC[0] = crec
        p.add_ptr(2, ct + 4 * CAREERS, 2, crec)
        entries = []                            # a world = one entry (WMENU + n) listing its countries; packs of no
        for pk, i in zip([q for q in packs() if q.kind != 'tourney'], infos):   # world stay countries of the list
                                                # (infos skips the tourney packs: a plain zip listed ALBANIA, 3.0-4.0)
            if i['kind'] != 'career':
                continue
            if pk.world is None:
                entries.append(i['file'])
            elif WMENU + pk.world not in entries:
                entries.append(WMENU + pk.world)
        for n, pks in sorted(worlds().items()):
            wid = WMENU + n
            _need(wid < 252 and ct + 4 * wid not in fx2 and comp + 4 * wid not in fx2, f'world {n}: menu id {wid} is used')
            root = [pk for pk in pks if 'world_cups' in pk.meta][0].meta['world_cups']
            name = root.get('name', f"{root['start_year']}-{(root['start_year'] + 1) % 100:02d}")
            name = (name.get(lang) or name.get('*') or next(iter(name.values()))) if isinstance(name, dict) else name
            name = name.upper().encode('latin1')
            _need(len(name) <= 20, f'world {n}: world_cups.name longer than 20 characters')
            rec = area.add(bytes((countries.CONTINENT['europe'],)) + name + b'\0' + name + b'\0')
            p.add_ptr(2, ct + 4 * wid, 2, rec)
            wconts = {}                          # several continents: the world entry lists them (continent menu
            for pk in pks:                      # ids from 251 down; names = the game's continents)
                wconts.setdefault(pk.meta.get('continent', 'europe'), []).append(pk.files[pk.league['clubs']][0])
            if len(wconts) > 1:
                ids, cid = [], 251
                # a continent of more than WCONT_MAX countries (a longer list exits to DOS): its list holds the first
                # WCONT_MAX - 1 (pack order = the UEFA ranking for Europe) and an OTHER NATIONS entry, a list of the
                # rest (chained again if needed). Davide 2026-10-16: one list per continent + ALTRE NAZIONI.
                def take_id():
                    nonlocal cid
                    while ct + 4 * cid in fx2 or comp + 4 * cid in fx2 or cid in wmenus or any(
                            cid == e[0] for v in WCONT_IDS.values() for e in v) or cid in [e[0] for e in ids] or \
                            any(cid in v for v in NS.values()):     # (a global id: no world may use it)
                        cid -= 1
                    _need(cid > WMENU + max(worlds()), f'world {n}: no free continent menu id')
                    cid -= 1
                    return cid + 1

                def put_list(lid, entries):
                    nonlocal at
                    cl = struct.pack('<i', -1) + bytes(entries) + b'\xff'
                    p.put(1, at, cl)
                    p.add_ptr(2, comp + 4 * lid, 1, at)
                    at = (at + len(cl) + 3) & ~3
                for c in sorted(wconts, key=CONT_ORDER.index):
                    files, lid, top = wconts[c], take_id(), True
                    WCONT_KEY[lid] = c
                    p.add_ptr(2, ct + 4 * lid, *p.target(2, ct + 4 * CONT_NAT[c]))
                    while True:
                        if len(files) <= WCONT_MAX:
                            put_list(lid, files)
                            ids.append((lid, files, top))
                            break
                        more = take_id()
                        oname = OTHER_NAMES[lang]
                        p.add_ptr(2, ct + 4 * more, 2, area.add(bytes((countries.CONTINENT[c],)) + oname + b'\0'
                                                                + oname + b'\0'))
                        put_list(lid, files[:WCONT_MAX - 1] + [more])
                        ids.append((lid, files[:WCONT_MAX - 1], top))
                        files, lid, top = files[WCONT_MAX - 1:], more, False
                WCONT_IDS[n] = ids
                wl = struct.pack('<i', -1) + bytes(x for x, _, top in ids if top) + b'\xff'
            else:
                wl = struct.pack('<i', -1) + bytes(pk.files[pk.league['clubs']][0] for pk in pks) + b'\xff'
            p.put(1, at, wl)
            p.add_ptr(2, comp + 4 * wid, 1, at)
            at = (at + len(wl) + 3) & ~3
            wmenus.append(wid)
        if worlds():                            # W-modes M2: the 1996-97 game as a world (WMENU + 0) for the friendly /
            _need(ct + 4 * WMENU not in fx2 and comp + 4 * WMENU not in fx2, f'world 0: menu id {WMENU} is used')
            name = WORLD0_NAMES[lang]           # DIY pickers' STORICO box (swe.c); its continents are proxies (from
            p.add_ptr(2, ct + 4 * WMENU, 2, area.add(bytes((countries.CONTINENT['europe'],)) + name + b'\0' + name
                                                      + b'\0'))
            ids, cid = [], 251                  # 251 down, as a world's): w_lvl shows a country's leagues at depth 3+
            used = {e[0] for v in WCONT_IDS.values() for e in v}   # only under a list id >= WMENU
            for c in conts:
                while ct + 4 * cid in fx2 or comp + 4 * cid in fx2 or cid in used or cid in ids or \
                        any(cid in v for v in NS.values()):
                    cid -= 1
                _need(cid > WMENU + max(worlds()), 'world 0: no free continent menu id')
                ids.append(cid)
                p.add_ptr(2, ct + 4 * cid, *p.target(2, ct + 4 * c))
            W0_IDS[:] = list(zip(ids, conts))    # (their records: swe.py copies the game's, last - later patches
                                                 # add to them, cafcups.intl_list)
            wl = struct.pack('<i', -1) + bytes(ids) + b'\xff'
            p.put(1, at, wl)
            p.add_ptr(2, comp + 4 * WMENU, 1, at)
            at = (at + len(wl) + 3) & ~3
            wmenus.append(WMENU)
        lst = struct.pack('<i', -1) + bytes(entries) + b'\xff'
        p.put(1, at, lst)
        p.add_ptr(2, comp + 4 * CAREERS, 1, at)
        at = (at + len(lst) + 3) & ~3
        cworld = at
        p.add_ptr(1, at, *p.target(wobj, world))
        p.put(1, at + 4, b'\xff' * 4 + conts + bytes((CAREERS, 0xff, 0xff)))   # (W-modes M2: a spare byte, swe.c
        at = (at + 8 + len(conts) + 3 + 3) & ~3                              # lists MONDO 2026-27 next to the box)
    d1 = p.le.obj_bytes(1)
    d7 = sacups.regs(d1)['D7']                  # continent range check: cmp word [D7], 85; ja last -> ja cont_check
    ms = [x.start() for x in re.finditer(rb'\x66\x83\x3d' + re.escape(struct.pack('<I', d7)) + rb'\x55\x0f\x87', d1)]
    assert len(ms) == 1, ms
    ja = ms[0] + 8
    last = ja + 6 + struct.unpack_from('<i', d1, ja + 2)[0]

    _, season_call, select = historic._calls(p)
    site, skip, comp_cn, sel, num, r = _hook_sites(p)
    symbols = {'COMP254': (2, comp + 4 * 254), 'SEASON_WORLD': (1, sworld), 'SELECT': (1, select),
               'D7REG': (2, d7), 'SEASONS_N': (0, SEASONS), 'CONT_WORLD': (1, ja + 6), 'CONT_LAST': (1, last),
               'A0': (2, r['A0']), 'COMPCOUNTRY': (2, comp_cn), 'SELTEAMS': (2, sel), 'NUMSEL': (2, num),
               'SKIP_SLOT2': (1, skip)}
    src = HOOK_ASM
    if careers:
        site_c, choose = _career_site(p)
        symbols.update({'CAREER_WORLD': (1, cworld), 'CHOOSE': (1, choose), 'CAREERS_N': (0, CAREERS)})
        src = nasmcave.sub(src, 'cont_check:', 'cont_check:\n    cmp word [D7REG], CAREERS_N\n    je CONT_WORLD') + CAREER_ASM
        if worlds():                                      # careerworld.WCONT: the running world's continent
            src = nasmcave.sub(src, 'cont_check:', 'cont_check:\n    cmp word [D7REG], 99\n    je CONT_WORLD')
        for wid in wmenus:                                # the worlds of the CLASSIC CAREERS list
            src = nasmcave.sub(src, 'cont_check:', f'cont_check:\n    cmp word [D7REG], {wid}\n    je CONT_WORLD')
        for ids in WCONT_IDS.values():                    # a world's continents and OTHER NATIONS lists
            for cid, _, _ in ids:
                src = nasmcave.sub(src, 'cont_check:', f'cont_check:\n    cmp word [D7REG], {cid}\n    je CONT_WORLD')
        for cid, _ in W0_IDS:                             # (W-modes M2) the 1996-97 world's continent proxies
            src = nasmcave.sub(src, 'cont_check:', f'cont_check:\n    cmp word [D7REG], {cid}\n    je CONT_WORLD')
        if wmenus:
            lvl, nst, csp = _level_site(p)
            symbols.update({'NST': nst, 'CSP': csp, 'WMENU_N': (0, WMENU)})
            src += WMENU_ASM
            src = nasmcave.sub(src, 'cont_check:', 'cont_check:\n    call inst_stub')   # 4.0.1: a world's files checked
            src += 'inst_stub:\n    ret\n    nop\n    nop\n    nop\n    nop\n'   # before its list (instcheck.place:
                                                                            # jmp to the check; last sub: first)
    tab = ['align 4', 'PACK_TAB:']
    data = []
    for k, i in enumerate(x for x in infos if x['emap']):
        tab.append(f"    db {i['file']}, {i['n']}, 0, 0")
        tab.append(f'    dd PACK_MAP_{k}, PACK_CUPS_{k}')
        data.append(f'PACK_CUPS_{k}: dd ' + ', '.join(f'CUP_{k}_{j}' for j in range(len(i['cups']))))
        data.append(f'PACK_MAP_{k}: db ' + ', '.join(map(str, i['emap'])))
        for j, c in enumerate(i['cups']):
            symbols[f'CUP_{k}_{j}'] = (1, c)
    src += '\n'.join(tab + ['    db 0xff', 'align 4'] + data) + '\n'
    code, fix = nasmcave.assemble(src, at, symbols)
    labels = nasmcave.labels(src, at, symbols)
    p.put(1, at, code)
    for off, tobj, toff in fix:
        p.add_ptr(1, at + off, tobj, toff)
    p.put(1, season_call + 1, struct.pack('<i', labels['season_sel'] - (season_call + 5)))
    p.put(1, ja + 2, struct.pack('<i', labels['cont_check'] - (ja + 6)))
    INST_STUB[0] = labels.get('inst_stub')
    if careers:
        p.put(1, site_c + 1, struct.pack('<i', labels['career_sel'] - (site_c + 5)))
    if wmenus:
        p.remove(1, lvl + 3)                              # the cmp's address operand
        p.put(1, lvl, b'\xe8' + struct.pack('<i', labels['w_lvl'] - (lvl + 5)) + b'\x90' * 3)   # the cmp is 8 bytes; keep the jnz
    p.remove(1, site + 1)                                # `mov [A0], eax`: drop the fixup of its address operand
    p.put(1, site, b'\xe8' + struct.pack('<i', labels['euro_slot2'] - (site + 5)))
    at = (at + len(code) + 3) & ~3
    if worlds():                                          # career packs M2: historic career worlds
        import careerworld
        cave = CAREER_CAVE[0]
        careerworld.LANG[0] = lang
        if multi_ns():
            careerworld.NS['info'] = dict(NS_INFO, files={n: ns_files(n) for n in worlds()}, base=ns_base(),
                                          stems={n: ns_stem(n) for n in worlds()}, cworld=cworld, wmenu=WMENU)
        import sacups
        wd = world_defs()
        for w in wd:                                       # the European cups' own names (official ones in a
            w['cupnames'] = {k: tuple(area.add(x.encode('latin1') + b'\0') - sacups.STR_BASE for x in _cal_short(names))
                             for k, names in w['cupnames'].items()}   # league-phase world): long, short (calendar)
        end = careerworld.patch(p, wd, cave, nasmcave, comp, ct, (2, CAREERS_REC[0]))
        _need(end <= cave + CAREER_CAVE_SIZE, f'career world code overflows its pages ({end:#x})')
    return at, [x for i in infos for x in i['classic']] + tleagues



def main(argv):
    if len(argv) >= 2 and argv[0] == 'check':
        try:
            pks = [Pack(x) for x in argv[1:]]
            for pk in pks:
                print(f"== {pk.meta['id']} ({pk.kind})")
                for c in pk.comps:
                    if c['type'] == 'league' and pk.kind == 'tourney':
                        print(f"{c['key']}: round robin, {pk.round_robin(c)} clubs, "
                              f"{'home and away' if c['games'] == 2 else 'one match per pair'}")
                        continue
                    if c['type'] == 'tourney':
                        t = pk.tourney(c)
                        print(f"{c['key']}: tourney, {len(t['clubs'])} teams, stages "
                              f"{' > '.join(str(x.get('teams', 2)) + ' ' + x['type'] for x in c['stages'])}, "
                              f"{'replays + coin toss' if t['coin'] else 'no replays'}")
                        continue
                    if c['type'] == 'state':
                        sp = pk.state(c)
                        print(f"{c['key']}: state championship (id {c['id']}), {len(sp['clubs'])} clubs, stages "
                              f"{' > '.join(f'{g} x {n}' if g else f'{n} knockout' for g, n, _ in sp['stages'])}"
                              + (f", fixed calendar {sp['fixture'][2]} days" if sp['fixture'] else ''))
                        continue
                    n = len(pk.league_clubs) if c['type'] == 'league' else len(pk.bracket(c)['clubs'])
                    print(f"{c['key']}: {c['type']}, {n} clubs")
                short = [k for k, v in pk.players.items() if len(v) < 16 and pk.kind != 'tourney']
                print(f'{len(pk.clubs)} clubs, {sum(map(len, pk.players.values()))} players; under 16 players (fillers): {short}')
            packs.cache = pks                   # several career packs = a world: check it as a whole
            for w in world_defs():
                print(f"== world {w['n']}: from {w['year']}, countries {w['countries']}")
                for key in ('cc', 'cwc', 'uefa'):
                    print(f"{key}: {len(w['cups'][key][1])} clubs = {len(w['places'][key])} places + "
                          f"{len(w['cups'][key][1]) - len(w['places'][key])} holder place(s); "
                          f"season 1: {', '.join(pk.clubs[c]['name'] for pk, c in w['clubs'][key])}")
        except PackError as e:
            sys.exit(f'ERROR: {e}')
        return
    print(__doc__)


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    main(sys.argv[1:])
