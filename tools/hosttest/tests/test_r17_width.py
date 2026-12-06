"""4.3 rc2 (MC 586 (2)): the largest "+N" the row-17 hint (r17.py) can ever draw. N = places - 16, and the places of the own team are structurally
capped: the managed club's careerTeam is `db 1292` = one TeamFile (684 B) + 16 more PlayerFile (16 x 38 B) = 32 places (notes/world-2025-26-squads.md;
the game record, not an editor limit), so N <= 16 on the pre-match screen, SQUADRA and the tactics editor. Every N from 1 to 16 is no wider than
"+14" in the small font ('1' is 2 px, the other digits 6): the pixel gaps measured by bench_world for "+14" hold for all of them. N >= 20 (36+ places)
cannot occur; the stub still clamps N at 99 (r17.py r17_hint), a safety net, not a case."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))


def test_r17_width():
    import complist
    team_bytes, teamfile, playerfile, extra = 1292, 684, 38, 16
    assert teamfile + extra * playerfile == team_bytes, 'careerTeam = one TeamFile + 16 PlayerFile'
    places = 16 + extra
    assert places == 32
    nmax = places - 16
    widths = {n: complist.px('+%d' % n) for n in range(1, nmax + 1)}
    ref = complist.px('+14')
    assert max(widths.values()) == ref == 14, widths
    wide = [n for n in range(1, 100) if complist.px('+%d' % n) > ref]
    assert wide and min(wide) == 20, wide
    src = open(os.path.join(HERE, '..', '..', 'r17.py')).read()
    assert 'cmp eax, 99' in src and 'mov eax, 99' in src
    return True, (f'own team = {places} places (careerTeam 684 + 16 x 38 = 1292) -> N <= {nmax}; the widest "+N" for N 1..{nmax} is {ref} px '
                  f'("+14"); the first wider N is {min(wide)} ({complist.px("+%d" % min(wide))} px), unreachable; the stub clamps at 99')
