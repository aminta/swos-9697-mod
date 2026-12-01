"""4.2 set-piece TAKERS (Davide 15/11: (A) + (B) + (C) approved; MC 15/11 storage option (1); band TAKERS, obj4
swreg.TAKERS_AT..TAKERS_END, 42-obj4freeze). Study: internal/handoff/setpiece-takers-study.md section 7 (1).

The game has no taker: a position table per gameState puts one lineup slot N next to the ball (corner L 5, R 2; free
kick LEFT1..3 9, CENTER 10, RIGHT1..3 6; penalty 10) and the nearest player becomes the controlled one, who kicks.
The hook (UpdatePlayers @@not_in_free_kick_state: `mov esi, A1` / `mov ax, [esi + playerOrdinal]` / `mov D0, ax`,
the kicking team's per-player position lookup) swaps the chosen taker's ordinal T with N, so T walks to the ball and
the whole original chain (controlled player, CPU fire, human kick) is unchanged, for human and CPU teams.

Who is T: per team side (the in-match team, topTeamInGame / bottomTeamInGame) and role (0 free kicks, 1 penalties,
2 corners) an ordered list of 3 file player indexes (PlayerInfo.playerIndex, the TeamFile slot: it follows the player
through substitutions and formation changes); T = the first of the list on the pitch (ordinal 2..11, not sent away),
else the original slot. 0xFF = an empty pick.

Gate: TK_W (TIRATORI AUTOMATICI 0 = the original game / SCELTI 1; the GAMEPLAY page's row, Panchina), a kick-off
without SWOS++ (setpieces SP_OK), not a training game unless a set-piece practice (setpieces PR_D). TK_W 0: the stub
does the original three instructions only.

Test switches (modver TEST_VARS): TAKERS_TEST=1 (TK_W starts at 1) and TAKERS_LIST='fk:a,b,c;pen:a,b,c;cor:a,b,c'
(file player indexes, the same list for both sides) - the harness also pokes TK_TAB through the 'TAKR' tag.
"""
import os
import re
import struct

import nasmcave

TAG = b'TAKR'
ROLES = ('fk', 'pen', 'cor')
# nearest kicking-team ordinal per gameState 4..14 (study sections 2, 3, 5); 13 = ST_FOUL (no table): 0 = no swap
NEAR = (5, 2, 9, 9, 9, 10, 6, 6, 6, 0, 10)
ROLE = (2, 2, 0, 0, 0, 0, 0, 0, 0, 0xFF, 1)
TK_SV_SIZE = 27         # the save item 'TK' (MC 15/11: index + 16-bit name hash per pick)
TK_NS = 8               # session table entries (friendlies / cups / careers in one session; the career club's goes to
                        # the save item 'TK')


TK_CODE_LEN = 906                       # engine (A)'s code, the gate (MC 26/11): 905 B in 43-int (65d2639); 906 since
                                        # tk_fill uses a team's session entry whoever controls it (b700c63, MC 26/11 option 1:
                                        # a coach-only ALLENA club's TIRATORI picks are used; host twin tk_fill_twin.py)


UNP = {}                                # (4.3 A1 in place: the UnpackMenu site, tk_unp, TKUI used / left; the harness)


def unp_site(p):
    """4.3 A1 in place: UnpackMenu's end `mov endOfMenu, eax; sub A1, offset g_currentMenu; mov eax, A1;
    mov menuSize, eax; retn` (one site; the original exe's fixups name endOfMenu / g_currentMenu / menuSize)."""
    import re
    d1 = bytes(p.le.obj_bytes(1))
    m = [x for x in re.finditer(rb'\xA3....\x81\x2D........\xA1....\xA3....\xC3', d1, re.S)]
    assert len(m) == 1, ('takers: UnpackMenu\'s end', len(m))
    a = m[0].start()
    t = {k: p.target(1, a + o) for k, o in (('endmenu', 1), ('a1', 7), ('curmenu', 11), ('a1b', 16), ('menusize', 21))}
    assert all(v[0] == 2 for v in t.values()) and t['a1'] == t['a1b'], t
    return dict(site=a + 20, endmenu=t['endmenu'][1], curmenu=t['curmenu'][1], menusize=t['menusize'][1])


def on():
    """Linked with the set-piece band (the OPTIONS rows: DIFF_TEST builds and the release)."""
    import setpieces
    return setpieces.on()


def test_start():
    v = os.environ.get('TAKERS_TEST')
    return int(v) if v else 0


def test_list():
    """TAKERS_LIST -> 2 sides x 3 roles x 3 picks (bytes, 0xFF = none)."""
    t = [[[0xFF] * 3 for _ in ROLES] for _ in range(2)]
    for part in filter(None, (os.environ.get('TAKERS_LIST') or '').split(';')):
        k, v = part.split(':')
        picks = [int(x) for x in v.split(',') if x != '']
        assert k in ROLES and len(picks) <= 3 and all(0 <= x < 16 for x in picks), ('TAKERS_LIST', part)
        for side in t:
            side[ROLES.index(k)][:len(picks)] = picks
    return t


def find(p):
    """The hook site (obj1) and the obj2 offsets: `mov esi, A1` / `mov ax, [esi + 2]` / `mov D0, ax` / `sub D0, 1`,
    and the `mov eax, lastTeamPlayedBeforeBreak` / `cmp A6, eax` / `jz` to it just before."""
    import difficulty as df
    d = p.le.obj_bytes(1)
    t = lambda o: df._t(p, o)
    sym = df.SYMS                       # (difficulty's hooks are in: its find() needs the original bytes)
    a1 = (2, sym['D0_'][1] + 4 * 9)
    d0 = sym['D0_']
    a6 = sym['A6_']
    m = [x.start() for x in re.finditer(rb'\x8b\x35....\x66\x8b\x46\x02\x66\xa3....\x66\x83\x2d....\x01', d, re.S)]
    m = [o for o in m if t(o + 2) == a1 and t(o + 12) == d0 and t(o + 19) == d0]

    def lts(site):                      # (`mov eax, lastTeamPlayedBeforeBreak` / `cmp A6, eax` / `jz site`)
        w = d[site - 0x200:site]
        return [site - 0x200 + x.start() for x in re.finditer(rb'\xa1....\x39\x05....\x0f\x84', w, re.S)
                if t(site - 0x200 + x.start() + 7) == a6
                and site - 0x200 + x.start() + 17 + struct.unpack_from('<i', w, x.start() + 13)[0] == site]
    m = [(o, lts(o)) for o in m]
    m = [(o, lt) for o, lt in m if len(lt) == 1]
    assert len(m) == 1, ('takers: @@not_in_free_kick_state', [hex(x) for x, _ in m])
    site, lt = m[0]
    ltp = t(lt[0] + 1)
    assert ltp and ltp[0] == 2, ltp
    # @@check_for_penalty_shootout: `cmp A6, offset bottomTeamData` / jnz (topTeamData = bottom - sizeof 91h)
    bt = [site - 0x200 + x.start() for x in re.finditer(rb'\x81\x3d........\x75', d[site - 0x200:lt[0]], re.S)]
    bt = [t(o + 6) for o in bt if t(o + 2) == a6]
    assert len(bt) == 1 and bt[0][0] == 2, ('takers: bottomTeamData', bt)
    # InitializeInGameTeamsAndStartGame: mov eax, A1 / mov gameTeam1, eax / mov eax, A2 / mov gameTeam2, eax /
    # mov eax, A1 / mov A0, eax (gameTeam1 = topTeamInGame's file)
    a2, a0 = (2, d0[1] + 4 * 10), (2, d0[1] + 4 * 8)
    # (raw operands, obj_bytes = the original exe: another module may hook this place before us)
    dw = lambda v: re.escape(struct.pack('<I', v))
    gt = [x for x in re.finditer(rb'\xa1' + dw(a1[1]) + rb'\xa3(....)\xa1' + dw(a2[1]) + rb'\xa3(....)\xa1' + dw(a1[1])
                                 + rb'\xa3' + dw(a0[1]), d, re.S)]
    assert len(gt) == 1, ('takers: gameTeam1 / 2', gt)
    g1, g2 = [(2, struct.unpack('<I', gt[0].group(k))[0]) for k in (1, 2)]
    assert g1[0] == 2 and g2 == (2, g1[1] + 4), (g1, g2)
    # PlayTrainingGame: mov g_trainingGame, 1 / mov A0, offset careerTeam / mov D0, 1 / mov D1, 2 / call
    ct = [x for x in re.finditer(rb'\x66\xc7\x05' + dw(sym['TRG'][1]) + rb'\x01\x00\xc7\x05' + dw(a0[1])
                                 + rb'(....)\x66\xc7\x05' + dw(d0[1]) + rb'\x01\x00\x66\xc7\x05', d, re.S)]
    assert len(ct) == 1, ('takers: careerTeam', ct)
    import blond
    tig = blond.topteam(p)
    assert tig[0] == 2, tig
    return site, dict(A1_O=a1[1], D0_O=d0[1], A6_O=a6[1], LTP_O=ltp[1], TOPT_O=bt[0][1] - 0x91, GT1_O=g1[1], TOPIG_O=tig[1],
                      CTEAM_O=struct.unpack('<I', ct[0].group(1))[0])


def find_ctl(p):
    """UpdateControlledPlayer @@check_closest_active_player: `cmp A3, 0` / `jz` / `mov esi, A6` /
    `mov ax, [esi + ballOutOfPlay]` / `or ax, ax` / `jz` / `mov esi, A6` / `mov eax, [esi + controlledPlayer]` /
    `cmp A3, eax` -> the hook site (the `mov esi, A6`, 10 B), A3's offset, ballOutOfPlay."""
    import difficulty as df
    d = p.le.obj_bytes(1)
    d0 = df.SYMS['D0_'][1]
    a3, a6 = d0 + 4 * 11, df.SYMS['A6_'][1]
    dw = lambda v: re.escape(struct.pack('<I', v))
    m = [x for x in re.finditer(rb'\x83\x3d' + dw(a3) + rb'\x00\x0f\x84....\x8b\x35' + dw(a6) + rb'\x66\x8b\x46(.)'
                                rb'\x66\x0b\xc0\x0f\x84....\x8b\x35' + dw(a6) + rb'\x8b\x46\x20\x39\x05' + dw(a3), d, re.S)]
    assert len(m) == 1, ('takers: @@check_closest_active_player', m)
    return m[0].start() + 13, dict(A3_O=a3, BOOP=m[0].group(1)[0])



def find_bench(p):
    """4.3 takers (B) + (C), the CHI TIRA? window = the game's own bench line-up list (g_subsState 4, the list before
    the formation menu: DrawSubstitutesMenu, the keeper row never reached by the cursor). Sites (obj1, each pattern
    unique in the 8 exes, the original bytes - obj_bytes):
    - OPEN: BenchCheckControls @@set_bench_variables' `mov benchWriteOnly02, 35` (9 B) before its jmp - the bench entered;
    - MPH: MarkPlayersMenuHandler's `mov eax, benchTeamGame` (5 B) - the list's controls (state 4);
    - TTL: DrawSubstitutesMenuEntry's `mov A0, offset aFormation` (10 B) - the list's first row (the title);
    - ESC: MainKeysCheck's `cmp word ptr D0, 1` (8 B) - ESC while the window is open shuts it (not the match).
    And the obj2 variables + the obj1 routines the window calls (LeaveSubsMenu, SubsBenchOff,
    UpdateSubstitutePlayerIndices, UpdatePlayerToBeSubstitutedPosition)."""
    d = bytes(p.le.obj_bytes(1))
    if not hasattr(p.le, '_tk_fx1'):            # (the ORIGINAL exe's obj1 fixups: earlier modules' hooks drop some)
        p.le._tk_fx1 = {so: (to, tf) for sob, so, _, to, tf, *_ in p.le.fixups() if sob == 1}
    t = p.le._tk_fx1.get

    def one(pat, what, ok=lambda o: True):
        m = [x.start() for x in re.finditer(pat, d, re.S) if ok(x.start())]
        assert len(m) == 1, ('takers B/C: ' + what, [hex(x) for x in m])
        return m[0]
    rel = lambda j: j + 4 + struct.unpack_from('<i', d, j)[0]
    w = rb'\x66\xc7\x05....'
    o = one(rb'\xa1....\xa3....' + w + rb'\xff\xff' + w + rb'\x00\x00' + w + rb'\x00\x00' + w + rb'\x01\x00' + w + rb'\x01\x00'
            + w + rb'\x1e\x00' + w + rb'\x0f\x00', '@@init_bench_vars')
    g = dict(A0=t(o + 1), BTG=t(o + 6), POS=t(o + 13), SST=t(o + 22), INS=t(o + 58))
    q = one(w + rb'\x27\x00' + w + rb'\x1a\x00' + w + rb'\x23\x00\xe9', '@@set_bench_variables tail')
    g['BWO2'] = t(q + 21)
    f = one(w + rb'\xff\xff' + w + rb'\x04\x00' + w + rb'\x01\x00' + w + rb'\x01\x00' + w + rb'\xff\xff' + w + rb'\xff\xff',
            '@@go_to_formation_menu')
    assert t(f + 12) == g['SST'] and t(f + 48) == g['POS'], 'takers B/C: @@go_to_formation_menu vars'
    g['SEL'], g['ORD'] = t(f + 3), t(f + 39)
    mph = [j + 14 + struct.unpack_from('<i', d, j + 10)[0] for j in
           (x.start() for x in re.finditer(rb'\x66\x83\x3d....\x04\x0f\x84', d, re.S)) if t(j + 3) == g['SST']]
    mph = sorted({x for x in mph if d[x] == 0xA1 and t(x + 1) == g['BTG'] and d[x + 10:x + 12] == b'\xc7\x05'
                  and d[x + 20:x + 22] == b'\x66\xa1' and t(x + 22) == g['POS']})
    assert len(mph) == 1, ('takers B/C: MarkPlayersMenuHandler', mph)
    u = one(rb'\x66\xa1....\x66\xa3....\x66\x83\x3d....\x02\x0f\x84....\x66\x83\x3d....\x06\x0f\x84....\x66\x83\x3d....\x04',
            'UpdateSubstitutePlayerIndices')
    sbo = rel(u + 22)
    assert rel(u + 36) == sbo, 'takers B/C: SubsBenchOff'
    k = one(w + rb'\x01\x00\xe8....\xe9', 'UpdatePlayerToBeSubstitutedPosition',
            lambda x: u < x < u + 0x200 and t(x + 3) == g['ORD'])
    upt = rel(k + 10)
    lv = one(rb'\xe8....' + w + rb'\x01\x00' + w + rb'\x37\x00' + w + rb'\x01\x00\xe8....' + w + rb'\x00\x00' + w + rb'\x00\x00'
             + w + rb'\x00\x00', 'LeaveSubsMenu')
    assert t(lv + 58) == g['INS'], 'takers B/C: LeaveSubsMenu'
    g['B1'], g['B2'] = t(lv + 40), t(lv + 49)
    sf = one(rb'\xa0....\x0a\xc0\x74.\x66\xa1....\x66\xa3....\x66\x83\x05....\x01\x66\xa1....\x66\xa3', 'subsFire')
    g['SFIRE'], g['SFT'] = t(sf + 1), t(sf + 11)
    a = one(rb'\x66\x83\x3d....\x04\x0f\x85....\x66\x83\x3d....\xff\x0f\x85....\xc7\x05........', 'aFormation',
            lambda x: t(x + 3) == g['SST'] and t(x + 30) == g['A0'])
    g['AFORM'] = t(a + 34)
    import difficulty as df
    d0 = df.SYMS['D0_']
    e = one(rb'\x66\x83\x3d....\x01\x0f\x85....\x66\xa1....\x66\x0b\xc0\x0f\x85....\x66\xa1(....)\x66\x0b\xc0\x0f\x84....'
            rb'\x66\xc7\x05\1\x00\x00', 'MainKeysCheck ESC', lambda x: t(x + 3) == d0)
    assert g['A0'] == (2, d0[1] + 32) and all(v and v[0] == 2 for v in g.values()), g
    sites = dict(OPEN=(q + 18, 9), MPH=(mph[0], 5), TTL=(a + 28, 10), ESC=(e, 8))
    for n, (at, ln) in sites.items():           # (another module's hook there first: refuse)
        assert p.get(1, at, ln) == d[at:at + ln], ('takers B/C: site already patched', n, hex(at))
    c = {n + '_O': v[1] for n, v in g.items()}
    c.update(LEAVE=lv, SBO=sbo, UPD=u, UPT=upt, **{n + '_RET': at + 5 for n, (at, ln) in sites.items()})
    return sites, c


ASM = r"""
    jmp tk_kick                         ; (TAKERS_AT + 0: setpieces' sp_set calls it at every kick-off)
align 4
TKB: dd 0                               ; (anchor; obj2's base = setpieces' [SPB]: no fixup of its own, MC padding 15/11)
TAGS: db 'TAKR'
TK_TABP: dd TK_TAB - TKB                ; (the harness: TAKR tag + 4 = TK_TAB's offset from TKB)
TK_W: db TK_START                       ; TIRATORI: 0 AUTOMATICI (the original game) / 1 SCELTI
TK_LAST: db 0                           ; (harness: the last swap, T | N << 4; 0 none)
TK_NSW: dw 0                            ; (harness: swaps done, wraps)
TK_CT: db 0                             ; the resolved taker T of this break (0 none): tk_ctl keeps him controlled
TK_CG: db 0                             ; (its gameState - 4)
TK_NCT: dw 0                            ; (harness: tk_ctl overrides, wraps)
align 4
TK_CTT: dd 0                            ; (its team: TeamGeneralInfo)
align 4
TK_SIDE: dd 0, 0                        ; the in-match team (inGameTeamPtr) of side 0 / 1; 0 = any (TAKERS_LIST)
TK_TAB: db @TKL@                          ; side x role x pick: file player index, 0FFh = none
TK_NEAR: db @NEARL@
TK_ROLE: db @ROLEL@
align 4
TK_SES: times TK_NS * 11 db 0           ; the session table: TK_NS x {u16 globalTeamNumber + 1 (0 free), 9 picks + 1}
TK_SNX: db 0                            ; (the next slot to reuse when full)
TK_RS: db 0, 0, 0, 3, 3, 3, 6, 6, 6     ; (a slot's role start)
TK_BS: db 0
TK_BI: db 0
TK_SO: db 0
align 4
TK_SPR: dd 0
TK_SV: times 27 db 0                    ; the career save item 'TK': 9 x {u8 file index + 1 (0 none), u16 name hash}
align 4

; ---- eax = key (globalTeamNumber + 1) -> edi = its session entry, or 0 (tk_ent); tk_alloc: found or a new one
;      (TK_SNX's slot when full; picks cleared). ebp = TKB; ecx kept
tk_ent:
    push ecx
    lea edi, [ebp + TK_SES - TKB]
    mov ecx, TK_NS
.l: cmp [edi], ax
    je .x
    add edi, 11
    dec ecx
    jnz .l
    xor edi, edi
.x: pop ecx
    ret
; ---- the kick-off (setpieces sp_set, past df_kick's SWOS++ gate): each side's in-match team and its 9 picks -
;      a human team (playerNumber / playerCoachNumber) = its session entry (none: no picks = the original slots), a
;      CPU team = AUTOMATICO: its 3 best SHOOTING outfielders on the pitch for free kicks and penalties, PASSING for
;      corners. TK_W 0 or a TAKERS_LIST build: nothing (the static list, both sides).
tk_kick:                                ; (sp_set's tail: every register and flag as its own `ret` left them)
    pushfd
    push ebp
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov byte [ebp + TK_CT - TKB], 0     ; (no taker carried over from an earlier match)
%if TK_STATIC = 0
    and dword [ebp + TK_SIDE - TKB], 0  ; (the sides are filled at the match's first set piece: tk_fill)
    and dword [ebp + TK_SIDE + 4 - TKB], 0
%endif
    pop ebp
    popfd
    ret

; ---- esi -> the kicking team's TeamGeneralInfo, ecx = obj2's base, ebp = TKB -> eax = its side (0 / 1; its 9 picks
;      in TK_TAB filled now), -1 = none free (TK_W 1 only). A team with a session entry (the TIRATORI page) = its picks;
;      else a human team (playerNumber / playerCoachNumber) = no picks (the original slots), a CPU team = AUTOMATICO: its 3 best SHOOTING outfielders
;      on the pitch for free kicks and penalties, PASSING for corners. Every other register kept.
tk_fill:
    push ebx
    push ecx
    push edx
    push esi
    push edi
    mov edx, esi
    mov edi, [edx + IGT]
    xor esi, esi                        ; esi = the free side
    cmp dword [ebp + TK_SIDE - TKB], 0
    je .fr
    inc esi
    cmp dword [ebp + TK_SIDE + 4 - TKB], 0
    je .fr
    mov esi, -1
    jmp .ret
.fr:
    mov [ebp + TK_SIDE - TKB + esi * 4], edi
    lea eax, [esi + esi * 8]
    lea ebx, [ebp + TK_TAB - TKB + eax] ; ebx -> this side's 9 picks
    mov dword [ebx], -1
    mov dword [ebx + 4], -1
    mov byte [ebx + 8], -1
    push edi                            ; (a team with a session entry - edited on the TIRATORI page - uses it, whoever
    lea eax, [ecx + TOPIG_O]            ;  controls it: a coach-only ALLENA team plays as the CPU, playerNumber 0)
    cmp edi, eax                        ; the team's file: gameTeam1 = topTeamInGame's, gameTeam2 the other
    mov eax, [ecx + GT1_O]
    je .gf
    mov eax, [ecx + GT1_O + 4]
.gf:test eax, eax
    jz .ne
    movzx eax, word [eax + 2]
    inc eax
    call tk_ent
    test edi, edi
    jz .ne
    add esp, 4
    xor ecx, ecx
.cp: mov al, [edi + 2 + ecx]
    dec al                              ; (stored + 1: 0 = none -> 0FFh)
    mov [ebx + ecx], al
    inc ecx
    cmp ecx, 9
    jb .cp
    jmp .nx
.ne:pop edi                             ; no entry: a human team = the original slots, a CPU team = AUTOMATICO
    mov ax, [edx + 4]
    or ax, [edx + 6]
    jnz .nx
.cpu:                                   ; edi -> the in-match team, ebx -> the side's 9 picks
    mov eax, [edx + SPRT]
    mov [ebp + TK_SPR - TKB], eax
    xor ecx, ecx                        ; ecx = slot (role * 3 + k)
.slot:
    mov byte [ebp + TK_BS - TKB], -1    ; the best skill so far (signed: -1 = none)
    mov byte [ebp + TK_BI - TKB], 0FFh  ; its file index
    mov byte [ebp + TK_SO - TKB], SHOOT
    cmp ecx, 6
    jb .s1
    mov byte [ebp + TK_SO - TKB], PASS
.s1:
    push esi
    mov esi, 1                          ; ordinal - 1: the outfielders 2..11
.i: mov eax, [ebp + TK_SPR - TKB]
    mov eax, [eax + esi * 4]
    cmp word [eax + SENT], 0
    jne .ni
    imul eax, esi, 61
    lea eax, [edi + 42 + eax]           ; eax -> PlayerInfo
    movzx edx, byte [ebp + TK_RS - TKB + ecx]
.d: cmp edx, ecx                        ; (not already picked for this role)
    jae .nd
    push ecx
    mov cl, [eax + 1]
    cmp cl, [ebx + edx]
    pop ecx
    je .ni
    inc edx
    jmp .d
.nd: movzx edx, byte [ebp + TK_SO - TKB]
    mov dl, [eax + edx]                 ; the skill
    cmp dl, [ebp + TK_BS - TKB]
    jle .ni                             ; (ties: the lower ordinal stays)
    mov [ebp + TK_BS - TKB], dl
    mov dl, [eax + 1]
    mov [ebp + TK_BI - TKB], dl
.ni: inc esi
    cmp esi, 11
    jb .i
    pop esi
    mov al, [ebp + TK_BI - TKB]
    mov [ebx + ecx], al
    inc ecx
    cmp ecx, 9
    jb .slot
.nx:
.ret:
    mov eax, esi
    pop edi
    pop esi
    pop edx
    pop ecx
    pop ebx
    ret

; ---- ebp = TKB, ecx = obj2's base -> ZF set = takers off: TK_W 0 (AUTOMATICI, the original game), a training game
;      that is no set-piece practice, SWOS++ (SP_OK clear). Every register kept
tk_gate:
    cmp byte [ebp + TK_W - TKB], 0
    je .x
    cmp word [ecx + TRG_O], 0           ; (a training game: only a set-piece practice)
    je .c
    push esi
    mov esi, [dword ebp + PR_D - TKB]
    test esi, esi
    jz .y
    cmp byte [dword ebp + SPB - TKB + esi], 0
.y: pop esi
    je .x
.c: test byte [dword ebp + SP_OK - TKB], 1    ; (SWOS++: the original game)
.x: ret

; ---- replaces `mov esi, A1` / `mov ax, [esi + playerOrdinal]` / `mov D0, ax` (eax, esi free after: the next
;      instruction is `sub D0, 1`); every other register kept
tk_ord:
    push ebp
    push ecx
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    mov esi, [ecx + A1_O]
    mov ax, [esi + 2]
    mov [ecx + D0_O], ax
    call tk_gate
    jz .x
    mov esi, [ecx + A6_O]
    cmp esi, [ecx + LTP_O]              ; (the kicking team only)
    jne .x
    push ebx
    push edx
    push edi
    mov byte [ebp + TK_CT - TKB], 0
    movzx ebx, word [ecx + GS_O]
    sub ebx, 4
    cmp ebx, 10
    ja .p                               ; (gameState 4..14 only)
    mov [ebp + TK_CG - TKB], bl
    movzx edx, byte [ebp + TK_NEAR - TKB + ebx]
    test edx, edx
    jz .p                               ; (ST_FOUL)
    movzx ebx, byte [ebp + TK_ROLE - TKB + ebx]
    ; side: TK_SIDE[0] / [1] == the team's inGameTeamPtr, else filled now (tk_fill); TAKERS_LIST: side 0
    xor eax, eax
%if TK_STATIC = 0
    mov edi, [esi + IGT]
    cmp edi, [ebp + TK_SIDE - TKB]
    je .sk
    inc eax
    cmp edi, [ebp + TK_SIDE + 4 - TKB]
    je .sk
    call tk_fill
    test eax, eax
    js .p
.sk:
%endif
    imul eax, eax, 9
    lea eax, [eax + ebx * 2]
    add eax, ebx                        ; side * 9 + role * 3
.s0:
    lea ebx, [ebp + TK_TAB - TKB + eax] ; ebx -> the 3 picks
    push edx                            ; (N)
    mov dl, 3
.pk:
    mov al, [ebx]
    cmp al, 0FFh
    je .nx
    ; find the pick among ordinals 2..11: PlayerInfo i at edi + 42 + 61 * i, playerIndex at +1
    push ecx
    push esi
    push edx
    mov dl, al
    mov ecx, 1
.f: imul eax, ecx, 61
    cmp dl, [edi + 42 + 1 + eax]
    jne .fn
    mov eax, [esi + SPRT]               ; spritesTable -> sprite i: sent away?
    mov eax, [eax + ecx * 4]
    cmp word [eax + SENT], 0
    jne .fn
    lea eax, [ecx + 1]                  ; T = ordinal
    pop edx
    pop esi
    pop ecx
    jmp .got
.fn: inc ecx
    cmp ecx, 11
    jb .f
    pop edx
    pop esi
    pop ecx
.nx: inc ebx
    dec dl
    jnz .pk
    pop edx
    jmp .p
.got:
    pop edx                             ; edx = N, eax = T
    cmp eax, edx
    je .p
    mov [ebp + TK_CT - TKB], al         ; (tk_ctl)
    mov [ebp + TK_CTT - TKB], esi
    mov bx, [ecx + D0_O]
    cmp bx, ax
    jne .t2
    mov [ecx + D0_O], dx                ; T takes N's place
    jmp .cnt
.t2: cmp bx, dx
    jne .p
    mov [ecx + D0_O], ax                ; N takes T's
.cnt:
    shl dl, 4
    or al, dl
    mov [ebp + TK_LAST - TKB], al
    inc word [ebp + TK_NSW - TKB]
.p: pop edi
    pop edx
    pop ebx
.x: pop ecx
    pop ebp
    ret
"""


ASM_UI = r"""
    jmp near tk_load                    ; (TKUI_AT + 0: setpieces' sp_load_j calls it after a career load - no engine
                                        ;  after_load entry of its own: MC padding 15/11)
TK_TKUI5:
    jmp near tk_btn                     ; (TKUI_AT + 5: the TIRATORI button's select function, entry 69 - tk_unp
                                        ;  writes the pointer, no fixup)
; ---- 4.3 A1 in place (MC 26/11): UnpackMenu's `mov menuSize, eax; retn` -> `jmp tk_unp` (retn kept). The store first,
;      for every menu; then only for playMatchMenu (the unpacked initFunc = the static menu's, its 68 entries): the
;      tail after the entries (UnpackMenu's STDMENUTEXT buffers, menuEndPtr) moves up by 2 x 38h - the text pointers
;      into it with it (mkthook's mkt_madd move) - and entries 68 KITS (kitcolors' km_open, its button buffer) and 69
;      TIRATORI (tk_btn) are written from the build's templates (kitcolors._unpacked); 13 up -> 68, GIOCA: right -> 69,
;      ESCI up -> 69. Not room for 70h more before leaguesTableCopy (endOfMenu, UnpackMenu's own bound): no button, no
;      partial append. Back from the KITS editor / the TIRATORI page RestorePreviousMenu unpacks it again: the same.
;      obj2 = [SPB], obj1 = the unpacked initFunc - PMINIT: no fixup. Every register kept (eax = menuSize, as before).
tk_unp:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    mov [ecx + MENUSIZE_O], eax
    lea ebx, [ecx + CURMENU_O]
    cmp word [ebx + 10h], 68            ; (the non-playMatch path: the store, these 2 tests, out)
    jne .x
    mov eax, [ebx]
    cmp eax, [ecx + PMMENU_O]           ; (the static playMatchMenu's initFunc, relocated by the loader)
    jne .x
    cmp dword [ecx + ENDMENU_O], 70h    ; (room: endOfMenu = leaguesTableCopy - the tail's end)
    jl .x
%if TKUNP_OFF
    jmp .x                              ; (test: the store only - takers_inplace's red twin)
%endif
    sub eax, PMINIT
    mov [ebp + TP_O1 - TKB], eax        ; (obj1's base: tk_btn, the select pointers)
    lea edx, [ebx + 16h + 68 * 38h]     ; the entries' end = the tail's start
    mov esi, [ebx + 12h]                ; menuEndPtr: the tail's end
    push ecx
    mov ecx, esi
    sub ecx, edx
    jbe .nt
    lea esi, [edx + ecx - 1]            ; (backwards: it overlaps)
    lea edi, [esi + 70h]
    push es
    push ds
    pop es
    std
    rep movsb
    cld
    pop es
.nt:mov esi, [ebx + 12h]
    lea edi, [ebx + 16h + 26h]
    mov ecx, 68
.p: mov eax, [edi]                      ; each entry's text pointer into the tail: moved with it
    cmp eax, edx
    jb .q
    cmp eax, esi
    jae .q
    add dword [edi], 70h
.q: add edi, 38h
    dec ecx
    jnz .p
    pop ecx
    add dword [ebx + 12h], 70h          ; menuEndPtr, endOfMenu, menuSize: as UnpackMenu leaves them for 70 entries
    sub dword [ecx + ENDMENU_O], 70h
    add dword [ecx + MENUSIZE_O], 70h
    mov word [ebx + 10h], 70
    mov edi, edx                        ; 68 + 69 from the templates
    lea esi, [ebp + TK_TPL - TKB]
    push ecx
    mov ecx, 70h
    push es
    push ds
    pop es
    cld
    rep movsb
    pop es
    pop ecx
    lea eax, [ecx + BTN_O]
    mov [edx + 26h], eax
    mov eax, [ebp + TP_O1 - TKB]
    add eax, KM_OPEN
    mov [edx + 2Ah], eax
    lea eax, [ebp + TK_T69 - TKB]
    mov [edx + 38h + 26h], eax
    lea eax, [ebp + TK_TKUI5 - TKB]
    mov [edx + 38h + 2Ah], eax
    mov byte [ebx + 16h + E13_N * 38h + 0Ah], 68
    mov byte [ebx + 16h + E6_N * 38h + 9], 69
    mov byte [ebx + 16h + E8_N * 38h + 0Ah], 69
.x: popad
    ret
; ---- UpdateControlledPlayer @@check_closest_active_player: replaces `mov esi, A6` / `mov ax, [esi + ballOutOfPlay]`
;      (then `or ax, ax` / `jz @@out`). In a break of the kicking team whose taker T was swapped in (tk_ord: TK_CT),
;      A3 (the closest active player) = T's sprite: T stays the controlled player while he walks to the ball, so
;      neither the CPU nor the nearest man takes the kick before he is there (penalties: the CPU shot at once).
;      eax / esi as the original; every other register kept
tk_ctl:
    push ebp
    push ecx
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    call tk_tick                        ; (4.3 B / C: the window's per-pass upkeep)
    mov esi, [ecx + A6_O]
    mov ax, [esi + BOOP]
    test ax, ax
    jz .x
    push eax
    movzx eax, byte [ebp + TK_CT - TKB]
    test eax, eax
    jz .y
    call tk_gate                        ; (off: never - TK_CT may be an earlier match's, TK_W 1 then)
    mov esi, [ecx + A6_O]
    jz .y
    cmp esi, [ebp + TK_CTT - TKB]
    jne .y
    cmp esi, [ecx + LTP_O]
    jne .y
    push edx
    movzx edx, word [ecx + GS_O]
    sub edx, 4
    cmp dl, [ebp + TK_CG - TKB]
    jne .z
    mov edx, [esi + SPRT]
    mov eax, [edx + eax * 4 - 4]        ; T's sprite
    cmp word [eax + SENT], 0
    jne .z
    cmp word [ecx + GSP_O], 100         ; (4.3, play stopped: T not on the ball yet = the man the game sends to the ball -
    je .c                               ;  passToPlayerPtr, passingToPlayer 1 so UpdatePlayerBeingPassedTo keeps him,
    cmp byte [ebp + TK_GU - TKB], 0     ;  (given up this kick: the game's own man, MC 27/11)
    jne .z
    cmp byte [eax + 0Ch], 0             ;  (T no longer a normal player - injured, booked, tackled: give up)
    jne .g
    cmp dword [eax + 4Ah], 0            ;  passingBall 1 so he walks all the way - and the control on the keeper
    jne .w                              ;  meanwhile: nobody else walks to the ball or kicks it; on the ball the game's
    mov word [esi + 5Ch], 2             ;  own pass_success hands T the control, then A3 = T. T on the ball:
    and dword [esi + 24h], 0            ;  (no man walking in)
    jmp .c                              ;  playerSwitchTimer kept up, so UpdatePlayerBeingPassedTo picks nobody - a man
.w: inc word [ebp + TK_WK - TKB]        ;  already standing on the ball would take the control back by pass_success)
    cmp word [ebp + TK_WK - TKB], TK_WKMAX
    jae .g                              ; (not there in TK_WKMAX passes, ~3 x a walk from midfield: give up)
    mov [esi + 24h], eax
    mov word [esi + 5Ah], 1
    mov word [esi + 58h], 1
    mov eax, [edx]
.c: mov [ecx + A3_O], eax
    inc word [ebp + TK_NCT - TKB]       ; (harness)
    jmp .z
.g: mov byte [ebp + TK_GU - TKB], 1     ; give up: the walk-in released to the game (its nearest free man takes the
    and dword [esi + 24h], 0            ;  kick), the control not forced again until play is live (tk_tick)
    and word [esi + 5Ah], 0
    and word [esi + 58h], 0
.z: pop edx
.y: pop eax
.x: pop ecx
    pop ebp
    ret

; ---- A1 + A2: the TIRATORI button (kitcolors' playMatchMenu copy, entry 69) opens the TIRATORI page (TP_MENU, packed,
;      its pointers relocated here from TP_REL: no fixups). obj1 = playMatchMenu's initFunc - PMINIT (4.3: no copy);
;      obj2 = [SPB]. The page edits the shown team's session entry (playMatchTeam1Ptr)
tk_btn:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    mov eax, [ecx + CURMENU_O]          ; (playMatchMenu's unpacked initFunc: obj1's base, as tk_unp)
    sub eax, PMINIT
    mov [ebp + TP_O1 - TKB], eax
    mov esi, [ecx + PM1_O]
    mov [ebp + TP_TEAM - TKB], esi
    lea ebx, [ebp + TP_REL - TKB]
.r: movzx edx, word [ebx]
    cmp dx, 0FFFFh
    je .rd
    movzx eax, word [ebx + 2]
    add eax, ebp
    mov [ebp + TP_MENU - TKB + edx], eax
    add ebx, 4
    jmp .r
.rd:call tp_fill
    push dword [ecx + TPA6_O]
    lea eax, [ebp + TP_MENU - TKB]
    mov [ecx + TPA6_O], eax
    mov eax, [ebp + TP_O1 - TKB]
    add eax, SHOWM
    call eax
    call .m
.m: pop ebp
    sub ebp, .m - TKB
    mov ecx, [dword ebp + SPB - TKB]
    pop dword [ecx + TPA6_O]
    popad
    ret

; ---- ebp = TKB: the title and the 9 pick labels of TP_TEAM (its session entry, else the original game's slots)
tp_fill:
    pushad
    mov esi, [ebp + TP_TEAM - TKB]
    lea edi, [ebp + TP_TITLE - TKB]
    lea ebx, [ebp + TP_TTXT - TKB]
.t: mov al, [ebx]
    inc ebx
    test al, al
    jz .tn
    stosb
    jmp .t
.tn:lea ebx, [esi + 5]
    mov ecx, 17
.t2:mov al, [ebx]
    inc ebx
    stosb
    test al, al
    jz .t3
    dec ecx
    jnz .t2
    mov byte [edi], 0
.t3:
    movzx eax, word [esi + 2]
    inc eax
    call tk_ent
    xor ecx, ecx                        ; ecx = slot
.s: imul edx, ecx, TP_LBN
    lea ebx, [ebp + TP_LB - TKB + edx]  ; ebx -> the label
    mov eax, ecx                        ; "k. "
    xor edx, edx
    push ecx
    mov ecx, 3
    div ecx
    pop ecx
    add dl, '1'
    mov [ebx], dl
    mov word [ebx + 1], '. '
    add ebx, 3
    test edi, edi
    jz .df
    movzx eax, byte [edi + 2 + ecx]
    dec eax
    jmp .gi
.df:movzx eax, byte [ebp + TP_DEF - TKB + ecx]
    movzx eax, byte [esi + 60 + eax]
.gi:cmp eax, 16
    jb .pl
    mov word [ebx], '-'
    jmp .nx
.pl:imul eax, eax, 38
    lea eax, [esi + 76 + eax]           ; the player record
    movzx edx, byte [eax + 2]           ; shirt number
    cmp edx, 10
    jb .d1
    push eax
    mov eax, edx
    xor edx, edx
    push ecx
    mov ecx, 10
    div ecx
    pop ecx
    add al, '0'
    mov [ebx], al
    inc ebx
    pop eax
.d1:add dl, '0'
    mov [ebx], dl
    mov word [ebx + 1], '  '            ; (two spaces: the small font's space is 3 px - Davide's MiSTer photo: "10 L." cramped)
    add ebx, 3
    call tp_short
.nx:imul edx, ecx, TP_LBN               ; (cut to the box: TP_MAXW px, the small font's widths)
    lea ebx, [ebp + TP_LB - TKB + edx]
    xor edx, edx
.w: movzx eax, byte [ebx]
    test eax, eax
    jz .wx
    sub eax, 32
    cmp eax, 64
    mov al, 6
    jae .w6
    movzx eax, byte [ebx]
    mov al, [ebp + TP_W - TKB + eax - 32]
.w6:movzx eax, al
    add edx, eax
    cmp edx, TP_MAXW
    jbe .wn
    mov byte [ebx], 0
    jmp .wx
.wn:inc ebx
    jmp .w
.wx:inc ecx
    cmp ecx, 9
    jb .s
    popad
    ret

; ---- eax -> a player record, ebx -> out: the short name (an initial + '. ' + the last word; one word: whole), 0-ended
tp_short:
    push ecx
    push edx
    push esi
    lea esi, [eax + 3]
    xor edx, edx                        ; edx -> after the last space
    xor ecx, ecx
.f: mov al, [esi + ecx]
    test al, al
    jz .fe
    cmp al, ' '
    jne .fn
    lea edx, [esi + ecx + 1]
.fn:inc ecx
    cmp ecx, 22
    jb .f
.fe:test edx, edx
    jz .w
    cmp byte [edx], 0
    je .w
    mov al, [esi]
    mov [ebx], al
    mov word [ebx + 1], '. '
    add ebx, 3
    mov esi, edx
.w: mov ecx, 18
.c: mov al, [esi]
    mov [ebx], al
    test al, al
    jz .x
    inc esi
    inc ebx
    dec ecx
    jnz .c
    mov byte [ebx], 0
.x: pop esi
    pop edx
    pop ecx
    ret

; ---- ebp = TKB, esi = the team -> edi = its session entry; a new one gets the original game's slots (Davide: the
;      list starts from the original takers, "chi non tocca nulla gioca come oggi" - no entry until an edit)
tp_ensure:
    push eax
    push ecx
    movzx eax, word [esi + 2]
    inc eax
    call tk_ent
    test edi, edi
    jnz .x
    call tk_alloc
    xor ecx, ecx
.d: movzx eax, byte [ebp + TP_DEF - TKB + ecx]
    movzx eax, byte [esi + 60 + eax]
    inc eax
    mov [edi + 2 + ecx], al
    inc ecx
    cmp ecx, 9
    jb .d
.x: pop ecx
    pop eax
    ret

; ---- the 9 pick entries (4 + slot): fire = the next starter of the lineup (places 1..10, never the keeper - (A)
;      takes ordinals 2..11 only, MC 26/11; not one already in this role's list), after place 10 the top again (43-takersfix: no '-' step)
%assign i 0
%rep 9
tp_p %+ i: mov al, i
    jmp short tp_pick
%assign i i + 1
%endrep
tp_pick:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    movzx ecx, al                       ; slot
    mov esi, [ebp + TP_TEAM - TKB]
    call tp_ensure
    movzx ebx, byte [ebp + TK_RS - TKB + ecx]   ; this role's first slot
    movzx eax, byte [edi + 2 + ecx]     ; current (file index + 1, 0 none)
    mov edx, 11                         ; its place (11 = none)
    test eax, eax
    jz .p
    dec eax
    xor edx, edx
.fp:cmp al, [esi + 60 + edx]
    je .p
    inc edx
    cmp edx, 11
    jb .fp
.p: mov [ebp + TP_SL - TKB], cl
    mov ecx, 13                         ; (12 candidates at most)
.q: inc edx
    cmp edx, 12
    jb .q1
    xor edx, edx
.q1:cmp edx, 11
    je .qn                              ; (43-takersfix, Davide 1/12: place 11 = none is no longer a step of the cycle: a slot never lands on '-', after the last
                                        ;  starter the cycle wraps to the top; AUTOMATICO still refills every slot)
    test edx, edx                       ; (the keeper: never - (A) takes ordinals 2..11 only; MC 26/11)
    jz .qn
    movzx eax, byte [esi + 60 + edx]
    cmp eax, 16
    jae .qn
    inc eax
    push ecx                            ; (not in another slot of this role)
%assign j 0
%rep 3
    lea ecx, [ebx + j]
    cmp cl, [ebp + TP_SL - TKB]
    je .s %+ j
    cmp al, [edi + 2 + ecx]
    je .dup
.s %+ j:
%assign j j + 1
%endrep
    pop ecx
    jmp .set
.dup:pop ecx
.qn:dec ecx
    jnz .q
.none:
    xor eax, eax
.set:
    movzx ecx, byte [ebp + TP_SL - TKB]
    mov [edi + 2 + ecx], al
    call tp_fill
    mov eax, [ebp + TP_O1 - TKB]
    add eax, DRAWM
    call eax
    popad
    ret

; ---- AUTOMATICO: per role the 3 best outfielders of the lineup (places 1..10) by the file's SHOOTING (free kicks,
;      penalties: +29 high nibble) or PASSING (corners: +28 low nibble) & 7; ties: the earlier place
tp_auto:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov esi, [ebp + TP_TEAM - TKB]
    call tp_ensure
    xor ecx, ecx                        ; slot
.s: mov byte [edi + 2 + ecx], 0
    mov byte [ebp + TK_BS - TKB], -1
    mov edx, 1                          ; place
.i: movzx eax, byte [esi + 60 + edx]
    cmp eax, 16
    jae .ni
    push eax
    inc eax                             ; (not already in this role)
    movzx ebx, byte [ebp + TK_RS - TKB + ecx]
.dp:cmp ebx, ecx
    jae .dn
    cmp al, [edi + 2 + ebx]
    je .dup
    inc ebx
    jmp .dp
.dup:pop eax
    jmp .ni
.dn:pop eax
    imul ebx, eax, 38
    lea ebx, [esi + 76 + ebx]
    cmp ecx, 6
    jb .sh
    mov bl, [ebx + 28]
    jmp .sk
.sh:mov bl, [ebx + 29]
    shr bl, 4
.sk:and bl, 7
    cmp bl, [ebp + TK_BS - TKB]
    jle .ni
    mov [ebp + TK_BS - TKB], bl
    inc eax
    mov [edi + 2 + ecx], al
.ni:inc edx
    cmp edx, 11
    jb .i
    inc ecx
    cmp ecx, 9
    jb .s
    call tp_fill
    mov eax, [ebp + TP_O1 - TKB]
    add eax, DRAWM
    call eax
    popad
    ret

tp_back:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov eax, [ebp + TP_O1 - TKB]
    add eax, SETEX
    call eax
    popad
    ret

align 4
TP_O1: dd 0
TK_TPL: @TKTPL@                         ; (4.3 A1 in place: unpacked entries 68 + 69, kitcolors._unpacked)
TK_T69: @TKT69@
TP_TEAM: dd 0
TP_SL: db 0
TP_DEF: db 9, 8, 5, 9, 10, 6, 4, 1, 8   ; the original game's slots (free kicks 10/9/6, penalties 10/11/7, corners
                                        ; 5/2/9 - ordinals, places = ordinal - 1)
TP_TITLE: times 40 db 0
TP_W: db @TPW@
TP_LB: times 9 * TP_LBN db 0

; ---- the TKUI band (Shaved 15/11, 42-tkui): the session / save code and the UI; ebp = TKB as in the TAKERS band
;      (TKB, TK_SES, TK_SV, tk_ent: symbols of that band, same object: constant displacements, no fixup)
tk_alloc:
    call tk_ent
    test edi, edi
    jnz .x
    push ecx
    lea edi, [ebp + TK_SES - TKB]       ; (a free slot first)
    mov ecx, TK_NS
.f: cmp word [edi], 0
    je .n
    add edi, 11
    dec ecx
    jnz .f
    movzx ecx, byte [ebp + TK_SNX - TKB]
    imul ecx, ecx, 11
    lea edi, [ebp + TK_SES - TKB + ecx]
    movzx ecx, byte [ebp + TK_SNX - TKB]
    inc ecx
    cmp ecx, TK_NS
    jb .s
    xor ecx, ecx
.s: mov [ebp + TK_SNX - TKB], cl
.n: mov [edi], ax
    xor ecx, ecx
.z: mov byte [edi + 2 + ecx], 0
    inc ecx
    cmp ecx, 9
    jb .z
    pop ecx
.x: ret

; ---- esi -> a TeamFile, eax = file index -> ax = the 16-bit hash of that player's name (22 bytes or to its 0)
tk_hash:
    push ecx
    push edx
    push esi
    imul eax, eax, 38
    lea esi, [esi + 76 + 3 + eax]
    xor eax, eax
    mov ecx, 22
.l: movzx edx, byte [esi]
    test edx, edx
    jz .x
    imul eax, eax, 31
    add eax, edx
    inc esi
    dec ecx
    jnz .l
.x: and eax, 0FFFFh
    pop esi
    pop edx
    pop ecx
    ret

; ---- engine before_save: the career club's session entry -> TK_SV (with each pick's name hash)
tk_save:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    lea ebx, [ebp + TK_SV - TKB]
    xor ecx, ecx
.z: mov byte [ebx + ecx], 0
    inc ecx
    cmp ecx, 27
    jb .z
    mov esi, [dword ebp + SPB - TKB]
    add esi, CTEAM_O                    ; esi -> careerTeam
    movzx eax, word [esi + 2]
    inc eax
    call tk_ent
    test edi, edi
    jz .out
    xor ecx, ecx
.l: movzx eax, byte [edi + 2 + ecx]
    test eax, eax
    jz .nx
    cmp eax, 16
    ja .nx
    lea edx, [ecx + ecx * 2]
    mov [ebx + edx], al
    dec eax
    call tk_hash
    mov [ebx + edx + 1], ax
.nx: inc ecx
    cmp ecx, 9
    jb .l
.out:
    popad
    ret

; ---- engine after_load: TK_SV -> the career club's session entry; a pick whose name hash no longer matches the
;      player at that file slot (sold, moved) is dropped (= the original taker). A save without 'TK': all zero.
tk_load:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov esi, [dword ebp + SPB - TKB]
    add esi, CTEAM_O
    movzx eax, word [esi + 2]
    inc eax
    lea ebx, [ebp + TK_SV - TKB]
    xor ecx, ecx                        ; (any pick saved?)
.a: cmp byte [ebx + ecx], 0
    jne .y
    add ecx, 3
    cmp ecx, 27
    jb .a
    call tk_ent                         ; (none: the club's session entry, if any, cleared)
    test edi, edi
    jz .out
    mov word [edi], 0
    jmp .out
.y: call tk_alloc
    xor ecx, ecx
.l: lea edx, [ecx + ecx * 2]
    movzx eax, byte [ebx + edx]
    mov byte [edi + 2 + ecx], 0
    test eax, eax
    jz .nx
    cmp eax, 16
    ja .nx
    push eax
    dec eax
    call tk_hash
    cmp ax, [ebx + edx + 1]
    pop eax
    jne .nx
    mov [edi + 2 + ecx], al
.nx: inc ecx
    cmp ecx, 9
    jb .l
.out:
    popad
    ret

"""


ASM_BC = r"""
; ---- 4.3 (B) + (C): CHI TIRA? - the bench key while the human team waits on its own set piece (gameState 4..14 but
;      13, the kicking team = the bench team, takers on: tk_gate) opens the game's own bench line-up list (g_subsState 4:
;      DrawSubstitutesMenu, its first row = the title TK_WTXT) instead of the bench; the game stands still as for the
;      bench (controls, CPU, clock). Up / down = the game's own cursor (outfielders: the keeper row is never reached);
;      fire on a player = he takes it: (C) a match - THIS kick only (the role's 3 picks kept aside in TK_OSV, written
;      back by tk_tick once the ball is in play), (B) a practice - from now on (TK_PRNEXT, written again after a
;      kick-off's refill). Fire on the title = the game's bench (substitutions / formation); left / right, the bench
;      key or ESC = shut, nothing changed.
align 4
TK_O1: dd 0                             ; obj1's base (from the hook's return address)
TK_WK: dw 0                             ; tk_ctl: passes T has walked to the ball this stoppage (bound TK_WKMAX)
TK_WKMAX equ 1200                       ; (~ 34 s: tk_ctl runs every other frame per team; a walk from midfield ~ 11 s)
TK_GU: db 0                             ; tk_ctl: 1 = gave up this stoppage (the game's own man takes the kick)
TK_WT: dd 0                             ; the window's team (TeamGeneralInfo)
TK_WG: dd 0                             ; its in-match team (inGameTeamPtr): TK_SIDE's key
TK_WIN: db 0                            ; 1 = the window open
TK_WSEL: db 0FFh                        ; the cursor: in-match player index (ordinal - 1), 0FFh = the title row
TK_ONE: db 0FFh                         ; (C) this kick's taker (file index), 0FFh none
TK_PRNEXT: db 0FFh                      ; (B) the practice's taker (file index), 0FFh none
TK_WI: db 0                             ; TK_TAB index of the window's role (side * 9 + role * 3)
TK_WR: db 0                             ; its role
TK_ESC: db 0                            ; (ESC seen while open: tk_esc)
TK_OSI: db 0                            ; (C) the kept picks' TK_TAB index
TK_OSV: db 0, 0, 0                      ; (C) the kept picks
TK_WTXT: times TW_LEN db 0              ; the title shown
TK_WTX: @TWX@                           ; the 3 titles (free kick / penalty / corner), TW_LEN each

; ---- OPEN: BenchCheckControls' `mov benchWriteOnly02, 35` (the bench entered, A6 = the team that asked)
tk_bopen:
    pushad
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    mov word [ecx + BWO2_O], 35
    mov eax, [esp + 32]
    sub eax, OPEN_RET
    mov [ebp + TK_O1 - TKB], eax
    mov byte [ebp + TK_WIN - TKB], 0
    call tk_gate
    jz .x
    mov esi, [ecx + A6_O]
    cmp esi, [ecx + LTP_O]              ; (its own set piece)
    jne .x
    movzx ebx, word [ecx + GS_O]
    sub ebx, 4
    cmp ebx, 10
    ja .x
    movzx edx, byte [ebp + TK_NEAR - TKB + ebx]
    test edx, edx
    jz .x                               ; (ST_FOUL: no taker)
    movzx ebx, byte [ebp + TK_ROLE - TKB + ebx]
    mov edi, [esi + IGT]
    xor eax, eax
    cmp edi, [ebp + TK_SIDE - TKB]
    je .sd
    inc eax
    cmp edi, [ebp + TK_SIDE + 4 - TKB]
    je .sd
    call tk_fill                        ; (the team's first set piece: its side now)
    test eax, eax
    js .x
.sd:mov [ebp + TK_WT - TKB], esi
    mov [ebp + TK_WG - TKB], edi
    imul eax, eax, 9
    lea eax, [eax + ebx * 2]
    add eax, ebx
    mov [ebp + TK_WI - TKB], al
    mov [ebp + TK_WR - TKB], bl
    imul ebx, ebx, TW_LEN
    xor edi, edi                        ; (edi free past TK_WG)
.t: mov al, [ebp + TK_WTX - TKB + ebx]
    mov [ebp + TK_WTXT - TKB + edi], al
    inc ebx
    inc edi
    cmp edi, TW_LEN
    jb .t
    mov word [ecx + SST_O], 4           ; the list (FirePressedInSubsMenu's coach row, without its formation row)
    mov word [ecx + SEL_O], -1
    mov byte [ebp + TK_WIN - TKB], 1
    mov byte [ebp + TK_ESC - TKB], 0
    cmp esi, [ebp + TK_CTT - TKB]       ; the cursor on today's taker: tk_ord's T, else the original slot N
    jne .c0
    movzx eax, byte [ebp + TK_CT - TKB]
    test eax, eax
    jz .c0
    mov edx, eax
.c0:dec edx
    mov ebx, 1
.c: mov [ecx + ORD_O], bx
    call tk_upt
    cmp [ecx + POS_O], dx
    je .cx
    inc ebx
    cmp ebx, 11
    jb .c
    mov word [ecx + ORD_O], 1
    call tk_upt
.cx:call tk_wsel
.x: popad
    ret

tk_upt:                                 ; UpdatePlayerToBeSubstitutedPosition (ORD -> POS); every register kept
    pushad
    mov eax, [ebp + TK_O1 - TKB]
    add eax, UPT
    call eax
    popad
    ret

tk_wsel:                                ; TK_WSEL = the cursor's player index (0FFh on the title)
    push eax
    mov ax, [ecx + POS_O]
    cmp word [ecx + ORD_O], 0
    jge .s
    mov al, 0FFh
.s: mov [ebp + TK_WSEL - TKB], al
    pop eax
    ret

; ---- MPH: MarkPlayersMenuHandler's `mov eax, benchTeamGame`; the window open: its controls instead of the game's
tk_mph:
    push ebp
    push ecx
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    cmp byte [ebp + TK_WIN - TKB], 0
    jne .w
    mov eax, [ecx + BTG_O]
    pop ecx
    pop ebp
    ret
.w: pushad
    mov eax, [esp + 40]
    sub eax, MPH_RET
    mov [ebp + TK_O1 - TKB], eax
    call tk_wact
    popad
    pop ecx
    pop ebp
    add esp, 4                          ; (back to MarkPlayersMenuHandler's caller)
    ret

tk_wact:
    mov ax, [ecx + B1_O]
    or ax, [ecx + B2_O]
    jnz .cl                             ; (the bench key again)
    cmp byte [ebp + TK_ESC - TKB], 0
    jne .cl
    cmp byte [ecx + SFIRE_O], 0
    je .mv
    cmp word [ecx + SFT_O], 1           ; (the press, once)
    jne .r
    cmp word [ecx + ORD_O], 0
    jl .bn
    movzx eax, word [ecx + POS_O]
    cmp eax, 10
    ja .r
    mov edx, [ebp + TK_WT - TKB]
    mov edx, [edx + SPRT]
    mov edx, [edx + eax * 4]
    cmp word [edx + SENT], 0
    jne .r                              ; (sent off)
    imul eax, eax, 61
    add eax, [ecx + BTG_O]
    mov al, [eax + 43]                  ; PlayerInfo.playerIndex: the file index
    movzx edx, byte [ebp + TK_WI - TKB]
    lea edx, [ebp + TK_TAB - TKB + edx]
    cmp word [ecx + TRG_O], 0
    jne .pr
    cmp byte [ebp + TK_ONE - TKB], 0FFh ; (C) the list aside once (a second window in this break keeps it)
    jne .on
    mov bx, [edx]
    mov [ebp + TK_OSV - TKB], bx
    mov bl, [edx + 2]
    mov [ebp + TK_OSV + 2 - TKB], bl
    mov bl, [ebp + TK_WI - TKB]
    mov [ebp + TK_OSI - TKB], bl
.on:mov [ebp + TK_ONE - TKB], al
    jmp .set
.pr:mov [ebp + TK_PRNEXT - TKB], al     ; (B)
.set:
    mov [edx], al
    mov word [edx + 1], 0FFFFh
    mov ebx, [ebp + TK_WT - TKB]        ; (the control let go: the game's own man may hold it on the ball - then
    and dword [ebx + 20h], 0            ;  UpdateControlledPlayer never reaches tk_ctl; it picks again, tk_ctl gives
.cl:mov byte [ebp + TK_WIN - TKB], 0    ;  it to the pick or parks it while he walks)
    mov eax, LEAVE
    jmp .o1
.bn:mov byte [ebp + TK_WIN - TKB], 0    ; (the title: the game's bench)
    mov eax, SBO
.o1:add eax, [ebp + TK_O1 - TKB]
    call eax
    ret
.mv:mov eax, [ebp + TK_O1 - TKB]
    add eax, UPD
    call eax
    call .m                             ; (ebp, ecx again: the game's code)
.m: pop ebp
    sub ebp, .m - TKB
    mov ecx, [dword ebp + SPB - TKB]
    cmp word [ecx + SST_O], 4
    jne .cl                             ; (left / right: SubsBenchOff - shut, nothing changed)
.r: call tk_wsel
    ret

; ---- TTL: DrawSubstitutesMenuEntry's `mov A0, offset aFormation`: the window's title instead
tk_ttl:
    push ebp
    push ecx
    push eax
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    lea eax, [ecx + AFORM_O]
    cmp byte [ebp + TK_WIN - TKB], 0
    je .s
    lea eax, [ebp + TK_WTXT - TKB]
.s: mov [ecx + A0_O], eax
    pop eax
    pop ecx
    pop ebp
    ret

; ---- ESC: MainKeysCheck's `cmp word ptr D0, 1`; ESC with the window open = shut it (tk_wact), not the match's ESC
tk_esc:
    push ebp
    push ecx
    call .n
.n: pop ebp
    sub ebp, .n - TKB
    mov ecx, [dword ebp + SPB - TKB]
    cmp byte [ebp + TK_WIN - TKB], 0
    je .o
    cmp word [ecx + D0_O], 1
    jne .o
    mov byte [ebp + TK_ESC - TKB], 1
    test esp, esp                       ; (ZF clear: "not ESC")
    jmp .x
.o: cmp word [ecx + D0_O], 1
.x: pop ecx
    pop ebp
    ret

; ---- from tk_ctl (each UpdateControlledPlayer pass): ebp = TKB, ecx = obj2; every register kept, flags not
tk_tick:
    push eax
    push edx
    cmp word [ecx + GSP_O], 100         ; (live play: tk_ctl's walk bound reset)
    jne .a0
    and word [ebp + TK_WK - TKB], 0
    mov byte [ebp + TK_GU - TKB], 0
.a0:
    cmp word [ecx + INS_O], 0
    jne .a
    mov byte [ebp + TK_WIN - TKB], 0    ; (the bench left another way: no window)
.a: cmp word [ecx + TRG_O], 0
    jne .p
    mov byte [ebp + TK_PRNEXT - TKB], 0FFh
    cmp byte [ebp + TK_ONE - TKB], 0FFh
    je .x
    cmp word [ecx + GSP_O], 100         ; (C) the kick taken (live play): the list back
    jne .x
    movzx edx, byte [ebp + TK_OSI - TKB]
    mov ax, [ebp + TK_OSV - TKB]
    mov [ebp + TK_TAB - TKB + edx], ax
    mov al, [ebp + TK_OSV + 2 - TKB]
    mov [ebp + TK_TAB - TKB + edx + 2], al
    mov byte [ebp + TK_ONE - TKB], 0FFh
    jmp .x
.p: mov al, [ebp + TK_PRNEXT - TKB]     ; (B) the pick, on the team's side (a kick-off refills TK_TAB)
    cmp al, 0FFh
    je .x
    mov edx, [ebp + TK_WG - TKB]
    cmp edx, [ebp + TK_SIDE - TKB]
    mov edx, 0
    je .ps
    mov edx, [ebp + TK_WG - TKB]
    cmp edx, [ebp + TK_SIDE + 4 - TKB]
    jne .x
    mov edx, 9
.ps:push eax
    movzx eax, byte [ebp + TK_WR - TKB]
    lea edx, [edx + eax * 2]
    add edx, eax
    pop eax
    mov [ebp + TK_TAB - TKB + edx], al
    mov word [ebp + TK_TAB - TKB + edx + 1], 0FFFFh
.x: pop edx
    pop eax
    ret
"""
TW_LEN = 24
TW_TEXTS = {        # the CHI TIRA? window's title (the list's first row, 124 px box: the small font, <= 116 px)
    'it': dict(fk='PUNIZIONE: CHI TIRA?', pen='RIGORE: CHI TIRA?', cor='ANGOLO: CHI TIRA?'),
    'en': dict(fk='FREE KICK: WHO TAKES?', pen='PENALTY: WHO TAKES?', cor='CORNER: WHO TAKES?'),
    'fr': dict(fk='COUP FRANC: QUI TIRE?', pen='PENALTY: QUI TIRE?', cor='CORNER: QUI TIRE?'),
    'de': dict(fk='FREISTOSS: SCHUETZE?', pen='ELFMETER: SCHUETZE?', cor='ECKE: SCHUETZE?')}


def tw_src(lang):
    import complist
    out = []
    for k in ROLES:
        t = TW_TEXTS[lang][k]
        assert len(t) < TW_LEN and sum(complist.SMALL_W.get(c, 6) for c in t) <= 116, ('takers: window title', t)
        out.append(t.encode('latin-1').ljust(TW_LEN, b'\0'))
    return 'db ' + ', '.join(map(str, b''.join(out)))


TP_TEXTS = {        # the TIRATORI page (Davide's mockup A2), per exe language
    'it': dict(title='TIRATORI - ', fk='PUNIZIONI', pen='RIGORI', cor='ANGOLI', info='TIRA IL PRIMO IN CAMPO DELLA LISTA',
               auto='AUTOMATICO (MIGLIOR TIRO)', back='INDIETRO'),
    'en': dict(title='TAKERS - ', fk='FREE KICKS', pen='PENALTIES', cor='CORNERS', info='THE FIRST ON THE PITCH TAKES IT',
               auto='AUTOMATIC (BEST SHOT)', back='BACK'),
    'fr': dict(title='TIREURS - ', fk='COUPS FRANCS', pen='PENALTIES', cor='CORNERS',
               info='LE PREMIER SUR LE TERRAIN TIRE', auto='AUTOMATIQUE (MEILLEUR TIR)', back='RETOUR'),
    'de': dict(title='SCHUETZEN - ', fk='FREISTOESSE', pen='ELFMETER', cor='ECKEN', info='DER ERSTE AUF DEM PLATZ SCHIESST',
               auto='AUTOMATISCH (BESTER SCHUSS)', back='ZURUECK')}
TP_LBN = 30             # a pick label: "k. NN  " (two spaces after the number, 43-takersfix) + short name (20) + 0
TP_COL = ((8, 96), (112, 96), (216, 96))       # the three columns: screen x, width (8 px margins = the original menus' rows at x 8, w 304 and the A2 mockup)
TP_C = dict(title=0x0A, head=0x0B, pick=0x0E, info=0x0D, auto=0x0C, back=0x0E)


def tp_widths():
    """the small font's widths of chars 32..95 (complist.SMALL_W; others 6)"""
    import complist
    return ', '.join(str(complist.SMALL_W.get(chr(c), 6)) for c in range(32, 96))


def tp_menu(lang):
    """the TIRATORI page's packed menu (no pointers: TP_REL, relocated by tk_btn) + its texts, as nasm source.
    Entries: 0 title, 1..3 column heads, 4..12 picks (4 + role * 3 + k), 13 the rule line, 14 AUTOMATICO, 15 INDIETRO."""
    T = TP_TEXTS[lang]
    m = bytearray(struct.pack('<IIII', 0, 0, 0, 4)) + struct.pack('<hhh', -998, 0, 0)
    rel = []

    def entry(x, y, w, h, nav=None, color=None, text=None, flags=0, select=None):
        b = bytearray(struct.pack('<hhhh', x, y, w, h))
        if nav:
            b += struct.pack('<H', 2) + bytes(v & 0xFF for v in nav)
        if color is not None:
            b += struct.pack('<HH', 4, color)
        if text is not None:
            b += struct.pack('<HH', 8, flags)
            rel.append((len(m) + len(b), text))
            b += bytes(4)
        if select is not None:
            b += struct.pack('<H', 13)
            rel.append((len(m) + len(b), select))
            b += bytes(4)
        m.extend(b + b'\0\0')
    entry(8, 4, 304, 11, color=TP_C['title'], text='TP_TITLE', flags=0x10)                         # 0
    for r, k in enumerate(('fk', 'pen', 'cor')):                                                   # 1..3
        entry(TP_COL[r][0], 24, TP_COL[r][1], 11, color=TP_C['head'], text=f'TP_T_{k}', flags=0x10)
    for r in range(3):                                                                             # 4..12
        for k in range(3):
            e = 4 + r * 3 + k
            nav = (e - 3 if r else -1, e + 3 if r < 2 else -1, e - 1 if k else -1, e + 1 if k < 2 else 14)
            entry(TP_COL[r][0], 42 + 16 * k, TP_COL[r][1], 12, nav=nav, color=TP_C['pick'],
                  text=f'TP_LB + {(r * 3 + k) * TP_LBN}', select=f'tp_p{r * 3 + k}')
    entry(8, 96, 304, 11, color=TP_C['info'], text='TP_T_info', flags=0x10)                        # 13
    entry(60, 150, 200, 13, nav=(-1, -1, 9, 15), color=TP_C['auto'], text='TP_T_auto', flags=0x10, select='tp_auto')   # 14
    entry(60, 172, 200, 13, nav=(-1, -1, 14, -1), color=TP_C['back'], text='TP_T_back', flags=0x10, select='tp_back')  # 15
    m += struct.pack('<h', -999)
    q = lambda t: ', '.join(map(str, t.encode('latin-1') + b'\0'))
    src = '\nalign 4\nTP_MENU: db ' + ', '.join(map(str, m)) + '\nalign 2\nTP_REL: dw ' \
        + ', '.join(f'{o}, {t} - TKB' for o, t in rel) + ', 0FFFFh\n'
    src += f'TP_TTXT: db {q(T["title"])}\n' + ''.join(f'TP_T_{k}: db {q(T[k])}\n' for k in ('fk', 'pen', 'cor', 'info', 'auto', 'back'))
    return src


def _src(tab):
    flat = [b for side in tab for role in side for b in role]
    return ASM.replace('@TKL@', ', '.join(str(x) for x in flat)).replace('@NEARL@', ', '.join(map(str, NEAR))) \
        .replace('@ROLEL@', ', '.join(map(str, ROLE)))


def patch(p, lang):
    if not on():
        return None
    import difficulty as df
    import modver
    import setpieces as sp
    import swreg
    assert not (os.environ.get('TAKERS_TEST') or os.environ.get('TAKERS_LIST')) or modver.is_test(), \
        'TAKERS_TEST / TAKERS_LIST: test builds only'
    assert sp.LABELS.get('SPB'), 'takers: after setpieces.patch (SPB / PR_D / SP_OK)'
    site, c = find(p)
    csite, cc = find_ctl(p)
    c.update(cc)
    _, gs = sp.FOUND[id(p)] if id(p) in sp.FOUND else sp.find(p)
    assert TK_SV_SIZE == 27
    sym = {**{n: (0, v) for n, v in c.items()}, 'O2BASE': (2, 0), 'TK_START': (0, test_start()),
           'TRG_O': (0, df.SYMS['TRG'][1]), 'GS_O': (0, gs['GS_O']),
           'IGT': (0, 0x0A), 'SPRT': (0, 0x14), 'SENT': (0, 0x6C), 'SHOOT': (0, 0x1C), 'PASS': (0, 0x1B),
           'TK_NS': (0, TK_NS), 'TK_STATIC': (0, int(bool(os.environ.get('TAKERS_LIST')))),
           **{n: (4, sp.LABELS[n]) for n in ('SPB', 'PR_D', 'SP_OK')}}
    at = swreg.TAKERS_AT
    src = _src(test_list())
    code, fix, rel = nasmcave.assemble_obj(src, at, sym, 4)
    assert not fix and not rel, ('takers: no fixups (obj2 base = [SPB])', fix, rel)
    assert os.environ.get('TAKERS_LIST') or len(code) == TK_CODE_LEN, ('takers: engine (A) size gate (MC 26/11) - a change of the engine '
                                                     'needs MC\'s ok and this number re-based', len(code))
    left = swreg.TAKERS_END - at - len(code)
    assert left >= 256, ('takers: band room (floor 256)', left)
    assert p.le.obj(4).npages * 0x1000 >= swreg.TAKERS_END, 'takers: obj4 pages (patch.py)'
    assert not any(p.get(4, at, swreg.TAKERS_END - at)), 'takers: band not free'
    p.put(4, at, code)
    lab = nasmcave.labels(src, at, sym)
    df._hook(p, site, 16, 16, lab['tk_ord'])
    usym = {**sym, **{n: (4, v) for n, v in lab.items() if '.' not in n and n not in sym}}
    uat = swreg.TKUI_AT
    import kitcolors
    kt = kitcolors.INFO.get("tk")
    assert kt and kitcolors.INFO.get('pm_copy') is None, 'takers: kitcolors.button without the TIRATORI entries (tk_on)'
    us = unp_site(p)
    nav = kitcolors.INFO['tk_nav']
    pmi = p.target(2, kt['pm_menu'])
    assert pmi[0] == 1, ('playMatchMenu initFunc', pmi)
    usym.update(KM_OPEN=(0, kt['km_open']), PM1_O=(0, kt['pm1'][1]), BTN_O=(0, kt['btn']), PMMENU_O=(0, kt['pm_menu']),
                PMINIT=(0, pmi[1]), CURMENU_O=(0, us['curmenu']), MENUSIZE_O=(0, us['menusize']),
                ENDMENU_O=(0, us['endmenu']), TKUNP_OFF=(0, int(os.environ.get('TKUNP_OFF') == '1')), E13_N=(0, nav['e13']), E6_N=(0, nav['e6']), E8_N=(0, nav['e8']),
                TPA6_O=(0, kt['a6']), SHOWM=(0, kt['show']), DRAWM=(0, kt['draw']), SETEX=(0, kt['set_exit']),
                TP_LBN=(0, TP_LBN), TP_MAXW=(0, TP_COL[0][1] - 8))
    tpl = kt['tpl']
    assert len(tpl) == 0x70
    bsites, bc = find_bench(p)                          # (4.3 B / C: the CHI TIRA? window's sites)
    usym.update({n: (0, v) for n, v in bc.items()}, TW_LEN=(0, TW_LEN), GSP_O=(0, df.SYMS['GSPL'][1]))
    usrc = (ASM_UI.replace('@TPW@', tp_widths()).replace('@TKTPL@', 'db ' + ', '.join(map(str, tpl)))
            .replace('@TKT69@', 'db ' + ', '.join(map(str, kitcolors.TK_TEXTS[lang] + b'\0'))) + tp_menu(lang)
            + ASM_BC.replace('@TWX@', tw_src(lang)))
    ucode, ufix, urel = nasmcave.assemble_obj(usrc, uat, usym, 4)
    assert not ufix and not urel, ('TKUI: no fixups', ufix, urel)
    uleft = swreg.TKUI_END - uat - len(ucode)
    assert uleft >= 256, ('TKUI: band room (floor 256)', uleft)
    assert p.le.obj(4).npages * 0x1000 >= swreg.TKUI_END, 'TKUI: obj4 pages (patch.py)'
    assert not any(p.get(4, uat, swreg.TKUI_END - uat)), 'TKUI: band not free'
    ulab = nasmcave.labels(usrc, uat, usym)             # (MC 16/11: entry 69's select = TKUI_AT + 5 -> tk_btn)
    assert ucode[5] == 0xE9 and uat + 10 + struct.unpack_from('<i', ucode, 6)[0] == ulab['tk_btn'] and \
        ulab['TK_TKUI5'] == uat + 5, 'TKUI: TKUI_AT + 5 = jmp tk_btn'
    p.put(4, uat, ucode)
    o = us['site']                                      # UnpackMenu's `mov menuSize, eax` -> `jmp tk_unp` (C3 kept):
    assert p.get(1, o, 6) == bytes(p.le.obj_bytes(1)[o:o + 6]) and p.get(1, o + 5, 1) == b'\xC3'   # (untouched)
    p.remove(1, o + 1)                                  #  its menuSize fixup removed, one obj1 -> obj4 relative added
    p.branch(1, o, 0xE9, 4, ulab['tk_unp'], n=5)
    UNP.clear()
    UNP.update(us, tk_unp=ulab['tk_unp'], used=len(ucode), left=uleft)
    lab = {**lab, **{n: v for n, v in nasmcave.labels(usrc, uat, usym).items() if n not in lab}}
    df._hook(p, csite, 10, 10, lab['tk_ctl'])
    SITES.clear()
    for n, fn in (('OPEN', 'tk_bopen'), ('MPH', 'tk_mph'), ('TTL', 'tk_ttl'), ('ESC', 'tk_esc')):
        bat, ln = bsites[n]
        df._hook(p, bat, ln, ln, lab[fn])
        SITES[n] = bat
    import engine
    engine.ITEM_AT['TK'] = (4, lab['TK_SV'])
    engine.CALL_AT['tk_save'] = (4, lab['tk_save'])
    LABELS.clear()
    LABELS.update({k: v for k, v in lab.items() if '.' not in k})
    SITES['ORD'] = site
    SITES['CTL'] = csite
    print(f'exe: takers (TK_W {test_start()}): code obj4+{at:#x} ({len(code)} B, {left} B left), TKUI obj4+{uat:#x} '
          f'({len(ucode)} B, {uleft} B left), site obj1+{site:#x}')
    return at + len(code)


LABELS = {}
SITES = {}
