"""4.3 option C, uefacoef's second base (UX rows of 12 B for the extension clubs, MC 21/11 audit A3 + E3): the REAL uefacoef ASM assembled with
the extension symbols (XN / XBASE / UXB) and run in Unicorn on a flat memory (uc_add, uc_init's club seeds, uc_kc), and without them.
Checks: an extension club's season points land in its UX row (never skipped); a seed fills its 5 history words; uc_kc sums them; the 2409..2619
NT range and numbers past the ext range stay skipped; the classic KPTS row is untouched. Red twin: the same code assembled WITHOUT XN (today's
`jae` skip) leaves the UX row 0."""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')))
import nasmcave  # noqa: E402
import uefacoef as U  # noqa: E402
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32  # noqa: E402
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EBX, UC_X86_REG_ESP, UC_X86_REG_EIP  # noqa: E402

ORG, CB, TCN, UXB, SEEDK, SEEDC, STACK = 0x10000, 0x100000, 0x300000, 0x310000, 0x320000, 0x321000, 0x3F0000
XBASE, XN = 2620, 110
SENT = 0x3FF000


def _syms(ext):
    U.layout()
    labels = set(re.findall(r'^([A-Za-z_][A-Za-z0-9_]*):', U.ASM, re.M))
    names = set(re.findall(r'\b([A-Z][A-Z0-9_]{1,})\b', U.ASM)) - labels
    sym = {n: (0, 1) for n in names if not n.startswith('SPLIT') and n not in ('WCUR', 'XN')}
    for n in ('CLN_BYTES', 'ELN_BYTES', 'UEN_BYTES', 'SEEDC_BYTES'):
        sym[n] = (0, 'db 0')
    for n in ('HOLD_CC', 'HOLD_CWC', 'HOLD_UEFA', 'A3R', 'A4R', 'D1R', 'D2R', 'WORK_CC', 'WORK_CWC', 'WORK_UEFA', 'DIY', 'DIYCOPY', 'LP_ORD'):
        sym[n] = (2, 0x200000)
    for n in ('W_LPW', 'W_REC', 'W_CUPS'):
        sym[n] = (1, 0x100)
    sym.update({'CB': (2, CB), 'TCN': (2, TCN), 'UC_SEEDK': (2, SEEDK), 'KPTS': (0, U.KPTS), 'KHIST': (0, U.KHIST), 'NG': (0, U.NG),
                'SIZE': (0, U.SIZE), 'KHMAX': (0, 50000), 'RING': (0, 2), 'DONE': (0, 3), 'MARK': (0, 0)})
    sym = {k: v for k, v in sym.items() if k not in labels}
    if ext:
        sym.update({'XN': (0, XN), 'XBASE': (0, XBASE), 'UXB': (2, UXB)})
    return sym


def _machine(ext):
    sym = _syms(ext)
    src = U.ASM
    code = nasmcave._nasm(src, ORG, sym, {1: 0, 2: 0, 3: 0, 4: 0}, 1)
    lab = nasmcave.labels(src, ORG, sym)
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(0, 0x400000)
    mu.mem_write(ORG, code)
    mu.mem_write(TCN + 2 * 7, struct.pack('<H', XBASE))          # file 7: global base 2620 (an ext file)
    mu.mem_write(TCN + 2 * 8, struct.pack('<H', 2409))           # file 8: an NT-range base (2409..2619: skipped)
    mu.mem_write(TCN + 2 * 9, struct.pack('<H', XBASE + XN))     # file 9: past the ext range (skipped)
    mu.mem_write(TCN + 2 * 3, struct.pack('<H', 100))            # file 3: a classic base
    mu.mem_write(SEEDK, struct.pack('<HH', 7 | 5 << 8, 11) + struct.pack('<I', 0))   # one seed: file 7 ordinal 5, 11 units, end
    mu.mem_write(SEEDC, b'\0')
    return mu, lab


def _call(mu, lab, name, **regs):
    mu.reg_write(UC_X86_REG_ESP, STACK)
    mu.mem_write(STACK, struct.pack('<I', SENT))
    for k, v in regs.items():
        mu.reg_write({'eax': UC_X86_REG_EAX, 'ecx': UC_X86_REG_ECX, 'ebx': UC_X86_REG_EBX}[k], v)
    mu.emu_start(lab[name], SENT, count=200000)
    return mu.reg_read(UC_X86_REG_EAX)


def _w(mu, a):
    return struct.unpack('<H', mu.mem_read(a, 2))[0]


def test_ext_rows():
    mu, lab = _machine(True)
    errs = []
    _call(mu, lab, 'uc_add', eax=7 | 5 << 8, ecx=9)              # ext club ordinal 5 -> global 2625 -> UX row 5
    _call(mu, lab, 'uc_add', eax=7 | 5 << 8, ecx=3)
    if _w(mu, UXB + 5 * 12) != 12:
        errs.append(f'UX points {_w(mu, UXB + 5 * 12)} != 12')
    for f, o in ((8, 4), (9, 0)):                                # NT range / past the ext range: skipped
        _call(mu, lab, 'uc_add', eax=f | o << 8, ecx=5)
    if any(mu.mem_read(UXB, XN * 12)[k] for k in range(XN * 12) if not 5 * 12 <= k < 5 * 12 + 2):
        errs.append('a skipped number wrote into UX')
    _call(mu, lab, 'uc_add', eax=3 | 2 << 8, ecx=4)              # classic club: KPTS row, UX untouched
    if _w(mu, CB + U.KPTS + 2 * 102) != 4:
        errs.append('classic KPTS row not written')
    _call(mu, lab, 'uc_init')                                    # zeroes UX, seeds the ext club: 5 words of 11
    if [_w(mu, UXB + 5 * 12 + 2 + 2 * r) for r in range(5)] != [11] * 5 or _w(mu, UXB + 5 * 12) != 0:
        errs.append('seed / zero')
    kc = _call(mu, lab, 'uc_kc', eax=7 | 5 << 8)
    if kc != 55:
        errs.append(f'uc_kc {kc} != 55 (5 x 11)')
    return not errs, '; '.join(errs) or 'ext club: points in UX row 5, seed 5 x 11, uc_kc 55; NT / past-range numbers skipped; KPTS row of a classic club untouched'


def test_red_twin_no_ext():
    mu, lab = _machine(False)
    _call(mu, lab, 'uc_add', eax=7 | 5 << 8, ecx=9)
    _call(mu, lab, 'uc_init')
    kc = _call(mu, lab, 'uc_kc', eax=7 | 5 << 8)
    got = bytes(mu.mem_read(UXB, XN * 12))
    return not any(got) and kc == 0, f'twin (no XN, today\'s skip): UX stays zero, uc_kc {kc} (the ext club is invisible)'
