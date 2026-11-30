/* 4.3 passes package (MC GO 21/11, design internal/handoff/passes-43-design.md, step 0 passes-43-step0-report.md):
   the pass / receiver core. Pure C: no globals, no exe address; the obj4 glue (step 2) fills PassIn from the game's
   TeamGeneralInfo / Sprite, calls pass_step and applies PassOut. Tested on the host (tests/test_passes.py), exhaustive
   state x event table with red twins.

   One descriptor per team (24 B, PassDesc), a 4-state machine:
     FREE    no pass of ours
     WAIT    a targeted pass the game drives (its own MEET / STAY / RUN-ON-by-spin: we only add exits)
     RUNON   a through pass: the receiver runs to the aim point M (team.ballX/Y = M every tick -> the game's dest write,
             w1_dest in 4.2 builds, copies it)
     CHASE   the pass was cancelled the game's way (passingToPlayer = 0): the nearest man chases; FREE on the next tick
   Events (PassIn.ev): EV_PASS (DoPass returned, sites P), EV_TICK (site F, after the game's UpdatePlayerBeingPassedTo
   and PRESS2), EV_AT (site T, after ApplyBallAfterTouch: the human's after-touch window).

   Receiver unlock (design 2): a targeted pass whose receiver the game holds (STAY / RUN-ON while the ball is >= 512, or
   the jog while it rolls slower: human team, a long / spin flag) and whose ball is predicted to stop short of him by
   more than UNLOCK_GAP -> CHASE. CPU receivers are never held (the game always MEETs), so CPU play is untouched.

   The ball's law (corrected after step 0): per frame the ball moves speed x cos x 41/64 / 65536 px (swos.asm 69650,
   CalculateDeltaXAndY; cos >> 8 = 127 on an axis) and loses a = 13 + the pitch adjust; so the roll left from speed v is
   sum_{k>=1} max(v - k a, 0) x 127 x 41 / (128 x 64 x 512) px (pass_reach; the 18 free stops measured at step 0
   within 3 px, tests/test_passes.py). */
#ifndef PASSES_TYPES
typedef unsigned char u8;
typedef signed char s8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned int u32;
typedef int s32;
#endif

enum { PS_FREE, PS_WAIT, PS_RUNON, PS_CHASE };
enum { PK_NONE, PK_PLAIN, PK_THROUGH };
enum { EV_PASS = 1, EV_TICK, EV_AT };
enum { POS_ANY, POS_G, POS_D, POS_M, POS_A };
/* PassOut.w: what the glue writes into the game */
enum {
    W_CANCEL = 1,       /* passingToPlayer = 0, passingBall = 0 (the game's own cancel, swos.asm 116361-116363) */
    W_CLRPTR = 2,       /* passToPlayerPtr = 0 (UNLOCK_CTL 1, U-B: the receiver goes to the human) */
    W_TBALL = 4,        /* team.ballX/Y = (tbx, tby) */
    W_BALL = 8,         /* ball destX/Y = (bdx, bdy), speed = bspeed */
    W_SETREC = 16,      /* passToPlayerPtr = mate rec (a through pass's receiver) */
    W_FLAGS = 32,       /* leftSpin = rightSpin = longPass = longSpinPass = 0, spinTimer = -1 */
};
/* the pitch (SWOS pixels, swos.asm 116297-116318) */
enum { PITCH_X0 = 81, PITCH_X1 = 590, PITCH_Y0 = 129, PITCH_Y1 = 769, FIELD_W = 672, FIELD_H = 880,
       GOAL_X0 = 272, GOAL_X1 = 400, BOX6 = 32, CENTRE_X0 = 285, CENTRE_X1 = 386, MARGIN = 8,
       V_SLOW = 512, V_MIN = 1024, V_MAX = 3072, N_MATES = 10 };

typedef struct {        /* knob row (32 B; KNOBS 5.6 row at step 5, a test switch before) */
    u8 on;              /* 0 = the original game, nothing else is read */
    u8 unlock;          /* PASS_UNLOCK 0 / 1 */
    u8 gap;             /* UNLOCK_GAP px */
    u8 aim;             /* (UNLOCK_AIM: dropped at step 1 for room - the game's chase to the ball's current position) */
    u8 edge;            /* UNLOCK_EDGE: a receiver outside the lines may chase a ball inside them */
    u8 ctl;             /* UNLOCK_CTL 0 = U-A (he fetches it), 1 = U-B (handed to the human) */
    u8 tp_on;           /* 0 off, 1 human, 2 human + CPU */
    u8 tp_input;        /* 0 = FIRE then BACK, 1 = button 2 (the glue sends EV_AT with stick 4 on it), 2 both */
    u8 tp_win;          /* ticks after the kick */
    u8 tp_xmin, tp_xmax;        /* |dx| passer -> receiver, px */
    u8 tp_ymin, tp_ymax;        /* the receiver's advance, px */
    u8 tp_zone;         /* both men in the central column */
    u8 tp_lead;         /* px ahead of the receiver */
    u8 tp_over;         /* px past M where the ball dies */
    u8 tp_err;          /* PASSING error scale, sixteenths of the table */
    u8 tp_cpu;          /* CPU chance, sixteenths at PASSING 7 */
    u8 tp_pos;          /* with RUOLI: 0 anyone, 1 passer M, 2 M -> A */
    u8 pad[13];
} PassKnobs;

typedef struct { s32 x, y, ok, pos; } Mate;        /* ok: a PL_NORMAL outfielder, not the passer */

typedef struct {        /* all 32-bit: the glue widens once, the core stays free of 16-bit prefixes */
    s32 ev, human, live, targeted;      /* targeted: passingToPlayer && passToPlayerPtr == the descriptor's receiver */
    s32 flags;          /* bit 0 longPass dword != 0, bit 1 left / right spin */
    s32 bdir;           /* ball fullDirection 0..255 */
    s32 rbear;          /* receiver fullDirection (bearing ball -> him) */
    s32 rec;            /* EV_PASS: the receiver's mate index (-1 none); else the current passToPlayerPtr's */
    s32 bx, by, bz, bdx, bdy;           /* ball position, destination */
    s32 bspeed;
    s32 friction;       /* 13 + pitch adjust */
    s32 fwd;            /* +1 the team attacks toward y increasing, -1 toward y decreasing */
    s32 px, py;         /* passer */
    s32 passing, ppos, ruoli;           /* the passer's PASSING 0..7, file position (POS_*), RUOLI on */
    s32 stick;          /* EV_AT: (facing at the kick - stick) & 7, -1 centred */
    s32 win;            /* EV_AT: ticks since the kick */
    s32 offpitch;       /* the receiver stands outside the lines */
    s32 tick;           /* currentGameTick */
    Mate m[N_MATES];
} PassIn;

typedef struct {        /* 24 B, one per team, cleared at kick-off, never saved */
    u8 kind, state, rec, pad0;
    u32 pad1;
    s32 mx, my;         /* the through pass's aim point M */
    s32 pad[2];
} PassDesc;

typedef struct {        /* scratch per call, 32-bit like PassIn */
    s32 w, rec, why;
    s32 tbx, tby, bdx, bdy, bspeed;
} PassOut;

enum { WHY_NONE, WHY_SHORT, WHY_EDGE, WHY_THROUGH, WHY_CPU_THROUGH, WHY_RUNON_SHORT, WHY_PAST, WHY_SLOW, WHY_LOST };

/* the roll left from speed v on friction a, px (the corrected law) */
u32 pass_reach(u32 v, u32 a)
{
    u32 n, s;
    if (!a || v <= a) return 0;
    n = (v - 1) / a;
    s = n * v - a * (n * (n + 1) / 2);
    return (s / 64 * 5207) >> 16;                 /* 127 x 41 / (128 x 64 x 512) = 5207 / 2^22 */
}

static u32 isqrt(u32 x)
{
    u32 r = 0, b = 1u << 30;
    while (b > x) b >>= 2;
    while (b) {
        if (x >= r + b) { x -= r + b; r = (r >> 1) + b; } else r >>= 1;
        b >>= 2;
    }
    return r;
}

static s32 iabs(s32 v) { return v < 0 ? -v : v; }
#define IN(v, lo, hi) ((u32)((v) - (lo)) <= (u32)((hi) - (lo)))      /* lo <= v <= hi, one compare */

static u32 vlen(s32 x, s32 y) { return isqrt((u32)(x * x + y * y)); }

/* the ball stops short of point (tx, ty) by more than gap px, along its line of travel (u = its destination - ball) */
static int stops_short(const PassIn *in, s32 tx, s32 ty, u32 gap)
{
    s32 ux = in->bdx - in->bx, uy = in->bdy - in->by;
    s32 dot = ux * (tx - in->bx) + uy * (ty - in->by);
    if (in->bz || dot <= 0) return 0;
    /* projection dot / |u| > reach + gap, exact in integers: dot >= (reach + gap + 1) |u| (dot > 0 so |u| >= 1) */
    return (pass_reach(in->bspeed, in->friction) + gap + 1) * vlen(ux, uy) <= (u32)dot;
}

/* the game holds the receiver (design 1.3; the caller checks the human team): a flag, the ball heading within 64 of
   his bearing at >= 512 (STAY / RUN-ON), within 7 below it while the ball still rolls (the jog) */
static int held(const PassIn *in)
{
    s32 d = iabs((s8)(in->bdir - in->rbear));
    if (!in->flags || !in->bspeed) return 0;
    return d <= (in->bspeed >= V_SLOW ? 64 : 7);
}

#define CENTRAL(x) IN(x, CENTRE_X0, CENTRE_X1)

/* the through pass's receiver: the nearest mate in the box (advance tp_ymin..tp_ymax, |dx| tp_xmin..tp_xmax; with
   TP_ZONE both men central; with RUOLI and TP_POS the passer a M, and with TP_POS 2 the receiver an A); -1 none */
__attribute__((noinline)) static int pick(const PassKnobs *k, const PassIn *in)
{
    int i, best = -1, pos = in->ruoli ? k->tp_pos : 0;
    s32 bd = 0x7fffffff;
    if ((k->tp_zone && !CENTRAL(in->px)) || (pos && in->ppos != POS_M)) return -1;
    for (i = 0; i < N_MATES; i++) {
        const Mate *m = &in->m[i];
        s32 dx = m->x - in->px, dy = m->y - in->py, adv = dy * in->fwd, ax = iabs(dx), d = dx * dx + dy * dy;
        if (!m->ok || adv < k->tp_ymin || adv > k->tp_ymax || ax < k->tp_xmin || ax > k->tp_xmax) continue;
        if ((k->tp_zone && !CENTRAL(m->x)) || (pos == 2 && m->pos != POS_A)) continue;
        if (d < bd) { bd = d; best = i; }
    }
    return best;
}

static const u8 err_px[8] = { 24, 20, 16, 12, 9, 6, 3, 0 };

static s32 clamp(s32 v, s32 lo, s32 hi) { return v < lo ? lo : v > hi ? hi : v; }

/* a through pass to mate r: aim M, the ball's destination and weight; PASSING error from tick bits (no Rand) */
static void through(const PassKnobs *k, const PassIn *in, PassDesc *d, PassOut *o, int r, int variant)
{
    const Mate *m = &in->m[r];
    s32 mx = variant == 4 ? in->px : m->x, my = m->y + in->fwd * k->tp_lead;
    s32 e = (err_px[in->passing & 7] * k->tp_err) >> 4, ex, ey, dx, dy, dist;
    u32 a = in->friction, want, v;
    ex = (e * ((s32)(in->tick & 15) - 8)) >> 3;      /* arithmetic shift: floor, deterministic */
    ey = (e * ((s32)((in->tick >> 4) & 15) - 8)) >> 3;
    mx = clamp(mx + ex, PITCH_X0 + MARGIN, PITCH_X1 - MARGIN);
    e = mx > GOAL_X0 && mx < GOAL_X1 ? BOX6 : MARGIN;   /* in front of goal: out of the keeper's 6-yard box */
    my = clamp(my + ey, PITCH_Y0 + e, PITCH_Y1 - e);
    dx = mx - in->bx;
    dy = my - in->by;
    dist = (s32)vlen(dx, dy);
    want = (u32)dist + k->tp_over;
    for (v = V_MIN; v < V_MAX && pass_reach(v, a) < want; v += 4)  /* the lightest ball that reaches M + over */
        ;
    while (iabs(dx) < FIELD_W && iabs(dy) < FIELD_H && (dx | dy)) { dx *= 2; dy *= 2; }
    /* doubled until off the field, as DoPass 108470 */
    d->kind = PK_THROUGH;
    d->state = PS_RUNON;
    d->rec = (u8)r;
    d->mx = o->tbx = mx;
    d->my = o->tby = my;
    o->w |= W_BALL | W_SETREC | W_FLAGS | W_TBALL;
    o->rec = r;
    o->bdx = in->bx + dx;
    o->bdy = in->by + dy;
    o->bspeed = v;
}

void pass_step(const PassKnobs *k, const PassIn *in, PassDesc *d, PassOut *o)
{
    int r, variant, why;
    o->w = 0;
    o->why = WHY_NONE;
    if (!k->on) return;
    if (in->ev == EV_PASS) {                         /* a new DoPass ends whatever was ours */
        d->state = PS_FREE;
        d->kind = PK_NONE;
        if ((u32)in->rec >= N_MATES || !in->live) return;
        d->kind = PK_PLAIN;
        d->state = PS_WAIT;
        d->rec = in->rec;
        /* the CPU's through pass: automatic, a chance by PASSING */
        if (in->human || k->tp_on < 2 || ((in->tick >> 2) & 15) >= (u32)k->tp_cpu * (u32)(in->passing + 1) / 8u)
            return;
        variant = 4;
        why = WHY_CPU_THROUGH;
        goto thr;
    }
    if (d->state == PS_FREE) return;
    if (d->state == PS_CHASE || !in->live || !in->targeted || in->rec != d->rec) {
        if (d->state != PS_CHASE) o->why = WHY_LOST;
        d->state = PS_FREE;
        d->kind = PK_NONE;
        return;
    }
    if (in->ev == EV_AT) {                           /* the human's watch: FIRE then BACK (+ side) */
        if (d->state != PS_WAIT || !in->human || !k->tp_on || in->win >= k->tp_win) return;
        if ((u32)(in->stick - 3) > 2) return;
        variant = in->stick;
        why = WHY_THROUGH;
thr:
        r = pick(k, in);
        if (r < 0) return;
        through(k, in, d, o, r, variant);
        o->why = why;
        return;
    }
    /* EV_TICK */
    if (d->state == PS_WAIT) {
        if (!k->unlock || !in->human) return;        /* CPU receivers: never (the game always MEETs for them) */
        if (held(in) && stops_short(in, in->m[d->rec].x, in->m[d->rec].y, k->gap))
            why = WHY_SHORT;
        else if (k->edge && in->offpitch && IN(in->bx, PITCH_X0, PITCH_X1) && IN(in->by, PITCH_Y0, PITCH_Y1))
            why = WHY_EDGE;
        else
            return;
        goto cancel;
    }
    /* PS_RUNON: M each tick; exits */
    if ((in->by - in->m[d->rec].y) * in->fwd > 0) why = WHY_PAST;
    else if (in->bspeed < V_SLOW) why = WHY_SLOW;
    else if (k->unlock && stops_short(in, d->mx, d->my, k->gap)) { why = WHY_RUNON_SHORT; goto cancel; }
    else {
        o->w = W_TBALL;
        o->tbx = d->mx;
        o->tby = d->my;
        return;
    }
    d->state = PS_WAIT;                              /* past him or slow: back to the game's own receiver logic */
    o->why = why;
    return;
cancel:                                              /* the game's own cancel: the nearest man chases */
    o->w = W_CANCEL | k->ctl << 1;                   /* ctl 0 / 1 -> W_CLRPTR */
    o->why = why;
    d->state = PS_CHASE;
}

#ifdef PASSES_GLUE
/* ---- the obj4 glue (step 2): the band's asm stubs call pa_event after the game's routine at each site (P: DoPass,
   F: UpdatePlayerBeingPassedTo via PRESS2 when linked). The team is the game's A6. Game addresses are link externs. */
#ifdef PA_HOST          /* host tests: the game's memory is a buffer, its pointers 32-bit offsets into it */
extern u8 *pa_base, *PA_A6, *PA_BALL, *PA_CGT, *PA_ADJ, *PA_GSPL, *PA_TOP;
#define GP(v) (pa_base + (v))
#define PA_DATA
#else
extern u8 PA_A6[];      /* the A6 pseudo register (a dword: TeamGeneralInfo *) */
extern u8 PA_BALL[];    /* ballSprite */
extern u8 PA_CGT[];     /* currentGameTick (word) */
extern u8 PA_ADJ[];     /* pitchBallSpeedReductionAdjustment (word) */
extern u8 PA_GSPL[];    /* gameStatePl (word; 100 = ST_GAME_IN_PROGRESS) */
extern u8 PA_TOP[];     /* topTeamData */
#define GP(v) ((u8 *)(v))
#define PA_DATA __attribute__((section(".data")))
#endif

#define W16(b, o) (*(s16 *)((b) + (o)))
#define P32(b, o) (*(u32 *)((b) + (o)))       /* a game pointer field (32-bit) */
/* TeamGeneralInfo / Sprite offsets (swos.asm structs) */
enum { T_PLNUM = 0x04, T_SPR = 0x14, T_CTL = 0x20, T_PTR = 0x24, T_PBALL = 0x58, T_PTO = 0x5A, T_BX = 0x62, T_BY = 0x64,
       T_SPIN = 0x76, T_LSPIN = 0x78, T_RSPIN = 0x7A, T_LONG = 0x7C,
       S_X = 0x20, S_Y = 0x24, S_Z = 0x28, S_DIR = 0x2A, S_SPD = 0x2C, S_DX = 0x3A, S_DY = 0x3C, S_FDIR = 0x52 };

/* the band's data: the knob row (written at link time from the MODULE's defaults; PASSES_KNOBS = its address, the
   poke address) and the two descriptors (0 top, 1 bottom; match-time only, never saved) */
PA_DATA PassKnobs pa_knobs = { 0 };
PA_DATA PassDesc pa_desc[2] = { { 0 } };

void pa_event(int ev)
{
    u8 *t = GP(P32(PA_A6, 0)), *b = PA_BALL, *tab = GP(P32(t, T_SPR)), *r = 0, *c = 0;
    u32 rp = P32(t, T_PTR);
    PassIn in;
    PassOut o;
    int j;
    in.ev = ev;
    in.human = W16(t, T_PLNUM) != 0;
    in.live = W16(PA_GSPL, 0) == 100;
    in.targeted = W16(t, T_PTO) != 0;
    in.flags = (P32(t, T_LONG) != 0) | ((W16(t, T_LSPIN) | W16(t, T_RSPIN)) != 0) << 1;
    if (W16(b, S_DIR) < 0) in.flags = 0;                 /* a ball without direction: the game MEETs */
    if (!W16(t, T_SPIN)) in.flags = 0;                   /* the after-touch not latched yet (spinTimer 0: frames 1-2 carry
                                                            the kick's spin bit and the speed before the +12.5%): no hold */
    in.bdir = b[S_FDIR];
    in.bx = W16(b, S_X);
    in.by = W16(b, S_Y);
    in.bz = W16(b, S_Z);
    in.bdx = W16(b, S_DX);
    in.bdy = W16(b, S_DY);
    in.bspeed = *(u16 *)(b + S_SPD);
    in.friction = 13 + W16(PA_ADJ, 0);
    in.fwd = W16(GP(P32(tab, 0)), S_Y) < 449 ? 1 : -1;   /* the own keeper in the top half: attacks toward y + */
    if (P32(t, T_CTL)) c = GP(P32(t, T_CTL));
    in.px = c ? W16(c, S_X) : 0;
    in.py = c ? W16(c, S_Y) : 0;
    in.passing = in.ppos = in.ruoli = 0;                 /* (step 3: the passer's PASSING / position) */
    in.stick = -1;
    in.win = 0;
    in.tick = *(u16 *)PA_CGT;
    in.rec = -1;
    for (j = 0; j < N_MATES; j++) {                      /* the 10 outfielders (spritesTable: keeper first) */
        u8 *m = GP(P32(tab, 4 * (j + 1)));
        in.m[j].x = W16(m, S_X);
        in.m[j].y = W16(m, S_Y);
        in.m[j].ok = 1;
        in.m[j].pos = 0;
        if (P32(tab, 4 * (j + 1)) == rp && rp) { in.rec = j; r = m; }
    }
    in.rbear = r ? r[S_FDIR] : 0;
    in.offpitch = r && !(IN(W16(r, S_X), PITCH_X0, PITCH_X1) && IN(W16(r, S_Y), PITCH_Y0, PITCH_Y1));
    pass_step(&pa_knobs, &in, &pa_desc[t != PA_TOP], &o);
    if (o.w & W_CANCEL) { W16(t, T_PTO) = 0; W16(t, T_PBALL) = 0; }
    if (o.w & W_CLRPTR) P32(t, T_PTR) = 0;
    if (o.w & W_SETREC) P32(t, T_PTR) = P32(tab, 4 * (o.rec + 1));
    if (o.w & W_FLAGS) { W16(t, T_LSPIN) = W16(t, T_RSPIN) = 0; P32(t, T_LONG) = 0; W16(t, T_SPIN) = -1; }
    if (o.w & W_TBALL) { W16(t, T_BX) = o.tbx; W16(t, T_BY) = o.tby; }
    if (o.w & W_BALL) { W16(b, S_DX) = o.bdx; W16(b, S_DY) = o.bdy; *(u16 *)(b + S_SPD) = o.bspeed; }
}
#endif
