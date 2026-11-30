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
    mov ebx, A5_                        ; the saved-register table (4.3: one base, [ebx-4] = A4 ...: 125 B, was 156)
    mov esi, [ebx - 4]                  ; the buyer's record (players at +4Ch, 26h each)
    mov edi, [ebx - 12]                 ; our player (the same layout)
    cmp byte [edi + 66h], 20h           ; (position 0 = goalkeeper: the byte's top 3 bits are 0)
    sbb ecx, ecx
    and cl, 3                           ; cl = 3 if ours is a keeper, else 0
    lea eax, [esi + 66h]
    push 16
    pop edx
.gk:
    cmp byte [eax], 20h
    adc ecx, 0                          ; + the buyer's goalkeepers
    add eax, 26h
    dec edx
    jnz .gk
    mov dl, 11                          ; cl >= 3: ours is a keeper or the buyer has 3+: any bench keeper may go;
    or ebp, -1                          ; else the reserve keeper stays. ebp = the best key so far (-1: none)
.slot:
    movzx eax, byte [esi + 3Ch + edx]   ; the lineup: slot -> place
    cmp al, 16
    jae .next
    imul edi, eax, 26h
    add edi, esi
    cmp byte [edi + 66h], 20h
    jae .field                          ; (a field player)
    cmp cl, 3
    jb .next                            ; (the reserve keeper)
.field:
    mov ah, [edi + 6Ch]                 ; the key = ~value << 8 | place: the maximum = the lowest value, a tie: the
    not ah                              ; higher place (the game's own tie rule)
    cmp eax, ebp
    jle .next
    mov ebp, eax
.next:
    inc edx
    cmp dl, 16
    jb .slot
    test ebp, ebp
    js .game
    mov eax, ebp
    movzx eax, al                       ; the place
    mov [ebx - 48], ax                  ; D1
    imul eax, eax, 26h
    add eax, esi
    mov [ebx - 8], eax                  ; A3
    popad
    jmp AFTER
.game:
    mov esi, [ebx]                      ; no candidate: the game's scan (its first instruction, run here)
    mov [esp + 4], esi                  ; (pushad's esi slot)
    popad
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


def patch(p, at, room_end=0xE000 + 0x1000):
    """b1_pick at obj3:at; returns its end."""
    s = sites(p)
    o, a5 = s['A5']                     # (D0..D7, A0..A6: consecutive dwords - sacups.regs)
    sym = {'A5_': s['A5'], 'A4_': s['A4'], 'A3_': (o, a5 - 8), 'A2_': (o, a5 - 12), 'D1_': (o, a5 - 48),
           'AFTER': (1, s['after']), 'RESUME': (1, s['scan'] + 6)}
    at = (at + 15) & ~15
    code, fix, rel = nasmcave.assemble_obj(ASM, at, sym, 3)
    assert len(code) <= 128, ('b1: the code must fit the DE longtable page tail after alignment (MC 29/11)', len(code))
    assert at + len(code) <= room_end, (f'b1: {len(code)} B do not fit: obj3 page tail {room_end - at} B left', hex(at))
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
