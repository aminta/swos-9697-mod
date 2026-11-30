"""4.3 fix9697 (packs/fixes-9697.tsv, the 1996-97 player corrections): every row found in the original files with its old
value and a source; applied to a copy of orig/DATA it changes exactly the listed bytes; every team file it touches is a
patcher entry (mkpatcher FILES), so the page ships the fixed file; an outfield player's value stays the sum of his skills."""
import os
import shutil
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
import fix9697 as F  # noqa: E402

ORIG = os.path.join(os.path.dirname(TOOLS), 'orig', 'DATA')


# the records whose line-up fix9697.relineup() re-picks (a corrected position moves a starter): their line-up bytes 60..75
# may change, a permutation of 0..15; any other changed byte outside the player bytes stays red
RELINEUP = {'LAVAL', 'ORGRYTE', 'LOS ANGELES'}


def _nib(p, j):
    b = p[28 + (j + 1) // 2]
    return ((b >> 4) if (j + 1) % 2 == 0 else b) & 7


def test_fix9697():
    rs, bad = F.check()
    if not rs:
        return True, 'SKIP: packs/fixes-9697.tsv has no rows yet'
    assert not bad, bad
    d = tempfile.mkdtemp()
    files = sorted({r['file'] for r in rs})
    for f in files:
        shutil.copy(os.path.join(ORIG, f), d)
    assert F.apply(d, skip=()) == (len(rs), len(rs), 0)
    changed, relined = 0, set()
    for f in files:
        a, b = open(os.path.join(ORIG, f), 'rb').read(), open(os.path.join(d, f), 'rb').read()
        assert len(a) == len(b)
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        relu = set()
        for i in diff:                                   # only bytes 0 / 26 / 28..32 of a player record, or the line-up
            off = (i - 2) % F.TEAM_SIZE                  # (60..75) of a record relineup() re-picks (RELINEUP)
            t = i - off
            club = b[t + 5:t + 22].split(b'\0')[0].decode('latin-1')
            if 60 <= off < 76 and club in RELINEUP:
                relu.add((t, club))
                continue
            assert off >= F.PL0 and (off - F.PL0) % F.PL_SIZE in (0, 26, 28, 29, 30, 31, 32), (f, hex(i), club)
        for t, club in relu:                             # a re-pick only reorders the same 16 players
            assert sorted(b[t + 60:t + 76]) == sorted(a[t + 60:t + 76]) == list(range(16)), (f, club)
        relined |= {c for _, c in relu}
        for t in F._records(b, True):                    # value == skill sum for every outfield player, keepers skills 0
            for j in range(16):
                p = b[t + F.PL0 + j * F.PL_SIZE:t + F.PL0 + (j + 1) * F.PL_SIZE]
                s = sum(_nib(p, k) for k in range(7))
                assert (s == 0) if p[26] >> 5 == 0 else (s == p[32]), (f, p[3:26])
        changed += bool(diff)
    assert relined == RELINEUP, ('relineup records', sorted(relined))
    import mkpatcher
    shipped = {x[0] for x in mkpatcher.FILES}
    miss = [f for f in files if f not in shipped]
    assert not miss, ('team files fixed but not in the patcher', miss)
    return True, f'{len(rs)} rows in {len(files)} files ({changed} changed), only player bytes + the line-ups of {sorted(RELINEUP)}, value = skill sum, all patcher entries'


def test_fix9697_builds():
    """the release / test-build rule (Regia 23/11: World test builds stopped on 'rows not found'): a row is required only
    for a 1996-97 file the build's DATA holds and no pack wrote.
    - release-like DATA (a copy of orig/DATA, as buildrel's): every row required and applied;
    - a harness build's DATA (only the files it writes; here TEAM.013 alone): the other files' rows skipped, TEAM.013's
      applied, no stop;
    - a file a pack wrote (skip): its rows skipped even when present with other clubs;
    - a re-run on the same DATA: already-new players are not 'found' (the old value is gone) -> stops only where required.
    Red twin: the 43-int b9ac1a7 rule (every row required) on the harness DATA stops with the ORGRYTE row."""
    rs, _ = F.check()
    if not rs:
        return True, 'SKIP: packs/fixes-9697.tsv has no rows yet'
    files = sorted({r['file'] for r in rs})
    rel = tempfile.mkdtemp()
    for f in files:
        shutil.copy(os.path.join(ORIG, f), rel)
    assert F.apply(rel, skip=()) == (len(rs), len(rs), 0)
    har = tempfile.mkdtemp()
    shutil.copy(os.path.join(ORIG, 'TEAM.013'), har)
    n13 = sum(r['file'] == 'TEAM.013' for r in rs)
    got = F.apply(har, skip=())
    assert got == (n13, n13, len(rs) - n13), got
    assert open(os.path.join(har, 'TEAM.013'), 'rb').read() == open(os.path.join(rel, 'TEAM.013'), 'rb').read()
    pk = tempfile.mkdtemp()
    shutil.copy(os.path.join(ORIG, 'TEAM.013'), pk)
    shutil.copy(os.path.join(ORIG, 'TEAM.020'), os.path.join(pk, 'TEAM.036'))     # a pack's TEAM.036: other clubs
    got = F.apply(pk, skip={36})
    assert got[0] == n13, got
    try:                                                  # red twin: every row required (the old rule)
        F.apply(har, skip=())                             # (re-run: TEAM.013 already fixed -> LAVAL not found -> stop)
        rerun = 'no stop'
    except AssertionError as e:
        rerun = 'stop' if 'LAVAL' in str(e) else str(e)[:60]
    old = [r for r in rs if not os.path.exists(os.path.join(har, r['file']))]
    twin = 'ORGRYTE' in {r['team'] for r in old}
    assert rerun == 'stop' and twin, (rerun, twin)
    return True, (f'release-like: {len(rs)}/{len(rs)} applied; harness DATA (TEAM.013 only): {n13} applied, '
                  f'{len(rs) - n13} skipped; pack-written TEAM.036 skipped; re-run stops on the required file; '
                  'red twin: the old rule would require ORGRYTE (absent file)')
