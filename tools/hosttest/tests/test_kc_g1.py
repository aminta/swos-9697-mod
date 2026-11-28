"""KC50 G1 host model (kcg1.py, k0.md §11-§12, MC 23/11) on synthetic .CARs (fixed part + cache + EN block).
- round trip: neutral (a 4.3 save) -> no colour byte > 10 anywhere; restore (data + 'KC') == the live bytes;
- a hand-set colour (saved != family(data)) is kept; the career club's hand-set new codes come back from 'KC';
- a 4.2 World save (no 'KC'): cached clubs take the data colours, the hand-set club keeps its own;
- 1996-97 (no data code > 10): restore leaves the save byte-identical;
- the W1 block (big world): its 80-record area is not touched;
- 'KC' corrupt (size, code past the catalogue): step 2 skipped + one event, step 1 done;
- after a plain-path save, step 1 is skipped when nothing outside the career club changed: the same bytes.
Red twins: a restore that ignores family (data always wins) loses the hand-set colour; neutral that skips the cache
leaves a code > 10 in the save."""
import os, random, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import kcg1 as g

NCAT = 50
FAM = list(range(11)) + [random.Random(7).randrange(11) for _ in range(11, 64)]
FAM[11] = 4                                      # pink -> red


def car(world_codes, ct_codes, n=12, w1=True, kc=True, seed=1):
    """A synthetic .CAR: n cached clubs (file 1, ordinals 0..n-1) with world_codes(ord) kits; careerTeam = ordinal 3."""
    r = random.Random(seed)
    b = bytearray(r.randrange(256) for _ in range(g.FIXED))
    struct.pack_into('<H', b, g.NUMSEL_AT, n)
    if w1:
        struct.pack_into('<H', b, g.TMD_AT, g.WMARK)
    else:
        for k in range(g.TMD_N):
            o = g.TMD_AT + k * g.TEAM
            b[o], b[o + 1] = 2, k
            for i in g.COLOUR:
                b[o + i] = r.randrange(11)
        struct.pack_into('<H', b, g.TMD_AT, 0x0202)
    recs = bytearray()
    for k in range(n):
        rec = bytearray(r.randrange(256) for _ in range(g.TEAM))
        rec[0], rec[1] = 1, k
        for i, c in zip(g.COLOUR, world_codes(k)):
            rec[i] = c
        recs += rec
    b += recs
    o = g.CT_AT
    b[o], b[o + 1] = 1, 3
    for i, c in zip(g.COLOUR, ct_codes):
        b[o + i] = c
    for i, c in zip(g.COLOUR, ct_codes):                 # the career club's cached copy = careerTeam
        b[g.FIXED + 3 * g.TEAM + i] = c
    items = struct.pack('<HH', g.item_id('TR'), 1) + b'\x00'
    if kc:
        items += struct.pack('<HH', g.item_id('SWC1'), 32) + g.swc1_kc(g.kc_of(b))   # ('KC': SWC1's section)
    b += b'C7' + bytes(40) + struct.pack('<HH', g.EN_MARK, len(items)) + items
    return b


def colours(b):
    return [bytes(b[o + i] for i in g.COLOUR) for o in g.records(b)]


def test_kc_g1():
    bad = []
    data_codes = lambda k: [12 + (k * 3 + j) % 38 for j in range(8)]      # World 2026-27: new codes everywhere
    datab = {(1, k): bytes([0] + data_codes(k)[:4] + [0] + data_codes(k)[4:]) for k in range(12)}
    data = lambda f, o: datab.get((f, o))
    hand = [9, 9, 2, 40, 1, 1, 1, 41]                                    # the career club, set by hand (new codes too)
    live = car(data_codes, hand)
    live[g.FIXED + 5 * g.TEAM + 27] = 2                                  # club 5's shirt set to black (hand)
    # 1. a 4.3 save: neutral on a copy, the live bytes untouched
    w = bytearray(live)
    n, other = g.neutral(w, FAM)
    if any(c > 10 for cs in colours(w) for c in cs):
        bad.append('neutral left a code > 10')
    if colours(live) == colours(w) or n == 0 or other == 0:
        bad.append(f'neutral changed nothing ({n}, {other})')
    it = g.find_kc(w)
    kc = bytes(w[it[0]:it[0] + it[1]]) if it else None
    r = bytearray(w)
    ev = g.restore(r, FAM, data, kc, NCAT)
    if colours(r) != colours(live) or ev:
        bad.append(f'round trip: {sum(a != b for a, b in zip(colours(r), colours(live)))} records differ, {ev}')
    if r[g.FIXED + 5 * g.TEAM + 27] != 2:
        bad.append('hand-set black lost')
    # red twin: data always wins -> the hand-set colour is lost
    r2 = bytearray(w)
    for o in g.records(r2):
        d = data(*g.key(r2, o))
        if d:
            for i in g.COLOUR:
                r2[o + i] = d[i - 26]
    if r2[g.FIXED + 5 * g.TEAM + 27] == 2:
        bad.append('red twin (data always wins) kept the hand-set colour')
    # red twin: neutral skipping the cache
    w3 = bytearray(live)
    for i in g.COLOUR:
        w3[g.CT_AT + i] = FAM[w3[g.CT_AT + i]]
    if not any(c > 10 for cs in colours(w3) for c in cs):
        bad.append('red twin (cache skipped) found no code > 10')
    # 2. a 4.2 World save: no 'KC', families everywhere, club 5 black by hand
    old = bytearray(w)
    old42 = car(lambda k: [FAM[c] for c in data_codes(k)], [FAM[c] for c in hand], kc=False)
    old42[g.FIXED + 5 * g.TEAM + 27] = 2
    if g.find_kc(old42) is not None:
        bad.append('4.2 fixture has KC')
    g.restore(old42, FAM, data, None, NCAT)
    c5 = old42[g.FIXED + 5 * g.TEAM + 27]
    want = [bytes(data_codes(k)) for k in range(12)]
    got = colours(old42)[1:]
    clubs_ok = all(got[k] == want[k] for k in range(12) if k not in (3, 5))
    if not clubs_ok or c5 != 2:
        bad.append(f'4.2 save: other clubs on data {clubs_ok}, club 5 hand {c5}')
    # 3. 1996-97: no data code > 10 -> byte-identical
    d96 = {(1, k): bytes([0] + [k % 11] * 4 + [0] + [(k + 1) % 11] * 4) for k in range(12)}
    s96 = car(lambda k: [k % 11] * 4 + [(k + 1) % 11] * 4, [k % 11 for k in range(8)], w1=False, kc=False)
    before = bytes(s96)
    g.restore(s96, FAM, lambda f, o: d96.get((f, o)), None, NCAT)
    if bytes(s96) != before:
        bad.append('1996-97 save changed by restore')
    # W1: the 80-record area is not a record list
    if g.TMD_AT in g.records(w):
        bad.append('W1 area treated as records')
    # 4. corrupt 'KC'
    for kcb, why in ((kc[:5], 'size'), (g.pack_kc([60] * 8), 'code')):
        r4 = bytearray(w)
        ev = g.restore(r4, FAM, data, kcb, NCAT)
        if len(ev) != 1 or 'KC corrupt' not in ev[0] or colours(r4)[0] == colours(live)[0]:
            bad.append(f'corrupt KC ({why}): {ev}')
    # 5. plain path: only the career club neutralised -> restore step 2 only == live
    p = car(lambda k: [k % 11] * 8, hand, w1=False)
    pl = bytes(p)
    n, other = g.neutral(p, FAM)
    it = g.find_kc(p)
    g.restore(p, FAM, data, bytes(p[it[0]:it[0] + it[1]]), NCAT, step1=other > 0)
    if other or bytes(p) != pl:
        bad.append(f'plain save: other {other}, bytes back {bytes(p) == pl}')
    if bad:
        return False, '; '.join(bad)
    return True, ('round trip (data + KC), hand-set kept, 4.2 World save -> data colours, 1996-97 byte-identical, '
                  'W1 untouched, corrupt KC x2 -> event, plain-path save without step 1; 2 red twins')


REAL = ['davide_int.CAR', 's1mid_inter.CAR', 'guests_mid_squads.CAR', 'runs-motore-x3c20/c20_after_s02.CAR',
        'runs-supc-final2/supc_old_noitem.CAR', 'saves/JUVE2F.CAR']


def test_kc_g1_real_saves():
    """4.2-era harness saves (World 2026-27 W1 + a 1996-97 one): records() parses them (careerTeam + NUMSEL cache, the
    80-record area only without W1), every colour byte <= 10, find_item finds 'TR' where saved, and neutral + restore
    (no data code > 10) leave each save byte-identical."""
    root = os.path.join(os.path.expanduser('~'), 'swos-mod', 'internal', 'swostest')
    got = [f for f in REAL if os.path.exists(os.path.join(root, f))]
    if not got:
        return True, 'SKIP: no harness saves on this machine'
    bad = []
    for f in got:
        b = bytearray(open(os.path.join(root, f), 'rb').read())
        n = struct.unpack_from('<H', b, g.NUMSEL_AT)[0]
        w1 = struct.unpack_from('<H', b, g.TMD_AT)[0] == g.WMARK
        rs = g.records(b)
        if len(rs) != 1 + n + (0 if w1 else g.TMD_N):
            bad.append(f'{f}: {len(rs)} records for numsel {n}')
        if max(b[o + i] for o in rs for i in g.COLOUR) > 10:
            bad.append(f'{f}: a colour code > 10')
        c = bytes(b)
        g.neutral(b, list(range(64)))
        g.restore(b, list(range(64)), lambda x, y: None, None, 64)
        if bytes(b) != c:
            bad.append(f'{f}: changed')
    tr = [f for f in got if g.find_item(bytearray(open(os.path.join(root, f), 'rb').read()), 'TR')]
    if any('c20' in f or 'supc' in f for f in got) and not tr:
        bad.append("'TR' not found in the saves that carry it")
    if bad:
        return False, '; '.join(bad)
    return True, f'{len(got)} saves parsed, all codes <= 10, byte-identical; TR found in {len(tr)}'
