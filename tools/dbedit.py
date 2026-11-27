"""4.3 in-game DATABASE editor: the overlay file DBEDIT.EDT (and a career's .DBE sidecar), the Python twin of the exe side
(Difficoltà; format = internal/handoff/dbedit-screen-43.md section 5 with MC's 23/11 rulings section 11 + section 13).
Used by the host tests (tools/hosttest/tests/test_dbedit.py), the harness checks and the patcher test.

    pack(entries, lineage=0, pver=0) -> bytes          (sorted + unique entries -> a whole format 3 file)
    read(data)                       -> (rc, entries)  (every refusal -> (code, []): never a partial overlay)
    apply(team, world, entries)      -> (team', miss)  (one team file's bytes; entries of other worlds / files skipped)
    diff(pristine, edited, world, f, o, pids=None) -> entries   (the OK diff of one team, slot by slot)
    guard(player)                    -> u32            (FNV-1a over the ORIGINAL nationality +0 and name +3..+24)

File (little-endian): header 24 B = 'DBOV', u16 format 3, u16 n, u32 file length, u32 FNV-1a of the entries, u32 lineage,
u16 pver (PIDMAP.W5's header the pids came from; 0 0 = none), u16 0 (else E_FORMAT) - format 3, Shaved 24/11 with
Difficoltà's ok, internal/handoff/dbsc-format3.md. Formats 1 and 2 (16-B header: 'DBOV', u16 format, u16 n, u32 file
length, u32 FNV) are still read exactly as before (1: mask 1..3, MC 24/11); any other format: E_FORMAT. Written as 3;
entry 44 B = world, file, ordinal, slot, u32 pid (0xFFFFFFFF none), u32 guard, mask (bit 0 name, bit 1 skills + price,
bit 2 position; 1..7), name 22 B (record +3..+24), pad 0, skills 4 B (+28..+31), price (+32), +41 the position 1..7
(TD TS D AD AS C A = record +26 bits 5..7) with bit 2, else 0, pad 2 x 0 (Shaved 25/11, DBSC step 4, section 15).
Position apply: a keeper slot (current +26 >> 5 == 0) never takes one (a miss; the entry's name / skills still apply). Entries sorted by (world, file, ordinal,
slot), unique. Cap 2048 (MC 24/11, was 384).
Format 4 (4.3 DB-page redesign, MC 24/11 rulings; written as 4, formats 1 / 3 still read): the format 3 header and entry,
plus - player entries (slot 0..15): mask 1..31, bit 3 the look: +42 = face (record +26 bits 3-4) | look (record +25 bits
0-2) << 2 (else 0); bit 4 the shirt number: +43 = 0..99 (record +2) (else 0). Team entries, sorted after the same team's
players: slot 0xFD the coach (mask 1: +13..+35 = record +36..+58, 23 B, the last NUL), slot 0xFE the team (mask bit 0
the name: +13..+29 = record +5..+21, 17 B, 1..16 characters then NULs; bit 1 the PIN flag: +30 = 0 / 1 -> record +23 bit
7, benchnum PIN_BIT); +4..+6 the club id (reserved, 0 = none, ignored in 4.3), +7 = 0, guard = FNV-1a over the ORIGINAL
record +5..+21 (the team name as shipped), every other byte 0. Team texts: font characters (complist.FONT) and '_' only,
NUL-padded. A format 1 / 3 file with mask bits 3 / 4 or a slot 0xFD / 0xFE: refused (E_MASK / E_SLOT).
Name rule (section 13): the 22 B go to record +3..+24; record +25 (blond's look bits 0-2, Mercato's age bits 3-7) is written
ONLY when the new name has 22 letters (no NUL in the 22 B): then +25 = 0, as the game's own editor does. The OK diff compares
the name on +3..+24 only. Gaps accepted by MC (dbeditor-design.md): an entry is made only against the PRISTINE record (the
keeper panel's seed never makes one), and nothing here applies the KEEPERS all-or-none data rule to overlay entries."""
import struct

MAGIC = b'DBOV'
FORMAT = 4
FMT3 = 3
HDR = 24                                        # (format 3; formats 1 / 2: HDR12)
HDR12 = 16
ENT = 44
CAP = 2048
NONE_PID = 0xFFFFFFFF
M_NAME, M_SKILLS, M_POS, M_LOOK, M_NUM = 1, 2, 4, 8, 16
S_COACH, S_TEAM = 0xFD, 0xFE                    # format 4 team entries (slot)
T_NAME0, T_NAME_N, T_PIN, PIN_BIT = 5, 17, 23, 0x80   # team record +5..+21 name, +23 bit 7 PIN (benchnum)
T_COACH0, T_COACH_N = 36, 23                    # team record +36..+58 coach
NUM, FACE = 2, 26                               # player +2 shirt number, +26 bits 3-4 face
TEXT_OK = set(b" '()-./0123456789:,?+ABCDEFGHIJKLMNOPQRSTUVWXYZ_")   # complist.FONT + '_' (the joiner)
POS = 26                                        # player +26: bits 5..7 the position (0 = keeper)

TEAM_HDR = 2                                    # team file: u16 count (big-endian), then 684-B team records
TEAM = 684
PL0, PL = 76, 38                                # players: 16 x 38 B from record +76
NPL = 16
NAME0, NAME_N, LOOK = 3, 22, 25                 # player +3..+24 name (22 B), +25 look / age
SK0, SK_N, PRICE = 28, 4, 32                    # player +28..+31 skills (7 nibbles + 1), +32 price

# reader codes (dbo_rc): 0 = ok; each refusal its own code (the exe side uses the same numbers)
OK, E_SHORT, E_MAGIC, E_FORMAT, E_FLEN, E_COUNT, E_HASH, E_ORDER, E_WORLD, E_SLOT, E_MASK, E_CAP = range(12)
CODES = {OK: 'ok', E_SHORT: 'short', E_MAGIC: 'magic', E_FORMAT: 'format', E_FLEN: 'file length', E_COUNT: 'count',
         E_HASH: 'hash', E_ORDER: 'order / duplicate', E_WORLD: 'world', E_SLOT: 'slot', E_MASK: 'mask / pad', E_CAP: 'cap'}


def fnv(b, h=0x811C9DC5):
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
    return h


def guard(player):
    """FNV-1a over the original nationality byte (+0) and the 22-B name (+3..+24)"""
    return fnv(bytes(player[0:1]) + bytes(player[NAME0:NAME0 + NAME_N]))


def key(e):
    return (e['world'], e['file'], e['ordinal'], e['slot'])


def _ent(e):
    if e['slot'] in (S_COACH, S_TEAM):
        n = T_COACH_N if e['slot'] == S_COACH else T_NAME_N
        txt = bytes(e.get('name', b''))
        assert len(txt) < n, ('team text too long', txt)
        b = bytearray(ENT)
        struct.pack_into('<4BII B', b, 0, e['world'], e['file'], e['ordinal'], e['slot'], e.get('cid', 0) & 0xFFFFFF,
                         e['guard'], e['mask'])
        b[13:13 + n] = txt.ljust(n, b'\0')
        if e['slot'] == S_TEAM:
            b[30] = 1 if e.get('pin') else 0
        return bytes(b)
    name = bytes(e.get('name', b''))
    assert len(name) <= NAME_N, ('name over 22 B', name)
    sk = bytes(e.get('skills', bytes(SK_N)))
    assert len(sk) == SK_N
    pos = e.get('pos', 0)
    assert (1 <= pos <= 7) if e['mask'] & M_POS else pos == 0, ('position', e['mask'], pos)
    look = e.get('look', 0) if e['mask'] & M_LOOK else 0
    num = e.get('num', 0) if e['mask'] & M_NUM else 0
    assert 0 <= look <= 31 and 0 <= num <= 99, ('look / number', look, num)
    return struct.pack('<4BII B22sB4sBBBB', e['world'], e['file'], e['ordinal'], e['slot'], e.get('pid', NONE_PID),
                       e['guard'], e['mask'], name.ljust(NAME_N, b'\0'), 0, sk, e.get('price', 0), pos, look, num)


def pack(entries, lineage=0, pver=0):
    """entries (dicts: world file ordinal slot pid guard mask name skills price pos look num; team entries: slot S_COACH /
    S_TEAM, name = the text, pin, cid) -> the format 4 file (lineage / pver:
    the PIDMAP.W5 the pids came from, 0 / 0 = none). Sorted here; a duplicate key or more than CAP entries is a caller
    error (the OK diff refuses past the cap: 'DATABASE FULL')."""
    es = sorted(entries, key=key)
    assert len({key(e) for e in es}) == len(es), 'duplicate entry'
    assert len(es) <= CAP, f'{len(es)} entries > cap {CAP}'
    body = b''.join(_ent(e) for e in es)
    return MAGIC + struct.pack('<HHIIIHH', FORMAT, len(es), HDR + len(body), fnv(body), lineage, pver, 0) + body


def lineage(data):
    """(lineage, pver) of a file read() accepts: the format 3 / 4 header's; formats 1 / 2: (0, 0)"""
    data = bytes(data)
    return struct.unpack_from('<IH', data, 16) if struct.unpack_from('<H', data, 4)[0] >= FMT3 else (0, 0)


def read(data):
    """the reader: (OK, entries) or (code, []) - the same checks, in the same order, as the exe's C reader"""
    data = bytes(data)
    if len(data) < HDR12:
        return E_SHORT, []
    if data[:4] != MAGIC:
        return E_MAGIC, []
    fmt, n, flen, h = struct.unpack_from('<HHII', data, 4)
    if fmt not in (1, 2, FMT3, FORMAT):             # (MC 24/11: formats 1 / 2 read as before - 1 has no position)
        return E_FORMAT, []
    hdr = HDR if fmt >= FMT3 else HDR12
    if len(data) < hdr:
        return E_SHORT, []
    if fmt >= FMT3 and data[22:24] != bytes(2):     # (format 3 / 4's u16 pad)
        return E_FORMAT, []
    if flen != len(data):
        return E_FLEN, []
    if n > CAP:
        return E_CAP, []
    if hdr + n * ENT != len(data):
        return E_COUNT, []
    if fnv(data[hdr:]) != h:
        return E_HASH, []
    out, prev = [], None
    for i in range(n):
        raw = data[hdr + i * ENT:hdr + (i + 1) * ENT]
        w, f, o, s, pid, g, m, name, p0, sk, price, pos, look, num = struct.unpack('<4BII B22sB4sBBBB', raw)
        k = (w, f, o, s)
        if prev is not None and k <= prev:
            return E_ORDER, []
        if w > 1:
            return E_WORLD, []
        if s >= NPL and not (fmt == FORMAT and s in (S_COACH, S_TEAM)):
            return E_SLOT, []
        if s >= NPL:                                # (format 4 team entries)
            if not _team_ok(raw):
                return E_MASK, []
            n_ = T_COACH_N if s == S_COACH else T_NAME_N
            out.append(dict(world=w, file=f, ordinal=o, slot=s, cid=raw[4] | raw[5] << 8 | raw[6] << 16, guard=g, mask=m,
                            name=raw[13:13 + n_].rstrip(b'\0'), pin=raw[30] if s == S_TEAM else 0))
            prev = k
            continue
        top = 3 if fmt == 1 else 7 if fmt <= FMT3 else 31
        if not m or m > top or p0 or (not 1 <= pos <= 7 if m & M_POS else pos != 0) or \
                (look > 31 if m & M_LOOK else look != 0) or (num > 99 if m & M_NUM else num != 0):
            return E_MASK, []
        out.append(dict(world=w, file=f, ordinal=o, slot=s, pid=pid, guard=g, mask=m, name=name, skills=sk, price=price,
                        pos=pos, look=look, num=num))
        prev = k
    return OK, out


def _text_ok(t, need):
    """a team text: font characters then NULs only (none after the first NUL), the last byte NUL; need = at least one"""
    n = t.find(b'\0')
    return n >= need and not any(t[n:]) and all(c in TEXT_OK for c in t[:n])


def _team_ok(r):
    """a format 4 team entry's checks (raw 44 B): mask, the texts, the reserved / pad bytes"""
    if r[7]:
        return False
    if r[3] == S_COACH:
        return r[12] == M_NAME and _text_ok(r[13:13 + T_COACH_N], 0) and not any(r[13 + T_COACH_N:])
    m = r[12]
    if not m or m > 3 or r[30] > 1 or any(r[31:]) or (r[30] and not m & 2):
        return False
    return _text_ok(r[13:13 + T_NAME_N], 1) if m & M_NAME else not any(r[13:13 + T_NAME_N])


def team_guard(rec):
    """FNV-1a over the ORIGINAL team name (record +5..+21): format 4 team entries"""
    return fnv(bytes(rec[T_NAME0:T_NAME0 + T_NAME_N]))


def write_name(player, name):
    """section 13: 22 B to +3..+24; +25 = 0 only for a 22-letter name (no NUL in the 22 B), else untouched"""
    nm = bytes(name).ljust(NAME_N, b'\0')[:NAME_N]
    player[NAME0:NAME0 + NAME_N] = nm
    if b'\0' not in nm:
        player[LOOK] = 0


def apply(team, world, entries):
    """apply the overlay to one team file's bytes (the read of TEAM.nnn / TMW5.nnn, world 0 / 1): each record whose
    (file +0, ordinal +1) matches an entry of that world; guard == the slot's current player -> name (bit 0) and
    skills + price (bit 1) written, position (bit 2) unless the slot is a keeper (+26 >> 5 == 0: not applied, one miss);
    a guard mismatch -> skipped and counted. Returns (bytes, miss)."""
    t = bytearray(team)
    n = struct.unpack_from('>H', t, 0)[0]           # (the team count: big-endian, as the game reads it)
    by = {}
    for e in entries:
        if e['world'] == world:
            by.setdefault((e['file'], e['ordinal']), []).append(e)
    miss = 0
    for r in range(n):
        o = TEAM_HDR + r * TEAM
        if o + TEAM > len(t):
            break
        for e in by.get((t[o], t[o + 1]), ()):
            if e['slot'] >= NPL:                    # (format 4: the coach / the team; sorted after the players)
                if team_guard(t[o:o + TEAM]) != e['guard']:
                    miss += 1
                    continue
                if e['slot'] == S_COACH:
                    t[o + T_COACH0:o + T_COACH0 + T_COACH_N] = bytes(e['name']).ljust(T_COACH_N, b'\0')
                else:
                    if e['mask'] & M_NAME:
                        t[o + T_NAME0:o + T_NAME0 + T_NAME_N] = bytes(e['name']).ljust(T_NAME_N, b'\0')
                    if e['mask'] & M_SKILLS:
                        t[o + T_PIN] = (t[o + T_PIN] & ~PIN_BIT & 0xFF) | (PIN_BIT if e['pin'] else 0)
                continue
            p = o + PL0 + e['slot'] * PL
            pl = t[p:p + PL]
            if guard(pl) != e['guard']:
                miss += 1
                continue
            if e['mask'] & M_NAME:
                write_name(pl, e['name'])
            if e['mask'] & M_SKILLS:
                pl[SK0:SK0 + SK_N] = e['skills']
                pl[PRICE] = e['price']
            if e['mask'] & M_POS:
                if pl[POS] >> 5 == 0:
                    miss += 1
                else:
                    pl[POS] = (pl[POS] & 0x1F) | e['pos'] << 5
            if e['mask'] & M_LOOK:                  # (after the name: a 22-letter name zeroes +25 first)
                pl[LOOK] = (pl[LOOK] & 0xF8) | e['look'] >> 2
                pl[FACE] = (pl[FACE] & 0xE7) | (e['look'] & 3) << 3
            if e['mask'] & M_NUM:
                pl[NUM] = e['num']
            t[p:p + PL] = pl
    return bytes(t), miss


def diff(pristine, edited, world, file, ordinal, pids=None):
    """the OK diff of one team (two 684-B records: the pristine read and the page): per slot, an entry with the absolute
    new values when the name (+3..+24), skills / price (+28..+32) or the position (+26 bits 5..7; never for a keeper row
    of the pristine record, never to 0) differ from the PRISTINE record; equal = no entry (an edit put back by hand, or a
    keeper panel opened and closed on its seed). Format 4: the look (+25 bits 0-2, +26 bits 3-4: never Mercato's age bits)
    and the shirt number (+2) too; then the coach (+36..+58) and the team (name +5..+21, PIN +23 bit 7) entries; texts up to their first NUL
    (at most 22 / 16 characters: the exe's dbs_okdiff the same)."""
    out = []
    for s in range(NPL):
        a = pristine[PL0 + s * PL:PL0 + (s + 1) * PL]
        b = edited[PL0 + s * PL:PL0 + (s + 1) * PL]
        lk = lambda x: (x[FACE] >> 3 & 3) | (x[LOOK] & 7) << 2
        m = (M_NAME if a[NAME0:NAME0 + NAME_N] != b[NAME0:NAME0 + NAME_N] else 0) | \
            (M_SKILLS if a[SK0:PRICE + 1] != b[SK0:PRICE + 1] else 0) | \
            (M_POS if a[POS] >> 5 and b[POS] >> 5 and a[POS] >> 5 != b[POS] >> 5 else 0) | \
            (M_LOOK if lk(a) != lk(b) else 0) | (M_NUM if a[NUM] != b[NUM] else 0)
        if not m:
            continue
        out.append(dict(world=world, file=file, ordinal=ordinal, slot=s, pid=(pids or {}).get(s, NONE_PID), guard=guard(a),
                        mask=m, name=bytes(b[NAME0:NAME0 + NAME_N]) if m & M_NAME else bytes(NAME_N),
                        skills=bytes(b[SK0:SK0 + SK_N]) if m & M_SKILLS else bytes(SK_N),
                        price=b[PRICE] if m & M_SKILLS else 0, pos=b[POS] >> 5 if m & M_POS else 0,
                        look=lk(b) if m & M_LOOK else 0, num=b[NUM] if m & M_NUM else 0))
    g = team_guard(pristine)                        # (format 4: the coach, then the team - sorted after the players)
    if pristine[T_COACH0:T_COACH0 + T_COACH_N] != edited[T_COACH0:T_COACH0 + T_COACH_N]:
        out.append(dict(world=world, file=file, ordinal=ordinal, slot=S_COACH, cid=0, guard=g, mask=M_NAME,
                        name=bytes(edited[T_COACH0:T_COACH0 + T_COACH_N - 1]).split(b'\0')[0], pin=0))
    tm = (M_NAME if pristine[T_NAME0:T_NAME0 + T_NAME_N] != edited[T_NAME0:T_NAME0 + T_NAME_N] else 0) | \
         (M_SKILLS if (pristine[T_PIN] ^ edited[T_PIN]) & PIN_BIT else 0)
    if tm:
        out.append(dict(world=world, file=file, ordinal=ordinal, slot=S_TEAM, cid=0, guard=g, mask=tm,
                        name=bytes(edited[T_NAME0:T_NAME0 + T_NAME_N - 1]).split(b'\0')[0] if tm & M_NAME else b'',
                        pin=1 if tm & M_SKILLS and edited[T_PIN] & PIN_BIT else 0))
    return out


def merge(entries, team_entries, world, file, ordinal):
    """the overlay after one team's OK: that team's old entries replaced by its new diff (none = all removed: RESET TEAM)"""
    keep = [e for e in entries if (e['world'], e['file'], e['ordinal']) != (world, file, ordinal)]
    return sorted(keep + list(team_entries), key=key)
