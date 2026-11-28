"""4.3 row 122 (Enzo; MC 27/11 site A): gplay's gp_install, before it reloads slot 3 with a contest of its own (NZ's
championship after the OFC CL's final), calls conti's ct_s3out through GP_S3OUTP (conti.patch fills it; 0 without
conti). A release dir's 8 exes (HOSTTEST_REL, default the newest c/REL43*), each relocated (emu.relocate):
- the hook is in gp_install exactly once: cmp byte [esi+KO_SLOT], 3 / jne / mov eax, [GP_S3OUTP] / test / jz / pushad /
  call eax / popad;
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
HOOK = re.compile(rb'\x80\x7e(.)\x03\x75(.)\xa1(....)\x85\xc0\x74(.)\x60\xff\xd0\x61', re.S)
S3OUT = b'\x06\x1e\x07\xfc\xc7\x05'


def _rel():
    r = os.environ.get('HOSTTEST_REL')
    if r:
        return r
    c = os.path.join(os.path.expanduser('~'), 'swos-mod', 'c')
    d = sorted(glob.glob(os.path.join(c, 'REL43*')), key=os.path.getmtime)
    return d[-1] if d else os.path.join(c, 'REL43')


def _run(img1, img2, at, end, slot, ptr_at, ptr):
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
    hits = []
    uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: hits.append(a), begin=STUB, end=STUB)
    uc.reg_write(UC_X86_REG_ESI, KO)
    uc.reg_write(UC_X86_REG_ESP, STACK)
    uc.emu_start(BASE1 + at, BASE1 + end, count=40)
    return len(hits), uc.reg_read(UC_X86_REG_ESP) == STACK


def test_gp_s3out():
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn (run through tools/hosttest/run.py: the venv)'
    import emu
    rel = _rel()
    if not all(os.path.isfile(os.path.join(rel, e)) for e in EXES):
        return True, f'SKIP: no release dir with 8 exes at {rel} (HOSTTEST_REL)'
    sy = os.path.join(rel, 'SWOS', 'ITALIAN.syms.json')
    sy = json.load(open(sy)) if os.path.isfile(sy) else None
    errs, ok = [], 0
    for e in EXES:
        img1, img2, _ = emu.relocate(os.path.join(rel, e), BASE1, BASE2)
        m = list(HOOK.finditer(img1))
        if len(m) != 1:
            if not m and e == EXES[0]:
                return True, f'SKIP: {os.path.basename(rel)} has no gp_install slot-3 hook (a pre-4.3 build)'
            errs.append(f'{e}: {len(m)} hooks')
            continue
        m = m[0]
        ko_slot, ptr_at = m.group(1)[0], struct.unpack('<I', m.group(3))[0]
        tgt = struct.unpack_from('<I', img1, ptr_at - BASE1)[0] if BASE1 <= ptr_at < BASE1 + len(img1) else 0
        if not (BASE1 <= tgt < BASE1 + len(img1)) or img1[tgt - BASE1:tgt - BASE1 + 6] != S3OUT:
            errs.append(f'{e}: GP_S3OUTP {tgt:#x} is not ct_s3out')
            continue
        if sy and e == 'SWOS/ITALIAN.EXE':
            if (ptr_at - BASE1, tgt - BASE1) != (sy['gplay']['GP_S3OUTP'][1], sy['conti']['ct_s3out'][1]):
                errs.append(f'{e}: GP_S3OUTP / ct_s3out differ from its syms')
        for slot, ptr, want in ((3, STUB, 1), (3, 0, 0), (4, STUB, 0)):
            n, bal = _run(img1, img2, m.start(), m.end(), (ko_slot, slot), ptr_at, ptr)
            if n != want or not bal:
                errs.append(f'{e}: KO_SLOT {slot} ptr {ptr:#x}: {n} calls (want {want}), esp balanced {bal}')
        ok += 1
    if errs:
        return False, '; '.join(errs[:6])
    return True, (f'{os.path.basename(rel)}: gp_install slot-3 hook -> ct_s3out in {ok}/8 exes; Unicorn: slot 3 calls '
                  f'it once, the null twin (no conti) and slot 4 never')


if __name__ == '__main__':
    print(test_gp_s3out())
