"""Host tests of the CPU market oracle (no exe, no DOSBox): determinism and the invariants of every season.

python3 tools/cpumarket/test_oracle.py      (needs the World 2026-27 packs, CPUM_WORLD); exit 1 on any FAIL
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle as O  # noqa: E402
import rules as R  # noqa: E402


def test_same_seed_same_world():
    a, _ = O.run(2, 7, 'calm', quiet=True)
    b, _ = O.run(2, 7, 'calm', quiet=True)
    assert a['state_hash'] == b['state_hash']
    assert a['moves_total'] == b['moves_total']


def test_other_seed_other_world():
    a, _ = O.run(2, 7, 'calm', quiet=True)
    b, _ = O.run(2, 8, 'calm', quiet=True)
    assert a['state_hash'] != b['state_hash']


def test_invariants_every_season():
    res, w = O.run(3, 3, 'realistic', quiet=True)
    for row in res['rows']:
        assert row['gk_min'] >= R.ROLE_MIN['G']
        assert R.SQUAD_MIN <= row['squad_min'] and row['squad_max'] <= R.SQUAD_MAX
    w.check()                                   # no player in two clubs, links consistent
    for cn, co in w.countries.items():          # every division keeps its size
        for d, ids in co['clubs'].items():
            assert len(ids) == co['size'][d], (cn, d)


def test_ageing_is_pure():
    r1, r2 = O.pure_rng(1, 500, 3).random(), O.pure_rng(1, 500, 3).random()
    assert r1 == r2 and O.pure_rng(1, 500, 4).random() != r1


if __name__ == '__main__':
    if not os.path.isdir(O.WORLD):
        sys.exit(f'SKIP: no World 2026-27 packs at {O.WORLD}')
    bad = 0
    for name, fn in sorted((k, v) for k, v in globals().items() if k.startswith('test_') and callable(v)):
        t0 = time.time()
        try:
            fn()
            print(f'PASS {name} ({time.time() - t0:.0f}s)')
        except Exception:
            bad += 1
            print(f'FAIL {name}')
            traceback.print_exc()
    sys.exit(1 if bad else 0)
