"""4.3 h3, the shown 16 of a CPU club (MC 15/11, Q4 + its additions): the reference the exe's mkth3.c must match.

A CPU team record has 16 player slots; the club's SmWorld squad has up to 30. The shipped record is the frame - a pure
function of (the club's shipped record, its SmWorld squad), so a team loaded from its file mid-week and the cache sweep
write the same 16, and a fresh career is the identity:
1. a shipped player still in the club keeps his slot;
2. a slot whose shipped player left gets the best hidden player (q desc, pid asc) of that player's role (the shipped
   record's position byte, +26 >> 5: 0 G, 1..3 D, 4..6 M, 7 A); none of that role: an outfield slot takes the best
   hidden outfielder of any role, a goalkeeper's slot only a goalkeeper (none: the slot keeps no player - flagged,
   'nogk'; h3b's generated goalkeeper fills it);
3. an arrival (a player not shipped at this club: another club's, or generated) that has a STRICTLY higher q than the
   lowest-q shown player of his role (ties: the higher pid is the lower) swaps in for him; the club's own shipped XTRA
   players (slots 16..29 of its files) never swap in.
Hidden = the club's players not shown. h3a: a player without a shipped record (generated) is never shown ('gen').
"""

ROLE_OF_POS = 'GDDDMMMA'


def role_of_record(rec):
    """a 38-B record's role from its position (+26 bits 5-7)"""
    return ROLE_OF_POS[rec[26] >> 5]


def frame16(key, squad, loc, q, role, shipped_role, gen_ok=False):
    """key = the club's (file code, ordinal); squad = its SmWorld pids (arrival order); loc(pid) = (f, o, s) or None
    (no shipped record); q(pid), role(pid); shipped_role[s] = the role of the shipped record's slot s (None: empty).
    gen_ok: h3b, a generated player (no record) is a candidate as any arrival. Returns (slots: 16 pids or None,
    flags: a list of 'nogk' / 'empty' / 'gen' (a generated player kept hidden, h3a) notes)."""
    slots, flags = [None] * 16, []
    for p in squad:
        lc = loc(p)
        if lc and (lc[0], lc[1]) == key and lc[2] < 16:
            slots[lc[2]] = p
    rank = lambda p: (-q(p), p)
    shown = set(x for x in slots if x is not None)
    hidden = sorted((p for p in squad if p not in shown and (gen_ok or loc(p))), key=rank)
    flags += [] if gen_ok else ['gen'] * sum(1 for p in squad if not loc(p))
    for s in range(16):
        if slots[s] is not None or shipped_role[s] is None:
            continue
        r = shipped_role[s]
        pick = next((p for p in hidden if role(p) == r), None)
        if pick is None and r != 'G':
            pick = next((p for p in hidden if role(p) != 'G'), None)
        if pick is None:
            flags.append('nogk' if r == 'G' else 'empty')
            continue
        slots[s] = pick
        hidden.remove(pick)
    for a in [p for p in hidden if not loc(p) or loc(p)[:2] != key]:   # (arrivals, best first)
        low = [s for s in range(16) if slots[s] is not None and role(slots[s]) == role(a)]
        if not low:
            continue
        s = min(low, key=lambda s: (q(slots[s]), -slots[s]))
        if q(a) > q(slots[s]):
            hidden.append(slots[s])
            slots[s] = a
    return slots, flags


def check(slots, squad, role):
    """MC's invariants: 2 goalkeepers among the shown, slot 0 a goalkeeper, no pid twice, every shown pid in the
    squad. Returns the broken ones."""
    shown = [p for p in slots if p is not None]
    bad = []
    if sum(role(p) == 'G' for p in shown) < 2:
        bad.append('gk<2')
    if slots[0] is None or role(slots[0]) != 'G':
        bad.append('slot0')
    if len(set(shown)) != len(shown):
        bad.append('dup')
    if not set(shown) <= set(squad):
        bad.append('outside')
    return bad
