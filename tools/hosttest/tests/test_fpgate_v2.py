"""fpgate's FP save reading after save v2 (rc5 classification, Motore 23/11): a synthetic .CAR with an FP item in the v2 layout
(36-B header, ML block 8 + ML_N x ML_SIZE, then sr_port: n at +2, pack hash at +4, pending at +8, rows from +20) -
fp_item reads the pending fixture and the rows' states, ld_variant's 'hash' edit lands on sr_port's hash (sr_port.c
load: r32(in + 4) != pack_hash). Red: the v1 offset (no ML block) reads the ML block as the port. And check_inits: a
session started from a load inits its season with LOAD (P5): accepted; a season without an init / with two NEW / SEASON
refused."""
import os
import struct
import sys
import tempfile
import types

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def _car(d):
    sys.path.insert(0, TOOLS)
    import engine
    import fpad
    body = bytearray(fpad.SAVE_SIZE)
    body[5] = 1                                        # (header: legs played of the tie in progress)
    ml = fpad.SAVE_HDR
    body[ml:ml + 8] = b'ML\x01\x02\x00\x00\x00\x00'
    for i in range(8, 8 + fpad.ML_N * fpad.ML_SIZE):
        body[ml + i] = 0xA5                            # (ML noise: a v1 reader takes it for the port)
    h = ml + 8 + fpad.ML_N * fpad.ML_SIZE
    struct.pack_into('<HHII', body, h, 1, 3, 0x12345678, 0x7E01)
    for k, (mid, st) in enumerate(((0x7E00, 2), (0x7E01, 1), (0x7E02, 0))):
        r = h + 20 + sum(33 + (16 if s == 2 else 0) for _, s in ((0x7E00, 2), (0x7E01, 1), (0x7E02, 0))[:k])
        struct.pack_into('<I', body, r, mid)
        body[r + 32] = st
    p = os.path.join(d, 'T.CAR')
    open(p, 'wb').write(b'\0' * 64 + struct.pack('<HH', engine.item_id('FP'), fpad.SAVE_SIZE) + body)
    return p, 64 + 4 + h


def test_fpgate_v2():
    sys.path.insert(0, TOOLS)
    import fpgate
    bad = []
    with tempfile.TemporaryDirectory() as d:
        car, h = _car(d)
        it = fpgate.fp_item(car)
        if it != (1, 0x7E01, {0x7E00: 2, 0x7E01: 1, 0x7E02: 0}):
            bad.append(f'fp_item {it}')
        b = 64 + 4
        if fpgate.port_at(b) != h or struct.unpack_from('<I', open(car, 'rb').read(), fpgate.port_at(b) + 4)[0] != 0x12345678:
            bad.append('port_at: not sr_port\'s hash')
        import fpad
        v1 = b + fpad.SAVE_HDR                         # (red: the old offset)
        if struct.unpack_from('<H', open(car, 'rb').read(), v1 + 2)[0] == 3:
            bad.append('red: the v1 offset reads the port (the fixture proves nothing)')
    fpgate.T = types.SimpleNamespace(check=lambda c, m, e: None if c else e.append(m))
    for inits, ran, want in (([('NEW', 126, 126), ('LOAD', 127, 127)], {126, 127}, True),
                             ([('LOAD', 96, 96), ('SEASON', 97, 97)], {96, 97}, True),
                             ([('NEW', 126, 126), ('LOAD', 126, 126), ('SEASON', 127, 127)], {126, 127}, True),
                             ([('NEW', 126, 126)], {126, 127}, False),
                             ([('NEW', 126, 126), ('SEASON', 126, 126), ('LOAD', 127, 127)], {126, 127}, False)):
        e = []
        fpgate.check_inits(inits, ran, e, 2)
        if (not e) != want:
            bad.append(f'check_inits {inits}: {"PASS" if not e else "FAIL"}, want {"PASS" if want else "FAIL"}')
    return not bad, '; '.join(bad) or 'fp_item / port_at read the v2 layout (sr_port hash at +4); v1 offset red; check_inits 3 accepted, 2 refused'
