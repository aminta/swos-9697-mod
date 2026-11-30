"""4.3 receiver unlock (Marco 18/11, an original-game bug; MC GO 27/11, slim ruling 29/11): a short ground pass that stops
before a human team's receiver no longer leaves him standing still watching it. tools/unlock.c = passes.c step 2
(43-passes 627165d: sites P and F, "the unlock only") with its release knobs as constants, no knob row / descriptors /
through pass; linked in obj4 PASSES 0x34300..0x34B00 (swreg: PRESS2's 4.3 reservation), >= 256 B left (MC floor).
- sites P: the two `push D0 A0 A1 A2 A3 / call DoPass / pop` calls -> ul_p (DoPass, then pa_event(EV_PASS));
- site F: the second call of `call UpdateControlledPlayer / call UpdatePlayerBeingPassedTo / mov esi, A6 / mov ax,
  [esi + 4] / mov D0, ax` -> ul_f (the call the site had - the original UpdatePlayerBeingPassedTo, asserted - then
  pa_event(EV_TICK));
- ON = setpieces' SP_OK bit 0 (no SWOS++, GAMEPLAY ORIGINALE off: MC 29/11, as every 4.3 gameplay change).
UNLOCK=0 (test switch): not linked (the red twin: 4.3 without the unlock). UNLOCK_NOWRITE=1 (test switch): linked, every
read and decision made, the cancel's two game writes compiled out (unlock_trace's REF: the same code path, so a trace equal
to NEW's proves no cancel happened)."""
import os
import re
import struct

LABELS = {}
FLOOR = 256
STUB = 48                               # the asm stubs at the band start; the C after them
ASM = """
; ==== 4.3 receiver unlock (unlock.py): the sites' stubs; pa_event(ev) reads the team from A6. Registers and the game's
;      return value kept (pushad after the call).
ul_tab:
    jmp near ul_f                       ; (+0: site F)
    jmp near ul_p                       ; (+5: sites P, both `call DoPass`)
ul_f:
    call PREV_F
    pushad
    push byte 2                         ; (EV_TICK)
    call PA_EVENT
    pop eax
    popad
    ret
ul_p:
    call DOPASS
    pushad
    push byte 1                         ; (EV_PASS)
    call PA_EVENT
    pop eax
    popad
    ret
"""


def on():
    """UNLOCK=0 = off; and only with set pieces' band (its ON = SP_OK): a pure DIFF_TRACE build has no OPTIONS rows, no
    set pieces (setpieces.on() = difficulty.knobs()) - there the unlock is off too, as in the original game (43-int 0440284)"""
    import setpieces
    return os.environ.get('UNLOCK', '1') != '0' and setpieces.on()


def sites(p, sym):
    """(site F obj1 offset, its original target, [sites P], DoPass) from the original bytes (step 2's pa_sites)."""
    from difficulty import _t
    d = p.le.obj_bytes(1)
    var = lambda k: (2, sym['D0_'][1] + 4 * k)
    m = [x.start() for x in re.finditer(rb'\xe8....\xe8....\x8b\x35....\x66\x8b\x46\x04\x66\xa3', d, re.S)]
    m = [o for o in m if _t(p, o + 12) == var(14) and _t(p, o + 22) == var(0)]
    assert len(m) == 1, ('unlock: site F', [hex(x) for x in m])
    f = m[0] + 5
    upb = (1, f + 5 + struct.unpack_from('<i', d, f + 1)[0])
    P = []
    for x in re.finditer(rb'(?=\xff\x35....\xff\x35....\xff\x35....\xff\x35....\xff\x35....\xe8....\x8f\x05)', d, re.S):
        o = x.start()
        if [_t(p, o + 2 + 6 * i) for i in range(5)] == [var(0), var(8), var(9), var(10), var(11)]:
            P.append(o + 30)
    tg = {}
    for o in P:
        tg.setdefault((1, o + 5 + struct.unpack_from('<i', d, o + 1)[0]), []).append(o)
    dop = [k for k, v in tg.items() if len(v) == 2 and d[k[1]:k[1] + 3] == b'\x66\xc7\x05'
           and d[k[1] + 9:k[1] + 12] == b'\x66\xc7\x05']
    assert len(dop) == 1, ('unlock: sites P (DoPass)', {hex(k[1]): [hex(v) for v in vs] for k, vs in tg.items()})
    for o in tg[dop[0]] + [f]:
        assert all(_t(p, x) is None for x in range(o, o + 5)), 'unlock: a fixup in the 5 overwritten bytes'
        assert bytes(p.get(1, o, 5)) == d[o:o + 5], ('unlock: site already patched', hex(o))
    return f, upb, tg[dop[0]], dop[0]


def top(p, sym):
    """topTeamData's obj2 offset (FindClosestPlayerToBallFacing's `mov A3, offset topTeamData`; step 2's _top)."""
    import buildup
    import slow
    from difficulty import _t
    _, s = buildup.find(p, sym)
    fcp = s['FCP'][1]
    tops = [x.start() for x in re.compile(rb'\xc7\x05........', re.S).finditer(p.le.obj_bytes(1), fcp, fcp + 0x80)
            if _t(p, x.start() + 2) == (2, sym['D0_'][1] + 4 * 11)]
    assert tops, 'unlock: FindClosestPlayerToBallFacing: mov A3, offset topTeamData'
    t, cgt = p.target(1, tops[0] + 6), slow.find(p)['CGT']
    assert t[0] == cgt[0] == 2, (t, cgt)
    return t[1]


def adj(p, sym):
    """UpdateBall's `mov ax, [ADJ]; add [D0], ax` -> pitchBallSpeedReductionAdjustment (obj2; step 2's pa_adj)."""
    from difficulty import _t
    d = p.le.obj_bytes(1)
    tp = top(p, sym)
    h = [x.start() for x in re.finditer(rb'\x66\xa1....\x66\x0b\xc0\x75.\x66\xa1....\x66\x0b\xc0\x75.\x66\xa1....'
                                        rb'\x66\x01\x05', d, re.S)]
    h = [o for o in h if _t(p, o + 2) == (2, tp + 0x28) and _t(p, o + 13) == (2, tp + 0x91 + 0x28)]
    assert len(h) == 1, ('unlock: pitchBallSpeedReductionAdjustment', [hex(x) for x in h])
    return _t(p, h[0] + 24)


FOUND = {}


def prefind(p, sym):
    """difficulty.patch, right after its find() (before any hook): the sites and game symbols unlock.patch links."""
    FOUND.clear()
    if not on():
        return
    import difficulty
    f, upb, sp, dopass = sites(p, sym)
    w1 = difficulty.w1_find(p, sym)
    ball = w1['BALLY']
    FOUND.update(f=f, upb=upb, sp=sp, dopass=dopass,
                 ext={'PA_A6': sym['A6_'], 'PA_BALL': (ball[0], ball[1] - 0x24), 'PA_ADJ': adj(p, sym),
                      'PA_GSPL': w1['GSPL'], 'PA_TOP': (2, top(p, sym))})


def patch(p, lang):
    if not on():
        print('exe: receiver unlock NOT linked (UNLOCK=0, or no set pieces: a pure DIFF_TRACE build)')
        return None
    import cobj
    import difficulty
    import nasmcave
    import setpieces
    import swreg
    at, end = swreg.PASSES_AT, swreg.PASSES_END
    assert FOUND, 'unlock: prefind did not run (difficulty.patch)'
    f, upb, sp, dopass = FOUND['f'], FOUND['upb'], FOUND['sp'], FOUND['dopass']
    prev = p.call_target(1, f)
    assert prev == upb, ('unlock: site F is not the original UpdatePlayerBeingPassedTo (a chain to adopt)', prev, upb)
    for o in sp + [f]:
        assert bytes(p.get(1, o, 5)) == p.le.obj_bytes(1)[o:o + 5], ('unlock: site patched since prefind', hex(o))
    ext = dict(FOUND['ext'], PA_ON=(4, setpieces.LABELS['SP_OK']))
    assert p.le.obj(4).npages * 0x1000 >= end, 'unlock: obj4 pages (patch.py)'
    assert not any(p.get(4, at, end - at)), 'unlock: PASSES band not free'
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'unlock.c')
    obj = cobj.compile_c(src, ['-Oz'] + (['-DUL_NOWRITE'] if os.environ.get('UNLOCK_NOWRITE') else []))
    csyms, cend, bss = cobj.link(p, obj, at + STUB, (4, 0), externs=ext, limit=end - FLOOR, text_obj=4)
    assert not bss, ('unlock: no .bss (the state is .data)', bss)
    asym = {'PREV_F': prev, 'DOPASS': dopass, 'PA_EVENT': csyms['pa_event']}
    code, fix, rel = nasmcave.assemble_obj(ASM, at, asym, 4)
    alab = nasmcave.labels(ASM, at, asym)
    assert alab['ul_tab'] == at and len(code) <= STUB, ('unlock: stubs', len(code))
    p.put(4, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(4, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(4, at + o, t_obj, t_off)
    difficulty._hook(p, f, 5, 5, at)
    for o in sp:
        difficulty._hook(p, o, 5, 5, at + 5)
    left = end - cend
    assert left >= FLOOR, ('unlock: PASSES floor', left)
    LABELS.clear()
    LABELS.update({k: tuple(v) for k, v in csyms.items()})          # ((obj, offset): pa_st, pa_event - the harness's)
    LABELS.update({k: (4, v) for k, v in alab.items() if '.' not in k})
    LABELS.update({k: tuple(v) for k, v in ext.items()})            # (the game's PA_TOP / PA_BALL / PA_ON...: unlock_live)
    print(f'exe: receiver unlock (4.3) obj4+{at:#x}..{cend:#x} in PASSES ({cend - at} B: stubs {len(code)} + C '
          f'{cend - at - STUB}; {left} B left, floor {FLOOR}), site F obj1+{f:#x}, sites P obj1+{sp[0]:#x} / +{sp[1]:#x}, '
          f'ON = SP_OK obj4+{setpieces.LABELS["SP_OK"]:#x}')
    return cend
