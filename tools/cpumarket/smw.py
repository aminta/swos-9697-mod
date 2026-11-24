"""The C market module's test inputs and goldens from oracle v3i (engine repo tests/market/):
- world.smw: the world as loaded, before sm_init (little-endian, layout below);
- tables-<profile>-s<seed>.smt: every season's final tables (the league the driver played; sm_season_end's input);
- golden-moves.tsv / golden-trace.tsv: v3i's moves and hashes after every step (what sm_run must print);
- --human: the same with oracle_i.TestHuman's moves between the buyers (human-<tag>.tsv, tables-h-, golden-h-).
- --start S: a fresh market from season S (sm_init's season, ABI 5, MC 13/11 S2), seasons S..: tables-st<S>-, golden-st<S>-.
- --league C,..: oracle_i.SeasonI drives every league but those countries' (the host's: v3's float driver stands in for
  the game): tables-l-<tag>.smt (all the final tables, global division order: what sm_run's driver + the host's must
  give), league-<tag>.txt (the host countries' indices, or "none"), golden-l-.

python3 tools/cpumarket/smw.py WORLD_DIR OUT_DIR [--seed 1] [--profile calm] [--seasons 20]

world.smw (all little-endian):
  'SMW1' u32 1, u32 players, u32 clubs, u16 countries, u16 divisions, u16 levels (keys), u16 homes, u16 start year
  per country (the league countries, pack order): u16 first division, u16 divisions, u16 levels,
      per level: u16 first local division, u16 local divisions, u16 level key
  per division (global, country order): u16 country, u16 local index, u8 promoted, u8 relegated, u16 size
  per club: u16 home (the clubs.csv country, interned), u16 league country (0xFFFF none), i16 local division (-1),
      u16 level key, u16 players, then u32 player ids (arrival order)
  per player: u8 role (0 G, 1 D, 2 M, 3 A), u16 nat, u16 born, u16 q16, i16 club
  optional (option 2, --revenue): 'BRD0', then per club i16 brand0 from revenue (-32768: none, the squad-value
      brand0); the C module's sm_init takes them as is (revenue.py)
tables-*.smt (SMT2, C6 - MC 15/11; SMT1, one world-wide table set a season, converted in the C6 rebaseline commit):
  'SMT2' u16 2 (version), u16 seasons, u32 events; then the events in the run's order, each a type byte:
  'W' a window:         u8 kind (0 summer, 1 winter), u16 season, u32 wno
  'H' a league half:    u8 leg, u16 season (the market's at that time), u16 n, n x u16 country (the leagues played)
  'E' a season end:     u8 native (1: the native end - its countries + the native part, season += 1), u16 cs (the
                        career season it belongs to), u16 n, n x u16 country (key order), u16 tables, per table:
                        u16 country, u16 local division, u16 rows, rows of (u16 club, u16 points, u16 games) in the
                        final order.
  row 13 (MC 22/11, --weeks): window instances by country group, in place of 'W':
  'G' a group's begin:  u8 kind, u16 season, u32 wno, u16 g (the group's smallest home id), u16 n, n x u16 home
                        (the SMW's interned clubs.csv country, ascending: SmWin.cset's bits; Q9: homes without pack
                        windows are in the default windows' groups)
  'S' a group's step:   u8 0, u16 season, u16 g, u16 upto (its buyers done after it: share(t - B'))
  'X' a group's close:  u8 0, u16 season, u16 g (the rest of its buyers, the host's last moves, its fills)
- --weeks CO: oracle_i.run_weeks, the career in pack CO (its S = the frame): tables-wk-, golden-wk-.
- --revenue TSV: option 2, brand0 from revenue (revenue.py): world-rv.smw (with SMW1's BRD0 table), tables-rv-,
  golden-rv-.
- --plan CO:SLOT,..: the C6 world plan (slot A / B / N / C + an optional group name, oracle_i.run's plan): files as
  tables-c6-, golden-c6-, plan-<tag>.txt (the plan as given); with --league: tables-lc6-, golden-lc6- (the driver
  plays each group's halves at its own dates: per-country legs).
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_i as O  # noqa: E402


def snapshot(w):
    cns = list(w.countries)
    cidx = {cn: k for k, cn in enumerate(cns)}
    homes = {}
    for c in w.clubs:
        homes.setdefault(c.country, len(homes))
    b = bytearray(b'SMW1' + struct.pack('<IIIHHHHH', 1, len(w.players), len(w.clubs), len(cns),
                                        sum(len(w.countries[cn]['divs']) for cn in cns), len(w.level_keys),
                                        len(homes), O.START_YEAR))
    divs, d0 = [], 0
    for cn in cns:
        co = w.countries[cn]
        b += struct.pack('<HHH', d0, len(co['divs']), len(co['levels']))
        for L, ds in enumerate(co['levels']):
            assert ds == list(range(ds[0], ds[0] + len(ds))), (cn, L, ds)     # (a level = consecutive divisions)
            b += struct.pack('<HHH', ds[0], len(ds), w.level_keys.index((cn, L)))
        for i, dv in enumerate(co['divs']):
            divs.append((cidx[cn], i, dv.get('promoted', 0) or 0, dv.get('relegated', 0) or 0, co['size'][i]))
        d0 += len(co['divs'])
    for x in divs:
        b += struct.pack('<HHBBH', *x)
    for c in w.clubs:
        lc = cidx.get(c.country, 0xFFFF) if c.div is not None else 0xFFFF
        b += struct.pack('<HHhHH', homes[c.country], lc, -1 if c.div is None else c.div, c.level, len(c.players))
        b += struct.pack(f'<{len(c.players)}I', *c.players)
    for p in w.players:
        b += struct.pack('<BHHHh', O.ROLES.index(p.role), p.nat, p.born, p.q, p.club)
    if w.brd0:
        b += b'BRD0' + struct.pack(f'<{len(w.clubs)}h', *(w.brd0.get(c.idx, -32768) for c in w.clubs))
    return bytes(b), cidx


def tables_bin(events, seasons, cidx, ordered=False):
    """SMT2 from oracle_i.run's events"""
    b = bytearray(b'SMT2' + struct.pack('<HHI', 2, seasons, len(events)))
    for e in events:
        if e[0] == 'W':
            b += struct.pack('<cBHI', b'W', e[1], e[2], e[3])
        elif e[0] == 'G':
            _, k, se, wno, g, hs = e
            b += struct.pack('<cBHIHH', b'G', k, se, wno, g, len(hs)) + struct.pack(f'<{len(hs)}H', *hs)
        elif e[0] in 'SX':
            b += struct.pack('<cBHH', e[0].encode(), 0, e[1], e[2]) + (struct.pack('<H', e[3]) if e[0] == 'S' else b'')
        elif e[0] == 'H':
            b += struct.pack('<cBHH', b'H', e[1], e[2], len(e[3])) + struct.pack(f'<{len(e[3])}H', *(cidx[c] for c in e[3]))
        else:
            _, cs, cset, native, final = e
            b += struct.pack('<cBHH', b'E', int(native), cs, len(cset)) + struct.pack(f'<{len(cset)}H', *(cidx[c] for c in cset))
            b += struct.pack('<H', len(final))
            its = sorted(final.items(), key=lambda kv: (cidx[kv[0][0]], kv[0][1])) if ordered else final.items()
            for (cn, dv), rows in its:
                b += struct.pack('<HHH', cidx[cn], dv, len(rows))
                for i, pts, gm in rows:
                    b += struct.pack('<HHH', i, pts, gm)
    return bytes(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('world')
    ap.add_argument('out')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--profile', default='calm')
    ap.add_argument('--seasons', type=int, default=20)
    ap.add_argument('--human', action='store_true', help="with oracle_i.TestHuman's moves: human-<tag>.tsv (sm_run "
                    "SM_RUN_HUMAN) and the goldens / tables as tables-h-, golden-h-")
    ap.add_argument('--human2', action='store_true', help="oracle_i.TestHuman2 (weeks, contested buys): human2-<tag>.tsv, "
                    "tables-h2-, golden-h2-")
    ap.add_argument('--humanb', action='store_true', help="oracle_i.TestHumanB (TestHuman2 + the human's B team "
                    "= (hclub + 1) mod clubs: call-ups, returns, sm_note_new replacements): humanb-<tag>.tsv, "
                    "tables-hb-, golden-hb-")
    ap.add_argument('--hjob', help="with --humanb: S:C, the human takes club C at season S's start (no B team): "
                    "humanj-<tag>.tsv (its 'job S C' line), tables-hj-, golden-hj-")
    ap.add_argument('--hclub', type=int, help="the human's club (SM_CF_HUMAN; default with --human / --human2: "
                    "(7 x seed + 3) mod clubs); written as human-*.tsv's first line 'human IDX'")
    ap.add_argument('--frozen', action='store_true', help="the career option ageing NO (SmWorld.frozen): files as "
                    "tables-f-, golden-f- (with --human2: humanf2-, tables-fh2-, golden-fh2-)")
    ap.add_argument('--start', type=int, default=1, help="a fresh market from season S (sm_init's season, ABI 5; "
                    "sm_run SM_RUN_START): files as tables-st<S>-, golden-st<S>-")
    ap.add_argument('--league', help="the integer league driver (oracle_i.SeasonI); the host plays these countries "
                    "(comma-separated codes, or 'none')")
    ap.add_argument('--revenue', help="option 2: brand0 from this revenue TSV (revenue.py; files as rv-..., the "
                    "snapshot gets SMW1's BRD0 table)")
    ap.add_argument('--weeks', help="row 13: oracle_i.run_weeks with the career in this pack (e.g. ita): window "
                    "instances by country group; files as tables-wk-, golden-wk-. CO:S: the career frame from week S "
                    "instead of CO's own (Q5 = B twins: windows across the roll); files as tables-wr-, golden-wr-")
    ap.add_argument('--plan', help="the C6 world plan, CO:SLOT,.. (e.g. BBB:A,CCC:C): files as tables-c6-, golden-c6-")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    plan = dict(x.split(':') for x in a.plan.split(',')) if a.plan else None
    if a.revenue:
        O.REVENUE = a.revenue                       # (every World of this run: the snapshot's and the goldens')
    w0 = O.World(a.seed, a.profile, a.world)
    snap, cidx = snapshot(w0)
    open(os.path.join(a.out, 'world-rv.smw' if a.revenue else 'world.smw'), 'wb').write(snap)
    tr, tabs, ev = [], [], []
    hum = O.TestHumanB() if a.humanb else O.TestHuman2() if a.human2 else O.TestHuman() if a.human else None
    if a.hclub is None and hum:
        a.hclub = (7 * a.seed + 3) % len(w0.clubs)
    host = () if not a.league or a.league == 'none' else tuple(a.league.split(','))
    if a.weeks:
        co, _, fs = a.weeks.partition(':')
        w, tr, ev = O.run_weeks(a.seasons, a.seed, a.profile, a.world, career=co, events=ev,
                                frame=int(fs) if fs else None)
        tag, p = f'{a.profile}-s{a.seed}', 'wr' if fs else 'wk'
        open(os.path.join(a.out, f'tables-{p}-{tag}.smt'), 'wb').write(tables_bin(ev, a.seasons, cidx))
        with open(os.path.join(a.out, f'golden-{p}-moves-{tag}.tsv'), 'w') as f:
            for m in w.moves:
                f.write('\t'.join(map(str, m)) + '\n')
        with open(os.path.join(a.out, f'golden-{p}-trace-{tag}.tsv'), 'w') as f:
            for t in tr:
                f.write(f'{t[0]}\t{t[1]}\t{t[2]}\t{t[3]:08x}\t{t[4]:08x}\n')
        print(f'{a.out}: --weeks {a.weeks}: {len(ev)} events, {len(w.moves)} moves')
        return
    res, w = O.run(a.seasons, a.seed, a.profile, a.world, quiet=True, trace=tr, tables_out=tabs, human=hum,
                   league='int' if a.league else 'float', host=host, hclub=a.hclub, frozen=a.frozen,
                   hclub2=(a.hclub + 1) % len(w0.clubs) if a.humanb else None,
                   hjob=tuple(int(x) for x in a.hjob.split(':')) if a.hjob else None, start=a.start, plan=plan,
                   events=ev)
    tag = f'{a.profile}-s{a.seed}'
    h = 'hj-' if a.hjob else 'hb-' if a.humanb else 'h2-' if a.human2 else 'h-' if a.human else 'l-' if a.league else ''
    if a.frozen:
        h = 'f' + (h or '-')
    if a.revenue:
        assert not h and a.start == 1 and not plan, '--revenue with the plain runs only'
        h = 'rv-'
    if a.start > 1:
        assert not h, '--start with the plain runs only'
        h = f'st{a.start}-'
    if plan:
        assert h in ('', 'l-'), '--plan with the plain or the league-driver runs only'
        h = 'lc6-' if h == 'l-' else 'c6-'
        open(os.path.join(a.out, f'plan-{tag}.txt'), 'w').write(a.plan + '\n')
    open(os.path.join(a.out, f'tables-{h}{tag}.smt'), 'wb').write(tables_bin(ev, a.seasons, cidx, bool(a.league)))
    if a.league:
        with open(os.path.join(a.out, f'league-{"lc6-" if plan else ""}{tag}.txt'), 'w') as f:
            f.write((' '.join(str(cidx[c]) for c in host) or 'none') + '\n')
    if hum:
        with open(os.path.join(a.out, f'human{"f" if a.frozen else ""}{"2" if a.human2 else "j" if a.hjob else "b" if a.humanb else ""}-{tag}.tsv'), 'w') as f:
            if a.hclub is not None:
                f.write(f'human {a.hclub}\n')
            if a.humanb:
                f.write(f'human2 {(a.hclub + 1) % len(w0.clubs)}\n')
            if a.hjob:
                f.write('job %s %s\n' % tuple(a.hjob.split(':')))
            for x in hum.log:
                f.write('\t'.join(map(str, x)) + '\n')
    with open(os.path.join(a.out, f'golden-{h}moves-{tag}.tsv'), 'w') as f:
        for m in w.moves:
            f.write('\t'.join(map(str, m)) + '\n')
    with open(os.path.join(a.out, f'golden-{h}trace-{tag}.tsv'), 'w') as f:
        for t in tr:
            f.write(f'{t[0]}\t{t[1]}\t{t[2]}\t{t[3]:08x}\t{t[4]:08x}\n')
    if a.humanb:
        print(f'TestHumanB: {hum.callups} call-ups, {hum.returns} returns, {hum.news} new players, '
              f'{hum.contested} contested buys')
    if a.human2:
        print(f'TestHuman2: {hum.contested} contested buys ({hum.negative} with the seller\'s cash going negative, '
              f'{hum.rereleased} of players the buyer had released), {len(hum.log)} human moves')
    print(f'{a.out}: {len(w0.players)} players, {len(w0.clubs)} clubs, {res["moves_total"]} moves, '
          f'{len(snap)} B snapshot, state {res["state_hash"]}')


if __name__ == '__main__':
    main()
