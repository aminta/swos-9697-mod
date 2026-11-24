/* dbsc.c - 4.3 DB editor SCREEN (band DBSC, dbedit-screen-43.md section 1 + 11; dbsc-screen-map.md step 1):
   the C half of EDIT CUSTOM TEAMS' choice menu (dbsc.py: the menu, the hooks). State is swe.c's (DBO_*); the file
   layer and the reader are dbovl.c's one copy (dbedx.ROOTS). */
#include <stdint.h>

extern uint8_t DBO_BUF[];
extern uint16_t DBO_N;
extern uint8_t DBO_SRC;
extern int32_t DBO_RC;
void dbo_load_main(void);               /* dbovl.c: DBEDIT.EDT -> DBO_BUF (DBO_SRC 1), refused / missing -> DBO_N 0 */
int swe_save_atomic(const char *name, const void *buf, unsigned int len);

/* the menu's onInit: the main file in DBO_BUF (the competition prompt ran first, so no career copy is lost);
   -> its entries (RESET DATABASE shown only when > 0) */
uint32_t dbs_load(void)
{
    dbo_load_main();
    return DBO_N;
}

/* RESET DATABASE, confirmed: DBEDIT.EDT = the empty overlay (16-B header, n 0, the FNV of nothing), written and read
   back through the reader (section 11 Q6). -> 0 OK, else the read-back's code (the overlay in memory is empty anyway). */
int32_t dbs_reset(void)
{
    static const uint8_t empty[16] = {'D', 'B', 'O', 'V', 1, 0, 0, 0, 16, 0, 0, 0, 0xC5, 0x9D, 0x1C, 0x81};
    uint32_t k;
    for (k = 0; k < 16; k++)
        DBO_BUF[k] = empty[k];
    DBO_N = 0;
    if (swe_save_atomic("DBEDIT.EDT", DBO_BUF, 16) < 0)
        return DBO_RC = 13;                 /* (dbovl.c DBO_E_RB) */
    dbo_load_main();
    if (!DBO_RC && DBO_N)
        DBO_RC = 13;
    return DBO_RC;
}
