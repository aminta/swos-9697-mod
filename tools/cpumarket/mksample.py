"""The CPU market's synthetic world (CC0, invented clubs and players): the engine repo's always-on market test
(tests/market/sample). Three leagues - one with three levels, one with a top division over two parallel groups, one
single division - and a pool file (no league), in the World 2026-27 pack format oracle_i reads.

python3 tools/cpumarket/mksample.py OUTDIR
"""
import csv
import json
import os
import random
import sys

SYL = ['BA', 'RO', 'MI', 'TE', 'KA', 'LU', 'NO', 'VI', 'SE', 'DA', 'FO', 'GI', 'PE', 'ZU', 'HA', 'LE']
LEAGUES = [   # (dir, country, nat, divisions [(teams, promoted, relegated)], parallel, quality by division)
    ('aaa', 'AAA', 1, [(10, 0, 2), (10, 2, 2), (10, 2, 0)], None, [(20, 32), (14, 26), (9, 20)]),
    ('bbb', 'BBB', 2, [(8, 0, 2), (6, 1, 0), (6, 1, 0)], {'upper': 0, 'first': 1, 'count': 2},
     [(16, 28), (8, 20), (8, 20)]),
    ('ccc', 'CCC', 3, [(8, 0, 0)], None, [(10, 22)]),
]
POOL = ('ddd', 'DDD', 4, 6, (6, 18))
TW = {   # row 13 (MC 22/11): real-style transfer windows (pack.json, cal.py) so the week runs have several overlapping
         # groups - aaa keeps the default (summer S..S+7 = weeks 56..63, winter 96..99); ccc's summer = aaa's (one
         # group of two countries); bbb's summer runs on past both (another group, open with them); every winter its own
    'bbb': {'summer': {'from': '15/07', 'to': '15/09'}, 'winter': {'from': '01/02', 'to': '28/02'}},
    'ccc': {'summer': {'from': '01/08', 'to': '31/08'}, 'winter': {'from': '02/01', 'to': '31/01'}},
}
ROLES = [('G', 'G')] * 3 + [('D', 'D'), ('D', 'RB'), ('D', 'LB')] * 3 + [('M', 'M'), ('M', 'RW'), ('M', 'LW')] * 3 + \
    [('A', 'A')] * 4


def word(r, n=2):
    return ''.join(r.choice(SYL) for _ in range(n))


def club_rows(r, d, cn, file, div, n0, n):
    return [{'key': f'{d}{n0 + k:03d}', 'name': f'{word(r, 3)} {cn}{n0 + k:02d}', 'coach': '', 'country': cn,
             'file': file, 'division': str(div) if file == 'league' else '', 'tactic': '0', 'kit1': '', 'kit2': '',
             'lineup': '', 'source': 'synthetic CC0', 'area': ''} for k in range(n)]


def players(r, club, nat, qlo, qhi):
    out = []
    n = r.randint(18, 26)
    roles = ROLES[:]
    while len(roles) < n:
        roles.append(r.choice(ROLES[3:]))
    for role, pos in roles[:n]:
        q = r.randint(qlo, qhi)
        sk = [0] * 7 if role == 'G' else [min(7, max(0, q // 7 + r.randint(-1, 1))) for _ in range(7)]
        out.append({'club': club, 'name': f'{word(r)} {word(r, 3)}', 'role': role, 'position': pos, 'number': '0',
                    'nat': str(nat if r.random() < 0.85 else r.randint(1, 5)), 'skin': 'light',
                    'born': str(r.randint(1987, 2008)) if r.random() > 0.02 else '',
                    'pa': sk[0], 've': sk[1], 'he': sk[2], 'ta': sk[3], 'co': sk[4], 'sp': sk[5], 'fi': sk[6],
                    'price': str(q)})
    return out


def write(d, clubs, pls, pack):
    os.makedirs(d, exist_ok=True)
    for fn, rows in (('clubs.csv', clubs), ('players.csv', pls)):
        with open(os.path.join(d, fn), 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    json.dump(pack, open(os.path.join(d, 'pack.json'), 'w'), indent=1)


def main(out):
    r = random.Random(2026)
    for d, cn, nat, divs, par, qs in LEAGUES:
        clubs, pls = [], []
        for i, (teams, pro, rel) in enumerate(divs):
            rows = club_rows(r, d, cn, 'league', i, len(clubs), teams)
            clubs += rows
            for c in rows:
                pls += players(r, c['key'], nat, *qs[i])
        lg = {'type': 'league', 'divisions': [{'teams': t, 'promoted': p, 'relegated': rl} for t, p, rl in divs]}
        if par:
            lg['parallel'] = par
        write(os.path.join(out, d), clubs, pls, dict({'competitions': [lg]}, **({'transfer_windows': TW[d]} if d in TW else {})))
    d, cn, nat, n, qs = POOL
    clubs = club_rows(r, d, cn, 'pool', None, 0, n)
    pls = [p for c in clubs for p in players(r, c['key'], nat, *qs)]
    write(os.path.join(out, d), clubs, pls, {'competitions': []})
    open(os.path.join(out, 'LICENSE'), 'w').write(
        'CC0 1.0: invented clubs and players (tools/cpumarket/mksample.py, SWOS 96/97 Mod), no real data.\n')


if __name__ == '__main__':
    main(sys.argv[1])
