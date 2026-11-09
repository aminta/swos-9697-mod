"""4.2 (Marco 09/11, option b1 of internal/handoff/cpu-sell-overwrite.md): when a CPU club buys one of our players, the
player he replaces in its 16 is its least valuable BENCH player, never a starter.

cseg_56129 (our player sold to a CPU club) scans the buyer's 16-player record for a place: the first position of a
per-position preference list (dseg_17AB76[our player's position]) that the buyer has, and in it the cheapest player
(value byte +32; a tie: the last place) - a starter as often as not. Our player's 38 bytes go over that place
(AddCareerPoolPlayer keeps him there for the career), so the buyer lost a starter and fielded our player in his slot.
Here the scan's first instruction (cseg_561C0: `mov esi, [A5]`, 6 B) jumps to b1_pick:
  - the buyer's bench = the places its lineup (record bytes 60..75: slot -> place, mkseason auto_lineup) puts in
    slots 11..15; among them the lowest value, a tie: the higher place (the game's own tie rule);
  - a goalkeeper on the bench is skipped when the 16 hold only two (the starter + him) and our player is not a
    goalkeeper: the club keeps a reserve keeper;
  - D1 = the place, A3 = the record + place * 38 (the scan's own outputs), then on after the scan;
  - no candidate (a lineup byte out of 0..15 everywhere, or the only bench players skipped): the game's scan as before.
Every world, every exe; the record's lineup is not changed: our player takes the dropped bench player's slot. The
dropped player still vanishes (no free-agent pool: that is 4.3's CPU market). Code on obj3's longtable page tail (the
chain before it has little room left; TEST builds put sella there first: after it).
"""
import re
import struct

import nasmcave

LABELS = {}

ASM = r"""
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


def sites(p):
    """{'scan': cseg_561C0 (obj1), 'after': the code after the scan's `jz cseg_561C0`, 'A5', 'A4': (obj, off)}."""
    d1 = p.le.obj_bytes(1)
    m = [x for x in re.finditer(rb'\xa1(....)\xa3(....)\x8b\x35(....)\x8a\x06\xff\x05\3\xa2(....)\x0a\xc0\x0f\x88(....)',
                                d1, re.S)]
    m = [x for x in m if d1[x.end() + struct.unpack('<i', x.group(5))[0]:][:3] == b'\xcc\xeb\xfe']   # (int 3; jmp $)
    assert len(m) == 1, ('cseg_56129 scan', len(m))
    scan = m[0].start(3) - 2
    after = [scan + j.end() for j in re.finditer(rb'\x80\x3d....\xff\x0f\x84(....)', d1[scan:scan + 0x200], re.S)
             if j.end() + struct.unpack('<i', j.group(1))[0] == 0]
    assert len(after) == 1, ('the scan\'s end', after)
    assert bytes(p.get(1, scan, 6)) == d1[scan:scan + 6], f'b1drop: obj1+{scan:#x} already patched'
    a5, a4 = p.target(1, scan + 2), p.target(1, scan - 4)
    assert a4[0] == a5[0] and a4[1] == a5[1] - 4, (a4, a5)
    return {'scan': scan, 'after': after[0], 'A5': a5, 'A4': a4}


def patch(p, at):
    """b1_pick at obj3:at; returns its end."""
    s = sites(p)
    o, a5 = s['A5']                     # (D0..D7, A0..A6: consecutive dwords - sacups.regs)
    sym = {'A5_': s['A5'], 'A4_': s['A4'], 'A3_': (o, a5 - 8), 'A2_': (o, a5 - 12), 'D1_': (o, a5 - 48),
           'AFTER': (1, s['after']), 'RESUME': (1, s['scan'] + 6)}
    at = (at + 15) & ~15
    code, fix, rel = nasmcave.assemble_obj(ASM, at, sym, 3)
    lab = nasmcave.labels(ASM, at, sym)
    assert not any(p.get(3, at, len(code))), hex(at)
    p.put(3, at, code)
    for off, t_obj, t_off in fix:
        p.add_ptr(3, at + off, t_obj, t_off)
    for off, t_obj, t_off in rel:
        p.add_rel(3, at + off, t_obj, t_off)
    p.remove(1, s['scan'] + 2)
    p.branch(1, s['scan'], 0xE9, 3, lab['b1_pick'], 6)
    LABELS.update(lab)
    print(f'exe: CPU buyer drops its least valuable bench player: code obj3+{at:#x} ({len(code)} B), cseg_56129 scan '
          f'obj1+{s["scan"]:#x}')
    return at + len(code)
