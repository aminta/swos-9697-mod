/* dbovl.c - 4.3 in-game DATABASE editor, exe side: the overlay file DBEDIT.EDT reader and its apply to a team file
   (Shaved; format = internal/handoff/dbedit-screen-43.md section 5 + MC 23/11 rulings sections 11 / 13; the Python twin is
   tools/dbedit.py, Difficolta: same checks, same order, same codes - test_dbovl C == Py).

   File (little-endian): header 24 B = 'DBOV', u16 format 3, u16 n, u32 file length, u32 FNV-1a of the entries, u32 lineage,
   u16 pver (PIDMAP.W5's header the pids came from; 0 0 = none), u16 0 (format 3, dbsc-format3.md); formats 1 / 2 have
   the 16-B header (no lineage) and are read too: dbo_norm turns them into the format 3 layout in memory;
   entry 44 B = world, file, ordinal, slot, u32 pid, u32 guard, mask, name 22 B, pad 0, skills 4 B, price, position, pad 2 x 0.
   Format 2 (section 15, the position): mask bit 2 = +41 holds the outfield position 1..7 (else +41 = 0).
   Entries sorted by (world, file, ordinal, slot), unique; cap 2048 (MC 24/11, was 384).
   Format 4 (4.3 DB-page redesign, MC 24/11; written as 4, formats 1 / 3 read): player mask 1..31, bit 3 the look (+42 =
   face +26 bits 3-4 | look +25 bits 0-2 << 2), bit 4 the shirt number (+43 = 0..99 -> player +2); team entries after the
   team's players: slot 0xFD the coach (mask 1, +13..+35 -> team +36..+58), slot 0xFE the team (bit 0 the name +13..+29 ->
   team +5..+21, bit 1 the PIN flag +30 -> team +23 bit 7); +4..+6 club id (reserved, ignored), +7 0, guard = FNV-1a over the
   ORIGINAL team +5..+21; texts font characters + '_' then NULs (dbedit.py's docstring has the byte table).
   Team file (TEAM.nnn / TMW5.nnn as read into teamFileBuffer): u16 count BIG-endian, then 684-B records; record +0 file,
   +1 ordinal; players at +76, 16 x 38 B; player +0 nationality, +3..+24 name, +25 look / age, +28..+31 skills, +32 price.

   Band-agnostic: no globals but the result word, no libc; the exe's caller owns the buffers (MC places it: DBED). */
#include <stdint.h>

#define DBO_HDR 24u                     /* (format 3; formats 1 / 2: 16, normalized at the load) */
#define DBO_HDR12 16u
#define DBO_ENT 44u
#define DBO_CAP 2048u
#define DBO_FORMAT 4u
#define DBO_COACH 0xFDu
#define DBO_TEAMS 0xFEu
#define DBO_TEAM 684u
#define DBO_PL0 76u
#define DBO_PL 38u
#define DBO_NPL 16u

enum { DBO_OK, DBO_E_SHORT, DBO_E_MAGIC, DBO_E_FORMAT, DBO_E_FLEN, DBO_E_COUNT, DBO_E_HASH, DBO_E_ORDER, DBO_E_WORLD,
       DBO_E_SLOT, DBO_E_MASK, DBO_E_CAP };       /* = dbedit.py's OK .. E_CAP (dbedit-screen-43.md 13.1) */

static uint32_t u16le(const uint8_t *p) { return p[0] | (uint32_t)p[1] << 8; }
static uint32_t u32le(const uint8_t *p) { return u16le(p) | u16le(p + 2) << 16; }

uint32_t dbo_fnv(const uint8_t *p, uint32_t n, uint32_t h)
{
    while (n--)
        h = (h ^ *p++) * 0x01000193u;
    return h;
}

/* FNV-1a over the player's ORIGINAL nationality (+0) and name (+3..+24) */
uint32_t dbo_guard(const uint8_t *pl)
{
    return dbo_fnv(pl + 3, 22, dbo_fnv(pl, 1, 0x811C9DC5u));
}

/* a team text (n bytes): font characters (complist.FONT) + '_', then NULs only, the last byte NUL; need: >= 1 character */
static int dbo_txt(const uint8_t *t, uint32_t n, uint32_t need)
{
    uint32_t k = 0;
    const char *ok = " '()-./:,?+_";
    for (; k < n && t[k]; k++) {
        const char *q = ok;
        uint8_t c = t[k];
        if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))
            continue;
        while (*q && (uint8_t)*q != c)
            q++;
        if (!*q)
            return 0;
    }
    if (k < need || k == n)
        return 0;
    for (; k < n; k++)
        if (t[k])
            return 0;
    return 1;
}

/* format 4's team entry (slot 0xFD / 0xFE): 1 ok */
static int dbo_teament(const uint8_t *e)
{
    uint32_t k, m = e[12];
    if (e[7])
        return 0;
    if (e[3] == DBO_COACH) {
        for (k = 36; k < DBO_ENT; k++)
            if (e[k])
                return 0;
        return m == 1 && dbo_txt(e + 13, 23, 0);
    }
    if (!m || m > 3 || e[30] > 1 || (e[30] && !(m & 2)))
        return 0;
    for (k = 31; k < DBO_ENT; k++)
        if (e[k])
            return 0;
    if (m & 1)
        return dbo_txt(e + 13, 17, 1);
    for (k = 13; k < 30; k++)
        if (e[k])
            return 0;
    return 1;
}

/* one entry's checks (dbedit.read's per-entry order): k = its index, *prev = the previous key (set here). -> 0 or the code.
   (4.3 DBSC import streams a file through it: dbsc.c dbs_import) */
int dbo_entchk(const uint8_t *e, uint32_t fmt, uint32_t k, uint32_t *prev)
{
    uint32_t key = (uint32_t)e[0] << 24 | (uint32_t)e[1] << 16 | (uint32_t)e[2] << 8 | e[3];
    if (k && key <= *prev)
        return DBO_E_ORDER;
    if (e[0] > 1)
        return DBO_E_WORLD;
    if (e[3] >= DBO_NPL && !(fmt == DBO_FORMAT && (e[3] == DBO_COACH || e[3] == DBO_TEAMS)))
        return DBO_E_SLOT;
    if (e[3] >= DBO_NPL) {
        if (!dbo_teament(e))
            return DBO_E_MASK;
        *prev = key;
        return DBO_OK;
    }
#ifndef DBO_NOPAD
    if (!e[12] || e[12] > (fmt == 1 ? 3u : fmt < DBO_FORMAT ? 7u : 31u) || e[35] ||
        (e[12] & 4 ? !e[41] || e[41] > 7 : e[41] != 0) || (e[12] & 8 ? e[42] > 31 : e[42] != 0) ||
        (e[12] & 16 ? e[43] > 99 : e[43] != 0))
#else
    if (!e[12] || e[12] > 7)          /* (test_dbovl's red twin only) */
#endif
        return DBO_E_MASK;
    *prev = key;
    return DBO_OK;
}

/* -> DBO_OK or the first refusal, in dbedit.read's order; never a partial overlay */
int dbo_read(const uint8_t *d, uint32_t len)
{
    uint32_t n, k, prev = 0, fmt, hdr;
    if (len < DBO_HDR12)
        return DBO_E_SHORT;
    if (d[0] != 'D' || d[1] != 'B' || d[2] != 'O' || d[3] != 'V')
        return DBO_E_MAGIC;
    fmt = u16le(d + 4);                 /* (formats 1 / 2 read too, MC 24/11: 1 = format 2 entries without a position) */
    if (fmt < 1 || fmt > DBO_FORMAT)
        return DBO_E_FORMAT;
    hdr = fmt >= 3 ? DBO_HDR : DBO_HDR12;
    if (len < hdr)
        return DBO_E_SHORT;
    if (fmt >= 3 && (d[22] || d[23]))
        return DBO_E_FORMAT;
    if (u32le(d + 8) != len)
        return DBO_E_FLEN;
    n = u16le(d + 6);
    if (n > DBO_CAP)
        return DBO_E_CAP;
    if (hdr + n * DBO_ENT != len)
        return DBO_E_COUNT;
    if (dbo_fnv(d + hdr, len - hdr, 0x811C9DC5u) != u32le(d + 12))
        return DBO_E_HASH;
    for (k = 0; k < n; k++) {
        int rc = dbo_entchk(d + hdr + k * DBO_ENT, fmt, k, &prev);
        if (rc)
            return rc;
    }
    return DBO_OK;
}

/* a file dbo_read accepted (len bytes at d, room for len + 8) -> the format 4 layout in place: format 3 = the same bytes
   (its entries are format 4 entries), a format 1 / 2 body moves +8, lineage 0, pver 0 (no pid source); the FNV is the
   body's, so it stays. -> the new length. */
uint32_t dbo_norm(uint8_t *d, uint32_t len)
{
    uint32_t k;
    if (u16le(d + 4) >= 3) {
        d[4] = DBO_FORMAT;
        return len;
    }
    for (k = len; k-- > DBO_HDR12;)
        d[k + 8] = d[k];
    for (k = DBO_HDR12; k < DBO_HDR; k++)
        d[k] = 0;
    len += 8;
    d[4] = DBO_FORMAT;
    d[5] = 0;
    d[8] = (uint8_t)len;
    d[9] = (uint8_t)(len >> 8);
    d[10] = (uint8_t)(len >> 16);
    d[11] = (uint8_t)(len >> 24);
    return len;
}

/* section 13: the 22 B to +3..+24; +25 = 0 only for a 22-letter name (no NUL in the 22 B) */
static void dbo_name(uint8_t *pl, const uint8_t *name)
{
    uint32_t k, full = 1;
    for (k = 0; k < 22; k++) {
        pl[3 + k] = name[k];
        full &= name[k] != 0;
    }
    if (full)
        pl[25] = 0;
}

/* one 684-B record: every entry of (world, file +0, ordinal +1); guard == the slot's current player -> name (mask bit 0),
   skills + price (bit 1), the position (bit 2: never onto a keeper - P <-> outfield refused, counted as a miss); else
   skipped and counted. Entries are sorted (cap 2048): a binary search finds the record's first entry, the scan stops
   past its key (-DDBO_LINEAR: the linear scan from 0, test_dbovl's twin). ovl: the format 3 layout (dbo_norm). */
#define DBO_KEY(e) ((uint32_t)(e)[0] << 16 | (uint32_t)(e)[1] << 8 | (e)[2])
uint32_t dbo_apply_rec(uint8_t *rec, uint32_t world, const uint8_t *ovl)
{
    uint32_t n = u16le(ovl + 6), k = 0, miss = 0, want = world << 16 | (uint32_t)rec[0] << 8 | rec[1];
#ifndef DBO_LINEAR
    uint32_t hi = n;
    while (k < hi) {                    /* lower bound: the first entry whose (world, file, ordinal) >= want */
        uint32_t mid = (k + hi) >> 1;
        if (DBO_KEY(ovl + DBO_HDR + mid * DBO_ENT) < want)
            k = mid + 1;
        else
            hi = mid;
    }
#endif
    for (; k < n; k++) {
        const uint8_t *e = ovl + DBO_HDR + k * DBO_ENT;
        uint32_t key = DBO_KEY(e);
        uint8_t *pl;
        if (key < want)
            continue;
        if (key > want)
            break;
        if (e[3] >= DBO_NPL) {          /* (format 4: the coach / the team, after the players) */
            uint32_t i;
            if (dbo_fnv(rec + 5, 17, 0x811C9DC5u) != u32le(e + 8)) {
                miss++;
                continue;
            }
            if (e[3] == DBO_COACH)
                for (i = 0; i < 23; i++)
                    rec[36 + i] = e[13 + i];
            else {
                if (e[12] & 1)
                    for (i = 0; i < 17; i++)
                        rec[5 + i] = e[13 + i];
                if (e[12] & 2)
                    rec[23] = (uint8_t)((rec[23] & 0x7F) | e[30] << 7);
            }
            continue;
        }
        pl = rec + DBO_PL0 + e[3] * DBO_PL;
        if (dbo_guard(pl) != u32le(e + 8)) {
            miss++;
            continue;
        }
        if (e[12] & 1)
            dbo_name(pl, e + 13);
        if (e[12] & 2) {
            pl[28] = e[36];
            pl[29] = e[37];
            pl[30] = e[38];
            pl[31] = e[39];
            pl[32] = e[40];
        }
        if (e[12] & 4) {
            if (pl[26] >> 5)
                pl[26] = (uint8_t)((pl[26] & 0x1F) | e[41] << 5);
            else
                miss++;
        }
        if (e[12] & 8) {                /* (after the name: a 22-letter name zeroes +25 first) */
            pl[25] = (uint8_t)((pl[25] & 0xF8) | e[42] >> 2);
            pl[26] = (uint8_t)((pl[26] & 0xE7) | (e[42] & 3) << 3);
        }
        if (e[12] & 16)
            pl[2] = e[43];
    }
    return miss;
}

/* the overlay (already DBO_OK) on one team file's bytes of `world` (0 = 1996-97, 1 = World 2026-27): every record.
   -> the misses. */
uint32_t dbo_apply(uint8_t *team, uint32_t len, uint32_t world, const uint8_t *ovl)
{
    uint32_t cnt, r, miss = 0;
    if (len < 2)
        return 0;
    cnt = (uint32_t)team[0] << 8 | team[1];
    for (r = 0; r < cnt && 2 + (r + 1) * DBO_TEAM <= len; r++)
        miss += dbo_apply_rec(team + 2 + r * DBO_TEAM, world, ovl);
    return miss;
}

#ifdef DBO_EXE
/* ---- db_ovl: the exe link (dbedx.py; dbedit-screen-43.md section 14, dbedit-h3-link.md sections 2-7) ----
   LoadTeamFile's TEAM.nnn read -> [ri_load] -> [s7_load] -> SETGLOBALS -> db_ovl (LAST): the overlay in DBO_BUF on the
   records just read into teamFileBuffer, keyed on each record's own (file +0, ordinal +1). State in swe.c's .bss. */
extern uint8_t DBO_BUF[];               /* swe.c (-DDBO_BUF_SZ): the overlay file as read, header + entries */
extern uint16_t DBO_N;                  /* valid entries (0 = none / refused: the one compare of the common path) */
extern uint32_t DBO_MISS;               /* guard misses since the start (the harness reads it) */
extern uint8_t DBO_RAW;                 /* != 0: the editor's pristine read (db_raw) - no overlay */
extern uint8_t DBO_KCPROBE;             /* != 0: KC50's step 1 reads team files (kc_probe) - no overlay */
extern uint8_t DBO_SRC;                 /* what DBO_BUF holds: 0 nothing (or stale: the editor's SAVE clears it), 1 DBEDIT.EDT,
                                           2 the career's copy (the .DBE sidecar, section 11: none yet = no overlay) */
extern int32_t DBO_RC;                  /* the last load: 0 OK, 1..11 dbo_read's refusal, < 0 the DOS error (-2: no file) */
extern uint16_t GAMETYPE;               /* the game's gameType: 4 = a career */
int swe_recover(const char *name);      /* swefile.c (the engine's file layer, one copy) */
int swe_fopen_r(const char *name);
int swe_fread(int h, void *buf, unsigned int n);
int swe_fclose(int h);
int swe_save_atomic(const char *name, const void *buf, unsigned int len);
extern uint8_t DBO_ITEM[6];             /* the career's EN item 'DB' (section 11): u16 n + u32 FNV of the sidecar's entries */
extern char SELNAME[];                  /* the game's g_selectedFilename: the .CAR saved / loaded (devname.py's AddExtension) */
#define DBO_E_ITEM 12                   /* (step 3b) the sidecar read but its n / FNV != the .CAR's 'DB' item */
#define DBO_E_RB 13                     /* (step 3b) the sidecar written but its read-back differs (the overlay kept in memory) */
extern uint8_t TEAMBUF[];               /* teamFileBuffer */
extern uint8_t TEAMNAME[];              /* "data/team.nnn" (careerworld w_ns_stem rewrites +5..+8: tmwN) */
#ifdef DBO_WTPHYS
extern uint8_t WTPHYS;                  /* careerworld w_tfile: the physical file just read */
#endif
#ifdef DBO_MKT
int mkt_owns(const uint8_t *t);         /* mkth3.c (43-age): a world club the market owns -> skip */
#endif

/* the world of the file just read: tmwN -> N; a 'team' file >= 101 -> the base world (DBO_BASEW, the build's lowest
   career world; none in a 1996-97 build); else 1996-97 (0). -> the overlay's world byte, or 0xFF: no entries apply. */
uint32_t dbo_world(void)              /* (4.3 DBSC: the editor's OK reads it too) */
{
    uint32_t w = 0;
    if (TEAMNAME[5] == 't' && TEAMNAME[6] == 'm' && TEAMNAME[7] == 'w')
        w = TEAMNAME[8] - '0';
#if defined(DBO_WTPHYS) && defined(DBO_BASEW)
    else if (WTPHYS >= 101)
        w = DBO_BASEW;
#endif
    return w == 0 ? 0 : w == 5 ? 1 : 0xFF;
}

/* section 14 step 3: DBEDIT.EDT -> DBO_BUF (swe_recover first: a cut editor SAVE); refused / missing -> DBO_N 0 + DBO_RC.
   One byte past the file's room = too long (E_FLEN, as dbedit.read on the whole file). */
static void dbo_load(const char *name)
{
    int h, n, more;
    uint8_t extra;
    DBO_N = 0;
    swe_recover(name);
    h = swe_fopen_r(name);
    if (h < 0) {
        DBO_RC = h;
        return;
    }
    n = swe_fread(h, DBO_BUF, DBO_BUF_SZ);
    more = n >= 0 && swe_fread(h, &extra, 1) == 1;
    swe_fclose(h);
    DBO_RC = n < 0 ? n : more ? DBO_E_FLEN : dbo_read(DBO_BUF, (uint32_t)n);
    if (!DBO_RC) {                      /* (format 1 / 2: at most 16 + 2048 x 44 B, so DBO_BUF has the +8 room) */
        dbo_norm(DBO_BUF, (uint32_t)n);
        DBO_N = (uint16_t)u16le(DBO_BUF + 6);
    }
}

void dbo_load_main(void)                /* (4.3 DBSC: dbsc.c's menu reads it too; a root only with DBSC=1) */
{
    DBO_SRC = 1;
    dbo_load("DBEDIT.EDT");
}

/* ---- step 3b: the career's copy, a sidecar <save>.DBE beside the .CAR (section 11) ----
   new career (engine.after_new, before its first team read): DBEDIT.EDT read again, the item = its n + FNV;
   save (engine.before_save, g_selectedFilename = the .CAR): a non-empty copy written (swe_save_atomic) and read back;
   load (engine.after_load, the items read: an old .CAR = n 0): n 0 -> none; else the sidecar, n + FNV == the item. */
static void dbo_sidename(char *out)
{
    uint32_t k = 0, dot = 0xFFFFFFFFu;
    while (SELNAME[k] && k < 72) {
        out[k] = SELNAME[k];
        if (SELNAME[k] == '.')
            dot = k;
        else if (SELNAME[k] == '\\' || SELNAME[k] == ':')
            dot = 0xFFFFFFFFu;
        k++;
    }
    if (dot != 0xFFFFFFFFu)
        k = dot;
    out[k] = '.';
    out[k + 1] = 'D';
    out[k + 2] = 'B';
    out[k + 3] = 'E';
    out[k + 4] = 0;
}

static void dbo_item_set(void)
{
    uint32_t n = DBO_N, h = n ? u32le(DBO_BUF + 12) : 0;
    DBO_ITEM[0] = (uint8_t)n;
    DBO_ITEM[1] = (uint8_t)(n >> 8);
    DBO_ITEM[2] = (uint8_t)h;
    DBO_ITEM[3] = (uint8_t)(h >> 8);
    DBO_ITEM[4] = (uint8_t)(h >> 16);
    DBO_ITEM[5] = (uint8_t)(h >> 24);
}

void db_new(void)
{
    dbo_load_main();
    DBO_SRC = 2;
    dbo_item_set();
}

/* DBO_BUF (header + DBO_N entries) written to nm (swe_save_atomic) and read back (Q6): the whole file's length and its
   entries' FNV == the header's; DBO_BUF never touched (a failed read-back keeps the overlay in memory). -> 0, or
   DBO_E_RB (DBO_RC set). The career's .DBE (db_save) and the editor's SAVE (dbsc.c dbs_save, 4.3 step 5). */
int32_t dbo_save_rb(const char *nm)
{
    uint8_t chunk[64];
    uint32_t len = DBO_HDR + (uint32_t)DBO_N * DBO_ENT, got = 0, hash = 0x811C9DC5u;
    int h, n;
    if (swe_save_atomic(nm, DBO_BUF, len) < 0)
        return DBO_RC = DBO_E_RB;
    h = swe_fopen_r(nm);
    if (h >= 0) {
        while ((n = swe_fread(h, chunk, sizeof chunk)) > 0) {
            uint32_t a = got < DBO_HDR ? DBO_HDR - got : 0;
            if (a < (uint32_t)n)
                hash = dbo_fnv(chunk + a, (uint32_t)n - a, hash);
            got += (uint32_t)n;
        }
        swe_fclose(h);
    }
    if (h < 0 || got != len || hash != u32le(DBO_BUF + 12))
        return DBO_RC = DBO_E_RB;
    return 0;
}

void db_save(void)
{
    char nm[80];
    if (DBO_SRC != 2 || !DBO_N)             /* (no copy in memory: the item as the load / the new career left it) */
        return;
    dbo_item_set();
    dbo_sidename(nm);
    dbo_save_rb(nm);
}

void db_load(void)
{
    char nm[80];
    uint32_t n = u16le(DBO_ITEM);
    DBO_SRC = 2;
    DBO_N = 0;
    if (!n)
        return;
    dbo_sidename(nm);
    dbo_load(nm);
    if (DBO_N && (DBO_N != n || u32le(DBO_BUF + 12) != u32le(DBO_ITEM + 2))) {
        DBO_N = 0;
        DBO_RC = DBO_E_ITEM;
    }
}

void db_ovl(void)
{
    uint32_t w, cnt, r, src;
    if (DBO_RAW || DBO_KCPROBE)
        return;
    /* a career reads its own copy once db_new / db_load put it in DBO_BUF (DBO_SRC 2, section 11); before that - a new
       career's club picker, whose record careerTeam takes BEFORE engine.after_new runs (harness dbedit_career) - and
       outside a career: the main-menu file (the same bytes db_new then takes) */
    src = GAMETYPE == 4 && DBO_SRC == 2 ? 2 : 1;
    if (src != DBO_SRC)
        dbo_load_main();
    if (!DBO_N)
        return;
    w = dbo_world();
    if (w == 0xFF)
        return;
    cnt = (uint32_t)TEAMBUF[0] << 8 | TEAMBUF[1];
    for (r = 0; r < cnt; r++) {
        uint8_t *t = TEAMBUF + 2 + r * DBO_TEAM;
#ifdef DBO_MKT
        if (mkt_owns(t))
            continue;
#endif
        DBO_MISS += dbo_apply_rec(t, w, DBO_BUF);
    }
}

#ifdef DBO_RIN
/* section 14 step 4 (MC (ii)): ripool's ri_after (pg_fix, after the season end's swaps) gives the career cache's
   records of the swapped slots their new identity's record AS READ (ri_cache copies from RI_ORIG / the pool, before
   any overlay): the overlay again on exactly those records (file + slot keep the record's +0 / +1, ri_copy). */
extern uint8_t RI_SWAPPED[][32];        /* gplay.c: this season end's swapped slots, per pooled file */
extern uint16_t NUMSEL;                 /* the career cache: g_numSelectedTeams records ... */
extern uint8_t *SELBASEV;               /* ... from [SELBASEV] (trailer / careerworld: the game's or the big cache) */
extern uint8_t DBO_SLTW;                /* the career's world byte (careerworld SLT + WORLD_BYTE) */
static const uint8_t dbo_rif[DBO_RIN] = { DBO_RIF }, dbo_riw[DBO_RIN] = { DBO_RIW };

void db_ovl_after(void)
{
    uint32_t k, fi, w;
    if (DBO_RAW || DBO_KCPROBE || DBO_SRC != 2 || !DBO_N)
        return;
    for (fi = 0; fi < DBO_RIN; fi++) {
        if (dbo_riw[fi] != DBO_SLTW)
            continue;
        w = dbo_riw[fi] == 0 ? 0 : dbo_riw[fi] == 5 ? 1 : 0xFF;
        if (w == 0xFF)
            continue;
        for (k = 0; k < NUMSEL; k++) {
            uint8_t *r = SELBASEV + k * DBO_TEAM;
            if (r[0] == dbo_rif[fi] && RI_SWAPPED[fi][r[1] >> 3] & 1 << (r[1] & 7))
                DBO_MISS += dbo_apply_rec(r, w, DBO_BUF);
        }
    }
}
#endif

#ifndef DBO_HOST                        /* (test_dbovl_link compiles db_ovl on the host: no stub there) */
void DBO_PREV(void);                    /* the call's previous target: ripool's ri_load, or SetLoadedTeamsGlobalNumbers */
__asm__(".globl db_ovl_hook\ndb_ovl_hook:\n\tcall DBO_PREV\n\tpushfl\n\tpushal\n\tcall db_ovl\n\tpopal\n\tpopfl\n\tret\n");
#ifdef DBO_RIN
void DBO_RIAFTER(void);                 /* ripool's ri_after (pgroups' pg_riafter call) */
__asm__(".globl db_after_hook\ndb_after_hook:\n\tcall DBO_RIAFTER\n\tpushfl\n\tpushal\n\tcall db_ovl_after\n\tpopal\n\tpopfl\n\tret\n");
#endif
#endif
#endif
