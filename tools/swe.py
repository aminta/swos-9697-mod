"""The competition engine's object, obj4 (engine step O, PLAN §19; CONVENTIONS 23bis). obj4 is the engine's alone: the
4.0.x minors keep obj3 (rule 23), so the engine's layout never races their chain.

    obj4+0     header: 'SWOS-ENG', u32 version, u32 -> obj4+0 (a self pointer: the harness finds obj4 in memory by
               the magic and checks it), u32 -> swe_init, u32 -> the arena, u32 the .bss size, u32 -> SWE_STATE
    obj4+0x40  swe.c's code + data (OBJ4_PAGES file pages)
    +32        (step W) u32 -> the world registry (swreg.py, obj4+REG_AT), u32 -> reg_enter, u32 -> reg_leave,
               u32 -> SEL_MODE, u32 -> REG_PREV; (W-modes M2) u32 -> SWE_CWORLD (the last contest's world), u32 -> SEL_CW
    tail       swe.c's .bss (the arena): zero-filled vsize; DOS/4GW does not zero it, swe_init does

patch.py adds the object (lepatch.add_object + OBJ4_PAGES pages) after obj3's; patch(p) links swe.c, sizes obj4 and
puts its base above obj3's end.

Step W: the game's first call into the engine. GoGetTeamsForPlay (FRIENDLY and the 3 DIY editors: one picker) calls
SelectTeamsFinalMenu; that call (chained: whatever it reaches now) goes to swe_sel_tramp in obj4, which calls
swe_sel_pre(M_FRIENDLY), the picker, swe_sel_post. In step W they only keep competitionsTable[254] as it was: the
picker lists what it listed before (W-modes adds World 2026-27). obj1 changes by that call's rel32 only."""
import os
import re
import struct

LANG = ['it']                  # (patch.py: the exe's language, for LOCK_LINE)
LOCK_LINE = {'it': 'UN SOLO MONDO PER COMPETIZIONE', 'en': 'ONE WORLD PER COMPETITION',   # W-modes M2's lock line
             'fr': 'UN SEUL MONDE PAR COMPETITION', 'de': 'NUR EINE WELT PRO WETTBEWERB'}  # (Davide 2026-11-04)
AV_LINES = {        # step 2.5 (texts frozen, Davide 2026-11-05): [NATIONAL, PRESET, SEASON], split into 2 rows by av_rows
    'it': ('NAZIONALI NON ANCORA DISPONIBILI PER QUESTO MONDO', 'AL MOMENTO NON CI SONO COMPETIZIONI PREDEFINITE PER QUESTO MONDO',
           'AL MOMENTO NON CI SONO STAGIONI PER QUESTO MONDO'),
    'en': ('NATIONAL TEAMS NOT YET AVAILABLE FOR THIS WORLD', 'NO PRESET COMPETITIONS FOR THIS WORLD AT THE MOMENT',
           'NO SEASONS FOR THIS WORLD AT THE MOMENT'),
    'fr': ('EQUIPES NATIONALES PAS ENCORE DISPONIBLES POUR CE MONDE',
           'AUCUNE COMPETITION PREDEFINIE POUR CE MONDE POUR LE MOMENT', 'AUCUNE SAISON POUR CE MONDE POUR LE MOMENT'),
    'de': ('NATIONALMANNSCHAFTEN F\x9aR DIESE WELT NOCH NICHT VERF\x9aGBAR', 'ZURZEIT KEINE STANDARDWETTBEWERBE F\x9aR DIESE WELT',
           'ZURZEIT KEINE SAISONS F\x9aR DIESE WELT')}
AV_ESC = {'it': 'ESCI', 'en': 'EXIT', 'fr': 'QUITTER', 'de': 'ENDE'}   # 4.1: ESCI next to ABBANDONA on the nationals'
                               # message (swe.c av_esc), the word the game's own lists show (Davide 06/11)
AV_KINDS = (1, 2, 0)           # swe.c AV_TXT[kind - 1] order: PRESET, SEASON, NATIONAL -> AV_LINES' index
AV_LEN, AV_WIDTH = 40, 300     # (swe.c AV_LEN; the rows' width = the list area's)
UE = '\x9a'                    # (the exe's own U-umlaut glyph, as titlelegs' R\x9aCKSP.)


def av_rows(text):
    """the message's 2 rows: the word break with the most even widths (complist.px), each within AV_WIDTH"""
    import complist
    w = text.split(' ')
    cuts = [(' '.join(w[:k]), ' '.join(w[k:])) for k in range(1, len(w))]
    a, b = min(cuts, key=lambda c: abs(complist.px(c[0]) - complist.px(c[1])))
    for r in (a, b):
        assert set(r) <= complist.FONT | {UE} and complist.px(r) <= AV_WIDTH and len(r) < AV_LEN, ('step 2.5 row', r, complist.px(r))
    return a, b


OBJ4_BASE = 5                  # (M2: 2 pages, the registry moved to swreg.REG_AT = 0x1800; 4.1 S2a: a 3rd, uesum.US_AT;
                               #  4.1 RC2: a 4th, swreg.USMENU_AT; 4.1 RC3: a 5th, swreg.UPRIZE2_AT)
OBJ4_PAGES = OBJ4_BASE         # (4.2 S1.3: patch.py raises it per build for lrank's pages at lrank.LR_AT)
MAGIC = b'SWOS-ENG'
VERSION = 3                    # (swe.c SWE_VERSION; 2 = step W, the registry; 3 = W-modes M2, the pickers' worlds)
CODE_AT = 0x40
ARENA = 0x8000                 # (swe.c SWE_ARENA)
SWC1_BASE = SWC1_SIZE = 32     # engine P: the career state item (swe.c SWC1: header 20 B + sections; grows by version)
SWEFILE = False                # 4.2: the engine's file layer linked (swefile.py, obj4+swreg.SWEFILE_AT): a consumer sets it
MARKET = True                  # 4.3: the CPU market linked (mkthook.py, obj4+swreg.MKTHOOK_AT): every build since 26/11 (ABI 11 vendoring; it runs in World 2026-27 careers only)
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'swe.c')
LABELS = {}


def pick_site(p):
    """obj1 offset of GoGetTeamsForPlay's `call SelectTeamsFinalMenu`: `mov byte [D0], 255; call ...; mov dword [A0], 0;
    call SetZeroFlag` (the one picker of FRIENDLY and the DIY tournament / cup / league editors)"""
    import re
    import sacups
    d1 = p.le.obj_bytes(1)
    rg = sacups.regs(d1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    ms = [m.start() + 7 for m in re.finditer(rb'\xc6\x05' + pk(rg['D7'] - 28) + rb'\xff\xe8.{4}\xc7\x05' + pk(rg['A0'])
                                             + rb'\x00\x00\x00\x00\xe8', d1, re.S)]
    assert len(ms) == 1, ms
    return ms[0]


def choose_site(p, site):
    """4.1 ESCI: GoGetTeamsForPlay's `mov [A6], offset chooseTeamsMenu; call ShowMenu` before the picker call (the
    team kinds menu: swe_sel_tramp goes back there, the rest of the function runs as the first time)"""
    import re
    import sacups
    d1 = p.le.obj_bytes(1)
    a6 = sacups.regs(d1)['A0'] + 24
    ms = [site - 0x80 + m.start() for m in re.finditer(rb'\xc7\x05' + re.escape(struct.pack('<I', a6)) + rb'.{4}\xe8',
                                                          d1[site - 0x80:site], re.S)]
    assert len(ms) == 1, ('GoGetTeamsForPlay: mov [A6], offset chooseTeamsMenu', ms)
    return (1, ms[0])


def key_site(p):
    """4.1 ESCI: GetKey's `sub [keyCount], 1; movzx ebx, byte [D0]; mov [lastKey], bx` (swe_av_kinds empties both
    before the kinds menu, as the game's own menus find them after a key is taken)"""
    import re
    d1 = p.le.obj_bytes(1)
    ms = [m.start() for m in re.finditer(rb'\x66\x83\x2d.{4}\x01\x0f\xb6\x1d.{4}\x66\x89\x1d', d1, re.S)]
    assert len(ms) == 1, ('GetKey: sub [keyCount], 1 .. mov [lastKey], bx', ms)
    return p.target(1, ms[0] + 3), p.target(1, ms[0] + 18)


def m2_sites(p, site):
    """W-modes M2's game addresses and call sites: {extern: (obj, off)} and [(obj1 call offset, tramp)]"""
    import re
    import sacups
    import careerworld
    import countries
    d1 = p.le.obj_bytes(1)
    rg = sacups.regs(d1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    d0, a0 = rg['D7'] - 28, rg['A0']
    ext = {'SWE_D0': p.target(1, site - 5)}          # (`mov byte [D0], 255` before the picker call)
    tt = [m.start() for m in re.finditer(rb'\x66\xa1.{4}\x66[\x09\x0b]\xc0\x78', d1[site - 0x80:site], re.S)]
    assert len(tt) == 1, tt                         # GoGetTeamsForPlay: mov ax, [teamsType]; or ax, ax; js out
    ext['SWE_TTYPE'] = p.target(1, site - 0x80 + tt[0] + 2)
    # SaveDIYFile: call nullsub; mov [D1], offset g_numSelectedTeams; mov ax, [numDiyTeams]; mov [D0], ax ..
    # (SavePresetCompetitionFile has the same body: SaveDIYFile = the one SaveContest calls after `mov [D0], '.DIY'`)
    sv = [m.start() for m in re.finditer(rb'\xe8.{4}\xc7\x05' + pk(d0 + 4) + rb'.{4}\x66\xa1.{4}\x66\xa3' + pk(d0), d1, re.S)]
    diy = [m.start() for m in re.finditer(rb'\xc7\x05' + pk(d0) + rb'YID\.', d1)]
    sv = [x for x in sv if any(re.search(rb'\xff\x35' + pk(a0) + rb'\xe8', d1[q:q + 0x40]) and
                               p.call_target(1, q + re.search(rb'\xff\x35' + pk(a0) + rb'\xe8', d1[q:q + 0x40]).start() + 6)
                               == (1, x) for q in diy)]
    assert len(sv) == 1, sv
    sv = sv[0]
    ext['SWE_NUMSEL'] = p.target(1, sv + 11)
    ext['SWE_NDIY'] = p.target(1, sv + 17)
    cf = [m.start() for m in re.finditer(rb'\xc7\x05' + pk(a0 + 4) + rb'.{4}', d1[sv:sv + 0x60], re.S)]
    assert cf, 'SaveDIYFile: mov [A1], offset competitionFileBuffer'
    ext['SWE_CFB'] = p.target(1, sv + cf[0] + 6)
    # LoadDIYFile: push [A0]; call SaveOptions; pop [A0]; mov [A1], offset competitionFileBuffer; call LoadFile
    ld = [m.start() for m in re.finditer(rb'\xff\x35' + pk(a0) + rb'\xe8.{4}\x8f\x05' + pk(a0) + rb'\xc7\x05' + pk(a0 + 4)
                                         + rb'.{4}\xe8', d1, re.S) if p.target(1, m.start() + 23) == ext['SWE_CFB']]
    tg = []                                         # LoadOldCompetitionMenu: cmp [D1], '.DIY'; jz diy; .. diy: push
    for m in re.finditer(rb'\x81\x3d' + pk(d0 + 4) + rb'YID\.(\x74.|\x0f\x84.{4})', d1, re.S):   # [A0]; call LoadDIYFile
        j = m.start(1)                              # (LoadPresetFile has the same body: the one that branch calls)
        j = j + 2 + d1[j + 1] if d1[j] == 0x74 else j + 6 + struct.unpack_from('<i', d1, j + 2)[0]
        if d1[j:j + 2] == b'\xff\x35' and d1[j + 6] == 0xE8:
            tg.append(p.call_target(1, j + 6))
    ld = [x for x in ld if (1, x) in tg]
    assert len(ld) == 1, ld
    ld = ld[0]
    pre = []                                        # its '.PRE' branch, right after: push [A0]; call LoadPresetFile
    for m in re.finditer(rb'\x81\x3d' + pk(d0 + 4) + rb'YID\.(\x74.|\x0f\x84.{4})', d1, re.S):
        for q in re.finditer(rb'\x81\x3d' + pk(d0 + 4) + rb'ERP\.(\x74.|\x0f\x84.{4})', d1[m.end():m.end() + 0x20], re.S):
            j = m.end() + q.start(1)
            j = j + 2 + d1[j + 1] if d1[j] == 0x74 else j + 6 + struct.unpack_from('<i', d1, j + 2)[0]
            if d1[j:j + 6] == b'\xff\x35' + struct.pack('<I', a0) and d1[j + 6] == 0xE8:
                pre.append(j + 6)
    assert len(pre) == 1, ('LoadOldCompetitionMenu: the preset load call', pre)
    ext['SWE_A0'] = p.target(1, ld + 2)
    calls = []                                      # their callers: push [A0]; call ..; pop [A0]; jnz
    for fn, tr in ((sv, 'swe_diy_save_tramp'), (ld, 'swe_diy_load_tramp')):
        cs = [m.start() + 6 for m in re.finditer(rb'\xff\x35' + pk(a0) + rb'\xe8.{4}\x8f\x05' + pk(a0) + rb'\x0f\x85', d1, re.S)
              if p.call_target(1, m.start() + 6) == (1, fn)]
        assert len(cs) == 1, (tr, cs)
        calls.append((cs[0], tr))
    calls.append((pre[0], 'swe_pre_load_tramp'))   # (a preset's file: no 'WM' block, so the base namespace back)
    if 'gametype' in careerworld.SITES and 'w_ns_menu' in careerworld.LABELS:
        ext['SWE_GTYPE'] = careerworld.SITES['gametype']
        stfm = p.call_target(1, site)               # SelectTeamsFinalMenu's entry: an earlier patch's jmp (chained:
        if p.get(*stfm, 1) == b'\xe9':              # menulevels' ml_reset)
            assert stfm[0] == 1, ('SelectTeamsFinalMenu entry', stfm, p.get(*stfm, 5))
            calls.append((stfm[1], 'swe_stfm_tramp'))
        else:                                       # (4.1: a build with no league of groups - world_ns' test recipe -
            assert p.get(*stfm, 3) == b'\x66\xc7\x05', ('SelectTeamsFinalMenu entry', stfm, p.get(*stfm, 5))
            print('exe: SelectTeamsFinalMenu entry not hooked (no menulevels): no swe_stfm_guard')   # has no
                                                    # ml_reset there; the release recipe always has it)
    import mainbtn                                  # (M3) the career's team choice: ChooseTeamsDialog's picker call
    if mainbtn.CHOOSE[0]:                           # after mb_d0 (a build with the main menu's world switch)
        ch = mainbtn.CHOOSE[0]
        assert p.get(1, ch['site'], 1) == b'\xe8', ('ChooseTeamsDialog picker call', hex(ch['site']))
        ext['MB_HDR'], ext['MB_STR'], ext['MB_ISTR'] = ch['HDR'], ch['STR'], ch['ISTR']
        ext['MB_OMM'] = mainbtn.OMM[0]              # (4.1: the patcher's 'Original main menu' byte, set_w)
        calls.append((ch['site'], 'swe_car_tramp'))
        nat = careerworld.SITES.get('nat')
        if nat:                                     # (M3: the coach nationality list after the team choice)
            ext.update({'CW_' + k: v for k, v in nat.items()})
    import historic                                 # SelectTeamsReinit's names call (historic's hist_names, chained)
    ext['SWE_CT'] = (2, countries.CT[0])
    if 'EF_VARS' in historic.LBL:                   # (hist_names: the first entry in EF_VARS; host tests: no build)
        ext['SWE_EFV'] = (1, historic.LBL['EF_VARS'])
    calls.append((historic._names_call(p)[0], 'swe_names_tramp'))
    if 'w_ns_menu' in careerworld.LABELS:           # careerworld w_ns_menu: mov eax, ecx; call w_ns_set
        wm = careerworld.LABELS['w_ns_menu']
        code = p.get(1, wm, 0x80)                   # (the mod's code: the patched bytes)
        ns = [wm + k + 2 for k in range(0x7d) if code[k:k + 3] == b'\x89\xc8\xe8'
              and p.call_target(1, wm + k + 2) == (1, careerworld.LABELS['w_ns_set'])]
        assert len(ns) == 1, ns
        calls.append((ns[0], 'swe_ns_tramp'))
    return ext, calls


W0_YEAR = b' 96-97'                    # 4.1 (Davide 06/11, option A): MONDO 1996-97's buttons = the continent + the year


W0_YR_N = 8                             # (swe.c W0_YR pairs)


def w0_proxies(p, at, syms):
    """W-modes M2: the 1996-97 world's continent proxies (mkseason.W0_IDS) = copies of the game's continent records
    as the build left them (their cups' pointers dd .., -1 with their fixups, then the country ids .. FF), in obj4 after
    the registry. 4.1 (option A: the button only): each proxy's countriesTable entry = a copy of the game's record
    (continent byte, NAME, ADJ), so its NAME pointer is its own: swe.c swe_names_post shows the button of that pointer
    as the paired text NAME + W0_YEAR (W0_YR: proxy NAME, year text), STORICO > MONDO 1996-97 reads 'EUROPA 96-97';
    the picker titles (GetCountryName: the same NAME) and the game's own continents keep their names. Returns the end."""
    import countries
    import mkseason
    comp, ct = countries.COMP[0], countries.CT[0]
    yr = 0
    for cid, c in mkseason.W0_IDS:
        sobj, src = p.target(2, ct + 4 * c)
        rec = bytes(p.get(sobj, src, 64))
        name, adj = rec[1:].split(b'\0')[:2]
        new = rec[:1] + name + b'\0' + adj + b'\0' + name + W0_YEAR + b'\0'
        assert at + len(new) <= 0x1000 * OBJ4_PAGES, 'world 0 proxies: past obj4'
        assert yr < W0_YR_N, 'swe.c W0_YR: more proxies than pairs'
        p.put(4, at, new)
        p.remove(2, ct + 4 * cid)
        p.add_ptr(2, ct + 4 * cid, 4, at)
        p.add_ptr(4, syms['W0_YR'][1] + 8 * yr, 4, at + 1)
        p.add_ptr(4, syms['W0_YR'][1] + 8 * yr + 4, 4, at + 3 + len(name) + len(adj))
        yr += 1
        at = (at + len(new) + 3) & ~3
        sobj, src = p.target(2, comp + 4 * c)
        k = 0
        while struct.unpack('<i', p.get(sobj, src + k, 4))[0] != -1:
            try:
                p.add_ptr(4, at + k, *p.target(sobj, src + k))
            except AssertionError:
                p.put(4, at + k, p.get(sobj, src + k, 4))
            k += 4
        e = k + 4
        while p.get(sobj, src + e, 1) != b'\xff':
            e += 1
        assert at + e + 1 <= 0x1000 * OBJ4_PAGES, 'world 0 proxies: past obj4'
        p.put(4, at + k, p.get(sobj, src + k, e + 1 - k))
        p.add_ptr(2, comp + 4 * cid, 4, at)
        at = (at + e + 1 + 3) & ~3
    if mkseason.W0_IDS:
        print(f'exe: world 0 (the 1996-97 game) continent proxies {[x for x, _ in mkseason.W0_IDS]} in obj4 up to {at:#x}')
    return at


def imports():
    """Engine P 3: the load-only items (engine.retire_item), in the trailer's order (EN_FOUND + EN_NS + k): [(name, k,
    offset in SWE_IMP or None when the item keeps its old place, ITEM_AT)], SWE_IMP's size. swe.c sees -DIMPK_<name>=k
    (its found byte, SWE_ENF[k]) and -DIMP_<name>=offset; its import routine runs in swe_st_load on a save from before
    P."""
    import engine
    out, at = [], 0
    for k, n in enumerate(sorted(engine.RETIRED)):
        assert n.isalnum(), n
        if n in engine.ITEM_AT:
            out.append((n, k, None))
        else:
            out.append((n, k, at))
            at = (at + engine.RETIRED[n][0] + 3) & ~3
    return out, at


def cstart_site(p):
    """obj2 offset of the career menu's NEW CAREER on-select pointer (-> ChooseTeamAndStartCareer: call
    SelectTeamToManage; cmp [A0], 0; jz; call InitCareer; mov [A6], contestMenu; jmp ActivateMenu), the original
    exe's fixup; one only (orig IT 0xb4a32 -> obj1 0x23f4d)"""
    import re
    d1 = p.le.obj_bytes(1)
    pat = re.compile(rb'\xe8.{4}\x83\x3d.{4}\x00(?:\x0f\x84.{4}|\x74.)\xe8.{4}\xc7\x05.{8}\xe9', re.S)
    fx = [f for f in p.le.fixups() if f[0] == 2 and f[3] == 1 and f[4] is not None]
    hits = sorted({f[4] for f in fx if pat.match(d1, f[4])})
    assert len(hits) == 1, ('swe: ChooseTeamAndStartCareer not found once', [hex(h) for h in hits])
    sites = [f[1] for f in fx if f[4] == hits[0]]
    assert len(sites) == 1, ('swe: NEW CAREER on-select pointer not found once', [hex(x) for x in sites])
    return sites[0]


def patch(p):
    """links swe.c into obj4 (after obj3's vsize / base are final), the world registry (swreg.py) and the picker's
    trampoline; returns the code's end"""
    import cobj
    import careerworld
    import swreg
    assert len(p.le.objs) == 4 and p.le.obj(4).npages == OBJ4_PAGES, 'obj4 not added (patch.py)'
    pages = 0x1000 * OBJ4_PAGES                     # (4.1: a 3rd page above the registry's end, uesum's -
    assert pages == p.le.obj(4).npages * 0x1000 and swreg.REG_AT < swreg.OBJ4_END <= swreg.UESUM_AT < pages   # swreg.UESUM_AT)
    room = swreg.BSS_AT                             # 4.2 (MC 16/11): swe.c's .bss at a FIXED obj4 offset above every band (test
    shift = int(os.environ.get('SWE_BSS_SHIFT') or '0', 0)          # (test builds only: bss_at_saves' second build)
    if shift:
        import modver
        assert modver.is_test() and shift % 0x1000 == 0, ('SWE_BSS_SHIFT: a test switch, page-aligned', shift)
        room += shift
    assert pages <= room and room % 0x1000 == 0, ('swe: obj4 file pages past BSS_AT', hex(pages), hex(room))   # ones too)
    site = pick_site(p)
    pick = p.call_target(1, site)                   # (chained: the picker call as earlier patches left it)
    ns = 'w_ns_set' in careerworld.LABELS and careerworld.NS.get('info')
    ext = {'SWE_REG': (4, swreg.REG_AT), 'SWE_PICK': pick, 'SWE_CHOOSE': choose_site(p, site)}
    ext['SWE_KEYCOUNT'], ext['SWE_LASTKEY'] = key_site(p)
    if ns:
        ext['w_ns_set'] = (1, careerworld.LABELS['w_ns_set'])
    m2, calls = m2_sites(p, site)                   # (W-modes M2: chained, as the picker call)
    ext.update(m2)
    chain = {'swe_diy_save_tramp': 'SWE_SAVEDIY', 'swe_diy_load_tramp': 'SWE_LOADDIY', 'swe_pre_load_tramp': 'SWE_LOADPRE', 'swe_ns_tramp': 'SWE_NSSET',
             'swe_stfm_tramp': 'SWE_STFM', 'swe_names_tramp': 'SWE_NAMES', 'swe_car_tramp': 'SWE_CARPICK'}
    import historic
    if historic.CALLS:                              # step 2.5: the preset / season selectors' picker calls
        calls += [(historic.CALLS[0], 'swe_pre_tramp'), (historic.CALLS[1], 'swe_sea_tramp')]
        chain.update(swe_pre_tramp='SWE_PREPICK', swe_sea_tramp='SWE_SEAPICK')
    for cs, tr in calls:
        ext[chain[tr]] = p.call_target(1, cs)
    import s6sea
    s6 = historic.CALLS and s6sea.on()             # S6a (4.3): world seasons, s6sea.c's own band (swe.c: the mode rules)
    if not ns:
        calls = [c for c in calls if c[1] not in ('swe_ns_tramp', 'swe_stfm_tramp')]
    if 'W_FNAT' in careerworld.LABELS:              # step 2.5: the friendly / DIY nationals' world (w_tmap)
        ext['CW_FNAT'] = (1, careerworld.LABELS['W_FNAT'])
    if careerworld.SITES.get('slt'):                # engine P: the career's world byte, SWC1's header
        so, soff = careerworld.SITES['slt']
        ext['SWE_CWB'] = (so, soff + careerworld.WORLD_BYTE)
    import benchx
    if 'TRAIN' in benchx.INFO:                      # 4.2 kits: swe_match_w27's training-game test (g_trainingGame)
        ext['SWE_TRAIN'] = benchx.INFO['TRAIN']
    if careerworld.SITES.get('season') is not None:     # engine P 5: the season (the game's seasonPlaying byte)
        ext['SWE_SEASON'] = (2, careerworld.SITES['season'])
    imp, imp_size = imports()                       # engine P 3: the load-only items' slots / found bytes
    if imp:
        import trailer
        ext['SWE_ENF'] = (1, trailer.LABELS['EN_FOUND'][1] + trailer.INFO['EN_NS'])
    flags = (('-DNS',) if ns else ()) + (('-DSTFM',) if 'SWE_STFM' in ext else ()) + (('-DNAT',) if 'CW_PLNAT' in ext else ()) + (('-DMB',) if 'MB_STR' in ext else ()) + (('-DOMM',) if 'MB_OMM' in ext else ()) + (('-DFNAT',) if 'CW_FNAT' in ext else ()) + (('-DAV',) if 'SWE_PREPICK' in ext else ()) + ((f'-DSEA_BOX={__import__("mkseason").SEASONS}',) if s6 else ()) + (('-DCWB',) if 'SWE_CWB' in ext else ()) + (('-DSEAS',) if 'SWE_SEASON' in ext else ()) + (('-DTRAIN',) if 'SWE_TRAIN' in ext else ()) + (f'-DSWC1_SIZE={SWC1_SIZE}',) + (('-DSWC1_BSS',) if SWC1_SIZE > SWC1_BASE else ())
    import s7swap
    if s7swap.on():                                 # 4.2 S7: s7swap.c's ORIG buffers (the two league files as read)
        flags += (f'-DS7_ORIG_SZ={swreg.S7_ORIG_SZ}',)
    import cdkn
    if cdkn.on():                                   # 4.2 S2 knockouts: cdkn.c's work area in this .bss (MC 14/11)
        flags += (f'-DCDKN_WORK_SZ={cdkn.WORK_SZ}',)
    import fpad
    if fpad.on():                                   # 4.2 fixture port P2: fpad.c's state (FP_PORT, FP_ST) in .bss
        flags += (f'-DFPORT_ON={fpad.PORT_SIZE}', f'-DFP_ST_SZ={fpad.ST_SIZE}', f'-DFP_SAVE_SZ={fpad.SAVE_SIZE}', f'-DFP_ML_SZ={fpad.ML_N * fpad.ML_SIZE}')
    import dbedx
    if dbedx.on():                                  # 4.3 DATABASE editor: dbovl.c's state (DBO_BUF ...) in .bss
        flags += (f'-DDBO_BUF_SZ={dbedx.BUF_SZ}',)
    import frnd
    if frnd.on():                                   # 4.2 friendlies: frstep.c's FRSS slice buffer (FR_BUF)
        flags += (f'-DFRND_BUF={frnd.BUFSZ}',)
    if os.environ.get('SWEFILE_TEST') == '1':         # 4.2: the file layer's self-test buffers + SWEF_HOOK (swefile.py)
        flags += ('-DSWEFILE_TEST',)
    if imp:
        flags += (f'-DIMP_N={len(imp)}', f'-DSWE_IMP_SIZE={max(imp_size, 4)}') + tuple(
            d for n, k, off in imp for d in (f'-DIMPK_{n}={k}',) + ((f'-DIMP_{n}={off}',) if off is not None else ()))
    # 4.2 rc (MC 15/11 GO): swe.c ALONE at -Oz - 42-import's picker took it 52 B past REG_AT at -Os; -Oz frees ~490 B
    # (menu / picker / save-load / season hooks, no per-frame code). Never the rules library (sr_*, market): asserted.
    _inc = re.findall(r'^\s*#\s*include\s+"([^"]+)"', open(SRC).read(), re.M)
    assert os.path.basename(SRC) == 'swe.c' and _inc == ['cstack.h'], ('swe: -Oz is for swe.c alone', SRC, _inc)
    flags += ('-Oz',)
    syms, end, bss = cobj.link(p, cobj.compile_c(SRC, flags), CODE_AT, (4, room), externs=ext, limit=swreg.REG_AT,
                               text_obj=4)
    assert swreg.REG_AT - end >= 256, ('swe: the engine code needs >= 256 B free before REG_AT (MC 15/11)', hex(end))
    arena = syms['SWE_ARENA_AT']
    import swefile
    if swefile.on():                                # 4.2: the file layer's own range (page 18; dormant: nothing)
        swefile.patch(p, syms)
    import mkthook
    if mkthook.on():                                # 4.3: the CPU market's hooks (page 20), on the file layer
        mkthook.patch(p)
    import engine                                   # engine P: SWC1 and its hooks (trailer.late binds them)
    engine.ITEM_AT['SWC1'] = syms['SWC1']
    engine.CALL_AT['swe_st_save'] = syms['swe_st_save']
    engine.CALL_AT['swe_st_load'] = syms['swe_st_load']
    if 'swe_st_new' in syms:                        # (SWC1_BSS: a registry shape; patch.py's after_new)
        engine.CALL_AT['swe_st_new'] = syms['swe_st_new']
    for n, k, off in imp:                           # (a load-only item with no old place: its SWE_IMP slot)
        if off is not None:
            engine.ITEM_AT[n] = (syms['SWE_IMP'][0], syms['SWE_IMP'][1] + off)
    if 'NAT_X' in syms:                             # M3: careerworld.NAT_ERA's pairs for the two lists
        import careerworld
        code = careerworld.nat_codes(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'orig',
                                                  'ENGLISH.EXE'))
        era, today = (set(bytes(p.get(*ext[k], 256)).split(b'\xff')[0]) for k in ('CW_NATORD', 'CW_NATORD27'))
        to27, toera = careerworld.nat_maps(code, era, today)
        for nm, pairs, cap in (('NATMAP27', to27, 32), ('NATMAPERA', toera, 64)):
            assert 2 * len(pairs) + 1 <= cap, (nm, pairs)
            p.put(*syms[nm], bytes(x for pr in pairs for x in pr) + b'\xff')
        cobj.add_ptr(p, 60, *syms['NAT_X'], 4)
    import complist
    lk = LOCK_LINE[LANG[0]]
    assert set(lk) <= complist.FONT and complist.px(lk) <= 280 and len(lk) < 48, ('lock line', lk, complist.px(lk))
    p.put(*syms['LOCK_TXT'], lk.encode('latin-1') + b'\0')
    if 'AV_TXT' in syms:                            # step 2.5: the messages' rows, the exe's language
        lines = AV_LINES[LANG[0]]
        buf = b''.join((r.encode('latin-1') + b'\0').ljust(AV_LEN, b'\0') for k in AV_KINDS for r in av_rows(lines[k]))
        p.put(*syms['AV_TXT'], buf)
        esc = AV_ESC[LANG[0]]
        assert set(esc) <= complist.FONT and complist.px(esc) <= 58 and len(esc) < 12, ('ESCI', esc)   # (ABBANDONA's 62 px)
        p.put(*syms['AV_ESC'], esc.encode('latin-1') + b'\0')
    assert arena[0] == 4 and bss >= ARENA
    p.put(4, 0, MAGIC + struct.pack('<I', VERSION))
    cobj.add_ptr(p, 12, 4, 0, 4)
    cobj.add_ptr(p, 16, *syms['swe_init'], 4)
    cobj.add_ptr(p, 20, *arena, 4)
    p.put(4, 24, struct.pack('<I', bss))
    cobj.add_ptr(p, 28, *syms['SWE_STATE'], 4)
    cobj.add_ptr(p, 32, 4, swreg.REG_AT, 4)
    for k, nm in enumerate(('reg_enter', 'reg_leave', 'SEL_MODE', 'REG_PREV', 'SWE_CWORLD', 'SEL_CW')):
        cobj.add_ptr(p, 36 + 4 * k, *syms[nm], 4)
    rend = swreg.patch(p, lambda off, tobj, toff: cobj.add_ptr(p, off, tobj, toff, 4))
    w0_proxies(p, rend, syms)
    for cs, tr in [(site, 'swe_sel_tramp')] + calls:
        if p.rel_target(1, cs + 1):
            p.remove(1, cs + 1)
        p.add_rel(1, cs + 1, *syms[tr])
    if s6:                                          # (after swe_sea_tramp's call: s6_sea_tramp chains to it)
        s6sea.patch(p, syms)
    if 'swe_cstart' in syms:                        # (SWC1_BSS, a registry shape: NEW CAREER first resets SWC1's world
        cs = cstart_site(p)                         # and the registry - MC 13/11, S7 newafter; dormant: untouched)
        prev = p.target(2, cs)
        p.retarget(2, cs, *syms['swe_cstart'])
        p.put(2, cs, struct.pack('<I', syms['swe_cstart'][1]))
        cobj.add_ptr(p, syms['SWE_CSTART'][1], prev[0], prev[1], 4)
    p.set_vsize(4, room + bss, bss=room + bss - pages)    # (the zero-filled tail: the unused pages up to BSS_AT + .bss)
    p.set_base_after(4)
    LABELS.clear()
    LABELS.update({k: v for k, v in syms.items()})
    print(f'exe: obj4 (engine) code obj4+{CODE_AT:#x}..{end:#x} of {swreg.REG_AT:#x}, .bss {bss:#x} B (the C stack '
          f'SWE_CSTACK obj4+{syms["SWE_CSTACK"][1]:#x}); the picker '
          f'call obj1+{site:#x} -> swe_sel_tramp obj4+{syms["swe_sel_tramp"][1]:#x} -> {pick[0]}:{pick[1]:#x}; M2 calls '
          + ', '.join(f'{cs:#x} -> {tr}' for cs, tr in calls))
    return end
