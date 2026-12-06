"""4.3 DB editor SCREEN (Shaved; design internal/handoff/dbedit-screen-43.md section 1, 11 Q7 / Q9; step plan
dbsc-screen-map.md). obj4 band swreg.DBSC (0x31400..0x32000), DBSC=1 only (implies DBEDIT=1).

Step 1 - the entry: EditCustomTeamMenu's `call EditCustomTeam` -> dbs_menu:
  - CheckContinueAbortPrompt first (title = the game's EDIT CUSTOM TEAMS string, as EditCustomTeam's): a loaded
    competition is dropped before the choice, so the main file can be read into DBO_BUF (no career copy lost);
  - DBS_MENU (the game's packed menu format, as usmenu): title, the game's EDIT CUSTOM TEAMS label (Q9) -> the game's
    EditCustomTeam, byte for byte (its own prompt then finds no competition); DATABASE -> the editor (step 2: for now
    dbs_db); RESET DATABASE (shown only when DBEDIT.EDT holds entries) -> the game's DoContinueAbortMenu
    (reset / the game's ABORT, default ABORT) -> dbs_reset (empty file written + read back), lastLoadedExtNumber 255;
    ESCI (the game's localized EXIT text, competitionStatsMenu's) -> SetExitMenuFlag -> the main menu.
  Every choice leaves the menu first (dbs_go), then runs: no editor screen nested inside the choice menu.
Also under the patcher's 'Original main menu' (Q7): the hook is not mainbtn's.

Step 2 - DATABASE (dbs_db): EditCustomTeam's own picker set-up with our header DB_HDR, IMPORT's categories (D2 1, D3 1,
D4 0: clubs + national teams), the game's EditTeamsCallback; ed_db (dbs_ed) 1 while it runs. Its club list = World
2026-27's when the main menu's world setting is it (dbs_d0, chained ahead of mainbtn's mb_d0 on ChooseTeamsDialog's
call; the 1996-97 setting and Europe 1984-85 -> the game's 1996-97 list, MC Q1). Exit: ed_db 0, DBO_SRC 0,
lastLoadedExtNumber 255 (step 5 adds the SAVE / ABORT prompt; until then nothing is written).

EXPORT / IMPORT / MERGE (dbsc-export.md): menu entries 5..7 (shown 1 2 3 5 6 7 4); the game's save dialog
(SelectFileToSaveDialog) / load dialog (GetFilenameAndExtension) with '.EDT', then dbsc.c dbs_export / dbs_import (the
names DBEDIT and CUSTOMS refused). The dialogs take .EDT through 4 sites (io_sites / io_apply): FindFiles' first-letter
test (a named extension listed as it is, '*.*' unchanged), the two dialogs' `cmp D1, '.HIL'` (dbs_ext) and the file
list's description (dbs_dsc: 'DB')."""
import os
import re
import struct

LABELS = {}
FLOOR = 512                                     # DBSC band: bytes left at link (as STARS / DBED)

TEXTS = {                                       # (DATABASE, RESET DATABASE, the reset button, the prompt's two lines,
    'it': (b'DATABASE', b'AZZERA DATABASE', b'AZZERA', b'LE MODIFICHE AL DATABASE', b'SARANNO CANCELLATE',   # the picker's
           b'DATABASE - SCEGLI SQUADRA', b'RIPRISTINA', b'ALMENO 2 PER REPARTO', b'DATABASE PIENO',
           b'SALVATAGGIO FALLITO', b'SALVA', b'DATABASE MODIFICATO'),                                                                     # header)
    'en': (b'DATABASE', b'RESET DATABASE', b'RESET', b'DATABASE CHANGES', b'WILL BE DELETED', b'DATABASE - SELECT TEAM',
           b'RESET TEAM', b'AT LEAST 2 PER LINE', b'DATABASE FULL', b'SAVE FAILED', b'SAVE', b'DATABASE CHANGED'),
    'fr': (b'BASE DE DONNEES', b'RAZ BASE', b'RAZ', b'LES MODIFS DE LA BASE', b'SERONT EFFACEES',
           b'BASE - CHOISIR EQUIPE', b'RAZ EQUIPE', b'AU MOINS 2 PAR LIGNE', b'BASE PLEINE',
           b'ECHEC SAUVEGARDE', b'SAUVER', b'BASE MODIFIEE'),
    'de': (b'DATENBANK', b'DATENBANK ZURUECK', b'ZURUECK', b'DATENBANK-AENDERUNGEN', b'WERDEN GELOESCHT',
           b'DATENBANK - TEAM WAEHLEN', b'ORIGINAL', b'MINDESTENS 2 PRO REIHE', b'DATENBANK VOLL',
           b'SPEICHERN FEHLGESCHLAGEN', b'SPEICHERN', b'DATENBANK GEAENDERT'),
}
IO_TEXTS = {                                    # EXPORT / IMPORT / MERGE (dbsc-export.md): the three buttons, the three
    'it': (b'ESPORTA', b'IMPORTA', b'UNISCI', b'ESPORTA DATABASE', b'IMPORTA DATABASE', b'UNISCI DATABASE',  # dialogs'
           b'SOSTITUIRE LE MODIFICHE ATTUALI?', b'UNIRE AL DATABASE ATTUALE?', b'FILE NON VALIDO',     # titles, the two
           b'NOME RISERVATO', b'NON DISPONIBILE CON SWOS++'),                                         # prompts, the
    'en': (b'EXPORT', b'IMPORT', b'MERGE', b'EXPORT DATABASE', b'IMPORT DATABASE', b'MERGE DATABASE',  # two errors
           b'REPLACE THE CURRENT CHANGES?', b'MERGE INTO THE CURRENT DATABASE?', b'INVALID FILE', b'RESERVED NAME',
           b'NOT AVAILABLE WITH SWOS++'),
    'fr': (b'EXPORTER', b'IMPORTER', b'FUSIONNER', b'EXPORTER LA BASE', b'IMPORTER UNE BASE', b'FUSIONNER UNE BASE',
           b'REMPLACER LES MODIFS ACTUELLES?', b'FUSIONNER AVEC LA BASE ACTUELLE?', b'FICHIER INVALIDE',
           b'NOM RESERVE', b'INDISPONIBLE AVEC SWOS++'),
    'de': (b'EXPORTIEREN', b'IMPORTIEREN', b'ZUSAMMENFUEHREN', b'DATENBANK EXPORT', b'DATENBANK IMPORT',
           b'DATENBANK VEREINEN', b'AKTUELLE AENDERUNGEN ERSETZEN?', b'IN AKTUELLE DATENBANK EINFUEGEN?',
           b'UNGUELTIGE DATEI', b'NAME RESERVIERT', b'MIT SWOS++ NICHT MOEGLICH'),
}                                               # ([10]: IMPORT / MERGE under SWOS++, row 74 MC 29/11: the box)
NOSPP_PX = 137                                  # (the widest text this box already shows: SVF_T 'SPEICHERN FEHLGESCHLAGEN')


def _io_guard():
    """(MC 29/11) every IO text in the menu fonts; the SWOS++ box text no wider than the box's widest shipped text."""
    from complist import px, font_odd
    bad = [(k, x, font_odd(x.decode())) for k, v in IO_TEXTS.items() for x in v if font_odd(x.decode())]
    bad += [(k, v[10], px(v[10].decode())) for k, v in IO_TEXTS.items() if px(v[10].decode()) > NOSPP_PX]
    assert not bad, ('dbsc: IO texts', bad)
EDT = 0x2E454454                                # '.EDT' as the game's extension dword (MASM order: the '.' on top)
D0_ASM = r"""
dbs_d0:                                 ; ChooseTeamsDialog's world choice (mainbtn's mb_d0 call site, chained ahead):
    cmp dword [HDR], DB_HDR             ; the DATABASE picker's club list = World 2026-27's when the main menu's
    jne MB_D0                           ; setting is it (or one the build lacks), else the game's 1996-97 list
    mov byte [D0], 0FFh                 ; (Europe 1984-85 -> 1996-97, MC Q1; national teams: the game's list)
    cmp word [TTYPE], 1
    jne .r
    push eax
    movzx eax, byte [SETTING]
    cmp eax, MAXW_
    ja .w
    test eax, eax
    jnz .p
.w: mov byte [D0], WID_
.p: pop eax
.r: ret
"""
BX, BW, BY, BDY = 52, 200, 60, 21               # the column (continueAbortMenu's 52..252), first y, step
EX, EY, EW = 204, 185, 96                       # ESCI (fmtpage's page menus)
RX, RW = 144, 68                                # step 3: RESET TEAM = entry 20 widened left (IMPORT: 164, 40; the coach
                                                # name ends at 142, UNDO starts at 214): a 60-px label + the 8-px margin
ED_ASM = r'''
dbs_mcc:                                ; step 3 - se_ctl's first call (stars' st_mcc, chained): the edit page in
    call PREV                           ; DB mode (dbs_ed, and face 0's before-draw = EditTeamsPlayersBeforeDraw)
    cmp byte [dbs_ed], 0
    jne .db
    mov byte [ES_HOLD], 0               ; (not the DATABASE editor: es_nm free)
    ret
.db:pushad
    cmp word [CURMENU + 10h], 58         ; (the page's entry count first: a menu shown over it - the floor's error box -
    jb .nr                              ;  is unpacked in the same buffer and keeps the page's stale entry 23)
    cmp dword [CURMENU + 16h + 23 * 38h + 30h], EPBD
    jne .nr
    mov ax, [FIRE]                      ; (row 116, MC 603: the page opens on the team name; a select still held from
    or ax, [SHORTFIRE]                  ;  the picker must not start its InputText: es_hold = 8 quiet page frames to
    jz .q                               ;  wait, re-armed while FIRE is still held from it; es_nm and the FIRE lock
    cmp byte [ES_HOLD], 0               ;  below read it. Once 0 a new press is the player's: never re-armed)
    je .h
    mov byte [ES_HOLD], 8
    jmp .h
.q: cmp byte [ES_HOLD], 0
    je .h
    dec byte [ES_HOLD]
.h:
    call ES_ON                          ; (row 116: with the stops, the number box (FIRE on NUMBER) and the faces'
    je .es                              ;  looks are the page's; ROLE's stop is dbs_pos)
    mov byte [SE_DW], 0                 ; the number box never lights (its dwell; RIGHT = the move to the name)
    mov word [CURMENU + 16h + 38h + 4], 0   ; entry 1 (the header's right box) = the DB marker
    mov word [CURMENU + 16h + 38h + 22h], 2
    mov word [CURMENU + 16h + 38h + 24h], 0
    mov dword [CURMENU + 16h + 38h + 26h], DB_MK
    mov word [CURMENU + 16h + 20 * 38h + 14h], RX_     ; entry 20: IMPORT -> RESET TEAM
    mov word [CURMENU + 16h + 20 * 38h + 18h], RW_
    mov dword [CURMENU + 16h + 20 * 38h + 26h], RT_T
    mov dword [CURMENU + 16h + 20 * 38h + 2Ah], dbs_rst
    mov dword [CURMENU + 16h + 21 * 38h + 2Ah], dbs_ok  ; OK: the diff into the overlay (step 4)
    mov esi, CURMENU + 16h + 23 * 38h + 2Ah ; faces 23..38: FIRE = the next outfield role
    mov ecx, 16
.f: mov dword [esi], dbs_pos
    add esi, 38h
    loop .f
    jmp .ne
.es:
    mov word [CURMENU + 16h + 38h + 4], 0   ; (the same DB marker, RESET TEAM, OK)
    mov word [CURMENU + 16h + 38h + 22h], 2
    mov word [CURMENU + 16h + 38h + 24h], 0
    mov dword [CURMENU + 16h + 38h + 26h], DB_MK
    mov word [CURMENU + 16h + 20 * 38h + 14h], RX_
    mov word [CURMENU + 16h + 20 * 38h + 18h], RW_
    mov dword [CURMENU + 16h + 20 * 38h + 26h], RT_T
    mov dword [CURMENU + 16h + 20 * 38h + 2Ah], dbs_rst
    mov dword [CURMENU + 16h + 21 * 38h + 2Ah], dbs_ok
.ne:
    mov ebx, [CURMENU + 0Ch]            ; FIRE: the game's on the names 39..54, OK, UNDO, RESET TEAM and the faces
    test ebx, ebx                       ; (the two above), consumed on every other entry (team name, coach, kits,
    jz .x                               ; colours, shirt types)
    movzx eax, word [ebx + 2]
    cmp eax, 20
    jae .nt
    call ES_ON                          ; (row 116: with the stops the team name (0) and the coach (3) keep FIRE:
    jne .lock                           ;  InputText; dbs_okdiff's format-4 0xFE / 0xFD entries)
    test eax, eax
    jz .tc
    cmp eax, 3
    jne .lock
.tc:cmp byte [ES_HOLD], 0               ; (the team name / coach: FIRE after the wait only)
    jne .lock
    jmp .x
.nt:
    cmp eax, 22
    jb .x
    jne .n
    mov byte [dbs_rt], 0                ; (UNDO: the session's start state again, no reset pending)
    jmp .x
.n: cmp eax, 55
    jb .x
    cmp eax, 61                         ; (row 116: the stops 61.. keep FIRE)
    jae .x
.lock:
    mov word [FIRE], 0
    mov word [SHORTFIRE], 0
    jmp .x
.nr:mov byte [ES_HOLD], 8               ; (not the page - the picker, a box over it: the next page waits)
.x: popad
.r: ret

dbs_pos:                                ; a face's on-select in DB mode (A5 = it): dbsc.c dbs_posnext - the next
    pushad                              ; outfield role (TD TS D AD AS C A, a keeper row: nothing), no reprice; a
    mov ebx, [A5]                       ; move under the role floor (< 2 DF / MF / FW, MC 24/11) refused: the game's
    movzx eax, word [ebx + 2]           ; error box (ShowErrorMenu: errorText, A6 = continueMenu, ShowMenu)
    cmp eax, ROL0                       ; (row 116: a ROLE stop's row)
    jb .fc
    sub eax, ROL0 - 23
.fc:
    sub eax, 23
    jb .x
    cmp eax, 16
    jae .x
    push es
    push ds
    pop es
    cld
    push eax
    push ETT + 76
    call DBS_POSNEXT
    add esp, 8
    pop es
    test eax, 100h
    jz .d
    mov dword [ERRTEXT], FLOOR_T
    mov dword [A6R], CONTMENU
    call SHOWMENU
.d: call DRAWMENU
.x: popad
    ret

dbs_rst:                                ; RESET TEAM (entry 20's on-select in DB mode): the team as the database
    pushad                              ; file has it - its file read again with the overlay bypassed (DBO_RAW,
    movzx eax, byte [LASTEXT]           ; MC Q2), the game's UNDO copy (editTeamsSelectedTeam -> the page,
    push eax                            ; InitEditTeamsMenu, DrawMenu), then the file read again with the overlay
    mov byte [DBO_RAW], 1               ; (UNDO stays the session's start state); dbs_rt = 1: at OK the team's
    mov byte [LASTEXT], 255             ; entries go (step 4)
    mov [D0], eax
    call LOADTF
    call UNDO
    mov byte [DBO_RAW], 0
    mov byte [LASTEXT], 255
    pop eax
    mov [D0], eax
    call LOADTF
    mov byte [dbs_rt], 1
    popad
    ret

dbs_ok:                                 ; OK (entry 21's on-select in DB mode, step 4): the file read again with the
    pushad                              ; overlay bypassed (the pristine record at editTeamsSelectedTeam), the team's
    movzx eax, byte [LASTEXT]           ; entries rebuilt from the page's diff (dbs_okdiff), the file read again with
    push eax                            ; the new overlay (the picker shows the edit); then the game's exit. Nothing
    mov byte [DBO_RAW], 1               ; for CUSTOMS.EDT (no saveCustomTeams, no copy-back). Over the cap (-11): the
    mov byte [LASTEXT], 255             ; page stays (step 5: the message)
    mov [D0], eax
    call LOADTF
    push es
    push ds
    pop es
    cld
    push dword [ETS]
    push ETT
    call DBS_OKDIFF
    add esp, 8
    pop es
    mov [dbs_okrc], eax
    mov byte [DBO_RAW], 0
    mov byte [LASTEXT], 255
    pop eax
    mov [D0], eax
    call LOADTF
    cmp dword [dbs_okrc], -11
    popad
    je .stay
    mov byte [dbs_rt], 0
    jmp SETEXIT
.stay:                                  ; (step 5: over the cap, the page stays + DATABASE PIENO)
    mov dword [ERRTEXT], FULL_T
    mov dword [A6R], CONTMENU
    jmp SHOWMENU

align 4
dbs_okrc: dd 0
dbs_rt: db 0
DB_MK: db 'DB', 0
'''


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
    je .db
    cmp al, 3
    je .reset
    cmp al, 4
    je .exp
    cmp al, 5
    je .imp
    cmp al, 6
    je .mrg
.out:
    ret
.exp:                                   ; EXPORT: the game's save dialog (.EDT), DBO_BUF (DBEDIT.EDT as read at the
    mov dword [A0], DB_MK + 2              ; menu) to NAME.EDT, atomic + read back (dbsc.c dbs_export)
    mov dword [D0], EDT_
    mov dword [A1], EXP_T
    call SELSAVE
    jnz .show
    pushad
    push es
    push ds
    pop es
    cld
    call DBS_EXPORT
    pop es
    mov [dbs_rc], eax
    popad
    mov eax, [dbs_rc]
    mov edx, SVF_T
    cmp eax, -3
    je .err
    jmp .chk
.imp:
    mov dword [dbs_tb], IMP_TB
    jmp .io
.mrg:
    mov dword [dbs_tb], MRG_TB
.io:                                    ; IMPORT (REPLACE) / MERGE: the game's load dialog (.EDT), the confirm prompt
    mov edx, NOSPP_T                    ; (row 74, MC 29/11) under SWOS++ (blond's SPPMMI gate) no dialog: its .HIL
    cmp byte [SPPMMI], 66h              ; hook lists no .EDT and the 0-file dialog hung at the next key - the box,
    jne .err                            ; back on this menu
    mov dword [A0], DB_MK + 2              ; (default ABORT), dbsc.c dbs_import (DBEDIT.EDT written; any refusal: the
    mov dword [D0], EDT_                ; database as it was)
    mov esi, [dbs_tb]
    mov eax, [esi]
    mov [A1], eax
    call GETFILE
    jnz .show
    mov esi, [dbs_tb]
    mov eax, [esi]
    mov [A0], eax
    mov eax, [esi + 4]
    mov [A1], eax
    mov eax, [esi + 8]
    mov [A2], eax
    mov dword [A3], ABORT_T
    mov word [D0], 1
    call DOCAM
    jnz .show
    mov esi, [dbs_tb]
    pushad
    push es
    push ds
    pop es
    cld
    push dword [esi + 12]
    call DBS_IMPORT
    add esp, 4
    pop es
    mov [dbs_rc], eax
    popad
    mov byte [DBO_SRC], 0               ; (the overlay read again at the next team read, the team cache too)
    mov byte [LASTEXT], 255
    mov eax, [dbs_rc]
    mov edx, FULL_T
    cmp eax, -11
    je .err
    mov edx, SVF_T
    cmp eax, 13
    je .err
.chk:
    test eax, eax
    jz .show
    mov edx, RSV_T
    cmp eax, -2
    je .err
    mov edx, BADF_T
.err:
    mov [ERRTEXT], edx
    mov dword [A6R], CONTMENU
    call SHOWMENU
    jmp .show
.cust:
    jmp EDITCUST
.db:
    jmp dbs_db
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

dbs_db:                                 ; step 2 - DATABASE: EditCustomTeam's picker with our header (the world list
    mov byte [dbs_ed], 1                ; by the main menu's setting: dbs_d0), the game's EditTeamsCallback; every
    mov word [NUMSEL], 0                ; exit clears ed_db, DBO_SRC 0 (the overlay read again at the next team read),
    mov word [SAVECT], 0                ; lastLoadedExtNumber 255 (the game's team cache: no edit stays in memory;
DBS_PK1
.again:                                 ; step 5: the SAVE / ABORT prompt before these). Step 4: the picker again after
    mov byte [dbs_rt], 0                ; each team (IMPORT's picker returns after one pick, EDIT CUSTOM TEAMS' list
    mov dword [A0], DB_HDR              ; stays) until it is left (D0 = -1)
    mov dword [A1], EDITCB
    mov word [D2], 1                    ; (clubs + national teams, no custom teams: IMPORT's D2 1 D3 1 D4 0)
    mov word [D3], 1
    mov word [D4], 0
    call CHOOSE_TD
    cmp word [D0], -1
    jne .again
    cmp byte [DBS_CHG], 0               ; step 5: edits not on disk -> the game's SAVE / ABORT prompt (EditCustomTeam's
    je .done                            ; title, its text, our SAVE label, its ABORT); SAVE = dbs_save (atomic write +
    mov dword [A0], DB_T                ; read-back; a refused file found at the start kept as DBEDIT.BAD); a failed
    mov dword [A1], CH_TXT              ; write = SALVATAGGIO FALLITO (the file as it was); ABORT = the overlay read
    mov dword [A2], SV_T                ; again from DBEDIT.EDT at the next team read (DBO_SRC 0)
    mov dword [A3], ABORT_T
    mov word [D0], 0
    call DOCAM
    jnz .done
    pushad
    push es
    push ds
    pop es
    cld
    call DBS_SAVE
    pop es
    test eax, eax
    popad
    jz .done
    mov dword [ERRTEXT], SVF_T
    mov dword [A6R], CONTMENU
    call SHOWMENU
.done:
DBS_PK0
    mov byte [DBS_CHG], 0
    mov byte [dbs_ed], 0
    mov byte [DBO_SRC], 0
    mov byte [LASTEXT], 255
    ret

DBS_D0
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
    mov al, 3                           ; (DATABASE's down: RESET, or EXPORT when hidden)
    add al, [dbs_hid]
    add al, [dbs_hid]
    mov [esi + 11], al
    mov word [D0], 5
    call CALC
    mov esi, [A0]
    mov al, 3                           ; (EXPORT's up: RESET, or DATABASE)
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
dbs_c4: mov byte [dbs_go], 4
    jmp SETEXIT
dbs_c5: mov byte [dbs_go], 5
    jmp SETEXIT
dbs_c6: mov byte [dbs_go], 6
    jmp SETEXIT

dbs_ext:                                ; the game's load + save dialogs' `cmp D1, '.HIL'` (ZF): '.EDT' listed too
    mov eax, [D1]                       ; (eax: both callers reload it before any use)
    cmp eax, 2E4C4948h
    je .r
    cmp eax, EDT_
.r: ret

dbs_dsc:                                ; SelFilesDrawItemDescription's `mov A0, aHigh` (the last description): '.EDT'
    mov dword [A0], AHIGH               ; -> DB
    cmp dword [D1], EDT_
    jne .r
    mov dword [A0], DB_MK               ; (ED_ASM's 'DB')
.r: ret

DBS_ED
dbs_go: db 0
dbs_ed: db 0                            ; ed_db: 1 while the DATABASE editor runs (steps 3-5 read it)
dbs_hid: db 0
align 4
dbs_rc: dd 0
dbs_tb: dd 0
IMP_TB: dd IMP_T, REP_TXT, IMP_L, 0     ; (title, prompt, the continue label, merge)
MRG_TB: dd MRG_T, MRG_TXT, MRG_L, 1
DBS_MENU:                               ; 0 title, 1 EDIT CUSTOM TEAMS, 2 DATABASE, 3 RESET DATABASE, 4 ESCI, 5 EXPORT,
                                        ; 6 IMPORT, 7 MERGE (shown 1 2 3 5 6 7 4)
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
    b = c[ect:ect + 0x60]                               # the picker's set-up (EditCustomTeam +21..+91)
    assert (b[21:24], b[30:33], b[39:41], b[49:51], b[59:62], b[68:71], b[77:80], b[86:87]) == \
        (b'\x66\xc7\x05', b'\x66\xc7\x05', b'\xc7\x05', b'\xc7\x05', b'\x66\xc7\x05', b'\x66\xc7\x05', b'\x66\xc7\x05', b'\xe8') \
        and fx[ect + 41] == a0 and fx[ect + 51] == a1 and b[84:86] == b'\x01\x00', 'dbsc: EditCustomTeam picker set-up'
    pick = dict(NUMSEL=fx[ect + 24], SAVECT=fx[ect + 33], EDITCB=fx[ect + 55], D2=fx[ect + 62], D3=fx[ect + 71],
                D4=fx[ect + 80], CHOOSE_TD=(1, ect + 91 + struct.unpack_from('<i', c, ect + 87)[0]))
    lt = []                                             # LoadTeamFile: 15 x push [Dn/An]; mov ax, [teamsLoaded];
    for s_ in (s_ for s_, v in fx.items() if v == last and c[s_ - 1] == 0xA0):   # or ax, ax; jz; mov al, [last..]
        g = c[s_ - 12:s_ - 1]
        st = s_ - 12 - 90
        if g[:2] == b'\x66\xa1' and g[6:9] == b'\x66\x0b\xc0' and g[9] == 0x74 and \
                all(c[st + 6 * i:st + 6 * i + 2] == b'\xff\x35' for i in range(15)):
            lt.append(st)
    assert len(lt) == 1, ('dbsc: LoadTeamFile', [hex(x) for x in lt])
    cb = pick['EDITCB'][1]                              # EditTeamsCallback: mov eax,[A0]; mov [A5],eax; mov eax,[A0];
    assert c[cb] == 0xA1 and c[cb + 15] == 0xA3, 'dbsc: EditTeamsCallback'   # mov [editTeamsSelectedTeam], eax
    ets = fx[cb + 16]                                   # EditTeamsUndo: mov word [teamIsImported], 0; mov eax, [ets];
    u = [s_ - 10 for s_, v in fx.items() if v == ets and c[s_ - 1] == 0xA1 and c[s_ - 10:s_ - 7] == b'\x66\xc7\x05'
         and c[s_ - 3:s_ - 1] == b'\0\0']             # ... loop; call InitEditTeamsMenu; jmp DrawMenu
    assert len(u) == 1 and c[u[0] + 77:u[0] + 80] == b'\x79\xd7\xe8' and c[u[0] + 84] == 0xE9, ('dbsc: EditTeamsUndo', u)
    dm = (1, u[0] + 89 + struct.unpack_from('<i', c, u[0] + 85)[0])
    return call, dict(pick, ETS=ets, LOADTF=(1, lt[0]), UNDO=(1, u[0]), DRAWMENU=dm, SETEXIT=(1, se), CALC=(1, cl.pop()), A0=a0, A1=a1, A2=a2, A3=a3, D0=d0, TITLE=title, CCAP=ccap, DOCAM=docam, ABORT_T=abort,
                      LASTEXT=last, EDITCUST=(1, ect))


def io_sites(p, sym):
    """EXPORT / IMPORT (dbsc-export.md): SelectFileToSaveDialog (SaveContest's '.DIY' call), GetFilenameAndExtension
    (LoadOldCompetitionMenu's, between its g_skipNonCompetitionFiles -1 / 0), and the 4 places that refuse a .EDT:
    FindFiles' first-letter test, the two dialogs' `cmp D1, '.HIL'` (after '.TAC'), SelFilesDrawItemDescription's
    last description (aHigh)."""
    c = p.le.obj_bytes(1)
    fx = {s: (t, o) for so, s, _, t, o, *_ in p.le.fixups() if so == 1}
    sv = {m.end() + struct.unpack('<i', m.group(1))[0]
          for m in re.finditer(rb'\xc7\x05....YID\.\xc7\x05........\xc7\x05........\xe8(....)', c, re.S)}
    assert len(sv) == 1, ('dbsc: SelectFileToSaveDialog', sv)
    sv = sv.pop()
    gf = {m.end() + struct.unpack('<i', m.group(2))[0]
          for m in re.finditer(rb'\x66\xc7\x05(....)\xff\xff\xe8(....)(?=\x66\xc7\x05\1\x00\x00)', c, re.S)}
    gf = [x for x in gf if c[x:x + 10] == c[sv:sv + 10]]  # (both: mov eax, D0 / mov g_extension, eax)
    assert len(gf) == 1 and c[sv] == 0xA1 and fx[sv + 1] == sym['D0'], ('dbsc: GetFilenameAndExtension', gf)
    hil = [m.start() for m in re.finditer(rb'\x81\x3d....LIH\.\x75', c, re.S)      # ('.HIL' / '.TAC' in MASM order)
           if c[m.start() - 12:m.start() - 10] == b'\x81\x3d' and c[m.start() - 6:m.start() - 1] == b'CAT.\x74']
    assert len(hil) == 2 and gf[0] < hil[0] < sv < hil[1], ('dbsc: the dialogs\' .HIL tests', hil)
    d1 = fx[hil[0] + 2]
    assert fx[hil[1] + 2] == d1
    ds = [m for m in re.finditer(rb'\x81\x3d(....)CAT\.\x74\x0a\xc7\x05(....)(....)', c, re.S)]
    assert len(ds) == 1 and fx[ds[0].start() + 2] == d1 and fx[ds[0].start() + 14] == sym['A0'], 'dbsc: aHigh'
    dsc = ds[0].start() + 12
    lt = [m.start() for m in re.finditer(rb'\x80\x7e\x01D\x74.\x80\x7e\x01P\x74.\x80\x7e\x01S\x74.\x80\x7e\x01T\x74.'
                                         rb'\x80\x7e\x01H\x74.\x80\x7e\x01C\x74.\xeb.', c, re.S)]
    assert len(lt) == 1, ('dbsc: FindFiles letter test', lt)
    t = lt[0]
    assert all(t + 6 * i + 6 + c[t + 6 * i + 5] == t + 38 for i in range(6)), 'dbsc: FindFiles letters -> one target'
    jz = [k for k in range(t - 0x40, t) if c[k] == 0x74 and k + 2 + c[k + 1] == t      # cmp word [g_extension+2], '.*'
          and c[k - 9:k - 6] == b'\x66\x81\x3d' and c[k - 2:k] == b'*.']
    assert len(jz) == 1, ('dbsc: FindFiles *.* jump', jz)
    for o, n in ((t, 38), (jz[0], 2), (hil[0], 10), (hil[1], 10), (dsc, 10), (sv, 5), (gf[0], 5)):
        assert bytes(p.get(1, o, n)) == c[o:o + n], ('dbsc: dialog site already patched', hex(o))
    return dict(SELSAVE=(1, sv), GETFILE=(1, gf[0]), D1=d1, AHIGH=fx[dsc + 6], HIL=hil, DSC=dsc, LT=t, JZ=jz[0],
                NF=t + 38 + c[t + 37] if c[t + 37] < 0x80 else t + 38 + c[t + 37] - 256)


def io_apply(p, io, lab):
    """the 4 .EDT sites. FindFiles: a named extension (FindFiles compared all three letters already) is listed
    whatever its first letter (the game's extensions all pass the old test; '.EDT' now too); the '*.*' listing (LOAD OLD
    COMPETITION) keeps the D P S T H C test, so no .EXE / .EDT comes in there. In place: `jmp short L` for the named
    path, the '*.*' jz moved past it to `mov al, [esi+1]` + 5 x (cmp al, x / jz L) + nops, then the game's own last 8
    bytes UNTOUCHED: `cmp byte [esi+1], 'C' / jz L / jmp short not_found` at +30. (Row 74, 29/11: SWOS++ hooks that
    'C' test in memory - push / ret over its 6 bytes at +30, back to L or to +36's jmp; 9c73745 had moved the test and
    its jmp there: under SWOS++ the jmp's displacement became 0x68, LOAD OLD COMPETITION's listing jumped into the
    weeds and the save list never opened.)"""
    t = io['LT']
    L = t + 38
    c = p.le.obj_bytes(1)
    tail = bytes([0x80, 0x7E, 0x01, ord('C'), 0x74, 0x02, 0xEB])
    assert bytes(p.get(1, t + 30, 7)) == tail and c[t + 30:t + 37] == tail, 'dbsc: FindFiles C test not at +30'
    code = bytearray([0xEB, L - (t + 2), 0x8A, 0x46, 0x01])
    for ch in b'DPSTH':
        k = t + len(code)
        code += bytes([0x3C, ch, 0x74, L - (k + 4)])
    code += b'\x90' * (30 - len(code))
    assert len(code) == 30
    p.put(1, t, bytes(code))
    p.put(1, io['JZ'] + 1, bytes([t + 2 - (io['JZ'] + 2)]))
    for h in io['HIL']:                                 # cmp D1, '.HIL' (10 B) -> call dbs_ext; the jnz stays
        p.remove(1, h + 2)
        p.branch(1, h, 0xE8, 4, lab['dbs_ext'], n=10)
    d = io['DSC']                                       # mov A0, aHigh (10 B) -> call dbs_dsc
    p.remove(1, d + 2)
    p.remove(1, d + 6)
    p.branch(1, d, 0xE8, 4, lab['dbs_dsc'], n=10)


def _str(b):
    return 'db ' + ', '.join(str(x) for x in b + b'\0')


def require():
    """MC 24/11: DBSC=1 needs STARS=1 (the edit page's controls chain behind stars' st_mcc; no standalone dbs_mcc):
    a DBSC=1 STARS=0 build is refused here, before anything is patched (patch.py), and again at link time (patch)."""
    import stars
    assert not on() or stars.on(), 'dbsc: DBSC=1 requires STARS=1 (MC 24/11)'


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
    import devname
    ext['SELNAME'] = devname.SITES['SELNAME']          # (EXPORT / IMPORT: the dialogs' g_selectedFilename)
    for x in ('dbo_load_main', 'dbo_world', 'dbo_guard', 'dbo_fnv', 'dbo_save_rb', 'dbo_entchk'):
        ext[x] = dbedx.LABELS[x][:2]
    for x in ('swe_save_atomic', 'swe_frename', 'swe_fopen_r', 'swe_fread', 'swe_fclose'):     # (+ dbs_pids' PIDMAP.W5 read)
        ext[x] = swefile.LABELS[x][:2]
    obj = cobj.compile_c(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dbsc.c'),
                         ['-Oz', '-fno-zero-initialized-in-bss'], sections=True)
    syms, c_end, bss = cobj.link(p, obj, at, (4, 0), externs=ext, limit=lim, text_obj=4, roots=('dbs_load', 'dbs_reset', 'dbs_okdiff', 'dbs_posnext', 'dbs_save', 'dbs_export', 'dbs_import'))
    assert bss == 0, ('dbsc.c: no .bss', bss)
    gat = (c_end + 15) & ~15
    t = TEXTS[lang]
    btn = []
    order = [1, 2, 3, 5, 6, 7, 4]                      # (on screen; links: left, right, up, down; dbs_init fixes 2 down
    lbl = {1: 'TITLE', 2: 'DB_T', 3: 'RS_T', 5: 'EXB_T', 6: 'IMP_L', 7: 'MRG_L'}   # / 5 up when RESET is hidden)
    go = {1: 1, 2: 2, 3: 3, 5: 4, 6: 5, 7: 6}
    for e in (1, 2, 3, 4, 5, 6, 7):
        i = order.index(e)
        up = 0xFF if i == 0 else order[i - 1]
        down = 0xFF if i == len(order) - 1 else order[i + 1]
        if e == 4:
            btn += [f'    dw {EX}, {EY}, {EW}, 15', '    dw 2', f'    db 0FFh, 0FFh, {up}, {down}', '    dw 4, 0Ch',
                    '    dw 8, 0', '    dd EXIT_T', '    dw 13', '    dd dbs_c0', '    dw 0']
            continue
        btn += [f'    dw {BX}, {BY + BDY * i}, {BW}, 15', '    dw 2', f'    db 0FFh, 0FFh, {up}, {down}', '    dw 4, 0Eh',
                '    dw 8, 0', f'    dd {lbl[e]}', '    dw 13', f'    dd dbs_c{go[e]}', '    dw 0']
    pad = lambda s: s.center(33).encode() if isinstance(s, str) else s.decode().center(33).encode()
    data = [f'DB_T: {_str(t[0])}', f'RS_T: {_str(t[1])}', f'RS_BTN: {_str(t[2])}',
            f'DB_HDR: {_str(t[5])}', f'RS_TXT: db 2', f'    {_str(pad(t[3]))}', f'    {_str(pad(t[4]))}']
    import mainbtn
    ch = mainbtn.CHOOSE[0]                              # (no world in the build: no mainbtn, the game's picker as it is)
    src = nasmcave.sub(ASM, 'DBS_D0\n', D0_ASM if ch else '')
    pk = ch and 'DB_PICK' in swe.LABELS                 # (Davide's MiSTer 25/11: World 2026-27's list needs swe's world
    src = nasmcave.sub(src, 'DBS_PK1\n', '    mov byte [DB_PICK], 1\n' if pk else '')   # selector - namespace - as
    src = nasmcave.sub(src, 'DBS_PK0\n', '    call SWE_DBDONE\n' if pk else '')         # IMPORT: swe_car_pre)
    if pk:
        sym.update(DB_PICK=swe.LABELS['DB_PICK'][:2], SWE_DBDONE=swe.LABELS['swe_db_done'][:2])
    if ch:
        sym.update(HDR=ch['HDR'], MB_D0=ch['d0'], TTYPE=ch['TTYPE'], SETTING=mainbtn.SETTING[0], MAXW_=(0, ch['MAXW']),
                   WID_=(0, ch['WID']))
    import shirtedit
    import edteam
    import stars
    se_ = shirtedit.INFO                                # step 3: the edit page's controls, chained ahead of stars'
    assert stars.LABELS.get('st_mcc'), 'dbsc: DBSC=1 requires STARS=1 (MC 24/11): stars not linked'
    src = nasmcave.sub(src, 'DBS_ED\n', ED_ASM)
    if True:                                            # (the edit page's controls, always: DBSC needs STARS)
        so, se = se_.get('obj', 1), se_['se_ctl']       # (se_ctl's first call; golesc chains ahead at MCC_SITE)
        assert 'obj' in se_, 'dbsc: shirtedit.INFO exports se_ctl\'s object'
        prev = p.call_target(so, se)
        assert prev == stars.LABELS['st_mcc'] and prev[0] == so, ('dbsc: se_ctl first call / its object', prev, so)
        e_ = edteam.sites(p)
        data.append(f'RT_T: {_str(t[6])}')
        data.append(f'FLOOR_T: {_str(t[7])}')
        data += [f'FULL_T: {_str(t[8])}', f'SVF_T: {_str(t[9])}', f'SV_T: {_str(t[10])}', 'CH_TXT: db 1',
                 f'    {_str(pad(t[11]))}']
        import instcheck
        sym.update({k: v for k, v in instcheck.sites(p).items() if k in ('ERRTEXT', 'CONTMENU', 'SHOWMENU', 'A6R')})
        sym.update(PREV=prev, CURMENU=se_['CURMENU'], EPBD=e_['EPBD'], ETT=e_['ETT'], FIRE=se_['FIRE'],
                   SHORTFIRE=se_['SHORTFIRE'], SE_DW=(se_.get('obj', 1), se_['se_dwell']), RX_=(0, RX), RW_=(0, RW),
                   A5=(2, e_['A0'][1] + 20), DBS_POSNEXT=syms['dbs_posnext'][:2], DBS_SAVE=syms['dbs_save'][:2], DBS_CHG=syms['dbs_chg'][:2], DBO_RAW=swe.LABELS['DBO_RAW'],
                   DBS_OKDIFF=syms['dbs_okdiff'][:2], ES_ON=stars.LABELS['es_on'], ROL0=(0, stars.ROL0),
                   ES_HOLD=stars.LABELS['es_hold'])
    it = IO_TEXTS[lang]
    data += [f'EXB_T: {_str(it[0])}', f'IMP_L: {_str(it[1])}', f'MRG_L: {_str(it[2])}', f'EXP_T: {_str(it[3])}',
             f'IMP_T: {_str(it[4])}', f'MRG_T: {_str(it[5])}', 'REP_TXT: db 1', f'    {_str(pad(it[6]))}', 'MRG_TXT: db 1',
             f'    {_str(pad(it[7]))}', f'BADF_T: {_str(it[8])}', f'RSV_T: {_str(it[9])}', f'NOSPP_T: {_str(it[10])}']
    _io_guard()
    sym['SPPMMI'] = e_['SPPMMI']
    io = io_sites(p, sym)
    sym.update(SELSAVE=io['SELSAVE'], GETFILE=io['GETFILE'], D1=io['D1'], AHIGH=io['AHIGH'], EDT_=(0, EDT),
               DBS_EXPORT=syms['dbs_export'][:2], DBS_IMPORT=syms['dbs_import'][:2])
    src = nasmcave.sub(src, 'DBS_BUTTONS\n', '\n'.join(btn) + '\n')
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
               DBO_SRC=swe.LABELS['DBO_SRC'], DBS_LOAD=syms['dbs_load'][:2], DBS_RESET=syms['dbs_reset'][:2])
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
    if True:
        if p.rel_target(so, se + 1):
            p.remove(so, se + 1)
        p.branch(so, se, 0xE8, 4, lab['dbs_mcc'])
    io_apply(p, io, lab)
    if 'es_rsel' in stars.LABELS:                       # row 116: the ROLE stops' on-select = dbs_pos
        ro = stars.LABELS['es_rsel']
        p.put(ro[0], ro[1], bytes(4))
        p.add_ptr(ro[0], ro[1], 4, lab['dbs_pos'])
    if ch:                                              # (mainbtn's 7-byte call site: call mb_d0 + 2 nops)
        cs = ch['cs']
        assert p.get(1, cs, 1) == b'\xe8' and p.call_target(1, cs) == ch['d0'], 'dbsc: mb_d0 call site'
        if p.rel_target(1, cs + 1):
            p.remove(1, cs + 1)
        p.branch(1, cs, 0xE8, 4, lab['dbs_d0'], n=7)
    LABELS.clear()
    LABELS.update(syms, **{k: (4, v) for k, v in lab.items()})
    print(f'exe: DB editor screen (4.3, DBSC=1) steps 1-5 + EXPORT / IMPORT / MERGE: obj4+{at:#x}..{end:#x} (C {c_end - at} B, glue {len(code)} B, '
          f'{lim - end} B left in DBSC); EditCustomTeamMenu obj1+{call:#x} -> dbs_menu'
          + (f'; ChooseTeamsDialog obj1+{ch["cs"]:#x} -> dbs_d0 (then mb_d0)' if ch else '; no world: the game\'s picker'))
    return end
