/* mkthook.c - the CPU market's exe hooks (4.3, Mercato CPU), obj4 swreg.MKTHOOK_AT..MKTHOOK_END (0x13000..0x13800,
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
       MARKET.BIN (image + .bss) | MktCtx (SmWorld, arena, moves, the hooks' state) | the SMW5 file table + club map |
       pl[SM_CAP_MAX] | lst[SM_CAP_MAX] | cl[nc] | co / lv / dv | arena (SM_ARENA_MAX) | moves (SM_MOVES_MAX)
   DATA\SMW5.DAT (tools/cpumarket/mksmw5.py) is read through a 4 KB window at the arena's place: its header, the
   source-file table and the club map kept, the snapshot streamed into the records, the FNV-1a of the body checked;
   PIDMAP.W5's size + FNV against the table's first entry (a half-applied patcher update: off). Then swc_init +
   sm_init through the table. Any failure: an MKT_E_* code in mkt_err (the harness reads it), the block freed, the
   market off. */
#include "swefile.h"
#include "swce_market/swosmarket.h"

#define MKT_FMT     1u
#define MKT_MAGIC   0x544B4D53u                 /* 'SMKT' */
#define MKT_HEADER  32u

enum { MKT_OK = 0, MKT_E_OPEN = -1, MKT_E_SHORT = -2, MKT_E_HEAD = -3, MKT_E_ABI = -4, MKT_E_ROOM = -5,
       MKT_E_LONG = -6, MKT_E_FNV = -7, MKT_E_REL = -8, MKT_E_TABLE = -9,
       MKT_E_ALLOC = -16, MKT_E_SMW = -17, MKT_E_SRC = -18, MKT_E_INIT = -19 };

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
    static const uint16_t sz[12] = SM_ABI_SIZES;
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
    if (img < sizeof(SmAbi) || img > SM_BLOB_MAX || bss > SM_BLOB_MAX - img || nrel > img / 4)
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
    for (i = 0; i < 12; i++)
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
#define MKT_SMW5_HEADER 32u
#define MKT_FILE_ENTRY  20u
#define MKT_WIN         4096u

typedef struct {
    const SmAbi *abi;
    SmWorld w;
    SwcArena a;
    SmMoves mv;
    const uint8_t *files;               /* SMW5's source-file table: nf x (12-B name, u32 size, u32 FNV) */
    const uint32_t *clubs;              /* SMW5's club map: nc x (u8 file code, u8 0, u16 ordinal) */
    uint32_t nf, used;
} MktCtx;

/* the hooks' state in obj4 (.data, never in a save: 23bis) */
__attribute__((section(".data"))) MktCtx *mkt_ctx = 0;
__attribute__((section(".data"))) uint32_t mkt_handle = 0;
__attribute__((section(".data"))) int mkt_err = 0;
__attribute__((section(".data"))) int mkt_line = 0;      /* (the source line of the last refusal: the log line) */
#define FAIL do { mkt_line = __LINE__; goto out; } while (0)

static int mkt_dpmi(uint32_t ax, uint32_t *bx, uint32_t *cx, uint32_t *si, uint32_t *di)
{
    uint32_t cf;
    __asm__ volatile("int $0x31\n\tsbbl %%edx, %%edx"
                     : "+a"(ax), "+b"(*bx), "+c"(*cx), "+S"(*si), "+D"(*di), "=d"(cf) : : "cc", "memory");
    return cf ? -1 : 0;
}

void mkt_stop(void)
{
    uint32_t bx = 0, cx = 0, si = mkt_handle >> 16, di = mkt_handle & 0xFFFF;
    if (mkt_handle)
        mkt_dpmi(0x0502, &bx, &cx, &si, &di);
    mkt_handle = 0;
    mkt_ctx = 0;
}

typedef struct {                        /* a buffered reader over swe_fread, with the FNV-1a of what it read */
    int h;
    uint8_t *buf;
    uint32_t pos, len, fnv, bad;
} MktRd;

static void rd_fill(MktRd *r)
{
    int n = swe_fread(r->h, r->buf, MKT_WIN);
    r->pos = 0;
    r->len = n > 0 ? (uint32_t)n : 0;
    if (!r->len)
        r->bad = 1;
    r->fnv = mkt_fnv(r->buf, r->len, r->fnv);
}

static uint32_t rd_u(MktRd *r, int n)   /* n little-endian bytes (1, 2 or 4); past the end: 0 and bad */
{
    uint32_t v = 0;
    int k;
    for (k = 0; k < n; k++) {
        if (r->pos == r->len)
            rd_fill(r);
        if (r->bad)
            return 0;
        v |= (uint32_t)r->buf[r->pos++] << 8 * k;
    }
    return v;
}

static void rd_copy(MktRd *r, uint8_t *d, uint32_t n)
{
    while (n--)
        *d++ = (uint8_t)rd_u(r, 1);
}

static int mkt_file_ok(const uint8_t *e, uint8_t *buf)     /* a source file's size + FNV as SMW5 lists them */
{
    char name[18];
    uint32_t i, size = 0, fnv = 0x811C9DC5u;
    int h, n;
    name[0] = 'D', name[1] = 'A', name[2] = 'T', name[3] = 'A', name[4] = '\\';
    for (i = 0; i < 12 && e[i]; i++)
        name[5 + i] = (char)e[i];
    name[5 + i] = 0;
    if ((h = swe_fopen_r(name)) < 0)
        return MKT_E_SRC;
    while ((n = swe_fread(h, buf, MKT_WIN)) > 0)
        size += (uint32_t)n, fnv = mkt_fnv(buf, (uint32_t)n, fnv);
    swe_fclose(h);
    return size == *(const uint32_t *)(e + 12) && fnv == *(const uint32_t *)(e + 16) ? 0 : MKT_E_SRC;
}

#define MKT_TAKE(p, n) (p = (void *)(m + at), at += ((n) + 15) & ~15u, at <= SM_MEM_BUDGET)

static int mkt_start_in(uint8_t *m, uint32_t human, uint32_t seed, uint8_t profile)
{
    MktCtx *x;
    MktRd r;
    uint32_t at, i, j, np, nc, nco, ndv, nkeys, hd[8], body_fnv;
    int e = mkt_load("DATA\\MARKET.BIN", m, SM_MEM_BUDGET, &(const SmAbi *){0}, &at);
    if (e)
        return e;
    x = (MktCtx *)(m + at);
    at += (sizeof *x + 15) & ~15u;
    for (i = 0; i < sizeof *x; i++)     /* (DPMI memory is not zeroed) */
        ((uint8_t *)x)[i] = 0;
    x->abi = (const SmAbi *)m;
    r.buf = m + SM_MEM_BUDGET - MKT_WIN;   /* (the block's tail: the arena's place, read before it exists) */
    r.pos = r.len = r.bad = 0;
    r.fnv = 0x811C9DC5u;
    if ((r.h = swe_fopen_r("DATA\\SMW5.DAT")) < 0)
        return MKT_E_SMW;
    for (i = 0; i < 8; i++)
        hd[i] = rd_u(&r, 4);
    body_fnv = hd[2];
    r.fnv = mkt_fnv(r.buf + r.pos, r.len - r.pos, 0x811C9DC5u);    /* (the body's FNV from here on) */
    x->nf = hd[3], nc = hd[4];
    e = MKT_E_SMW;
    if (r.bad || hd[0] != 0x35574D53u || (hd[1] & 0xFFFF) != 1 || (hd[1] >> 16 & 0xFF) != 5 || !x->nf
        || x->nf > 1024 || nc > SM_NC_MAX)
        FAIL;
    e = MKT_E_ROOM;
    if (!MKT_TAKE(x->files, MKT_FILE_ENTRY * x->nf) || !MKT_TAKE(x->clubs, 4 * nc))
        FAIL;
    rd_copy(&r, (uint8_t *)x->files, MKT_FILE_ENTRY * x->nf);
    rd_copy(&r, (uint8_t *)x->clubs, 4 * nc);
    /* the snapshot (smw.py SMW1; sm_run.c's reader, field for field) */
    e = MKT_E_SMW;
    if (rd_u(&r, 4) != 0x31574D53u || rd_u(&r, 4) != 1)
        FAIL;
    np = rd_u(&r, 4);
    if (rd_u(&r, 4) != nc)
        FAIL;
    nco = rd_u(&r, 2), ndv = rd_u(&r, 2), nkeys = rd_u(&r, 2);
    rd_u(&r, 2);
    x->w.start_year = (uint16_t)rd_u(&r, 2);
    if (np > SM_NP_INIT_MAX || !nco || !ndv || !nkeys)
        FAIL;
    e = MKT_E_ROOM;
    x->w.cap = SM_CAP_MAX;
    if (!MKT_TAKE(x->w.pl, 16 * SM_CAP_MAX) || !MKT_TAKE(x->w.lst, 4 * SM_CAP_MAX)
        || !MKT_TAKE(x->w.cl, sizeof(SmClub) * nc) || !MKT_TAKE(x->w.co, sizeof(SmCountry) * nco)
        || !MKT_TAKE(x->w.dv, sizeof(SmDiv) * ndv) || !MKT_TAKE(x->w.lv, sizeof(SmLevel) * ndv))
        FAIL;
    for (i = 0; i < at - ((uint8_t *)x->w.pl - m); i++)
        ((uint8_t *)x->w.pl)[i] = 0;
    x->w.np = np, x->w.nc = (uint16_t)nc, x->w.nco = (uint16_t)nco, x->w.ndv = (uint16_t)ndv;
    x->w.nkeys = (uint16_t)nkeys;
    e = MKT_E_SMW;
    for (i = 0; i < nco; i++) {
        SmCountry *co = &x->w.co[i];
        co->d0 = (uint16_t)rd_u(&r, 2), co->nd = (uint16_t)rd_u(&r, 2), co->nl = (uint16_t)rd_u(&r, 2);
        co->l0 = x->w.nlv;
        if (co->nl > ndv - x->w.nlv)
            FAIL;
        for (j = 0; j < co->nl; j++) {
            SmLevel *lv = &x->w.lv[x->w.nlv++];
            lv->d0 = (uint16_t)rd_u(&r, 2), lv->nd = (uint16_t)rd_u(&r, 2), lv->key = (uint16_t)rd_u(&r, 2);
        }
    }
    for (i = 0; i < ndv; i++) {
        SmDiv *d = &x->w.dv[i];
        d->country = (uint16_t)rd_u(&r, 2), d->local = (uint16_t)rd_u(&r, 2);
        d->promoted = (uint8_t)rd_u(&r, 1), d->relegated = (uint8_t)rd_u(&r, 1), d->size = (uint16_t)rd_u(&r, 2);
    }
    for (i = 0; i < nc; i++) {
        SmClub *c = &x->w.cl[i];
        uint32_t n;
        c->home = (uint16_t)rd_u(&r, 2), c->lcountry = (uint16_t)rd_u(&r, 2), c->div = (int16_t)rd_u(&r, 2);
        c->level = (uint16_t)rd_u(&r, 2);
        if ((n = rd_u(&r, 2)) > SM_SQUAD_MAX)
            FAIL;
        c->n = (uint8_t)n;
        for (j = 0; j < n; j++)
            if ((c->players[j] = rd_u(&r, 4)) >= np)
                FAIL;
        if (c->lcountry != SM_NONE16 && c->div >= 0) {
            if (c->lcountry >= nco || (uint32_t)c->div >= x->w.co[c->lcountry].nd)
                FAIL;
            x->w.dv[x->w.co[c->lcountry].d0 + c->div].count++;
        }
    }
    for (i = 0; i < np; i++) {
        SmPlayer *p = &x->w.pl[i];
        p->role = (uint8_t)rd_u(&r, 1), p->nat = (uint16_t)rd_u(&r, 2), p->born = (uint16_t)rd_u(&r, 2);
        p->q = (uint16_t)rd_u(&r, 2), p->club = (int16_t)rd_u(&r, 2), p->pid = i;
        if (p->role >= SM_ROLES)
            FAIL;
    }
    for (i = 0; i < nc; i++)
        for (j = 0; j < x->w.cl[i].n; j++)
            x->w.cl[i].rc[x->w.pl[x->w.cl[i].players[j]].role]++;
    if (r.bad || r.pos != r.len || swe_fread(r.h, r.buf, 1) != 0 || r.fnv != body_fnv)
        FAIL;                       /* (the whole file read, nothing after it, the body's FNV) */
    swe_fclose(r.h);
    r.h = -1;
    if ((e = mkt_file_ok(x->files, r.buf)))     /* PIDMAP.W5 as SMW5 was built from */
        FAIL;
    e = MKT_E_ROOM;
    if (!MKT_TAKE(x->mv.m, 16 * SM_MOVES_MAX) || at + SM_ARENA_MAX > SM_MEM_BUDGET)
        FAIL;
    x->mv.max = SM_MOVES_MAX;
    e = MKT_E_INIT;
    if (x->abi->arena_init(&x->a, m + at, SM_MEM_BUDGET - at))
        FAIL;
    x->w.human = (uint16_t)human;
    if (x->abi->init(&x->w, seed, profile, &x->a))
        FAIL;
    x->used = at;
    mkt_ctx = x;
    return MKT_OK;
out:
    if (r.h >= 0)
        swe_fclose(r.h);
    return e;
}

/* the career start (a new market career, or the fallback's restart): 0 = the market on (mkt_ctx), else MKT_E_*
   (mkt_err; the block freed). human = the human's SmWorld club + 1 (0: none) */
int mkt_start(uint32_t human, uint32_t seed, uint8_t profile)
{
    uint32_t bx = (SM_MEM_BUDGET + 16) >> 16, cx = (SM_MEM_BUDGET + 16) & 0xFFFF, si = 0, di = 0;   /* (+16: align) */
    mkt_stop();
    if (mkt_dpmi(0x0501, &bx, &cx, &si, &di))
        return mkt_err = MKT_E_ALLOC;
    mkt_handle = si << 16 | (di & 0xFFFF);
    mkt_err = mkt_start_in((uint8_t *)((bx << 16 | (cx & 0xFFFF)) + 15 & ~15u), human, seed, profile);
    if (mkt_err)
        mkt_stop();
    return mkt_err;
}
