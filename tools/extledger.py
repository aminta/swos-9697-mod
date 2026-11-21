"""4.3 extension-number ledger check (notes/engine/ext-ledger.md, tools/extledger.json; MC 21/11 ruling 1b / 1c).
check(assign, ledger=None): assign = [(pack id, base, count)] of the build's extension packs -> [] or the list of refusals:
a pack not in the ledger, a base that differs from its row, a count above row.count + row.spare, runs overlapping, a run below EXT_BASE,
the extension size above EXT_N_CAP. Rows with no pack in the build are fine (reserved / dead runs stay)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, 'extledger.json')


def load(path=LEDGER):
    return json.load(open(path))


def check(assign, ledger=None, cap=None):
    import bigtables
    led = ledger or load()
    base0 = led['ext_base']
    cap = cap or led['ext_n_cap']
    rows = {r['pack']: r for r in led['rows']}
    errs = []
    runs = []
    for pid, base, count in assign:
        r = rows.get(pid)
        if r is None:
            errs.append(f'{pid}: not in the ledger (a new extension pack needs a row first)')
            continue
        if base != r['base']:
            errs.append(f'{pid}: base {base} != ledger {r["base"]} (a base is never changed)')
        if count > r['count'] + r.get('spare', 0):
            errs.append(f'{pid}: {count} rows > ledger {r["count"]} + {r.get("spare", 0)} spare')
        if base < base0:
            errs.append(f'{pid}: base {base} below EXT_BASE {base0}')
        runs.append((base, base + count, pid))
    runs.sort()
    for (a0, a1, an), (b0, b1, bn) in zip(runs, runs[1:]):
        if b0 < a1:
            errs.append(f'{an} [{a0},{a1}) overlaps {bn} [{b0},{b1})')
    if runs and max(r[1] for r in runs) - base0 > cap:
        errs.append(f'extension size {max(r[1] for r in runs) - base0} > cap {cap}')
    led_runs = sorted((r['base'], r['base'] + r['count'] + r.get('spare', 0), r['pack']) for r in led['rows'])
    for (a0, a1, an), (b0, b1, bn) in zip(led_runs, led_runs[1:]):
        if b0 < a1:
            errs.append(f'ledger: {an} and {bn} runs overlap')
    return errs
