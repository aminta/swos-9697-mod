"""4.3 DB editor SCREEN (Shaved; design internal/handoff/dbedit-screen-43.md section 1, 11 Q7 / Q9; step plan
dbsc-screen-map.md). obj4 band swreg.DBSC (0x31400..0x32000), DBSC=1 only (implies DBEDIT=1).

Step 1 - the entry: EditCustomTeamMenu's `call EditCustomTeam` -> dbs_menu:
  - CheckContinueAbortPrompt first (title = the game's EDIT CUSTOM TEAMS string, as EditCustomTeam's): a loaded
    competition is dropped before the choice, so the main file can be read into DBO_BUF (no career copy lost);
  - DBS_MENU (the game's packed menu format, as usmenu): title, the game's EDIT CUSTOM TEAMS label (Q9) -> the game's
    EditCustomTeam, byte for byte (its own prompt then finds no competition); DATABASE -> the editor (step 2: for now
    the menu again); RESET DATABASE (shown only when DBEDIT.EDT holds entries) -> the game's DoContinueAbortMenu
    (reset / the game's ABORT, default ABORT) -> dbs_reset (empty file written + read back), lastLoadedExtNumber 255;
    ESCI (the game's localized EXIT text, competitionStatsMenu's) -> SetExitMenuFlag -> the main menu.
  Every choice leaves the menu first (dbs_go), then runs: no editor screen nested inside the choice menu.
Also under the patcher's 'Original main menu' (Q7): the hook is not mainbtn's."""
import os
import re
import struct

LABELS = {}
FLOOR = 512                                     # DBSC band: bytes left at link (as STARS / DBED)

TEXTS = {                                       # (DATABASE, RESET DATABASE, the reset button, the prompt's two lines)
    'it': (b'DATABASE', b'AZZERA DATABASE', b'AZZERA', b'LE MODIFICHE AL DATABASE', b'SARANNO CANCELLATE'),
    'en': (b'DATABASE', b'RESET DATABASE', b'RESET', b'DATABASE CHANGES', b'WILL BE DELETED'),
    'fr': (b'BASE DE DONNEES', b'RAZ BASE', b'RAZ', b'LES MODIFS DE LA BASE', b'SERONT EFFACEES'),
    'de': (b'DATENBANK', b'DATENBANK ZURUECK', b'ZURUECK', b'DATENBANK-AENDERUNGEN', b'WERDEN GELOESCHT'),
}
BX, BW, BY, BDY = 52, 200, 60, 25               # the column (continueAbortMenu's 52..252), first y, step
EX, EY, EW = 204, 185, 96                       # ESCI (fmtpage's page menus)


def on():
    return os.environ.get('DBSC') == '1'


ASM = r"""
dbs_menu:                               ; EditCustomTeamMenu's `call EditCustomTeam`
    mov dword [A0], TITLE
    call CCAP                           ; (the game's: ZF = no competition / dropped)
    jnz .out
.show:
    mov byte [dbs_go], 0
    mov dword [A6], DBS_MENU
    call SHOW_MENU
    mov al, [dbs_go]
    cmp al, 1
    je .cust
    cmp al, 2
    je .show                            ; (step 2: the editor)
    cmp al, 3
    je .reset
.out:
    ret
.cust:
    jmp EDITCUST
.reset:
    mov dword [A0], TITLE
    mov dword [A1], RS_TXT
    mov dword [A2], RS_BTN
    mov dword [A3], ABORT_T
    mov word [D0], 1                    ; (default: ABORT)
    call DOCAM
    jnz .show
    pushad
    push es
    push ds
    pop es
    cld
    call DBS_RESET
    pop es
    popad
    mov byte [LASTEXT], 255             ; (as EditCustomTeam's exit: the team cache read again)
    jmp .show

dbs_init:                               ; onInit: DBEDIT.EDT read; RESET DATABASE only with entries (links follow)
    pushad
    push es
    push ds
    pop es
    cld
    call DBS_LOAD
    pop es
    test eax, eax
    setz [dbs_hid]                      ; (1 = RESET hidden; CalcMenuEntryAddress clobbers ebx)
    mov word [D0], 3
    call CALC
    mov esi, [A0]
    movzx ax, byte [dbs_hid]
    mov [esi + 4], ax
    mov word [D0], 2
    call CALC
    mov esi, [A0]
    mov al, 3                           ; (DATABASE's down: RESET, or ESCI when hidden)
    add al, [dbs_hid]
    mov [esi + 11], al
    mov word [D0], 4
    call CALC
    mov esi, [A0]
    mov al, 3                           ; (ESCI's up: RESET, or DATABASE)
    sub al, [dbs_hid]
    mov [esi + 10], al
    popad
    ret

dbs_c0: mov byte [dbs_go], 0
    jmp SETEXIT
dbs_c1: mov byte [dbs_go], 1
    jmp SETEXIT
dbs_c2: mov byte [dbs_go], 2
    jmp SETEXIT
dbs_c3: mov byte [dbs_go], 3
    jmp SETEXIT

dbs_go: db 0
dbs_hid: db 0
align 4
DBS_MENU:                               ; 0 title, 1 EDIT CUSTOM TEAMS, 2 DATABASE, 3 RESET DATABASE, 4 ESCI
    dd dbs_init, 0, 0, 1
    dw 0, 0, 304, 14
    dw 4, 17h
    dw 8, 0
    dd TITLE
    dw 0
DBS_BUTTONS
    dw -999
DBS_DATA
"""


def sites(p):
    """EditCustomTeamMenu's `call EditCustomTeam` (obj1 offset) and the game's symbols read from EditCustomTeam's
    own bytes: A0..A3, D0, the title string, CheckContinueAbortPrompt, DoContinueAbortMenu, aAbort,
    lastLoadedExtNumber."""
    c = p.le.obj_bytes(1)
    m = [x.start() for x in re.finditer(rb'\x66\xc7\x05(....)\xff\xff\xe8....\x66\xc7\x05\1\x00\x00\xe9', c, re.S)]
    assert len(m) == 1, ('dbsc: EditCustomTeamMenu', [hex(x) for x in m])
    call = m[0] + 9
    assert bytes(p.get(1, call, 5)) == c[call:call + 5], 'dbsc: EditCustomTeamMenu call already patched'
    ect = call + 5 + struct.unpack_from('<i', c, call + 1)[0]
    fx = {s: (t, o) for so, s, _, t, o, *_ in p.le.fixups() if so == 1}
    body = c[ect:ect + 0x140]
    assert body[:2] == b'\xc7\x05' and body[10:11] == b'\xe8', 'dbsc: EditCustomTeam head'
    a0, title = fx[ect + 2], fx[ect + 6]
    ccap = (1, ect + 15 + struct.unpack_from('<i', body, 11)[0])
    q = re.search(rb'\xc7\x05........\xc7\x05........\xc7\x05........\xc7\x05........\x66\xc7\x05....\x00\x00\xe8(....)',
                  body, re.S)
    assert q and fx[ect + q.start() + 2] == a0 and fx[ect + q.start() + 6] == title, 'dbsc: the SAVE / ABORT prompt'
    k = ect + q.start()
    a1, a2, a3 = fx[k + 12], fx[k + 22], fx[k + 32]
    abort = fx[k + 36]
    d0 = fx[k + 43]
    docam = (1, ect + q.end() + struct.unpack('<i', q.group(1))[0])
    t = re.search(rb'\xc6\x05....\xff\xc7\x05........\xe9', body[q.end():], re.S)
    assert t, 'dbsc: EditCustomTeam exit (lastLoadedExtNumber)'
    k2 = ect + q.end() + t.start()
    assert fx[k2 + 9] == a0 and fx[k2 + 13] == title, 'dbsc: exit A0'
    last = fx[k2 + 2]
    assert a1[1] == a0[1] + 4 and a2[1] == a0[1] + 8 and a3[1] == a0[1] + 12, ('dbsc: A0..A3', a0, a1, a2, a3)
    d0raw = c[k + 43:k + 47]                            # CommonMenuExit: mov word [D0], 11 / call CalcMenuEntryAddress /
    r = [x for x in re.finditer(rb'\x66\xc7\x05' + re.escape(d0raw) + rb'\x0b\x00\xe8(....)\x8b\x35', c, re.S)]
    cl = {x.end() - 2 + struct.unpack('<i', x.group(1))[0] for x in r}   # mov esi, [A0] (save career's entry)
    assert len(cl) == 1, ('dbsc: CalcMenuEntryAddress', [hex(x) for x in cl])
                                                        # ContinueSelected / AbortSelected: mov word [contAbortResult], 0 / 1
    r2 = [x for x in re.finditer(rb'\x66\xc7\x05(....)\x00\x00\xe8(....)\xc3', c, re.S)
          if re.search(rb'\x66\xc7\x05' + re.escape(x.group(1)) + rb'\x01\x00\xe8', c[x.end():x.end() + 0x40])]
    se = {x.end() - 1 + struct.unpack('<i', x.group(2))[0] for x in r2}   # call SetExitMenuFlag
    assert len(se) == 1, ('dbsc: SetExitMenuFlag', [hex(x) for x in se])
    se = se.pop()
    assert c[se:se + 3] == b'\x66\xc7\x05' and c[se + 7:se + 10] == b'\x01\x00\xc3', ('dbsc: SetExitMenuFlag body', c[se:se + 10].hex())  # (mov word [g_exitMenu], 1 / ret)
    return call, dict(SETEXIT=(1, se), CALC=(1, cl.pop()), A0=a0, A1=a1, A2=a2, A3=a3, D0=d0, TITLE=title, CCAP=ccap, DOCAM=docam, ABORT_T=abort,
                      LASTEXT=last, EDITCUST=(1, ect))


def _str(b):
    return 'db ' + ', '.join(str(x) for x in b + b'\0')


def patch(p, lang):
    """the menu + glue at obj4:swreg.DBSC_AT (DBSC=1 only); after dbedx.patch (dbo_load_main) and fmtpage (WN).
    Returns the end, or None."""
    if not on():
        return None
    import cobj
    import dbedx
    import fmtpage
    import nasmcave
    import swefile
    import swreg
    import swe
    assert dbedx.on(), 'dbsc: DBSC=1 needs DBEDIT=1'
    at, lim = swreg.DBSC_AT, swreg.DBSC_END
    assert not any(p.get(4, at, lim - at)), 'dbsc: obj4 DBSC band not free'
    call, sym = sites(p)
    ext = {n: swe.LABELS[n] for n in ('DBO_BUF', 'DBO_N', 'DBO_SRC', 'DBO_RC')}
    ext['dbo_load_main'] = dbedx.LABELS['dbo_load_main'][:2]
    ext['swe_save_atomic'] = swefile.LABELS['swe_save_atomic'][:2]
    obj = cobj.compile_c(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dbsc.c'),
                         ['-Oz', '-fno-zero-initialized-in-bss'], sections=True)
    syms, c_end, bss = cobj.link(p, obj, at, (4, 0), externs=ext, limit=lim, text_obj=4, roots=('dbs_load', 'dbs_reset'))
    assert bss == 0, ('dbsc.c: no .bss', bss)
    gat = (c_end + 15) & ~15
    t = TEXTS[lang]
    lbl = ['TITLE', 'DB_T', 'RS_T']
    btn = []
    for k in range(3):                                  # (links: left, right, up, down; dbs_init fixes 2 down / 4 up)
        up = 0xFF if k == 0 else k
        down = k + 2
        btn += [f'    dw {BX}, {BY + BDY * k}, {BW}, 15', '    dw 2', f'    db 0FFh, 0FFh, {up}, {down}', '    dw 4, 0Eh',
                '    dw 8, 0', f'    dd {lbl[k]}', '    dw 13', f'    dd dbs_c{k + 1}', '    dw 0']
    btn += [f'    dw {EX}, {EY}, {EW}, 15', '    dw 2', '    db 0FFh, 0FFh, 3, 0FFh', '    dw 4, 0Ch',
            '    dw 8, 0', '    dd EXIT_T', '    dw 13', '    dd dbs_c0', '    dw 0']
    pad = lambda s: s.center(33).encode() if isinstance(s, str) else s.decode().center(33).encode()
    data = [f'DB_T: {_str(t[0])}', f'RS_T: {_str(t[1])}', f'RS_BTN: {_str(t[2])}',
            f'RS_TXT: db 2', f'    {_str(pad(t[3]))}', f'    {_str(pad(t[4]))}']
    src = nasmcave.sub(ASM, 'DBS_BUTTONS\n', '\n'.join(btn) + '\n')
    src = nasmcave.sub(src, 'DBS_DATA\n', '\n'.join(data) + '\n')
    site, _, _, show, _ = fmtpage.locate(p)            # (the competition view's STAT: A6, ShowMenu, and its EXIT entry -
    fx1 = {s: (t, o) for so, s, _, t, o, *_r in p.le.fixups() if so == 1}   # the game's own localized EXIT text +
    a6, (mobj, moff) = fx1[site + 2], fx1[site + 6]     #  on-select; the original bytes: fmtpage retargets the site)
    d2 = p.le.obj_bytes(2)
    mend = moff + 16
    while struct.unpack_from('<h', d2, mend)[0] != -999:
        mend += 2
    ents = fmtpage._entries(d2, moff + 16, mend)
    assert mobj == 2 and len(ents) == 5, ('dbsc: competitionStatsMenu', ents)
    fx2 = {o: (t_obj, t_off) for s_obj, o, _, t_obj, t_off, *_r in p.le.fixups() if s_obj == 2 and moff <= o < mend}
    sym.update(A6=a6, SHOW_MENU=(1, show), EXIT_T=fx2[ents[4][0] + 22],
               DBS_LOAD=syms['dbs_load'][:2], DBS_RESET=syms['dbs_reset'][:2])
    code, fix, rel = nasmcave.assemble_obj(src, gat, sym, 4)
    lab = nasmcave.labels(src, gat, sym)
    end = gat + len(code)
    assert lim - end >= FLOOR, ('dbsc: the DBSC band floor (512 B free)', hex(end), hex(lim))
    assert not any(p.get(4, gat, len(code))), 'dbsc: glue room not free'
    p.put(4, gat, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(4, gat + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(4, gat + o, t_obj, t_off)
    if p.rel_target(1, call + 1):
        p.remove(1, call + 1)
    p.branch(1, call, 0xE8, 4, lab['dbs_menu'])
    LABELS.clear()
    LABELS.update(syms, **{k: (4, v) for k, v in lab.items()})
    print(f'exe: DB editor screen (4.3, DBSC=1) step 1: obj4+{at:#x}..{end:#x} (C {c_end - at} B, glue {len(code)} B, '
          f'{lim - end} B left in DBSC); EditCustomTeamMenu obj1+{call:#x} -> dbs_menu')
    return end
