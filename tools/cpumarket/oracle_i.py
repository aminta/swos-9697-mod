"""CPU market (4.3) oracle v3i: oracle v3 (oracle.py) in integer arithmetic with the engine's PRNG, the bit-exact
reference of the C module (swos-competition-engine market/, internal/handoff/cpumarket-c-api.md).

The same rules (rules.py, as integers in rules_i.py) and the same order of decisions as v3; what differs:
- q16 (q x 16) and integer money; every float of v3 is an integer table or a fixed-point product (floor);
- the PRNG is the engine's PCG32 (format/swc_format.c: swc_rng_seed / next / below / stream) bit for bit;
  every draw comes from a substream swc_rng_stream(seed, season, fnv1a(purpose bytes + id u32 LE));
- gauss -> Irwin-Hall of 4 below(K) draws, centred; random() < p -> below(65536) < p16; sample(k of n) -> Floyd's
  set, ascending; choice -> below(len);
- every sort has a total key (the key, then the id), never the list's order;
- the league season (Poisson results) is the driver's, not the market's: it gives the market the final tables (order,
  points, games), as the game will. run(league='float') (the default, the market goldens): v3's driver on its own
  float RNG. run(league='int', host=countries): SeasonI, the C module's league driver (sm_league_*) in integers on
  substreams 'lg' / 'lgt', for every league but the host's countries (v3's float driver stands in for the game there).

What the C module must reproduce: the moves (moves TSV) and the two hashes (players / clubs) after every step
(init, each window, each season end) - trace TSV.

Usage: python3 tools/cpumarket/oracle_i.py [--seasons 20] [--seed 1] [--profile realistic|calm] [--out DIR]
"""
import argparse
import csv
import glob
import json
import math
import os
import random
import struct
import sys
import time
from collections import Counter, defaultdict
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules_i as I  # noqa: E402

REVENUE = os.environ.get('CPUM_REVENUE', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'revenue-2425.tsv'))   # option 2 (revenue.py): CPUM_REVENUE='' = off
WORLD = os.environ.get('CPUM_WORLD', os.path.expanduser('~/swos-mod/internal/world2526/world5tm-403c19'))
SKILLS = ('pa', 've', 'he', 'ta', 'co', 'sp', 'fi')
ROLES = I.ROLES
START_YEAR = 2026
TOP = ('ENG', 'ESP', 'ITA', 'GER', 'FRA', 'POR', 'NED', 'BRA', 'ARG', 'TUR', 'SCO', 'BEL')
M64 = (1 << 64) - 1
M32 = 0xFFFFFFFF
FA, RETIRED = -1, -2                          # a player's club: >= 0, a free agent, retired
NATIVE = 0xFFFF                               # C6: the native pseudo-country's stream key (free agents, non-league
#   clubs, movers into countries that already ended; never 0)


# ---------------------------------------------------------------- the engine's primitives (format/swc_format.c)
def fnv1a(b, h=2166136261):
    for x in b:
        h = ((h ^ x) * 16777619) & M32
    return h


class Rng:
    """PCG32, swc_rng_* bit for bit."""
    __slots__ = ('state', 'inc')

    def __init__(self, initstate, initseq):
        self.state = 0
        self.inc = ((initseq << 1) | 1) & M64
        self.next()
        self.state = (self.state + initstate) & M64
        self.next()

    def next(self):
        old = self.state
        self.state = (old * 6364136223846793005 + self.inc) & M64
        xs = (((old >> 18) ^ old) >> 27) & M32
        rot = old >> 59
        return ((xs >> rot) | (xs << ((32 - rot) & 31))) & M32

    def below(self, n):
        if n <= 1:
            return 0
        mask = n - 1
        mask |= mask >> 1
        mask |= mask >> 2
        mask |= mask >> 4
        mask |= mask >> 8
        mask |= mask >> 16
        while True:
            x = self.next() & mask
            if x < n:
                return x

    def ih(self, k):
        """Irwin-Hall of 4 below(k), centred (v3's gauss)."""
        return self.below(k) + self.below(k) + self.below(k) + self.below(k) - 2 * (k - 1)

    def chance(self, p16):
        return self.below(65536) < p16


def gen_name(names, seed, pid, nat, skip=0):
    """h3b (MC 15/11 option A): a generated player's name, a pure function over NAMES.W5's bytes (mknames.gen_name;
    the exe's mkth3.c mkt_names)"""
    import mknames
    return mknames.gen_name(names, seed, pid, nat, skip)


def stream(seed, season, purpose, ident):
    """swc_rng_stream(seed, season, fnv1a(purpose bytes + ident u32 LE))."""
    pur = fnv1a(purpose.encode() + struct.pack('<I', ident & M32))
    h = fnv1a(struct.pack('<II', season & M32, pur))
    return Rng(seed & M64, ((h << 32) | pur) & M64)


def asr(x, n):
    """x >> n, floor (the C module: an explicit floor shift for negatives)."""
    return x >> n


def curve(tab, x):
    for lim, v in tab:
        if x <= lim:
            return v
    return tab[-1][1]


class P:
    __slots__ = ('id', 'name', 'nat', 'role', 'born', 'q', 'club', 'orig', 'gen', 'filler', 'fa_since', 'moved_w',
                 'aged')                          # aged: C6 parity bit (SM_F_AGED): aged in career season cs iff
    #   aged == cs & 1 (MC 15/11 Q1: no clearing pass; every player ages exactly once per career season)

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


class C:
    __slots__ = ('idx', 'key', 'name', 'country', 'kind', 'div', 'players', 'income', 'cash', 'brand', 'place',
                 'nplace', 'arrivals', 'sold_starters', 'level', 'rc', 'nat', 'streak', 'plevel')

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
        self.players = []                           # the club's players in arrival order (the C module keeps it)
        self.streak = 0
        self.rc = Counter()
        self.plevel = None                          # (4.3 loans L1': the level of the table place / nplace)


class L:
    """4.3 loans (MC 22/11 step 1): one loan record (the engine's SmLoan): parent / borrower club indices, kind
    (STRAIGHT / OBLIG_COND / RIGHT), cond (STAY_UP / PLACE, arg = the place, 1-based), price (the buy price fixed at
    the deal), free (World.loan_free at the deal: outside the 6 / 6 for the whole loan - the engine's SM_LK_YOUNG; never
    outside the pair cap), ws (the deal's career season
    = wno >> 1), armed (its window instance closed: it settles at the borrower's next season end), win (the instance
    while open)"""
    __slots__ = ('pid', 'parent', 'borrower', 'kind', 'cond', 'arg', 'price', 'free', 'ws', 'armed', 'win')

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


LOAN_KINDS = ('straight', 'oblig-cond', 'right')
LOAN_CONDS = ('none', 'stay-up', 'place', 'europe')     # (europe: human deals only - never a CPU's, MC 22/11 Q-L3)


class Win:
    """row 13: one open window instance (the C module's SmWin record)"""
    __slots__ = ('kind', 'wno', 'cset', 'g', 'rng', 'mv0', 'cap_n', 'buyers', 'next', 'nmoves', 'b', 'e', 'lent')


class World:
    def __init__(self, seed, profile, world=WORLD, start=1, plan=None, revenue=None):
        self.seed = seed
        self.revenue = REVENUE if revenue is None else revenue   # (option 2: brand0 from real revenue)
        self.brd0, self.revenue_report = {}, []
        self.prof = I.PROFILES[profile]
        self.profile = profile
        self.players, self.clubs, self.countries = [], [], {}
        self.moves = []
        self.human, self.listed = None, set()     # human(w, wno, at, nbuy): the host's moves before buyer `at`
        self.hclub = None                           # the human's club (C: SmWorld.human = idx + 1, SM_CF_HUMAN): the
        #   market skips it as an actor - no buyer, no seller, no listing, no fix_squads, and at the season end no
        #   contract end of its players, no youngsters, no money; its squad changes only through note_move and (with
        #   ageing on) its players' ageing and retirements (Davide 12/11). The levels' statistics count its squad.
        self.hclub2 = None                          # its B team (C: SmWorld.human2, MC 12/11): the same skips; call-ups
        #   move players between the two by note_move (price 0), bteam's replacements come in by note_new
        self.frozen = False                         # the career option "Invecchiamento NO" (C: SmWorld.frozen; Davide
        #   12/11, one switch for every club): no ageing, no retirement, no contract end, no youngsters; unsigned free
        #   agents still leave the pool (no draws). The windows trade as always.
        self.mv_listed, self.win_mv0 = set(), 0     # (moves of listed players; the oldest open window's first move)
        self.wopen = []                             # row 13: the open window instances (Win), in begin order
        self.newp = set()                           # (note_new's players while a window is open: C's SM_F_NEW)
        self.wcap = {}                              # (level key -> (95th pct + margin, lower quartile): C's SmWin.cap)
        self.ygk = True                             # (youth_gk on; tests switch it off for the before / after proof)
        self.loans_on = bool(I.LOANS) or os.environ.get('CPUM_LOANS', '') == '1'   # 4.3 loans (OFF: v3i exactly)
        self.loans, self.onloan = [], {}            # (the records in deal order; pid -> record)
        self.lcnt = Counter()                       # (the caps' counts, derived from the records: ('o', parent) and
        #   ('i', borrower) of the loans not free, ('p', parent, borrower) of every live loan - an index, the same as
        #   counting them)
        self.loan_peak, self.loan_n, self._down = 0, 0, set()
        self.loan_full_log = []                     # (the windows that met a full loans table)
        self.load(world)
        self.cidx = {cn: k for k, cn in enumerate(self.countries)}   # the country key (smw.py's league country index)
        self.hidx = {}                                              # row 13: the club's home (clubs.csv country) -> the
        for c in self.clubs:                                        #  SMW's interned id (smw.py: first club order)
            self.hidx.setdefault(c.country, len(self.hidx))
        self.plan = {cn: 'N' for cn in self.countries}             # C6: each league country's season-end slot
        self.plan.update(plan or {})
        self.c6 = {cn: start - 1 for cn in self.countries}         # C6: the career season of its last season end
        self.agelog = None                                          # (tests: a Counter of (pid, cs) ageings)
        for p in self.players:
            p.aged = (start - 1) & 1                                # season start's first end ages everyone
            p.fa_since = start if self.loans_on else 0              # (at a club: since = the season his registration
            #   there began - 4.3 FIFA loans, MC 26/11 option A: world-start players count from the career start; kept
            #   only with loans on, so a loans-off world is the same bytes as before)
        self.season = start                         # (C: sm_init's season, ABI 5, MC 13/11 S2: a fresh market from
        #   season S = the shipped world, its ages advanced to S - born years kept -, no history; 1 = a new career)
        self.names = self._names()
        self.init_money()
        act = [self.players[x].q for c in self.clubs for x in c.players]
        self.q0, self.drift = sum(act) // len(act), 0          # season 1's mean q16

    # ---------------------------------------------------------------- data (as v3)
    def load(self, world):
        for d in sorted(glob.glob(os.path.join(world, '*', 'clubs.csv'))):
            d = os.path.dirname(d)
            pack = json.load(open(os.path.join(d, 'pack.json')))
            league = next((c for c in pack.get('competitions', []) if c['type'] == 'league'), None)
            byk = {}
            for r in csv.DictReader(open(os.path.join(d, 'clubs.csv'), encoding='utf-8')):
                c = C(idx=len(self.clubs), key=r['key'], name=r['name'], country=r['country'], kind=r['file'],
                      div=int(r['division']) if r['file'] == 'league' and r['division'].isdigit() else None)
                self.clubs.append(c)
                byk[r['key']] = c
            if league:
                self.countries.setdefault(os.path.basename(d).upper(), self._levels(league, byk))
            for r in csv.DictReader(open(os.path.join(d, 'players.csv'), encoding='utf-8')):
                c = byk[r['club']]
                p = P(id=len(self.players), name=r['name'], nat=int(r['nat']), role=r['role'],
                      born=int(r['born']) if r['born'].isdigit() else I.BORN_MISSING,
                      q=min(I.Q_MAX16, int(r['price']) * I.Q16), club=c.idx, orig=c.idx, gen=False, filler=False,
                      fa_since=0, moved_w=-1)       # (fa_since at a club = since: __init__ sets the career start)
                self.players.append(p)
                self.add(c, p.id)
        self.n_orig = len(self.players)
        keys = {}                                   # level keys -> small ints, by first appearance (clubs' order)
        for c in self.clubs:
            c.level = keys.setdefault(self.level_key(c), len(keys))
        for cn, co in self.countries.items():       # every league level too (a promotion never makes a new key)
            for L in range(len(co['levels'])):
                keys.setdefault((cn, L), len(keys))
        self.level_keys = list(keys)

    def _levels(self, league, byk):
        divs = league.get('divisions') or [{'teams': None, 'promoted': 0, 'relegated': 0}]
        par = league.get('parallel') or []
        if isinstance(par, dict):
            par = [par]
        block = {}
        for b in par:
            for i in range(b['first'], b['first'] + b['count']):
                block[i] = b['first']
        levels, seen = [], {}
        for i in range(len(divs)):
            g = block.get(i, i)
            if g not in seen:
                seen[g] = len(levels)
                levels.append([])
            levels[seen[g]].append(i)
        clubs = defaultdict(list)
        for c in byk.values():
            if c.div is not None:
                clubs[c.div].append(c.idx)
        return {'divs': divs, 'levels': levels, 'clubs': dict(clubs),
                'size': {i: len(clubs.get(i, [])) for i in range(len(divs))}}

    def _names(self):
        first, last = defaultdict(list), defaultdict(list)
        for p in self.players:
            t = p.name.split()
            if len(t) >= 2:
                first[p.nat].append(t[0])
                last[p.nat].append(' '.join(t[1:]))
            elif t:
                last[p.nat].append(t[0])
        return first, last

    def level_key(self, c):
        if c.div is None:
            return (c.kind, 0)
        lv = self.countries[c.country]['levels'] if c.country in self.countries else None
        if lv is None:
            return (c.country, 0)
        for L, ds in enumerate(lv):
            if c.div in ds:
                return (c.country, L)
        return (c.country, 0)

    def relevel(self, c):
        c.level = self.level_keys.index(self.level_key(c))

    def year(self, season):
        """the ages' year (C age_y): AGEING SI start + season - 1; NO frozen at the start year (4.3: the age never
        rises with ageing off)"""
        return START_YEAR + (0 if self.frozen else season - 1)

    def age(self, p):
        return self.year(self.season) - p.born

    def val(self, p):
        return I.value(p.q, self.age(p))

    # ---------------------------------------------------------------- strength
    def xi(self, c):
        by = defaultdict(list)
        for pid in c.players:
            by[self.players[pid].role].append(self.players[pid].q)
        for v in by.values():
            v.sort(reverse=True)
        xi, rest = [], []
        for r in ROLES:
            n = I.XI[r]
            xi += by[r][:n]
            if r != 'G':
                rest += by[r][n:]
                xi += [None] * max(0, n - len(by[r]))
        if not by['G']:
            xi[0:0] = [0]
        rest.sort(reverse=True)
        out = []
        for x in xi:
            out.append((rest.pop(0) if rest else 0) if x is None else x)
        return out

    def xi_ids(self, c):
        by = defaultdict(list)
        for pid in c.players:
            by[self.players[pid].role].append((self.players[pid].q, pid))
        out = []
        for r in ROLES:
            out += [pid for _, pid in sorted(by[r], reverse=True)[:I.XI[r]]]
        return out

    def loan_keep(self, c):
        """L5 (MC 23/11): the players club c never lends - its XI and its best LOAN_KEEP_BEST by q (ties: the higher id,
        as xi_ids)"""
        best = sorted(((self.players[pid].q, pid) for pid in c.players), reverse=True)[:I.LOAN_KEEP_BEST]
        return set(self.xi_ids(c)) | {pid for _, pid in best}

    def strength(self, c):                          # (the driver's season and the metrics only: a float)
        x = self.xi(c)
        return sum(x) / len(x) / I.Q16

    def is_h(self, i):                              # a human club (C: is_human)
        return i is not None and (i == self.hclub or i == self.hclub2)

    def note_new(self, club, nat, born, role, q):
        """a player the game made in a human club (C: sm_note_new): a trialist signed, bteam's replacement in the B
        record; the next id, last in the club's arrival order, no draw, no move"""
        assert self.is_h(club) and role in ROLES and 0 <= q <= I.Q_MAX16
        c = self.clubs[club]
        assert len(c.players) < I.SQUAD_MAX + 2       # (C: SM_SQUAD_CAP)
        p = P(id=len(self.players), name=None, nat=nat, role=role, born=born, q=q, club=club, orig=None, gen=True,
              filler=False, fa_since=self.season if self.loans_on else 0, moved_w=-1, aged=(self.season - 1) & 1)
        self.players.append(p)
        self.add(c, p.id)
        if self.wopen:                              # (C: SM_F_NEW - out of the role lists till the next begin)
            self.newp.add(p.id)
        return p

    def add(self, c, pid):
        c.players.append(pid)
        c.rc[self.players[pid].role] += 1

    def rem(self, c, pid):
        c.players.remove(pid)
        c.rc[self.players[pid].role] -= 1

    # ---------------------------------------------------------------- money
    def squad_value(self, c, season=None):
        if season is None:
            return sum(self.val(self.players[pid]) for pid in c.players)
        y = self.year(season)
        return sum(I.value(self.players[pid].q, y - self.players[pid].born) for pid in c.players)

    def lcountry(self, c):
        """the club's league country (C: SmClub.lcountry), None: none (non-league: the native group)"""
        return c.country if c.div is not None and c.country in self.countries else None

    def init_money(self):
        sv = [self.squad_value(c) for c in self.clubs]
        by = defaultdict(list)
        for c in self.clubs:
            by[c.level].append(sv[c.idx])
        self.level_base = {k: sorted(v)[len(v) // 2] * I.INCOME_SHARE256 >> 8 for k, v in by.items()}
        self.base_min = min(self.level_base.values())
        xs = defaultdict(list)
        for c in self.clubs:
            xs[c.level] += self.xi(c)
            nats = Counter(self.players[pid].nat for pid in c.players)
            c.nat = min(nats, key=lambda n: (-nats[n], n)) if nats else 0     # most common, ties: the lowest
        self.level_youth = {k: sorted(v)[len(v) // 2] for k, v in xs.items()}   # season 1, fixed
        med = {k: sorted(v)[len(v) // 2] for k, v in by.items()}
        if self.revenue:                            # (option 2: the switched leagues' brand0 from revenue; SMW BRD0)
            import revenue as RV                    # (the shipped table = season 1's: a restart at season S keeps it,
            sv1, med1 = sv, med                     #  as the C's sm_init takes SMW5's BRD0 as is; the squad half and the
            if self.season != 1:                    #  league shift from season-1 squad values, not season S's)
                sv1 = [self.squad_value(c, 1) for c in self.clubs]
                by1 = defaultdict(list)
                for c in self.clubs:
                    by1[c.level].append(sv1[c.idx])
                med1 = {k: sorted(v)[len(v) // 2] for k, v in by1.items()}
            self.brd0 = RV.brands(self, sv1, med1, self.revenue, self.revenue_report)
        for c in self.clubs:
            c.brand = self.brd0[c.idx] if c.idx in self.brd0 else self.brand0(sv[c.idx], med[c.level])
            c.place, c.nplace = 0, 0
            c.income = self.income(c)
            c.cash = c.income * I.TRANSFER_SHARE256 >> 8
            c.arrivals = 0
            c.sold_starters = 0

    @staticmethod
    def brand0(sv, m):
        """round(256 x ln(sv / m)) clamped to +-1.5, as a search: the largest b with m x e^(b/256) <= sv."""
        sv, m = max(sv, 1), max(m, 1)
        lo, hi = -I.BRAND_MAX, I.BRAND_MAX
        if m * I.EB65536[0] > sv * 65536:
            return lo
        while lo < hi:                              # (binary search over EB65536, ascending)
            mid = (lo + hi + 1) // 2
            if m * I.EB65536[mid + I.BRAND_MAX] <= sv * 65536:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def income(self, c):
        base = self.level_base.get(c.level, self.base_min)
        f = 256
        if c.nplace > 1:
            d = c.nplace - 1
            f = (I.PLACE_HI256 * d - (I.PLACE_HI256 - I.PLACE_LO256) * c.place) // d
        b = max(-I.EXPB_MAX, min(I.EXPB_MAX, c.brand))
        return base * f * I.EXPB4096[b + I.EXPB_MAX] >> 20

    # ---------------------------------------------------------------- the season end (the market's half)
    def season_end(self, tables, cset=None, cs=None, native=True):
        """C6 (c-calendar-contract.md): the season end of the countries in cset, belonging to career season cs.
        tables: {(country, div): [(club, points, games)] in final order} of those countries (the game's, here the
        driver's). Default: every country not ended yet in the current season + the native part = the one world-wide
        season end of before C6.
        A country end (key order): places, brands, promotions from its tables; then on its own substreams
        stream(seed, cs, purpose, country key) - ageing (its clubs in index order, players in arrival order, the ones
        not aged in cs yet), contract ends (group_age), then the squad-value medians of its levels, youngsters + money
        (group_youth; the drift frozen at the last native end). native: then the native part on key NATIVE (0xFFFF):
        ageing of every player not aged in cs whose club is not in a country still to end in cs (movers into ended
        countries, non-league clubs, then the free agents in canonical order), the non-league clubs' contract ends;
        then the drift from the world as it is, season += 1; then group_youth of every group of this end in key order
        (a native end's youngsters see its drift, as before C6). A country ending after the native end (slot C) has
        cs = season - 1."""
        mv0 = len(self.moves)
        if cs is None:
            cs = self.season
        if cset is None:
            cset = [cn for cn in self.countries if self.c6[cn] < cs]
        cset = sorted(cset, key=lambda cn: self.cidx[cn])
        assert cs in (self.season, self.season - 1) and (not native or cs == self.season), (cs, self.season, native)
        for cn in cset:
            assert self.c6[cn] == cs - 1, ('one end a career season', cn, self.c6[cn], cs)
        assert all(k[0] in cset for k in tables), 'tables of countries not ending'
        final = {k: [i for i, _, _ in v] for k, v in tables.items()}
        row = {i: (pts, gm) for v in tables.values() for i, pts, gm in v}
        for order in final.values():
            n = len(order)
            d = max(1, n - 1)
            for k, i in enumerate(order):
                c = self.clubs[i]
                c.place, c.nplace, c.plevel = k, n, c.level
                c.streak = c.streak + 1 if k == 0 else 0
                c.brand = asr(c.brand * I.BRAND_KEEP256, 8) + (2 * I.BRAND_SUCC * (d - k)) // d - I.BRAND_SUCC
        self._down = set()
        self.promote(final, row, set(cset))
        if self.loans:
            self.loan_settle(cset, cs, native, row)
        self.freed = retired = youth = 0
        groups = []
        for cn in cset:
            mine = [c for c in self.clubs if self.lcountry(c) == cn]
            retired += self.group_age(self.cidx[cn], cs, mine, [p for c in mine for p in self._club_ps(c)])
            self.c6[cn] = cs
            groups.append((self.cidx[cn], mine))
            if not native:                          # A / B / C: the drift frozen at the last native end
                youth += self.group_youth(*groups.pop(), cs)
        if native:
            ages = [p for c in self.clubs if self.lcountry(c) is None or self.c6[self.lcountry(c)] == cs
                    for p in self._club_ps(c)]
            ages += sorted((p for p in self.players if p.club == FA),
                           key=lambda p: (p.born, ROLES.index(p.role), p.q, p.nat, p.id))
            nl = [c for c in self.clubs if self.lcountry(c) is None]
            retired += self.group_age(NATIVE, cs, nl, ages)
            groups.append((NATIVE, nl))
            act = [self.players[x].q for c in self.clubs for x in c.players]
            self.drift = sum(act) // len(act) - self.q0
            self.season += 1
            for key, mine in groups:                # the native end's groups: youngsters with the new drift
                youth += self.group_youth(key, mine, cs)
        youth += self.youth_gk([c for c in self.clubs if (self.lcountry(c) in cset if self.lcountry(c) is not None
                                                          else native)], cs)
        if self.wopen:                              # row 13: instances open across this end - their lists (C: the
            self.relist()                           #  season end's lists_build)
        return retired, youth, len(self.moves) - mv0

    def _club_ps(self, c):
        return [self.players[pid] for pid in c.players]

    def group_age(self, key, cs, clubs, ages):
        """the first half of one country's (or the native group's) season end on its own substreams (key): ages = the
        players to age in draw order (the ones already aged in cs are skipped), clubs = its clubs (contract ends).
        The draws: one stream per purpose (age, cend), consumed in that order."""
        par = cs & 1
        year = self.year(cs + 1)
        retired = 0
        pr = stream(self.seed, cs, 'age', key)
        for p in ages:
            if p.club == RETIRED or p.aged == par:
                continue
            p.aged = par
            if self.agelog is not None:
                self.agelog[(p.id, cs)] += 1
            a = year - p.born
            if self.frozen:                         # ageing off: only the unsigned free agents leave
                if p.club == FA and (a >= I.FA_RETIRE_AGE or cs - p.fa_since >= 1):
                    self.moves.append((cs, 'retire', 'age', p.id, p.club, RETIRED, 0))
                    self.retire(p)
                    retired += 1
                continue
            ae = a - (I.GK_AGE_SHIFT if p.role == 'G' else 0)
            p.q = max(0, min(I.Q_MAX16, p.q + curve(I.AGE_CURVE16, ae) + pr.ih(I.AGE_K)))
            ar = a - (I.RETIRE_GK_SHIFT if p.role == 'G' else 0)
            ret = pr.chance(curve(I.RETIRE16, ar))
            if ret and self.is_h(p.club):          # nothing fills the human's squad: never below its minima
                H = self.clubs[p.club]
                ret = len(H.players) > I.SQUAD_MIN and H.rc[p.role] > I.ROLE_MIN[p.role]
            if ret or (p.club == FA and (a >= I.FA_RETIRE_AGE or cs - p.fa_since >= 1)):
                self.moves.append((cs, 'retire', 'age', p.id, p.club, RETIRED, 0))
                self.retire(p)
                retired += 1
        cr = stream(self.seed, cs, 'cend', key)
        for c in clubs:
            if self.is_h(c.idx) or self.frozen:
                continue
            xi = set(self.xi_ids(c))
            for pid in list(c.players):
                p = self.players[pid]
                if pid not in xi and len(c.players) > I.SQUAD_MIN and c.rc[p.role] > I.ROLE_MIN[p.role] and \
                        pid not in self.onloan and cr.chance(self.prof['contract16']):
                    self.rem(c, pid)
                    p.club, p.fa_since = FA, cs + 1
                    self.moves.append((cs, 'contract-end', 'contract', pid, c.idx, FA, 0))
                    self.freed += 1
        return retired

    def group_youth(self, key, clubs, cs):
        """the second half of a group's end: squad-value medians, youngsters, money (streams ycnt, mkpl of key)."""
        youth = 0
        svs = defaultdict(list)                     # v3 wage drag: squad value vs the level's median, now (season
        for c in clubs:                             # cs + 1's ages)
            svs[c.level].append(self.squad_value(c, cs + 1))
        smed = {k: sorted(v)[len(v) // 2] or 1 for k, v in svs.items()}
        yr, mr = stream(self.seed, cs, 'ycnt', key), stream(self.seed, cs, 'mkpl', key)
        for c in clubs:
            if self.is_h(c.idx):
                continue
            ny = 0 if self.frozen else I.YOUTH_MIN + yr.below(I.YOUTH_N)
            for _ in range(ny):
                if len(c.players) < I.SQUAD_MAX:
                    self.make_player(c, youth=True, rng=mr, season=cs + 1)
                    youth += 1
            c.income = self.income(c)
            c.cash = min(c.cash + (self.transfer_share(c, smed, cs + 1) * c.income >> 8), c.income * I.CASH_CAP256 >> 8)
        return youth

    def youth_gk(self, clubs, cs):
        """MC 15/11 (h3, decisions a and c): every CPU club of the end leaves it with ROLE_MIN of every role, at least
        SQUAD_MIN players and at least SQUAD_MIN - ROLE_MIN G outfielders (h3's frame: 16 shown, 2 goalkeeper slots).
        After the season end's every group (youngsters, money), a club of it still short gets youth players: G up to
        ROLE_MIN, then D, M, A up to ROLE_MIN (reason role-min), then, while short of SQUAD_MIN players or of the
        outfielders, the outfield role with the lowest rc - ROLE_TARGET, ties by role order (squad-min); stream ygk of
        the club; their pids after every youngster of the end: every other club's state is the one without this pass.
        At most SE_FILL_MAX in one end (sm_room's reserve; the tests assert it is never reached). Ageing NO / frozen:
        none. C: sm_season_end_step entering SE_LISTS."""
        n = 0
        out = I.SQUAD_MIN - I.ROLE_MIN['G']
        for c in clubs:
            if self.is_h(c.idx) or self.frozen or not self.ygk:
                continue
            gr = None

            def need():
                for r in ROLES:
                    if c.rc[r] < I.ROLE_MIN[r]:
                        return r, 'role-min'
                if len(c.players) < I.SQUAD_MIN or len(c.players) - c.rc['G'] < out:
                    return min((r for r in ROLES if r != 'G'), key=lambda r: (c.rc[r] - I.ROLE_TARGET[r],
                                                                               ROLES.index(r))), 'squad-min'
                return None, None
            r, why = need()
            while r and len(c.players) < I.SQUAD_MAX and n < I.SE_FILL_MAX:
                gr = gr or stream(self.seed, cs, 'ygk', c.idx)
                self.make_player(c, youth=True, role=r, why=why, rng=gr, season=cs + 1)
                n += 1
                r, why = need()
        self.fill_max = max(getattr(self, 'fill_max', 0), n)
        return n

    def promote(self, final, row, cset=None):
        """v3's promote; points a game compared exactly (fractions), ties by the club's index. cset: the countries
        ending now (C6; None: all)."""
        ppg = lambda i: (Fraction(row[i][0], max(1, row[i][1])), i)
        for cn, co in self.countries.items():
            if cset is not None and cn not in cset:
                continue
            divs, lv = co['divs'], co['levels']
            moved = set()
            plan = []
            for L in range(len(lv) - 1):
                up, lo = lv[L], lv[L + 1]
                rel = sum(divs[d].get('relegated', 0) or 0 for d in up)
                pro = sum(divs[d].get('promoted', 0) or 0 for d in lo)
                k = max(rel, pro)
                if not k or not all((cn, d) in final for d in up + lo):
                    continue
                down, upc = [], []
                for d in up:
                    n = divs[d].get('relegated', 0) or 0
                    down += [i for i in final[(cn, d)][len(final[(cn, d)]) - n:] if i not in moved] if n else []
                rest = sorted((i for d in up for i in final[(cn, d)] if i not in down and i not in moved), key=ppg)
                down += rest[:max(0, k - len(down))]
                for d in lo:
                    upc += final[(cn, d)][:divs[d].get('promoted', 0) or 0]
                rest = sorted((i for d in lo for i in final[(cn, d)] if i not in upc),
                              key=lambda i: (-ppg(i)[0], i))
                upc += rest[:max(0, k - len(upc))]
                down, upc = down[:k], upc[:k]
                moved.update(down + upc)
                plan.append((up, lo, down, upc))
            for up, lo, down, upc in plan:
                self._down.update(down)             # (loans: STAY_UP = the borrower not relegated at this end)
                for i in down + upc:
                    co['clubs'][self.clubs[i].div].remove(i)
            for up, lo, down, upc in plan:
                for grp, movers in ((up, upc), (lo, down)):
                    for i in movers:
                        d = max(grp, key=lambda d: (co['size'][d] - len(co['clubs'][d]), -d))
                        co['clubs'][d].append(i)
                        self.clubs[i].div = d
                for i in down + upc:
                    self.relevel(self.clubs[i])

    def retire(self, p):
        if p.id in self.onloan:                     # (a player who retires on loan ends it, no money)
            self.loan_drop(self.onloan[p.id])
        if p.club >= 0:
            self.rem(self.clubs[p.club], p.id)
        p.club = RETIRED

    def make_player(self, c, youth=False, role=None, why='youth', rng=None, season=None):
        """A youngster or a filler. A filler (a window's): a pure function of (seed, season, its id = slot); a
        youngster (C6): the next draws of its season end's 'mkpl' stream (rng; season = cs + 1, its first). The host
        rebuilds its record and name from (seed, season, slot, club, role, q16, born)."""
        if role is None:
            role = max(ROLES, key=lambda r: (I.ROLE_TARGET[r] - c.rc[r], I.ROLE_RANK[r]))
        slot = len(self.players)
        if season is None:
            season = self.season
        pr = rng if rng is not None else stream(self.seed, season, 'mkpl', slot)
        xs = sorted(self.xi(c))
        med = xs[len(xs) // 2] if xs else self.level_youth.get(c.level, I.YOUTH_MED_NONE16)
        if youth:
            ly = self.level_youth.get(c.level, med)
            ym = asr((256 - I.YOUTH_MIX256) * med + I.YOUTH_MIX256 * ly, 8) - I.YOUTH_BELOW16 \
                - I.YOUTH_FEEDBACK * self.drift
            q = ym + pr.ih(I.YOUTH_K)
            age = I.YOUTH_AGE0 + pr.below(I.YOUTH_AGEN)
        else:
            q = med - I.FILLER_BELOW16 + pr.ih(I.FILLER_K)
            age = I.FILLER_AGE0 + pr.below(I.FILLER_AGEN)
        p = P(id=slot, name=None, nat=c.nat, role=role, born=self.year(season) - age,
              q=max(0, min(I.Q_MAX16, q)), club=c.idx, orig=None, gen=True, filler=not youth,
              fa_since=season if self.loans_on else 0,
              moved_w=-1, aged=(season - 1) & 1)
        self.players.append(p)
        self.add(c, p.id)
        self.moves.append((season, 'youth' if youth else 'filler', why, p.id, -3, c.idx, p.q * 10000 + p.born))
        return p

    # ---------------------------------------------------------------- market
    def transfer_share(self, c, smed, season=None):
        r = self.squad_value(c, season) * 256 // smed[c.level]
        return I.TRANSFER_SHARE256 * 256 // (256 + I.WAGE_K * max(0, r - I.WAGE_FREE256))

    def window(self, kind, wno):
        """a transfer window, whole: the every-country group (row 13) begun, stepped to its end and closed - v3i's
        window, byte for byte"""
        win = self.window_begin(kind, wno)
        self.window_step(win, len(win.buyers))
        return self.window_close(win)

    def wgroup(self, c, win):
        """club c is in window win's group. row 13 Q9 (MC 22/11, CHOSEN): a club follows its home's windows (clubs
        register with their FA: the clubs.csv country, C's SmClub.home); a home without pack windows (guests, pool
        clubs) is in the default windows' groups. cset: home names"""
        return win.cset is None or c.country in win.cset

    def window_begin(self, kind, wno, cset=None, g=0):
        """row 13 (MC 22/11): a window instance of the country group cset (None: every country, v3i's window; else a
        set of home names, g its id = the smallest home id: hidx). Buyers: the group's clubs; sellers world-wide.
        State the open instances share (Q3; one group = v3i exactly): arrivals / sold_starters reset for the group's
        clubs only; the listed players and the role lists rebuilt world-wide at every begin (the listed kept till
        the next begin, as C); moved_w cleared for the players at a group home and the free agents (MC 22/11); the
        undo chain from the oldest open instance's first move. Draws: stream(seed, season, 'win', wno) for the every-
        country group (v3i's), stream(seed, season, 'winG', wno + (g << 16)) for a group (Q4 i)"""
        win = Win()
        win.kind, win.wno, win.cset, win.g = kind, wno, (None if cset is None else frozenset(cset)), g
        win.rng = rng = stream(self.seed, self.season, 'win', wno) if cset is None else \
            stream(self.seed, self.season, 'winG', wno + (g << 16))
        win.mv0 = len(self.moves)
        win.lent = Counter()                        # (4.3 loans L4: players a lender sent out in this instance)
        if not self.wopen:
            self.win_mv0 = win.mv0
        prof = self.prof
        win.cap_n = prof['arrivals'][kind]
        keys = {c.level for c in self.clubs if self.wgroup(c, win)}
        st = defaultdict(list)
        for c in self.clubs:
            if c.level in keys:
                st[c.level] += self.xi(c)
        for k, v in st.items():                     # (C: ONE cap array the open instances share, MC 22/11 Q1 - a begin
            v.sort()                                #  writes its group's level keys; the no-league keys (kind, 0) are
            self.wcap[k] = (v[min(len(v) - 1, I.LEVEL_CAP_PCT100 * len(v) // 100)] + I.LEVEL_CAP_MARGIN16,
                            v[len(v) // 4])         #  shared across countries: the latest begin's value holds - CHOSEN, MC 22/11)
        listed = set()
        for c in self.clubs:
            if self.wgroup(c, win):
                c.arrivals, c.sold_starters = 0, 0
            if self.is_h(c.idx):
                continue
            by = defaultdict(list)
            for pid in c.players:
                by[self.players[pid].role].append(self.players[pid])
            for r, ps in by.items():
                ps.sort(key=lambda p: (self.age(p) < I.SURPLUS_AGE, p.q, p.id))
                for p in ps[:max(0, len(ps) - I.TARGETS[r])]:
                    if p.id not in self.onloan:     # (the borrower never lists a loaned player)
                        listed.add(p.id)
        for p in self.players:                      # (MC 22/11 ruling: SM_F_MOVED cleared for the group's players -
            if p.club < 0 or self.wgroup(self.clubs[p.club], win):   # current club at a group home - and every
                p.moved_w = -1                      #  free agent (no club, no federation): one CPU move a window of
                                                    #  his club's country; one group = every player, as before)
        self.newp = set()
        self.relist()
        buyers = [c for c in self.clubs if self.wgroup(c, win) and not self.is_h(c.idx)
                  and rng.chance(prof['active16'][kind])]
        key = {c.idx: c.income * (I.BUYER_F0 + rng.below(I.BUYER_FN)) for c in buyers}
        buyers.sort(key=lambda c: (-key[c.idx], c.idx))
        win.buyers, win.next, win.nmoves = buyers, 0, 0
        self.listed = listed
        self.wopen.append(win)
        return win

    def relist(self):
        """the role lists the open instances share (C: the kept lists, lists_build / lists_add): every player but the
        retired and the ones note_new made while a window was open, by (-q, id) - rebuilt at every begin, at a close
        that leaves instances open (its fillers) and at a season end with instances open (ages, retirements,
        youngsters)"""
        self.byrole = {r: sorted((p for p in self.players if p.club != RETIRED and p.role == r and p.id not in self.newp),
                                 key=lambda p: (-p.q, p.id)) for r in ROLES}
        self.negq = {r: [-p.q for p in self.byrole[r]] for r in ROLES}

    def window_step(self, win, upto):
        """the buyers of win up to `upto` (exclusive), each whole; the host's moves (self.human) before each"""
        rng, wno, kind, buyers = win.rng, win.wno, win.kind, win.buyers
        for i in range(win.next, min(upto, len(buyers))):
            c = buyers[i]
            if self.human:
                self.human(self, wno, i, len(buyers))
            hi, lo25 = self.wcap[c.level]
            failed = []
            for role, lo, why in self.needs(c, lo25):
                if c.arrivals >= win.cap_n:
                    break
                p, price = self.find(rng, c, role, lo, hi, self.byrole[role], self.negq[role], self.listed, wno)
                if p is None:
                    if why == 'need':
                        failed.append((role, lo))
                    continue
                if self.loans_on and why == 'need' and I.LOAN_CASH_K16 and c.cash * 16 < price * I.LOAN_CASH_K16:
                    n = self.loan_try(win, c, role, lo, hi)   # (4.3 lever b: cash-poor -> a loan first, the
                    if n:                                     #  buy only if none came; draws after find's)
                        win.nmoves += n
                        continue
                self.transfer(p, c, price, kind, why, wno, self.listed)
                win.nmoves += 1
            if self.loans_on:                       # 4.3 loans: a role need no buy filled -> a loan, after the buys
                for role, lo in failed:
                    if c.arrivals >= win.cap_n:
                        break
                    win.nmoves += self.loan_try(win, c, role, lo, hi)
                win.nmoves += self.loan_dev(win, c)   # (then the buyer's own development loan out)
            win.next = i + 1

    def window_close(self, win):
        """the rest of win's buyers, the host's last moves, the group's squad fixes; win leaves the open instances.
        Returns (CPU moves, fills, all moves since its begin)"""
        self.window_step(win, len(win.buyers))
        if self.human:
            self.human(self, win.wno, len(win.buyers), len(win.buyers))
        for ln in self.loans:                       # (4.3 loans: armed at the close of the instance that made them)
            if ln.win is win:
                ln.armed, ln.win = True, None
        self.wopen.remove(win)
        if self.wopen:                              # (the listed: kept till the next begin, as C's SM_F_LISTED -
            self.win_mv0 = self.wopen[0].mv0        #  MC 22/11: the oracle aligned to the engine)
        fills = self.fix_squads(win)
        if self.wopen:
            self.relist()
        else:
            self.newp = set()
        return win.nmoves, fills, len(self.moves) - win.mv0

    CPU_KINDS = ('summer', 'winter', 'summer-free', 'winter-free', 'release', 'loan')

    def note_move(self, p, to, price, wno, from_seen=None):
        """the host's own move (the human's) inside window wno, between two buyers (the C module's sm_note_move):
        the player counts as moved in the window; sold_starters and arrivals count as for a CPU move.
        from_seen: the club the human saw him at. The human always wins: the window's CPU moves that took him from
        there are undone first, newest first (he goes back to from_seen, last in its arrival order; the money, the
        buyer's arrivals and, if he was not listed, the seller's sold_starters back) and become 'void' moves."""
        if from_seen is not None and p.club != from_seen:
            cur, chain = p.club, []
            for i in range(len(self.moves) - 1, self.win_mv0 - 1, -1):
                if cur == from_seen:
                    break
                m = self.moves[i]
                if m[3] != p.id or m[1] not in self.CPU_KINDS:
                    continue
                assert m[5] == cur, ('chain', m, cur)
                chain.append(i)
                cur = m[4]
            assert cur == from_seen, ('no chain back', p.id, from_seen)
            for i in chain:
                se, kind, why, pid, frm, to_, pr = self.moves[i]
                if kind == 'release':
                    self.add(self.clubs[frm], p.id)
                    p.club = frm
                elif kind == 'loan':                # (4.3: a CPU loan undone like a buy - the record dropped, the
                    y, s = self.clubs[to_], self.clubs[frm]   #  fee back, no sold_starters: a loan never counted)
                    self.rem(y, p.id)
                    y.cash += pr
                    y.arrivals -= 1
                    self.add(s, p.id)
                    s.cash -= pr
                    self.loan_drop(self.onloan[p.id])
                    p.club = frm
                else:
                    y = self.clubs[to_]
                    self.rem(y, p.id)
                    y.cash += pr
                    y.arrivals -= 1
                    if frm >= 0:
                        s = self.clubs[frm]
                        self.add(s, p.id)
                        s.cash -= pr
                        if i in self.mv_listed:
                            self.listed.add(p.id)
                        else:
                            s.sold_starters -= 1
                    p.club = frm
                self.moves[i] = (se, 'void', why, pid, frm, to_, pr)
        if p.id in self.onloan:                     # (4.3 engine step 2: the human took a player on loan - the loan
            self.loan_drop(self.onloan[p.id])       #  ends, no money to the parent; C loan_end)
        if p.club >= 0:
            s = self.clubs[p.club]
            if to >= 0 and p.id not in self.listed:
                s.sold_starters += 1
            self.rem(s, p.id)
            s.cash += price
        if to >= 0:
            c = self.clubs[to]
            self.add(c, p.id)
            c.cash -= price
            c.arrivals += 1
        if to < 0 or self.loans_on:
            p.fa_since = self.season                # (a free agent's since, or the new registration's: loans on)
        p.club, p.moved_w = to, wno
        self.listed.discard(p.id)

    def needs(self, c, lo25):
        out = []
        for r in ROLES:
            for _ in range(max(0, I.TARGETS[r] - c.rc[r])):
                out.append((r, lo25 - I.NEED_BELOW16, 'need'))
        by = defaultdict(list)
        for pid in c.players:
            by[self.players[pid].role].append(self.players[pid].q)
        ups = []
        for r in ROLES:
            ups += [(q, I.ROLE_RANK[r], r) for q in sorted(by[r], reverse=True)[:I.XI[r]]]
        ups.sort()
        um = self.prof['upgrade16'] + I.SATIATION16 * min(c.streak, I.SATIATION_MAX)
        out += [(r, q + um, 'upgrade') for q, _, r in ups]
        return out

    @staticmethod
    def bisect(negq, x, right):
        """bisect_left / bisect_right over the ascending -q list."""
        lo, hi = 0, len(negq)
        while lo < hi:
            mid = (lo + hi) // 2
            if negq[mid] < x or (right and negq[mid] == x):
                lo = mid + 1
            else:
                hi = mid
        return lo

    def find(self, rng, c, role, lo, hi, lst, negq, listed, wno):
        i0, i1 = self.bisect(negq, -hi, False), self.bisect(negq, -lo, True)
        if i1 <= i0:
            return None, 0
        n = i1 - i0
        if n <= I.CANDIDATES:
            idx = range(i0, i1)
        else:                                       # Floyd: CANDIDATES distinct of n, then ascending
            s = set()
            for j in range(n - I.CANDIDATES, n):
                t = rng.below(j + 1)
                s.add(j if t in s else t)
            idx = [i0 + t for t in sorted(s)]
        home_first = rng.chance(I.HOME_BIAS16)
        for home in ((True, False) if home_first else (False,)):
            best, bq = [], -1
            for k in idx:
                p = lst[k]
                if p.club == RETIRED or p.club == c.idx or p.moved_w != -1 or \
                        self.is_h(p.club) or p.id in self.onloan:   # (C's SM_F_MOVED: set till a begin clears it -
                    continue                        #  row 13; a loaned player is never sold - no loan of a loan)
                if p.club == FA:
                    price = self.val(p) * I.PRICE_FREE256 >> 8
                else:
                    s = self.clubs[p.club]
                    if home and s.country != c.country:
                        continue
                    if len(s.players) <= I.SQUAD_MIN or s.rc[role] <= I.ROLE_MIN[role] or \
                            (role != 'G' and len(s.players) - s.rc['G'] <= I.SQUAD_MIN - I.ROLE_MIN['G']):
                        # (MC 15/11 c3: a sale never opens a shortfall - nor of the 14 outfielders)
                        continue
                    if p.id in listed:
                        price = self.val(p) * I.PRICE_LISTED256 >> 8
                    elif s.sold_starters < self.prof['sell_starters'] and \
                            (s.income < c.income or s.streak >= I.EXODUS_STREAK):
                        price = self.val(p) * I.PRICE_UNLISTED256 >> 8
                    else:
                        continue
                    if s.country != c.country:
                        price = price * I.PRICE_FOREIGN256 >> 8
                if price > c.cash:
                    continue
                if p.q > bq:
                    best, bq = [(p, price)], p.q
                elif p.q == bq:
                    best.append((p, price))
            if best:
                return best[rng.below(len(best))]
        return None, 0

    def transfer(self, p, c, price, kind, why, wno, listed):
        if p.club == FA:
            self.add(c, p.id)
            c.cash -= price
            c.arrivals += 1
            p.club, p.moved_w = c.idx, wno
            if self.loans_on:
                p.fa_since = self.season
            self.moves.append((self.season, kind + '-free', why, p.id, FA, c.idx, price))
        else:
            s = self.clubs[p.club]
            if p.id not in listed:
                s.sold_starters += 1
            else:
                self.mv_listed.add(len(self.moves))    # (the C module: SmMove.reason | SM_MV_LISTED)
            self.rem(s, p.id)
            self.add(c, p.id)
            s.cash += price
            c.cash -= price
            c.arrivals += 1
            p.club, p.moved_w = c.idx, wno
            if self.loans_on:
                p.fa_since = self.season
            listed.discard(p.id)
            self.moves.append((self.season, kind, why, p.id, s.idx, c.idx, price))
        if len(c.players) > I.SQUAD_MAX:
            self.release(c)

    def loan_counts(self, s, c):
        """MC 22/11 Q-L5: the caps counted from the records (no counters, nothing extra in NAME.MKT): the parent's
        loans out and the borrower's loans in (not free), the live loans from s to c (all: RSTP art. 10 para 8)"""
        return self.lcnt['o', s], self.lcnt['i', c], self.lcnt['p', s, c]

    def loan_index(self, ln, d):
        self.lcnt['p', ln.parent, ln.borrower] += d
        if not ln.free:
            for k in (('o', ln.parent), ('i', ln.borrower)):
                self.lcnt[k] += d

    def loan_free(self, p, s):
        """RSTP art. 10 para 7 (FIFA explanatory notes Q J; MC 26/11): outside the 6 / 6 of both clubs iff loaned
        before the end of the former club's season in which he turns 21 - 21 or younger by the end of parent s's
        current season: his age in the career season that end belongs to (s's league country cn: c6[cn] + 1; no league:
        the native end of this season; the ages' year frozen with AGEING NO) - AND club-trained with s (approximation,
        option A: >= LOAN_TRAINED seasons since his registration there began, fa_since at a club; a loan's return
        restarts it, so seasons before a loan are not counted). The two conditions are cumulative."""
        cn = self.lcountry(s)
        cs_e = self.season if cn is None else self.c6[cn] + 1
        return self.year(cs_e) - p.born <= I.LOAN_AGE_FREE and self.season - p.fa_since >= I.LOAN_TRAINED

    def loan_caps_ok(self, p, s, c):
        """the caps for a loan of p from s to c: the pair (any age), then the 6 / 6 unless loan_free -> (ok, free)"""
        out, inn, pair = self.loan_counts(s.idx, c.idx)
        free = self.loan_free(p, s)
        return pair < I.LOAN_PAIR_MAX and (free or (out < I.LOAN_OUT_MAX and inn < I.LOAN_IN_MAX)), free

    def loan_drop(self, ln):
        self.loans.remove(ln)
        del self.onloan[ln.pid]
        self.loan_index(ln, -1)

    def loan_try(self, win, c, role, lo, hi):
        """4.3 loans: buyer c's role need that no buy filled asks for a loan. Lenders: players of the role at other
        clubs, outside their best XI, q in [lo, hi], not moved in this window kind, not on loan, the lender keeping
        its minimums (as a sale), the caps (loan_caps_ok: 3 live a pair at any age, 6 out / 6 in unless loan_free); the
        young (<= LOAN_AGE_FREE) first, then the best q, ties by the window's stream. Kind and condition by the same
        stream. Returns 1 when a loan was made."""
        rng, wno, lst, negq = win.rng, win.wno, self.byrole[role], self.negq[role]
        if not self.loan_room(win):
            return 0
        i0, i1 = self.bisect(negq, -hi, False), self.bisect(negq, -lo, True)
        if i1 <= i0:
            return 0
        n = i1 - i0
        if n <= I.CANDIDATES:
            idx = range(i0, i1)
        else:
            sm = set()
            for j in range(n - I.CANDIDATES, n):
                t = rng.below(j + 1)
                sm.add(j if t in sm else t)
            idx = [i0 + t for t in sorted(sm)]
        xis, best, bk = {}, [], None
        xs = {c.idx: sum(self.xi(c))}               # (L1': XI sums, the borrower's and each lender's, this call)
        ws = (wno >> 1) & 3                         # (the record keeps the deal season's low 2 bits: a live loan never
        for k in idx:                               #  spans 4 seasons, so the pair key is exact)
            p = lst[k]
            if p.club < 0 or p.club == c.idx or p.moved_w != -1 or self.is_h(p.club) or p.id in self.onloan:
                continue
            s = self.clubs[p.club]
            if len(s.players) <= I.SQUAD_MIN or s.rc[role] <= max(I.ROLE_MIN[role], I.LOAN_ROLE_KEEP) or \
                    (role != 'G' and len(s.players) - s.rc['G'] <= I.SQUAD_MIN - I.ROLE_MIN['G']):
                continue
            if s.idx not in xis:
                xis[s.idx] = self.loan_keep(s)      # (L5: its XI + its best LOAN_KEEP_BEST)
            if p.id in xis[s.idx]:
                continue
            if not self.loan_ok(win, s, c, xs):
                continue
            ok, free = self.loan_caps_ok(p, s, c)
            if not ok:
                continue
            young = self.age(p) <= I.LOAN_AGE_FREE  # (no fee, STRAIGHT, first choice: L2 - the age now, as before)
            fee = 0 if young else self.val(p) * I.LOAN_FEE256 >> 8
            if fee > c.cash:
                continue
            key = (young, p.q)
            if bk is None or key > bk:
                best, bk = [(p, fee, young, free)], key
            elif key == bk:
                best.append((p, fee, young, free))
        if not best:
            return 0
        p, fee, young, free = best[rng.below(len(best))] if len(best) > 1 else best[0]
        kind, cond, arg = 0, 0, 0
        r = 65535 if young else rng.below(65536)    # (L2, MC 23/11: a player <= LOAN_AGE_FREE always comes back -
        if r < I.LOAN_OC16:                         #  STRAIGHT, no draw)
            kind = 1
            cond = 2 if rng.below(2) and c.nplace else 1
            arg = max(1, (c.nplace or 0) // 2) if cond == 2 else 0
        elif r < I.LOAN_OC16 + I.LOAN_RIGHT16:
            kind = 2
        assert cond != 3, 'a CPU loan with a Europe clause (MC 22/11 Q-L3)'
        price = I.loan_price4(self.val(p) * I.LOAN_BUY256 >> 8) if kind else 0
        self.loan_new(win, p, self.clubs[p.club], c, kind, cond, arg, price, free, ws, fee, LOAN_KINDS[kind])
        return 1

    def loan_ok(self, win, s, c, xs):
        """MC 23/11 L1' + L4: lender s may lend to borrower c - s has lent fewer than LOAN_LEND_WIN in this instance;
        c's XI sum strictly below s's; not both in the same top flight with c in its top half last season (place k of
        n, 2k < n, the table of that same level)"""
        if win.lent[s.idx] >= I.LOAN_LEND_WIN:
            return False
        for x in (s, c):
            if x.idx not in xs:
                xs[x.idx] = sum(self.xi(x))
        if xs[c.idx] >= xs[s.idx]:
            return False
        lk = self.level_keys[c.level]
        if s.level == c.level and lk[1] == 0 and lk[0] in self.countries and c.plevel == c.level and \
                c.nplace and 2 * c.place < c.nplace:
            return False
        return True

    def loan_room(self, win):
        """MC 22/11: a full table (the engine's SM_LOAN_MAX) = no new loan this turn, logged once a window"""
        if I.LOAN_MAX is None or len(self.loans) < I.LOAN_MAX:
            return True
        if win not in self.loan_full_log:
            self.loan_full_log.append(win)
        return False

    def loan_dev(self, win, c):
        """MC 22/11 development loan: buyer c with more than LOAN_DEV_YOUNG players <= LOAN_AGE_FREE outside its
        best XI lends its best one (q, then the lowest id) to a club of a lower level of its own country, not human,
        with a squad slot and that role under its target, in the group (its window open); the borrower drawn from the
        instance's stream among them in index order, the caps holding (loan_caps_ok: the pair always, the 6 / 6 unless
        loan_free - FIFA-exact, MC 26/11). STRAIGHT, no fee. Returns 1 if made"""
        if self.is_h(c.idx) or not self.loan_room(win):
            return 0
        lk = self.level_keys[c.level]
        if lk[0] not in self.countries:
            return 0
        xi = self.loan_keep(c)                      # (L5: outside the XI and the best LOAN_KEEP_BEST)
        ys = [self.players[pid] for pid in c.players if pid not in xi and pid not in self.onloan and
              self.players[pid].moved_w == -1 and self.age(self.players[pid]) <= I.LOAN_AGE_FREE]
        if len(ys) <= I.LOAN_DEV_YOUNG:
            return 0
        p = max(ys, key=lambda p: (p.q, -p.id))
        if len(c.players) <= I.SQUAD_MIN or c.rc[p.role] <= max(I.ROLE_MIN[p.role], I.LOAN_ROLE_KEEP) or \
                win.lent[c.idx] >= I.LOAN_LEND_WIN:
            return 0
        xs = {}
        bs = [b for b in self.clubs if b.country == c.country and not self.is_h(b.idx) and self.wgroup(b, win) and
              self.level_keys[b.level][0] == lk[0] and self.level_keys[b.level][1] > lk[1] and
              len(b.players) < I.SQUAD_MAX and b.rc[p.role] < I.TARGETS[p.role] and self.loan_ok(win, c, b, xs) and
              self.loan_caps_ok(p, c, b)[0]]
        if not bs:
            return 0
        b = bs[win.rng.below(len(bs))] if len(bs) > 1 else bs[0]
        self.loan_new(win, p, c, b, 0, 0, 0, 0, self.loan_free(p, c), (win.wno >> 1) & 3, 0, 'dev')
        return 1

    def loan_new(self, win, p, s, c, kind, cond, arg, price, free, ws, fee, why):
        """a loan of p from parent s to borrower c (the record, the move, the squads)"""
        wno = win.wno
        self.rem(s, p.id)
        self.add(c, p.id)
        s.cash += fee
        c.cash -= fee
        c.arrivals += 1
        p.club, p.moved_w = c.idx, wno
        self.listed.discard(p.id)
        ln = L(pid=p.id, parent=s.idx, borrower=c.idx, kind=kind, cond=cond, arg=arg, price=price, free=free,
               ws=ws, armed=False, win=win)
        self.loans.append(ln)
        self.onloan[p.id] = ln
        win.lent[s.idx] += 1
        self.loan_index(ln, 1)
        self.loan_n += 1
        self.loan_peak = max(self.loan_peak, len(self.loans))
        self.moves.append((self.season, 'loan', why, p.id, s.idx, c.idx, fee))
        if len(c.players) > I.SQUAD_MAX:
            self.release(c)

    def loan_settle(self, cset, cs, native, row):
        """4.3 loans at a season end (C6), after the promotions, before the ageing: the ARMED loans whose borrower
        ends now (its league country in cset; at the native end the clubs without a league too), in deal order -
        OBLIG_COND met (STAY_UP: not relegated now; PLACE: final place <= arg) or RIGHT taken (CPU: the player in the
        borrower's best XI and the cash) -> 'loan-buy' (the price paid, he stays); else 'loan-end' (back to the parent;
        a parent over SQUAD_MAX releases as after a buy). Unarmed loans (made in a window still open, e.g. before a
        country's own mid-window end - MC 22/11 Q-L1) wait for the next end."""
        cs_set = set(cset)
        for ln in list(self.loans):
            b = self.clubs[ln.borrower]
            lc = self.lcountry(b)
            if not ln.armed or not (lc in cs_set if lc is not None else native):
                continue
            p, par = self.players[ln.pid], self.clubs[ln.parent]
            if ln.kind == 1:
                met = (ln.borrower not in self._down) if ln.cond == 1 else \
                    (ln.borrower in row and b.place < ln.arg) if ln.cond == 2 else False
            elif ln.kind == 2:
                met = ln.pid in set(self.xi_ids(b)) and b.cash >= ln.price
            else:
                met = False
            self.loan_drop(ln)
            if met:
                b.cash -= ln.price
                par.cash += ln.price
                p.fa_since = self.season            # (a new registration: club-trained restarts)
                self.moves.append((cs, 'loan-buy', LOAN_CONDS[ln.cond] if ln.kind == 1 else 'right', ln.pid,
                                   par.idx, b.idx, ln.price))
            else:
                self.rem(b, ln.pid)
                self.add(par, ln.pid)
                p.club, p.fa_since = par.idx, self.season   # (option A: back at the parent, the count restarts)
                self.moves.append((cs, 'loan-end', 'return', ln.pid, b.idx, par.idx, 0))
                if len(par.players) > I.SQUAD_MAX:
                    self.release(par)

    def release(self, c):
        ps = sorted((self.players[pid] for pid in c.players), key=lambda p: (p.q, -self.age(p), p.id))
        cnt = Counter(p.role for p in ps)
        for p in ps:
            if cnt[p.role] > I.ROLE_MIN[p.role] and p.id not in self.onloan:
                self.rem(c, p.id)
                p.club, p.fa_since = FA, self.season
                self.moves.append((self.season, 'release', 'squad-max', p.id, c.idx, FA, 0))
                return

    def fix_squads(self, win=None):
        fills = 0
        for c in self.clubs:
            if self.is_h(c.idx) or (win is not None and not self.wgroup(c, win)):
                continue
            while len(c.players) > I.SQUAD_MAX:
                self.release(c)
            for r in ROLES:
                while c.rc[r] < I.ROLE_MIN[r]:
                    self.sign_fa_or_fill(c, r, 'role-min')
                    fills += 1
            while len(c.players) < I.SQUAD_MIN:
                r = min(ROLES, key=lambda r: (c.rc[r] - I.ROLE_TARGET[r], ROLES.index(r)))
                self.sign_fa_or_fill(c, r, 'squad-min')
                fills += 1
            while len(c.players) - c.rc['G'] < I.SQUAD_MIN - I.ROLE_MIN['G']:   # MC 15/11 (h3, c3): 14 outfielders
                r = min((r for r in ROLES if r != 'G'), key=lambda r: (c.rc[r] - I.ROLE_TARGET[r], ROLES.index(r)))
                self.sign_fa_or_fill(c, r, 'squad-min')
                fills += 1
        return fills

    def sign_fa_or_fill(self, c, role, why):
        best = None
        for p in self.players:                      # (the best free agent of the role, ties: the lowest id)
            if p.club == FA and p.role == role and (best is None or p.q > best.q):
                best = p
        if best is not None:
            best.club = c.idx
            if self.loans_on:
                best.fa_since = self.season
            self.add(c, best.id)
            self.moves.append((self.season, 'free', why, best.id, FA, c.idx, 0))
        else:
            self.make_player(c, role=role, why=why)

    # ---------------------------------------------------------------- checks / hashes
    def check(self):
        seen = {}
        for c in self.clubs:
            for pid in c.players:
                assert pid not in seen, ('duplicate', pid, c.idx, seen[pid])
                seen[pid] = c.idx
                assert self.players[pid].club == c.idx, ('club link', pid)
            assert +c.rc == Counter(self.players[x].role for x in c.players), ('role count', c.idx)
        for p in self.players:
            assert p.club in (FA, RETIRED) or p.id in seen, ('lost', p.id)
        return len(seen)

    def hashes(self):
        """sm_hash: FNV-1a over the players (id u32, club i16, q16 u16, born u16, flags u8) and the clubs (cash i32,
        income i32, brand i16, streak u8, division u8 (255: none), level u16), little-endian (MC 12/11 note b)."""
        hp = 2166136261
        for p in self.players:
            hp = fnv1a(struct.pack('<IhHHB', p.id, p.club, p.q, p.born, int(bool(p.gen)) | int(bool(p.filler)) << 1),
                       hp)
        hc = 2166136261
        for c in self.clubs:
            hc = fnv1a(struct.pack('<iihBBH', c.cash, c.income, c.brand, min(255, c.streak),
                                   255 if c.div is None else c.div, c.level), hc)
        return hp, hc

    def sidecar(self):
        moved = sum(1 for p in self.players[:self.n_orig] if p.club >= 0 and p.club != p.orig)
        gen = sum(1 for p in self.players[self.n_orig:] if p.club >= 0)
        bitmap = (self.n_orig + 7) // 8
        return {'moved_orig': moved, 'generated_active': gen,
                'bytes_ids': 32 + bitmap + 4 * moved + 6 * gen,
                'bytes_records': 32 + bitmap + 4 * moved + 42 * gen}


# ---------------------------------------------------------------- the driver: the league season (not the market's)
class Season:
    """v3's double round robin with Poisson goals, on its own float RNG: the game's stand-in. It hands the market
    the final tables (order, points, games), exactly what sm_season_end takes."""
    def __init__(self, w, group=None, tag=''):
        self.w = w
        self.rng = random.Random((w.seed << 16) ^ w.season if not tag else f'{w.seed}:{w.season}:{tag}')
        self.tables = {}
        for cn, co in w.countries.items():
            if group is not None and cn not in group:
                continue
            for dv, ids in co['clubs'].items():
                if len(ids) >= 2:
                    self.tables[(cn, dv)] = {'ids': list(ids), 'row': {i: [0, 0, 0, 0] for i in ids}}

    def poisson(self, lam):
        L, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= self.rng.random()
            if p <= L:
                return k
            k += 1

    def half(self, leg):
        import rules as R
        s = {c.idx: self.w.strength(c) for c in self.w.clubs}
        for t in self.tables.values():
            ids = t['ids']
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    h, a = (ids[i], ids[j]) if leg == 0 else (ids[j], ids[i])
                    d = s[h] - s[a]
                    gh = self.poisson(R.GOALS_HOME * math.exp(R.STRENGTH_K * d))
                    ga = self.poisson(R.GOALS_AWAY * math.exp(-R.STRENGTH_K * d))
                    for x, gf, gaa in ((h, gh, ga), (a, ga, gh)):
                        r = t['row'][x]
                        r[0] += 1
                        r[1] += 3 if gf > gaa else 1 if gf == gaa else 0
                        r[2] += gf - gaa
                        r[3] += gf

    def final(self):
        out = {}
        for k, t in self.tables.items():
            key = {i: (r[1], r[2], r[3], self.rng.random()) for i, r in t['row'].items()}
            out[k] = [(i, t['row'][i][1], t['row'][i][0]) for i in sorted(t['ids'], key=lambda i: key[i], reverse=True)]
        return out


class SeasonI:
    """The league driver in integers (the C module's sm_league_*): the leagues the host does not play. Per division
    (its clubs in index order) and leg one substream 'lg' (id: leg << 16 | the division's first club): every pair
    i < j once, home = the first in leg 0, the second in leg 1; the goals are Poisson draws by inverse CDF on one
    u32 each, lambda from the XI sums' difference in quarter points (rules_i LG_*). The final order: points, goal
    difference, goals for, then one u32 a club from 'lgt' (id: the first club), then the index.
    host: the countries the host plays (their divisions are not driven; final() takes their rows from the host)."""
    def __init__(self, w, host=(), group=None, tag=''):
        self.w = w
        self.host = set(host)
        self.tables = {}
        for cn, co in w.countries.items():
            if group is not None and cn not in group:
                continue
            for dv, ids in co['clubs'].items():
                if len(ids) >= 2 and cn not in self.host:
                    ids = sorted(ids)
                    self.tables[(cn, dv)] = {'ids': ids, 'row': {i: [0, 0, 0, 0] for i in ids}}

    @staticmethod
    def goals(rng, lam16, p0):
        u, k, p = rng.next(), 0, p0
        cdf = p
        while u >= cdf and k < I.LG_KMAX:
            k += 1
            p = (p // k) * lam16 >> 16
            cdf += p
        assert cdf < 1 << 32
        return k

    def half(self, leg):
        w = self.w
        for t in self.tables.values():
            ids = t['ids']
            s = {i: sum(w.xi(w.clubs[i])) for i in ids}
            rng = stream(w.seed, w.season, 'lg', leg << 16 | ids[0])
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    h, a = (ids[i], ids[j]) if leg == 0 else (ids[j], ids[i])
                    b = max(-I.LG_BMAX, min(I.LG_BMAX, (s[h] - s[a] + I.LG_STEP // 2) // I.LG_STEP)) + I.LG_BMAX
                    gh = self.goals(rng, I.LG_LAMH16[b], I.LG_P0H[b])
                    ga = self.goals(rng, I.LG_LAMA16[b], I.LG_P0A[b])
                    for x, gf, gaa in ((h, gh, ga), (a, ga, gh)):
                        r = t['row'][x]
                        r[0] += 1
                        r[1] += 3 if gf > gaa else 1 if gf == gaa else 0
                        r[2] += gf - gaa
                        r[3] += gf

    def final(self, host_rows=None):
        out = {k: v for k, v in (host_rows or {}).items() if k[0] in self.host}
        for k, t in self.tables.items():
            rng = stream(self.w.seed, self.w.season, 'lgt', t['ids'][0])
            tie = {i: rng.next() for i in t['ids']}
            key = {i: (r[1], r[2], r[3], tie[i], -i) for i, r in t['row'].items()}
            out[k] = [(i, t['row'][i][1], t['row'][i][0]) for i in sorted(t['ids'], key=lambda i: key[i], reverse=True)]
        return out


def spearman(a, b):
    def ranks(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2
            i = j + 1
        return r
    if len(a) < 3:
        return float('nan')
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else float('nan')


def gini(v):
    v = sorted(v)
    n = len(v)
    s = sum(v)
    if not n or not s:
        return 0.0
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(v)) / (n * s)


class TestHuman:
    """The engine's injection test (smw.py --human): 1-3 human moves a window - before the first buyer or after the
    last (even / odd windows), then at a third and two thirds of the buyers - by fixed rules on the world as it is
    then: the human's club H (w.hclub; without one wno x 37 mod clubs) buys the best player of another club, sells its
    worst to another club, or releases its worst / signs the best free agent (sells and releases while H has more than
    SQUAD_MIN: nothing fills it). log: (wno, at, pid, to, price) for sm_run's SM_RUN_HUMAN."""
    def __init__(self):
        self.log = []

    def __call__(self, w, wno, at, nbuy):
        nc = len(w.clubs)
        h = w.hclub if w.hclub is not None else wno * 37 % nc
        pos = [0 if wno % 2 == 0 else nbuy, nbuy // 3, 2 * nbuy // 3][:1 + wno % 3]
        for j, a in enumerate(pos):
            if a != at:
                continue
            H = w.clubs[h]
            t = (wno + j) % 3
            free = lambda p: p.moved_w != wno                     # noqa: E731
            if t == 0:                                  # H buys the best of S
                S = w.clubs[(h + 1 + 101 * j + wno) % nc]
                ps = [w.players[x] for x in S.players if free(w.players[x])]
                if S is H or len(S.players) <= I.SQUAD_MIN or len(H.players) >= I.SQUAD_MAX or not ps:
                    continue
                p = min(ps, key=lambda p: (-p.q, p.id))
                mv = (p, H.idx, w.val(p))
            elif t == 1:                                # H sells its worst to S
                S = w.clubs[(h + 3 + 7 * j + wno) % nc]
                ps = [w.players[x] for x in H.players if free(w.players[x])]
                if S is H or len(S.players) >= I.SQUAD_MAX or len(H.players) <= I.SQUAD_MIN or not ps:
                    continue
                p = min(ps, key=lambda p: (p.q, p.id))
                mv = (p, S.idx, w.val(p) // 2)
            elif wno // 3 % 2 == 0:                     # H releases its worst
                ps = [w.players[x] for x in H.players if free(w.players[x])]
                if not ps or len(H.players) <= I.SQUAD_MIN:
                    continue
                p = min(ps, key=lambda p: (p.q, p.id))
                mv = (p, FA, 0)
            else:                                       # H signs the best free agent
                ps = [p for p in w.players if p.club == FA and free(p)]
                if not ps or len(H.players) >= I.SQUAD_MAX:
                    continue
                p = min(ps, key=lambda p: (-p.q, p.id))
                mv = (p, H.idx, 0)
            self.log.append((wno, at, mv[0].id, mv[1], mv[2]))
            w.note_move(mv[0], mv[1], mv[2], wno)


class TestHuman2:
    """The exe's week rule (MC 12/11): a window of W weeks; week k's human moves are noted at buyer
    share(k + 1) = ceil((k + 1) x nbuy / W), with from_seen = where the human saw the player (the week's start: the
    CPU moves of the week are not shown yet). "Contested": at each share, club H = wno x 37 mod clubs buys a player a
    CPU club took in that week's block (preferring one whose seller has spent the money, so its cash goes negative,
    then one the buyer released again), so the undo runs; odd shares add a plain buy from the week-start state. H is
    w.hclub (without one wno x 37 mod clubs); a full H releases its worst first (nothing else trims it).
    log: (wno, at, pid, to, price, from_seen) for sm_run's SM_RUN_HUMAN."""
    def __init__(self, weeks=(8, 4)):
        self.weeks, self.log, self.negative, self.rereleased, self.contested = weeks, [], 0, 0, 0
        self.blk = 0

    def __call__(self, w, wno, at, nbuy):
        W = self.weeks[wno % 2]
        shares = sorted({-(-(k * nbuy) // W) for k in range(1, W + 1)})
        if at == 0:
            self.blk = len(w.moves)
        if at not in shares or at == 0:
            return
        nc = len(w.clubs)
        h = w.hclub if w.hclub is not None else wno * 37 % nc
        H = w.clubs[h]

        def room():                                      # a full H releases its worst (the human's own release)
            if len(H.players) < I.SQUAD_MAX:
                return
            ps = [w.players[x] for x in H.players if w.players[x].moved_w != wno]
            if ps:
                p = min(ps, key=lambda p: (p.q, p.id))
                self.log.append((wno, at, p.id, FA, 0, h))
                w.note_move(p, FA, 0, wno, h)
        block = range(self.blk, len(w.moves))
        last = {}
        for i in block:                                  # each player's first CPU move in the block: where he was
            m = w.moves[i]
            if m[1] in w.CPU_KINDS and m[3] not in last:
                last[m[3]] = i
        cands = []
        for pid, i in last.items():
            m = w.moves[i]
            p = w.players[pid]
            if m[1] == 'release' or m[4] == h or p.club == h or p.club == RETIRED:
                continue
            fs = m[4]
            neg = fs >= 0 and w.clubs[fs].cash < m[6]
            rel = p.club == FA
            cands.append((not neg, not rel, pid, fs))
        cands.sort()
        if cands:
            room()
        if cands and len(H.players) < I.SQUAD_MAX:
            neg, rel, pid, fs = cands[0]
            p = w.players[pid]
            self.negative += not neg
            self.rereleased += not rel
            self.contested += 1
            self.log.append((wno, at, pid, h, w.val(p), fs))
            w.note_move(p, h, w.val(p), wno, fs)
        if shares.index(at) % 2 == 1:
            room()
        if shares.index(at) % 2 == 1 and len(H.players) < I.SQUAD_MAX:
            S = w.clubs[(h + 1 + wno + at) % nc]
            ps = [w.players[x] for x in S.players if w.players[x].moved_w != wno]
            if S is not H and len(S.players) > I.SQUAD_MIN and ps:
                p = min(ps, key=lambda p: (-p.q, p.id))
                self.log.append((wno, at, p.id, h, w.val(p), S.idx))
                w.note_move(p, h, w.val(p), wno, S.idx)
        self.blk = len(w.moves)



class TestHumanB(TestHuman2):
    """TestHuman2 plus the human's B team B = w.hclub2 (bteam, MC 12/11): at each of the week shares after
    TestHuman2's moves, an even share calls up B's best player to H for the season (note_move, price 0, from_seen B)
    and bteam's replacement goes into B (note_new: B's nationality, 18 years old, his role, half his q); an odd share
    sends H's worst back to B (note_move, price 0). log lines: TestHuman2's, and ('new', wno, at, club, nat, born,
    role, q, pid) for sm_run's sm_note_new (pid: the id it must return)."""
    def __init__(self, weeks=(8, 4)):
        super().__init__(weeks)
        self.callups = self.returns = self.news = 0

    def __call__(self, w, wno, at, nbuy):
        super().__call__(w, wno, at, nbuy)
        W = self.weeks[wno % 2]
        shares = sorted({-(-(k * nbuy) // W) for k in range(1, W + 1)})
        if at not in shares or at == 0:
            return
        h, b = w.hclub, w.hclub2
        if b is None:                                   # (after a job change: no B team)
            return
        H, B = w.clubs[h], w.clubs[b]
        free = lambda c: [w.players[x] for x in c.players if w.players[x].moved_w != wno]      # noqa: E731
        if shares.index(at) % 2 == 0:
            ps = free(B)
            if not ps or len(H.players) >= I.SQUAD_MAX:
                return
            p = min(ps, key=lambda p: (-p.q, p.id))
            self.log.append((wno, at, p.id, h, 0, b))
            w.note_move(p, h, 0, wno, b)
            self.callups += 1
            born = w.year(w.season) - 18
            n = w.note_new(b, B.nat, born, p.role, p.q // 2)
            self.log.append(('new', wno, at, b, B.nat, born, ROLES.index(p.role), p.q // 2, n.id))
            self.news += 1
        else:
            ps = free(H)
            if not ps or len(B.players) >= I.SQUAD_MAX:
                return
            p = min(ps, key=lambda p: (p.q, p.id))
            self.log.append((wno, at, p.id, b, 0, h))
            w.note_move(p, b, 0, wno, h)
            self.returns += 1



# ---------------------------------------------------------------- skills from q (MC 13/11, the h3 ruling; sm_skills.c)
TMPL_SIZE, TMPL_MASKS = 544, 32                # the exe's dseg_17A184 (8 position masks) + dseg_17A1A4 (16 x 8 templates)
POS0, POSN = (0, 1, 4, 7), (1, 3, 3, 1)        # the roles' game positions (G RB LB D RW LW M A)


def q_skills(q, pos, tmpl, old=None):
    """the record's skills +28..+31 and value +32 (5 bytes) for q16 q at game position pos: the game's own cseg_56B30
    (a made player, old None) or, for a real one (old = his skills[4] + value), the template's step from his value's
    level to q's added to each of his skills (3 bits, flag bit 3 and the top nibble kept, clamped 0..7), value q >> 4"""
    assert 0 <= pos < 8 and 0 <= q <= I.Q_MAX16 and len(tmpl) == TMPL_SIZE
    lvl = lambda price: min(15, price // 3)
    tp = lambda L: struct.unpack_from('<I', tmpl, TMPL_MASKS + L * 32 + pos * 4)[0]
    t1 = tp(lvl(q >> 4))
    if old is None:
        if not pos:
            return bytes((0, 0, 0, 0, t1 & 255))
        sk = t1 | struct.unpack_from('<I', tmpl, pos * 4)[0]
        v = sum(t1 >> 4 * i & 15 for i in range(7)) & 255
    else:
        sk = struct.unpack('>I', bytes(old[:4]))[0]
        if pos:
            t0 = tp(lvl(old[4]))
            for i in range(7):
                n = sk >> 4 * i & 15
                d = max(0, min(7, (n & 7) + (t1 >> 4 * i & 15) - (t0 >> 4 * i & 15)))
                sk = (sk & ~(15 << 4 * i)) | ((n & 8) | d) << 4 * i
        v = q >> 4
    return struct.pack('>I', sk & M32) + bytes((v,))


def gen_pos(role, pid, cnt):
    """a made player's game position: G -> 0; D / M / A -> the role's position with the fewest in cnt[8] (the club's
    records), ties by fnv1a(pid's 4 LE bytes) % ties"""
    ps = [POS0[role] + i for i in range(POSN[role])]
    b = min(cnt[p] for p in ps)
    t = [p for p in ps if cnt[p] == b]
    return t[0] if len(t) == 1 else t[fnv1a(struct.pack('<I', pid & M32)) % len(t)]


def skills_dump(tmpl, olds=b''):
    """sm_run's SM_RUN_SKILLS output (tests/market/sm_run.c skills_dump), from this module"""
    out = bytearray()
    for q in range(I.Q_MAX16 + 1):
        for p in range(8):
            out += q_skills(q, p, tmpl)
    for i in range(0, len(olds), 6):
        for price in range(50):
            out += q_skills(price * 16, olds[i], tmpl, olds[i + 1:i + 6])
    for role in range(4):
        for c in range(27):
            for pid in range(64):
                cnt = [0] * 8
                cnt[POS0[role]] = c % 3
                if role in (1, 2):
                    cnt[POS0[role] + 1], cnt[POS0[role] + 2] = c // 3 % 3, c // 9
                out.append(gen_pos(role, pid * 2654435761 & M32, cnt))
    return bytes(out)


def run(seasons=20, seed=1, profile='realistic', world=WORLD, quiet=False, trace=None, tables_out=None, human=None,
        league='float', host=(), hclub=None, frozen=False, hclub2=None, hjob=None, start=1, plan=None, events=None):
    """v3's run() with the same metrics (report.py reads both); trace: a list of (step, season, n moves, hash
    players, hash clubs); tables_out: a list of every season's final tables (the C runner's input). start: the fresh
    market's first season (sm_init's season; seasons start .. start + seasons - 1, a summer window in each but season 1)"""
    t0 = time.time()
    w = World(seed, profile, world, start, plan)
    w.human = human
    w.hclub = hclub
    w.hclub2 = hclub2
    w.frozen = frozen
    tr = trace if trace is not None else []
    tr.append(('init', start, 0) + w.hashes())
    s1, xi1, rows = {}, {}, []
    titles = defaultdict(Counter)
    groups = sorted(set(w.plan.values()))           # C6: 'A..' 'B..' 'N' 'C..' (slot letter + group name)
    assert all(g[0] in 'ABNC' for g in groups) and all(g == 'N' for g in groups if g[0] == 'N')
    hc = w.clubs[hclub].country if hclub is not None else None
    assert all(w.plan[cn] == 'N' for cn in set(host) | {hc} if cn in w.plan), 'the career / host country is N'
    gset = {g: {cn for cn, x in w.plan.items() if x == g} for g in groups}
    ev = events if events is not None else []

    def mk(g):
        tag = '' if g == 'N' else g
        return Season(w, gset[g], tag) if league == 'float' else SeasonI(w, host, gset[g], tag)

    def end(g, cs, native, sea, fsea=None):
        final = sea.final() if fsea is None else sea.final(fsea.final())
        ev.append(('E', cs, sorted(gset[g] | (set(c for c in w.countries if w.c6[c] < cs and w.plan[c][0] != 'C')
                                              if native else set()), key=lambda c: w.cidx[c]), native, final))
        out = w.season_end(final, ev[-1][2], cs, native)
        tr.append(('season-end' if native else 'country-end', cs, out[2]) + w.hashes())
        return final, out

    def half(leg, gs):
        if gs:
            ev.append(('H', leg, w.season, sorted((c for g in gs for c in gset[g]), key=lambda c: w.cidx[c])))
        for g in gs:
            leagues[g].half(leg)
            if g == 'N' and fhost:
                fhost.half(leg)

    leagues = {}
    fhost = None
    A = [g for g in groups if g[0] == 'A']
    for s in range(start, start + seasons):
        if hjob and s == hjob[0]:                    # a job change: the human takes club hjob[1], no B team (the
            w.hclub, w.hclub2 = hjob[1], None          # old clubs become CPU; C: sm_run's 'job S C')
        for g in groups:
            if g[0] != 'A' or s == start:
                leagues[g] = mk(g)
        fhost = Season(w, gset['N']) if league != 'float' and host and 'N' in gset else None   # the host's own
        nm0 = len(w.moves)
        ms = fs = 0
        freed = 0
        if s > 1:
            ms, fs, k = w.window('summer', 2 * s)
            ev.append(('W', 0, s, 2 * s))
            tr.append(('summer', s, k) + w.hashes())
        if s == start:
            half(0, A)
        half(1, A)
        half(0, [g for g in groups if g[0] != 'A'])
        final = {}
        ret = yo = 0
        for g in A:                                  # slot A: the leagues that started in the last winter
            f, out = end(g, s, False, leagues[g])
            final.update(f)
            ret, yo, freed = ret + out[0], yo + out[1], freed + w.freed
        mw, fw, k = w.window('winter', 2 * s + 1)
        ev.append(('W', 1, s, 2 * s + 1))
        tr.append(('winter', s, k) + w.hashes())
        for g in A:
            leagues[g] = mk(g)
        half(0, A)
        half(1, [g for g in groups if g[0] != 'A'])
        for g in groups:
            if g[0] == 'B':
                f, out = end(g, s, False, leagues[g])
                final.update(f)
                ret, yo, freed = ret + out[0], yo + out[1], freed + w.freed
        nfin = leagues['N'].final() if 'N' in leagues else {}
        if 'N' in leagues and fhost:
            nfin = leagues['N'].final(fhost.final())
        final.update(nfin)
        if tables_out is not None:
            tables_out.append(final)
        row = {'season': s, 'year': f'{START_YEAR + s - 1}-{(START_YEAR + s) % 100:02d}',
               'moves_summer': ms, 'moves_winter': mw, 'fills': fs + fw}
        pl, ch, gap, gi, rho_pts = {}, {}, {}, {}, {}
        for cn in TOP:
            if (cn, 0) not in final:
                continue
            order = [i for i, _, _ in final[(cn, 0)]]
            st = [w.strength(w.clubs[i]) for i in order]
            pts = [x[1] for x in final[(cn, 0)]]
            rho_pts[cn] = spearman(pts, st)
            ch[cn] = w.clubs[order[0]].name
            titles[cn][w.clubs[order[0]].name] += 1
            srt = sorted(st, reverse=True)
            gap[cn] = (sum(srt[:4]) - sum(srt[-4:])) / 4
            gi[cn] = gini(st)
            if s == start:
                s1[cn] = {i: w.strength(w.clubs[i]) for i in order}
                xi1.update({i: set(w.xi_ids(w.clubs[i])) for i in order})
            common = [i for i in order if i in s1[cn]]
            pl[cn] = spearman([s1[cn][i] for i in common], [w.strength(w.clubs[i]) for i in common])
        act = [p for c in w.clubs for p in (w.players[x] for x in c.players)]
        tops = {i for cn in TOP if (cn, 0) in final for i, _, _ in final[(cn, 0)]}
        mv = Counter(m[5] for m in w.moves[nm0:] if m[1] in ('summer', 'winter', 'summer-free', 'winter-free'))
        row.update({
            'rho_points_strength': rho_pts, 'champion': ch, 'top4_bottom4_gap': gap, 'gini': gi,
            'rho_vs_season1': pl, 'players': len(act), 'mean_q': sum(p.q for p in act) / len(act) / I.Q16,
            'mean_age': sum(w.age(p) for p in act) / len(act),
            'orig_share': sum(1 for p in act if not p.gen) / w.n_orig,
            'gk_min': min(c.rc['G'] for c in w.clubs),
            'squad_min': min(len(c.players) for c in w.clubs), 'squad_max': max(len(c.players) for c in w.clubs),
            'squad_mean': sum(len(c.players) for c in w.clubs) / len(w.clubs),
            'free_agents': sum(1 for p in w.players if p.club == FA), 'checked': w.check(), 'sidecar': w.sidecar(),
            'free_signings': sum(1 for m in w.moves[nm0:] if m[1].endswith('-free')),
            'top_moves_per_club': sum(mv[i] for i in tops) / max(1, len(tops)),
            'all_moves_per_club': sum(mv.values()) / len(w.clubs),
            'xi_kept': sum(len(xi1[i] & set(w.xi_ids(w.clubs[i]))) for i in xi1) / max(1, 11 * len(xi1)),
        })
        ev.append(('E', s, sorted((c for c in w.countries if w.c6[c] < s and w.plan[c][0] != 'C'),
                                  key=lambda c: w.cidx[c]), True, nfin))
        out = w.season_end(nfin, ev[-1][2], s, True)
        tr.append(('season-end', s, out[2]) + w.hashes())
        ret, yo, freed = ret + out[0], yo + out[1], freed + w.freed
        for g in groups:                             # slot C: after the native end, before the next summer
            if g[0] == 'C':
                f, out = end(g, s, False, leagues[g])
                ret, yo, freed = ret + out[0], yo + out[1], freed + w.freed
        row['retired'], row['youth'], row['contracts_ended'] = ret, yo, freed
        rows.append(row)
        if not quiet:
            print(f"s{s:2d} {row['year']} moves {ms:5d}+{mw:4d} fills {row['fills']:4d} q {row['mean_q']:.2f} "
                  f"age {row['mean_age']:.1f} orig {row['orig_share']:.2f} gkmin {row['gk_min']} "
                  f"rho1 ENG {pl.get('ENG', 0):.2f} ITA {pl.get('ITA', 0):.2f} "
                  f"champ ENG {ch.get('ENG')} / ITA {ch.get('ITA')} ({time.time() - t0:.0f}s)", flush=True)
    hp, hc = w.hashes()
    return {'seed': seed, 'profile': profile, 'seasons': seasons, 'rules_version': f'{I.RULES_VERSION}i',
            'world': os.path.basename(world), 'rows': rows, 'titles': {k: dict(v) for k, v in titles.items()},
            'state_hash': f'{hp:08x}{hc:08x}', 'moves_total': len(w.moves), 'seconds': round(time.time() - t0, 1)}, w


def check_ends(w, cs):
    """MC's C6 point 6 (22/11, replaces the cal.py check of the design): after career season cs's native end every
    country has had exactly ONE season end in cs - two are refused by season_end itself (c6 must be cs - 1), none here"""
    miss = [c for c in w.countries if w.c6[c] != cs]
    assert not miss, ('no season end in career season', cs, miss)


def share(nbuy, w, W):
    """row 13 (MC 22/11 Q5): the buyers a window of W weeks has done after its week w's end (w = 0 .. W - 1)"""
    return (nbuy * (w + 1) + W - 1) // W


def run_weeks(seasons=20, seed=1, profile='realistic', world=WORLD, career=None, start=1, trace=None, events=None,
              cal_world=None, frame=None):
    """row 13 (MC 22/11): the market by career weeks - every country's own transfer windows as window instances
    (cal.groups: countries with the same kind / B' / E' in the career frame; the default windows for clubs of
    countries without a pack), C6 ends at each country's E, the native end at the roll. career: the career country
    (pack dir, e.g. 'ita'): its S is the frame's first week, it ends at the native end. The float league (Season)
    plays each end group's leg 0 47 weeks before its end, leg 1 at its end. At each week end t, fixed order (Q5):
    (1) legs; (2) the open instances in (B', g) order step to share(t - B'), those with E' = t close; (3) season
    ends with E <= t not ended in this career season, by E then country; (4) instances with B' = t + 1 begin, by g
    (t = S - 1: the season's start, after the native end; none at S in season 1, as run()). Q5 = B (Davide 22/11,
    MC's C6 ruling): windows by their real dates (cal.place, no clip) - one whose B' < S opens at B' + 96 and stays
    open across the roll (native end, season += 1); its wno and stream key are its begin season's, its share runs on
    absolute weeks (96 x season + w); a run ends with the instances still open as they are. Groups: home sets (Q9;
    one with no club at home in it never opens); g: the group's smallest home id (hidx). events: ('G', kind, season,
    wno, g, home ids ascending), ('S', season, g, upto), ('X', season, g), ('H', leg, season, countries), ('E', cs, countries, native,
    final). trace: as run()'s, a window's line at its close"""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import cal
    cw = cal_world if cal_world is not None else cal.world(world)
    w = World(seed, profile, world, start)
    tr = trace if trace is not None else []
    ev = events if events is not None else []
    tr.append(('init', start, 0) + w.hashes())
    S = cw[career]['S'] if frame is None else frame   # (frame: the career season's first week, a twin's override)
    CN = {cc: cc.upper() for cc in cw}
    gs = {}
    for cc, m in cw.items():
        for kind, b, e, _ in m['transfer']:
            gs.setdefault((kind,) + cal.place(b, e, S), set()).add(CN[cc])
    pw = {CN[cc] for cc, m in cw.items() if m['transfer']}
    dh = {h for h in w.hidx if h not in pw}           # (homes without pack windows: the default windows' groups)
    if dh:
        for kind, b, e in (('summer', S, S + cal.W_SUMMER - 1), ('winter', S + 40, S + 40 + cal.W_WINTER - 1)):
            gs.setdefault((kind, b, e), set()).update(dh)
    plan = []
    for (kind, b, e), cs in gs.items():
        hs = frozenset(h for h in cs if h in w.hidx)  # (a group with no club at home in it never opens)
        if hs:                                        # (Q5 = B: b' < S opens at b' + 96, across the roll)
            plan.append((cal.frame_begin(b, S), min(w.hidx[h] for h in hs), kind, e - b, hs))
    plan.sort(key=lambda x: (x[0], x[1]))
    endw = {}                                        # C6: country -> E' (None: native)
    for cc, m in cw.items():
        cn = CN[cc]
        if cn not in w.countries:
            continue
        e = m['end']
        endw[cn] = None if (e is None or e[1] == 'native' or cn == CN[career]) else S + (e[0] - S) % 96
    egroups = defaultdict(set)
    for cn, e in endw.items():
        egroups[e].add(cn)
    seas = {e: Season(w, cs, '' if e is None else f'E{e}') for e, cs in egroups.items()}
    legged = {e: False for e in egroups}

    def leg(e, k):
        cs = egroups[e]
        ev.append(('H', k, w.season, sorted(cs, key=lambda c: w.cidx[c])))
        seas[e].half(k)

    for e in egroups:                                 # (a group whose leg 0 fell before the career start: at once)
        if e is not None and e - 47 < S:
            leg(e, 0)
            legged[e] = True
    opn = []                                          # (Q5 = B: instances stay open across the roll)
    for s in range(start, start + seasons):
        ended = set()

        def begin(t):
            for b, g, kind, ln, cs in plan:
                if b == t + 1 and not (s == 1 and b == S):
                    k = 1 if kind == 'winter' else 0
                    wno = 2 * s + k
                    win = w.window_begin(kind, wno, cs, g)
                    win.b, win.e = 96 * s + b, 96 * s + b + ln   # (MC C6 3: absolute weeks, 96 x season + w; the
                    opn.append(win)                              #  begin season keeps wno and the stream key)
                    ev.append(('G', k, w.season, wno, g, sorted(w.hidx[h] for h in cs)))
            opn.sort(key=lambda x: (x.b, x.g))

        begin(S - 1)
        for t in range(S, S + 96):
            for e in egroups:                         # (1) legs
                if e is not None and t == (e - 47 if e - 47 >= S else e - 47 + 96) and not legged[e]:
                    leg(e, 0)
                    legged[e] = True
            if t == S + 47 and None in egroups:
                leg(None, 0)
            T = 96 * s + t
            for win in list(opn):                     # (2) the open instances
                W = win.e - win.b + 1
                if T < win.e:
                    up = share(len(win.buyers), T - win.b, W)
                    w.window_step(win, up)
                    ev.append(('S', w.season, win.g, up))
                else:
                    _, _, k = w.window_close(win)
                    opn.remove(win)
                    ev.append(('X', w.season, win.g))
                    tr.append((win.kind, s, k) + w.hashes())
            for e in sorted(x for x in egroups if x is not None and x == t):   # (3) season ends
                leg(e, 1)
                cs = sorted(egroups[e], key=lambda c: w.cidx[c])
                final = seas[e].final()
                ev.append(('E', s, cs, False, final))
                out = w.season_end(final, cs, s, False)
                tr.append(('country-end', s, out[2]) + w.hashes())
                ended |= set(cs)
                seas[e] = Season(w, egroups[e], f'E{e}')
                legged[e] = False
            if t < S + 95:
                begin(t)                              # (4) the next week's begins
        if None in egroups:                           # the native end: the native group + every country not ended
            leg(None, 1)
        final = seas[None].final() if None in egroups else {}
        cs = sorted({c for c in w.countries if c not in ended}, key=lambda c: w.cidx[c])
        ev.append(('E', s, cs, True, final))
        out = w.season_end(final, cs, s, True)
        check_ends(w, s)
        tr.append(('season-end', s, out[2]) + w.hashes())
        if None in egroups:
            seas[None] = Season(w, egroups[None], '')
    return w, tr, ev


def write(out, res, w, trace):
    os.makedirs(out, exist_ok=True)
    fn = os.path.join(out, f"run-{res['profile']}-s{res['seed']}-n{res['seasons']}.json")
    json.dump(res, open(fn, 'w'), indent=1)
    with open(fn.replace('.json', '-moves.tsv'), 'w') as f:
        for m in w.moves:
            f.write('\t'.join(map(str, m)) + '\n')
    with open(fn.replace('.json', '-trace.tsv'), 'w') as f:
        for t in trace:
            f.write(f'{t[0]}\t{t[1]}\t{t[2]}\t{t[3]:08x}\t{t[4]:08x}\n')
    return fn


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--seasons', type=int, default=20)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--profile', default='realistic', choices=sorted(I.PROFILES))
    ap.add_argument('--out', default=os.path.expanduser('~/swos-mod/internal/cpumarket/v3i'))
    a = ap.parse_args()
    tr = []
    res, w = run(a.seasons, a.seed, a.profile, trace=tr)
    print('->', write(a.out, res, w, tr), res['state_hash'])
