"""4.3 item (1) 7a, the moves budget (MC 26/11, internal/handoff/translist-43-study.md §9): mkth3.c's mkt_acpp_b /
mkt_acpp_s (AddCareerPoolPlayer's two deal-tail calls) and mkt_pl_s / mkt_sl_s (cseg_53EF9 / cseg_53F13) as the exe
links them (-DMKT_SITES), against the game's OWN code: AddCareerPoolPlayer and the counters' bodies copied from the
original ITALIAN.EXE, their absolute addresses relocated to the test image's stand-ins (mkthook.moves_sites' symbols).

- test_mktmoves_tails: market off -> the game's AddCareerPoolPlayer (one entry, as the original); market on and D0 a
  market club that is not the human's -> no entry, NFM2 / dseg_D6E04 / the list untouched, and the pseudo registers +
  lastLoadedExtNumber exactly as the game's own run leaves them; the human's club, a club outside the map (file < 101),
  a sale whose record carries cards / injuries (+27) -> the game's entry; 8 purchases + 8 sales with CPU clubs: 0
  entries (red twin: the market off, 16); host registers kept on the skip path.
- test_mktmoves_counters: the original body when the market is off or GAMEPLAY is ORIGINALE (D2 = ration - made, ax =
  made, ZF as its sub); market on: D2 = min(99, 352 - 16 x (7 - jobs) - entries), ax = made, ZF = (D2 == 0) - jobs 0 and
  7 (and 9 -> as 7), the room used up -> 0 (the game's own refusal); red twin: the original body with the market on
  refuses at ration = made where ours gives 99.
- test_mktmoves_reload: on a World 2026-27 cache (test_mktbin._Trade), after a purchase and a sale with the hooks, a
  reload's record with the game's override entry applied (cseg_243BD) and without it, both through mkt_h3_team, against
  the continuous cached record: the purchase's seller - skip = continuous (the entry would put back the invented
  player's +37 the game set after it); the sale's buyer - equal with the record's +27 0; with +27 set the entry is the
  one that keeps it (why the sale keeps its entry then); the shipped TMW5 records' +27 / +33..+37 all 0 (the rule's
  premise)."""
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sm_run_blob as B  # noqa: E402
import test_mktbin as M  # noqa: E402

MV = {k: B.MKT_SWEEP_EXT[k] for k in ('MKT_NFM2', 'MKT_NEWN', 'MKT_JOBS', 'MKT_LLEXT', 'MKT_PLX', 'MKT_SLX',
      'MKT_PLY', 'MKT_SLY', 'MKT_GMW', 'MKT_D2', 'MKT_ACPPB_PREV', 'MKT_ACPPS_PREV', 'MKT_PL_BODY', 'MKT_SL_BODY',
      'MKT_CFMP')}                                       # (sm_run_blob's stand-ins: every MKT_SITES image needs them)
assert MV['MKT_D2'] == B.MKT_SWEEP_EXT['MKT_REGS'] + 8
E0048 = 0xF4F4                                          # (AddCareerPoolPlayer's dseg_E0048: the entry's +3 byte)
ROOTS = ['mkt_acpp_b', 'mkt_acpp_s', 'mkt_pl_s', 'mkt_sl_s', 'mkt_unration']
CFMP_N = 352


def _orig():
    """the original exe's AddCareerPoolPlayer and the two counters' bodies, each relocated to the image: {name: bytes}"""
    import mkthook
    import sacups
    from lepatch import LEPatch
    p = LEPatch(os.path.join(M.ORIG, 'ITALIAN.EXE'))
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    mv = mkthook.moves_sites(p)
    D0 = r['D7'] - 28
    A = lambda k: B.LOADER_AT + MV[k]
    to = {mv['nfm2']: A('MKT_NFM2'), mv['newn']: A('MKT_NEWN'), mv['llext']: A('MKT_LLEXT'), mv['cfmp']: A('MKT_CFMP'),
          mv['Y'][0]: A('MKT_PLY'), mv['Y'][1]: A('MKT_SLY')}
    for i in range(60):                                 # (the pseudo registers D0 .. A6 -> MKT_REGS; D7+2 too)
        to[D0 + i] = B.LOADER_AT + B.MKT_SWEEP_EXT['MKT_REGS'] + i
    out = {}
    t = mkthook.h2_site(p)['target']
    e = re.compile(rb'\xc6\x05.{4}\xff\xc3', re.S).search(d1, t, t + 0x120).end()
    for name, a, b in (('acpp', t, e), ('pl', mv['pl'] + 6, mv['pl'] + 26), ('sl', mv['sl'] + 6, mv['sl'] + 26)):
        code = bytearray(d1[a:b])
        assert code[-1] == 0xC3, (name, code.hex())
        for s in mkthook.fixups_over(p, 1, a, b - a - 3):
            tobj, toff = p.target(1, s)
            assert tobj == 2, (name, hex(s), tobj)
            if toff not in to:                          # (dseg_E0048, AddCareerPoolPlayer's only other variable)
                assert name == 'acpp' and d1[s - 1] == 0xA0, (name, hex(s), hex(toff))
                to[toff] = B.LOADER_AT + E0048
            struct.pack_into('<I', code, s - a, to[toff])
        out[name] = bytes(code)
    return out


def _image(gm=False):
    import test_mktbin
    ext = dict(test_mktbin.SITE_EXT, MKT_ACPP=M.H2_ACPP, MKT_D0=M.H2_D0, **MV)
    if not gm:
        ext.pop('MKT_GMW')
    img, syms, end = B.loader_image(('-DMKT_SITES',) + (('-DMKT_GM',) if gm else ()), B.ROOTS + ROOTS, ext)
    assert end <= M.H2_ACPP, hex(end)
    img = bytearray(img) + bytes(0x18000 - len(img))
    for name, at in _orig().items():
        o = {'acpp': MV['MKT_ACPPB_PREV'], 'pl': MV['MKT_PL_BODY'], 'sl': MV['MKT_SL_BODY']}[name]
        img[o:o + len(at)] = at
    return B.Host(B.market_bin(), (bytes(img), syms, end)), syms


class _St:
    """the game state AddCareerPoolPlayer touches"""
    def __init__(self, h):
        self.h = h
        self.a = lambda k: B.LOADER_AT + MV[k]
        self.regs = B.LOADER_AT + B.MKT_SWEEP_EXT['MKT_REGS']

    def get(self):
        h, a = self.h, self.a
        return (bytes(h.rd(self.regs, 60)), bytes(h.rd(a('MKT_LLEXT'), 1)), bytes(h.rd(a('MKT_NFM2'), 4)),
                bytes(h.rd(a('MKT_CFMP'), 42 * CFMP_N)))

    def put(self, s):
        h, a = self.h, self.a
        h.uc.mem_write(self.regs, s[0])
        h.uc.mem_write(a('MKT_LLEXT'), s[1])
        h.uc.mem_write(a('MKT_NFM2'), s[2])
        h.uc.mem_write(a('MKT_CFMP'), s[3])

    nfm2 = lambda self: struct.unpack('<H', self.h.rd(self.a('MKT_NFM2'), 2))[0]


def test_mktmoves_tails():
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    h, syms = _image()
    st = _St(h)
    files = M._w5_all()
    (hc, hb), (cc, cb) = M._club(files['SMW5.DAT'])[0]
    key = (hb[0] - 101) | hb[1] << 16
    human_w, cpu_w = hb[0] | hb[1] << 8, cb[0] | cb[1] << 8
    rec = h.put_str(bytes(684 * 2))
    acpp = B.LOADER_AT + MV['MKT_ACPPB_PREV']
    regs = ('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')

    def setup(d0, slot, n=5, cards=0):
        r = bytearray(684)
        r[0], r[1] = d0 & 0xFF, d0 >> 8
        for s in range(16):
            r[76 + 38 * s:114 + 38 * s] = bytes([1, 0, s + 1]) + (b'PLAYER %d' % s).ljust(22, b'\0') + bytes(13)
        r[76 + 38 * slot + 27] = cards
        h.uc.mem_write(rec, bytes(r))
        R = [0] * 15
        R[0], R[1], R[2], R[7] = 0x7FFF0000 | d0, slot, 0x1234, 0x55AA
        R[8] = rec + 38 * slot                          # (A0 = A3: the slot record - TeamFile.players)
        h.uc.mem_write(st.regs, struct.pack('<15I', *R))
        h.uc.mem_write(st.a('MKT_NFM2'), struct.pack('<HH', n, n - 2))   # (+ dseg_D6E04)
        h.uc.mem_write(st.a('MKT_LLEXT'), b'\x07')
        h.uc.mem_write(B.LOADER_AT + E0048, b'\x2c')

    def game(d0, slot, **kw):                           # (the game's own AddCareerPoolPlayer on that state)
        setup(d0, slot, **kw)
        s0 = st.get()
        h.call(acpp)
        s1 = st.get()
        st.put(s0)
        return s0, s1

    def hook(which, d0, slot, **kw):
        s0, s1 = game(d0, slot, **kw)
        for k, rg in enumerate(regs):
            h.reg(rg, 0x01010000 * (k + 1))
        h.call(syms['mkt_acpp_' + which])
        s2 = st.get()
        assert s2[2] != s0[2] or all(h.reg(rg) == 0x01010000 * (k + 1) for k, rg in enumerate(regs)), \
            (which, 'host registers on the skip path')    # (the game's own run uses them as scratch: its code's convention)
        return s0, s1, s2

    out = []
    s0, s1, s2 = hook('b', cpu_w, 3)                    # (the market off: the game's entry, exactly)
    assert s2 == s1 and st.nfm2() == 6, 'market off: not the game\'s AddCareerPoolPlayer'
    assert s1[3][42 * 5:42 * 5 + 4] == struct.pack('<HBB', cpu_w, 3, 0x2c), s1[3][42 * 5:42 * 5 + 4].hex()
    r, x = h.start({k: v for k, v in files.items() if k != 'src'}, key=key)
    assert r == 0 and x, B.MKT_ERR.get(r, r)
    for which in ('b', 's'):
        s0, s1, s2 = hook(which, cpu_w, 3)
        assert s1[2] != s0[2] and s2[2] == s0[2] and s2[3] == s0[3], (which, 'a CPU club: an entry written')
        assert s2[0] == s1[0] and s2[1] == s1[1] == b'\xff', (which, 'the pseudo registers / lastLoadedExtNumber',
                                                              s1[0].hex(), s2[0].hex())
    out.append('CPU club: no entry, registers + lastLoadedExtNumber = the game\'s run')
    for which, d0, kw, what in (('b', human_w, {}, 'the human\'s club'), ('s', human_w, {}, 'the human\'s club'),
                                ('b', 20 | 3 << 8, {}, 'a club outside the map'), ('s', 20 | 3 << 8, {}, 'outside the map'),
                                ('s', cpu_w, {'cards': 0x21}, 'a sale with +27 set')):
        s0, s1, s2 = hook(which, d0, 3, **kw)
        assert s2 == s1 and s1[2] != s0[2], (which, what, 'not the game\'s entry')
    s0, s1, s2 = hook('b', cpu_w, 3, cards=0x21)
    assert s2[2] == s0[2], 'a purchase: +27 is not the rule there'
    out.append('the human\'s club / outside the map / a sale with +27: the game\'s entry')
    for on in (True, False):                            # 8 purchases + 8 sales with CPU clubs
        if not on:
            h.call(syms['mkt_stop'])
        setup(cpu_w, 0, n=40)
        for k in range(16):
            R = list(struct.unpack('<15I', h.rd(st.regs, 60)))
            R[0], R[1], R[8] = 0x7FFF0000 | cpu_w, k % 16, rec + 38 * (k % 16)
            h.uc.mem_write(st.regs, struct.pack('<15I', *R))
            h.call(syms['mkt_acpp_' + 'bs'[k & 1]])
        assert st.nfm2() == (40 if on else 56), (on, st.nfm2())
    out.append('8 + 8 deals with CPU clubs: 0 entries (market off, the red twin: 16)')
    return True, '; '.join(out)


def test_mktmoves_counters():
    out = []
    for gm in (False, True):
        h, syms = _image(gm)
        st = _St(h)
        w16 = lambda k, v: h.uc.mem_write(st.a(k), struct.pack('<H', v & 0xFFFF))

        def run(which, ctx, X, Y, jobs, n, gmw=0, un=1):
            h.uc.mem_write(syms['mkt_ctx'], struct.pack('<I', ctx))
            h.uc.mem_write(syms['mkt_unration'], bytes([un]))
            w16('MKT_PLX' if which == 'pl' else 'MKT_SLX', X)
            w16('MKT_PLY' if which == 'pl' else 'MKT_SLY', Y)
            w16('MKT_JOBS', jobs)
            w16('MKT_NFM2', n)
            if gm:
                w16('MKT_GMW', gmw)
            h.uc.mem_write(st.a('MKT_D2'), struct.pack('<I', 0xABCD0000))
            h.reg('eax', 0x77770000)
            h.call(syms['mkt_' + which + '_s'])
            d2 = struct.unpack('<I', h.rd(st.a('MKT_D2'), 4))[0]
            return d2 & 0xFFFF, h.reg('eax'), bool(h.reg('eflags') & 0x40), d2 >> 16

        for which in ('pl', 'sl'):
            for X, Y in ((6, 2), (6, 6)):               # (the original: the market off, or GAMEPLAY ORIGINALE)
                orig = ((X - Y) & 0xFFFF, 0x77770000 | Y, X == Y, 0xABCD)
                assert run(which, 0, X, Y, 3, 100) == orig, (which, 'off', run(which, 0, X, Y, 3, 100))
                if gm:
                    assert run(which, 0x500000, X, Y, 3, 100, gmw=1) == orig, (which, 'ORIGINALE')
                assert run(which, 0x500000, X, Y, 3, 100, un=0) == orig, (which, 'market on, mkt_unration 0')
            for jobs, n, want in ((0, 0, 99), (0, 230, 10), (0, 240, 0), (0, 300, 0), (7, 300, 52), (7, 352, 0),
                                  (7, 253, 99), (9, 300, 52), (3, 200, 88)):
                got = run(which, 0x500000, 6, 6, jobs, n)
                assert got == (want, 0x77770000 | 6, want == 0, 0xABCD), (which, jobs, n, want, got)
            assert run(which, 0x500000, 6, 6, 0, 0)[0] != (6 - 6), 'red twin: the original refuses here'
            assert run(which, 0x500000, 6, 6, 0, 0, un=0)[:3] == (0, 0x77770000 | 6, True), \
                'the 7th deal (ration 6, made 6) with the market on, mkt_unration 0: refused as the original'
        h2_, syms2 = _image(gm)
        assert h2_.rd(syms2['mkt_unration'], 1) == b'\x01', 'mkt_unration not 1 by default (Davide 26/11)'
        out.append(('GM' if gm else 'no GM') + ': off / ORIGINALE / mkt_unration 0 = the game\'s body, the 7th deal refused; '
                   'mkt_unration 1 (default) = min(99, room) jobs 0/7/9')
    return True, '; '.join(out) + '; red twin: ration = made -> the original 0, ours 99'


def test_mktmoves_reload():
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import glob
    n = bad = 0
    for f in glob.glob(os.path.join(M.W5DATA, 'TMW5.*')):
        d = open(f, 'rb').read()
        for t in range((len(d) - 2) // 684):
            for s in range(16):
                r = d[2 + 684 * t + 76 + 38 * s:2 + 684 * t + 114 + 38 * s]
                if r[3]:
                    n += 1
                    bad += bool(r[27] or any(r[33:38]))
    assert n > 1000 and bad == 0, ('the shipped records\' +27 / +33..+37', n, bad)
    out = [f'{n} shipped records: +27 / +33..+37 all 0']
    for cards in (0, 0x21):
        T = M._Trade()
        T.start()
        k = next(kk for kk in range(2, len(T.recs)) if T.get(kk)[76 + 3])
        xs = 0
        kb = next(i for i in range(2, len(T.recs)) if i != k and len(T.squad(T.recs[i])) < 30)
        ys = next(s for s in range(16) if T.hp()[s] != T.NONE)
        if cards:
            r = bytearray(T.slot(ys))
            r[27] = cards
            T.h.uc.mem_write(T.pct + 76 + 38 * ys, bytes(r))
        at = T.addr[k] + 76 + 38 * xs                   # (cseg_56615: the invented player; its entry, then +37 9Bh and
        g = bytearray(T.h.rd(at, 38))                   #  +26 bits 0-2 cleared - the game's order)
        g[26] |= 4
        g[33:37] = bytes(4)
        g[3:25] = b'INVENTED N1'.ljust(22, b'\0')
        g[26] &= 0xE0
        entry_b = bytes(g)
        live = bytearray(g)
        live[37] = 0x9B
        live[26] &= 0xF8
        assert T.buy(k, xs, repl=bytes(live))[2] == (1, 1)
        assert T.sale(ys, kb) == (1, 0)
        b = T.pk[0]
        entry_s = bytes(T.h.rd(T.addr[kb] + 76 + 38 * b, 38))
        res = {}
        for name, kk, s, ent in (('seller', k, xs, entry_b), ('buyer', kb, b, entry_s)):
            sh = bytes(T.ship(T.recs[kk]))
            a = bytearray(sh)
            a[76 + 38 * s:114 + 38 * s] = ent
            with_e, skip, cont = T.oracle(kk, bytes(a)), T.oracle(kk, sh), T.oracle(kk, T.get(kk))
            res[name] = (with_e == skip, skip == cont, with_e == cont,
                         [i - 76 - 38 * s for i in range(684) if with_e[i] != skip[i]])
        if not cards:
            assert res['seller'][1] and not res['seller'][2] and res['seller'][3] == [37], ('the purchase', res['seller'])
            assert res['buyer'][0] and res['buyer'][1], ('the sale, +27 0', res['buyer'])
            out.append('purchase: skip = continuous (the entry puts +37 back to 0); sale +27 0: entry = skip = continuous')
        else:
            assert not res['buyer'][0] and res['buyer'][2] and res['buyer'][3] == [27], ('the sale, +27 set', res['buyer'])
            out.append('sale +27 set: only the entry keeps it (the hook keeps the entry)')
    return True, '; '.join(out)


def _readers():
    """the game's two other readers of the list, copied from ITALIAN.EXE: cseg_5353F (this season's entries whose stamp
    +3 lies in [D6, D7] -> the team cache) and cseg_8C64C (the first D7 entries -> the team cache); their absolute
    references (the pseudo registers, numForeignMarketPlayers2, dseg_D6E04, careerForeignMarketPlayers, g_gameType,
    selTeamsPtr, g_numSelectedTeams) -> {name: offset into a 128-B variables block}; returns ({name: code}, var map)"""
    import mkthook
    import sacups
    from lepatch import LEPatch
    p = LEPatch(os.path.join(M.ORIG, 'ITALIAN.EXE'))
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    mv = mkthook.moves_sites(p)
    D0, D2, D7 = r['D7'] - 28, r['D7'] - 20, r['D7']
    pk = lambda a: re.escape(struct.pack('<I', a))
    gate = rb'\x66\x83\x3d(.{4})\x04\x0f\x85....'          # (cmp g_gameType, GAME_TYPE_CAREER; jnz @@out)
    at = {'5353F': re.compile(gate + rb'\x66\xa1' + pk(mv['newn']) + rb'\x66\xa3' + pk(D2), re.S),
          '8C64C': re.compile(gate + rb'\x66\x83\x2d' + pk(D7) + rb'\x01', re.S)}
    var = {'regs': 0, 'nfm2': 64, 'newn': 66, 'gt': 68, 'selp': 72, 'nsel': 76}
    out, gt = {}, set()
    for name, rx in at.items():
        m = [x for x in rx.finditer(d1)]
        assert len(m) == 1, (name, len(m))
        a = m[0].start()
        gt.add(struct.unpack('<I', m[0].group(1))[0])
        b = re.compile(rb'\x66\xff\x0d.{4}(?:\x0f\x89....|\x79.)\xc3', re.S).search(d1, a).end()
        code = bytearray(d1[a:b])
        refs = []
        for s in mkthook.fixups_over(p, 1, a, b - a - 3):
            tobj, toff = p.target(1, s)
            assert tobj == 2, (name, hex(s))
            refs.append((s - a, toff))
        out[name] = (code, refs)
    assert len(gt) == 1, gt
    return out, {'D0': D0, 'nfm2': mv['nfm2'], 'newn': mv['newn'], 'cfmp': mv['cfmp'], 'gt': gt.pop()}, var


def test_mktmoves_readers():
    """MC 26/11 (2): cseg_5353F + cseg_8C64C (the game's own code) after a market sweep, the list with the market clubs'
    deal entries dropped (the hooks) vs left in: dropped -> every market club's cached record = the post-sweep one
    (the human's club, in the list in both runs, gets its entries alike); red twin, entries in -> the buyer's swept
    slot is put back to the deal's record (the sweep undone)"""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    code, sym, var = _readers()
    T = M._Trade()
    T.start()
    h = T.h
    n = len(T.recs)
    vb = h.put_str(bytes(128))
    cf = h.put_str(bytes(42 * CFMP_N))
    sel_p = {}                                          # (g_numSelectedTeams .. selTeamsPtr: two separate words; the
    fn = {}                                             #  selTeamsPtr dword read by `mov eax, [selTeamsPtr]`)
    for name, (c, refs) in code.items():
        c = bytearray(c)
        for o, toff in refs:
            if sym['D0'] <= toff < sym['D0'] + 60:
                v = vb + var['regs'] + toff - sym['D0']
            elif toff == sym['cfmp']:
                v = cf
            elif toff in (sym['nfm2'], sym['newn'], sym['gt']):
                v = vb + var[{sym['nfm2']: 'nfm2', sym['newn']: 'newn', sym['gt']: 'gt'}[toff]]
            else:                                       # (selTeamsPtr / g_numSelectedTeams: by the instruction)
                assert c[o - 1] == 0xA1, (name, hex(o), c[o - 3:o].hex())     # (mov eax / mov ax, [moffs])
                k = 'nsel' if c[o - 2] == 0x66 else 'selp'
                sel_p.setdefault(k, toff)
                assert sel_p[k] == toff, (k, hex(toff))
                v = vb + var[k]
            struct.pack_into('<I', c, o, v)
        fn[name] = h.put_str(bytes(c))
    assert set(sel_p) == {'selp', 'nsel'}, sel_p
    h.uc.mem_write(vb + var['gt'], struct.pack('<H', 4))
    h.uc.mem_write(vb + var['selp'], struct.pack('<I', T.addr[0]))
    h.uc.mem_write(vb + var['nsel'], struct.pack('<H', n))
    # the deals (as test_mktmoves_reload): a purchase from k slot 0, a sale of our slot ys to kb
    k = next(kk for kk in range(2, n) if T.get(kk)[76 + 3])
    kb = next(i for i in range(2, n) if i != k and len(T.squad(T.recs[i])) < 30)
    kc = next(i for i in range(2, n) if i not in (k, kb) and len(T.squad(T.recs[i])) < 30)
    ys = next(s for s in range(16) if T.hp()[s] != T.NONE)
    py = T.hp()[ys]
    at = T.addr[k] + 76
    g = bytearray(h.rd(at, 38))
    g[26] |= 4
    g[33:37] = bytes(4)
    g[3:25] = b'INVENTED N1'.ljust(22, b'\0')
    g[26] &= 0xE0
    entry_b = bytes(g)
    live = bytearray(g)
    live[37] = 0x9B
    live[26] &= 0xF8
    assert T.buy(k, 0, repl=bytes(live))[2] == (1, 1)
    assert T.sale(ys, kb) == (1, 0)
    b = T.pk[0]
    entry_s = bytes(h.rd(T.addr[kb] + 76 + 38 * b, 38))
    # the market moves the sold player on (kb -> kc), then sweeps: kb's slot b is rewritten
    assert T.note(py, T.recs[kc], T.recs[kb]) == 0, 'note_move'
    it = bytearray(h.rd(T.S['mkt_item'], 8))
    it[7] = 1
    h.uc.mem_write(T.S['mkt_item'], bytes(it))
    assert h.call(T.S['mkt_h3_sweep'], 0) >= 0
    post = [bytes(T.get(i)) for i in range(n)]
    assert post[kb][76 + 38 * b:114 + 38 * b] != entry_s, 'the sweep did not rewrite the buyer\'s slot (no case)'
    ent = lambda c, s, rec, st=0x2C: struct.pack('<HBB', T.tw(T.recs[c]), s, st) + rec
    hum = [ent(0, 3, bytes(h.rd(T.addr[0] + 76 + 38 * 3, 38))), ent(0, 5, bytes(h.rd(T.addr[0] + 76 + 38 * 5, 38)))]

    def run(old, season):
        for i in range(n):
            h.uc.mem_write(T.addr[i], post[i])
        lst = old + season
        h.uc.mem_write(cf, b''.join(lst).ljust(42 * CFMP_N, b'\0'))
        h.uc.mem_write(vb + var['nfm2'], struct.pack('<HH', len(lst), len(season)))
        h.uc.mem_write(vb + var['regs'] + 28, struct.pack('<I', len(old)))   # (D7: cseg_8C623's count of older entries)
        h.call(fn['8C64C'])
        h.uc.mem_write(vb + var['regs'] + 24, struct.pack('<I', 0))          # (D6 .. D7: every stamp)
        h.uc.mem_write(vb + var['regs'] + 28, struct.pack('<I', 255))
        h.call(fn['5353F'])
        return [bytes(T.get(i)) for i in range(n)]

    drop = run([hum[0]], [hum[1]])
    keep = run([ent(kb, b, entry_s), hum[0]], [ent(k, 0, entry_b), hum[1]])
    assert all(drop[i] == post[i] for i in range(1, n)), [i for i in range(1, n) if drop[i] != post[i]]
    assert drop[0] == keep[0], 'the human\'s club: its entries differ between the runs'
    assert keep[kb][76 + 38 * b:114 + 38 * b] == entry_s != post[kb][76 + 38 * b:114 + 38 * b], 'red twin: no undo'
    assert keep[k][76:114] == entry_b, 'red twin: the seller\'s slot not put back to the entry'
    nd = sum(keep[i] != post[i] for i in range(1, n))
    return True, (f'both readers, entries dropped: the {n - 1} cached CPU records = post-sweep; red twin (entries in): '
                  f'{nd} records changed, the buyer\'s swept slot put back to the deal\'s record (the sweep undone)')
