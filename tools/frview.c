/* tools/frview.c - 4.3 (Convergence; Enzo 25/11, MC design A 26/11): VISUAL. COMPETIZ.'s friendlies entry shows the
   season's four preseason friendlies, not only the last one. Linked by frview.py into obj1's OBJ1FREE sub-band FRVIEW
   (swreg.OBJ1FREE_USE); gplay's vc5_go (entry 8's on-select, A0 = SLOT4) jumps to the glue's fv_go through FV_GO.

   The game's view of a cup (cseg_37B74 -> DIY_cupMenu) draws the current round's ties: +51h of them (6 rows a page),
   tie i = the team indices at +2CDh + 2i (signed bytes), a club's name through +343h + 4 idx (its record's offset in
   the team cache, selTeamsPtr), flags +89h + i (80h played, 02h decided, 01h the second club won), the score +C9h + 2i
   (high byte the first club's goals) and +14Dh + 2i (the 90 minutes'). A friendly's slot 4 holds one tie (ko_one +
   gp_install, rebuilt for every friendly). fv_prep: ko[0] is this season's K_FR -> a copy of slot 4 in FR_BUF (frstep's
   FRSS slice buffer: read again by fr_slice before every use in fr_season / fr_step, never while a menu view is up) with
   one tie per friendly of FR_ST (the opponent, the venue bit; the score from FR_FG - 00 = not played: 'V', no
   score). A club not in the team cache (an open friendly's opponent before fr_step installs it; any club after a
   load): its record from the game's GetTeamPointer (the career's pool, else its team file - frchoose's names) copied
   whole into FR_BUF after the slot (684 B each, at most 3), +343h pointing there (the view reads the name at +5; a
   whole record, so anything else reading +343h sees a real one). Returns the copy (A0 for cseg_37B74), or 0 = the
   native view (another contest in slot 4, one friendly only, or GetTeamPointer gave nothing). fv_done (after the view): the view's +49h (DIYCupInit's state) into slot 4 and
   the work area (DIY_competitionStart) = slot 4, as cseg_8B7EA leaves them after a native view (slot 4 = the work
   area, which the view leaves in place). All addresses through the glue's FV_CTX (one table: few absolute
   references). */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

struct fvc {
    u8 *slot4;                          /* SLOT4: slot 4's contest (443h) */
    u8 *work;                           /* DIY_competitionStart: the view's work area */
    u8 *const *selptr;                  /* selTeamsPtr: the team cache (684-byte records, the team word at +0) */
    const u16 *numsel;                  /* its clubs */
    const u8 *fr_st;                    /* frstep FR_ST (12 B) */
    const u8 *fr_fg;                    /* frstep FR_FG (4 B: a nibble per goal count, XOR FFh) */
    u8 *buf;                            /* FR_BUF (>= 443h, frview.py asserts) */
    const u8 *gp_st;                    /* gplay GP_ST (ko[0] at +O_KO) */
    const u16 *mgr;                     /* GP_MGR: the career club */
    const u8 *seas;                     /* GP_SEAS */
    const u8 *season;                   /* seasonPlaying (FR_ST[0]'s season) */
    u32 *a0r;                           /* the game's A0 (fv_go sets it to the copy) */
    u32 d0r;                            /* (the glue's: the game's D0) */
    u16 *tloaded;                       /* teamsLoaded, lastLoadedExtNumber: GetTeamPointer's file load (LoadTeamFile) */
    u8 *lastext;
    const u8 *pl;                       /* 43-frtitle: the PLURAL title of the 4-friendlies view, inline (16 B, 0-padded; first byte 0 = none) */
};
#define SV_TL 0x444                     /* (FR_BUF: their values at fv_prep, for fv_done) */
#define SV_LE 0x446

u32 fv_gtp(u32 w);                      /* the glue: GetTeamPointer (D0 = w -> A0 = the record), D0 / A0 kept; 0 = none */
#ifdef FV_TRACE                         /* (test builds: why fv_prep gave the native view, FR_BUF + 44Fh) */
#define TR(c, v) ((c)->buf[0x44F] = (u8)(v))
#else
#define TR(c, v) ((void)0)
#endif
#define REC 684
#define XREC 0x450                      /* the uncached clubs' records in FR_BUF (after the slot copy) */

#define SLOT 0x443
#define NONE 0xFFFFu
#define w16(p) (*(const u16 *)(p))
#define p16(p, v) (*(u16 *)(p) = (u16)(v))   /* (x86: unaligned stores are fine; the smallest code) */
#define p32(p, v) (*(u32 *)(p) = (u32)(v))
static void copy(u8 *d, const u8 *s, u32 n) { while (n--) *d++ = *s++; }

static void ltf_undo(const struct fvc *c) {   /* (see fv_done) */
    if (*c->tloaded != w16(c->buf + SV_TL) || *c->lastext != c->buf[SV_LE]) {
        *c->lastext = c->buf[SV_LE];
        *c->tloaded = 0;
    }
}

static u32 toff(const struct fvc *c, u32 w, u32 *nx) {   /* club w's record offset from selTeamsPtr: the cache's,
                                           else a copy of GetTeamPointer's in FR_BUF (FFFFFFFFh: none) */
    for (u32 i = 0; i < *c->numsel; i++) if (w16(*c->selptr + REC * i) == w) return REC * i;
#ifdef FV_GTP0
    const u8 *r = 0;                    /* (test: GetTeamPointer gives nothing -> the native view; red twin t2) */
#else
    const u8 *r = (const u8 *)fv_gtp(w);
#endif
    TR(c, r ? (*nx >= 3 ? 0x13 : 0x10) : 0x11);
    if (!r || *nx >= 3) return 0xFFFFFFFFu;
    u8 *d = c->buf + XREC + REC * (*nx)++;
    copy(d, r, REC);
    p16(d, w);                          /* (teamFileBuffer's record can read FFFFh at +0 after GetTeamPointer - the
                                           name and the rest are the club's; the buffer reloads: ltf_undo) */
    return (u32)d - (u32)*c->selptr;
}

u32 fv_prep(const struct fvc *c) {
    const u8 *ko = c->gp_st + O_KO, *st = c->fr_st;
    if (w16(c->gp_st) != C_MAGIC || w16(ko) != C_MAGIC || ko[O_KIND] != C_KFR || ko[O_SEASON] != *c->seas ||
        st[0] != *c->season) {
        TR(c, 1);
        return 0;
    }
    u8 *d = c->buf;
    copy(d, c->slot4, SLOT);
    p16(d + SV_TL, *c->tloaded);
    d[SV_LE] = *c->lastext;
#ifdef FV_COPYONLY
    return (u32)d;                      /* (test: slot 4's copy as it is - the byte twin of fv_done vs a native view) */
#endif
    u32 n = 0, mgr = *c->mgr, nx = 0;
    for (u32 k = 0; k < 4; k++) {
        u32 w = w16(st + 2 + 2 * k);
        if (w == NONE || !w) continue;
        u32 home = st[10] >> k & 1, x = home ? mgr : w, y = home ? w : mgr, ox = toff(c, x, &nx), oy = toff(c, y, &nx);
        if (ox == 0xFFFFFFFFu || oy == 0xFFFFFFFFu) { ltf_undo(c); return 0; }
        u8 *pr = d + 0x2CD + 2 * n, f = 0;
        p16(d + 0x24D + 4 * n, x); p16(d + 0x24D + 4 * n + 2, y);
        p32(d + 0x343 + 8 * n, ox); p32(d + 0x343 + 8 * n + 4, oy);
        pr[0] = (u8)(2 * n); pr[1] = (u8)(2 * n + 1);
        u32 sc = 0;
        if (c->fr_fg[k]) {               /* played: ours first in FR_FG (00 = 15 / 15 = '-') */
            u32 g = (u8)~c->fr_fg[k], gf = g >> 4, ga = g & 15, gx = home ? gf : ga, gy = home ? ga : gf;
            f = (u8)(gx == gy ? 0x80 : 0x82 | (gy > gx));   /* (a draw: played, not decided - flag 2 with a level
                                           score is bplace's 'PASSA %a (MIGL. PIAZZ.)' line; a friendly's draw stands) */
            sc = gx << 8 | gy;
        }
        d[0x89 + n] = f;
        p16(d + 0xC9 + 2 * n, sc); p16(d + 0x14D + 2 * n, sc); p16(d + 0x1CD + 2 * n, 0);
        n++;
    }
    if (n < 2) { ltf_undo(c); return 0; }   /* (one friendly: slot 4's own tie, the native view) */
    TR(c, 0x20 | n);
#ifdef FV_TRACE
    c->buf[0x44E] = (u8)nx;             /* (test builds: the clubs named through GetTeamPointer) */
#endif
    p16(d + 0x31, 2 * n);
    p16(d + 0x4F, n);
    p16(d + 0x51, n);
    p16(d + 0x63, 0);
    p16(d + 0x149, 0);
    p16(d + 0x14B, 1);
    p16(d + 0x32F, 0);
    if (c->pl[0]) {                      /* (43-frtitle, Davide 02/12: the title bar of the 4-friendlies view reads AMICHEVOLI, the exe's own plural: the game draws the
                                           title from the INLINE name at +4 of the competition (cseg_45D92: StringCopy of DIY_competitionStart + 4, then the round);
                                           the copy and the work area get the plural, slot 4, the calendar label and the one-friendly native view keep the singular) */
        copy(d + 4, c->pl, 16);
        copy(c->work + 4, c->pl, 16);    /* (fv_done puts slot 4 back over the work area) */
    }
    return (u32)d;
}

/* fv_done: GetTeamPointer may have loaded a team file into teamFileBuffer for an uncached club. The buffer is the
   view's scratch then - the game's own idiom after reusing it: teamsLoaded = 0 (the next LoadTeamFile reads its file
   again) and lastLoadedExtNumber as it was. The team cache and the career pool are never written. */
void fv_done(const struct fvc *c) {
    ltf_undo(c);
    copy(c->slot4 + 0x49, c->buf + 0x49, 2);
#ifndef FV_NOWORK                       /* (world_friendlies_view_byte's red twin) */
    copy(c->work, c->slot4, SLOT);
#endif
}
