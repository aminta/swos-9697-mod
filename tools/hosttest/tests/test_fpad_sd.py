"""4.2.1 world_fport_sd (Davide 23/11; backlog-43): fpad's slot-4 window rows are keyed as h_windows reads them at run
time - the career club's TEAM FILE and D6CDC, its division counted inside its own league file (mkseason div_key, S7).
Host-only on the rc world data (Italy: Serie A..C in league 102 = divisions 0..4, Serie D in league_b 144 = pack
divisions 5..13, D6CDC 0..8 there):
  (1) for every pack division d, h_windows' lookup at (div_key(d)) on the packed FP_DIV / FP_SET bytes gives exactly
      fport's windows of d (exact(): sorted, no duplicates);
  (2) a Serie D club (file 144, D6CDC 0) gets Serie D girone A's windows, not Serie A's;
  (3) red twin: the 4.2 keying (country, PACK division) read with (country, D6CDC) gives a Serie D girone A club Serie
      A's windows (the latent product defect): caught."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
MAIN = os.path.dirname(TOOLS)
DATA = os.environ.get('HT_FPAD_SD_WORLD') or os.path.join(MAIN, 'internal', 'world2526', 'world5tm-h3s7rl3-supc-cap')
EXE = os.path.join(MAIN, 'orig', 'ITALIAN.EXE')


def _lookup(fdiv, fset, key, d):
    """h_windows' loop over the packed bytes: [(B, E)] of row (key, d), E FFh = NONE"""
    import fport
    for i in range(0, len(fdiv), 4):
        k, dd, off = struct.unpack_from('<BBH', fdiv, i)
        if k == key and dd == d:
            n = fset[off]
            return [(fset[off + 1 + 2 * j], fport.NONE if fset[off + 2 + 2 * j] == 0xFF else fset[off + 2 + 2 * j])
                    for j in range(n)]
    return []


def test_fpad_sd():
    pk_dir = os.path.join(DATA, 'ita')
    if not os.path.isdir(pk_dir) or not os.path.isfile(EXE):
        return True, f'SKIP: {pk_dir} or {EXE} missing'
    import fpad
    import fport
    import mkseason
    pk = mkseason.Pack(pk_dir)
    w = fport.windows(dict(pk.meta, dir=pk.path))
    assert 'unresolved' not in w, w
    fdiv, fset = fpad.pack_windows(fpad.pack_rows(pk, w))
    bad, seen = [], {}
    want = lambda d: [(b, e) for b, e in fpad.exact([(b, e) for b, e, _u, _c in w[d]], 0, d)]
    for d in sorted(w, key=int):
        f, ld = pk.div_key(int(d))
        seen[int(d)] = (f, ld)
        got = _lookup(fdiv, fset, f, ld)
        if got != want(d):
            bad.append(f'division {d} ({f}, {ld}): {got} != {want(d)}')
    lb = pk.files.get('league_b', (None,))[0]
    sd = next((d for d in sorted(w, key=int) if seen[int(d)] == (lb, 0)), None)
    if lb is None or sd is None:
        bad.append(f'no league_b division 0 (files {pk.files})')
    else:
        if _lookup(fdiv, fset, lb, 0) == _lookup(fdiv, fset, pk.files['league'][0], 0):
            bad.append('Serie D girone A reads Serie A\'s windows')
        old = []                                        # (the 4.2 keying: country 0, pack division)
        for d, ws in sorted(w.items(), key=lambda x: int(x[0])):
            old += [(0, int(d), b, e) for b, e, _u, _c in ws]
        odiv, oset = fpad.pack_windows(old)
        red = _lookup(odiv, oset, 0, 0)                 # (a Serie D club: country 0, D6CDC 0)
        if red != want(0) or red == want(sd):
            bad.append(f'red twin not caught: the old keying gives {red}')
    if bad:
        return False, '; '.join(bad)
    return True, (f'{len(w)} divisions: every one\'s windows at (team file, D6CDC) = fport\'s; Serie D girone A (file {lb}, '
                  f'D6CDC 0 = pack division {sd}) gets its own {len(want(sd))} windows; red twin (country, pack division) '
                  f'gives it Serie A\'s {len(want(0))}: caught')


def test_fpad_sd_world():
    """MC 23/11 extra twin, the whole rc world (every career pack, window_table's order): (a) a TWO-file country (the rc
    data has one: Italy, league 102 + league_b 144) - every division of each file reads its own windows at (that file,
    D6CDC) and no league_b key falls on a league division; (b) every ONE-file country is identical to the 4.2 keying:
    the world's FP_SET holds the same window lists (the same bytes per list, the same total; only their order follows the
    sorted keys), and each of its divisions' lookup at (file, D6CDC) = the old lookup at (country index, pack division) -
    the same window bytes; only FP_DIV's key byte changes (country -> file)"""
    if not os.path.isdir(DATA) or not os.path.isfile(EXE):
        return True, f'SKIP: {DATA} or {EXE} missing'
    import fpad
    import fport
    import mkseason
    old, new, packs, bad, ci = [], [], [], [], 0
    for c in sorted(os.listdir(DATA)):
        if not os.path.isfile(os.path.join(DATA, c, 'pack.json')):
            continue
        pk = mkseason.Pack(os.path.join(DATA, c))
        lf = [pk.files[k][0] for k in ('league', 'league_b') if k in pk.files]
        if pk.kind != 'career' or not lf:
            continue
        w = fport.windows(dict(pk.meta, dir=pk.path))
        if 'unresolved' in w:
            continue
        for d, ws in sorted(w.items()):            # (the 4.2 keying, window_table before 010a3be: (country index, pack division))
            old += [(ci, int(d), b, e) for b, e, _u, _c in ws]
        new += fpad.pack_rows(pk, w)
        packs.append((c, ci, pk, w, lf))
        ci += 1
    odiv, oset = fpad.pack_windows(old)
    ndiv, nset = fpad.pack_windows(new)
    sets = lambda div, st: sorted({bytes(st[o:o + 1 + 2 * st[o]]) for o in (struct.unpack_from('<H', div, i + 2)[0] for i in range(0, len(div), 4))})
    if len(oset) != len(nset) or sets(odiv, oset) != sets(ndiv, nset):
        bad.append(f'FP_SET window lists differ ({len(oset)} vs {len(nset)} B)')
    two = one = ndivs = 0
    for c, k, pk, w, lf in packs:
        for d in w:
            f, ld = pk.div_key(int(d))
            got = _lookup(ndiv, nset, f, ld)
            if len(lf) == 1:
                ndivs += 1
                if got != _lookup(odiv, oset, k, int(d)):
                    bad.append(f'{c} division {d}: new {got} != old')
            elif got != [(b, e) for b, e in fpad.exact([(b, e) for b, e, _u, _c in w[d]], 0, d)]:
                bad.append(f'{c} division {d} ({f}, {ld}): {got}')
        if len(lf) == 1:
            one += 1
        else:
            two += 1
            for d in w:                            # (no league_b key = a league division's (file, local) pair)
                f, ld = pk.div_key(int(d))
                if f == lf[1] and any(pk.div_key(int(x)) == (lf[0], ld) and w[x] != w[d] and
                                      _lookup(ndiv, nset, lf[1], ld) == _lookup(ndiv, nset, lf[0], ld) for x in w):
                    bad.append(f'{c}: league_b division {d} reads league division {ld}\'s windows')
    if not two:
        bad.append('no two-file country in the data')
    if bad:
        return False, '; '.join(bad[:8])
    return True, (f'{one} one-file countries ({ndivs} divisions): FP_SET the same window lists ({len(nset)} B), every lookup = the 4.2 '
                  f'keying\'s; {two} two-file ({", ".join(p[0] for p in packs if len(p[4]) > 1)}): every division its own file\'s windows')
