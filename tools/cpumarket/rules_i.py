"""CPU market (4.3) v3i: oracle v3's rules (rules.py) as integers, the bit-exact spec of the C engine module.

Every float of rules.py becomes an integer table or constant here, computed once from rules.py. The C module's
sm_rules.c is generated from this module (emit_c), so the two can never differ.

Units:
- q16: a player's level x 16 (0..784). v3's q (0..49, float) = q16 / 16.
- money: v3's value units x MONEY (an integer; cash, income, prices, squad values).
- p16: a probability x 65536 (a draw `below(65536) < p16`).
- x256: a factor x 256 (`v * x256 >> 8`, floor).
- brand: v3's brand (a log ratio) x 256 (q8.8).
"""
import math

import rules as R

RULES_VERSION = R.RULES_VERSION          # 3: the same rules, integer arithmetic (v3i)
Q16 = 16
Q_MAX16 = R.Q_MAX * Q16                  # 784
MONEY = 4

ROLES = ('G', 'D', 'M', 'A')
ROLE_RANK = {'A': 0, 'D': 1, 'G': 2, 'M': 3}          # v3's tie order: the role letter (max(...) -> M > G > D > A)


def r16(x):
    return int(round(x * Q16))


def p16(x):
    return int(round(x * 65536))


def x256(x):
    return int(round(x * 256))


def ih_k(sd16):
    """Irwin-Hall of 4 draws below(K), centred: sd = sqrt((K*K - 1) / 3); K = the nearest to v3's sd."""
    return int(round(math.sqrt(3 * sd16 * sd16 + 1)))


def ih_sd(k):
    return math.sqrt((k * k - 1) / 3)


# --- ageing -------------------------------------------------------------------------------------------------
AGE_CURVE16 = [(lim, r16(v)) for lim, v in R.AGE_CURVE]
AGE_K = ih_k(R.AGE_NOISE * Q16)                              # 36
GK_AGE_SHIFT = R.GK_AGE_SHIFT
BORN_MISSING = R.BORN_MISSING
RETIRE16 = [(lim, p16(v)) for lim, v in R.RETIRE]
RETIRE_GK_SHIFT = R.RETIRE_GK_SHIFT
FA_RETIRE_AGE = 31                                           # a free agent this old (or a season out) retires

# --- youngsters / fillers -------------------------------------------------------------------------------------
YOUTH_MIN, YOUTH_N = R.YOUTH_PER_SEASON[0], R.YOUTH_PER_SEASON[1] - R.YOUTH_PER_SEASON[0] + 1
YOUTH_AGE0, YOUTH_AGEN = R.YOUTH_AGE[0], R.YOUTH_AGE[1] - R.YOUTH_AGE[0] + 1
YOUTH_BELOW16 = r16(R.YOUTH_Q_BELOW)                         # 160
YOUTH_FEEDBACK = int(R.YOUTH_FEEDBACK)                       # 3 (x drift16)
assert YOUTH_FEEDBACK == R.YOUTH_FEEDBACK
YOUTH_K = ih_k(R.YOUTH_Q_SD * Q16)                           # 97
YOUTH_MIX256 = x256(R.YOUTH_LEVEL_MIX)                       # 77: the level's share; the club's = 256 - this
YOUTH_MED_NONE16 = r16(5.0)                                  # an empty club's median (v3: 5.0)
FILLER_BELOW16 = r16(4)
FILLER_K = ih_k(2 * Q16)                                     # 55
FILLER_AGE0, FILLER_AGEN = 20, 11

# --- squads ---------------------------------------------------------------------------------------------------
SQUAD_MIN, SQUAD_MAX = R.SQUAD_MIN, R.SQUAD_MAX
XI = R.XI
ROLE_MIN = R.ROLE_MIN
ROLE_TARGET = R.ROLE_TARGET
TARGETS = {r: max(R.ROLE_MIN[r], round(R.ROLE_TARGET[r] * R.TARGET_SIZE / sum(R.ROLE_TARGET.values())))
           for r in ROLES}

# --- money ----------------------------------------------------------------------------------------------------
VAL_BASE = [int(round(MONEY * 100.0 * math.exp(0.16 * (q / Q16 - 25)))) for q in range(Q_MAX16 + 1)]
AGE_BANDS = (23, 28, 30, 32)                                 # <= these: the factors below; older: the last
AGE_FAC256 = tuple(x256(v) for v in (1.3, 1.0, 0.8, 0.55, 0.3))
assert abs(R.value(30, 25) - 2.718281828 ** (0.16 * 5) * 100) < 1e-6       # (rules.value unchanged since v3)


def value(q16, age):
    b = 0
    while b < len(AGE_BANDS) and age > AGE_BANDS[b]:
        b += 1
    return VAL_BASE[q16] * AGE_FAC256[b] >> 8


INCOME_SHARE256 = x256(R.INCOME_SHARE)                       # 64
PLACE_HI256, PLACE_LO256 = x256(R.PLACE_FACTOR[0]), x256(R.PLACE_FACTOR[1])   # 384, 179
BRAND_MAX = x256(1.5)                                        # 384: the season-1 clamp
BRAND_KEEP256 = x256(1 - R.BRAND_DECAY)                      # 251
BRAND_SUCC = x256(R.BRAND_SUCCESS)                           # 13
EXPB_MAX = 1024                                              # the brand range of the income table (never reached)
EXPB4096 = [int(round(4096 * math.exp(R.BRAND_WEIGHT * b / 256))) for b in range(-EXPB_MAX, EXPB_MAX + 1)]
EB65536 = [int(round(65536 * math.exp(b / 256))) for b in range(-BRAND_MAX, BRAND_MAX + 1)]   # season-1 brand search
TRANSFER_SHARE256 = x256(R.TRANSFER_SHARE)                   # 128
CASH_CAP256 = x256(R.CASH_CAP)                               # 384
PRICE_LISTED256 = x256(R.PRICE_LISTED)
PRICE_UNLISTED256 = x256(R.PRICE_UNLISTED)
PRICE_FOREIGN256 = x256(R.PRICE_FOREIGN)                     # 294
PRICE_FREE256 = x256(R.PRICE_FREE)                           # 51
HOME_BIAS16 = p16(R.HOME_BIAS)
WAGE_FREE256 = x256(R.WAGE_FREE)                             # 512
WAGE_K = int(R.WAGE_K)
assert WAGE_K == R.WAGE_K
BUYER_F0, BUYER_FN = x256(0.8), x256(0.4) + 1                # the buyer order's income factor 0.8..1.2: 204 + below(103)

# --- the market -------------------------------------------------------------------------------------------------
PROFILES = {k: {'arrivals': v['arrivals'], 'active16': {w: p16(x) for w, x in v['active'].items()},
                'upgrade16': r16(v['upgrade_min']), 'sell_starters': v['sell_starters'],
                'contract16': p16(v['contract_end'])} for k, v in R.PROFILES.items()}
LEVEL_CAP_PCT100 = int(round(R.LEVEL_CAP_PCT * 100))         # 95
LEVEL_CAP_MARGIN16 = r16(R.LEVEL_CAP_MARGIN)                 # 48
NEED_BELOW16 = r16(2)                                        # a missing role: the level's lower quartile - 2
CANDIDATES = R.CANDIDATES
SURPLUS_AGE = R.SURPLUS_AGE
SATIATION16 = r16(R.SATIATION)
SATIATION_MAX = R.SATIATION_MAX
EXODUS_STREAK = R.EXODUS_STREAK

# --- the substreams' purposes (one FNV-1a over purpose bytes + id u32 LE; MC 12/11 note a) -----------------------
PURPOSES = ('age', 'cend', 'ycnt', 'mkpl', 'win')


def sds():
    """Irwin-Hall's sd per use vs v3's gauss sd, in q units (the report's check)."""
    return [('ageing noise', R.AGE_NOISE, ih_sd(AGE_K) / Q16), ('youth q', R.YOUTH_Q_SD, ih_sd(YOUTH_K) / Q16),
            ('filler q', 2.0, ih_sd(FILLER_K) / Q16)]
