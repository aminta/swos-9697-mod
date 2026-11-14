/* mktload.c - the CPU market's load half (4.3, Mercato CPU), obj4 swreg.MKTLOAD_AT..MKTLOAD_END (MC 14/11: 4 KB after
   MKTAGE). Linked by mktload.py after mkthook.c, whose symbols it calls (mkthook.h).

   A career load (engine.after_process, after ProcessCareerFile; LoadCareerFile's `call LoadFile` chained first to
   keep the file's name: A0 there) in World 2026-27 (the world byte 5), by the 'MKT0' item it loaded:
     on 1 (MKT_ON): the .CAR read back (its FNV-1a, pairing), the market started from NAME.MKT instead of sm_init
        (mkt_start season 0 -> mkt_from_mkt): a fresh block, MARKET.BIN, the SMW5 snapshot, then NAME.MKT fed to the
        engine's reader in window chunks. It becomes the market (mkt_ctx) only when ALL of it is good: the reader's
        own checks (tag, format, rules, mode, sizes, every field, the FNV, no byte short or more), world 5, car_fnv =
        the .CAR's, the human's club = careerTeam's, seed / profile = MKT0's, no league leg open or played (their
        SmLeague.played is the league hooks' to set again: until they exist such a file is refused).
     on 0 (MKT_ON_NONE: a 4.2 .CAR, no item): seed = the FNV-1a of the .CAR as loaded, profile 0 (REALISTICO), and
        the fallback below. Written into the item at the next save.
     on 2 (MKT_ON_WAIT: the fallback already taken, saved so): the market stays off, no box.
   The fallback (MC 13/11 S3; MC 14/11: never half applied): any refusal frees the whole block (mkt_stop: nothing of
   the .MKT stays), MKT0.on = 2, the warning box in the exe's language; the .CAR loads intact, the game as without a
   market. A stale NAME.MKT is not deleted (the pairing refuses it). mkt_restart(season), at the career's next season
   end (its hook: with the season-end hooks), starts a fresh market at that season (sm_init(seed, profile, S)) and sets
   on 1: the next save writes a new pair.
   mkt_load_rc: the last load's result (0 the market on from NAME.MKT; < 0 the MKT_E_* refusal, the box shown;
   1 not a market career / not a *.CAR; 2 on 2, still off). mkt_load_fnv: the .CAR's FNV-1a it computed. */
#include "mkthook.h"

__attribute__((section(".data"))) int mkt_load_rc = 1;
__attribute__((section(".data"))) uint32_t mkt_load_fnv = 0;
__attribute__((section(".data"))) char mkt_msg[64] = { 0 };    /* the box's text (mktload.py: the exe's language) */
__attribute__((section(".data"))) char mkt_mk[SWEF_NAMEMAX] = { 0 };   /* NAME.MKT of the career being loaded */

static uint32_t mkt_key(const uint8_t *ct)  /* careerTeam -> SMW5's club map key (mkt_new_in's rule) */
{
    return ct[0] - 101u < MKT_NCODE ? (uint32_t)(ct[0] - 101) | (uint32_t)ct[1] << 16 : 0xFFFFFFFFu;
}

/* NAME.CAR's FNV-1a read back through a 4 KB DPMI block of its own (mkt_pass' window; no market block yet): 0, or
   MKT_E_ALLOC / MKT_E_OPEN */
static int mkt_car_fnv(const char *car, uint32_t *f)
{
    uint32_t bx = 0, cx = MKT_WIN, si = 0, di = 0;
    int r;
    if (mkt_dpmi(0x0501, &bx, &cx, &si, &di))
        return MKT_E_ALLOC;
    r = mkt_pass(car, (uint8_t *)(bx << 16 | (cx & 0xFFFF)), 0, 0, 0, 0xFFFFFFFFu, f) < 0 ? MKT_E_OPEN : 0;
    bx = cx = 0;
    mkt_dpmi(0x0502, &bx, &cx, &si, &di);
    return r;
}

/* mkt_start's season 0 (mkthook.c, into the fresh block): NAME.MKT (mkt_mk) whole through the engine's reader, then
   the pairing. 0 = read and paired */
int mkt_from_mkt(MktCtx *x)
{
    const SmAbi *abi = x->abi;
    SmMkt s;
    int h, n, e = MKT_E_MKT;
    if (swe_recover(mkt_mk) < 0)        /* (the atomic save's contract: a cut save's MK$ removed, a complete MK! made */
        return MKT_E_MKT;               /*  NAME.MKT - before any open; swefile.h) */
    if ((h = swe_fopen_r(mkt_mk)) < 0)
        return MKT_E_NOMKT;
    if (!abi->mkt_begin(&s, &x->w, &x->wn, &x->se, &x->lg, &x->mv, &x->h, &x->a)) {
        while ((n = swe_fread(h, x->win, MKT_WIN)) > 0 && !abi->mkt_feed(&s, x->win, n))
            ;
        if (!n && !abi->mkt_end(&s))   /* (a read error or a refused chunk: n != 0; the end checks size + FNV) */
            e = 0;
    }
    swe_fclose(h);
    if (e)
        return e;
    if (x->h.car_fnv != mkt_load_fnv || x->h.world != 5)
        return MKT_E_PAIR;
    if (x->lg.phase || x->lg.done)
        return MKT_E_LEG;
    return 0;
}

/* the box (instcheck's way: ShowErrorMenu's continueMenu, the small font); the game's pseudo registers D0..A6 kept
   (MKT_BOX: the exe's link; the host tests count it) */
#ifdef MKT_BOX
extern uint32_t MKT_ERRTEXT, MKT_A6R, MKT_REGS[15];
extern uint16_t MKT_FONTW;              /* continueMenu's entry 0 flags word (10h: the big font) */
void MKT_SHOWMENU(void);
extern uint8_t MKT_CONTMENU[];

static void mkt_box(void)
{
    uint32_t r[15], i;
    for (i = 0; i < 15; i++)
        r[i] = MKT_REGS[i];
    MKT_ERRTEXT = (uint32_t)mkt_msg;
    MKT_A6R = (uint32_t)MKT_CONTMENU;
    MKT_FONTW &= 0xFFEF;
    __asm__ volatile("pushal\n\tcall MKT_SHOWMENU\n\tpopal" : : : "memory", "cc");
    MKT_FONTW |= 0x10;
    for (i = 0; i < 15; i++)
        MKT_REGS[i] = r[i];
}
#else
__attribute__((section(".data"))) int mkt_boxes = 0;    /* (host tests: the boxes shown) */
static void mkt_box(void)
{
    mkt_boxes++;
}
#endif

/* a career just loaded as car (world: its world byte, ct: careerTeam's file / ordinal): see the head comment */
int mkt_load_car(const char *car, uint32_t world, const uint8_t *ct)
{
    uint32_t i, dot = 0;
    int r;
    mkt_stop();
    for (i = 0; i < SWEF_NAMEMAX - 1 && car[i]; i++) {
        mkt_mk[i] = car[i];
        if (car[i] == '.')
            dot = i;
        else if (car[i] == '\\' || car[i] == '/' || car[i] == ':')
            dot = 0;
    }
    mkt_mk[i] = 0;
    if (world != 5 || !dot || i != dot + 4 || (car[dot + 1] | 0x20) != 'c' || (car[dot + 2] | 0x20) != 'a'
        || (car[dot + 3] | 0x20) != 'r')
        return mkt_load_rc = 1;         /* (another world: no market; a season .SEA: none either) */
    if (mkt_item.on == MKT_ON_WAIT)
        return mkt_load_rc = 2;
    mkt_mk[dot + 1] = 'M', mkt_mk[dot + 2] = 'K', mkt_mk[dot + 3] = 'T';
    MKT_TICK(0);
    r = mkt_car_fnv(car, &mkt_load_fnv);
    MKT_TICK(1);
    if (!r) {
        if (mkt_item.on == MKT_ON_NONE) {   /* (a 4.2 .CAR: its seed from its bytes, REALISTICO) */
            mkt_item.seed = mkt_load_fnv;
            mkt_item.profile = 0;
            r = MKT_E_NOMKT;
        } else
            r = mkt_start(mkt_key(ct), mkt_item.seed, mkt_item.profile, 0);
    }
    if (r) {
        mkt_stop();
        mkt_item.on = MKT_ON_WAIT;
        mkt_box();
    }
    MKT_TICK(7);
    return mkt_load_rc = r;
}

/* the fallback's restart (MC 13/11 S3), at the career's next season end (season = the career season starting): a
   market waiting (on 2) starts fresh, sm_init(seed, profile, season); 0 = on, else MKT_E_* (still waiting) or 1
   (nothing to restart) */
int mkt_restart_in(uint32_t world, const uint8_t *ct, uint32_t season)
{
    int r;
    if (world != 5 || mkt_item.on != MKT_ON_WAIT || !season)
        return 1;
    if (!(r = mkt_start(mkt_key(ct), mkt_item.seed, mkt_item.profile, season)))
        mkt_item.on = MKT_ON;
    return r;
}

#ifdef MKT_SITES
extern uint8_t MKT_WORLD;
extern uint8_t MKT_CT[];
void mkt_car_name(void);                /* (mkthook.c: A0's name -> mkt_car) */
void MKT_LOADFILE(void);                /* LoadCareerFile's `call LoadFile`'s previous target */

void mkt_loaded(void)
{
    mkt_load_car(mkt_car, MKT_WORLD, MKT_CT);
}

int mkt_restart(uint32_t season)
{
    return mkt_restart_in(MKT_WORLD, MKT_CT, season);
}

__asm__(".globl mkt_load_name\nmkt_load_name:\n\tpushal\n\tcall mkt_car_name\n\tpopal\n\tjmp MKT_LOADFILE\n");
#endif
