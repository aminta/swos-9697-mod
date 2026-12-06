/* mkthook.h - what mkthook.c (obj4 MKTHOOK) and mktload.c (obj4 MKTLOAD, the .MKT load half) share: the error
   codes, the context in the DPMI block, the functions mktload.c calls (the exe links them by mkthook.py's symbols) */
#ifndef MKTHOOK_H
#define MKTHOOK_H
#include "swefile.h"
#include "swce_market/swosmarket.h"
#include "swce_market/sm_pidmap_fmt.h"  /* (PIDMAP.W5's constants: one home with every reader, MC 24/11) */

#define MKT_FMT     1u
#define MKT_MAGIC   0x544B4D53u                 /* 'SMKT' */
#define MKT_HEADER  32u

enum { MKT_OK = 0, MKT_E_OPEN = -1, MKT_E_SHORT = -2, MKT_E_HEAD = -3, MKT_E_ABI = -4, MKT_E_ROOM = -5,
       MKT_E_LONG = -6, MKT_E_FNV = -7, MKT_E_REL = -8, MKT_E_TABLE = -9,
       MKT_E_ALLOC = -16, MKT_E_SMW = -17, MKT_E_SRC = -18, MKT_E_INIT = -19, MKT_E_PID = -20,
       MKT_E_NOMKT = -21, MKT_E_MKT = -22, MKT_E_PAIR = -23, MKT_E_LEG = -24 };   /* (-21.. the load half: mktload.c) */

#define MKT_SMW5_HEADER 32u
#define MKT_FILE_ENTRY  20u
#define MKT_WIN         4096u
#define MKT_MKT_HEAD    128u                /* (NAME.MKT's head: the engine's PH_HEAD, 128 B; +118 nwin) */
#define MKT_NWIN        1u                  /* (ABI 9 row 13: the SmWin records the host keeps, wn[]; the exe opens no window
                                               instance yet (43-mktx, MC), so its NAME.MKT has nwin 0 and mkt_from_mkt
                                               refuses a file with more than MKT_NWIN open records before the engine
                                               writes any. SM_WIN_OPEN_MAX (64) x sizeof(SmWin) 80 does not fit
                                               SM_MEM_HOST today: MC sizes the table with the window driver) */
#define MKT_NCODE       118u                /* team files 101..218: pidmap.py's file codes (pools 128 + code) */
#define MKT_SLOTS       (2u + 4u * MKT_NCODE)   /* SMW5's file table: PIDMAP, team, XTRA, pool, pool XTRA slots, NAMES.W5 */
#define MKT_SLOT_NAMES  (1u + 4u * MKT_NCODE)   /* (format 4: h3b's names, the last slot) */
#define MKT_SMW5_FMT    0x00050005u         /* SMW5's u16 format | u8 world << 16: format 5 (+ WINH after the snapshot), world 5 */
#define MKT_SMW5_FMT4   0x00050004u         /* (format 4: no WINH - read as before, every window open: the 4.2 behaviour, MC 26/11) */
#define MKT_NHO_MAX     128u                /* WINH homes at most (4.3 player windows; World 5: 91) - a file with more: the market off */
#define MKT_IDX         256u                /* format 4's key index after the club map: per u8 file code, u16 c0 | u8 o0 |
                                               u8 n - 1 (its clubs c0 + j = ordinals o0 + j); no clubs: MKT_NOIDX */
#define MKT_NOIDX       0xFFFFFFFFu
#define MKT_TEAM        684u
#define MKT_PL          38u
#define MKT_NCO_MAX     128u                /* SMW1's countries / divisions (91 / 134 for World 2026-27) */
#define MKT_NDV_MAX     256u
#define MKT_FNV0        0x811C9DC5u
#define MKT_H3BITS      128u                /* (H3-file's memo: ordinals 0..127 of the loaded team file; a file holds at
                                               most 64014 / 684 = 93 teams, a larger ordinal is never memoised) */
#define MKT_NOKEY       0xFFFFFFFFu         /* mkt_start: no human club */
/* 43-mktswap (MC 666 / 669, CONVENTIONS 14d: identity = home, place = current): a team record's club is its occupant's
   HOME word, never its row. mkt_home(t) (mkth3.c) is the ONE row -> club step of the market: t's team word (t[0] file,
   t[1] ordinal) through mkt_hptr (mkth3.c; s7swap.py: s7_home_key; 0 = no S7 - the word itself), MKT_NOHOME for an occupant with
   no home (an S7 pool club) or a file outside 101..218. Every SMW5 club-map use takes the home word's parts below; a
   MKT_NOHOME never reaches them (each site returns "not a market club" first: no 0xFFFF-derived offset). */
#define MKT_NOHOME      0xFFFFu
#define MKT_HCODE(h)    (((h) & 0xFFu) - 101u)                          /* its SMW5 file code */
#define MKT_HORD(h)     ((h) >> 8 & 0xFFu)                              /* its ordinal in that file */
#define MKT_HKEY(h)     (MKT_HCODE(h) | MKT_HORD(h) << 16)              /* mkt_start's key (the club map's u8 code | u16 ord << 16) */
#define MKT_HWHERE(h)   (MKT_HCODE(h) << 16 | MKT_HORD(h))              /* mkt_locs' where (code << 16 | ord) */
#define MKT_HHERE(h)    (MKT_HCODE(h) << 16 | MKT_HORD(h) << 5)         /* PIDMAP's loc of its slot 0 (code << 16 | ord << 5) */
uint32_t mkt_home(const uint8_t *t);   /* (mkth3.c, MKTAGE band) */

typedef struct {
    const SmAbi *abi;
    SmWorld w;
    SwcArena a;
    SmMoves mv;
    SmSmw smw;                          /* (the snapshot's stream state; the start only) */
    uint8_t *win;                       /* the read window (MKT_WIN), the block's own: the start and h3 */
    uint32_t nc, pre, pre_fnv;          /* SMW5's file table + club map: [32, pre) of the file, read again by h3 and
                                           checked against pre_fnv (the FNV-1a of those bytes at the start) */
    uint32_t used;
    SmWin wn[MKT_NWIN];                 /* the market's runtime state the save writes (part 4): the window, season */
    SmSeasonEnd se;                     /* end and league leg (none open until their hooks exist), their arrays the */
    SmLeague lg;                        /* block's SM_SIDE_MAX part (MKT_TAKE, zeroed); the host's NAME.MKT block */
    SmMktHost h;
    int fh;                             /* (NAME.MKT's handle while the save writes it) */
    uint32_t bn;                        /* (the bytes waiting in win: the save's write buffer, MKT_WIN) */
    uint32_t loc[SM_SQUAD_CAP], slot[SM_SQUAD_CAP];     /* (mkt_records' scratch: PIDMAP locs, SMW5 slots) */
    uint8_t ent[1 + SM_SQUAD_CAP][MKT_FILE_ENTRY];     /* (the slots' entries: PIDMAP's, then by first player;
                                           loc .. ent, 916 B: mkt_h3_team's names scratch after its fetch) */
    uint32_t hpid[SM_SQUAD_CAP];        /* mkt_h3_team's scratch: the club's pids, q, roles, the frame, and per */
    uint16_t hq[SM_SQUAD_CAP];          /* slot the record it found there: FNV-1a of nat +0 + name +3..+24, then */
    uint8_t hrole[SM_SQUAD_CAP], hout[16], hkeep[16][12];  /* +2, +27, +33..+37 (the game's bytes), held (name) */
    uint8_t hrec[SM_SQUAD_CAP - 14][MKT_PL];          /* (the hidden real players' records: their names, the clash rule) */
    uint32_t h3bits[MKT_H3BITS / 32];   /* H3-file's memo (MC 16/11): the ordinals rewritten in teamFileBuffer since its
                                           last load - valid only while the game's teamsLoaded is 2 (the hook's mark; every
                                           load sets 1, every clear 0, the game tests it for 0 only). mkt_h3_forget at every
                                           world change */
    uint32_t h3calls, h3done;           /* (H3-file calls, rewrites done: the harness's counters) */
    int h3rc;                           /* (the last H3-file error, MKT_E_*: the harness reads it; 0 none) */
    uint32_t swruns, swdone, swskip, swone;   /* H3-cache (MC 16/11): sweeps run, clubs rewritten, clubs the fresh
                                           world's identity skipped, sweeps on the per-club path (no arena tail / the
                                           test switch) - the harness's counters */
    int swrc;                           /* (the last sweep error, MKT_E_*; 0 none) */
    uint32_t jobs, hbuy, hsell, hmatch; /* the job change (MC 16/11): job ends done; the human's transfers h1 fed
                                           to SmWorld (players in, out) and slots already the club's */
    int jobrc;                          /* (the last job change error, MKT_E_*; 0 none) */
    uint32_t only;                      /* the sweep's filter (the BUY / SALE hooks): a team word + 1 - only that club's
                                           cached copies are rewritten; 0: every record */
    uint32_t touch;                     /* a purchase of a seller's slot < 16 noted, the game's replacement pending
                                           until its own tail has run (mkt_buy -> mkt_buy_end): the seller's team word
                                           + 1 | MKT0.dirty << 17 | the slot << 18 */
    uint32_t tkey;                      /* (while touch is set: the bought record's identity, mkt_kfnv) */
    uint32_t hnew, hown;                /* the game's replacements noted (MC 20/11 ruling 4): an invented player ->
                                           sm_note_new at the seller; a seller's own player moved into the slot (4.0.6
                                           cpurefill FROM SQUAD) -> already the seller's, nothing to write */
    uint32_t rmskip;                    /* (a sale noted: the removal that ends it has nothing to note) */
    uint32_t hmiss;                     /* purchases the resolver gave no pid (a player from outside the world, a slot
                                           the caches show but SmWorld does not): hpid stays SM_PID_NONE, never guessed */
    int trrc;                           /* (the last BUY / SALE hook error: MKT_E_*, or the engine's SM_E_*; 0 none) */
    uint32_t hgone, hgmiss;             /* the SALE's overwritten player (MC 20/11 c): the buyer's player cseg_56129
                                           wrote ours over, noted gone (sm_note_gone: out of the world); sales to a
                                           market club where no such player was resolved (nothing noted gone) */
    uint32_t hgfull;                    /* the BUY's invented players sm_note_game refused (SM_E_FULL: every store
                                           entry live - dead ones are evicted first, MC 20/11 Q2; a guard): the seller's
                                           slot keeps the game's record, unnoted - never a NAMES.W5-named player */
    uint32_t hgret;                     /* (the BUY's invented players noted on a full store by evicting a released
                                           game-origin player's entry: he retired with it - SM_MORE, MC 21/11) */
    uint32_t gpick, gslot, gat, gpid;   /* the SALE's pick (MC 20/11, item 2): cseg_56129's own choice, read where it
                                           has chosen and not yet copied - the buyer's team word + 1 (0: none pending),
                                           the slot it overwrites (| MKT_GEMPTY: an empty one), that record's address,
                                           its player's pid by identity (SM_PID_NONE: not resolved) */
    uint32_t hgslot;                    /* (self-check: sales where the pick's slot is not the one slot of that record
                                           showing our player after the game's copy) */
    uint32_t ddir, dslot, dfee;         /* the deal in progress (MC 21/11): MKT_DBUY (cseg_592D5, the human buys) or
                                           MKT_DSALE (cseg_55F53, a CPU offer accepted), | MKT_DMAIN once its main leg
                                           took dfee; 0 outside a deal. dslot = [dseg_17A6CE] and dfee = offerAmount
                                           as the deal's entry found them */
    uint32_t hdir0;                     /* (self-check: BUY / SALE sites reached with no deal direction set) */
    uint8_t xn, hj[SM_SQUAD_CAP - 14];  /* (MC 21/11 item 3) mkt_h3_team's hidden real players: count (in hrec), their j
                                           (hq / hrole index) - mkt_h3_xtra's XTRA block */
    uint32_t xdone;                     /* (the XTRA blocks rewritten: the harness's counter) */
    uint32_t jobon, xjob, xdup, xwage;  /* a job change in progress (mkt_job_begin .. mkt_job_end): cseg_5DB56's XTRA
                                           block is rewritten from SmWorld (mkt_h3_xjob); xjob = those rewrites done,
                                           xdup = its players dropped as already in careerTeam 0..15 (expected 0); xwage =
                                           xtra_wage's blocks rebuilt from the extras' bit (mkt_h3_xwage) */
    uint32_t bmiss;                     /* (43-age, MC 23/11) the club just read: bit j = its player j's PIDMAP loc had
                                           BORN_MISSING (loc bit 15, mkt_loc_take: cleared at the read) - no age shown */
    uint32_t nh;                        /* 4.3 player windows (Davide 26/11, MC's WINH ruling): SMW5 format 5's homes in
                                           winh (= SmWorld's homes); 0: a format 4 file, no windows known - every week open */
    uint8_t winh[4u * MKT_NHO_MAX];     /* per SmClub.home: summer B, E, winter B, E, weeks of the year (FFh: none) */
    uint8_t codeh[MKT_IDX];             /* per club-map file code: its clubs' home (FFh: no clubs) - format 5's CODEH */
} MktCtx;
#define MKT_GEMPTY 0x100u
#define MKT_DBUY 1u
#define MKT_DSALE 2u
#define MKT_DMAIN 0x100u
#define MKT_XN 14u                          /* (an XTRA block's players: xtra.py MAX_EXTRA, slots 16..29) */

static inline void mkt_h3_forget(MktCtx *x)    /* (the world replaced or changed: every memo entry stale) */
{
    uint32_t i;
    for (i = 0; i < MKT_H3BITS / 32; i++)
        x->h3bits[i] = 0;
}

typedef struct { uint32_t off, n; uint8_t *dst; } MktCut;
#define MKT_W1_MAX  128u                /* (A2, the Gueye fix 29/11: careerworld's W1 records - the World 2026-27 cup clubs
                                           of WORLD05.TMD rebuilt at every load, careerFileBuffer's word of them) */
#define MKT_SW_MAX  289u                /* H3-cache: the cached records a sweep takes (careerworld's SEL_CAP 160 + currentTeam
                                           + MKT_W1_MAX) */
int mkt_h3_sweep(uint32_t fresh);       /* (mkth3.c; 0.. the clubs rewritten, or MKT_E_*) */
int mkt_h3_sweep_w1(uint32_t fresh);              /* (A2: the W1 records only - a load, after w_load_tail rebuilt them; host: 0) */
int mkt_job_begin(const uint8_t *ct, uint32_t team);   /* (mkth3.c, h1: before cseg_5A6A1's write-back) */
int mkt_job_end(const uint8_t *ct);                    /* (mkth3.c, H3-job: after cseg_5DB56, the new club) */
uint32_t mkt_h3_xjob(uint8_t *blk, const uint8_t *ct, uint32_t n);   /* (mkth3.c: the job's XTRA block, xl_read's tail) */
uint32_t mkt_h3_xwage(uint8_t *blk, const uint8_t *ct, uint32_t n);    /* (mkth3.c: xtra_wage's re-read, the human's extras) */
int mkt_buy(const uint8_t *ct, const uint8_t *sr, uint32_t team, uint32_t slot, int32_t price);   /* (mkth3.c part 6: */
int mkt_buy_end(const uint8_t *sr);                    /*  the human's purchase, before / after the game's tail; */
int mkt_sale(const uint8_t *ct, uint32_t buyer, uint32_t slot, int32_t price);   /* his sale (buyer: a team word) or any
                                                          removal (MKT_NOKEY: a free agent) of careerTeam's slot */
int mkt_callup(const uint8_t *ct, const uint8_t *sr, uint32_t team, uint32_t slot);   /* (a B-team call-up: human2) */
typedef struct { uint32_t seed; uint8_t profile, on, ageing, dirty; } MktItem;   /* the 'MKT0' save item (ageing: bit 0 =
                                           SI, the AGEING row; the option's only home. dirty (+7, MC 16/11): bit 0 set
                                           right before the host writes SmWorld - sm_init at a start / restart, the
                                           forced MKT_TEST move - and cleared when the H3-cache sweep after it is done;
                                           a load sweeps only when the .CAR has it set. The NAME.MKT reader never sets it:
                                           it restores a world the saved caches already show) */
#define MKT_AG_DV   0x80u               /* MKT0.ageing bit 7: the change list is on this release's data (R, mkt_prevslot_in) */
void mkt_prevslot_in(uint32_t world, uint32_t n, uint8_t *e, const uint8_t *ct);   /* (R + the dup draw, mkthook.c) */
extern uint16_t mkt_ps_log[6];
#define MKT_ON_NONE 0u                  /* MKT0.on: no item (a 4.2 .CAR, another world) */
#define MKT_ON      1u                  /*  the market on, NAME.MKT paired with the .CAR at each save */
#define MKT_ON_WAIT 2u                  /*  off: restarts at the career's next season end (MC 13/11 S3) */

extern MktCtx *mkt_ctx;
extern int mkt_err, mkt_line;
extern MktItem mkt_item;
extern uint32_t mkt_job, mkt_job_team;    /* (mkthook.c: the job change in progress, h1 -> h2 -> H3-job) */
extern uint16_t mkt_profile;              /* (the NEW CAREER row's value: 0 / 1 the engine's profile, 2 OFF) */
extern uint16_t mkt_ageing;               /* (the NEW CAREER row INVECCHIAMENTO: 0 NO, 1 SI) */
extern uint8_t mkt_rowseen;               /* (the row's default set in this NEW CAREER flow) */
extern uint32_t mkt_seed_force;           /* (harness: a fixed seed) */
extern char mkt_car[SWEF_NAMEMAX];
void mkt_name(char *d, const uint8_t *e);
int mkt_file_ok(const uint8_t *e, uint8_t *win, MktCut *c, uint32_t nc);
int mkt_records(uint32_t c, uint32_t *where, uint32_t *pid, uint8_t *rec, uint32_t *got);
extern int (*mkt_from)(MktCtx *x);       /* mkt_start(.., season 0): the .MKT reader (mktload.c), set by mktload.py */
extern void (*mkt_waitp)(uint32_t k);     /* mktload.c's wait line (Davide 14/11): 0 saving, 1 loading, 2 a new career, 3 its end; 0 = none */
int mkt_dpmi(uint32_t ax, uint32_t *bx, uint32_t *cx, uint32_t *si, uint32_t *di);
int32_t mkt_pass(const char *name, uint8_t *win, MktCut *c, uint32_t nc, uint32_t hlo, uint32_t hhi, uint32_t *fnv);
int mkt_start(uint32_t key, uint32_t seed, uint8_t profile, uint32_t season);
int mkt_hpid(const uint8_t *ct);         /* (after a fresh start: careerTeam's slots -> pids) */
int mkt_same(const uint8_t *p, const uint8_t *q);   /* (mkth3.c: two records' identity, nat + name; A3 too) */
int mkt_head(MktCtx *x, MktCut *c, uint32_t nc);   /* (mkth3.c: SMW5's head again, its FNV checked; A3 too) */
int mkt_hmatch(const uint8_t *ct, uint32_t release);   /* (mkth3.c: hpid; release 1 = h1's, and the restart's Q-1) */
int mkt_locs(uint32_t c, uint32_t *where, uint32_t *pid);         /* (mkt_records' halves, h3) */
int mkt_fetch(uint32_t n, const uint32_t *pid, uint8_t *const *dst, uint32_t *got);
int mkt_h3_team(uint8_t *t, const uint8_t *sr);  /* (h3: a CPU club's 684-B record from SmWorld; mkth3.c part 3) */
void mkt_stop(void);
/* MKT_TEST builds only (MKT_H4, never in a release): BIOS ticks at the phase boundaries of a market start / load
   (Regia 14/11: the load's split) - 0 the load's start, 1 the .CAR's FNV, 2 MARKET.BIN, 3 SMW5.DAT, 4 PIDMAP.W5,
   5 the arena, 6 sm_init / NAME.MKT, 7 the load's end; the job end (MC 29/11 J1): 8 its start, 9 after the full sweep,
   10 after the old club's W1 rewrite; the fallback's restart (MC 29/11 (c)): 11 its start, 12 after sm_init + hpid +
   A3, 13 after the sweeps */
#ifdef MKT_H4
extern uint32_t mkt_tk[14];
#define MKT_TICK(i) (mkt_tk[i] = *(volatile uint32_t *)0x46C)
#else
#define MKT_TICK(i) ((void)0)
#endif
#endif
