/* dbsc.c - 4.3 DB editor SCREEN (band DBSC, dbedit-screen-43.md section 1 + 11; dbsc-screen-map.md step 1):
   the C half of EDIT CUSTOM TEAMS' choice menu (dbsc.py: the menu, the hooks). State is swe.c's (DBO_*); the file
   layer and the reader are dbovl.c's one copy (dbedx.ROOTS). */
#include <stdint.h>
#include "pidmap.h"

extern uint8_t DBO_BUF[];
extern uint16_t DBO_N;
extern uint8_t DBO_SRC;
extern int32_t DBO_RC;
void dbo_load_main(void);               /* dbovl.c: DBEDIT.EDT -> DBO_BUF (DBO_SRC 1), refused / missing -> DBO_N 0 */
int swe_save_atomic(const char *name, const void *buf, unsigned int len);
uint32_t dbo_world(void);               /* dbovl.c: the world of the file just read (0 1996-97, 1 World 2026-27, 0xFF none) */
uint32_t dbo_guard(const uint8_t *pl);  /* dbovl.c: FNV-1a over the original nationality + the 22-B name */
uint32_t dbo_fnv(const uint8_t *p, uint32_t n, uint32_t h);

#define E_HDR 24u                       /* (DBO_BUF holds the format 4 layout: dbovl.c dbo_norm) */
#define E_SZ 44u
#define E_CAP 2048u

uint8_t dbs_chg = 0;                    /* step 5: the overlay in memory differs from DBEDIT.EDT (the SAVE / ABORT prompt) */
uint8_t dbs_bad = 0;                    /* step 5: DBEDIT.EDT was there but refused when the editor opened (Q6: kept as .BAD) */
int32_t dbo_save_rb(const char *nm);    /* dbovl.c: DBO_BUF written (atomic) + read back -> 0 / 13 */
int swe_frename(const char *from, const char *to);
int swe_fopen_r(const char *name);
int swe_fread(int h, void *buf, unsigned int n);
int swe_fclose(int h);

/* format 3 (dbsc-format3.md): the pids of club (team file `file`, `ord`)'s 16 records in PIDMAP.W5 (read only, a window
   of locs at a time; no market state touched). out[slot] = pid, 0xFFFFFFFF where none; lv = the header's u32 lineage +
   u16 ver. -> 0, or -1: no / a wrong PIDMAP.W5 (every pid none, lv untouched). */
int32_t dbs_pids(uint32_t file, uint32_t ord, uint32_t *out, uint8_t *lv)
{
    uint8_t w[PIDM_HEADER > 96 ? PIDM_HEADER : 96];
    uint32_t k, npid, pid = 0, code = file - PIDM_FILE0;
    int h, n;
    for (k = 0; k < 16; k++)
        out[k] = 0xFFFFFFFFu;
    if (code >= PIDM_NCODE || (h = swe_fopen_r("data\\pidmap.w5")) < 0)
        return -1;
    n = swe_fread(h, w, PIDM_HEADER);
    if (n != PIDM_HEADER || (w[0] | w[1] << 8 | w[2] << 16 | (uint32_t)w[3] << 24) != PIDM_MAGIC
        || w[PIDM_O_FMT] != PIDM_FMT || w[PIDM_O_WORLD] != 5) {
        swe_fclose(h);
        return -1;
    }
    npid = w[PIDM_O_NPID] | w[PIDM_O_NPID + 1] << 8 | w[PIDM_O_NPID + 2] << 16 | (uint32_t)w[PIDM_O_NPID + 3] << 24;
    for (k = 0; k < 6; k++)
        lv[k] = w[PIDM_O_LINEAGE + k];
    while (pid < npid && (n = swe_fread(h, w, 96)) > 0) {
        for (k = 0; k + PIDM_LOC <= (uint32_t)n && pid < npid; k += PIDM_LOC, pid++) {
            uint32_t l = (w[k] | w[k + 1] << 8 | (uint32_t)w[k + 2] << 16);
            if (l == PIDM_LOC_NONE)
                continue;
            l &= ~PIDM_LOC_NOBORN;
            if (PIDM_LOC_FILE(l) == code && PIDM_LOC_ORD(l) == ord && PIDM_LOC_SLOT(l) < 16)
                out[PIDM_LOC_SLOT(l)] = pid;
        }
    }
    swe_fclose(h);
    return 0;
}

/* the menu's onInit: the main file in DBO_BUF (the competition prompt ran first, so no career copy is lost);
   -> its entries (RESET DATABASE shown only when > 0) */
uint32_t dbs_load(void)
{
    dbo_load_main();
    dbs_bad = DBO_RC > 0;               /* (a reader refusal; < 0 = a DOS code: no file, nothing to keep) */
    return DBO_N;
}

/* step 5 - SAVE at the DATABASE exit (section 4 + Q6), only when dbs_chg: a refused DBEDIT.EDT found when the editor
   opened is renamed DBEDIT.BAD first (its bytes kept for a report); then DBO_BUF written through the atomic layer and
   read back (dbo_save_rb). -> 0 (dbs_chg 0), or 13: the message, the overlay kept in memory. */
int32_t dbs_save(void)
{
    int32_t rc;
    if (dbs_bad) {
        swe_frename("DBEDIT.EDT", "DBEDIT.BAD");
        dbs_bad = 0;
    }
    rc = dbo_save_rb("DBEDIT.EDT");
    if (!rc)
        dbs_chg = 0;
    return rc;
}

/* RESET DATABASE, confirmed: DBEDIT.EDT = the empty overlay (24-B format 4 header, n 0, the FNV of nothing, no lineage),
   written and read back through the reader (section 11 Q6). -> 0 OK, else the read-back's code (the overlay in memory
   is empty anyway). */
int32_t dbs_reset(void)
{
    static const uint8_t empty[E_HDR] = {'D', 'B', 'O', 'V', 4, 0, 0, 0, E_HDR, 0, 0, 0, 0xC5, 0x9D, 0x1C, 0x81};
    uint32_t k;
    for (k = 0; k < E_HDR; k++)
        DBO_BUF[k] = empty[k];
    DBO_N = 0;
    if (swe_save_atomic("DBEDIT.EDT", DBO_BUF, E_HDR) < 0)
        return DBO_RC = 13;                 /* (dbovl.c DBO_E_RB) */
    dbo_load_main();
    if (!DBO_RC && DBO_N)
        DBO_RC = 13;
    return DBO_RC;
}

/* step 4 - OK in DB mode (section 4, 13, 15): the page (editTeamsTeam) against the pristine record (the team file read
   again with the overlay bypassed): the team's entries in DBO_BUF are rebuilt from the diff - per slot, bit 0 the name
   (+3..+24), bit 1 skills + price (+28..+32), bit 2 the position (+26 bits 5..7, outfield <-> outfield only), format 4
   (M2, the twin of dbedit.diff): bit 3 the look (+42 = face +26 bits 3-4 | look +25 bits 0-2 << 2), bit 4 the shirt
   number (+43 = +2); then the team entries, sorted after the players: 0xFD the coach (+36..+58), 0xFE the team (bit 0
   the name +5..+21, bit 1 PIN = +23 bit 7), guard = FNV-1a of the pristine name +5..+21, texts up to their first NUL
   (so an imported team's 0xFD / 0xFE and look / number bits survive an OK with no change); guard = the
   pristine player's (nationality + 22-B name); pid = PIDMAP.W5's for a World 2026-27 record (format 3, dbs_pids; the
   header's lineage / pver = that PIDMAP's), else 0xFFFFFFFF. A team with no change
   (RESET TEAM) keeps no entry. -> the team's entries, or -11 (DBO_E_CAP: over 2048, DBO_BUF unchanged), -8 (a world the
   overlay has no byte for). DBO_N / the header (n, length, FNV) follow; dbs_chg = 1 when the bytes changed. */
int32_t dbs_okdiff(const uint8_t *page, const uint8_t *raw)
{
    uint32_t w = dbo_world(), n = DBO_N, a, b, m = 0, k, j, nn, len, h;
    uint32_t key = w << 16 | (uint32_t)raw[0] << 8 | raw[1];
    uint8_t mask[18], lv[6];
    uint32_t pids[16], havepid = 0;
    if (w == 0xFF)
        return -8;
    for (a = 0, b = n; a < b;) {            /* [a, b) = the team's entries (sorted by world, file, ordinal, slot): lower bound */
        uint32_t mid = (a + b) >> 1;
        const uint8_t *e = DBO_BUF + E_HDR + mid * E_SZ;
        if (((uint32_t)e[0] << 16 | (uint32_t)e[1] << 8 | e[2]) < key)
            a = mid + 1;
        else
            b = mid;
    }
    for (b = a; b < n; b++) {
        const uint8_t *e = DBO_BUF + E_HDR + b * E_SZ;
        if (((uint32_t)e[0] << 16 | (uint32_t)e[1] << 8 | e[2]) != key)
            break;
    }
    for (k = 0; k < 18; k++) {
        uint32_t f = 0;
        if (k == 16) {                      /* format 4: the coach (+36..+58), the team (name +5..+21, PIN +23 bit 7) */
            for (j = 36; j < 59; j++)
                f |= page[j] != raw[j];
        } else if (k == 17) {
            for (j = 5; j < 22; j++)
                f |= page[j] != raw[j];
            f |= ((page[23] ^ raw[23]) & 0x80) >> 6;
        } else {
            const uint8_t *p = page + 76 + 38 * k, *r = raw + 76 + 38 * k;
            uint32_t pp = p[26] >> 5, rp = r[26] >> 5;
            for (j = 3; j < 25; j++)
                f |= p[j] != r[j];
            for (j = 28; j < 33; j++)
                f |= (p[j] != r[j]) << 1;
            if (pp != rp && pp && rp)
                f |= 4;
            if (((p[26] ^ r[26]) & 0x18) || ((p[25] ^ r[25]) & 7))
                f |= 8;                     /* the look: +26 bits 3-4 (face), +25 bits 0-2 (never Mercato's age bits) */
            if (p[2] != r[2])
                f |= 16;                    /* the shirt number */
        }
        mask[k] = (uint8_t)f;
        m += f != 0;
    }
    nn = n - (b - a) + m;
    if (nn > E_CAP)
        return -11;
    if (w == 1 && m)
        havepid = dbs_pids(raw[0], raw[1], pids, lv) == 0;
    if (!n)                                 /* (no / a refused file: no lineage from DBO_BUF's old bytes) */
        for (k = 16; k < E_HDR; k++)
            DBO_BUF[k] = 0;
    len = E_HDR + nn * E_SZ;
    if (b - a != m) {                        /* the tail moves to a + m (bytes, either direction) */
        uint8_t *src = DBO_BUF + E_HDR + b * E_SZ, *dst = DBO_BUF + E_HDR + (a + m) * E_SZ;
        uint32_t cnt = (n - b) * E_SZ;
        if (dst < src)
            for (j = 0; j < cnt; j++)
                dst[j] = src[j];
        else
            for (j = cnt; j--;)
                dst[j] = src[j];
    }
    for (k = 0, j = a; k < 18; k++) {
        uint8_t *e, *pg;
        uint32_t g, i;
        if (!mask[k])
            continue;
        e = DBO_BUF + E_HDR + j++ * E_SZ;
        for (i = 0; i < E_SZ; i++)
            e[i] = 0;
        e[0] = (uint8_t)w;
        e[1] = raw[0];
        e[2] = raw[1];
        e[12] = mask[k];
        if (k >= 16) {                      /* team entries: club id 0 (reserved), guard = the ORIGINAL team name */
            const uint8_t *t = k == 16 ? page + 36 : page + 5;
            uint32_t tn = k == 16 ? 22 : 16;
            e[3] = (uint8_t)(0xEDu + k);    /* (0xFD / 0xFE) */
            g = dbo_fnv(raw + 5, 17, 0x811C9DC5u);
            if (mask[k] & 1)                /* the text up to its first NUL (at most 22 / 16 characters), NULs after */
                for (i = 0; i < tn && t[i]; i++)
                    e[13 + i] = t[i];
            if (k == 17 && (mask[k] & 2))
                e[30] = page[23] >> 7;
        } else {
            pg = (uint8_t *)page + 76 + 38 * k;
            e[3] = (uint8_t)k;
            g = dbo_guard(raw + 76 + 38 * k);
            i = havepid ? pids[k] : 0xFFFFFFFFu;
            e[4] = (uint8_t)i;
            e[5] = (uint8_t)(i >> 8);
            e[6] = (uint8_t)(i >> 16);
            e[7] = (uint8_t)(i >> 24);
            if (mask[k] & 1)
                for (i = 0; i < 22; i++)
                    e[13 + i] = pg[3 + i];
            if (mask[k] & 2)
                for (i = 0; i < 5; i++)
                    e[36 + i] = pg[28 + i];
            if (mask[k] & 4)
                e[41] = pg[26] >> 5;
            if (mask[k] & 8)
                e[42] = (uint8_t)((pg[26] >> 3 & 3) | (pg[25] & 7) << 2);
            if (mask[k] & 16)
                e[43] = pg[2];
        }
        e[8] = (uint8_t)g;
        e[9] = (uint8_t)(g >> 8);
        e[10] = (uint8_t)(g >> 16);
        e[11] = (uint8_t)(g >> 24);
    }
    h = dbo_fnv(DBO_BUF + E_HDR, len - E_HDR, 0x811C9DC5u);   /* (n = DBO_N: a missing / refused file = no entries) */
    if (nn != n || (n && h != (DBO_BUF[12] | (uint32_t)DBO_BUF[13] << 8 | (uint32_t)DBO_BUF[14] << 16 |
                               (uint32_t)DBO_BUF[15] << 24)))
        dbs_chg = 1;
    DBO_BUF[0] = 'D';
    DBO_BUF[1] = 'B';
    DBO_BUF[2] = 'O';
    DBO_BUF[3] = 'V';
    DBO_BUF[4] = 4;                         /* (format 4; +16..+23 lineage / pver as loaded, or 0: dbo_norm / reset) */
    DBO_BUF[5] = 0;
    DBO_BUF[6] = (uint8_t)nn;
    DBO_BUF[7] = (uint8_t)(nn >> 8);
    DBO_BUF[8] = (uint8_t)len;
    DBO_BUF[9] = (uint8_t)(len >> 8);
    DBO_BUF[10] = (uint8_t)(len >> 16);
    DBO_BUF[11] = 0;
    DBO_BUF[12] = (uint8_t)h;
    DBO_BUF[13] = (uint8_t)(h >> 8);
    DBO_BUF[14] = (uint8_t)(h >> 16);
    DBO_BUF[15] = (uint8_t)(h >> 24);
    if (havepid)                            /* (the boot rewrite keeps every entry on the current PIDMAP: one lineage a file) */
        for (k = 0; k < 6; k++)
            DBO_BUF[16 + k] = lv[k];
    DBO_N = (uint16_t)nn;
    return (int32_t)m;
}

/* step 4b (MC 24/11, replaces section 15's rescale): FIRE on an outfield face -> the next role TD TS D AD AS C A
   (+26 bits 5..7 = 1..7), skills / price / stars untouched (no reprice); a keeper row: nothing (-> 0). The role
   floor: a move out of a group (DF 1-3 / MF 4-6 / FW 7, cpurefill's) that leaves the club's 16 records with < 2 in
   it is refused: the role goes to its group's first one instead (so the cycle stays useful), bit 8 set (the asm
   shows the message). -> the new role | 0x100 if refused. */
static uint32_t dbs_grp(uint32_t r)
{
    return r >= 7 ? 2 : r >= 4 ? 1 : 0;
}

uint32_t dbs_posnext(uint8_t *pl, uint32_t row)
{
    uint8_t *p = pl + 38 * row;
    uint32_t r = p[26] >> 5, n, g, k, cnt = 0, out = 0;
    if (!r || row >= 16)
        return 0;
    n = r % 7 + 1;
    g = dbs_grp(r);
    if (dbs_grp(n) != g) {
        for (k = 0; k < 16; k++)
            cnt += (pl[38 * k + 26] >> 5) && dbs_grp(pl[38 * k + 26] >> 5) == g;
        if (cnt <= 2) {
            n = g == 0 ? 1 : g == 1 ? 4 : 7;
            out = 0x100;
        }
    }
    p[26] = (uint8_t)((p[26] & 0x1F) | n << 5);
    return n | out;
}

/* ---- EXPORT / IMPORT (REPLACE + MERGE), dbsc-export.md: the game's file dialogs put the name in g_selectedFilename ---- */
extern char SELNAME[];                  /* the game's g_selectedFilename (devname.py's AddExtension wrote NAME.EDT) */
int dbo_entchk(const uint8_t *e, uint32_t fmt, uint32_t k, uint32_t *prev);
uint32_t dbo_norm(uint8_t *d, uint32_t len);

static uint32_t dbs_u32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static uint32_t dbs_key(const uint8_t *e)
{
    return (uint32_t)e[0] << 24 | (uint32_t)e[1] << 16 | (uint32_t)e[2] << 8 | e[3];
}

/* the chosen name's stem == DBEDIT (the editor's own file) or CUSTOMS (the game's custom teams, CUSTOMS.EDT): never a
   target nor a source */
static int dbs_stem(const char *own, uint32_t b)
{
    uint32_t k;
    for (k = 0; own[k]; k++)
        if ((SELNAME[b + k] & 0xDF) != (own[k] & 0xDF) && !(own[k] == '.' && SELNAME[b + k] == '.'))
            return 0;
    return 1;
}

static int dbs_own(void)
{
    uint32_t k, b = 0;
    for (k = 0; SELNAME[k]; k++)
        if (SELNAME[k] == '\\' || SELNAME[k] == ':' || SELNAME[k] == '/')
            b = k + 1;
    return dbs_stem("DBEDIT.", b) || dbs_stem("CUSTOMS.", b);
}

/* EXPORT: DBO_BUF (DBEDIT.EDT as read at the menu) to the chosen NAME.EDT, atomic + read back. -> 0, -1 (DBEDIT.EDT
   was refused: nothing valid to export), -2 (the editor's own name), -3 (the write / read-back failed) */
int32_t dbs_export(void)
{
    if (dbs_bad)
        return -1;
    if (dbs_own())
        return -2;
    return dbo_save_rb(SELNAME) ? -3 : 0;
}

/* (pass A) the file's header -> fmt, n (or -1); the body's first byte is next */
static int32_t dbs_hdr(int h, uint8_t *hd, uint32_t *fmt, uint32_t *n)
{
    uint32_t hdr;
    if (swe_fread(h, hd, 16) != 16 || hd[0] != 'D' || hd[1] != 'B' || hd[2] != 'O' || hd[3] != 'V')
        return -1;
    *fmt = hd[4] | (uint32_t)hd[5] << 8;
    if (*fmt < 1 || *fmt > 4)
        return -1;
    hdr = *fmt >= 3 ? E_HDR : 16;
    if (hdr > 16 && (swe_fread(h, hd + 16, hdr - 16) != (int)(hdr - 16) || hd[22] || hd[23]))
        return -1;
    *n = hd[6] | (uint32_t)hd[7] << 8;
    if (*n > E_CAP || dbs_u32(hd + 8) != hdr + *n * E_SZ)
        return -1;
    return 0;
}

/* the entry with e's key among DBO_BUF's first n -> 1 */
static int dbs_has(const uint8_t *e, uint32_t n)
{
    uint32_t a = 0, b = n, key = dbs_key(e);
    while (a < b) {
        uint32_t m = (a + b) >> 1, km = dbs_key(DBO_BUF + E_HDR + m * E_SZ);
        if (km == key)
            return 1;
        if (km < key)
            a = m + 1;
        else
            b = m;
    }
    return 0;
}

static void dbs_cpy(uint8_t *d, const uint8_t *s, uint32_t n)
{
    while (n--)
        *d++ = *s++;
}

/* IMPORT (merge 0: REPLACE) / MERGE (1: the file wins on the same key) of the chosen NAME.EDT into DBO_BUF, then
   DBEDIT.EDT written (dbs_save). Pass A reads the whole file (header, every entry's checks, FNV, the size) and, for a
   MERGE, counts the new keys - any refusal leaves DBO_BUF + DBEDIT.EDT as they are. -> 0, -1 not valid, -2 the editor's
   own file, -11 a MERGE over the cap, 13 DBEDIT.EDT's write failed (the overlay kept in memory). */
int32_t dbs_import(uint32_t merge)
{
    uint8_t hd[24], e[44];
    uint32_t fmt, n, k, prev = 0, h = 0x811C9DC5u, nn = 0, n1 = DBO_N, t, i, o;
    int f;
    if (dbs_own())
        return -2;
    if ((f = swe_fopen_r(SELNAME)) < 0)
        return -1;
    if (dbs_hdr(f, hd, &fmt, &n) < 0) {
        swe_fclose(f);
        return -1;
    }
    for (k = 0; k < n; k++) {
        if (swe_fread(f, e, E_SZ) != E_SZ || dbo_entchk(e, fmt, k, &prev)) {
            swe_fclose(f);
            return -1;
        }
        h = dbo_fnv(e, E_SZ, h);
        nn += !(merge && dbs_has(e, n1));
    }
    k = swe_fread(f, e, 1) != 0;            /* (one byte past the length: too long) */
    swe_fclose(f);
    if (k || h != dbs_u32(hd + 12))
        return -1;
    if (merge && n1 + nn > E_CAP)
        return -11;
    if ((f = swe_fopen_r(SELNAME)) < 0 || dbs_hdr(f, hd, &fmt, &n) < 0)
        goto lost;
    t = E_CAP - n1;                          /* MERGE: the current entries to the buffer's tail, merged forward */
    if (merge) {
        for (k = n1 * E_SZ; k--;)
            DBO_BUF[E_HDR + t * E_SZ + k] = DBO_BUF[E_HDR + k];
    } else {
        n1 = 0;
        for (k = 16; k < E_HDR; k++)         /* (REPLACE: the file's lineage / pver; formats 1 / 2: none) */
            DBO_BUF[k] = fmt >= 3 ? hd[k] : 0;
    }
    if (merge && !DBO_N)
        for (k = 16; k < E_HDR; k++)         /* (MERGE into nothing: the file's lineage; else the current one's) */
            DBO_BUF[k] = fmt >= 3 ? hd[k] : 0;
    for (k = 0, i = t, o = 0; k < n; k++) {
        if (swe_fread(f, e, E_SZ) != E_SZ)
            goto lost;
        for (; i < t + n1 && dbs_key(DBO_BUF + E_HDR + i * E_SZ) < dbs_key(e); i++, o++)
            dbs_cpy(DBO_BUF + E_HDR + o * E_SZ, DBO_BUF + E_HDR + i * E_SZ, E_SZ);
        if (i < t + n1 && dbs_key(DBO_BUF + E_HDR + i * E_SZ) == dbs_key(e))
            i++;
        dbs_cpy(DBO_BUF + E_HDR + o++ * E_SZ, e, E_SZ);
    }
    for (; i < t + n1; i++, o++)
        dbs_cpy(DBO_BUF + E_HDR + o * E_SZ, DBO_BUF + E_HDR + i * E_SZ, E_SZ);
    swe_fclose(f);
    k = E_HDR + o * E_SZ;
    h = dbo_fnv(DBO_BUF + E_HDR, k - E_HDR, 0x811C9DC5u);
    DBO_BUF[0] = 'D';
    DBO_BUF[1] = 'B';
    DBO_BUF[2] = 'O';
    DBO_BUF[3] = 'V';
    DBO_BUF[4] = 4;
    DBO_BUF[5] = 0;
    DBO_BUF[6] = (uint8_t)o;
    DBO_BUF[7] = (uint8_t)(o >> 8);
    for (i = 0; i < 4; i++) {
        DBO_BUF[8 + i] = (uint8_t)(k >> 8 * i);
        DBO_BUF[12 + i] = (uint8_t)(h >> 8 * i);
    }
    DBO_N = (uint16_t)o;
    dbs_chg = 1;
    return dbs_save();
lost:                                       /* (the file changed between the passes: DBO_BUF back from DBEDIT.EDT) */
    if (f >= 0)
        swe_fclose(f);
    dbs_load();
    return -1;
}
