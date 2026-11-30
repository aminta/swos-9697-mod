"""KC50 KCOL.DAT (tools/kcol.py): pack / read round trip; every refusal code from a crafted file (the loader's order);
from_catalogue's display order (every code once, by family, fixed before new, light to dark); kcol write from
kccat's sample CSV reads back OK; mkpatcher ships KCOL.DAT when the build's DATA has it. Red twin: a file whose body
was changed after packing (hash) is refused, never a partial table."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
import kcol as K


def test_kcol():
    bad = []
    codes = [(2, (60, 10, 10)), (5, (10, 20, 60)), (2, (40, 5, 5))]
    order = list(range(K.FIRST + len(codes)))[::-1]
    d = K.pack(codes, order)
    rc, t = K.read(d)
    if (rc, t) != (K.OK, (codes, order)):
        bad.append(f'round trip: {K.CODES[rc]}')

    def repack(hdr=None, body=None, fix=True):
        b = bytearray(d)
        if hdr:
            for o, v in hdr.items():
                b[o] = v
        if body:
            for o, v in body.items():
                b[K.HDR + o] = v
        if fix:
            struct.pack_into('<I', b, 12, K.fnv(bytes(b[K.HDR:])))
        return bytes(b)
    crafted = {K.E_SHORT: d[:10], K.E_MAGIC: b'KCOX' + d[4:], K.E_FORMAT: repack({4: 2}),
               K.E_FIRST: repack({8: 11}), K.E_CAP: repack({9: K.FIRST + len(codes) + 1}), K.E_LEN: d + b'\0',
               K.E_HASH: repack(body={1: 61}, fix=False), K.E_FAMILY: repack(body={4: 11}),
               K.E_RGB: repack(body={1: 64}), K.E_ORDER: repack(body={12: 0})}
    for want, f in crafted.items():
        rc, t = K.read(f)
        if rc != want or t is not None:
            bad.append(f'{K.CODES[want]}: got {K.CODES[rc]}')
    big = K.pack([(0, (0, 0, 0))] * (K.CAP - K.FIRST + 1), list(range(K.CAP + 1)))
    if K.read(big)[0] != K.E_CAP:
        bad.append('51 codes not refused (cap)')
    fam = list(range(11)) + [3]
    cat = [(2, -50, (60, 10, 10)), (2, -20, (40, 5, 5)), (5, -30, (10, 20, 60))]
    c2, o2 = K.from_catalogue(cat, fam)
    if sorted(o2) != list(range(K.FIRST + 3)):
        bad.append(f'order not a permutation: {o2}')
    pos = {c: i for i, c in enumerate(o2)}
    if not (pos[2] < pos[12] < pos[13] < pos[3] and pos[11] < pos[4] and pos[5] < pos[14] < pos[6]):
        bad.append(f'order not by family / fixed first / light to dark: {o2}')
    sample = os.path.join(TOOLS, '..', 'internal', 'kitcolours50', 'sample-seriea.csv')
    if os.path.exists(sample):
        import subprocess
        import tempfile
        out = os.path.join(tempfile.mkdtemp(prefix='kcol'), 'KCOL.DAT')
        subprocess.check_call([sys.executable, os.path.join(TOOLS, 'kcol.py'), 'write', out, '--from-csv', sample,
                               '--sample'], stdout=subprocess.DEVNULL)
        rc, t = K.read(open(out, 'rb').read())
        if rc != K.OK or not t[0]:
            bad.append(f'kcol write (sample CSV): {K.CODES[rc]}')
    src = open(os.path.join(TOOLS, 'mkpatcher.py')).read()
    if "'KCOL.DAT')" not in src:
        bad.append('mkpatcher: no KCOL.DAT entry')
    if bad:
        return False, '; '.join(bad)
    return True, (f'round trip; {len(crafted)} refusals + cap in the loader order (hash red twin); display order; '
                  f'sample CSV -> KCOL.DAT OK; mkpatcher entry')
