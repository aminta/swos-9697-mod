/* 4.3 receiver unlock (Marco 18/11, an original-game bug; MC 29/11: the slim step-2 rule in PASSES 0x34300..0x34B00).
   A short ground pass to a human team's receiver whom the game holds (STAY / RUN-ON while the ball is >= 512, the jog
   while it rolls slower; a long / spin flag latched) and whose ball is predicted to stop short of him by more than GAP px
   -> the game's own cancel (passingToPlayer = passingBall = 0): the nearest man chases. Also a receiver outside the
   lines with the ball inside them (EDGE). CPU receivers are never held (the game always MEETs), so CPU play is untouched.
   Exactly passes.c step 2 (43-passes 627165d) with its release knobs as constants: PASS_UNLOCK 1, UNLOCK_GAP 12,
   UNLOCK_EDGE 1, UNLOCK_CTL 0 (U-A), TP_ON 0 (no through pass); no knob row, no descriptors (2 x {state, rec}).
   ON = setpieces' SP_OK bit 0 (a kick-off without SWOS++ and with GAMEPLAY ORIGINALE off, as every 4.3 gameplay
   change). Host twin: tests/test_unlock.py (== the step-2 reference hosttest/passes_ref/passes_step2.c over random games).

   The ball's law (step 0, corrected): per frame speed x cos x 41/64 / 65536 px, friction a = 13 + the pitch adjust; the
   roll left from v is sum_{k>=1} max(v - k a, 0) x 127 x 41 / (128 x 64 x 512) px. */
typedef unsigned char u8;
typedef signed char s8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned int u32;
typedef int s32;

enum { PS_FREE, PS_WAIT, PS_RUNON, PS_CHASE };     /* (the step-2 states; RUNON never entered without the through pass) */
enum { EV_PASS = 1, EV_TICK };
enum { PITCH_X0 = 81, PITCH_X1 = 590, PITCH_Y0 = 129, PITCH_Y1 = 769, V_SLOW = 512, N_MATES = 10, GAP = 12,
       LIVE = 100 };
#define IN(v, lo, hi) ((u32)((v) - (lo)) <= (u32)((hi) - (lo)))

#ifdef UL_HOST          /* host tests: the game's memory is a buffer, its pointers 32-bit offsets into it */
extern u8 *pa_base, *PA_A6, *PA_BALL, *PA_ADJ, *PA_GSPL, *PA_TOP, *PA_ON;
#define GP(v) (pa_base + (v))
#define UL_DATA
#else
extern u8 PA_A6[];      /* the A6 pseudo register (a dword: TeamGeneralInfo *) */
extern u8 PA_BALL[];    /* ballSprite */
extern u8 PA_ADJ[];     /* pitchBallSpeedReductionAdjustment (word) */
extern u8 PA_GSPL[];    /* gameStatePl (word; 100 = ST_GAME_IN_PROGRESS) */
extern u8 PA_TOP[];     /* topTeamData */
extern u8 PA_ON[];      /* setpieces' SP_OK (bit 0) */
#define GP(v) ((u8 *)(v))
#define UL_DATA __attribute__((section(".data")))
#endif

#define W16(b, o) (*(s16 *)((b) + (o)))
#define P32(b, o) (*(u32 *)((b) + (o)))
enum { T_PLNUM = 0x04, T_SPR = 0x14, T_PTR = 0x24, T_PBALL = 0x58, T_PTO = 0x5A, T_SPIN = 0x76, T_LSPIN = 0x78,
       T_RSPIN = 0x7A, T_LONG = 0x7C,
       S_X = 0x20, S_Y = 0x24, S_Z = 0x28, S_DIR = 0x2A, S_SPD = 0x2C, S_DX = 0x3A, S_DY = 0x3C, S_FDIR = 0x52 };

UL_DATA u8 pa_st[2][2] = { { 0 } };    /* per team (0 top, 1 bottom): state, receiver's mate index; match-time only */

static u32 pass_reach(u32 v, u32 a)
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

static int onpitch(const u8 *s) { return IN(W16(s, S_X), PITCH_X0, PITCH_X1) && IN(W16(s, S_Y), PITCH_Y0, PITCH_Y1); }

void pa_event(int ev)
{
    u8 *t = GP(P32(PA_A6, 0)), *b = PA_BALL, *tab = GP(P32(t, T_SPR)), *r = 0, *d = pa_st[t != PA_TOP];
    u32 rp = P32(t, T_PTR);
    int j, rec = -1, live = W16(PA_GSPL, 0) == LIVE;
    if (!(*PA_ON & 1)) return;
    for (j = 0; j < N_MATES; j++)                 /* the 10 outfielders (spritesTable: keeper first) */
        if (rp && P32(tab, 4 * (j + 1)) == rp) { rec = j; r = GP(rp); }
    if (ev == EV_PASS) {                          /* a new DoPass ends whatever was ours */
        d[0] = PS_FREE;
        if ((u32)rec >= N_MATES || !live) return;
        d[0] = PS_WAIT;
        d[1] = rec;
        return;
    }
    if (d[0] == PS_FREE) return;
    if (d[0] == PS_CHASE || !live || !W16(t, T_PTO) || rec != d[1]) { d[0] = PS_FREE; return; }
    if (!W16(t, T_PLNUM)) return;                 /* CPU receivers: never (the game always MEETs for them) */
    {
        s32 bx = W16(b, S_X), by = W16(b, S_Y), v = *(u16 *)(b + S_SPD);
        int held = P32(t, T_LONG) || W16(t, T_LSPIN) || W16(t, T_RSPIN);
        if (W16(b, S_DIR) < 0 || !W16(t, T_SPIN)) held = 0;   /* no direction: MEET; spinTimer 0: not latched yet */
        if (held && v) {
            s32 dd = (s8)(b[S_FDIR] - r[S_FDIR]);
            if (dd < 0) dd = -dd;
            held = dd <= (v >= V_SLOW ? 64 : 7);
        } else
            held = 0;
        if (held) {                               /* the ball stops short of him by more than GAP, along its line */
            s32 ux = W16(b, S_DX) - bx, uy = W16(b, S_DY) - by;
            s32 dot = ux * (W16(r, S_X) - bx) + uy * (W16(r, S_Y) - by);
            held = !W16(b, S_Z) && dot > 0 &&
                   (pass_reach(v, 13 + W16(PA_ADJ, 0)) + GAP + 1) * isqrt((u32)(ux * ux + uy * uy)) <= (u32)dot;
        }
        if (!held && (onpitch(r) || !onpitch(b))) return;     /* EDGE: he stands outside the lines, the ball inside */
    }
#ifndef UL_NOWRITE                                /* (test: UNLOCK_NOWRITE=1 - every read and decision, no game write) */
    W16(t, T_PTO) = 0;                            /* the game's own cancel: the nearest man chases */
    W16(t, T_PBALL) = 0;
#endif
    d[0] = PS_CHASE;
}
