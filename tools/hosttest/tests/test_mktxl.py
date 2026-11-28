"""4.3 item (3) 7d, the transfer list of up to 32 (Enzo / Davide 24/11, MC GO 28/11, internal/handoff/translist-43-study.md
§10): mkth3.c's xlist block as the exe links it (-DMKT_SITES), on sm_run_blob's stand-ins.

- test_mktxl_sites: the four languages' sites (mkthook.xl_sites): 4 caps, each followed by jz / jnz (the stub answers in
  ZF), 2 resets, 11 + 9 references retargeted, one row / sel / old site.
- test_mktxl_cap: mkt_xl_cap_s = the game's `cmp word [n], 5` for its jz / jnz: ZF = 1 (full) at n >= cap. Market off,
  ORIGINALE (GM build) or mkt_xl_on 0: cap 5 (the original); market on: cap = squad - XL_MIN, at least 5, at most 32;
  a masked tail: 5. Every register kept. Red twin: the original 5 refuses a 6th entry where ours takes it.
- test_mktxl_mask: 8 entries, ORIGINALE switched on: the first 5 count, 3 masked (inert); a sale / removal while masked;
  ORIGINALE off: 8 again (the twin 8 -> 5 -> 8, MC 28/11); duplicates dropped; the window clamped.
- test_mktxl_scroll: mkt_xl_mdir on the transfer menu (onInit = TransferMarketInit): DOWN on the last row moves the
  window (CheckIfPlayerSelected + DrawMenu, MenuProc's frame left, playerSelected kept: the buttons below are reached
  through the scroll), UP on the first row back; inside the rows, on
  another menu or with 5 entries or fewer: benchx's bx_mdir (the original move). row / sel / old stubs add the window.
- test_mktxl_saveload: before_save puts the first min(n, 5) entries into the .CAR's list (an older exe reads a valid
  one), after_load reads it back (5 at most), the window and the tail cleared; the resets clear all."""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sm_run_blob as B  # noqa: E402
import test_mktbin as M  # noqa: E402

XK = ('MKT_XLN0', 'MKT_XLT0', 'MKT_CNP', 'MKT_PS', 'MKT_TMINIT', 'MKT_CHKN_PREV', 'MKT_OFFW_PREV', 'MKT_FAE_PREV',
      'MKT_MDIR_PREV', 'MKT_CIPS', 'MKT_DRAWMENU', 'MKT_CURMENU', 'MKT_GMW')
XA = {k: B.LOADER_AT + B.MKT_SWEEP_EXT[k] for k in XK}
REGS = B.LOADER_AT + B.MKT_SWEEP_EXT['MKT_REGS']
ROOTS = ['mkt_xl_cap_s', 'mkt_xl_rst_s', 'mkt_xl_row_s', 'mkt_xl_sel_s', 'mkt_xl_old_s', 'mkt_xl_tmi_s',
         'mkt_xl_offw_s', 'mkt_xl_rm_s', 'mkt_xl_mdir', 'mkt_xl_load', 'mkt_xl_save', 'mkt_xl', 'mkt_xl_n',
         'mkt_xl_hs', 'mkt_xh_n', 'mkt_xl_off', 'mkt_xl_on', 'mkt_xl_sync']
CODE = ('MKT_TMINIT', 'MKT_CHKN_PREV', 'MKT_OFFW_PREV', 'MKT_FAE_PREV', 'MKT_MDIR_PREV', 'MKT_CIPS', 'MKT_DRAWMENU')
MENU_E = B.LOADER_AT + 0x11100                          # (the selected entry's stand-in, past g_currentMenu's)
GPR = ('eax', 'ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp')
_IMG = {}


class _H:
    def __init__(self, gm):
        if gm not in _IMG:
            ext = dict(M.SITE_EXT, MKT_ACPP=M.H2_ACPP, MKT_D0=M.H2_D0, **{k: B.MKT_SWEEP_EXT[k] for k in XK})
            if not gm:
                ext.pop('MKT_GMW')
            _IMG[gm] = B.loader_image(('-DMKT_SITES',) + (('-DMKT_GM',) if gm else ()), B.ROOTS + ROOTS, ext)
        self.h = B.Host(B.market_bin(), _IMG[gm])
        self.s = _IMG[gm][1]
        self.gm = gm
        self.hits = []
        from unicorn import UC_HOOK_CODE
        for k in CODE:                                  # (the game's functions: ret, each call logged)
            self.h.uc.mem_write(XA[k], b'\xc3')
            self.h.uc.hook_add(UC_HOOK_CODE, lambda uc, a, sz, k_: self.hits.append(k_), k, XA[k], XA[k])

    def w16(self, a, v):
        self.h.uc.mem_write(a, struct.pack('<H', v & 0xFFFF))

    def r16(self, a):
        return struct.unpack('<H', self.h.rd(a, 2))[0]

    def set(self, ctx=1, on=1, gmw=0, cnp=22):
        self.h.uc.mem_write(self.s['mkt_ctx'], struct.pack('<I', 0x500000 if ctx else 0))
        self.h.uc.mem_write(self.s['mkt_xl_on'], bytes([on]))
        if self.gm:
            self.w16(XA['MKT_GMW'], gmw)
        self.w16(XA['MKT_CNP'], cnp)

    def lst(self, vals, hs=None, tail=()):
        """visible vals, a masked tail at hs (default right after them)"""
        hs = len(vals) if hs is None else hs
        a = list(vals) + [0xEEEE] * (hs - len(vals)) + list(tail)
        self.h.uc.mem_write(self.s['mkt_xl'], struct.pack(f'<{len(a)}H', *a))
        self.w16(self.s['mkt_xl_n'], len(vals))
        self.w16(self.s['mkt_xl_hs'], hs)
        self.w16(self.s['mkt_xh_n'], len(tail))

    def get(self):
        n, hs, h = (self.r16(self.s[k]) for k in ('mkt_xl_n', 'mkt_xl_hs', 'mkt_xh_n'))
        a = struct.unpack('<32H', self.h.rd(self.s['mkt_xl'], 64))
        return list(a[:n]), list(a[hs:hs + h])

    def call(self, name, *args, eax=None):
        if eax is not None:
            self.h.reg('eax', eax)
        before = {r: self.h.reg(r) for r in GPR}
        self.hits.clear()
        self.h.call(self.s[name], *args)
        return before

    def kept(self, before, skip=()):
        return all(self.h.reg(r) == v for r, v in before.items() if r not in skip)

    def zf(self):
        return bool(self.h.reg('eflags') & 0x40)

    def game_rm(self, v):
        """cseg_5400D: mkt_xl_rm_s (the hook at its first call), then the game's removal by value from mkt_xl[0..n)"""
        self.h.uc.mem_write(REGS + 4, struct.pack('<I', v))
        self.call('mkt_xl_rm_s')
        assert self.hits == ['MKT_FAE_PREV'], self.hits
        vis, _ = self.get()
        if v in vis:
            i = vis.index(v)
            rest = vis[i + 1:]
            self.h.uc.mem_write(self.s['mkt_xl'] + 2 * i, struct.pack(f'<{len(rest)}H', *rest))
            self.w16(self.s['mkt_xl_n'], len(vis) - 1)

    def game_add(self, v):
        """cseg_540A0: the cap, then t[n] = v, n++ (False: full)"""
        self.call('mkt_xl_cap_s')
        if self.zf():
            return False
        n = self.r16(self.s['mkt_xl_n'])
        self.w16(self.s['mkt_xl'] + 2 * n, v)
        self.w16(self.s['mkt_xl_n'], n + 1)
        return True

    def sync(self):
        self.call('mkt_xl_offw_s')
        assert self.hits == ['MKT_OFFW_PREV'], self.hits


def test_mktxl_sites():
    import mkthook
    from lepatch import LEPatch
    out = []
    for L in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
        p = LEPatch(os.path.join(M.ORIG, L + '.EXE'))
        xs = mkthook.xl_sites(p)
        d1 = bytes(p.le.obj_bytes(1))
        for c in xs['caps']:
            j = d1[c + 8:c + 10]
            assert j[0] in (0x74, 0x75) or j in (b'\x0f\x84', b'\x0f\x85'), (L, hex(c), j.hex())
        assert len(xs['caps']) == 4 and len(xs['rst']) == 2, (L, xs)
        assert len(xs['ref_n']) == 11 and len(xs['ref_t']) == 9, (L, len(xs['ref_n']), len(xs['ref_t']))
        assert xs['chkn'] == xs['tminit'] + 18, (L, hex(xs['chkn']), hex(xs['tminit']))
        out.append(f"{L[:2]} n {xs['n']:#x}")
    return True, ', '.join(out) + ': 4 caps (jz / jnz after each), 2 resets, 11 + 9 references, row / sel / old'


def test_mktxl_cap():
    seen = []
    for gm in (False, True):
        x = _H(gm)
        rows = [(dict(), 5, True), (dict(), 6, False), (dict(cnp=30), 13, True), (dict(cnp=30), 14, False),
                (dict(cnp=60), 31, True), (dict(cnp=60), 32, False), (dict(cnp=10), 4, True), (dict(cnp=10), 5, False),
                (dict(ctx=0), 4, True), (dict(ctx=0), 5, False), (dict(on=0, cnp=30), 5, False)]
        if gm:
            rows += [(dict(gmw=1, cnp=30), 5, False), (dict(gmw=1, cnp=30), 4, True), (dict(gmw=2, cnp=30), 9, True)]
        for kw, n, room in rows:
            x.set(**kw)
            x.lst(range(n))
            b = x.call('mkt_xl_cap_s')
            assert x.kept(b), ('registers', gm, kw, n)
            assert x.zf() == (not room), ('cap', gm, kw, n, x.zf())
        x.set(cnp=30)
        x.lst(range(5), tail=(7, 8))
        x.call('mkt_xl_cap_s')
        assert x.zf(), ('a masked tail: cap 5', gm)
        x.set(cnp=22)                                   # (red twin: the original's 5 vs ours, squad 22 -> 6)
        x.lst(range(5))
        assert x.game_add(9) and not x.game_add(10), ('squad 22: room for 6', gm)
        x.set(ctx=0)
        x.lst(range(5))
        assert not x.game_add(9), ('red twin: the original 5 refuses the 6th', gm)
        seen.append(gm)
    return True, ('cap 5 (off / ORIGINALE / mkt_xl_on 0 / masked tail), squad - 16 in 5..32 (22 -> 6, 30 -> 14, 60 -> '
                  '32, 10 -> 5); ZF = full; registers kept; red twin: the 6th refused by the original 5')


def test_mktxl_mask():
    x = _H(True)
    x.set(cnp=30)
    x.lst([3, 7, 11, 2, 9, 20, 21, 25])
    x.sync()
    assert x.get() == ([3, 7, 11, 2, 9, 20, 21, 25], []), x.get()
    x.set(cnp=30, gmw=1)                                # ORIGINALE: the first 5 count
    x.sync()
    assert x.get() == ([3, 7, 11, 2, 9], [20, 21, 25]), ('masked', x.get())
    assert not x.game_add(4), 'masked: the cap is 5'
    x.sync()
    assert x.get() == ([3, 7, 11, 2, 9], [20, 21, 25]), ('sync twice', x.get())
    x.game_rm(11)                                       # (a visible one leaves)
    x.sync()
    assert x.get() == ([3, 7, 2, 9, 20], [21, 25]), ('removal while masked', x.get())
    x.game_rm(25)                                       # (a masked one is sold: out of the tail)
    assert x.get() == ([3, 7, 2, 9, 20], [21]), ('masked removal', x.get())
    x.set(cnp=30, gmw=0)                                # ORIGINALE off: back
    x.sync()
    assert x.get() == ([3, 7, 2, 9, 20, 21], []), ('unmasked', x.get())
    x.lst([1, 2, 3, 4, 5], tail=(9, 2, 9, 6))           # (duplicates of visible / tail entries dropped)
    x.sync()
    assert x.get() == ([1, 2, 3, 4, 5, 9, 6], []), ('duplicates', x.get())
    x.lst(list(range(8)))                               # the twin 8 -> 5 -> 8 (MC 28/11)
    x.h.uc.mem_write(x.s['mkt_xl_off'], struct.pack('<H', 3))
    x.set(cnp=30, gmw=1)
    x.sync()
    m = (x.get(), x.r16(x.s['mkt_xl_off']))
    x.set(cnp=30, gmw=0)
    x.sync()
    assert m == (([0, 1, 2, 3, 4], [5, 6, 7]), 0) and x.get() == (list(range(8)), []), ('twin', m, x.get())
    x.set(ctx=0)                                        # (market off masks too)
    x.sync()
    assert x.get() == ([0, 1, 2, 3, 4], [5, 6, 7]), ('market off', x.get())
    x.call('mkt_xl_rst_s')                              # InitCareer / job change: all cleared
    assert x.get() == ([], []) and x.r16(x.s['mkt_xl_off']) == 0, x.get()
    x.lst(list(range(8)))                               # TransferMarketInit: sync + window 0, then CheckNum...
    x.set(cnp=30)
    x.h.uc.mem_write(x.s['mkt_xl_off'], struct.pack('<H', 2))
    x.call('mkt_xl_tmi_s')
    assert x.hits == ['MKT_CHKN_PREV'] and x.r16(x.s['mkt_xl_off']) == 0, (x.hits, x.r16(x.s['mkt_xl_off']))
    return True, ('8 -> 5 (3 masked, inert, cap 5) -> 8; removals visible / masked; duplicates dropped; window 3 -> 0 '
                  'when masked; resets; TransferMarketInit window 0')


def test_mktxl_scroll():
    x = _H(False)
    x.set(cnp=30)
    m = XA['MKT_CURMENU']
    x.h.uc.mem_write(m, struct.pack('<I', XA['MKT_TMINIT']))
    x.h.uc.mem_write(m + 0x0C, struct.pack('<I', MENU_E))

    def move(d, row, n=8, off=0, init=None):
        x.lst(list(range(n)))
        x.h.uc.mem_write(m, struct.pack('<I', init or XA['MKT_TMINIT']))
        x.h.uc.mem_write(MENU_E + 2, struct.pack('<H', 9 + row))
        x.w16(x.s['mkt_xl_off'], off)
        x.w16(XA['MKT_PS'], 2)
        x.w16(REGS + 24, 0)
        x.h.reg('eax', d)
        sp = None
        x.call('mkt_xl_mdir', B.RET)                    # (MenuProc's frame: the word after the return address)
        sp = x.h.reg('esp')
        return x.r16(x.s['mkt_xl_off']), list(x.hits), x.r16(XA['MKT_PS']), x.r16(REGS + 24), sp
    base = B.STACK_AT + 0xF0000
    o, hits, ps, d6, sp = move(3, 4)
    assert (o, hits, ps, d6, sp) == (1, ['MKT_CIPS', 'MKT_DRAWMENU'], 2, 3, base + 8), ('down at the edge', o, hits, ps, d6, sp)
    assert move(3, 4, off=3)[:2] == (3, ['MKT_MDIR_PREV']), 'down at the end: the original move'
    assert move(2, 0, off=2)[:2] == (1, ['MKT_CIPS', 'MKT_DRAWMENU']), 'up at the edge'
    assert move(2, 0)[:2] == (0, ['MKT_MDIR_PREV']), 'up at the top'
    assert move(3, 2, off=1)[:2] == (1, ['MKT_MDIR_PREV']), 'inside the rows'
    o, hits, ps, d6, sp = move(3, 4, n=5)
    assert (o, hits, ps, sp) == (0, ['MKT_MDIR_PREV'], 2, base + 4), ('5 entries: the original', o, hits, ps, sp)
    assert move(3, 4, init=XA['MKT_CHKN_PREV'])[:2] == (0, ['MKT_MDIR_PREV']), 'another menu'
    x.w16(x.s['mkt_xl_off'], 3)                         # row / sel / old: the window added
    x.w16(x.s['mkt_xl_n'], 8)
    x.w16(REGS + 24, 2)
    b = x.call('mkt_xl_row_s')
    assert x.r16(REGS + 24) == 5 and x.h.reg('eax') & 0xFFFF == 8 and x.kept(b, ('eax',)), 'row'
    x.w16(REGS + 28, 11)
    x.call('mkt_xl_sel_s', eax=9)
    assert x.r16(REGS + 28) == 5, ('sel: entry 11 - 9 + 3', x.r16(REGS + 28))
    x.w16(REGS, 4)
    b = x.call('mkt_xl_old_s', eax=0x1234)
    assert x.r16(REGS) == 10 and x.kept(b), ('old: 4 + 9 - 3', x.r16(REGS))
    return True, ('DOWN on row 5 -> window +1 (CheckIfPlayerSelected + DrawMenu, playerSelected kept, MenuProc frame '
                  'left), UP on row 1 -> -1; ends / inside / 5 entries / other menu -> bx_mdir; row / sel / old + window')


def test_mktxl_saveload():
    x = _H(False)
    x.set(cnp=30)
    x.lst([4, 8, 12, 16, 20, 24, 28])
    x.w16(XA['MKT_XLN0'], 0)
    x.call('mkt_xl_save')
    car = (x.r16(XA['MKT_XLN0']), list(struct.unpack('<5H', x.h.rd(XA['MKT_XLT0'], 10))))
    assert car == (5, [4, 8, 12, 16, 20]), ('.CAR gets the first 5', car)
    assert x.get() == ([4, 8, 12, 16, 20, 24, 28], []), 'save leaves the list'
    x.lst([1, 2])
    x.call('mkt_xl_save')
    assert x.r16(XA['MKT_XLN0']) == 2, 'short list'
    x.w16(XA['MKT_XLN0'], 9)                            # (a damaged .CAR: 5 at most)
    x.h.uc.mem_write(XA['MKT_XLT0'], struct.pack('<5H', 3, 1, 4, 1, 5))
    x.lst([7] * 8, tail=(9,))
    x.w16(x.s['mkt_xl_off'], 3)
    x.call('mkt_xl_load')
    assert x.get() == ([3, 1, 4, 1, 5], []) and x.r16(x.s['mkt_xl_off']) == 0, ('load', x.get())
    return True, 'save: .CAR = first min(n, 5); load: the .CAR list (5 at most), window 0, no tail'
