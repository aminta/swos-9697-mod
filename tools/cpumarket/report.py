"""CPU market oracle: the report of several runs (profiles x seeds) as Markdown.

python3 tools/cpumarket/report.py OUT.md run-*.json
"""
import json
import math
import sys

TOPS = ('ENG', 'ITA', 'ESP', 'GER', 'FRA', 'BRA')


def mean(v):
    v = [x for x in v if x is not None and not (isinstance(x, float) and math.isnan(x))]
    return sum(v) / len(v) if v else float('nan')


def summary(r):
    rows = r['rows']
    last = rows[-1]
    later = rows[1:]
    out = {
        'run': f"{r['profile']} seed {r['seed']}",
        'moves top club / season': mean([x['top_moves_per_club'] for x in later]),
        'moves any club / season': mean([x['all_moves_per_club'] for x in later]),
        'free signings / season': mean([x.get('free_signings', 0) for x in later]),
        'fillers / season': mean([x['fills'] for x in later]),
        'mean q s1 -> last': f"{rows[0]['mean_q']:.2f} -> {last['mean_q']:.2f}",
        'mean age s1 -> last': f"{rows[0]['mean_age']:.1f} -> {last['mean_age']:.1f}",
        'original players left': f"{last['orig_share']:.0%}",
        'season-1 XI still in it (top clubs) s3 / s6 / last': ' / '.join(
            f"{rows[k]['xi_kept']:.0%}" for k in (2, 5, len(rows) - 1) if k < len(rows)),
        'GK min / squad min-max': f"{min(x['gk_min'] for x in rows)} / {min(x['squad_min'] for x in rows)}-"
                                  f"{max(x['squad_max'] for x in rows)}",
        'sidecar (ids) KB': round(last['sidecar']['bytes_ids'] / 1024),
        'sidecar (records) KB': round(last['sidecar']['bytes_records'] / 1024),
    }
    for cn in TOPS:
        t = r['titles'].get(cn, {})
        top = sorted(t.items(), key=lambda kv: -kv[1])[:3]
        out[f'{cn} titles'] = ', '.join(f'{k} {v}' for k, v in top) + f' ({len(t)} winners)'
        out[f'{cn} rho vs s1 last'] = round(last['rho_vs_season1'].get(cn, float('nan')), 2)
        out[f'{cn} top4-bottom4 s1 -> last'] = (f"{rows[0]['top4_bottom4_gap'].get(cn, float('nan')):.1f} -> "
                                                f"{last['top4_bottom4_gap'].get(cn, float('nan')):.1f}")
        out[f'{cn} gini s1 -> last'] = (f"{rows[0]['gini'].get(cn, float('nan')):.3f} -> "
                                        f"{last['gini'].get(cn, float('nan')):.3f}")
    out['state hash'] = r['state_hash']
    return out


def main(out, files):
    rs = [json.load(open(f)) for f in files]
    ss = [summary(r) for r in rs]
    keys = list(ss[0])
    lines = ['| | ' + ' | '.join(s['run'] for s in ss) + ' |', '|---|' + '---|' * len(ss)]
    for k in keys[1:]:
        lines.append(f'| {k} | ' + ' | '.join(f'{s[k]:.2f}' if isinstance(s[k], float) else str(s[k])
                                             for s in ss) + ' |')
    open(out, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
