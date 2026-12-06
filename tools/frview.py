"""4.3 (Convergence; Enzo 25/11, MC design A 26/11 + FRVIEW GO): VISUAL. COMPETIZ.'s friendlies entry shows the four
preseason friendlies of the season (tools/frview.c), linked into obj1's OBJ1FREE sub-band FRVIEW (swreg.OBJ1FREE_USE).
gplay's vc5_go jumps through FV_GO (0 = the game's view, as 4.2) to fv_go here. The C has no externs: every address is
in the glue's FV_CTX table (one fixup each - the LE header padding rule). FRVIEW_COPYONLY=1 (a test build): fv_prep
hands the view slot 4's copy as it is (frview_byte: fv_done's slot 4 / work area vs a native view's, byte for byte)."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'frview.c')
SLOT = 0x443
LABELS = {}

ASM = r"""
fv_go:                                  ; vc5_go (A0 = SLOT4): fv_prep -> 0 = the game's view, else A0 = the copy,
    pushad                              ; the view, fv_done
    push es
    push ds
    pop es
    cld
    mov ebx, FV_CTX
    push ebx
    call fv_prep
    add esp, 4
    pop es
    test eax, eax
    jz .nat
    mov ebx, FV_CTX
    mov ebx, [ebx + 44]                 ; (A0R's address)
    mov [ebx], eax
    popad
    call VC_VIEW
    pushad
    push es
    push ds
    pop es
    cld
    mov ebx, FV_CTX
    push ebx
    call fv_done
    add esp, 4
    pop es
    popad
    ret
.nat:
    popad
    jmp VC_VIEW

fv_gtp:                                 ; cdecl u32 (u32 team word): GetTeamPointer's record (A0), the game's D0 / A0 kept
    pushad
    mov ebx, FV_CTX
    mov esi, [ebx + 48]                 ; (D0R)
    mov edi, [ebx + 44]                 ; (A0R)
    push dword [esi]
    push dword [edi]
    mov dword [edi], 0
    mov eax, [esp + 44]
    mov [esi], eax
    push esi                            ; 4.3 rc2 (MC 601 / 604, COMPETIZ view save corruption): GetTeamPointer does
    push edi                            ; not keep esi / edi (FindTeamInCache / SearchTeamInTmdFile scan with esi = A0,
    call GTP                            ; LoadTeamFile copies): the two pops below wrote the saved D0 / A0 into the
    pop edi                             ; team record the scan stopped on (a tmd record = the career save). pushad /
    pop esi                             ; popad keep the caller's registers; these two keep OUR pointers
    mov eax, [edi]
    mov [esp + 36], eax                 ; (popad's eax)
    pop dword [edi]
    pop dword [esi]
    popad
    ret
align 4
FV_CTX: dd SLOT4, WORK, SELPTR, NUMSEL, FR_ST, FR_FG, FR_BUF, GP_ST, GP_MGR, GP_SEAS, SEASONPLAYING, A0R, D0R, TLOADED, LASTEXT, FV_PL
"""

# FV_PL (16 bytes of data, appended by patch(): the plural title, inline, gplay.LABELS['FR_PLB'])



def ltf_vars(p):
    """LoadTeamFile's teamsLoaded (word) and lastLoadedExtNumber (byte): its `mov ax, teamsLoaded; or ax, ax; jz;
    mov al, lastLoadedExtNumber` (one site)."""
    import re
    d1 = bytes(p.le.obj_bytes(1))
    m = [x.start() for x in re.finditer(rb'\x66\xa1....\x66\x0b\xc0\x74.\xa0....\x38\x05', d1, re.S)]
    assert len(m) == 1, ('frview: LoadTeamFile\'s teamsLoaded test', len(m))
    fx = {(so, s_): (t, o) for so, s_, _, t, o, *_ in p.le.fixups()}   # (the original exe's: the mod rewrites the site)
    tl, le = fx[(1, m[0] + 2)], fx[(1, m[0] + 12)]
    assert tl[0] == 2 and le[0] == 2, (tl, le)
    return {'TLOADED': tl, 'LASTEXT': le}


def linkable():
    """MC 26/11: False (frview skipped, logged) only in a TEST build whose gplay has no vc5 FV_GO / VC_VIEW (GPLAY_FORCE
    and other test switches: tempmark.is_release() False); a release / RC recipe goes on to patch(), whose assert
    refuses a missing FV_GO."""
    import gplay
    import tempmark
    gl = gplay.LABELS
    if 'FV_GO' in gl and 'VC_VIEW' in gl:
        return True
    if tempmark.is_release():
        return True                                     # (patch() asserts: never silently in a release)
    print('exe: frview skipped: a test build whose gplay has no vc5 FV_GO (the friendlies view as 4.2)')
    return False


def patch(p, at, end):
    """frview at obj1 + at (< end); returns the end of its bytes. After frnd.patch (FR_ST / FR_FG / FR_BUF) and
    gplay (vc5's FV_GO)."""
    import cobj
    import frchoose
    import frnd
    import gplay
    import lib97
    import nasmcave
    import sacups
    import trailer
    import winners
    from fpad import gp_offsets
    assert frnd.LABELS.get('FR_FG') and frnd.LABELS.get('FR_BUF'), 'frview: frnd (FR_FG, FR_BUF) first'
    assert frnd.BUFSZ >= 0x450 + 3 * 684, ('frview: FR_BUF smaller than a slot + 3 records', frnd.BUFSZ)   # (MC 26/11)
    gl = gplay.LABELS
    assert 'FV_GO' in gl and 'VC_VIEW' in gl, 'frview: gplay without vc5 FV_GO'
    assert not any(p.get(1, at, end - at)), 'frview: room not free'
    off = gp_offsets(gl['GP_CFLAGS'])
    flags = ['-Oz', '-fno-zero-initialized-in-bss'] + [f'-D{k}={off[k]}' for k in ('O_KO', 'O_SEASON', 'O_KIND', 'C_MAGIC', 'C_KFR')]
    if os.environ.get('FRND_TEST') == '1':
        flags.append('-DFV_TRACE')
    if os.environ.get('FRVIEW_NOWORK') == '1':
        flags.append('-DFV_NOWORK')
    if os.environ.get('FRVIEW_GTP0') == '1':
        flags.append('-DFV_GTP0')
    if os.environ.get('FRVIEW_COPYONLY') == '1':
        flags.append('-DFV_COPYONLY')
    obj = cobj.compile_c(SRC, tuple(flags))
    sym = {'SLOT4': gl['SLOT4'], 'WORK': (2, lib97._sites(p)[3] + 0x41F), 'SELPTR': (2, winners.sel_ptr(p)),
           'NUMSEL': trailer.INFO['NUMSEL'], 'FR_ST': frnd.LABELS['FR_ST'], 'FR_FG': tuple(frnd.LABELS['FR_FG'][:2]),
           'FR_BUF': tuple(frnd.LABELS['FR_BUF'][:2]), 'GP_ST': gl['GP_ST'], 'GP_MGR': gl['GP_MGR'],
           'GP_SEAS': gl['GP_SEAS'], 'SEASONPLAYING': gl['SEASONPLAYING'],
           'A0R': (2, sacups.regs(p.le.obj_bytes(1))['A0']), 'D0R': (2, sacups.regs(p.le.obj_bytes(1))['A0'] - 32),
           'VC_VIEW': gl['VC_VIEW'], 'GTP': (1, frchoose.sites(p)['gtp']), **ltf_vars(p)}
    plb = bytes(16) if os.environ.get('FRVIEW_NOPL') == '1' else bytes(gl.get('FR_PLB') or bytes(16))   # (FRVIEW_NOPL: the red twin, the singular title)
    asm = ASM
    if os.environ.get('FVGTP_OLD'):                 # (red twin, MC 604: rc1's fv_gtp - our pointers through GTP)
        import re
        asm, n = re.subn(r'    push esi[^\n]*\n    push edi[^\n]*\n(    call GTP[^\n]*\n)    pop edi[^\n]*\n    pop esi[^\n]*\n',
                         r'\1', asm)
        assert n == 1, 'FVGTP_OLD: fv_gtp pattern'
    asm = asm + 'align 4\nFV_PL: db ' + ', '.join(str(b) for b in plb) + '\n'
    dry = dict(sym, fv_prep=(1, at), fv_done=(1, at))
    code0, _, _ = nasmcave.assemble_obj(asm, at, dry, 1)
    c_at = (at + len(code0) + 15) & ~15
    gtp = nasmcave.labels(asm, at, dry)['fv_gtp']       # (its place does not depend on the C's)
    syms, c_end, bss = cobj.link(p, obj, c_at, (1, 0), externs={'fv_gtp': (1, gtp)}, limit=end, text_obj=1)
    assert bss == 0, ('frview.c: no .bss', bss)
    sym.update(fv_prep=tuple(syms['fv_prep'][:2]), fv_done=tuple(syms['fv_done'][:2]))
    code, fix, rel = nasmcave.assemble_obj(asm, at, sym, 1)
    assert len(code) == len(code0) and not rel, ('frview: glue', len(code), len(code0), rel)
    lab = nasmcave.labels(asm, at, sym)
    p.put(1, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(1, at + o, t_obj, t_off)
    assert len(fix) == 20, ('frview: absolute references (FV_CTX 16 + its 4 loads)', len(fix))
    p.add_ptr(1, gl['FV_GO'], 1, lab['fv_go'])   # (gplay glue labels: obj1 offsets)
    ctx = ASM[ASM.index('FV_CTX: dd') + 10:].split('\n')[0].replace(' ', '').split(',')
    assert [ctx.index(k) for k in ('SELPTR', 'NUMSEL', 'TLOADED', 'LASTEXT')] == [2, 3, 13, 14], 'FV_CTX order: gplay.c VR_CX_*'
    if 'GP_VRX' in gl:                  # (4.3 VROWS V1b, MC 581/582: gplay's uncached-club records take fv_gtp and the
        x = gl['GP_VRX']                #  cache / LoadTeamFile variables from here - 5 dwords in gplay's obj3 data)
        for i, t in enumerate(((1, gtp), (1, lab['FV_CTX']))):   # (MC 585: two fixups - gplay reads FV_CTX's SELPTR,
            cobj.add_ptr(p, x[1] + 4 * i, t[0], t[1], x[0])        #  NUMSEL, TLOADED, LASTEXT at FV_CTX_VR below)
    LABELS.clear()
    LABELS.update(fv_go=(1, lab['fv_go']), fv_gtp=(1, lab['fv_gtp']), FV_CTX=(1, lab['FV_CTX']), fv_prep=sym['fv_prep'], fv_done=sym['fv_done'],
                  end=(1, c_end), fixups=len(fix), SLOT4=tuple(sym['SLOT4']), WORK=sym['WORK'], FR_FG=sym['FR_FG'],
                  GP_ST=tuple(sym['GP_ST']), TLOADED=sym['TLOADED'], LASTEXT=sym['LASTEXT'], SELPTR=sym['SELPTR'],
                  NUMSEL=tuple(sym['NUMSEL']), FR_BUF=sym['FR_BUF'])      # (the harness: frview_* scenarios, ITALIAN.syms.json 'frview')
    return c_end
