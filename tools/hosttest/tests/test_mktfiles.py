"""swostest.mkt_files' data cache (MC 26/11): the market DATA files a career start reads (MARKET.BIN, SMW5.DAT,
PIDMAP.W5, NAMES.W5) were cached under the build's basename, and every release-style build is c/<X>/SWOS: one stale
format-4 SMW5 served to all of them (no transfer windows in mkt_win_closed). Now: a build that ships the four files
gets its own; otherwise the cache key (mkt_data_key) is the build's name + a hash of its path and team / pool files.
Host only, temp dirs."""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(os.path.join(HERE, '..', '..'))


def _build(root, x, team=b'T'):
    d = os.path.join(root, 'c', x, 'SWOS', 'DATA')
    os.makedirs(d)
    open(os.path.join(d, 'TMW5.001'), 'wb').write(team)
    return os.path.dirname(d)


def test_mktfiles_keys():
    """two builds named SWOS (c/A/SWOS, c/B/SWOS) with identical files: two keys (red twin: the old basename key, one);
    a rebuilt team file (size or mtime): a new key; the same build twice: the same key"""
    sys.path.insert(0, TOOLS)
    import swostest
    with tempfile.TemporaryDirectory() as t:
        a, b = _build(t, 'A'), _build(t, 'B')
        ka, kb = swostest.mkt_data_key(a), swostest.mkt_data_key(b)
        old = [os.path.basename(os.path.normpath(x)) for x in (a, b)]
        assert ka != kb and ka.startswith('A-SWOS-') and kb.startswith('B-SWOS-'), (ka, kb)
        assert old[0] == old[1], old                       # the red twin: the basename key shared them
        assert swostest.mkt_data_key(a) == ka
        f = os.path.join(a, 'DATA', 'TMW5.001')
        open(f, 'wb').write(b'TT')
        os.utime(f, (time.time() + 5, time.time() + 5))
        assert swostest.mkt_data_key(a) != ka


def test_mktfiles_own_data():
    """a build whose DATA has the four market files (buildrel.sh -> mktdata.py) is served those, not a cache"""
    sys.path.insert(0, TOOLS)
    import swostest
    with tempfile.TemporaryDirectory() as t:
        a = _build(t, 'A')
        for n in ('MARKET.BIN', 'SMW5.DAT', 'PIDMAP.W5', 'NAMES.W5'):
            open(os.path.join(a, 'DATA', n), 'wb').write(n.encode())
        env = os.environ.pop('MKT_DATA', None)
        try:
            got = swostest.mkt_files(a)
        finally:
            if env is not None:
                os.environ['MKT_DATA'] = env
        assert got == {os.path.join('DATA', n): os.path.join(a, 'DATA', n)
                       for n in ('MARKET.BIN', 'SMW5.DAT', 'PIDMAP.W5', 'NAMES.W5')}, got
