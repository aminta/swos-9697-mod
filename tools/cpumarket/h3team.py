"""h3 (4.3, MC 15/11): one CPU club's 16 team-file records rewritten from SmWorld - the Python reference of mkth3.c
mkt_h3_team (the host test compares the two byte for byte).

    team(cur, sr, squad, P, loc, rec, names, seed, tmpl) -> (new 684-B team record, frame flags)

cur: the club's 684-B record as the game holds it (the just-loaded team file at H3-file; the cached copy at a sweep);
sr[s]: the shipped record's slot s role ('G' 'D' 'M' 'A', None: empty; always from the shipped team file);
squad: the club's SmWorld pids in arrival order; P(pid) -> (q16, role, generated, nat); loc(pid) -> the shipped
(file code, ordinal, slot) or None; rec(loc) -> the shipped 38-B record; names: NAMES.W5's bytes; tmpl: the exe's
skill tables (oracle_i.TMPL_SIZE B).

The rule (MC 15/11 approvals):
1. the slots: h3frame.frame16 (gen_ok: h3b); an empty slot (flagged 'empty' / 'nogk': only when a season end's
   fill reserve ran out, MC 15/11 c2) is blanked (38 B 0): cur's record there may be a leaver now shown at his buyer;
2. a real player: his shipped record, skills + value from q by oracle_i.q_skills (the delta rule; identity when q is
   the shipped one); a generated player (no record): nat, name = mknames.pick over his NCAND candidates against the
   FULL names of the club's real squad (shown and hidden) and of the generated ones already placed (slot order),
   +26 = gen_pos << 5 | face << 3 (gen_pos counts the 16's positions: the real ones, then the generated ones in slot
   order), skills + value q_skills(q, pos, tmpl) of a made player, everything else 0;
3. the same player as cur's record in that slot (same nationality +0 and name +3..+24): cur's cards / injuries +27
   and counters +33..+37 kept;
4. shirt numbers (MC 15/11, no duplicate in the 16): a slot cur held a player in keeps cur's number (the same
   player's, or the leaver's for his replacement); a slot cur held empty: a goalkeeper 1 if free, else (and any
   outfielder) the lowest free from 12 up, 2..11 only when 12..99 are all used (slot order);
5. the team header (+0..+75: name, kits, tactics, order) is never touched (the frame keeps every shipped player in his
   slot, so the order array still fits);
6. the age on screen (backlog-43 row 22, Davide 23/11 option B): age = (year, born(pid)[, game(pid)]) -> every held
   slot's byte 25 bits 3-7 = born mod 31 + 1 when his age in year is 15..44, his name shorter than 22 characters and he
   is not game-origin nor BORN_MISSING (game(pid): the caller's test, PIDMAP loc bit 15), else 0; bits 0-2 (blond.py's looks) kept (age_stamp).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h3frame as H  # noqa: E402
import mknames as N  # noqa: E402
import oracle_i as O  # noqa: E402

HEAD, PL = 76, 38
RI = {r: k for k, r in enumerate('GDMA')}


AGEB, AGE_LO, AGE_N = 25, 15, 31       # (mkth3.c MKT_AGEB / MKT_AGE_LO / MKT_AGE_N)


def age_stamp(r, born, year, game=False):
    """mkth3.c mkt_age_stamp: record r's byte 25 bits 3-7 from his birth year; none for an age outside 15..44, a
    22-character name (r[24] != 0) or a game-origin player (game: SM_F_GAME)"""
    if r[AGEB - 1]:                        # (byte 24 set: a 22-character name, byte 25 its NUL - never touched)
        return
    a = year - born
    ok = not game and AGE_LO <= a <= AGE_LO + AGE_N - 2
    r[AGEB] = (r[AGEB] & 7) | ((born % AGE_N + 1) << 3 if ok else 0)


def age_shown(r, year):
    """mkth3.c mkt_age: a record's age in year, None: no stamp"""
    v = r[AGEB] >> 3
    return AGE_LO + (year - AGE_LO - (v - 1)) % AGE_N if v and not r[AGEB - 1] else None


def team(cur, sr, squad, P, loc, rec, names, seed, tmpl, stats=None, age=None):
    """age: (year, born(pid)) - rule 6; stats (a Counter, optional): 'gen' generated placed, 'fallback' names past the GSKIP surname steps, 'dup' none
    free (a full-name duplicate)"""
    assert len(cur) == HEAD + 16 * PL
    out = bytearray(cur)
    slots, flags = H.frame16(_key(cur), squad, loc, lambda p: P(p)[0], lambda p: P(p)[1], sr, True)
    new = [None] * 16
    cnt = [0] * 8
    taken = {_name(rec(loc(p))) for p in squad if not P(p)[2] and loc(p)}
    for s, p in enumerate(slots):          # 2. real players first: their records and positions
        if p is None or P(p)[2]:
            continue
        r = bytearray(rec(loc(p)))
        r[28:33] = O.q_skills(P(p)[0], r[26] >> 5, tmpl, bytes(r[28:33]))
        new[s] = r
        cnt[r[26] >> 5] += 1
    for s, p in enumerate(slots):          # then the generated ones, in slot order
        if p is None or not P(p)[2]:
            continue
        q, role, _, nat = P(p)
        cands, face = N.gen_names(names, seed, p, nat)
        k, n = N.pick(cands, taken)
        taken.add(n)
        if stats is not None:
            stats['gen'] += 1
            stats['fallback'] += k >= N.GSKIP
            stats['dup'] += k == N.NCAND
        pos = O.gen_pos(RI[role], p, cnt)
        cnt[pos] += 1
        r = bytearray(PL)
        r[0] = nat & 0xFF
        r[3:3 + len(n)] = n.encode('latin1')
        r[26] = pos << 5 | face << 3
        r[28:33] = O.q_skills(q, pos, tmpl)
        new[s] = r
    for s in range(16):                    # 3. the same player: the game's bytes stay; 4. a held slot's number
        r, c = new[s], cur[HEAD + PL * s:HEAD + PL * (s + 1)]
        if r is None:
            continue
        if r[0] == c[0] and r[3:25] == c[3:25]:
            r[27], r[33:38] = c[27], c[33:38]
        if c[3]:
            r[2] = c[2]
    used = {0 if new[s] is None else new[s][2] for s in range(16) if new[s] is None or cur[HEAD + PL * s + 3]}
    for s in range(16):                    # 4. a slot cur held empty: 1 for a goalkeeper, else 12.., 2..11 last
        if new[s] is not None and not cur[HEAD + PL * s + 3]:
            order = ([1] if new[s][26] >> 5 == 0 else []) + list(range(12, 100)) + list(range(2, 12))
            k = next(k for k in order if k not in used)
            new[s][2] = k
            used.add(k)
    for s in range(16):                    # 6. the age on screen
        if new[s] is not None and age:
            no = len(age) > 2 and age[2](slots[s])
            age_stamp(new[s], age[1](slots[s]), age[0], no)
            if stats is not None and no and not new[s][24]:
                stats['age_withheld'] += 1          # (game-origin / BORN_MISSING shown with no age)
    for s in range(16):
        out[HEAD + PL * s:HEAD + PL * (s + 1)] = new[s] if new[s] is not None else bytes(PL)
    return bytes(out), flags


def _key(t):
    """a team record's map key: (file code, ordinal) = (+0 - 101, +1)"""
    return (t[0] - 101, t[1])


def _name(r):
    return bytes(r[3:25]).split(b'\0')[0].decode('latin1')


def shipped_roles(t):
    """sr of a shipped team record: each slot's role from its position (+26 bits 5-7)"""
    return [H.role_of_record(t[HEAD + PL * s:HEAD + PL * (s + 1)]) for s in range(16)]
