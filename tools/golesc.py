"""4.3 (Davide 21/11, backlog-43 row 65): the career squad screen's GOL page (SQUADRA > GOL: the goals columns LEG / COP / EUR / TOT) shows the
ESCI button and ESC leaves it, as FIRE on the list does. The original game draws no button there (SelectGoals' cseg_116E8 hides entries 6, 8,
9, 10) and only FIRE / a click on the list (SquadOnSelect11) leaves it - ESC did nothing.
- SelectGoals' last `jmp DrawMenu` -> gol_esci: entry 9 (ESCI, the team page's) visible again, then DrawMenu (FIRE on it leaves the squad
  screen as on the team page; ESC / FIRE on the list go back to the team page);
- MenuProc's per-frame `call <MenuCheckControls or shirtedit's se_ctl>` -> gol_ctl: that call, then in the goals mode (the word SelectGoals sets,
  cleared by SquadOnSelect11 and SquadFinish) ESC (lastKey 1) = SquadOnSelect11 (the key is consumed).
Code in obj3 after squadnum (CONVENTIONS 23); the exe's 4 languages share the patterns (no text)."""
import re
import struct

import nasmcave

ASM = r"""
gol_ctl:                                ; MenuProc: replaces the call of MenuCheckControls / se_ctl
    call OLDCTL
    cmp word [MODE], 1                  ; the goals page
    jne .r
    cmp word [LASTKEY], 1               ; ESC
    jne .r
    pushad
    push dword [D0]
    push dword [D1]
    push dword [A0]
    mov word [LASTKEY], 0
    call SQ11                           ; = FIRE on the list: back to the team page
    pop dword [A0]
    pop dword [D1]
    pop dword [D0]
    popad
.r:
    ret

gol_esci:                               ; SelectGoals' `jmp DrawMenu`
    mov word [D0], 9                    ; the ESCI button
    call CMEA
    mov esi, [A0]
    mov word [esi + 4], 0               ; visible
    jmp DRAWMENU
"""


def sites(p):
    """(original bytes) SelectGoals' mode word, its final jmp, SquadOnSelect11, CalcMenuEntryAddress, DrawMenu."""
    import sacups
    d1 = p.le.obj_bytes(1)
    a0 = sacups.regs(d1)['A0']
    d0 = a0 - 32
    pk = lambda x: re.escape(struct.pack('<I', x))
    rel = lambda o: o + 4 + struct.unpack_from('<i', d1, o)[0]
    # SelectGoals: mov word [16F48C], -1; call SquadMenuSavePlayerPositions; mov word [MODE], 1; call cseg_116E8; mov word [D0], 11; call SetCurrentEntry; jmp DrawMenu
    m = [x for x in re.finditer(rb'\x66\xc7\x05....\xff\xff\xe8....\x66\xc7\x05(....)\x01\x00\xe8(....)\x66\xc7\x05' + pk(d0)
                                + rb'\x0b\x00\xe8....\xe9(....)', d1, re.S)]
    assert len(m) == 1, ('SelectGoals', len(m))
    g = m[0]
    mode_field, jmp_site = g.start(1), g.start(3) - 1
    drawmenu = rel(g.start(3))
    f116e8 = rel(g.start(2))
    # SquadOnSelect11: mov word [MODE], 0; call cseg_116E8; mov word [D0], 8; call SetCurrentEntry; mov [mouseInstalled], 0; jmp DrawMenu
    q = [x for x in re.finditer(rb'\x66\xc7\x05' + pk(struct.unpack_from('<I', d1, mode_field)[0]) + rb'\x00\x00\xe8(....)\x66\xc7\x05'
                                + pk(d0) + rb'\x08\x00\xe8....\x66\xc7\x05....\x00\x00\xe9(....)', d1, re.S)]
    assert len(q) == 1 and rel(q[0].start(1)) == f116e8 and rel(q[0].start(2)) == drawmenu, ('SquadOnSelect11', len(q))
    # CalcMenuEntryAddress: cseg_116E8's `mov word [D0], 2; call CalcMenuEntryAddress`
    c = re.search(rb'(?:\x66)?\xc7\x05' + pk(d0) + rb'\x02\x00(?:\x00\x00)?\xe8(....)', d1[f116e8:f116e8 + 0x100], re.S)
    assert c, 'CalcMenuEntryAddress'
    return {'MODE': p.target(1, mode_field), 'JMP': jmp_site, 'SQ11': (1, q[0].start()), 'CMEA': (1, rel(f116e8 + c.start(1))),
            'DRAWMENU': (1, drawmenu)}


def patch(p, at):
    """gol_ctl / gol_esci at obj3:at; returns the end. Needs shirtedit (MenuProc's control call, LASTKEY, the pseudo registers)."""
    import shirtedit
    if 'CURMENU' not in shirtedit.INFO:
        return at
    s = sites(p)
    info = shirtedit.INFO
    a0 = info['A0']
    sym = {'MODE': s['MODE'], 'LASTKEY': info['LASTKEY'], 'SQ11': s['SQ11'], 'CMEA': s['CMEA'], 'DRAWMENU': s['DRAWMENU'],
           'A0': a0, 'D0': (a0[0], a0[1] - 32), 'D1': info['D1']}
    mc = info['MC_SITE']
    old = p.call_target(1, mc)                          # (shirtedit's se_ctl once it is patched in)
    sym['OLDCTL'] = old
    code, fix, rel = nasmcave.assemble_obj(ASM, at, sym, 3)
    assert not any(p.get(3, at, len(code))), hex(at)
    p.put(3, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(3, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(3, at + o, t_obj, t_off)
    lab = nasmcave.labels(ASM, at, sym)
    p.branch(1, mc, 0xE8, 3, lab['gol_ctl'])
    j = s['JMP']
    assert p.get(1, j, 1) == b'\xe9', hex(j)
    p.branch(1, j, 0xE9, 3, lab['gol_esci'])
    print(f'exe: GOL page: ESC leaves, ESCI shown (MenuProc obj1+{mc:#x}, SelectGoals jmp obj1+{j:#x}, code obj3+{at:#x}, {len(code)} B)')
    return at + len(code)
