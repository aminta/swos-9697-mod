"""Host tests of the v3i oracle (no exe, no DOSBox): the engine's PRNG bit for bit, determinism, the invariants of
every season, the pure substreams.

python3 tools/cpumarket/test_oracle_i.py      (needs the World 2026-27 packs, CPUM_WORLD); exit 1 on any FAIL
"""
import os
import struct
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_i as O  # noqa: E402
import rules_i as I  # noqa: E402


def test_pcg32_vectors():
    """format/swc_format.c: swc_rng_stream(12345678901, 3, fnv1a('win' + 6 LE)), 4 next + 4 below(97) (the C
    output, 12/11)."""
    assert O.fnv1a(b'win' + struct.pack('<I', 6)) == 1792336463
    r = O.stream(12345678901, 3, 'win', 6)
    assert [r.next() for _ in range(4)] == [2948501521, 690348811, 1566134050, 1357115209]
    assert [r.below(97) for _ in range(4)] == [47, 32, 39, 52]
    r = O.Rng(42, 54)                              # the PCG reference's demo (pcg32-demo: 42, 54)
    assert [r.next() for _ in range(3)] == [0xa15c02b7, 0x7b47f409, 0xba1d3330]


def test_irwin_hall_centred():
    r = O.stream(1, 1, 'age', 0)
    xs = [r.ih(I.AGE_K) for _ in range(20000)]
    m = sum(xs) / len(xs)
    sd = (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5
    assert abs(m) < 1.0 and abs(sd - O.I.ih_sd(I.AGE_K)) < 0.5 and max(abs(x) for x in xs) <= 2 * (I.AGE_K - 1)


def test_same_seed_same_world():
    ta, tb = [], []
    a, _ = O.run(2, 7, 'calm', quiet=True, trace=ta)
    b, _ = O.run(2, 7, 'calm', quiet=True, trace=tb)
    assert ta == tb and a['moves_total'] == b['moves_total']


def test_other_seed_other_world():
    a, _ = O.run(2, 7, 'calm', quiet=True)
    b, _ = O.run(2, 8, 'calm', quiet=True)
    assert a['state_hash'] != b['state_hash']


def test_invariants_every_season():
    res, w = O.run(3, 3, 'realistic', quiet=True)
    for row in res['rows']:
        assert row['gk_min'] >= I.ROLE_MIN['G']
        assert I.SQUAD_MIN <= row['squad_min'] and row['squad_max'] <= I.SQUAD_MAX
    w.check()
    for cn, co in w.countries.items():
        for d, ids in co['clubs'].items():
            assert len(ids) == co['size'][d], (cn, d)
    assert all(0 <= p.q <= I.Q_MAX16 for p in w.players)
    assert all(-2 ** 31 <= c.cash < 2 ** 31 and 0 <= c.income < 2 ** 31 for c in w.clubs)   # (the C module's i32)


def test_substreams_pure():
    a, b = O.stream(1, 3, 'age', 500), O.stream(1, 3, 'age', 500)
    assert a.next() == b.next()
    assert O.stream(1, 3, 'age', 500).next() != O.stream(1, 4, 'age', 500).next()
    assert O.stream(1, 3, 'age', 500).next() != O.stream(1, 3, 'cend', 500).next()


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
