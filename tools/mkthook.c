/* mkthook.c - the CPU market's exe hooks (4.3, Mercato CPU), obj4 swreg.MKTHOOK_AT..MKTHOOK_END (0x16800..0x18000,
   MC 13/11). Part 1: MARKET.BIN's loader (MC 13/11 option B, internal/handoff/mercato-integration.md section 1b).

   mkt_load(name, mem, cap, &abi, &used) reads MARKET.BIN (tools/cpumarket/mkmarketbin.py) through the engine's file
   layer (swefile.h: no int 21h of its own) into mem (the market alloc's first bytes, 16-aligned), checks it - tag,
   format, ABI version, sizes, the exact length (a truncated or longer file), the FNV-1a of image + relocations,
   ascending in-image relocation sites, the entry table's version / size / record sizes against this header's -
   adds mem to every relocation site, zeroes the .bss after the image, and returns 0 with *abi = the entry table and
   *used = image + .bss rounded to 16 (the rest of mem is the caller's again: the relocations were read past it).
   Any failure returns an MKT_E_* code, mem's contents undefined: the caller takes the "market off" path (the
   warning box, no market until the next season end) and logs the code. The blob calls nothing in the exe; the
   hooks call it only through *abi.

   Part 2: the career start (mkt_start; MC 13/11 W1 + the DPMI alloc). One linear block of SM_MEM_BUDGET from DPMI
   int 31h 0501h (freed by mkt_stop: 0502h - a career exit, a new career, the load of another one), laid out:
       MARKET.BIN (image + .bss) | MktCtx (SmWorld, arena, moves, the stream state) | the read window (4 KB) |
       pl[SM_CAP_MAX] | cl[nc] | co / dv / lv (placed by the blob's SMW1 stream reader) | lst[SM_CAP_MAX] |
       moves (SM_MOVES_MAX) | the side arrays + the game-origin store (SmWorld.game, SM_GAME_MEM; ABI 8) |
       arena (the rest, >= SM_ARENA_MAX)
   DATA\SMW5.DAT (tools/cpumarket/mksmw5.py) is read once in window-sized chunks (any shorter DOS read works too):
   the header; the source-file table + club map, only their FNV-1a kept (h3 reads them again and checks it) and
   PIDMAP.W5's entry; the SMW1 snapshot fed to sm_smw_feed through the table (the engine's one reader, MC 13/11
   option b); the body's FNV-1a against the header's. PIDMAP.W5's size + FNV against its entry (a half-applied
   patcher update: off). Then swc_init +
   sm_init through the table. Any failure: an MKT_E_* code in mkt_err (the harness reads it), the block freed, the
   market off. */
#include "mkthook.h"


static uint32_t mkt_fnv(const uint8_t *p, uint32_t n, uint32_t h)
{
    while (n--)
        h = (h ^ *p++) * 0x01000193u;
    return h;
}

static int mkt_read(int h, void *buf, uint32_t n)       /* exactly n bytes: 0, else MKT_E_SHORT */
{
    int r = swe_fread(h, buf, n);
    return r == (int)n ? 0 : MKT_E_SHORT;
}

static int mkt_load_h(int h, uint8_t *mem, uint32_t cap, const SmAbi **abi, uint32_t *used)
{
    static const uint16_t sz[] = SM_ABI_SIZES;
    uint32_t hd[8], img, bss, need, nrel, i, prev, fnv;
    uint8_t extra;
    const SmAbi *t;
    if (mkt_read(h, hd, MKT_HEADER))
        return MKT_E_SHORT;
    if (hd[0] != MKT_MAGIC || (hd[1] & 0xFFFF) != MKT_FMT || hd[6] || hd[7])
        return MKT_E_HEAD;
    if (hd[1] >> 16 != SM_ABI_VERSION)
        return MKT_E_ABI;
    img = hd[2], bss = hd[3], nrel = hd[5];
    if (img < sizeof(SmAbi) || img > SM_BLOB_MAX || bss > SM_BLOB_MAX - img || nrel > img / 4)   /* (52 KB, MC 22/11:
                                           test_mktbin_blob_max) */
        return MKT_E_HEAD;
    need = (img + bss + 15) & ~15u;
    if ((uint32_t)mem & 15 || need > cap || 4 * nrel > cap - need)
        return MKT_E_ROOM;
    uint32_t *rel = (uint32_t *)(mem + need);   /* (read past the blob: the caller's room, given back) */
    if (mkt_read(h, mem, img) || mkt_read(h, rel, 4 * nrel))
        return MKT_E_SHORT;
    if (swe_fread(h, &extra, 1) != 0)
        return MKT_E_LONG;
    fnv = mkt_fnv((const uint8_t *)rel, 4 * nrel, mkt_fnv(mem, img, 0x811C9DC5u));
    if (fnv != hd[4])
        return MKT_E_FNV;
    for (i = 0, prev = 0; i < nrel; prev = rel[i++] + 4)
        if (rel[i] < prev || rel[i] > img - 4)
            return MKT_E_REL;
    for (i = 0; i < nrel; i++)
        *(uint32_t *)(mem + rel[i]) += (uint32_t)mem;
    for (i = img; i < need; i++)
        mem[i] = 0;
    t = (const SmAbi *)mem;
    if (t->abi != SM_ABI_VERSION || t->size != sizeof(SmAbi))
        return MKT_E_TABLE;
    for (i = 0; i < sizeof sz / sizeof sz[0]; i++)
        if (t->sz[i] != sz[i])
            return MKT_E_TABLE;
    *abi = t;
    *used = need;
    return MKT_OK;
}

int mkt_load(const char *name, uint8_t *mem, uint32_t cap, const SmAbi **abi, uint32_t *used)
{
    int h = swe_fopen_r(name), r;
    if (h < 0)
        return MKT_E_OPEN;
    r = mkt_load_h(h, mem, cap, abi, used);
    swe_fclose(h);
    return r;
}

/* ---- part 2: the career start --------------------------------------------------------------------------------- */

/* the host's part of SM_MEM_BUDGET (SM_MEM_HOST, MC 13/11): the context, the window, the snapshot's country /
   division / level arrays at their caps, the 16-byte roundings of the block's 9 pieces */
typedef char mkt_assert_host[((sizeof(MktCtx) + 15u) & ~15u) + MKT_WIN + 8u * MKT_NCO_MAX
                             + (sizeof(SmDiv) + sizeof(SmLevel)) * MKT_NDV_MAX + 14u * 16u <= SM_MEM_HOST ? 1 : -1];

/* the hooks' state in obj4 (.data, never in a save: 23bis) */
__attribute__((section(".data"))) MktCtx *mkt_ctx = 0;
__attribute__((section(".data"))) uint32_t mkt_handle = 0;
__attribute__((section(".data"))) int mkt_err = 0;
__attribute__((section(".data"))) int mkt_line = 0;      /* (the source line of the last refusal: the log line) */
#define FAIL do { mkt_line = __LINE__; goto out; } while (0)

int mkt_dpmi(uint32_t ax, uint32_t *bx, uint32_t *cx, uint32_t *si, uint32_t *di)
{
    uint32_t cf;
    __asm__ volatile("int $0x31\n\tsbbl %%edx, %%edx"
                     : "+a"(ax), "+b"(*bx), "+c"(*cx), "+S"(*si), "+D"(*di), "=d"(cf) : : "cc", "memory");
    return cf ? -1 : 0;
}

/* the job change in progress (h1 sets both before cseg_942F2's `call cseg_5A6A1`, h3 clears them after the new club's
   load): the old club's SmWorld index + 1 (0 = not a market club / no job change) and its game team number */
__attribute__((section(".data"))) uint32_t mkt_job = 0;
__attribute__((section(".data"))) uint32_t mkt_job_team = 0;
/* 43-mktswap (MC 666 / 669): the row -> club step (mkthook.h MKT_NOHOME). mkt_hptr = s7swap.c's s7_home_key (cdecl,
   s7swap.py's add_ptr; 0: no S7 linked): the S7 registry club in the word's row -> its home word, 0xFFFF a pool club
   with no home, any other word (not S7_FA / S7_FB, no registry) the word itself. */
__attribute__((section(".data"))) uint32_t (*mkt_hptr)(uint32_t) = 0;

uint32_t mkt_home(const uint8_t *t)
{
    uint32_t w = t[0] | (uint32_t)t[1] << 8, h = mkt_hptr ? mkt_hptr(w) & 0xFFFFu : w;
    return h != MKT_NOHOME && MKT_HCODE(h) < MKT_NCODE ? h : MKT_NOHOME;
}

/* season 0's reader (mktload.c's mkt_from_mkt; mktload.py writes its address): 0 = no load half linked */
__attribute__((section(".data"))) int (*mkt_from)(MktCtx *x) = 0;
__attribute__((section(".data"))) void (*mkt_waitp)(uint32_t k) = 0;  /* (mktload.c's mkt_wait, mktload.py) */
#ifdef MKT_H4
__attribute__((section(".data"))) uint32_t mkt_tk[14] = { 0 };
/* (MC 16/11, test builds only) DPMI 0500h's largest free block just before and just after mkt_start's 0501h: the
   harness reads them at memsize 8 / 16 (the smallest machines the market runs on) */
__attribute__((section(".data"))) uint32_t mkt_dfree[2] = { 0 };
static uint32_t mkt_largest(void)
{
    uint32_t b[12], bx = 0, cx = 0, si = 0, di = (uint32_t)b;
    b[0] = 0;
    return mkt_dpmi(0x0500, &bx, &cx, &si, &di) ? 0 : b[0];
}
#endif

void mkt_stop(void)
{
    uint32_t bx = 0, cx = 0, si = mkt_handle >> 16, di = mkt_handle & 0xFFFF;
    if (mkt_handle)
        mkt_dpmi(0x0502, &bx, &cx, &si, &di);
    mkt_handle = 0;
    mkt_ctx = 0;
    mkt_job = mkt_job_team = 0;
}

#define MKT_TAKE(p, n) (p = (void *)(m + at), at += ((n) + 15) & ~15u, at <= SM_MEM_BUDGET)

static uint32_t mkt_u32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

/* ---- part 3: the file helpers of the records by pid (mkt_records, mkt_hpid: mkth3.c in MKTAGE since 15/11) -------
   No seek, no resident table: a pass reads a file whole from its start, copying the cuts asked for; a source file is
   checked whole against its SMW5 slot (size + FNV): any mismatch = MKT_E_SRC (a half-applied patcher update: the
   market off, MC 13/11). */

void mkt_name(char *d, const uint8_t *e)               /* "DATA\" + a slot's 8.3 name */
{
    uint32_t i;
    d[0] = 'D', d[1] = 'A', d[2] = 'T', d[3] = 'A', d[4] = '\\';
    for (i = 0; i < 12 && e[i]; i++)
        d[5 + i] = (char)e[i];
    d[5 + i] = 0;
}

/* DATA\<name> from its start, through win, until hhi bytes are in (0xFFFFFFFF: all of it): the cuts copied, the
   FNV-1a of [hlo, hhi) in *fnv. The bytes read, or -1 */
int32_t mkt_pass(const char *name, uint8_t *win, MktCut *c, uint32_t nc, uint32_t hlo, uint32_t hhi,
                        uint32_t *fnv)
{
    uint32_t pos = 0, i, a, b, f = MKT_FNV0;
    int h = swe_fopen_r(name), n = 0;
    if (h < 0)
        return -1;
    while (pos < hhi && (n = swe_fread(h, win, MKT_WIN)) > 0) {
        for (i = 0; i < nc; i++) {
            a = c[i].off > pos ? c[i].off : pos;
            b = c[i].off + c[i].n < pos + n ? c[i].off + c[i].n : pos + n;
            for (; a < b; a++)
                c[i].dst[a - c[i].off] = win[a - pos];
        }
        a = hlo > pos ? hlo : pos;
        b = hhi < pos + n ? hhi : pos + n;
        if (a < b)
            f = mkt_fnv(win + a - pos, b - a, f);
        pos += n;
    }
    swe_fclose(h);
    *fnv = f;
    return n < 0 ? -1 : (int32_t)pos;
}

/* R + the dup draw (the Gueye fix, MC + Regia 29/11, scope v2; MC: MKTHOOK). A World 2026-27 career saved on the
   previous release's data (4.2: no MKT0 item - on 0 - and MKT0.ageing bit 7 clear) has its CPU squads' change list
   (careerForeignMarketPlayers: dw team, db place, db ext, the 38-B player; NFM2 entries, 352 at most) on the previous
   data's clubs and slots. Called once per load before the load tail rebuilds the cup clubs (careerworld w_load_tail ->
   w_chg) and before any LoadTeamFile (cseg_243BD) - mktload.c mkt_prevslot, engine.after_load - on the list in memory:
   1. R: each entry of a club DATA\PREVSLOT.W5 lists (cpumarket/prevslot.py: 16-B header 'PSLT', fmt 1, world 5, u16
      n, FNV-1a of the body, the previous data's FNV; n x { u16 old team word, u16 new (FFFF: gone), u8 slot[16] (FF:
      gone or not unique) } sorted) moves to its club's new team word and its replaced player's new slot; its club or
      its replaced player gone: place FF, which every applier skips (xleft's gx_0..2, w_chg) - the counters untouched.
   2. the dup draw (MC 29/11 (b)): a remapped entry whose player (nat + 22-B name) is already in its club's record of
      this data (DATA\TMW5.fff's: a 4.2 replacement who is now a real squad player, Tajon Buchanan at Villarreal)
      would list him twice and keep the bought player's slot from the data: its player becomes a DATA\POOL05.DAT player
      (the pool the game's buy draws from), drawn from the pool index (team word * 31 + place) * 2654435761 mod the
      pool's size onwards - no game RNG -, the first one not in that record, not in careerTeam, of the leaving
      player's position class (keeper / defender / midfielder / forward: +26 bits 5-7, 0 / 1-3 / 4-6 / 7) when one is
      left, else of any class. The same load = the same draw.
   Then MKT0.ageing bit 7 marks the list as on this data: the next save keeps it, so it runs once. No / a bad
   PREVSLOT.W5: nothing changed, the bit stays clear (a later load with the file remaps). mkt_ps_log: remapped,
   dropped, not listed (the club's slots unchanged), over the cap (entries past 352, never read), drawn, rc (0 ok /
   nothing to do, 1 no DPMI memory, 2 no or bad PREVSLOT.W5, 3 a team file or the pool unreadable: that entry kept as
   remapped, 4 skipped: not a World 2026-27 career, 5 skipped: a career on this data already) - the harness reads it. */
__attribute__((section(".data"))) uint16_t mkt_ps_log[6] = { 0 };
__attribute__((section(".data"))) char mkt_ps_name[12] = "PREVSLOT.W5";
__attribute__((section(".data"))) char mkt_pool_name[12] = "POOL05.DAT";
__attribute__((section(".data"))) char mkt_tmw_name[12] = "TMW5.000";
#define MKT_PS_HEAD 16u
#define MKT_PS_ENT  20u
#define MKT_PS_MAX  0xF000u
#define MKT_POOL_MAX (900u * 58u)
#define MKT_CL_MAX  352u
#define MKT_U16(q)  ((uint32_t)(q)[0] | (uint32_t)(q)[1] << 8)

static uint32_t mkt_pcls(const uint8_t *pl)     /* the position class of a 38-B player */
{
    uint32_t v = pl[26] >> 5;
    return v ? v < 4 ? 1u : v < 7 ? 2u : 3u : 0u;
}

static int mkt_pin(const uint8_t *pl, const uint8_t *rec)  /* pl (nat + 22-B name) among rec's 16 players */
{
    uint32_t s, i;
    for (s = 0; s < 16; s++, rec += MKT_PL) {
        if (!rec[3] || rec[0] != pl[0])
            continue;
        for (i = 3; i < 25 && rec[i] == pl[i]; i++)
            ;
        if (i == 25)
            return 1;
    }
    return 0;
}

static void mkt_draw(uint8_t *e, const uint8_t *rec, const uint8_t *ct, const uint8_t *pool, uint32_t np)
{
    uint32_t i, k, c = mkt_pcls(rec + MKT_PL * e[2]), pass;
    const uint8_t *q;
    k = (MKT_U16(e) * 31u + e[2]) * 2654435761u % np;
    for (pass = 0; pass < 2; pass++)
        for (i = 0; i < np; i++) {
            q = pool + 58u * ((k + i) % np) + 20;
            if (q[3] && (pass || mkt_pcls(q) == c) && !mkt_pin(q, rec) && !mkt_pin(q, ct + 76)) {
                for (c = 0; c < MKT_PL; c++)
                    e[4 + c] = q[c];
                mkt_ps_log[4]++;
                return;
            }
        }
}

void mkt_prevslot_in(uint32_t world, uint32_t n, uint8_t *e, const uint8_t *ct)
{
    uint32_t sz = MKT_PS_MAX + MKT_POOL_MAX + 608u + MKT_WIN, bx = sz >> 16, cx = sz & 0xFFFF, si = 0, di = 0, k, lo, hi,
             m, w, f, i, np = 0;
    uint8_t *b, *t, *u, *pool, *rec, *x, *win;
    char name[18];
    MktCut c;
    for (i = 0; i < 6; i++)
        mkt_ps_log[i] = 0;
    if (world != 5) {                   /* (MC 29/11: World 2026-27 careers only - another world's .CAR has no MKT0 either,
                                           on 0 / bit 7 clear as a 4.2 one: the world byte decides, rc 4, nothing touched) */
        mkt_ps_log[5] = 4;
        return;
    }
    if (mkt_item.on != MKT_ON_NONE || mkt_item.ageing & MKT_AG_DV) {
        mkt_ps_log[5] = 5;              /* (a career on this data: a 4.3 start / restart, or remapped once already) */
        return;
    }
    if (n > MKT_CL_MAX)
        mkt_ps_log[3] = (uint16_t)(n - MKT_CL_MAX), n = MKT_CL_MAX;
    if (!n) {
        mkt_item.ageing |= MKT_AG_DV;
        return;
    }
    if (mkt_dpmi(0x0501, &bx, &cx, &si, &di)) {
        mkt_ps_log[5] = 1;
        return;
    }
    b = (uint8_t *)(bx << 16 | (cx & 0xFFFF));
    pool = b + MKT_PS_MAX, rec = pool + MKT_POOL_MAX, win = rec + 608;
    c.off = 0, c.n = MKT_PS_MAX, c.dst = b;
    mkt_name(name, (const uint8_t *)mkt_ps_name);
    sz = (uint32_t)mkt_pass(name, win, &c, 1, MKT_PS_HEAD, 0xFFFFFFFFu, &f);
    k = MKT_U16(b + 6);
    t = b + MKT_PS_HEAD;
    if (sz > MKT_PS_MAX || sz != MKT_PS_HEAD + MKT_PS_ENT * k || b[0] != 'P' || b[1] != 'S' || b[2] != 'L'
        || b[3] != 'T' || b[4] != 1 || b[5] != 5 || f != (MKT_U16(b + 8) | MKT_U16(b + 10) << 16))
        mkt_ps_log[5] = 2;
    else {
        for (x = e; n--; x += 42) {
            if (x[2] >= 16)
                continue;               /* (already skipped by every applier: xleft) */
            w = MKT_U16(x);
            for (lo = 0, hi = k; lo < hi;) {
                m = (lo + hi) >> 1;
                if (MKT_U16(t + MKT_PS_ENT * m) < w)
                    lo = m + 1;
                else
                    hi = m;
            }
            u = t + MKT_PS_ENT * lo;
            if (lo == k || MKT_U16(u) != w) {
                mkt_ps_log[2]++;
                continue;
            }
            if (MKT_U16(u + 2) == 0xFFFF || u[4 + x[2]] == 0xFF) {
                x[2] = 0xFF, mkt_ps_log[1]++;
                continue;
            }
            x[0] = u[2], x[1] = u[3], x[2] = u[4 + x[2]], mkt_ps_log[0]++;
            if (x[0] < 101 || x[0] > 218)
                continue;
            mkt_tmw_name[5] = (char)('0' + x[0] / 100), mkt_tmw_name[6] = (char)('0' + x[0] / 10 % 10);
            mkt_tmw_name[7] = (char)('0' + x[0] % 10);
            c.off = 2u + MKT_TEAM * x[1] + 76u, c.n = 608u, c.dst = rec;   /* (the club's 16 players in this data) */
            mkt_name(name, (const uint8_t *)mkt_tmw_name);
            if (mkt_pass(name, win, &c, 1, 0, c.off + 608u, &f) < (int32_t)(c.off + 608u)) {
                mkt_ps_log[5] = 3;
                continue;
            }
            if (!mkt_pin(x + 4, rec))
                continue;
            if (!np) {                  /* (the pool, once: only a load with a dup case reads it) */
                c.off = 0, c.n = MKT_POOL_MAX, c.dst = pool;
                mkt_name(name, (const uint8_t *)mkt_pool_name);
                sz = (uint32_t)mkt_pass(name, win, &c, 1, 0, 0xFFFFFFFFu, &f);
                np = sz <= MKT_POOL_MAX && !(sz % 58u) ? sz / 58u : 0;
                if (!np) {
                    mkt_ps_log[5] = 3;
                    continue;
                }
            }
            mkt_draw(x, rec, ct, pool, np);
        }
        mkt_item.ageing |= MKT_AG_DV;
    }
    bx = cx = 0;
    mkt_dpmi(0x0502, &bx, &cx, &si, &di);
}

int mkt_file_ok(const uint8_t *e, uint8_t *win, MktCut *c, uint32_t nc)    /* whole, size + FNV as e */
{
    char name[18];
    uint32_t f;
    if (!e[0])
        return MKT_E_SRC;               /* (an empty slot: the build had no such file) */
    mkt_name(name, e);
    return mkt_pass(name, win, c, nc, 0, 0xFFFFFFFFu, &f) == (int32_t)mkt_u32(e + 12) && f == mkt_u32(e + 16)
           ? 0 : MKT_E_SRC;
}

static uint32_t mkt_whn(const MktCtx *x)   /* format 5's WINH + CODEH bytes (format 4: 0) */
{
    return x->nh ? 4u * x->nh + MKT_IDX : 0;
}

/* SMW5.DAT read once, in MKT_WIN chunks: [0, 32) the header; [32, pre) the file table + club map (only their FNV
   kept, and PIDMAP.W5's entry, the first); [pre, end) the SMW1 snapshot, fed to the blob's stream reader, which
   places the world's arrays at m + at. The body's FNV (32..end) against the header's. */
static int mkt_start_in(uint8_t *m, uint32_t key, uint32_t seed, uint8_t profile, uint32_t season)
{
    MktCtx *x;
    const SmAbi *abi;
    uint8_t hb[MKT_SMW5_HEADER], *win;
    uint32_t at, i, pos = 0, lo, hi, fnv = MKT_FNV0, body = 0, used, cm = 0, human = 0, side, cmo, snap = 0;
    uint8_t ag;
    int h = -1, n, e = mkt_load("DATA\\MARKET.BIN", m, SM_MEM_BUDGET, &abi, &at);
    MKT_TICK(2);
    if (e)
        return e;
    x = (MktCtx *)(m + at);
    at += (sizeof *x + 15) & ~15u;
    for (i = 0; i < sizeof *x; i++)     /* (DPMI memory is not zeroed) */
        ((uint8_t *)x)[i] = 0;
    x->abi = abi;
    x->win = win = m + at;
    at += MKT_WIN;
    e = MKT_E_SMW;
    if ((h = swe_fopen_r("DATA\\SMW5.DAT")) < 0)
        FAIL;
    while ((n = swe_fread(h, win, MKT_WIN)) > 0) {    /* (DOS may return fewer bytes: any chunk size works) */
        for (i = pos; i < pos + n && i < MKT_SMW5_HEADER; i++)
            hb[i] = win[i - pos];
        if (pos + n < MKT_SMW5_HEADER) {
            pos += n;
            continue;
        }
        if (pos < MKT_SMW5_HEADER) {    /* (the header complete: 'SMW5', format 5 / 4, world 5, the body's FNV, nf, nc) */
            if (mkt_u32(hb) != 0x35574D53u || mkt_u32(hb + 12) != MKT_SLOTS || (x->nc = mkt_u32(hb + 16)) > SM_NC_MAX)
                FAIL;
            if (mkt_u32(hb + 4) != MKT_SMW5_FMT && mkt_u32(hb + 4) != MKT_SMW5_FMT4) {  /* (another format - a format 3 */
                e = MKT_E_SRC;                    /*  SMW5 from an older patcher run: the market off, never a lookup in */
                FAIL;                             /*  the wrong layout, MC 15/11) */
            }
            x->nh = mkt_u32(hb + 4) == MKT_SMW5_FMT ? mkt_u32(hb + 24) : 0;   /* (format 4: no WINH, nh 0) */
            snap = mkt_u32(hb + 20);
            if (x->nh > MKT_NHO_MAX)
                FAIL;
            body = mkt_u32(hb + 8);
            x->pre = MKT_SMW5_HEADER + MKT_FILE_ENTRY * MKT_SLOTS + 4u * (x->nc + MKT_IDX);
            x->pre_fnv = MKT_FNV0;
            if (abi->smw_begin(&x->smw, &x->w, m + at, SM_MEM_BUDGET - at, SM_CAP_MAX))
                FAIL;
        }
        lo = pos < MKT_SMW5_HEADER ? MKT_SMW5_HEADER : pos;
        fnv = mkt_fnv(win + lo - pos, pos + n - lo, fnv);
        hi = pos + n < x->pre ? pos + n : x->pre;
        if (lo < hi)
            x->pre_fnv = mkt_fnv(win + lo - pos, hi - lo, x->pre_fnv);
        for (i = lo; i < hi && i < MKT_SMW5_HEADER + MKT_FILE_ENTRY; i++)
            x->ent[0][i - MKT_SMW5_HEADER] = win[i - pos];   /* (PIDMAP.W5's entry) */
        cmo = MKT_SMW5_HEADER + MKT_FILE_ENTRY * MKT_SLOTS;
        for (i = lo > cmo ? lo : cmo; i < hi && i < cmo + 4 * x->nc; i++) {  /* (the club map: the key's club) */
            cm = cm >> 8 | (uint32_t)win[i - pos] << 24;
            if (((i - cmo) & 3) == 3 && cm == key && !human)
                human = (i - cmo) / 4 + 1;
        }
        lo = pos < x->pre ? x->pre : pos;
        hi = pos + n < x->pre + snap ? pos + n : x->pre + snap;    /* (the snapshot's ns bytes only; format 5: WINH after) */
        if (lo < hi && abi->smw_feed(&x->smw, win + lo - pos, hi - lo))
            FAIL;
        for (i = lo > x->pre + snap ? lo : x->pre + snap; i < pos + n && i < x->pre + snap + mkt_whn(x); i++)
            if (i - x->pre - snap < 4u * x->nh)
                x->winh[i - x->pre - snap] = win[i - pos];
            else
                x->codeh[i - x->pre - snap - 4u * x->nh] = win[i - pos];
        pos += n;
    }
    swe_fclose(h);
    h = -1;
    if (n < 0 || pos < MKT_SMW5_HEADER || pos != x->pre + snap + mkt_whn(x) || fnv != body || abi->smw_end(&x->smw, &used))
        FAIL;                           /* (a read error, a short / long file, the body's FNV, a truncated snapshot) */
    at += used;
    if (x->w.nc != x->nc || x->w.np > SM_NP_INIT_MAX || !x->w.nco || x->w.nco > MKT_NCO_MAX || !x->w.ndv
        || x->w.ndv > MKT_NDV_MAX || !x->w.nkeys)
        FAIL;
    MKT_TICK(3);
    if (season && (e = mkt_file_ok(x->ent[0], win, 0, 0)))  /* PIDMAP.W5 as SMW5 was built from (a load: mkt_from */
        FAIL;                           /* checks its header only, MC 14/11 D; mkt_records reads it whole at use) */
    e = MKT_E_ROOM;
    side = at;
    if (!MKT_TAKE(x->w.lst, 4 * SM_CAP_MAX) || !MKT_TAKE(x->mv.m, 16 * SM_MOVES_MAX) || !MKT_TAKE(x->w.ln, SM_LOAN_MEM)
        || (side = at, !MKT_TAKE(x->wn[0].order, 2 * x->nc)) || !MKT_TAKE(x->wn[0].cap, 4 * x->w.nkeys)
        || !MKT_TAKE(x->wn[0].need, 4 * SM_NEED_MAX) || !MKT_TAKE(x->w.game, SM_GAME_MEM)
        || !MKT_TAKE(x->se.smed, 4 * x->w.nkeys) || !MKT_TAKE(x->lg.row, 8 * x->nc) || !MKT_TAKE(x->lg.str, 2 * x->nc)
        || at + SM_ARENA_MAX > SM_MEM_BUDGET)
        FAIL;
    for (i = side; i < at; i++)         /* (the side arrays: no window / season end / leg open, their bytes saved) */
        m[i] = 0;
    for (i = 0; i < SM_MKT_HPID; i++)   /* (a fresh start: mkt_hpid fills them from careerTeam; a load: NAME.MKT's) */
        x->h.hpid[i] = SM_PID_NONE;
    x->h.world = 5;
    x->w.game_cap = SM_GAME_MAX;        /* (ABI 8: the game-origin store, empty; a load: NAME.MKT's entries) */
    x->w.ln_cap = SM_LOAN_MAX;          /* (ABI 10/11: the loans table, SM_LOAN_MEM, empty - sm_init keeps it; a load: NAME.MKT's
                                           records. Not zeroed: the engine reads only the nln it wrote) */
    x->w.loans = 0;                     /* (4.3 loans: OFF here - the market of before exactly, as the oracle the host tests
                                           compare with; the per-country loan rules item turns it on with its CPUM_LOANS=1
                                           twins (mercato-loans-design.md 13). A load: NAME.MKT's switch) */
    x->mv.max = SM_MOVES_MAX;
    e = MKT_E_INIT;
    MKT_TICK(4);
    if (abi->arena_init(&x->a, m + at, SM_MEM_BUDGET - at))
        FAIL;
#ifndef MKT_RED_ASIZE
    x->a.size &= ~15u;                  /* (MC 22/11: the arena's size a multiple of 16, so a free tail's start */
#endif                                  /*  (used + 15) & ~15 <= size always - the free checks never wrap) */
#if defined(MKT_RED_ASIZE) && defined(MKT_SITES)
#error "MKT_RED_ASIZE: the host test's red twin of the arena size invariant, never in an exe"
#endif
    MKT_TICK(5);
    ag = mkt_item.ageing & 1 ? SM_AGEING_SI : SM_AGEING_NO;   /* (the .CAR's MKT0 byte: the one home; ABI 7: never UNSET) */
    if (season) {                       /* (a fresh market: the human found in the club map) */
        x->w.human = (uint16_t)human;
        x->h.mk = mkt_item.ageing & 1;
        x->w.ageing = ag;
        if (abi->init(&x->w, seed, profile, season, &x->a))
            FAIL;
    } else if (!mkt_from || (e = mkt_from(x)) || x->w.human != human || x->w.seed != seed || x->w.profile != profile
               || x->w.ageing != ag || (x->h.mk & 1) != (mkt_item.ageing & 1)) {
        if (!e)                         /* (season 0: NAME.MKT read into it, mktload.c; the career's own club, seed */
            e = MKT_E_PAIR;             /*  and profile as the .CAR has them, or it is not this career's market) */
        FAIL;
    }
    MKT_TICK(6);
    x->used = at;
    mkt_ctx = x;
    return MKT_OK;
out:
    if (h >= 0)
        swe_fclose(h);
    return e;
}

/* the career start (a new market career: season 1, or the fallback's restart at the career's next season end: that
   season, MC 13/11 S2-S3; season 0: a loaded career's NAME.MKT through mkt_from, the world it read checked against
   key / seed / profile): 0 = the market on (mkt_ctx), else MKT_E_* (mkt_err; the block freed: nothing of a refused
   .MKT stays). key = the human's club as SMW5's club map has it (u8 file code | u16 ordinal << 16; MKT_NOKEY or a
   club not in the map: no human) */
int mkt_start(uint32_t key, uint32_t seed, uint8_t profile, uint32_t season)
{
    uint32_t bx = (SM_MEM_BUDGET + 16) >> 16, cx = (SM_MEM_BUDGET + 16) & 0xFFFF, si = 0, di = 0;   /* (+16: align) */
    mkt_stop();
#ifdef MKT_H4
    mkt_dfree[0] = mkt_largest();
#endif
    if (mkt_dpmi(0x0501, &bx, &cx, &si, &di))
        return mkt_err = MKT_E_ALLOC;
#ifdef MKT_H4
    mkt_dfree[1] = mkt_largest();
#endif
    mkt_handle = si << 16 | (di & 0xFFFF);
    mkt_err = mkt_start_in((uint8_t *)((bx << 16 | (cx & 0xFFFF)) + 15 & ~15u), key, seed, profile, season);
    if (mkt_err)
        mkt_stop();
    return mkt_err;
}

/* ---- h2 (MC 13/11): the job change's change-list appends off for a market club --------------------------------
   cseg_5A6A1 (the job change's write-back: the old club's 16 back into its record) calls AddCareerPoolPlayer for
   slots 15..0 (D0 = the team number, D1 = the slot, A0 = the slot - 0x4C): each call appends the player to
   careerForeignMarketPlayers, the game's per-(team, slot) override store that cseg_5353F / cseg_243BD reapply at
   every load of that team. With the market on, a market club's squad comes from SmWorld at its load (h3), so for
   the old club of the job change h1 recorded (mkt_job, D0 = mkt_job_team) the 16 appends are skipped; everything
   else (the market off, a non-market club, any other team number) runs the previous target unchanged. Only this
   call site: AddCareerPoolPlayer's other callers (cseg_56129, cseg_56615) are not hooked. */
#ifdef MKT_SITES
extern uint32_t MKT_D0;                 /* the game's pseudo register D0 (its low word: the team number) */
void MKT_ACPP(void);                    /* the site's previous target: AddCareerPoolPlayer (or a hook before this) */

int mkt_h2_skip(void)
{
    return mkt_ctx && mkt_job && (MKT_D0 & 0xFFFF) == mkt_job_team;
}

__asm__(".globl mkt_h2\nmkt_h2:\n\tpushal\n\tcall mkt_h2_skip\n\ttestl %eax, %eax\n\tpopal\n\tjnz 1f\n"
        "\tjmp MKT_ACPP\n1:\tret\n");
#endif

/* ---- part 4: the save half (MC 13/11 S1, Q1-Q4; Davide 14/11: the profile, REALISTICO by default) ---------------
   The 'MKT0' save item (engine.save_item, the .CAR's EN block): {seed, profile, on}. A new career (engine.after_new,
   trailer's new_career_defaults at its first season's start - an abandoned NEW CAREER never gets there: no market, no
   .MKT) in World 2026-27 (the world byte 5) sets seed = the BIOS ticks (mkt_seed_force: the harness's), profile = the
   NEW CAREER menu's choice (mkt_profile; under SWOS++ the row is not shown and the market runs with the default 0
   REALISTICO: a stated choice, MC 14/11 - no SWOS++ test here), on = 1, and starts the market (season 1, the human's club found by
   careerTeam's file / ordinal in SMW5's club map). Any other career stops it. A career load: mktload.c (the load half). SaveCareerFile's WriteFile (the trailer's SAVE_TAIL, chained after careerworld's big
   world tail): when it wrote the file (ZF = 1), the market is on and the name is a *.CAR, NAME.MKT is written next to it
   through the atomic save, its car_fnv = the FNV-1a of NAME.CAR read back (pairing). mkt_save_rc: the last one's
   result (0 written; < 0 a DOS / engine code: the .CAR stays saved, the load half finds no pair -> the fallback). */
typedef char mkt_assert_item[sizeof(MktItem) == 8 ? 1 : -1];
__attribute__((section(".data"))) MktItem mkt_item = { 0, 0, 0, 0 };
/* mkt_profile: the NEW CAREER row's value (mkthook.py MENU_ASM; a word: its string table reads one) = the engine's
   profile, 0 REALISTICO (realistic, the default; a zeroed item too), 1 TRANQUILLO (calm) */
#ifndef MKT_PROFILE0
#define MKT_PROFILE0 0
#endif
__attribute__((section(".data"))) uint16_t mkt_profile = MKT_PROFILE0;   /* (+ 2 DISATTIVATO, the row's default; M-c. 4.3
                                        A': no rows (mkthook.ROWS), every new career takes MKT_PROFILE0 = mkthook.PROFILE0) */
/* mkt_ageing: the NEW CAREER row INVECCHIAMENTO (Davide 15/11 option 1: chosen at the career start, fixed for the career,
   default NO): 0 NO, 1 SI. Its home is MKT0's ageing byte (bit 0); NAME.MKT's 'MK' copy (SmMktHost.mk) and
   SmWorld.ageing are derived from it at every start / load - a NAME.MKT that disagrees is not this career's */
__attribute__((section(".data"))) uint16_t mkt_ageing = 0;
__attribute__((section(".data"))) uint8_t mkt_rowseen = 0;    /* (the row shown in this NEW CAREER flow: its default set) */
__attribute__((section(".data"))) uint32_t mkt_seed_force = 0;  /* (harness: a fixed seed instead of the ticks) */
__attribute__((section(".data"))) int mkt_save_rc = 1;          /* (1: no market save yet) */
__attribute__((section(".data"))) char mkt_car[SWEF_NAMEMAX] = { 0 };   /* SaveCareerFile's name */

/* the save's writes through the read window as a buffer (Regia/Davide 14/11: 4,468 DOS writes per save, ~7 s on the
   MiSTer's z486): the engine's small puts (club heads, lists) gathered into MKT_WIN-byte writes, a put of a full window
   or more written as it is; the file's bytes the same. mkt_wbuf: the buffer's size (0: every put its own write - the
   host test's reference) */
__attribute__((section(".data"))) uint32_t mkt_wbuf = MKT_WIN;

static int mkt_flush(MktCtx *x)
{
    uint32_t n = x->bn;
    x->bn = 0;
    return n ? swe_fwrite(x->fh, x->win, n) : 0;    /* (< 0: SWEF_ESHORT / -DOS) */
}

static int mkt_put(void *ctx, const void *p, uint32_t n)
{
    MktCtx *x = ctx;
    uint32_t i;
    int r;
    if (x->bn + n > mkt_wbuf && (r = mkt_flush(x)) < 0)
        return r;
    if (n >= mkt_wbuf)
        return swe_fwrite(x->fh, p, n); /* (sm_mkt_save stops at the first < 0 and returns it) */
    for (i = 0; i < n; i++)
        x->win[x->bn + i] = ((const uint8_t *)p)[i];
    x->bn += n;
    return 0;
}

static int mkt_fill(int h, void *ctx)
{
    MktCtx *x = ctx;
    int r;
    x->fh = h;
    x->bn = 0;
    r = x->abi->mkt_save(&x->w, x->wn, &x->se, &x->lg, &x->mv, &x->h, mkt_put, x);
    return r < 0 ? r : mkt_flush(x);
}

/* after a .CAR was written as car (the market on): NAME.MKT next to it. 1 = not a *.CAR (nothing written), else
   mkt_save_rc's value */
int mkt_save_car(const char *car)
{
    MktCtx *x = mkt_ctx;
    char mk[SWEF_NAMEMAX];
    uint32_t i, dot = 0, f;
    if (!x)
        return 1;
    for (i = 0; i < SWEF_NAMEMAX - 1 && car[i]; i++) {
        mk[i] = car[i];
        if (car[i] == '.')
            dot = i;
        else if (car[i] == '\\' || car[i] == '/' || car[i] == ':')
            dot = 0;
    }
    mk[i] = 0;
    if (!dot || i != dot + 4 || (mk[dot + 1] | 0x20) != 'c' || (mk[dot + 2] | 0x20) != 'a' || (mk[dot + 3] | 0x20) != 'r')
        return 1;                       /* (a season save, another file: no market file) */
    mk[dot + 1] = 'M', mk[dot + 2] = 'K', mk[dot + 3] = 'T';
    if (mkt_pass(car, x->win, 0, 0, 0, 0xFFFFFFFFu, &f) < 0)
        return MKT_E_OPEN;
    x->h.car_fnv = f;
    return swe_save_atomic_cb(mk, mkt_fill, x);
}

#ifdef MKT_SITES
extern uint8_t MKT_WORLD;               /* careerworld's world byte (someLeaguesTable[1845]) */
extern uint8_t MKT_CT[];                /* careerTeam: +0 its team file, +1 its ordinal */
extern char *MKT_A0;                    /* the game's pseudo register A0 (SaveCareerFile: the file's name) */
void MKT_SAVE_PREV(void);               /* SAVE_TAIL's previous target: WriteFile, or careerworld's w_save_tail */

void mkt_car_name(void)                 /* (before WriteFile: it may change A0) */
{
    const char *s = MKT_A0;
    uint32_t i;
    for (i = 0; i < SWEF_NAMEMAX - 1 && s[i]; i++)
        mkt_car[i] = s[i];
    mkt_car[i] = 0;
}

void mkt_saved(void)
{
    int r;
    void (*w)(uint32_t) = mkt_ctx ? mkt_waitp : 0;    /* (the market on: the wait line around NAME.MKT's write) */
    if (MKT_WORLD != 5)
        return;
    if (w)
        w(0);
    if ((r = mkt_save_car(mkt_car)) != 1)
        mkt_save_rc = r;
    if (w)
        w(3);
}

__asm__(".globl mkt_save_tail\nmkt_save_tail:\n\tpushal\n\tcall mkt_car_name\n\tpopal\n\tcall MKT_SAVE_PREV\n"
        "\tpushfl\n\tpushal\n\tjnz 1f\n\tcall mkt_saved\n1:\tpopal\n\tpopfl\n\tret\n");
#endif
