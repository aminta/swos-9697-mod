"""Host tests of the v3i oracle (no exe, no DOSBox): the engine's PRNG bit for bit, determinism, the invariants of
every season, the pure substreams.

python3 tools/cpumarket/test_oracle_i.py      (needs the World 2026-27 packs, CPUM_WORLD); exit 1 on any FAIL
"""
import os
import struct
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_i as O  # noqa: E402
import rules_i as I  # noqa: E402


def test_pcg32_vectors():
    """format/swc_format.c: swc_rng_stream(12345678901, 3, fnv1a('win' + 6 LE)), 4 next + 4 below(97) (the C
    output, 12/11)."""
    assert O.fnv1a(b'win' + struct.pack('<I', 6)) == 1792336463
    r = O.stream(12345678901, 3, 'win', 6)
    assert [r.next() for _ in range(4)] == [2948501521, 690348811, 1566134050, 1357115209]
    assert [r.below(97) for _ in range(4)] == [47, 32, 39, 52]
    r = O.Rng(42, 54)                              # the PCG reference's demo (pcg32-demo: 42, 54)
    assert [r.next() for _ in range(3)] == [0xa15c02b7, 0x7b47f409, 0xba1d3330]


def test_irwin_hall_centred():
    r = O.stream(1, 1, 'age', 0)
    xs = [r.ih(I.AGE_K) for _ in range(20000)]
    m = sum(xs) / len(xs)
    sd = (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5
    assert abs(m) < 1.0 and abs(sd - O.I.ih_sd(I.AGE_K)) < 0.5 and max(abs(x) for x in xs) <= 2 * (I.AGE_K - 1)


def test_same_seed_same_world():
    ta, tb = [], []
    a, _ = O.run(2, 7, 'calm', quiet=True, trace=ta)
    b, _ = O.run(2, 7, 'calm', quiet=True, trace=tb)
    assert ta == tb and a['moves_total'] == b['moves_total']


def test_other_seed_other_world():
    a, _ = O.run(2, 7, 'calm', quiet=True)
    b, _ = O.run(2, 8, 'calm', quiet=True)
    assert a['state_hash'] != b['state_hash']


def test_invariants_every_season():
    res, w = O.run(3, 3, 'realistic', quiet=True)
    for row in res['rows']:
        assert row['gk_min'] >= I.ROLE_MIN['G']
        assert I.SQUAD_MIN <= row['squad_min'] and row['squad_max'] <= I.SQUAD_MAX
    w.check()
    for cn, co in w.countries.items():
        for d, ids in co['clubs'].items():
            assert len(ids) == co['size'][d], (cn, d)
    assert all(0 <= p.q <= I.Q_MAX16 for p in w.players)
    assert all(-2 ** 31 <= c.cash < 2 ** 31 and 0 <= c.income < 2 ** 31 for c in w.clubs)   # (the C module's i32)


def test_youth_gk_only_short_clubs(fill_max=None):
    """MC 15/11 (h3, a + c): the season end's last pass changes ONLY the clubs left short (a role below ROLE_MIN, fewer
    than SQUAD_MIN players or than SQUAD_MIN - ROLE_MIN G outfielders). At every season end of a 6-season World run the
    same world is ended twice, the pass on and off: every other club, player and money is byte-identical; the on world
    adds only youth players (pids after the off world's last, reasons role-min / squad-min) to the short clubs, which
    then are short of nothing (or full, or the reserve SE_FILL_MAX ran out: counted); ageing NO adds none. fill_max:
    the reserve poked (0: the stop path - nothing added, every club as off)"""
    import copy
    stats = {'ends': 0, 'short': 0, 'added': 0, 'stopped': 0}
    ose, keep, oyg = O.World.season_end, O.I.SE_FILL_MAX, O.World.youth_gk

    def youth_gk(self, clubs, cs):            # (the end's scope: the clubs the pass looks at)
        self._scope = {c.idx for c in clubs}
        return oyg(self, clubs, cs)
    if fill_max is not None:
        O.I.SE_FILL_MAX = fill_max
    out = O.I.SQUAD_MIN - O.I.ROLE_MIN['G']
    short_of = lambda c: any(c.rc[r] < O.I.ROLE_MIN[r] for r in O.ROLES) or len(c.players) < O.I.SQUAD_MIN or \
        len(c.players) - c.rc['G'] < out

    def state(w, skip=()):
        cl = [(c.idx, tuple(c.players), c.cash, c.income, c.brand) for c in w.clubs if c.idx not in skip]
        pl = [(p.id, p.club, p.q, p.born, p.role, p.gen, p.filler) for p in w.players]
        return cl, pl, w.drift, w.season, list(w.moves)

    def season_end(self, *a, **k):
        off = copy.deepcopy(self)
        off.ygk = False
        r = ose(self, *a, **k)
        r0 = ose(off, *a, **k)
        n0 = len(off.players)
        new = self.players[n0:]
        short = {p.club for p in new}
        assert all(p.gen and p.club >= 0 for p in new), 'only youth players are added'
        assert [(p.id, p.club, p.q, p.born) for p in self.players[:n0]] == \
            [(p.id, p.club, p.q, p.born) for p in off.players]
        a1, a0 = state(self, short), state(off, short)
        assert a1[0] == a0[0] and a1[2:4] == a0[2:4], 'a club that was not short changed'
        mv = [m for m in self.moves if m not in off.moves]
        assert self.moves[:len(off.moves)] == off.moves and \
            all(m[1] == 'youth' and m[2] in ('role-min', 'squad-min') for m in mv)
        assert len(new) <= O.I.SE_FILL_MAX
        for c in short:
            assert short_of(off.clubs[c])
            assert [x for x in self.clubs[c].players if x < n0] == off.clubs[c].players
        left = [c.idx for c in self.clubs if c.idx in self._scope and short_of(c) and len(c.players) < O.I.SQUAD_MAX
                and not self.is_h(c.idx)]
        if len(new) < O.I.SE_FILL_MAX:
            assert self.frozen or not left, ('still short with the reserve left', left)
        else:
            stats['stopped'] += len(left)
        assert not self.frozen or not new
        stats['ends'] += 1
        stats['short'] += len(short)
        stats['added'] += len(new)
        return r

    O.World.season_end, O.World.youth_gk = season_end, youth_gk
    try:
        O.run(seasons=6, seed=1, profile='realistic', quiet=True)
        O.run(seasons=3, seed=1, profile='realistic', quiet=True, frozen=True)
    finally:
        O.World.season_end, O.I.SE_FILL_MAX, O.World.youth_gk = ose, keep, oyg
    if fill_max == 0:
        assert stats['added'] == 0 and stats['stopped'] > 0, stats
    else:
        assert stats['added'] > 0, 'the run never left a club short: no proof'
    return f'{stats["ends"]} season ends (reserve {fill_max if fill_max is not None else keep}): {stats["short"]} ' \
           f'short clubs got {stats["added"]} youth players; {stats["stopped"]} left short at the reserve; every ' \
           f'other club byte-identical'


def test_substreams_pure():
    a, b = O.stream(1, 3, 'age', 500), O.stream(1, 3, 'age', 500)
    assert a.next() == b.next()
    assert O.stream(1, 3, 'age', 500).next() != O.stream(1, 4, 'age', 500).next()
    assert O.stream(1, 3, 'age', 500).next() != O.stream(1, 3, 'cend', 500).next()


def test_league_driver():
    """SeasonI: every club 2(n-1) games, v3's goal rate (1.40 + 1.10 for equal teams: ~2.5 a match), a home edge, the
    goals' inverse CDF equal to Poisson's mean in the table's centre, and host countries left to the host."""
    rng = O.Rng(7, 9)
    b = I.LG_BMAX
    n = 20000
    m = sum(O.SeasonI.goals(rng, I.LG_LAMH16[b], I.LG_P0H[b]) for _ in range(n)) / n
    assert abs(m - 1.40) < 0.05, m
    w = O.World(1, 'realistic', O.WORLD)
    sea = O.SeasonI(w, host=('ITA',))
    sea.half(0)
    sea.half(1)
    assert not any(k[0] == 'ITA' for k in sea.tables)
    gl = gm = 0
    for t in sea.tables.values():
        for r in t['row'].values():
            assert r[0] == 2 * (len(t['ids']) - 1)
            gl += r[3]
            gm += r[0]
    assert 2.4 < 2 * gl / gm < 2.75, 2 * gl / gm
    fin = sea.final({('ITA', 0): [(0, 0, 0)], ('ENG', 0): 'not the host'})
    assert fin[('ITA', 0)] == [(0, 0, 0)] and fin[('ENG', 0)] != 'not the host'
    for k, rows in fin.items():
        if k[0] != 'ITA':
            pts = [p for _, p, _ in rows]
            assert pts == sorted(pts, reverse=True)


# ---- C6: the per-country season end (c-calendar-contract.md C6, MC 15/11) on the engine's sample world -------------
_SW = []


def _sample_world():
    if not _SW:
        import subprocess
        import tempfile
        d = os.path.join(tempfile.mkdtemp(prefix='c6sw'), 'w')
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mksample.py'), d],
                       check=True, stdout=subprocess.DEVNULL)
        _SW.append(d)
    return _SW[0]


def _c6_run(seasons, plan, league='float', seed=1, profile='calm', log=False, stop=None):
    """a run on the sample world; log: ageings counted; stop(w, step): called after every trace step"""
    from collections import Counter
    init = O.World.__init__

    def hooked(self, *a, **k):
        init(self, *a, **k)
        if log:
            self.agelog = Counter()
    O.World.__init__ = hooked
    try:
        tr = []
        res, w = O.run(seasons, seed, profile, world=_sample_world(), quiet=True, trace=tr, league=league, plan=plan)
    finally:
        O.World.__init__ = init
    return res, w, tr


def canonical(w):
    """MC 15/11: the state without pids (pids are the only order-dependent value): every club's tuple and its
    players in arrival order by (role, born, q, nat, gen, filler, aged, fa_since); the free agents and the retired as
    sorted multisets"""
    cp = lambda p: (p.role, p.born, p.q, p.nat, bool(p.gen), bool(p.filler), p.aged, p.fa_since)
    clubs = [(c.cash, c.income, c.brand, c.streak, c.div, c.level, c.place, c.nplace,
              tuple(cp(w.players[x]) for x in c.players)) for c in w.clubs]
    return (w.season, w.drift, tuple(sorted(w.c6.items())), tuple(clubs),
            tuple(sorted(cp(p) for p in w.players if p.club == O.FA)),
            tuple(sorted(cp(p) for p in w.players if p.club == O.RETIRED)))


def test_c6_one_ageing_per_season():
    """BBB ends in slot A (before the winter window), AAA at the native end, CCC in slot C (after the native end,
    MC's calendar-year case): over 20 career seasons every player ages exactly once per career season he lives
    through - movers both ways included (into a country that already ended / out of it, into the slot-C country)"""
    plan = {'BBB': 'A', 'CCC': 'C'}
    res, w, tr = _c6_run(20, plan, log=True)
    assert max(w.agelog.values()) == 1, 'aged twice in one career season'
    first = {}                                       # the first career season a player can age in
    for m in w.moves:
        if m[1] == 'youth':
            first[m[3]] = m[0]                       # (made at cs's end, recorded as cs + 1)
        elif m[1] == 'filler':
            first[m[3]] = m[0]
    last = {m[3]: m[0] for m in w.moves if m[1] == 'retire'}
    missing = 0
    for p in w.players:
        f = first.get(p.id, 1)
        l_ = last.get(p.id, 20)
        for cs in range(f, l_ + 1):
            if w.agelog[(p.id, cs)] != 1:
                missing += 1
    assert missing == 0, f'{missing} (player, career season) without exactly one ageing'
    # the movers: a winter move out of BBB (aged at BBB's end) / into BBB (aged at the native end) / into CCC
    kinds = {cn: {c.idx for c in w.clubs if w.lcountry(c) == cn} for cn in w.countries}
    win = [m for m in w.moves if m[1] in ('winter', 'winter-free') and m[4] >= 0]
    out_b = [m for m in win if m[4] in kinds['BBB'] and m[5] not in kinds['BBB']]
    in_b = [m for m in win if m[5] in kinds['BBB'] and m[4] not in kinds['BBB']]
    in_c = [m for m in win if m[5] in kinds['CCC'] and m[4] not in kinds['CCC']]
    assert out_b and in_b and in_c, (len(out_b), len(in_b), len(in_c))
    ends = [t for t in tr if t[0] in ('season-end', 'country-end')]
    assert len(ends) == 3 * 20 - 1 or len(ends) == 3 * 20, len(ends)
    assert w.c6 == {'AAA': 20, 'BBB': 20, 'CCC': 20}


def test_c6_all_n_is_one_world_end():
    """the default plan (every country N): one season end per career season, trace steps as before C6"""
    res, w, tr = _c6_run(3, None)
    assert [t[0] for t in tr] == ['init', 'winter', 'season-end', 'summer', 'winter', 'season-end', 'summer',
                                  'winter', 'season-end']


def test_c6_order():
    """the order test (MC 15/11): end events of one career season permuted where the calendar allows - AAA and BBB
    as two slot-B groups in either order, and both as one slot-B group - give the same canonical state (the league
    driver in integers: its draws do not depend on the groups). Not the native end: its groups make their youngsters
    with the drift of that end (as before C6), a country ending alone with the drift of the last native end. Checked
    over one career season: later windows break ties by pid (the only order-dependent value), so states may part after
    a window (seen 15/11: window 18 of 10 seasons; the season ends themselves stayed canonical-equal)"""
    ref = None
    for plan in ({'AAA': 'B1', 'BBB': 'B2'}, {'AAA': 'B2', 'BBB': 'B1'}, {'AAA': 'B', 'BBB': 'B'}):
        _, w, _ = _c6_run(1, plan, league='int')
        st = canonical(w)
        assert ref is None or st == ref, f'plan {plan}: a different canonical state'
        ref = st



def test_c6_one_end_per_country_red():
    """MC 22/11 (C6 point 6): exactly one season end per country per career season. Red twins: a second end of AAA
    in the same career season is refused (season_end's 'one end a career season'); a career season closed with BBB
    never ended is refused (check_ends); the normal native end passes"""
    import tempfile
    import mksample
    d = tempfile.mkdtemp()
    mksample.main(d)
    w = O.World(1, 'calm', d)
    w.season_end({}, ['AAA'], 1, False)
    try:
        w.season_end({}, ['AAA'], 1, False)
        raise AssertionError('a second season end of AAA in career season 1 accepted')
    except AssertionError as e:
        assert 'one end a career season' in str(e), e
    try:
        O.check_ends(w, 1)
        raise AssertionError('career season 1 accepted with BBB / CCC never ended')
    except AssertionError as e:
        assert 'no season end' in str(e), e
    w.season_end({}, None, 1, True)                  # (the native end: every country not ended yet)
    O.check_ends(w, 1)


def _loan_world():
    import tempfile
    import mksample
    d = tempfile.mkdtemp()
    mksample.main(d)
    os.environ['CPUM_LOANS'] = '1'                  # (loans on at the start: since kept from the career start)
    try:
        w = O.World(1, 'realistic', d)
    finally:
        os.environ.pop('CPUM_LOANS', None)
    assert w.loans_on
    return w


def _loan_make(w, win, cc):
    """one loan to the first club of country cc that gets one (any lender's player outside its keep set); the loanee
    made 25 - these twins test the record's arming, not the ageing: under L5 the first lendable player is often a
    fringe veteran (33 on the sample) who retires at the mid-window end and drops the loan"""
    for c in w.clubs:
        if c.country == cc and w.wgroup(c, win):
            c.cash = 10 ** 9
            for role in ('M', 'D', 'A'):
                if w.loan_try(win, c, role, 0, I.Q_MAX16):
                    p = w.players[w.loans[-1].pid]
                    p.born += w.age(p) - 25
                    assert w.age(p) == 25
                    return w.loans[-1]
    raise AssertionError('no loan made')


def test_loans_armed():
    """4.3 loans, MC 22/11 Q-L1 twins: (a) a loan made before a mid-window country end survives that end (unarmed)
    and settles at the next one; (b) one made after it in the same window is armed at the close and settles at the
    next end too; (c) a roll-spanning window's loan (the native end with the instance open) is armed at the close in
    the next career season and settles at that season's end. (d) - save / load keeps it unarmed - is the engine's
    (NAME.MKT format 5, step 2)"""
    w = _loan_world()
    win = w.window_begin('summer', 2, {'AAA'}, w.hidx['AAA'])
    a = _loan_make(w, win, 'AAA')
    w.season_end({}, ['AAA'], 1, False)              # (AAA's own end inside its window)
    assert a in w.loans and not a.armed, '(a) settled by the mid-window end'
    b = _loan_make(w, win, 'AAA')
    w.window_close(win)
    assert a.armed and b.armed, 'not armed at the close'
    w.season_end({}, None, 1, True)                  # (native end: AAA already ended in season 1)
    assert a in w.loans and b in w.loans, 'settled by another country\'s end'
    n0 = len(w.moves)
    w.season_end({}, ['AAA'], 2, False)
    assert a not in w.loans and b not in w.loans, '(a) / (b) not settled at the next AAA end'
    assert sorted(m[3] for m in w.moves[n0:] if m[1] in ('loan-end', 'loan-buy') and m[3] in (a.pid, b.pid)) == \
        sorted((a.pid, b.pid)), 'a / b not settled by moves (loan-end / loan-buy)'
    w2 = _loan_world()                               # (c)
    win = w2.window_begin('winter', 3, {'AAA'}, w2.hidx['AAA'])
    c = _loan_make(w2, win, 'AAA')
    w2.season_end({}, None, 1, True)                 # (the roll: AAA ends here, the instance stays open)
    assert c in w2.loans and not c.armed and w2.season == 2, '(c) settled at the roll'
    w2.window_close(win)
    assert c.armed
    w2.season_end({}, ['AAA'], 2, False)
    assert c not in w2.loans, '(c) not settled at the next season\'s end'
    w.check(), w2.check()


def test_loans_caps_and_europe():
    """4.3 loans, MC 22/11: the caps counted from the records - the index equals a recount at every step of a run;
    a parent with 6 over-21s out lends no more (refused before and after a recount from the records alone, the
    engine's NAME.MKT reload); a CPU deal never has a Europe clause (Q-L3, red twin of the oracle's assert).
    Activity metric A1 (loans as a share of CPU incoming moves) - real-world source, read 22/11/2026: Wikipedia
    "List of Italian football transfers summer 2024" (Serie A: 73 loans of 199 incoming = 36.7%) and "List of Spanish
    football transfers summer 2024" (LaLiga: 54 of 148 = 36.5%),
    https://en.wikipedia.org/wiki/List_of_Italian_football_transfers_summer_2024 ,
    https://en.wikipedia.org/wiki/List_of_Spanish_football_transfers_summer_2024 ; CIES Football Observatory MR83
    (March 2023): 19.0% of Serie A squad players on loan, https://football-observatory.com/IMG/sites/mr/mr83/en/"""
    import tempfile
    import mksample
    from collections import Counter
    d = tempfile.mkdtemp()
    mksample.main(d)
    seen = []
    st0 = O.World.window_step

    def st(self, win, upto):
        st0(self, win, upto)
        rc = Counter()
        for ln in self.loans:
            rc['p', ln.parent, ln.borrower] += 1    # (FIFA-exact, MC 26/11: every live loan in the pair cap)
            if not ln.free:
                for k in (('o', ln.parent), ('i', ln.borrower)):
                    rc[k] += 1
        assert +rc == +self.lcnt, 'the caps index != the records'
        assert all(v <= 6 for k, v in rc.items() if k[0] in 'oi') and all(v <= 3 for k, v in rc.items() if k[0] == 'p')
        seen.append(len(self.loans))
    O.World.window_step = st
    try:
        os.environ['CPUM_LOANS'] = '1'
        w, _, _ = O.run_weeks(seasons=4, seed=1, profile='realistic', world=d, career='aaa')
    finally:
        O.World.window_step = st0
        os.environ.pop('CPUM_LOANS', None)
    ls = [m for m in w.moves if m[1] == 'loan']
    assert ls and max(seen) > 0, 'no loans'
    assert all(m[2] in O.LOAN_KINDS + ('dev',) for m in ls)
    assert all(m[2] != 'europe' for m in w.moves if m[1] == 'loan-buy'), 'a CPU loan bought on a Europe clause'
    w = _loan_world()                                # 6 out: refused, also after rebuilding the index from records
    win = w.window_begin('summer', 2)
    par = max(w.clubs, key=lambda c: len(c.players))
    for k in range(6):
        w.loans.append(O.L(pid=-1 - k, parent=par.idx, borrower=(par.idx + 1 + k) % len(w.clubs), kind=0, cond=0,
                           arg=0, price=0, free=False, ws=1, armed=True, win=None))
        w.loan_index(w.loans[-1], 1)
    for rebuilt in (False, True):
        if rebuilt:
            w.lcnt = Counter()
            for ln in w.loans:
                w.loan_index(ln, 1)
        assert w.loan_counts(par.idx, -5)[0] == 6, 'the 6 out not counted'
    try:
        O.L(pid=0)  # (the record class takes any fields)
        orig = I.LOAN_OC16
        I.LOAN_OC16 = 65536                          # (every loan an OBLIG_COND: the condition draw)
        w2 = _loan_world()
        win2 = w2.window_begin('summer', 2)
        _loan_make(w2, win2, 'AAA')
        assert all(ln.cond in (1, 2) for ln in w2.loans), 'a CPU condition other than STAY_UP / PLACE'
    finally:
        I.LOAN_OC16 = orig


def test_loans_table_full_and_price4():
    """MC 22/11: a full loans table (SM_LOAN_MAX) = no new loan that turn - the deal falls back to no move, logged once
    a window, never a crash (forced: LOAN_MAX = the live count); the 12-B record's price (value / 4 in a u16)
    round-trips within 2 units, ties up, clamped at 65535 x 4"""
    w = _loan_world()
    win = w.window_begin('summer', 2, {'AAA'}, w.hidx['AAA'])
    _loan_make(w, win, 'AAA')
    old = I.LOAN_MAX
    try:
        I.LOAN_MAX = len(w.loans)
        n0, m0 = len(w.loans), len(w.moves)
        for c in w.clubs:
            if c.country == 'AAA':
                c.cash = 10 ** 9
                assert not w.loan_try(win, c, 'M', 0, I.Q_MAX16) and not w.loan_dev(win, c)
        assert len(w.loans) == n0 and len(w.moves) == m0 and w.loan_full_log == [win], 'a loan past a full table'
        w.window_close(win)
        assert len(w.loan_full_log) == 1
    finally:
        I.LOAN_MAX = old
    for v in (0, 1, 2, 3, 4, 5, 6, 1234567, 262139, 262142, 10 ** 7):
        q = I.loan_price4(v)
        assert q % 4 == 0 and (abs(q - v) <= 2 or q == 65535 * 4), (v, q)
    assert I.loan_price4(2) == 4 and I.loan_price4(1) == 0, 'ties up'
    w.check()


def test_loan_price_fits():
    """MC 23/11 (M2): the 12-B record's price4 (u16 of value / 4) holds every buy price of every world - the value is
    a function of (q16, age) alone, so the bound over the whole (q16 <= Q_MAX16, any age) domain covers every shipped
    world and every career season: measured max 24,207 (q16 784 at age <= 23) x LOAN_BUY, <= 262,140; the 2026-27
    world 403c20 at its start: max 20,629 (q16 768, age 23)"""
    vmax = max(I.value(q, a) for q in range(I.Q_MAX16 + 1) for a in range(10, 60))
    assert vmax == 24207, vmax
    assert vmax * I.LOAN_BUY256 >> 8 <= 65535 * 4
    assert abs(I.loan_price4(vmax * I.LOAN_BUY256 >> 8) - (vmax * I.LOAN_BUY256 >> 8)) <= 2


def test_loans_cash_first():
    """MC 23/11 lever b: a 'need' whose best buy costs more than cash / LOAN_CASH_K asks for a loan first. Sample
    world, 4 seasons: with k the loans grow over k off, the run is deterministic (twice = the same moves), the
    caps / records checks hold"""
    import tempfile
    import mksample
    d = tempfile.mkdtemp()
    mksample.main(d)
    k0 = I.LOAN_CASH_K16
    res = {}
    try:
        os.environ['CPUM_LOANS'] = '1'
        for tag, k in (('off', None), ('k', k0), ('k2', k0)):
            I.LOAN_CASH_K16 = k
            w, _, _ = O.run_weeks(seasons=4, seed=1, profile='realistic', world=d, career='aaa')
            w.check()
            res[tag] = w.moves
    finally:
        I.LOAN_CASH_K16 = k0
        os.environ.pop('CPUM_LOANS', None)
    assert k0 == 96
    n = {t: sum(1 for m in mv if m[1] == 'loan') for t, mv in res.items()}
    assert n['k'] > n['off'], n
    assert res['k'] == res['k2'], 'lever b not deterministic'


def test_loans_l3_l4():
    """MC 23/11 L1' / L2 / L4: at every loan of a 4-season sample run (k on) - the borrower's XI sum strictly below
    the lender's; never same top flight with the borrower in its top half last season; a player <= LOAN_AGE_FREE
    STRAIGHT; at most LOAN_LEND_WIN players out per lender per window instance"""
    import tempfile
    import mksample
    from collections import Counter
    d = tempfile.mkdtemp()
    mksample.main(d)
    seen, lent = [], Counter()
    ln0 = O.World.loan_new

    def ln(self, win, p, s, c, kind, cond, arg, price, free, ws, fee, why):
        young = self.age(p) <= I.LOAN_AGE_FREE
        assert free == self.loan_free(p, s), 'R3: the record\'s free flag is not loan_free at the deal'
        assert sum(self.xi(c)) < sum(self.xi(s)), 'L1: a loan to a club not weaker'
        lk = self.level_keys[c.level]
        assert not (s.level == c.level and lk[1] == 0 and lk[0] in self.countries and c.plevel == c.level and
                    c.nplace and 2 * c.place < c.nplace), "L1': a loan to a top-half rival"
        assert kind == 0 or not young, 'L2: a young player with a clause'
        lent[(win, s.idx)] += 1
        assert lent[(win, s.idx)] <= I.LOAN_LEND_WIN, 'L4'
        seen.append((why, young, s.level == c.level))
        ln0(self, win, p, s, c, kind, cond, arg, price, free, ws, fee, why)
    O.World.loan_new = ln
    try:
        os.environ['CPUM_LOANS'] = '1'
        w, _, _ = O.run_weeks(seasons=4, seed=1, profile='realistic', world=d, career='aaa')
        w.check()
    finally:
        O.World.loan_new = ln0
        os.environ.pop('CPUM_LOANS', None)
    assert seen and any(y for _, y, _ in seen) and any(not y for _, y, _ in seen), Counter(seen)
    assert max(lent.values()) == I.LOAN_LEND_WIN, 'L4 never reached: the cap untested'



def _l5_run(red):
    """test_loans_l5's run: every loan of a 4-season sample run (k on) -> (why, the player in the lender's L5 keep set
    (XI + best LOAN_KEEP_BEST by q, measured before the move), the lender's count of his role before the loan);
    red: L5 off (LOAN_KEEP_BEST 0, LOAN_ROLE_KEEP 0 - the k6 rules)"""
    import tempfile
    import mksample
    d = tempfile.mkdtemp()
    mksample.main(d)
    seen = []
    ln0, kb, rk = O.World.loan_new, I.LOAN_KEEP_BEST, I.LOAN_ROLE_KEEP   # (kb: the keep set measured as L5's, red too)

    def ln(self, win, p, s, c, kind, cond, arg, price, young, ws, fee, why):
        best = sorted(((self.players[x].q, x) for x in s.players), reverse=True)[:kb]
        keep = set(self.xi_ids(s)) | {x for _, x in best}
        seen.append((why, p.id in keep, s.rc[p.role]))
        ln0(self, win, p, s, c, kind, cond, arg, price, young, ws, fee, why)
    O.World.loan_new = ln
    if red:
        I.LOAN_KEEP_BEST, I.LOAN_ROLE_KEEP = 0, 0
    try:
        os.environ['CPUM_LOANS'] = '1'
        w, _, _ = O.run_weeks(seasons=4, seed=1, profile='realistic', world=d, career='aaa')
        w.check()
        r9 = []                                     # (MC 23/11 red twin: a rank-9 player outside the XI is in the
        for c in w.clubs:                           #  keep set that loan_try / loan_dev skip -> refused under L5)
            xi = set(w.xi_ids(c))
            rk9 = sorted(((w.players[x].q, x) for x in c.players), reverse=True)
            if len(rk9) >= 20 and rk9[8][1] not in xi and rk9[8][1] not in w.onloan:
                r9.append((c.idx, rk9[8][1], rk9[8][1] in w.loan_keep(c)))
    finally:
        O.World.loan_new = ln0
        I.LOAN_KEEP_BEST, I.LOAN_ROLE_KEEP = kb, rk
        os.environ.pop('CPUM_LOANS', None)
    return seen, r9


def test_loans_l5():
    """MC 23/11 L5 (after the k6 giants decomposition): a club lends only players outside its XI and its best
    LOAN_KEEP_BEST by q, and keeps >= LOAN_ROLE_KEEP of the role after the loan - plain and development loans. Red twin:
    the k6 rules (L5 off) on the same run lend players of the keep set"""
    seen, r9 = _l5_run(False)
    assert r9 and all(k for *_, k in r9), ('L5: a rank-9 player not in the keep set (lendable)', [x for x in r9 if not x[2]][:3])
    assert seen and any(w == 'dev' for w, _, _ in seen) and any(w != 'dev' for w, _, _ in seen), seen[:5]
    assert not any(k for _, k, _ in seen), ('L5: a best-16 / XI player lent', [x for x in seen if x[1]][:5])
    assert all(n - 1 >= I.LOAN_ROLE_KEEP for _, _, n in seen), ('L5: < 2 left in the role', min(n for *_, n in seen))
    # (the role half is implied today: a lender already keeps its ROLE_MIN (G 2, D 5, M 5, A 2) after any loan, so
    #  LOAN_ROLE_KEEP 2 never binds - kept as a floor if ROLE_MIN ever drops; this pins that)
    assert min(I.ROLE_MIN.values()) >= I.LOAN_ROLE_KEEP, 'ROLE_MIN below the L5 role floor: give the floor a red twin'
    red, r9r = _l5_run(True)
    assert any(k for _, k, _ in red), 'red twin: the k6 rules never lent a best-16 player - L5 untested'
    assert r9r and not any(k for *_, k in r9r), 'red twin: the k6 rules keep a rank-9 non-XI player'
    print(f'L5: {len(seen)} loans ({sum(1 for w, _, _ in seen if w == "dev")} dev), none from the keep set; red (k6 '
          f'rules): {sum(1 for _, k, _ in red if k)} of {len(red)} from it; rank-9 non-XI players kept {len(r9)} / '
          f'lendable under k6 {len(r9r)}; the role floor implied by ROLE_MIN')


def test_row13_weeks_sample():
    """row 13 (MC 22/11): oracle_i.run_weeks on the synthetic sample (mksample: aaa default windows, ccc's summer =
    aaa's, bbb's longer, three winters apart; the pool's clubs in the default group): 5 groups a season (3 + 2 open at
    once in summer), deterministic (the same events and trace twice), the world's invariants, every instance's steps
    non-decreasing and closed once. Q5 = B (Davide 22/11): bbb's summer (real dates 51..67) opens at week 147 and is
    open across every roll - the only one; season 1 still has none at S"""
    import tempfile
    import mksample
    d = tempfile.mkdtemp()
    mksample.main(d)
    a = O.run_weeks(seasons=3, seed=2, profile='calm', world=d, career='aaa')
    b = O.run_weeks(seasons=3, seed=2, profile='calm', world=d, career='aaa')
    assert a[1] == b[1] and [e[:4] for e in a[2]] == [e[:4] for e in b[2]], 'run_weeks not deterministic'
    a[0].check()
    gs = [e for e in a[2] if e[0] == 'G']
    assert len(gs) == 5 * 3 - 1, ('groups', len(gs))      # (season 1: none at S - aaa / ccc's summer at week 56;
                                                           #  bbb's opens at 147 in every season, the last still open)
    h = a[0].hidx                                          # (homes: AAA 0, BBB 1, CCC 2, DDD 3 - the pool, no windows)
    assert {tuple(e[5]) for e in gs} == {(h['AAA'], h['CCC'], h['DDD']), (h['BBB'],), (h['AAA'], h['DDD']),
                                         (h['CCC'],)}, {tuple(e[5]) for e in gs}
    assert all(e[4] == min(e[5]) for e in gs), 'g = the smallest home'
    assert all((h['DDD'] in e[5]) == (h['AAA'] in e[5]) for e in gs), \
        'Q9: the pool homes (no pack windows) join the groups of the default windows (aaa: summer 56..63, winter 96..99)'
    opn, last, mx, rolls = {}, {}, 0, 0
    for e in a[2]:
        if e[0] == 'G':
            opn[e[4]] = e
            last[e[4]] = 0
            mx = max(mx, len(opn))
        elif e[0] == 'S':
            assert e[2] in opn and e[3] >= last[e[2]], ('step', e)
            last[e[2]] = e[3]
        elif e[0] == 'X':
            assert opn.pop(e[2], None), ('close', e)
        elif e[0] == 'E' and e[3]:
            assert set(opn) == {h['BBB']}, ('open across the roll: bbb\'s summer only', opn)
            rolls += 1
    assert mx >= 2 and rolls == 3, (mx, rolls)

def _moved_violations(red):
    """row 13 MOVED (MC 22/11): run_weeks on the sample, every begin recorded (its moves index, its homes). A player
    bought into club c is not bought again before a begin that cleared him: his club then at a group home, or no club
    (a free agent). red: the old rule (every player cleared at every begin) - it must break the check."""
    import tempfile
    import mksample
    d = tempfile.mkdtemp()
    mksample.main(d)
    begins, orig = [], O.World.window_begin

    def rec(self, kind, wno, cset=None, g=0):
        win = orig(self, kind, wno, cset, g)
        begins.append((len(self.moves), win.cset))
        if red:
            for p in self.players:
                p.moved_w = -1
        return win
    O.World.window_begin = rec
    try:
        w, _, _ = O.run_weeks(seasons=4, seed=1, profile='realistic', world=d, career='aaa')
    finally:
        O.World.window_begin = orig
    buys = ('summer', 'winter', 'summer-free', 'winter-free')
    club, last, bad, nb = {}, {}, [], 0             # club: pid -> [(moves index, club after)]
    for i, m in enumerate(w.moves):
        club.setdefault(m[3], []).append((i, m[5]))
    for pid, tl in club.items():
        prev = None
        for i, to in tl:
            if w.moves[i][1] not in buys:
                continue
            nb += 1
            if prev is not None:
                ok = False
                for b, cs in begins:
                    if prev < b <= i:
                        at = [c for j, c in tl if j < b][-1]
                        if cs is None or at < 0 or w.clubs[at].country in cs:
                            ok = True
                            break
                if not ok:
                    bad.append((pid, prev, i))
            prev = i
    return bad, nb, len(begins)


def test_ageing_no_frozen_twin(seasons=10):
    """4.3 (MC 23/11): with AGEING NO the ages' year is the start year, frozen (C age_y). Twin after `seasons` NO
    seasons: every player's age is his season-1 age; every player whose q is unchanged has his season-1 value; every
    club's squad as it stands is worth in season `seasons` what it is worth in season 1; generated players keep the
    age they were drawn with. Red: the SI year changes the same values."""
    seen, oinit = {}, O.World.__init__

    def init(self, *a, **kw):
        oinit(self, *a, **kw)
        seen['w'] = self
        seen['p1'] = {p.id: (p.q, self.val(p), self.age(p)) for p in self.players}
    O.World.__init__ = init
    try:
        O.run(seasons=seasons, seed=1, profile='realistic', quiet=True, frozen=True)
    finally:
        O.World.__init__ = oinit
    w, p1 = seen['w'], seen['p1']
    assert w.frozen and w.season > seasons
    live = [p for p in w.players if p.club != O.RETIRED]
    bad = [p.id for p in live if w.age(p) != O.START_YEAR - p.born or p.id in p1 and w.age(p) != p1[p.id][2]]
    assert not bad, ('an age moved with ageing NO', bad[:5])
    kept = [p for p in live if p.id in p1 and p.q == p1[p.id][0]]
    bad = [p.id for p in kept if w.val(p) != p1[p.id][1]]
    assert kept and not bad, ('an unchanged player changed value', len(kept), bad[:5])
    bad = [c.idx for c in w.clubs if w.squad_value(c) != w.squad_value(c, 1) or w.squad_value(c, w.season)
           != w.squad_value(c, 1)]
    assert not bad, ('a squad is worth more or less than in season 1', bad[:5])
    gen = [p for p in live if p.gen]
    lo, hi = O.I.YOUTH_AGE0, O.I.FILLER_AGE0 + O.I.FILLER_AGEN - 1
    assert all(lo <= w.age(p) <= hi for p in gen), 'generated players keep their drawn ages'
    c = next(c for c in w.clubs if not w.is_h(c.idx) and len(c.players) < O.I.SQUAD_MAX)
    made = [w.make_player(c, why='filler'), w.make_player(c, youth=True, why='youth', season=w.season)]
    assert all(lo <= w.age(m) <= hi for m in made), ('a player made in season', w.season, [w.age(m) for m in made])
    gen += made
    w.frozen = False                                # red twin: the SI year moves the same players' values
    red = [p.id for p in kept if w.val(p) != p1[p.id][1]]
    assert red, 'red twin: the SI year must change a value'
    print(f'    {len(live)} players aged as in season 1 after {seasons} NO seasons; {len(kept)} with q unchanged keep '
          f'their value; {len(w.clubs)} squads worth their season-1 value; {len(gen)} generated players; red (SI '
          f'year): {len(red)} values change')


def test_row13_moved_twin():
    bad, nb, ng = _moved_violations(False)
    assert not bad, ('a player bought again before his club home\'s begin', bad[:5])
    rbad, _, _ = _moved_violations(True)
    assert rbad, 'red twin: the old rule (clear everyone) must break it'
    print(f'    {nb} buys over {ng} begins, none again before his home\'s begin; red: {len(rbad)} breaks')


def test_row13_moved_other_window():
    """row 13, the 403c20 bug's twin (MC 22/11): a player bought into an AAA club in a winter window (moved_w = that
    window's wno) stays blocked in a later summer window of a group without AAA - find() reads the flag (moved_w !=
    -1), not the window number (the bug: moved_w == wno let him go again). Control: the same call with the flag
    cleared finds him, so the flag alone decides."""
    import copy
    import tempfile
    import mksample
    d = tempfile.mkdtemp()
    mksample.main(d)
    w = O.World(1, 'calm', d)
    sel = next(c for c in w.clubs if c.country == 'AAA' and len(c.players) > I.SQUAD_MIN + 4)
    p = max((w.players[x] for x in sel.players if w.players[x].role != 'G'
             and sel.rc[w.players[x].role] > I.ROLE_MIN[w.players[x].role]), key=lambda q: q.q)
    p.moved_w = 2 * 1 + 1                           # (bought in season 1's winter window: wno 3)
    oc = next(c for c in w.clubs if c.country == 'CCC' and len(c.players) > I.SQUAD_MIN + 4)
    fa = w.players[oc.players[-1]]                  # (a free agent the human released: MOVED too)
    w.rem(oc, fa.id)
    fa.club, fa.moved_w = O.FA, 3
    win = w.window_begin('summer', 2 * 2, frozenset({'BBB'}), w.hidx['BBB'])
    assert p.moved_w == 3, 'the BBB group cleared an AAA player'
    assert fa.moved_w == -1, 'CHOSEN (MC 22/11): a free agent (no club, no federation) is cleared at every begin'
    buyer = next(c for c in w.clubs if c.country == 'BBB' and not w.is_h(c.idx))
    buyer.cash = 10 ** 9
    got = []
    for flag in (3, -1):
        p.moved_w = flag
        r = w.find(copy.deepcopy(win.rng), buyer, p.role, 0, 1 << 20, [p], [-p.q], {p.id}, win.wno)
        got.append(r[0])
    assert got[0] is None, 'a player moved in another window bought again before his home group begins'
    assert got[1] is p, ('control: with the flag cleared he is found', got[1])
    print(f'    pid {p.id} (AAA, q {p.q}) moved in window 3: blocked in BBB\'s summer window 4; found with the flag clear;'
          f' free agent {fa.id} cleared at BBB\'s begin')


def _fifa_pair(w):
    """two CPU league clubs of one country, s (the parent) and c, and a player of s outside nothing (direct calls)"""
    cs = [c for c in w.clubs if not w.is_h(c.idx) and w.lcountry(c) is not None]
    s = cs[0]
    c = next(x for x in cs[1:] if x.country == s.country)
    return s, c, w.players[s.players[0]]


def test_loans_fifa_pair_any_age():
    """FIFA-exact R2 (RSTP art. 10 para 8, the explanatory notes Q L; Davide / MC 26/11): at most LOAN_PAIR_MAX live
    loans from one club to another at ANY age - a 4th refused even for a free (U21 club-trained) player while 3 are
    live, free ones among them; accepted again once one ends. Red twin: the old rule (over-21s only, keyed on the deal
    season) counted 0 here and accepted the 4th"""
    w = _loan_world()
    s, c, p = _fifa_pair(w)
    p.born, p.fa_since = w.year(w.season) - 19, w.season - I.LOAN_TRAINED
    assert w.loan_free(p, s), 'setup: p should be free (19, club-trained)'
    for k in range(3):
        w.loans.append(O.L(pid=-1 - k, parent=s.idx, borrower=c.idx, kind=0, cond=0, arg=0, price=0,
                           free=k < 2, ws=(k + 1) & 3, armed=True, win=None))
        w.loan_index(w.loans[-1], 1)
    ok, free = w.loan_caps_ok(p, s, c)
    assert not ok and free, 'R2: a 4th live loan s -> c accepted'
    old = sum(1 for ln in w.loans if not ln.free and ln.ws == 1)
    assert old < I.LOAN_PAIR_MAX, 'red twin: the old per-season over-21 key would refuse it too'
    assert w.loan_caps_ok(p, c, s)[0], 'R2: the reverse pair c -> s is a separate pair'
    w.loan_index(w.loans.pop(0), -1)                # (the records are synthetic: no onloan entry to drop)
    assert w.loan_caps_ok(p, s, c)[0], 'R2: a place freed when a loan ends'


def test_loans_fifa_club_trained():
    """FIFA-exact R3 (para 7, notes Q J: cumulative): with the parent at 6 out, a U21 is refused unless club-trained
    (LOAN_TRAINED seasons since his registration there began) - 2 seasons: counts (refused), 3: free (accepted); an
    over-21 club-trained player counts. since = fa_since at a club: the career start for world players, a transfer
    and a loan's return restart it (option A)"""
    w = _loan_world()
    s, c, p = _fifa_pair(w)
    assert all(w.players[x].fa_since == w.season for x in s.players), 'world start: since = the career start'
    others = [x for x in w.clubs if x.idx not in (s.idx, c.idx)][:6]
    for k, b in enumerate(others):
        w.loans.append(O.L(pid=-1 - k, parent=s.idx, borrower=b.idx, kind=0, cond=0, arg=0, price=0, free=False,
                           ws=1, armed=True, win=None))
        w.loan_index(w.loans[-1], 1)
    p.born = w.year(w.season) - 20
    for since, want in ((w.season - I.LOAN_TRAINED + 1, False), (w.season - I.LOAN_TRAINED, True)):
        p.fa_since = since
        ok, free = w.loan_caps_ok(p, s, c)
        assert ok == want and free == want, ('R3', w.season - since, ok, free)
    p.born = w.year(w.season) - 23
    assert not w.loan_caps_ok(p, s, c)[0], 'R3: an over-21 club-trained player outside the 6 / 6'
    q = w.players[c.players[-1]]
    w.transfer(q, s, 0, 'summer', 'need', 2, set())
    assert q.fa_since == w.season, 'a permanent move restarts since'


def test_loans_fifa_age_by_season_end():
    """FIFA-exact R3's age (para 7: 21 or younger by the end of the former club's season, MC 26/11): the parent's
    country not ended yet in this career season (a European league in its January window) -> his age now (21: free);
    already ended (a calendar-year league such as Brazil's, its end in December) -> the next end is in the next career
    season, age 22 -> not free (red twin: the old "<= 21 at the deal" exempted him); AGEING NO (ages frozen): free"""
    w = _loan_world()
    s, c, p = _fifa_pair(w)
    cn = w.lcountry(s)
    w.frozen = False
    p.born, p.fa_since = w.year(w.season) - 21, w.season - I.LOAN_TRAINED
    w.c6[cn] = w.season - 1
    assert w.loan_free(p, s), 'end ahead in this season: 21 by its end -> free'
    w.c6[cn] = w.season
    assert not w.loan_free(p, s), 'end already passed: 22 by the next end -> not free'
    assert w.age(p) <= I.LOAN_AGE_FREE, 'red twin: the old age-at-deal rule exempted him'
    w.frozen = True
    p.born = w.year(w.season) - 21
    assert w.loan_free(p, s), 'AGEING NO: the age never rises -> free'


if __name__ == '__main__':
    if not os.path.isdir(O.WORLD):
        sys.exit(f'SKIP: no World 2026-27 packs at {O.WORLD}')
    bad = 0
    for name, fn in sorted((k, v) for k, v in globals().items() if k.startswith('test_') and callable(v)):
        t0 = time.time()
        try:
            fn()
            print(f'PASS {name} ({time.time() - t0:.0f}s)')
        except Exception:
            bad += 1
            print(f'FAIL {name}')
            traceback.print_exc()
    sys.exit(1 if bad else 0)

