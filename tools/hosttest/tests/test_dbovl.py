"""4.3 DATABASE editor, exe side (tools/dbovl.c, Shaved): C == Py (tools/dbedit.py, Difficolta) on the reader and the apply.
- reader: every refusal code 0..11 reached by a crafted file (dbedit-screen-43.md 13.1), plus 3000 random mutations of
  valid files (truncate / flip a byte / re-hash / count): C code == dbedit.read's code every time;
- apply: random teams + overlays (names of 0..22 letters, skills, guard misses, other worlds / files): the C bytes and
  miss count == dbedit.apply's;
- the 22-letter rule: +25 zeroed only for a 22-letter name, in C as in Py.
Red twin: a C reader built with the pad check removed (-DDBO_NOPAD) differs from Py on a padded entry."""
import ctypes, os, random, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
import dbedit as D

_LIBS = {}


def lib(defs=()):
    key = tuple(defs)
    if key not in _LIBS:
        out = os.path.join(tempfile.mkdtemp(prefix='dbovl'), 'dbovl.so')
        subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-Wall', '-Werror', *[f'-D{d}' for d in defs],
                               '-o', out, os.path.join(TOOLS, 'dbovl.c')])
        L = ctypes.CDLL(out)
        L.dbo_read.argtypes = [ctypes.c_char_p, ctypes.c_uint32]
        L.dbo_apply.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p]
        L.dbo_apply.restype = ctypes.c_uint32
        _LIBS[key] = L
    return _LIBS[key]


def c_read(b, L=None):
    return (L or lib()).dbo_read(bytes(b), len(b))


def c_apply(team, world, ovl):
    buf = ctypes.create_string_buffer(bytes(team), len(team))
    miss = lib().dbo_apply(buf, len(team), world, bytes(ovl))
    return buf.raw, miss


def rehash(b):
    b = bytearray(b)
    struct.pack_into('<I', b, 12, D.fnv(bytes(b[D.HDR if b[4] >= 3 else D.HDR12:])))
    return bytes(b)


def entry(r, w=None, f=None, o=None, s=None, mask=None):
    nl = r.choice([0, 3, 10, 21, 22])
    mask = mask or r.choice([1, 2, 3, 4, 5, 6, 7, 8, 16, 24, 9, 31, r.randrange(1, 32)])
    return dict(pos=r.randrange(1, 8) if mask & 4 else 0, look=r.randrange(32) if mask & 8 else 0,
                num=r.randrange(100) if mask & 16 else 0, world=r.randrange(2) if w is None else w, file=r.randrange(256) if f is None else f,
                ordinal=r.randrange(256) if o is None else o, slot=r.randrange(16) if s is None else s,
                pid=r.choice([D.NONE_PID, r.randrange(1 << 32)]), guard=r.randrange(1 << 32),
                mask=mask, name=bytes(r.randrange(65, 91) for _ in range(nl)),
                skills=bytes(r.randrange(256) for _ in range(4)), price=r.randrange(256))


def tentry(r, w, f, o, rec=None):
    """a format 4 team entry (coach 0xFD / team 0xFE); guard from rec's ORIGINAL name when given"""
    s = r.choice([0xFD, 0xFE])
    al = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 '()-./:,?+_"
    txt = bytes(r.choice(al) for _ in range(r.randrange(0 if s == 0xFD else 1, 23 if s == 0xFD else 17)))
    m = 1 if s == 0xFD else r.choice([1, 2, 3])
    return dict(world=w, file=f, ordinal=o, slot=s, cid=r.choice([0, r.randrange(1 << 24)]), mask=m,
                guard=D.team_guard(rec) if rec is not None else r.randrange(1 << 32), name=txt if m & 1 else b'',
                pin=r.randrange(2) if m & 2 else 0)


def uniq(es):
    seen, out = set(), []
    for e in es:
        if D.key(e) not in seen:
            seen.add(D.key(e))
            out.append(e)
    return out


def _fmt4_reds(r):
    """(file, code, tag): format 4 checks, C == Py (MC 24/11: mask 1..31 / 0xFD 0xFE format 4 only, ranges, font text)"""
    def f3(b):
        return b[:4] + b'\3' + b[5:]
    def at(b, k, v):
        b = bytearray(b); b[D.HDR + k:D.HDR + k + len(v)] = v
        return rehash(b)
    tm = D.pack([dict(world=0, file=1, ordinal=2, slot=0xFE, cid=5, guard=9, mask=3, name=b'LEEDS_UTD', pin=1)])
    co = D.pack([dict(world=0, file=1, ordinal=2, slot=0xFD, cid=0, guard=9, mask=1, name=b'', pin=0)])
    lk = D.pack([dict(entry(r, mask=24), look=31, num=99)])
    return ((tm, D.OK, 'team ok'), (co, D.OK, 'empty coach ok'), (lk, D.OK, 'look 31 + number 99'),
            (f3(tm), D.E_SLOT, 'format 3 + 0xFE'), (f3(co), D.E_SLOT, 'format 3 + 0xFD'), (f3(lk), D.E_MASK, 'format 3 + mask 24'),
            (at(lk, 42, b'\x20'), D.E_MASK, 'look 32'), (at(lk, 43, b'\x64'), D.E_MASK, 'number 100'),
            (at(lk, 3, b'\xfc'), D.E_SLOT, 'slot 0xFC'), (at(lk, 12, b'\x20'), D.E_MASK, 'mask 32'),
            (at(tm, 13, b'leeds'), D.E_MASK, 'lower case'), (at(tm, 13, b'\0' * 17), D.E_MASK, 'empty team name'),
            (at(tm, 13, b'A' * 17), D.E_MASK, '17 chars'), (at(tm, 13, b'AB\0C'), D.E_MASK, 'char after NUL'),
            (at(tm, 13, b'A&B'), D.E_MASK, "'&' (no glyph)"), (at(tm, 30, b'\2'), D.E_MASK, 'pin 2'),
            (at(tm, 31, b'\1'), D.E_MASK, 'pad +31'), (at(tm, 7, b'\1'), D.E_MASK, '+7'),
            (at(co, 12, b'\2'), D.E_MASK, 'coach mask 2'), (at(co, 13, b'B' * 23), D.E_MASK, 'coach 23 chars'),
            (at(co, 36, b'\1'), D.E_MASK, 'coach pad +36'), (at(co, 13, b'\x8e'), D.E_MASK, 'coach 0x8E'))


def test_dbovl_read():
    r = random.Random(43)
    good = D.pack(uniq([entry(r) for _ in range(5)]))
    crafted = {D.OK: good, D.E_SHORT: good[:10], D.E_MAGIC: b'XBOV' + good[4:]}
    b = bytearray(good); b[4] = 5; crafted[D.E_FORMAT] = bytes(b)          # (format 5: none; formats 1 / 2 / 3 are read)
    b = bytearray(good); struct.pack_into('<I', b, 8, len(good) + 1); crafted[D.E_FLEN] = bytes(b)
    b = bytearray(good); struct.pack_into('<H', b, 6, 4); crafted[D.E_COUNT] = bytes(b)
    b = bytearray(good); struct.pack_into('<H', b, 6, D.CAP + 1); crafted[D.E_CAP] = bytes(b)
    b = bytearray(good); b[-1] ^= 1; crafted[D.E_HASH] = bytes(b)
    H = D.HDR
    b = bytearray(good); b[H + 44:H + 88], b[H:H + 44] = b[H:H + 44], b[H + 44:H + 88]; crafted[D.E_ORDER] = rehash(b)
    e2 = D.pack([entry(r, w=1, f=1, o=1, s=1), entry(r, w=1, f=1, o=1, s=2)])
    b = bytearray(e2); b[H + 44] = 2; crafted[D.E_WORLD] = rehash(b)
    b = bytearray(e2); b[H + 44 + 3] = 16; crafted[D.E_SLOT] = rehash(b)
    b = bytearray(e2); b[H + 35] = 1; crafted[D.E_MASK] = rehash(b)
    bad = []
    for code, f in sorted(crafted.items()):
        py, c = D.read(f)[0], c_read(f)
        if py != code or c != code:
            bad.append(f'code {code}: py {py} c {c}')
    def old(f3, fmt):                                   # the 16-B header of formats 1 / 2
        body = f3[D.HDR:]
        return b'DBOV' + struct.pack('<HHII', fmt, len(body) // D.ENT, D.HDR12 + len(body), D.fnv(body)) + body
    f1 = old(D.pack(uniq([dict(entry(r), mask=r.choice([1, 2, 3]), pos=0) for _ in range(5)])), 1)
    f2 = old(D.pack(uniq([entry(r, mask=r.randrange(1, 8)) for _ in range(5)])), 2)
    b = old(D.pack([dict(entry(r), mask=5, pos=3)]), 1)
    pad = bytearray(good); pad[22] = 1
    for f, code, tag in ((f1, D.OK, 'format 1'), (f2, D.OK, 'format 2'), (bytes(b), D.E_MASK, 'format 1 + position'),
                         (bytes(pad), D.E_FORMAT, 'format 4 pad +22')) + _fmt4_reds(r):
        py, c = D.read(f)[0], c_read(f)
        if py != code or c != code:
            bad.append(f'{tag}: py {py} c {c} (want {code})')
    for k in range(3000):
        b = bytearray(D.pack(uniq([entry(r) for _ in range(r.randrange(0, 6))])))
        if k % 3 == 0:                                  # (a third of them on the old 16-B header)
            b = bytearray(old(bytes(b), r.choice([1, 2])))
        op = r.randrange(5)
        if op == 0 and len(b) > 1:
            b = b[:r.randrange(len(b))]
        elif op == 1:
            b[r.randrange(len(b))] ^= 1 << r.randrange(8)
        elif op == 2:
            if len(b) > 16:
                b[r.randrange(16, len(b))] = r.randrange(256)
            b = bytearray(rehash(b))
        elif op == 3:
            struct.pack_into('<H', b, 6, r.randrange(2100))
        py, c = D.read(bytes(b))[0], c_read(b)
        if py != c:
            bad.append(f'mutation {k} op {op}: py {py} c {c}')
            break
    twin = c_read(crafted[D.E_MASK], lib(['DBO_NOPAD']))
    if twin == D.E_MASK:
        bad.append('red twin: the no-pad C reader still refuses the padded entry')
    if bad:
        return False, '; '.join(bad)
    return True, f'codes 0..11 crafted + formats 1 / 2 read / format 1 with a position, format 3 pad refused: C == Py; 3000 mutations C == Py; red twin (no pad check) -> {twin}'


def test_dbovl_apply():
    r = random.Random(7)
    bad, n_miss, n_22, n_team = [], 0, 0, 0
    for k in range(300):
        n = r.randrange(1, 12)
        recs = bytearray()
        for i in range(n):
            rec = bytearray(r.randrange(256) for _ in range(D.TEAM))
            rec[0], rec[1] = 5, i
            recs += rec
        team = struct.pack('>H', n) + bytes(recs)
        es = []
        for _ in range(r.randrange(1, 10)):
            i, s = r.randrange(n + 1), r.randrange(16)
            e = entry(r, w=r.choice([1, 1, 1, 0]), f=r.choice([5, 5, 6]), o=i, s=s)
            if i < n and r.random() < 0.8:
                o = 2 + i * D.TEAM + D.PL0 + s * D.PL
                e['guard'] = D.guard(team[o:o + D.PL])
            es.append(e)
            if r.random() < 0.3:                                    # (format 4 team entries, 80 % with the right guard)
                ok = i < n and r.random() < 0.8
                es.append(tentry(r, e['world'], e['file'], i, team[2 + i * D.TEAM:2 + (i + 1) * D.TEAM] if ok else None))
                n_team += 1
        es = uniq(es)
        ovl = D.pack(es)
        assert D.read(ovl)[0] == D.OK
        py, pm = D.apply(team, 1, D.read(ovl)[1])
        c, cm = c_apply(team, 1, ovl)
        n_miss += pm
        n_22 += sum(1 for e in es if len(e['name']) == 22 and e['mask'] & 1)
        if py != c or pm != cm:
            bad.append(f'case {k}: bytes {py == c} miss py {pm} c {cm}')
            break
    if bad:
        return False, '; '.join(bad)
    return True, (f'300 teams: C bytes + misses == Py ({n_miss} guard misses, {n_22} 22-letter names, {n_team} format 4 '
                  f'team / coach entries; masks 1..31: look + number)')


def _f3(es, lineage=0, pver=0):
    """a format 3 file (dbsc-format3.md) from raw 44-B entries, sorted by their first 4 bytes"""
    es = sorted(es, key=lambda e: e[:4])
    body = b''.join(es)
    return b'DBOV' + struct.pack('<HHIIIHH', 3, len(es), 24 + len(body), D.fnv(body), lineage, pver, 0) + body


def test_dbovl_bsearch():
    """cap 2048 (MC 24/11): dbo_apply_rec's binary search == the linear scan (-DDBO_LINEAR) on 2048 random keys
    clustered on few files / ordinals (long runs, the first and the last entry of a run, keys past the end), bytes and
    misses; + dbo_norm: a format 2 file read -> the format 4 layout (body +8, lineage 0), the FNV kept."""
    r = random.Random(2048)
    LB, LL = lib(), lib(['DBO_LINEAR'])
    for L in (LB, LL):
        L.dbo_apply_rec.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p]
        L.dbo_apply_rec.restype = ctypes.c_uint32
        L.dbo_norm.argtypes = [ctypes.c_char_p, ctypes.c_uint32]
        L.dbo_norm.restype = ctypes.c_uint32
    keys = set()
    while len(keys) < 2048:
        keys.add((r.randrange(2), r.choice([5, 6, 7, 200]), r.randrange(40), r.randrange(16)))
    ents = []
    for (w, f, o, s) in keys:
        name = bytes(r.randrange(65, 91) for _ in range(r.choice([3, 10, 22]))).ljust(22, b'\0')
        ents.append(struct.pack('<4BIIB22sB4sBB2s', w, f, o, s, 0xFFFFFFFF, r.randrange(1 << 32), 1, name, 0,
                                bytes(4), 0, 0, b'\0\0'))
    ovl = _f3(ents, 0x1234, 7)
    if c_read(ovl) != D.OK:
        return False, f'the 2048-entry format 3 file refused: {c_read(ovl)}'
    bad, hits = [], 0
    for k in range(600):
        f, o = r.choice([5, 6, 7, 200, 9]), r.randrange(42)
        rec = bytearray(r.randrange(256) for _ in range(D.TEAM))
        rec[0], rec[1] = f, o
        w = r.randrange(2)
        ba = ctypes.create_string_buffer(bytes(rec), len(rec)); bb = ctypes.create_string_buffer(bytes(rec), len(rec))
        ma, mb = LB.dbo_apply_rec(ba, w, ovl), LL.dbo_apply_rec(bb, w, ovl)
        hits += ma
        if ba.raw != bb.raw or ma != mb:
            bad.append(f'case {k} (w {w} f {f} o {o}): bytes {ba.raw == bb.raw} miss {ma} / {mb}')
            break
    # guard hits: an entry whose guard = the record's slot player -> the name written, by both
    rec = bytearray(D.TEAM); rec[0], rec[1] = 7, 3
    run = sorted(k for k in keys if k[:3] == (1, 7, 3))
    es2 = [e for e in ents if e[:3] != bytes((1, 7, 3))]
    for (w, f, o, s) in run:
        es2.append(struct.pack('<4BIIB22sB4sBB2s', w, f, o, s, 0xFFFFFFFF, D.guard(bytes(rec[76 + 38 * s:76 + 38 * s + 38])),
                               1, b'HIT'.ljust(22, b'\0'), 0, bytes(4), 0, 0, b'\0\0'))
    ovl2 = _f3(es2)
    ba = ctypes.create_string_buffer(bytes(rec), len(rec)); bb = ctypes.create_string_buffer(bytes(rec), len(rec))
    ma, mb = LB.dbo_apply_rec(ba, 1, ovl2), LL.dbo_apply_rec(bb, 1, ovl2)
    nhit = sum(1 for s in range(16) if ba.raw[76 + 38 * s + 3:76 + 38 * s + 6] == b'HIT')
    if ba.raw != bb.raw or ma != mb or nhit != len(run) or not run:
        bad.append(f'guard run (1, 7, 3): {len(run)} entries, {nhit} written, bytes {ba.raw == bb.raw}, miss {ma}/{mb}')
    # dbo_norm: a format 2 file -> format 3 layout
    body = b''.join(sorted(ents[:5], key=lambda e: e[:4]))
    f2 = b'DBOV' + struct.pack('<HHII', 2, 5, 16 + len(body), D.fnv(body)) + body
    if c_read(f2) != D.OK:
        bad.append(f'format 2 refused: {c_read(f2)}')
    nb = ctypes.create_string_buffer(f2 + bytes(8), len(f2) + 8)
    nl = LB.dbo_norm(nb, len(f2))
    want = b'DBOV' + struct.pack('<HHIIIHH', 4, 5, 24 + len(body), D.fnv(body), 0, 0, 0) + body
    if nl != len(want) or nb.raw[:nl] != want or c_read(want) != D.OK:
        bad.append(f'dbo_norm: len {nl} / {len(want)}, layout {nb.raw[:nl] == want}')
    f3 = b'DBOV\x03' + want[5:]                               # (format 3 -> the same bytes, header format 4)
    nb3 = ctypes.create_string_buffer(f3, len(f3))
    if LB.dbo_norm(nb3, len(f3)) != len(f3) or nb3.raw != want:
        bad.append('dbo_norm: format 3 not the format 4 header on the same bytes')
    for tag, b, code in (('format 5', b'DBOV\x05' + want[5:], D.E_FORMAT), ('format 3, +22 != 0', want[:22] + b'\x01\x00' + want[24:], D.E_FORMAT),
                         ('format 3, 2049', b'DBOV' + struct.pack('<HHIIIHH', 3, 2049, 24 + 2049 * 44, 0, 0, 0, 0) + bytes(2049 * 44), D.E_CAP),
                         ('format 3, 20 B', want[:20], D.E_SHORT)):
        if c_read(b) != code:
            bad.append(f'{tag}: {c_read(b)} (want {code})')
    if bad:
        return False, '; '.join(bad)
    return True, (f'2048 entries: binary search == linear on 600 records ({hits} guard misses) + a {len(run)}-entry run with '
                  f'guard hits; format 2 -> format 4 layout (FNV kept), format 3 -> format 4 header; format 5 / +22 / 2049 / 20 B refused')
