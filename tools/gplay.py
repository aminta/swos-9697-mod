"""Knockout promotion / relegation play-offs of a career world (pack.json league 'ko_playoffs', kind 'promotion'):
the glue around tools/gplay.c, decided at the season end from the final tables of every division of the country.

Season end (cseg_91D4D, per league struct A4): chained after dplay on the same two calls -
- gp_cap (the `call cseg_9221F`: dplay's dp_cap, or the game's, first): a country of GP_TAB (found by its league
  struct's address: a world's leagues share one contest id) -> division D7's final table (DIY+6Dh rows in order:
  team, global number from the team record +2, wins, goals, points) into GP_IN.t[D7];
- gp_end (the `call cseg_9228D`, dp_end first): after the country's last division, gp_season() (C) and its moves
  into leaguesTableCopy (signed division deltas) + the promotion / relegation animation of the career club.
Data: the divisions' promoted / relegated counts are the direct moves only; the play-off adds its winner's move and
the move of a winner_div entrant that does not win (to loser_div). The European play-offs are uefaq's.

Played (promotion / playout play-offs whose entrants are all [div, place]; rules in gplay.c 'The playable play-offs'):
- gp_lend replaces the two `call cseg_8ECAE` (the career league's last match day; dplay's dp_lend, or the game's, after
  it): a country of GP_TAB -> the career club's final table, gp_need() (C) picks the play-off it is in (Season mode,
  g_gameType 3: the division's own play-off and play-out, up to 2); the other divisions of its entrants are simulated
  now (cseg_3ABB2, as dplay) and kept in the state; gp_lend_c() builds the contest (type 1, no draw, id FE; Season's
  second: FC) and it goes into slot 4 as dplay's (cseg_8B2D3 D0 = 4, cseg_8ECAE's tail with the clubs in dseg_114EE4;
  slot 3: cseg_8B2D3 D0 = 3, its clubs from the contest's list);
- lib97: bye_find asks gp_bye first (the clubs that wait in round 1; nc_bye takes the contest's game rounds from the
  entry), nc_adv's NC_DPP slot is gp_perm (then dplay's dp_perm): every later round from the spec's member codes;
- gp_draw (cseg_2AE97's draw mark, after dplay's dp_draw) and gp_rec (its end, before dp_rec): the results;
- gp_ssim (`call cseg_915ED`, after dp_ssim): an early-simulated division gets those results back at the season end;
- gp_end: gp_played_c() gives gp_season the played winners. The state GP_ST (saved with the career by the engine's
  save block; gp_sync restores D8CBA / D8CB6 after a load), the season end's log GP_LOG (harness: 'GPLOGPTR').
Test builds: GPLAY_FORCE=k puts the career club on place k of its division at the league end and the season end.
USC_FORCE=1 (4.0.6): the career club is last season's Champions League holder for the UEFA Super Cup (usc_step).
GPLAY_RLFORCE=code (signed) makes the career club's result in a play-off it is in that code for the season record lines
only (club_res: 1 WINNERS, -100 FINALIST, -101 / -102 semi / quarter-final, -110 - n round n).

pack.json league "ko_playoffs": [{ "key", "names": {lang: [long, short]},
  "kind": "promotion" | "europe" | "placement" | "playout" (the last round's losers go down to loser_div) |
          "stage_title" (4.0 ARG, + "stage": 0 / 1 a tournament's knockout, 2 the Trofeo: its champion and runner-up
          in GP_OUT.sres[stage], not the league's champion; built mid-season by gp_build, never by gp_need) |
          "title" (the champion = the last tie's winner, or the final group's 1st) | "continental" (its winner and
          runner-up take the continental places; the champion stays the table's 1st),
  "entrants": [[div, place] | {"div": d, "best_without_europe": true} | {"league_cup_winner": true, "if_places": [a, b]}
               | {"stage_place": s, "place": a, "div": d} (place a of split stage s's kept table, e.g. an Apertura)
               | {"split_seed": k, "stage": s, "div": d} (Malta: seed k 1..4 of the title decider of kept stage s and
                 the final table, for a 1v4 / 2v3 / final bracket with skip_if_same; gplay.c split_seed)
               | {"title_seed": k, "rule": "uru" | "per", "div": d} (4.0.1: seed k 1..4 of the national title
                 play-off between the tournament winners and the annual table, the coincidence rules in gplay.c
                 title_seed)],
  "rounds": [{"ties": [[a, b], ...] | (with "pairing": "best_worst", "clubs": [...]), "legs": 1 | 2,
              "series": 3 (best of three single matches, games 1 and 3 at the better placed's; not the last round),
              "pairing": "draw" + "clubs" (the clubs drawn into ties; a club {"best_of": [P..]}: the best of those
              placings by their own groups' points, goal difference, goals - a ranking round before),
              "host": "listed" | "better" | "drawn" | "neutral", "level": "better" | "et_pens" | "et_better" | "pens",
              "gap": g (a tie of clubs g+ points apart is not played: the better placed goes through),
              "skip_if_uefa_finalist": true (4.2: a tie of a club already in the final of the career club's UEFA cup is
              not played either: the better placed goes through - the FIGC C.U. 244/A exception (iv); SWOS plays no
              other UEFA cup),
              "skip_if_same": bool (a tie of one club with itself is not played: it goes through)}
             | {"group": {"rounds": 1..4, "bonus": [points per member], "host": "listed" | "neutral"},
                "members": [...]} (a round robin; its placings P<k>, numbered across the group rounds)],
  "winner_div": d, "loser_div": d2 | "reserve" (out of the league), "skip_qualified": bool (europe),
  "decider": bool (4.2, Serie D Art. 51 c.6: one round of one tie; its winner takes the loser's better place in the
  table the later play-offs read - flag bit 0, skip_qualified's on the europe kind; gp_need skips a one-round play-off
  decided by its gap),
  "host_by_record": bool (4.0 MLS: 'better' = the better record in the division's table - points, wins, goal
  difference, goals - not the better place: conference tables in one division, the MLS Cup at the better record),
  "winners": w (a promotion play-off ending with a group: its top w go to winner_div),
  "draw_pot": bool (4.0.1: the entrants after the heads - one per leading group round - drawn at the build: Colombia's
  cuadrangulares, 1st and 2nd head A / B, 3rd-8th drawn three a group) }]   (0-based divisions,
  1-based places; members: an entrant index, "W<k>" / "L<k>" the winner / loser of tie k, ties numbered in order
  across rounds, "P<k>" the k-th placing of the group rounds, "BL" the best placed loser of the previous knockout
  round); levels also "away_pens" / "away_better" (away goals, then penalties / the better placed: simulated as
  et_pens / better)
"""
import os
import re
import struct

RS_SIZE = 8 * 132                   # gplay.c RS_STATE: struct rs_state {u8 init, n, pad[2]; u16 q[64];} x RC 8
KINDS = {'promotion': 1, 'europe': 2, 'placement': 3, 'playout': 4, 'title': 5, 'continental': 6, 'promedio': 7,
         'stage_title': 8}
RESERVE = 0xFE                  # loser_div 'reserve': out of every division (gplay.c)
EXTERNAL = 0xFD                 # S7 (MC 11/11): a destination in the other league struct - the club is left for the
                                # season-end swap (mkseason Pack.ko_external; gplay.c's side: MC's S7 glue)
HOSTS = {'listed': 0, 'better': 1, 'drawn': 2, 'neutral': 3}
LEVELS = {'better': 0, 'et_pens': 1, 'et_better': 2, 'pens': 3, 'away_pens': 4, 'away_better': 5,
          'better_pts': 6, 'second': 7}    # (4.2 s3shape: the better placed unless level on points, then e.t. + pens;
                                           # the listed second - a seeded round's seed)
S3_ONLY_LEVELS = ('better_pts', 'second')   # (4.2 S3 step 1: the levels only the Serie B play-off / play-out use)
S3_KEYS = ('b_po', 'b_pout', 'c_po',     # (the Italian pack's keys; c_po: the Serie C play-off of engine ita_s3.json, level 'second') and the
           'ita.b.playoff', 'ita.b.playout', 'ita.c-po')   # keys the engine's swc_gplay.bridge gives them (its rules-check compiles them)
S3_PACKS = ('world-2026-27-ita',)            # (the pack id of the one league with the S3 Serie B play-off, ita_s3.json)


def check_s3_levels(pack_id, pos):
    """4.2 S3 step 1 (MC 14/11): levels better_pts / second only in the play-offs b_po / b_pout of the Italian world pack
    (pack id AND key), so no other pack - nor another pack's b_po key - picks them up before step 2 makes them general."""
    for po in pos:
        for rd in po.get('rounds') or []:
            if rd.get('level') in S3_ONLY_LEVELS and not (po.get('key') in S3_KEYS and pack_id in S3_PACKS):
                raise ValueError(f"{pack_id}: play-off '{po.get('key')}' level '{rd['level']}': only {sorted(S3_KEYS)} of the pack "
                                 f"{list(S3_PACKS)} (4.2 S3 step 1: gplay.c GP_S3SKIP); other specs wait for step 2")
PO_EXT = 0x40                   # 4.2 s3shape: kind | 0x40 = an extension block after the header (gplay.c ents_of)
E_DIRECT, E_LEVEL, E_SEEDED, E_BEST = 1, 2, 3, 4
SKIP_SAME = 0x80                # host byte bit 7: a tie of one club with itself is not played (4.0 package 6)
UEFA_FINAL = 0x40               # bit 6 (4.2 S1.3, FIGC C.U. 244/A (iv)): not played when a club is in a UEFA final
BEST_LOSER = 0x3F               # member 'BL': the best placed loser of the previous round (entrants are 0..62)


def c_po_canonical(d0, wdiv, ldiv):
    """The Serie C play-off shape ko_c supports (engine ita_s3.json 'c_po', C.U. 209/A II-V), without names: 27 places 2nd-10th of
    the 3 groups d0..d0+2 + the cup place, 3 + 3 one-leg group rounds, two seeded national rounds, a drawn Final Four, the final."""
    ents = [[d0 + g, p] for g in range(3) for p in range(2, 11)]
    grp = lambda cl: {"legs": 1, "host": "better", "level": "better", "pairing": "best_worst", "clubs": cl}
    r = [grp([3, 4, 5, 6, 7, 8]), grp([12, 13, 14, 15, 16, 17]), grp([21, 22, 23, 24, 25, 26]),
         grp([2, "W0", "W1", "W2"]), grp([11, "W3", "W4", "W5"]), grp([20, "W6", "W7", "W8"])]
    r.append({"legs": 2, "host": "listed", "level": "second", "seeds": [1, 10, 19, 27, "W9"],
              "drawn": ["W10", "W11", "W12", "W13", "W14"], "best_first": [4, 10]})
    r.append({"legs": 2, "host": "listed", "level": "second", "seeds": [0, 9, 18, "W15"],
              "drawn": ["W16", "W17", "W18", "W19"], "best_first": [3, 8]})
    r.append({"legs": 2, "host": "listed", "level": "et_pens", "pairing": "draw", "clubs": ["W20", "W21", "W22", "W23"]})
    r.append({"legs": 2, "host": "listed", "level": "et_pens", "ties": [["W24", "W25"]]})
    return {"key": "c_po", "kind": "promotion", "entrants": ents, "winner_div": wdiv, "loser_div": ldiv, "rank": "level",
            "rounds": r}


def check_c_po_shape(po):
    """MC 15/11 (condition 1): ko_c supports exactly this shape, never a drifted one - a clear error otherwise."""
    ents = [e for e in po.get('entrants', []) if not isinstance(e, dict)]
    cup = [e for e in po.get('entrants', []) if isinstance(e, dict)]
    if not ents or not (isinstance(ents[0], list) and len(ents[0]) == 2) or len(cup) != 1 or 'cup_place' not in cup[0]:
        raise ValueError("c_po: 27 [division, place] entrants (2nd-10th of 3 groups) + one cup_place (ko_c supports only that shape)")
    want = c_po_canonical(ents[0][0], po.get('winner_div'), po.get('loser_div'))
    got = {k: v for k, v in po.items() if k not in ('names', 'flags')}
    got['entrants'] = ents
    cp = cup[0]['cup_place']
    if want != got or cp.get('div') != ents[0][0] or cp.get('groups') != 3:
        raise ValueError("c_po: the play-off differs from the shape ko_c supports (28 entrants, 3 groups, group rounds 5v10 / 6v9 / 7v8 + "
                         "the 4th, seeded national rounds, drawn Final Four, final; engine ita_s3.json) - refused, not played "
                         f"differently: expected {want}, got {got}")


def compile_spec(pos, ndiv, league_names=None):
    """pack.json 'ko_playoffs' -> the bytes gplay.c walks (ended by a 0); raises ValueError on a bad entry.
    league_names: the league's names ({lang: [long, short]}): a 'title' play-off's record line by default (the season
    record's '<league> WINNERS' when the career club wins it, gp_pwin_c)."""
    out = bytearray()
    for po in pos:
        key = po.get('key', '?')
        if key == 'c_po':
            check_c_po_shape(po)
        kind = KINDS.get(po.get('kind'))
        if not kind:
            raise ValueError(f'{key}: kind {" / ".join(KINDS)}')
        nm = po.get('names')                    # (4.0.6: a play-off without names showed its raw key on screen -
        if not (isinstance(nm, dict) and nm and all(isinstance(v, list) and v and all(isinstance(x, str) and x for x in v)
                                                    for v in nm.values())):   # I10p world_gplay 'L1_PO')
            raise ValueError(f"{key}: 'names' {{lang or '*': [long, short]}} required")
        if kind == 7:                           # Argentina: {kind promedio, matches: this season's, loser_div}
            m, ld = po.get('matches'), po.get('loser_div')
            if not (isinstance(m, int) and 1 <= m < 256 and isinstance(ld, int) and (0 < ld < ndiv or ld == EXTERNAL)):
                raise ValueError(f'{key}: promedio needs matches 1..255 and loser_div 1..{ndiv - 1}')
            out += bytes((7, 0, 0, m, ld, 0))
            continue
        ents = []
        for e in po['entrants']:
            if isinstance(e, list) and len(e) == 2:
                d, p = e
                if not (0 <= d < ndiv and p >= 1):
                    raise ValueError(f'{key}: entrant {e}')
                ents.append((0, d, p, 0))
            elif isinstance(e, dict) and e.get('best_without_europe'):
                ents.append((1, e['div'], 0, 0))
            elif isinstance(e, dict) and 'stage_place' in e:   # place of a split stage's kept table (title)
                d, s, a = e.get('div', 0), e['stage_place'], e.get('place', 1)
                if not (0 <= d < ndiv and (0 <= s < 2 or 4 <= s < 8) and a >= 1):   # (4..7: GP_SS)
                    raise ValueError(f'{key}: entrant {e}')
                ents.append((3, d, a, s))
            elif isinstance(e, dict) and 'split_seed' in e:   # 4.0 MLT: seed k of the title decider (gplay.c
                d, s_, k = e.get('div', 0), e.get('stage', 0), e['split_seed']   # split_seed: kept stage s, final table)
                if not (0 <= d < ndiv and 0 <= s_ < 2 and 1 <= k <= 4):
                    raise ValueError(f'{key}: entrant {e}')
                ents.append((6, d, k, s_))
            elif isinstance(e, dict) and 'title_seed' in e:   # 4.0.1 URU / PER: seed k of the national title
                d, k, r_ = e.get('div', 0), e['title_seed'], {'uru': 1, 'per': 2}.get(e.get('rule'))   # play-off
                if not (0 <= d < ndiv and 1 <= k <= 4 and r_):             # (gplay.c title_seed)
                    raise ValueError(f'{key}: entrant {e}')
                ents.append((7, d, k, r_))
            elif isinstance(e, dict) and 'club_team' in e:   # a given club by its team word (NZ: the A-League
                d, g = e.get('div', 0), e['club_team']                # reserves; mkseason resolves {"club": key})
                if not (0 <= d < ndiv and 0 <= g < 0x10000):
                    raise ValueError(f'{key}: entrant {e}')
                ents.append((8, d, g & 0xFF, g >> 8))
            elif isinstance(e, dict) and e.get('loser_of_previous'):   # the play-off before's final loser
                ents.append((4, 0, 0, 0))
            elif isinstance(e, dict) and 'stage_title' in e:   # 4.0 ARG: the Trofeo's finalists from the stage titles
                c, d = e['stage_title'], e.get('div', 0)       # 1 the 1st stage's champion; 2 / 3 the other finalist:
                if not (c in (1, 2, 3, 4) and 0 <= d < ndiv):  # the 2nd stage's champion, or (the same club won both)
                    raise ValueError(f'{key}: entrant {e}')    # the two stages' runners-up (2: the 1st's, 3: the 2nd's);
                                                               # 4 (4.0.1 MEX Campeon de Campeones): the 2nd stage's
                                                               # champion always (with skip_if_same: none if the same)
                ents.append((5, d, c, 0))
            elif isinstance(e, dict) and 'cup_place' in e:   # 4.2 s3shape: the Coppa Italia Serie C's play-off place
                c = e['cup_place']                           # (gplay.c cup_code: the first group's division, the
                d, g, gap = c.get('div'), c.get('groups'), c.get('playout_gap', 0)   # groups, the play-out gap;
                if not (isinstance(d, int) and isinstance(g, int) and 1 <= g <= 4 and 0 <= d and d + g <= ndiv
                        and isinstance(gap, int) and 0 <= gap < 128):           # 'real': the C.U. 209/A rule)
                    raise ValueError(f'{key}: cup_place {{div, groups 1..4, playout_gap 0..127, real}}')
                ents.append((9, d, g, gap | (0x80 if c.get('real') else 0)))
            elif isinstance(e, dict) and e.get('league_cup_winner'):
                a, b = e.get('if_places', [0, 0])
                ents.append((2, 0, a, b))
            else:
                raise ValueError(f'{key}: entrant {e}')
        if not 2 <= len(ents) <= 63:
            raise ValueError(f'{key}: 2..63 entrants')
        rounds, nt, npl, ext = bytearray(), 0, 0, bytearray()
        if po.get('direct_gap'):                # 4.2: entrant 0 wins, no round played, if g+ points ahead of entrant 1
            g = po['direct_gap']
            if not (isinstance(g, int) and 1 <= g < 256 and kind in (1, 4)):
                raise ValueError(f'{key}: direct_gap 1..255 (promotion / playout)')
            ext += bytes((E_DIRECT, g))
        if po.get('rank') == 'level':           # 4.2: a level of groups ranked by place, points, wins, goals, the lot
            ext += bytes((E_LEVEL,))
        elif po.get('rank') is not None:
            raise ValueError(f'{key}: rank "level"')
        def code(m):
            if m == 'BL':
                if not nt:
                    raise ValueError(f'{key}: BL (the best loser) needs an earlier knockout round')
                return BEST_LOSER
            if isinstance(m, int):
                if not 0 <= m < len(ents):
                    raise ValueError(f'{key}: member {m}')
                return m
            mm = re.fullmatch(r'([WLP])(\d+)', str(m))
            if not mm or int(mm.group(2)) >= (npl if mm.group(1) == 'P' else nt):
                raise ValueError(f'{key}: member {m} (W<k> / L<k> of an earlier tie, P<k> an earlier placing)')
            return {'W': 0x80, 'L': 0xC0, 'P': 0x40}[mm.group(1)] | int(mm.group(2))
        nrd = 0
        for rd in po['rounds']:
            for c in list(rd.get('clubs') or []):  # {'best_of': [P..]}: a ranking round first (a group of 0 meetings:
                if isinstance(c, dict) and 'best_of' in c:   # the placings by their own groups' figures), its 1st
                    bo = c['best_of']
                    if not (2 <= len(bo) <= 24 and all(re.fullmatch(r'P\d+', str(m)) for m in bo)):
                        raise ValueError(f'{key}: best_of: 2..24 earlier placings P<k>')
                    rounds += bytes((len(bo), 0x80, HOSTS['neutral'], 0, 0, 0)) + bytes(code(m) for m in bo)
                    rounds += bytes(len(bo))
                    rd = dict(rd, clubs=[f'P{npl}' if x is c else x for x in rd['clubs']])
                    npl += len(bo)
                    nrd += 1
            nrd += 1
            if 'group' in rd:           # a round robin: (members, 0x80 | meetings, host, 0, 0, 0) codes, bonuses
                g, mem = rd['group'], rd['members']
                meet, bonus = g.get('rounds', 2), g.get('bonus', [0] * len(mem))
                if not (2 <= len(mem) <= 24 and meet in (1, 2, 3, 4) and len(bonus) == len(mem)
                        and all(0 <= b < 256 for b in bonus) and g.get('host', 'listed') in ('listed', 'neutral')):
                    raise ValueError(f'{key}: group of 2..24 members, rounds 1..4, a bonus per member, host '
                                     f'listed / neutral')
                rounds += bytes((len(mem), 0x80 | meet, HOSTS[g.get('host', 'listed')], 0, 0, 0))
                rounds += bytes(code(m) for m in mem) + bytes(bonus)
                npl += len(mem)
                continue
            # a best_worst block: the round itself, or its first tie entry {pairing, clubs}; other ties as listed
            tl = list(rd.get('ties') or [])
            blk = rd if rd.get('pairing') else (tl.pop(0) if tl and isinstance(tl[0], dict) else None)
            if blk is not None and (blk.get('pairing') not in ('best_worst', 'draw') or len(blk['clubs']) % 2):
                raise ValueError(f'{key}: pairing best_worst / draw with an even number of clubs')
            if any(isinstance(t, dict) for t in tl):
                raise ValueError(f'{key}: a best_worst block only as the first tie of a round')
            bm = list(blk['clubs']) if blk is not None else []
            mem = bm + [m for t in tl for m in t]
            if 'seeds' in rd:                   # 4.2: seeds v the others drawn, the seed second (hosts the return)
                if blk is not None or tl or len(rd['seeds']) != len(rd.get('drawn', [])) or not rd['seeds']:
                    raise ValueError(f'{key}: seeds and drawn, as many, no ties / pairing')
                mem = list(rd['seeds']) + list(rd['drawn'])
                ext += bytes((E_SEEDED, nrd - 1))
            if 'best_first' in rd:              # 4.2: the best of members i .. j-1 moved to i (by place, the rank)
                bf = rd['best_first']
                if not (isinstance(bf, list) and len(bf) == 2 and 0 <= bf[0] < bf[1] <= len(mem)):
                    raise ValueError(f'{key}: best_first [i, j] of the round\'s members')
                ext += bytes((E_BEST, nrd - 1, bf[0], bf[1]))
            ties, pairing = len(mem) // 2, len(bm) | (0x80 if blk is not None and blk.get('pairing') == 'draw' else 0)
            codes = [code(m) for m in mem]
            legs = rd.get('legs', 1)
            if rd.get('series'):                # best of three: legs byte 3 (single matches, the first to 2 wins)
                if rd['series'] != 3 or legs != 1:
                    raise ValueError(f'{key}: "series": 3 (single matches)')
                legs = 3
            if legs not in (1, 2, 3) or rd.get('host', 'listed') not in HOSTS or rd.get('level', 'et_pens') not in LEVELS:
                raise ValueError(f'{key}: legs 1 / 2, host {sorted(HOSTS)}, level {sorted(LEVELS)}')
            if rd.get('level') in S3_ONLY_LEVELS and key not in S3_KEYS:      # (MC 14/11: no pack picks levels 6 / 7 up silently)
                raise ValueError(f"{key}: level '{rd['level']}' is only for the Serie B / C play-offs {sorted(S3_KEYS)} "
                                 "(4.2 S3 step 1: gplay.c GP_S3SKIP); other specs wait for step 2 to make it general")
            gap = rd.get('gap', 0)
            if not (isinstance(gap, int) and 0 <= gap < 256):
                raise ValueError(f'{key}: gap 0..255 points')
            host = (HOSTS[rd.get('host', 'listed')] | (SKIP_SAME if rd.get('skip_if_same') else 0)
                    | (UEFA_FINAL if rd.get('skip_if_uefa_finalist') else 0))
            rounds += bytes((ties, legs, host, LEVELS[rd.get('level', 'et_pens')], pairing,
                             gap))
            rounds += bytes(codes)
            nt += ties
        if nt > 63 or npl > 64:
            raise ValueError(f'{key}: at most 63 ties, 64 group placings')
        win = po.get('winners', 1)
        if not 1 <= win <= 7:
            raise ValueError(f'{key}: winners 1..7 (flags bits 4-6; bit 7 = skip_second)')
        if not 1 <= win <= 15:
            raise ValueError(f'{key}: winners 1..15')
        wd, ld = po.get('winner_div', 0), po.get('loser_div', 0)
        ld = RESERVE if ld == 'reserve' else ld
        if kind == 8:                           # stage_title: winner_div byte = the stage (0, 1; 2 the Trofeo) | its
            wd, ld = po.get('stage'), 0         # division << 2 (4.0.1 MEX: the entrants', each division its own stages)
            if wd not in (0, 1, 2):
                raise ValueError(f'{key}: stage_title needs "stage" 0 / 1 (the tournaments) or 2 (their champions)')
            sdv = {e.get('div', 0) for e in po.get('entrants', []) if isinstance(e, dict)}
            if len(sdv) > 1 or not sdv <= set(range(min(ndiv, 4))):
                raise ValueError(f'{key}: stage_title entrants of one division (0..3)')
            wd |= (sdv.pop() if sdv else 0) << 2
        if kind in (1, 4) and not ((0 <= wd < ndiv or wd == EXTERNAL) and (0 <= ld < ndiv or ld in (RESERVE, EXTERNAL))):
            raise ValueError(f'{key}: winner_div / loser_div (a division, or "reserve")')
        if rounds and po['rounds'][-1].get('series'):
            raise ValueError(f'{key}: a best-of-three ("series": 3) not as the last round')
        if po.get('draw_pot') and not (len(po['rounds']) > 2 and all('group' in r for r in po['rounds'][:2])):
            raise ValueError(f'{key}: draw_pot needs 2+ leading group rounds (their heads = the first entrants)')
        if po.get('decider') and (po.get('kind') == 'europe' or len(po.get('rounds') or []) != 1
                                  or len(po['rounds'][0].get('ties') or []) != 1):
            raise ValueError(f'{key}: "decider" needs one round of one tie, not europe')
        flags = (1 if po.get('skip_qualified') or po.get('decider') else 0) | (2 if po.get('host_by_record') else 0) | ((win if win > 1 else 0) << 4) \
            | (8 if po.get('draw_pot') else 0) \
            | (4 if po.get('supercup') else 0) | (0x80 if po.get('skip_second') else 0)       # (4.0.1 Colombia: the entrants after the heads drawn into the groups;
                                                     # 4.0.5 'supercup': not played at the season end - the next season's
                                                     # national supercup, supercups2627.json: MEX's Campeon de Campeones;
                                                     # 4.0.5 NZ 'skip_second' 0x80: placings skip B teams - 'winners' bits 4-6)
        if nrd > 16 and ext:
            raise ValueError(f'{key}: an extended play-off has at most 16 rounds')
        if len(ext) > 255:
            raise ValueError(f'{key}: extension over 255 bytes')
        out += bytes((kind | (PO_EXT if ext else 0), len(ents), nrd, wd, ld, flags))
        if ext:
            out += bytes((len(ext),)) + ext
        out += b''.join(bytes(e) for e in ents) + rounds
    stages = set()                              # 4.0 ARG: the Trofeo's entrants (type 5) read GP_OUT.sres of the stage
    for po in pos:                              # titles 0 and 1 (of their division), filled earlier in the same pass
        sdv = next((e.get('div', 0) for e in po.get('entrants', []) if isinstance(e, dict)), 0)
        if KINDS.get(po.get('kind')) == 8:
            if (po.get('stage'), sdv) in stages:
                raise ValueError(f"{po.get('key', '?')}: stage {po.get('stage')} of division {sdv} twice")
            stages.add((po.get('stage'), sdv))
        if any(isinstance(e, dict) and 'stage_title' in e for e in po.get('entrants', [])) and \
                not {(0, sdv), (1, sdv)} <= stages:
            raise ValueError(f"{po.get('key', '?')}: a 'stage_title' entrant needs the stage_title play-offs of stages 0 and "
                             f"1 (its division's) before it")
    out = bytes(out + b'\0')
    SPEC_NAMES[out] = [(po.get('names') or {}, po.get('key', '?'),
                        po.get('record') or (league_names if po.get('kind') == 'title' else None)) for po in pos]
    SPEC_STAGES[out] = [(po['stage'], po.get('names') or {}, po.get('key', '?'),
                         next((e.get('div', 0) for e in po.get('entrants', []) if isinstance(e, dict)), 0)) for po in pos
                        if KINDS.get(po.get('kind')) == 8 and po.get('stage') in (0, 1, 2)]
    keys = [po.get('key') for po in pos]
    for po in pos:                      # 'then_build': the key of the play-off built when this one ends
        if po.get('then_build') is not None and po['then_build'] not in keys:
            raise ValueError(f"{po.get('key', '?')}: then_build {po['then_build']!r}: no such play-off key")
    import rnames
    rn = bytearray()
    for po in pos:
        names = po.get('round_names') or _default_rnames(po)
        if not (isinstance(names, list) and len(names) <= RN_KG and all(x is None or x in rnames.KEYS for x in names)):
            raise ValueError(f"{po.get('key')}: round_names: up to {RN_KG} of {' '.join(rnames.KEYS)} (one per game round)")
        rn += bytes(rnames.KEYS[x] if x else 0 for x in names) + bytes(RN_KG - len(names))   # (None: the game's)
    RNAMES[out] = bytes(rn)
    THEN[out] = bytes(keys.index(po['then_build']) + 1 if po.get('then_build') is not None else 0 for po in pos)
    if any(po.get('kind') == 'title' and po['rounds'] and 'group' in po['rounds'][0] for po in pos):
        T2_SPECS.add(out)               # (a group contest played in a career: the engine block's item 'GS')
    ba = [(i, po['build_after']) for i, po in enumerate(pos) if po.get('build_after')]
    for i, name in ba:
        if KINDS.get(pos[i].get('kind')) != 8 or not isinstance(name, str):
            raise ValueError(f"{pos[i].get('key', '?')}: build_after (a split stage's 'then' name) needs kind stage_title")
    BUILD_AFTER[out] = list(dict.fromkeys(BUILD_AFTER.get(out, []) + ba))   # (4.0.2: two leagues may compile to the
    return out                                  # same bytes - Guatemala and Honduras: each keeps its own 'then' names;
                                                # the last one alone left gua_ap without a routine, no final phase)


PLAY_ASM = '''
%if SC_ON
gp_scrow:                               ; 4.2 supercups-s1 (MC 15/11, finding B): replaces CareerGameListCommon's cup row
    mov word [esi + 4], 0               ; `mov word [esi + 4], 0` (its first line, the label already in [esi + 38]): a
    pushad                              ; slot-4 row of the played UEFA Super Cup keeps its own name after slot 4 holds
    push es                             ; the national supercup (gp_scrow_c: 0 = the slot's label stays)
    push ds
    pop es
    cld
    push dword [A6R]                    ; (the row: [0] its slot, [1] its week)
    call gp_scrow_c
    add esp, 4
    pop es
    test eax, eax
    jz .x
    add eax, STR_BASE_
    mov esi, [esp + 4]
    mov [esi + 38], eax
.x: popad
    ret
%endif

%if STG_ON
gp_cal:                                 ; 4.0: replaces the career calendar's league row `mov word [esi + 4], 1` (its
    mov word [esi + 4], 1               ; second line hidden): the league day's stage / group short title as its first
                                        ; line (gp_scal_c; the pack title's short form, <= 16 like LIGA PROFESIONAL)
    pushad
    push es
    push ds
    pop es
    cld
    mov eax, [A6R]                      ; (the row: +1 its week)
    movzx eax, byte [eax + 1]
    push eax
    push dword STG_TAB
    mov eax, [SLOTS_]                   ; (slot 0: the league)
    push eax
    call gp_scal_c
    add esp, 12
    pop es
    test eax, eax
    jz .x
    mov esi, [esp + 4]
    mov [esi - 56 + 38], eax            ; (the first line: the league's short name -> the stage's; the second stays hidden)
.x: popad
    ret
%endif

gp_after:                               ; 4.0 after a career load (arg97's arg_load, after ProcessCareerFile)
%if CD_ON
    pushad                              ; (4.0.1: a 4.0 save's play-off built over an emptied Coppa D tie dropped,
    push es                             ; cd_fixload_c - before gp_sync points slot 4 at it)
    push ds
    pop es
    cld
    movzx eax, word [CAL_CUR]
    push eax
    push dword CAL
    movzx eax, byte [SEASONPLAYING]
    push eax
    push dword [SLOTS_]
    call cd_fixload_c
    add esp, 16
    pop es
    popad
%endif
    call gp_sync
%if CD_ON
    mov eax, [SLOTS_ + 8]               ; (the Coppa D in slot 2: its contest pointer back, ProcessCareerFile left 0)
    test eax, eax
    jz .ns1
    cmp byte [eax + 2Dh], CDS1_ID
    jne .nd
    mov dword [D8CAA + 8], CDS1
    jmp .ns1
.nd:
    call gp_cdmem                       ; (rc4: a Coppa D club with no Coppa D there: ProcessCareerFile rebuilt slot 2's
    jz .ns1                             ; pointer - the C. IT SERIE C - over an empty buffer whose stale winner, a club
    mov dword [D8CAA + 8], 0            ; not loaded after a job change, trapped the season end: no contest, as at
    pushad                              ; the season start; 4.0.1: slot 2's own 443h only - B52h ran over slot 4,
    mov edi, [SLOTS_ + 8]               ; the next buffer: a Coppa D tie there came back empty, read as a league
                                        ; over -> gp_lend built the play-off at match day 5, Gianmarco's FIDELIS)
    push es
    push ds
    pop es
    cld
    mov ecx, 443h
    xor eax, eax
    rep stosb
    pop es
    sub edi, 443h
    mov word [edi + 39h], 0FFFFh
    mov ecx, [CD_NM]
    add ecx, STR_BASE_
    mov [edi + 27h], ecx
    popad
.ns1:
%endif
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    xor ebp, ebp                        ; (the career country's play-off names, as gp_sack finds them)
    mov edx, [D8CAA]
    test edx, edx
    jz .nm
    call gp_find
    jz .nm
    sub esi, GP_TAB
    mov eax, esi
    xor edx, edx
    mov ecx, 9
    div ecx
    mov ebp, [GP_NMT + eax * 4]
.nm:
    call gp_mgr                          ; 4.0.5 (phase 0: a one-tie contest's names - the Coppa D's, a supercup's -
    mov [GP_MGR], ax                    ; from this exe's tables: the career club, the tables as gp_adv sets them)
%if CD_ON
    call W_GT             
    jne .ncd
    mov al, [SLT + WORLD_BYTE]
    cmp al, [CD_TAB]
    jne .ncd
    mov dword [GP_CDT], CD_TAB
    mov dword [GP_CDNM], CD_NM
.ncd:
%endif
%if SC_ON
    mov dword [GP_SCT], SC_TAB
%endif
    push dword 0
    call gp_fixload                     ; (phase 0: the knockouts' contest names)
    add esp, 4
    call gp_repoint
    push es                             ; 4.2 option C: a 4.1 save's record lines through DATA/STRMAP41.DAT first
    push ds                             ; (gp_strmap_c: no release tag and the engine block's 4.1 item seen)
    pop es
    cld
%if EN41_ON
    movzx eax, byte [EN41_]
%else
    xor eax, eax
%endif
    push eax
    movzx eax, byte [SLT + SM_TAG]
    push eax
    push dword SEASREC
    call gp_strmap_c
    add esp, 12
    pop es
    push dword 1
    call gp_fixload                     ; (phase 1: the season records' league lines)
    add esp, 4
    ret

gp_fixload:                             ; [esp + 4] = the phase, ebp = GP_NM or 0
    push es
    push ds
    pop es
    cld
    push dword [esp + 8]
    push dword SLOTS_
    push dword STR_BASE_
    push dword SEASREC
    push ebp
    call gp_fixload_c
    add esp, 20
    pop es
    ret

gp_repoint:                             ; 4.0 after a career load (gp_after): the slot buffers' long-name
    push es                             ; pointers and titles from this exe's contest structs (gp_repoint_c)
    push ds
    pop es
    cld
    push dword O2_END_
    movzx eax, word [CAR_DIV]
    push eax
    push dword STR_BASE_
    push dword D8CAA
    push dword SLOTS_
    call gp_repoint_c
    add esp, 20
    pop es
    ret

gp_mgr:                                 ; S6a (c, MC 15/11): ax = the manager's club, the anchor of GP_MGR / GP_IN.mgr:
    cmp word [GAMETYPE], 4              ; a career's CAREERTEAM (as before); any other mode - a world SEASON - the
    jne .s                              ; first human-controlled club (teamControls != 1) of the season's clubs
    mov ax, [CAREERTEAM]                ; (SELTEAMS, the league's own order: the game's own data, kept in a .SEA),
    ret                                 ; 0 when every club is the computer's. Never CAREERTEAM outside a career:
.s: push ecx                            ; a SEASON after a career left it stale (test_s6a_careerteam, the (c)
    push esi                            ; proof world_season_mgr)
    xor eax, eax
    mov esi, [SELTEAMS]
    movzx ecx, word [NUMSEL]
.l: test ecx, ecx
    jz .r
    cmp byte [esi + 4], 1
    jne .h
    add esi, 684
    dec ecx
    jmp .l
.h: mov ax, [esi]
.r: pop esi
    pop ecx
    ret

gp_hum:                                 ; S6a (c, MC 15/11): GP_HUM / GP_NHUM = the human-controlled clubs (gp_perm_c's
    push ecx                            ; +4Bh count): a career's club (gp_mgr), a world SEASON's teamControls != 1
    push esi                            ; clubs of SELTEAMS (league order, at most 64); eax trashed
    push edi
    mov edi, GP_HUM
    cmp word [GAMETYPE], 4
    jne .s
    call gp_mgr
    mov [edi], ax
    xor ecx, ecx
    test ax, ax
    setnz cl
    jmp .w
.s: xor ecx, ecx
    mov esi, [SELTEAMS]
    movzx eax, word [NUMSEL]
.l: test eax, eax
    jz .w
    cmp byte [esi + 4], 1
    je .n
    cmp ecx, 64
    jae .n
    push eax
    mov ax, [esi]
    mov [edi + ecx * 2], ax
    pop eax
    inc ecx
.n: add esi, 684
    dec eax
    jmp .l
.w: mov [GP_NHUM], ecx
    pop edi
    pop esi
    pop ecx
    ret

gp_c:                                   ; eax = a C function: called with es = ds, cld (C may use string ops)
    push es
    push ds
    pop es
    cld
    call eax
    pop es
    ret

gp_clrn:                                ; GP_IN's captured counts cleared
    push eax
    push ecx
    xor eax, eax
    mov ecx, GD_N
.z:
    mov [GP_IN + O_N + ecx - 1], al
    loop .z
    pop ecx
    pop eax
    ret

gp_regs:                                ; the game's pseudo registers D0 .. A6 <-> GP_REGS (eax = 0: save, 1: back)
    pushad
    mov esi, D0R
    mov edi, GP_REGS
    test eax, eax
    jz .c
    xchg esi, edi
.c:
    mov ecx, 15
.l:
    mov eax, [esi]
    mov [edi], eax
    add esi, 4
    add edi, 4
    loop .l
    popad
    ret

gp_setup:                               ; ZF = 0 if the career league (D8CAA) is a country of GP_TAB: its spec, names,
    mov edx, [D8CAA]                    ; nd, the career club's division's current table (competitionFileBuffer),
    test edx, edx                       ; the club, the week just played, the game type, the season into GP_IN
    jz .no
    call gp_find
    jz .no
    mov eax, [esi + 5]
    mov [GP_IN + O_SPEC], eax
    sub esi, GP_TAB                     ; its names (GP_NMT, by the entry's index)
    mov eax, esi
    xor edx, edx
    mov ecx, 9
    div ecx
    push eax
    mov eax, [GP_NMT + eax * 4]
    mov [GP_NM], eax
    pop eax
    push eax
    mov eax, [GP_RNT + eax * 4]
    mov [GP_RN], eax
    pop eax
    mov eax, [GP_THT + eax * 4]
    mov [GP_TH], eax
    mov edx, [D8CAA]
    mov al, [edx + 9]
    mov [GP_IN], al                     ; (nd)
    call gp_clrn
    movzx eax, word [D6CDC]             ; the career club's division: its table
    cmp eax, GD_N
    jae .no
    mov [GP_IN + O_MDIV], al
    push eax                            ; (split's kept stage table too: GP_IN.st, stage_place entrants)
    push es                             ; (es first: the C code's arguments right above the return address)
    push ds
    pop es
    cld
    push dword SP_MAGIC
    push eax
    push dword [SELTEAMS]
    push dword 0                        ; (4.0.1: the career league's block, GP_SHB[0])
    push dword SP_ST
    push dword CFB
    call gp_keep
    add esp, 24
    pop es
    pop eax
    mov ebp, CFB
    call gp_rows
    call gp_mgr          
    mov [GP_IN + O_MGR], ax
    movzx eax, word [CAL_CUR]           ; the week of the match day just played (its calendar entry +1)
    movzx eax, byte [CAL + eax + 1]
    mov [GP_IN + O_WEEK], ax
    mov al, [GAMETYPE]
    mov [GP_IN + O_GT], al
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    or esp, esp
    ret
.no:
    xor eax, eax
    ret

gp_calold:                              ; al = a slot: its calendar entries (an earlier contest's, e.g. the Apertura's
    pushad                              ; knockout before the Clausura's): the played ones get round byte FEh (cseg_8BC06
    movzx ecx, word [CAL - 4]           ; finds a round's entry by (slot, round) from the start, and wrote the new
    mov esi, CAL                        ; contest's career match into the old one: the Trofeo never played; a later
    movzx edx, word [CAL_CUR]           ; quit); 4.0.5: the ones still to come (after the current entry) are REMOVED -
    add edx, esi                        ; the game plays every day of a slot for the contest in it whatever its round
    mov ebp, esi                        ; byte (conti's Libertadores days, NZ's OFC days ran another contest on)
.e: test ecx, ecx                       ; (ebp = the calendar's end)
    jz .e2
    movzx ebx, word [ebp + 2]
    test ebx, ebx
    jz .e2
    add ebp, ebx
    dec ecx
    jmp .e
.e2:
.l: cmp esi, ebp
    jae .x
    movzx ebx, word [esi + 2]
    test ebx, ebx
    jz .x
    cmp [esi], al
    jne .n
    cmp esi, edx
    ja .d
    mov byte [esi + 7], 0FEh
.n: add esi, ebx
    jmp .l
.d: push esi                            ; (as gplay.c cal_drop / conti ct_newcup: the rest moves down, the count - 1)
    push eax
    mov edi, esi
    add esi, ebx
    mov ecx, ebp
    sub ecx, esi
    push es
    push ds
    pop es
    cld
    rep movsb
    pop es
    pop eax
    pop esi
    sub ebp, ebx
    dec word [CAL - 4]
    jmp .l
.x:
    popad
    ret

gp_s3busy:                              ; 4.0.5 NZ: ZF = 0 when the career calendar has a slot-3 day after the current
    pushad                              ; entry (a contest there still running)
    movzx ecx, word [CAL - 4]
    mov esi, CAL
    movzx edx, word [CAL_CUR]
    add edx, esi
    xor eax, eax
.l: test ecx, ecx
    jz .r
    movzx ebx, word [esi + 2]
    test ebx, ebx
    jz .r
    cmp esi, edx                        ; (after the current entry: the one being played / just played is done)
    jbe .n
    cmp byte [esi], 3
    jne .n
    inc eax
    jmp .r
.n: add esi, ebx
    dec ecx
    jmp .l
.r: test eax, eax
    popad
    ret

gp_s3due:                               ; 4.0.5 NZ (gp_adv): a slot-3 ko waiting (t2_defer) and slot 3 free -> its
    pushad                              ; weeks from now on (t2_due), installed
    call W_GT             
    jne .x
    push dword 0                        ; (any waiting: ko 0 / 1)
    call t2_waiting
    add esp, 4
    mov ebx, eax
    push dword 1
    call t2_waiting
    add esp, 4
    or eax, ebx
    jz .x
    call gp_s3busy
    jnz .x
    mov eax, t2_due
    call gp_c
    test eax, eax
    jz .x
    mov [GP_BUILT], eax
    call gp_install
.x: popad
    ret

gp_gf:                                  ; 4.0.5 NZ (gp_adv): a type-2 group contest of ours waiting for its Grand
    pushad                              ; Final (gplay.c gf_step_c), slot 3 free -> the final built into slot 4 (ko[1])
    call W_GT             
    jne .x
    call gp_s3busy
    jnz .x
    mov dword [GP_S3], DIY              ; (the group's last day: the event just done, still in the working DIY)
    mov eax, [SLOTS_ + 12]              ; (rc17: or slot 3's own buffer, written back - after a match played for
    mov [GP_S3B], eax                   ; real; gf_step_c takes the one holding the whole group played)
    call gp_mgr          
    mov [GP_MGR], ax
    mov eax, gf_step_c
    call gp_c
    test eax, eax
    jz .x
    cmp eax, 4
    je .drop
    mov [GP_BUILT], eax                 ; (2: ko[1], the final - over the placeholder's days, gp_install's gp_calold)
    call gp_install
    jmp .x
.drop:                                  ; (the career club not in it: the placeholder's days are no longer its days -
    movzx eax, word [CAL_CUR]           ; gplay.c gf_drop_c, rc20; NOT removed: this advance may come inside a day of
                                        ; the game's - the club's rest day, the group's last round - and an entry gone
                                        ; under it left the squad screen for ever)
    push eax
    push dword CAL
    call gf_drop_c
    add esp, 8
    push eax
    cmp dword [GP_GFT], 9               ; 4.1.1: the real final without the career club (ko[1]): its two clubs into
    jne .nr                             ; slot 4, as gp_install's tail - the game's simulated match decides it (gp_rec
    mov esi, GP_ST + ST_KO + KO_SIZE    ; -> gf_done); before, the placeholder's clubs (the career club) played it
    mov ax, [esi + KO_TEAM]
    mov [LIST4], ax
    mov ax, [esi + KO_TEAM + 2]
    mov [LIST4 + 2], ax
    mov dword [A4R], SLOT4
    mov word [D7R], 0
    pushad
    call C8EE5D
    popad
    mov word [SLOT4 + 4Bh], 0           ; (no human club in it)
.nr:
    pop eax
    test eax, eax
    jz .x
    mov word [NOCAREER], 1              ; (no career day left: the menu's FINISH SEASON - cseg_8EC2B's word)
.x: popad
    ret

gp_install:                             ; GP_BUILT (gp_lend_c): each ko built into its slot (4, or 3: Season's second,
    xor ebx, ebx                        ; a career's group contest)
.k:
    cmp ebx, 2
    jae .x
    bt dword [GP_BUILT], ebx
    jnc .n
    imul esi, ebx, KO_SIZE
    add esi, GP_ST + ST_KO
    mov al, [esi + KO_SLOT]
    cmp al, 3                           ; 4.0.5 NZ: slot 3 still has days to come (another contest's: the OFC CL) ->
    jne .free                           ; this ko waits (gplay.c t2_defer), gp_adv installs it once slot 3 is free
    call gp_s3busy
    jnz .busy
    pushad                              ; (test builds, GPLAY_S3DEFER: slot 3 taken once - the OFC's late day of
    mov eax, t2_force                   ; Davide's rc17 career, the group deferred a week)
    call gp_c
    mov [esp + 28], eax
    popad
    test eax, eax
    jz .free
.busy:
    pushad
    push ebx
    call t2_defer
    add esp, 4
    popad
    test ebx, ebx                       ; (the group, ko[0]: a Grand Final's placeholder as the career club's day
    jnz .n                              ; after slot 3's last one - gplay.c gf_anchor_c)
    pushad
    call gp_mgr          
    mov [GP_MGR], ax
    push es
    push ds
    pop es
    cld
    movzx eax, word [CAL_CUR]
    push eax
    push dword CAL
    call gf_anchor_c
    add esp, 8
    pop es
    test eax, eax
    jz .na
    or dword [GP_BUILT], 2
.na:
    popad
    jmp .n
.free:
    cmp byte [esi + KO_SLOT], 3         ; 4.3 row 122 (Enzo, MC 27/11 site A): slot 3 reloaded - the contest leaving it
    jne .f0                             ; (the OFC CL's final just played) to conti first (ct_s3out, through
    cmp word [GAMETYPE], 4              ; 4.3 REGISTRO (Enzo, MC 28/11 F2), a career only: the season record's slot-3
    jne .s3o                            ; line computed now, for the last time - cseg_39392's block 3 on the contest
    pushad                              ; leaving slot 3 (REC = this season's record); every later refresh keeps it
    push es                             ; (gp_rg3: slot 3 = one of our kos). What block 3 + LOOKUP + POS write is put
    push ds                             ; back: the game's emulated registers D0..A6 (60 B) and LOOKUP's two flags
    pop es                              ; (RG3_LKF); only the record's +59h stays (test_gp_rg3's memory diff)
    cld
    push dword [RG3_LKF]
    sub esp, 60
    mov esi, D0R
    mov edi, esp
    push 15
    pop ecx
    rep movsd
    call GETSEASON
    mov eax, [A0R]
    mov [A5R], eax
    call RG3_BLK
    mov esi, esp
    mov edi, D0R
    push 15
    pop ecx
    rep movsd
    add esp, 60
    pop dword [RG3_LKF]
    pop es
    popad
.s3o:
    mov eax, [GP_S3OUTP]                ; GP_S3OUTP: conti.patch fills it; 0 without conti)
    test eax, eax
    jz .f0
    pushad
    call eax
    popad
.f0:
    mov al, [esi + KO_SLOT]
    call gp_calold
    cmp byte [esi + KO_SLOT], 4
    jne .s3
    pushad
    push es                             ; slot 4 cleared, as never used this season
    push ds
    pop es
    mov edi, SLOT4
    mov ecx, 443h
    xor eax, eax
    cld
    rep stosb
    pop es
    lea eax, [esi + KO_CON]             ; slot 4: buffer + calendar (cseg_8B2D3, as cseg_8DAC3 at a season start)
    mov [A0R], eax
    mov word [D0R], 4
    mov word [D1R], 0
    mov word [D2R], 0
    push word [CAREERTEAM]              ; S6a (A, 4.2, Davide 16/11): cseg_8B2D3's slot-4 branch writes careerTeam
    cmp word [GAMETYPE], 4              ; into the new contest's team words (cseg_8B44A, one per entrant) and checks
    je .ct                              ; them loaded (0x17281 -> VerifyTeamLoaded) before .t below writes the real
    call gp_mgr                         ; clubs: a career's club passes, a world SEASON's careerTeam 0 trapped (Malta's
    movzx ecx, byte [esi + KO_N]        ; Final Four). In a SEASON, for this call only: the season's human club when
    xor ebx, ebx                        ; it is in the ko, else the ko's first entrant (a loaded club); restored after
.cm:cmp ebx, ecx
    jae .c0
    cmp ax, [esi + KO_TEAM + ebx * 2]
    je .cs
    inc ebx
    jmp .cm
.c0:mov ax, [esi + KO_TEAM]
.cs:mov [CAREERTEAM], ax
.ct:pushad
    call C8B2D3
    mov al, 4                           ; (no replay days: a level tie is decided by gp_draw / its level)
    call CAL_NOREPLAY
    popad
    pop word [CAREERTEAM]
    movzx ecx, byte [esi + KO_N]
    xor ebx, ebx
.t:
    mov ax, [esi + KO_TEAM + ebx * 2]   ; its clubs, as cseg_8ECAE's loop lists them
    mov [LIST4 + ebx * 2], ax
    inc ebx
    cmp ebx, ecx
    jb .t
    mov dword [A4R], SLOT4              ; cseg_8ECAE's tail: teams into slot 4, pointers, saved
    mov word [D7R], 0
    pushad
    call C8EE5D
    popad
    push es                             ; 4.0.5 NZ: a placeholder Grand Final - no pairing in the fixture list
    push ds
    pop es
    cld
    movzx eax, word [CAL_CUR]
    push eax
    push dword CAL
    call gf_hide_c
    add esp, 8
    pop es
    cmp word [GAMETYPE], 4              ; S6a (A): a world SEASON's ko with its human club(s) but no match of theirs
    je .hr                              ; in it (a tie decided at build time - Serie C's play-out gap: the 16th safe,
    call gp_hum                         ; the 17th v 18th played): the game counted them (+4Bh), so its days got the
    push es                             ; 'human, no match' flag (byte 6 FFh, cseg_8BC06) and PARTITA's loop
    push ds                             ; (cseg_8E3DA) ran past the calendar's end looking for their day - a hang.
    pop es                              ; As gp_gf's real final without the career club: +4Bh 0, the flags 0 (gp_hrest_c)
    cld                                 ; -> FINISCI STAGIONE simulates it. Careers: unchanged (gp_need builds a
    mov eax, esi                        ; career's ko only with the club's own tie in it)
    sub eax, GP_ST + ST_KO
    xor edx, edx
    mov ecx, KO_SIZE
    div ecx
    push eax
    movzx eax, word [CAL_CUR]
    push eax
    push dword CAL
    call gp_hrest_c
    add esp, 12
    pop es
    test eax, eax
    jnz .hr
    mov word [SLOT4 + 4Bh], 0
.hr:popad
    jmp .n
.s3:
    pushad                              ; slot 3: its clubs from the contest's list (cseg_8B2D3 D0 = 3, D2 = 0)
    lea eax, [esi + KO_CON]
    mov [A0R], eax
    mov word [D0R], 3
    mov word [D1R], 0
    mov word [D2R], 0
    call C8B2D3
    mov al, 3                           ; (no replay days)
    call CAL_NOREPLAY
    call gp_mgr                          ; 4.0.5 NZ: a group contest with a Grand Final - its placeholder final in
    mov [GP_MGR], ax                    ; slot 4 after the group (gf_place_c: ko[1], installed by this loop next)
    mov eax, gf_place_c
    call gp_c
    test eax, eax
    jz .p
    or dword [GP_BUILT], 2
.p: popad
.n:
    inc ebx
    jmp .k
.x:
    ret

gp_lend:                                ; replaces `call cseg_8ECAE` (the career league's last match day) before
    pushad                              ; dplay's dp_lend (or the game's): in a country of GP_TAB the career club's
    mov eax, [A0R]                      ; (4.0.1: only for the league's own buffer, slot 0 - the callers test the
    cmp eax, [SLOTS_]                   ; played slot's contest: an empty one, type 0 with [2Bh] = [5Fh] = 0, looks
    jne .skip                           ; like a league over; none of them, nor the game's own, at a cup's match)
    call gp_setup                       ; play-off (Season: the division's play-off and play-out) into slot 4 (3)
    jz .next
%if FORCE_ON
    mov dword [GP_CFB], CFB             ; (GPLAY_FORCE test builds: the league's own table too)
    mov eax, gp_forcecfb
    call gp_c
%endif
    mov eax, gp_need
    call gp_c
    test eax, eax
    jz .none
    mov eax, gp_need_pre                ; (rc19: + the divisions of the country's other play-offs, for the preview)
    call gp_c
    call gp_sims                        ; the other divisions of its entrants simulated now (as cseg_8ECAE does for
.built:                                 ; a native play-off's clubs), their tables kept for the season end
    mov eax, gp_lend_c
    call gp_c
    mov [GP_BUILT], eax
    push eax
%if S3SKIP
    call gp_s3pre                       ; (4.2 S3: the preview skips the play-offs dplay runs this season)
%endif
    mov eax, gp_pre_c                   ; (rc19: the other play-offs previewed - the club's own are its contests)
    call gp_c
    pop eax
    call gp_clrn
    test eax, eax
    jz .next
    call gp_install
    popad
    ret
.none:
    call gp_pre                         ; (rc19: no play-off of the career club - its country's previewed now)
    call gp_clrn
.next:
    mov eax, [D8CAA + 16]               ; (D8CBA = one of our contests, e.g. built mid-season by gp_build: the native
    lea ebx, [GP_ST + ST_KO + KO_CON]   ; division play-off path of cseg_8ECAE would read it as a league record's
    cmp eax, ebx                        ; play-off, with a stale D8CC0: skip it)
    je .fr
    add ebx, KO_SIZE
    cmp eax, ebx
    je .fr
.go:
    popad
    jmp GP_LEND_NEXT
.fr:                                    ; 4.2 rc4 (Convergence 21/11): the preseason friendly (K_FR) keeps slot 4's
    cmp byte [ebx - KO_CON + 6], 13     ; pointer all season - over by the league's end: slot 4 empty again, as in
    jne .skip                           ; a FRND=0 career, and dplay's / the game's play-off built (it was skipped:
    mov dword [D8CAA + 16], 0           ; Serie C's play-off lost)
    jmp .go
.skip:
    popad
    ret

gp_sims:                                ; GP_IN.sim[]'s divisions simulated now (cseg_3ABB2), their rows into GP_IN,
    xor ebx, ebx                        ; kept (gp_simkeep_pre) - gp_lend's and gp_pre's
.sim:
    cmp ebx, SDX_N
    jae .x
    movzx ecx, byte [GP_IN + O_SIM + ebx]
    cmp ecx, 0FFh
    je .sn
    pushad
    xor eax, eax
    call gp_regs
    mov word [F846], 1
    call SAVESEL
    mov edx, [D8CAA]
    mov [A0R], edx
    mov [D0R], cx
    call C3ABB2                         ; the whole division simulated (cseg_3ABB2) into DIY
    pushad                              ; (4.0.6 #26: its rows read now, SELTEAMS still the division's selection -
    mov eax, [esp + 32 + 24]            ; after RESTSEL each row's global number came off the career league's list
    mov ebp, DIY                        ; at its index: NZ's Southern winner took AUCKLAND FC RES's, a B team to
    call gp_rows                        ; sec_find, dropped from the preview's Championship; eax = the outer
    popad                               ; pushad's ecx, the division)
    call RESTSEL
    mov word [F846], 0
    mov eax, 1
    call gp_regs
    popad
    pushad
    mov [GP_DIV], cl                    ; (rc19: the division - gp_rows above left ecx = the row count: the kept
    mov dword [GP_DIYP], DIY            ; table was filed under it, never restored at the season end)
    mov eax, gp_simkeep_pre
    call gp_c
    popad
.sn:
    inc ebx
    jmp .sim
.x:
    ret

gp_pre:                                 ; rc19 (Davide): the career league over, the career club in none of its
    pushad                              ; country's play-offs - the divisions they need simulated now and kept
    mov eax, gp_need_pre                ; (gp_need_pre / gp_simkeep_pre), then the preview gp_pre_c: their winners
    call gp_c                           ; on the WINNERS page before the season-end menu; CONTINUA decides the same
    test eax, eax
    jz .x
    call gp_sims
%if S3SKIP
    call gp_s3pre
%endif
    mov eax, gp_pre_c
    call gp_c
.x:
    popad
    ret

gp_build:                               ; mid-season (4.0's engine.after_stage): play-off GP_BPI of the career
    pushad                              ; league's spec into slot 4, its first week GP_BWEEK + 1, its entrants from
    call gp_setup                       ; the career club's league as it stands (GP_IN; no early simulations)
    jz .x
    mov ax, [GP_BWEEK]
    mov [GP_IN + O_WEEK], ax
    mov eax, [GP_BPI]
    mov [GP_BPIC], eax
    mov eax, gp_build_c
    call gp_c
    mov [GP_BUILT], eax
    call gp_clrn
    test eax, eax
    jz .x
    call gp_install
.x:
    popad
    ret
GP_BPI: dd 0
GP_BWEEK: dd 0

gp_ours:                                ; ZF = 0 and GP_K = the ko index if DIY holds our contest of this season
    pushad
    mov al, [DIY + 2Dh]
    mov [GP_CID], al
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    mov eax, gp_ours_c
    call gp_c
    mov [GP_K], eax
    inc eax
    popad
    ret

gp_bdiv:                                ; (4.2, benchx bx_look) eax = gp_bdiv_c (the contest in DIY: a play-off of ours ->
    push ecx                            ; its team file | its lowest division << 8, else 0FFFFh); gplay's GP_K, GP_CID,
    push edx                            ; GP_SEAS kept (bx_look runs in the menus and the match too)
    push dword [GP_K]
    mov cl, [GP_CID]
    mov ch, [GP_SEAS]
    push ecx
    mov al, [DIY + 2Dh]
    mov [GP_CID], al
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    mov eax, gp_bdiv_c
    call gp_c
    pop ecx
    mov [GP_CID], cl
    mov [GP_SEAS], ch
    pop dword [GP_K]
    pop edx
    pop ecx
    ret

gp_decisive:                            ; ZF = 0 if the match just played decides its tie (single, or a second leg)
    cmp word [DIY + 14Bh], 2
    jne .y
    cmp word [DIY + 149h], 0
    ret
.y:
    or esp, esp
    ret

gp_pair:                                ; the match's two clubs -> GP_A, GP_B
    mov esi, [A1R]
    mov ax, [esi]
    mov [GP_A], ax
    mov esi, [A2R]
    mov ax, [esi]
    mov [GP_B], ax
    ret

gp_draw:                                ; at cseg_2AE97's 'draw -> replay' mark (after historic's coin_draw, dplay's
    call GP_DRAW_NEXT                   ; dp_draw): a level tie of ours -> the better placed club
    pushad
    call gp_ours
    jz .fe
    call gp_decisive
    jz .x
    test byte [D7R], 2                  ; (decided already)
    jnz .x
    call gp_pair
    mov eax, gp_draw_c
    call gp_c
    test eax, eax                       ; (a type-2 contest: the game's rules)
    js .x
    and byte [D7R], 0FEh
    or byte [D7R], 2
    or [D7R], al                        ; (1: the second club)
.x:
    popad
    ret
.fe:                                    ; rc2 (MC 21/11): a slot-4 one-tie contest of ours (id FEh, ko_one) that gplay no
    cmp byte [DIY + 2Dh], 0FEh          ; longer holds (a lost ko[0]) never asks the game for a replay - the calendar has
    jne .x                              ; no replay row for it (the original int3 after the names-table search): a level
    test byte [D7R], 2                  ; match stands, decided for the home club
    jnz .x
    and byte [D7R], 0FEh
    or byte [D7R], 2
    jmp .x

gp_rec:                                ; at cseg_2AE97's end (the match's result), before dplay's dp_rec: a decisive
    pushad                              ; match of ours -> its tie's winner (the state)
    call gp_ours
    jz .x
%if PORT_ON
    mov eax, [GP_PLEG]                  ; (4.2 fixture port: every match of ours -> fpad.c fp_leg: a K_PORT one's D1..D7,
    test eax, eax                       ; A1 / A2 - MC 14/11: the copy is fpad.c's, obj4)
    jz .np
    call gp_c
.np:
%endif
    call gp_decisive
    jz .x
    test byte [D7R], 2
    jz .x
    call gp_pair
    movzx eax, byte [D7R]
    and eax, 1
    mov [GP_W], eax
    call gp_week
    mov eax, gp_rec_c
    call gp_c
    cmp dword [GP_LAST], 0              ; (the contest ended here: every later round decided without a match - the
    je .x                               ; game's own last-round path, cseg_28E76's +57h + 1 == +59h: its winner, +55h)
    mov ax, [NCW + 57h]
    inc ax
    mov [NCW + 59h], ax
.x:
    popad
    jmp GP_REC_NEXT
gp_recmov:                              ; (no dplay: the instruction it replaced)
    mov ax, [W11F9CC]
    ret

gp_perm:                                ; lib97 nc_adv's slot (NC_DPP; dplay's dp_perm after it): ecx = the next
    pushad                              ; round's clubs, NC_T = the winners in tie order -> CF = 0: list +2CDh and
    call gp_ours                        ; ecx = the next round's clubs, its legs / extra time / penalties words
    jz .no
    push es
    push ds
    pop es
    cld
    mov esi, NC_T
    mov edi, GP_PT
    mov ecx, 64
    rep movsb
    pop es
    call gp_mgr
    mov [GP_MGR], ax
    call gp_hum
    mov eax, gp_perm_c
    call gp_c
    mov [GP_NC], eax
    mov eax, [GP_ALIVE]                 ; (the human-clubs count +4Bh by series, not by game: gp_perm_c)
    cmp eax, -1
    je .na
    mov [NCW + 4Bh], ax
.na:
    mov eax, [GP_NC]
    test eax, eax
    jz .x
    push es
    push ds
    pop es
    cld
    mov ecx, eax
    mov esi, GP_PL
    mov edi, NCW + 2CDh
    rep movsb
    pop es
    movzx edx, word [NCW + 57h]         ; the next round's words from its round byte (as nc_bye decodes them)
    inc edx
    mov eax, [GP_RB]
    movzx ebx, al
    shr ebx, 6
    mov [NCW + 65h + edx * 2], bx
    movzx ebx, al
    shr ebx, 4
    and ebx, 3
    mov [NCW + 71h + edx * 2], bx
    movzx ebx, al
    shr ebx, 2
    and ebx, 3
    mov [NCW + 7Dh + edx * 2], bx
    mov eax, [GP_SKIP]                  ; (a game 3 nobody needs: one round less)
    sub [NCW + 59h], ax
.x:
    popad
    mov ecx, [GP_NC]
    test ecx, ecx
    jz .stc
    clc
    ret
.no:
    popad
    jmp [GP_PNEXT]
.stc:
    stc
    ret
gp_stc:
    stc
    ret

gp_bye:                                 ; lib97 bye_find's hook: al = contest id, cx = clubs -> CF = 0, esi = the
    push eax                            ; running contest's entry (id, 0FFh, clubs, byes, game rounds), else CF = 1
    push ebx
    mov ah, [SEASONPLAYING]
    xor ebx, ebx
.k:
    cmp ebx, 2
    jae .no
    imul esi, ebx, KO_SIZE
    add esi, GP_ST + ST_KO
    cmp word [esi], 4B47h
    jne .n
    cmp [esi + KO_SEAS], ah
    jne .n
    cmp byte [esi + KO_SLOT], 0         ; (built: not a play-off decided without a match)
    je .n
    cmp byte [esi + KO_BYE + 7], 0      ; (a type-2 contest: no byes of ours)
    jne .n
    cmp [esi + KO_CID], al
    jne .n
    test ch, ch
    jnz .n
    cmp [esi + KO_N], cl
    jne .n
    add esi, KO_BYE
    pop ebx
    pop eax
    clc
    ret
.n:
    inc ebx
    jmp .k
.no:
    pop ebx
    pop eax
    stc
    ret

gp_sync:                                ; after a career / .SEA load (the engine's save block): the running contests'
    pushad                              ; pointers D8CBA (slot 4) / D8CB6 (slot 3), which ProcessCareerFile rebuilds
    mov ah, [SEASONPLAYING]             ; from the league records, back from the state
    xor ebx, ebx
.k:
    cmp ebx, 2
    jae .x
    imul esi, ebx, KO_SIZE
    add esi, GP_ST + ST_KO
    cmp word [esi], 4B47h
    jne .n
    cmp [esi + KO_SEAS], ah
    jne .n
    pushad                              ; (4.0.5 NZ: a slot-3 ko waiting for slot 3 is not installed yet)
    push ebx
    call t2_waiting
    add esp, 4
    test eax, eax
    popad
    jnz .n
    movzx edx, byte [esi + KO_SLOT]
    test edx, edx                       ; 4.0.1: slot 0 = no slot (a play-off simulated without the career club,
    jz .n                               ; sa_exact's table titles decided at once): never the league's pointer -
                                        ; a mid-season load left D8CAA[0] on GP_ST, the next season had no league
    lea ecx, [esi + KO_CON]
    mov [D8CAA + edx * 4], ecx
.n:
    inc ebx
    jmp .k
.x:
    popad
    ret

gp_mrec:                                ; replaces ManagementRecordMenu's `call cseg_39392` (REGISTRO GESTIONE: the
    call C39392                         ; game's season record refresh re-reads lines 3 / 4 from the slot buffers - a
    pushad                              ; line of ours lost its name): ours again (gp_rl, the same lines)
    cmp word [GAMETYPE], 4
    jne .x
    call gp_rl
.x: popad
    ret

gp_rl:                                  ; the season record's extra lines (gp_sack, gp_mrec; career only): GP_MGR,
    call gp_mgr                          ; GP_SEAS, the career league's names (GP_NM, GP_CMB), the record (GP_REC),
    mov [GP_MGR], ax                    ; gplay.c gp_rlines_c; ZF = 1 when the league is none of ours
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    mov edx, [D8CAA]
    test edx, edx
    jz .r
    call gp_find
    jz .r
    sub esi, GP_TAB
    mov eax, esi
    xor edx, edx
    mov ecx, 9
    div ecx
    mov ecx, [GP_CMT + eax * 4]         ; (its stage titles won together: GP_CMB)
    mov [GP_CMB], ecx
    mov eax, [GP_NMT + eax * 4]
    mov [GP_NM], eax
    pushad
    call GETSEASON                      ; (GetCurrentSeasonPointer: A0)
    popad
    mov eax, [A0R]
    mov [GP_REC], eax
%if SC_ON
    mov dword [GP_SCT], SC_TAB          ; (4.0.5: a supercup won, also before this load's first advance)
%endif
    mov eax, gp_rlines_c                ; (the Poule, ARG's stage titles, a title play-off - written into GP_REC)
    call gp_c
    or esp, esp                         ; (ZF = 0)
    ret
.r:
%if SC_ON
    pushad                              ; 4.0.5: a league none of ours - only a national supercup won (sc_rlines_c)
    mov dword [GP_SCT], SC_TAB
    pushad
    call GETSEASON
    popad
    mov eax, [A0R]
    mov [GP_REC], eax
    mov eax, sc_rlines_c
    call gp_c
    popad
%endif
    xor eax, eax                        ; (ZF = 1: none of ours; eax was 0 or ZF from jz)
    ret

gp_job:                                 ; replaces the club job offers' `call AddJobOffer` (cseg_5B705, D0 = the club's
    push eax                            ; team word): no offer from a club whose team file is not a real one - an
    mov al, [D0R]                       ; off-file pool's (ripool RS files: 0FDh; their clubs reach the leagues by
    cmp al, 0FDh                        ; promotion, the record stays in the pool: a job there trapped the next season,
    jae .no                             ; SAN LUIGI 2026-27) or a pseudo file 190..199 (the foreign market's pool,
    cmp al, 190                         ; the continental cups' guests)
    jb .ok
    cmp al, 199
    jbe .no
.ok:
    pop eax
    jmp ADDJOB
.no:
    pop eax
    ret

gp_rg3:                                 ; 4.3 REGISTRO (Enzo, MC 28/11 F2): cseg_39392 block 3's `call LOOKUP` (after
    mov eax, [D8CAA + 12]               ; finals97's rec_g3, RG3_NEXT): slot 3 holds one of our kos (gp_sack's test,
    test eax, eax                       ; rebuilt by gp_sync after a load), or none - gp_sack, the only writer of a 0
    jz .frz                             ; there, clears it at the season end when it held one of ours (+22h != 0: the
    cmp eax, GP_ST + ST_KO + KO_CON     ; line had a contest) -> the line's own contest left slot 3 at
    je .frz                             ; gp_install's site A, where its result was computed: +59h kept. No slot-3
    cmp eax, GP_ST + ST_KO + KO_SIZE + KO_CON   ; line has one of our kos as its own contest (InitializeNewSeason
    je .frz                             ; writes +22h right after the game loads slot 3; ours come mid-season)
    jmp RG3_NEXT
.frz:
    pop eax                             ; our return address
    pop dword [A6R]                     ; the caller's push [CUR] (A6), then block 3's own `ret` (RG3_SKIP)
    ret

gp_sack:                                ; replaces SeasonFinished's `call cseg_3C07C` (a club career's season-end
    pushad                              ; screens; cseg_3E55C, the contract check, runs for national selectors only):
    cmp word [GAMETYPE], 4              ; (a group contest won, the Poule: the season record's 4th line = its record
    jne .nr                             ; name, result 1 = WINNERS; no trophy flag)
    call gp_rl
    jz .nr
%if FORCE_ON
    cmp dword [GP_RLPOULE], 0           ; (test builds: the review sees the career club as the slot-3 cup's winner)
    je .nr
    mov ax, [CAREERTEAM]
    mov [DA11B], ax
%endif
.nr:
    mov eax, [D8CAA + 12]               ; (our slot-3 contest, the Poule, is no European cup for the season review:
    test eax, eax                       ; cseg_3D7CB credits the slot-3 cup's winner with D8CBE's trophy) D8CB6 = 0
    jz .e
    lea ebx, [GP_ST + ST_KO + KO_CON]
    cmp eax, ebx
    je .ec
    add ebx, KO_SIZE
    cmp eax, ebx
    jne .e
.ec:
    mov dword [D8CAA + 12], 0
.e:
    cmp word [GAMETYPE], 4              ; the career club relegated into the reserve (directly, or by a played
    jne .game                           ; play-out) is sacked first, as cseg_3E55C sacks (CONTINUA CARRIERA off,
    cmp word [SACKED], 0                ; job offers)
    jne .game
    mov edx, [D8CAA]
    test edx, edx
    jz .game
    mov [GP_LG], edx
    mov dword [GP_CFB], CFB
    mov eax, [SELTEAMS]
    mov [GP_SEL], eax
    mov eax, [GP_RSTP]
    mov [GP_RST], eax
    mov eax, [GP_RITP]
    mov [GP_RIT], eax
    mov al, [SLT + WORLD_BYTE]
    mov [GP_WORLD], al
    mov ax, [CAREERTEAM]
    mov [GP_MGR], ax
    mov dword [GP_SLT], SLT
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    mov eax, gp_sack_c
    call gp_c
    test eax, eax
    jz .game
    mov word [CURMSG], MSG_NORENEW
    call SHOWCHAIR
    mov word [SACKED], 1
.game:
    popad
    jmp C3C07C

gp_week:                                ; GP_WK = the current calendar entry's week
    push eax
    movzx eax, word [CAL_CUR]
    movzx eax, byte [CAL + eax + 1]
    mov [GP_WK], eax
    pop eax
    ret

%if SC_ON
gp_sc:                                  ; 4.0.5 the career club's national supercup (sc_step_c; gp_adv, gp_scgl)
    pushad
    cmp word [GAMETYPE], 4              ; 4.0.5 national supercups (sc_step_c): a career's country with one
    jne .nsc
    mov dword [GP_SCT], SC_TAB
    mov ax, [CAREERTEAM]
    mov [GP_MGR], ax
    mov dword [GP_SCFIRST], 0           ; (the world's first season: the real entrants; no summer one)
    pushad
    call W_REC
    jz .nsf
    mov al, [ebx + 42]
    cmp al, [SEASONPLAYING]
    jne .nsf
    mov dword [GP_SCFIRST], 1
.nsf:
    popad
    mov eax, sc_step_c
    call gp_c
    test eax, eax
    jz .nsc
    mov dword [GP_BUILT], 1             ; (the career club's supercup tie: slot 4)
    call gp_install
.nsc:
    popad
    ret
%endif

gp_scgl:                                ; 4.0.5: the career menu's fixture list (CareerGameListCommon, its menu
%if SC_ON                               ; pointer retargeted here): an early supercup tie built before the list is
    pushad                              ; drawn - a new career's first screen too, not only after the first event
    cmp word [GAMETYPE], 4              ; (idempotent: sc_step_c handles a season once); the game's registers
    jne .x                              ; D0..A6 kept (cseg_8B2D3 in gp_install uses them)
    push es
    push ds
    pop es
    cld
    sub esp, 60
    mov esi, D0R
    mov edi, esp
    mov ecx, 15
    rep movsd
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    call gp_week
    call gp_sc
    mov esi, esp
    mov edi, D0R
    mov ecx, 15
    rep movsd
    add esp, 60
    pop es
.x: popad
%endif
%if FR_ON                               ; 4.3 VROWS (MC 554/558): the virtual rows merged into gameListArray before every
    pushad                              ; draw (gp_vrmerge: strip the last merge's, insert again - idempotent; the same
    push es                             ; list again: nothing). V1b: GetTeamPointer may run in it (an uncached club's
    push ds                             ; record) - the game's D0..A6 kept, as gp_sc above
    pop es
    cld
    mov esi, D0R                        ; (one absolute reference: MC 585, the LE padding)
    push esi
    sub esp, 60
    mov edi, esp
    mov ecx, 15
    rep movsd
    call gp_vrmerge
    mov esi, esp
    mov edi, [esp + 60]
    mov ecx, 15
    rep movsd
    add esp, 64
    pop es
    popad
%endif
    jmp CGLC_

gp_vrvtl:                               ; 4.3 VROWS V1b (MC 581/582): CareerGameListCommon's two `call VerifyTeamLoaded`
%if FR_ON                               ; (top / bottom club of a row): a blob row's uncached club -> A0 = its 22 B record
    pushad                              ; (gp_vrrec; CGLC reads A0 +4 / +5 only), anything else the game's call (int 3
    push es                             ; included)
    push ds
    pop es
    cld
    mov ebx, A0R                        ; (one absolute reference: D0 = A0 - 32, A4 = A0 + 16)
    push dword [ebx - 32]
    push dword [ebx + 16]
    call gp_vrrec
    add esp, 8
    pop es
    test eax, eax
    jz .n
    mov [ebx], eax
    popad
    ret
.n: popad
%endif
    jmp VTL_

gp_fin:                                 ; 4.0.5 (Panchina): replaces PlayMatchMenu's `call CareerPlayMatch` (FINISH SEASON:
    cmp word [DB3E4], 0                 ; the season's days simulated to its end) - the same loop, but after each day's
    jne .adv                            ; advance a scan of the days left: a career day there again (gplay
.l: call C8E841                         ; built the club's play-off at its league's end - the club resting on the
.adv:                                   ; group's last matchday had none left, so the menu offered FINISH SEASON) ->
    call gp_adv                         ; back to the career menu (PARTITA), not to the season end; otherwise as the
    cmp word [SEASONFIN], 0             ; game's (the season over: PlayMatchMenu's jmp SeasonFinished)
    jne .x
    movzx ecx, word [CAL - 4]           ; a day the PARTITA loop will play as the club's, from the current entry on
    sub cx, [CAL_CUR - 2]               ; (count - index): byte 4 = 0 and byte 6 > 0 (signed - cseg_8EC2B also counts
    movzx esi, word [CAL_CUR]           ; a negative byte 6, which PARTITA only simulates: p6)
    add esi, CAL
.s: dec cx
    js .l
    cmp byte [esi + 4], 0
    jne .sn
    cmp byte [esi + 6], 0
    jg .menu
.sn:
    movzx eax, word [esi + 2]
    add esi, eax
    jmp .s
.menu:
    mov word [CAREERFIN], 0
    call CREF0                          ; (the career menu refreshed as ContestMenuOnReturn does: next match, fixture
    call CREF1                          ; list, PLAY MATCH instead of FINISH SEASON)
    call CREF2
    call CREF3
    add esp, 4                          ; (PlayMatchMenu returns to the menu: careerFinished 0 - PARTITA offered)
.x: ret

gp_adv:                                 ; replaces the 4 `call cseg_8EA82` (the calendar advance, after an event is
    pushad                              ; done): a pending 'then_build' (a played or simulated knockout ended) due ->
    mov al, [SEASONPLAYING]             ; gp_build of its next play-off from this week (slot 4 free: its contest over)
    mov [GP_SEAS], al
    call gp_week
    call gp_s3due                       ; (4.0.5 NZ: a slot-3 contest waiting for slot 3)
    call gp_gf                          ; (4.0.5 NZ: the Grand Final after the Championship's group)
    pushad                              ; (rc18: no career-club day left before the hidden Grand Final placeholder -
    push es                             ; its rest day the group's last round: the placeholder is its day again,
    push ds                             ; else FINISH SEASON - gplay.c gf_unhide_c)
    pop es
    cld
    movzx eax, word [CAL_CUR]
    push eax
    push dword CAL
    call gf_unhide_c
    add esp, 8
    pop es
    popad
%if CD_ON
    mov dword [GP_CDT], 0               ; the Coppa Italia Serie D (cd_step_c): a career in its world
    call W_GT             
    jne .ncd
    mov al, [SLT + WORLD_BYTE]
    cmp al, [CD_TAB]
    jne .ncd
    mov dword [GP_CDT], CD_TAB
    mov dword [GP_CDNM], CD_NM
    mov dword [GP_CDD], CD_DT
    mov dword [GP_SLT], SLT             ; (later seasons: the season's Serie D clubs)
    call gp_mgr          
    mov [GP_MGR], ax
    mov dword [GP_CDFIRST], 0           ; (the world's first season: the real results)
    pushad
    call W_REC
    jz .nf
    mov al, [ebx + 42]
    cmp al, [SEASONPLAYING]
    jne .nf
    mov dword [GP_CDFIRST], 1
.nf:
    popad
    mov dword [GP_CDS1], CDS1 + CDS1_LIST
    mov dword [GP_CDFORCE], CDFORCE_
    mov eax, cd_step_c
    call gp_c
    test eax, eax
    jz .ncd
    cmp eax, 2
    je .s1
    mov dword [GP_BUILT], 1             ; (the career club's tie: slot 4)
    call gp_install
    jmp .ncd
.s1:
    pushad                              ; 4.0: the Coppa D from the 1/32 in slot 2 (CDS1, its list just written), as
    push es                             ; conti's ct_build: the slot's buffer cleared (its 443h), cseg_8B2D3, no winner
    push ds
    pop es
    cld
    mov edi, [SLOTS_ + 8]
    mov ecx, 443h
    xor eax, eax
    rep stosb
    pop es
    mov dword [A0R], CDS1
    mov word [D0R], 2
    mov word [D1R], 0
    mov word [D2R], 0
    call C8B2D3
    mov eax, [SLOTS_ + 8]
    mov word [eax + 39h], 0FFFFh
    popad
.ncd:
%endif
%if SC_ON
    call gp_sc
%endif
    mov eax, gp_adv_c
    call gp_c
    test eax, eax
    jz .x
    dec eax
    mov [GP_BPI], eax
    mov eax, [GP_ADVWK]
    mov [GP_BWEEK], eax
    popad
    pushad
    call gp_build
.x:
    popad
    jmp C8EA82

gp_defer:                               ; 4.0's ba_<name> (split's after_stage, inside the league's match-day
    pushad                              ; processing: DIY holds the league, slot 4 can't be built there): play-off
    mov al, [SEASONPLAYING]             ; GP_BPI pending from week GP_BWEEK, built by gp_adv at the calendar advance
    mov [GP_SEAS], al
    mov eax, [GP_BPI]
    mov [GP_BPIC], eax
    mov eax, [GP_BWEEK]
    mov [GP_WK], eax
    mov eax, gp_defer_c
    call gp_c
    popad
    ret

gp_ssim:                                ; replaces `call cseg_915ED` (a division simulated at the season end; after
    call GP_SSIM_NEXT                   ; dplay's dp_ssim): a division simulated early for the career club's
    pushad                              ; play-off gets that simulation's results back (gp_restore)
    mov edx, [A4R]
    call gp_find
    jz .x
    mov al, [D7R]
    mov [GP_DIV], al
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    mov dword [GP_DIYP], DIY
    mov eax, gp_restore
    call gp_c
.x:
    popad
    ret

align 4
GP_REGS: times 15 dd 0
GP_NC: dd 0
GP_BUILT: dd 0
GP_PNEXT: dd 0                          ; (dplay's dp_perm, or gp_stc)
GP_RSTP: dd 0                           ; (pgroups' RS_TAB: link_reserve, or 0)
GP_RITP: dd 0                           ; (ripool's RI_TAB: link_reserve, or 0)
GP_S3OUTP: dd 0                         ; (4.3 row 122: conti's ct_s3out - conti.patch, or 0)
    db 'GPLOGPTR'                       ; (the harness: GP_LOG, GP_ST in obj2, their sizes; D8CB6, the euro cup won
    dd GP_LOG, GP_ST, LOG_SIZE, ST_SIZE ; flags D6C64 / D6C66 / D6C68)
    dd D8CAA + 12, EUW0, EUW1, EUW2, SEASREC   ; (+ the season records, 106 B each)
    dd CD_ST                            ; (the Coppa Italia Serie D's state)
    dd GP_RLN, GP_RLC, GP_REC, GP_CMB, GP_NM, D8CAA   ; (the season record lines: gp_rlines_c's)
    dd GP_SSB                           ; (4.0.1: the stage-table banks, gplay.c GP_SSB[SS_NB])
    dd GP_IN, GP_OUT, GP_GFT            ; (rc18: the season end's tables and results - the harness's view; rc20: the
                                        ; Grand Final's trace)
'''


ASM = '''
gp_find:                                ; edx = a league struct -> esi = its GP_TAB entry in the running world, or ZF = 1
    xor eax, eax                        ; (a season or any other mode: world 0, the original one)
    call W_GT             
    jne .w
    mov al, [SLT + WORLD_BYTE]          ; (a career: its world)
.w:
    mov esi, GP_TAB
.l:
    cmp dword [esi], 0                  ; (the table ends with a null struct: world 0 is a world)
    je .no
    cmp [esi], edx
    jne .n
    cmp [esi + 4], al
    je .yes
.n:
    add esi, 9
    jmp .l
.yes:
    or esi, esi
    ret
.no:
    xor esi, esi
    ret

%if S3SKIP
gp_s3loc:                               ; (4.2 S3, S7: a league struct's spec numbers its play-offs LOCALLY - the skip bits are per spec: GP_S3T row, the
    push eax                            ; GP_TAB row of GP_IN's spec) out: edx = its (maskB, maskC) pair, 0 = no row
    push esi
    mov eax, [GP_IN + O_SPEC]
    mov esi, GP_TAB
    mov edx, GP_S3T
.l: cmp dword [esi], 0
    je .no
    cmp [esi + 5], eax
    je .y
    add esi, 9
    add edx, 8
    jmp .l
.no:
    xor edx, edx
.y: pop esi
    pop eax
    ret

gp_s3pre:                               ; (4.2 S3, MC 15/11: the VINCITORI preview runs gp_season before dplay's dp_end has set DP_BHOLD / DP_CHOLD: the
    push eax                            ; skip mask comes from dplay's saved state itself - a Serie B (kind 1, 2) / Serie C (kind 3) play-off that
    push ecx                            ; dplay runs THIS season is dplay's: the preview lists no gplay line for it. gp_season clears the mask)
    push edx
    xor ecx, ecx
    call gp_s3loc
    test edx, edx
    jz .w
    cmp word [DPSAVE], 5044h
    jne .w
    mov al, [SEASONPLAYING]
    cmp al, [DPSAVE + 6]
    jne .w
    mov al, [DPSAVE + 4]
%if S3MB
    cmp al, 3
    jae .c
    mov ecx, [edx]
    jmp .w
.c:
%endif
%if S3MC
    cmp al, 3
    jne .w
    mov ecx, [edx + 4]
%endif
.w: mov [GP_SKIPPO], ecx
    pop edx
    pop ecx
    pop eax
    ret
%endif

gp_cap:                                 ; replaces `call cseg_9221F` (after dplay's dp_cap) in cseg_91D4D
    call GP_CAP_NEXT
    pushad
    mov edx, [A4R]
    call gp_find
    jz .x
    movzx eax, word [D7R]
    cmp eax, GD_N
    jae .x
    push eax                            ; split's kept stage table (gplay.c gp_keep: GP_IN.st)
    push es                             ; (es first: the C code's arguments right above the return address)
    push ds
    pop es
    cld
    push dword SP_MAGIC
    push eax
    push dword [SELTEAMS]
    push dword 1                        ; (4.0.1: the block in use, GP_SHB[1])
    push dword SP_ST
    push dword DIY
    call gp_keep
    add esp, 24
    pop es
    pop eax
    mov ebp, DIY
    call gp_rows
.x:
    popad
    ret

gp_rows:                                ; eax = a division, ebp = a league buffer (DIY layout): its final table into
    cmp eax, GD_N                       ; GP_IN (places in order: team, global number from the team record +2,
    jae .x                              ; wins, goals, points)
    movzx ecx, word [ebp + 31h]
    cmp ecx, GT_N
    jbe .n
    mov ecx, GT_N
.n:
    mov [GP_IN + O_N + eax], cl
    imul edi, eax, GT_N * RSZ
    add edi, GP_IN + O_T
    xor ebx, ebx
.r:
    cmp ebx, ecx
    jae .x
    movzx esi, word [ebp + 6Dh + ebx * 2]   ; the place's row offset (row * 12h)
    mov eax, esi
    xor edx, edx
    push ecx
    mov ecx, 12h
    div ecx
    pop ecx
    mov ax, [ebp + 12Dh + eax * 2]
    mov [edi], ax
    mov edx, [ebp + esi + 2B3h]         ; its team record: the global number
    add edx, [SELTEAMS]
    mov ax, [edx + 2]
    mov [edi + 2], ax
    mov ax, [ebp + esi + 2B9h]
    mov [edi + 4], ax
    mov ax, [ebp + esi + 2BFh]
    mov [edi + 6], ax
    mov ax, [ebp + esi + 2C1h]
    mov [edi + 8], ax
    mov ax, [ebp + esi + 2C3h]
    mov [edi + 10], ax
    add edi, RSZ
    inc ebx
    jmp .r
.x:
    ret

gp_end:                                 ; replaces `call cseg_9228D` (after dplay's dp_end) in cseg_91D4D
    call GP_END_NEXT
    pushad
    mov edx, [A4R]
    call gp_find
    jz .x
    mov edx, [A4R]
    movzx eax, word [D7R]
    inc eax
    cmp al, [edx + 9]                   ; (the league's last division)
    jne .x
    mov [GP_IN], al                     ; nd
    mov eax, [esi + 5]
    mov [GP_IN + O_SPEC], eax
    movzx ecx, byte [GP_IN]
    dec ecx
.c:
    cmp byte [GP_IN + O_N + ecx], 0     ; every division captured
    je .clr
    dec ecx
    jns .c
    call gp_mgr                          ; (GPLAY_FORCE test builds)
    mov [GP_IN + O_MGR], ax
    mov al, [SEASONPLAYING]
    mov [GP_SEAS], al
    mov eax, gp_played_c                ; the career club's played play-off: its results
    call gp_c
%if S3SKIP
    xor eax, eax                        ; (4.2 S3: the play-offs dplay finished this season end - a Serie B phase of an old save,
    call gp_s3loc                       ; (S7: the bits are this struct's spec's local indexes: GP_S3T)
    test edx, edx
    jz .nsx
%if S3MB                                ; the career club's Serie C play-off: gp_season skips them once - transient, gp_season
    cmp byte [DP_BHOLD], 0              ; clears it)
    je .nsk
    or eax, [edx]
.nsk:
%endif
%if S3MC
    cmp byte [DP_CHOLD], 0
    je .nsc
    or eax, [edx + 4]
.nsc:
%endif
.nsx:
    mov [GP_SKIPPO], eax
%if S3MC
    mov ax, [DPIN_CUPW]                 ; (the Coppa Italia Serie C's winner and finalist for c_po's cup place, the dplay-captured ones)
    mov [GP_CUPW], ax
    mov ax, [DPIN_CUPF]
    mov [GP_CUPF], ax
%endif
%endif
    mov eax, gp_season
    call gp_c
    mov eax, gp_champ                   ; a title play-off's winner = the champion in the qualifiers' top-9 list
    call gp_c
    movzx ecx, byte [GP_OUT]
    xor ebx, ebx
.m:
    cmp ebx, ecx
    jae .sec
    imul esi, ebx, MSZ
    add esi, GP_OUT + O_MV
    movzx eax, word [esi]
    mov dl, [esi + 4]
    add [SLTCOPY + eax], dl
    mov ax, [esi + 2]
    push edx                            ; (S6a: the manager's club, gp_mgr)
    push eax
    call gp_mgr
    mov dx, ax
    pop eax
    cmp ax, dx
    pop edx
    jne .nm
    test dl, dl
    js .up
    mov word [ANIM_REL], 1
    jmp .nm
.up:
    mov word [ANIM_PRO], 1
.nm:
    inc ebx
    jmp .m
.sec:
    mov eax, sec_post                   ; the second teams (gplay.c): holds, next clubs, B teams down
    call gp_c
.bal:                                   ; (cseg_9487A checks the table's 8-bit sum at every country's season end:
    xor eax, eax                        ; a move of several divisions breaks the game's +1 / -1 pairs, so the
    mov esi, SLTCOPY                    ; balance byte BAL takes the difference, as pgroups' pg_fix does)
    mov ecx, NSUM
.s:
    add al, [esi]
    inc esi
    loop .s
    sub [SLTCOPY + BAL], al
    mov eax, gp_end_c                   ; (the log; the state void)
    call gp_c
.clr:
    xor eax, eax
    mov ecx, GD_N
.z:
    mov [GP_IN + O_N + ecx - 1], al
    loop .z
.x:
    popad
    ret

t2_gend0:                               ; replace the two `call cseg_8A2CE` (a type-2 contest's group stage end,
    call t2_body                        ; before the qualifiers), then each site's own target (the game's, or a hook
    jmp T2_NEXT0                        ; chained before)
t2_gend1:
    call t2_body
    jmp T2_NEXT1
t2_body:                                ; gplay.c t2_pre: in our contests the B teams that may never qualify go to
    pushad                              ; the end of their group's sorted list
    call gp_mgr                          ; (GPLAY_GOUT test builds: the career club)
    mov [GP_MGR], ax
    push es
    push ds
    pop es
    cld
    push dword [SELTEAMS]
    push dword [A5R]
    push dword [A2R]
    call t2_pre
    add esp, 12
    pop es
    popad
    ret
''' + PLAY_ASM


BUILD_AFTER = {}         # compile_spec's output -> [(play-off index, split stage 'then' name)]: built by gp_build there
THEN = {}                # compile_spec's output -> per play-off its 'then_build' target's index + 1, or 0
T2_SPECS = set()         # compile_spec's outputs with a group contest (the Poule Scudetto): GP_GS saved ('GS')
GS_SIZE = 7 + 1 + 7 * 20 * 10   # (sizeof struct gp_gs)
CD_SIZE = 8 + 2 * 168 + 4 + 256 + 8 + 2 * 2 * (41 + 64)   # (sizeof struct cd_state: the engine block's item 'CD')
CD_RNAME = '''
    cmp byte [GP_ST + ST_KO + 6], 9     ; (gp_ko.kind: K_CUPD) a Coppa Italia Serie D tie: rnames.CD_NAMES by CD_ST's
    jne .ncd                            ; round
    movzx ebx, byte [CD_ST + 3]
    cmp ebx, 8
    jae .nb
    mov al, [CD_RN + ebx]
    pop ebx
    stc
    ret
.ncd:'''
FR_RNAME = '''
    cmp byte [GP_ST + ST_KO + 6], 13    ; (gp_ko.kind: K_FR) 4.2 a preseason friendly (Davide 17/11): no round name -
    jne .nfr                            ; rnames' empty FR_I entry ('AMICHEVOLE', not 'AMICHEVOLE FINALE')
    mov al, FR_I
    pop ebx
    stc
    ret
.nfr:'''
GP_RFR = '''
gp_rfr:                                 ; 4.2 FRND (rnames RN_FRP, rn_round's head in every world, a contest id FEh):
    cmp word [GP_ST + ST_KO], 4B47h     ; ko[0] a preseason friendly of this season -> CF = 1, al = FR_I (the empty
    jne .no                             ; round name), else CF = 0; every register but al and the flags kept
    push ebx
    mov bl, [SEASONPLAYING]
    cmp [GP_ST + ST_KO + KO_SEAS], bl
    jne .nb
FR_PART
.nb:
    pop ebx
.no:
    clc
    ret
'''
CDS1_ID = 0xEF                          # 4.0: the Coppa D's slot-2 knockout (conti.IDS' last, unused there)


def cds1_src(p, cd, rl, rs):
    """The Coppa D from the 1/32 as a game knockout for slot 2 (64 clubs; header weeks = the round records', round
    bytes by legs; names rl / rs; its list written by cd_step_c at the 1/32): nasm source, labels CDS1 / CDS1_LIST."""
    import sacups
    import conti
    world, lfile, tab, nr, nt, cnames, cdt = cd
    assert CDS1_ID == conti.IDS[-1] and len(conti.STRUCTS) + 1 < len(conti.IDS)
    recs = [tab[8 * r:8 * r + 8] for r in range(nr)]
    r32 = next(r for r in range(nr) if recs[r][4] == 32)
    legs = tuple(0x94 if recs[r][2] == 2 else 0x14 for r in range(r32, nr))
    d2 = p.le.obj_bytes(2)
    h = sacups.knockout16(d2[sacups.unique(d2, sacups.CWC_HDR):][:28], CDS1_ID, 64, legs)
    h[3], h[4] = recs[r32][0], recs[nr - 1][1]
    CDS1_ROUNDS[:] = list(range(r32, nr))
    import dplay
    d1 = p.le.obj_bytes(1)
    t, calls, i = dplay._play_sites(p, sacups.regs(d1))['tail'], [], 0
    i = t
    while len(calls) < 5 and i < t + 0x200:             # cseg_8ECAE's tail: cseg_32E15, then the contest's start
        if d1[i] == 0xE8:
            calls.append(i + 5 + struct.unpack_from('<i', d1, i + 1)[0])
            i += 5
        else:
            i += 1
    assert len(calls) == 5, calls
    CDS1_CALLS[:] = calls[1:]
    return ('align 4\nCDS1_START: dd ' + ', '.join(f'C_S1_{k}' for k in range(4)) + ', 0\n'
            + 'align 4\nCDS1: db ' + ', '.join(map(str, h)) + f'\n    dd {rl}, {rs}\n'
            + f'CDS1_LIST equ {len(h) + 8}\n    times 64 dw 0FFFFh\nCDS1_ID equ {CDS1_ID}\n')


CDS1_ROUNDS = []                        # (rnames: the Coppa D rounds the slot-2 contest plays)
CAL1_SITE = []                          # (cseg_3563E's `mov eax, A6`: gp_cal1)
CDS1_CALLS = []                         # (cseg_8ECAE tail's start calls: cseg_8B71C, cseg_27436, cseg_8B8B8, cseg_8B7EA)
CUP12 = '''
gp_cdmem:                               ; ZF = 0 when the career club is a Coppa Italia Serie D entrant (cd_member_c),
    pushad                              ; every register kept
    xor ebx, ebx
    cmp word [GAMETYPE], 4
    jne .r
    mov al, [SLT + WORLD_BYTE]
    cmp al, [CD_TAB]
    jne .r
    mov dword [GP_CDT], CD_TAB
    mov dword [GP_CDD], CD_DT
    mov dword [GP_SLT], SLT
    push es
    push ds
    pop es
    cld
    movzx eax, word [CAREERTEAM]
    push eax
    call CD_MEMBER
    add esp, 4
    pop es
    mov ebx, eax
.r: test ebx, ebx
    popad
    ret

gp_notin:                               ; al = a slot (1 / 2): ZF = 0 when the career club is not one of its cup's
    pushad                              ; clubs (rule 11; the cup's definition, D8CAA's slot pointer) -
    xor ebx, ebx                        ; careers of this world only; a Coppa D club: slot 1 hidden, slot 2 its Coppa D
    cmp word [GAMETYPE], 4              ; (as before)
    jne .r
    mov cl, [SLT + WORLD_BYTE]
    cmp cl, [CD_TAB]
    jne .r
    push eax
    call gp_cdmem
    pop eax
    jz .nc
    cmp al, 1
    sete bl
    jmp .r
.nc:
    movzx eax, al
    mov esi, [SLOTS_ + eax * 4]         ; (a group contest - a state championship, our group contests: its own clubs)
    test esi, esi
    jz .r
    cmp byte [esi], 1
    jne .r
    mov esi, [D8CAA + eax * 4]          ; a cup: its definition's clubs (header, byte 10 = clubs, the team words from
    test esi, esi                       ; byte 7 + [7]; the slot's entries are filled only by its draw)
    jz .r
    movzx ecx, byte [esi + 10]
    movzx eax, byte [esi + 7]
    lea esi, [esi + eax + 7]
    mov dx, [CAREERTEAM]
    mov bl, 1
.l: jecxz .r
    cmp [esi], dx
    je .in
    add esi, 2
    dec ecx
    jmp .l
.in:
    xor ebx, ebx
.r: test ebx, ebx
    popad
    ret

gp_cal1:                                ; 4.0 A: cseg_3563E's `mov eax, A6` (the career calendar's list of entries):
    mov eax, [A6R]                      ; slot 1 / 2's entries of a cup the career club is not in (gp_notin: rule 11,
    mov cl, [eax]                       ; the game plays the cup through them) are left out of the list (replay days:
    cmp cl, 1                           ; lib97 cal_noreplay removes them at the install)
    je .s
    cmp cl, 2
    jne .r
.s: push eax
    mov al, cl
    call gp_notin
    pop eax
    jz .r
    inc word [D6R]                      ; (cseg_3570C's next entry, without using a list line)
    mov word [D7R], 0
    movzx ecx, word [eax + 2]
    add eax, ecx
    mov [A6R], eax
    mov [A4R], eax
    add esp, 4
    jmp CAL1_LOOP
.r: ret

gp_vc1:                                 ; 4.0 (rule 11): VISUAL. COMPETIZ.'s `mov eax, [D8CAA + 4]` (slot 1 shown when
    mov eax, [D8CAA + 4]                ; not 0): the career club does not see a cup it is not in (gp_notin; the cup is
    test eax, eax                       ; still played for its winner: Mestre promoted to Serie C, the COPPA ITALIA's
    jz .r                               ; 16 Serie A / B clubs)
    push eax
    mov al, 1
    call gp_notin
    pop eax
    jz .r
    xor eax, eax
.r: ret

gp_vc2:                                 ; 4.0.1: the same for slot 2 (`mov eax, [D8CAA + 8]`: the league cup, e.g. the
    mov eax, [D8CAA + 8]                ; COPPA ITALIA SERIE C's 17 clubs)
    test eax, eax
    jz .r
    push eax
    mov al, 2
    call gp_notin
    pop eax
    jz .r
    xor eax, eax
.r: ret

gp_cup12:                               ; 4.0: InitNewSeason's `call cseg_8B2D3` of slots 1 / 2 (the country's cup and
    pushad                              ; league cup): a Coppa Italia Serie D club gets neither (cd_member_c), the slot
    call W_GT                           ; cleared (Davide's Schio: COPPA ITALIA / C. IT SERIE C rows never played)
    jne .game
    cmp word [D0R], 2                   ; (4.0 A: slot 1 stays the COPPA ITALIA - the game plays it through the
    jne .game                           ; calendar and the season end needs its winner; slot 2 becomes the Coppa D's)
    call gp_cdmem
    jz .game
    movzx eax, word [D0R]
    mov dword [D8CAA + eax * 4], 0
    mov edi, [SLOTS_ + eax * 4]         ; (the slot's 443h buffer: no contest - cleared whole, as conti's ct_build: a
    push es                             ; stale buffer kept last season's winner, a club of another Serie D group
    push ds                             ; not loaded after a job change -> the season end's VerifyTeamLoaded int 3,
    pop es                              ; rc4 AVOLA; no winner; its long-name pointer = the Coppa D's: the season
    cld                                 ; record's league-cup line reads COPPA ITALIA SERIE D, TEST 8's CJARLINS)
    mov ecx, 443h
    xor eax, eax
    rep stosb
    pop es
    sub edi, 443h
    mov word [edi + 39h], 0FFFFh
    mov ecx, [CD_NM]
    add ecx, STR_BASE_
    mov [edi + 27h], ecx
    popad
    ret
.game:
    popad
    jmp C8B2D3
'''
CF_ASM = '''
cf_a6:                                  ; 4.0.1 (cupsf.py): a cup's fixed list (`mov [A6], eax`, A0 = its header): a
    mov [A6R], eax                      ; World 2026-27 career's later season takes gplay.c cf_list_c's (the clubs'
    pushad                              ; current divisions, the real format); the game's copy reads it through A6
    cmp word [GAMETYPE], 4
    jne .x
    mov al, [SLT + WORLD_BYTE]
    cmp al, [CF_DATA]
    jne .x
    mov dword [GP_SLT], SLT
    mov dword [CF_TABP], CF_DATA
    mov esi, [A0R]
    movzx eax, byte [esi]
    push es
    push ds
    pop es
    cld
    movzx ecx, word [CAREERTEAM]
    push ecx
    movzx ecx, byte [SEASONPLAYING]
    push ecx
    push eax
    call CF_LIST
    add esp, 12
    pop es
    test eax, eax
    jz .x
    mov [A6R], eax
.x: popad
    ret

cf_mem:                                 ; gp_notin (rule 11): esi = a cup's definition -> eax = cf_member_c (2: not a
    pushad                              ; followed cup / not this world: the definition's list decides), others kept
    mov dword [CF_RES], 2
    cmp word [GAMETYPE], 4
    jne .x
    mov al, [SLT + WORLD_BYTE]
    cmp al, [CF_DATA]
    jne .x
    mov dword [GP_SLT], SLT
    mov dword [CF_TABP], CF_DATA
    movzx eax, byte [esi]
    push es
    push ds
    pop es
    cld
    movzx ecx, word [CAREERTEAM]
    push ecx
    movzx ecx, byte [SEASONPLAYING]
    push ecx
    push eax
    call CF_MEMBER
    add esp, 12
    pop es
    mov [CF_RES], eax
.x: popad
    mov eax, [CF_RES]
    ret
CF_RES: dd 0
    db 'CFSTPTR', 0                     ; (the harness: cupsf's CF_ST in obj2, gp_cf)
    dd CF_ST_
    db 'CBSTPTR', 0                     ; (4.2 rc4 cf_italy: the second file's places CB_ST, gp_cf)
    dd CB_ST_

cf_cap:                                 ; gp_cap (the season end, every league division, D7R = the division, DIY = its
    pushad                              ; final table): gplay.c cf_cap_c keeps the places of this world's clubs
    mov al, [SLT + WORLD_BYTE]
    cmp al, [CF_DATA]
    jne .x
    push es
    push ds
    pop es
    cld
    movzx ecx, byte [SEASONPLAYING]
    push ecx
    push dword DIY
    movzx eax, word [D7R]
    push eax
    call CF_CAP
    add esp, 12
    pop es
.x: popad
    ret
'''
GP_RNAME = '''
gp_rname:                               ; rnames' rn_round (an FE contest, RN_CDP): ko[0] of this season in slot 4 ->
    cmp word [GP_ST + ST_KO], 4B47h     ; CF = 1, al = its round's name, else CF = 0 (the game's); every register but
    jne .no                             ; al and the flags kept
    push ebx
    mov bl, [SEASONPLAYING]
    cmp [GP_ST + ST_KO + KO_SEAS], bl
    jne .nb
    cmp byte [GP_ST + ST_KO + KO_SLOT], 0
    je .nb
FR_PART
CD_PART
    cmp byte [GP_ST + ST_KO + KO_SLOT], 3   ; 4.0.5 a group contest of ours (the game's type 2 in slot 3: the Poule
    jne .k4                             ; Scudetto): its stages are the game's D0 (0 the groups, then the knockout
    movzx ebx, word [D0R]               ; rounds - both legs of a round one stage), not ko[0]'s game rounds
    jmp .rn
.k4:
    mov ebx, [GP_CALDP]                 ; 4.0: a calendar being built (rnames RN_CALD = its entry's round + 1): that
    test ebx, ebx                       ; round, from the contest's first (the current one while it is built)
    jz .cur
    mov ebx, [ebx]
    test ebx, ebx
    jz .cur
    dec ebx
    push eax
    movzx eax, byte [GP_ST + ST_KO + KO_GCUR]
    add ebx, eax
    pop eax
    jmp .rn
.cur:
    movzx ebx, byte [GP_ST + ST_KO + KO_GCUR]   ; the pack's 'round_names' by game round (GP_ST.rn, gplay.c)
.rn:
    cmp ebx, 12
    jae .nb
    mov bl, [GP_ST + ST_RN + ebx]
    test bl, bl
    jz .nb
    mov al, bl
    pop ebx
    stc
    ret
.nb:
    pop ebx
.no:
    clc
    ret
GP_CALDP: dd 0                          ; (rnames.RN_CALD's address, or 0)
'''
def _default_rnames(po):
    """A knockout play-off without 'round_names' (Serie D's single-match semi-finals and final): its rounds named from
    the end - F, SF, QF, R16 - when it ends in one tie and has no group / best-of-three round; else none (the game's).
    4.0.5 (Francesco: the Poule Scudetto's final shown as SEMIFINALE): groups then knockout rounds (the game's type-2
    contest, named by its stage - gp_rname's D0): [the game's group name] + the knockout rounds from the end."""
    rs = po.get('rounds') or []
    g = [i for i, r in enumerate(rs) if 'group' in r]
    if g and g == list(range(len(g))) and len(g) < len(rs):
        ko = rs[len(g):]
        if len(ko) <= 4 and all('group' not in r and r.get('legs', 1) in (1, 2) and (r.get('ties') or r.get('clubs'))
                                for r in ko) and len(ko[-1].get('ties') or []) == 1:
            return [None] + ['R16', 'QF', 'SF', 'F'][4 - len(ko):]
        return []
    if not rs or len(rs) > 4 or len(rs[-1].get('ties') or []) != 1 or \
            any('group' in r or r.get('legs', 1) not in (1, 2) or not r.get('ties') for r in rs):
        return []
    return ['R16', 'QF', 'SF', 'F'][4 - len(rs):]


RNAMES = {}              # compile_spec's output -> per play-off KG bytes: its game rounds' rnames indices (0: the game's)
RN_KG = 12               # (gplay.c KG)
SPEC_STAGES = {}         # compile_spec's output -> its stage titles (kind stage_title): [(stage, names, key, division)]
REC_PX = 144             # the season record's competition column (ManagementRecordMenu: x 0, width 144, small font)
AND = {'it': 'E', 'en': 'AND', 'fr': 'ET', 'de': 'UND'}


def combined(parts, lang):
    """Several stage titles won in one season -> one record line (Davide 2026-10-20: 'TORNEO APERTURA E CLAUSURA'
    style, fitted to REC_PX): parts = [(long, short)] in stage order. The long names with their shared first words
    once, else the short names, 'A, B E C', else 'A/B/C', the same with their first words only, else each short name
    cut (a '.' after it) until it fits."""
    import complist
    conj = AND.get(lang, 'AND')
    join = lambda xs: xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + f' {conj} ' + xs[-1]
    cands = []
    words = [p[0].split() for p in parts]
    k = 0
    while all(len(w) > k + 1 and w[k] == words[0][k] for w in words):
        k += 1
    if k:
        cands.append(' '.join(words[0][:k]) + ' ' + join([' '.join(w[k:]) for w in words]))
    shorts = [p[1] for p in parts]
    first = [x.split()[0] for x in shorts]             # (their first words: 'TROFEO CAMP.' -> 'TROFEO')
    cands += [join(shorts), '/'.join(shorts), join(first), '/'.join(first)]
    for c in cands:
        if complist.px(c) <= REC_PX:
            return c
    n = max(len(x) for x in shorts)
    while n > 3:
        n -= 1
        c = '/'.join(x if len(x) <= n else x[:n].rstrip() + '.' for x in shorts)
        if complist.px(c) <= REC_PX:
            return c
    raise ValueError(f'combined stage titles {shorts}: no name fits {REC_PX} px')


SPEC_NAMES = {}          # compile_spec's output -> the play-offs' names ({lang: [long, short]}), for the contests


def _name(names, lang, key):
    v = names.get(lang) or names.get('*') or names.get('en') or next(iter(names.values()), None) or [key.upper()] * 2
    return [x.encode('latin-1') for x in (v if isinstance(v, list) else [v, v])]


def s3_local():
    """4.2 S3 / S7: {(world, league file): (b mask, c mask)} - the bits of 'b_po' + 'b_pout' / 'c_po' as each league struct's
    spec numbers its play-offs (S7 shapes: one spec per struct, local indexes; mkseason.gplay's by[f] order)."""
    import mkseason
    out = {}
    for pk in mkseason.packs():
        lg = pk.league or {}
        if not lg.get('ko_playoffs') or pk.world is None:
            continue
        by = {}
        for po in pk.po_resolved():
            f, lp, ext = pk.po_local(po)
            by.setdefault(f, []).append(po.get('key'))
        for f, keys in by.items():
            mb = sum(1 << keys.index(k) for k in ('b_po', 'b_pout') if k in keys)
            mc = 1 << keys.index('c_po') if 'c_po' in keys else 0
            if mb or mc:                        # (a struct with no Serie B / C play-off - England's, in a world whose other countries
                out[(pk.world, f)] = (mb, mc)     # are not S7-shaped - needs no skip bits: its row stays (0, 0) = skip nothing, as before S3)
    return out


def s3_npo():
    """{(world, league file): number of play-offs in that struct's spec} for every pack with ko_playoffs (same walk as s3_local)"""
    import mkseason
    out = {}
    for pk in mkseason.packs():
        if not (pk.league or {}).get('ko_playoffs') or pk.world is None:
            continue
        by = {}
        for po in pk.po_resolved():
            by.setdefault(pk.po_local(po)[0], []).append(po.get('key'))
        for f, keys in by.items():
            out[(pk.world, f)] = len(keys)
    return out


def table_lines(tables):
    """GP_TAB: per country dd its league struct, db world, dd its spec; a 0 world ends it. Specs after it."""
    import mkseason
    lines, syms = ['GP_TAB:'], {}
    import engine
    for i, (world, lfile, spec) in enumerate(tables):
        lines.append(f'    dd GPL{i}\n    db {world}\n    dd GPS{i}')
        at = engine.LEAGUE_AT[lfile[1]] if isinstance(lfile, tuple) else mkseason.league_at(world, lfile, 'gplay')
        syms[f'GPL{i}'] = at if isinstance(at, tuple) else (1, at)   # (world 0's structs: (obj, offset), often obj2)
    lines.append('    dd 0\n    db 0\n    dd 0')
    lines.append('GP_EPT:')                    # (uefaq UQ_EPP: per country file its specs, for the European ones)
    for i, (world, lfile, spec) in enumerate(tables):
        if not isinstance(lfile, tuple):        # (world 0's: no league-phase world, no UEFA qualifiers)
            lines.append(f'    db {lfile}\n    dd GPS{i}')
    lines.append('    db 0FFh')
    lines.append('GP_S3T:')                   # (4.2 S3 / S7: per GP_TAB row the Serie B / Serie C play-offs' LOCAL skip bits in its spec)
    loc = s3_local()
    rows = [loc.get((world, lfile), (0, 0)) for world, lfile, spec in tables]
    for k, v in loc.items():                    # (MC 15/11: a zero pair = skip nothing = the double promotion with no trace)
        assert k in {(w, f) for w, f, _ in tables}, ('S3 skip bits: no GP_TAB row for', k)
    if loc:                                     # (a struct with no Serie B / C play-off keeps its row at (0, 0): the old global masks must
        import dplay as _d                      # not have skipped anything there either - every global bit lies beyond its play-offs, so
        npo = s3_npo()                          # England's play-offs in a world with Italian ones behave exactly as before S7)
        gm = _d.s3_b_mask() | _d.s3_c_mask()
        for (w, f), m in zip(((w, f) for w, f, _ in tables), rows):
            if m == (0, 0) and (w, f) in npo:
                assert gm >> npo[(w, f)] << npo[(w, f)] == gm, ('S3: the global masks reach the play-offs of struct', w, f, npo[(w, f)], hex(gm))
        assert (_d.s3_b_mask() != 0) == any(m[0] for m in rows) and (_d.s3_c_mask() != 0) == any(m[1] for m in rows), rows
    for m in rows:
        lines.append('    dd %d, %d' % m)
    for i, (_, _, spec) in enumerate(tables):
        lines.append(f'GPS{i}: db ' + ', '.join(str(b) for b in spec))
    return '\n'.join(lines), syms


LABELS = {}


def _top9(p):
    """cseg_927A2 (the season end's top 9 of a country's top division): `mov [A1], offset records; mov [A3], offset
    team words; mov [A2], offset DIY` -> ((obj, records), (obj, team words))."""
    import sacups
    d1 = p.le.obj_bytes(1)
    r = sacups.regs(d1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    m = [x.start() for x in re.finditer(rb'\xc7\x05' + pk(r['A0'] + 4) + rb'.{4}\xc7\x05' + pk(r['A0'] + 12) + rb'.{4}'
                                        rb'\xc7\x05' + pk(r['A0'] + 8), d1, re.S)]
    assert len(m) == 2, m                       # (the first: cseg_927A2; the second: another list of the season end)
    return p.target(1, m[0] + 6), p.target(1, m[0] + 16)
GP_PAGES0 = 20 + (1 if os.environ.get("GPLAY_FORCE") else 0)
GP_PAGES = GP_PAGES0        # (4.2 S1.3: patch.py +1 with tie-breaker lists - the Serie A play-off matches' specs; until MC's
                            # gplay -> obj4 move at the 4.2 rebase)
# GP_PAGES0   # (4.0.5: 20 with the NZ Grand Final (gf_*: longtable room ran out with the release world); 19 with the earlier stages' tables (ap_*); 18, the supercups (sc_step_c) took the room longtable needs; 4.0.1 rc: GPLAY_FORCE test builds' extra code overflowed 16 pages by 44 B; 4.0.2: option C's gp_keep blocks - 17, obj1 only)
#P_PAGES = 16            # obj1 pages for the C code + glue + specs (World 2026-27's 20 countries; gplay-play; 4.0 ARG: 7; the record lines: 12; longtable's code: 13; 4.0.1 MEX stage titles per division: 14; cupsf: 16, with package 6's title_seed / draw_pot)
GP_ST_SIZE = 2048       # (sizeof struct gp_state: the engine block's item 'GP', patch.py)
F1_SIZE = 8 + 30 * 8     # 4.0.5 (sizeof struct f1_state: the engine block's item 'F1', the FASE 1 page)
WN_SIZE = 4 + 4 * 40    # (sizeof struct wn_state: the engine block's item 'WN', the WINNERS page's last season)
CN_SIZE = 4 + 32         # (sizeof struct cn_state: item 'CN', 4.0.5 the career club's last-season division name)
BQ_SIZE = 24             # (gplay.c SEC_BQ: item 'BQ', 4.0.6 may each B team go up next season - zone colours)
CF_SIZE = 4 + 256       # (sizeof struct cf_state: the engine block's item 'CF', cupsf's last-season places)
CB_SIZE = 2 + 256       # (sizeof struct cb_state: item 'CB', 4.2 rc4 cf_italy: a second league file's places)
SS_LEGACY = ('arg', 'usa')      # 4.0's stage-table leagues: bank 0 (engine item 'SS', its 4.0 layout kept)
SS_ITEM = 6 + 4 * 32 * 12      # (sizeof struct gp_ss: one bank; 'SS2' = bank 1, the career league's, one bank)
SS_BANKS = [1, None]            # patch.py: [bank count, GP_SSF bytes or None] (ss_banks)


def ss_banks(sp_tabs):
    """4.0.1: one GP_SS bank per league with stage tables ('table' stages): ARG / MLS share bank 0 (4.0's), each other
    league its own. -> (count, 256 bytes: team file -> bank)."""
    import mkseason
    files, divs = [], {}
    for world, file, div, n, spec in sp_tabs:
        tabs = {st['table'] for st in spec.get('stages') or [] if st.get('table') is not None}
        if tabs:
            divs.setdefault(file, {})[div] = tabs
            if file not in files:
                files.append(file)
    code = {}
    for pk in mkseason.packs():
        if pk.world is not None and pk.league:
            code[pk.files[pk.league['clubs']][0]] = pk.meta['id'].rsplit('-', 1)[-1]
    for f, ds in divs.items():                  # (a bank per league, the career's saved: a second staged division of
        used = [t for tabs in ds.values() for t in tabs]   # one country shares it mid-season - 4.0.1 MEX: on tables
        assert code.get(f) in SS_LEGACY or len(used) == len(set(used)), (code.get(f), ds)   # of its own, as ARG's)
    tab, nb = bytearray(256), 1
    for f in files:
        if code.get(f) not in SS_LEGACY:
            tab[f] = nb
            nb += 1
    return nb, (bytes(tab) if nb > 1 else None)


GS_ON = [False]          # (patch.py: the engine block saves GP_GS - rc19's preview may keep 9 early tables)
GP_BSS = 0x6000          # (set by patch() from the measured .bss, MC 12/11) the C .bss pages (obj2 after careerworld's BSS): GP_IN at GT 32 / GD 16, GP_SS, PR, RS, GP_ST, RI, PS


def _cardiv(p):
    """dseg_D6CDC: the career club's division (CareerGameListCommon's league row: [names + D6CDC * 8 + 4])."""
    d1 = p.le.obj_bytes(1)
    m = [x.start() for x in re.finditer(rb'\x66\xa1....\x66\xa3....\x66\xc1\x25....\x03\x8b\x35....\x0f\xb7\x1d....'
                                     rb'\x8b\x44\x1e\x04', d1, re.S)]
    assert len(m) == 1, ('the league row: mov ax, [D6CDC] ... mov eax, [esi+ebx+4]', [hex(x) for x in m])
    return p.target(1, m[0] + 2)[1]


def _t2_sites(p, r):
    """cseg_8A2CE (a type-2 contest's group end: mov esi, [A2]; mov al, [esi+2Dh]; mov [D0], al; mov al, [worldCup])
    and its two calls (cseg_8A147, cseg_95A51): (the call sites, cseg_8A2CE)."""
    d1 = p.le.obj_bytes(1)
    pat = rb'\x8b\x35' + re.escape(struct.pack('<I', r['A0'] + 8)) + rb'\x8a\x46\x2d\xa2' + re.escape(struct.pack('<I', r['D7'] - 28)) + rb'\xa0'
    starts = [x.start() for x in re.finditer(pat, d1)]
    callers = {s: [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == s]
               for s in starts}                     # (the pattern opens 4 routines: the one called twice, right
    a5 = struct.pack('<I', r['A0'] + 20)            # after `push A5`)
    m = [s for s, cs in callers.items() if len(cs) == 2 and any(d1[c - 6:c] == b'\xff\x35' + a5 for c in cs)]
    assert len(m) == 1, {hex(s): [hex(c) for c in cs] for s, cs in callers.items()}
    calls = callers[m[0]]
    assert all(p.get(1, c, 1) == b'\xe8' for c in calls), [hex(c) for c in calls]
    return calls, m[0]                              # (a site may be hooked already: t2_gend chains its target)


def _sack_sites(p):
    """SeasonFinished: its call of cseg_3E55C (the contract check, national selectors only; its tail: currentMessage =
    WE_DIDNT_RENEW_YOUR_CONTRACT, call ShowChairmanMessage, youreSacked = 1, ret) and, after it, a club career's
    `push A5; call cseg_3C07C` (the season-end screens): gp_sack's site."""
    import sacups
    d1 = p.le.obj_bytes(1)
    head = [m.start() for m in re.finditer(rb'\x66\xa1.{4}\x66\x0b\xc0\x0f\x84.{4}\x66\xa1.{4}\x66\x0b\xc0\x0f\x85', d1, re.S)]
    out = []
    for h in head:
        m = re.compile(rb'\x66\xc7\x05(.{4})(..)\xe8(.{4})\x66\xc7\x05(.{4})\x01\x00\xc3', re.S).search(d1, h, h + 0xC0)
        if m:
            out.append((h, m))
    calls = lambda t: [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == t]
    out = [(h, m, calls(h)) for h, m in out]
    out = [x for x in out if len(x[2]) == 1]
    assert len(out) == 1, [hex(h) for h, _, _ in out]
    h, m, (c55c,) = out[0]
    a5 = struct.pack('<I', sacups.regs(d1)['A0'] + 20)
    k = d1.find(b'\xff\x35' + a5 + b'\xe8', c55c, c55c + 0x60)      # push A5; call cseg_3C07C
    assert k > 0, hex(c55c)
    site = k + 6
    u = lambda g: struct.unpack('<I', m.group(g))[0]
    e = [x for x in re.finditer(rb'\x66\x83\x3d(.{4})\x00\x74.\x66\x83\x3d\1\x02\x74.\x66\xc7\x05(.{4})\x01\x00\xeb.'
                                rb'\x66\xc7\x05(.{4})\x01\x00\xeb.\x66\xc7\x05(.{4})\x01\x00', d1, re.S)]
    assert len(e) == 1, len(e)                  # cseg_3D7CB: the slot-3 cup's winner -> the euro cup won flags by D8CBE
    eu = [struct.unpack('<I', e[0].group(g))[0] for g in (3, 2, 4)]   # (D6C64 EC, D6C66 CWC, D6C68 UEFA)
    w = re.search(rb'\x66\xa1(.{4})\x66\x39\x05(.{4})\x75.$', d1[e[0].start() - 24:e[0].start()], re.S)
    da11b = struct.unpack('<I', w.group(1))[0]          # (the slot-3 cup's winner, the review's compare)
    r_ = sacups.regs(d1)
    pk = lambda x: re.escape(struct.pack('<I', x))
    gm = [x for x in re.finditer(rb'\xc7\x05' + pk(r_['A0']) + rb'(.{4})\x66\xa1.{4}\x66\xa3' + pk(r_['A0'] - 32)
                                 + rb'\x66\xa1' + pk(r_['A0'] - 32) + rb'\x66\xbb\x6a\x00', d1, re.S)]
    assert len(gm) == 1, gm                             # GetCurrentSeasonPointer (A0 = the season record, 106 B)
    gs = [gm[0].start()]
    return dict(c3e55c=h, site=site, c3c07c=site + 5 + struct.unpack_from('<i', d1, site + 1)[0], euw=eu,
                da11b=da11b, getseason=gs[0], seasrec=struct.unpack('<I', gm[0].group(1))[0],
                msg=struct.unpack('<H', m.group(2))[0], show=m.end(3) + struct.unpack('<i', m.group(3))[0],
                CURMSG=u(1), SACKED=u(4))


def _job_site(p):
    """cseg_5B705's club job offer: `pop D0; call AddJobOffer` (AddJobOffer: `cmp numNewJobOffers, 5; jz ...;
    mov ax, numNewJobOffers; mov [D2], ax`) -> (site of the call, AddJobOffer)."""
    d1 = p.le.obj_bytes(1)
    f = [m.start() for m in re.finditer(rb'\x66\x83\x3d.{4}\x05\x0f\x84.{4}\x66\xa1.{4}\x66\xa3', d1, re.S)]
    hit = [(i, a) for a in f for i in range(len(d1) - 5)
           if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == a and d1[i - 6:i - 4] == b'\x8f\x05']
    assert len(hit) == 1, hit
    return hit[0]


def _rg3_site(p, c39392):
    """4.3 REGISTRO (Enzo, MC 28/11 F2): cseg_39392's block 3 - the season record's slot-3 line (`mov esi, REC; mov eax,
    [esi+22h]; or eax, eax; jz SKIP3; mov CUR, SLOT3; mov ax, [..]; mov D0, ax; push CUR; call LOOKUP; pop CUR; mov eax,
    [D8CAA+12]; ...; mov [esi+59h], al; SKIP3: ret`): its start, the call's site and its current target (finals97's
    rec_g3, patched first), LOOKUP's two flags (its first `mov word [x], 0`: read by POS after it)."""
    d1 = p.le.obj_bytes(1)
    pat = re.compile(rb'\x8b\x35(.{4})\x8b\x46\x22\x0b\xc0\x74(.)\xc7\x05(.{4}).{4}\x66\xa1.{4}\x66\xa3.{4}'
                     rb'\xff\x35\3\xe8(.{4})\x8f\x05\3\xa1.{4}', re.S)
    m = [x for x in pat.finditer(d1, c39392, c39392 + 0x800)]
    assert len(m) == 1, m
    m = m[0]
    call = m.start(4) - 1
    skip = m.start(2) + 1 + m.group(2)[0]
    assert d1[skip] == 0xC3, hex(skip)                  # (SKIP3 = block 3's ret: gp_rg3's frozen path returns itself)
    lookup = call + 5 + struct.unpack('<i', m.group(4))[0]
    assert d1[lookup:lookup + 3] == b'\x66\xc7\x05' and d1[lookup + 9:lookup + 12] == b'\x66\xc7\x05'
    lkf = struct.unpack_from('<I', d1, lookup + 3)[0]
    assert struct.unpack_from('<I', d1, lookup + 12)[0] == lkf + 2    # (two words: one dword saved)
    cur = bytes(p.get(1, call, 5))
    assert cur[0] == 0xE8, cur
    return dict(blk=m.start(), call=call, lkf=lkf, next=call + 5 + struct.unpack('<i', cur[1:])[0])


def _mrec_site(p):
    """ManagementRecordMenu's `call cseg_39392` (if not youreSacked: the season record refresh - cseg_3D7CB, the
    trophy flags, lines 3 / 4 re-read from the slot buffers - then `mov A6, management_record_menu`): (site, cseg_39392)."""
    d1 = p.le.obj_bytes(1)
    f = [m.start() for m in re.finditer(rb'\x66\x83\x3d.{4}\x04\x0f\x85.{4}\xe8.{4}\xe8', d1, re.S)]
    assert len(f) == 1, f
    calls = [m.start() for m in re.finditer(rb'\x66\x0b\xc0\x75\x05\xe8(.{4})\xc7\x05', d1, re.S)
             if m.start() + 10 + struct.unpack('<i', m.group(1))[0] == f[0]]
    assert len(calls) == 1, calls
    return calls[0] + 5, f[0]


VC5_ASM = """
vc5_init:                               ; 4.0.5 (Davide 29/10): VISUAL. COMPETIZ.'s copy (VC5_MENU, 9 entries) - the
    call VC_INIT                        ; game's init / after-draw functions, then the 5th competition entry (entry 8,
    jmp vc5_lay                         ; slot 4)
vc5_after:
    call VC_AFTER
vc5_lay:                                ; entry 8 shown for a cup in slot 4 (SLOT4: this season's - cleared at a season
    pushad                              ; start when unused; a played supercup stays) with the career club in it
    mov byte [VC5_N], 0                 ; (gp_notin); a cup only: the view copies 443h of SLOT4 (a league 733h, a group
    mov word [D0R], 9                   ; B52h would run past it). 4.0.6: entry 9 COPPE CONTINENTALI (ctview, obj3),
    call VC_CALC                        ; shown when its check CV9_VIS (a World 2026-27 career) says ZF = 1. Shown:
    mov edi, [A0R]                      ; rows 1 2 3 4 8 5 6 9 (the visible ones) laid out from entry 1's y, 25 px
    mov word [edi + 4], 1               ; apart (22 with seven rows, 20 from 8 px higher with eight: ESCI keeps its place),
    cmp word [GAMETYPE], 4              ; up / down links in that order, the last one's down = ESCI
    jne .e8
    mov eax, [CV9_VIS]
    test eax, eax
    jz .e8
    call eax
    jne .e8
    mov word [edi + 4], 0
    inc byte [VC5_N]
.e8:
    mov word [D0R], 8
    call VC_CALC
    mov edi, [A0R]
    mov word [edi + 4], 1
    cmp word [GAMETYPE], 4
    jne .lay
    cmp dword [D8CAA + 16], 0
    je .lay
    cmp word [SLOT4], 1
    jne .lay
    cmp byte [SLOT4 + 4], 0
    je .lay
    mov al, 4
    call gp_notin
    jnz .lay
    mov word [edi + 4], 0
    inc byte [VC5_N]
.lay:
    cmp byte [VC5_N], 0
    je .out
    call .o
.o: pop esi
    add esi, vc5_order - .o
    xor ecx, ecx                        ; ecx = visible rows
    xor eax, eax
.c: movzx eax, byte [esi]
    test eax, eax
    jz .cd
    inc esi
    mov [D0R], ax
    push esi
    push ecx
    call VC_CALC
    pop ecx
    pop esi
    mov edi, [A0R]
    cmp word [edi + 4], 0
    jne .c
    inc ecx
    jmp .c
.cd:sub esi, 8
    push esi
    push ecx
    mov word [D0R], 1
    call VC_CALC
    pop ecx
    pop esi
    mov edi, [A0R]
    movzx edx, word [edi + 16h]         ; edx = y, ebp = step (4.0.6, Davide: seven rows 22 apart from y 30, eight
    mov ebp, 25                         ; 20 apart from y 22 - 8 px before ESCI at y 185, 7 / 5 px between rows)
    cmp ecx, 7
    jb .s
    mov ebp, 22
    cmp ecx, 8
    jb .s
    mov ebp, 20
    sub edx, 8
.s: xor ecx, ecx                        ; ecx = the row above's entry address (0: none), [esp] its number
    push dword 0FFh
.l: movzx eax, byte [esi]
    test eax, eax
    jz .e
    inc esi
    mov [D0R], ax
    pushad
    call VC_CALC
    popad
    mov edi, [A0R]
    cmp word [edi + 4], 0
    jne .l
    mov [edi + 16h], dx
    add edx, ebp
    mov ebx, [esp]
    mov [edi + 0Ah], bl                 ; up = the row above (FFh for the first)
    jecxz .f
    mov [ecx + 0Bh], al                 ; the row above's down = this one
.f: mov [esp], eax
    mov ecx, edi
    jmp .l
.e: pop ebx
    jecxz .out
    mov byte [ecx + 0Bh], 7             ; the last row's down -> ESCI, ESCI's up -> it
    mov word [D0R], 7
    pushad
    call VC_CALC
    popad
    mov edi, [A0R]
    mov [edi + 0Ah], bl
.out:
    popad
    ret

vc5_go:                                 ; entry 8's on-select: the game's view of a slot (cseg_37B74) with A0 = SLOT4
    mov dword [A0R], SLOT4
    cmp dword [FV_GO], 0                ; 4.3 frview (obj1 OBJ1FREE FRVIEW): the friendlies' rows, else the view
    je VC_VIEW
    jmp dword [FV_GO]
FV_GO: dd 0

vc5_order: db 1, 2, 3, 4, 8, 5, 6, 9, 0
VC5_N: db 0
align 4
CV9_VIS: dd 0                           ; 4.0.6 ctview (obj3): its entry 9 check and on-select (0: no view)
CV9_GO: dd 0
vc9_go:
    jmp dword [CV9_GO]
CV9_TXT: db 0                           ; (ctview points entry 9's text at its own label)
"""


VC5_SITES = []


def _vc5(p, a6):
    """4.0.5 the 5th VISUAL. COMPETIZ. entry: (nasm source, symbols, obj1 sites of `mov [A6], offset menu`). The menu
    (obj2, ShowMenu's packed format) is found from its entry 1's on-select (cseg_37B44: the four `mov [A0], offset
    slot buffer; jmp` stubs, 12 B apart, then cseg_37B74) and copied into the glue with an entry 8 before its end."""
    d1, d2 = bytes(p.le.obj_bytes(1)), bytes(p.le.obj_bytes(2))
    fx = {(so, s): (t, o) for so, s, _, t, o, *_ in p.le.fixups()}
    stubs = [m.start() for m in re.finditer(rb'(\xc7\x05.{8}\xeb.){4}', d1, re.S)]
    assert len(stubs) == 1, stubs
    view = stubs[0] + 48                                  # cseg_37B74: push A0
    assert d1[view:view + 2] == b'\xff\x35', d1[view:view + 2].hex()
    sel1 = [s for (so, s), (t, o) in fx.items() if so == 2 and t == 1 and o == stubs[0]]
    assert len(sel1) == 1, sel1
    sites = [m.start() for m in re.finditer(rb'\xc7\x05' + re.escape(struct.pack('<I', a6)) + rb'.{4}', d1, re.S)]
    menus = {}
    for st in sites:
        t = fx.get((1, st + 6))
        if t and t[0] == 2 and 0 < sel1[0] - t[1] < 0x60:
            menus.setdefault(t[1], []).append(st)
    assert len(menus) == 1 and len(list(menus.values())[0]) == 2, menus   # (ViewCompetitionsMenu, ...Retired)
    m0, a6sites = list(menus.items())[0]
    k = m0 + 16                                           # (header: init, after-draw, on-draw, default entry)
    n = 0
    while True:                                           # entries: x y w h, then typed fields up to a 0
        if struct.unpack_from('<h', d2, k)[0] == -999:
            break
        k += 8
        while True:
            ty = struct.unpack_from('<H', d2, k)[0]
            k += 2
            if ty == 0:
                break
            k += {2: 4, 4: 2, 8: 6, 9: 2, 13: 4, 15: 4}[ty]
        n += 1
    assert n == 8, n
    end = k
    hdr = [fx[(2, m0)], fx[(2, m0 + 4)]]
    assert hdr[0][0] == 1 and hdr[1][0] == 1, hdr
    a = hdr[1][1]                                         # CalcMenuEntryAddress: cseg_3760C's first call (push D0;
    assert d1[a:a + 2] == b'\xff\x35' and d1[a + 6:a + 8] == b'\xc7\x05' and d1[a + 16] == 0xE8, d1[a:a + 21].hex()
    calc = a + 21 + struct.unpack_from('<i', d1, a + 17)[0]   # mov dword [D0], 1; call)
    lines, syms, q = ['VC5_MENU:', '    dd vc5_init, vc5_after'], {}, m0 + 8
    while q < end:
        if (2, q) in fx:
            name = f'VCM_{q - m0:X}'
            syms[name] = fx[(2, q)]
            lines.append(f'    dd {name}')
            q += 4
        else:
            lines.append(f'    db {d2[q]}')
            q += 1
    lines += ['    dw 48h, 82h, 0A0h, 0Fh            ; entry 8: as entries 1-4 (y and links set by vc5_lay)',
              '    dw 2', '    db 0FFh, 0FFh, 0FFh, 0FFh', '    dw 4, 0Eh', '    dw 8, 0', '    dd SLOT4 + 4',
              '    dw 13', '    dd vc5_go', '    dw 0',
              '    dw 48h, 82h, 0A0h, 0Fh            ; 4.0.6 entry 9: COPPE CONTINENTALI (ctview; shown by vc5_lay)',
              '    dw 2', '    db 0FFh, 0FFh, 0FFh, 0FFh', '    dw 4, 0Eh', '    dw 8, 0', 'VC9_TXTP:', '    dd CV9_TXT',
              '    dw 13', '    dd vc9_go', '    dw 0', '    dw -999']
    syms.update({'VC_INIT': hdr[0], 'VC_AFTER': hdr[1], 'VC_CALC': (1, calc), 'VC_VIEW': (1, view)})
    return '\n'.join(lines) + '\n', syms, a6sites


VRS_FIELDS = {'GP_PVROWS': 0, 'GP_FRTURNS': 4, 'GP_VRNEXT_FR': 8, 'GP_VRX': 12, 'VR_FP': 56, 'GP_VRN': 60, 'VR_TEAM': 64}
VRS_O2, VRS_D = 20, 24


def _vtl_sites(p, cgl):
    """4.3 VROWS V1b: VerifyTeamLoaded (`call FindTeamInCache; jnz +1; ret; int 3`, one in obj1) and CareerGameListCommon's
    two calls of it (top / bottom club of a row; E8 rel32, no fixup)."""
    d1 = bytes(p.le.obj_bytes(1))
    v = [m.start() for m in re.finditer(rb'\xe8.{4}\x75\x01\xc3\xcc', d1, re.S)]
    assert len(v) == 1, ('VerifyTeamLoaded', v)
    sites = [i for i in range(cgl, cgl + 0x400) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == v[0]]
    assert len(sites) == 2, ('CareerGameListCommon: VerifyTeamLoaded calls', sites)
    return v[0], sites


def _cgl_site(p, d8caa):
    """4.0.5: CareerGameListCommon (the career menu's fixture list: `mov A1, offset dseg_D8CAA` in its slot loop) and
    the menu data's pointer to it (obj2: the one fixup from obj2 to the nearest obj1 target at or before that load)."""
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    hits = [m.start() for m in re.finditer(rb'\xc7\x05' + re.escape(struct.pack('<I', r['A1']))
                                            + re.escape(struct.pack('<I', d8caa)), d1)]
    fx = [x for x in p.le.fixups() if x[0] == 2 and x[3] == 1]
    out = []
    for h in hits:
        c = [x for x in fx if h - 0x600 <= x[4] <= h]
        if c:
            top = max(x[4] for x in c)
            ptrs = [x[1] for x in c if x[4] == top]
            out.append((top, ptrs))
    assert len(out) == 1 and len(out[0][1]) == 1, out
    return out[0][0], out[0][1][0]


def _gla_site(p, d8caa):
    """4.3 VROWS: gameListArray's obj2 offset - CareerGameListCommon's `mov A3, offset gameListArray` (c7 05 A3 imm32), the
    one such store in the 0x200 bytes after its entry (_cgl_site)."""
    import sacups
    d1 = bytes(p.le.obj_bytes(1))
    cgl, _ptr = _cgl_site(p, d8caa)
    a3 = sacups.regs(d1)['A0'] + 12
    hits = [m.start() for m in re.finditer(rb'\xc7\x05' + re.escape(struct.pack('<I', a3)) + rb'(.{4})', d1[cgl:cgl + 0x200], re.S)]
    assert len(hits) == 1, ('gplay: gameListArray store in CareerGameListCommon', hits)
    return struct.unpack_from('<I', d1, cgl + hits[0] + 6)[0]


def _adv_sites(p):
    """cseg_8EA82 (the career calendar advance: gameType 4 -> counters, cseg_94DB1) and its 4 callers."""
    import split
    d1 = p.le.obj_bytes(1)
    gt = struct.pack('<I', split.sites(p)['GAMETYPE'][1])
    m = [x.start() for x in re.finditer(rb'\x66\x83\x3d' + re.escape(gt) + rb'\x04\x75.\x66\x83\x05.{4}\x01\x66\x83\x05.{4}'
                                         rb'\x01\x66\x83\x05.{4}\x01\xff\x35', d1, re.S)]
    assert len(m) == 1, m
    calls = [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == m[0]]
    assert len(calls) == 4, calls
    return m[0], calls


def _fin_site(p):
    """4.0.5 (Panchina): CareerPlayMatch (FINISH SEASON: every day to the season's end simulated, from PlayMatchMenu when
    careerFinished) - its one caller, careerFinished / seasonFinished / dseg_DB3E4, the day's simulation cseg_8E841 and
    cseg_8EC2B (the 'career match ahead' scan: the call after cseg_8EA82 in cseg_8E3DA)."""
    d1 = p.le.obj_bytes(1)
    fx = {f[1]: f[4] for f in p.le.fixups() if f[0] == 1 and f[3] == 2}
    rel = lambda i: i + 5 + struct.unpack_from('<i', d1, i + 1)[0]
    m = [x.start() for x in re.finditer(rb'\x66\xa1.{4}\x66\x0b\xc0\x74.\x66\xa1.{4}\x66\x0b\xc0\x75\x05\xe8.{4}\xe8.{4}'
                                         rb'\x66\xa1.{4}\x66\x0b\xc0\x74.\xc3', d1, re.S)]
    assert len(m) == 1, m
    o = m[0]
    calls = [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and rel(i) == o]
    assert len(calls) == 1 and d1[calls[0] + 5] == 0xE9, calls
    adv = rel(o + 27)
    scan = {rel(c + 5) for c in range(len(d1) - 10) if d1[c] == 0xE8 and rel(c) == adv and d1[c + 5] == 0xE8}
    assert len(scan) == 1, scan
    callers = {}                                        # (ContestMenuOnReturn's refresh: cseg_34DA3, cseg_34D5A,
    for i in range(len(d1) - 5):                        # cseg_3563E, ContestSetButtons - 4 callers -, CheckTransfers,
        if d1[i] == 0xE8:                               # CheckClubBusiness: the career menu's next match, fixture list
            callers.setdefault(rel(i), []).append(i)    # and PLAY MATCH / FINISH SEASON buttons)
    run = [i for i in range(len(d1) - 30) if all(d1[i + 5 * k] == 0xE8 for k in range(6)) and d1[i - 5] != 0xE8
           and len(callers.get(rel(i + 15), [])) == 4]
    run = sorted(run, key=lambda i: abs(i - calls[0]))[:1]   # (ContestMenuOnReturn: next to PlayMatchMenu)
    assert run and abs(run[0] - calls[0]) < 0x400, run
    return dict(call=calls[0], careerfin=fx[o + 2], db3e4=fx[o + 13], sim=rel(o + 22), seasonfin=fx[o + 34],
                scan=scan.pop(), refresh=[rel(run[0] + 5 * k) for k in range(4)])


def link_usrec(p, us_rec):
    """After uesum.patch: gplay.c's GP_USRP -> uesum's US_REC (4.2 S1.3, the C.U. 244/A exception (iv): the career
    club's UEFA cup's finalists); none: it stays 0 (no tie skipped)."""
    import cobj
    if us_rec and LABELS.get('GP_USRP'):
        cobj.add_ptr(p, LABELS['GP_USRP'][1], *us_rec[:2], objn=LABELS['GP_USRP'][0])


def link_lrblk(p, lr_blk):
    """After lrank.patch, GPLAY_FORCE test builds only: gplay.c's GP_LRBLK -> lrank's LR_BLK (gp_forcecfb swaps the two
    clubs' head-to-head rows and columns too); none / a release build: no such symbol, nothing done."""
    import cobj
    if lr_blk and LABELS.get('GP_LRBLK'):
        cobj.add_ptr(p, LABELS['GP_LRBLK'][1], *lr_blk[:2], objn=LABELS['GP_LRBLK'][0])


def link_reserve(p, ri=None):
    """After pgroups.patch (and ripool.patch): gp_sack's reserve tables, pgroups.LABELS['RS_TAB'] and the off-file
    pool's RI_TAB (ri: ripool.patch's labels); none: their pointers stay 0."""
    import pgroups
    rs = getattr(pgroups, 'LABELS', {}).get('RS_TAB')
    if rs is not None and LABELS.get('GP_RSTP'):
        p.add_ptr(1, LABELS['GP_RSTP'], 1, rs)
    if ri and ri.get('RI_TAB') and LABELS.get('GP_RITP'):
        p.add_ptr(1, LABELS['GP_RITP'], *ri['RI_TAB'])


_STRS = {}


def _sadd(area, x):
    """area.add(x + NUL), one copy per distinct string (4.0.1: the play-offs' long / short / record names repeat -
    TORNEO APERTURA in three countries, the record line = the long name - and the obj2 area was full)."""
    k = (id(area), x)
    if k not in _STRS:
        _STRS[k] = getattr(area, 'add_tail', area.add)(x + b'\0')   # (4.2: into a skipped page tail first)
    return _STRS[k]


def names_lines(tables, area, lang):
    """GP_NMT: per GP_TAB entry dd its names; GPN<i>: per play-off dd long, short, its record line (pack 'record':
    {lang: name}, else the long name; relative to sacups.STR_BASE)."""
    import sacups
    lines = ['GP_NMT:'] + [f'    dd GPN{i}' for i in range(len(tables))]
    for i, (_, _, spec) in enumerate(tables):
        lines.append(f'GPN{i}:')
        for names, key, rec in SPEC_NAMES.get(spec, []):
            long_, short = _name(names, lang, key)
            record = _name(rec, lang, key)[0] if rec else long_   # (a group contest won: the season record's line)
            rl, rs, rr = (_sadd(area, x) - sacups.STR_BASE if area else 0 for x in (long_, short, record))
            lines.append(f'    dd {rl}, {rs}, {rr}')
        lines.append('    dd 0, 0, 0')
    multi = [len(SPEC_STAGES.get(spec, [])) >= 2 for _, _, spec in tables]       # (stage titles won together: one
    lines += ['GP_CMT:'] + [f'    dd GPC{i}' if multi[i] else '    dd 0' for i in range(len(tables))]   # name per mask
    for i, (_, _, spec) in enumerate(tables):                                     # of stages 0..2, 8 masks per
        if not multi[i]:                                                          # division 0..3; only where there
            continue                                                              # are two)
        row = []
        for m in range(32):
            st = {stg: _name(names, lang, key) for stg, names, key, dv in SPEC_STAGES.get(spec, []) if dv == m >> 3}
            m &= 7
            ok = bin(m).count('1') >= 2 and all(x in st for x in range(3) if m & 1 << x) and area
            got = [st[x] for x in range(3) if m & 1 << x] if ok else []
            row.append(_sadd(area, combined([(a.decode('latin-1'), b.decode('latin-1')) for a, b in got], lang)
                             .encode('latin-1')) - sacups.STR_BASE if ok else 0)
        lines.append(f'GPC{i}: dd ' + ', '.join(map(str, row)))
    lines += ['GP_THT:'] + [f'    dd GPT{i}' for i in range(len(tables))]      # ('then_build' per play-off)
    for i, (_, _, spec) in enumerate(tables):
        lines.append(f'GPT{i}: db ' + ', '.join(str(b) for b in (THEN.get(spec) or b'') + b'\0'))
    lines += ['GP_RNT:'] + [f'    dd GPR{i}' for i in range(len(tables))]      # ('round_names': KG per play-off)
    for i, (_, _, spec) in enumerate(tables):
        lines.append(f'GPR{i}: db ' + ', '.join(str(b) for b in (RNAMES.get(spec) or b'') + b'\0'))
    return '\n'.join(lines)


RR_SIZES = (11,)                  # 4.0.5 NZ: type-2 group sizes whose pairs pattern is replaced (rr_pattern): the odd
                                  # sizes >= 5 the original never used are no schedules; ours today = NZ's 11 only (audit
                                  # 29/10) - a new odd size goes here (obj1 room: the release world's longtable is tight)


def rr_pattern(m):
    """A single round robin of m clubs (odd m: the circle method with a rest) as the game's type-2 pairs pattern:
    m * (m - 1) / 2 pairs (home, away), day after day - m // 2 pairs a day, every club once a day but the resting
    one; each pair's home side the club with fewer home games so far."""
    n = m + (m & 1)
    ring = list(range(n))
    out, home = [], [0] * n
    for d in range(n - 1):
        for i in range(n // 2):
            a, b = ring[i], ring[n - 1 - i]
            if a >= m or b >= m:
                continue
            out.append((a, b) if home[a] <= home[b] else (b, a))   # (home: the one with fewer home games so far)
            home[out[-1][0]] += 1
        ring = [ring[0]] + [ring[-1]] + ring[1:-1]
    assert len(out) == m * (m - 1) // 2
    return out


def rr_pattern_fix(p, at):
    """cseg_895AC (the type-2 group engine) reads a group's pairs from the pattern [0x5F4A0 + 4 * (m - 2)] (obj2):
    the game's own ones for odd m >= 5 (never used by the original: groups of 4) are no schedules - for m = 11 from
    its 6th block of 5 pairs a club plays twice a day. Audit 29/10: no contest of ours but NZ's championship (11) has
    an odd group of 5 or more (conti groups of 4, the Poule's of 3); the RR_SIZES point to our round robins (obj1
    from at, gplay's own area: the shared obj2 area is full with the release world). Returns (the sizes, the end)."""
    d1 = p.le.obj_bytes(1)
    hits = []                                       # (mov dword [x], imm; mov esi, [y]; mov ax, [esi + 51h]: five sites
    for m in re.finditer(rb'\xc7\x05.{8}\x8b\x35.{4}\x66\x8b\x46\x51', d1, re.S):   # in every exe - cseg_895AC's
        try:                                        # imm is the pattern table: 14 pointers into obj2, m = 2..15)
            obj, tab = p.target(1, m.start() + 6)
            if obj == 2 and all(p.target(2, tab + 4 * k)[0] == 2 for k in range(14)):
                hits.append(tab)
        except Exception:
            pass
    assert len(hits) == 1, f'cseg_895AC pattern site: {hits}'
    tab = hits[0]
    for m in RR_SIZES:
        pairs = rr_pattern(m)
        days = [pairs[i:i + m // 2] for i in range(0, len(pairs), m // 2)]
        assert len(days) == m and all(len({x for pq in d for x in pq}) == 2 * len(d) for d in days), m
        b = bytes(x for pq in pairs for x in pq)
        assert not any(p.get(1, at, len(b)))
        p.put(1, at, b)
        p.retarget(2, tab + 4 * (m - 2), 1, at)              # (its fixup re-pointed, as split.late)
        p.put(2, tab + 4 * (m - 2), struct.pack('<I', at))
        at += len(b)
    return list(RR_SIZES), (at + 15) & ~15


def gp_s7():
    """1 when a pack's ko_playoffs send a club across league structs (S7: Pack.ko_external, set by the gplay
    tables built before the link), else 0: the GP_EXT glue compiled out, the exe byte-identical to one without S7."""
    import mkseason
    return int(any(getattr(pk, 'ko_external', None) for pk in mkseason.packs()))


def s7_flags():
    """GP_S7 builds: gplay.c's S7 snapshot constants - S7_FA / S7_FB (the upper / lower struct's file) and S7_DIRS
    (mkseason Pack.s7_direct); dormant: none (the code is compiled out)."""
    if not gp_s7():
        return []
    import mkseason
    pk = next(pk for pk in mkseason.packs() if getattr(pk, 'ko_external', None))
    dirs = pk.s7_direct()
    fs = sorted({pk.div_key(d)[0] for d in range(len(pk.divisions()))}, key=lambda f: min(pk.struct_divs(f)))
    assert len(fs) == 2 and all(0 < f < 256 for f in fs), ('S7: two league structs', fs)
    assert dirs, 'S7: a shaped pack without direct crossings (B1 zeroed nothing)'
    return [f'-DS7_FA={fs[0]}', f'-DS7_FB={fs[1]}', '-DS7_DIRS=' + ','.join('{%d,%d,%d,%d}' % x for x in dirs)]



GPLX_ROOTS = ['sc_rule']                             # (gplx.c's entry points gplay.c calls)
def cf_twins():
    """4.2 rc4 cf_italy (MC 22/11): the twins this build's CF_TAB carries, as the link below decides it (a pack with cup_d,
    the 2026+ world's cups): [] = no CF table or no two-file league -> no 'CB' item (patch.py)."""
    import cupsf
    import mkseason
    cds = mkseason.cupd_tables() if mkseason.worlds() else []
    cfw = [w for w in cupsf.worlds() if cupsf.year(w) >= 2026] if cds else []
    if not cfw or cupsf.table(cfw[-1]) is None:
        return []
    return cupsf.twins(cfw[-1])


GPLX_EXT = ('GP_SEAS', 'SC_ST', 'CF_ST', 'CB_ST', 'WN_ST', 'wn_find')   # (gplay.c's symbols gplx.c reads)


def gplx_on():
    """4.2 GPLX (MC 15/11, obj1-room.md): gplx.c in obj4's GPLX band - every build with worlds (the supercups' code);
    the others include it into gplay.c"""
    import mkseason
    return bool(mkseason.worlds())


def gplx_dry():
    """(object, {gplx.c entry point: (4, offset)}, end): gplx.c laid out at GPLX_AT, its externs not resolved yet - the
    same layout as the real link's (every reference a 32-bit field)"""
    import swefile
    import cobj
    import swreg

    class _Any(dict):
        def __contains__(self, k):
            return True

        def __bool__(self):                          # (cobj.link: `externs or {}`)
            return True

        def __missing__(self, k):
            return (2, 0)
    obj_x = cobj.compile_c(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gplx.c'), ['-Oz'], sections=True)
    xs, end, xbss = cobj.link(swefile._Rec(), obj_x, swreg.GPLX_AT, (4, swreg.GPLX_END), externs=_Any(),
                              limit=swreg.GPLX_END, text_obj=4, roots=GPLX_ROOTS)
    assert xbss == 0, 'gplx.c holds no state: no .bss (its state stays gplay.c\'s)'
    return obj_x, {k: xs[k] for k in GPLX_ROOTS}, end


def gplx_link(p, gx, syms):
    """gplx.c into obj4's GPLX band against gplay.c's symbols; floor 256 B"""
    import cobj
    import swreg
    obj_x, want, dry_end = gx
    assert p.le.obj(4).npages * 0x1000 >= swreg.GPLX_END, 'gplx: obj4 pages (patch.py)'
    assert not any(p.get(4, swreg.GPLX_AT, swreg.GPLX_END - swreg.GPLX_AT)), 'gplx: obj4 band not free'
    xs, end, _ = cobj.link(p, obj_x, swreg.GPLX_AT, (4, swreg.GPLX_END), externs={k: syms[k] for k in GPLX_EXT},
                           limit=swreg.GPLX_END - 256, text_obj=4, roots=GPLX_ROOTS)
    assert end == dry_end and all(xs[k] == want[k] for k in want), ('gplx: the dry layout moved', xs, want)
    LABELS['GPLX'] = (swreg.GPLX_AT, end)
    print(f'exe: gplay overflow (gplx.c) obj4+{swreg.GPLX_AT:#x}..{end:#x} ({end - swreg.GPLX_AT} B of '
          f'{swreg.GPLX_END - swreg.GPLX_AT}, {swreg.GPLX_END - end} B left, floor 256)')

X3_EXT = ('GP_SEAS', 'GP_MGR', 'SC_TRACE', 'SC_ST', 'rng', 'below', 'sc_entry', 'sc_rank', 'usc_live')   # (gplay.c's
                                                     # symbols gplay3.c reads / calls)
X3_ROOTS = ['sc_done']


def x3_on():
    """4.2 X3 (MC 16/11, CONVENTIONS 23 - gplay's obj1 pages full after S6a): gplay3.c in obj3, every build with worlds
    (the supercups' code, as GPLX); the others include it into gplay.c"""
    return gplx_on()


def x3_patch(p, at):
    """gplay3.c into obj3 at `at` (patch.py's obj3 chain, after gplay.c's link) against gplay.c's symbols; binds
    gplay.c's dword GP_SCDONE to sc_done (a slot of the bound-dword table BOUND, checked by bound_check). Returns the end."""
    import cobj
    xl = LABELS['X3']
    obj = cobj.compile_c(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gplay3.c'), ['-Oz'], sections=True)
    xs, end, bss = cobj.link(p, obj, at, (3, at), externs={k: xl[k] for k in X3_EXT}, text_obj=3, roots=X3_ROOTS)
    assert bss == 0, 'gplay3.c holds no state: no .bss (its state stays gplay.c\'s)'
    BOUND.place(p, {'sc_done': xs['sc_done'][:2]}, (3, at, end))   # (x3all: gplay.c's dword GP_SCDONE, registered by
                                                                  #  patch(), is bound here - the one bound-dword table)
    LABELS['X3_AT'] = (3, at, end)
    LABELS['sc_done'] = xs['sc_done']
    print(f'exe: gplay3.c (sc_done) obj3+{at:#x}..{end:#x} ({end - at} B)')
    return end


def bound_check(p):
    """patch.py, before save (x3all, MC 16/11: ONE check for the one table): every bound dword of gplay - the glue's
    GP_CT slots -> gplay.c inside its room (obj3's GP3 band), gplay.c's GP_SCDONE -> gplay3.c's sc_done inside
    gplay3.c's range - holds a fixup to its entry, inside that entry's room; the C room keeps its floor.
    -> (slots, the C room's free bytes)"""
    n = BOUND.check(p)
    if 'X3' in LABELS:                               # (GP_SCDONE is one of the slots - not just "no slot failed")
        assert (*LABELS['X3']['GP_SCDONE'], 'sc_done') in BOUND.refs and 'sc_done' in BOUND.placed, 'gplay: GP_SCDONE not registered'
    x = LABELS.get('X3ALL')
    left = None
    if x:
        o, a, e = x['room']
        left = x['limit'] - e
        assert o == 3 and left >= X3ALL_FLOOR, ('x3all: gplay.c room', x['room'], hex(x['limit']))
        assert sum(1 for r in BOUND.refs if r[0] == 1) == len(x['ct']) > 0, 'x3all: GP_CT slots'
    return n, left


X3ALL_FLOOR = __import__('swreg').OBJ3_GP3_FLOOR   # 4.2 x3all (MC / Shaved 16/11): gplay.c's room (swreg.OBJ3_GP3, obj3) keeps >= 512 B
GLUE_FLOOR = 256            # ... and gplay's obj1 pages (asm glue + specs only) >= this many, in every build
BOUND = __import__('bound').Table('gplay')   # (MC 16/11: the bound-dword generator tcache uses, tools/bound.py - the glue's
                            # GP_CT slots and gplay.c's GP_SCDONE are its slots; bound_check before save)
def _c_funcs(obj):
    """the names of the global functions of a cobj.compile_c object (ELF STT_FUNC)"""
    import cobj
    secs = cobj._elf(obj)
    symtab = next(x for x in secs if x['type'] == 2)
    strtab = secs[symtab['link']]
    out = set()
    for k in range(symtab['size'] // 16):
        name, _, _, info, _, shndx = struct.unpack_from('<IIIBBH', obj, symtab['offset'] + 16 * k)
        if info >> 4 == 1 and info & 15 == 2 and shndx:
            a = strtab['offset'] + name
            out.add(obj[a:obj.index(b'\0', a)].decode())
    return out


def _byptr(src):
    """the functions gplay.c marks GP_BYPTR: bound only as a pointer (a gphooks provider, a bound dword), never called
    from obj1 - no GP_CT slot, no gpx_ thunk (MC 585: 2 LE fixups each); entry() gives their own address"""
    return set(re.findall(r'^GP_BYPTR\s+[\w \t*]*?\b(\w+)\s*\(', open(src).read(), re.M))


def ct_asm(asm, symbols, syms, room, funcs):
    """4.2 x3all: the glue's calls into gplay.c (room = (obj, at, end), not obj1) go through one table of bound dwords,
    GP_CT. The table is GENERATED from the object's own symbol table (MC 17/11: nothing hand-listed): one slot
    GPCT_NAME: dd 0 per global function of gplay.c (funcs = _c_funcs(obj), sorted) - a slot of the bound-dword table
    (BOUND: patch() places the C symbols and refs every slot; bound_check) - and, from the same set, one obj1 thunk
    gpx_NAME: jmp [GPCT_NAME] per function: the address other modules' code calls (entry(); LABELS[name]).
    In the glue `call NAME` / `jmp NAME` -> `call [GPCT_FN]`, NAME any glue symbol that is a function's address in the
    room (FN = the function's own name: an alias such as CD_MEMBER uses its function's slot). Any other reference stays
    as written: an absolute one becomes a fixup, a relative one fails the build (nasmcave.assemble: no rel32 out of
    obj1). -> (asm, [names])"""
    import re
    o, a, e = room
    names = sorted(k for k in funcs if k in syms)
    assert names and all(syms[k][0] == o and a <= syms[k][1] < e for k in names), 'gplay: a C function outside its room'
    byaddr = {tuple(syms[k][:2]): k for k in names}
    assert len(byaddr) == len(names), 'gplay: two C functions at one address'

    def rep(m):
        fn = byaddr.get(tuple(symbols[m.group(3)][:2])) if m.group(3) in symbols else None
        return f'{m.group(1)}{m.group(2)}[GPCT_{fn}]' if fn else m.group(0)
    asm = re.sub(r'\b(call|jmp)([ \t]+)([A-Za-z_]\w*)\b(?![ \t]*[\[+:])', rep, asm)
    for k in names:                                  # (the table's entries by their own names, for BOUND.place)
        assert k not in symbols or tuple(symbols[k][:2]) == tuple(syms[k][:2]), k
        symbols[k] = syms[k]
    asm += '\nalign 4, db 0\nGP_CT:\n' + ''.join(f'GPCT_{k}: dd 0\n' for k in names)   # (plain 0: BOUND.ref binds each)
    asm += ''.join(f'gpx_{k}:\n    jmp [GPCT_{k}]\n' for k in names)
    return asm, names


def entry(name):
    """(obj, offset) where another module's code calls gplay.c's function `name`: its obj1 thunk when gplay.c is out of
    obj1 (x3all), else the function itself; None when the build's gplay.c has no such function."""
    if 'X3ALL' in LABELS and name in LABELS['X3ALL']['ct']:
        return (1, LABELS[f'gpx_{name}'])
    return LABELS.get('csyms', {}).get(name)


def patch(p, at, limit, tables, bss_at, area=None, lang='it', c_room=None):
    """tables: mkseason.gplay_tables(). Glue + specs in obj1 at..limit, the C .bss at obj2 bss_at (BSS_SIZE).
    c_room = (obj, at, end): gplay.c's code + .rodata + .data go there (4.2 x3all: patch.py's GP3 band in obj3), the
    obj1 pages hold only the asm glue, which calls the C through the bound dwords GP_CT (bound_check). c_room None: the C
    in obj1 before the glue, as before x3all (no exe build uses it).
    area: the contest names' string area (the playable play-offs). Returns the end."""
    import bigtables
    import careerworld
    import cobj
    import dplay
    import lib97
    import pgroups
    import nasmcave
    import sacups
    import split
    import uesum
    cap, c9221f, end_site, c9228d, diy, ct, rel, pro, r = dplay._sites(p)
    ps = dplay._play_sites(p, r)
    tgt = lambda a: a + 5 + struct.unpack('<i', p.get(1, a + 1, 4))[0]   # (the current targets: dplay's, or the game's)
    assert p.get(1, cap, 1) == b'\xe8' and p.get(1, end_site, 1) == b'\xe8'
    for a in (*ps['lend'], ps['ssim'], ps['draw']):
        assert p.get(1, a, 1) == b'\xe8', hex(a)
    assert not int(os.environ.get('GP_S4FORCE') or 0) or __import__('modver').is_test(), 'gplay: GP_S4FORCE is a test switch (test builds only, never a release exe; MC 29/11)'
    force = int(os.environ.get('GPLAY_FORCE') or 0)         # (test builds: the career club's place in its division)
    if os.environ.get('GPLAY_GOUT'):                        # (test builds: the career club out of the game's groups)
        print('exe: GPLAY_GOUT (test build: the career club last of its group in the other group stages)')
    if os.environ.get('GPLAY_CHFORCE'):
        print('exe: GPLAY_CHFORCE=1 (test build: gp_champ finds the title winner outside the top 9)')
    if os.environ.get('GPLAY_KOFORCE'):                     # (test builds: the career club's knockout ties forced)
        print(f"exe: GPLAY_KOFORCE={os.environ['GPLAY_KOFORCE']} (test build: the career club {'loses' if os.environ['GPLAY_KOFORCE'] == '1' else 'wins'} "
              'its played knockout ties)')
    import mkseason as mks
    prom = mks.promedio_table()                     # Argentina's promedio history (GP_PROM_TAB) before the C code
    assert not any(p.get(1, at, len(prom)))
    p.put(1, at, prom)
    prom_at, at = at, (at + len(prom) + 15) & ~15
    sec = mks.second_table()                        # the second teams' table (SEC_TAB) before the C code
    assert not any(p.get(1, at, len(sec)))
    p.put(1, at, sec)
    sec_at, at = at, (at + len(sec) + 15) & ~15
    pt, at = rr_pattern_fix(p, at)                  # 4.0.5 NZ: a type-2 group of 11 (the championship)
    print(f'exe: type-2 group pairs: sizes {pt} replaced by round robins (5 matches a day + a rest)')
    import sacups
    nb, ssf = SS_BANKS
    ssf_at = None
    if ssf:                                         # 4.0.1: team file -> GP_SS bank (gplay.c ss_set)
        assert not any(p.get(1, at, len(ssf)))
        p.put(1, at, ssf)
        ssf_at, at = at, (at + len(ssf) + 15) & ~15
    import bigtables as _bt
    assert _bt.limit_all() <= 4096, 'gplay.c pg_pend (4096 bits, by global number): LIMIT_ALL must stay <= 4096'
    obj = cobj.compile_c(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gplay.c'), (gp_cflags := [f'-DSS_NB={nb}', f'-DGP_FORCE={force}', f"-DGP_FORCE1={int(bool(os.environ.get('GPLAY_FORCE_ONCE')))}", f"-DGP_S4FORCE={int(os.environ.get('GP_S4FORCE') or 0)}", f'-DGP_SPST={split.ST}', f"-DGP_SPGRP={split.OFF['grp']}", f"-DGP_SPPRE={split.OFF['pre']}", f'-DGP_SPMAGIC={split.MAGIC}', f"-DSEC_FORCE={int(os.environ.get('SEC_FORCE') or 0)}",
                                f"-DSEC_FORCE_B={int(os.environ.get('SEC_FORCE_B') or 0xFFFF)}",
                                f"-DGP_RLFORCE={int(os.environ.get('GPLAY_RLFORCE') or 0)}",
                                f"-DGP_KOFORCE={int(os.environ.get('GPLAY_KOFORCE') or 0)}",
                                f"-DGP_CHFORCE={int(os.environ.get('GPLAY_CHFORCE') or 0)}",   # (4.1 test builds: the title winner out of the top 9)
                                f"-DGP_USCFORCE={int(os.environ.get('USC_FORCE') or 0)}",   # (4.0.6 test builds: the UEFA Super Cup, the career club a holder)
                                f"-DGP_GFFORCE={int(os.environ.get('GPLAY_GFFORCE') or 0)}",
                                f"-DGP_UEFAFORCE={int(os.environ.get('GPLAY_UEFAF') or 0)}",   # (4.2 S1.3 test builds: the career club a UEFA finalist)
                                f"-DGP_S3DEFER={int(os.environ.get('GPLAY_S3DEFER') or 0)}",
                                f"-DGP_GFREST={int(os.environ.get('GPLAY_GFREST') or 0)}",
                                f"-DGP_GFIDX={int(os.environ.get('GPLAY_GFIDX') or 0)}",
                                f"-DGP_GOUT={int(os.environ.get('GPLAY_GOUT') or 0)}",
                                f"-DGP_PORT={int(__import__('fpad').on())}",   # (4.2 fixture port P2: fpad.py)
                                f"-DGP_FRND={int(__import__('frnd').on())}",   # (4.2 friendlies: frnd.py, the port's hooks)
                                f"-DGP_FRDRAW_TWIN={int(bool(os.environ.get('FRDRAW_TWIN')))}",   # (rc6: world_friendlies_draw's red twin,
                                                                                   #  test builds only - release 0)
                                f"-DGP_FRNM_TWIN={int(bool(os.environ.get('FRNM_TWIN')))}",   # (4.2.1: world_friendlies_loadnames' red twin,
                                                                                                #  a loaded friendly's saved names kept)
                                f"-DVR_TWIN={ {'leak': 1, 'noltf': 2, 'a4': 3}.get(os.environ.get('VROWS_TWIN', ''), 0)}",   # (4.3 VROWS red twins,
                                                                                                #  test builds only - release 0)
                                f"-DGP_GSON={int(GS_ON[0])}",
                                f"-DCF_SEED={__import__('cupsf').SEED}",
                                f"-DGP_S7={gp_s7()}",
                                f"-DGP_S3SKIP={int(bool(__import__('dplay').s3_b_mask() or __import__('dplay').s3_c_mask()))}",   # (4.2 S3: gplay.c GP_SKIPPO)
                                f"-DGP_GPLX={int(gplx_on())}",   # (4.2 GPLX: gplx.c in obj4, builds with worlds)
                                f"-DGP_X3={int(x3_on())}",       # (4.2 X3: gplay3.c in obj3, builds with worlds)
                                *s7_flags(),
                                f"-DSM_LANG={['it', 'en', 'fr', 'de'].index(lang)}"]   # (gp_strmap_c's STRMAP41 section)
                               + ([f'-DRI_EXT_LO={_bt.EXT_BASE}', f'-DRI_EXT_N={_bt.ext_n()}'] if _bt.ext_files() else [])   # (4.3 option C: ri_season's ext loop)
                               + (['-DHDR_TEST'] if os.environ.get('HDR_TEST') else [])   # (test builds: GROUP n headers)
                               + (['-DGP_CD2=1'] if __import__('cupd').cd2() else [])))   # (S7-G: CD_DT two runs)
    top_r, top_w = _top9(p)                          # (cseg_927A2's top-9 list: gp_champ)
    d1o = p.le.obj_bytes(1)                          # 4.1 gp_champ: FindTeamInCache (VerifyTeamLoaded's call, as
    vtl = [m.start() for m in re.finditer(rb'\xe8.{4}\x75\x01\xc3\xcc\xe8.{4}\xe8.{4}\xcc', d1o, re.S)]   # earlier
    assert len(vtl) == 1, vtl                        # patches left it) and the pseudo registers it uses
    rg = sacups.regs(d1o)
    ftic = {'GP_FTIC': p.call_target(1, vtl[0]), 'GP_D0': (2, rg['D7'] - 28), 'GP_D1': (2, rg['D7'] - 24),
            'GP_A0': (2, rg['A0'])}
    import mkseason                             # 4.0 group headers' labels (zones.header_labels, the exe language)
    import zones
    hlt = area.add(zones.header_labels(lang, [e if os.sep in e else os.path.join(mkseason.PACKS, e)
                                              for e in mkseason.ENABLED]))
    s3_ext = {}
    import dplay as _dpc
    if _dpc.s3_b_mask() or _dpc.s3_c_mask():       # 4.2 S3 step 2: cuprule.c (the cup rule, ONE implementation) in obj4's S3C band
        import swreg
        assert p.le.obj(4).npages * 0x1000 >= swreg.S3C_END, 'cuprule: obj4 pages (patch.py)'
        assert not any(p.get(4, swreg.S3C_AT, swreg.S3C_END - swreg.S3C_AT)), 'cuprule: obj4 band not free'
        cobj_rule = cobj.compile_c(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cuprule.c'), ['-Oz'])
        rsyms, rend, rbss = cobj.link(p, cobj_rule, swreg.S3C_AT, (4, swreg.S3C_END), limit=swreg.S3C_END - 256, text_obj=4)
        assert rbss == 0, 'cuprule.c is state-free: no .bss'
        s3_ext['cup_rule'] = rsyms['cup_rule']
        print(f'exe: cup rule (cuprule.c) obj4+{swreg.S3C_AT:#x}..{rend:#x} ({rend - swreg.S3C_AT} B of {swreg.S3C_END - swreg.S3C_AT}, '
              f'{swreg.S3C_END - rend} B left, floor 256)')
        LABELS['S3C_RULE'] = rsyms['cup_rule']
    gx = gplx_dry() if gplx_on() else None           # 4.2 GPLX (MC 15/11): gplx.c's addresses first (a dry link)
    BOUND.reset()
    if c_room is not None:                           # 4.2 x3all: the whole C translation unit out of obj1
        assert not any(p.get(c_room[0], c_room[1], c_room[2] - c_room[1])), ('gplay: the C room is not free', c_room)
    syms, cend, bss = cobj.link(p, obj, at if c_room is None else c_room[1], (2, bss_at), externs={**s3_ext, **(gx[1] if gx else {}), 'GP_PROM_TAB': (1, prom_at), 'SEC_TAB': (1, sec_at),
                                                                   **({'GP_SSF': (1, ssf_at),
                                                                       'GP_CAREERW': (2, sacups.SEL_ADDR[0])}
                                                                      if ssf_at else {}),
                                                                   'GP_TOPR': top_r, 'GP_TOPW': top_w, **ftic,
                                                                   'SEC_SLT': careerworld.SITES['slt'],
                                                                   'SEC_COPY': careerworld.SITES['sltcopy'],
                                                                   'GP_HLT': (2, hlt), 'GP_SEASP': uesum.season_var(p),
                                                                   'GP_S4P': (2, ps['d8caa'] + 16), 'GP_S4CAL': (2, ps['cal']), 'GP_S4CUR': (2, ps['cal_cur']),   # (4.3 slot-4 guard)
                                                                   'GP_GLA': (2, _gla_site(p, ps['d8caa']))},   # (4.3 VROWS: gameListArray)
                                **(dict(limit=limit) if c_room is None else
                                   dict(limit=c_room[2] - X3ALL_FLOOR, text_obj=c_room[0])))
    if 'VRS' in syms:                                # (4.3 VROWS one base, MC 585: the names bound at patch time = VRS + offset;
        o_, a_ = syms['VRS'][:2]                     #  gplay.c's _Static_assert pins the layout)
        for k_, d_ in VRS_FIELDS.items():
            syms[k_] = (o_, a_ + d_)
        ext_ = {'GP_GLA': (2, _gla_site(p, ps['d8caa'])), 'GP_S4CAL': (2, ps['cal']), 'GP_S4CUR': (2, ps['cal_cur']),
                'GP_S4P': (2, ps['d8caa'] + 16)}
        sc_ = syms['SC_ST'][:2]
        ds_ = [ext_['GP_GLA'], ext_['GP_S4CAL'], ext_['GP_S4CUR'], ext_['GP_S4P'], (sc_[0], sc_[1] + 12 + 12 * 14),
               tuple(syms['GP_SEAS'][:2]), tuple(syms['GP_MGR'][:2])]
        assert all(x[0] == 2 for x in ds_), ('VRS: obj2 addresses', ds_)
        assert tuple(syms['GP_FRNM'][:2])[0] == o_, ('VRS: GP_FRNM beside VRS', syms['GP_FRNM'], o_)
        cobj.add_ptr(p, a_ + VRS_O2, 2, 0, o_)        # (the one fixup: obj2's base; the offsets are plain numbers)
        p.put(o_, a_ + VRS_D, struct.pack('<8I', *[x[1] for x in ds_], (syms['GP_FRNM'][1] - a_) & 0xFFFFFFFF))
    c_end = cend                                     # (the C's end in its own object)
    if c_room is not None:
        cend = at                                    # (obj1: the glue right after the tables)
        print(f'exe: gplay.c obj{c_room[0]}+{c_room[1]:#x}..{c_end:#x} ({c_end - c_room[1]} B of {c_room[2] - c_room[1]}, '
              f'{c_room[2] - c_end} B left, floor {X3ALL_FLOOR})')
    if gx:
        gplx_link(p, gx, syms)
    LABELS.pop('X3', None)
    if x3_on():                                      # 4.2 X3: gplay3.c's externs + its pointer, for x3_patch (obj3 chain)
        LABELS['X3'] = {k: syms[k] for k in X3_EXT + ('GP_SCDONE',)}
        BOUND.ref(p, *syms['GP_SCDONE'][:2], 'sc_done')   # (bound when x3_patch places sc_done; bound_check)
    global GP_BSS                                    # 4.2 class B (MC 12/11, Motore option a): the room = the measured
    GP_BSS = (bss + 0x200 + 0xFFF) & ~0xFFF          # .bss + 0x200, page-rounded (was 0x6000 + the stage banks' rounding
                                                     # / 0x7000 in patch.py: too small in scenario builds); patch.py adds
                                                     # it to careerworld.BSS_SIZE only after this link
    __import__('sys').stderr.write(f'gplay .bss {bss:#x} GP_BSS {GP_BSS:#x} banks {SS_BANKS[0]} headroom '
                                   f'{GP_BSS - bss:#x}\n')   # (buildrel.sh: fails under 0x200, MC 11/11)
    assert bss <= GP_BSS, (                         # (patch.py: GP_BSS: the reserves' state, GD 16, GP_ST)
        f'gplay.c .bss {bss:#x} > GP_BSS {GP_BSS:#x} ({SS_BANKS[0]} stage bank(s) x SS_ITEM {SS_ITEM:#x}, page-rounded, '
        f'+ 0x6000; one bank: 0x7000): the room comes from the stage banks\' rounding - a world with few split-table '
        f'leagues leaves too little. Scenario builds: set W2627REL_DATA to the current snapshot (world5tm-h2, '
        f'notes/harness.md); a release build: patch.py\'s GP_BSS base must grow (MC 11/11)')
    keys = ('RSZ', 'GT_N', 'O_N', 'O_T', 'O_SPEC', 'O_MV', 'MSZ', 'GD_N')
    lay = dict(zip(keys, struct.unpack(f'<{len(keys)}I', p.get(*syms['GP_LAYOUT'], 4 * len(keys)))))
    keys = ('O_MGR', 'O_WEEK', 'O_MDIV', 'O_GT', 'O_SIM', 'KO_SIZE', 'ST_KO', 'KO_SEAS', 'KO_CID', 'KO_N', 'KO_TEAM',
            'KO_BYE', 'KO_CON', 'ST_SIZE', 'LOG_SIZE', 'KO_SLOT', 'ST_RN', 'KO_GCUR')
    lay.update(zip(keys, struct.unpack(f'<{len(keys)}I', p.get(*syms['GP_LAYOUT2'], 4 * len(keys)))))
    assert lay['ST_SIZE'] == GP_ST_SIZE, lay['ST_SIZE']             # (engine.save_item('GP'): patch.py)
    import mkseason
    sel, numsel = mkseason._hook_sites(p)[3:5]
    d2 = p.le.obj_bytes(2)
    lo = d2.find(mkseason.AU_CUP_SIG)                       # the contests' header: the game's Australian cup's
    assert lo >= 0 and d2.count(mkseason.AU_CUP_SIG) == 1
    h = bytearray(d2[lo:lo + 14])
    h[8], h[11], h[13] = 1, 0, 1                            # (no draw, no away goals)
    p.put(*syms['GP_HDR'], bytes(h))
    import sacups
    p.put(*syms['GP_HDR2'], bytes(d2[sacups.unique(d2, sacups.EUROCUP_HDR):][:0x27]))   # (group contests: type 2)
    s = careerworld.SITES
    tab_src, tab_syms = table_lines(tables)
    symbols = {k: (0, v) for k, v in lay.items()}
    symbols.update(tab_syms)
    symbols.update({k: syms[k] for k in ('GP_EXT', 'S7X') if k in syms})   # (S7: shaped builds only, GP_S7)
    import dplay as _dp
    _mb, _mc = _dp.s3_b_mask(), _dp.s3_c_mask()           # (4.2 S3 glue: b_po + b_pout / c_po in ko_playoffs)
    symbols['S3SKIP'] = (0, int(bool(_mb or _mc)))
    symbols['S3MB'] = (0, _mb)
    symbols['S3MC'] = (0, _mc)
    if _mb:
        symbols['DP_BHOLD'] = _dp.LABELS['DP_BHOLD']
    if _mc:
        symbols['DP_CHOLD'] = _dp.LABELS['DP_CHOLD']
        _din, _lay = _dp.LABELS['DP_IN'], _dp.LABELS['layout']
        symbols['DPIN_CUPW'] = (_din[0], _din[1] + _lay['O_CUPW'])
        symbols['DPIN_CUPF'] = (_din[0], _din[1] + _lay['O_CUPF'])
        symbols['GP_CUPW'], symbols['GP_CUPF'] = syms['GP_CUPW'], syms['GP_CUPF']
    if _mb or _mc:
        symbols['GP_SKIPPO'] = syms['GP_SKIPPO']
        symbols['DPSAVE'] = (2, _dp.LABELS['save'])
    symbols.update({k: syms[k] for k in ('GP_SSB', 'GP_IN', 'GP_OUT', 'gp_season', 'gp_champ', 'gp_keep', 'GP_ST', 'GP_LOG', 'GP_NM', 'GP_DIYP', 'GP_K',
                                         'GP_W', 'GP_SKIP', 'GP_RB', 'GP_ALIVE', 'GP_HUM', 'GP_NHUM', 'GP_LAST', 'GP_A', 'GP_B', 'GP_CID', 'GP_SEAS', 'GP_DIV',
                                         'GP_PT', 'GP_PL', 'gp_need', 'gp_simkeep', 'gp_need_pre', 'gp_simkeep_pre', 'gp_pre_c', 'GP_PRE', 'gp_restore', 'gp_lend_c', 'gp_ours_c',
                                         'gp_perm_c', 'gp_bdiv_c', 'gp_rec_c', 'gp_draw_c', 'gp_played_c', 'gp_end_c',
                                         'gp_build_c', 'GP_BPIC', 'sec_post')})
    t2s, c8a2ce = _t2_sites(p, r)
    symbols.update({'A5R': (2, r['A0'] + 20), 't2_pre': syms['t2_pre'], 't2_defer': syms['t2_defer'], 't2_waiting': syms['t2_waiting'], 't2_due': syms['t2_due'], 'T2_NEXT0': (1, tgt(t2s[0])),
                    'T2_NEXT1': (1, tgt(t2s[1]))})
    symbols.update({'A0R': (2, r['A0']), 'A1R': (2, r['A0'] + 4), 'A2R': (2, r['A0'] + 8),
                    'A4R': (2, r['A0'] + 16), 'D7R': (2, r['D7']), 'D0R': (2, r['A0'] - 32), 'D1R': (2, r['A0'] - 28),
                    'D2R': (2, r['A0'] - 24), 'SLT': s['slt'], 'SLTCOPY': s['sltcopy'],
                    'WORLD_BYTE': (0, careerworld.WORLD_BYTE), 'DIY': (2, diy), 'NCW': (2, diy), 'SELTEAMS': (2, sel), 'NUMSEL': (2, numsel),
                    'SP_ST': (0, split.ST), 'SP_MAGIC': (0, split.MAGIC),
                    'CAREERTEAM': (2, ct), 'ANIM_REL': (2, rel), 'ANIM_PRO': (2, pro),
                    'GP_CAP_NEXT': (1, tgt(cap)), 'GP_END_NEXT': (1, tgt(end_site)),
                    'GP_LEND_NEXT': (1, tgt(ps['lend'][0])), 'GP_SSIM_NEXT': (1, tgt(ps['ssim'])),
                    'GP_DRAW_NEXT': (1, tgt(ps['draw'])),
                    'C8B2D3': (1, sacups.SITES['c8b2d3']), 'C8EE5D': (1, ps['tail']), 'D8CAA': (2, ps['d8caa']),
                    'D6CDC': (2, ps['d6cdc']), 'CFB': (2, ps['cfb']), 'CAL': (2, ps['cal']), 'CAL_CUR': (2, ps['cal_cur']), 'NOCAREER': (2, 0x18DF2),
                    'CAL_NOREPLAY': (1, lib97.LABELS['cal_noreplay']),
                    'SLOT4': (2, ps['slot4']), 'LIST4': (2, ps['list4']), 'W11F9CC': (2, ps['w11f9cc']),
                    'F846': (2, ps['f846']), 'SAVESEL': (1, ps['savesel']), 'RESTSEL': (1, ps['restsel']),
                    'C3ABB2': (1, ps['c3abb2']), 'NC_T': (1, lib97.LABELS['NC_T']), 'SDX_N': (0, 9),
                    'SEASONPLAYING': (2, s['season']),
                    'BAL': (0, pgroups.BALANCE), 'GAMETYPE': split.sites(p)['GAMETYPE'], 'NSUM': (0, bigtables.loop_bound() if bigtables.ON[0] else 2000)})
    sk = _sack_sites(p)
    adv, adv_calls = _adv_sites(p)
    symbols['C8EA82'] = (1, adv)
    fin = _fin_site(p)                                   # (4.0.5: FINISH SEASON's loop, gp_fin)
    symbols.update({f'CREF{k}': (1, a) for k, a in enumerate(fin['refresh'])})
    symbols.update({'C8E841': (1, fin['sim']), 'C8EC2B': (1, fin['scan']), 'SEASONFIN': (2, fin['seasonfin']),
                    'CAREERFIN': (2, fin['careerfin']), 'DB3E4': (2, fin['db3e4'])})
    cgl, cgl_ptr = _cgl_site(p, ps['d8caa'])
    symbols['CGLC_'] = (1, cgl)
    vtl, vtl_sites = _vtl_sites(p, cgl)
    symbols['VTL_'] = (1, vtl)                # (4.3 VROWS V1b: VerifyTeamLoaded, gp_vrvtl's native path)
    symbols.update({k: (2, sk[k]) for k in ('CURMSG', 'SACKED')})
    symbols.update({'MSG_NORENEW': (0, sk['msg']), 'SHOWCHAIR': (1, sk['show']), 'C3C07C': (1, sk['c3c07c'])})
    symbols.update({f'EUW{i}': (2, a) for i, a in enumerate(sk['euw'])})
    symbols.update({'DA11B': (2, sk['da11b']), 'GETSEASON': (1, sk['getseason']), 'SEASREC': (2, sk['seasrec'])})
    mrec, c39392 = _mrec_site(p)
    symbols['C39392'] = (1, c39392)
    rg3 = _rg3_site(p, c39392)                           # 4.3 REGISTRO (F2): block 3 of cseg_39392
    symbols.update({'RG3_BLK': (1, rg3['blk']), 'RG3_NEXT': (1, rg3['next']), 'RG3_LKF': (2, rg3['lkf']),
                    'A6R': (2, r['A0'] + 24)})
    job, addjob = _job_site(p)
    symbols['ADDJOB'] = (1, addjob)
    symbols.update({k: syms[k] for k in ('GP_CFB', 'GP_LG', 'GP_RST', 'GP_RIT', 'GP_SEL', 'GP_MGR', 'GP_WORLD', 'GP_SLT',
                                         'gp_sack_c', 'gp_forcecfb', 'gp_pwin_c', 'gp_rlines_c', 'GP_RLN', 'GP_RLC', 'GP_RLPOULE', 'GP_REC', 'GP_CMB', 'gp_adv_c', 'GP_ADVWK', 'GP_WK', 'GP_TH', 'GP_RN',
                                         'gp_defer_c', 't2_force', 'gf_step_c', 'gf_drop_c', 'gf_place_c', 'gf_hide_c', 'gp_hrest_c', 'gf_unhide_c', 'gf_anchor_c', 'GP_S3', 'GP_S3B', 'GP_GFT', 'cd_step_c', 'sc_step_c', 'gp_scrow_c', *(('gp_vrmerge', 'gp_vrrec') if 'gp_vrmerge' in syms else ()), 'sc_rlines_c', 'GP_SCT', 'GP_SCFIRST', 'SC_ST', 'SC_TRACE', 'cd_fixload_c', 'gp_scal_c', 'gp_repoint_c', 'gp_fixload_c', 'gp_strmap_c', 'CD_ST', 'GP_CDT', 'GP_CDNM', 'GP_CDD',
                                         'GP_CDFIRST')})
    symbols['CD_MEMBER'] = syms['cd_member_c']
    symbols['GP_CDS1'] = syms['GP_CDS1']
    symbols['GP_CDFORCE'] = syms['GP_CDFORCE']
    symbols['CDFORCE_'] = (0, int(os.environ.get('CD_FORCE') or 0))   # (test builds only)
    symbols['FORCE_ON'] = (0, int(bool(force)))
    import fpad
    import frnd
    hook_on = fpad.on() or frnd.on()                          # (the slot-4 hooks: the port's, shared by the friendlies)
    symbols['PORT_ON'] = (0, int(hook_on))
    if hook_on:                                               # (gp_rec -> GP_PLEG: frstep.c fr_leg, then fpad.c fp_leg)
        symbols['GP_PLEG'] = syms['GP_PLEG']
    import longtable                                          # 4.0 stage titles (table, calendar): the table in area
    stg = longtable.stage_table(lang, b'\0' * 2 + struct.pack('<4HIH', split.ST, split.ST + split.OFF['frozen'],
                                                                  split.ST + split.OFF['grp'], split.MAGIC, 0,
                                                                  split.WEEKS)) if area is not None else None
    cal_site = None
    if stg:
        import dplay
        stg_tab = area.add(stg)
        p.add_ptr(2, stg_tab + 10, 2, dplay._sites(p)[5])     # (the header's career-team pointer)
        d1 = p.le.obj_bytes(1)
        hits = [m.start() + 11 for m in re.finditer(rb'\x66\x83\x46\x16\x08\x8b\x35....\x66\xc7\x46\x04\x01\x00', d1, re.S)]
        assert len(hits) == 2, ('career calendar rows', hits)
        cal_site = hits[:1]                                   # (CareerGameListCommon's league row, cseg_362DE; the
                                                              # second is another row kind: its esi - 56 is a team)
        symbols.update({'STG_TAB': (2, stg_tab), 'SLOTS_': (2, split.sites(p)['SLOTS'])})
        LABELS['STG_TAB'] = (2, stg_tab)
    symbols['STG_ON'] = (0, int(bool(stg)))
    import sacups
    symbols['A6R'] = (2, r['A0'] + 24)      # (the calendar row: gp_scrow (SC_ON) too - a build with supercups and no
                                            # stage tables, the NZ snapshot's, had no A6R: nasm 'A6R not defined')
    symbols.update({'SLOTS_': (2, split.sites(p)['SLOTS']), 'STR_BASE_': (2, sacups.STR_BASE), 'CAR_DIV': (2, _cardiv(p)),
                    'O2_END_': (2, area.end if area is not None else sacups.STR_BASE + 1)})   # (gp_repoint's name search)
    import strmap                                       # 4.2 option C: the release tag, the 4.1 save's EN item
    import trailer
    en41 = [k for k, (n, *_) in enumerate(trailer.INFO.get('EN', [])) if n == strmap.EN41_ITEM]
    symbols.update({'SM_TAG': (0, strmap.TAG_GLOBAL), 'EN41_ON': (0, int(bool(en41)))})
    if en41:
        symbols['EN41_'] = (1, trailer.INFO['en_found'] + en41[0])
    rec_dp = p.get(1, ps['rec'], 1) == b'\xe8'                # dplay's `call dp_rec; nop` there, or the game's mov
    symbols['GP_REC_NEXT'] = (1, tgt(ps['rec'])) if rec_dp else (0, 0)
    after = {}                                              # 4.0 ARG: a stage title's knockout built after its stage
    for _, _, spec in tables:                               # (engine.after_stage: split calls it, pushad / popad)
        for i, name in BUILD_AFTER.get(spec, []):
            assert after.setdefault(name, i) == i, f'build_after {name}: two play-off indices'
    symbols['SP_WEEK'] = (2, split.sites(p)['WEEK'])
    symbols.update({'SP_STO': (0, split.ST), 'SP_MAGIC_': (0, split.MAGIC), 'SP_WEEKS': (0, split.WEEKS)})
                                                            # (SP_STO, not SP_MAGIC: gp_keep pushes SP_MAGIC = the
                                                            # magic value; redefined as the offset, Malta's kept
                                                            # Opening table was refused and its decider never built)
    stubs = ''.join(f'ba_{name}:\n    mov dword [GP_BPI], {i}\n    call gp_lastwk\n'
                    f'    mov [GP_BWEEK], eax\n    jmp gp_defer\n' for name, i in sorted(after.items()))
    stubs += '''gp_lastwk:                              ; 4.0: eax = the week of the league's last played day (split's weeks table in
    movzx eax, byte [SP_WEEK]           ; DIY: ARG's Apertura knockout starts in the gap before the Clausura, not after
    push ecx                            ; its first day - Davide 2026-10-20), else the game's week
    cmp word [DIY + SP_STO], SP_MAGIC_
    jne .x
    movzx ecx, word [DIY + 1C1h]
    jecxz .x
    movzx eax, byte [DIY + SP_WEEKS + ecx - 1]
.x: pop ecx
    ret
'''
                                                            # (deferred to the calendar advance, gp_adv: after_stage
                                                            # runs inside the league's match day, DIY = the league)
    cds = mkseason.cupd_tables() if mkseason.worlds() else []
    assert len(cds) <= 1, 'cupd: one world with a Coppa Italia Serie D'
    symbols['CD_ON'] = (0, int(bool(cds)))
    cd_src = ''
    if cds:                                                   # (cupd.py: CD_TAB, its names)
        world, lfile, tab, nr, nt, cnames, cdt = cds[0]
        import careerworld as cw_
        symbols['W_REC'] = (1, cw_.LABELS['w_rec'])
        long_, short = _name(cnames, lang, 'cup_d')
        rl, rs = (_sadd(area, x) - sacups.STR_BASE if area else 0 for x in (long_, short))
        import rnames
        cd_src = (f'CD_TAB: db {world}, {nr}, {lfile}, 0\n    db ' + ', '.join(str(b) for b in tab)
                  + f'\nCD_NM: dd {rl}, {rs}\nCD_DT: db ' + ', '.join(str(b) for b in cdt)
                  + '\nCD_RN: db ' + ', '.join(str(x) for x in rnames.CD_NAMES) + '\n')
    import supercup                                           # 4.0.5 national supercups (supercup.py: SC_TAB)
    sct = supercup.table(lang, (lambda x: _sadd(area, x) - sacups.STR_BASE) if area else (lambda x: 0)) \
        if mkseason.worlds() else None
    symbols['SC_ON'] = (0, int(bool(sct)))
    symbols['FR_ON'] = (0, int(__import__('frnd').on()))   # (4.3 VROWS: gp_scgl's merge call, GP_FRND builds)
    frnb = None
    if __import__('frnd').on() and area:                      # 4.2 friendlies: the slot-4 contest's names (ko_one's 8
        import frtext                                         # bytes: long, short - STR_BASE-relative, as GP_SCT's +20)
        fl = frtext.LABEL[lang].encode('latin-1')
        LABELS['FR_NAMEB'] = struct.pack('<II', *(_sadd(area, fl) - sacups.STR_BASE for _ in range(2)))
        frnb = LABELS['FR_NAMEB']                            # (4.2.1: gp_fixload_c's K_FR names after a load, GP_FRNM)
        pl = frtext.REC_NAME[lang].encode('latin-1')           # (43-frtitle: the 4-friendlies view's title = the exe's own plural, INLINE 16 B, frview.py FV_PL)
        LABELS['FR_PLB'] = pl.ljust(16, b'\0')[:16]
    scrow_sites = []
    if sct:                                                   # (4.2 supercups-s1: CareerGameListCommon's two cup-row
        d1 = p.le.obj_bytes(1)                                #  `mov word [esi + 4], 0` after `add D3, 16; add D4, 8;
        scrow_sites = [m.start() + 22 for m in re.finditer(   #  mov esi, A5` - gp_scrow)
            rb'\x66\x83\x05.{4}\x10\x66\x83\x05.{4}\x08\x8b\x35' + re.escape(struct.pack('<I', r['A0'] + 20))
            + rb'\x66\xc7\x46\x04\x00\x00', d1, re.S)]
        assert len(scrow_sites) == 2 and all(cgl <= x < cgl + 0x1100 for x in scrow_sites), ('cup rows', scrow_sites, cgl)
    if sct:
        import careerworld as cw_
        symbols['W_REC'] = (1, cw_.LABELS['w_rec'])
        cd_src += 'SC_TAB: db ' + ', '.join(str(b) for b in sct) + '\n'
    if cds:
        a0_ = r['A0']
        pk_ = lambda x: re.escape(struct.pack('<I', x))
        d1c = p.le.obj_bytes(1)
        ms = [m for m in re.finditer(rb'\xa1' + pk_(a0_ + 24) + rb'\x8b\x35(.{4})\x89\x06\x83\x05(.{4})\x04', d1c, re.S)
              if m.group(1) == m.group(2)]
        assert len(ms) == 1 and d1c[ms[0].start() - 19:ms[0].start() - 17] == b'\x66\xa1', ms
        CAL1_SITE[:] = [ms[0].start()]
        symbols.update({'CAL1_LOOP': (1, ms[0].start() - 19), 'D6R': (2, a0_ - 8), 'D7R': (2, a0_ - 4),
                        'A4R': (2, a0_ + 16)})
        cd_src += CUP12 + cds1_src(p, cds[0], rl, rs)
        if sct and not os.environ.get('NO_VC5'):            # 4.0.5: VISUAL. COMPETIZ.'s 5th entry (slot 4; gp_notin)
            vsrc, vsym, VC5_SITES[:] = _vc5(p, r['A0'] + 24)
            va = VC5_ASM
            if os.environ.get('VC5_ALL_FORCE'):             # (test builds only: entries 5 and 6 shown too - the list's
                print('exe: VC5_ALL_FORCE (test build: VISUAL. COMPETIZ. entries 5, 6 shown)')   # eight rows)
                va = nasmcave.sub(va, '.lay:\n', '.lay:\n' + ''.join(
                    f'    mov word [D0R], {k}\n    call VC_CALC\n    mov edi, [A0R]\n    mov word [edi + 4], 0\n'
                    for k in (5, 6)))
            cd_src += va + vsrc
            symbols.update(vsym)
        symbols.update({f'C_S1_{k}': (1, c) for k, c in enumerate(CDS1_CALLS)})
    import cupsf                                              # 4.0.1: the World 2026-27 cups follow promotions
    cfw = [w for w in cupsf.worlds() if cupsf.year(w) >= 2026] if cds else []
    cft = cupsf.table(cfw[-1]) if cfw else None
    if (os.environ.get('S7_NEED_CF') or cds) and gp_s7() and not cft:   # (MC 13/11: a shaped build that must carry the CF code: on by default when a pack has cup_d, S7_NEED_CF=1 forces it - the
        raise RuntimeError('gplay: this shaped build needs CF (a pack has cup_d, or S7_NEED_CF=1) but has no CF table (cf_cap not linked: the CF code is part of '   # winners
                           'the Coppa D block, linked only when a league pack has cup_d: cds=%d, CF worlds=%s)' % (len(cds), cfw))   # scenarios)
    if cft:
        cd_src = nasmcave.sub(cd_src, '    jz .r\n    movzx ecx, byte [esi + 10]\n',
                              '    jz .r\n    call cf_mem\n    cmp eax, 2\n    je .cfd\n    test eax, eax\n'
                              '    sete bl\n    jmp .r\n.cfd:\n    movzx ecx, byte [esi + 10]\n')
        cd_src += CF_ASM + 'CF_DATA: db ' + ', '.join(str(b) for b in cft) + '\n'
        symbols.update({'CF_TABP': syms['CF_TAB'], 'CF_LIST': syms['cf_list_c'], 'CF_MEMBER': syms['cf_member_c'],
                        'CF_CAP': syms['cf_cap_c']})
    import rnames as _rn                                      # (4.2 friendlies: rnames.FR_I only in FRND builds)
    fr_i = _rn.LABELS.get('FR_I')
    if fr_i is not None:
        symbols['FR_I'] = (0, fr_i)
    cd_src += nasmcave.sub(nasmcave.sub(GP_RNAME, 'CD_PART', CD_RNAME if cds else ''), 'FR_PART\n',
                           FR_RNAME + '\n' if fr_i is not None else '')
    if fr_i is not None:                                      # (rnames' RN_FRP: a friendly's title in every world)
        cd_src += GP_RFR.replace('FR_PART\n', FR_RNAME + '\n')
    asm_main = ASM
    if cft:                                                   # (cupsf: every league division's final places)
        asm_main = nasmcave.sub(asm_main, '    call GP_CAP_NEXT\n    pushad\n    mov edx, [A4R]\n    call gp_find\n',
                                '    call GP_CAP_NEXT\n    pushad\n    call cf_cap\n    mov edx, [A4R]\n'
                                '    call gp_find\n')
    symbols['CF_ST_'] = syms['CF_ST']
    symbols['CB_ST_'] = syms['CB_ST']
    asm = (nasmcave.sub(asm_main, 'jmp GP_REC_NEXT', 'jmp GP_REC_NEXT' if rec_dp else 'jmp gp_recmov') + tab_src + '\n'
           + names_lines(tables, area, lang) + '\n' + stubs + cd_src)
    glue = (cend + 15) & ~15
    ct_names = []
    if c_room is not None:
        byptr = _byptr(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gplay.c'))
        asm, ct_names = ct_asm(asm, symbols, syms, (c_room[0], c_room[1], c_end), _c_funcs(obj) - byptr)
        for k in byptr:                              # (MC 585: a GP_BYPTR function is no CT entry - the glue never calls it)
            assert not re.search(rf'\b(call|jmp)[ \t]+{k}\b', asm), f'gplay: the glue calls GP_BYPTR {k}'
    code, fix = nasmcave.assemble(asm, glue, symbols)
    lab = nasmcave.labels(asm, glue, symbols)
    assert glue + len(code) <= limit, ('gplay pages full', hex(glue + len(code)), hex(limit))
    print(f'exe: gplay glue end {glue + len(code):#x} (limit {limit:#x})')
    if c_room is not None:                           # (MC 16/11: the obj1 pages hold only glue, >= GLUE_FLOOR B free in
        free = limit - (glue + len(code))            #  EVERY build - buildrel.sh sums this line up over the 8 exes)
        print(f'exe: gplay glue obj1+{glue:#x}..{glue + len(code):#x}: {free} B free (floor {GLUE_FLOOR}), '
              f'{len(ct_names)} C entries bound (GP_CT)')
        assert free >= GLUE_FLOOR, ('gplay glue: under the floor', free, GLUE_FLOOR)
    p.put(1, glue, code)
    import engine
    for name in after:
        engine.CALL_AT[name] = (1, lab[f'ba_{name}'])         # (split.late binds the stage's callback to it)
    for off, tobj, toff in fix:
        cobj.add_ptr(p, glue + off, tobj, toff)
    if c_room is not None:                           # (x3all: the glue's slots -> their C symbols, placed in the C room)
        BOUND.place(p, {k: symbols[k][:2] for k in ct_names}, (c_room[0], c_room[1], c_end))
        for k in ct_names:
            BOUND.ref(p, 1, lab[f'GPCT_{k}'], k)
    if cds and not os.environ.get('NO_CUP12'):               # InitNewSeason's slot-1 / slot-2 installs -> gp_cup12 (NO_CUP12: test builds)
        d1o = p.le.obj_bytes(1)
        d0 = struct.pack('<I', r['A0'] - 32)
        sites = [i for i in range(len(d1o) - 5) if d1o[i] == 0xE8 and
                 i + 5 + struct.unpack_from('<i', d1o, i + 1)[0] == sacups.SITES['c8b2d3'] and
                 d1o[i - 6:i] == b'\xff\x35' + struct.pack('<I', r['A0'] + 24) and   # (push A6: InitNewSeason's)
                 any(d1o[j:j + 9] == b'\x66\xc7\x05' + d0 + bytes([k, 0]) for j in range(i - 40, i) for k in (1, 2))]
        assert len(sites) == 4, [hex(x) for x in sites]       # (InitNewSeason; ProcessCareerFile's rebuild after a load)
        for site in sites:
            assert p.get(1, site, 1) == b'\xe8', hex(site)
            p.put(1, site + 1, struct.pack('<i', lab['gp_cup12'] - (site + 5)))
        d1v = p.le.obj_bytes(1)                               # VISUAL. COMPETIZ. (cseg_3760C): its slot-1 test
        vc = [m.start() for m in re.finditer(rb'\xa1' + re.escape(struct.pack('<I', ps['d8caa'] + 4)) +
                                             rb'\x0b\xc0\x0f\x85', d1v)]
        assert len(vc) == 2, vc                               # (the first: SquadInit's)
        p.remove(1, vc[1] + 1)
        p.put(1, vc[1], b'\xe8' + struct.pack('<i', lab['gp_vc1'] - (vc[1] + 5)))
        vc2 = [m.start() for m in re.finditer(rb'\xa1' + re.escape(struct.pack('<I', ps['d8caa'] + 8)) +
                                              rb'\x0b\xc0\x0f\x85', d1v) if 0 < m.start() - vc[1] < 0x400]
        assert len(vc2) == 1, vc2                             # (its slot-2 test, after the slot-1 one)
        p.remove(1, vc2[0] + 1)
        p.put(1, vc2[0], b'\xe8' + struct.pack('<i', lab['gp_vc2'] - (vc2[0] + 5)))
        if cft:                                               # 4.0.1: the fixed list's `mov [A6], eax` (5 B, a
            a6 = struct.pack('<I', r['A0'] + 24)              # fixup) -> call cf_a6 (cupsf.py)
            d1o = p.le.obj_bytes(1)
            ms = [m.start() + 5 for m in re.finditer(rb'\x03\xc3\x83\xc0\x07\xa3' + re.escape(a6) + rb'\xc7\x05'
                                                     + re.escape(struct.pack('<I', r['A0'] + 8)), d1o)]
            assert len(ms) == 3 and all(p.get(1, m, 5) == b'\xa3' + a6 for m in ms), ms   # (contest types 0 / 1 / 2:
            for m in ms:                                                                   # cf_a6 acts for our cup ids)
                p.remove(1, m + 1)
                p.put(1, m, b'\xe8' + struct.pack('<i', lab['cf_a6'] - (m + 5)))
        for st in VC5_SITES:                                  # (ViewCompetitionsMenu / ...Retired: `mov [A6], offset
            p.retarget(1, st + 6, 1, lab['VC5_MENU'])         # viewCompetitionsMenu` -> the copy)
            p.put(1, st + 6, struct.pack('<I', lab['VC5_MENU']))
        cal1 = CAL1_SITE[0]                                   # cseg_3563E's `mov eax, A6` (5 B, a fixup) -> call
        p.remove(1, cal1 + 1)
        p.put(1, cal1, b'\xe8' + struct.pack('<i', lab['gp_cal1'] - (cal1 + 5)))
    for site, target in ((cap, 'gp_cap'), (end_site, 'gp_end')) if tables else ():   # (relative calls: no fixups;
        p.put(1, site + 1, struct.pack('<i', lab[target] - (site + 5)))                # none: only pg_season)
    if tables and area is not None:                         # the playable play-offs (chained before dplay's hooks)
        for site, target in ((ps['lend'][0], 'gp_lend'), (ps['lend'][1], 'gp_lend'), (ps['ssim'], 'gp_ssim'),
                             (ps['draw'], 'gp_draw')):
            p.put(1, site + 1, struct.pack('<i', lab[target] - (site + 5)))
        if rec_dp:
            p.put(1, ps['rec'] + 1, struct.pack('<i', lab['gp_rec'] - (ps['rec'] + 5)))
        else:
            p.remove(1, ps['rec'] + 2)                       # mov ax, [dseg_11F9CC] (6 B) -> call gp_rec; nop
            p.put(1, ps['rec'], b'\xe8' + struct.pack('<i', lab['gp_rec'] - (ps['rec'] + 5)) + b'\x90')
        same = symbols['T2_NEXT0'] == symbols['T2_NEXT1']    # (one chain when both reach one target - lp36's
        for k, site in enumerate(t2s):                      # lp_gend: statespec finds a single group-end hook)
            p.put(1, site + 1, struct.pack('<i', lab[f't2_gend{0 if same else k}'] - (site + 5)))
        dpp = lib97.LABELS['NC_DPP']                         # lib97 nc_adv's slot: gp_perm, then dplay's dp_perm
        try:
            nxt = p.target(1, dpp)
            p.remove(1, dpp)
        except (KeyError, IndexError, AssertionError, StopIteration):
            nxt = (1, lab['gp_stc'])
        p.add_ptr(1, dpp, 1, lab['gp_perm'])
        p.add_ptr(1, lab['GP_PNEXT'], *nxt)
        p.add_ptr(1, lib97.LABELS['NC_BYEP'], 1, lab['gp_bye'])   # (bye_find: our contest's byes, its rounds)
        import dplay as _dpx
        if _dpx.s3_c_mask():                                 # (4.2 S3 step 2: dplay's career contest calls the ONE cup rule)
            p.add_ptr(1, _dpx.LABELS['DP_RULEP'][1], *LABELS['S3C_RULE'])
        import rnames
        if 'gp_rname' in lab and rnames.LABELS.get('RN_CDP'):   # (the Coppa D's and the packs' round names)
            p.add_ptr(1, rnames.LABELS['RN_CDP'], 1, lab['gp_rname'])
            if 'GP_CALDP' in lab and rnames.LABELS.get('RN_CALD'):
                p.add_ptr(1, lab['GP_CALDP'], 1, rnames.LABELS['RN_CALD'])
        if 'gp_rfr' in lab and rnames.LABELS.get('RN_FRP'):   # (4.2 FRND: the friendly's empty round name, any world)
            p.add_ptr(1, rnames.LABELS['RN_FRP'], 1, lab['gp_rfr'])
        for a in adv_calls:                                  # (the calendar advance: 'then_build')
            assert p.get(1, a, 5) == p.le.obj_bytes(1)[a:a + 5], f'obj1+{a:#x} already hooked'
            p.put(1, a + 1, struct.pack('<i', lab['gp_adv'] - (a + 5)))
        a = fin['call']                                      # (4.0.5: PlayMatchMenu's `call CareerPlayMatch`)
        assert p.get(1, a, 5) == p.le.obj_bytes(1)[a:a + 5], f'obj1+{a:#x} already hooked'
        p.put(1, a + 1, struct.pack('<i', lab['gp_fin'] - (a + 5)))
        p.retarget(2, cgl_ptr, 1, lab['gp_scgl'])          # (4.0.5: the career menu's fixture list, gp_scgl)
        p.put(2, cgl_ptr, struct.pack('<I', lab['gp_scgl']))
        assert p.get(1, job, 5) == p.le.obj_bytes(1)[job:job + 5], 'the club job offers call is hooked'
        p.put(1, job + 1, struct.pack('<i', lab['gp_job'] - (job + 5)))   # (no job at an off-file / pool club)
        assert p.get(1, mrec, 5) == p.le.obj_bytes(1)[mrec:mrec + 5], 'ManagementRecordMenu call is hooked'
        p.put(1, mrec + 1, struct.pack('<i', lab['gp_mrec'] - (mrec + 5)))   # (REGISTRO GESTIONE: our lines again)
        c = rg3['call']                                      # 4.3 REGISTRO (F2): block 3's `call LOOKUP` (finals97's
        assert bytes(p.get(1, c, 5)) == b'\xe8' + struct.pack('<i', rg3['next'] - (c + 5)), 'block 3 re-hooked'
        p.put(1, c + 1, struct.pack('<i', lab['gp_rg3'] - (c + 5)))   # rec_g3 first) -> gp_rg3, then RG3_NEXT
        assert p.get(1, sk['site'], 5) == p.le.obj_bytes(1)[sk['site']:sk['site'] + 5], 'the season-end call is hooked'
        p.put(1, sk['site'] + 1, struct.pack('<i', lab['gp_sack'] - (sk['site'] + 5)))   # (the reserve: sacked)
    for cs in scrow_sites:                                    # (4.2 supercups-s1: 6 bytes, no address)
        assert bytes(p.get(1, cs, 6)) == b'\x66\xc7\x46\x04\x00\x00'
        p.put(1, cs, b'\xe8' + struct.pack('<i', lab['gp_scrow'] - (cs + 5)) + b'\x90')
    for cs in cal_site or []:                                 # (6 bytes, no address: no fixup)
        assert bytes(p.get(1, cs, 6)) == b'\x66\xc7\x46\x04\x01\x00'
        p.put(1, cs, b'\xe8' + struct.pack('<i', lab['gp_cal'] - (cs + 5)) + b'\x90')
    if symbols['FR_ON'][1] and 'gp_vrrec' in syms and not os.environ.get('VROWS_NOVTL'):   # (4.3 VROWS V1b: CGLC's two VerifyTeamLoaded calls -> gp_vrvtl
                                                              #  (VROWS_NOVTL: the red twin - the int 3 at obj1+0x17064 again),
        for cs in vtl_sites:                                  #  rel32 inside obj1: no fixup)
            assert bytes(p.get(1, cs, 5)) == b'\xe8' + struct.pack('<i', vtl - (cs + 5)), ('VTL site hooked', cs)
            p.put(1, cs + 1, struct.pack('<i', lab['gp_vrvtl'] - (cs + 5)))
        LABELS['VTL_SITES'] = tuple(vtl_sites)
    import uefaq
    if uefaq.LABELS.get('UQ_EPP') and tables:              # a league-phase world: its European play-offs (uefaq.c ep_run)
        p.add_ptr(1, uefaq.LABELS['UQ_EPP'], 1, lab['GP_EPT'])
    assert struct.unpack('<I', p.get(*syms['RS_STATE_SIZE'], 4))[0] == RS_SIZE   # (the engine block's 'RS')
    import ripool
    assert struct.unpack('<I', p.get(*syms['RI_STATE_SIZE'], 4))[0] == ripool.RI_SIZE   # (the engine block's 'RI')
    kolay = dict(zip(('st_ko', 'size', 'slot', 'ntie', 'tw', 'tl', 'team', 'n'),
                     struct.unpack('<8I', p.get(*syms['GP_KOLAY'], 32))))   # (4.0's gp_build glue: GP_ST.ko[0])
    LABELS.update(CAL=(2, ps['cal']), CAL_CUR=(2, ps['cal_cur']))   # (4.0.6 ctview: the career calendar's week)
    LABELS['csyms'] = dict(syms)                       # (every C symbol: tools/hosttest's ITALIAN.syms.json)
    LABELS.pop('X3ALL', None)
    LABELS.pop('X3ALL_CT', None)
    if c_room is not None:                             # (bound_check: the room; the harness: each slot and its C symbol)
        LABELS['X3ALL'] = {'room': (c_room[0], c_room[1], c_end), 'limit': c_room[2],
                           'ct': {k: ((1, lab[f'GPCT_{k}']), tuple(symbols[k][:2])) for k in ct_names}}
        LABELS['X3ALL_CT'] = [[lab[f'GPCT_{k}'], symbols[k][1]] for k in ct_names]   # (the harness's x3_check: every
                                                       # GP_CT dword at run time = obj3's base + its C symbol)
    import cobj as _cobj                                # 4.2 (Regia 13/11, perf): gp_repoint_c's slot 2 / 3 candidates
    import careerworld                                  # (+ the career worlds' euro templates W<n>_CC / _CWC / _UEFA:
    cwt = sorted(k for k in careerworld.LABELS if re.fullmatch(r'W\d+_(CC|CWC|UEFA)', k))   # their static long names,
    rps = sacups.SLOT23 + [(1, careerworld.LABELS[k]) for k in cwt]     # UCL in a 2026-27 save - MC 13/11)
    assert 0 < len(rps) <= 64, ('gplay: GP_RPS', len(rps))
    import mkseason                                     # (no silent empty list - MC 13/11: a build with career worlds
    want = sorted(f'W{n}_{k}' for n in mkseason.worlds() for k in ('CC', 'CWC', 'UEFA'))   # has their 3 templates each,
    assert cwt == want, ('gplay: GP_RPS career world templates (careerworld.patch must run first)', cwt, want)   # in GP_RPS
    for i, (o, off) in enumerate(rps):
        _cobj.add_ptr(p, syms['GP_RPS'][1] + 4 * i, o, off, objn=syms['GP_RPS'][0])
    p.put(*syms['GP_RPSN'], struct.pack('<I', len(rps)))
    if frnb:                                            # 4.2.1 (groups-redraw-2): a loaded friendly's names from this
        p.put(*syms['GP_FRNM'], frnb)                   # exe (gp_fixload_c, K_FR); none: GP_FRNM[0] = 0, left alone
    print(f'exe: gp_repoint_c candidates GP_RPS: {len(rps)} structs ({len(sacups.SLOT23)} slot chain, worlds {cwt})')
    LABELS.update(lab, GP_USRP=syms['GP_USRP'], GP_TOPW=top_w, GP_TOPR=top_r, CD_ST=syms['CD_ST'], SC_ST=syms['SC_ST'], SC_TRACE=syms['SC_TRACE'], CF_ST=syms['CF_ST'], CB_ST=syms['CB_ST'], CN_ST=syms['CN_ST'], SEC_BQ=syms['SEC_BQ'], GP_GS=syms['GP_GS'], GP_KOLAY=kolay, GP_IN=syms['GP_IN'], GP_OUT=syms['GP_OUT'], GP_ST=syms['GP_ST'], GP_LOG=syms['GP_LOG'], layout=lay, pg_season=syms['pg_season'], pg_place=syms['pg_place'], rs_season=syms['rs_season'], gp_stage=syms['gp_stage'], gp_overall=syms['gp_overall'], F1_ST=syms['F1_ST'], f1_capture=syms['f1_capture'], f1_valid=syms['f1_valid'], f1_auto=syms['f1_auto'], f1_build=syms['f1_build'], ap_mask=syms['ap_mask'], ap_next=syms['ap_next'], ap_label=syms['ap_label'], ap_build=syms['ap_build'], CAREERTEAM=(2, ct), SEASONPLAYING=(2, s['season']), gp_stitle_c=syms['gp_stitle_c'], gp_hplan_c=syms['gp_hplan_c'], gp_hlabel_c=syms['gp_hlabel_c'], GP_HP=syms['GP_HP'], GP_HGP=syms['GP_HGP'], GP_HG=syms['GP_HG'], GP_HV=syms['GP_HV'], GP_HF=syms['GP_HF'], GP_HL=syms['GP_HL'], GP_HON=syms['GP_HON'], GP_OV_ORD=syms['GP_OV_ORD'], GP_OV_ROWS=syms['GP_OV_ROWS'], GP_OV_N=syms['GP_OV_N'], GP_OV_ANNUAL=syms['GP_OV_ANNUAL'], GP_SS=syms['GP_SSB'], GP_SHB=syms['GP_SHB'], CFB=(2, ps['cfb']), PR_STATE=syms['PR_STATE'],
                  RS_STATE=syms['RS_STATE'], ri_season=syms['ri_season'], ri_apply=syms['ri_apply'],
                  ri_cache=syms['ri_cache'], RI_STATE=syms['RI_STATE'], RI_MGR=syms['RI_MGR'],
                  RI_RULE=syms['RI_RULE'], cd_season=syms['cd_season'],
                  gp_wn_c=syms['gp_wn_c'], sc_wline_c=syms['sc_wline_c'], GP_WNSRC=syms['GP_WNSRC'], GP_WNFILE=syms['GP_WNFILE'], GP_SEAS=syms['GP_SEAS'],   # (winners.py)
                  WN_ST=syms['WN_ST'], GP_MGR=syms['GP_MGR'])
    if c_room is not None:                             # (x3all: every C function exported in LABELS -> its obj1
        for k in ct_names:                             #  thunk, what other modules' code calls; generated: the
            if isinstance(LABELS.get(k), tuple) and tuple(LABELS[k][:2]) == tuple(syms[k][:2]):   # table's own set.
                LABELS[k] = (1, lab[f'gpx_{k}'])       #  The C address: LABELS['csyms'][name])
    LABELS.update({k: syms[k] for k in ('GP_LRBLK',) if k in syms})   # (GPLAY_FORCE test builds: link_lrblk)
    LABELS.update({k: syms[k] for k in ('GP_RIPOOL', 'GP_CDSTR', 'GP_S7SNAP', 'GP_GEOCH', 'GP_CDKN') if k in syms})
    if fpad.on() or __import__('frnd').on():                  # (fpad.py / frnd.py link fpad.c / frstep.c to these)
        LABELS.update({k: syms[k] for k in ('GP_PAPI', 'GP_PSTEP', 'GP_PDONE', 'GP_PLEG', 'GP_PSEAS', 'GP_PNAMES', 'GP_WK', 'GP_PMID', 'GP_SCT',
                                            'GP_SEAS', 'GP_K')})
        LABELS.update({k: syms[k] for k in ('GP_PNEED', 'GP_PLEND', 'GP_PEND', 'GP_PRLINE') if k in syms})   # (fpml.c's hooks: only when the port is linked)
        LABELS.update({k: syms[k] for k in ('GP_PROW', 'GP_PVROWS', 'fr_vrows', 'GP_VRNEXT_FR', 'GP_FRTURNS', 'GP_VRN', 'GP_VRX', 'VR_TEAM', 'VR_FP', 'gp_vrrec', 'VRS') if k in syms})   # (4.2 friendlies: gp_scrow_c's hook)
        LABELS.update({k: symbols[k] for k in ('D1R', 'A1R', 'A2R', 'CAL_CUR')}, GP_CFLAGS=gp_cflags)
        LABELS['SC_ON'] = bool(sct)   # (GP_S7: s7swap.py points them at s7ri.c's s7ri_pool / s7ri_cdstr)
    LABELS.update({k: symbols[k] for k in ('VC_VIEW', 'VC_CALC', 'SLOT4') if k in symbols})   # (4.0.6 P3: ctview's rounds
                                                                                                # menu; 4.3 frview: SLOT4)
    assert struct.unpack('<I', p.get(*syms['WN_SIZE'], 4))[0] == WN_SIZE   # (the engine block's 'WN')
    assert struct.unpack('<I', p.get(*syms['F1_SIZE'], 4))[0] == F1_SIZE   # (the engine block's 'F1')
    if cds:
        assert struct.unpack('<I', p.get(*syms['CD_STSZ'], 4))[0] == CD_SIZE   # (the engine block's 'CD')
    print(f"exe: knockout play-offs (gplay): {len(tables)} countries, C obj{1 if c_room is None else c_room[0]}+{at if c_room is None else c_room[1]:#x}..{c_end:#x}, glue ..{glue + len(code):#x}, "
          f"GP_IN obj2+{syms['GP_IN'][1]:#x}, state GP_ST obj2+{syms['GP_ST'][1]:#x} ({lay['ST_SIZE']} B), "
          f"log obj2+{syms['GP_LOG'][1]:#x}, .bss {bss:#x}")
    if 'GP_EXT' in syms:                        # (S7, shaped builds: the season-end swap builder's input)
        LABELS['GP_EXT'], LABELS['S7X'] = syms['GP_EXT'], syms['S7X']
        print(f"exe: S7 GP_EXT obj2+{syms['GP_EXT'][1]:#x} (GP_S7=1: cross-struct play-off destinations listed), "
              f"S7X obj2+{syms['S7X'][1]:#x} (the structs' crossing snapshots)")
    return glue + len(code)
