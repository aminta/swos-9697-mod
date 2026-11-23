"""4.3 age display storage (43-age, MC 23/11 ruling R (b)): the mod's 23-byte name compares (xtra.py xt_isextra,
xleft.py xl_inrec + the XL scan, cpurefill.py's own-16 test: `mov ecx, 23; repe cmpsb` from record + 3) compare 22
bytes, the name field; byte 25 (blond's looks bits 0-2, the age stamp bits 3-7) is no longer part of a name.
"""
import glob
import os
import re
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))
import test_mktbin as M  # noqa: E402

PL = 38


def _records():
    """every player record of the shipped data: World 2026-27 TMW5 / XTW5 (the XTRA blocks xlbuf reads), the 1996-97
    TEAM.nnn and XTRA.nnn of orig/DATA (old careers' sources)"""
    out = []
    files = {}
    if M._have_w5():
        files.update({k: v for k, v in M._w5_all().items() if k[:4] in ('TMW5', 'XTW5')})
    root = os.path.normpath(os.path.join(TOOLS, '..'))
    for f in glob.glob(os.path.join(root, 'orig', 'DATA', 'TEAM.*')) + glob.glob(os.path.join(root, 'orig', 'DATA', 'XTRA.*')):
        files[os.path.basename(f) + '@orig'] = open(f, 'rb').read()
    _records.w5 = []
    for k, d in files.items():
        if k.startswith(('TMW5', 'TEAM')):
            n = d[0] << 8 | d[1]
            for t in range(n):
                for s in range(16):
                    r = d[2 + 684 * t + 76 + PL * s:2 + 684 * t + 76 + PL * (s + 1)]
                    if len(r) == PL and r[3]:
                        out.append(bytes(r))
                        if k.startswith('TMW5'):
                            _records.w5.append(bytes(r))
        else:                                   # (XTRA blocks: xtra.read)
            import xtra
            for pl in xtra.read(d).values():
                out += [bytes(r) for r in pl]
                if k.startswith('XTW5'):
                    _records.w5 += [bytes(r) for r in pl]
    return out


def test_namecmp_22():
    """(1) the 4 compares are `mov ecx, 22; repe cmpsb` in their sources (no 23-byte compare left); (2) on the shipped,
    unstamped data the old verdict (23 B) == the new one (22 B) for every pair of records, except pairs that differ
    only in byte 25 (blond's looks: the latent mismatch the change removes) - counted; (3) a stamped copy vs its
    unstamped original: old verdict 'different' (the xdup risk), new 'same'; a record with byte 24 set (a 22-character name, whose NUL is byte 25; 1996-97
    records also carry bytes after the NUL) is never stamped."""
    srcs = {f: open(os.path.join(TOOLS, f)).read() for f in ('xtra.py', 'xleft.py', 'cpurefill.py')}
    n22 = {f: len(re.findall(r'mov ecx, 22\s*(?:;[^\n]*)?\n\s*repe cmpsb', s)) for f, s in srcs.items()}
    n23 = {f: len(re.findall(r'mov ecx, 23\s*(?:;[^\n]*)?\n\s*repe cmpsb', s)) for f, s in srcs.items()}
    assert n22 == {'xtra.py': 1, 'xleft.py': 2, 'cpurefill.py': 1} and not any(n23.values()), (n22, n23)
    recs = _records()
    assert _records.w5 or not M._have_w5(), 'no World 2026-27 records'
    assert not any(r[25] & 0xF8 for r in _records.w5 if not r[24]), 'World 2026-27 data with byte 25 bits 3-7 (a false age)'
    by22 = {}
    for r in recs:
        by22.setdefault(r[3:25], set()).add(r[25])
    looks = sum(1 for v in by22.values() if len(v) > 1)  # (same 22-B name, other byte 25: old 'different', new 'same')
    assert all(len(v) == 1 or all(b & 0xF8 == 0 for b in v) for v in by22.values()), 'unstamped data with bits 3-7'
    stamped = long22 = 0
    for r in recs:
        c = bytearray(r)
        if not c[24]:                           # (mkth3.c mkt_age_stamp's rule: byte 24 set -> byte 25 untouched)
            c[25] = c[25] & 7 | 26 << 3         #  (any stamp v != 0)
        if r[24]:
            assert c == bytearray(r), ('stamped with byte 24 set', r[3:25])
            long22 += 1
            continue
        assert c[25] >> 3 and c[25] & 7 == r[25] & 7, ('stamp / looks bits', r[3:25], r[25], c[25])
        assert c[3:26] != r[3:26] and c[3:25] == r[3:25], 'old verdict same / new verdict different'
        stamped += 1
    return True, (f'compares 22 B (xtra 1, xleft 2, cpurefill 1; none of 23 left); {len(recs)} shipped records '
                  f'(World 2026-27 {len(_records.w5)}: byte 25 bits 3-7 all 0) '
                  f'({len(by22)} distinct names): old == new verdict but {looks} names whose copies differ only in '
                  f'byte 25 (blond looks); stamped vs unstamped: {stamped} copies now match (old: differ), '
                  f'{long22} with byte 24 set (22-character names; 1996-97 bytes after the NUL) never stamped')
