/* 4.3 MKT_TEST builds only (MC 704 (A)): the CPU market's test probes, data only, linked at obj4+swreg.MKTT_AT
   (the test region's band after CDKN; mkthook.test_patch) - out of MKTLOAD, so an MKT_TEST build's MKTLOAD and
   MKTAGE keep the release's starts (no spill). mktload.c's MKT_H4 code reaches them as externs. Never in a release:
   no MKT_TEST, no link, no byte. */
#include <stdint.h>

#define MKT_STRIP (10 * 320)    /* (mktload.c's: the wait line's strip, rows 190-199) */

__attribute__((section(".data"))) uint8_t mkt_wsnap[MKT_STRIP / 8 + 4] = { 0 };    /* (+ the line's k + 1, 0 none) */
__attribute__((section(".data"))) uint32_t mkt_wvirt = 0;       /* (the virtual screen's address: the harness's compare) */
/* mkt_test_mv = { pid + 1, to club }: mktload.c's mkt_test_move (MC 16/11) */
__attribute__((section(".data"))) uint32_t mkt_test_mv[2] = { 0, 0 };
__attribute__((section(".data"))) int mkt_test_rc = 1;
