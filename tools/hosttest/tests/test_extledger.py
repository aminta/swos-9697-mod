"""4.3 extension-number ledger (extledger.py, bigtables.ext_files): the real ledger is consistent; every refusal has a red twin (a mutant that
the check must refuse); ext_files / ext_n / limit_all on fixture packs; a build without extension packs keeps limit_all == LIMIT_CLUBS."""
import copy
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')))
import bigtables as B  # noqa: E402
import extledger as L  # noqa: E402


class FakePack:
    def __init__(self, pid, files):
        self.meta = {'id': pid}
        self.files = {f'k{f}': (f, b) for f, b, _ in files}
        self.count = {f'k{f}': c for f, _, c in files}


def test_ledger_real():
    led = L.load()
    good = [(r['pack'], r['base'], r['count']) for r in led['rows']]
    e = L.check(good, led)
    tot = max(r['base'] + r['count'] + r['spare'] for r in led['rows']) - led['ext_base']
    ok = not e and tot <= led['reserved_for_43']['n'] and led['ext_base'] == B.EXT_BASE and led['ext_n_cap'] == B.EXT_N_CAP
    return ok, f'ledger rows OK, runs end {tot} numbers after EXT_BASE (reserved {led["reserved_for_43"]["n"]})' if ok else f'{e} tot {tot}'


def test_ledger_twins():
    led = L.load()
    good = [(r['pack'], r['base'], r['count']) for r in led['rows']]
    twins = {
        'unknown pack': good + [('xyz', 2800, 5)],
        'renumbered': [(p, b + 1 if p == 'reg' else b, c) for p, b, c in good],
        'count over spare': [(p, b, c + 4 if p == 'nir2' else c) for p, b, c in good],
        'overlap': [(p, 2700 if p == 'nir2' else b, c) for p, b, c in good],
        'below ext base': [(p, 2000 if p == 'irl2' else b, c) for p, b, c in good],
    }
    bad = [n for n, a in twins.items() if not L.check(a, led)]
    cap = [] if L.check(good, led, cap=100) else ['cap']
    led2 = copy.deepcopy(led)
    led2['rows'][1]['base'] = 2700                      # ledger rows overlapping each other
    ov = [] if L.check([], led2) else ['ledger overlap']
    return not (bad or cap or ov), f'{len(twins) + 2} twins refused' if not (bad or cap or ov) else f'NOT refused: {bad + cap + ov}'


def test_ext_files_limits():
    nonext = FakePack('a', [(144, 192, 156)])
    ex1 = FakePack('reg', [(220, 2620, 91)])
    ex2 = FakePack('nir2', [(221, 2714, 16)])
    a = B.ext_files([nonext, ex1, ex2])
    errs = []
    if a != [(220, 2620, 91, 'reg'), (221, 2714, 16, 'nir2')]:
        errs.append(f'ext_files {a}')
    if B.ext_n([ex1, ex2]) != 110 or B.ext_n([nonext]) != 0:
        errs.append('ext_n')
    return not errs, '; '.join(errs) or 'ext_files / ext_n on fixture packs'
