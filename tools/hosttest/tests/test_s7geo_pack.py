"""4.3 (MC 30/11 ruling c1, the Serie C ladder's room): s7geo.c's coordinates packed LOSSLESS (3 B per ident, was 4). The proof MC asked for:
EVERY coordinate of Italy's box (s7swap.GEO_BOX, 0.01 degree: lat 3540..4720, lon 650..1860, 1,428,... pairs) goes through the C encoder and
decoder (s7geo_set -> s7geo_get / s7geo_ll) and comes back identical - so every value s7rd_travel / s7rd_rule / s7rd_near read is the one the
int16 table gave, and every distance comparison keeps its order (identity, not a sample); 'none' (lat 0) stays none and no valid coordinate
reads as none; the python packer (s7swap.geo_pack) is byte-identical to the C encoder over the same box; a coordinate outside the box is
refused by the packer (outside its 11-bit fields). Red twin: a 10-bit longitude field (the 'obvious' smaller grid) must fail the same walk."""
import ctypes
import os
import subprocess
import sys
import tempfile

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BOX = (3540, 4720, 650, 1860)


def _lib(red=False):
    d = tempfile.mkdtemp()
    src = os.path.join(d, 'g.c')
    with open(src, 'w') as f:
        f.write('#include <stdint.h>\n#define DATA\n'
                f'#include "{TOOLS}/s7geo.c"\n'
                'static uint32_t ident(uint32_t w) { return w; }\n'
                'void g_init(void) { S7GEO_IDENT = ident; S7GEO_HAVE = 1; }\n'
                # (the whole box through set / get / s7geo_ll, in C: returns the number of mismatches; none-check; the packed bytes of a pair)
                'int32_t g_walk(int32_t la0, int32_t la1, int32_t lo0, int32_t lo1, int32_t red) {\n'
                '    int32_t bad = 0; int16_t a, b; int32_t x, y;\n'
                '    for (int32_t la = la0; la <= la1; la++) for (int32_t lo = lo0; lo <= lo1; lo++) {\n'
                '        s7geo_set(7, la, red ? 650 + ((lo - 650) & 0x3FF) : lo);\n'  # (red: the longitude kept in 10 bits only)
                '        if (!s7geo_get(7, &x, &y) || x != la || y != lo) bad++;\n'
                '        if (!s7geo_ll(7, &a, &b) || a != la || b != lo) bad++; }\n'
                '    s7geo_set(9, 0, 0); if (s7geo_get(9, &x, &y)) bad++; if (s7geo_ll(9, &a, &b)) bad++;\n'
                '    return bad; }\n'
                'void g_pair(int32_t la, int32_t lo, uint8_t *out) { s7geo_set(3, la, lo); out[0] = S7GEO_XY[3][0]; out[1] = S7GEO_XY[3][1]; out[2] = S7GEO_XY[3][2]; }\n')
    lib = os.path.join(d, 'g.dylib')
    r = subprocess.run(['cc', '-shared', '-fPIC', '-O1', '-Wall', '-Werror', '-o', lib, src], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    L = ctypes.CDLL(lib)
    L.g_init()
    L.g_walk.argtypes = [ctypes.c_int32] * 5
    return L


def test_s7geo_pack():
    sys.path.insert(0, TOOLS)
    import s7swap
    L = _lib()
    bad = L.g_walk(BOX[0], BOX[1], BOX[2], BOX[3], 0)
    assert bad == 0, f'{bad} coordinates of the box do not round-trip'
    n = (BOX[1] - BOX[0] + 1) * (BOX[3] - BOX[2] + 1)
    out = (ctypes.c_uint8 * 3)()
    for la, lo in ((3540, 650), (4720, 1860), (4209, 1180), (3819, 1557), (4000, 1000), (3541, 651)):   # (corners, the two port points, middles)
        L.g_pair(la, lo, out)
        assert bytes(out) == s7swap.geo_pack(la, lo), (la, lo, bytes(out), s7swap.geo_pack(la, lo))
    assert s7swap.geo_pack(0, 0) == bytes(3)
    for la, lo in ((3539, 1000), (5587, 1000), (4000, 649), (4000, 2698)):   # (outside the 11-bit fields: the packer is wider than the box)
        try:
            s7swap.geo_pack(la, lo)
        except AssertionError:
            continue
        return False, f'geo_pack accepted ({la}, {lo}) outside the box'
    red = L.g_walk(BOX[0], BOX[1], BOX[2], BOX[3], 1)
    assert red > 0, 'red twin (10-bit longitude) found nothing: the walk is blind'
    return True, f'all {n:,} coordinates of Italy\'s box round-trip through the C encoder / s7geo_get / s7geo_ll, none stays none, geo_pack == the C bytes; red twin (10-bit longitude): {red:,} mismatches'
