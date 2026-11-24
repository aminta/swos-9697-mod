"""CPU market (4.3) oracle: a CPU-CPU transfer market played season after season on the World 2026-27 data, outside
the game (no exe, no DOSBox), to check the rules before they are coded in C.

One seed decides everything: the same seed and rules give the same seasons, byte for byte (state_hash()).

Model (rules.py holds every number):
- seasons: the league tables only (double round robin per division, Poisson goals from the best XI's strength),
  promotions / relegations between levels from the packs (parallel groups = one level). Cups, Europe, split
  seasons and play-offs are not played (declared simplification: they move money and places, not squads).
- ageing and retirement: pure functions of (seed, player id, season), so the game never has to store them.
- youngsters: 1-3 a club a season, below the club's starters' median.
- money: a level income (a share of the level's median squad value, season 1) x the place x the club's brand;
  a share of it is free for transfers; sales add to it. CPU clubs have no wages in the game, none here either.
- market: a summer and a January window; needs first (a role under its target), then upgrades of the weakest
  starter; caps: arrivals a window, the level's strength cap, squad 16..25, 2 goalkeepers, the role minima.
- the human club is left out (no human in the oracle).

Usage: python3 tools/cpumarket/oracle.py [--seasons 20] [--seed 1] [--profile realistic|calm] [--out DIR]
"""
import argparse
import bisect
import csv
import glob
import hashlib
import json
import math
import os
import random
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules as R  # noqa: E402

WORLD = os.environ.get('CPUM_WORLD',
                       os.path.expanduser('~/swos-mod/internal/world2526/world5tm-403c19'))
SKILLS = ('pa', 've', 'he', 'ta', 'co', 'sp', 'fi')
ROLES = ('G', 'D', 'M', 'A')
START_YEAR = 2026
TOP = ('ENG', 'ESP', 'ITA', 'GER', 'FRA', 'POR', 'NED', 'BRA', 'ARG', 'TUR', 'SCO', 'BEL')


class P:
    __slots__ = ('id', 'name', 'nat', 'role', 'pos', 'born', 'q', 'prof', 'club', 'orig', 'gen', 'filler',
                 'fa_since', 'moved_w')

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


class C:
    __slots__ = ('idx', 'key', 'name', 'country', 'kind', 'div', 'players', 'income', 'cash', 'brand', 'place',
                 'nplace', 'arrivals', 'sold_starters', '_s', 'level_key', 'rc', 'nat', 'streak')

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
        self.players = []
        self.streak = 0                           # consecutive titles (v3 damper)
        self._s = None
        self.rc = Counter()                       # players per role


def pure_rng(*xs):
    h = 0
    for x in xs:
        h = (h * 1000003 + x + 0x9E3779B1) & 0xFFFFFFFFFFFF
    return random.Random(h)


def curve(tab, x):
    for lim, v in tab:
        if x <= lim:
            return v
    return tab[-1][1]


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


class World:
    def __init__(self, seed, profile, world=WORLD):
        self.seed = seed
        self.prof = R.PROFILES[profile]
        self.profile = profile
        self.rng = random.Random(seed)
        self.players, self.clubs, self.countries = [], [], {}
        self.moves = []
        self.fa = []                      # free agents (pids)
        self.load(world)
        self.season = 1
        self.names = self._names()
        self.profs = {r: [p.prof for p in self.players if p.role == r][:2000] for r in ROLES}
        self.init_money()
        act = [self.players[x].q for c in self.clubs for x in c.players]
        self.q0, self.drift = sum(act) / len(act), 0.0          # season 1's mean q

    # ---------------------------------------------------------------- data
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
                self.countries.setdefault(os.path.basename(d).upper(), self._levels(league, d, byk))
            for r in csv.DictReader(open(os.path.join(d, 'players.csv'), encoding='utf-8')):
                c = byk[r['club']]
                sk = [int(r[k].rstrip('*')) for k in SKILLS]
                q = float(r['price'])
                tot = sum(sk)
                prof = tuple(x / tot for x in sk) if tot else (1 / 7,) * 7
                p = P(id=len(self.players), name=r['name'], nat=int(r['nat']), role=r['role'], pos=r['position'],
                      born=int(r['born']) if r['born'].isdigit() else R.BORN_MISSING, q=q, prof=prof, club=c.idx,
                      orig=c.idx, gen=False, filler=False, fa_since=None, moved_w=-1)
                self.players.append(p)
                self.add(c, p.id)
        self.n_orig = len(self.players)

    def _levels(self, league, d, byk):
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

    def level_of(self, c):
        if c.div is None:
            return (c.kind, 0)
        lv = self.countries[c.country]['levels'] if c.country in self.countries else None
        if lv is None:
            return (c.country, 0)
        for L, ds in enumerate(lv):
            if c.div in ds:
                return (c.country, L)
        return (c.country, 0)

    def age(self, p, year=None):
        return (year or START_YEAR + self.season - 1) - p.born

    def val(self, p):
        return R.value(p.q, self.age(p))

    # ---------------------------------------------------------------- strength
    def xi(self, c):
        by = defaultdict(list)
        for pid in c.players:
            p = self.players[pid]
            by[p.role].append(p.q)
        for v in by.values():
            v.sort(reverse=True)
        xi, rest = [], []
        for r in ROLES:
            n = R.XI[r]
            xi += by[r][:n]
            if r != 'G':
                rest += by[r][n:]
                xi += [None] * max(0, n - len(by[r]))
        if not by['G']:
            xi[0:0] = [0.0]
        rest.sort(reverse=True)
        out = []
        for x in xi:
            if x is None:
                out.append(rest.pop(0) if rest else 0.0)
            else:
                out.append(x)
        return out

    def xi_ids(self, c):
        by = defaultdict(list)
        for pid in c.players:
            by[self.players[pid].role].append((self.players[pid].q, pid))
        out = []
        for r in ROLES:
            out += [pid for _, pid in sorted(by[r], reverse=True)[:R.XI[r]]]
        return out

    def strength(self, c):
        if c._s is None:
            x = self.xi(c)
            c._s = sum(x) / len(x)
        return c._s

    def add(self, c, pid):
        c.players.append(pid)
        c.rc[self.players[pid].role] += 1
        c._s = None

    def rem(self, c, pid):
        c.players.remove(pid)
        c.rc[self.players[pid].role] -= 1
        c._s = None

    def dirty(self, *cs):
        for c in cs:
            c._s = None

    # ---------------------------------------------------------------- money
    def squad_value(self, c):
        return sum(self.val(self.players[pid]) for pid in c.players)

    def init_money(self):
        sv = {c.idx: self.squad_value(c) for c in self.clubs}
        by = defaultdict(list)
        for c in self.clubs:
            c.level_key = self.level_of(c)
            by[c.level_key].append(sv[c.idx])
        self.level_base = {k: R.INCOME_SHARE * sorted(v)[len(v) // 2] for k, v in by.items()}
        xs = defaultdict(list)
        for c in self.clubs:
            xs[c.level_key] += self.xi(c)
            nats = Counter(self.players[pid].nat for pid in c.players)
            c.nat = nats.most_common(1)[0][0] if nats else 0      # the club's youngsters' nationality
        self.level_youth = {k: sorted(v)[len(v) // 2] for k, v in xs.items()}   # season 1, fixed
        med = {k: sorted(v)[len(v) // 2] for k, v in by.items()}
        for c in self.clubs:
            m = med[c.level_key] or 1.0
            c.brand = max(-1.5, min(1.5, math.log(max(sv[c.idx], 1.0) / max(m, 1.0))))
            c.place, c.nplace = None, None
            c.income = self.income(c)
            c.cash = R.TRANSFER_SHARE * c.income
            c.arrivals = 0
            c.sold_starters = 0

    def income(self, c):
        base = self.level_base.get(c.level_key) or min(self.level_base.values())
        f = 1.0
        if c.place is not None and c.nplace and c.nplace > 1:
            hi, lo = R.PLACE_FACTOR
            f = hi + (lo - hi) * (c.place / (c.nplace - 1))
        return base * f * math.exp(R.BRAND_WEIGHT * c.brand)

    # ---------------------------------------------------------------- season
    def poisson(self, lam):
        L, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= self.rng.random()
            if p <= L:
                return k
            k += 1

    def play_half(self, tables, leg):
        for (cn, dv), t in tables.items():
            ids = t['ids']
            n = len(ids)
            for i in range(n):
                for j in range(i + 1, n):
                    h, a = (ids[i], ids[j]) if leg == 0 else (ids[j], ids[i])
                    d = self.strength(self.clubs[h]) - self.strength(self.clubs[a])
                    gh = self.poisson(R.GOALS_HOME * math.exp(R.STRENGTH_K * d))
                    ga = self.poisson(R.GOALS_AWAY * math.exp(-R.STRENGTH_K * d))
                    for x, gf, gaa in ((h, gh, ga), (a, ga, gh)):
                        r = t['row'][x]
                        r[0] += 1
                        r[1] += 3 if gf > gaa else 1 if gf == gaa else 0
                        r[2] += gf - gaa
                        r[3] += gf

    def new_tables(self):
        tables = {}
        for cn, co in self.countries.items():
            for dv, ids in co['clubs'].items():
                if len(ids) >= 2:
                    tables[(cn, dv)] = {'ids': list(ids), 'row': {i: [0, 0, 0, 0] for i in ids}}
        return tables

    def standings(self, t):
        key = {i: (r[1], r[2], r[3], self.rng.random()) for i, r in t['row'].items()}
        return sorted(t['ids'], key=lambda i: key[i], reverse=True)

    def promote(self, tables, final):
        """Promotions / relegations between consecutive levels; k = max(relegated above, promoted below), so a
        level keeps its size; parallel groups: their own promoted / relegated first, the rest by points a game."""
        row = {i: tables[k]['row'][i] for k in final for i in final[k]}
        ppg = lambda i: row[i][1] / max(1, row[i][0])
        for cn, co in self.countries.items():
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
                rest = sorted((i for d in lo for i in final[(cn, d)] if i not in upc), key=lambda i: -ppg(i))
                upc += rest[:max(0, k - len(upc))]
                down, upc = down[:k], upc[:k]
                moved.update(down + upc)
                plan.append((up, lo, down, upc))
            for up, lo, down, upc in plan:
                for i in down + upc:
                    co['clubs'][self.clubs[i].div].remove(i)
            for up, lo, down, upc in plan:
                for grp, movers in ((up, upc), (lo, down)):
                    for i in movers:
                        d = max(grp, key=lambda d: (co['size'][d] - len(co['clubs'][d]), -d))
                        co['clubs'][d].append(i)
                        self.clubs[i].div = d
                for i in down + upc:
                    c = self.clubs[i]
                    c.level_key = self.level_of(c)

    def season_end(self, tables, final):
        year = START_YEAR + self.season       # ages at the next season's start
        for (cn, dv), order in final.items():
            for k, i in enumerate(order):
                c = self.clubs[i]
                c.place, c.nplace = k, len(order)
                c.streak = c.streak + 1 if k == 0 else 0
                c.brand = c.brand * (1 - R.BRAND_DECAY) + R.BRAND_SUCCESS * (1 - 2 * k / max(1, len(order) - 1))
        self.promote(tables, final)
        retired = 0
        for p in self.players:
            if p.club is None:
                continue
            a = year - p.born
            ae = a - (R.GK_AGE_SHIFT if p.role == 'G' else 0)
            pr = pure_rng(self.seed, p.id, self.season)
            p.q = max(0.0, min(float(R.Q_MAX), p.q + curve(R.AGE_CURVE, ae) + pr.gauss(0, R.AGE_NOISE)))
            ar = a - (R.RETIRE_GK_SHIFT if p.role == 'G' else 0)
            if pr.random() < curve(R.RETIRE, ar) or (p.club == -1 and (a >= 31 or self.season - p.fa_since >= 1)):
                self.retire(p)
                retired += 1
        freed = 0
        for c in self.clubs:
            xi = set(self.xi_ids(c))
            for pid in list(c.players):
                p = self.players[pid]
                if pid not in xi and len(c.players) > R.SQUAD_MIN and c.rc[p.role] > R.ROLE_MIN[p.role] and \
                        pure_rng(self.seed, pid, self.season, 2).random() < self.prof['contract_end']:
                    self.rem(c, pid)
                    p.club, p.fa_since = -1, self.season + 1
                    self.fa.append(pid)
                    freed += 1
        self.freed = freed
        self.season += 1
        act = [self.players[x].q for c in self.clubs for x in c.players]
        self.drift = sum(act) / len(act) - self.q0
        youth = 0
        svs = defaultdict(list)                     # v3 wage drag: squad value vs the level's median, now
        for c in self.clubs:
            svs[c.level_key].append(self.squad_value(c))
        smed = {k: sorted(v)[len(v) // 2] or 1.0 for k, v in svs.items()}
        for c in self.clubs:
            for _ in range(pure_rng(self.seed, c.idx, self.season, 9).randint(*R.YOUTH_PER_SEASON)):
                if len(c.players) < R.SQUAD_MAX:
                    self.make_player(c, youth=True)
                    youth += 1
            c.income = self.income(c)
            c.cash = min(c.cash + self.transfer_share(c, smed) * c.income, R.CASH_CAP * c.income)
            self.dirty(c)
        return retired, youth

    def retire(self, p):
        if p.club == -1:
            self.fa.remove(p.id)
        elif p.club is not None:
            self.rem(self.clubs[p.club], p.id)
        p.club = None

    def make_player(self, c, youth=False, role=None):
        """A youngster (youth) or a filler. Its record is a pure function of (seed, club, season, slot, role,
        its starting q): the sidecar stores only id, club, q and role (6 B), never the record."""
        cnt = c.rc
        if role is None:
            role = max(ROLES, key=lambda r: (R.ROLE_TARGET[r] - cnt[r], r))
        slot = len(self.players)
        pr = pure_rng(self.seed, c.idx, self.season, slot, 7)
        xs = sorted(self.xi(c))                     # the club's own level now (the sidecar keeps q: 1 B)
        med = xs[len(xs) // 2] if xs else self.level_youth.get(c.level_key, 5.0)
        if youth:
            ym = (1 - R.YOUTH_LEVEL_MIX) * med + R.YOUTH_LEVEL_MIX * self.level_youth.get(c.level_key, med)
            q = pr.gauss(ym - R.YOUTH_Q_BELOW - R.YOUTH_FEEDBACK * self.drift, R.YOUTH_Q_SD)
            age = pr.randint(*R.YOUTH_AGE)
        else:                                       # a filler: the level's bench
            q = med - 4 + pr.gauss(0, 2)
            age = pr.randint(20, 30)
        nat = c.nat
        first, last = self.names
        nm = ' '.join(x for x in (pr.choice(first[nat]) if first[nat] else '',
                                  pr.choice(last[nat]) if last[nat] else 'PLAYER') if x)
        same = self.profs[role]
        prof = pr.choice(same) if same else (1 / 7,) * 7
        p = P(id=slot, name=nm, nat=nat, role=role, pos=role, born=START_YEAR + self.season - 1 - age,
              q=max(0.0, min(float(R.Q_MAX), q)), prof=prof, club=c.idx, orig=None, gen=True, filler=not youth,
              fa_since=None, moved_w=-1)
        self.players.append(p)
        self.add(c, p.id)
        return p

    # ---------------------------------------------------------------- market
    def transfer_share(self, c, smed):
        """v3: wages eat the transfer money of a squad far above its level (ratio = value / level median)."""
        ratio = self.squad_value(c) / smed[c.level_key]
        return R.TRANSFER_SHARE / (1.0 + R.WAGE_K * max(0.0, ratio - R.WAGE_FREE))

    def window(self, kind, wno):
        prof = self.prof
        cap_n = prof['arrivals'][kind]
        # level caps: the 95th percentile of the level's starters
        st = defaultdict(list)
        for c in self.clubs:
            st[c.level_key] += self.xi(c)
        cap = {}
        for k, v in st.items():
            v.sort()
            cap[k] = (v[min(len(v) - 1, int(R.LEVEL_CAP_PCT * len(v)))] + R.LEVEL_CAP_MARGIN, v[len(v) // 4])
        # listed players: over the role target (ageing first, then the weakest)
        listed = set()
        for c in self.clubs:
            c.arrivals, c.sold_starters = 0, 0
            by = defaultdict(list)
            for pid in c.players:
                by[self.players[pid].role].append(self.players[pid])
            tgt = self.targets(c)
            for r, ps in by.items():
                ps.sort(key=lambda p: (self.age(p) < R.SURPLUS_AGE, p.q))
                for p in ps[:max(0, len(ps) - tgt[r])]:
                    listed.add(p.id)
        byrole = {r: sorted((p for p in self.players if p.club is not None and p.role == r),
                            key=lambda p: -p.q) for r in ROLES}      # clubs' players and free agents
        negq = {r: [-p.q for p in byrole[r]] for r in ROLES}
        buyers = [c for c in self.clubs if self.rng.random() < prof['active'][kind]]
        buyers.sort(key=lambda c: -c.income * (0.8 + 0.4 * self.rng.random()))
        n_moves = 0
        for c in buyers:
            hi, lo25 = cap[c.level_key]
            for need in self.needs(c, lo25):
                if c.arrivals >= cap_n:
                    break
                role, lo = need
                p, price = self.find(c, role, lo, hi, byrole[role], negq[role], listed, wno)
                if p is None:
                    continue
                self.transfer(p, c, price, kind, wno, listed)
                n_moves += 1
        fills = self.fix_squads()
        return n_moves, fills

    def targets(self, c):
        return {r: max(R.ROLE_MIN[r], round(R.ROLE_TARGET[r] * R.TARGET_SIZE / sum(R.ROLE_TARGET.values())))
                for r in ROLES}

    def needs(self, c, lo25):
        cnt = c.rc
        tgt = self.targets(c)
        out = []
        for r in ROLES:
            for _ in range(max(0, tgt[r] - cnt[r])):
                out.append((r, lo25 - 2))
        by = defaultdict(list)
        for pid in c.players:
            by[self.players[pid].role].append(self.players[pid].q)
        ups = []                                    # every starter, the weakest first
        for r in ROLES:
            ups += [(q, r) for q in sorted(by[r], reverse=True)[:R.XI[r]]]
        ups.sort()
        um = self.prof['upgrade_min'] + R.SATIATION * min(c.streak, R.SATIATION_MAX)   # v3: champions sit back
        out += [(r, q + um) for q, r in ups]
        return out

    def find(self, c, role, lo, hi, lst, negq, listed, wno):
        """A seller's player of this role with lo <= q <= hi: up to CANDIDATES sampled from that band (home first
        with probability HOME_BIAS); the best q among the acceptable, ties at random."""
        i0, i1 = bisect.bisect_left(negq, -hi), bisect.bisect_right(negq, -lo)
        if i1 <= i0:
            return None, 0
        idx = range(i0, i1) if i1 - i0 <= R.CANDIDATES else self.rng.sample(range(i0, i1), R.CANDIDATES)
        home_first = self.rng.random() < R.HOME_BIAS
        for home in ((True, False) if home_first else (False,)):
            best = []
            for k in idx:
                p = lst[k]
                if p.club is None or p.club == c.idx or p.moved_w == wno:
                    continue
                if p.club == -1:                            # a free agent
                    price = self.val(p) * R.PRICE_FREE
                    if price <= c.cash and (not best or p.q > best[0][0].q):
                        best = [(p, price)]
                    elif price <= c.cash and p.q == best[0][0].q:
                        best.append((p, price))
                    continue
                s = self.clubs[p.club]
                if home and s.country != c.country:
                    continue
                if len(s.players) <= R.SQUAD_MIN or s.rc[role] <= R.ROLE_MIN[role]:
                    continue
                if p.id in listed:
                    price = self.val(p) * R.PRICE_LISTED
                elif s.sold_starters < self.prof['sell_starters'] and \
                        (s.income < c.income or s.streak >= R.EXODUS_STREAK):   # v3: a serial champion's stars go
                    price = self.val(p) * R.PRICE_UNLISTED
                else:
                    continue
                if s.country != c.country:
                    price *= R.PRICE_FOREIGN
                if price > c.cash:
                    continue
                if not best or p.q > best[0][0].q:
                    best = [(p, price)]
                elif p.q == best[0][0].q:
                    best.append((p, price))
            if best:
                return self.rng.choice(best)
        return None, 0

    def transfer(self, p, c, price, kind, wno, listed):
        if p.club == -1:                                    # a free agent
            self.fa.remove(p.id)
            self.add(c, p.id)
            c.cash -= price
            c.arrivals += 1
            p.club, p.moved_w = c.idx, wno
            self.moves.append((self.season, kind + '-free', p.id, -1, c.idx, round(price, 1)))
            if len(c.players) > R.SQUAD_MAX:
                self.release(c)
            return
        s = self.clubs[p.club]
        if p.id not in listed:
            s.sold_starters += 1
        self.rem(s, p.id)
        self.add(c, p.id)
        s.cash += price
        c.cash -= price
        c.arrivals += 1
        p.club, p.moved_w = c.idx, wno
        listed.discard(p.id)
        self.dirty(s, c)
        self.moves.append((self.season, kind, p.id, s.idx, c.idx, round(price, 1)))
        if len(c.players) > R.SQUAD_MAX:
            self.release(c)

    def release(self, c):
        ps = sorted((self.players[pid] for pid in c.players), key=lambda p: (p.q, -self.age(p)))
        cnt = Counter(p.role for p in ps)
        for p in ps:
            if cnt[p.role] > R.ROLE_MIN[p.role]:
                self.rem(c, p.id)
                p.club, p.fa_since = -1, self.season
                self.fa.append(p.id)
                return

    def fix_squads(self):
        fills = 0
        for c in self.clubs:
            while len(c.players) > R.SQUAD_MAX:
                self.release(c)
            for r in ROLES:
                while c.rc[r] < R.ROLE_MIN[r]:
                    self.sign_fa_or_fill(c, r)
                    fills += 1
            while len(c.players) < R.SQUAD_MIN:
                r = min(ROLES, key=lambda r: c.rc[r] - R.ROLE_TARGET[r])
                self.sign_fa_or_fill(c, r)
                fills += 1
        return fills

    def sign_fa_or_fill(self, c, role):
        best = None
        for pid in self.fa:
            p = self.players[pid]
            if p.role == role and (best is None or p.q > best.q):
                best = p
        if best is not None:
            self.fa.remove(best.id)
            best.club = c.idx
            self.add(c, best.id)
            self.moves.append((self.season, 'free', best.id, -1, c.idx, 0))
        else:
            self.make_player(c, role=role)

    # ---------------------------------------------------------------- checks / metrics
    def check(self):
        seen = {}
        for c in self.clubs:
            for pid in c.players:
                assert pid not in seen, ('duplicate', pid, c.idx, seen[pid])
                seen[pid] = c.idx
                assert self.players[pid].club == c.idx, ('club link', pid)
            assert +c.rc == Counter(self.players[x].role for x in c.players), ('role count', c.idx)
        for pid in self.fa:
            assert pid not in seen and self.players[pid].club == -1, ('fa', pid)
        return len(seen)

    def state_hash(self):
        h = hashlib.sha1()
        for p in self.players:
            h.update(f'{p.id},{p.club},{p.q:.4f};'.encode())
        return h.hexdigest()[:16]

    def sidecar(self):
        moved = sum(1 for p in self.players[:self.n_orig] if p.club is not None and p.club != p.orig)
        gen = sum(1 for p in self.players[self.n_orig:] if p.club is not None)
        bitmap = (self.n_orig + 7) // 8
        return {'moved_orig': moved, 'generated_active': gen,
                'bytes_ids': 32 + bitmap + 4 * moved + 6 * gen,            # generated players regenerated from the seed
                'bytes_records': 32 + bitmap + 4 * moved + 42 * gen}      # generated players stored in full (38 B + club)


def run(seasons=20, seed=1, profile='realistic', world=WORLD, quiet=False):
    t0 = time.time()
    w = World(seed, profile, world)
    s1 = {}
    titles = defaultdict(Counter)
    xi1 = {}                                   # season 1's best XI of the top divisions' clubs
    rows = []
    for s in range(1, seasons + 1):
        tables = w.new_tables()
        nmoves0 = len(w.moves)
        if s > 1:
            ms, fs = w.window('summer', 2 * s)
        else:
            ms, fs = 0, 0
        w.play_half(tables, 0)
        mw, fw = w.window('winter', 2 * s + 1)
        w.play_half(tables, 1)
        final = {k: w.standings(t) for k, t in tables.items()}
        # metrics (before the season end)
        row = {'season': s, 'year': f'{START_YEAR + s - 1}-{(START_YEAR + s) % 100:02d}',
               'moves_summer': ms, 'moves_winter': mw, 'fills': fs + fw}
        pl, ch, gap, gi, rho_pts = {}, {}, {}, {}, {}
        for cn in TOP:
            if (cn, 0) not in final:
                continue
            order = final[(cn, 0)]
            st = [w.strength(w.clubs[i]) for i in order]
            pts = [tables[(cn, 0)]['row'][i][1] for i in order]
            rho_pts[cn] = spearman(pts, st)
            ch[cn] = w.clubs[order[0]].name
            titles[cn][w.clubs[order[0]].name] += 1
            srt = sorted(st, reverse=True)
            gap[cn] = (sum(srt[:4]) - sum(srt[-4:])) / 4
            gi[cn] = gini(st)
            if s == 1:
                s1[cn] = {i: w.strength(w.clubs[i]) for i in order}
                xi1.update({i: set(w.xi_ids(w.clubs[i])) for i in order})
            common = [i for i in order if i in s1[cn]]
            pl[cn] = spearman([s1[cn][i] for i in common], [w.strength(w.clubs[i]) for i in common])
        act = [p for c in w.clubs for p in (w.players[x] for x in c.players)]
        row.update({
            'rho_points_strength': rho_pts, 'champion': ch, 'top4_bottom4_gap': gap, 'gini': gi,
            'rho_vs_season1': pl,
            'players': len(act), 'mean_q': sum(p.q for p in act) / len(act),
            'mean_age': sum(w.age(p) for p in act) / len(act),
            'orig_share': sum(1 for p in act if not p.gen) / w.n_orig,
            'gk_min': min(sum(1 for x in c.players if w.players[x].role == 'G') for c in w.clubs),
            'squad_min': min(len(c.players) for c in w.clubs), 'squad_max': max(len(c.players) for c in w.clubs),
            'squad_mean': sum(len(c.players) for c in w.clubs) / len(w.clubs),
            'free_agents': len(w.fa), 'checked': w.check(), 'sidecar': w.sidecar(),
            'top_moves_per_club': None,
        })
        tops = {i for cn in TOP if (cn, 0) in final for i in final[(cn, 0)]}
        mv = Counter(m[4] for m in w.moves[nmoves0:] if m[1] != 'free')
        row['free_signings'] = sum(1 for m in w.moves[nmoves0:] if m[1].endswith('-free'))
        row['top_moves_per_club'] = sum(mv[i] for i in tops) / max(1, len(tops))
        row['all_moves_per_club'] = sum(mv.values()) / len(w.clubs)
        row['xi_kept'] = sum(len(xi1[i] & set(w.xi_ids(w.clubs[i]))) for i in xi1) / max(1, 11 * len(xi1))
        ret, yo = w.season_end(tables, final)
        row['retired'], row['youth'], row['contracts_ended'] = ret, yo, w.freed
        rows.append(row)
        if not quiet:
            print(f"s{s:2d} {row['year']} moves {ms:5d}+{mw:4d} fills {row['fills']:4d} q {row['mean_q']:.2f} "
                  f"age {row['mean_age']:.1f} orig {row['orig_share']:.2f} gkmin {row['gk_min']} "
                  f"rho1 ENG {pl.get('ENG', 0):.2f} ITA {pl.get('ITA', 0):.2f} ESP {pl.get('ESP', 0):.2f} "
                  f"champ ENG {ch.get('ENG')} / ITA {ch.get('ITA')} ({time.time() - t0:.0f}s)", flush=True)
    return {'seed': seed, 'profile': profile, 'seasons': seasons, 'rules_version': R.RULES_VERSION,
            'world': os.path.basename(world), 'rows': rows, 'titles': {k: dict(v) for k, v in titles.items()},
            'state_hash': w.state_hash(), 'moves_total': len(w.moves), 'seconds': round(time.time() - t0, 1)}, w


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--seasons', type=int, default=20)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--profile', default='realistic', choices=sorted(R.PROFILES))
    ap.add_argument('--out', default=os.path.expanduser('~/swos-mod/internal/cpumarket'))
    a = ap.parse_args()
    res, w = run(a.seasons, a.seed, a.profile)
    os.makedirs(a.out, exist_ok=True)
    fn = os.path.join(a.out, f'run-{a.profile}-s{a.seed}-n{a.seasons}.json')
    json.dump(res, open(fn, 'w'), indent=1)
    with open(fn.replace('.json', '-moves.tsv'), 'w') as f:
        for m in w.moves:
            f.write('\t'.join(map(str, m)) + '\n')
    print('->', fn, res['state_hash'])
