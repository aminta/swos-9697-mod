"""4.3 custom-team STARS editor (backlog-43, Gianfranco / Davide 19/11; design internal/handoff/shaved-stars-design.md).

EDIT CUSTOM TEAMS (and imported teams) gets the player's value as the game's own stars:
- the game draws a value outside a career as a star sprite: 0x71 + (avgTeamValues[price] - 1) >> 3 (cseg_3E04F),
  10 levels = half stars 0.5 .. 5, by price (= the sum of the 7 skills for an outfield player; a keeper's price is
  his quality, skills 0): 0-3 4-6 7-10 11-15 16-21 22-28 29-33 34-39 40-46 47-49;
- (A) UP / DOWN = one level: price = the level's lowest price (FLOOR), the 7 skills rescaled to that sum
  (st_rescale: proportional, largest remainder, each <= 7, key bits kept; from all-zero skills the position's profile,
  its 2 key skills set when the player has none); a keeper: the price only;
- (B) the 7 skills one by one, price = their sum.
Nothing new is saved: the record's bytes 28..32 go into CUSTOMS.EDT with the team (EditTeamsOK), as the game's own.
Code + data at obj4 swreg.STARS_AT (4.3 band, MC 19/11). Linked only with STARS=1 (a 4.3 build switch for now).

Routines (flat 32-bit, all registers kept):
  st_level   eax = price -> eax = level 0..9
  st_rescale esi -> player record (38 B: +26 position bits 5..7, +28..31 skill nibbles, +32 price), eax = target
             price (clamped 0..49): price = target; outfield: skills rescaled to sum = target
  st_step    esi -> record, edx = +1 / -1: one level up / down (clamped), price = FLOOR[level], st_rescale
"""
import os
import re

AVG = (5, 5, 6, 8, 10, 13, 15, 17, 20, 21, 23, 25, 26, 28, 30, 32, 34, 35, 37, 38, 39, 40, 41, 42, 43, 44, 45, 47, 48,
       49, 51, 53, 54, 56, 57, 58, 59, 61, 62, 63, 65, 66, 67, 68, 69, 70, 71, 73, 76, 76)   # the game's avgTeamValues
STAR0 = 0x71                                             # the 0.5-star sprite (cseg_3E04F: 71h + level)
NLEV = 10
FLOOR = tuple(min(p for p in range(50) if (AVG[p] - 1) >> 3 == k) for k in range(NLEV))
# skills: 0 passing, 1 velocity, 2 heading, 3 tackling, 4 control, 5 speed, 6 finishing (bytes 28..31's nibbles 1..7)
KEYS = {1: (3, 5), 2: (3, 5), 3: (2, 3), 4: (4, 5), 5: (4, 5), 6: (0, 3), 7: (2, 6)}   # RB LB D RW LW M A (design)
PROF = tuple(tuple((4 if i in KEYS.get(pos, ()) else 1) if pos else 0 for i in range(7)) for pos in range(8))
LABELS = {}


def on():
    return os.environ.get('STARS') == '1'


def level(price):
    return (AVG[min(max(price, 0), 49)] - 1) >> 3


def nib_get(rec, j):
    """skill j (0..6) nibble of the 38-byte record (value bits 0..2, key bit 3)"""
    b = rec[28 + (j + 1) // 2]
    return (b >> 4) & 15 if (j + 1) % 2 == 0 else b & 15


def nib_put(rec, j, v):
    k = 28 + (j + 1) // 2
    rec[k] = (rec[k] & 0x0F) | (v << 4) if (j + 1) % 2 == 0 else (rec[k] & 0xF0) | v


def rescale(rec, t):
    """the reference of st_rescale (the host test compares the two)"""
    rec = bytearray(rec)
    t = min(max(t, 0), 49)
    rec[32] = t
    pos = rec[26] >> 5
    if pos == 0:
        return rec
    n = [nib_get(rec, j) for j in range(7)]
    v, k = [x & 7 for x in n], [x & 8 for x in n]
    s = sum(v)
    if s == 0:
        v = list(PROF[pos])
        if not any(k):
            k = [8 if x == 4 else 0 for x in v]
        s = sum(v)
    w = [min(7, x * t // s) for x in v]
    d = [x * t - y * s for x, y in zip(v, w)]
    for _ in range(t - sum(w)):
        i = max((i for i in range(7) if w[i] < 7), key=lambda i: (d[i], v[i], -i))
        w[i] += 1
        d[i] -= s
    for j in range(7):
        nib_put(rec, j, w[j] | k[j])
    return rec


def step(rec, dirn):
    lv = min(max(level(rec[32]) + dirn, 0), NLEV - 1)
    return rescale(rec, FLOOR[lv])


CTL_ASM = r"""
st_mcc:                                 ; se_ctl's first `call MenuCheckControls` (the box runs before se_ctl's own)
    call MCC
    pushad
    mov ebx, [CURMENU + 0Ch]            ; the selected entry; frames on it (a RIGHT that just brought the cursor
    cmp ebx, [st_last]                  ; onto a name, or a held one, still only moves)
    je .same
    mov [st_last], ebx
    mov byte [st_dwell], 0
    mov dword [st_used], 0
    jmp .cnt
.same:
    cmp byte [st_dwell], 255
    je .cnt
    inc byte [st_dwell]
.cnt:
    cmp byte [st_on], 0
    jne .edit
    cmp byte [st_hold], 0               ; after the box: wait until fire / left / right are released
    je .idle
    cmp word [FIRE], 0
    jne .sw
    cmp byte [LEFT], 0
    jne .sw
    cmp byte [RIGHT], 0
    jne .sw
    mov byte [st_hold], 0
    jmp .idle
.sw:
    call st_clear
    jmp .out
.idle:
    cmp word [MCD], 2                   ; RIGHT on a name opens the box
    jne .out
    cmp byte [SE_ON], 0                 ; (the number box lit)
    jne .out
    cmp byte [st_dwell], DWELL
    jb .out
    test ebx, ebx
    jz .out
    cmp ebx, [st_used]                  ; the box was used on this name: RIGHT is the menu's move (to the kits)
    jne .open
    mov dword [st_used], 0
    jmp .out
.open:
    call st_row
    jc .out
    mov [st_rec], esi
    mov [st_ent], ebx
    mov eax, [esi + 28]                 ; ESC's copy: skills + price
    mov [st_old], eax
    mov al, [esi + 32]
    mov [st_old + 4], al
    mov byte [st_on], 1
    call st_clear
    jmp .out
.edit:
    cmp ebx, [st_ent]
    jne .stop
    movzx eax, word [LASTKEY]
    cmp eax, 1                          ; ESC
    je .esc
    cmp eax, 1Ch                        ; ENTER
    je .done
    movsx eax, word [MCD]
    test eax, eax
    js .fire
    mov esi, [st_rec]
    mov edx, 1
    test eax, eax                       ; UP: one level up
    jz .stp
    neg edx
    cmp eax, 4                          ; DOWN
    je .stp
    cmp eax, 2
    je .done
    cmp eax, 6
    je .done
    jmp .eaten
.stp:
    call st_step
    jmp .eaten
.fire:
    cmp word [FIRE], 0
    jne .done
    cmp word [SHORTFIRE], 0
    jne .done
    jmp .out
.esc:
    mov esi, [st_rec]
    mov eax, [st_old]
    mov [esi + 28], eax
    mov al, [st_old + 4]
    mov [esi + 32], al
.done:
    mov byte [st_on], 0
    mov byte [st_hold], 1
    mov [st_used], ebx
.eaten:
    mov word [LASTKEY], 0
    call st_clear
    jmp .out
.stop:
    mov byte [st_on], 0
.out:
    popad
    ret

st_clear:                               ; no move, no fire this frame
    mov word [MCD], -1
    mov word [FIRE], 0
    mov word [SHORTFIRE], 0
    ret

st_row:                                 ; ebx = entry: an EDIT CUSTOM TEAMS name (39..54)? -> CF clear, esi = record
    movzx eax, word [ebx + 2]
    sub eax, 39
    jb .no
    cmp eax, 16
    jae .no
    cmp dword [ebx - 16 * 38h + 30h], EPBD   ; its row's face button (entries are 38h bytes, 16 apart)
    jne .no
    imul esi, eax, 38
    add esi, ETT
    add esi, 76
    clc
    ret
.no:
    stc
    ret

st_bd:                                  ; EditTeamsPlayersBeforeDraw's `jmp DrawMultipleItems` (A5 = entry 55, A6 =
    pushad                              ; the row's player - 76): the row's name entry (drawn after the faces, its red
    mov esi, [A5]                       ; bar would cover a star drawn here) gets st_ad as its afterDraw
    mov eax, [A6]
    sub eax, ETT
    xor edx, edx
    mov ecx, 38
    div ecx                             ; the row 0..15
    imul eax, eax, 38h
    lea esi, [esi + eax - 16 * 38h]     ; entry 39 + row = entry 55 - 16 + row
    mov dword [esi + 34h], st_ad
    popad
    jmp DMI

st_ad:                                  ; a name entry's afterDraw (A5 = it): entry 58 = the game's star sprite of the
    pushad                              ; player's price, drawn right on the bar (DrawMenuItem), then hidden again
    mov esi, D0
    mov edi, st_regs
    mov ecx, 15
    rep movsd                           ; (the game's D0..D7 / A0..A6: DrawMenu's loop lives in them)
    mov ebx, [A5]
    call st_row
    jc .r
    mov ecx, esi                        ; the record
    movzx eax, byte [ecx + 32]
    call st_level
    add eax, STAR0
    movzx edx, word [ebx + 2]
    sub edx, 39
    imul edx, edx, 38h
    mov esi, ebx
    sub esi, edx
    add esi, 19 * 38h                   ; entry 58 (= entry 39 + 19)
    mov word [esi + 4], 0
    mov word [esi + 22h], 3             ; a sprite (cseg_3E04F's value entry)
    mov word [esi + 24h], 0
    mov [esi + 26h], ax
    mov word [esi + 28h], 0
    mov word [esi + 14h], SX
    mov word [esi + 18h], SW
    mov ax, [ebx + 16h]                 ; the name's y / height
    mov [esi + 16h], ax
    mov ax, [ebx + 1Ah]
    mov [esi + 1Ah], ax
    mov dword [esi + 30h], 0            ; (no before / after draw)
    mov dword [esi + 34h], 0
    mov word [esi + 1Ch], 0
    cmp byte [st_on], 0
    je .d
    cmp ecx, [st_rec]
    jne .d
    mov word [esi + 1Ch], 2             ; the lit box: shirtedit's background
    mov word [esi + 1Eh], HL
.d: mov [A5], esi
    push esi
    call DMIT
    pop esi
    mov word [esi + 4], 1
.r: mov esi, st_regs
    mov edi, D0
    mov ecx, 15
    rep movsd
    popad
    ret

st_rec: dd 0
st_ent: dd 0
st_last: dd 0
st_used: dd 0
st_old: dd 0, 0
st_regs: times 15 dd 0
st_on: db 0
st_hold: db 0
st_dwell: db 0
"""
SX, SW = 134, 28                        # the box: x 134..161 (the face background starts at x 164), sprite centred


ASM = r"""
st_level:                               ; eax = price -> eax = level 0..9
    cmp eax, 49
    jbe .in
    mov eax, 49
.in:
    movzx eax, byte [st_avg + eax]
    dec eax
    shr eax, 3
    ret

st_step:                                ; esi -> record, edx = +1 / -1
    push eax
    movzx eax, byte [esi + 32]
    call st_level
    add eax, edx
    jns .lo
    xor eax, eax
.lo:
    cmp eax, NLEV - 1
    jbe .hi
    mov eax, NLEV - 1
.hi:
    movzx eax, byte [st_floor + eax]
    call st_rescale
    pop eax
    ret

st_rescale:                             ; esi -> record, eax = target price
    pushad
    cmp eax, 49
    jbe .t
    mov eax, 49
.t:
    mov [esi + 32], al
    mov [st_t], eax
    movzx ebx, byte [esi + 26]
    shr ebx, 5                          ; the position (0 = keeper: the price only)
    jz .done
    xor ecx, ecx                        ; unpack: v[j] = bits 0..2, k[j] = bit 3; s = sum
    xor edx, edx
    xor edi, edi                        ; any key bit
.un:
    call st_nib
    mov ah, al
    and al, 7
    and ah, 8
    movzx ebp, al
    mov [st_v + 4 * ecx], ebp
    movzx ebp, ah
    mov [st_k + 4 * ecx], ebp
    or edi, ebp
    add edx, [st_v + 4 * ecx]
    inc ecx
    cmp ecx, 7
    jb .un
    test edx, edx
    jnz .scale
    imul ebp, ebx, 7                    ; all zero: the position's profile (1 / 4), its keys if none
    xor ecx, ecx
.pf:
    movzx eax, byte [st_prof + ebp + ecx]
    mov [st_v + 4 * ecx], eax
    add edx, eax
    test edi, edi
    jnz .pk
    xor eax, 4
    setz al
    movzx eax, al
    shl eax, 3
    mov [st_k + 4 * ecx], eax
.pk:
    inc ecx
    cmp ecx, 7
    jb .pf
.scale:
    mov [st_s], edx
    xor ecx, ecx
    xor ebx, ebx                        ; sum w
.sc:
    mov eax, [st_v + 4 * ecx]
    imul eax, [st_t]
    mov edi, eax                        ; v * t
    xor edx, edx
    div dword [st_s]
    cmp eax, 7
    jbe .c7
    mov eax, 7
.c7:
    mov [st_w + 4 * ecx], eax
    add ebx, eax
    imul eax, [st_s]
    sub edi, eax
    mov [st_d + 4 * ecx], edi           ; d = v * t - w * s (signed)
    inc ecx
    cmp ecx, 7
    jb .sc
    mov ebp, [st_t]
    sub ebp, ebx                        ; the remainder to give
.give:
    test ebp, ebp
    jle .pack
    mov ebx, -1                         ; best index
    xor ecx, ecx
.pick:
    cmp dword [st_w + 4 * ecx], 7
    jae .nx
    cmp ebx, -1
    je .take
    mov eax, [st_d + 4 * ecx]
    cmp eax, [st_d + 4 * ebx]
    jg .take
    jl .nx
    mov eax, [st_v + 4 * ecx]
    cmp eax, [st_v + 4 * ebx]
    jle .nx                             ; (ties: the lower index stays)
.take:
    mov ebx, ecx
.nx:
    inc ecx
    cmp ecx, 7
    jb .pick
    cmp ebx, -1
    je .pack                            ; (cannot happen: t <= 49 = 7 x 7)
    inc dword [st_w + 4 * ebx]
    mov eax, [st_s]
    sub [st_d + 4 * ebx], eax
    dec ebp
    jmp .give
.pack:
    xor ecx, ecx
.pw:
    mov eax, [st_w + 4 * ecx]
    or eax, [st_k + 4 * ecx]
    call st_put
    inc ecx
    cmp ecx, 7
    jb .pw
.done:
    popad
    ret

st_nib:                                 ; ecx = skill 0..6 -> al = its nibble (esi -> record)
    push ebx
    lea ebx, [ecx + 1]
    shr ebx, 1
    mov al, [esi + 28 + ebx]
    test ecx, 1
    jz .lo                              ; (skill j: nibble j + 1; odd nibbles = low, even = high)
    shr al, 4
.lo:
    and al, 15
    pop ebx
    ret

st_put:                                 ; ecx = skill, al = nibble
    push ebx
    push edx
    lea ebx, [ecx + 1]
    shr ebx, 1
    mov dl, [esi + 28 + ebx]
    test ecx, 1
    jz .lo
    and dl, 0Fh
    shl al, 4
    jmp .w
.lo:
    and dl, 0F0h
.w:
    or dl, al
    mov [esi + 28 + ebx], dl
    pop edx
    pop ebx
    ret

align 4
st_t: dd 0
st_s: dd 0
st_v: times 7 dd 0
st_k: times 7 dd 0
st_w: times 7 dd 0
st_d: times 7 dd 0
"""


def data_asm():
    return ('st_avg: db ' + ', '.join(map(str, AVG)) + '\nst_floor: db ' + ', '.join(map(str, FLOOR))
            + '\nst_prof: db ' + ', '.join(str(x) for r in PROF for x in r) + '\n')


def sites(p):
    """se_ctl's `call MenuCheckControls` (its first instruction) and EditTeamsPlayersBeforeDraw's `jmp
    DrawMultipleItems` (`mov word [D0], 6 / jmp`, after its 4th `add [A0], 56`)."""
    import struct
    import edteam
    import shirtedit
    s, e = shirtedit.INFO, edteam.sites(p)
    so, se = p.call_target(1, s['MCC_SITE'])
    assert so == 4 and p.get(so, se, 1) == b'\xe8' and p.rel_target(so, se + 1) == s['MCC'], ('stars: se_ctl', so, hex(se))
    d1 = p.le.obj_bytes(1)
    bd = e['EPBD'][1]
    m = [bd + x.start() + 9 for x in re.finditer(rb'\x66\xc7\x05' + re.escape(struct.pack('<I', e['D0'][1])) + rb'\x06\x00\xe9',
                                                 d1[bd:bd + 0x300])]
    assert len(m) == 1, ('stars: BeforeDraw jmp DrawMultipleItems', m)
    assert bytes(p.get(1, m[0], 5)) == d1[m[0]:m[0] + 5], 'stars: BeforeDraw jmp already patched'
    dmi = (1, m[0] + 5 + struct.unpack_from('<i', d1, m[0] + 1)[0])
    a0 = e['A0'][1]
    pk = lambda x: re.escape(struct.pack('<I', x))
    # DrawMultipleItems: push [D0]; push [A5]; call DrawBackAllItems; pop [A5]; pop [D0]; sub word [D0], 1;
    #                    push [D0]; push [A5]; call DrawMenuItem
    q = re.match(rb'\xff\x35' + pk(a0 - 32) + rb'\xff\x35' + pk(a0 + 20) + rb'\xe8....\x8f\x05' + pk(a0 + 20) + rb'\x8f\x05'
                 + pk(a0 - 32) + rb'\x66\x83\x2d' + pk(a0 - 32) + rb'\x01\xff\x35' + pk(a0 - 32) + rb'\xff\x35' + pk(a0 + 20)
                 + rb'\xe8(....)', d1[dmi[1]:dmi[1] + 64], re.S)
    assert q, 'stars: DrawMultipleItems -> DrawMenuItem'
    dmit = (1, dmi[1] + q.end() + struct.unpack('<i', q.group(1))[0])
    sym = {k: s[k] for k in ('MCC', 'CURMENU', 'MCD', 'FIRE', 'SHORTFIRE', 'LEFT', 'RIGHT', 'LASTKEY')}
    sym.update(EPBD=e['EPBD'], ETT=e['ETT'], A5=(2, e['A0'][1] + 20), A6=e['A6'], DMI=dmi, DMIT=dmit, D0=e['D0'],
               SE_ON=(shirtedit.INFO.get('obj', 1), shirtedit.INFO['se_on']), HL=(0, shirtedit.HL_COLOR),
               DWELL=(0, shirtedit.DWELL), STAR0=(0, STAR0), SX=(0, SX), SW=(0, SW))
    return sym, (so, se), m[0]


def patch(p):
    """stars at obj4 swreg.STARS_AT (only with STARS=1); returns the end."""
    import nasmcave
    import shirtedit
    import swreg
    if not on():
        return None
    at = swreg.STARS_AT
    src = f'%define NLEV {NLEV}\n' + ASM + data_asm()
    sym, mcc, bdj = {}, None, None
    if 'se_row' in shirtedit.INFO:                      # (the editor's hooks: only with shirtedit / edteam)
        sym, mcc, bdj = sites(p)
        src += CTL_ASM
    code, fix, rel = nasmcave.assemble_obj(src, at, sym, 4)
    lab = nasmcave.labels(src, at, sym)
    end = at + len(code)
    assert swreg.STARS_END - end >= 512, ('stars: the band floor (512 B free, MC 19/11)', hex(end))
    assert not any(p.get(4, at, len(code))), 'stars: obj4 band not free'
    p.put(4, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(4, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(4, at + o, t_obj, t_off)
    if mcc:
        p.branch(mcc[0], mcc[1], 0xE8, 4, lab['st_mcc'])
        p.branch(1, bdj, 0xE9, 4, lab['st_bd'])
    LABELS.clear()
    LABELS.update({k: (4, v) for k, v in lab.items() if k.startswith('st_')})
    print(f'exe: stars: obj4+{at:#x}..{end:#x} ({len(code)} B, {swreg.STARS_END - end} B left in STARS)'
          + (f', se_ctl obj4+{mcc[1]:#x}, BeforeDraw obj1+{bdj:#x}' if mcc else ''))
    return end
