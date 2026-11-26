/* sm_run (the engine's tests/market/sm_run.c, unchanged) built for the i486 against MARKET.BIN: every market call goes
   through the entry table the exe's loader returned (sm_abi_p, set by the host before main), never a direct call.
   tools/cpumarket/sm_run_blob.py runs it in Unicorn. */
#include "swosmarket.h"

const SmAbi *sm_abi_p;

#define sm_init             (sm_abi_p->init)
#define sm_room             (sm_abi_p->room)
#define sm_window           (sm_abi_p->window)
#define sm_window_begin     (sm_abi_p->window_begin)
#define sm_window_step      (sm_abi_p->window_step)
#define sm_note_move        (sm_abi_p->note_move)
#define sm_note_new         (sm_abi_p->note_new)
#define sm_season_end       (sm_abi_p->season_end)
#define sm_season_end_begin (sm_abi_p->season_end_begin)
#define sm_season_end_step  (sm_abi_p->season_end_step)
#define sm_league_begin     (sm_abi_p->league_begin)
#define sm_league_step      (sm_abi_p->league_step)
#define sm_league_tables    (sm_abi_p->league_tables)
#define sm_compact          (sm_abi_p->compact)
#define sm_hash             (sm_abi_p->hash)
#define sm_pidmap_open      (sm_abi_p->pidmap_open)
#define sm_pidmap_loc       (sm_abi_p->pidmap_loc)
#define sm_pidmap_retired   (sm_abi_p->pidmap_retired)
#define swc_init            (sm_abi_p->arena_init)
#define swc_fnv1a           (sm_abi_p->fnv1a)
#define swc_fnv1a_more      (sm_abi_p->fnv1a_more)
#define sm_kind_names       (sm_abi_p->kind_names)
#define sm_reason_names     (sm_abi_p->reason_names)
#define sm_q_skills         (sm_abi_p->q_skills)
#define sm_gen_pos          (sm_abi_p->gen_pos)
#define sm_smw_begin        (sm_abi_p->smw_begin)
#define sm_smw_feed         (sm_abi_p->smw_feed)
#define sm_smw_end          (sm_abi_p->smw_end)
#define sm_mkt_save         (sm_abi_p->mkt_save)
#define sm_mkt_begin        (sm_abi_p->mkt_begin)
#define sm_mkt_feed         (sm_abi_p->mkt_feed)
#define sm_mkt_end          (sm_abi_p->mkt_end)
#define sm_note_game        (sm_abi_p->note_game)
#define sm_note_gone        (sm_abi_p->note_gone)
#define sm_game_rec         (sm_abi_p->game_rec)

/* (ABI 11, loans 2b: sm_run's loanrec_test - SM_RUN_LOANREC_TEST=1 only - asks the engine's host-test-only
   sm_loan_lend_open, SM_CHECKS, which is not in MARKET.BIN's table: here it refuses, so the twin can never pass on the
   blob; the blob runs never set that variable) */
int sm_loan_lend_open(const SmWorld *w, const SmWin *s, uint32_t club, SwcArena *a);
int sm_loan_lend_open(const SmWorld *w, const SmWin *s, uint32_t club, SwcArena *a)
{
    (void)w, (void)s, (void)club, (void)a;
    return -100;
}

/* (swc_reset: loanrec_test's arena marks - not in the table either; the format library's one line, on the driver's
   own SwcArena) */
void swc_reset(SwcArena *a, uint32_t mark)
{
    if (mark <= a->used)
        a->used = mark;
}

#include "sm_run.c"
