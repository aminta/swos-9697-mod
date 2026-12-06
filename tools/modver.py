"""4.0.5 the mod's version on the main menu (Davide: support needs to know what is installed): 'MOD 4.0.5' in the
game's smallest font (smallCharsTable, the match's), drawn by the main menu's on-draw function (SWOS_MainMenu +8, 0 in
the game; SWOS++ patches +4 / +0xC / +0x22 / +0x9E / +0xCE, not +8) through the game's DrawMenuText.
4.0.6 (Marco, Davide via Regia 04/11): in the bottom-left corner (left edge on the buttons' x 8), in the palette's grey
(7: 109,109,109 - readable, quieter than the menus' white 2), no longer centred below LOAD OLD COMPETITION. Drawn
whenever its box (x, y, GetTextWidth, H) is clear of every visible entry of the current menu (the screen's own rects:
SWOS++'s entry too); with CONTINUE shown LOAD OLD COMPETITION is at y 182..195 over x 35..285 and the line does not
fit: not drawn, as before.

The text has one source: mkpatcher.VERSION (the patcher's), + ' ' + MODVER_TAG (betas / release candidates: 'B11',
'RC11'), or ' TEST' in a build with a test switch (*_FORCE and the like) - so a tester's report names the build.
"""
import os
import re
import struct

import nasmcave
import sacups

X, Y, H, COLOR = 8, 188, 7, 7      # left x, top y, box height (the font's 5 rows + shadow, +1), colour (D3)
TEST_VARS = ('GPLAY_FORCE', 'GPLAY_FORCE_ONCE', 'DPLAY_FORCE', 'CD_FORCE', 'CONTI_FORCE', 'SPLIT_FORCE', 'UEFAQ_FORCE', 'GPLAY_KOFORCE',
             'GPLAY_RLFORCE', 'CONTI_GPLACE', 'STATESPEC_TEST', 'CONTI_KOLOSE', 'CONTI_S3TRACE', 'CAREER_SEED', 'OFFER_FORCE', 'BPLACE_FORCE', 'CARDS_FORCE', 'INJ_FORCE', 'CONTI_KOWIN', 'GPLAY_GFFORCE', 'GPLAY_GOUT', 'GPLAY_S3DEFER', 'GPLAY_GFREST', 'GPLAY_GFIDX', 'CONTI_CGTEST', 'CG_FILL_TEST', 'CONTI_CGVIEW', 'GKINJ_FORCE', 'GKVIEW_OFF', 'CONTI_G1_TEST', 'FFP_FORCE', 'SELLOFF_FORCE', 'LR_FORCE', 'GPLAY_UEFAF', 'CTDRAW_FORCE', 'SLOW_LEVEL', 'SWEFILE_TEST', 'S7_WSITES_TEST', 'S7_LDFAIL', 'KITS_HAND1', 'KITS_HAND2', 'S7_NOSWAP', 'S7_SIZEFORCE', 'S7_GEO_NOCOORD', 'S7_REDRAW_OFF', 'S7_WNOFF',
             'CD_KN', 'CDKN_TMGR', 'CDKN_TFALL', 'FPORT', 'FPORT_TEST',
             'DIFF_TEST', 'DIFF_FORCE', 'DIFF_TRACE', 'DIFF_DRIB', 'DIFF_BU', 'DIFF_CKSH', 'DIFF_SKIP', 'DIFF_PAD', 'DIFF_STOPF', 'DIFF_STKZ', 'DIFF_TC', 'DIFF_W1SH', 'DIFF_W1COV', 'DIFF_W1SH2', 'DIFF_W1DET', 'DIFF_W1NBR', 'DIFF_W1NBD', 'DIFF_HUMAN', 'DIFF_DELAY', 'SP_TEST', 'SP_JZ', 'SP_JST', 'SP_FZ', 'SP_CEIL', 'SP_BAND', 'SP_CPU', 'SP_SKIP', 'SP_METER', 'SP_METER_GAP', 'SP_METER_WIN', 'SP_METER_MAXC', 'SP_METER_MODE', 'SP_METER_H5FLY', 'SP_METER_NEAR', 'SP_METER_TTZ', 'SP_METER_SH', 'SP_FKT', 'SP_BLO', 'SP_FKW', 'SP_FKC', 'SP_FKMAX', 'SP_FKMIN', 'SP_FKWALL', 'SP_FKCLR', 'SP_FKW2', 'SP_FKC2', 'SP_AFP', 'SP_AFD0', 'SP_AFD1', 'SP_AFX0', 'SP_AFX1', 'SP_FKXI', 'SP_FKXC', 'TAKERS_TEST', 'TAKERS_LIST', 'MKT_TEST')
BUILD_SWITCHES = TEST_VARS + (                     # 4.0.6: every switch a test build may set; buildrel.sh clears
    'CONTI_CONFS', 'CONTI_LEAGUE_PLAYED', 'CONTI_GUEST', 'CONTI_TEST_MANAGER', 'CONTI_DUMP', 'SEC_FORCE_B',   # them (and
    'HDR_TEST', 'NO_VC5', 'NO_CUP12', 'MKSEASON_NOBALANCE', 'PROTO36', 'RIPOOL_TEST_SR', 'STATECUP_TEST',  # every *_FORCE)
    'TAILZERO_FILL_TEST', 'TAILZERO_FILL3_TEST', 'SIMDRAW_G0', 'SIMDRAW_G1', 'SIMDRAW_K', 'SIMDRAW_D0', 'SIMDRAW_D1', 'XTRA_HOOK',
    'AFTER_PROCESS_PROBE', 'QUIETEND_OFF', 'SELLA_N', 'SELLA_MARGIN', 'SELLA_OFF', 'EURO_OPTIONAL', 'DRIBBLE_TEST', 'DIFF_TEST', 'DIFF_FORCE', 'DIFF_TRACE', 'DIFF_DRIB', 'DIFF_BU', 'DIFF_CKSH', 'DIFF_SKIP', 'DIFF_PAD', 'DIFF_STOPF', 'DIFF_STKZ', 'DIFF_MARGIN_BETA', 'DIFF_TC', 'DIFF_W1SH', 'DIFF_W1COV', 'DIFF_W1SH2', 'DIFF_W1DET', 'DIFF_W1NBR', 'DIFF_W1NBD', 'DIFF_HUMAN', 'DIFF_DELAY', 'SP_TEST', 'SP_JZ', 'SP_JST', 'SP_FZ', 'SP_CEIL', 'SP_BAND', 'SP_CPU', 'SP_SKIP', 'SP_METER', 'SP_METER_GAP', 'SP_METER_WIN', 'SP_METER_MAXC', 'SP_METER_MODE', 'SP_METER_H5FLY', 'SP_METER_NEAR', 'SP_METER_TTZ', 'SP_METER_SH', 'SP_FKT', 'SP_BLO', 'SP_FKW', 'SP_FKC', 'SP_FKMAX', 'SP_FKMIN', 'SP_FKWALL', 'SP_FKCLR', 'SP_FKW2', 'SP_FKC2', 'SP_AFP', 'SP_AFD0', 'SP_AFD1', 'SP_AFX0', 'SP_AFX1', 'SP_FKXI', 'SP_FKXC', 'TAKERS_TEST', 'TAKERS_LIST')   # (4.1: buildrel
    # clears EURO_OPTIONAL, so the release recipe always keeps patch.py's euro assert)
TEST_VARS += ('JOYNAME_FAKE',)                     # 4.2 joyname: the harness's stick flags (own lines: 42-drp's
BUILD_SWITCHES += ('JOYNAME_FAKE',)                # DIFF_* edits above cherry-pick without a conflict)
TEST_VARS += ('JOYNAME_NOCLR',)                    # 4.2 joyname: no ecx clear after Joy1SetStatus (the 05h red twin)
TEST_VARS += ('JOYNAME_NORGP',)                    # 4.3 joyname: no ReadGamePort before Joy1SetStatus (the red twin of 4.2's
                                                   #  dead stick in name entry, test_joyname RAW)
BUILD_SWITCHES += ('JOYNAME_NOCLR', 'JOYNAME_NORGP')
TEST_VARS += ('FPML_FORCE', 'FPML_SEED')           # 4.2 Supercoppa Serie C (lane 3, tools/fpmlgate.py): the mini-league's
BUILD_SWITCHES += ('FPML_FORCE', 'FPML_SEED')      # forced scores and md1 draw seed (fpad.ml_test_flags; own lines)
TEST_VARS += ('FRND_TEST',)                      # 4.2 friendlies: frnd.py's FR_TEST trace on its own switch (MC 19/11; HOSTTEST_SYMS no longer changes bytes)
BUILD_SWITCHES += ('FRND_TEST',)
TEST_VARS += ('ENGINE_LATE_RED',)                 # 4.3 (MC 30/11): patch_exe's LATE assert red twin (an unbound after_season)
BUILD_SWITCHES += ('ENGINE_LATE_RED',)
TEST_VARS += ('DIFF_PINSWAP',)                   # 4.3 harness (MC 26/11): the friendly's team-1 draw pinned (difficulty.py, needs DIFF_TRACE)
BUILD_SWITCHES += ('DIFF_PINSWAP',)
TEST_VARS += ('STARS_NOREST',)                    # 4.3 rc2 (MC 572): st_ad keeps st_bn's fitted text in +26h (stars_nameptr's game-side red twin)
BUILD_SWITCHES += ('STARS_NOREST',)
TEST_VARS += ('STYLE_TAB',)                       # 4.3 styles: the tuning rounds' forced row (styles.table)
BUILD_SWITCHES += ('STYLE_TAB', 'STYLE_FORCE')            # (named for BETA_KEEP: the MiSTer test build keeps them; STYLE itself: RELEASE_ON, MC 27/11)
TEST_VARS += ('SWE_BSS_SHIFT',)                   # 4.2 BSS_AT gate (a): swe.c's .bss at BSS_AT + this (test builds only)
BUILD_SWITCHES += ('SWE_BSS_SHIFT',)                # DIFF_* edits above cherry-pick without a conflict)
BUILD_SWITCHES += ('GM_NOROLES',)                  # 4.2 GAMEPLAY: the page without its RUOLI row (gameplay.py; the structural-OFF build)
TEST_VARS += ('GM_HDTAP_SI', 'HD_RED')             # 4.3 HEADERS DOUBLE TAP: a test build that starts with DOUBLE TAP (hdtap's harness); its red builds
BUILD_SWITCHES += ('GM_HDTAP_SI', 'HD_RED', 'HD_NOLINK')   # (HD_NOLINK: HDTT not linked, trhd_structural's NEW - as TRHD_NOLINK, its REF: a switch, no TEST label)
TEST_VARS += ('GM_RUOLI_SI',)                      # 4.2 GAMEPLAY: a test build that starts with RUOLI SI (GP_RUOLI 1; gameplay.RUOLI_START)
BUILD_SWITCHES += ('GM_RUOLI_SI',)
TEST_VARS += ('GM_RUOLI_D0',)                      # 4.2 GAMEPLAY: a test build with RUOLI_DEFAULT 0 (SI; test_gameplay's HTGPD0 fixture)
BUILD_SWITCHES += ('GM_RUOLI_D0',)
TEST_VARS += ('TR_HMASK', 'TR_DMASK', 'TR_RST', 'TR_WHB', 'TR_WHS', 'TR_WZ', 'TR_WDZ', 'TR_WSP')   # 4.2 POSITION TRAITS (1)-(3): trhead.py's knobs
BUILD_SWITCHES += ('TR_HMASK', 'TR_DMASK', 'TR_RST', 'TR_WHB', 'TR_WHS', 'TR_WZ', 'TR_WDZ', 'TR_WSP',
                   'TRHD_RUOLI', 'TRHD_NOLINK')     # (TRHD_RUOLI: the band's switch in a tree without GP_RUOLI; TRHD_NOLINK:
                                                    # the band not linked in a GP_RUOLI tree, trhd_structural's REF; build
                                                    # switches, not test ones - as GM_NOROLES the version line stays the release's)
TEST_VARS += ('GS_FR_OFF',)                         # 4.3 goalslot: friendlies' goals back in LEGA (goal_slot_fr's red twin)
BUILD_SWITCHES += ('GS_FR_OFF',)
TEST_VARS += ('MRECBYE_NOHOOK',)                    # 4.3 mrecbye: the record as 4.2 (record_bye_cup's red twin)
BUILD_SWITCHES += ('MRECBYE_NOHOOK',)
TEST_VARS += ('MRECBYE_NONFIX',)                    # 4.3 mrecbye: the game's round number n (record_bye_cup_ita's twin)
BUILD_SWITCHES += ('MRECBYE_NONFIX',)
TEST_VARS += ('NZSCORERS_NONFIX',)                  # 4.3 nzscorers: not linked, 4.2's NZ championship scorers (nz_scorers' red twin)
BUILD_SWITCHES += ('NZSCORERS_NONFIX',)
TEST_VARS += ('SIMDRAW_HOME',)                      # 4.3 record_bye_*: simulated results' table side = the home club
BUILD_SWITCHES += ('SIMDRAW_HOME',)
TEST_VARS += ('NCADV_NOKEEPL',)                     # 4.3 lib97 nc_adv: round 1's losers overwritten again (the twin)
BUILD_SWITCHES += ('NCADV_NOKEEPL',)
TEST_VARS += ('FRVIEW_NOHOOK', 'FRVIEW_COPYONLY', 'FRVIEW_GTP0', 'FRVIEW_NOWORK', 'FRVIEW_NOPL')   # 4.3 frview: the friendlies view's
BUILD_SWITCHES += ('FRVIEW_NOHOOK', 'FRVIEW_COPYONLY', 'FRVIEW_GTP0', 'FRVIEW_NOWORK', 'FRVIEW_NOPL')   # twins (world_friendlies_view*)
TEST_VARS += ('TKUNP_OFF',)                         # 4.3 takers A1 in place: tk_unp stores menuSize only (takers_inplace's twin)
BUILD_SWITCHES += ('TKUNP_OFF',)
TEST_VARS += ('GP_S4FORCE', 'FPORT_NOS4')              # 4.3 K_PORT slot-4 guard twin (MC 29/11): gplay's forced native slot-4 contest / the guard compiled out; never a release exe
BUILD_SWITCHES += ('GP_S4FORCE', 'FPORT_NOS4')         # (buildrel clears them; gplay.py / fpad.py assert modver.is_test())

TEST_VARS += ('PKFINAL',)                          # 4.3 pink: PKFINAL=0 = pk_final not called (pink_kits / test_pkfinal red twin)
BUILD_SWITCHES += ('PKFINAL',)
TEST_VARS += ('UNLOCK', 'UNLOCK_NOWRITE')           # 4.3 receiver unlock: UNLOCK=0 not linked (its red twin); UNLOCK_NOWRITE=1 no game write (unlock_trace's REF)
BUILD_SWITCHES += ('UNLOCK', 'UNLOCK_NOWRITE')
TEST_VARS += ('KC50_NOFLOOR',)                      # 4.3 KC50 K2: the band's 512-B floor off (until MC's band-size ruling)
TEST_VARS += ('KC50_TIME',)                          # 4.3 KC50: kc_load's BIOS ticks before / after (load-time twin)
BUILD_SWITCHES += ('KC50', 'KC50_NOFLOOR', 'KC50_TIME')         # (KC50: the 50 kit colours, kc50.py; not in RELEASE_ON yet)

RELEASE_ON = ('DBEDIT', 'STARS', 'DBSC', 'STYLE', 'GKSK')   # 4.3 (MC 24/11): switches the release recipe turns ON by default (STYLE: MC 27/11, 43-mktx; GKSK: MC 28/11, the KEEPERS landing unit)
# (buildrel.sh exports NAME=1 unless the environment sets it; an explicit NAME=0 turns one off - DBSC=1 with STARS=0 is
# still refused at link, dbsc.require). Never in BUILD_SWITCHES (those buildrel clears). tools/relon.py checks a release
# dir carries each one (build.log link line per exe + the band's bytes); scenario builds keep them off unless set.
RELEASE_ON_LOG = {'DBEDIT': r'exe: DATABASE editor db_ovl ', 'STARS': r'exe: stars: obj4\+', 'DBSC': r'exe: DB editor screen ',
                  'STYLE': r'exe: CPU STYLES \(NEUTRO\)', 'GKSK': r'exe: KEEPER SKILLS \(GKSK\):'}   # (a release: no STYLE_FORCE)
RELEASE_ON_BAND = {'DBEDIT': 'DBED', 'STARS': 'STARS', 'DBSC': 'DBSC', 'STYLE': 'STYLE', 'GKSK': 'GKSK'}   # (the obj4 band each one links into: swreg)
assert not set(RELEASE_ON) & set(BUILD_SWITCHES), 'modver: a RELEASE_ON switch is a BUILD_SWITCH (buildrel clears those)'
BUILD_SWITCHES += ('TRRB_OFF', 'TRRB_XROW')         # 4.2 traits (4), trrb.py: the exe without it (structural OFF); one more table row (the build must refuse it)
TEST_VARS += ('VROWS_OFF', 'VROWS_TWIN', 'VROWS_NOVTL')   # 4.3 VROWS (world_friendlies_vrows): no providers / the red twins
BUILD_SWITCHES += ('VROWS_OFF', 'VROWS_TWIN', 'VROWS_NOVTL')


def is_test():
    """A test build: a TEST_VARS switch or any *_FORCE set (MODVER_TAG aside)."""
    return any(os.environ.get(v) for v in TEST_VARS) or any(k.endswith('_FORCE') and v for k, v in os.environ.items())


def text():
    v = re.search(r"^VERSION = '([^']+)'", open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                        'mkpatcher.py')).read(), re.M).group(1)   # (no import: the
    tag = os.environ.get('MODVER_TAG') or ('TEST' if is_test() else '')
    return ('MOD ' + v + (' ' + tag.upper() if tag else '')).encode('ascii')     # patcher's file checks)


ASM = r"""
mv_draw:                                ; SWOS_MainMenu's on-draw function
OMM_CHECK_
    pushad
    sub esp, 60                         ; the game's D0..D7, A0..A6 are memory: keep them
    mov esi, D0_
    mov edi, esp
    mov ecx, 15
    rep movsd
    mov dword [A0_], MV_TEXT
    mov dword [A0_ + 4], SMALLCHARS
    call TEXTW                          ; GetTextWidth -> D7
    movzx ecx, word [MENU_ + 10h]       ; the current menu's entries
    mov esi, MENU_ + 16h
.e: test ecx, ecx
    jz .draw
    cmp word [esi + 4], 0
    jne .n                              ; (invisible)
    movsx eax, word [esi + 14h]         ; entry x
    movzx edx, word [D0_ + 28]
    add edx, X_
    cmp edx, eax
    jle .n                              ; the line ends left of it
    movsx edx, word [esi + 18h]
    add eax, edx
    cmp eax, X_
    jle .n                              ; it ends left of the line
    movsx eax, word [esi + 16h]         ; entry y
    cmp eax, Y_ + H_
    jge .n                              ; below the line
    movsx edx, word [esi + 1Ah]
    add eax, edx
    cmp eax, Y_
    jg .x                               ; overlaps: not drawn
.n: add esi, 38h
    dec ecx
    jmp .e
.draw:
    mov dword [A0_], MV_TEXT
    mov dword [A0_ + 4], SMALLCHARS
    mov word [D0_ + 4], X_
    mov word [D0_ + 8], Y_
    mov word [D0_ + 12], COLOR_
    call DRAWTEXT
.x: mov esi, esp
    mov edi, D0_
    mov ecx, 15
    rep movsd
    add esp, 60
    popad
    ret
"""


def find(p):
    d1 = p.le.obj_bytes(1)
    d2 = p.le.obj_bytes(2)
    r = sacups.regs(d1)
    D0, A0 = r['D7'] - 28, r['A0']
    assert A0 == D0 + 32, (hex(D0), hex(A0))             # (D0..D7 then A0..A6: 15 dwords)
    P = lambda a: re.escape(struct.pack('<I', a))
    # SWOS_MainMenu: dd init, dd GlobalRetn, dd 0 (on draw), dd 5; -998, 0, 1; entry 0: 0, 40, 150, 16, type 2
    m = [x.start() for x in re.finditer(re.escape(struct.pack('<IIhhhhhhhH', 0, 5, -998, 0, 1, 0, 40, 150, 16, 2)), d2)]
    assert len(m) == 1, ('SWOS_MainMenu', m)
    menu = m[0] - 8
    assert not [f for f in p.le.fixups() if f[0] == 2 and f[1] == menu + 8]
    # DrawMenuTextCentered: push D1; push D2; push A0; push A1; call GetTextWidth; pop A1; pop A0; pop D2; pop D1;
    # add word [D7], 1; shr word [D7], 1
    c = [x.start() for x in re.finditer(rb'\xff\x35' + P(D0 + 4) + rb'\xff\x35' + P(D0 + 8) + rb'\xff\x35' + P(A0) +
                                        rb'\xff\x35' + P(A0 + 4) + rb'\xe8....\x8f\x05' + P(A0 + 4) + rb'\x8f\x05' + P(A0) +
                                        rb'\x8f\x05' + P(D0 + 8) + rb'\x8f\x05' + P(D0 + 4) + rb'\x66\x83\x05' + P(D0 + 28) +
                                        rb'\x01\x66\xd1\x2d' + P(D0 + 28) + rb'\x66\xa1' + P(D0 + 28) +
                                        rb'\x66\x29\x05' + P(D0 + 4) + rb'\xe9', d1, re.S)]
    assert len(c) == 1, ('DrawMenuTextCentered', c)
    m = re.compile(rb'\xff\x35....' * 4 + rb'\xe8', re.S).match(d1, c[0])
    textw = m.end() - 1 + 5 + struct.unpack_from('<i', d1, m.end())[0]          # (its call GetTextWidth)
    j = d1.index(b'\x66\x29\x05' + struct.pack('<I', D0 + 4) + b'\xe9', c[0]) + 7
    draw = j + 5 + struct.unpack_from('<i', d1, j + 1)[0]                        # (its jmp DrawMenuText)
    import namespr                                       # (MakePlayerNameSprite: mov [A0], offset numberBuffer;
    s = namespr.find(p)                                  #  mov [A1], offset smallCharsTable)
    ref = max(s['refs'])
    assert d1[ref + 4:ref + 6] == b'\xc7\x05' and struct.unpack_from('<I', d1, ref + 6)[0] == A0 + 4
    small = p.target(1, ref + 10)
    import zones
    return dict(menu=menu, centered=c[0], textw=textw, draw=draw, small=small, D0=D0, A0=A0, menu_cur=zones._current_menu(p))


def patch(p, at, lang, omm=None):
    """Code + text at obj1:at; returns the end. omm = (obj, offset) of mainbtn's 'Original main menu' byte (the
    patcher's option, 4.1: set = no line), None = a build without the main menu's world switch (the line always)."""
    import lepatch
    s = find(lepatch.LEPatch(bytes(p.le.data)))          # (the original bytes: patched sites elsewhere don't matter)
    t = text()
    sym = {'MENU_': s['menu_cur'], 'D0_': (2, s['D0']), 'A0_': (2, s['A0']), 'SMALLCHARS': s['small'],
           'TEXTW': (1, s['textw']), 'DRAWTEXT': (1, s['draw']), 'X_': (0, X), 'Y_': (0, Y), 'H_': (0, H),
           'COLOR_': (0, COLOR)}
    if omm:
        sym['OMM_'] = omm
    src = nasmcave.sub(ASM, 'OMM_CHECK_', '    cmp byte [OMM_], 0\n    je .on\n    ret\n.on:' if omm else '')
    src = src + 'MV_TEXT: db ' + ', '.join(str(b) for b in t + b'\0') + '\n'
    code, fix = nasmcave.assemble(src, at, sym)
    lab = nasmcave.labels(src, at, sym)
    assert not any(p.get(1, at, len(code)))
    p.put(1, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(1, at + o, t_obj, t_off)
    p.add_ptr(2, s['menu'] + 8, 1, lab['mv_draw'])
    p.put(2, s['menu'] + 8, struct.pack('<I', lab['mv_draw']))
    print(f"exe: main menu version line {t.decode()!r} (bottom left x {X} y {Y}, grey {COLOR}): on-draw obj1+{at:#x} ({len(code)} B), menu obj2+{s['menu']:#x}")
    return at + len(code)
TEST_VARS += ('FVGTP_OLD',)                        # 4.3 rc2 (MC 604): frview's rc1 fv_gtp (the save-corruption red twin)
BUILD_SWITCHES += ('FVGTP_OLD',)
