"""4.3 VROWS V1b (MC 582 b): the read-watch. CareerGameListCommon (the game's fixture-list row code) run in Unicorn from
real snapshots at gp_scgl (a LAZIO career, World 2026-27, day 0: the list with the friendlies 2-4 as blob rows whose
opponents are not in the team cache), a read hook over gplay's VR_TEAM (3 mini records of 22 B) with 64 B guards each
side. Every read by the GAME's code (EIP in obj1: CGLC and what it calls) must fall inside +0..+21 of one record - the TeamFile
prefix CGLC uses (+4 teamControls, +5 teamName up to its NUL); the mod's own reads (the merge, gp_vrrec, providers -
EIP outside obj1, including their reads of the data next to the records) are counted apart.
Needed: blob rows drawn with a record for the top club AND for the bottom club. Red twin: the same reads checked
against a 13 B record (the name cut to 8) must be flagged (a name of 8+ letters reads past +12).
Fixture: internal/hosttest/fixtures-motore/vrows-cgl-<lang> (snapshot.py ... gplay.gp_scgl --team LAZIO --max 14,
its RECIPE.json); SKIP without it. Run with the hosttest venv (Unicorn)."""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))
FIXDIR = os.path.expanduser('~/swos-mod/internal/hosttest/fixtures-motore')
REC, NT, GUARD = 22, 3, 64


def trace(d, rec=REC):
    """-> (ok, msg, info) over every snapshot of fixture dir d"""
    import emu
    from unicorn import UC_HOOK_MEM_READ
    from unicorn.x86_const import UC_X86_REG_EIP
    ks = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(os.path.join(d, '[0-9]*.json')))
    game, ours, bad, rows = [], [], [], 0
    pos = set()
    top = bottom = 0                                     # (a record read for its name only = a top club; +4 too = bottom)
    for k in ks:
        m = emu.Machine(d, k)
        vt = m.lin('gplay.VR_TEAM')
        reads = []

        def rd(uc, access, addr, size, value, data, reads=reads):
            reads.append((uc.reg_read(UC_X86_REG_EIP), addr, size))
        m.uc.hook_add(UC_HOOK_MEM_READ, rd, begin=vt - GUARD, end=vt + NT * REC + GUARD)
        m.dos_files(m.meta['build'])                    # (the first hit: the merge runs here - GetTeamPointer reads team files)
        m.call('gplay.gp_scgl')
        g = [(e, a, s) for e, a, s in reads if m.base1 <= e < m.base2]           # (obj1: CGLC and the game's callees)
        o = [(e, a, s) for e, a, s in reads if not m.base1 <= e < m.base2]       # (the mod's C: the merge, gp_vrrec, providers)
        if g:
            rows += 1
        per = {}
        for e, a, s in g:
            off = a - vt
            for b in range(off, off + s):
                r, f = divmod(b, REC)
                if b < 0 or r >= NT or f >= rec:
                    bad.append((k, m.where(e), b))
                else:
                    pos.add((r, f))
                    per.setdefault(r, set()).add(f)
        for fs in per.values():
            if 5 in fs:
                bottom += 4 in fs
                top += 4 not in fs
        game += [(k, e, a - vt, s) for e, a, s in g]
        ours += [(k, e, a - vt, s) for e, a, s in o]
    fields = sorted({f for _, f in pos})
    info = dict(snapshots=len(ks), rows_with_game_reads=rows, top=top, bottom=bottom, game_reads=len(game), our_reads=len(ours),
                fields=fields, max_field=max(fields) if fields else None, bad=bad[:8])
    if not ks:
        return False, 'no snapshots', info
    if bad:
        return False, f'{len(bad)} game reads outside +0..+{rec - 1} of a record: {bad[:4]}', info
    if 4 not in fields or 5 not in fields:
        return False, f'no teamControls (+4) / teamName (+5) read: fields {fields}', info
    if not top or not bottom:
        return False, f'need a top club and a bottom club drawn from a record: top {top} bottom {bottom}', info
    return True, (f'{rows} blob rows ({top} top / {bottom} bottom clubs from a record), {len(game)} game reads, fields '
                  f'+{min(fields)}..+{max(fields)}, 0 outside'), info


def test_vrows_cgl_readwatch():
    dirs = sorted(glob.glob(os.path.join(FIXDIR, 'vrows-cgl-*')))
    dirs = [x for x in dirs if glob.glob(os.path.join(x, '0.json'))]
    if not dirs:
        return True, f'SKIP: no fixture {FIXDIR}/vrows-cgl-<lang> (snapshot.py BUILD gplay.gp_scgl OUT --team LAZIO --max 14)'
    out = []
    for d in dirs:
        ok, msg, info = trace(d)
        if not ok:
            return False, f'{os.path.basename(d)}: {msg} {json.dumps(info)}'
        tw, tmsg, _ = trace(d, rec=13)
        if tw:
            return False, f'{os.path.basename(d)}: red twin (13 B record) not flagged: {tmsg}'
        out.append(f'{os.path.basename(d)}: {msg}')
    return True, '; '.join(out) + '; red twin 13 B flagged'


def test_vrows_cgl_langs():
    """the read-watch runs on the Italian exe; CareerGameListCommon is the same code in the four original exes (its
    0x1100 B around the two VerifyTeamLoaded calls, LE fixups and E8 / E9 rel32 operands masked): the same reads"""
    import re
    import struct
    sys.path.insert(0, TOOLS)
    from le import LE
    orig = os.path.join(TOOLS, '..', 'orig')
    res = {}
    for name in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
        f = os.path.join(orig, f'{name}.EXE')
        if not os.path.isfile(f):
            return True, f'SKIP: {f} missing'
        le = LE(open(f, 'rb').read())
        d1 = bytes(le.obj_bytes(1))
        v = [m.start() for m in re.finditer(rb'\xe8.{4}\x75\x01\xc3\xcc', d1, re.S)]
        if len(v) != 1:
            return False, f'{name}: VerifyTeamLoaded x{len(v)}'
        calls = [i for i in range(len(d1) - 5) if d1[i] == 0xE8 and i + 5 + struct.unpack_from('<i', d1, i + 1)[0] == v[0]]
        s0 = [a for a, b in zip(calls, calls[1:]) if 0 < b - a < 0x60][0]
        fx = set()
        for so, soff, *_ in le.fixups():
            if so == 1:
                fx.update(range(soff, soff + 4))
        w = bytearray(d1[s0 - 0x200:s0 + 0xF00])
        for i in range(len(w)):
            if s0 - 0x200 + i in fx:
                w[i] = 0
        for i in range(len(w) - 5):
            if w[i] in (0xE8, 0xE9):
                w[i + 1:i + 5] = bytes(4)
        res[name] = bytes(w)
    bad = {k: sum(a != b for a, b in zip(v, res['ITALIAN'])) for k, v in res.items() if k != 'ITALIAN'}
    if any(bad.values()):
        return False, f'CareerGameListCommon differs from the Italian exe: {bad}'
    return True, 'CareerGameListCommon identical in IT / EN / FR / DE (0x1100 B, fixups + rel32 masked): the IT read-watch holds'
