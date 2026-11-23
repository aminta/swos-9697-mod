# Extension global numbers: the ledger (4.3, 43-globals, MC 21/11 ruling 1b)

Club global numbers at or above EXT_BASE 2620 (bigtables, option C of internal/handoff/world5-globals-headroom-design-20261121.md) are PART OF THE SAVE
(engine items BX / UX). Rules:
- every extension pack has an EXPLICIT base in its pack.json and a row in tools/extledger.json, written here too;
- a base is NEVER changed and a number never reused: adding a pack takes the next free number after the last row's run; removing a pack leaves its run dead;
- each run = count + spare (3 numbers kept free inside the run, so a roster correction does not move the next pack);
- no new club ever takes a classic number (< 2409); EXT_N (the sum of the runs actually used, up to the highest) <= 256 for 4.3; ceiling 1476 (4096 - 2620);
- a pack grows only into its OWN gap (its run's spare numbers and the unassigned numbers up to the next row's base), never into the next base (MC 21/11): the gaps are deliberate per-pack headroom, e.g. reg's run ends 2713, nir2 starts 2714;
- the NT globals 2409..2619 are not part of the ledger (national pack, G1').
Host assert (to write, 43-globals): the build's assignment of every ext pack == this ledger (a missing row, a changed base, an overlap, a count over the run).

| pack | base | count | spare | run | since | what | status |
|---|---|---|---|---|---|---|---|
| reg  | 2620 | 91 | 3 | 2620..2713 | 4.3 | German Regionalliga, 5 groups (18+18+18+18+19); the 4 off-file stand-ins become real rows | reserved |
| nir2 | 2714 | 16 | 3 | 2714..2732 | 4.3 | NIFL Championship 2026-27 | reserved |
| irl2 | 2733 | 10 | 3 | 2733..2745 | 4.3 | League of Ireland First Division | reserved |
| (free) | 2746 | | | 2746..2769 | | rest of the 150 reserved for the three 4.3 leagues (margin / real replacement pools ~30 if MC rules so) | |

Next free number after the reservation: 2770. Pools of replacement clubs: stand-ins share the pool's global (0 numbers) unless MC rules otherwise.
