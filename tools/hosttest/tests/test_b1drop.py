"""4.3 b1 (Marco 09/11): b1drop.b1_pick trimmed from 156 B to <= 128 B (MC 29/11: ONE code identical in the four languages
must fit the DE longtable page tail after alignment). Under Unicorn: the 4.2 code (OLD_ASM, the oracle, verbatim) and
the trimmed one run on the same random buyer records and must end the same: the same exit (AFTER with D1 / A3, or the
game's scan: RESUME), the same D1 word and A3, every register and the table as the game's scan expects them. The
records: lineups that are permutations (also with keeper counts 0..4), plus broken ones (a lineup byte >= 16, a repeated
place); values with ties and 0 / 255; ours a keeper or not. Red twin: a one-line change of the trimmed code (the keeper
rule 3 -> 4) must make the comparison fail. A third check: the b1_expect rule of the harness (swostest) on valid
lineups."""
import os
import random
import struct
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
import b1drop  # noqa: E402
import nasmcave  # noqa: E402

OLD_ASM = r"""
b1_pick:                                ; cseg_561C0's `mov esi, [A5]`: the scan's start
    pushad
    mov esi, [A4_]                      ; the buyer's record (players at +4Ch, 26h each)
    mov edi, [A2_]                      ; our player (the same layout)
    mov bl, [edi + 66h]
    shr bl, 5                           ; his position (0 = goalkeeper)
    xor ecx, ecx
    xor edx, edx
.gk:
    imul eax, edx, 26h
    test byte [esi + eax + 66h], 0E0h
    jnz .gk_next
    inc ecx                             ; the buyer's goalkeepers
.gk_next:
    inc edx
    cmp edx, 16
    jb .gk
    test bl, bl
    jz .gk_ok                           ; (ours is a goalkeeper: any bench keeper may go)
    cmp ecx, 2
    ja .gk_ok
    mov cl, 0                           ; cl = 0: the reserve keeper stays
    jmp .scan
.gk_ok:
    mov cl, 1
.scan:
    mov ebp, -1                         ; the place chosen so far (bh its value)
    mov edx, 11
.slot:
    movzx eax, byte [esi + 3Ch + edx]   ; the lineup: slot -> place
    cmp eax, 16
    jae .next
    imul edi, eax, 26h
    add edi, esi
    test byte [edi + 66h], 0E0h
    jnz .field
    test cl, cl
    jz .next
.field:
    mov ch, [edi + 6Ch]                 ; the value
    test ebp, ebp
    js .take
    cmp ch, bh
    ja .next
    jb .take
    cmp eax, ebp
    jb .next
.take:
    mov ebp, eax
    mov bh, ch
.next:
    inc edx
    cmp edx, 16
    jb .slot
    test ebp, ebp
    js .game
    mov [D1_], bp
    imul eax, ebp, 26h
    add eax, esi
    mov [A3_], eax
    popad
    jmp AFTER
.game:
    popad
    mov esi, [A5_]
    jmp RESUME
"""

TAB, OURS, REC, AFTER, RESUME, ORG = 0x40000, 0x42000, 0x44000, 0x1000, 0x1100, 0x20000
A5 = TAB + 0x80                         # the saved-register table: A5 at TAB+0x80, A4 = -4, A3 = -8, A2 = -12, D1 = -48
SYM = {'A5_': (2, A5), 'A4_': (2, A5 - 4), 'A3_': (2, A5 - 8), 'A2_': (2, A5 - 12), 'D1_': (2, A5 - 48),
       'AFTER': (1, AFTER), 'RESUME': (1, RESUME)}


def _code(asm):
    code, fix, rel = nasmcave.assemble_obj(asm, ORG, SYM, 3)     # (every base 0: the flat test memory)
    return code


def _machine():
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    uc = Uc(UC_ARCH_X86, UC_MODE_32)
    uc.mem_map(0, 0x100000)
    return uc


def _rec(rng, kind):
    """(record bytes 684, ours 38 B): 16 players at +4Ch (38 B), the lineup at +3Ch (16 B)."""
    r = bytearray(rng.randrange(256) for _ in range(684))
    nk = rng.choice([0, 1, 2, 2, 3, 4])
    pos = [0] * nk + [rng.choice([1, 2, 3]) for _ in range(16 - nk)]
    rng.shuffle(pos)
    vals = [rng.choice([0, 1, 5, 5, 9, 9, 200, 255, rng.randrange(256)]) for _ in range(16)]
    for k in range(16):
        b = 0x4C + 38 * k
        r[b + 26] = pos[k] << 5 | rng.randrange(32)
        r[b + 32] = vals[k]
    lu = list(range(16))
    rng.shuffle(lu)
    if kind == 1:                                   # broken: a byte >= 16 and a repeated place
        for _ in range(rng.choice([1, 2, 4])):
            lu[rng.randrange(16)] = rng.choice([16, 17, 40, 255, rng.randrange(16)])
    if kind == 3:                                   # no candidate: the whole bench out of range / the reserve keepers only
        for s_ in range(11, 16):
            lu[s_] = rng.choice([16, 99, 255])
    elif kind == 4:                                 # the bench = keepers only (kept when the 16 hold <= 2 and ours is not one)
        ks = [k for k in range(16) if r[0x4C + 38 * k + 26] >> 5 == 0]
        others = [k for k in range(16) if k not in ks]
        lu = others[:11 - 0] + ks + others[11:]
        lu = (lu + [k for k in range(16) if k not in lu])[:16]
        lu[11:16] = (ks + [255] * 5)[:5]
    r[0x3C:0x4C] = bytes(lu)
    ours = bytearray(rng.randrange(256) for _ in range(38))
    ours[26] = rng.choice([0, 1, 2, 3]) << 5 | rng.randrange(32)
    return bytes(r), bytes(ours)


def _run(code, rec, ours, seed):
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                                   UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)
    uc = _machine()
    rng = random.Random(seed)
    uc.mem_write(ORG, code)
    uc.mem_write(REC, rec)
    uc.mem_write(OURS + 0x4C, ours)                 # (A2: a record-relative pointer: the player at +4Ch, position at +66h)
    uc.mem_write(TAB, bytes(rng.randrange(256) for _ in range(0x100)))
    uc.mem_write(A5, struct.pack('<I', 0xDEAD0000 + rng.randrange(0x10000)))        # A5 (the game's own scan start)
    uc.mem_write(A5 - 4, struct.pack('<I', REC))
    uc.mem_write(A5 - 12, struct.pack('<I', OURS))
    sp = 0x80000
    uc.reg_write(UC_X86_REG_ESP, sp)
    regs = {}
    for n, r in (('eax', UC_X86_REG_EAX), ('ebx', UC_X86_REG_EBX), ('ecx', UC_X86_REG_ECX), ('edx', UC_X86_REG_EDX),
                 ('esi', UC_X86_REG_ESI), ('edi', UC_X86_REG_EDI), ('ebp', UC_X86_REG_EBP)):
        regs[n] = rng.getrandbits(32)
        uc.reg_write(r, regs[n])
    out = {}

    def hook(uc, addr, size, ud):
        if addr in (AFTER, RESUME):
            out['exit'] = addr
            out['regs'] = [uc.reg_read(r) for r in (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
                                                    UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP)]
            uc.emu_stop()
    uc.hook_add(UC_HOOK_CODE, hook, begin=0, end=0x2000)
    uc.emu_start(ORG, 0, count=20000)
    assert 'exit' in out, 'no exit reached'
    return (out['exit'], bytes(uc.mem_read(A5 - 48, 4)), bytes(uc.mem_read(A5 - 8, 4)), tuple(out['regs']),
            bytes(uc.mem_read(TAB, 0x100)))


def _expect(rec, ours):
    pl = lambda k: rec[0x4C + 38 * k:0x4C + 38 * (k + 1)]
    pos_in = ours[26] >> 5
    gks = sum(1 for k in range(16) if pl(k)[26] >> 5 == 0)
    best = None
    for k in rec[0x3C + 11:0x4C]:
        if k > 15 or (pl(k)[26] >> 5 == 0 and pos_in != 0 and gks <= 2):
            continue
        if best is None or pl(k)[32] < pl(best)[32] or (pl(k)[32] == pl(best)[32] and k > best):
            best = k
    return best


def test_b1_trim_equal():
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn (internal/hosttest/.venv/bin/python)'
    new, old = _code(b1drop.ASM), _code(OLD_ASM)
    if len(new) > 128:
        return False, f'the trimmed code is {len(new)} B (> 128)'
    rng = random.Random(0xB1)
    bad, game, taken = [], 0, 0
    for i in range(3000):
        rec, ours = _rec(rng, [0, 0, 1, 3, 4][i % 5])
        a, b = _run(old, rec, ours, i), _run(new, rec, ours, i)
        if a != b:
            bad.append(f'case {i}: 4.2 {a[0]:#x} D1 {a[1].hex()} A3 {a[2].hex()}, trimmed {b[0]:#x} D1 {b[1].hex()} A3 {b[2].hex()}')
            if len(bad) > 3:
                break
        if a[0] == RESUME:
            game += 1
        else:
            taken += 1
        if [0, 0, 1, 3, 4][i % 5] in (0, 4):         # valid lineups: the harness's b1_expect
            want = _expect(rec, ours)
            got = (struct.unpack('<H', b[1][:2])[0] if b[0] == AFTER else None)
            if got != want:
                bad.append(f'case {i}: b1_expect {want}, code {got}')
    if bad:
        return False, '; '.join(bad[:4])
    return True, f'3000 random records (two fifths with broken lineups / no candidate / reserve keepers only): the trimmed {len(new)} B code = the 4.2 {len(old)} B ' \
                 f'code on every register / D1 / A3 / exit ({taken} picks, {game} game scans), = b1_expect on valid lineups'


def test_b1_trim_red():
    """Red twin: the keeper rule changed (4 keepers instead of 3) must be caught by the same comparison."""
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn'
    bad_asm = b1drop.ASM.replace('    cmp cl, 3\n    jb .next', '    cmp cl, 4\n    jb .next', 1)
    assert bad_asm != b1drop.ASM
    old, bad = _code(OLD_ASM), _code(bad_asm)
    rng = random.Random(0xB1)
    for i in range(3000):
        rec, ours = _rec(rng, [0, 4][i % 2])
        if _run(old, rec, ours, i) != _run(bad, rec, ours, i):
            return True, f'the mutated keeper rule differs from the 4.2 code at case {i} (the twin catches it)'
    return False, 'the mutated code was NOT caught in 3000 cases'
