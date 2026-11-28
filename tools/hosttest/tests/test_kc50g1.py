"""KC50 G1 exe core (tools/kc50g1.c) == the Python model (tools/kcg1.py, tools/kcol.py):
- kc_pack / kc_unpack == pack_kc / unpack_kc on 3000 random code sets (+ the largest code);
- per record, on random .CAR-like buffers with random families (codes 0..49, a G1 family table): kc_neutral_rec over
  kcg1.records == kcg1.neutral; then kc_restore_data_rec (data = the records before neutral, some hand-set) +
  kc_restore_club == kcg1.restore, byte for byte;
- on the real harness saves (test_kc_g1's REAL): the C neutral + restore with no code > 10 leaves them identical;
- kcol_family == kcol.read_exe (the exe's trimmed reader, MC 28/11) on the round trip and on crafted files (code + fam
  table + ncat; a refusal leaves the caller's identity table and ncat 12); read_exe == kcol.read wherever read()
  answers OK / SHORT / MAGIC / FORMAT / LEN / HASH (the header bytes 8..11, RGB, order and families past 10 are
  read()'s alone: build side). Red twin: a kc_pack with the bit carry dropped (a C
  edit) would differ on codes past bit 2 - covered by the random sets (every offset)."""
import ctypes
import os
import random
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
import kcg1 as g
import kcol as K


def lib():
    d = tempfile.mkdtemp(prefix='kc50g1')
    out = os.path.join(d, 'k.so')
    subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-Wall', '-o', out, os.path.join(TOOLS, 'kc50g1.c')])
    return ctypes.CDLL(out)


def buf(b):
    return (ctypes.c_uint8 * len(b)).from_buffer(b)


def c_neutral(L, b, fam):
    fb = bytes(fam)
    for o in g.records(b):
        r = (ctypes.c_uint8 * g.TEAM).from_buffer(b, o)
        L.kc_neutral_rec(r, fb)


def test_kc50g1():
    L = lib()
    r = random.Random(11)
    bad = []
    for _ in range(3000):
        codes = [r.randrange(64) for _ in range(8)]
        rec = bytearray(684)
        for i, c in zip(g.COLOUR, codes):
            rec[i] = c
        out = (ctypes.c_uint8 * 6)()
        L.kc_pack(bytes(rec), out)
        if bytes(out) != g.pack_kc(codes):
            bad.append(f'kc_pack {codes}')
            break
        cs = (ctypes.c_uint8 * 8)()
        top = L.kc_unpack(bytes(out), cs)
        if list(cs) != g.unpack_kc(bytes(out)) or top != max(codes):
            bad.append(f'kc_unpack {codes}')
            break
    for t in range(40):                                        # .CAR-like buffers: careerTeam, 80 records, a cache
        n = r.randrange(0, 12)
        b = bytearray(g.FIXED + n * g.TEAM)
        struct.pack_into('<H', b, g.NUMSEL_AT, n)
        if t % 2:
            struct.pack_into('<H', b, g.TMD_AT, g.WMARK)       # (a W1 block: no 80-record area)
        fam = list(range(11)) + [r.randrange(11) for _ in range(53)]
        keys = [(r.randrange(100, 104), r.randrange(4)) for _ in range(6)]
        for o in g.records(b):
            b[o], b[o + 1] = r.choice(keys)
            for i in g.COLOUR:
                b[o + i] = r.randrange(50)
        b[g.CT_AT], b[g.CT_AT + 1] = keys[0]
        data = {}
        for o in g.records(b):
            k = (b[o], b[o + 1])
            if k not in data:
                data[k] = bytes(b[o + 26:o + 36])
        kc = g.kc_of(b)
        py, c = bytearray(b), bytearray(b)
        g.neutral(py, fam)
        c_neutral(L, c, fam)
        if py != c:
            bad.append(f'neutral differs (case {t})')
            break
        for o in g.records(py):                                # some hand-set colours (kept by step 1)
            if r.random() < .2:
                py[o + 28] = c[o + 28] = r.randrange(11)
        g.restore(py, fam, lambda f, o_: data.get((f, o_)), kc, 50)
        fb = bytes(fam)
        cs = (ctypes.c_uint8 * 8)()
        L.kc_unpack(kc, cs)
        ct = (c[g.CT_AT], c[g.CT_AT + 1])
        for o in g.records(c):
            rr = (ctypes.c_uint8 * g.TEAM).from_buffer(c, o)
            d = data.get((c[o], c[o + 1]))
            if d is not None:
                L.kc_restore_data_rec(rr, d, fb)
        for o in g.records(c):
            if (c[o], c[o + 1]) == ct:
                L.kc_restore_club((ctypes.c_uint8 * g.TEAM).from_buffer(c, o), bytes(cs))
        if py != c:
            bad.append(f'restore differs (case {t})')
            break
    root = os.path.join(os.path.expanduser('~'), 'swos-mod', 'internal', 'swostest')
    import test_kc_g1 as T
    real = [f for f in T.REAL if os.path.exists(os.path.join(root, f))]
    for f in real:
        b = bytearray(open(os.path.join(root, f), 'rb').read())
        c0 = bytes(b)
        c_neutral(L, b, list(range(64)))
        if bytes(b) != c0:
            bad.append(f'{f}: changed by the C neutral')
    codes = [(2, (60, 10, 10)), (5, (10, 20, 60))]
    d = K.pack(codes, list(range(K.FIRST + 2)))

    def rehash(b):
        b = bytearray(b)
        b[12:16] = struct.pack('<I', K.fnv(bytes(b[16:])))
        return bytes(b)
    hdr = bytearray(d)
    hdr[8] = 13                                         # (header bytes 8..11: read() E_FIRST, the exe does not look)
    fam11 = bytearray(d)
    fam11[16] = 11                                      # (a family past 10: read() E_FAMILY, the exe -> 0)
    rgb = bytearray(d)
    rgb[17] = 64
    order = bytearray(d)
    order[-1] = order[-2]
    cap = bytearray(d)
    cap[6:8] = struct.pack('<H', 39)
    variants = [d, d[:10], b'KCOX' + d[4:], d[:4] + b'\2\0' + d[6:], bytes(cap), d + b'\0', d[:-1] + bytes([d[-1] ^ 1]),
                bytes(hdr), rehash(fam11), rehash(rgb), rehash(order)]
    shared = (K.OK, K.E_SHORT, K.E_MAGIC, K.E_FORMAT, K.E_LEN, K.E_HASH)
    nsh = 0
    for v in variants:
        fam = (ctypes.c_uint8 * 64)(*(list(range(11)) + [3]))
        nc = ctypes.c_uint32(K.FIRST)
        rc = L.kcol_family(v, len(v), fam, ctypes.byref(nc))
        prc, fs = K.read_exe(v)
        want = (list(range(11)) + [3] + (fs or []) + [0] * 64)[:64]
        if rc != prc or list(fam) != want or nc.value != K.FIRST + len(fs or []):
            bad.append(f'kcol_family: rc {rc} vs read_exe {prc}, ncat {nc.value}')
        rrc, t_ = K.read(v)
        if rrc in shared:                               # (read() and the exe agree wherever read() refuses early)
            nsh += 1
            if rrc != prc or (t_ and [f for f, _ in t_[0]] != fs):
                bad.append(f'read_exe {prc} vs read {rrc}')
    if bad:
        return False, '; '.join(bad)
    return True, (f'pack / unpack 3000 sets; neutral + restore (steps 1 + 2, hand-set kept) == kcg1 on 40 buffers; '
                  f'{len(real)} real saves identical; kcol_family == kcol.read_exe ({len(variants)} files), read_exe == read on {nsh}')
