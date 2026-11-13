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
   hooks call it only through *abi. */
#include "swefile.h"
#include "swce_market/swosmarket.h"

#define MKT_FMT     1u
#define MKT_MAGIC   0x544B4D53u                 /* 'SMKT' */
#define MKT_HEADER  32u

enum { MKT_OK = 0, MKT_E_OPEN = -1, MKT_E_SHORT = -2, MKT_E_HEAD = -3, MKT_E_ABI = -4, MKT_E_ROOM = -5,
       MKT_E_LONG = -6, MKT_E_FNV = -7, MKT_E_REL = -8, MKT_E_TABLE = -9 };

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
