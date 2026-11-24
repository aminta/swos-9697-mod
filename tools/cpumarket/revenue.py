"""brand0 from real club revenue (Davide 15/11 option 2; MC-approved design internal/cpumarket/giants/OPTION2-R2.md).

tools/cpumarket/data/revenue-2425.tsv: league, club (the world's spelling), season, revenue_m, ... (one definition:
operating revenue excluding player trading). For each league country in the file, its top division (level 0)
switches to revenue when >= COVERAGE of its clubs in the world have a figure; every other level and country, and a
club with no figure, keep the squad-value brand0 (oracle_i.World.brand0).

A switched league: m = the median revenue (the upper one, as oracle_i's medians) of the clubs with a figure;
b = the mean (floor) of oracle_i.World.brand0(rev, m) (the largest b with m e^(b/256) <= rev, clamped to +-BRAND_MAX)
and the club's squad-value brand0 - (a), MC 15/11: half real income, half what the club can field (owner money that
no revenue figure shows: COMO, CRUZEIRO faded on revenue alone; giants gate 15/11); then one integer
shift s for the whole league: the largest s with sum EXPB4096[clamp(b + s)] (the revenue clubs, plus the squad-value
term of the clubs with none) <= the same sum with today's squad-value brands, so the league's income total stays
where it was (income = level base x place factor x EXPB4096[brand]). Integers can't make the two sums equal; the
build asserts sum(s) <= target < sum(s + 1) per league (one step is the smallest difference integers allow).

The table goes into the world (oracle_i.World.init_money) and into SMW1's optional BRD0 section (smw.py): the C
module's sm_init takes it as is (market/sm_smw.c), so the oracle and the C module stay bit-exact.
"""
import csv
import os
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(HERE, 'data', 'revenue-2425.tsv')
COVERAGE = (9, 10)                              # >= 90% of the level's clubs with a figure


def load(path):
    """{(league, club name): revenue in thousandths of a million (an int)}; blank figures left out"""
    out = {}
    with open(path, encoding='utf-8') as f:
        rows = csv.DictReader((ln for ln in f if not ln.startswith('#')), delimiter='\t')
        for r in rows:
            v = (r['revenue_m'] or '').strip()
            k = (r['league'].strip(), r['club'].strip())
            assert k not in out, ('duplicate', k)
            if not v:
                continue
            x = Decimal(v) * 1000
            assert x == x.to_integral_value() and x > 0, ('revenue_m: at most 3 decimals, > 0', k, v)
            out[k] = int(x)
    return out


def brands(w, sv, med, path=DEFAULT, report=None):
    """{club idx: brand0} for the switched leagues of world w (sv: squad values by idx, med: squad-value medians by
    level); report: a list that gets one line per league"""
    import rules_i as I
    if not path or not os.path.exists(path):
        return {}
    rev = load(path)
    out = {}
    for cn in sorted({k[0] for k in rev}):
        if cn not in w.countries:
            continue
        lvl = w.level_keys.index((cn, 0))
        clubs = [c for c in w.clubs if c.level == lvl]
        have = [c for c in clubs if (cn, c.name) in rev]
        if not clubs or len(have) * COVERAGE[1] < len(clubs) * COVERAGE[0]:
            if report is not None:
                report.append(f'{cn}: {len(have)}/{len(clubs)} clubs with a figure: squad value kept')
            continue
        vals = sorted(rev[(cn, c.name)] for c in have)
        m = vals[len(vals) // 2]
        old = {c.idx: w.brand0(sv[c.idx], med[c.level]) for c in clubs}
        new = {c.idx: (w.brand0(rev[(cn, c.name)], m) + old[c.idx]) // 2 for c in have}   # (a): half each

        def term(b):
            return I.EXPB4096[max(-I.EXPB_MAX, min(I.EXPB_MAX, b)) + I.EXPB_MAX]

        def clamp(b):
            return max(-I.BRAND_MAX, min(I.BRAND_MAX, b))
        rest = sum(term(old[c.idx]) for c in clubs if c.idx not in new)
        target = sum(term(b) for b in old.values())

        def total(s):
            return rest + sum(term(clamp(b + s)) for b in new.values())
        lo, hi = -2 * I.BRAND_MAX, 2 * I.BRAND_MAX
        assert total(lo) <= target, (cn, 'no shift fits')
        while lo < hi:                              # the largest s with total(s) <= target (total is monotone)
            mid = (lo + hi + 1) // 2
            if total(mid) <= target:
                lo = mid
            else:
                hi = mid - 1
        s = lo
        assert total(s) <= target and (s == 2 * I.BRAND_MAX or total(s + 1) > target), (cn, s)
        for idx, b in new.items():
            out[idx] = clamp(b + s)
        if report is not None:
            report.append(f'{cn}: {len(have)}/{len(clubs)} clubs from revenue, median {m / 1000:g}, shift {s}, '
                          f'income sum {total(s)} of {target} ({target - total(s)} below, next step '
                          f'{total(s + 1) - target} above)')
    return out
