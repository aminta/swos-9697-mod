"""4.3 A2, the Gueye fix (MC 29/11): the World 2026-27 cup clubs' W1 records (careerworld WTMD, careerFileBuffer's word
of them, <= 128) in the market's H3-cache sweep - mkth3.c mkt_cache / mkt_h3_sweep_w1 linked -DMKT_SITES on the
relocated game (test_mktsite._Site: test_mktbin._Trade's World 2026-27 career, its 22 clubs in the team cache).

- test_mktw1_sweep (MC 29/11 J1): a CPU club's record copied into W1 record 0 and made stale (a player's name blanked);
  CFB = 1: the full non-fresh mkt_h3_sweep(0) (job end, dirty load) leaves the W1 records alone (their cost: ~2.3 ticks
  each); mkt_h3_sweep_w1(0) (the restart) rewrites it from SmWorld = the cache copy, player for player. CFB 0: nothing.
- test_mktw1_load: mkt_h3_sweep_w1(1) (mkt_load_car's fresh sweep after w_load_tail rebuilt the W1 records, P1): the
  W1 copy rewritten, the cache's stale copy untouched (W1 only), 1 club rewritten; CFB 0: nothing.
- test_mktw1_invariant (MC 29/11 J1): load / buy from a W1 club / sale to a W1 club / job / save / dirty load / restart,
  each W1 record against its SmWorld view; red -DMKT_RED_JOBW1 (no job-end rewrite) FAILs at the job change.
- test_mktw1_cap: CFB = 200: the records past 128 are never touched (a stale copy at W1 record 128 stays)."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mktsite as T_  # noqa: E402

M = T_.M
B = M.B
WTMD = B.LOADER_AT + B.MKT_SWEEP_EXT['MKT_WTMD']
CFB = B.LOADER_AT + B.MKT_SWEEP_EXT['MKT_CFB']


def _names(r):
    return [bytes(r[76 + 38 * j + 3:76 + 38 * j + 26]).split(b'\0')[0] for j in range(16)]


def _setup(cfb, at=0, stale_cache=False):
    T = T_._Site().start()
    h = T.h
    k = (T.old + 1) % len(T.recs)
    rec = bytearray(h.rd(T.addr[k], 684))
    good = _names(rec)
    j = next(j for j, n in enumerate(good) if n)
    st = bytearray(rec)
    st[76 + 38 * j + 3:76 + 38 * j + 26] = bytes(23)
    h.uc.mem_write(WTMD, bytes(684 * 129))
    h.uc.mem_write(WTMD + 684 * at, bytes(st))
    if stale_cache:
        h.uc.mem_write(T.addr[k], bytes(st))
    h.uc.mem_write(CFB, struct.pack('<H', cfb))
    return T, k, good, j


def test_mktw1_sweep():
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for cfb in (1, 0):
        T, k, good, j = _setup(cfb)
        r = T.h.call(T.S['mkt_h3_sweep'], 0)
        assert r >= 0 and not _names(T.h.rd(WTMD, 684))[j], ('J1: the full sweep must leave W1', r)
        r = T.h.call(T.S['mkt_h3_sweep_w1'], 0)
        w1 = _names(T.h.rd(WTMD, 684))
        cache = _names(T.h.rd(T.addr[k], 684))
        assert r >= 0, B.MKT_ERR.get(r, r)
        if cfb:
            assert r == 1 and w1 == cache and w1[j], ('A2: the W1 copy not rewritten from SmWorld', w1, cache)
        else:
            assert r == 0 and not w1[j], ('CFB 0 must leave the stale W1 copy', w1)
        out.append(f'CFB {cfb}: full sweep W1 untouched; sweep_w1(0) {r} rewritten, W1 slot {j} = {w1[j]!r}')
    return True, '; '.join(out)


def test_mktw1_load():
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    T, k, good, j = _setup(1, stale_cache=True)
    r = T.h.call(T.S['mkt_h3_sweep_w1'], 1)
    w1, cache = _names(T.h.rd(WTMD, 684)), _names(T.h.rd(T.addr[k], 684))
    assert r == 1 and w1[j] and not cache[j], ('W1 only', r, w1[j], cache[j])
    T, k, good, j = _setup(0)
    r = T.h.call(T.S['mkt_h3_sweep_w1'], 1)
    assert r == 0 and not _names(T.h.rd(WTMD, 684))[j], r
    return True, f'sweep_w1: 1 club rewritten (W1 slot {j} = {w1[j]!r}), the cache copy untouched; CFB 0: 0'


def test_mktw1_cap():
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    T, k, good, j = _setup(200, at=128)
    r = T.h.call(T.S['mkt_h3_sweep_w1'], 0)
    assert r == 0 and not _names(T.h.rd(WTMD + 684 * 128, 684))[j], ('record 128 touched', r)
    return True, 'CFB 200: records past 128 untouched'


def _w1_inv_run(defines=()):
    """MC 29/11 J1 invariant: the World 2026-27 career of test_mktsite._Site with 6 W1 records (copies of the human's
    club, the job's new club, two cache CPU clubs, two CPU clubs outside the cache; CFB 6), then: the new career's start,
    a purchase from a W1 club (the game edits that W1 copy), a sale to a W1 club, the job change, a save, a dirty load
    (the W1 records rebuilt from their team files, as w_load_tail), a restart at the season end (on 2 -> season 3,
    fresh). After each step every W1 record (not the human's club) = its SmWorld view: mkt_h3_team on its own bytes,
    slot roles from its shipped record - player for player (nat + name) - at the market's sweep points (start, the job's
    old club, the loads, the restart). After a purchase / sale the market never sweeps (MC 20/11 c): there the W1 copy
    keeps the game's bytes, as a cache copy does (the sale's buyer: the game shows our player, h3's view the overwritten
    one until the club is next swept - the same on the cache copy). Returns [(step, mismatches)]."""
    T = T_._Site(defines=defines)
    h, S = T.h, T.S
    byw = {T.tw(c): c for c in T.word}
    out = [c for c in sorted(T.word) if c not in T.recs and T.word[c][0] != T.word[T.old][0]][:2]
    w1c = [T.recs[0], T.recs[1], T.recs[2], T.recs[3]] + out
    role = [0, 1, 1, 1, 2, 2, 2, 3]

    def rebuild():
        for i, c in enumerate(w1c):
            h.uc.mem_write(WTMD + 684 * i, bytes(T.ship(c)))
        h.uc.mem_write(CFB, struct.pack('<H', len(w1c)))

    def ids(t):
        return [(t[76 + 38 * s], bytes(t[76 + 38 * s + 3:76 + 38 * s + 26]).split(b'\0')[0]) for s in range(16)]

    def inv(step, human, only=None):
        bad = []
        for i in range(len(w1c)) if only is None else only:
            t = bytes(h.rd(WTMD + 684 * i, 684))
            w = t[0] | t[1] << 8
            if w == T.tw(human):
                continue
            sh = T.ship(byw[w])
            h.uc.mem_write(T.tb, t)
            h.uc.mem_write(T.sb, bytes(role[sh[76 + 38 * s + 26] >> 5] if sh[76 + 38 * s + 3] else 0xFF for s in range(16)))
            r = h.call(S['mkt_h3_team'], T.tb, T.sb)
            v = bytes(h.rd(T.tb, 684))
            if r >= 0 and ids(v) != ids(t):
                bad.append((i, [(s, a[1], b[1]) for s, (a, b) in enumerate(zip(ids(t), ids(v))) if a != b][:3]))
        res.append((step, bad))

    res = []
    rebuild()
    T.start()
    inv('start', T.old)
    first = lambda i: next(s for s in range(16) if h.rd(WTMD + 684 * i + 76 + 38 * s + 3, 1)[0])
    a0 = list(T.addr)                                   # (the game's copy it edits = the W1 one: GetTeamPointer finds
    T.addr[2] = WTMD + 684 * 2                          #  a cup club in the TMD buffer first)
    pre = bytes(h.rd(WTMD, 684 * len(w1c)))
    _, rb, _ = T.buy(2, first(2))
    T.addr = a0
    g2 = bytes(h.rd(WTMD + 684 * 2, 684))
    res.append(('buy from a W1 club', [] if rb[3:25] not in g2 and g2 != pre[684 * 2:684 * 3] else ['W1 copy not the game\'s']))
    ct = T.ct()
    s = next(i for i in range(1, 16) if ct[76 + 38 * i + 3])
    y = bytes(ct[76 + 38 * s + 3:76 + 38 * s + 26])
    T.sale(s, 3, at=WTMD + 684 * 3)
    res.append(('sale to a W1 club', [] if y in bytes(h.rd(WTMD + 684 * 3, 684)) else ['our player not in the W1 copy']))
    assert h.call(S['mkt_job_begin'], T.pct, T.reg16('sel')) >= 0          # (the job change, as the game's sites)
    wb = bytearray(T.get(0))
    wb[76:76 + 38 * 16] = T.ct()[76:76 + 38 * 16]
    h.uc.mem_write(T.addr[0], bytes(wb))
    T.set_ct(T.careerteam(T.new))
    h.uc.mem_write(T.A(T.g['sel']), bytes(T.ntw))
    assert h.call(S['mkt_job_end'], T.pct) >= 0
    inv('job change (the old club)', T.new, only=[0])
    car = bytes((i * 97 + 5) & 0xFF for i in range(65000))
    h.dos_files['TMDW.CAR'] = car
    b0 = bytes(h.rd(WTMD, 684 * len(w1c)))
    assert h.call(S['mkt_save_car'], h.put_str(b'TMDW.CAR')) == 0, 'save'
    res.append(('save', [] if bytes(h.rd(WTMD, 684 * len(w1c))) == b0 else ['the save changed a W1 record']))
    rebuild()                                           # (w_load_tail: every W1 record from its team file again)
    it = bytearray(h.rd(S['mkt_item'], 8))
    it[7] = 1                                           # (a dirty save: the full sweep at the load, then the W1 one)
    h.uc.mem_write(S['mkt_item'], bytes(it))
    r = h.call(S['mkt_load_car'], h.put_str(b'TMDW.CAR'), 5, T.pct)
    assert r == 0, ('dirty load', r - (1 << 32) if r >= 1 << 31 else r)
    T.x = h.u32(S['mkt_ctx'])
    inv('dirty load', T.new)
    it = bytearray(h.rd(S['mkt_item'], 8))
    it[5] = 2                                           # (on 2: the market waiting -> the season end restarts it fresh)
    h.uc.mem_write(S['mkt_item'], bytes(it))
    h.call(S['mkt_stop'])
    assert h.call(S['mkt_restart_in'], 5, T.pct, 3) == 0, 'restart'
    T.x = h.u32(S['mkt_ctx'])
    inv('season-end restart', T.new)
    return res


def test_mktw1_invariant():
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    res = _w1_inv_run()
    bad = [(st, b) for st, b in res if b]
    assert not bad, ('J1: a W1 record != its SmWorld view', bad)
    red = _w1_inv_run(('-DMKT_RED_JOBW1',))
    rb = [st for st, b in red if b]
    assert rb and rb[0].startswith('job change'), ('red twin (no job-end W1 rewrite) must FAIL at the job change', red)
    return True, (f'{len(res)} steps PASS ({", ".join(st for st, _ in res)}); red -DMKT_RED_JOBW1: FAILs at the job '
                  f'change {dict(red)[rb[0]][:1]}')
