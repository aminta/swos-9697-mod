"""The obj4 band map (MC 22/11): every band in swreg is disjoint from every other band and ends at or below BSS_AT, so
no band's code or data can land in swe.c's .bss or in a neighbour; and the obj4 tail is MC's A1 ruling (22/11).

A band is a NAME_AT / NAME_END pair of ints in swreg. Some bands are deliberate sub-bands of one owner's room, and
these are the only overlaps allowed (NESTED, each one checked as a full containment):
  - SLOW 0xC000..0xD000 holds the 42-drp bands DRIB1V1 / NAMEFIT / TRIAL / BOX (used only with patch.SLOW off);
  - DIFF (page 15) holds the build-up BU at its top;
  - DIFF2 holds SPX (setpieces' overflow, the DIFF2 | SPX split).
A new overlap that is not in NESTED, a band with END <= AT, or a band past BSS_AT FAILs.
  - red twins: an extra band overlapping FPORT, a band crossing BSS_AT, an empty band, a sub-band poking out of its
    owner - each one reported by bands_check;
  - A1 (MC ruling 22/11, internal/handoff/motore-fixport-plan.md "FINAL obj4 tail"): 4.3 PRESS2 + STARS, COS4
    0x2EC00..0x2F200 (Shaved 43-cos2), the 4.3 release spare 0x2F200..0x2FC00, 5.0 SWST 0x2FC00..0x31000, NTPORT
    0x31000..0x32000, E2 0x32000..0x38000, TEST_REGION 0x38000, SP_METER (8 KB) / DIFF_TC (+0x200) / DRP8D_TC /
    PRESS2_TC / CDKN above it. Modelled over this tree's swreg; a tree that already carries the A1 block (NTPORT_AT in
    swreg; a COS4-only placeholder does not count) must hold exactly those values. Bands a tree does not have yet
    (PRESS2 / STARS of 43-globals, DRP8D_TC / PRESS2_TC of 43-difficolta) are modelled at their A1 addresses. Reds: a
    test band left in the 5.0 range hits E2, and A1 with the old 16 KB SP_METER runs CDKN past BSS_AT. A1G (MC 22/11): E2 +0x1000 for swgrp, TEST_REGION 0x39000, the test bands +0x1000, CDKN
    ending at BSS_AT - rides the NTPORT link; a tree may carry A1 or A1G exactly. (A0 - SWST shrunk to 0xE00 - ruled out: E0 2846 B + E1 556 B > 3328 B.)"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import swreg

NESTED = {'DRIB1V1': 'SLOW', 'NAMEFIT': 'SLOW', 'TRIAL': 'SLOW', 'BOX': 'SLOW', 'BU': 'DIFF', 'SPX': 'DIFF2'}
# (sub-band -> its owner, MC 22/11: a new sub-band must be declared here, or its overlap FAILs)

A1 = dict(PRESS2=(0x2D000, 0x2D800), STARS=(0x2D800, 0x2EC00), COS4=(0x2EC00, 0x2F200), SWST=(0x2FC00, 0x31000),
          NTPORT=(0x31000, 0x32000), E2=(0x32000, 0x38000), SP_METER=(0x38000, 0x3A000), DIFF_TC=(0x3A000, 0x3B000),
          DRP8D_TC=(0x3B200, 0x3C000), PRESS2_TC=(0x3C000, 0x3C800), CDKN=(0x3D000, 0x3F000))
A1_TEST_REGION = 0x38000
# A1G (MC 22/11): E2 +0x1000 for Difficolta's swgrp (generic group stage) on top of A1 - rides the NTPORT link commit.
# TEST_REGION 0x39000, the test bands +0x1000; CDKN ends AT BSS_AT (allowed, zero headroom)
A1G = dict(A1, E2=(0x32000, 0x39000), SP_METER=(0x39000, 0x3B000), DIFF_TC=(0x3B000, 0x3C000), DRP8D_TC=(0x3C200, 0x3D000),
           PRESS2_TC=(0x3D000, 0x3D800), CDKN=(0x3E000, 0x40000))
A1G_TEST_REGION = 0x39000
A1_SPARE = (0x2F200, 0x2FC00)           # the 4.3 release spare: the next 4.3 band takes it before anything shifts
# A1K (MC 23/11, kitcolours50-k0.md ruling (c)): the 4.3 tail GKSK | KC50 0x2F800..0x2FF00 | DBED 0x2FF00..0x30C00, the 5.0
# reservations +0x1000 (SWST 0x30C00..0x32000, NTPORT, E2 ending at TEST_REGION 0x39000), the test bands as A1G (CDKN AT BSS_AT)
A1K = dict(A1G, GKSK=(0x2F200, 0x2F800), KC50=(0x2F800, 0x2FF00), DBED=(0x2FF00, 0x30C00), SWST=(0x30C00, 0x32000),
           NTPORT=(0x32000, 0x33000), E2=(0x33000, 0x39000))
A1K_TEST_REGION = 0x39000
# A1S (MC 23/11): STYLE 0x30C00..0x31400 (Difficolta's CPU playing styles) after DBED; the 5.0 block +0x800 more (+0x1800 vs
# A1G: SWST 0x31400..0x32800, its end no longer page-aligned), the test bands +0x800, packed down to CDKN (unchanged, AT BSS_AT)
A1S = dict(A1K, STYLE=(0x30C00, 0x31400), SWST=(0x31400, 0x32800), NTPORT=(0x32800, 0x33800), E2=(0x33800, 0x39800),
           SP_METER=(0x39800, 0x3B800), DIFF_TC=(0x3B800, 0x3C800), DRP8D_TC=(0x3CA00, 0x3D800), PRESS2_TC=(0x3D800, 0x3E000))
A1S_TEST_REGION = 0x39800
# A1D (MC 24/11): DBSC 0x31400..0x32000 (the DB editor screen: obj3 chain min 368 B on 43-int 0c5a94c) after STYLE; the 5.0
# block + TEST_REGION + every test band +0xC00 (SWST 0x32000..0x33400, 0x400-aligned again); BSS_AT 0x40000 -> 0x41000 (option
# (a): obj4 vsize +0x1000, no file pages), CDKN 0x3EC00..0x40C00 under it
A1D = dict(A1S, DBSC=(0x31400, 0x32000), SWST=(0x32000, 0x33400), NTPORT=(0x33400, 0x34400), E2=(0x34400, 0x3A400),
           SP_METER=(0x3A400, 0x3C400), DIFF_TC=(0x3C400, 0x3D400), DRP8D_TC=(0x3D600, 0x3E400), PRESS2_TC=(0x3E400, 0x3EC00),
           CDKN=(0x3EC00, 0x40C00))
A1D_TEST_REGION = 0x3A400
A1D_BSS_AT = 0x41000
# A1E (MC 24/11, 2nd DBSC ruling): DBSC 0x31400..0x32C00 (0x1800: step 4b + import / export + pid + cap 2048, everything in
# DBSC, DBED unchanged); the 5.0 block + TEST_REGION + every test band +0xC00 more (SWST 0x32C00..0x34000, 0x400-aligned);
# CDKN 0x3F800..0x41800 crosses 0x41000 -> BSS_AT 0x42000 (obj4 vsize +0x1000, no file pages)
A1E = dict(A1D, DBSC=(0x31400, 0x32C00), SWST=(0x32C00, 0x34000), NTPORT=(0x34000, 0x35000), E2=(0x35000, 0x3B000),
           SP_METER=(0x3B000, 0x3D000), DIFF_TC=(0x3D000, 0x3E000), DRP8D_TC=(0x3E200, 0x3F000), PRESS2_TC=(0x3F000, 0x3F800),
           CDKN=(0x3F800, 0x41800))
A1E_TEST_REGION = 0x3B000
A1E_BSS_AT = 0x42000
A1_BSS_AT = 0x40000                     # (A1 .. A1S: BSS_AT before DBSC)
# A1M (MC 27/11, 43-mktx): MKTHOOK 0x1300 -> 0x1B00, MKTLOAD / MKTAGE +0x800 into the PRESS2 gap (MKTAGE ends AT STARS: a reserved
# gap below linked bands is an all-zero release page, REL43g2); STYLE 0x1000, DBSC 0x1E00, HDTT 0x400 + GPX 0x500 after DBSC;
# SPARE43 0x34300..0x35000 (PRESS2's 0x800 from it at its merge); the 5.0 block from 0x35000 (the
# 5.0 line's fixed start, 43-int sizes); TEST_REGION 0x3D400 and every test band +0x2400; BSS_AT 0x44000 (CDKN 0x41C00..0x43C00)
# + P-1 (MC 29/11, 43-tmdc (c) + A3): MKTHOOK_END = MKTLOAD_AT 0x27C00 -> 0x27A60 (MKTHOOK 0x1960, MKTLOAD 0x11A0)
MKT_OLD = dict(MKTHOOK=(0x26100, 0x27400), MKTLOAD=(0x27400, 0x28400), MKTAGE=(0x28400, 0x2D000))   # (A1 .. A1E)
A1M = dict(A1E, MKTHOOK=(0x26100, 0x27A60), MKTLOAD=(0x27A60, 0x28C00), MKTAGE=(0x28C00, 0x2D800), STYLE=(0x30C00, 0x31C00),
           DBSC=(0x31C00, 0x33A00), HDTT=(0x33A00, 0x33E00), GPX=(0x33E00, 0x34300), PASSES=(0x34300, 0x34B00), BENCHX=(0x34B00, 0x35000), SWST=(0x35000, 0x36400),
           NTPORT=(0x36400, 0x37400), E2=(0x37400, 0x3D400), SP_METER=(0x3D400, 0x3F400), DIFF_TC=(0x3F400, 0x40400),
           DRP8D_TC=(0x40600, 0x41400), PRESS2_TC=(0x41400, 0x41C00), CDKN=(0x41C00, 0x43C00))
del A1M['PRESS2']                       # (no PRESS2 gap below linked bands: its 0x800 comes out of SPARE43)
A1M_TEST_REGION = 0x3D400
A1M_BSS_AT = 0x44000
# A1R (MC 28/11, KC50 room ruling): KC50 + DBED + STYLE re-split inside 0x2F800..0x31C00, nothing outside moves:
# KC50 0xC00 (K2 + step 1 measured ~1.6 KB + the match / editor parts), DBED 0xF00 (2766 B + format 4), STYLE 0x900 (~1009 IT)
A1R = dict(A1M, KC50=(0x2F800, 0x30400), DBED=(0x30400, 0x31300), STYLE=(0x31300, 0x31C00))
KC_BANDS = ('KC50', 'DBED', 'STYLE', 'DBSC', 'HDTT', 'GPX', 'BENCHX', 'PASSES')    # (A1M 27/11: HDTT / GPX / BENCHX new; MC 29/11: PASSES = SPARE43 GPX_END..BENCHX_AT, the receiver unlock; (the A1 / A1G models predate them: dropped there; A1K drops STYLE, A1S DBSC)


def bands(g):
    return sorted((g[k], g[k[:-3] + '_END'], k[:-3]) for k in g
                  if k.endswith('_AT') and isinstance(g[k], int) and isinstance(g.get(k[:-3] + '_END'), int))


def bands_check(g, nested=NESTED):
    bss, bs, bad = g['BSS_AT'], bands(g), []
    for a, e, n in bs:
        if e <= a:
            bad.append(f'{n}: empty or reversed {a:#x}..{e:#x}')
        if e > bss:
            bad.append(f'{n}: ends {e:#x} past BSS_AT {bss:#x}')
    for i, (a, e, n) in enumerate(bs):
        for b, f, m in bs[i + 1:]:
            if b >= e:                              # sorted by AT: b >= a, so b >= e = disjoint
                continue
            inner, outer = ((m, n) if a <= b and f <= e else (n, m) if b <= a and e <= f else (None, None))
            if inner is None or nested.get(inner) != outer:
                bad.append(f'{n} {a:#x}..{e:#x} overlaps {m} {b:#x}..{f:#x}')
    return bad


def a1_model(g, plan=None, tr=A1_TEST_REGION, bss=A1_BSS_AT):
    m = dict(g, TEST_REGION=tr, BSS_AT=bss)
    for k in KC_BANDS:
        if k not in (plan or A1):
            m.pop(k + '_AT', None), m.pop(k + '_END', None)
    if 'HDTT' not in (plan or A1):                  # (the pre-A1M models: the market bands at their old addresses)
        for k, (a, e) in MKT_OLD.items():
            m[k + '_AT'], m[k + '_END'] = a, e
    for k, (a, e) in (plan or A1).items():
        m[k + '_AT'], m[k + '_END'] = a, e
    if bss != A1M_BSS_AT:                           # (MC 704 (A): MKTT sits under A1M's BSS_AT 0x44000, after CDKN - the
        m.pop('MKTT_AT', None), m.pop('MKTT_END', None)   #  models with an older BSS_AT predate it)
    return m


def test_swreg_bands():
    g = dict(vars(swreg))
    bs = bands(g)
    assert len(bs) >= 40, len(bs)
    names = {n for _, _, n in bs}
    assert set(NESTED) | set(NESTED.values()) <= names, set(NESTED) - names   # a stale NESTED entry is a FAIL too
    assert bands_check(g) == [], bands_check(g)

    red = dict(g, ZZ_AT=g['FPORT_AT'] + 0x100, ZZ_END=g['FPORT_END'] + 0x100)
    assert any('overlaps' in b and 'ZZ' in b for b in bands_check(red)), bands_check(red)
    red = dict(g, ZZ_AT=g['BSS_AT'] - 0x100, ZZ_END=g['BSS_AT'] + 0x100)
    assert any('past BSS_AT' in b for b in bands_check(red)), bands_check(red)
    red = dict(g, ZZ_AT=0x3E000, ZZ_END=0x3E000)
    assert any('empty' in b for b in bands_check(red)), bands_check(red)
    red = dict(g, MKTT_AT=g['CDKN_END'] - 0x10)                    # MC 704 (A): the MKT_TEST band into CDKN
    assert any('CDKN' in b and 'MKTT' in b for b in bands_check(red)), bands_check(red)
    red = dict(g, MKTT_END=g['BSS_AT'] + 0x10)                     # ... past BSS_AT
    assert any('MKTT' in b and 'past BSS_AT' in b for b in bands_check(red)), bands_check(red)
    red = dict(g, BU_END=g['DIFF_END'] + 0x10)                     # a sub-band poking out of its owner
    assert any('BU' in b and 'overlaps' in b for b in bands_check(red)), bands_check(red)

    a1g = a1_model(g, A1G, A1G_TEST_REGION)                      # the swgrp growth, at the NTPORT link
    assert bands_check(a1g) == [] and a1g['DIFF_TC_END'] + 0x200 <= a1g['DRP8D_TC_AT'], bands_check(a1g)
    assert a1g['SP_METER_AT'] == a1g['TEST_REGION'] == a1g['E2_END'] and a1g['CDKN_END'] == a1g['BSS_AT']
    a1k = a1_model(g, A1K, A1K_TEST_REGION)                     # KC50 + DBED, the 5.0 reservations +0x1000 (MC 23/11)
    assert bands_check(a1k) == [], bands_check(a1k)
    assert (a1k['GKSK_END'], a1k['KC50_END'], a1k['DBED_END']) == (a1k['KC50_AT'], a1k['DBED_AT'], a1k['SWST_AT']) and \
        a1k['SWST_END'] - a1k['SWST_AT'] == 0x1400 and a1k['SWST_END'] % 0x1000 == 0 and \
        a1k['SP_METER_AT'] == a1k['TEST_REGION'] == a1k['E2_END'] and a1k['CDKN_END'] == a1k['BSS_AT']
    red = dict(a1k, KC50_END=0x30000)                           # KC50 past its 0x700 into DBED
    assert any('KC50' in b and 'DBED' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1k, SWST_AT=0x30800, SWST_END=0x31C00)          # the 5.0 block not moved: SWST inside DBED
    assert any('DBED' in b and 'SWST' in b for b in bands_check(red)), bands_check(red)
    a1s = a1_model(g, A1S, A1S_TEST_REGION)                     # STYLE, the 5.0 block + the test bands +0x800 (MC 23/11)
    assert bands_check(a1s) == [], bands_check(a1s)
    assert (a1s['DBED_END'], a1s['STYLE_END'] - a1s['STYLE_AT'], a1s['STYLE_END']) == (a1s['STYLE_AT'], 0x800, a1s['SWST_AT']) and \
        a1s['SWST_END'] - a1s['SWST_AT'] == 0x1400 and a1s['SP_METER_AT'] == a1s['TEST_REGION'] == a1s['E2_END'] and \
        a1s['DIFF_TC_END'] + 0x200 <= a1s['DRP8D_TC_AT'] and a1s['CDKN_END'] == a1s['BSS_AT']
    red = dict(a1s, SWST_AT=0x30C00, SWST_END=0x32000)          # the 5.0 block not moved: SWST over STYLE
    assert any('STYLE' in b and 'SWST' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1s, PRESS2_TC_END=0x3E800)                      # the packed test tail: PRESS2_TC into CDKN
    assert any('PRESS2_TC' in b and 'CDKN' in b for b in bands_check(red)), bands_check(red)
    a1d = a1_model(g, A1D, A1D_TEST_REGION, A1D_BSS_AT)          # DBSC, the 5.0 block + test bands +0xC00, BSS_AT 0x41000 (MC 24/11)
    assert bands_check(a1d) == [], bands_check(a1d)
    assert (a1d['STYLE_END'], a1d['DBSC_END'] - a1d['DBSC_AT'], a1d['DBSC_END']) == (a1d['DBSC_AT'], 0xC00, a1d['SWST_AT']) and \
        a1d['SWST_AT'] % 0x400 == 0 and a1d['SWST_END'] - a1d['SWST_AT'] == 0x1400 and \
        a1d['SP_METER_AT'] == a1d['TEST_REGION'] == a1d['E2_END'] and a1d['DIFF_TC_END'] + 0x200 <= a1d['DRP8D_TC_AT'] and \
        a1d['CDKN_END'] <= a1d['BSS_AT'] == A1D_BSS_AT and a1d['BSS_AT'] % 0x1000 == 0
    red = dict(a1d, SWST_AT=0x31400, SWST_END=0x32800)          # the 5.0 block not moved: SWST over DBSC
    assert any('DBSC' in b and 'SWST' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1d, BSS_AT=A1_BSS_AT)                           # the shift without the BSS_AT move: CDKN past the old BSS_AT
    assert any('CDKN' in b and 'past BSS_AT' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1d, ZZ_AT=0x40C00, ZZ_END=0x41200)              # a band over the NEW BSS_AT (MC 24/11)
    assert any('ZZ' in b and 'past BSS_AT 0x41000' in b for b in bands_check(red)), bands_check(red)
    a1e = a1_model(g, A1E, A1E_TEST_REGION, A1E_BSS_AT)          # DBSC 0x1800, +0xC00 more, BSS_AT 0x42000 (MC 24/11, 2nd)
    assert bands_check(a1e) == [], bands_check(a1e)
    assert (a1e['STYLE_END'], a1e['DBSC_END'] - a1e['DBSC_AT'], a1e['DBSC_END']) == (a1e['DBSC_AT'], 0x1800, a1e['SWST_AT']) and \
        a1e['SWST_AT'] % 0x400 == 0 and a1e['SWST_END'] - a1e['SWST_AT'] == 0x1400 and \
        a1e['SP_METER_AT'] == a1e['TEST_REGION'] == a1e['E2_END'] and a1e['DIFF_TC_END'] + 0x200 <= a1e['DRP8D_TC_AT'] and \
        a1e['CDKN_END'] <= a1e['BSS_AT'] == A1E_BSS_AT and a1e['BSS_AT'] % 0x1000 == 0
    red = dict(a1e, SWST_AT=0x32000, SWST_END=0x33400)          # the 5.0 block not moved: SWST over the grown DBSC
    assert any('DBSC' in b and 'SWST' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1e, BSS_AT=A1D_BSS_AT)                          # the shift without the BSS_AT move: CDKN past 0x41000
    assert any('CDKN' in b and 'past BSS_AT 0x41000' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1e, ZZ_AT=0x41800, ZZ_END=0x42200)              # a band over the NEW BSS_AT 0x42000
    assert any('ZZ' in b and 'past BSS_AT 0x42000' in b for b in bands_check(red)), bands_check(red)
    a1m = a1_model(g, A1M, A1M_TEST_REGION, A1M_BSS_AT)          # 43-mktx (MC 27/11)
    assert bands_check(a1m) == [], bands_check(a1m)
    assert (a1m['MKTHOOK_END'] - a1m['MKTHOOK_AT'], a1m['MKTAGE_END'], a1m['STYLE_END'] - a1m['STYLE_AT'],
            a1m['DBSC_END'] - a1m['DBSC_AT'], a1m['DBSC_END'], a1m['HDTT_END'], a1m['GPX_END'] - a1m['GPX_AT']) == \
        (0x1960, a1m['STARS_AT'], 0x1000, 0x1E00, a1m['HDTT_AT'], a1m['GPX_AT'], 0x500) and \
        a1m['GPX_END'] <= a1m['SWST_AT'] == 0x35000 and a1m['SWST_END'] - a1m['SWST_AT'] == 0x1400 and \
        a1m['SP_METER_AT'] == a1m['TEST_REGION'] == a1m['E2_END'] and a1m['DIFF_TC_END'] + 0x200 <= a1m['DRP8D_TC_AT'] and \
        a1m['CDKN_END'] <= a1m['BSS_AT'] == A1M_BSS_AT and a1m['BSS_AT'] % 0x1000 == 0
    red = dict(a1m, MKTAGE_END=0x2DC00)                         # MKTAGE grown into STARS
    assert any('MKTAGE' in b and 'STARS' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1m, SWST_AT=0x34000, SWST_END=0x35400)          # the 5.0 block not moved: SWST over GPX
    assert any('GPX' in b and 'SWST' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1m, SWST_AT=0x34C00)                            # the 5.0 block over BENCHX (MC 27/11 obj3 collision band)
    assert any('BENCHX' in b and 'SWST' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1m, BSS_AT=A1E_BSS_AT)                          # the shift without the BSS_AT move: CDKN past 0x42000
    assert any('CDKN' in b and 'past BSS_AT 0x42000' in b for b in bands_check(red)), bands_check(red)
    a1r = a1_model(g, A1R, A1M_TEST_REGION, A1M_BSS_AT)          # MC 28/11 re-split
    assert bands_check(a1r) == [], bands_check(a1r)
    assert (a1r['KC50_AT'], a1r['STYLE_END'], a1r['KC50_END'] - a1r['KC50_AT'], a1r['DBED_END'] - a1r['DBED_AT'],
            a1r['STYLE_END'] - a1r['STYLE_AT']) == (a1m['KC50_AT'], a1m['STYLE_END'], 0xC00, 0xF00, 0x900) and \
        all(a1r[k] == a1m[k] for k in a1m if k.endswith(('_AT', '_END')) and k[:4] not in ('KC50', 'DBED', 'STYL')), \
        're-split: only KC50 / DBED / STYLE move, inside 0x2F800..0x31C00'
    red = dict(a1r, KC50_END=0x30500)                           # KC50 grown into DBED (report, don't grow: MC 28/11)
    assert any('KC50' in b and 'DBED' in b for b in bands_check(red)), bands_check(red)
    red = dict(a1r, STYLE_END=0x31D00)                          # STYLE past its block into DBSC
    assert any('STYLE' in b and 'DBSC' in b for b in bands_check(red)), bands_check(red)
    a1 = a1_model(g)
    assert bands_check(a1) == [], bands_check(a1)
    assert a1['DIFF_TC_END'] + 0x200 <= a1['DRP8D_TC_AT'], 'TCX overflow'
    assert a1['COS4_END'] == A1_SPARE[0] and a1['SWST_AT'] == A1_SPARE[1] and a1['SWST_END'] - a1['SWST_AT'] == 0x1400
    assert a1['SP_METER_AT'] == a1['TEST_REGION'] == a1['E2_END'] and a1['CDKN_END'] <= a1['BSS_AT']
    rel = [n for a, e, n in bands(a1) if n not in A1 and e > A1['PRESS2'][0] and not A1_SPARE[0] <= a < e <= A1_SPARE[1]]
    assert rel == [], rel                                       # nothing else in the tail (a 4.3 band inside the spare
                                                                #  takes it, as A1 says: GKSK 0x2F200.., keeper skills)
    red = dict(a1, SP_METER_END=0x3C000, DIFF_TC_AT=0x3C000, DIFF_TC_END=0x3D000, DRP8D_TC_AT=0x3D200,
               DRP8D_TC_END=0x3E000, PRESS2_TC_AT=0x3E000, PRESS2_TC_END=0x3E800, CDKN_AT=0x3E800, CDKN_END=0x40800)
    assert any('CDKN' in b and 'past BSS_AT' in b for b in bands_check(red)), bands_check(red)   # SP_METER 16 KB: no fit
    red = dict(a1, DRP8D_TC_AT=0x36200, DRP8D_TC_END=0x37000)    # a test band left in the 5.0 range
    assert any('E2' in b and 'DRP8D_TC' in b for b in bands_check(red)), bands_check(red)

    carried = 'NTPORT_AT' in g                                  # a tree with the A1 block: exactly A1's values
    if carried:
        have = {k: (g[k + '_AT'], g[k + '_END']) for k in A1 if k + '_AT' in g}
        have.update({k: (g[k + '_AT'], g[k + '_END']) for k in A1E if k not in A1 and k + '_AT' in g})
        have.update({k: (g[k + '_AT'], g[k + '_END']) for k in A1M if k not in have and k + '_AT' in g})
        have.update({k: (g[k + '_AT'], g[k + '_END']) for k in A1R if k not in have and k + '_AT' in g})
        P, tr = ((A1R, A1M_TEST_REGION) if have.get('E2') == A1M['E2'] and have.get('KC50') == A1R['KC50'] else (A1M, A1M_TEST_REGION) if have.get('E2') == A1M['E2'] else (A1E, A1E_TEST_REGION) if have.get('E2') == A1E['E2'] else (A1D, A1D_TEST_REGION) if have.get('E2') == A1D['E2'] else (A1S, A1S_TEST_REGION) if have.get('E2') == A1S['E2'] else (A1K, A1K_TEST_REGION) if have.get('E2') == A1K['E2']
                 else (A1G, A1G_TEST_REGION) if have.get('E2') == A1G['E2'] else (A1, A1_TEST_REGION))
        have = {k: v for k, v in have.items() if k in P}
        assert have == {k: P[k] for k in have}, {k: (hex(v[0]), hex(v[1])) for k, v in have.items() if v != P[k]}
        assert g['TEST_REGION'] == tr and g['BSS_AT'] == (A1M_BSS_AT if P in (A1M, A1R) else A1E_BSS_AT if P is A1E else A1D_BSS_AT if P is A1D else A1_BSS_AT) and {'COS4', 'SWST', 'NTPORT', 'E2'} <= set(have), sorted(have)
    which = ('A1R' if (g.get('KC50_AT'), g.get('KC50_END')) == A1R['KC50'] else 'A1M') if g.get('E2_AT') == A1M['E2'][0] else 'A1E' if g.get('E2_AT') == A1E['E2'][0] else 'A1D' if g.get('E2_AT') == A1D['E2'][0] else 'A1S' if g.get('E2_AT') == A1S['E2'][0] else 'A1K' if g.get('E2_AT') == A1K['E2'][0] else 'A1G' if g.get('E2_END') == A1G['E2'][1] else 'A1'
    return True, (f'{len(bs)} bands disjoint (6 sub-bands) under BSS_AT {g["BSS_AT"]:#x}; 22 red twins; A1 + A1G (swgrp) + A1K (KC50 / DBED) + A1S (STYLE) + A1D (DBSC, BSS_AT 0x41000) + A1E (DBSC 0x1800, BSS_AT 0x42000) + A1M (43-mktx, BSS_AT 0x44000) + A1R (KC50 / DBED / STYLE re-split, MC 28/11) models OK'
                  + (f'; this tree carries {which} exactly' if carried
                     else '; this tree is pre-A1'))


if __name__ == '__main__':
    print(test_swreg_bands())
