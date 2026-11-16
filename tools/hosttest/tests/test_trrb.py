"""4.2 position traits, piece (4): the RB / LB half out-of-position loss (tools/trrb.c, trrb.py; notes/4.2-trrb.md), on
the static image of HT_TRRB_EXE (default: the HTW fixture, a release-recipe exe with HOSTTEST_SYMS=1; SKIP while its
build has no trrb). The game's own code runs in Unicorn (GetPlayerPrice, AdjustPlayerSkills, ScaleSkill, cseg_8FA09);
the expected values come from a model written here from the rule, not from trrb.c:

    row = (file position, slot family) in the table; slot family = the position with the highest sum of the game's fit
    table over the slot's 35 positions in the team's tactic (the first on a tie);
    full-mask row, RUOLI on, slot price < file price:  price = file - (file - max(slot price, file - file // 4)) * keep // 100

- test_trrb_grid: (a) every position x slot x tactic (18 tactics x 10 slots x 7 positions) through trrb_price, and
  the real `call GetPlayerPrice` hook for the 12 built-in tactics: the rows hit as specified, everything else the
  game's own price; the arithmetic over every file price x slot price; with GP_RUOLI 0 / SWOS++ / a training game
  everything the game's own price.
- test_trrb_adjust: (b) AdjustPlayerSkills (the percentage each ScaleSkill gets, the skills written) and the squad
  screen's read (cseg_8FA09's byte) use ONE price; a partial-mask row (poked: no such row ships) moves only its
  skills, never a computer team's, never a keeper's.
- test_trrb_badrow: (c) the build's check refuses any table that is not the approved one, with the row named.
- test_trrb_structural: the three hooked calls are `call` + a self-relative fixup into the band and nothing else of
  the four routines differs from the original exe; with HT_TRRB_OFF_EXE (a TRRB_OFF=1 build of the same tree) obj1
  differs from it ONLY in those three rel32s and the OFF exe has the original calls."""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import fixroot  # noqa: E402
import test_champ as tc  # noqa: E402
import test_registry as tr  # noqa: E402
import trrb  # noqa: E402

HOME = os.path.expanduser('~')
EXE = os.environ.get('HT_TRRB_EXE') or fixroot.fx('HTW', 'SWOS', 'ITALIAN.EXE')
OFF_EXE = os.environ.get('HT_TRRB_OFF_EXE', '')
ORIG = os.path.join(HOME, 'swos-mod', 'orig', 'ITALIAN.EXE')
BUF = 0x5100000                                 # our team file (684), the opponent's (+0x400), a game player (+0x800)
RB, LB, D, RW, LW, M, A = 1, 2, 3, 4, 5, 6, 7
NAME = {v: k for k, v in trrb.POS.items()}
HUMAN, CPU = 2, 1


class Ctx:
    def __init__(self):
        self.j = json.load(open(EXE[:-4] + '.syms.json'))['trrb']
        self.uc, self.le, self.rd = tc.static_machine(EXE)
        base = {0: tr.B1, 1: tr.B1, 2: tr.B2, 3: tr.B3, 4: tr.B4}
        self.at = lambda k: base[self.j[k][0]] + self.j[k][1]
        self.R = self.at('X.D0')
        self.band = self.at('trrb_band')
        self.uc.mem_map(BUF, 0x10000)
        self.tab0 = self.rd(self.band + trrb.ST, trrb.ROW * (len(trrb.APPROVED) + 1))
        self.rows = trrb.rows(self.tab0)
        self.fit = self.rd(self.at('X.SPQ'), 7 * 35)
        self.q2q = self.rd(self.at('X.Q2Q'), 256)
        self.gates(1)

    def reg(self, k):
        return struct.unpack('<I', self.rd(self.R + 4 * k, 4))[0]

    def setreg(self, k, v):
        self.uc.mem_write(self.R + 4 * k, struct.pack('<I', v & 0xFFFFFFFF))

    def gates(self, ruoli, swospp=0xFF, trg=0):
        self.uc.mem_write(self.at('X.GP_RUOLI'), bytes([ruoli]))
        self.uc.mem_write(self.at('X.SWOSPP'), bytes([swospp]))
        self.uc.mem_write(self.at('X.TRG'), struct.pack('<H', trg))

    def team(self, tactic, control, players, at=BUF):
        """a team file record: players = {index: (position, skill 0..7, file price)}"""
        t = bytearray(684)
        t[4], t[0x18], t[0x3B] = control, tactic, 1
        for i in range(16):
            t[0x3C + i] = i
        for i, (pos, sk, price) in players.items():
            o = 0x4C + 38 * i
            t[o + 0x1A] = pos << 5
            t[o + 0x1C:o + 0x20] = bytes([sk, sk << 4 | sk, sk << 4 | sk, sk << 4 | sk])
            t[o + 0x20] = price & 0xFF
        self.uc.mem_write(at, bytes(t))

    def family(self, tactic, slot):
        """the model's slot family: the first position with the highest fit sum"""
        tp = struct.unpack('<I', self.rd(self.at('X.TACT') + 4 * tactic, 4))[0]
        pp = self.rd(tp + 9 + 35 * (slot - 1), 35)
        s = [sum(struct.unpack_from('b', self.fit, 35 * p + self.q2q[b])[0] for b in pp) for p in range(7)]
        return 1 + s.index(max(s))

    def row(self, pos, fam, rows=None):
        for r in (self.rows if rows is None else rows):
            if r[0] == pos and r[1] == fam:
                return r
        return None

    def model(self, pos, fam, file, here, on=True, rows=None):
        r = self.row(pos, fam, rows)
        if not on or r is None or r[2] != trrb.SK_ALL:
            return here
        loss = file - max(here, file - file // 4)
        return file - loss * r[3] // 100 if loss > 0 else here

    def price_c(self, slot, pidx, here):
        """trrb_price alone (the C part of the GetPlayerPrice hook) on a given slot price: D7 after it"""
        self.setreg(8, BUF)
        self.setreg(9, BUF + 38 * pidx)
        self.setreg(7, here)
        tr._call(self.uc, self.at('trrb_price'), slot)
        return struct.unpack('<h', self.rd(self.R + 28, 2))[0]

    def hook(self, slot, pidx):
        """the hooked `call GetPlayerPrice`: (the game's own price, the price after the hook)"""
        from unicorn import UC_HOOK_CODE
        stub = self.at('trrb_gpp_hook')
        code = self.rd(stub, 0x20)
        ret = stub + code.index(b'\xe8') + 5            # (right after `call GetPlayerPrice`)
        seen = []
        h = self.uc.hook_add(UC_HOOK_CODE, lambda u, a, n, d: seen.append(struct.unpack('<h', self.rd(self.R + 28, 2))[0]),
                             begin=ret, end=ret)
        self.setreg(8, BUF)
        self.setreg(9, BUF + 38 * pidx)
        self.setreg(7, slot)
        tr._call(self.uc, stub)
        self.uc.hook_del(h)
        assert len(seen) == 1, seen
        return seen[0], struct.unpack('<h', self.rd(self.R + 28, 2))[0]


def _ready():
    syms = EXE[:-4] + '.syms.json'
    if not os.path.exists(EXE) or not os.path.exists(syms):
        return f'{EXE} / its .syms.json missing (HT_TRRB_EXE)'
    if 'trrb_gpp_hook' not in json.load(open(syms)).get('trrb', {}):
        return f'SKIP: no trrb in {EXE} (built before 42-trrb, or TRRB_OFF / no RUOLI row): HT_TRRB_EXE'
    return None


def test_trrb_grid():
    why = _ready()
    if why:
        return why.startswith('SKIP'), why
    c = Ctx()
    errs, n, hits = [], 0, 0
    want_rows = [(trrb.POS[p], trrb.POS[f], m, k) for p, f, m, k in trrb.APPROVED]
    if c.rows != want_rows:
        return False, f'the linked table {c.rows} is not trrb.APPROVED'
    # the families of the built-in tactics' wing slots (the note's table): slot 5 = RW, slot 8 = LW, but DEFEND
    fams = {(t, s): c.family(t, s) for t in range(18) for s in range(1, 11)}
    for t in range(11):
        if (fams[(t, 5)], fams[(t, 8)]) != (RW, LW):
            errs.append(f'tactic {t}: slots 5 / 8 are {NAME[fams[(t, 5)]]} / {NAME[fams[(t, 8)]]}, not RW / LW')
    # (a1) position x slot x tactic through trrb_price, a slot price well under the file price
    FILE, HERE = 40, 10
    c.team(0, HUMAN, {p: (p, 4, FILE) for p in range(1, 8)})
    for t in range(18):
        c.uc.mem_write(BUF + 0x18, bytes([t]))
        for s in range(1, 11):
            for p in range(1, 8):
                c.gates(1)
                got, want = c.price_c(s, p, HERE), c.model(p, fams[(t, s)], FILE, HERE)
                hit = c.row(p, fams[(t, s)]) is not None
                hits += hit
                n += 1
                if got != want or (got != HERE) != hit:
                    errs.append(f'tactic {t} slot {s} {NAME[p]} (family {NAME[fams[(t, s)]]}): {got}, model {want}')
                for nm, g in (('RUOLI NO', (0,)), ('SWOS++', (1, 0)), ('training', (1, 0xFF, 1))):
                    c.gates(*g)
                    got = c.price_c(s, p, HERE)
                    n += 1
                    if got != HERE:
                        errs.append(f'{nm}: tactic {t} slot {s} {NAME[p]}: {got}, the game\'s {HERE}')
    # (a2) the arithmetic: every file price x slot price, a row's case (RB, slot 5 of 4-4-2) and a no-row case (slot 6)
    c.gates(1)
    c.uc.mem_write(BUF + 0x18, bytes([0]))
    for file in list(range(-2, 50)) + [127]:
        c.uc.mem_write(BUF + 38 * RB + 0x6C, bytes([file & 0xFF]))
        for here in range(0, 60):
            for s in (5, 6):
                got, want = c.price_c(s, RB, here), c.model(RB, fams[(0, s)], file, here)
                n += 1
                if got != want:
                    errs.append(f'file {file} slot price {here} slot {s}: {got}, model {want}')
    # (a3) the real hook (the game's GetPlayerPrice inside): 12 built-in tactics x 10 slots x RB / LB / RW / M, human
    #      and (4-4-2) computer teams; RUOLI NO through the hook on 4-4-2
    real = hook_hits = 0
    for t in range(12):
        for ctl in ((HUMAN, CPU) if t == 0 else (HUMAN,)):
            c.team(t, ctl, {RB: (RB, 5, 30), LB: (LB, 3, 22), RW: (RW, 5, 30), M: (M, 4, 26)})
            for s in range(1, 11):
                for p, file in ((RB, 30), (LB, 22), (RW, 30), (M, 26)):
                    c.gates(1)
                    orig, got = c.hook(s, p)
                    want = c.model(p, fams[(t, s)], file, orig)
                    real += 1
                    hook_hits += got != orig
                    if got != want:
                        errs.append(f'hook: tactic {t} slot {s} {NAME[p]} control {ctl}: game {orig} -> {got}, model {want}')
                    if t == 0 and ctl == HUMAN:
                        c.gates(0)
                        o2, g2 = c.hook(s, p)
                        real += 1
                        if (o2, g2) != (orig, orig):
                            errs.append(f'hook, RUOLI NO: tactic {t} slot {s} {NAME[p]}: {o2} -> {g2}, the game\'s {orig}')
    if not hook_hits:
        errs.append('the real hook changed no price (no RB / LB loss on a wing in the 12 tactics?)')
    return not errs, '; '.join(errs[:6]) or (
        f'{n} trrb_price cases (18 tactics x 10 slots x 7 positions x on / RUOLI NO / SWOS++ / training: {hits} row hits = '
        f'RB in an RW slot, LB in an LW slot, the rest the game\'s price; 53 file prices x 60 slot prices x row / no row), '
        f'{real} real `call GetPlayerPrice` hooks (12 tactics, {hook_hits} prices changed, all = the model; RUOLI NO: none)')


def _adjust(c, slot, pidx, ruoli, snap, control=HUMAN, d2=None, state=None):
    """AdjustPlayerSkills for the player in that slot: (the price it used, [D4 at each ScaleSkill], the 7 skills written)"""
    from unicorn import UC_HOOK_CODE
    c.uc.mem_write(tr.B2, snap)                  # (the same random numbers every run: obj2 as it was)
    c.gates(ruoli)
    c.uc.mem_write(BUF + 4, bytes([control]))
    c.uc.mem_write(c.at('X.FRIENDLY'), struct.pack('<H', 1))
    c.uc.mem_write(c.at('X.T1APP'), struct.pack('<HH', 100, 100))
    if state is not None:
        c.uc.mem_write(c.band, state)
    c.setreg(2, slot if d2 is None else d2)
    c.setreg(10, BUF)                           # A2 -> the team, A3 -> the opponent, A4 -> the team in the game
    c.setreg(11, BUF + 0x400)
    c.setreg(12, c.at('X.TOPTEAM'))
    c.setreg(13, BUF + 38 * pidx)               # A5 -> the player (file), A6 -> the player (game)
    c.setreg(14, BUF + 0x800)
    d4, price = [], []
    h1 = c.uc.hook_add(UC_HOOK_CODE, lambda u, a, n, d: d4.append(struct.unpack('<h', c.rd(c.R + 16, 2))[0]),
                       begin=c.at('S.SS'), end=c.at('S.SS'))
    h2 = c.uc.hook_add(UC_HOOK_CODE, lambda u, a, n, d: price.append(struct.unpack('<h', c.rd(c.R + 28, 2))[0]),
                       begin=c.at('S.APS') + 5, end=c.at('S.APS') + 5)
    tr._call(c.uc, c.at('S.ADJ'))
    c.uc.hook_del(h1)
    c.uc.hook_del(h2)
    return (price[0] if price else None), d4, list(c.rd(BUF + 0x800 + 0x45, 7))


def _screen(c, slot, pidx, ruoli, snap):
    """cseg_8FA09 (the squad screen's / CalculateViewResult's price of the player in that slot): the byte it stores"""
    c.uc.mem_write(tr.B2, snap)
    c.gates(ruoli)
    c.uc.mem_write(BUF + 0x3C + slot, bytes([pidx]))
    c.uc.mem_write(BUF + 38 * pidx + 0x4D, b'\xEE')
    c.setreg(8, BUF)
    c.setreg(7, slot)
    tr._call(c.uc, c.at('S.SQF'))
    return c.rd(BUF + 38 * pidx + 0x4D, 1)[0]


def test_trrb_adjust():
    why = _ready()
    if why:
        return why.startswith('SKIP'), why
    c = Ctx()
    errs, out = [], []
    c.team(0, CPU, {}, at=BUF + 0x400)
    snap = c.rd(tr.B2, c.le.obj(2).vsize)
    cases = [(0, 5, RB, 5, 30), (0, 5, RB, 2, 12), (0, 8, LB, 4, 24), (5, 5, RB, 6, 40), (0, 5, M, 4, 26), (0, 8, RB, 5, 30),
             (0, 1, RB, 5, 30), (3, 8, LB, 3, 18)]
    changed = 0
    for t, slot, pos, sk, file in cases:
        c.team(t, HUMAN, {pos: (pos, sk, file)})
        team = c.rd(BUF, 684)
        fam = c.family(t, slot)
        p0, d0, s0 = _adjust(c, slot, pos, 0, snap)
        c.uc.mem_write(BUF, team)
        p1, d1, s1 = _adjust(c, slot, pos, 1, snap)
        c.uc.mem_write(BUF, team)
        scr0 = _screen(c, slot, pos, 0, snap)
        c.uc.mem_write(BUF, team)
        scr1 = _screen(c, slot, pos, 1, snap)
        want = c.model(pos, fam, file, p0)
        tag = f'{NAME[pos]} (skills {sk}, price {file}) in slot {slot} of tactic {t} ({NAME[fam]})'
        if len(d0) != 7 or len(d1) != 7:
            errs.append(f'{tag}: ScaleSkill calls {len(d0)} / {len(d1)}')
            continue
        if p1 != want or scr1 != max(want, 1) or scr0 != max(p0, 1):
            errs.append(f'{tag}: the game\'s price {p0}; RUOLI SI: match {p1}, screen {scr1}, model {want}; NO: screen {scr0}')
        step = want * 100 // file - p0 * 100 // file
        if [b - a for a, b in zip(d0, d1)] != [step] * 7 or len(set(d1)) != 1:
            errs.append(f'{tag}: ScaleSkill percentages NO {d0} / SI {d1}, the step should be {step}')
        if any(b < a for a, b in zip(s0, s1)) or (step == 0 and s0 != s1):
            errs.append(f'{tag}: skills NO {s0} / SI {s1}')
        changed += p1 != p0
        if p1 != p0 and len(out) < 2:
            lo = lambda d: max(75, min(125, d))
            out.append(f'{tag}: price {p0} -> {p1} of {file} (screen {scr0} -> {scr1}), percentage {d0[0]} -> {d1[0]} '
                       f'(ScaleSkill\'s {lo(d0[0])} -> {lo(d1[0])}), skills {s0} -> {s1}')
    if changed != 5:
        errs.append(f'{changed} of the 5 row cases changed the price')
    # a partial-mask row (no such row ships: the table is poked): RB in an RW slot keeps half of the loss in TACKLING only
    tab = bytes([RB, RW, 8, 50]) + c.tab0[4:]
    c.uc.mem_write(c.band + trrb.ST, tab)
    rows = trrb.rows(tab)
    t, slot, pos, sk, file = 0, 5, RB, 5, 30
    c.team(t, HUMAN, {pos: (pos, sk, file)})
    team = c.rd(BUF, 684)
    p0, d0, s0 = _adjust(c, slot, pos, 0, snap)
    c.uc.mem_write(BUF, team)
    p1, d1, s1 = _adjust(c, slot, pos, 1, snap)
    c.uc.mem_write(BUF, team)
    scr1 = _screen(c, slot, pos, 1, snap)
    delta = (file - max(p0, file - file // 4)) * 50 // file
    wantd = [d + (delta if i == 3 else 0) for i, d in enumerate(d0)]
    after = c.rd(c.band, 8)
    if p1 != p0 or scr1 != p0 or d1 != wantd or delta <= 0 or after[:6] != struct.pack('<IBB', BUF + 38 * pos, 8, delta):
        errs.append(f'partial row: price {p0} -> {p1} (screen {scr1}), percentages {d0} -> {d1}, wanted {wantd}; state {after.hex()}')
    if c.model(pos, RW, file, p0, rows=rows) != p0:
        errs.append('the model changes a partial row\'s price')
    c.uc.mem_write(BUF, team)
    pc, dc, _ = _adjust(c, slot, pos, 1, snap, control=CPU)       # a computer team: 100 for everybody, no points added
    c.uc.mem_write(BUF, team)
    pc0, dc0, _ = _adjust(c, slot, pos, 0, snap, control=CPU)
    if dc != dc0 or pc != pc0:
        errs.append(f'partial row, computer team: {dc0} -> {dc}')
    stale = struct.pack('<IBB', BUF + 38 * pos, 0x7F, 9) + b'\0\0'   # a keeper (slot 0) with a pending share left behind
    c.uc.mem_write(BUF, team)
    pk, dk, _ = _adjust(c, slot, pos, 1, snap, d2=0, state=stale)
    c.uc.mem_write(BUF, team)
    pk0, dk0, _ = _adjust(c, slot, pos, 0, snap, d2=0, state=bytes(8))
    if dk != dk0 or pk is not None or len(dk) != 7:
        errs.append(f'keeper with a stale share: {dk0} -> {dk}')
    c.uc.mem_write(c.band + trrb.ST, c.tab0)
    return not errs, '; '.join(errs[:5]) or (
        f'{len(cases)} cases NO / SI: AdjustPlayerSkills\' price = the model = the byte the squad screen stores; the 7 '
        f'ScaleSkill percentages move by the same step, skills never lower; no row / no loss = identical. E.g. {out[0]}. '
        f'Partial row (poked, TACKLING): price and screen unchanged, +{delta} for skill 4 only; computer team and keeper: nothing')


def test_trrb_badrow():
    import cobj
    flags = trrb.FLAGS
    good = trrb.table_of(cobj.compile_c(trrb.SRC, flags, sections=True))
    if trrb.check(good) != [(trrb.POS[p], trrb.POS[f], m, k) for p, f, m, k in trrb.APPROVED]:
        return False, 'trrb.c\'s own table is not the approved one'
    msgs = []
    keep = os.environ.get('TRRB_XROW')
    try:
        for x in ('M,D,8,50', 'RW,RB,127,50', 'RB,RW,127,25'):       # a new trait, the reverse case, another share
            os.environ['TRRB_XROW'] = x
            bad = trrb.table_of(cobj.compile_c(trrb.SRC, flags + trrb.xrow(), sections=True))
            if len(trrb.rows(bad)) != len(trrb.APPROVED) + 1:
                return False, f'TRRB_XROW={x}: the row is not in the object'
            try:
                trrb.check(bad)
                return False, f'TRRB_XROW={x}: the check accepted the table'
            except ValueError as e:
                if 'BUILD REFUSED' not in str(e) or 'not approved' not in str(e):
                    return False, f'TRRB_XROW={x}: {e}'
                msgs.append(str(e))
    finally:
        os.environ.pop('TRRB_XROW', None)
        if keep:
            os.environ['TRRB_XROW'] = keep
    for name, t in (('a row missing', good[4:]), ('the rows swapped', good[4:8] + good[:4] + good[8:]), ('no row', bytes(4))):
        try:
            trrb.check(t)
            return False, f'{name}: the check accepted the table'
        except ValueError as e:
            if 'BUILD REFUSED' not in str(e):
                return False, f'{name}: {e}'
    try:
        trrb.check(good[:8])
        return False, 'no end mark: accepted'
    except ValueError:
        pass
    return True, f'the approved table passes; 3 extra rows compiled in (TRRB_XROW), a missing row, swapped rows, no row, no end mark: all refused. Message: "{msgs[0][:150]}..."'


def test_trrb_structural():
    why = _ready()
    if why:
        return why.startswith('SKIP'), why
    from le import LE
    import lepatch
    j = json.load(open(EXE[:-4] + '.syms.json'))['trrb']
    new = lepatch.LEPatch(open(EXE, 'rb').read())
    o1, n1 = LE(open(ORIG, 'rb').read()).obj_bytes(1), new.le.obj_bytes(1)
    s = {k[2:]: v[1] for k, v in j.items() if k.startswith('S.')}
    errs = []
    for k, to, hook in (('APS', 'GPP', 'trrb_gpp_hook'), ('SQD', 'GPP', 'trrb_gpp_hook'), ('SSC', 'SS', 'trrb_ss_hook')):
        a = s[k]
        if o1[a] != 0xE8 or a + 5 + struct.unpack_from('<i', o1, a + 1)[0] != s[to]:
            errs.append(f'{k}: the original exe has no `call {to}` at obj1+{a:#x}')
        if n1[a:a + 5] != b'\xe8\0\0\0\0' or new.rel_target(1, a + 1) != tuple(j[hook]):
            errs.append(f'{k}: obj1+{a:#x} is not `call {hook}` ({n1[a:a + 5].hex()}, {new.rel_target(1, a + 1)})')
    # GetPlayerPrice and cseg_8FA09 whole (no other module patches them): the original bytes but the one call
    cover = {s['SQD'] + i for i in range(1, 5)}
    for nm, a, b in (('GetPlayerPrice', s['GPP'], s['GPP'] + 0x48E), ('cseg_8FA09', s['SQF'], s['GPP'])):
        d = [i for i in range(a, b) if o1[i] != n1[i] and i not in cover]
        if d:
            errs.append(f'{nm}: {len(d)} bytes differ from the original exe, first obj1+{d[0]:#x}')
    msg = 'the three calls = `call` + a self-relative fixup to the band\'s hooks; GetPlayerPrice + cseg_8FA09 otherwise = the original exe'
    if OFF_EXE:
        off = lepatch.LEPatch(open(OFF_EXE, 'rb').read())
        f1 = off.le.obj_bytes(1)
        d = trrb.structural(f1, n1, s)
        if d:
            errs.append(f'TRRB_OFF exe: obj1 differs outside the three rel32s at {len(d)} bytes, first obj1+{d[0]:#x}')
        for k in ('APS', 'SQD', 'SSC'):
            if f1[s[k]:s[k] + 5] != o1[s[k]:s[k] + 5] or off.rel_target(1, s[k] + 1):
                errs.append(f'TRRB_OFF exe: obj1+{s[k]:#x} is not the original call')
        import swreg
        o4 = off.le.obj_bytes(4)
        if len(o4) > swreg.TRRB_AT and any(o4[swreg.TRRB_AT:swreg.TRRB_END]):
            errs.append('TRRB_OFF exe: the TRRB band is not empty')
        same = [n for n in (2, 3) if off.le.obj_bytes(n) != new.le.obj_bytes(n)]
        if same:
            errs.append(f'TRRB_OFF exe: obj {same} differ')
        msg += f'; against the TRRB_OFF build ({os.path.basename(os.path.dirname(os.path.dirname(OFF_EXE)))}): obj1 equal but the 12 rel32 bytes, obj2 / obj3 equal, its three calls the original ones, its band empty'
    else:
        msg += ' (HT_TRRB_OFF_EXE not set: the cmp against a TRRB_OFF=1 build not run)'
    return not errs, '; '.join(errs[:5]) or msg
