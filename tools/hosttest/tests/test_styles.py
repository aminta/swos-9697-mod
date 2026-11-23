"""4.3 CPU styles phase 1 (styles.py): the stubs in Unicorn against the original exe's own instructions, every language.
- H2 (`cmp AI_rand, 8` / ja): the flags `ja` reads equal the original's with no style, on every pairing but the opposition,
  and for NEUTRO / PRESSING ALTO; LANCIO LUNGO on the opposition = `cmp AI_rand, 23`; ST_H2 counts the draws 9..23 there.
- K6 x5 (`mov AI_resumePlayTimer, 15`): 15 and every flag as the original, but 12 for PRESSING ALTO on the opposition.
- bu_opp (st_bu at its head; bu_opp's ZF = 1 = MIX on for this side): ZF as the original (DF_DACT 0 / 1 / 2, every pairing)
  unless LANCIO LUNGO: ZF = 0 (MIX off).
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
        for f in (1, 2):
            exe = _build(lang, f)
            un, sn, b2n, B4 = td._load(exe)
            lab, bo, dfd = _labels(exe)
            if bytes(un.mem_read(B4 + STYLE_AT, 4)) != st.TAG:
                errs.append(f'{lang} {f}: no STYL tag at STYLE_AT')
                continue
            act = B4 + STYLE_AT + 4
            row = st.TAB[f]

            def site(at, nb, case, sa):
                out = {}
                for tag, uc, sn_, B2 in (('o', uo, so, b2o), ('n', un, sn, b2n)):
                    uc.mem_write(0, sn_)
                    td._setup(uc, sym, case, B2)
                    if tag == 'n':
                        uc.mem_write(act, bytes([sa]))
                    r = td._run(uc, at, nb, td.SPR, (0, 0), None)
                    out[tag] = (r, bytes(uc.mem_read(B2 + rp, 2)), B2)
                return out

            for pa, ca, pb, cb, pn in PAIRS:
                for sa in (0, f):
                    live = sa and pn == 'opp'
                    for rnd in (0, 8, 9, 15, 23, 24, 200, 0xFFFF):
                        case = dict(pa=pa, ca=ca, pb=pb, cb=cb, a6=td.TB, w2=((ar, '<H', rnd),))
                        h0 = struct.unpack('<I', sn[B4 + lab['ST_H2']:B4 + lab['ST_H2'] + 4])[0]   # (every run from the snapshot)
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
                        h1 = struct.unpack('<I', bytes(un.mem_read(B4 + lab['ST_H2'], 4)))[0]
                        if h1 - h0 != int(bool(live and st.H2_ORIG < rnd <= thr)):
                            errs.append(f'{lang} S{f} H2 {pn} {rnd}: ST_H2 +{h1 - h0}')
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
                    want = 0 if row[5] else zf0                 # (bu_opp ZF = 1: MIX on for the opposition; LL = 0, off)
                    if zf1 != want or not res[0][1] or not res[f][1]:
                        errs.append(f'{lang} S{f} bu_opp {pn} DACT {dact}: ZF {zf1:#x}, want {want:#x} (off: {zf0:#x})')
        # red twin: the ORIGINAL exe's K6 site with a "style" poked nowhere = 15 (the stub is the only path)
        uo.mem_write(0, so)
        td._setup(uo, sym, dict(pa=1, pb=0, a6=td.TB), b2o)
        td._run(uo, sites['K6'][0], 9, td.SPR, (0, 0), None)
        if struct.unpack('<H', bytes(uo.mem_read(b2o + rp, 2)))[0] != st.K6_ORIG:
            errs.append(f'{lang}: the original K6 site wrote something else than 15')
    assert not errs, f'{len(errs)} errors in {n} cases: ' + '; '.join(errs[:12])
    return True, f'{n} cases, {len(langs)} languages, styles LL / PA: H2 / K6 x5 / bu_opp as specified, the original elsewhere'
