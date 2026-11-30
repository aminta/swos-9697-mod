"""4.3 CPU market, the SALE / removal sites on the REAL game code (MC 21/11, round 3 part 2): the original ITALIAN.EXE
relocated into the Unicorn Host (tools/hosttest/emu.py relocate) beside the hooks' image linked as the exe links it
(-DMKT_SITES: the pseudo registers, careerTeam, selTeamNumber, the team cache = the relocated game's own variables) and
MARKET.BIN. The game's own cseg_56129 (a sale) and cseg_52588 (the pre-match trim) run with the hooks patched in at the
mod's sites (mkthook.trade_sites: pick, SALE, removal). What stands in for the game:
- careerTeam / the team cache / currentMatchPlayers / careerNumPlayers / the season's wage charges (dseg_D6CA2, a
  divisor in a bought player's wage) / the deal's variables (teamOffering, offerAmount, dseg_17A6CE..D4,
  numExtraPlayersWanted): written by the test (a World 2026-27 career,
  test_mktbin._Trade's data); the team cache = selTeamsPtr -> the 22 clubs' records, so GetTeamPointer finds the buyer
  in FindTeamInCache and never reaches SearchTeamInTmdFile / LoadTeamFile (asserted: no int 21h / int 31h / int 3 is
  executed in the game's code);
- the removal site's previous target (in the mod xleft's xl_rm, chained): `mov ax, selTeamNumber; ret`, the 6-byte
  instruction the call replaces (the original exe has no xleft);
- nothing else: every routine the two run (GetPlayer, GetTeamPointer, cseg_546DF and its callees, AddCareerPoolPlayer,
  cseg_52EA6 and its callees, cseg_3A110 / cseg_3A2CE) is the game's code."""
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))
import test_mktbin as M  # noqa: E402

B = M.B
EXE_AT = 0x06000000                     # (obj1 here, obj2 after it: inside the driver's heap range, unused by Host)
CACHE_AT = 0x05000000                   # (the team cache's records: selTeamsPtr -> here)
RM_PREV = 0xF3B0                        # (MKT_SWEEP_EXT's MKT_RM_PREV slot in the image tail: the stand-in)
MARKET_CODE = ((B.LOADER_AT, B.LOADER_AT + 0x10000), (B.ALLOC_AT, B.ALLOC_AT + B.ALLOC_CAP))


def _pk(a):
    return re.escape(struct.pack('<I', a))


def _one(pat, d, what):
    m = [x for x in re.finditer(pat, d, re.S)]
    assert len(m) == 1, (what, len(m))
    return m[0]


def _game(lang='ITALIAN'):
    """the original exe's addresses the test needs (obj1 / obj2 offsets, found by their code as the mod's site finders
    do): {name: offset}, plus the relocated images"""
    import mkthook
    import sacups
    import careerworld
    import emu
    from lepatch import LEPatch
    exe = os.path.join(M.ORIG, lang + '.EXE')
    p = LEPatch(exe)
    d1 = bytes(p.le.obj_bytes(1))
    r = sacups.regs(d1)
    tr = mkthook.trade_sites(p)
    D0 = tr['D0']
    A0 = r['A0']
    g = dict(tr, A0=A0, D1=D0 + 4, D2=D0 + 8, D3=D0 + 12, D4=D0 + 16, D5=D0 + 20, D6=D0 + 24, D7=D0 + 28,
             A2=A0 + 8, A3=A0 + 12, A6=A0 + 24, sel=mkthook.job_sites(p)['sel'])
    hs = careerworld.sel_sites(p, A0 - 32)
    g.update(selptr=hs['selptr'], ctn=hs['ctn'])
    v = _one(rb'\xe8(.{4})\x75\x01\xc3\xcc\xe8.{4}\xe8.{4}\xcc', d1, 'VerifyTeamLoaded')   # (call FindTeamInCache)
    ftic = v.start() + 5 + struct.unpack('<i', v.group(1))[0]
    # FindTeamInCache (mkthook.sweep_sites' match): `mov ax, currentTeamNumber; cmp [D0], ax; jnz; mov A0, offset
    # currentTeam; ...; mov ax, word careerTeam; ...; mov ax, selTeamNumber; ...; mov ax, g_numSelectedTeams; mov [D1], ax`
    m = re.compile(rb'\x66\xa1' + _pk(g['ctn']) + rb'\x66\x39\x05.{4}\x75.\xc7\x05' + _pk(A0) + rb'(.{4})'
                   rb'.{0,40}?\x66\xa1(.{4})\x66\x39\x05' + _pk(D0) + rb'.{0,12}?\x66\xa1' + _pk(g['sel']) +
                   rb'.{0,40}?\x66\xa1(.{4})\x66\xa3' + _pk(D0 + 4), re.S).match(d1, ftic)
    assert m, ('FindTeamInCache', hex(ftic), d1[ftic:ftic + 96].hex())
    g['curt'], g['ct'], g['nsel'] = (struct.unpack('<I', m.group(i))[0] for i in (1, 2, 3))
    # cseg_3A110: `cmp A0, offset careerTeam; jnz; mov A2, offset currentMatchPlayers; mov ax, careerNumPlayers`
    v = {m.groups() for m in re.finditer(rb'\x81\x3d' + _pk(A0) + _pk(g['ct']) + rb'\x75.\xc7\x05' + _pk(A0 + 8) +
                                       rb'(.{4})\x66\xa1(.{4})', d1, re.S)}   # (7 counting routines: one pair)
    assert len(v) == 1, ('cseg_3A110 currentMatchPlayers / careerNumPlayers', v)
    g['cmp'], g['cnp'] = (struct.unpack('<I', x)[0] for x in v.pop())
    # cseg_52EA6's tail `call cseg_639F9; sub careerNumPlayers, 1; ret`; cseg_639F9 looks the slot up in
    # trainingMatchSavedPlayers (int 3 when absent): `mov A6, offset trainingMatchSavedPlayers; mov ax, careerNumPlayers`
    m = _one(rb'\xe8(.{4})\x66\x83\x2d' + _pk(g['cnp']) + rb'\x01\xc3', d1[tr['rm']:tr['rm'] + 0x500],
             'cseg_52EA6 tail')
    f9 = tr['rm'] + m.start() + 5 + struct.unpack('<i', m.group(1))[0]
    m = _one(rb'\xc7\x05' + _pk(A0 + 24) + rb'(.{4})\x66\xa1' + _pk(g['cnp']), d1[f9:f9 + 0x100], 'cseg_639F9')
    g['tmsp'] = struct.unpack('<I', m.group(1))[0]
    # cseg_52588: `mov ax, isNationalSelector; or ax, ax; jnz @@out; mov ax, g_trainingGame; or ax, ax; jz; shl D1, 1`
    m = _one(rb'\x66\xa1(.{4})\x66\x0b\xc0\x0f\x85.{4}\x66\xa1(.{4})\x66\x0b\xc0\x74.\x66\xd1\x25' + _pk(D0 + 4), d1,
             'cseg_52588 entry')
    g['trim'], g['nat'], g['train'] = m.start(), struct.unpack('<I', m.group(1))[0], struct.unpack('<I', m.group(2))[0]
    # cseg_56129: the SALE site's function - its `push D1; mov ax, D0; mov D6, ax` (trade_sites' entry match)
    m = [x.start() for x in re.finditer(rb'\xff\x35' + _pk(D0 + 4) + rb'\x66\xa1' + _pk(D0) + rb'\x66\xa3' + _pk(D0 + 24),
                                        d1[tr['sale'] - 0x260:tr['sale']], re.S)]
    assert len(m) == 1, ('cseg_56129 entry', m)
    g['s56129'] = tr['sale'] - 0x260 + m[0]
    ds = mkthook.deal_sites(p)                  # (MC 21/11: the deals' one call each, offerAmount, dseg_17A6CE)
    g.update(ds, sold_target=tr['sold'] + 5 + struct.unpack_from('<i', d1, tr['sold'] + 1)[0])
    # cseg_55F53's legs: `mov ax, teamOffering; mov [D0], ax; mov ax, [slot var]; mov [D1], ax; call` - the part-exchange
    # variables dseg_17A6D2 / 17A6D4 (its BUY legs), numExtraPlayersWanted (`mov ax, it; or ax, ax; jns`)
    f = ds['sale_fn']
    legs = [(struct.unpack('<I', m.group(1))[0], struct.unpack('<I', m.group(2))[0])
            for m in re.finditer(rb'\x66\xa1(.{4})\x66\xa3' + _pk(D0) + rb'\x66\xa1(.{4})\x66\xa3' + _pk(D0 + 4) + rb'\xe8',
                                 d1[f:f + 0x240], re.S)]
    assert len({t for t, _ in legs}) == 1, ('cseg_55F53 teamOffering', legs)
    g['toff'] = legs[0][0]
    vs = [v for _, v in legs]                   # (code order: 17A6D2 (BUY), 17A6CE (SALE), 17A6CE, 17A6D4, ...)
    assert vs[1] == ds['main'] and vs[0] != ds['main'], ('cseg_55F53 legs', [hex(v) for v in vs])
    g['px1'] = vs[0]
    g['px2'] = next(v for v in vs if v not in (vs[0], ds['main']))
    m = _one(rb'\x66\xa1(.{4})\x66\x0b\xc0\x79', d1[f:f + 0x240], 'cseg_55F53 numExtraPlayersWanted')
    g['nx'] = struct.unpack('<I', m.group(1))[0]
    # cseg_5E345 (a bought player's wage): `movzx ebx, dseg_D6CA2; div ebx` - the season's wage charges (ffp.py), 0 in a
    # bare image: the test writes a season's count
    v = {struct.unpack('<I', m.group(1))[0] for m in re.finditer(rb'\xbb\x60\x00\x00\x00\xf7\xe3\xa3' + _pk(D0) +
                                                               rb'\xa1' + _pk(D0) + rb'\x0f\xb7\x1d(.{4})\xf7\xf3', d1, re.S)}
    assert len(v) == 1, ('cseg_5E345 dseg_D6CA2', v)
    g['charges'] = v.pop()
    b1 = EXE_AT
    b2 = (b1 + p.le.obj(1).vsize + 0xFFFF) & ~0xFFFF
    o1, o2, _ = emu.relocate(exe, b1, b2)
    return g, b1, b2, bytes(o1), bytes(o2)


class _Site(M._Trade):
    """test_mktbin._Trade's career (World 2026-27 at club old, the same 22 clubs), here in the relocated game's memory:
    the hooks' image linked with -DMKT_SITES on the game's real addresses"""

    def __init__(self, lang='ITALIAN', rm_hook=True, defines=()):
        M._Trade.__init__(self)                 # (its data; its host image replaced below)
        g, b1, b2, o1, o2 = _game(lang)
        self.g, self.b1, self.b2 = g, b1, b2
        self.lang = lang
        R = lambda o: b2 + o - B.LOADER_AT      # (an obj2 offset -> its image offset: the externs' unit)
        ext = dict(M.SITE_EXT, MKT_ACPP=M.H2_ACPP, MKT_D0=R(g['D0']), MKT_REGS=R(g['D0']), MKT_CT=R(g['ct']),
                   MKT_SEL=R(g['sel']), MKT_SELP=R(g['selptr']), MKT_NSEL=R(g['nsel']), MKT_CURN=R(g['ctn']),
                   MKT_CURT=R(g['curt']), MKT_A0=R(g['A0']), MKT_GETPLAYER=b1 + g['getplayer'] - B.LOADER_AT,
                   MKT_SALE_PREV=b1 + g['rm'] - B.LOADER_AT, MKT_RM_PREV=RM_PREV,
                   MKT_SOLD_PREV=b1 + g['sold_target'] - B.LOADER_AT, MKT_OFFER=R(g['offer']), MKT_MAIN=R(g['main']),
                   MKT_DEALS_PREV=b1 + g['sale_fn'] - B.LOADER_AT, MKT_DEALB_PREV=b1 + g['buy_fn'] - B.LOADER_AT)
        img, syms, end = B.loader_image(('-DMKT_SITES', *defines), B.ROOTS + ['mkt_pick_s', 'mkt_sale_s', 'mkt_rm_s', 'mkt_sold',
                                                                      'mkt_deal_s', 'mkt_deal_b', 'mkt_hpid', 'mkt_opt_row',
                                                                      'mkt_opt_tog', 'mkt_age_load', 'mkt_age_new', 'mkt_name_tog', 'mkt_h3_sweep_w1'], ext)
        img = bytearray(img)
        img[RM_PREV:RM_PREV + 7] = b'\x66\xa1' + struct.pack('<I', b2 + g['sel']) + b'\xc3'   # (mov ax, selTeamNumber; ret)
        import mkthook
        self.O = mkthook.ctx_off(*self.FIELDS, 'gat', 'dslot', 'dfee')
        self.h = h = B.Host(B.market_bin(), (bytes(img), syms, end))
        for k, v in self.files.items():
            h.dos_files['DATA\\' + k.upper()] = bytes(v)
        self.S = syms
        h.uc.mem_write(B.LOADER_AT + B.TMPL_AT, self.tmpl)
        h.uc.mem_write(b1, o1)
        h.uc.mem_write(b2, o2)
        A = lambda o: b2 + o
        self.A = A
        self.pct = A(g['ct'])
        n = len(self.recs)
        self.addr = [CACHE_AT + 684 * k for k in range(n)]
        h.uc.mem_write(A(g['selptr']), struct.pack('<I', CACHE_AT))
        h.uc.mem_write(A(g['nsel']), struct.pack('<H', n))
        h.uc.mem_write(A(g['ctn']), struct.pack('<H', 0xFFFF))
        for k in ('nat', 'train'):
            h.uc.mem_write(A(g[k]), b'\0\0')
        h.uc.mem_write(A(g['charges']), struct.pack('<H', 34))     # (a season's wage charges: a 34-match league)
        # the hooks patched in at the mod's sites (mkthook.h3_patch's branches)
        call = lambda at, fn, n=5: h.uc.mem_write(b1 + at, b'\xe8' + struct.pack('<i', fn - (b1 + at + 5)) + b'\x90' * (n - 5))
        call(g['pick'], syms['mkt_pick_s'])
        call(g['sale'], syms['mkt_sale_s'])
        if rm_hook:                             # (False: the red twin of the removal site - the game's code alone)
            call(g['rm'], syms['mkt_rm_s'], 6)
        call(g['sold'], syms['mkt_sold'])
        call(g['sale_call'], syms['mkt_deal_s'])
        call(g['buy_call'], syms['mkt_deal_b'])
        self.ints = []                          # (DOS / DPMI calls made from the game's code: none is stubbed - a FAIL;
        for k in ('_dos', '_dpmi'):             #  an int 3 is Host's AssertionError)
            def wrap(f=getattr(h, k), k=k):
                eip = h.reg('eip')
                if b1 <= eip < b2:
                    self.ints.append((k, eip - b1))
                return f()
            setattr(h, k, wrap)

    def start(self):
        h, S = self.h, self.S
        for k, c in enumerate(self.recs):
            h.uc.mem_write(self.addr[k], self.ship(c))
        self.set_ct(self.careerteam(self.old))
        h.uc.mem_write(self.A(self.g['sel']), bytes(self.otw))
        h.uc.mem_write(S['mkt_seed_force'], struct.pack('<I', 0x5EED4321))
        h.uc.mem_write(S['mkt_profile'], b'\x00')
        h.call(S['mkt_new_in'], 5, self.pct)
        self.x = h.u32(S['mkt_ctx'])
        assert self.x and self.human() == self.old + 1, (B.MKT_ERR.get(h.u32(S['mkt_err'])), self.x and self.human())
        return self

    # --- the game's state -------------------------------------------------------------------------------------------
    def set_ct(self, ct, order=None):
        """careerTeam = ct; currentMatchPlayers = order (default its occupied slots in order), careerNumPlayers = their
        count"""
        A, g = self.A, self.g
        self.h.uc.mem_write(self.pct, bytes(ct))
        occ = [s for s in range(32) if ct[76 + 38 * s + 3]] if order is None else list(order)
        self.h.uc.mem_write(A(g['cmp']), bytes(occ).ljust(32, b'\xff'))
        self.h.uc.mem_write(A(g['tmsp']), bytes(occ).ljust(32, b'\xff'))   # (trainingMatchSavedPlayers: the same)
        self.h.uc.mem_write(A(g['cnp']), struct.pack('<H', len(occ)))

    def cmp(self):
        return list(self.h.rd(self.A(self.g['cmp']), 32))

    def cnp(self):
        return struct.unpack('<H', self.h.rd(self.A(self.g['cnp']), 2))[0]

    def reg16(self, k):
        return struct.unpack('<H', self.h.rd(self.A(self.g[k]), 2))[0]

    def run(self, fn, at_hooks, **regs):
        """the game's function at obj1 offset fn with its pseudo registers (D0=.., A0=..) set; at_hooks = {obj1 offset:
        callback(self)} run when the code reaches it. Returns the callbacks' records"""
        from unicorn import UC_HOOK_CODE
        h, b1 = self.h, self.b1
        for k, v in regs.items():
            h.uc.mem_write(self.A(self.g[k]), struct.pack('<I', v))
        seen = []
        hk = [h.uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, d, f=f: seen.append(f(self)), begin=b1 + o, end=b1 + o)
              for o, f in at_hooks.items()]
        try:
            h.call(b1 + fn)
        finally:
            for k in hk:
                h.uc.hook_del(k)
        return seen


def _counting(T, copies):
    """Unicorn counts every read of each copy (684 B at each address) made by the market's code (the hooks' image and
    MARKET.BIN; the game's own reads not counted): (start, stop)"""
    from unicorn import UC_HOOK_MEM_READ
    reads = {a: 0 for a in copies}

    def rd(uc, access, addr, size, value, data):
        eip = T.h.reg('eip')
        if any(lo <= eip < hi for lo, hi in MARKET_CODE):
            for a in reads:
                if a <= addr < a + 684:
                    reads[a] += 1
    return reads, lambda: T.h.uc.hook_add(UC_HOOK_MEM_READ, rd)


def _sale_vec(T, current, order=None):
    """the human sells a shipped outfield player ys (a pid in hpid) to CPU club kb with the game's own cseg_56129 and
    D0 = kb's team word, D1 = ys. kb cached twice: current = True its second copy is currentTeam (currentTeamNumber =
    kb: FindTeamInCache returns it first), else a second entry at the end of the team cache (FindTeamInCache returns the
    first). Records D6 / D1 / A3 at the pick site, the hook's gpick / gslot / gat right after it, D6 / D1 at the SALE
    site; the slots of each copy before / after. Returns (facts, failed checks)"""
    h, g = T.h, T.g
    if order is not None:
        T.set_ct(T.ct(), order)
    hp, P = T.hp(), T.pls()
    ys = next(s for s in range(16) if hp[s] != T.NONE and P[hp[s]][6] in (1, 2, 3))
    me = hp[ys]
    kb = next(i for i in range(2, len(T.recs)) if len(T.squad(T.recs[i])) < 30 and not T.who(T.recs[i])[None])
    tw = T.tw(T.recs[kb])
    n = len(T.recs)
    if current:
        second = T.A(g['curt'])
        h.uc.mem_write(second, T.get(kb))
        h.uc.mem_write(T.A(g['ctn']), struct.pack('<H', tw))
        wrote, stale = second, T.addr[kb]
    else:
        second = CACHE_AT + 684 * n
        h.uc.mem_write(second, T.get(kb))
        h.uc.mem_write(T.A(g['nsel']), struct.pack('<H', n + 1))
        wrote, stale = T.addr[kb], second
    before = {a: h.rd(a, 684) for a in (wrote, stale)}
    ct0, cnp0 = bytes(h.rd(T.pct, 1292)), T.cnp()
    cnt0 = {k: T.cnt(k) for k in ('hgone', 'hgmiss', 'hgslot', 'hsell', 'trrc')}
    O = T.O
    reads, arm = _counting(T, (wrote, stale))
    pick = lambda t: dict(D6=t.reg16('D6'), D1=t.reg16('D1'), A3=t.h.u32(t.A(g['A3'])))
    after_pick = lambda t: dict(gpick=t.cnt('gpick'), gslot=t.cnt('gslot'), gat=t.cnt('gat') & 0xFFFFFFFF,
                                gpid=t.cnt('gpid') & 0xFFFFFFFF)
    sale = lambda t: dict(D6=t.reg16('D6'), D1=t.reg16('D1'))
    hk = arm()
    try:
        seen = T.run(g['s56129'], {g['pick']: pick, g['pick'] + 5: after_pick, g['sale']: sale}, D0=tw, D1=ys)
    finally:
        h.uc.hook_del(hk)
        h.uc.mem_write(T.A(g['nsel']), struct.pack('<H', n))
        h.uc.mem_write(T.A(g['ctn']), struct.pack('<H', 0xFFFF))
    bad = []
    if T.ints:
        bad.append(f'an interrupt in the game code: {[(i, hex(e)) for i, e in T.ints]}')
        return {}, bad
    if len(seen) != 3:
        bad.append(f'sites reached {len(seen)} of 3: {seen}')
        return {}, bad
    pk, ap, sl = seen
    after = {a: h.rd(a, 684) for a in (wrote, stale)}
    ch = {a: [s for s in range(16) if before[a][76 + 38 * s:114 + 38 * s] != after[a][76 + 38 * s:114 + 38 * s]]
          for a in (wrote, stale)}
    y = ct0[76 + 38 * ys:114 + 38 * ys]
    f = dict(ys=ys, me=me, kb=kb, tw=tw, pick=pk, after_pick=ap, sale=sl, changed=ch[wrote], stale_changed=ch[stale],
             reads={'written': reads[wrote], 'stale': reads[stale]}, current=current)
    if pk['D6'] != tw or sl['D6'] != tw:
        bad.append(f'(a) D6 {pk["D6"]:#x} at the pick, {sl["D6"]:#x} at the SALE site; the buyer {tw:#x}')
    if sl['D1'] != ys:
        bad.append(f'the SALE site D1 {sl["D1"]} != our slot {ys}')
    if ch[wrote] != [pk['D1']] or pk['A3'] != wrote + 38 * pk['D1']:
        bad.append(f'(b) slots changed {ch[wrote]}, D1 at the pick {pk["D1"]}, A3 {pk["A3"]:#x} (copy {wrote:#x})')
    nr = after[wrote][76 + 38 * pk['D1']:114 + 38 * pk['D1']]
    if not M._Trade.key(nr) == M._Trade.key(y):
        bad.append('(b) the slot picked does not hold our player now')
    if (ap['gpick'], ap['gslot'] & 0xFF, ap['gat']) != (tw + 1, pk['D1'], wrote + 76 + 38 * pk['D1']):
        bad.append(f'the hook after the pick: gpick {ap["gpick"]:#x} gslot {ap["gslot"]:#x} gat {ap["gat"]:#x}')
    if ch[stale]:
        bad.append(f'the stale copy written: slots {ch[stale]}')
    if reads[stale] or not reads[wrote]:
        bad.append(f'item 3: market reads, written copy {reads[wrote]}, stale copy {reads[stale]}')
    d = {k: T.cnt(k) - v for k, v in cnt0.items()}
    if d != {'hgone': 1, 'hgmiss': 0, 'hgslot': 0, 'hsell': 1, 'trrc': 0}:
        bad.append(f'counters {d}')
    P = T.pls()
    if P[me][4] != T.recs[kb]:
        bad.append(f'our player {me} at club {P[me][4]}, not the buyer {T.recs[kb]}')
    if ap['gpid'] in P and P[ap['gpid']][4] >= 0:
        bad.append(f'the overwritten player {ap["gpid"]} still at club {P[ap["gpid"]][4]}')
    ct1 = h.rd(T.pct, 1292)
    if T.cnp() != cnp0 - 1 or any(ct1[76 + 38 * s:114 + 38 * s].count(0) == 38 for s in range(32) if s != ys and ct0[76 + 38 * s + 3]):
        bad.append(f'careerTeam after the removal: careerNumPlayers {cnp0} -> {T.cnp()}')
    f['gone'] = [s for s in range(32) if ct0[76 + 38 * s + 3] and M._Trade.key(ct0[76 + 38 * s:114 + 38 * s]) not in
                 {M._Trade.key(ct1[76 + 38 * t:114 + 38 * t]) for t in range(32) if ct1[76 + 38 * t + 3]}]
    if f['gone'] != [ys]:
        bad.append(f'careerTeam: players gone {f["gone"]}, want [{ys}]')
    return f, bad


def test_mktsite_sale():
    """MC 21/11 part 2 (a) (b) + item 3 on the game's own cseg_56129 (see the module's docstring for what stands in):
    (a) D6 = the buyer's team word at the pick site and at the SALE site; (b) D1 at the pick = the one slot of the
    buyer's record the game overwrites (its record before / after), A3 = that record, and the hook's gslot / gat = it;
    our player in that slot; the overwritten player noted gone (hgone +1, hgslot +0), ours at the buyer in SmWorld,
    careerTeam's slot removed by the game's cseg_52EA6. Item 3: the buyer cached twice, the market's code reads only
    the copy the game wrote (0 reads of the other), with the game writing currentTeam or the first cache entry (there
    with the line-up reversed). (The assert's own red twin, -DMKT_RED_PICK, cannot be linked -DMKT_SITES - mkth3.c's
    #error, never in an exe: test_mktbin_sale_stale runs it on the host image)
    The written copy's read count is the compiler's, not a rule: 131 before 66ceb5e, 18 since (mkt_same / mkt_sr_file
    noinline). MC 21/11 point 2, proven on 3fa0132 with both attributes removed (nothing else changed, same input):
    131 / stale 0 in both cases again; with them 18 / stale 0. Only 'stale 0' and 'written > 0' are asserted."""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for current in (True, False):
        T = _Site().start()
        ct = T.ct()
        f, bad = _sale_vec(T, current, None if current else [s for s in range(32) if ct[76 + 38 * s + 3]][::-1])
        assert not bad, ('real cseg_56129', current, bad)
        out.append(f'{"currentTeam" if current else "cache entry (line-up reversed)"} written: D6 {f["pick"]["D6"]:#06x} = buyer at pick + '
                   f'SALE, D1 {f["pick"]["D1"]} = the one slot changed, market reads {f["reads"]["written"]} / stale 0')
    return True, '; '.join(out)


def _trim_vec(T, with_pid, order=None):
    """the game's cseg_52588 (ShowPlayMatchMenu's pre-match trim; D0 = 0, D1 = 5: no player added afterwards) on careerTeam
    with one outfield player marked positionAndFace bit 1 (with_pid: a shipped player with his pid in hpid, else a
    trialist the game made: no pid) and the others not. Returns (facts, failed checks)"""
    h, g = T.h, T.g
    ct = T.ct()
    hp, P = T.hp(), T.pls()
    if with_pid:
        s1 = max(s for s in range(16) if hp[s] != T.NONE and P[hp[s]][6] in (1, 2, 3))
        pid1 = hp[s1]
    else:                                       # (the last player freed first - _Trade.free, the hooks' C: careerTeam
        T.free(max(s for s in range(32) if ct[76 + 38 * s + 3]))     #  stays at its 30 - then the trialist made there)
        ct = T.ct()
        s1 = next(s for s in range(32) if not ct[76 + 38 * s + 3])
        r = bytearray(ct[76 + 38 * 5:114 + 38 * 5])
        r[3:25] = b'NOBODY TRIALIST'.ljust(22, b'\0')
        r[26] = (r[26] & 0x1F) | 2 << 5 if not r[26] >> 5 else r[26]
        ct[76 + 38 * s1:114 + 38 * s1] = r
        pid1 = None
    ct[76 + 38 * s1 + 26] |= 2
    T.set_ct(ct, order)
    ct0, cnp0, cmp0 = bytes(ct), T.cnp(), T.cmp()
    W0 = T.pls()
    c0 = {k: T.cnt(k) for k in ('hsell', 'trrc')}
    rm = lambda t: dict(D1=t.reg16('D1'), cnp=t.cnp())
    seen = T.run(g['trim'], {g['rm']: rm}, D0=0, D1=5, A0=T.pct)
    bad = []
    if T.ints:
        return {}, [f'an interrupt in the game code: {[(i, hex(e)) for i, e in T.ints]}']
    ct1 = h.rd(T.pct, 1292)
    keys1 = {M._Trade.key(ct1[76 + 38 * t:114 + 38 * t]) for t in range(32) if ct1[76 + 38 * t + 3]}
    gone = [s for s in range(32) if ct0[76 + 38 * s + 3] and M._Trade.key(ct0[76 + 38 * s:114 + 38 * s]) not in keys1]
    marked = [s for s in range(32) if ct0[76 + 38 * s + 3] and ct0[76 + 38 * s + 26] & 2]
    W1 = T.pls()
    moved = {p: (W0[p][4], W1[p][4]) for p in W0 if p in W1 and W0[p][4] != W1[p][4]}
    f = dict(s1=s1, pid1=pid1, rm=seen, gone=gone, marked=marked, moved=moved, cnp=(cnp0, T.cnp()),
             hsell=T.cnt('hsell') - c0['hsell'], cmp0=cmp0[:cnp0])
    if gone != [s1] or [x['D1'] for x in seen] != [s1]:
        bad.append(f'removed {gone}, cseg_52EA6 entries D1 {[x["D1"] for x in seen]}, the marked player slot {s1}')
    if with_pid and (moved != {pid1: (T.old, -1)} or f['hsell'] != 1):
        bad.append(f'with a pid: SmWorld moves {moved}, hsell +{f["hsell"]} (want {pid1} -> SM_FA, +1)')
    if not with_pid and (moved or f['hsell']):
        bad.append(f'no pid: SmWorld moves {moved}, hsell +{f["hsell"]} (want none)')
    if T.cnt('trrc') != c0['trrc']:
        bad.append(f'trrc {T.cnt("trrc")}')
    hp1 = T.hp()
    if hp1[s1] != T.NONE:
        bad.append(f'hpid[{s1}] still {hp1[s1]}')
    return f, bad


def test_mktsite_trim():
    """MC 21/11 part 2 (c): the game's own cseg_52588 (pre-match trim, see the module's docstring for what stands in)
    on careerTeam with one outfield player with positionAndFace bit 1 and the rest without: it removes exactly the
    marked one (cseg_52EA6 entered once, D1 = his slot), the others stay; our removal site (mkt_rm_s on cseg_52EA6's
    first instruction) notes him SM_FA when he has a pid (hsell +1, SmWorld old -> -1) and nothing when he has none (a
    trialist the game made); his hpid cleared. Also with the line-up (currentMatchPlayers / trainingMatchSavedPlayers)
    reversed: cseg_52EA6's D1 is the slot either way (the record it marks "*ERR* " is the one our hook read)"""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for with_pid, rev in ((True, False), (False, False), (True, True)):
        T = _Site().start()
        ct = T.ct()
        f, bad = _trim_vec(T, with_pid, [s for s in range(32) if ct[76 + 38 * s + 3]][::-1] if rev else None)
        assert not bad, ('real cseg_52588', with_pid, rev, bad, f)
        out.append(f'{"a shipped player (pid)" if with_pid else "a trialist (no pid)"} marked, slot {f["s1"]}'
                   f'{" (line-up reversed)" if rev else ""}: removed alone (careerNumPlayers {f["cnp"][0]} -> '
                   f'{f["cnp"][1]}), {"noted SM_FA" if with_pid else "nothing noted"}')
    return True, '; '.join(out)


def _deal_vec(T, kind, fee=1234, stub=True):
    """MC 21/11 on the game's own deal function, called through its stub as the patched call does:
    'sale' - cseg_55F53 through mkt_deal_s (OffersCommon's call): CPU club kb buys our Y (our slot ys = [dseg_17A6CE])
    giving its C ([17A6D2]) at kb's slot ys - the main player's slot number (the old ambiguity) - and D ([17A6D4]);
    'buy' - cseg_592D5 through mkt_deal_b (PlayerOffersOnSelect12's call): we buy kb's X (its slot ys = [17A6CE])
    giving our A ([17A6D2]) at our slot ys - the same number - and B ([17A6D4]).
    numExtraPlayersWanted -1, offerAmount = fee. Records the direction state at the deal's entry and every engine
    sm_note_move (pid, to, price, from_seen). stub False: the twin - the deal function called directly (the direction
    byte never set). Returns (facts, failed checks)"""
    h, g, S = T.h, T.g, T.S
    hp, P = T.hp(), T.pls()
    ct = T.ct()
    ours = [s for s in range(16) if hp[s] != T.NONE and P[hp[s]][6] in (1, 2, 3)]
    for kb in range(2, len(T.recs)):
        c = T.recs[kb]
        t, w = T.get(kb), T.who(c)
        if w[None] or len(T.squad(c)) > 26:
            continue
        theirs = [s for s in range(16) if t[76 + 38 * s + 3] and T.key(t[76 + 38 * s:114 + 38 * s]) in w]
        ys = next((s for s in ours if s in theirs), None)
        if ys is None:
            continue
        if kind == 'sale':                      # (D at another position than Y: cseg_56129 writes Y over a buyer's
            yp = ct[76 + 38 * ys + 26] >> 5     #  same-position player - over D himself, the game would sell Y back)
            ds = next((s for s in theirs if s != ys and t[76 + 38 * s + 26] >> 5 != yp), None)
        else:
            ds = next((s for s in ours if s != ys), None)
        if ds is not None:
            break
    else:
        raise AssertionError('no club with a player at one of our slots')
    pid = lambda s: w[T.key(t[76 + 38 * s:114 + 38 * s])]
    hc = T.old
    if kind == 'sale':
        want = [(pid(ys), hc, 0, c), (hp[ys], c, fee, hc), (pid(ds), hc, 0, c)]   # (C, Y, D)
        wcash, fn, dirn = (-fee, fee), g['sale_fn'], M.MKT_DSALE
    else:
        want = [(pid(ys), hc, fee, c), (hp[ys], c, 0, hc), (hp[ds], c, 0, hc)]   # (X, A, B)
        wcash, fn, dirn = (fee, -fee), g['buy_fn'], M.MKT_DBUY
    if not stub:
        stub = T.b1 + fn
    tw = T.tw(c)
    W = lambda k, v: h.uc.mem_write(T.A(g[k]), struct.pack('<H', v & 0xFFFF))
    W('toff', tw), W('main', ys), W('px1', ys), W('px2', ds), W('nx', -1), W('offer', fee)
    cash0 = (T.cash(c), T.cash(hc))
    n0 = {k: T.cnt(k) for k in ('hdir0', 'trrc', 'hbuy', 'hsell')}
    nm = h.u32(h.u32(T.x) + 8 + 2 * M.NSZ + 4 * 5)       # (the engine's sm_note_move: its calls recorded)
    from unicorn import UC_HOOK_CODE
    notes, entry = [], []

    def on_nm(uc, a, sz, d):
        notes.append(struct.unpack('<Iiii', h.rd(h.reg('esp') + 8, 16)))
    hk = [h.uc.hook_add(UC_HOOK_CODE, on_nm, begin=nm, end=nm),
          h.uc.hook_add(UC_HOOK_CODE, lambda uc, a, sz, d: entry.append((T.cnt('ddir'), T.cnt('dslot'), T.cnt('dfee'))),
                        begin=T.b1 + fn, end=T.b1 + fn)]
    try:
        h.call(stub if stub is not True else (S['mkt_deal_s'] if kind == 'sale' else S['mkt_deal_b']))
    finally:
        for k in hk:
            h.uc.hook_del(k)
    if T.ints:
        return {}, [f'a DOS / DPMI call in the game code: {[(i, hex(e)) for i, e in T.ints]}']
    f = dict(kb=kb, ys=ys, entry=entry, notes=notes, cash=(T.cash(c) - cash0[0], T.cash(hc) - cash0[1]),
             d={k: T.cnt(k) - v for k, v in n0.items()}, ddir=T.cnt('ddir'))
    bad = []
    if entry != [(dirn, ys, fee)]:
        bad.append(f'at the deal\'s entry (ddir, dslot, dfee) {entry}, want [({dirn}, {ys}, {fee})]')
    if notes != want:
        bad.append(f'sm_note_move calls {notes}, want {want}')
    if f['cash'] != wcash:
        bad.append(f'cash moved {f["cash"]} (club {c}, human {hc}), want {wcash}')
    wd = {'hdir0': 0, 'trrc': 0, 'hbuy': 2, 'hsell': 1} if kind == 'sale' else {'hdir0': 0, 'trrc': 0, 'hbuy': 1, 'hsell': 2}
    if f['d'] != wd or f['ddir']:
        bad.append(f'counters {f["d"]}, ddir after {f["ddir"]:#x}')
    return f, bad


def test_mktsite_deal():
    """MC 21/11 (the deal's direction) on the game's own deal functions, through their stubs (the patched calls; the BUY
    legs through mkt_sold at cseg_56379's tail - the game's cseg_56615 after it -, the SALE legs through mkt_pick_s /
    mkt_sale_s / mkt_rm_s): cseg_55F53 - a CPU club buys our Y giving its C (at Y's slot number) and D; cseg_592D5 - we
    buy X giving our A (at X's slot number) and B. At the deal's entry the hook has set the direction, [dseg_17A6CE]
    and offerAmount; the engine gets exactly three notes in the game's order, offerAmount only on the main player's
    (Y / X), 0 on the part-exchange players', the right club pays it, hdir0 +0, and the direction is clear after the
    return. Twin: the deal function called without its stub (the direction byte not set) - every leg 0, the vector
    FAILs and hdir0 counts the three legs. The sites (OffersCommon / PlayerOffersOnSelect12's one call,
    offerAmount and dseg_17A6CE with their fixups) on all 8 original exes (mkthook.deal_sites' asserts)"""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    res = {}
    for kind in ('sale', 'buy'):
        T = _Site().start()
        f, bad = _deal_vec(T, kind)
        assert not bad, ('real deal', kind, bad, f)
        res[kind] = f
    twin = []
    for kind in ('sale', 'buy'):               # (the twin: the direction byte never set - the deal called directly)
        T = _Site().start()
        f, bad = _deal_vec(T, kind, stub=False)
        assert bad and f['d']['hdir0'] == 3, ('twin with no direction passes', kind, bad, f.get('d'))
        twin.append(f'{kind}: hdir0 +{f["d"]["hdir0"]}, {bad[0]}')
    import mkthook
    from lepatch import LEPatch
    out = []
    for d in ('', 'gog'):
        for lang in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
            s = mkthook.deal_sites(LEPatch(os.path.join(M.ORIG, d, lang + '.EXE')))
            out.append(f'{(d + " ") if d else ""}{lang[:2]} {s["sale_call"]:#x}/{s["buy_call"]:#x}')
    return True, (f'cseg_55F53, C at Y\'s slot {res["sale"]["ys"]}: entry (MKT_DSALE, {res["sale"]["ys"]}, 1234), notes C 0 / '
                  f'Y 1234 / D 0, buyer -1234, human +1234; cseg_592D5, A at X\'s slot {res["buy"]["ys"]}: entry (MKT_DBUY, '
                  f'{res["buy"]["ys"]}, 1234), notes X 1234 / A 0 / B 0, seller +1234, human -1234; direction clear after '
                  f'both; sites (sale / buy call) ' + ', '.join(out) + '; twin (no direction set) FAILs: ' + ' | '.join(twin))


def _keeper_vec(T, nkeep, with_pid):
    """MC 21/11 (1): cseg_52588's keeper branch on the game's own code. careerTeam made nkeep keepers (other players'
    position byte moved between keeper and defender, positionAndFace bit 1 cleared on everyone), one keeper marked bit 1
    (with_pid: a shipped keeper with his pid in hpid, else a trialist keeper the game made, in the last player's slot).
    3 keepers (cseg_3A110 counts > 2): he is removed, SM_FA if he has a pid, nothing for a trialist, hpid cleared;
    2 keepers: nothing removed, nothing noted. Returns (facts, failed checks)"""
    h, g = T.h, T.g
    hp, P = T.hp(), T.pls()
    ct = T.ct()
    if not with_pid:
        last = max(s for s in range(32) if ct[76 + 38 * s + 3])
        T.free(last)
        ct = T.ct()
        r = bytearray(ct[76:114])
        r[3:25] = b'NOBODY TRIALIST'.ljust(22, b'\0')
        r[26] &= 0x1F
        ct[76 + 38 * last:114 + 38 * last] = r
    occ = [s for s in range(32) if ct[76 + 38 * s + 3]]
    pos = lambda s: ct[76 + 38 * s + 26] >> 5
    for s in occ:
        ct[76 + 38 * s + 26] &= 0xFD
    if with_pid:
        mk = max(s for s in occ if pos(s) == 0 and hp[s] != T.NONE)
    else:
        mk = last
    keep = [mk] + [s for s in occ if pos(s) == 0 and s != mk]
    out_ = [s for s in occ if pos(s) != 0]
    while len(keep) > nkeep:                    # (a keeper too many: a defender now)
        s = keep.pop()
        ct[76 + 38 * s + 26] = (ct[76 + 38 * s + 26] & 0x1F) | 1 << 5
    while len(keep) < nkeep:                    # (one too few: an outfield player in goal)
        s = out_.pop()
        ct[76 + 38 * s + 26] &= 0x1F
        keep.append(s)
    ct[76 + 38 * mk + 26] |= 2
    T.set_ct(ct)
    ct0, cnp0 = bytes(ct), T.cnp()
    W0, h0, c0 = T.pls(), T.hp(), {k: T.cnt(k) for k in ('hsell', 'trrc')}
    rm = lambda t: dict(D1=t.reg16('D1'))
    seen = T.run(g['trim'], {g['rm']: rm}, D0=0, D1=5, A0=T.pct)
    if T.ints:
        return {}, [f'a DOS / DPMI call in the game code: {[(i, hex(e)) for i, e in T.ints]}']
    ct1 = h.rd(T.pct, 1292)
    keys1 = {M._Trade.key(ct1[76 + 38 * t:114 + 38 * t]) for t in range(32) if ct1[76 + 38 * t + 3]}
    gone = [s for s in occ if M._Trade.key(ct0[76 + 38 * s:114 + 38 * s]) not in keys1]
    W1, h1 = T.pls(), T.hp()
    moved = {p: (W0[p][4], W1[p][4]) for p in W0 if p in W1 and W0[p][4] != W1[p][4]}
    f = dict(mk=mk, nkeep=nkeep, pid=h0[mk] if with_pid else None, rm=[x['D1'] for x in seen], gone=gone, moved=moved,
             hsell=T.cnt('hsell') - c0['hsell'], cnp=(cnp0, T.cnp()), err=bytes(ct1[76 + 38 * mk + 3:76 + 38 * mk + 9]))
    bad = []
    if nkeep > 2:
        if gone != [mk] or f['rm'] != [mk]:
            bad.append(f'removed {gone}, cseg_52EA6 D1 {f["rm"]}, the marked keeper {mk}')
        if with_pid and (moved != {h0[mk]: (T.old, -1)} or f['hsell'] != 1):
            bad.append(f'keeper with a pid: SmWorld moves {moved}, hsell +{f["hsell"]} (want {h0[mk]} -> SM_FA, +1)')
        if not with_pid and (moved or f['hsell']):
            bad.append(f'trialist keeper: SmWorld moves {moved}, hsell +{f["hsell"]} (want none)')
        if h1[mk] != T.NONE:
            bad.append(f'hpid[{mk}] still {h1[mk]}')
    else:
        if gone or seen or moved or f['hsell'] or h1 != h0:
            bad.append(f'2 keepers: removed {gone}, cseg_52EA6 entered {f["rm"]}, moves {moved}, hsell +{f["hsell"]}, '
                       f'hpid changed {h1 != h0}')
    if T.cnt('trrc') != c0['trrc']:
        bad.append(f'trrc {T.cnt("trrc")}')
    return f, bad


def test_mktsite_keeper():
    """MC 21/11 (1): the keeper branch of the game's own cseg_52588 (pre-match trim): a keeper with positionAndFace bit 1
    among 3 keepers is removed (cseg_52EA6 entered once, D1 = his slot) - noted SM_FA when he has a pid (hsell +1),
    nothing for a trialist keeper -, his hpid cleared; among 2 keepers he stays: no removal, nothing noted, hpid as it
    was. Red twin: the removal site not patched (the game's code alone) - the keeper with a pid FAILs (not noted)"""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    out = []
    for nkeep, with_pid in ((3, True), (3, False), (2, True)):
        T = _Site().start()
        f, bad = _keeper_vec(T, nkeep, with_pid)
        assert not bad, ('real cseg_52588 keeper', nkeep, with_pid, bad, f)
        out.append(f'{nkeep} keepers, {"his pid" if with_pid else "a trialist"} (slot {f["mk"]}): '
                   + (f'removed, name now {f["err"]!r}, {"SM_FA" if with_pid else "nothing noted"}' if nkeep > 2
                      else 'kept, nothing noted'))
    R = _Site(rm_hook=False).start()
    _, bad = _keeper_vec(R, 3, True)
    assert bad, 'red twin (no removal site) passes'
    return True, '; '.join(out) + f'; red twin (removal site not patched) FAILs: {bad[0]}'


def test_mktsite_err():
    """MC 21/11 (2): the trim leaves the removed player's slot with "*ERR* " over his name, not cleared (the game's
    cseg_52EA6). After the real trim (an outfield player with his pid): the job change's reconciliation (mkt_job_begin:
    careerTeam's slots by identity), a purchase (mkt_buy: the bought player's slot by identity, a slot with no pid
    first) and hpid rebuilt (mkt_hpid) never pick the "*ERR* " slot - its hpid stays SM_PID_NONE, the removed player
    stays a free agent, no note for him; the bought player's pid lands on his own slot. Unicorn counts the market's
    reads of that slot (it is read, by identity, and never taken)"""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    from unicorn import UC_HOOK_MEM_READ
    T = _Site().start()
    f, bad = _trim_vec(T, True)
    assert not bad, ('trim', bad)
    s1, p1 = f['s1'], f['pid1']
    at = T.pct + 76 + 38 * s1
    name = T.h.rd(at + 3, 6)
    assert name == b'*ERR* ', ('the slot after the trim', name)
    reads = [0]

    def rd(uc, access, addr, size, value, data):
        eip = T.h.reg('eip')
        if at <= addr < at + 38 and any(lo <= eip < hi for lo, hi in MARKET_CODE):
            reads[0] += 1
    hk = T.h.uc.hook_add(UC_HOOK_MEM_READ, rd)
    bad, steps = [], []
    try:
        for step in ('job_begin', 'buy', 'hpid'):
            m0 = {k: T.cnt(k) for k in ('hsell', 'hbuy', 'trrc')}
            if step == 'job_begin':
                r = T.h.call(T.S['mkt_job_begin'], T.pct, T.reg16('sel'))
            elif step == 'buy':
                k, c, xs, px = M._seller16(T)
                sx, _, rv = T.buy(k, xs)
                r = rv
            else:
                r = T.h.call(T.S['mkt_hpid'], T.pct)
            hp, P = T.hp(), T.pls()
            steps.append((step, r))
            if hp[s1] != T.NONE:
                bad.append(f'{step}: hpid[{s1}] (the *ERR* slot) = {hp[s1]}')
            if P[p1][4] != -1:
                bad.append(f'{step}: the removed player {p1} at club {P[p1][4]}')
            if step == 'buy' and (hp[sx] != px or P[px][4] != T.old):
                bad.append(f'buy: the bought player {px} hpid[{sx}] = {hp[sx]}, club {P[px][4]}')
            if T.cnt('trrc') != m0['trrc']:
                bad.append(f'{step}: trrc {T.cnt("trrc")}')
    finally:
        T.h.uc.hook_del(hk)
    assert not bad, ('the *ERR* slot', bad, steps)
    return True, (f'slot {s1} "*ERR* ...": after job_begin / a purchase (bought player at slot {sx}) / hpid - never '
                  f'picked (hpid SM_PID_NONE, player {p1} free agent); market reads of it {reads[0]} (identity checks)')


def test_mktsite_sellback():
    """MC 21/11 Q1 (the game's own sell-back, recorded as it is - never fixed): on the game's cseg_55F53 through mkt_deal_s,
    CPU club kb buys our Y giving its C (another position) and D, D at Y's position and the weakest there (value 0, the
    last such slot): cseg_56129 writes Y over D, and the next leg ([dseg_17A6D4] = D's slot) buys that slot - Y - back.
    Asserts: D noted GONE exactly once (sm_note_gone) and in no club / not a free agent; the engine's sm_note_move calls
    in the game's order - C to us 0, Y to kb offerAmount, Y back to us 0; the final hpid = careerTeam as the game left it
    (each pid at the slot showing his record; Y's record at exactly one slot - in memory the game's buy-back puts him into
    the slot his sale freed, his old one, 21/11 dump: Y 2790 back at slot 1, C at slot 30 - with hpid there = Y and his
    club ours); no orphan pid (every human-club
    pid of SmWorld in exactly one slot, as before the deal); the counters hbuy +2, hsell +1, hgone +1, hgmiss / hgslot /
    hmiss / trrc / hdir0 +0"""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    from unicorn import UC_HOOK_CODE
    T = _Site().start()
    h, g, S = T.h, T.g, T.S
    fee = 1234
    hp, P = T.hp(), T.pls()
    ct = T.ct()
    ours = [s for s in range(16) if hp[s] != T.NONE and P[hp[s]][6] in (1, 2, 3)]
    pos = lambda r, s: r[76 + 38 * s + 26] >> 5
    for kb in range(2, len(T.recs)):
        c = T.recs[kb]
        t, w = bytearray(T.get(kb)), T.who(c)
        if w[None] or len(T.squad(c)) > 26:
            continue
        theirs = [s for s in range(16) if t[76 + 38 * s + 3] and T.key(t[76 + 38 * s:114 + 38 * s]) in w]
        pick = None
        for ys in ours:
            same = [s for s in theirs if pos(t, s) == pos(ct, ys)]
            other = [s for s in theirs if pos(t, s) != pos(ct, ys)]
            if same and other:
                pick = (ys, max(same), other[0])
                break
        if pick:
            break
    else:
        raise AssertionError('no club for the sell-back')
    ys, ds, cs = pick
    t[76 + 38 * ds + 32] = 0                    # (D the weakest at Y's position: cseg_56129's choice)
    h.uc.mem_write(T.addr[kb], bytes(t))
    pid = lambda s: w[T.key(t[76 + 38 * s:114 + 38 * s])]
    py, pc, pd, hc, tw = hp[ys], pid(cs), pid(ds), T.old, T.tw(c)
    Wv = lambda k, v: h.uc.mem_write(T.A(g[k]), struct.pack('<H', v & 0xFFFF))
    Wv('toff', tw), Wv('main', ys), Wv('px1', cs), Wv('px2', ds), Wv('nx', -1), Wv('offer', fee)
    orphan0 = set(T.squad(hc)) - set(hp)
    keys = ('hbuy', 'hsell', 'hgone', 'hgmiss', 'hgslot', 'hmiss', 'trrc', 'hdir0')
    n0 = {k: T.cnt(k) for k in keys}
    tab = h.u32(T.x) + 8 + 2 * M.NSZ
    nm, ng = h.u32(tab + 4 * 5), h.u32(tab + 4 * 33)
    moves, gone = [], []
    hk = [h.uc.hook_add(UC_HOOK_CODE, lambda uc, a, sz, d: moves.append(struct.unpack('<Iiii', h.rd(h.reg('esp') + 8, 16))),
                        begin=nm, end=nm),
          h.uc.hook_add(UC_HOOK_CODE, lambda uc, a, sz, d: gone.append(struct.unpack('<Ii', h.rd(h.reg('esp') + 8, 8))),
                        begin=ng, end=ng)]
    try:
        h.call(S['mkt_deal_s'])
    finally:
        for k in hk:
            h.uc.hook_del(k)
    assert not T.ints, ('a DOS / DPMI call in the game code', T.ints)
    bad = []
    t1, ct1, hp1, P1 = T.get(kb), T.ct(), T.hp(), T.pls()
    if M._Trade.key(t1[76 + 38 * ds:114 + 38 * ds]) == M._Trade.key(t[76 + 38 * ds:114 + 38 * ds]):
        bad.append('D still in his slot: the setup did not make the game sell Y back')
    if [x[0] for x in gone] != [pd] or (pd in P1 and P1[pd][4] >= -1):     # (gone: no club, not a free agent)
        bad.append(f'D ({pd}) noted gone {gone}, club after {P1.get(pd, (None,) * 5)[4]}')
    want = [(pc, hc, 0, c), (py, c, fee, hc), (py, hc, 0, c)]
    if moves != want:
        bad.append(f'sm_note_move calls {moves}, want {want} (C, Y out, Y back)')
    yk = M._Trade.key(ct[76 + 38 * ys:114 + 38 * ys])
    dump = [f'py {py}, ys {ys}, Y identity {yk[0]} {bytes(yk[1]).rstrip(bytes(1))!r}; slots with Y\'s identity '
            f'{[s for s in range(32) if ct1[76 + 38 * s + 3] and M._Trade.key(ct1[76 + 38 * s:114 + 38 * s]) == yk]}']
    for s in range(32):
        r = ct1[76 + 38 * s:114 + 38 * s]
        dump.append(f'  slot {s:2}: {r[0]:3} {bytes(r[3:25]).rstrip(bytes(1))!r:26} hpid {hp1[s]}')
    if os.environ.get('MKT_SELLBACK_DUMP'):
        with open(os.environ['MKT_SELLBACK_DUMP'], 'w') as f:
            f.write('\n'.join(dump) + '\n')
    ys2 = [s for s in range(32) if ct1[76 + 38 * s + 3] and M._Trade.key(ct1[76 + 38 * s:114 + 38 * s]) == yk]
    if len(ys2) != 1 or hp1[ys2[0]] != py or P1[py][4] != hc or any(hp1[s] == py for s in range(32) if s not in ys2):
        bad.append(f'Y: slots showing him {ys2}, hpid there {[hp1[s] for s in ys2]}, slots with his pid '
                   f'{[s for s in range(32) if hp1[s] == py]}, club {P1[py][4]} (want {hc})')
    for s in range(32):                         # (every pid at the slot that shows his record)
        p = hp1[s]
        if p == T.NONE:
            continue
        r = T.rec_of(p) or T.grec(p)
        if not ct1[76 + 38 * s + 3] or not r or M._Trade.key(r) != M._Trade.key(ct1[76 + 38 * s:114 + 38 * s]) \
                or P1[p][4] != hc:
            bad.append(f'hpid[{s}] = {p}: not the slot\'s player (club {P1[p][4]})')
    pids = [p for p in hp1 if p != T.NONE]
    if len(pids) != len(set(pids)) or set(T.squad(hc)) - set(hp1) != orphan0:
        bad.append(f'orphan / duplicate pids: {sorted(set(T.squad(hc)) - set(hp1) - orphan0)}, dup '
                   f'{len(pids) - len(set(pids))}')
    d = {k: T.cnt(k) - v for k, v in n0.items()}
    if d != {'hbuy': 2, 'hsell': 1, 'hgone': 1, 'hgmiss': 0, 'hgslot': 0, 'hmiss': 0, 'trrc': 0, 'hdir0': 0}:
        bad.append(f'counters {d}')
    assert not bad, ('the sell-back', bad)
    return True, (f'kb {c}: Y (our slot {ys}) written over D (its slot {ds}) and bought back into slot {ys2[0]}; D gone once; '
                  f'notes C 0 / Y {fee} out / Y 0 back; hpid = careerTeam, no orphan; hbuy +2 hsell +1 hgone +1')


def test_mktsite_age():
    """4.3 the age on screen (backlog-43 row 22, Davide 23/11 option B; mkth3.c part 3, mkt_age_nf / mkt_age_f1) on
    _Site's career (a NEW CAREER: mkt_new_in, its fresh sweep):
    1. the stamps: careerTeam's slots with a pid (mkt_hmatch) and every occupied slot of the cached CPU clubs (the
       sweep: rewritten or identity) carry byte 25 bits 3-7 = born mod 31 + 1, so the shown age (C mkt_age =
       h3team.age_shown) = 2026 - born of that slot's SmWorld player (15..44; else no stamp); bits 0-2 (the looks) =
       the shipped record's; a generated player's age from his SmWorld born;
    2. mkt_age_f1 (the club builder's `cmp A4, 0`): with an age, '(CLUB) nn' / 'nn' in the entry's own buffer, entry
       shown, ZF 1; no age (a record without stamp, or the market off): the entry untouched, ZF = (A4 == 0) - the
       game's compare;
    3. mkt_age_nf (namefit's market call, chained): the previous target sees A4 -> 'CLUB nn' ('nn' with no club); no
       age: A4 as the game set it;
    4. a purchase (T.buy: the game's cseg_56379 / cseg_56615): the bought player's careerTeam record shows his age;
    5. mkt_age_px (F2 / F3's price calls): the price text, or 'nn' with mkt_age_on and an age;
    6. COLONNA GIOCATORI (Davide 24/11, MC: an OPTIONS row, not a button): mkt_opt_row on an OPTIONS menu as df_add
       leaves it (22 entries, GAMEPLAY 20 / 21 one source row below the bottom row 15 / 16) adds entries 22 / 23 one
       source row further down, linked GAMEPLAY's value -> ours -> EXIT TO DOS (both sets), count 24, the end + 2
       entries; a second call (OPTIONS' return re-runs df_add on an unpacked menu, a packed one never has it) and a menu
       with another count: untouched. mkt_opt_tog flips mkt_age_on + MKT0's ageing bit 1 (bit 0 AGEING kept) and the
       session copy, then DrawMenuItem; mkt_age_load: the item's bit (an item without it: VALORE); mkt_age_new after
       the item was zeroed: the session's value back."""
    if not M._have_w5():
        return True, 'SKIP: no engine checkout / World 2026-27 data / W5 DATA build'
    import h3team as H
    T = _Site().start()
    h, S, A, g = T.h, T.S, T.A, T.g
    P = T.pls()
    import pidmap
    nob = pidmap.read_pidmap(T.files['PIDMAP.W5'])['noborn']   # (BORN_MISSING, loc bit 15: never an age)
    want = lambda pid: None if pid in nob else (lambda a: a if 15 <= a <= 44 else None)(2026 - P[pid][2])
    wantr = lambda pid, r: None if r[24] else want(pid)   # (byte 24 set: a 22-character name, never stamped)
    rb = h.put_str(bytes(38))
    c_age = lambda r: (h.uc.mem_write(rb, bytes(r)), h.call(S['mkt_age'], rb))[1]
    n = {'ct': 0, 'cache': 0, 'none': 0, 'gen': 0, 'n22': 0, 'nob': 0, 'y1999': 0}
    ct, hp = T.ct(), T.hp()
    for s in range(32):
        r = ct[76 + 38 * s:114 + 38 * s]
        if not r[3] or hp[s] == M._Trade.NONE:
            continue
        w = wantr(hp[s], r)
        assert H.age_shown(r, 2026) == w and c_age(r) == (w if w else -1), ('careerTeam', s, H.age_shown(r, 2026), w,
                                                                             c_age(r))
        n['ct'] += 1
    for k in range(2, len(T.recs)):             # (the CPU clubs: recs[0] the human's, recs[1] the job's)
        c, t, ship = T.recs[k], T.get(k), T.ship(T.recs[k])
        who = T.who(c)
        sk = {T.key(ship[76 + 38 * s:114 + 38 * s]): ship[76 + 38 * s + 25] for s in range(16) if ship[76 + 38 * s + 3]}
        for s in range(16):
            r = t[76 + 38 * s:114 + 38 * s]
            if not r[3]:
                continue
            pid = who.get(T.key(r))
            if pid is None:                     # (a generated player: his SmWorld born by name is not known here -
                n['gen'] += 1                   #  the stamp only checked in range)
                assert H.age_shown(r, 2026) is None or 15 <= H.age_shown(r, 2026) <= 45, (c, s)
                continue
            w = wantr(pid, r)
            assert H.age_shown(r, 2026) == w, ('cache', c, s, H.age_shown(r, 2026), w, bytes(r[3:26]))
            assert c_age(r) == (w if w else -1), ('C mkt_age', c, s)
            n['n22'] += bool(r[24])
            n['nob'] += pid in nob
            n['y1999'] += pid not in nob and P[pid][2] == 1999 and w == 27
            assert r[25] & 7 == sk.get(T.key(r), 0) & 7, ('looks bits', c, s, r[25], sk.get(T.key(r)))
            n['cache' if w else 'none'] += 1
    assert n['ct'] >= 11 and n['cache'] >= 200 and n['y1999'], n   # (twin: real 1999 players aged 27; BORN_MISSING
                                                                       #  shown with no age: test_mktbin_h3_team)
    # 2. + 3. the two stubs on one CPU record with an age and the same record without its stamp
    k = 2
    t = T.get(k)
    s = next(s for s in range(16) if t[76 + 38 * s + 3] and H.age_shown(t[76 + 38 * s:114 + 38 * s], 2026))
    rec = T.addr[k] + 76 + 38 * s
    age = H.age_shown(t[76 + 38 * s:114 + 38 * s], 2026)
    bare = bytearray(t[76 + 38 * s:114 + 38 * s])
    bare[25] &= 7
    rbare = h.put_str(bytes(bare))
    club, buf, ent = h.put_str(b'JUVENTUS'), h.put_str(bytes(70)), h.put_str(bytes(56))
    D0 = A(g['D0'])
    setr = lambda a0, a4, a6: h.uc.mem_write(D0 + 0x20, struct.pack('<I', a0)) or \
        h.uc.mem_write(D0 + 0x30, struct.pack('<I', a4)) or h.uc.mem_write(D0 + 0x38, struct.pack('<I', a6))

    def f1(a4, r):
        h.uc.mem_write(buf, b'STDMENUTEXT'.ljust(70, b'\0'))
        h.uc.mem_write(ent, bytes(4) + b'\x01\x00' + bytes(32) + struct.pack('<I', buf) + bytes(14))
        setr(ent, a4, r - 0x4C)
        h.call(S['mkt_age_f1'])
        return h.cstr(buf), struct.unpack('<H', h.rd(ent + 4, 2))[0], bool(h.reg('eflags') & 0x40)

    got = [f1(club, rec), f1(0, rec), f1(club, rbare), f1(0, rbare)]
    x = h.u32(S['mkt_ctx'])
    h.uc.mem_write(S['mkt_ctx'], bytes(4))
    got.append(f1(club, rec))
    h.uc.mem_write(S['mkt_ctx'], struct.pack('<I', x))
    exp = [(f'(JUVENTUS) {age}', 0, True), (f'{age}', 0, True), ('STDMENUTEXT', 1, False), ('STDMENUTEXT', 1, True),
           ('STDMENUTEXT', 1, False)]
    assert [(a.decode('latin-1') if isinstance(a, bytes) else a, b, c) for a, b, c in got] == exp, (got, exp)
    prev, cap = B.LOADER_AT + 0xF460, B.LOADER_AT + 0xF470     # (MKT_NF_PREV's stand-in: A4 captured, ret)
    h.uc.mem_write(prev, b'\xa1' + struct.pack('<I', D0 + 0x30) + b'\xa3' + struct.pack('<I', cap) + b'\xc3')

    def nf(a4, r):
        setr(0, a4, r - 0x4C)
        h.uc.mem_write(cap, bytes(4))
        h.call(S['mkt_age_nf'])
        p = h.u32(cap)
        return p if p in (0, club) else h.cstr(p).decode('latin-1')

    gn = [nf(club, rec), nf(0, rec), nf(club, rbare), nf(0, rbare)]
    assert gn == [f'JUVENTUS {age}', f'{age}', club, 0], gn
    h.uc.mem_write(B.LOADER_AT + 0xF480, b'\xc3')    # 5. mkt_age_px (MKT_PX_PREV's stand-in: the price text kept)
    pbuf = h.put_str(bytes(16))

    def px(on, r):
        h.uc.mem_write(S['mkt_age_on'], bytes([on]))
        h.uc.mem_write(pbuf, b'L 280MN'.ljust(16, b'\0'))
        h.uc.mem_write(D0 + 0x24, struct.pack('<I', pbuf))
        setr(r - 0x4C, 0, r - 0x4C)
        h.call(S['mkt_age_px'])
        return h.cstr(pbuf).decode('latin-1')

    gp = [px(0, rec), px(1, rec), px(1, rbare)]
    h.uc.mem_write(S['mkt_ctx'], bytes(4))
    gp.append(px(1, rec))
    h.uc.mem_write(S['mkt_ctx'], struct.pack('<I', x))
    h.uc.mem_write(S['mkt_age_on'], b'\0')
    assert gp == ['L 280MN', f'{age}', 'L 280MN', 'L 280MN'], gp
    # 6. COLONNA GIOCATORI: an OPTIONS menu as df_add leaves it - the header (+10h count, +12h end), entries 0..21;
    #    15 / 16 the bottom row (y 138, the source pitch 12), 17 EXIT TO DOS below 16, 20 / 21 GAMEPLAY (y 150)
    NB, BR, SRC = 20, 15, 12
    m = h.put_str(bytes(0x16 + 30 * 0x38))
    E = lambda i: m + 0x16 + i * 0x38
    U = lambda e, o: struct.unpack('<H', h.rd(e + o, 2))[0]

    def opt_menu(n=NB + 2):
        h.uc.mem_write(m, bytes(0x16 + 30 * 0x38))
        h.uc.mem_write(m + 0x10, struct.pack('<HI', n, E(n)))
        for i, (y, x, txt, up, dn) in {15: (138, 16, 0x1515, 0xFF, 0xFF), 16: (138, 160, 0x1616, 14, 21),
                                       17: (151, 16, 0x1717, 21, 18), 20: (150, 16, 0x2020, 0xFF, 0xFF),
                                       21: (150, 160, 0x2121, 16, 17)}.items():
            e = E(i)
            h.uc.mem_write(e + 2, struct.pack('<H', i))
            h.uc.mem_write(e + 0x0A, bytes([up, dn]))
            h.uc.mem_write(e + 0x12, bytes([up, dn]))
            h.uc.mem_write(e + 0x14, struct.pack('<HHHH', x, y, 140, 10))
            h.uc.mem_write(e + 0x26, struct.pack('<II', txt, 0xF00D if i == 21 else 0) + struct.pack('<H', 0xE0 if i == 21 else 0))

    def opt_row():                              # (df_add: ebx = the menu)
        h.reg('ebx', m)
        h.call(S['mkt_opt_row'])

    def row(e):
        return (U(e, 2), h.rd(e + 0x0A, 2)[0], h.rd(e + 0x0B, 1)[0], h.rd(e + 0x12, 1)[0], h.rd(e + 0x13, 1)[0],
                U(e, 0x14), U(e, 0x16), U(e, 0x18), U(e, 0x1A), U(e, 0x2E))
    opt_menu()
    opt_row()
    o = [U(m, 0x10), h.u32(m + 0x12) == E(NB + 4), row(E(22)), row(E(23)), row(E(21)), row(E(17)),
         h.cstr(h.u32(E(22) + 0x26)).decode('latin-1'), h.u32(E(23) + 0x2A) == S['mkt_opt_tog']]
    tab = h.u32(E(23) + 0x26)
    t = (h.u32(tab) == S['mkt_age_on'], U(tab, 4), h.cstr(h.u32(tab + 6)).decode('latin-1'),
         h.cstr(h.u32(tab + 10)).decode('latin-1'))
    assert o == [NB + 4, True, (22, 0xFF, 0xFF, 0xFF, 0xFF, 16, 150 + SRC, 140, 10, 0),
                 (23, 21, 17, 21, 17, 160, 150 + SRC, 140, 10, 0xE0), (21, 16, 23, 16, 23, 160, 150, 140, 10, 0xE0),
                 (17, 23, 18, 23, 18, 16, 151, 140, 10, 0), 'COLONNA GIOCATORI', True] \
        and t == (True, 0, 'VALORE', "ETA'"), (o, t)
    snap = h.rd(m, 0x16 + 30 * 0x38)
    opt_row()   # (again on the same menu: our row is in - untouched)
    assert h.rd(m, 0x16 + 30 * 0x38) == snap, 'a second call changed the menu'
    opt_menu(NB + 1)                            # (another count: not df_add's - untouched)
    opt_row()
    assert U(m, 0x10) == NB + 1 and row(E(22))[0] == 0, 'another count: our row added'
    it = S['mkt_item'] + 6                      # (MktItem: seed u32, profile, on, ageing, dirty)
    st = lambda: (U(S['mkt_age_on'], 0), U(S['mkt_age_sh'], 0), h.rd(it, 1)[0])
    h.uc.mem_write(B.LOADER_AT + 0xF4A0, b'\xc3')   # (MKT_DRAWITEM's stand-in: DrawMenuItem)
    h.uc.mem_write(it, b'\x01')                 # (AGEING SI: bit 0 must stay)
    ot = []
    for _ in range(2):
        h.call(S['mkt_opt_tog'])
        ot.append(st())
    h.uc.mem_write(it, b'\x03')                 # a load of a .CAR saved with ETA'
    h.call(S['mkt_age_load'])
    ot.append(st())
    h.uc.mem_write(it, b'\x00')                 # a new career: mkt_new zeroed the item - the session's ETA' back
    h.call(S['mkt_age_new'])
    ot.append(st())
    h.uc.mem_write(it, b'\x01')                 # a .CAR without the bit (older, or VALORE): VALORE
    h.call(S['mkt_age_load'])
    ot.append(st())
    assert ot == [(1, 1, 3), (0, 0, 1), (1, 1, 3), (1, 1, 2), (0, 0, 1)], ot
    h.uc.mem_write(it, b'\x00')
    h.uc.mem_write(S['mkt_age_on'], bytes(2))
    h.uc.mem_write(S['mkt_age_sh'], bytes(2))
    # 7. FIRE on the team name (Davide 24/11): g_currentMenu (MKT_CURMENU's stand-in) as the pre-match screen (onInit
    #    PlayMatchMenuInit, kitcolors' entry 68 KITS above the first player 13) / the squad screen (bteam's copy: its own
    #    onInit, the rows' after-draw SquadAfterDrawCommon; 28 up none);
    #    the first price draw (mkt_age_px) links the name; its fire flips the shared state, then DrawMenu
    cm, L = B.LOADER_AT + 0x11000, lambda k: B.LOADER_AT + B.MKT_SWEEP_EXT[k]
    C = lambda i: cm + 0x16 + i * 0x38
    for k in ('MKT_DRAWMENU',):
        h.uc.mem_write(L(k), b'\xc3')

    def cur(init, n, up13=None, fire1=0):
        h.uc.mem_write(cm, bytes(0x16 + 70 * 0x38))
        if init == L('MKT_SADC'):               # (the squad screen: bteam's copy, its own onInit; the rows' after-draw)
            init = 0xBAD0
            h.uc.mem_write(C(28) + 0x34, struct.pack('<I', L('MKT_SADC')))
        h.uc.mem_write(cm, struct.pack('<I', init))
        h.uc.mem_write(cm + 0x10, struct.pack('<HI', n, C(n)))
        for i in range(n):
            h.uc.mem_write(C(i) + 8, b'\xff' * 4)
        h.uc.mem_write(C(9) + 0x2A, struct.pack('<IH', 0xF00D, 0x20))   # (the fire-only entry 9: its control mask)
        if up13 is not None:
            h.uc.mem_write(C(13) + 0x0A, bytes([up13]))
            h.uc.mem_write(C(68) + 0x0B, bytes([13]))
        if fire1:
            h.uc.mem_write(C(1) + 0x2A, struct.pack('<I', fire1))
        px(0, rec)

    nav = lambda i: tuple(h.rd(C(i) + 8, 4))
    link = lambda i: (h.u32(C(i) + 0x2A) == S['mkt_name_tog'], U(C(i), 0x2E))
    cur(L('MKT_PMINIT'), 69, up13=68)
    pmr = [link(1), nav(1), nav(13), nav(68)]
    px(0, rec)                                  # (drawn again: the same links)
    pmr.append([link(1), nav(1), nav(13), nav(68)] == pmr[:4])
    cur(L('MKT_SADC'), 65)
    sqr = [link(2), nav(2), nav(28)]
    red = []
    cur(L('MKT_PMINIT'), 69, up13=68, fire1=0xBEEF)     # (someone else's fire on the name: untouched)
    red.append((h.u32(C(1) + 0x2A), nav(1), nav(68)))
    cur(L('MKT_DRAWITEM'), 69, up13=68)                 # (another menu: untouched)
    red.append((link(1), nav(1)))
    h.uc.mem_write(S['mkt_ctx'], bytes(4))              # (no market career: untouched)
    cur(L('MKT_SADC'), 65)
    red.append((link(2), nav(2), nav(28)))
    h.uc.mem_write(S['mkt_ctx'], struct.pack('<I', x))
    assert pmr == [(True, 0x20), (68, 0xFF, 0xFF, 13), (0xFF, 0xFF, 68, 0xFF), (0xFF, 1, 0xFF, 13), True] \
        and sqr == [(True, 0x20), (0xFF, 0xFF, 0xFF, 28), (0xFF, 0xFF, 2, 0xFF)] \
        and red == [(0xBEEF, (0xFF,) * 4, (0xFF, 0xFF, 0xFF, 13)), ((False, 0), (0xFF,) * 4),
                    ((False, 0), (0xFF,) * 4, (0xFF,) * 4)], (pmr, sqr, red)
    h.uc.mem_write(it, b'\x01')
    nt = []
    for _ in range(2):
        h.call(S['mkt_name_tog'])
        nt.append(st())
    assert nt == [(1, 1, 3), (0, 0, 1)], nt     # (the OPTIONS row's state: shared and saved, AGEING kept)
    h.uc.mem_write(it, b'\x00')
    h.uc.mem_write(cm, bytes(4))
    k, c, xs, px = M._seller16(T)               # 4. a purchase through the game's code: the record and its stamp
    sx, _, rv = T.buy(k, xs)                    #    move into careerTeam together
    r = T.slot(sx)
    assert T.hp()[sx] == px and H.age_shown(r, 2026) == wantr(px, r), ("bought", sx, px, H.age_shown(r, 2026), wantr(px, r))
    return True, (f'stamps: careerTeam {n["ct"]} slots, cache {n["cache"]} real players = 2026 - born (C = Python), '
                  f'{n["none"]} outside 15..44 or 22-char names ({n["n22"]}) unstamped, BORN_MISSING {n["nob"]} no age vs real 1999 {n["y1999"]} aged 27, {n["gen"]} generated in range; looks bits kept; '
                  f'F1 {got[0][0].decode()!r} / {got[1][0].decode()!r}, no age / market off = the game\'s; nf A4 {gn[0]!r} / {gn[1]!r}; '
                  f'px {gp[1]!r} with ETA\' on, the price off / no age / market off; OPTIONS row COLONNA GIOCATORI 22 / 23 '
                  f'under GAMEPLAY (y +{SRC}, nav 21 -> 23 -> 17), once; toggle / load / new career = MKT0 bit 1 + the session copy; '
                  f'FIRE on the team name: pre-match 1 (KITS 68 right -> it, down -> 13, fire mask 0x20), squad 2 (28 up -> it), '
                  f'twice = the same, red: foreign fire / other menu / market off untouched; toggles = the row\'s state; '
                  f'bought player {px} in slot {sx}: age {H.age_shown(r, 2026)}')
