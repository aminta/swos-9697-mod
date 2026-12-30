"""4.3.1 (Francesco, a 4.3 career: MARCUS RASHFORD bought from MAN UTD = the game left to DOS; MC 6408 / 6409): the CPU club's replacement player and an empty average.

cseg_567B5 (called by cseg_56615 after a player leaves a CPU club) rates the man who takes his place: the integer mean of the price byte of the club's 16 players OF THE SAME
POSITION, / 3 (0..15, then -1..+2 at random). In the original the man bought is always one of those 16, so the count is never 0. A reserve (XTRA) is not: where none of the
16 has his position the `div word ptr D3` divides by 0 (DOS/4GW exception 00h at cseg_567B5, 149 reserves in 71 clubs of the 4.3 world).

The fix: `mov dx, word ptr D2+2` + `div word ptr D3` (14 B) become `call cv_div` + nops; with a count of 0 the mean is the bought player's own price (A3's record, +6Ch), count 1. Nothing else
changes: with a count the same two instructions run, the random number is drawn as before (same seed, same player).
CAVG0_NONFIX=1: not linked (the red twin)."""
import os
import re
import struct

import nasmcave

ASM = r"""
cv_div:                                 ; replaces `mov dx, D2+2 / div word ptr D3` (ax = D2's low word = the sum)
    cmp word [D3], 0
    jne .d
    push esi
    mov esi, [A3]                       ; the record being rewritten: its price byte is still the bought man's
    movzx ax, byte [esi + 6Ch]
    pop esi
    mov word [D3], 1
.d:
    mov dx, [D2HI]
    div word [D3]
    ret
"""
LABELS = {}


def patch(p, at, obj=4):
    """Code at obj:at (16-aligned; patch.py: obj4's CAVG band); returns its end. Not linked with CAVG0_NONFIX=1."""
    if os.environ.get('CAVG0_NONFIX') == '1':
        print('exe: cavg0 not linked (CAVG0_NONFIX): a reserve with no player of his position among the club\'s 16 divides by 0')
        return at
    d1 = p.le.obj_bytes(1)
    m = [x for x in re.finditer(rb'\x66\xA1....\x66\x8B\x15....\x66\xF7\x35....\x66\xA3....\x66\x89\x15....\x66\xA1....\x98\xA3....\x66\xA1....\x66\x8B\x15....\x66\xBB\x03\x00\x66\xF7\xF3', d1, re.S)]     # (the mean, then / 3)
    assert len(m) == 1, ('cavg0: the division', [hex(x.start()) for x in m])
    site = m[0].start() + 6
    a3 = [x for x in re.finditer(rb'\x8B\x35(....)\x8A\x46\x66\xA2', d1[site - 0x110:site], re.S)]
    assert len(a3) >= 1, 'cavg0: A3 (the record) not found'
    d2hi, d3 = p.target(1, site + 3), p.target(1, site + 10)
    rec = p.target(1, site - 0x110 + a3[0].start() + 2)
    assert bytes(p.get(1, site, 14)) == bytes(d1[site:site + 14]), 'cavg0: the site is already patched'
    at = (at + 15) & ~15
    code, cfix = nasmcave.assemble(ASM, at, {'D3': d3, 'D2HI': d2hi, 'A3': rec})
    assert not any(p.get(obj, at, len(code))), 'cavg0: room not free'
    p.put(obj, at, code)
    for o, t_obj, t_off in cfix:
        p.add_ptr(obj, at + o, t_obj, t_off)
    p.remove(1, site + 3)
    p.remove(1, site + 10)
    p.put(1, site, b'\xE8\x00\x00\x00\x00' + b'\x90' * 9)
    p.add_rel(1, site + 1, obj, at)
    LABELS.update(site=site, at=at, size=len(code), d2hi=d2hi, d3=d3, rec=rec)
    print(f'exe: replacement player\'s mean with no player of that position among the 16 = the bought man\'s price: cseg_567B5 obj1+{site:#x} -> obj{obj}+{at:#x} ({len(code)} B)')
    return at + len(code)
