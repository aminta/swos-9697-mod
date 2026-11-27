"""hdtap_swospp.py: 4.3 HEADERS DOUBLE TAP on the SWOS++ exe, static (MC 27/11 condition 2).

  internal/hosttest/.venv/bin/python tools/hosttest/hdtap_swospp.py NEW_EN REF_EN

NEW_EN = an English build of this tree (HOSTTEST_SYMS=1), REF_EN = the same with HD_NOLINK=1 (HDTT not linked). Each gets
SWOS++ installed as the release does (tools/swospp.py install, mkpatcher.build_swospp) into NEW_EN/swospp/ and REF_EN/swospp/.
Checks, on the relocated images (diff_structural.images):
  A. NEW + SWOS++: both obj1 sites = `call hd_up`, trhead's slot 0 = `jmp hd_front`; REF + SWOS++: the sites call
     UpdatePlayers (the same routine), slot 0 = `jmp tr_hdown`.
  B. the HDTT band of NEW + SWOS++ == NEW's (SWOS++ writes nothing there); hd_up and hd_front each hold the SP_OK gate
     (`test byte [ebp + SP_OK - SPB], 1` then `jz`) before anything acts. Under SWOS++ SP_OK stays 0 (setpieces df_kick:
     sp_set only without SWOS++), so tap-tap is off there.
  C. REF + SWOS++ vs NEW + SWOS++: obj1 differs only in the two sites' rel32, obj2 / obj3 not at all, obj4 only in the
     HDTT band and slot 0's rel32: the original header path (UpdatePlayers, tr_hdown, setpieces) byte-identical.
  D. hdtap_check run on NEW + SWOS++ (its SP_OK 0 cases: hd_front == tr_hdown, hd_up == UpdatePlayers + a cleared state).
"""
import json
import os
import re
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
os.environ['HT_ORIG'] = 'ENGLISH.EXE'               # (trhd_check's obj2 offsets: SWOS++ = the English exe)

import diff_structural as ds
import hdtap
import swospp

B1, B4 = ds.B1, ds.B4


def spp(build):
    d = os.path.join(build, 'swospp')
    os.makedirs(d, exist_ok=True)
    swospp.install(os.path.join(build, 'ITALIAN.EXE'), os.path.join(d, 'ITALIAN.EXE'))
    shutil.copy(os.path.join(build, 'ITALIAN.syms.json'), d)
    return d


def sites(build):
    log = open(os.path.join(build, 'build.log')).read() if os.path.exists(os.path.join(build, 'build.log')) else ''
    m = re.search(r'call UpdatePlayers (0x[0-9a-f]+), (0x[0-9a-f]+)', log)
    return [int(m.group(1), 16), int(m.group(2), 16)] if m else None


def rel(img, base, o):
    return base + o + 5 + struct.unpack_from('<i', img, o + 1)[0]


def main(new, ref):
    L = []
    ok = True
    sy = json.load(open(os.path.join(new, 'ITALIAN.syms.json')))
    H = {k: v[1] for k, v in sy['hdtap'].items()}
    T = {k: v[1] for k, v in sy['trhead'].items()}
    S = {k: v[1] for k, v in sy['setpieces'].items()}
    st = sites(new)
    assert st, 'NEW_EN/build.log: the hdtap line (call UpdatePlayers 0x.., 0x..)'
    ns, rs = spp(new), spp(ref)
    n0 = ds.images(os.path.join(new, 'ITALIAN.EXE'))
    ni = ds.images(os.path.join(ns, 'ITALIAN.EXE'))
    ri = ds.images(os.path.join(rs, 'ITALIAN.EXE'))
    # A
    j = T['tr_hdownj']
    a_new = [rel(ni[1], B1, o) == B4 + H['hd_up'] and ni[1][o] == 0xE8 for o in st]
    upd = {rel(ri[1], B1, o) for o in st}
    a_ref = len(upd) == 1 and all(ri[1][o] == 0xE8 for o in st)
    a_j = ni[4][j] == 0xE9 and rel(ni[4], B4, j) == B4 + H['hd_front'] and ri[4][j] == 0xE9 and \
        rel(ri[4], B4, j) == B4 + T['tr_hdown']
    ga = all(a_new) and a_ref and a_j
    L.append(f'A sites obj1 {", ".join(hex(o) for o in st)} -> hd_up {a_new}; REF -> UpdatePlayers obj1+{min(upd) - B1:#x} '
             f'{a_ref}; slot 0 obj4+{j:#x} -> hd_front (REF tr_hdown) {a_j}: {"ok" if ga else "FAIL"}')
    # B
    at, end = hdtap.band()
    gb_band = bytes(ni[4][at:end]) == bytes(n0[4][at:end]) and any(ni[4][at:end])
    gate = b'\xf6\x85' + struct.pack('<i', S['SP_OK'] - S['SPB']) + b'\x01'
    def has_gate(lo, hi):
        k = bytes(ni[4][lo:hi]).find(gate)
        return k >= 0 and ni[4][lo + k + 7] in (0x74, 0x0F) and (ni[4][lo + k + 7] != 0x0F or ni[4][lo + k + 8] == 0x84)
    g_up, g_fr = has_gate(H['hd_up'], H['hd_st']), has_gate(H['hd_front'], end)
    gb = gb_band and g_up and g_fr
    L.append(f'B HDTT obj4+{at:#x}..{end:#x} == the EN exe without SWOS++ {gb_band}; SP_OK gate (test [ebp+SP_OK-SPB],1 / jz) '
             f'in hd_up {g_up}, in hd_front {g_fr}: {"ok" if gb else "FAIL"}')
    # C
    allow = {1: set(), 2: set(), 3: set(), 4: set(range(at, end)) | set(range(j + 1, j + 5))}
    for o in st:
        allow[1] |= set(range(o + 1, o + 5))
    bad = {}
    for k in (1, 2, 3, 4):
        a, b = ri[k], ni[k]
        if a is None and b is None:
            continue
        n = min(len(a), len(b))
        diff = [i for i in range(n) if a[i] != b[i]] + list(range(n, max(len(a), len(b))))
        out = [i for i in diff if i not in allow[k]]
        if out:
            bad[k] = ds.ranges(out)[:8]
    gc = not bad
    L.append(f'C REF+SWOS++ vs NEW+SWOS++: only the 2 sites\' rel32, slot 0\'s rel32 and the HDTT band differ: '
             f'{"ok" if gc else "FAIL " + str(bad)}')
    ok = ga and gb and gc
    # D
    import hdtap_check
    gd = hdtap_check.main(ns)
    L.append(f'D hdtap_check on NEW+SWOS++: {"PASS" if gd else "FAIL"}')
    ok = ok and gd
    for x in L:
        print(x)
    print(f'HDTT SWOS++ static: {"PASS" if ok else "FAIL"}')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main(sys.argv[1], sys.argv[2]) else 1)
