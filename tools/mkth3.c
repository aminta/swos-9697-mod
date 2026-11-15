/* mkth3.c - 4.3 h3, a CPU club's shown 16 (obj4 MKTAGE, after the NEW CAREER rows; MC 15/11). Linked with mkthook.c's
   symbols (mkt_ctx, mkt_records). Part 1: mkt_frame, the frame rule - tools/cpumarket/h3frame.py's frame16 move for
   move (host test: test_mktbin_h3_frame, the Python rule over the oracle's 20-season run). */
#include "mkthook.h"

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
