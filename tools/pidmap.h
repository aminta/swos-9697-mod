/* pidmap.h - PIDMAP.W<world> layout constants, ONE copy for every exe-side reader (MC 24/11: the DB editor's dbsc.c
   and the CPU market's mktload.c / mkth3.c). The writer and the format's definition: tools/cpumarket/pidmap.py
   (Mercato; design internal/handoff/mercato-pid.md). Little endian:
     header 32 B: 'PIDM', u8 fmt 1, u8 world, u16 0, u32 lineage, u16 ver, u16 0, u32 npid, u32 nret, u32 FNV-1a(body), u32 0
     loc[npid]:   u24 each, pid-indexed: file code << 16 | ordinal << 5 | slot (code = team file - 101, 0..117; 128 + code
                  = a pool), PIDM_LOC_NONE = no record in this data (retired); | PIDM_LOC_NOBORN = no birth year (taken
                  off at the read)
     retired:     nret x (u24 pid + its last 38-B record) */
#ifndef PIDMAP_H
#define PIDMAP_H

#define PIDM_MAGIC      0x4D444950u     /* 'PIDM' */
#define PIDM_FMT        1u
#define PIDM_HEADER     32u
#define PIDM_O_FMT      4u
#define PIDM_O_WORLD    5u
#define PIDM_O_LINEAGE  8u
#define PIDM_O_VER      12u
#define PIDM_O_NPID     16u
#define PIDM_O_NRET     20u
#define PIDM_O_FNV      24u
#define PIDM_LOC        3u              /* bytes a loc */
#define PIDM_RET        41u             /* bytes a retired row: u24 pid + 38-B record */
#define PIDM_LOC_NONE   0xFFFFFFu
#define PIDM_LOC_NOBORN 0x8000u
#define PIDM_FILE0      101u            /* loc file code 0 = team file 101 */
#define PIDM_NCODE      118u            /* team files 101..218 */
#define PIDM_LOC_FILE(l)    ((l) >> 16)
#define PIDM_LOC_ORD(l)     ((l) >> 5 & 0xFFu)
#define PIDM_LOC_SLOT(l)    ((l) & 31u)
#define PIDM_SIZE(npid, nret)   (PIDM_HEADER + PIDM_LOC * (npid) + PIDM_RET * (nret))

#endif
