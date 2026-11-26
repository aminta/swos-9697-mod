"""4.3 the CPU market's DATA files in a release build (tools/cpumarket/mktdata.py; backlog-43 rc blocker "patcher entries
for every new market DATA file"): written deterministically into a release DATA (the same bytes twice), SMW5.DAT's file
table records the PIDMAP.W5 / NAMES.W5 it was built with (size + FNV, the exe's half-applied-update check), and
mkpatcher.world_entries ships all four or refuses a DATA with only some of them (red twin).
Needs a release DATA (HT_MKTDATA_DATA, default the tip's fixture HTW/SWOS/DATA - fixroot, mkfixtures.sh: the release
recipe, the market linked since 26/11), its world (HT_MKTDATA_WORLD, default the world that fixture was built from - its
build-it.log 'data <world>' line) and the engine checkout (MARKET.BIN): SKIP without them."""
import os
import shutil
import struct
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))
import fixroot  # noqa: E402
import mktdata  # noqa: E402
import mksmw5  # noqa: E402

def _fixture_world():
    """the world the HTW fixture was built from (mkfixtures.sh's build-it.log: '<sha>, data <world>, ...')"""
    import re
    try:
        m = re.search(r', data (world[\w.-]+)', open(fixroot.fx('HTW', 'build-it.log'), errors='replace').read())
    except (OSError, RuntimeError):
        m = None
    return os.path.expanduser('~/swos-mod/internal/world2526/' + (m.group(1) if m else 'world5tm-s1rank-int3'))


DATA = os.environ.get('HT_MKTDATA_DATA') or fixroot.fx('HTW', 'SWOS', 'DATA')
WORLD = os.environ.get('HT_MKTDATA_WORLD') or _fixture_world()


def _have():
    import sm_run_blob
    return os.path.isdir(DATA) and os.path.isdir(WORLD) and os.path.isfile(os.path.join(sm_run_blob.SCE, 'market/sm_abi.c'))


def _copy(t, name):
    d = os.path.join(t, name)
    os.makedirs(d)
    for f in os.listdir(DATA):
        if f not in mktdata.MARKET_FILES:
            shutil.copy(os.path.join(DATA, f), os.path.join(d, f))
    return d


def _fnv(b):
    h = 0x811C9DC5
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
    return h


def test_mktdata_deterministic():
    """mktdata twice over copies of one release DATA: the four files byte-identical; SMW5's slots of PIDMAP.W5 and
    NAMES.W5 = the files written next to it (size + FNV)"""
    if not _have():
        return None, f'SKIP: no {DATA} / {WORLD} / engine checkout'
    with tempfile.TemporaryDirectory() as t:
        a, b = _copy(t, 'a'), _copy(t, 'b')
        ra, rb = mktdata.write(a, WORLD), mktdata.write(b, WORLD)
        assert [n for n, _, _ in ra] == list(mktdata.MARKET_FILES), ra
        for n in mktdata.MARKET_FILES:
            x, y = (open(os.path.join(d, n), 'rb').read() for d in (a, b))
            assert x == y, f'{n} differs between two runs'
        s = open(os.path.join(a, 'SMW5.DAT'), 'rb').read()
        for n, slot in (('PIDMAP.W5', 0), ('NAMES.W5', mksmw5.NAMES_SLOT)):
            e = s[mksmw5.HEADER + mksmw5.FILE_ENTRY * slot:][:mksmw5.FILE_ENTRY]
            f = open(os.path.join(a, n), 'rb').read()
            assert e[:12].rstrip(b'\0').decode() == n and struct.unpack_from('<II', e, 12) == (len(f), _fnv(f)), (n, e)
    return True, ', '.join(f'{n} {sz} B' for n, sz, _ in ra) + '; identical twice; SMW5 slots = PIDMAP.W5 / NAMES.W5'


def test_mktdata_patcher_entries():
    """mkpatcher.world_entries over a DATA with the four files lists them all (DATA/<name>); with three of them it
    refuses (red twin: a half-shipped market is no patch)"""
    if not _have():
        return None, f'SKIP: no {DATA} / {WORLD} / engine checkout'
    import mkpatcher
    with tempfile.TemporaryDirectory() as t:
        d = _copy(t, 'a')
        mktdata.write(d, WORLD)
        got = {r[3] for r in mkpatcher.world_entries(d)}
        miss = [n for n in mktdata.MARKET_FILES if 'DATA/' + n not in got]
        assert not miss, miss
        os.remove(os.path.join(d, 'NAMES.W5'))
        try:
            mkpatcher.world_entries(d)
        except AssertionError as e:
            assert 'all four or none' in str(e), e
        else:
            raise AssertionError('world_entries accepted 3 of the 4 market files')
    return True, 'all four listed; 3 of 4 refused'


def test_mktdata_lineage():
    """MC 20/11: once data/pidreg/W5.tsv exists a release refuses the interim PIDMAP (lineage 0043c0de) and any PIDMAP of
    another lineage; the registry's own passes; no registry: the interim passes (pre-freeze). mkpatcher.world_entries
    runs the check (red twin through it)"""
    if not _have():
        return None, f'SKIP: no {DATA} / {WORLD} / engine checkout'
    import mkpatcher
    import pidmap
    with tempfile.TemporaryDirectory() as t:
        d = _copy(t, 'a')
        reg = os.path.join(t, 'W5.tsv')
        mktdata.write(d, WORLD, registry=reg)                    # (no registry: the interim)
        assert mktdata.check_lineage(d, registry=reg) == mktdata.INTERIM_LINEAGE
        r, _ = pidmap.update(None, pidmap.world_rows(WORLD), mktdata.WORLD, 0x12345678)
        pidmap.write_registry(reg, r)
        try:
            mktdata.check_lineage(d, registry=reg)
        except AssertionError as e:
            assert 'never ships' in str(e), e
        else:
            raise AssertionError('the interim PIDMAP accepted with a registry present')
        old = mktdata.REGISTRY
        mktdata.check_lineage.__defaults__ = (reg,)
        try:
            try:
                mkpatcher.world_entries(d)
            except AssertionError as e:
                assert 'never ships' in str(e), e
            else:
                raise AssertionError('mkpatcher.world_entries shipped the interim PIDMAP with a registry present')
            mktdata.write(d, WORLD, registry=reg)                # (the registry's PIDMAP: ships)
            assert mktdata.check_lineage(d) == 0x12345678
            assert 'DATA/PIDMAP.W5' in {x[3] for x in mkpatcher.world_entries(d)}
        finally:
            mktdata.check_lineage.__defaults__ = (old,)
    return True, 'interim refused with a registry (direct + mkpatcher), the registry\'s lineage ships, no registry: interim allowed'
