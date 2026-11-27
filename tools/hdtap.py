"""4.3 HEADERS DOUBLE TAP (backlog-43 row 61; internal/handoff/header-hold-43-design.md (c) "tap-tap TO jump", MC GO
26/11 with conditions 1-7; Davide 26/11 "va bene 2": the JUMPING header = the FIRE jump on a high ball).

The rule (OPTIONS -> GAMEPLAY PERSONALIZZATO -> page 2 -> HEADERS = DOUBLE TAP, GP_HDTAP; default NORMAL = today):
a human team's JUMP press (the game's own PlayerAttemptingJumpHeader, unchanged) that comes at most HD_N team updates
after an earlier FIRE press of the same team which DID NOTHING arms a latch on the jumper (the owner: the team's
controlled player at that press - control leaves him at once, step 0). His header goes DOWN (JZ_NEW + sp_head's HEADING
placement, as RUOLI's down) when the contact is in his attacking box (trhead's tr_zone & 2). Everything else is exactly
today's slot 0 (tr_hdown: 4.2's verdict - RUOLI SI's box rule, CALCI PIAZZATI REALISTICI / ARCADE): one press, a
contact outside the box, the CPU, a non-owner, OFF, SWOS++ / ORIGINALE (SP_OK 0). Only the jump header's JZ store and
sp_head see the verdict: the diving header (DoFlyingHeader: stick to the side / none) keeps the original deltaZ
(setpieces' sp_fz asks nothing, 4.3 a775985), the lob keeps DoLobHeader's, the static header is not in
PlayerHittingJumpHeader at all.

HD_N = 10 team updates (20 frames, 286 ms; MC 26/11): measured with spmeter SP_METER_NEAR (19 forced-corner matches,
21 contacts): the ball is in the jump's range (ballDistance <= 2450, z >= 8: from then on ANY press with a direction IS
the jump) ~6 team updates before contact, so the first press must come before that and within HD_N of the jump; a
window of >= 2 team updates for 47% of crosses with N = 6, 85-90% with N = 10. Changing N = a ruling (Marco's feedback).

"Did nothing": after the press's UpdatePlayers the team's controlled player of that update is still PL_NORMAL and his
team did not have the ball (playerHasBall) - a press that slid, jumped, static-headed or played the ball never arms.
No swallow: the jump press and its release are a single press's (MC 26/11: T5 proves it).

Sites: the two `call UpdatePlayers` of UpdateAndApplyTeamControls (obj1, rel32 -> hd_up: state per team update) and
trhead's jump-table slot 0 (tr_hdownj -> hd_front: the front, then tr_hdown). Band HDTT (swreg.HDTT_AT..HDTT_END,
MC's 43-mktx: 0x34200..0x34600). State per team: HDS bytes.
"""
import os
import re

import nasmcave

HD_N = 10                                # team updates between the two presses (MC 26/11; the measure above)


def band():
    import swreg
    return swreg.HDTT_AT, swreg.HDTT_END


RED = {'window': 1, 'acting': 2, 'box': 3, 'owner': 4, 'noedge': 5}


def red():
    """HD_RED (test builds only, modver TEST_VARS): the red builds MC 26/11 asked for - window ignored / an acting press
    arms / box off / owner gate off / armed with no earlier press. Each must FAIL header_tt or trhd_check."""
    v = os.environ.get('HD_RED', '')
    return RED[v] if v else 0


def on():
    """HD_NOLINK=1 (a test build switch, never a release): the band not linked, the HEADERS row kept - trhd_structural's
    NEW with HDTAP off (REF = TRHD_NOLINK=1; 43-tt 27/11)."""
    import gameplay
    import trhead
    return bool(gameplay.on() and gameplay.headers() and trhead.on() and not os.environ.get('HD_NOLINK'))


ASM = r"""
; ---- the per-team-update stub (replaces `call UpdatePlayers` at both sites; A6 = the team, its fire fields fresh)
hd_up:
    pushad
    call near SP_BASE_
    mov edi, [ebp]                      ; obj2
    mov esi, [edi + A6T_O]              ; the team
    call hd_st                          ; ebx = its state
    mov [dword ebp + HD_CUR - SPB_], ebx
    mov byte [dword ebp + HD_E - SPB_], 0
    cmp byte [dword ebp + GP_HDTAP_ - SPB_], 0
    je .clr
    test byte [dword ebp + SP_OK_ - SPB_], 1    ; (SWOS++ / GAMEPLAY ORIGINALE: today)
    jz .clr
    cmp word [esi + 4], 0               ; playerNumber: a CPU team
    je .clr
    cmp word [edi + GSP_O], 100         ; gameStatePl: a dead ball / half time clears
    jne .clr
    inc word [ebx + S_UPD]
    mov eax, [ebx + S_OWN]              ; the owner landed (left PL_JUMP_HEADING): owner / latch end
    test eax, eax
    jz .e
    cmp byte [eax + 0Ch], 9
    je .e
    mov dword [ebx + S_OWN], 0
    mov byte [ebx + S_LAT], 0
.e: cmp byte [esi + 33h], 0             ; fireThisFrame: a press edge this update
    je .go
    mov eax, [esi + 20h]                ; the controlled player now (who acts on this press)
    test eax, eax
    jz .go
    mov [dword ebp + HD_CTL - SPB_], eax
    mov cl, [eax + 0Ch]
    mov [dword ebp + HD_PST - SPB_], cl
    mov cl, [esi + 28h]                 ; playerHasBall (the press may play the ball)
    mov [dword ebp + HD_HB - SPB_], cl
    xor ecx, ecx                        ; armed: an earlier press that did nothing, <= HD_N updates ago
%if HD_RED == 5
    inc ecx                             ; (RED 5: armed with no earlier press)
%endif
    mov ax, [ebx + S_LAST]
    cmp ax, 0FFFFh
    je .a
    mov dx, [ebx + S_UPD]
    sub dx, ax
%if HD_RED != 1
    cmp dx, HD_N                        ; (RED 1: the window ignored)
    ja .a
%endif
    mov ecx, 1
.a: mov [dword ebp + HD_ARM - SPB_], cl
    mov byte [dword ebp + HD_E - SPB_], 1
    jmp .go
.clr:mov dword [ebx + S_OWN], 0
    mov byte [ebx + S_LAT], 0
    mov word [ebx + S_LAST], 0FFFFh
.go:popad
    call near UPDATEPLAYERS_
    pushad
    call near SP_BASE_
    cmp byte [dword ebp + HD_E - SPB_], 0
    je .x
    mov ebx, [dword ebp + HD_CUR - SPB_]
    mov eax, [dword ebp + HD_CTL - SPB_]
    cmp byte [eax + 0Ch], 9             ; he jumped on this press (PL_JUMP_HEADING now, not before): the owner
    jne .nj
    cmp byte [dword ebp + HD_PST - SPB_], 9
    je .nj
    mov [ebx + S_OWN], eax
    mov cl, [dword ebp + HD_ARM - SPB_]
    mov [ebx + S_LAT], cl
    jmp .no
.nj:
%if HD_RED != 2
    cmp byte [eax + 0Ch], 0             ; did nothing: still PL_NORMAL and no ball -> a first press (RED 2: any press)
    jne .no
    cmp byte [dword ebp + HD_HB - SPB_], 0
    jne .no
%endif
    mov cx, [ebx + S_UPD]
    mov [ebx + S_LAST], cx
    jmp .x
.no:mov word [ebx + S_LAST], 0FFFFh     ; (a jump press, or a press that acted: never a first press)
.x: popad
    ret

; ---- esi = a team (TeamGeneralInfo), edi = obj2 -> ebx = its state (the top team's first)
hd_st:
    lea ebx, [dword ebp + HD_S - SPB_]
    push eax
    lea eax, [edi + TOP_O]
    cmp esi, eax
    pop eax
    je .t
    add ebx, HDS
.t: ret

; ---- trhead's slot 0 (setpieces' sp_jz / sp_head: "does this header go down?"; ebp the caller's, saved by it).
;      The tap-tap down first, else tr_hdown as today (its RUOLI NO tail = sp_on). ZF = 0: down
hd_front:
    call near SP_BASE_
    cmp byte [dword ebp + GP_HDTAP_ - SPB_], 0
    je .t
    test byte [dword ebp + SP_OK_ - SPB_], 1
    jz .t
    push eax
    push ebx
    push esi
    push edi
    mov eax, [ebp]
    mov esi, [eax + A1_O]               ; the header
    mov edi, eax
    push esi
    mov esi, [eax + A6T_O]              ; his team
    call hd_st
    mov edi, esi
    pop esi
    cmp byte [ebx + S_LAT], 0
    je .n
%if HD_RED != 4
    cmp esi, [ebx + S_OWN]              ; (RED 4: the owner gate off)
    jne .n
%endif
%if HD_RED != 3
    call near TR_ZONE_                  ; (esi the sprite, edi the team -> al; every other register kept; RED 3: the
    test al, 2                          ;  box off) his attacking box
    jz .n
%endif
    pop edi
    pop esi
    pop ebx
    pop eax
    test esp, esp                       ; (ZF = 0: down)
    ret
.n: pop edi
    pop esi
    pop ebx
    pop eax
.t: jmp near TR_HDOWN_

align 4
    db 'HDTT'
HD_CUR: dd 0                            ; this update's state (between the halves of hd_up)
HD_CTL: dd 0                            ; this press's controlled player
HD_E: db 0                              ; 1 = a press edge this update
HD_ARM: db 0                            ; 1 = it is the second of a tap-tap
HD_PST: db 0                            ; his playerState before UpdatePlayers
HD_HB: db 0                             ; his team had the ball
HD_S:                                   ; per team (top, bottom): HDS bytes
%rep 2
    dd 0                                ; +0 S_OWN the jumper of an armed / plain jump press (0 none)
    dw 0                                ; +4 S_UPD this team's update counter
    dw 0FFFFh                           ; +6 S_LAST the update of the last press that did nothing (FFFF none)
    db 0                                ; +8 S_LAT 1 = the owner's header may go down
    db 0, 0, 0
%endrep
"""
STATE = dict(S_OWN=0, S_UPD=4, S_LAST=6, S_LAT=8, HDS=12)


def find(p):
    """The two `call UpdatePlayers` of UpdateAndApplyTeamControls (obj1): the routine is the target of the call right
    after `mov word [esi + fireCounter], 0` (66 C7 46 36 00 00) and before `mov esi, A6` / `mov ax, [esi + ...]`, both
    sites alike; every call to it in obj1 = exactly those two (UpdatePlayers has no other caller)."""
    import difficulty as df
    import trhead
    d = p.le.obj_bytes(1)
    _, spc = trhead.sp_sites(p)
    a6 = (2, spc['A6T_O'])
    rt = lambda o: o + 5 + int.from_bytes(d[o + 1:o + 5], 'little', signed=True)
    first = [m.start() + 6 for m in re.finditer(rb'\x66\xc7\x46\x36\x00\x00\xe8....\x8b\x35....\x66\x8b\x46', d, re.S)
             if df._t(p, m.start() + 13) == a6]
    assert len(first) == 2 and rt(first[0]) == rt(first[1]), ('UpdateAndApplyTeamControls: call UpdatePlayers x 2', first)
    upd = rt(first[0])
    hits = [m.start() for m in re.finditer(rb'\xe8', d) if m.start() + 5 <= len(d) and rt(m.start()) == upd]
    assert hits == first, ('UpdatePlayers: no other caller', hits)
    return hits, upd


def patch(p, lang):
    if not on():
        return None
    import difficulty as df
    import gameplay
    import setpieces as sp
    import trhead
    assert trhead.LABELS.get('tr_hdownj'), 'hdtap: after trhead.patch'
    at, end = band()
    sites, upd = find(p)
    for o in sites:                                     # (nobody else hooks these 5 bytes: step 0 + 43-int recheck)
        g = p.get(1, o, 5)
        assert g[0] == 0xE8 and o + 5 + int.from_bytes(bytes(g[1:5]), 'little', signed=True) == upd, (o, bytes(g).hex())
    _, spc = trhead.sp_sites(p)
    top = trhead.SYMS['TOP'][1]                         # (obj2: the top team's structure, from trhead's own pass)
    L, T = sp.LABELS, trhead.LABELS
    sym = {'A1_O': (0, spc['A1_O']), 'A6T_O': (0, spc['A6T_O']), 'GSP_O': (0, spc['GSP_O']), 'TOP_O': (0, top),
           'HD_N': (0, HD_N), 'HD_RED': (0, red()), **{k: (0, v) for k, v in STATE.items()},
           'SPB_': (4, L['SPB']), 'SP_OK_': (4, L['SP_OK']), 'SP_BASE_': (4, L['sp_base']),
           'GP_HDTAP_': gameplay.gp_hdtap(), 'TR_ZONE_': (4, T['tr_zone']), 'TR_HDOWN_': (4, T['tr_hdown']),
           'UPDATEPLAYERS_': (1, upd)}
    code, fix, rel = nasmcave.assemble_obj(ASM, at, sym, 4)
    lab = nasmcave.labels(ASM, at, sym)
    assert not fix and len(rel) == 1, ('HDTT: only the call to UpdatePlayers is relocated', fix, rel)
    left = end - at - len(code)
    assert left >= 256, ('HDTT: floor 256 B', len(code))
    assert p.le.obj(4).npages * 0x1000 >= end, 'HDTT: obj4 pages (patch.py)'
    assert not any(p.get(4, at, end - at)), 'HDTT band not free'
    p.put(4, at, code)
    for o, t_obj, t_off in rel:
        p.add_rel(4, at + o, t_obj, t_off)
    j = T['tr_hdownj']                                  # trhead's slot 0: `jmp near tr_hdown` -> `jmp near hd_front`
    g = p.get(4, j, 5)
    assert g[0] == 0xE9 and j + 5 + int.from_bytes(bytes(g[1:5]), 'little', signed=True) == T['tr_hdown'], bytes(g).hex()
    p.put(4, j + 1, (lab['hd_front'] - j - 5).to_bytes(4, 'little', signed=True))
    for o in sites:
        df._hook(p, o, 5, 5, lab['hd_up'])
    LABELS.clear()
    LABELS.update(lab)
    print(f'exe: headers DOUBLE TAP: code obj4+{at:#x} ({len(code)} B, {left} B left), 2 obj1 sites (call UpdatePlayers '
          f'{sites[0]:#x}, {sites[1]:#x}), trhead slot 0 -> hd_front; HD_N {HD_N}' + (f'; RED {os.environ["HD_RED"]}' if red() else ''))
    return at + len(code)


LABELS = {}
