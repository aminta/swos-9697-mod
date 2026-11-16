/* 4.2 position traits, piece (4) (MC 16/11, 42-trrb; internal/handoff/traits-split.md, notes/4.2-trrb.md): a player
   out of position keeps only a SHARE of the game's out-of-position loss, by a table of rows

       file position  x  the family of the slot he plays  x  a skill mask  ->  the share of the loss he keeps (%)

   4.2 ships two rows: a right back (RB) in a right-wing slot and a left back (LB) in a left-wing slot keep 50 % of the
   loss, all skills. Any other case has no row = the game's own loss. A new trait = one more ROW_() line here + its
   line in trrb.APPROVED (the build refuses a table that is not the approved one); no new code.

   The game's loss (GetPlayerPrice, obj1): a player's price in the slot he is given (the tactic's 35 positions of that
   slot x the fit of his file position + his skills) against his file price; AdjustPlayerSkills scales his 7 skills by
   slot price x 100 / file price (ScaleSkill, never under 75 %), and the squad screen / the team's strength
   (cseg_8FA09: CalculateViewResult's too) show the same slot price. Two hooks, both replacing a `call` (trrb.py):
   - trrb_gpp_hook = `call GetPlayerPrice` at its two sites (AdjustPlayerSkills, cseg_8FA09). The loss that counts is
     file price - max(slot price, 75 % of the file price) (what ScaleSkill can take away). A row with the full mask:
     the slot price becomes file price - the kept share of that loss (rounded down: prices are whole steps) - ONE
     number, so the squad screen shows what the match uses. A row with a partial mask cannot be a price (one price
     scales all 7 skills): the points of the ratio it gives back are kept for the player (ST_KEY / ST_MASK / ST_DELTA) and
   - trrb_ss_hook = `call ScaleSkill` in AdjustPlayerSkills' skills loop adds them to D4 for the masked skills only
     (human teams only: the game never scales a computer team's skills by the slot, D4 = 100; never the keeper's).
   The slot's family = the file position the game's own fit table (skillsPerQuadrant, GetPlayerPrice's) rates highest
   over the slot's 35 positions in the team's tactic (a tie: the lower position) - the game's own idea of what the slot
   is, in the 12 tactics and in the edited ones alike.

   Off = the original call and nothing else: GP_RUOLI 0 (RUOLI NO or GAMEPLAY ORIGINALE: gameplay.py), SWOS++ running,
   a training game. No .bss, no save item, nothing kept between matches. */
typedef unsigned char u8;
typedef signed char s8;
typedef unsigned short u16;
typedef unsigned int u32;

enum { G, RB, LB, D, RW, LW, M, A };            /* the file positions (positionAndFace >> 5) = the slot families */
enum { SK_PASSING = 64, SK_SHOOTING = 32, SK_HEADING = 16, SK_TACKLING = 8, SK_CONTROL = 4, SK_SPEED = 2,
       SK_FINISHING = 1, SK_ALL = 127 };        /* the mask: bit = AdjustPlayerSkills' loop counter (D3: 6 passing .. 0) */
enum { ROW = 4 };
enum { R_D0, R_D1, R_D2, R_D3, R_D4, R_D5, R_D6, R_D7, R_A0, R_A1, R_A2, R_A3, R_A4, R_A5, R_A6 };
enum { PL_POS = 0x66, PL_PRICE = 0x6C, TM_CONTROL = 4, TM_TACTICS = 0x18, TEAM_COMPUTER = 1 };

/* ---- THE TABLE: position, slot family, skill mask, share of the loss kept (%). trrb.APPROVED is its other key. ---- */
#define TRRB_ROWS \
    ROW_(RB, RW, SK_ALL, 50) \
    ROW_(LB, LW, SK_ALL, 50)

#ifndef TRRB_XROW
#define TRRB_XROW
#endif
#define STR_(x) #x
#define STR(x) STR_(x)
#define ROW_(pos, fam, mask, keep) "\t.byte " STR(pos) ", " STR(fam) ", " STR(mask) ", " STR(keep) "\n"

struct st { u32 key; u8 mask, delta, pad[2]; };  /* the pending partial share: the player (file record), skills, points */
extern struct st trrb_band;                     /* the band's start: the state, then the rows */
extern const u8 TRRB_TAB[];
extern u32 REGS[];                              /* the game's D0..D7, A0..A6 (obj2) */
extern const s8 SPQ[];                          /* skillsPerQuadrant: 7 positions x 35 quadrants */
extern const u8 Q2Q[];                          /* quadrantCoordinatesToBallQuadrant */
extern const u8 *const TACT[];                  /* g_tacticsTable */
extern const u8 GP_RUOLI, SWOSPP;
extern const u16 TRG;

#if defined(__i386__)
__asm__(
    ".set RB, 1\n.set LB, 2\n.set D, 3\n.set RW, 4\n.set LW, 5\n.set M, 6\n.set A, 7\n"
    ".set SK_PASSING, 64\n.set SK_SHOOTING, 32\n.set SK_HEADING, 16\n.set SK_TACKLING, 8\n.set SK_CONTROL, 4\n"
    ".set SK_SPEED, 2\n.set SK_FINISHING, 1\n.set SK_ALL, 127\n"
    ".text\n"
    ".globl trrb_band\n.globl TRRB_TAB\n.globl trrb_gpp_hook\n.globl trrb_ss_hook\n"
    "trrb_band:\n"                              /* struct st */
    "\t.long 0\n\t.byte 0, 0, 0, 0\n"
    "TRRB_TAB:\n"
    TRRB_ROWS
    TRRB_XROW
    "\t.byte 0, 0, 0, 0\n"                      /* the end */
    /* `call GetPlayerPrice`: in D7 = the slot (1..10), A0 -> the team, A1 -> the player; out D7 = his price there */
    "trrb_gpp_hook:\n"
    "\tpushl REGS+28\n"                         /* the slot, before the game overwrites D7 */
    "\tcall GPP\n"
    "\tpushal\n"
    "\tpushl 32(%esp)\n"
    "\tcall trrb_price\n"
    "\tpopl %eax\n"
    "\tpopal\n"
    "\tleal 4(%esp), %esp\n"
    "\tret\n"
    /* `call ScaleSkill` in the skills loop: D0 = the skill, D2 = the slot (0 the keeper), D3 = 6..0 (passing first),
       D4 = the percentage, A5 -> the player */
    "trrb_ss_hook:\n"
    "\tpushl REGS+16\n"                         /* D4 as the game has it: back after the call */
    "\tpushal\n"
    "\tmovl $REGS, %ebp\n"
    "\tmovl $trrb_band, %ebx\n"
    "\tcmpw $0, 8(%ebp)\n"
    "\tje 1f\n"
    "\tmovl 52(%ebp), %eax\n"
    "\tcmpl (%ebx), %eax\n"                     /* the player the share is pending for */
    "\tjne 1f\n"
    "\tmovzwl 12(%ebp), %ecx\n"
    "\tmovzbl 4(%ebx), %eax\n"
    "\tbtl %ecx, %eax\n"                        /* this skill in the row's mask */
    "\tjnc 1f\n"
    "\tmovzbl 5(%ebx), %eax\n"
    "\taddw %ax, 16(%ebp)\n"
    "1:\tpopal\n"
    "\tcall SS\n"
    "\tpopl REGS+16\n"
    "\tret\n"
);
#endif

/* the family of the slot (1..10) in the team's tactic: the position with the highest fit over its 35 positions */
static u32 family(u32 slot)
{
    const u8 *pp = TACT[((const u8 *)REGS[R_A0])[TM_TACTICS]] + 35 * slot - 26;
    const s8 *fit = SPQ;
    u32 p, q, best = 0;
    int top = -0x8000;
    for (p = RB; p <= A; p++, fit += 35) {
        int s = 0;
        for (q = 0; q < 35; q++)
            s += fit[Q2Q[pp[q]]];
        if (s > top)
            top = s, best = p;
    }
    return best;
}

void trrb_price(u32 slot)
{
    const u8 *pl = (const u8 *)REGS[R_A1], *row;
    int file = (s8)pl[PL_PRICE], here = (short)REGS[R_D7], low = file - (file >> 2), loss;     /* (low: 75 %, rounded up) */
    trrb_band.mask = 0;
    if (here < low)
        here = low;                             /* the loss that counts: ScaleSkill never goes under 75 % */
    loss = file - here;
    if (loss <= 0 || SWOSPP != 0xFF || TRG || !GP_RUOLI)
        return;                                 /* no loss here, or the traits off: the game's own price */
    for (row = TRRB_TAB; row[0]; row += ROW) {
        if (row[0] != pl[PL_POS] >> 5 || row[1] != family(slot))
            continue;
        if (row[2] == SK_ALL)
            *(u16 *)&REGS[R_D7] = (u16)(file - loss * row[3] / 100);  /* (the kept part rounded down: whole price steps) */
        else if (((const u8 *)REGS[R_A0])[TM_CONTROL] != TEAM_COMPUTER) {
            trrb_band.key = (u32)pl;            /* the ratio's points this row gives back, for the masked skills */
            trrb_band.mask = row[2];
            trrb_band.delta = (u8)(loss * (100 - row[3]) / file);
        }
        return;
    }
}
