"""hdtap_check.py: 4.3 HEADERS DOUBLE TAP (tools/hdtap.py) against a Python model, on the host (Unicorn on the
relocated exe, no DOSBox; MC GO 26/11, conditions 1-7).

  internal/hosttest/.venv/bin/python tools/hosttest/hdtap_check.py BUILD_DIR

BUILD_DIR: ITALIAN.EXE + ITALIAN.syms.json of a GAMEPLAY build with the HEADERS row and the TRHD band (HOSTTEST_SYMS=1).
GP_HDTAP, GP_RUOLI's stand-in (TR_RU), SP_OK, SP_W are poked: every case runs in every mode.
- hd_front (trhead's slot 0: sp_jz / sp_head ask it "down?"): owner x latch x his attacking box x GP_HDTAP x SP_OK x
  RUOLI x CALCI PIAZZATI 0 / 1 / 2 x both teams x places of every zone kind. The tap-tap down = ZF 0, eax..edi kept,
  ebp = SPB, FK_ST untouched; every other case = tr_hdown run on an identical machine (registers, flags, FK_ST): today.
- hd_up (the two `call UpdatePlayers`), split at its own call (the callee's effect planted between the halves):
  GP_HDTAP x SP_OK x playerNumber x gameStatePl (a dead ball / half time clears) x the state (owner landed or not,
  latch, the last no-op press: none / HD_N / HD_N + 1 / 1 update ago, the counter's wrap) x the press (edge, no
  controlled player) x his state before / after (a jump: the owner; a press that did nothing: the next first press;
  a slide / a ball: never) x playerHasBall x both teams. The callee gets the caller's registers, the caller gets the
  callee's; the state words = the model's.
- D8: sp_jz's stored deltaZ and sp_head's HEADING placement agree (one verdict) for a latched owner in / out of his box.
- team (MC 27/11): per-team state - hd_st's two slots disjoint, the other team's armed slot never sends a header down.
- train (MC 27/11): training flag / practice set = the same model (hdtap has no training gate).
"""
import itertools
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, HERE)

from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EFLAGS, UC_X86_REG_EIP

import diff_structural as ds
import gameplay
import hdtap
import swreg
import trhd_check as tc

B2, B4 = ds.B2, ds.B4
SPR2 = tc.SPR + 0x400                      # (another sprite: the owner when the header is not his)
ST = hdtap.STATE


class H(tc.T):
    def __init__(self, build):
        super().__init__(build)
        import json
        sj = json.load(open(os.path.join(build, 'ITALIAN.syms.json')))
        assert 'hdtap' in sj, 'not a HEADERS DOUBLE TAP build (GAMEPLAY + HEADERS row + TRHD, HOSTTEST_SYMS=1)'
        self.H = {k: v[1] for k, v in sj['hdtap'].items()}
        at, end = hdtap.band()
        self.allowed = self.allowed + ((B4 + at, B4 + end),)
        self.gp = B4 + swreg.GAMEPLAY_AT + gameplay.GP_HDTAP_OFF
        b = bytes(self.img[4])
        u = self.H['hd_up']
        k = b.index(b'\x61\xe8', u)                    # (hd_up's popad + call UpdatePlayers: the split point)
        assert k - u < 0x100, 'hd_up: popad / call UpdatePlayers'
        self.call_at, self.after = B4 + k + 1, B4 + k + 6
        self.N = hdtap.HD_N

    def st_at(self, top):
        return B4 + self.H['HD_S'] + (0 if top else ST['HDS'])

    def put_state(self, m, top, own, upd, last, lat):
        a = self.st_at(top)
        m.w32(a + ST['S_OWN'], own)
        m.w16(a + ST['S_UPD'], upd)
        m.w16(a + ST['S_LAST'], last)
        m.w8(a + ST['S_LAT'], lat)

    def get_state(self, m, top):
        a = self.st_at(top)
        b = m.read(a, ST['HDS'])
        return (struct.unpack_from('<I', b, ST['S_OWN'])[0], struct.unpack_from('<H', b, ST['S_UPD'])[0],
                struct.unpack_from('<H', b, ST['S_LAST'])[0], b[ST['S_LAT']])

    # ------------------------------------------------------------------------------------------------- hd_front
    def t_front(self, trg=0, pr=None):
        spb = B4 + self.S['SPB']
        for ru, spw, ok, gp in itertools.product((0, 1), (0, 1, 2), (0, 1), (0, 1)):
            for top, lat, mine in itertools.product((True, False), (0, 1), (True, False)):
                for x, y, z in self.spots(top, True):
                    ms = []
                    for _ in range(2):
                        m = self.mach('front', ru, ok, trg, pr, spw)
                        m.w8(self.gp, gp)
                        self.place(m, top, x, y, 7)
                        self.put_state(m, top, tc.SPR if mine else SPR2, 0x100, 0xFFFF, lat)
                        self.put_state(m, not top, 0, 0, 0xFFFF, 0)
                        m.w8(B4 + self.S['FK_ST'], 1)
                        ms.append(m)
                    st, v, err = self.call(ms[0], self.H['hd_front'])
                    fk = ms[0].read(B4 + self.S['FK_ST'], 1)[0]
                    tap = bool(gp and ok and lat and mine and z & 2)
                    if tap:
                        good = (not st['flags'] & 0x40 and st['ebp'] == spb and fk == 1
                                and all(st[r] == v[r] for r in ('eax', 'ebx', 'ecx', 'edx', 'esi', 'edi')))
                    else:
                        st2, v2, err2 = self.call(ms[1], self.L['tr_hdown'])
                        fk2 = ms[1].read(B4 + self.S['FK_ST'], 1)[0]
                        good = not err2 and st == st2 and fk == fk2
                    self.chk(not err and good, 'hd_front', ru, spw, ok, gp, top, lat, mine, x, y, tap,
                             not st['flags'] & 0x40, fk, err)

    # ------------------------------------------------------------------------------------------------- hd_up
    def up_model(self, gp, ok, pn, gsp, state, fire, ctl, pre, post, hb, oldst):
        own, upd, last, lat = state
        if not (gp and ok and pn and gsp == 100):
            return (0, upd, 0xFFFF, 0)
        upd = (upd + 1) & 0xFFFF
        if own and oldst != 9:
            own, lat = 0, 0
        if not (fire and ctl):
            return (own, upd, last, lat)
        arm = int(last != 0xFFFF and (upd - last) & 0xFFFF <= self.N)
        if post == 9 and pre != 9:
            return (ctl, upd, 0xFFFF, arm)
        if post == 0 and not hb:
            return (own, upd, upd, lat)
        return (own, upd, 0xFFFF, lat)

    def up_run(self, m, regs, post_regs, ctl, post):
        vals = {n: 0x11110000 * (i + 1) + 0x321 for i, (n, _) in enumerate(ds.GPR)}
        vals.update(regs)
        for n, rg in ds.GPR:
            m.uc.reg_write(rg, vals[n] & 0xFFFFFFFF)
        m.uc.reg_write(UC_X86_REG_ESP, ds.STACK)
        m.uc.reg_write(UC_X86_REG_EFLAGS, 0x202)
        m.w32(ds.STACK, self.R)
        log, err = ds.run(m, B4 + self.H['hd_up'], self.call_at, self.allowed)
        a = ds.state(m)
        e1 = err or (log and 'calls out') or (a['esp'] != ds.STACK and 'esp A') or \
            (any(a[r] != vals[r] for r, _ in ds.GPR) and 'callee registers')
        if ctl:                                         # (UpdatePlayers' effect: his state after the press)
            m.w8(ctl + 0x0C, post)
        for i, (n, rg) in enumerate(ds.GPR):
            m.uc.reg_write(rg, post_regs[i])
        m.uc.reg_write(UC_X86_REG_EIP, self.after)
        log, err = ds.run(m, self.after, self.R, self.allowed)
        b = ds.state(m)
        e2 = err or (log and 'calls out') or (b['esp'] != ds.STACK + 4 and 'esp B') or \
            (any(b[n] != post_regs[i] for i, (n, _) in enumerate(ds.GPR)) and 'caller registers')
        return e1 or e2

    def t_up(self, trg=0, pr=None, sample=None):
        r = random.Random('hd_up')
        prs = [r.getrandbits(32) for _ in ds.GPR]
        lasts = lambda u: (0xFFFF, (u + 1 - self.N) & 0xFFFF, (u + 1 - self.N - 1) & 0xFFFF, u & 0xFFFF)
        full = list(itertools.product((0x1234, 0xFFFF), (0, 1), (0, 9, 3), (0, 1), (0, 1), (True, False), (0, 9, 3),
                                 (0, 9, 3), (0, 1)))
        gated = [(gp, ok, pn, gsp) for gp, ok, pn, gsp in itertools.product((0, 1), (0, 1), (0, 1), (100, 0x65))]
        for gp, ok, pn, gsp in gated:
            live = gp and ok and pn and gsp == 100
            cases = full if live else r.sample(full, 60)
            if sample:
                cases = r.sample(cases, min(sample, len(cases)))
            for upd, own_on, oldst, lat, fire, has_ctl, pre, post, hb in cases:
                for last in lasts(upd):
                    for top in (True, False):
                        m = self.mach('up', 1, ok, trg, pr)
                        m.w8(self.gp, gp)
                        team = self.top if top else self.bot
                        m.w32(B2 + self.c['A6T_O'], team)
                        m.w16(team + 4, pn)
                        m.w16(B2 + self.c['GSP_O'], gsp)
                        m.w8(team + 0x33, fire)
                        ctl = tc.SPR if has_ctl else 0
                        m.w32(team + 0x20, ctl)
                        m.w16(team + 0x28, hb)
                        if ctl:
                            m.w8(ctl + 0x0C, pre)
                        own = SPR2 if own_on else 0
                        m.w8(SPR2 + 0x0C, oldst)
                        state = (own, upd, last, lat)
                        self.put_state(m, top, *state)
                        other = (0x5555, 0x77, 0x1111, 1)
                        self.put_state(m, not top, *other)
                        err = self.up_run(m, {}, prs, ctl, post)
                        got, got2 = self.get_state(m, top), self.get_state(m, not top)
                        want = self.up_model(gp, ok, pn, gsp, state, fire, ctl, pre if ctl else 0, post, hb, oldst)
                        self.chk(not err and got == want and got2 == other, 'hd_up', gp, ok, pn, gsp, top,
                                 [hex(x) for x in state], fire, has_ctl, pre, post, hb, oldst,
                                 [hex(x) for x in got], [hex(x) for x in want], err)


    # ------------------------------------------------------------------------------------------------- per team
    def t_team(self):
        """MC 27/11 (1): the tap state is per team. hd_st gives the top and the bottom team two disjoint HDS slots
        (S_OWN..S_LAT inside HDS); hd_up never writes the other team's slot (t_up: got2 == other); hd_front reads only
        the header's own team's slot: the other slot armed for this very header (owner = him, latch 1) never sends
        his header down - tr_hdown as today. (The other words HD_CUR..HD_HB live between the halves of one hd_up call.)"""
        spb = B4 + self.S['SPB']
        sl = []
        for top in (True, False):
            m = self.mach('team')
            st, v, err = self.call(m, self.H['hd_st'], dict(esi=self.top if top else self.bot, edi=B2, ebp=spb))
            sl.append(st['ebx'])
            self.chk(not err and st['ebx'] == self.st_at(top), 'hd_st', top, hex(st['ebx']), err)
        self.chk(abs(sl[1] - sl[0]) >= ST['HDS'] > ST['S_LAT'] and ST['HDS'] > ST['S_LAST'] + 1, 'HDS slots overlap',
                 [hex(x) for x in sl])
        for ru, ok, gp in itertools.product((0, 1), (0, 1), (0, 1)):
            for top in (True, False):
                for x, y, z in self.spots(top, True):
                    ms = []
                    for _ in range(2):
                        m = self.mach('team', ru, ok)
                        m.w8(self.gp, gp)
                        self.place(m, top, x, y, 7)
                        self.put_state(m, top, 0, 0x100, 0xFFFF, 0)
                        self.put_state(m, not top, tc.SPR, 0x100, 0xFFFF, 1)
                        m.w8(B4 + self.S['FK_ST'], 1)
                        ms.append(m)
                    st, v, err = self.call(ms[0], self.H['hd_front'])
                    st2, v2, err2 = self.call(ms[1], self.L['tr_hdown'])
                    fk, fk2 = (q.read(B4 + self.S['FK_ST'], 1)[0] for q in ms)
                    self.chk(not err and not err2 and st == st2 and fk == fk2, 'hd_front other slot', ru, ok, gp, top, x, y)

    # ------------------------------------------------------------------------------------------------- training
    def t_train(self):
        """MC 27/11 (3): training / practice go through the same hook with no gate of hdtap's own: hd_front and hd_up
        (a sample) with the training flag (TRG) and a practice (PR_D: KIND 0 / 1) set = the same model as a match."""
        for trg, pr in ((1, None), (1, 0), (1, 1)):
            self.t_front(trg, pr)
            self.t_up(trg, pr, sample=12)

    # ------------------------------------------------------------------------------------------------- D8
    def t_d8(self):
        c, sk = self.c, self.spk
        ball = B2 + c['BALL_O']
        kjz = struct.unpack_from('<I', self.img[2], c['KJZ_O'])[0]
        jzn = sk['JZ'] & 0xFFFFFFFF
        for ru, spw, gp, lat, top, hd in itertools.product((0, 1), (0, 1, 2), (0, 1), (0, 1), (True, False), (0, 7)):
            for x, y, z in self.spots(top, True):
                m = self.mach('d8', ru, 1, 0, None, spw)
                m.w8(self.gp, gp)
                team, rec = self.place(m, top, x, y, 7, hd)
                self.put_state(m, top, tc.SPR, 0x100, 0xFFFF, lat)
                today = (bool(self.k['HMASK'] >> 7 & 1) and bool(z & 2)) if ru else bool(spw)
                down = today or bool(gp and lat and z & 2)
                st, v, err = self.call(m, self.S['sp_jz'])
                m.w32(B2 + c['A2_O'], ball)
                m.w32(B2 + c['A4_O'], rec)
                m.w32(ball + c['DZO'], st['eax'])
                m.w8(B4 + self.L['TR_WF'], 0)
                st2, v2, err2 = self.call(m, self.S['sp_head'])
                dz = struct.unpack('<I', m.read(ball + c['DZO'], 4))[0]
                wdz = (jzn - hd * sk['JST']) & 0xFFFFFFFF if down else kjz
                self.chk(not err and not err2 and st['eax'] == (jzn if down else kjz) and dz == wdz,
                         'D8', ru, spw, gp, lat, top, hd, x, y, hex(st['eax']), hex(dz), hex(wdz), err, err2)


def main(build):
    t = H(build)
    out = []
    for name in ('t_front', 't_up', 't_d8', 't_team', 't_train'):
        n0, b0 = t.n, t.bad
        getattr(t, name)()
        out.append(f'{name[2:]} {t.n - n0} cases, {t.bad - b0} different')
    for f in t.first:
        print('DIFF', f)
    print(f'HDTT (HD_N {t.N}, RED {hdtap.red() or "-"}): ' + '; '.join(out) + f': {"PASS" if not t.bad else "FAIL"}')
    return not t.bad


if __name__ == '__main__':
    sys.exit(0 if main(sys.argv[1]) else 1)
