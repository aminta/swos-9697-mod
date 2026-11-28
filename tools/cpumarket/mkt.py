"""NAME.MKT format 5 (ABI 10/11: + the loans table; format 4 = ABI 9, row 13's open window records; format 3 = ABI 8,
+ the game-origin store; format 2 = ABI 7, item 3b - all still read, each written back in its own format), the CPU market's save (the engine's market/sm_mkt.c is the format's one implementation in C; this is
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

MAGIC, FORMAT, RULES = b'SMK1', 6, 4          # (RULES = the engine's SM_RULES_VERSION; 4: C6, a v3 file is refused;
                                              #  FORMAT 6: ABI 12, the host tail - formats 2 (no game section), 3 (one
                                              #  every-club window record), 4 (open records, no loans), 5 (no host
                                              #  tail) read; format 1 refused)
FORMATS = (2, 3, 4, 5, FORMAT)
HTAIL_MAX = 512                               # SM_MKT_HTAIL: the host tail (HOSTX, after LOAN), a TLV chain the engine
                                              #  only walks ({u8 tag, u16 len, bytes}); a bad / longer one is ignored
WIN_HEAD4, WIN_OPEN_MAX = 72, 64              # format 4+: an open record's head (+ g grp pad cset[32]), SM_WIN_OPEN_MAX
LOAN = struct.Struct('<IHHBBH')               # SmLoan, 12 B (ABI 11): pa (pid | apps << 24) parent borrower kind ca price4
LK_KIND, LK_VOID, LK_ARMED, LOAN_RIGHT = 3, 32, 128, 2
SEASON_MAX, FA_LOAN = 0xFFF0, 0xFFFF          # SM_SEASON_MAX, SmPlayer.fa_since of a player on loan (SM_FA_LOAN)
PLACE_MASK = 0x3FFF                           # SmClub.place's place bits (SM_PLACE_UP / _DOWN above)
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
    (112, 'B', 'mode'), (114, 'H', 'nnew'), (116, 'H', 'ngame'), (118, 'B', 'nwin'), (120, 'I', 'nln'), (124, 'B', 'loans'),
    (126, 'H', 'htail_len')]
#   (+118 nwin: format 4+; +120 nln, +124 loans: format 5+; +126 htail_len: format 6 - 0 in older files)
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


def _sizes(h, clubs, win=None):
    """the 9 section sizes; win: format 4+'s window section (its size comes from the open records' nbuy, read as they
    come - the engine's SM_WIN_SAVE4; None: format 3's one record)"""
    nc, nk = h['nc'], h['nkeys']
    return [4 * HPID, 3 * NCO, 8 * nk, 16 * h['np'], clubs,
            WIN_HEAD + 2 * nc + 4 * nk + 4 * NEED_MAX if win is None else win, SE_HEAD + 4 * nk, LG_HEAD + 10 * nc,
            16 * h['nlog']]


def win_records(h, sec):
    """format 4+: [(72-B head, order bytes)] of the window section's nwin open records; then cap + need. Bad on a size
    that does not add up (the engine's PH_WINH / PH_WINN checks)"""
    out, at = [], 0
    for _ in range(h['nwin']):
        if at + WIN_HEAD4 > len(sec):
            raise Bad('the window records')
        hd = sec[at:at + WIN_HEAD4]
        nbuy = struct.unpack_from('<H', hd, 2)[0]
        out.append((hd, sec[at + WIN_HEAD4:at + WIN_HEAD4 + 2 * nbuy]))
        at += WIN_HEAD4 + 2 * nbuy
    if len(sec) - at != 4 * h['nkeys'] + 4 * NEED_MAX:
        raise Bad('the window section size')
    return out, at


def parse(b, nc=None, nkeys=None, start_year=None):
    """the decoded file; Bad on anything the engine's reader refuses (nc / nkeys / start_year: the loading world's)"""
    if len(b) < 132:
        raise Bad('short')
    h = {k: struct.unpack_from('<' + c, b, o)[0] for o, c, k in HEAD}
    f = h['format']
    top = {2: 117, 3: 117, 4: 118, 5: 124, 6: 127}.get(f, 117)  # (the engine: b[114..top] may be set, the rest of
    if h['magic'] != MAGIC or f not in FORMATS or h['rules'] != RULES or h['mode'] != MODE_FULL or b[113] \
            or b[119] or b[125] \
            or any(b[top + 1:128]) or (f == 2 and h['ngame']) or h['ngame'] > GAME_MAX or h['nwin'] > WIN_OPEN_MAX \
            or h['loans'] > 1:
        raise Bad('header')
    for k, v in (('nc', nc), ('nkeys', nkeys), ('start_year', start_year)):
        if v is not None and h[k] != v:
            raise Bad(f'another world: {k}')
    if h['profile'] > 1 or h['open'] > 3 or h['lg_open'] > 1 or h['ageing'] not in (AGEING_NO, AGEING_SI) \
            or h['np'] > h['next_pid'] or h['human'] > h['nc'] or h['human2'] > h['nc'] or h['nnew'] > h['np'] \
            or (h['nnew'] and h['open'] not in (1, 3)):
        raise Bad('a header field')
    z = list(struct.unpack_from('<9I', b, 76))
    if not 32 * h['nc'] <= z[4] <= (32 + 4 * SQUAD_CAP) * h['nc'] or z != _sizes(h, z[4], z[5] if f >= 4 else None):
        raise Bad('a section size')
    #  113..127 0 - 113, 119 and 125 always)
    if h['size'] != 132 + sum(z) + GAME_REC * h['ngame'] + LOAN.size * h['nln'] + h['htail_len'] \
            or len(b) != h['size']:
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
    at += GAME_REC * h['ngame']
    d['loans'] = [LOAN.unpack_from(b, at + LOAN.size * i) for i in range(h['nln'])]   # (format 5: SmLoan records)
    at += LOAN.size * h['nln']
    d['htail'] = b[at:at + h['htail_len']]       # (format 6: the raw host tail; htail_ok(): what the engine keeps)
    _check(d)
    return d


def htail_ok(t):
    """sm_htail_ok: a whole TLV chain of at most HTAIL_MAX bytes (the engine keeps nothing of a tail that fails)"""
    if len(t) > HTAIL_MAX:
        return False
    o = 0
    while o < len(t):
        if o + 3 > len(t):
            return False
        o += 3 + struct.unpack_from('<H', t, o + 1)[0]
    return o == len(t)


def htail_items(t):
    """{tag: bytes} of a valid tail (the first of a repeated tag; {} for a bad one, as the engine drops it whole)"""
    if not htail_ok(t):
        return {}
    d, o = {}, 0
    while o < len(t):
        n = struct.unpack_from('<H', t, o + 1)[0]
        d.setdefault(t[o], t[o + 3:o + 3 + n])
        o += 3 + n
    return d


def htail_pack(items):
    """the TLV chain of [(tag, bytes)]"""
    return b''.join(struct.pack('<BH', t, len(v)) + bytes(v) for t, v in items)


def _check(d):
    """sm_mkt_end's checks (the role / division counts are rebuilt by the engine, not checked)"""
    h, pl = d['head'], d['players']
    inclub = 0
    if not 1 <= h['season'] <= SEASON_MAX:      # (loans 2b, deviation 1)
        raise Bad('the season')
    onloan = {}
    for k, (pa, parent, borrower, kind, ca, p4) in enumerate(d.get('loans', [])):   # (4.3: the loans - sm_mkt_end's)
        if parent >= h['nc'] or borrower >= h['nc'] or parent == borrower or kind & LK_KIND > LOAN_RIGHT \
                or (kind & LK_VOID and kind & LK_ARMED) or not h['loans']:
            raise Bad(f'loan {k}')
        if not kind & LK_VOID:
            pid = pa & 0xFFFFFF
            if pid in onloan:
                raise Bad(f'loan {k}: a player on two live loans')
            onloan[pid] = borrower
    pidx = {p[0]: p for p in pl}
    for pid, borrower in onloan.items():
        p = pidx.get(pid)
        if not p or p[4] != borrower or p[5] != FA_LOAN:
            raise Bad(f'a loan of pid {pid}: not on loan at the borrower')
    for i, p in enumerate(pl):
        pid, _, _, q, club, fa, role, _ = p
        if (i and pid <= pl[i - 1][0]) or pid >= h['next_pid'] or role >= ROLES or q > Q_MAX16 or not -2 <= club < h['nc']:
            raise Bad(f'player {i}')
        if fa > SEASON_MAX and (fa != FA_LOAN or club < 0) or (fa == FA_LOAN and pid not in onloan):
            raise Bad(f'player {i}: fa_since')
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
        place, nplace = c[7] & PLACE_MASK, c[8]
        if nplace > h['nc'] or (place and place >= nplace):     # (deviation 2: a place of its table)
            raise Bad(f'club {ci} place')
    win, se, lg = d['win'], d['se'], d['lg']
    if h['format'] >= 4:
        return _check_lg_se(h, se, lg, sq, inclub) or _check_win4(h, win)
    if sq != inclub or (h['open'] in (1, 3)) != (win[0] == 1) or (h['open'] == 2) != (se[0] != 0) \
            or h['lg_open'] != (lg[0] == 1) or win[0] > 1 or win[1] > 1 or se[0] > 6 or se[1] > 1 or any(se[6:8]) \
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
        if win[need + 4 * j] >= ROLES or win[need + 4 * j + 1] & 0x7F > 1:   # (SM_NEED_FAILED 0x80: 4.3)
            raise Bad('a need')


def _check_lg_se(h, se, lg, sq, inclub):
    """format 4+: the season end / league heads and the counts (the window's part: _check_win4)"""
    if sq != inclub or (h['open'] == 2) != (se[0] != 0) or h['lg_open'] != (lg[0] == 1) or se[0] > 6 or se[1] > 1 \
            or any(se[6:8]) or struct.unpack_from('<I', se, 8)[0] > h['nc'] + 1 \
            or struct.unpack_from('<H', se, 4)[0] not in range(NCO) and struct.unpack_from('<H', se, 4)[0] != 0xFFFF \
            or lg[0] > 1 or lg[1] > 1 or any(lg[2:4]) or any(lg[6:8]) or not _lg_bits_ok(lg, h):
        raise Bad('the open state')


def _check_win4(h, win):
    """format 4+: the open records (PH_WINH: phase 1, kind / grp <= 1, pads 0, the orders <= nc entries, next <= nbuy,
    the needs), open 1 / 3 iff records, open 3 iff exactly one with a buyer half done (sm_mkt_end)"""
    recs, at = win_records(h, win)
    oo, half, nnmax = 0, 0, 0
    for hd, _ in recs:
        nbuy, nxt, kn, nn = struct.unpack_from('<4H', hd, 2)
        oo += nbuy
        if hd[0] != 1 or hd[1] > 1 or any(hd[10:12]) or hd[34] > 1 or hd[35] or any(hd[68:72]) or oo > h['nc'] \
                or nxt > nbuy or nn > NEED_MAX or kn > nn or (nn and kn == nn):
            raise Bad('a window record')
        if nn:
            half += 1
            if nxt >= nbuy:
                raise Bad('a window record: half-done past its buyers')
        nnmax = max(nnmax, nn)
    op = h['open']
    if (op in (1, 3) and not recs) or (op == 0 and recs) or (op == 3) != (half == 1) or half > 1:
        raise Bad('the window state')
    need = at + 4 * h['nkeys']
    for j in range(nnmax):
        if win[need + 4 * j] >= ROLES or win[need + 4 * j + 1] & 0x7F > 1:
            raise Bad('a need')


def encode(d):
    h = dict(d['head'])
    cb = b''.join(CLUB.pack(*c[:-1]) + struct.pack(f'<{len(c[-1])}I', *c[-1]) for c in d['clubs'])
    secs = [struct.pack('<32I', *d['hpid']), bytes(d['c6_season']) + struct.pack(f'<{NCO}H', *d['c6_year']),
            struct.pack(f'<{2 * h["nkeys"]}i', *d['level_base'], *d['level_youth']),
            b''.join(PLAYER.pack(*p) for p in d['players']), cb, d['win'], d['se'], d['lg'], d['log']]
    h['np'], h['nlog'], h['ngame'] = len(d['players']), len(d['log']) // 16, len(d.get('game', []))
    h.setdefault('format', FORMAT)
    for k in ('nwin', 'nln', 'loans', 'htail_len'):
        h.setdefault(k, 0)
    h['nln'] = len(d.get('loans', []))
    gs = b''.join(struct.pack('<I', pid) + bytes(r) for pid, r in d.get('game', []))
    gs += b''.join(LOAN.pack(*l) for l in d.get('loans', []))
    ht = bytes(d.get('htail', b''))
    assert not ht or h['format'] >= 6, 'a host tail needs format 6'
    h['htail_len'] = len(ht)
    gs += ht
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
