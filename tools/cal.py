"""4.2 C (calendar contract, MC 13/11; internal/handoff/c-calendar-contract.md): the career calendar model, ONE entry
point for every piece that needs career weeks - the fixture port (reserved windows), the CPU market (transfer windows),
the national teams (FIFA windows, 4.5).

Weeks are the career calendar's week bytes (split.week_of: 8 a month from January of the season's first year, a year
= 96). The week maths lives in fport.py (league units, reserved windows: Motore's P3) and is never copied here; cal.py
adds the windows the game itself does not have:

- transfer windows, per country (the CPU market acts every career week of [B, E]: sm_window_begin at B, then
  sm_window_step at each week end; Mercato CPU 13/11):
  - from the pack's data when it has them - pack.json "transfer_windows": {"summer": {"from": "dd/mm", "to": "dd/mm"},
    "winter": {...}} with the real dates (FIFA TMS registration periods), "+1" for the next calendar year as in
    split.week_of;
  - otherwise the default: summer from the season's first career week S for W_SUMMER weeks, winter from S + 40 (five months
    later: January for an August start, July for a February one) for W_WINTER weeks. The defaults are Davide's open W decision (Regia),
    marked 'default' in the output so a world can be audited for missing data.
- FIFA windows: none yet (4.5), the kind exists so the table layout does not change.
- the season end, per country (4.3: the CPU market's ageing / youth / squads at each country's own league end -
  Davide 13/11): season_end(pk) -> (E, source), the career week at whose END the country's season is over:
  - 'native' when a phase of the country runs at the career's season end (a reserved window open to FFFFh: play-offs,
    finals, promotion phases gplay plays then) - the game's own season end, InitializeNewSeason's;
  - else the last league unit or the last reserved window's E, whichever is later ('league' / 'reserved');
  E is brought into the career season [S, S + 96) as the transfer windows are; one end a country a career season.

A window is (kind, B, E, source): B the first week the window is open, E its last (inclusive), source 'data' /
'default'. window_at(windows, week) -> (kind, w) with w = week - B, or None.
"""
import json
import os

import fport

W_SUMMER = 8                                    # (career weeks; Davide's W, default until his decision - Regia)
W_WINTER = 4
KINDS = ('summer', 'winter', 'fifa')


def season_start(pk, exe=None):
    """S: the season's first career week = the earliest league unit of any division (the career's first advance)"""
    lg = fport._league(pk)
    if not lg:
        return None
    divs = fport._divisions(pk, lg)
    if not divs or not all(dv['teams'] >= 2 for dv in divs):
        return None
    return min(fport.league_weeks(lg, divs, d, exe)[0] for d in range(len(divs)))


def league_units(pk, exe=None):
    """{division: [week of each match day]} (fport.league_weeks)"""
    lg = fport._league(pk)
    if not lg:
        return {}
    divs = fport._divisions(pk, lg)
    return {d: fport.league_weeks(lg, divs, d, exe) for d in range(len(divs)) if divs[d]['teams'] >= 2}


def reserved(pk, exe=None):
    """the slot-4 reserved windows (fport.windows: {division: [(B, E, user, cond)]}), unchanged"""
    return fport.windows(pk, exe)


def transfer_windows(pk, exe=None):
    """[(kind, B, E, source)] for one country pack, in career-week order inside the career season [S, S + 96).

    The real dates (data) are calendar dates; the career season runs from S (its first advance) for 96 weeks. A real
    window is brought into it: one that ends before S is next year's (+96: the January window of an August season, the
    pre-season window of a calendar-year league seen from a mid-year S), and B is clipped to S (the market opens at
    InitializeNewSeason at the earliest: a summer window that opened in June starts for the career at S). A window
    left with nothing inside the season is refused, never dropped.
    Q5 = B (Davide 22/11 "1B", MC's C6 ruling): no clip any more - E is brought into [S, S + 96), B keeps its distance
    (B < S: the window opens before the season start and stays open across the roll); a window of 96 weeks or more is
    refused, and so are windows that overlap, also across the frame's end."""
    import split
    tw = pk.get('transfer_windows') or {}
    s = season_start(pk, exe)
    out = []
    for kind, w, off in (('summer', W_SUMMER, 0), ('winter', W_WINTER, 40)):
        d = tw.get(kind)
        if d:
            b, e = split.week_of(d['from']), split.week_of(d['to'])
            assert e >= b, f"{pk.get('id')}: transfer window {kind} ends before it starts ({d})"
            if s is not None:
                while e < s:
                    b, e = b + 96, e + 96
                assert e - b < 96 and e < s + 96, f"{pk.get('id')}: transfer window {kind} {d} outside the season from {s}"
            out.append((kind, b, e, 'data'))
        elif s is not None:
            out.append((kind, s + off, s + off + w - 1, 'default'))
    out.sort(key=lambda x: x[1])
    for a, c in zip(out, out[1:] + [(k, b + 96, e + 96, x) for k, b, e, x in out[:1]] if len(out) > 1 else []):
        assert a[2] < c[1], f"{pk.get('id')}: transfer windows overlap {out}"
    return out


OPEN = 0xFFFF                                   # (fport: a reserved window's E when the phase runs at the season end)


def season_end(pk, exe=None, s=None):
    """(E, source) - see the module doc; s: the career season's first week (default: the country's own S)"""
    s = season_start(pk, exe) if s is None else s
    lu = [w for ws in league_units(pk, exe).values() for w in ws]
    rs = [x for ws in reserved(pk, exe).values() for x in ws]
    if not lu or s is None:
        return None
    if any(x[1] == OPEN for x in rs):
        return None, 'native'
    e, src = max(lu), 'league'
    r = max((x[1] for x in rs), default=-1)
    if r > e:
        e, src = r, 'reserved'
    while e < s:
        e += 96
    while e >= s + 96:
        e -= 96
    return e, src


def window_at(wins, week):
    """(kind, w) when career week `week` is inside a window of wins ([(kind, B, E, source)]), w = week - B; else None"""
    for kind, b, e, _ in wins:
        if b <= week <= e:
            return kind, week - b
    return None


WIN_OPEN_MAX = 64                               # row 13 (MC 22/11): open window instances at most (the engine's
                                                #   SM_WIN_OPEN_MAX; world5tm-403c20, the real windows: 53 with Q5 = B,
                                                #   43 with the old clip; 48 -> 64, MC 22/11 FINAL)


def place(b, e, s):
    """row 13 Q5 = B (Davide 22/11 "1B", MC's C6 ruling): window (b, e) of a country placed by its real dates, no
    clip: E' = E brought into the career's frame [s, s + 96), B' = E' - (E - B). B' < s: the window opens in the
    previous frame's last weeks and stays open across the career's season roll (Europe's January window in an
    Argentine career). Returns (B', E')"""
    e2 = s + (e - s) % 96
    return e2 - (e - b), e2


def frame_begin(b, s):
    """the frame week [s, s + 96) at whose start a window placed at B' (place) begins: B', or B' + 96 when it opens
    in the previous frame (it then closes in the next career season)"""
    return b if b >= s else b + 96


def groups(w, s):
    """row 13: the window groups of world model w (world()) for a career whose season starts at week s: [(kind, B', E',
    [countries])], countries in w's order (the country index), the groups in (B', first country) order - the engine
    forms them at run time from CALW the same way"""
    gs, order = {}, {cc: k for k, cc in enumerate(w)}
    for cc, m in w.items():
        for kind, b, e, _ in m['transfer']:
            gs.setdefault((kind,) + place(b, e, s), []).append(cc)
    return sorted(((k, b, e, ccs) for (k, b, e), ccs in gs.items()), key=lambda x: (x[1], order[x[3][0]]))


def open_max(w):
    """(the most window groups open in one week over every career start s of w's countries, that s, that week)"""
    best = (0, None, None)
    for s in sorted({m['S'] for m in w.values() if m['S'] is not None}):
        n = [0] * 96
        for _, b, e, _ in groups(w, s):
            for x in range(b, e + 1):
                n[(x - s) % 96] += 1               # (Q5 = B: a window across the roll counts in both frames' weeks)
        k = max(range(96), key=lambda i: n[i])
        best = max(best, (n[k], s, s + k), key=lambda t: t[0])
    return best


def check_open(w, cap=None):
    """row 13 (MC 22/11): a world with more than WIN_OPEN_MAX groups open at once is refused"""
    cap = WIN_OPEN_MAX if cap is None else cap
    n, s, wk = open_max(w)
    assert n <= cap, f'{n} transfer-window groups open at week {wk} (career start {s}), more than {cap}'
    return n


WINH_NONE = 0xFF                                # (a WINH window absent: never open - MC 26/11, a closed market)


def winh(w, homes):
    """4.3 player windows (Davide 26/11, MC's WINH ruling): per home (the SMW's interned clubs.csv countries, in that
    order: SmClub.home), 4 B - summer B, E, winter B, E as WEEKS OF THE YEAR (career week mod 96, split.week_of's
    frame: 8 a month from January). The same windows as groups() / the oracle's run_weeks (one source: transfer_windows
    with Q5 = B, no clip): B' and E' are B and E moved by whole years, so mod 96 they are B and E. A window across the
    year end (a southern summer, December-February) has B > E. A kind the country lacks, or a home with no pack:
    WINH_NONE twice = never open (MC 26/11; World 5: every home has both). The exe's rule: winh_open"""
    out = bytearray()
    for h in homes:
        m = w.get(h.lower())
        ws = {k: (b, e) for k, b, e, _ in (m['transfer'] if m else [])}
        for kind in ('summer', 'winter'):
            if kind in ws:
                b, e = ws[kind]
                assert 0 <= e - b < 96, (h, kind, b, e)
                out += bytes((b % 96, e % 96))
            else:
                out += bytes((WINH_NONE, WINH_NONE))
    return bytes(out)


def winh_open(ent, week):
    """the exe's rule (mkth3.c mkt_win_open): a home's 4 WINH bytes, career week `week` (any frame) -> open"""
    wk = week % 96
    return any(ent[k] != WINH_NONE and (wk - ent[k]) % 96 <= (ent[k + 1] - ent[k]) % 96 for k in (0, 2))


REL_ITA_SUMMER = (47, 64)               # the release gate (MC 26/11): Italy's real 2026-27 summer window, weeks of the year
CAREER_START_WEEK = 48                  # a new World 2026-27 career's first calendar week (July)


def release_gate(w):
    """MC 26/11, 4.3 player transfer windows: the problems of a release world's windows (world(...) model): any window
    still 'default', Italy's summer not REL_ITA_SUMMER, Italy closed at CAREER_START_WEEK. [] = shippable (buildrel.sh
    aborts otherwise: the default windows open the player's market in August, after the career start)"""
    bad = [f'{cc} {k} default' for cc, m in sorted(w.items()) for k, b, e, s in m['transfer'] if s == 'default']
    it = w.get('ita')
    if not it:
        return bad + ['ita missing']
    su = [(b % 96, e % 96) for k, b, e, s in it['transfer'] if k == 'summer']
    if su != [REL_ITA_SUMMER]:
        bad.append(f'ita summer {su}, want {REL_ITA_SUMMER}')
    if not winh_open(winh(w, ['ita']), CAREER_START_WEEK):
        bad.append(f'ita window closed at the career start (week {CAREER_START_WEEK})')
    return bad


def country(pk, exe=None):
    """the whole model of one country: {'S', 'league', 'reserved', 'transfer'}"""
    return {'S': season_start(pk, exe), 'league': league_units(pk, exe), 'reserved': reserved(pk, exe),
            'transfer': transfer_windows(pk, exe), 'end': season_end(pk, exe)}


def world(src, exe=None, check=True):
    """{country id: country model} for a world snapshot dir (packs as <cc>/pack.json), as fport.world; check: refuse a
    world past WIN_OPEN_MAX open window groups (row 13)"""
    out = {}
    for cc in sorted(os.listdir(src)):
        f = os.path.join(src, cc, 'pack.json')
        if os.path.isfile(f):
            pk = json.load(open(f))
            pk['dir'] = os.path.join(src, cc)
            out[cc] = country(pk, exe)
    if check:
        check_open(out)
    return out


if __name__ == '__main__':
    import sys
    HERE = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, HERE)
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    src = args[0] if args else os.path.join(os.path.dirname(HERE), 'internal', 'world2526', 'world5tm-h2')
    w = world(src)
    if '--reserved-json' in sys.argv:            # (= fport.py --json: the cross-check, one source)
        print(json.dumps(fport.canonical({cc: m['reserved'] for cc, m in w.items()}), indent=1, sort_keys=True))
        sys.exit(0)
    if '--release-gate' in sys.argv:            # (buildrel.sh: MC 26/11)
        bad = release_gate(w)
        why = ('; '.join(bad[:12]) + (f' (+{len(bad) - 12})' if len(bad) > 12 else '') if bad else
               'no default window, ita summer %d..%d, open at week %d' % (REL_ITA_SUMMER + (CAREER_START_WEEK,)))
        print(f'WINDOWS GATE {"FAIL" if bad else "OK"}: {src}: {why}')
        sys.exit(1 if bad else 0)
    nd = sum(1 for m in w.values() for t in m['transfer'] if t[3] == 'default')
    for cc, m in w.items():
        print(cc, 'S', m['S'], ' '.join(f'{k}[{b},{e}]{"*" if s == "default" else ""}' for k, b, e, s in m['transfer']),
              'end', m['end'])
    print(f'{len(w)} countries, {nd} default transfer windows (* = no data yet)')
