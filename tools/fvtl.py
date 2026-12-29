"""5.0 (MC 6177): the friendlies' view opens clubs that are not in the team cache (tools/fvtl.c). Code in the obj3 low
chain; obj1 gets no new byte: VerifyTeamLoaded's dead tail (its RingABell / EndProgram calls, after the int 3) holds a
`jmp [dword]` and the dword, and frview's FV_GO points at our wrapper round fv_go. FVTL=0: a test build without it (the
red twin: VIS. SQUADRE on the friendlies int 3s again)."""
import os
import re
import struct

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fvtl.c')
LABELS = {}

ASM = r"""
fvt_go:                                 ; vc5_go's `jmp [FV_GO]`: the view marked up around frview's fv_go
    pushad
    push es
    push ds
    pop es
    cld
    mov ebx, FVT_D
    push ebx
    call fvt_up
    add esp, 4                          ; (ebx kept by the C)
    pop es
    popad
    call dword [FVT_D + 8]
    mov dword [FVT_D + 16], 0
    ret
fvt_vtl:                                ; VerifyTeamLoaded after a miss (its caller's return on the stack)
    pushad
    push es
    push ds
    pop es
    cld
    mov ebx, FVT_D
    push ebx
    call fvt_rec
    add esp, 4
    pop es
    test eax, eax
    popad                               ; (flags kept)
    jz .n
    cmp eax, eax                        ; (served: ZF = 1, as a team found in the cache)
    ret
.n: jmp dword [FVT_D + 12]              ; the game's int 3
"""


def patch(p, at, end):
    """At obj3 + at (< end); returns the end. After frview.patch."""
    import cobj
    import frview
    import gplay
    import nasmcave
    if os.environ.get('FVTL') == '0' or not frview.LABELS:
        return at
    fl = frview.LABELS
    go_at = gplay.LABELS['FV_GO']
    vt = [m.start() for m in re.finditer(rb'\xe8....\x75\x01\xc3\xcc\xe8....\xe8....\xcc\xeb\xfe', bytes(p.le.obj_bytes(1)), re.S)]
    assert len(vt) == 1, ('fvtl: VerifyTeamLoaded', len(vt))
    vt = vt[0]
    assert bytes(p.get(1, vt + 5, 4)) == b'\x75\x01\xc3\xcc', 'fvtl: VerifyTeamLoaded already changed'
    assert not any(f[0] == 1 and vt + 5 <= f[1] < vt + 22 for f in p.le.fixups()), 'fvtl: a fixup in VerifyTeamLoaded'
    import frnd
    obj = cobj.compile_c(SRC, ('-Oz', '-fno-zero-initialized-in-bss', f'-DFR_BUFSZ={frnd.BUFSZ}'))
    d_at = at
    a_at = d_at + 20
    sym = {'FVT_D': (3, d_at), 'fvt_up': (3, a_at), 'fvt_rec': (3, a_at)}
    code0, _, _ = nasmcave.assemble_obj(ASM, a_at, sym, 3)
    c_at = (a_at + len(code0) + 15) & ~15
    syms, c_end, bss = cobj.link(p, obj, c_at, (3, 0), externs={}, limit=end, text_obj=3)
    assert bss == 0, ('fvtl.c: no .bss', bss)
    sym.update({k: tuple(syms[k][:2]) for k in ('fvt_up', 'fvt_rec')})
    code, fix, rel = nasmcave.assemble_obj(ASM, a_at, sym, 3)
    assert len(code) == len(code0) and not rel, ('fvtl: glue', len(code), len(code0), rel)
    lab = nasmcave.labels(ASM, a_at, sym)
    assert not any(p.get(3, d_at, c_at - d_at)), 'fvtl: obj3 room not free'
    p.put(3, a_at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(3, a_at + o, t_obj, t_off)
    for i, t in enumerate((fl['FV_CTX'], fl['fv_gtp'], fl['fv_go'], (1, vt + 8))):
        p.add_ptr(3, d_at + 4 * i, t[0], t[1])
    p.put(1, vt + 6, b'\x02')                         # jnz -> vt + 9 (the int 3 stays at vt + 8)
    p.put(1, vt + 9, b'\xff\x25' + bytes(4) + bytes(4))
    p.add_ptr(1, vt + 11, 1, vt + 15)
    p.add_ptr(1, vt + 15, 3, lab['fvt_vtl'])
    p.remove(1, go_at)                                # frview's FV_GO = fv_go -> our wrapper
    p.add_ptr(1, go_at, 3, lab['fvt_go'])
    LABELS.clear()
    LABELS.update(data=(3, d_at), fvt_go=(3, lab['fvt_go']), fvt_vtl=(3, lab['fvt_vtl']), vtl=(1, vt), end=(3, c_end))
    print(f'exe: friendlies\' view, uncached clubs (fvtl) obj3+{d_at:#x}..{c_end:#x} ({c_end - d_at} B), VerifyTeamLoaded obj1+{vt:#x}')
    return c_end
