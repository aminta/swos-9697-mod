"""Host test of h3's frame rule (h3frame.frame16, MC 15/11 Q4) over the oracle's 20-season World run: at every sweep
point (the start, after each window: fix_squads done) every CPU club's shown 16 has 2 goalkeepers with slot 0 a
goalkeeper, no pid twice, every shown pid in its SmWorld squad; the start is the identity (the shipped 16); past the
start every frame shows 16 (MC 15/11 c3: the season end's fills + fix_squads' 14 outfielders).

Season ends are sweep points too (MC 15/11: the 2-GK invariant at every sweep). NAMES (a NAMES.W5 path): the h3b
names rule too (mknames.pick over the club's real squad + the generated ones placed in slot order): no full-name
duplicate among a club's shown 16 + real squad; the fallback's rate (MC 15/11).

python3 tools/cpumarket/test_h3frame.py [SEASONS] [PROFILE] [GEN 0/1] [SEED] [NAMES]   (needs the World 2026-27 packs); exit 1 on any FAIL
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_i as O  # noqa: E402
import h3frame as H  # noqa: E402


def main(seasons=20, profile='realistic', gen_ok=False, seed=1, names=None):
    st = {'points': 0, 'frames': 0, 'bad': Counter(), 'flags': Counter(), 'ex': [], 'id_ok': 0, 'swaps': 0,
          'refills': 0, 'nm': Counter()}
    loc, sr = {}, {}

    def sweep(w, tag):
        if not loc:                                 # (the shipped files: a club's players in pid order = its slots)
            for c in w.clubs:
                for s, p in enumerate(c.players):
                    loc[p] = (c.idx, 0, s)
                sr[c.idx] = [w.players[c.players[s]].role if s < len(c.players) else None for s in range(16)]
        role = lambda p: w.players[p].role
        q = lambda p: w.players[p].q
        st['points'] += 1
        for c in w.clubs:
            if w.is_h(c.idx):
                continue
            lc = lambda p: loc.get(p) if not w.players[p].gen else None
            slots, flags = H.frame16((c.idx, 0), list(c.players), lc, q, role, sr[c.idx], gen_ok)
            st['frames'] += 1
            st['flags'].update(flags)
            bad = H.check(slots, c.players, role)
            if tag != 'init' and sum(p is not None for p in slots) < 16:   # (MC 15/11 c3: never fewer than 16 shown)
                bad.append('below 16 ' + ('end' if tag == 'end' else 'window'))
            if tag == 'init':
                ship = [p for p in c.players if loc[p][2] < 16]
                ok = slots[:len(ship)] == ship and all(x is None for x in slots[len(ship):])
                st['id_ok'] += ok
                if not ok:
                    bad.append('identity')
            else:
                st['refills'] += sum(1 for s, p in enumerate(slots) if p is not None and lc(p) and lc(p)[:2] ==
                                     (c.idx, 0) and lc(p)[2] != s)
                st['swaps'] += sum(1 for p in slots if p is not None and (not lc(p) or lc(p)[:2] != (c.idx, 0)))
            if names:
                bad += _names(w, c, slots, lc, names, seed, st['nm'])
            for b in bad:
                st['bad'][b] += 1
                if len(st['ex']) < 6:
                    st['ex'].append((tag, c.idx, c.name, b, [role(p) if p is not None else '-' for p in slots]))

    ow, oi, ose = O.World.window, O.World.__init__, O.World.season_end

    def season_end(self, *a, **k):
        r = ose(self, *a, **k)
        sweep(self, 'end')
        return r

    def window(self, kind, wno):
        r = ow(self, kind, wno)
        sweep(self, f'{kind}{wno}')
        return r

    def init(self, *a, **k):
        oi(self, *a, **k)
        sweep(self, 'init')

    O.World.window, O.World.__init__, O.World.season_end = window, init, season_end
    try:
        O.run(seasons=seasons, seed=seed, profile=profile, quiet=True)
    finally:
        O.World.window, O.World.__init__, O.World.season_end = ow, oi, ose
    print(f'h3frame {profile} {seasons} seasons, generated shown {gen_ok}: {st["points"]} sweep points, {st["frames"]} frames, identity at the '
          f'start {st["id_ok"]}; shown arrivals {st["swaps"]}, own XTRA moved up {st["refills"]}; flags '
          f'{dict(st["flags"])}; broken {dict(st["bad"]) or "none"}')
    if names:
        nm = st['nm']
        print(f'  names (seed {seed}): {nm["gen"]} generated shown, fallback (first name changed) {nm["fallback"]}, '
              f'surname step > 0 {nm["step"]}, full-name duplicates {nm["dup"]}')
    for e in st['ex']:
        print('  ', e)
    return not st['bad']


def _names(w, c, slots, lc, names, seed, nm):
    """the h3b names rule on one frame: [] or ['dup name']"""
    import mknames as N
    taken, d = {w.players[p].name for p in c.players if lc(p)}, 0
    for p in slots:
        if p is None or lc(p):
            continue
        k, n = N.pick(N.gen_names(names, seed, p, w.players[p].nat)[0], taken)
        taken.add(n)
        d += k == N.NCAND
        nm['gen'] += 1
        nm['fallback'] += N.GSKIP <= k < N.NCAND
        nm['step'] += 0 < k < N.GSKIP
        nm['dup'] += k == N.NCAND
    return ['dup name'] if d else []


if __name__ == '__main__':
    a = sys.argv[1:]
    sys.exit(0 if main(int(a[0]) if a else 20, a[1] if len(a) > 1 else 'realistic',
                         len(a) > 2 and a[2] == '1', int(a[3]) if len(a) > 3 else 1,
                         open(a[4], 'rb').read() if len(a) > 4 else None) else 1)
