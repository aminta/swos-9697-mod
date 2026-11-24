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

#define E_HDR 24u                       /* (DBO_BUF holds the format 3 layout: dbovl.c dbo_norm) */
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

/* RESET DATABASE, confirmed: DBEDIT.EDT = the empty overlay (24-B format 3 header, n 0, the FNV of nothing, no lineage),
   written and read back through the reader (section 11 Q6). -> 0 OK, else the read-back's code (the overlay in memory
   is empty anyway). */
int32_t dbs_reset(void)
{
    static const uint8_t empty[E_HDR] = {'D', 'B', 'O', 'V', 3, 0, 0, 0, E_HDR, 0, 0, 0, 0xC5, 0x9D, 0x1C, 0x81};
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
   (+3..+24), bit 1 skills + price (+28..+32), bit 2 the position (+26 bits 5..7, outfield <-> outfield only); guard = the
   pristine player's (nationality + 22-B name); pid = PIDMAP.W5's for a World 2026-27 record (format 3, dbs_pids; the
   header's lineage / pver = that PIDMAP's), else 0xFFFFFFFF. A team with no change
   (RESET TEAM) keeps no entry. -> the team's entries, or -11 (DBO_E_CAP: over 2048, DBO_BUF unchanged), -8 (a world the
   overlay has no byte for). DBO_N / the header (n, length, FNV) follow; dbs_chg = 1 when the bytes changed. */
int32_t dbs_okdiff(const uint8_t *page, const uint8_t *raw)
{
    uint32_t w = dbo_world(), n = DBO_N, a, b, m = 0, k, j, nn, len, h;
    uint32_t key = w << 16 | (uint32_t)raw[0] << 8 | raw[1];
    uint8_t mask[16], lv[6];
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
    for (k = 0; k < 16; k++) {
        const uint8_t *p = page + 76 + 38 * k, *r = raw + 76 + 38 * k;
        uint32_t f = 0, pp = p[26] >> 5, rp = r[26] >> 5;
        for (j = 3; j < 25; j++)
            f |= p[j] != r[j];
        for (j = 28; j < 33; j++)
            f |= (p[j] != r[j]) << 1;
        if (pp != rp && pp && rp)
            f |= 4;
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
    for (k = 0, j = a; k < 16; k++) {
        uint8_t *e, *pg;
        uint32_t g, i;
        if (!mask[k])
            continue;
        e = DBO_BUF + E_HDR + j++ * E_SZ;
        pg = (uint8_t *)page + 76 + 38 * k;
        g = dbo_guard(raw + 76 + 38 * k);
        for (i = 0; i < E_SZ; i++)
            e[i] = 0;
        e[0] = (uint8_t)w;
        e[1] = raw[0];
        e[2] = raw[1];
        e[3] = (uint8_t)k;
        i = havepid ? pids[k] : 0xFFFFFFFFu;
        e[4] = (uint8_t)i;
        e[5] = (uint8_t)(i >> 8);
        e[6] = (uint8_t)(i >> 16);
        e[7] = (uint8_t)(i >> 24);
        e[8] = (uint8_t)g;
        e[9] = (uint8_t)(g >> 8);
        e[10] = (uint8_t)(g >> 16);
        e[11] = (uint8_t)(g >> 24);
        e[12] = mask[k];
        if (mask[k] & 1)
            for (i = 0; i < 22; i++)
                e[13 + i] = pg[3 + i];
        if (mask[k] & 2)
            for (i = 0; i < 5; i++)
                e[36 + i] = pg[28 + i];
        if (mask[k] & 4)
            e[41] = pg[26] >> 5;
    }
    h = dbo_fnv(DBO_BUF + E_HDR, len - E_HDR, 0x811C9DC5u);   /* (n = DBO_N: a missing / refused file = no entries) */
    if (nn != n || (n && h != (DBO_BUF[12] | (uint32_t)DBO_BUF[13] << 8 | (uint32_t)DBO_BUF[14] << 16 |
                               (uint32_t)DBO_BUF[15] << 24)))
        dbs_chg = 1;
    DBO_BUF[0] = 'D';
    DBO_BUF[1] = 'B';
    DBO_BUF[2] = 'O';
    DBO_BUF[3] = 'V';
    DBO_BUF[4] = 3;                         /* (format 3; +16..+23 lineage / pver as loaded, or 0: dbo_norm / reset) */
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
