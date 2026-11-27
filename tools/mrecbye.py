"""4.3 (Enzo 25/11, Auckland City): REGISTRO GESTIONE said 'SCON. ALLA FASE 1' (knocked out in round 1) for a
national cup the career club had not entered yet - a club with a first-round bye (lib97 nc_bye: ties.csv byes, BYE_TAB)
waits at list[N - b ..], outside round 1's 2 x [4Fh] clubs, and the season record's cup branch (cseg_39916 ->
cseg_39BB9: FindTeamInDIY, dseg_168A67 = 1: not among the round's clubs) took it for a loser.

Four hooks (obj1, the original exe's code; rel32 calls / jmps, the replaced instructions' fixups removed). Code at
OBJ1FREE's sub-band MRECBYE (swreg.OBJ1FREE_USE, patch.py's walk; MC 26/11); one absolute reference per hook (REGB: obj2's D7, the
game's data at fixed obj2 distances), its own data position-independent (call / pop).
1. the cup branch's `call FindTeamInDIY` -> mb_fti: the game's call, then, when the club is out (dseg_168A67 != 0) of a
   cup with byes (lib97's bye_find: id, clubs, world) and its first place in the contest order (+2CDh, team numbers at
   +24Dh, as FindTeamInDIY scans) is p >= N - b and p >= 2 x [4Fh] - a bye club still waiting -, dseg_168A67 := 0 and
   mb_pend := 1: the branch goes on to cseg_39D78 (STILL IN COMPETITION, -104);
2. cseg_39D78 (`mov word [D1], -104; retn`) -> mb_still: -107 when mb_pend (cleared), else -104;
3. cseg_3892C's '-' check (`mov [A0], aDash; cmp word [D4], -106; jz short print; 4 nops`) -> `call mb_txt; jz near
   print` + nops: -106 the game's '-', -107 the exe language's TO BE PLAYED (winners.py's own words), ZF = 1 for both.
4. cseg_39CA0's halving start (`mov ax, [esi + 31h]; mov word [D0], ax`) -> `call mb_n` + nops: for a cup with byes
   the round number of a club knocked out (SCON. ALLA FASE n, from its place) is counted from the bracket, 2 x round
   2's clubs rounded up to a power of 2, not from N (round 1's clubs + the byes): a bye club beaten in its first match
   read FASE 1 in 4.2, now FASE 2 (MC 26/11: the right n). MRECBYE_NONFIX=1: the game's n (the red twin).
Hooks 1-3 act only while the contest's current round [57h] is 0 (round 1): once round 1 is played, nc_adv puts the byes among
round 2's clubs and the record is the game's own (-104 still in, or the round the club went out in).
The other contest kinds (league, groups / stages) are untouched."""
import os
import re
import struct

import nasmcave
import sacups

TEXTS = {'it': b'DA GIOCARE', 'en': b'TO BE PLAYED', 'fr': b'A JOUER', 'de': b'NOCH OFFEN'}   # (= winners.TEXTS[1])
CODE = -107

ASM = r"""
mb_fti:                                 ; replaces the cup branch's `call FindTeamInDIY` (cseg_39BB9)
    call FTI
    pushad
    mov ebp, REGB                       ; (the one absolute reference: obj2, the pseudo register D7; the game's
    cmp word [ebp + O_D168], 0          ;  data at fixed obj2 distances from it)
    je .x
    mov ebx, [ebp + O_A6]               ; (the contest)
    mov al, [ebx + 2Dh]
    mov cx, [ebx + 31h]
    push ebx
    push ebp
    call BYE_FIND                       ; (lib97: CF = 0 -> esi = (id, world, clubs, byes))
    pop ebp
    pop ebx
    jc .x
    cmp word [ebx + 57h], 0             ; (the contest's current round: 0 = round 1 not played yet - from round 2
    jne .x                              ;  the byes have entered, the game's own record; record_bye_cup_after)
    movzx ecx, word [ebx + 31h]         ; N
    movzx eax, byte [esi + 3]           ; b
    mov esi, ecx
    sub esi, eax                        ; N - b
    movzx edx, word [ebx + 4Fh]
    add edx, edx                        ; 2 x [4Fh]: this round's clubs
    cmp esi, edx
    jae .m
    mov esi, edx                        ; (p must be >= both)
.m: mov ax, [ebp + O_SEL]
    xor edi, edi
.l: cmp edi, ecx
    jae .x
    movsx edx, byte [ebx + 2CDh + edi]
    cmp ax, [ebx + 24Dh + edx * 2]
    je .f
    inc edi
    jmp .l
.f: cmp edi, esi
    jb .x
    mov word [ebp + O_D168], 0
    call .q
.q: pop eax
    mov byte [eax + mb_pend - .q], 1
.x: popad
    ret

mb_still:                               ; replaces cseg_39D78's `mov word [D1], -104; retn`
    pushfd
    push eax
    push ebp
    mov ebp, REGB
    mov word [ebp + O_D1], -104
    call .q
.q: pop eax
    cmp byte [eax + mb_pend - .q], 0
    je .r
    mov byte [eax + mb_pend - .q], 0
    mov word [ebp + O_D1], CODE
.r: pop ebp
    pop eax
    popfd
    ret

mb_txt:                                 ; replaces `mov [A0], aDash; cmp word [D4], -106` (+ jz short print): ZF = 1
    push eax                            ; for -106 (the game's '-') and -107 (TO BE PLAYED)
    push ebp
    mov ebp, REGB
    lea eax, [ebp + O_ADASH]
    mov [ebp + O_A0], eax
    cmp word [ebp + O_D4], -106
    je .r
    cmp word [ebp + O_D4], CODE
    jne .r
    call .q
.q: pop eax
    add eax, MB_TEXT - .q
    mov [ebp + O_A0], eax
    cmp eax, eax
.r: pop ebp
    pop eax
    ret
mb_n:                                   ; replaces cseg_39CA0's `mov ax, [esi + 31h]; mov word [D0], ax` (esi = the
    pushad                              ; contest): the start of the round-number halving (a club out after the
    mov ebp, REGB                       ; quarter-finals: SCON. ALLA FASE n from its place D1). The game halves N =
    mov ebx, esi                        ; [31h]; a cup with byes has N = round 1's clubs + b, not a power of 2, so
    mov cx, [ebx + 31h]                 ; a club out in round 2 read FASE 1. With byes the halving starts from the
    mov [ebp + O_D0], cx                ; bracket: 2 x round 2's clubs ((N - b) / 2 + b) rounded up to a power of 2
    mov al, [ebx + 2Dh]                 ; (= N for a cup without byes: untouched)
    push ebp
    push ebx
    call BYE_FIND
    pop ebx
    pop ebp
    jc .x
    movzx eax, word [ebx + 31h]
    movzx edx, byte [esi + 3]           ; b
    sub eax, edx
    shr eax, 1
    add eax, edx                        ; round 2's clubs
    dec eax
    mov ecx, 2
.r: test eax, eax
    jz .d
    shr eax, 1
    shl ecx, 1
    jmp .r
.d: mov [ebp + O_D0], cx
.x: popad
    ret
mb_pend: db 0
MB_TEXT: db TEXT_BYTES, 0
"""


def sites(p):
    """(the cup branch's FindTeamInDIY call, cseg_39D78, the '-' check, D168A67 (obj, off), selTeamNumber (obj, off),
    aDash (obj, off), D1, D4, A0, A6) of an exe - the original's or a patched one (the code bytes are the original's)."""
    d = p.le.obj_bytes(1)
    r = sacups.regs(p.le.obj_bytes(1))
    D7, A0 = r['D7'], r['A0']
    D1, D4, A6 = D7 - 24, D7 - 12, A0 + 24
    P = lambda a: re.escape(struct.pack('<I', a))
    run = b''.join(b'\x66\xc7\x05' + struct.pack('<I', D1) + struct.pack('<H', v) + b'\xc3'
                   for v in (0xFF9C, 0xFF9B, 0xFF9A, 0xFF99, 0xFF98))
    m = [x.start() for x in re.finditer(re.escape(run), d)]
    assert len(m) == 1, ('mrecbye: cseg_39D50 run', m)
    still = m[0] + 40
    m2 = [x.start() for x in re.finditer(rb'\xc7\x05' + P(A0) + rb'.{4}\x66\x83\x3d' + P(D4) + rb'\x96\x74.\x90{4}', d, re.S)]
    assert len(m2) == 1, ('mrecbye: the - check', m2)
    m3 = [x.start() for x in re.finditer(rb'\x8b\x35' + P(A6) + rb'\x66\x8b\x46\x55\x66\x0b\xc0\x0f\x85', d)]
    assert len(m3) == 1, ('mrecbye: the cup branch', m3)
    sel = d.find(b'\x66\xa1', m3[0] + 15, m3[0] + 40)
    call = d.find(b'\xe8', sel + 6, sel + 200)
    flag = d.find(b'\x66\xa1', call + 5, call + 200)
    assert sel > 0 and call > 0 and flag > 0, ('mrecbye: cup branch shape', sel, call, flag)
    m4 = [x.start() for x in re.finditer(rb'\x66\xc7\x05.{4}\xff\xff\x8b\x35' + P(A6) + rb'\x66\x8b\x46\x31\x66\xa3', d, re.S)]
    m4 = [x + 15 for x in m4 if x > call]
    assert m4 and m4[0] < call + 400, ('mrecbye: cseg_39CA0 halving', m4)
    return dict(half=m4[0], D0=struct.unpack_from('<I', d, m4[0] + 6)[0], call=call, fti=call + 5 + struct.unpack_from('<i', d, call + 1)[0], still=still, dash=m2[0],
                d168=p.target(1, flag + 2), sel=p.target(1, sel + 2), adash=p.target(1, m2[0] + 6),
                D1=D1, D4=D4, A0=A0, A6=A6)


def patch(p, at, lang, bye_find):
    """Code at obj1:at (bye_find: lib97's label, obj1); returns the end."""
    import lepatch
    s = sites(lepatch.LEPatch(bytes(p.le.data)))
    assert bytes(p.get(1, s['still'], 10)) == b'\x66\xc7\x05' + struct.pack('<I', s['D1']) + b'\x98\xff\xc3', 'mb site 2'
    assert bytes(p.get(1, s['call'], 1)) == b'\xe8', 'mb site 1'
    D7 = s['D1'] + 24
    assert s['d168'][0] == s['sel'][0] == s['adash'][0] == 2, ('mrecbye: the game data not all in obj2', s)
    rel = lambda off: (0, off - D7)
    sym = {'FTI': (1, s['fti']), 'BYE_FIND': (1, bye_find), 'REGB': (2, D7),
           'O_D168': rel(s['d168'][1]), 'O_SEL': rel(s['sel'][1]), 'O_ADASH': rel(s['adash'][1]),
           'O_A6': rel(s['A6']), 'O_D0': rel(s['D0']), 'O_D1': rel(s['D1']), 'O_D4': rel(s['D4']), 'O_A0': rel(s['A0']),
           'CODE': (0, CODE), 'TEXT_BYTES': (0, ', '.join(str(b) for b in TEXTS[lang]))}
    code, fix = nasmcave.assemble(ASM, at, sym)
    lab = nasmcave.labels(ASM, at, sym)
    assert not any(p.get(1, at, len(code))), 'mrecbye: room not free'
    p.put(1, at, code)
    assert len(fix) == 4, ('mrecbye: one base reference per hook', len(fix))   # (CLAUDE.md: the LE header padding)
    for o, t_obj, t_off in fix:
        p.add_ptr(1, at + o, t_obj, t_off)
    c = s['call']
    p.put(1, c + 1, struct.pack('<i', lab['mb_fti'] - (c + 5)))
    a = s['still']
    p.remove(1, a + 3)                                   # (mov word [D1]: its D1 fixup)
    p.put(1, a, b'\xe9' + struct.pack('<i', lab['mb_still'] - (a + 5)) + b'\x90' * 5)
    a = s['dash']
    rel = struct.unpack('b', bytes(p.get(1, a + 19, 1)))[0]
    target = a + 20 + rel                                # (@@print_string)
    for o in (2, 6, 13):                                 # (mov [A0], aDash: A0 + aDash; cmp [D4]: D4)
        p.remove(1, a + o)
    new = b'\xe8' + struct.pack('<i', lab['mb_txt'] - (a + 5))     # call mb_txt; jz near print (rel32: the short
    p.put(1, a, new + b'\x0f\x84' + struct.pack('<i', target - (a + 11)) + b'\x90' * 13)   # one's reach is gone)
    a = s['half']
    assert bytes(p.get(1, a, 6)) == b'\x66\x8b\x46\x31\x66\xa3', 'mb site 4'
    if os.environ.get('MRECBYE_NONFIX') != '1':          # (record_bye_cup_after's red twin: the game's n)
        p.remove(1, a + 6)                               # (mov word [D0], ax: its D0 fixup)
        p.put(1, a, b'\xe8' + struct.pack('<i', lab['mb_n'] - (a + 5)) + b'\x90' * 5)
    LABELS.update(lab)
    LOG.append(f'mrecbye: a bye club before its cup entry -> {TEXTS[lang].decode()} (code {CODE}): obj1+{at:#x} '
               f'({len(code)} B), sites +{c:#x} / +{s["still"]:#x} / +{s["dash"]:#x} / +{s["half"]:#x}')
    print('exe: ' + LOG[-1])
    return at + len(code)


LABELS = {}
LOG = []
