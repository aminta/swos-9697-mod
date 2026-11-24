/* kc50g1.c - KC50 G1, the exe side's core (Shaved; kitcolours50-k0.md §11 / §12, MC 23/11): the neutral save and its
   load restore per 684-B team record, and the KCOL.DAT reader. The Python twin is tools/kcg1.py (+ tools/kcol.py):
   same steps, same order - test_kc50g1 C == Py.

   Colour bytes of a record: +27 +28 +29 +30 (primary shirt, stripes, shorts, socks), +32 +33 +34 +35 (secondary);
   the type bytes +26 / +31 are never touched. fam[64] = each code's family (the fixed code 0..10 a G1 save writes):
   0..10 themselves, 11.. from KCOL.DAT (kcol_family), a code with no entry -> 0.

   Band-agnostic: no globals, no libc; the exe's caller (the KC50 band's hooks) owns the buffers. */
#include <stdint.h>

#define KC_SIZE 6u
#define KCOL_HDR 16u
#define KCOL_FIRST 12u
#define KCOL_CAP 50u

static const uint8_t kc_col[8] = { 27, 28, 29, 30, 32, 33, 34, 35 };

enum { KCOL_OK, KCOL_E_SHORT, KCOL_E_MAGIC, KCOL_E_FORMAT, KCOL_E_FIRST, KCOL_E_CAP, KCOL_E_LEN, KCOL_E_HASH,
       KCOL_E_FAMILY, KCOL_E_RGB, KCOL_E_ORDER };    /* = kcol.py's OK .. E_ORDER */

static uint32_t kc_u16(const uint8_t *p) { return p[0] | (uint32_t)p[1] << 8; }

static uint32_t kc_fnv(const uint8_t *p, uint32_t n)
{
    uint32_t h = 0x811C9DC5u;
    while (n--)
        h = (h ^ *p++) * 0x01000193u;
    return h;
}

/* the career club's 8 colour codes, 6 bits each, LSB first -> out[6] ('KC') */
void kc_pack(const uint8_t *rec, uint8_t *out)
{
    uint32_t k, bit = 0;
    for (k = 0; k < KC_SIZE; k++)
        out[k] = 0;
    for (k = 0; k < 8; k++, bit += 6) {
        uint32_t c = rec[kc_col[k]] & 63, w = c << (bit & 7);
        out[bit >> 3] |= (uint8_t)w;
        if ((bit & 7) > 2)
            out[(bit >> 3) + 1] |= (uint8_t)(w >> 8);
    }
}

/* 'KC' -> codes[8]; -> the largest code */
uint32_t kc_unpack(const uint8_t *in, uint8_t *codes)
{
    uint32_t k, bit = 0, top = 0;
    for (k = 0; k < 8; k++, bit += 6) {
        uint32_t w = in[bit >> 3] | (bit >> 3 < KC_SIZE - 1 ? (uint32_t)in[(bit >> 3) + 1] << 8 : 0);
        codes[k] = (uint8_t)(w >> (bit & 7) & 63);
        if (codes[k] > top)
            top = codes[k];
    }
    return top;
}

/* save: every colour byte c -> fam[c] (in a write buffer, or live before WriteFile then kc_restore_*). -> changed */
uint32_t kc_neutral_rec(uint8_t *rec, const uint8_t *fam)
{
    uint32_t k, n = 0;
    for (k = 0; k < 8; k++) {
        uint8_t c = rec[kc_col[k]], f = fam[c & 63];
        if (f != c) {
            rec[kc_col[k]] = f;
            n++;
        }
    }
    return n;
}

/* load step 1: src = the source record's 10 kit bytes +26..+35 (its data file); a byte == fam[data byte] and != the
   data byte -> the data byte (a hand-set colour stays) */
void kc_restore_data_rec(uint8_t *rec, const uint8_t *src, const uint8_t *fam)
{
    uint32_t k;
    for (k = 0; k < 8; k++) {
        uint8_t d = src[kc_col[k] - 26];
        if (rec[kc_col[k]] == fam[d & 63] && rec[kc_col[k]] != d)
            rec[kc_col[k]] = d;
    }
}

/* load step 2: the career club's records take the 8 'KC' codes */
void kc_restore_club(uint8_t *rec, const uint8_t *codes)
{
    uint32_t k;
    for (k = 0; k < 8; k++)
        rec[kc_col[k]] = codes[k];
}

/* KCOL.DAT -> KCOL_OK or the first refusal (kcol.read's order); OK: fam[12 ..] = the file's families, *ncat = the
   codes known (12 + n). fam[0..10] = themselves, fam[11] = pink's family (the caller's), the rest 0 - set here. */
int kcol_family(const uint8_t *d, uint32_t len, uint8_t *fam, uint8_t pinkfam, uint32_t *ncat)
{
    uint32_t n, nord, k;
    uint8_t seen[KCOL_CAP];
    for (k = 0; k < 64; k++)
        fam[k] = k <= 10 ? (uint8_t)k : 0;
    fam[11] = pinkfam;
    *ncat = KCOL_FIRST;
    if (len < KCOL_HDR)
        return KCOL_E_SHORT;
    if (d[0] != 'K' || d[1] != 'C' || d[2] != 'O' || d[3] != 'L')
        return KCOL_E_MAGIC;
    if (kc_u16(d + 4) != 1)
        return KCOL_E_FORMAT;
    n = kc_u16(d + 6);
    nord = d[9];
    if (d[8] != KCOL_FIRST || d[10] || d[11])
        return KCOL_E_FIRST;
    if (KCOL_FIRST + n > KCOL_CAP || nord != KCOL_FIRST + n)
        return KCOL_E_CAP;
    if (len != KCOL_HDR + 4 * n + nord)
        return KCOL_E_LEN;
    if (kc_fnv(d + KCOL_HDR, len - KCOL_HDR) != (kc_u16(d + 12) | kc_u16(d + 14) << 16))
        return KCOL_E_HASH;
    for (k = 0; k < n; k++) {
        const uint8_t *e = d + KCOL_HDR + 4 * k;
        if (e[0] > 10)
            return KCOL_E_FAMILY;
        if (e[1] > 63 || e[2] > 63 || e[3] > 63)
            return KCOL_E_RGB;
    }
    for (k = 0; k < KCOL_CAP; k++)
        seen[k] = 0;
    for (k = 0; k < nord; k++) {
        uint8_t c = d[KCOL_HDR + 4 * n + k];
        if (c >= nord || seen[c])
            return KCOL_E_ORDER;
        seen[c] = 1;
    }
    for (k = 0; k < n; k++)
        fam[KCOL_FIRST + k] = d[KCOL_HDR + 4 * k];
    *ncat = KCOL_FIRST + n;
    return KCOL_OK;
}
