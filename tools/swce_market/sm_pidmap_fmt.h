/* PIDMAP.W<world>'s format constants - the ONE home of them (loans 2b / PIDMAP v1 cut, MC 24/11: every reader takes
   them from here - the engine's sm_pidmap.c, the Mod's exe readers (mkth3.c, the DB editor's) through its vendored
   copy, and tools/cpumarket/pidmap.py, which parses this file). Macros only: no types, no code, no ABI.
   The layout (little endian; the writer: the Mod's tools/cpumarket/pidmap.py):
     header SM_PIDMAP_HEADER B: 'PIDM', u8 fmt, u8 world, u16 0, u32 lineage, u16 ver, u16 0, u32 npid (max pid + 1),
                                u32 nret, u32 FNV-1a of the body, u32 0
     loc[npid]: SM_PIDMAP_LOC B each, pid-indexed; SM_PIDMAP_LOC_NONE = no record in this data (retired);
                | SM_PIDMAP_LOC_NOBORN (43-age, MC 23/11) = the player has no birth year (readers take it off)
     retired:   nret x SM_PIDMAP_RET B: u24 pid + his last SM_PIDMAP_REC-B record, pid order */
#ifndef SM_PIDMAP_FMT_H
#define SM_PIDMAP_FMT_H
#define SM_PIDMAP_MAGIC      0x4D444950u   /* 'PIDM' as a little-endian u32 at +0 */
#define SM_PIDMAP_FMT        1u            /* +4 */
#define SM_PIDMAP_O_WORLD    5u
#define SM_PIDMAP_O_LINEAGE  8u
#define SM_PIDMAP_O_VER      12u
#define SM_PIDMAP_O_NPID     16u
#define SM_PIDMAP_O_NRET     20u
#define SM_PIDMAP_O_FNV      24u
#define SM_PIDMAP_HEADER     32u
#define SM_PIDMAP_LOC        3u            /* bytes a loc */
#define SM_PIDMAP_LOC_NONE   0xFFFFFFu
#define SM_PIDMAP_LOC_NOBORN 0x8000u       /* (ordinal <= 255 leaves loc bits 13-15 0: pidmap.pack_loc asserts) */
#define SM_PIDMAP_REC        38u           /* a player's record (the game's 38 B) */
#define SM_PIDMAP_RET        41u           /* a retired entry: SM_PIDMAP_LOC (the pid) + SM_PIDMAP_REC */
#endif
