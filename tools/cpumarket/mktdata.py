"""4.3 the CPU market's DATA files in a release build (backlog-43, MC 13/11 + 15/11: the new-DATA-file rule; rc blocker):
MARKET.BIN, PIDMAP.W5, NAMES.W5 and SMW5.DAT written into the build's DATA, from the same code the harness uses
(swostest.mkt_files): the engine blob (sm_run_blob.market_bin: mkmarketbin over the engine checkout), the pid map
(pidmap: data/pidreg/W5.tsv when committed - the release checklist's v1 cut at the 4.3 data freeze - else the v1 order
over the world, an interim the build log names), the generated players' names (mknames) and the market world
(mksmw5: over the world data and THIS DATA's team / pool files, so the sizes + FNVs the exe checks are the release's).

    python3 tools/cpumarket/mktdata.py DATA_DIR WORLD_DIR      # buildrel.sh, after the exes (DATA complete)

Deterministic (same data = same bytes); never committed. mkpatcher.world_entries ships them when present
(MARKET_FILES); buildrel.sh runs this only for a build that links the market (build.log: mkt_loaded)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

WORLD = 5
MARKET_FILES = ('MARKET.BIN', 'PIDMAP.W5', 'NAMES.W5', 'SMW5.DAT')   # (the order they are written: SMW5 last, it
#                                                                       records PIDMAP.W5's and NAMES.W5's size + FNV)
REGISTRY = os.path.join(ROOT, 'data', 'pidreg', f'W{WORLD}.tsv')
INTERIM_LINEAGE = 0x0043C0DE              # (no registry yet: a fixed lineage, so the interim PIDMAP is deterministic -
#                                          pidmap.update's default for a new registry is random)


def write(data_dir, world_dir, registry=REGISTRY):
    """the four files into data_dir; -> [(name, size, note)]"""
    import mknames
    import mksmw5
    import pidmap
    import sm_run_blob
    out = []

    def put(name, b, note=''):
        tmp = os.path.join(data_dir, name + '.tmp')
        with open(tmp, 'wb') as f:
            f.write(b)
        os.replace(tmp, os.path.join(data_dir, name))
        out.append((name, len(b), note))

    put('MARKET.BIN', open(sm_run_blob.market_bin(), 'rb').read(), 'engine blob (mkmarketbin)')
    rows = pidmap.world_rows(world_dir)
    if os.path.exists(registry):
        reg, rep = pidmap.update(pidmap.read_registry(registry), rows, WORLD)
        assert not rep.get('new'), f'mktdata: {rep["new"]} players not in {registry} (cut a new registry version first)'
        note = f'registry {os.path.relpath(registry, ROOT)}'
    else:
        reg, _ = pidmap.update(None, rows, WORLD, INTERIM_LINEAGE)
        note = 'INTERIM: no data/pidreg/W5.tsv yet (v1 order over the world, lineage %08x; the 4.3 data freeze cuts it)' % INTERIM_LINEAGE
    put(f'PIDMAP.W{WORLD}', pidmap.pidmap_bytes(reg), note)
    nmb, _ = mknames.build(world_dir)
    put(f'NAMES.W{WORLD}', nmb, 'generated players\' names (mknames)')
    smw5, _ = mksmw5.build(world_dir, data_dir)
    put('SMW5.DAT', smw5, f'format {mksmw5.FMT}')
    return out


def check_lineage(data_dir, registry=REGISTRY):
    """a release (mkpatcher.world_entries) refuses the interim PIDMAP once data/pidreg/W5.tsv exists (MC 20/11: lineage
    0043c0de must not ship): PIDMAP.W5's lineage = the registry's, never INTERIM_LINEAGE. No registry yet: the interim
    is allowed (pre-freeze builds; the build log names it). -> the lineage"""
    import struct
    import pidmap
    b = open(os.path.join(data_dir, f'PIDMAP.W{WORLD}'), 'rb').read()
    assert b[:4] == b'PIDM', 'mktdata: PIDMAP.W5 is no PIDMAP'
    lin = struct.unpack_from('<I', b, 8)[0]
    if os.path.exists(registry):
        want = pidmap.read_registry(registry)['lineage']
        assert lin != INTERIM_LINEAGE and lin == want, \
            f'mktdata: DATA PIDMAP.W5 lineage {lin:08x}, {os.path.relpath(registry, ROOT)} has {want:08x} - the interim ' \
            f'({INTERIM_LINEAGE:08x}) or another registry\'s PIDMAP never ships once the registry exists (MC 20/11)'
    return lin


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    for n, size, note in write(*argv):
        print(f'mktdata: DATA/{n} {size} B ({note})')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
