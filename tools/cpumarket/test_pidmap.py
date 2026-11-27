"""Tests of tools/cpumarket/pidmap.py (the pid registry and PIDMAP.W5; mercato-pid.md §4).

python3 tools/cpumarket/test_pidmap.py      exit 1 on any FAIL
  CPUM_WORLD: the World 2026-27 data the oracle reads (default world5tm-403c19); PIDMAP_DATA: a build's DATA dir made
  from that data (default c/PIDPROBE43/SWOS/DATA: the release recipe on world5tm-403c19 with the pools' XP files, 4.3 format 3) - test_records SKIPs without it.
"""
import csv
import glob
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pidmap  # noqa: E402

WORLD = os.environ.get('CPUM_WORLD', os.path.expanduser('~/swos-mod/internal/world2526/world5tm-403c19'))
DATA = os.environ.get('PIDMAP_DATA', os.path.expanduser('~/swos-mod/c/PIDPROBE43/SWOS/DATA'))


def sample(tmp):
    """mksample's CC0 world with a tm column (1000000 + its row; every 7th row none: kind 'c')."""
    w = os.path.join(tmp, 'w')
    subprocess.run([sys.executable, os.path.join(HERE, 'mksample.py'), w], check=True, capture_output=True)
    n = 0
    for f in sorted(glob.glob(os.path.join(w, '*', 'players.csv'))):
        rows = list(csv.DictReader(open(f, encoding='utf-8')))
        for r in rows:
            r['tm'] = '' if n % 7 == 3 else str(1000000 + n)
            n += 1
        write_csv(f, rows)
    return w


def write_csv(f, rows):
    with open(f, 'w', encoding='utf-8', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)


def fake_record(loc):
    return bytes([loc & 255, loc >> 8 & 255, loc >> 16]) + bytes(range(35))


def test_pool_shaped():
    """S7 (a league over two team files, Pack.shaped): the off-file pool's locs name the LOWEST level's file, as
    mkseason writes RS5<file>.DAT (world5tm-43ra: Serie D = league_b 144 -> RS5144, not 102). Red: one 'divisions'
    role = the league's file."""
    def rows_of(t, shaped):
        d = os.path.join(t, 'shaped' if shaped else 'flat', 'ita')
        os.makedirs(d)
        fs = {'league': {'file': 102, 'base': 0, 'divisions': [0, 1]}, 'pool': {'file': 253, 'base': 0}}
        if shaped:
            fs = {'league': {'file': 102, 'base': 0, 'divisions': [0]}, 'league_b': {'file': 144, 'base': 2, 'divisions': [1]},
                  'pool': {'file': 253, 'base': 0}}
        json.dump({'files': fs, 'competitions': [{'type': 'league', 'clubs': 'league'}]}, open(os.path.join(d, 'pack.json'), 'w'))
        cl = [{'key': 'a', 'file': 'league'}, {'key': 'b', 'file': 'league_b' if shaped else 'league'}, {'key': 'p', 'file': 'pool'}]
        write_csv(os.path.join(d, 'clubs.csv'), cl)
        write_csv(os.path.join(d, 'players.csv'), [{'club': c['key'], 'name': f'P {c["key"].upper()}', 'born': '2000', 'tm': ''} for c in cl])
        return {x['club']: pidmap.unpack_loc(x['loc'])[0] for x in pidmap.world_rows(os.path.dirname(d))}
    with tempfile.TemporaryDirectory() as t:
        s, f = rows_of(t, True), rows_of(t, False)
    ok = s == {'ita:a': 1, 'ita:b': 43, 'ita:p': 128 + 43} and f == {'ita:a': 1, 'ita:b': 1, 'ita:p': 128 + 1}
    return ok, f'shaped: pool file code {s["ita:p"]} (RS5144), one-file league: {f["ita:p"]} (RS5102)'


def test_v1_oracle_order():
    """registry v1 on the oracle's world: pid i = oracle_i.World's player i (club, name), every pid live, ver 1"""
    import oracle_i
    w = oracle_i.World(1, 'realistic', WORLD)
    rows = pidmap.world_rows(WORLD)
    reg, rep = pidmap.update(None, rows, 5, 0x1234ABCD)
    if len(rows) != len(w.players):
        return False, f'{len(rows)} rows, oracle {len(w.players)} players'
    for p, x, r in zip(w.players, rows, reg['rows']):
        c = w.clubs[p.club]
        if x['name'] != p.name or x['club'].split(':', 1)[1] != c.key or r['pid'] != p.id:
            return False, f'pid {p.id}: registry {x["club"]} {x["name"]}, oracle {c.key} {p.name}'
    return rep['ver'] == 1 and rep['new'] == len(rows), f"{len(rows)} pids = the oracle's order, ver 1"


def test_records():
    """every loc of the World 2026-27 v1 PIDMAP reads its player's own record from a real build's DATA (TMW5 / XTW5 /
    RS5), and every pid has one (MC 13/11): FAILs on builds before the pool's XTRA block (backlog-43 (c))"""
    if not os.path.isdir(DATA):
        return None, f'SKIP: no {DATA}'
    rows = pidmap.world_rows(WORLD)
    reg, _ = pidmap.update(None, rows, 5, 1)
    m = pidmap.read_pidmap(pidmap.pidmap_bytes(reg))
    rd = pidmap.record_reader(DATA, 5)
    ok, bad, none = 0, [], 0
    for pid, x in enumerate(rows):
        if m['loc'][pid] != x['loc']:
            return False, f'pid {pid}: PIDMAP loc {m["loc"][pid]:06x} != {x["loc"]:06x}'
        r = rd(x['loc'])
        f, _, s = pidmap.unpack_loc(x['loc'])
        if r is None:                            # (MC 13/11: 0 after the pool's XTRA block, backlog-43 (c);
            none += 1                            #  the host's generated record is only a fallback)
            if len(bad) < 5:
                bad.append((pid, x['club'], 'no record' + (' (pool, slot %d)' % s if f & 128 else '')))
            continue
        nm = r[3:25].split(b'\0')[0].decode('latin-1')
        if nm == x['name']:
            ok += 1
        else:
            bad.append((pid, x['name'], nm))
    return not bad, f'{ok} records = their players, {none} without a record' + (f'; first: {bad[:5]}' if bad else '')


def test_idempotent():
    """the same data again: the registry and ver unchanged, PIDMAP byte-identical (CLI, twice)"""
    with tempfile.TemporaryDirectory() as t:
        w = sample(t)
        reg, a, b = (os.path.join(t, x) for x in ('reg.tsv', 'a.W5', 'b.W5'))
        run = [sys.executable, os.path.join(HERE, 'pidmap.py')]
        subprocess.run(run + [w, reg, a, '--lineage', '00c0ffee'], check=True, capture_output=True)
        r1 = open(reg, 'rb').read()
        subprocess.run(run + [w, reg, b], check=True, capture_output=True)
        same = open(a, 'rb').read() == open(b, 'rb').read() and open(reg, 'rb').read() == r1
        m = pidmap.read_pidmap(open(b, 'rb').read())
        return same and m['ver'] == 1 and m['lineage'] == 0xC0FFEE, f"ver {m['ver']}, {len(m['loc'])} pids, identical"


def test_update():
    """a synthetic update: moves, a drop, adds, a reorder, an A/B duplicate, a 'c' player changing club -> the old pids
    kept, the moved one followed, none reused, new ones appended, the retired with their last records; then the same
    data again: unchanged"""
    errs = []
    with tempfile.TemporaryDirectory() as t:
        w = sample(t)
        r1 = pidmap.world_rows(w)
        reg1, _ = pidmap.update(None, r1, 5, 7)
        by = {(x['club'], x['name']): i for i, x in enumerate(r1)}
        files = sorted(glob.glob(os.path.join(w, '*', 'players.csv')))
        a = list(csv.DictReader(open(files[0], encoding='utf-8')))
        b = list(csv.DictReader(open(files[1], encoding='utf-8')))
        ca = os.path.basename(os.path.dirname(files[0]))
        cb = os.path.basename(os.path.dirname(files[1]))
        t_mv = next(r for r in a if r['tm'])                   # a 't' player: country A -> country B's first club
        c_mv = next(r for r in a if not r['tm'])               # a 'c' player: the same move (a new pid)
        drop = next(r for r in a[20:] if r['tm'] and r is not t_mv)
        dup = next(r for r in a[30:] if r['tm'] and r is not drop)   # A/B: stays, and a copy at country B's 2nd club
        pid_t, pid_c, pid_d, pid_dup = (by[(f'{ca}:{r["club"]}', r['name'])] for r in (t_mv, c_mv, drop, dup))
        b_club1 = b[0]['club']
        b_club2 = next(r['club'] for r in b if r['club'] != b_club1)
        a2 = [r for r in a if r not in (t_mv, c_mv, drop)]
        first = a2[0]['club']
        blk = [r for r in a2 if r['club'] == first]            # reorder the first club's rows
        a2 = blk[::-1] + [r for r in a2 if r['club'] != first]
        b2 = [dict(t_mv, club=b_club1), dict(c_mv, club=b_club1)] + b + [dict(dup, club=b_club2)]
        b2.append(dict(b[0], name='NEW PLAYER', tm='9999999'))
        write_csv(files[0], a2)
        write_csv(files[1], b2)
        r2 = pidmap.world_rows(w)
        reg2, rep = pidmap.update(reg1, r2, 5, None, fake_record)
        rows = reg2['rows']
        n1 = len(r1)
        pid_of = {}
        for x in r2:
            pid_of.setdefault((x['club'], x['name']), []).append(x)
        # the pids this version gives, by replaying the claim on the new registry
        live = {(r['club'], r['name']): r['pid'] for r in rows if r['v_ret'] is None}
        if live.get((f'{cb}:{b_club1}', t_mv['name'])) != pid_t:
            errs.append(f'moved t player: pid {live.get((f"{cb}:{b_club1}", t_mv["name"]))}, wanted {pid_t}')
        if rows[pid_c]['v_ret'] != 2 or live.get((f'{cb}:{b_club1}', c_mv['name'])) is None or \
                live[(f'{cb}:{b_club1}', c_mv['name'])] < n1:
            errs.append("moved c player: the old pid retired, a new one")
        if rows[pid_d]['v_ret'] != 2 or bytes.fromhex(rows[pid_d]['rec']) != fake_record(reg1['rows'][pid_d]['loc']):
            errs.append('dropped: retired with its last record')
        if rows[pid_dup]['v_ret'] is not None or rows[pid_dup]['club'] != f'{ca}:{dup["club"]}' or \
                not live.get((f'{cb}:{b_club2}', dup['name']), -1) >= n1:
            errs.append('A/B duplicate: the old pid stays at its club, the copy gets a new pid')
        for x in r2[:len(blk)]:                                 # the reordered club: same pids, new slots
            p = live[(x['club'], x['name'])]
            if p >= n1 or rows[p]['loc'] != x['loc']:
                errs.append(f'reordered {x["name"]}: pid {p}, loc {rows[p]["loc"]:06x} vs {x["loc"]:06x}')
                break
        if rep['new'] != 3 or rep['retired'] != 2 or rep['moved'] != 1 or reg2['ver'] != 2 or reg2['lineage'] != 7:
            errs.append(f'report {rep}')
        if sorted(r['pid'] for r in rows) != list(range(len(rows))) or len(rows) != n1 + 3:
            errs.append('pids not 0..n-1 / reused')
        m = pidmap.read_pidmap(pidmap.pidmap_bytes(reg2))
        if m['loc'][pid_d] != pidmap.NONE or set(m['retired']) != {pid_c, pid_d} or \
                m['retired'][pid_d] != fake_record(reg1['rows'][pid_d]['loc']):
            errs.append('PIDMAP: retired loc / section')
        reg3, rep3 = pidmap.update(reg2, pidmap.world_rows(w), 5, None, None)
        if rep3['changed'] or pidmap.pidmap_bytes(reg3) != pidmap.pidmap_bytes(reg2):
            errs.append('same data again changed it')
        # a later drop of the moved player: retired, never reused by the next new one
        b3 = [r for r in b2 if not (r['club'] == b_club1 and r['name'] == t_mv['name'])]
        b3.append(dict(b[0], name='NEWER PLAYER', tm='8888888'))
        write_csv(files[1], b3)
        reg4, rep4 = pidmap.update(reg3, pidmap.world_rows(w), 5, None, fake_record)
        if reg4['rows'][pid_t]['v_ret'] != 3 or len(reg4['rows']) != n1 + 4 or reg4['rows'][-1]['name'] != 'NEWER PLAYER':
            errs.append(f'v3: {rep4}')
    return not errs, '; '.join(errs) or ('v2: 1 moved (same pid), a c-move = retire + new, 1 dropped (record kept), '
                                         'A/B copy = new pid, reorder = same pids; v3 retire + append, none reused')


def test_no_tm_column():
    """a world without the tm column (27/11: world5tm-43ra / -43fx / s1rank-int3 against the v1 registry) is refused by
    name, not as "pid 0 retires ... --prev-data"; the same world with the column passes unchanged"""
    with tempfile.TemporaryDirectory() as t:
        w = sample(t)
        reg, _ = pidmap.update(None, pidmap.world_rows(w), 5, 7)
        for f in glob.glob(os.path.join(w, '*', 'players.csv')):
            rows = list(csv.DictReader(open(f, encoding='utf-8')))
            write_csv(f, [{k: v for k, v in r.items() if k != 'tm'} for r in rows])
        try:
            pidmap.update(reg, pidmap.world_rows(w), 5, None, None)
        except AssertionError as e:
            if 'no tm column' not in str(e):
                return False, f'refused, but not by name: {e}'
        else:
            return False, 'a world without the tm column accepted'
        w2 = sample(os.path.join(t, 'again'))
        _, rep = pidmap.update(reg, pidmap.world_rows(w2), 5, None, None)
        if rep['changed']:
            return False, f'the same world with the column changed it: {rep}'
    return True, 'no tm column: refused by name; with the column: unchanged'


def test_loc():
    """loc pack / unpack round trip and its limits (43-age, MC 23/11: ordinal <= 255 - bits 13-15 stay 0, bit 15 is
    PIDMAP's BORN_MISSING flag); the retired-record section's layout"""
    for f, o, s in ((0, 0, 0), (117, 255, 29), (128 + 61, 161, 17)):
        if pidmap.unpack_loc(pidmap.pack_loc(f, o, s)) != (f, o, s) or pidmap.pack_loc(f, o, s) & 0xE000:
            return False, f'{(f, o, s)}'
    for bad in ((0, 256, 0), (0, 2047, 0), (0, 0, 30), (256, 0, 0)):
        try:
            pidmap.pack_loc(*bad)
            return False, f'{bad} accepted'
        except AssertionError:
            pass
    return pidmap.file_code(253 - 152, pool=True) == 128, 'round trip, ordinal <= 255, slot < 30'


def test_loc_noborn():
    """BORN_MISSING in PIDMAP (43-age, MC 23/11): a row with no birth year gets loc bit 15 in PIDMAP.W<world> only (the
    registry's loc stays bare); read_pidmap / pidmap_loc take it off ('noborn' = those pids); a real 1999 player has
    no flag. Red twin: a raw reader of a flagged loc fails (unpack_loc refuses bits 13-15). Guard: no other raw PIDMAP
    loc reader in tools/ (Python + C): the C reads (mkth3.c) are followed by mkt_loc_take."""
    import re
    import subprocess
    rows = [{'pid': 0, 'kind': 't', 'key': '1', 'club': 'A', 'loc': pidmap.pack_loc(3, 7, 2), 'born': '', 'name': 'X',
             'v_first': 1, 'v_ret': None, 'rec': ''},
            {'pid': 1, 'kind': 't', 'key': '2', 'club': 'A', 'loc': pidmap.pack_loc(3, 7, 3), 'born': '1999',
             'name': 'Y', 'v_first': 1, 'v_ret': None, 'rec': ''}]
    reg = {'world': 5, 'lineage': 1, 'ver': 1, 'rows': rows}
    pm = pidmap.pidmap_bytes(reg)
    m = pidmap.read_pidmap(pm)
    raw0 = int.from_bytes(pm[pidmap.HEADER:pidmap.HEADER + 3], 'little')
    if raw0 != rows[0]['loc'] | pidmap.LOC_NOBORN or m['loc'] != [r['loc'] for r in rows] or m['noborn'] != {0}:
        return False, f'flag: raw {raw0:06x}, read {m["loc"]}, noborn {m["noborn"]}'
    if [pidmap.pidmap_loc(pm, p) for p in (0, 1, 2)] != [rows[0]['loc'], rows[1]['loc'], pidmap.NONE]:
        return False, 'pidmap_loc'
    try:
        pidmap.unpack_loc(raw0)
        return False, 'red twin: a raw flagged loc was unpacked'
    except AssertionError:
        pass
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    g = subprocess.run(['git', '-C', tools, 'grep', '-n', '-E', r'(32|HEADER) \+ (3|LOC|SM_PIDMAP_LOC) \*', '--', '*.py',
                        '*.c', '*.h'],
                       capture_output=True, text=True).stdout.splitlines()
    ok = {'cpumarket/pidmap.py', 'mktload.c'}           # (pidmap_loc / read_pidmap; mktload.c: the size check)
    bad = [x for x in g if x.split(':')[0] not in ok and x.split(':')[0] != 'mkth3.c']
    c = open(os.path.join(tools, 'mkth3.c')).read()
    nread = len(re.findall(r'\(MktCut\)\{ (?:32 \+ 3|SM_PIDMAP_HEADER \+ SM_PIDMAP_LOC) \*', c))
    ntake = len(re.findall(r'mkt_loc_take\(', c)) - 1
    if bad or nread != 2 or ntake != nread:
        return False, f'raw PIDMAP loc readers: {bad}; mkth3.c reads {nread}, mkt_loc_take calls {ntake}'
    return True, (f'bit 15 on the no-born row only, taken off at the read; red: raw unpack refused; guard: {len(g)} '
                  f'raw-offset lines all in pidmap.py / mkth3.c ({nread} reads, {ntake} mkt_loc_take) / mktload.c')


def test_registry_roundtrip():
    """write_registry / read_registry keep every field (a retired row with its record too)"""
    with tempfile.TemporaryDirectory() as t:
        w = sample(t)
        reg, _ = pidmap.update(None, pidmap.world_rows(w), 5, 0xDEADBEEF)
        reg['rows'][3].update(v_ret=1, rec=fake_record(1).hex())
        p = os.path.join(t, 'r.tsv')
        pidmap.write_registry(p, reg)
        back = pidmap.read_registry(p)
        return back == reg, f"{len(reg['rows'])} rows"


REG = os.path.join(HERE, '..', '..', 'data', 'pidreg', 'W5.tsv')
IDENT = ('pid', 'kind', 'key', 'v_first')               # (a pid's identity: never changed after the v1 cut)


def append_only(cut, cur):
    """the PIDMAP v1 cut's rule (MC 24/11, the cut Fri 27/11): after the cut the registry is APPEND-ONLY - no row removed,
    renumbered or re-keyed (a pid is never reused); with the cut's own ver every row is the cut's byte for byte and none
    is added; a later ver (pidmap.update: a new data version) may append rows and update a row's mutable columns
    (club, loc, born, name, v_ret, rec) but never bring a retired pid back. Returns the violations."""
    if cur is None:
        return ['the registry is gone']
    bad = []
    if (cur['world'], cur['lineage']) != (cut['world'], cut['lineage']):
        bad.append(f"world / lineage {cur['world']} {cur['lineage']:08x} (the cut's {cut['world']} {cut['lineage']:08x})")
    if cur['ver'] < cut['ver']:
        bad.append(f"ver {cur['ver']} below the cut's {cut['ver']}")
    if len(cur['rows']) < len(cut['rows']):
        bad.append(f"{len(cut['rows']) - len(cur['rows'])} rows removed")
    if cur['ver'] == cut['ver'] and len(cur['rows']) != len(cut['rows']):
        bad.append('rows added without a new ver')
    for a, b in zip(cut['rows'], cur['rows']):
        if cur['ver'] == cut['ver'] and a != b:
            bad.append(f"pid {a['pid']} changed without a ver bump (ver {cur['ver']})")
        elif any(a[k] != b[k] for k in IDENT):
            bad.append(f"pid {a['pid']}: its identity changed ({', '.join(k for k in IDENT if a[k] != b[k])})")
        elif a['v_ret'] is not None and b['v_ret'] != a['v_ret']:
            bad.append(f"pid {a['pid']}: retired in v{a['v_ret']}, now {b['v_ret']}")
    return bad


def test_registry_append_only():
    """data/pidreg/W5.tsv after the v1 cut (the commit that added it): append_only holds; red twins on a sample registry
    (a changed key, two pids swapped, a row removed, a row added with the cut's ver, a loc changed with the cut's ver, a
    retired pid back, a mutable change without a ver bump between two later versions) are all caught; every
    consecutive pair of the file's history (cut, later commits, the working copy) holds too; an update (ver + 1: a loc changed, a row appended, a pid retired) passes"""
    import copy
    with tempfile.TemporaryDirectory() as t:
        w = sample(t)
        cut, _ = pidmap.update(None, pidmap.world_rows(w), 5, 0xDEADBEEF)
        cut['rows'][4].update(v_ret=1, rec=fake_record(1).hex())
        def red(edit):
            cur = copy.deepcopy(cut)
            edit(cur)
            return append_only(cut, cur)
        reds = {'a changed key': lambda c: c['rows'][1].update(key=c['rows'][1]['key'] + 'x'),
                'two pids swapped': lambda c: (c['rows'].__setitem__(slice(1, 3), [dict(c['rows'][2], pid=1),
                                                                                    dict(c['rows'][1], pid=2)])),
                'a row removed': lambda c: c['rows'].pop(),
                "a row added with the cut's ver": lambda c: c['rows'].append(dict(c['rows'][0], pid=len(c['rows']))),
                "a loc changed with the cut's ver": lambda c: c['rows'][0].update(loc=c['rows'][0]['loc'] + 1),
                'a retired pid back': lambda c: c.update(ver=c['ver'] + 1) or c['rows'][4].update(v_ret=None),
                'another lineage': lambda c: c.update(lineage=1)}
        missed = [k for k, e in reds.items() if not red(e)]
        def upd(c):
            c['ver'] += 1
            c['rows'][0].update(loc=c['rows'][0]['loc'] + 1, club='X')
            c['rows'][2].update(v_ret=c['ver'], rec=fake_record(2).hex())
            c['rows'].append(dict(c['rows'][0], pid=len(c['rows']), key='new', v_first=c['ver']))
        good = red(upd)
        v2 = copy.deepcopy(cut)                  # (MC 24/11: every mutable change bumps ver - the DB editor keys on
        upd(v2)                                  #  (lineage, pver); checked on every consecutive pair, not only vs the cut)
        v2b = copy.deepcopy(v2)
        v2b['rows'][1].update(name=v2b['rows'][1]['name'] + 'X')
        if not append_only(v2, v2b):
            missed.append('a mutable change without a ver bump (v2 -> v2)')
        if missed or good:
            return False, f'red twins missed {missed}; the update refused: {good}'
    if not os.path.exists(REG):
        return None, f'SKIP: not cut yet (data/pidreg/W5.tsv; the cut Fri 27/11 12:00) - the {len(reds) + 1} red twins + the update twin ok'
    root = os.path.join(HERE, '..', '..')
    h = subprocess.run(['git', '-C', root, 'log', '--diff-filter=A', '--format=%H', '--', 'data/pidreg/W5.tsv'],
                       capture_output=True, text=True).stdout.split()
    if not h:
        return False, 'data/pidreg/W5.tsv is not committed (the cut is the commit that adds it)'
    hist = subprocess.run(['git', '-C', root, 'log', '--reverse', '--format=%H', f'{h[-1]}^!', 'HEAD', '--', 'data/pidreg/W5.tsv'],
                          capture_output=True, text=True).stdout.split()
    hist = [h[-1]] + [x for x in hist if x != h[-1]]
    regs = []
    with tempfile.TemporaryDirectory() as t:
        for i, c in enumerate(hist):             # (the cut, every later commit of the file, then the working copy:
            p = os.path.join(t, f'{i}.tsv')      #  each consecutive pair - a change with the same ver FAILs)
            open(p, 'wb').write(subprocess.run(['git', '-C', root, 'show', f'{c}:data/pidreg/W5.tsv'],
                                               capture_output=True, check=True).stdout)
            regs.append((c[:8], pidmap.read_registry(p)))
    regs.append(('work', pidmap.read_registry(REG)))
    cut = regs[0][1]
    bad = append_only(cut, regs[-1][1])
    for (na, a), (nb, b) in zip(regs, regs[1:]):
        bad += [f'{na}->{nb}: {x}' for x in append_only(a, b)]
    return not bad, f"cut {h[-1][:8]} ({len(cut['rows'])} pids, ver {cut['ver']}), {len(regs) - 1} later states: " + ('; '.join(bad[:5]) or 'append-only')


def main():
    fails = 0
    for name, fn in [(k, v) for k, v in sorted(globals().items()) if k.startswith('test_')]:
        t0 = time.time()
        ok, msg = fn()
        tag = 'SKIP' if ok is None else 'PASS' if ok else 'FAIL'
        fails += ok is False
        print(f'{tag} {name} ({time.time() - t0:.0f}s) {msg}')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
