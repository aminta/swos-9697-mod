"""4.2 position traits, piece (4) (MC 16/11, 42-trrb): a full back on the wing of his own side keeps half of the game's
out-of-position loss. tools/trrb.c (its text: the rule, the two hooks, the table) linked at obj4+swreg.TRRB_AT..TRRB_END;
notes/4.2-trrb.md.

- The table is trrb.c's TRRB_ROWS; APPROVED below is its second key: the build reads the linked rows back and REFUSES
  any table that is not exactly the approved one (check()). A new trait = a ROW_() line there + its line here, on
  MC's / Davide's ruling.
- Linked in every build that has the RUOLI row (gameplay.roles()); every path of it is behind GP_RUOLI (0 at the
  program's start: RUOLI NO), SWOS++ and the training-game word, so no test switch is needed for a release build.
- Structural OFF: TRRB_OFF=1 (a modver BUILD_SWITCH, cleared by buildrel.sh) = the exe without this module, byte-identical
  to the one before it; and in a linked exe the three hooked `call`s are the only obj1 bytes changed (structural()).
- Sites (rule 24, CONVENTIONS): `call GetPlayerPrice` in AdjustPlayerSkills and in cseg_8FA09 (the squad screen's /
  CalculateViewResult's price of a player in his slot), `call ScaleSkill` in AdjustPlayerSkills' skills loop. Found by
  the exe's own bytes; each must still be the original call (a later hook chains with lepatch.call_target)."""
import os
import re
import struct

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'trrb.c')
POS = {'G': 0, 'RB': 1, 'LB': 2, 'D': 3, 'RW': 4, 'LW': 5, 'M': 6, 'A': 7}
SK_ALL = 0x7F                                   # bit 6 passing, shooting, heading, tackling (8), control, speed, bit 0 finishing
# (file position, slot family, skill mask, % of the loss kept): the rows 4.2 ships (Davide 15/11 final scope, MC 16/11)
APPROVED = (
    ('RB', 'RW', SK_ALL, 50),
    ('LB', 'LW', SK_ALL, 50),
)
ST, ROW = 8, 4                                  # the band: 8 B of state, then the rows (trrb.c ST_* / TAB / ROW)
ROOTS = ['trrb_band', 'TRRB_TAB', 'trrb_gpp_hook', 'trrb_ss_hook', 'trrb_price']
LABELS = {}
GPP_PAT = (rb'\xff\x35(....)\x8b\x35\1\x8a\x46\x66\xa2(....)\x66\x81\x25\2\xe0\x00\x66\xc1\x2d\2\x05\x0f\xb7\x05\2'
           rb'\xbb\x23\x00\x00\x00\xf7\xe3')
SS_PAT = (rb'\x66\xa1....\x66\xa3....\x81\x3d........\x74\x0c\x66\xa1....\x66\xa3....\x66\xa1....\x66\xf7\x25....'
          rb'\x66\xa3')                         # (ScaleSkill @@get_team_app, as difficulty.find)


def on():
    """Linked: every build with the RUOLI row, unless TRRB_OFF=1 (the structural-OFF build)."""
    import gameplay
    return bool(gameplay.on() and gameplay.roles()) and os.environ.get('TRRB_OFF') != '1'


def page_end():
    import swreg
    return -(-swreg.TRRB_END // 0x1000) * 0x1000


def rows(tab):
    """the table's rows [(pos, fam, mask, keep)] up to its end mark (a row with position 0)"""
    out = []
    for k in range(0, len(tab) - ROW + 1, ROW):
        r = tuple(tab[k:k + ROW])
        if not r[0]:
            return out
        out.append(r)
    raise ValueError('trrb: the table has no end mark (a row of zeros)')


def check(tab):
    """REFUSES a table that is not the approved one: raises ValueError naming the row."""
    name = {v: k for k, v in POS.items()}
    want = [(POS[p], POS[f], m, k) for p, f, m, k in APPROVED]
    got = rows(tab)
    show = lambda r: (f'({name.get(r[0], r[0])} in a {name.get(r[1], r[1])} slot, skill mask {r[2]:#04x}, '
                      f'{r[3]} % of the loss kept)')
    for r in got:
        if r not in want:
            raise ValueError(f'trrb: BUILD REFUSED - the table (tools/trrb.c TRRB_ROWS) has a row that is not approved: '
                             f'{show(r)}. Approved rows (trrb.APPROVED): {", ".join(show(w) for w in want)}. '
                             'A new row needs MC\'s / Davide\'s ruling and its line in trrb.APPROVED.')
    if got != want:
        raise ValueError(f'trrb: BUILD REFUSED - the table (tools/trrb.c TRRB_ROWS) is not the approved one: it has '
                         f'{", ".join(show(r) for r in got) or "no row"}; approved (trrb.APPROVED, in this order): '
                         f'{", ".join(show(w) for w in want)}.')
    for p, f, m, k in want:
        assert 1 <= p <= 7 and 1 <= f <= 7 and p != f and 0 < m <= SK_ALL and 0 <= k < 100, ('trrb.APPROVED', p, f, m, k)
    return got


def _calls(d, lo, hi):
    """[(site, target)] of the E8 calls in d whose target is in lo..hi"""
    out = []
    for m in re.finditer(rb'\xe8', d):
        o = m.start()
        if o + 5 <= len(d):
            t = o + 5 + struct.unpack_from('<i', d, o + 1)[0]
            if lo <= t <= hi:
                out.append((o, t))
    return out


def sites(p):
    """The game's routines, the three call sites (obj1 offsets) and its symbols, from the original exe's own bytes."""
    d = p.le.obj_bytes(1)
    m = list(re.finditer(GPP_PAT, d, re.S))
    assert len(m) == 1, ('trrb: GetPlayerPrice', [hex(x.start()) for x in m])
    gpp = m[0].start()
    c = [o for o, _ in _calls(d, gpp, gpp)]
    assert len(c) == 2, ('trrb: GetPlayerPrice\'s callers', [hex(x) for x in c])
    m = list(re.finditer(SS_PAT, d, re.S))
    assert len(m) == 1, ('trrb: ScaleSkill', [hex(x.start()) for x in m])
    sc = _calls(d, m[0].start() - 0x60, m[0].start())
    assert len(sc) == 1 and c[0] < sc[0][0] < c[0] + 0x400, ('trrb: ScaleSkill\'s call', sc)
    t = lambda o: p.target(1, o)
    a1 = t(gpp + 2)
    assert a1[0] == 2 and t(gpp + 0x10) == (2, a1[1] - 0x24), 'trrb: A1 / D0'
    d0 = (2, a1[1] - 0x24)
    assert d[gpp + 0x38:gpp + 0x3a] == b'\xc7\x05' and d[gpp + 0xaa:gpp + 0xac] == b'\xc7\x05' and \
        d[gpp + 0x10a:gpp + 0x10c] == b'\xc7\x05', 'trrb: GetPlayerPrice\'s tables'
    sym = dict(D0=d0, SPQ=t(gpp + 0x3e), TACT=t(gpp + 0xb0), Q2Q=t(gpp + 0x110))
    assert t(gpp + 0x3a) == (2, d0[1] + 4 * 13) and t(gpp + 0xac) == (2, d0[1] + 4 * 11) and \
        t(gpp + 0x10c) == (2, d0[1] + 4 * 12), 'trrb: A5 / A3 / A4'
    assert all(sym[k][0] == 2 for k in ('SPQ', 'TACT', 'Q2Q')), sym
    assert d[c[0] + 5:c[0] + 7] == b'\x8f\x05' and t(c[0] + 7) == (2, d0[1] + 4 * 14), 'trrb: AdjustPlayerSkills\' call'
    assert d[c[1] + 5:c[1] + 7] == b'\x8f\x05' and t(c[1] + 7) == (2, d0[1] + 4 * 6), 'trrb: cseg_8FA09\'s call'
    adj = {x for _, x in _calls(d, c[0] - 0x100, c[0])}          # AdjustPlayerSkills, cseg_8FA09: the routines' starts
    sqf = {x for _, x in _calls(d, c[1] - 0x200, c[1])}          # (the host test runs them)
    pct = [o + 5 + struct.unpack_from('<i', d, o + 1)[0] for o in range(c[0] + 5, sc[0][0])
           if d[o] == 0xE8 and d[o + 5:o + 7] == b'\x8f\x05']    # (call GetPlayerPricePercentageChange / pop A6)
    assert len(adj) == 1 and len(sqf) == 1 and len(pct) == 1, ('trrb: AdjustPlayerSkills / cseg_8FA09 / percentage', adj, sqf, pct)
    ss0 = m[0].start()
    sym.update(FRIENDLY=t(pct[0] + 2), T1APP=t(ss0 + 2), T2APP=t(ss0 + 26), TOPTEAM=t(ss0 + 18))
    return dict(GPP=gpp, SS=sc[0][1], APS=c[0], SQD=c[1], SSC=sc[0][0], ADJ=adj.pop(), SQF=sqf.pop()), sym


def table_of(obj):
    """the table's bytes in a compiled trrb.c object (the host test's bad-row case reads it without an exe)"""
    import cobj
    secs = cobj._elf(obj)
    symtab = next(s for s in secs if s['type'] == 2)
    strtab = secs[symtab['link']]
    for k in range(symtab['size'] // 16):
        name, value, size, info, other, shndx = struct.unpack_from('<IIIBBH', obj, symtab['offset'] + 16 * k)
        a = strtab['offset'] + name
        if obj[a:obj.index(b'\0', a)] == b'TRRB_TAB':
            s = secs[shndx]
            return obj[s['offset'] + value:s['offset'] + s['size']]
    raise ValueError('trrb: no TRRB_TAB in the object')


FLAGS = ['-Oz', '-fomit-frame-pointer', '-fno-zero-initialized-in-bss']


def externs(p, s, sym):
    """trrb.c's externs: the game's D0 (REGS), its tables, the two routines; the three gates (sym gets them too)."""
    import gameplay
    import controls
    import gkinj
    import difficulty
    trg = difficulty.SYMS.get('TRG') or gkinj.find(p)['TRG']
    spp = difficulty.SYMS.get('SWOSPP') or controls.locate(p)['SWOSPP']
    sym.update(SWOSPP=tuple(spp), TRG=tuple(trg), GP_RUOLI=gameplay.gp_ruoli())
    ext = {k: sym[k] for k in ('SPQ', 'TACT', 'Q2Q', 'SWOSPP', 'TRG', 'GP_RUOLI')}
    ext.update(REGS=sym['D0'], GPP=(1, s['GPP']), SS=(1, s['SS']))
    return ext


def xrow():
    """TRRB_XROW="pos,fam,mask,keep" (names or numbers): one more row compiled into the table - only to show that the
    build refuses it (a BUILD_SWITCH; tools/hosttest test_trrb's bad-row case)."""
    v = os.environ.get('TRRB_XROW')
    if not v:
        return []
    a = [x.strip() for x in v.split(',')]
    assert len(a) == 4, ('TRRB_XROW', v)
    n = [POS[x] if x in POS else int(x, 0) for x in a]
    return ['-DTRRB_XROW="\\t.byte %d, %d, %d, %d\\n"' % tuple(n)]


def patch(p):
    """trrb.c at obj4+TRRB_AT, the three calls. Returns the band's end (None: not linked)."""
    LABELS.clear()
    if not on():
        return None
    import cobj
    import swreg
    s, sym = sites(p)
    d = p.le.obj_bytes(1)
    for k in ('APS', 'SQD', 'SSC'):                 # (rule 24: the first hook on these sites - the original calls)
        assert bytes(p.get(1, s[k], 5)) == d[s[k]:s[k] + 5] and not p.rel_target(1, s[k] + 1), \
            f'trrb: the call at obj1+{s[k]:#x} ({k}) is already hooked: chain with lepatch.call_target'
    assert p.le.obj(4).npages * 0x1000 >= page_end(), 'trrb: obj4 pages (patch.py)'
    assert not any(p.get(4, swreg.TRRB_AT, swreg.TRRB_END - swreg.TRRB_AT)), 'trrb: obj4+TRRB_AT not free'
    ext = externs(p, s, sym)
    obj = cobj.compile_c(SRC, FLAGS + xrow(), sections=True)
    check(table_of(obj))                            # (REFUSES a table that is not the approved one, before anything is written)
    syms, end, bss = cobj.link(p, obj, swreg.TRRB_AT, (4, 0), externs=ext, limit=swreg.TRRB_END, text_obj=4, roots=ROOTS)
    assert not bss, ('trrb.c: no .bss', bss)
    assert syms['trrb_band'] == (4, swreg.TRRB_AT) and syms['TRRB_TAB'] == (4, swreg.TRRB_AT + ST), \
        ('trrb: the band starts with its state + table', syms['trrb_band'])
    tab = bytes(p.get(4, swreg.TRRB_AT + ST, syms['trrb_gpp_hook'][1] - swreg.TRRB_AT - ST))
    got = check(tab)                                # (the linked bytes too)
    assert len(tab) == ROW * (len(got) + 1), ('trrb: the table\'s size', len(tab))
    p.branch(1, s['APS'], 0xE8, *syms['trrb_gpp_hook'])
    p.branch(1, s['SQD'], 0xE8, *syms['trrb_gpp_hook'])
    p.branch(1, s['SSC'], 0xE8, *syms['trrb_ss_hook'])
    LABELS.update(syms)
    LABELS.update({'X.' + k: v for k, v in sym.items()})
    LABELS.update({'S.' + k: (1, v) for k, v in s.items()})      # (hosttest: the sites, the game's routines and symbols)
    LABELS['@end'] = (4, end)
    print(f'exe: trrb (position traits 4: {len(got)} approved rows, RB / LB half out-of-position loss): obj4+'
          f'{swreg.TRRB_AT:#x}..{end:#x} ({end - swreg.TRRB_AT} of {swreg.TRRB_END - swreg.TRRB_AT:#x} B, '
          f'{swreg.TRRB_END - end} B left); calls obj1+{s["APS"]:#x} / +{s["SQD"]:#x} (GetPlayerPrice) -> trrb_gpp_hook, '
          f'obj1+{s["SSC"]:#x} (ScaleSkill) -> trrb_ss_hook')
    return end


def structural(orig1, new1, s):
    """obj1 of an exe WITHOUT trrb (orig1) v the same build WITH it (new1), both unrelocated: the only bytes that differ
    are the rel32s of the three calls (zero in the file: self-relative fixups); with them put back = orig1. Returns the
    list of offsets that differ elsewhere (empty = structural OFF holds)."""
    cover = set()
    for k in ('APS', 'SQD', 'SSC'):
        assert orig1[s[k]] == new1[s[k]] == 0xE8, (k, hex(s[k]))
        cover.update(range(s[k] + 1, s[k] + 5))
    n = min(len(orig1), len(new1))
    return [i for i in range(n) if orig1[i] != new1[i] and i not in cover] + ([n] if len(orig1) != len(new1) else [])
