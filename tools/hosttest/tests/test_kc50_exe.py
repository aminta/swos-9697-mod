"""4.3 KC50 K2 (kitcolours50-k0.md §11.2 / §12.2, MC 23/11): the exe hooks of kc50.c, run in Unicorn on a KC50=1 build
(HT_KC50_BUILD, with HOSTTEST_SYMS; none: SKIP as a PASS), against the host model kcg1.py, on the harness's real saves
(test_kc_g1.REAL) with new codes (12..49) put into some records, the career club's among them. KCOL.DAT is not read:
KC_RC = 0 (read) and KC_FAM / KC_NCAT are written as a synthetic catalogue.
- copy path (a big-cache career: [A1R] = STAGE): kc_wpre -> the buffer == kcg1.neutral, KC_PLAIN 0, KC_NCH = the
  bytes changed, live careerFileBuffer untouched;
- plain path ([A1R] = careerFileBuffer): kc_save ('KC' == kcg1.kc_of, in KC_ITEM and as SWC1's section 'KC'), then kc_write with WriteFile stubbed (it sees
  the neutral bytes; its ZF comes back to the caller), then live memory == neutral + step 2 (kcg1.restore, step 1
  off); KC_LOST = the bytes neutralised outside the career club;
- load: kc_load with SWC1's section 'KC' == kcg1.restore (steps 1 + 2) on the neutral save; no section: step 1
  only; a code past KC_NCAT: step 1 only, KC_EV 1. LoadTeamFile stubbed (it fills teamFileBuffer from the save's
  own records by [D0]): one call per distinct file, kc_probe (swe.c DBO_KCPROBE) 1 during each, 0 after;
  teamsLoaded 0 / lastLoadedExtNumber 0FFh / D0 kept at the end; the plain path runs step 1 when KC_LOST > 0."""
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
        dat = {g.key(b0, o): bytes(b0[o + 26:o + 36]) for o in rs}   # (the team files' kit bytes = b0's, by (file, ordinal))
        data = lambda a, c: dat.get((a, c))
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
        ltf_stub = stub + 0x10                          # LoadTeamFile = fill teamFileBuffer from dat for [D0], ret
        x.wr(x.lin('KC_LOADTEAM'), b'\xe9' + struct.pack('<i', ltf_stub - (x.lin('KC_LOADTEAM') + 5)))
        x.wr(ltf_stub, b'\xc3')
        tfb = x.lin('KC_TFB')
        loads = []

        def ltf(uc, addr, size, data_):
            fno = struct.unpack('<I', bytes(uc.mem_read(x.lin('KC_D0R'), 4)))[0]
            recs = {o: v for (a, o), v in dat.items() if a == fno}
            n = max(recs) + 1 if recs else 0
            img = bytearray(2 + g.TEAM * n)
            img[0:2] = struct.pack('<H', n)
            for o, v in recs.items():
                img[2 + g.TEAM * o + 26:2 + g.TEAM * o + 36] = v
            uc.mem_write(tfb, bytes(img))
            loads.append((fno, bytes(uc.mem_read(x.lin('DBO_KCPROBE'), 1))[0]))
        h2 = x.uc.hook_add(UC_HOOK_CODE, ltf, begin=ltf_stub, end=ltf_stub)
        files = len({a for a, _ in dat})
        h = x.uc.hook_add(UC_HOOK_CODE, hk, begin=stub, end=stub)
        x.call(x.lin('kc_write'))
        x.uc.hook_del(h)
        zf = x.uc.reg_read(UC_X86_REG_EFLAGS) >> 6 & 1
        want = bytearray(neut)
        ev = g.restore(want, fam, data, g.kc_of(b0), ncat, step1=other > 0)
        if other and (len(loads) != files or any(pr != 1 for _, pr in loads)):
            bad.append(f'{f}: plain path step 1: {len(loads)} LoadTeamFile calls for {files} files, kc_probe {set(p for _, p in loads)}')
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
            x.wr(x.lin('KC_TLOADED'), b'\x01\x00')
            x.wr(x.lin('KC_LASTEXT'), b'\x07')
            d0 = rnd.randrange(1 << 32)
            x.wr(x.lin('KC_D0R'), struct.pack('<I', d0))
            del loads[:]
            x.call(x.lin('kc_load'))
            want = bytearray(neut)
            g.restore(want, fam, data, kc if found else None, ncat)
            if x.rd(car, len(b0)) != bytes(want) or rd8('KC_EV') != ev_want:
                bad.append(f'{f}: load (found {found}, ev {ev_want}): memory != kcg1.restore or KC_EV {rd8("KC_EV")}')
            if (len(loads) != files or rd16('KC_NFILE') != files or any(pr != 1 for _, pr in loads)
                    or rd16('KC_TLOADED') != 0 or rd8('KC_LASTEXT') != 0xFF or rd8('DBO_KCPROBE') != 0
                    or struct.unpack('<I', x.rd(x.lin('KC_D0R'), 4))[0] != d0):
                bad.append(f'{f}: load step 1: calls {len(loads)} / NFILE {rd16("KC_NFILE")} for {files} files, probe '
                           f'{set(p for _, p in loads)}, teamsLoaded {rd16("KC_TLOADED")} lastext {rd8("KC_LASTEXT"):#x} '
                           f'kc_probe after {rd8("DBO_KCPROBE")}, D0 kept {struct.unpack("<I", x.rd(x.lin("KC_D0R"), 4))[0] == d0}')
            cases += 1
        cases += 2
        x.uc.hook_del(h2)
    if bad:
        return False, '; '.join(bad[:6])
    return True, (f'{os.path.basename(BUILD)}: {len(saves)} real saves with new codes, {cases} cases: copy path == '
                  f'kcg1.neutral (live untouched), plain path through kc_write (WriteFile sees neutral bytes, ZF kept, '
                  f'then neutral + step 2 (+ step 1 when LOST), KC_LOST = bytes outside the club), kc_load == kcg1.restore (step 1 LoadTeamFile per file, kc_probe, cache invalidated) / absent / corrupt')
