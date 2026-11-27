"""rc gate 3 (Davide 23/11, after 4.2 rc6's drawn-friendly bug; MC 23/11): every play-off KIND x every site that
branches on a kind, in one exhaustive table.

rc6: gp_draw_c (a level tie of ours with no penalties) gave a preseason friendly (K_FR) the cup tie's 'better placed
goes through' answer, because no table said what each kind does at each guard. This module is that table, and
tests/test_kindgate.py proves it complete against the sources, so a new kind or a new / removed guard cannot land
without a decision written here.

KINDS: the gp_ko.kind values (gplay.c) - the spec kinds 1..8 (gplay.py KINDS, the pack's ko_playoffs 'kind'), the
one-tie kinds ko_one builds 9..13 (K_CUPD, K_SC, K_GF, K_PORT, K_FR) - plus 'T2', the type-2 flag KT2(k) (bye[7]: the
game's own group contest, built from a K_TITLE spec by ko_t2), which guards test before the kind.

SITES: every place that reads or sets a kind, found by extract(root):
  - C, whole files tools/gplay*.c, tools/gp*.c, tools/gp*.h: per function (or const table), each line with a K_ name,
    KIND( / KT2(, s[0] / ps[0] compared, or `kind` compared with a non-zero number (kind 0 there is ripool's pool-entry
    kind, another space). Key 'file:function', value = the number of such lines.
  - C, every other tools/*.c: lines with C_K* (fpad.py / frnd.py export K_PORT / K_FR as C_KPORT / C_KFR) or O_KIND.
  - asm stubs in tools/*.py: `cmp byte [... KO_ / ST_KO ... + 6], n` (gp_ko.kind at +6) and `[... KO_BYE + 7]` (KT2).
    Key 'file:label' (the nearest asm label, or the Python string constant holding the stub), value = the count.
Each site's row classifies EVERY kind: H = handled at this site (what it does), D = deliberately the default path
(why that is right). The test fails when (a) a K_ / C_K / KINDS name or an asm kind number is not in KINDS,
(b) a site appears, disappears or changes its line count, (c) a row misses a kind or names one twice.

How to change: a new kind -> add it to KINDS and a cell to EVERY row (H or D + one line); a new guard -> its row;
an edited guard -> its count and cells. Cited by notes/CONVENTIONS.md gate 3."""
import os
import re

KINDS = {1: 'promotion', 2: 'europe', 3: 'placement', 4: 'playout', 5: 'K_TITLE', 6: 'K_CONT', 7: 'K_PROM',
         8: 'K_STAGE', 9: 'K_CUPD', 10: 'K_SC', 11: 'K_GF', 12: 'K_PORT', 13: 'K_FR', 'T2': 'KT2'}
K_NAMES = {'K_TITLE': 5, 'K_CONT': 6, 'K_PROM': 7, 'K_STAGE': 8, 'K_CUPD': 9, 'K_SC': 10, 'K_GF': 11, 'K_PORT': 12,
           'K_FR': 13}
PY_KINDS = {'promotion': 1, 'europe': 2, 'placement': 3, 'playout': 4, 'title': 5, 'continental': 6, 'promedio': 7,
            'stage_title': 8}
C_ALIAS = {'C_KPORT': 12, 'C_KFR': 13}
ALL = tuple(KINDS)

# shared reasons
SPEC = 'not a spec kind: ko_one builds it (pi 0xFF); spec loops never see it'
T2S = 'KT2 is a ko flag, not a spec kind (its spec is a K_TITLE)'
NOKO = 'never a tie: playable refuses europe (uefaq) and promedio (no rounds)'
ONE = 'a one-tie contest of ko_one: no spec, no generic play-off logic here'


def _k(s):
    return tuple(int(x) if x.isdigit() else x for x in s.split())


def row(n, H, D):
    """n site lines; H {kinds: why} handled; D {kinds: why} default. kinds = 'space separated' (1..13, T2)."""
    return {'n': n, 'H': {k: w for ks, w in H.items() for k in _k(ks)}, 'D': {k: w for ks, w in D.items() for k in _k(ks)}}


TABLE = {
    # ---- gplay.c: spec-level (season end, entrants, build) ----
    'gplay.c:result': row(1, {'5': 'a title with no top-division entrant (po_low) marked ch_low: kept out of the top 9'},
                          {'1 3 4 6 8': 'recorded as is (only titles feed the Europe list)', '2 7': NOKO,
                           '9 10 11 12 13': SPEC, 'T2': T2S}),
    'gplay.c:place_club': row(1, {'4': 'playout: B teams kept (every row plays the play-out)'},
                              {'1 3 5 6 8': 'B teams skipped (sec_inelig): the eligible place', '2 7': NOKO,
                               '9 10 11 12 13': SPEC, 'T2': T2S}),
    'gplay.c:gp_champ': row(1, {'5': 'the title winners qualify (top-9 list)'},
                            {'1 2 3 4 6 7 8': 'not a title: no Europe place from gp_champ',
                             '9 10 11 12 13': 'GP_OUT.res holds spec kinds only (gp_season)', 'T2': T2S}),
    'gplay.c:gp_season': row(16, {'1': 'promotion: the group 1st / last tie winner moves up', '4': 'playout: the last tie\'s '
                                  'loser moves down', '5': 'title: champion, runner-up, the final (pfin), result()',
                                  '6': 'continental: winner / loser as a title, no league title', '7': 'promedio(): relegation '
                                  'by average, no entrants', '8': 'stage title: champion + runner-up recorded, no move',
                                  'T2': 'pl_t2 branches: the type-2 group\'s champion (K_TITLE spec)'},
                             {'3': 'placement: ok = 0, places only (the cups read its order)', '2': 'europe: ok = 0, '
                              'uefaq decides', '9 10 11 12 13': SPEC}),
    'gplay.c:playable': row(1, {'1 3 4 5 6 8': 'accepted: a knockout to build', '2': 'refused: uefaq\'s',
                                '7': 'refused: promedio has no rounds', '9 10 11 12 13': 'refused (> 6, not K_STAGE): ko_one\'s'},
                            {'T2': T2S}),
    'gplay.c:t2_shape': row(1, {'5': 'a title of >= 2 rounds may be the type-2 group shape'},
                            {'1 2 3 4 6 7 8': 'only a title can be the game\'s group contest', '9 10 11 12 13': SPEC,
                             'T2': T2S}),
    'gplay.c:gap_done': row(2, {'1 3 4 5 6 8': 'forwarded to ent_club -> place_club (its row decides)'},
                            {'2 7': NOKO, '9 10 11 12 13': SPEC, 'T2': T2S}),
    'gplay.c:gp_need': row(2, {'8': 'skipped: a stage title is decided mid-season (stage_done)',
                               '1 3 4 5 6': 'forwarded to ent_club (built if playable)'},
                           {'2 7': NOKO + ' (playable)', '9 10 11 12 13': SPEC, 'T2': T2S}),
    'gplay.c:ko_t2': row(1, {'T2': 'sets KT2: the type-2 contest\'s tie'},
                         {'1 2 3 4 5 6 7 8 9 10 11 12 13': 'ko_t2 builds only the type-2 contest'}),
    'gplay.c:ko_build': row(2, {'1 3 4 5 6 8': 'k->kind = the spec kind; entrants by ent_club'},
                            {'2 7': NOKO, '9 10 11 12 13': 'set by ko_one, never ko_build', 'T2': 'set by ko_t2'}),
    'gplay.c:stage_done': row(1, {'8': 'a stage title decided mid-season: its winner recorded'},
                              {'1 2 3 4 5 6 7': 'decided at the season end, not here', '9 10 11 12 13': SPEC, 'T2': T2S}),
    # ---- gplay.c: the NZ Grand Final (K_GF after a type-2 group) ----
    'gplay.c:gf_one': row(1, {'11': 'builds the Grand Final tie'}, {k: 'not built here' for k in ('1 2 3 4 5 6 7 8 9 10 12 13 T2',)}),
    'gplay.c:gf_live': row(1, {'T2': 'the NZ group in slot 3 is a type-2 contest'},
                           {'1 2 3 4 5 6 7 8 9 10 11 12 13': 'no Grand Final without the type-2 group'}),
    'gplay.c:gf_hide_c': row(1, {'11': 'the waiting Grand Final in slot 4 hidden'},
                             {'1 2 3 4 5 6 7 8 9 10 12 13 T2': 'not the Grand Final: slot 4 left as it is'}),
    'gplay.c:gf_unhide_c': row(1, {'11': 'the Grand Final shown again'},
                               {'1 2 3 4 5 6 7 8 9 10 12 13 T2': 'not the Grand Final: nothing to restore'}),
    'gplay.c:gf_step_c': row(1, {'11': 'the Grand Final stepped'},
                             {'1 2 3 4 5 6 7 8 9 10 12 13 T2': 'not the Grand Final: its own path'}),
    'gplay.c:gf_drop_c': row(1, {'11': 'a real Grand Final dropped at its end'},
                             {'1 2 3 4 5 6 7 8 9 10 12 13 T2': 'not the Grand Final: kept'}),
    'gplay.c:gp_hrest_c': row(1, {'T2': 'the game\'s own group days: no rest flag change'},
                              {'1 3 4 5 6 8 9 10 11 12 13': 'a bracket of ours: humans with no match left lose the flag',
                               '2 7': NOKO}),
    # ---- gplay.c: Coppa D, supercups ----
    'gplay.c:cd_ko': row(1, {'9': 'builds the Coppa Italia Serie D tie'}, {'1 2 3 4 5 6 7 8 10 11 12 13 T2': 'not built here'}),
    'gplay.c:cd_fixload_c': row(1, {'9': 'a Coppa D tie already in slot 0: left alone'},
                                {'1 2 3 4 5 6 7 8 10 11 12 13 T2': 'another contest in slot 0: dropped for the Coppa D '
                                 'build (only when CD_ST is built this season)'}),
    'gplay.c:sc_ko': row(1, {'10': 'builds a supercup tie'}, {'1 2 3 4 5 6 7 8 9 11 12 13 T2': 'not built here'}),
    'gplay.c:sc_busy': row(1, {'10': 'an undecided supercup holds slot 4'},
                           {'1 2 3 4 5 6 7 8 9 11 12 13 T2': 'not a supercup: slot4_busy / the others decide'}),
    'gplay.c:slot4_busy': row(1, {'13': 'an undecided friendly holds slot 4'},
                              {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'sc_busy covers the supercup; the rest are slot-4 '
                               'installs that check their own state'}),
    'gplay.c:GP_OFFS': row(2, {'12': 'exported as C_KPORT (fpad.c)', '13': 'exported as C_KFR (frstep.c)'},
                           {'1 2 3 4 5 6 7 8 9 10 11 T2': 'not exported: fpad / frstep build and test only their own kinds'}),
    # ---- gplay.c: the per-match hooks ----
    'gplay.c:gp_ours_c': row(1, {'T2': 'a type-2 group over (GF_ON): the DIY id is the Grand Final\'s, not ours'},
                             {'1 3 4 5 6 8 9 10 11 12 13': 'our contest by cid / slot', '2 7': NOKO}),
    'gplay.c:gp_perm_c': row(1, {'T2': 'the game\'s own stages: no pairing of ours'},
                             {'1 3 4 5 6 8 9 10 11 12 13': 'the bracket pairing (one-tie contests: one pair)', '2 7': NOKO}),
    'gplay.c:gp_rec_c': row(5, {'T2': 'the last decisive match = the final', '9': 'cd_done', '10': 'SC_DONE (a final four\'s '
                                'semi -> its final)', '11': 'gf_done', '12': 'GP_PDONE (fpad: the port fixture\'s result)'},
                            {'1 3 4 5 6 8': 'the generic advance: resolve, next round, bye[5] follow-up', '2 7': NOKO,
                             '13': 'generic resolve of its one tie (ngr 1, bye[5] 0: no next round); frstep reads the '
                             'result through GP_PLEG / fr_leg'}),
    'gplay.c:gp_draw_c': row(3, {'T2': 'the game\'s rules (0xFFFFFFFF)', '12': 'a mini-league match (no decider): the draw '
                                 'stands, flag 10h', '13': 'rc6: one match, the draw stands, flag 10h (no PASSA line)'},
                             {'1 3 4 5 6 8': 'a play-off level tie: the better placed goes through (LV_* rule)',
                              '2 7': NOKO, '9': 'built LV_PENS: a level tie goes to penalties, never here',
                              '10': 'the supercup\'s own level rule (e[5]): better placed when it says so',
                              '11': 'the Grand Final\'s level rule (the group\'s rs[0][3])'}),
    'gplay.c:gp_played_c': row(3, {'9': 'not a play-off of the spec: pl_pi 0', 'T2': 'the group\'s champion / runner-up'},
                               {'1 3 4 5 6 8': 'the played bracket\'s winners -> pl_w / pl_fw', '2 7': NOKO,
                                '10 11 12 13': 'ko_one pi 0xFF: pl_pi = 0xFF + 1 wraps to 0 (u8) = no spec play-off '
                                'played (implicit: see the report)'}),
    'gplay.c:gp_need_pre': row(2, {'7': 'promedio skipped: no entrants', '5 6 8': 'title-like: needed with an entrant from '
                                   'any division (titles first)'},
                               {'1 2 3 4': 'its entrants\' divisions only', '9 10 11 12 13': SPEC, 'T2': T2S}),
    'gplay.c:gp_fixload_c': row(6, {'9': 'its names from GP_CDNM (this exe)', '10': 'its names from the supercup entry + 20',
                                     '11': 'K_GF: f->pi = its group\'s, so its group\'s spec names (nm[3 * pi], this exe); '
                                           'no spec (pi 0xFF) / no nm: kept as saved + GP_FXEV event (4.2.1 MC)',
                                     '12': 'K_PORT in ko[0]: GP_PNAMES (fpad fp_names: the installed fixture\'s names + '
                                           'its round name, this exe); none / ko[1]: kept as saved + GP_FXEV event (4.2.1)',
                                     '13': 'K_FR: GP_FRNM (gplay.py FR_NAMEB, the friendly\'s label, this exe) - 4.2.1 '
                                           'groups-redraw-2 (AMPEONES); no friendlies in the build: kept + event'},
                                {'1 3 4 5 6 8 T2': 'a spec contest: names from the spec (pi); no nm: kept + event', '2 7': NOKO}),
    'gplay.c:gp_rlines_c': row(7, {'8': 'stage titles: the career club\'s division lines', 'T2': 'the Poule line',
                                   '5': 'title result line (winner name)'},
                               {'1 3 4 6': 'no result line of a title', '2 7': NOKO,
                                '9 10 11 12 13': 'one-tie contests: no title line (their result rows elsewhere)'}),
    'gplay.c:gp_stwins_c': row(1, {'8': 'a live stage title counts for the stage wins'},
                               {'1 2 3 4 5 6 7 9 10 11 12 13 T2': 'not a stage title'}),
    'gplay.c:gp_pwin_c': row(2, {'T2': 'a Grand Final: its own result', '5': 'a played title play-off won: its prize'},
                             {'1 3 4 6 8': 'no title prize', '2 7': NOKO, '9 10 11 12 13': 'not a title play-off'}),
    'gplay.c:gp_sack_c': row(1, {'4': 'a play-out into the reserve: its last round\'s losers'},
                             {'1 2 3 5 6 7 8 9 10 11 12 13 T2': 'no reserve drop'}),
    # ---- C modules: the fixture port (K_PORT) and the friendlies (K_FR) ----
    'fpsave.c:live': row(1, {'12': 'a port tie in slot 4: saved mid-tie (FP item)'},
                         {'1 2 3 4 5 6 7 8 9 10 11 13 T2': 'not the port\'s: no FP mid-tie state'}),
    'fpad.c:live': row(1, {'12': 'slot 4 holds a port tie (1 undecided, 2 decided)'},
                       {'1 2 3 4 5 6 7 8 9 10 11 13 T2': 'not the port\'s: 0 = none'}),
    'fpad.c:install': row(1, {'12': 'builds the port tie (ko_one)'}, {'1 2 3 4 5 6 7 8 9 10 11 13 T2': 'not built here'}),
    'fpad.c:fp_leg': row(1, {'12': 'the port tie\'s goals read'}, {'1 2 3 4 5 6 7 8 9 10 11 13 T2': 'not the port\'s'}),
    'frstep.c:fr_step': row(2, {'13': 'a friendly being played holds slot 4; builds the next friendly (ko_one, LV_BETTER + '
                                'gp_draw_c\'s guard)'},
                            {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'another contest in slot 4: the calendar\'s own slot-4 '
                             'entries win (slot4_busy / sc_busy)'}),
    'frstep.c:fr_postload': row(1, {'13': 'a live friendly of this season after a load: its calendar entry\'s round byte '
                                           '(+9) = this exe\'s FR_I (4.2.1 groups-redraw-2, GIORN. 1)'},
                                {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'not a friendly: the calendar left as loaded'}),
    'frstep.c:fr_leg': row(1, {'13': 'a friendly of this season: its result (W / D / L)'},
                           {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'not a friendly'}),
    'frstep.c:fr_gate': row(1, {'13': 'the friendly\'s gate = its fee'},
                            {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'the game\'s slot-4 gate (d7)'}),
    'frview.c:fv_prep': row(1, {'13': 'slot 4\'s ko[0] is this season\'s friendly: VISUAL. COMPETIZ. shows the four preseason '
                                'friendlies (a copy of slot 4 in FR_BUF, one tie per FR_ST friendly; 4.3 FRVIEW, Enzo 25/11)'},
                          {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'another contest in slot 4: 0 = the native view (logged, TR 1)'}),
    # ---- asm stubs (gplay.py) ----
    'gplay.py:gp_lend': row(1, {'13': 'a friendly keeps slot 4\'s pointer: cleared at the league end'},
                            {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'slot 4 as the game left it (the play-off built later)'}),
    'gplay.py:gp_bye': row(1, {'T2': 'a type-2 contest: no byes of ours'},
                           {'1 3 4 5 6 8 9 10 11 12 13': 'byes by the bracket', '2 7': NOKO}),
    'gplay.py:CD_RNAME': row(1, {'9': 'round names from CD_ST\'s round'},
                             {'1 2 3 4 5 6 7 8 10 11 12 13 T2': 'the next round-name stub / the game\'s'}),
    'gplay.py:FR_RNAME': row(1, {'13': 'no round name: AMICHEVOLE'},
                             {'1 2 3 4 5 6 7 8 9 10 11 12 T2': 'the next round-name stub / the game\'s'}),
}


# ---------------------------------------------------------------- extraction
def _strip_c(src):
    out, i, n = [], 0, len(src)
    while i < n:
        if src.startswith('/*', i):
            j = src.index('*/', i + 2) + 2
            out.append(re.sub(r'[^\n]', ' ', src[i:j]))
            i = j
        elif src.startswith('//', i):
            j = src.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif src[i] in '"\'':
            q, j = src[i], i + 1
            while src[j] != q:
                j += 2 if src[j] == '\\' else 1
            out.append(q + ' ' * (j - i - 1) + q)
            i = j + 1
        else:
            out.append(src[i])
            i += 1
    return ''.join(out)


GP_SITE = re.compile(r'\bK_[A-Z0-9_]+\b|\bKIND\(|\bKT2\(|\b(?:s|ps)\[0\]\s*[!=]=|\bkind\s*[!=]=\s*[1-9]|[1-9]\d*\s*[!=]=\s*kind\b')
MOD_SITE = re.compile(r'\bC_K[A-Z0-9_]+\b|\bO_KIND\b')
HEAD = re.compile(r'^[A-Za-z_][\w\s\*]*?\b(\w+)\s*(?:\(|\[[^\]]*\]\s*=)')


def c_sites(path, pat):
    """{function: [(line, text)]} of the lines matching pat inside functions / const tables (the first #if branch's
    braces count; guards in every branch are seen)."""
    lines = _strip_c(open(path).read()).split('\n')
    depth, fn, res, pp = 0, None, {}, []
    for no, l in enumerate(lines, 1):
        t = l.strip()
        if t.startswith('#'):
            w = (t[1:].split() or [''])[0]
            if w in ('if', 'ifdef', 'ifndef'):
                pp.append(False)
            elif w in ('else', 'elif') and pp:
                pp[-1] = True
            elif w == 'endif' and pp:
                pp.pop()
            continue
        alt = any(pp)
        if depth == 0 and not alt and t and t != '{':
            m = HEAD.match(re.sub(r'^(?:__attribute__\(\([^)]*\)\)\s*)+', '', l))
            fn = m.group(1) if m and not t.endswith(';') else None
        if fn and (depth > 0 or '{' in l) and pat.search(l):      # (a one-line function's body too)
            res.setdefault(fn, []).append((no, t))
        if not alt:
            depth += l.count('{') - l.count('}')
    return res


ASM_KIND = re.compile(r'cmp\s+byte\s*\[[^\]]*\b(?:ST_KO|KO_\w*)[^\]]*\+\s*6\]\s*,\s*(\w+)')
ASM_T2 = re.compile(r'\[[^\]]*\bKO_BYE\s*\+\s*7\]')
ASM_LABEL = re.compile(r'^(?:([A-Za-z_]\w*):|([A-Z_][A-Z0-9_]*)\s*=\s*(?:r|f)?(?:\'\'\'|"""))')


def asm_sites(path):
    """{label: [(line, kind or 'T2')]} of gp_ko kind compares in a Python module's asm text."""
    res, lab = {}, None
    for no, l in enumerate(open(path).read().split('\n'), 1):
        m = ASM_LABEL.match(l)
        if m:
            lab = m.group(1) or m.group(2)
        code = l.split(';')[0]
        m = ASM_KIND.search(code)
        if m:
            v = m.group(1)
            res.setdefault(lab, []).append((no, int(v, 0) if re.fullmatch(r'\d+|0x[0-9a-fA-F]+', v) else v))
        elif ASM_T2.search(code):
            res.setdefault(lab, []).append((no, 'T2'))
    return res


def extract(root):
    """(sites {key: [(line, text)]}, names {name: value} seen in the sources, problems [str])"""
    tools = os.path.join(root, 'tools')
    sites, names, probs = {}, {}, []
    for f in sorted(os.listdir(tools)):
        p = os.path.join(tools, f)
        if f.endswith(('.c', '.h')):
            gp = f.startswith('gp')
            for fn, v in c_sites(p, GP_SITE if gp else MOD_SITE).items():
                sites[f'{f}:{fn}'] = v
            if gp:
                txt = _strip_c(open(p).read())
                for m in re.finditer(r'\b(K_[A-Z0-9_]+)\s*=\s*(\d+)', txt):
                    names[m.group(1)] = int(m.group(2))
                for m in re.finditer(r'\bK_[A-Z0-9_]+\b', txt):
                    names.setdefault(m.group(0), None)
            else:
                for m in re.finditer(r'\bC_K[A-Z0-9_]+\b', _strip_c(open(p).read())):
                    names.setdefault(m.group(0), None)
        elif f.endswith('.py') and not f.startswith(('swostest', 'kindgate')):
            for lab, v in asm_sites(p).items():
                sites[f'{f}:{lab}'] = v
                for _, k in v:
                    if k != 'T2' and k not in KINDS:
                        probs.append(f'{f}:{lab}: asm compares the kind with {k!r}, not a kind in KINDS')
            if f == 'gplay.py':
                m = re.search(r'^KINDS\s*=\s*(\{.*?\})', open(p).read(), re.M | re.S)
                if m:
                    for k, v in eval(m.group(1)).items():
                        names['py:' + k] = v
    return sites, names, probs


def check(root):
    """[] when the table matches the sources, else the problems (one line each)."""
    sites, names, probs = extract(root)
    for n, v in sorted(names.items()):
        if n.startswith('py:'):
            if PY_KINDS.get(n[3:]) != v:
                probs.append(f'gplay.py KINDS {n[3:]!r} = {v}: not in kindgate.PY_KINDS (a new kind: add its row cells)')
        elif n.startswith('C_K'):
            if n not in C_ALIAS:
                probs.append(f'{n}: a C kind constant not in kindgate.C_ALIAS')
        elif n not in K_NAMES or (v is not None and K_NAMES[n] != v):
            probs.append(f'{n}{"" if v is None else " = " + str(v)}: not in kindgate.K_NAMES (a new kind: KINDS + a cell in '
                         'every TABLE row)')
    for k in set(PY_KINDS.values()) | set(K_NAMES.values()) | set(C_ALIAS.values()):
        if k not in KINDS:
            probs.append(f'kind {k}: named but not in KINDS')
    for key, r in TABLE.items():
        ks = list(r['H']) + list(r['D'])
        miss = [k for k in ALL if k not in ks]
        dup = sorted({str(k) for k in ks if ks.count(k) > 1})
        bad = sorted({str(k) for k in ks if k not in KINDS})
        if miss or dup or bad:
            probs.append(f'{key}: cells missing {miss} / twice {dup} / unknown {bad}')
        if key not in sites:
            probs.append(f'{key}: in the table, no such site in the sources (removed or renamed: update the row)')
        elif len(sites[key]) != r['n']:
            probs.append(f'{key}: {len(sites[key])} kind lines in the sources, the table says {r["n"]} '
                         f'(lines {[n for n, _ in sites[key]]}: review its cells)')
    for key in sorted(set(sites) - set(TABLE)):
        probs.append(f'{key}: a kind site not in the table (lines {[n for n, _ in sites[key]]}): add its row')
    return probs


def cells():
    """(sites, cells, handled, default) counts for the report line."""
    h = sum(len(r['H']) for r in TABLE.values())
    d = sum(len(r['D']) for r in TABLE.values())
    return len(TABLE), h + d, h, d


if __name__ == '__main__':
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    s, _, _ = extract(root)
    for k, v in sorted(s.items()):
        print(k, len(v), [n for n, _ in v])
    p = check(root)
    print('\n'.join(p) or 'kindgate OK %d sites, %d cells (%d handled, %d default)' % cells())
