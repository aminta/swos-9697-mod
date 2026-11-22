"""4.3 option C, the UX rows through the season roll and the load check (MC 21/11 audit A3 + E3).
(1) the REAL season-ring fragment of uefacoef (.kxr: each UX row's points go to history word `ring`, the points reset) run in Unicorn: every ext
row rolls, other words and the neighbours stay, registers preserved. (2) the REAL uc_chk (via test_extuefa's machine, W_LPW stubbed true): a
valid block is left alone; an ext history word past KHMAX re-seeds the block (UX zeroed, club seed back); red twin assembled WITHOUT XN does
not see the corrupt UX word (the check is blind to the ext rows)."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', '..')))
sys.path.insert(0, HERE)
import nasmcave  # noqa: E402
import uefacoef as U  # noqa: E402
import test_extuefa as T  # noqa: E402
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32  # noqa: E402
from unicorn.x86_const import UC_X86_REG_EBX, UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP  # noqa: E402

ORG, UXB = 0x10000, 0x310000


def _frag():
    m = re.search(r'    push eax\n    push ecx\n    push edx\n    mov edx, UXB\n    mov ecx, XN\n\.kxr:.*?    pop eax\n', U.ASM, re.S)
    assert m
    return m.group(0)


def test_season_roll():
    src = _frag()
    xn = 6
    code = nasmcave._nasm(src, ORG, {'UXB': (0, UXB), 'XN': (0, xn)}, {1: 0, 2: 0, 3: 0, 4: 0}, 1)
    errs = []
    for ring in range(5):
        mu = Uc(UC_ARCH_X86, UC_MODE_32)
        mu.mem_map(0, 0x400000)
        mu.mem_write(ORG, code)
        rows = b''.join(struct.pack('<6H', 100 + r, 1, 2, 3, 4, 5) for r in range(xn)) + b'\xAA' * 12    # a guard row past XN
        mu.mem_write(UXB, rows)
        mu.reg_write(UC_X86_REG_EBX, ring)
        mu.reg_write(UC_X86_REG_ESP, 0x3F0000)
        for reg, v in ((UC_X86_REG_EAX, 0x11111111), (UC_X86_REG_ECX, 0x22222222), (UC_X86_REG_EDX, 0x33333333)):
            mu.reg_write(reg, v)
        mu.emu_start(ORG, ORG + len(code), count=10000)
        for r in range(xn):
            w = list(struct.unpack('<6H', bytes(mu.mem_read(UXB + 12 * r, 12))))
            want = [0, 1, 2, 3, 4, 5]
            want[1 + ring] = 100 + r
            if w != want:
                errs.append(f'ring {ring} row {r}: {w} != {want}')
        if bytes(mu.mem_read(UXB + 12 * xn, 12)) != b'\xAA' * 12:
            errs.append('guard row past XN written')
        if (mu.reg_read(UC_X86_REG_EAX), mu.reg_read(UC_X86_REG_ECX), mu.reg_read(UC_X86_REG_EDX)) != (0x11111111, 0x22222222, 0x33333333):
            errs.append('registers not preserved')
    return not errs, '; '.join(errs[:3]) or f'{xn} ext rows roll into history word ring (5 positions), points reset, guard row and registers intact'


def _chk_machine(ext):
    mu, lab = T._machine(ext)
    mu.mem_write(0x100, b'\x31\xc0\xc3')                      # W_LPW stub: xor eax, eax; ret (ZF = 1: a league-phase world)
    base = T.CB
    mu.mem_write(base + U.MARK, struct.pack('<H', 0x4355))
    return mu, lab


def test_uc_chk_ext():
    errs = []
    mu, lab = _chk_machine(True)
    T._call(mu, lab, 'uc_init')                              # a clean block with the club seed
    mu.mem_write(T.CB + U.MARK, struct.pack('<H', 0x4355))
    seed = bytes(mu.mem_read(T.UXB, T.XN * 12))
    T._call(mu, lab, 'uc_chk')
    if bytes(mu.mem_read(T.UXB, T.XN * 12)) != seed:
        errs.append('a valid block was re-seeded')
    mu.mem_write(T.UXB + 9 * 12 + 2 + 2 * 3, struct.pack('<H', 0xFFFF))      # ext row 9, history word 3: past KHMAX (50000)
    T._call(mu, lab, 'uc_chk')
    if struct.unpack('<H', bytes(mu.mem_read(T.UXB + 9 * 12 + 2 + 2 * 3, 2)))[0] == 0xFFFF:
        errs.append('a corrupt ext history word was not caught')
    return not errs, '; '.join(errs) or 'uc_chk: valid UX untouched, corrupt ext history word re-seeds the block'


def test_red_twin_chk_no_ext():
    mu, lab = _chk_machine(False)
    T._call(mu, lab, 'uc_init')
    mu.mem_write(T.CB + U.MARK, struct.pack('<H', 0x4355))
    mu.mem_write(T.UXB + 9 * 12 + 2 + 2 * 3, struct.pack('<H', 0xFFFF))
    T._call(mu, lab, 'uc_chk')
    kept = struct.unpack('<H', bytes(mu.mem_read(T.UXB + 9 * 12 + 2 + 2 * 3, 2)))[0] == 0xFFFF
    return kept, 'twin (no XN): the corrupt ext word is invisible to uc_chk (nothing re-seeded)'
