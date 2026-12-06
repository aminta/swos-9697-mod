"""4.3 row 122 (MC 27/11, the nx = FFFFh condition): gplay's gp_install reaches the KO_SLOT 3 .free path - and so the
ct_s3out hook - only when gp_s3busy finds no slot-3 day after the current calendar entry. That is why ct_s3out may pass
nx = FFFFh ("none left") to conti.c ct_gamein: the cursor can still be on the final's own entry (ct_gscan would return its
round, refused as "its other leg"), but no later day of the contest exists.
The release exe (ITALIAN of HOSTTEST_REL, default the newest c/REL43*, with its syms) relocated into Unicorn; gp_install run
from its entry with ko 0 built (GP_BUILT 1) for slot 3, GP_S3OUTP = a stub, a hand-made career calendar (CAL: slot,
length per entry; CAL_CUR the current entry):
- the current entry slot 3 (the final), the later ones other slots -> the stub called (the hook reached);
- red twin: a later slot-3 entry -> no stub call; the run reaches t2_defer (the ko waits, gplay.c), as gp_s3busy rules."""
import glob
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(HERE, '..'))

B1, B2, B3, B4 = 0x100000, 0x400000, 0xD00000, 0xE00000
STUB, SENT, STACK = 0x1E10000, 0x1E10010, 0x1EF0000


def _rel():
    r = os.environ.get('HOSTTEST_REL')
    if r:
        return r
    c = os.path.join(os.path.expanduser('~'), 'swos-mod', 'c')
    d = sorted(glob.glob(os.path.join(c, 'REL43*')), key=os.path.getmtime)
    return d[-1] if d else os.path.join(c, 'REL43')


def _ko0(img1, at):
    """gp_install's `imul esi, ebx, KO_SIZE / add esi, GP_ST + ST_KO / ... mov al, [esi + KO_SLOT]`: ko 0's address, KO_SLOT"""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    ko = slot = None
    for i in Cs(CS_ARCH_X86, CS_MODE_32).disasm(img1[at:at + 120], B1 + at):
        if i.mnemonic == 'add' and i.op_str.startswith('esi, ') and ko is None:
            ko = int(i.op_str.split(', ')[1], 16)
        if i.mnemonic == 'mov' and i.op_str.startswith('al, byte ptr [esi + ') and slot is None:
            slot = int(i.op_str.split('+ ')[1].rstrip(']'), 16)
    return ko, slot


def _run(img, syms, cal):
    import emu
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_ESP
    img1, img2, img3, img4 = img
    g = syms['gplay']
    at = lambda s: (B2 if s[0] == 2 else B1) + s[1]
    from unicorn.x86_const import UC_X86_REG_GDTR, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS
    uc = Uc(UC_ARCH_X86, UC_MODE_32)
    uc.mem_map(0, 0x2000000)
    uc.mem_map(emu.GDT_AT, 0x100000)                    # (the game's flat selectors, as emu.Machine: push ds / pop es)
    gdt = bytearray(8 * 64)
    gdt[emu.CODE_SEL:emu.CODE_SEL + 8] = emu._desc(0, 0xFFFFF, 0x9A)
    gdt[emu.DATA_SEL:emu.DATA_SEL + 8] = emu._desc(0, 0xFFFFF, 0x92)
    uc.mem_write(emu.GDT_AT, bytes(gdt))
    uc.reg_write(UC_X86_REG_GDTR, (0, emu.GDT_AT, len(gdt) - 1, 0))
    for r in (UC_X86_REG_SS, UC_X86_REG_DS, UC_X86_REG_ES):
        uc.reg_write(r, emu.DATA_SEL)
    uc.reg_write(UC_X86_REG_CS, emu.CODE_SEL)
    for base, im in ((B1, img1), (B2, img2), (B3, img3), (B4, img4)):
        if im:
            uc.mem_write(base, im)
    ko, slot = _ko0(img1, g['gp_install'][1])
    uc.mem_write(ko + slot, b'\x03')
    uc.mem_write(at(g['GP_BUILT']), struct.pack('<I', 1))
    uc.mem_write(at(g['GP_S3OUTP']), struct.pack('<I', STUB))
    uc.mem_write(STUB, b'\xc3')
    c = at(g['CAL'])
    uc.mem_write(c - 4, struct.pack('<HH', len(cal), 0))
    o = 0
    for s in cal:                                       # (an entry: slot, 0, length 8, ...)
        uc.mem_write(c + o, bytes([s, 0]) + struct.pack('<H', 8) + b'\x00\x01\x00\x00')
        o += 8
    uc.mem_write(c + o, b'\x00\x00\x00\x00')            # (length 0: the end)
    uc.mem_write(at(g['CAL_CUR']), struct.pack('<H', 0))
    seen = []

    def code(u, a, s, d):
        seen.append(a)
        u.emu_stop()
    t2d = struct.unpack_from('<I', img1, g['GPCT_t2_defer'][1])[0]   # (gp_install: call [GPCT_t2_defer] -> obj3's t2_defer)
    for a in (STUB, t2d, SENT):
        uc.hook_add(UC_HOOK_CODE, code, begin=a, end=a)
    uc.mem_write(STACK, struct.pack('<I', SENT))
    uc.reg_write(UC_X86_REG_ESP, STACK)
    uc.emu_start(at(g['gp_install']), SENT, count=200000)
    return 'hook' if STUB in seen else 't2_defer' if t2d in seen else 'ret' if SENT in seen else 'none'


def test_gp_s3free():
    try:
        import capstone  # noqa: F401
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn / capstone (run through tools/hosttest/run.py: the venv)'
    import emu
    rel = _rel()
    exe = os.path.join(rel, 'SWOS', 'ITALIAN.EXE')
    sy = next((f for f in (os.path.join(rel, 'ITALIAN.syms.json'), os.path.join(rel, 'SWOS', 'ITALIAN.syms.json')) if os.path.isfile(f)), '')
    #   (43-s3tests, MC 646: buildrel's RELSYMS step writes the sidecar at the REL top, never inside SWOS/; older dirs had it in SWOS/)
    if not (os.path.isfile(exe) and os.path.isfile(sy)):
        return True, f'SKIP: no ITALIAN.EXE + its syms at {rel} (HOSTTEST_REL)'
    syms = json.load(open(sy))
    if 'GP_S3OUTP' not in syms.get('gplay', {}):
        return True, f'SKIP: {os.path.basename(rel)} has no GP_S3OUTP (a pre-4.3 build)'
    img1, img2, le = emu.relocate(exe, B1, B2, B3, B4)
    img = (img1, img2, le.img3, le.img4)
    green = _run(img, syms, [3, 2, 1])                  # the final (current) in slot 3, then other slots
    red = _run(img, syms, [3, 2, 3])                    # a later slot-3 day
    ok = green == 'hook' and red == 't2_defer'
    return ok, (f'{os.path.basename(rel)} ITALIAN gp_install, ko 0 for slot 3: no later slot-3 day -> {green} (want hook); '
                f'red twin, a later slot-3 day -> {red} (want t2_defer: the ko waits, ct_s3out not called)')


if __name__ == '__main__':
    print(test_gp_s3free())
