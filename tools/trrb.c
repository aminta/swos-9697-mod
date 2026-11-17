/* 4.2 position traits, piece (4) (MC 16/11 + review 17/11, 42-trrb; internal/handoff/traits-split.md,
   notes/4.2-trrb.md): a player out of position keeps only a SHARE of the game's out-of-position skill loss, by a
   table of rows

       file position  x  the family of the slot he plays  x  a skill mask  ->  the share of the loss he keeps (%)

   4.2 ships two rows: a right back (RB) in a right-wing slot and a left back (LB) in a left-wing slot keep 50 % of the
   loss, all skills. Any other case has no row = the game's own loss. A new trait = one more ROW_() line here + its
   line in trrb.APPROVED (the build refuses a table that is not the approved one); no new code.

   The game (obj1): GetPlayerPrice = the player's price in the slot he is given; AdjustPlayerSkills: D4 = slot price
   x 100 / file price (a computer team: 100), - 12 for the away side (not under 0), then
   GetPlayerPricePercentageChange adds its form terms and a random -12..+11; ScaleSkill multiplies each of the 7
   skills by E(D4) = D4 clamped to 75..125 (x the team's percentage). In position the same player would have D4_in =
   100 - the away 12 + the same added points: his out-of-position loss is E(D4_in) - E(D4), in ScaleSkill's points.

   EXACT share (MC 17/11): for a row's player the match gives ScaleSkill
       E(D4_in) - (kept % x (E(D4_in) - E(D4)) + 50) / 100          (integers; the kept part to the nearest, half up)
   for the row's skills, and the game's own D4 for the others. How: at AdjustPlayerSkills' `call GetPlayerPrice`
   (trrb_gpp_hook) a row's player gets his FILE price back, so the game itself computes D4_in with its own away
   points, form terms and random number (none of that is copied here); trrb_pct_hook (`call
   GetPlayerPricePercentageChange`) notes D4 before the added points (ST_BASE: 100, or 88 away); trrb_ss_hook (`call
   ScaleSkill`) rebuilds the game's D4 = max(ratio + ST_BASE - 100, 0) + D4_in - ST_BASE and sets the value above
   for that call (D4 itself is put back after it). A computer team is left alone (the game takes nothing from it),
   the keeper too (slot 0).
   The squad screen / the team's strength (cseg_8FA09's `call GetPlayerPrice`, trrb_sq_hook; full-mask rows only):
   the price whose ratio is that value with no added points, at home:
       E = 100 - ((100 - max(ratio, 75)) x kept % + 50) / 100,   price = (E x file price + 50) / 100.

   The slot's family FOR THE TRAIT is side-symmetric (MC 17/11), computed in the exe (trrb_tf) from the team's
   tactic as it is at that moment - the 12 built-in tactics and the edited ones (USER A..F) alike:
   fit(s) = the game's own fit table (skillsPerQuadrant) summed over slot s's 35 positions, for each of the 7
   positions; the slot's own family = the highest (a tie: the lower position); mirror(s) = the slot whose fit, with
   RB / LB and RW / LW swapped, is nearest (sum of absolute differences; a tie: the lower slot; it may be s itself).
   s keeps its family only if mirror(mirror(s)) = s and mirror(s)'s own family is the other side's; else none (no
   row applies). So an RB in s and an LB in mirror(s) are always treated alike; the game's tables are only read.
   LAZY, no cache: trrb_tf runs only when the hook has a player with a loss whose position has a row (a full back,
   at most a few times per kick-off / squad screen), so an edited tactic needs no hook on the tactics editor and
   nothing can go stale. trrb.py's families() is the same rule in Python: the host test's oracle (test_trrb).

   Off = the original calls and nothing else: GP_RUOLI 0 (RUOLI NO or GAMEPLAY ORIGINALE: gameplay.py), SWOS++
   running, a training game. No .bss, no save item, nothing kept between matches.

   All of it is the asm below (the C version did not fit the band with its 256 B floor); trrb.py links it. */

/* ---- THE TABLE: position, slot family, skill mask, share of the loss kept (%). trrb.APPROVED is its other key.
        Positions / families: RB LB D RW LW M A. Mask: SK_PASSING SK_SHOOTING SK_HEADING SK_TACKLING SK_CONTROL
        SK_SPEED SK_FINISHING, or SK_ALL (the bit = AdjustPlayerSkills' loop counter D3, 6 passing .. 0 finishing). ---- */
#define TRRB_ROWS \
    ROW_(RB, RW, SK_ALL, 50) \
    ROW_(LB, LW, SK_ALL, 50)

#ifndef TRRB_XROW
#define TRRB_XROW
#endif
#define STR_(x) #x
#define STR(x) STR_(x)
#define ROW_(pos, fam, mask, keep) "\t.byte " STR(pos) ", " STR(fam) ", " STR(mask) ", " STR(keep) "\n"

#if defined(__i386__)
__asm__(
    ".set RB, 1\n.set LB, 2\n.set D, 3\n.set RW, 4\n.set LW, 5\n.set M, 6\n.set A, 7\n"
    ".set SK_PASSING, 64\n.set SK_SHOOTING, 32\n.set SK_HEADING, 16\n.set SK_TACKLING, 8\n.set SK_CONTROL, 4\n"
    ".set SK_SPEED, 2\n.set SK_FINISHING, 1\n.set SK_ALL, 127\n"
    /* the band's state: the row pending for the player AdjustPlayerSkills is at */
    ".set ST_KEY, 0\n"                          /* his file record */
    ".set ST_MASK, 4\n.set ST_KEEP, 5\n"        /* the row's mask and share */
    ".set ST_RATIO, 6\n"                        /* his slot price x 100 / file price (< 100) */
    ".set ST_BASE, 7\n"                         /* D4 before the added points */
    ".set ROWS, 8\n"
    /* the game: D0..D7, A0..A6 from REGS; the player's record; the team's */
    ".set R_D2, 8\n.set R_D3, 12\n.set R_D4, 16\n.set R_D7, 28\n.set R_A0, 32\n.set R_A1, 36\n.set R_A5, 52\n"
    ".set PL_POS, 0x66\n.set PL_PRICE, 0x6C\n.set TM_CONTROL, 4\n.set TM_TACTICS, 0x18\n.set TEAM_COMPUTER, 1\n"
    ".text\n"
    ".globl trrb_band\n.globl TRRB_TAB\n.globl trrb_gpp_hook\n.globl trrb_sq_hook\n"
    ".globl trrb_pct_hook\n.globl trrb_ss_hook\n.globl trrb_tf\n"
    "trrb_band:\n"
    "\t.long 0\n\t.byte 0, 0, 0, 0\n"
    "TRRB_TAB:\n"
    TRRB_ROWS
    TRRB_XROW
    "\t.byte 0, 0, 0, 0\n"                      /* the end */

    /* `call GetPlayerPrice`: in D7 = the slot (1..10), A0 -> the team, A1 -> the player; out D7 = his price there.
       trrb_sq_hook = cseg_8FA09's (the squad screen), trrb_gpp_hook = AdjustPlayerSkills' (the match) */
    "trrb_sq_hook:\n"
    "\tpushl $0\n"
    "\tjmp .Lgo\n"
    "trrb_gpp_hook:\n"
    "\tpushl $1\n"
    ".Lgo:\n"
    "\tpushl REGS+R_D7\n"                       /* the slot, before the game overwrites D7 */
    "\tcall GPP\n"
    "\tpushal\n"                                /* (32(%esp) the slot, 36(%esp) 1 = the match) */
    "\tmovl $REGS, %ebp\n"
    "\tmovl $trrb_band, %ebx\n"
    "\tmovb $0, ST_MASK(%ebx)\n"                /* no row pending */
    "\tcmpb $0xFF, SWOSPP\n"                    /* SWOS++ running, a training game, RUOLI NO: the game's price */
    "\tjne .Lout\n"
    "\tcmpw $0, TRG\n"
    "\tjne .Lout\n"
    "\tcmpb $0, GP_RUOLI\n"
    "\tje .Lout\n"
    "\tmovl R_A1(%ebp), %esi\n"
    "\tmovl R_A0(%ebp), %edi\n"
    "\tmovsbl PL_PRICE(%esi), %ecx\n"
    "\tmovswl R_D7(%ebp), %eax\n"
    "\tcmpl %ecx, %eax\n"                       /* no loss here */
    "\tjge .Lout\n"
    "\timull $100, %eax, %eax\n"
    "\tcltd\n"
    "\tidivl %ecx\n"
    "\tpushl %eax\n"                            /* the game's ratio, 0..99 */
    "\tmovb PL_POS(%esi), %cl\n"
    "\tshrb $5, %cl\n"                          /* the player's position */
    "\tleal ROWS(%ebx), %edx\n"
    ".Lany:\n"                                  /* a row for his position at all? (else no family is computed) */
    "\tcmpb $0, (%edx)\n"
    "\tje .Lpop\n"
    "\tcmpb %cl, (%edx)\n"
    "\tje .Lfam1\n"
    "\taddl $4, %edx\n"
    "\tjmp .Lany\n"
    ".Lfam1:\n"
    "\tmovl 36(%esp), %eax\n"
    "\tcall trrb_tf\n"
    "\tmovb %al, %ah\n"                         /* ah = the slot's family, al = his position: a row's first two bytes */
    "\tmovb %cl, %al\n"
    ".Lrow:\n"
    "\tcmpb $0, (%edx)\n"
    "\tje .Lpop\n"
    "\tcmpw %ax, (%edx)\n"
    "\tje .Lhit\n"
    "\taddl $4, %edx\n"
    "\tjmp .Lrow\n"
    ".Lhit:\n"
    "\tpopl %eax\n"
    "\tcmpl $0, 36(%esp)\n"
    "\tje .Lscreen\n"
    "\tcmpb $TEAM_COMPUTER, TM_CONTROL(%edi)\n" /* the match: the game takes nothing from a computer team */
    "\tje .Lout\n"
    "\tmovl %esi, ST_KEY(%ebx)\n"
    "\tmovb %al, ST_RATIO(%ebx)\n"
    "\tmovw 2(%edx), %ax\n"
    "\tmovw %ax, ST_MASK(%ebx)\n"
    "\tmovsbl PL_PRICE(%esi), %eax\n"           /* his file price: the game computes D4_in itself */
    "\tjmp .Lset\n"
    ".Lscreen:\n"
    "\tcmpb $SK_ALL, 2(%edx)\n"                 /* (a partial row is not a price) */
    "\tjne .Lout\n"
    "\tcmpb $75, %al\n"
    "\tjae 1f\n"
    "\tmovb $75, %al\n"
    "1:\tnegb %al\n"
    "\taddb $100, %al\n"                        /* 100 - max(ratio, 75) */
    "\tmulb 3(%edx)\n"
    "\taddw $50, %ax\n"
    "\tmovb $100, %cl\n"
    "\tdivb %cl\n"                              /* the kept part */
    "\tnegb %al\n"
    "\taddb $100, %al\n"                        /* E */
    "\tmulb PL_PRICE(%esi)\n"
    "\taddw $50, %ax\n"
    "\tdivb %cl\n"
    "\tmovzbl %al, %eax\n"
    ".Lset:\n"
    "\tmovw %ax, R_D7(%ebp)\n"
    "\tjmp .Lout\n"
    ".Lpop:\n"
    "\tpopl %eax\n"
    ".Lout:\n"
    "\tpopal\n"
    "\tleal 8(%esp), %esp\n"
    "\tret\n"

    /* `call GetPlayerPricePercentageChange`: D4 before the form terms and the random number */
    "trrb_pct_hook:\n"
    "\tpushl %eax\n"
    "\tmovb REGS+R_D4, %al\n"
    "\tmovb %al, trrb_band+ST_BASE\n"
    "\tpopl %eax\n"
    "\tjmp PCT\n"

    /* `call ScaleSkill` in the skills loop: D0 = the skill, D2 = the slot (0 the keeper), D3 = 6..0 (passing first),
       D4 = the percentage, A5 -> the player */
    "trrb_ss_hook:\n"
    "\tpushl REGS+R_D4\n"                       /* D4 as the game has it: back after the call */
    "\tpushal\n"
    "\tmovl $REGS, %ebp\n"
    "\tmovl $trrb_band, %ebx\n"
    "\tmovzbl ST_MASK(%ebx), %esi\n"
    "\ttestl %esi, %esi\n"                      /* a row pending, */
    "\tje .Lcall\n"
    "\tcmpw $0, R_D2(%ebp)\n"                   /* not the keeper, */
    "\tje .Lcall\n"
    "\tmovl R_A5(%ebp), %eax\n"
    "\tcmpl ST_KEY(%ebx), %eax\n"               /* for this player */
    "\tjne .Lcall\n"
    "\tmovswl R_D4(%ebp), %ecx\n"               /* D4_in */
    "\tmovzbl ST_BASE(%ebx), %edx\n"
    "\tmovzbl ST_RATIO(%ebx), %eax\n"
    "\tleal -100(%eax,%edx), %eax\n"            /* the ratio less the away points, */
    "\ttestl %eax, %eax\n"
    "\tjns 1f\n"
    "\txorl %eax, %eax\n"                       /* not under 0, */
    "1:\taddl %ecx, %eax\n"
    "\tsubl %edx, %eax\n"                       /* + the added points: the game's own D4 */
    "\tmovzwl R_D3(%ebp), %edx\n"
    "\tbtl %edx, %esi\n"                        /* a skill of the row's mask: */
    "\tjnc .Lput\n"
    "\tcall .Lclamp\n"
    "\txchgl %eax, %ecx\n"                      /* ecx = E(D4) */
    "\tcall .Lclamp\n"
    "\tmovl %eax, %edi\n"                       /* edi = E(D4_in) */
    "\tsubl %ecx, %eax\n"                       /* the loss, 0..50 */
    "\tmulb ST_KEEP(%ebx)\n"
    "\taddw $50, %ax\n"
    "\tmovb $100, %cl\n"
    "\tdivb %cl\n"                              /* the kept part, to the nearest */
    "\tmovzbl %al, %eax\n"
    "\tsubl %eax, %edi\n"
    "\txchgl %eax, %edi\n"
    ".Lput:\n"
    "\tmovw %ax, R_D4(%ebp)\n"
    ".Lcall:\n"
    "\tpopal\n"
    "\tcall SS\n"
    "\tpopl REGS+R_D4\n"
    "\tret\n"
    ".Lclamp:\n"                                /* eax = E(eax): ScaleSkill's 75..125 */
    "\tcmpl $75, %eax\n"
    "\tjge 1f\n"
    "\tpushl $75\n"
    "\tpopl %eax\n"
    "1:\tcmpl $125, %eax\n"
    "\tjle 1f\n"
    "\tpushl $125\n"
    "\tpopl %eax\n"
    "1:\tret\n"

    /* the slot's family for the trait: eax = the slot (1..10), edi -> the team; out eax = 1..7, 0 = none. Every other
       register kept. v = fit[10][7] (words) on the stack */
    "trrb_tf:\n"
    "\tpushal\n"
    "\tsubl $140, %esp\n"
    "\tmovzbl TM_TACTICS(%edi), %eax\n"
    "\tmovl TACT(,%eax,4), %esi\n"
    "\taddl $9, %esi\n"                         /* the tactic's 10 x 35 positions */
    "\tmovl %esp, %edi\n"
    "\tcld\n"
    "\tpushl $70\n"
    "\tpopl %ebp\n"
    ".Lv:\n"
    "\tmovl $SPQ, %ebx\n"                       /* the fit table: 7 positions x 35 quadrants */
    ".Lp:\n"
    "\txorl %edx, %edx\n"
    "\tpushl $34\n"
    "\tpopl %ecx\n"
    ".Lq:\n"
    "\tmovzbl (%esi,%ecx), %eax\n"
    "\tmovzbl Q2Q(%eax), %eax\n"
    "\tmovsbl (%ebx,%eax), %eax\n"
    "\taddl %eax, %edx\n"
    "\tdecl %ecx\n"
    "\tjns .Lq\n"
    "\txchgl %eax, %edx\n"
    "\tstosw\n"
    "\taddl $35, %ebx\n"
    "\tdecl %ebp\n"
    "\tjz .Lfull\n"
    "\tcmpl $SPQ+245, %ebx\n"
    "\tjne .Lp\n"
    "\taddl $35, %esi\n"                        /* the next slot */
    "\tjmp .Lv\n"
    ".Lfull:\n"
    "\tmovl %esp, %ebp\n"                       /* ebp -> v */
    "\timull $14, 168(%esp), %eax\n"
    "\tleal -14(%ebp,%eax), %esi\n"             /* esi -> the slot's fit */
    "\tcall .Lown\n"
    "\tpushl %eax\n"                            /* its own family (0..6) */
    "\tcall .Lmir\n"
    "\tpushl %esi\n"
    "\tmovl %eax, %esi\n"                       /* esi -> the mirror's fit */
    "\tcall .Lmir\n"
    "\tpopl %edx\n"
    "\tcmpl %edx, %eax\n"                       /* the mirror's mirror is the slot, */
    "\tpopl %edx\n"
    "\tjne .Lnone\n"
    "\tcall .Lown\n"
    "\tcmpb .Lswap(%edx), %al\n"                /* the mirror's family is the other side's */
    "\tjne .Lnone\n"
    "\tleal 1(%edx), %eax\n"
    "\tjmp .Ltfret\n"
    ".Lnone:\n"
    "\txorl %eax, %eax\n"
    ".Ltfret:\n"
    "\taddl $140, %esp\n"
    "\tmovl %eax, 28(%esp)\n"
    "\tpopal\n"
    "\tret\n"
    ".Lown:\n"                                  /* eax = the position (0..6) with the highest fit at esi (the first) */
    "\txorl %eax, %eax\n"
    "\txorl %ecx, %ecx\n"
    "1:\tmovw (%esi,%ecx,2), %bx\n"
    "\tcmpw (%esi,%eax,2), %bx\n"
    "\tjle 2f\n"
    "\tmovl %ecx, %eax\n"
    "2:\tincl %ecx\n"
    "\tcmpb $7, %cl\n"
    "\tjb 1b\n"
    "\tret\n"
    ".Lmir:\n"                                  /* eax -> the fit nearest to esi's with the sides swapped (the first) */
    "\tmovl %ebp, %edi\n"
    "\tpushl %edi\n"
    "\torl $-1, %ebx\n"
    ".Lt:\n"
    "\txorl %edx, %edx\n"
    "\txorl %ecx, %ecx\n"
    ".Ld:\n"
    "\tmovzbl .Lswap(%ecx), %eax\n"
    "\tmovw (%esi,%eax,2), %ax\n"
    "\tsubw (%edi,%ecx,2), %ax\n"
    "\tjns 1f\n"
    "\tnegw %ax\n"
    "1:\tmovzwl %ax, %eax\n"
    "\taddl %eax, %edx\n"
    "\tincl %ecx\n"
    "\tcmpb $7, %cl\n"
    "\tjb .Ld\n"
    "\tcmpl %ebx, %edx\n"
    "\tjae 2f\n"
    "\tmovl %edx, %ebx\n"
    "\tmovl %edi, (%esp)\n"
    "2:\taddl $14, %edi\n"
    "\tleal 140(%ebp), %eax\n"
    "\tcmpl %eax, %edi\n"
    "\tjb .Lt\n"
    "\tpopl %eax\n"
    "\tret\n"
    ".Lswap:\n"                                 /* the other side's position: RB LB D RW LW M A (0-based) */
    "\t.byte 1, 0, 2, 4, 3, 5, 6\n"
);
#endif
