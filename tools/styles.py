"""4.3 CPU playing styles, phase 1 (Davide 23/11 22:25 GO via Regia; design internal/handoff/styles-43-estimate.md +
styles-43-phase1.md; MC 23/11 band STYLE swreg.STYLE_AT..STYLE_END).

Two opposite styles forced for every CPU opponent by a test switch, no data, no menu row (phase 2 = per club, after
Davide's MiSTer playtest):
  STYLE_FORCE=1  LANCIO LUNGO   MIX off (G1 / H1 / P1: the original constants), H2 random hoof under medium pressure
                                AI_rand <= 140 (original <= 8), K6 AI_resumePlayTimer 18 (15)
  STYLE_FORCE=2  PRESSING ALTO  K8 hold-back x1/16, K5 slide radius x28/16, W1 0 (CHASE), K6 AI_resumePlayTimer 12 (15)
  (values: tuning rounds 1-2, 24/11, internal/handoff/styles-43-phase1.md)
STYLE=1 without STYLE_FORCE = NEUTRO (the 4.2 NUOVO opponent): the identity twin.

Who: a style is live at a kick-off only with DF_DACT != 0 (DRIBBLING NUOVO / PERSONALIZZATO: CLASSICO, SWOS++ and training
games never), and every stub applies it to the side df_who calls the opposition (2: the computer team facing a human),
the same test as BLK_O. CPU v CPU and two humans: the original game.

Sites (all the code in the STYLE band; page 15 and DIFF2 untouched):
  KICK   difficulty's obj1 `call df_kick` -> st_kick (its record retargeted; st_kick calls the previous target): BLK_O
         restored from its first-kick copy, then df_kick, then the style on BLK_O (and BLK_CO under PERSONALIZZATO, after
         dp_build: the page's values scaled, never replaced)
  BU     buildup's bu_opp first instruction `cmp byte [DF_DACT], 0` (7 B) -> call st_bu: ZF = 1 (MIX off) for a style
         with mixoff, else the original compare
  H2     UpdateCpuPlayerControls cseg_84C93 `cmp AI_rand, 8` (8 B, the `ja` after it kept) -> call st_h2
  K6 x5  UpdateCpuPlayerControls `mov AI_resumePlayTimer, 15` (9 B each) -> call st_k6
Build switch STYLE=1 (4.3, like GKSK=1; unset = nothing linked, the exe byte for byte as before). Test switch
STYLE_FORCE=1 | 2 (a *_FORCE: modver.is_test).
"""
import os
import re
import struct

import nasmcave

TAG = b'STYL'
NAMES = ('NEUTRO', 'LANCIO LUNGO', 'PRESSING ALTO')
# one 8-byte row per style: holdm, slidem (x/16 on BLK_O's hold / slide), w1 (0FFh = the block's), h2 (AI_rand gate,
# original 8), k6 (AI_resumePlayTimer, original 15), mixoff (1 = bu_opp off), 0, 0
TAB = ((16, 16, 0xFF, 8, 15, 0),
       (16, 16, 0xFF, 140, 18, 1),      # (tuning rounds 1-2, 24/11: H2 140 + K6 18 -> CPU kick share 0.476 -> 0.579, passes -32 %)
       (1, 28, 0, 8, 12, 0))            # (hold x1/16, slide x28/16: CPU slides +77 %, passes +9 %, kick share 0.432)
H2_ORIG, K6_ORIG = 8, 15
assert TAB[0][3] == H2_ORIG and TAB[0][4] == K6_ORIG and TAB[0][:2] == (16, 16) and TAB[0][5] == 0, 'NEUTRO = the original'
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
    assert v in ('1', '2'), ('STYLE_FORCE: 1 LANCIO LUNGO, 2 PRESSING ALTO', v)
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
ST_TAB: db TABW                         ; +24 the style rows (8 B each)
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
    xor eax, eax
    cmp byte [DF_DACT], 0
    je .s
    mov al, FORCE
.s: mov [ST_ACT], al
    inc dword [ST_KICKS]
    test eax, eax
    jz .x
    lea esi, [ST_TAB + eax * 8]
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

; ---- bu_opp's head (replaces `cmp byte [DF_DACT], 0`; bu_opp's `je .n` follows): ZF = 1 = MIX off for this match
st_bu:
    push eax
    movzx eax, byte [ST_ACT]
    test byte [ST_TAB + eax * 8 + 5], 1
    pop eax
    jnz .off
    cmp byte [DF_DACT], 0
    ret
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
    lea edx, [ST_TAB + eax * 8]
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
    return dict(H2=h2[0], K6=k6)


def table(force):
    """TAB, with STYLE_TAB (a TEST switch for the tuning rounds: the forced style's 6 values 'holdm,slidem,w1,h2,k6,mixoff')"""
    t = [list(r) for r in TAB]
    v = os.environ.get('STYLE_TAB')
    if v:
        import modver
        assert force and modver.is_test(), 'STYLE_TAB: a tuning switch of STYLE_FORCE test builds only'
        t[force] = [int(x, 0) for x in v.split(',')]
        assert len(t[force]) == 6 and all(0 <= x <= 255 for x in t[force]), ('STYLE_TAB: 6 bytes', v)
    return t


def asm_src(force):
    return (f'%define FORCE {force}\n%define TABW {", ".join(str(v) for r in table(force) for v in r + [0, 0])}\n'
            f'%define H2_ORIG {H2_ORIG}\n%define K6_ORIG {K6_ORIG}\n%define BLK_HOLD {BLK_HOLD}\n'
            f'%define BLK_SLIDE {BLK_SLIDE}\n%define BLK_WAIT {BLK_WAIT}\n' + ASM)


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
    sym = {k: (4, L[k]) for k in ('BLK_O', 'BLK_CO', 'DF_DACT', 'df_who')}
    sym.update(KPREV=kprev, AIRAND=buildup.SYMS['AIRAND'], AIRPT=buildup.SYMS['AIRPT'], A6_=df.SYMS['A6_'])
    src = asm_src(force)
    code, fix, rel = nasmcave.assemble_obj(src, at, sym, 4)
    lab = nasmcave.labels(src, at, sym)
    left = swreg.STYLE_END - at - len(code)
    assert left >= FLOOR, ('STYLE: floor 512 B (MC 23/11)', len(code))
    assert p.le.obj(4).npages * 0x1000 >= swreg.STYLE_END, 'STYLE: obj4 pages (patch.py)'
    assert not any(p.get(4, at, swreg.STYLE_END - at)), 'STYLE band not free'
    p.put(4, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(4, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(4, at + o, t_obj, t_off)
    p.branch(1, kick, 0xE8, 4, lab['st_kick'], n=10)
    bo = buildup.LABELS['bu_opp']
    g = p.get(4, bo, 7)
    assert g[:2] == b'\x80\x3d' and g[6] == 0 and p.target(4, bo + 2) == (4, L['DF_DACT']), ('styles: bu_opp head', g.hex())
    p.remove(4, bo + 2)
    p.branch(4, bo, 0xE8, 4, lab['st_bu'], n=7)
    assert p.get(1, sites['H2'] + 8, 1) == b'\x77', 'styles: H2 ja'
    df._hook(p, sites['H2'], 8, 8, lab['st_h2'])
    for o in sites['K6']:
        df._hook(p, o, 9, 9, lab['st_k6'])
    LABELS.clear()
    LABELS.update(lab)
    SITES.clear()
    SITES.update(H2=(1, sites['H2']), **{f'K6_{i}': (1, o) for i, o in enumerate(sites['K6'])})
    print(f'exe: CPU STYLES phase 1 ({NAMES[force]}{", STYLE_FORCE" if force else ""}): obj4+{at:#x} '
          f'({len(code)} B, {left} B left of {swreg.STYLE_END - at:#x}); obj1 KICK -> st_kick, H2 {sites["H2"]:#x}, '
          f'K6 x5; bu_opp -> st_bu')
    return at + len(code)


LABELS = {}
SITES = {}
SYMS = SITES
