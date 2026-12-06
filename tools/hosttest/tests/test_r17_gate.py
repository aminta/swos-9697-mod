"""4.3 rc2 (MC 607, Difficolta): r17_sq (SQUADRA's "+N") shows the hint when [SQT] == careerTeam. In the game FindTeamInCache hands out careerTeam for
selTeamNumber in EVERY mode (ref/swos.asm FindTeamInCache: `cmp D0, selTeamNumber / jnz search / @@career_team: mov A0, offset careerTeam`), and
careerNumPlayers is only maintained by a career, so a SEASON played after a career in the same session would show the old count on its own squad.
r17_sq therefore also tests g_gameType == GAME_TYPE_CAREER (4), the word the game's own InitInGameTeamStructure tests; the pre-match (pm) and tactics
(et) hooks are untouched (their counts come from the match / editor team, not from careerNumPlayers). This test pins the three hooks' shapes."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))


def test_r17_gate():
    import r17
    body = {m.group(1): m.group(2) for m in re.finditer(r'^(r17_(?:pm|sq|et)):.*?(?=^r17_(?:pm|sq|et|hint):)', r17.ASM, re.S | re.M)
            for m in [re.match(r'(r17_\w+):(.*)', m.group(0), re.S)]}
    assert set(body) == {'r17_pm', 'r17_sq', 'r17_et'}, sorted(body)
    gated = [k for k, v in body.items() if 'cmp word [GT], 4' in v]
    assert gated == ['r17_sq'], gated
    sq = body['r17_sq']
    assert sq.index('cmp dword [SQT], CT') < sq.index('cmp word [GT], 4') < sq.index('movzx eax, word [CNP]'), 'the gate sits between the club test and the count'
    src = open(os.path.join(HERE, '..', '..', 'r17.py')).read()
    assert "'GT': gt" in src and "benchx.INFO['S7']['gametype']" in src
    return True, 'r17_sq: the club test, then g_gameType == 4 (career), then the count; r17_pm / r17_et not gated; GT = benchx.INFO[S7].gametype (found on the original exe)'
