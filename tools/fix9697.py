"""4.3: corrections to single players of the original 1996-97 world (Davide 22/11, backlog-43 row 64; Shaved).

The rows live in packs/fixes-9697.tsv, one change per row, each with its source:
    file  team  player  field  old  new  source  note  [if]
  - file / team / player: the original team file (TEAM.0NN), the club's name and the player's name as the file spells them;
    `if` (optional) tells two records of one name apart: price=N (Red Star holds two DRAGOSLAV JEVRIC);
  - field: pos (G RB LB D RW LW M A: byte 26 bits 5-7, the face bits kept; to G the 7 skills go to 0, as every keeper's in
    the original files: a keeper plays by his value alone), nat (a NATSHORT code of the exe: byte 0) or price (the value,
    byte 32: an outfield player's value is the sum of his 7 skills in every original record, so his skills are rescaled
    to the new value by the STARS editor's rule, stars.rescale: proportional, largest remainder, each <= 7, key skills
    kept (Davide 23/11); a keeper: the value only);
  - old: the value the original file holds (checked: a row whose player or old value is not found stops the build);
  - source: the second source that confirms the change (the CM 01/02 "Season 95/96" cross-check only flagged it,
    internal/handoff/cm9596-xcheck-43.md; it never decides alone).

apply(dst_dir) runs on the build's DATA after every team file is written (patch.write_new_teams): the row's change goes into
every team file there that holds that club with that player and the old value (the original file, and any copy a world or
pack made of the 1996-97 record). Skills are never changed here (the cross-check's skill gaps are pointers only).

    python3 tools/fix9697.py -check        the TSV against orig/DATA (every row found, old value as the file holds it)"""
import csv
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TSV = os.path.join(ROOT, 'packs', 'fixes-9697.tsv')
TEAM_SIZE, PL0, PL_SIZE = 684, 76, 38
POS = ['G', 'RB', 'LB', 'D', 'RW', 'LW', 'M', 'A']
FIELDS = ('pos', 'nat', 'price')


def natshort():
    """the exe's 3-letter nationality codes in index order (byte 0 of a player)"""
    exe = open(os.path.join(ROOT, 'orig', 'ENGLISH.EXE'), 'rb').read()
    a = exe.index(b'ALBAUTBELBULCROCYPTCH')
    out = []
    while True:
        c = exe[a + 3 * len(out):a + 3 * len(out) + 3]
        if not (len(c) == 3 and all(65 <= x <= 90 for x in c)):
            return out
        out.append(c.decode())


def rows(path=TSV):
    if not os.path.exists(path):
        return []
    out = list(csv.DictReader((x for x in open(path, encoding='latin-1') if not x.startswith('#')), delimiter='\t'))
    for r in out:
        assert r['field'] in FIELDS, r
        assert r['source'].strip(), ('fix9697: a row without its source', r)
    return out


def _get(p, field, ns):
    if field == 'pos':
        return POS[p[26] >> 5]
    if field == 'nat':
        return ns[p[0]] if p[0] < len(ns) else str(p[0])
    return str(p[32])


def _set(p, field, val, ns):
    if field == 'pos':
        assert p[26] >> 5 != 0, ('fix9697: a keeper made an outfield player would need skills', bytes(p[3:26]))
        p[26] = POS.index(val) << 5 | (p[26] & 0x1F)
        if val == 'G':                                  # (bytes 28 low nibble .. 31: the 7 skill nibbles; byte 28's high
            p[28] &= 0xF0                               #  nibble is not a skill)
            p[29:32] = bytes(3)
    elif field == 'nat':
        p[0] = ns.index(val)
    else:
        v = int(val)
        assert 0 <= v <= 49, ('fix9697: price index 0..49', val)
        if p[26] >> 5 == 0:
            p[32] = v
        else:
            import stars
            p[:] = stars.rescale(p, v)
            assert p[32] == v


def _records(data, header):
    o = 2 if header else 0
    n = struct.unpack('>H', data[:2])[0] if header else len(data) // TEAM_SIZE
    for i in range(n):
        yield o + i * TEAM_SIZE


def fix_file(data, todo, ns, header=True):
    """data with every matching row applied; returns (data, [row index hit])"""
    d = bytearray(data)
    hit = []
    for t in _records(d, header):
        name = d[t + 5:t + 22].split(b'\0')[0].decode('latin-1')
        for k, r in todo:
            if r['team'] != name:
                continue
            for j in range(16):
                a = t + PL0 + j * PL_SIZE
                p = d[a:a + PL_SIZE]
                cond = (r.get('if') or '').strip()
                if cond and str(p[32]) != cond.split('=')[1]:
                    continue
                if p[3:26].split(b'\0')[0].decode('latin-1') == r['player'] and _get(p, r['field'], ns) == r['old']:
                    _set(p, r['field'], r['new'], ns)
                    d[a:a + PL_SIZE] = p
                    hit.append(k)
                    if r['field'] == 'pos' and j in d[t + 60:t + 71]:
                        relineup(d, t)
    return bytes(d), hit


def relineup(d, t):
    """(MC 30/11, lineup_roles) a pos change on a STARTER: when the record's XI no longer starts its roles as well as its
    squad allows (lineupcheck's rule), its line-up (bytes 60..75) is re-picked by mkseason.auto_lineup for the record's
    tactic. Only the line-up changes; a record that still fits keeps its line-up byte for byte."""
    import mkseason
    pos = [d[t + PL0 + j * PL_SIZE + 26] >> 5 for j in range(16)]
    lu, tac = list(d[t + 60:t + 76]), d[t + 24]
    slot = mkseason.slots_of(tac)
    score = lambda xi: (sum(pos[j] == w for j, w in zip(xi, slot)),
                        sum(mkseason._POS_CLASS[pos[j]] == mkseason._POS_CLASS[w] for j, w in zip(xi, slot)))
    best = mkseason.auto_lineup(pos, tac)
    if score(lu[:11]) < score(best[:11]):
        d[t + 60:t + 76] = bytes(best)


def pack_files():
    """the TEAM.nnn numbers a pack writes in this build (mkseason.team_files: packs outside worlds and the worlds named
    'team'): those files are not the 1996-97 ones"""
    import mkseason
    return set(mkseason.team_files())


def apply(dst_dir, path=TSV, skip=None):
    """the rows' changes in every TEAM.nnn of dst_dir. A row is REQUIRED (not found -> the build stops) only when its
    file is in dst_dir and is the 1996-97 file: present (a test build's DATA holds only the files it writes: the others
    are read from the original install, which the row does not concern) and not written by a pack (skip, default
    pack_files(): a world's or a season pack's TEAM.nnn). Rows of other files are still applied wherever the club, the
    player and the old value match (a pack's copy of the 1996-97 record), never required.
    Returns (required rows, rows applied, rows skipped)."""
    rs = rows(path)
    if not rs:
        return 0, 0, 0
    skip = pack_files() if skip is None else set(skip)
    ns = natshort()
    todo = list(enumerate(rs))
    seen = set()
    for name in sorted(os.listdir(dst_dir)):
        if not re.fullmatch(r'TEAM\.\d{3}', name):
            continue
        q = os.path.join(dst_dir, name)
        data, hit = fix_file(open(q, 'rb').read(), todo, ns)
        if hit:
            open(q, 'wb').write(data)
            seen |= set(hit)
    need = [k for k, r in todo if os.path.exists(os.path.join(dst_dir, r['file'])) and int(r['file'][-3:]) not in skip]
    miss = [rs[k] for k in need if k not in seen]
    assert not miss, ('fix9697: rows not found in the build (player / old value)', miss[:3])
    return len(need), len(seen), len(rs) - len(need)


def check(src_dir=os.path.join(ROOT, 'orig', 'DATA'), path=TSV):
    """every row's file holds the club, the player and the old value (the original files)"""
    rs = rows(path)
    ns = natshort()
    bad = []
    for k, r in enumerate(rs):
        _, hit = fix_file(open(os.path.join(src_dir, r['file']), 'rb').read(), [(k, r)], ns)
        if not hit:
            bad.append(f"{r['file']} {r['team']} {r['player']} {r['field']} {r['old']}")
        if r['field'] == 'nat':
            assert r['new'] in ns, ('fix9697: not a NATSHORT code', r['new'])
    return rs, bad


if __name__ == '__main__' and sys.argv[1:] == ['-check']:
    rs, bad = check()
    print(f'fix9697: {len(rs)} rows, {len(bad)} not found' + ''.join('\n  ' + b for b in bad))
    sys.exit(1 if bad else 0)
