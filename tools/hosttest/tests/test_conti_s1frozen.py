"""4.3 (MC 27/11): the obj4 blocks old saves read are frozen as shipped since REL411 (conti.S1_FROZEN): CT_RK (the
ranking parse() reads on every run, replays included), CT_S1R0 / CT_S1H0 (the 4.1 build's season-1 lists + 2027
winners, a 4.1 season-1 save's edition). A release dir's 8 exes (HOSTTEST_REL, default c/REL42 = the shipped 4.2):
read back at swreg.CONTI4_AT in the order d4_patch writes them (each 4-aligned), every block's sha1 = the pin.
Red twin: each block with one byte changed must be refused by conti.s1_frozen (the check d4_patch asserts at build).
Note: le.obj_bytes counts objects from 1 (obj_bytes(4) = obj4)."""
import os
import struct
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
import conti  # noqa: E402
import swreg  # noqa: E402
from le import LE  # noqa: E402

EXES = ('SWOS/ITALIAN.EXE', 'SWOS/ENGLISH.EXE', 'SWOS/FRENCH.EXE', 'SWOS/GERMAN.EXE',
        'gog/ITALIAN.EXE', 'gog/ENGLISH.EXE', 'gog/FRENCH.EXE', 'gog/GERMAN.EXE')
LEN = {'CT_S1R0': 376, 'CT_S1H0': 96}           # (as shipped since REL411; CT_RK: its own count)


def blocks(o4):
    at, out = swreg.CONTI4_AT, {}
    for sym in ('CT_RK', 'CT_S1R0', 'CT_S1H0'):
        n = 2 + 4 * struct.unpack_from('<H', o4, at)[0] if sym == 'CT_RK' else LEN[sym]
        out[sym] = bytes(o4[at:at + n])
        at = (at + n + 3) & ~3
    return out


def test_conti_s1frozen():
    main = os.path.normpath(os.path.join(TOOLS, '..'))
    rel = os.environ.get('HOSTTEST_REL') or os.path.join(os.path.expanduser('~'), 'swos-mod', 'c', 'REL42')
    if not os.path.isdir(rel):
        rel = os.path.join(main, 'c', os.path.basename(rel))
    if not all(os.path.isfile(os.path.join(rel, e)) for e in EXES):
        return True, f'SKIP: no release dir with 8 exes at {rel} (HOSTTEST_REL)'
    errs, red = [], 0
    for e in EXES:
        b = blocks(LE(open(os.path.join(rel, e), 'rb').read()).obj_bytes(4))
        for sym, data in b.items():
            bad = conti.s1_frozen(sym, data)
            if bad:
                errs.append(f'{e} {bad}')
            poked = bytearray(data)
            poked[len(poked) // 2] ^= 1                 # (red twin: one byte changed)
            if conti.s1_frozen(sym, bytes(poked)):
                red += 1
            else:
                errs.append(f'{e} {sym}: one byte changed and still accepted')
    if errs:
        return False, '; '.join(errs[:6])
    return True, (f'{os.path.basename(rel)}: CT_RK / CT_S1R0 / CT_S1H0 = the REL411 pins in all 8 exes; '
                  f'red twin refused {red}/{3 * len(EXES)}')


if __name__ == '__main__':
    print(test_conti_s1frozen())
