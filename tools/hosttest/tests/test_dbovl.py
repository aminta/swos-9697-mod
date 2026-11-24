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
    struct.pack_into('<I', b, 12, D.fnv(bytes(b[16:])))
    return bytes(b)


def entry(r, w=None, f=None, o=None, s=None, mask=None):
    nl = r.choice([0, 3, 10, 21, 22])
    mask = mask or r.choice([1, 2, 3, 4, 5, 6, 7])
    return dict(pos=r.randrange(1, 8) if mask & 4 else 0,world=r.randrange(2) if w is None else w, file=r.randrange(256) if f is None else f,
                ordinal=r.randrange(256) if o is None else o, slot=r.randrange(16) if s is None else s,
                pid=r.choice([D.NONE_PID, r.randrange(1 << 32)]), guard=r.randrange(1 << 32),
                mask=mask, name=bytes(r.randrange(65, 91) for _ in range(nl)),
                skills=bytes(r.randrange(256) for _ in range(4)), price=r.randrange(256))


def uniq(es):
    seen, out = set(), []
    for e in es:
        if D.key(e) not in seen:
            seen.add(D.key(e))
            out.append(e)
    return out


def test_dbovl_read():
    r = random.Random(43)
    good = D.pack(uniq([entry(r) for _ in range(5)]))
    crafted = {D.OK: good, D.E_SHORT: good[:10], D.E_MAGIC: b'XBOV' + good[4:]}
    b = bytearray(good); b[4] = 3; crafted[D.E_FORMAT] = bytes(b)          # (format 3: not yet; format 1 is read, MC 24/11)
    b = bytearray(good); struct.pack_into('<I', b, 8, len(good) + 1); crafted[D.E_FLEN] = bytes(b)
    b = bytearray(good); struct.pack_into('<H', b, 6, 4); crafted[D.E_COUNT] = bytes(b)
    b = bytearray(good); struct.pack_into('<H', b, 6, 385); crafted[D.E_CAP] = bytes(b)
    b = bytearray(good); b[-1] ^= 1; crafted[D.E_HASH] = bytes(b)
    b = bytearray(good); b[16 + 44:16 + 88], b[16:16 + 44] = b[16:16 + 44], b[16 + 44:16 + 88]; crafted[D.E_ORDER] = rehash(b)
    e2 = D.pack([entry(r, w=1, f=1, o=1, s=1), entry(r, w=1, f=1, o=1, s=2)])
    b = bytearray(e2); b[16 + 44] = 2; crafted[D.E_WORLD] = rehash(b)
    b = bytearray(e2); b[16 + 44 + 3] = 16; crafted[D.E_SLOT] = rehash(b)
    b = bytearray(e2); b[16 + 35] = 1; crafted[D.E_MASK] = rehash(b)
    bad = []
    for code, f in sorted(crafted.items()):
        py, c = D.read(f)[0], c_read(f)
        if py != code or c != code:
            bad.append(f'code {code}: py {py} c {c}')
    f1 = D.pack(uniq([dict(entry(r), mask=r.choice([1, 2, 3]), pos=0) for _ in range(5)]))
    f1 = f1[:4] + b'\1' + f1[5:]                       # format 1 (MC 24/11: read, mask 1..3) / with a position: E_MASK
    b = bytearray(D.pack([dict(entry(r), mask=5, pos=3)])); b[4] = 1
    for f, code, tag in ((f1, D.OK, 'format 1'), (bytes(b), D.E_MASK, 'format 1 + position')):
        py, c = D.read(f)[0], c_read(f)
        if py != code or c != code:
            bad.append(f'{tag}: py {py} c {c} (want {code})')
    for k in range(3000):
        b = bytearray(D.pack(uniq([entry(r) for _ in range(r.randrange(0, 6))])))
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
            struct.pack_into('<H', b, 6, r.randrange(400))
        py, c = D.read(bytes(b))[0], c_read(b)
        if py != c:
            bad.append(f'mutation {k} op {op}: py {py} c {c}')
            break
    twin = c_read(crafted[D.E_MASK], lib(['DBO_NOPAD']))
    if twin == D.E_MASK:
        bad.append('red twin: the no-pad C reader still refuses the padded entry')
    if bad:
        return False, '; '.join(bad)
    return True, f'codes 0..11 crafted + format 1 read / format 1 with a position refused: C == Py; 3000 mutations C == Py; red twin (no pad check) -> {twin}'


def test_dbovl_apply():
    r = random.Random(7)
    bad, n_miss, n_22 = [], 0, 0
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
    return True, f'300 teams: C bytes + misses == Py ({n_miss} guard misses, {n_22} 22-letter names)'
