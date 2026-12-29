/* tools/fvtl.c - 5.0 (MC 6177, Antonino): VISUAL. COMPETIZ. > AMICHEVOLE > STAT > VIS. SQUADRE left the game. The list
   calls VerifyTeamLoaded on every club of the friendlies' view; an opponent not in the team cache stopped it (the game's
   int 3 at obj1+0x17064). Linked by fvtl.py into obj3. While the friendlies' view is up, a miss gets the club's whole
   record from the game's GetTeamPointer (frview's fv_gtp), kept in FR_BUF's record slots (frview's XREC): every caller
   under the view is covered. ChooseTeamForEditTactics keeps a NAME POINTER into each record until its list is left, so a
   slot is never reused: four slots (the four friendlies' opponents) and a fifth "blank row" one (empty name) for a club
   GetTeamPointer cannot give or one past the four - never the int 3 under the view (MC 6181). The team cache and the
   career pool are never written, so nothing of it can reach a save. Outside the view: the int 3 as before. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#ifndef FVT_PTR
#define FVT_PTR u32                     /* (a pointer held in an integer: the game is 32-bit; the host test widens it) */
#endif

struct fvt {                            /* (fvtl.py FVT_D: fixed-up addresses + our state) */
    FVT_PTR const *ctx;                 /* frview's FV_CTX */
    FVT_PTR (*gtp)(u32 w);              /* fv_gtp: GetTeamPointer's record, D0 / A0 kept; 0 = none */
    FVT_PTR go, fail;                   /* (the glue's: frview's fv_go, VerifyTeamLoaded's int 3) */
    u32 up;                             /* the view is up */
};
enum { CX_SEL = 2, CX_BUF = 6, CX_A0 = 11, CX_D0 = 12, CX_TL = 13, CX_LE = 14 };
#define REC 684
#define XREC 0x450
#ifndef NSLOT
#define NSLOT 4                         /* (+ 1: the blank row's) */
#endif
#define NONE 0xFFFFu
#define w16(p) (*(const u16 *)(p))
#ifndef FR_BUFSZ
#define FR_BUFSZ 4864                   /* (fvtl.py passes frnd.BUFSZ; the host test's default) */
#endif
_Static_assert(XREC + REC * (NSLOT + 1) <= FR_BUFSZ, "fvtl: FR_BUF (frnd.py BUFSZ)");

void fvt_up(struct fvt *d) {            /* before the view: the slots empty (fv_prep fills some for its copy) */
    u8 *b = (u8 *)d->ctx[CX_BUF] + XREC;
    for (u32 i = 0; i <= NSLOT; i++) *(u16 *)(b + REC * i) = NONE;
    d->up = 1;
}

u32 fvt_rec(struct fvt *d) {            /* 1 = A0 -> club D0's record */
    u8 *b = (u8 *)d->ctx[CX_BUF] + XREC, *f = 0;
    u32 w = w16(d->ctx[CX_D0]);
    if (!d->up || w == NONE) return 0;
    for (u32 i = 0; i <= NSLOT && !f; i++) if (w16(b + REC * i) == w) f = b + REC * i;
    if (!f) {
        const u8 *r = 0;
        for (u32 i = 0; i < NSLOT && !f; i++) if (w16(b + REC * i) == NONE) f = b + REC * i;
        if (f) {
            u16 *tl = (u16 *)d->ctx[CX_TL];
            u8 *le = (u8 *)d->ctx[CX_LE];
            u16 t0 = *tl;
            u8 l0 = *le;
            r = (const u8 *)d->gtp(w);
            if (*tl != t0 || *le != l0) { *le = l0; *tl = 0; }   /* (frview's ltf_undo) */
        }
#ifdef FVT_TWIN
        if (!r) return 0;               /* (host test's red twin: 6a4b9b5's three slots, no blank row) */
#endif
        u32 blank = !r;
        if (blank) {                    /* a real record (safe to open) with an empty name: the cache's first */
            f = b + REC * NSLOT;
            r = *(u8 *const *)d->ctx[CX_SEL];
        }
        for (u32 i = 0; i < REC; i++) ((volatile u8 *)f)[i] = r[i];
        if (blank) f[5] = 0;
        *(u16 *)f = (u16)w;
    }
    *(FVT_PTR *)d->ctx[CX_A0] = (FVT_PTR)f;
    return 1;
}
