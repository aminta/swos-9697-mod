"""4.3.1 (David, a 4.3 career: the fixtures list and the domestic transfer list left to DOS; MC 6473 / 6478): a club's team number healed at the career load.

Before 4.3.1 the team strength of a long bench could write byte 1, the place in the file, of the NEXT cached club (benchx bx_strcap stops that): two records with one
team word, int 3 at FindTeamInCache. The global number (+2) is intact. Of two records with one word, t gets its place from u's (number - place) when a third club v of
the file shares it: the damaged record's value nobody else has, so only it is rewritten. The 5.0 routine (preimp.c preimp_heal, 25c0339) as it is, in nasm: preimp.c is
not in 4.3. Run in front of mkt_prevslot (an after_load call of its own does not fit obj1's cave). HEAL_NONFIX=1: not linked (the red twin)."""
import os

import nasmcave

ASM = r"""
heal_words:                             ; esi = the first record, ebp = past the last, edi = t, ebx = u, eax = v
    push dword 684
    mov esi, [MKT_SELP]
    movzx ebp, word [MKT_NSEL]
    imul ebp, [esp]
    add ebp, esi
    mov edi, esi
.1: mov ebx, esi
.2: mov ax, [edi]
    cmp ax, [ebx]
    jne .5
    mov dx, [ebx + 1]                   ; dl = u's number, dh = u's global low
    sub dh, dl
    mov dl, [ebx]                       ; dl = the file, dh = u's (number - place)
    mov eax, esi
.3: cmp eax, ebx
    je .4
    cmp [eax], dl
    jne .4
    mov cx, [eax + 1]
    sub ch, cl
    cmp dh, ch
    jne .4
    mov cl, [edi + 2]
    sub cl, dh
    mov [edi + 1], cl
.4: add eax, [esp]
    cmp eax, ebp
    jb .3
.5: add ebx, [esp]
    cmp ebx, ebp
    jb .2
    add edi, [esp]
    cmp edi, ebp
    jb .1
    pop eax
    mov eax, NEXT                       ; on into the after_load routine whose call this one took (the trailer's pushad is around)
    jmp eax
"""
LABELS = {}


def on():
    return os.environ.get('HEAL_NONFIX') != '1'


def patch(p, at, selp, nsel, nxt, obj=4):
    """Code at obj:at; selp / nsel: (obj, off) of selTeamsPtr and g_numSelectedTeams; nxt: the routine run next. Returns its end."""
    code, cfix = nasmcave.assemble(ASM, at, {'MKT_SELP': selp, 'MKT_NSEL': nsel, 'NEXT': nxt})
    assert not any(p.get(obj, at, len(code))), 'heal: room not free'
    p.put(obj, at, code)
    for o, t_obj, t_off in cfix:
        p.add_ptr(obj, at + o, t_obj, t_off)
    LABELS.update(at=at, size=len(code))
    print(f'exe: a doubled team word healed at every career load: obj{obj}+{at:#x} ({len(code)} B)')
    return at + len(code)
