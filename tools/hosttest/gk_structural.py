"""KEEPER SKILLS (gkengine.py): OFF == today and ON on unrated keepers == today, proved on the host (keeper-skills design
gates 1 + 2), plus the rated rule against a Python model (gate 3's arithmetic; the play itself = the DOSBox sits).

  internal/hosttest/.venv/bin/python tools/hosttest/gk_structural.py REF_BUILD NEW_BUILD [--trials N] [--out NAME]

REF_BUILD = this tree with GKSK unset (nothing linked), NEW_BUILD = GKSK=1; both HOSTTEST_SYMS=1, same recipe otherwise.
Differential execution (Unicorn, both exes at the same bases, ds.Mach / ds.run): the four regions
  W   AdjustPlayerSkills' goalieSkill = 0 store (10 B), every starter;
  R1  UpdatePlayerShotChanceTable's keeper path (@@goalkeeper .. its retn, run to a sentinel return address);
  R2  the point-blank goalieSkill read (9 B);
  BAND setpieces' claim-top site (`call sp_band` + nops, 8 B: CALCI PIAZZATI 0 / 1 / 2 random);
random registers / flags / memory, the keeper's records random (rated or not), GK_T entries planted at random in NEW.
Modes:
  OFF          GP_GKSK 0 (SWOS++ / training flags random too): every site equal (registers, flags, ESP / EIP, calls out,
               every byte written outside NEW's GKSK band).
  ON unrated   GP_GKSK 1, SP_OK 1, no training game, the keeper's nibbles all zero, GK_T empty: every site equal.
  ON stale     (MC 23/11: an unrated keeper never takes the claim delta path) as ON unrated, but NEW's band full: the other
               keepers' rated entries + random rows, one dropped entry (hdr 0) whose row is his shotChanceTable half the
               time: every site equal (KEEPERS on == off for him).
  ON rated     (control + model) GP_GKSK 1, SP_OK 1, a rated keeper: R1 / R2 / BAND must differ in some trials, W never
               outside the band; and NEW = the model: W's entry idx = min(7, nibble + b) (b = rnd bit + 1 + coach), R1's
               table pointer = the entry's row with every word = kGoalieSkill[sel]Table's, R2's al = the one-on-one idx,
               BAND's flags = cmp ballDefensiveZ, today's top + CLAIM[heading] - 27.
Writes internal/swostest/outcome-gate/NAME.md."""
import argparse
import json
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, HERE)

from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EFLAGS, UC_X86_REG_EAX

import diff_structural as ds
import gkengine as gk
import setpieces as sp
import swreg
from lepatch import LEPatch

B1, B2, B4 = ds.B1, ds.B2, ds.B4
ROOM = (swreg.GKSK_AT, swreg.GKSK_END)
SENT = B1 + 0x10                          # R1's return address (a run end)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref')
    ap.add_argument('new')
    ap.add_argument('--trials', type=int, default=300)
    ap.add_argument('--out', default='43gksk-structural')
    a = ap.parse_args()
    ref_exe, new_exe = os.path.join(a.ref, 'ITALIAN.EXE'), os.path.join(a.new, 'ITALIAN.EXE')
    rj, nj = (json.load(open(os.path.join(b, 'ITALIAN.syms.json'))) for b in (a.ref, a.new))
    assert 'gk_w' not in rj.get('gkengine', {}) and 'gk_w' in nj['gkengine'], 'REF = GKSK unset, NEW = GKSK=1 (HOSTTEST_SYMS=1)'
    gl = {k: v[1] for k, v in nj['gkengine'].items() if '.' not in k}
    rs, ns = ({k: v[1] for k, v in j['setpieces'].items() if '.' not in k} for j in (rj, nj))
    gp = nj['gameplay']['GP_GKSK'][1]
    trg = nj['difficulty']['SYMS.TRG'][1]
    p = LEPatch(os.path.join(HERE, '..', '..', 'orig', 'ITALIAN.EXE'))
    s, sym = gk.find(p)
    o2 = {k: v[1] for k, v in sym.items()}
    ss, sc = sp.find(p)
    band = ss['BAND']
    ri, ni = ds.images(ref_exe), ds.images(new_exe)
    kgt = struct.unpack_from('<8I', ri[2], o2['KGT_O'])          # kGoalieSkill0..7Table (relocated pointers)
    rows = [bytes(ri[2][x - B2:x - B2 + gk.ROW]) for x in kgt]
    sites = [('W', s['W'], B1 + s['W'] + 10), ('R1', s['R1'], SENT), ('R2', s['R2'], B1 + s['R2'] + 9),
             ('BAND', band, B1 + band + 8)]
    allow = lambda img, o: ((B1 + s['R1'], B1 + s['R1'] + 67), (B1 + o, B1 + o + 10), (B4, B4 + len(img[4])))
    L = [f'# KEEPER SKILLS: OFF / ON-unrated == the exe without them, structural: {a.out}', '', f'REF `{ref_exe}`  ',
         f'NEW `{new_exe}` (GKSK=1)', '']

    def prep(m, r, mode, new):
        """one machine state (the same draw in both machines); returns the model's facts"""
        pl = ds.SCR + 0x30000
        hdr, team, rec, opp = pl + 0x1000, pl + 0x400, pl + 0x2000, pl + 0x600
        m.w32(B2 + o2['A4_O'], hdr)
        gs = r.choice((r.randrange(0, 8), r.randrange(0, 10)))
        m.w8(hdr + gk.HDR_GS, gs)
        m.w32(B2 + o2['A5_O'], rec - gk.REC_IN_A5)
        pos = r.choice((0, 0, 0, r.randrange(1, 8)))
        m.w8(rec + 26, (pos << 5) | r.randrange(0, 32))
        rated = mode == 'rated' or (mode == 'off' and r.random() < 0.6)
        nib = [r.randrange(0, 8) for _ in range(7)] if rated else [0] * 7
        if rated and not any(nib):
            nib[r.randrange(7)] = r.randrange(1, 8)
        keys = [r.getrandbits(1) << 3 for _ in range(7)]
        b28 = r.getrandbits(4) << 4 | nib[0] | keys[0]
        rb = [b28] + [((nib[2 * i - 1] | keys[2 * i - 1]) << 4) | nib[2 * i] | keys[2 * i] for i in (1, 2, 3)]
        for i, v in enumerate(rb):
            m.w8(rec + 28 + i, v)
        m.w8(rec + 32, r.randrange(0, 50))
        top = B2 + o2['TOP_O']
        m.w32(B2 + o2['A4_O'], hdr if r.random() < 0.5 else hdr)  # (R1 / R2 read A4 = the header)
        a4team = r.choice((top, top + 0x91))                     # (W reads A4 as the team: compared with topTeamInGame)
        rnd = r.getrandbits(16)
        m.w16(B2 + o2['RND_O'], rnd)
        m.w32(B2 + o2['A3_O'], opp)
        ctl = r.choice((0, 1, 2, 2))
        m.w8(opp + 4, ctl)
        m.w32(B2 + o2['D0_O'], r.getrandbits(32))
        m.w32(B2 + o2['A0_O'], r.getrandbits(32))
        m.w16(B2 + sc['BDZ_O'], r.randrange(8, 40))
        m.w16(B2 + trg, 0 if mode != 'off' else r.choice((0, 0, 1)))
        m.w16(B4 + (ns if new else rs)['SP_W'], r.choice((0, 1, 2)))
        lab = ns if new else rs
        m.w8(B4 + lab['SP_OK'], 1 if mode != 'off' else r.choice((1, 1, 0)))
        prd = struct.unpack('<i', m.read(B4 + lab['PR_D'], 4))[0]
        if prd:
            m.w8(B4 + lab['SPB'] + prd, r.choice((0, 0, 1)) if mode == 'off' else 0)
        return dict(hdr=hdr, team=team, rec=rec, nib=nib, gs=gs, a4team=a4team, rnd=rnd, ctl=ctl, top=top, rated=rated,
                    pos=pos)

    def trial(site, seed, mode):
        name, o, end = site
        ms = (ds.Mach(ri, seed), ds.Mach(ni, seed))
        r = random.Random(seed)
        regs = {n: ds.rval(r) for n, _ in ds.GPR}
        fl = 0x202 | (r.getrandbits(12) & ds.FLAGS)
        st0 = r.getstate()
        facts = None
        for i, m in enumerate(ms):
            for n, rg in ds.GPR:
                m.uc.reg_write(rg, regs[n])
            m.read(ds.STACK - 0x100, 0x200)
            esp = ds.STACK
            if name == 'R1':
                esp -= 4
                m.w32(esp, SENT)
            m.uc.reg_write(UC_X86_REG_ESP, esp)
            m.uc.reg_write(UC_X86_REG_EFLAGS, fl)
            r.setstate(st0)
            facts = prep(m, r, mode, i == 1)
            if name == 'W':                                 # (W: A6 = the player's header, A4 = his team (top / bottom))
                m.w32(B2 + o2['A6_O'], facts['hdr'])
                m.w32(B2 + o2['A4_O'], facts['a4team'])
            else:                                           # (R1 / R2 / BAND: A6 = the keeper's TeamGeneralInfo)
                m.w32(B2 + o2['A6_O'], facts['team'])
        r2 = random.Random(seed + ':gk')                    # NEW's band: entries planted (OFF / rated), empty (ON unrated)
        n1 = ms[1]
        n1.w8(B4 + gp, 1 if mode != 'off' else 0)
        ent = None
        for k in range(gk.NENT):
            e = B4 + gl['GK_T'] + 16 * k
            n1.uc.mem_write(e, bytes(16))
        if mode == 'stale':                                 # (MC 23/11 twin: an UNRATED keeper never takes the delta path,
            k0 = r2.randrange(gk.NENT)                      #  KEEPERS on == off, with the band full of other keepers' rated
            for k in range(gk.NENT):                        #  entries + rows and one dropped entry whose row may be his table)
                e = B4 + gl['GK_T'] + 16 * k
                h = 0 if k == k0 else facts['hdr'] + 0x40 * (k + 1)
                n1.uc.mem_write(e, struct.pack('<I', h) + bytes(r2.randrange(0, 8) for _ in range(7)) + bytes(5))
                n1.uc.mem_write(B4 + gl['GK_R'] + gk.ROW * k, bytes(r2.getrandbits(8) for _ in range(gk.ROW)))
            if name in ('R1', 'R2', 'BAND') and r2.random() < 0.5:
                for m in ms:
                    m.w32(facts['team'] + gk.TSC, B4 + gl['GK_R'] + gk.ROW * k0)
        elif mode != 'unrated' and r2.random() < (0.5 if mode == 'off' else 1.0):
            k = r2.randrange(gk.NENT)
            ent = B4 + gl['GK_T'] + 16 * k
            idx = [r2.randrange(0, 8) for _ in range(6)]
            n1.uc.mem_write(ent, struct.pack('<I', facts['hdr']) + bytes(idx) + bytes([0xFF]) + bytes(5))
            if name in ('R1', 'BAND') and mode == 'rated':  # (R1 builds it; BAND reads the table pointer)
                n1.w32(facts['team'] + gk.TSC, B4 + gl['GK_R'] + gk.ROW * k)
                ms[0].w32(facts['team'] + gk.TSC, B4 + gl['GK_R'] + gk.ROW * k)
        for m in ms:
            m.writes.clear()
        out = []
        for m, img in zip(ms, (ri, ni)):
            log, err = ds.run(m, B1 + o, end, allow(img, o))
            out.append((ds.state(m), log, err))
        (sa, la, ea), (sb, lb, eb) = out
        diffs, model = [], []
        if ea or eb:
            diffs.append(f'run: REF {ea} / NEW {eb}')
        diffs += [f'{k} {sa[k]:#x} / {sb[k]:#x}' for k in sa if sa[k] != sb[k]]
        if [x[0] for x in la] != [x[0] for x in lb]:
            diffs.append('calls out differ')
        esp = min(sa['esp'], sb['esp'])
        for i, m in enumerate(ms):
            for adr in m.writes:
                if ds.STACK - 0x1000 <= adr < esp + 8:
                    continue
                if B4 + ROOM[0] <= adr < B4 + ROOM[1]:
                    continue
                if ms[0].read(adr, 1) != ms[1].read(adr, 1):
                    diffs.append(f'mem {adr:#x}')
        if mode == 'rated':                                 # NEW = the model
            f = facts
            if name == 'W' and f['pos'] == 0:
                b = ((f['rnd'] & 1) if f['a4team'] == f['top'] else ((f['rnd'] >> 1) & 1)) + 1 + (f['ctl'] == gk.COACH)
                want = [min(7, f['nib'][j] + b) for j in (5, 6, 4, 3, 2)]       # speed, finishing, ball control, tackling, heading
                got = None
                for k in range(gk.NENT):
                    e = n1.read(B4 + gl['GK_T'] + 16 * k, 16)
                    if struct.unpack_from('<I', e)[0] == f['hdr']:
                        got = list(e[5:10])
                if got != want:
                    model.append(f'W entry {got} want {want}')
            if name == 'R1' and ent is not None:
                e = n1.read(ent, 16)
                k = (ent - B4 - gl['GK_T']) // 16
                ptr = struct.unpack('<I', n1.read(f['team'] + gk.TSC, 4))[0]
                g7 = min(f['gs'], 7)
                idx = [g7] + list(e[5:10])
                want = b''.join(rows[idx[gk.SEL[w]]][2 * w:2 * w + 2] for w in range(gk.ROW // 2))
                if ptr != B4 + gl['GK_R'] + gk.ROW * k or n1.read(ptr, gk.ROW) != want:
                    model.append(f'R1 row ptr {ptr:#x}')
            if name == 'R2' and ent is not None and (sb['eax'] & 0xFF) != n1.read(ent + 8, 1)[0]:
                model.append(f'R2 al {sb["eax"] & 0xFF:#x}')
            if name == 'BAND' and ent is not None:
                hd = n1.read(ent + 9, 1)[0]
                spw = struct.unpack('<H', n1.read(B4 + ns['SP_W'], 2))[0]
                bdz = struct.unpack('<h', n1.read(B2 + sc['BDZ_O'], 2))[0]
                today = sp.knobs()['BAND'] if spw else gk.CLAIM_TODAY
                lim = today + gk.CLAIM[hd] - gk.CLAIM_TODAY
                jg = ((sb['flags'] >> 6) & 1) == 0 and ((sb['flags'] >> 7) & 1) == ((sb['flags'] >> 11) & 1)
                if jg != (bdz > lim):
                    model.append(f'BAND bdz {bdz} lim {lim} jg {jg}')
        return diffs, model

    modes = ('off', 'unrated', 'stale', 'rated')
    table = {}
    for site in sites:
        for mode in modes:
            bad, first, mbad, mfirst = 0, None, 0, None
            for t in range(a.trials):
                d, mo = trial(site, f'{site[0]}:{mode}:{t}', mode)
                if d:
                    bad += 1
                    first = first or d[:3]
                if mo:
                    mbad += 1
                    mfirst = mfirst or mo[:2]
            table[(site[0], mode)] = (bad, first, mbad, mfirst)
        print(site[0], [table[(site[0], m)] for m in modes], flush=True)
    ok_off = all(table[(st[0], 'off')][0] == 0 for st in sites)
    ok_un = all(table[(st[0], 'unrated')][0] == 0 for st in sites)
    ok_st = all(table[(st[0], 'stale')][0] == 0 for st in sites)
    ok_ctl = all((table[(st[0], 'rated')][0] > 0) == (st[0] != 'W') for st in sites)
    ok_mod = all(table[(st[0], 'rated')][2] == 0 for st in sites)
    L += ['## Differential execution: differing trials / trials (model mismatches)', '',
          '| site | obj1 | OFF | ON unrated | ON unrated, band full | ON rated (control) | model |', '|---|---|---|---|---|---|---|']
    for st in sites:
        c = [table[(st[0], m)] for m in modes]
        cell = lambda x: f'{x[0]}/{a.trials}' + (f' `{"; ".join(x[1])}`' if x[0] and x[1] else '')
        L.append(f'| {st[0]} | {st[1]:#x} | {cell(c[0])} | {cell(c[1])} | {cell(c[2])} | {c[3][0]}/{a.trials} | {c[3][2]}'
                 + (f' `{c[3][3]}`' if c[3][2] else '') + ' |')
    v = ok_off and ok_un and ok_st and ok_ctl and ok_mod
    L += ['', f'- OFF: {"equal everywhere" if ok_off else "FAIL"}; ON unrated: {"equal everywhere" if ok_un else "FAIL"}; '
          f'ON unrated with the band full (no delta path): {"equal everywhere" if ok_st else "FAIL"}; '
          f'control: {"R1 / R2 / BAND differ, W only in its band" if ok_ctl else "UNEXPECTED"}; model: {"exact" if ok_mod else "FAIL"}.',
          '', f'Verdict: **{"PASS" if v else "FAIL"}**', '']
    d = os.path.expanduser('~/swos-mod/internal/swostest/outcome-gate')
    open(os.path.join(d, a.out + '.md'), 'w').write('\n'.join(L))
    print('\n'.join(L))
    return v


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
