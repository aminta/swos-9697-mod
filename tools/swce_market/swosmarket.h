/* swosmarket: the CPU clubs' transfer market (C99, freestanding, no libc, no floats, no malloc, no asserts).

   CPU clubs trade among themselves season after season; players age, retire and are replaced by youngsters; club
   money follows the league table. The rules are oracle v3i's (SWOS 96/97 Mod, tools/cpumarket/oracle_i.py,
   rules_i.py -> sm_rules.c / sm_rules.h generated), and this module reproduces it move for move: the same world,
   seed and league tables give the same moves and the same state hashes (tests/market, docs/market.md).

   The host owns every buffer: it fills SmWorld's arrays (its own data -> these records), gives an arena for the
   scratch, plays its own leagues and hands the final tables to sm_season_end. The leagues it does not play (the
   rest of the world) the league driver plays (sm_league_*): Poisson results from the XI strengths, no match engine. */
#ifndef SWOSMARKET_H
#define SWOSMARKET_H

#include <stdint.h>
#include "swc_format.h"
#include "sm_rules.h"

enum { SM_G = 0, SM_D = 1, SM_M = 2, SM_A = 3, SM_ROLES = 4 };

#define SM_FA         (-1)            /* a player's club: a free agent */
#define SM_RETIRED    (-2)            /* retired (kept: ids never move) */
#define SM_GEN        (-3)            /* a move's "from" of a generated player */
#define SM_SQUAD_CAP  32              /* a club's player slots (SM_SQUAD_MAX + a transfer before the release) */
#define SM_NONE16     0xFFFFu
#define SM_BRAND_NONE (-32768)          /* SmClub.brand before sm_init: brand0 from squad value (sm_smw sets it; SMW's
                                             optional BRD0 table gives a club's brand0 from real revenue instead) */
#define SM_MKT_NCO    256u            /* C6: league countries at most (SmSeasonEnd.cset, SmWorld.c6, NAME.MKT's c6
                                         block: indexed by the league country, SmWorld.co) */

#define SM_F_GEN      1u              /* SmPlayer.flags: generated (youth or filler) */
#define SM_F_FILLER   2u
#define SM_F_LISTED   4u              /* (a window's scratch: on its club's transfer list) */
#define SM_F_MOVED    8u              /* (a window's scratch: moved in this window = v3i's moved_w == wno) */
#define SM_F_NEW     16u              /* (a window's scratch: made by sm_note_new in it: not in its role lists, as
                                         v3i's byrole is the window start's; the next window has him) */
#define SM_F_AGED    32u              /* C6 (MC 15/11 Q1): the parity of the career season of the player's last
                                         ageing - aged in career season cs iff (flags & SM_F_AGED ? 1 : 0) == (cs & 1).
                                         No clearing pass: each player ages exactly once a career season (one season
                                         end ages him: his country's, or the native end's for free agents, clubs with
                                         no league and movers into countries that already ended). sm_init sets it to
                                         (season - 1) & 1 for everyone; a new player gets (his first season - 1) & 1 */
#define SM_F_GAME    64u              /* game-origin (ABI 8, MC 20/11): a player the GAME created (sm_note_game:
                                         cseg_56615's invented replacement at a CPU seller). His identity - the game's
                                         38-B record, name and fields - is kept in SmWorld.game (sm_game_rec); the host
                                         shows that record, never a generated one (NAMES.W5 names only the market's own
                                         players). Kept for life (moves, releases, NAME.MKT); set with SM_F_GEN */
#define SM_F_HOST   128u              /* reserved to the host (MC 22/11; the Mod's exe: the human's extras, for their
                                         wages): the engine never sets, clears or reads it; kept as it is by moves and
                                         saves (NAME.MKT) */

typedef struct {
    uint32_t pid;                     /* the player's id, never reused: moves, hashes and draws name it. pl[] is in
                                         ascending pid order (the rules' ties are by id = by index) */
    uint16_t nat, born, q;            /* q = q16: the level x 16 (0..SM_Q_MAX16) */
    int16_t  club;                    /* >= 0, SM_FA, SM_RETIRED */
    uint16_t fa_since;                /* the season it became a free agent */
    uint8_t  role, flags;
} SmPlayer;

#define SM_SEASON_MAX 0xFFF0u        /* the last career season sm_init / sm_season_end take, and NAME.MKT's (loans 2b,
                                         MC 24/11 deviation 1): a real fa_since (a season, or cs + 1 <= it) never
                                         reaches SM_FA_LOAN or the reader's mark SM_FA_LOAN - 1; NAME.MKT refuses one */
#define SM_FA_LOAN  0xFFFFu          /* SmPlayer.fa_since of a player on loan (4.3, engine step 2): in the borrower's
                                         squad (club), the parent in his SmLoan. The flags have no free bit left (64
                                         SM_F_GAME, 128 SM_F_HOST), and fa_since means nothing while he is at a club
                                         (it is set again when he becomes a free agent); ids, moves, hashes unchanged */
typedef char sm_assert_season[SM_SEASON_MAX < SM_FA_LOAN - 1u ? 1 : -1];   /* (deviation 1: below the reader's mark) */
typedef struct {
    int32_t  cash, income;            /* money units (rules v3i: v3's value x 4) */
    int16_t  brand;                   /* q8.8 log ratio */
    int16_t  div;                     /* the local division in its league country, -1: none */
    uint16_t home;                    /* the club's country (an interned id: home-market tests) */
    uint16_t lcountry;                /* its league country, SM_NONE16: none */
    uint16_t level;                   /* its level key */
    uint16_t place, nplace;           /* last season's place (0 = first) of nplace; place's top bits (4.3 loans, the
                                         oracle's plevel / _down): SM_PLACE_UP / _DOWN - promoted / relegated at that
                                         season end (the place is of the old level); read place & SM_PLACE_MASK */
    uint16_t nat;                     /* its youngsters' nationality */
    uint8_t  streak, arrivals, sold_starters, n;
    uint8_t  rc[SM_ROLES];            /* players per role */
    uint32_t players[SM_SQUAD_CAP];   /* in arrival order (the rules depend on it) */
} SmClub;

#define SM_PLACE_UP    0x8000u
#define SM_PLACE_DOWN  0x4000u
#define SM_PLACE_MASK  0x3FFFu
/* 4.3 loans (engine step 2; design mercato-loans-design.md sections 2, 10, 11): one loan, in the host's table
   (SmWorld.ln, nln used of ln_cap), in deal order - the season end settles them in that order. The caps are counted
   from these records (MC 22/11 Q-L5: no counters): the over-21s (not SM_LK_YOUNG) live ones, 6 out a parent, 6 in a
   borrower, 3 a pair of career season ws. A lender's limit a window instance (SM_LOAN_LEND_WIN) counts its unarmed
   records of the instance (the borrower in its group), SM_LK_VOID ones too. */
typedef struct {                       /* 12 B (loans 2b, MC 24/11 (c)): written only by sm_loan_pack, read by SM_LN_* */
    uint32_t pa;                       /* the pid (bits 0-23, <= SM_LN_PID_MAX = SM_PID_NONE's width) | apps << 24
                                          (step 3: the human deals' appearances) */
    uint16_t parent, borrower;         /* clubs */
    uint8_t  kind;                     /* bits 0-1: SM_LOAN_STRAIGHT / _OBLIG_COND / _RIGHT; 2-3: ws, the deal's career
                                          season (wno >> 1) & 3; SM_LK_YOUNG, SM_LK_VOID, SM_LK_HUMAN, SM_LK_ARMED */
    uint8_t  ca;                       /* cond (bits 0-1: SM_LC_NONE / _STAY_UP / _PLACE / _EUROPE - never a CPU deal's
                                          Europe, MC 22/11 Q-L3) | arg << 2 (SM_LC_PLACE: the place to reach, 1-based:
                                          met when place < arg; <= SM_LN_ARG_MAX) */
    uint16_t price4;                   /* the buy price fixed at the deal >> 2 (OBLIG_COND / RIGHT; 0 STRAIGHT): a
                                          multiple of 4, <= 65535 << 2 (rules_i.loan_price4 caps it there) */
} SmLoan;
enum { SM_LOAN_STRAIGHT, SM_LOAN_OBLIG_COND, SM_LOAN_RIGHT };
enum { SM_LC_NONE, SM_LC_STAY_UP, SM_LC_PLACE, SM_LC_EUROPE };
#define SM_LK_KIND   3u
#define SM_LK_WS     12u               /* (>> 2) */
#define SM_LK_YOUNG  16u               /* <= SM_LOAN_AGE_FREE at the deal: outside the caps for the whole loan */
#define SM_LK_VOID   32u               /* undone (sm_note_move) or ended (retired, gone) while its instance is open: kept
                                          till the close only for the lender's instance limit (the oracle's win.lent) */
#define SM_LK_HUMAN  64u               /* (step 3: a human deal) */
#define SM_LK_ARMED  128u              /* its window instance closed: it settles at the borrower's next season end
                                          (MC 22/11 Q-L1) */
#define SM_LOAN_MAX  8192u             /* the exe's table (MC 24/11 (c)): 403c20 S4 / S56 realistic / calm ln-wr peaks
                                          2,338 / 5,341 / 2,806 / 5,634 records (p99 5,555); a full table makes no new
                                          loan (ln_full counts the refusals). In SM_MEM_SUM: SM_LOAN_MEM */
#define SM_LN_PID_MAX  0xFFFFFFu       /* the record's limits (sm_loan_pack refuses past them) */
#define SM_LN_ARG_MAX  63u
#define SM_LN_P4_MAX   65535u
#define SM_LN_PID(l)   ((l)->pa & SM_LN_PID_MAX)
#define SM_LN_APPS(l)  ((l)->pa >> 24)
#define SM_LN_COND(l)  ((l)->ca & 3u)
#define SM_LN_ARG(l)   ((uint32_t)(l)->ca >> 2)
#define SM_LN_PRICE(l) ((int32_t)(l)->price4 << 2)
typedef char sm_assert_loan[sizeof(SmLoan) == 12 ? 1 : -1];
typedef struct { uint16_t d0, nd, key; } SmLevel;                  /* a level: local divisions d0..d0+nd-1 */
typedef struct { uint16_t d0, nd, l0, nl; } SmCountry;             /* global divisions d0.., levels l0.. */
typedef struct { uint16_t country, local; uint8_t promoted, relegated; uint16_t size, count; } SmDiv;

typedef struct {                       /* one final table (the league the host played): rows in the final order */
    uint16_t country, local, n;
    const uint16_t *rows;              /* n x (club, points, games) */
} SmTable;

typedef struct {
    /* the host fills these (sm_init reads them) */
    SmPlayer  *pl;  uint32_t np, cap;  /* players (np used, cap: room for the generated ones); retired ones may stay
                                          or go (sm_compact): the results are the same */
    uint32_t   next_pid;               /* the id the next generated player takes (a new world: np) */
    uint32_t  *lst;                    /* optional, cap entries: the window's role lists kept between calls (rebuilt
                                          at the season end, patched by the windows); NULL: rebuilt in the arena */
    uint32_t   nl[SM_ROLES], lst_np;   /* (their lengths; valid while lst_np == np: the host sets lst_np = 0 when
                                          it changes a player's level or role, or adds or removes records itself) */
    SmClub    *cl;  uint16_t nc;
    SmCountry *co;  uint16_t nco;
    SmLevel   *lv;  uint16_t nlv;      /* every country's levels, in country order */
    SmDiv     *dv;  uint16_t ndv;      /* every country's divisions, in country order */
    uint16_t   nkeys;                  /* level keys */
    uint16_t   start_year;
    /* sm_init sets these */
    uint64_t   seed;
    uint32_t   season;
    uint8_t    profile;                /* 0 realistic, 1 calm */
    int32_t    q0, drift;              /* season 1's mean q16, the mean's drift since */
    int32_t   *level_base;             /* per level key (season 1), -1: none */
    int32_t   *level_youth;            /* per level key, -1: none */
    int32_t    base_min;
    uint32_t   freed;                  /* (the last season end's contract ends) */
    uint8_t    open;                   /* 0, or what is open between two slices: 1 a window (between two buyers), 2
                                          a season end, 3 a window with a buyer half done (item 3b: sm_note_move /
                                          sm_note_new return SM_E_OPEN until a step finishes him; the begins set it,
                                          the last step clears it; a host loading a save mid-way
                                          sets it again from SmWin / SmSeasonEnd's phase) */
    uint16_t   human;                  /* the host fills it: the human's club + 1 (SM_CF_HUMAN), 0: none. The market
                                          skips that club as an actor: no buyer, no seller, no transfer list, no
                                          squad fixes, and at the season end no contract end of its players, no
                                          youngsters, no money; its squad changes only through sm_note_move and
                                          (with ageing on) its players' ageing and retirements (Davide 12/11). The
                                          levels' statistics count it. */
    uint8_t    ageing;                 /* the host fills it once, at the career start: the career option
                                          "Invecchiamento SI / NO" (Davide 12/11, every club alike, fixed for the
                                          career; ABI 7, MC 15/11: a tri-state, so a host that forgets it
                                          fails loudly). SM_AGEING_UNSET 0 (a zeroed SmWorld) is refused by
                                          sm_init, sm_season_end_begin and the NAME.MKT reader (SM_E_ARG).
                                          SM_AGEING_NO 1, Davide's default: no ageing, no retirement, no contract
                                          end, no youngsters at the season end (unsigned free agents still leave
                                          the pool, no draws). SM_AGEING_SI 2. Readers test == SM_AGEING_SI. */
    uint8_t    lg_open;                /* 1: a league leg is open (sm_league_begin .. its last step; on load, from
                                          SmLeague's phase): the season end's begin returns SM_E_OPEN */
    uint16_t   human2;                 /* the host fills it: the human's B team + 1 (bteam, clubs.csv second_of), 0:
                                          none. The same skips as `human` (MC 12/11): the call-ups move players
                                          between the two through sm_note_move (price 0), the replacements bteam
                                          writes into the B record come in through sm_note_new. */
    uint16_t   nnew;                   /* the players sm_note_new made while this window is open (SM_F_NEW: not in
                                          the role lists; ABI 7, MC 15/11): the closing skips its two O(np) passes
                                          when 0. sm_window_begin sets 0; saved in NAME.MKT (+114). Host builds
                                          check it against the flags at the closing (SM_CHECKS) */
    uint8_t   *c6;                     /* C6, host: nco entries (<= SM_MKT_NCO; the exe points it at SmMktHost.
                                          c6_season, saved in NAME.MKT): per league country the career season (mod
                                          256) of its last season end; sm_init sets season - 1, every season end its
                                          countries'. NULL: no per-country ends (every season end is a native one
                                          for the whole world, cset NULL) */
    uint8_t   *game;                   /* host (ABI 8, MC 20/11): game_cap entries of SM_GAME_REC B - the game-origin
                                          players' records (u32 pid LE + the game's 38-B record), ngame used, in the
                                          order sm_note_game made them; saved in NAME.MKT (format 3). NULL / cap 0: no
                                          store (sm_note_game refuses: SM_E_FULL, MC 20/11) */
    uint16_t   ngame, game_cap;        /* (sm_init sets ngame 0; the NAME.MKT reader sets it from the file) */
    uint8_t    nwin;                   /* row 13 (ABI 9): the open window instances (<= SM_WIN_OPEN_MAX); open is 1 or 3
                                          iff nwin > 0 (3: one of them has a buyer half done) */
    uint8_t    loans;                  /* the host fills it (4.3): 1 the CPU clubs lend (the window's loans, their
                                          season-end settle), 0 off - the market of before exactly. Saved (NAME.MKT) */
    uint16_t   ln_full;                /* (a counter: the loans a full table refused - the host may log it) */
    SmLoan    *ln;                     /* host: ln_cap records (SM_LOAN_MAX in the exe), nln used, in deal order; NULL /
                                          cap 0: no loans made (as a full table) */
    uint32_t   nln, ln_cap;
} SmWorld;

enum { SM_K_SUMMER, SM_K_WINTER, SM_K_SUMMER_FREE, SM_K_WINTER_FREE, SM_K_FREE, SM_K_YOUTH, SM_K_FILLER,
       SM_K_RETIRE, SM_K_RELEASE, SM_K_CONTRACT_END, SM_K_VOID, SM_K_LOAN, SM_K_LOAN_END, SM_K_LOAN_BUY, SM_K_N };
    /* VOID: a CPU move sm_note_move undid. 4.3: LOAN parent -> borrower (price: the fee; reason the kind: straight,
       oblig-cond, right, dev), LOAN_END borrower -> parent (return), LOAN_BUY parent -> borrower at the season end
       (the price paid; stay-up, place, right: he was already there) */
enum { SM_R_NEED, SM_R_UPGRADE, SM_R_ROLE_MIN, SM_R_SQUAD_MIN, SM_R_YOUTH, SM_R_AGE, SM_R_SQUAD_MAX, SM_R_CONTRACT,
       SM_R_STRAIGHT, SM_R_OBLIG_COND, SM_R_RIGHT, SM_R_DEV, SM_R_STAY_UP, SM_R_PLACE, SM_R_RETURN, SM_R_N };

typedef struct {
    uint16_t season;
    uint8_t  kind, reason;
    uint32_t pid;
    int16_t  from, to;                 /* clubs, SM_FA, SM_RETIRED, SM_GEN */
    int32_t  price;                    /* money; a generated player: q16 x 10000 + born (its descriptor) */
} SmMove;

#define SM_MV_LISTED  0x80u           /* SmMove.reason: (a CPU transfer) the player was on the seller's list; reason & 0x7F
                                         is the SM_R_* */

typedef struct { SmMove *m; uint32_t n, max; } SmMoves;

#define SM_NEED_FAILED 0x80u          /* SmNeed.why (4.3 loans): a NEED no buy filled - the loans after his buys */
typedef struct { uint8_t role, why; int16_t lo; } SmNeed;   /* a buyer's need: the role, SM_R_NEED / UPGRADE, the
                                                               lowest q16 (all fit in i16: q16 <= SM_Q_MAX16) */
#define SM_NEED_MAX  (SM_SQUAD_CAP + 11u)  /* a buyer's needs at most: the role targets' gaps + an XI's upgrades */

/* a window in slices (sm_window_begin / sm_window_step): its whole state between two slices. The host owns it and
   its three arrays and saves it with the world, with the players' flags and the clubs' arrivals / sold_starters as
   they are (they are the window's too).
   Row 13 (ABI 9, MC 22/11): one SmWin per OPEN window instance - a country group's window (its clubs buy, every
   club sells), at most SM_WIN_OPEN_MAX open at once (SmWorld.nwin), the host's table packed: the open ones first.
   Their arrays are shared: one `order` of nc entries the host packs (each instance's buyers in a run of their own
   - the open groups' clubs are disjoint, so the runs fit), one `cap` (a begin writes its group's level keys), one
   `need` (only the instance being stepped can have a buyer half done: open 3). NAME.MKT format 4 saves the open
   records (SM_WIN_HEAD4 + 2 x nbuy each), then cap and need once. */
typedef struct {
    uint8_t  phase;                    /* 0: no window open, 1: open (the buyers from next on, then the fills) */
    uint8_t  kind;                     /* 0 summer, 1 winter */
    uint16_t nbuy, next;               /* the active buyers, the next one (open 3: the one half done) */
    uint16_t kn, nn;                   /* open 3: the buyer's next need, his needs (need[0..nn)); open 1: 0, 0 */
    uint32_t wno;
    SwcRng   rng;                      /* the window's draws, where the last slice left them */
    SmNeed   *need;                    /* host: SM_NEED_MAX entries - the buyer's needs, as his turn began (item
                                          3b: a slice is one need, SM_WIN_IDLE) */
    uint16_t *order;                   /* host: nc entries - the buyers' clubs in their order */
    int16_t  *cap;                     /* host: 2 x nkeys - per level key, the starters' lower quartile and 95th
                                          percentile at the window's start */
    uint16_t g;                        /* row 13: the group's id - its smallest home; the draws: stream "winG",
                                          wno + (g << 16) */
    uint8_t  grp;                      /* 0: every club (cset NULL: v3i's window, stream "win" wno); 1: the clubs of
                                          cset's homes */
    uint8_t  pad;
    uint8_t  cset[SM_MKT_NCO / 8];     /* the group's homes (a bit a SmClub.home: the clubs.csv country the SMW interns;
                                          a home without windows of its own is in the default windows' groups) */
} SmWin;
#define SM_WIN_OPEN_MAX 64u            /* row 13 (MC 22/11): open instances at most (World 2026-27's real windows:
                                          53 with Q5 = B's real dates, 43 with the old clip; 48 -> 64, MC 22/11
                                          FINAL; the Mod's cal.py refuses a world past it) */

/* a season end in slices (sm_season_end_begin / _step): its state between two slices, host-owned, saved with the
   world (SM_SE_SAVE(nkeys) bytes). While one is open sm_compact, sm_note_move and every begin return SM_E_OPEN.
   C6: the countries of cset in index order, then (native) the native group, each a group with phases 1-4 on its
   own substreams (seed, cs, purpose, the country index; the native group 0xFFFF); then 5. */
typedef struct {
    uint8_t  phase;                    /* 0: none open; 1 ageing, 2 contract ends, 3 money medians, 4 money, 5 lists */
    uint8_t  native;                   /* 1: a native end (after the groups: drift, season + 1) */
    uint16_t cs;                       /* the career season it belongs to (season, or season - 1 after the native) */
    uint16_t grp;                      /* the group: a league country index, SM_SE_NATIVE */
    uint16_t pad;
    uint32_t next;                     /* the next club (1, 2, 4; 1: nc = the native group's free agents) */
    SwcRng   rng[2];                   /* the group's streams where the last slice left them: 1 age, 2 cend, 4 ycnt
                                          + mkpl */
    uint8_t  cset[SM_MKT_NCO / 8];     /* the countries ending (a bit a league country index) */
    int32_t  *smed;                    /* host: nkeys entries - the squad-value medians (from phase 3 on) */
} SmSeasonEnd;

#define SM_SE_NATIVE            0xFFFFu /* SmSeasonEnd.grp: the native group (its stream key; never 0) */
#define SM_SE_HEAD              76u
#define SM_SE_SAVE(nkeys)       (SM_SE_HEAD + 4u * (nkeys))
#define SM_SE_W_CLUB            48     /* season-end units: a player's ageing 1, a club's contracts or money this */
#define SM_SE_W_MEDIANS         24     /* (x clubs) */
#define SM_SE_W_LISTS           1      /* (x players) */
#define SM_SE_BUDGET            16384  /* units a slice (docs/market.md section 5: <= ~1 s at 13400 cycles) */
/* the league driver's season (sm_league_begin / _step / _tables): the leagues the host does not play, host-owned and
   saved with the world (SM_LG_SAVE(nc) bytes) - it lives from the first leg's begin to the season's tables. C6: each
   leg is played by a set of countries (a country's league season: leg 0, leg 1, then its tables at its own end). */
typedef struct {
    uint8_t  phase;                    /* 0: no leg open, 1: a leg open (divisions from next on) */
    uint8_t  leg;                      /* the open (or last) leg: 0 after the summer window, 1 after the winter one */
    uint8_t  pad0, pad;
    uint16_t next;                     /* the next global division */
    uint16_t pad2;
    uint8_t  cset[SM_MKT_NCO / 8];     /* the open (or last) leg's countries (bit per league country) */
    uint8_t  done[2][SM_MKT_NCO / 8];  /* bit per country and leg: played since the country's last leg 0 */
    const uint8_t *played;             /* host (not saved: set again on load): ndv entries, 1 = the host plays that
                                          division itself (not driven, not in sm_league_tables) */
    int16_t  *row;                     /* host: 4 x nc - per club games, points, goal difference, goals for */
    uint16_t *str;                     /* host: nc - the XI sums (q16) at the leg's begin: its matches' strengths */
} SmLeague;

#define SM_LG_HEAD              104u   /* the packed head: phase leg pad0 pad next pad2 cset done[2] */
#define SM_LG_SAVE(nc)          (SM_LG_HEAD + 10u * (nc))
#define SM_LG_BUDGET            4096   /* matches a slice (docs/market.md section 5) */
#define SM_WIN_HEAD             32u    /* the packed head: phase kind nbuy next kn nn wno rng (ABI 7: 28 -> 32) */
#define SM_WIN_SAVE(nc, nkeys)  (SM_WIN_HEAD + 2u * (nc) + 4u * (nkeys) + 4u * SM_NEED_MAX)   /* (format 3's record) */
#define SM_WIN_HEAD4            72u    /* format 4 (ABI 9): the head + g grp pad cset[32] (+36), padded to 72 */
#define SM_WIN_SAVE4(nwin, nbuy_sum, nkeys) (SM_WIN_HEAD4 * (nwin) + 2u * (nbuy_sum) + 4u * (nkeys) + 4u * SM_NEED_MAX)
#define SM_WIN_BUDGET           64     /* needs a slice (item 3b: the unit is one need of a buyer, no longer a buyer;
                                          docs/market.md section 5) */
#define SM_WIN_IDLE             1      /* the idle slice: one need (MC 15/11: <= 40 ms at 13400 cycles) */

enum { SM_AGEING_UNSET = 0, SM_AGEING_NO = 1, SM_AGEING_SI = 2 };   /* SmWorld.ageing (ABI 7) */

enum { SM_MORE = 1, SM_OK = 0, SM_E_ARG = -1, SM_E_NOMEM = -2, SM_E_FULL = -3, SM_E_MOVES = -4, SM_E_STATE = -5, SM_E_OPEN = -6 };

/* the loan record's one writer (loans 2b, MC 24/11 (c): the limits checked here, not only in comments): SM_E_ARG and
   *l untouched when a value does not fit its field - pid > SM_LN_PID_MAX, arg > SM_LN_ARG_MAX, a price not a multiple
   of 4 or past SM_LN_P4_MAX << 2, cond > 3, apps > 255, a club past 0xFFFF, kind > 255 */
static inline int sm_loan_pack(SmLoan *l, uint32_t pid, uint32_t parent, uint32_t borrower, uint32_t kind,
                               uint32_t cond, uint32_t arg, uint32_t apps, int32_t price)
{
    if (pid > SM_LN_PID_MAX || arg > SM_LN_ARG_MAX || cond > 3u || apps > 255u || parent > 0xFFFFu
        || borrower > 0xFFFFu || kind > 255u || price < 0 || (price & 3) || ((uint32_t)price >> 2) > SM_LN_P4_MAX)
        return SM_E_ARG;
    l->pa = pid | apps << 24, l->parent = (uint16_t)parent, l->borrower = (uint16_t)borrower;
    l->kind = (uint8_t)kind, l->ca = (uint8_t)(cond | arg << 2), l->price4 = (uint16_t)((uint32_t)price >> 2);
    return SM_OK;
}

/* a fresh market from career season `season` (>= 1; 1 = a new career): the money, brands and youngsters'
   nationalities of the shipped world with its ages advanced to that season (born years kept: age = start_year +
   season - 1 - born), no history (MC 13/11 S2: the host's restart after a missing / refused NAME.MKT) */
int  sm_init(SmWorld *w, uint64_t seed, uint8_t profile, uint32_t season, SwcArena *a);
/* the free records (cap - np) the next call may need at most: a window, its fills (the squads' shortfalls at its
   start: trades never open one); the season end, its youngsters (3 a club). With fewer the call returns SM_E_FULL
   before any change: the world, the moves and the arena are as they were (the host grows pl and calls again).
   what: 0 / 1 a window, 2 the season end; SM_ROOM_NOTE_NEW: the records sm_note_new may take between two window
   begins (SM_NOTE_NEW_MAX: bteam's 3 season call-ups a window, each with its replacement in the B record, + 5
   trialists signed; MC 12/11). The host keeps cap >= np + sm_room(w, kind) + sm_room(w, SM_ROOM_NOTE_NEW) at each
   begin, so sm_note_new never runs out between two begins; past that it may return SM_E_FULL (state kept). */
#define SM_ROOM_NOTE_NEW  3
#define SM_NOTE_NEW_MAX   8u
uint32_t sm_room(const SmWorld *w, int what);
/* a transfer window: kind 0 summer / 1 winter, wno its number (v3i: 2 x season, 2 x season + 1) */
int  sm_window(SmWorld *w, int kind, uint32_t wno, SmMoves *out, SwcArena *a);
/* the same window in slices: begin (no buyer yet; SM_E_FULL as sm_window), then step until it returns SM_OK, each
   step running the next `budget` units - a buyer, or at the end the fills (0: all) - SM_MORE: call again. Any
   budgets give the moves and hashes of sm_window. A step that ends the window checks sm_room first (SM_E_FULL: the
   state as it was, call again with more room). */
int  sm_window_begin(SmWorld *w, SmWin *s, int kind, uint32_t wno, const uint8_t *cset, uint32_t g, SwcArena *a);
                                     /* (row 13, ABI 9: cset NULL = every club, as before; else the group's homes -
                                        a bit a SmClub.home - and g its id. Refused (SM_E_OPEN) on open 2 / 3,
                                        SM_E_STATE past SM_WIN_OPEN_MAX open. Its clubs' arrivals / sold_starters
                                        reset, its keys' caps written; every player's LISTED / MOVED as before;
                                        the SM_F_NEW players join the lists) */
int  sm_window_step(SmWorld *w, SmWin *s, uint32_t budget, SmMoves *out, SwcArena *a);
#ifdef SM_CHECKS
int  sm_loan_lend_open(const SmWorld *w, const SmWin *s, uint32_t club, SwcArena *a);   /* (host tests: loans 2b) */
int  sm_loan_caps(const SmWorld *w, uint32_t pi, uint32_t s, uint32_t c, SwcArena *a);   /* (host tests: FIFA-exact
                                     loans, MC 26/11 - bit 0 the caps hold, bit 1 loan_free) */
#endif
/* the host's own move (the human's), between two steps or outside a window: player pid to club `to` (or SM_FA) for
   `price` (paid by `to`, to its club; 0 for a release or a free agent; fee = game offerAmount units: the Mod's
   hooks pass the game's offerAmount as it is, never converted - any scaling is the engine's, where it reads cash,
   MC 21/11). The rule: he counts as moved in the window
   (no CPU club buys him again in it), the seller's sold_starters and the buyer's arrivals count as for a CPU move,
   and every buyer still to come sees the squads as they are at its turn. No SmMove (the host has its own).
   from_seen: the club the game showed him at (SM_FA: a free agent). The human always wins: if CPU moves the host
   has not shown yet (`block`: their log, the moves of the steps since it last published) took him from there, they
   are undone first, newest first - he goes back to from_seen (last in its arrival order), the money back, the
   buyer's arrivals and (if he was not listed) the seller's sold_starters back - and their entries become SM_K_VOID
   (not to be shown). Not there and no such moves: SM_E_STATE, nothing changed. SM_E_OPEN in a season end. */
int  sm_note_move(SmWorld *w, uint32_t pid, int32_t to, int32_t price, int32_t from_seen, SmMoves *block);
/* a player the game made itself in a human club (`human` or `human2`): a trialist signed, bteam's replacement in the
   B record (MC 12/11). He takes pid next_pid (*pid out), joins the club last in its arrival order, flags SM_F_GEN;
   no draw, no SmMove (the host logs it), noted in the week order with sm_note_move. SM_E_ARG: not a human club or a
   bad role / q; SM_E_FULL: no room in pl (cap); SM_E_STATE: the club is full; SM_E_OPEN in a season end. */
int  sm_note_new(SmWorld *w, uint32_t club, uint16_t nat, uint16_t born, uint8_t role, uint16_t q, uint32_t *pid);
/* a player the GAME created in a CPU club (ABI 8, MC 20/11): cseg_56615's invented replacement at the seller of the
   human's purchase. As sm_note_new otherwise - pid next_pid (*pid out), last in the club's arrival order, SM_F_GEN
   (+ SM_F_NEW in an open window, nnew), no draw, no SmMove - plus SM_F_GAME: rec (the game's 38-B record: nat +0,
   name +3..+24, the fields) is kept in w->game, so the host shows him with the game's identity for life. The store
   full: a DEAD entry is evicted (MC 20/11 Q2) - a player no longer in the world (retired / gone / compacted) first,
   else a released one (a free agent, in no club or list: the longest released, ties by the lowest pid; he retires with
   it, never back renamed, and the call returns SM_MORE: noted, a player retired for the room) -, else the call is REFUSED
   (SM_E_FULL, nothing made: every entry's player is at a club; never a plain generated player, whose host name would
   rename the game's; the host counts it). SM_E_ARG: a club past nc or a HUMAN club (its players come in
   through sm_note_new), no rec / no name (+3 == 0), a bad role / q; SM_E_FULL: no room in pl, or the store full / no
   store; SM_E_STATE: the club is full; SM_E_OPEN in a season end or with a buyer half done. */
int  sm_note_game(SmWorld *w, uint32_t club, const uint8_t *rec, uint16_t born, uint8_t role, uint16_t q, uint32_t *pid);
/* a CPU club's player the GAME deleted (ABI 8, MC 20/11): cseg_56129 writes the human's sold player over the buyer's
   weakest same-position slot, and the player there ceases to exist. pid leaves club from_seen (a CPU club: not the
   human's / B team) and the world: club SM_RETIRED (in no club, no free-agent pool, no list; sm_compact drops him),
   his game-origin entry dropped. No SmMove (the host logs it). SM_E_ARG: an unknown / retired pid, from_seen not a
   CPU club; SM_E_STATE: he is not at from_seen; SM_E_OPEN in a season end or with a buyer half done (open 3). */
int  sm_note_gone(SmWorld *w, uint32_t pid, int32_t from_seen);
/* a game-origin player's 38-B record (the store's copy), or 0: not one / not in the store */
const uint8_t *sm_game_rec(const SmWorld *w, uint32_t pid);
#define SM_GAME_REC   42u             /* a store entry: u32 pid LE + the game's 38-B record */
#define SM_GAME_MAX   128u            /* the store's entries in the exe (SM_GAME_MEM in the budget below) */
/* a season end (C6, c-calendar-contract.md; MC 15/11): the countries in cset (bits by league country index; NULL:
   every country not ended in cs yet) end career season cs, each from its tables (t: only theirs) - places, brands,
   promotions - then, a country after the other in index order, on its own substreams (seed, cs, purpose, its
   index): ageing and retirements (its clubs in index order, players in arrival order, those not aged in cs yet),
   contract ends, the squad-value medians of its levels, youngsters and money (the drift as of the last native end).
   native: then the native group (key SM_SE_NATIVE): ageing of every player not aged in cs whose club is not in a
   country still to end in cs (clubs with no league, movers into countries that ended; then the free agents by
   (born, role, q, nat, pid)), the no-league clubs' contract ends, medians, youngsters, money; then the drift from the
   world as it is and season + 1. cs = season (native or before it), or season - 1 (a country ending after the
   native end, before the next summer window). A country ends once a career season (c6). The pids of new players
   are the only value that depends on the order of the ends. SM_E_ARG: a country twice, a table of a country not in
   cset, a bad cs; without c6 only native ends with cset NULL. */
int  sm_season_end(SmWorld *w, const SmTable *t, uint32_t nt, const uint8_t *cset, uint32_t cs, int native,
                   SmMoves *out, SwcArena *a);
/* the same season end in slices: begin (everything that reads the tables: places, brands, promotions; SM_E_FULL as
   sm_season_end), then step until SM_OK, each step about `budget` units (SM_SE_W_*; one item at least; 0: all).
   Any budgets give the moves and hashes of sm_season_end; the tables are not needed after the begin. */
int  sm_season_end_begin(SmWorld *w, SmSeasonEnd *s, const SmTable *t, uint32_t nt, const uint8_t *cset,
                         uint32_t cs, int native, SwcArena *a);
int  sm_season_end_step(SmWorld *w, SmSeasonEnd *s, uint32_t budget, SmMoves *out, SwcArena *a);
/* the league driver: the divisions the host does not play (L->played[g] == 0, 2 clubs or more), a double round
   robin in two legs - leg 0 after the summer window, leg 1 after the winter one (the strengths are the leg begin's
   squads: the human's moves during a leg change the next leg). C6: a leg is played by the countries of cset (bits by
   league country; NULL: every country), each at its own dates (oracle_i.run's H events). begin (SM_E_OPEN in a
   window or a season end; leg 0 clears those countries' rows, leg 1 needs each country's leg 0 played and not its
   leg 1: SM_E_STATE; an empty cset or a country >= nco: SM_E_ARG), then step until SM_OK, `budget` matches a step
   (whole divisions, one at least; 0: all). Any budgets give the same rows; a country's rows never depend on the
   other countries' legs. sm_league_tables (both legs played by every country of cset; NULL: every country): those
   countries' driven divisions' final tables, in global division order - t: ndv entries, rows: 3 x nc u16 - *nt of
   them; the host adds its own and calls sm_season_end with the same cset. */
int  sm_league_begin(SmWorld *w, SmLeague *L, int leg, const uint8_t *cset);
int  sm_league_step(SmWorld *w, SmLeague *L, uint32_t budget, SwcArena *a);
int  sm_league_tables(const SmWorld *w, const SmLeague *L, const uint8_t *cset, SmTable *t, uint16_t *rows,
                      uint32_t *nt, SwcArena *a);
/* drops the retired records from pl (the host keeps them: sm_season_end's retire moves), keeping the pid order;
   remaps the clubs' player lists and the role lists; *dropped = the records dropped. SM_E_OPEN (nothing done) while a
   window or a season end is open. */
int  sm_compact(SmWorld *w, uint32_t *dropped);                  /* SM_E_OPEN while w->open */
/* FNV-1a: players (id u32, club i16, q16 u16, born u16, flags u8) and clubs (cash i32, income i32, brand i16,
   streak u8, division u8 (255: none), level u16), little-endian bytes */
void sm_hash(const SmWorld *w, uint32_t *players, uint32_t *clubs);

extern const char *const sm_kind_names[SM_K_N];
extern const char *const sm_reason_names[SM_R_N];

/* record sizes (MC 12/11 note c): the arena / room plan in docs/market.md counts on them */
typedef char sm_assert_player[sizeof(SmPlayer) == 16 ? 1 : -1];
typedef char sm_assert_club[sizeof(SmClub) == 32 + 4 * SM_SQUAD_CAP ? 1 : -1];
typedef char sm_assert_move[sizeof(SmMove) == 16 ? 1 : -1];

/* ---- PIDMAP.W<world> (sm_pidmap.c): the player identity map the Mod's tools/cpumarket/pidmap.py writes (design:
   mercato-pid.md). pid -> loc = file u8 (0..117: team file 101..218, 128 + (f - 101): the pool RS<world><f>.DAT) |
   ordinal u11 | slot u5 (0..15 the TEAM record, 16..29 the XTRA block); SM_PID_NONE: no record in this data (a
   retired pid: sm_pidmap_retired has his last record). Pids >= the career's gen0 are generated (no loc). */
#include "sm_pidmap_fmt.h"                 /* (the format's constants: one home, MC 24/11) */
#define SM_PID_NONE      SM_PIDMAP_LOC_NONE
typedef char sm_assert_pidmap[SM_PIDMAP_RET == SM_PIDMAP_LOC + SM_PIDMAP_REC && SM_PIDMAP_LOC == 3u ? 1 : -1];
typedef struct {
    const uint8_t *loc, *ret;          /* (into the caller's buffer, which must outlive it) */
    uint32_t npid, nret, lineage;
    uint16_t ver;
    uint8_t  world;
} SmPidMap;
/* checks the tag, the format, the sizes and the body's FNV-1a: SM_E_ARG on any mismatch (the market off: fallback) */
int  sm_pidmap_open(SmPidMap *m, const uint8_t *buf, uint32_t n);
uint32_t sm_pidmap_loc(const SmPidMap *m, uint32_t pid);                  /* SM_PID_NONE past npid or retired */
const uint8_t *sm_pidmap_retired(const SmPidMap *m, uint32_t pid);        /* his last 38-B record, or 0 */

/* ---- SMW1, the world snapshot (the Mod's tools/cpumarket/smw.py), read as a stream (sm_smw.c; MC 13/11 option b):
   the one reader for the host runner and the exe. begin places nothing yet; feed takes chunks of any size (1 byte
   .. the whole snapshot) and, once the header is in, places pl[cap], cl[nc], co[nco], dv[ndv], lv[ndv] in mem (16-
   aligned, zeroed); end checks the snapshot is complete, fills the clubs' role counts and gives the bytes of mem
   used. The world is zeroed by begin (the host sets human / human2 after end). Errors: SM_E_ARG (not SMW1 v1, a bad
   field, bytes after the snapshot, a truncated one), SM_E_NOMEM (np > cap, or mem too small); after one, every call
   returns it. The parse state is the caller's SmSmw (opaque). */
typedef struct {
    SmWorld *w;
    uint8_t *mem;
    uint32_t size, at, cap, np, nc, nco, ndv, i, j, acc;
    uint8_t ph, f, k;
    int8_t err;
} SmSmw;
int sm_smw_begin(SmSmw *s, SmWorld *w, void *mem, uint32_t size, uint32_t cap);
int sm_smw_feed(SmSmw *s, const uint8_t *p, uint32_t n);
int sm_smw_end(SmSmw *s, uint32_t *used);

/* ---- skills (sm_skills.c, MC 13/11 the h3 ruling): the game's own rule, cseg_56B30 of SWOS 96/97, on the exe's
   tables passed in as tmpl (SM_TMPL_SIZE B, contiguous in the exe: dseg_17A184's 8 position masks, then dseg_17A1A4's
   16 levels x 8 positions, each a LE dword). pos = the game's position 0..7 (G RB LB D RW LW M A; record +26 bits 5-7). out = the 38-B
   record's skills +28..+31 and value +32.
   old == 0 (a made player): level L = min(15, (q >> 4) / 3), D = tmpl[L][pos]; skills = BE(D | mask[pos]), value =
   the sum of D's 7 nibbles; G: skills 0, value = D's low byte.
   old = his skills[4] + value (a real player): L0 from his value, L1 from q; each of his 7 skills (3 bits; the flag
   bit 3 and the top nibble kept) gets tmpl[L1] - tmpl[L0] of that nibble, clamped 0..7; value = q >> 4; G: the
   skills unchanged. SM_E_ARG: pos > 7, q > SM_Q_MAX16, no tmpl / out.
   sm_gen_pos: a made player's position: G -> 0; D (1-3), M (4-6), A (7): the role's position the club has fewest
   of in cnt[8], ties by the FNV-1a of the pid's 4 LE bytes (the k-th tied, k = hash % ties). SM_E_ARG: a bad role. */
#define SM_POSITIONS   8u
#define SM_TMPL_MASKS  32u
#define SM_TMPL_SIZE   544u
int sm_q_skills(uint16_t q, uint8_t pos, const uint8_t *tmpl, const uint8_t *old, uint8_t *out);
int sm_gen_pos(uint8_t role, uint32_t pid, const uint8_t *cnt);

/* ---- NAME.MKT (format 3 since ABI 8), the market's save (sm_mkt.c; MC 13/11 Q1: one format for the exe, the host runner and the Mod's
   mkt.py). sm_mkt_save writes the world + the open window / season end / league leg + the block log (the CPU moves
   not shown yet) + the host's block through put(ctx, p, n) (< 0: an error, returned at once - nothing more is
   written: the caller's atomic save drops the file); the reader takes the file in chunks of any size into a world
   that holds the shipped snapshot (sm_smw: the same nc / nkeys / start_year, pl[cap]), a FRESH arena (level_base /
   level_youth are its first allocations, as sm_init's) and the host's arrays (win.order / cap, se.smed, lg.row /
   str, log.m[max]). end checks the players (ascending pids below next_pid, fields in range), the clubs' lists (each
   listed player is the club's, every club player listed once), rebuilds the role and division counts, the phases
   against open / lg_open. Any refusal: SM_E_ARG (SM_E_NOMEM: the arena), the world undefined (the market-off path:
   the snapshot again + sm_init). The layout: sm_mkt.c's head comment. */
#define SM_MKT_HTAIL 512u                  /* (ABI 12) the host tail's room (SmMktHost.htail) */
#define SM_MKT_HPID 32u                    /* the human squad's records (a TEAM record 16 + XTRA 14 + 2: <= 32) */
#define SM_MKT_MODE_FULL 0u               /* NAME.MKT header +112, the form of the sections (MC 14/11): 0 = the full state
                                              (the only one; any other is refused). Reserved for a later form, e.g.
                                              compressed, read under the same format id */
typedef struct {
    uint32_t car_fnv, played_fnv;          /* the .CAR's FNV-1a (pairing), SmLeague.played's (host) */
    uint8_t  world, mk;                    /* the world id, the 'MK' save item's copy (the ageing option) */
    uint16_t htail_len;                    /* (ABI 12, NAME.MKT format 6, MC 28/11) the host tail's bytes in htail
                                              (<= SM_MKT_HTAIL; header +126); was pad[2] */
    uint32_t hpid[SM_MKT_HPID];            /* host: the human squad's record slot -> pid (SM_PID_NONE: none) */
    uint8_t  c6_season[SM_MKT_NCO];        /* C6: per country the career season of its last season end (0 until C6) */
    uint16_t c6_year[SM_MKT_NCO];          /* C6: per country its year counter (ages; 0 until C6) */
    uint8_t  htail_bad, hpad[3];           /* (the reader: 1 = the file's tail was malformed or longer than
                                              SM_MKT_HTAIL - ignored, htail_len 0; the host logs it, the market stays on) */
    uint8_t  htail[SM_MKT_HTAIL];          /* the host's opaque tail (section HOSTX): TLV records {u8 tag, u16 len LE,
                                              len bytes}, walking exactly to htail_len. The engine checks only the
                                              chain and never reads a tag: the tags are the host's (the Mod's registry) */
} SmMktHost;
typedef int (*SmPut)(void *ctx, const void *p, uint32_t n);
typedef struct {
    SmWorld *w;
    SmWin *win;
    SmSeasonEnd *se;
    SmLeague *lg;
    SmMoves *log;
    SmMktHost *h;
    SwcArena *a;
    uint32_t off, i, left, fnv, z[9];
    uint8_t b[128];
    uint8_t ph;
    int8_t err;
    uint8_t k, f4;                     /* (row 13: the open record being read / written; the file is format 4) */
    uint16_t oo;                       /* (format 4: the packed order's entries so far) */
    uint16_t hskip;                    /* (format 6: a tail too long for htail, still to skip) */
} SmMkt;
int sm_mkt_save(const SmWorld *w, const SmWin *win, const SmSeasonEnd *se, const SmLeague *lg, const SmMoves *log,
                const SmMktHost *h, SmPut put, void *ctx);
int sm_mkt_begin(SmMkt *s, SmWorld *w, SmWin *win, SmSeasonEnd *se, SmLeague *lg, SmMoves *log, SmMktHost *h,
                 SwcArena *a);
int sm_mkt_feed(SmMkt *s, const uint8_t *p, uint32_t n);
int sm_mkt_end(SmMkt *s);
int sm_htail_ok(const uint8_t *p, uint32_t n);    /* (ABI 12) 1: a host tail's TLV chain walks exactly to n (<= SM_MKT_HTAIL) */

/* ---- MARKET.BIN (MC 13/11, option B): the market as a blob the exe loads at career load into its market alloc.
   The Mod's tools/cpumarket/mkmarketbin.py links `make market-blob`'s objects (sm_abi first) into one image at 0
   and writes it with its R_386_32 sites; the exe's loader (the Mod's mkthook.c) checks it and adds the base. The
   exe calls the market ONLY through this table (sm_abi, the image's first bytes), and the blob calls nothing in the
   exe: its data comes in as pointer arguments. SM_ABI_VERSION goes up with any change to the table or to a record
   the host shares (the sz_* fields let the loader check its own header against the blob's). */
#define SM_ABI_VERSION 12u                /* (2: the SMW1 stream, MC 13/11 option b; 3: q_skills, gen_pos; 4: NAME.MKT;
                                             5: sm_init's season; 6: C6, the per-country season ends;
                                             7: item 3b's need slices (SmWin kn / nn / need, open 3), nnew, the
                                             ageing tri-state; NAME.MKT format 2;
                                             8: game-origin players (MC 20/11): note_game, note_gone, game_rec,
                                             SmWorld game / ngame / game_cap, SM_F_GAME; NAME.MKT format 3;
                                             9: row 13's window instances (MC 22/11): window_begin's country set,
                                             SmWin g / grp / cset, SmWorld nwin; NAME.MKT format 4;
                                             10: 4.3 loans (engine step 2): SmLoan, SmWorld loans / ln / nln / ln_cap /
                                             ln_full, the LOAN kinds and reasons, SM_NEED_FAILED, SE_LOANS (phase 6);
                                             NAME.MKT format 5;
                                             11: loans 2b (MC 24/11 (c)): SmLoan 16 -> 12 B (pa / ca / price4,
                                             sm_loan_pack, SM_LN_*); NAME.MKT format 5 kept - never shipped - its
                                             loan records 12 B;
                                             12: the host tail (MC 28/11): SmMktHost htail_len / htail_bad / htail,
                                             SmMkt hskip; NAME.MKT format 6, section HOSTX - format 5 read with no
                                             tail) */
typedef struct {
    uint32_t abi, size;                /* SM_ABI_VERSION, sizeof(SmAbi) */
    uint16_t sz[14];                   /* SM_ABI_SIZES: SmWorld, SmPlayer, SmClub, SmMove, SmMoves, SmWin, SmSeasonEnd,
                                          SmLeague, SmTable, SmPidMap, SwcArena, SmSmw, SmMktHost, SmMkt */
    int  (*init)(SmWorld *w, uint64_t seed, uint8_t profile, uint32_t season, SwcArena *a);
    uint32_t (*room)(const SmWorld *w, int what);
    int  (*window)(SmWorld *w, int kind, uint32_t wno, SmMoves *out, SwcArena *a);
    int  (*window_begin)(SmWorld *w, SmWin *s, int kind, uint32_t wno, const uint8_t *cset, uint32_t g, SwcArena *a);
    int  (*window_step)(SmWorld *w, SmWin *s, uint32_t budget, SmMoves *out, SwcArena *a);
    int  (*note_move)(SmWorld *w, uint32_t pid, int32_t to, int32_t price, int32_t from_seen, SmMoves *block);
    int  (*note_new)(SmWorld *w, uint32_t club, uint16_t nat, uint16_t born, uint8_t role, uint16_t q, uint32_t *pid);
    int  (*season_end)(SmWorld *w, const SmTable *t, uint32_t nt, const uint8_t *cset, uint32_t cs, int native,
                       SmMoves *out, SwcArena *a);
    int  (*season_end_begin)(SmWorld *w, SmSeasonEnd *s, const SmTable *t, uint32_t nt, const uint8_t *cset,
                             uint32_t cs, int native, SwcArena *a);
    int  (*season_end_step)(SmWorld *w, SmSeasonEnd *s, uint32_t budget, SmMoves *out, SwcArena *a);
    int  (*league_begin)(SmWorld *w, SmLeague *L, int leg, const uint8_t *cset);
    int  (*league_step)(SmWorld *w, SmLeague *L, uint32_t budget, SwcArena *a);
    int  (*league_tables)(const SmWorld *w, const SmLeague *L, const uint8_t *cset, SmTable *t, uint16_t *rows,
                          uint32_t *nt, SwcArena *a);
    int  (*compact)(SmWorld *w, uint32_t *dropped);
    void (*hash)(const SmWorld *w, uint32_t *players, uint32_t *clubs);
    int  (*pidmap_open)(SmPidMap *m, const uint8_t *buf, uint32_t n);
    uint32_t (*pidmap_loc)(const SmPidMap *m, uint32_t pid);
    const uint8_t *(*pidmap_retired)(const SmPidMap *m, uint32_t pid);
    SwcStatus (*arena_init)(SwcArena *a, void *mem, uint32_t size);
    uint32_t (*fnv1a)(const void *p, uint32_t n);
    uint32_t (*fnv1a_more)(uint32_t h, const void *p, uint32_t n);
    const char *const *kind_names;     /* SM_K_N */
    const char *const *reason_names;   /* SM_R_N */
    int  (*smw_begin)(SmSmw *s, SmWorld *w, void *mem, uint32_t size, uint32_t cap);
    int  (*smw_feed)(SmSmw *s, const uint8_t *p, uint32_t n);
    int  (*smw_end)(SmSmw *s, uint32_t *used);
    int  (*q_skills)(uint16_t q, uint8_t pos, const uint8_t *tmpl, const uint8_t *old, uint8_t *out);
    int  (*gen_pos)(uint8_t role, uint32_t pid, const uint8_t *cnt);
    int  (*mkt_save)(const SmWorld *w, const SmWin *win, const SmSeasonEnd *se, const SmLeague *lg,
                     const SmMoves *log, const SmMktHost *h, SmPut put, void *ctx);
    int  (*mkt_begin)(SmMkt *s, SmWorld *w, SmWin *win, SmSeasonEnd *se, SmLeague *lg, SmMoves *log, SmMktHost *h,
                      SwcArena *a);
    int  (*mkt_feed)(SmMkt *s, const uint8_t *p, uint32_t n);
    int  (*mkt_end)(SmMkt *s);
    int  (*note_game)(SmWorld *w, uint32_t club, const uint8_t *rec, uint16_t born, uint8_t role, uint16_t q,
                      uint32_t *pid);
    int  (*note_gone)(SmWorld *w, uint32_t pid, int32_t from_seen);
    const uint8_t *(*game_rec)(const SmWorld *w, uint32_t pid);
} SmAbi;
#define SM_ABI_SIZES { sizeof(SmWorld), sizeof(SmPlayer), sizeof(SmClub), sizeof(SmMove), sizeof(SmMoves), \
                       sizeof(SmWin), sizeof(SmSeasonEnd), sizeof(SmLeague), sizeof(SmTable), sizeof(SmPidMap), \
                       sizeof(SwcArena), sizeof(SmSmw), sizeof(SmMktHost), sizeof(SmMkt) }
extern const SmAbi sm_abi;             /* (sm_abi.c, i486 blob builds only) */

/* The market alloc's budget (mercato-integration.md section 1, MC 13/11): one block the exe allocates at career
   load, World 2026-27 only - the blob + its .bss, the host's records at their world caps, the arena, the moves
   buffer, the window / season-end arrays. The caps below are World 2026-27's measured maxima with their room
   (60,680 players shipped, np max 69,498 over 20 seasons + the youth room; 2,226 clubs); sm_init refuses a world
   past them with SM_E_NOMEM (the exe's "market off" path), so no career ever runs past the budget. */
#define SM_MEM_BUDGET   2634598u            /* 2.4 MiB + 4 KB (MC 16/11: the host's part for 4.3's
                                               remaining items; the caps kept, DPMI only) + SM_GAME_MEM (ABI 8,
                                               MC 20/11: the game-origin store, 5,376 B; DPMI only) + 10,240
                                               (SM_BLOB_MAX 52 -> 62 KB) + SM_LOAN_MEM 98,304 (loans 2b, MC 24/11
                                               (a) + (c): SM_MEM_HOST kept) */
#define SM_BLOB_MAX     (62u * 1024u)       /* image + .bss (mkmarketbin.py refuses more; 47,748 B at ABI 4, 49,988 B
                                               at ABI 6 with C6; 50 -> 52 KB, MC 22/11 (b): row 13 + the loans, the
                                               budget kept - SM_MEM_HOST 17,006 -> 14,958; 52 -> 62 KB, MC 24/11 (a):
                                               1.10 x the loans step 2 image 57,096 B rounded up to 1 KB, the budget
                                               raised by the 10 KB; no golf - it returns only if the memsize gate is
                                               tight). The most the table allows: SM_MEM_BUDGET -
                                               (SM_MEM_SUM - SM_BLOB_MAX) - the host's need (MC 13/11: raised when C6
                                               lands, not before: 48 -> 50 KB with C6, 15/11) */
#define SM_CAP_MAX      76791u              /* player records, generated ones included (16 B + 4 B kept lists; 76,800 -
                                               9 for SmWin.need, ABI 7, MC 15/11: np max 69,533 over 20 seasons) */
#define SM_NP_INIT_MAX  (SM_CAP_MAX - 8192u) /* sm_init: shipped records at most (the rest: youth / fillers) */
#define SM_NC_MAX       2304u               /* clubs (160 B) */
typedef char sm_assert_place[SM_NC_MAX <= SM_PLACE_MASK + 1u ? 1 : -1];   /* (loans 2b, MC 24/11 deviation 2: a place
                                               is a row of a final table of <= nc rows - sm_season_end refuses more -,
                                               so the largest real place, SM_NC_MAX - 1, sits below SM_PLACE_DOWN) */
#define SM_NKEYS_MAX    256u                /* level keys (World 2026-27: 121) */
#define SM_ARENA_MAX    (296u * 1024u)      /* the arena: the worst case measured 288,320 B (World 2026-27, 20 seasons,
                                               either profile, one-call windows: season 1; in slices 283,384; the
                                               league driver adds nothing) - KEPT role lists only: plain (no w->lst)
                                               rebuilds them here, ~590 KB, never in the exe (MC 13/11: 320 -> 296) */
#define SM_MOVES_MAX    13440u              /* the moves buffer, entries (the largest step: ~13k moves) */
#define SM_SIDE_MAX     (12u * SM_NC_MAX + 8u * SM_NKEYS_MAX + 4u * SM_NEED_MAX)   /* the host's SmWin order (2 nc) +
                                               cap (4 nkeys) + need (4 x 43, ABI 7),
                                               SmSeasonEnd smed (4 nkeys), SmLeague row (8 nc) + str (2 nc): 29,868 B
                                               (MC 13/11: it was 6 KB, 21.5 KB short for World 2026-27) */
#define SM_PLAYERS_MEM  (20u * SM_CAP_MAX)  /* SmPlayer 16 B + the kept role lists 4 B */
#define SM_CLUBS_MEM    (160u * SM_NC_MAX)
#define SM_MOVES_MEM    (16u * SM_MOVES_MAX)
#define SM_GAME_MEM     (SM_GAME_REC * SM_GAME_MAX)   /* SmWorld.game (ABI 8): 5,376 B */
#define SM_LOAN_MEM     (12u * SM_LOAN_MAX)           /* SmWorld.ln (loans 2b): 98,304 B */
#define SM_MEM_SUM      (SM_BLOB_MAX + SM_PLAYERS_MEM + SM_CLUBS_MEM + SM_ARENA_MAX + SM_MOVES_MEM + SM_SIDE_MAX \
                         + SM_GAME_MEM + SM_LOAN_MEM)
#define SM_HOST_MIN     12288u              /* the host's own part at least (the Mod's mkthook.c: its context, the read
                                               window, the snapshot's country / division / level arrays; it asserts
                                               its measured need <= SM_MEM_HOST) */
#define SM_MEM_HOST     (SM_MEM_BUDGET - SM_MEM_SUM)   /* the rest: the host's own */
/* the table holds together (MC 13/11): no entry grows without another shrinking or the budget rising */
typedef char sm_assert_budget[SM_MEM_SUM + SM_HOST_MIN <= SM_MEM_BUDGET ? 1 : -1];
typedef char sm_assert_parts[SM_MEM_SUM == 63488u + 1535820u + 368640u + 303104u + 215040u + 29868u + 5376u + 98304u
                             ? 1 : -1];
typedef char sm_assert_loanmem[SM_LOAN_MEM == sizeof(SmLoan) * SM_LOAN_MAX ? 1 : -1];
typedef char sm_assert_host[SM_MEM_HOST == 14958u ? 1 : -1];   /* (ABI 8: the store came with its own budget) */

#endif
