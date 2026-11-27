"""4.3 (Enzo 25/11, Auckland City): the NZ National League championship's CAPO CANNONIERI DI COMPETIZIONE listed
continental goals - the Intercontinental / OFC scorers of every club in the selection (Auckland City's, MC ALGIERS',
JUVENTUS', ...) - instead of the championship's. gplay plays the championship (and the Poule Scudetto) as a slot-3
contest with an id FC..FE; its goals go to the players' LEGA counter (goalslot), but the scorers screen (dseg_1733C6,
D0 = the slot) reads counter D0 (3: INT) of every club in the selection (dseg_173472).

MC 26/11 scope (a)+(b), read side only: when D0 = 3 and the contest on screen (DIY +2Dh) has an id FC..FE,
(a) counter 0 (LEGA) and (b) only the contest's own clubs: its rows (DIY +31h clubs, row k's team record at
selTeams + [DIY + 2B3h + 12h k]; the career club's row points at careerTeam), the career club as dseg_173472 counts it
(careerTeam, career mode, dseg_E0052 = 0). Any other slot / id (the Intercontinental: slot 3, another id) is the
game's own code. Limitation (notes): LEGA holds a player's regional league goals and his championship goals together.

One site, in place on obj2's frozen page: dseg_1733C6's first 19 B (`cmp word [D0], 4; jnz +9; mov word [D0], 0`, the
two D0 fixups) -> `jmp nz_sc` (one rel32 fixup) + 14 nops. Code in OBJ1FREE's MRECBYE sub-band after mrecbye's
(swreg.OBJ1FREE_USE); one absolute reference (REGB: obj2's D7, the game's data at fixed obj2 distances), rel32 fixups
for its calls / jmps into obj2. NZSCORERS_NONFIX=1: not linked (the red twin = 4.2's list)."""
import os
import re
import struct

import nasmcave
import sacups

ASM = r"""
nz_sc:                                  ; replaces dseg_1733C6's `cmp word [D0], 4; jnz; mov word [D0], 0`
    push ebp
    mov ebp, REGB
    cmp word [ebp + O_D0], 4
    je .z
    cmp word [ebp + O_D0], 3
    jne .g
    mov al, [ebp + O_DIY + 2Dh]         ; (the contest on screen: gplay's domestic slot-3 ids FC..FE)
    sub al, 0FCh
    cmp al, 2
    jbe .nz
.g: pop ebp
    jmp BACK                            ; (dseg_1733D9: the game's own list)
.z: mov word [ebp + O_D0], 0
    jmp .g
.nz:
    push dword [ebp + O_A0]             ; (the contest's name)
    pushad
    call INIT                           ; InitHighestScorersTable
    popad
    xor ebx, ebx
.l: cmp bx, [ebp + O_DIY + 31h]
    jae .d
    imul esi, ebx, 12h
    mov esi, [ebp + esi + O_DIY + 2B3h] ; (row k's team record, from selTeams)
    add esi, [ebp + O_SELP]
    mov ax, [esi]
    cmp ax, [ebp + O_SELNO]
    jne .c
    cmp word [ebp + O_GTYPE], GT_CAREER ; (the career club: careerTeam, as dseg_173472 counts it)
    jne .n
    cmp word [ebp + O_E52], 0
    jne .n
    lea esi, [ebp + O_CTEAM]
.c: mov [ebp + O_A0], esi
    mov word [ebp + O_D0], 0            ; (a) LEGA
    pushad
    call ADDTEAM                        ; dseg_1735BC
    popad
.n: inc ebx
    jmp .l
.d: pop dword [ebp + O_A0]
    mov word [ebp + O_D0], 0
    pop ebp
    jmp TAIL                            ; (dseg_1733C6's `mov eax, [A0]; mov diyStatsName, eax; Sort; ShowMenu`)
"""


def sites(p):
    """dseg_1733C6 (obj2) and the game data dseg_173472 uses, from the original's code bytes (any exe language)."""
    d1, d2 = p.le.obj_bytes(1), p.le.obj_bytes(2)
    r = sacups.regs(d1)
    D7, A0 = r['D7'], r['A0']
    D0 = D7 - 28
    P = lambda a: re.escape(struct.pack('<I', a))
    m = [x.start() for x in re.finditer(rb'\x66\x83\x3d' + P(D0) + rb'\x04\x75\x09\x66\xc7\x05' + P(D0) + rb'\x00\x00'
                                        rb'\xff\x35' + P(D0) + rb'\xff\x35' + P(A0) + rb'\xe8', d2)]
    assert len(m) == 1, ('nzscorers: dseg_1733C6', m)
    at = m[0]
    tgt = lambda o: o + 5 + struct.unpack_from('<i', d2, o + 1)[0]
    init, list_ = tgt(at + 31), tgt(at + 60)
    assert d2[at + 0x4D] == 0xA1 and d2[at + 0x30:at + 0x32] == b'\xff\x35', 'nzscorers: dseg_1733C6 shape'
    # dseg_173472: mov eax, [selTeamsPtr]; mov [A0], eax; mov ax, [numSel]; ...; mov ax, [selTeamNumber]; ... call
    # dseg_1735BC ...; cmp word [g_gameType], CAREER; jnz; mov ax, [E0052]; or ax, ax; jnz; mov [A0], careerTeam
    q = re.match(rb'\xa1(.{4})\xa3' + P(A0) + rb'\x66\xa1.{4}\x66\xa3.{4}\x66\x0b\xc0\x0f\x84.{4}\x66\xa1(.{4})', d2[list_:], re.S)
    assert q, 'nzscorers: dseg_173472 head'
    c = re.search(rb'\x66\x83\x3d(.{4})(.)\x75.\x66\xa1(.{4})\x66\x0b\xc0\x75.\xc7\x05' + P(A0) + rb'(.{4})\xff\x35' + P(D0)
                  + rb'\xe8', d2[list_:list_ + 0xD0], re.S)
    assert c, 'nzscorers: dseg_173472 career tail'
    add = tgt(list_ + c.end() - 1)
    assert add == tgt(list_ + 0x5D), ('nzscorers: the two dseg_1735BC calls', hex(add))
    T = lambda off: p.target(2, list_ + off)
    import lp36
    diy = lp36._sites(p)['DIY']
    return dict(at=at, D0=D0, D7=D7, A0=A0, INIT=init, ADD=add, BACK=at + 19, TAIL=at + 0x4D, DIY=diy,
                SELP=T(1), SELNO=T(q.start(2)), GTYPE=T(c.start(1)), E52=T(c.start(3)), CTEAM=T(c.start(4)),
                GT_CAREER=c.group(2)[0])


def patch(p, at, end):
    """Code at obj1:at, inside its band (end: the MRECBYE sub-band's end, swreg.OBJ1FREE_USE); returns the code's end
    (at itself when not linked)."""
    if os.environ.get('NZSCORERS_NONFIX') == '1':
        print('exe: nzscorers not linked (NZSCORERS_NONFIX): 4.2\'s NZ championship scorers')
        return at
    import lepatch
    s = sites(lepatch.LEPatch(bytes(p.le.data)))
    a = s['at']
    assert bytes(p.get(2, a, 19)) == (b'\x66\x83\x3d' + struct.pack('<I', s['D0']) + b'\x04\x75\x09\x66\xc7\x05'
                                      + struct.pack('<I', s['D0']) + b'\x00\x00'), 'nzscorers: site old bytes'
    for k in ('SELP', 'SELNO', 'GTYPE', 'E52', 'CTEAM'):
        assert s[k][0] == 2, ('nzscorers: game data not in obj2', k, s[k])
    D7 = s['D7']
    rel = lambda off: (0, off - D7)
    sym = {'REGB': (2, D7), 'O_D0': rel(s['D0']), 'O_A0': rel(s['A0']), 'O_DIY': rel(s['DIY']),
           'O_SELP': rel(s['SELP'][1]), 'O_SELNO': rel(s['SELNO'][1]), 'O_GTYPE': rel(s['GTYPE'][1]),
           'O_E52': rel(s['E52'][1]), 'O_CTEAM': rel(s['CTEAM'][1]), 'GT_CAREER': (0, s['GT_CAREER']),
           'INIT': (2, s['INIT']), 'ADDTEAM': (2, s['ADD']), 'BACK': (2, s['BACK']), 'TAIL': (2, s['TAIL'])}
    code, fix, rels = nasmcave.assemble_obj(ASM, at, sym, 1)
    lab = nasmcave.labels(ASM, at, sym)
    assert not any(p.get(1, at, len(code))), 'nzscorers: room not free'
    assert at + len(code) <= end, ('nzscorers: past the MRECBYE band end', hex(at + len(code)), hex(end))   # (MC 26/11)
    assert len(code) <= 160, ('nzscorers: over MC\'s 160 B (26/11 option A: 155 B)', len(code))
    assert len(fix) == 1 and len(rels) == 4, ('nzscorers: one base reference, 4 rel32s into obj2', fix, rels)
    p.put(1, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(1, at + o, t_obj, t_off)
    for o, t_obj, t_off in rels:
        p.add_rel(1, at + o, t_obj, t_off)
    p.remove(2, a + 3)                                   # (cmp word [D0], 4 / mov word [D0], 0: their D0 fixups)
    p.remove(2, a + 13)
    p.put(2, a, b'\x90' * 19)
    p.add_rel(2, a + 1, 1, lab['nz_sc'])
    p.put(2, a, b'\xe9')
    LABELS.update(lab)
    LOG.append(f'nzscorers: NZ championship / Poule scorers = LEGA of the contest\'s clubs (slot 3, id FC..FE): '
               f'obj1+{at:#x} ({len(code)} B), site obj2+{a:#x} (fixups 2 -> 1, code +{len(fix) + len(rels)})')
    print('exe: ' + LOG[-1])
    return at + len(code)


LABELS = {}
LOG = []
