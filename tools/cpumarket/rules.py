"""CPU market (4.3): the rules table. Every number the oracle uses lives here, so the C port copies one table.

Units:
- q: a player's level, the game's own price byte = the sum of the 7 skills (0..49); a goalkeeper's quality (0..49).
- money: 'value' units, value(q, age) below; a club's income and cash are in the same units.

Two activity profiles (Davide chooses on the numbers): REALISTIC (summer 2026 TM-like activity) and CALM.
"""

RULES_VERSION = 4            # 4 (MC 15/11, one bump): the youth mix (YOUTH_LEVEL_MIX -0.15) + C6, the per-country season ends

# --- seasons -------------------------------------------------------------------------------------------------
GOALS_HOME = 1.40            # expected goals of two equal teams, home / away
GOALS_AWAY = 1.10
STRENGTH_K = 0.065           # log goal ratio per point of XI strength difference (calibrated on the strength check)
XI = {'G': 1, 'D': 4, 'M': 4, 'A': 2}   # the best XI by role (other outfield players fill a short role)

# --- ageing (a pure function of seed, player id and season: never stored) ------------------------------------
# mean q change a season by age at the season's start; goalkeepers use age - GK_AGE_SHIFT
AGE_CURVE = [(17, 2.6), (19, 2.1), (21, 1.6), (23, 0.8), (25, 0.2), (27, -0.3), (29, -0.8), (31, -1.6),
             (33, -2.4), (35, -3.2), (99, -3.5)]
AGE_NOISE = 1.3              # sd of the yearly change
GK_AGE_SHIFT = 2
Q_MAX = 49
BORN_MISSING = 1999          # 1,535 players without a birth year

# retirement: probability at the season end by age (pure function too)
RETIRE = [(32, 0.0), (33, 0.10), (34, 0.25), (35, 0.40), (36, 0.60), (37, 0.80), (99, 1.0)]
RETIRE_GK_SHIFT = 2

# --- youngsters -------------------------------------------------------------------------------------------
YOUTH_PER_SEASON = (1, 3)    # per club, uniform
YOUTH_AGE = (17, 19)
YOUTH_Q_BELOW = 10.0
# mean youngster q = the club's XI median - YOUTH_Q_BELOW - YOUTH_FEEDBACK x drift
YOUTH_FEEDBACK = 3.0         # drift = the world's mean q now - season 1's: keeps the world's level steady
YOUTH_Q_SD = 3.5

# --- squads -----------------------------------------------------------------------------------------------
SQUAD_MIN, SQUAD_MAX = 16, 30          # 16 + up to 14 extras (pack 'extra': 14)
ROLE_MIN = {'G': 2, 'D': 5, 'M': 5, 'A': 2}
ROLE_TARGET = {'G': 3, 'D': 9, 'M': 10, 'A': 5}   # scaled to the club's target size
TARGET_SIZE = 27

# --- money --------------------------------------------------------------------------------------------------
def value(q, age):
    a = 1.3 if age <= 23 else 1.0 if age <= 28 else 0.8 if age <= 30 else 0.55 if age <= 32 else 0.3
    return 2.718281828 ** (0.16 * (q - 25)) * a * 100.0


INCOME_SHARE = 0.25          # season-1 level income = this x the level's median squad value
PLACE_FACTOR = (1.5, 0.7)    # income factor for the champion .. the last club (linear)
BRAND_DECAY = 0.02           # a club's 'brand' (log of its squad value vs its level, season 1) fades this a season
BRAND_WEIGHT = 0.6
BRAND_SUCCESS = 0.05         # brand change a season: champion +this .. last -this
TRANSFER_SHARE = 0.50        # share of the season's income free for transfers (the rest = running costs)
CASH_CAP = 1.5               # unspent transfer money carried over, at most this x the season's income
PRICE_LISTED = 1.0           # price = value x this (a listed player) / x UNLISTED (a starter the club keeps)
PRICE_UNLISTED = 1.5
PRICE_FOREIGN = 1.15         # a move abroad costs more; HOME_BIAS = how much a club prefers its own country
HOME_BIAS = 0.6              # probability that a buyer looks at home first

# --- the market -----------------------------------------------------------------------------------------------
PROFILES = {
    'realistic': {'arrivals': {'summer': 8, 'winter': 2}, 'active': {'summer': 0.95, 'winter': 0.55},
                  'upgrade_min': 1.0, 'sell_starters': 2, 'contract_end': 0.12},
    'calm':      {'arrivals': {'summer': 3, 'winter': 1}, 'active': {'summer': 0.80, 'winter': 0.30},
                  'upgrade_min': 3.0, 'sell_starters': 1, 'contract_end': 0.05},
}
LEVEL_CAP_PCT = 0.95         # a buyer never takes a player above its level's starters' 95th percentile + LEVEL_CAP_MARGIN
LEVEL_CAP_MARGIN = 3.0
CANDIDATES = 160             # players looked at per need (the best first)
PICK_AMONG = 4               # the buyer picks at random among the first acceptable ones
SURPLUS_AGE = 31             # surplus = over the role target; ageing players are listed first
# profile 'contract_end': at the season end a player outside his club's best XI leaves on a free with this probability
PRICE_FREE = 0.20            # signing a free agent: this x his value (signing-on fee)

# --- v3: dominance damper (more turnover at the top, the order of the levels kept) --------------------------------
# wage drag: a club whose squad value is over WAGE_FREE x its level's median gets a smaller transfer share:
# share = TRANSFER_SHARE / (1 + WAGE_K x (ratio - WAGE_FREE))
WAGE_FREE = 2.0
WAGE_K = 1.0
# satiation: a champion asks more of an upgrade, + SATIATION a consecutive title, up to SATIATION_MAX titles
SATIATION = 1.5
SATIATION_MAX = 3
# youngsters: their mean = the club's XI median + YOUTH_LEVEL_MIX x (the level's season-1 median - the club's).
# Negative: the club's standing in its level is amplified a little, so a giant's academy keeps it a giant over
# 20 seasons (0.3 / 0: the season-1 top 4 drifted to the level's middle, some relegated; -0.15: none in 6 runs,
# top 4 / median 1.31 -> 1.26..1.30 at season 20, the bottom end steady; giants measure 2026-11-14)
YOUTH_LEVEL_MIX = -0.15
# exodus: after this many consecutive titles a club also sells starters to poorer buyers (the stars want to move)
EXODUS_STREAK = 2

# --- 4.3 loans (Marco's formulas; design internal/handoff/mercato-loans-design.md, MC 22/11 step 1: oracle only) --------
# OFF by default: every golden byte-identical. A buyer whose role need found no buy asks for a loan (lenders: players
# outside their club's best XI, the young first). FIFA RSTP art. 10 (FIFA-exact, Davide / MC 26/11; the explanatory
# notes on the loan provisions, Q I / J / L): 6 out / 6 in at any time (para 6); at most 3 live loans from one club to
# another at ANY age (para 8: "irrespective of the players' age" and club-trained status); outside the 6 / 6 of both
# clubs only a player 21 or younger by the end of the parent's season AND club-trained there (para 7, cumulative),
# judged at the deal for the whole loan; club-trained ~ LOAN_TRAINED seasons since his registration at the parent
# began (an approximation: seasons before a loan are not counted); no loan of a loan. A loan
# ends at the borrower's country's season end once ARMED (its window closed): back to the parent, or bought.
LOANS = False
LOAN_OUT_MAX, LOAN_IN_MAX, LOAN_PAIR_MAX = 6, 6, 3
LOAN_AGE_FREE = 21
LOAN_TRAINED = 3            # club-trained: >= this many career seasons registered at the parent (FIFA: 3 seasons 15-21)
LOAN_FEE = 0.10              # the loan fee (prestito oneroso) = value x this; 0 for a player <= LOAN_AGE_FREE
LOAN_BUY = 1.0               # the buy price fixed at the deal = value x this (an obligation's / a right's)
# the kind a CPU loan gets (the rest STRAIGHT); an OBLIG_COND's condition: STAY_UP or PLACE (top half) half and half.
# EUROPE: never for CPU deals (MC 22/11 Q-L3: the engine has no continental places; the host judges human deals)
LOAN_OBLIG_COND = 0.25
LOAN_RIGHT = 0.15
# development loans (MC 22/11): a buyer with more than LOAN_DEV_YOUNG players <= LOAN_AGE_FREE outside its best XI lends
# its best such player (STRAIGHT, no fee) to a club of a lower level of its country with a slot in that role
LOAN_DEV_YOUNG = 2
# MC 23/11 (L3 + L4): a loan only to a club whose XI is strictly weaker than the lender's, never to a same-top-flight
# club that finished in that league's top half last season; a player <= LOAN_AGE_FREE always STRAIGHT (no obligation
# or right: he comes back); a lender sends out at most LOAN_LEND_WIN players a window instance
LOAN_LEND_WIN = 3
# L5 (MC 23/11, after the k6 giants-gate decomposition: 108 of 119 NO-realistic tails LENDING-driven): a club lends only
# players outside its best LOAN_KEEP_BEST by skill (q, then the higher id, as xi_ids) and outside its XI, and keeps
# >= LOAN_ROLE_KEEP of the player's role after the loan - real clubs lend fringe players, not rotation; dev loans too
LOAN_KEEP_BEST = 16
LOAN_ROLE_KEEP = 2
# the table (the engine's SM_LOAN_MAX, MC 22/11: the next power of two >= 1.25 x the measured peak); full = no new
# loan that turn (logged once a window), never a crash. None: no limit (the measures)
LOAN_MAX = None
# loan before buy (MC 23/11, lever b): a 'need' whose best buy costs more than cash / LOAN_CASH_K asks for a loan first
# (the buy only if no loan came) - cash-poor clubs borrow; one k for AGEING YES and NO, from the A1 sweep. None = off
LOAN_CASH_K = 6               # (A1 sweep 23/11 after MC's L3 (L1' + L2 + L4), 403c20 realistic s1 20 seasons, YES ita/col |
                              #  NO ita/col: k 5 29.6/30.9 | 32.6/32.9, k 6 34.9/36.0 | 34.0/34.6, k 8 43.4/42.5 | 36.2/37.2:
                              #  6 the one k with all 4 modes in 30-40%; peak 6,726 live loans)
