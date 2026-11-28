"""4.3 room flag (MC 23/11 rule, 27/11 fix): every save item whose ledger row says version 4.3 is paid by SEL_ROOM through
bigtables.room_items() (the ONE ext list), never by the big cache's room. With the release recipe's switches (DBEDIT, the
market, the friendlies, a World 2026-27 world) room_items lists DB, MKT0 and FG with their ledger sizes; unpaid_43 (the
check trailer.py asserts at build time) passes on today's ledger with those items saved. Red twin: the same check with
MKT0 left out of room_items FAILs; a new 4.3 row saved without its room_items entry FAILs too; a ledger row whose
version cell is not ONE version (4.2.1/4.3) FAILs; room_check (trailer.py) refuses a paid room over-grown or short of
the saved paid items, or an item listed but not saved other than FG (Nazionali 27/11)."""
import os
import re
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
LEDGER = os.path.join(TOOLS, '..', 'notes', 'engine', 'save-ledger.md')


def test_room43_paid():
    import bigtables
    import dbedx
    import frnd
    import kc50
    import mkseason
    import mkthook
    led = open(LEDGER).read()
    rows = {m.group(1): int(m.group(2)) for m in re.finditer(r'^\| ([A-Z][A-Z0-9_]*) \| (\d+) \| [^|]* \| 4\.3\b', led, re.M)}
    keep = (dbedx.on, mkthook.on, frnd.on, mkseason.worlds, kc50.on)    # (kc50: KC50=1, 4.3 'KC')
    dbedx.on, mkthook.on, frnd.on, mkseason.worlds, kc50.on = (lambda: True,) * 3 + (lambda: [5], lambda: True)
    try:
        items = dict(bigtables.room_items())
        bad = []
        for n, sz in rows.items():
            if items.get(n) != sz:
                bad.append(f'{n}: ledger {sz} B, room_items {items.get(n)}')
        saved = sorted(rows) + ['WN', 'GP']                         # (+ older items: not 4.3, never asked)
        if bigtables.unpaid_43(saved, led):
            bad.append(f'unpaid on today\'s ledger: {bigtables.unpaid_43(saved, led)}')
        full = bigtables.room_items
        bigtables.room_items = lambda: [x for x in full() if x[0] != 'MKT0']
        try:
            red1 = bigtables.unpaid_43(saved, led)
        finally:
            bigtables.room_items = full
        red2 = bigtables.unpaid_43(saved + ['ZZ9'], led + '\n| ZZ9 | 3 | twin | 4.3 (twin) | a new 4.3 item |\n')
        ver, vbad = bigtables.ledger_versions(led)                 # (Nazionali 27/11: every row's version cell parses)
        if vbad or len(ver) < 40:
            bad.append(f'ledger rows: {len(ver)} parsed, unparsed {vbad}')
        red3 = bigtables.unpaid_43(saved, led + '\n| ZZ8 | 2 | twin | 4.2.1/4.3 | a malformed version cell |\n')
        sv = [(n, sz) for n, sz in items.items()]                  # (room_check: paid bytes = the build's EN, both ways)
        exact = sum(4 + sz for _, sz in sv)
        green = [bigtables.room_check(sv, exact), bigtables.room_check([x for x in sv if x[0] != 'FG'], exact)]
        red4 = [bigtables.room_check(sv, exact + 4), bigtables.room_check(sv, exact - 1),
                bigtables.room_check([x for x in sv if x[0] != 'MKT0'], exact)]
    finally:
        dbedx.on, mkthook.on, frnd.on, mkseason.worlds, kc50.on = keep
    if red1 != ['MKT0']:
        bad.append(f'red twin (MKT0 out of the list): {red1}')
    if red2 != ['ZZ9']:
        bad.append(f'red twin (a new 4.3 row, no entry): {red2}')
    if not (red3 and red3[0].startswith('ZZ8')):
        bad.append(f'red twin (a malformed version cell): {red3}')
    if any(green):
        bad.append(f'room_check refuses the exact room / FG over-paid: {green}')
    if not all(red4):
        bad.append(f'red twin room_check (over-grown +4 / short -1 / MKT0 listed, not saved): {red4}')
    return not bad, '; '.join(bad) or (f'4.3 rows {sorted(rows)} = room_items with their ledger sizes; {len(ver)} ledger rows '
                                       f'parse; room_check exact + FG over-paid OK; red: MKT0 out -> {red1}, a new 4.3 row -> '
                                       f'{red2}, a malformed version cell -> refused, room over-grown / short / MKT0 unsaved -> '
                                       f'refused')


if __name__ == '__main__':
    print(test_room43_paid())


def test_room43_w0_nmax():
    """4.3 (MC 28/11, 43-slot4): 'SC' is saved in every career (patch.py: no world_only), so a world-0 career's 'EN' block
    grows by 208 B. trailer.patch asserts w0_nmax(main block, world-0 EN block) >= W0_NMAX (90: the harness's world-0 saves
    reach 82 cached teams). Here: the 4.3 release figures (main 948 B; world-0 EN 1789..1996 B: 96 teams before the 208 B, 95 after)
    pass; red twin: the same EN grown by 6 x 684 B (a 4.3 item of that size saved in every career) is refused."""
    import trailer
    src = open(os.path.join(TOOLS, 'patch.py')).read()
    m = re.search(r"engine\.save_item\('SC', supercup\.SC_SIZE([^)]*)\)", src)
    bad = []
    if not m or 'world_only' in m.group(1):
        bad.append(f"patch.py: 'SC' not saved in every career ({m and m.group(0)})")
    ok = lambda en0: trailer.w0_nmax(948, en0) >= trailer.W0_NMAX
    if not (ok(1789) and ok(1996) and trailer.w0_nmax(948, 1789) == 95 and trailer.w0_nmax(948, 1788 - 208) == 96):
        bad.append(f'w0_nmax: release figures refused ({trailer.w0_nmax(948, 1789)}, {trailer.w0_nmax(948, 1996)})')
    if ok(1996 + 6 * 684):
        bad.append(f'red twin: EN0 +6 records still passes (w0_nmax {trailer.w0_nmax(948, 1996 + 6 * 684)})')
    assert not bad, bad
    return True, (f"'SC' in every career; w0_nmax 95 at the release figures >= W0_NMAX {trailer.W0_NMAX}; "
                  f"red: +6 x 684 B -> {trailer.w0_nmax(948, 1996 + 6 * 684)} refused")
