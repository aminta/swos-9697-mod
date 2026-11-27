"""4.2 GAMEPLAY page (host side): the row table, the strings in 4 languages (font-safe: gameplay.py's own guard runs on import),
the GM item's constants; the RUOLI row and GP_RUOLI (the byte every position-traits piece reads) in Unicorn on a built exe
(HT_GAMEPLAY_EXE, else the fixture root's HTO4 (fixroot, mkfixtures.sh); a missing build or one without the RUOLI row FAILs): the start values, the
four RUOLI x GAMEPLAY combinations through the page row's own path (gm_pg -> gm_sync) and the OPTIONS row's (gm_apply), the
save bit through a load and a new career (gm_load / gm_new), the parked CPU values untouched by the bit, PREDEFINITI, and the
page image that gm_fill builds in obj3 against menu_image(); the GM_RUOLI_SI test build (HT_GAMEPLAY_EXE_SI, else the fixture HTGPSI). The default is gameplay.RUOLI_DEFAULT (NO since Davide 16/11): the
start values and PREDEFINITI follow it; the save bit is absolute (set = SI), so a save keeps its RUOLI in a build with the other
default - checked on a second exe built with the other RUOLI_DEFAULT (HT_GAMEPLAY_EXE_ALT, else the fixture HTGPD0: GM_RUOLI_D0=1)."""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')))
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
import gameplay  # noqa: E402
import swreg  # noqa: E402

SIX = ['difficulty', 'dribbling', 'setpieces', 'cpucards', 'cpuinj', 'gkinj']
import fixroot  # noqa: E402


def _exe(env, fixture):
    """the exe a test reads: env (an explicit choice), else the fixture root's (MC 22/11: no fixed c/<dir> default)"""
    return os.environ.get(env) or fixroot.fx(fixture, 'SWOS', 'ITALIAN.EXE')


def EXE():
    return _exe('HT_GAMEPLAY_EXE', 'HTO4')


def ALT():
    return _exe('HT_GAMEPLAY_EXE_ALT', 'HTGPD0')


def SI_EXE():
    return _exe('HT_GAMEPLAY_EXE_SI', 'HTGPSI')


D = gameplay.RUOLI_DEFAULT                                 # (0 SI / 1 NO)
B1, B2, B3, B4 = 0x100000, 0x400000, 0x1800000, 0x2000000
STACK, RET, MEM = 0x3F0000, 0x3E0000, 0x3000000


P2 = [r[0] for r in gameplay.present2()]       # (4.3 page 2, gameplay.PAGE2 order: HEADERS, KEEPERS, STILE AVVERSARI with STYLE=1)


def test_present_rows_are_the_switches_in_order():
    assert [r[0] for r in gameplay.present1()] == SIX + ['roles'] * gameplay.roles()
    assert [r[0] for r in gameplay.present2()] == P2 and gameplay.present() == gameplay.present1() + gameplay.present2()
    assert gameplay.roles() == (not os.environ.get('GM_NOROLES'))
    assert gameplay.keepers() == (os.environ.get('GKSK') == '1' and gameplay.roles())     # (KEEPERS: GKSK=1, 4.3 keeper skills)
    assert gameplay.headers() == (gameplay.roles() and not os.environ.get('GM_NOHEAD'))    # (HEADERS: 4.3 tap-tap, GP_HDTAP)


def test_absent_rows_leave_no_line():
    for lang in ('it', 'en', 'fr', 'de'):
        labels = [x[0] for x in gameplay.page(lang)]
        labels2 = [x[0] for x in gameplay.page(lang, 2)]
        assert len(labels) == 6 + gameplay.roles() + bool(P2) and gameplay.TAKERS[lang] not in labels
        assert (gameplay.ROLES[lang] in labels) == gameplay.roles()
        assert (labels[-1] == gameplay.OPENER[lang]) == bool(P2) and len(labels2) == len(P2)       # (the opener: page 1's last row)
        assert (gameplay.KEEPERS[lang] in labels2) == gameplay.keepers()
        assert (gameplay.HEADERS[lang] in labels2) == gameplay.headers()


def test_roles_row_is_last_yes_no():
    if not gameplay.roles():
        return True, 'SKIP: GM_NOROLES'
    for lang in ('it', 'en', 'fr', 'de'):
        lab, vals = gameplay.page(lang)[-1 - bool(P2)]                  # (RUOLI: page 1's last switch, the opener after it)
        assert lab == gameplay.ROLES[lang] and vals == gameplay.YESNO[lang] and len(vals) == 2      # (value 0 = SI, 1 = NO)
    assert D == 1, 'RUOLI_DEFAULT: NO in 4.2 (Davide 16/11) - a deliberate change edits this line, the notes and the README'
    import swreg
    assert gameplay.gp_ruoli() == (4, swreg.GAMEPLAY_AT + gameplay.GP_RUOLI_OFF)
    assert gameplay.GM_U_OFF + 3 == gameplay.GM_R_OFF and gameplay.GM_R_OFF + 2 == gameplay.GP_RUOLI_OFF < gameplay.GM_SH_OFF
    return True, f'GP_RUOLI = obj4+{gameplay.gp_ruoli()[1]:#x}'


def test_room_for_every_row_on_the_page():
    for n in (len(gameplay.page('it')), len(gameplay.page('it', 2))):
        assert n <= gameplay.PAGE_MAX_ROWS
        assert gameplay.GM_Y + gameplay.GM_DY * (n - 1) + 11 <= gameplay.GM_BACK_Y     # (the last row above the buttons)


def test_gm_item_default_is_personalizzato():
    assert gameplay.GM_SIZE == 5 and gameplay.GM_PERSONALIZZATO == 0 and gameplay.GM_ORIGINALE == 1    # (5 B: RUOLI is a bit of it)
    for lang in ('it', 'en', 'fr', 'de'):
        assert gameplay.VALUES[lang][0] != gameplay.VALUES[lang][1]


def test_texts_fit_a_row():
    from complist import px, font_odd
    for lang in ('it', 'en', 'fr', 'de'):                  # (the longest label + value of a page row: the dribbling page's own widths)
        for lab, vals in gameplay.page(lang):
            assert len(lab) + max(map(len, vals)) <= 40, (lang, lab, vals)
        assert len(gameplay.TITLE[lang]) <= 34
        assert px(gameplay.ROLES[lang]) <= 138 and not font_odd(gameplay.ROLES[lang]), (lang, gameplay.ROLES[lang])
        assert all(not font_odd(v) for v in gameplay.YESNO[lang])
        for x in (gameplay.KEEPERS[lang],) + gameplay.KEEPERS_V[lang] + (gameplay.HEADERS[lang],) + gameplay.HEADERS_V[lang] + \
                (gameplay.OPENER[lang], gameplay.OPENER_V[lang]):              # (page 2's rows + the opener: 140-px boxes)
            assert px(x) <= 138 and not font_odd(x), (lang, x)
        assert px(gameplay.TITLE2[lang]) <= 278 and not font_odd(gameplay.TITLE2[lang])


# ---- Unicorn: the built band (RUOLI / GP_RUOLI)
class _M:
    def __init__(self, exe=None):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from emu import relocate
        exe = exe or EXE()
        self.syms = json.load(open(os.path.splitext(exe)[0] + '.syms.json'))
        i1, i2, le = relocate(exe, B1, B2, base3=B3, base4=B4)
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0, MEM)
        for b, img in ((B1, i1), (B2, i2), (B3, le.img3), (B4, le.img4)):
            self.uc.mem_write(b, img)
        import swreg
        self.band = B4 + swreg.GAMEPLAY_AT
        self.g = {k: v[1] for k, v in self.syms['gameplay'].items()}

    def a(self, name):                                     # a gameplay label's linear address (obj4)
        return B4 + self.g[name]

    def rd(self, lin, n):
        return bytes(self.uc.mem_read(lin, n))

    def wr(self, lin, data):
        self.uc.mem_write(lin, bytes(data))

    def call(self, name, until=None, **regs):
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP
        self.wr(STACK - 4, struct.pack('<I', RET))
        self.uc.reg_write(UC_X86_REG_ESP, STACK - 4)
        self.uc.reg_write(UC_X86_REG_EBP, regs.get('ebp', 0))
        self.uc.reg_write(UC_X86_REG_EAX, regs.get('eax', 0))
        self.uc.emu_start(self.a(name), until or RET, count=100000)
        assert self.uc.reg_read(UC_X86_REG_EIP) == (until or RET), (name, hex(self.uc.reg_read(UC_X86_REG_EIP)))

    def state(self):
        b, o = self.band, gameplay
        u0 = self.rd(b + o.GM_U_OFF, 1)[0]
        return dict(w=struct.unpack('<H', self.rd(b + o.GM_W_OFF, 2))[0], r=struct.unpack('<H', self.rd(b + o.GM_R_OFF, 2))[0],
                    gp=self.rd(b + o.GP_RUOLI_OFF, 1)[0], bit=u0 >> 7, shbit=self.rd(b + o.GM_SH_OFF + 2, 1)[0] >> 7, u0=u0 & 0x7F)

    def cc(self, val=None):                                # CC_W, CC_I (obj3 words: the CPU rows the swap parks)
        at = B3 + self.syms['cpucards']['CC_W'][1]
        if val is not None:
            self.wr(at, struct.pack('<HH', *val))
        return struct.unpack('<HH', self.rd(at, 4))


def _machine(exe=None):
    exe = exe or EXE()
    if not os.path.exists(exe) or not os.path.exists(os.path.splitext(exe)[0] + '.syms.json'):
        raise RuntimeError(f'test_gameplay: no HOSTTEST_SYMS build at {exe} (run tools/hosttest/mkfixtures.sh)')
    m = _M(exe)
    if 'GP_RUOLI' not in m.g:
        if os.environ.get('GM_NOROLES'):
            return None, f'SKIP: GM_NOROLES'
        raise RuntimeError(f'test_gameplay: {exe} has no RUOLI row (built before it, or GM_NOROLES): rebuild the fixtures')
    return m, ''


def _rows_of(m):
    """(page 1's value rows incl. the opener, RUOLI's row index, page 2's rows): page 2 = HEADERS (GM_H), KEEPERS (GM_K)"""
    assert gameplay.keepers() == ('TAB_KX' in m.g), 'test_gameplay: run with the env the exe was built with (GKSK=1 for a KEEPERS exe)'
    assert gameplay.headers() == ('TAB_HX' in m.g), 'test_gameplay: run with the env the exe was built with (GM_NOHEAD)'
    assert gameplay.oppstyle() == ('TAB_SX' in m.g), 'test_gameplay: run with the env the exe was built with (STYLE=1 for a STILE AVVERSARI exe: a release-shape fixture)'
    n1 = len(gameplay.present1())
    return n1 + bool(P2), n1 - 1, len(P2)


def _reset(m, page=1):
    """gm_reset / gm_reset2 (a page's PREDEFINITI) with the game's DrawMenuItem a bare ret and a fake selected entry (RESET)."""
    d = m.syms['difficulty']
    n = _rows_of(m)[0] if page == 1 else len(P2)
    m.wr(B1 + d['SYMS.DRAWITEM'][1], b'\xc3')
    entry = 0x3D0000
    m.wr(entry, struct.pack('<HH', 0, 2 * n + 2))
    m.wr(B2 + d['SYMS.MENU_'][1] + 0xC, struct.pack('<I', entry))
    m.call('gm_reset' if page == 1 else 'gm_reset2')


def test_gp_ruoli_start():
    m, why = _machine()
    if not m:
        return True, why
    import swreg
    assert (4, m.g['GP_RUOLI']) == gameplay.gp_ruoli() and m.g['GM_R'] == swreg.GAMEPLAY_AT + gameplay.GM_R_OFF
    s = m.state()
    assert s == dict(w=0, r=D, gp=1 - D, bit=1 - D, shbit=1 - D, u0=0), s
    m.call('gm_new')                                       # (a new career before any choice: the session copy = the default)
    assert m.state() == s, m.state()
    return True, f'at the program start GM_W 0, GM_R {D} ({"NO" if D else "SI"}), GP_RUOLI {1 - D} (obj4+{m.g["GP_RUOLI"]:#x}); a new career keeps it'


def test_gp_ruoli_four_combinations():
    """RUOLI x GAMEPLAY by the two paths that change them: the page row (GM_R written, gm_sync - what gm_pg does) and the OPTIONS
    row (gm_apply, ax = the new GM_W). CPU cards OFF / injuries ON (CC 1, 0) so the first parked byte is 1 under the RUOLI bit."""
    m, why = _machine()
    if not m:
        return True, why
    out = []
    for r in (0, 1):
        for w in (0, 1):
            m = _M()
            m.cc((1, 0))
            m.wr(m.band + gameplay.GM_R_OFF, struct.pack('<H', r))
            m.call('gm_sync', ebp=m.band)
            m.call('gm_apply', ebp=m.band, eax=w)
            s = m.state()
            want = int(r == 0 and w == 0)
            assert s['gp'] == want and s['w'] == w and s['r'] == r and s['bit'] == 1 - r and s['shbit'] == 1 - r, (r, w, s)
            assert m.cc() == ((1, 1) if w else (1, 0)) and (not w or s['u0'] == 1), (r, w, s, m.cc())
            out.append(f'RUOLI {"NO" if r else "SI"} x {"ORIGINALE" if w else "PERSONALIZZATO"} -> {s["gp"]}')
            if w:                                          # back to PERSONALIZZATO: the choice and the parked values come back exactly
                m.call('gm_apply', ebp=m.band, eax=0)
                s = m.state()
                assert s['gp'] == int(r == 0) and s['r'] == r and s['bit'] == 1 - r and m.cc() == (1, 0), (r, s, m.cc())
    return True, '; '.join(out)


def test_gp_ruoli_load_and_new_career():
    """The save bit (set = SI): the item's bytes as a load leaves them (GM_W, parked bytes with / without bit 7) -> gm_load;
    the session copy -> gm_new (the item zeroed by the new career first). An item of zeroes (a 4.1 save: no item; an earlier
    4.2 beta: no bit) = RUOLI NO, GP_RUOLI 0, whatever the session had."""
    m, why = _machine()
    if not m:
        return True, why
    n = 0
    for r in (0, 1):
        for w in (0, 1):
            for path in ('gm_load', 'gm_new'):
                m = _M()
                item = struct.pack('<H3B', w, ((1 - r) << 7) | 1, 0, 1)
                m.wr(m.band + gameplay.GM_R_OFF, struct.pack('<H', 1 - r))          # (the session had the other choice)
                m.wr(m.band + (gameplay.GM_W_OFF if path == 'gm_load' else gameplay.GM_SH_OFF), item)
                m.call(path)
                s = m.state()
                assert s['r'] == r and s['gp'] == int(r == 0 and w == 0) and s['w'] == w and s['bit'] == 1 - r and s['shbit'] == 1 - r, (path, r, w, s)
                assert m.rd(m.band + gameplay.GM_W_OFF, 5) == item == m.rd(m.band + gameplay.GM_SH_OFF, 5), (path, r, w)
                n += 1
    for was in (0, 1):                                     # the zeroed item (an old save), the session on SI / NO before the load
        m = _M()
        m.wr(m.band + gameplay.GM_R_OFF, struct.pack('<H', was))
        m.call('gm_sync', ebp=m.band)
        m.wr(m.band + gameplay.GM_W_OFF, bytes(5))
        m.call('gm_load')
        s = m.state()
        assert s == dict(w=0, r=1, gp=0, bit=0, shbit=0, u0=0), (was, s)
    return True, f'{n} cases (RUOLI x GAMEPLAY x load / new career): GM_R, GP_RUOLI and the 5 item bytes as saved; a zeroed item (old save) -> NO, GP_RUOLI 0'


def test_roles_row_keys():
    """The page row itself: gm_pg with RUOLI's entry selected - RIGHT (NO), RIGHT (stays), LEFT (SI), FIRE (NO), FIRE (wraps to
    SI) - up to its jump to the game's DrawMenuItem; then with GAMEPLAY ORIGINALE poked the same keys never give 1."""
    m, why = _machine()
    if not m:
        return True, why
    d = m.syms['difficulty']
    assert d['SYMS.D7_'][0] == 2 and d['SYMS.MENU_'][0] == 2 and d['SYMS.DRAWITEM'][0] == 1
    d7, menu, draw = B2 + d['SYMS.D7_'][1], B2 + d['SYMS.MENU_'][1], B1 + d['SYMS.DRAWITEM'][1]
    n, ru, _ = _rows_of(m)
    entry = 0x3D0000
    m.wr(entry, struct.pack('<HH', 0, n + 1 + ru))         # (the selected entry: its ordinal at +2 = GM_V0 + RUOLI's row)
    m.wr(menu + 0xC, struct.pack('<I', entry))
    seq = []
    for w in (0, 1):
        m.wr(m.band + gameplay.GM_W_OFF, struct.pack('<H', w))
        m.wr(m.band + gameplay.GM_R_OFF, struct.pack('<H', 0))
        for key, bit in (('right', 0x80), ('right', 0x80), ('left', 0x40), ('fire', 0x20), ('fire', 0x20)):
            m.wr(d7, bytes([bit]))
            m.call('gm_pg', until=draw)
            s = m.state()
            seq.append((w, key, s['r'], s['gp'], s['bit']))
    want = [(0, 'right', 1, 0, 0), (0, 'right', 1, 0, 0), (0, 'left', 0, 1, 1), (0, 'fire', 1, 0, 0), (0, 'fire', 0, 1, 1),
            (1, 'right', 1, 0, 0), (1, 'right', 1, 0, 0), (1, 'left', 0, 0, 1), (1, 'fire', 1, 0, 0), (1, 'fire', 0, 0, 1)]
    assert seq == want, seq
    return True, 'RIGHT / LEFT clamp, FIRE wraps; GM_R, GP_RUOLI, the save bit in step (PERSONALIZZATO and ORIGINALE)'


def test_roles_row_from_the_start():
    """As a player: from the program's start (the default), LEFT on the row = SI: GP_RUOLI 1; RIGHT = NO: 0."""
    m, why = _machine()
    if not m:
        return True, why
    d = m.syms['difficulty']
    n, ru, _ = _rows_of(m)
    m.wr(0x3D0000, struct.pack('<HH', 0, n + 1 + ru))
    m.wr(B2 + d['SYMS.MENU_'][1] + 0xC, struct.pack('<I', 0x3D0000))
    seq = [(m.state()['r'], m.state()['gp'])]
    for bit in (0x40, 0x80):
        m.wr(B2 + d['SYMS.D7_'][1], bytes([bit]))
        m.call('gm_pg', until=B1 + d['SYMS.DRAWITEM'][1])
        seq.append((m.state()['r'], m.state()['gp']))
    assert seq == [(D, 1 - D), (0, 1), (1, 0)], seq
    return True, f'start (GM_R, GP_RUOLI) {seq[0]}, LEFT -> {seq[1]}, RIGHT -> {seq[2]}'


def test_predefiniti_resets_roles_to_the_default():
    """gm_reset from RUOLI = the non-default choice: PERSONALIZZATO -> GM_R = RUOLI_DEFAULT, GP_RUOLI = 1 - it, the bit in
    step, the CPU words 0; ORIGINALE (the parked values reset) -> GM_R = RUOLI_DEFAULT, GP_RUOLI 0."""
    m, why = _machine()
    if not m:
        return True, why
    out = []
    for w in (0, 1):
        m = _M()
        m.cc((1, 1))
        m.wr(m.band + gameplay.GM_R_OFF, struct.pack('<H', 1 - D))
        m.call('gm_sync', ebp=m.band)
        m.call('gm_apply', ebp=m.band, eax=w)
        assert m.state()['r'] == 1 - D and m.state()['bit'] == D, m.state()
        _reset(m)
        s = m.state()
        assert s == dict(w=w, r=D, gp=0 if w else 1 - D, bit=1 - D, shbit=1 - D, u0=0), (w, s)
        assert m.cc() == ((1, 1) if w else (0, 0)), (w, m.cc())
        out.append(f'{"ORIGINALE" if w else "PERSONALIZZATO"}: GM_R {s["r"]}, GP_RUOLI {s["gp"]}')
    return True, '; '.join(out)


def test_save_keeps_roles_across_a_default_change():
    """MC 16/11: the saved bit is absolute. The item as THIS build saves it with RUOLI NO and with RUOLI SI (GM_R set, gm_sync;
    the 5 bytes read back), loaded (gm_load) into the exe built with the OTHER RUOLI_DEFAULT (ALT) and into this one: NO stays
    NO, SI stays SI, in both. ALT's own start values are its default's (it IS the other build)."""
    m, why = _machine()
    if not m:
        return True, why
    a, why = _machine(ALT())
    if not a:
        return True, why
    s0 = a.state()
    if (s0['r'], s0['gp'], s0['bit'], s0['shbit']) != (1 - D, D, D, D):
        return False, f'{ALT()} is not a RUOLI_DEFAULT = {1 - D} build (start {s0}): rebuild the fixtures'
    out = []
    for r in (1, 0):
        m = _M()
        m.wr(m.band + gameplay.GM_R_OFF, struct.pack('<H', r))
        m.call('gm_sync', ebp=m.band)
        item = m.rd(m.band + gameplay.GM_W_OFF, 5)
        assert item[2] >> 7 == 1 - r, item.hex()
        for exe in (ALT(), EXE()):
            x = _M(exe)
            x.wr(x.band + gameplay.GM_W_OFF, item)
            x.call('gm_load')
            s = x.state()
            assert s['r'] == r and s['gp'] == 1 - r and s['bit'] == 1 - r, (exe, r, s)
        out.append(f'saved {"NO" if r else "SI"} (item {item.hex()}) -> {"NO" if r else "SI"} under default {"SI" if D else "NO"} and under default {"NO" if D else "SI"}')
    x = _M(ALT())                                          # (and ALT's first new career = ITS default)
    x.call('gm_new')
    assert x.state() == s0, x.state()
    return True, '; '.join(out)


def test_ruoli_si_test_build():
    """GM_RUOLI_SI=1 (the traits pieces' test switch; HT_GAMEPLAY_EXE_SI, else c/REL42rusi): the program starts with RUOLI SI -
    GM_R 0, GP_RUOLI 1, the item's and the session copy's bit set, so the first new career keeps SI - and nothing else moves:
    PREDEFINITI still gives RUOLI_DEFAULT, a zeroed item (an old save) still loads NO, the code is the release build's
    (the two bands differ only in the 4 start bytes)."""
    m, why = _machine()
    if not m:
        return True, why
    x, why = _machine(SI_EXE())
    if not x:
        return True, why
    s0 = x.state()
    if s0 != dict(w=0, r=0, gp=1, bit=1, shbit=1, u0=0):
        return False, f'{SI_EXE()} is not a GM_RUOLI_SI build (start {s0}): rebuild the fixtures'
    import swreg
    n = swreg.GAMEPLAY_END - swreg.GAMEPLAY_AT
    a, b = m.rd(m.band, n), x.rd(x.band, n)
    diff = [i for i in range(n) if a[i] != b[i]]
    o = gameplay
    assert set(diff) <= {o.GM_U_OFF, o.GM_R_OFF, o.GP_RUOLI_OFF, o.GM_SH_OFF + 2}, [hex(i) for i in diff]
    x.call('gm_new')
    assert x.state() == s0, x.state()
    _reset(x)
    s = x.state()
    assert (s['r'], s['gp'], s['bit']) == (D, 1 - D, 1 - D), s
    x = _M(SI_EXE())
    x.wr(x.band + o.GM_W_OFF, bytes(5))
    x.call('gm_load')
    s = x.state()
    assert (s['r'], s['gp'], s['bit']) == (1, 0, 0), s
    return True, f'start GM_R 0, GP_RUOLI 1; a new career keeps SI; PREDEFINITI -> GM_R {D}; an old save -> NO; the band differs from the release build in {len(diff)} start bytes'


def test_options_row_fire_opens_the_obj3_page():
    """gm_tog (the OPTIONS row) with FIRE on PERSONALIZZATO, up to its jump to the game's ShowMenu: A6 = the page image in obj3,
    filled (the title's pointer set); GM_W unchanged."""
    m, why = _machine()
    if not m:
        return True, why
    d = m.syms['difficulty']
    assert d['SYMS.A6_'][0] == 2 and d['SYMS.SHOW_MENU'][0] == 1
    m.wr(B2 + d['SYMS.D7_'][1], bytes([0x20]))
    m.call('gm_tog', until=B1 + d['SYMS.SHOW_MENU'][1])
    a6 = struct.unpack('<I', m.rd(B2 + d['SYMS.A6_'][1], 4))[0]
    title = struct.unpack('<I', m.rd(a6 + 32, 4))[0]            # (the header 16 B + the title entry's 8 words)
    assert a6 == B3 + m.g['GM_IMG3'] and title == B4 + m.g['S_GTX'] and m.state()['w'] == 0, (hex(a6), hex(title))
    return True, f'A6 = obj3+{m.g["GM_IMG3"]:#x}, the title -> S_GT (obj4 GPX)'


def _filled(img, ft, h0, stride, n, handler):
    want = bytearray(img)
    for o, k, t in ft:
        struct.pack_into('<I', want, o, (B3 if k else B4) + t)
    for i in range(n):
        struct.pack_into('<I', want, h0 + i * stride, B4 + handler)
    return bytes(want)


def test_page_image_built_in_obj3():
    """gm_fill on the exe: page 1's image in obj3 = menu_image() of the build's own labels with every pointer filled (band /
    obj3 targets), gm_pg on every value row (not the opener), RUOLI's string table = its word + the CPU rows' two strings;
    4.3: gm_open (the opener's FIRE) -> A6 = page 2's image (obj4 GPX band), filled likewise with gm_pg2 on its rows,
    HEADERS' / KEEPERS' string tables (obj4 GPX, after page 2) = GM_H / GM_K + their two strings (MC 26/11: out of obj3)."""
    m, why = _machine()
    if not m:
        return True, why
    lab = lambda mod: {k: v[1] for k, v in m.syms[mod].items()}
    dfl, spl, ccl, gkl, g = lab('difficulty'), lab('setpieces'), lab('cpucards'), lab('gkinj'), m.g
    o3 = {k: g[k + 'X'] for k in gameplay.GPX_NAMES if k + 'X' in g}
    rows, rows2 = gameplay._rows(dfl, spl, ccl, gkl, g, g['GM_TABRU3'], o3)
    n1, _, n2 = _rows_of(m)
    assert len(rows) == 7 and len(rows2) == n2
    own = {'S_BK': dfl['S_BK'], 'S_RS': dfl['S_RS'], 'dp_back': dfl['dp_back'],
           'gm_reset': g['gm_reset'], 'gm_open': g.get('gm_open'), 'gm_reset2': g.get('gm_reset2')}
    ff = lambda n: (0, o3[n]) if n in o3 else (0, own[n])
    img, ft, h0, stride = gameplay.menu_image(rows, ff, opener=bool(n2))
    assert g['GM_TABRU3'] == g['GM_IMG3'] + len(img)
    want = _filled(img, ft, h0, stride, len(rows), g['gm_pg'])
    assert m.rd(B3 + g['GM_IMG3'], len(img) + gameplay.TAB_RU_SIZE) == img + bytes(gameplay.TAB_RU_SIZE), 'the image in the exe: pointers zero'
    m.call('gm_fill', ebp=m.band)
    got = m.rd(B3 + g['GM_IMG3'], len(img))
    assert got == want, [hex(i) for i in range(len(img)) if got[i] != want[i]][:8]
    tab = m.rd(B3 + g['GM_TABRU3'], gameplay.TAB_RU_SIZE)
    cct = m.rd(B3 + ccl['TAB_R'], 14)
    assert tab == struct.pack('<IH', B4 + g['GM_R'], 0) + cct[6:] and struct.unpack('<I', cct[6:10])[0], tab.hex()
    if not n2:
        return True, f'{len(rows)} rows, image {len(img)} B at obj3+{g["GM_IMG3"]:#x}, no page 2'
    img2, ft2, h02, stride2 = gameplay.menu_image(rows2, ff, 'S_GT2', 'gm_reset2')
    assert o3['TAB_H'] == g['GM_IMG2X'] + len(img2) and g['GM_IMG2X'] == swreg.GPX_AT, 'page 2 + its tables: the GPX band'
    assert m.rd(B4 + g['GM_IMG2X'], len(img2)) == img2, 'page 2 in the exe: pointers zero'
    d = m.syms['difficulty']
    m.call('gm_open', until=B1 + d['SYMS.SHOW_MENU'][1])
    a6 = struct.unpack('<I', m.rd(B2 + d['SYMS.A6_'][1], 4))[0]
    got2, want2 = m.rd(B4 + g['GM_IMG2X'], len(img2)), _filled(img2, ft2, h02, stride2, n2, g['gm_pg2'])
    assert a6 == B4 + g['GM_IMG2X'] and got2 == want2, (hex(a6), [hex(i) for i in range(len(img2)) if got2[i] != want2[i]][:8])
    for r, (w, tb, ss) in gameplay.ROW_WORD.items():       # page 2's rows' string tables (GPX): the word + its strings
        if r in P2:                                        #  (GM_FT2 fills them; FIXED_TABS: LE fixups at patch time)
            tk = m.rd(B4 + o3[tb], 6 + 4 * len(ss))
            assert tk == struct.pack('<IH', B4 + g[w], 0) + b''.join(struct.pack('<I', B4 + o3[x]) for x in ss), (r, tk.hex())
    return True, (f'page 1: {len(rows)} rows + opener, image {len(img)} B at obj3+{g["GM_IMG3"]:#x}, {len(ft)} pointers; page 2: '
                  f'{n2} rows, image {len(img2)} B at obj4 GPX+{g["GM_IMG2X"]:#x}, A6 after gm_open')


# ---- KEEPERS (4.3 keeper skills, gkengine.py): GM_K / GP_GKSK, the item's byte 4 bit 7 (MC 23/11)
# page 2's rows: (word, GP byte, item byte with the bit (GM_U + i - 2 / GM_SH + i), its index on page 2)
ROW2 = {'keepers': (gameplay.GM_K_OFF, gameplay.GP_GKSK_OFF, 4), 'headers': (gameplay.GM_H_OFF, gameplay.GP_HDTAP_OFF, 3)}
K = {'k': 'keepers'}                                       # (the row the _km / _ks helpers read: each test runs over P2)


def _km(row='keepers'):
    m, why = _machine()
    if not m:
        return None, why
    if row not in P2:
        return None, f'SKIP: no {row.upper()} row (KEEPERS: a GKSK=1 exe; HEADERS: not GM_NOHEAD)'
    return m, ''


def _ks(m, row='keepers'):
    b, o = m.band, gameplay
    w_, gp_, ib = ROW2[row]
    return dict(w=struct.unpack('<H', m.rd(b + o.GM_W_OFF, 2))[0], k=struct.unpack('<H', m.rd(b + w_, 2))[0],
                gk=m.rd(b + gp_, 1)[0], bit=m.rd(b + o.GM_U_OFF + ib - 2, 1)[0] >> 7,
                shbit=m.rd(b + o.GM_SH_OFF + ib, 1)[0] >> 7, ru=m.state())


def _p2(fn):
    """run fn(row) for every page-2 row of the exe (HEADERS, KEEPERS); SKIP when there is none"""
    out = []
    for row in ('headers', 'keepers'):
        m, why = _km(row)
        if m:
            out.append(f'{row.upper()}: {fn(row)}')
    return True, '; '.join(out) or 'SKIP: no page-2 row'


def test_page2_rows_start_and_four_combinations():
    """Start: 0 (HEADERS NORMALI / KEEPERS BY PRICE: the word 0, the GP byte 0, no bit). Row x GAMEPLAY (gm_sync / gm_apply as
    the page and the OPTIONS row do): the GP byte (GP_HDTAP / GP_GKSK) = 1 only for 1 + PERSONALIZZATO; the bit and the session
    copy's follow the word; RUOLI untouched; back to PERSONALIZZATO the choice comes back."""
    import swreg

    def one(row):
        w_, gp_, _ = ROW2[row]
        m = _M()
        gpf = gameplay.gp_hdtap if row == 'headers' else gameplay.gp_gksk
        gl, wl = ('GP_HDTAP', 'GM_H') if row == 'headers' else ('GP_GKSK', 'GM_K')
        assert (4, m.g[gl]) == gpf() and m.g[wl] == swreg.GAMEPLAY_AT + w_
        s = _ks(m, row)
        assert (s['w'], s['k'], s['gk'], s['bit'], s['shbit']) == (0, 0, 0, 0, 0), s
        out = []
        for k in (0, 1):
            for w in (0, 1):
                m = _M()
                ru0 = m.state()
                m.wr(m.band + w_, struct.pack('<H', k))
                m.call('gm_sync', ebp=m.band)
                m.call('gm_apply', ebp=m.band, eax=w)
                s = _ks(m, row)
                assert s['gk'] == int(k == 1 and w == 0) and s['k'] == k and s['bit'] == k and s['shbit'] == k, (row, k, w, s)
                assert (s['ru']['r'], s['ru']['bit']) == (ru0['r'], ru0['bit']), (row, k, w, s['ru'], ru0)
                out.append(f'{k}x{"O" if w else "P"}->{s["gk"]}')
                if w:
                    m.call('gm_apply', ebp=m.band, eax=0)
                    s = _ks(m, row)
                    assert s['gk'] == k and s['k'] == k and s['bit'] == k, (row, k, s)
        return ' '.join(out)
    return _p2(one)


def test_page2_rows_keys():
    """gm_pg2 with the row's entry selected on page 2: RIGHT (1), RIGHT (stays), LEFT (0), FIRE, FIRE (wraps): the word, the
    GP byte and the bit in step; ORIGINALE poked: the GP byte never 1."""
    def one(row):
        m = _M()
        d = m.syms['difficulty']
        d7, menu, draw = B2 + d['SYMS.D7_'][1], B2 + d['SYMS.MENU_'][1], B1 + d['SYMS.DRAWITEM'][1]
        n2 = len(P2)
        m.wr(0x3D0000, struct.pack('<HH', 0, n2 + 1 + P2.index(row)))
        m.wr(menu + 0xC, struct.pack('<I', 0x3D0000))
        seq = []
        for w in (0, 1):
            m.wr(m.band + gameplay.GM_W_OFF, struct.pack('<H', w))
            m.wr(m.band + ROW2[row][0], struct.pack('<H', 0))
            for key, bit in (('right', 0x80), ('right', 0x80), ('left', 0x40), ('fire', 0x20), ('fire', 0x20)):
                m.wr(d7, bytes([bit]))
                m.call('gm_pg2', until=draw)
                s = _ks(m, row)
                seq.append((w, key, s['k'], s['gk'], s['bit']))
        want = [(0, 'right', 1, 1, 1), (0, 'right', 1, 1, 1), (0, 'left', 0, 0, 0), (0, 'fire', 1, 1, 1), (0, 'fire', 0, 0, 0),
                (1, 'right', 1, 0, 1), (1, 'right', 1, 0, 1), (1, 'left', 0, 0, 0), (1, 'fire', 1, 0, 1), (1, 'fire', 0, 0, 0)]
        assert seq == want, (row, seq)
        return 'RIGHT / LEFT clamp, FIRE wraps, in step'
    return _p2(one)


def test_page2_rows_load_new_career_and_reset():
    """The bit is absolute: an item with the row's bit set (HEADERS byte 3, KEEPERS byte 4, bit 7) loads 1, clear (or a zeroed
    item: older saves) 0, whatever the session had (gm_load; gm_new from the session copy). Page 2's PREDEFINITI (gm_reset2)
    -> 0 (both GAMEPLAY modes); page 1's PREDEFINITI (gm_reset) keeps page 2's rows."""
    def one(row):
        w_, _, ib = ROW2[row]
        n = 0
        for k in (0, 1):
            for w in (0, 1):
                for path in ('gm_load', 'gm_new'):
                    m = _M()
                    it = [w & 0xFF, w >> 8, 0x81, 0, 1]
                    it[ib] |= k << 7
                    item = bytes(it)
                    m.wr(m.band + w_, struct.pack('<H', 1 - k))
                    m.wr(m.band + (gameplay.GM_W_OFF if path == 'gm_load' else gameplay.GM_SH_OFF), item)
                    m.call(path)
                    s = _ks(m, row)
                    assert s['k'] == k and s['gk'] == int(k == 1 and w == 0) and s['bit'] == k and s['shbit'] == k, (row, path, k, w, s)
                    assert m.rd(m.band + gameplay.GM_W_OFF, 5) == item, (row, path, k, w)
                    n += 1
        for was in (0, 1):
            m = _M()
            m.wr(m.band + w_, struct.pack('<H', was))
            m.call('gm_sync', ebp=m.band)
            m.wr(m.band + gameplay.GM_W_OFF, bytes(5))
            m.call('gm_load')
            s = _ks(m, row)
            assert (s['k'], s['gk'], s['bit']) == (0, 0, 0), (row, was, s)
        for w in (0, 1):
            for page in (1, 2):
                m = _M()
                m.wr(m.band + w_, struct.pack('<H', 1))
                m.call('gm_sync', ebp=m.band)
                m.call('gm_apply', ebp=m.band, eax=w)
                _reset(m, page)
                s = _ks(m, row)
                want = (0, 0, 0, 0) if page == 2 else (1, int(w == 0), 1, 1)
                assert (s['k'], s['gk'], s['bit'], s['shbit']) == want, (row, w, page, s)
        return f'{n} load / new cases, zeroed item -> 0, page 2 PREDEFINITI -> 0, page 1 PREDEFINITI keeps it'
    return _p2(one)


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            print('ok', k, f())
