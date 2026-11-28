"""4.3 KEEPER SKILLS, the engine side (backlog-43 row 61; design internal/handoff/keeper-skills-43-design.md, MC rulings
22/11 + 23/11). The GKSK band, obj4 swreg.GKSK_AT..GKSK_END.

A keeper is RATED when any of his 7 skill values is non-zero (gkskill.gk_rated, linked HERE: the one routine, MC 22/11).
With the GAMEPLAY row KEEPERS = BY SKILLS (GP_GKSK = 1: gameplay.py keeps it, 0 under ORIGINALE) and not SWOS++ / a plain
training game (gk_live: setpieces' SP_OK / TRG / practice reads, as trhead's tr_live), a rated keeper plays by his skills,
index A (absolute): idx_f = min(7, nibble_f + b), b = the match bonus the game gives his goalieSkill (AdjustPlayerSkills:
1 or 2 by gameRandValue, +1 against a player-coach - replicated from the same reads, exactly):
  speed        -> dive speed / reach + speeds   (kGoalieSkill row words 1..4)
  finishing    -> reflexes                      (words 5..20, the reaction row)
  ball control -> handling                      (words 26, 27, 29: parry thresholds, the catch gate)
  heading      -> high balls                    (the claim window's top: CLAIM[idx] in place of the constant 27)
  tackling     -> one on one                    (the point-blank term: shooter finishing - idx in place of - goalieSkill)
  passing / shooting: distribution / kick distance - already read by the game for every player, keepers too (step 0,
  point 1): no hook, the switch does not touch them (today's behaviour, ON or OFF).
Every other row word = row min(goalieSkill, 7). An UNRATED keeper, the switch OFF, SWOS++, ORIGINALE, a training game:
the original code path, value for value (OFF == today; ON on all-zero data == today).

Sites (obj1; each asserted on the bytes as patched so far, fixups inside dropped):
  W   AdjustPlayerSkills `mov esi, A6` / `mov byte [esi + goalieSkill], 0` (10 B, every starter): call -> gk_w (the
      original store, then the keeper's entry: dropped, and re-made when he is a rated keeper)
  R1  UpdatePlayerShotChanceTable's keeper path, @@goalkeeper .. retn (67 B): jmp -> gk_shot (the whole path, its
      side effects D0 / A0 / eax / ebx / esi as the original); the freed bytes hold THE TRAMPOLINE: one entry per site
      (push k / jmp short) and one `jmp near gk_disp` = the band's ONLY LE record (obj1 -> obj4 rel32); the other sites
      reach their entry by intra-obj1 rel32 (no record). The path's own fixups (9) are dropped.
  R2  UpdatePlayers point-blank `mov esi, A4` / `mov al, [esi + goalieSkill]` (9 B): call -> gk_pb
  R3  the claim compare `cmp ballDefensiveZ, 27` is setpieces' site (sp_band: 27, or SP_BAND under CALCI PIAZZATI NUOVI):
      sp_band calls gk_cla (GKE + 16, `%if GKSK_ON`), which adds CLAIM[heading] - 27 for a rated live keeper (MC 23/11 OK on
      the delta form, provided an UNRATED keeper never takes it: gk_structural mode 'stale' = KEEPERS on == off for him with
      the band full of other keepers' entries; unrated = today's top exactly in both set-piece modes, monotone)
Data: 4 keeper entries {hdr, idx[gs7, sp, fi, bc, tk, hd], built-for goalieSkill} + 4 synthesized 60-byte rows, the claim
table. obj2 through setpieces' SPB dword (no fixup of the band's own), GP_GKSK PC-relative (gameplay's band, obj4).

Build switch GKSK=1 (a 4.3 build switch like STARS=1; unset = nothing linked, the exe byte for byte as before).
Test switch GKSK_FORCE=1 (modver TEST_VARS): gk_live answers ON whatever the row (harness sits; never a release).
"""
import os
import re
import struct

import nasmcave

TAG = b'GKSK'
HDR_GS = 0x4C                            # PlayerInfoHeader.goalieSkill
REC_IN_A5 = 0x4C                         # AdjustPlayerSkills: A5 + 4Ch = the player's 38-byte team-file record
TSC = 0x18                               # TeamGeneralInfo.shotChanceTable
NENT = 4
ROW = 60
CLAIM = (21, 23, 25, 27, 27, 29, 31, 33)  # heading idx 0..7 -> the claim window's top (MC 23/11: monotone; unrated = 27 below)
CLAIM_TODAY = 27                         # UpdatePlayers swos.asm 113707 `cmp ballDefensiveZ, 27` (design file: addresses)
COACH, COMPUTER = 2, 1                   # TeamFile.teamControls
# row word -> which idx (0 gs7 = the price row, 1 speed, 2 finishing, 3 ball control): words 1..4 dive / reach / speeds,
# 5..20 the reaction row, 26 / 27 parry thresholds, 29 the catch gate
SEL = tuple(1 if 1 <= w <= 4 else 2 if 5 <= w <= 20 else 3 if w in (26, 27, 29) else 0 for w in range(ROW // 2))
assert list(CLAIM) == sorted(CLAIM) and CLAIM[3] == CLAIM[4] == CLAIM_TODAY and len(SEL) == 30


def on():
    if os.environ.get('GKSK') != '1':
        return False
    import gameplay
    import setpieces
    return bool(gameplay.on() and setpieces.on() and gameplay.keepers())


def forced():
    return bool(os.environ.get('GKSK_FORCE'))


def switch(p=None):
    """((obj, off), bit) of the KEEPERS switch: GP_GKSK, 1 = BY SKILLS and PERSONALIZZATO (the editor greys its rows on 0)"""
    import gameplay
    return gameplay.gp_gksk(), 1


import swreg as _swreg                   # (gk_rated sits at the band's start: STARS links it by address, built before or after)
LABELS = {'gk_rated': (4, _swreg.GKSK_AT)}


ASM = r"""
GKB:                                    ; +0 gkskill.RATED_ASM (THE one gk_rated, MC 22/11: linked here, STARS calls it)
RATED_HERE
    db 'GKSK'
    times 16 - ($ - GKB) db 0CCh
gk_clj: jmp near gk_cla                 ; +16 (setpieces' sp_band calls it: GKE + 16)

gk_disp:                                ; the trampoline's target: [esp] = k, [esp + 4] = the site's return. Flags kept
    pushfd
    push eax
    push ebx
    call .n
.n: pop eax
    mov ebx, [esp + 12]                 ; [esp] ebx, +4 eax, +8 flags, +12 k
    add eax, [eax + ebx * 4 + GK_JT - .n]
    mov [esp + 12], eax                 ; k -> the handler: ret = jmp handler with a plain call frame
    pop ebx
    pop eax
    popfd
    ret
GK_JT: dd gk_shot - gk_disp.n, gk_pb - gk_disp.n, gk_w - gk_disp.n

gk_bp:                                  ; ebp = the band (PC-relative), edi = obj2's base (setpieces' SPB dword)
    call .n
.n: pop ebp
    sub ebp, .n - GKB
    mov edi, [dword ebp + SPB_ - GKB]
    ret

gk_live:                                ; ebp = the band. ZF = 1: off (KEEPERS ORIGINAL / ORIGINALE, SWOS++, a plain training game)
%if FORCE
    or ebp, ebp                         ; (GKSK_FORCE test build: always on; ZF = 0)
    ret
%else
    cmp byte [dword ebp + GP_ - GKB], 0
    je .x
    push ecx
    push edx
    lea edx, [dword ebp + SPB_ - GKB]
    mov ecx, [edx]
    cmp word [ecx + TRG_O], 0
    je .c
    mov ecx, [dword edx + PR_D_ - SPB_]
    test ecx, ecx
    jz .p
    cmp byte [edx + ecx], 0
    je .p
.c: test byte [dword edx + SP_OK_ - SPB_], 1
.p: pop edx
    pop ecx
.x: ret
%endif

gk_find:                                ; esi = a PlayerInfoHeader -> ebx = his entry, or 0 (ZF = 1). Others kept
    push ecx
    lea ebx, [ebp + GK_T - GKB]
    mov ecx, NENT
.l: cmp [ebx], esi
    je .y
    add ebx, 16
    loop .l
    xor ebx, ebx
.y: pop ecx
    test ebx, ebx
    ret

; ---- W: every starter (AdjustPlayerSkills). Original: esi = A6, goalieSkill = 0. Then the keeper's entry. esi = A6 out
gk_w:
    pushfd                              ; (the original sets no flag)
    pushad
    call gk_bp
    mov esi, [edi + A6_O]
    mov byte [esi + HDR_GS], 0
    mov [esp + 4], esi                  ; (popad: esi = A6, as the original leaves it)
    call gk_find
    jz .r
    mov dword [ebx], 0                  ; his old entry dropped (a re-run after a substitution, a new match)
.r: mov edx, [edi + A5_O]
    add edx, REC_A5                     ; the team-file record
    test byte [edx + 26], 0E0h
    jnz .x                              ; not a keeper by the file
    push esi
    mov esi, edx
    call gk_rated
    pop esi
    jz .x                               ; unrated: the price path, no entry
    mov ax, [edi + RND_O]               ; b = the bonus AdjustPlayerSkills adds next (its own reads, unchanged in between):
    lea ecx, [edi + TOP_O]              ;  top team rnd & 1, else (rnd & 2) >> 1; + 1; + 1 against a player-coach (A3)
    cmp [edi + A4_O], ecx
    je .t
    shr eax, 1
.t: and eax, 1
    inc eax
    mov ecx, [edi + A3_O]
    cmp byte [ecx + CTL_O], COACH
    jne .b
    inc eax
.b: push eax
    xor esi, esi                        ; a free entry (the table is full: the price path)
    call gk_find
    pop eax
    jz .x
    mov esi, [esp + 4]
    mov [ebx], esi
    mov byte [ebx + 10], 0FFh           ; the row is not built (gk_shot builds it for the goalieSkill it sees)
    mov cl, [edx + 31]                  ; speed = 31 high, finishing = 31 low, ball control = 30 low, tackling = 30 high,
    shr cl, 4                           ; heading = 29 low (stars.nib_get order)
    call .s
    mov [ebx + 5], cl
    mov cl, [edx + 31]
    call .s
    mov [ebx + 6], cl
    mov cl, [edx + 30]
    call .s
    mov [ebx + 7], cl
    mov cl, [edx + 30]
    shr cl, 4
    call .s
    mov [ebx + 8], cl
    mov cl, [edx + 29]
    call .s
    mov [ebx + 9], cl
.x: popad
    popfd
    ret
.s: and cl, 7                           ; cl = min(7, (cl & 7) + al)
    add cl, al
    cmp cl, 7
    jbe .q
    mov cl, 7
.q: ret

; ---- R1: the keeper path of UpdatePlayerShotChanceTable (jumped to: ret = its caller's). The original's side effects:
;      D0 = goalieSkill * 4 (word, its byte first), A0 = kGoalieSkillTables, ebx = D0, eax = the row, esi = A6
gk_shot:
    push ebp
    push edi
    push ecx
    call gk_bp
    xor ecx, ecx                        ; ecx = 0, or a rated live keeper's row
    call gk_live
    jz .o
    push esi
    push ebx
    mov esi, [edi + A4_O]
    call gk_find
    jz .n
    movzx ecx, byte [esi + HDR_GS]
    cmp [ebx + 10], cl
    je .h
    call gk_row                         ; build it for this goalieSkill
.h: mov eax, ebx                        ; the entry's row: GK_R + 60 x entry number
    lea ecx, [ebp + GK_T - GKB]
    sub eax, ecx
    shr eax, 4
    imul eax, eax, ROW
    lea ecx, [ebp + eax + GK_R - GKB]
.n: pop ebx
    pop esi
.o: mov esi, [edi + A4_O]               ; the original, operation for operation (its last flag write: the shl)
    mov al, [esi + HDR_GS]
    mov [edi + D0_O], al
    and word [edi + D0_O], 0FFh
    shl word [edi + D0_O], 2
    lea esi, [edi + KGT_O]
    mov [edi + A0_O], esi
    movzx ebx, word [edi + D0_O]
    mov eax, [esi + ebx]
    jecxz .s
    mov eax, ecx
.s: mov esi, [edi + A6_O]
    mov [esi + TSC], eax
    pop ecx
    pop edi
    pop ebp
    ret

gk_row:                                 ; ebx = the entry, ecx = goalieSkill (0..9: today's tables have 8 rows: min 7)
    pushad
    mov [ebx + 10], cl
    cmp ecx, 7
    jbe .g
    mov ecx, 7
.g: mov [ebx + 4], cl
    mov eax, ebx
    lea edx, [ebp + GK_T - GKB]
    sub eax, edx
    shr eax, 4
    imul eax, eax, ROW
    lea edx, [ebp + eax + GK_R - GKB]   ; edx = the row buffer
    xor ecx, ecx                        ; ecx = word
.w: movzx eax, byte [ebp + ecx + GK_SEL - GKB]
    movzx eax, byte [ebx + eax + 4]     ; the field's idx
    mov esi, [edi + KGT_O + eax * 4]    ; kGoalieSkill<idx>Table (the game's own pointer)
    mov ax, [esi + ecx * 2]
    mov [edx + ecx * 2], ax
    inc ecx
    cmp ecx, ROW / 2
    jb .w
    popad
    ret

; ---- R2: point-blank (UpdatePlayers). Original: esi = A4, al = goalieSkill. Rated + live: al = the one-on-one idx
gk_pb:
    pushfd                              ; (the original sets no flag)
    push ebp
    push edi
    push ebx
    call gk_bp
    mov esi, [edi + A4_O]
    mov al, [esi + HDR_GS]
    call gk_live
    jz .o
    call gk_find
    jz .o
    mov al, [ebx + 8]
.o: pop ebx
    pop edi
    pop ebp
    popfd
    ret

; ---- the claim window's top (setpieces' sp_band, which replaces UpdatePlayers' `cmp ballDefensiveZ, 27`; A6 = the
;      keeper's team): in eax = today's top (27, CALCI PIAZZATI NUOVI: SP_BAND), out eax + CLAIM[heading] - 27 when live
;      and A6's shotChanceTable is a rated keeper's row (gk_shot put it there this frame); everything else kept
gk_cla:
    push ebx
    push ecx
    push edx
    push esi
    push ebp
    push edi
    call gk_bp
    call gk_live
    jz .x
    mov ebx, [edi + A6_O]
    mov ebx, [ebx + TSC]
    lea ecx, [ebp + GK_R - GKB]
    lea edx, [ebp + GK_T - GKB]
    mov esi, NENT
.l: cmp ebx, ecx
    jne .n
    cmp dword [edx], 0
    je .x
    movzx ecx, byte [edx + 9]
    movsx ecx, byte [ebp + ecx + GK_CLD - GKB]
    add eax, ecx
    jmp .x
.n: add ecx, ROW
    add edx, 16
    dec esi
    jnz .l
.x: pop edi
    pop ebp
    pop esi
    pop edx
    pop ecx
    pop ebx
    ret

GK_SEL: db SELW
GK_CLD: db CLAIMW                       ; CLAIM[idx] - 27 (a delta on today's top: CLASSICI 27, NUOVI SP_BAND)
    align 4
GK_T: times NENT * 16 db 0              ; {dd hdr, db gs7, sp, fi, bc, tk, hd, built-for goalieSkill (0FFh none), pad}
GK_R: times NENT * ROW db 0             ; the synthesized rows
"""


def find(p):
    """The four obj1 sites + the obj2 offsets they read (the bytes as patched so far: asserted)."""
    import difficulty as df
    d = p.le.obj_bytes(1)
    t = lambda o: df._t(p, o)
    out, sym = {}, {}
    w = [m.start() for m in re.finditer(rb'\x8b\x35....\xc6\x46\x4c\x00\x8b\x35....\x8a\x46\x66', d, re.S)]
    assert len(w) == 1, ('gkengine: AdjustPlayerSkills goalieSkill = 0', w)
    out['W'] = o = w[0]
    sym['A6_O'], sym['A5_O'] = t(o + 2), t(o + 12)
    # the keeper path below W: gameRandValue, A4 vs topTeamInGame, A3 (asserted shapes, ndisasm 23/11)
    k = d.find(b'\x66\xbb\x07\x00\x66\xf7\xf3', o, o + 0x100)
    assert k > 0, 'gkengine: AdjustPlayerSkills div 7'
    r = k + 7 + 13
    assert d[r:r + 2] == b'\x66\xa1' and d[r + 6:r + 8] == b'\x66\xa3' and d[r + 12:r + 15] == b'\x66\x83\x25' and \
        d[r + 19] == 1 and d[r + 20:r + 22] == b'\x81\x3d' and d[r + 30:r + 32] == b'\x74\x1b', ('gkengine: rnd / top', d[r:r + 32].hex())
    sym['RND_O'], sym['A4_O'], sym['TOP_O'] = t(r + 2), t(r + 22), t(r + 26)
    c = r + 32 + 27 + 8 + 6 + 7
    assert d[c:c + 2] == b'\x8b\x35' and d[c + 6:c + 10] == b'\x80\x7e\x04\x02', ('gkengine: A3 coach', d[c:c + 10].hex())
    sym['A3_O'] = t(c + 2)
    r1 = [m.start() + 8 for m in re.finditer(rb'\xc7\x46\x18....\xc3\x8b\x35....\x8a\x46\x4c\xa2', d, re.S)]
    assert len(r1) == 1, ('gkengine: UpdatePlayerShotChanceTable keeper path', r1)
    out['R1'] = o = r1[0]
    assert d[o + 63:o + 67] == b'\x89\x46\x18\xc3' and d[o + 31:o + 33] == b'\xc7\x05' and d[o + 41:o + 43] == b'\x8b\x35', \
        ('gkengine: R1 shape', d[o:o + 67].hex())
    assert t(o + 2) == sym['A4_O'] and t(o + 59) == sym['A6_O'], 'gkengine: R1 reads A4 / A6'
    sym['D0_O'], sym['A0_O'], sym['KGT_O'] = t(o + 10), t(o + 33), t(o + 37)
    out['R1_FIX'] = [x for x in range(o, o + 67) if t(x) is not None]
    assert len(out['R1_FIX']) == 9, ('gkengine: R1 fixups', out['R1_FIX'])
    r2 = [m.start() + 5 for m in re.finditer(rb'\xe8....\x8b\x35....\x8a\x46\x4c\x28\x05', d, re.S)]
    assert len(r2) == 1, ('gkengine: point-blank', r2)
    out['R2'] = r2[0]
    assert t(r2[0] + 2) == sym['A4_O']
    for k_ in sym:
        assert sym[k_] and sym[k_][0] == 2, ('gkengine: obj2 operand', k_, sym[k_])
    return out, {k_: (0, v[1]) for k_, v in sym.items()}


def _sym(p):
    import difficulty as df
    import gameplay
    import setpieces as sp
    s, sym = find(p)
    L = sp.LABELS
    sym.update({n + '_': (4, L[n]) for n in ('SPB', 'SP_OK', 'PR_D')})
    sym.update(TRG_O=(0, df.SYMS['TRG'][1]), GP_=gameplay.gp_gksk(), HDR_GS=(0, HDR_GS), REC_A5=(0, REC_IN_A5),
               TSC=(0, TSC), NENT=(0, NENT), ROW=(0, ROW), COACH=(0, COACH), CTL_O=(0, 4), CLAIM_TODAY=(0, CLAIM_TODAY))
    return s, sym


def asm_src():
    import gkskill
    return (f'%define FORCE {int(forced())}\n%define SELW {", ".join(map(str, SEL))}\n'
            f'%define CLAIMW {", ".join(str(c - CLAIM_TODAY) for c in CLAIM)}\n' + ASM.replace('RATED_HERE', gkskill.RATED_ASM, 1))


TRAMP = 3 * 4 + 5                        # the cave: 3 x (push k, jmp short common) + jmp near gk_disp


def patch(p, lang):
    if not on():
        return None
    import difficulty as df
    import setpieces as sp
    import swreg
    assert sp.LABELS.get('SPB'), 'gkengine: after setpieces.patch'
    if forced():
        import modver
        assert modver.is_test(), 'GKSK_FORCE is a TEST build switch'
    at = swreg.GKSK_AT
    s, sym = _sym(p)
    asm = asm_src()
    code, fix, rel = nasmcave.assemble_obj(asm, at, sym, 4)
    lab = nasmcave.labels(asm, at, sym)
    assert not fix and not rel, ('GKSK: no fixups of its own (obj2 through setpieces\' SPB)', fix, rel)
    assert lab['gk_rated'] == LABELS['gk_rated'][1], 'GKSK: gk_rated at the band start (STARS links it by address)'
    left = swreg.GKSK_END - at - len(code)
    assert left >= 256, ('GKSK: floor 256 B', len(code))
    assert p.le.obj(4).npages * 0x1000 >= swreg.GKSK_END, 'GKSK: obj4 pages (patch.py)'
    assert not any(p.get(4, at, swreg.GKSK_END - at)), 'GKSK band not free'
    p.put(4, at, code)
    # R1: the keeper path becomes the trampoline (its 9 fixups dropped); entry k at R1 + 4k, common at R1 + 16
    r1 = s['R1']
    g = p.get(1, r1, 67)
    assert g[63:] == b'\x89\x46\x18\xc3' and g[6:9] == b'\x8a\x46\x4c', ('GKSK: R1 bytes (somebody hooked it?)', g.hex())
    for x in s['R1_FIX']:
        p.remove(1, x)
    cave = bytearray()
    for k in range(3):
        cave += bytes([0x6A, k, 0xEB, (12 - (4 * k + 4)) & 0xFF])
    p.put(1, r1, bytes(cave) + b'\xCC' * (67 - len(cave)))
    p.branch(1, r1 + 12, 0xE9, 4, lab['gk_disp'])
    assert 12 + 5 == TRAMP and lab['gk_clj'] == at + 16 and sp.LABELS.get('sp_band'), 'GKSK: the trampoline / the sp_band slot'
    # W / R2 / R3: call their entry (intra-obj1, no record); their fixups dropped
    for key, n, k, want in (('W', 10, 2, b'\x8b\x35'), ('R2', 9, 1, b'\x8b\x35')):
        o = s[key]
        assert p.get(1, o, len(want)) == want, ('GKSK: site', key, p.get(1, o, n).hex())
        for x in range(o, o + n):
            if df._t(p, x) is not None:
                p.remove(1, x)
        p.branch(1, o, 0xE8, 1, r1 + 4 * k, n=n)
    LABELS.clear()
    LABELS.update({'gk_rated': (4, lab['gk_rated'])})
    LABELS.update({k: (4, v) for k, v in lab.items() if k.startswith(('GK_', 'gk_'))})
    SITES.clear()
    SITES.update({k: (1, v) for k, v in s.items() if k in ('W', 'R1', 'R2')})
    print(f'exe: KEEPER SKILLS (GKSK{", FORCE" if forced() else ""}): obj4+{at:#x} ({len(code)} B, {left} B left); obj1 '
          f'W {s["W"]:#x}, R1 {r1:#x} (trampoline, 1 rel record, 9 fixups dropped), R2 {s["R2"]:#x}; the claim top through setpieces\' sp_band (GKE + 16)')
    return at + len(code)


SITES = {}
SYMS = SITES                             # (hosttest syms.json: the obj1 sites W / R1 / R2)
