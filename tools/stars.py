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


def edit(rec, j, d):
    """the reference of st_edit (panel B): skill j +d (0..7, key kept), price = sum; a keeper: j = -1 = price +d
    (0..49), a skill: seeded first when unrated (gkskill.seed), price kept"""
    import gkskill
    rec = bytearray(rec)
    gk = rec[26] >> 5 == 0
    if gk and j == -1:
        if 0 <= rec[32] + d <= 49:
            rec[32] += d
        return rec
    if gk:
        rec = gkskill.seed(rec)
    n = nib_get(rec, j)
    v = (n & 7) + d
    if 0 <= v <= 7:
        nib_put(rec, j, v | (n & 8))
        if not gk:
            rec[32] = sum(nib_get(rec, i) & 7 for i in range(7))
    return rec


def step(rec, dirn):
    import gkskill
    if rec[26] >> 5 == 0 and gkskill.rated(rec):        # a rated keeper: every value +-1 in 0..7, price kept
        rec = bytearray(rec)
        for j in range(7):
            n = nib_get(rec, j)
            if 0 <= (n & 7) + dirn <= 7:
                nib_put(rec, j, ((n & 7) + dirn) | (n & 8))
        return rec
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
    call es_on                          ; (row 116: with the stops, FIRE on a STARS stop opens it, RIGHT is a move)
    jne .iold
    cmp byte [SE_ON], 0
    jne .out
    test ebx, ebx
    jz .out
    cmp word [FIRE], 0
    jne .if
    cmp word [SHORTFIRE], 0
    je .out
.if:
    call es_star
    jc .out
    mov byte [st_fl], 1                 ; (the opening fire: its release first, then FIRE = panel B)
    jmp .open2
.iold:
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
    mov byte [st_fl], 0
.open2:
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
    cmp byte [st_on], 2
    je .panel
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
.fire:                                  ; FIRE on the lit box: panel B (the 7 skills one by one)
    cmp byte [st_fl], 0                 ; (row 116: the box opened by FIRE - wait for its release)
    je .fok
    cmp word [FIRE], 0
    jne .eaten
    cmp word [SHORTFIRE], 0
    jne .eaten
    mov byte [st_fl], 0
    jmp .out
.fok:
    cmp word [FIRE], 0
    jne .popen
    cmp word [SHORTFIRE], 0
    jne .popen
    jmp .out
.popen:
    mov esi, [st_rec]
    mov eax, [esi + 28]                 ; the panel's ESC copy
    mov [st_pold], eax
    mov al, [esi + 32]
    mov [st_pold + 4], al
    mov byte [st_on], 2
    mov byte [st_fl], 1                 ; (the opening fire: wait for its release)
    movzx eax, byte [esi + 26]
    shr eax, 5                          ; outfield: skill 0; a keeper: -1 = his price line (4.3 keeper skills)
    cmp eax, 1
    sbb eax, eax
    mov [st_sel], al
    jmp .eaten
.panel:                                 ; panel B: UP / DOWN = the skill, LEFT / RIGHT = its value (a keeper: the
    movzx eax, word [LASTKEY]           ; price), FIRE / ENTER = done, ESC = the skills as the panel found them, back
    cmp eax, 1                          ; to the box
    je .pesc
    cmp eax, 1Ch
    je .done
    cmp byte [st_fl], 0
    je .pfire
    cmp word [FIRE], 0
    jne .pmove
    cmp word [SHORTFIRE], 0
    jne .pmove
    mov byte [st_fl], 0
    jmp .pmove
.pfire:
    cmp word [FIRE], 0
    jne .done
    cmp word [SHORTFIRE], 0
    jne .done
.pmove:
    movsx eax, word [MCD]
    test eax, eax
    js .eaten
    mov esi, [st_rec]
    movsx ecx, byte [st_sel]            ; (-1 = a keeper's price line)
    test eax, eax
    jz .pup
    cmp eax, 4
    je .pdown
    mov edx, 1
    cmp eax, 2
    je .pchg
    mov edx, -1
    cmp eax, 6
    je .pchg
    jmp .eaten
.pup:
    cmp ecx, -1
    je .eaten
    test ecx, ecx
    jnz .pu1
    test byte [esi + 26], 0E0h          ; skill 0: up to the price line only for a keeper
    jnz .eaten
.pu1:
    dec byte [st_sel]
    jmp .eaten
.pdown:
    cmp ecx, 6
    jge .eaten
    inc byte [st_sel]
    jmp .eaten
.pchg:
    call st_edit
    jmp .eaten
.pesc:
    mov esi, [st_rec]
    mov eax, [st_pold]
    mov [esi + 28], eax
    mov al, [st_pold + 4]
    mov [esi + 32], al
    mov byte [st_on], 1
    jmp .eaten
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

; ---- 4.3 row 116 (Davide via Regia 05/12, MC 551/560): every player field its own cursor stop. The editor's menu
; (61 entries) gets 48 more after every InitEditTeamsMenu (es_init: the editor's onReturn and UNDO): NUMBER 61..76
; (x 11), STARS 77..92 (x SX), ROLE 93..108 (x 174), copies of the row's name entry; links per row face -> number ->
; name -> stars -> role -> kits, up / down in each column (row 0 up = the team name, row 15 down = the coach).
; FIRE on a NUMBER stop = shirtedit's box (es_dir / es_row ahead of edteam's et_dir / et_row), on a STARS stop =
; st_mcc's box, on a ROLE stop = es_rsel (dbsc's dbs_pos when linked: the next role, the floor). Entries 55 (the
; row's number) and 57 (its position text) are hidden while the stops are there (st_bd), st_ad draws no star.
es_on:                                  ; ZF = 1: the current menu is the editor with its stops
    cmp word [CURMENU + 10h], ESN
    jne .r
    cmp dword [CURMENU + 16h + 23 * 38h + 30h], EPBD
.r: ret

es_star:                                ; ebx = entry: a STARS stop? -> CF clear, esi = its record
    cmp dword [ebx + 30h], es_bd
    jne .no
    movzx esi, word [ebx + 2]
    sub esi, STR0
    jb .no
    cmp esi, 16
    jae .no
    imul esi, esi, 38
    add esi, ETT + 76
    clc
    ret
.no:
    stc
    ret

es_dir:                                 ; se_ctl's idle box test (edteam's et_dir after it): with the stops, FIRE
    call es_on                          ; on a NUMBER stop opens the box (ZF = 1), nothing else does
    je .on
    jmp ETDIR
.on:
    push ebx
    push eax
    mov ebx, [CURMENU + 0Ch]
    test ebx, ebx
    jz .no
    cmp dword [ebx + 30h], es_bd
    jne .no
    movzx eax, word [ebx + 2]
    sub eax, NUM0
    cmp eax, 16
    jae .no
    cmp word [FIRE], 0
    jne .yes
    cmp word [SHORTFIRE], 0
    jne .yes
.no:
    pop eax
    test esp, esp
    pop ebx
    ret
.yes:
    pop eax
    cmp eax, eax
    pop ebx
    ret

es_row:                                 ; se_ctl's `call se_row` (edteam's et_row after it): a NUMBER stop's record
    call es_on
    jne .p
    cmp dword [ebx + 30h], es_bd
    je .s
.p: jmp ETROW
.s:
    movzx eax, word [ebx + 2]
    sub eax, NUM0
    cmp eax, 16
    jae .no
    imul edi, eax, 38
    mov ebp, ETT
    lea edi, [ebp + 76 + edi]
    mov byte [SE_SKIP], 1
    clc
    ret
.no:
    stc
    ret

es_bd:                                  ; the stops' beforeDraw (A5 = the stop): its content from the record, the
    pushad                              ; name bar's background, shirtedit's / the stars box's lit background
    mov ebx, [A5]
    movzx eax, word [ebx + 2]
    sub eax, NUM0
    cmp eax, 48
    jae .x
    mov ecx, eax
    and ecx, 15
    shr eax, 4
    imul esi, ecx, 38
    add esi, ETT + 76                   ; the record
    imul edx, ecx, 38h
    mov edx, [CURMENU + 16h + 39 * 38h + edx + 1Ch]   ; the row's name bar background (type, colour)
    cmp eax, 1                          ; NUMBER / ROLE: no background (4.2's look: the number between the face and the
    je .bg                              ;  bar, the position after the bar, on the page; Davide 07/12) - lit: HL below
    xor edx, edx
.bg:
    mov [ebx + 1Ch], edx
    mov dword [ebx + 34h], 0
    cmp eax, 1
    je .st
    ja .rl
    movzx edx, byte [esi + 2]           ; NUMBER
    mov [ebx + 26h], dx
    cmp byte [SE_ON], 0
    je .x
    cmp esi, [SE_REC]
    jne .x
    mov dword [ebx + 34h], SE_UNSH      ; (4.2, Marco: the digits on a solid square, no font shadow - shirtedit's
    mov dword [SE_AD], 0                ;  afterDraw; the stop has none of its own to chain)
    jmp .lit
.st:
    movzx eax, byte [esi + 32]          ; STARS: the price's star sprite (st_ad's, the game's cseg_3E04F)
    call st_level
    add eax, STAR0
    mov [ebx + 26h], ax
    mov word [ebx + 28h], 0
    cmp byte [st_on], 0
    je .x
    cmp esi, [st_rec]
    jne .x
.lit:
    mov word [ebx + 1Ch], 2
    mov word [ebx + 1Eh], HL
    jmp .x
.rl:
    movzx eax, byte [esi + 26]          ; ROLE: the game's position text (playerPositionsStringTable)
    shr eax, 5
    mov eax, [POSTAB + 4 * eax]
    mov [ebx + 26h], eax
.x: popad
    ret

es_init:                                ; InitEditTeamsMenu's two calls (EditTeamsFinish, EditTeamsUndo)
    call INITETM
    pushad
    cmp word [CURMENU + 10h], 61
    jne .x
    cmp dword [CURMENU + 16h + 23 * 38h + 30h], EPBD
    jne .x
    mov ebp, CURMENU + 16h
    xor ecx, ecx                        ; the kits' (and IMPORT's) LEFT to a name -> that row's ROLE stop
.k: cmp ecx, 23
    jb .kl
    cmp ecx, 55
    jb .kn
.kl:
    imul esi, ecx, 38h
    movzx eax, byte [ebp + esi + 8]
    sub eax, 39
    cmp eax, 16
    jae .kn
    add byte [ebp + esi + 8], ROL0 - 39
.kn:
    inc ecx
    cmp ecx, 61
    jb .k
    xor ecx, ecx                        ; the 48 stops: k = kind * 16 + row
.n: mov eax, ecx
    and eax, 15                         ; the row
    mov edx, ecx
    shr edx, 4                          ; the kind: 0 NUMBER, 1 STARS, 2 ROLE
    imul esi, eax, 38h
    lea esi, [ebp + esi + 39 * 38h]     ; the row's name entry: the template
    lea edi, [ecx + 61]
    imul edi, edi, 38h
    add edi, ebp
    push ecx
    push esi
    push edi
    mov ecx, 0Eh
    cld
    rep movsd
    pop edi
    pop esi
    pop ecx
    lea ebx, [ecx + 61]
    mov [edi + 2], bx                   ; ordinal
    mov word [edi + 4], 0
    mov dword [edi + 2Ah], 0            ; no on-select (FIRE: the boxes; ROLE: es_rsel below)
    mov dword [edi + 30h], es_bd
    mov dword [edi + 34h], 0
    mov bx, [es_k + 8 * edx]            ; x, width
    mov [edi + 14h], bx
    mov bx, [es_k + 8 * edx + 2]
    mov [edi + 18h], bx
    mov bl, [es_k + 8 * edx + 4]        ; LEFT: the face / the name / the stars of the row
    add bl, al
    mov [edi + 8], bl
    cmp edx, 2
    je .rr
    mov bl, [es_k + 8 * edx + 5]        ; RIGHT: the name / the role
    add bl, al
    mov [edi + 9], bl
    jmp .ud
.rr:                                    ; (ROLE: RIGHT = the name's own, the kits; copied with the template)
    mov ebx, [es_rsel]
    mov [edi + 2Ah], ebx
.ud:
    push ecx
    mov ebx, edx
    shl ebx, 4
    add ebx, 61                         ; the column's first ordinal (61 + 16 * kind)
    mov cl, 0                           ; UP: row 0 -> the team name
    test eax, eax
    jz .u0
    lea ecx, [ebx + eax - 1]
.u0:
    mov [edi + 0Ah], cl
    mov cl, 3                           ; DOWN: row 15 -> the coach
    cmp eax, 15
    je .d0
    lea ecx, [ebx + eax + 1]
.d0:
    mov [edi + 0Bh], cl
    pop ecx
.ct:
    mov ebx, 3                          ; content (type, string flags): a sprite for STARS, entry 55's (the number) /
    xor esi, esi                        ; entry 57's (the position text) for the others
    cmp edx, 1
    je .cs
    mov esi, 55 * 38h
    jb .cc
    mov esi, 57 * 38h
.cc:
    mov ebx, [ebp + esi + 22h]
.cs:
    mov [edi + 22h], ebx
    inc ecx
    cmp ecx, 48
    jb .n
    xor ecx, ecx                        ; the rows' own links: face RIGHT = NUMBER, name LEFT = NUMBER, RIGHT = STARS
.r: imul esi, ecx, 38h
    lea ebx, [ecx + NUM0]
    mov [ebp + esi + 23 * 38h + 9], bl
    mov [ebp + esi + 39 * 38h + 8], bl
    add bl, STR0 - NUM0
    mov [ebp + esi + 39 * 38h + 9], bl
    movzx eax, word [ebp + esi + 39 * 38h + 14h]   ; (Davide 07/12, MC 806: each field its own frame) the name's rect ends
    movzx edx, word [ebp + esi + 39 * 38h + 18h]   ;  2 px before the STARS box, the STARS stop runs to the bar's end:
    lea edx, [eax + edx - 1]            ;  the cursor frame of the name no longer encloses the stars (the bar's end is
    cmp edx, SX                         ;  kept from the game's own width - a second es_init finds it already cut)
    jb .cut
    mov [es_bend], dx
.cut:
    mov edx, SX - 1
    sub edx, eax
    mov [ebp + esi + 39 * 38h + 18h], dx
    movzx edx, word [es_bend]
    sub edx, SX - 1
    jle .nx
    mov [ebp + esi + STR0 * 38h + 18h], dx
.nx:
    mov eax, es_pn                      ; (Davide "B" 07/12, MC 815) the name's on-select: es_pn around the game's
    cmp [ebp + esi + 39 * 38h + 2Ah], eax   ;  InputText - the box to the bar's end while typing
    je .pn
    mov edx, [ebp + esi + 39 * 38h + 2Ah]
    mov [es_posel], edx
    mov [ebp + esi + 39 * 38h + 2Ah], eax
.pn:
    inc ecx
    cmp ecx, 16
    jb .r
    mov eax, es_nm                      ; the team name (0) / coach (3): es_nm around their InputText (the name check)
    cmp [ebp + 2Ah], eax
    je .nm
    mov ebx, [ebp + 2Ah]
    mov [es_osel], ebx
    mov [ebp + 2Ah], eax
.nm:
    cmp [ebp + 3 * 38h + 2Ah], eax
    je .nm3
    mov ebx, [ebp + 3 * 38h + 2Ah]
    mov [es_osel + 4], ebx
    mov [ebp + 3 * 38h + 2Ah], eax
.nm3:
    lea eax, [ebp + 61 * 38h]           ; (the menu's end pointer: moved past the stops when it was the entries' end)
    cmp [CURMENU + 12h], eax
    jne .c
    add dword [CURMENU + 12h], 48 * 38h
.c: mov word [CURMENU + 10h], ESN
.x: popad
    ret
es_pn:                                  ; a player name's on-select (A5 = the name entry, 39 + row): while the game's
    pushad                              ; InputText runs the box spans the whole bar (x .. es_bend: a 22-letter name
    mov ebx, [A5]                       ; shows whole) and the row's STARS stop is hidden under it; after ENTER / ESC
    movzx ecx, word [ebx + 2]           ; the box ends 2 px before the STARS box again and STARS is shown (the next
    sub ecx, 39                         ; frame redraws both). Davide 07/12 "B", MC 815.
    cmp ecx, 16
    jae .g
    imul ecx, ecx, 38h
    lea edi, [CURMENU + 16h + STR0 * 38h + ecx]   ; the row's STARS stop
    movzx eax, word [es_bend]
    test eax, eax
    jz .g
    movzx edx, word [ebx + 14h]
    sub eax, edx
    inc eax
    mov [ebx + 18h], ax                 ; (x .. es_bend)
    mov word [edi + 4], 1               ; (STARS invisible)
    push edi
    push ebx
    call [es_posel]
    pop ebx
    pop edi
    mov [esp + 28], eax                 ; (the game's eax for the caller)
    cmp byte [es_pnred], 0              ; (the harness's red twin poke: the box left wide - edstops must FAIL)
    jne .w
    mov edx, SX - 1
    sub dx, [ebx + 14h]
    mov [ebx + 18h], dx                 ; (x .. SX - 2 again)
    mov word [edi + 4], 0
.w: popad
    ret
.g: popad
    jmp [es_posel]

es_nm:                                  ; the team name / coach on-select (both modes): the game's InputText, then -
    pushad                              ; when the text changed - the name check: at least one character that is not
    push es
    push ds
    pop es
    mov ebx, [A5]                       ; a space, every character in the menu fonts (InputText also takes '#': no
    mov esi, [ebx + 26h]                ; glyph). The length caps keep the width (16 x 6 = 96 px < the 100-px club
    mov edi, es_nbuf                    ; buttons; coach 22 x 6 = 132 px). A bad name: the error box, the old text back.
    mov ecx, 6
    cld
    rep movsd
    xor eax, eax
    cmp word [ebx + 2], 0
    je .o
    mov al, 4
.o: push ebx
    call [es_osel + eax]
    pop ebx
    mov [esp + 4 + 28], eax             ; (InputText's eax for the caller; es pushed above the frame)
    mov esi, [ebx + 26h]
    mov edi, es_nbuf
    mov ecx, 24
    repe cmpsb
    je .ok
    mov esi, [ebx + 26h]
    xor edx, edx                        ; edx = the non-space characters
.c: lodsb
    test al, al
    jz .e
    cmp al, ' '
    je .c
    inc edx
    cmp al, 'A'
    jb .d
    cmp al, 'Z'
    jbe .c
.d: cmp al, '0'
    jb .p
    cmp al, '9'
    jbe .c
.p: mov edi, es_okch
.pl:
    cmp byte [edi], 0
    je .bad
    scasb
    jne .pl
    jmp .c
.e: test edx, edx
    jnz .ok
.bad:
    mov edi, [ebx + 26h]
    mov esi, es_nbuf
    mov ecx, 6
    rep movsd
    mov dword [ERRTEXT], es_badt
    mov dword [A6R], CONTMENU
    call SHOWMENU
    call DRAWMENU
.ok:
    pop es
    popad
    ret
align 4
es_osel: dd 0, 0                        ; the game's team name / coach on-select (EditTeamsSelectTeamName / CoachName)
es_nbuf: times 24 db 0                  ; the text before InputText
es_okch: db "'()-./:,?+_", 0            ; the menu fonts' other characters ('_': the hidden joiner)
es_rsel: dd 0                           ; ROLE's on-select (dbsc: dbs_pos)
es_posel: dd 0                          ; the game's player-name on-select (es_pn calls it)
es_bend: dw 0                           ; the name bar's last x as the game set it (180)
es_pnred: db 0                          ; (0; edstops' EDSTOPS_RED_WIDE pokes 1)
es_k:   dw 19, 10                       ; NUMBER: x, width (4.2's number column, x 20..26; the face x 8..17); LEFT = face, RIGHT = name
        db 23, 39, 0, 0
        dw SX, SW                       ; STARS: LEFT = name, RIGHT = role
        db 39, ROL0, 0, 0
        dw 182, 13                      ; ROLE (4.2's position column, x 183..193; the bar ends at x 180): LEFT = stars
        db STR0, 0, 0, 0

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
    mov ecx, eax
    imul eax, eax, 38h
    lea esi, [esi + eax - 16 * 38h]     ; entry 39 + row = entry 55 - 16 + row
    mov dword [esi + 34h], st_ad
    mov eax, [esi + 30h]                ; (rc2: and st_bn as its beforeDraw; the game's beforeDraw found there is kept,
    cmp eax, st_bn                      ;  one slot per row (MC 562), and called first)
    je .bn
    mov [st_obf + 4 * ecx], eax
    mov dword [esi + 30h], st_bn
.bn:
    call es_on                          ; (row 116: the NUMBER / ROLE stops draw the row's number and position text)
    jne .nh
    mov esi, [A5]
    mov word [esi + 4], 1               ; entry 55
    mov word [esi + 2 * 38h + 4], 1     ; entry 57
.nh:
    popad
    jmp DMI

st_bn:                                  ; 4.3 rc2 (Davide's MiSTer 05/12, ALESSANDRO BASTONI): a name entry's beforeDraw
    mov eax, [A5]                       ; (A5 = it). A name wider than the room before the stars box (x SX, 1 px gap) is
    movzx eax, word [eax + 2]           ; drawn fitted - namefit's rule: the initial + the surname words, then fewer
    sub eax, 39                         ; words, then cut + '.' (nf_fit) - for this one draw: st_ad puts the record's
    cmp eax, 16                         ; pointer back, so the record, the name's editing (InputText's own buffer: not
    jae .own                            ; touched) and every other reader keep the whole name
    mov eax, [st_obf + 4 * eax]         ; (the row's own original beforeDraw, if any)
    or eax, eax
    jz .own
    call eax
.own:
    pushad
    mov ebx, [A5]
    call st_row
    jc .r
    lea eax, [esi + 3]
    cmp [ebx + 26h], eax                ; (the entry shows the record's name, not InputText's buffer)
    jne .r
    mov [st_nfe], ebx
    mov [st_nfp], eax
    mov esi, eax
    movzx edx, word [ebx + 14h]
    mov ecx, SX - NPAD
    sub ecx, edx
    call NFFIT
    mov [ebx + 26h], esi
.r: popad
    ret

st_ad:                                  ; a name entry's afterDraw (A5 = it): entry 58 = the game's star sprite of the
    pushad                              ; player's price, drawn right on the bar (DrawMenuItem), then hidden again
    mov esi, D0
    mov edi, st_regs
    mov ecx, 15
    rep movsd                           ; (the game's D0..D7 / A0..A6: DrawMenu's loop lives in them)
    mov ebx, [A5]
    cmp ebx, [st_nfe]                   ; (rc2: st_bn's fitted text drawn -> the record's own pointer back)
    jne .np
    mov eax, [st_nfp]
%ifndef STARS_NOREST                    ; (MC 572: the game-side red twin of stars_nameptr - a STARS_NOREST=1 test build
    mov [ebx + 26h], eax                ;  leaves the fitted text in +26h)
%endif
    mov dword [st_nfe], 0
.np:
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
    mov word [esi + 14h], SX            ; 4.3 (Davide's MiSTer 24/11): a fixed column at the bar's right end (x 164+
    mov word [esi + 18h], SW            ;  is the face background, entry 56 / 60, drawn over the last row's star),
    mov ax, [ebx + 16h]                 ; the name's y / height
    mov [esi + 16h], ax
    mov ax, [ebx + 1Ah]
    mov [esi + 1Ah], ax
    mov dword [esi + 30h], 0            ; (no before / after draw)
    mov dword [esi + 34h], 0
    mov eax, [ebx + 1Ch]                ;  on the bar's own background (+1Ch / +1Eh): a long name is clipped there
    mov [esi + 1Ch], eax
    cmp byte [st_on], 0
    je .d
    cmp ecx, [st_rec]
    jne .d
    mov word [esi + 1Ch], 2             ; the lit box: shirtedit's background
    mov word [esi + 1Eh], HL
.d: call es_on                          ; (row 116: the STARS stop draws it)
    je .pz
    mov [A5], esi
    push ecx
    push esi
    call DMIT
    pop esi
    pop ecx                             ; (DrawMenuItem: ecx not kept)
.pz:
    cmp byte [st_on], 2
    jne .h
    cmp ecx, [st_rec]
    jne .h
    call st_panel
.h: mov word [esi + 4], 1
.r: mov esi, st_regs
    mov edi, D0
    mov ecx, 15
    rep movsd
    popad
    ret

%macro ITEM 9                          ; x, y, w, h, background type, its colour, content type, string flags, fg
    mov word [esi + 14h], %1
    mov word [esi + 16h], %2
    mov word [esi + 18h], %3
    mov word [esi + 1Ah], %4
    mov word [esi + 1Ch], %5
    mov word [esi + 1Eh], %6
    mov word [esi + 22h], %7
    mov word [esi + 24h], %8
    mov dword [esi + 26h], %9
    call st_dr
%endmacro

st_dr:                                  ; DrawMenuItem on the scratch entry esi (58), all registers kept
    pushad
    mov word [esi + 4], 0
    mov [A5], esi
    call DMIT
    popad
    ret

st_panel:                               ; panel B over the first kit (x 201..319, y 21..99): esi = entry 58 (scratch),
    mov [st_prec], ecx                  ; ecx = the record
    ITEM PX, PY, PW, PH, 2, 9, 0, 0, 0
    mov ecx, [st_prec]
    movzx edi, byte [ecx + 26]
    shr edi, 5                          ; the position (0 = keeper); bit 8: keeper skills OFF (gray keeper rows)
%ifdef GKSW
    test byte [GKSW], GKBIT
    jnz .on
    or edi, 100h
.on:
%endif
    call .pic
.pic:
    pop ebp                             ; (PIC base: no fixup record for st_sel / st_gkn, LE padding)
    mov edx, 0Ah
    test edi, 7
    jnz .h
    cmp byte [ebp + st_sel - .pic], -1
    jne .h
    mov edx, HL                         ; a keeper on his price line: lit
.h: ITEM PX + 2, PY + 2, PW - 4, 10, 2, dx, 0, 0, 0
    mov ecx, [st_prec]
    movzx eax, byte [ecx + 32]
    call st_level
    add eax, STAR0
    ITEM PX + 2, PY + 2, 44, 10, 0, 0, 3, 0, eax
    mov ecx, [st_prec]
    movzx eax, byte [ecx + 32]
    ITEM PX + PW - 30, PY + 2, 26, 10, 0, 0, 6, 0, eax
    xor ebx, ebx                        ; the 7 skills
.row:
    mov [st_prow], ebx
    imul eax, ebx, RH
    add eax, PY + 13
    mov ebp, eax
    mov ecx, ebx
    push esi
    mov esi, [st_prec]
    call st_nib
    pop esi
    movzx eax, al
    mov [st_pv], eax
    mov edx, 0Ah                        ; the bar: red, the selected skill green
    cmp bl, [st_sel]
    jne .c
    mov edx, HL
.c: mov ecx, 8000h                      ; the skill name, left: white, a key skill yellow; a keeper: his own
    test edi, 7                         ; names (gkskill), gray when keeper skills are OFF
    jnz .k
    mov eax, edi
    shr eax, 8
    or ecx, eax
    call .p2
.p2:
    pop eax                             ; (PIC: st_gkn + 16 x skill, no fixup record)
    add eax, st_gkn - .p2
    push ebx
    shl ebx, 4
    add eax, ebx
    pop ebx
    jmp .s2
.k: test byte [st_pv], 8
    jz .s
    mov ecx, 800Fh
.s: mov eax, [st_skn + 4 * ebx]
.s2:
    ITEM PX + 2, bp, PW - 4, RH - 1, 2, dx, 2, cx, eax
    mov eax, [st_pv]
    and eax, 7
    xor ecx, ecx
    test edi, 7
    jnz .n
    mov ecx, edi
    shr ecx, 8
.n: ITEM PX + PW - 20, bp, 16, RH - 1, 0, 0, 6, cx, eax
    mov ebx, [st_prow]
    inc ebx
    cmp ebx, 7
    jb .row
    ret

st_prec: dd 0
st_prow: dd 0
st_pv: dd 0
st_pold: dd 0, 0
st_sel: db 0
st_fl: db 0
align 4
st_rec: dd 0
st_ent: dd 0
st_last: dd 0
st_used: dd 0
st_old: dd 0, 0
st_regs: times 15 dd 0
st_obf: times 16 dd 0
st_nfe: dd 0
st_nfp: dd 0
st_on: db 0
st_hold: db 0
st_dwell: db 0
"""
PX, PY, PW, RH = 201, 21, 119, 9            # panel B: over the first kit and its title (x 201..319: the position letters end at 188); 7 skill rows
PH = 13 + 7 * RH + 2
SX, SW = 134, 28                        # the box: x 134..161 (the face background starts at x 164), sprite centred, opaque (4.3)
NUM0, STR0, ROL0, ESN = 61, 77, 93, 109     # row 116: the stops' first ordinals (NUMBER, STARS, ROLE) and the menu's entries
ES_SITES = []                           # InitEditTeamsMenu's two calls (sites)
NPAD = 6                                # rc2: a name's room = SX - NPAD - the entry's x: the first star's ink starts at SX - 2, the name ends 2 px before it (gate stars_namegap)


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
    test byte [esi + 26], 0E0h
    jnz .lv
    call gk_rated                       ; a rated keeper: every skill value +1 / -1 (each kept in 0..7), price kept
    jz .lv
    pushad
    xor ecx, ecx
.g: call st_nib
    mov bl, al
    and bl, 8
    and eax, 7
    add eax, edx
    js .gn
    cmp eax, 7
    ja .gn
    or al, bl
    call st_put
.gn:
    inc ecx
    cmp ecx, 7
    jb .g
    popad
    pop eax
    ret
.lv:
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

st_edit:                                ; panel B: esi -> record, ecx = skill 0..6, edx = +1 / -1: outfield: that
    pushad                              ; skill's value (0..7, its key bit kept), price = the 7 skills' sum; a keeper:
    movzx edi, byte [esi + 26]          ; ecx = -1: his price (0..49); a skill: seeded first if unrated (gk_seed),
    shr edi, 5                          ; the price kept
    jnz .of
    cmp ecx, -1
    je .pr
    call gk_seed
    jmp .of
.pr:
    movzx eax, byte [esi + 32]
    add eax, edx
    js .x
    cmp eax, 49
    ja .x
    mov [esi + 32], al
    jmp .x
.of:
    call st_nib
    movzx ebx, al
    mov ebp, ebx
    and ebp, 8
    and ebx, 7
    add ebx, edx
    js .x
    cmp ebx, 7
    ja .x
    or ebx, ebp
    mov eax, ebx
    call st_put
    test edi, edi
    jz .x
    xor edx, edx                        ; price = the sum
    xor ecx, ecx
.sum:
    call st_nib
    and eax, 7
    add edx, eax
    inc ecx
    cmp ecx, 7
    jb .sum
    mov [esi + 32], dl
.x: popad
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
    import namefit
    s, e = shirtedit.INFO, edteam.sites(p)
    assert 'obj' in s and 'se_ctl' in s, 'stars: shirtedit.INFO must export se_ctl and its object (MC 24/11)'
    so, se = s['obj'], s['se_ctl']                      # (se_ctl itself: golesc's gol_ctl chains ahead of it at MCC_SITE)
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
               DWELL=(0, shirtedit.DWELL), STAR0=(0, STAR0), SX=(0, SX), SW=(0, SW), NPAD=(0, NPAD), NFFIT=(4, namefit.ring_off('nf_fit')),
               PX=(0, PX), PY=(0, PY), PW=(0, PW), PH=(0, PH), RH=(0, RH))
    # row 116: InitEditTeamsMenu (mov word [D0], 20; call CalcMenuEntryAddress; mov esi, [A0]; mov word [esi+4], 0)
    # and its two calls (EditTeamsFinish, EditTeamsUndo); playerPositionsStringTable (EPBD's `mov [A2], offset`)
    pk = lambda x: re.escape(struct.pack('<I', x))
    a0 = e['A0'][1]
    ie = [x.start() for x in re.finditer(rb'\x66\xc7\x05' + pk(e['D0'][1]) + rb'\x14\x00\xe8....\x8b\x35' + pk(a0)
                                          + rb'\x66\xc7\x46\x04\x00\x00\x66\xa1', d1, re.S)]   # (+ mov ax, [teamIsImported])
    calls = lambda t: [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == t]
    ie = [t for t in ie if len(calls(t)) == 2]
    assert len(ie) == 1, ('stars: InitEditTeamsMenu', ie)
    ic = calls(ie[0])
    assert len(ic) == 2, ('stars: InitEditTeamsMenu calls', [hex(x) for x in ic])
    pt = [bd + x.start() for x in re.finditer(rb'\xc7\x05' + pk(a0 + 8) + rb'....', d1[bd:bd + 0x300], re.S)]
    assert pt and pt[0] < m[0], ('stars: playerPositionsStringTable', pt)   # (EPBD's own: before its jmp; the next one is
    pt = pt[:1]                                         #  the following function's)
    sym.update(INITETM=(1, ie[0]), POSTAB=p.target(1, pt[0] + 6), NUM0=(0, NUM0), STR0=(0, STR0), ROL0=(0, ROL0),
               ESN=(0, ESN), SE_SKIP=(so, s['se_skip']), SE_REC=(so, s['se_rec']),
               SE_UNSH=shirtedit.INFO['se_unsh'], SE_AD=shirtedit.INFO['se_ad'])
    ES_SITES[:] = ic
    return sym, (so, se), m[0]


SK_ANCHOR = (b'PASSING*', b'PASSARE*', b'PASSER\0', b'PASSEN*')   # skill 0's name in the 4 exes (EN IT FR DE)


BADNAME_T = {'it': 'NOME NON VALIDO', 'en': 'INVALID NAME', 'fr': 'NOM NON VALIDE', 'de': 'UNGUELTIGER NAME'}
assert all(set(t) <= set(" '()-./0123456789:,?+ABCDEFGHIJKLMNOPQRSTUVWXYZ") for t in BADNAME_T.values()), BADNAME_T


def es_syms(p):
    """es_nm's game parts: ShowErrorMenu's (instcheck) and DrawMenu (InputTextCancel's `mov eax, [A6]; mov esi, [A5];
    mov [esi + 26h], eax; call DrawMenu`, one copy in each exe)."""
    import struct
    import edteam
    import instcheck
    e = edteam.sites(p)
    d1 = p.le.obj_bytes(1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    m = [x.end() for x in re.finditer(rb'\xa1' + pk(e['A6'][1]) + rb'\x8b\x35' + pk(e['A0'][1] + 20) + rb'\x89\x46\x26\xe8', d1)]
    assert len(m) == 1, ('stars: InputTextCancel', m)
    sym = {k: v for k, v in instcheck.sites(p).items() if k in ('ERRTEXT', 'CONTMENU', 'SHOWMENU', 'A6R')}
    sym['DRAWMENU'] = (1, m[0] + 4 + struct.unpack_from('<i', d1, m[0])[0])
    return sym


def lang_of(p):
    """the exe's language by skill 0's name (SK_ANCHOR order)"""
    d = p.le.obj_bytes(2)
    at = [k for k, a in enumerate(SK_ANCHOR) if d.find(a) >= 0]
    assert len(at) == 1, ('stars: language', at)
    return ('en', 'it', 'fr', 'de')[at[0]]


def skill_names(p):
    """the game's own 7 skill names (the transfer market's SKILLS criteria list: ANY + P V H T C S F, the record's
    nibble order), '*' padding cut: found by the one obj2 pointer to skill 0's name, the 7 after it"""
    import struct
    d = p.le.obj_bytes(2)
    at = [i for i in (d.find(a) for a in SK_ANCHOR) if i >= 0]
    assert len(at) == 1, ('stars: skill 0 name', at)
    refs = []
    for gp, recs in enumerate(p.recs):
        objn, base = p.page_obj[gp]
        for r in recs:
            if r[0] & 0x20 or r[0] & 0xf == 2:
                continue
            q = 4
            tobj = struct.unpack_from('<H', r, q)[0] if r[1] & 0x40 else r[q]
            q += 2 if r[1] & 0x40 else 1
            if (tobj, struct.unpack_from('<I' if r[1] & 0x10 else '<H', r, q)[0]) == (2, at[0]):
                refs.append((objn, base + struct.unpack_from('<h', r, 2)[0]))
    assert len(refs) == 1 and refs[0][0] == 2, ('stars: the SKILLS list', refs)
    out = []
    for j in range(7):
        t = p.target(2, refs[0][1] + 4 * j)
        b = p.le.obj_bytes(t[0])
        out.append(b[t[1]:b.index(b'\0', t[1])].rstrip(b'*'))
    assert all(x and all(0x20 <= c < 0x7f for c in x) for x in out), out
    return out


def names_asm(names):
    return ('align 4\nst_skn: dd ' + ', '.join(f'st_sk{j}' for j in range(7)) + '\n'
            + ''.join(f'st_sk{j}: db ' + ', '.join(map(str, x)) + ', 0\n' for j, x in enumerate(names)))


def patch(p):
    """stars at obj4 swreg.STARS_AT (only with STARS=1); returns the end."""
    import nasmcave
    import shirtedit
    import swreg
    if not on():
        return None
    at = swreg.STARS_AT
    import gkskill
    src = f'%define NLEV {NLEV}\n' + ('%define STARS_NOREST 1\n' if os.environ.get('STARS_NOREST') == '1' else '') + ASM + data_asm() + gkskill.SEED_ASM
    sym, mcc, bdj = {}, None, None
    if 'se_row' in shirtedit.INFO:                      # (the editor's hooks: only with shirtedit / edteam)
        sym, mcc, bdj = sites(p)
        src += CTL_ASM + names_asm(skill_names(p)) + gkskill.names_asm(lang_of(p))
        src += f'es_badt: db "{BADNAME_T[lang_of(p)]}", 0\n'    # row 116: es_nm's error box
        sym.update(es_syms(p))
        sw = gkskill.switch(p)                          # keeper skills' GAMEPLAY switch (gray rows when OFF)
        if sw:
            sym.update(GKSW=sw[0], GKBIT=(0, sw[1]))
    if gkskill.owner() == 'stars':                      # the one gk_rated (MC 22/11): here until the engine links it
        src += gkskill.RATED_ASM
    else:
        sym['gk_rated'] = gkskill.rated_label()
    if mcc:                                             # (row 116: es_dir / es_row chain to edteam's)
        si = shirtedit.INFO
        sym.update(ETDIR=p.call_target(si['obj'], si['dir_at']), ETROW=p.call_target(si['obj'], si['row_call']))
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
        for c in ES_SITES:                              # row 116: the stops after every InitEditTeamsMenu
            p.branch(1, c, 0xE8, 4, lab['es_init'])
        si = shirtedit.INFO                             # se_ctl's box test and row call: es_dir / es_row ahead of
        so = si['obj']                                  #  edteam's et_dir / et_row (their previous targets)
        p.branch(so, si['dir_at'], 0xE8, 4, lab['es_dir'])
        p.branch(so, si['row_call'], 0xE8, 4, lab['es_row'])
    LABELS.clear()
    LABELS.update({k: (4, v) for k, v in lab.items() if k.startswith(('st_', 'es_'))})
    print(f'exe: stars: obj4+{at:#x}..{end:#x} ({len(code)} B, {swreg.STARS_END - end} B left in STARS)'
          + (f', se_ctl obj4+{mcc[1]:#x}, BeforeDraw obj1+{bdj:#x}' if mcc else ''))
    return end
