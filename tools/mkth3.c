/* mkth3.c - 4.3 h3, a CPU club's shown 16 (obj4 MKTAGE, after the NEW CAREER rows; MC 15/11). Linked on mkthook.c's
   symbols (mkt_ctx, mkt_pass, mkt_file_ok, mkt_name), before mktload.c (which calls mkt_hpid). Part 0: a club's
   records by pid (mkthook.c's part 3 until 15/11: moved here for MKTHOOK's 256 B floor) and hpid; part 1: mkt_frame,
   the frame rule - tools/cpumarket/h3frame.py's frame16 move for move (host test: test_mktbin_h3_frame). */
#include "mkthook.h"

/* 43-mktswap (MC 666 / 669): the row -> club step (mkthook.h MKT_NOHOME), here in MKTAGE's band (MKTHOOK keeps its
   256 B floor; mktload.c links after this file and takes it from its symbols). mkt_hptr = s7swap.c's s7_home_key
   (cdecl, s7swap.py's add_ptr; 0: no S7 linked): the S7 registry club in the word's row -> its home word, 0xFFFF a
   pool club with no home, any other word (not S7_FA / S7_FB, no registry) the word itself. */
__attribute__((section(".data"))) uint32_t (*mkt_hptr)(uint32_t) = 0;

__attribute__((noinline)) uint32_t mkt_home(const uint8_t *t)   /* (noinline: MKTAGE's 256 B floor) */
{
    uint32_t w = t[0] | (uint32_t)t[1] << 8, h = mkt_hptr ? mkt_hptr(w) & 0xFFFFu : w;
    return MKT_HCODE(h) < MKT_NCODE ? h : MKT_NOHOME;      /* (MKT_NOHOME's code 154: outside too) */
}
#ifdef MKT_RED_ROWCPU                   /* (red twin, MKT_RED=ROWCPU test builds only - mkthook.py; a release compiles none
                                           of it: every CPU-side lookup below keyed by the ROW as rc2, the human's start
                                           key (mktload.c mkt_key: the real mkt_home) by home - no MKT_E_PAIR at the
                                           reload, so world_cf's squad check sees the crossed clubs' swapped squads) */
static __attribute__((noinline)) uint32_t mkt_home_row(const uint8_t *t)   /* (noinline: MKTAGE floor, as mkt_home) */
{
    uint32_t w = t[0] | (uint32_t)t[1] << 8;
    return w != MKT_NOHOME && MKT_HCODE(w) < MKT_NCODE ? w : MKT_NOHOME;
}
#define mkt_home mkt_home_row
#endif

static uint32_t mkt_slot(uint32_t loc)  /* a loc's file slot in SMW5's table (formats 3, 4), or 0: no file */
{
    uint32_t f = loc >> 16, s = loc & 31;
    if ((f & 127) >= MKT_NCODE || s >= 30)
        return 0;
    return 1 + (f & 127) + ((f & 128 ? 2 : 0) + (s >= 16)) * MKT_NCODE;   /* team / XTRA, pool / pool XTRA (XP) */
}

#define MKT_LOC_NOBORN SM_PIDMAP_LOC_NOBORN   /* PIDMAP loc bit 15 (43-age, MC 23/11): the player has no birth year (rules
                                           BORN_MISSING); ordinal <= 255 (pidmap.pack_loc asserts) leaves bits 13-15 0 */

static uint32_t mkt_loc_take(uint32_t *loc, uint32_t n)   /* n locs as read from PIDMAP: their BORN_MISSING bits as a
                                                             mask (bit j), cleared - every reader goes through it */
{
    uint32_t j, m = 0;
    for (j = 0; j < n; j++)
        if (loc[j] != SM_PIDMAP_LOC_NONE && loc[j] & MKT_LOC_NOBORN) {
            m |= 1u << j;
            loc[j] &= ~MKT_LOC_NOBORN;
        }
    return m;
}

int mkt_head(MktCtx *x, MktCut *c, uint32_t nc)  /* SMW5's [0, pre) again: the cuts, its FNV as at the start (A3 too) */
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
    cut[0] = (MktCut){ SM_PIDMAP_O_NPID, 4, (uint8_t *)&npid };           /* 2. PIDMAP: the locs */
    for (j = 0; j < n; j++) {
        pid[j] = x->w.pl[cl->players[j]].pid;
        x->loc[j] = SM_PIDMAP_LOC_NONE;
        cut[1 + j] = (MktCut){ SM_PIDMAP_HEADER + SM_PIDMAP_LOC * pid[j], SM_PIDMAP_LOC, (uint8_t *)&x->loc[j] };
    }
    if ((e = mkt_file_ok(x->ent[0], x->win, cut, 1 + n)))
        return e;
    for (j = 0; j < n; j++)
        if (pid[j] >= npid)
            x->loc[j] = SM_PIDMAP_LOC_NONE;
    x->bmiss = mkt_loc_take(x->loc, n);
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
    const uint8_t *g;
    uint32_t j, k;
    int n = mkt_locs(c, where, pid);
    *got = 0;
    if (n < 0)
        return n;
    for (j = 0; j < (uint32_t)n; j++)
        dst[j] = rec + MKT_PL * j;
    n = mkt_fetch((uint32_t)n, pid, dst, got);
    for (j = 0; n > 0 && j < (uint32_t)n; j++)  /* (a game-origin player, ABI 8: the game's record, his identity) */
        if (!(*got >> j & 1) && (g = mkt_ctx->abi->game_rec(&mkt_ctx->w, pid[j]))) {
            for (k = 0; k < MKT_PL; k++)
                dst[j][k] = g[k];
            *got |= 1u << j;
        }
    return n;
}

/* ---- hpid (h1-h4 step 1, MC 15/11): careerTeam's 32 slots -> the human club's pids ------------------------------
   mkt_hpid(ct) after a fresh start (a new career: season 1; the fallback's restart: a .CAR loaded without its .MKT,
   or with a refused one, starts clean at its next season end - the hpid read back from a stale .MKT never survives):
   every slot SM_PID_NONE, then each careerTeam slot with a name (ct + 76 + 38 s) gets the pid of the human club's
   first not yet taken SmWorld player whose shipped record has the same nationality and the same name (mkt_records:
   the PIDMAP locs; mercato-pid.md section 2). A slot no shipped record matches (a trialist, a player the vanilla
   game brought in before the restart, "*ERR*") stays SM_PID_NONE: the host never guesses a pid. The scratch (pids +
   records, 1,344 B) is the engine arena's free tail (16/11: was SmLeague's rows; a job change can come with a leg
   open), zeroed again after. mkt_hmatch(ct, 1) = h1's reconciliation (part 5). Returns the slots matched, else
   MKT_E_* (the hpid all SM_PID_NONE). A load (mkt_start season 0) keeps NAME.MKT's hpid as the save wrote it. */
typedef char mkt_assert_hpid[SM_MKT_HPID == SM_SQUAD_CAP && SM_MKT_HPID <= 32 ? 1 : -1];   /* (the used / got masks) */
static uint8_t *mkt_pfl(MktCtx *x, uint32_t pid);   /* (part 5: an extra's bit, MC 22/11) */
static void mkt_age_stamp(const MktCtx *x, uint8_t *r, uint32_t c, uint32_t j);   /* (the age on screen, part 3) */
#define MKT_F_HX        SM_F_HOST
#ifdef MKT_RED_HXCLR
#define MKT_HXOFF(x, pid)   ((void)0)
#else
#define MKT_HXOFF(x, pid)   (*mkt_pfl(x, pid) &= (uint8_t)~MKT_F_HX)
#endif

__attribute__((noinline)) int mkt_same(const uint8_t *p, const uint8_t *q)   /* two records' identity: nationality +0, name +3..+24 */
{
    uint32_t k;
    if (p[0] != q[0])
        return 0;
    for (k = 3; k < 25 && p[k] == q[k] && p[k]; k++)
        ;
    return k == 25 || p[k] == q[k];
}

__attribute__((noinline)) int mkt_hmatch(const uint8_t *ct, uint32_t release)
{
    MktCtx *x = mkt_ctx;
    uint32_t *pid, n, s, j, k, where, got, used = 0, m = 0;
    uint8_t *rec, *z;
    const uint8_t *p;
    int r = MKT_E_PID, e;
    if (!x)
        return r;
    for (s = 0; s < SM_MKT_HPID; s++)
        x->h.hpid[s] = SM_PID_NONE;
    if (!x->w.human)
        return 0;
    pid = (uint32_t *)(x->a.base + ((x->a.used + 15) & ~15u));   /* (the scratch: the arena's free tail, as the
                                           sweep's - a job change may come with a league leg open: SmLeague is saved) */
    if (x->a.size - (uint32_t)((uint8_t *)pid - x->a.base) < (4u + MKT_PL) * SM_SQUAD_CAP)   /* (a.size % 16 == 0: */
        return MKT_E_ROOM;                                                           /*  mkt_start, no wrap) */
    rec = (uint8_t *)(pid + SM_SQUAD_CAP);
    r = mkt_records(x->w.human - 1u, &where, pid, rec, &got);
    for (n = r > 0 ? (uint32_t)r : 0, s = 0; s < SM_MKT_HPID; s++) {
        p = ct + 76u + MKT_PL * s;          /* (careerTeam: the 76-B team header, 32 records) */
        if (!p[3])
            continue;
        for (j = 0; j < n; j++) {
            if (got >> j & 1 && !(used >> j & 1) && mkt_same(p, rec + MKT_PL * j)) {
                x->h.hpid[s] = pid[j];
                mkt_age_stamp(x, (uint8_t *)p, x->w.human - 1u, j);    /* (the age on screen) */
                used |= 1u << j;
                m++;
                break;
            }
        }
    }
    if (release && r >= 0)                  /* (h1, MC 16/11: a real player of the human club in no careerTeam slot */
        for (j = 0; j < n; j++)             /*  left it - a sale, a free transfer: SM_FA; a generated one is kept) */
            if (got >> j & 1 && !(used >> j & 1)) {
                if ((e = x->abi->note_move(&x->w, pid[j], SM_FA, 0, (int32_t)x->w.human - 1, 0)))
                    r = MKT_E_INIT, x->jobrc = e;
                else
                    x->hsell++, MKT_HXOFF(x, pid[j]);
            }
    x->hmatch += release ? m : 0;     /* (+ the fallback's restart, mktload.c: Q-1's SM_FA) */
    for (z = (uint8_t *)pid, k = 0; k < (4u + MKT_PL) * SM_SQUAD_CAP; k++)
        z[k] = 0;
    return r < 0 ? r : (int)m;
}

int mkt_hpid(const uint8_t *ct)
{
    return mkt_hmatch(ct, 0);
}

/* ---- part 1: the frame rule ------------------------------------------------------------------------------------ */

#define MKT_NOJ     0xFFu
#define MKT_NOLOC   SM_PIDMAP_LOC_NONE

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

/* ---- part 2: the generated players' names and faces (h3b, MC 15/11 option A) ---------------------------------------
   NAMES.W5 (tools/cpumarket/mknames.py, SMW5's slot MKT_SLOT_NAMES): a name is a pure function of (seed, pid, nat),
   never stored. mkt_names(n, pid, nat, out, face, cut) gives each generated player j < n his MKT_NCAND candidate names
   out + MKT_NAMEB (MKT_NCAND j + k) (mknames.gen_names: surname steps 0 .. MKT_GSKIP - 1 with his first name, then
   surname step 0 with first-name steps 1 .. MKT_GF - 1; 0-padded) and his nationality's face (+26 bits 3-4).
   A first-name step equal to an earlier candidate (a long surname shown alone, a shared initial) takes the surname
   step k with his first name instead. Scratch, the caller's: out has MKT_NBYTES B per player, cut (MKT_NCAND + MKT_GF)
   n + 1 MktCut. A pass reads the
   header and the nationalities' entries, a second the file whole (size + FNV as SMW5's slot: else MKT_E_SRC);
   a nationality without a surname pool: MKT_E_SRC. Returns 0. */
#define MKT_NAMES_HEAD  32u
#define MKT_NAMES_ENT   16u
#define MKT_NAME_MAX    21u
#define MKT_NAMEB       22u                 /* (a record's name field, +3..+24) */
#define MKT_GSKIP       4u                  /* (surname steps h2 .. h2 + 3, then first-name steps h1 + 1 .. h1 + 3: */
#define MKT_GF          4u                  /*  MC 15/11, the full name unique in the club) */
#define MKT_NCAND       (MKT_GSKIP + MKT_GF - 1u)
#define MKT_NBYTES      (MKT_NAMEB * (MKT_NCAND + MKT_GF) + MKT_NAMES_ENT)

static uint32_t mkt_rd32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static uint32_t mkt_hgen(uint8_t t, uint64_t seed, uint32_t pid)     /* FNV-1a of 'g' t 'n' + seed u64 + pid u32 LE */
{
    uint32_t h = MKT_FNV0, i;
    uint8_t b[15];
    b[0] = 'g', b[1] = t, b[2] = 'n';
    for (i = 0; i < 8; i++)
        b[3 + i] = (uint8_t)(seed >> (8 * i));
    for (i = 0; i < 4; i++)
        b[11 + i] = (uint8_t)(pid >> (8 * i));
    for (i = 0; i < 15; i++)
        h = (h ^ b[i]) * 0x01000193u;
    return h;
}

static int mkt_sname(const uint8_t *a, const uint8_t *b)    /* two 22-B names equal (to their 0) */
{
    uint32_t m;
    for (m = 0; m < MKT_NAMEB && a[m] == b[m]; m++)
        if (!a[m])
            return 1;
    return m == MKT_NAMEB;
}

/* o = first name f (wf B, 0: none) + ' ' + the raw surname s (wl B, may sit inside o); > 21: initial + '. ' +
   surname; still > 21: the surname alone */
static void mkt_compose(uint8_t *o, const uint8_t *f, uint32_t wf, const uint8_t *s, uint32_t wl)
{
    uint8_t sn[MKT_NAMEB];
    uint32_t fl, sl, i, len = 0;
    for (sl = 0; sl < wl && s[sl]; sl++)
        sn[sl] = s[sl];
    for (fl = 0; f && fl < wf && f[fl]; fl++)
        ;
    for (i = 0; i < MKT_NAMEB; i++)
        o[i] = 0;
    if (fl && fl + 1 + sl <= MKT_NAME_MAX) {
        for (i = 0; i < fl; i++)
            o[len++] = f[i];
        o[len++] = ' ';
    } else if (fl && 3 + sl <= MKT_NAME_MAX)
        o[0] = f[0], o[1] = '.', o[2] = ' ', len = 3;
    for (i = 0; i < sl; i++)
        o[len++] = sn[i];
}

int mkt_names(uint32_t n, const uint32_t *pid, const uint16_t *nat, uint8_t *out, uint8_t *face, MktCut *cut)
{
    MktCtx *x = mkt_ctx;
    uint8_t ent[MKT_FILE_ENTRY], hd[8], *e, *fb, *o;
    uint32_t j, k, m, f, h1, h2;
    char name[18];
    int r;
    if (!x || n > 16)
        return MKT_E_PID;
    cut[0] = (MktCut){ MKT_SMW5_HEADER + MKT_FILE_ENTRY * MKT_SLOT_NAMES, MKT_FILE_ENTRY, ent };
    if ((r = mkt_head(x, cut, 1)))
        return r;
    if (!ent[0])
        return MKT_E_SRC;
    mkt_name(name, ent);
    fb = out + MKT_NAMEB * MKT_NCAND * n;        /* (the first names, then the entries: the caller's room) */
    e = fb + MKT_NAMEB * MKT_GF * n;
    cut[0] = (MktCut){ 0, 8, hd };
    for (j = 0; j < n; j++)
        cut[1 + j] = (MktCut){ MKT_NAMES_HEAD + MKT_NAMES_ENT * (nat[j] & 0xFF), MKT_NAMES_ENT, e + MKT_NAMES_ENT * j };
    if (mkt_pass(name, x->win, cut, 1 + n, 0, MKT_NAMES_HEAD + MKT_NAMES_ENT * 256u, &f) < 0 || mkt_rd32(hd) != 0x574D414Eu
        || hd[4] != 1 || hd[5] || hd[6] != 5)
        return MKT_E_SRC;
    for (j = 0; j < n * MKT_NAMEB * (MKT_NCAND + MKT_GF); j++)
        out[j] = 0;
    for (j = m = 0; j < n; j++) {
        const uint8_t *q = e + MKT_NAMES_ENT * j;     /* off u32, nf, nl, wf, wl, face */
        uint32_t off = mkt_rd32(q), nf = q[4], nl = q[5], wf = q[6], wl = q[7];
        if (!nl || wl > MKT_NAME_MAX || wf > MKT_NAME_MAX)
            return MKT_E_SRC;
        face[j] = q[8];
        h1 = mkt_hgen('f', x->w.seed, pid[j]), h2 = mkt_hgen('l', x->w.seed, pid[j]);
        for (k = 0; k < MKT_NCAND; k++)            /* (the raw surnames, steps 0 .. NCAND - 1, at their candidates' ends) */
            cut[m++] = (MktCut){ off + nf * wf + (h2 + k) % nl * wl, wl,
                                 out + MKT_NAMEB * (MKT_NCAND * j + k) + MKT_NAMEB - 1 - wl };
        for (k = 0; nf && k < MKT_GF; k++)
            cut[m++] = (MktCut){ off + (h1 + k) % nf * wf, wf, fb + MKT_NAMEB * (MKT_GF * j + k) };
    }
    if ((r = mkt_file_ok(ent, x->win, cut, m)))
        return r;
    for (j = 0; j < n; j++) {
        const uint8_t *q = e + MKT_NAMES_ENT * j;
        uint32_t nf = q[4], wf = q[6], wl = q[7];
        uint8_t s0[MKT_NAMEB], sk[MKT_NAMEB];
        uint32_t a, i;
        o = out + MKT_NAMEB * MKT_NCAND * j;
        for (i = 0; i < wl; i++)                   /* (surname step 0, raw: the first-name steps' surname) */
            s0[i] = o[MKT_NAMEB - 1 - wl + i];
        for (k = 0; k < MKT_GSKIP; k++)
            mkt_compose(o + MKT_NAMEB * k, nf ? fb + MKT_NAMEB * MKT_GF * j : 0, wf, o + MKT_NAMEB * k + MKT_NAMEB - 1 - wl,
                        wl);
        for (k = MKT_GSKIP; k < MKT_NCAND; k++) {  /* first-name step k - GSKIP + 1; a repeat: surname step k instead */
            for (i = 0; i < wl; i++)
                sk[i] = o[MKT_NAMEB * k + MKT_NAMEB - 1 - wl + i];
            mkt_compose(o + MKT_NAMEB * k, nf ? fb + MKT_NAMEB * (MKT_GF * j + k - MKT_GSKIP + 1) : 0, wf, s0, wl);
            for (a = 0; a < k && !mkt_sname(o + MKT_NAMEB * a, o + MKT_NAMEB * k); a++)
                ;
            if (a < k)
                mkt_compose(o + MKT_NAMEB * k, nf ? fb + MKT_NAMEB * MKT_GF * j : 0, wf, sk, wl);
        }
    }
    return 0;
}

/* ---- part 3: one CPU club's 16 records from SmWorld (h3, MC 15/11) - tools/cpumarket/h3team.py's team() -----------
   mkt_h3_team(t, sr): t = a team's 684-B record as the game holds it (+0 its file number 101.., +1 its ordinal), sr[s]
   = the shipped record's slot s role (SM_G .. SM_A; MKT_NOJ: none). Not a market club (not in SMW5's index, the
   human's, the B team's, no market): 0, t untouched. Else its 16 slots by mkt_frame (h3b: generated players shown);
   a real player: his shipped record (mkt_fetch straight into his slot), skills + value from q (abi q_skills, the
   delta rule); a generated one: nationality, name (mkt_names' candidates: the first whose full name no real player
   of the club - shown or hidden - and no generated one placed before it in slot order has; none: candidate 0, a
   duplicate the host test asserts never happens), +26 = gen_pos << 5 | face << 3 (gen_pos over the 16's positions:
   the real ones, the game-origin ones, then the generated ones in slot order), skills + value of a made player, the
   rest 0; a game-origin one (SM_F_GAME, ABI 8, MC 20/11 b): the game's own record from the engine's store (sm_game_rec)
   - name, nationality, position / face, the fields -, skills + value from q by the delta rule on his own record (as
   the game made them while q is the one sm_note_game got), never a NAMES.W5 name. The same
   player the slot held (nationality + name, by FNV-1a): its +27, +33..+37 kept. Shirt numbers (MC 15/11): a slot
   that held a player keeps its number (his, or the leaver's for his replacement); one that held none: a goalkeeper
   1 if free, else the lowest free from 12 up, 2..11 only when 12..99 are used. An empty slot (flagged; only when a
   season end's fill reserve ran out) is blanked (38 B 0); the header (+0..+75) untouched. Returns mkt_frame's flags (>= 0) or MKT_E_*. */
extern const uint8_t mkt_tmpl[];        /* (the exe's dseg_17A184: 8 position masks + 16 x 8 templates, SM_TMPL_SIZE B) */
#define MKT_GB          2u                  /* (generated players per mkt_names call: the loc .. ent scratch) */
#define MKT_HREC        (SM_SQUAD_CAP - 14u)

static uint32_t mkt_kfnv(const uint8_t *r)  /* a record's identity: FNV-1a of its nationality and its 22-B name */
{
    uint32_t h = (MKT_FNV0 ^ r[0]) * 0x01000193u, i;
    for (i = 3; i < 25; i++)
        h = (h ^ r[i]) * 0x01000193u;
    return h;
}


/* the market club whose home word is h (mkt_home: never MKT_NOHOME here; e: its file code's key index entry), or
   MKT_NOIDX: not one (no clubs of that file, an ordinal past them, the human's club or B team) */
static uint32_t mkt_club_of(const MktCtx *x, uint32_t h, uint32_t e)
{
    uint32_t c, o = MKT_HORD(h);
    if (e == MKT_NOIDX || o < (e >> 16 & 0xFF) || o - (e >> 16 & 0xFF) > e >> 24)
        return MKT_NOIDX;
    c = (e & 0xFFFF) + o - (e >> 16 & 0xFF);
    return c >= x->w.nc || x->w.human == c + 1 || x->w.human2 == c + 1 ? MKT_NOIDX : c;
}

static const uint8_t mkt_role8[8] = { SM_G, SM_D, SM_D, SM_D, SM_M, SM_M, SM_M, SM_A };   /* (+26 bits 5-7, GDDDMMMA) */

static void mkt_sr_of(const uint8_t *t, uint8_t *sr)     /* a record's own slot roles (no name: no player) */
{
    uint32_t s;
    for (s = 0; s < 16; s++)
        sr[s] = t[76 + MKT_PL * s + 3] ? mkt_role8[t[76 + MKT_PL * s + 26] >> 5] : MKT_NOJ;
}

/* ---- the age on screen (backlog-43 row 22, Davide 23/11 option B) -----------------------------------------------
   A record carries its player's birth year: PlayerFile byte 25 (field_19: the game never reads it; blond.py's bits 0-2
   bald / shaved / white) bits 3-7 = born mod 31 + 1, 0 = no age. Stamped wherever h3 knows the pid (mkt_h3_team's
   slots, the fresh sweep's identity clubs, the human's squad by hpid), so the age moves with the record (copies,
   purchases, saves, cache reloads) and is never stale. Shown: 15 + (Y - 15 - born) mod 31, Y = the age's year (AGEING SI:
   start_year + season - 1, sm_market's age_of; NO: start_year, frozen). Never stamped (0: no age, never a guess, MC
   23/11): an age outside 15..44, a 22-character name (r[24] != 0: byte 25 is its NUL), a game-origin player (SM_F_GAME:
   invented data). The 23-B name compares of xtra / xleft / cpurefill compare 22 B (the name) since 43-age. No market
   (no mkt_ctx): no age. */
#define MKT_AGEB    25u
#define MKT_AGE_LO  15
#define MKT_AGE_N   31

__attribute__((noinline)) static int32_t mkt_age_year(const MktCtx *x)
{
    return (int32_t)x->w.start_year + (x->w.ageing == SM_AGEING_SI ? (int32_t)x->w.season - 1 : 0);
}

__attribute__((noinline)) static void mkt_age_stamp(const MktCtx *x, uint8_t *r, uint32_t c, uint32_t j)
{                                       /* (record r <- club c's player j's birth year) */
    const SmPlayer *q = &x->w.pl[x->w.cl[c].players[j]];
    int32_t a = mkt_age_year(x) - (int32_t)q->born;
    if (r[MKT_AGEB - 1])                /* (byte 24 set: a 22-character name, byte 25 its NUL - never touched) */
        return;
    r[MKT_AGEB] = (uint8_t)((r[MKT_AGEB] & 7u) | (!(q->flags & SM_F_GAME) && !(x->bmiss >> j & 1) && a >= MKT_AGE_LO
                                                  && a <= MKT_AGE_LO + MKT_AGE_N - 2 ? (q->born % MKT_AGE_N + 1u) << 3 : 0u));
}

int32_t mkt_age(const uint8_t *r)       /* a record's age, or -1: none */
{
    const MktCtx *x = mkt_ctx;
    uint32_t v = r[MKT_AGEB] >> 3;
    int32_t d;
    if (!x || !v || r[MKT_AGEB - 1])
        return -1;
    d = (mkt_age_year(x) - MKT_AGE_LO - (int32_t)(v - 1u)) % MKT_AGE_N;
    return MKT_AGE_LO + (d < 0 ? d + MKT_AGE_N : d);
}

int mkt_h3_team(uint8_t *t, const uint8_t *sr)
{
    MktCtx *x = mkt_ctx;
    MktCut cut[1];
    uint8_t e4[4], *dst[SM_SQUAD_CAP], *r, *o, cnt[8], face[MKT_GB], g[16];
    uint32_t c, n, j, s, k, b, nb, where, here, got, fl, used[4], done = 0, gp[MKT_GB], ng = 0, nh = 0, h;
    uint16_t gn[MKT_GB];
    const SmClub *cl;
    int rc;
    if (!x || (h = mkt_home(t)) == MKT_NOHOME)  /* (43-mktswap: the occupant's HOME; none - a pool club, not a world */
        return 0;                               /*  team file - is no market club: its own record, untouched) */
    o = (uint8_t *)x->loc;                      /* (loc .. ent: free after the fetch) */
    cut[0] = (MktCut){ MKT_SMW5_HEADER + MKT_FILE_ENTRY * MKT_SLOTS + 4 * x->nc + 4 * MKT_HCODE(h), 4, e4 };
    if ((rc = mkt_head(x, cut, 1)))
        return rc;
    if ((c = mkt_club_of(x, h, mkt_rd32(e4))) == MKT_NOIDX)
        return 0;
    if ((rc = mkt_locs(c, &where, x->hpid)) < 0)
        return rc;
    n = (uint32_t)rc;
    if (where != MKT_HWHERE(h))                 /* (the club map's own place of club c = the home looked up) */
        return MKT_E_SRC;
    here = (where & 0xFFFF0000u) | (where & 0xFFFF) << 5;
    cl = &x->w.cl[c];
    for (j = 0; j < n; j++)
        x->hq[j] = x->w.pl[cl->players[j]].q, x->hrole[j] = x->w.pl[cl->players[j]].role;
    fl = mkt_frame(n, x->hpid, x->loc, x->hq, x->hrole, here, sr, 1, x->hout);
    for (s = 0; s < 16; s++) {                  /* the records the slots hold now: identity + the game's bytes */
        r = t + 76 + MKT_PL * s;
        k = mkt_kfnv(r);
        x->hkeep[s][0] = (uint8_t)k, x->hkeep[s][1] = (uint8_t)(k >> 8), x->hkeep[s][2] = (uint8_t)(k >> 16);
        x->hkeep[s][3] = (uint8_t)(k >> 24), x->hkeep[s][4] = r[2], x->hkeep[s][5] = r[27];
        for (k = 0; k < 5; k++)
            x->hkeep[s][6 + k] = r[33 + k];
        x->hkeep[s][11] = r[3] != 0;
    }
    for (j = 0; j < n; j++)
        dst[j] = 0;
    for (s = 0; s < 16; s++)                    /* the shown real players: straight into their slots */
        if ((j = x->hout[s]) != MKT_NOJ && x->loc[j] != MKT_NOLOC)
            dst[j] = t + 76 + MKT_PL * s;
    for (j = 0; j < n; j++)                     /* the hidden real ones: into hrec (their names, the clash rule) */
        if (x->loc[j] != MKT_NOLOC && !dst[j]) {
            if (nh == MKT_HREC)
                return MKT_E_PID;
            x->hj[nh] = (uint8_t)j;
            dst[j] = x->hrec[nh++];
        }
    if ((rc = mkt_fetch(n, x->hpid, dst, &got)) < 0)
        return rc;
    for (j = 0; j < n; j++)
        if (dst[j] && !(got >> j & 1))
            return MKT_E_SRC;
    for (k = 0; k < 8; k++)
        cnt[k] = 0;
    for (s = 0; s < 16; s++) {                  /* the real ones: skills from q, their positions */
        if ((j = x->hout[s]) == MKT_NOJ || x->loc[j] == MKT_NOLOC)
            continue;
        r = t + 76 + MKT_PL * s;
        if (x->abi->q_skills(x->hq[j], r[26] >> 5, mkt_tmpl, r + 28, r + 28))
            return MKT_E_SRC;
        cnt[r[26] >> 5]++;
        done |= 1u << s;
    }
    for (s = 0; s < 16; s++)                    /* the generated ones, in slot order (g: their slots); a game-origin */
        if ((j = x->hout[s]) != MKT_NOJ && x->loc[j] == MKT_NOLOC) {   /* one (ABI 8): the game's record, skills by q */
            const uint8_t *gr = x->w.pl[cl->players[j]].flags & SM_F_GAME ? x->abi->game_rec(&x->w, x->hpid[j]) : 0;
            if (!gr) {
                g[ng++] = (uint8_t)s;
                continue;
            }
            r = t + 76 + MKT_PL * s;
            for (k = 0; k < MKT_PL; k++)
                r[k] = gr[k];
            if (x->abi->q_skills(x->hq[j], r[26] >> 5, mkt_tmpl, r + 28, r + 28))
                return MKT_E_SRC;
            cnt[r[26] >> 5]++;
            done |= 1u << s;
        }
    for (b = 0; b < ng; b += MKT_GB) {
        nb = ng - b < MKT_GB ? ng - b : MKT_GB;
        for (k = 0; k < nb; k++)
            gp[k] = x->hpid[x->hout[g[b + k]]], gn[k] = x->w.pl[cl->players[x->hout[g[b + k]]]].nat;
        if ((rc = mkt_names(nb, gp, gn, o, face, (MktCut *)(o + MKT_NBYTES * MKT_GB))))
            return rc;
        for (k = 0; k < nb; k++) {
            uint32_t a, q2, m, ss;
            const uint8_t *nm = o;
            s = g[b + k], j = x->hout[s];
            for (a = 0; a < MKT_NCAND; a++) {   /* the first candidate no real player's / placed name */
                nm = o + MKT_NAMEB * (MKT_NCAND * k + a);
                for (ss = 0; ss < 16 && !(done >> ss & 1 && mkt_sname(nm, t + 76 + MKT_PL * ss + 3)); ss++)
                    ;
                for (m = 0; ss == 16 && m < nh && !mkt_sname(nm, x->hrec[m] + 3); m++)
                    ;
                if (ss == 16 && m == nh)
                    break;
            }
            if (a == MKT_NCAND)
                nm = o + MKT_NAMEB * MKT_NCAND * k;
            r = t + 76 + MKT_PL * s;
            for (m = 0; m < MKT_PL; m++)
                r[m] = 0;
            for (m = 0; m < MKT_NAMEB; m++)
                r[3 + m] = nm[m];
            r[0] = (uint8_t)gn[k];
            q2 = (uint32_t)x->abi->gen_pos(x->hrole[j], gp[k], cnt);
            if (q2 > 7)
                return MKT_E_SRC;
            cnt[q2]++;
            r[26] = (uint8_t)(q2 << 5 | face[k] << 3);
            if (x->abi->q_skills(x->hq[j], (uint8_t)q2, mkt_tmpl, 0, r + 28))
                return MKT_E_SRC;
            done |= 1u << s;
        }
    }
    for (k = 0; k < 4; k++)
        used[k] = 0;
    for (s = 0; s < 16; s++) {                  /* the same player: the game's bytes; a held slot: its number */
        r = t + 76 + MKT_PL * s;
        if (x->hout[s] == MKT_NOJ) {            /* (an empty slot: blanked - its record may be a leaver, MC 15/11) */
            for (k = 0; k < MKT_PL; k++)
                r[k] = 0;
        } else if (done >> s & 1) {
            if (mkt_kfnv(r) == mkt_rd32(x->hkeep[s])) {
                r[27] = x->hkeep[s][5];
                for (k = 0; k < 5; k++)
                    r[33 + k] = x->hkeep[s][6 + k];
            }
            if (!x->hkeep[s][11])
                continue;
            r[2] = x->hkeep[s][4];
        }
        used[r[2] >> 5 & 3] |= 1u << (r[2] & 31);
    }
    for (s = 0; s < 16; s++)                    /* a slot that held none: 1 for a goalkeeper, else 12 .. 99, 2 .. 11 */
        if (done >> s & 1 && !x->hkeep[s][11]) {
            r = t + 76 + MKT_PL * s;
            k = !(r[26] >> 5) && !(used[0] >> 1 & 1) ? 1 : 12;
            while (k != 1 && used[k >> 5] >> (k & 31) & 1)
                k = k == 99 ? 2 : k + 1;        /* (16 slots: a free one always exists) */
            r[2] = (uint8_t)k;
            used[k >> 5] |= 1u << (k & 31);
        }
    for (s = 0; s < 16; s++)                    /* the age on screen: every held slot's birth year */
        if ((j = x->hout[s]) != MKT_NOJ)
            mkt_age_stamp(x, t + 76 + MKT_PL * s, c, j);
    x->xn = (uint8_t)nh;                        /* (mkt_h3_xtra: the hidden real ones, in x->hrec / x->hj) */
    return (int)fl;
}


/* ---- part 4: H3-cache, the sweep of the career's team caches (MC 16/11) -------------------------------------------
   In a career every CPU club's squad comes from its cache (breakpoint run 16/11: GetTeamPointer 8195 calls, its file
   path 2, both before the market starts), so after the host writes SmWorld the cached copies are rewritten here:
   mkt_sweep(rec, n, ct, fresh) over n records (careerworld's cache selTeamsPtr[0..g_numSelectedTeams) + currentTeam).
   Skipped: a record that is not a market club, the human's club or B team (w.human / human2), and any record with
   careerTeam's team word (ct). The rest:
   1. their key index entries in one SMW5 head pass, then every pid's PIDMAP loc in ONE PIDMAP pass (the scratch:
      the engine arena's free tail - the sweep runs between engine calls and calls only q_skills / gen_pos, which take
      no arena, so that tail is free at every sweep point; zeroed after). No room there, or the test switch
      mkt_sweep_one: the per-club path, each club's own mkt_locs pass (the same locs: the same result);
   2. fresh (a NEW CAREER start: the cache holds the shipped records, q as shipped): a club whose players are exactly
      its shipped ones, each in the shipped slot he fills, is the identity - skipped, no file read;
   3. every other: mkt_h3_team(t, sr), sr = the shipped record's slot roles (fresh: the record's own; else read from
      the club's own team file, 32 one-byte cuts).
   x->only (the BUY / SALE hooks, part 6): a team word + 1 - only that club's cached copies, the rest untouched.
   No Rand, no ticks. Returns the clubs rewritten, or the first MKT_E_* (swrc). */
#if defined(MKT_H4) || !defined(MKT_SITES)
__attribute__((section(".data"))) uint32_t mkt_sweep_one = 0;  /* (test switch, MC 16/11: force the per-club path) */
#define MKT_SWEEP_ONE mkt_sweep_one
#else
#define MKT_SWEEP_ONE 0u
#endif

__attribute__((noinline)) static int mkt_sr_file(MktCtx *x, const uint8_t *t, uint8_t *sr)  /* the shipped record's slot roles, from its file */
{
    MktCut cut[32];
    uint8_t b[32];
    uint32_t s, h = mkt_home(t), o = 2u + MKT_TEAM * MKT_HORD(h) + 76u;   /* (43-mktswap: the occupant's shipped */
    int rc;                                                                 /*  record = its HOME place) */
    if (h == MKT_NOHOME)
        return MKT_E_SRC;               /* (never: every caller has a market club, whose home is mapped) */
    cut[0] = (MktCut){ MKT_SMW5_HEADER + MKT_FILE_ENTRY * (1u + MKT_HCODE(h)), MKT_FILE_ENTRY, x->ent[1] };
    if ((rc = mkt_head(x, cut, 1)))
        return rc;
    for (s = 0; s < 16; s++) {
        cut[2 * s] = (MktCut){ o + MKT_PL * s + 3, 1, b + 2 * s };
        cut[2 * s + 1] = (MktCut){ o + MKT_PL * s + 26, 1, b + 2 * s + 1 };
    }
    if ((rc = mkt_file_ok(x->ent[1], x->win, cut, 32)))
        return rc;
    for (s = 0; s < 16; s++)
        sr[s] = b[2 * s] ? mkt_role8[b[2 * s + 1] >> 5] : MKT_NOJ;
    return 0;
}

__attribute__((noinline)) static void mkt_age_ident(const MktCtx *x, uint8_t *t, uint32_t c, const uint32_t *lp)
{
    uint32_t j;
    for (j = 0; j < x->w.cl[c].n; j++)
        if ((lp[j] & 31) < 16)
            mkt_age_stamp(x, t + 76 + MKT_PL * (lp[j] & 31), c, j);
}

static int mkt_ident(uint32_t n, const uint32_t *lp, uint32_t here, const uint8_t *sr)
{
    uint32_t j, m = 0, s;
    for (j = 0; j < n; j++) {               /* (every player shipped here: in a slot the record fills, once, or in */
        s = lp[j] & 31;                     /*  the club's own XTRA block, 16.., hidden as shipped) */
        if (lp[j] == MKT_NOLOC || (lp[j] & ~31u) != here || (s < 16 && (sr[s] == MKT_NOJ || m >> s & 1)))
            return 0;
        m |= s < 16 ? 1u << s : 0;
    }
    for (s = 0; s < 16; s++)                /* (and every slot it fills taken) */
        if ((sr[s] != MKT_NOJ) != (m >> s & 1))
            return 0;
    return 1;
}

#define MKT_XENT (4u + MKT_XN * MKT_PL)       /* (xtra.py's XTRA block cache: NC 4 entries of dw team, db players, db */
#define MKT_XNC 4u                              /*  valid, the block - xt_block) */

#ifdef MKT_SITES
#define MKT_XENT (4u + MKT_XN * MKT_PL)       /* (xtra.py's XTRA block cache xcache: NC 4 entries of dw team, db players, */
extern uint8_t MKT_XCACHE[];                    /*  db valid, the block - xt_block) */
#endif

int mkt_sweep(uint8_t *const *rec, uint32_t n, const uint8_t *ct, uint32_t fresh)
{
    MktCtx *x = mkt_ctx;
    uint8_t *z, sr[16], *t;
    uint32_t *E, *K, *L = 0, k, j, c, m, tot = 0, npid = 0, one = MKT_SWEEP_ONE, done = 0, here, where, nz;
    MktCut *cut;
    const SmClub *cl;
    int rc = 0;
    if (!x)
        return 0;
    x->swruns++;
#ifdef MKT_SITES
    for (t = MKT_XCACHE; t < MKT_XCACHE + 4 * MKT_XENT; t += MKT_XENT)   /* the cached XTRA blocks (x->only: that club's): */
        if (t[3] && (!x->only || (t[0] | (uint32_t)t[1] << 8) == x->only - 1))  /*  valid 1, mkt_h3_xtra at the next */
            t[3] = 1;                                                   /*  xt_block (MC 21/11 item 3) */
#endif
    if (n > MKT_SW_MAX)
        n = MKT_SW_MAX;
    z = x->a.base + ((x->a.used + 15) & ~15u);
    nz = x->a.size - (uint32_t)(z - x->a.base);    /* (no wrap: mkt_start keeps a.size a multiple of 16) */
    if (nz < n * (8 + sizeof(MktCut)))
        return x->swrc = MKT_E_ROOM;        /* (never: the arena keeps >= SM_ARENA_MAX - its live part) */
    E = (uint32_t *)z, K = E + n, cut = (MktCut *)(K + n);
    for (k = m = 0; k < n; k++) {           /* 1. the key index entries, by each occupant's HOME (43-mktswap: */
        E[k] = MKT_NOIDX;                   /*  MKT_NOHOME - a pool club, no world file - no entry, no club; */
        K[k] = mkt_home(rec[k]);            /*  K holds the home until the club is known) */
        if (K[k] != MKT_NOHOME && !(rec[k][0] == ct[0] && rec[k][1] == ct[1])
            && (!x->only || (rec[k][0] | (uint32_t)rec[k][1] << 8) == x->only - 1))
            cut[m++] = (MktCut){ MKT_SMW5_HEADER + MKT_FILE_ENTRY * MKT_SLOTS + 4 * x->nc + 4 * MKT_HCODE(K[k]), 4,
                                 (uint8_t *)&E[k] };
    }
    if (m && (rc = mkt_head(x, cut, m)))
        goto out;
    for (k = 0; k < n; k++) {
        E[k] = K[k] == MKT_NOHOME ? MKT_NOIDX : mkt_club_of(x, K[k], E[k]);
        K[k] = tot;
        if (E[k] != MKT_NOIDX)
            tot += x->w.cl[E[k]].n;
    }
    nz -= n * 8;
    if (!one && nz >= (tot + 1) * sizeof(MktCut) + 4 * tot) {   /* the locs of all in one PIDMAP pass */
        L = (uint32_t *)(cut + tot + 1);
        cut[0] = (MktCut){ SM_PIDMAP_O_NPID, 4, (uint8_t *)&npid };
        for (k = 0; k < n; k++)
            if ((c = E[k]) != MKT_NOIDX)
                for (cl = &x->w.cl[c], j = 0; j < cl->n; j++) {
                    L[K[k] + j] = MKT_NOLOC;
                    cut[1 + K[k] + j] = (MktCut){ SM_PIDMAP_HEADER + SM_PIDMAP_LOC * x->w.pl[cl->players[j]].pid,
                                                             SM_PIDMAP_LOC, (uint8_t *)&L[K[k] + j] };
                }
        if ((rc = mkt_file_ok(x->ent[0], x->win, cut, 1 + tot)))
            goto out;
        for (k = 0; k < n; k++)
            if ((c = E[k]) != MKT_NOIDX)
                for (cl = &x->w.cl[c], j = 0; j < cl->n; j++)
                    if (x->w.pl[cl->players[j]].pid >= npid)
                        L[K[k] + j] = MKT_NOLOC;
    } else
        one = 1;
    x->swone += one;
    for (k = 0; k < n; k++) {               /* 2-3. per club */
        if ((c = E[k]) == MKT_NOIDX)
            continue;
        t = rec[k];
        here = MKT_HHERE(mkt_home(t));      /* (E[k] a club: its mapped home) */
        if (fresh) {
            const uint32_t *lp = L ? L + K[k] : x->loc;
            if (L)
                x->bmiss = mkt_loc_take(L + K[k], x->w.cl[c].n);
            if (!L && (rc = mkt_locs(c, &where, x->hpid)) < 0)
                goto out;
            mkt_sr_of(t, sr);
            if (mkt_ident(x->w.cl[c].n, lp, here, sr)) {
                mkt_age_ident(x, t, c, lp);   /* (the age on screen: the shipped slots' stamps) */
                x->swskip++;
                continue;
            }
        } else if ((rc = mkt_sr_file(x, t, sr)))
            goto out;
        if ((rc = mkt_h3_team(t, sr)) < 0)
            goto out;
        done++;
    }
    x->swdone += done;
    rc = (int)done;
out:
    for (t = z; t < (L ? (uint8_t *)(L + tot) : (uint8_t *)(cut + n)); t++)
        *t = 0;                             /* (the scratch zeroed after, MC 16/11: E, K, the cuts, the locs) */
    if (rc < 0)
        x->swrc = rc;
    return rc;
}

/* ---- part 5: the job change (h1 + H3-job, MC 16/11) -----------------------------------------------------------
   cseg_942F2 (ContinueCareerNextSeason's new job): `call cseg_5A6A1` (the old club's squad written back into its
   record, skipped for the national selector) then `jmp cseg_5DB56` (the new club loaded: its caches rebuilt, careerTeam
   = its record + XTRA). h1 = mkt_job_begin(careerTeam, the old club's team word) before the write-back: the human's
   own transfers into SmWorld first (MC Q1: the real transfers win), then mkt_job / mkt_job_team (h2 keeps the old
   club's 16 out of careerForeignMarketPlayers). H3-job = mkt_job_end(careerTeam) after cseg_5DB56: the new club is the
   human (SMW5's club map; none = 0, the market stays on, MC Q3; human2 stays 0 in 4.3, Q2), its hpid, then the cache
   swept (the old club now a CPU club: its SmWorld squad), dirty around it. During cseg_5DB56 the old club is still
   the human: H3-file rewrites the new club's record from SmWorld before careerTeam is copied from it. */
static uint32_t mkt_club_any(const uint8_t *t)   /* careerTeam's club in SMW5's map (+ 1), 0: not a market club */
{                                               /* (43-mktswap: by the occupant's HOME; MKT_NOHOME: 0, no read) */
    MktCtx *x = mkt_ctx;
    uint32_t e = MKT_NOIDX, c, h = mkt_home(t), o = MKT_HORD(h);
    MktCut cut = { MKT_SMW5_HEADER + MKT_FILE_ENTRY * MKT_SLOTS + 4 * x->nc + 4 * MKT_HCODE(h), 4, (uint8_t *)&e };
    if (h == MKT_NOHOME || mkt_head(x, &cut, 1) || e == MKT_NOIDX
        || o < (e >> 16 & 0xFF) || o - (e >> 16 & 0xFF) > e >> 24)
        return 0;
    c = (e & 0xFFFF) + o - (e >> 16 & 0xFF);
    return c < x->w.nc ? c + 1 : 0;
}

/* MKT_F_HX (MC 22/11, the wage after a reload): SmPlayer.flags' host bit (swosmarket.h SM_F_HOST: the engine never sets,
   clears or reads it; NAME.MKT keeps it, per career) = an extra of the human's club - a player mkt_job_end found in
   careerTeam 16.. right after the job change's load (xtra_load: the block mkt_h3_xjob rewrote). Set only there, after
   clearing it on every player of the world (no stale bit, on the old club, the new one or anywhere); cleared on every
   move out of the human's club the hooks note (the sale, h1's release). mkt_h3_xwage rebuilds xtra_wage's block from it. */
__attribute__((section(".data"))) static uint8_t mkt_fl0 = 0;   /* (mkt_pfl's answer for a pid not in SmWorld) */

static uint8_t *mkt_pfl(MktCtx *x, uint32_t pid)    /* player pid's SmPlayer.flags (pl[] in ascending pid order) */
{
    uint32_t lo = 0, hi = x->w.np, m;
    while (lo < hi)
        if (x->w.pl[m = (lo + hi) / 2].pid < pid)
            lo = m + 1;
        else
            hi = m;
    return lo < x->w.np && x->w.pl[lo].pid == pid ? &x->w.pl[lo].flags : (mkt_fl0 = 0, &mkt_fl0);
}

int mkt_job_begin(const uint8_t *ct, uint32_t team)
{
    MktCtx *x = mkt_ctx;
    int r = 0;
    if (!x)
        return 0;
    mkt_item.dirty = 1;                 /* (a SmWorld write: the human's transfers) */
    r = mkt_hmatch(ct, 1);              /* (the reconciliation; the buy / sale hooks: backlog-43 BLOCKER) */
    mkt_job = x->w.human;
    mkt_job_team = team & 0xFFFF;
    x->jobon = 1;                       /* (mkt_h3_xjob: cseg_5DB56's XTRA block, this job change only) */
#ifdef MKT_RED_JOBRC
    x->jobrc = r;                       /* (red twin: the match count lands in jobrc, as before MC 22/11) */
#else
    x->jobrc = r < 0 ? r : 0;           /* (MC 22/11: the header is the contract - an error or 0, never the match count) */
#endif
    return r;
}

int mkt_job_end(const uint8_t *ct)
{
    MktCtx *x = mkt_ctx;
    uint32_t s;
    int r;
    if (!x)
        return 0;
    x->w.human = (uint16_t)mkt_club_any(ct);
    mkt_item.dirty = 1;
    if ((r = mkt_hpid(ct)) >= 0) {
#ifndef MKT_RED_HXCLR
        for (s = 0; s < x->w.np; s++)   /* (MC 22/11: no stale extra bit anywhere, then the job's extras) */
            x->w.pl[s].flags &= (uint8_t)~MKT_F_HX;
#endif
        for (s = 16; x->w.human && s < SM_MKT_HPID; s++)
            if (x->h.hpid[s] != SM_PID_NONE)
                *mkt_pfl(x, x->h.hpid[s]) |= MKT_F_HX;
        MKT_TICK(8);
        r = mkt_h3_sweep(0);
        MKT_TICK(9);
#ifndef MKT_RED_JOBW1                   /* (red twin: the job end without the W1 rewrite, MC 29/11 J1) */
        if (r >= 0) {                   /* (J1: the old club's W1 copies from SmWorld, a one-club sweep - mkt_job_team = */
            x->only = mkt_job_team + 1; /*  the career club's word at the begin, now a CPU club with the squad the */
            r = mkt_h3_sweep_w1(0);     /*  human left; the new club is the human's: skipped) */
            x->only = 0;
        }
#endif
        MKT_TICK(10);
        if (r >= 0)
            mkt_item.dirty = 0;
    }
    mkt_job = mkt_job_team = 0;
    x->jobon = 0;
    x->jobs++;
    if (r < 0)
        x->jobrc = r;
    return r;
}

/* ---- part 6: the human's own transfers (the BUY / SALE hooks; design: Fable 16/11, MC: as written) ------------------
   Every transfer of the human's club is noted in SmWorld when it happens (sm_note_move: the human always wins), so the
   CPU market never sells a player the human owns again and a job change leaves the old club with the squad the human
   built (h1's reconciliation stays as the net under it: old .MKT saves, a note the engine refused).
   - mkt_buy(careerTeam, the seller's slot record, the seller's team word, its slot, price): cseg_56379's tail (the
     SOLD_SITE chain's first link, BEFORE cseg_56615 overwrites the seller's record with the replacement). The seller a
     market club c: the player = c's SmWorld player whose shipped record has the record's nationality + name (mkt_who:
     mkt_records - team record and XTRA alike); none (a generated player): the frame's slot (mkt_locs' locs, the
     shipped roles, mkt_frame - valid because every SmWorld write is swept into the caches before any menu), only a
     player with no PIDMAP loc. No pid: nothing noted, hpid untouched (hmiss; never guessed). Else sm_note_move(pid,
     the human club - SM_FA when the human's club is outside the map -, price, from_seen = c) and careerTeam's slot
     with the record's identity (mkt_kfnv; a slot without a pid first) gets hpid = pid. Slot < 16: the replacement
     pending (touch, tkey) for mkt_buy_end.
   - mkt_buy_end(the seller's slot record after the game's tail): MC 20/11 ruling 4, ONE rule - the game decides, the
     market records. The slot holds what the game put there and the hook keeps it (the seller is NEVER rewritten from
     SmWorld here): a seller's own SmWorld player (4.0.6 cpurefill FROM SQUAD: one of his XTRA players, mkt_who's
     (nat, name) match) - already the seller's, nothing to write (sm_note_move refuses from_seen == to), hown; else the
     invented player (cseg_56615, the default) - sm_note_new at the seller with the game's record: nat +0, role from
     +26 bits 5-7, q16 = min(SM_Q_MAX16, value +32 x 16) - the rule the world's shipped players got their q by
     (oracle_i: price x Q16) -, born MKT_BORN_MISSING + season - 1 (the age a shipped player with no birth year has),
     hnew - through sm_note_game (ABI 8, MC 20/11 a: a player the GAME created at a CPU club, no w.human2 swap): he is
     game-origin, the engine keeps the game's record and every later sweep shows it (part 3). A
     purchase from an XTRA slot (>= 16) gets no replacement from the game: nothing pending. MKT0.dirty is put back to
     what it was: the caches already show the game's bytes, no sweep is owed (a load sweeping here would differ from
     the same career not saved).
   - mkt_sale(careerTeam, buyer, slot, price): the sale's last step (cseg_56129's `call cseg_52EA6`: the buyer's word,
     our slot; the record still in careerTeam) or - buyer MKT_NOKEY - any removal (cseg_52EA6's entry: free transfers,
     leavers, a B-team player sent back). The player = the human club's SmWorld player with the slot record's identity,
     else hpid[slot] when that pid is a player of the club with no shipped record (a generated one bought earlier); a
     stale hpid (slot reuse, an old save) never decides. hpid[slot] is cleared in every case. The buyer a market club
     (MC 20/11 c, the BUY's rule): its slots stay as cseg_56129 left them (our player over its weakest same-position
     one; no rewrite from SmWorld, MKT0.dirty put back), the player the game overwrote is noted GONE (mkt_gone by
     identity, then sm_note_gone: out of the world, no club, no free agent - hgone; none resolved: hgmiss), then
     sm_note_move to it (full - 30 players: to the free agents); else SM_FA.
   - mkt_callup(careerTeam, the B record's slot record, the B team's word, slot): a B-team call-up is the same resolver
     from human2 (price 0, never the frame). human2 is 0 in 4.3 (MC 16/11 Q2): 0, nothing touched - bt_add has no site.
   Every player's identity: his shipped record, or a game-origin player's stored one (mkt_records gives both).
   Market off (no ctx), not a market club, any MKT_E_*: the game's path as it was (the hooks only read and note).
   price (MC 21/11): a deal's main leg only - mkt_deal at the deal's entry (cseg_592D5: the human buys, MKT_DBUY;
   cseg_55F53: a CPU club's offer accepted, MKT_DSALE) records the direction, [dseg_17A6CE] and offerAmount (the
   game's unit, no conversion); mkt_leg gives offerAmount to the first leg of that direction whose slot is
   [dseg_17A6CE] (a BUY in a purchase, a SALE in a sale: the part-exchange players are the other kind, or the second
   player at another slot) and 0 to every other leg; mkt_deal(0) at the deal's return. Anything outside a deal (free
   transfers, removals): 0. Counters: hbuy / hsell (notes done), hmiss, trrc, hdir0. */
static uint32_t *mkt_tail(MktCtx *x)    /* the resolver's scratch (pids + records): the arena's free tail, as hpid's */
{
    uint32_t *pid = (uint32_t *)(x->a.base + ((x->a.used + 15) & ~15u));
    return x->a.size - (uint32_t)((uint8_t *)pid - x->a.base) < (4u + MKT_PL) * SM_SQUAD_CAP ? 0 : pid;  /* (no wrap: */
                                                                                /*  a.size % 16 == 0, mkt_start) */
}

/* mkt_h3_xtra(e) (MC 21/11 item 3: an XTRA player SmWorld moved away must not show twice): e = an XTRA block cache entry
   (xtra.py's xcache: dw team word, db players, db valid, MKT_XN x 38 B as xtra_readto + the sold blanks left it). A market
   club (mkt_h3_team's rule): the block rewritten from SmWorld - the club's hidden real players (mkt_frame's, on the
   shipped slot roles: the 16 it shows are the team record's) in arrival order, skills by q, the rest blanked; players =
   the named ones, valid = 2 (rewritten: xt_block's own miss sets 1). Else e untouched. The scratch team record (684 B: the
   frame needs only its team word): the arena's free tail, zeroed after. Called by xt_block (exe: mkt_xtb_s, on an
   entry with valid 1 - a miss, or a sweep's mkt_xinv); the host calls it directly. Returns mkt_h3_team's or MKT_E_*. */
static int mkt_xrw(uint32_t word, uint8_t *blk, uint32_t *n)  /* the block blk (MKT_XN x 38 B) of club `word` rewritten */
{                                       /* from SmWorld (mkt_h3_xtra's rule); *n = its players, or 0xFF: not rewritten */
    MktCtx *x = mkt_ctx;
    uint8_t sr[16], *t;
    uint32_t i;
    int rc = 0;
    *n = 0xFF;
    if (!x || (word & 0xFF) < 101 || (word & 0xFF) >= 101 + MKT_NCODE || !(t = (uint8_t *)mkt_tail(x)))
        return 0;
    t[0] = (uint8_t)word, t[1] = (uint8_t)(word >> 8);
    x->xn = 0xFF;
    if (!(rc = mkt_sr_file(x, t, sr)) && (rc = mkt_h3_team(t, sr)) >= 0 && x->xn != 0xFF) {
        uint8_t *r;
        uint32_t s, same;
        for (s = 0, r = blk; s < MKT_XN; s++, r += MKT_PL) {    /* the hidden real ones, arrival order; the same */
            same = s < x->xn && r[3] && mkt_same(r, x->hrec[s]);  /* player keeps +27, +33..+37; the rest blanked */
            for (i = 0; i < MKT_PL; i++)
                if (!same || (i != 27 && i < 33))
                    r[i] = s < x->xn ? x->hrec[s][i] : 0;
            if (s < x->xn && x->abi->q_skills(x->hq[x->hj[s]], r[26] >> 5, mkt_tmpl, r + 28, r + 28)) {
                rc = MKT_E_SRC;
                break;
            }
        }
        *n = x->xn < MKT_XN ? x->xn : MKT_XN;
    }
    for (i = 0; i < MKT_TEAM; i++)
        t[i] = 0;
    return rc;
}

int mkt_h3_xtra(uint8_t *e)
{
#ifdef MKT_RED_XTRA
    (void)e;
    return 0;
#else
    uint32_t n = 0xFF;
    int rc = mkt_xrw(e[0] | (uint32_t)e[1] << 8, e + 4, &n);
    if (n != 0xFF)
        e[2] = (uint8_t)n, e[3] = 2, mkt_ctx->xdone++;
    return rc;
#endif
}

/* mkt_h3_xjob(blk, ct, n) (MC 21/11 item 3, the job path; Regia 21/11): at a job change cseg_5DB56 -> xtra.py's xtra_load
   loads the new club's XTRA block (xleft's xl_read: the XTRA file's block, its XS / XL departures and the names already
   in careerTeam 0..15 out, compacted; n = the players kept) into xblock, then careerTeam slots 16... A player SmWorld
   moved away from that club would come back with it (twice). So, during a job change only (mkt_job_begin ..
   mkt_job_end; a new career is untouched) and for a market club: blk rewritten as mkt_h3_xtra rewrites a cache entry -
   the club's hidden real players in SmWorld (during cseg_5DB56 the club is still a CPU club; H3-file has already written
   its record = careerTeam 0..15 from SmWorld), the names already in careerTeam 0..15 out again, compacted, the rest
   zeroed. Returns the players in blk (xtra_load's count, and xtra.py's xcount for the wage check), n when untouched. */
uint32_t mkt_h3_xjob(uint8_t *blk, const uint8_t *ct, uint32_t n)
{
    MktCtx *x = mkt_ctx;
    uint32_t m, s, k, i;
    uint8_t *r;
    int rc;
#ifdef MKT_RED_XJOB
    if (x)
        return n;
#endif
    if (!x || !x->jobon)
        return n;
    if ((rc = mkt_xrw(ct[0] | (uint32_t)ct[1] << 8, blk, &m)) < 0)
        x->jobrc = rc;                  /* (a skill error mid-block: the block as far as rewritten, as mkt_h3_xtra) */
    if (m == 0xFF)
        return n;                       /* (not a market club, or nothing read: xl_read's block as it is) */
    for (s = k = 0, r = blk; s < MKT_XN; s++, r += MKT_PL) {
        for (i = 0; r[3] && i < 16 && !(ct[76 + MKT_PL * i + 3] && mkt_same(r, ct + 76 + MKT_PL * i)); i++)
            ;
        if (!r[3] || i < 16) {
            x->xdup += r[3] != 0;       /* (MC 21/11: a name already in 0..15 - never expected; the gates assert 0) */
            continue;
        }
        if (k != s)
            for (i = 0; i < MKT_PL; i++)
                blk[MKT_PL * k + i] = r[i];
        k++;
    }
    for (i = MKT_PL * k; i < MKT_PL * MKT_XN; i++)
        blk[i] = 0;
    x->xjob++;
    return k;
}

/* mkt_h3_xwage(blk, ct, n) (MC 22/11, the wage after a .CAR reload): xtra_wage (cseg_5E345's "a name of the managed club's
   XTRA block": 66%) re-reads its block from the XTRA file (xtra_read: blk = xblock, n players) when its cache is another
   club's or world's - after a load (mkt_loaded drops it). careerTeam ct's players whose hpid is flagged MKT_F_HX (a job
   change loaded them): blk = their records in slot order, the rest zeroed; returns their count. None flagged (a new
   career, no job yet: the file's block is what xtra_load loaded), no market: blk, n as they are. Exe: mkt_xwr_s chained
   on xtra_wage's `call xtra_read` (ct = careerTeam). */
uint32_t mkt_h3_xwage(uint8_t *blk, const uint8_t *ct, uint32_t n)
{
    MktCtx *x = mkt_ctx;
    uint32_t s, k = 0, i;
#ifdef MKT_RED_XWAGE
    if (x)
        return n;
#endif
    for (s = 0; x && x->w.human && s < SM_MKT_HPID && k < MKT_XN; s++)
        if (x->h.hpid[s] != SM_PID_NONE && *mkt_pfl(x, x->h.hpid[s]) & MKT_F_HX) {
            for (i = 0; i < MKT_PL; i++)
                blk[MKT_PL * k + i] = ct[76 + MKT_PL * s + i];
            k++;
        }
    if (!k)
        return n;
    for (i = MKT_PL * k; i < MKT_PL * MKT_XN; i++)
        blk[i] = 0;
    x->xwage++;
    return k;
}

/* club c's player a record r shows: *out = his pid, or SM_PID_NONE. fs < 16: the frame's slot fs as the fallback (t2:
   the club's team word, for the shipped roles); hint: a pid taken when it is a player of the club with no shipped
   record. Returns 0 or MKT_E_* */
static int mkt_who(MktCtx *x, uint32_t c, const uint8_t *r, uint32_t hint, uint32_t fs, const uint8_t *t2, uint32_t *out)
{
    uint32_t *pid = mkt_tail(x), n, j, where, got;
    uint8_t *rec, *z, sr[16];
    int e;
    *out = SM_PID_NONE;
    if (!pid)
        return MKT_E_ROOM;
    rec = (uint8_t *)(pid + SM_SQUAD_CAP);
    e = mkt_records(c, &where, pid, rec, &got);
    n = e > 0 ? (uint32_t)e : 0;
    for (j = 0; j < n && !(got >> j & 1 && mkt_same(r, rec + MKT_PL * j)); j++)
        ;
    if (j < n)
        *out = pid[j];
    else if (e >= 0 && fs < 16 && !(e = mkt_sr_file(x, t2, sr))) {
        for (j = 0; j < n; j++)
            x->hq[j] = x->w.pl[x->w.cl[c].players[j]].q, x->hrole[j] = x->w.pl[x->w.cl[c].players[j]].role;
        mkt_frame(n, pid, x->loc, x->hq, x->hrole, (where & 0xFFFF0000u) | (where & 0xFFFF) << 5, sr, 1, x->hout);
        if ((j = x->hout[fs]) != MKT_NOJ && x->loc[j] == MKT_NOLOC && !(got >> j & 1))
            *out = pid[j];                  /* (a generated player: no identity of his own; a game-origin one has) */
    }
    for (j = 0; e >= 0 && *out == SM_PID_NONE && hint != SM_PID_NONE && j < n; j++)
        if (pid[j] == hint && !(got >> j & 1))
            *out = hint;
    for (z = (uint8_t *)pid, j = 0; j < (4u + MKT_PL) * SM_SQUAD_CAP; j++)
        z[j] = 0;
    return e < 0 ? e : 0;
}

#if defined(MKT_RED_BUY) || defined(MKT_RED_SALE)   /* (the red twins only: the game's bytes are never rewritten) */
static int mkt_only(MktCtx *x, uint32_t word, uint32_t d0)   /* one club's cached copies rewritten; then dirty = d0 */
{
    int r;
    x->only = (word & 0xFFFF) + 1;
    r = mkt_h3_sweep(0);
    x->only = 0;
    if (r >= 0)
        mkt_item.dirty = (uint8_t)d0;
    return r;
}
#endif

#define MKT_BORN_MISSING 1999u         /* (tools/cpumarket/rules.py BORN_MISSING: a shipped player with no birth year) */
#if defined(MKT_RED_BUY) && defined(MKT_SITES)
#error "MKT_RED_BUY: the host tests' red twin of 088157a (the seller rewritten from SmWorld), never in an exe"
#endif
#if defined(MKT_RED_GAME) && defined(MKT_SITES)
#error "MKT_RED_GAME: the host tests' red twin of e65aae3 (the invented player via w.human2 + sm_note_new), never in an exe"
#endif
#if defined(MKT_RED_SALE) && defined(MKT_SITES)
#error "MKT_RED_SALE: the host tests' red twin of e65aae3's SALE (the buyer rewritten from SmWorld), never in an exe"
#endif
#if defined(MKT_RED_GFULL) && defined(MKT_SITES)
#error "MKT_RED_GFULL: the host tests' red twin of f1d9d3a's full store (a plain generated player), never in an exe"
#endif
#if defined(MKT_RED_XTRA) && defined(MKT_SITES)
#error "MKT_RED_XTRA: the host tests' red twin of the XTRA block rewrite (blocks left as the XTRA file has them), never in an exe"
#endif
#if defined(MKT_RED_XJOB) && defined(MKT_SITES)
#error "MKT_RED_XJOB: the host tests' red twin of the job change's XTRA block rewrite (xblock left as xl_read has it), never in an exe"
#endif
#if (defined(MKT_RED_HXCLR) || defined(MKT_RED_XWAGE)) && defined(MKT_SITES)
#error "MKT_RED_HXCLR / MKT_RED_XWAGE: the host tests' red twins of the extras' bit clears / xtra_wage's rebuild, never in an exe"
#endif
#if defined(MKT_RED_JOBRC) && defined(MKT_SITES)
#error "MKT_RED_JOBRC: the host test's red twin of jobrc's contract, never in an exe"
#endif
#if defined(MKT_RED_DIR) && defined(MKT_SITES)
#error "MKT_RED_DIR: the host tests' red twin of the main leg by slot alone (no direction), never in an exe"
#endif
#if defined(MKT_RED_PICK) && defined(MKT_SITES)
#error "MKT_RED_PICK: the host tests' red twin of 8b03902's SALE (the overwritten player guessed by the frame), never in an exe"
#endif

static int mkt_take(const uint8_t *ct, const uint8_t *sr, uint32_t team, uint32_t slot, int32_t price, uint32_t b)
{
    MktCtx *x = mkt_ctx;
    uint8_t t2[2] = { (uint8_t)team, (uint8_t)(team >> 8) };
    uint32_t c, pid, s, k, at = SM_MKT_HPID, d0;
    int e;
    if (!x)
        return 0;
    x->touch = 0;
    if (!sr || !sr[3] || !(c = mkt_club_any(t2)) || c == x->w.human || (c == x->w.human2) != b)
        return 0;
    if ((e = mkt_who(x, c - 1, sr, SM_PID_NONE, b ? 16 : slot, t2, &pid)) < 0)
        return x->trrc = e;
    if (pid == SM_PID_NONE) {
        x->hmiss++;
        return 0;
    }
    d0 = mkt_item.dirty;
    mkt_item.dirty = 1;                 /* (a SmWorld write) */
    if ((e = x->abi->note_move(&x->w, pid, x->w.human ? (int32_t)x->w.human - 1 : SM_FA, x->w.human ? price : 0,
                               (int32_t)c - 1, 0))) {
        mkt_item.dirty = (uint8_t)d0;
        x->trrc = e;
        return MKT_E_INIT;
    }
    x->hbuy++;
    mkt_h3_forget(x);
    if (b || slot >= 16)                /* (the B team's record is never the market's; an XTRA slot gets no */
        mkt_item.dirty = (uint8_t)d0;   /*  replacement from the game) */
    else
        x->touch = ((team & 0xFFFF) + 1) | d0 << 17 | slot << 18, x->tkey = mkt_kfnv(sr);
    for (k = mkt_kfnv(sr), s = 0; x->w.human && s < SM_MKT_HPID; s++)
        if (ct[76u + MKT_PL * s + 3] && mkt_kfnv(ct + 76u + MKT_PL * s) == k
            && (at == SM_MKT_HPID || (x->h.hpid[at] != SM_PID_NONE && x->h.hpid[s] == SM_PID_NONE)))
            at = s;
    if (at < SM_MKT_HPID)
        x->h.hpid[at] = pid;
    return 1;
}

int mkt_buy(const uint8_t *ct, const uint8_t *sr, uint32_t team, uint32_t slot, int32_t price)
{
    return mkt_take(ct, sr, team, slot, price, 0);
}

int mkt_callup(const uint8_t *ct, const uint8_t *sr, uint32_t team, uint32_t slot)
{
    return mkt_take(ct, sr, team, slot, 0, 1);
}

int mkt_buy_end(const uint8_t *sr)
{
    MktCtx *x = mkt_ctx;
    uint32_t t, c, pid, h2, q;
    uint8_t t2[2];
    int e = 0;
    if (!x || !(t = x->touch))
        return 0;
    x->touch = 0;
#ifdef MKT_RED_BUY                      /* (088157a: the seller's cached copies rewritten from SmWorld) */
    (void)sr, (void)c, (void)pid, (void)h2, (void)q, (void)t2;
    if ((e = mkt_only(x, (t & 0x1FFFF) - 1, t >> 17 & 1)) < 0)
        x->trrc = e;
    return e;
#else
    t2[0] = (uint8_t)((t & 0x1FFFF) - 1), t2[1] = (uint8_t)(((t & 0x1FFFF) - 1) >> 8);
    if (sr && sr[3] && mkt_kfnv(sr) != x->tkey && (c = mkt_club_any(t2))
        && !(e = mkt_who(x, c - 1, sr, SM_PID_NONE, 16, 0, &pid))) {
        if (pid != SM_PID_NONE) {       /* (FROM SQUAD: his own player, SmWorld has him there) */
            x->hown++;
            e = 1;
        } else {                        /* (the invented player: a game-origin one of the seller's, ABI 8) */
            q = sr[32] * 16u;
            mkt_item.dirty = 1;
#ifdef MKT_RED_GAME                     /* (e65aae3: the seller borrows human2 for a human-only sm_note_new) */
            h2 = x->w.human2;
            x->w.human2 = (uint16_t)c;
            e = x->abi->note_new(&x->w, c - 1, sr[0], (uint16_t)(MKT_BORN_MISSING + x->w.season - 1u),
                                 mkt_role8[sr[26] >> 5], (uint16_t)(q > SM_Q_MAX16 ? SM_Q_MAX16 : q), &pid);
            x->w.human2 = (uint16_t)h2;
#else
            e = x->abi->note_game(&x->w, c - 1, sr, (uint16_t)(MKT_BORN_MISSING + x->w.season - 1u),
                                  mkt_role8[sr[26] >> 5], (uint16_t)(q > SM_Q_MAX16 ? SM_Q_MAX16 : q), &pid);
#ifdef MKT_RED_GFULL                    /* (f1d9d3a's fallback: the store full -> a plain generated player) */
            if (e == SM_E_FULL) {
                h2 = x->w.human2;
                x->w.human2 = (uint16_t)c;
                e = x->abi->note_new(&x->w, c - 1, sr[0], (uint16_t)(MKT_BORN_MISSING + x->w.season - 1u),
                                     mkt_role8[sr[26] >> 5], (uint16_t)(q > SM_Q_MAX16 ? SM_Q_MAX16 : q), &pid);
                x->w.human2 = (uint16_t)h2;
            }
#else
            (void)h2;
#endif
#endif
            if (e == SM_MORE)           /* (noted: a released game-origin player retired for his entry, MC 21/11) */
                x->hgret++, e = 0;
            if (e == SM_E_FULL) {       /* (the store full of LIVE entries - the engine evicts dead ones first, MC
                                           20/11 Q2; a guard the 20-season stress count never reaches: refused, the
                                           slot keeps the game's record unnoted, never renamed by a NAMES.W5 name) */
                x->hgfull++;
                e = 1;
            } else if (e)
                x->trrc = e, e = MKT_E_INIT;
            else {
                x->hnew++;
                mkt_h3_forget(x);
                e = 1;
            }
        }
    } else if (e < 0)
        x->trrc = e;
    mkt_item.dirty = (uint8_t)(t >> 17 & 1);
    return e;
#endif
}

/* the SALE's overwritten player (MC 20/11 c; item 2 of MC's ruling on 8b03902): cseg_56129 writes our sold player over
   buyer c's weakest same-position slot. mkt_sale_pick runs inside cseg_56129 where the game has CHOSEN that slot and
   not yet copied (its `mov eax, A2` after the search: D1 = the slot, A3 + 76 = its record, D6 = the buyer's word): the
   slot and the record's address are recorded as the game has them, and the player in it is resolved by identity on
   the record itself, before it is overwritten (mkt_whose: club c's SmWorld players - shipped / game-origin by their
   records, generated ones by their NAMES.W5 candidates; exactly one match, else SM_PID_NONE: nothing noted gone,
   hgmiss - never a guess, CONVENTIONS 14a). mkt_sale (the SALE site, after the copy) notes him gone; its self-check:
   the recorded record now shows our player, in that one slot of its team record (else hgslot). */

static uint32_t mkt_cache(uint8_t **r, uint32_t w1);

#ifdef MKT_RED_PICK                    /* (8b03902's mkt_gone: the overwritten player guessed after the copy) */
static int mkt_gone(MktCtx *x, uint32_t c, uint32_t word, const uint8_t *our, uint32_t *out)
{
    uint8_t *rl[MKT_SW_MAX], *t = 0, *rec, *z, *o = (uint8_t *)x->loc, sr[16], face[MKT_GB];
    uint32_t *pid = mkt_tail(x), n, k, s, so = 16, m, j, a, b, nb, where, got, unm, fs, gp[MKT_GB];
    uint16_t gn[MKT_GB];
    int e = 0;
    *out = SM_PID_NONE;
    if (!pid)
        return MKT_E_ROOM;
    for (n = mkt_cache(rl, 1), k = 0; k < n && !t; k++)
        if ((rl[k][0] | (uint32_t)rl[k][1] << 8) == (word & 0xFFFF)) {
            for (s = m = 0; s < 16; s++)
                if (rl[k][76 + MKT_PL * s + 3] && mkt_same(rl[k] + 76 + MKT_PL * s, our))
                    so = s, m++;
            t = m == 1 ? rl[k] : 0;
        }
    if (!t)
        return 0;
    rec = (uint8_t *)(pid + SM_SQUAD_CAP);
    if ((e = mkt_records(c, &where, pid, rec, &got)) < 0 || (n = (uint32_t)e, e = mkt_sr_file(x, t, sr)))
        goto out;
    for (j = 0; j < n; j++)
        x->hq[j] = x->w.pl[x->w.cl[c].players[j]].q, x->hrole[j] = x->w.pl[x->w.cl[c].players[j]].role;
    mkt_frame(n, pid, x->loc, x->hq, x->hrole, (where & 0xFFFF0000u) | (where & 0xFFFF) << 5, sr, 1, x->hout);
    unm = n >= 32 ? ~0u : (1u << n) - 1;
    for (j = 0; j < n; j++)                     /* (the shipped and game-origin ones: their records' identity) */
        for (s = 0; got >> j & 1 && s < 16; s++)
            if (s != so && t[76 + MKT_PL * s + 3] && mkt_same(t + 76 + MKT_PL * s, rec + MKT_PL * j))
                unm &= ~(1u << j);
    for (j = 0; j < n; j = b) {                 /* (the generated ones: any of their candidates, MKT_GB a pass) */
        for (nb = 0, b = j; b < n && nb < MKT_GB; b++)
            if (!(got >> b & 1))
                gp[nb] = pid[b], gn[nb] = x->w.pl[x->w.cl[c].players[b]].nat, nb++;
        if (nb && (e = mkt_names(nb, gp, gn, o, face, (MktCut *)(o + MKT_NBYTES * MKT_GB))))
            goto out;
        for (k = 0, m = j; k < nb; m++) {
            if (got >> m & 1)
                continue;
            for (a = 0; a < MKT_NCAND; a++)
                for (s = 0; s < 16; s++)
                    if (s != so && t[76 + MKT_PL * s + 3] && t[76 + MKT_PL * s] == (uint8_t)gn[k]
                        && mkt_sname(o + MKT_NAMEB * (MKT_NCAND * k + a), t + 76 + MKT_PL * s + 3))
                        unm &= ~(1u << m);
            k++;
        }
    }
    for (fs = s = 0; s < 16; s++)               /* (the frame's shown ones among them) */
        if (x->hout[s] != MKT_NOJ && unm >> x->hout[s] & 1)
            fs |= 1u << x->hout[s];
    j = unm && !(unm & (unm - 1)) ? unm : fs && !(fs & (fs - 1)) ? fs
        : x->hout[so] != MKT_NOJ && unm >> x->hout[so] & 1 ? 1u << x->hout[so] : 0;
    for (k = 0; j && !(j >> k & 1); k++)
        ;
    if (j)
        *out = pid[k];
    e = 0;
out:
    for (z = (uint8_t *)pid, j = 0; j < (4u + MKT_PL) * SM_SQUAD_CAP; j++)
        z[j] = 0;
    return e < 0 ? e : 0;
}
#endif

/* club c's player whose identity record r shows: shipped / game-origin players by their records (mkt_same), generated
   ones by any of their NAMES.W5 candidates (nationality + name); *out = the one match, else SM_PID_NONE (none, or more
   than one: never chosen). Returns 0 or MKT_E_*; the scratch as mkt_who's */
static int mkt_whose(MktCtx *x, uint32_t c, const uint8_t *r, uint32_t *out)
{
    uint8_t *rec, *z, *o = (uint8_t *)x->loc, face[MKT_GB];
    uint32_t *pid = mkt_tail(x), n, j, b, k, a, nb, m = 0, where, got, gp[MKT_GB];
    uint16_t gn[MKT_GB];
    int e;
    *out = SM_PID_NONE;
    if (!pid)
        return MKT_E_ROOM;
    rec = (uint8_t *)(pid + SM_SQUAD_CAP);
    if ((e = mkt_records(c, &where, pid, rec, &got)) < 0)
        goto out;
    n = (uint32_t)e, e = 0;
    for (j = 0; j < n; j++)
        if (got >> j & 1 && mkt_same(r, rec + MKT_PL * j))
            *out = pid[j], m++;
    for (j = 0; j < n; j = b) {                 /* (the generated ones: MKT_GB a pass) */
        for (nb = 0, b = j; b < n && nb < MKT_GB; b++)
            if (!(got >> b & 1))
                gp[nb] = pid[b], gn[nb] = x->w.pl[x->w.cl[c].players[b]].nat, nb++;
        if (nb && (e = mkt_names(nb, gp, gn, o, face, (MktCut *)(o + MKT_NBYTES * MKT_GB))))
            goto out;
        for (k = 0; k < nb; k++)
            for (a = 0; a < MKT_NCAND; a++)
                if (r[0] == (uint8_t)gn[k] && mkt_sname(o + MKT_NAMEB * (MKT_NCAND * k + a), r + 3)) {
                    *out = gp[k], m++;
                    break;
                }
    }
    if (m != 1)
        *out = SM_PID_NONE;
out:
    for (z = (uint8_t *)pid, j = 0; j < (4u + MKT_PL) * SM_SQUAD_CAP; j++)
        z[j] = 0;
    return e < 0 ? e : 0;
}

void mkt_deal(uint32_t dir, uint32_t slot, uint32_t fee)   /* (a deal's entry: its direction; 0: its return) */
{
    MktCtx *x = mkt_ctx;
    if (x)
        x->ddir = dir, x->dslot = dir ? slot : 0, x->dfee = dir ? fee : 0;
}

int32_t mkt_leg(uint32_t dir, uint32_t slot)    /* (a BUY / SALE leg's price: the deal's main leg only) */
{
    MktCtx *x = mkt_ctx;
    if (!x)
        return 0;
    if (!(x->ddir & 3u)) {              /* (a leg outside a deal: the self-check - none in the game's paths) */
        x->hdir0++;
        return 0;
    }
#ifdef MKT_RED_DIR                      /* (the old rule: the slot alone, every leg with D1 == [dseg_17A6CE]) */
    (void)dir;
    return slot == x->dslot ? (int32_t)x->dfee : 0;
#else
    if ((x->ddir & (3u | MKT_DMAIN)) != dir || slot != x->dslot)
        return 0;
    x->ddir |= MKT_DMAIN;
    return (int32_t)x->dfee;
#endif
}

int mkt_sale_pick(uint32_t buyer, uint32_t slot, const uint8_t *r)
{
    MktCtx *x = mkt_ctx;
    uint8_t t2[2] = { (uint8_t)buyer, (uint8_t)(buyer >> 8) };
    uint32_t c;
    int e;
    if (!x)
        return 0;
    x->gpick = 0, x->gpid = SM_PID_NONE;
    if (slot >= 16 || !r || !(c = mkt_club_any(t2)) || c == x->w.human || c == x->w.human2)
        return 0;
    x->gpick = (buyer & 0xFFFF) + 1, x->gslot = slot | (r[3] ? 0 : MKT_GEMPTY), x->gat = (uint32_t)(uintptr_t)r;
    if (r[3] && (e = mkt_whose(x, c - 1, r, &x->gpid)) < 0)
        x->trrc = e;
    return 1;
}

int mkt_sale(const uint8_t *ct, uint32_t buyer, uint32_t slot, int32_t price)
{
    MktCtx *x = mkt_ctx;
    uint8_t t2[2] = { (uint8_t)buyer, (uint8_t)(buyer >> 8) };
    uint32_t c, pid, h, d0, skip, g, s, m, so;
    const uint8_t *t;
    int32_t to = SM_FA;
    int e;
    if (!x || slot >= SM_MKT_HPID)
        return 0;
    h = x->h.hpid[slot];
    x->h.hpid[slot] = SM_PID_NONE;
    skip = x->rmskip;
    x->rmskip = buyer != MKT_NOKEY;
    if ((skip && buyer == MKT_NOKEY) || !x->w.human || !ct[76u + MKT_PL * slot + 3])
        return 0;
    if ((e = mkt_who(x, x->w.human - 1u, ct + 76u + MKT_PL * slot, h, 16, 0, &pid)) < 0)
        return x->trrc = e;
    if (pid == SM_PID_NONE)             /* (a trialist, a youth player, a called-up B player: never in the human club) */
        return 0;
    if (buyer != MKT_NOKEY && (c = mkt_club_any(t2)) && c != x->w.human && c != x->w.human2)
        to = (int32_t)c - 1;
    d0 = mkt_item.dirty;
    mkt_item.dirty = 1;
#ifndef MKT_RED_SALE
    if (to >= 0) {                      /* (the buyer's player the game wrote ours over: out of the world, MC 20/11 c) */
#ifdef MKT_RED_PICK
        if ((e = mkt_gone(x, (uint32_t)to, buyer, ct + 76u + MKT_PL * slot, &g)) < 0)
            x->trrc = e, g = SM_PID_NONE;
        (void)s, (void)m, (void)so, (void)t;
#else
        g = SM_PID_NONE;                /* (the pick's record: our player now, in its one slot - else hgslot) */
        if (x->gpick == (buyer & 0xFFFF) + 1) {
            t = (const uint8_t *)(uintptr_t)x->gat - 76u - MKT_PL * (x->gslot & 0xFF);
            for (so = 16, m = s = 0; s < 16; s++)
                if (t[76u + MKT_PL * s + 3] && mkt_same(t + 76u + MKT_PL * s, ct + 76u + MKT_PL * slot))
                    so = s, m++;
            if (m != 1 || so != (x->gslot & 0xFF))
                x->hgslot++;
            g = x->gslot & MKT_GEMPTY ? MKT_NOKEY : x->gpid;
        }
#endif
        if (g != SM_PID_NONE && g != MKT_NOKEY && (e = x->abi->note_gone(&x->w, g, to)))
            x->trrc = e, g = SM_PID_NONE;
        if (g == SM_PID_NONE)
            x->hgmiss++;
        else if (g != MKT_NOKEY)        /* (an empty slot overwritten: nobody left) */
            x->hgone++;
    }
#else
    (void)g, (void)s, (void)m, (void)so, (void)t;
#endif
    x->gpick = 0;
    e = x->abi->note_move(&x->w, pid, to, to < 0 ? 0 : price, (int32_t)x->w.human - 1, 0);
    if (e == SM_E_STATE && to >= 0)     /* (the buyer has SM_SQUAD_CAP players in SmWorld: he leaves all the same) */
        e = x->abi->note_move(&x->w, pid, to = SM_FA, 0, (int32_t)x->w.human - 1, 0);
    if (e) {
        mkt_item.dirty = (uint8_t)d0;
        x->trrc = e;
        return MKT_E_INIT;
    }
    x->hsell++;
    MKT_HXOFF(x, pid);                  /* (no longer the human's extra, MC 22/11) */
    mkt_h3_forget(x);
#ifdef MKT_RED_SALE                     /* (e65aae3: the buyer's cached copies rewritten from SmWorld) */
    if (to < 0)
        mkt_item.dirty = (uint8_t)d0;
    else if ((e = mkt_only(x, buyer, d0)) < 0)
        return x->trrc = e;
#else
    mkt_item.dirty = (uint8_t)d0;       /* (the buyer's slots are the game's: no sweep owed, as the BUY's seller) */
#endif
    return 1;
}

#ifndef MKT_SITES                       /* (the host tests' cache: mkt_sw_rec[0..mkt_sw_n), careerTeam's word mkt_sw_ct) */
__attribute__((section(".data"))) uint8_t *mkt_sw_rec[MKT_SW_MAX] = { 0 };
__attribute__((section(".data"))) uint32_t mkt_sw_n = 0;
__attribute__((section(".data"))) uint8_t mkt_sw_ct[2] = { 0, 0 };

int mkt_h3_sweep(uint32_t fresh)
{
    return mkt_sweep(mkt_sw_rec, mkt_sw_n, mkt_sw_ct, fresh);
}

int mkt_h3_sweep_w1(uint32_t fresh)
{
    (void)fresh;
    return 0;
}

__attribute__((unused)) static uint32_t mkt_cache(uint8_t **r, uint32_t w1)  /* (the sweep's records: the host tests' cache) */
{
    (void)w1;
    uint32_t k;
    for (k = 0; k < mkt_sw_n && k < MKT_SW_MAX; k++)
        r[k] = mkt_sw_rec[k];
    return k;
}
#endif

/* H3-file (MC 15/11 Q1): GetTeamPointer's `call cseg_243BD` (the careerForeignMarketPlayers overrides over a team
   just found in teamFileBuffer, A0) chained - the previous target first, then mkt_h3_file: the market on and A0 a
   market club -> its 16 records rewritten by mkt_h3_team, sr from the loaded record's own positions (the shipped
   file's: +26 bits 5-7, GDDDMMMA; no name: no player). GetTeamPointer comes here at every cache miss (each frame on
   some screens) while the game keeps the file in teamFileBuffer. The memo (MC 16/11, no hash): after a rewrite the
   game's teamsLoaded is set to 2 and the ordinal's bit in h3bits; teamsLoaded is read by the game only as zero /
   non-zero (LoadTeamFile, cseg_9487A), every load writes 1 and every clear 0 (the game's 16 sites, careerworld's 3,
   ripool's 1), so teamsLoaded == 2 means "the buffer not reloaded since our last rewrite" and a set bit "this team
   already done": ~15 instructions on a repeat. Flags and registers kept (the stub); the pseudo registers are pushed
   around the call by GetTeamPointer itself. */
#ifdef MKT_SITES                        /* (the exe only: the host tests call mkt_h3_team directly) */
extern char *MKT_A0;                    /* (mkthook.c's: the game's pseudo register A0) */
extern volatile uint16_t MKT_TLOADED;   /* (the game's teamsLoaded word) */
void MKT_H3_PREV(void);

int mkt_h3_file(void)
{
    MktCtx *x = mkt_ctx;
    uint8_t *t = (uint8_t *)MKT_A0, sr[16];
    uint32_t o;
    int rc;
    if (!x || !t)
        return 0;
    x->h3calls++;
    if (t[0] < 101 || t[0] >= 101 + MKT_NCODE)  /* (not a world team file: never a market club) */
        return 0;
    o = t[1];
    if (MKT_TLOADED != 2)                       /* (loaded or cleared since the last rewrite: the memo is stale) */
        mkt_h3_forget(x);
    else if (o < MKT_H3BITS && x->h3bits[o >> 5] >> (o & 31) & 1)
        return 0;
    mkt_sr_of(t, sr);
    rc = mkt_h3_team(t, sr);
    if (rc < 0) {
        x->h3rc = rc;
        return rc;
    }
    x->h3done++;
    if (o < MKT_H3BITS)
        x->h3bits[o >> 5] |= 1u << (o & 31);
    MKT_TLOADED = 2;
    return rc;
}

__asm__(".globl mkt_h3_load\nmkt_h3_load:\n\tcall MKT_H3_PREV\n\tpushfl\n\tpushal\n\tcall mkt_h3_file\n\tpopal\n"
        "\tpopfl\n\tret\n");

/* H3-cache in the exe: careerworld's team cache (selTeamsPtr -> g_numSelectedTeams records) + currentTeam (while
   currentTeamNumber is not -1), careerTeam's word skipped (MKT_CT: careerTeam) */
extern uint8_t *volatile MKT_SELP;      /* (the game's selTeamsPtr) */
extern volatile uint16_t MKT_NSEL;      /* (g_numSelectedTeams) */
extern volatile uint16_t MKT_CURN;      /* (currentTeamNumber) */
extern uint8_t MKT_CURT[];              /* (currentTeam, a 684-B copy) */
extern uint8_t MKT_CT[];
extern uint8_t MKT_WTMD[];              /* (A2: careerworld's W1 records, 684 B each - GetTeamPointer finds the cup clubs */
extern volatile uint16_t MKT_CFB;       /*  there before any file; careerFileBuffer's word = how many, <= MKT_W1_MAX) */

static uint32_t mkt_w1(uint8_t **r, uint32_t n)    /* (A2, the Gueye fix 29/11: the W1 records after r[0..n)) */
{
    uint32_t k, m = MKT_CFB;
    if (m > MKT_W1_MAX)
        m = MKT_W1_MAX;
    for (k = 0; k < m && n < MKT_SW_MAX; k++)
        r[n++] = MKT_WTMD + MKT_TEAM * k;
    return n;
}

/* (the sweep's records: careerworld's cache + currentTeam, + the W1 records when w1 - MC 29/11 J1: fresh sweeps, the
   x->only hooks) */
static uint32_t mkt_cache(uint8_t **r, uint32_t w1)
{
    uint32_t n = MKT_NSEL, k;
    if (n > MKT_SW_MAX - 1 - MKT_W1_MAX)
        n = MKT_SW_MAX - 1 - MKT_W1_MAX;
    for (k = 0; k < n; k++)
        r[k] = MKT_SELP + MKT_TEAM * k;
    if (MKT_CURN != 0xFFFFu)
        r[n++] = MKT_CURT;
    return w1 ? mkt_w1(r, n) : n;
}

/* (MC 29/11 J1: the W1 records only in a fresh sweep - the new career - and a one-club x->only sweep; a full non-fresh
   sweep over up to 128 W1 records cost ~2.3 ticks each at CYCLES 26800 - +250 at a job change / dirty load) */
int mkt_h3_sweep(uint32_t fresh)
{
    uint8_t *r[MKT_SW_MAX];
    return mkt_sweep(r, mkt_cache(r, fresh || (mkt_ctx && mkt_ctx->only)), MKT_CT, fresh);
}

/* (the W1 records alone. fresh 1 - every load, after w_load_tail rebuilt them from their team files + w_chg: SmWorld's
   squads onto them, MC 29/11 P1: the records are the shipped ones, an identity club skipped with no file read, slot
   roles from the record; measured +6 ticks per load, the non-fresh path +250. fresh 0 - the restart of a waiting market
   (on 2, a low-memory career): the records hold the game's own edits of the waiting seasons, which an identity skip
   would keep - all rewritten, as the cache's sweep there) */
int mkt_h3_sweep_w1(uint32_t fresh)
{
    uint8_t *r[MKT_W1_MAX];
    return mkt_sweep(r, mkt_w1(r, 0), MKT_CT, fresh);
}


/* the job change's two sites (MC 16/11 Q4): cseg_942F2's `call cseg_5A6A1` (xleft's xl_job before us: MKT_JOB_PREV,
   chained) -> mkt_h1 = mkt_job_begin(careerTeam, selTeamNumber) then the previous target; its `jmp cseg_5DB56` (the
   tail; cseg_5DB56's only other caller is InitCareer, the new career: mkt_new_in) -> mkt_h3job = cseg_5DB56, then
   mkt_job_end(careerTeam), returning to cseg_942F2's caller. Flags and registers kept around the C. */
extern volatile uint16_t MKT_SEL;       /* (selTeamNumber: the career club's team word, cseg_5A6A1's D0 for h2) */
void MKT_JOB_PREV(void);
void MKT_5DB56(void);

__asm__(".globl mkt_h1\nmkt_h1:\n\tpushfl\n\tpushal\n\tmovzwl MKT_SEL, %eax\n\tpushl %eax\n\tpushl $MKT_CT\n"
        "\tcall mkt_job_begin\n\taddl $8, %esp\n\tpopal\n\tpopfl\n\tjmp MKT_JOB_PREV\n");
__asm__(".globl mkt_h3job\nmkt_h3job:\n\tcall MKT_5DB56\n\tpushfl\n\tpushal\n\tpushl $MKT_CT\n\tcall mkt_job_end\n"
        "\taddl $4, %esp\n\tpopal\n\tpopfl\n\tret\n");

/* the BUY / SALE hooks' sites (part 6): mkt_sold = the SOLD_SITE chain's newest link (cseg_56379's tail call; D0 the
   seller's team word, D1 its slot): mkt_buy on the seller's slot record - the game's own GetPlayer (with xtra's slots
   16.., the call cseg_56615 makes next), every pseudo register put back -, the chain (cpurefill -> xleft -> xtra ->
   cseg_56615), then mkt_buy_end on that slot read again by GetPlayer (only when a replacement is pending: touch).
   mkt_sale_s = cseg_56129's `pop D1; call cseg_52EA6` (D6 the buyer's word, D1 our
   slot), mkt_pick_s = cseg_56129's `mov eax, A2` right after its search (the slot it overwrites: mkt_sale_pick, then
   that mov - no previous target, the site is not a call), mkt_rm_s = cseg_52EA6's first instruction (xleft's 6-byte call, chained): mkt_sale, then the previous
   target. The market off: the previous targets only (no GetPlayer). Flags and registers kept around the C. */
extern uint32_t MKT_REGS[15];           /* (the game's pseudo registers D0..D7, A0..A6) */
void MKT_GETPLAYER(void);
void MKT_SOLD_PREV(void);
void MKT_SALE_PREV(void);
void MKT_RM_PREV(void);
const uint8_t *mkt_gplayer(uint32_t team, uint32_t slot);

__asm__(".globl mkt_gplayer\nmkt_gplayer:\n\tpushl %ebp\n\tpushl %ebx\n\tpushl %esi\n\tpushl %edi\n\tsubl $60, %esp\n"
        "\tcld\n\tmovl $MKT_REGS, %esi\n\tmovl %esp, %edi\n\tmovl $15, %ecx\n\trep movsl\n"
        "\tmovl 80(%esp), %eax\n\tmovl %eax, MKT_REGS\n\tmovl 84(%esp), %eax\n\tmovl %eax, MKT_REGS+4\n"
        "\tcall MKT_GETPLAYER\n\tmovl MKT_REGS+32, %eax\n\taddl $76, %eax\n"
        "\tcld\n\tmovl %esp, %esi\n\tmovl $MKT_REGS, %edi\n\tmovl $15, %ecx\n\trep movsl\n"
        "\taddl $60, %esp\n\tpopl %edi\n\tpopl %esi\n\tpopl %ebx\n\tpopl %ebp\n\tret\n");

int mkt_buy_site(void)
{
    uint32_t d0 = MKT_REGS[0] & 0xFFFF, d1 = MKT_REGS[1] & 0xFFFF;
    return mkt_ctx && d1 < SM_MKT_HPID ? mkt_buy(MKT_CT, mkt_gplayer(d0, d1), d0, d1, mkt_leg(MKT_DBUY, d1)) : 0;
}

int mkt_sale_site(uint32_t rm)
{
    uint32_t d1 = MKT_REGS[1] & 0xFFFF;
    return mkt_sale(MKT_CT, rm ? MKT_NOKEY : MKT_REGS[6] & 0xFFFF, d1, rm || !mkt_ctx ? 0 : mkt_leg(MKT_DSALE, d1));
}

/* the deal's direction (MC 21/11): the one call of each deal - OffersCommon's `call cseg_55F53` (a CPU club's offer
   accepted: the human sells) and PlayerOffersOnSelect12's `call cseg_592D5` (the human buys) - becomes mkt_deal_s /
   mkt_deal_b: mkt_deal(direction, [dseg_17A6CE], offerAmount), the deal (the previous target), mkt_deal(0) when it
   returns - its only exit (int 3 inside stops the game). Flags and registers kept around the C. */
extern volatile uint16_t MKT_OFFER;     /* (offerAmount: the deal's fee, the game's unit) */
extern volatile uint16_t MKT_MAIN;      /* (dseg_17A6CE: the main player's slot - the seller's in a purchase, ours in a sale) */
void MKT_DEALS_PREV(void);
void MKT_DEALB_PREV(void);

void mkt_deal_site(uint32_t dir)
{
    mkt_deal(dir, MKT_MAIN, MKT_OFFER);
}

__asm__(".globl mkt_deal_s\nmkt_deal_s:\n\tpushfl\n\tpushal\n\tpushl $2\n\tcall mkt_deal_site\n\taddl $4, %esp\n\tpopal\n"
        "\tpopfl\n\tcall MKT_DEALS_PREV\n\tpushfl\n\tpushal\n\tpushl $0\n\tcall mkt_deal_site\n\taddl $4, %esp\n\tpopal\n"
        "\tpopfl\n\tret\n");
__asm__(".globl mkt_deal_b\nmkt_deal_b:\n\tpushfl\n\tpushal\n\tpushl $1\n\tcall mkt_deal_site\n\taddl $4, %esp\n\tpopal\n"
        "\tpopfl\n\tcall MKT_DEALB_PREV\n\tpushfl\n\tpushal\n\tpushl $0\n\tcall mkt_deal_site\n\taddl $4, %esp\n\tpopal\n"
        "\tpopfl\n\tret\n");

int mkt_buy_end_site(void)              /* (the seller's slot again, after the chain: what the game put there) */
{
    uint32_t t = mkt_ctx ? mkt_ctx->touch : 0;
    return t ? mkt_buy_end(mkt_gplayer((t & 0x1FFFF) - 1, t >> 18 & 31)) : 0;
}

int mkt_pick_site(void)                 /* (cseg_56129 after its search: D6 the buyer, D1 the slot, A3 + 76 its record) */
{
    return mkt_sale_pick(MKT_REGS[6] & 0xFFFF, MKT_REGS[1] & 0xFFFF, (const uint8_t *)(uintptr_t)MKT_REGS[11] + 76);
}

__asm__(".globl mkt_sold\nmkt_sold:\n\tpushfl\n\tpushal\n\tcall mkt_buy_site\n\tpopal\n\tpopfl\n\tcall MKT_SOLD_PREV\n"
        "\tpushfl\n\tpushal\n\tcall mkt_buy_end_site\n\tpopal\n\tpopfl\n\tret\n");
__asm__(".globl mkt_sale_s\nmkt_sale_s:\n\tpushfl\n\tpushal\n\tpushl $0\n\tcall mkt_sale_site\n\taddl $4, %esp\n\tpopal\n"
        "\tpopfl\n\tjmp MKT_SALE_PREV\n");
__asm__(".globl mkt_pick_s\nmkt_pick_s:\n\tpushfl\n\tpushal\n\tcall mkt_pick_site\n\tpopal\n\tpopfl\n"
        "\tmovl MKT_REGS+40, %eax\n\tret\n");   /* (then the replaced `mov eax, A2`) */
/* xt_block (xtra.py: ax = team word -> eax = its XTRA block cache entry or 0) - its first 5 bytes (push ebx / ecx / edx /
   esi / edi) become `jmp mkt_xtb_s`: those pushes, the rest of xt_block (MKT_XTB_BODY), then an entry with valid 1 (its
   miss just read it from the XTRA file, or a sweep's mkt_xinv) -> mkt_h3_xtra (MC 21/11 item 3). eax kept. */
void MKT_XTB_BODY(void);
__asm__(".globl mkt_xtb_s\nmkt_xtb_s:\n\tcall 1f\n\ttestl %eax, %eax\n\tjz 2f\n\tcmpb $1, 3(%eax)\n\tjne 2f\n\tpushfl\n"
        "\tpushal\n\tpushl %eax\n\tcall mkt_h3_xtra\n\taddl $4, %esp\n\tpopal\n\tpopfl\n2:\tret\n"
        "1:\tpushl %ebx\n\tpushl %ecx\n\tpushl %edx\n\tpushl %esi\n\tpushl %edi\n\tjmp MKT_XTB_BODY\n");
/* xtra_load's `call xl_read` (xleft.py; the new club's XTRA block -> xblock, eax = the players kept) -> mkt_xlr_s: that
   call (MKT_XLR_PREV), then mkt_h3_xjob(xblock, careerTeam, eax) - a job change's block rewritten from SmWorld; its count
   -> eax and xtra.py's xcount (the wage check's names). Other registers and flags kept. */
void MKT_XLR_PREV(void);
extern uint8_t MKT_XBLOCK[], MKT_XCOUNT[];
__asm__(".globl mkt_xlr_s\nmkt_xlr_s:\n\tcall MKT_XLR_PREV\n\tpushfl\n\tpushal\n\tpushl %eax\n\tpushl $MKT_CT\n"
        "\tpushl $MKT_XBLOCK\n\tcall mkt_h3_xjob\n\taddl $12, %esp\n\tmovb %al, MKT_XCOUNT\n\tmovl %eax, 28(%esp)\n"
        "\tpopal\n\tpopfl\n\tret\n");
/* xtra_wage's `call xtra_read` (the managed club's block re-read from the XTRA file: its cache was another club's or
   world's, or a load dropped it) -> mkt_xwr_s: that call (MKT_XWR_PREV), then mkt_h3_xwage(xblock, careerTeam, eax) - the human's
   extras flagged at his job change (MC 22/11); its count -> eax and xcount. Other registers and flags kept. */
void MKT_XWR_PREV(void);
__asm__(".globl mkt_xwr_s\nmkt_xwr_s:\n\tcall MKT_XWR_PREV\n\tpushfl\n\tpushal\n\tpushl %eax\n\tpushl $MKT_CT\n"
        "\tpushl $MKT_XBLOCK\n\tcall mkt_h3_xwage\n\taddl $12, %esp\n\tmovb %al, MKT_XCOUNT\n\tmovl %eax, 28(%esp)\n\tpopal\n\tpopfl\n\tret\n");
__asm__(".globl mkt_rm_s\nmkt_rm_s:\n\tpushfl\n\tpushal\n\tpushl $1\n\tcall mkt_sale_site\n\taddl $4, %esp\n\tpopal\n"
        "\tpopfl\n\tjmp MKT_RM_PREV\n");

/* ---- item (1) 7a, the moves budget (MC 26/11, translist-43-study.md §9) ---------------------------------------------
   The game rations the human's deals per season (cseg_8D839: (352 - entries - 16 x (7 - jobs)) / (20 - season), half
   for purchases, half for sales) because each deal appends the CPU club's changed slot to careerForeignMarketPlayers
   (352 x 42 B, saved in the .CAR). With the market on, a market club's squad comes from SmWorld (H3-file after
   cseg_243BD, the sweeps), so:
   - (a) mkt_acpp_b / mkt_acpp_s = AddCareerPoolPlayer's deal-tail calls (cseg_56615: the seller's invented player;
     cseg_56129: our player at the buyer). D0 a market club that is not the human's (SMW5's club map, mkt_club_any):
     no entry - every reader of one (cseg_243BD then H3-file, cseg_5353F / cseg_8C64C onto the team cache, xl_sold's
     last-entry drop) only writes its bytes back over a slot the market already holds. The sale's entry stays when our
     record carries cards / injuries (+27): H3 keeps the game's +27 only from a slot that holds the same player, and
     the shipped records' +27 is 0 (the twin). The skip does everything else AddCareerPoolPlayer does to the game's
     state (pseudo registers D0 / D7 / A0 / A1 / A6, lastLoadedExtNumber 255), not the entry nor its two counters.
     Anything else (market off, a club outside the map, the human's) -> the previous target unchanged.
   - (b) mkt_pl_s / mkt_sl_s = cseg_53EF9 / cseg_53F13 (purchases / sales left). Every caller acts for the HUMAN's club
     (BuyPlayerMenu, cseg_547AC from RemovePlayerFromTeam, cseg_55F53 OffersCommon, cseg_584D7 PlayerOffersOnSelect12,
     cseg_5A90B / cseg_5AB36 the weekly offers to / from you): the counters are the human's own deals (the two tails'
     `add`), CPU clubs never pass through them. Davide 26/11 (via Regia, "follow the real world": no count of permanent
     buys / sells a season) -> mkt_unration 1: with the market on and GAMEPLAY not ORIGINALE -> D2 = the room
     left, min(99, 352 - 16 x (7 - jobs) - entries); the guard: never past
     the room the job changes keep (each deal appends at most one entry; 0 -> the game's own refusals). Otherwise (c):
     the original body (MKT_PL_BODY / MKT_SL_BODY after the replaced `mov ax, X`). ax and ZF as the original leaves
     them (ax = the deals made, ZF = D2 is 0). */
extern volatile uint16_t MKT_NFM2;      /* (numForeignMarketPlayers2: the entries) */
extern volatile uint16_t MKT_NEWN;      /* (dseg_D6E04: this season's entries - the skip leaves it, as the entry) */
extern volatile uint16_t MKT_JOBS;      /* (dseg_D6E00: the job changes, 0 .. 7) */
extern volatile uint8_t MKT_LLEXT;      /* (lastLoadedExtNumber) */
extern uint8_t MKT_CFMP[];              /* (careerForeignMarketPlayers) */
extern volatile uint16_t MKT_D2;        /* (the game's pseudo register D2: the counters' result) */
extern volatile uint16_t MKT_PLX, MKT_SLX, MKT_PLY, MKT_SLY;   /* (dseg_D6E08 / D6E0A the rations, D6E0C / D6E0E made) */
#ifdef MKT_GM
extern volatile uint16_t MKT_GMW;       /* (gameplay.py's GM_W: 1 = ORIGINALE) */
#endif
#define MKT_CFMP_N  352u
void MKT_ACPPB_PREV(void);
void MKT_ACPPS_PREV(void);
void MKT_PL_BODY(void);
void MKT_SL_BODY(void);

int mkt_acpp_skip(uint32_t sale)
{
    const MktCtx *x = mkt_ctx;
    uint32_t d0 = MKT_REGS[0] & 0xFFFF, c, a;
    uint8_t t2[2] = { (uint8_t)d0, (uint8_t)(d0 >> 8) };
    if (!x || (sale && ((const uint8_t *)(uintptr_t)MKT_REGS[8])[76 + 27]))
        return 0;
    if (!(c = mkt_club_any(t2)) || c == x->w.human || c == x->w.human2)
        return 0;
    a = MKT_NFM2 * 42u;                 /* (AddCareerPoolPlayer's own steps on the game's state, its entry left out) */
    MKT_REGS[7] = a;
    MKT_REGS[14] = (uint32_t)(uintptr_t)MKT_CFMP + (a & 0xFFFF);
    MKT_REGS[9] = MKT_REGS[14] + 42;
    MKT_REGS[8] += 76 + 38;
    MKT_REGS[0] |= 0xFFFF;
    MKT_LLEXT = 255;
    return 1;
}

__attribute__((section(".data"))) uint8_t mkt_unration = 1;   /* (Davide 26/11: the player's 6 + 6 lifted; 0 = the original) */

/* ---- 4.3 player transfer windows (Davide 26/11; MC 26/11: WINH in SMW5 format 5, code in MKTHOOK, 0 obj3 bytes) --
   With the CPU market on (not GAMEPLAY ORIGINALE) and mkt_win_on (FINESTRE MERCATO: fixed 1 in 4.3, no OPZIONI row
   and no MODOPT byte - MC option 3, 28/11; the row is parked in backlog-50 for Davide; 0 = any week, as 4.2, only by
   a poke in the harness' twins), the human's club follows its home's transfer windows and the weekly offers come only
   from clubs whose window is open:
   - a purchase (cseg_584D7, PlayerOffersOnSelect12's deal: the squad test `cmp D0, 30; jbe` -> mkt_neg_s): outside
     the human's window it takes the game's refusal path, message 2 (TOO_LARGE_SQUAD, that path's only user) with its
     two lines swapped for mkt_win_s while it is so - mkt_neg_c puts the game's back at every other deal. ACQUISTA
     GIOCATORE itself stays open (its PRIMAVERA button: youth signings any week, Davide 26/11), so BuyPlayerMenu's own
     count (MKT_BUYRET, its call's return) is never shut by a window;
   - purchases left (cseg_53EF9, mkt_pl_s) = 0 outside the human's window for the other callers: the weekly offers
     bring no player of theirs (cseg_5AB36's two purchase counts), a pending offer with a player of theirs is dropped
     at the next removal (cseg_547AC). Sales left are not touched: a sale is the BUYER's registration (FIFA RSTP: a
     club registers players only in its own association's period), so
   - the weekly offers' candidate clubs (cseg_5AB36's two `call cseg_5B3B5`, mkt_offp) lose the clubs whose own window
     is closed (CODEH: the team record's file code -> its home).
   Trials and youth signings never pass through these counts: any week, as before. Weeks: the current calendar entry's
   week byte (CAL[CAL_CUR + 1], split.week_of's frame: 8 a month from January), mod 96 = the week of the year; WINH's
   B / E are weeks of the year (cal.winh), a window across the year end has B > E: open iff (wk - B) mod 96 <= (E - B)
   mod 96. No WINH (SMW5 format 4) or a home past it: open (the 4.2 behaviour); FFh: no window (never open). */
extern uint8_t MKT_CAL[];               /* (the career calendar; gplay's CAL) */
extern volatile uint16_t MKT_CALCUR;    /* (the current entry's offset in it; gplay's CAL_CUR) */
extern char *MKT_CLUBMSG[];             /* (clubMessagesTable: message n's two lines at 2 (n - 1); 2 = TOO_LARGE_SQUAD,
                                           cseg_584D7's refusal only) */
extern uint8_t MKT_BUYRET[];            /* (BuyPlayerMenu's `call cseg_53EF9` + 5: the menu's own count) */
__attribute__((section(".data"))) uint8_t mkt_win_on = 1;     /* (fixed 1 in 4.3, no row: MC option 3; 0: any week, as 4.2) */
__attribute__((section(".data"))) char mkt_win_s[2][52] = { "SPIACENTI %a MA LA FINESTRA DI MERCATO",
                                                            "E' CHIUSA: NESSUN ACQUISTO FINO ALLA RIAPERTURA" };
                                                            /* (mkthook: the exe's language) */
__attribute__((section(".data"))) char *mkt_win_keep[2] = { 0, 0 };   /* (the game's message 2, kept at first use) */
__attribute__((section(".data"))) uint32_t mkt_win_shut = 0;          /* (the harness: purchases refused by a window) */

static int mkt_win_gate(void)           /* the windows apply: market on, not ORIGINALE, the row on */
{
    if (!mkt_ctx || !mkt_win_on)
        return 0;
#ifdef MKT_GM
    if (MKT_GMW == 1)
        return 0;
#endif
    return 1;
}

int mkt_win_open(uint32_t h)            /* home h's window open this week (WINH); 1 when unknown */
{
    const MktCtx *x = mkt_ctx;
    uint32_t wk = MKT_CAL[MKT_CALCUR + 1u] % 96u, k, b;
    const uint8_t *e;
    if (!x || !x->nh || h >= x->nh)
        return 1;
    e = x->winh + 4u * h;
    for (k = 0; k < 4; k += 2)
        if ((b = e[k]) != 0xFFu && (wk + 96u - b) % 96u <= (e[k + 1] + 96u - b) % 96u)
            return 1;
    return 0;
}

static uint32_t mkt_win_human(void)     /* the human's club's window is closed (the windows apply) */
{
    const MktCtx *x = mkt_ctx;
    return mkt_win_gate() && x->w.human && !mkt_win_open(x->w.cl[x->w.human - 1u].home);
}

int mkt_neg_c(void)                     /* cseg_584D7's squad test: 1 = refuse (a closed window), message 2 ours */
{
    uint32_t shut = mkt_win_human();
    if (!mkt_win_keep[0])
        mkt_win_keep[0] = MKT_CLUBMSG[2], mkt_win_keep[1] = MKT_CLUBMSG[3];
    MKT_CLUBMSG[2] = shut ? mkt_win_s[0] : mkt_win_keep[0];
    MKT_CLUBMSG[3] = shut ? mkt_win_s[1] : mkt_win_keep[1];
    mkt_win_shut += shut;
    return (int)shut;
}

int mkt_left(uint32_t buy, uint32_t ret)    /* 1: D2 = the room left (no ration) or 0 (a closed window); 0: the
                                               original. ret: the counter's caller (BuyPlayerMenu: never shut) */
{
    const MktCtx *x = mkt_ctx;
    uint32_t j = MKT_JOBS, room, n = MKT_NFM2;
    if (buy && ret != (uint32_t)(uintptr_t)MKT_BUYRET && mkt_win_human()) {
        MKT_D2 = 0;
        return 1;
    }
    if (!x || !mkt_unration)
        return 0;
#ifdef MKT_GM
    if (MKT_GMW == 1)
        return 0;
#endif
    room = MKT_CFMP_N - 16u * (7u - (j > 7 ? 7 : j));
    MKT_D2 = (uint16_t)(n >= room ? 0 : room - n > 99 ? 99 : room - n);
    return 1;
}

int mkt_offer_ok(void)                  /* cseg_5B3B5 kept the club at A0: 1 keep, 0 its window is closed */
{
    const MktCtx *x = mkt_ctx;
    const uint8_t *t = (const uint8_t *)(uintptr_t)MKT_REGS[8];
    uint32_t c, h;
    if (!mkt_win_gate() || !x->nh || (h = mkt_home(t)) == MKT_NOHOME || x->codeh[c = MKT_HCODE(h)] == 0xFFu)
        return 1;                       /* (43-mktswap: the club's window by its HOME file, as its club) */
    return mkt_win_open(x->codeh[c]);
}

__asm__(".globl mkt_acpp_b\nmkt_acpp_b:\n\tpushal\n\tpushl $0\n\tcall mkt_acpp_skip\n\taddl $4, %esp\n\ttestl %eax, %eax\n"
        "\tpopal\n\tjz MKT_ACPPB_PREV\n\tret\n");
__asm__(".globl mkt_acpp_s\nmkt_acpp_s:\n\tpushal\n\tpushl $1\n\tcall mkt_acpp_skip\n\taddl $4, %esp\n\ttestl %eax, %eax\n"
        "\tpopal\n\tjz MKT_ACPPS_PREV\n\tret\n");
__asm__(".globl mkt_pl_s\nmkt_pl_s:\n\tpushal\n\tpushl 32(%esp)\n\tpushl $1\n\tcall mkt_left\n\taddl $8, %esp\n\ttestl %eax, %eax\n\tpopal\n\tjz 1f\n"
        "\tmovw MKT_PLY, %ax\n\tcmpw $0, MKT_D2\n\tret\n1:\tmovw MKT_PLX, %ax\n\tjmp MKT_PL_BODY\n");
__asm__(".globl mkt_sl_s\nmkt_sl_s:\n\tpushal\n\tpushl $0\n\tpushl $0\n\tcall mkt_left\n\taddl $8, %esp\n\ttestl %eax, %eax\n\tpopal\n\tjz 1f\n"
        "\tmovw MKT_SLY, %ax\n\tcmpw $0, MKT_D2\n\tret\n1:\tmovw MKT_SLX, %ax\n\tjmp MKT_SL_BODY\n");

/* mkt_neg_s: cseg_584D7's `cmp D0, 30` (8 B, D0's fixup removed) -> `call mkt_neg_s; 3 x nop`, its `jbe` after: a
   closed window -> "above" (CF = ZF = 0: the game's refusal path, message 2 = ours), else the game's own compare */
__asm__(".globl mkt_neg_s\nmkt_neg_s:\n\tpushal\n\tcall mkt_neg_c\n\ttestl %eax, %eax\n\tpopal\n\tjz 1f\n"
        "\ttestl %esp, %esp\n\tret\n1:\tcmpw $30, MKT_REGS\n\tret\n");

/* ---- item (2) 7c, the negotiation time (Davide 24/11, translist-43-study.md §7c) -------------------------------
   timeToNegotiate (dseg_D6F24, a .CAR word) is 6 at a season start (cseg_8D839) and 2 after each match (cseg_2D553);
   each handled offer (OffersCommon's cseg_55F53 path) and each new own bid (PlayerOffersOnSelect12) takes 1, and at 0
   TRASFERIMENTI answers NO_MORE_TIME_TO_NEGOTIATE ("MORE TIME TO NEGOTIATE BEFORE OUR NEXT GAME") and the offers no
   longer blink: at most 2 deals between matches. Real football has no such limit inside a window. With the CPU market
   on and GAMEPLAY not ORIGINALE (item 1's gate) and mkt_negot 1, the two `sub timeToNegotiate, 1` (-> `call
   mkt_ttn_s; nop x 3`) take nothing: the word keeps the value the game gave it, so the menu, the blinking and the
   .CAR stay the game's own (no save change; an older exe reads a valid word). Market off / ORIGINALE / mkt_negot 0:
   the game's `sub`. The windows (mkt_neg_c / mkt_left) still refuse what they refuse. */
extern volatile uint16_t MKT_TTN;       /* (timeToNegotiate) */
__attribute__((section(".data"))) uint8_t mkt_negot = 1;      /* (Davide 24/11 7c: no 2-deal limit; 0 = the original) */

int mkt_ttn_c(void)                     /* 1: the deal takes no negotiation time */
{
    if (!mkt_ctx || !mkt_negot)
        return 0;
#ifdef MKT_GM
    if (MKT_GMW == 1)
        return 0;
#endif
    return 1;
}

/* mkt_ttn_s: OffersCommon's / PlayerOffersOnSelect12's `sub timeToNegotiate, 1` (8 B, its fixup removed); the
   instructions after them read no flag */
__asm__(".globl mkt_ttn_s\nmkt_ttn_s:\n\tpushal\n\tcall mkt_ttn_c\n\ttestl %eax, %eax\n\tpopal\n\tjnz 1f\n"
        "\tsubw $1, MKT_TTN\n1:\tret\n");

void MKT_OFFP_PREV(void);               /* (cseg_5B3B5, or what a site's call reached before) */
/* mkt_offp: cseg_5AB36's `call cseg_5B3B5` (two sites, the candidate clubs of a weekly offer): the game's test first
   (ZF = 1 keep); a kept club whose window is closed -> ZF = 0. Registers as the game's left them */
__asm__(".globl mkt_offp\nmkt_offp:\n\tcall MKT_OFFP_PREV\n\tjnz 1f\n\tpushal\n\tcall mkt_offer_ok\n\ttestl %eax, %eax\n"
        "\tpopal\n\tjz 2f\n\tcmpl %eax, %eax\n1:\tret\n2:\tpushl %eax\n\txorl %eax, %eax\n\tincl %eax\n\tpopl %eax\n\tret\n");

/* the age on screen, F1 (backlog-43 row 22, Davide 23/11 option B): the market rows - cseg_54116, one call per row,
   A6 + 4Ch its record (A6 != 0 there), A4 the club's name or 0 (no club column: VIS. SQUADRA's own club).
   1. mkt_age_nf = namefit's market site (cseg_54116's `call ExtractSurname` -> nf_mk, chained: MKT_NF_PREV): with an
      age, A4 -> "CLUB nn" (no club: "nn") for that call only (the game pushes / pops A4 around it), so nf_mk's room
      (the club entry's right edge - the name's x - 6 - width(A4) - width("()")) leaves the age its 15 px; and D0 (the
      game's character limit, 13 + the club's room) 3 less for the " nn": a name the game would keep whole (NICOLO
      CALABRESE, HELLAS VERONA: 16 = its limit) is cut and namefit measures it, else it runs into "(CLUB) nn" (tour-43 8);
   2. mkt_age_f1 = the club builder's `cmp A4, 0` (7 B, its fixup removed): with an age, the club entry (A0, hidden by
      the game just before) gets "(CLUB) nn" / "nn" in its own 70-B STDMENUTEXT buffer and is shown, ZF = 1 (the
      game's builder skipped: A1 / A2 are dead after it); no age: the game's compare, its builder as before. */
void MKT_NF_PREV(void);
__attribute__((section(".data"))) static uint8_t mkt_age_nfb[32] = { 0 };

__attribute__((noinline)) static void mkt_age_txt(uint8_t *o, const uint8_t *club, uint32_t open, int32_t a)
{
    uint32_t k;
    if (club) {
        if (open)
            *o++ = '(';
        for (k = 0; k < 24 && club[k]; k++)
            *o++ = club[k];
        if (open)
            *o++ = ')';
        *o++ = ' ';
    }
    *o++ = (uint8_t)('0' + a / 10);
    *o++ = (uint8_t)('0' + a % 10);
    *o = 0;
}

static int32_t mkt_age_row(void)       /* (cseg_54116's row: A6 + 4Ch its record) */
{
    return mkt_age((const uint8_t *)(uintptr_t)MKT_REGS[14] + 0x4C);
}

void mkt_age_nf_c(void)
{
    int32_t a = mkt_age_row();
    if (a >= 0) {
        mkt_age_txt(mkt_age_nfb, (const uint8_t *)(uintptr_t)MKT_REGS[12], 0, a);
        MKT_REGS[12] = (uint32_t)(uintptr_t)mkt_age_nfb;
        *(uint16_t *)MKT_REGS -= 3;             /* (" nn": the game's limit 3 less; D0 = 13 + 16 - length(club) >= 13) */
    }
}

int mkt_age_f1_c(void)
{
    uint8_t *e = (uint8_t *)(uintptr_t)MKT_REGS[8];
    int32_t a = mkt_age_row();
    if (a < 0)
        return 0;
    mkt_age_txt(*(uint8_t **)(e + 0x26), (const uint8_t *)(uintptr_t)MKT_REGS[12], 1, a);
    *(uint16_t *)(e + 4) = 0;
    return 1;
}

/* F2 / F3 (option B's toggle): the price column of the squad screens (SquadAfterDrawCommon, DrawPlayerEntries) and of
   the tactics list (EditTacticsAfterDrawPlayerNames) - each `call cseg_247C8` (A0 = A6 the row's player, its record at
   + 4Ch; A1 -> fundsBuffer, the text) -> mkt_age_px: the price text first (MKT_PX_PREV), then with mkt_age_on (1 = the
   age column: the OPTIONS row COLONNA GIOCATORI, below) and an age, the text = 'nn'. National teams (cseg_3E04F) untouched. */
void MKT_PX_PREV(void);
__attribute__((section(".data"))) uint16_t mkt_age_on = 0;   /* (a word: the OPTIONS row's string table reads it) */

void mkt_age_link(void);

void mkt_age_px_c(uint32_t a0, uint8_t *txt)
{
    mkt_age_link();
    int32_t a = mkt_age_on ? mkt_age((const uint8_t *)(uintptr_t)a0 + 0x4C) : -1;
    if (a >= 0)
        mkt_age_txt(txt, 0, 0, a);
}

__asm__(".globl mkt_age_px\nmkt_age_px:\n\tpushl MKT_REGS+36\n\tpushl MKT_REGS+32\n\tcall MKT_PX_PREV\n\tpushfl\n"
        "\tpushal\n\tpushl 40(%esp)\n\tpushl 40(%esp)\n\tcall mkt_age_px_c\n\taddl $8, %esp\n\tpopal\n\tpopfl\n"
        "\tleal 8(%esp), %esp\n\tret\n");
__asm__(".globl mkt_age_nf\nmkt_age_nf:\n\tpushfl\n\tpushal\n\tcall mkt_age_nf_c\n\tpopal\n\tpopfl\n\tjmp MKT_NF_PREV\n");
__asm__(".globl mkt_age_f1\nmkt_age_f1:\n\tpushal\n\tcall mkt_age_f1_c\n\ttestl %eax, %eax\n\tpopal\n\tjz 1f\n"
        "\tcmpl %eax, %eax\n\tret\n1:\n\tcmpl $0, MKT_REGS+48\n\tret\n");

/* COLONNA GIOCATORI: VALORE / ETA' (Davide 24/11 via MC: an OPTIONS row, not a button). difficulty.py's df_add (GMODE,
   the OPTIONS init / return) calls df_agenop after the GAMEPLAY row (entries NB / NB+1, one source row below the
   game's bottom row) -> jmp mkt_opt_row (mkthook): entries NB+2 / NB+3 = copies of them one source row further down,
   GAMEPLAY's value -> ours -> what was below it (the up / down links, both sets), the menu's count and end + 2 entries;
   df_add's re-layout then puts the 10 rows at its pitch. Our value: the string table on mkt_age_on (0 VALORE, 1 ETA',
   the game's switch type copied with the row), fire -> mkt_opt_tog (as the game's own switches: xor 1, DrawMenuItem).
   Saved with the career, no new item: MKT0's ageing byte bit 1 (bit 0 = AGEING; every reader masks & 1). A load sets
   the row from it (a .CAR without MKT0: VALORE); a new career keeps the session's value (mkt_age_sh, as cpucards'
   CC_SH): mkt_age_new after mkt_new zeroed the item. Not under SWOS++ (df_add adds no row there). */
#define ME16(e, o) (*(uint16_t *)((e) + (o)))   /* MenuEntry, 38h B: +2 ordinal, +0Ah / +0Bh up / down (+12h / +13h
                                                   the second set), +14h x, +16h y, +18h w, +1Ah h, +26h text, +2Ah fire */
#ifndef MKT_OPT_SRCP
#define MKT_OPT_SRCP 12u                         /* (difficulty.SRCP, the source rows' pitch: mkthook passes it) */
#endif
#ifndef MKT_OPT_NB
#define MKT_OPT_NB 20u                           /* (difficulty.NB: GAMEPLAY's entries NB / NB+1, the last ones) */
#endif
void MKT_DRAWITEM(void);
void mkt_opt_tog(void);
__attribute__((section(".data"))) uint16_t mkt_age_sh = 0;
__attribute__((section(".data"))) char mkt_opt_s[3][20] = { "COLONNA GIOCATORI", "VALORE", "ETA'" };  /* (mkthook: the
                                                   exe's language) */
__attribute__((section(".data"), aligned(4))) uint8_t mkt_opt_tab[16] = { 0 };  /* {dd var, dw first, dd s0, dd s1} */

static void mkt_age_set(uint32_t v)
{
    mkt_age_on = mkt_age_sh = (uint16_t)(v & 1u);
    mkt_item.ageing = (uint8_t)((mkt_item.ageing & ~2u) | (v & 1u) << 1);
}

int mkt_opt_row_c(uint8_t *m)
{
    uint32_t nb = ME16(m, 0x10), k;
    uint8_t *e = m + 0x16 + nb * 0x38, *g = e - 2 * 0x38, *v = e + 0x38, *c;
    if (nb != MKT_OPT_NB + 2 || *(uint8_t **)(m + 0x12) != e)
        return 0;                       /* (the count / end as df_add left them, our row not in yet) */
    for (k = 0; k < 2 * 0x38; k++)
        e[k] = g[k];
    ME16(e, 2) = (uint16_t)nb;
    ME16(v, 2) = (uint16_t)(nb + 1);
    ME16(e, 0x16) = (uint16_t)(ME16(e, 0x16) + MKT_OPT_SRCP);
    ME16(v, 0x16) = (uint16_t)(ME16(v, 0x16) + MKT_OPT_SRCP);
    *(uint8_t **)(mkt_opt_tab + 0) = (uint8_t *)&mkt_age_on;
    *(uint16_t *)(mkt_opt_tab + 4) = 0;
    *(char **)(mkt_opt_tab + 6) = mkt_opt_s[1];
    *(char **)(mkt_opt_tab + 10) = mkt_opt_s[2];
    *(char **)(e + 0x26) = mkt_opt_s[0];
    *(uint8_t **)(v + 0x26) = mkt_opt_tab;
    *(void (**)(void))(v + 0x2A) = mkt_opt_tog;
    v[0x0A] = v[0x12] = (uint8_t)(nb - 1);         /* GAMEPLAY's value (nb - 1) -> ours -> what was below it */
    v[0x0B] = v[0x13] = g[0x38 + 0x0B];
    g[0x38 + 0x0B] = g[0x38 + 0x13] = (uint8_t)(nb + 1);
    if (v[0x0B] != 0xFF) {
        c = m + 0x16 + v[0x0B] * 0x38u;
        if (c[0x0A] == nb - 1)
            c[0x0A] = (uint8_t)(nb + 1);
        if (c[0x12] == nb - 1)
            c[0x12] = (uint8_t)(nb + 1);
    }
    ME16(m, 0x10) = (uint16_t)(nb + 2);
    *(uint8_t **)(m + 0x12) = e + 2 * 0x38;
    return 1;
}

void mkt_age_load(void)                 /* (engine.after_load: the .CAR's bit, VALORE without MKT0) */
{
    mkt_age_set(mkt_item.ageing >> 1);
}

void mkt_age_new(void)                  /* (engine.after_new, after mkt_new zeroed / set the item: the session's value) */
{
    mkt_age_set(mkt_age_sh);
}

void mkt_opt_tog_c(void)
{
    mkt_age_set(mkt_age_on ^ 1u);
}

/* FIRE on the team name (Davide 24/11 via Regia, "toggle ricordato"): on the pre-match screen (playMatchMenu, kitcolors'
   copy: onInit PlayMatchMenuInit; team name entry 1, first player 13, whose up is KITS 68) and the career squad screen
   (squadMenu, bteam's copy: its rows' after-draw SquadAfterDrawCommon; team name 2, first player 28, up none) the name toggles VALORE / ETA' -
   the OPTIONS row's state (mkt_age_set: shared and saved), then DrawMenu (the list, and the tactics list after it, show
   the new column). Set up from mkt_age_px (the list's first price draw, before any input) on g_currentMenu: the name
   gets fire (mkt_name_tog, the control mask of the screen's fire-only entry 9) and down -> the first player; that
   player's up -> the name when it has none (squad), else the entry above it (KITS) gets right -> the name and the name
   left -> it. Market careers only (mkt_ctx); a name with someone else's fire (SWOS++ / a later hook): untouched. In the
   original neither name has a fire (packed entries without type 13) nor a link (no type 2). */
extern uint8_t MKT_CURMENU[];
void MKT_PMINIT(void);
void MKT_SADC(void);
void MKT_DRAWMENU(void);
void mkt_name_tog(void);
#define MKT_ME(m, i) ((m) + 0x16 + (uint32_t)(i) * 0x38u)

void mkt_age_link(void)
{
    uint8_t *m = MKT_CURMENU, *t, *r, *k;
    uint32_t n = ME16(m, 0x10), name, row;
    void (*init)(void) = *(void (**)(void))m, (**fire)(void);
    if (!mkt_ctx)
        return;
    if (init == MKT_PMINIT)
        name = 1, row = 13;
    else if (n > 28 && *(void (**)(void))(MKT_ME(m, 28) + 0x34) == MKT_SADC)
        name = 2, row = 28;             /* (bteam's copy wraps SquadInit: the rows' after-draw tells the squad screen) */
    else
        return;
    if (n <= row)
        return;
    t = MKT_ME(m, name), r = MKT_ME(m, row), fire = (void (**)(void))(t + 0x2A);
    if (*fire != mkt_name_tog) {
        if (*fire || !ME16(MKT_ME(m, 9), 0x2E))
            return;
        *fire = mkt_name_tog;
        ME16(t, 0x2E) = ME16(MKT_ME(m, 9), 0x2E);
    }
    t[0x0B] = (uint8_t)row;
    if (r[0x0A] == 0xFF)
        r[0x0A] = (uint8_t)name;
    else if (r[0x0A] != name && r[0x0A] < n && (k = MKT_ME(m, r[0x0A]))[0x09] == 0xFF)
        k[0x09] = (uint8_t)name, t[0x08] = r[0x0A];
}

__asm__(".globl mkt_name_tog\nmkt_name_tog:\n\tpushal\n\tcall mkt_opt_tog_c\n\tpopal\n\tjmp MKT_DRAWMENU\n");
__asm__(".globl mkt_opt_row\nmkt_opt_row:\n\tpushal\n\tpushl %ebx\n\tcall mkt_opt_row_c\n\taddl $4, %esp\n\tpopal\n\tret\n");
__asm__(".globl mkt_opt_tog\nmkt_opt_tog:\n\tpushal\n\tcall mkt_opt_tog_c\n\tpopal\n\tjmp MKT_DRAWITEM\n");

/* ---- item (3) 7d, your transfer list of up to 32 (Davide 24/11; MC 26/11 translist-43-study.md §8, 28/11 GO) ---------
   The game keeps the list as numPlayersOnTransferMarket + playersOnTransferMarket[5] (squad places 0..31) in the .CAR
   fixed part. mkthook.xl_sites retargets the game's 27 references (study §10) to mkt_xl_n / mkt_xl here, except:
   - the 4 caps `cmp word [n], 5` (PutPlayerOnMarketMenu x 2, CheckNumPlayersOnTransferMarket, cseg_540A0) ->
     mkt_xl_cap_s: ZF = the list is full, at mkt_xl_capz's cap: 5, or with the market on and not ORIGINALE (mkt_xl_wide)
     max(5, min(32, careerNumPlayers - XL_MIN)) - the original 5 for squads up to 21;
   - the 2 resets `mov word [n], 0` (cseg_8CB18 InitCareer, cseg_942F2 the job change) -> mkt_xl_rst_s (+ the masked
     tail and the window);
   - TransferMarketAfterDrawCommon's `mov ax, [n]` (rows 9..13) -> mkt_xl_row_s: its row + the window mkt_xl_off.
   TransferMarketCommon's `sub word [D7], ax` (the row picked) -> mkt_xl_sel_s (+ the window: playerSelected is an
   index in the list) and its `add word [D0], 9` (the old selection redrawn) -> mkt_xl_old_s (- the window).
   The window: on the transfer market menu (g_currentMenu's onInit = TransferMarketInit) with more than 5 listed,
   DOWN on the 5th row moves it one place on, UP on the 1st one place back (mkt_xl_mdir, chained in front of MenuProc's
   direction store - benchx's bx_mdir), the selection cleared (CheckIfPlayerSelected), the menu redrawn; the rows
   show the list's numbers (the game's D6 + 1).
   GAMEPLAY ORIGINALE (or the market off) with more than 5 listed (MC 28/11): the first 5 count, the others stay
   inert in mkt_xh (the masked tail) and come back with PERSONALIZZATO (mkt_xl_sync: at TransferMarketInit's
   CheckNum call, before the weekly offers cseg_5A90B and before a save); a player who leaves the squad leaves the
   tail too (cseg_5400D's first call, mkt_xl_rm_s); a player listed again while masked is not doubled.
   The .CAR keeps the first min(n, 5) entries (mkt_xl_save, engine.before_save: an older exe reads a valid list);
   every career load starts from them (mkt_xl_load, engine.after_process after mkt_loaded); NAME.MKT's host tail
   (HOSTX, engine ABI 12, MC 28/11) brings the whole list: tag MKT_HT_XLIST = u16 n + XL_MAX words, n the visible
   count, the masked tail after them (n + tail <= XL_MAX, the rest 0xFFFF). Taken only when the market came on from
   that NAME.MKT (mkt_ctx set after mkt_loaded: any refusal or market-off load ends in mkt_stop, mkt_ctx 0), its entries are places of the squad and its first min(n, 5) are the .CAR's - any other
   tag stays as read (a later exe's), a bad XLIST is ignored: the .CAR's 5. */
#define XL_MAX 32u
#ifndef XL_MIN
#error "XL_MIN: swreg.mkt_flags() (the squad minimum, MC 28/11: 11 + the original bench of 5)"
#endif
extern volatile uint16_t MKT_XLN0;      /* (numPlayersOnTransferMarket, the .CAR's) */
extern volatile uint16_t MKT_XLT0[5];   /* (playersOnTransferMarket, the .CAR's) */
extern volatile uint16_t MKT_CNP;       /* (careerNumPlayers) */
void MKT_TMINIT(void);                  /* (TransferMarketInit: the transfer market menu's onInit) */
void MKT_CHKN_PREV(void);               /* (TransferMarketInit's call CheckNumPlayersOnTransferMarket's target) */
void MKT_OFFW_PREV(void);               /* (cseg_5A8DE's call cseg_5A90B's target: the weekly offers) */
void MKT_FAE_PREV(void);                /* (cseg_5400D's first call: cseg_53FAE, the listed search) */
void MKT_MDIR_PREV(void);               /* (MenuProc's direction store's call: benchx's bx_mdir) */
void MKT_CIPS(void);                    /* (CheckIfPlayerSelected) */
__attribute__((section(".data"))) uint16_t mkt_xl_n = 0;              /* (the game's count: the visible entries) */
__attribute__((section(".data"))) uint16_t mkt_xl[XL_MAX] = { 0xFFFFu };  /* (the list; the masked tail at mkt_xl_hs) */
__attribute__((section(".data"))) uint16_t mkt_xl_hs = 0;             /* (the masked tail: mkt_xl[hs .. hs + xh_n)) */
__attribute__((section(".data"))) uint16_t mkt_xh_n = 0;
__attribute__((section(".data"))) uint16_t mkt_xl_off = 0;            /* (the window's first entry) */
__attribute__((section(".data"))) uint8_t mkt_xl_on = 1;              /* (0: the original 5 everywhere) */

static uint32_t mkt_xl_wide(void)       /* lists of up to 32: market on, not ORIGINALE */
{
    if (!mkt_ctx || !mkt_xl_on)
        return 0;
#ifdef MKT_GM
    if (MKT_GMW == 1)
        return 0;
#endif
    return 1;
}

int mkt_xl_capz(void)                   /* 0: full (the game's ZF = 1 at `cmp n, 5`). A masked tail sits right after the
                                           visible entries: the cap never reaches it (the game appends at mkt_xl[n]) */
{
    uint32_t c = 5;
    if (mkt_xl_wide() && !mkt_xh_n) {
        c = MKT_CNP > XL_MIN ? MKT_CNP - XL_MIN : 0;
        c = c < 5 ? 5 : c > XL_MAX ? XL_MAX : c;
    }
    return mkt_xl_n < c;
}

void mkt_xl_sync(void)                  /* visible = the first 32 (5 masked) of the list + its tail, duplicates dropped */
{
    uint32_t n = mkt_xl_n, k = n, i, j, h = mkt_xh_n, hs = mkt_xl_hs, lim = mkt_xl_wide() ? XL_MAX : 5;
    if (hs < n || hs + h > XL_MAX)      /* (the game appends only below hs: n <= hs; else no tail) */
        h = 0, hs = n;
    if (n > lim) {                      /* masked now: the visible past lim join the tail's front (contiguous) */
        if (hs != n)
            h = 0;
        h += n - lim, hs = lim, k = n = lim;
    }
    for (i = hs; i < hs + h; i++) {     /* the tail down to n (hs >= n: never overwrites what it still reads) */
        for (j = 0; j < k && mkt_xl[j] != mkt_xl[i]; j++)   /* (the visible + the tail moved so far) */
            ;
        if (j == k)
            mkt_xl[k++] = mkt_xl[i];
    }
    if (k > lim)
        n = lim;
    else
        n = k;
    mkt_xl_n = (uint16_t)n, mkt_xl_hs = (uint16_t)n, mkt_xh_n = (uint16_t)(k - n);
    if (mkt_xl_off + 5u > n)
        mkt_xl_off = (uint16_t)(n > 5 ? n - 5 : 0);
}
void mkt_xl_rm_c(void)                  /* cseg_5400D (D1 = the place leaving the list): out of the tail too */
{
    uint32_t v = MKT_REGS[1] & 0xFFFF, i, k = mkt_xl_hs, e = k + mkt_xh_n;
    for (i = k; i < e && i < XL_MAX; i++)
        if (mkt_xl[i] != v)
            mkt_xl[k++] = mkt_xl[i];
    mkt_xh_n = (uint16_t)(k - mkt_xl_hs);
}

int mkt_xl_dir(uint32_t dir)            /* MenuProc's move (2 up, 3 down): 1 = the window moved */
{
    const uint8_t *m = MKT_CURMENU, *e;
    uint32_t n = mkt_xl_n, row;
    if (*(const uint32_t *)m != (uint32_t)(uintptr_t)MKT_TMINIT || n <= 5 || n > XL_MAX)
        return 0;
    if (!(e = *(const uint8_t *const *)(m + 0x0C)))
        return 0;
    row = (uint32_t)*(const uint16_t *)(e + 2) - 9u;
    dir &= 0xFFFF;
    if (dir == 3 && row == 4 && mkt_xl_off + 5u < n)
        mkt_xl_off++;
    else if (dir == 2 && row == 0 && mkt_xl_off)
        mkt_xl_off--;
    else
        return 0;
    return 1;                           /* (playerSelected kept: an absolute index, row + window -
                                           the buttons below the rows are reached through the scroll) */
}

#define XL_TLV (3u + 2u + 2u * XL_MAX)  /* (the XLIST item: tag, len, n, the words) */

static uint8_t *mkt_ht_find(uint8_t *t, uint32_t n, uint32_t tag)   /* a tag's item in a host tail, or 0 */
{
    uint32_t o = 0;
    while (o + 3u <= n) {
        if (t[o] == tag)
            return t + o;
        o += 3u + (t[o + 1] | (uint32_t)t[o + 2] << 8);
    }
    return 0;                           /* (the engine kept a whole chain only: no partial item) */
}

void mkt_xl_load(void)                  /* (engine.after_process, after mkt_loaded) the .CAR's list, then NAME.MKT's */
{
    uint32_t n = MKT_XLN0 > 5 ? 5 : MKT_XLN0, i, m, h;
    const uint8_t *t;
    for (i = 0; i < n; i++)
        mkt_xl[i] = MKT_XLT0[i];
    mkt_xl_n = mkt_xl_hs = (uint16_t)n, mkt_xh_n = 0, mkt_xl_off = 0;
    if (!mkt_ctx                        /* (mkt_load_car: a refused / missing NAME.MKT or no market -> mkt_stop) */
        || !(t = mkt_ht_find(mkt_ctx->h.htail, mkt_ctx->h.htail_len, MKT_HT_XLIST)) || (t[1] | t[2] << 8) != XL_TLV - 3u)
        return;
    t += 3, m = t[0] | t[1] << 8;
    for (h = 0; h < XL_MAX && (t[2 + 2 * h] | t[3 + 2 * h] << 8) != 0xFFFFu; h++)
        if ((t[2 + 2 * h] | t[3 + 2 * h] << 8) >= XL_MAX)
            return;                     /* (not a place of the squad: the .CAR's 5) */
    if (m > h || m < n || (m < 5 && m != n))
        return;
    for (i = 0; i < n; i++)
        if ((t[2 + 2 * i] | t[3 + 2 * i] << 8) != mkt_xl[i])
            return;                     /* (another list than the .CAR's: an older exe saved it since) */
    for (i = 0; i < h; i++)
        mkt_xl[i] = (uint16_t)(t[2 + 2 * i] | t[3 + 2 * i] << 8);
    mkt_xl_n = (uint16_t)m, mkt_xl_hs = (uint16_t)m, mkt_xh_n = (uint16_t)(h - m);
    mkt_xl_sync();                      /* (masked again if ORIGINALE / the market's mode says so) */
}

void mkt_xl_save(void)                  /* (engine.before_save) the list's first 5 into the .CAR's, all of it into HOSTX */
{
    uint32_t i, n, o, e, k;
    uint8_t *t, *p;
    mkt_xl_sync();
    MKT_XLN0 = (uint16_t)(mkt_xl_n < 5 ? mkt_xl_n : 5);
    for (i = 0; i < MKT_XLN0; i++)
        MKT_XLT0[i] = mkt_xl[i];
    if (!mkt_ctx)
        return;
    t = mkt_ctx->h.htail, n = mkt_ctx->h.htail_len;
    if (n > MKT_HT_MAX)
        n = 0;
    for (o = 0; o + 3u <= n; o = e) {   /* (the old XLIST out, the other tags kept in their order) */
        e = o + 3u + (t[o + 1] | (uint32_t)t[o + 2] << 8);
        if (t[o] == MKT_HT_XLIST) {
            for (k = e; k < n; k++)
                t[o + k - e] = t[k];
            n -= e - o, e = o;
        }
    }
    if (n + XL_TLV > MKT_HT_MAX)
        n = 0;                          /* (no room: the others dropped - never with today's tags) */
    p = t + n, k = mkt_xl_n + mkt_xh_n;
    p[0] = MKT_HT_XLIST, p[1] = (uint8_t)(XL_TLV - 3u), p[2] = 0, p[3] = (uint8_t)mkt_xl_n, p[4] = 0;
    for (i = 0; i < XL_MAX; i++) {
        uint32_t v = i < k ? mkt_xl[i] : 0xFFFFu;
        p[5 + 2 * i] = (uint8_t)v, p[6 + 2 * i] = (uint8_t)(v >> 8);
    }
    mkt_ctx->h.htail_len = (uint16_t)(n + XL_TLV);
}

__asm__(".globl mkt_xl_cap_s\nmkt_xl_cap_s:\n\tpushal\n\tcall mkt_xl_capz\n\ttestl %eax, %eax\n\tpopal\n\tret\n");
__asm__(".globl mkt_xl_rst_s\nmkt_xl_rst_s:\n\tmovw $0, mkt_xl_n\n\tmovw $0, mkt_xl_hs\n\tmovw $0, mkt_xh_n\n\tmovw $0, mkt_xl_off\n\tret\n");
__asm__(".globl mkt_xl_row_s\nmkt_xl_row_s:\n\tmovw mkt_xl_off, %ax\n\taddw %ax, MKT_REGS+24\n\tmovw mkt_xl_n, %ax\n\tret\n");
__asm__(".globl mkt_xl_sel_s\nmkt_xl_sel_s:\n\tsubw %ax, MKT_REGS+28\n\tmovw mkt_xl_off, %ax\n\taddw %ax, MKT_REGS+28\n\tret\n");
__asm__(".globl mkt_xl_old_s\nmkt_xl_old_s:\n\tpushl %eax\n\taddw $9, MKT_REGS\n\tmovw mkt_xl_off, %ax\n\tsubw %ax, MKT_REGS\n"
        "\tpopl %eax\n\tret\n");
__asm__(".globl mkt_xl_tmi_s\nmkt_xl_tmi_s:\n\tpushal\n\tcall mkt_xl_sync\n\tmovw $0, mkt_xl_off\n\tpopal\n\tjmp MKT_CHKN_PREV\n");
__asm__(".globl mkt_xl_offw_s\nmkt_xl_offw_s:\n\tpushal\n\tcall mkt_xl_sync\n\tpopal\n\tjmp MKT_OFFW_PREV\n");
__asm__(".globl mkt_xl_rm_s\nmkt_xl_rm_s:\n\tpushal\n\tcall mkt_xl_rm_c\n\tpopal\n\tjmp MKT_FAE_PREV\n");
/* mkt_xl_mdir: MenuProc's direction store (`mov [D6], ax`, benchx's `call bx_mdir; nop`): the window moved -> the
   store, the selection's buttons (CheckIfPlayerSelected), the whole menu redrawn (not back into MenuProc's next-entry
   search, as bx_mdir); else bx_mdir (MKT_MDIR_ORIG: no benchx - the store itself) */
__asm__(".globl mkt_xl_mdir\nmkt_xl_mdir:\n\tpushal\n\tpushl %eax\n\tcall mkt_xl_dir\n\taddl $4, %esp\n\ttestl %eax, %eax\n"
        "\tpopal\n\tjz 1f\n\tmovw %ax, MKT_REGS+24\n\tpushal\n\tcall MKT_CIPS\n\tpopal\n\taddl $4, %esp\n\tjmp MKT_DRAWMENU\n"
#ifdef MKT_MDIR_ORIG
        "1:\tmovw %ax, MKT_REGS+24\n\tret\n");
#else
        "1:\tjmp MKT_MDIR_PREV\n");
#endif
#endif
