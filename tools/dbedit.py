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
Name rule (section 13): the 22 B go to record +3..+24; record +25 (blond's look bits 0-2, Mercato's age bits 3-7) is written
ONLY when the new name has 22 letters (no NUL in the 22 B): then +25 = 0, as the game's own editor does. The OK diff compares
the name on +3..+24 only. Gaps accepted by MC (dbeditor-design.md): an entry is made only against the PRISTINE record (the
keeper panel's seed never makes one), and nothing here applies the KEEPERS all-or-none data rule to overlay entries."""
import struct

MAGIC = b'DBOV'
FORMAT = 3
HDR = 24                                        # (format 3; formats 1 / 2: HDR12)
HDR12 = 16
ENT = 44
CAP = 2048
NONE_PID = 0xFFFFFFFF
M_NAME, M_SKILLS, M_POS = 1, 2, 4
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
    name = bytes(e.get('name', b''))
    assert len(name) <= NAME_N, ('name over 22 B', name)
    sk = bytes(e.get('skills', bytes(SK_N)))
    assert len(sk) == SK_N
    pos = e.get('pos', 0)
    assert (1 <= pos <= 7) if e['mask'] & M_POS else pos == 0, ('position', e['mask'], pos)
    return struct.pack('<4BII B22sB4sBB2s', e['world'], e['file'], e['ordinal'], e['slot'], e.get('pid', NONE_PID),
                       e['guard'], e['mask'], name.ljust(NAME_N, b'\0'), 0, sk, e.get('price', 0), pos, bytes(2))


def pack(entries, lineage=0, pver=0):
    """entries (dicts: world file ordinal slot pid guard mask name skills price) -> the format 3 file (lineage / pver:
    the PIDMAP.W5 the pids came from, 0 / 0 = none). Sorted here; a duplicate key or more than CAP entries is a caller
    error (the OK diff refuses past the cap: 'DATABASE FULL')."""
    es = sorted(entries, key=key)
    assert len({key(e) for e in es}) == len(es), 'duplicate entry'
    assert len(es) <= CAP, f'{len(es)} entries > cap {CAP}'
    body = b''.join(_ent(e) for e in es)
    return MAGIC + struct.pack('<HHIIIHH', FORMAT, len(es), HDR + len(body), fnv(body), lineage, pver, 0) + body


def lineage(data):
    """(lineage, pver) of a file read() accepts: the format 3 header's; formats 1 / 2: (0, 0)"""
    data = bytes(data)
    return struct.unpack_from('<IH', data, 16) if struct.unpack_from('<H', data, 4)[0] == FORMAT else (0, 0)


def read(data):
    """the reader: (OK, entries) or (code, []) - the same checks, in the same order, as the exe's C reader"""
    data = bytes(data)
    if len(data) < HDR12:
        return E_SHORT, []
    if data[:4] != MAGIC:
        return E_MAGIC, []
    fmt, n, flen, h = struct.unpack_from('<HHII', data, 4)
    if fmt not in (1, 2, FORMAT):                   # (MC 24/11: formats 1 / 2 read as before - 1 has no position)
        return E_FORMAT, []
    hdr = HDR if fmt == FORMAT else HDR12
    if len(data) < hdr:
        return E_SHORT, []
    if fmt == FORMAT and data[22:24] != bytes(2):   # (format 3's u16 pad)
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
        w, f, o, s, pid, g, m, name, p0, sk, price, pos, p1 = struct.unpack_from('<4BII B22sB4sBB2s', data, hdr + i * ENT)
        k = (w, f, o, s)
        if prev is not None and k <= prev:
            return E_ORDER, []
        if w > 1:
            return E_WORLD, []
        if s >= NPL:
            return E_SLOT, []
        if not m or m > (3 if fmt == 1 else 7) or p0 or p1 != bytes(2) or (not 1 <= pos <= 7 if m & M_POS else pos != 0):
            return E_MASK, []
        out.append(dict(world=w, file=f, ordinal=o, slot=s, pid=pid, guard=g, mask=m, name=name, skills=sk, price=price,
                        pos=pos))
        prev = k
    return OK, out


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
            t[p:p + PL] = pl
    return bytes(t), miss


def diff(pristine, edited, world, file, ordinal, pids=None):
    """the OK diff of one team (two 684-B records: the pristine read and the page): per slot, an entry with the absolute
    new values when the name (+3..+24), skills / price (+28..+32) or the position (+26 bits 5..7; never for a keeper row
    of the pristine record, never to 0) differ from the PRISTINE record; equal = no entry (an edit put back by hand, or a
    keeper panel opened and closed on its seed). The look / age byte never makes one."""
    out = []
    for s in range(NPL):
        a = pristine[PL0 + s * PL:PL0 + (s + 1) * PL]
        b = edited[PL0 + s * PL:PL0 + (s + 1) * PL]
        m = (M_NAME if a[NAME0:NAME0 + NAME_N] != b[NAME0:NAME0 + NAME_N] else 0) | \
            (M_SKILLS if a[SK0:PRICE + 1] != b[SK0:PRICE + 1] else 0) | \
            (M_POS if a[POS] >> 5 and b[POS] >> 5 and a[POS] >> 5 != b[POS] >> 5 else 0)
        if not m:
            continue
        out.append(dict(world=world, file=file, ordinal=ordinal, slot=s, pid=(pids or {}).get(s, NONE_PID), guard=guard(a),
                        mask=m, name=bytes(b[NAME0:NAME0 + NAME_N]) if m & M_NAME else bytes(NAME_N),
                        skills=bytes(b[SK0:SK0 + SK_N]) if m & M_SKILLS else bytes(SK_N),
                        price=b[PRICE] if m & M_SKILLS else 0, pos=b[POS] >> 5 if m & M_POS else 0))
    return out


def merge(entries, team_entries, world, file, ordinal):
    """the overlay after one team's OK: that team's old entries replaced by its new diff (none = all removed: RESET TEAM)"""
    keep = [e for e in entries if (e['world'], e['file'], e['ordinal']) != (world, file, ordinal)]
    return sorted(keep + list(team_entries), key=key)
