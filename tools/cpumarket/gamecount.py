"""How many game-origin players (ABI 8: sm_note_game's store, SM_GAME_MAX) a 20-season career keeps at once (MC 20/11:
justify the store's cap with data, host-side, no DOSBox).

What makes one: a purchase by the human from a CPU club. The game fills the seller's slot at once with an INVENTED
player (cseg_56379's tail cseg_56615; cpurefill's default INVENTED), and mkt_buy_end notes him with sm_note_game at the
seller. His store entry is free again once he is out of the world (retired, gone; the engine reuses it), so the store
needs the most game-origin players IN THE WORLD at one time.

The model (an upper bound on the store's need): oracle_i.run (the engine's bit-exact reference) with the tests' human
drivers - TestHuman (smw.py --human: ~1 purchase a season) and TestHuman2 (the exe's week rule, the market tests'
heaviest human: a purchase at every week share of every window) - at a fixed human club. EVERY purchase from a CPU club
counts as an invention (a bought XTRA player, places 17+, gets none in the game; FROM SQUAD replaces it with a squad
player: both left out = more players than the game makes). The invented player joins the seller as sm_note_game makes
him (role of the bought player, born BORN_MISSING + season - 1, q = the seller's squad median: the game's cseg_567B5
skills from the squad) and then lives in the world like any player: ages, may be sold / released, retires. The human's
own sales are not modelled (sm_note_gone would only free entries).

The store (MC 20/11 Q2) is modelled as the engine keeps it (--cap, default SM_GAME_MAX 128): full, a dead entry is
evicted - a player out of the world, else a released one (a free agent, retired with it) -, else the new one is
refused. LIVE = game-origin players at a club (what no eviction can free): its peak is what the store must hold.

Usage: python3 tools/cpumarket/gamecount.py [--seasons 20] [--seed 1] [--driver 2|1] [--profile realistic] [--cap 128]
Prints per season the in-world and live counts after each season end; then the peaks, ends, evictions, refusals.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_i as O  # noqa: E402
import rules  # noqa: E402


class Count:
    """wraps a human driver: after it, every new human purchase from a CPU club makes an invented player there"""
    def __init__(self, drv, cap=128):
        self.drv, self.game, self.seen, self.made, self.peak, self.rows = drv, [], 0, 0, (0, ''), []
        self.cap, self.store, self.evicted, self.retired_fa, self.refused = cap, [], 0, 0, 0
        self.lpeak = (0, '')

    def room(self, w):
        """the engine's store (7480151 + MC 20/11 Q2): a free entry, else a dead one evicted - a player out of the world
        first, else a released one (a free agent: he retires with it; the longest released, ties by pid: MC 21/11) -,
        else False (refused, nothing made)"""
        if not self.cap or len(self.store) < self.cap:
            return True
        for i, pid in enumerate(self.store):
            if w.players[pid].club == O.RETIRED:
                del self.store[i]
                self.evicted += 1
                return True
        fa = [(w.players[pid].fa_since or 0, pid, i) for i, pid in enumerate(self.store) if w.players[pid].club == O.FA]
        if fa:                                          # (MC 21/11: the longest released first, ties by pid)
            _, pid, i = min(fa)
            w.retire(w.players[pid])
            w.listed.discard(pid)
            del self.store[i]
            self.evicted += 1
            self.retired_fa += 1
            return True
        self.refused += 1
        return False

    def __call__(self, w, wno, at, nbuy):
        buys = []
        nm = w.note_move

        def note_move(p, to, price, wno_, from_seen=None):   # (the seller: where the human saw him, else his club)
            fs = from_seen if from_seen is not None else p.club
            nm(p, to, price, wno_, from_seen)
            if to == w.hclub and fs is not None and fs >= 0 and not w.is_h(fs):
                buys.append((p.id, fs))
        w.note_move = note_move
        try:
            self.drv(w, wno, at, nbuy)
        finally:
            del w.note_move
        for pid, fs in buys:
            c = w.clubs[fs]
            if len(c.players) >= O.I.SQUAD_MAX + 2:          # (SM_SQUAD_CAP: sm_note_game refuses, nothing made)
                continue
            if not self.room(w):
                continue
            qs = sorted(w.players[x].q for x in c.players) or [0]
            p = O.P(id=len(w.players), name=None, nat=c.nat, role=w.players[pid].role,
                    born=rules.BORN_MISSING + w.season - 1, q=qs[len(qs) // 2], club=fs, orig=None, gen=True,
                    filler=False, fa_since=w.season if w.loans_on else 0,   # (4.3 FIFA loans: since, loans on - C sm_note_game)
                    moved_w=-1, aged=(w.season - 1) & 1)
            w.players.append(p)
            w.add(c, p.id)
            self.game.append(p.id)
            self.store.append(p.id)
            self.made += 1
        self.mark(w, f'window {wno}')

    def mark(self, w, tag):
        """in the world (not retired: at a club or a free agent) and LIVE (at a club: an entry eviction cannot free)"""
        n = sum(1 for i in self.game if w.players[i].club != O.RETIRED)
        live = sum(1 for i in self.game if w.players[i].club >= 0)
        if n > self.peak[0]:
            self.peak = (n, f'season {len(self.rows) + 1} {tag}')
        if live > self.lpeak[0]:
            self.lpeak = (live, f'season {len(self.rows) + 1} {tag}')
        self.live = live
        return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seasons', type=int, default=20)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--driver', type=int, default=2)
    ap.add_argument('--profile', default='realistic')
    ap.add_argument('--cap', type=int, default=128, help='the store (SM_GAME_MAX); 0: no cap, no eviction')
    ap.add_argument('--club', default=None, help='the human club (name); default: the first Serie A club')
    a = ap.parse_args()
    k = Count(O.TestHuman2() if a.driver == 2 else O.TestHuman(), a.cap)
    w0 = O.World(a.seed, a.profile, O.WORLD, 1, None)
    hc = next(c.idx for c in w0.clubs if (a.club and c.name == a.club) or (not a.club and c.country == 'ITA' and c.div == 0))
    del w0
    ev = []
    orig_end = O.World.season_end

    def season_end(self, *x, **kw):                     # (after each season end: the in-world count)
        out = orig_end(self, *x, **kw)
        n = k.mark(self, 'season end')
        if kw.get('native', x[3] if len(x) > 3 else True):
            k.rows.append((len(k.rows) + 1, k.made, n, k.live))
            print(f'season {len(k.rows):2d} end: made {k.made:4d}, in the world {n:4d}, live {k.live:4d}', flush=True)
        return out
    O.World.season_end = season_end
    try:
        O.run(seasons=a.seasons, seed=a.seed, profile=a.profile, quiet=True, human=k, hclub=hc, events=ev)
    finally:
        O.World.season_end = orig_end
    print(f'driver TestHuman{"2" if a.driver == 2 else ""}, seed {a.seed}, {a.profile}, human club {hc}: '
          f'{k.made} invented in {a.seasons} seasons; in the world peak {k.peak[0]} ({k.peak[1]}), end {k.rows[-1][2]}; '
          f'LIVE peak {k.lpeak[0]} ({k.lpeak[1]}), end {k.rows[-1][3]}; store {a.cap or "no cap"}: evicted {k.evicted} '
          f'(hgret {k.retired_fa}: released players retired with theirs), refused {k.refused} (hgfull)')


if __name__ == '__main__':
    main()
