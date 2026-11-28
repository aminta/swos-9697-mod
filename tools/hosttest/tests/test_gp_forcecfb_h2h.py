"""4.3 (MC 26/11, S7 status 13 in world_cf_pergola): GPLAY_FORCE test builds - gp_forcecfb (gplay.c) forces the career
club to place k by swapping two rows' figures and the two place pointers; the season end's table sort then runs
lr_rank (lrank.c), whose classifica avulsa reads the head-to-head block LR_BLK by DIY row. On a points tie at the forced
place the block still said the natural order: lr_rank put the natural 1st back, while gplay had built the play-offs /
promotions on the forced order -> a club counted twice, Serie B 19 / 20, S7 size refusal (S7_LOG 13; LIGORNA / TRENTO
70 / 70). The fix: gp_forcecfb also swaps the two clubs' LR_BLK rows AND columns (GP_LRBLK -> LR_BLK, linked by
gplay.link_lrblk after lrank.patch; GPLAY_FORCE builds only, release exes byte-identical).

The build: HT_LRFORCE_BUILD (a GPLAY_FORCE=1 world build with HOSTTEST_SYMS, e.g. swostest build('world_lrforce',
GPLAY_FORCE 1, the 4.3 world); none: SKIP as a PASS). Unicorn, the build's objects relocated (test_lrank.Exe):
Serie D girone A seasons (random results through lr_res_hook, the rows as the game adds them), the career club = the
2nd of the natural table, forced to 1st (GP_FORCE 1): gp_forcecfb, then lr_rank (the season end's sort):
- a points tie at the top decided by the head-to-head: place 1 = the career club (PASS);
  red twin, the same state with GP_LRBLK = 1 (no block swap = the code before the fix): place 1 = the natural 1st;
- no tie: the career club 1st with and without the block swap (the force itself never depended on it);
- the block after the swap = the old block with the two clubs' rows and columns exchanged."""
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import test_lrank as tl  # noqa: E402

BUILD = os.environ.get('HT_LRFORCE_BUILD') or ''
SEASONS = int(os.environ.get('HT_LRFORCE_SEASONS') or 400)


def test_gp_forcecfb_h2h():
    import json
    if not BUILD or not os.path.exists(os.path.join(BUILD, 'ITALIAN.syms.json')):
        return True, f'SKIP: no GPLAY_FORCE build with syms (HT_LRFORCE_BUILD={BUILD!r})'
    tl.BUILD = BUILD
    x = tl.Exe()
    gs = json.load(open(os.path.join(BUILD, 'ITALIAN.syms.json')))['gplay']
    cs = {k[6:]: v for k, v in gs.items() if k.startswith('csyms.')}    # (the C symbols: flat 'csyms.<name>' keys)
    gl = lambda name: x.base[cs[name][0]] + cs[name][1]
    if 'GP_LRBLK' not in cs:
        return False, 'gplay: no GP_LRBLK (not a GPLAY_FORCE build, or the fix missing)'
    blk, plr = x.lin('LR_BLK'), gl('GP_LRBLK')
    if struct.unpack('<I', x.rd(plr, 4))[0] != blk:
        return False, f'GP_LRBLK {x.rd(plr, 4).hex()} != LR_BLK {blk:#x} (link_lrblk)'
    mgr_off = struct.unpack('<I', x.rd(gl('GP_LAYOUT2'), 4))[0]    # (offsetof(struct gp_in, mgr))
    force, cfb, gin = gl('gp_forcecfb'), gl('GP_CFB'), gl('GP_IN')
    rnd = random.Random(2611)
    n = x.rd(tl.ita(x, 5) + 7, 1)[0]                                # (Serie D girone A's clubs)
    tie = plain = 0
    for s in range(SEASONS):
        teams = [0x1300 | k + 1 for k in range(n)]
        x.wr(x.lin('SEASONP'), bytes([s % 90 + 1]))
        ud, _ = tl.setup(x, n, teams, teams[0], ent=5)
        rows = [[0] * 7 for _ in range(n)]
        tl.play(x, ud, tl.season(rnd, n), n * (n - 1), rows)
        x.call(x.lin('lr_rank'))
        nat = tl.order(x, ud, n)
        a, b = nat[0], nat[1]
        level = rows[a][6] == rows[b][6]
        if (tie if level else plain) >= 6:
            continue
        x.wr(x.lin('CAREERTEAM'), struct.pack('<H', teams[b]))
        x.wr(gin + mgr_off, struct.pack('<H', teams[b]))
        x.wr(cfb, struct.pack('<I', ud))
        st_ud, st_blk = x.rd(ud, 0x2B3 + 18 * n), x.rd(blk, 4 + tl.LR_N * tl.LR_N)
        got = {}
        for how in ('fix', 'red'):
            x.wr(ud, st_ud)
            x.wr(blk, st_blk)
            x.wr(plr, struct.pack('<I', blk if how == 'fix' else 1))
            x.call(force)
            if how == 'fix':
                q0, q1 = st_blk[4:4 + n * n], x.rd(blk + 4, n * n)
                sw = lambda i: b if i == a else a if i == b else i
                want = bytes(q0[sw(h) * n + sw(k)] for h in range(n) for k in range(n))
                if q1 != want:
                    return False, f'season {s}: the block after gp_forcecfb is not rows + columns {a} <-> {b} exchanged'
            x.call(x.lin('lr_rank'))
            got[how] = tl.order(x, ud, n)[0]
        x.wr(plr, struct.pack('<I', blk))
        if got['fix'] != b:
            return False, (f'season {s}: forced 1st = row {b} ({teams[b]:#x}), lr_rank put row {got["fix"]} first after '
                           f'the swap (tie {level}, points {rows[a][6]} / {rows[b][6]})')
        if level:
            if got['red'] != a:
                continue                                            # (a tie the avulsa does not decide by the pairs)
            tie += 1
        else:
            if got['red'] != b:
                return False, f'season {s}: no tie, yet without the block swap row {got["red"]} came first'
            plain += 1
        if tie >= 6 and plain >= 6:
            break
    if tie < 3:
        return False, f'only {tie} head-to-head ties at the top in {SEASONS} seasons (raise HT_LRFORCE_SEASONS)'
    return True, (f'{os.path.basename(BUILD)}: Serie D girone A ({n} clubs), the 2nd forced 1st: {tie} points ties '
                  f'decided by the head to head -> the forced club stays 1st; red twin (GP_LRBLK 1, the code before '
                  f'the fix) -> the natural 1st back; {plain} seasons without a tie: 1st with and without the swap; '
                  f'the block = rows + columns exchanged')
