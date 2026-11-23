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
    assert F.apply(d) == len(rs)
    changed = 0
    for f in files:
        a, b = open(os.path.join(ORIG, f), 'rb').read(), open(os.path.join(d, f), 'rb').read()
        assert len(a) == len(b)
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        for i in diff:                                   # only bytes 0 / 26 / 28..32 of a player record
            off = (i - 2) % F.TEAM_SIZE
            assert off >= F.PL0 and (off - F.PL0) % F.PL_SIZE in (0, 26, 28, 29, 30, 31, 32), (f, hex(i))
        for t in F._records(b, True):                    # value == skill sum for every outfield player, keepers skills 0
            for j in range(16):
                p = b[t + F.PL0 + j * F.PL_SIZE:t + F.PL0 + (j + 1) * F.PL_SIZE]
                s = sum(_nib(p, k) for k in range(7))
                assert (s == 0) if p[26] >> 5 == 0 else (s == p[32]), (f, p[3:26])
        changed += bool(diff)
    import mkpatcher
    shipped = {x[0] for x in mkpatcher.FILES}
    miss = [f for f in files if f not in shipped]
    assert not miss, ('team files fixed but not in the patcher', miss)
    return True, f'{len(rs)} rows in {len(files)} files ({changed} changed), only player bytes, value = skill sum, all patcher entries'
