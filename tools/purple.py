"""Purple kits (3.3.0): an 11th kit colour, 10 = purple (Fiorentina, Anderlecht, Austria Wien, Valladolid...).

In a match sprites use palette entries 0..15 only, all taken: 0/7/8/9 pitch, 1/2/3 grey/white/black, 4/5/6 skin,
10..15 the kit colours (red, blue, MAROON = the "brown" kit colour 6, light blue, green, yellow); shirtColorTable maps
the 10 kit colours to them. Purple borrows entry 12 for the match: kit colour 10 converts to entry 12 like maroon,
and when the kits worn in the match have purple and no maroon, entry 12 becomes purple in the match palette.
- shirtColorTable (10 bytes, followed by a string) -> an 11-byte copy (10 -> 12); its two users (ConvertTeamColor,
  ConvertPlayerDressColor) retargeted.
- conflictingBasicTeamColorsTable / conflictingShortsTeamColorsTable (10 words each, adjacent; rows as kitcolors.py
  leaves them) -> 11-row copies: purple clashes with purple and maroon (and maroon with purple), so the game's own kit
  choice gives one of them its other kit when they meet (Fiorentina-Torino).
- kTeamColorsTable (the kit sprites of the two kit editors, Edit Teams and SELECT KITS; palette entries 0..15 only)
  -> 11 words; the Edit Teams kit editor cycles 0..10. 3.3.4 (Marco): purple draws with a menu entry of its own,
  purple in the editor's menu only (pk_edit records it; pk_menu, on the two `call UnpackMenu` of ActivateMenu /
  RestorePreviousMenu, puts the menus' colour back in every other menu), so purple and maroon show together. 4.3: that
  entry is 9 (grey 18, drawn on neither editor screen: harness histograms of SELECT KITS incl. the keeper page and of
  Edit Teams incl. the player popup); 3.3.4..4.2 used 4, the shade of the player faces Edit Teams lists, so every face
  there showed purple dots.
- ConvertTeamKitColors (writes the kit a team wears into topTeamInGame / bottomTeamInGame): its first instruction
  `mov al, [D0]` becomes `call pk_mark`, which records for that team whether shirt, stripes (not on a plain shirt),
  shorts or socks are purple or maroon.
- the match palette: GameLoop's `mov ecx, 768 / rep movsb` (savedPalette -> g_workingPalette, before the upper half is
  darkened from it) and the stadium screen's two copies of the stad.256 palette (ShowStadiumInit, the line-ups before
  the match; 3.3.1: the second copy, which the screen keeps, was missed) become `call pk_pal`: the
  same copy, then entry 12 = purple when a team wears purple and none wears maroon.
"""
import re
import struct

import kitcolors
import nasmcave

PURPLE = 10                     # the new kit colour
SLOT = 12                       # the palette entry it borrows (maroon's)
RGB = (24, 8, 34)               # 6-bit VGA purple (Fiorentina's viola)
MAROON = 6
MENU_MAROON = (27, 0, 9)        # entry 12 of the menu palettes (FILL.256, STAD.256)
MENU_SLOT = 9                   # purple in the two kit editors (3.3.4; 4.3: 9, not 4); menu sprites: 0..15 only;
                                # 9 (grey 18) is drawn on neither editor screen (4, a skin shade: Edit Teams' faces)
MENU_GREY = (18, 18, 18)        # entry 9 of the menu palettes (FILL.256, STAD.256, BGSTILL.256...)

ASM = r"""
pk_mark:                                ; replaces `mov al, [D0]` at the start of ConvertTeamKitColors
    pushad                              ; D0 shirt type, D1 shirt, D2 stripes, D3 shorts, D4 socks, A1 -> team
    mov eax, [A1]
    xor ebx, ebx
    cmp eax, TOP
    je .team
    inc ebx
    cmp eax, BOTTOM
    jne .out
.team:
    xor ecx, ecx                        ; bit 0 purple, bit 1 maroon
    mov al, [D0 + 4]
    call .chk
    cmp byte [D0], 0                    ; a plain shirt has no stripes
    je .nostripes
    mov al, [D0 + 8]
    call .chk
.nostripes:
    mov al, [D0 + 12]
    call .chk
    mov al, [D0 + 16]
    call .chk
    mov [MARKS + ebx], cl
.out:
    popad
    mov al, [D0]
    ret
.chk:
    cmp al, PURPLE_
    jne .m
    or cl, 1
    ret
.m:
    cmp al, MAROON_
    jne .r
    or cl, 2
.r:
    ret

pk_pal:                                 ; replaces `mov ecx, 768 / rep movsb` (esi -> source palette, edi -> working)
    push eax
    push edi
    mov ecx, 768
.copy:
    mov al, [esi]
    mov [edi], al
    inc esi
    inc edi
    dec ecx
    jnz .copy
    pop edi
    mov al, [MARKS]
    or al, [MARKS + 1]
    cmp al, 1                           ; purple, no maroon
    jne .done
    mov byte [edi + SLOT_ * 3], R_
    mov byte [edi + SLOT_ * 3 + 1], G_
    mov byte [edi + SLOT_ * 3 + 2], B_
.done:
    pop eax
    ret

pk_edit:                                ; replaces `mov dword [A6], editTeamsTeam` at the start of Primary- and
    mov dword [A6], EDITTEAM            ; SecondaryKitColorConversion (the Edit Teams / SELECT KITS kit sprites)
    pushad                              ; 3.3.4: purple draws with entry MSLOT_ of its own (kTeamColorsTable), so
    mov eax, [CURMENU]                  ; purple and maroon show together (Marco: maroon shorts on the second kit
    mov [PKMENU], eax                   ; turned the purple first kit maroon); the entry is purple in this menu only
    mov cl, 1
    call pk_setpal
    popad
    ret

pk_menu:                                ; replaces `call UnpackMenu` in ActivateMenu and RestorePreviousMenu
    pushad                              ; (A0 -> the menu shown next): MSLOT_ purple in the kit editor's menu, the
    mov eax, [A0V]                      ; menus' grey elsewhere
    xor ecx, ecx
    cmp eax, [PKMENU]
    sete cl
    call pk_setpal
    popad
    jmp UNPACK

pk_setpal:                              ; cl = 1 purple, 0 the menus' grey in MSLOT_ (and the menus' maroon in SLOT_)
    cmp cl, [PKON]
    je .out
    mov [PKON], cl
    mov edi, WORKING
    call .set
    mov edi, FADE
    call .set
    mov esi, WORKING
    call SETPAL
.out:
    ret
.set:
    mov eax, MB_ << 16 | MG_ << 8 | MR_
    mov [edi + SLOT_ * 3], ax
    shr eax, 16
    mov [edi + SLOT_ * 3 + 2], al
    mov eax, BB_ << 16 | BG_ << 8 | BR_
    test cl, cl
    jz .put
    mov eax, B_ << 16 | G_ << 8 | R_
.put:
    mov [edi + MSLOT_ * 3], ax
    shr eax, 16
    mov [edi + MSLOT_ * 3 + 2], al
    ret

pk_sim:                                 ; replaces `call MeasureTeamKitsSimilarity` in SetInGameTeamsPrimaryColors
    call MEASURE                        ; teamKitsSimilarity[i] (i = A0 kit * 2 + A1 kit, < 11 = the kits may meet)
    pushad
    mov esi, [A0V]
    mov edi, [A1V]
    xor edx, edx
.combo:                                 ; purple worn by one team and maroon by the other: they cannot share
    mov eax, edx                        ; palette entry 12, so that pair of kits counts as clashing (99)
    shr eax, 1
    lea eax, [eax * 4 + eax]
    lea ebx, [esi + eax + 26]
    xor ecx, ecx
    call kitchk
    mov ebp, ecx
    mov eax, edx
    and eax, 1
    lea eax, [eax * 4 + eax]
    lea ebx, [edi + eax + 26]
    xor ecx, ecx
    call kitchk
    mov eax, ecx                        ; swap the other team's bits: purple <-> maroon
    and eax, 1
    add eax, eax
    shr ecx, 1
    and ecx, 1
    or eax, ecx
    test eax, ebp
    jz .next
    mov byte [SIM + edx], 99
.next:
    inc edx
    cmp edx, 4
    jb .combo
    popad
    ret

pk_fix:                                 ; kits set by hand (kitcolors km_fix): ebx -> top slot, edi -> bottom slot
    pushad                              ; (kits at +18, 5 bytes each; worn kit at +28). Purple vs maroon: the
    mov esi, ebx                        ; maroon team takes its other kit; else maroon in it (then in its own)
    mov al, [esi + 28]                  ; becomes the shirt colour; else the purple team takes its other kit
    mov ah, [edi + 28]
    call pf_clash
    jz .done
    mov al, [edi + 28]
    xchg esi, edi
    call pf_bits                        ; bottom slot's worn kit
    xchg esi, edi
    test cl, 2
    jnz .roles                          ; bottom wears maroon: esi = purple team, edi = maroon team
    xchg esi, edi
.roles:
    mov al, [esi + 28]                  ; 1. maroon team: other kit
    mov ah, [edi + 28]
    xor ah, 1
    call pf_clash
    jnz .recolor
    xor byte [edi + 28], 1
    jmp .done
.recolor:
    mov al, [edi + 28]                  ; 2. its other kit without maroon
    xor al, 1
    push eax
    call pf_recolor
    pop eax
    jc .own
    mov [edi + 28], al
    jmp .done
.own:
    mov al, [edi + 28]                  ; 3. the kit it wears without maroon
    call pf_recolor
    jnc .done
    xor byte [esi + 28], 1              ; 4. the purple team's other kit
.done:
    popad
    ret

pf_bits:                                ; esi -> slot, al = kit -> cl: 1 purple, 2 maroon (eax, ebx changed)
    movzx eax, al
    imul eax, eax, 5
    lea ebx, [esi + eax + 18]
    xor ecx, ecx
    jmp kitchk

pf_clash:                               ; al = kit of slot esi, ah = kit of slot edi -> ZF = 0: purple vs maroon
    push edx
    mov dh, ah
    call pf_bits
    mov dl, cl
    mov al, dh
    xchg esi, edi
    call pf_bits
    xchg esi, edi
    mov al, cl                          ; the other side's bits swapped: purple <-> maroon
    and al, 1
    add al, al
    shr cl, 1
    and cl, 1
    or al, cl
    test al, dl
    pop edx
    ret

pf_recolor:                             ; edi -> slot, al = kit: maroon parts -> the shirt colour (CF = 1: the
    movzx eax, al                       ; shirt itself is maroon, nothing changed)
    imul eax, eax, 5
    lea ebx, [edi + eax + 18]
    mov dl, [ebx + 1]
    cmp dl, MAROON_
    jne .have
    cmp byte [ebx], 0
    je .fail
    mov dl, [ebx + 2]
    cmp dl, MAROON_
    je .fail
.have:
    mov ecx, 1
.part:
    cmp byte [ebx + ecx], MAROON_
    jne .next
    mov [ebx + ecx], dl
.next:
    inc ecx
    cmp ecx, 5
    jb .part
    clc
    ret
.fail:
    stc
    ret

kitchk:                                 ; ebx -> kit (type, shirt, stripes, shorts, socks) -> cl |= 1 purple, 2 maroon
    mov al, [ebx + 1]
    call pk_mark.chk
    cmp byte [ebx], 0
    je .ns
    mov al, [ebx + 2]
    call pk_mark.chk
.ns:
    mov al, [ebx + 3]
    call pk_mark.chk
    mov al, [ebx + 4]
    jmp pk_mark.chk
"""


def _retarget(p, site, toff):
    p.retarget(1, site, 2, toff)
    p.put(1, site, struct.pack('<I', toff))


def patch(p, area, at):
    """After kitcolors.patch (conflict rows) and kitcolors.button (INFO). Code at obj1:at; returns its end."""
    info = kitcolors.INFO
    assert info, 'kitcolors.button first'
    d1, d2 = p.le.obj_bytes(1), p.le.obj_bytes(2)
    fix = list(p.le.fixups())

    # 1. shirtColorTable -> 11 bytes
    old = bytes([1, 2, 3, 6, 10, 11, 12, 13, 14, 15])
    t = d2.find(old + b'data/team')
    assert t >= 0
    refs = [o for so, o, ty, to, tt, *_ in fix if so == 1 and to == 2 and tt == t]
    assert len(refs) == 2, refs
    tab = area.add(old + bytes([SLOT]) + b'\0')
    for o in refs:
        _retarget(p, o, tab)

    # 2. the two conflict tables -> 11 rows (current rows: kitcolors' variant)
    pat = rb'\x66\x81\x25....\xff\x00\x66\x81\x25....\xff\x00\x66\xd1\x25....\xc7\x05....(....)'
    sites = [m.start(1) for m in re.finditer(pat, d1, re.S)]
    assert len(sites) == 2, sites
    for o in sites:
        toff = p.target(1, o)[1]
        rows = list(struct.unpack('<10H', p.get(2, toff, 20)))
        rows[MAROON] |= 1 << PURPLE
        rows.append(1 << PURPLE | 1 << MAROON)
        _retarget(p, o, area.add(struct.pack('<11H', *rows)))

    # 2b. kTeamColorsTable (menu kit sprites: kit colour -> palette entry, 10 words) -> 11 words
    kt = d2.find(struct.pack('<10H', *old) + bytes([70, 71]))
    krefs = [o for so, o, ty, to, tt, *_ in fix if so == 1 and to == 2 and tt == kt]
    assert kt >= 0 and len(krefs) == 6, krefs
    ktab = area.add(struct.pack('<11H', *old, MENU_SLOT))         # 3.3.4: purple -> an entry of its own (pk_edit)
    for o in krefs:                                                 # (shirt, shorts and socks of both editors)
        _retarget(p, o, ktab)

    # 2c. the Edit Teams kit editor cycles 0..9: wrap down `sub byte [D0], 1 / jns / mov byte [D0], 9` -> 10,
    #     wrap up `add byte [D0], 1 / cmp byte [D0], 10 / jnz` -> 11 (shirt, stripes, shorts, socks; both kits)
    down = [m for m in re.finditer(rb'\x80\x2D(....)\x01(?:\x79.|\x0F\x89....)\xC6\x05(....)\x09', d1, re.S)
            if m.group(1) == m.group(2)]
    assert len(down) == 8, len(down)
    lo, hi = down[0].start() - 0x100, down[-1].start() + 0x100
    up = [m for m in re.finditer(rb'\x80\x05(....)\x01\x80\x3D(....)\x0A\x75', d1, re.S)
          if m.group(1) == m.group(2) and lo <= m.start() <= hi]
    assert len(up) == 8, len(up)
    for m in down:
        assert p.get(1, m.end() - 1, 1) == b'\x09'
        p.put(1, m.end() - 1, bytes([PURPLE]))
    for m in up:
        assert p.get(1, m.start() + 13, 1) == b'\x0A'
        p.put(1, m.start() + 13, bytes([PURPLE + 1]))

    # 3. ConvertTeamKitColors: first instruction mov al, [D0]
    conv, D0, A0 = info['convert'], info['D0'], info['A0']
    assert p.get(1, conv, 5) == d1[conv:conv + 5] and d1[conv] == 0xA0 and p.target(1, conv + 1) == (2, D0)

    # 4. palette copies: GameLoop (mov esi, savedPalette / mov edi, g_workingPalette / mov ecx, 768 / rep movsb) and
    #    ShowStadiumInit (add esi, 64000 / mov edi, g_workingPalette / mov ecx, 768 / rep movsb / mov A0, aStad_256)
    gl = [x.start() for x in re.finditer(rb'\xBE....\xBF....\xB9\x00\x03\x00\x00\xF3\xA4', d1, re.S)]
    st = [x.start() for x in re.finditer(rb'\x81\xC6\x00\xFA\x00\x00\xBF....\xB9\x00\x03\x00\x00\xF3\xA4\xC7\x05', d1, re.S)]
    assert len(st) == 1, st
    working = p.target(1, st[0] + 7)
    gl = [x for x in gl if p.target(1, x + 6) == working]
    assert len(gl) == 1, [hex(x) for x in gl]
    # ShowStadiumInit loads stad.256 twice and copies its palette after each load: the second copy (followed by
    # `push D0`) is the one the screen keeps, so both are hooked
    st2 = [x.start() for x in re.finditer(rb'\x81\xC6\x00\xFA\x00\x00\xBF....\xB9\x00\x03\x00\x00\xF3\xA4\xFF\x35', d1, re.S)]
    st2 = [x for x in st2 if 0 < x - st[0] < 0x80 and p.target(1, x + 7) == working]
    assert len(st2) == 1, st2
    copies = [gl[0] + 10, st[0] + 11, st2[0] + 11]       # the `mov ecx, 768` of each

    # 5. the kit editor: Primary/SecondaryKitColorConversion start `mov dword [A6], editTeamsTeam / mov [A2], .. /
    #    mov [A3], kTeamColorsTable`; SetPalette, g_workingPalette, g_fadePalette from FillPalettes
    edits = [o - 26 for o in krefs if d1[o - 26:o - 24] == b'\xC7\x05' and d1[o - 16:o - 14] == b'\xC7\x05'
             and d1[o - 6:o - 4] == b'\xC7\x05']
    assert len(edits) == 2, edits
    a6, et = p.target(1, edits[0] + 2), p.target(1, edits[0] + 6)
    assert all(p.target(1, e + 2) == a6 and p.target(1, e + 6) == et for e in edits)
    fp = re.search(rb'\xbf....\xbe....\xb9\x0f\x00\x00\x00', d1, re.S)
    fade = p.target(1, fp.start() + 1)
    assert p.target(1, fp.start() + 6) == (2, working[1])
    q = d1.find(b'\xBE', fp.end())
    assert p.target(1, q + 1) == (2, working[1]) and d1[q + 5] == 0xE8
    setpal = q + 10 + struct.unpack('<i', d1[q + 6:q + 10])[0]

    # 6. the game's automatic kit choice (SetInGameTeamsPrimaryColors) only sees similar-looking kits: its single
    #    `call MeasureTeamKitsSimilarity`, which starts `mov A2, offset teamKitsSimilarity`, becomes `call pk_sim`
    #    (3.3.1: Fiorentina in purple vs Barcelona's blue and maroon stripes was drawn maroon)
    calls = [m.end() - 1 for m in re.finditer(rb'\xA1....\xA3....\xA1....\xA3....(?:\xFF\x35....){6}\xE8', d1, re.S)
             if d1[m.start() + 1:m.start() + 5] == struct.pack('<I', A0 + 8)        # (kitcolors hooked its
             and d1[m.start() + 6:m.start() + 10] == struct.pack('<I', A0)]          # first instruction)
    meas = [c + 5 + struct.unpack('<i', d1[c + 1:c + 5])[0] for c in calls]
    assert len(calls) == 1 and d1[meas[0]:meas[0] + 2] == b'\xC7\x05' and p.target(1, meas[0] + 2) == (2, A0 + 8), calls
    sim = p.target(1, meas[0] + 6)

    marks = area.add(b'PKMK\0\0\0\0') + 4             # tag: the harness finds the marks by it
    pkmenu = area.add(b'\0' * 8)                      # the kit editor's menu, entry MSLOT_ purple (0/1)

    # 7. menu changes (3.3.4): ActivateMenu's `mov eax, A6 / mov g_currentMenuPtr, eax / mov eax, A6 / mov A0, eax /
    #    mov A1, offset g_currentMenu / push D0 / call UnpackMenu` and RestorePreviousMenu's other call of it
    am = [m for m in re.finditer(rb'\xA1(....)\xA3....\xA1(....)\xA3....\xC7\x05........\xFF\x35....\xE8', d1, re.S)
          if m.group(1) == m.group(2) and p.target(1, m.start() + 16) == (2, A0)]
    assert len(am) == 1, am
    ucall = am[0].end() - 1
    unpack = ucall + 5 + struct.unpack('<i', d1[ucall + 1:ucall + 5])[0]
    ucalls = [j.start() for j in re.finditer(rb'\xE8', d1) if j.start() + 5 <= len(d1)
              and j.start() + 5 + struct.unpack('<i', d1[j.start() + 1:j.start() + 5])[0] == unpack]
    assert len(ucalls) == 2 and ucall in ucalls, ucalls
    curmenu = p.target(1, am[0].start() + 6)
    at = (at + 15) & ~15
    sym = {'D0': (2, D0), 'A1': (2, A0 + 4), 'TOP': info['top'], 'BOTTOM': info['bottom'], 'MARKS': (2, marks),
           'PURPLE_': (0, PURPLE), 'MAROON_': (0, MAROON), 'SLOT_': (0, SLOT), 'MSLOT_': (0, MENU_SLOT),
           'R_': (0, RGB[0]), 'G_': (0, RGB[1]), 'B_': (0, RGB[2]),
           'MR_': (0, MENU_MAROON[0]), 'MG_': (0, MENU_MAROON[1]), 'MB_': (0, MENU_MAROON[2]),
           'A6': a6, 'EDITTEAM': et, 'WORKING': working, 'FADE': fade, 'SETPAL': (1, setpal),
           'MEASURE': (1, meas[0]), 'A0V': (2, A0), 'A1V': (2, A0 + 4), 'SIM': sim,
           'CURMENU': curmenu, 'PKMENU': (2, pkmenu), 'PKON': (2, pkmenu + 4), 'UNPACK': (1, unpack),
           'BR_': (0, MENU_GREY[0]), 'BG_': (0, MENU_GREY[1]), 'BB_': (0, MENU_GREY[2])}
    code, cfix = nasmcave.assemble(ASM, at, sym)
    lab = nasmcave.labels(ASM, at, sym)
    assert not any(p.get(1, at, len(code)))
    p.put(1, at, code)
    for o, t_obj, t_off in cfix:
        p.add_ptr(1, at + o, t_obj, t_off)
    p.remove(1, conv + 1)
    p.put(1, conv, b'\xE8' + struct.pack('<i', lab['pk_mark'] - (conv + 5)))
    for e in edits:
        p.remove(1, e + 2)
        p.remove(1, e + 6)
        p.put(1, e, b'\xE8' + struct.pack('<i', lab['pk_edit'] - (e + 5)) + b'\x90' * 5)
    assert p.get(1, calls[0], 5) == d1[calls[0]:calls[0] + 5]
    p.put(1, calls[0], b'\xE8' + struct.pack('<i', lab['pk_sim'] - (calls[0] + 5)))
    km = info['km_measure']                         # SELECT KITS' automatic start (kitcolors auto_wear) too
    assert p.get(1, km, 1) == b'\xE9' and km + 5 + struct.unpack('<i', p.get(1, km + 1, 4))[0] == meas[0]
    p.put(1, km, b'\xE9' + struct.pack('<i', lab['pk_sim'] - (km + 5)))
    kf = info['km_fix']                             # kits set by hand (3.3.2): jmp pk_fix
    assert p.get(1, kf, 5) == b'\xC3\x90\x90\x90\x90'
    p.put(1, kf, b'\xE9' + struct.pack('<i', lab['pk_fix'] - (kf + 5)))
    for c in ucalls:
        assert p.get(1, c, 5) == d1[c:c + 5]
        p.put(1, c, b'\xE8' + struct.pack('<i', lab['pk_menu'] - (c + 5)))
    for c in copies:
        assert p.get(1, c, 7) == b'\xB9\x00\x03\x00\x00\xF3\xA4'
        p.put(1, c, b'\xE8' + struct.pack('<i', lab['pk_pal'] - (c + 5)) + b'\x90\x90')
    print(f'exe: purple kits: colour {PURPLE} -> palette {SLOT} when no maroon (code obj1+{at:#x}, {len(code)} B; '
          f'ConvertTeamKitColors obj1+{conv:#x}, kit choice obj1+{calls[0]:#x}, palette copies ' + ', '.join(f'obj1+{c:#x}' for c in copies) + ')')
    return at + len(code)

# Clubs the game (and the mod's packs) dressed in maroon for want of purple: their kit colour 6 becomes 10.
CLUBS = {b'FIORENTINA', b'AUSTRIA VIENNA', b'AUSTRIA WIEN', b'ANDERLECHT', b'TOULOUSE', b'VALLADOLID',
         b'SAPRISSA DEPORTO', b'SON HIROSHIMA', b'DEFENSOR SPORT', b'AUSTRIA SALZBURG'}
VANILLA_FILES = (1, 2, 13, 35, 47, 55, 71)   # original team files with such a club and nothing else changed by the mod
TEAM_SIZE = 684


def recolor(data, header=True):
    """Team file bytes (header: the 2-byte count first) -> (bytes, clubs recoloured): CLUBS' kit colour 6 -> 10."""
    d, n, o0 = bytearray(data), 0, 2 if header else 0
    for k in range((len(d) - o0) // TEAM_SIZE):
        o = o0 + k * TEAM_SIZE
        if bytes(d[o + 5:o + 22]).split(b'\0')[0] in CLUBS:
            for at in (27, 28, 29, 30, 32, 33, 34, 35):             # shirt, stripes, shorts, socks of both kits
                if d[o + at] == MAROON:
                    d[o + at] = PURPLE
            n += 1
    return bytes(d), n
