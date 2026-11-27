"""4.3 CPU styles phase 1 (styles.py): the stubs in Unicorn against the original exe's own instructions, every language.
- H2 (`cmp AI_rand, 8` / ja): the flags `ja` reads equal the original's with no style, on every pairing but the opposition,
  and for NEUTRO / PRESSING ALTO; a style on the opposition = `cmp AI_rand, h2` (its row); ST_H2 counts the draws 9..h2 there.
- K6 x5 (`mov AI_resumePlayTimer, 15`): 15 and every flag as the original, but 12 for PRESSING ALTO on the opposition.
- bu_opp (st_bu at its head; bu_opp's ZF = 1 = MIX on for this side): ZF as the original (DF_DACT 0 / 1 / 2, every pairing)
  unless LANCIO LUNGO: ZF = 0 (MIX off).
- SH (`cmp D6, 28800` / ja; `and word D0, 3` / jnz; `mov byte D1, 0Fh`), K7 (`cmp [esi + 4Ah], 800` / jb; `and word D1,
  0Eh` / jz) and SL (`mov ax, kPlayerTacklingSpeed`): the original elsewhere, the
  style's range / share mask / speed on the opposition; every style 1..6 on one exe (ST_ACT poked; ST_TAB == styles.TAB):
  the STYLE_FORCE=6 (TIRO DA FUORI) exe, the one build that links every row and knob (a release compiles TF out, MC 27/11).
- The kick-off gate (st_kick): ST_ACT live with CLASSICO too, off for SWOS++ / training / GAMEPLAY ORIGINALE; BLK_O untouched
  when DF_DACT = 0.
- Red twin: the original exe's K6 site run with a forced ST_ACT changes nothing (the stub is the only path).
Exes: STYLE_EXE_DIR (a template with {lang} and {f}: dirs of STYLE=1 STYLE_FORCE=f HOSTTEST_SYMS=1 builds), else built here."""
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
import styles as st                                             # noqa: E402
from swreg import STYLE_AT                                      # noqa: E402
import test_difficulty as td                                    # noqa: E402

ORIG = os.path.join(TOOLS, '..', 'orig')
SENT = 0x1D00000                                                # (a return address nothing maps code at: emu stops there)


_BUILT = {}                                                     # (lang, f) -> exe: one build each per process (the same
                                                                #  patch_exe twice trips trpos' DIST0 site check)


def _build(lang, f):
    d = os.environ.get('STYLE_EXE_DIR')
    if d:
        return os.path.join(d.replace('{lang}', lang).replace('{f}', str(f)), 'ITALIAN.EXE')
    if (lang, f) not in _BUILT:
        _BUILT[lang, f] = _build1(lang, f)
    return _BUILT[lang, f]


def _build1(lang, f):
    import patch
    out = tempfile.mkdtemp(prefix=f'sty_{lang}{f}_')
    os.makedirs(os.path.join(out, 'DATA'))
    keep = {k: os.environ.get(k) for k in ('STYLE', 'STYLE_FORCE', 'MODVER_TAG', 'HOSTTEST_SYMS')}
    os.environ.update(STYLE='1', STYLE_FORCE=str(f), MODVER_TAG='STYLES TEST', HOSTTEST_SYMS='1')
    if not f:                                   # (0: the row's exe, no STYLE_FORCE)
        os.environ.pop('STYLE_FORCE')
    try:
        r = patch.patch_teams(os.path.join(ORIG, 'DATA/TEAM.020'), os.path.join(out, 'DATA/TEAM.020'))
        patch.patch_exe(os.path.join(ORIG, f'{td.LANGS[lang]}.EXE'), os.path.join(out, 'ITALIAN.EXE'), r, lang)
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    return os.path.join(out, 'ITALIAN.EXE')


def _labels(exe):
    j = json.load(open(exe[:-4] + '.syms.json'))
    return {k: v[1] for k, v in j['styles'].items() if isinstance(v, list)}, j['buildup']['bu_opp'][1], \
        j['difficulty']['DF_DACT'][1]


def _flags(uc):
    from unicorn.x86_const import UC_X86_REG_EFLAGS
    return uc.reg_read(UC_X86_REG_EFLAGS) & 0x8D5


def _call(uc, at):
    """call obj4 code at `at` (linear) with a sentinel return; (eflags, esp ok)"""
    from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EFLAGS
    uc.reg_write(UC_X86_REG_ESP, td.STACK - 4)
    uc.mem_write(td.STACK - 4, struct.pack('<I', SENT))
    uc.reg_write(UC_X86_REG_EFLAGS, 0x202)
    uc.emu_start(at, SENT, count=2000)
    return _flags(uc), uc.reg_read(UC_X86_REG_ESP) == td.STACK


STY = st
FT = len(st.NAMES) - 1                                          # (TIRO DA FUORI: forced = every row + SH / SHT linked)
PAIRS = ((1, 0, 0, 0, 'opp'), (0, 0, 1, 0, 'human'), (0, 0, 0, 0, 'cc'), (1, 0, 1, 0, 'hh'))   # (pa, ca, pb, cb): A6 = TB


def test_styles():
    import lepatch
    import buildup as bu
    import difficulty as df
    errs, n = [], 0
    langs = os.environ.get('STYLE_LANGS', 'it,en,fr,de').split(',')
    for lang in langs:
        name = td.LANGS[lang]
        p = lepatch.LEPatch(os.path.join(ORIG, f'{name}.EXE'))
        s, sym = df.find(p)
        _, bsym = bu.find(p, sym)
        bu.SYMS.clear()
        bu.SYMS.update(bsym)
        sites = st.find(p)
        uo, so, b2o, _ = td._load(os.path.join(ORIG, f'{name}.EXE'))
        ar, rp = bsym['AIRAND'][1], bsym['AIRPT'][1]
        exe = _build(lang, FT)                  # (one exe: ST_ACT poked 1..6 reads the same table)
        un, sn, b2n, B4 = td._load(exe)
        lab, bo, dfd = _labels(exe)
        if bytes(un.mem_read(B4 + STYLE_AT, 4)) != st.TAG:
            errs.append(f'{lang}: no STYL tag at STYLE_AT')
            continue
        act = B4 + STYLE_AT + 4
        want_tab = bytes(v for r in st.TAB for v in list(r) + [0] * (16 - st.NCOL))
        if bytes(un.mem_read(B4 + lab['ST_TAB'], len(want_tab))) != want_tab:
            errs.append(f'{lang}: ST_TAB is not styles.TAB')
        d0, d6 = sym['D0_'][1], bsym['D6_'][1]
        cnt = lambda k: struct.unpack('<I', bytes(un.mem_read(B4 + lab[k], 4)))[0]

        def site(at, nb, case, sa):
            out = {}
            for tag, uc, sn_, B2 in (('o', uo, so, b2o), ('n', un, sn, b2n)):
                uc.mem_write(0, sn_)
                td._setup(uc, sym, case, B2)
                if tag == 'n':
                    uc.mem_write(act, bytes([sa]))
                r = td._run(uc, at, nb, td.SPR, (0, 0), None)
                out[tag] = (r, bytes(uc.mem_read(B2 + rp, 2)), B2, bytes(uc.mem_read(B2 + d0, 4)))
            return out

        for f in range(1, len(st.NAMES)):
            row = st.TAB[f]
            for pa, ca, pb, cb, pn in PAIRS:
                for sa in (0, f):
                    live = sa and pn == 'opp'
                    for rnd in (0, 8, 9, 15, 23, 24, 200, 0xFFFF):
                        case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, w2=((ar, '<H', rnd),))
                        un.mem_write(0, sn)
                        h0 = cnt('ST_H2')
                        r = site(sites['H2'], 8, case, sa)
                        n += 1
                        thr = row[3] if live else st.H2_ORIG
                        want_ja = rnd > thr
                        got = r['n'][0][2]
                        ja = not (got & 0x41)                   # (ja: CF = 0 and ZF = 0)
                        if ja != want_ja:
                            errs.append(f'{lang} S{f} H2 {pn} ST_ACT {sa} AI_rand {rnd}: ja {ja}, want {want_ja}')
                        if not live and got != r['o'][0][2]:
                            errs.append(f'{lang} S{f} H2 {pn} ST_ACT {sa} AI_rand {rnd}: flags {got:#x} vs {r["o"][0][2]:#x}')
                        if r['n'][0][0] != r['o'][0][0] or r['n'][0][1] != r['o'][0][1]:
                            errs.append(f'{lang} S{f} H2 {pn} {rnd}: registers / esp not the original\'s')
                        if cnt('ST_H2') - h0 != int(bool(live and st.H2_ORIG < rnd <= thr)):
                            errs.append(f'{lang} S{f} H2 {pn} {rnd}: ST_H2 +{cnt("ST_H2") - h0}')
                    for i, o in enumerate(sites['K6']):
                        case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB)
                        r = site(o, 9, case, sa)
                        n += 1
                        want = row[4] if live else st.K6_ORIG
                        got = struct.unpack('<H', r['n'][1])[0]
                        if got != want or struct.unpack('<H', r['o'][1])[0] != st.K6_ORIG:
                            errs.append(f'{lang} S{f} K6#{i} {pn} ST_ACT {sa}: {got}, want {want}')
                        if r['n'][0] != r['o'][0]:
                            errs.append(f'{lang} S{f} K6#{i} {pn} ST_ACT {sa}: registers / flags not the original\'s '
                                        f'{r["n"][0]} vs {r["o"][0]}')
                    # SH range: `cmp D6, 28800` / ja
                    thr = row[6] * 200 if live and row[6] else st.SH_ORIG
                    for v6 in (0, 12800, 28800, 28801, 30000, 39200, 39201, 0xFFFFFFFF):
                        case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, w2=((d6, '<I', v6),))
                        un.mem_write(0, sn)
                        h0 = cnt('ST_SH')
                        r = site(sites['SH'], 10, case, sa)
                        n += 1
                        got = r['n'][0][2]
                        if (not (got & 0x41)) != (v6 > thr):
                            errs.append(f'{lang} S{f} SH {pn} ST_ACT {sa} D6 {v6}: ja {not (got & 0x41)}, want {v6 > thr}')
                        if not live and got != r['o'][0][2]:
                            errs.append(f'{lang} S{f} SH {pn} ST_ACT {sa} D6 {v6}: flags {got:#x} vs {r["o"][0][2]:#x}')
                        if r['n'][0][:2] != r['o'][0][:2]:
                            errs.append(f'{lang} S{f} SH {pn} {v6}: registers / esp not the original\'s')
                        if cnt('ST_SH') - h0 != int(bool(live and st.SH_ORIG < v6 <= thr)):
                            errs.append(f'{lang} S{f} SH {pn} {v6}: ST_SH +{cnt("ST_SH") - h0}')
                    # SH share: `and word D0, 3` / jnz
                    m = row[7] - 1 if live and row[7] else st.SHM_ORIG
                    for v0 in range(8):
                        case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, D0_=v0 | 0x12340000)
                        r = site(sites['SHM'], 8, case, sa)
                        n += 1
                        got = r['n'][0][2]
                        if bool(got & 0x40) != ((v0 & m) == 0) or r['n'][3] != struct.pack('<I', (v0 & m) | 0x12340000):
                            errs.append(f'{lang} S{f} SHM {pn} ST_ACT {sa} D0 {v0}: ZF {bool(got & 0x40)}, D0 {r["n"][3].hex()}')
                        if not live and (got != r['o'][0][2] or r['n'][3] != r['o'][3]):
                            errs.append(f'{lang} S{f} SHM {pn} ST_ACT {sa} D0 {v0}: not the original')
                        if r['n'][0][:2] != r['o'][0][:2]:
                            errs.append(f'{lang} S{f} SHM {pn} {v0}: registers / esp not the original\'s')
                    # SHT: `mov byte D1, 0Fh` (flags kept); K7M: `and word D1, 0Eh` / jz; K7R: `cmp dword [esi + 4Ah], 800` / jb
                    d1 = sym['D1_'][1]
                    case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, D1_=0x12345678)
                    r = site(sites['SHT'], 7, case, sa)
                    n += 1
                    want = row[9] if live and row[9] else st.SHT_ORIG
                    gb = lambda B2: bytes(uo.mem_read(B2 + d1, 4)) if B2 == b2o else bytes(un.mem_read(B2 + d1, 4))
                    if gb(r['n'][2])[0] != want or gb(r['o'][2])[0] != st.SHT_ORIG or r['n'][0] != r['o'][0] or \
                            gb(r['n'][2])[1:] != gb(r['o'][2])[1:]:
                        errs.append(f'{lang} S{f} SHT {pn} ST_ACT {sa}: D1 {gb(r["n"][2]).hex()}, want {want:#x}')
                    mk = row[10] - 1 if live and row[10] else st.K7M_ORIG
                    for v1 in (0, 1, 2, 6, 8, 0xE, 0xF, 0xFFFF):
                        case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, D1_=v1)
                        r = site(sites['K7M'], 8, case, sa)
                        n += 1
                        got, vn = r['n'][0][2], struct.unpack('<H', gb(r['n'][2])[:2])[0]
                        if bool(got & 0x40) != ((v1 & mk) == 0) or vn != (v1 & mk):
                            errs.append(f'{lang} S{f} K7M {pn} ST_ACT {sa} D1 {v1}: ZF {bool(got & 0x40)}, D1 {vn}')
                        if not live and (got != r['o'][0][2] or gb(r['n'][2]) != gb(r['o'][2])):
                            errs.append(f'{lang} S{f} K7M {pn} ST_ACT {sa} D1 {v1}: not the original')
                        if r['n'][0][:2] != r['o'][0][:2]:
                            errs.append(f'{lang} S{f} K7M {pn} {v1}: registers / esp not the original\'s')
                    rr = row[11] * 100 if live and row[11] else st.K7R_ORIG
                    for dist in (0, 799, 800, 801, 1799, 1800, 1801, 0xFFFFFFFF):
                        case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, dist=dist)
                        r = site(sites['K7R'], 7, case, sa)
                        n += 1
                        got = r['n'][0][2]
                        if bool(got & 1) != (dist < rr):
                            errs.append(f'{lang} S{f} K7R {pn} ST_ACT {sa} dist {dist}: jb {bool(got & 1)}, want {dist < rr}')
                        if not live and got != r['o'][0][2]:
                            errs.append(f'{lang} S{f} K7R {pn} ST_ACT {sa} dist {dist}: flags not the original')
                        if r['n'][0][:2] != r['o'][0][:2]:
                            errs.append(f'{lang} S{f} K7R {pn} {dist}: registers / esp not the original\'s')
                    # SL: PlayerBeginTackling's `mov ax, kPlayerTacklingSpeed`, flags kept
                    case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB)
                    un.mem_write(0, sn)
                    h0 = cnt('ST_SL')
                    r = site(sites['SL'], 6, case, sa)
                    n += 1
                    want = row[8] * 8 if live and row[8] else st.SL_ORIG
                    rn, ro = r['n'][0], r['o'][0]
                    if rn[0][0] & 0xFFFF != want or ro[0][0] & 0xFFFF != st.SL_ORIG or rn[0][0] >> 16 != ro[0][0] >> 16:
                        errs.append(f'{lang} S{f} SL {pn} ST_ACT {sa}: ax {rn[0][0] & 0xFFFF}, want {want}')
                    if rn[0][1:] != ro[0][1:] or rn[1:] != ro[1:]:
                        errs.append(f'{lang} S{f} SL {pn} ST_ACT {sa}: registers / flags not the original\'s')
                    if cnt('ST_SL') - h0 != int(bool(live and row[8])):
                        errs.append(f'{lang} S{f} SL {pn}: ST_SL +{cnt("ST_SL") - h0}')
                    # F3: CpuPlayerAttemptTackle's angle gate `cmp byte D0, 224` / jl (slide), `cmp byte D0, 32` / jle (none);
                    # sla 0 = the original 32 (flags identical), a style's sla = the window -sla..+sla
                    w = row[14] if live and row[14] else 32
                    for v0 in (0, 16, 31, 32, 33, 64, 96, 128, 160, 192, 224, 225, 240, 255):
                        sv = v0 - 256 if v0 > 127 else v0
                        for key, want_f in (('SLA1', lambda fl: bool(fl & 0x80) != bool(fl & 0x800), ), ('SLA2', None)):
                            case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, D0_=v0 | 0x55AA0000)
                            un.mem_write(0, sn)
                            h0 = cnt('ST_F3')
                            r = site(sites[key], 7, case, sa)
                            n += 1
                            got = r['n'][0][2]
                            if key == 'SLA1':
                                ok_ = (bool(got & 0x80) != bool(got & 0x800)) == (sv < -w)
                                extra = live and -32 <= sv < -w
                            else:
                                ok_ = (bool(got & 0x40) or bool(got & 0x80) != bool(got & 0x800)) == (sv <= w)
                                extra = live and w < sv <= 32
                            if not ok_:
                                errs.append(f'{lang} S{f} {key} {pn} ST_ACT {sa} D0 {sv}: flags {got:#x}, window {w}')
                            if not (live and row[14]) and got != r['o'][0][2]:
                                errs.append(f'{lang} S{f} {key} {pn} ST_ACT {sa} D0 {sv}: flags {got:#x} vs {r["o"][0][2]:#x}')
                            if r['n'][0][:2] != r['o'][0][:2] or r['n'][3] != r['o'][3]:
                                errs.append(f'{lang} S{f} {key} {pn} {sv}: registers / esp / D0 not the original\'s')
                            if cnt('ST_F3') - h0 != int(bool(extra)):
                                errs.append(f'{lang} S{f} {key} {pn} {sv}: ST_F3 +{cnt("ST_F3") - h0}')
                # bu_opp: ZF; the original = the same bu_opp with ST_ACT 0
                for dact in (0, 1, 2):
                    res = {}
                    for sa in (0, f):
                        un.mem_write(0, sn)
                        td._setup(un, sym, dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB), b2n)
                        un.mem_write(B4 + dfd, bytes([dact]))
                        un.mem_write(act, bytes([sa]))
                        res[sa] = _call(un, B4 + bo)
                        n += 1
                    zf0, zf1 = res[0][0] & 0x40, res[f][0] & 0x40
                    want = 0 if row[5] and dact else zf0        # (CLASSICO: bu_opp off whatever the style)
                    if zf1 != want or not res[0][1] or not res[f][1]:
                        errs.append(f'{lang} S{f} bu_opp {pn} DACT {dact}: ZF {zf1:#x}, want {want:#x} (off: {zf0:#x})')
        # F3' (MC 27/11): slq on FISICO's row (poked 4): a slide from the new window (D0 -32 / +32) only when AI_rand & 3 == 0
        # (ST_F3 counts the ones let through); elsewhere the same as slq 0; ST_ACT 0 = the original whatever AI_rand
        fr = B4 + lab['ST_TAB'] + 16 * 4
        un.mem_write(0, sn)
        for slq in (4, 16):
            for sa in (0, 4):
                for v0 in (0, 32, 64, 96, 128, 160, 192, 224):
                    sv = v0 - 256 if v0 > 127 else v0
                    for rv in (0, 1, 3, 4, 15, 16):
                        for key in ('SLA1', 'SLA2'):
                            un.mem_write(0, sn)
                            un.mem_write(fr + 15, bytes([slq]))
                            td._setup(un, sym, dict(pa=1, ca=0, pb=0, cb=0, a6=td.TB, D0_=v0 | 0x55AA0000), b2n)
                            un.mem_write(act, bytes([sa]))
                            un.mem_write(b2n + ar, struct.pack('<H', rv))
                            h0 = cnt('ST_F3')
                            r = td._run(un, sites[key], 7, td.SPR, (0, 0), None)
                            got = r[2]
                            n += 1
                            new_w = sa and (sv == -32 if key == 'SLA1' else sv == 32)
                            let = new_w and rv & (slq - 1) == 0
                            if key == 'SLA1':
                                slide = (bool(got & 0x80) != bool(got & 0x800))
                                want = sv < -32 or bool(let)
                            else:
                                slide = not (bool(got & 0x40) or bool(got & 0x80) != bool(got & 0x800))
                                want = sv > 32 or bool(let)
                            if slide != want or cnt('ST_F3') - h0 != int(bool(let)):
                                errs.append(f"{lang} F3' slq {slq} ST_ACT {sa} {key} D0 {sv} AI_rand {rv}: slide {slide}, "
                                            f"want {want}, ST_F3 +{cnt('ST_F3') - h0}")
        un.mem_write(fr + 15, bytes([st.TAB[4][15]]))
        # the kick-off gate split (Davide 24/11: styles with every DRIBBLING setting, CLASSICO included): ST_ACT = the
        # style unless SWOS++, a training game or GAMEPLAY ORIGINALE; BLK_O touched only under NUOVO / PERSONALIZZATO
        import controls
        import gkinj
        j = json.load(open(exe[:-4] + '.syms.json'))
        swpp, trg = controls.locate(p)['SWOSPP'], gkinj.find(p)['TRG']
        gmw, ddr, blko = j['gameplay']['GM_W'][1], j['difficulty']['DF_DR'][1], j['difficulty']['BLK_O'][1]
        base = lambda o: {1: td.B1, 2: b2n}[o[0]] + o[1]          # (SWOSPP obj1, TRG obj2)
        for dr in (0, 1, 2):
            for pp in (0xFF, 0):
                for tg in (0, 1):
                    for gm in (0, 1):
                        un.mem_write(0, sn)
                        td._setup(un, sym, dict(pa=1, pb=0, a6=td.TB), b2n)
                        un.mem_write(base(swpp), bytes([pp]))
                        un.mem_write(base(trg), struct.pack('<H', tg))
                        un.mem_write(B4 + gmw, struct.pack('<H', gm))
                        un.mem_write(B4 + ddr, struct.pack('<H', dr))
                        b0 = bytes(un.mem_read(B4 + blko, 32))
                        ok = _call(un, B4 + lab['st_kick'])[1]
                        n += 1
                        sa, dact = un.mem_read(act, 1)[0], un.mem_read(B4 + dfd, 1)[0]
                        want = FT if pp == 0xFF and not tg and not gm else 0
                        if not ok or sa != want:
                            errs.append(f'{lang} kick DR {dr} SWOS++ {pp:#x} TRG {tg} GM {gm}: ST_ACT {sa}, want {want}')
                        if want and dact != dr:
                            errs.append(f'{lang} kick DR {dr}: DF_DACT {dact}')
                        if not dact and bytes(un.mem_read(B4 + blko, 32)) != b0:
                            errs.append(f'{lang} kick DR {dr} DACT 0: BLK_O touched')
        # F2 (MC 26/11; 27/11 at K5's site): difficulty's `call df_slide` -> st_dsl. CLASSICO + A6 the opposition: the jump
        # after it = distance > 200 x slr / 16; else the flags df_slide gives (= the original 200 with CLASSICO); ST_F2
        # counts 200 < distance <= r. NUOVO: df_slide's BLK_O path untouched (flags = the ST_ACT 0 run of the same exe).
        rowa = B4 + lab['ST_TAB'] + 16
        for slr in (24, 32):
            un.mem_write(0, sn)
            for pa_, ca_, pb_, cb_, pn in PAIRS:
                for dr in (0, 1):
                    for dist in (0, 199, 200, 201, 299, 300, 301, 399, 400, 401, 0xFFFFFFFF):
                        res = {}
                        for sa in (0, 1):
                            un.mem_write(0, sn)
                            un.mem_write(rowa + 13, bytes([slr]))
                            td._setup(un, sym, dict(pa=pa_, ca=ca_, pb=pb_, cb=cb_, a6=td.TB, dist=dist), b2n)
                            un.mem_write(B4 + dfd, bytes([dr]))
                            un.mem_write(act, bytes([sa]))
                            h0 = cnt('ST_F2')
                            res[sa] = (td._run(un, s['SL'], 7, td.SPR, (0, 0), None), cnt('ST_F2') - h0)
                            n += 1
                        live = dr == 0 and pn == 'opp'
                        rr = 200 * slr // 16 if live else None
                        (r1, c1), (r0, c0) = res[1], res[0]
                        if live:
                            ja = not (r1[2] & 1) and not (r1[2] & 0x40)
                            if ja != (dist > rr):
                                errs.append(f'{lang} F2 slr {slr} {pn} dist {dist}: ja {ja}, want {dist > rr}')
                            if c1 != int(200 < dist <= rr):
                                errs.append(f'{lang} F2 slr {slr} {pn} dist {dist}: ST_F2 +{c1}')
                        elif r1[2] != r0[2] or c1:
                            errs.append(f'{lang} F2 slr {slr} {pn} DR {dr} dist {dist}: flags {r1[2]:#x} vs {r0[2]:#x} (ST_ACT 0), ST_F2 +{c1}')
                        if r1[:2] != r0[:2] or c0:
                            errs.append(f'{lang} F2 slr {slr} {pn} DR {dr} dist {dist}: registers / esp differ, ST_F2 (ST_ACT 0) +{c0}')
                    if dr == 0:                                  # (red twin: CLASSICO ST_ACT 0 = the original exe's 200 gate)
                        for dist in (200, 201):
                            o = site(s['SL'], 7, dict(pa=pa_, ca=ca_, pb=pb_, cb=cb_, a6=td.TB, dist=dist), 0)
                            n += 1
                            if o['n'][0][2] != o['o'][0][2]:
                                errs.append(f'{lang} F2 {pn} dist {dist}: ST_ACT 0 flags != the original exe')
        un.mem_write(rowa + 13, bytes([st.TAB[1][13]]))
        # F3's two sites: no LE fixup left in the replaced 7 B (the original's D0 operand), the jl / jle kept
        import lepatch as lp_
        bp = lp_.LEPatch(exe)
        fx = {(so, s_) for so, s_, *_ in bp.le.fixups()}
        for key in ('SLA1', 'SLA2'):
            if any((1, sites[key] + k) in fx for k in range(2, 7)):    # (+1: the call's own rel32 to the stub)
                errs.append(f'{lang} F3 {key}: an LE fixup left in the replaced bytes')
        # red twin: the ORIGINAL exe's K6 site with a "style" poked nowhere = 15 (the stub is the only path)
        uo.mem_write(0, so)
        td._setup(uo, sym, dict(pa=1, pb=0, a6=td.TB), b2o)
        td._run(uo, sites['K6'][0], 9, td.SPR, (0, 0), None)
        if struct.unpack('<H', bytes(uo.mem_read(b2o + rp, 2)))[0] != st.K6_ORIG:
            errs.append(f'{lang}: the original K6 site wrote something else than 15')
    assert not errs, f'{len(errs)} errors in {n} cases: ' + '; '.join(errs[:12])
    return True, f'{n} cases, {len(langs)} languages, 6 styles: H2 / K6 x5 / SH range + share + facing / K7 mask + radius / SL / F3 angle gate / bu_opp as specified, the original elsewhere; F2 reach at K5 (CLASSICO, the opposition only, ST_F2 = the extra ring; NUOVO / others = df_slide); F3 sites fixup-free'


def _tf_present(exe, lang, p, sites):
    """What of TIRO DA FUORI a build carries (MC 27/11: none in a release): its row strings, its TAB row, the SH / SHM / SHT
    stubs (labels) or hooks (obj1 bytes not the original's). [] = compiled out."""
    import gameplay as gp
    import lepatch
    out = []
    data = open(exe, 'rb').read()
    if gp.STYLE_OUT[lang].encode('latin-1') in data:
        out.append(f'string {gp.STYLE_OUT[lang]!r}')
    lab = _labels(exe)[0]
    out += [f'label {k}' for k in ('st_sh', 'st_shm', 'st_sht') if k in lab]
    bp = lepatch.LEPatch(exe)
    out += [f'{k} hooked' for k, nb in (('SH', 10), ('SHM', 8), ('SHT', 7)) if bp.get(1, sites[k], nb) != p.get(1, sites[k], nb)]
    un, sn, b2n, B4 = td._load(exe)
    tab = bytes(un.mem_read(B4 + lab['ST_TAB'], 16 * len(st.NAMES)))
    row = lambda r: bytes(list(r) + [0] * (16 - st.NCOL))
    if tab[:16 * (st.IN_ROW + 1)] != b''.join(row(r) for r in st.TAB[:st.IN_ROW + 1]):
        out.append('ST_TAB rows 0..IN_ROW not styles.TAB')
    if tab[16 * (st.IN_ROW + 1):16 * (st.IN_ROW + 2)] == row(st.TAB[FT]):
        out.append('TAB row TIRO DA FUORI')
    return out


def test_styles_row():
    """The GAMEPLAY page 2 row STILE AVVERSARI (gameplay.py, STYLE=1, no STYLE_FORCE; one exe per language, STYLE_LANGS):
    - start: GM_S 0 (NO), the item's bits 4..6 clear;
    - TIRO DA FUORI out of it (MC 27/11): no label string, no TAB row, no SH / SHM / SHT stub or hook in this exe (= the
      release shape); red twins: the STYLE_FORCE=6 exe shows them all, the label string appended is seen;
    - every value 0..STYLE_NV - 1 x GAMEPLAY (gm_sync, then gm_apply as the OPTIONS row): GM_S kept, the item's byte 2 bits 4..6 and the session copy's = the value, RUOLI's bit and the parked CPU cards bit untouched;
      back to PERSONALIZZATO the value comes back;
    - gm_pg2 on the row: RIGHT x8 clamps at the last value, LEFT steps back, FIRE wraps it -> 0;
    - a load: the item's bits 4..6 -> GM_S (absolute; a zeroed item, an older save, a value past the row = NO); gm_new from the session copy;
      page 2's PREDEFINITI -> NO;
    - the kick-off: ST_ACT = 0 for NO and PER CLUB (NEUTRO until the loader), 1..IN_ROW for the forced values, 0 with ORIGINALE."""
    import gameplay as gp
    import swreg
    import test_gameplay as tg
    errs, n = [], 0
    langs = os.environ.get('STYLE_LANGS', 'it,en,fr,de').split(',')
    for lang in langs:
        exe_ft = _build(lang, FT)               # (test_styles' exe when both run)
        exe = _build(lang, 0)
        # TIRO DA FUORI compiled out of the row's exe (= the release shape, MC 27/11); red twin: the STYLE_FORCE=6 exe
        # carries all of it, and the row exe's bytes + the label string are flagged
        import lepatch
        po = lepatch.LEPatch(os.path.join(ORIG, f'{td.LANGS[lang]}.EXE'))
        sit = STY.find(po)                      # (STY: `st` is test_styles_row's own state reader below)
        got = _tf_present(exe, lang, po, sit)
        n += 1
        if got:
            errs.append(f'{lang}: TIRO DA FUORI in the release-shape exe: {got}')
        red = _tf_present(exe_ft, lang, po, sit)
        n += 1
        if not all(any(w in g for g in red) for w in ('label st_sh', 'label st_sht', 'SH hooked', 'SHT hooked', 'TAB row')):
            errs.append(f'{lang} red twin (STYLE_FORCE=6): TIRO DA FUORI not all seen: {red}')
        import gameplay as gp_
        tmp = exe[:-4] + '_RED.EXE'
        open(tmp, 'wb').write(open(exe, 'rb').read() + gp_.STYLE_OUT[lang].encode('latin-1') + b'\0')
        import shutil
        shutil.copy(exe[:-4] + '.syms.json', tmp[:-4] + '.syms.json')
        red = _tf_present(tmp, lang, po, sit)
        n += 1
        if not any(g.startswith('string') for g in red):
            errs.append(f'{lang} red twin (the label string appended): not flagged: {red}')
        m = tg._M(exe)
        if 'GM_S' not in m.g:
            errs.append(f'{lang}: no GM_S in the exe (the row not built)')
            continue
        b = m.band
        if m.g['GM_S'] - swreg.GAMEPLAY_AT != gp.GM_S_OFF:
            errs.append(f'{lang}: GM_S offset')
        rd16 = lambda o: struct.unpack('<H', m.rd(b + o, 2))[0]
        ta = tg.B4 + m.g['TAB_SX']                      # (the string table in GPX: LE fixups at patch time, gameplay.FIXED_TABS)
        w_, i0 = struct.unpack('<IH', m.rd(ta, 6))
        strs = []
        for i in range(gp.STYLE_NV):
            q = struct.unpack('<I', m.rd(ta + 6 + 4 * i, 4))[0]
            strs.append(m.rd(q, 20).split(b'\0')[0].decode('latin-1'))
        n += 1
        if w_ != b + gp.GM_S_OFF or i0 != 0 or tuple(strs) != gp.STYLE_V[lang]:
            errs.append(f'{lang}: TAB_S word {w_:#x} first {i0} strings {strs}')

        def st():
            u0, sh = m.rd(b + gp.GM_U_OFF, 1)[0], m.rd(b + gp.GM_SH_OFF + 2, 1)[0]
            return dict(s=rd16(gp.GM_S_OFF), gp=rd16(gp.GM_S_OFF) if rd16(gp.GM_W_OFF) == 0 else 0, bits=(u0 >> 4) & 7,
                        shb=(sh >> 4) & 7, ru=u0 >> 7, cc=u0 & 1)
        s = st()
        if (s['s'], s['gp'], s['bits'], s['shb']) != (0, 0, 0, 0):
            errs.append(f'{lang}: start {s}')
        for v in range(gp.STYLE_NV):
            for w in (0, 1):
                m = tg._M(exe)
                ru0 = st()['ru']
                m.wr(b + gp.GM_S_OFF, struct.pack('<H', v))
                m.call('gm_sync', ebp=b)
                m.call('gm_apply', ebp=b, eax=w)
                s = st()
                n += 1
                if s['gp'] != (v if w == 0 else 0) or s['s'] != v or s['bits'] != v or s['shb'] != v or s['ru'] != ru0:
                    errs.append(f'{lang} v{v} w{w}: {s}')
                if w:
                    m.call('gm_apply', ebp=b, eax=0)
                    s = st()
                    if s['gp'] != v or s['bits'] != v:
                        errs.append(f'{lang} v{v} back to PERSONALIZZATO: {s}')
        # keys on page 2 (the row's index after HEADERS / KEEPERS)
        m = tg._M(exe)
        d = m.syms['difficulty']
        d7, menu, draw = tg.B2 + d['SYMS.D7_'][1], tg.B2 + d['SYMS.MENU_'][1], tg.B1 + d['SYMS.DRAWITEM'][1]
        rows2 = ['headers'] * ('GM_H' in m.g and 'TAB_HX' in m.g) + ['keepers'] * ('TAB_KX' in m.g) + ['oppstyle']
        n2 = len(rows2)
        m.wr(0x3D0000, struct.pack('<HH', 0, n2 + 1 + rows2.index('oppstyle')))
        m.wr(menu + 0xC, struct.pack('<I', 0x3D0000))
        seq = []
        for key, bit in [('right', 0x80)] * 8 + [('left', 0x40), ('fire', 0x20), ('fire', 0x20)]:
            m.wr(d7, bytes([bit]))
            m.call('gm_pg2', until=draw)
            seq.append(st()['s'])
            n += 1
        top = gp.STYLE_NV - 1                           # (right stops at the last value, left -1, fire +1 then wraps to NO)
        if seq != [min(i, top) for i in range(1, 9)] + [top - 1, top, 0]:
            errs.append(f'{lang} keys: {seq}')
        # load / new career / PREDEFINITI
        for v in range(gp.STYLE_NV):
            for path in ('gm_load', 'gm_new'):
                m = tg._M(exe)
                item = bytes([0, 0, 0x81 | (v << 4), 0, 1])
                m.wr(b + gp.GM_S_OFF, struct.pack('<H', 7 - v))
                m.wr(b + (gp.GM_W_OFF if path == 'gm_load' else gp.GM_SH_OFF), item)
                m.call(path)
                s = st()
                n += 1
                if s['s'] != v or s['gp'] != v or s['bits'] != v or m.rd(b + gp.GM_W_OFF, 5) != item:
                    errs.append(f'{lang} {path} v{v}: {s}')
        for v in range(gp.STYLE_NV, 8):                 # (a value past the row - TIRO DA FUORI's 7 before 27/11 - loads NO)
            m = tg._M(exe)
            m.wr(b + gp.GM_S_OFF, struct.pack('<H', 3))
            m.wr(b + gp.GM_W_OFF, bytes([0, 0, 0x81 | (v << 4), 0, 1]))
            m.call('gm_load')
            n += 1
            if st()['s'] != 0:
                errs.append(f'{lang} gm_load bits {v} (past the row): GM_S {st()["s"]}, want 0 (NO)')
        m = tg._M(exe)
        m.wr(b + gp.GM_S_OFF, struct.pack('<H', 5))
        m.call('gm_sync', ebp=b)
        m.wr(b + gp.GM_W_OFF, bytes(5))
        m.call('gm_load')
        if st()['s'] != 0:
            errs.append(f'{lang}: a zeroed item (an older save) did not load NO')
        m = tg._M(exe)
        m.wr(b + gp.GM_S_OFF, struct.pack('<H', 4))
        m.call('gm_sync', ebp=b)
        m.wr(tg.B1 + d['SYMS.DRAWITEM'][1], b'\xc3')
        m.wr(0x3D0000, struct.pack('<HH', 0, 2 * n2 + 2))
        m.wr(menu + 0xC, struct.pack('<I', 0x3D0000))
        m.call('gm_reset2')
        if (st()['s'], st()['gp'], st()['bits']) != (0, 0, 0):
            errs.append(f'{lang}: page 2 PREDEFINITI {st()}')
        # the kick-off: GM_S -> ST_ACT
        un, sn, b2n, B4 = td._load(exe)
        lab, bo, dfd = _labels(exe)
        act = B4 + STYLE_AT + 4
        import lepatch
        import difficulty as df
        p = lepatch.LEPatch(os.path.join(ORIG, f'{td.LANGS[lang]}.EXE'))
        _, sym = df.find(p)
        for v in range(gp.STYLE_NV):
            for w in (0, 1):
                un.mem_write(0, sn)
                td._setup(un, sym, dict(pa=1, pb=0, a6=td.TB), b2n)
                un.mem_write(B4 + swreg.GAMEPLAY_AT + gp.GM_W_OFF, struct.pack('<H', w))
                un.mem_write(B4 + swreg.GAMEPLAY_AT + gp.GM_S_OFF, struct.pack('<H', v))
                ok = _call(un, B4 + lab['st_kick'])[1]
                n += 1
                want = max(v - 1, 0) if w == 0 else 0
                if not ok or un.mem_read(act, 1)[0] != want:
                    errs.append(f'{lang} kick GM_S {v} GM {w}: ST_ACT {un.mem_read(act, 1)[0]}, want {want}')
    assert not errs, f'{len(errs)} errors in {n} cases: ' + '; '.join(errs[:12])
    return True, f'{n} cases, {len(langs)} languages: TIRO DA FUORI out (+ red twins) / STILE AVVERSARI start / {gp.STYLE_NV} values x GAMEPLAY / keys / load (past the row = NO) / new / PREDEFINITI / kick-off'
