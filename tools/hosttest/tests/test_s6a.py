"""S6a (4.3, MC 15/11): world SEASONs - the gate sites' audit (internal/handoff/s6a-audit.md) as a static check.

test_s6a_sites (no build): every `cmp word [GAMETYPE], 4` / `call W_GT` (careerworld: `call w_gt`) in tools/*.py is
classified: W sites (a world rule: a career or a world SEASON) call W_GT, C sites (career-only: the career club's
menus, kits, sacking, records, supercups) keep the career test. A new gate site anywhere fails until it is put in one
list (each entry: module, the label the site follows - the nearest `name:` / `.local:` line above it)."""
import os
import re

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

W = {('benchnum', 'bn_world'), ('careerworld', 'w_noaway'), ('careerworld', 'w_tmap'), ('dplay', 'dp_find'),
     ('fmtpage', '.out'), ('gplay', '.nm'), ('gplay', 'gp_s3due'), ('gplay', 'gp_gf'), ('gplay', 'gp_adv'),
     ('gplay', 'gp_find'), ('gplay', 'gp_cup12'),
     ('lgreal', 'lg_init'), ('lpreal', 'lr_draw'), ('simdraw', 'sd_site'), ('statecup', 'sc_pick'),
     ('stoppage', 'st_caps'), ('winners', 'wn_load'), ('worldpool', 'wp_load'), ('zones', '.k'), ('ripool', 'ri_load'),
     ('ripool', '.x'), ('split', '.f')}
OWN = {('careerworld', 'w_gt'), ('split', '.clean')}   # w_gt itself; split's league init (gameType 3 or 4: the byte)
C = {('gplay', 'gp_notin'), ('gplay', 'cf_a6'), ('gplay', 'cf_mem'), ('gplay', 'gp_cdmem'),   # (S6a: the career
     # club's rules - CAREERTEAM / SEASONPLAYING: rule 11, the later seasons' fixed list, Coppa D membership)
     ('gplay', 'gp_mgr'), ('gplay', 'gp_hum'),   # (S6a (c): a career's CAREERTEAM, else the SEASON's human clubs)
     ('careerworld', 'w_ntw'),   # (43-bxfix 1/12: ('benchx', '.car') / ('benchx', 'bx_xnamed') dropped - row 107's rewrite (c1c83d7) replaced their `cmp word [GAMETYPE], 4` by a gameType-3 + world test (benchx: SEASON takes the real bench))
     ('careerworld', 'w_nc'),
     ('careerworld', 'w_dok'), ('careerworld', 'w_se'), ('gplay', 'gp_mrec'), ('gplay', 'gp_sack'), ('gplay', '.e'),
     ('gplay', 'gp_sc'), ('gplay', 'gp_scgl'), ('gplay', 'vc5_lay'), ('gplay', '.e8'), ('kitcolors', 'km_mode'),
     ('kitcolors', 'km_keep'), ('kits', 'kk_club'), ('kits', 'kk_rec'), ('kits', 'kk_human'),   # (4.3 kk_human: a career's kept keeper kit goes to the human side only)
      ('quietend', 'qe_call'), ('winners', '.close'),
     ('winners', '.x'),
     ('gplay', '.free'),   # (4.3 REGISTRO F2, Enzo: site A - refresh the management record's slot-3 line before a
     # career's freeze; the management record is the career club's, rule C)
     ('gplay', '.f0'), ('gplay', '.t'),   # ('.f0': gp_install's .free site, its label after row 122's ct_s3out hook, 4.3)
     ('nasmcave', None)}   # (rc4, MC 21/11: nasmcave's WGT_STUB - a world-less build's `call W_GT` becomes the pre-S6a
     # `cmp word [GAMETYPE], 4` = w_gt with world byte 0, ZF = 1 only in a career. Proof: test_wgt_stub (stub = cmp;
     # world build without W_GT errors; a defined W_GT wins; test_wgt_sites_were_cmp4))   # (S6a (A), 4.2: gp_install's slot-4 CAREERTEAM swap and gp_hrest_c - a career
     # keeps the original path (careerTeam, no flag reset); the other branch is a world SEASON's own (proof:
     # swostest world_season_ko 6/6, world_title_mlt / _ita))
LAB = re.compile(r'^(\.?[A-Za-z_][\w.]*):')


def _sites():
    out = []
    for f in sorted(os.listdir(TOOLS)):
        if not f.endswith('.py'):
            continue
        lab = None
        for n, ln in enumerate(open(os.path.join(TOOLS, f), errors='replace'), 1):
            m = LAB.match(ln)
            if m:
                lab = m.group(1)
            code = ln.split(';')[0]
            if 'cmp word [GAMETYPE], 4' in code:
                out.append((f[:-3], lab, n, 'C'))
            elif re.search(r'\bcall (W_GT|w_gt)\b', code):
                out.append((f[:-3], lab, n, 'W'))
    return out


def test_s6a_sites():
    bad, seen = [], {'W': set(), 'C': set()}
    for mod, lab, n, kind in _sites():
        key = (mod, lab)
        if key in OWN:
            continue
        seen[kind].add(key)
        want = 'W' if key in W else 'C' if key in C else None
        if want is None:
            bad.append(f'{mod}.py:{n} after {lab}: a new {kind} gate site, not classified (s6a-audit.md, this test)')
        elif want != kind:
            bad.append(f'{mod}.py:{n} after {lab}: {kind}, the audit says {want}')
    for kind, lst in (('W', W), ('C', C)):
        for key in sorted(lst - seen[kind]):
            bad.append(f'{key}: listed {kind}, no such site')
    assert not bad, bad
    return True, f"{len(seen['W'])} W sites call W_GT, {len(seen['C'])} C sites keep the career test"


def test_s6a_registry():
    """The SEASON picker's worlds = the registry's: s6sea.c s6_sea_pre lists a default world only when its record has
    M_SEASON, and swreg gives it to every world (SEASON_WORLDS) - with the release packs (world5tm-h3p)."""
    import sys
    sys.path.insert(0, TOOLS)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_seaw0
    test_seaw0._release_packs()
    if not os.environ.get('SEASON_PACKS'):
        return True, 'SKIP: no release packs'
    import swreg
    assert swreg.SEASON_WORLDS
    ws = swreg.worlds()
    no = [n for n, _, _, _, modes, _, _, _ in ws if not modes & swreg.M_SEASON]
    assert not no, f'worlds without M_SEASON: {no}'
    src = open(os.path.join(TOOLS, 's6sea.c')).read()
    assert 'if (!r || !(r[6] & M_SEASON))' in src and 'swe_sel_pre(M_SEASON)' in src, 's6_sea_pre: not the registry'
    return True, f'{len(ws)} worlds, all M_SEASON: ' + ', '.join(f'{n} ({y})' for n, _, _, _, _, y, _, _ in [
        (w[0], 0, 0, 0, 0, w[3], 0, 0) for w in ws])


# MC 15/11 item 2: a site that reads CAREERTEAM (the career club's team word) is C by default; a W site (world SEASONs
# too) may read it only with a proof. The guard reads the BUILT exe: every LE fixup that targets CAREERTEAM and is not
# one of the original exe's, attributed to the nearest preceding label of ITALIAN.syms.json (HOSTTEST_SYMS=1 builds;
# code before any label of its object: '?objN'). Each (module, label) has its count and class here: 'C' = reached only in a
# career (a C gate, or a career-only menu / path), 'W:<proof>' = reached from a W site in a world SEASON with the
# scenario that proves it, 'W?' = reached from a W site, proof pending (MC item 2). A new read, or one more than
# listed, FAILs. HT_S6_SYMS=<build dir> (default c/HTW, mkfixtures.sh's release-recipe build).
CT_READS = {   # S6a (c), MC 15/11: GP_MGR / GP_IN.mgr and split's 'SH' block + FASE 1 capture take the manager's club
    # from gplay gp_mgr: CAREERTEAM in a career (its only read, behind GAMETYPE == 4), else the SEASON's own human
    # club from SELTEAMS (teamControls != 1, survives .SEA) or 0. Proof: swostest world_season_mgr (gp_gf / gp_adv /
    # Coppa D identical with CAREERTEAM 0 / two stale clubs, all-CPU + one-human, .SEA reload before the GF).
    ('?obj2', ''): (1, 'C'), ('?obj3', ''): (4, 'C'), ('careerworld', 'w_kits'): (1, 'C'),
    # 4.3 row 116 (Shaved, MC 631): SYMS.BU_ENTRY 6 -> 7 = kits.py's page-17 KEEPKIT code (the kits labels are obj 0,
    # so the scan files its obj4 reads here): the club by its WORD, never its name - kk_home (movzx eax, word
    # [CAREER_TEAM] + mov dl, [CAREER_TEAM]: the home word / file of a KEEPKIT v2 record; callers kk_keep = SEMPRE in a
    # career, kk_rec after kk_club's GAMETYPE 4 gate) and kk_club (gated); the two old mov ah, [CAREER_TEAM] gone. C.
    ('ctview', 'cv_init'): (1, 'C'), ('difficulty', 'SYMS.BU_ENTRY'): (7, 'C'),
    ('difficulty', 'SYMS.PREV_RET'): (4, 'C'), ('dplay', 'dp_end'): (1, 'C'), ('dplay', 'dp_lend'): (1, 'C'),
    ('gplay', 'cf_a6'): (1, 'C'), ('gplay', 'cf_mem'): (1, 'C'), ('gplay', 'gp_cdmem'): (1, 'C'),
    ('gplay', 'gp_mgr'): (1, 'C'), ('gplay', 'gp_notin'): (1, 'C'), ('gplay', 'gp_sack'): (1, 'C'),
    ('gplay', 'gp_sc'): (1, 'C'), ('lrank', 'lr_res'): (1, 'C'),
    ('t3', 't3_go'): (1, 'C'), ('t3', 't3_list'): (1, 'C'), ('t3', 't3_sign'): (1, 'C'),
    ('uprize', 'up_ko'): (1, 'C'), ('uprize', 'up_lp'): (1, 'C'),
    ('uprize', 'up_res'): (2, 'C'), ('winners', 'WN_FN'): (5, 'C'), ('xbrowse', 'vs_init'): (1, 'C'),
    ('xbrowse', 'xs_tail'): (1, 'C'),
    # S6a (A), 4.2 (Davide 16/11): gp_install's slot-4 cseg_8B2D3 call - push / poke / pop of CAREERTEAM around it,
    # the poke only when GAMETYPE != 4 (a world SEASON: its human club in the ko, else the ko's first entrant), so
    # the game's placeholder team words are a loaded club; a career's value never changes. Proof: world_season_ko
    ('gplay', 'gp_install'): (3, 'C'),
    # MC 17/11 (Shaved, tc1b / tc1c): careerTeam's ADDRESS as a constant in the career file's own save / load and the squad
    # numbers - never "who manages": all C. w_loadcopy 2 (since d54bd67, 3.3.3: a .CAR's competition dwords that are
    # careerTeam - selTeamsPtr re-based on the cache; LoadCareerFile only) and benchnum BN_TEAMS 2 (3.2.5: careerTeam's
    # record in the renumbering table, copies of PlayMatchMenuSwapPlayers' compare; bn_world: careers in squad-number
    # worlds) are NOT new: the nearest-label scan put them on uefaq SYMS.W_QON / shirtnum SPRIDX (constants, not code)
    # until tc1b exported the tails labels and benchnum its own. w_save_tail 1 is new (a346737): the inverse of w_loadcopy
    # on SaveCareerFile (the canonical file: careerTeam - NEWSEL -> careerTeam - OLDSEL).
    ('careerworld', 'tails.w_save_tail'): (1, 'C'), ('careerworld', 'tails.w_loadcopy'): (2, 'C'),
    # 4.3 row 116 (Shaved, MC 631): BN_TEAMS 2 -> 4 = kitcolors' career-cave km_mode / km_keep (no syms of their own:
    # filed under the label before them), the edited / slot team's word compared with careerTeam's (cmp ax/dx,
    # [CAREER_TEAM]) instead of the name at CAREER_TEAM + 5 - a renamed club keeps SEMPRE. km_mode after its
    # GAMETYPE 4 gate, km_keep only with KM_ALWAYS (set in a career only). C.
    ('benchnum', 'BN_TEAMS'): (4, 'C'),
    # 4.3 shirt-16 (f95ea78 / 602a16c, MC item): bn_buy's and bn_new's `mov ebx, CT` = careerTeam's ADDRESS for bn_big
    # (the career club's 16 places: real squad numbers 17..99) - C. bn_buy runs after the career purchase only
    # (cseg_56379); bn_new (MC 137: its own label - extern aliases EXT.* are skipped by the scan) frees only a record inside
    # careerTeam's 32 slots (the range / remainder guard), else leaves the game's 16; its callers: the career's trial
    # players (cseg_64B80), fillers (cseg_52956), t3_sign (the career's youth page). Proof: swostest trial_shirt_car
    # (trial + youth), buy_shirt_big, giovani_t3, bench_numbers.
    ('benchnum', 'bn_buy'): (1, 'C'), ('benchnum', 'bn_new'): (1, 'C'),   # (MC 137: class C accepted)
    # MC 20/11 (4.2 rc1, 900681f vs 014efe8): 49 -> 50 sites. ONE new site, obj4 0x1292d = s7swap.c run()'s career-club
    # crossing, put_slot(S7_CTEAM, ...) (careerTeam's ADDRESS: the record moved to its new row, option B, MC 13/11) - the
    # same source line as before, the redraw C build (-Oz) emits its tail twice; reached only from s7_season (a career
    # whose registry is this build's): C. The other 5 labels are OLD sites re-attributed by the nearest-label scan (rc1
    # exports more labels; obj1 / obj2 / obj3 counts unchanged, obj4 +1): the same reads, C as listed above.
    ('s7swap', 'RI_HINTN'): (3, 'C'), ('fpmlv', 'FV_TF'): (3, 'C'), ('gkinj', 'SYMS.gk_903'): (1, 'C'),
    ('gplay', 'csyms.cup_rule'): (1, 'C'), ('practice', 'GAME.BOTT_O'): (1, 'C'), ('sreg', 'IMP.s7_imp_walk'): (1, 'C'),
    # MC / Nazionali 22/11 (4.2 rc4 verdict from the code): the imm32 ADDRESS of CAREERTEAM (mov eax, 0x17256; sub; mov [esi], eax),
    # never a dereference; the label is only the nearest one before w_loadcopy's .ct loop.
    ('careerworld', 'sites.nt'): (1, 'W: address immediate only, w_loadcopy .ct pointer relocation (4.2 rc3 MC 21/11), no load of CAREERTEAM'),
    # 4.3 CPU market linked (43-abi11, Mercato CPU 26/11): 10 NEW reads, all in the market's own bands (obj4 MKTHOOK /
    # MKTLOAD / MKTAGE): the career club at a new career / load / restart (mkt_new, mkt_loaded, mkt_restart), the job
    # change (mkt_h1, mkt_h3job), the XTRA rows (mkt_xlr_s, mkt_xwr_s), the team-cache sweep (mkt_h3_sweep) and the
    # human's own transfers into SmWorld (mkt_buy_site, mkt_sale_site). The market runs only in a World 2026-27 CAREER
    # (MKT0 is a career item, mkt_saved needs MKT_WORLD 5): C. Re-attributed OLD reads (the market exports more labels;
    # the same addresses' code): MKT_SAVE_PREV = w_save_tail's read (the label is w_save_tail's address, SAVE_TAIL's
    # previous target), difficulty GM_CHK = R17's read (was gplay csyms.cup_rule), gkinj GK_TAG = the 3 B-team runtime
    # reads (bteam obj3; was fpmlv FV_TF), usmenu SCR = the 4 obj3 reads listed as ('?obj3', '').
    ('mkthook', 'mkt_new'): (1, 'C'), ('mkthook', 'mkt_loaded'): (1, 'C'), ('mkthook', 'mkt_restart'): (1, 'C'),
    ('mkthook', 'mkt_h1'): (1, 'C'), ('mkthook', 'mkt_h3job'): (1, 'C'), ('mkthook', 'mkt_xlr_s'): (1, 'C'),
    ('mkthook', 'mkt_xwr_s'): (1, 'C'), ('mkthook', 'mkt_h3_sweep'): (1, 'C'), ('mkthook', 'mkt_buy_site'): (1, 'C'),
    ('mkthook', 'mkt_sale_site'): (1, 'C'), ('mkthook', 'MKT_SAVE_PREV'): (1, 'C'),
    # 43-tmdc (Mercato 30/11): 3 NEW reads, all C (World 2026-27 careers only, the market's own MKTLOAD / MKTAGE): the 4.2
    # change list's slots at a load (mkt_prevslot, R 29/11), the W1 records' sweep after a restart (mkt_h3_sweep_w1, J1
    # 29/11), the restart at a season start (mkt_season, engine.after_season 30/11: mkt_restart_in inlined, careerTeam's key).
    ('mkthook', 'mkt_prevslot'): (1, 'C'), ('mkthook', 'mkt_h3_sweep_w1'): (1, 'C'), ('mkthook', 'mkt_season'): (1, 'C'),
    ('difficulty', 'SYMS.GM_CHK'): (1, 'C'), ('gkinj', 'SYMS.GK_TAG'): (3, 'C'), ('usmenu', 'SCR'): (4, 'C'),
    # 43-xlist (Mercato 28/11, m43fin10 on babf7f7): NOT new reads. mkthook exports the extern MKT_MDIR_PREV = the call
    # target of MenuProc's direction store = benchx's bx_mdir (obj3+0x10b7), so the nearest-label scan now puts 2 of the
    # 4 obj3 reads listed as ('?obj3', '') on it (FX-babf7f7 HTW: '?obj3' 4 -> 2, MKT_MDIR_PREV 0 -> 2, the same sites):
    # obj3+0x125e (benchx, after bx_mdir) and obj3+0x22fe (squadnum, the squad screen's shirt numbers): C, as listed.
    ('mkthook', 'MKT_MDIR_PREV'): (2, 'C'),
    # REGISTRO F2 ee85852 (Mercato 28/11, m43fin11 on f3c7692): NOT a new read. Its 116 B of obj1 gplay glue moved the
    # two old gplay reads after gp_cdmem by +0x74 (FX-babf7f7 HTW obj1 0xbdb18 / 0xbdb96 -> FX-f3c7692 0xbdb8c / 0xbdc0a,
    # the same bytes: movzx eax, word [CAREERTEAM]; push; call - and mov dx, [CAREERTEAM] before a word scan), past
    # practice's GAME.* equates, which are constants and do not move: the nearest-label scan now reads gp_notin 1 -> 0,
    # GAME.BOTT_O 1 -> 0, gp_cdmem 0 -> 1, GAME.SET_O 0 -> 1 (total 60 = 60). C, as listed for the old labels.
    ('practice', 'GAME.SET_O'): (1, 'C'),
    # MC 599 (Difficolta 06/12): two reads the nearest-label scan files under CONSTANT labels (equates / an extern address that happen to sit
    # between two code labels), not under the code that holds them - the same effect as GAME.BOTT_O / GAME.SET_O above, found from the exe:
    #  - practice.GAME.GT_O: obj1 0xbd911 = gplay gp_notin's own read (gp_notin 0xbd8a8 .. gp_cal1 0xbd92a; GAME.GT_O is practice's gameTime
    #    equate, 0xbd904 by value): the same `mov dx, [CAREERTEAM]` as the gp_notin entry above, which now lists 0 + this one. C.
    #  - trrb.X.GP_RUOLI: obj4 0x19f43 = r17.py r17_sq (R17 band 0x19f00, 4.2 row-17 hint, e252618): `cmp dword [SQT], CT` - careerTeam's
    #    ADDRESS compared with the squad on show: the '+N' hint on SQUADRA only for the career club's squad. The label is trrb's extern
    #    GP_RUOLI constant (0x18819) 0x172a before it. C: the manager's club (in a world SEASON careerTeam is not maintained: the hint
    #    is a career feature; it never changes a game variable).
    ('practice', 'GAME.GT_O'): (1, 'C'), ('trrb', 'X.GP_RUOLI'): (1, 'C'),
}


def careerteam_reads(build, aliases=False):
    """Counter {(module, label): reads} of the mod's CAREERTEAM reads in build/ITALIAN.EXE (see CT_READS)"""
    import bisect
    import collections
    import json
    import sys
    sys.path.insert(0, TOOLS)
    import dplay
    import lepatch
    o = lepatch.LEPatch(os.path.join(TOOLS, '..', 'orig', 'ITALIAN.EXE'))
    ct = dplay._sites(o)[5]

    def srcs(p):
        return {(so, s) for so, s, _, t, off, *_ in p.le.fixups() if t == 2 and off == ct}
    b = lepatch.LEPatch(os.path.join(build, 'ITALIAN.EXE'))
    sy = json.load(open(os.path.join(build, 'ITALIAN.syms.json')))
    assert sy['gplay']['CAREERTEAM'] == [2, ct], ('CAREERTEAM', sy['gplay'].get('CAREERTEAM'), ct)
    lab = {1: [], 3: [], 4: []}
    for m, d in sy.items():
        for nm, v in d.items():
            if not aliases and (nm.startswith('EXT.') or 'EXT.' + nm in d):   # (MC 137: an extern alias - t3's
                continue                        #  EXT.BNNEW / BNNEW = benchnum's bn_new - names another module's code; the
                                                #  read belongs to the symbol that contains it)
            if isinstance(v, list) and len(v) == 2 and isinstance(v[1], int) and (v[0] or 1) in lab:
                lab[v[0] or 1].append((v[1], m, nm))
    for k in lab:
        lab[k].sort()
    out = collections.Counter()
    for so, s in sorted(srcs(b) - srcs(o)):
        ls = lab.get(so, [])
        i = bisect.bisect_right(ls, (s, '\x7f', '\x7f')) - 1
        out[(ls[i][1], ls[i][2]) if i >= 0 else (f'?obj{so}', '')] += 1
    return out


def test_s6a_careerteam():
    """MC 15/11 item 2: the mod's CAREERTEAM reads in the built exe = CT_READS (no new read, no W site's without a
    proof entry)"""
    import fixroot
    build = fixroot.need(fixroot.build_dir('HT_S6_SYMS'), 'test_s6a_careerteam', 'ITALIAN.syms.json')
    import json
    if not {'split', 'ctview'} <= set(json.load(open(os.path.join(build, 'ITALIAN.syms.json')))):
        raise RuntimeError(f'{build} predates split / ctview labels (rebuild: tools/hosttest/mkfixtures.sh)')
    got = careerteam_reads(build)
    bad = [f'{m}.{lb}: {n} CAREERTEAM read(s), listed {CT_READS.get((m, lb), (0,))[0]} - a new read: C by default, '
           f'W only with a proof (CT_READS)' for (m, lb), n in sorted(got.items()) if n > CT_READS.get((m, lb), (0,))[0]]
    assert not bad, bad
    w = sorted(f'{m}.{lb} ({c})' for (m, lb), (_, c) in CT_READS.items() if c != 'C' and (m, lb) in got)
    # (MC 137) every read on its containing symbol, never on an extern alias: none filed under EXT.*; red twin - the scan
    # with the aliases kept files bn_new's read under t3's EXT.BNNEW (same address), so the rule is what moves it
    ext = [k for k in got if k[1].startswith('EXT.') or k == ('t3', 'BNNEW')]
    assert not ext, ('reads filed under extern aliases', ext)
    red = careerteam_reads(build, aliases=True)
    moved = sorted(k for k in red if k not in got)
    if ('benchnum', 'bn_new') in got:
        assert ('benchnum', 'bn_new') not in red and moved, ('red twin: the alias did not take the read', moved)
    return True, (f'{sum(got.values())} CAREERTEAM reads in {len(got)} routines, all listed; W: {", ".join(w) or "none"}; '
                  f'red twin (extern aliases kept): {moved or "none"}')
