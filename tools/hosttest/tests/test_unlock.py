"""4.3 receiver unlock (tools/unlock.c, MC 29/11 slim ruling): the slim C == passes.c step 2 (43-passes 627165d, kept as
hosttest/passes_ref/passes_step2.c) with its release knobs (PASS_ON 1, PASS_UNLOCK 1, UNLOCK_GAP 12, UNLOCK_EDGE 1,
UNLOCK_CTL 0, TP_ON 0), both glues (pa_event) run on the same fake game memory:
- a decision grid: every combination of the step-1 table's inputs that the unlock reads (live, targeted, the receiver
  mapped / another mate / none, human, the latch flags long / spin, spinTimer, ball direction < 0, the speed bands around
  V_SLOW, the bearing around 7 / 64, the predicted stop around reach + GAP, the ball in the air, the receiver / ball on or
  off the pitch, top / bottom team) x the event sequences PASS, PASS TICK, PASS TICK TICK, TICK alone;
- 20000 random games of 2-8 events with fields changed between events;
every event: the game memory and the state (and receiver while not FREE) equal. Red twins (each must be caught): the
unlock off (SP_OK 0), GAP 11, the 7 / 64 bearing swapped, the spinTimer rule dropped, the descriptor by team swapped,
the cancel leaving passingBall, EDGE dropped. Size: .text at -Oz within PASSES (0x800 - 48 stubs - 256 floor)."""
import ctypes
import os
import random
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
SLIM = os.path.join(TOOLS, 'unlock.c')
REF = os.path.join(TOOLS, 'hosttest', 'passes_ref', 'passes_step2.c')
sys.path.insert(0, TOOLS)

G_A6, G_TOP, G_BOT, G_BALL, G_CGT, G_ADJ, G_GSPL, G_ON, G_TAB, G_SPR = 0x100, 0x1000, 0x1200, 0x2000, 0x2100, 0x2104, \
    0x2108, 0x210C, 0x3000, 0x4000
T_PLNUM, T_SPR, T_CTL, T_PTR, T_PBALL, T_PTO, T_SPIN, T_LSPIN, T_RSPIN, T_LONG = \
    0x04, 0x14, 0x20, 0x24, 0x58, 0x5A, 0x76, 0x78, 0x7A, 0x7C
S_X, S_Y, S_Z, S_DIR, S_SPD, S_DX, S_DY, S_FDIR = 0x20, 0x24, 0x28, 0x2A, 0x2C, 0x3A, 0x3C, 0x52
EV_PASS, EV_TICK = 1, 2
PS_FREE = 0
KNOBS = bytes([1, 1, 12, 0, 1, 0, 0, 0, 5, 0, 72, 32, 200, 0, 48, 24, 16, 0, 0]) + bytes(13)   # (the release row)


def _build(text, tag):
    d = tempfile.mkdtemp(prefix='unlock_')
    src, lib = os.path.join(d, f'{tag}.c'), os.path.join(d, f'{tag}.dylib')
    open(src, 'w').write(text)
    r = subprocess.run(['cc', '-shared', '-fPIC', '-O1', '-Wall', '-Werror', '-Wno-unused-function', '-o', lib, src],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    L = ctypes.CDLL(lib)
    L.pa_event.argtypes, L.pa_event.restype = [ctypes.c_int], None
    return L


_LIB = {}


def ref():
    if 'ref' not in _LIB:
        _LIB['ref'] = _build('#define PASSES_GLUE\n#define PA_HOST\n' + open(REF).read() +
                             '\nu8 *pa_base, *PA_A6, *PA_BALL, *PA_CGT, *PA_ADJ, *PA_GSPL, *PA_TOP;\n', 'ref')
    return _LIB['ref']


def slim(text=None, tag='slim'):
    if text is None and tag in _LIB:
        return _LIB[tag]
    L = _build('#define UL_HOST\n' + (text or open(SLIM).read()) +
               '\nu8 *pa_base, *PA_A6, *PA_BALL, *PA_ADJ, *PA_GSPL, *PA_TOP, *PA_ON;\n', tag)
    if text is None:
        _LIB[tag] = L
    return L


class Pair:
    """one fake game memory per lib, written identically; ev() runs both and compares"""
    def __init__(self, R, S, on=1):
        self.libs = (R, S)
        self.m = [ctypes.create_string_buffer(0x8000) for _ in self.libs]
        for L, m in zip(self.libs, self.m):
            base = ctypes.addressof(m)
            names = (('pa_base', 0), ('PA_A6', G_A6), ('PA_BALL', G_BALL), ('PA_ADJ', G_ADJ), ('PA_GSPL', G_GSPL),
                     ('PA_TOP', G_TOP))
            names += (('PA_CGT', G_CGT),) if L is R else (('PA_ON', G_ON),)
            for n, off in names:
                ctypes.c_void_p.in_dll(L, n).value = base + off
        k = (ctypes.c_uint8 * 32).in_dll(R, 'pa_knobs')
        ctypes.memmove(k, KNOBS, 32)
        ctypes.memset(ctypes.addressof((ctypes.c_uint8 * 48).in_dll(R, 'pa_desc')), 0, 48)
        ctypes.memset(ctypes.addressof((ctypes.c_uint8 * 4).in_dll(S, 'pa_st')), 0, 4)
        self.w8(G_ON, on)

    def w16(self, a, v):
        for m in self.m:
            struct.pack_into('<h', m, a, v)

    def d32(self, a, v):
        for m in self.m:
            struct.pack_into('<I', m, a, v)

    def w8(self, a, v):
        for m in self.m:
            m[a] = v & 0xFF

    def state(self, k):
        R, S = self.libs
        d = (ctypes.c_uint8 * 48).in_dll(R, 'pa_desc')
        s = (ctypes.c_uint8 * 4).in_dll(S, 'pa_st')
        return (d[24 * k + 1], d[24 * k + 2]), (s[2 * k], s[2 * k + 1])

    def ev(self, e):
        for L in self.libs:
            L.pa_event(e)
        bad = []
        if self.m[0].raw[:G_ON] != self.m[1].raw[:G_ON] or self.m[0].raw[G_ON + 4:] != self.m[1].raw[G_ON + 4:]:
            a = next(i for i in range(0x8000) if self.m[0].raw[i] != self.m[1].raw[i])
            bad.append(f'memory differs at {a:#x}')
        for k in (0, 1):
            (rs, rr), (ss, sr) = self.state(k)
            if rs != ss or (rs != PS_FREE and rr != sr):
                bad.append(f'team {k}: ref {rs}/{rr} slim {ss}/{sr}')
        return bad


def setup(g, rec=0, D=300, human=1, spin=1, longf=1, lsp=0, bottom=False, live=1, pto=1, ptr='rec', bdir=0x10,
          spd=2000, ang=0, bz=0, rx=300, by=200, bx=300, adj=0):
    t = G_BOT if bottom else G_TOP
    g.d32(G_A6, t)
    g.w16(G_GSPL, 100 if live else 99)
    g.w16(G_ADJ, adj)
    for tt in (G_TOP, G_BOT):
        g.d32(tt + T_SPR, G_TAB)
    for j in range(11):
        spr = G_SPR + 0x80 * j
        g.d32(G_TAB + 4 * j, spr)
        g.w16(spr + S_X, 100 + 40 * j)
        g.w16(spr + S_Y, 100 if j == 0 else 150)
        g.w8(spr + S_FDIR, 0x40)
    r = G_SPR + 0x80 * (rec + 1)
    g.w16(r + S_X, rx)
    g.w16(r + S_Y, by + D)
    g.w8(r + S_FDIR, 0x40 + ang)
    g.w16(t + T_PLNUM, human)
    g.d32(t + T_CTL, G_SPR + 0x80 * 10)
    g.d32(t + T_PTR, {'rec': r, 'none': 0, 'other': G_SPR + 0x80 * ((rec + 2) % 10 + 1), 'keeper': G_SPR}[ptr])
    g.w16(t + T_PTO, pto)
    g.w16(t + T_PBALL, 1)
    g.w16(t + T_SPIN, spin)
    g.d32(t + T_LONG, longf)
    g.w16(t + T_LSPIN, lsp)
    g.w16(t + T_RSPIN, 0)
    for o, v in ((S_X, bx), (S_Y, by), (S_Z, bz), (S_DIR, bdir), (S_SPD, spd), (S_DX, bx), (S_DY, by + 700)):
        g.w16(G_BALL + o, v)
    g.w8(G_BALL + S_FDIR, 0x40)
    return t


def reach(v, a):
    if not a or v <= a:
        return 0
    n = (v - 1) // a
    s = n * v - a * (n * (n + 1) // 2)
    return (s // 64 * 5207) >> 16


def grid():
    """the decision grid's setups (kwargs)"""
    out = []
    for spd in (0, 400, 511, 512, 1500, 3000):
        rp = reach(spd, 13)
        for D in sorted({rp + 12, rp + 13, rp + 14, rp - 5, 40, 600}):
            for ang in (0, 7, 8, 64, 65, -7, -8, -64, -65):
                for latch in ((1, 0, 1), (0, 1, 1), (0, 0, 1), (1, 0, 0)):
                    out.append(dict(spd=spd, D=max(D, 1), ang=ang, longf=latch[0], lsp=latch[1], spin=latch[2]))
    base = dict(spd=1500, D=reach(1500, 13) + 40, ang=0)
    for kw in (dict(human=0), dict(live=0), dict(pto=0), dict(ptr='none'), dict(ptr='other'), dict(ptr='keeper'),
               dict(bdir=-1), dict(bz=5), dict(bottom=True), dict(rx=60), dict(rx=60, bx=60), dict(rx=60, bx=100),
               dict(rx=620, by=300), dict(rec=9), dict(rec=4, bottom=True), dict(adj=30), dict(adj=-5),
               dict(D=-100), dict(D=0)):
        out.append(dict(base, **kw))
    return out


SEQS = ((EV_PASS,), (EV_PASS, EV_TICK), (EV_PASS, EV_TICK, EV_TICK), (EV_TICK,), (EV_PASS, EV_TICK, EV_PASS, EV_TICK))


def chk_twin(S, R=None, n_rand=20000, on=1, seed=4301):
    R = R or ref()
    bad, n = [], 0
    for kw in grid():
        for seq in SEQS:
            g = Pair(R, S, on)
            setup(g, **kw)
            for e in seq:
                f = g.ev(e)
                n += 1
                if f:
                    bad.append(f'grid {kw} {seq}: {f[0]}')
                    break
            if len(bad) > 4:
                return bad, n
    rnd = random.Random(seed)
    for t in range(n_rand):
        g = Pair(R, S, on)
        kw = dict(rec=rnd.randrange(10), D=rnd.randrange(-50, 700), human=rnd.random() < .8, spin=rnd.choice((0, 1, 2)),
                  longf=rnd.random() < .5, lsp=rnd.random() < .3, bottom=rnd.random() < .5, live=rnd.random() < .9,
                  pto=rnd.random() < .9, ptr=rnd.choice(('rec', 'rec', 'rec', 'none', 'other')),
                  bdir=rnd.choice((0x10, 0x30, -1)), spd=rnd.randrange(0, 3200), ang=rnd.randrange(-128, 128),
                  bz=rnd.choice((0, 0, 0, 3)), rx=rnd.randrange(40, 640), by=rnd.randrange(100, 800),
                  bx=rnd.randrange(40, 640), adj=rnd.randrange(-10, 40))
        t_ = setup(g, **kw)
        for _ in range(rnd.randrange(2, 9)):
            if rnd.random() < .5:                  # (fields change between events)
                c = rnd.randrange(6)
                if c == 0:
                    g.w16(G_BALL + S_SPD, rnd.randrange(0, 3200))
                elif c == 1:
                    g.w16(G_BALL + S_X, rnd.randrange(40, 640))
                elif c == 2:
                    g.w16(t_ + T_PTO, rnd.random() < .8)
                elif c == 3:
                    g.w16(G_GSPL, rnd.choice((100, 100, 3)))
                elif c == 4:
                    g.w8(G_BALL + S_FDIR, rnd.randrange(256))
                else:
                    g.d32(G_A6, G_BOT if t_ == G_TOP and rnd.random() < .3 else t_)
            e = EV_PASS if rnd.random() < .3 else EV_TICK
            f = g.ev(e)
            n += 1
            if f:
                bad.append(f'random {t} {kw}: {f[0]}')
                break
        if len(bad) > 4:
            break
    return bad, n


TWINS = [
    ('GAP 11', 'N_MATES = 10, GAP = 12,', 'N_MATES = 10, GAP = 11,'),
    ('bearing 7 / 64 swapped', 'held = dd <= (v >= V_SLOW ? 64 : 7);', 'held = dd <= (v >= V_SLOW ? 7 : 64);'),
    ('spinTimer rule dropped', "if (W16(b, S_DIR) < 0 || !W16(t, T_SPIN)) held = 0;", 'if (W16(b, S_DIR) < 0) held = 0;'),
    ('descriptor by team swapped', 'd = pa_st[t != PA_TOP];', 'd = pa_st[t == PA_TOP];'),
    ('cancel leaves passingBall', '    W16(t, T_PBALL) = 0;\n', ''),
    ('EDGE dropped', 'if (!held && (onpitch(r) || !onpitch(b))) return;', 'if (!held) return;'),
]


def test_unlock_twin():
    bad, n = chk_twin(slim())
    assert not bad, bad
    return True, f'slim == step 2 (release knobs): {len(grid())} grid setups x {len(SEQS)} sequences + 20000 random games, {n} events'


def test_unlock_red_twins():
    src = open(SLIM).read()
    caught, bad = [], []
    f, _ = chk_twin(slim(), n_rand=2000, on=0)       # (the unlock off: SP_OK 0 must differ from the step-2 unlock)
    (caught if f else bad).append(f'unlock off -> {f[0] if f else "NOT CAUGHT"}')
    for k, (name, a, b) in enumerate(TWINS):
        if src.count(a) != 1:
            bad.append(f'{name}: pattern found {src.count(a)} times')
            continue
        f, _ = chk_twin(slim(src.replace(a, b), f'tw{k}'), n_rand=4000)
        (caught if f else bad).append(f'{name} -> {f[0][:90] if f else "NOT CAUGHT"}')
    assert not bad, bad
    return True, f'red twins: {len(caught)}/{len(TWINS) + 1} caught (unlock off, ' + ', '.join(t[0] for t in TWINS) + ')'


def test_unlock_off_is_the_game():
    """SP_OK 0 (SWOS++ / GAMEPLAY ORIGINALE): pa_event writes nothing, whatever the game (the 1996 game)"""
    S = slim()
    rnd = random.Random(7)
    for t in range(3000):
        g = Pair(ref(), S, 0)
        setup(g, D=rnd.randrange(0, 500), spd=rnd.randrange(0, 3000), ang=rnd.randrange(-20, 20))
        before = g.m[1].raw
        for e in (EV_PASS, EV_TICK, EV_TICK):
            S.pa_event(e)
        assert g.m[1].raw == before, f'SP_OK 0: a write (game {t})'
    return True, 'SP_OK 0: no write in 3000 games x PASS TICK TICK'


def test_unlock_size():
    import cobj
    o = os.path.join(tempfile.mkdtemp(prefix='ulsz_'), 'u.o')
    subprocess.run(['clang', *cobj.CFLAGS, '-Oz', '-c', SLIM, '-o', o], check=True)
    r = subprocess.run(['objdump', '-h', o], capture_output=True, text=True).stdout
    text = next(int(ln.split()[2], 16) for ln in r.splitlines() if ' .text ' in ln)
    assert text <= 0x800 - 48 - 256, text
    return True, f'.text {text} B at -Oz (<= {0x800 - 48 - 256})'
