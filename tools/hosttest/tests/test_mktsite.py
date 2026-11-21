"""4.3 CPU market, the SALE / removal sites on the REAL game code (MC 21/11, round 3 part 2): the original ITALIAN.EXE
relocated into the Unicorn Host (tools/hosttest/emu.py relocate) beside the hooks' image linked as the exe links it
(-DMKT_SITES: the pseudo registers, careerTeam, selTeamNumber, the team cache = the relocated game's own variables) and
MARKET.BIN. The game's own cseg_56129 (a sale) and cseg_52588 (the pre-match trim) run with the hooks patched in at the
mod's sites (mkthook.trade_sites: pick, SALE, removal). What stands in for the game:
- careerTeam / the team cache / currentMatchPlayers / careerNumPlayers: written by the test (a World 2026-27 career,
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
    b1 = EXE_AT
    b2 = (b1 + p.le.obj(1).vsize + 0xFFFF) & ~0xFFFF
    o1, o2, _ = emu.relocate(exe, b1, b2)
    return g, b1, b2, bytes(o1), bytes(o2)


class _Site(M._Trade):
    """test_mktbin._Trade's career (World 2026-27 at club old, the same 22 clubs), here in the relocated game's memory:
    the hooks' image linked with -DMKT_SITES on the game's real addresses"""

    def __init__(self, lang='ITALIAN'):
        M._Trade.__init__(self)                 # (its data; its host image replaced below)
        g, b1, b2, o1, o2 = _game(lang)
        self.g, self.b1, self.b2 = g, b1, b2
        self.lang = lang
        R = lambda o: b2 + o - B.LOADER_AT      # (an obj2 offset -> its image offset: the externs' unit)
        ext = dict(M.SITE_EXT, MKT_ACPP=M.H2_ACPP, MKT_D0=R(g['D0']), MKT_REGS=R(g['D0']), MKT_CT=R(g['ct']),
                   MKT_SEL=R(g['sel']), MKT_SELP=R(g['selptr']), MKT_NSEL=R(g['nsel']), MKT_CURN=R(g['ctn']),
                   MKT_CURT=R(g['curt']), MKT_A0=R(g['A0']), MKT_GETPLAYER=b1 + g['getplayer'] - B.LOADER_AT,
                   MKT_SALE_PREV=b1 + g['rm'] - B.LOADER_AT, MKT_RM_PREV=RM_PREV)
        img, syms, end = B.loader_image(('-DMKT_SITES',), B.ROOTS + ['mkt_pick_s', 'mkt_sale_s', 'mkt_rm_s'], ext)
        img = bytearray(img)
        img[RM_PREV:RM_PREV + 7] = b'\x66\xa1' + struct.pack('<I', b2 + g['sel']) + b'\xc3'   # (mov ax, selTeamNumber; ret)
        import mkthook
        self.O = mkthook.ctx_off(*self.FIELDS, 'gat')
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
        # the hooks patched in at the mod's sites (mkthook.h3_patch's branches)
        call = lambda at, fn, n=5: h.uc.mem_write(b1 + at, b'\xe8' + struct.pack('<i', fn - (b1 + at + 5)) + b'\x90' * (n - 5))
        call(g['pick'], syms['mkt_pick_s'])
        call(g['sale'], syms['mkt_sale_s'])
        call(g['rm'], syms['mkt_rm_s'], 6)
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
    #error, never in an exe: test_mktbin_sale_stale runs it on the host image)"""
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
