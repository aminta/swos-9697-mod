"""4.3 row 122 (Enzo; MC 27/11 site A): gplay's gp_install, before it reloads slot 3 with a contest of its own (NZ's
championship after the OFC CL's final), calls conti's ct_s3out through GP_S3OUTP (conti.patch fills it; 0 without
conti). A release dir's 8 exes (HOSTTEST_REL, default the newest c/REL43*), each relocated (emu.relocate):
- the hook is in gp_install exactly once: `cmp byte [esi+KO_SLOT], 3 / jne .f0 / [REGISTRO F2 (28/11), a career only: cmp word
  [GAMETYPE], 4 / jne .s3o / pushad .. popad] / .s3o: mov eax, [GP_S3OUTP] / test / jz .f0 / pushad / call eax / popad`.
  Found by structure (43-s3tests, MC 646): the `mov eax, [ptr] / test / jz / pushad / call eax / popad` tail, its `jz` target =
  the jne target of the slot-3 compare before it, and, when the REGISTRO block is there, its jne landing on the tail. A
  'pre-4.3 build' SKIP only when the syms have no GP_S3OUTP; with the syms naming it and no hook found = FAIL;
- GP_S3OUTP points at ct_s3out (push es / push ds / pop es / cld / mov dword [CT_SPEC], SPEC; ITALIAN: = its syms);
- run in Unicorn from the cmp to the end of the hook: KO_SLOT 3 -> the target called once, esp balanced; the null
  twin (GP_S3OUTP 0, a build without conti) -> no call; KO_SLOT 4 -> no call."""
import glob
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(HERE, '..'))

EXES = ('SWOS/ITALIAN.EXE', 'SWOS/ENGLISH.EXE', 'SWOS/FRENCH.EXE', 'SWOS/GERMAN.EXE',
        'gog/ITALIAN.EXE', 'gog/ENGLISH.EXE', 'gog/FRENCH.EXE', 'gog/GERMAN.EXE')
BASE1, BASE2, KO, STUB, STACK = 0x100000, 0x400000, 0x1E00000, 0x1E10000, 0x1EF0000
TAIL = re.compile(rb'\xa1(....)\x85\xc0\x74(.)\x60\xff\xd0\x61', re.S)       # mov eax,[GP_S3OUTP] / test eax,eax / jz .f0 / pushad / call eax / popad
CMP3 = re.compile(rb'\x80\x7e(.)\x03\x75(.)', re.S)                            # cmp byte [esi+KO_SLOT], 3 / jne .f0
GTYPE = re.compile(rb'\x66\x83\x3d(....)\x04\x75(.)', re.S)                   # cmp word [GAMETYPE], 4 / jne .s3o


class Hook:
    def __init__(self, start, end, ko_slot, ptr_at, gtype_at):
        self.start, self.end, self.ko_slot, self.ptr_at, self.gtype_at = start, end, ko_slot, ptr_at, gtype_at


def find_hooks(img1):
    """[Hook]: every slot-3 hook shape in gp_install (the cmp 3 / jne .f0 ... tail with the same .f0, the optional REGISTRO
    block landing on the tail), pre- or post-REGISTRO. The tail alone is not a hook (a stray `mov eax,[x] / test / jz / pushad / call eax`)."""
    out = []
    for t in TAIL.finditer(img1):
        f0 = t.end(2) + t.group(2)[0] - (256 if t.group(2)[0] > 127 else 0)         # the jz target (end of the jz = group 2's end)
        lo = max(0, t.start() - 0x140)
        for c in CMP3.finditer(img1, lo, t.start()):
            jt = c.end() + c.group(2)[0] - (256 if c.group(2)[0] > 127 else 0)
            if jt != f0:
                continue
            gt = None
            if c.end() != t.start():                                              # something between: only the REGISTRO block
                g = GTYPE.match(img1, c.end())
                if not g:
                    continue
                s3o = g.end() + g.group(2)[0] - (256 if g.group(2)[0] > 127 else 0)
                if s3o != t.start():
                    continue
                gt = struct.unpack('<I', g.group(1))[0]
            out.append(Hook(c.start(), t.end(), c.group(1)[0], struct.unpack('<I', t.group(1))[0], gt))
    return out
S3OUT = b'\x06\x1e\x07\xfc\xc7\x05'


def _rel():
    r = os.environ.get('HOSTTEST_REL')
    if r:
        return r
    c = os.path.join(os.path.expanduser('~'), 'swos-mod', 'c')
    d = sorted(glob.glob(os.path.join(c, 'REL43*')), key=os.path.getmtime)
    return d[-1] if d else os.path.join(c, 'REL43')


def _run(img1, img2, at, end, slot, ptr_at, ptr, gtype_at=None):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_ESI, UC_X86_REG_ESP
    uc = Uc(UC_ARCH_X86, UC_MODE_32)
    uc.mem_map(0, 0x2000000)
    uc.mem_write(BASE1, img1)
    uc.mem_write(BASE2, img2)
    uc.mem_write(KO, bytes(0x100))
    uc.mem_write(KO + slot[0], bytes([slot[1]]))
    uc.mem_write(STUB, b'\xc3')
    uc.mem_write(ptr_at, struct.pack('<I', ptr))
    if gtype_at:
        uc.mem_write(gtype_at, b'\0\0')                 # (GAMETYPE 0: not a career, the REGISTRO block is skipped)
    hits = []
    uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: hits.append(a), begin=STUB, end=STUB)
    uc.reg_write(UC_X86_REG_ESI, KO)
    uc.reg_write(UC_X86_REG_ESP, STACK)
    uc.emu_start(BASE1 + at, BASE1 + end, count=40)
    return len(hits), uc.reg_read(UC_X86_REG_ESP) == STACK


def _sidecar(rel):
    for d in (rel, os.path.join(rel, 'SWOS')):          # (buildrel's RELSYMS step writes it at the REL top; older dirs: in SWOS/)
        f = os.path.join(d, 'ITALIAN.syms.json')
        if os.path.isfile(f):
            return json.load(open(f))
    return None


def check_exe(name, img1, img2, ko_slot_run=_run, syms=None):
    """errors of one exe: hook found once (by structure), GP_S3OUTP -> ct_s3out, the three Unicorn runs; ([], hook) when clean"""
    errs = []
    m = find_hooks(img1)
    if len(m) != 1:
        return [f'{name}: {len(m)} hooks'], None
    h = m[0]
    tgt = struct.unpack_from('<I', img1, h.ptr_at - BASE1)[0] if BASE1 <= h.ptr_at < BASE1 + len(img1) else 0
    if not (BASE1 <= tgt < BASE1 + len(img1)) or img1[tgt - BASE1:tgt - BASE1 + 6] != S3OUT:
        return [f'{name}: GP_S3OUTP {tgt:#x} is not ct_s3out'], h
    if syms:
        if (h.ptr_at - BASE1, tgt - BASE1) != (syms['gplay']['GP_S3OUTP'][1], syms['conti']['ct_s3out'][1]):
            errs.append(f'{name}: GP_S3OUTP / ct_s3out differ from its syms')
    for slot, ptr, want in ((3, STUB, 1), (3, 0, 0), (4, STUB, 0)):
        n, bal = ko_slot_run(img1, img2, h.start, h.end, (h.ko_slot, slot), h.ptr_at, ptr, h.gtype_at)
        if n != want or not bal:
            errs.append(f'{name}: KO_SLOT {slot} ptr {ptr:#x}: {n} calls (want {want}), esp balanced {bal}')
    return errs, h


def test_gp_s3out():
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn (run through tools/hosttest/run.py: the venv)'
    import emu
    rel = _rel()
    if not all(os.path.isfile(os.path.join(rel, e)) for e in EXES):
        return True, f'SKIP: no release dir with 8 exes at {rel} (HOSTTEST_REL)'
    sy = _sidecar(rel)
    if sy is not None and 'GP_S3OUTP' not in sy.get('gplay', {}):
        return True, f'SKIP: {os.path.basename(rel)}: the syms have no GP_S3OUTP (a pre-4.3 build)'
    errs, ok, shapes = [], 0, set()
    for e in EXES:
        img1, img2, _ = emu.relocate(os.path.join(rel, e), BASE1, BASE2)
        er, h = check_exe(e, img1, img2, syms=sy if e == 'SWOS/ITALIAN.EXE' else None)
        errs += er
        if h is not None:
            shapes.add('REGISTRO' if h.gtype_at else 'pre-REGISTRO')
        if not er:
            ok += 1
    if errs:
        return False, '; '.join(errs[:6])
    return True, (f'{os.path.basename(rel)}: gp_install slot-3 hook ({"/".join(sorted(shapes))} shape) -> ct_s3out in {ok}/8 exes; Unicorn: '
                  f'slot 3 calls it once, the null twin (no conti) and slot 4 never')


def test_gp_s3out_shapes_and_red_twins():
    """find_hooks on hand-made blobs: both shapes found; broken ones (jz target not the jne's, the REGISTRO jne not landing on the
    tail, a stray tail with no slot-3 compare) NOT found; and on a REAL exe: GP_S3OUTP zeroed -> 'is not ct_s3out' (no call can be
    made), the slot-3 compare turned into slot 5 -> no hook found."""
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn (run through tools/hosttest/run.py: the venv)'
    ptr = struct.pack('<I', 0x123456)
    tail = b'\xa1' + ptr + b'\x85\xc0\x74\x01\x60\xff\xd0\x61'          # jz +1 -> lands one byte past the tail's end
    f0 = len(tail) - 1 + 1                                                     # (end of the jz is at tail+9; +1 = 10 = len(tail) - 1... see below)
    pre = b'\x80\x7e\x14\x03\x75\x00' + tail                                  # jne rel 0: the tail's first byte, not .f0: broken
    # the jz target is tail_start + 9 + 1; the jne target is its own end + rel: rel = (tail_start + 10) - (cmp_start + 6)
    def build(gt):
        body = b''
        if gt:
            body = b'\x66\x83\x3d' + struct.pack('<I', 0x500000) + b'\x04\x75\x04' + b'\x90' * 4       # the REGISTRO shape: jne +4 over 4 nops
        cmp_len = 6
        rel = len(body) + 10 - 0                                               # tail_start = cmp_len + len(body); f0 = tail_start + 10
        # jne target = cmp_start + 6 + rel = tail_start + 10  ->  rel = len(body) + 10
        return b'\x80\x7e\x14\x03\x75' + bytes([rel]) + body + tail
    good_pre, good_reg = build(False), build(True)
    junk = b'\x90' * 20
    found = lambda b: find_hooks(junk + b + junk)
    errs = []
    if len(found(good_pre)) != 1 or found(good_pre)[0].gtype_at is not None:
        errs.append('pre-REGISTRO shape not found')
    if len(found(good_reg)) != 1 or found(good_reg)[0].gtype_at != 0x500000:
        errs.append('REGISTRO shape not found')
    bad_jne = bytearray(good_pre)
    bad_jne[5] += 1                                                            # the jne target is no longer the jz's
    bad_reg = bytearray(good_reg)
    bad_reg[6 + 8 + 1 + 0] = 0x05                                              # the REGISTRO jne no longer lands on the tail
    stray = tail
    for name, b in (('jne target differs from the jz target', bytes(bad_jne)), ('REGISTRO jne not on the tail', bytes(bad_reg)),
                    ('a stray tail, no slot-3 compare', stray)):
        if found(b):
            errs.append(f'red twin "{name}" was found as a hook')
    import emu
    rel = _rel()
    e = os.path.join(rel, EXES[0])
    if os.path.isfile(e):
        img1, img2, _ = emu.relocate(e, BASE1, BASE2)
        er, h = check_exe('IT', img1, img2)
        if er or h is None:
            errs.append(f'the real ITALIAN exe is not clean: {er}')
        else:
            z = bytearray(img1)
            tgt = struct.unpack_from('<I', z, h.ptr_at - BASE1)[0]
            struct.pack_into('<I', z, h.ptr_at - BASE1, 0)                      # GP_S3OUTP zeroed (a build whose conti never linked)
            er0, _ = check_exe('IT-zero', bytes(z), img2)
            if not (er0 and 'is not ct_s3out' in er0[0]):
                errs.append(f'GP_S3OUTP zeroed must be reported, got {er0}')
            w = bytearray(img1)
            w[h.start + 3] = 5                                                  # cmp byte [esi+KO_SLOT], 5: no slot-3 hook any more
            er5, _ = check_exe('IT-slot5', bytes(w), img2)
            if not (er5 and '0 hooks' in er5[0]):
                errs.append(f'the slot-3 compare turned into 5 must find no hook, got {er5}')
        shapes = 'real exe checked'
    else:
        shapes = 'blobs only (no REL exe)'
    if errs:
        return False, '; '.join(errs)
    return True, f'pre- and post-REGISTRO shapes found, 3 broken shapes not; GP_S3OUTP zeroed reported, slot-3 compare removed = no hook ({shapes})'


if __name__ == '__main__':
    print(test_gp_s3out())
