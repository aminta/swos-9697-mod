/* The other confederations' club cups of a world career (World 2026-27): CONMEBOL, CONCACAF, AFC, CAF, OFC, FIFA.

   Compiled twice: for the game (tools/cobj.py: i686 freestanding, linked into an obj1 cave, called from the season
   end's asm, conti.py) and natively for the tests (tools/conti.py --test: ctypes). Every cup is data (conti.py packs
   internal/conti/<conf>.format.json + .access.json into CT_SPEC): its rounds (knockout / groups), draws, routes
   (winners, losers, group places -> another round, possibly of another cup), the access lists per association
   (league places, the cup winner, Apertura / Clausura champions, 'the next club not yet in'), the holders' places.

   ct_season(): one whole edition of every cup from the world's tables (CT_IN, filled per country at the season
   end): the entrants, then every round in calendar order (month, cup, round), draws seeded by the confederation's
   ranking, matches simulated by strength; the winners become the next edition's holders (CT_ST, in the save). The
   career club's own rounds (segments in slot 3) use the same round steps (ct_round) later. */

#include "conti.h"

/* the compiler's own calls (zeroing / copying loops): freestanding, no library in the exe */
void *memset(void *d, int c, unsigned n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
void *memcpy(void *d, const void *s, unsigned n) { u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }

const u8 *CT_SPEC;
u16 *CT_LP[NCUP];                       /* each cup's contest team list in the exe (its main round, drawn order: the
                                           slot-3 chain finds the career club there at the next season start), 0 = none */
struct ct_in CT_IN;
struct ct_state CT_ST;
struct ct_out CT_OUT;
struct ct_ed CT_ED;
#define ED_R 4                          /* (CT_ED.pad: an edition made from 4.1.1 on - pts() / draw_groups) */
#define ND_MARK 0xFF                    /* (CT_OUT.res[c][r][0] of a round with no entrants: not drawn, P7) */
#define ED_S 8                          /* (CT_ED.pad, 4.2 P7: an edition made from 4.2 on, after season 1 - its group
                                           draws by the rules library, ct_sdraw: clash-free whenever a draw exists) */
struct ct_seg CT_SEG;
#ifdef NATIVE
u8 CT_W = 0xFF;                         /* the ACTIVE world (4.2 ctworld: the career's world byte, the glue writes it at
                                           every season end - conti.py ct_ctry / ct_fill; 0xFF: the spec's own world,
                                           the native tests' default) */
#else
u8 CT_W;
#endif
#ifdef NATIVE
const u8 *CT_S1;
const u8 *CT_S1R0, *CT_S1H0, *CT_RK;
u8 CT_NOR;                              /* (conti.season1_old: the build's run of a 4.1 edition, ED_R off) */
u8 CT_NOS;                              /* (4.2 P7: an edition as 4.1.1 made it, ED_S off - the old-save tests) */
int ct_place(int m, int ng, int gs, int mode, u16 *x, u8 *v, u8 *k, const u8 *as, u32 *rng, int tag);   /* (ctdraw.c) */
#define SDRAW ct_place
u32 CT_NCLASH, CT_NGDRAW;               /* (4.2 P7 native tests: group draws made / with a clash, both draw paths) */
#else
int (*CT_SDRAW)(int, int, int, int, u16 *, u8 *, u8 *, const u8 *, u32 *, int) __attribute__((section(".data"))) = 0;
                                        /* (4.2 P7: ctdraw.c's ct_place in obj4 - conti.py sdraw_patch; 0 = not linked) */
#define SDRAW CT_SDRAW
const u8 *CT_S1 __attribute__((section(".data"))) = 0;   /* (4.0.6 B2: the season-1 block, obj3) */
const u8 *CT_S1R0 __attribute__((section(".data"))) = 0; /* (4.1.1: the 4.1 build's season-1 block and its 2027 winners,
                                           obj3, for a season-1 edition saved before ED_R: it replays as it began) */
const u8 *CT_S1H0 __attribute__((section(".data"))) = 0;
const u8 *CT_RK __attribute__((section(".data"))) = 0;   /* (4.1.1: the ranking - u16 count, then team word, points -
                                           in obj4 when set: obj1 / obj3 had no room) */
#endif
#ifdef NATIVE
struct ct_grec *CT_GREC;
#else
struct ct_grec *CT_GREC __attribute__((section(".data"))) = 0;   /* (ctgame.c's replay only: obj1 data, not obj2) */
#endif
static u8 *g_gr;                        /* the round being kept (NULL: none) */
static int g_gk;                        /* its first byte of the tie / group in play */
static int g_stop, g_fv;
static int g_live = -1;                 /* 4.1.1: the cup whose game contest the career club is still alive in (-1 none) */

/* --- the spec ----------------------------------------------------------------------------------------------------- */
static u8 ncup, na, fcup, frnd;         /* (test builds, CONTI_FORCE: the career club into this cup's round) */
#define FORCING (fcup < ncup || gid[ncup + 1] < ncup)   /* (test builds: CONTI_FORCE / CONTI_FORCE2 set) */
static const u8 *cupr[NCUP];            /* first round of each cup */
static u8 nrd[NCUP];
static const u8 *acc;                   /* access entries: assoc, cup, round, code */
static u16 nacc;
static const u8 *hol;                   /* holders: src cup (0xFF: the UEFA Champions League's, the game's), dst cup,
                                           dst round | 0x80 own place | 0x40 even / 0x20 odd editions only, its slot */
static u16 g_uefa;                      /* the UEFA Champions League holder's team word (ct_go) */
static u8 nhol;
static const u8 *afile;                 /* each association's league team file: a u16, 0xFFFF = no league in this
                                           build's world (a guest association, one with no pack) - a team file is
                                           0..255 and every value is a real one (TEAM.000: the 1996-97 Albania), so
                                           'none' cannot be a byte. Read through AFILE only */
#define AFILE(a) (afile[2 * (a)] | afile[2 * (a) + 1] << 8)   /* (0xFFFF: none) */
static const u8 *rk;                    /* ranking: team word, points (u16 each) */
static const u8 *gu;                    /* guests (clubs of associations not in the world): word, assoc, -, str */
static u16 ngu;
static const u8 *areg, *s1h, *wfile, *gid, *s1e;
static u8 sw;                           /* the world the spec's files are of (its tail byte; 0xFF: none - a test spec) */
static u8 con[NCUP];                    /* ct_wcups: the cup plays the edition being made */
static u16 GI[256];                     /* a guest's club index this season */
static u16 nrk;
#define RND(c, r) (cupr[c] + (r) * RB)

static void parse(void) {
    const u8 *p = CT_SPEC;
    ncup = p[0]; na = p[1]; fcup = p[2]; frnd = p[3];
    p += 4;
    for (int c = 0; c < ncup; c++) {
        nrd[c] = p[0];
        cupr[c] = p + 4;
        p += 4 + nrd[c] * RB;
    }
    nacc = p[0] | p[1] << 8;
    acc = p + 2;
    p += 2 + 4 * nacc;
    nhol = p[0];
    hol = p + 1;
    p += 1 + 4 * nhol;
    afile = p;
    p += 2 * na;
    nrk = p[0] | p[1] << 8;
    rk = p + 2;
    p += 2 + 4 * nrk;
    if (CT_RK) { nrk = CT_RK[0] | CT_RK[1] << 8; rk = CT_RK + 2; }   /* (4.1.1: the exe's table in obj4, the spec's empty) */
    ngu = p[0] | p[1] << 8;             /* guest clubs: team word, association, strength (8 B each) */
    gu = p + 2;
    p += 2 + 8 * ngu;
    areg = p;                           /* each association's region (a league stage's group: ACLE West 0 / East 1) */
    p += na;
    wfile = p;                          /* the world's team files (a bitmap): the UEFA holder must be one of them */
    p += 32;
    s1h = p;                            /* each cup's 2027 edition winner (the build's run): the first holders */
    p += 8 * ncup;
    gid = p;                            /* each cup's group contest id in the exe (0: none) */
    sw = gid[ncup + 3];                 /* (after CONTI_GPLACE's byte and CONTI_FORCE2's two: the spec's world) */
    s1e = CT_S1 && CT_S1[0] == 'S' && CT_S1[1] == '1' ? CT_S1 : 0;   /* 4.0.6 B2: the season-1 edition (the build's,
                                           obj3: conti.s1_patch), else none */
    if (CT_ED.mark == 0x4543 && !(CT_ED.pad & ED_R) && CT_S1R0 && CT_S1R0[0] == 'S' && CT_S1R0[1] == '1') {
        s1e = CT_S1R0;                  /* (4.1.1: an edition from before ED_R - the 4.1 build's block and winners) */
        if (CT_S1H0) s1h = CT_S1H0;
    }
}

/* --- the world (4.2 ctworld) ------------------------------------------------------------------------------------------
   ct_wassoc: THE one answer to "which associations does the active world have": association a's league team file in
   the active world (CT_W), -1 = the world has no such association. Team files are a per-world namespace (file 109:
   Turkey in 2026-27, Belgium in 1984-85) and the spec carries one world's map (afile, wfile: 2026-27's, world sw):
   in any other world no association is present. Everything that turns a team file into an association at a season
   end (ct_country, ct_go) or asks whether a cup has clubs (ct_wcups) goes through here. LATER (after 4.2, Davide
   16/11: the cups in every world with that world's clubs): the spec gets a map per world and only this function
   changes - it reads the active world's. -1 = none: never 0, a real file; callers compare the result with a
   file (`ct_wassoc(a) == (word & 0xFF)`) or test `>= 0`, never its truth. */
static int ct_wassoc(int a) {
    int f = a < na ? AFILE(a) : 0xFFFF;
    if (f > 0xFF) return -1;
    if (sw != 0xFF) {
        if (CT_W != 0xFF && CT_W != sw) return -1;
        if (!(wfile[f >> 3] & 1 << (f & 7))) return -1;
    }
    return f;
}
/* con[]: the cups that play the edition being made. A cup with league places plays when the world has at least one
   of their associations (guest clubs alone never make an edition: they stand next to a world's own leagues); a cup
   with no league place plays its fixed clubs (a season-1 spec: data's own entrants), else when a cup that feeds it
   through the holders table plays (the Recopa, the CAF Super Cup, the Intercontinental - the UEFA holder alone is
   no edition). A confederation is its cups' access lists: none is named here, the rule is every confederation's. */
static void ct_wcups(void) {
    u8 lg[NCUP];
    for (int c = 0; c < NCUP; c++) con[c] = lg[c] = 0;
    for (int i = 0; i < nacc; i++) {
        const u8 *e = acc + 4 * i;
        if (e[1] >= NCUP) continue;
        if (e[0] == 0xFE) { if (!lg[e[1]]) lg[e[1]] = 2; continue; }
        lg[e[1]] = 1;
        if (ct_wassoc(e[0]) >= 0) con[e[1]] = 1;
    }
    for (int c = 0; c < ncup; c++) if (lg[c] == 2) con[c] = 1;
    for (int again = 1; again; ) {
        again = 0;
        for (int h = 0; h < nhol; h++) {
            const u8 *e = hol + 4 * h;
            if (e[0] < NCUP && e[1] < NCUP && !lg[e[1]] && !con[e[1]] && con[e[0]]) con[e[1]] = again = 1;
        }
    }
}

/* --- random, strength -------------------------------------------------------------------------------------------- */
static u32 rng;
static u32 below(u32 n) { rng = rng * 1103515245u + 12345u; return n ? ((rng >> 16) * n) >> 16 : 0; }
static u32 sq(int c) { u32 s = CT_IN.club[c - 1].str / 16; if (s < 1) s = 1; if (s > 4000) s = 4000; return s * s; }
/* 4.1.1 (Davide 10/11): an edition with ED_R in CT_ED.pad (every edition made from 4.1.1 on) ranks by the
   confederation's club ranking (CONMEBOL's, the spec's rank table: points, 0 none), a ranked club above every unranked
   one (the real rule: no points, last), the unranked by squad strength; and draws its groups again while two clubs of
   one association meet (draw_groups). An older save's edition replays as it began: strength only, one draw. */
#define RANKED 0x10000u
#ifdef NATIVE
#define EDR (CT_NOR ? 0 : ED_R)
#define EDS (CT_NOR || CT_NOS ? 0 : ED_S)
#else
#define EDR ED_R
#define EDS ED_S
#endif
static __attribute__((noinline)) u32 pts(int c) {
    if ((CT_ED.pad & ED_R) && CT_IN.club[c - 1].pts) return RANKED + CT_IN.club[c - 1].pts;
    return CT_IN.club[c - 1].str / 64;
}
static int assoc(int c) { return CT_IN.club[c - 1].assoc; }
#define ZONE(c) (assoc(c) < na ? areg[assoc(c)] & 1 : 1)   /* (4.2 AFC mode: a club's region; an unknown association East) */

/* goals of one side: binomial(8, m / 8), m in eighths */
static int goals(u32 m8) { int g = 0; for (int i = 0; i < 8; i++) if (below(64) < m8) g++; return g; }
/* a match: home h v away a -> goals; mean 0.5 .. 2.5 by the strengths' square ratio, a home bonus (5.25 a match).
   4.0.6 (Davide 04/11, option c): an edition with ED_G2 in CT_ED.pad (every edition made from 4.0.6 on) half that -
   0.25 .. 1.25 a side, about 2.6 a match; an older save's edition plays on to its end as it began (its results the
   same). */
#ifdef CONTI_G1
#define ED_G2 0                         /* (CONTI_G1_TEST=1 test builds: every edition on the old model, as before 4.0.6 -
                                           world_ctgoals' exe A) */
#else
#define ED_G2 2
#endif
#ifdef NATIVE
u32 CT_GSTAT[2];                        /* (conti.py --test-goals: matches, goals) */
#endif
static void match(int h, int a, int neutral, int *gh, int *ga) {
    u32 sh = sq(h), sa = sq(a);
    u32 r = (u32)(((unsigned long long)sh * 64) / (sh + sa));             /* 0..64 */
    u32 mh = 4 + r / 2 + (neutral ? 0 : 2), ma = 4 + (64 - r) / 2;         /* eighths of a goal: 4..36 */
    if (CT_ED.pad & ED_G2) { mh = 2 + r / 4 + (neutral ? 0 : 1); ma = 2 + (64 - r) / 4; }   /* (2..18) */
    *gh = goals(mh > 63 ? 63 : mh);
    *ga = goals(ma > 63 ? 63 : ma);
#ifdef NATIVE
    CT_GSTAT[0]++; CT_GSTAT[1] += (u32)(*gh + *ga);
#endif
}
static void gput(int k, int x, int y) { if (g_gr) g_gr[g_gk + k] = (u8)((x + 1) | (y + 1) << 4); }
static void grec_round(int c, int r, int need) {     /* the view's replay: room for round (c, r)'s bytes */
    g_gr = 0;
    if (!CT_GREC || need <= 0) return;
    if (CT_GREC->used + need > CT_GREC->room) { CT_GREC->off[c][r] = 0; return; }
    CT_GREC->off[c][r] = (u16)(CT_GREC->used + 1);
    g_gr = CT_GREC->b + CT_GREC->used;
    for (int i = 0; i < need; i++) g_gr[i] = 0;
    CT_GREC->used = (u16)(CT_GREC->used + need);
}
/* a tie a v b (b at home in the second leg when legs = 2): 1 if a goes through. level: 0 penalties, 1 extra time +
   penalties, 2 away goals then penalties (CAF), 3 away goals, then extra time (no away goals in it), then penalties
   (CONCACAF, 4.0.2) */
static int tie(int a, int b, int legs, int level, int neutral) {
    int x, y, ga = 0, gb = 0, awa = 0, awb = 0;
    if (legs == 2) {
        match(a, b, 0, &x, &y); ga += x; gb += y; awb = y; gput(0, x, y);
        match(b, a, 0, &x, &y); gb += x; ga += y; awa = y; gput(1, x, y);
    } else {
        match(a, b, neutral, &x, &y); ga += x; gb += y; gput(0, x, y);
    }
    if (ga != gb) return ga > gb;
    if ((level == 2 || level == 3) && legs == 2 && awa != awb) return awa > awb;
    if (level == 1 || level == 3) {     /* extra time */
        match(a, b, 1, &x, &y);
        x /= 3; y /= 3;
        gput(2, x, y);
        if (x != y) return x > y;
    }
    return below(100) < 50;             /* penalties */
}

/* --- the edition ------------------------------------------------------------------------------------------------- */
static u16 E[NCUP][NRD][NE];            /* a round's entrants (club + 1), before its draw */
static u8 EV[NCUP][NRD][NE];            /* 1 = came through an earlier round ('via': the association exception) */
static u8 EK[NCUP][NRD][NE];            /* side for D_CROSS (0 = this cup's, 1 = another's) and its rank key */
static u8 EN[NCUP][NRD];
static u8 taken[NC + 1];                /* the access pass: the club already has a place (this edition) */
static u16 own[NC + 1];                 /* a holder defending cup c (bit c): its league place in that cup is its own (CAF IV.5) */
static u16 hdk[NCUP];                   /* the club defending cup c under CAF IV.5 (0 none): never cleared in the access (IV.4) */

static void enter(int c, int r, int club, int via, int side) {
    if (!club || r >= nrd[c] || EN[c][r] >= NE) return;
    for (int i = 0; i < EN[c][r]; i++) if (E[c][r][i] == club) return;
    int i = EN[c][r]++;
    E[c][r][i] = club; EV[c][r][i] = via; EK[c][r][i] = side;
}
/* a route byte: cup << 4 | round, OUT, CHAMP */
static void route(int from_cup, u8 rt, int club, int side_rank) {
    if (rt == OUT || rt == CHAMP || !club) return;
    int c = rt >> 4, r = rt & 15;
    enter(c, r, club, 1, (c != from_cup ? 0x80 : 0) | (side_rank & 0x7F));
}

static int in_cup(int c, int a);
static int next_club(int a) {          /* the best league club of association a not yet in */
    for (int l = 0; l < NL; l++) {
        int x = CT_IN.league[a][l];
        if (x && !taken[x]) return x;
    }
    return 0;
}
static int acc_assoc(int j) {           /* access entry j's association (a guest's place: its club's, -1 none this season) */
    const u8 *e = acc + 4 * j;
    if (e[0] != 0xFE) return e[0];
    int g = e[3] < ngu ? GI[e[3]] : 0;
    return g ? assoc(g) : -1;
}
static int holder_last(int i, int a, int c) {
    /* CAF art. IV.5 (CL and CC): an association engages at most 2 clubs and the holder defending the cup is one of them:
       a holder not on one of its association's earlier places takes the association's LAST place (access entry i) - the
       lowest qualifier drops. The same for a guest association's listed places. 1: place i is the holder's */
    for (int j = i + 1; j < nacc; j++) if (acc[4 * j + 1] == c && acc_assoc(j) == a) return 0;
    int hk = 0;
    for (int h = 1; h <= CT_IN.nclub; h++) if (own[h] & 1 << c && assoc(h) == a) hk = h;
    if (hk) own[hk] &= ~(1 << c);
    return hk != 0;
}
static int defends(int club, int c) {   /* CAF art. IV.4: the club defends another cup (its title), not this place */
    for (int d = 0; d < NCUP; d++) if (d != c && hdk[d] == club) return 1;
    return 0;
}
static int entered(int c, int club) {   /* the club already has an entry in cup c (any round) */
    for (int r = 0; r < nrd[c]; r++) for (int i = 0; i < EN[c][r]; i++) if (E[c][r][i] == club) return 1;
    return 0;
}
static int holders_cup(int c, int r);
static void access(void) {
    for (int c = 0; c <= NC; c++) taken[c] = own[c] = 0;
    for (int c = 0; c < NCUP; c++) hdk[c] = 0;
    for (int g = 0; g < ngu && g < 256; g++) {       /* the guests: clubs of their own every season (no table) */
        const u8 *e = gu + 8 * g;
        GI[g] = 0;
        if (CT_IN.nclub >= NC) continue;
        int k = ++CT_IN.nclub;
        CT_IN.club[k - 1].id = e[0] | e[1] << 8; CT_IN.club[k - 1].assoc = e[2];
        CT_IN.club[k - 1].str = e[4] | e[5] << 8 | e[6] << 16 | e[7] << 24; CT_IN.club[k - 1].pts = 0;
        GI[g] = k;
    }
    u8 vac[NCUP * 2]; int nvac = 0;     /* holder places with no holder yet (season 1): filled after the access */
    for (int h = 0; h < nhol; h++) {    /* the holders first: their own places */
        const u8 *e = hol + 4 * h;
        int s = e[0], odd = (2028 + CT_ST.season) & 1;   /* (the edition's year: built at the season end) */
        if (!con[e[1]]) continue;       /* (4.2 ctworld: a cup the world does not play has no place to give) */
        if ((e[2] & 0x40) && odd) continue;
        if ((e[2] & 0x20) && !odd) continue;
        u16 hid = s == 0xFF ? g_uefa : CT_ST.hold[s].id;
        if (s == 0xFF && hid && hid != 0xFFFF && !(wfile[(hid & 0xFF) >> 3] & 1 << (hid & 7)))
            hid = 0;                    /* (a UEFA holder of no world file: the game's own, not a club of this world) */
        if (!hid || hid == 0xFFFF) { if (s != 0xFF && nvac < NCUP * 2) vac[nvac++] = h; continue; }
        int k = 0;                      /* the holder's club index (seen this season, else appended) */
        for (int i = 0; i < CT_IN.nclub; i++) if (CT_IN.club[i].id == hid) { k = i + 1; break; }
        if (!k && CT_IN.nclub < NC) {
            k = ++CT_IN.nclub;
            CT_IN.club[k - 1].id = hid;
            if (s == 0xFF) {            /* (the UEFA holder: no record here, as strong as the strongest club seen) */
                u32 m = 0;
                for (int i = 0; i + 1 < k; i++) if (CT_IN.club[i].str > m) m = CT_IN.club[i].str;
                CT_IN.club[k - 1].assoc = 0xFD; CT_IN.club[k - 1].str = m; CT_IN.club[k - 1].pts = 0;
            } else {
                CT_IN.club[k - 1].assoc = CT_ST.hold[s].assoc;
                CT_IN.club[k - 1].str = CT_ST.hold[s].str; CT_IN.club[k - 1].pts = CT_ST.hold[s].pts;
            }
        }
        if (k) { enter(e[1], e[2] & 0x1F, k, 0, e[3]); if (!holders_cup(e[1], e[2] & 0x1F)) taken[k] = 1; if ((e[2] & 0x80) && e[0] == e[1]) { own[k] |= 1 << e[1]; hdk[e[1]] = k; } }
        /* (rows 122/123, Enzo 25/11: a place in a holders' cup / holders-only round - the Intercontinental, the Recopa, the
           CAF Super Cup - no longer marks the club as in: the OFC / AFC / CONCACAF champions-cup holder has no holder place
           in its own cup and kept losing its league place there the season after - IC only, then its cup, alternating.
           CONMEBOL / CAF holders keep `taken` from their own lib / cl / cc holder place in this same loop) */
        /* (a holder may hold places in two cups: the Recopa; own[]: CAF, the holder defending a cup - the CL holder in the CL, the
           CC holder in the CC, not the Super Cup entry a holder also has: a bit per cup, so one never erases the other) */
    }
    /* (test builds, CONTI_FORCE / CONTI_FORCE2 - MC 11/11 root fix D: the career club is held out of the access,
       so its own league places pass down the table as the game does for a club already in; it takes a place in the
       forced round when that round is played - force_in(), ct_round -, never an extra entrant) */
    if (CT_IN.manager && FORCING) taken[CT_IN.manager] = 1;
    for (int i = 0; i < nacc; i++) {
        const u8 *e = acc + 4 * i;
        int a = e[0], c = e[1], r = e[2], k = e[3], club = 0;
        if (!con[c]) continue;          /* (4.2 ctworld) */
        if (a == 0xFE) {                /* a guest's place (its real access, data's list): k = the guest */
            club = k < ngu ? GI[k] : 0;
            if (!club) continue;
            if (own[club] & 1 << c) { own[club] &= ~(1 << c); continue; }   /* (the holder's own place, as a league place:
                                                                                CAF IV.5 - never a second entry) */
            if (defends(club, c) || entered(c, club)) continue;   /* (CAF IV.4: it defends the other cup, this place stays
                                                                     empty - a guest has no table to pass it down; a holder
                                                                     of another rule: one entry per cup) */
            if (holder_last(i, assoc(club), c)) continue;           /* (CAF IV.5: the holder takes the last place) */
            enter(c, r, club, 0, 0); taken[club] = 1;   /* (a listed club may hold places in two cups: the Recopa) */
            continue;
        }
        if (k == 0) club = CT_IN.league[a][0];
        else if (k == 1) club = CT_IN.cup[a];
        else if (k == C_AP) club = CT_IN.ap[a];
        else if (k == C_CL) club = CT_IN.cl[a];
        else if (k >= 2 && k <= NL) club = CT_IN.league[a][k - 1];
        if (club && taken[club] && (own[club] & 1 << c)) { own[club] &= ~(1 << c); continue; }   /* (the holder's own place) */
        if (holder_last(i, a, c)) continue;          /* CAF art. IV.5 */
        if (club && taken[club]) club = 0;          /* already in: the place passes down the table */
        if (!club) club = next_club(a);   /* (the place passes to the association's next-ranked club not yet in -
                                             CONMEBOL Reglamento Sudamericana: a vacant place goes to the next club of
                                             the same association) */
        if (club) { enter(c, r, club, 0, 0); taken[club] = 1; }
        else if (!CT_OUT.pad[1] && a < na && CT_IN.league[a][0]) CT_OUT.pad[1] = (u8)(a + 1);   /* (none left: the first such association,
                                             a table that ran out, sticky for the exe run -
                                             release builds too: harmless, CT_OUT is not saved and only the harness
                                             reads it - ctfield check 4 names it) */
    }
    for (int v = 0; v < nvac; v++) {    /* a vacant holder place: the best ranked club not yet in (declared) */
        const u8 *e = hol + 4 * vac[v];
        if (e[0] == 0xFF || (e[2] & 0x60)) continue;   /* (the Intercontinental: no stand-ins) */
        if (e[1] != e[0] && RND(e[1], e[2] & 0x1F)[0] == K_KO && nrd[e[1]] == 1) continue;   /* (a holders' match: none) */
        if (e[2] & 0x80) continue;      /* (CAF: no extra place for a holder) */
        int best = 0;
        for (int i = 1; i <= CT_IN.nclub; i++)
            if (!taken[i] && in_cup(e[1], assoc(i)) && (!best || pts(i) > pts(best))) best = i;
        if (best) { enter(e[1], e[2] & 0x1F, best, 0, 0); taken[best] = 1; }
    }
}

/* --- draws -------------------------------------------------------------------------------------------------------- */
static u16 D[NE];                       /* the drawn order */
static u8 DV[NE], DK[NE];
static void sort_by_pts(u16 *x, u8 *v, u8 *k, int n) {
    for (int i = 1; i < n; i++) {
        u16 cx = x[i]; u8 cv = v[i], ck = k[i];
        int j = i;
        while (j > 0 && pts(cx) > pts(x[j - 1])) { x[j] = x[j - 1]; v[j] = v[j - 1]; k[j] = k[j - 1]; j--; }
        x[j] = cx; v[j] = cv; k[j] = ck;
    }
}
static void shuffle(u16 *x, u8 *v, u8 *k, int n) {
    for (int i = n - 1; i > 0; i--) {
        int j = below(i + 1);
        u16 t = x[i]; x[i] = x[j]; x[j] = t;
        u8 tv = v[i]; v[i] = v[j]; v[j] = tv;
        u8 tk = k[i]; k[i] = k[j]; k[j] = tk;
    }
}
static int conflict(int a, int b, int va, int vb, int rule) {
    if (rule == A_ANY) return 0;
    if (assoc(a) != assoc(b)) return 0;
    if (rule == A_NOVIA && (va || vb)) return 0;
    return 1;
}
/* a knockout round's pairs into D (D[2i] v D[2i+1]: the second at home in the second leg) */
static void draw_ko(int c, int r, const u8 *R) {
    int n = EN[c][r], dr = R[4], rule = R[5];
    u16 x[NE]; u8 v[NE], k[NE];
    for (int i = 0; i < n; i++) { x[i] = E[c][r][i]; v[i] = EV[c][r][i]; k[i] = EK[c][r][i]; }
    if (dr == D_PLACE) {                /* (ACLE's round of 16: in each region 1 v 8, 2 v 7, 3 v 6, 4 v 5; the better
                                           placed at home in the second leg; the group (region) in the via byte) */
        int m = 0;
        for (int g = 1; g < 32 && m < n; g++) {
            int cnt = 0;
            for (int i = 0; i < n; i++) if ((v[i] >> 1) == g) cnt++;
            for (int p = 1; p <= cnt / 2; p++) {
                int hi = -1, lo = -1;
                for (int i = 0; i < n; i++) if ((v[i] >> 1) == g) {
                    if ((k[i] & 0x7F) == p) hi = i;
                    if ((k[i] & 0x7F) == cnt + 1 - p) lo = i;
                }
                if (hi < 0 || lo < 0) continue;
                D[m] = x[lo]; DV[m] = v[lo]; DK[m] = k[lo]; m++;
                D[m] = x[hi]; DV[m] = v[hi]; DK[m] = k[hi]; m++;
            }
        }
        if (m == n) return;
    }
    if (dr == D_SLOT) {                 /* (the Intercontinental's stepladder: each club in its slot, the side key) */
        for (int i = 1; i < n; i++) { u16 t = x[i]; u8 tk = k[i], tv = v[i]; int j = i;
            while (j > 0 && (k[j - 1] & 0x7F) > (tk & 0x7F)) { x[j] = x[j - 1]; k[j] = k[j - 1]; v[j] = v[j - 1]; j--; }
            x[j] = t; k[j] = tk; v[j] = tv; }
        for (int i = 0; i < n; i++) { D[i] = x[i]; DV[i] = v[i]; DK[i] = k[i]; }
        return;
    }
    if (dr == D_ORDER || dr == D_BRACKET) {
        int pr = 0;                     /* (4.2 AFC mode, ED_S editions: a per-region cup's 'order' knockout - the
                                           ACLE / ACL Two play-offs - West first, then East, each in its order: no
                                           tie across the regions, the groups' halves kept. Older editions as made) */
        if (dr == D_ORDER && areg && CT_ED.pad & EDS)   /* (a knockout whose winners or losers go to a per-region
                                                           group round: ACLE pre -> acl2 groups, acl2 pre -> its) */
            for (int q = 10; q < 12; q++) {
                int t = R[q];
                if (t < 0xF0 && (t >> 4) < ncup && (t & 15) < nrd[t >> 4] && RND(t >> 4, t & 15)[0] == K_GROUPS)
                    pr |= RND(t >> 4, t & 15)[16] & 2;
            }
        int m = 0;
        for (int z = 0; z < 2; z++)
            for (int i = 0; i < n; i++)
                if (!pr ? !z : ZONE(x[i]) == z) { D[m] = x[i]; DV[m] = v[i]; DK[m] = k[i]; m++; }
        return;
    }
    if (dr == D_SAMEPAIRS) {            /* clubs of one association against each other, the first drawn at home */
        int m = 0;
        u8 used[NE] = {0};
        shuffle(x, v, k, n);
        for (int i = 0; i < n; i++) {
            if (used[i]) continue;
            used[i] = 1;
            for (int j = i + 1; j < n; j++)
                if (!used[j] && assoc(x[j]) == assoc(x[i])) {
                    used[j] = 1;
                    D[m] = x[j]; DV[m] = v[j]; DK[m] = k[j]; m++;  /* (the first drawn plays at home: listed second) */
                    D[m] = x[i]; DV[m] = v[i]; DK[m] = k[i]; m++;
                    goto next;
                }
            D[m] = x[i]; DV[m] = v[i]; DK[m] = k[i]; m++;           /* (no partner: a bye-like odd one) */
        next:;
        }
        return;
    }
    if (dr == D_CROSS) {                /* fixed: this cup's side ranked best..worst v the other's worst..best */
        u16 a[NE], b[NE]; u8 av[NE], bv[NE], ak[NE], bk[NE];
        int na_ = 0, nb = 0;
        for (int i = 0; i < n; i++)
            if (k[i] & 0x80) { b[nb] = x[i]; bv[nb] = v[i]; bk[nb] = k[i]; nb++; }
            else { a[na_] = x[i]; av[na_] = v[i]; ak[na_] = k[i]; na_++; }
        for (int i = 1; i < na_; i++) { u16 t = a[i]; u8 tk = ak[i], tv = av[i]; int j = i;
            while (j > 0 && (ak[j - 1] & 0x7F) > (tk & 0x7F)) { a[j] = a[j - 1]; ak[j] = ak[j - 1]; av[j] = av[j - 1]; j--; }
            a[j] = t; ak[j] = tk; av[j] = tv; }
        for (int i = 1; i < nb; i++) { u16 t = b[i]; u8 tk = bk[i], tv = bv[i]; int j = i;
            while (j > 0 && (bk[j - 1] & 0x7F) > (tk & 0x7F)) { b[j] = b[j - 1]; bk[j] = bk[j - 1]; bv[j] = bv[j - 1]; j--; }
            b[j] = t; bk[j] = tk; bv[j] = tv; }
        int m = 0;
        if (!nb) {                      /* one cup's group places (OFC: A1 v B2, B1 v A2): a 1st v the next group's 2nd */
            int ng = na_ / 2;
            for (int i = 0; i < na_; i++) {
                if ((ak[i] & 0x7F) > ng) continue;
                int g = (av[i] >> 1) - 1;
                for (int j = 0; j < na_; j++)
                    if ((ak[j] & 0x7F) > ng && (av[j] >> 1) - 1 == (g + 1) % ng) {
                        D[m] = a[j]; DV[m] = av[j]; DK[m] = ak[j]; m++;
                        D[m] = a[i]; DV[m] = av[i]; DK[m] = ak[i]; m++;
                    }
            }
            return;
        }
        for (int i = 0; i < na_ && i < nb; i++) {   /* the other cup's club at home first: listed first */
            D[m] = b[nb - 1 - i]; DV[m] = bv[nb - 1 - i]; DK[m] = bk[nb - 1 - i]; m++;
            D[m] = a[i]; DV[m] = av[i]; DK[m] = ak[i]; m++;
        }
        return;
    }
    /* D_POTS2 / D_SEED12: the seeded half (D_SEED12: this cup's group winners, rank keys 1..; else by ranking)
       against the other half, drawn; the seeded club at home in the second leg (listed second) */
    if (dr == D_SEED12) {
        for (int i = 1; i < n; i++) { u16 t = x[i]; u8 tk = k[i], tv = v[i]; int j = i;
            while (j > 0 && (k[j - 1] & 0x7F) > (tk & 0x7F)) { x[j] = x[j - 1]; k[j] = k[j - 1]; v[j] = v[j - 1]; j--; }
            x[j] = t; k[j] = tk; v[j] = tv; }
    } else
        sort_by_pts(x, v, k, n);
    int h = n / 2;
    for (int tries = 0; tries < 50; tries++) {
        u16 lo[NE]; u8 lv[NE], lk[NE];
        for (int i = 0; i < n - h; i++) { lo[i] = x[h + i]; lv[i] = v[h + i]; lk[i] = k[h + i]; }
        shuffle(lo, lv, lk, n - h);
        int ok = 1;
        for (int i = 0; i < h; i++) if (conflict(x[i], lo[i], v[i], lv[i], rule)) ok = 0;
        if (ok || tries == 49) {
            for (int i = 0; i < h; i++) {
                D[2 * i] = lo[i]; DV[2 * i] = lv[i]; DK[2 * i] = lk[i];
                D[2 * i + 1] = x[i]; DV[2 * i + 1] = v[i]; DK[2 * i + 1] = k[i];
            }
            return;
        }
    }
}
/* groups into D: group g = D[g * size ..]; pots of ngroups clubs by ranking (via clubs last), the holder A1 */
static void reached(int club, int c, int r);
static int in_cup(int c, int a) {       /* an association with a place in the cup (its confederation's) */
    for (int i = 0; i < nacc; i++) {
        const u8 *e = acc + 4 * i;
        if (e[1] != c) continue;
        if (e[0] == a) return 1;
        if (e[0] == 0xFE && e[3] < ngu && gu[8 * e[3] + 2] == a) return 1;
    }
    return 0;
}
#ifdef NATIVE                           /* (4.2 P7: the native tests' clash count; the exe's in ctdraw.c ct_place) */
static int clash(int ng, int gs, int rule) {   /* two clubs of a group that may not meet (the draw's rule) */
    for (int g = 0; g < ng; g++)
        for (int p = 1; p < gs; p++)
            for (int q = 0; q < p; q++) {
                int a = g * gs + p, b = g * gs + q;
                if (D[a] && D[b] && conflict(D[b], D[a], DV[b], DV[a], rule)) return 1;
            }
    return 0;
}
#endif
static int draw_groups(int c, int r, const u8 *R) {   /* 0, -1: not drawn (ED_S: CONVENTIONS 14a), 1: no stage */
    int n = EN[c][r], ng = R[6], gs = R[7], rule = R[5];
    u16 x[NE]; u8 v[NE], k[NE];
    int m = 0;
    for (int pass = 0; pass < 3; pass++)        /* holders (rank key 0x7F, set by the caller: not used), direct, via */
        for (int i = 0; i < n; i++)
            if ((pass == 1 && !EV[c][r][i]) || (pass == 2 && EV[c][r][i])) {
                x[m] = E[c][r][i]; v[m] = EV[c][r][i]; k[m] = EK[c][r][i]; m++;
            }
    int size = ng * gs, pr = R[16] & 2 && areg, hw = size / 2;
    /* 4.2 AFC mode, per region (ct_place: size / 2 clubs a half): the trim takes the weakest of the OVERFULL half,
       the fill the best club of the UNDERFULL half's region - a qualified club never makes room for an invented one;
       halves still unbalanced at full size (too many qualified in one region: impossible data) are ct_place's -5 */
    while (m > size) {                  /* more clubs than places (a forced test place): the weakest out */
        int w = -1, nw = 0, h = -1;
        if (pr) {
            for (int i = 0; i < m; i++) nw += !ZONE(x[i]);
            h = nw > hw ? 0 : m - nw > hw ? 1 : -1;
        }
        for (int i = 0; i < m; i++)
            if (x[i] != CT_IN.manager && (h < 0 || ZONE(x[i]) == h) && (w < 0 || pts(x[i]) < pts(x[w])))
                w = i;
        if (w < 0) break;
        for (int i = w; i + 1 < m; i++) { x[i] = x[i + 1]; v[i] = v[i + 1]; k[i] = k[i + 1]; }
        m--;
    }
    while (m < size && !R[23]) {        /* fewer (the world could not fill the rounds before): the best ranked
                                           club in no cup this edition (declared), so the game's contest is full */
        int b = 0, nw = 0, h = -1;      /* (per region: of the underfull half's region) */
        if (pr) {
            for (int i = 0; i < m; i++) nw += !ZONE(x[i]);
            h = nw < hw ? 0 : m - nw < hw ? 1 : -1;
        }
        int cap = R[5] == A_NO || R[5] == A_NOVIA ? ng : R[5] == A_NO2 ? 2 * ng : NE;
        for (int i = 1; i <= CT_IN.nclub; i++)
            if (!taken[i] && in_cup(c, assoc(i)) && (h < 0 || ZONE(i) == h) && (!b || pts(i) > pts(b))) {
                int na_ = 0, a = assoc(i);  /* (4.2, MC 11/11: never past the round's association rule - one a group:
                                               ng clubs, CAF's two: 2 ng - else no draw exists: hold_rec's Sud groups,
                                               a 9th Argentine for 8 groups, rc -2; the next best club instead) */
                for (int q = 0; q < m; q++) na_ += assoc(x[q]) == a;
                if (na_ < cap) b = i;
            }
        if (!b) break;
        taken[b] = 1;
        reached(b, c, r);
        x[m] = b; v[m] = 0; k[m] = 0; m++;
    }
    if (m < ng && CT_ED.pad & ED_S) return 1;
                                        /* (4.2 ctworld: fewer clubs than groups even after the fill - no group stage
                                           to draw: the round is not played, and that is no refused draw; a field
                                           of a stage's size that the rule cannot place is still refused, 14a. An
                                           older edition - no ED_S, the 411 draw, which never refuses - replays as
                                           it was made) */
    if (R[19] && areg) {                /* a league stage by region: each club in its association's region */
        sort_by_pts(x, v, k, m);
        int fill[16] = {0};
        for (int i = 0; i < NE; i++) D[i] = 0;
        for (int pass = 0; pass < 2; pass++)
            for (int i = 0; i < m; i++) {
                if (!x[i]) continue;
                int a = assoc(x[i]), g = a < na ? areg[a] : 0xFF;
                if (pass == 0 && (g >= ng || fill[g] >= gs)) continue;
                if (pass == 1) { g = 0; while (g < ng && fill[g] >= gs) g++; if (g >= ng) break; }
                D[g * gs + fill[g]] = x[i]; DV[g * gs + fill[g]] = v[i]; DK[g * gs + fill[g]] = k[i]; fill[g]++;
                x[i] = 0;
            }
        return 0;
    }
    int nd = 0;
    while (nd < m && !v[nd]) nd++;
    sort_by_pts(x, v, k, nd);
    int hold = R[16] & 1 && CT_ST.hold[c].id;   /* (R[16]: bit 0 the holder in A, bit 1 per region) */
    if (hold)                           /* the holder first (pot 1, group A) */
        for (int i = 0; i < nd; i++)
            if (CT_IN.club[x[i] - 1].id == CT_ST.hold[c].id) {
                u16 t = x[i]; u8 tv = v[i], tk = k[i];
                for (int j = i; j > 0; j--) { x[j] = x[j - 1]; v[j] = v[j - 1]; k[j] = k[j - 1]; }
                x[0] = t; v[0] = tv; k[0] = tk;
                break;
            }
    u8 as[NE];                          /* 4.2 P7: the placement in obj4 (ctdraw.c ct_place: the 411 draw, or under ED_S
                                           the rules library's - obj1 had no room), x / v / k back in slot order */
    for (int i = 0; i < m; i++) { int a = assoc(x[i]); as[i] = (u8)(a | (R[16] & 2 ? areg[a] << 7 : 0)); }
                                        /* (4.2 AFC mode: per region - bit 7 = the club's region, areg 0 / 1, a < 0x80) */
    int rc = SDRAW ? SDRAW(m, ng, gs, rule | hold << 4 | (CT_ED.pad & ED_S ? 0x20 : 0) | (R[16] & 2) << 5 |
                           (CT_ED.pad & ED_R ? 16 : 1) << 8,
                           x, v, k, as, &rng, (CT_ST.season & 0xFF) << 8 | c << 4 | r) : -4;
    for (int i = 0; i < NE; i++) { int in = rc >= 0 && i < ng * gs; D[i] = in ? x[i] : 0; DV[i] = in ? v[i] : 0; DK[i] = in ? k[i] : 0; }
    return rc < 0 ? -1 : 0;
}

/* --- rounds ------------------------------------------------------------------------------------------------------- */
static void reached(int club, int c, int r) { CT_OUT.last[club - 1] = c << 4 | r; }

/* a group: double / single round robin of D[base .. base + gs) -> places into P */
static void group(int base, int gs, int grounds, int *P) {
    int pt[16] = {0}, gd[16] = {0}, gf[16] = {0}, m = 0;
    for (int leg = 0; leg < grounds; leg++)
        for (int i = 0; i < gs; i++)
            for (int j = i + 1; j < gs; j++, m++) {
                int h = leg ? j : i, a = leg ? i : j, x, y;
                if (!D[base + h] || !D[base + a]) continue;
                match(D[base + h], D[base + a], 0, &x, &y);
                gput(m, x, y);
                gf[h] += x; gf[a] += y; gd[h] += x - y; gd[a] += y - x;
                if (x > y) pt[h] += 3; else if (x < y) pt[a] += 3; else { pt[h]++; pt[a]++; }
            }
    for (int i = 0; i < gs; i++) P[i] = i;
    for (int i = 1; i < gs; i++) {
        int t = P[i], j = i;
        while (j > 0) {
            int u = P[j - 1];
            s32 d = pt[t] != pt[u] ? pt[t] - pt[u] : gd[t] != gd[u] ? gd[t] - gd[u] : gf[t] != gf[u] ? gf[t] - gf[u]
                    : (s32)(sq(D[base + t]) > sq(D[base + u])) - (s32)(sq(D[base + t]) < sq(D[base + u]));
            if (d <= 0) break;
            P[j] = u; j--;
        }
        P[j] = t;
    }
    for (int i = 0; i < gs; i++) gd[i] = gd[i] * 100 + gf[i] + pt[i] * 10000;   /* (a record key for the ranking) */
    for (int i = 0; i < gs; i++) P[16 + i] = gd[P[i]];
}

static int lp_size(int c);
static const u8 *s1list(int c, int *m);
static int forced(int c, int r) {
    for (int i = 0; i < CT_ED.nf; i++) if (CT_ED.f[i].c == c && CT_ED.f[i].r == r) return CT_ED.f[i].v;
    return -1;
}
/* a cup no access place enters (the Recopa, the Intercontinental, the CAF Super Cup): holders and routes only,
   no association rule in its draws */
static int holders_cup(int c, int r) {   /* (and a round no access place enters: the Intercontinental's r2a / r2b,
                                           fed by the continental winners - the confederation's slot, not a country's) */
    for (int i = 0; i < nacc; i++) if (acc[4 * i + 1] == c && (acc[4 * i + 2] & 0x1F) == r) return 0;
    return 1;
}
static void force_in(int c, int r, int cross) {
    /* MC 11/11 root fix D (test builds: CONTI_FORCE / CONTI_FORCE2 name cup c's round r): the career club takes the
       place of an entrant of its own ASSOCIATION in that round - the weakest by ranking points; the association
       counts stay exactly the data's, so the draws test the game, not the force. A holders' cup (no association
       rule) or a round no access place enters (fed by winners / holders: the Intercontinental's r2a / r2b): the entrant
       of its own confederation's slot (the most cups shared with its association). Already in
       that cup: nothing. No such entrant: added as an extra entrant and CT_OUT.pad[0] = 1 (SETUP-ERROR: the
       harness's, never a game FAIL) */
    int m = CT_IN.manager;
    if (!m) return;
    for (int rr = 0; rr <= r && rr < nrd[c]; rr++)
        for (int i = 0; i < EN[c][rr]; i++) if (E[c][rr][i] == m) return;
    int n = EN[c][r], j = -1, am = assoc(m);
    if (cross) {                        /* (test builds only, CONTI_FORCE <cup>:<round>+ - backlog-43 acl_add: a per-region
                                           group round, the weakest entrant of the OTHER region replaced: the club count
                                           stays the data's, its own half one over size / 2 - draw_groups' trim / fill
                                           cannot rebalance, ct_place's region-blind fallback runs, CT_SDRAW_ERR rc 5.
                                           Not a per-region round, or no such entrant: SETUP-ERROR as below) */
        if (RND(c, r)[16] & 2 && areg)
            for (int i = 0; i < n; i++)
                if (ZONE(E[c][r][i]) != ZONE(m) && (j < 0 || pts(E[c][r][i]) < pts(E[c][r][j]))) j = i;
        if (j >= 0) { E[c][r][j] = (u16)m; EV[c][r][j] = 0; return; }
        CT_OUT.pad[0] = 1;
        enter(c, r, m, 0, 0);
        return;
    }
    for (int i = 0; i < n; i++)
        if (assoc(E[c][r][i]) == am && (j < 0 || pts(E[c][r][i]) < pts(E[c][r][j]))) j = i;
    if (j < 0 && n && holders_cup(c, r)) {
        int bj = -1;
        for (int i = 0; i < n; i++) {
            int k = 0, a = assoc(E[c][r][i]);
            for (int cc = 0; cc < ncup; cc++) k += !in_cup(cc, a) == !in_cup(cc, am);
            if (k > bj) { bj = k; j = i; }
        }
    }
    if (j >= 0) { E[c][r][j] = (u16)m; EV[c][r][j] = 0; return; }
    if (!n && holders_cup(c, r)) { enter(c, r, m, 0, 0); return; }   /* (an empty winners' round - season 1's IC,
                                           its list fixed: no association count to keep, the old documented extra) */
    CT_OUT.pad[0] = 1;
    enter(c, r, m, 0, 0);
}
static int ct_round(int c, int r) {
    const u8 *R = RND(c, r);
    if (c == fcup && r == (frnd & 15)) force_in(c, r, frnd & 0x40);
    if (c == gid[ncup + 1] && r == (gid[ncup + 2] & 15)) force_in(c, r, 0);
    int n = EN[c][r];
    if (!n) return 0;
    int fm = 0;
    const u8 *fl = (CT_ED.pad & 1) && R[17] ? s1list(c, &fm) : 0;
    int fix = fl != 0;                  /* (B2: season 1's main round as the build drew it - the exe's list, the career
                                           club's own contest: no draw, no byes; the list from the block, never the
                                           exe's: empty / another career's after a load) */
    if (fix) {
        n = fm;
        for (int i = 0; i < n; i++) {
            u16 w = fl[2 * i] | fl[2 * i + 1] << 8;
            D[i] = 0; DV[i] = DK[i] = 0;
            for (int j = 0; j < CT_IN.nclub && w != 0xFFFF; j++)
                if (CT_IN.club[j].id == w) { D[i] = (u16)(j + 1); break; }
        }
    } else if (R[0] == K_KO && R[18] && 2 * n <= R[18]) {     /* (no more than the winners' places: all go through) */
        for (int i = 0; i < n; i++) { reached(E[c][r][i], c, r); route(c, R[10], E[c][r][i], EK[c][r][i] & 0x7F ? EK[c][r][i] & 0x7F : 0x7F); }
        if (R[10] == CHAMP && n == 1) {             /* (a final with one club: the Intercontinental with no UEFA holder) */
            CT_OUT.winner[c] = E[c][r][0]; CT_OUT.out_of[E[c][r][0] - 1] = 1;
        }
        CT_OUT.nent[c][r] = n;
        return 0;
    }
    if (!fix && R[0] == K_KO && R[18] && n < R[18]) {
        /* fewer clubs than the round's places (the 'outside' places the world's associations could not fill): the
           best ranked go through without playing, so the next round still gets its size (declared) */
        sort_by_pts(E[c][r], EV[c][r], EK[c][r], n);
        int b = R[18] - n;
        for (int i = 0; i < b; i++) { reached(E[c][r][i], c, r); route(c, R[10], E[c][r][i], EK[c][r][i] & 0x7F ? EK[c][r][i] & 0x7F : 0x7F); }
        for (int i = b; i < n; i++) { E[c][r][i - b] = E[c][r][i]; EV[c][r][i - b] = EV[c][r][i]; EK[c][r][i - b] = EK[c][r][i]; }
        EN[c][r] = n -= b;
    }
    while (!fix && R[0] == K_KO && R[18] && n > R[18]) {   /* more clubs than places (a forced test place in a holders' final):
                                                       the weakest out, never the career club */
        int w = -1;
        for (int i = 0; i < n; i++)
            if (E[c][r][i] != CT_IN.manager && (w < 0 || pts(E[c][r][i]) < pts(E[c][r][w]))) w = i;
        if (w < 0) break;
        for (int i = w; i + 1 < n; i++) { E[c][r][i] = E[c][r][i + 1]; EV[c][r][i] = EV[c][r][i + 1]; EK[c][r][i] = EK[c][r][i + 1]; }
        EN[c][r] = --n;
    }
    if (fix) ;
    else if (R[0] == K_GROUPS) {
        int dg = draw_groups(c, r, R);
        if (dg) {                       /* (4.2 P7, not drawn - a bug the build's bound rules out: the edition stops
                                           here, no club goes on, no winner (the holder stays: ct_finish), the game's
                                           contest gets no list; ctview shows the round as not drawn - CT_SDRAW_ERR) */
            CT_OUT.nent[c][r] = 0;
            if (dg < 0) CT_OUT.res[c][r][0] = ND_MARK;  /* (no entrants: the view's "draw not made"; dg 1 - 4.2
                                           ctworld: no stage, an empty round and nothing else) */
            return 0;
        }
        n = R[6] * R[7];
#ifdef NATIVE
        if (!R[19] || !areg) { CT_NGDRAW++; if (clash(R[6], R[7], R[5] >= A_NO2 ? A_ANY : R[5])) CT_NCLASH++; }
#endif
    } else draw_ko(c, r, R);
    CT_OUT.nent[c][r] = n;
    for (int i = 0; i < n && i < NE; i++) { CT_OUT.ent[c][r][i] = D[i]; if (D[i]) reached(D[i], c, r); }
    if (R[17] && CT_LP[c]) {            /* the main round: the game's contest plays it with the career club */
        int m = R[0] == K_GROUPS ? R[6] * R[7] : n, ms = lp_size(c);
        if (m > ms) m = ms;
        for (int i = 0; i < m && i < 32; i++) CT_LP[c][i] = D[i] && i < n + (m - n) ? CT_IN.club[D[i] - 1].id : 0xFFFF;
    }
    int pm = -1;                        /* the career club in this round: its result forced, else its next game */
    g_fv = -1;
    if (CT_IN.manager)
        for (int i = 0; i < n; i++) if (D[i] == CT_IN.manager) pm = i;
    if (pm >= 0) {
        g_fv = forced(c, r);
        if (g_fv < 0 && g_stop && (R[17] || R[0] == K_KO) && (g_live < 0 || g_live == c)) {
            /* (a group stage before the main round: simulated. 4.1.1: while the club is alive in a cup's game contest
               - slot 3 holds it - another cup's round is simulated here, not its next game: it comes once the club
               is out of that contest, built after the current week - ct_prep -, else the season end plays it) */
            CT_SEG.cup = c; CT_SEG.round = r; CT_SEG.kind = R[0] | (R[17] ? 0x80 : 0) | (c == g_live ? 0x40 : 0);
            CT_SEG.legs = R[1] == 2 ? (R[2] == 1 || R[2] == 3 ? 0x94 : 0x84) : 0x14;   /* (the game's round byte) */
            CT_SEG.level = R[2];
            CT_SEG.month = (u8)((R[9] - 1 + (R[9] < 8 ? 12 : 0)) * 8);   /* (x 8 from January, as a contest's) */
            if (R[0] == K_KO) {
                int a = pm & ~1;
                CT_SEG.n = 2; CT_SEG.pos = pm & 1;
                CT_SEG.club[0] = CT_IN.club[D[a] - 1].id; CT_SEG.club[1] = CT_IN.club[D[a + 1] - 1].id;
            } else {
                CT_SEG.n = n < 32 ? n : 32; CT_SEG.pos = pm;
                for (int i = 0; i < CT_SEG.n; i++) CT_SEG.club[i] = D[i] ? CT_IN.club[D[i] - 1].id : 0xFFFF;
            }
            return 1;
        }
    }
    if (R[0] == K_GROUPS) {
        int ng = R[6], gs = R[7];
        /* every group, then each place's clubs ranked across the groups by record (the rank keys of the next draw) */
        static u16 byplace[16][16];
        static s32 key[16][16];
        int gm = gs * (gs - 1) / 2 * R[8];              /* (the view's replay: each group's matches) */
        grec_round(c, r, ng * gm);
        for (int g = 0; g < ng; g++) {
            int P[32];
            g_gk = g * gm;
            group(g * gs, gs, R[8], P);
            if (g_gr && pm >= 0 && g_fv > 0 && pm / gs == g)   /* (its place as played: not these goals) */
                for (int i = 0; i < gm; i++) g_gr[g_gk + i] = GR_OWN;
            if (pm >= 0 && g_fv > 0 && g_fv <= gs && pm / gs == g) {   /* (the career club's place, as played) */
                int loc = pm - g * gs, q0 = 0;
                while (q0 < gs && P[q0] != loc) q0++;
                int t = P[q0]; P[q0] = P[g_fv - 1]; P[g_fv - 1] = t;
            }
            for (int q = 0; q < gs; q++) {
                byplace[q][g] = D[g * gs + P[q]];
                key[q][g] = P[16 + q];
                CT_OUT.res[c][r][g * gs + P[q]] = q + 1;
            }
        }
        for (int q = 0; q < gs; q++) {
            u8 to = R[19] ? (q < R[19] ? R[20] : OUT) : (q < 4 ? R[12 + q] : OUT);   /* (a league stage: its top n) */
            if (to == OUT) continue;
            int ord[16];
            for (int g = 0; g < ng; g++) ord[g] = g;
            for (int i = 1; i < ng; i++) { int t = ord[i], j = i;
                while (j > 0 && key[q][ord[j - 1]] < key[q][t]) { ord[j] = ord[j - 1]; j--; }
                ord[j] = t; }
            for (int i = 0; i < ng; i++) {
                int club = byplace[q][ord[i]];
                if (R[21] == q + 1 && i >= R[22]) continue;   /* (only the best of this place: ACGL's 2nds) */
                route(c, to, club, R[19] ? q + 1 : q * ng + i + 1);   /* (a league stage: the key = the place) */
                if (EN[to >> 4][to & 15] && to < CHAMP)   /* (the group in the via byte: fixed ties) */
                    EV[to >> 4][to & 15][EN[to >> 4][to & 15] - 1] = 1 | (ord[i] + 1) << 1;
            }
        }
        g_gr = 0;
        return 0;
    }
    /* knockout: D[2i] v D[2i+1] */
    grec_round(c, r, 3 * (n / 2));
    for (int i = 0; i + 1 < n; i += 2) {
        int a = D[i], b = D[i + 1];
        g_gk = 3 * (i / 2);
        int w = tie(a, b, R[1], R[2], R[3]);
        if (g_fv >= 0 && (i == pm || i + 1 == pm)) {    /* (the career club's tie: as played) */
            w = (i == pm) ? g_fv : !g_fv;
            if (g_gr) g_gr[g_gk] = g_gr[g_gk + 1] = g_gr[g_gk + 2] = GR_OWN;
        }
        CT_OUT.res[c][r][i] = w;
        int win = w ? a : b, los = w ? b : a;
        if (R[10] == CHAMP) {
            CT_OUT.winner[c] = win; CT_OUT.second[c] = los;
            CT_OUT.out_of[win - 1] = 1;
        } else
            route(c, R[10], win, (DK[w ? i : i + 1] & 0x7F) ? DK[w ? i : i + 1] & 0x7F : i / 2 + 1);
        route(c, R[11], los, i / 2 + 1);
    }
    if (n & 1) route(c, R[10], D[n - 1], 0x7F);         /* (an odd one goes through) */
    g_gr = 0;
    return 0;
}

/* --- the season end's input (the game's records) ------------------------------------------------------------------ */
void ct_season(void);
#define REC 0x2AC                       /* a club record: team word at 0, the 16 players from 76, 38 bytes each */
static u16 TAB[NL];                     /* the last top division's final order (ct_table) */
static u8 ntab;
static u32 rstr(const u8 *rec) { u32 s = 0; for (int i = 0; i < 16; i++) s += rec[76 + 38 * i + 32]; return s; }
static u32 rpts(u16 id) {
    for (int i = 0; i < nrk; i++) if ((rk[4 * i] | rk[4 * i + 1] << 8) == id) return rk[4 * i + 2] | rk[4 * i + 3] << 8;
    return 0;
}
static int add_club(u16 id, int a, u32 str) {
    for (int i = 0; i < CT_IN.nclub; i++) if (CT_IN.club[i].id == id) return i + 1;
    if (CT_IN.nclub >= NC) return 0;
    int i = CT_IN.nclub++;
    CT_IN.club[i].id = id; CT_IN.club[i].assoc = a; CT_IN.club[i].str = str; CT_IN.club[i].pts = rpts(id);
    return i + 1;
}
/* cseg_927A2's input (DIY: +31h clubs, +6Dh rows in place order (offsets, 18 bytes each), +12Dh team words) */
void ct_table(const u8 *diy) {
    int n = diy[0x31] | diy[0x32] << 8;
    if (n > NL) n = NL;
    for (int i = 0; i < n; i++) {
        int row = (diy[0x6D + 2 * i] | diy[0x6E + 2 * i] << 8) / 18;
        TAB[i] = diy[0x12D + 2 * row] | diy[0x12E + 2 * row] << 8;
    }
    ntab = n;
}
void ct_finish(void);
void ct_begin(void) {                   /* the season end's first country: this season's edition finished first */
    ct_finish();
    u8 *b = (u8 *)&CT_IN;
    for (u32 i = 0; i < sizeof(CT_IN); i++) b[i] = 0;
    /* (ntab kept: the first country is the career club's own - cseg_91428 runs it first -, its top division's whole
       table caught by ct_table just before this call; clearing it here left that country only its top 9 records -
       4.2 root fix b: Brazil 10-11 clubs for 13 places. ct_country checks the champion is in TAB) */
}
/* one country of the season end (after its season: the top 9 records in stand, the cup winner's record) */
void ct_country(const u8 *stand, const u8 *cuprec) {
    if (!CT_SPEC) return;
    parse();
    u16 champ = stand[0] | stand[1] << 8;
    if (!champ || champ == 0xFFFF) return;
    int a = -1;
    for (int i = 0; i < na; i++) if (ct_wassoc(i) == (champ & 0xFF)) a = i;
                                        /* (4.2 ctworld: the ACTIVE world's associations - before, the 2026-27 files
                                           in any world, and file 0, the 1996-97 Albania, as the guests' old 0) */
    if (a < 0) return;
    u32 last = 0;
    int n = ntab, ci = -1;
    for (int k = 0; k < n; k++) if (TAB[k] == champ) ci = k;
    if (ci > 0) {                       /* (MC 12/11, class D: the champion a play-off's winner - the MLS Cup, not
                                           the table's leader: its own table all the same, the champion first, then
                                           the table's order - as the top 9 records stand; before, TAB[0] != champ
                                           left the US only its top 9 records: 9 clubs for 9 places + its cup winner) */
        for (int k = ci; k > 0; k--) TAB[k] = TAB[k - 1];
        TAB[0] = champ;
    }
    if (!n || ci < 0) {                 /* (no table of this division seen: the top 9 records alone) */
        n = 0;
        for (int k = 0; k < 9; k++) { u16 w = stand[k * REC] | stand[k * REC + 1] << 8; if (!w || w == 0xFFFF) break; TAB[n++] = w; }
    }
    for (int k = 0; k < n && k < NL; k++) {
        u32 s = last * 15 / 16;         /* (below the 9th: no record here, a little weaker than the one above) */
        if (k < 9 && (stand[k * REC] | stand[k * REC + 1] << 8) == TAB[k]) s = rstr(stand + k * REC);
        last = s;
        CT_IN.league[a][k] = add_club(TAB[k], a, s);
    }
    u16 cw = cuprec[0] | cuprec[1] << 8;
    if (cw && cw != 0xFFFF && (cw & 0xFF) == (champ & 0xFF))
        CT_IN.cup[a] = add_club(cw, a, rstr(cuprec));
    ntab = 0;
}
/* the season end, every country seen: the editions (seed, the career club's team word) */
void ct_go(u32 manager, u32 seed, u32 uefa) {
    g_uefa = (u16)uefa;
    if (!CT_SPEC) return;
    CT_IN.seed = seed ^ (CT_ST.season * 7919u);
    CT_IN.manager = 0;
    for (int i = 0; i < CT_IN.nclub; i++) if (CT_IN.club[i].id == (u16)manager) CT_IN.manager = i + 1;
    if (!CT_IN.manager && manager && manager != 0xFFFF) {   /* (its country's table: the top 9 records only, the
                                                               career club below them: as its association's weakest) */
        parse();
        for (int a = 0; a < na; a++)
            if (ct_wassoc(a) == (int)(manager & 0xFF)) {
                u32 s = 0;
                int k = 0;
                while (k < NL && CT_IN.league[a][k]) k++;
                if (k) s = CT_IN.club[CT_IN.league[a][k - 1] - 1].str * 15 / 16;
                CT_IN.manager = add_club((u16)manager, a, s);
                if (CT_IN.manager && k < NL) CT_IN.league[a][k] = CT_IN.manager;
                break;
            }
    }
    ct_season();
}

/* --- the season --------------------------------------------------------------------------------------------------- */
static int lp_size(int c) {             /* the contest list's places: its main round's (a group stage, else its field) */
    for (int r = 0; r < nrd[c]; r++) {
        const u8 *R = RND(c, r);
        if (R[17]) { int m = R[0] == K_GROUPS ? R[6] * R[7] : R[18]; return m < 32 ? m : 32; }
    }
    return 0;
}
static void lp_clear(int c) {           /* (only its own places: the Recopa's list has 2, the next struct follows) */
    for (int i = 0, m = lp_size(c); i < m; i++) CT_LP[c][i] = 0xFFFF;
}
static void clear_run(void) {
    for (int c = 0; c < NCUP; c++) for (int r = 0; r < NRD; r++) EN[c][r] = 0;
    CT_OUT.ncup = ncup;   /* (CT_OUT.pad[0], force_in's error: sticky for the exe run, the harness reads it at a pause) */
    for (int i = 0; i < NC; i++) { CT_OUT.last[i] = OUT; CT_OUT.out_of[i] = 0; }
    for (int c = 0; c < NCUP; c++) { CT_OUT.winner[c] = CT_OUT.second[c] = 0;
        for (int r = 0; r < NRD; r++) { CT_OUT.nent[c][r] = 0; for (int i = 0; i < NE; i++) { CT_OUT.ent[c][r][i] = 0; CT_OUT.res[c][r][i] = 0; } } }
}
static u32 rpts(u16 id);
static void ed_add(int x, int cr, int side) {
    if (CT_ED.ne >= NED) return;
    u16 id = CT_IN.club[x - 1].id;
    u32 st = CT_IN.club[x - 1].str / 16;            /* (strength / 16 in 12 bits: sq() caps it at 4000; the top 4
                                                       bits: the entry's slot, the Intercontinental's stepladder) */
    u16 sv = (u16)((st > 0xFFF ? 0xFFF : st) | (side & 15) << 12);
    CT_ED.e[CT_ED.ne].id0 = (u8)id; CT_ED.e[CT_ED.ne].id1 = (u8)(id >> 8);
    CT_ED.e[CT_ED.ne].cr = (u8)cr;
    CT_ED.e[CT_ED.ne].s0 = (u8)sv; CT_ED.e[CT_ED.ne].s1 = (u8)(sv >> 8);
    CT_ED.ne++;
}
static int assoc_of(u16 id) {           /* a team word's association: its file's, else a guest's, else none (0xFD) */
                                        /* (run(): a SAVED edition's clubs - it replays as it was made, in the
                                           spec's files; the world gate, ct_wassoc, acts when an edition is made) */
    for (int a = 0; a < na; a++) if (AFILE(a) == (id & 0xFF)) return a;
    for (int g = 0; g < ngu; g++) if ((gu[8 * g] | gu[8 * g + 1] << 8) == id) return gu[8 * g + 2];
    return 0xFD;
}
static void snapshot(void) {            /* the edition's entrants (after access) + the reserve clubs for group fills */
    static u8 seen[NC + 1];
    for (int i = 0; i <= NC; i++) seen[i] = 0;
    CT_ED.ne = 0; CT_ED.nf = 0; CT_ED.pad = ED_G2 | EDR | EDS;
    CT_ED.seed = rng;
    CT_ED.mgr = CT_IN.manager ? CT_IN.club[CT_IN.manager - 1].id : 0;
    for (int c = 0; c < ncup; c++)
        for (int r = 0; r < nrd[c]; r++)
            for (int i = 0; i < EN[c][r]; i++) { seen[E[c][r][i]] = 1; ed_add(E[c][r][i], c << 4 | r, EK[c][r][i]); }
    if (CT_IN.manager && FORCING && !seen[CT_IN.manager]) {   /* (a forced club in no round yet: kept in the
                                                                 edition with no place, for force_in; never a fill) */
        seen[CT_IN.manager] = 1; ed_add(CT_IN.manager, 0xFF, 0);
    }
    for (int c = 0; c < ncup; c++)      /* up to 4 reserves per cup: its associations' best clubs in no cup */
        for (int k = 0; con[c] && k < 4; k++) {
            int b = 0;
            for (int i = 1; i <= CT_IN.nclub; i++)
                if (!taken[i] && !seen[i] && in_cup(c, assoc(i)) && (!b || pts(i) > pts(b))) b = i;
            if (!b) break;
            seen[b] = 1;
            ed_add(b, 0xFF, 0);
        }
    CT_ED.mark = 0x4543;
}
#define GAME_RB(c, mr, x) ((mr) + (x))   /* (a game contest's calendar round byte -> the cup's round: its stage) */
static int mainr(int c) {               /* cup c's main round (the game's contest plays it), -1 none */
    int mr = -1;
    for (int r = 0; r < nrd[c]; r++) if (RND(c, r)[17]) mr = r;
    return mr;
}
static int live_cup(void) {
    /* 4.1.1: the cup whose game contest the career club is alive in, from its results (CT_ED.f): its main round's
       result goes on in the same cup (a group place to its next round, a knockout won but not the final), no later
       round of it lost or leaving the cup, the final not won. Its later rounds stay the game contest's (CT_SEG kind
       0x40: ct_gamein reads their results); another cup's round meanwhile waits (ct_round) */
    for (int c = 0; c < ncup; c++) {
        int mr = mainr(c);
        if (mr < 0) continue;
        int v = forced(c, mr);
        if (v < 0) continue;
        const u8 *R = RND(c, mr);
        u8 t = R[0] == K_GROUPS ? (v >= 1 && v <= 4 ? R[12 + v - 1] : OUT) : (v == 1 ? R[10] : OUT);
        int on = t != OUT && t != CHAMP && t >> 4 == c;
        for (int r = mr + 1; on && r < nrd[c]; r++) {
            int w = forced(c, r);
            if (w == 0) on = 0;
            else if (w > 0 && (RND(c, r)[10] == CHAMP || RND(c, r)[10] >> 4 != c)) on = 0;
        }
        if (on) return c;
    }
    return -1;
}
static int run(int stop) {              /* the edition from its entrants, the career club's results forced; stop: at
                                           its next unplayed game (CT_SEG), 1 returned */
    static u16 idx[NED];
    CT_IN.nclub = 0;
    CT_IN.manager = 0;
    for (int i = 0; i < CT_ED.ne; i++) {    /* the clubs: each team word once */
        u16 id = CT_ED.e[i].id0 | CT_ED.e[i].id1 << 8, sv = CT_ED.e[i].s0 | CT_ED.e[i].s1 << 8;
        int k = 0;
        for (int j = 0; j < CT_IN.nclub; j++) if (CT_IN.club[j].id == id) { k = j + 1; break; }
        if (!k) {
            k = ++CT_IN.nclub;
            CT_IN.club[k - 1].id = id; CT_IN.club[k - 1].assoc = (u8)assoc_of(id);
            CT_IN.club[k - 1].str = (u32)(sv & 0xFFF) * 16; CT_IN.club[k - 1].pts = rpts(id);
            taken[k] = 0;
            if (CT_ED.mgr && id == CT_ED.mgr) CT_IN.manager = k;
        }
        idx[i] = k;
        if (CT_ED.e[i].cr != 0xFF) taken[k] = 1;
    }
    if (CT_IN.manager && FORCING) taken[CT_IN.manager] = 1;
    rng = CT_ED.seed ? CT_ED.seed : 1;
    clear_run();
    for (int i = 0; i < CT_ED.ne; i++)
        if (CT_ED.e[i].cr != 0xFF) enter(CT_ED.e[i].cr >> 4, CT_ED.e[i].cr & 15, idx[i], 0, CT_ED.e[i].s1 >> 4);
    g_stop = stop;
    g_live = stop ? live_cup() : -1;
    CT_SEG.kind = 0xFF;
    /* every round in calendar order: month (8 = August first, the season's order), then cup, then round */
    for (int mo = 0; mo < 12; mo++) {
        int month = (mo + 7) % 12 + 1;
        for (int c = 0; c < ncup; c++)
            for (int r = 0; r < nrd[c]; r++)
                if (RND(c, r)[9] == month && ct_round(c, r)) return 1;
    }
    return 0;
}
void ct_finish(void) {                  /* this season's edition finished, as played: the next one's holders (before
                                           the season end's tables fill CT_IN: run() uses CT_IN for the edition) */
    if (!CT_SPEC) return;
    if (CT_ED.mark != 0x4543 && CT_ST.mark != 0x5443) {   /* the first season end: the 2027 editions (the build's) */
        parse();
        for (int c = 0; c < ncup; c++) {
            const u8 *e = s1h + 8 * c;
            u16 w = e[0] | e[1] << 8;
            if (!w || w == 0xFFFF) continue;
            CT_ST.hold[c].id = w; CT_ST.hold[c].assoc = e[2];
            CT_ST.hold[c].str = e[4] | e[5] << 8 | e[6] << 16 | e[7] << 24; CT_ST.hold[c].pts = 0;
        }
        return;
    }
    if (CT_ED.mark != 0x4543) return;
    parse();
    run(0);
    for (int c = 0; c < ncup; c++) {
        int w = CT_OUT.winner[c];
        if (!w && CT_ST.mark != 0x5443) {          /* (B2, the first season end: a cup season 1 did not play - the
                                                       Intercontinental - keeps the build's 2027 winner) */
            const u8 *e = s1h + 8 * c;
            u16 h = e[0] | e[1] << 8;
            if (h && h != 0xFFFF) {
                CT_ST.hold[c].id = h; CT_ST.hold[c].assoc = e[2];
                CT_ST.hold[c].str = e[4] | e[5] << 8 | e[6] << 16 | e[7] << 24; CT_ST.hold[c].pts = 0;
            }
            continue;
        }
        if (!w) continue;
        CT_ST.hold[c].id = CT_IN.club[w - 1].id; CT_ST.hold[c].assoc = CT_IN.club[w - 1].assoc;
        CT_ST.hold[c].str = CT_IN.club[w - 1].str; CT_ST.hold[c].pts = CT_IN.club[w - 1].pts;
    }
    CT_ED.mark = 0;
}
void ct_season(void) {                  /* the season end (after ct_finish and the tables): the next edition built */
    parse();
    CT_ED.mark = 0;
    CT_ED.pad = ED_G2 | EDR | EDS;      /* (the new edition's rules from its access on: snapshot keeps them) */
    rng = CT_IN.seed ? CT_IN.seed : 1;
    for (int c = 0; c < NCUP; c++) for (int r = 0; r < NRD; r++) EN[c][r] = 0;
    for (int c = 0; c < ncup; c++) if (CT_LP[c]) lp_clear(c);
    ct_wcups();                         /* (4.2 ctworld: the cups this world plays; the others get no entrant, no
                                           reserve, no list - and keep no holder: the build's 2027 winner is no club
                                           of this world) */
    for (int c = 0; c < ncup; c++) if (!con[c]) CT_ST.hold[c].id = 0;
    access();
    snapshot();
    CT_ST.mark = 0x5443; CT_ST.season++;
    run(1);
}
void ct_result(u32 v) {                 /* the career club's game in CT_SEG ended: ko 1 won / 0 lost, groups its place */
    if (!CT_SPEC || CT_ED.mark != 0x4543 || CT_SEG.kind == 0xFF) return;
    parse();
    if (CT_ED.nf < 16) {
        CT_ED.f[CT_ED.nf].c = CT_SEG.cup; CT_ED.f[CT_ED.nf].r = CT_SEG.round; CT_ED.f[CT_ED.nf].v = (u8)v;
        CT_ED.nf++;
    }
    run(1);
}
u32 ct_gamein(u32 id, u32 nx, u32 won) {
    /* 4.1.1 (ct_daily): CT_SEG a knockout round of the game contest in slot 3 (kind 0x40: after its main round; 0x80:
       a knockout main round), id = slot 3's contest id, nx = the calendar round byte of the club's next slot-3 entry
       (0xFFFF: none left), won = the contest's winner is the club. The rounds the club got past -> won, none left ->
       its round lost (the final: won when the contest is the club's). 1: CT_SEG moved (ct_daily: its next game) */
    if (!CT_SPEC || CT_ED.mark != 0x4543 || CT_SEG.kind == 0xFF) return 0;
    if (!(CT_SEG.kind & 0x40) && CT_SEG.kind != (0x80 | K_KO) && CT_SEG.kind != (0x80 | K_GROUPS)) return 0;
    parse();
    int c = CT_SEG.cup, mr = c < ncup ? mainr(c) : -1;
#ifdef NATIVE
    if (id == 0xFFFF) id = gid[c];      /* (conti.py --test: the cup's own) */
#endif
    if (mr < 0 || !gid[c] || gid[c] != (u8)id) return 0;
    int k = CT_SEG.round, g = nx == 0xFFFF ? -1 : GAME_RB(c, mr, (int)nx);
    for (int i = 0; i < CT_ED.nf; i++)  /* 4.3 row 122: (cup, round) recorded once (ct_s3out, then ct_daily's .gk) */
        if (CT_ED.f[i].c == c && CT_ED.f[i].r == k) return 0;
    if (g == k || (g >= 0 && g < k) || g >= nrd[c]) return 0;    /* (its other leg / not this contest's) */
    int grp = RND(c, k)[0] == K_GROUPS;  /* (its group stage unreported - a 4.1 save, ct_gpre's miss: past it, 1st;
                                           none left, out: 4th; a 3rd's move is ct_gpre's) */
    if (g > k) {
        for (int r = k; r < g && CT_ED.nf < 16; r++) {
            CT_ED.f[CT_ED.nf].c = (u8)c; CT_ED.f[CT_ED.nf].r = (u8)r; CT_ED.f[CT_ED.nf].v = 1; CT_ED.nf++;
        }
    } else if (CT_ED.nf < 16) {
        CT_ED.f[CT_ED.nf].c = (u8)c; CT_ED.f[CT_ED.nf].r = (u8)k;
        CT_ED.f[CT_ED.nf].v = grp ? RND(c, k)[7] : RND(c, k)[10] == CHAMP && won ? 1 : 0; CT_ED.nf++;
    }
    run(1);
    return 1;
}
static const u8 *s1list(int c, int *m) {   /* B2: cup c's season-1 main-round list in the block (words), or 0 */
    if (!s1e) return 0;
    const u8 *p = s1e + 8 + 5 * (s1e[2] | s1e[3] << 8);
    for (int k = 0; k < ncup; k++) {
        int n = p[0];
        if (k == c) { *m = n; return n ? p + 1 : 0; }
        p += 1 + 2 * n;
    }
    return 0;
}
u32 ct_new1(u32 mgr) {                  /* 4.0.6 B2: a new career (or a season-1 save without an edition): the season-1
                                           edition from the build's block - its main rounds as the exe's lists, the
                                           clubs entering later rounds, a fixed seed; the career club's games forced
                                           from here as in any season. 1: built */
    if (!CT_SPEC) return 0;
    CT_ED.mark = 0;                     /* (4.1.1: the new block, never an earlier career's edition's) */
    parse();
    if (!s1e) return 0;
    u32 n = s1e[2] | s1e[3] << 8;
    if (n > NED) n = NED;
    CT_ED.mark = 0; CT_ED.ne = (u16)n; CT_ED.nf = 0; CT_ED.pad = 1 | ED_G2 | EDR;
    CT_ED.seed = s1e[4] | s1e[5] << 8 | s1e[6] << 16 | (u32)s1e[7] << 24;
    CT_ED.mgr = (u16)mgr == 0xFFFF ? 0 : (u16)mgr;
    const u8 *e = s1e + 8;
    for (u32 i = 0; i < n; i++, e += 5) {
        CT_ED.e[i].id0 = e[0]; CT_ED.e[i].id1 = e[1]; CT_ED.e[i].cr = e[2]; CT_ED.e[i].s0 = e[3]; CT_ED.e[i].s1 = e[4];
    }
    CT_ED.mark = 0x4543;
    return 1;
}
u32 ct_load1(u32 mgr) {                 /* 4.0.6 B2 M3, after a load: a season-1 save from before B2 (no edition, no
                                           first season end yet) gets the season-1 edition, as a new career. 1: built */
    if (CT_ED.mark == 0x4543 || CT_ST.mark == 0x5443) return 0;
    return ct_new1(mgr);
}
void ct_resume(void) {                  /* after a load: CT_SEG again from the saved edition */
    if (!CT_SPEC || CT_ED.mark != 0x4543) { CT_SEG.kind = 0xFF; return; }
    parse();
    run(1);
}

#define OFF(t, f) ((u32) __builtin_offsetof(struct t, f))
const u32 CT_LAYOUT[] = { sizeof(struct ct_in), sizeof(struct ct_state), sizeof(struct ct_out),
                          OFF(ct_in, league), OFF(ct_in, cup), OFF(ct_in, ap), OFF(ct_in, cl), OFF(ct_in, club),
                          OFF(ct_out, winner), OFF(ct_out, second), OFF(ct_out, last), OFF(ct_out, nent),
                          OFF(ct_out, ent), OFF(ct_out, res), NA, NL, NC, NCUP, NRD, NE,
                          sizeof(struct ct_ed), sizeof(struct ct_seg) };

/* --- a group stage's end in the game's contest (lp36's lp_gend vector, after cseg_8A2CE) ----------------------------- */
static u32 w16(const u8 *p) { return p[0] | p[1] << 8; }
static u32 w32(const u8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }
static int reported(int c, int r) {     /* the club's result of cup c's round r already given (CT_ED.f) */
    for (int i = 0; i < CT_ED.nf && i < 16; i++) if (CT_ED.f[i].c == c && CT_ED.f[i].r == r) return 1;
    return 0;
}
static u32 gplace(const u8 *diy, u8 id) {
    /* a conti group stage's DIY (DIY_competitionStart; a type-2 slot holds it at +41Fh): the career club's group
       complete -> its place (once; 0: not yet / not ours). +4Fh groups, +51h their size, +6Dh each group's rows in the
       game's own order (offsets, 18 bytes each: the place), rows +2B3h (+4 played), team words +12Dh */
    if (!CT_SPEC || CT_ED.mark != 0x4543 || !CT_ED.mgr) return 0;
    parse();
    int c = -1;
    for (int i = 0; i < ncup; i++) if (gid[i] && gid[i] == id) c = i;
    if (c < 0) return 0;
    int mr = -1;
    for (int r = 0; r < nrd[c]; r++) if (RND(c, r)[17]) mr = r;
    if (mr < 0 || RND(c, mr)[0] != K_GROUPS || reported(c, mr)) return 0;
    int ng = w16(diy + 0x4F), gs = w16(diy + 0x51), need = (gs - 1) * (RND(c, mr)[8] ? RND(c, mr)[8] : 2);
    if (ng != RND(c, mr)[6] || gs != RND(c, mr)[7] || ng < 1 || ng > 16 || gs < 2 || gs > 16) return 0;
    for (int g = 0; g < ng; g++) {
        int place = 0;
        for (int q = 0; q < gs; q++) {
            int row = w16(diy + 0x6D + 2 * (g * gs + q)) / 18;
            if (row >= 64) return 0;
            if ((u16)w16(diy + 0x12D + 2 * row) == CT_ED.mgr) place = q + 1;
        }
        if (!place) continue;
        for (int q = 0; q < gs; q++)                    /* (its group complete: every row played them all) */
            if ((int)w16(diy + 0x2B3 + w16(diy + 0x6D + 2 * (g * gs + q)) + 4) != need) return 0;
        if (gid[ncup] && gid[ncup] <= gs) place = gid[ncup];   /* (CONTI_GPLACE, test builds) */
        /* every place (4.1.1): a move into another cup (the Libertadores 3rd to the Sudamericana play-off), a place
           that goes on in the same cup (its round of 16 stays the game contest's: ct_gamein reads it) or out (the
           club's next game in another cup: the Recopa, the Intercontinental) */
        return (u32)place;
    }
    return 0;
}
u32 ct_gpre(u8 *diy) {
    /* 4.0.1: lp_gend's group stage end, BEFORE cseg_8A2CE reshapes the DIY for the next stage: the career club's place
       (ct_gend's own reading after it found no club - the Libertadores 3rd never reached the Sudamericana play-off) */
    return gplace(diy, diy[0x2D]);
}
u32 ct_gend(u8 *diy, u8 *diycopy, u32 sel) {
    /* -> the career club's place in its group (0: not in this contest). A Libertadores-style knockout after the groups
       (draw 'seeded_1v2', 8 groups): the qualifiers' list rewritten as the real draw - the group winners by points,
       each against a drawn runner-up of another group if possible, the winner at home in the second leg */
    if (!CT_SPEC) return 0;
    parse();
    int c = -1;
    for (int i = 0; i < ncup; i++) if (gid[i] && gid[i] == diy[0x2D]) c = i;
    if (c < 0) return 0;
    int ng = w16(diy + 0x4F), gs = w16(diy + 0x51), place = 0, mg = 0;
    if (ng < 1 || ng > 16 || gs < 2 || gs > 16) return 0;
    for (int g = 0; g < ng; g++)
        for (int q = 0; q < gs; q++) {
            u32 off = w16(diy + 0x6D + 2 * (g * gs + q));
            const u8 *rec = (const u8 *)(sel + w32(diy + 0x2B3 + off));
            if (CT_ED.mgr && (u16)(rec[0] | rec[1] << 8) == CT_ED.mgr) { place = q + 1; mg = g; }
        }
    int mr = -1;
    for (int r = 0; r < nrd[c]; r++) if (RND(c, r)[17]) mr = r;
    if (place && gid[ncup] && gid[ncup] <= gs) {   /* (CONTI_GPLACE, test builds: the club's row moved to that place,
                                                      so the game's own qualifiers agree with conti.c's) */
        u8 *a = diy + 0x6D + 2 * (mg * gs + place - 1), *b = diy + 0x6D + 2 * (mg * gs + gid[ncup] - 1), t;
        t = a[0]; a[0] = b[0]; b[0] = t; t = a[1]; a[1] = b[1]; b[1] = t;
        place = gid[ncup];
    }
    if (mr >= 0 && mr + 1 < nrd[c] && ng == 8 && RND(c, mr + 1)[0] == K_KO && RND(c, mr + 1)[4] == D_SEED12) {
        u8 fr[8], sr[8], fg[8], sg[8];
        u32 fp[8];
        for (int g = 0; g < 8; g++) {
            u32 o1 = w16(diy + 0x6D + 2 * (g * gs)), o2 = w16(diy + 0x6D + 2 * (g * gs + 1));
            fr[g] = (u8)(o1 / 18); sr[g] = (u8)(o2 / 18); fg[g] = sg[g] = (u8)g;
            fp[g] = w16(diy + 0x2B3 + o1 + 16) * 64 + below(64);
        }
        for (int i = 1; i < 8; i++) { int j = i; u8 a = fr[i], b = fg[i]; u32 x = fp[i];   /* winners by points */
            while (j > 0 && fp[j - 1] < x) { fr[j] = fr[j - 1]; fg[j] = fg[j - 1]; fp[j] = fp[j - 1]; j--; }
            fr[j] = a; fg[j] = b; fp[j] = x; }
        rng ^= CT_ED.seed + (u32)place * 2654435761u;
        for (int tries = 0; tries < 50; tries++) {
            for (int i = 7; i > 0; i--) { int j = below(i + 1); u8 t = sr[i]; sr[i] = sr[j]; sr[j] = t;
                t = sg[i]; sg[i] = sg[j]; sg[j] = t; }
            int ok = 1;
            for (int k = 0; k < 8; k++) if (sg[k] == fg[k]) ok = 0;
            if (ok) break;
        }
        for (int k = 0; k < 8; k++) { diycopy[0x59 + 2 * k] = sr[k]; diycopy[0x59 + 2 * k + 1] = fr[k]; }
    }
    if (mr >= 0 && mr + 1 < nrd[c] && RND(c, mr)[19] && RND(c, mr + 1)[4] == D_PLACE) {
        /* a league stage's top n per region into a by-place round (ACLE: 1 v 8, 2 v 7 ... in each region; the better
           placed at home in the second leg) */
        int n = RND(c, mr)[19], k = 0;
        for (int g = 0; g < ng; g++)
            for (int q = 0; q < n / 2; q++) {
                diycopy[0x59 + k++] = (u8)(w16(diy + 0x6D + 2 * (g * gs + n - 1 - q)) / 18);
                diycopy[0x59 + k++] = (u8)(w16(diy + 0x6D + 2 * (g * gs + q)) / 18);
            }
    }
    return place;
}
