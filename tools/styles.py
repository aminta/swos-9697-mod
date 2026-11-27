"""4.3 CPU playing styles (Davide 23/11 GO phase 1, 24/11 GO all styles; designs internal/handoff/styles-43-estimate.md,
styles-43-phase1.md, styles-43-all.md; MC 23/11 band STYLE swreg.STYLE_AT..STYLE_END).

Piece 1 (the common engine): a style id -> knob table, TAB (NEUTRO + 6 styles, 16 B rows); every stub reads the
opposition's row. The style is still forced for every CPU opponent by a test switch (STYLE_FORCE=1..6); the GAMEPLAY row
STILE AVVERSARI and the per-club data (STYLE.DAT + loader) come later and only change where ST_ACT comes from.
STYLE=1 without STYLE_FORCE = NEUTRO (the 4.2 opponent): the identity twin.

Who: at a kick-off ST_ACT = the style unless SWOS++, a training game or GAMEPLAY ORIGINALE (df_kick's gates without the
DRIBBLING option: CLASSICO too, Davide 24/11 hard requirement). The BLK_O knobs (hold / slide / W1) and MIX off need
DRIBBLING NUOVO / PERSONALIZZATO (DF_DACT != 0); the obj1 knobs (H2, K6, SH, SL) act with every dribbling. Every stub
applies the row to the side df_who calls the opposition (2: the computer team facing a human), the same test as BLK_O.
CPU v CPU and two humans: the original game.

Sites (all the code in the STYLE band; page 15 and DIFF2 untouched):
  KICK   difficulty's obj1 `call df_kick` -> st_kick (its record retargeted; st_kick calls the previous target): BLK_O
         restored from its first-kick copy, then df_kick, then the style on BLK_O (and BLK_CO under PERSONALIZZATO, after
         dp_build: the page's values scaled, never replaced)
  BU     buildup's bu_opp first instruction `cmp byte [DF_DACT], 0` (7 B) -> call st_bu: ZF = 1 (MIX off) for a style
         with mixoff, else the original compare
  H2     UpdateCpuPlayerControls cseg_84C93 `cmp AI_rand, 8` (8 B, the `ja` after it kept) -> call st_h2
  K6 x5  UpdateCpuPlayerControls `mov AI_resumePlayTimer, 15` (9 B each) -> call st_k6
  SH     cseg_84A53 `cmp D6, 28800` (10 B, `ja` kept) -> st_sh; 40 B on `and word D0, 3` (8 B, `jnz` kept) -> st_shm
  SL     PlayerBeginTackling `mov ax, kPlayerTacklingSpeed` (6 B; A6 = the tackler's team) -> st_sl
  SHT    10 B after the share: `mov byte D1, 0Fh` (7 B, the facing tolerance) -> st_sht
  K7     swos.asm 118583: `cmp dword [esi + 4Ah], 800` (7 B, `jb` kept) -> st_k7r; 21 B on `and word D1, 0Eh` (8 B,
         `jz` kept) -> st_k7m
  F2     difficulty's K5 site (`call df_slide`, the slide distance gate) -> st_dsl: CLASSICO, A6 the opposition (df_who
         at the tackle) -> radius BLK_N x slr/16; else df_slide (27/11: the kick-off is too early for df_who - topTeamData
         is filled by InitTeamsData after it - so the first version never acted in a game; BLK_N is never written now)
  F3     CpuPlayerAttemptTackle's angle gate (swos.asm 119519): `cmp byte D0, 224` (7 B, `jl` kept) -> st_sla1, `cmp byte
         D0, 32` (7 B, `jle` kept) -> st_sla2: the "same direction" exclusion -32..+32 -> -sla..+sla
Build switch STYLE=1 (4.3, like GKSK=1; unset = nothing linked, the exe byte for byte as before). Test switches
STYLE_FORCE=1..6 (a *_FORCE: modver.is_test) and STYLE_TAB (the forced style's row, tuning rounds).
"""
import os
import re
import struct

import nasmcave

TAG = b'STYL'
NAMES = ('NEUTRO', 'LANCIO LUNGO', 'PRESSING ALTO', 'CONTROPIEDE', 'FISICO', 'COSTRUZIONE', 'TIRO DA FUORI')
# 4.3 (Davide 27/11, tf-counter.md: its knobs act but the CPU's shots do not move): TIRO DA FUORI is the last id, kept with
# its row for a later version and out of the GAMEPLAY row (STILE AVVERSARI offers styles 1..IN_ROW); STYLE_FORCE reaches it.
IN_ROW = len(NAMES) - 2
# The style id -> knob table (4.3 all styles, piece 1): one 16-byte row per style, NCOL values then zeros.
#   0 holdm, 1 slidem   x/16 on BLK_O's hold / slide (NUOVO / PERSONALIZZATO only: BLK_O)
#   2 w1                DIFENSORI CPU W1 (0FFh = the block's; NUOVO / PERSONALIZZATO only)
#   3 h2                H2 AI_rand gate of the random hoof (original 8)                     obj1: every dribbling
#   4 k6                K6 AI_resumePlayTimer (original 15)                                 obj1: every dribbling
#   5 mixoff            1 = bu_opp off (MIX off: the original G1 / H1 / P1; only NUOVO has a MIX)
#   6 sh                SH shooting range D6 <= sh x 200 (0 = the original 28800)           obj1: every dribbling
#   7 shm               SH share in the outer band: mask shm - 1, D0 & mask == 0 shoots (0 = the original 3: 1 in 4;
#                       1 = always, 2 = 2 in 4, 4 = 1 in 4)
#   8 sl                SL slide (tackle) speed sl x 8 (0 = the original kPlayerTacklingSpeed 1792)   obj1: every dribbling
#   9 sht               SH facing tolerance in the outer band (0 = the original 0Fh)        obj1: every dribbling
#  10 k7m               K7 the chaser's re-aim mask + 1 (0 = the original 0Eh; 7 = 06h: re-aims twice as often)  obj1
#  11 k7r               K7 its radius x 100 (0 = the original 800)                         obj1: every dribbling
#  12 (reserved: F1 / S1, COSTRUZIONE, piece 3)
#  13 slr               F2 the CPU's slide reach x/16 on BLK_N's radius (CLASSICO only, a human facing the CPU; 0 = none;
#                       16..32 = 200..400)
#  14 sla               F3 the slide's angle gate: no slide while the carrier's direction is within +-sla of the tackler's
#                       (0 = the original 32; 16 = only the same direction: slides from behind-diagonal, more fouls).
#                       D0 is a multiple of 32 (8 directions), so every value 1..31 acts as 16: ship 16 only (MC 26/11)
#  15 slq               F3' the new window's rate (MC 27/11): a slide from a newly opened diagonal only when
#                       AI_rand & (slq - 1) == 0 (read only there); 0 / 1 = always, 2 / 4 / 8 / 16 = 1 in slq per check
# DRIBBLING CLASSICO (Davide 24/11, a hard requirement): the style is live with every dribbling setting; with CLASSICO
# only the obj1 knobs act (3, 4, 6..11), BLK_O / MIX ones need NUOVO / PERSONALIZZATO (styles-43-all.md (c)).
NCOL = 16
TAB = ((16, 16, 0xFF, 8, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
       (16, 16, 0xFF, 140, 18, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),   # LANCIO LUNGO (rounds 1-2, 24/11: H2 140 + K6 18 -> CPU kick share 0.476 -> 0.579)
       (1, 28, 0, 8, 12, 0, 0, 0, 0, 0, 1, 30, 0, 0, 0, 0),        # PRESSING ALTO (hold x1/16, slide x28/16); K7 mask 0 (every frame) radius 3000: round 4, CLASSICO CPU goals 0.33 -> 0.67, NUOVO slides +13 %
                                                          #  (26/11: CLASSICO had K6 only, kick share = NEUTRO's)
       (22, 13, 2, 60, 10, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),       # CONTROPIEDE: x22/16 hold, x13/16 slides, W1 2 (COPERTURA), H2 60, K6 10, MIX off
                                                          #  (round 2 26/11: kick share 0.536 CLASSICO / 0.538 NUOVO vs 0.498 / 0.455)
       (16, 24, 0xFF, 24, 15, 0, 0, 0, 255, 0, 0, 0, 0, 24, 16, 4),  # FISICO: slide radius x24/16 (NUOVO), speed 2040, H2 24; F2 reach x24/16 = 300 (CLASSICO), F3 angle 16 (MC 26/11), slq 4 (MC 27/11 round 2)
       (16, 16, 0xFF, 2, 18, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),      # COSTRUZIONE: placeholder (H2 2, K6 18) until S1 + F1 (piece 3)
       (16, 16, 0xFF, 8, 15, 0, 220, 1, 0, 0x30, 0, 0, 0, 0, 0, 0))   # TIRO DA FUORI: range 44000, always in the outer band, facing +-30h = the two adjacent directions too (T1, MC 26/11)
H2_ORIG, K6_ORIG, SH_ORIG, SHM_ORIG, SL_ORIG, SHT_ORIG, K7M_ORIG, K7R_ORIG = 8, 15, 28800, 3, 1792, 0x0F, 0x0E, 800
assert NAMES[-1] == 'TIRO DA FUORI' and IN_ROW == len(NAMES) - 2
assert len(TAB) == len(NAMES) and all(len(r) == NCOL and all(0 <= v <= 255 for v in r) for r in TAB)
assert TAB[0] == (16, 16, 0xFF, H2_ORIG, K6_ORIG) + (0,) * (NCOL - 5), 'NEUTRO = the original'
assert all(r[15] in (0, 1, 2, 4, 8, 16) for r in TAB), "F3' slq: mask + 1"
assert all(r[10] <= 0x10 and r[9] < 0x80 for r in TAB)
assert all((r[13] == 0 or 16 <= r[13] <= 32) and r[14] in (0, 16) for r in TAB), 'F2 slr 16..32, F3 sla 16 (MC 26/11)'
assert all(r[6] * 200 <= 0xFFFF and r[7] in (0, 1, 2, 4) for r in TAB)
assert NCOL <= 16
BLK_HOLD, BLK_SLIDE, BLK_WAIT = 12, 16, 20     # difficulty.FIELDS offsets (k 0, lockw 2, lockl 4, turn 6, box 8, hold 12, slide 16, wait 20)
FLOOR = 512


def on():
    if os.environ.get('STYLE') != '1':
        return False
    import difficulty
    return bool(difficulty.on())


def forced():
    v = os.environ.get('STYLE_FORCE', '')
    if not v:
        return 0
    assert v in [str(i) for i in range(1, len(NAMES))], ('STYLE_FORCE: ' + ', '.join(f'{i} {n}' for i, n in enumerate(NAMES) if i), v)
    return int(v)


ASM = r"""
STB:
    db 'STYL'                           ; +0 the harness's tag
ST_ACT: db 0                            ; +4 this match's style (0 = none)
ST_SVD: db 0                            ; +5 BLK_O's copy taken
    dw 0
ST_KICKS: dd 0                          ; +8 kick-offs seen
ST_H2: dd 0                             ; +12 H2: the raised gate's extra draws (AI_rand above 8, at or under the style's)
ST_K6: dd 0                             ; +16 K6: AI_resumePlayTimer written with the style's value
ST_BU: dd 0                             ; +20 bu_opp turned off by the style (MIX off)
ST_SH: dd 0                             ; +24 SH: the raised range's extra shots considered (D6 above 28800, at or under the style's)
ST_SL: dd 0                             ; +28 SL: tackles begun at the style's speed
ST_F2: dd 0                             ; +32 F2: slides let through by the longer reach, 200 < distance <= r (test builds count)
ST_F3: dd 0                             ; +36 F3: slides let through by the narrower angle gate (test builds count)
ST_T1: dd 0                             ; +40 T1: shots weighed with the style's facing tolerance (test builds count)
ST_TAB: db TABW                         ; +44 the style rows (16 B each)
    align 4
ST_OSV: times 8 dd 0                    ; BLK_O as built (the first kick-off's copy)

; ---- the kick-off (difficulty's obj1 KICK site calls here): BLK_O back to its copy, the previous target (df_kick), then
;      ST_ACT and the style on the opposition's block(s). Registers and flags as df_kick leaves them.
st_kick:
    pushad
    mov esi, BLK_O
    mov edi, ST_OSV
    cmp byte [ST_SVD], 0
    jne .r
    mov byte [ST_SVD], 1
    jmp .c
.r: xchg esi, edi
.c: mov ecx, 8
    rep movsd
    popad
    call KPREV
    pushfd
    pushad
    xor eax, eax                        ; the gate split (CLASSICO too): df_kick's gates minus the DRIBBLING option
    cmp byte [SWOSPP], 0FFh             ; (0FFh = no SWOS++)
    jne .s
    cmp word [TRG], 0                   ; a training game
    jne .s
%if GMODE
    call GM_CHK                         ; GAMEPLAY ORIGINALE: the original game
    jne .s
%endif
%if FORCE
    mov al, FORCE                       ; (STYLE_FORCE test builds: the forced style, whatever the row)
%elif SROW
    mov al, [GMSTY]                     ; the GAMEPLAY row STILE AVVERSARI (GM_S; ORIGINALE left above): 0 NO, 1 PER CLUB,
                                        ;  2..7 a style forced (1..6; the row offers 2..IN_ROW + 1, gm_load clamps)
    sub al, 1                           ; (PER CLUB: NEUTRO until the per-club loader, piece 6)
    jbe .z
%endif
    jmp .s
.z: xor eax, eax
.s: mov [ST_ACT], al
    inc dword [ST_KICKS]
    test eax, eax
    jz .x
    shl eax, 4
    lea esi, [ST_TAB + eax]
    cmp byte [DF_DACT], 0               ; CLASSICO: the obj1 knobs + F2 at K5's site (st_dsl); no BLK_O / MIX
    je .x
    mov ebx, BLK_O
    call st_apply
    cmp byte [DF_DACT], 2               ; (PERSONALIZZATO: dp_build made BLK_CO from the restored BLK_O + the page)
    jne .x
    mov ebx, BLK_CO
    call st_apply
.x: popad
    popfd
    ret

st_apply:                               ; ebx = a block, esi = the style's row
    movzx eax, byte [esi]
    imul eax, [ebx + BLK_HOLD]
    shr eax, 4
    mov [ebx + BLK_HOLD], eax
    movzx eax, byte [esi + 1]
    imul eax, [ebx + BLK_SLIDE]
    shr eax, 4
    mov [ebx + BLK_SLIDE], eax
    movzx eax, byte [esi + 2]
    cmp al, 0FFh
    je .w
    mov [ebx + BLK_WAIT], ax
.w: ret

; ---- F2: K5's slide distance gate (difficulty's obj1 `call df_slide` -> here; the `ja` after it reads these flags).
;      CLASSICO, A6 = the opposition (a computer team facing the human: df_who at the tackle, the teams' data live):
;      `cmp [esi + 4Ah], BLK_N's radius x slr / 16`; anything else = df_slide as before (tail jump, same stack).
st_dsl:
    cmp byte [DF_DACT], 0
    jne .p
    push eax
    call st_row
    jz .p0
    movzx eax, byte [eax + 13]
    test eax, eax
    jz .p0
    push ebx
    mov ebx, [BLK_N + BLK_SLIDE]
    imul eax, ebx
    shr eax, 4
%if CNT
    cmp [esi + 4Ah], ebx
    jbe .c
    cmp [esi + 4Ah], eax
    ja .c
    inc dword [ST_F2]
.c:
%endif
    cmp [esi + 4Ah], eax
    pop ebx
    pop eax
    ret
.p0:pop eax
.p: jmp DPREV

; ---- bu_opp's head (replaces `cmp byte [DF_DACT], 0`; bu_opp's `je .n` follows): ZF = 1 = MIX off for this match
st_bu:
    cmp byte [DF_DACT], 0
    je .r
    push eax
    movzx eax, byte [ST_ACT]
    shl eax, 4
    test byte [ST_TAB + eax + 5], 1
    pop eax
    jnz .off
    cmp byte [DF_DACT], 0
.r: ret
.off:
    inc dword [ST_BU]
    cmp eax, eax
    ret

; ---- eax = the style's row byte k for A6's team when A6 is the opposition, else ZF = 1 (no style). ebx kept.
st_row:
    movzx eax, byte [ST_ACT]
    test eax, eax
    jz .x
    push ebx
    push edx
    shl eax, 4
    lea edx, [ST_TAB + eax]
    mov ebx, [A6_]
    call df_who
    cmp al, 2
    mov eax, edx
    pop edx
    pop ebx
    je .y
    xor eax, eax
.x: ret
.y: test eax, eax                       ; (ZF = 0: eax = the row)
    ret

; ---- H2 (replaces `cmp AI_rand, 8`; the `ja` after it reads these flags)
st_h2:
    push eax
    push ebx
    call st_row
    mov ebx, H2_ORIG
    jz .c
    movzx ebx, byte [eax + 3]
    cmp word [AIRAND], H2_ORIG
    jbe .c
    cmp [AIRAND], bx
    ja .c
    inc dword [ST_H2]
.c: cmp [AIRAND], bx
    pop ebx
    pop eax
    ret

; ---- K6 (replaces `mov AI_resumePlayTimer, 15`): flags kept
st_k6:
    pushfd
    push eax
    push ebx
    call st_row
    mov ebx, K6_ORIG
    jz .w
    movzx ebx, byte [eax + 4]
    cmp ebx, K6_ORIG
    je .w
    inc dword [ST_K6]
.w: mov [AIRPT], bx
    pop ebx
    pop eax
    popfd
    ret

%if SHK                                 ; (SH / SHT: only TIRO DA FUORI's row uses them, out of the 4.3 row - MC 27/11: not in a release)
; ---- SH range (replaces `cmp D6, 28800`; the `ja` after it reads these flags)
st_sh:
    push eax
    push ebx
    call st_row
    mov ebx, SH_ORIG
    jz .c
    movzx eax, byte [eax + 6]
    test eax, eax
    jz .c
    imul ebx, eax, 200
    cmp dword [D6_], SH_ORIG
    jbe .c
    cmp [D6_], ebx
    ja .c
    inc dword [ST_SH]
.c: cmp [D6_], ebx
    pop ebx
    pop eax
    ret

; ---- SH share (replaces `and word D0, 3`; the `jnz` after it reads these flags)
st_shm:
    push eax
    push ebx
    call st_row
    mov ebx, SHM_ORIG
    jz .a
    movzx eax, byte [eax + 7]
    test eax, eax
    jz .a
    lea ebx, [eax - 1]                  ; (the row keeps mask + 1: 0 = the original)
.a: and [D0_], bx
    pop ebx
    pop eax
    ret
%endif

%if SHTK
; ---- SH facing tolerance (replaces `mov byte D1, 0Fh` after the share; the angle test reads D1): flags kept
st_sht:
    pushfd
    push eax
    push ebx
    mov bl, SHT_ORIG
    call st_row
    jz .w
    mov al, [eax + 9]
    test al, al
    jz .w
    mov bl, al
%if CNT
    inc dword [ST_T1]
%endif
.w: mov [D1_], bl
    pop ebx
    pop eax
    popfd
    ret
%endif

; ---- F3 the slide's angle gate, low side (replaces `cmp byte D0, 224`, A6 = the tackler's team; `jl` = slide)
st_sla1:
    push eax
    push ebx
    mov bl, 0E0h
    call st_row
    jz .c
    mov bh, [eax + 15]                  ; F3' slq (MC 27/11): the new window's rate, mask + 1 (0 / 1 = always)
    mov al, [eax + 14]
    test al, al
    jz .c
    neg al
    cmp byte [D0_], al                  ; D0 >= -sla: no slide either way
    jge .c
    cmp byte [D0_], bl                  ; D0 < -32: the original slides too
    jl .c
    cmp bh, 2                           ; the new window (-32 .. -sla-1): AI_rand read only here, style active, slq >= 2
    jb .p
    dec bh
    test byte [AIRAND], bh
    jnz .c                              ; (not this time: the original gate)
.p: mov bl, al
%if CNT
    inc dword [ST_F3]                   ; (a slide from the new window let through)
%endif
.c: cmp byte [D0_], bl
    pop ebx
    pop eax
    ret

; ---- F3, high side (replaces `cmp byte D0, 32`; `jle` = no slide)
st_sla2:
    push eax
    push ebx
    mov bl, 20h
    call st_row
    jz .c
    mov bh, [eax + 15]
    mov al, [eax + 14]
    test al, al
    jz .c
    cmp byte [D0_], al                  ; D0 <= sla: no slide either way
    jle .c
    cmp byte [D0_], bl                  ; D0 > 32: the original slides too
    jg .c
    cmp bh, 2                           ; the new window (sla+1 .. 32)
    jb .p
    dec bh
    test byte [AIRAND], bh
    jnz .c
.p: mov bl, al
%if CNT
    inc dword [ST_F3]
%endif
.c: cmp byte [D0_], bl
    pop ebx
    pop eax
    ret

; ---- K7 the chaser's re-aim mask (replaces `and word D1, 0Eh`; the `jz` after it reads these flags)
st_k7m:
    push eax
    push ebx
    call st_row
    mov ebx, K7M_ORIG
    jz .a
    movzx eax, byte [eax + 10]
    test eax, eax
    jz .a
    lea ebx, [eax - 1]
.a: and [D1_], bx
    pop ebx
    pop eax
    ret

; ---- K7 its radius (replaces `cmp dword [esi + 4Ah], 800`, esi = A5; the `jb` after it reads these flags)
st_k7r:
    push eax
    push ebx
    call st_row
    mov ebx, K7R_ORIG
    jz .c
    movzx eax, byte [eax + 11]
    test eax, eax
    jz .c
    imul ebx, eax, 100
.c: cmp [esi + 4Ah], ebx
    pop ebx
    pop eax
    ret

; ---- SL (replaces PlayerBeginTackling's `mov ax, kPlayerTacklingSpeed`; A6 = the tackler's team): flags kept
st_sl:
    pushfd
    push eax
    call st_row
    jz .o
    movzx eax, byte [eax + 8]
    test eax, eax
    jz .o
    shl eax, 3
    inc dword [ST_SL]
    jmp .w
.o: mov ax, [KTS]
.w: mov [esp], ax
    pop eax
    popfd
    ret
"""


def find(p):
    """The H2 site and the five K6 sites (obj1), every language; AI_rand / AI_resumePlayTimer from buildup.SYMS."""
    import buildup
    import difficulty as df
    d = p.le.obj_bytes(1)
    t = lambda o: df._t(p, o)
    ar, rp, d6 = buildup.SYMS['AIRAND'], buildup.SYMS['AIRPT'], buildup.SYMS['D6_']
    h2 = [m.start() for m in re.finditer(rb'\x66\x83\x3d....\x08\x77.\x81\x3d....\x10\xbd\x00\x00', d, re.S)
          if t(m.start() + 3) == ar and t(m.start() + 12) == d6]
    assert len(h2) == 1, ('styles: H2 cmp AI_rand, 8 / ja / cmp D6, 48400', [hex(x) for x in h2])
    k6 = [m.start() for m in re.finditer(rb'\x66\xc7\x05....\x0f\x00', d, re.S) if t(m.start() + 3) == rp]
    assert len(k6) == 5, ('styles: K6 mov AI_resumePlayTimer, 15 (5 sites, swos.asm 118623..118889)', [hex(x) for x in k6])
    sh = [m.start() for m in re.finditer(rb'\x81\x3d....\x80\x70\x00\x00\x0f\x87', d, re.S) if t(m.start() + 2) == d6]
    assert len(sh) == 1, ('styles: SH cmp D6, 28800 / ja (cseg_84A53, swos.asm 118347)', [hex(x) for x in sh])
    shm = sh[0] + 40                    # (cmp D6, 12800 / jb / mov ax, AI_rand / mov D0, ax / and D0, 3 / jnz short)
    d0 = t(shm + 3)                     # (D0: the `mov D0, ax` right before it writes the same variable)
    assert d[shm:shm + 3] == b'\x66\x83\x25' and d[shm + 7:shm + 9] == b'\x03\x75' and d0 and \
        d[shm - 6:shm - 4] == b'\x66\xa3' and t(shm - 4) == d0 and \
        d[sh[0] + 16:sh[0] + 18] == b'\x81\x3d', ('styles: SH and D0, 3', d[sh[0]:shm + 9].hex())
    sl = [m.start() for m in re.finditer(rb'\x66\xa1....\x8b\x35....\x66\x89\x46\x2c\x8b\x35....\x66\xc7\x46\x6a\x00\x00\xc3',
                                         d, re.S) if t(m.start() + 2)]
    assert len(sl) == 1, ('styles: SL PlayerBeginTackling mov ax, kPlayerTacklingSpeed (swos.asm 106397)', [hex(x) for x in sl])
    kts = t(sl[0] + 2)
    assert p.get(*kts, 2) == struct.pack('<H', SL_ORIG), 'styles: kPlayerTacklingSpeed 1792'
    sht = shm + 10                      # (`mov byte D1, 0Fh` right after the share's jnz short)
    d1 = t(sht + 2)
    assert d[sht:sht + 2] == b'\xc6\x05' and d[sht + 6] == SHT_ORIG and d1, ('styles: SH mov D1, 0Fh', d[sht:sht + 7].hex())
    k7 = [m.start() for m in re.finditer(rb'\x81\x7e\x4a\x20\x03\x00\x00\x72.\x66\xa1....\x66\xa3....\x66\x83\x25....\x0e\x74',
                                         d, re.S) if t(m.start() + 17) == d1 and t(m.start() + 24) == d1]
    assert len(k7) == 1, ('styles: K7 cmp ballDistance, 800 / jb / currentGameTick & 0Eh (swos.asm 118583)', [hex(x) for x in k7])
    sla = [m.start() for m in re.finditer(rb'\x80\x3d....\xe0\x7c.\x80\x3d....\x20\x7e', d, re.S)
           if t(m.start() + 2) == d0 and t(m.start() + 11) == d0]
    assert len(sla) == 1, ('styles: F3 CpuPlayerAttemptTackle cmp D0, 224 / jl / cmp D0, 32 / jle (swos.asm 119519)',
                           [hex(x) for x in sla])
    return dict(H2=h2[0], K6=k6, SH=sh[0], SHM=shm, SL=sl[0], KTS=kts, D0=d0, SHT=sht, D1=d1, K7R=k7[0], K7M=k7[0] + 21,
                SLA1=sla[0], SLA2=sla[0] + 9)


def table(force):
    """TAB, with STYLE_TAB (a TEST switch for the tuning rounds: the forced style's values 'holdm,slidem,w1,h2,k6,mixoff[,sh,shm,sl]',
    the missing ones from TAB)"""
    t = [list(r) for r in TAB]
    v = os.environ.get('STYLE_TAB')
    if v:
        import modver
        assert force and modver.is_test(), 'STYLE_TAB: a tuning switch of STYLE_FORCE test builds only'
        new = [int(x, 0) for x in v.split(',')]
        assert 6 <= len(new) <= NCOL and all(0 <= x <= 255 for x in new), (f'STYLE_TAB: 6..{NCOL} bytes', v)
        t[force][:len(new)] = new
    return t


def linked(force):
    """The rows this build carries (indexed by style id): NEUTRO + the row's styles 1..IN_ROW, and up to a forced style out of
    the row (STYLE_FORCE=6 TIRO DA FUORI, test builds). MC 27/11: a style out of the row is compiled out of a release - its
    TAB row and every knob only it uses (SH range / share, SHT facing: st_sh / st_shm / st_sht and their obj1 hooks)."""
    return table(force)[:max(IN_ROW, force) + 1]


def knobs(force):
    """(SH linked, SHT linked): a knob is linked when a carried row uses it."""
    rows = linked(force)
    return any(r[6] or r[7] for r in rows), any(r[9] for r in rows)


def _row():
    """The GAMEPLAY page's STILE AVVERSARI row is in this build (page 2: STYLE=1 with the RUOLI row)."""
    import gameplay
    return gameplay.on() and gameplay.oppstyle()


def _cnt():
    """F2 / F3 counters (ST_F2 / ST_F3): test builds only (MC 26/11: no cost in a release; the STYL block 44 B with ST_T1)."""
    import modver
    import difficulty
    return modver.is_test() or difficulty.trace()


def asm_src(force):
    import difficulty
    shk, shtk = knobs(force)
    return (f'%define FORCE {force}\n%define TABW {", ".join(str(v) for r in linked(force) for v in r + [0] * (16 - NCOL))}\n'
            f'%define SHK {int(shk)}\n%define SHTK {int(shtk)}\n'
            f'%define H2_ORIG {H2_ORIG}\n%define K6_ORIG {K6_ORIG}\n%define SH_ORIG {SH_ORIG}\n%define SHM_ORIG {SHM_ORIG}\n'
            f'%define SHT_ORIG {SHT_ORIG}\n%define K7M_ORIG {K7M_ORIG}\n%define K7R_ORIG {K7R_ORIG}\n'
            f'%define GMODE {int(bool(difficulty.GMODE))}\n%define SROW {int(_row())}\n%define BLK_HOLD {BLK_HOLD}\n'
            f'%define BLK_SLIDE {BLK_SLIDE}\n%define BLK_WAIT {BLK_WAIT}\n%define CNT {int(_cnt())}\n' + ASM)


def patch(p, lang):
    if not on():
        return None
    import buildup
    import difficulty as df
    import swreg
    force = forced()
    if force:
        import modver
        assert modver.is_test(), 'STYLE_FORCE is a TEST build switch'
    if not (buildup.LABELS.get('bu_opp') and buildup.SYMS):   # (a recipe without DRIBBLING NUOVO's build-up - diff_trace's
        print('exe: CPU STYLES not linked: no build-up (bu_opp) in this recipe')   #  REF -: nothing to hook, the exe as before)
        return None
    L = df.LABELS
    kick = df.SITES['KICK']
    kprev = p.call_target(1, kick)
    assert kprev == (4, L['df_kick']), ('styles: KICK calls df_kick (somebody chained it?)', kprev)
    at = swreg.STYLE_AT
    sites = find(p)
    sym = {k: (4, L[k]) for k in ('BLK_O', 'BLK_CO', 'BLK_N', 'DF_DACT', 'df_who')}
    dsl = df.SITES['SL']                # (difficulty's K5 site: `call df_slide`; F2 = st_dsl in front of it)
    dprev = p.call_target(1, dsl)
    assert dprev == (4, L['df_slide']), ('styles: K5 calls df_slide (somebody chained it?)', dprev)
    sym.update(KPREV=kprev, DPREV=dprev, AIRAND=buildup.SYMS['AIRAND'], AIRPT=buildup.SYMS['AIRPT'], A6_=df.SYMS['A6_'],
               D0_=sites['D0'], D1_=sites['D1'], D6_=buildup.SYMS['D6_'], KTS=sites['KTS'], SWOSPP=df.SYMS['SWOSPP'], TRG=df.SYMS['TRG'])
    if df.GMODE:
        sym['GM_CHK'] = df.SYMS['GM_CHK']
    if _row():
        import gameplay
        sym['GMSTY'] = gameplay.gm_style()
    src = asm_src(force)
    code, fix, rel = nasmcave.assemble_obj(src, at, sym, 4)
    lab = nasmcave.labels(src, at, sym)
    left = swreg.STYLE_END - at - len(code)
    assert left >= FLOOR, ('STYLE: floor 512 B (MC 23/11; the release gate is >= 256 B in all 4 languages, MC 27/11)', len(code))
    assert p.le.obj(4).npages * 0x1000 >= swreg.STYLE_END, 'STYLE: obj4 pages (patch.py)'
    assert not any(p.get(4, at, swreg.STYLE_END - at)), 'STYLE band not free'
    p.put(4, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(4, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(4, at + o, t_obj, t_off)
    p.branch(1, kick, 0xE8, 4, lab['st_kick'], n=10)
    p.branch(1, dsl, 0xE8, 4, lab['st_dsl'], n=7)
    bo = buildup.LABELS['bu_opp']
    g = p.get(4, bo, 7)
    assert g[:2] == b'\x80\x3d' and g[6] == 0 and p.target(4, bo + 2) == (4, L['DF_DACT']), ('styles: bu_opp head', g.hex())
    p.remove(4, bo + 2)
    p.branch(4, bo, 0xE8, 4, lab['st_bu'], n=7)
    assert p.get(1, sites['H2'] + 8, 1) == b'\x77', 'styles: H2 ja'
    df._hook(p, sites['H2'], 8, 8, lab['st_h2'])
    for o in sites['K6']:
        df._hook(p, o, 9, 9, lab['st_k6'])
    shk, shtk = knobs(force)
    assert p.get(1, sites['SH'] + 10, 2) == b'\x0f\x87' and p.get(1, sites['SHM'] + 8, 1) == b'\x75', 'styles: SH ja / jnz'
    if shk:
        df._hook(p, sites['SH'], 10, 10, lab['st_sh'])
        df._hook(p, sites['SHM'], 8, 8, lab['st_shm'])
    df._hook(p, sites['SL'], 6, 6, lab['st_sl'])
    assert p.get(1, sites['K7R'] + 7, 1) == b'\x72' and p.get(1, sites['K7M'] + 8, 1) == b'\x74', 'styles: K7 jb / jz'
    if shtk:
        df._hook(p, sites['SHT'], 7, 7, lab['st_sht'])
    df._hook(p, sites['K7R'], 7, 7, lab['st_k7r'])
    df._hook(p, sites['K7M'], 8, 8, lab['st_k7m'])
    assert p.get(1, sites['SLA1'] + 7, 1) == b'\x7c' and p.get(1, sites['SLA2'] + 7, 1) == b'\x7e', 'styles: F3 jl / jle'
    df._hook(p, sites['SLA1'], 7, 7, lab['st_sla1'])
    df._hook(p, sites['SLA2'], 7, 7, lab['st_sla2'])
    LABELS.clear()
    LABELS.update(lab)
    SITES.clear()
    SITES.update(H2=(1, sites['H2']), SL=(1, sites['SL']), K7R=(1, sites['K7R']), K7M=(1, sites['K7M']), SLA1=(1, sites['SLA1']), SLA2=(1, sites['SLA2']),
                 **{f'K6_{i}': (1, o) for i, o in enumerate(sites['K6'])})
    if shk:
        SITES.update(SH=(1, sites['SH']), SHM=(1, sites['SHM']))
    if shtk:
        SITES.update(SHT=(1, sites['SHT']))
    knt = (f'SH {sites["SH"]:#x} + share' if shk else 'no SH') + (' + facing' if shtk else ', no SHT') + f' ({len(linked(force))} rows)'
    print(f'exe: CPU STYLES ({NAMES[force]}{", STYLE_FORCE" if force else ""}): obj4+{at:#x} '
          f'({len(code)} B, {left} B left of {swreg.STYLE_END - at:#x}); obj1 KICK -> st_kick, H2 {sites["H2"]:#x}, '
          f'K6 x5, {knt}, SL {sites["SL"]:#x}, K7 {sites["K7R"]:#x}, F3 {sites["SLA1"]:#x}; '
          f'bu_opp -> st_bu; K5 -> st_dsl (F2)')
    return at + len(code)


LABELS = {}
SITES = {}
SYMS = SITES
