"""4.3 R-B (Davide 23/11): an extra's cap is the MEDIAN of the club's 16 (lower middle for an even count), not the weakest: keepers by price, outfield by
skill sum and price (mkseason._xtra_cap; the world data side: internal/world2526-ra/ra_check.py)."""
import os
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
import mkseason  # noqa: E402


def player(price, gk, skills):
    p = bytearray(38)
    p[26] = 0 if gk else 0x40                     # position bits 5-7: 0 = keeper
    p[32] = price
    for i, v in enumerate(skills):
        if i == 0:
            p[28] = (p[28] & 0xF0) | v
        else:
            j = 29 + (i - 1) // 2
            p[j] = (p[j] & (0x0F if (i - 1) % 2 == 0 else 0xF0)) | (v << (4 if (i - 1) % 2 == 0 else 0))
    return p


def record(outfield_prices, gk_prices):
    r = bytearray(76 + 16 * 38)
    prs = [(p, True) for p in gk_prices] + [(p, False) for p in outfield_prices]
    assert len(prs) == 16
    for j, (pr, gk) in enumerate(prs):
        r[76 + j * 38:76 + (j + 1) * 38] = player(pr, gk, [0] * 7 if gk else [pr // 7] * 7)
    return r


def test_xtra_cap_median():
    out = [10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36]          # 14 outfield: lower middle = the 7th = 22
    rec = record(out, [5, 9])                                               # 2 keepers: lower middle = 5
    q = player(40, False, [7] * 7)
    q = mkseason._xtra_cap(q, rec)
    assert q[32] == 22 and sum([q[28] & 15] + [v for i in range(3) for v in (q[29 + i] >> 4, q[29 + i] & 15)]) == 22, (q[32],)
    k = mkseason._xtra_cap(player(30, True, [0] * 7), rec)
    assert k[32] == 5, k[32]
    low = mkseason._xtra_cap(player(15, False, [2] * 7), rec)                # below the median: untouched
    assert low[32] == 14, low[32]                                           # (2 x 7 = 14 skills: price = the sum, unchanged)
    # the old rule (the weakest) would have given 10 / 5: the median is the new rule
    assert mkseason._xtra_cap(player(40, False, [7] * 7), rec)[32] != 10
    return True, 'outfield extra capped at the median 22 (not the weakest 10), keeper at 5, a weaker extra untouched'
