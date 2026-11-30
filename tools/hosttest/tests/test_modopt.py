"""4.3 MODOPT.DAT (backlog-43 row 115; tools/modopt.py): the exe's asm (modopt.ASM, assembled by nasm as the build does)
run in Unicorn against the Python twin (modopt.pack / check / parse). The session copies (DF_SH, CC_SH, GI_SH, GM_SH, DP_K
with DP_N / DP_DEF) live in emulated memory; swe_* and the new-career chain (cc_new, gk_new, df_new, gm_new) are stubs
answered in Python (the file layer = a dict of files).
- round trip: a random session state -> mo_draw writes == modopt.pack(state) byte for byte; a fresh machine reads it
  (mo_read): the session copies == parse()'s, MO_RC 0, the chain called once in engine order; MO_LH = the file's FNV;
  mo_draw right after = no write; ORIGINALE (GM_W 1 + parked bits) kept;
- each corruption -> MO_RC == check()'s code, nothing applied, no chain call (missing, magic, length field, truncated,
  one byte more, FNV, version 0 / newer, a record past the body);
- record rules (asm == parse): unknown id skipped, a known id with another n skipped, CC / GI / GM word > 1 skips that
  record only, a DP step past its row = the row's default; 2000 random mutated + re-hashed files;
- mo_gml (gm_load's slot: gm_load, then mo_sync) after a career load: no write; the next real change writes;
- red twin: the asm with the FNV compare taken out (modopt.asm(nofnv=True)) accepts a bad-FNV file -> caught."""
import os
import random
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
import modopt as M  # noqa: E402

CODE, VARS, STUBS, STACK, SENT = 0x100000, 0x200000, 0x210000, 0x2F0000, 0x2FF000
ADDR = dict(DF_SH=VARS, CC_SH=VARS + 0x10, GI_SH=VARS + 0x20, GM_SH=VARS + 0x30, DP_K=VARS + 0x40, DP_N=VARS + 0x80,
            DP_DEF=VARS + 0xA0)
STUB = ('SWE_RECOVER', 'SWE_FOPEN_R', 'SWE_FREAD', 'SWE_FCLOSE', 'SWE_SAVE', 'CCNEW', 'GKNEW', 'DFNEW', 'GMNEW', 'BOOTPREV', 'GMLOAD')
NAME = M.NAME.decode()


_ASM = {}


def _assemble(nofnv=False):
    if nofnv not in _ASM:
        _ASM[nofnv] = _assemble1(nofnv)
    return _ASM[nofnv]


def _assemble1(nofnv):
    src, consts = M.asm(nofnv)
    sym = {k: (0, v) for k, v in consts.items()}
    sym.update({k: (0, v) for k, v in ADDR.items()})
    sym.update({k: (0, STUBS + 16 * i) for i, k in enumerate(STUB)})
    head = ['bits 32', f'org {CODE:#x}'] + [f'%define {k} {v}' for k, (_, v) in sym.items()]
    with tempfile.TemporaryDirectory() as t:
        a, b, mp = (os.path.join(t, n) for n in ('m.asm', 'm.bin', 'm.map'))
        open(a, 'w').write('\n'.join(head) + f'\n[map symbols {mp}]\n' + src)
        subprocess.run(['nasm', '-f', 'bin', '-o', b, a], check=True)
        code = open(b, 'rb').read()
        lab = {}
        for ln in open(mp).read().splitlines():
            w = ln.split()
            if len(w) == 3 and w[2][:1] not in '.' and all(c in '0123456789ABCDEFabcdef' for c in w[0]):
                lab[w[2]] = int(w[0], 16)
    return code, lab


class Machine:
    def __init__(self, n_dp, nofnv=False):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_ESP
        self.code, self.lab = _assemble(nofnv)
        self.n = n_dp
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x100000, 0x200000)
        self.uc.mem_write(CODE, self.code)
        for i in range(len(STUB)):
            self.uc.mem_write(STUBS + 16 * i, b'\xc3')
        self.files, self.saves, self.calls = {}, [], []
        self.on_gmload = None
        self.save_rc = 0
        self.uc.hook_add(UC_HOOK_CODE, self._stub, begin=STUBS, end=STUBS + 16 * len(STUB))
        self.esp = UC_X86_REG_ESP
        self.handles = {}

    def _arg(self, k):
        from unicorn.x86_const import UC_X86_REG_ESP
        sp = self.uc.reg_read(UC_X86_REG_ESP)
        return struct.unpack('<I', self.uc.mem_read(sp + 4 + 4 * k, 4))[0]

    def _str(self, a):
        b = bytes(self.uc.mem_read(a, 64))
        return b[:b.index(0)].decode()

    def _stub(self, uc, addr, size, data):
        from unicorn.x86_const import UC_X86_REG_EAX
        name = STUB[(addr - STUBS) // 16]
        r = None
        if name == 'SWE_RECOVER':
            r = 0
        elif name == 'SWE_FOPEN_R':
            nm = self._str(self._arg(0))
            if nm in self.files:
                self.handles[7] = [self.files[nm], 0]
                r = 7
            else:
                r = -2
        elif name == 'SWE_FREAD':
            h, buf, n = self._arg(0), self._arg(1), self._arg(2)
            f, at = self.handles[h]
            chunk = f[at:at + n]
            uc.mem_write(buf, chunk)
            self.handles[h][1] += len(chunk)
            r = len(chunk)
        elif name == 'SWE_FCLOSE':
            r = 0
        elif name == 'SWE_SAVE':
            nm, buf, n = self._str(self._arg(0)), self._arg(1), self._arg(2)
            self.saves.append((nm, bytes(uc.mem_read(buf, n))))
            if not self.save_rc:
                self.files[nm] = self.saves[-1][1]
            r = self.save_rc
        else:
            self.calls.append(name)
            if name == 'GMLOAD' and self.on_gmload:
                self.on_gmload()
        if r is not None:
            uc.reg_write(UC_X86_REG_EAX, r & 0xFFFFFFFF)

    def call(self, name):
        from unicorn.x86_const import UC_X86_REG_EFLAGS
        self.uc.mem_write(STACK - 4, struct.pack('<I', SENT))
        self.uc.reg_write(self.esp, STACK - 4)
        self.uc.reg_write(UC_X86_REG_EFLAGS, 0x202)
        self.uc.mem_write(SENT, b'\xc3')
        self.uc.emu_start(self.lab[name], SENT, count=2_000_000)

    def set_state(self, st, dp_n, dp_def):
        for k in ('DF', 'CC', 'GI', 'GM'):
            self.uc.mem_write(ADDR[k + '_SH'], bytes(st[k]))
        self.uc.mem_write(ADDR['DP_K'], b''.join(struct.pack('<H', x) for x in st['DP']))
        self.uc.mem_write(ADDR['DP_N'], bytes(dp_n))
        self.uc.mem_write(ADDR['DP_DEF'], b''.join(struct.pack('<H', x) for x in dp_def))

    def state(self):
        r = lambda k, n: bytes(self.uc.mem_read(ADDR[k], n))
        dk = struct.unpack(f'<{self.n}H', r('DP_K', 2 * self.n))
        assert all(x < 256 for x in dk), dk
        return dict(DF=r('DF_SH', 1), CC=r('CC_SH', 4), GI=r('GI_SH', 2), GM=r('GM_SH', 5), DP=bytes(dk))

    def rc(self):
        return self.uc.mem_read(self.lab['MO_RC'], 1)[0]

    def last(self):
        return struct.unpack('<I', self.uc.mem_read(self.lab['MO_LH'], 4))[0]


def _rows():
    import difficulty as D
    return [len(r[4]) for r in D.DP_ROWS], list(D.DP_DEFAULT)


def _rand_state(r, dp_n):
    return dict(DF=bytes([r.randrange(256)]), CC=struct.pack('<HH', r.randrange(2), r.randrange(2)),
                GI=struct.pack('<H', r.randrange(2)), GM=struct.pack('<H', r.randrange(2)) + bytes(r.randrange(256) for _ in range(3)),
                DP=bytes(r.randrange(n) for n in dp_n))


def _default(dp_def):
    return dict(DF=b'\x10', CC=bytes(4), GI=bytes(2), GM=b'\x00\x00\x80\x00\x00', DP=bytes(dp_def))


def _rehash(f):
    f = bytearray(f[:-4])
    return bytes(f) + struct.pack('<I', M.fnv(f))


def _read(f, dp_n, dp_def, nofnv=False):
    """(asm rc, asm state, chain calls, MO_LH == the FNV of the file)"""
    m = Machine(len(dp_n), nofnv)
    m.set_state(_default(dp_def), dp_n, dp_def)
    if f is not None:
        m.files[NAME] = f
    m.call('mo_read')
    st = m.state()
    return m.rc(), st, m.calls, m.last() == M.fnv(M.pack(st, len(dp_n))[:-4]), m


def test_modopt_asm_twin():
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no Unicorn (internal/hosttest/.venv)'
    dp_n, dp_def = _rows()
    n = len(dp_n)
    r = random.Random(115)
    bad = []
    d0 = _default(dp_def)
    # round trip (+ ORIGINALE on / off)
    for t in range(40):
        st = _rand_state(r, dp_n)
        if t < 2:
            st['GM'] = struct.pack('<H', t) + st['GM'][2:]
        m = Machine(n)
        m.set_state(st, dp_n, dp_def)
        m.call('mo_draw')
        if len(m.saves) != 1 or m.saves[0] != (NAME, M.pack(st, n)):
            bad.append(f'write {t}: {m.saves[:1]} != {M.pack(st, n).hex()}')
            continue
        rc, got, calls, lastok, m2 = _read(m.saves[0][1], dp_n, dp_def)
        prc, _, want = M.parse(m.saves[0][1], d0, dp_n, dp_def)
        if (rc, got) != (0, want) or prc != 0 or got != st or calls != ['CCNEW', 'GKNEW', 'DFNEW', 'GMNEW'] or not lastok:
            bad.append(f'read {t}: rc {rc} {got} vs {want} calls {calls} last {lastok}')
        m2.call('mo_draw')
        if m2.saves:
            bad.append(f'read {t}: mo_draw right after the read wrote')
    # corruptions -> defaults
    st = _rand_state(r, dp_n)
    good = M.pack(st, n)
    cases = {'missing': None, 'magic': b'X' + good[1:], 'length': good[:6] + struct.pack('<H', 200) + good[8:],
             'truncated': good[:-1], 'extra byte': good + b'\0', 'fnv': good[:-1] + bytes([good[-1] ^ 1]),
             'version 0': _rehash(good[:4] + b'\0\0' + good[6:]), 'version 2': _rehash(good[:4] + b'\2\0' + good[6:]),
             'record past': M.pack(st, n, raw_body=b'\x01\x01\x10\x05\x09\x00'), 'empty': b''}
    for nm, f in cases.items():
        rc, got, calls, lastok, _ = _read(f, dp_n, dp_def)
        prc = M.check(f)
        if rc != prc or prc == 0 or got != d0 or calls or not lastok:
            bad.append(f'{nm}: rc {rc} (py {prc}) state {got != d0} calls {calls} last {lastok}')
    # record rules
    b = M.body(st, n)
    rules = {'unknown id': b + b'\x09\x02ab', 'other n': b'\x02\x02\x01\x00' + b,
             'CC word 2': b.replace(b'\x02\x04' + st['CC'], b'\x02\x04\x02\x00\x00\x00'),
             'GM_W 2': b.replace(b'\x04\x05' + st['GM'], b'\x04\x05\x02\x00' + st['GM'][2:]),
             'DP past': b.replace(b'\x05' + bytes([n]) + st['DP'], b'\x05' + bytes([n]) + bytes([200] * n))}
    for nm, body_ in rules.items():
        f = M.pack(st, n, raw_body=body_)
        rc, got, calls, _, _ = _read(f, dp_n, dp_def)
        prc, _, want = M.parse(f, d0, dp_n, dp_def)
        if (rc, got) != (prc, want):
            bad.append(f'rule {nm}: asm {rc} {got} != py {prc} {want}')
    for nm, k, v in (('CC word 2', 'CC', d0['CC']), ('GM_W 2', 'GM', d0['GM']), ('DP past', 'DP', bytes(dp_def))):
        _, _, want = M.parse(M.pack(st, n, raw_body=rules[nm]), d0, dp_n, dp_def)
        if want[k] != v:
            bad.append(f'rule {nm}: py did not keep the default {want[k]} != {v}')
    # random mutations
    for t in range(2000):
        st = _rand_state(r, dp_n)
        f = bytearray(M.pack(st, n))
        for _ in range(r.randrange(1, 4)):
            k = r.randrange(len(f))
            f[k] = r.randrange(256) if r.random() < 0.7 else f[k] ^ (1 << r.randrange(8))
        if r.random() < 0.5:
            f = bytearray(_rehash(f))
        if r.random() < 0.1:
            f = f[:r.randrange(len(f))]
        f = bytes(f)
        rc, got, calls, lastok, _ = _read(f, dp_n, dp_def)
        prc, applied, want = M.parse(f, d0, dp_n, dp_def)
        if (rc, got) != (prc, want) or bool(calls) != bool(applied) or not lastok:
            bad.append(f'mutation {t}: asm {rc} {got} != py {prc} {want} ({f.hex()})')
            if len(bad) > 6:
                break
    # mo_gml (gm_load's after-load slot): gm_load writes the loaded career's options, then mo_sync - no write
    m = Machine(n)
    m.set_state(d0, dp_n, dp_def)
    m.call('mo_read')
    st = _rand_state(r, dp_n)
    m.on_gmload = lambda: m.set_state(st, dp_n, dp_def)    # (the sync must come AFTER gm_load)
    m.calls.clear()
    m.call('mo_gml')
    if m.calls != ['GMLOAD']:
        bad.append(f'mo_gml: calls {m.calls}')
    m.call('mo_draw')
    nsync = len(m.saves)
    m.uc.mem_write(ADDR['DF_SH'], bytes([st['DF'][0] ^ 1]))
    m.call('mo_draw')
    if nsync or len(m.saves) != 1:
        bad.append(f'mo_sync: {nsync} writes after the sync, {len(m.saves)} after a change')
    # MC 29/11 cond. 2: a FAILED write (read-only file, disk full) is kept as the last one - one try, not one per frame
    m = Machine(n)
    m.set_state(d0, dp_n, dp_def)
    m.call('mo_read')
    m.save_rc = -1
    m.uc.mem_write(ADDR['DF_SH'], bytes([d0['DF'][0] ^ 1]))
    for _ in range(100):
        m.call('mo_draw')
    nfail = len(m.saves)
    m.save_rc = 0
    m.uc.mem_write(ADDR['DF_SH'], bytes([d0['DF'][0] ^ 2]))
    m.call('mo_draw')
    if nfail != 1 or len(m.saves) != 2:
        bad.append(f'failed write: {nfail} tries in 100 frames (want 1), then {len(m.saves) - nfail} after a new change')
    # red twin: no FNV compare
    f = cases['fnv']
    rc, got, *_ = _read(f, dp_n, dp_def, nofnv=True)
    if rc == M.check(f):
        bad.append('red twin (FNV check off) not caught')
    assert not bad, bad[:6]
    return True, (f'asm == Py: 40 round trips (ORIGINALE on / off, chain cc/gk/df/gm once, no write after the read), '
                  f'{len(cases)} corruptions -> defaults (rc == check), {len(rules)} record rules, 2000 mutations, mo_gml (gm_load, then sync) no write; a failed write tried once in 100 frames; '
                  f'red twin (FNV off) caught; file {len(good)} B, asm {len(_assemble()[0])} B')
