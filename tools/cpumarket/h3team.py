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
   slot, so the order array still fits).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h3frame as H  # noqa: E402
import mknames as N  # noqa: E402
import oracle_i as O  # noqa: E402

HEAD, PL = 76, 38
RI = {r: k for k, r in enumerate('GDMA')}


def team(cur, sr, squad, P, loc, rec, names, seed, tmpl, stats=None):
    """stats (a Counter, optional): 'gen' generated placed, 'fallback' names past the GSKIP surname steps, 'dup' none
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
