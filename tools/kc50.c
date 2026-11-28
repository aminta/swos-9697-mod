/* kc50.c - KC50 K2, the exe hooks (Shaved; kitcolours50-k0.md §11.2 / §12.2, MC 23/11), linked by kc50.py into obj4's
   KC50 band (swreg.KC50_AT..KC50_END). The core (pack / unpack, neutral, restore steps, KCOL.DAT) is kc50g1.c,
   included here: one copy, C == kcg1.py (test_kc50g1).

   - KCOL.DAT (data/kcol.dat, at most 218 B) -> KC_FAM[64] / KC_NCAT, read once per run at the first save or load
     (KC_RC: 0xFF not read yet, else kcol_family's code or a file layer error < 0 - a refusal or no file leaves the
     identity families 0..10, so a save writes its bytes as they are).
   - kc_save (chained on swe_st_save's engine.before_save slot: kc_bsave; before the EN items are copied): 'KC' =
     careerTeam's 8 colour codes (KC_ITEM), copied into SWC1's section 'KC' (MC 28/11: no engine item, 0 B in obj1).
   - kc_write (w_save_tail's `jmp WRITEFILE`, careerworld w_write): the write buffer [A1R], [D1R] bytes.
     A big-cache career writes from careerworld's STAGE (a copy): every record's colour bytes -> their family there,
     live memory untouched. The plain path writes the live careerFileBuffer: neutral live -> WriteFile -> restore
     (step 2 from 'KC'). A plain career holds no data code > 10, so only the career club can carry a new code there;
     KC_LOST counts any byte neutralised outside its records (the harness asserts 0; they would stay family codes
     until step 1, §12.5).
   - kc_load (kc_ltail: trailer's LOAD_TAIL pointer -> here, careerworld w_load_tail first - ProcessCareerFile at its
     end -, then kc_load, before the engine's after_process callbacks; the cache count bounded by its memory as
     tc_clamp's): step 2 - SWC1's section 'KC' (in the save) -> careerTeam and
     its cached copies; a corrupt 'KC' (a code past the catalogue) skips step 2 only, KC_EV = 1 (the harness reads
     it). Step 1 first, on every load (kc_step1: the data colours of the other clubs, LoadTeamFile per distinct file,
     §12.5 - MC 28/11 GO). */
#include <stdint.h>
#include "kc50g1.c"

#define TEAM 684u
#define FIXED 95153u
#define CT_AT 0xDB80u
#define NUMSEL_AT 0x173AFu
#define TMD_AT 2u
#define TMD_N 80u
#define WMARK 0x3157u
#define KC_PINKFAM 6u               /* pink 11's family = maroon (kit colour 6), §11.1 */

extern uint8_t KC_CAREER[];         /* careerFileBuffer (the .CAR image's start) */
extern uint8_t KC_STAGE[];          /* careerworld STAGE (a big-cache career's write buffer) */
extern uint8_t *KC_A1R;             /* pseudo register A1: the write buffer */
extern uint32_t KC_D1R;             /* pseudo register D1: its length */
extern uint8_t *KC_SELBASE;         /* trailer SELBASEV: the cache in memory (NEWSEL / the game's) */
uint8_t *swc1_find(uint32_t id, uint32_t *len);   /* swe.c: SWC1's sections (the engine's 'EN' item) */
uint8_t *swc1_add(uint32_t id, uint32_t len);
extern void KC_SWSAVE(void);        /* swe_st_save (engine.before_save): kc_bsave chains it */
extern void KC_LTAIL(void);         /* careerworld w_load_tail (trailer LOAD_TAIL): kc_ltail chains it */
extern uint8_t KC_NEWSEL[];         /* careerworld NEWSEL: the big cache (SEL_CAP records), else the game's (100) */
int swe_fopen_r(const char *name);
int swe_fread(int h, void *buf, unsigned int n);
int swe_fclose(int h);
extern void KC_WRITEFILE(void);
extern uint32_t KC_D0R;             /* pseudo register D0: LoadTeamFile's file number */
extern void KC_LOADTEAM(void);      /* the game's LoadTeamFile (keeps D0..A6 itself) */
extern uint8_t KC_TFB[];            /* teamFileBuffer: count word, then the file's 684-B records */
extern uint16_t KC_TLOADED;         /* teamsLoaded */
extern uint8_t KC_LASTEXT;          /* lastLoadedExtNumber */
extern uint8_t DBO_KCPROBE;         /* swe.c kc_probe (CONVENTIONS 24): != 0 while step 1 reads team files */
void kc_ltf(void);                  /* LoadTeamFile with the C registers kept (asm below) */

#define SEC_KC 0x434Bu              /* SWC1 section 'KC' (MC 28/11: 0 B in obj1's world cave, inside SWC1's room) */
uint8_t KC_ITEM[KC_SIZE];           /* the last 'KC' packed (kc_wpost's source; the section holds a copy) */
uint8_t KC_FAM[64] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, KC_PINKFAM };    /* identity (.data: no .bss in the band) */
uint32_t KC_NCAT = KCOL_FIRST;
uint8_t KC_RC = 0xFF;
uint8_t KC_EV;                      /* last load: 0 ok / no 'KC', 1 corrupt 'KC' (step 2 skipped) */
uint8_t KC_PLAIN = 1;               /* last save: 1 plain path (live), 0 copy (STAGE) */
uint16_t KC_NCH = 1;                /* last save: colour bytes neutralised */
uint16_t KC_LOST = 1;               /* last save: of those, bytes outside the career club's records */
uint16_t KC_NFILE;                  /* last step 1: team files read (0xFFFF: skipped, no catalogue) */
#ifndef KC_RESTORE_MIN
#error "KC_RESTORE_MIN: kcg1.RESTORE_MIN, passed by kc50.py"
#endif
uint8_t KC_FILES[32] = { 1 };       /* (MC 28/11) team file numbers holding a code >= KC_RESTORE_MIN: kc50.py writes
                                       it from the DATA the build packs; step 1 loads only these ({ 1 }: .data) */

static const char kc_name[] = "data/kcol.dat";

static void kc_fam(void)
{
    uint8_t d[KCOL_HDR + 5 * (KCOL_CAP - KCOL_FIRST) + KCOL_FIRST + 1];
    int h, n;
    if (KC_RC != 0xFF)
        return;
    h = swe_fopen_r(kc_name);
    n = h < 0 ? h : swe_fread(h, d, sizeof d);
    if (h >= 0)
        swe_fclose(h);
    KC_RC = (uint8_t)(n < 0 ? n : kcol_family(d, (uint32_t)n, KC_FAM, &KC_NCAT));
}

static uint8_t kc_codes[8];
static uint8_t *kc_base, *kc_cache;
static uint32_t kc_t, kc_n;

/* the records holding kit bytes, as kcg1.records: careerTeam, the 80-record area (no W1 block), the cache (room: its
   bytes); kc_rec(i) = record i, 0 = careerTeam */
static void kc_set(uint8_t *base, uint8_t *cache, uint32_t room)
{
    uint32_t n = *(uint16_t *)(base + NUMSEL_AT);
    kc_base = base;
    kc_cache = cache;
    kc_t = *(uint16_t *)(base + TMD_AT) != WMARK ? TMD_N : 0;
    kc_n = n > room / TEAM ? room / TEAM : n;
}

static uint8_t *kc_rec(uint32_t i)
{
    return !i ? kc_base + CT_AT : i <= kc_t ? kc_base + TMD_AT + (i - 1) * TEAM : kc_cache + (i - 1 - kc_t) * TEAM;
}

/* one walk over every record. mode 0: each colour byte -> its family (KC_LOST: outside the career club); 1: the career
   club's records take kc_codes (step 2); 2: step 1 for the records of file f (all, as kcg1.restore) - a byte ==
   fam[data byte] and != it -> the data byte (a hand-set colour stays), the data = the record's ordinal in
   teamFileBuffer (kcg1.restore, kc_restore_data_rec). -> bytes changed */
static uint32_t kc_walk(uint32_t mode, uint32_t f)
{
    uint8_t *ct = kc_rec(0);
    uint32_t i, k, ch = 0, nr = 1 + kc_t + kc_n;
    KC_LOST = 0;
    for (i = 0; i < nr; i++) {
        uint8_t *r = kc_rec(i), *src = 0;
        uint32_t club = r[0] == ct[0] && r[1] == ct[1];
        if (mode == 2) {
            if (r[0] != f || r[1] >= *(uint16_t *)KC_TFB)
                continue;
            src = KC_TFB + 2 + r[1] * TEAM;
        }
        for (k = 0; k < 8; k++) {
            uint8_t *p = r + kc_col[k], c = *p, d = src ? src[kc_col[k]] : 0;
            uint8_t v = mode == 2 ? (d >= KC_RESTORE_MIN && c == KC_FAM[d & 63] ? d : c) : mode ? (club ? kc_codes[k] : c) : KC_FAM[c & 63];
            if (v != c) {
                *p = v;
                ch++;
                KC_LOST += !club;
            }
        }
    }
    return ch;
}

/* step 1 (§12.3 / §12.5): LoadTeamFile once per distinct team file of the records (careerTeam's too) that KC_FILES
   lists (MC 28/11: only files with a code to restore - the disk cost), then
   mode 2; DBO_KCPROBE set around it (hooks on the chain that write outside teamFileBuffer skip); at the end the
   game's file cache is invalidated (teamsLoaded 0, lastLoadedExtNumber 0FFh: ri_after's way) and D0 put back.
   No catalogue (KC_NCAT 12): no data code > 10 exists, nothing to restore - skipped. */
static void kc_step1(void)
{
    uint32_t i, j, nr = 1 + kc_t + kc_n, d0 = KC_D0R;
    KC_NFILE = 0xFFFF;
    if (KC_NCAT <= KCOL_FIRST)
        return;
    KC_NFILE = 0;
    DBO_KCPROBE = 1;
    for (i = 0; i < nr; i++) {
        uint8_t f = kc_rec(i)[0];
        for (j = 0; j < i && kc_rec(j)[0] != f; j++)
            ;
        if (j < i || !(KC_FILES[f >> 3] >> (f & 7) & 1))
            continue;
        KC_D0R = f;
        kc_ltf();
        KC_NFILE++;
        kc_walk(2, f);
    }
    KC_D0R = d0;
    KC_TLOADED = 0;
    KC_LASTEXT = 0xFF;
    DBO_KCPROBE = 0;
}

static uint8_t *kc_sec(void)        /* SWC1's 'KC' section, or 0 (none / another length) */
{
    uint32_t n = 0;
    uint8_t *s = swc1_find(SEC_KC, &n);
    return n == KC_SIZE ? s : 0;
}

void kc_save(void)
{
    uint8_t *s;
    uint32_t k;
    kc_fam();
    kc_pack(KC_CAREER + CT_AT, KC_ITEM);
    if ((s = kc_sec()) || (s = swc1_add(SEC_KC, KC_SIZE)))
        for (k = 0; k < KC_SIZE; k++)
            s[k] = KC_ITEM[k];
}

void kc_bsave(void)                 /* engine.before_save's swe_st_save slot: the header, then 'KC' */
{
    KC_SWSAVE();
    kc_save();
}

/* -> 1: the plain path neutralised live bytes (kc_wpost after WriteFile) */
uint32_t kc_wpre(void)
{
    uint8_t *b = KC_A1R;
    kc_fam();
    KC_PLAIN = b != KC_STAGE;
    KC_NCH = KC_D1R < FIXED ? 0 : (kc_set(b, b + FIXED, KC_D1R - FIXED), kc_walk(0, 0));
    return KC_PLAIN && KC_NCH;
}

void kc_wpost(void)
{
    uint16_t lost = KC_LOST;
    kc_set(KC_CAREER, KC_CAREER + FIXED, KC_D1R - FIXED);
    kc_unpack(KC_ITEM, kc_codes);
    kc_walk(1, 0);
    if (lost)                       /* (§12.2: step 1 only when bytes outside the career club were neutralised) */
        kc_step1();
    KC_LOST = lost;
}

#ifdef KC50_TIME                    /* (test builds only, KC50_TIME=1: the BIOS tick count 0x46C before / after) */
uint32_t KC_TICKS[2] = { 1, 1 };
#define KC_TICK(i) (KC_TICKS[i] = *(volatile uint32_t *)0x46Cu)
#else
#define KC_TICK(i) ((void)0)
#endif
static void kc_load_(void);
void kc_load(void)
{
    KC_TICK(0);
    kc_load_();
    KC_TICK(1);
}

static void kc_load_(void)
{
    uint8_t *s = kc_sec();
    kc_fam();
    KC_EV = 0;
    kc_set(KC_CAREER, KC_SELBASE, (KC_SELBASE == KC_NEWSEL ? KC_SELCAP : 100u) * TEAM);   /* (before tc_clamp) */
    kc_step1();                     /* (every load: a 4.2 save's cached clubs take the data colours too, §11.3.3) */
    if (!s)
        return;
    if (kc_unpack(s, kc_codes) >= KC_NCAT) {
        KC_EV = 1;
        return;
    }
    kc_walk(1, 0);
}

/* w_save_tail's `jmp WRITEFILE` -> here (WriteFile answers in ZF, kept for SaveCareerFile) */
__asm__(".globl kc_write\nkc_write:\n\tpushal\n\tcall kc_wpre\n\ttestl %eax, %eax\n\tpopal\n\tjz 1f\n"
        "\tcall KC_WRITEFILE\n\tpushfl\n\tpushal\n\tcall kc_wpost\n\tpopal\n\tpopfl\n\tret\n"
        "1:\tjmp KC_WRITEFILE\n"
        ".globl kc_ltf\nkc_ltf:\n\tpushal\n\tcall KC_LOADTEAM\n\tpopal\n\tret\n"
        ".globl kc_ltail\nkc_ltail:\n\tcall KC_LTAIL\n\tpushfl\n\tpushal\n\tcall kc_load\n\tpopal\n\tpopfl\n\tret\n");
