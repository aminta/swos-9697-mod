"""4.3 Gueye fix R (MC + Regia 29/11, scope v2): DATA\\PREVSLOT.W<world>, the previous release's team slots remapped to
this data's, so a career saved on the previous release's data keeps its change list (careerForeignMarketPlayers:
dw team, db place, db ext, 38-B player) pointing at the right club and the right player after an upgrade.

Why a slot map and not pids: the previous release (4.2, world5tm-h3s7rl3-supc-cap) was built without the tm column,
so its players never had pids; the identity of a previous-release player is a club + name + nationality match in
either form. The exe then needs no PIDMAP read at load (mktload.c mkt_prevslot).

Matching, per previous-release club (team file f, ordinal o; team word = o << 8 | f):
  club: the same (f, o) when the club name is the same; else the one club of file f with that name in this data
        (file 190's pool clubs shifted ordinals 4.2 -> 4.3; a name twice in the file: the one sharing the most
        players, a tie = none); none -> new team word 0xFFFF (every entry dropped);
  slot: the previous slot j's player (23-B name + nat byte) -> the one slot 0..15 of the new club holding him; none
        (he left, or he is in the club's XTRA block now) -> 0xFF (the entry is dropped and logged). A player not
        unique inside the club in either data (file 190's pool clubs repeat theirs in slots 11..15) maps to none, counted
        (MC 29/11). Two previous slots mapping to one new slot is a build error (never a guess).
Only clubs whose word or slots changed are written.

PREVSLOT.W<world> (little endian):
  header 16 B: 'PSLT', u8 fmt 1, u8 world, u16 n, u32 FNV-1a of the body, u32 FNV-1a of the previous data's
               TMW<world>.* files (in file order; the build log names the dir)
  body:        n x { u16 old team word, u16 new team word (0xFFFF: the club is gone), u8 slot[16] (0xFF: gone) },
               sorted by old team word (the exe bisects)

python3 tools/cpumarket/prevslot.py PREV_DATA DATA [OUT]       (mktdata.py writes it into a release DATA)
"""
import glob
import os
import struct
import sys

WORLD = 5
FMT = 1
MAGIC = b'PSLT'
HEADER = 16
ENTRY = 20
NONE8 = 0xFF
NONE16 = 0xFFFF
REC = 684
P0 = 76                                      # the first player in a team record
PL = 38


def fnv(b, h=0x811C9DC5):
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
    return h


def team_files(d, world=WORLD):
    """{file number: bytes} of d's TMW<world>.nnn (case-insensitive)"""
    out = {}
    for f in os.listdir(d):
        u = f.upper()
        if u.startswith(f'TMW{world}.') and u.rsplit('.', 1)[1].isdigit():
            out[int(u.rsplit('.', 1)[1])] = open(os.path.join(d, f), 'rb').read()
    assert out, f'prevslot: no TMW{world}.* in {d}'
    return dict(sorted(out.items()))


def clubs(files):
    """{(file, ordinal): (club name, [(name, nat) x 16])}"""
    out = {}
    for n, b in files.items():
        k = (len(b) - 2) // REC
        assert 2 + k * REC == len(b), f'prevslot: TMW.{n} size {len(b)}'
        for o in range(k):
            r = b[2 + o * REC:2 + (o + 1) * REC]
            pl = [(r[P0 + PL * j + 3:P0 + PL * j + 26].split(b'\0')[0], r[P0 + PL * j]) for j in range(16)]
            out[(n, o)] = (r[5:22].split(b'\0')[0], pl)
    return out


def build(prev_dir, data_dir, world=WORLD):
    """-> (bytes, report dict)"""
    pf, cf = team_files(prev_dir, world), team_files(data_dir, world)
    prev, cur = clubs(pf), clubs(cf)
    byname = {}
    for (f, o), (nm, _) in cur.items():
        byname.setdefault((f, nm), []).append(o)
    ents, rep = [], {'clubs': len(prev), 'written': 0, 'moved': 0, 'gone_clubs': 0, 'slots': 0, 'gone_slots': 0, 'not_unique': 0, 'twice_club': []}
    for (f, o), (nm, pl) in sorted(prev.items(), key=lambda kv: kv[0][1] << 8 | kv[0][0]):
        old = o << 8 | f
        assert f < 256 and o < 256, ('prevslot: team word', f, o)
        if (f, o) in cur and cur[(f, o)][0] == nm:
            no = o
        else:
            c = byname.get((f, nm), [])
            if len(c) > 1:                   # (file 190 carries some names twice: the one sharing the most players,
                ov = sorted(((len(set(pl) & set(cur[(f, x)][1])), x) for x in c), reverse=True)   # a tie = none)
                c = [ov[0][1]] if ov[0][0] > 0 and ov[0][0] > ov[1][0] else []
                rep['twice_club'].append(f'{nm.decode("latin-1")} file {f}: {"ordinal %d" % c[0] if c else "none"}')
            no = c[0] if c else None
        if no is None:
            rep['gone_clubs'] += 1
            ents.append(struct.pack('<HH', old, NONE16) + bytes([NONE8] * 16))
            continue
        npl = cur[(f, no)][1]
        twice = {p for p in npl if p[0] and npl.count(p) > 1} | {p for p in pl if p[0] and pl.count(p) > 1}
        idx = {p: j for j, p in enumerate(npl) if p[0] and p not in twice}
        m = []                               # (MC 29/11: a player not unique inside the club - either data; file 190's
        for j, p in enumerate(pl):           #  pool clubs repeat theirs in slots 11..15 - maps to none, counted)
            q = idx.get(p, NONE8) if p[0] and p not in twice else NONE8
            rep['not_unique'] += bool(p[0]) and p in twice
            assert q == NONE8 or q not in m, f'prevslot: two previous slots of {nm!r} -> new slot {q}'
            m.append(q)
        rep['slots'] += 16
        rep['gone_slots'] += m.count(NONE8)
        if no != o or m != list(range(16)):
            rep['moved'] += no != o
            ents.append(struct.pack('<HH', old, no << 8 | f) + bytes(m))
    body = b''.join(ents)
    rep['written'] = len(ents)
    pfnv = 0x811C9DC5
    for b in pf.values():
        pfnv = fnv(b, pfnv)
    head = MAGIC + struct.pack('<BBHII', FMT, world, len(ents), fnv(body), pfnv)
    assert len(head) == HEADER
    return head + body, rep


def read(b):
    """PREVSLOT bytes -> {old word: (new word, [16 slots])}"""
    assert b[:4] == MAGIC and b[4] == FMT, 'prevslot: not a PREVSLOT'
    n = struct.unpack_from('<H', b, 6)[0]
    assert len(b) == HEADER + ENTRY * n and fnv(b[HEADER:]) == struct.unpack_from('<I', b, 8)[0], 'prevslot: size / FNV'
    return {struct.unpack_from('<H', b, HEADER + ENTRY * i)[0]:
            (struct.unpack_from('<H', b, HEADER + ENTRY * i + 2)[0], list(b[HEADER + ENTRY * i + 4:HEADER + ENTRY * (i + 1)]))
            for i in range(n)}


def remap(lst, table):
    """the exe's rule over a change list [(team, place, ext, player bytes)] -> (new list, dropped list) - the host
    oracle of mktload.c mkt_prevslot (an entry of a club not in the table is kept as it is)"""
    out, drop = [], []
    for e in lst:
        t = table.get(e[0])
        if t is None:
            out.append(e)
            continue
        nw, m = t
        if nw == NONE16 or e[1] >= 16 or m[e[1]] == NONE8:
            drop.append(e)
            continue
        out.append((nw, m[e[1]]) + tuple(e[2:]))
    return out, drop


def main(argv):
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    b, rep = build(argv[0], argv[1])
    out = argv[2] if len(argv) == 3 else os.path.join(argv[1], f'PREVSLOT.W{WORLD}')
    with open(out + '.tmp', 'wb') as f:
        f.write(b)
    os.replace(out + '.tmp', out)
    print(f'prevslot: {out} {len(b)} B: {rep}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
