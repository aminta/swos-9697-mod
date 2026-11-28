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

/* KCOL.DAT -> KCOL_OK or the first refusal (kcol.read_exe, MC 28/11 trim: <= 150 B); fam = the caller's identity
   table (0..10 themselves, pink's family at 11, 0 after), untouched by a refusal. OK: fam[12 ..] = the file's
   families (a family past 10 -> 0), *ncat = 12 + n. The header bytes 8..11, the RGB and the order are not checked
   here: the hash covers the body, and kcol.write (the only writer, mkpatcher's entry) writes them valid; kcol.read
   keeps every check (build side, test_kcol). */
int kcol_family(const uint8_t *d, uint32_t len, uint8_t *fam, uint32_t *ncat)
{
    uint32_t k, n, h = 0x811C9DC5u;
    if (len < KCOL_HDR)
        return KCOL_E_SHORT;
    if (*(const uint32_t *)d != 0x4C4F434Bu)
        return KCOL_E_MAGIC;
    if (*(const uint16_t *)(d + 4) != 1)
        return KCOL_E_FORMAT;
    n = *(const uint16_t *)(d + 6);
    if (n > KCOL_CAP - KCOL_FIRST || len != KCOL_HDR + 5 * n + KCOL_FIRST)
        return KCOL_E_LEN;
    for (k = KCOL_HDR; k < len; k++)
        h = (h ^ d[k]) * 0x01000193u;
    if (h != *(const uint32_t *)(d + 12))
        return KCOL_E_HASH;
    for (k = 0; k < n; k++) {
        uint8_t f = d[KCOL_HDR + 4 * k];
        fam[KCOL_FIRST + k] = f > 10 ? 0 : f;
    }
    *ncat = KCOL_FIRST + n;
    return KCOL_OK;
}
