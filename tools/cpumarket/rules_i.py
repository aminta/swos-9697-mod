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
YOUTH_MIX256 = x256(R.YOUTH_LEVEL_MIX)                       # -38: the level's share (negative: the club's
                                                             # standing amplified; C: floor_shr8)
YOUTH_MED_NONE16 = r16(5.0)                                  # an empty club's median (v3: 5.0)
FILLER_BELOW16 = r16(4)
FILLER_K = ih_k(2 * Q16)                                     # 55
FILLER_AGE0, FILLER_AGEN = 20, 11

# --- squads ---------------------------------------------------------------------------------------------------
SQUAD_MIN, SQUAD_MAX = R.SQUAD_MIN, R.SQUAD_MAX
XI = R.XI
ROLE_MIN = R.ROLE_MIN
ROLE_TARGET = R.ROLE_TARGET
SE_FILL_MAX = 256                       # (MC 15/11 c2: a season end's youth fills at most - sm_room's reserve; measured
                                        #  max 20 / 21 / 26 per end, 3 seeds x 20 seasons realistic: x4 -> 104, floor 256)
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
LOANS = R.LOANS                                              # (4.3 loans: the oracle's default; the engine's is SmWorld.loans)
LOAN_OUT_MAX, LOAN_IN_MAX, LOAN_PAIR_MAX = R.LOAN_OUT_MAX, R.LOAN_IN_MAX, R.LOAN_PAIR_MAX
LOAN_AGE_FREE = R.LOAN_AGE_FREE
LOAN_TRAINED = R.LOAN_TRAINED
LOAN_FEE256, LOAN_BUY256 = x256(R.LOAN_FEE), x256(R.LOAN_BUY)
LOAN_OC16, LOAN_RIGHT16 = p16(R.LOAN_OBLIG_COND), p16(R.LOAN_RIGHT)
LOAN_DEV_YOUNG = R.LOAN_DEV_YOUNG
LOAN_LEND_WIN = R.LOAN_LEND_WIN
LOAN_KEEP_BEST, LOAN_ROLE_KEEP = R.LOAN_KEEP_BEST, R.LOAN_ROLE_KEEP
LOAN_MAX = R.LOAN_MAX
LOAN_CASH_K16 = None if R.LOAN_CASH_K is None else int(round(R.LOAN_CASH_K * 16))   # (cash * 16 < price * this)


def loan_price4(v):
    """the 12-B SmLoan keeps a price as value / 4 in a u16 (MC 22/11 M2): round to the nearest 4 (ties up), at most
    65535 x 4; the oracle uses the stored value, so the engine's is the same exactly (|stored - v| <= 2)"""
    return min(65535, (v + 2) >> 2) << 2

# --- the league driver (the leagues the host does not play): Poisson goals from integer tables --------------------
LG_STEP = 11 * Q16 // 4                                      # 44: a quarter point of XI mean = 44 in a sum of 11 q16
LG_BMAX = 128                                                # +-32 points (World 2026-27's widest division: ~25)
LG_KMAX = 24                                                 # goals cap a side
LG_LAMH16 = [int(math.floor(65536 * R.GOALS_HOME * math.exp(R.STRENGTH_K * b / 4))) for b in range(-LG_BMAX, LG_BMAX + 1)]
LG_LAMA16 = [int(math.floor(65536 * R.GOALS_AWAY * math.exp(-R.STRENGTH_K * b / 4))) for b in range(-LG_BMAX, LG_BMAX + 1)]
LG_P0H = [int(math.floor(4294967296 * math.exp(-x / 65536))) for x in LG_LAMH16]   # e^-lambda as u32 (P(0 goals))
LG_P0A = [int(math.floor(4294967296 * math.exp(-x / 65536))) for x in LG_LAMA16]
assert all(0 < x < 1 << 32 for x in LG_P0H + LG_P0A)

# --- the substreams' purposes (one FNV-1a over purpose bytes + id u32 LE; MC 12/11 note a) -----------------------
PURPOSES = ('age', 'cend', 'ycnt', 'mkpl', 'win', 'lg', 'lgt')


def sds():
    """Irwin-Hall's sd per use vs v3's gauss sd, in q units (the report's check)."""
    return [('ageing noise', R.AGE_NOISE, ih_sd(AGE_K) / Q16), ('youth q', R.YOUTH_Q_SD, ih_sd(YOUTH_K) / Q16),
            ('filler q', 2.0, ih_sd(FILLER_K) / Q16)]


def emit_c():
    """market/sm_rules.c of the engine repo: these tables as C (generated: never edit it there)."""
    def arr(name, typ, v, per=12):
        rows = [', '.join(str(x) for x in v[i:i + per]) for i in range(0, len(v), per)]
        return f'const {typ} {name}[{len(v)}] = {{\n    ' + ',\n    '.join(rows) + '\n};\n'
    prof = [PROFILES[k] for k in ('realistic', 'calm')]
    out = ['/* GENERATED by tools/cpumarket/rules_i.py emit_c() (SWOS 96/97 Mod, branch 43-cpuoracle): the CPU market',
           f'   rules v{RULES_VERSION}i as integers. Do not edit: regenerate. */',
           '#include "sm_rules.h"', '']
    assert max(VAL_BASE) < 65536 and max(EXPB4096) < 65536 and min(VAL_BASE + EXPB4096) >= 0   # (u16: blob room, MC 15/11)
    out.append(arr('sm_val_base', 'uint16_t', VAL_BASE))
    out.append(arr('sm_age_bands', 'uint8_t', list(AGE_BANDS)))
    out.append(arr('sm_age_fac256', 'uint16_t', list(AGE_FAC256)))
    out.append(arr('sm_age_curve_lim', 'uint8_t', [x for x, _ in AGE_CURVE16]))
    out.append(arr('sm_age_curve16', 'int16_t', [v for _, v in AGE_CURVE16]))
    out.append(arr('sm_retire_lim', 'uint8_t', [x for x, _ in RETIRE16]))
    out.append(arr('sm_retire16', 'uint32_t', [v for _, v in RETIRE16]))
    out.append(arr('sm_expb4096', 'uint16_t', EXPB4096))
    out.append(arr('sm_eb65536', 'uint32_t', EB65536))
    out.append(arr('sm_lg_lamh16', 'uint32_t', LG_LAMH16))
    out.append(arr('sm_lg_lama16', 'uint32_t', LG_LAMA16))
    out.append(arr('sm_lg_p0h', 'uint32_t', LG_P0H))
    out.append(arr('sm_lg_p0a', 'uint32_t', LG_P0A))
    out.append('const SmProfile sm_profiles[2] = {\n' + ',\n'.join(
        f'    {{ {{{p["arrivals"]["summer"]}, {p["arrivals"]["winter"]}}}, {{{p["active16"]["summer"]}, '
        f'{p["active16"]["winter"]}}}, {p["upgrade16"]}, {p["sell_starters"]}, {p["contract16"]} }}'
        for p in prof) + '\n};\n')
    return '\n'.join(out)


CONSTS = {  # the scalar rules: swosmarket.h's #defines (checked against it by the C runner's build, sm_rules_check)
    'SM_Q_MAX16': Q_MAX16, 'SM_AGE_K': AGE_K, 'SM_GK_AGE_SHIFT': GK_AGE_SHIFT, 'SM_RETIRE_GK_SHIFT': RETIRE_GK_SHIFT,
    'SM_FA_RETIRE_AGE': FA_RETIRE_AGE, 'SM_YOUTH_MIN': YOUTH_MIN, 'SM_YOUTH_N': YOUTH_N, 'SM_YOUTH_AGE0': YOUTH_AGE0,
    'SM_YOUTH_AGEN': YOUTH_AGEN, 'SM_YOUTH_BELOW16': YOUTH_BELOW16, 'SM_YOUTH_FEEDBACK': YOUTH_FEEDBACK,
    'SM_YOUTH_K': YOUTH_K, 'SM_YOUTH_MIX256': YOUTH_MIX256, 'SM_YOUTH_MED_NONE16': YOUTH_MED_NONE16,
    'SM_FILLER_BELOW16': FILLER_BELOW16, 'SM_FILLER_K': FILLER_K, 'SM_FILLER_AGE0': FILLER_AGE0,
    'SM_FILLER_AGEN': FILLER_AGEN, 'SM_SQUAD_MIN': SQUAD_MIN, 'SM_SQUAD_MAX': SQUAD_MAX,
    'SM_INCOME_SHARE256': INCOME_SHARE256, 'SM_PLACE_HI256': PLACE_HI256, 'SM_PLACE_LO256': PLACE_LO256,
    'SM_BRAND_MAX': BRAND_MAX, 'SM_BRAND_KEEP256': BRAND_KEEP256, 'SM_BRAND_SUCC': BRAND_SUCC,
    'SM_EXPB_MAX': EXPB_MAX, 'SM_TRANSFER_SHARE256': TRANSFER_SHARE256, 'SM_CASH_CAP256': CASH_CAP256,
    'SM_PRICE_LISTED256': PRICE_LISTED256, 'SM_PRICE_UNLISTED256': PRICE_UNLISTED256,
    'SM_PRICE_FOREIGN256': PRICE_FOREIGN256, 'SM_PRICE_FREE256': PRICE_FREE256, 'SM_HOME_BIAS16': HOME_BIAS16,
    'SM_WAGE_FREE256': WAGE_FREE256, 'SM_WAGE_K': WAGE_K, 'SM_BUYER_F0': BUYER_F0, 'SM_BUYER_FN': BUYER_FN,
    'SM_LEVEL_CAP_PCT100': LEVEL_CAP_PCT100, 'SM_LEVEL_CAP_MARGIN16': LEVEL_CAP_MARGIN16,
    'SM_NEED_BELOW16': NEED_BELOW16, 'SM_CANDIDATES': CANDIDATES, 'SM_SURPLUS_AGE': SURPLUS_AGE,
    'SM_SATIATION16': SATIATION16, 'SM_SATIATION_MAX': SATIATION_MAX, 'SM_EXODUS_STREAK': EXODUS_STREAK,
    'SM_RULES_VERSION': RULES_VERSION, 'SM_LG_STEP': LG_STEP, 'SM_LG_BMAX': LG_BMAX, 'SM_LG_KMAX': LG_KMAX,
    'SM_SE_FILL_MAX': SE_FILL_MAX,
    # 4.3 loans (engine step 2, MC 24/11): the switch is the host's (SmWorld.loans); these are the rules
    'SM_LOAN_OUT_MAX': LOAN_OUT_MAX, 'SM_LOAN_IN_MAX': LOAN_IN_MAX, 'SM_LOAN_PAIR_MAX': LOAN_PAIR_MAX,
    'SM_LOAN_AGE_FREE': LOAN_AGE_FREE, 'SM_LOAN_FEE256': LOAN_FEE256, 'SM_LOAN_BUY256': LOAN_BUY256,
    'SM_LOAN_OC16': LOAN_OC16, 'SM_LOAN_RIGHT16': LOAN_RIGHT16, 'SM_LOAN_DEV_YOUNG': LOAN_DEV_YOUNG,
    'SM_LOAN_LEND_WIN': LOAN_LEND_WIN, 'SM_LOAN_KEEP_BEST': LOAN_KEEP_BEST, 'SM_LOAN_ROLE_KEEP': LOAN_ROLE_KEEP,
    'SM_LOAN_CASH_K16': LOAN_CASH_K16 or 0,
    'SM_LOAN_TRAINED': LOAN_TRAINED,      # (FIFA-exact loans, MC 26/11: club-trained = >= this many seasons at the parent)
}


def emit_h():
    """market/sm_rules.h: the scalar rules as #defines + the tables' declarations (generated)."""
    out = ['/* GENERATED by tools/cpumarket/rules_i.py emit_h() (SWOS 96/97 Mod, branch 43-cpuoracle). Do not edit. */',
           '#ifndef SM_RULES_H', '#define SM_RULES_H', '#include <stdint.h>', '']
    out += [f'#define {k:24s} {v if v >= 0 else f"({v})"}' for k, v in CONSTS.items()]
    out += ['', '/* per role G D M A */',
            '#define SM_XI_INIT          {' + ', '.join(str(XI[r]) for r in ROLES) + '}',
            '#define SM_ROLE_MIN_INIT    {' + ', '.join(str(ROLE_MIN[r]) for r in ROLES) + '}',
            '#define SM_ROLE_TARGET_INIT {' + ', '.join(str(ROLE_TARGET[r]) for r in ROLES) + '}',
            '#define SM_TARGETS_INIT     {' + ', '.join(str(TARGETS[r]) for r in ROLES) + '}',
            '#define SM_ROLE_RANK_INIT   {' + ', '.join(str(ROLE_RANK[r]) for r in ROLES) + '}',
            '',
            'typedef struct { uint8_t arrivals[2]; uint32_t active16[2]; uint16_t upgrade16; uint8_t sell_starters;'
            ' uint32_t contract16; } SmProfile;   /* [0] summer, [1] winter */',
            f'#define SM_UPGRADE16_MAX {max(v["upgrade16"] for v in PROFILES.values())}   /* the profiles\' largest upgrade16 (SmNeed.lo fits i16) */',
            f'extern const uint16_t sm_val_base[{len(VAL_BASE)}];   /* (u16: the values fit, MC 15/11 step A) */',
            f'extern const uint8_t  sm_age_bands[{len(AGE_BANDS)}];',
            f'extern const uint16_t sm_age_fac256[{len(AGE_FAC256)}];',
            f'#define SM_AGE_CURVE_N {len(AGE_CURVE16)}',
            'extern const uint8_t  sm_age_curve_lim[SM_AGE_CURVE_N];',
            'extern const int16_t  sm_age_curve16[SM_AGE_CURVE_N];',
            f'#define SM_RETIRE_N {len(RETIRE16)}',
            'extern const uint8_t  sm_retire_lim[SM_RETIRE_N];',
            'extern const uint32_t sm_retire16[SM_RETIRE_N];',
            f'extern const uint16_t sm_expb4096[{len(EXPB4096)}];',
            f'extern const uint32_t sm_eb65536[{len(EB65536)}];',
            'extern const uint32_t sm_lg_lamh16[2 * SM_LG_BMAX + 1], sm_lg_lama16[2 * SM_LG_BMAX + 1];',
            'extern const uint32_t sm_lg_p0h[2 * SM_LG_BMAX + 1], sm_lg_p0a[2 * SM_LG_BMAX + 1];   /* index b + SM_LG_BMAX */',
            'extern const SmProfile sm_profiles[2];   /* [0] realistic, [1] calm */',
            '',
            '/* the one signed shift: floor(x / 2^n) for any int32_t (C\'s >> on a negative value is implementation-',
            '   defined; oracle_i.asr = Python\'s >>, a floor); every signed shift of the module goes through it */',
            'static inline int32_t sm_asr(int32_t x, unsigned n)',
            '{ return n == 0 ? x : x >= 0 ? x >> n : -(int32_t)((((uint32_t)0 - (uint32_t)x) + ((1u << n) - 1u)) >> n); }',
            '', '#endif', '']
    return '\n'.join(out)


if __name__ == '__main__':
    import sys
    d = sys.argv[1]
    open(f'{d}/sm_rules.c', 'w').write(emit_c())
    open(f'{d}/sm_rules.h', 'w').write(emit_h())
