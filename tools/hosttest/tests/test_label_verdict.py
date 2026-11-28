"""Harness label rule (MC 28/11): a career scenario that sees career menus but reads no fixture-list row FAILs
(backlog-43: a check that read nothing), unless the scenario is flagged NO_FIXTURE_ROWS (between seasons only, as
conti_ocl122_oldsave). The flag is explicit, never inferred. Red twins: no flag + zero rows -> FAIL; flag + a fixture
screen read -> FAIL."""
import os
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)


def test_label_verdict():
    import swostest as T
    st = lambda rows, menus: {'rows': rows, 'keyed': 0, 'fallback': set(), 'menus': menus}
    flagged = sorted(T.NO_FIXTURE_ROWS)
    errs = []
    APPROVED = ['conti_ocl122_oldsave',          # (the row 122 old-save twin, MC 28/11)
                'mkt_h3_9697']                   # (MC ok 28/11: the h3 byte guard, .CAR compare, no fixture list)
    if flagged != APPROVED:
        errs.append(f'NO_FIXTURE_ROWS = {flagged} (approved: {APPROVED})')
    f = 'conti_ocl122_oldsave'
    green = [T.label_verdict(f, st(0, 2)), T.label_verdict('career_plain', st(5, 2)), T.label_verdict('career_plain', st(0, 0))]
    if any(e for e, _ in green) or 'n/a' not in green[0][1] or '5 rows' not in green[1][1]:
        errs.append(f'green: {green}')
    red1 = T.label_verdict('career_plain', st(0, 2))[0]               # no flag + zero rows
    red2 = T.label_verdict(f, st(3, 2))[0]                            # flag + a fixture screen seen
    if not (red1 and 'no fixture-list row read' in red1):
        errs.append(f'red twin (no flag, 0 rows) not refused: {red1}')
    if not (red2 and 'NO_FIXTURE_ROWS' in red2):
        errs.append(f'red twin (flag, rows read) not refused: {red2}')
    return not errs, '; '.join(errs) or (f'NO_FIXTURE_ROWS {flagged}: flagged + 0 rows -> n/a; unflagged rows -> counted; '
                                         f'red: no flag + 0 rows -> FAIL, flag + 3 rows -> FAIL')


if __name__ == '__main__':
    print(test_label_verdict())
