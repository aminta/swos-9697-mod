"""Player identity for the CPU market (4.3; design: internal/handoff/mercato-pid.md, MC 12-13/11): the per-world
append-only pid registry (data/pidreg/W<world>.tsv) and the game's DATA\\PIDMAP.W<world>.

pid: the engine's player id (SmPlayer.pid). Registry v1 gives pids 0..N-1 in the oracle's order (sorted country dirs,
players.csv rows: oracle_i.World), so v1 pids are the engine tests' pids. An update keeps every live pid, appends new
players at the end (same order) and retires the ones that left; a pid is never reused.

Match key per players.csv row (the world build with TM_ID_COL=1: its last column 'tm'). Format rule (MC 13/11):
exactly two kinds; the generated reserves are 't' (their synthetic id is in the tm column), there is no kind 'r'.
  kind 't': the tm column (a Transfermarkt player id, or a generated reserve's synthetic id tm_club*100-k);
  kind 'c': no tm id: country:club:name (a 'c' player who changes club gets a new pid: no source id).
Per data version, rows in the canonical order: (1) (kind, key, club) of a live registry row -> that pid; (2) else
(kind, key) of a live row no row of this version claimed -> that pid (the player moved club; the lowest pid first);
(3) else a new pid = max + 1. Live rows nobody claimed are retired (v_ret = ver); a retired row keeps its last 38-B
record (read from the previous version's DATA dir at its last loc), so PIDMAP's retired section can be written from
the registry alone.

loc = where a shipped player's 38-B record is: file u8 | ordinal u8 | 0 u3 | slot u5 (24 bits); in PIDMAP.W<world> bit
15 (LOC_NOBORN, 43-age MC 23/11) = the player has no birth year (players.csv born empty: rules BORN_MISSING) - the
exe shows him no age. Readers take it off at the read (read_pidmap: 'noborn'; mkth3.c mkt_loc_take); unpack_loc
refuses a flagged loc. The registry's loc never carries it:
  file 0..117 = team file 101..218 (TMW<world>.nnn in a multi-world build, mkseason.ns_stem; else TEAM.nnn);
  128 + (f - 101) = the off-file pool RS<world><f>.DAT of league / states file f;
  ordinal = the club's row among its file's clubs (clubs.csv order; mkseason Pack.where);
  slot = the club's row in players.csv: 0..15 the TEAM record's players (76 + 38 x slot), 16..29 its XTRA block
  (XTW<world>.nnn / XTRA.nnn: BE u16 clubs, u8 extra, then extra x 38 B a club). Pool clubs: XP<world><nnn>.DAT, the same
  format, club k = record k of RS<world><nnn>.DAT (Panchina 26b2ece, 4.3).

PIDMAP.W<world> (little endian):
  header 32 B: 'PIDM', u8 fmt 1, u8 world, u16 0, u32 lineage, u16 ver, u16 0, u32 npid (max pid + 1), u32 nret,
               u32 FNV-1a of the body, u32 0
  loc[npid]:   u24 each, pid-indexed; 0xFFFFFF = no record in this data (retired); | LOC_NOBORN: no birth year
  retired:     nret x (u24 pid + its last 38-B record), pid order

python3 tools/cpumarket/pidmap.py WORLD_DIR REGISTRY.tsv PIDMAP_OUT [--world 5] [--prev-data DIR] [--lineage HEX]
  WORLD_DIR: a world build (country dirs with clubs.csv, players.csv (+ tm), pack.json); REGISTRY.tsv is created
  (v1) or updated in place; --prev-data: the previous release's DATA dir (the retired players' records).
"""
import argparse
import csv
import glob
import json
import os
import struct
import sys



def _fmt_h():
    """PIDMAP's format constants from the vendored engine header tools/swce_market/sm_pidmap_fmt.h: their one home,
    shared by every reader (sm_pidmap.c, mkth3.c, the DB editor's; MC 24/11, the PIDMAP v1 cut)"""
    import re
    h = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'swce_market', 'sm_pidmap_fmt.h')
    return {k: int(v, 0) for k, v in re.findall(r'^#define\s+SM_PIDMAP_(\w+)\s+(0x[0-9A-Fa-f]+|\d+)u\b', open(h).read(), re.M)}


F = _fmt_h()
FMT = F['FMT']
NONE = F['LOC_NONE']
LOC_NOBORN = F['LOC_NOBORN']    # (in PIDMAP only: bits 13-15 of a loc are 0, ordinal <= 255)
MAGIC = F['MAGIC'].to_bytes(4, 'little')
LOC, RET = F['LOC'], F['RET']
PLAYER = 38
TEAM = 684
HEADER = F['HEADER']
assert (MAGIC, PLAYER, RET, HEADER) == (b'PIDM', F['REC'], LOC + F['REC'], 32), F
COLS = ('pid', 'kind', 'key', 'club', 'loc', 'born', 'name', 'v_first', 'v_ret', 'rec')


def fnv1a(b):
    h = 0x811C9DC5
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
    return h


def pack_loc(f, ordinal, slot):
    assert 0 <= f < 256 and 0 <= ordinal <= 255 and 0 <= slot < 30, (f, ordinal, slot)   # (ordinal <= 255: bit 15 free)
    return f << 16 | ordinal << 5 | slot


def unpack_loc(loc):
    assert not loc & 0xE000, f'pidmap: loc {loc:06x} with bits 13-15 set - a raw PIDMAP loc (read it with read_pidmap)'
    return loc >> 16, loc >> 5 & 0xFF, loc & 31


def born_missing(born):
    """players.csv / registry born: no birth year (the oracle's rules.BORN_MISSING)"""
    return not str(born).strip().isdigit()


def file_code(n, pool=False):
    """TEAM.n -> n - 101; the pool of league / states file n -> 128 + n - 101."""
    assert 101 <= n <= 218, n
    return (128 if pool else 0) + n - 101


# ---------------------------------------------------------------------------------------------------- the world
def world_rows(world, clubs_out=None):
    """Every player of a world build in the canonical order, as dicts: country, club, kind, key, loc, born, name.
    clubs_out (a list): gets every club in the canonical order (oracle_i's club index), as (country:key, file code,
    ordinal) - SMW5.DAT's club map (mksmw5.py)."""
    out = []
    dirs = sorted(os.path.dirname(p) for p in glob.glob(os.path.join(world, '*', 'clubs.csv')))
    for ci, d in enumerate(dirs):
        country = os.path.basename(d)
        meta = json.load(open(os.path.join(d, 'pack.json'))) if os.path.exists(os.path.join(d, 'pack.json')) else {}
        files = {k: v['file'] for k, v in (meta.get('files') or {}).items()}
        clubs = list(csv.DictReader(open(os.path.join(d, 'clubs.csv'), encoding='utf-8')))
        synthetic = not files
        if synthetic:                            # (a synthetic test world: one team file per country, no pool file)
            files = {k: 101 + ci for k in {c['file'] for c in clubs}}
        pool_of = None
        if 'pool' in files and not synthetic:                      # mkseason Pack.pool_file: the league's file, or the states' one
            comps = meta.get('competitions') or []
            st = [c for c in comps if c.get('type') == 'state' and (c.get('reserve') or {}).get('off_file')]
            if st:
                sf = {c['file'] for c in clubs if c['file'] not in ('pool',)} - {
                    next(c['clubs'] for c in comps if c.get('type') == 'league')}
                assert len(sf) == 1, (country, sf)
                pool_of = files[sf.pop()]
            else:
                pool_of = files[next(c['clubs'] for c in comps if c.get('type') == 'league')]
                shaped = [v for v in meta['files'].values() if 'divisions' in v]
                if len(shaped) >= 2:             # (Pack.shaped, S7 Italy: the off-file pool swaps on the LOWEST level's file)
                    last = max(x for v in shaped for x in v['divisions'])
                    pool_of = next(v['file'] for v in shaped if last in v['divisions'])
        where, n = {}, {}
        for c in clubs:
            fk = c['file']
            code = file_code(pool_of, pool=True) if fk == 'pool' and not synthetic else file_code(files[fk])
            where[c['key']] = (code, n.get(code, 0))          # (the ordinal counts per team file)
            n[code] = n.get(code, 0) + 1
            if clubs_out is not None:
                clubs_out.append((f'{country}:{c["key"]}',) + where[c['key']])
        slot = {}
        for r in csv.DictReader(open(os.path.join(d, 'players.csv'), encoding='utf-8')):
            k = r['club']
            j = slot.get(k, 0)
            slot[k] = j + 1
            tm = (r.get('tm') or '').strip()
            out.append({'country': country, 'club': f'{country}:{k}',
                        'kind': 't' if tm else 'c', 'key': tm or f'{country}:{k}:{r["name"]}',
                        'loc': pack_loc(where[k][0], where[k][1], j), 'born': r.get('born', ''), 'name': r['name']})
    return out


# ---------------------------------------------------------------------------------------------------- the registry
def read_registry(path):
    if not os.path.exists(path):
        return None
    lines = open(path, encoding='utf-8').read().splitlines()
    head = dict(x.split(' ', 1) for x in lines[0].lstrip('#').split('\t') if ' ' in x)
    assert lines[0].startswith('#pidreg') and lines[1].split('\t') == list(COLS), path
    rows = []
    for ln in lines[2:]:
        v = dict(zip(COLS, ln.split('\t')))
        v['pid'], v['loc'], v['v_first'] = int(v['pid']), int(v['loc'], 16), int(v['v_first'])
        v['v_ret'] = int(v['v_ret']) if v['v_ret'] else None
        rows.append(v)
    assert [r['pid'] for r in rows] == list(range(len(rows))), 'registry rows must be pids 0..n-1'
    return {'world': int(head['world']), 'lineage': int(head['lineage'], 16), 'ver': int(head['ver']), 'rows': rows}


def write_registry(path, reg):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(f"#pidreg\tworld {reg['world']}\tlineage {reg['lineage']:08x}\tver {reg['ver']}\n")
        f.write('\t'.join(COLS) + '\n')
        for r in reg['rows']:
            f.write('\t'.join(str(x) for x in (r['pid'], r['kind'], r['key'], r['club'], f"{r['loc']:06x}", r['born'],
                                               r['name'], r['v_first'], '' if r['v_ret'] is None else r['v_ret'],
                                               r.get('rec') or '')) + '\n')


def update(reg, rows, world, lineage=None, prev_record=None):
    """The registry (None: a new one, v1) for this data version's rows. prev_record(loc) -> the previous version's
    38-B record at loc (needed only when a pid retires). Returns (registry, report)."""
    if reg is None:
        reg = {'world': world, 'lineage': lineage if lineage is not None else struct.unpack('<I', os.urandom(4))[0],
               'ver': 0, 'rows': []}
    assert reg['world'] == world, (reg['world'], world)
    old = [dict(r) for r in reg['rows']]
    ver = reg['ver'] + 1
    live = [r for r in old if r['v_ret'] is None]
    nt = sum(r['kind'] == 't' for r in live)
    assert not nt or any(x['kind'] == 't' for x in rows), \
        f"the world has no tm column (players.csv's last column, the Transfermarkt id): the registry keys {nt} " \
        f"players by it, so every one of them would retire - use the world the registry was cut on, or one built " \
        f"with TM_ID_COL=1 (27/11: world5tm-43 / world5tm-43tw)"
    by_kc = {}
    by_k = {}
    for r in live:
        by_kc.setdefault((r['kind'], r['key'], r['club']), []).append(r['pid'])
        by_k.setdefault((r['kind'], r['key']), []).append(r['pid'])
    claimed, pid_of = set(), [None] * len(rows)
    for i, x in enumerate(rows):                 # (1) the same key at the same club
        for p in by_kc.get((x['kind'], x['key'], x['club']), ()):
            if p not in claimed:
                claimed.add(p)
                pid_of[i] = p
                break
    moved = 0
    for i, x in enumerate(rows):                 # (2) the same key, another club (the lowest unclaimed pid)
        if pid_of[i] is None:
            for p in by_k.get((x['kind'], x['key']), ()):
                if p not in claimed:
                    claimed.add(p)
                    pid_of[i] = p
                    moved += 1
                    break
    new = 0
    for i, x in enumerate(rows):                 # (3) new pids, in the canonical order
        if pid_of[i] is None:
            pid_of[i] = len(old)
            old.append({'pid': len(old), 'kind': x['kind'], 'key': x['key'], 'club': x['club'], 'loc': x['loc'],
                        'born': x['born'], 'name': x['name'], 'v_first': ver, 'v_ret': None, 'rec': ''})
            new += 1
    changed = new > 0
    for i, x in enumerate(rows):
        r = old[pid_of[i]]
        if (r['club'], r['loc'], r['born'], r['name']) != (x['club'], x['loc'], x['born'], x['name']):
            changed = True
            r.update(club=x['club'], loc=x['loc'], born=x['born'], name=x['name'])
    retired = 0
    for r in live:
        if r['pid'] not in claimed:
            assert prev_record is not None, f"pid {r['pid']} retires: the previous data's records are needed (--prev-data)"
            rec = prev_record(r['loc'])
            assert rec is not None and len(rec) == PLAYER, f"pid {r['pid']}: no record at {r['loc']:06x}"
            old[r['pid']].update(v_ret=ver, rec=rec.hex())
            retired += 1
            changed = True
    dup = len(rows) - len({(x['kind'], x['key']) for x in rows})
    rep = {'rows': len(rows), 't': sum(x['kind'] == 't' for x in rows), 'c': sum(x['kind'] == 'c' for x in rows),
           'dup_keys': dup, 'new': new, 'moved': moved, 'retired': retired, 'changed': changed}
    if not changed:
        return reg, dict(rep, ver=reg['ver'])
    out = {'world': world, 'lineage': reg['lineage'], 'ver': ver, 'rows': old}
    return out, dict(rep, ver=ver)


# ---------------------------------------------------------------------------------------------------- PIDMAP
def pidmap_bytes(reg):
    rows = reg['rows']
    npid = len(rows)
    body = bytearray()
    for r in rows:
        body += struct.pack('<I', NONE if r['v_ret'] is not None
                            else r['loc'] | (LOC_NOBORN if born_missing(r['born']) else 0))[:LOC]
    ret = [r for r in rows if r['v_ret'] is not None]
    for r in ret:
        rec = bytes.fromhex(r['rec'])
        assert len(rec) == PLAYER
        body += struct.pack('<I', r['pid'])[:LOC] + rec
    head = MAGIC + struct.pack('<BBHIHHIIII', FMT, reg['world'], 0, reg['lineage'], reg['ver'], 0, npid, len(ret),
                                 fnv1a(body), 0)
    assert len(head) == HEADER
    return head + bytes(body)


def pidmap_loc(pm, pid):
    """one pid's loc from PIDMAP.W<world> bytes, BORN_MISSING taken off (NONE past npid or retired) - the one way to
    read a loc from the raw file (test_mktsite_age's guard greps for any other)"""
    npid = struct.unpack_from('<I', pm, F['O_NPID'])[0]
    v = int.from_bytes(pm[HEADER + LOC * pid:HEADER + LOC * (pid + 1)], 'little') if pid < npid else NONE
    return v if v == NONE else v & ~LOC_NOBORN


def read_pidmap(b):
    assert b[:4] == MAGIC
    fmt, world, _, lineage, ver, _, npid, nret, h, _ = struct.unpack_from('<BBHIHHIIII', b, 4)
    body = b[HEADER:]
    assert fmt == FMT and fnv1a(body) == h and len(body) == LOC * npid + RET * nret
    raw = [int.from_bytes(body[LOC * i:LOC * (i + 1)], 'little') for i in range(npid)]
    noborn = {i for i, x in enumerate(raw) if x != NONE and x & LOC_NOBORN}
    loc = [x if x == NONE else x & ~LOC_NOBORN for x in raw]           # (the flag taken off at the read)
    ret = {}
    for k in range(nret):
        o = LOC * npid + RET * k
        ret[int.from_bytes(body[o:o + LOC], 'little')] = body[o + LOC:o + RET]
    return {'world': world, 'lineage': lineage, 'ver': ver, 'loc': loc, 'noborn': noborn, 'retired': ret}


# ---------------------------------------------------------------------------------------------------- records
def record_reader(data_dir, world):
    """loc -> the 38-B record in a built DATA dir (TEAM.nnn, XTW<world>.nnn / XTRA.nnn, RS<world><nnn>.DAT, XP<world><nnn>.DAT)."""
    cache = {}

    def load(name):
        if name not in cache:
            p = next((os.path.join(data_dir, x) for x in os.listdir(data_dir) if x.upper() == name), None)
            cache[name] = open(p, 'rb').read() if p else None
        return cache[name]

    def rec(loc):
        f, o, s = unpack_loc(loc)
        n = 101 + (f & 127)
        if s < 16:
            b = load(f'RS{world}{n:03d}.DAT') if f & 128 else (load(f'TMW{world}.{n:03d}') or load(f'TEAM.{n:03d}'))
            if b is None or o >= struct.unpack_from('>H', b)[0]:
                return None
            at = 2 + o * TEAM + 76 + s * PLAYER
            return b[at:at + PLAYER]
        if f & 128:                              # (pool clubs: Panchina's XP<world><nnn>.DAT, the XTRA format)
            b = load(f'XP{world}{n:03d}.DAT')
        else:
            b = load(f'XTW{world}.{n:03d}') or load(f'XTRA.{n:03d}')
        if b is None:
            return None
        k, e = struct.unpack_from('>HB', b)
        if o >= k or s - 16 >= e:
            return None
        at = 3 + (o * e + s - 16) * PLAYER
        r = b[at:at + PLAYER]
        return r if r[3] else None

    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('world')
    ap.add_argument('registry')
    ap.add_argument('out')
    ap.add_argument('--world-id', type=int, default=5)
    ap.add_argument('--prev-data', help="the previous release's DATA dir (records of the players who retire)")
    ap.add_argument('--lineage', help='hex (a new registry only; default random)')
    a = ap.parse_args()
    rows = world_rows(a.world)
    reg = read_registry(a.registry)
    prev = record_reader(a.prev_data, a.world_id) if a.prev_data else None
    reg, rep = update(reg, rows, a.world_id, int(a.lineage, 16) if a.lineage else None, prev)
    if rep['changed']:
        write_registry(a.registry, reg)
    b = pidmap_bytes(reg)
    open(a.out, 'wb').write(b)
    print(f"{a.out}: ver {reg['ver']}, lineage {reg['lineage']:08x}, {len(reg['rows'])} pids, {len(b)} B; "
          + ', '.join(f'{k} {v}' for k, v in rep.items()))


if __name__ == '__main__':
    sys.exit(main())
