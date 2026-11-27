"""4.2 position traits, piece (4): the RB / LB half out-of-position loss (tools/trrb.c, trrb.py; notes/4.2-trrb.md), on
the static image of HT_TRRB_EXE (default: the HTW fixture, a release-recipe exe with HOSTTEST_SYMS=1; SKIP while its
build has no trrb). The game's own code runs in Unicorn (GetPlayerPrice, AdjustPlayerSkills, ScaleSkill, cseg_8FA09).

The rule (E(x) = ScaleSkill's clamp of the percentage D4 to 75..125; "classic" = the game with RUOLI NO; "in position"
= the game when the player's slot price is his file price):
    a row's player, each skill of the row's mask:  E_trait = E_in - (keep x (E_in - E_classic) + 50) // 100
    (keep 50: the loss with the trait is half of the classic loss, to the nearest point); other skills: D4 classic.
    The squad screen's price: E = 100 - ((100 - max(ratio, 75)) x keep + 50) // 100, price = (E x file + 50) // 100.

- test_trrb_grid: (a) every position x slot x tactic (18 x 10 x 7) through the price hook's own code: the rows hit as
  specified (WINGS below, written by hand), everything else the game's price; every file price x slot price;
  GP_RUOLI 0 / SWOS++ / a training game = the game's price; the real `call GetPlayerPrice` hooks in the 12 tactics.
  MIRROR SYMMETRY over all 18 tactics: the exe's own families (trrb_tf, run here) = the build's ORACLE (TRRB_FAM in the
  syms, trrb.families() at the build) = trrb.families() on this image; a slot with a side family has a mirror with the
  other side's; an RB in s and an LB in mirror(s) get the same result (screen and match).
- test_trrb_user: edited tactics (USER A..F) and an edited built-in one, the data written into the image: a mirrored
  edit gets the families (and the half loss); an asymmetric edit (the mirror slot has no / the same side's family) and
  a non-mutual pairing = no family = the game's own loss; an edit reverted = as before. Exe = trrb.families() on all.
- test_trrb_exact: (b) the ScaleSkill hook over ratio 0..99 x home / away x added points -45..+70 x the 7 skills: the
  percentage ScaleSkill receives is the formula above, the loss with the trait = 50 % +- 1 point of the classic loss,
  D4 is put back; file price x slot price -> the ratio the hook keeps.
- test_trrb_adjust: (b) the whole AdjustPlayerSkills, three runs with the same random numbers (classic / in position
  / RUOLI SI), home and away, several seeds: each of the 7 percentages is the formula on the game's own two values;
  the squad screen's byte (cseg_8FA09) = the price formula; a partial-mask row (poked) moves only its skills and leaves
  the others at the classic D4; a computer team and a keeper: untouched.
- test_trrb_badrow: (c) the build's check refuses any table that is not the approved one, with the row named.
- test_trrb_structural: the four hooked calls are `call` + a self-relative fixup into the band; with HT_TRRB_OFF_EXE
  (a TRRB_OFF=1 build of the same tree) obj1 differs ONLY in those rel32s and the OFF exe has the original calls."""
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
ORIG = os.path.join(HOME, 'swos-mod', 'orig', os.path.basename(os.environ.get('HT_TRRB_EXE') or 'ITALIAN.EXE'))   # (the original of the same language: EN / FR / DE builds)
BUF = 0x5100000                                 # our team file (684), the opponent's (+0x400), a game player (+0x800)
RB, LB, D, RW, LW, M, A = 1, 2, 3, 4, 5, 6, 7
NAME = {v: k for k, v in trrb.POS.items()}
OTHER = {RB: LB, LB: RB, RW: LW, LW: RW, D: D, M: M, A: A}
HUMAN, CPU = 2, 1
# the wing slots of the 12 built-in tactics, by hand (notes/4.2-trrb.md): {tactic: (RW slots, LW slots)}; 4-4-2's and
# 3-4-3's slot 9 is NOT one (its mirror is a striker's slot), DEFEND has none
WINGS = {t: ({5}, {8}) for t in range(11)}
WINGS.update({2: ({5, 9}, {7, 8}), 5: ({5, 9}, {7, 8}), 9: ({5, 9}, {7, 8}), 11: (set(), set())})
E = lambda d: max(75, min(125, d))


class Ctx:
    def __init__(self):
        self.j = json.load(open(EXE[:-4] + '.syms.json'))['trrb']
        self.uc, self.le, self.rd = tc.static_machine(EXE)
        base = {0: tr.B1, 1: tr.B1, 2: tr.B2, 3: tr.B3, 4: tr.B4}
        self.at = lambda k: base[self.j[k][0]] + self.j[k][1]
        self.R = self.at('X.D0')
        self.band = self.at('trrb_band')
        self.uc.mem_map(BUF, 0x10000)
        self.tab0 = self.rd(self.band + trrb.TAB, trrb.ROW * (len(trrb.APPROVED) + 1))
        self.rows = trrb.rows(self.tab0)
        spq, q2q = self.rd(self.at('X.SPQ'), 7 * 35), self.rd(self.at('X.Q2Q'), 256)
        self.fam, self.mir = {}, {}             # per tactic: trrb.families() on this image's tables (all 18)
        for t in range(18):
            tp = struct.unpack('<I', self.rd(self.at('X.TACT') + 4 * t, 4))[0]
            raw = self.rd(tp + 9, 350)
            self.fam[t], self.mir[t] = trrb.families([raw[35 * s:35 * s + 35] for s in range(10)], spq, q2q)
        self.oracle = [[self.j[f'FAM.{t}'][1] >> (3 * s) & 7 for s in range(10)] for t in range(18)]   # (the build's TRRB_FAM)
        self.uc.mem_write(BUF, bytes(684))
        self.band_fam = [self.exe_fams(t) for t in range(18)]      # (the exe's own: trrb_tf)
        stub = self.at('trrb_gpp_hook')         # push 1 / push [D7] / call GetPlayerPrice / pushal ...
        code = self.rd(stub, 16)
        assert code[:2] == b'\x6a\x01' and code[8] == 0xE8 and code[13] == 0x60, code.hex()
        self.after = stub + 13
        self.gates(1)

    def tp(self, tactic):
        """-> the tactic's 10 x 35 position bytes"""
        return struct.unpack('<I', self.rd(self.at('X.TACT') + 4 * tactic, 4))[0] + 9

    def exe_fams(self, tactic):
        """the 10 slots' families for the trait by the exe's trrb_tf (eax = the slot, edi -> the team), the tactic as it is now"""
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EDI
        keep = self.rd(BUF + 0x18, 1)
        self.uc.mem_write(BUF + 0x18, bytes([tactic]))
        out = []
        for s in range(1, 11):
            self.uc.reg_write(UC_X86_REG_EAX, s)
            self.uc.reg_write(UC_X86_REG_EDI, BUF)
            out.append(tr._call(self.uc, self.at('trrb_tf')))
        self.uc.mem_write(BUF + 0x18, keep)
        return out

    def py_fams(self, tactic):
        raw = self.rd(self.tp(tactic), 350)
        return trrb.families([raw[35 * s:35 * s + 35] for s in range(10)], self.rd(self.at('X.SPQ'), 245),
                             self.rd(self.at('X.Q2Q'), 256))

    def tf(self, tactic, slot):
        """the slot's family for the trait, as the exe has it for the tactics as shipped (0: none)"""
        return self.band_fam[tactic][slot - 1]

    def reg(self, k, n=4):
        return struct.unpack('<i' if n == 4 else '<h', self.rd(self.R + 4 * k, n))[0]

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

    def row(self, pos, fam, rows=None):
        for r in (self.rows if rows is None else rows):
            if r[0] == pos and r[1] == fam:
                return r
        return None

    def screen_model(self, pos, fam, file, here, on=True, rows=None):
        """the squad screen's price"""
        r = self.row(pos, fam, rows)
        if not on or r is None or r[2] != trrb.SK_ALL or here >= file:
            return here
        e = 100 - ((100 - max(here * 100 // file, 75)) * r[3] + 50) // 100
        return (e * file + 50) // 100

    def state(self):
        key, mask, keep, ratio, base = struct.unpack('<IBBBB', self.rd(self.band, 8))
        return dict(key=key, mask=mask, keep=keep, ratio=ratio, base=base)

    def _enter(self, addr, words):
        from unicorn import UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_ESP
        sp = tr.STACK - 0x100
        self.uc.mem_write(sp, b''.join(struct.pack('<I', w & 0xFFFFFFFF) for w in words) + struct.pack('<I', tr.RET))
        self.uc.reg_write(UC_X86_REG_ESP, sp)
        h = self.uc.hook_add(UC_HOOK_CODE, lambda u, a, n, d: u.emu_stop(), begin=tr.RET, end=tr.RET)
        self.uc.emu_start(addr, tr.RET, count=2_000_000)
        self.uc.hook_del(h)
        assert self.uc.reg_read(UC_X86_REG_ESP) == sp + 4 * len(words) + 4, 'the stub\'s stack'

    def price(self, slot, pidx, here, match=0):
        """the price hook's own code (after its `call GetPlayerPrice`) on a given slot price: D7 after it"""
        self.setreg(8, BUF)
        self.setreg(9, BUF + 38 * pidx)
        self.setreg(7, here)
        self._enter(self.after, [slot, match])
        return self.reg(7, 2)

    def hook(self, slot, pidx, match=0):
        """the hooked `call GetPlayerPrice` (the game's routine inside): (the game's own price, the price after the hook)"""
        from unicorn import UC_HOOK_CODE
        seen = []
        h = self.uc.hook_add(UC_HOOK_CODE, lambda u, a, n, d: seen.append(self.reg(7, 2)), begin=self.after, end=self.after)
        self.setreg(8, BUF)
        self.setreg(9, BUF + 38 * pidx)
        self.setreg(7, slot)
        tr._call(self.uc, self.at('trrb_gpp_hook' if match else 'trrb_sq_hook'))
        self.uc.hook_del(h)
        assert len(seen) == 1, seen
        return seen[0], self.reg(7, 2)


def _ready():
    syms = EXE[:-4] + '.syms.json'
    if not os.path.exists(EXE) or not os.path.exists(syms):
        return f'{EXE} / its .syms.json missing (HT_TRRB_EXE)'
    if 'trrb_tf' not in json.load(open(syms)).get('trrb', {}):
        return f'SKIP: no trrb (17/11) in {EXE} (built before 42-trrb, or TRRB_OFF / no RUOLI row): HT_TRRB_EXE'
    return None


def test_trrb_grid():
    why = _ready()
    if why:
        return why.startswith('SKIP'), why
    c = Ctx()
    errs, n, hits = [], 0, 0
    if c.rows != [(trrb.POS[p], trrb.POS[f], m, k) for p, f, m, k in trrb.APPROVED]:
        return False, f'the linked table {c.rows} is not trrb.APPROVED'
    # the families: the band's table = trrb.families() on this image; the wing slots = the hand-written WINGS
    for t in range(18):
        if not (c.band_fam[t] == c.oracle[t] == c.fam[t]):
            errs.append(f'tactic {t}: the exe {c.band_fam[t]}, the build\'s oracle {c.oracle[t]}, families() {c.fam[t]}')
        got = ({s + 1 for s in range(10) if c.band_fam[t][s] == RW}, {s + 1 for s in range(10) if c.band_fam[t][s] == LW})
        if got != WINGS.get(t, (set(), set())):
            errs.append(f'tactic {t}: wing slots {got}, expected {WINGS.get(t)}')
    # MIRROR SYMMETRY, all 18 tactics: a slot's family and its mirror's (the rule itself, on the edited tactics' data too)
    pairs = 0
    for t in range(18):
        for s in range(10):
            f, m = c.fam[t][s], c.mir[t][s]
            if f and (c.mir[t][m] != s or c.fam[t][m] != OTHER[f]):
                errs.append(f'tactic {t} slot {s + 1} ({NAME[f]}): mirror slot {m + 1} is {NAME.get(c.fam[t][m], 0)}')
            if f in (RB, RW):
                pairs += 1
        for a, b in ((RW, LW), (RB, LB)):
            if c.fam[t].count(a) != c.fam[t].count(b):
                errs.append(f'tactic {t}: {c.fam[t].count(a)} {NAME[a]} slots, {c.fam[t].count(b)} {NAME[b]} slots')
    # (a1) position x slot x tactic through the price hook's code (screen and match), a slot price under the file price
    FILE, HERE = 40, 10
    c.team(0, HUMAN, {p: (p, 4, FILE) for p in range(1, 8)})
    res = {}
    for t in range(18):
        c.uc.mem_write(BUF + 0x18, bytes([t]))
        for s in range(1, 11):
            for p in range(1, 8):
                c.gates(1)
                fam = c.tf(t, s)
                hit = c.row(p, fam) is not None
                want_hit = t in WINGS and ((p == RB and s in WINGS[t][0]) or (p == LB and s in WINGS[t][1]))
                got, want = c.price(s, p, HERE), c.screen_model(p, fam, FILE, HERE)
                gm = c.price(s, p, HERE, 1)
                st = c.state()
                wm = (FILE, 127) if hit else (HERE, 0)
                res[(t, s, p)] = (got, gm, st['mask'], st['ratio'] if hit else 0)
                hits += hit
                n += 2
                if hit != want_hit or got != want or (got != HERE) != hit or (gm, st['mask']) != wm or \
                        (hit and (st['key'], st['keep'], st['ratio']) != (BUF + 38 * p, 50, HERE * 100 // FILE)):
                    errs.append(f'tactic {t} slot {s} {NAME[p]} (family {NAME.get(fam, "-")}): screen {got} (model {want}), '
                                f'match {gm}, state {st}')
                for nm, g in (('RUOLI NO', (0,)), ('SWOS++', (1, 0)), ('training', (1, 0xFF, 1))):
                    c.gates(*g)
                    got = (c.price(s, p, HERE), c.price(s, p, HERE, 1), c.state()['mask'])
                    n += 2
                    if got != (HERE, HERE, 0):
                        errs.append(f'{nm}: tactic {t} slot {s} {NAME[p]}: {got}, the game\'s {HERE}')
    # ... and the two sides alike: an RB in s = an LB in mirror(s), every tactic and slot
    for t in range(18):
        for s in range(10):
            m = c.mir[t][s]
            if c.mir[t][m] == s and res[(t, s + 1, RB)] != res[(t, m + 1, LB)]:
                errs.append(f'tactic {t}: RB in slot {s + 1} {res[(t, s + 1, RB)]}, LB in its mirror {m + 1} {res[(t, m + 1, LB)]}')
    # (a2) the arithmetic: every file price x slot price, a row's case (RB, slot 5 of 4-4-2) and a no-row case (slot 6)
    c.gates(1)
    c.uc.mem_write(BUF + 0x18, bytes([0]))
    for file in list(range(-2, 50)) + [127]:
        c.uc.mem_write(BUF + 38 * RB + 0x6C, bytes([file & 0xFF]))
        for here in range(0, 60):
            for s in (5, 6):
                got, want = c.price(s, RB, here), c.screen_model(RB, c.tf(0, s), file, here)
                n += 1
                if got != want:
                    errs.append(f'file {file} slot price {here} slot {s}: {got}, model {want}')
    # (a3) the real hooks (the game's GetPlayerPrice inside): 12 built-in tactics x 10 slots x RB / LB / RW / M, human
    #      and (4-4-2) computer teams; RUOLI NO through the hook on 4-4-2
    real = hook_hits = 0
    for t in range(12):
        for ctl in ((HUMAN, CPU) if t == 0 else (HUMAN,)):
            c.team(t, ctl, {RB: (RB, 5, 30), LB: (LB, 3, 22), RW: (RW, 5, 30), M: (M, 4, 26)})
            for s in range(1, 11):
                for p, file in ((RB, 30), (LB, 22), (RW, 30), (M, 26)):
                    c.gates(1)
                    orig, got = c.hook(s, p)
                    want = c.screen_model(p, c.tf(t, s), file, orig)
                    o1, gm = c.hook(s, p, 1)
                    wm = file if c.row(p, c.tf(t, s)) and orig < file and ctl == HUMAN else orig
                    real += 2
                    hook_hits += got != orig
                    if got != want or o1 != orig or gm != wm:
                        errs.append(f'hook: tactic {t} slot {s} {NAME[p]} control {ctl}: game {orig} -> screen {got} '
                                    f'(model {want}), match {gm} (wanted {wm})')
                    if t == 0 and ctl == HUMAN:
                        c.gates(0)
                        o2, g2 = c.hook(s, p)
                        o3, g3 = c.hook(s, p, 1)
                        real += 2
                        if (o2, g2, o3, g3) != (orig,) * 4:
                            errs.append(f'hook, RUOLI NO: tactic {t} slot {s} {NAME[p]}: {(o2, g2, o3, g3)}, the game\'s {orig}')
    if not hook_hits:
        errs.append('the real hook changed no price (no RB / LB loss on a wing in the 12 tactics?)')
    return not errs, '; '.join(errs[:6]) or (
        f'{n} price-hook cases (18 tactics x 10 slots x 7 positions x screen / match x on / RUOLI NO / SWOS++ / training: '
        f'{hits} row hits = RB in an RW slot, LB in an LW slot of WINGS, the empty USER tactics none, the rest the game\'s price; in-exe families = the oracle on 18 tactics; 53 '
        f'file prices x 60 slot prices x row / no row); mirror symmetry over 18 tactics ({pairs} right-side slots, each with '
        f'its left mirror; RB in s = LB in mirror(s) everywhere; 4-4-2 slots 9 / 10: neither); {real} real hooks '
        f'(12 tactics, {hook_hits} screen prices changed, all = the model; RUOLI NO: none)')


def test_trrb_user():
    """edited tactics: the families follow the tactic's data as it is"""
    why = _ready()
    if why:
        return why.startswith('SKIP'), why
    c = Ctx()
    errs, notes = [], []
    FILE, HERE = 40, 10
    c.team(0, HUMAN, {p: (p, 4, FILE) for p in range(1, 8)})
    base = {t: c.rd(c.tp(t), 350) for t in range(18)}
    sl = lambda raw, k: raw[35 * (k - 1):35 * k]

    def put(raw, k, data):
        return raw[:35 * (k - 1)] + data + raw[35 * k:]

    def check(name, t, raw, want, hit_rb=(), hit_lb=()):
        """tactic t := raw; want = {slot: family} that must hold; RB / LB slots that must get the half loss (the others not)"""
        c.uc.mem_write(c.tp(t), raw)
        c.uc.mem_write(BUF + 0x18, bytes([t]))
        exe, (py, mir) = c.exe_fams(t), c.py_fams(t)
        if exe != py:
            errs.append(f'{name}: the exe {exe}, families() {py}')
        for k, f in want.items():
            if exe[k - 1] != f:
                errs.append(f'{name}: slot {k} is {NAME.get(exe[k - 1], "none")}, wanted {NAME.get(f, "none")}')
        for s in range(10):
            f, m = exe[s], mir[s]
            if f and (mir[m] != s or exe[m] != OTHER[f]):
                errs.append(f'{name}: slot {s + 1} {NAME[f]} but its mirror {m + 1} is {NAME.get(exe[m], "none")}')
        c.gates(1)
        for pos, hits in ((RB, hit_rb), (LB, hit_lb)):
            for k in range(1, 11):
                got, gm = c.price(k, pos, HERE), c.price(k, pos, HERE, 1)
                st = c.state()
                want_p = c.screen_model(pos, RW if pos == RB else LW, FILE, HERE) if k in hits else HERE
                if got != want_p or gm != (FILE if k in hits else HERE) or bool(st['mask']) != (k in hits):
                    errs.append(f'{name}: {NAME[pos]} in slot {k}: screen {got} (wanted {want_p}), match {gm}, mask {st["mask"]}')
        notes.append(f'{name}: {" ".join(NAME[x] if x else "-" for x in exe)}')

    r442, r433 = base[0], base[5]
    # USER A := 4-3-3 as it is (a mirrored tactic): its families, the half loss on 5 / 9 (RB) and 8 / 7 (LB)
    check('USER A = 4-3-3', 12, r433, {5: RW, 9: RW, 8: LW, 7: LW, 1: RB, 4: LB}, (5, 9), (7, 8))
    # USER B := 4-4-2 with the left wing moved inside (slot 8 = slot 7's positions): the right wing has no left mirror
    check('USER B = 4-4-2, slot 8 moved inside (asymmetric)', 13, put(r442, 8, sl(r442, 7)), {5: 0, 8: 0})
    # USER C := 4-4-2 with two right wings (slot 8 = slot 5's positions): the mirror has the same side's family
    check('USER C = 4-4-2, slot 8 on the right too (same side)', 14, put(r442, 8, sl(r442, 5)), {5: 0, 8: 0})
    # USER D := 4-4-2 with two identical left wings (slot 7 = slot 8's): 5 pairs with the first of them, the other is not mutual
    check('USER D = 4-4-2, slots 7 and 8 both the left wing (non-mutual)', 15, put(r442, 7, sl(r442, 8)),
          {5: RW, 7: LW, 8: 0}, (5,), (7,))
    # USER E := 4-4-2 mirrored by hand (the two wings swapped): slot 8 is now the right wing, slot 5 the left one
    check('USER E = 4-4-2, wings swapped', 16, put(put(r442, 5, sl(r442, 8)), 8, sl(r442, 5)), {8: RW, 5: LW}, (8,), (5,))
    # a built-in tactic edited, then put back: classic while edited, as before after
    check('4-4-2 edited (slot 8 moved inside)', 0, put(r442, 8, sl(r442, 7)), {5: 0, 8: 0})
    check('4-4-2 put back', 0, r442, {5: RW, 8: LW, 9: 0, 10: 0}, (5,), (8,))
    if c.exe_fams(0) != c.oracle[0]:
        errs.append('4-4-2 put back: not the oracle')
    for t in range(18):
        c.uc.mem_write(c.tp(t), base[t])
    return not errs, '; '.join(errs[:6]) or (
        '7 edits (exe = trrb.families() on each, every side family with its mirror; RB / LB x 10 slots, screen and match): '
        + '; '.join(notes))


def test_trrb_exact():
    """the ScaleSkill hook alone: every ratio x home / away x added points x skill"""
    why = _ready()
    if why:
        return why.startswith('SKIP'), why
    from unicorn import UC_HOOK_CODE
    c = Ctx()
    errs, n, worst = [], 0, 0
    seen = []
    h = c.uc.hook_add(UC_HOOK_CODE, lambda u, a, n_, d: seen.append(c.reg(4, 2)), begin=c.at('S.SS'), end=c.at('S.SS'))
    key = BUF + 38 * RB
    c.setreg(13, key)
    c.setreg(12, c.at('X.TOPTEAM'))
    c.uc.mem_write(c.at('X.T1APP'), struct.pack('<HH', 100, 100))
    k = 0
    for ratio in range(100):
        for base in (100, 88):
            for add in range(-45, 71):
                for mask in (127, 8):
                    skills = range(7) if ratio % 10 == 3 and add % 7 == 0 else (k % 7,)
                    k += 1
                    for d3 in skills:
                        c.uc.mem_write(c.band, struct.pack('<IBBBB', key, mask, 50, ratio, base))
                        c.setreg(2, 5)
                        c.setreg(3, d3)
                        c.setreg(0, 5)
                        din = base + add
                        c.setreg(4, din)
                        del seen[:]
                        tr._call(c.uc, c.at('trrb_ss_hook'))
                        classic = max(ratio + base - 100, 0) + add
                        loss = E(din) - E(classic)
                        want = E(din) - (loss * 50 + 50) // 100 if mask >> d3 & 1 else classic
                        n += 1
                        if seen != [want] or c.reg(4, 2) != din:
                            errs.append(f'ratio {ratio} base {base} added {add} skill bit {d3} mask {mask}: ScaleSkill got '
                                        f'{seen}, wanted {want}; D4 after {c.reg(4, 2)} (was {din})')
                        elif mask >> d3 & 1:
                            dev = abs(2 * (E(din) - E(seen[0])) - loss)
                            worst = max(worst, dev)
                            if dev > 1:
                                errs.append(f'ratio {ratio} base {base} added {add}: loss {E(din) - E(seen[0])} of {loss}')
    # not pending, the keeper, another player: the game's D4
    for nm, st, d2, a5 in (('no row', struct.pack('<IBBBB', key, 0, 50, 40, 100), 5, key),
                           ('keeper', struct.pack('<IBBBB', key, 127, 50, 40, 100), 0, key),
                           ('another player', struct.pack('<IBBBB', key, 127, 50, 40, 100), 5, key + 38)):
        c.uc.mem_write(c.band, st)
        c.setreg(2, d2)
        c.setreg(13, a5)
        c.setreg(3, 6)
        c.setreg(4, 97)
        del seen[:]
        tr._call(c.uc, c.at('trrb_ss_hook'))
        n += 1
        if seen != [97] or c.reg(4, 2) != 97:
            errs.append(f'{nm}: ScaleSkill got {seen}')
    c.uc.hook_del(h)
    # the ratio the price hook keeps (the match), every file price x slot price; the pct hook's byte
    c.team(0, HUMAN, {RB: (RB, 4, 30)})
    for file in range(1, 50):
        c.uc.mem_write(BUF + 38 * RB + 0x6C, bytes([file]))
        for here in range(0, file):
            got = c.price(5, RB, here, 1)
            st = c.state()
            n += 1
            if got != file or st['ratio'] != here * 100 // file or st['mask'] != 127:
                errs.append(f'file {file} slot price {here}: match price {got}, state {st}')
    for d4 in (100, 88):
        c.setreg(4, d4)
        c.uc.mem_write(c.at('X.FRIENDLY'), struct.pack('<H', 1))
        tr._call(c.uc, c.at('trrb_pct_hook'))
        if c.state()['base'] != d4:
            errs.append(f'pct hook: base {c.state()["base"]}, D4 was {d4}')
    return not errs, '; '.join(errs[:6]) or (
        f'{n} cases: ratio 0..99 x home (100) / away (88) x added points -45..+70 x full / partial mask x skills: ScaleSkill '
        f'receives E_in - (50 x (E_in - E_classic) + 50) // 100 for the row\'s skills (the loss with the trait = half the '
        f'classic loss, worst deviation {worst / 2} point), the classic D4 for the others, D4 put back; no row / keeper / '
        'another player: the game\'s D4; the kept ratio = slot price x 100 // file price for every price pair')


def _adjust(c, slot, pidx, ruoli, snap, control=HUMAN, d2=None, state=None, away=False, inpos=None):
    """AdjustPlayerSkills for the player in that slot: (the price it used, [D4 at each ScaleSkill], the 7 skills written).
    inpos = a file price: the game's own run with that price forced as the slot price (the in-position reference)."""
    from unicorn import UC_HOOK_CODE
    c.uc.mem_write(tr.B2, snap)                  # (the same random numbers every run: obj2 as it was)
    c.gates(ruoli)
    c.uc.mem_write(BUF + 4, bytes([control]))
    c.uc.mem_write(c.at('X.FRIENDLY'), struct.pack('<H', 1))
    c.uc.mem_write(c.at('X.PLG'), struct.pack('<H', 0))
    c.uc.mem_write(c.at('X.T1APP'), struct.pack('<HH', 100, 100))
    if state is not None:
        c.uc.mem_write(c.band, state)
    c.setreg(2, slot if d2 is None else d2)
    c.setreg(10, BUF)                           # A2 -> the team, A3 -> the opponent, A4 -> the team in the game
    c.setreg(11, BUF + 0x400)
    c.setreg(12, c.at('X.BOTTOM' if away else 'X.TOPTEAM'))
    c.setreg(13, BUF + 38 * pidx)               # A5 -> the player (file), A6 -> the player (game)
    c.setreg(14, BUF + 0x800)
    d4, price = [], []

    def back(u, a, n, d):
        price.append(c.reg(7, 2))
        if inpos is not None:
            c.uc.mem_write(c.R + 28, struct.pack('<H', inpos))
    h1 = c.uc.hook_add(UC_HOOK_CODE, lambda u, a, n, d: d4.append(c.reg(4, 2)), begin=c.at('S.SS'), end=c.at('S.SS'))
    h2 = c.uc.hook_add(UC_HOOK_CODE, back, begin=c.at('S.APS') + 5, end=c.at('S.APS') + 5)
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
    snaps = [c.rd(tr.B2, c.le.obj(2).vsize)]
    c.team(0, HUMAN, {RB: (RB, 5, 30)})
    for _ in range(5):                          # more seeds: the game's own random numbers move on with every run
        _adjust(c, 5, RB, 0, snaps[-1])
        s = bytearray(c.rd(tr.B2, c.le.obj(2).vsize))
        snaps.append(bytes(s))
    cases = [(0, 5, RB, 5, 30), (0, 5, RB, 2, 12), (0, 8, LB, 4, 24), (5, 9, RB, 6, 40), (5, 7, LB, 6, 40), (0, 5, M, 4, 26),
             (0, 8, RB, 5, 30), (0, 9, RB, 5, 30), (0, 10, LB, 5, 30), (0, 1, RB, 5, 30), (3, 8, LB, 3, 18), (12, 5, RB, 5, 30)]
    runs = changed = 0
    adds = set()
    for t, slot, pos, sk, file in cases:
        fam = c.tf(t, slot)
        hit = c.row(pos, fam) is not None
        tag = f'{NAME[pos]} (skills {sk}, price {file}) in slot {slot} of tactic {t} ({NAME.get(fam, "no family")})'
        for snap in snaps:
            for away in (False, True):
                def run(ruoli, **kw):
                    c.team(t, HUMAN, {pos: (pos, sk, file)})
                    return _adjust(c, slot, pos, ruoli, snap, away=away, **kw)
                p0, d0, s0 = run(0)
                pi, di, si = run(0, inpos=file)
                p1, d1, s1 = run(1)
                runs += 1
                if not (len(d0) == len(di) == len(d1) == 7):
                    errs.append(f'{tag}: ScaleSkill calls {len(d0)} / {len(di)} / {len(d1)}')
                    continue
                loss = p0 < file
                adds.add(di[0] - (88 if away else 100))
                if not (hit and loss):
                    if (p1, d1, s1) != (p0, d0, s0):
                        errs.append(f'{tag}, away {away}: NO {p0} {d0} {s0} / SI {p1} {d1} {s1}')
                    continue
                want = [E(a) - ((E(a) - E(b)) * 50 + 50) // 100 for a, b in zip(di, d0)]
                dev = max(abs(2 * (E(a) - E(x)) - (E(a) - E(b))) for a, b, x in zip(di, d0, d1))
                if d1 != want or dev > 1 or p1 != file:
                    errs.append(f'{tag}, away {away}: classic {d0}, in position {di}, SI {d1}, wanted {want} (price {p1})')
                if any(not (a <= x <= b) for a, x, b in zip(s0, s1, si)):
                    errs.append(f'{tag}, away {away}: skills classic {s0} / SI {s1} / in position {si}')
                changed += d1 != d0
                if d1 != d0 and len(out) < 1:
                    out.append(f'{tag}: slot price {p0}; percentage classic {d0[0]} / in position {di[0]} / RUOLI SI {d1[0]} '
                               f'(E {E(d0[0])} / {E(di[0])} / {E(d1[0])}), skills {s0} / {si} / {s1}')
        c.team(t, HUMAN, {pos: (pos, sk, file)})
        team = c.rd(BUF, 684)
        scr0 = _screen(c, slot, pos, 0, snaps[0])
        c.uc.mem_write(BUF, team)
        scr1 = _screen(c, slot, pos, 1, snaps[0])
        c.team(t, HUMAN, {pos: (pos, sk, file)})
        p0 = _adjust(c, slot, pos, 0, snaps[0])[0]
        if scr0 != max(p0, 1) or scr1 != max(c.screen_model(pos, fam, file, p0), 1) or (not hit and scr1 != scr0):
            errs.append(f'{tag}: squad screen NO {scr0} / SI {scr1}; the game\'s price {p0}, model {c.screen_model(pos, fam, file, p0)}')
        elif hit and scr1 != scr0 and len(out) < 2:
            out.append(f'squad screen {scr0} -> {scr1} of {file}')
    if not changed:
        errs.append('no row case changed a percentage')
    # a partial-mask row (no such row ships: the table is poked): RB in an RW slot keeps half of the loss in TACKLING only
    tab = bytes([RB, RW, 8, 50]) + c.tab0[4:]
    c.uc.mem_write(c.band + trrb.TAB, tab)
    t, slot, pos, sk, file = 0, 5, RB, 5, 30
    snap = snaps[0]

    def run(ruoli, **kw):
        c.team(t, HUMAN, {pos: (pos, sk, file)})
        return _adjust(c, slot, pos, ruoli, snap, **kw)
    p0, d0, s0 = run(0)
    pi, di, si = run(0, inpos=file)
    p1, d1, s1 = run(1)
    c.team(t, HUMAN, {pos: (pos, sk, file)})
    scr1 = _screen(c, slot, pos, 1, snap)
    wantd = [E(a) - ((E(a) - E(b)) * 50 + 50) // 100 if i == 3 else b for i, (a, b) in enumerate(zip(di, d0))]
    if d1 != wantd or scr1 != max(p0, 1) or wantd[3] == d0[3]:
        errs.append(f'partial row: classic {d0}, in position {di}, SI {d1}, wanted {wantd}; screen {scr1} (the game\'s {p0})')
    pc, dc, _ = run(1, control=CPU)             # a computer team: 100 for everybody, nothing changes
    pc0, dc0, _ = run(0, control=CPU)
    if dc != dc0 or pc != pc0:
        errs.append(f'computer team: {pc0} {dc0} -> {pc} {dc}')
    c.uc.mem_write(c.band + trrb.TAB, c.tab0)
    pc, dc, _ = run(1, control=CPU)             # (the shipped full row too)
    if dc != dc0 or pc != pc0:
        errs.append(f'computer team, full row: {pc0} {dc0} -> {pc} {dc}')
    stale = struct.pack('<IBBBB', BUF + 38 * pos, 0x7F, 50, 40, 100)     # a keeper (slot 0) with a pending row left behind
    pk, dk, _ = run(1, d2=0, state=stale)
    pk0, dk0, _ = run(0, d2=0, state=bytes(8))
    if dk != dk0 or pk is not None or len(dk) != 7:
        errs.append(f'keeper with a stale row: {dk0} -> {dk}')
    return not errs, '; '.join(errs[:5]) or (
        f'{len(cases)} cases x {len(snaps)} seeds x home / away = {runs} triples of AdjustPlayerSkills (classic / in position / '
        f'RUOLI SI, the same random numbers; the game\'s added points seen: {min(adds)}..{max(adds)}): on a row hit each of the '
        f'7 percentages = E_in - (50 x (E_in - E_classic) + 50) // 100, half the classic loss +- 1 point, skills between '
        f'classic and in position; no row / no loss / 4-4-2 slots 9 and 10 / an edited tactic: identical to classic. E.g. '
        f'{"; ".join(out)}. Partial row (poked, TACKLING): that skill only, the others the classic D4, the screen unchanged; '
        'computer team, keeper: nothing')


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
    import swreg
    j = json.load(open(EXE[:-4] + '.syms.json'))['trrb']
    new = lepatch.LEPatch(open(EXE, 'rb').read())
    o1, n1 = LE(open(ORIG, 'rb').read()).obj_bytes(1), new.le.obj_bytes(1)
    s = {k[2:]: v[1] for k, v in j.items() if k.startswith('S.')}
    errs = []
    to = {'APS': 'GPP', 'SQD': 'GPP', 'PCC': 'PCT', 'SSC': 'SS'}
    for k, hook in trrb.HOOKS.items():
        a = s[k]
        if o1[a] != 0xE8 or a + 5 + struct.unpack_from('<i', o1, a + 1)[0] != s[to[k]]:
            errs.append(f'{k}: the original exe has no `call {to[k]}` at obj1+{a:#x}')
        if n1[a:a + 5] != b'\xe8\0\0\0\0' or new.rel_target(1, a + 1) != tuple(j[hook]):
            errs.append(f'{k}: obj1+{a:#x} is not `call {hook}` ({n1[a:a + 5].hex()}, {new.rel_target(1, a + 1)})')
    # GetPlayerPrice and cseg_8FA09 whole (no other module patches them): the original bytes but the one call
    cover = {s['SQD'] + i for i in range(1, 5)}
    for nm, a, b in (('GetPlayerPrice', s['GPP'], s['GPP'] + 0x48E), ('cseg_8FA09', s['SQF'], s['GPP'])):
        d = [i for i in range(a, b) if o1[i] != n1[i] and i not in cover]
        if d:
            errs.append(f'{nm}: {len(d)} bytes differ from the original exe, first obj1+{d[0]:#x}')
    used = j['@end'][1] - swreg.TRRB_AT
    if swreg.TRRB_END - swreg.TRRB_AT - used < trrb.FLOOR:
        errs.append(f'the band: {used} B used of {swreg.TRRB_END - swreg.TRRB_AT:#x}, under the {trrb.FLOOR} B floor')
    msg = (f'the four calls = `call` + a self-relative fixup to the band\'s hooks; GetPlayerPrice + cseg_8FA09 otherwise = the '
           f'original exe; band {used} of {swreg.TRRB_END - swreg.TRRB_AT:#x} B ({swreg.TRRB_END - swreg.TRRB_AT - used} left, floor {trrb.FLOOR})')
    if OFF_EXE:
        off = lepatch.LEPatch(open(OFF_EXE, 'rb').read())
        f1 = off.le.obj_bytes(1)
        d = trrb.structural(f1, n1, s)
        if d:
            errs.append(f'TRRB_OFF exe: obj1 differs outside the four rel32s at {len(d)} bytes, first obj1+{d[0]:#x}')
        for k in trrb.HOOKS:
            if f1[s[k]:s[k] + 5] != o1[s[k]:s[k] + 5] or off.rel_target(1, s[k] + 1):
                errs.append(f'TRRB_OFF exe: obj1+{s[k]:#x} is not the original call')
        o4 = off.le.obj_bytes(4)
        if len(o4) > swreg.TRRB_AT and any(o4[swreg.TRRB_AT:swreg.TRRB_END]):
            errs.append('TRRB_OFF exe: the TRRB band is not empty')
        same = [n for n in (2, 3) if off.le.obj_bytes(n) != new.le.obj_bytes(n)]
        if same:
            errs.append(f'TRRB_OFF exe: obj {same} differ')
        msg += f'; against the TRRB_OFF build ({os.path.basename(os.path.dirname(os.path.dirname(OFF_EXE)))}): obj1 equal but the 16 rel32 bytes, obj2 / obj3 equal, its four calls the original ones, its band empty'
    else:
        msg += ' (HT_TRRB_OFF_EXE not set: the cmp against a TRRB_OFF=1 build not run)'
    return not errs, '; '.join(errs[:5]) or msg
