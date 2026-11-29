/* mktload.c - the CPU market's load half (4.3, Mercato CPU), obj4 swreg.MKTLOAD_AT..MKTLOAD_END (MC 14/11: 4 KB right
   after MKTHOOK; MKTAGE after it, last). Linked by mktload.py after mkthook.c, whose symbols it calls (mkthook.h); also
   the new career's start (mkt_new_in, moved here from MKTHOOK: MC 14/11, the overflow band) and the wait line.

   A career load (engine.after_process, after ProcessCareerFile; LoadCareerFile's `call LoadFile` chained first to
   keep the file's name: A0 there) in World 2026-27 (the world byte 5), by the 'MKT0' item it loaded:
     on 1 (MKT_ON): the .CAR's FNV-1a (pairing; from LoadFile's buffer, mkt_car_hash - MC 14/11 C), the market started from NAME.MKT instead of sm_init
        (mkt_start season 0 -> mkt_from_mkt): a fresh block, MARKET.BIN, the SMW5 snapshot, then NAME.MKT fed to the
        engine's reader in window chunks. It becomes the market (mkt_ctx) only when ALL of it is good: the reader's
        own checks (tag, format, rules, mode, sizes, every field, the FNV, no byte short or more), world 5, car_fnv =
        the .CAR's, the human's club = careerTeam's, seed / profile = MKT0's, no league leg open or played (their
        SmLeague.played is the league hooks' to set again: until they exist such a file is refused).
     on 0 (MKT_ON_NONE: a career started DISATTIVATO, or a .CAR from before 4.3 - no item; Davide 14/11, M-c): the
        market off, silently - no box, nothing read, never restarted.
     on 2 (MKT_ON_WAIT: the fallback already taken, saved so): the market stays off, no box.
   The fallback (MC 13/11 S3; MC 14/11: never half applied): any refusal frees the whole block (mkt_stop: nothing of
   the .MKT stays), MKT0.on = 2, the warning box in the exe's language (not for MKT_E_ALLOC, no DPMI memory: a machine
   under 16 MB, MC 16/11 - silent, as a new career there, which starts with on 2); the .CAR loads intact, the game as without a
   market. A stale NAME.MKT is not deleted (the pairing refuses it). mkt_restart(season), at the career's next season
   end (its hook: with the season-end hooks), starts a fresh market at that season (sm_init(seed, profile, S)) and sets
   on 1: the next save writes a new pair.
   mkt_load_rc: the last load's result (0 the market on from NAME.MKT; < 0 the MKT_E_* refusal, the box shown;
   1 not a market career / not a *.CAR; 2 on 2, still off; 3 on 0, off). mkt_load_fnv: the .CAR's FNV-1a. */
#include "mkthook.h"


#define MKT_W32(o) (w[o] | w[(o) + 1] << 8 | w[(o) + 2] << 16 | (uint32_t)w[(o) + 3] << 24)   /* (w: PIDMAP's head) */

__attribute__((section(".data"))) int mkt_load_rc = 1;
__attribute__((section(".data"))) uint32_t mkt_load_fnv = 0;
__attribute__((section(".data"))) char mkt_msg[64] = { 0 };    /* the box's text (mktload.py: the exe's language) */
__attribute__((section(".data"))) char mkt_mk[SWEF_NAMEMAX] = { 0 };   /* NAME.MKT of the career being loaded */
__attribute__((section(".data"))) uint32_t mkt_car_mem = 0;  /* 1: mkt_load_fnv = the .CAR's bytes as LoadFile read them */

/* MC 14/11 C: the .CAR's FNV-1a from LoadFile's buffer (mkt_load_name: right after LoadFile returned, before any later
   hook of the load could touch the buffer - mktload.py asserts the site's previous target is the game's LoadFile),
   not read back from the disk; the save still reads its .CAR back */
void mkt_car_hash(const uint8_t *p, uint32_t n)
{
    uint32_t h = MKT_FNV0;
    while (n--)
        h = (h ^ *p++) * 0x01000193u;
    mkt_load_fnv = h;
    mkt_car_mem = 1;
}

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

/* mkt_start's season 0 (mkthook.c, into the fresh block, SMW5's body FNV good): PIDMAP.W5 by its 32-B header (MC
   14/11 D: 'PIDM', format 1, world 5, the size its counts give = SMW5's entry's; one window - mkt_records reads it
   whole at every use), then NAME.MKT (mkt_mk) whole through the engine's reader, then the pairing. 0 = read and
   paired */
int mkt_from_mkt(MktCtx *x)
{
    const SmAbi *abi = x->abi;
    const uint8_t *pe = x->ent[0], *w = x->win;
    SmMkt s;
    char pn[18];
    uint32_t f;
    int h, n, e = MKT_E_MKT;
    if (!pe[0])
        return MKT_E_SRC;
    mkt_name(pn, pe);
    if (mkt_pass(pn, x->win, 0, 0, 0, SM_PIDMAP_HEADER, &f) < (int)SM_PIDMAP_HEADER
        || MKT_W32(0) != SM_PIDMAP_MAGIC
        || w[4] != SM_PIDMAP_FMT || w[SM_PIDMAP_O_WORLD] != 5
        || SM_PIDMAP_HEADER + SM_PIDMAP_LOC * MKT_W32(SM_PIDMAP_O_NPID) + SM_PIDMAP_RET * MKT_W32(SM_PIDMAP_O_NRET)
           != (pe[12] | pe[13] << 8 | pe[14] << 16 | (uint32_t)pe[15] << 24))
        return MKT_E_SRC;
    if (swe_recover(mkt_mk) < 0)        /* (the atomic save's contract: a cut save's MK$ removed, a complete MK! made */
        return MKT_E_MKT;               /*  NAME.MKT - before any open; swefile.h) */
    if ((h = swe_fopen_r(mkt_mk)) < 0)
        return MKT_E_NOMKT;
    if (!abi->mkt_begin(&s, &x->w, x->wn, &x->se, &x->lg, &x->mv, &x->h, &x->a)) {
        uint32_t fed = 0, k;            /* (ABI 9: the 128-B head alone first - its nwin checked against the host's
                                           MKT_NWIN records before the engine writes any open record past wn[]) */
        while ((n = swe_fread(h, x->win, MKT_WIN)) > 0) {
            k = fed < MKT_MKT_HEAD && (uint32_t)n > MKT_MKT_HEAD - fed ? MKT_MKT_HEAD - fed : (uint32_t)n;
            if (abi->mkt_feed(&s, x->win, k))
                break;
            fed += k;
            if (fed >= MKT_MKT_HEAD && x->w.nwin > MKT_NWIN) {
                n = -1;
                break;
            }
            if (k < (uint32_t)n && abi->mkt_feed(&s, x->win + k, n - k))
                break;
            fed += n - k;
        }
        if (!n && !abi->mkt_end(&s))   /* (a read error, a refused chunk or too many open records: n != 0; the end */
            e = 0;                      /*  checks size + FNV) */
    }
    swe_fclose(h);
    if (e)
        return e;
    if (x->h.car_fnv != mkt_load_fnv || x->h.world != 5)
        return MKT_E_PAIR;
    {   /* (C6: any country's leg played) */
        uint32_t i, d = 0;
        for (i = 0; i < sizeof x->lg.done; i++)
            d |= ((const uint8_t *)x->lg.done)[i];
        if (x->lg.phase || d)
            return MKT_E_LEG;
    }
    return 0;
}

/* the wait line (Davide 14/11: "ATTENDERE: SALVATAGGIO" / "ATTENDERE: CARICAMENTO" in the exe's language, mktload.py):
   quietend's way - the screen's bottom strip (rows 190-199) cleared in the virtual screen, the text drawn there by the
   game's DrawMenuText (small font), that strip copied to the video memory; then the virtual screen's strip put back as
   it was (a 4 KB DPMI block of its own holds it meanwhile: no DPMI memory, no line). k 0: before NAME.MKT's write,
   1: before its read, 2: before a new career's first season (sm_init); k 3, when that is over: the video memory's
   strip = the virtual screen's again (MC 14/11: nothing left on the screen). The pseudo registers D0..A6 kept. MKT_H4 builds keep the line drawn, 1 bit a pixel, in
   mkt_wsnap (the harness's check). */
__attribute__((section(".data"))) char mkt_wtxt[3][40] = { { 0 }, { 0 }, { 0 } };
#define MKT_STRIP (10 * 320)
#ifdef MKT_H4
__attribute__((section(".data"))) uint8_t mkt_wsnap[MKT_STRIP / 8 + 4] = { 0 };    /* (+ the line's k + 1, 0 none) */
__attribute__((section(".data"))) uint32_t mkt_wvirt = 0;       /* (the virtual screen's address: the harness's compare) */
#endif
#ifdef MKT_BOX
extern uint8_t *MKT_LINADR;             /* linAdr384k: the virtual screen (320 x 200) */
extern uint8_t MKT_SMALLT[], MKT_DELTA;
extern uint32_t MKT_REGS[15];           /* the game's pseudo registers D0..D7, A0..A6 */
void MKT_DRAWTEXT(void);

void mkt_wait(uint32_t k)
{
    uint32_t r[15], i, bx = 0, cx = MKT_WIN, si = 0, di = 0;
    uint8_t *v = MKT_LINADR + 190 * 320, *t;
    volatile uint8_t *vga = (volatile uint8_t *)0xA0000 + 190 * 320;
    if (k > 2) {
        for (i = 0; i < MKT_STRIP; i++)
            vga[i] = v[i];
        return;
    }
    if (mkt_dpmi(0x0501, &bx, &cx, &si, &di))
        return;
    t = (uint8_t *)(bx << 16 | (cx & 0xFFFF));
    for (i = 0; i < 15; i++)
        r[i] = MKT_REGS[i];
    for (i = 0; i < MKT_STRIP; i++)
        t[i] = v[i], v[i] = 0;
    MKT_REGS[8] = (uint32_t)mkt_wtxt[k];    /* A0 the text, A1 the font, D1 x, D2 y, D3 the colour */
    MKT_REGS[9] = (uint32_t)MKT_SMALLT;
    MKT_REGS[1] = 8, MKT_REGS[2] = 192, MKT_REGS[3] = 2;
    MKT_DELTA = 0;
    __asm__ volatile("pushal\n\tcall MKT_DRAWTEXT\n\tpopal" : : : "memory", "cc");
    for (i = 0; i < MKT_STRIP; i++)
        vga[i] = v[i];
#ifdef MKT_H4
    for (i = 0; i < MKT_STRIP / 8; i++)
        mkt_wsnap[i] = 0;
    for (i = 0; i < MKT_STRIP; i++)
        if (v[i])
            mkt_wsnap[i >> 3] |= (uint8_t)(1 << (i & 7));
    mkt_wsnap[MKT_STRIP / 8] = (uint8_t)(k + 1);
    mkt_wvirt = (uint32_t)MKT_LINADR;
#endif
    for (i = 0; i < MKT_STRIP; i++)
        v[i] = t[i];
    for (i = 0; i < 15; i++)
        MKT_REGS[i] = r[i];
    bx = cx = 0;
    mkt_dpmi(0x0502, &bx, &cx, &si, &di);
}
#else
__attribute__((section(".data"))) uint32_t mkt_waits[4] = { 0, 0, 0, 0 };  /* (host tests: the lines shown, the ends) */
void mkt_wait(uint32_t k)
{
    mkt_waits[k > 3 ? 3 : k]++;
}
#endif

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

#ifdef MKT_H4
/* (MC 16/11, MKT_TEST builds only - compiled out of a release) mkt_test_mv = { pid + 1, to club }: right after a new
   career's start and sweep, player pid moves to club `to` through sm_note_move (price 0, as the host's own move) and
   the sweep is withheld - MKT0.dirty 1: a save now carries an unswept SmWorld change, its load must sweep */
__attribute__((section(".data"))) uint32_t mkt_test_mv[2] = { 0, 0 };
__attribute__((section(".data"))) int mkt_test_rc = 1;

static void mkt_test_move(void)
{
    MktCtx *x = mkt_ctx;
    uint32_t i;
    if (!x || !mkt_test_mv[0])
        return;
    for (i = 0; i < x->w.np && x->w.pl[i].pid != mkt_test_mv[0] - 1; i++)
        ;
    mkt_test_rc = i < x->w.np ? x->abi->note_move(&x->w, mkt_test_mv[0] - 1, (int32_t)mkt_test_mv[1], 0,
                                                  x->w.pl[i].club, 0) : -1;
    if (!mkt_test_rc)
        mkt_item.dirty = 1;
}
#endif

/* a new career (world: its world byte, ct: careerTeam's first two bytes): the item, the market on in World 2026-27,
   its first season prepared under the wait line "preparing the market" (MC 14/11: sm_init ~5 s at 13400) */
void mkt_new_in(uint32_t world, const uint8_t *ct)
{
    uint32_t i;
    int r;
    for (i = 0; i < sizeof mkt_item; i++)
        ((uint8_t *)&mkt_item)[i] = 0;
    if (world == 5)                     /* (R: a new career's change list is on this data - never remapped) */
        mkt_item.ageing = MKT_AG_DV;
    mkt_stop();
    mkt_rowseen = 0;                    /* (the next NEW CAREER flow opens on the default again) */
    if (world != 5 || mkt_profile > 1)  /* (M-c: DISATTIVATO = the item zeroed, on 0: no market, no .MKT) */
        return;
    mkt_item.seed = mkt_seed_force ? mkt_seed_force : *(volatile uint32_t *)0x46C;  /* (DOS/4GW maps the 1st MB) */
    mkt_item.profile = (uint8_t)mkt_profile;
    mkt_item.ageing = (uint8_t)(MKT_AG_DV | (mkt_ageing & 1));   /* (the AGEING row; fixed for the career from here) */
    mkt_item.on = MKT_ON;
    mkt_wait(2);
    MKT_TICK(1);                        /* (MC 14/11: the NEW CAREER start's time, in the load's slots 1..7) */
    mkt_item.dirty = 1;                 /* (sm_init writes SmWorld: dirty until the sweep after it) */
    if (!(r = mkt_start(mkt_key(ct), mkt_item.seed, mkt_item.profile, 1)) && ((r = mkt_hpid(ct)) < 0
                                                                              || (r = mkt_h3_sweep(1)) < 0))
        mkt_stop(), mkt_err = r;        /* (hpid: careerTeam's slots -> pids; MKT_E_SRC = a half-applied install, off; */
    else if (r == MKT_E_ALLOC)          /*  the sweep: the caches from SmWorld, the fresh world's identity skipped) */
        mkt_item.on = MKT_ON_WAIT;      /* (MC 16/11: less than 16 MB - no DPMI block: the market waits, on 2, saved so - */
    mkt_item.dirty = 0;                 /*  no box at any load; each season end tries again, as the fallback) */
#ifdef MKT_H4
    mkt_test_move();                    /* (MC 16/11, MKT_TEST only: a forced CPU move, its sweep withheld: dirty) */
#endif
    MKT_TICK(7);
    mkt_wait(3);
}

/* a career just loaded as car (world: its world byte, ct: careerTeam's file / ordinal): see the head comment */
int mkt_load_car(const char *car, uint32_t world, const uint8_t *ct)
{
    uint32_t i, dot = 0;
    int r;
    mkt_stop();
    mkt_rowseen = 0;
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
        return mkt_car_mem = 0, mkt_load_rc = 1;    /* (another world: no market; a season .SEA: none either) */
    if (mkt_item.on != MKT_ON)          /* (on 2: the fallback taken, still waiting; on 0: OFF or a career from before */
        return mkt_car_mem = 0, mkt_load_rc = mkt_item.on == MKT_ON_WAIT ? 2 : 3;   /*  4.3 - silent, M-c) */
    mkt_mk[dot + 1] = 'M', mkt_mk[dot + 2] = 'K', mkt_mk[dot + 3] = 'T';
    MKT_TICK(0);
    r = mkt_car_mem ? 0 : mkt_car_fnv(car, &mkt_load_fnv);  /* (no LoadFile hash - host tests: read back) */
    MKT_TICK(1);
    if (!r) {
        mkt_wait(1);                    /* (NAME.MKT about to be read; MC 29/11: the line stays over the sweeps too) */
        r = mkt_start(mkt_key(ct), mkt_item.seed, mkt_item.profile, 0);
        if (!r && mkt_item.dirty & 1) { /* (MC 16/11: a save that caught an unswept SmWorld change - only the .CAR's */
            if ((r = mkt_h3_sweep(0)) >= 0)     /*  bit decides; the NAME.MKT reader never sets it) */
                r = 0, mkt_item.dirty = 0;
        }
        if (!r && (r = mkt_h3_sweep_w1(1)) >= 0)  /* (A2, the Gueye fix 29/11: the W1 records were rebuilt from their */
            r = 0;                      /*  team files by w_load_tail - SmWorld's squads onto them; a dirty load too,
                                            the full sweep has no W1 since J1) */
        mkt_wait(3);
    }
    if (r) {
        mkt_stop();
        mkt_item.on = MKT_ON_WAIT;
        if (r != MKT_E_ALLOC)           /* (MC 16/11: no DPMI memory is no missing data - no box, the market waits) */
            mkt_box();
    }
    MKT_TICK(7);
    mkt_car_mem = 0;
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
    mkt_wait(2);                        /* (MC 29/11: the "preparing" line over sm_init and every sweep - the W1 one
                                            non-fresh, ~250 ticks: the screen never looks frozen) */
    mkt_item.dirty = 1;                 /* (sm_init writes SmWorld: dirty until the sweep after it) */
    if (!(r = mkt_start(mkt_key(ct), mkt_item.seed, mkt_item.profile, season))
        && (r = mkt_hpid(ct)) >= 0      /* (a clean hpid from careerTeam: nothing of the refused / missing .MKT) */
        && (r = mkt_h3_sweep(0)) >= 0   /* (not fresh: the caches hold the game's own squads of the waiting seasons) */
        && (r = mkt_h3_sweep_w1(0)) >= 0)   /* (+ the W1 records, all: MC 29/11 J1 - the full sweep has no W1) */
        r = 0, mkt_item.on = MKT_ON;
    else if (r < 0 && mkt_ctx)
        mkt_stop(), mkt_err = r;
    mkt_item.dirty = 0;                 /* (swept, or the market still waiting: nothing unswept either way) */
    mkt_wait(3);
    return r;
}

#ifdef MKT_SITES
extern uint8_t MKT_WORLD;
extern uint8_t MKT_CT[];
void mkt_car_name(void);                /* (mkthook.c: A0's name -> mkt_car) */
void MKT_LOADFILE(void);                /* LoadCareerFile's `call LoadFile`'s previous target */

void mkt_new(void)
{
    mkt_new_in(MKT_WORLD, MKT_CT);
}

extern volatile uint16_t MKT_NFM2;      /* (careerworld: numForeignMarketPlayers2, careerForeignMarketPlayers) */
extern uint8_t MKT_CFMP[];

void mkt_age_load(void);                /* (mkth3.c) */

void mkt_prevslot(void)                 /* (engine.after_load: R, before the load tail; then mkth3's mkt_age_load - one */
{                                       /*  callback: the trailer's world cave has no room for a second) */
    mkt_prevslot_in(MKT_WORLD, MKT_NFM2, MKT_CFMP, MKT_CT);
    mkt_age_load();
}

extern uint8_t MKT_XTEAM[];             /* (xtra.py's xteam: the team word of the block xtra_wage has cached) */

void mkt_loaded(void)
{
    MKT_XTEAM[0] = MKT_XTEAM[1] = 0xFF; /* (MC 22/11: the cached block may be another career's - the next wage re-reads) */
    mkt_load_car(mkt_car, MKT_WORLD, MKT_CT);
}

int mkt_restart(uint32_t season)
{
    return mkt_restart_in(MKT_WORLD, MKT_CT, season);
}

extern uint8_t *MKT_A1;                 /* the game's pseudo registers A1 (LoadFile's buffer) and D1 (the bytes read) */
extern uint32_t MKT_D1;
__attribute__((section(".data"))) uint8_t *mkt_car_buf = 0;

void mkt_load_pre(void)                 /* (before LoadFile: the name, its buffer; no hash yet) */
{
    mkt_car_name();
    mkt_car_buf = MKT_A1;
    mkt_car_mem = 0;
}

void mkt_load_post(void)                /* (LoadFile read the file: ZF = 1) */
{
    mkt_car_hash(mkt_car_buf, MKT_D1);
}

__asm__(".globl mkt_load_name\nmkt_load_name:\n\tpushal\n\tcall mkt_load_pre\n\tpopal\n\tcall MKT_LOADFILE\n"
        "\tpushfl\n\tpushal\n\tjnz 1f\n\tcall mkt_load_post\n1:\tpopal\n\tpopfl\n\tret\n");
#endif
