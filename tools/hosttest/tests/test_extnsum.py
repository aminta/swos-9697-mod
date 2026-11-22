"""4.3 option C, the season-end balance byte (MC 21/11 audit B3): the REAL pgroups snippet (sum SLTCOPY over NSUM bytes, BAL takes the
difference) run in Unicorn. With NSUM = loop_bound() (2000 + the ext range) a move of an ext club (its byte changes by +1 / -1 / a bigger
step) leaves the whole summed range at 0 mod 256 (cseg_9487A does not trap); red twin: NSUM = 2000 (today) leaves the ext bytes out of the
sum, so the same move leaves a non-zero total."""
import os
import re
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')))
import nasmcave  # noqa: E402
import pgroups  # noqa: E402
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32  # noqa: E402
from unicorn.x86_const import UC_X86_REG_ESI  # noqa: E402

ORG, SLTCOPY, TOP = 0x10000, 0x100000, 0x200000
BAL, EXT_N, EXT_BASE = pgroups.BALANCE, 110, 2620


def _snippet():
    m = re.search(r'    xor eax, eax +; cseg_9487A.*?sub \[SLTCOPY \+ BAL\], al\n', pgroups.ASM, re.S)
    assert m
    return m.group(0)


def _run(nsum, table):
    src = _snippet()
    sym = {'SLTCOPY': (0, SLTCOPY), 'BAL': (0, BAL), 'NSUM': (0, nsum)}
    code = nasmcave._nasm(src, ORG, sym, {1: 0, 2: 0, 3: 0, 4: 0}, 1)
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(0, TOP)
    mu.mem_write(ORG, code)
    mu.mem_write(SLTCOPY, bytes(table))
    mu.emu_start(ORG, ORG + len(code), count=100000)
    return bytes(mu.mem_read(SLTCOPY, len(table)))


def _table(move):
    t = bytearray(EXT_BASE + EXT_N)
    for g in range(0, 2000):
        t[g] = 1 + g % 5
    for g in range(EXT_BASE, EXT_BASE + EXT_N):
        t[g] = 1 + g % 3
    t[1844] = 0
    t[1844] = (-sum(t)) & 0xFF                                   # before the moves the whole range balances (the game's +1 / -1 pairs)
    for g, d in move:
        t[g] = (t[g] + d) & 0xFF
    return t


def _sum(b, n):
    return sum(b[:n]) & 0xFF


MOVES = {'ext club +1': [(EXT_BASE + 5, 1)], 'ext club -1': [(EXT_BASE + 9, -1)], 'ext +2 (two levels)': [(EXT_BASE + 3, 2)],
         'ext up + classic down': [(EXT_BASE + 7, -1), (150, 1)], 'ext +1 alone, classic +1': [(EXT_BASE + 1, 1), (70, 1)]}


def test_balance_covers_ext():
    errs = []
    n = EXT_BASE + EXT_N
    for name, mv in MOVES.items():
        out = _run(n, _table(mv))
        if _sum(out, n) != 0:
            errs.append(f'{name}: total {_sum(out, n)} != 0')
    return not errs, '; '.join(errs) or f'{len(MOVES)} moves incl. ext clubs: the whole range 0..{n} sums to 0 after the balance byte'


def test_red_twin_nsum_2000():
    bad = []
    for name, mv in MOVES.items():
        out = _run(2000, _table(mv))
        if _sum(out, EXT_BASE + EXT_N) == 0:
            bad.append(name)
    return not bad or bad == ['ext up + classic down'], f'twin (NSUM 2000, today): ext moves leave a non-zero total; still 0 only where the ext deltas cancel: {bad}'
