"""The giants gate (Davide 15/11): over 20 seasons the CPU market must keep the big clubs big.

  python3 tools/cpumarket/giants.py run PROFILE SEED OUT.json [--seasons 20] [--mix M] [--frozen]
    (--frozen: the career option AGEING = NO, Davide 12/11: no ageing, retirement, contract end or youngsters)
  python3 tools/cpumarket/giants.py gate OUT_DIR/*.json          (exit 1 on a FAIL)

The gate takes the 12 runs realistic + calm x seeds 1..6 (each run ~5-25 min; run them in parallel:
  for p in realistic calm; do for s in 1 2 3 4 5 6; do python3 tools/cpumarket/giants.py run $p $s OUT/g-$p-s$s.json &
  done; done; wait).
A run = oracle_i (= the C module, goldens) with the integer league driver on the World 2026-27 (CPUM_WORLD).

Giants: per TOP league, the season-1 top 4 by XI strength (Scotland: top 2, Celtic + Rangers). A club-season counts
the club's top-flight place that season; a season out of the top flight counts as relegation zone and bottom third.
  A    0 giants relegated, except a rare tail case: at most A_TAIL in all 12 runs, each relegated once and back in the
       top flight the next season (Lyon, realistic seed 4: a seller club). Brazil and Argentina are not in A.
       A_TAIL 3 (Davide 15/11): the C6 rules gave 3 tail cases, all French. With option 2 (brand0 = half real
       revenue, half squad value) AGEING YES has 0 and AGEING NO 2 (--frozen; NO also fails E, accepted by Davide
       15/11, choice B), so it stays 3 until both modes pass with 1.
  A-BR Brazil, Argentina (LOOSE): at most LOOSE[cn] giants relegated a run, as in reality (Brazil's G-12 go down every
       few seasons: Corinthians 2007, Palmeiras 2012, Internacional 2016, Cruzeiro 2019, Gremio 2021; Argentina:
       River Plate 2011, Independiente 2013, despite the promedio).
  B    giants' club-seasons in the relegation zone <= B_MAX a run (0.5% of 960; luck alone: 0).
  C    giants' club-seasons in the bottom third <= C_MAX a run (2% of 960; luck alone: 3-4).
  D    giants in the top half >= 90% at seasons 5, 10 and 20, every run.
  E    the season-1 giants' XI / their league's median XI at season 20, the mean over the TOP leagues, in
       [1.25, 1.31] every run (1.31 at season 1): not flattened, no runaway dynasties.
B-E count every TOP league, Brazil and Argentina included.

LOANS on (CPUM_LOANS=1, 4.3): an EXCEPTION to A-E (Davide 24/11, on L5 = mod 41e4bb8, LOAN_CASH_K 6). Lending makes
mid-table clubs stronger (the league median XI goes up) while the giants' own XI stays where it was (NO realistic:
27.81 vs 27.88 without loans), so E drops and the tails grow in two modes (YES calm: 3 tail cases, MONACO s7 stayed
down; NO realistic: E 1.193, A 8, B 12, C 34). The runs with loans (their JSON has 'loans') are checked per mode
(AGEING YES / NO x profile, 6 seeds each) against LOANS_REF, the L5 numbers as measured: mean E no lower (by more than
LOANS_E_TOL), A tail cases, stayed down, B max, C max and A-BR max no higher, D min no lower. A later change can't drift
worse unnoticed; a better one passes (then lower the reference). The runs without loans keep the gate above, unchanged.
"""
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOP = ('ENG', 'ESP', 'ITA', 'GER', 'FRA', 'POR', 'NED', 'BRA', 'ARG', 'TUR', 'SCO', 'BEL')
GIANTS = {'SCO': 2}                     # default 4
LOOSE = {'BRA': 3, 'ARG': 2}            # A-BR: giants relegated allowed a run
A_TAIL = 3                              # A: tail cases allowed in the 12 runs (Davide 15/11; 1 once both modes pass)
B_MAX, C_MAX, D_MIN, E_RANGE = 5, 19, 0.90, (1.25, 1.31)
CHECK = (5, 10, 20)
# LOANS on, per mode (ageing, profile): (mean E, A tails, stayed down, B max, C max, D min, A-BR max per LOOSE country)
# = L5 41e4bb8 as measured 23/11 (gl5/, 24 runs, World 2026-27 403c19); see the docstring
LOANS_REF = {('yes', 'realistic'): (1.2698, 0, 0, 4, 18, 0.9347, {'BRA': 2, 'ARG': 0}),
             ('yes', 'calm'):      (1.2651, 3, 1, 6, 27, 0.9130, {'BRA': 0, 'ARG': 0}),
             ('no', 'realistic'):  (1.1930, 8, 1, 12, 34, 0.9347, {'BRA': 3, 'ARG': 0}),
             ('no', 'calm'):       (1.2211, 0, 0, 0, 9, 0.9347, {'BRA': 0, 'ARG': 0})}
LOANS_E_TOL = 0.005


def run(profile, seed, out, seasons=20, mix=None, frozen=False):
    import oracle_i as O
    if mix is not None:                 # tuning only: YOUTH_LEVEL_MIX override (the rules keep theirs)
        O.I.YOUTH_MIX256 = round(mix * 256)
    snap = {'init': None, 'seasons': []}
    _init, _se = O.World.__init__, O.World.season_end

    def levels(w):
        m = {}
        for cn, co in w.countries.items():
            for L, ds in enumerate(co['levels']):
                for d in ds:
                    for i in co['clubs'].get(d, []):
                        m[i] = (cn, L, d)
        return m

    def init(self, *a, **k):
        _init(self, *a, **k)
        lv = levels(self)
        snap['init'] = {i: [self.strength(c)] + list(lv.get(i, (None, None, None))) for i, c in enumerate(self.clubs)}
        snap['names'] = [c.name for c in self.clubs]
        snap['rel'] = {cn: {d: (co['divs'][d].get('relegated', 0) or 0) for d in range(len(co['divs']))}
                       for cn, co in self.countries.items()}

    def season_end(self, final, *a, **k):               # (C6: cset, cs, native passed through)
        lv = levels(self)
        tab = {r[0]: (pos + 1, len(rows)) for rows in final.values() for pos, r in enumerate(rows)}
        snap['seasons'].append({i: [self.strength(c)] + list(lv.get(i, (None, None, None)))
                                + list(tab.get(i, (None, None))) for i, c in enumerate(self.clubs)})
        return _se(self, final, *a, **k)

    O.World.__init__, O.World.season_end = init, season_end
    try:
        res, w = O.run(seasons=seasons, seed=seed, profile=profile, league='int', quiet=True, frozen=frozen)
    finally:
        O.World.__init__, O.World.season_end = _init, _se
    yo = [m for m in w.moves if m[1] == 'youth']
    snap.update(profile=profile, seed=seed, mix=mix, frozen=frozen, world=res['world'], seconds=res['seconds'],
                youth={'n': len(yo), 'floor': sum(1 for m in yo if m[6] // 10000 == 0)})
    if w.loans_on:                                   # (4.3 loans, CPUM_LOANS=1: the peak + activity for MC)
        k = [m[1] for m in w.moves]
        snap.update(loans={'peak': w.loan_peak, 'made': k.count('loan'), 'moves': len(k),
                           'cpu_in': sum(k.count(x) for x in ('summer', 'winter', 'summer-free', 'winter-free'))})
    json.dump(snap, open(out, 'w'))
    print(f'{out}: {profile} seed {seed}, {seasons} seasons, {res["seconds"]:.0f} s')


def measure(g):
    I, S, rel, nm = g['init'], g['seasons'], g['rel'], g['names']
    r = {'A': [], 'loose': {cn: 0 for cn in LOOSE}, 'B': 0, 'C': 0, 'D': {s: [0, 0] for s in CHECK}, 'E': []}
    for cn in TOP:
        lv0 = sorted((i for i, x in I.items() if x[1] == cn and x[2] == 0), key=lambda i: -I[i][0])
        if not lv0:
            continue
        top = lv0[:GIANTS.get(cn, 4)]
        last = S[-1]
        cur0 = [i for i, x in last.items() if x[1] == cn and x[2] == 0]
        r['E'].append(st.mean(last[i][0] for i in lv0[:4]) / st.median(last[i][0] for i in cur0))
        for i in top:
            L = [S[s][i][2] for s in range(len(S))]
            for s, x in enumerate(S, 1):
                _, _, lv, d, pos, n = x[i]
                if lv != 0:
                    r['B'] += 1
                    r['C'] += 1
                else:
                    r['B'] += pos > n - rel[cn][str(d)]
                    r['C'] += pos > 2 * n / 3
                if s in r['D']:
                    r['D'][s][1] += 1
                    r['D'][s][0] += lv == 0 and pos <= n / 2
            downs = [s for s in range(len(L)) if L[s] != 0 and (s == 0 or L[s - 1] == 0)]
            if not downs:
                continue
            if cn in LOOSE:
                r['loose'][cn] += len(downs)
            else:
                back = len(downs) == 1 and downs[0] + 1 < len(L) and L[downs[0] + 1] == 0
                r['A'].append((f'{cn} {nm[int(i)]} s{downs[0] + 1}', back))
    r['E'] = st.mean(r['E'])
    return r


def _mode(fn, g):
    """(ageing 'yes' / 'no', profile): runs before 24/11 have no 'frozen' -> the file name (g-no-... = AGEING NO)"""
    fz = g['frozen'] if 'frozen' in g else os.path.basename(fn).startswith('g-no-')
    return ('no' if fz else 'yes', g['profile'])


def gate_loans(runs):
    """LOANS on: each mode's 6 runs against LOANS_REF (the exception, see the docstring)"""
    fails, by = [], {}
    for fn, g in runs:
        by.setdefault(_mode(fn, g), []).append(measure(g))
    print('| mode (loans on) | runs | mean E (ref) | A tails | stayed down | B max | C max | D min | BRA/ARG |')
    print('|---|---|---|---|---|---|---|---|---|')
    for m, rs in sorted(by.items()):
        if m not in LOANS_REF:
            fails.append(f'{m}: no loans reference')
            continue
        e, a, dn, b, c, d, lo = LOANS_REF[m]
        got = (st.mean(r['E'] for r in rs), sum(len(r['A']) for r in rs),
               sum(1 for r in rs for _, bk in r['A'] if not bk), max(r['B'] for r in rs), max(r['C'] for r in rs),
               min(x / y for r in rs for x, y in r['D'].values()), {k: max(r['loose'][k] for r in rs) for k in LOOSE})
        print(f"| {' '.join(m)} | {len(rs)} | {got[0]:.3f} ({e:.3f}) | {got[1]} ({a}) | {got[2]} ({dn}) | {got[3]} ({b}) | "
              f"{got[4]} ({c}) | {got[5]:.0%} ({d:.0%}) | " + '/'.join(f'{got[6][k]} ({lo[k]})' for k in LOOSE) + ' |')
        mm = ' '.join(m)
        fails += [f'{mm}: E {got[0]:.4f} < {e} - {LOANS_E_TOL}'] if got[0] < e - LOANS_E_TOL else []
        fails += [f'{mm}: {n} {x} > {y}' for n, x, y in (('A tails', got[1], a), ('stayed down', got[2], dn),
                                                       ('B max', got[3], b), ('C max', got[4], c)) if x > y]
        fails += [f'{mm}: D min {got[5]:.4f} < {d}'] if got[5] < d - 1e-9 else []
        fails += [f'{mm}: A-BR {k} {got[6][k]} > {lo[k]}' for k in LOOSE if got[6][k] > lo[k]]
    print('giants gate, LOANS on (exception, L5 reference): ' + ('PASS' if not fails else 'FAIL\n  ' + '\n  '.join(fails)))
    return not fails


def gate(files):
    loaded = [(fn, json.load(open(fn))) for fn in files]
    on = [(fn, g) for fn, g in loaded if g.get('loans')]
    if on:
        ok = gate_loans(on)
        files = [fn for fn, g in loaded if not g.get('loans')]
        if not files:
            return ok
        print()
        return gate_off(files) and ok
    return gate_off(files)


def gate_off(files):
    fails, tails = [], []
    print('| run | A relegated | BRA/ARG | B rel. zone | C bottom third | D top half s5/s10/s20 | E | youth at floor |')
    print('|---|---|---|---|---|---|---|---|')
    for fn in files:
        g = json.load(open(fn))
        r = measure(g)
        run_ = f"{g['profile']} s{g['seed']}" + (f" mix {g['mix']}" if g.get('mix') is not None else '')
        d = {s: a / b for s, (a, b) in r['D'].items()}
        y = g.get('youth')
        print(f"| {run_} | {len(r['A'])} {' '.join(n + ('' if b else ' (stayed down)') for n, b in r['A'])} | "
              f"{'/'.join(str(r['loose'][c]) for c in LOOSE)} | {r['B']} | {r['C']} | "
              + '/'.join(f'{v:.0%}' for v in d.values()) + f" | {r['E']:.2f} | "
              + (f"{y['floor'] / y['n']:.1%}" if y and y['n'] else '-') + ' |')
        for n, b in r['A']:
            (tails if b else fails).append(f'{run_}: A {n}' + ('' if b else ' relegated, not straight back'))
        fails += [f'{run_}: A-BR {c} {r["loose"][c]} > {LOOSE[c]}' for c in LOOSE if r['loose'][c] > LOOSE[c]]
        fails += [f'{run_}: B {r["B"]} > {B_MAX}'] if r['B'] > B_MAX else []
        fails += [f'{run_}: C {r["C"]} > {C_MAX}'] if r['C'] > C_MAX else []
        fails += [f'{run_}: D s{s} {v:.0%} < {D_MIN:.0%}' for s, v in d.items() if v < D_MIN]
        fails += [f'{run_}: E {r["E"]:.2f} outside {E_RANGE}'] if not E_RANGE[0] <= round(r['E'], 2) <= E_RANGE[1] else []
    if len(tails) > A_TAIL:
        fails += [f'A: {len(tails)} tail cases > {A_TAIL}: ' + '; '.join(tails)]
    print(f"\n{len(files)} runs; A tail cases {len(tails)}/{A_TAIL}" + (': ' + '; '.join(tails) if tails else ''))
    print('giants gate: ' + ('PASS' if not fails else 'FAIL\n  ' + '\n  '.join(fails)))
    return not fails


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'run':
        kw = {}
        rest = a[1:]
        if '--frozen' in rest:
            kw['frozen'] = True
            rest.remove('--frozen')
        while '--seasons' in rest or '--mix' in rest:
            k = next(x for x in rest if x in ('--seasons', '--mix'))
            j = rest.index(k)
            kw[k[2:]] = (int if k == '--seasons' else float)(rest[j + 1])
            del rest[j:j + 2]
        run(rest[0], int(rest[1]), rest[2], **kw)
    elif a and a[0] == 'gate':
        sys.exit(0 if gate(a[1:]) else 1)
    else:
        sys.exit(__doc__)
