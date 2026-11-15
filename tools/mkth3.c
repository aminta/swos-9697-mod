/* mkth3.c - 4.3 h3, a CPU club's shown 16 (obj4 MKTAGE, after the NEW CAREER rows; MC 15/11). Linked on mkthook.c's
   symbols (mkt_ctx, mkt_pass, mkt_file_ok, mkt_name), before mktload.c (which calls mkt_hpid). Part 0: a club's
   records by pid (mkthook.c's part 3 until 15/11: moved here for MKTHOOK's 256 B floor) and hpid; part 1: mkt_frame,
   the frame rule - tools/cpumarket/h3frame.py's frame16 move for move (host test: test_mktbin_h3_frame). */
#include "mkthook.h"

static uint32_t mkt_slot(uint32_t loc)  /* a loc's file slot in SMW5's table (formats 3, 4), or 0: no file */
{
    uint32_t f = loc >> 16, s = loc & 31;
    if ((f & 127) >= MKT_NCODE || s >= 30)
        return 0;
    return 1 + (f & 127) + ((f & 128 ? 2 : 0) + (s >= 16)) * MKT_NCODE;   /* team / XTRA, pool / pool XTRA (XP) */
}

static int mkt_head(MktCtx *x, MktCut *c, uint32_t nc)  /* SMW5's [0, pre) again: the cuts, its FNV as at the start */
{
    uint32_t f;
    return mkt_pass("DATA\\SMW5.DAT", x->win, c, nc, MKT_SMW5_HEADER, x->pre, &f) >= (int32_t)x->pre
           && f == x->pre_fnv ? 0 : MKT_E_SRC;
}

/* ---- part 0: a club's player records by pid (mercato-pid.md section 2) -------------------------------------------
   mkt_records(c, &where, pid, rec, &got) gives club c's players j < n (SmWorld's arrival order; returns n): pid[j],
   rec[38 j..] from the shipped files by the pid's PIDMAP loc, got bit j = found (a generated pid or one past PIDMAP:
   not found). *where = the club's own file code << 16 | its ordinal (SMW5's club map). SMW5's head is read again (its
   FNV against the start's), PIDMAP.W5 whole, then every file the squad needs whole (mkthook.c's mkt_file_ok).
   mkt_records in two halves (h3, MC 15/11: direct-to-slot writes): mkt_locs(c, &where, pid) = steps 1-2 (pid[j],
   x->loc[j]: MKT_NOLOC for a pid past PIDMAP; returns n); mkt_fetch(n, pid, dst, &got) = steps 3-4 into dst[j]
   (NULL: not wanted, its file not read for him) */
int mkt_locs(uint32_t c, uint32_t *where, uint32_t *pid)
{
    MktCtx *x = mkt_ctx;
    const SmClub *cl;
    MktCut cut[SM_SQUAD_CAP + 2];
    uint8_t cm[4];
    uint32_t n, j, npid = 0;
    int e;
    if (!x || c >= x->w.nc)
        return MKT_E_PID;
    cl = &x->w.cl[c];
    n = cl->n;
    cut[0] = (MktCut){ MKT_SMW5_HEADER, MKT_FILE_ENTRY, x->ent[0] };        /* 1. PIDMAP's slot, the club's map entry */
    cut[1] = (MktCut){ MKT_SMW5_HEADER + MKT_FILE_ENTRY * MKT_SLOTS + 4 * c, 4, cm };
    if ((e = mkt_head(x, cut, 2)))
        return e;
    *where = (uint32_t)cm[0] << 16 | cm[2] | (uint32_t)cm[3] << 8;
    cut[0] = (MktCut){ 16, 4, (uint8_t *)&npid };                         /* 2. PIDMAP: the locs */
    for (j = 0; j < n; j++) {
        pid[j] = x->w.pl[cl->players[j]].pid;
        x->loc[j] = 0xFFFFFFu;
        cut[1 + j] = (MktCut){ 32 + 3 * pid[j], 3, (uint8_t *)&x->loc[j] };
    }
    if ((e = mkt_file_ok(x->ent[0], x->win, cut, 1 + n)))
        return e;
    for (j = 0; j < n; j++)
        if (pid[j] >= npid)
            x->loc[j] = 0xFFFFFFu;
    return (int)n;
}

int mkt_fetch(uint32_t n, const uint32_t *pid, uint8_t *const *dst, uint32_t *got)
{
    MktCtx *x = mkt_ctx;
    MktCut cut[SM_SQUAD_CAP + 2];
    uint8_t hd[3];
    uint32_t j, k, m, s, o, sl, xe;
    int e;
    (void)pid;
    *got = 0;
    for (j = m = 0; j < n; j++) {                                         /* 3. SMW5's head: the files' slots */
        x->slot[j] = dst[j] ? mkt_slot(x->loc[j]) : 0;
        for (k = 0; k < j && x->slot[k] != x->slot[j]; k++)
            ;
        if (x->slot[j] && k == j)
            cut[m++] = (MktCut){ MKT_SMW5_HEADER + MKT_FILE_ENTRY * x->slot[j], MKT_FILE_ENTRY, x->ent[1 + j] };
    }
    if (m && (e = mkt_head(x, cut, m)))
        return e;
    for (j = 0; j < n; j++) {                                             /* 4. each file once, whole */
        for (k = 0; k < j && x->slot[k] != x->slot[j]; k++)
            ;
        if (!(s = x->slot[j]) || k < j)
            continue;
        xe = 0;
        if ((s > MKT_NCODE && s <= 2 * MKT_NCODE) || s > 3 * MKT_NCODE) { /* (an XTRA / XP block: its header first) */
            char name[18];
            uint32_t f;
            mkt_name(name, x->ent[1 + j]);
            cut[0] = (MktCut){ 0, 3, hd };
            if (mkt_pass(name, x->win, cut, 1, 0, 3, &f) < 3)
                return MKT_E_SRC;
            xe = hd[2];
        }
        cut[0] = (MktCut){ 0, 3, hd };
        for (k = j, m = 1; k < n; k++)
            if (x->slot[k] == s) {
                o = x->loc[k] >> 5 & 0x7FF, sl = x->loc[k] & 31;
                cut[m++] = (MktCut){ sl < 16 ? 2 + o * MKT_TEAM + 76 + MKT_PL * sl : 3 + (o * xe + sl - 16) * MKT_PL,
                                     MKT_PL, dst[k] };
            }
        if ((e = mkt_file_ok(x->ent[1 + j], x->win, cut, m)))
            return e;
        for (k = j; k < n; k++)                                           /* (inside the file, a real record) */
            if (x->slot[k] == s) {
                o = x->loc[k] >> 5 & 0x7FF, sl = x->loc[k] & 31;
                if (o < ((uint32_t)hd[0] << 8 | hd[1]) && (sl < 16 || (sl - 16 < xe && dst[k][3])))
                    *got |= 1u << k;
            }
    }
    return (int)n;
}

int mkt_records(uint32_t c, uint32_t *where, uint32_t *pid, uint8_t *rec, uint32_t *got)
{
    uint8_t *dst[SM_SQUAD_CAP];
    uint32_t j;
    int n = mkt_locs(c, where, pid);
    *got = 0;
    if (n < 0)
        return n;
    for (j = 0; j < (uint32_t)n; j++)
        dst[j] = rec + MKT_PL * j;
    return mkt_fetch((uint32_t)n, pid, dst, got);
}

/* ---- hpid (h1-h4 step 1, MC 15/11): careerTeam's 32 slots -> the human club's pids ------------------------------
   mkt_hpid(ct) after a fresh start (a new career: season 1; the fallback's restart: a .CAR loaded without its .MKT,
   or with a refused one, starts clean at its next season end - the hpid read back from a stale .MKT never survives):
   every slot SM_PID_NONE, then each careerTeam slot with a name (ct + 76 + 38 s) gets the pid of the human club's
   first not yet taken SmWorld player whose shipped record has the same nationality and the same name (mkt_records:
   the PIDMAP locs; mercato-pid.md section 2). A slot no shipped record matches (a trialist, a player the vanilla
   game brought in before the restart, "*ERR*") stays SM_PID_NONE: the host never guesses a pid. The scratch (pids +
   records, 1,344 B) is SmLeague's row array, unused here (no league leg open right after a start), zeroed again
   after: the host part has 1,150 B left, not enough for a buffer of its own. Returns the slots matched, else
   MKT_E_* (the hpid all SM_PID_NONE). A load (mkt_start season 0) keeps NAME.MKT's hpid as the save wrote it. */
typedef char mkt_assert_hpid[SM_MKT_HPID == SM_SQUAD_CAP && SM_MKT_HPID <= 32 ? 1 : -1];   /* (the used / got masks) */

int mkt_hpid(const uint8_t *ct)
{
    MktCtx *x = mkt_ctx;
    uint32_t *pid, n, s, j, k, where, got, used = 0, m = 0;
    uint8_t *rec, *z;
    const uint8_t *p, *q;
    int r = MKT_E_PID;
    if (!x)
        return r;
    for (s = 0; s < SM_MKT_HPID; s++)
        x->h.hpid[s] = SM_PID_NONE;
    if (!x->w.human)
        return 0;
    if (8u * x->nc < (4u + MKT_PL) * SM_SQUAD_CAP)  /* (World 2026-27: 2,226 clubs, 17,808 B) */
        return r;
    pid = (uint32_t *)x->lg.row;
    rec = (uint8_t *)(pid + SM_SQUAD_CAP);
    r = mkt_records(x->w.human - 1u, &where, pid, rec, &got);
    for (n = r > 0 ? (uint32_t)r : 0, s = 0; s < SM_MKT_HPID; s++) {
        p = ct + 76u + MKT_PL * s;          /* (careerTeam: the 76-B team header, 32 records) */
        if (!p[3])
            continue;
        for (j = 0; j < n; j++) {
            if (!(got >> j & 1) || used >> j & 1 || (q = rec + MKT_PL * j)[0] != p[0])
                continue;
            for (k = 3; k < 25 && p[k] == q[k] && p[k]; k++)
                ;
            if (k == 25 || p[k] == q[k]) {
                x->h.hpid[s] = pid[j];
                used |= 1u << j;
                m++;
                break;
            }
        }
    }
    for (z = (uint8_t *)pid, k = 0; k < (4u + MKT_PL) * SM_SQUAD_CAP; k++)
        z[k] = 0;
    return r < 0 ? r : (int)m;
}

/* ---- part 1: the frame rule ------------------------------------------------------------------------------------ */

#define MKT_NOJ     0xFFu
#define MKT_NOLOC   0xFFFFFFu

/* the club's n <= 30 players j (SmWorld's arrival order): pid[j], loc[j] (PIDMAP.W5's u24: file code << 16 | ordinal
   << 5 | slot; MKT_NOLOC: none, a generated player), q[j], role[j] (SM_G .. SM_A). here = the club's own file code << 16
   | ordinal << 5; sr[s] = the role of the shipped record's slot s (MKT_NOJ: no player there). gen = 1: a generated
   player is a candidate as any arrival (h3b); 0: never shown (h3a). out[s] = the j shown in slot s, or MKT_NOJ.
   1. a shipped player still in the club keeps his slot (s < 16);
   2. a freed slot (in slot order) takes the best hidden player (q desc, pid asc) of the shipped role; none: an
      outfield slot the best hidden outfielder, a goalkeeper's slot only a goalkeeper (none: empty, flagged);
   3. each arrival hidden after 2 (a player not shipped at this club), best first, swaps with the lowest-q shown player
      of his role (ties: the higher pid) only with a STRICTLY higher q.
   Returns the flags: nogk (bits 0-7), empty (8-15), generated kept hidden (16-23). */
uint32_t mkt_frame(uint32_t n, const uint32_t *pid, const uint32_t *loc, const uint16_t *q, const uint8_t *role,
                   uint32_t here, const uint8_t *sr, int gen, uint8_t *out)
{
    uint32_t s, j, b, fl = 0, done = 0, arr = 0, shown = 0, cand = 0;
    for (s = 0; s < 16; s++)
        out[s] = MKT_NOJ;
    for (j = 0; j < n; j++) {
        if (loc[j] != MKT_NOLOC && (loc[j] & ~31u) == here && (loc[j] & 31) < 16)
            out[loc[j] & 31] = (uint8_t)j, shown |= 1u << j;
        else if (loc[j] != MKT_NOLOC || gen)
            cand |= 1u << j;
        else
            fl += 1u << 16;
    }
    for (s = 0; s < 16; s++) {          /* 2. (cand & ~shown: the hidden candidates) */
        if (out[s] != MKT_NOJ || sr[s] == MKT_NOJ)
            continue;
        for (b = MKT_NOJ, j = 0; j < n; j++)
            if ((cand & ~shown) >> j & 1 && role[j] == sr[s]
                && (b == MKT_NOJ || q[j] > q[b] || (q[j] == q[b] && pid[j] < pid[b])))
                b = j;
        if (b == MKT_NOJ && sr[s] != SM_G)
            for (j = 0; j < n; j++)
                if ((cand & ~shown) >> j & 1 && role[j] != SM_G
                    && (b == MKT_NOJ || q[j] > q[b] || (q[j] == q[b] && pid[j] < pid[b])))
                    b = j;
        if (b == MKT_NOJ) {
            fl += sr[s] == SM_G ? 1u : 1u << 8;
            continue;
        }
        out[s] = (uint8_t)b, shown |= 1u << b;
    }
    for (j = 0; j < n; j++)             /* 3. the arrivals hidden now */
        if ((cand & ~shown) >> j & 1 && (loc[j] == MKT_NOLOC || (loc[j] & ~31u) != here))
            arr |= 1u << j;
    for (;;) {
        uint32_t a = MKT_NOJ, lo = MKT_NOJ;
        for (j = 0; j < n; j++)
            if ((arr & ~done) >> j & 1 && (a == MKT_NOJ || q[j] > q[a] || (q[j] == q[a] && pid[j] < pid[a])))
                a = j;
        if (a == MKT_NOJ)
            break;
        done |= 1u << a;
        for (s = 0; s < 16; s++)
            if ((j = out[s]) != MKT_NOJ && role[j] == role[a]
                && (lo == MKT_NOJ || q[j] < q[out[lo]] || (q[j] == q[out[lo]] && pid[j] > pid[out[lo]])))
                lo = s;
        if (lo != MKT_NOJ && q[a] > q[out[lo]])
            shown &= ~(1u << out[lo]), out[lo] = (uint8_t)a, shown |= 1u << a;
    }
    return fl;
}
