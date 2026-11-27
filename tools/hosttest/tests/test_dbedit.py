"""4.3 DATABASE editor, the Python twin tools/dbedit.py (Difficoltà; MC 23/11: dbedit-screen-43.md section 5 + 13, gaps (1)(2)(3)(6)
of dbeditor-design.md). Format: round trip + one red twin per reader refusal (n = 0, never a partial overlay). Apply: on the
original 1996-97 TEAM.008 (ENGLAND, 93 clubs) - the edited slots only, guard mismatch skipped + counted, other world / file
skipped, twice == once. Diff: edit -> entry, edit back -> none, look / age byte never one, keeper seed opened and closed ->
none. Section 13: an edited name keeps the look + age bits of +25; a 22-letter name sets +25 = 0 (red twin). The C reader
(Shaved's exe side) joins test_dbedit_format's C == Py when it lands."""
import os
import struct
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
import dbedit as D  # noqa: E402

TEAM8 = next((p for p in (os.path.join(TOOLS, '..', 'orig', 'DATA', 'TEAM.008'),
                          os.path.expanduser('~/swos-mod/orig/DATA/TEAM.008')) if os.path.exists(p)), None)


def _e(w=0, f=8, o=0, s=2, m=3, **k):
    return dict(world=w, file=f, ordinal=o, slot=s, pid=k.get('pid', D.NONE_PID), guard=k.get('guard', 0x12345678), mask=m,
                name=k.get('name', b'NEW NAME'), skills=k.get('skills', b'\x11\x22\x33\x44'), price=k.get('price', 20), pos=k.get('pos', 0),
                look=k.get('look', 0), num=k.get('num', 0))


def _rehash(b):
    b = bytearray(b)
    struct.pack_into('<I', b, 12, D.fnv(bytes(b[D.HDR:])))
    return bytes(b)


def f3(b):
    """the same bytes as a format 3 file (24-B header, same layout)"""
    return b[:4] + struct.pack('<H', 3) + b[6:]


def _t(f=8, o=0, s=0xFE, m=1, name=b'LEEDS', pin=0, g=0x1234):
    return dict(world=0, file=f, ordinal=o, slot=s, cid=0, guard=g, mask=m if s == 0xFE else 1, name=name, pin=pin)


def _tset(b, at, v):
    """the first entry's bytes at +at replaced (the hash redone)"""
    return _rehash(b[:D.HDR + at] + v + b[D.HDR + at + len(v):])


def test_dbedit_format():
    lkn = D.pack([_e(m=24, look=3, num=7)])
    tm = D.pack([_t(m=3, pin=1)])
    co = D.pack([_t(s=0xFD, name=b'JOE BLOGGS')])
    es = [_e(s=5), _e(s=2, m=1), _e(w=1, f=0x20, o=3, s=15, m=2, pid=77), _e(f=9, o=1, s=0)]
    b = D.pack(es)
    assert len(b) == D.HDR + 4 * D.ENT and len(D.pack([])) == D.HDR
    rc, got = D.read(b)
    assert rc == D.OK and [D.key(x) for x in got] == sorted(D.key(x) for x in es), (rc, got)
    assert D.pack(got) == b, 'pack(read(f)) != f'
    assert D.read(D.pack([])) == (D.OK, [])
    one = D.pack([_e()])
    posn = D.pack([_e(m=7, pos=5)])
    assert D.read(posn)[1][0]['pos'] == 5 and posn[D.HDR + 41] == 5, 'bit 2: the position at +41'
    assert D.read(D.pack([_e(m=4, pos=1)]))[0] == D.OK and D.read(D.pack([_e(m=4, pos=7)]))[0] == D.OK
    def old(b, fmt):                                              # the 16-B header of formats 1 / 2 (no lineage)
        body = b[D.HDR:]
        return b'DBOV' + struct.pack('<HHII', fmt, len(body) // D.ENT, D.HDR12 + len(body), D.fnv(body)) + body
    f1, f2 = old(one, 1), old(posn, 2)                            # formats 1 / 2 (MC 24/11): read as before, the same entries
    assert D.read(f1) == D.read(one) and D.read(f1)[0] == D.OK, 'format 1 not read'
    assert D.read(f2) == D.read(posn) and D.read(f2)[0] == D.OK, 'format 2 not read'
    assert D.pack(D.read(f1)[1]) == one and D.pack(D.read(f1)[1])[4:6] == struct.pack('<H', 4), 'written back as format 4'
    assert D.lineage(f2) == (0, 0) and D.lineage(one) == (0, 0), 'pack defaults: lineage 0 / pver 0'
    lv = D.pack([_e()], lineage=0xDEADBEEF, pver=9)
    assert D.lineage(lv) == (0xDEADBEEF, 9) and D.read(lv) == D.read(one), 'format 3 lineage / pver'
    reds = {
        'short': (one[:15], D.E_SHORT),
        'format 3, 20 B (a 16-B header with format 3)': (one[:20], D.E_SHORT),
        'format 3, u16 pad +22 != 0 (Difficolta 24/11)': (one[:22] + b'\x01\x00' + one[24:], D.E_FORMAT),
        'magic': (b'DBOW' + one[4:], D.E_MAGIC),
        'format 1 with mask 4 (no position in format 1)': (old(D.pack([_e(m=4, pos=1)]), 1), D.E_MASK),
        'format 5': (one[:4] + struct.pack('<H', 5) + one[6:], D.E_FORMAT),
        'format 2 header on a format 3 body': (one[:4] + struct.pack('<H', 2) + one[6:], D.E_COUNT),
        'file length field': (one[:8] + struct.pack('<I', len(one) + 1) + one[12:], D.E_FLEN),
        'cap': (_rehash(one[:6] + struct.pack('<H', D.CAP + 1) + one[8:]), D.E_CAP),
        'count': (_rehash(one[:6] + struct.pack('<H', 2) + one[8:]), D.E_COUNT),
        'hash': (one[:-5] + b'\x01' + one[-4:], D.E_HASH),
        'world': (_rehash(one[:D.HDR] + b'\x02' + one[D.HDR + 1:]), D.E_WORLD),
        'slot': (_rehash(one[:D.HDR + 3] + b'\x10' + one[D.HDR + 4:]), D.E_SLOT),
        'mask 0': (_rehash(one[:D.HDR + 12] + b'\x00' + one[D.HDR + 13:]), D.E_MASK),
        'mask > 31': (_rehash(one[:D.HDR + 12] + b'\x20' + one[D.HDR + 13:]), D.E_MASK),
        'format 3, mask 8 (look: format 4 only)': (f3(D.pack([_e(m=8, look=5)])), D.E_MASK),
        'format 3, mask 16 (number: format 4 only)': (f3(D.pack([_e(m=16, num=9)])), D.E_MASK),
        'format 3, team slot 0xFE': (f3(D.pack([_t()])), D.E_SLOT),
        'format 3, coach slot 0xFD': (f3(D.pack([_t(s=D.S_COACH, name=b'JOE BLOGGS')])), D.E_SLOT),
        'slot 0xFC': (_rehash(one[:D.HDR + 3] + b'\xfc' + one[D.HDR + 4:]), D.E_SLOT),
        'slot 0xFF': (_rehash(one[:D.HDR + 3] + b'\xff' + one[D.HDR + 4:]), D.E_SLOT),
        'bit 3, look 32': (_rehash(lkn[:D.HDR + 42] + b'\x20' + lkn[D.HDR + 43:]), D.E_MASK),
        'bit 4, number 100': (_rehash(lkn[:D.HDR + 43] + b'\x64'), D.E_MASK),
        'team: empty name': (_tset(tm, 13, b'\0' * 17), D.E_MASK),
        'team: lower case': (_tset(tm, 13, b'Leeds'), D.E_MASK),
        'team: char after the NUL': (_tset(tm, 13, b'LEEDS\0X'), D.E_MASK),
        'team: 17 chars (no NUL)': (_tset(tm, 13, b'A' * 17), D.E_MASK),
        'team: mask 4': (_tset(tm, 12, b'\x04'), D.E_MASK),
        'team: pin 2': (_tset(tm, 30, b'\x02'), D.E_MASK),
        'team: pin without bit 1': (_tset(D.pack([_t(m=1)]), 30, b'\x01'), D.E_MASK),
        'team: pad +31': (_tset(tm, 31, b'\x01'), D.E_MASK),
        'team: +7 != 0': (_tset(tm, 7, b'\x01'), D.E_MASK),
        'team: name bytes without bit 0': (_tset(D.pack([_t(m=2, name=b'', pin=1)]), 13, b'X'), D.E_MASK),
        'coach: mask 2': (_tset(co, 12, b'\x02'), D.E_MASK),
        'coach: 23 chars (no NUL)': (_tset(co, 13, b'B' * 23), D.E_MASK),
        'coach: pad +36': (_tset(co, 36, b'\x01'), D.E_MASK),
        'coach: char 0x8E (only DE titles)': (_tset(co, 13, b'M\x8eLLER'), D.E_MASK),
        'position without bit 2': (_rehash(one[:D.HDR + 41] + b'\x03' + one[D.HDR + 42:]), D.E_MASK),
        'bit 2, position 0': (_rehash(posn[:D.HDR + 41] + b'\x00' + posn[D.HDR + 42:]), D.E_MASK),
        'bit 2, position 8': (_rehash(posn[:D.HDR + 41] + b'\x08' + posn[D.HDR + 42:]), D.E_MASK),
        'pad +42': (_rehash(one[:D.HDR + 42] + b'\x01' + one[D.HDR + 43:]), D.E_MASK),
        'pad +35': (_rehash(one[:D.HDR + 35] + b'\x01' + one[D.HDR + 36:]), D.E_MASK),
        'pad +43': (_rehash(one[:D.HDR + 43] + b'\x01'), D.E_MASK),
    }
    # format 4 (MC 24/11): look / number on players; the coach / team entries after the team's players; '_' and an empty coach ok
    f4 = [_e(s=3, m=8, look=0b11110), _e(s=4, m=16, num=99), _e(s=5, m=31, pos=2, look=1, num=0), _t(name=b'LEEDS_UTD', m=3, pin=1),
          _t(s=D.S_COACH, name=b''), _t(f=9, name=b"ST. JOHN'S (A)")]
    rc, got = D.read(D.pack(f4))
    assert rc == D.OK and D.pack(got) == D.pack(f4) and [x['slot'] for x in got[:6]] == [3, 4, 5, 0xFD, 0xFE, 0xFE], (rc, got)
    assert got[4]['pin'] == 1 and got[4]['name'] == b'LEEDS_UTD' and got[3]['name'] == b'' and got[0]['look'] == 30
    two = D.pack([_e(s=2), _e(s=3)])
    swapped = two[:D.HDR] + two[D.HDR + D.ENT:] + two[D.HDR:D.HDR + D.ENT]
    dup = two[:D.HDR] + two[D.HDR:D.HDR + D.ENT] * 2
    reds['order'] = (_rehash(swapped), D.E_ORDER)
    reds['duplicate'] = (_rehash(dup), D.E_ORDER)
    for nm, (bad, code) in reds.items():
        assert D.read(bad) == (code, []), (nm, D.read(bad)[0], code)
    try:
        D.pack([_e(), _e()])
        raise AssertionError('pack took a duplicate')
    except AssertionError as x:
        assert 'duplicate' in str(x)
    return True, f'round trip (4 entries, 2 worlds) == file; {len(reds)} red twins, each its own code, n = 0'


def _team():
    d = open(TEAM8, 'rb').read()
    return d, struct.unpack_from('>H', d, 0)[0]


def _pl(d, r, s):
    p = D.TEAM_HDR + r * D.TEAM + D.PL0 + s * D.PL
    return d[p:p + D.PL]


def test_dbedit_apply():
    if not TEAM8:
        return True, 'SKIP: orig/DATA/TEAM.008 not here'
    d, n = _team()
    assert n == 93 and len(d) == 2 + 93 * 684, n
    r = 5                                                    # (the 6th club of the file: its +0 / +1 = file, ordinal)
    f, o = d[2 + r * 684], d[2 + r * 684 + 1]
    a, b = _pl(d, r, 3), _pl(d, r, 7)
    es = [_e(f=f, o=o, s=3, m=3, guard=D.guard(a), name=b'MARIO ROSSI', skills=b'\x77\x77\x77\x70', price=40),
          _e(f=f, o=o, s=7, m=2, guard=D.guard(b), skills=b'\x01\x02\x03\x00', price=5)]
    t, miss = D.apply(d, 0, es)
    assert miss == 0 and len(t) == len(d)
    x, y = _pl(t, r, 3), _pl(t, r, 7)
    assert x[3:25] == b'MARIO ROSSI'.ljust(22, b'\0') and x[28:32] == b'\x77\x77\x77\x70' and x[32] == 40
    assert x[25] == a[25] and x[:3] == a[:3] and x[26:28] == a[26:28] and x[33:] == a[33:]
    assert y[3:25] == b[3:25] and y[28:33] == b'\x01\x02\x03\x00\x05'
    changed = [i for i in range(len(d)) if d[i] != t[i]]
    lo = 2 + r * 684 + 76
    assert all(lo + 3 * 38 <= i < lo + 4 * 38 or lo + 7 * 38 <= i < lo + 8 * 38 for i in changed), 'a byte outside the 2 slots'
    assert D.apply(t, 0, es) == (t, 1), 'applied twice: the renamed slot no longer matches its guard (skipped, 1 miss), the other is a no-op'
    t2, _ = D.apply(d, 0, es[1:])
    assert D.apply(t2, 0, es[1:]) == (t2, 0), 'a skills-only entry applied twice == once'
    # guard mismatch: slots reordered (another player in slot 3) -> skipped, counted, the file byte-identical
    sw = bytearray(d)
    p3, p4 = lo + 3 * 38, lo + 4 * 38
    sw[p3:p3 + 38], sw[p4:p4 + 38] = d[p4:p4 + 38], d[p3:p3 + 38]
    assert D.apply(bytes(sw), 0, es[:1]) == (bytes(sw), 1)
    # another world / another file / another club: untouched, not counted
    assert D.apply(d, 1, es) == (d, 0)
    assert D.apply(d, 0, [dict(es[0], file=f + 1)]) == (d, 0)
    assert D.apply(d, 0, [dict(es[0], ordinal=0xEE)]) == (d, 0)
    # bit 2 (format 2): an outfield slot takes the position (+26 bits 5..7, bits 0..4 kept); a keeper slot (+26 >> 5 == 0) does
    # not (one miss) while the same entry's name still applies
    k0, p7 = _pl(d, r, 0), _pl(d, r, 7)
    assert k0[26] >> 5 == 0 and p7[26] >> 5, (k0[26], p7[26])
    np_ = 1 if p7[26] >> 5 != 1 else 2
    t3, m3 = D.apply(d, 0, [_e(f=f, o=o, s=7, m=4, guard=D.guard(p7), pos=np_)])
    assert m3 == 0 and _pl(t3, r, 7)[26] == (p7[26] & 0x1F) | np_ << 5 and _pl(t3, r, 7)[:26] == p7[:26]
    t4, m4 = D.apply(d, 0, [_e(f=f, o=o, s=0, m=5, guard=D.guard(k0), name=b'KEEPER', pos=3)])
    assert m4 == 1 and _pl(t4, r, 0)[26] == k0[26] and _pl(t4, r, 0)[3:25] == b'KEEPER'.ljust(22, b'\0'), 'keeper + bit 2'
    return True, (f'TEAM.008 club {r} (file {f}, ordinal {o}): 2 slots written, {len(changed)} bytes changed, none outside; '
                  'look / age kept; slots swapped -> skipped (miss 1), byte-identical; world 1 / other file / club untouched; '
                  'position on an outfield slot, keeper + bit 2 -> unchanged, miss 1, name applied')


def test_dbedit_name_rule():
    """section 13 twins: the look (bits 0-2) + age (bits 3-7) of +25 survive a name edit; a 22-letter name -> +25 = 0"""
    pl = bytearray(38)
    pl[0], pl[3:3 + 9] = 0x08, b'OLD NAME!'
    pl[25] = (5 << 3) | 6                                    # (bald / white hair look 6 + a 4.3 age code 5)
    e = dict(_e(m=1, guard=D.guard(pl), name=b'SHORT NEW NAME'))
    team = bytearray(2 + 684)
    team[0:2] = struct.pack('>H', 1)
    team[2], team[3] = 8, 0
    team[2 + 76 + 2 * 38:2 + 76 + 3 * 38] = pl
    t, miss = D.apply(bytes(team), 0, [e])
    q = t[2 + 76 + 2 * 38:2 + 76 + 3 * 38]
    assert miss == 0 and q[3:25] == b'SHORT NEW NAME'.ljust(22, b'\0') and q[25] == (5 << 3) | 6, q.hex()
    n22 = b'ABCDEFGHIJKLMNOPQRSTUV'
    assert len(n22) == 22
    t, miss = D.apply(bytes(team), 0, [dict(e, name=n22)])
    q = t[2 + 76 + 2 * 38:2 + 76 + 3 * 38]
    assert miss == 0 and q[3:25] == n22 and q[25] == 0, ('red twin: a 22-letter name must set +25 = 0', q.hex())
    n21 = n22[:21]
    t, _ = D.apply(bytes(team), 0, [dict(e, name=n21)])
    assert t[2 + 76 + 2 * 38 + 25] == (5 << 3) | 6, '21 letters: +25 untouched'
    return True, '+25 look 6 / age 5 kept on a 14- and a 21-letter name; 22 letters -> +25 = 0 (the game editor\'s loss)'


def test_dbedit_diff():
    if not TEAM8:
        return True, 'SKIP: orig/DATA/TEAM.008 not here'
    d, _ = _team()
    rec = d[2:2 + 684]
    assert D.diff(rec, rec, 0, 8, 0) == []
    ed = bytearray(rec)
    p = D.PL0 + 4 * D.PL
    ed[p + 3:p + 25] = b'NEW GUY'.ljust(22, b'\0')
    ed[D.PL0 + 9 * D.PL + 32] = 33
    ed[D.PL0 + 11 * D.PL + 25] ^= 0x28                      # (Mercato's age bits 3-7 of +25: never an entry)
    es = D.diff(rec, bytes(ed), 0, 8, 0, pids={4: 1234})
    assert [(x['slot'], x['mask'], x['pid']) for x in es] == [(4, 1, 1234), (9, 2, D.NONE_PID)], es
    assert es[0]['guard'] == D.guard(rec[p:p + 38]) and es[0]['name'] == b'NEW GUY'.ljust(22, b'\0')
    assert es[1]['skills'] == rec[D.PL0 + 9 * D.PL + 28:D.PL0 + 9 * D.PL + 32] and es[1]['price'] == 33
    # the overlay applied to the pristine read gives the page back (except +25, not edited in DB mode)
    team = bytearray(d[:2 + 684])
    team[0:2] = struct.pack('>H', 1)
    t, miss = D.apply(bytes(team), 0, es)
    back = bytearray(ed)
    back[D.PL0 + 11 * D.PL + 25] = rec[D.PL0 + 11 * D.PL + 25]
    assert miss == 0 and t[2:] == bytes(back)
    # an edit put back by hand -> no entry; RESET TEAM (merge with none) drops only that team's entries
    ed2 = bytearray(ed)
    ed2[p + 3:p + 25] = rec[p + 3:p + 25]
    ed2[D.PL0 + 9 * D.PL + 32] = rec[D.PL0 + 9 * D.PL + 32]
    assert D.diff(rec, bytes(ed2), 0, 8, 0) == []
    other = _e(f=9, o=1, s=0)
    ov = D.merge([other], es, 0, 8, 0)
    assert [D.key(x) for x in ov] == [(0, 8, 0, 4), (0, 8, 0, 9), (0, 9, 1, 0)]
    assert D.merge(ov, [], 0, 8, 0) == [other]
    # gap (2): the keeper panel seeds an unrated keeper's 7 skills with (price + 3) // 7; opened and closed (OK, no change)
    # the page holds the PRISTINE bytes again -> no entry; only a value changed from the pristine record makes one
    k = D.PL0 + 0 * D.PL                                     # (slot 0: DAVID SEAMAN, a keeper, all-zero skill nibbles)
    assert rec[k + 28:k + 32] == bytes(4), rec[k + 28:k + 32].hex()
    seeded = bytearray(rec)
    assert D.diff(rec, bytes(seeded), 0, 8, 0) == []
    s7 = (rec[k + 32] + 3) // 7
    seeded[k + 28:k + 32] = bytes([s7 << 4 | s7] * 3 + [s7 << 4])
    ek = D.diff(rec, bytes(seeded), 0, 8, 0)
    assert [(x['slot'], x['mask']) for x in ek] == [(0, 2)], 'a keeper whose skills were really set: one skills entry'
    # format 2 position: an outfield change -> mask 4 + pos; a keeper row's +26 change -> no entry (never for a keeper)
    q = D.PL0 + 5 * D.PL
    assert rec[q + 26] >> 5, rec[q + 26]
    ep = bytearray(rec)
    ep[q + 26] = (rec[q + 26] & 0x1F) | ((rec[q + 26] >> 5) % 7 + 1) << 5
    ep[k + 26] |= 2 << 5
    ex = D.diff(rec, bytes(ep), 0, 8, 0)
    assert [(x['slot'], x['mask'], x['pos']) for x in ex] == [(5, 4, ep[q + 26] >> 5)], ex
    assert D.read(D.pack(ex))[0] == D.OK
    # cap: 2048 entries pack (MC 24/11, was 384); 2049 refused at pack (the OK diff's 'DATABASE FULL')
    many = [_e(f=f_, o=o_, s=s_) for f_ in range(2) for o_ in range(64) for s_ in range(16)]
    assert len(many) == D.CAP == 2048 and D.read(D.pack(many))[0] == D.OK
    try:
        D.pack(many + [_e(f=3)])
        raise AssertionError('pack took 2049')
    except AssertionError as x:
        assert 'cap' in str(x)
    return True, ('2 edits -> 2 entries (name mask 1 with its pid, price mask 2), +25 change -> none; apply(pristine) == page; '
                  'edit back -> none; RESET TEAM keeps the other team; keeper seed open + close -> none; cap 2048 packs, 2049 refused')


def test_dbedit_fmt4_apply():
    """format 4 (MC 24/11): look / number / coach / team name + PIN edits -> diff -> apply(pristine) == the page; a 22-letter
    name with a look (the name zeroes +25, the look comes after it); team entries guarded by the ORIGINAL name (a renamed
    record = miss, nothing written); Mercato's age bits never an entry"""
    if not TEAM8:
        return True, 'SKIP: orig/DATA/TEAM.008 not here'
    d, _ = _team()
    rec = d[2:2 + 684]
    ed = bytearray(rec)
    a, b, c = (D.PL0 + k * D.PL for k in (11, 6, 7))
    ed[a + 25] = (ed[a + 25] & 0xF8) | ((ed[a + 25] & 7) + 1) % 8            # look +1
    ed[a + 26] = (ed[a + 26] & 0xE7) | ((((ed[a + 26] >> 3) & 3) + 1) % 4) << 3   # face +1
    ed[b + 2] = 77                                                         # number
    ed[c + 3:c + 25] = b'ABCDEFGHIJKLMNOPQRSTUV'                           # 22 letters + a look
    ed[c + 25] = 5
    ed[5:22] = b'LEEDS_U. (NEW)'.ljust(17, b'\0')
    ed[23] ^= 0x80
    ed[36:59] = b'J. BLOGGS'.ljust(23, b'\0')
    es = D.diff(rec, bytes(ed), 0, 8, 0)
    assert [(x['slot'], x['mask']) for x in es] == [(6, 16), (7, 1 | (8 if rec[c + 25] & 7 != 5 else 0)), (11, 8),
                                                     (0xFD, 1), (0xFE, 3)], es
    rc, got = D.read(D.pack(es))
    assert rc == D.OK and got == es, (rc, got)
    team = bytearray(d[:2 + 684])
    team[0:2] = struct.pack('>H', 1)
    t, miss = D.apply(bytes(team), 0, got)
    want = bytearray(ed)
    want[c + 25] = 5                                                       # (+25 = 0 by the 22-letter name, then the look 5)
    assert miss == 0 and t[2:] == bytes(want), [i for i in range(684) if t[2 + i] != want[i]]
    t2, miss2 = D.apply(t, 0, got)                                         # twice: the team entries' guard is the ORIGINAL
    assert miss2 == 3, miss2                                               # name -> renamed: 3 misses (slot 7, coach, team)
    agedonly = bytearray(rec)
    agedonly[a + 25] ^= 0xF8
    assert D.diff(rec, bytes(agedonly), 0, 8, 0) == [], 'age bits made an entry'
    return True, ('look+face / number / 22-letter name + look / coach / team name + PIN -> 5 entries, read == diff, '
                  'apply(pristine) == page; re-apply on the renamed record: 3 misses (renamed slot, coach, team); age bits -> none')
