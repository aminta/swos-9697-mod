"""Automatic home/away kit choice (SetInGameTeamsPrimaryColors / GetTeamKitsSimilarityFactor).

The game scores how alike two kits look (5 or 2 points for each pair of clashing colours) and uses the first of
home-home, home-away, away-home, away-away that scores below 11. Many classic pairings never met in home kits
(Juventus-Milan, Milan-Inter, Inter-Juventus, Chelsea against Juventus, Newcastle or Manchester City).
Analysis of the colour adjacency graph: DaniSwos, SWOS United forum thread "Home-Away kit
automatic selection". Variants tested on every same-country pairing with tools/kitsim.py (variant 'C').

Changes (all four languages, found by byte content):
 1. conflict tables (conflictingBasicTeamColorsTable, conflictingShortsTeamColorsTable): black no longer clashes
    with blue or green, blue no longer with light blue (far apart in the in-game palette, pal.256);
 2. GetTeamKitsSimilarityFactor bug: after the stripe-merge pass (a striped shirt checked again as its blended
    colour, e.g. red+black -> maroon) the loop start tests D0/D4, which then hold the 'converted' flags, not the
    shirt types, so the other striped team lost its stripes (Inter became all black). The two tests now read
    shirtType1/shirtType2 (same on the first pass);
 3. same-coloured shorts on both teams weigh 3 instead of 5.
"""
import re
import struct

import kitsim

TABLE_BYTES = 20
INFO = {}                       # button(): in-game team structs, ConvertTeamKitColors, D0 / A0 (purple.py)


def patch(p):
    # 1. conflict tables (obj2)
    d2 = p.le.obj_bytes(2)
    new = kitsim.variants()['C']
    for old, rows in ((kitsim.BASIC, new.basic), (kitsim.SHORTS, new.shorts)):
        b = struct.pack('<10H', *old)
        at = d2.find(b)
        assert at >= 0 and d2.count(b) == 1, 'kit colour table'
        assert p.get(2, at, TABLE_BYTES) == b
        p.put(2, at, struct.pack('<10H', *rows))

    # 2. GetTeamKitsSimilarityFactor prologue:
    #    mov al,[D0]; mov [shirtType1],al; mov al,[D4]; mov [shirtType2],al
    #    cmp byte [D0],0; jnz; mov al,[D1]; mov [D2],al; cmp byte [D4],0; jnz
    d1 = p.le.obj_bytes(1)
    pat = re.compile(rb'\xA0....\xA2....\xA0....\xA2....\x80\x3D....\x00\x75.\xA0....\xA2....\x80\x3D....\x00\x75', re.S)
    hits = [m.start() for m in pat.finditer(d1)]
    assert len(hits) == 1, 'GetTeamKitsSimilarityFactor'
    o = hits[0]
    assert p.get(1, o, 4) == d1[o:o + 4]
    for cmp_at, st_at, d_at in ((o + 22, o + 6, o + 1), (o + 41, o + 16, o + 11)):
        assert p.target(1, cmp_at) == p.target(1, d_at)            # cmp byte [D0|D4], 0
        tobj, toff = p.target(1, st_at)                           # shirtType1|2
        p.retarget(1, cmp_at, tobj, toff)
        p.put(1, cmp_at, struct.pack('<I', toff))

    # 3. the last 'add similarityFactor, n' of the no-conflict sum (D3 vs D7: shorts vs shorts)
    sim = None
    adds = []
    for m in re.finditer(rb'\x66\xC7\x05....\x63\x00', d1[o:o + 0x200], re.S):   # mov similarityFactor, 99
        sim = p.target(1, o + m.start() + 3)
        break
    assert sim
    for m in re.finditer(rb'\x66\x83\x05....(.)', d1[o:o + 0x600], re.S):
        at = o + m.start()
        try:
            t = p.target(1, at + 3)
        except AssertionError:      # look-alike bytes without a fixup
            continue
        if t == sim:
            adds.append(at)
    imms = [d1[a + 7] for a in adds]
    assert imms == [1, 5, 5, 2, 5, 5, 2, 2, 2, 5], imms
    p.put(1, adds[-1] + 7, bytes([new.wshorts]))




# --- manual choice: a KITS button in the pre-match screen opens a SELECT KITS editor (this match only) ----------------
# 1. The packed playMatchMenu (obj2, ends with dw -999) is copied into the obj1 cave with one more entry, 68, appended
#    (the game's indices do not change; its fixups are replicated). ShowPlayMatchMenu's `call ShowMenu` goes through
#    pm_show, which refreshes the copy from the original first (SWOS++ patches the original in memory at start-up: its
#    onReturn and an entry pointer, swospp.bin+0x10eee/+0x10f67) and shows the copy. Entry 68: screen y 0..10, x from
#    the player names' left edge (25 IT/FR/DE, 31 EN) to 88, between the check/X sprite (entry 0) and the team name
#    (entry 1); entry 13 (first player) gets up -> 68. Its text is a fixed buffer (KITS AUTO / KITS SET),
#    so a re-unpacked menu keeps it. (A first attempt recycled the "COACH:" entry 4: it is the coach name at run time.)
# 2. Fire on 68 opens a new menu built around the game's own kit editor: entries 4..19 of editTeamsMenu (first and
#    second kit: big shirt, shorts, socks, the four shirt types), copied byte for byte at the SAME indices, because
#    their routines (EditTeamsChange*, EditTeamsSelect*ShirtType, *KitColorConversion, Mark*KitShirt) redraw by index
#    and work on editTeamsTeam (684-byte buffer used only by the Edit Teams menu). Around them: 0 title, 1 team name
#    (fire = the other team), 2 which kit it wears (fire = toggle), 3 the other team's choice, 20 cancel, 21 OK,
#    22 reset (the team file's kits). Two slots (one per team: name, both kits, kit worn, team pointer) live in obj2.
# 3. OK arms the choice. The jump at the start of SetInGameTeamsPrimaryColors finds each team's slot by name (A2 top,
#    A3 bottom), loads the kit it wears into topTeamInGame / bottomTeamInGame with ConvertTeamKitColors, skips the
#    automatic choice and disarms (one match only; the button shows AUTO again). Nothing is written to the team files.
#    A pre-match screen exited without playing leaves the choice armed: pm_show (every new pre-match screen) and km_open
#    keep it only for the same two teams by name (same_match), else it is dropped and the button reads AUTO (3.2.4).
TEXTS = {
    'it': dict(auto=b'MAGLIE AUTO', set=b'MAGLIE FISSE', title=b'SELEZIONA MAGLIE', wears=b'IN CAMPO: ',
               k1=b'PRIMA TENUTA', k2=b'SECONDA TENUTA', cancel=b'ESCI', ok=b'OK', reset=b'RESET',
               match=b'SOLO PARTITA', always=b'SEMPRE'),
    'en': dict(auto=b'KITS AUTO', set=b'KITS SET', title=b'SELECT KITS', wears=b'WEARS: ',
               k1=b'FIRST KIT', k2=b'SECOND KIT', cancel=b'CANCEL', ok=b'OK', reset=b'RESET',
               match=b'JUST THIS MATCH', always=b'ALWAYS'),
    'fr': dict(auto=b'TENUES AUTO', set=b'TENUES FIXES', title=b'CHOIX DES TENUES', wears=b'PORTE: ',
               k1=b'1ERE TENUE', k2=b'2EME TENUE', cancel=b'ANNULER', ok=b'OK', reset=b'RESET',
               match=b'CE MATCH', always=b'TOUJOURS'),
    'de': dict(auto=b'TRIKOT AUTO', set=b'TRIKOT FEST', title=b'TRIKOTWAHL', wears=b'TRAEGT: ',
               k1=b'HEIMTRIKOT', k2=b'AUSWAERTS', cancel=b'ABBRUCH', ok=b'OK', reset=b'RESET',
               match=b'NUR DIESES SPIEL', always=b'IMMER'),
}
GK_TEXTS = {      # 4.2 keepers (kits.py kg_*): entry 24's label + state, the kit page's title, the way back
    'it': dict(gk=b'PORTIERE: ', gauto=b'AUTO', gset=b'SCELTO', glabel=b'PORTIERE', gback=b'MAGLIE SQUADRA'),
    'en': dict(gk=b'GOALKEEPER: ', gauto=b'AUTO', gset=b'SET', glabel=b'GOALKEEPER', gback=b'TEAM KITS'),
    'fr': dict(gk=b'GARDIEN: ', gauto=b'AUTO', gset=b'CHOISI', glabel=b'GARDIEN', gback=b'TENUES EQUIPE'),
    'de': dict(gk=b'TORWART: ', gauto=b'AUTO', gset=b'FEST', glabel=b'TORWART', gback=b'TEAMTRIKOTS')}
GK_ENTRY = 24
KG_SITES = {'kg_open': 0xC1, 'kg_new': 0xC2, 'kg_load': 0xC3, 'kg_vis': 0xC4, 'kg_save': 0xC5, 'kg_reset': 0xC6,
            'kg_ok': 0xC7, 'kg_cancel1': 0xC8, 'kg_cancel2': 0xC9}   # 4.2: KITS_ASM's 5-byte NOPs (0F 1F 44 00 id) that
                                # kits.py turns into calls to its kg_* (obj4); without kits.py they stay NOPs


def kg_site(code, i):
    """the offset of the 5-byte NOP 0F 1F 44 00 i in KITS_ASM's code (once)"""
    m = bytes((0x0F, 0x1F, 0x44, 0, i))
    assert code.count(m) == 1, (hex(i), code.count(m))
    return code.index(m)
GK_BUF = 24                     # entry 24's text buffer (obj2, kg_vis writes it)
KITS_ENTRY = 68
TK_BUTTON = (121, 190, 51, 13)  # 4.2 takers A1: entry 69 TIRATORI on the GIOCA: row (packed x, y, w, h; origin 0, -20:
                                # screen x + 8, y - 20) up to the formations (screen x 180). A coach / player name wider
                                # than 77 px (1 in 3 coaches; the longest 128 px ends at x 180) goes under it: entry 69 is
                                # drawn after entry 4, the name looks cut (Davide's mockup A1: "il nome si accorcia")
TK_COLOR = 8                    # (as the KITS button)
TK_TEXTS = {'it': b'TIRATORI', 'en': b'TAKERS', 'fr': b'TIREURS', 'de': b'SCHUETZEN'}


def tk_on():
    """4.2 takers linked (the TIRATORI button, entry 69)"""
    import takers
    return bool(takers.on())
BUTTON = (20, 10, 88)           # packed y, height; screen right edge (team name at 90). Left edge = the player names'
                                # (entry 13: packed x 23 + the menu origin before it, -6 in IT/FR/DE, 0 in EN), so the
                                # button lines up with the names and clears the X sprite (3.3, Marco); screen = x + 8
BUTTON_COLOR = 8                # as USE MATCH TEAM: blue to black, grey frame
SLOT = 36                       # name 18, kits 10 (+18), worn kit (+28), team pointer (+32)

PM_MENU_HEAD = struct.pack('<IIhhhhhhh', 0, 9, -998, 0, -20, 3, 20, 16, 13)  # after the init/return pointers
PM_MENU_TAIL = struct.pack('<hhhh', 0x42, 6, 0, 3)                           # sidePitchPositionsDefault follows
PM_ENTRY13 = struct.pack('<hhhhh', 23, 33, 82, 8, 2) + bytes((0xFF, 38, 0xFF, 14)) + b'\0\0'
ET_KITS = struct.pack('<hhhhhhhhh', -998, 211, 21, 23, 0, 0, 6, 8, 0)        # editTeamsMenu: before entry 4
ET_AFTER = struct.pack('<hhhhhhh', -998, 0, 0, 164, 185, 40, 15)             # before entry 20 (IMPORT)
# payload bytes of each packed record type (UnpackMenu's menuTypesJumpTable) met in the copied entries
PAYLOAD = {1: 0, 2: 4, 4: 2, 8: 6, 9: 2, 12: 4, 13: 4, 14: 6, 15: 4, 16: 4, 17: 2, 18: 2, 19: 2, 20: 2, 21: 4}


EXTRA_ASM = r"""
    jmp strict near km_always           ; (4.0.5, in the career cave - the KITS cave is full: KITS_ASM calls these
    jmp strict near km_keep             ; three through their fixed entry points X, X + 5, X + 10: 5-byte jumps)
    jmp strict near km_mode

km_mode:                                ; km_init: entry 23 shown only in a career while the edited team is the
    call CUR_SLOT                       ; career club (4.3 row 116: by its TeamFile's word, never the name - a renamed
    cmp word [GAMETYPE], 4              ; club), its text by KM_ALWAYS (the career gate first: test_s6a's site under
    setne al                            ; km_mode, MC 631)
    mov bl, 1
    mov esi, [edi + 32]
    test esi, esi
    jz .w
    mov dx, [esi]
    cmp dx, [CAREER_TEAM]
    setne bl
.w: or bl, al
    movzx eax, bl
    push eax                            ; (CalcMenuEntryAddress clobbers eax, ebx, edx)
    mov dword [D0], 23
    call CALC
    pop eax
    mov esi, [A0]
    mov [esi + 4], ax
    mov eax, TXT_MATCH
    cmp byte [KM_ALWAYS], 0
    je .m
    mov eax, TXT_ALWAYS
.m: mov [esi + 26h], eax
    ret

km_always:                              ; entry 23 (4.0.5, careers): SOLO PARTITA / SEMPRE
    pushad
    call SAVE_KITS
    xor byte [KM_ALWAYS], 1
    popad
    call KM_INIT
    jmp DRAW_MENU

km_keep:                                ; 4.0.5 SEMPRE: the career club's two kits (a slot of its name) into
    cmp byte [KM_ALWAYS], 0             ; careerTeam (careerFileBuffer + 0DB80h, saved in the .CAR) and into the
    je .x                               ; match's team buffer; a kit set this way is no kit a release shipped, so the
    cmp word [GAMETYPE], 4              ; season end's refresh (careerworld w_kits) keeps it
    jne .x
    mov edx, SLOTS
    call .one
    mov edx, SLOTS + SLOT_
.one:
    mov esi, [edx + 32]                 ; (4.3 row 116: the slot's TeamFile word = careerTeam's, never the name)
    test esi, esi
    jz .x
    mov ax, [esi]
    cmp ax, [CAREER_TEAM]
    jne .x
    lea esi, [edx + 18]
    mov edi, CAREER_TEAM + 1Ah
    mov ecx, 10
    rep movsb
    mov edi, [edx + 32]
    test edi, edi
    jz .x
    lea esi, [edx + 18]
    add edi, 1Ah
    mov ecx, 10
    rep movsb
.x: ret

"""

NOX_ASM = r"""
KM_MODE:                                ; (4.0.5: a build without the career cave - no career world, a test build -
    mov dword [D0], 23                  ; has no SEMPRE: entry 23 hidden, nothing kept. 4.2 (MC 16/11): these stubs
    call CALC                           ; live in obj4's KITS band (swreg.KITS_NOX_AT, written by kits.patch), so the
    mov esi, [A0]                       ; arg cave holds the same KITS code with or without the career cave)
    mov word [esi + 4], 1
KM_KEEP:
KM_ALWAYS_FN:
    ret
"""

KITS_ASM = r"""
km_open:                                ; fire on the KITS button (playMatchMenu entry 68)
    pushad
    db 0Fh, 1Fh, 44h, 0, 0xc1           ; (4.2: the editor opens on the team's kits)
    call same_match
    je .show                            ; same two teams: keep the edits
    mov byte [KM_ACTIVE], 0
    mov byte [KM_TEAM], 0
    mov byte [KM_ALWAYS], 0             ; (4.0.5: a new match starts as SOLO PARTITA)
    mov esi, [PM_TEAM1]
    mov edi, SLOTS
    call fill_slot
    mov esi, [PM_TEAM2]
    mov edi, SLOTS + SLOT_
    call fill_slot
    call auto_wear                      ; start from the game's automatic choice (Marco, 3.3.1)
    db 0Fh, 1Fh, 44h, 0, 0xc2           ; (4.2: the keepers' slots for these two teams)
.show:
    popad
    push dword [A6]
    mov dword [A6], KITS_MENU
    call SHOW_MENU
    pop dword [A6]
    ret

auto_wear:                              ; worn kits of the two slots <- the automatic choice: the first of
    pushad                              ; home-home, home-away, away-home, away-away the kit measure scores
    sub esp, 44                         ; below 11 (so the visitor changes first); none: both first kits
    mov esi, D0                         ; the game's D0..D7, A0..A2 are memory: keep them
    mov edi, esp
    mov ecx, 8
    rep movsd
    mov esi, A0
    mov ecx, 3
    rep movsd
    mov eax, [PM_TEAM1]
    mov [A0], eax
    mov eax, [PM_TEAM2]
    mov [A0 + 4], eax
    call km_measure
    xor edx, edx
.pick:
    cmp byte [SIMS + edx], 11
    jb .found
    inc edx
    cmp edx, 4
    jb .pick
    jmp .restore
.found:
    mov eax, edx
    shr eax, 1
    mov [SLOTS + 28], al
    and edx, 1
    mov [SLOTS + SLOT_ + 28], dl
.restore:
    mov esi, esp
    mov edi, D0
    mov ecx, 8
    rep movsd
    mov edi, A0
    mov ecx, 3
    rep movsd
    add esp, 44
    popad
    ret

km_measure:                             ; MeasureTeamKitsSimilarity; purple.py points it at pk_sim
    jmp MEASURE

km_fix:                                 ; ebx -> top slot, edi -> bottom slot; purple.py: jmp pk_fix
    ret
    times 4 nop

fill_slot:                              ; esi -> TeamFile, edi -> slot
    mov [edi + 32], esi
    push esi
    push edi
    add esi, 5                          ; teamName
    mov ecx, 17
    rep movsb
    mov byte [edi], 0
    pop edi
    pop esi
reset_kits:                             ; slot edi <- kits of its team file, first kit worn
    push esi
    push edi
    mov esi, [edi + 32]
    add esi, 26                         ; prShirtType .. secSocksColor
    add edi, 18
    mov ecx, 10
    rep movsb
    pop edi
    pop esi
    mov byte [edi + 28], 0
    ret

cur_slot:                               ; edi -> slot being edited, ebx -> the other one
    movzx eax, byte [KM_TEAM]
    imul edi, eax, SLOT_
    add edi, SLOTS
    xor eax, 1
    imul ebx, eax, SLOT_
    add ebx, SLOTS
    ret

km_init:                                ; SELECT KITS menu: init, and after every change
    pushad
    call cur_slot
    lea esi, [edi + 18]                 ; slot kits -> editTeamsTeam
    mov edi, EDIT_TEAM + 26
    mov ecx, 10
    rep movsb
    db 0Fh, 1Fh, 44h, 0, 0xc3           ; (4.2: the goalkeeper's kit in the first kit's place)
    call PRIM_CONV
    call SEC_CONV
    call MARK1
    call MARK2
    push dword [D0]
    push dword [A0]
    call cur_slot                       ; CalcMenuEntryAddress clobbers eax, ebx, edx (mul bx)
    push ebx
    push edi
    mov dword [D0], 1                   ; team name
    call CALC
    mov esi, [A0]
    mov edi, [esp]
    mov [esi + 26h], edi
    mov eax, [edi + 32]                 ; its box in the colour of who controls the team, as the game's menus
    mov al, [eax + 4]                   ; (teamControls): red computer, blue coach, purple player (Marco, 3.3.3)
    mov dx, 11
    cmp al, 1
    jne .coach
    mov dl, 10
.coach:
    cmp al, 3
    jne .color
    mov dl, 13
.color:
    mov [esi + 30], dx                  ; MenuEntry.bg.backAndFrameColor
    mov dword [D0], 2                   ; kit worn
    call CALC
    mov esi, [A0]
    mov edi, [esp]
    movzx eax, byte [edi + 28]
    mov eax, [wear_text + eax * 4]
    mov [esi + 26h], eax
    mov dword [D0], 3                   ; the other team
    call CALC
    mov esi, [A0]
    mov dword [esi + 26h], OTHER_BUF
    call KM_MODE                        ; (4.0.5: entry 23, SOLO PARTITA / SEMPRE - in the career cave)
    db 0Fh, 1Fh, 44h, 0, 0xc4           ; (4.2: entry 24's text, the keeper page's entries)
    pop edi
    pop ebx
    mov esi, ebx                        ; "NAME: KIT"
    mov edi, OTHER_BUF
.n: lodsb
    or al, al
    jz .e
    stosb
    jmp .n
.e: mov ax, ' :'
    xchg al, ah
    stosw
    movzx eax, byte [ebx + 28]
    mov esi, [kit_text + eax * 4]
.k: lodsb
    stosb
    or al, al
    jnz .k
    pop dword [A0]
    pop dword [D0]
    popad
    ret

save_kits:                              ; editTeamsTeam kits -> slot being edited
    xor eax, eax
    db 0Fh, 1Fh, 44h, 0, 0xc5           ; (4.2: on the keeper page, the goalkeeper's slot instead)
    test eax, eax
    jnz .k
    call cur_slot
    lea edi, [edi + 18]
    mov esi, EDIT_TEAM + 26
    mov ecx, 10
    rep movsb
.k: ret

km_switch:                              ; entry 1: edit the other team
    pushad
    call save_kits
    xor byte [KM_TEAM], 1
    popad
    call km_init
    jmp DRAW_MENU

km_wear:                                ; entry 2: first / second kit
    pushad
    call save_kits
    call cur_slot
    xor byte [edi + 28], 1
    popad
    call km_init
    jmp DRAW_MENU

km_reset:                               ; entry 22: this team's kits from its team file
    pushad
    xor eax, eax
    db 0Fh, 1Fh, 44h, 0, 0xc6           ; (4.2: on the keeper page, the goalkeeper back to AUTO)
    test eax, eax
    jnz .k
    call cur_slot
    call reset_kits
.k: popad
    call km_init
    jmp DRAW_MENU

km_ok:                                  ; entry 21
    pushad
    call save_kits
    call KM_KEEP
    db 0Fh, 1Fh, 44h, 0, 0xc7           ; (4.2: the goalkeepers' choice armed; SEMPRE: KEEPKIT.DAT)
    mov byte [KM_ACTIVE], 1
    mov esi, TXT_SET
    call set_button
    popad
    jmp SET_EXIT

km_cancel:                              ; entry 20
    pushad
    mov byte [KM_ACTIVE], 0
    mov dword [SLOTS + 32], 0           ; edits discarded
    db 0Fh, 1Fh, 44h, 0, 0xc8           ; (4.2: the goalkeepers' too)
    mov esi, TXT_AUTO
    call set_button
    popad
    jmp SET_EXIT

set_button:                             ; esi -> text of the pre-match button
    mov edi, BTN_BUF
.c: lodsb
    stosb
    or al, al
    jnz .c
    ret

same_match:                             ; ZF = 1: the slots hold this pre-match screen's two teams (by name, either
    push ecx                            ; order: friendlies reuse the same two team buffers, so pointers do not tell
    push esi                            ; matches apart); then the slots' team pointers are refreshed
    push edi
    cmp dword [SLOTS + 32], 0           ; cleared (cancel, or a match played)
    je .no
    mov esi, [PM_TEAM1]
    call find_slot
    test edi, edi
    jz .no
    mov ecx, edi
    mov esi, [PM_TEAM2]
    call find_slot
    test edi, edi
    jz .no
    cmp edi, ecx
    je .no
    mov [edi + 32], esi
    mov esi, [PM_TEAM1]
    mov [ecx + 32], esi
    cmp ecx, ecx
    jmp .out
.no:
    test esp, esp
.out:
    pop edi
    pop esi
    pop ecx
    ret

find_slot:                              ; esi -> TeamFile; out: edi -> slot with its name, or 0
    push ecx
    mov edi, SLOTS
    call .cmp
    je .ok
    mov edi, SLOTS + SLOT_
    call .cmp
    je .ok
    xor edi, edi
.ok:
    pop ecx
    ret
.cmp:
    push esi
    push edi
    add esi, 5
    mov ecx, 17
    repe cmpsb
    pop edi
    pop esi
    ret

apply_kit:                              ; edi -> slot, ecx -> topTeamInGame / bottomTeamInGame
    pushad
    movzx eax, byte [edi + 28]
    imul eax, eax, 5
    lea esi, [edi + 18 + eax]
    xor eax, eax
    lodsb
    mov [D0], eax
    lodsb
    mov [D0 + 4], eax
    lodsb
    mov [D0 + 8], eax
    lodsb
    mov [D0 + 12], eax
    lodsb
    mov [D0 + 16], eax
    mov [A0 + 4], ecx                   ; A1
    call CONVERT_KIT
    popad
    ret

pm_show:                                ; replaces `call ShowMenu` in ShowPlayMatchMenu ([A6] = playMatchMenu)
    pushad                              ; copy it now: SWOS++ patches the original in memory at start-up
%if TKBTN = 0                           ; (4.3 takers A1 in place: no copy - takers' tk_unp appends 68 + 69 to the
    mov esi, [A6]                       ;  unpacked original at UnpackMenu's end)
    mov edi, PM_COPY
    mov ecx, PM_LEN
    rep movsb
    mov byte [PM_COPY + E13_UP], KITS_
    mov dword [A6], PM_COPY
%endif
    call same_match                     ; a choice left by a pre-match screen exited without playing belongs to
    je .keep                            ; that match only (Marco, 3.2.4)
    mov byte [KM_ACTIVE], 0
    mov dword [SLOTS + 32], 0
    db 0Fh, 1Fh, 44h, 0, 0xc9           ; (4.2: the goalkeepers' choice too)
    mov esi, TXT_AUTO
    call set_button
.keep:
    popad
    jmp SHOW_MENU

kit_colors:                             ; replaces `mov eax, [A2]` at the start of SetInGameTeamsPrimaryColors
    cmp byte [KM_ACTIVE], 0
    je .auto
    pushad
    mov byte [KM_ACTIVE], 0             ; one match only
    mov dword [SLOTS + 32], 0           ; next KITS: start again from the team files
    mov esi, TXT_AUTO
    call set_button
    mov esi, [A2]
    call find_slot
    mov ebx, edi
    mov esi, [A2 + 4]                   ; A3
    call find_slot
    test ebx, ebx
    jz .none
    test edi, edi
    jz .none
    call km_fix                         ; purple.py: no purple vs maroon even by hand (Marco, 3.3.2)
    push edi
    mov edi, ebx
    mov ecx, TOP_TEAM
    call apply_kit
    pop edi
    mov ecx, BOTTOM_TEAM
    call apply_kit
    popad
    ret
.none:
    popad
.auto:
    mov eax, [A2]
    jmp SITPC + 5

align 4
wear_text: dd TXT_WEAR1, TXT_WEAR2
kit_text: dd TXT_K1, TXT_K2
"""


def _rel(d, c):
    return c + 5 + struct.unpack('<i', d[c + 1:c + 5])[0]


def _entries(menu, start, end):
    """Offsets of the packed entries in menu[start:end] (no -999 inside): {entry number: (entry offset, positions
    record offset or None)}, numbered from 0 at start."""
    out, k, n = {}, start, 0
    while k < end:
        w = struct.unpack_from('<h', menu, k)[0]
        if w == -998:
            k += 6
            continue
        assert w not in (-997, -996, -999), (k, w)
        e, pos = k, None
        k += 8
        while True:
            t = struct.unpack_from('<H', menu, k)[0]
            k += 2
            if t == 0:
                break
            assert t in PAYLOAD, (n, t)
            if t == 2:
                pos = k
            k += PAYLOAD[t]
        out[n] = (e, pos)
        n += 1
    assert k == end
    return out


def _unpacked(x, y, w, h, nav, color, n):
    """4.3 takers A1 in place: entry n as UnpackMenu leaves it (MenuEntry, 38h B) for a packed `x, y, w, h, 2 nav,
    4 color, 8 0 text, 13 select, 0` under the copy's origin -998 (0, -20) with InitMenuEntry's template (playMatchMenu
    has no -997 / -996: _pm_plain): x + 8, y - 20, frame + back colour, a string (flags 0), FIRE only. The text +26h
    and the select +2Ah: 0 here, takers' tk_unp writes them."""
    e = bytearray(0x38)
    struct.pack_into('<H', e, 2, n)
    e[8:12] = bytes(nav)
    e[0x0C:0x14] = b'\xff' * 8                          # (directions, skips: InitMenuEntry's -1)
    struct.pack_into('<hhhh', e, 0x14, x + 8, y - 20, w, h)
    struct.pack_into('<HIHH', e, 0x1C, 2, color, 2, 0)  # (ENTRY_FRAME_AND_BACK_COLOR, its colour; ENTRY_STRING, flags)
    struct.pack_into('<H', e, 0x2E, 0x20)               # (onSelectFireOnly's controlMask)
    return bytes(e)


def _pm_plain(d2, start, end):
    """playMatchMenu (packed, obj2 start..end incl. -999): its last template record is a reset (-996 after the last
    -997), so entries appended after it start from InitMenuEntry's template - 68 / 69's unpacked fields are its
    defaults + their own records (_unpacked). 68 entries."""
    k, n, reset, num = start + 16, 0, True, {}
    while True:
        w = struct.unpack_from('<h', d2, k)[0]
        if w == -999:
            break
        if w in (-998, -997, -996):
            reset = w == -996 or (reset and w == -998)
            k += 6 if w == -998 else 2
            if w == -997:                               # (the template entry itself: no entry number)
                k += 8
                while struct.unpack_from('<H', d2, k)[0]:
                    k += 2 + PAYLOAD[struct.unpack_from('<H', d2, k)[0]]
                k += 2
            continue
        num[k - start] = n
        k += 8
        while True:
            t = struct.unpack_from('<H', d2, k)[0]
            k += 2
            if t == 0:
                break
            assert t in PAYLOAD, ('playMatchMenu: record type', t)
            k += PAYLOAD[t]
        n += 1
    assert reset and k == end and n == 68, ('playMatchMenu: template not reset at its end / layout', reset, hex(k), n)
    return num                                          # ({entry offset from start: its number})


def _fix_targets(p, obj, lo, hi):
    return [(o, t_obj, t_off) for (s_obj, o, _, t_obj, t_off, *_r) in p.le.fixups()
            if s_obj == obj and lo <= o < hi]


def _career_syms(p):
    """4.0.5 SEMPRE: the game type word (4 = career) and careerTeam (careerFileBuffer + 0DB80h) - careerworld's sites,
    read from this exe's original bytes (every language)."""
    import careerworld
    import lepatch
    s = careerworld.sites(lepatch.LEPatch(bytes(p.le.data)))   # (a fresh patch of this exe's original bytes)
    return {'GAMETYPE': s['gametype'], 'CAREER_TEAM': (2, s['cfb'] + 0xDB80)}


def button(p, at, lang, area, extra=None):
    """KITS button + SELECT KITS menu; code and the playMatchMenu copy at obj1:at, data in obj2 area."""
    import nasmcave
    d = p.le.obj_bytes(1)
    d2 = p.le.obj_bytes(2)
    calls = {}
    for c in range(len(d) - 5):
        if d[c] == 0xE8:
            calls.setdefault(_rel(d, c), []).append(c)
    u32 = lambda b, o: struct.unpack_from('<I', b, o)[0]
    # CalcMenuEntryAddress, D0/A0: from ShowUseMatchTeamIfTraining (mov word [D0], 5; call Calc; mov esi, [A0];
    # mov word [esi+4], 1; mov ax, [g_trainingGame]), the one called by SetVariableButtons after
    # SetGameStartButtonText; DrawMenu: TogglePlayerCoach ends with `call SetVariableButtons; jmp DrawMenu`.
    hits = []
    for m in re.finditer(rb'\x66\xC7\x05....\x05\x00\xE8....\x8B\x35....\x66\xC7\x46\x04\x01\x00\x66\xA1', d, re.S):
        for c in calls.get(m.start(), []):
            if d[c - 5] == 0xE8 and d[c + 5:c + 7] == b'\xff\x35' and d[c + 11:c + 13] == b'\xc7\x05' \
                    and d[c + 17:c + 21] == b'\x07\0\0\0':
                hits.append((m.start(), c - 5))
    assert len(hits) == 1, hits
    show_use, svb = hits[0]
    D0, A0 = u32(d, show_use + 3), u32(d, show_use + 16)
    assert p.target(1, show_use + 3) == (2, D0) and p.target(1, show_use + 16) == (2, A0)
    calc = _rel(d, show_use + 9)
    draw = {_rel(d, c + 5) for c in calls.get(svb, []) if d[c + 5] == 0xE9}
    assert len(calls[svb]) == 6 and len(draw) == 1, (len(calls[svb]), draw)
    # SetInGameTeamsPrimaryColors: mov eax,[A2]; mov [A0],eax; mov eax,[A3]; mov [A1],eax; 6 x push; call Measure...;
    # ... mov word [D7], 0; mov esi, [A6]; cmp byte [esi], 11; inc dword [A6]; jb SetInGameTeamColors
    m = [x.start() for x in re.finditer(rb'\xA1....\xA3....\xA1....\xA3....(\xFF\x35....){6}\xE8', d, re.S)]
    assert len(m) == 1, m
    sitpc = m[0]
    A2 = u32(d, sitpc + 1)
    assert A2 == A0 + 8 and u32(d, sitpc + 6) == A0
    measure = _rel(d, sitpc + 56)                   # MeasureTeamKitsSimilarity: mov dword [A2], teamKitsSimilarity
    assert d[sitpc + 56] == 0xE8 and d[measure:measure + 2] == b'\xC7\x05' and u32(d, measure + 2) == A2
    sims = p.target(1, measure + 6)
    j = re.compile(rb'\x66\xC7\x05(....)\x00\x00\x8B\x35(....)\x80\x3E\x0B\xFF\x05....\x0F\x82', re.S).search(d, sitpc, sitpc + 0x100)
    assert u32(d, j.start() + 3) == D0 + 28 and u32(d, j.start() + 11) == A0 + 24    # D7, A6
    set_colors = j.end() + 4 + struct.unpack('<i', d[j.end():j.end() + 4])[0]
    # SetInGameTeamColors: ... mov dword [A1], topTeamInGame; call ConvertTeamKitColors; ... mov [A1], bottomTeamInGame
    a1 = re.compile(rb'\xC7\x05' + re.escape(struct.pack('<I', A0 + 4)) + rb'(....)\xE8', re.S)
    tb = list(a1.finditer(d, set_colors, set_colors + 0x200))[:2]
    top, bottom = (p.target(1, x.start() + 6) for x in tb)
    convert = _rel(d, tb[0].end() - 1)
    INFO.update(top=top, bottom=bottom, convert=convert, D0=D0, A0=A0)   # for purple.py
    INFO.update(sitpc=sitpc, set_colors=set_colors)                     # (4.3 purple.py pk_final)
    assert convert == _rel(d, tb[1].end() - 1)
    # ShowPlayMatchMenu: mov eax,[A1]; mov [playMatchTeam1Ptr],eax; mov eax,[A2]; mov [playMatchTeam2Ptr],eax; ...
    # mov dword [A6], playMatchMenu; call ShowMenu
    pm = [x for x in re.finditer(rb'\xA1' + re.escape(struct.pack('<I', A0 + 4)) + rb'\xA3(....)\xA1'
                                 + re.escape(struct.pack('<I', A2)) + rb'\xA3(....)', d, re.S)]
    pm_menu_hs = [x.start() - 8 for x in re.finditer(re.escape(PM_MENU_HEAD), d2)]
    assert len(pm_menu_hs) == 1, pm_menu_hs
    start = pm_menu_hs[0]
    refs = [(f[0], f[1]) for f in p.le.fixups() if (f[3], f[4]) == (2, start)]
    assert len(refs) == 1 and refs[0][0] == 1, refs
    a6site = refs[0][1]
    assert u32(d, a6site - 4) == A0 + 24 and d[a6site + 4] == 0xE8
    show_menu = _rel(d, a6site + 4)
    pm = [x for x in pm if 0 < a6site - x.start() < 0x80]
    assert len(pm) == 1, pm
    pm1, pm2 = p.target(1, pm[0].start() + 6), p.target(1, pm[0].start() + 16)
    # SetExitMenuFlag: mov word [g_exitMenu], 1; ret (g_exitMenu: ShowMenu's `push [g_currentMenuPtr];
    # mov word [g_exitMenu], 0; call ActivateMenu`)
    x = re.compile(rb'\xFF\x35....\x66\xC7\x05(....)\x00\x00\xE8', re.S).search(d, show_menu, show_menu + 0x60)
    exit_flag = x.group(1)
    se = [y.start() for y in re.finditer(rb'\x66\xC7\x05' + re.escape(exit_flag) + rb'\x01\x00\xC3', d)]
    assert len(se) == 1, se
    set_exit = se[0]
    # editTeamsMenu: the kit entries 4..19 start with ET_KITS and end before ET_AFTER; entry 5's input function is
    # EditTeamsChangeShirtsPrimary (mov dword [A6], editTeamsTeam; ...). InitEditTeamsMenu calls
    # PrimaryKitColorConversion, SecondaryKitColorConversion, MarkFirstKitShirt, MarkSecondKitShirt in a row.
    ks = [x.start() for x in re.finditer(re.escape(ET_KITS), d2)]
    assert len(ks) == 1, ks
    k0 = ks[0]
    k1 = d2.find(ET_AFTER, k0)
    assert k0 < k1 < k0 + 0x400
    et_entries = _entries(d2, k0, k1)
    assert sorted(et_entries) == list(range(16))                        # = editTeamsMenu entries 4..19
    e5, pos5 = et_entries[1]
    in5 = pos5 + 4 + 2 + 2                                              # type 14: mask, function
    assert struct.unpack_from('<hH', d2, pos5 + 4) == (14, 0x3C1)
    change1 = p.target(2, in5)[1]
    assert d[change1:change1 + 6] == b'\xC7\x05' + struct.pack('<I', A0 + 24)
    edit_team = p.target(1, change1 + 6)
    starts_et = lambda t: d[t:t + 6] == b'\xC7\x05' + struct.pack('<I', A0 + 24) and \
        u32(d, t + 6) == edit_team[1]
    seq = [c for c in range(len(d) - 20) if all(d[c + 5 * i] == 0xE8 and starts_et(_rel(d, c + 5 * i)) for i in range(4))]
    assert len(seq) == 1, seq
    prim, sec, mark1, mark2 = (_rel(d, seq[0] + 5 * i) for i in range(4))
    T = TEXTS[lang]
    assert len(T['auto']) <= 12 and len(T['set']) <= 12

    # obj2 data: variables, slots, buffers, texts, then the SELECT KITS packed menu
    data = bytearray(4 + 2 * SLOT)                                      # active, team; two slots
    off = {}
    def put(name, b, size=None):
        off[name] = len(data)
        data.extend(b + b'\0' * ((size or len(b) + 1) - len(b)))
    put('btn', T['auto'], 16)
    put('other', b'', 40)
    put('empty', b'')
    for k in ('title', 'cancel', 'ok', 'reset', 'k1', 'k2', 'auto', 'set', 'match', 'always'):
        put(k, T[k])
    put('gkbuf', b'', GK_BUF)                                            # (4.2 entry 24, kits.py kg_vis)
    put('wear1', T['wears'] + T['k1'])
    put('wear2', T['wears'] + T['k2'])
    while len(data) % 4:
        data.append(0)
    menu_at = len(data)
    ptrs = []                                    # (offset in data, obj, target) — obj 1 targets filled after asm
    menu = bytearray(struct.pack('<IIII', 0, 0, 0, 1))                 # init (km_init), return, draw, default entry 1
    ptrs.append((menu_at + 0, 1, 'km_init'))
    xat = ((extra[0] + 3) & ~3) if extra and extra[0] is not None else None   # (4.0.5 EXTRA_ASM: the career cave)
    def entry(x, y, w, h, nav=None, color=None, text=None, flags=0, select=None):
        b = bytearray(struct.pack('<hhhh', x, y, w, h))
        if nav:
            b += struct.pack('<H', 2) + bytes(v & 0xFF for v in nav)
        if color is not None:
            b += struct.pack('<HH', 4, color)
        if text is not None:
            b += struct.pack('<HH', 8, flags)
            ptrs.append((menu_at + len(menu) + len(b), 2, text))
            b += b'\0\0\0\0'
        if select is not None:
            b += struct.pack('<H', 13)
            ptrs.append((menu_at + len(menu) + len(b), 1, select))
            b += b'\0\0\0\0'
        menu.extend(b + b'\0\0')
    entry(0, 0, 193, 12, color=0x0A, text='title', flags=0x10)                                       # 0
    entry(0, 26, 193, 12, nav=(-1, 5, -1, 2), color=0x0B, text='empty', flags=0x10, select='km_switch')  # 1
    entry(0, 46, 193, 12, nav=(-1, 9, 1, GK_ENTRY), color=0x0E, text='empty', select='km_wear')       # 2
    entry(0, 66, 193, 10, text='empty')                                                              # 3
    kits = bytearray(d2[k0:k1])
    for o, t_obj, t_off in _fix_targets(p, 2, k0, k1):
        ptrs.append((menu_at + len(menu) + o - k0, t_obj, t_off))
    navfix = {1: (1, None, 1, None), 2: (2, None, None, None), 3: (2, None, None, None), 5: (2, None, None, None),
              6: (2, None, None, None), 7: (2, None, None, None), 8: (None, None, 1, None)}  # entries 5,6,7,9,10,11,12
    for n, (l, r, up, dn) in navfix.items():
        pos = et_entries[n][1]
        for i, v in enumerate((l, r, up, dn)):
            if v is not None:
                kits[pos - k0 + i] = v
    menu.extend(kits)
    menu.extend(struct.pack('<hhh', -998, 0, 0))
    entry(164, 185, 40, 15, nav=(23, 22, 2, -1), color=0x0E, text='cancel', select='km_cancel')      # 20
    entry(264, 185, 40, 15, nav=(22, -1, 19, -1), color=0x0E, text='ok', select='km_ok')             # 21
    entry(214, 185, 40, 15, nav=(20, 21, 11, -1), color=0x0C, text='reset', select='km_reset')       # 22
    entry(52, 185, 108, 15, nav=(-1, 20, GK_ENTRY, -1), color=0x0D, text='match', select='KM_ALWAYS_FN')   # 23
    entry(0, 86, 193, 12, nav=(-1, 5, 1, 20), color=0x0C, text='gkbuf', select='@gk')                 # 24 (4.2:
    menu.extend(struct.pack('<h', -999))                # 23: careers' SOLO PARTITA / SEMPRE, km_init sets its text;
                                                        # 24: PORTIERE: AUTO / SCELTO, kits.py kg_vis)
    data.extend(menu)
    assert _entries(menu, 16, len(menu) - 2) is not None or True
    base = area.add(bytes(data))
    while any((base + o) // 0x1000 != (base + o + 3) // 0x1000 for o, _, _ in ptrs):
        raise AssertionError('KITS data: a pointer straddles a page')

    # playMatchMenu copy with entry 68 (text: the button buffer, fire: km_open), placed first in the cave. pm_show
    # refreshes its first PM_LEN bytes from the original at every pre-match screen (keeps SWOS++'s run-time patches of
    # the original: its onReturn and an entry pointer); the build-time copy and its fixups make it valid without that.
    end = d2.find(b'\0\0\x19\xfc' + PM_MENU_TAIL, start) + 2
    assert start < end < start + 0x1000
    pmc = bytearray(d2[start:end])
    e13 = pmc.find(PM_ENTRY13)
    assert e13 > 0 and pmc.count(PM_ENTRY13) == 1
    pmc[e13 + 12] = KITS_ENTRY                                           # first player: up -> KITS
    org = pmc.rfind(struct.pack('<h', -998), 0, e13)                    # the menu origin entry 13 is placed from
    x_ = struct.unpack_from('<h', pmc, org + 2)[0] + struct.unpack_from('<h', PM_ENTRY13)[0]
    assert x_ in (17, 23), x_
    y_, h_, right = BUTTON
    w_ = right - 8 - x_
    ent = struct.pack('<hhh', -998, 0, -20) + struct.pack('<hhhhH', x_, y_, w_, h_, 2) + bytes((0xFF, 0xFF, 0xFF, 13))
    ent += struct.pack('<HHHH', 4, BUTTON_COLOR, 8, 0)
    buf_at = len(pmc) + len(ent)
    ent += struct.pack('<IH', 0, 13)
    sel_at = len(pmc) + len(ent)
    ent += struct.pack('<IH', 0, 0)
    pm_len = end - start
    pmc += ent
    tk = tk_on()                                        # 4.2 takers A1: entry 69 TIRATORI (same origin as 68); its
    if tk:                                              # text / select pointers: pm_show at run time (no fixups)
        tx, ty, tw, th = TK_BUTTON
        e6 = pmc.find(struct.pack('<hhhhH', 0, 189, 42, 15, 2))
        e8 = pmc.find(struct.pack('<hhhhH', 113, 207, 52, 12, 2))
        assert e6 > 0 and e8 > 0 and pmc.count(pmc[e6:e6 + 10]) == 1 and pmc.count(pmc[e8:e8 + 10]) == 1, (e6, e8)
        assert pmc[e6 + 10:e6 + 14] == bytes((0xFF, 50, 5, 9)) and pmc[e8 + 10:e8 + 14] == bytes((9, 7, 6, 0xFF))
        assert e6 + 14 <= pm_len and e8 + 14 <= pm_len
        t69 = struct.pack('<hhhhH', tx, ty, tw, th, 2) + bytes((6, 50, 5, 8)) + struct.pack('<HHHH', 4, TK_COLOR, 8, 0)
        tk_tp = len(pmc) + len(t69)
        t69 += struct.pack('<IH', 0, 13)
        tk_sp = len(pmc) + len(t69)
        t69 += struct.pack('<IH', 0, 0)
        pmc += t69
    pmc += struct.pack('<h', -999)
    if tk:
        tk_txt = len(pmc)
        pmc += TK_TEXTS[lang] + b'\0'
    pptrs = [(o - start, t_obj, t_off) for o, t_obj, t_off in _fix_targets(p, 2, start, end)]
    pptrs += [(buf_at, 2, 'btn'), (sel_at, 1, 'km_open')]
    if tk:                                              # (4.3 takers A1 in place, MC 26/11: no copy - takers' tk_unp
        num = _pm_plain(d2, start, end)                 #  appends 68 + 69 to the unpacked menu, from these templates)
        INFO['tk_tpl'] = (_unpacked(*struct.unpack_from('<hhhh', ent, 6), ent[16:20], BUTTON_COLOR, KITS_ENTRY) +
                          _unpacked(tx, ty, tw, th, t69[10:14], TK_COLOR, 69))
        assert struct.unpack_from('<hhh', ent, 0) == (-998, 0, -20) and ent[14:16] == b'\x02\x00', ent[:16].hex()
        INFO['tk_nav'] = dict(e13=num[e13], e6=num[e6], e8=num[e8])   # (13 up -> 68, GIOCA: right -> 69, ESCI up -> 69)
        assert INFO['tk_nav']['e13'] == 13, INFO['tk_nav']
        INFO['pm_menu'] = start
        mobj, mat = 1, None                             # (PM_COPY's symbols below: unused in a TKBTN build)
    else:
        mobj, mat = 1, (at + 15) & ~15
        while any((mat + o) // 0x1000 != (mat + o + 3) // 0x1000 for o, _, _ in pptrs):
            mat += 4
        assert not any(d[mat:mat + len(pmc)])
    if mat is not None:
        p.put(mobj, mat, bytes(pmc))
        at = (mat + len(pmc) + 15) & ~15
    INFO['pm_copy'] = (mobj, mat, len(pmc)) if mat is not None else None

    sym = {'D0': (2, D0), 'A0': (2, A0), 'A2': (2, A2), 'A6': (2, A0 + 24), 'CALC': (1, calc), 'DRAW_MENU': (1, draw.pop()),
           'SET_COLORS': (1, set_colors), 'SITPC': (1, sitpc), 'TOP_TEAM': top, 'BOTTOM_TEAM': bottom,
           'CONVERT_KIT': (1, convert), 'PM_TEAM1': pm1, 'PM_TEAM2': pm2, 'SHOW_MENU': (1, show_menu),
           'SET_EXIT': (1, set_exit), 'EDIT_TEAM': edit_team, 'PRIM_CONV': (1, prim), 'SEC_CONV': (1, sec),
           'MARK1': (1, mark1), 'MARK2': (1, mark2), 'KM_ACTIVE': (2, base), 'KM_TEAM': (2, base + 1),
           'SLOTS': (2, base + 4), 'SLOT_': (0, SLOT), 'BTN_BUF': (2, base + off['btn']),
           'OTHER_BUF': (2, base + off['other']), 'KITS_MENU': (2, base + menu_at),
           'TXT_AUTO': (2, base + off['auto']), 'TXT_SET': (2, base + off['set']),
           'TXT_WEAR1': (2, base + off['wear1']), 'TXT_WEAR2': (2, base + off['wear2']),
           'TXT_K1': (2, base + off['k1']), 'TXT_K2': (2, base + off['k2']),
           'PM_COPY': (mobj, mat if mat is not None else at), 'PM_LEN': (0, pm_len), 'E13_UP': (0, e13 + 12), 'KITS_': (0, KITS_ENTRY),
           'MEASURE': (1, measure), 'SIMS': sims, 'KM_ALWAYS': (2, base + 2),
           'TXT_MATCH': (2, base + off['match']), 'TXT_ALWAYS': (2, base + off['always']), **_career_syms(p),
           'TKBTN': (0, int(tk)), 'TK69_': (0, 69), **({k: (0, v) for k, v in (
               ('TK69_TXT', 0), ('TK69_TP', 0), ('TK69_SP', 0), ('E6_R', 0), ('E8_U', 0), ('TK69_FN', 0))}
               if tk else {k: (0, 0) for k in ('TK69_TXT', 'TK69_TP', 'TK69_SP', 'E6_R', 'E8_U', 'TK69_FN')})}
    src = KITS_ASM
    nox = None
    if xat is None:                                     # (no career cave: no SEMPRE, the stubs in obj4's KITS band,
        import swreg                                    #  kits.patch writes them: obj4 has no pages yet here)
        nox = nasmcave.assemble_obj(NOX_ASM, swreg.KITS_NOX_AT, sym, 4)       # (before sym names its labels)
        nlab = nasmcave.labels(NOX_ASM, swreg.KITS_NOX_AT, sym)
        sym.update({k: (4, nlab[k]) for k in ('KM_ALWAYS_FN', 'KM_KEEP', 'KM_MODE')})
        assert swreg.KITS_NOX_AT + len(nox[0]) <= swreg.KITS_END, ('kitcolors: NOX stubs past KITS_END', len(nox[0]))
    else:
        sym.update(KM_ALWAYS_FN=(1, xat), KM_KEEP=(1, xat + 5), KM_MODE=(1, xat + 10))
    code, fix, rel = nasmcave.assemble_obj(src, at, sym, 1)
    lab = nasmcave.labels(src, at, sym)
    if xat is not None:
        lab['KM_ALWAYS_FN'] = xat
        xsym = dict(sym, KM_INIT=(1, lab['km_init']), SAVE_KITS=(1, lab['save_kits']), CUR_SLOT=(1, lab['cur_slot']))
        xcode, xfix = nasmcave.assemble(EXTRA_ASM, xat, xsym)
        assert xcode[0] == xcode[5] == xcode[10] == 0xE9, xcode[:15].hex()
        assert not any(p.get(1, xat, len(xcode))), hex(xat)
        p.put(1, xat, xcode)
        for o, t_obj, t_off in xfix:
            p.add_ptr(1, xat + o, t_obj, t_off)
        extra[0] = xat + len(xcode)
    INFO.update(find_slot=lab['find_slot'], slots=(2, base + 4), xat=xat)
    INFO['nox'] = nox                               # (4.2: (code, fix, rel) at swreg.KITS_NOX_AT, or None)   # (4.0.6 kittrain.py: training's A / B)
    INFO.update(kg_sites={k: at + kg_site(code, v) for k, v in KG_SITES.items()},
                sym=dict({k: v for k, v in sym.items()
                          if k in ('D0', 'A0', 'CALC', 'EDIT_TEAM', 'SLOTS', 'KM_TEAM', 'KM_ALWAYS', 'DRAW_MENU',
                                   'GAMETYPE', 'CAREER_TEAM', 'PM_TEAM1', 'PM_TEAM2')},
                         SAVE_KITS=(1, lab['save_kits']), KM_INIT=(1, lab['km_init'])),
                gkbuf=(2, base + off['gkbuf']), lang=lang)       # (4.2 kits.py: the keeper page)
    if tk:                                          # (4.2 takers A2: the TIRATORI page reaches obj1 through the copy's
        INFO['tk'] = dict(show=show_menu, set_exit=set_exit, draw=sym['DRAW_MENU'][1], a6=A0 + 24, pm1=pm1,
                          km_open=lab['km_open'], btn=base + off['btn'], tpl=INFO['tk_tpl'], pm_menu=start)
    else:
        INFO.pop('tk', None)
    INFO['km_measure'] = lab['km_measure']          # purple.py: jmp pk_sim (purple vs maroon)
    INFO['km_fix'] = lab['km_fix']                  # purple.py: jmp pk_fix (manual kits)
    assert not any(d[at:at + len(code)])
    p.put(1, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(1, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:                     # (4.2: the NOX stubs' calls into obj4)
        p.add_rel(1, at + o, t_obj, t_off)
    for o, t_obj, t in ptrs:
        if t == '@gk':                              # (4.2: entry 24's select function, kits.py's kg_gk in obj4)
            INFO['gk_sel'] = base + o
            continue
        if isinstance(t, str) and t_obj == 1 and t not in lab:
            t_obj, t = sym[t]                       # (4.2: SEMPRE's select, the NOX stub in obj4)
        elif isinstance(t, str):
            t = lab[t] if t_obj == 1 else base + off[t]
        p.add_ptr(2, base + o, t_obj, t)
    for o, t_obj, t in (pptrs if mat is not None else ()):
        if isinstance(t, str):
            t = lab[t] if t_obj == 1 else base + off[t]
        p.add_ptr(mobj, mat + o, t_obj, t)
    assert d[a6site + 4] == 0xE8 and _rel(d, a6site + 4) == show_menu
    p.put(1, a6site + 5, struct.pack('<i', lab['pm_show'] - (a6site + 9)))
    assert p.get(1, sitpc, 1) == b'\xA1'
    p.remove(1, sitpc + 1)
    p.put(1, sitpc, b'\xE9' + struct.pack('<i', lab['kit_colors'] - (sitpc + 5)))

    print(f'exe: KITS: playMatchMenu obj2+{start:#x} -> ' + (f'obj{mobj}+{mat:#x} (+entry {KITS_ENTRY}, {len(pmc)} B, '
          'refreshed by pm_show), ' if mat is not None else f'in place (takers tk_unp: + {KITS_ENTRY} + 69), ') +
          f'SELECT KITS menu + data obj2+{base:#x} ({len(data)} B), code obj1+{at:#x} ({len(code)} B), '
          f'kit entries from obj2+{k0:#x}')
    return (at + len(code) + 15) & ~15
