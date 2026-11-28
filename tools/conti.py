"""The other confederations' club cups of World 2026-27 (conti.c's data and glue). See notes/continental-cups.md.

Data: internal/conti/<conf>.format.json (package 6: rounds, draws, routes, names) + <conf>.access.json (data: the
access lists per association pack key, the ranking, the season-1 entrants), merged by cup key.

    spec, assocs, cups = conti.load(['conmebol'])          # spec bytes for CT_SPEC, association keys, cup keys
    python3 tools/conti.py --test [conf ...]               # conti.c natively (ctypes) on a synthetic world
"""
import json
import os
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(os.path.dirname(ROOT), '..', '..', 'internal', 'conti')
if not os.path.isdir(DATA):
    DATA = os.path.expanduser('~/swos-mod/internal/conti')

RB = 24
OUT, CHAMP = 0xFF, 0xFE
K = {'ko': 0, 'groups': 1, 'league_stage': 1}   # (a league stage: simulated as groups, one region a group)
DRAW = {'order': 0, 'pots2': 1, 'same_assoc_pairs': 2, 'seeded_1v2': 3, 'bracket': 4, 'groups': 5, 'fixed': 6, 'slot': 7,
        'fixed_by_place': 8}
ASSOC = {'allow': 0, 'any': 0, 'no': 1, 'no_unless_via': 2, 'allow_if_via': 2,
         'max_2': 3,                     # (4.2 P7: 'max_2' at most 2 of an association a group, CAF art. 17 - ED_S editions)
         'fewest': 4}                    # (4.2 AFC mode: "same_assoc": "no" + "unavoidable": "fewest" - conti.h A_MIN)
# 4.2 AFC mode: each AFC association's region (fact; per_region group draws, and the ACLE league stage's areg for
# associations its _league file does not list). Source: AFC Competitions Regulations 2026/27 (ACL Elite art. 7.1.4.1,
# ACL Two art. 8.1.3 - the West / East zones) and the AFC member associations by regional federation: West = WAFF +
# CAFA + SAFF (India West), East = EAFF + AFF. 'outside' (guest) clubs: their association's sub-federation. Codes:
# FIFA's, plus the Mod's own keys (lower case: the world's associations; INA / IDN both Indonesia in the guests).
AFC_REGION = {a: 0 for a in ('BHR IRQ JOR KUW LBN OMA PLE QAT KSA SYR UAE YEM '      # WAFF
                             'AFG IRN KGZ TJK TKM UZB '                              # CAFA
                             'BAN BHU IND MDV NEP PAK SRI').split()}                 # SAFF
AFC_REGION.update({a: 1 for a in ('CHN TPE GUM HKG JPN PRK KOR MAC MNG NMI '         # EAFF
                                  'AUS BRU CAM IDN INA LAO MAS MYA PHI SGP THA TLS VIE').split()})   # AFF
LEVEL = {'pens': 0, 'et_pens': 1, 'away_pens': 2, 'away_et_pens': 3}   # (3, 4.0.2: CONCACAF - away goals, then
AWAY = ('away_pens', 'away_et_pens')                                     # extra time, then penalties)


def level(rd):
    """A round's level: 'away_pens' with "extra_time": true in the data is 'away_et_pens' (4.0.2; the data keeps
    'away_pens' so older code reading the shared internal/conti files plays it as before)."""
    lv = rd.get('level', 'pens')
    return 'away_et_pens' if lv == 'away_pens' and rd.get('extra_time') else lv
CODE = {'cup': 1, 'next': 0x40, 'ap': 0x41, 'cl': 0x42}
ALIAS = {'r1': 'first', 'playoffs': 'po'}   # (access files' round names -> the format's)


FIXES = {('conmebol', 'rec'): {'month': 2, 'level': 'et_pens'},   # 4.0.6: the real editions (Recopa 2026: February,
         ('caf', 'sc'): {'month': 10}}  # extra time then pens; CAF Super Cup 2025: October) - the data's month 8 / 9
                                        # and 'pens' kept for older branches: internal/ is read live


def _read(conf, kind):
    p = os.path.join(DATA, f'{conf}.{kind}.json')
    if not os.path.exists(p):
        return None
    d = json.load(open(p))
    if kind == 'format':
        for c in d.get('cups', []):
            c['rounds'][0].update(FIXES.get((conf, c.get('key'))) or {})
    if conf == 'fifa':
        _ic_split(d, kind)
    return d


def _ic_split(d, kind):
    """4.0.6: the Intercontinental's second round as two rounds, each in its real month (2026: the African-Asian-
    Pacific Cup 19 Sep, the Derby of the Americas 9 Dec, after the Libertadores final): r2a (the CAF holder v the r1
    winner, slots 1-2, month 9, its winner straight to the Challenger Cup) and r2b (the Libertadores v the CONCACAF
    holders, slots 3-4, month 12: then the Challenger Cup and the final, in round order). internal/conti keeps one r2
    (older branches read it live and have no 'winners' route)."""
    for c in d.get('cups', []):
        if c.get('key') != 'ic':
            continue
        if kind == 'format':
            rs = c['rounds']
            j = next((i for i, r in enumerate(rs) if r['key'] == 'r2'), None)
            if j is None:
                continue
            r2, tn = rs[j], rs[j].get('tie_names') or {}
            a = dict(r2, key='r2a', month=9, winners='playoff', ties=r2['ties'][:1])
            b = dict(r2, key='r2b', month=12, host='neutral', ties=r2['ties'][1:])
            for x, t in ((a, tn.get('aap')), (b, tn.get('americas'))):
                x.pop('tie_names', None)
                if t:
                    x['names'] = {lg: [t[lg], r2['names'][lg][1]] for lg in t}
            rs[j:j + 1] = [a, b]
        else:
            h = (c.get('access') or {}).get('holders') or {}
            for k, rk in h.items():
                if rk == 'r2':
                    h[k] = 'r2b' if k in ('lib', 'ccc') else 'r2a'
            for side in (c.get('rotation') or {}).values():
                if 'r2' in side:
                    side['r2a'] = side.pop('r2')


def per_region(rd):
    """4.2 AFC mode: a group round drawn per region (draw.per_region + its 'regions' {west: 'A-D', east: 'E-H'}): the
    first half of the groups West, the rest East (conti.c areg 0 / 1). per_region with no 'regions' (the Challenge
    League's 5 groups): not split - the data does not say which groups are whose."""
    d = rd.get('draw') or {}
    if rd['kind'] != 'groups' or not isinstance(d, dict) or not d.get('per_region') or not d.get('regions'):
        return False
    g, rg = rd['groups'], d['regions']
    h = g // 2
    want = {'west': f'A-{chr(64 + h)}', 'east': f'{chr(65 + h)}-{chr(64 + g)}'}
    assert g % 2 == 0 and {k.lower(): v for k, v in rg.items()} == want, ('conti: per_region regions', rd.get('key'), rg, want)
    return True


def _draw(rd):
    """(draw byte, association rule byte) of a round's 'draw' value."""
    d = rd.get('draw')
    if rd['kind'] in ('groups', 'league_stage'):
        rule = ASSOC.get((d or {}).get('same_assoc', 'no'), 1)
        if (d or {}).get('unavoidable') == 'fewest':   # (4.2 AFC mode: the fewest of an association a group)
            assert rule == ASSOC['no'], ('conti: "unavoidable": "fewest" needs "same_assoc": "no"', rd.get('key'))
            rule = ASSOC['fewest']
        return DRAW['groups'], rule
    if isinstance(d, dict) and d.get('kind') == 'fixed_by_place':
        return DRAW['fixed_by_place'], 0
    if isinstance(d, str):
        return DRAW.get(d, DRAW['order']) if d != 'fixed' else DRAW['order'], 0
    if not d:
        return DRAW['order'], 0
    kind = d.get('kind')
    rule = ASSOC.get(d.get('same_assoc', 'allow'), 0)
    if kind == 'same_assoc_pairs':
        return DRAW['same_assoc_pairs'], 0
    if kind == 'seeded_1v2':
        return DRAW['seeded_1v2'], rule
    if kind == 'fixed' and d.get('ties'):
        return DRAW['fixed'], 0
    if kind in ('bracket',):
        return DRAW['bracket'], 0
    if d.get('pots') == 2 or kind in ('pots2',):
        return DRAW['pots2'], rule
    return DRAW['order'], rule


def main_round(c, size=None):
    """The round a career club plays as the game's own contest (slot 3): the biggest group stage (OFC: the groups, not
    the qualifying group), else the first knockout round whose clubs are a power of two of the rounds left (CONCACAF:
    the round of 16, its first round of 22 a tie before it; size: load()'s round sizes, else FIELDS)."""
    _norm(c)
    lg = ('groups', 'league_stage') if os.environ.get('CONTI_LEAGUE_PLAYED') else ('groups',)   # (the played league
    g = [(r['groups'] * r['size'], -j, j) for j, r in enumerate(c['rounds']) if r['kind'] in lg   # stage: WIP)
         and not r.get('best') and not any(str(t).endswith('_best') for t in (r.get('out') or {}).values())]
    # (a group stage whose best runners-up go on: not the game's contest, simulated - the ACGL from its quarters)
    if g:
        return max(g)[2]
    size = size or next((v[0] for (cf, ck), v in FIELDS.items() if ck == c['key']), None)
    n = len(c['rounds'])
    if size:
        for j in range(n):                              # (a knockout round only: ACLE's league stage of 32 is not)
            if c['rounds'][j]['kind'] == 'ko' and size[j] == 2 ** (n - j):
                return j
    return 0


S1_HOLD = {}                            # (conf, cup key) -> the 2027 edition's winner (word, association, strength)
S1_ED = {}                              # 4.0.6 B2: (conf, cup key) -> {'main': [main-round words, drawn], 'later':
                                        # [(round, word, slot)] (clubs entering after the main round)} - season1_native
S1_BLOCK = [b'']                        # its bytes for the exe (load(); s1_patch)
S1_OLD = [b'', b'']                     # 4.1.1: the 4.1 build's season-1 main-round lists ('S1', 0 entries) + its 2027 winners
S1_OLD_FULL = [b'']                     # (season1_old: the whole 4.1 block, for its sha1)
RANK_B = [b'']                          # 4.1.1: the ranking table as built (load), u16 count + (word, points)
RANK_OUT = [b'']                        # (patch: the exe's table, its spec without it - d4_patch puts it in obj4)
S1_HB = [b'']                           # (load(): the spec's 2027-winners part, as last built)
S1_OLD_DATA = 'world5tm-403c19'          # 4.1.1: the 4.1 release's world data and its season-1 block's sha1s
S1_OLD_SHA = ('47dfa15736f0fa343e4336846a7dcd3e886a09f7',    # (4.1 RC3 f15fe0c, world5tm-403c19: the block and the
              '8f7531eefddcec280cf15699a5742bf735b8da26')    # winners - conti-clash/411/s1old_cmp.py)
# 4.3 (MC 27/11): the obj4 blocks old saves read are FROZEN as shipped since REL411 (4.1.1): REL411, REL412c, REL42
# and REL43g11 carry the same bytes. CT_S1R0 / CT_S1H0 = the 4.1 build's season-1 lists + 2027 winners that a 4.1
# season-1 save (no ED_R) replays from; CT_RK = the ranking that parse() reads from obj4 on every run, the replays of
# saved editions included. The season-1 block is rebuilt from the build's world data (season1_old), so on any data but
# 4.1's own (world5tm-403c19) S1_OLD_FULL's sha1 differs - its stripped entries, which never reach the exe - while the
# shipped bytes must not move. RULE: an intentional change to any frozen block = a new edition id + an old-save twin,
# never an edit in place (and a new pin here with its reason).
S1_FROZEN = {'CT_RK': '0aca993a3713b8af9180bfe0d533c1b59b1f0590',      # (706 B)
             'CT_S1R0': '3da4b6d461c83a5dce1434de39601cc180a816f4',    # (376 B: 'S1', 0 entries, the main-round lists)
             'CT_S1H0': '8f7531eefddcec280cf15699a5742bf735b8da26'}    # (96 B: the 2027 winners = S1_OLD_SHA[1])


def s1_frozen(sym, data):
    """(4.3) None when data is the shipped bytes of frozen block sym, else why not (d4_patch asserts it on release
    data; tools/hosttest/tests/test_conti_s1frozen.py reads them back from a release dir's exes)"""
    import hashlib
    got = hashlib.sha1(data).hexdigest()
    return None if got == S1_FROZEN[sym] else f'conti: frozen obj4 block {sym} moved ({len(data)} B, sha1 {got}, ' \
        f'shipped since REL411 {S1_FROZEN[sym]}): an intended change needs a new edition id + an old-save twin'


def s1_frozen_on():
    """(4.3) the freeze applies: the World 2026-27 release data (SEASON_PACKS world5tm-*), no test guests, every
    confederation (CONTI_CONFS unset), the 4.1 block built (CONTI_S1 1)"""
    sp = os.environ.get('SEASON_PACKS', '')
    return ('world5tm-' in sp and not (os.environ.get('GUESTS_DATA') or os.environ.get('CONTI_GUEST'))
            and not os.environ.get('CONTI_CONFS') and os.environ.get('CONTI_S1', '1') == '1')


S1_SEED = 0x20270801                    # (the season-1 edition's fixed seed: every new career plays the same one, its
                                        # career club's games aside - an old season-1 save rebuilds it the same way)


def _prices(words):
    """{team word: the sum of its 16 players' prices} from the World 2026-27 packs (the season end's strength,
    conti.c rstr(), on the starting squads)."""
    import mkseason
    out = {}
    for pk in mkseason.packs():
        if not pk.meta.get('id', '').startswith('world-2026-27-'):
            continue
        for k, (fl, n) in getattr(pk, 'where', {}).items():
            rows = pk.prows.get(k, [])[:16]
            out[fl | n << 8] = sum(int(r.get('price') or 0) for r in rows)
    return out
FIELDS = {}                             # (conf, cup key) -> (round sizes, outside places, known places): load()'s


def supported(c):
    """The engine plays every round of the cup: knockouts and groups whose places go to a round of the cups."""
    keys = {r['key'] for r in c['rounds']}
    return all(r['kind'] in K for r in c['rounds']) and all(
        ':' in t or t.replace('_best', '') in keys for r in c['rounds'] for t in (r.get('out') or {}).values())


def fields(c, known, outside):
    """A cup's round sizes from the top (final 2, a group stage its own size): -> ([field per round], [outside places per
    round]). known[j] = the places of round j filled by world clubs (access, holders, losers of another cup);
    outside = the access file's 'outside' ({round key: count} or 'rest'): places of associations / cups not in the
    world, filled by the confederation's world associations' next clubs (declared). 'rest' fills what the sizes leave:
    above a group stage its gap, else the lowest round (data can give exact counts instead)."""
    rounds = c['rounds']
    n = len(rounds)
    key = {r['key']: j for j, r in enumerate(rounds)}
    rk_ = lambda rk: rk if rk in key else ALIAS.get(rk, rk)
    out = [0] * n
    if isinstance(outside, dict):
        for rk, k in outside.items():
            out[key[rk_(rk)]] = k
    feed = [0] * n                                      # (a group stage's places into a later round of the cup)
    best = {}
    for r in rounds:
        if r['kind'] in ('groups', 'league_stage'):
            for q, t in (r.get('out') or {}).items():
                if ':' not in t and str(r.get('best')) != str(q):
                    feed[key[t]] += r['groups'] * len(_places(q))
                elif ':' not in t:
                    best[key[t]] = r['groups']
    nties = lambda r: len(r['ties']) if isinstance(r.get('ties'), list) else r.get('ties')
    for r in rounds:                                    # (4.0.6 a round whose winners go elsewhere, 'winners': its
        if r.get('winners'):                            # ties' winners into that round, its own size from its ties)
            feed[key[r['winners']]] += nties(r)
    field = [0] * n
    for j in range(n - 1, -1, -1):
        r = rounds[j]
        if r['kind'] in ('groups', 'league_stage'):
            field[j] = r.get('clubs') or r['groups'] * r['size']
        elif r.get('winners'):
            field[j] = 2 * nties(r)
        elif j == n - 1:
            field[j] = 2
        else:
            field[j] = 2 * (field[j + 1] - known[j + 1] - out[j + 1] - feed[j + 1])
        if j in best:                                   # (the best runners-up: the places left, at most a group's)
            feed[j] += min(best[j], max(0, field[j] - known[j] - out[j] - feed[j]))
        if j < n - 1 and r['kind'] in ('groups', 'league_stage'):
            gap = field[j + 1] - known[j + 1] - out[j + 1] - feed[j + 1]
            if gap and outside == 'rest':
                out[j + 1] += gap
            elif gap:
                print(f"conti: {c['key']}:{rounds[j + 1]['key']} {gap} places left by the sizes")
    if outside == 'rest':
        out[0] += field[0] - known[0] - out[0] - feed[0]
    return field, out


def _norm(c):
    """A league stage as groups: its regions as groups of size clubs, one round (each pair once: the real 8 matches a
    club, declared), its 'out' ranges ('1-8') kept for the top-n routing."""
    for r in c['rounds']:
        for q, t in list((r.get('out') or {}).items()):  # ('qf_best': only that place's best clubs across the groups,
            if t.endswith('_best'):                      # as many as the next round has places left: ACGL's 3 best 2nds)
                r['out'][q] = t[:-5]
                r['best'] = int(q)
        if r['kind'] == 'league_stage':
            r.setdefault('groups', r.get('regions') or 2)
            r.setdefault('size', 16)
            r.setdefault('rounds', 1)
    return c


def _places(key):
    """'3' -> [3]; '1-8' -> [1..8]."""
    a, _, b = str(key).partition('-')
    return list(range(int(a), int(b or a) + 1))


IC_KEYS = {'cafcl': ('caf', 'cl')}       # (the Intercontinental's access file: holders by cup key)


def ic_worlds():
    """4.2 (backlog-42 row 154, one owner per competition per world): the career worlds whose Intercontinental conti
    plays - a stepladder cup in the built confederations' data, the worlds of the World 2026-27 packs (_world_maps'
    rule). sacups' int_step / int4_step do not run there."""
    if not any(c.get('stepladder') for conf in ready() for c in (_read(conf, 'format') or {}).get('cups', [])):
        return set()
    import mkseason
    return {n for n, pks in mkseason.worlds().items()
            if any(pk.meta.get('id', '').startswith('world-2026-27-') for pk in pks)}


def _cup_index(index, key):
    if key in IC_KEYS and IC_KEYS[key] in index:
        return index[IC_KEYS[key]]
    hits = [i for (cf, ck), i in index.items() if ck == key]
    return hits[0] if len(hits) == 1 else None


def _ic_holders(a, entries):
    """The Intercontinental's places: [(holder's cup key, round, slot, parity flag)]. Slots order the stepladder's
    fixed ties (draw 'slot'): r1 both 1 (its winner keeps 1), the African-Asian-Pacific tie = slots 1, 2, the
    Derby of the Americas = 3, 4, the final: the play-off winner v the UEFA holder (5). The AFC / CAF rotation:
    even editions as the access file's holders, odd ones its 'rotation'.odd (0x40 even only, 0x20 odd only)."""
    rot = a.get('rotation') or {}
    rotated = {k for side in rot.values() for ks in side.values() for k in ks}
    out = []
    for par, flag in (('even', 0x40), ('odd', 0x20)):
        for rk, keys in (rot.get(par) or {}).items():
            for k in keys:
                out.append((k, rk, 1 if rk == 'r1' else 2, flag))
    slots = {'lib': 3, 'ccc': 4, 'uefa:cl': 5}
    for k, rk in entries.items():
        if k not in rotated:
            out.append((k, rk, slots.get(k, 2), 0))
    return out


def ranking(ac, words):
    """{team word: points} of an access file's club ranking (CONMEBOL's: 'assoc/club': {'rank', 'points'}), the
    world's clubs only; points rounded, at least 1 (0 = unranked in conti.c), at most 0xFFFF. 4.1.1: before it the
    keys never matched the words' (assoc, club) and the table was empty - conti.c ranks by it from ED_R editions on."""
    out = {}
    for k, v in ((ac or {}).get('ranking') or {}).items():
        key = tuple(k.split('/', 1)) if '/' in k else k
        if words and key in words:
            pt = v.get('points', 0) if isinstance(v, dict) else v
            out[words[key]] = max(1, min(int(round(pt)), 0xFFFF))
    return out


def load(confs, files=None, words=None, s1=None, rank_out=False):
    """-> (spec bytes, [association pack keys], [(conf, cup key)]). files: {association key: its league team file}
    (the game's build; the tests: 100 + index), words: {club key: team word} (the ranking's clubs)."""
    cups, assocs = [], []
    for conf in confs:
        fm, ac = _read(conf, 'format'), _read(conf, 'access')
        assert fm, f'{conf}: no format file'
        acc = {c['key']: c for c in (ac or {}).get('cups', [])}
        for c in fm['cups']:
            _norm(c)
            if not supported(c):
                print(f"conti: {conf}:{c['key']} not built (a round kind / route the engine lacks)")
                continue
            cups.append((conf, c, acc.get(c['key'], {})))
            for a in acc.get(c['key'], {}).get('access', {}):
                if a not in ('holders', 'from', 'outside') and a not in assocs:
                    assocs.append(a)
    import guests as gmod
    gl, gin = [], {}                                    # the guests: (word, association index, strength)
    for conf in confs:
        g = gmod.load(conf)
        for i, c in enumerate((g or {}).get('clubs', [])):
            ak = 'g:' + c['assoc']
            if ak not in assocs:
                assocs.append(ak)
            rec = gmod.record(conf, i, c, 0)
            gin[(conf, c['key'])] = len(gl)
            gl.append((gmod.FILES[conf] | i << 8, assocs.index(ak), sum(rec[76 + 38 * j + 32] for j in range(16))))
    gs1 = {conf: (gmod.load(conf) or {}).get('season1', {}) for conf in confs}
    index = {(conf, c['key']): i for i, (conf, c, _) in enumerate(cups)}
    xlosers = {}                                        # (an access file's 'from': {'acl2:pre_losers': 'groups'}: that
    for conf, c, a in cups:                             # round's losers into this cup's round, as a format 'losers')
        for src, rk in ((a.get('access') or {}).get('from') or {}).items():
            sc, _, what = src.partition(':')
            if what.endswith('_losers'):
                xlosers[(conf, sc, what[:-7])] = f"{c['key']}:{rk}"
    for conf, c, a in cups:                             # (the short group stages: a 'clubs' count below the groups')
        for rk, n in (a.get('clubs') or {}).items():
            for r in c['rounds']:
                if r['key'] == rk:
                    r['clubs'] = n
    rkey = {i: {r['key']: j for j, r in enumerate(c['rounds'])} for i, (_, c, _) in enumerate(cups)}

    def target(conf, ci, s):
        """'r16' / 'sud:po' / 'sud:groups' -> cup << 4 | round."""
        if ':' in s:
            ck, rk = s.split(':')
            cj = index[(conf, ck)]
            return cj << 4 | rkey[cj][rk]
        return ci << 4 | rkey[ci][s]

    body = b''
    gids = []
    access, holders = [], []
    incoming = {}                                       # (cup, round) -> places from another cup's losers
    for ci, (conf, c, a) in enumerate(cups):
        rounds = c['rounds']
        known = [incoming.get((ci, j), 0) for j in range(len(rounds))]
        for ak, entries in (a.get('access') or {}).items():
            if ak == 'holders':
                for rk in entries.values():
                    known[rkey[ci][rk]] += 1
            elif ak not in ('from', 'outside'):
                for rk, _ in entries:
                    known[rkey[ci][ALIAS.get(rk, rk) if rk not in rkey[ci] else rk]] += 1
        gr = gs1.get(conf, {}).get(c['key']) or {}     # the guests' real places: they ARE the outside places
        for rk, keys in gr.items():
            known[rkey[ci][rk if rk in rkey[ci] else ALIAS.get(rk, rk)]] += len([k for k in keys if (conf, k) in gin])
        size, outside = fields(c, known, None if gr else (a.get('access') or {}).get('outside'))
        for j, r in enumerate(rounds):                  # (data's lists must close the sizes: a report, not a guess)
            feed = sum(rr['groups'] * len(_places(q)) for rr in rounds if rr['kind'] in ('groups', 'league_stage')
                       for q, t in (rr.get('out') or {}).items() if t == r['key'] and str(rr.get('best')) != str(q))
            win = size[j - 1] // 2 if j and rounds[j - 1]['kind'] == 'ko' else 0
            have = known[j] + outside[j] + feed + win
            for rr in rounds:                           # (the best runners-up: the places left, at most a group's)
                if rr.get('best') and rr['out'].get(str(rr['best'])) == r['key']:
                    have += min(rr['groups'], max(0, size[j] - have))
            if gr and have != size[j]:
                print(f"conti: {conf}:{c['key']}:{r['key']} {have} clubs for {size[j]} places (data's lists)")
        FIELDS[(conf, c['key'])] = size, outside, known
        for r in rounds:                                # (a group place into another cup's round)
            for t in (r.get('out') or {}).values() if r['kind'] in ('groups', 'league_stage') else ():
                if ':' in t and (conf, t.split(':')[0]) in index:
                    cj = index[(conf, t.split(':')[0])]
                    incoming[(cj, rkey[cj][t.split(':')[1]])] = incoming.get((cj, rkey[cj][t.split(':')[1]]), 0) + r['groups']
        lmap = dict(c.get('losers') or {})
        lmap.update({k[2]: v for k, v in xlosers.items() if k[:2] == (conf, c['key'])})
        for rk, t in lmap.items():
            if ':' in t:
                ck, tr = t.split(':')
                if (conf, ck) in index:
                    cj = index[(conf, ck)]
                    incoming[(cj, rkey[cj][tr])] = incoming.get((cj, rkey[cj][tr]), 0) + size[rkey[ci][rk]] // 2
        out = b''
        for j, rd in enumerate(rounds):
            dr, rule = _draw(rd)
            b = bytearray(RB)
            b[0] = K[rd['kind']]
            b[1] = rd.get('legs', 2 if rd['kind'] == 'ko' else 0)
            b[2] = LEVEL.get(level(rd), 0)
            b[3] = 1 if rd.get('host') in ('neutral', 'centralised') else 0
            b[4], b[5] = dr, rule
            if c.get('stepladder'):                     # (the Intercontinental: each club in its slot)
                b[4] = DRAW['slot']
            if rd['kind'] in ('groups', 'league_stage'):
                b[6], b[7], b[8] = rd['groups'], rd['size'], rd.get('rounds', 2)
                dd = rd.get('draw') or {}
                b[16] = (1 if dd.get('holder') else 0) | (2 if per_region(rd) else 0)   # (4.2 AFC mode: bit 1)
            b[9] = rd.get('month') or (rd.get('months') or [8])[0]
            b[17] = 1 if j == main_round(c, size) and not c.get('stepladder') else 0   # (the Intercontinental: no
                                                # contest of its own, every game a tie; its final as 'main' loaded
                                                # ct_structs past the end: the trap after the Challenger Cup)
            b[18] = min(size[j], 255)                   # (the round's places: byes when the world cannot fill it)
            b[10] = CHAMP if j == len(rounds) - 1 else (ci << 4 | (j + 1))
            if rd.get('winners'):                       # (4.0.6: the winners to a later round - the Intercontinental's
                b[10] = target(conf, ci, rd['winners'])  # r2a past r2b to the Challenger Cup)
            b[11] = OUT
            for q in range(4):
                b[12 + q] = OUT
            if rd['kind'] in ('groups', 'league_stage'):
                b[10] = OUT
                for q, t in (rd.get('out') or {}).items():
                    ps = _places(q)
                    if len(ps) > 1:                     # (a range: the top n into one round)
                        assert ps[0] == 1, (c['key'], q)
                        b[19], b[20] = len(ps), target(conf, ci, t)
                    else:
                        b[12 + ps[0] - 1] = target(conf, ci, t)
                if rd.get('best'):                      # (the best of that place: as many as the target has left)
                    tj = rkey[ci][rd['out'][str(rd['best'])]]
                    b[21] = rd['best']
                    b[22] = size[tj] - rd['groups'] * len([q for q in rd['out'] if q != str(rd['best'])]) - known[tj]
            lt = (c.get('losers') or {}).get(rd['key']) or xlosers.get((conf, c['key'], rd['key']))
            if lt:
                b[11] = target(conf, ci, lt)
            if rd.get('clubs'):                         # (a short group stage: no fill to its places)
                b[23] = 1
            out += bytes(b)
        body += bytes((len(rounds), 0, 0, 0)) + out
        gids.append(IDS[ci] if not c.get('stepladder') and ci < len(IDS) else 0)   # the exe's contest of this cup
                                                # (ct_gamein, the group-end hooks). 4.2: a knockout main round too -
                                                # the ACL Elite / Challenge League, the Champions Cup, the Recopa / Super Cups:
                                                # before, gid 0 and ct_gamein refused the game's results (since 4.1)
        if s1 is not None:                              # season 1 (the build): data's real entrants as fixed clubs
            for (cf, ck, rk), ws in s1.items():
                if (cf, ck) != (conf, c['key']):
                    continue
                for w, ak in ws:
                    if ak not in assocs:
                        assocs.append(ak)
                    gin[('s1', w)] = gin.get(('s1', w), len(gl))
                    if gin[('s1', w)] == len(gl):
                        gl.append((w, assocs.index(ak), 1))
                    access.append((0xFE, ci, rkey[ci][rk if rk in rkey[ci] else ALIAS.get(rk, rk)], gin[('s1', w)]))
        for ak, entries in ({} if s1 is not None else (a.get('access') or {})).items():
            if ak == 'holders' and c.get('stepladder'):  # the Intercontinental: the confederations' holders by slot
                for src, rk, slot, par in _ic_holders(a, entries):
                    si = 0xFF if src == 'uefa:cl' else _cup_index(index, src)
                    if si is not None:
                        holders.append((si, ci, rkey[ci][rk] | par, slot))
                continue
            if ak == 'holders':                         # (CAF: a holder qualified through its league keeps that
                own = a.get('holder_rule', 'own_place' if conf == 'caf' else 'extra') == 'own_place'   # one place)
                for src, rk in entries.items():
                    if (conf, src) in index:
                        holders.append((index[(conf, src)], ci, rkey[ci][rk] | (0x80 if own else 0), 0))
                continue
            if ak == 'from':
                continue
            if ak == 'outside':
                continue
            for rk, code in entries:
                rk = ALIAS.get(rk, rk) if rk not in rkey[ci] else rk
                k = CODE[code] if isinstance(code, str) else (0 if code <= 1 else code)
                access.append((assocs.index(ak), ci, rkey[ci][rk], k))
        for rk, keys in (gs1.get(conf, {}).get(c['key']) or {}).items():   # the guests' places (data's real list)
            j = rkey[ci][rk if rk in rkey[ci] else ALIAS.get(rk, rk)]
            for gk in keys:
                if (conf, gk) in gin and len(gin) < 255:
                    access.append((0xFE, ci, j, gin[(conf, gk)]))
        mine = [x for x in (a.get('access') or {}) if x not in ('holders', 'from', 'outside')]
        q = 0
        for j, k in enumerate(outside if s1 is None else ()):                 # the outside places left: the world associations' next clubs
            for _ in range(k):
                access.append((assocs.index(mine[q % len(mine)]), ci, j, CODE['next']))
                q += 1
    force = (0xFF, 0xFF)                                # CONTI_FORCE=<cup>:<round> (test builds only): the
    if os.environ.get('CONTI_FORCE'):                   # career club enters that round at every season end
        fk, fr = os.environ['CONTI_FORCE'].split(':')
        rep = fr.endswith('!')                          # (root fix D, MC 11/11: '!' and plain the same - conti.c
        cross = fr.endswith('+')                        # force_in: the place of an entrant of its association;
        fr = fr.rstrip('!+')                            # '+' (backlog-43 acl_add): a per-region group round, the
        fc = next((i for i, (_, c, _) in enumerate(cups) if c['key'] == fk), None)   # other region's weakest - its
        if fc is not None:                              # half one over: CT_SDRAW_ERR rc 5, the negative case)
            force = (fc, rkey[fc][fr] | (0x80 if rep else 0) | (0x40 if cross else 0))
            print(f'exe: CONTI_FORCE={fk}:{fr} (test build)')
    spec = bytes((len(cups), len(assocs)) + force) + body
    spec += struct.pack('<H', len(access)) + b''.join(bytes(x) for x in access)
    spec += bytes((len(holders),)) + b''.join(bytes(x) for x in holders)     # (src, dst, round | flags, slot)
    # 4.2 ctworld: each association's league team file as a u16, 0xFFFF = no league in this build's world (a guest
    # association, one with no pack; before, a byte: 0 for guests - but TEAM.000 is a real file - and the tests'
    # 100 + index for a missing pack, a phantom that could be a European league's). conti.c AFILE / ct_wassoc
    af = [0xFFFF if a.startswith('g:') else (files.get(a, 0xFFFF) if files else 100 + i) for i, a in enumerate(assocs)]
    assert all(f == 0xFFFF or 0 <= f <= 255 for f in af), ('conti: a team file is 0..255', af)
    spec += struct.pack(f'<{len(af)}H', *af)
    rank = {}
    for conf in confs:
        rank.update(ranking(_read(conf, 'access'), words))
    rkb = struct.pack('<H', len(rank)) + b''.join(struct.pack('<HH', w, v) for w, v in sorted(rank.items()))
    RANK_B[0] = rkb                                     # (4.1.1: the exe's goes to obj4 - conti.c CT_RK - its spec
    spec += struct.pack('<H', 0) if rank_out else rkb  # keeps 0 entries: d4_patch)
    spec += struct.pack('<H', len(gl)) + b''.join(struct.pack('<HBBI', w, a, 0, st) for w, a, st in gl)
    reg = {}                                            # (a league stage's regions: data's <conf>.<cup>_league.json)
    for conf in confs:
        for c in (_read(conf, 'format') or {}).get('cups', []):
            lg = _read(conf, c['key'] + '_league')
            for ri, (rn, rd) in enumerate((lg or {}).get('regions', {}).items()):
                for pot in rd.get('pots', []):
                    for e in pot:
                        a = e.get('assoc', '').lower()
                        for ak in (a, 'g:' + e.get('assoc', '')):
                            if ak in assocs:
                                reg.setdefault(ak, ri)
    for conf in confs:                                  # (4.2 AFC mode: the rest of AFC's by the fact table)
        if conf == 'afc':
            for a in assocs:
                k = a[2:] if a.startswith('g:') else a.upper()
                if k in AFC_REGION:             # (the _league file's own: the same zone; the rest 2 + zone - the
                    assert reg.get(a, AFC_REGION[k]) == AFC_REGION[k], ('conti: AFC_REGION v _league', a)
                    reg.setdefault(a, 2 | AFC_REGION[k])   # league stage's g >= ng skips them as 0xFF did (old
                                                           # editions replay the same), conti.c's per region reads bit 0)
    for ci, (conf, c, _) in enumerate(cups):            # (a per-region draw: every association of the cup has one)
        for j, rd in enumerate(c['rounds']):
            if rd['kind'] == 'groups' and per_region(rd):
                miss = sorted({assocs[a] for a, cc, jj, k in access if cc == ci and a != 0xFE
                               and assocs[a] not in reg} | {assocs[gl[k][1]] for a, cc, jj, k in access
                                                              if cc == ci and a == 0xFE and assocs[gl[k][1]] not in reg})
                assert not miss, ('conti: per_region draw, associations with no region (AFC_REGION)', c['key'], miss)
    AREG[0] = bytes(reg.get(a, 0xFF) for a in assocs)
    spec += AREG[0]
    wf = bytearray(32)                                  # (the world's team files: a UEFA holder outside it - the
    for f in (files or {}).values():                    # game's own 1996-97 Champions Cup holder - is no finalist)
        wf[f >> 3] |= 1 << (f & 7)
    spec += bytes(wf)
    hb = b''
    for conf, c, _ in cups:                             # (each cup's season-1 holder: season1_native's run)
        w, an, st = S1_HOLD.get((conf, c['key']), (0, None, 0))
        hb += struct.pack('<HBBI', w, assocs.index(an) if an in assocs else 0xFE, 0, st)
    spec += hb
    S1_HB[0] = hb
    spec += bytes(gids)
    gp = int(os.environ.get('CONTI_GPLACE', '0'))       # CONTI_GPLACE=n (test builds only): the career club's place
    if gp:                                              # at every group stage's end is n (the 3rd's move, forced)
        print(f'exe: CONTI_GPLACE={gp} (test build)')
    spec += bytes((gp,))
    f2 = (0xFF, 0xFF)                                   # CONTI_FORCE2=<cup>:<round> (4.1.1 test builds only): the
    if os.environ.get('CONTI_FORCE2'):                  # career club into a second cup's round too (conti.c access)
        fk, fr = os.environ['CONTI_FORCE2'].split(':')
        fc = next((i for i, (_, c, _) in enumerate(cups) if c['key'] == fk), None)
        if fc is not None:
            f2 = (fc, rkey[fc][fr])
            print(f'exe: CONTI_FORCE2={fk}:{fr} (test build)')
    spec += bytes(f2)
    sw = gmod.world() if files else None                # 4.2 ctworld: the world these files are of (the 2026-27 packs'
    spec += bytes((0xFF if sw is None else sw,))        # world number, the save's world byte; 0xFF: no files - the
                                                        # tests' synthetic spec, every association present): conti.c
                                                        # ct_wassoc gates every other world on it
    if s1 is None and words is not None:            # (4.2 P7, CONVENTIONS 14a: no switch turns it off)
        BOUND_IN[0] = (body, list(access), holders, gl, assocs, assoc_clubs(words, assocs))
        bad = draw_bound(*BOUND_IN[0])
        assert not bad, 'conti: a group draw could be impossible (fix the competition data by its regulations): ' + \
            '; '.join(f'{cups[ci][0]}:{cups[ci][1]["key"]} round {j}: {assocs[ai]} up to {n} clubs for {lim} '
                      f'(the rule\'s limit)' for ci, j, ai, n, lim in bad)
    if s1 is None:                                      # (4.0.6 B2: the season-1 block, conti.s1_patch puts it
        S1_BLOCK[0] = s1_block(cups, gl, words) if S1_ED and os.environ.get('CONTI_S1', '1') == '1' else b''   # in obj3)
    return spec, assocs, [(conf, c['key']) for conf, c, _ in cups]


BOUND_IN = [None]
BOUND_CNT = [None]                      # (draw_bound's last fixed point: ({(cup, round): {assoc: most}}, direct places))
AREG = [None]                           # (load's areg bytes, one per association: drawgate's regions)                       # (load's last draw_bound inputs: test_bound's mutants)


def test_bound():
    """4.2 P7: draw_bound on the world's data (no breach), then a mutant per checked group stage: its tightest
    association given places up to limit + 1 must breach exactly there."""
    confs = ready()
    files, words = _world_maps(confs)
    spec, assocs, cups = load(confs, files, words)
    body, access, holders, gl, assocs, clubs = BOUND_IN[0]
    assert not draw_bound(*BOUND_IN[0])
    R, off, ci = {}, 0, 0
    while off < len(body):
        for j in range(body[off]):
            R[(ci, j)] = body[off + 4 + RB * j:off + 4 + RB * (j + 1)]
        off += 4 + RB * body[off]
        ci += 1
    n = 0
    for (c, j), b in sorted(R.items()):
        if b[0] != K['groups'] or b[5] not in (ASSOC['no'], ASSOC['no_unless_via'], ASSOC['max_2']) or b[19]:
            continue
        lim = b[6] * (2 if b[5] == ASSOC['max_2'] else 1)
        best, ai = None, None                           # (the tightest association of the cup's)
        for a in sorted({a for a, cc, jj, k in access if cc == c and a != 0xFE}):
            for extra in range(1, (best or lim + 2)):
                cl = dict(clubs)
                cl[a] = cl.get(a, 0) + extra            # (the clubs too: the mutant is a place the world can fill)
                bad = draw_bound(body, access + [(a, c, j, 0)] * extra, holders, gl, assocs, cl)
                if any(x[:3] == (c, j, a) for x in bad):
                    best, ai = extra, a
                    break
        assert best is not None, ('mutant not caught', cups[c], j)
        print(f'PASS: bound {cups[c][0]}:{cups[c][1]} round {j} ({b[6]} groups, limit {lim}): {assocs[ai]} breaks '
              f'with {best} more direct place(s)')
        n += 1
    print(f'PASS: draw_bound - the world\'s data within every limit; {n} group stages, each mutant caught')


def assoc_clubs(words, assocs):
    """{association index: the clubs conti can take from it} (its league clubs kept, NL 32; a guest association:
    its guests, counted by draw_bound from the access entries)"""
    n = {}
    for k in words:
        if isinstance(k, tuple):
            n[k[0]] = n.get(k[0], 0) + 1
    return {i: min(n[a], 32) for i, a in enumerate(assocs) if a in n}


def draw_bound(body, access, holders, gl, assocs, clubs):
    """4.2 P7 (CONVENTIONS 14a): the most clubs of each association that every group stage drawn with an association
    rule can hold, to a fixed point over the spec (load's round bytes): its direct places + guests, a holder's slot
    (+1 for any association of the source cup), every route into it (KO winners / losers, group places, a league
    stage's top n: each min(the places sent, the source's count)) and the fills (the best club in no cup, R[23] 0:
    each association's places beyond its league clubs, any association's). A_NOVIA: the routed clubs are exempt.
    -> [(cup, round, association, count, limit)] where count > limit (ng; A_NO2 2 ng): ct_sdraw could refuse."""
    R, off = {}, 0
    ci = 0
    while off < len(body):
        nr = body[off]
        for j in range(nr):
            R[(ci, j)] = body[off + 4 + RB * j:off + 4 + RB * (j + 1)]
        off += 4 + RB * nr
        ci += 1
    direct = {}
    places = {}
    for a, c, j, k in access:
        ai = gl[k][1] if a == 0xFE else a
        d = direct.setdefault((c, j), {})
        d[ai] = d.get(ai, 0) + 1
        places[ai] = places.get(ai, 0) + 1
    guests = {}
    for a, c, j, k in access:
        if a == 0xFE:
            guests[gl[k][1]] = guests.get(gl[k][1], 0) + 1
    cap = dict(clubs)
    cap.update({ai: n for ai, n in guests.items() if ai not in cap})
    short = sum(max(0, places[ai] - cap.get(ai, places[ai])) for ai in places)
    hold = {}
    for si, c, jf, _ in holders:
        if si != 0xFF:
            hold.setdefault((c, jf & 0x1F), []).append(si)

    def flows(cnt, routed_only):
        inc = {}
        for (c, j), b in R.items():
            src = cnt.get((c, j), {})
            outs = []
            if b[0] == K['ko']:
                outs = [(b[10], (b[18] + 1) // 2), (b[11], b[18] // 2)]
            else:
                outs = [(b[12 + q], b[6]) for q in range(4)] + ([(b[20], b[6] * b[19])] if b[19] else [])
            for t, n in outs:
                if t in (OUT, CHAMP) or not n:
                    continue
                d = inc.setdefault((t >> 4, t & 15), {})
                for ai, x in src.items():
                    d[ai] = d.get(ai, 0) + min(n, x)
        return inc

    cnt = {}
    for _ in range(64):
        inc = flows(cnt, False)
        new = {}
        for key, b in R.items():
            d = dict(direct.get(key, {}))
            for ai, x in inc.get(key, {}).items():
                d[ai] = d.get(ai, 0) + x
            for si in hold.get(key, ()):
                for ai in {ai for (c, _), dd in cnt.items() if c == si for ai, x in dd.items() if x}:
                    d[ai] = d.get(ai, 0) + 1
            if b[0] == K['groups'] and not b[23] and short:
                for ai in set(cap) | set(d):
                    d[ai] = d.get(ai, 0) + short
            new[key] = {ai: min(x, b[18], cap.get(ai, x)) for ai, x in d.items() if x}
        if new == cnt:
            break
        cnt = new
    bad = []
    for (c, j), b in sorted(R.items()):
        if b[0] != K['groups'] or b[5] not in (ASSOC['no'], ASSOC['no_unless_via'], ASSOC['max_2']) or b[19]:
            continue
        lim = b[6] * (2 if b[5] == ASSOC['max_2'] else 1)
        if b[5] == ASSOC['no_unless_via']:          # (via clubs exempt: the direct places, holders and fills only)
            d = dict(direct.get((c, j), {}))
            for si in hold.get((c, j), ()):
                for ai in {ai for (cc, _), dd in cnt.items() if cc == si for ai in dd}:
                    d[ai] = d.get(ai, 0) + 1
            if not b[23] and short:
                for ai in set(cap) | set(d):
                    d[ai] = d.get(ai, 0) + short
        else:
            d = cnt.get((c, j), {})
        for ai, x in sorted(d.items()):
            if x > lim:
                bad.append((c, j, ai, x, lim))
    BOUND_CNT[0] = (cnt, direct, short, hold, cap)      # (4.2 AFC mode: drawgate's per-association bounds)
    return bad


def guest_sub(key, ws, rd):
    """CONTI_GUEST (test builds: 'cup:guest word[,guest word..]:club word[:force]', hex): the guests in place of the
    career club's next group-mates / its opponent in cup key's main-round list ws (rd: that round); a new list.
    ':force' (MC 15/11, world_conti_guest): a club the data gives no place in that list takes the list's first place
    (its entrant drops out of the test build's season 1), so the guests' path never depends on the data's entrants."""
    ws = list(ws)
    g = os.environ.get('CONTI_GUEST')
    if g and g.split(':')[0] == key:
        _, gws, cw, *opt = g.split(':')
        if 'force' in opt and ws and int(cw, 16) not in ws:
            ws[0] = int(cw, 16)
        if int(cw, 16) in ws:
            i = ws.index(int(cw, 16))
            sz = rd['size'] if rd['kind'] == 'groups' else 2
            for k, gw in enumerate(gws.split(',')[:sz - 1]):
                ws[i - i % sz + (i % sz + 1 + k) % sz] = int(gw, 16)
    return ws


def s1_block(cups, gl, words):
    """4.0.6 B2: the season-1 edition (conti.c ct_new1): 'S1', entries, the fixed seed, then each cup's main-round
    list as the build drew it (the exe's contest list: the career club's own contest). Entries as CT_ED's: team word,
    cup << 4 | round, strength / 16 (the squad's prices) | slot << 12."""
    pr = _prices(words or {})
    gst = {w: st for w, _, st in gl}
    ents, lists = [], []
    for gi, (conf, c, _) in enumerate(cups):
        e = S1_ED.get((conf, c['key'])) or {'main': [], 'later': []}
        mr = main_round(c)
        e = dict(e, main=guest_sub(c["key"], e["main"], c["rounds"][mr]))   # (CONTI_GUEST: season 1 plays this list, B2)
        st = lambda w: min((pr.get(w) or gst.get(w) or 0) // 16, 0xFFF)
        for w in e['main']:
            if w != 0xFFFF:
                ents.append((w, gi << 4 | mr, st(w)))
        for r, w, slot in e['later']:
            ents.append((w, gi << 4 | r, st(w) | (slot & 15) << 12))
        assert len(e['main']) <= 32 and gi < 16, (c['key'], len(e['main']))
        lists.append(e['main'])
    assert len(ents) <= 440, ('conti B2: season-1 entries > NED', len(ents))
    b = b'S1' + struct.pack('<HI', len(ents), S1_SEED) + b''.join(struct.pack('<HBH', w, cr, sv) for w, cr, sv in ents)
    b += b''.join(bytes((len(l),)) + struct.pack(f'<{len(l)}H', *l) for l in lists)
    print(f'exe: conti B2 season-1 edition: {len(ents)} entries, {sum(1 for l in lists if l)} main-round lists, '
          f'{len(b)} B')
    return b


# --- native test ------------------------------------------------------------------------------------------------------
NATIVE_FLAGS = ()                       # (test_goals: -DCONTI_G1 for the old goals model)


def _native(extra=(), flags=()):
    import ctypes
    import subprocess
    import tempfile
    d = tempfile.mkdtemp()
    lib = os.path.join(d, 'conti.dylib')
    subprocess.run(['clang', '-O1', '-shared', '-fPIC', '-DNATIVE', *(flags or NATIVE_FLAGS), '-o', lib,
                    os.path.join(ROOT, 'tools', 'conti.c')] +
                   [os.path.join(ROOT, 'tools', x) for x in ('ctdraw.c',) + tuple(extra)], check=True)   # (4.2 P7: ct_sdraw)   # (4.0.6: + ctview.c, the view's test)
    _native.last = ctypes.CDLL(lib)
    return _native.last


def test(confs=('conmebol',), seasons=3, seed=7, L=None, hook=None, pre=None, win=False):
    """hook(L, names, step) (4.0.6 ctview's test): after the season end and after each career club game. pre(L, b, clubs,
    season) (4.3 rows 122/123): the season end's input bytes before ct_season (league tables to force); win: the career club
    wins every game (no random results)."""
    import ctypes
    import random
    spec, assocs, cups = load(list(confs))
    L = L or _native()
    lay = (ctypes.c_uint32 * 20).in_dll(L, 'CT_LAYOUT')
    s_in, s_st, s_out = lay[0], lay[1], lay[2]
    o_league, o_cup, o_ap, o_cl, o_club = lay[3], lay[4], lay[5], lay[6], lay[7]
    o_win, o_sec, o_last, o_nent, o_ent, o_res = lay[8], lay[9], lay[10], lay[11], lay[12], lay[13]
    NA, NL, NC, NCUP, NRD, NE = lay[14:20]
    buf = ctypes.create_string_buffer(spec, len(spec))
    ctypes.c_void_p.in_dll(L, 'CT_SPEC').value = ctypes.addressof(buf)
    IN = (ctypes.c_ubyte * s_in).in_dll(L, 'CT_IN')
    OUTB = (ctypes.c_ubyte * s_out).in_dll(L, 'CT_OUT')
    rnd = random.Random(seed)
    names = {}
    for k in ('CT_SDRAW_ERR', 'CT_SDRAW_HIT'):          # (this call's draws: the asserts at the end)
        ctypes.c_uint32.in_dll(L, k).value = 0
    for season in range(seasons):
        b = bytearray(s_in)
        clubs = []
        for a, ak in enumerate(assocs):         # 12 clubs per association, strength by size
            if ak.startswith('g:'):
                continue
            base = 3000 if ak in ('bra', 'arg') else 1500
            short = dict(x.split(':') for x in os.environ.get('CONTI_TEST_SHORT', '').split(',') if x)
            for k in range(int(short.get(ak, 18))):   # (CONTI_TEST_SHORT=bra:9: an association with few records -
                                                      #  the group fill's association rule, MC 11/11)
                cid = (100 + a) | k << 8
                names[cid] = f'{ak}{k + 1}'
                clubs.append((cid, a, base + rnd.randint(0, 1500) - 60 * k, rnd.randint(100, 9000)))
        struct.pack_into('<IHH', b, 0, seed * 100 + season, len(clubs), int(os.environ.get('CONTI_TEST_MANAGER', 0)))
        for i, (cid, a, st, pt) in enumerate(clubs):
            struct.pack_into("<HBBII", b, o_club + 12 * i, cid, a, 0, st, pt)
        for a in range(len(assocs)):
            mine = sorted([i for i, c in enumerate(clubs) if c[1] == a], key=lambda i: -clubs[i][2] + rnd.randint(0, 900))
            if not mine:
                continue
            for l in range(min(NL, len(mine))):
                struct.pack_into('<H', b, o_league + 2 * (a * NL + l), mine[l] + 1)
            struct.pack_into('<H', b, o_cup + 2 * a, mine[rnd.randint(0, min(6, len(mine) - 1))] + 1)
        if pre:
            pre(L, b, clubs, season)
        ctypes.c_void_p.in_dll(L, 'CT_SPEC').value = ctypes.addressof(buf)
        L.ct_finish()                               # (the game: ct_begin, the season end's first country)
        ctypes.memmove(IN, bytes(b), s_in)
        L.ct_season()
        if hook:
            hook(L, names, f's{season + 1} start')
        if os.environ.get('CONTI_TEST_MANAGER'):    # phase B: the career club's games, one by one (random results)
            SEG = (ctypes.c_ubyte * 72).in_dll(L, 'CT_SEG')
            path = []
            for _ in range(20):
                g = bytes(SEG)
                if g[2] == 0xFF:
                    break
                cn = cups[g[0]][1]
                if g[2] & 0x40 or g[2] == 0x80:       # 4.1.1: a knockout of the game contest (slot 3): ct_daily's
                    v = 1 if win else rnd.randint(0, 1)   # calendar reading -> ct_gamein (won: the next stage's round
                    cf = next(c for c in _read(cups[g[0]][0], 'format')['cups'] if c['key'] == cn)   # byte; lost /
                    _norm(cf)                                                                          # the final: none)
                    mr, fin = main_round(cf), g[1] == len(cf['rounds']) - 1
                    if L.ct_gamein(0xFFFF, 0xFFFF if (fin or not v) else g[1] + 1 - mr, v):
                        path.append(f'{cn}:{g[1]} game contest {"W" if v else "L"}')
                        if hook:
                            hook(L, names, f's{season + 1} after {path[-1]}')
                        continue
                    assert not g[2] & 0x40, f'{cn}:{g[1]} kind 40h: ct_gamein refused'
                if g[2] == 0:
                    opp = struct.unpack_from('<H', g, 8 + 2 * (1 - g[7]))[0]
                    v = 1 if win else rnd.randint(0, 1)
                    path.append(f'{cn}:{g[1]} v {opp:#x} {"W" if v else "L"}')
                else:
                    v = 1 if win else rnd.randint(1, 4)
                    path.append(f'{cn}:{g[1]} groups ({g[3]}) place {v}')
                if os.environ.get('CONTI_TEST_REPLAY'):   # 4.0.6 view: the replay leaves the state as it was
                    snap = bytes(SEG), bytes(OUTB), bytes(IN)
                    L.ct_resume()
                    assert (bytes(SEG), bytes(OUTB), bytes(IN)) == snap, f'replay changed the state at {path[-1]}'
                if os.environ.get('CONTI_TEST_GREC'):     # 4.0.6 option C: the replay keeping the goals - the same
                    snap = bytes(SEG), bytes(OUTB), bytes(IN)   # state, goals that give its results
                    gb = ctypes.create_string_buffer(4 + 2 * NCUP * NRD + 0x1400)
                    struct.pack_into('<HH', gb, 0, 0, 0x1400)
                    ctypes.c_void_p.in_dll(L, 'CT_GREC').value = ctypes.addressof(gb)
                    L.ct_resume()
                    ctypes.c_void_p.in_dll(L, 'CT_GREC').value = None
                    assert (bytes(SEG), bytes(OUTB), bytes(IN)) == snap, f'goal replay changed the state at {path[-1]}'
                    grec_check(spec, bytes(gb), bytes(OUTB), lay, struct.unpack_from('<H', bytes(IN), 6)[0], path[-1])
                L.ct_result(v)
                if hook:
                    hook(L, names, f's{season + 1} after {path[-1]}')
            print('    career club:', ' -> '.join(path) or 'no game')
            L.ct_season.restype = None
        o = bytes(OUTB)
        print(f'--- season {season + 1}')
        for ci, (conf, ck) in enumerate(cups):
            w, s2 = struct.unpack_from('<H', o, o_win + 2 * ci)[0], struct.unpack_from('<H', o, o_sec + 2 * ci)[0]
            ib = bytes(IN)                              # (club indices: the run's own, CT_ED's order)
            nm = lambda x: names.get(struct.unpack_from('<H', ib, o_club + 12 * (x - 1))[0], 'guest') if x else '-'
            counts = [o[o_nent + ci * NRD + r] for r in range(NRD)]
            print(f'{conf}:{ck} rounds {[c for c in counts if c]} winner {nm(w)} runner-up {nm(s2)}')
            for r in range(NRD):                        # (4.2 AFC mode: a per-region draw - each club in its half)
                R = rbytes(spec, ci, r)
                if R and R[0] == K['groups'] and R[16] & 2 and counts[r] and not any(   # (ED_S editions only)
                        ctypes.c_ubyte.in_dll(L, k).value for k in ('CT_NOS', 'CT_NOR')):
                    hg, gsz = R[6] // 2, R[7]
                    for q in range(counts[r]):
                        x = struct.unpack_from('<H', o, o_ent + 2 * (ci * NRD * NE + r * NE + q))[0]
                        if x:
                            ak = assocs[ib[o_club + 12 * (x - 1) + 2]]
                            want = AFC_REGION[ak[2:] if ak.startswith('g:') else ak.upper()]
                            assert (q // gsz >= hg) == want, (ck, r, q, ak, 'drawn outside its region')
                    print(f'  {ck} round {r}: per region OK (West groups 0..{hg - 1})')
            if os.environ.get('CONTI_DUMP') == ck:
                for r in range(NRD):
                    if counts[r]:
                        es = struct.unpack_from(f'<{counts[r]}H', o, o_ent + 2 * (ci * NRD * NE + r * NE))
                        print('   ', r, [nm(x) for x in es])
    sn, se, sh = (ctypes.c_uint32.in_dll(L, k).value for k in ('CT_SDRAW_N', 'CT_SDRAW_ERR', 'CT_SDRAW_HIT'))
    print(f'ct_sdraw: {sn} draws, refusal {se:#x}, budget hits {sh}')   # (4.2 AFC mode: MC 11/11 gate item 4)
    assert sh == 0, f'conti: {sh} group draw(s) ran out of the search budget (CT_SDRAW_HIT): a reported bug'
    assert se == 0 or ctypes.c_uint32.in_dll(L, 'CT_SDRAW_FORCE').value, f'conti: a group draw refused {se:#x}'


def rbytes(spec, ci, r):
    """cup ci's round r bytes in a spec (None past its rounds)"""
    p = 4
    for c in range(spec[0]):
        nr = spec[p]
        if c == ci:
            return spec[p + 4 + r * RB:p + 4 + (r + 1) * RB] if r < nr else None
        p += 4 + RB * nr


def grec_check(spec, gb, o, lay, mgr, where):
    """CONTI_TEST_GREC: every kept round's goals give CT_OUT's result (ko: the aggregate's winner, else away goals /
    extra time / penalties as the round's level allows; groups: the places in points order), the career club's games
    GR_OWN; returns the bytes used."""
    NCUP, NRD, NE = lay[17:20]
    o_nent, o_ent, o_res = lay[11], lay[12], lay[13]
    used, room = struct.unpack_from('<HH', gb, 0)
    assert used <= room
    off = struct.unpack_from(f'<{NCUP * NRD}H', gb, 4)
    b = gb[4 + 2 * NCUP * NRD:]
    p, kept = 4, 0
    for c in range(spec[0]):
        nr = spec[p]
        for r in range(nr):
            R = spec[p + 4 + r * RB:p + 4 + (r + 1) * RB]
            k = off[c * NRD + r]
            n = o[o_nent + c * NRD + r]
            if not k:
                continue
            kept += 1
            ent = struct.unpack_from(f'<{NE}H', o, o_ent + 2 * ((c * NRD + r) * NE))
            res = o[o_res + (c * NRD + r) * NE:o_res + (c * NRD + r + 1) * NE]
            g = lambda x: ((x & 15) - 1, (x >> 4) - 1)
            if R[0] == 0:                           # (K_KO)
                for t in range(n // 2):
                    x = b[k - 1 + 3 * t:k + 2 + 3 * t]
                    own = mgr and mgr in (ent[2 * t], ent[2 * t + 1])
                    if x[0] == 0xFF:
                        assert own, (where, c, r, t, 'GR_OWN not the career club')
                        continue
                    assert not own or not mgr, (where, c, r, t)
                    assert x[0], (where, c, r, t, 'no first leg')
                    a1, b1 = g(x[0])
                    ga, gb_, awa, awb = a1, b1, 0, b1
                    if R[1] == 2:
                        assert x[1], (where, c, r, t, 'no second leg')
                        b2, a2 = g(x[1])
                        ga += a2; gb_ += b2; awa = a2
                    w = res[2 * t]
                    if ga != gb_:
                        assert w == (ga > gb_), (where, c, r, t, x.hex(), w)
                    elif R[2] in (2, 3) and R[1] == 2 and awa != awb:
                        assert w == (awa > awb), (where, c, r, t, 'away', x.hex(), w)
                    elif R[2] in (1, 3):
                        assert x[2], (where, c, r, t, 'no extra time')
                        e1, e2 = g(x[2])
                        if e1 != e2:
                            assert w == (e1 > e2), (where, c, r, t, 'et', x.hex(), w)
            else:
                ng, gs, gr = R[6], R[7], R[8]
                gm = gs * (gs - 1) // 2 * gr
                for q in range(ng):
                    x = b[k - 1 + q * gm:k - 1 + (q + 1) * gm]
                    grp = ent[q * gs:(q + 1) * gs]
                    if x and x[0] == 0xFF:
                        assert mgr in grp, (where, c, r, q, 'GR_OWN not the career club\'s group')
                        continue
                    pt, m = [0] * gs, 0
                    for leg in range(gr):
                        for i in range(gs):
                            for j in range(i + 1, gs):
                                h, a = (j, i) if leg else (i, j)
                                if grp[h] and grp[a]:
                                    hg, ag = g(x[m])
                                    pt[h] += 3 if hg > ag else 1 if hg == ag else 0
                                    pt[a] += 3 if ag > hg else 1 if hg == ag else 0
                                else:
                                    assert not x[m]
                                m += 1
                    pl = res[q * gs:(q + 1) * gs]
                    order = sorted(range(gs), key=lambda i: pl[i])
                    assert all(pt[order[i]] >= pt[order[i + 1]] for i in range(gs - 1) if grp[order[i + 1]]), \
                        (where, c, r, q, pt, list(pl))
        p += 4 + nr * RB
    GREC_STAT.append((used, kept))
    return used


GREC_STAT = []


# --- the game ---------------------------------------------------------------------------------------------------------
PAGES = 7                               # obj1 pages: the C code + the glue (patch.py: after split's / statecup's)
BSS = 0x18000                           # obj2 .bss: CT_IN, CT_ST, CT_OUT, the edition (patch.py: in the career BSS)
CONFS = ['conmebol', 'concacaf', 'afc', 'caf', 'ofc', 'fifa']
LABELS = {}
ST_SIZE = 4 + 16 * 12                   # sizeof(struct ct_state)
ED_SIZE = 2260                          # sizeof(struct ct_ed) (phase B, the save's item 'CE')


BUILT = ['conmebol', 'concacaf', 'afc', 'caf', 'ofc', 'fifa']                    # (the confederations the engine handles so far; CONTI_CONFS: dev builds)


def ready():
    """The confederations built: in BUILT, with both files (format + access)."""
    want = os.environ.get('CONTI_CONFS', '').split(',') if os.environ.get('CONTI_CONFS') else BUILT
    return [c for c in CONFS if c in want and _read(c, 'format') and _read(c, 'access')]


def enabled():
    return bool(ready())


GLUE = r'''
ct_tab:                                 ; replaces `call cseg_927A2` (the season end's top 9 of a division): its whole
    pushad                              ; final order first (conti.c ct_table: up to 16 clubs, DIY = that division)
    push es
    push ds
    pop es
    cld
    push dword DIY
    call CT_TABLE
    add esp, 4
    pop es
    popad
    jmp C927A2

ct_ctry:                                ; replaces `call cseg_93974` (a country's qualifiers, Europe only): the
    pushad                              ; other confederations' input first (its table, the top 9 records, the cup
    push es                             ; winner's record), the first country of a season end clears it
    push ds
    pop es
    cld
    mov dword [CT_SPEC], SPEC
    mov al, [CT_SLTW]                   ; (4.2 ctworld: the career's world byte -> conti.c CT_W, ct_wassoc's world)
    mov [CT_W], al
    cmp byte [ct_on], 0
    jne .on
    mov byte [ct_on], 1
    call CT_BEGIN
.on:
    push dword CUPREC + 2ACh
    push dword STAND
    call CT_COUNTRY
    add esp, 8
    pop es
    popad
    jmp C93974

ct_fill:                                ; careerworld w_ct_fill (the season end's record count, after uefaq's fill):
    cmp byte [ct_on], 0                 ; every country seen -> the editions
    je .r
    pushad
    mov byte [ct_on], 0
    push es
    push ds
    pop es
    cld
    call ct_lp
    mov al, [CT_SLTW]                   ; (4.2 ctworld, as ct_ctry)
    mov [CT_W], al
    movzx eax, word [SEL]
    movzx ecx, word [HOLD_CC]           ; (the UEFA Champions League holder: the Intercontinental's final)
    push ecx
    push dword [STAND]                  ; (a seed: changes every season)
    push eax
    call CT_GO
    add esp, 12
    pop es
    call ct_prep                        ; (phase B: the career club's first game: a tie into the ties' contest, which
    popad                               ; the season start's slot-3 chain finds as any contest)
.r:
    ret

; --- phase B: the career club's games one by one (conti.c ct_result / ct_resume; CT_SEG: cup, round, kind, n,
; round byte, level, month x 8, pos, the clubs) -----------------------------------------------------------------
ct_lp:                                  ; the contests' team lists for conti.c (CT_LP: BSS, empty after a load)
    ;CT_LP
    ret

ct_new:                                 ; 4.0.6 B2, engine after_new (a new career, before the season start's slot-3
    push es                             ; chain): a World 2026-27 career plays season 1's edition (conti.c ct_new1:
    push ds                             ; the build's main rounds, the clubs after them, a fixed seed)
    pop es
    cld
    mov dword [CT_SPEC], SPEC
    call W_LPW
    jne .r
    call ct_lp
    movzx eax, word [SEL]
    push eax
    call CT_NEW1
    add esp, 4
.r:
    pop es
    ret

ct_load:                                ; 4.0.6 B2 M3, engine after_load: an older World 2026-27 save still in season 1
    push es                             ; (no 'CE', no 'CT' yet) -> season 1's edition built now (conti.c ct_load1)
    push ds
    pop es
    cld
    mov dword [CT_SPEC], SPEC
    call W_LPW
    jne .r
    call ct_lp
    movzx eax, word [SEL]
    push eax
    call CT_LOAD1
    add esp, 4
.r:
    pop es
    ret

ct_pre:                                 ; the season start's slot-3 chain, before conti's checks: after a load the
    push es                             ; exe's lists, CT_SEG empty -> both again from the saved edition
    push ds
    pop es
    cld
    mov dword [CT_SPEC], SPEC
    cmp word [CT_ED], 4543h
    jne .r
    call ct_lp
    call CT_RESUME
    call ct_prep
    mov eax, [CT_ED + 4]
    mov [ct_seen], eax
    mov al, [CT_ED + 10]
    mov [ct_seen + 4], al
.r:
    pop es
    ret

ct_prep:                                ; CT_SEG a tie -> the ties' contest (its cup's name, the two clubs, its round
    mov byte [ct_live], 0               ; byte, its month); ct_live: our tie is (or will be) in slot 3
    cmp byte [CT_SEG + 2], 0
    jne .r
    mov edi, TIE
    mov al, [CT_SEG + 6]
    push ecx                            ; 4.0.5 rc20: never a week already reached - two rounds of one month (the
    movzx ecx, word [CAL_CUR]           ; Libertadores' q1 and q2, both month 8): the next one built after the first
    movzx ecx, byte [CAL + ecx + 1]     ; had its first leg in a played week, only RITORNO left - and ESCI on it
    cmp al, cl                          ; crashed to DOS (Regia's NACIONAL, season 2)
    ja .wk
    lea eax, [ecx + 1]
.wk:
    pop ecx
    mov [edi + 3], al
    add al, 2
    mov [edi + 4], al
    mov al, [CT_SEG + 4]
    mov [edi + 14], al
    movzx eax, byte [CT_SEG]
    push dword [ct_snames + eax * 4]    ; (the short name: the calendar's first line)
    mov eax, [ct_names + eax * 4]
    mov [edi + 16], eax
    pop dword [edi + 20]
    mov eax, [CT_SEG + 8]
    mov [edi + 24], eax
    movzx eax, byte [CT_SEG]            ; (its round's name: rnames' RN_TIE, from the cup and round)
    shl eax, 4
    or al, [CT_SEG + 1]
    mov al, [ct_rn + eax]
    mov [RN_TIE], al
    mov byte [ct_live], 1
.r:
    ret

ct_late:                                ; 4.1.2 (MC, B: world_recopa_late): eax = a cup's contest struct about to be
    push ecx                            ; built for the career club (its main round). Its window's last week (+4,
    push edx                            ; the second leg's) already reached - REL42i9 ATHLETICO-PR: the Recopa's legs
    mov dword [ct_latep], 0             ; at 104 / 112 built at 124, the second put at 130 by the game, after the
    movzx ecx, word [CAL_CUR]           ; calendar's 128: the season never ended - a knockout's weeks become the
    movzx ecx, byte [CAL + ecx + 1]     ; next and the one two later (ct_prep's ties), kept in ct_latew; CF = 1: no
    cmp [eax + 4], cl                   ; room before the calendar's last week (or a group stage: not squeezed)
    ja .ok
    test byte [CT_SEG + 2], 3Fh         ; (K_KO 0: a knockout)
    jnz .no
    call cal_last
    add ecx, 3
    cmp ecx, edx
    ja .no
    mov dx, [eax + 3]
    mov [ct_latew], dx
    mov [ct_latep], eax
    sub ecx, 2
    mov [eax + 3], cl
    add ecx, 2
    mov [eax + 4], cl
.ok:
    pop edx
    pop ecx
    clc
    ret
.no:
    pop edx
    pop ecx
    stc
    ret

ct_lateback:                            ; the struct's own weeks back (the next season's build reads them)
    push eax
    push edx
    mov eax, [ct_latep]
    test eax, eax
    jz .r
    mov dx, [ct_latew]
    mov [eax + 3], dx
    mov dword [ct_latep], 0
.r:
    pop edx
    pop eax
    ret

cal_last:                               ; edx = the career calendar's last week (its entries: count word at CAL - 4)
    push eax
    push ecx
    push esi
    xor edx, edx
    mov esi, CAL
    movzx ecx, word [CAL - 4]
.l:
    test ecx, ecx
    jz .e
    movzx eax, byte [esi + 1]
    cmp eax, edx
    jbe .n
    mov edx, eax
.n:
    movzx eax, word [esi + 2]
    test eax, eax
    jz .e
    add esi, eax
    dec ecx
    jmp .l
.e:
    pop esi
    pop ecx
    pop eax
    ret

ct_away:                                ; careerworld w_ct_away (4.0.2): ZF = 1 when the contest - esi = its DIY, 0 the
    push eax                            ; loaded one (diyFileBufferCopy) - keeps away goals after 90': a cup of
    push ecx                            ; AWAY_IDS, or our tie's contest when its round's level has them (CT_SEG +5:
    push esi                            ; 2 away_pens, 3 away_et_pens)
    test esi, esi
    jnz .h
    mov esi, LPDIYC
.h:
    mov al, [esi + 2Dh]
    cmp al, TIE_ID
    jne .ids
    cmp byte [CT_SEG + 5], 2
    jb .no
    jmp .yes
.ids:
    mov ecx, CT_NA
.l:
    dec ecx
    js .no
    cmp al, [ct_awayids + ecx]
    jne .l
.yes:
    pop esi
    pop ecx
    pop eax
    cmp esp, esp
    ret
.no:
    pop esi
    pop ecx
    pop eax
    or esp, esp
    ret

ct_gend:                                ; lp36's lp_gend vector: a group stage's end (cseg_8A2CE first, the game's
    pushad                              ; 4.0.1: the career club's place read before it (conti.c ct_gpre: the groups
    push es                             ; as the game ordered them, the club's group complete)
    push ds
    pop es
    cld
    mov dword [CT_SPEC], SPEC
    push dword LPDIY
    call CT_GPRE
    add esp, 4
    test eax, eax
    jz .g0
    mov [ct_gplace], al
.g0:
    pop es
    popad
    call C8A2CE                         ; qualifiers), then conti.c ct_gend: the career club's place (-> the daily),
    pushad                              ; a Libertadores-style R16 drawn as the real one
    push es
    push ds
    pop es
    cld
    mov dword [CT_SPEC], SPEC
    push dword [SELTEAMS]
    push dword LPDIYC
    push dword LPDIY
    call CT_GEND
    add esp, 12
    test eax, eax
    jz .n
    cmp byte [ct_gplace], 0             ; (ct_gpre's place first)
    jne .n
    mov [ct_gplace], al
.n:
    pop es
    popad
    ret

ct_draw:                                ; hist_draw (lp36's lp_chk2 / lp_draw2 vector), esi = the DIY buffer: ZF = 1
    push eax                            ; for conti's contests (their order is conti's draw: never the game's)
    push ecx
    mov al, [esi + 2Dh]
    mov ecx, CT_NG
.l:
    dec ecx
    js .no
    cmp al, [ct_gids + ecx]
    jne .l
    pop ecx
    pop eax
    ret
.no:
    or ecx, 1
    pop ecx
    pop eax
    ret

ct_chk:                                 ; lp36's hist_draw check: its league phase, or a conti contest (ZF = 1)
    call LP_OURS
    je .r
    call ct_draw
.r:
    ret

ct_drw:                                 ; lp36's hist_draw draw: a conti contest keeps its order, else lp36's
    call ct_draw
    je .keep
    jmp LP_DRAW0
.keep:
    ret

ct_daily:                               ; before the next match (uefaq's uq_daily site, chained): our tie decided ->
    pushad                              ; ct_result, the next game into slot 3
    push es
    push ds
    pop es
    cld
    mov eax, [cg_guardp]                ; (4.0.6 option C: a contest view left open is closed first, ctgame cg_guard;
    test eax, eax                       ; CONTI_CGVIEW test builds: cg_vtest opens / closes one)
    jz .g0
    movzx ecx, word [CAL_CUR]
    movzx ecx, byte [CAL + ecx + 1]
    push ecx
    call eax
    add esp, 4
.g0:
    mov dword [CT_SPEC], SPEC
    mov eax, [CT_ED + 4]                ; (a load / another career: CT_SEG again from the saved edition)
    mov dx, [CT_ED]
    cmp eax, [ct_seen]
    jne .resume
    mov al, [CT_ED + 10]
    cmp al, [ct_seen + 4]
    je .chk
.resume:
    mov eax, [CT_ED + 4]
    mov [ct_seen], eax
    mov al, [CT_ED + 10]
    mov [ct_seen + 4], al
    cmp dx, 4543h
    jne .x
    call ct_lp                          ; (the lists again: the exe's after a load, conti.c rewrites the main one)
    call CT_RESUME
    call ct_prep
.chk:
    movzx ebx, byte [ct_gplace]         ; a group stage ended: the club's place to conti.c; a 3rd -> its next cup's
    test ebx, ebx                       ; tie (the Libertadores 3rd -> the Sudamericana play-off), else the game's
    jz .chk2                            ; contest goes on (1st / 2nd: its R16; 4th: out)
    mov byte [ct_gplace], 0
    push ebx
    call CT_RESULT
    add esp, 4
    mov al, [CT_ED + 10]
    mov [ct_seen + 4], al
    call ct_prep
    cmp byte [CT_SEG + 2], 0FFh         ; (4.1.1: any place - the 3rd's play-off, the 4th's Recopa -: its next game
    je .x                               ; built as after a tie; 1st / 2nd: the game contest's round of 16 - kind 40h)
    jmp .disp
.chk2:
    mov al, [CT_SEG + 2]                ; 4.1.1: the club in a knockout round of the game contest in slot 3 (kind 40h,
    test al, 40h                        ; or a knockout main round 80h): its next slot-3 entry -> conti.c ct_gamein
    jnz .gk                             ; (got past it / out / the final), then its next game as after a tie
    cmp al, 80h
    jne .chk3
.gk:
    call ct_gscan
    xor ecx, ecx
    mov dx, [SLOT3 + 39h]               ; (the contest's winner: the final won)
    cmp dx, [SEL]
    jne .gw
    inc ecx
.gw:
    push ecx
    push eax
    movzx eax, byte [SLOT3 + 2Dh]
    push eax
    call CT_GAMEIN
    add esp, 12
    test eax, eax
    jz .chk3                            ; (not a game contest's: a tie as before)
    mov al, [CT_ED + 10]
    mov [ct_seen + 4], al
    call ct_prep
    cmp byte [CT_SEG + 2], 0FFh         ; (none: slot 3 stays the game's; still in its contest: the same; another
    je .x                               ; cup's tie / main round - the Recopa -: built now, after the current week)
    jmp .disp
.chk3:
    cmp byte [ct_live], 0
    je .x
    mov al, [SLOT3 + 2Dh]
    cmp al, TIE_ID
    jne .x
    mov ax, [SLOT3 + 39h]               ; the tie's winner (FFFF until it is decided)
    cmp ax, 0FFFFh
    je .x
    xor ecx, ecx
    cmp ax, [SEL]
    jne .l
    inc ecx
.l:
%if KOLOSE_
    xor ecx, ecx                        ; (CONTI_KOLOSE test builds only: the career club loses every conti tie - the
%endif                                  ; cross-cup routes, q3 / pre losers, forced)
%if KOWIN_
    mov ecx, 1                          ; (CONTI_KOWIN test builds only: it wins every conti tie - the next round
%endif                                  ; built after a won one, rc20's q1 -> q2)
    push ecx
    call CT_RESULT
    add esp, 4
    mov al, [CT_ED + 10]
    mov [ct_seen + 4], al
    call ct_prep
.disp:
    movzx eax, byte [CT_SEG + 2]
    cmp al, 0FFh
    je .none
    test al, 40h                        ; (4.1.1: a round of the game contest in slot 3: nothing to build)
    jnz .x
    test al, 80h
    jnz .main
    call cal_last                       ; 4.1.2 (MC, B): a tie whose second week is past the calendar's last one
    movzx eax, byte [TIE + 4]           ; would never be reached - the season could not end: not built (the season
    cmp eax, edx                        ; end plays it, as a round still waiting there)
    ja .none
    mov dword [A0R], TIE                ; the next tie
    call ct_build
    mov word [E092F], TIE_D7
    mov word [CUP_KIND], 0
    jmp .x
.main:
    movzx ebx, byte [CT_SEG]            ; the cup's main round (its list: CT_LP, just written)
    cmp ebx, CT_NS                      ; (a cup with no contest of its own: none - never past the table)
    jae .none
    mov eax, [ct_structs + ebx * 4]
    call ct_late                        ; 4.1.2 (MC, B): its own weeks already gone (the club alive in another cup's
    jc .none                            ; game contest until then - the Recopa after a Libertadores semi-final): from
    mov [A0R], eax                      ; the next week as ct_prep's ties, put back after the build; no room left
    call ct_build                       ; before the calendar's last week: not built (the season end plays it)
    call ct_lateback
    add ebx, CT_D7
    mov [E092F], bx
    mov word [CUP_KIND], 0
    jmp .x
.none:
    mov word [E092F], -1                ; (out: the finished tie stays in slot 3, not reloaded)
.x:
    pop es
    popad
    jmp NEXT_DAILY

ct_build:                               ; [A0R] -> slot 3, as uefaq's .build: the played slot-3 calendar entries get
    pushad                              ; round FFh, the slot cleared, the stale type-2 stage reset, cseg_8B2D3
    call ct_newcup
    mov esi, CAL
    movzx ecx, word [CAL_CUR]
    add ecx, esi
.c0:
    cmp esi, ecx
    jae .c1
    cmp byte [esi], 3
    jne .c2
    mov byte [esi + 7], 0FFh
.c2:
    movzx eax, word [esi + 2]
    test eax, eax
    jz .c1
    add esi, eax
    jmp .c0
.c1:
    mov edi, SLOT3
    mov ecx, 0B52h
    xor eax, eax
    rep stosb
    mov word [STAGE_G], 0
    mov word [D0R], 3
    mov word [D1R], 0
    mov word [D2R], 0
    call C8B2D3
    mov word [SLOT3 + 39h], 0FFFFh
%if CGTEST_
    mov eax, [cg_testp]                 ; (CONTI_CGTEST test builds only: ctgame's cg_selftest - the same contest
    test eax, eax                       ; built by the view's builder must be slot 3's, byte for byte)
    jz .nt
    movzx ecx, word [CAL_CUR]
    movzx ecx, byte [CAL + ecx + 1]
    push ecx
    call eax
    add esp, 4
.nt:
%endif
    popad
    ret

ct_newcup:                              ; 4.0.5 (world_sc_bra, FLAMENGO 3rd in its Libertadores group): slot 3 changes
    pushad                              ; CUP - its long name (the slot's +27h, absolute) is not the new contest's
    mov esi, [SLOT3 + 27h]              ; ([A0R] +5 + [+5], STR_BASE-relative) - the old cup's slot-3 calendar entries
    test esi, esi                       ; still to come (the Libertadores' knockout days, set at the season start) are
    jz .x                               ; removed. The game plays a slot-3 entry whatever its round byte (FEh, as
                                        ; gplay's gp_calold, still played the R16 1st leg at the old week) and
                                        ; cseg_8BC06 finds a round's entry by (slot, round): the Sudamericana's R16 /
                                        ; SF (the same round bytes) went into the Libertadores' ones - a decided tie's
                                        ; entry left in the calendar, PARTITA on its result screen for ever
    mov edi, [A0R]
    movzx eax, byte [edi + 5]
    mov edi, [edi + 5 + eax]
    add edi, STR_BASE_
    mov ecx, 40
.c: mov al, [esi]
    cmp al, [edi]
    jne .new
    test al, al
    jz .x
    inc esi
    inc edi
    loop .c
    jmp .x
.new:
    mov esi, CAL                        ; (the calendar's end: after its count's entries)
    movzx ecx, word [CAL - 4]
.e: test ecx, ecx
    jz .e2
    movzx eax, word [esi + 2]
    test eax, eax
    jz .e2
    add esi, eax
    dec ecx
    jmp .e
.e2:
    mov ebp, esi                        ; ebp = end
    movzx esi, word [CAL_CUR]
    add esi, CAL
.l: cmp esi, ebp
    jae .x
    movzx ebx, word [esi + 2]
    test ebx, ebx
    jz .x
    cmp byte [esi], 3
    je .d
    add esi, ebx
    jmp .l
.d: push esi                            ; (removed, as gplay.c cal_drop: the rest moves down, the count - 1)
    mov edi, esi
    add esi, ebx
    mov ecx, ebp
    sub ecx, esi
    cld
    rep movsb
    pop esi
    sub ebp, ebx
    dec word [CAL - 4]
    jmp .l
.x: popad
    ret

ct_s3out:                               ; 4.3 row 122 (Enzo; MC 27/11 site A): gplay's gp_install is about to reload
    push es                             ; slot 3 (a contest of its own: NZ's championship after the OFC CL's final).
    push ds                             ; The game contest leaving it -> conti.c ct_gamein as ct_daily's .gk would read
    pop es                              ; it on the next day: slot 3's id = the cup's gid first, then its round not in
    cld                                 ; f yet; the winner the club -> won. Called inside gplay's pushad. CT_SEG / the
    mov dword [CT_SPEC], SPEC           ; slot stay: the next ct_daily resumes from the edition (ct_seen differs).
    xor ecx, ecx                        ; nx = none left (FFFFh): gp_install takes this path only once slot 3 has no
    mov dx, [SLOT3 + 39h]               ; day to come (gp_s3busy); the calendar cursor may still be on the final's own
    cmp dx, [SEL]                       ; entry (ct_gscan would return its round: "its other leg", refused)
    jne .w
    inc ecx
.w:
%if S3TRACE_
    call ct_gscan                       ; (CONTI_S3TRACE test builds: CT_SEG +64 = 5Ah, won, slot 3's id, ct_gscan's
    mov byte [CT_SEG + 64], 5Ah         ;  word, ct_gamein's result)
    mov [CT_SEG + 65], cl
    mov dl, [SLOT3 + 2Dh]
    mov [CT_SEG + 66], dl
    mov [CT_SEG + 67], ax
%endif
    push ecx
    push dword 0FFFFh
    movzx eax, byte [SLOT3 + 2Dh]
    push eax
    call CT_GAMEIN
    add esp, 12
%if S3TRACE_
    mov [CT_SEG + 69], al
%endif
    pop es
    ret

ct_gscan:                               ; 4.1.1 -> eax = the round byte (+7) of the club's next slot-3 calendar entry
    push ecx                            ; from the cursor (+5 its matches: the club's, 0 when it is not in that round),
    push esi                            ; FFFFh none
    mov esi, CAL
    movzx ecx, word [CAL - 4]
    movzx eax, word [CAL_CUR]
    add eax, esi
.s0: test ecx, ecx
    jz .none
    cmp esi, eax
    jb .s1
    cmp byte [esi], 3
    jne .s1
    cmp byte [esi + 5], 0
    je .s1
    cmp byte [esi + 7], 0FFh
    je .s1
    movzx eax, byte [esi + 7]
    jmp .r
.s1: push eax
    movzx eax, word [esi + 2]
    test eax, eax
    pop eax
    jz .none
    push edx
    movzx edx, word [esi + 2]
    add esi, edx
    pop edx
    dec ecx
    jmp .s0
.none:
    mov eax, 0FFFFh
.r: pop esi
    pop ecx
    ret

cg_testp: dd 0                          ; (ctgame.patch: cg_selftest in CONTI_CGTEST test builds)
cg_guardp: dd 0                         ; (ctgame.patch: cg_daily - cg_guard, + cg_vtest in CONTI_CGVIEW builds)
ct_on: db 0
ct_live: db 0
align 4
ct_latep: dd 0                          ; (ct_late: the struct whose weeks were moved, its own two in ct_latew)
ct_latew: dw 0
ct_gplace: db 0
ct_gids:
    ;CT_GIDS
ct_awayids:
    ;CT_AWAYIDS
align 4
ct_seen: dd 0, 0
ct_structs:
    ;CT_STRUCTS
ct_names:
    ;CT_NAMES
ct_snames:
    ;CT_SNAMES
ct_rn:                                  ; each cup's rounds' name index (rnames.CT_IDX; 16 per cup, 0 = the game's)
    ;CT_RN
ct_rntie: db 0                          ; (RN_TIE without rnames)
'''


def _world_maps(confs):
    """{association pack key: league team file}, {club key: team word} from the enabled World 2026-27 packs."""
    import mkseason
    files, words = {}, {}
    for pk in mkseason.packs():
        pid = pk.meta.get('id', '')
        if not pid.startswith('world-2026-27-'):
            continue
        key = pid[len('world-2026-27-'):]
        try:
            files[key] = pk.files[pk.league['clubs']][0]
        except (KeyError, TypeError, AttributeError):
            continue
        for k, (fl, n) in getattr(pk, 'where', {}).items():
            words[(key, k)] = fl | n << 8               # (club keys repeat across associations: HURACAN ARG / URU)
            words[k] = None if k in words and words[k] != fl | n << 8 else fl | n << 8
    return files, {k: v for k, v in words.items() if v is not None}


def sdraw_patch(p, ct_place):
    """4.2 P7: conti.c's CT_SDRAW (obj1 .data) -> ctdraw.c's ct_sdraw (obj4, lrank's link). conti linked without it
    would refuse every ED_S draw (-4): an assertion here instead."""
    if 'syms' not in LABELS:
        return
    import cobj
    assert ct_place and ct_place[0] == 4, ('conti: ct_place not linked (lrank)', ct_place)
    cs = LABELS['syms']['CT_SDRAW']
    assert cs[0] == 1 and p.get(1, cs[1], 4) == b'\0' * 4, cs
    p.put(1, cs[1], struct.pack('<I', ct_place[1]))
    cobj.add_ptr(p, cs[1], 4, ct_place[1])
    print(f'exe: conti group draws (4.2 P7) CT_SDRAW obj1+{cs[1]:#x} -> ct_place obj4+{ct_place[1]:#x}')


ROOM_FLOOR = 512                        # (MC 23/11, 43-acladd: conti's obj1 band keeps >= 512 B free in every
                                        #  language - 1,511 B left on IT after force_in's cross branch, +304 B)


def room_check(end, limit, floor=ROOM_FLOOR):
    """conti's obj1 band (spec + C + glue) ends at `end`; the build FAILs under `floor` B left to `limit`"""
    assert limit - end >= floor, (f'conti: {limit - end} B left in its obj1 band, under the {floor} B floor (MC 23/11): '
                                  f'ask MC for room', hex(end), hex(limit))
    return limit - end


def test_room_floor():
    """the band floor and its red twin (MC 23/11): the measured IT room (1,511 B, 467d4c0) passes; the same band
    with a fake +1,100 B of code (411 B left) FAILs; exactly the floor passes, one byte under FAILs"""
    limit = 0xE3000
    assert room_check(limit - 1511, limit) == 1511
    for left in (1511 - 1100, ROOM_FLOOR - 1):
        try:
            room_check(limit - left, limit)
        except AssertionError:
            continue
        raise AssertionError(f'conti room_check: {left} B left passed (the red twin must FAIL)')
    assert room_check(limit - ROOM_FLOOR, limit) == ROOM_FLOOR
    print('PASS: conti band floor 512 B (1,511 B ok; +1,100 B fake and floor - 1 FAIL)')


def patch(p, at, limit, bss_at, area):
    """conti.c + its glue at obj1:at (..limit), .bss at obj2:bss_at; returns the code end. World 2026-27 only."""
    import re
    import cobj
    import nasmcave
    import sacups
    import careerworld as cw
    import engine
    import lib97
    confs = ready()
    files, words = _world_maps(confs)
    spec, assocs, cups = load(confs, files, words, rank_out=True)   # (4.1.1: the ranking table in obj4, d4_patch)
    import drawgate                                     # (4.2 AFC mode, MC 11/11: the group-draw gate, always - cached
    drawgate.gate(confs, cups, assocs, quiet=True)      #  by content in internal/drawgate; a FAIL fails the build)
    spec, assocs, cups = load(confs, files, words, rank_out=True)   # (again: the gate's native run left conti's
                                                                    #  module state at its own test world)
    RANK_OUT[0] = RANK_B[0]                             # (that build's table: later loads overwrite RANK_B)
    d1 = p.le.obj_bytes(1)
    a0 = sacups.regs(d1)['A0']
    A = lambda x: re.escape(struct.pack('<I', x))
    t927 = [m.start() for m in re.finditer(rb'\xc7\x05' + A(a0 + 4) + rb'.{4}\xc7\x05' + A(a0 + 12) + rb'.{4}\xc7\x05' +
                                           A(a0 + 8) + rb'.{4}\xa1' + A(a0 + 8) + rb'\x83\xc0\x6d', d1, re.S)]
    t939 = [m.start() for m in re.finditer(rb'\xa0.{4}\xa2' + A(a0 - 32) + rb'\x66\x81\x25' + A(a0 - 32) +
                                           rb'\xff\x00\x66\xc1\x25' + A(a0 - 32) + rb'\x02\xc7\x05' + A(a0), d1, re.S)]
    assert len(t927) == 1 and len(t939) == 1, (t927, t939)
    calls = lambda t: [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == t]
    c927, c939 = calls(t927[0]), calls(t939[0])
    assert len(c927) == 2 and len(c939) == 2, (c927, c939)
    obj = cobj.compile_c(os.path.join(ROOT, 'tools', 'conti.c'),
                         ['-DCONTI_G1'] if os.environ.get('CONTI_G1_TEST') else [])   # (test builds: the old goals model)
    syms, end, bss = cobj.link(p, obj, at, (2, bss_at), limit=limit)
    assert bss <= BSS, hex(bss)
    q = cw._qual_sites(d1, p)
    symbols = {'DIY': (2, lib97._sites(p)[3] + 0x41F), 'STAND': q['STAND'], 'CUPREC': q['CUPREC'],
               'SEL': (2, sacups.SEL_ADDR[0]), 'HOLD_CC': q['HOLD_CC'], 'SPEC': (1, (end + 15) & ~15), 'C927A2': (1, t927[0]),
               'C93974': (1, t939[0]), 'CT_SPEC': syms['CT_SPEC'], 'CT_TABLE': syms['ct_table'],
               'CT_BEGIN': syms['ct_begin'], 'CT_COUNTRY': syms['ct_country'], 'CT_GO': syms['ct_go'],
               'CT_W': syms['CT_W'],                    # (4.2 ctworld: the active world, the save's world byte)
               'CT_SLTW': (cw.LABELS['sites']['slt'][0], cw.LABELS['sites']['slt'][1] + cw.WORLD_BYTE)}
    lp = []
    for ci, off, lst, n in STRUCTS:                     # the contests' lists (conti.c writes the main rounds there)
        symbols[f'LIST{ci}'] = (1, lst)
        lp.append(f'    mov dword [CT_LP + {4 * ci}], LIST{ci}')
    symbols['CT_LP'] = syms['CT_LP']
    import uefaq
    u = uefaq.SYMS
    assert u, 'conti phase B: uefaq (the daily site, slot 3) first'
    for i, (ci, off, lst, n) in enumerate(STRUCTS):
        symbols[f'XST{i}'] = (1, off)
    symbols.update({k: u[k] for k in ('SLOT3', 'CAL', 'CAL_CUR', 'STAGE_G', 'D0R', 'D1R', 'D2R', 'C8B2D3', 'A0R',
                                      'E092F', 'CUP_KIND')})
    import sacups
    symbols['STR_BASE_'] = (2, sacups.STR_BASE)
    symbols['KOLOSE_'] = (0, int(bool(os.environ.get('CONTI_KOLOSE'))))   # (test builds only)
    symbols['S3TRACE_'] = (0, int(bool(os.environ.get('CONTI_S3TRACE'))))   # (test builds only: ct_s3out's trace)
    symbols['KOWIN_'] = (0, int(bool(os.environ.get('CONTI_KOWIN'))))     # (test builds only)
    symbols['CGTEST_'] = (0, int(bool(os.environ.get('CONTI_CGTEST'))))   # (test builds only: ctgame's self-test)
    if os.environ.get('CONTI_KOLOSE'):
        print('exe: CONTI_KOLOSE (test build: the career club loses its conti ties)')
    symbols.update(NEXT_DAILY=u['uq_daily'], TIE=(1, TIE[0]), TIE_ID=(0, p.get(1, TIE[0], 1)[0]),
                   TIE_D7=(0, D7_BASE[0] + len(STRUCTS)), CT_D7=(0, D7_BASE[0]), CT_SEG=syms['CT_SEG'], CT_NS=(0, len(STRUCTS)),
                   CT_ED=syms['CT_ED'], CT_RESULT=syms['ct_result'], CT_GAMEIN=syms['ct_gamein'], CT_RESUME=syms['ct_resume'],
                   CT_NEW1=syms['ct_new1'], CT_LOAD1=syms['ct_load1'], W_LPW=(1, cw.LABELS['w_lpw']))
    import lp36
    ls = lp36.LABELS['symbols']
    ids = [p.get(1, off, 1)[0] for _, off, _, _ in STRUCTS] + [p.get(1, TIE[0], 1)[0]]
    symbols.update(LPDIY=ls['DIY'], LPDIYC=ls['DIYCOPY'], SELTEAMS=ls['SELTEAMS'], C8A2CE=ls['C8A2CE'],
                   CT_GEND=syms['ct_gend'], CT_GPRE=syms['ct_gpre'], CT_NG=(0, len(ids)), LP_OURS=(1, lp36.LABELS['lp_copy_ours']),
                   LP_DRAW0=(1, lp36.LABELS['lp_draw']))
    asm = nasmcave.sub(GLUE, "    ;CT_GIDS", '    db ' + ', '.join(str(i) for i in ids))
    asm = nasmcave.sub(asm, "    ;CT_AWAYIDS", '    db ' + ', '.join(str(i) for i in AWAY_IDS + [0]))
    symbols['CT_NA'] = (0, len(AWAY_IDS))
    asm = nasmcave.sub(asm, "    ;CT_LP", "\n".join(lp))
    asm = nasmcave.sub(asm, "    ;CT_STRUCTS", "\n".join(f'    dd XST{i}' for i in range(len(STRUCTS))) or '    dd 0')
    asm = nasmcave.sub(asm, "    ;CT_NAMES", "\n".join(f'    dd {r}' for r in NAMES) or '    dd 0')
    asm = nasmcave.sub(asm, "    ;CT_SNAMES", "\n".join(f'    dd {r}' for r in SNAMES) or '    dd 0')
    import rnames
    rn = [rnames.CT_IDX.get((ci, j), 0) for ci in range(16) for j in range(16)]
    asm = nasmcave.sub(asm, "    ;CT_RN", '    db ' + ', '.join(map(str, rn)))
    if 'RN_TIE' in rnames.LABELS:
        symbols['RN_TIE'] = (1, rnames.LABELS['RN_TIE'])
    else:
        asm = nasmcave.sub(asm, '[RN_TIE]', '[ct_rntie]')
    bad = {k: v for k, v in symbols.items() if not (isinstance(v, tuple) and isinstance(v[1], int))}
    assert not bad, bad
    spec_at = (end + 15) & ~15                          # (the spec in our own pages: the obj2 string area is
    p.put(1, spec_at, spec)                             # nearly full with five confederations' names)
    glue = (spec_at + len(spec) + 15) & ~15
    code, fix = nasmcave.assemble(asm, glue, symbols)
    lab = nasmcave.labels(asm, glue, symbols)
    print(f'exe: conti spec obj1+{spec_at:#x} ({len(spec)} B), code obj1+{glue:#x} ({len(code)} B), '
          f'{limit - glue - len(code)} B left to obj1+{limit:#x} (floor {ROOM_FLOOR} B)')
    room_check(glue + len(code), limit)
    p.put(1, glue, code)
    for off, tobj, toff in fix:
        cobj.add_ptr(p, glue + off, tobj, toff)
    import gplay                                        # 4.3 row 122: gplay's gp_install calls ct_s3out before it
    gs = gplay.LABELS.get('GP_S3OUTP')                  # reloads slot 3 (GP_S3OUTP 0: no conti, no call)
    if isinstance(gs, int):
        assert p.get(1, gs, 4) == b'\0' * 4, hex(gs)
        p.put(1, gs, struct.pack('<I', lab['ct_s3out']))
        cobj.add_ptr(p, gs, 1, lab['ct_s3out'])
        print(f'exe: conti ct_s3out obj1+{lab["ct_s3out"]:#x} <- gplay GP_S3OUTP obj1+{gs:#x}')
    rel = lambda a, to: struct.pack('<i', to - (a + 5))
    for c in c927:
        p.put(1, c + 1, rel(c, lab['ct_tab']))
    for c in c939:
        p.put(1, c + 1, rel(c, lab['ct_ctry']))
    import historic
    for at, fn in ((lp36.LABELS['CT_GEND_V'], 'ct_gend'), (historic.LBL['LP_CHK_V'], 'ct_chk'),
                   (historic.LBL['LP_DRW_V'], 'ct_drw')):      # (lp36's group end, historic's draw check / draw)
        p.retarget(1, at, 1, lab[fn])
        p.put(1, at, struct.pack('<I', lab[fn]))
    pp = sacups.CT_PRE_PTR[0]                           # (the season start's chain calls ct_pre through it)
    p.put(1, pp, struct.pack('<I', lab['ct_pre']))
    cobj.add_ptr(p, pp, 1, lab['ct_pre'])
    site = u['DAILY_SITE']                              # (the daily site: ours first, then uefaq's uq_daily)
    p.put(1, site + 1, rel(site, lab['ct_daily']))
    a = cw.LABELS['w_ct_fill']
    p.put(1, a, b'\xe9' + rel(a, lab['ct_fill']))
    a = cw.LABELS['w_ct_away']                          # (4.0.2: continental cups' away goals in a world without them)
    p.put(1, a, b'\xe9' + rel(a, lab['ct_away']))
    assert struct.unpack('<I', p.get(1, syms['CT_LAYOUT'][1] + 4, 4))[0] == ST_SIZE      # (engine item 'CT')
    engine.ITEM_AT['CT'] = syms['CT_ST']
    assert struct.unpack('<I', p.get(1, syms['CT_LAYOUT'][1] + 80, 4))[0] == ED_SIZE
    if 'CE' in engine.SAVE_ITEMS:
        engine.ITEM_AT['CE'] = syms['CT_ED']
    engine.CALL_AT['ct_new'] = (1, lab['ct_new'])       # (4.0.6 B2: patch.py registers it, engine.after_new)
    engine.CALL_AT['ct_load'] = (1, lab['ct_load'])     # (B2 M3: engine.after_load)
    LABELS.update(lab, syms=syms, assocs=assocs, cups=cups, SPEC=symbols['SPEC'])   # (4.0.6 SPEC: ctview)
    print(f'exe: other confederations\' cups (conti.c): {len(cups)} cups of {", ".join(confs)}, '
          f'{len(assocs)} associations, spec {len(spec)} B; C obj1+{at:#x}..{end:#x}, glue ..{glue + len(code):#x}, '
          f'bss obj2+{bss_at:#x} ({bss} B); ct_gend C obj1+{syms["ct_gend"][1]:#x} glue {lab["ct_gend"]:#x}, '
          f'ct_daily {lab["ct_daily"]:#x}, ct_gplace {lab["ct_gplace"]:#x}, ct_gend.n {lab.get("ct_gend.n", 0):#x}')
    return glue + len(code)


# --- season 1: the 2027 editions' main rounds at build time ---------------------------------------------------------
def d4_patch(p):
    """4.1.1: the ranking table (CT_RK) and the 4.1 build's season-1 lists + 2027 winners (CT_S1R0 / CT_S1H0) at
    obj4:swreg.CONTI4_AT (..CONTI4_END), conti.c's pointers (obj1 .data) to them; the range must still be free (zero). Returns its end."""
    import swreg
    D4_AT, D4_END = swreg.CONTI4_AT, swreg.CONTI4_END
    if 'syms' not in LABELS:
        return D4_AT
    import cobj
    import uprize
    at = D4_AT
    assert p.le.obj(4).npages * 0x1000 >= D4_END, ('conti d4: obj4 pages', p.le.obj(4).npages)
    up = uprize.LABELS.get('END2')                      # (uprize part 2's end: below conti's data)
    assert up is None or up[1] <= D4_AT, ('conti d4: uprize part 2 ends past swreg.CONTI4_AT', hex(up[1]))
    frz = s1_frozen_on()
    for sym, data in (('CT_RK', RANK_OUT[0]), ('CT_S1R0', S1_OLD[0]), ('CT_S1H0', S1_OLD[1])):
        if not data:
            assert not frz, f'conti d4: frozen block {sym} not built on release data'
            continue
        if frz:
            bad = s1_frozen(sym, data)
            assert not bad, bad
        assert at + len(data) <= D4_END and not any(p.get(4, at, len(data))), ('conti d4: obj4 room', sym, hex(at))
        p.put(4, at, data)
        cs = LABELS['syms'][sym]
        assert cs[0] == 1 and p.get(1, cs[1], 4) == b'\0' * 4, cs
        p.put(1, cs[1], struct.pack('<I', at))
        cobj.add_ptr(p, cs[1], 4, at)
        at = (at + len(data) + 3) & ~3
    if frz:
        print('exe: conti frozen obj4 blocks CT_RK / CT_S1R0 / CT_S1H0 = the shipped bytes since REL411 (S1_FROZEN)')
    print(f'exe: conti 4.1.1 data obj4+{D4_AT:#x}..{at:#x} (uprize part 2 to {up[1] if up else 0:#x}; ranking {len(RANK_OUT[0])} B, 4.1 '
          f'season 1 {len(S1_OLD[0])} + {len(S1_OLD[1])} B; {D4_END - at} B left to obj4+{D4_END:#x})')
    return at


def s1_patch(p, at):
    """4.0.6 B2: the season-1 block at obj3:at (the chain's end), conti.c's CT_S1 pointing at it; returns the end."""
    b = S1_BLOCK[0]
    if not b or 'syms' not in LABELS:
        return at
    import cobj
    for sym, data in (('CT_S1', b),):
        if not data:
            continue
        assert not any(p.get(3, at, len(data)))
        p.put(3, at, data)
        cs = LABELS['syms'][sym]
        assert cs[0] == 1 and p.get(1, cs[1], 4) == b'\0' * 4, cs
        p.put(1, cs[1], struct.pack('<I', at))
        cobj.add_ptr(p, cs[1], 3, at)
        print(f'exe: conti {sym} obj3+{at:#x} ({len(data)} B)')
        at += len(data)
    return at


def season1(confs, files, words, seed=2027, stand_ins_only=False, norank=False):
    """{(conf, cup key): [team words of the main round, in the drawn order]} from the access files' entrants_season1
    (data: the real 2027 entrants where known, else the access list on the starting tables). Rounds before the main
    one are simulated here (seeded, 50/50 or by the ranking); a vacant holder place (holders_season1 None: the 2026
    finals come after the release) goes to the best-placed club not in any cup of the top-ranked associations (BRA,
    ARG, ...; in turn: the first BRA, the second ARG), the same clubs stand in as the Recopa's pair; from 4.1.1 the
    association's best-ranked free club (CONMEBOL ranking), else its best placed. Declared in the notes."""
    import random
    rnd = random.Random(seed)
    out = {}
    for conf in confs:
        fm, ac = _read(conf, 'format'), _read(conf, 'access') or {}
        acc = {c['key']: c for c in ac.get('cups', [])}
        rank = {} if norank else ranking(ac, words)   # (norank: the 4.1 build's - its table never matched)
        top = sorted({e['assoc'] for c in acc.values() for e in c.get('entrants_season1') or []},
                     key=lambda a: ('bra', 'arg').index(a) if a in ('bra', 'arg') else 9)
        taken = {words[(e['assoc'], e['club'])] for c in acc.values() for e in c.get('entrants_season1') or []
                 if (e['assoc'], e['club']) in words}   # (a test world without some of the clubs)

        def stand_in(i):
            for d in range(len(top)):                   # (a test world: an association may have no free club left)
                a = top[(i + d) % len(top)]
                free = [w for k, w in words.items() if isinstance(k, tuple) and w & 0xFF == files[a] and w not in taken]
                if free:                                # (4.1.1: its best-ranked free club, else the best placed)
                    return min(free, key=lambda w: (-rank.get(w, 0), w >> 8))
            return None

        subs = []
        extra = {}                                      # (cup key, round key) -> words moved in (losers, holders)
        afile = {v: k for k, v in files.items()}
        held = {}
        for c in fm['cups']:
            a = acc.get(c['key'], {})
            own = a.get('holder_rule', 'own_place' if conf == 'caf' else 'extra') == 'own_place'
            for h, w in (a.get('holders_season1') or {}).items():
                if w is None:
                    if own:                             # (CAF: no extra place for a holder)
                        continue
                    w = held.get(h) or stand_in(len(subs))
                    if w is None:
                        print(f"conti: season 1 {conf} {c['key']}: no stand-in for the holder {h} in this world, skipped")
                        continue
                    if w not in subs:
                        taken.add(w)
                        subs.append(w)
                else:
                    w = words.get(w)
                    if w is None:
                        continue
                held[h] = w
                rk = (a.get('access') or {}).get('holders', {}).get(h)
                if rk:
                    extra.setdefault((c['key'], ALIAS.get(rk, rk)), []).append(w)
        if stand_ins_only:
            res = {}
            for (ck, rk), ws in extra.items():
                res[(conf, ck, rk)] = [(w, afile.get(w & 0xFF, '?')) for w in ws]
            for c in fm['cups']:                        # (the Recopa: the two stand-in holders)
                if not acc.get(c['key'], {}).get('entrants_season1') and len(c['rounds']) == 1 and len(subs) >= 2 \
                        and not any(k[0] == c['key'] for k in extra):
                    res[(conf, c['key'], c['rounds'][0]['key'])] = [(w, afile.get(w & 0xFF, '?')) for w in subs[:2]]
            out.update(res)
            continue
        for c in fm['cups']:
            a = acc.get(c['key'], {})
            j0 = main_round(c)
            rk = {r['key']: r for r in c['rounds']}
            ent = {}
            for e in a.get('entrants_season1') or []:
                r = ALIAS.get(e['round'], e['round'])
                if (e['assoc'], e['club']) not in words:   # (a test world without the club: the round's fill takes over)
                    print(f"conti: season 1 {conf} {c['key']}: {e['assoc']} {e['club']} not in this world, skipped")
                    continue
                ent.setdefault(r, []).append((words[(e['assoc'], e['club'])], e['assoc']))
            if not ent and not any(k[0] == c['key'] for k in extra):
                if c['key'] == 'rec' and len(subs) >= 2:
                    out[(conf, c['key'])] = subs[:2]
                continue
            if c['key'] == 'rec' and not ent and len(subs) >= 2:
                out[(conf, c['key'])] = subs[:2]
                continue
            asc = {w: e for r in ent.values() for w, e in r}
            for w in [x for v in extra.values() for x in v]:
                asc.setdefault(w, next((k for k, f in files.items() if f == w & 0xFF), '?'))
            win = []
            for j, rd in enumerate(c['rounds'][:j0 + 1]):
                field = win + [w for w, _ in ent.get(rd['key'], [])] + extra.get((c['key'], rd['key']), [])
                if j == j0:
                    break
                d = rd.get('draw') or {}
                if isinstance(d, dict) and d.get('kind') == 'same_assoc_pairs':
                    by = {}
                    for w in field:
                        by.setdefault(asc[w], []).append(w)
                    field = [w for v in by.values() for w in v]
                else:
                    field = sorted(field, key=lambda w: -rank.get(w, 0))
                    h = len(field) // 2
                    field = [x for t in zip(field[:h], rnd.sample(field[h:], h)) for x in t]
                assert len(field) % 2 == 0, (c['key'], rd['key'], len(field))
                win, lose = [], []
                for x, y in zip(field[::2], field[1::2]):
                    rx, ry = rank.get(x, 1), rank.get(y, 1)
                    wx = rnd.random() < rx / (rx + ry)
                    win.append(x if wx else y)
                    lose.append(y if wx else x)
                lt = (c.get('losers') or {}).get(rd['key'])
                if lt:
                    ck, rr = lt.split(':')
                    extra.setdefault((ck, rr), []).extend(lose)
            rd = c['rounds'][j0]
            if rd['kind'] == 'groups':
                n, g = rd['groups'] * rd['size'], rd['groups']
                assert len(field) == n, (c['key'], len(field), n)
                rule = (rd.get('draw') or {}).get('same_assoc', 'no')
                direct = {w for w, _ in ent.get(rd['key'], [])}
                order = sorted(field, key=lambda w: (-rank.get(w, 0), w not in direct))
                pots = [order[i * g:(i + 1) * g] for i in range(rd['size'])]
                groups = None
                for _ in range(2000):
                    gs = [[] for _ in range(g)]
                    ok = True
                    for pi, pot in enumerate(pots):
                        for w in rnd.sample(pot, g):
                            free = [i for i in range(g) if len(gs[i]) == pi and (rule == 'allow' or not any(
                                asc[w] == asc[x] and (rule == 'no' or (w in direct and x in direct)) for x in gs[i]))]
                            if not free:
                                ok = False
                                break
                            gs[rnd.choice(free)].append(w)
                        if not ok:
                            break
                    if ok:
                        groups = gs
                        break
                assert groups, (c['key'], 'no draw')
                out[(conf, c['key'])] = [w for gr in groups for w in gr]
            else:
                out[(conf, c['key'])] = field
    return out


def season1_native(confs, files, words, old=False):
    """{(conf, cup key): [team words of the main round, drawn]}: conti.c itself on data's season-1 entrants (the
    access files' entrants_season1 + holders_season1, the guests' season1), natively at the build: the rounds before
    the main one simulated (strength: none, 50/50), the same draws / byes / fills as in the game. Vacant season-1
    holder places: the best-placed clubs in no cup of the top associations (season1()'s stand-ins)."""
    import ctypes
    L = _native()
    ctypes.c_ubyte.in_dll(L, 'CT_NOR').value = 1 if old else 0   # (old: the 4.1 build's run - no ED_R)
    out = {}
    for conf in confs:
        fm, ac = _read(conf, 'format'), _read(conf, 'access') or {}
        if all(c.get('stepladder') for c in fm['cups']):
            continue                                    # (the Intercontinental: no contest of its own)
        acc = {c['key']: c for c in ac.get('cups', [])}
        s1 = {}
        for c in fm['cups']:
            for e in (acc.get(c['key'], {}).get('entrants_season1') or []):
                w = words.get((e['assoc'], e['club']))
                if w is not None:
                    s1.setdefault((conf, c['key'], e['round']), []).append((w, e['assoc']))
        base = season1([conf], files, words, stand_ins_only=True, norank=old)
        for (cf, ck, rk), ws in base.items():
            s1.setdefault((cf, ck, rk), []).extend(ws)
        spec, assocs, cups = load([conf], files, words, s1=s1)
        lay = (ctypes.c_uint32 * 22).in_dll(L, 'CT_LAYOUT')
        buf = ctypes.create_string_buffer(spec, len(spec))
        ctypes.c_void_p.in_dll(L, 'CT_SPEC').value = ctypes.addressof(buf)
        ctypes.memset(ctypes.addressof(ctypes.c_ubyte.in_dll(L, 'CT_IN')), 0, lay[0])
        lists = [(ctypes.c_uint16 * 32)(*([0xFFFF] * 32)) for _ in cups]
        lp = (ctypes.c_void_p * 16).in_dll(L, 'CT_LP')
        for i in range(16):
            lp[i] = ctypes.addressof(lists[i]) if i < len(cups) else None
        L.ct_season()
        o, ib = bytes((ctypes.c_ubyte * lay[2]).in_dll(L, 'CT_OUT')), bytes((ctypes.c_ubyte * lay[0]).in_dll(L, 'CT_IN'))
        ed = bytes((ctypes.c_ubyte * lay[20]).in_dll(L, 'CT_ED'))
        ne = struct.unpack_from('<H', ed, 2)[0]
        for cf, ck in cups:                             # (B2: the clubs entering after the main round, as built)
            S1_ED[(cf, ck)] = {'main': [], 'later': []}
        for k in range(ne):
            w, cr, sv = struct.unpack_from('<HBH', ed, 60 + 5 * k)
            if cr == 0xFF or (cr >> 4) >= len(cups):
                continue
            cf, ck = cups[cr >> 4]
            c = next(x for x in fm['cups'] if x['key'] == ck)
            if c.get('stepladder') or (cr & 15) > main_round(c):
                S1_ED[(cf, ck)]['later'].append((cr & 15, w, sv >> 12))
        for i, (cf, ck) in enumerate(cups):             # (the 2027 editions' winners: the first season end's holders)
            w = struct.unpack_from('<H', o, lay[8] + 2 * i)[0]
            if w:
                cid, ca, _, cs = struct.unpack_from('<HBBI', ib, lay[7] + 12 * (w - 1))
                S1_HOLD[(cf, ck)] = (cid, assocs[ca] if ca < len(assocs) else '?', cs)
        for i, (cf, ck) in enumerate(cups):
            c = next(x for x in fm['cups'] if x['key'] == ck)
            rd = c['rounds'][main_round(c)]
            n = rd['groups'] * rd['size'] if rd['kind'] == 'groups' else 2 ** (len(c['rounds']) - main_round(c))
            ws = list(lists[i])[:n]
            if any(w != 0xFFFF for w in ws):
                out[(cf, ck)] = ws
                S1_ED[(cf, ck)]['main'] = ws
        for i in range(16):
            lp[i] = None
    return out



def season1_old(confs, files, words):
    """4.1.1: the season-1 block and 2027 winners a 4.1 build made (ED_R off: one draw, squad strength, the empty
    ranking) into S1_OLD, for the season-1 editions of 4.1 saves (conti.c CT_S1R0 / CT_S1H0: they replay as they
    began); S1_ED / S1_HOLD / S1_BLOCK cleared for the build's own run after it."""
    S1_ED.clear()
    S1_HOLD.clear()
    season1_native(confs, files, words, old=True)
    load(confs, files, words)
    S1_OLD_FULL[0] = S1_BLOCK[0]                        # (the whole block 4.1 built: its sha1 checked at the build)
    b = S1_BLOCK[0]                                     # (kept: its main-round lists only - an old save has its own
    n = struct.unpack_from('<H', b, 2)[0] if b else 0   # entries, conti.c s1list reads past n = 0 - and the winners)
    S1_OLD[0] = b[:2] + struct.pack('<H', 0) + b[4:8] + b[8 + 5 * n:] if b else b''
    S1_OLD[1] = S1_HB[0]
    S1_ED.clear()
    S1_HOLD.clear()
    S1_BLOCK[0] = S1_HB[0] = b''
    ctypes_lib = getattr(_native, 'last', None)
    if ctypes_lib is not None:
        import ctypes
        ctypes.c_ubyte.in_dll(ctypes_lib, 'CT_NOR').value = 0

# --- the career club's contests (the slot-3 chain) --------------------------------------------------------------------
IDS = [0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD0, 0xD1, 0xDA, 0xDD, 0xDE, 0xDF, 0xEC, 0xED, 0xEE, 0xEF]   # (mkseason.RESERVED_IDS)
STRUCTS = []                            # [(cup index, struct offset, team list offset, list length)]
AWAY_IDS = []                           # 4.0.2: contest ids of the cups whose two-legged rounds keep away goals
D7_BASE = [0]                           # (patch.py: sacups' D7 / E092F of the first one)
NAMES = []                              # each cup's name (rel to sacups.STR_BASE)
SNAMES = []                             # its short name, the career calendar's first line (complist.fit_short, 70 px)
TIE = [None]                            # the ties' contest (obj1), D7 = D7_BASE + len(STRUCTS)
CUPROUNDS = []                          # each cup's rounds (format), by cup index: rnames' names per round
SROUNDS = []                            # per struct: the round index of its rounds / stages (rnames' RN_CTMAP)
SKINDS = []                             # per struct: 1 type 1 (a knockout), 2 type 2 (groups + knockouts)


def _short(c, lang):
    """A cup's short name for the career calendar's first line: fitted before the (C) / (F) marker (CAL_PX)."""
    import complist
    sh = complist.cal_label(complist.fit_short((c['names'].get(lang) or c['names']['en'])[1]), f"conti {c['key']} {lang}")
    return sh.encode('latin1')


def _legs(rd):
    """The game's round byte: bits 7-6 legs (2), 5-4 extra time, 3-2 penalties."""
    if rd.get('legs', 2) == 2:
        return 0x94 if level(rd) in ('et_pens', 'away_et_pens') else 0x84
    return 0x14


def _month(m):                          # the contest's months: x 8 from January, a season's Jan-Jul in the next year
    return (m - 1 + (12 if m < 8 else 0)) * 8


def _league_cal(ng):
    """A league stage's calendar in each region of 16 (4 pots of 4: the contest list's order): every club 2 opponents
    of each pot, one at home, one away (a 4-cycle in its own pot), 8 matchdays of 8 matches, built directly: the pots
    paired 3 ways (AB CD / AC BD / AD BC), each pairing 2 days (P_i v Q_i, then Q_i+1 v P_i), then the own-pot
    cycle in 2 days; lp36's fixture order (match m = 2 * pair + group, day = m / (8 * groups))."""
    pot = lambda q, i: 4 * q + i % 4
    days = []
    for pairs in (((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2))):
        days.append([(pot(a, i), pot(b, i)) for a, b in pairs for i in range(4)])
        days.append([(pot(b, i + 1), pot(a, i)) for a, b in pairs for i in range(4)])
    days.append([(pot(q, i), pot(q, i + 1)) for q in range(4) for i in (0, 2)])
    days.append([(pot(q, i), pot(q, i + 1)) for q in range(4) for i in (1, 3)])
    for d in days:
        assert len(d) == 8 and len({c for m in d for c in m}) == 16
    return [(h + 16 * g, a + 16 * g) for d in days for (h, a) in d for g in range(ng)]


def groups_body(euro, cid, rounds, j, key=''):
    """A group stage (round j) as a type-2 contest's header (the game's Champions Cup's, euro = its 47 bytes): the
    groups, then the cup's last <= 4 knockout rounds after it as stages; -> (39 bytes + name pointers to come, clubs).
    conti.structs' main rounds; 4.0.6 ctgame's other group stages (the view's contests)."""
    rd, last = rounds[j], rounds[-1].get('month') or 5
    body = bytearray(euro)
    body[0] = cid
    n = rd['groups'] * rd['size']
    ko = [r for r in rounds[j + 1:] if r['kind'] == 'ko'][-4:]
    kn = len(ko)                                # (stages: the groups, then kn knockout rounds of
    st = [1 + kn, n, rd['groups'], rd['size']]  # 2^kn .. 2 clubs; the winners count; a round byte per
    for t in range(kn):                         # stage from +22h: the groups' 0, then the knockouts')
        st += [2 ** (kn - t), 0, 2 ** (kn - t)]
    st += [1] + [0] * (20 - len(st) - 1)
    st += [0] + [_legs(r) for r in ko] + [0] * (4 - kn)
    assert len(st) == 0x27 - 0x0e and 1 <= kn <= 4, (key, kn, len(st))
    body[0x0e:0x27] = bytes(st)
    body[9] = 0                                 # (every round through the game's own draw: our list order)
    body[3], body[4] = _month((rd.get('months') or [10])[0]), _month(last)
    return body, n


def structs(p, area, lang, at):
    """The career club's contests (one per cup: its main round as the game's own contest) at obj1:at; returns (end,
    [(1, struct offset)], [euro rank per struct]) for sacups' slot-3 chain (D7 / E092F = 6 + index)."""
    import sacups
    import mkseason
    confs = ready()
    used = {int(str(c['id']), 16) for pk in mkseason.packs() if pk.meta.get('id', '').startswith('world-2026-27-')
            for c in pk.meta.get('competitions', []) if c.get('id')}
    assert not used & set(IDS), ('conti: World 2026-27 packs use its contest ids', sorted(used & set(IDS)))
    d2 = p.le.obj_bytes(2)
    euro = sacups.unique(d2, sacups.EUROCUP_HDR)
    cwc = sacups.unique(d2, sacups.CWC_HDR)
    out, kinds = [], []
    STRUCTS.clear()
    AWAY_IDS.clear()
    NAMES.clear()
    SNAMES.clear()
    CUPROUNDS.clear()
    SROUNDS.clear()
    SKINDS.clear()
    files, words = _world_maps(confs)
    if os.environ.get('CONTI_S1', '1') == '1':          # 4.1.1: the 4.1 build's season-1 block first (4.1 saves'
        season1_old(confs, files, words)                # season-1 editions replay from it)
        import hashlib
        got = (hashlib.sha1(S1_OLD_FULL[0]).hexdigest(), hashlib.sha1(S1_OLD[1]).hexdigest())
        sp = os.environ.get('SEASON_PACKS', '')
        guests = os.environ.get('GUESTS_DATA') or os.environ.get('CONTI_GUEST')   # (4.1.1 MC 11/11: a test build's guests
        if S1_OLD_DATA in sp and not guests:            # rebuild the block by construction: the WARNING branch)
                                                        # (4.1's own world data: the very bytes 4.1 shipped)
            assert got == S1_OLD_SHA, ('conti: the 4.1 season-1 block rebuilt differently', got)
        # (other world data: S1_OLD_FULL differs - its stripped entries -; the shipped bytes are pinned instead:
        # S1_FROZEN, asserted in d4_patch - 4.3, MC 27/11; the WARNING line it replaces is gone)
    first = season1_native(confs, files, words)         # (the 2027 editions' main rounds: the contests' lists)
    ci = 0
    for conf in confs:
        for k, c in enumerate(c for c in _read(conf, 'format')['cups'] if supported(c)):
            CUPROUNDS.append(c['rounds'])
            SNAMES.append(area.add(_short(c, lang) + b'\0') - sacups.STR_BASE)
            if c.get('stepladder'):                     # (the Intercontinental: its games as ties only; its name)
                nm = (c['names'].get(lang) or c['names']['en'])[0].upper().encode('latin1')[:30]
                NAMES.append(area.add(nm + b'\0') - sacups.STR_BASE)
                ci += 1
                continue
            assert ci < len(IDS), 'conti: more cups than ids'
            cid, j0 = IDS[ci], main_round(c)
            rd, rounds = c['rounds'][j0], c['rounds']
            nm = (c['names'].get(lang) or c['names']['en'])[0].upper().encode('latin1')[:30]
            rel = area.add(nm + b'\0') - sacups.STR_BASE
            last = rounds[-1].get('month') or 5
            if rd['kind'] == 'league_stage':            # (ACLE: each region a group of 16, 8 matchdays from a fixed
                import lp36                             # calendar - lp36's fixture contests, any first club)
                lp36.FIXTURES[(cid, (0xFF, 0xFF))] = (rd['groups'], rd['size'], 8, _league_cal(rd['groups']))
            if rd['kind'] in ('groups', 'league_stage'):
                body, n = groups_body(d2[euro:euro + 47], cid, rounds, j0, c['key'])
                ko = [r for r in rounds[j0 + 1:] if r['kind'] == 'ko'][-4:]
                name_at = 39
            else:
                ko = rounds[j0:]
                n = 2 ** len(ko)
                body = sacups.knockout16(d2[cwc:cwc + 28], cid, n, tuple(_legs(r) for r in ko))
                body[3], body[4] = _month(rd.get('month') or 8), _month(last)
                if body[4] <= body[3]:                  # (a one-round cup, the Recopa / CAF Super Cup: a month's window,
                    body[4] = body[3] + 8               # as the game's Intercontinental 58h / 60h)
                name_at = len(body)
            if rd['kind'] == 'groups':                  # (away goals after 90': the type-2 header's byte; a knockout
                body[0x0a] = 1 if any(level(r) in AWAY for r in rounds) else 0   # header's +0Ah is its
                                                                                              # clubs: CONCACAF had 1)
            ws = list(first.get((conf, c['key'])) or [])
            assert len(ws) in (0, n), (c['key'], len(ws), n)
            ws = guest_sub(c['key'], ws, rd) or [0xFFFF] * n
            blob = bytes(body[:name_at]) + struct.pack('<II', rel, SNAMES[-1]) + struct.pack(f'<{n}H', *ws)
            assert blob[5] + 5 == name_at and blob[7] + 7 == name_at + 8, c['key']
            p.put(1, at, blob)
            NAMES.append(rel)
            STRUCTS.append((ci, at, at + name_at + 8, n))
            if any(level(r) in AWAY and r.get('legs', 2) == 2 for r in rounds):
                AWAY_IDS.append(cid)
            if rd['kind'] == 'groups':
                SROUNDS.append([j0] + [rounds.index(r) for r in ko])
                SKINDS.append(2)
            else:
                SROUNDS.append(list(range(j0, len(rounds))))
                SKINDS.append(1)
            out.append(at)
            kinds.append(min(k, 2))                         # (the trophy's rank: the first cup as the Champions Cup)
            at += (len(blob) + 3) & ~3
            ci += 1
    # phase B: the career club's ties (a qualifying round, a knockout round before the main one): one 2-club
    # knockout contest, rewritten by the glue for each tie (its cup's name, the two clubs, the round byte, months)
    body = sacups.knockout16(d2[cwc:cwc + 28], IDS[len(out)], 2, (0x84,))
    rel = NAMES[0] if NAMES else 0
    blob = bytes(body) + struct.pack('<II', rel, SNAMES[0] if SNAMES else 0) + struct.pack('<2H', 0xFFFF, 0xFFFF)
    assert blob[5] + 5 == len(body) and len(body) == 16
    p.put(1, at, blob)
    TIE[0] = at
    out.append(at)
    kinds.append(0)
    at += (len(blob) + 3) & ~3
    print(f'exe: other confederations\' contests (slot-3 chain): {len(out)} at obj1+{out[0] if out else at:#x} '
          '(the last: the career club\'s ties)')
    return at, out, kinds


def test_sdraw_force(seasons=4):
    """4.2 P7: a refused group draw (CT_SDRAW_FORCE, the Libertadores group stage) from season 2 on: the round not
    drawn, that edition with no winner, the holder kept (the Recopa still gets it, never club 0); the replay at every
    career game leaves the state as it was (CONTI_TEST_REPLAY); the other cups play on; CT_SDRAW_ERR names it."""
    import ctypes
    import contextlib
    import io
    spec, assocs, cups = load(['conmebol'])
    lib = [k for _, k in cups].index('lib')
    gr = next(j for j, r in enumerate(_read('conmebol', 'format')['cups'][lib]['rounds']) if r['kind'] == 'groups')
    tag = lib << 4 | gr
    outs = []
    for force in (0, 1):
        L = _native()
        ctypes.c_uint32.in_dll(L, 'CT_SDRAW_FORCE').value = (2 << 16 | tag + 1) if force else 0   # (season 2 on)
        f = io.StringIO()
        os.environ['CONTI_TEST_MANAGER'] = os.environ['CONTI_TEST_REPLAY'] = '1'
        os.environ['CONTI_DUMP'] = 'rec'
        try:
            with contextlib.redirect_stdout(f):
                test(['conmebol'], seasons=seasons, L=L)
        finally:
            for k in ('CONTI_TEST_MANAGER', 'CONTI_TEST_REPLAY', 'CONTI_DUMP'):
                os.environ.pop(k)
        err = ctypes.c_uint32.in_dll(L, 'CT_SDRAW_ERR').value
        outs.append((f.getvalue(), err, ctypes.c_uint32.in_dll(L, 'CT_SDRAW_N').value))
    (o0, e0, n0), (o1, e1, n1) = outs
    assert e0 == 0 and n0 > 0, (e0, n0)
    assert e1 & 0xFFFF == (tag << 8 | 2) and e1 >> 16 >= 2, hex(e1)
    seas = o1.split('--- season ')[1:]
    w1 = None
    for k, blk in enumerate(seas):
        ln = {l.split(' ')[0]: l for l in blk.splitlines() if l.startswith('conmebol:')}
        win = ln['conmebol:lib'].split(' winner ')[1].split(' ')[0]
        if k == 0:
            assert win != '-', ln['conmebol:lib']
            w1 = win
            continue
        assert win == '-', ('a refused edition with a winner', k + 1, ln['conmebol:lib'])
        assert 'rounds [2]' in ln['conmebol:rec'], ('the Recopa without the kept holder', k + 1, ln['conmebol:rec'])
        rec = [l for l in blk.splitlines() if l.startswith('    ')]
        assert rec and "'-'" not in rec[0] and w1 in rec[0], ('the Recopa: the previous holder', k + 1, rec, w1)
        assert 'winner -' not in ln['conmebol:sud'], ('the Sudamericana stopped too', ln['conmebol:sud'])
    print(f'PASS: forced refusal of conmebol:lib round {gr} (tag {tag:#x}): ERR {e1:#x}, seasons 2..{seasons} with no '
          f'Libertadores winner, the Recopa takes the season-1 holder {w1}, replays unchanged; unforced {n0} sr draws, 0 ERR')


def test_goals():
    """4.0.6 option c (Davide 04/11): the conti matches' goals natively, every edition from 4.0.6 on (ED_G2) and the
    old model (CONTI_G1, older saves' editions): season 1 on the world's data (test_s1) and three test() seasons ->
    {(model, run): (matches, mean goals a match)}"""
    import contextlib
    import ctypes
    import io
    global NATIVE_FLAGS
    out = {}
    try:
        for model, fl in (('new', ()), ('old', ('-DCONTI_G1',))):
            NATIVE_FLAGS = fl
            for run, f in (('s1', test_s1), ('test', test)):
                with contextlib.redirect_stdout(io.StringIO()):
                    f()
                n, g = (ctypes.c_uint32 * 2).in_dll(_native.last, 'CT_GSTAT')
                out[(model, run)] = (n, g / n if n else 0)
    finally:
        NATIVE_FLAGS = ()
    for k, (n, m) in out.items():
        print(f'{k[0]:3} {k[1]:4}: {n} matches, {m:.2f} goals a match')
    return out


def test_s1(mgr_key=None, seed=3):
    """4.0.6 B2 native test on the world's own data (SEASON_PACKS as a build): the season-1 edition (ct_new1) keeps
    every main round as the build drew it (the exe lists, even when they hold junk: the block's lists win), plays
    every cup to a winner, is deterministic, and the first season end makes its winners the holders (the cups
    season 1 does not play: the build's 2027 winner). mgr_key: a club key (its games random, as test())."""
    import ctypes
    import random
    confs = ready()
    files, words = _world_maps(confs)
    season1_native(confs, files, words)
    spec, assocs, cups = load(confs, files, words)
    assert S1_BLOCK[0][:2] == b'S1', 'no season-1 block'
    L = _native()
    s1b = ctypes.create_string_buffer(S1_BLOCK[0], len(S1_BLOCK[0]))
    ctypes.c_void_p.in_dll(L, 'CT_S1').value = ctypes.addressof(s1b)
    lay = (ctypes.c_uint32 * 22).in_dll(L, 'CT_LAYOUT')
    buf = ctypes.create_string_buffer(spec, len(spec))
    ctypes.c_void_p.in_dll(L, 'CT_SPEC').value = ctypes.addressof(buf)
    lists = [(ctypes.c_uint16 * 32)(*([0x1234] * 32)) for _ in cups]
    lp = (ctypes.c_void_p * 16).in_dll(L, 'CT_LP')
    for i in range(16):
        lp[i] = ctypes.addressof(lists[i]) if i < len(cups) else None
    mgr = words.get(mgr_key, 0) if mgr_key else 0
    if mgr_key:
        assert mgr, ('no such club', mgr_key)
    SEG = (ctypes.c_ubyte * 72).in_dll(L, 'CT_SEG')
    o_win = lay[8]
    rnd = random.Random(seed)

    def season():
        for z in ('CT_ED', 'CT_ST', 'CT_OUT', 'CT_IN'):
            n = {'CT_ED': lay[20], 'CT_ST': lay[1], 'CT_OUT': lay[2], 'CT_IN': lay[0]}[z]
            ctypes.memset(ctypes.addressof(ctypes.c_ubyte.in_dll(L, z)), 0, n)
        L.ct_new1.restype = ctypes.c_uint32
        assert L.ct_new1(mgr) == 1
        L.ct_resume()
        path = []
        for _ in range(20):
            g = bytes(SEG)
            if g[2] == 0xFF:
                break
            v = rnd.randint(0, 1) if g[2] == 0 else rnd.randint(1, 4)
            path.append(f'{cups[g[0]][1]}:{g[1]} kind {g[2]:#x} -> {v}')
            L.ct_result(v)
        o = bytes((ctypes.c_ubyte * lay[2]).in_dll(L, 'CT_OUT'))
        ib = bytes((ctypes.c_ubyte * lay[0]).in_dll(L, 'CT_IN'))
        win = {}
        for ci, cu in enumerate(cups):
            w = struct.unpack_from('<H', o, o_win + 2 * ci)[0]
            win[cu] = struct.unpack_from('<H', ib, lay[7] + 12 * (w - 1))[0] if w else 0
        bad = []
        for ci, cu in enumerate(cups):
            want = (S1_ED.get(cu) or {}).get('main') or []
            if want and list(lists[ci])[:len(want)] != want:
                bad.append(cu)
        L.ct_finish()
        st = bytes((ctypes.c_ubyte * lay[1]).in_dll(L, 'CT_ST'))
        hold = {cu: struct.unpack_from('<H', st, 4 + 12 * ci)[0] for ci, cu in enumerate(cups)}
        return win, bad, hold, path

    w1, bad, hold, path = season()
    w2, _, _, path2 = season() if not mgr_key else (w1, None, None, path)
    print('career club:', ' -> '.join(path) or 'no game')
    for cu in cups:
        s1w = S1_HOLD.get(cu, (0,))[0]
        print(f'  {cu[0]}:{cu[1]} winner {w1[cu]:#06x} holder {hold[cu]:#06x} (build s1h {s1w:#06x})')
    assert not bad, ('main-round lists not as built', bad)
    assert w1 == w2, 'not deterministic'
    for cu in cups:
        assert hold[cu] == (w1[cu] or S1_HOLD.get(cu, (0,))[0]), ('holder', cu)
    played = [cu for cu in cups if w1[cu]]
    print(f'PASS: {len(played)}/{len(cups)} cups played to a winner, lists as built, deterministic, holders = winners')
    return w1


if __name__ == '__main__':
    import sys
    if sys.argv[1:2] == ['--test-sforce']:
        test_sdraw_force()
    elif sys.argv[1:2] == ['--test-floor']:
        test_room_floor()
    elif sys.argv[1:2] == ['--test-bound']:
        test_bound()
    elif sys.argv[1:2] == ['--test-goals']:
        test_goals()
    elif sys.argv[1:2] == ['--test-s1']:
        test_s1(*(sys.argv[2:3] or [None]))
    elif sys.argv[1:2] == ['--test-fill']:            # (MC 11/11: the group fill keeps the association rule - an
        for sh in ('bra:9,arg:30', 'bra:5,arg:30', 'arg:5,bra:30'):   # association with few records, another with
            os.environ['CONTI_TEST_SHORT'] = sh                         # many reserves: before, a 9th Argentine in 8
            test(['conmebol'], seasons=3)                               # Sud groups, no draw - 0x?1102)
        print('PASS: the group fill within the association rule')
    elif sys.argv[1:2] == ['--test']:
        test(sys.argv[2:] or ['conmebol'])
