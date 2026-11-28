#!/usr/bin/env python3
"""KC50 G1 (k0.md §11 / §12, MC 23/11): the neutral save and its load restore, as a host model on .CAR bytes.

- Colour bytes of a team record: +27 +28 +29 +30 (primary shirt, stripes, shorts, socks) and +32 +33 +34 +35
  (secondary); the type bytes +26 / +31 are never touched.
- Records in a .CAR: careerTeam (fixed part + 0xDB80); the fixed part's 80-record area when it holds records (no
  'W1' block); the NUMSEL cache records after the fixed part.
- Save: 'KC' = the career club's 8 colour codes, 6 bits each, LSB first -> 6 B (always written by a 4.3 save);
  neutral(): every colour byte c -> family[c] (codes <= 10 are their own family).
- Load restore, in this order (the same function after a plain-path save):
  1. data: per record, its source record (file byte +0, ordinal +1) -> a byte = the data byte where saved ==
     family[data byte]; else the saved byte stays (a hand-set colour);
  2. 'KC': every record whose (file, ordinal) is careerTeam's takes the 8 codes. 'KC' corrupt (size != 6 or a code
     past the catalogue) -> step 2 skipped + an event; never a refusal.
"""
import struct

TEAM, FIXED = 684, 95153
CT_AT, NUMSEL_AT = 0xDB80, 0x173AF
TMD_AT, TMD_N = 2, 80
WMARK = 0x3157
EN_MARK = 0x4E45
COLOUR = (27, 28, 29, 30, 32, 33, 34, 35)
KC_SIZE = 6
RESTORE_MIN = 11         # (MC 28/11) the first code whose family differs (pink 11 -> 6, the catalogue's 12.. -> 0..10):
                         # step 1 restores a data byte only from it up; kc50.py passes it to kc50.c as KC_RESTORE_MIN


def needs_restore(code):
    """a team file's kit byte that step 1 must put back (its family is another code)"""
    return code >= RESTORE_MIN


def item_id(name):
    import zlib
    return zlib.crc32(name.encode()) & 0xFFFF


def records(b):
    """Offsets of every 684-B record of a .CAR that holds kit bytes: careerTeam, the 80-record area (not W1), the cache."""
    out = [CT_AT]
    if struct.unpack_from('<H', b, TMD_AT)[0] != WMARK:
        out += [TMD_AT + k * TEAM for k in range(TMD_N)]
    n = struct.unpack_from('<H', b, NUMSEL_AT)[0]
    out += [FIXED + k * TEAM for k in range(n) if FIXED + (k + 1) * TEAM <= len(b)]
    return out


def key(b, o):
    return b[o], b[o + 1]


def pack_kc(codes):
    assert len(codes) == 8 and all(0 <= c < 64 for c in codes)
    v = 0
    for k, c in enumerate(codes):
        v |= c << (6 * k)
    return v.to_bytes(KC_SIZE, 'little')


def unpack_kc(raw):
    v = int.from_bytes(raw, 'little')
    return [(v >> (6 * k)) & 63 for k in range(8)]


def kc_of(b):
    return pack_kc([b[CT_AT + i] for i in COLOUR])


def neutral(b, family):
    """In place on a write buffer. -> (bytes changed, changed outside the career club's records)."""
    ct, n, other = key(b, CT_AT), 0, 0
    for o in records(b):
        for i in COLOUR:
            f = family[b[o + i]]
            if f != b[o + i]:
                b[o + i] = f
                n += 1
                other += key(b, o) != ct
    return n, other


def find_item(b, name):
    """The EN block is the file's tail: 'EN', u16 length, then items (u16 id, u16 size, bytes). -> (offset, size)."""
    want = item_id(name)
    for p in range(len(b) - 4, FIXED - 1, -1):
        if struct.unpack_from('<H', b, p)[0] == EN_MARK and p + 4 + struct.unpack_from('<H', b, p + 2)[0] == len(b):
            q = p + 4
            while q + 4 <= len(b):
                i, sz = struct.unpack_from('<HH', b, q)
                if i == want:
                    return q + 4, sz
                q += 4 + sz
            return None
    return None


SEC_KC = 0x434B          # 'KC' as a section of the engine item SWC1 (MC 28/11; swe.c swc1_find / swc1_add)
SWC1_HDR = 20


def swc1_kc(kc):
    """the SWC1 item's bytes (32 B: header, then section 'KC') holding these 'KC' bytes"""
    s = bytearray(32)
    s[0] = 1
    s[SWC1_HDR:SWC1_HDR + 4 + len(kc)] = struct.pack('<HH', SEC_KC, len(kc)) + kc
    return bytes(s)


def find_kc(b):
    """'KC' in a .CAR: SWC1's section 'KC' -> (offset, size) or None (as kc50.c kc_sec: length 6 only)"""
    it = find_item(b, 'SWC1')
    if not it:
        return None
    o, e = it[0] + SWC1_HDR, it[0] + it[1]
    while o + 4 <= e and struct.unpack_from('<H', b, o)[0]:
        i, n = struct.unpack_from('<HH', b, o)
        if o + 4 + n > e:
            break
        if i == SEC_KC:
            return (o + 4, n) if n == KC_SIZE else None
        o += 4 + n
    return None


def restore(b, family, data, kc, ncat, step1=True):
    """data(file, ordinal) -> the 10 kit bytes +26..+35 of the source record, or None. kc = the 'KC' bytes or None.
    -> events (list of str)."""
    ev = []
    if step1:
        for o in records(b):
            d = data(*key(b, o))
            if d is None:
                continue
            for i in COLOUR:
                db = d[i - 26]
                if needs_restore(db) and b[o + i] == family[db] and b[o + i] != db:
                    b[o + i] = db
    if kc is None:
        return ev
    codes = unpack_kc(kc) if len(kc) == KC_SIZE else None
    if codes is None or max(codes) >= ncat:
        return ev + [f'KC corrupt: size {len(kc)}' + ('' if codes is None else f', code {max(codes)} >= {ncat}')]
    ct = key(b, CT_AT)
    for o in records(b):
        if key(b, o) == ct:
            for i, c in zip(COLOUR, codes):
                b[o + i] = c
    return ev
