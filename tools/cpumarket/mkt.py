"""NAME.MKT format 3 (ABI 8: + the game-origin store; format 2 = ABI 7, item 3b, still read), the CPU market's save (the engine's market/sm_mkt.c is the format's one implementation in C; this is
its Python reader / writer for the tools and the tests, MC 13/11 Q1). parse(b) checks what the engine's reader
checks (tag, format, rules version, every size against the header's counts, the FNV, the fields' ranges, the clubs'
lists) and returns the decoded file; encode(d) gives the bytes back (encode(parse(b)) == b); hashes(d) = the engine's
sm_hash (players, clubs): the same numbers as sm_run's traces / the oracle's goldens.

    python3 tools/cpumarket/mkt.py FILE.MKT [TRACE.tsv]   # the header + hashes; TRACE (a golden): its season-end line
                                                          # = these (a save of a plain run: sm_run's trace hashes every
                                                          # pid, the retired too - SM_RUN_PLAIN keeps them in pl)
"""
import struct
import sys

MAGIC, FORMAT, RULES = b'SMK1', 3, 4          # (RULES = the engine's SM_RULES_VERSION; 4: C6, a v3 file is refused;
                                              #  FORMAT 3: ABI 8 - format 2 (ABI 7) read, no game section; format 1 refused)
GAME_REC, GAME_MAX = 42, 128                  # the game-origin store's entry (u32 pid + the game's 38-B record), the exe's
F_GAME = 64                                   #  entries (SM_GAME_MAX); SmPlayer.flags SM_F_GAME
MODE_FULL = 0                                 # header +112: the form (SM_MKT_MODE_FULL; MC 14/11, reserved for a later one)
HPID, NCO, SQUAD_CAP, ROLES, Q_MAX16 = 32, 256, 32, 4, 784
WIN_HEAD, NEED_MAX = 32, SQUAD_CAP + 11            # SmWin's packed head (phase kind nbuy next kn nn wno rng), SM_NEED_MAX
AGEING_NO, AGEING_SI = 1, 2                   # header +25 (0 = unset: refused)
SE_HEAD = 76                                  # SmSeasonEnd's packed head (C6: phase native cs grp pad next rng[2] cset)
LG_HEAD = 104                                 # SmLeague's packed head (C6: phase leg pad0 pad next pad2 cset done[2])
HEAD = [  # (offset, struct code, name) in the 128-B header (sm_mkt.c f_head + the fixed fields)
    (0, '4s', 'magic'), (4, 'H', 'format'), (6, 'H', 'rules'), (8, 'I', 'size'), (12, 'I', 'car_fnv'),
    (16, 'I', 'played_fnv'), (20, 'B', 'world'), (21, 'B', 'mk'), (22, 'B', 'profile'), (23, 'B', 'open'),
    (24, 'B', 'lg_open'), (25, 'B', 'ageing'), (26, 'H', 'nkeys'), (28, 'H', 'nc'), (30, 'H', 'human'),
    (32, 'H', 'human2'), (34, 'H', 'start_year'), (36, 'I', 'season'), (40, 'I', 'next_pid'), (44, 'I', 'np'),
    (48, 'I', 'freed'), (52, 'I', 'nlog'), (56, 'Q', 'seed'), (64, 'i', 'q0'), (68, 'i', 'drift'), (72, 'i', 'base_min'),
    (112, 'B', 'mode'), (114, 'H', 'nnew'), (116, 'H', 'ngame')]
SECTIONS = ('hpid', 'c6', 'levels', 'players', 'clubs', 'win', 'se', 'lg', 'log')
PLAYER = struct.Struct('<IHHHhHBB')          # pid nat born q club fa_since role flags
CLUB = struct.Struct('<iihhHHHHHHBBBB4B')    # cash income brand div home lcountry level place nplace nat streak
                                             # arrivals sold_starters n rc[4]


class Bad(ValueError):
    pass


def _lg_bits_ok(lg, h):
    """the league head's country bits (C6): a country's leg 1 only after its leg 0, an open leg has countries (sm_mkt.c's
    PH_LGH checks; the countries < nco check needs the world: the engine's)"""
    cset, d0, d1 = lg[8:40], lg[40:72], lg[72:104]
    return all(not d1[b] & ~d0[b] for b in range(NCO // 8)) and not (lg[0] == 1 and not any(cset))


def fnv1a(b, h=0x811C9DC5):
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
    return h


def _sizes(h, clubs):
    nc, nk = h['nc'], h['nkeys']
    return [4 * HPID, 3 * NCO, 8 * nk, 16 * h['np'], clubs, WIN_HEAD + 2 * nc + 4 * nk + 4 * NEED_MAX, SE_HEAD + 4 * nk, LG_HEAD + 10 * nc, 16 * h['nlog']]


def parse(b, nc=None, nkeys=None, start_year=None):
    """the decoded file; Bad on anything the engine's reader refuses (nc / nkeys / start_year: the loading world's)"""
    if len(b) < 132:
        raise Bad('short')
    h = {k: struct.unpack_from('<' + c, b, o)[0] for o, c, k in HEAD}
    if h['magic'] != MAGIC or h['format'] not in (2, FORMAT) or h['rules'] != RULES or h['mode'] != MODE_FULL or b[113] \
            or any(b[118:128]) or (h['format'] == 2 and h['ngame']) or h['ngame'] > GAME_MAX:
        raise Bad('header')
    for k, v in (('nc', nc), ('nkeys', nkeys), ('start_year', start_year)):
        if v is not None and h[k] != v:
            raise Bad(f'another world: {k}')
    if h['profile'] > 1 or h['open'] > 3 or h['lg_open'] > 1 or h['ageing'] not in (AGEING_NO, AGEING_SI) \
            or h['np'] > h['next_pid'] or h['human'] > h['nc'] or h['human2'] > h['nc'] or h['nnew'] > h['np'] \
            or (h['nnew'] and h['open'] not in (1, 3)):
        raise Bad('a header field')
    z = list(struct.unpack_from('<9I', b, 76))
    if not 32 * h['nc'] <= z[4] <= (32 + 4 * SQUAD_CAP) * h['nc'] or z != _sizes(h, z[4]):
        raise Bad('a section size')
    if h['size'] != 132 + sum(z) + GAME_REC * h['ngame'] or len(b) != h['size']:
        raise Bad('the file size')
    if struct.unpack_from('<I', b, len(b) - 4)[0] != fnv1a(b[:-4]):
        raise Bad('FNV')
    d = {'head': h}
    at = 128
    sec = {}
    for name, n in zip(SECTIONS, z):
        sec[name] = b[at:at + n]
        at += n
    d['hpid'] = list(struct.unpack('<32I', sec['hpid']))
    d['c6_season'] = list(sec['c6'][:NCO])
    d['c6_year'] = list(struct.unpack(f'<{NCO}H', sec['c6'][NCO:]))
    nk = h['nkeys']
    lv = struct.unpack(f'<{2 * nk}i', sec['levels'])
    d['level_base'], d['level_youth'] = list(lv[:nk]), list(lv[nk:])
    d['players'] = [PLAYER.unpack_from(sec['players'], 16 * i) for i in range(h['np'])]
    clubs, o, cb = [], 0, sec['clubs']
    for _ in range(h['nc']):
        if o + 32 > len(cb):
            raise Bad('clubs')
        c = list(CLUB.unpack_from(cb, o))
        n = c[13]
        if n > SQUAD_CAP or o + 32 + 4 * n > len(cb):
            raise Bad('a club')
        c.append(list(struct.unpack_from(f'<{n}I', cb, o + 32)))
        clubs.append(c)
        o += 32 + 4 * n
    if o != len(cb):
        raise Bad('clubs')
    d['clubs'] = clubs
    d['win'], d['se'], d['lg'], d['log'] = sec['win'], sec['se'], sec['lg'], sec['log']
    d['game'] = [(struct.unpack_from('<I', b, at + GAME_REC * i)[0], b[at + GAME_REC * i + 4:at + GAME_REC * (i + 1)])
                 for i in range(h['ngame'])]       # (format 3: [(pid, the game's 38-B record)])
    _check(d)
    return d


def _check(d):
    """sm_mkt_end's checks (the role / division counts are rebuilt by the engine, not checked)"""
    h, pl = d['head'], d['players']
    inclub = 0
    for i, p in enumerate(pl):
        pid, _, _, q, club, _, role, _ = p
        if (i and pid <= pl[i - 1][0]) or pid >= h['next_pid'] or role >= ROLES or q > Q_MAX16 or not -2 <= club < h['nc']:
            raise Bad(f'player {i}')
        inclub += club >= 0
    pids = {p[0]: p for p in pl}
    seen = set()
    for pid, r in d['game']:                    # (the store: a pid once, below next_pid, a name; in the world: flagged)
        p = pids.get(pid)
        if pid in seen or pid >= h['next_pid'] or not r[3] or (p and p[4] != -2 and not p[7] & F_GAME):
            raise Bad('a game entry')
        seen.add(pid)
    if any(p[4] != -2 and p[7] & F_GAME and p[0] not in seen for p in pl):
        raise Bad('a game-origin player without his entry')
    sq = 0
    for ci, c in enumerate(d['clubs']):
        for x in c[-1]:
            if x >= h['np'] or pl[x][4] != ci:
                raise Bad(f'club {ci} list')
        sq += len(c[-1])
    win, se, lg = d['win'], d['se'], d['lg']
    if sq != inclub or (h['open'] in (1, 3)) != (win[0] == 1) or (h['open'] == 2) != (se[0] != 0) \
            or h['lg_open'] != (lg[0] == 1) or win[0] > 1 or win[1] > 1 or se[0] > 5 or se[1] > 1 or any(se[6:8]) \
            or struct.unpack_from('<I', se, 8)[0] > h['nc'] + 1 \
            or struct.unpack_from('<H', se, 4)[0] not in range(NCO) and struct.unpack_from('<H', se, 4)[0] != 0xFFFF \
            or lg[0] > 1 \
            or lg[1] > 1 or any(lg[2:4]) or any(lg[6:8]) or not _lg_bits_ok(lg, h):
        raise Bad('the open state')
    nbuy, nxt, kn, nn = struct.unpack_from('<4H', win, 2)
    if nbuy > h['nc'] or nxt > nbuy or any(win[10:12]) or nn > NEED_MAX or kn > nn or (nn and kn == nn) \
            or (h['open'] == 3) != (nn != 0) or (h['open'] == 3 and nxt >= nbuy):
        raise Bad('the window state')
    need = WIN_HEAD + 2 * h['nc'] + 4 * h['nkeys']
    for j in range(nn):                         # (item 3b: the half-done buyer's needs - role, why NEED / UPGRADE, lo)
        if win[need + 4 * j] >= ROLES or win[need + 4 * j + 1] > 1:
            raise Bad('a need')


def encode(d):
    h = dict(d['head'])
    cb = b''.join(CLUB.pack(*c[:-1]) + struct.pack(f'<{len(c[-1])}I', *c[-1]) for c in d['clubs'])
    secs = [struct.pack('<32I', *d['hpid']), bytes(d['c6_season']) + struct.pack(f'<{NCO}H', *d['c6_year']),
            struct.pack(f'<{2 * h["nkeys"]}i', *d['level_base'], *d['level_youth']),
            b''.join(PLAYER.pack(*p) for p in d['players']), cb, d['win'], d['se'], d['lg'], d['log']]
    h['np'], h['nlog'], h['ngame'] = len(d['players']), len(d['log']) // 16, len(d.get('game', []))
    gs = b''.join(struct.pack('<I', pid) + bytes(r) for pid, r in d.get('game', []))
    h['size'] = 132 + sum(map(len, secs)) + len(gs)
    hd = bytearray(128)
    for o, c, k in HEAD:
        struct.pack_into('<' + c, hd, o, h[k])
    struct.pack_into('<9I', hd, 76, *map(len, secs))
    body = bytes(hd) + b''.join(secs) + gs
    return body + struct.pack('<I', fnv1a(body))


def hashes(d):
    """the engine's sm_hash: (players, clubs)"""
    hp = 0x811C9DC5
    for pid, _, born, q, club, _, _, flags in d['players']:
        hp = fnv1a(struct.pack('<IhHHB', pid, club, q, born, flags & 3), hp)
    hc = 0x811C9DC5
    for c in d['clubs']:
        cash, income, brand, div = c[0], c[1], c[2], c[3]
        hc = fnv1a(struct.pack('<iihBBH', cash, income, brand, c[10], 255 if div < 0 else div & 0xFF, c[6]), hc)
    return hp, hc


def main(argv):
    b = open(argv[0], 'rb').read()
    d = parse(b)
    if encode(d) != b:
        print('mkt: encode(parse(file)) differs', file=sys.stderr)
        return 1
    h = d['head']
    hp, hc = hashes(d)
    print(f"mkt: season {h['season']} np {h['np']} nc {h['nc']} open {h['open']} nlog {h['nlog']}: hashes {hp:08x} {hc:08x}")
    if len(argv) > 1:                           # (a save after season S's end: the trace's "season-end S" line)
        want = [r for r in (x.split('\t') for x in open(argv[1]).read().split('\n'))
                if len(r) == 5 and r[0] == 'season-end' and r[1] == str(h['season'] - 1)]
        if not want or (want[0][3], want[0][4]) != (f'{hp:08x}', f'{hc:08x}'):
            print(f'mkt: the trace\'s season-end {h["season"] - 1} hashes {want[0][3:] if want else None} differ',
                  file=sys.stderr)
            return 1
        print(f'mkt: = the trace\'s season-end {h["season"] - 1} line')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
