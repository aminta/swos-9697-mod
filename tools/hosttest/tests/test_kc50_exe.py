"""4.3 KC50 K2 (kitcolours50-k0.md §11.2 / §12.2, MC 23/11): the exe hooks of kc50.c, run in Unicorn on a KC50=1 build
(HT_KC50_BUILD, with HOSTTEST_SYMS; none: SKIP as a PASS), against the host model kcg1.py, on the harness's real saves
(test_kc_g1.REAL) with new codes (12..49) put into some records, the career club's among them. KCOL.DAT is not read:
KC_RC = 0 (read) and KC_FAM / KC_NCAT are written as a synthetic catalogue.
- copy path (a big-cache career: [A1R] = STAGE): kc_wpre -> the buffer == kcg1.neutral, KC_PLAIN 0, KC_NCH = the
  bytes changed, live careerFileBuffer untouched;
- plain path ([A1R] = careerFileBuffer): kc_save ('KC' == kcg1.kc_of, in KC_ITEM and as SWC1's section 'KC'), then kc_write with WriteFile stubbed (it sees
  the neutral bytes; its ZF comes back to the caller), then live memory == neutral + step 2 (kcg1.restore, step 1
  off); KC_LOST = the bytes neutralised outside the career club;
- load: kc_load with SWC1's section 'KC' == kcg1.restore (step 1 off) on the neutral save; no section: nothing; a
  code past KC_NCAT: nothing, KC_EV 1."""
import json
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import test_lrank as tl  # noqa: E402
import test_kc_g1 as tg  # noqa: E402
import kcg1 as g  # noqa: E402

BUILD = os.environ.get('HT_KC50_BUILD') or ''


def test_kc50_exe():
    if not BUILD or not os.path.exists(os.path.join(BUILD, 'ITALIAN.syms.json')):
        return True, f'SKIP: no KC50=1 build with syms (HT_KC50_BUILD={BUILD!r})'
    tl.BUILD = BUILD
    load = tl.json.load                                 # (test_lrank.Exe reads the 'lrank' syms: a KC50 build may have none)
    tl.json.load = lambda fp: dict(load(fp), lrank={})
    try:
        x = tl.Exe()
    finally:
        tl.json.load = load
    allsyms = json.load(open(os.path.join(BUILD, 'ITALIAN.syms.json')))
    x.syms = dict(allsyms.get('kc50') or {})
    if 'SWC1' in (allsyms.get('swe') or {}):
        x.syms['KC_SWC1'] = allsyms['swe']['SWC1']           # (swe.c's SWC1: 'KC' is its section)
    if 'kc_write' not in x.syms:
        return False, 'no kc50 syms (not a KC50=1 build)'
    root = os.path.join(os.path.expanduser('~'), 'swos-mod', 'internal', 'swostest')
    saves = [f for f in tg.REAL if os.path.exists(os.path.join(root, f))]
    if not saves:
        return True, 'SKIP: no harness saves on this machine'
    from unicorn.x86_const import UC_X86_REG_EFLAGS
    rnd = random.Random(2811)
    ncat = 40
    fam = [c if c <= 10 else 6 if c == 11 else rnd.randrange(11) if c < ncat else 0 for c in range(64)]
    x.wr(x.lin('KC_FAM'), bytes(fam))
    x.wr(x.lin('KC_NCAT'), struct.pack('<I', ncat))
    x.wr(x.lin('KC_RC'), b'\0')
    car, stage, a1, d1 = (x.lin(k) for k in ('KC_CAREER', 'KC_STAGE', 'KC_A1R', 'KC_D1R'))
    wf = x.lin('KC_WRITEFILE')
    rd8 = lambda k: x.rd(x.lin(k), 1)[0]
    rd16 = lambda k: struct.unpack('<H', x.rd(x.lin(k), 2))[0]
    bad, cases = [], 0
    for f in saves:
        b0 = bytearray(open(os.path.join(root, f), 'rb').read())
        ct = g.key(b0, g.CT_AT)
        rs = g.records(b0)
        for o in rs:                                   # (new codes: the career club's records and a third of the others)
            if g.key(b0, o) == ct or rnd.random() < 0.33:
                for i in rnd.sample(g.COLOUR, 3):
                    b0[o + i] = rnd.randrange(12, ncat)
        ct_codes = [b0[g.CT_AT + i] for i in g.COLOUR]
        for o in rs:                                   # (the club's copies wear careerTeam's kit, as in the game)
            if g.key(b0, o) == ct:
                for i, c in zip(g.COLOUR, ct_codes):
                    b0[o + i] = c
        neut = bytearray(b0)
        nch, other = g.neutral(neut, fam)
        # copy path
        x.wr(car, b0)
        x.wr(stage, b0)
        x.wr(a1, struct.pack('<I', stage))
        x.wr(d1, struct.pack('<I', len(b0)))
        x.call(x.lin('kc_wpre'))
        if x.rd(stage, len(b0)) != bytes(neut):
            bad.append(f'{f}: copy path: the buffer != kcg1.neutral')
        if x.rd(car, len(b0)) != bytes(b0):
            bad.append(f'{f}: copy path: live memory changed')
        if rd8('KC_PLAIN') or rd16('KC_NCH') != nch:
            bad.append(f'{f}: copy path: PLAIN {rd8("KC_PLAIN")} NCH {rd16("KC_NCH")} != {nch}')
        # plain path, through kc_write with WriteFile stubbed: it records what it sees, answers ZF = 1
        x.wr(car, b0)
        x.wr(a1, struct.pack('<I', car))
        x.wr(x.lin('KC_SWC1') + 20, b'\0' * 12)          # (no section yet: kc_save adds it)
        x.call(x.lin('kc_save'))
        sec = x.rd(x.lin('KC_SWC1') + 20, 10)
        if x.rd(x.lin('KC_ITEM'), 6) != g.kc_of(b0) or sec != struct.pack('<HH', 0x434B, 6) + g.kc_of(b0):
            bad.append(f'{f}: kc_save: KC {x.rd(x.lin("KC_ITEM"), 6).hex()} / SWC1 {sec.hex()} != {g.kc_of(b0).hex()}')
        seen = {}
        stub = x.top + 0x1F0000                         # (a code page past the objects: WriteFile = copy flag + ret)
        x.wr(wf, b'\xe9' + struct.pack('<i', stub - (wf + 5)))
        x.wr(stub, b'\x31\xc0\xc3')                     # xor eax, eax (ZF 1); ret
        from unicorn import UC_HOOK_CODE

        def hk(uc, addr, size, data):
            seen['buf'] = bytes(uc.mem_read(car, len(b0)))
        h = x.uc.hook_add(UC_HOOK_CODE, hk, begin=stub, end=stub)
        x.call(x.lin('kc_write'))
        x.uc.hook_del(h)
        zf = x.uc.reg_read(UC_X86_REG_EFLAGS) >> 6 & 1
        want = bytearray(neut)
        ev = g.restore(want, fam, lambda a, c: None, g.kc_of(b0), ncat, step1=False)
        if seen.get('buf') != bytes(neut):
            bad.append(f'{f}: plain path: WriteFile did not see the neutral bytes')
        if x.rd(car, len(b0)) != bytes(want) or ev:
            bad.append(f'{f}: plain path: live memory after the write != neutral + step 2 {ev}')
        if not zf:
            bad.append(f'{f}: plain path: WriteFile\'s ZF lost')
        if rd8('KC_PLAIN') != 1 or rd16('KC_LOST') != other:
            bad.append(f'{f}: plain path: PLAIN {rd8("KC_PLAIN")} LOST {rd16("KC_LOST")} != {other}')
        # load: careerFileBuffer = the neutral save, the cache after the fixed part (SELBASEV)
        for found, kc, ev_want in ((1, g.kc_of(b0), 0), (0, g.kc_of(b0), 0), (1, g.pack_kc([ncat] * 8), 1)):
            x.wr(car, neut)
            x.wr(x.lin('KC_SELBASE'), struct.pack('<I', car + g.FIXED))
            sw = x.lin('KC_SWC1')                       # (SWC1: header 20 B, then section 'KC' or none)
            x.wr(sw + 20, ((struct.pack('<HH', 0x434B, 6) + kc if found else b'') + b'\0' * 12)[:12])
            x.call(x.lin('kc_load'))
            want = bytearray(neut)
            if found and not ev_want:
                g.restore(want, fam, lambda a, c: None, kc, ncat, step1=False)
            if x.rd(car, len(b0)) != bytes(want) or rd8('KC_EV') != ev_want:
                bad.append(f'{f}: load (found {found}, ev {ev_want}): memory != kcg1.restore or KC_EV {rd8("KC_EV")}')
            cases += 1
        cases += 2
    if bad:
        return False, '; '.join(bad[:6])
    return True, (f'{os.path.basename(BUILD)}: {len(saves)} real saves with new codes, {cases} cases: copy path == '
                  f'kcg1.neutral (live untouched), plain path through kc_write (WriteFile sees neutral bytes, ZF kept, '
                  f'then neutral + step 2, KC_LOST = bytes outside the club), kc_load == kcg1.restore / absent / corrupt')
