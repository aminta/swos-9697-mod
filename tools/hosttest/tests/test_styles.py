"""4.3 CPU styles phase 1 (styles.py): the stubs in Unicorn against the original exe's own instructions, every language.
- H2 (`cmp AI_rand, 8` / ja): the flags `ja` reads equal the original's with no style, on every pairing but the opposition,
  and for NEUTRO / PRESSING ALTO; a style on the opposition = `cmp AI_rand, h2` (its row); ST_H2 counts the draws 9..h2 there.
- K6 x5 (`mov AI_resumePlayTimer, 15`): 15 and every flag as the original, but 12 for PRESSING ALTO on the opposition.
- bu_opp (st_bu at its head; bu_opp's ZF = 1 = MIX on for this side): ZF as the original (DF_DACT 0 / 1 / 2, every pairing)
  unless LANCIO LUNGO: ZF = 0 (MIX off).
- SH (`cmp D6, 28800` / ja; `and word D0, 3` / jnz) and SL (`mov ax, kPlayerTacklingSpeed`): the original elsewhere, the
  style's range / share mask / speed on the opposition; every style 1..6 on one exe (ST_ACT poked; ST_TAB == styles.TAB).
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


def _build(lang, f):
    d = os.environ.get('STYLE_EXE_DIR')
    if d:
        return os.path.join(d.replace('{lang}', lang).replace('{f}', str(f)), 'ITALIAN.EXE')
    import patch
    out = tempfile.mkdtemp(prefix=f'sty_{lang}{f}_')
    os.makedirs(os.path.join(out, 'DATA'))
    keep = {k: os.environ.get(k) for k in ('STYLE', 'STYLE_FORCE', 'MODVER_TAG', 'HOSTTEST_SYMS')}
    os.environ.update(STYLE='1', STYLE_FORCE=str(f), MODVER_TAG='STYLES TEST', HOSTTEST_SYMS='1')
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
        exe = _build(lang, 1)                   # (one exe: ST_ACT poked 1..6 reads the same table)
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
                        want = 1 if pp == 0xFF and not tg and not gm else 0
                        if not ok or sa != want:
                            errs.append(f'{lang} kick DR {dr} SWOS++ {pp:#x} TRG {tg} GM {gm}: ST_ACT {sa}, want {want}')
                        if want and dact != dr:
                            errs.append(f'{lang} kick DR {dr}: DF_DACT {dact}')
                        if not dact and bytes(un.mem_read(B4 + blko, 32)) != b0:
                            errs.append(f'{lang} kick DR {dr} DACT 0: BLK_O touched')
        # red twin: the ORIGINAL exe's K6 site with a "style" poked nowhere = 15 (the stub is the only path)
        uo.mem_write(0, so)
        td._setup(uo, sym, dict(pa=1, pb=0, a6=td.TB), b2o)
        td._run(uo, sites['K6'][0], 9, td.SPR, (0, 0), None)
        if struct.unpack('<H', bytes(uo.mem_read(b2o + rp, 2)))[0] != st.K6_ORIG:
            errs.append(f'{lang}: the original K6 site wrote something else than 15')
    assert not errs, f'{len(errs)} errors in {n} cases: ' + '; '.join(errs[:12])
    return True, f'{n} cases, {len(langs)} languages, 6 styles: H2 / K6 x5 / SH range + share / SL / bu_opp as specified, the original elsewhere'
