"""v3 vs v3i (the integer twin): the same metrics within a tolerance, per profile over the seeds' mean, and the
Irwin-Hall draws' sd against v3's gauss per use (MC 12/11).

python3 tools/cpumarket/compare_i.py OUT.md V3_DIR V3I_DIR      exit 1 when a metric is out of its tolerance
"""
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules_i as I  # noqa: E402

TOPS = ('ENG', 'ITA', 'ESP', 'GER', 'FRA', 'BRA')


def mean(v):
    v = [x for x in v if x is not None and not (isinstance(x, float) and math.isnan(x))]
    return sum(v) / len(v) if v else float('nan')


def metrics(r):
    rows, last = r['rows'], r['rows'][-1]
    later = rows[1:]
    return {
        'moves top club / season': mean([x['top_moves_per_club'] for x in later]),
        'moves any club / season': mean([x['all_moves_per_club'] for x in later]),
        'free signings / season': mean([x['free_signings'] for x in later]),
        'fillers / season': mean([x['fills'] for x in later]),
        'retired / season': mean([x['retired'] for x in rows]),
        'youth / season': mean([x['youth'] for x in rows]),
        'mean q last': last['mean_q'],
        'mean age last': last['mean_age'],
        'original players left': last['orig_share'],
        'season-1 XI kept s3': rows[2]['xi_kept'] if len(rows) > 2 else float('nan'),
        'season-1 XI kept last': last['xi_kept'],
        'GK min': min(x['gk_min'] for x in rows),
        'squad min': min(x['squad_min'] for x in rows),
        'squad max': max(x['squad_max'] for x in rows),
        'sidecar ids KB': last['sidecar']['bytes_ids'] / 1024,
        'rho vs s1 last (tops)': mean([last['rho_vs_season1'].get(c) for c in TOPS]),
        'gini last (tops)': mean([last['gini'].get(c) for c in TOPS]),
        'top4-bottom4 last (tops)': mean([last['top4_bottom4_gap'].get(c) for c in TOPS]),
        'title winners (tops)': mean([len(r['titles'].get(c, {})) for c in TOPS]),
    }


# (metric: absolute tolerance, or a share when < 0 -> -0.15 = 15 % of v3's value; fillers: ~1 a season in the
#  whole world, so absolute)
TOL = {'moves top club / season': -0.15, 'moves any club / season': -0.15, 'free signings / season': -0.25,
       'fillers / season': 1.0, 'retired / season': -0.1, 'youth / season': -0.05, 'mean q last': 0.5,
       'mean age last': 0.5, 'original players left': 0.05, 'season-1 XI kept s3': 0.06,
       'season-1 XI kept last': 0.04, 'sidecar ids KB': -0.15, 'rho vs s1 last (tops)': 0.15,
       'gini last (tops)': 0.02, 'top4-bottom4 last (tops)': 0.6, 'title winners (tops)': 2.0}
HARD = {'GK min': lambda x: x >= 2, 'squad min': lambda x: x >= 16, 'squad max': lambda x: x <= 30}


def load(d, profile):
    return [json.load(open(f)) for f in sorted(glob.glob(os.path.join(d, f'run-{profile}-s*-n20.json')))]


def main(out, d3, d3i):
    lines, bad = [], []
    lines += ['## Irwin-Hall vs gauss (sd in q units)', '', '| use | v3 gauss sd | v3i Irwin-Hall sd | K |',
              '|---|---|---|---|']
    for (name, sd, ih), k in zip(I.sds(), (I.AGE_K, I.YOUTH_K, I.FILLER_K)):
        lines.append(f'| {name} | {sd:.3f} | {ih:.3f} | {k} |')
        if abs(ih - sd) > 0.05 * sd:
            bad.append(f'sd {name}')
    for prof in ('realistic', 'calm'):
        a, b = load(d3, prof), load(d3i, prof)
        if not a or not b:
            lines.append(f'\n{prof}: missing runs ({len(a)} v3, {len(b)} v3i)')
            bad.append(prof)
            continue
        ma = [metrics(r) for r in a]
        mb = [metrics(r) for r in b]
        lines += ['', f'## {prof} ({len(a)} v3 seeds, {len(b)} v3i seeds, 20 seasons): seeds\' mean', '',
                  '| metric | v3 | v3i | tolerance | ok |', '|---|---|---|---|---|']
        for k in ma[0]:
            x, y = mean([m[k] for m in ma]), mean([m[k] for m in mb])
            if k in HARD:
                ok = HARD[k](min(m[k] for m in mb) if k != 'squad max' else max(m[k] for m in mb))
                tol = 'hard'
            else:
                t = TOL[k]
                lim = abs(t * x) if t < 0 else t
                ok = abs(y - x) <= lim
                tol = f'{-t:.0%}' if t < 0 else f'{t}'
            if not ok:
                bad.append(f'{prof}: {k}')
            lines.append(f'| {k} | {x:.3f} | {y:.3f} | {tol} | {"yes" if ok else "**NO**"} |')
        lines.append('')
        lines.append('v3i state hashes: ' + ', '.join(f"s{r['seed']} {r['state_hash']}" for r in b))
    lines.append('')
    lines.append('All within tolerance.' if not bad else 'OUT OF TOLERANCE: ' + '; '.join(bad))
    open(out, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    return not bad


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:4]) else 1)
