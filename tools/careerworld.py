"""Historic career worlds (career packs M2): the world switch in the same exe.

A WORLD is a set of career packs (countries) with the same pack.json `world` number. A career started with a club of
a world country runs in that world: its season-end country list, its European places and cups, its first-season
European clubs. The world byte lives in the save: someLeaguesTable[1845], with the balance byte [1846] = -world
(cseg_9487A traps unless the table sums to 0; globals 1818..1846 belong to no club, 1847..1849 = 'S3' mark; InitCareer
clears the table, so a normal career has 0 = the 1996-97 world). Written to leaguesTableCopy too: InitializeNewSeason
copies that table back over someLeaguesTable (cseg_8CC4E).

European cups of a world are knockout cups that fit the in-save copies (euroCupCopy 79 B = at most 16 clubs,
cupWinnersCupCopy / uefaCupCopy 92 B = at most 32): the season end writes the qualifiers into their team lists, so
nothing has to move. Hooks (all found by content):
  InitCareer   start: remember the club's country; the 3 LoadSomeEuroCup calls: a world loads data\\worldNN.tmd (its
               first-season European clubs) once; after the careerContests copy: the world's 3 cup structs.
  cseg_91428   (season end) seasonEndList and the 16 / 32 / 32 / 80 checks per world.
  cseg_936C0   the 3 static place tables per world.
"""
import os
import re
import struct

TEAM_SIZE = 684
COPY = {'cc': 79, 'cwc': 92, 'uefa': 92}           # in-save struct copies
SMALL = {'cc': 16, 'cwc': 32, 'uefa': 32}           # what fits the in-save copies and the 80 records
MAX = {'cc': 32, 'cwc': 32, 'uefa': 64}             # big worlds (euro 128): a type-1 cup holds 64 clubs at most
TOTAL_MAX = 128
BIGCOPY = {'cc': 92, 'cwc': 92, 'uefa': 160}        # CWC layout: 22 + rounds + 2 B per club (W1 block)
BIGROOM = {'cc': 120, 'cwc': 120, 'uefa': 160}      # room of each cup buffer (160 apart); a league-phase cup (120 B)
                                                    # keeps bytes 92..119 after the W1 records (old saves unchanged)
WORLD_BYTE = 1845                                    # someLeaguesTable index (+1 = balance byte)
REC = 52                                             # world record: 8 dwords, 5 words, year byte, pad, 2 dwords
# Big world (more than 80 European clubs or a cup above SMALL): the 128 records, the 3 cups and the 3 working place
# lists move to a zero-filled tail of obj2 (BSS[0] = its first offset, set by patch.py; obj2's virtual size grows by
# BSS_SIZE). The .CAR's 80-record area (fixed part) holds a 'W1' block instead: the 3 cups + per record its (file,
# ordinal) word and the bytes the game changes (VAROFF); load rebuilds all records from the TEAM files. (Not after the
# C7 trailer: a world career caches ~92 teams, so the 68400-B room is nearly full.) Normal careers never take these
# paths.
BSS = [None]
SITES = {}                                           # sites(p) of the last careerworld.patch
# World 2025-26 (phase 0): a country may hold more than 93 clubs (Italy A + B + C = 100): teamFileBuffer (64014 B,
# LoadFile reads the whole file there before checking 64000 -> FatalError) moves to the obj2 tail, 176128 B (257 clubs:
# Italy 2026-27 = A + B + C + D = 256, the most one file can hold: team word = file | ordinal << 8).
B_TFB, TFB_SIZE = 0x31000, 0x2B000
# The game's team cache g_selectedTeams holds 100 teams (68400 B) and the pseudo registers D0..A6 follow it: a 101st
# team overwrites them (A0 = a player name -> LoadFile on garbage -> exit to DOS; world 2026-27: an English
# 2nd-division club's 64-club cup + a 36-club league phase). A big world's cache moves to B_SEL (SEL_CAP teams, every
# fixup into the old one retargeted, big_sel_buffer); the .CAR keeps its layout (fixed part + N records + trailer), so
# SaveCareerFile writes it from B_STAGE (fixed part copied before the records) and LoadCareerFile reads it there
# (trailer.LOADCOPY -> w_loadcopy spreads it). Old saves (N <= 100) load unchanged.
SEL_CAP = 160                    # the cache's memory (160 records): tcache's memory cap; the save budget TC_CAP (159,
                                 # 155 with 'FP') is computed by trailer.py from the blocks (tcache.py: the rule; every
                                 # save seen caches <= 124)
B_SEL, SEL_ROOM = 0x5C000, SEL_CAP * TEAM_SIZE + 0x4000 + 0x280  # (+ the trailer's blocks after the records: the main
                                                               # one + the engine block 'EN': ~14.6 KB in 4.0.1: 0x4000;
                                                               # 4.1 S2b: + 0x280, the two gaps around B_STAGE - B_UQ and
                                                               # everything after it stay put; CONVENTIONS 21)
# 4.3 (43-globals, MC 21/11): the STAGE (a file I/O buffer only, no save stores an address into it) sits above the END of the whole
# obj2 tail (B_STAGE: patch.py asserts every other tail consumer ends below it), so SEL_ROOM can grow (the extension range's BX / UX
# items, EXT_BASE) without moving anything else in the tail. The old stage room (0x7AE40..) is dead space. Same move as 5.0 piece 4.
B_STAGE = 0x1E0000
STAGE_SIZE = 95153 + SEL_ROOM
SEL_ROOM_BASE = SEL_ROOM
EXT_ROOM = [0]


def set_ext_room(n):
    """4.3 option C: grow SEL_ROOM (and the stage with it) by the extension items' 'EN' bytes (bigtables.ext_room(): BX + UX with their headers), so
    TC_CAP / TC_FLOOR are exactly what they are without them (MC 21/11 ruling 3: EN growth is paid by SEL_ROOM, never by the cache). Called
    first thing in patch_exe, before any user of SEL_ROOM; n = 0 restores today's values (byte-identical builds)."""
    global SEL_ROOM, STAGE_SIZE
    EXT_ROOM[0] = n
    SEL_ROOM = SEL_ROOM_BASE + n
    STAGE_SIZE = 95153 + SEL_ROOM
    assert B_SEL + SEL_ROOM <= B_UQ, (hex(B_SEL + SEL_ROOM), hex(B_UQ))
# UEFA qualifying rounds (uefaq.py, league-phase worlds only: BSS_SIZE grows then): the C code's .bss, then the
# season end's copies of the clubs' records (55 associations x (top 9 + cup winner) + 3)
B_UQ, UQ_BSS, UQ_RECS = 0xB1000, 0x7000, 563
# 3.3.3 (main): a big world's new career uses the big cache too; its saves carry BIGC (the last dword of the
# 80-record area, after the W1 block); a save without BIGC loads into the game's cache, or into the big one when
# it caches more than UPGRADE_N teams or belongs to a league-phase world (this branch's saves before the merge)
UPGRADE_N = 90
BIGC = 0x43474942                                    # 'BIGC'
BIGC_AT = 80 * TEAM_SIZE - 4                         # in the fixed part's 80-record area (tmdFileBuffer)
BSS_SIZE = B_UQ                                      # (big worlds; + the qualifying rounds' area in league-phase ones)
B_TMD, B_CUPS, B_LISTS = 0, 128 * TEAM_SIZE, 128 * TEAM_SIZE + 3 * 160      # cups 160 B apart, lists 64 / 64 / 96
# The game's team cache g_selectedTeams holds 100 teams (68400 B) and the pseudo registers D0..A6 follow it: a 101st
# team overwrites them (A3 / D0 garbage -> LoadTeamFile builds data/team.254 -> exit to DOS; world 1984-85: an English
# club in the FA Cup (64 clubs, 42 of them cup-only) and the UEFA Cup (64) caches ~124 teams at the season end; also
# FRG, NOR, GRE). Big-world careers use a cache of SEL_CAP teams at B_SEL (3.3.3, from world-2025-26 4cb687b): the .CAR
# keeps its layout (fixed part + N records + trailer), so SaveCareerFile writes it from B_STAGE (fixed part copied
# before the records) and LoadCareerFile reads it there (trailer.LOADCOPY -> w_loadcopy spreads it). A new career in a
# big world takes the big cache and its saves carry BIGC (the last dword of the 80-record area, after the W1 block); a
# save without BIGC (3.0 .. 3.3.2) loads into the game's cache as before, or into the big one when it caches more than
# UPGRADE_N teams (then saved with BIGC). After a load only selTeamsPtr points into the cache (scan of the game's memory,
# W84E_TEAM254.CAR), and w_pcf sets it.
# (world-2025-26 keeps its own offsets above: B_TFB, B_SEL 0x5C000, B_STAGE 0x7B000, B_UQ.)
# SaveSelectedTeams / RestoreSelectedTeams park the career's team cache while a contest is simulated (season end):
# the game keeps only its first 32 records (21888 B in DOS memory at dosMemOfs60c00h), the simulated contest reuses
# the cache, so records 32+ come back as the simulated clubs (a 64-club national cup lost its second half -> the
# season end's VerifyTeamLoaded on a finalist -> exit to DOS; world 1984-85, 2026-10-10). A big world parks all its
# records (count word + SEL_CAP x 684 B) at B_SAVE.
B_SAVE, SAVE_SIZE = 0x16000, 2 + SEL_CAP * TEAM_SIZE
assert B_LISTS + 224 <= B_SAVE and B_SAVE + SAVE_SIZE <= B_TFB and B_TFB + TFB_SIZE <= B_SEL
assert B_SEL + SEL_ROOM <= B_UQ                         # (the cache + its trailer room end below the qualifying rounds' area)
VAROFF = [4, 22, 25] + [76 + 38 * k + x for k in range(16) for x in (1, 27, 33, 34, 35, 36)]
WMARK = 0x3157                                       # 'W1'
WBLOCK = 2 + sum(BIGCOPY.values()) + TOTAL_MAX * (2 + len(VAROFF)) + 2 * 28   # in the fixed part's 80-record area
assert WBLOCK <= BIGC_AT
LABELS = {}


def big(w):
    import bigtables
    if bigtables.world_maxg(w['n']) > 2000:
        return True                                 # global numbers 2000+ (bigtables: saved in the 80-record area)
    if any(w['cups'][k][0] == LP_ROUNDS for k in ('cc', 'cwc', 'uefa')):
        return True                                 # league-phase cups: 120-B structs in the obj2 tail
    tot = sum(len(w['cups'][k][1]) for k in ('cc', 'cwc', 'uefa'))
    return tot > 80 or any(len(w['cups'][k][1]) > SMALL[k] for k in SMALL)
NEW_NATS = {'it': ['RDT', 'URS', 'RFT'], 'en': ['GDR', 'URS', 'FRG'],   # 3.1: player nationalities after the game's
            'fr': ['RDA', 'URS', 'RFA'], 'de': ['DDR', 'URS', 'BRD']}   # 153: East Germany 153, USSR 154, West Germany
LANG = ['it']                                        # 155; 3-letter names per exe language (set by mkseason.patch)
WORLD_NATS = ('MNE KOS AND GIB KAZ KGZ BLZ HAI CUW ARU DOM CUB PUR GRN GLP MTQ GUF ATG SKN LCA MSR CAY CPV GNB EQG '
              'MTN NER RWA COM CTA SSD ERI SOM NAM LBY DJI STP REU MYT LBN PLE BHR HKG THA IDN CAM AFG NEP MAO MGL MDV '
              'TLS GUM NCL TAH VAN SAM TGA').split()   # 4.0.1: the World 2026-27 nations without a 1996-97 code, 156..
                                                 # (FIFA codes; the same in every exe, as the game's own 153)
MENU_NATS = [153, 154, 155, 37]                      # added to the career menu's nationalities (Davide: the coach can be
                                                     # East/West German, Soviet, Yugoslav; YUG existed, not offered)
NAT_GONE = set()                                     # 4.0.3: the game's codes of no nation today (4.0.6: none - YUG is
                                                     # SRB in today's worlds, NAT_TODAY)
NAT_TODAY = {37: 'SRB', 6: 'CZE', 47: 'MKD', 86: 'COD', 101: 'SWZ'}   # 4.0.6 (Davide 05/11): a 1996-97 code whose nation
                                                     # changed name, shown as today's FIFA code in the worlds from
                                                     # 2019 on (WNMOD); the historic ones keep the exe's own letters
NAT_TEAM_TODAY = {'YUGOSLAVIA': 'SERBIA', 'MACEDONIA': 'NORTH MACEDONIA', 'SWAZILAND': 'ESWATINI',   # 4.0.6: the
                  'CZECH REPUBLIC': 'CZECHIA'}       # same worlds' national teams (the game's TEAM.080..085, renamed
                                                     # copies in the world's namespace: mkseason.nat_today_files)
# W-modes M3 (Davide 04/11, via Regia): a career's coach nationality when the list changes after the team choice (era
# list <-> today's, swe.c swe_nat_fix): kept if in the new list, else its era counterpart, ENG last. The one table: era
# code -> (its successor today, or None: no code of its own; the states after it). era -> today: the successor;
# today -> era: the era code of any state after it. English codes (the game's numbers: nat_codes()).
NAT_ERA = {'GDR': ('GER', ['GER']), 'FRG': ('GER', ['GER']),
           'URS': ('RUS', ['RUS', 'UKR', 'BLS', 'EST', 'LAT', 'LIT', 'MOL', 'ARM', 'AZB', 'GEO', 'KAZ', 'KGZ', 'TAD',
                           'UZB', 'TRK']),
           'YUG': ('YUG', ['YUG', 'CRO', 'SLO', 'BOS', 'MAC', 'MNE', 'KOS']),   # (4.0.6 NAT_TODAY: YUG 37 = SRB in
           'TCH': ('TCH', ['TCH', 'SVK'])}                               # today's list, one code in both)
NAT_ENG = 8


def nat_codes(exe):
    """{English code: the game's nationality number} from an English exe's table + NEW_NATS + WORLD_NATS."""
    from le import LE
    d2 = LE(open(exe, 'rb').read()).obj_bytes(2)
    a = d2.index(b'ALBAUTBELBULCROCYPTCH')
    t = d2[a:d2.index(b'\0', a)].decode('latin-1')
    codes = [t[i:i + 3] for i in range(0, len(t), 3)] + NEW_NATS['en'] + list(WORLD_NATS)
    return {c: i for i, c in enumerate(codes)}


def nat_maps(code, era, today):
    """(to today's list, to the era list): [(from, to)] for the codes of one list missing from the other."""
    to27, toera = [], []
    for e, (succ, states) in NAT_ERA.items():
        if code[e] not in today and succ and code[succ] in today:
            to27.append((code[e], code[succ]))
        for st in states:
            if code[st] not in era and code[e] in era and code[st] not in [f for f, _ in toera]:
                toera.append((code[st], code[e]))
    return to27, toera



def nat_order27(game63, ncodes):
    """CAREER 2026-27's coach nationalities: the game's 63 (its order), then every other game code of a nation today,
    then the World 2026-27 codes 156.. (WORLD_NATS), OTHER (FF) last; no GDR / URS / FRG (153..155). At most 255."""
    order = [c for c in game63 if c not in NAT_GONE]
    order += [c for c in range(153) if c not in order and c not in NAT_GONE]
    order += list(range(156, ncodes))
    assert ncodes == 156 + len(WORLD_NATS) and len(order) + 1 <= 255 and len(set(order)) == len(order)
    return bytes(order) + b'\xff'


WCONT = 99                                           # pseudo-continent of the running world (view, foreign browser)

ASM = '''
w_entry:                                ; replaces `mov ax, [D0]; mov [D7], ax` at the start of InitCareer
    mov ax, [D0R]
    mov [D7R], ax
    mov [WSEL], al                      ; the chosen club's country (team number low byte)
    jmp [w_switch_dd]                   ; (its world's team cache, before InitCareer loads any team)

w_rec:                                  ; ebx = this career's world record, ZF = 1 for the 1996-97 world
    movzx ebx, byte [SLT + WORLD_BYTE]
    test ebx, ebx
    jz .r
    imul ebx, ebx, REC
    add ebx, WTAB - REC
.r:
    ret

w_big:                                  ; ZF = 0 in a big world (records, cups and place lists moved)
    push ebx
    call w_rec
    jz .r
    cmp byte [ebx + 48], 0
.r:
    pop ebx
    ret

align 4
w_switch_dd: dd w_switch_ret            ; (patch_tails: w_switch in a build with a big world)
w_switch_ret:
    ret

w_dcopy:                                ; ecx dwords esi -> edi
    mov eax, [esi]
    mov [edi], eax
    add esi, 4
    add edi, 4
    dec ecx
    jnz w_dcopy
    ret

w_load1:                                ; replaces the first `call LoadSomeEuroCup` (euroCup) in InitCareer
    push esi
    push eax
%ifdef NS
    movzx eax, byte [WSEL]              ; several worlds: the club's country in the namespace the selector showed
    movzx esi, byte [WCUR]
    shl esi, 5
    bt [WNSB + esi], eax
    jnc .none
    mov al, [WCUR]
    jmp .world
%else
    mov al, [WSEL]
    mov esi, WMAP                       ; country, world pairs + FF
.l:
    cmp byte [esi], 0xff
    je .none
    cmp [esi], al
    je .found
    add esi, 2
    jmp .l
%endif
.none:
    mov byte [SLT + WORLD_BYTE], 0
    mov byte [SLTCOPY + WORLD_BYTE], 0
%ifdef NS
    xor eax, eax                        ; a 1996-97 career: the base namespace
    call w_ns_set
%endif
    pop eax
    pop esi
    jmp LOADEURO
.found:
    mov al, [esi + 1]
.world:
    mov [SLT + WORLD_BYTE], al          ; also in leaguesTableCopy: InitializeNewSeason (cseg_8CC4E) copies it back
    mov [SLTCOPY + WORLD_BYTE], al      ; over someLeaguesTable, like the 'S3' mark (trailer.set_mark)
    neg al
    mov [SLT + WORLD_BYTE + 1], al      ; the tables must keep summing to 0
    mov [SLTCOPY + WORLD_BYTE + 1], al
    push ebx
    call w_rec
    mov eax, [ebx + 12]
    mov [A1R], eax                      ; data\\worldNN.tmd
    pop ebx
    pop eax
    pop esi
    jmp KNOWN                           ; LoadSomeEuroCup body: load [A1] at tmdFileBuffer + careerFileBuffer * 684

w_load23:                               ; replaces the 2nd and 3rd `call LoadSomeEuroCup`: nothing more in a world
    cmp byte [SLT + WORLD_BYTE], 0
    jne .r
    jmp LOADEURO
.r:
    ret

w_cups:                                 ; replaces `mov word [teamsLoaded], 0` after the careerContests copy
    mov word [TEAMSLOADED], 0
    pushad
    call w_rec
    jz .r
    cmp byte [ebx + 48], 0
    jne .big
    mov esi, [ebx]
    mov edi, CCCOPY
    mov ecx, 79
    call w_copy
    mov esi, [ebx + 4]
    mov edi, CWCCOPY
    mov ecx, 92
    call w_copy
    mov esi, [ebx + 8]
    mov edi, UEFACOPY
    mov ecx, 92
    call w_copy
    jmp .y
.big:                                   ; big world: the cups live in the obj2 tail (the copies stay unused)
    mov esi, [ebx]
    mov edi, WCC
    mov ecx, 120                        ; (BIGROOM: a league-phase cup is 120 B)
    call w_copy
    mov esi, [ebx + 4]
    mov edi, WCWC
    mov ecx, 120
    call w_copy
    mov esi, [ebx + 8]
    mov edi, WUEFA
    mov ecx, 160
    call w_copy
.y:
    mov al, [ebx + 42]                  ; the world's first season (InitCareer: -1, then InitializeNewSeason: +1)
    mov [SEASONPLAYING], al
    call w_natcups
.r:
    popad
    ret

w_list:                                 ; replaces `mov dword [A6], seasonEndList` in cseg_91428
    call w_kits
%ifdef DIAG
    mov dword [DG_TICKS], 0             ; diagnostic build: the timer watchdog dumps if the season end hangs
    mov byte [DG_ARMED], 1
%endif
    push ebx
    call w_rec
    jz .o
    mov ebx, [ebx + 16]
    mov [A6R], ebx
    pop ebx
    ret
.o:
    mov dword [A6R], SEASONLIST
    pop ebx
    ret

w_kits:                                 ; 4.0.5 (kitfix.py): the career club's home + away kits from DATA\\KITFIX.DAT
    pushad                              ; when they are still a pair an earlier release shipped (its record: file,
    mov edx, KF_FN                      ; ordinal, name, old kits, new kits); a kit edited with SELECT KITS is never one
    mov eax, 3D00h
    int 21h
    jc .x
    mov ebx, eax
.r: mov edx, KF_REC
    mov ecx, 39
    mov ah, 3Fh
    int 21h
    jc .c
    cmp eax, 39
    jne .c
    movzx eax, word [CFB + 0DB80h]      ; (careerTeam: file, ordinal; name +5; kits +1Ah) 4.3 row 116 (MC 587 / 588):
    mov ecx, [KF_HP]                    ; the record's file + ordinal (the shipped layout) = the club's HOME word
    jecxz .h                            ; (s7_home_word through ripool's S7_HPTR, set by kits.patch: a crossed club's
    cmp dword [ecx], 0                  ; word moved, its home word did not); no name compare - a renamed club keeps
    je .h                               ; its refresh, the old-kits compare below is the guard
    push edx
    push ebx
    push eax
    call [ecx]
    pop edx
    pop ebx
    pop edx
.h: cmp ax, [KF_REC]
    jne .r
    mov esi, KF_REC + 19
    mov edi, CFB + 0DB80h + 1Ah
    mov ecx, 10
    repe cmpsb
    jne .r
    mov esi, KF_REC + 29
    mov edi, CFB + 0DB80h + 1Ah
    mov ecx, 10
    rep movsb
.c: mov ah, 3Eh
    int 21h
.x: popad
    ret
KF_HP: dd 0                             ; (-> ripool's S7_HPTR, kits.patch; 0: no S7)
KF_FN: db 'data\\kitfix.dat', 0
KF_REC: times 39 db 0

%macro W_TAB 3                          ; replaces `mov dword [A0], <static place table>` in cseg_936C0
%1:
    push ebx
    call w_rec
    jz .o
    mov ebx, [ebx + %2]
    mov [A0R], ebx
    pop ebx
    ret
.o:
    mov dword [A0R], %3
    pop ebx
    ret
%endmacro
W_TAB w_cctab, 20, CCTAB
W_TAB w_cwctab, 24, CWCTAB
W_TAB w_uefatab, 28, UEFATAB

w_uefa0:                                ; replaces `mov eax, [UEFATAB]` (first group pointer) in cseg_936C0
    push ebx
    call w_rec
    jz .o
    mov eax, [ebx + 28]
    mov eax, [eax]
    pop ebx
    ret
.o:
    mov eax, [UEFATAB]
    pop ebx
    ret

%macro W_CHK 4                          ; replaces `cmp word [%3], %4` (season-end checks); flags survive pop / ret
%1:
    push ebx
    call w_rec
    jz .o
    mov bx, [ebx + %2]
    cmp [%3], bx
    pop ebx
    ret
.o:
    cmp word [%3], %4
    pop ebx
    ret
%endmacro
W_CHK w_chk_tot, 32, CFB, 80
W_CHK w_chk_tot0, 40, CFB, 80
W_CHK w_chk_cc, 34, CNT_CC, 16
W_CHK w_chk_cwc, 36, CNT_CWC, 32
W_CHK w_chk_uefa, 38, CNT_UEFA, 32

w_copy:                                 ; ecx bytes esi -> edi (no string instructions: ES may differ from DS)
    mov al, [esi]
    mov [edi], al
    inc esi
    inc edi
    dec ecx
    jnz w_copy
    ret

%macro W_YEAR 2                         ; replaces `cmp word [D0], %2` (year 1900 + seasonPlaying below it gets +100)
%1:
    push ebx
    call w_rec
    jz .o
    push eax
    movzx eax, byte [ebx + 42]
    add eax, 1900 + %2 - 1996           ; a world wraps at its own first year
    cmp [D0R], ax
    pop eax
    pop ebx
    ret
.o:
    cmp word [D0R], %2
    pop ebx
    ret
%endmacro
W_YEAR w_year96, 1996
W_YEAR w_year95, 1995

w_noaway:                               ; ZF = 1 in a career of a world from 2021-22 on (UEFA abolished away goals in
    push ebx                            ; 2021-22, and every 2026-27 two-legged round's rule has none: the data's
    call w_gt                           ; two_legs_2627.json); 1984-85 / 1996-97 keep them (real then)
    jne .away
    call w_rec
    jz .away
    cmp byte [ebx + 42], 121            ; (the world's first year - 1900)
    jb .away
    xor ebx, ebx                        ; (ZF = 1)
    pop ebx
    ret
.away:
    or esp, esp                         ; (ZF = 0)
    pop ebx
    ret

w_away1:                                ; replaces UpdateTime's `cmp word [playing2ndGame], 1` before `jz
    call w_noaway                       ; @@2nd_game_ended` (90': level on the night, the away goals decide)
    jz .x
.p2g:
    cmp word [P2G], 1
    ret
.x:
    push esi                            ; (4.0.2: a continental cup whose rule keeps away goals - CONCACAF, CAF:
    xor esi, esi                        ; conti's ct_away, the loaded contest; not after extra time, w_away2)
    call w_ct_away
    pop esi
    jz .p2g
.no:
    or esp, esp                         ; (no away goals: not taken -> extra time / penalties as the round says)
    ret

w_away2:                                ; replaces `mov ax, [playing2ndGame]; or ax, ax` before `jz @@check_penalties`
    call w_noaway                       ; (after extra time)
    jz .no
    mov ax, [P2G]
    or ax, ax
    ret
.no:
    xor ax, ax                          ; (no away goals: taken -> penalties)
    ret

w_away3:                                ; replaces cseg_2AE97's `cmp word [esi+5Dh], 1` (a simulated two-legged tie
    call w_noaway                       ; level on aggregate after 90': the contest's away-goals flag)
    jz .x
    cmp word [esi + 5Dh], 1
    ret
.x:
    call w_ct_away                      ; (4.0.2: a continental cup's away goals, esi = its DIY: ZF = 1 -> taken)
    jz .r
.no:
    or esp, esp                         ; (no away goals: jnz taken -> extra time / penalties)
.r:
    ret

w_away4:                                ; replaces its `mov ax, [esi+5Dh]; or ax, ax` (after extra time)
    call w_noaway
    jz .no
    mov ax, [esi + 5Dh]
    or ax, ax
    ret
.no:
    xor ax, ax                          ; (no away goals: jz taken)
    ret

w_pfx:                                  ; replaces cseg_95C18's `mov word [D0], 1` (a contest not in the game's
    push esi                            ; European list gets '<country> ' before its name): a contest of a country
    push eax                            ; with no name (a world's continental cups) gets none either - it showed
    mov esi, [A5R]                      ; ' UEFA CHAMPIONS LEAGUE' / ' COPPA UEFA' (the prefix: the country entry's
    movzx eax, byte [esi + 2]           ; second string)
    mov esi, CTAB0
    mov esi, [esi + eax * 4]
    inc esi
.s:
    mov al, [esi]
    inc esi
    test al, al
    jnz .s
    cmp byte [esi], 0
    pop eax
    pop esi
    je .none
    mov word [D0R], 1
    ret
.none:
    add esp, 4                          ; (straight back to cseg_95C18's caller with ZF = 1: no prefix)
    xor ax, ax
    ret

w_mrec:                                 ; replaces `add word [D1], 1996; add word [D2], 97` in FillManagementRecordInfo
    push ebx                            ; (REGISTRO GESTIONE: D1 = D2 = the shown season's number from the career's
    call w_rec                          ; start): in a world its first season is the world's first year, not 1996
    jz .o
    push eax
    push ecx
    push edx
    movzx eax, byte [ebx + 42]
    add eax, 1900
    add [D0R + 4], ax                   ; D1 = the first year + n
    movzx eax, word [D0R + 4]
    inc eax
    xor edx, edx
    mov ecx, 100
    div ecx
    mov [D0R + 8], dx                   ; D2 = the next year's last two digits
    pop edx
    pop ecx
    pop eax
    pop ebx
    ret
.o:
    add word [D0R + 4], 1996
    add word [D0R + 8], 97
    pop ebx
    ret

%macro W_SWAP 3                         ; replaces `call %2`: in a world, competitionsTable[254] = [.., -1, 99] and
%1:                                     ; [99] = the world's continent (its countries, its cups = the in-save copies)
    push ebx
    call w_rec
    jz .o
    push dword [COMP254]
    push dword [COMP99]
    mov dword [COMP254], WVIEW
%if %3                                  ; (4.0.1, the foreign purchase: the world's continents, or a one-continent
    push dword [ebx + 44]               ; world's countries, at once - without the violet 99 entry first)
    pop dword [COMP254]
%endif
    mov ebx, [ebx + 44]
    mov [COMP99], ebx
    call %2
    pop dword [COMP99]
    pop dword [COMP254]
    pop ebx
    ret
.o:
    pop ebx
    jmp %2
%endmacro
W_SWAP w_view, w_choose, 1                 ; (4.0.2, Davide: VIEW WORLD as well - no one-entry CLASSIC CAREERS menu)
w_choose:                               ; 4.0.6 P3: the picker, then ctview's cw_after (a confederation's cup button:
    cmp dword [WV_ON], 0                ; its rounds menu - chooseTeamsResult cleared, ViewWorldMenu goes out); the
    je .c                               ; lists with the cup buttons only while it runs (cw_on / cw_off: the other
    call [WV_ON]                        ; pickers - a new career's club, the foreign market - keep the plain ones)
.c: call CHOOSECOMP
    cmp dword [WV_ON], 0
    je .r
    call [WV_OFF]
    call [WV_AFTER]
.r: ret
align 4
WV_ON: dd 0                             ; (ctview.patch)
WV_OFF: dd 0
WV_AFTER: dd 0
W_SWAP w_buy, CHOOSETEAMS, 1

w_vcup:                                 ; 4.0.6 (Davide): ViewWorldMenu's call cseg_3AA17 - a cup's own view. Its
    push word [DF4F4]                   ; loaders (cseg_3ABB2 / 3ADAE) set dseg_DF4F4 - CheckTransfers' 'transfers
    push word [E0052]                   ; closed' flag, cleared by the next match only: TRASFERIMENTI disabled,
    call VCUP                           ; skipped by the menu's links - and dseg_E0052: both put back as they were
    pop word [E0052]
    pop word [DF4F4]
    ret

w_nat:                                  ; replaces `mov ax, [D0]; mov [lastNationalityCall], ax`: no national team
    mov ax, [D0R]                       ; job in a world (-1 = none) unless the world has its national teams (3.1)
    push ebx
    call w_rec
    jz .s
    call w_nc
    jnz .s
    mov ax, -1
.s:
    pop ebx
    mov [LASTNAT], ax
    ret

w_tmap:                                 ; eax = team file number (80..85) -> the world's own national file
    cmp eax, 80
    jb .r
    cmp eax, 85
    ja .r
    push ebx
    movzx ebx, byte [W_FNAT]            ; (step 2.5: outside a career, the friendly / DIY nationals' world, swe.c;
    call w_gt                           ; a career: its world byte - stale outside a career)
    jne .f
    movzx ebx, byte [SLT + WORLD_BYTE]
.f:
    movzx ebx, byte [WNAT + ebx]
    test ebx, ebx
    jz .p
    lea eax, [eax + ebx - 80]
.p:
    pop ebx
.r:
    ret

w_tfile:                                ; replaces `and dword [D0], 0FFh` before LoadTeamFile builds data\team.nnn
    and dword [D0R], 0FFh
    push eax
    mov eax, [D0R]
    call w_tmap
    mov [D0R], eax
    mov [WTPHYS], al                    ; the physical file now in teamFileBuffer
%ifdef NS
    call w_ns_stem
%endif
%ifdef GUESTS
    call w_guest
%endif
    pop eax
    ret

%ifdef GUESTS
w_guest:                                ; eax = the physical team file: a guest file (guests.py, the continental cups'
    pushad                              ; clubs outside the world) -> someLeaguesTable at its clubs' global numbers
    push es                             ; cleared (they alias 1996-97 files the world never loads: SetLeagueNumbers
    push ds                             ; adds nothing to their records)
    pop es
    cld
    mov esi, GUESTT
.l:
    cmp byte [esi], 0
    je .r
    cmp [esi], al
    je .z
    add esi, 5
    jmp .l
.z:
    movzx edi, word [esi + 1]
    movzx ecx, word [esi + 3]
    add edi, SLT
    xor eax, eax
    rep stosb
.r:
    pop es
    popad
    ret
%endif

w_ntw:                                  ; ebx = this career's world nationalTeams record (WNATT), 0 = the game's
    xor ebx, ebx
    cmp word [GAMETYPE], 4
    jne .r
    movzx ebx, byte [SLT + WORLD_BYTE]
    imul ebx, ebx, 12
    add ebx, WNATT
    cmp dword [ebx], 0
    jne .r
    xor ebx, ebx
.r:
    ret

w_ntptr:                                ; replaces `mov dword [A0], offset nationalTeams`
    pushfd
    push ebx
    call w_ntw
    test ebx, ebx
    jz .g
    mov ebx, [ebx]
    jmp .o
.g:
    mov ebx, NTGAME
.o:
    mov [A0R], ebx
    pop ebx
    popfd
    ret

w_ntnum:                                ; replaces `mov ax, [numNationalTeams]`
    pushfd
    push ebx
    call w_ntw
    mov ax, [NTGAME - 4]
    test ebx, ebx
    jz .o
    mov ax, [ebx + 6]
.o:
    pop ebx
    popfd
    ret

w_ntlim:                                ; replaces `mul word [nat_teams_rand_limit1]` (the job-offer pool)
    push ebx
    call w_ntw
    test ebx, ebx
    jz .g
    mov bx, [ebx + 4]
    jmp .m
.g:
    mov bx, [NTGAME - 6]
.m:
    mul bx
    pop ebx
    ret

w_nttot:                                ; replaces `mul word [dseg_168A85]` (all national teams)
    push ebx
    call w_ntw
    test ebx, ebx
    jz .g
    mov bx, [ebx + 8]
    jmp .m
.g:
    mov bx, [NTGAME - 2]
.m:
    mul bx
    pop ebx
    ret

; ---- world national competitions (3.1): WNCT[world] -> dw holder; db cycles, points; dd WC struct, EC struct,
; WC hosts, EC hosts, cycle records (db wc teams, ec teams, direct count, 0; WCQ 8 x (count, places, 6 words);
; ECQ 8 x 14 B; direct qualifier words)
w_nc:                                   ; ebx = this career's world national record, ZF = 1: none (the game's)
    xor ebx, ebx
    cmp word [GAMETYPE], 4
    jne .z
    movzx ebx, byte [SLT + WORLD_BYTE]
    mov ebx, [WNCT + ebx * 4]
.z:
    test ebx, ebx
    ret

w_cyc:                                  ; ebx = national record -> esi = the cycle record of this season
    push ecx
    movzx esi, word [CSD]
    shr esi, 2
    movzx ecx, byte [ebx + 2]
    dec ecx
    cmp esi, ecx
    jbe .o
    mov esi, ecx
.o:
    mov esi, [ebx + 20 + esi * 4]
    pop ecx
    ret

%macro W_HOST 3                         ; replaces `mov dword [A0], offset (World Cup / EC hosts per cycle)`
%1:
    pushfd
    push ebx
    call w_nc
    jz .g
    mov ebx, [ebx + %2]
    jmp .s
.g:
    mov ebx, %3
.s:
    mov [A0R], ebx
    pop ebx
    popfd
    ret
%endmacro
W_HOST w_hostwc, 12, HOSTWC
W_HOST w_hostec, 16, HOSTEC

w_fill:                                 ; esi = 8 group records, edi = the 8 group structs; WSKIP1/2 = teams left out
    mov dword [WPLAYER], -1             ; (holder, host); -> eax = the player's group or -1
    xor ebx, ebx
.g:
    mov ebp, [edi + ebx * 4]
    movzx eax, byte [ebp + 7]
    lea eax, [ebp + eax + 7]            ; team list
    push edi
    mov edi, eax
    mov al, [WPTS]
    mov [ebp + 11], al                  ; points for a win
    mov al, [esi + 1]
    mov [ebp + 14], al                  ; places ("top N qualify")
    movzx ecx, byte [esi]
    xor edx, edx
    push esi
    add esi, 2
.t:
    jecxz .e
    mov ax, [esi]
    add esi, 2
    dec ecx
    cmp ax, [WSKIP1]
    je .t
    cmp ax, [WSKIP2]
    je .t
    mov [edi + edx * 2], ax
    cmp ax, [SELTEAM]
    jne .n
    mov [WPLAYER], ebx
.n:
    inc edx
    jmp .t
.e:
    pop esi
    mov [ebp + 13], dl                  ; teams in the group
    pop edi
    add esi, 14
    inc ebx
    cmp ebx, 8
    jb .g
    mov eax, [WPLAYER]
    ret

w_ecqdraw:                              ; replaces `call cseg_33A1A` of the EC qualifying draw (cseg_65CA2)
    call w_nc
    jnz .w
    jmp DRAW33
.w:
    pushad
    mov al, [ebx + 3]
    mov [WPTS], al
    call w_cyc
    add esi, 4 + 8 * 14
    mov edi, ECQTAB
    mov ax, [D6CD4]                     ; the host plays no qualifier
    mov [WSKIP1], ax
    mov [WSKIP2], ax
    call w_fill
    cmp eax, -1
    je .n
    mov ebx, [edi + eax * 4]
    mov [D6CBC], ebx                    ; the player's group (the game: only when he is not the host)
    shl eax, 2
    mov [E0931], ax
.n:
    popad
    add esp, 4                          ; back to cseg_65CA2's caller (the rest of the draw is skipped)
    ret

w_wcqdraw:                              ; replaces `call cseg_33A1A` of the WC qualifying draw (cseg_6604A)
    call w_nc
    jnz .w
    jmp DRAW33
.w:
    pushad
    mov al, [ebx + 3]
    mov [WPTS], al
    call w_cyc
    add esi, 4
    mov edi, WCQTAB
    mov ax, [D6CD0]                     ; holder and host play no qualifier
    mov [WSKIP1], ax
    mov ax, [D6CD2]
    mov [WSKIP2], ax
    call w_fill
    cmp eax, -1
    je .n
    mov ebx, [edi + eax * 4]
    mov [D6CBC], ebx
    shl eax, 2
    mov [E0933], ax
.n:
    popad
    add esp, 4
    jmp WCQCONT                         ; the other continents' qualifiers as the game draws them

w_groups:                               ; esi = 8 group records, edi = the 8 structs, GROUPPROC: take places -> [A5]
    xor ecx, ecx
.g:
    movzx eax, byte [esi + 1]
    test eax, eax
    jz .s
    mov ebp, [edi + ecx * 4]
    cmp byte [ebp + 13], 0
    je .s
    mov [D7R], eax
    mov [A4R], ebp
    pushad
    call [GROUPPROC]
    popad
.s:
    add esi, 14
    inc ecx
    cmp ecx, 8
    jb .g
    ret

w_ecfill:                               ; replaces `call cseg_94E85` (season end: the EC finalists)
    call w_nc
    jnz .w
    jmp ECFILL
.w:
    test byte [FLAGS], 1
    jz .r
    pushad
    push ebx                            ; the world's EC struct first (a career saved by 3.0 has the 1996 one)
    mov esi, [ebx + 8]
    mov edi, ECCOPY
    mov ecx, 78
    call w_copy
    pop ebx
    call w_cyc
    add esi, 4 + 8 * 14
    mov ebp, ECCOPY
    movzx eax, byte [ebp + 7]
    lea edi, [ebp + eax + 7]
    mov ax, [D6CD4]
    mov [edi], ax                       ; (no string instructions: ES may differ from DS)
    add edi, 2
    mov [A5R], edi
    mov edi, ECQTAB
    mov dword [GROUPPROC], ECGROUP
    call w_groups
    popad
.r:
    ret

w_wcfill:                               ; replaces `call cseg_95298` (season end: WC holder, the WC finalists)
    call w_nc
    jnz .w
    jmp WCFILL
.w:
    test byte [FLAGS], 80h
    jz .a
    mov ax, [DF52F]                     ; the World Cup just played: its winner is the holder
    mov [D6CD0], ax
.a:
    test byte [FLAGS], 40h
    jz .r
    pushad
    push ebx                            ; the world's World Cup struct first (3.0 saves: the 1996 one), and in the
    mov esi, [ebx + 4]                  ; first cycle the world's holder (3.0 saves: Brazil, the game's)
    mov edi, WCCOPY
    mov ecx, 112
    call w_copy
    pop ebx
    cmp word [CSD], 4
    jae .c
    mov ax, [ebx]
    mov [D6CD0], ax
.c:
    call w_cyc
    mov ebp, WCCOPY
    movzx eax, byte [ebp + 7]
    lea edi, [ebp + eax + 7]
    mov [WLIST], edi
    mov ax, [D6CD0]
    mov [edi], ax
    add edi, 2
    mov ax, [D6CD2]
    cmp ax, 0FFFFh
    je .h
    cmp ax, [D6CD0]
    je .h
    mov [edi], ax
    add edi, 2
.h:
    mov [A5R], edi
    push esi
    add esi, 4
    mov edi, WCQTAB
    mov dword [GROUPPROC], WCGROUP
    call w_groups
    pop esi
    mov edi, [A5R]
    movzx ecx, byte [esi + 2]           ; direct qualifiers, in order, until the World Cup is full
    movzx edx, byte [esi]
    add esi, 4 + 2 * 8 * 14
.d:
    jecxz .x
    mov eax, edi
    sub eax, [WLIST]
    shr eax, 1
    cmp eax, edx
    jae .x
    mov ax, [esi]
    add esi, 2
    dec ecx
    mov ebx, [WLIST]                    ; already in (the holder, the host)?
.s:
    cmp ebx, edi
    jae .n
    cmp ax, [ebx]
    je .d
    add ebx, 2
    jmp .s
.n:
    mov [edi], ax
    add edi, 2
    jmp .d
.x:
    mov [A5R], edi
    popad
.r:
    ret

w_natcups:                              ; career start (from w_cups): the world's World Cup / EC structs and
    call w_nc                           ; World Cup holder (w_holder runs before the world is known)
    jz .r
    mov ax, [ebx]
    mov [D6CD0], ax
    mov esi, [ebx + 4]
    mov edi, WCCOPY
    mov ecx, 112
    call w_copy
    mov esi, [ebx + 8]
    mov edi, ECCOPY
    mov ecx, 78
    call w_copy
.r:
    ret

align 4
WPLAYER: dd 0
WLIST: dd 0
GROUPPROC: dd 0
WSKIP1: dw 0
WSKIP2: dw 0
WPTS: db 0
align 4
ECQTAB: dd EQ1, EQ2, EQ3, EQ4, EQ5, EQ6, EQ7, EQ8
WCQTAB: dd WQ1, WQ2, WQ3, WQ4, WQ5, WQ6, WQ7, WQ8

nat_init:                               ; 4.0.3: replaces `mov dword [A0], nationalityOrdinalsArray` in CareerMenuInit
    pushad                              ; (D0 = plNationality): CAREER 2026-27 (mainbtn's mb_flag) gets today's nations,
    mov esi, NATORD                     ; CAREER the era list (+ GDR / URS / FRG / YUG); ChangeNationality wraps at the
    mov ecx, N_ERA                      ; list's length; a coach nationality not in the list becomes ENG (the search
    xor edx, edx                        ; has no end check); 4.0.6: the names as the list's (nat_names)
    mov eax, [NATFLAG]
    test eax, eax
    jz .set
    cmp byte [eax], 1                   ; (W-modes: 1 = World 2026-27's career, 2 = Europe 1984-85's)
    jne .set
    mov esi, NATORD27
    mov ecx, N_27
    inc edx
.set:
    mov eax, edx
    call nat_names
    mov [NATPTR], esi
    mov [NATWRAP_INC], cl
    dec cl
    mov [NATWRAP_DEC], cl
    inc cl
    mov edi, esi
    mov al, [PLNAT]
    repne scasb
    je .ok
    mov byte [PLNAT], 8                 ; ENG (the game's default)
    mov byte [D0R], 8
.ok:
    mov [A0R], esi
    popad
    ret

nat_names:                              ; 4.0.6: al = 1 today's letters (NAT_TODAY), 0 the exe's own, for NATSW's codes
    pushad                              ; in NATSHORT (the one 3-letter table: squads, market, coach list)
    mov esi, NATSW
.l: movzx ebx, byte [esi]
    cmp bl, 0FFh
    je .x
    lea edi, [ebx + ebx * 2 + NATSHORT]
    lea edx, [esi + 1]
    test al, al
    jz .c
    add edx, 3
.c: mov cx, [edx]
    mov [edi], cx
    mov cl, [edx + 2]
    mov [edi + 2], cl
    add esi, 7
    jmp .l
.x: popad
    ret

w_tcache:                               ; replaces `mov al, [lastLoadedExtNumber]` (cache test): a cached 80..85 is
    mov al, [LASTEXT]                   ; a hit only if it is the file this career wants (1996-97 or world)
    push edx
    movzx edx, byte [D0R]
    cmp edx, 80
    jb .o
    cmp edx, 85
    ja .o
    xchg eax, edx
    call w_tmap
    cmp al, [WTPHYS]
    mov eax, edx
    je .o
    mov al, 0FEh                        ; no team file has this number: reload
.o:
    pop edx
    ret
WTPHYS: db 0
W_FNAT: db 0                            ; (swe.c FNAT: 0, or the 1984-85 world for its nationals)
W_SEAW: db 0                            ; (S6a: s6sea.c s6_sea_pre - the world whose lists the SEASON picker showed, 0)

w_gt:                                   ; S6a (4.3, MC 15/11): the world rules' gate (W_GT, every module's `call W_GT`
    cmp word [GAMETYPE], 4              ; where it had `cmp word [GAMETYPE], 4` - s6a-audit.md's W sites): ZF = 1 in a
    je .r                               ; career or a world SEASON (gameType 3 with a world byte), else ZF = 0 - a
    cmp word [GAMETYPE], 3              ; 1996-97 / STAG. STORICHE season (byte 0: 42-seaw) as before. Registers and
    jne .r                              ; the other flags' meaning: the sites test ZF only (je / jne / setne)
    cmp byte [SLT + WORLD_BYTE], 0
    jne .y
    or esp, esp                         ; (ZF = 0: esp is never 0)
    ret
.y: cmp eax, eax
.r: ret

w_holders:                              ; replaces `call cseg_92BBF`: in a world the holders get a place of their own
    push ebx                            ; (appended to the list + record), the game replaces a random qualifier
    call w_rec
    pop ebx
    jnz .w
    jmp HOLDERS
.w:
    pushad
    mov esi, HOLDTAB                    ; per cup: holder, list start pointer, counter, saved holder record
    call w_rec
    mov eax, [ebx]                      ; a world whose Champions Cup is a league phase (2025-26 rules): the
    cmp byte [eax + 1], 2               ; Europa League winner plays the Champions League, the Conference League
    jne .c                              ; winner the Europa League
    mov esi, HOLDTAB_LP
.c:
    mov ebx, [esi]
    cmp ebx, -1
    je .r
    mov ax, [ebx]
    cmp ax, 0FFFFh
    je .n
    mov edx, esi                        ; 4.0.2 (uefaq O_HKEEP): a holder already in a higher league phase's list
    sub edx, HOLDTAB_LP                 ; (the UECL winner who won the league) is not appended again; the league-phase
    jb short .nk                              ; table's rows only (the classic table lies before it)
    shr edx, 4
    cmp edx, 2
    ja short .nk
    cmp byte [w_hkeep + edx], 0
    jne short .n
.nk:
    mov edi, [esi + 4]
    mov edi, [edi]
    mov edx, [esi + 8]
    movzx ecx, word [edx]
    mov [edi + ecx * 2], ax
    inc word [edx]
    mov eax, [esi + 12]
    mov [A0R], eax
    push esi
    call ADDREC                         ; cseg_94193: record [A0] -> tmdFileBuffer[careerFileBuffer++]
    pop esi
.n:
    add esi, 16
    jmp .c
.r:
    xor ecx, ecx                        ; the real holders back (w_pick_cc: a champion holding the CWC / UEFA Cup)
.h:
    mov ax, [WH_SAVE + ecx * 2]
    cmp ax, 0FFFFh
    je .hn
    mov esi, ecx
    shl esi, 4
    mov esi, [HOLDTAB + esi]
    mov [esi], ax
    mov word [WH_SAVE + ecx * 2], 0FFFFh
.hn:
    inc ecx
    cmp ecx, 3
    jb .h
    popad
    ret

w_q_fill:                               ; patched to `jmp uq_fill` by uefaq.py
    ret
    times 4 nop
w_ct_fill:                              ; patched to `jmp ct_fill` by conti.py (the other confederations' cups)
    ret
    times 4 nop
w_ct_away:                              ; patched to `jmp ct_away` by conti.py: ZF = 1 when the contest (esi = its DIY,
    or esp, esp                         ; 0: the loaded one) keeps away goals after 90' in a world without them
    ret                                 ; (4.0.2: CONCACAF / CAF); else ZF = 0
    times 3 nop
w_chk_tot0q:                            ; the record count before the holders: in a league-phase world the
    call w_q_fill                       ; qualifying rounds' clubs go into the lists first (uefaq)
    call w_ct_fill                      ; (conti: the other confederations' editions, world-wide)
    cmp byte [w_hkeep + 2], 0           ; 4.0.2: the UECL holder already in the Champions League list is no record
    jz w_chk_tot0                       ; to append later: the game's total (holders - 3) is one more than the table's
    dec word [CFB]
    call w_chk_tot0
    pushfd
    inc word [CFB]
    popfd
    ret
w_chk_totq:                             ; the last record count check, then (uefaq) the record of the career
    call w_chk_tot                      ; club's qualifying-tie opponent
    pushfd
    call w_q_post
    popfd
    ret
w_q_post:                               ; patched to `jmp uq_post` by uefaq.py
    ret
    times 4 nop

w_isholder:                             ; ZF = 1 when word [D0] is one of the three holders or already in a list
    push eax                            ; (a club skipped by one cup must not be taken twice by the next)
    push esi
    push ecx
    mov ax, [D0R]
    cmp ax, [HOLD_CC]
    je .y
    cmp ax, [HOLD_CWC]
    je .y
    cmp ax, [HOLD_UEFA]
    je .y
    mov esi, HOLDTAB
.l:
    cmp dword [esi], -1
    je .n
    mov ecx, [esi + 8]
    movzx ecx, word [ecx]
    push esi
    mov esi, [esi + 4]
    mov esi, [esi]
.e:
    test ecx, ecx
    jz .x
    cmp ax, [esi]
    je .f
    add esi, 2
    dec ecx
    jmp .e
.f:
    pop esi
    jmp .y
.x:
    pop esi
    add esi, 16
    jmp .l
.n:
    or esi, esi                         ; ZF = 0 (esi -> HOLDTAB end, not 0)
.y:
    pop ecx
    pop esi
    pop eax
    ret

w_pick_cc:                              ; replaces `call cseg_93BCE` in cseg_939C9 (Champions Cup = the champion): in
    push ebx                            ; a world a holder plays its own cup as holder, so the place goes to the next
    call w_rec                          ; club of the table (cseg_93BCE would clear the holder: one place short)
    pop ebx
    jnz .w
    jmp CLEARHOLD
.w:
    push eax
    mov ax, [D0R]
    cmp ax, [HOLD_CC]                   ; the Champions Cup holder plays as holder: next club of the table
    je .skip
    cmp ax, [HOLD_CWC]                  ; a champion that holds the CWC / UEFA Cup plays the Champions Cup (rule of
    je .c1                              ; the time); its holder place goes to the first club of the table not
    cmp ax, [HOLD_UEFA]                 ; qualified yet
    je .c2
    pop eax
    call w_isholder
    jne .r
    push eax
.skip:
    add dword [A5R], 684
    mov eax, [A5R]
    mov ax, [eax]
    mov [D0R], ax
    pop eax
    jmp .w
.c1:
    pushad
    mov ecx, 1
    jmp .champ
.c2:
    pushad
    mov ecx, 2
.champ:
    mov esi, ecx
    shl esi, 4
    add esi, HOLDTAB
    mov ebx, [A5R]                      ; the champion's record stays the pick
    mov bp, ax
.next:
    add ebx, 684
    mov ax, [ebx]
    mov [D0R], ax
    call w_isholder
    je .next
    mov edi, [esi]                      ; the holder word: the replacement for this season's list
    cmp word [WH_SAVE + ecx * 2], 0FFFFh
    jne .keep
    mov dx, [edi]
    mov [WH_SAVE + ecx * 2], dx         ; w_holders restores the real holder afterwards
.keep:
    mov [edi], ax
    mov edi, [esi + 12]                 ; holder record buffer <- the replacement's record
    mov esi, ebx
    mov ecx, 684
    cld
    rep movsb
    mov [D0R], bp
    popad
    pop eax
.r:
    ret

%macro W_PICK 2                         ; replaces `call cseg_93BCE` in the CWC / UEFA loops: a holder is skipped
%1:                                     ; (back to the loop: the next club of the table)
    push ebx
    call w_rec
    pop ebx
    jnz .w
    jmp CLEARHOLD
.w:
    call w_isholder
    jne .r
    add esp, 4
    jmp %2
.r:
    ret
%endmacro
W_PICK w_pick_cwc, LOOP_CWC
W_PICK w_pick_uefa, LOOP_UEFA

align 4
%ifdef DIAG
DG_TICKS: dd 0
DG_ARMED: db 0, 0, 0, 0
%endif
WH_SAVE: dw 0FFFFh, 0FFFFh, 0FFFFh, 0
w_hkeep: db 0, 0, 0, 0                  ; (uefaq uq_fill: per holder row, 1 = already in a higher league phase's list)
HOLDTAB:
    dd HOLD_CC, LIST_CC, CNT_CC, BUF_CC
    dd HOLD_CWC, LIST_CWC, CNT_CWC, BUF_CWC
    dd HOLD_UEFA, LIST_UEFA, CNT_UEFA, BUF_UEFA
    dd -1
HOLDTAB_LP:
    dd HOLD_CC, LIST_CC, CNT_CC, BUF_CC
    dd HOLD_CWC, LIST_CC, CNT_CC, BUF_CWC
    dd HOLD_UEFA, LIST_CWC, CNT_CWC, BUF_UEFA
    dd -1
WVIEW:
    dd VIEWFIRST, -1
    db WCONT, 0xff
WSEL: db 0

%ifdef NS
; ---- several worlds: a country namespace per world (numbers 101..251 reused). The rows of world w (NSWT[w]) hold
; for every namespace number (NSLIST) its countriesTable and competitionsTable entries (obj-tagged offsets) and its
; teamsCountryNumbers word; WCUR = the world whose rows are in the tables (the base world at start); WNSB = per world a
; 256-bit set of its team files, named data/<WSTEM>.nnn while that world is current.
w_ns_set:                               ; al = world (0 = the base world): its namespace into the 3 tables
    pushad
    movzx eax, al
    test eax, eax
    jnz .w
    mov al, NSBASE
.w:
    push eax
    movzx eax, byte [WNMOD + eax]       ; (4.0.6: the nations' names as this world's - every call, also after a
    call nat_names                      ; career menu's list)
    pop eax
    cmp al, [WCUR]
    je .r
    mov [WCUR], al
    mov word [TEAMSLOADED], 0           ; teamFileBuffer may hold the other world's file of the same number
    mov byte [WTPHYS], 0FFh             ; (4.0.6: also a national 80..85 - TMW5.080 is not TEAM.080: w_tcache reloads)
    mov edx, [NSXP]                     ; xtra.py's XTRA_NAMEP (0: no XTRA hook in this build; bound by ns_xtra)
    test edx, edx
    jz .nx
    mov ebx, [NSXDEF]                   ; its own 'data\\xtra.000' for a world named 'team'
    cmp dword [WSTEM + eax * 4], 'team'
    je .xs
    mov cl, [WSTEM + eax * 4 + 3]       ; 'tmwN' -> 'data\\xtwN.000'
    mov [XNAMEW + 8], cl
    mov ebx, XNAMEW
.xs:
    mov [edx], ebx
.nx:
    mov esi, [NSWT + eax * 4]
    test esi, esi
    jnz .t
    mov esi, [NSWT + NSBASE * 4]        ; (a world not in this exe)
.t:
    mov edi, NSLIST
    mov ecx, NSN
.l:
    movzx ebx, byte [edi]
    mov eax, [esi]
    call w_ns_ptr
    mov [CTAB + ebx * 4], eax
    mov eax, [esi + 4]
    call w_ns_ptr
    mov [COMPT + ebx * 4], eax
    mov ax, [esi + 8]
    mov [TCNT + ebx * 2], ax
    add esi, 10
    inc edi
    dec ecx
    jnz .l
.r:
    popad
    ret

w_ns_ptr:                               ; eax = tagged offset -> pointer (bit 31: obj2, bit 30: obj1, 0 = none)
    btr eax, 31
    jc .o2
    btr eax, 30
    jnc .r
    mov edx, OBJ1Z
    add eax, edx
.r:
    ret
.o2:
    mov edx, OBJ2Z
    add eax, edx
    ret

w_ns_stem:                              ; eax = physical team file: data/team.nnn, or the current world's stem
    push esi
    push edx
    movzx esi, byte [WCUR]
    mov edx, 'team'
    shl esi, 5
    bt [WNSB + esi], eax
    jnc .w
    shr esi, 3
    mov edx, [WSTEM + esi]
.w:
    mov [TEAMNAME + 5], edx
    pop edx
    pop esi
    ret

w_ns_menu:                              ; replaces `and word [D7], 0FFh` at the top of SelectTeamsFinalMenu's list loop:
    and word [D7R], 0FFh                ; in the CLASSIC CAREERS selector the namespace of the world entry on the path
    pushad                              ; (countries stack or the list itself), else the base one
    cmp dword [COMP254], CAREER_WORLD
    jne .r
    xor ecx, ecx
    mov esi, CSTACK
    mov edi, [CSPTR]
.s:
    cmp esi, edi
    jae .d
    movzx eax, byte [esi]
    call .isw
    inc esi
    jmp .s
.d:
    movzx eax, byte [D7R]               ; (the list shown last: it is the deepest - STORICO > EUROPA 1984-85 under
    call .isw                           ; the default World 2026-27's list is 1984-85's namespace, not 2026-27's)
    mov eax, ecx
    call w_ns_set                       ; (W-modes M2: swe.py retargets this call to obj4 swe_sel_ns, which chains it)
.r:
    popad
    ret
.isw:
    cmp eax, WMENU_N                    ; (W-modes M2: WMENU + 0, the 1996-97 game's entry under the friendly / DIY
    jb .n                               ; pickers' STORICO, is the base namespace: 0, the last world on the path wins)
    cmp eax, WMENU_N + NSMAXW
    ja .n
    lea ecx, [eax - WMENU_N]
.n:
    ret

w_ns_ld:                                ; LoadCareerFile, before the trailer: the save's world namespace (the
    pushad                              ; team files ProcessCareerFile loads are that world's)
    mov al, [SLT + WORLD_BYTE]
    call w_ns_set
    popad
    jmp [NSNEXT]
align 4
NSNEXT: dd 0
NSXP: dd 0
NSXDEF: dd 0
XNAMEW: db 'data\\xtw0.000', 0
WCUR: db NSBASE
%endif
'''


NS = {}                                              # mkseason (several worlds): {'info': namespaces, 'menu_site'}


def _ns_sites(p, s):
    """Namespace symbols: data/team.nnn (obj2), the countries stack of SelectTeamsFinalMenu and its list loop's
    `and word [D7], 0FFh` (after `mov [countryStackPtr], offset countriesStack`)."""
    import mkseason
    d1, d2 = p.le.obj_bytes(1), p.le.obj_bytes(2)
    k = d2.find(b'data/team.nnn\0')
    assert k > 0 and d2.find(b'data/team.nnn\0', k + 1) < 0
    _, _, csp = mkseason._level_site(p)
    pk = lambda x: re.escape(struct.pack('<I', x))
    m = _one(rb'\xc7\x05' + pk(csp[1]) + rb'(.{4})\x66\x81\x25' + pk(s['regs']['D7R']) + rb'\xff\x00', d1,
             'SelectTeamsFinalMenu list loop')
    NS['menu_site'] = m.start() + 10
    return {'TEAMNAME': (2, k), 'CSTACK': p.target(1, m.start() + 6), 'CSPTR': csp}


def ns_xtra(p, namep):
    """xtra.py's XTRA_NAMEP (obj1 offset of the dd holding the XTRA file name's address, None without the hook):
    w_ns_set points it at data\\xtwN.nnn for a world named tmwN, back to its default for the base world."""
    if not NS.get('info') or namep is None:
        return
    p.add_ptr(1, LABELS['NSXP'], 1, namep)
    p.add_ptr(1, LABELS['NSXDEF'], *p.target(1, namep))
    print(f'exe: country namespaces: XTRA file names through obj1+{namep:#x}')


def ns_load(p, call):
    """LoadCareerFile's call of the trailer loader (arg97.LOAD_CALL, already wrapped by arg97): w_ns_ld first."""
    if not NS.get('info'):
        return
    tgt = call + 5 + struct.unpack('<i', bytes(p.get(1, call + 1, 4)))[0]
    p.add_ptr(1, LABELS['NSNEXT'], 1, tgt)
    p.put(1, call + 1, struct.pack('<i', LABELS['w_ns_ld'] - (call + 5)))
    print(f'exe: country namespaces: career load obj1+{call:#x} -> w_ns_ld -> obj1+{tgt:#x}')


def _one(pat, d, what):
    ms = list(re.finditer(pat, d, re.S))
    assert len(ms) == 1, (what, len(ms))
    return ms[0]


def sites(p):
    """Every hook site and the addresses the hooks use (obj, offset)."""
    import countries
    import sacups
    orig = p.le.obj_bytes(1)
    d1 = bytes(p.get(1, 0, len(orig)))
    r = sacups.regs(orig)
    D7, A0 = r['D7'], r['A0']
    D0, A1, A6 = D7 - 28, A0 + 4, A0 + 24
    pk = lambda x: re.escape(struct.pack('<I', x))
    s = {}
    # InitCareer
    m = _one(rb'\x66\xa1' + pk(D0) + rb'\x66\xa3' + pk(D7) + rb'\x66\xc7\x05.{4}\x52\x02', d1, 'InitCareer')
    s['entry'] = m.start()
    m = _one(rb'\xc7\x05' + pk(A0) + rb'.{4}\x66\xc7\x05' + pk(D0) + rb'\xcf\x07', d1[m.start():m.start() + 0x40], 'SLT')
    s['slt'] = p.target(1, s['entry'] + m.start() + 6)
    # cseg_8CC0A: mov [D0], 1999; mov [A0], someLeaguesTable; mov [A1], leaguesTableCopy
    slt_raw = d1[s['entry'] + m.start() + 6:s['entry'] + m.start() + 10]
    ms = list(re.finditer(rb'\xc7\x05' + pk(A0) + re.escape(slt_raw) + rb'\xc7\x05' + pk(A1), d1))
    tg = {p.target(1, x.end()) for x in ms}                  # cseg_8CC0A and cseg_8CC4E: the same table
    assert len(ms) == 2 and len(tg) == 1, (len(ms), tg)
    s['sltcopy'] = tg.pop()
    m = _one(rb'\x66\xc7\x05(.{4})\x00\x00' + (rb'\xc7\x05' + pk(A0) + rb'.{4}\xe8(.{4})') * 3, d1, 'LoadSomeEuroCup x3')
    s['cfb'] = struct.unpack('<I', m.group(1))[0]
    s['load'] = [m.start() + 9 + 15 * k + 10 for k in range(3)]
    s['loadeuro'] = s['load'][0] + 5 + struct.unpack('<i', m.group(2))[0]
    s['euro'] = [p.target(1, m.start() + 9 + 15 * k + 6) for k in range(3)]
    le = s['loadeuro']                                       # @@known_contest = target of its first jz short
    assert d1[le] == 0xc7 and d1[le + 10] == 0x81 and d1[le + 20] == 0x74, d1[le:le + 24].hex()
    s['known'] = le + 22 + d1[le + 21]
    m = _one(rb'\x66\xc7\x05(.{4})\x00\x00\x66\xc7\x05.{4}\x05\x00\x66\xc7\x05.{4}\x02\x00\x66\xc7\x05.{4}\x08\x00'
             rb'\x66\xc7\x05.{4}\x05\x00', d1, 'teamsLoaded')
    s['cups'], s['teamsloaded'] = m.start(), struct.unpack('<I', m.group(1))[0]
    # careerContests copies: [src, dst, size] from the table InitCareer reads (mov [A2], table right after the loads)
    tobj, tab = p.target(1, s['load'][2] + 5 + 6)
    td = p.le.obj_bytes(tobj)
    copies = {}
    k = tab
    while struct.unpack_from('<i', p.get(tobj, k, 4))[0] != -1:
        src, dst = p.target(tobj, k), p.target(tobj, k + 4)
        copies[src] = (dst, struct.unpack_from('<H', p.get(tobj, k + 8, 2))[0])
        k += 10
    s['copies'] = [copies[e] for e in s['euro']]
    for (dst, n), key in zip(s['copies'], ('cc', 'cwc', 'uefa')):
        assert n == COPY[key], (key, n)
    # cseg_91428: the seasonEndList reference (countries.tables) and the checks after the country loop
    _, _, _, ref = countries.tables(p)
    s['list'] = ref - 6
    assert d1[s['list']:s['list'] + 2] == b'\xc7\x05' and d1[s['list'] + 2:s['list'] + 6] == struct.pack('<I', A6)
    s['seasonlist'] = p.target(1, ref)
    tail = d1[s['list']:s['list'] + 0x120]
    cfb = pk(s['cfb'])
    m = _one(rb'\x66\x83\x3d' + cfb + rb'\x50\x75.\xe8.{4}\x66\xc7\x05.{4}\x00\x00\xe8.{4}'
             rb'\x66\x83\x3d(.{4})\x10\x75.\x66\x83\x3d(.{4})\x20\x75.\x66\x83\x3d(.{4})\x20\x75.'
             rb'\x66\x83\x3d' + cfb + rb'\x50\x75', tail, 'checks')
    b = s['list'] + m.start()
    s['chk'] = [(b, 'w_chk_tot0q'), (b + 29, 'w_chk_cc'), (b + 39, 'w_chk_cwc'), (b + 49, 'w_chk_uefa'),
                (b + 59, 'w_chk_totq')]
    s['cnt'] = [struct.unpack('<I', m.group(k))[0] for k in (1, 2, 3)]
    # cseg_936C0: the static place tables are 0x42 / 0x91 / 0xE0 after the original seasonEndList (obj2)
    o2 = countries.tables(p)[2]
    s['tabs'] = []
    for delta, name, op in ((0x42, 'w_cctab', b'\xc7\x05'), (0x91, 'w_cwctab', b'\xc7\x05'),
                            (0xE0, 'w_uefa0', b'\xa1'), (0xE0, 'w_uefatab', b'\xc7\x05')):
        if op == b'\xa1':
            refs = [f[1] - 1 for f in p.le.fixups() if f[0] == 1 and f[3] == 2 and f[4] == o2 + delta
                    and orig[f[1] - 1] == 0xa1]
        else:
            refs = [f[1] - 6 for f in p.le.fixups() if f[0] == 1 and f[3] == 2 and f[4] == o2 + delta
                    and orig[f[1] - 6:f[1]] == op + struct.pack('<I', A0)]
        assert len(refs) == 1, (name, refs)
        s['tabs'].append((refs[0], name, o2 + delta))
    # M3 holders: call cseg_92BBF after the first check; per cup mov ax,[holder]; mov [D2],ax; mov [A3],buf;
    # mov eax,[list]; mov [A2],eax; mov ax,[counter]; mov [D3],ax; call cseg_92C4D
    hb = b + 15 + struct.unpack_from('<i', d1, b + 11)[0]
    assert d1[b + 10] == 0xe8
    s['holders'], s['holders_call'] = hb, b + 10
    s['hold'] = []
    blk = (rb'\x66\xa1(.{4})\x66\xa3' + pk(D7 - 20) + rb'\xc7\x05' + pk(A0 + 12) + rb'(.{4})\xa1(.{4})\xa3' + pk(A0 + 8)
           + rb'\x66\xa1(.{4})\x66\xa3' + pk(D7 - 16))
    k = hb
    for i in range(3):                                       # the third block falls through into cseg_92C4D
        m = re.match(blk, d1[k:k + 60], re.S)
        assert m, d1[k:k + 60].hex()
        s['hold'].append(tuple(struct.unpack('<I', m.group(j))[0] for j in (1, 2, 3, 4)))
        k += m.end()
        if i < 2:
            assert d1[k] == 0xe8
            c4d = k + 5 + struct.unpack_from('<i', d1, k + 1)[0]
            k += 5
    assert c4d == k, (hex(c4d), hex(k))
    s['c4d'] = c4d
    m = _one(rb'\xa1' + pk(A0 + 12) + rb'\xa3' + pk(A0) + rb'\xe8(.{4})', d1[c4d:c4d + 0x120], 'cseg_94193 call')
    s['addrec'] = c4d + m.end() + struct.unpack('<i', m.group(1))[0]
    # year: InitCareer `sub byte [seasonPlaying], 1; call InitializeNewSeason`; PrintNameAndSeason cmp 1996,
    # CareerOverFinish cmp 1995
    m = _one(rb'\x80\x2d(.{4})\x01\xe8', d1, 'seasonPlaying')
    s['season'] = struct.unpack('<I', m.group(1))[0]
    s['y96'] = _one(rb'\x66\x81\x3d' + pk(D0) + rb'\xcc\x07', d1, '1996').start()
    s['y95'] = _one(rb'\x66\x81\x3d' + pk(D0) + rb'\xcb\x07', d1, '1995').start()
    # cseg_95C18 (a contest in the game's European list dseg_C7136: no '<country> ' prefix in its name): the not-found
    # tail `mov word [D0], 1; mov ax, 1; or ax, ax; retn` after `cmp [A5], eax; jnz; xor ax, ax; retn`
    s['pfx'] = _one(rb'\x39\x05' + pk(A0 + 20) + rb'\x75.\x66[\x31\x33]\xc0\xc3\x66\xc7\x05' + pk(D0) +
                    rb'\x01\x00\x66\xb8\x01\x00\x66[\x0b\x09]\xc0\xc3', d1, 'cseg_95C18').start() + 12
    # FillManagementRecordInfo: add word [D1], 1996; add word [D2], 97 (the record's season years)
    # UpdateTime's two second-leg aggregate blocks (statsTeam2Goals * 2 + team2GoalsFirstLeg ...): before the first
    # `cmp word [playing2ndGame], 1; jz` it, before the second `mov ax, [playing2ndGame]; or ax, ax; jz` (penalties)
    agg = [x.start() for x in re.finditer(rb'\x66\xa1.{4}\x66\xa3' + pk(D0) + rb'\x66\xd1\x25' + pk(D0) + rb'\x66\xa1.{4}'
                                          rb'\x66\x01\x05' + pk(D0), d1, re.S)]
    assert len(agg) == 2, agg
    s['away2'] = agg[1] - 15
    assert d1[s['away2']:s['away2'] + 2] == b'\x66\xa1' and d1[s['away2'] + 6:s['away2'] + 11] == b'\x66\x0b\xc0\x0f\x84'
    p2g = d1[s['away2'] + 2:s['away2'] + 6]
    a1 = [x.start() for x in re.finditer(rb'\x66\x83\x3d' + re.escape(p2g) + rb'\x01\x74(.)', d1, re.S)
          if x.end() + struct.unpack('b', x.group(1))[0] == agg[0]]
    assert len(a1) == 1, a1
    s['away1'] = a1[0]
    s['p2g'] = p.target(1, s['away2'] + 2)
    a3 = [x.start() for x in re.finditer(rb'\x66\x83\x7e\x5d\x01\x75', d1)]   # cseg_2AE97: a simulated two-legged
    assert len(a3) == 2, a3                                                       # tie (the 2nd hit: cseg_89381, a league)
    s['away3'] = a3[0]
    a4 = [x.start() for x in re.finditer(rb'\x66\x8b\x46\x5d\x66\x0b\xc0\x74', d1) if a3[0] < x.start() < a3[0] + 0x200]
    assert len(a4) == 1, a4
    s['away4'] = a4[0]
    s['mrec'] = _one(rb'\x66\x81\x05' + pk(D0 + 4) + rb'\xcc\x07\x66\x83\x05' + pk(D0 + 8) + rb'\x61', d1, 'mrec').start()
    # ViewWorldMenu: call ChooseCompetitionMenu; mov ax,[chooseTeamsResult]; or ax,ax; jz; mov eax,[selectedContest]
    m = _one(rb'\xe8(.{4})\x66\xa1.{4}\x66\x0b\xc0\x74.\xa1.{4}\xa3' + pk(A0) + rb'\x66\xa1.{4}\x66\xa3' + pk(D0)
             + rb'\xe8', d1, 'ViewWorldMenu')
    s['view'] = m.start()
    s['choosecomp'] = m.start() + 5 + struct.unpack('<i', m.group(1))[0]
    s['ctres'], s['selcont'] = p.target(1, m.start() + 7), p.target(1, m.start() + 17)   # (4.0.6 P3: ctview cw_after)
    s['vcup'] = m.end() - 1                     # its call cseg_3AA17 (the chosen contest's own view)
    s['vcup_to'] = s['vcup'] + 5 + struct.unpack('<i', d1[s['vcup'] + 1:s['vcup'] + 5])[0]
    # cseg_3ABB2 / cseg_3ADAE (that view's loaders): mov word [dseg_E0052], 1; mov ax, [10E848]; or ax, ax; jnz;
    # mov ax, [10E846]; or ax, ax; jnz; mov word [dseg_DF4F4], 1 - CheckTransfers' 'transfers closed' flag
    vf = {(p.target(1, x.start() + 3), p.target(1, x.end() - 6)) for x in re.finditer(
        rb'\x66\xc7\x05.{4}\x01\x00\x66\xa1.{4}\x66\x0b\xc0\x75.\x66\xa1.{4}\x66\x0b\xc0\x75.\x66\xc7\x05.{4}\x01\x00', d1, re.S)}
    assert len(vf) == 1, vf
    s['e0052'], s['df4f4'] = vf.pop()
    # BuyOtherForeignPlayer: ... D2 = 1, D3 = D4 = 0, call ChooseTeamsDialog; cmp word [D0], -1
    m = _one(rb'\xc7\x05' + pk(A1) + rb'\x00\x00\x00\x00\x66\xc7\x05' + pk(D7 - 20) + rb'\x01\x00\x66\xc7\x05' + pk(D7 - 16)
             + rb'\x00\x00\x66\xc7\x05' + pk(D7 - 12) + rb'\x00\x00\xe8(.{4})\x66\x83\x3d' + pk(D0) + rb'\xff\x74', d1,
             'BuyOtherForeignPlayer')
    s['buy'] = m.start() + 37
    assert d1[s['buy']] == 0xe8
    s['chooseteams'] = s['buy'] + 5 + struct.unpack('<i', m.group(1))[0]
    # cseg_8D7B4 tail: mov word [D0], -1; mov ax, [D0]; mov [lastNationalityCall], ax; or ax, ax; ret
    m = _one(rb'\x66\xc7\x05' + pk(D0) + rb'\xff\xff\x66\xa1' + pk(D0) + rb'\x66\xa3(.{4})\x66\x0b\xc0\xc3', d1, 'lastNat')
    s['nat'], s['lastnat'] = m.start() + 9, struct.unpack('<I', m.group(1))[0]
    # cseg_93BCE (clears a holder that qualified through its league) and its 3 calls: cseg_939C9 (CC champion),
    # cseg_939FE / cseg_93A60 (CWC / UEFA loops: the jz before the call goes back to the loop)
    hcc = s['hold'][0][0]
    m = _one(rb'\x66\xa1' + pk(hcc) + rb'\x66\x39\x05' + pk(D0) + rb'\x75.\x66\xc7\x05' + pk(hcc) + rb'\xff\xff\xc3', d1,
             'cseg_93BCE')
    s['clearhold'] = m.start()
    calls = [i for i in range(len(d1) - 5) if d1[i] == 0xe8
             and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == s['clearhold']]
    assert len(calls) == 3, calls
    assert d1[calls[0] - 2] != 0x74 and d1[calls[1] - 2] == 0x74 and d1[calls[2] - 2] == 0x74
    s['pick'] = [(calls[0], 'w_pick_cc', None)] + [(c, n, c + struct.unpack_from('<b', d1, c - 1)[0])
                                                   for c, n in zip(calls[1:], ('w_pick_cwc', 'w_pick_uefa'))]
    # euro 128: every `mov [Ax], offset X` of tmdFileBuffer, the 3 in-save copies and the 3 working place lists
    # (cseg_936C0 writes them, cseg_939C9 / 939FE / 93A60 read them), and dseg_C707E (contests whose clubs come from
    # the tmd buffer: cseg_87DA0 sets DIY [3Bh] = 0 for them)
    fx = list(p.le.fixups())

    def movs(t):
        return [(f[1] - 6, f[1] - 4) for f in fx if f[0] == 1 and f[3] == 2 and f[4] == t
                and orig[f[1] - 6:f[1] - 4] == b'\xc7\x05']
    s['tmd'] = s['cfb'] + 2
    s['tmd_sites'] = movs(s['tmd'])
    assert len(s['tmd_sites']) == 8, s['tmd_sites']
    s['copy_sites'] = [movs(dst[1]) for dst, _ in s['copies']]
    assert [len(x) for x in s['copy_sites']] == [4, 4, 4], s['copy_sites']
    s['lists'] = []
    for k in (0, 1, 3):                                      # cc, cwc, uefa place-table sites: `mov [A1], list` next
        site = s['tabs'][k][0] + 10
        assert orig[site:site + 6] == b'\xc7\x05' + struct.pack('<I', A1), orig[site:site + 10].hex()
        s['lists'].append(p.target(1, site + 6)[1])
    s['list_sites'] = [movs(t) for t in s['lists']]
    assert [len(x) for x in s['list_sites']] == [2, 2, 2], s['list_sites']
    tobj_, tab_ = p.target(1, s['load'][2] + 5 + 6)          # careerContests
    srcs = [f[1] for f in fx if f[0] == 2 and f[3] == 2 and f[4] == s['copies'][0][0][1]]
    srcs = [x for x in srcs if not tab_ <= x < tab_ + 0x100]
    assert len(srcs) == 1, srcs
    base = srcs[0] - 16
    s['clist'] = []
    k = base
    while struct.unpack_from('<i', p.get(2, k, 4))[0] != -1:
        s['clist'].append(p.target(2, k))
        k += 4
    s['clist_refs'] = [f[1] for f in fx if f[0] == 1 and f[3] == 2 and f[4] == base]
    assert len(s['clist_refs']) == 3 and all(orig[x - 6:x - 4] == b'\xc7\x05' for x in s['clist_refs'])
    s['regs'] = dict(D0R=D0, D7R=D7, A0R=A0, A1R=A1, A5R=A0 + 20, A6R=A6)
    # LoadTeamFile (3.1, world national teams): the cache test `mov al, [lastLoadedExtNumber]; cmp [D0], al; jz` and,
    # after `mov [lastLoadedExtNumber], al`, the file name's `and dword [D0], 0FFh`
    m = _one(rb'\x66\x0b\xc0\x74.\xa0(.{4})\x38\x05' + pk(D0) + rb'\x0f\x84', d1, 'LoadTeamFile cache')
    s['tcache'], s['lastext'] = m.start() + 5, p.target(1, m.start() + 6)
    m = _one(rb'\xa2' + pk(struct.unpack('<I', m.group(1))[0]) + rb'\x81\x25' + pk(D0) + rb'\xff\x00\x00\x00', d1,
             'LoadTeamFile name')
    s['tfile'] = m.start() + 5
    gt = {p.target(1, x.start() + 14) for x in
          re.finditer(rb'\x66\xa1.{4}\x66\x0b\xc0\x75.\x66\x83\x3d.{4}\x04\x75', orig, re.S)}
    assert len(gt) == 1, gt
    s['gametype'] = gt.pop()
    # new nationalities (3.1: GDR = 153): shortCountryNames (3 chars per code, obj2) and the career menu's
    # nationalityOrdinalsArray (64 codes, the last = 255 OTHER) move to the cave, longer; ChangeNationality wraps at 63/64
    d2 = p.le.obj_bytes(2)
    fx2 = [f for f in p.le.fixups()]
    s['short'] = d2.index(b'ALBAUTBELBULCROCYPTCH')
    s['short_len'] = d2.index(b'\0', s['short']) - s['short']
    assert s['short_len'] % 3 == 0
    s['short_refs'] = [(f[0], f[1]) for f in fx2 if f[3] == 2 and f[4] == s['short']]
    assert len(s['short_refs']) == 3, s['short_refs']   # (+1CBh, the empty string after it, stays)
    s['natord'] = d2.index(bytes((8, 31, 36, 24, 46, 0, 1, 2, 38, 3, 4)))
    assert d2[s['natord'] + 63] == 0xff
    s['natord_refs'] = [(f[0], f[1]) for f in fx2 if f[3] == 2 and f[4] == s['natord']]
    assert len(s['natord_refs']) == 2, s['natord_refs']
    m = _one(rb'\x80\x2d' + pk(D0) + rb'\x01\x79.\xc6\x05' + pk(D0) + rb'\x3f\xeb.\xa0.{4}\xa2.{4}\x80\x05' + pk(D0)
             + rb'\x01\x80\x3d' + pk(D0) + rb'\x40\x75', d1, 'ChangeNationality')
    s['nat_wrap'] = (m.start() + 15, m.start() + 41)        # the 63 and the 64
    assert d1[s['nat_wrap'][0]] == 0x3f and d1[s['nat_wrap'][1]] == 0x40
    s['nat_jns'], s['nat_cbw'] = m.start() + 7, m.start() + 0x42          # 4.0.3: ordinals 0..255 (unsigned)
    assert d1[s['nat_jns']] == 0x79 and d1[s['nat_cbw']:s['nat_cbw'] + 2] == b'\x66\x98'
    s['nat_ins'] = sorted(off - 6 for _, off in s['natord_refs'])   # `mov dword [A0], NATORD`: CareerMenuInit, Change...
    assert all(d1[x:x + 2] == b'\xc7\x05' for x in s['nat_ins']) and s['nat_ins'][1] == m.start() + 0x4a, s['nat_ins']
    assert d1[s['nat_ins'][0] - 10] == 0xa0                                # (`mov al, [plNationality]; mov [D0], al`)
    s['plnat'] = p.target(1, s['nat_ins'][0] - 9)
    # nationalTeams (142 x 6 B: file, ordinal, nationality, home country, rating word) after its 3 counts (job-offer
    # pool 41, with a nationality 63, all 142): the 5 `mov [A0], offset nationalTeams`, 3 `mov ax, [count]`, 2 `mul`
    nt = d2.index(bytes((80, 0, 0, 0, 0, 0x13, 80, 2, 1, 1, 0, 0x18)))
    s['nt'], s['nt_counts'] = nt, struct.unpack_from('<3H', d2, nt - 6)
    assert s['nt_counts'] == (41, 63, 142), s['nt_counts']
    s['nt_sites'] = {'ptr': [], 'num': [], 'lim': [], 'tot': []}
    for f in fx2:
        if f[0] == 1 and f[3] == 2 and f[4] is not None and nt - 6 <= f[4] <= nt:
            k = {nt: 'ptr', nt - 4: 'num', nt - 6: 'lim', nt - 2: 'tot'}[f[4]]
            at = f[1] - {'ptr': 6, 'num': 2, 'lim': 3, 'tot': 3}[k]
            want = {'ptr': b'\xc7\x05' + struct.pack('<I', A0), 'num': b'\x66\xa1', 'lim': b'\x66\xf7\x25',
                    'tot': b'\x66\xf7\x25'}[k]
            assert d1[at:at + len(want)] == want, (k, hex(at))
            s['nt_sites'][k].append(at)
    assert [len(s['nt_sites'][k]) for k in ('ptr', 'num', 'lim', 'tot')] == [5, 3, 1, 1], s['nt_sites']
    s['nc'] = natsites(p, d1, d2, fx2, r)
    # national team call-ups ABROAD (cseg_5C72F): mov [A0], text; mov [A1], AddInternationalPlayerAbroad;
    # call ChooseTeamsDialog; mov ax, [dseg_17A3B4] -> the world's countries, as BuyOtherForeignPlayer (w_buy)
    ab = [m.start() + 20 for m in re.finditer(rb'\xc7\x05' + pk(A0) + rb'.{4}\xc7\x05' + pk(A1) + rb'.{4}\xe8(.{4})\x66\xa1',
                                             d1, re.S)
          if m.start() + 25 + struct.unpack('<i', m.group(1))[0] == s['chooseteams']]
    assert len(ab) == 1, ab
    s['abroad'] = ab[0]
    return s


def natsites(p, d1, d2, fx, regs, one=None):
    """Hook sites of the national competitions (3.1, world national teams). fx: obj1/obj2 fixups list."""
    one = one or _one
    D7, A0 = regs['D7'], regs['A0']
    D0 = D7 - 28
    A = lambda k: A0 + 4 * k
    pk = lambda x: re.escape(struct.pack('<I', x))
    s = {}
    # careerContests: (original, copy, size) x 34 -> copies of EC (6), ECQ 1-8 (7-14), WC (20), WCQ 1-8 (21-28)
    t2 = {f[1]: f[4] for f in fx if f[0] == 2 and f[3] == 2 and f[4] is not None}
    cc = next(o for o in sorted(t2) if struct.unpack_from('<H', d2, o + 8)[0] == 79
              and struct.unpack_from('<H', d2, o + 18)[0] == 92 and struct.unpack_from('<H', d2, o + 28)[0] == 92)
    ent = [(t2[cc + 10 * k], t2[cc + 10 * k + 4], struct.unpack_from('<H', d2, cc + 10 * k + 8)[0]) for k in range(34)]
    s['ec_copy'], s['wc_copy'], s['ec_src'], s['wc_src'] = ent[6][1], ent[20][1], ent[6][0], ent[20][0]
    s['wc_preset'] = d2.index(bytes.fromhex('0402ff889023002901000001033506'))   # worldCup (preset): the 1986 format
    assert ent[6][2] == 78 and ent[20][2] == 112, (ent[6], ent[20])
    s['ecq'] = [e[1] for e in ent[7:15]]
    s['wcq'] = [e[1] for e in ent[21:29]]
    s['na_copy'] = ent[29][1]
    # cseg_95298 (WC season end): test [flags], 80h; jz; mov ax, [DF52F]; mov [D6CD0], ax; test [flags], 40h; jz
    m = one(rb'\xf6\x05(.{4})\x80\x74.\x66\xa1(.{4})\x66\xa3(.{4})\xf6\x05\1\x40\x0f\x84', d1, 'cseg_95298')
    s['wcfill'] = m.start()
    s['flags'], s['df52f'], s['d6cd0'] = [p.target(1, m.start(k)) for k in (1, 2, 3)]
    # cseg_94E85 (EC season end): test [flags], 1; jz; mov [A5], offset europeanChampionships2Copy
    m = one(rb'\xf6\x05' + pk(p.target(1, s['wcfill'] + 2)[1]) + rb'\x01\x0f\x84.{4}\xc7\x05' + pk(A(5)), d1, 'cseg_94E85')
    s['ecfill'] = m.start()
    calls = lambda tgt: [i for i in range(len(d1) - 5) if d1[i] == 0xe8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == tgt]
    for k in ('wcfill', 'ecfill'):
        c = calls(s[k])
        assert len(c) == 1, (k, c)
        s[k + '_call'] = c[0]
    # the per-group season-end procs: mov [A4], offset (W|E)CQ1 copy; call X
    ref = lambda tgt: [f[1] for f in fx if f[0] == 1 and f[3] == 2 and f[4] == tgt]
    for k, grp in (('wcgroup', s['wcq'][0]), ('ecgroup', s['ecq'][0])):
        at = [r for r in ref(grp) if d1[r - 6:r] == b'\xc7\x05' + struct.pack('<I', A(4)) and d1[r + 4] == 0xe8]
        assert len(at) == 1, (k, at)
        s[k] = at[0] + 9 + struct.unpack_from('<i', d1, at[0] + 5)[0]
    # holder at the career start: mov word [D6CD0], 594 (Brazil)
    m = one(rb'\x66\xc7\x05' + pk(s['d6cd0'][1]) + rb'\x52\x02', d1, 'holder init')
    s['holder_init'] = m.start()
    # hosts per cycle: dseg_C8AD8 (World Cup, 5 words) and dseg_C8AE2 (European Championship) = mov [A0], offset X
    ec_h = d2.index(bytes((5, 80, 37, 80, 34, 80, 17, 80, 11, 80)))
    assert d2[ec_h - 10:ec_h] == b'\xff' * 10
    for k, tgt in (('wchost', ec_h - 10), ('echost', ec_h)):
        r = [x for x in ref(tgt) if d1[x - 6:x - 4] == b'\xc7\x05']
        assert len(r) == 1, (k, r)
        s[k] = r[0] - 6
    # the draws: mov byte [D0], 50h; call cseg_33A1A; call Rand2; (EC) mov ax, [D0]; mov bx, 7 / (WC) and [D0], 1Ch
    m = one(rb'\xc6\x05' + pk(D0) + rb'\x50\xe8(.{4})\xe8.{4}\x66\xa1' + pk(D0) + rb'\x66\xbb\x07\x00', d1, 'ECQ draw')
    s['ecqdraw'] = m.start() + 7
    s['draw33'] = s['ecqdraw'] + 5 + struct.unpack('<i', m.group(1))[0]
    m = one(rb'\xc6\x05' + pk(D0) + rb'\x50\xe8.{4}\xe8.{4}\x66\x83\x25' + pk(D0) + rb'\x1c', d1, 'WCQ draw')
    s['wcqdraw'] = m.start() + 7
    # where the WC draw goes on (the other continents): mov [A5], offset north_america copy; mov byte [D0], 53h
    m = one(rb'\xc7\x05' + pk(A(5)) + rb'.{4}\xc6\x05' + pk(D0) + rb'\x53', d1, 'WCQ other continents')
    assert p.target(1, m.start() + 6)[1] == s['na_copy']
    s['wcq_cont'] = m.start()
    # the player's group: ECQ mov eax, [A3]; mov [D6CBC], eax ... ; the group index words E0931 / E0933
    m = one(rb'\x66\xa1' + pk(D0) + rb'\x66\xa3(.{4})\x8b\x35.{4}\x0f\xb7\x1d' + pk(D0), d1[s['ecqdraw']:s['ecqdraw'] + 200], 'E0931')
    s['e0931'] = p.target(1, s['ecqdraw'] + m.start(1))
    m = one(rb'\x66\xa1' + pk(D0) + rb'\x66\xa3(.{4})\x8b\x35.{4}\x0f\xb7\x1d' + pk(D0), d1[s['wcqdraw']:s['wcqdraw'] + 200], 'E0933')
    s['e0933'] = p.target(1, s['wcqdraw'] + m.start(1))
    m = one(rb'\xa1' + pk(A(3)) + rb'\xa3(.{4})\xeb', d1[s['ecqdraw']:s['ecqdraw'] + 600], 'D6CBC')
    s['d6cbc'] = p.target(1, s['ecqdraw'] + m.start(1))
    m = one(rb'\x66\xa1(.{4})\x66\xa3' + pk(D0) + rb'\x66\xa1' + pk(s['d6cd0'][1] + 4) + rb'\x66\x39\x05' + pk(D0),
            d1[s['ecqdraw']:s['ecqdraw'] + 700], 'selTeamNumber')
    s['selteam'] = p.target(1, s['ecqdraw'] + m.start(1))
    m = one(rb'\x66\xa1.{4}\x66\x0b\xc0\x75.\x66\x83\x3d(.{4})\x03\x72', d1, 'currentSeasonShowing')
    s['csd'] = p.target(1, m.start(1))
    return s


EC_STAGES = bytes([3, 8, 2, 4, 4, 0, 4, 2, 0, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x14, 0x14, 0])   # EC 1980-92: 2 x 4,
                                                     # semi-finals, final (+0Eh: stages as historic.py's WC 1982)


def natcomp_data(p, nc, c, n):
    """Asm data of world n's national competitions (see w_nc)."""
    wc = bytearray(p.get(2, nc['wc_src'], 112))
    wc[0x0e:0x28] = p.get(2, nc['wc_preset'] + 0x0e, 0x28 - 0x0e)   # 24 teams, 6 groups, best thirds (1986)
    wc[12] = c['points']
    assert wc[15] == 24 and wc[7] + 7 + 2 * 24 <= 112
    ec = bytearray(p.get(2, nc['ec_src'], 78))
    assert ec[7] == 0x27 and len(EC_STAGES) == 0x26 - 0x0e
    ec[0x0e:0x26] = EC_STAGES
    ec[12] = c['points']
    cyc = c['cycles']
    hosts = lambda k: b''.join(struct.pack('>H', cyc[min(i, len(cyc) - 1)][k]) for i in range(5))
    out = [f'WNC{n}: dw {c["holder"]}', f'    db {len(cyc)}, {c["points"]}',
           f'    dd WCF{n}, ECF{n}, WHW{n}, WHE{n}, ' + ', '.join(f'WCY{n}_{i}' for i in range(len(cyc))),
           f'WCF{n}: db ' + ', '.join(map(str, wc)), f'ECF{n}: db ' + ', '.join(map(str, ec)),
           f'WHW{n}: db ' + ', '.join(map(str, hosts('wc_host'))), f'WHE{n}: db ' + ', '.join(map(str, hosts('ec_host')))]
    for i, y in enumerate(cyc):
        b = bytearray((c['wc_teams'], c['ec_teams'], len(y['direct']), 0))
        for k in ('wcq', 'ecq'):
            for j in range(8):
                take, teams = y[k][j] if j < len(y[k]) else (0, [])
                b += bytes((len(teams), take)) + struct.pack('<6H', *(teams + [0] * (6 - len(teams))))
        b += struct.pack(f'<{len(y["direct"])}H', *y['direct'])
        out.append(f'WCY{n}_{i}: db ' + ', '.join(map(str, b)))
    return out


def nat_table(game, counts, w):
    """A world's nationalTeams (3.1): the game's 142 records, minus the world's unused teams (post-1990 nations);
    a team with a world country code keeps (or gets: GDR 153) a nationality and its home = that country's league file
    (national jobs, home call-ups); one without loses its nationality (no job in the world). Returns (bytes, counts)."""
    groups = ([], [], [])
    for k in range(counts[2]):
        r = bytearray(game[6 * k:6 * k + 6])
        g = 0 if k < counts[0] else 1 if k < counts[1] else 2
        rule = w['nations'].get((r[0], r[1]))
        if rule and rule['unused'] == '1':
            continue
        if rule is not None:
            if rule['code']:
                r[2], r[3] = int(rule['nat']), w['codes'][rule['home']]
                g = min(g, 1)                   # a team without a nationality in 1996-97 (e.g. Croatia's slot) gets one
            else:
                r[2] = r[3] = 0
                g = 2
        groups[g].append(bytes(r))
    n1, n2 = len(groups[0]), len(groups[0]) + len(groups[1])
    return b''.join(groups[0] + groups[1] + groups[2]), (n1, n2, n2 + len(groups[2]))


LP_ROUNDS = b'LP'                                    # a world cup with the UEFA league phase (lp36): 36 clubs
LP_SIZE = 0x28 + 8 + 2 * 36                         # its struct: 120 B (the W1 block saves bytes 92.. at its end)
# type 2 (euroCup layout, header 0x28 as historic's tourneys): stages from +0Eh = (36, 2 groups, 18), play-offs 16,
# round of 16, QF, SF, final; legs from +22h: groups, then two legs with extra time and penalties, a single final
LP_STAGES = bytes([6, 36, 2, 18, 16, 0, 16, 16, 0, 16, 8, 0, 8, 4, 0, 4, 2, 0, 2, 1]) + bytes([0, 0x94, 0x94, 0x94, 0x94, 0x14])


def lp_struct(d, clubs, size, names=None):
    """A world's league-phase cup: the original cup's id, months and names (d), type 2, fixed list (the draw is
    lp36's), shuffle path for the knockout draws (lp36.lp_draw keeps the orders), no away goals, one meeting, 3 points."""
    assert len(clubs) == 36, len(clubs)
    h = bytearray(0x28)
    h[0], h[1], h[2], h[3], h[4] = d[0], 2, 0xff, d[3], d[4]
    h[5] = 0x28 - 5                     # names at +28h
    h[7] = 0x30 - 7                     # clubs at +30h
    h[8], h[9], h[10], h[11], h[12], h[13] = 1, 0, 0, 1, 3, 0x35
    h[0x0e:0x28] = LP_STAGES
    names = struct.pack('<II', *names) if names else d[5 + d[5]:5 + d[5] + 8]
    body = bytes(h) + names + b''.join(bytes(c) for c in clubs)
    assert len(body) == LP_SIZE and (size or 0) >= LP_SIZE, (len(body), size)
    return body.ljust(size, b'\0')


def struct_for(p, key, euro, rounds, clubs, size=None, names=None):
    """World European cup struct: CWC layout (header, rounds, 0, name dwords, (file, ordinal) pairs) with the
    original cup's id, dates and names, padded to the in-save copy size (size: a big world's buffer)."""
    obj, off = euro
    d = bytes(p.get(obj, off, 100))
    if rounds == LP_ROUNDS:
        return lp_struct(d, clubs, size, names)
    import sacups
    d2 = p.le.obj_bytes(2)
    cwc = d2[sacups.unique(d2, sacups.CWC_HDR):][:14]
    h = bytearray(cwc)
    h[0] = d[0]
    h[10] = len(clubs)
    h[8] = 0            # 0 = first round drawn at random (1 = the list order: the season end fills the lists country
                        # by country, so a country's UEFA clubs met each other; seen by DaniSwos, 2026-10-10)
    h += bytes(rounds) + b'\0'
    h[5] = len(h) - 5
    h[7] = len(h) + 8 - 7
    names = struct.pack('<II', *names) if names else d[5 + d[5]:5 + d[5] + 8]   # (a world's own: long, short)
    body = bytes(h) + names + b''.join(bytes(c) for c in clubs)
    size = size or COPY[key]
    assert len(body) <= size, (key, len(body))
    return body.ljust(size, b'\0')


def patch(p, worlds, at, nasmcave, comp, ct, cont_rec):
    """worlds: [{'n', 'countries': [file], 'map': {file: world}, 'cups': {key: (rounds, [(file, ordinal)])},
    'places': {key: [country file per place]}, 'tmd': name}]. Returns the cave end."""
    import sacups
    s = sites(p)
    SITES.update(s)                             # for later patches (historic: the world byte of world_draws)
    data = ['align 4', 'WTAB:']
    extra = []
    nrec = 0
    for w in sorted(worlds, key=lambda w: w['n']):
        n = w['n']
        while nrec < n - 1:                     # WTAB is indexed by the world number (= the byte in the save)
            nrec += 1
            data.append(f'    times {REC} db 0                ; world {nrec}: not in this build')
        nrec += 1
        tot = sum(len(w['cups'][k][1]) for k in ('cc', 'cwc', 'uefa'))
        bw = big(w)
        assert tot <= TOTAL_MAX and all(len(w['cups'][k][1]) <= (MAX if bw else SMALL)[k] or w['cups'][k][0] == LP_ROUNDS
                                        for k in MAX), (n, tot)
        data.append(f'    dd W{n}_CC, W{n}_CWC, W{n}_UEFA, W{n}_TMD, W{n}_LIST, W{n}_TCC, W{n}_TCWC, W{n}_TUEFA')
        data.append('    dw %d, %d, %d, %d, %d' % (tot, len(w['cups']['cc'][1]), len(w['cups']['cwc'][1]),
                                                  len(w['cups']['uefa'][1]), tot - 3))   # before the 3 holders
        data.append(f"    db {w['year'] - 1900}, 0")
        import mkseason                         # world 2025-26: several continents -> VIEW WORLD / foreign browser
        conts = [c for c, _, top in mkseason.WCONT_IDS.get(n, []) if top]
        view = conts or w['countries']          # the continents, then theirs
        data.append(f'W{n}_CONTP: dd W{n}_CONT, {int(bw)}')   # (4.0.6 P3: ctview.world_cups checks it)
        extra.append(f'W{n}_CONT: dd ' + ('WCC, WCWC, WUEFA' if bw else 'CCCOPY, CWCCOPY, UEFACOPY') + ', -1')
        extra.append('    db ' + ', '.join(map(str, view + [0xff])))
        for key, euro in zip(('cc', 'cwc', 'uefa'), s['euro']):
            rounds, clubs = w['cups'][key]
            body = struct_for(p, key, euro, rounds, clubs, BIGROOM[key] if bw else None, w.get('cupnames', {}).get(key))
            extra.append(f'W{n}_{key.upper()}: db ' + ', '.join(map(str, body)))
            pl = w['places'][key]               # one group: every listed place is taken (n = take)
            extra.append(f'W{n}_T{key.upper()}: dd W{n}_P{key.upper()}')
            extra.append(f'    dw {len(pl)}, {len(pl)}')
            extra.append('    dd -1')
            # FF-terminated: cseg_936C0 counts the manager's country in the UEFA list up to FF (without it the scan
            # ran on into W_LIST, which holds every world country: the manager's country then took the last UEFA
            # place, a non-European one left it empty -> cseg_91428's 'int 3; jmp $' at the season end)
            extra.append(f'W{n}_P{key.upper()}: db ' + ', '.join(map(str, pl + [0xff])))
        extra.append(f'W{n}_LIST: db ' + ', '.join(map(str, w['countries'] + [0xff])))
        extra.append(f'W{n}_TMD: db "data\\\\{w["tmd"].lower()}", 0')
    wnat = [0] * (max(w['n'] for w in worlds) + 1)  # physical file standing for TEAM.080 per world (0 = the game's)
    for w in worlds:
        wnat[w['n']] = w.get('nat', 0)
    extra.append('WNAT: db ' + ', '.join(map(str, wnat)))
    natt = []                                    # per world: dd its nationalTeams (0 = the game's), dw the 3 counts
    game = bytes(p.get(2, s['nt'], 6 * s['nt_counts'][2]))
    for n in range(len(wnat)):
        w = next((x for x in worlds if x['n'] == n and x.get('nations')), None)
        if w is None:
            natt.append('    dd 0, 0, 0')
            continue
        tab, cnt = nat_table(game, s['nt_counts'], w)
        natt.append(f'    dd WNT{n}')
        natt.append('    dw %d, %d, %d, 0' % cnt)
        extra.append(f'WNT{n}: db ' + ', '.join(map(str, tab)))
    nc, wnct = s['nc'], []
    for n in range(len(wnat)):
        w = next((x for x in worlds if x['n'] == n and x.get('natcomp')), None)
        if w is None:
            wnct.append('0')
            continue
        wnct.append(f'WNC{n}')
        extra += natcomp_data(p, nc, w['natcomp'], n)
    extra.append('align 4')
    extra.append('WNCT: dd ' + ', '.join(wnct))
    extra.append('align 4')
    extra.append('WNATT:')
    extra += natt
    nn = NEW_NATS[LANG[0]] + WORLD_NATS
    assert all(len(x) == 3 for x in nn)
    short = bytes(p.get(2, s['short'], s['short_len'])) + ''.join(nn).encode()
    extra.append('NATSHORT: db ' + ', '.join(map(str, short + b'\0')))
    sw = b''.join(bytes((c,)) + short[3 * c:3 * c + 3] + t.encode() for c, t in sorted(NAT_TODAY.items()))
    assert all(len(t) == 3 for t in NAT_TODAY.values()) and max(NAT_TODAY) < len(short) // 3
    extra.append('NATSW: db ' + ', '.join(map(str, sw + b'\xff')))
    order = bytes(p.get(2, s['natord'], 63))
    assert not set(MENU_NATS) & set(order) and max(MENU_NATS) < len(short) // 3
    order += bytes(MENU_NATS) + b'\xff'
    extra.append('NATORD: db ' + ', '.join(map(str, order)))
    order27 = nat_order27(bytes(p.get(2, s['natord'], 63)), len(short) // 3)   # 4.0.3: CAREER 2026-27's coach nations
    extra.append('NATORD27: db ' + ', '.join(map(str, order27)))
    extra.append('align 4')
    extra.append('NATFLAG: dd 0                       ; (mainbtn mb_flag, patch.py sets it; 0: no button)')
    extra.append('NATPTR: dd NATORD')
    extra.append(f'N_ERA equ {len(order)}')
    extra.append(f'N_27 equ {len(order27)}')
    pairs = [x for w in worlds for f in w['countries'] for x in (f, w['n'])]
    extra.append('WMAP: db ' + ', '.join(map(str, pairs + [0xff])))
    anybig = any(big(w) for w in worlds)
    stubs, bsym, hooks, saves = [], {}, [], []
    if anybig:                                   # euro 128: the moved buffers, one stub per `mov [Ax], offset X`
        assert BSS[0], 'big world: patch.py must give obj2 a zero-filled tail (careerworld.BSS)'
        b = BSS[0]
        groups = [(s['tmd_sites'], [(2, s['tmd'])], [b + B_TMD])]
        groups += [(sites_, [s['copies'][k][0]], [b + B_CUPS + 160 * k]) for k, sites_ in enumerate(s['copy_sites'])]
        groups += [(sites_, [(2, s['lists'][k])], [b + B_LISTS + (0, 64, 128)[k]])
                   for k, sites_ in enumerate(s['list_sites'])]
        i = 0
        for sites_, (normal,), (moved,) in groups:
            for site, regoff in sites_:
                reg = p.target(1, regoff)[1]
                stubs += [f'wp{i}:', '    pushfd', '    push eax', f'    mov eax, PN{i}', '    call w_big', '    jz .o',
                          f'    mov eax, PW{i}', '.o:', f'    mov [PR{i}], eax', '    pop eax', '    popfd', '    ret']
                bsym.update({f'PN{i}': normal, f'PW{i}': (2, moved), f'PR{i}': (2, reg)})
                hooks.append((site, f'wp{i}'))
                i += 1
        orig1 = p.le.obj_bytes(1)
        d1 = bytes(p.get(1, 0, len(orig1)))
        rg = sacups.regs(orig1)
        pk = lambda x: re.escape(struct.pack('<I', x))
        a0, a1 = rg['A0'], rg['A0'] + 4
        for k, pat in enumerate((                # SaveSelectedTeams, RestoreSelectedTeams
                rb'\xa1.{4}\xa3' + pk(a1) + rb'\x8b\x35' + pk(a1) + rb'\x66\xa1.{4}\x66\x89\x06\x83\x05' + pk(a1)
                + rb'\x02(\xc7\x05.{4}\x80\x55\x00\x00)',
                rb'\xa1.{4}\xa3' + pk(a0) + rb'\xa1.{4}\xa3' + pk(a1) + rb'\x8b\x35' + pk(a0) + rb'\x66\x8b\x06\x66\xa3.{4}\x83\x05' + pk(a0)
                + rb'\x02(\xc7\x05.{4}\x80\x55\x00\x00)')):
            m = _one(pat, d1, ('SaveSelectedTeams', 'RestoreSelectedTeams')[k])
            src_site, len_site = m.start(), m.start(1)
            # (4.2 team cache 1b: parked by the career's cache, not by the world - a 1996-97 career in the big cache
            # gets all its records back after a simulated contest, not only the game's 32)
            stubs += [f'ws{k}:', '    mov eax, [SVMEM]', '    pushfd', '    cmp dword [SELPTR], NEWSEL', '    jne .o',
                      '    mov eax, WSAVE', '.o:', '    popfd', '    ret',
                      f'wl{k}:'] + (['    call [TCV_CS]'] if k else []) + ['    mov dword [SVD0], 21888', '    pushfd',
                      '    cmp dword [SELPTR], NEWSEL', '    jne .o', f'    mov dword [SVD0], {SEL_CAP * TEAM_SIZE}', '.o:',
                      '    popfd', '    ret']
            bsym.update({'SVMEM': p.target(1, src_site + 1), 'SVD0': p.target(1, len_site + 2)})
            saves.append((src_site, f'ws{k}', len_site, f'wl{k}'))
        bsym['WSAVE'] = (2, b + B_SAVE)
        stubs += ['align 4', 'TCV_CS: dd TCPH']  # (RestoreSelectedTeams wrote the parked count: tcache's clamp, bound
        bsym['TCPH'] = (1, 0)                    # by tcache.ref once it is placed in obj3 - never a literal address)
        hs = sel_sites(p, rg['A0'] - 32)
        bsym.update({'SELPTR': (2, hs['selptr']), 'NEWSEL': (2, b + B_SEL)})
        stubs += ['align 4', 'WCLIST: dd ' + ', '.join(f'CL{k}' for k in range(len(s['clist'])))
                  + ', WCC, WCWC, WUEFA, -1']
        bsym.update({f'CL{k}': t for k, t in enumerate(s['clist'])})
    b = BSS[0] or 0
    bsym.update({'WTMD': (2, b + B_TMD), 'WCC': (2, b + B_CUPS), 'WCWC': (2, b + B_CUPS + 160),
                 'WUEFA': (2, b + B_CUPS + 320)})
    ns = NS.get('info')                          # several worlds: a country namespace each (mkseason.ns_emit)
    if ns:
        maxw = max(w['n'] for w in worlds)
        NS['maxw'] = maxw                        # (S6a: w_loadcopy's WNSB bound)
        bits = bytearray(32 * (maxw + 1))
        for w in worlds:
            for f in ns['files'][w['n']]:
                bits[32 * w['n'] + f // 8] |= 1 << f % 8
        extra.append('WNSB: db ' + ', '.join(map(str, bits)))
        mod = [0] * (maxw + 1)                   # 4.0.6: per world 1 = today's nation names (NAT_TODAY): from 2019 on
        for w in worlds:
            mod[w['n']] = 1 if w['year'] >= 2019 else 0
        extra.append('WNMOD: db ' + ', '.join(map(str, mod)))
        extra.append('align 4')
        extra.append('WSTEM: db ' + ', '.join(map(str, b''.join(ns['stems'].get(n, 'team').encode() for n in range(maxw + 1)))))
    import guests
    if guests.files():                           # the guest clubs' files: GUESTT = file, base, count (guests.alloc)
        gb = guests.alloc()
        extra.append('GUESTT: db ' + ', '.join(f'{n}, {gb[n] & 0xFF}, {gb[n] >> 8}, {k & 0xFF}, {k >> 8}'
                                               for n, k in guests.counts().items()) + ', 0')
    src = ASM + '\n'.join(stubs + data + extra) + '\n'
    if guests.files():
        src = '%define GUESTS\n' + src
    if ns:
        src = '%define NS\n' + src
        sym_ns = _ns_sites(p, s)
        bsym.update(sym_ns)
        bsym.update({'NSLIST': (1, ns['list_at']), 'NSWT': (1, ns['wt_at']), 'NSN': (0, len(ns['numbers'])),
                     'NSBASE': (0, ns['base']), 'NSMAXW': (0, maxw), 'CTAB': (2, ct), 'COMPT': (2, comp),
                     'TCNT': (2, ns['tcn']), 'OBJ1Z': (1, 0), 'OBJ2Z': (2, 0), 'CAREER_WORLD': (1, ns['cworld']),
                     'WMENU_N': (0, ns['wmenu'])})
    if os.environ.get('DIAG'):
        src = f"%define DIAG\n%define DIAG_TICKS {int(os.environ.get('DIAG_TICKS', 364))}\n" + src
    vobj, vtab = p.target(2, comp + 4 * 254)
    assert ct + 4 * WCONT not in {f[1] for f in p.le.fixups() if f[0] == 2} and p.get(2, comp + 4 * WCONT, 4) == bytes(4)
    p.add_ptr(2, ct + 4 * WCONT, *cont_rec)        # continent button name (the CLASSIC CAREERS record)
    sym = {k: (2, v) for k, v in s['regs'].items()}
    sobj, slt = s['slt']
    sym['CTAB0'] = (2, ct)
    sym.update({'PLNAT': s['plnat'], 'NATWRAP_DEC': (1, s['nat_wrap'][0]), 'NATWRAP_INC': (1, s['nat_wrap'][1])})
    sym.update({'SLT': (sobj, slt), 'SLTCOPY': s['sltcopy'], 'WORLD_BYTE': (0, WORLD_BYTE), 'REC': (0, REC),
                'LOADEURO': (1, s['loadeuro']), 'KNOWN': (1, s['known']), 'TEAMSLOADED': (2, s['teamsloaded']),
                'CCCOPY': s['copies'][0][0],
                'CWCCOPY': s['copies'][1][0], 'UEFACOPY': s['copies'][2][0],
                'SEASONLIST': s['seasonlist'], 'CFB': (2, s['cfb']),
                'CNT_CC': (2, s['cnt'][0]), 'CNT_CWC': (2, s['cnt'][1]), 'CNT_UEFA': (2, s['cnt'][2]),
                'CCTAB': (2, s['tabs'][0][2]), 'CWCTAB': (2, s['tabs'][1][2]), 'UEFATAB': (2, s['tabs'][3][2]),
                'WCONT': (0, WCONT), 'SEASONPLAYING': (2, s['season']), 'COMP254': (2, comp + 4 * 254),
                'COMP99': (2, comp + 4 * WCONT), 'VIEWFIRST': p.target(vobj, vtab), 'CHOOSECOMP': (1, s['choosecomp']),
                'VCUP': (1, s['vcup_to']), 'DF4F4': s['df4f4'], 'E0052': s['e0052'],
                'CHOOSETEAMS': (1, s['chooseteams']), 'LASTNAT': (2, s['lastnat']), 'HOLDERS': (1, s['holders']),
                'ADDREC': (1, s['addrec']), 'CLEARHOLD': (1, s['clearhold']),
                'LOOP_CWC': (1, s['pick'][1][2]), 'LOOP_UEFA': (1, s['pick'][2][2]),
                'GAMETYPE': s['gametype'], 'P2G': s['p2g'], 'LASTEXT': s['lastext'], 'NTGAME': (2, s['nt']),
                'A4R': (2, s['regs']['A0R'] + 16), 'FLAGS': s['nc']['flags'], 'DF52F': s['nc']['df52f'],
                'D6CD0': s['nc']['d6cd0'], 'D6CD2': (2, s['nc']['d6cd0'][1] + 2), 'D6CD4': (2, s['nc']['d6cd0'][1] + 4),
                'D6CBC': s['nc']['d6cbc'], 'E0931': s['nc']['e0931'], 'E0933': s['nc']['e0933'],
                'SELTEAM': s['nc']['selteam'], 'CSD': s['nc']['csd'], 'DRAW33': (1, s['nc']['draw33']),
                'ECFILL': (1, s['nc']['ecfill']), 'WCFILL': (1, s['nc']['wcfill']), 'ECGROUP': (1, s['nc']['ecgroup']),
                'WCGROUP': (1, s['nc']['wcgroup']), 'WCQCONT': (1, s['nc']['wcq_cont']),
                'HOSTWC': p.target(1, s['nc']['wchost'] + 6), 'HOSTEC': p.target(1, s['nc']['echost'] + 6),
                'ECCOPY': (2, s['nc']['ec_copy']), 'WCCOPY': (2, s['nc']['wc_copy']),
                **{f'EQ{k + 1}': (2, x) for k, x in enumerate(s['nc']['ecq'])},
                **{f'WQ{k + 1}': (2, x) for k, x in enumerate(s['nc']['wcq'])}})
    for key, (hold, buf, lst, cnt) in zip(('CC', 'CWC', 'UEFA'), s['hold']):
        sym.update({f'HOLD_{key}': (2, hold), f'BUF_{key}': (2, buf), f'LIST_{key}': (2, lst)})
        assert cnt == s['cnt'][('CC', 'CWC', 'UEFA').index(key)]
    sym.update(bsym)
    code, fix = nasmcave.assemble(src, at, sym)
    labels = nasmcave.labels(src, at, sym)
    p.put(1, at, code)
    for off, tobj, toff in fix:
        p.add_ptr(1, at + off, tobj, toff)
    if 'TCV_CS' in labels:
        import tcache
        tcache.ref(p, 1, labels['TCV_CS'], 'tc_clamp_sel')

    def hook(site, length, label, fixups):
        for f in fixups:
            p.remove(1, site + f)
        p.put(1, site, b'\xe8' + struct.pack('<i', labels[label] - (site + 5)) + b'\x90' * (length - 5))

    hook(s['entry'], 12, 'w_entry', (2, 8))
    hook(s['load'][0], 5, 'w_load1', ())
    hook(s['load'][1], 5, 'w_load23', ())
    hook(s['load'][2], 5, 'w_load23', ())
    hook(s['cups'], 9, 'w_cups', (3,))
    hook(s['list'], 10, 'w_list', (2, 6))
    for site, name in s['chk']:
        hook(site, 8, name, (3,))
    for site, name, _ in s['tabs']:
        hook(site, 5 if name == 'w_uefa0' else 10, name, (1,) if name == 'w_uefa0' else (2, 6))
    hook(s['holders_call'], 5, 'w_holders', ())
    hook(s['y96'], 9, 'w_year96', (3,))
    hook(s['y95'], 9, 'w_year95', (3,))
    hook(s['mrec'], 17, 'w_mrec', (3, 12))
    hook(s['pfx'], 9, 'w_pfx', (3,))
    for site, n in ((s['away1'], 8), (s['away2'], 9), (s['away3'], 5), (s['away4'], 7)):
        assert p.get(1, site, n) == p.le.obj_bytes(1)[site:site + n], ('away goals site already patched', hex(site))
    hook(s['away1'], 8, 'w_away1', (3,))            # no away goals in a world from 2021-22 on: played second legs
    hook(s['away2'], 9, 'w_away2', (2,))
    hook(s['away3'], 5, 'w_away3', ())              # and simulated two-legged ties
    hook(s['away4'], 7, 'w_away4', ())
    hook(s['view'], 5, 'w_view', ())
    hook(s['vcup'], 5, 'w_vcup', ())
    hook(s['buy'], 5, 'w_buy', ())
    hook(s['nat'], 12, 'w_nat', (2, 8))
    hook(s['tfile'], 10, 'w_tfile', (2,))
    for k, (label, length, fx) in {'ptr': ('w_ntptr', 10, (2, 6)), 'num': ('w_ntnum', 6, (2,)),
                                   'lim': ('w_ntlim', 7, (3,)), 'tot': ('w_nttot', 7, (3,))}.items():
        for site in s['nt_sites'][k]:
            hook(site, length, label, fx)
    nc = s['nc']                                 # world national competitions
    hook(s['abroad'], 5, 'w_buy', ())             # national call-ups abroad: the world's countries
    hook(nc['wchost'], 10, 'w_hostwc', (2, 6))
    hook(nc['echost'], 10, 'w_hostec', (2, 6))
    hook(nc['ecqdraw'], 5, 'w_ecqdraw', ())
    hook(nc['wcqdraw'], 5, 'w_wcqdraw', ())
    hook(nc['ecfill_call'], 5, 'w_ecfill', ())
    hook(nc['wcfill_call'], 5, 'w_wcfill', ())
    for objn, off in s['short_refs']:            # new nationalities: longer name table and career menu list
        p.retarget(objn, off, 1, labels['NATSHORT'])
    hook(s['nat_ins'][0], 10, 'nat_init', (2, 6))   # 4.0.3: the coach's list per career button (nat_init)
    ci = s['nat_ins'][1]                         # ChangeNationality: `mov eax, [NATPTR]; mov [A0], eax`
    p.remove(1, ci + 2)
    p.remove(1, ci + 6)
    p.put(1, ci, b'\xa1\0\0\0\0\xa3\0\0\0\0')
    p.add_ptr(1, ci + 1, 1, labels['NATPTR'])
    p.add_ptr(1, ci + 6, 2, s['regs']['A0R'])
    p.put(1, s['nat_jns'], b'\x73')                # jns -> jnc, cbw -> xor ah, ah: ordinals up to 255
    p.put(1, s['nat_cbw'], b'\x32\xe4')
    p.put(1, s['nat_wrap'][0], bytes((63 + len(MENU_NATS),)))   # (nat_init sets them for the chosen list)
    p.put(1, s['nat_wrap'][1], bytes((64 + len(MENU_NATS),)))
    SITES['natflag'] = labels['NATFLAG']
    SITES['nat'] = {'PLNAT': s['plnat'], 'WRAPD': (1, s['nat_wrap'][0]), 'WRAPI': (1, s['nat_wrap'][1]),   # (swe.c
                    'NATPTR': (1, labels['NATPTR']), 'NATORD': (1, labels['NATORD']),                 # swe_nat_fix)
                    'NATORD27': (1, labels['NATORD27'])}
    hook(s['tcache'], 5, 'w_tcache', (1,))
    if ns:
        hook(NS['menu_site'], 9, 'w_ns_menu', (3,))
    for site, name, _ in s['pick']:
        hook(site, 5, name, ())
    for site, name in hooks:                     # euro 128 (big worlds only)
        hook(site, 10, name, (2, 6))
    for src_site, src_name, len_site, len_name in saves:   # big worlds: park all 100 cached teams
        hook(src_site, 5, src_name, (1,))
        hook(len_site, 10, len_name, (2,))
    if anybig:
        for ref in s['clist_refs']:
            p.retarget(1, ref, 1, labels['WCLIST'])
    LABELS.clear()
    LABELS.update(labels)
    nasmcave.GLOBAL['W_GT'] = (1, labels['w_gt'])    # (S6a: the modules' W sites; careerworld's call w_gt)
    LABELS['big'] = anybig
    LABELS['year0'] = {w['n']: w['year'] - 1900 for w in worlds}   # (WTAB +42 per world; MC 653: mkthook's MKT_Y0 check)
    LABELS['sites'] = s
    LABELS['end'] = (at + len(code) + 3) & ~3
    return LABELS['end']


TAILS_ASM = '''
w_save_tail:                            ; SaveCareerFile after save_trailer (trailer.SAVE_TAIL)
    pushad
    call w_big
    jz .sel                             ; (4.2 team cache 1b: a 1996-97 career has no W1 block, its file from the stage)
                                        ; the fixed part's 80-record area (tmdFileBuffer, unused in a big world) gets
    mov edi, TMDBUF                     ; the W1 block: the 3 cups + per record its (file, ordinal) word + VAROFF bytes
    mov word [edi], WMARK
    add edi, 2
    mov esi, WCC
    mov ecx, 92
    call w_copy
    mov esi, WCWC
    mov ecx, 92
    call w_copy
    mov esi, WUEFA
    mov ecx, 160
    call w_copy
    mov dword [WI], 0
.rec:
    mov esi, [WI]
    imul esi, esi, 684
    add esi, WTMD
    mov ax, [esi]
    mov [edi], ax
    add edi, 2
    mov ebx, VAROFFS
    mov ecx, VARN
.v:
    movzx eax, word [ebx]
    mov dl, [esi + eax]
    mov [edi], dl
    inc edi
    add ebx, 2
    dec ecx
    jnz .v
    inc dword [WI]
    cmp dword [WI], 128
    jb .rec
    mov esi, WCC + 92                   ; league-phase cups (120 B): their last 28 bytes
    mov ecx, 28
    call w_copy
    mov esi, WCWC + 92
    mov ecx, 28
    call w_copy
    mov dword [TMDBUF + BIGC_AT], 0     ; BIGC: this career uses the big cache (3.3.3; 4.0 / 4.1 exes read it)
    cmp dword [SELBASEV], NEWSEL
    jne .plain
    mov dword [TMDBUF + BIGC_AT], BIGC
.sel:
    cmp dword [SELBASEV], NEWSEL        ; a big-cache career: the file from the stage (its cache is not after the
    jne .plain                          ; fixed part): the fixed part, then the records and the trailer
    mov esi, CAREER
    mov edi, STAGE
    mov ecx, FIXED
    call w_copy
    mov ecx, [D1R]
    sub ecx, FIXED
    jbe .ns
    mov esi, NEWSEL
    call w_copy
.ns:                                    ; CANONICAL form (team cache 1b, design 1.4): the file is what a game-cache
    mov dword [STAGE + 1739Ch], OLDSEL  ; career would write - selTeamsPtr = the game's cache, and every competition
    mov edx, CAREER + 0DB80h            ; dword that is careerTeam - NEWSEL (exact) becomes careerTeam - OLDSEL
    mov ebx, edx                        ; (records are 684 k from the cache: never equal, see w_loadcopy's arithmetic).
    sub edx, NEWSEL                     ; The load (w_loadcopy) maps it back from the saved selTeamsPtr; 3.x exes and
    sub ebx, OLDSEL                     ; external tools read it as an old save
    mov esi, STAGE + 0F77Eh
    mov ecx, 16ABCh - 0F77Eh
.cf:
    cmp [esi], edx
    jne .cn
    mov [esi], ebx
.cn:
    inc esi
    dec ecx
    jnz .cf
    mov dword [A1R], STAGE
.plain:
    popad
w_write:                                ; (4.3 KC50: kc50.py points this jmp at kc_write, the buffer's kit colours)
    jmp WRITEFILE

w_loadcopy:                             ; trailer LOADCOPY: LoadCareerFile read the file into the stage: the fixed part
    pushad                              ; to careerFileBuffer, the records + trailer to the career's cache
    cmp byte [SWSEA], 0                 ; 4.2 team cache 1b (design 1.5): a .CAR is checked IN THE STAGE before memory
    jne .ok                             ; is touched (a .SEA: as before) - its count <= SEL_CAP, the file holds its
    mov byte [TC_LOADERR], 2            ; (1b+: w_lsize found it longer than the stage before LoadFile: not read, the
    cmp byte [TC_LONG], 0               ;  stage holds nothing of it)
    jne .bad
    movzx ebx, word [STAGE + 173AFh]    ; records, and no more than the cache's room after them (before: a long file
    mov byte [TC_LOADERR], 3            ; was cut silently at ROOMV). A refusal: TC_LOADERR, nothing copied,
    cmp ebx, SEL_CAP                    ; load_trailer returns to LoadCareerFile's failure path
    ja .bad
    imul ebx, ebx, 684
    add ebx, FIXED
    mov byte [TC_LOADERR], 1
    cmp [D1R], ebx
    jb .bad
    mov byte [TC_LOADERR], 2
    cmp dword [D1R], FIXED + SEL_ROOM
    ja .bad
    mov byte [TC_LOADERR], 0
.ok:
    mov esi, STAGE
    mov edi, CAREER
    mov ecx, FIXED
    call w_copy
    cmp byte [SWSEA], 0                 ; 4.2 (MC 15/11): a .SEA of a 1996-97 season is world 0, whatever byte a 4.2 /
    je .nsea                            ; 4.1.x save kept from an earlier world career
%if SEAW_ON
    movzx eax, byte [SLTW]              ; S6a (4.3): a world SEASON's .SEA keeps its world - its clubs are that world's
    test eax, eax                       ; (the first record's team file in world w's namespace files, WNSB: disjoint
    jz .nsea                            ; from the 1996-97 files and the historic season packs' - a stale career byte
    cmp eax, WNS_MAX                    ; over a 1996-97 / STAG. STORICHE season fails it)
    ja .w0
    cmp dword [D1R], FIXED              ; (bytes read: no records -> world 0)
    jbe .w0
    movzx ebx, byte [STAGE + FIXED]
    shl eax, 5
    bt [WNSBV + eax], ebx
    jc .nsea
.w0:
%endif
    mov word [SLTW], 0                  ; (+ its balance byte: the table keeps summing to 0)
.nsea:
%if NS_ON
    mov al, [SLTW]                      ; several worlds: the save's namespace again (w_ns_ld ran before this copy,
    call W_NS_SET                       ; on the previous career's world byte)
%endif
    call w_setbase
    mov eax, [SELBASEV]                 ; the fixed part holds selTeamsPtr (careerFileBuffer + 0x1739C) as an absolute
    mov [SELPTR], eax                   ; address: a save of another layout / obj2 base (3.3.x on 4.0) points elsewhere;
    mov edx, [STAGE + 1739Ch]           ; the competitions (careerFileBuffer + 0xF77E .. + 0x16ABC: the 5 buffers of
    mov esi, CAREER + 0F77Eh            ; ProcessCareerFile's arrayOfPointers) keep each club as an offset from it:
    mov ecx, 16ABCh - 0F77Eh            ; careerTeam's (the player's club) is negative and moves with the cache ->
.ct:                                    ; any dword that the save's selTeamsPtr turns into careerTeam
    mov eax, [esi]                      ; = careerTeam - the cache now. 4.2 rc3 (MC 21/11, Saric's STK84.CAR): EXACT
    cmp eax, CT_OLD                     ; matches first, whatever address DOS gave obj2 when the save was written:
    je .cr                              ; careerTeam - g_selectedTeams (3.x, game-cache 4.x, 4.2's canonical form) and
%assign CTI 0                           ; careerTeam - the big cache of the shipped 4.x layouts
%rep CT_BIGN
    cmp eax, CT_BIG %+ CTI
    je .cr
%assign CTI CTI + 1
%endrep
    add eax, edx                        ; then the old test (same page offset, obj2 bases at most 1 MB apart; no cached
    sub eax, CAREER + 0DB80h            ; record's offset is one). It assumed obj2 page-aligned: Saric's DOSBox had it
    test eax, 0FFFh                     ; at 0x2CEEB6, the 3 careerTeam refs stayed unrelocated on the big cache ->
    jnz .cn                             ; team 0 -> FindTeamInCache's int 3 at obj1+0x17064
    add eax, 100000h
    cmp eax, 200000h
    jae .cn
.cr:
    mov eax, CAREER + 0DB80h
    sub eax, [SELBASEV]
    mov [esi], eax
.cn:
    inc esi
    dec ecx
    jnz .ct
    mov ecx, [D1R]                      ; (bytes read)
    sub ecx, FIXED
    jbe .x
    cmp ecx, [ROOMV]
    jbe .c
    mov ecx, [ROOMV]
.c:
    mov esi, STAGE + FIXED
    mov edi, [SELBASEV]
    call w_copy
.x:
    popad
    ret
.bad:
    popad
    ret

w_setbase:                              ; 4.2 (team cache 1b, MC 16/11): a loaded career's cache is the big one, for
    mov dword [SELBASEV], NEWSEL        ; every world (BIGC / UPGRADE_N no longer decide: the 3.3.3 upgrade path is the
    mov dword [ROOMV], SEL_ROOM         ; only one); a .SEA (SWSEA, a 1996-97 season, not a career) keeps the game's
    cmp byte [SWSEA], 0
    je .r
    mov dword [SELBASEV], OLDSEL
    mov dword [ROOMV], OLDROOM
.r:
    ret

w_switch:                               ; InitCareer's start (w_entry): 4.2 (team cache 1b, MC 16/11) every new career
    mov dword [SELBASEV], NEWSEL        ; takes the big cache before any team is loaded, whatever its world
    mov dword [ROOMV], SEL_ROOM
    mov dword [SELPTR], NEWSEL
    ret

w_pcf:                                  ; ProcessCareerFile's `mov selTeamsPtr, offset g_selectedTeams`: the career's
    push eax                            ; cache (w_loadcopy put its records there)
    mov eax, [SELBASEV]
    mov [SELPTR], eax
    pop eax
    ret

w_cmenu:                                ; CareerMenu's first instruction (mov ax, currentTick): back in a career
    push eax                            ; (continue, new, load) the career's cache again
    mov eax, [SELBASEV]
    mov [SELPTR], eax
    pop eax
    mov ax, [CTICK]
    ret

w_mmi:                                  ; SWOSMainMenuInit's first call (after `mov currentTeamNumber, -1`, which SWOS++
    mov dword [SELPTR], OLDSEL          ; patches: 4.0.5): every other mode uses the game's cache (DIY / preset files
    jmp MMIX                            ; are the memory after competitionFileBuffer); then the call's own target

W_CUPS: dd WCC, WCWC, WUEFA               ; (w_cupnames' destinations; before it: no forward size)
w_cupnames:                             ; 4.0.1: the 3 cups' name offsets (long, short: dd at 5 + header length, relative
    pushad                              ; to the strings' base) from this exe's own structs (the world record's, as a new
    call w_rec                          ; career copies them), not the save's: a save keeps them from the exe that wrote
    jz .r                               ; it, and the string table moves between builds (Davide's 4.0 PHILA on 4.0.1
    xor ecx, ecx                        ; showed the European finals of the season end under a team order list)
.c: mov esi, [ebx + ecx * 4]
    test esi, esi
    jz .n
    mov edi, [W_CUPS + ecx * 4]
    movzx eax, byte [esi + 5]
    cmp al, [edi + 5]                   ; (the same header: else the save's cup is not this one, left as it is)
    jne .n
    mov edx, [esi + eax + 5]
    mov [edi + eax + 5], edx
    mov edx, [esi + eax + 9]
    mov [edi + eax + 9], edx
.n: inc ecx
    cmp ecx, 3
    jb .c
.r: popad
    ret

w_chg:                                  ; edi = a W1 (cup TMD) record just rebuilt from its team file: every entry of the CPU
    pushad                              ; squads' change list (careerForeignMarketPlayers: dw team, db place, db ext, 38 B)
    movzx ecx, word [NFM2]              ; for its team word put on its place, in list order (cseg_243BD's rule: the last
    test ecx, ecx                       ; entry of a place wins). GetTeamPointer finds these clubs in the TMD buffer and
    jz .r                               ; skips cseg_243BD, and the W1 block keeps only VAROFF bytes: without this a player
    cmp ecx, CL_MAX                     ; bought from a cup club came back to it at every load (Pape Gueye at Villarreal)
    jbe .c                              ; and the replacement was lost
    mov ecx, CL_MAX
.c: mov esi, CFMP
    mov ax, [edi]
.e: cmp [esi], ax
    jne .n
    movzx ebx, byte [esi + 2]
    cmp ebx, 16                         ; (a place past the 16: never applied, as xleft drops such entries)
    jae .n
                                        ; (no duplicate guard - MC 29/11 final: R + the dup draw (mkthook.c) handle every
                                        ;  dup R makes; the game's own "replacement already in the 16" stays, as cseg_243BD
                                        ;  and VISUALIZZA MONDO show it - a guard skipped it and put back the sold player)
    imul ebx, ebx, 38
    lea ebx, [edi + ebx + 76]
    xor edx, edx
.b: mov al, [esi + edx + 4]
    mov [ebx + edx], al
    inc edx
    cmp edx, 38
    jb .b
    mov ax, [edi]                       ; (the copy's al: the team word again)
.n: add esi, 42
    dec ecx
    jnz .e
.r: popad
    ret
w_load_tail:                            ; LoadCareerFile after load_trailer (trailer.LOAD_TAIL)
    call w_big
    jnz .w
    jmp PROCESS
.w:
    pushad
    mov esi, TMDBUF
    cmp word [esi], WMARK
    jne .x
    add esi, 2
    mov edi, WCC
    mov ecx, 92
    call w_copy
    mov edi, WCWC
    mov ecx, 92
    call w_copy
    mov edi, WUEFA
    mov ecx, 160
    call w_copy
    mov [WPTR], esi
    call w_cupnames
    xor ecx, ecx                        ; 4.1: the record count (careerFileBuffer's word) is at most the W1 records
.g:                                     ; present: 128 at most, up to the first empty one (pair 0 and byte 4 - the
    cmp ecx, 128                        ; status, 1 in every record - 0). Francesco's ISCHIA 06/11 saved 6445h with
    jae .gd                             ; records 48+ empty: the walk went past the block -> data\\team.255 -> exit
    cmp cx, [CFB]
    jae .gd
    cmp word [esi], 0
    jne .g1
    cmp byte [esi + 2], 0
    je .gd
.g1:
    add esi, 2 + VARN
    inc ecx
    jmp .g
.gd:
    mov [CFB], cx
    mov dword [WI], 0
.rec:                                   ; every record from its TEAM file + the saved bytes
    movzx eax, word [CFB]
    cmp [WI], eax
    jae .tails
    mov esi, [WPTR]
    movzx eax, word [esi]
    mov [WPAIR], eax
    mov [D0R], eax
    call LOADTEAM                       ; D0 = country file (low byte): data\\team.nnn -> teamFileBuffer, division
    mov esi, TEAMBUF + 2                ; numbers from this save's someLeaguesTable, global numbers set
    mov ecx, 94
.s:
    mov ax, [esi]
    cmp ax, [WPAIR]
    je .f
    add esi, 684
    dec ecx
    jnz .s
    jmp .n                              ; not in its file (cannot happen with an unchanged world)
.f:
    mov edi, [WI]
    imul edi, edi, 684
    add edi, WTMD
    push edi
    mov ecx, 684
    call w_copy
    pop edi
    call w_chg                          ; 4.3 (Tally BARI.CAR 29/11): the CPU squads' change list onto it, before the saved bytes
    mov esi, [WPTR]
    add esi, 2
    mov ebx, VAROFFS
    mov ecx, VARN
.v:
    movzx eax, word [ebx]
    mov dl, [esi]
    mov [edi + eax], dl
    inc esi
    add ebx, 2
    dec ecx
    jnz .v
.n:
    add dword [WPTR], 2 + VARN
    inc dword [WI]
    jmp .rec
.tails:                                 ; league-phase cups (120 B): their last 28 bytes after the 128 records
    mov esi, TMDBUF + 2 + 92 + 92 + 160 + 128 * (2 + VARN)
    mov edi, WCC + 92
    mov ecx, 28
    call w_copy
    mov edi, WCWC + 92
    mov ecx, 28
    call w_copy
.x:
    mov word [TEAMSLOADED], 0           ; teamFileBuffer holds another file now: force a reload
    popad
    jmp PROCESS

%ifdef DIAG
diag_install:                           ; DPMI: protected-mode int 3 and int 8 (timer watchdog) handlers, once
    cmp byte [DGDONE], 0
    jne .r
    mov byte [DGDONE], 1
    pushad
    mov [DGDS], ds
    mov ax, 0204h
    mov bl, 8
    int 31h
    mov [OLD8], edx
    mov [OLD8 + 4], cx
    mov ax, 0205h
    mov bl, 8
    mov cx, cs
    mov edx, diag8
    int 31h
    mov ax, 0205h
    mov bl, 3
    mov cx, cs
    mov edx, diag3
    int 31h
    popad
.r:
    ret

diag3:
    pushad
    push ds
    push es
    mov ax, [cs:DGDS]
    mov ds, ax
    mov es, ax
    mov eax, [esp + 40]
    mov byte [DGEIP + 8], 3
    call diag_dump
    pop es
    pop ds
    popad
    iretd

diag8:
    pushad
    push ds
    push es
    mov ax, [cs:DGDS]
    mov ds, ax
    mov es, ax
    cmp byte [DG_ARMED], 0
    je .c
    inc dword [DG_TICKS]
    cmp dword [DG_TICKS], DIAG_TICKS    ; (364: ~20 s after the season end started; env DIAG_TICKS)
    jne .c
    mov eax, [esp + 40]
    mov byte [DGEIP + 8], 8
    call diag_dump
.c:
    pop es
    pop ds
    popad
    jmp far [cs:OLD8]

diag_dump:                              ; eax = interrupted EIP -> DIAG.BIN
    mov [DGEIP], eax
    mov dword [DGEIP + 4], diag3
    mov ah, 3Ch
    xor ecx, ecx
    mov edx, DGNAME
    int 21h
    jc .r
    movzx ebx, ax
    mov esi, DGBLK
.b:
    mov edx, [esi]
    test edx, edx
    jz .c
    mov ecx, [esi + 4]
    mov ah, 40h
    push esi
    push ebx
    int 21h
    pop ebx
    pop esi
    add esi, 8
    jmp .b
.c:
    mov ah, 3Eh
    int 21h
.r:
    ret

align 4
OLD8: dd 0, 0
DGDS: dd 0
DGDONE: dd 0
DGEIP: dd 0, 0, 0
DGBLK: dd DGEIP, 12, DREGS, 32, AREGS, 28, CFB, 2, HOLDREG, 0C0h, WCC, 2C0h, 0, 0
DGNAME: db "DIAG.BIN", 0
%endif
align 4
WI: dd 0
WPTR: dd 0
WPAIR: dd 0
VAROFFS: VAROFF_WORDS

sw_pick:                                ; SeasonMenu's picker call (after CONTINUA: the game in memory is given up; swe's
    mov dword [SELBASEV], OLDSEL        ; swe_sea_tramp chains in front): a SEASON uses the game's team cache. A
    mov dword [ROOMV], OLDROOM          ; big-cache career (big world, or upgraded) left SELBASEV on the big one: the
    mov dword [SELPTR], OLDSEL          ; picker's and the season's teams went there and a world-0 .SEA (plain save)
    jmp SW_PICK_NEXT                    ; wrote the empty game's cache - reload: FindTeamInCache int 3. (A fresh start
                                        ; has these values; the picker keeps its choice in the cache: reset before it.)

sw_init:                                ; SeasonMenu's `call InitNewSeason` (4.2, MC 15/11): a SEASON is world 0. After a
    cmp byte [SLTW], 0                  ; world career someLeaguesTable still holds that world: its byte and the division
    je .go                              ; deltas of its clubs (worlds reuse global numbers 0..), which only InitCareer
    push ecx                            ; clears - with the byte alone set to 0 the season traps (0x17064). The whole
    push edi                            ; table cleared, as a fresh start has it (a 1996-97 game, byte 0: unchanged).
    mov edi, SLTB                       ; (byte loop: no string instructions, ES may differ from DS; leaguesTableCopy
    mov ecx, SLT_N                      ; not touched: outside a career season end it is UnpackMenu's buffer)
.z: mov byte [edi], 0
    inc edi
    dec ecx
    jnz .z
    pop edi
    pop ecx
.go:
%if SEAW_ON
    cmp byte [SWW], 0                   ; S6a (4.3): a world SEASON - the picker showed world SWW's lists (swe.c
    je .n                               ; s6sea.c s6_sea_pre) and the path left its namespace (a STAG. STORICHE pack from the
    push eax                            ; same picker leaves the base one: world 0). The world byte + its balance byte
    mov al, [SWW]                       ; (the tables sum to 0) in someLeaguesTable, as InitCareer's w_load1 - not
    cmp al, [WCURV]                     ; leaguesTableCopy (UnpackMenu's buffer outside a career season end) -
    jne .w0                             ; before InitNewSeason: its national cup draws / byes read it (lib97 WORLDB,
    mov [SLTW], al                      ; historic DRAW_W)
    neg al
    mov [SLTW + 1], al
.w0:
    pop eax
.n:
%endif
    jmp SW_INIT_NEXT

sw_load:                                ; LoadOldCompetitionMenu's .SEA `call j_LoadCareerFile`: w_loadcopy sees SWSEA
    mov byte [SWSEA], 1
    call SW_LOAD_NEXT
    mov byte [SWSEA], 0                 ; (mov keeps LoadCareerFile's ZF: the caller's jnz)
    ret
SWSEA: db 0
TC_LONG: db 0

w_lsize:                                ; trailer LSIZE (4.2 team cache 1b+, MC 16/11): before LoadCareerFile's LoadFile,
    pushad                              ; a .CAR (not a .SEA) longer than the stage (FIXED + SEL_ROOM) -> TC_LONG, CF:
    mov byte [TC_LONG], 0               ; it is not read (it would run past the stage into B_UQ). The size from DOS
    cmp byte [SWSEA], 0                 ; (open, seek to the end, close); a failed open: as before (LoadFile's path)
    jne .no
    mov edx, [A0R]
    mov ax, 3D00h
    int 21h
    jc .no
    movzx ebx, ax
    mov ax, 4202h
    xor ecx, ecx
    xor edx, edx
    int 21h
    setc cl
    movzx eax, ax
    shl edx, 16
    or edx, eax
    mov esi, edx
    mov ah, 3Eh
    int 21h
    test cl, cl
    jnz .no
    cmp esi, FIXED + SEL_ROOM
    jbe .no
    mov byte [TC_LONG], 1
    popad
    stc
    ret
.no:
    popad
    clc
    ret
'''


def sel_sites(p, d0):
    """The team cache g_selectedTeams (D0 - 68400: the pseudo registers follow it), selTeamsPtr and the three hook
    sites of the cache switch: ProcessCareerFile `mov selTeamsPtr, offset g_selectedTeams` (10 B), CareerMenu `mov ax,
    currentTick` (6 B), SWOSMainMenuInit `mov currentTeamNumber, -1` (9 B); 'fix' = their fixup offsets.
    (world-2025-26 4cb687b)"""
    d1 = p.le.obj_bytes(1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    old = d0 - 68400
    m = _one(rb'\xc7\x05(.{4})' + pk(old), d1, 'ProcessCareerFile selTeamsPtr')
    selptr, pcf = struct.unpack('<I', m.group(1))[0], m.start()
    ms = [m for m in re.finditer(rb'\x66\xa1(.{4})\x66\xa3(.{4})\x66\xc7\x05(.{4})\x00\x00\xc7\x05', d1, re.S)
          if d1.find(b'\x66\xc7\x05' + struct.pack('<I', d0) + b'\x0a\x00', m.end(), m.end() + 0x80) > 0]
    assert len(ms) == 3, ('competition / season / career menus (seed, ..., mov word [D0], 10: continue)', len(ms))
    m = ms[2]                                    # (in code order: CareerMenu is the third one, every language)
    assert m.group(2) == m.group(3), 'CareerMenu seed'
    ctick, cmenu = struct.unpack('<I', m.group(1))[0], m.start()
    m = _one(rb'\xe8(.{4})\x75\x01\xc3\xcc\xe8.{4}\xe8.{4}\xcc', d1, 'VerifyTeamLoaded')   # call FindTeamInCache
    ftic = m.start() + 5 + struct.unpack('<i', m.group(1))[0]
    assert d1[ftic:ftic + 2] == b'\x66\xa1', d1[ftic:ftic + 8].hex()            # mov ax, currentTeamNumber
    ctn = struct.unpack_from('<I', d1, ftic + 2)[0]
    m = _one(rb'\x66\xc7\x05' + pk(ctn) + rb'\xff\xff\xe8.{4}\xe8.{4}\xeb\x00', d1, 'SWOSMainMenuInit')
    mmi = m.start()
    return {'old': old, 'selptr': selptr, 'ctick': ctick, 'ctn': ctn, 'pcf': pcf, 'cmenu': cmenu, 'mmi': mmi,
            'fix': {pcf: (pcf + 2, pcf + 6), cmenu: (cmenu + 2,), mmi: (mmi + 3,)}}


def sea_sites(p, regs):
    """4.2 (MC 15/11): SeasonMenu's `mov word [D1], ax; call InitNewSeason; mov [A6], offset contestMenu` (after
    `mov word [D0], 3; call CareerInitVars`) and LoadOldCompetitionMenu's .SEA load `push [A0]; call j_LoadCareerFile;
    pop [A0]; jnz` (j_: a jmp to LoadCareerFile, which the .CAR branch right after calls directly). obj1 call offsets."""
    d1 = p.le.obj_bytes(1)
    d0, a0, a6 = regs['D0R'], regs['A0R'], regs['A6R']
    pk = lambda x: re.escape(struct.pack('<I', x))
    tgt = lambda c: c + 5 + struct.unpack_from('<i', d1, c + 1)[0]
    ini = [m.start(1) - 1 for m in re.finditer(rb'\x66\xa3' + pk(d0 + 4) + rb'\xe8(.{4})\xc7\x05' + pk(a6), d1, re.S)
           if d1.rfind(b'\x66\xc7\x05' + struct.pack('<I', d0) + b'\x03\x00\xe8', m.start() - 0x30, m.start()) >= 0]
    calls = [(m.start() + 6, tgt(m.start() + 6)) for m in re.finditer(
        rb'\xff\x35' + pk(a0) + rb'\xe8.{4}\x8f\x05' + pk(a0) + rb'(\x75|\x0f\x85)', d1, re.S)]
    ld = [c for c, t in calls if d1[t] == 0xE9 and any(0 < c2 - c < 0x40 and t2 == tgt(t) for c2, t2 in calls)]
    assert len(ini) == 1 and len(ld) == 1, ('SeasonMenu InitNewSeason / .SEA load sites', ini, ld)
    return {'init': ini[0], 'load': ld[0]}


def patch_tails(p, at, nasmcave):
    """Big worlds: the save / load tails of the .CAR trailer ('W1' block after C7). Call after trailer.patch(tails=True).
    Returns the cave end."""
    import trailer
    t, s = trailer.INFO, LABELS['sites']
    orig = p.le.obj_bytes(1)
    # GetTeamPointer: call FindTeamInCache; jz; call SearchTeamInTmdFile; jz; mov ax,[D0]; mov [D2],ax; call LoadTeamFile;
    # mov [A0], offset teamFileBuffer + 2
    D0, A0 = s['regs']['D0R'], s['regs']['A0R']
    pk = lambda x: re.escape(struct.pack('<I', x))
    m = _one(rb'\x66\xa1' + pk(D0) + rb'\x66\xa3.{4}\xe8(.{4})\xc7\x05' + pk(A0), orig, 'GetTeamPointer')
    # 4.3 (Tally BARI.CAR 29/11): the CPU squads' change list (AddCareerPoolPlayer: `add word [numForeignMarketPlayers2], 1;
    # add word [..], 1; mov byte [..], 0FFh; ret`, its list base the `mov dword [A6], careerForeignMarketPlayers` before it)
    cl = [x for x in re.finditer(rb'\x66\x83\x05(....)\x01\x66\x83\x05(....)\x01\xc6\x05....\xff\xc3', orig, re.S)]
    assert len(cl) == 1, ('AddCareerPoolPlayer', len(cl))
    k = orig.rfind(b'\xc7\x05' + struct.pack('<I', A0 + 24), cl[0].start() - 0xc0, cl[0].start())
    assert k > 0, 'careerForeignMarketPlayers'
    nfm2, cfmp = struct.unpack('<I', cl[0].group(1))[0], struct.unpack_from('<I', orig, k + 6)[0]
    LABELS['nfm2'], LABELS['cfmp'] = nfm2, cfmp           # (obj2: mkthook.load_patch's R, mktload.c mkt_prevslot)
    load_team = m.end() - 6 + struct.unpack('<i', m.group(1))[0]
    team_buf = p.target(1, m.end())
    sym = {'WRITEFILE': t['WRITEFILE'], 'PROCESS': t['PROCESS'], 'NUMSEL': t['NUMSEL'], 'CAREER': t['CAREER'],
           'D1R': t['D1'], 'TBLOCK': t['BLOCK'], 'FIXED': t['FIXED'], 'ROOM': t['ROOM'], 'TMARK': t['MARK'],
           'WBLOCK': (0, WBLOCK), 'WMARK': (0, WMARK), 'VARN': (0, len(VAROFF)),
           'VAROFF_WORDS': (0, 'dw ' + ', '.join(map(str, VAROFF))),
           'TMDBUF': (2, s['tmd']), 'CFB': (2, s['cfb']), 'D0R': (2, D0), 'LOADTEAM': (1, load_team),
           'TEAMBUF': (team_buf[0], team_buf[1] - 2), 'TEAMSLOADED': (2, s['teamsloaded']),
           'w_big': (1, LABELS['w_big']), 'w_copy': (1, LABELS['w_copy']), 'w_dcopy': (1, LABELS['w_dcopy']),
           'w_rec': (1, LABELS['w_rec']),                  # (w_cupnames: the world record's own cup structs)
           'NFM2': (2, nfm2), 'CFMP': (2, cfmp), 'CL_MAX': (0, 352)}   # (w_chg: the list's 160h entries)
    b = BSS[0]
    hs = sel_sites(p, D0)
    mmc = hs['mmi'] + 9                          # (SWOSMainMenuInit's `call` after the 9-byte mov: SWOS++ leaves it)
    assert orig[mmc] == 0xe8, orig[mmc:mmc + 5].hex()
    sym['MMIX'] = (1, mmc + 5 + struct.unpack_from('<i', orig, mmc + 1)[0])
    LABELS['wtmd'] = (2, b + B_TMD)                 # (A2: mkthook.sweep_sites - the W1 records into the market's sweep)
    sym.update({'WTMD': (2, b + B_TMD), 'WCC': (2, b + B_CUPS), 'WCWC': (2, b + B_CUPS + 160),
                'WUEFA': (2, b + B_CUPS + 320), 'STAGE': (2, b + B_STAGE), 'NEWSEL': (2, b + B_SEL), 'UQBUF': (2, b + B_UQ),
                'SEL_ROOM': (0, SEL_ROOM), 'SEL_CAP': (0, SEL_CAP), 'A1R': (2, A0 + 4), 'A0R': (2, A0), 'OLDSEL': (2, hs['old']), 'OLDROOM': (0, 68400),
                'SELPTR': (2, hs['selptr']), 'CTICK': (2, hs['ctick']), 'CTN': (2, hs['ctn']),
                'SELBASEV': (1, t['selbasev']), 'ROOMV': (1, t['roomv']), 'TC_LOADERR': (1, t['tc_loaderr']), 'WSEL': (1, LABELS['WSEL']),
                'WMAP': (1, LABELS['WMAP']), 'WTAB': (1, LABELS['WTAB']), 'REC': (0, REC),
                'BIGC': (0, BIGC), 'BIGC_AT': (0, BIGC_AT), 'UPGRADE_N': (0, UPGRADE_N)})
    # 4.2 rc3 (MC 21/11): careerTeam's offset as the competitions keep it, exact per layout (w_loadcopy .ct): from the
    # game's cache (the same in every exe: both are the game's obj2 variables) and from the big cache of each shipped
    # 4.x layout (obj2+0x131000 in every 4.x release build log) plus this build's
    ct = t['CAREER'][1] + 0xDB80
    assert t['CAREER'][0] == 2 and hs['old'] - ct == 0x9831, (t['CAREER'], hex(hs['old']))
    sym['CT_OLD'] = (0, (ct - hs['old']) & 0xFFFFFFFF)
    bigs = sorted({0x131000, b + B_SEL})
    sym['CT_BIGN'] = (0, len(bigs))
    for i, nb in enumerate(bigs):
        sym[f'CT_BIG{i}'] = (0, (ct - nb) & 0xFFFFFFFF)
    sym['W_LPW'] = (1, LABELS['w_lpw']) if 'w_lpw' in LABELS else (0, 0)
    sym['LPW_ON'] = (0, int('w_lpw' in LABELS))
    sym['NS_ON'] = (0, int('w_ns_set' in LABELS))
    sym['W_NS_SET'] = (1, LABELS['w_ns_set']) if 'w_ns_set' in LABELS else (0, 0)
    sym['SLTW'] = (s['slt'][0], s['slt'][1] + WORLD_BYTE)
    sea = sea_sites(p, s['regs'])
    import bigtables                             # (the live table: bigtables' moved copy, limit_all() bytes, else the game's 2000)
    sym['SLTB'], sym['SLT_N'] = s['slt'], (0, bigtables.limit_all() if bigtables.MOVED else 2000)
    import historic                              # (the season selector's picker call: historic.patch found it, swe chains later)
    sea['pick'] = historic.CALLS[1]
    sym['SW_INIT_NEXT'], sym['SW_LOAD_NEXT'] = p.call_target(1, sea['init']), p.call_target(1, sea['load'])
    sym['SW_PICK_NEXT'] = p.call_target(1, sea['pick'])
    sym['WCURV'] = (1, LABELS['WCUR']) if 'WCUR' in LABELS else (0, 0)
    sym['WNSBV'] = (1, LABELS['WNSB']) if 'WNSB' in LABELS else (0, 0)
    import swreg                                 # (S6a: world SEASONs - the picker's world, W_SEAW, s6sea.c sets it)
    sym['SEAW_ON'] = (0, int(swreg.SEASON_WORLDS and 'W_SEAW' in LABELS and 'WCUR' in LABELS))
    sym['SWW'] = (1, LABELS['W_SEAW']) if 'W_SEAW' in LABELS else (0, 0)
    sym['WNS_MAX'] = (0, NS.get('maxw', 0))
    src = TAILS_ASM
    if os.environ.get('DIAG'):                   # diagnostic build: int 3 handler writes DIAG.BIN
        src = f"%define DIAG\n%define DIAG_TICKS {int(os.environ.get('DIAG_TICKS', 364))}\n" + nasmcave.sub(src, '.w:\n    pushad\n    mov esi, TMDBUF', '.w:\n    ' + ('times 5 nop' if os.environ.get('DIAG_NOINST') else 'call diag_install') + '\n    pushad\n    mov esi, TMDBUF')   # (DIAG_NOINST: the same layout, no handlers)
        sym.update({'DREGS': (2, D0 - 0), 'AREGS': (2, A0), 'HOLDREG': (2, s['hold'][0][0] - 0x10),
                    'DG_TICKS': (1, LABELS['DG_TICKS']), 'DG_ARMED': (1, LABELS['DG_ARMED'])})
    code, fix = nasmcave.assemble(src, at, sym)
    labels = nasmcave.labels(src, at, sym)
    p.put(1, at, code)
    for off, tobj, toff in fix:
        p.add_ptr(1, at + off, tobj, toff)
    save_dd, load_dd = t['tails']
    p.retarget(1, save_dd, 1, labels['w_save_tail'])
    p.retarget(1, load_dd, 1, labels['w_load_tail'])
    p.retarget(1, t['loadcopy'], 1, labels['w_loadcopy'])    # (.CAR read into the stage, then spread: 3.3.3)
    p.retarget(1, t['lsize'], 1, labels['w_lsize'])          # (1b+: a .CAR longer than the stage not read)
    LABELS['tails'] = {k: labels[k] for k in ('w_loadcopy', 'w_save_tail', 'w_load_tail', 'w_write', 'w_setbase', 'w_switch', 'SWSEA', 'w_lsize', 'TC_LONG')}   # (hosttest:
    LABELS['tsym'] = {k: sym[k] for k in ('STAGE', 'NEWSEL', 'OLDSEL', 'CAREER', 'D1R', 'A1R', 'TC_LOADERR', 'WRITEFILE', 'WSAVE', 'SVMEM',   # test_tc1b)
                                          'SELBASEV', 'ROOMV', 'SELPTR', 'FIXED', 'SEL_ROOM', 'SEL_CAP', 'UQBUF') if k in sym}
    assert p.target(1, t['load_a1']) == t['CAREER'], p.target(1, t['load_a1'])
    p.retarget(1, t['load_a1'], 2, b + B_STAGE)
    for at_, n_, stub in ((hs['pcf'], 10, 'w_pcf'), (hs['cmenu'], 6, 'w_cmenu')):
        for fo in hs['fix'][at_]:
            p.remove(1, fo)
        p.put(1, at_, b'\xe8' + struct.pack('<i', labels[stub] - (at_ + 5)) + b'\x90' * (n_ - 5))
    assert bytes(p.get(1, mmc, 5)) == orig[mmc:mmc + 5], 'another module patched SWOSMainMenuInit\'s first call'
    p.put(1, mmc, b'\xe8' + struct.pack('<i', labels['w_mmi'] - (mmc + 5)))   # (the mov stays the game's / SWOS++'s)
    p.retarget(1, LABELS['w_switch_dd'], 1, labels['w_switch'])
    for k, stub in (('pick', 'sw_pick'), ('init', 'sw_init'), ('load', 'sw_load')):   # (4.2: a SEASON / .SEA is world 0)
        p.branch(1, sea[k], 0xE8, 1, labels[stub])
    print(f"exe: SEASON world 0: SeasonMenu picker obj1+{sea['pick']:#x} -> sw_pick, InitNewSeason obj1+{sea['init']:#x} -> sw_init ({sym['SLT_N'][1]} B table), .SEA load obj1+{sea['load']:#x} -> sw_load")
    print(f'exe: big world: team cache of {SEL_CAP} (saves budgeted by trailer.py: tcache TC_CAP) at obj2+{b + B_SEL:#x} (stage obj2+{b + B_STAGE:#x}, mark BIGC)')
    print(f'exe: big world .CAR block W1 ({WBLOCK} B, in the 80-record area) @ obj1+{at:#x}, records moved to obj2+{b:#x}')
    return (at + len(code) + 3) & ~3


def late(p, at, nasmcave):
    """After arg97.late: in a world the season end skips the 1996-97 qualifier simulations (arg_agg -> sa_qualify:
    South America, CAF, Asia, CONCACAF, Argentina) and calls cseg_92D55 directly. Those simulations read
    someLeaguesTable at the global numbers of their clubs, which a world's clubs reuse (bases 0..): after the world's
    promotions a simulated division has the wrong club count and cseg_3283C traps (seen: euro 128 test, season 2 end,
    after PARAGUAY). Returns the cave end."""
    orig = p.le.obj_bytes(1)
    d1 = bytes(p.get(1, 0, len(orig)))
    site = [i for i in range(len(orig) - 24) if orig[i] == 0xe8 and orig[i + 5] == 0xe8 and orig[i + 10] == 0xe8
            and orig[i + 15:i + 18] == b'\x66\xc7\x05' and orig[i + 22:i + 24] == b'\x00\x00'
            and orig[i + 24:i + 26] == b'\x66\xa1']
    tgt = lambda d, i: i + 5 + struct.unpack_from('<i', d, i + 1)[0]
    site = [i for i in site if 0 < tgt(orig, i + 5) - tgt(orig, i) < 0x1000 and 0 < tgt(orig, i + 10) - tgt(orig, i + 5) < 0x1000]
    assert len(site) == 1, site
    site = site[0]
    c92d55, cur = tgt(orig, site), tgt(d1, site)
    assert cur != c92d55, 'sacups / arg97 not applied yet'
    # cseg_92D55 ends the Champions Cup as the 1996-97 group cup (type 2): played -> cseg_89B5C, simulated ->
    # cseg_3ADAE (whose cseg_320A3 reads the club count at byte 15). A world's Champions Cup is a knockout (type 1)
    # like the CWC: cseg_9307A uses cseg_45B51 / cseg_3ACAB. The winner readers (cseg_92F1C / cseg_93241) are alike.
    c9307a = tgt(orig, site + 5)

    def calls(at, n):
        out, i = [], at
        while len(out) < n:
            if orig[i] == 0xe8:
                out.append((i, tgt(orig, i)))
                i += 5
            else:
                i += 1
            assert i < at + 0x200
        return out
    c9339d = tgt(orig, site + 10)
    cc, cw, cu = calls(c92d55, 6), calls(c9307a, 6), calls(c9339d, 6)
    assert [t for _, t in cc[:2]] == [t for _, t in cw[:2]] and cc[4][1] == cw[4][1], (cc, cw)
    assert [t for _, t in cu] == [t for _, t in cw[:2]] + [cw[2][1], cu[3][1], cw[4][1], cw[5][1]], (cu, cw)
    play_site, sim_site = cc[2][0], cc[5][0]
    assert tgt(d1, play_site) == cc[2][1] and tgt(d1, sim_site) == cc[5][1], 'cseg_92D55 calls already hooked'
    import sacups
    a4r = sacups.regs(orig)['A4']
    # A world's cup is a knockout (type 1, 1984-85) or a league phase + knockout (type 2, 2025-26: lp36): the cup's
    # struct (A4 = its copy) says which play-out / simulation the season end runs, for the three cups alike.
    src = '''
w_cc_play:                              ; cseg_92D55 / 9307A / 9339D: the player's cup -> play-out by its type in a world
    push ebx
    call w_rec
    pop ebx
    jz .n
    mov eax, [A4R]
    cmp byte [eax + 1], 2
    je .n
    jmp KO_PLAY
.n:
    jmp GROUP_PLAY

w_ko_play:                              ; (CWC / UEFA Cup: the 1996-97 world and type-1 cups keep the knockout)
    push ebx
    call w_rec
    pop ebx
    jz .k
    mov eax, [A4R]
    cmp byte [eax + 1], 2
    je w_cc_play.n
.k:
    jmp KO_PLAY

w_cc_sim:                               ; the same for a simulated cup
    push ebx
    call w_rec
    pop ebx
    jz .n
    mov eax, [A4R]
    cmp byte [eax + 1], 2
    je .n
    jmp KO_SIM
.n:
    jmp GROUP_SIM

w_ko_sim:
    push ebx
    call w_rec
    pop ebx
    jz .k
    mov eax, [A4R]
    cmp byte [eax + 1], 2
    je w_cc_sim.n
.k:
    jmp KO_SIM

w_season_end:                           ; replaces `call arg_agg` (-> sa_qualify -> cseg_92D55) at the season end
    push ebx
    call w_rec
    pop ebx
    jz .n
    jmp C92D55
.n:
    jmp CUR
'''
    import mkseason
    lpw = bool(mkseason.league_phase_worlds())   # (QUAL_ASM: ~40 fixups; only builds with a league-phase world, so
    if lpw:                                       # the harness still has room for its page in the others)
        src += QUAL_ASM
    sym = {'w_rec': (1, LABELS['w_rec']), 'C92D55': (1, c92d55), 'CUR': (1, cur), 'KO_PLAY': (1, cw[2][1]),
           'GROUP_PLAY': (1, cc[2][1]), 'KO_SIM': (1, cw[5][1]), 'GROUP_SIM': (1, cc[5][1]), 'A4R': (2, a4r)}
    if lpw:
        sym.update({k: v for k, v in _qual_sites(orig, p).items() if not k.startswith('call_')})
    code, fix = nasmcave.assemble(src, at, sym)
    lab = nasmcave.labels(src, at, sym)
    p.put(1, at, code)
    for off, tobj, toff in fix:
        p.add_ptr(1, at + off, tobj, toff)
    if lpw:
        q = _qual_sites(orig, p)
        for site_, lbl in ((q['call_cl'], 'w_q_cl'), (q['call_el'], 'w_q_el'), (q['call_ue'], 'w_q_ue'),
                           (q['call_cwchk'], 'w_q_inlists')):
            assert tgt(d1, site_) == tgt(orig, site_), 'qualifier call already hooked'
            p.put(1, site_ + 1, struct.pack('<i', lab[lbl] - (site_ + 5)))
    p.put(1, site + 1, struct.pack('<i', lab['w_season_end'] - (site + 5)))
    p.put(1, play_site + 1, struct.pack('<i', lab['w_cc_play'] - (play_site + 5)))
    p.put(1, sim_site + 1, struct.pack('<i', lab['w_cc_sim'] - (sim_site + 5)))
    for k in (cw, cu):
        assert tgt(d1, k[2][0]) == k[2][1] and tgt(d1, k[5][0]) == k[5][1], 'cseg_9307A / 9339D calls already hooked'
        p.put(1, k[2][0] + 1, struct.pack('<i', lab['w_ko_play'] - (k[2][0] + 5)))
        p.put(1, k[5][0] + 1, struct.pack('<i', lab['w_ko_sim'] - (k[5][0] + 5)))
    LABELS.update({k: v for k, v in lab.items() if k.startswith('w_')})    # (w_lpw: uefacoef.py)
    print(f'exe: career worlds skip the 1996-97 qualifier simulations: call obj1+{site:#x} -> obj1+{at:#x}; '
          + ' '.join(f'{k} {v:#x}' for k, v in lab.items() if k.startswith('w_q') or k == 'w_lpw'))
    return (at + len(code) + 3) & ~3


# The season-end qualifiers of a world with league-phase cups (2025-26 access, no qualifying rounds): per country
# (cseg_93974) the game gives the Champions Cup only its champion (cseg_939C9), the Cup Winners' Cup only its cup
# winner (cseg_939FE), the UEFA Cup the next league clubs (cseg_93A60). A league-phase world: Champions League =
# the top N of the league (N = the country's places), Europa League = the cup winner unless already in, then the
# next league clubs, UEFA Cup slot = the next ones (also skipping Champions League clubs). Holders are skipped (they
# play their own cup as holders, as before). Standings: the top 9 records from dseg_1807C2, the cup's from 181D22+2ACh.
QUAL_ASM = """
w_lpw:                                  ; ZF = 1 in a world whose Champions Cup is a league phase (type 2)
    push ebx
    call w_rec
    jz .no
    mov ebx, [ebx]                      ; the world's CC struct (template)
    cmp byte [ebx + 1], 2
    pop ebx
    ret
.no:
    pop ebx
    cmp esp, 0
    ret

w_q_skip:                               ; ZF = 1 if the club [D0] is a holder or already in one of the 3 lists
    mov ax, [D0]
    cmp ax, [HOLD_CC]
    je .y
    cmp ax, [HOLD_CWC]
    je .y
    cmp ax, [HOLD_UEFA]
    je .y
    mov dword [A1R], LIST_CC
    mov dword [A3R], CNT_CC
    call C93D0B
    jz .y
    call C93B9C                         ; (in the CWC list)
    jz .y
    call C93BB5                         ; (in the UEFA Cup list)
.y:
    ret

w_q_next:                               ; [A5] = the next record not to skip (the top 9 of the league); CF = 1: none
    inc dword [W_QI]                    ; left
    cmp dword [W_QI], 9
    ja .none
    mov eax, [W_QI]
    dec eax
    imul eax, eax, 2ACh
    add eax, STAND
    mov [A5R], eax
    mov esi, eax
    mov ax, [esi]
    mov [D0], ax
    test ax, ax                         ; (an empty record)
    jz w_q_next
    cmp ax, 0FFFFh
    je w_q_next
    call w_q_skip
    jz w_q_next
    clc
    ret
.none:
    stc
    ret

w_q_cl:                                 ; replaces `call cseg_939C9` in cseg_93974
    call w_lpw
    je .lp0
    jmp C939C9
.lp0:
    call w_q_cb                         ; (uefacoef: the season's coefficients and the places, once per season end)
    call w_q_cq                         ; (uefaq: the qualifying rounds take this country's clubs: nothing here)
    jc .r
.lp:
    mov dword [A0R], WORK_CC            ; one more place of this country in the CC list?
    call C93B30
    jnz .r
    mov dword [W_QI], 0
    call w_q_next
    jc .lp                              ; (no club left: the place stays empty)
    call C93BCE
    call C93C19
    jmp .lp
.r:
    ret

w_q_el:                                 ; replaces `call cseg_939FE` (Cup Winners' Cup slot = Europa League)
    call w_lpw
    je .lp
    jmp C939FE
.lp:
    cmp byte [w_qon], 0
    jne .r
    mov byte [W_QF], 1
.p:
    mov dword [A0R], WORK_CWC
    call C93B30
    jnz .r
    cmp byte [W_QF], 0
    je .league
    mov byte [W_QF], 0
    mov eax, CUPREC + 2ACh              ; the cup winner
    mov [A5R], eax
    mov ax, [eax]
    mov [D0], ax
    call w_q_skip
    je .league
    jmp .add
.league:
    mov dword [W_QI], 0
    call w_q_next
    jc .p
.add:
    call C93BCE
    call C93C3C
    jmp .p
.r:
    ret

w_q_ue:                                 ; replaces `call cseg_93A60` (UEFA Cup slot = Conference League): the next
    call w_lpw                          ; clubs not qualified yet (the game's loop would take an empty record of
    je .lp                              ; the standings once many clubs are skipped)
    jmp C93A60
.lp:
    cmp byte [w_qon], 0
    jne .r
    mov dword [A0R], WORK_UEFA
    call C93B30
    jnz .r
    mov dword [W_QI], 0
    call w_q_next
    jc .lp
    call C93BCE
    call C93C5F
    jmp .lp
.r:
    ret

w_q_inlists:                            ; replaces `call cseg_93B9C` in cseg_93A60 (UEFA Cup: skip CWC clubs and,
    call C93B9C                         ; in a league-phase world, Champions League clubs too)
    jz .r
    call w_lpw
    jne .r
    mov dword [A1R], LIST_CC
    mov dword [A3R], CNT_CC
    jmp C93D0B
.r:
    ret

w_q_cb:                                 ; patched to `jmp uc_final` by uefacoef.py
    ret
    times 4 nop
w_q_cq:                                 ; patched to `jmp uq_country` by uefaq.py (CF = 1: the country is taken)
    clc
    ret
    times 3 nop
w_qon: db 0                             ; (uefaq: 1 from the first country to the holders)
W_QI: dd 0
W_QF: db 0
"""


def _qual_sites(orig, p):
    """Addresses for QUAL_ASM: the three calls in cseg_93974, the routines they use, the season-end variables (the
    dseg block's addresses = the English names + one delta)."""
    import re as _re
    import sacups
    tgt = lambda i: i + 5 + struct.unpack_from('<i', orig, i + 1)[0]
    m = [x.start() for x in _re.finditer(rb'\x80\x3e\x00\x75\x0f\xe8.{4}\xe8.{4}\xe8.{4}\xc3', orig, _re.S)]
    assert len(m) == 1, m
    a = m[0] + 5
    c_cl, c_el, c_ue = tgt(a), tgt(a + 5), tgt(a + 10)
    calls = lambda at, n: [i for i in range(at, at + 0x120) if orig[i] == 0xe8][:n]
    cl, ue = calls(c_cl, 3), calls(c_ue, 5)       # cl: 93B30, 93BCE, 93C19; ue: 93B30, 93B9C, 93BB5, 93BCE, 93C5F
    el = calls(c_el, 3)                           # 93B30, 93BCE, 93C3C
    c93b9c = tgt(ue[1])
    assert orig[c93b9c + 20] == 0xe9, hex(orig[c93b9c + 20])
    c93d0b = c93b9c + 25 + struct.unpack_from('<i', orig, c93b9c + 21)[0]
    imm = lambda i: struct.unpack_from('<I', orig, i)[0]     # (obj2 offsets: the original exe's immediates)
    delta = imm(c_cl + 6) - 0x18072F               # dseg_18072F (CC working list) in this exe
    assert imm(c_el + 6) - 0x180740 == delta and imm(c_cl + 0x17) - 0x1807C2 == delta, hex(delta)
    d = lambda eng: (2, eng + delta)
    regs = sacups.regs(orig)
    a0 = regs['A0']
    return {'call_cl': a, 'call_el': a + 5, 'call_ue': a + 10, 'call_cwchk': ue[1], 'C93A60': (1, c_ue),
            'C93C5F': (1, tgt(ue[4])),
            'C939C9': (1, c_cl), 'C939FE': (1, c_el), 'C93B30': (1, tgt(cl[0])), 'C93BCE': (1, tgt(cl[1])),
            'C93C19': (1, tgt(cl[2])), 'C93C3C': (1, tgt(el[2])), 'C93B9C': (1, c93b9c), 'C93BB5': (1, tgt(ue[2])),
            'C93D0B': (1, c93d0b), 'STAND': d(0x1807C2),
            # the working place lists (CC 17 B in the game): moved to the obj2 tail in a build with a big world
            'WORK_CC': (2, BSS[0] + B_LISTS) if BSS[0] is not None else d(0x18072F),
            'WORK_CWC': (2, BSS[0] + B_LISTS + 64) if BSS[0] is not None else d(0x180740),
            'WORK_UEFA': (2, BSS[0] + B_LISTS + 128) if BSS[0] is not None else d(0x180761),
            'CUPREC': d(0x181D22), 'HOLD_CC': d(0x18070F), 'HOLD_CWC': d(0x180711), 'HOLD_UEFA': d(0x180713),
            'LIST_CC': d(0x18078A), 'CNT_CC': d(0x180784), 'D0': (2, a0 - 32), 'A0R': (2, a0), 'A1R': (2, a0 + 4),
            'A3R': (2, a0 + 12), 'A5R': (2, a0 + 20)}


DRAW_ASM = '''
w_dok:                                  ; esi = DIY buffer -> ZF = 0 when its first two rounds must have no same-country
    cmp byte [SLT + WORLD_BYTE], 0      ; tie: a world career: its 3 European cups (ids 0..2); otherwise the Cup
    je .normal                          ; Winners' Cup (1) and the UEFA Cup (2) in any game mode (the cups the computer
    cmp word [GAMETYPE], 4              ; simulates may run outside the career game type; the 1996-97 Champions Cup
    jne .normal                         ; is a group cup)
    cmp byte [esi + 2Dh], 2
    ja .no
    jmp .yes
.normal:
    cmp byte [esi + 2Dh], 1
    je .yes
    cmp byte [esi + 2Dh], 2
    je .yes
.no:
    cmp eax, eax
    ret
.yes:
    or esp, esp
    ret

w_draw:                                 ; replaces `call hist_draw` (-> cseg_27F08, the draw of rounds 2..) in cseg_26A78 /
    call HIST                           ; cseg_26DFC
    pushad
    mov esi, [A2R]                      ; DIY buffer: +2Dh contest id, +31h clubs, +59h round list (team indices),
    call w_dok                          ; +24Dh team number per index (low byte = country file)
    jz .r
    mov edi, [A3R]
    movzx ecx, word [edi + 161h]        ; clubs in this round
    movzx eax, word [esi + 31h]
    shr eax, 1
    cmp ecx, eax                        ; round 2 only (round 1 is drawn by cseg_28139: w_draw1)
    jne .r
    shr ecx, 1
    lea edi, [esi + 59h]
    call w_fixpairs
.r:
    popad
    ret

w_draw1:                                ; replaces `call cseg_28139` in cseg_87DA0 (contest byte 8 = 0: the first
    call DRAW1                          ; round shuffled in DIY_competitionStart + 2CDh, [4Fh] ties)
    pushad
    mov esi, DIYSTART
    call w_dok
    jz .r
    movzx ecx, word [esi + 4Fh]
    lea edi, [esi + 2CDh]
    call w_fixpairs
.r:
    popad
    ret

w_draw2:                                ; replaces `mov eax, [A2]; add eax, 59h; mov [A0], eax` in cseg_26A78 (cseg_26CC9:
    pushad                              ; the round's list A2+59h is copied to the ties at A4+2CDh, after a random draw
    mov esi, [A2R]                      ; or a seeded pairing; the 1996-97 UEFA Cup's round 2 takes the seeded way)
    call w_dok
    jz .r
    mov edi, [A3R]
    movzx ecx, word [edi + 161h]
    movzx eax, word [esi + 31h]
    shr eax, 1
    cmp ecx, eax                        ; round 2
    jne .r
    shr ecx, 1
    lea edi, [esi + 59h]
    call w_fixpairs
.r:
    popad
    mov eax, [A2R]
    add eax, 59h
    mov [A0R], eax
    ret

w_r2p:                                  ; replaces `call cseg_29659` in cseg_284D8 (the player's cup): after
    call P29659                         ; cseg_2ACAE it rebuilds DIY+2CDh as winners[DIY+30Dh[i]] (the next round's
    jmp w_r2fix                         ; order), which undoes w_r2's fix -> fix the rebuilt list again

w_r2:                                   ; replaces every `call cseg_2ACAE` (end of a knockout round: cseg_29659 for the
    call R2ORIG                         ; player's cup, cseg_8A7BF for the simulated ones, the season-end readers).
w_r2fix:
    pushad                              ; cseg_2ACAE puts the round's winners first at DIY_competitionStart+2CDh in tie
                                        ; order; the next round pairs them two by
    mov esi, DIYSTART                   ; two (a fixed bracket, no new draw): after round 1 a same-country pair swaps
    call w_dok                          ; its second club with another pair's
    jz .r
    movzx ecx, word [esi + 4Fh]         ; ties of the round just played = winners
    movzx eax, word [esi + 31h]
    shr eax, 1
    cmp ecx, eax                        ; round 1 (e.g. 32 clubs -> 16 winners)
    jne .r
    shr ecx, 1
    lea edi, [esi + 2CDh]
    call w_fixpairs
.r:
    popad
    ret

w_se:                                   ; replaces the season end's first call (arg_agg / w_season_end): a 1996-97
    cmp word [GAMETYPE], 4              ; career draws its CWC and UEFA first round at random from the second season
    jne .j                              ; on (contest byte 8 = 0; the first season keeps the real 1996-97 pairings),
    cmp byte [SLT + WORLD_BYTE], 0      ; since the season end fills their lists country by country
    jne .j
    mov byte [CWCCOPY + 8], 0
    mov byte [UEFACOPY + 8], 0
.j:
    jmp SE_NEXT

w_fixpairs:                             ; esi = DIY buffer, edi = list of 2 * ecx team indices (ties = consecutive pairs):
    mov [WD_N], ecx                     ; a same-country tie swaps its away club with another tie's, so that neither
    mov dword [WD_PASS], 0              ; tie is a same-country one
.pass:
    mov dword [WD_CHG], 0
    xor ebp, ebp
.k:
    cmp ebp, [WD_N]
    jae .endpass
    movzx eax, byte [edi + ebp * 2]
    mov bl, [esi + 24Dh + eax * 2]
    movzx eax, byte [edi + ebp * 2 + 1]
    mov bh, [esi + 24Dh + eax * 2]
    cmp bl, bh
    jne .nextk
    xor ecx, ecx
.j:
    cmp ecx, [WD_N]
    jae .nextk
    cmp ecx, ebp
    je .nj
    movzx eax, byte [edi + ecx * 2]
    mov al, [esi + 24Dh + eax * 2]
    cmp al, bh
    je .nj
    movzx eax, byte [edi + ecx * 2 + 1]
    mov al, [esi + 24Dh + eax * 2]
    cmp al, bl
    je .nj
    mov al, [edi + ebp * 2 + 1]
    mov dl, [edi + ecx * 2 + 1]
    mov [edi + ebp * 2 + 1], dl
    mov [edi + ecx * 2 + 1], al
    inc dword [WD_CHG]
    jmp .nextk
.nj:
    inc ecx
    jmp .j
.nextk:
    inc ebp
    jmp .k
.endpass:
    cmp dword [WD_CHG], 0
    je .r
    inc dword [WD_PASS]
    cmp dword [WD_PASS], 4
    jb .pass
.r:
    ret

align 4
WD_N: dd 0
WD_PASS: dd 0
WD_CHG: dd 0
'''


def euro_draw(p, at, nasmcave):
    """Every build (after historic, arg97.late and careerworld.late): no same-country tie in the first two rounds of the
    European knockout cups of a career (a world: CC / CWC / UEFA; 1996-97: CWC and UEFA, random first round from season
    2 on). UEFA Cup 1980-90 (RSSF): no same-association tie in rounds 1-2. Returns the cave end."""
    import historic
    s = LABELS.get('sites') or sites(p)           # world builds: the sites found before careerworld.patch
    orig = p.le.obj_bytes(1)
    d1 = bytes(p.get(1, 0, len(orig)))
    tgt = lambda d, i: i + 5 + struct.unpack_from('<i', d, i + 1)[0]
    draw_calls, _ = historic._draw_call(p)
    hist = {tgt(d1, c) for c in draw_calls}
    assert len(hist) == 1, hist
    # cseg_87DA0: mov al, [esi+8]; or al, al; jnz +5; call cseg_28139 (first-round shuffle when contest byte 8 = 0)
    m = _one(rb'\x8a\x46\x08\x0a\xc0\x75\x05\xe8(.{4})', orig, 'cseg_28139 call')
    d1call = m.start() + 7
    draw1 = d1call + 5 + struct.unpack('<i', m.group(1))[0]
    assert tgt(d1, d1call) == draw1, 'cseg_28139 call already hooked'
    assert orig[draw1:draw1 + 2] == b'\xc7\x05'           # cseg_28139: mov [A2], offset DIY_competitionStart
    diystart = p.target(1, draw1 + 6)
    # g_gameType: `mov ax, [x]; or ax, ax; jnz; cmp word [g_gameType], 4; jnz` (cseg_32128 / cseg_3252E / ...)
    gt = {p.target(1, m.start() + 14) for m in
          re.finditer(rb'\x66\xa1.{4}\x66\x0b\xc0\x75.\x66\x83\x3d.{4}\x04\x75', orig, re.S)}
    assert len(gt) == 1, gt
    # the season end's first call (sacups / arg97 / careerworld.late chain): call X; call cseg_9307A; call cseg_9339D
    site = [i for i in range(len(orig) - 24) if orig[i] == 0xe8 and orig[i + 5] == 0xe8 and orig[i + 10] == 0xe8
            and orig[i + 15:i + 18] == b'\x66\xc7\x05' and orig[i + 22:i + 24] == b'\x00\x00'
            and orig[i + 24:i + 26] == b'\x66\xa1']
    site = [i for i in site if 0 < tgt(orig, i + 5) - tgt(orig, i) < 0x1000 and 0 < tgt(orig, i + 10) - tgt(orig, i + 5) < 0x1000]
    assert len(site) == 1, site
    site = site[0]
    regs = s['regs']
    pk = lambda x: re.escape(struct.pack('<I', x))
    A0 = regs['A0R']
    m = _one(rb'\xa1' + pk(A0 + 8) + rb'\x83\xc0\x59\xa3' + pk(A0) + rb'\xa1' + pk(A0 + 16) + rb'\x05\xcd\x02\x00\x00\xa3'
             + pk(A0 + 4), orig, 'cseg_26CC9')
    copy_site = m.start()
    assert d1[copy_site:copy_site + 13] == orig[copy_site:copy_site + 13], 'cseg_26CC9 already hooked'
    # cseg_2ACAE (winners first): mov [A6], offset DIY_competitionStart; mov [A4], offset dseg_114CA2; its call in
    # cseg_8A7BF is the one followed by `mov ax, [esi+15Bh]`
    starts = {m.start() for m in re.finditer(rb'\xc7\x05' + pk(A0 + 24) + rb'.{4}\xc7\x05' + pk(A0 + 16), orig, re.S)}
    r2 = [i for i in range(len(orig) - 5) if orig[i] == 0xe8 and tgt(orig, i) in starts
          and b'\x66\x8b\x86\x5b\x01\x00\x00' in orig[i + 5:i + 0x60]]
    assert len(r2) == 1, r2
    st = tgt(orig, r2[0])
    # every call of cseg_2ACAE (the player's cup ends its rounds through cseg_29659, not cseg_8A7BF; the season-end
    # winner readers call it after a final, where the round-1 condition is false)
    r2 = [i for i in range(len(orig) - 5) if orig[i] == 0xe8 and tgt(orig, i) == st]
    assert len(r2) >= 2 and all(tgt(d1, i) == st for i in r2), r2
    # cseg_29659 = the cseg_2ACAE call site that starts a function (called once, from cseg_284D8)
    p29659 = [c for c in r2 if any(orig[i] == 0xe8 and tgt(orig, i) == c for i in range(c - 0x2000, c))]
    assert len(p29659) == 1, p29659
    p29659_call = [i for i in range(len(orig) - 5) if orig[i] == 0xe8 and tgt(orig, i) == p29659[0]]
    assert len(p29659_call) == 1 and tgt(d1, p29659_call[0]) == p29659[0], p29659_call
    p29659_call = p29659_call[0]
    sym = {'P29659': (1, p29659[0]), 'A0R': (2, A0), 'HIST': (1, hist.pop()), 'R2ORIG': (1, st), 'A2R': (2, regs['A0R'] + 8), 'A3R': (2, regs['A0R'] + 12), 'DRAW1': (1, draw1),
           'DIYSTART': diystart, 'GAMETYPE': gt.pop(), 'SLT': s['slt'], 'WORLD_BYTE': (0, WORLD_BYTE),
           'CWCCOPY': s['copies'][1][0], 'UEFACOPY': s['copies'][2][0], 'SE_NEXT': (1, tgt(d1, site))}
    code, fix = nasmcave.assemble(DRAW_ASM, at, sym)
    lab = nasmcave.labels(DRAW_ASM, at, sym)
    p.put(1, at, code)
    for off, tobj, toff in fix:
        p.add_ptr(1, at + off, tobj, toff)
    for c in draw_calls:
        p.put(1, c + 1, struct.pack('<i', lab['w_draw'] - (c + 5)))
    p.put(1, d1call + 1, struct.pack('<i', lab['w_draw1'] - (d1call + 5)))
    p.put(1, site + 1, struct.pack('<i', lab['w_se'] - (site + 5)))
    # cseg_92C4D (a holder not qualified replaces a random list entry): it compares `entry >> 8` (the ordinal, a
    # 68000 big-endian leftover) with the holder's / the player's; the country is the low byte -> drop both shifts, so
    # the place goes to a club of ANOTHER country (Juventus holder no longer pushes out the Italian champion)
    c4d, dregs = s['c4d'], {k: regs['D7R'] - 28 + 4 * k for k in range(8)}
    for reg in (4, 1):
        m = _one(rb'\x66\xc1\x2d' + pk(dregs[reg]) + rb'\x08', orig[c4d:c4d + 0x80], f'cseg_92C4D shr D{reg}')
        site_ = c4d + m.start()
        assert d1[site_:site_ + 8] == orig[site_:site_ + 8]
        p.remove(1, site_ + 3)
        p.put(1, site_, b'\x90' * 8)
    for c in r2:
        p.put(1, c + 1, struct.pack('<i', lab['w_r2'] - (c + 5)))
    p.put(1, p29659_call + 1, struct.pack('<i', lab['w_r2p'] - (p29659_call + 5)))
    p.remove(1, copy_site + 1)                          # mov eax, [A2]
    p.remove(1, copy_site + 9)                          # mov [A0], eax
    p.put(1, copy_site, b'\xe8' + struct.pack('<i', lab['w_draw2'] - (copy_site + 5)) + b'\x90' * 8)
    print(f'exe: European cups: no same-country ties in rounds 1-2, code obj1+{at:#x} ({len(code)} B)')
    return (at + len(code) + 3) & ~3


def sel_sites(p, d0):
    """The team cache g_selectedTeams (D0 - 68400: the pseudo registers follow it), selTeamsPtr and the three hook
    sites of the cache switch: ProcessCareerFile `mov selTeamsPtr, offset g_selectedTeams` (10 B), CareerMenu `mov ax,
    currentTick` (6 B), SWOSMainMenuInit `mov currentTeamNumber, -1` (9 B); 'fix' = their fixup offsets."""
    d1 = p.le.obj_bytes(1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    old = d0 - 68400
    m = _one(rb'\xc7\x05(.{4})' + pk(old), d1, 'ProcessCareerFile selTeamsPtr')
    selptr, pcf = struct.unpack('<I', m.group(1))[0], m.start()
    ms = [m for m in re.finditer(rb'\x66\xa1(.{4})\x66\xa3(.{4})\x66\xc7\x05(.{4})\x00\x00\xc7\x05', d1, re.S)
          if d1.find(b'\x66\xc7\x05' + struct.pack('<I', d0) + b'\x0a\x00', m.end(), m.end() + 0x80) > 0]
    assert len(ms) == 3, ('competition / season / career menus (seed, ..., mov word [D0], 10: continue)', len(ms))
    m = ms[2]                                    # (in code order: CareerMenu is the third one, every language)
    assert m.group(2) == m.group(3), 'CareerMenu seed'
    ctick, cmenu = struct.unpack('<I', m.group(1))[0], m.start()
    m = _one(rb'\xe8(.{4})\x75\x01\xc3\xcc\xe8.{4}\xe8.{4}\xcc', d1, 'VerifyTeamLoaded')   # call FindTeamInCache
    ftic = m.start() + 5 + struct.unpack('<i', m.group(1))[0]
    assert d1[ftic:ftic + 2] == b'\x66\xa1', d1[ftic:ftic + 8].hex()            # mov ax, currentTeamNumber
    ctn = struct.unpack_from('<I', d1, ftic + 2)[0]
    m = _one(rb'\x66\xc7\x05' + pk(ctn) + rb'\xff\xff\xe8.{4}\xe8.{4}\xeb\x00', d1, 'SWOSMainMenuInit')
    mmi = m.start()
    return {'old': old, 'selptr': selptr, 'ctick': ctick, 'ctn': ctn, 'pcf': pcf, 'cmenu': cmenu, 'mmi': mmi,
            'fix': {pcf: (pcf + 2, pcf + 6), cmenu: (cmenu + 2,), mmi: (mmi + 3,)}}


def big_team_buffer(p):
    """Big worlds: teamFileBuffer -> BSS + B_TFB (every fixup into its 64014 bytes keeps its offset inside it) and the
    two `cmp [D1], 64000; ja FatalError` of LoadTeamFile (CUSTOMS.EDT, TEAM.nnn) -> TFB_SIZE - 14."""
    import re
    d1 = bytes(p.get(1, 0, len(p.le.obj_bytes(1))))
    fx = {(f[0], f[1]): (f[3], f[4]) for f in p.le.fixups() if f[4] is not None}
    cmps = [m.start() for m in re.finditer(rb'\x81\x3d.{4}\x00\xfa\x00\x00\x0f\x87', d1, re.S)]
    tfb = {}
    for c in cmps:                    # mov [A1], offset teamFileBuffer; call LoadFile; jnz ..; cmp [D1], 64000
        m = [i for i in range(c - 40, c) if d1[i:i + 2] == b'\xc7\x05' and (1, i + 6) in fx and fx[1, i + 6][0] == 2]
        if m:
            tfb.setdefault(fx[1, m[-1] + 6][1], []).append(c)
    big = [t for t, v in tfb.items() if len(v) == 2]
    assert len(big) == 1, tfb
    tfb, cmps = big[0], tfb[big[0]]
    n = 0
    for (so, off), (to, toff) in fx.items():
        if to == 2 and tfb <= toff < tfb + 64014:
            p.retarget(so, off, 2, BSS[0] + B_TFB + toff - tfb)
            n += 1
    for c in cmps:
        p.put(1, c + 6, struct.pack('<I', TFB_SIZE - 14))
    print(f'exe: big world: teamFileBuffer obj2+{tfb:#x} -> obj2+{BSS[0] + B_TFB:#x} ({n} fixups, limit {TFB_SIZE - 14})')
