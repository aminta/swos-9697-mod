"""4.3 MODOPT.DAT: the custom options remembered across launches (backlog-43 row 115; Alessio 24/11, Davide YES 4.3; MC
ruling 24/11, design internal/handoff/modopt-43-design.md, Q1-Q3: records per option ITEM, DP_K in MODOPT
only - not in the .CAR). The exe side is ASM below (nasm, 493 B; C was ~850 B); pack / check / parse are its
Python twin (asm == Py in tools/hosttest/tests/test_modopt.py, the asm run in Unicorn) and patch() the linker:
- ASM in obj4's SETPIECE band, right after the set pieces' code (setpieces.LABELS['SP_USED']; MC 29/11 ruling A: GPX's
  floor did not hold in the release shape); its own unit (mo_ labels), SETPIECE keeps >= 256 B free;
- mo_boot on joyfix's boot `call ReadSetupDat` (controls' ct_boot chain, Initialization: once): mo_read, then the
  previous target;
- mo_draw = the OPTIONS menu's onDraw (its packed header +8, 0 in the original exe): every frame of OPTIONS
  (the GAMEPLAY pages and the DRIBBLING PERSONALIZZATO page return to it);
- mo_gml = gm_load's after-load slot, chained (gameplay sets CALL_AT['gm_load'] after trailer.patch, trailer.late binds
  it; modopt replaces it with mo_gml, which calls gameplay's gm_load: 0 B in obj1's world cave): gm_load, then mo_sync - a career load is not a change.
A runtime user file: no patcher DATA entry (mkpatcher never ships it). MODOPT=0: not linked (the exe as without it)."""
import os
import struct

NAME = b'MODOPT.DAT'
MAGIC = b'MOPT'
VER = 1
MAX = 111                               # (the largest body read: BUF = 12 + MAX + 1 < 128, imm8)
FLOOR = 256                             # SETPIECE bytes left at link (MC 29/11; = swreg.SETPIECE_MIN)
# File (the game folder, a user file: no patcher entry): 'MOPT', u16 version VER, u16 len = the body's bytes, the body,
# u32 FNV-1a of everything before it. Body = records {u8 id, u8 n, n bytes}; ids stable, never reused:
#   1 DF  1 B  DF_SH (DIFFICULTY bits 0-3, DRIBBLING 4-5, CALCI PIAZZATI 6-7)
#   2 CC  4 B  CC_SH (CPU red cards, CPU injuries: u16 each, 0 = ON)
#   3 GI  2 B  GI_SH (keeper injuries: u16, 0 = ON)
#   4 GM  5 B  GM_SH (u16 0 PERSONALIZZATO / 1 ORIGINALE, then GM_U: RUOLI / STILE / HEADERS / KEEPERS bits and the CPU
#              rows parked while ORIGINALE)
#   5 DP  dpn() B  DP_K (the DRIBBLING PERSONALIZZATO page's steps, one byte per row; NOT in the career save)
# The records are the session copies a new career starts from (Q1: one record per option ITEM, the career's own bytes),
# so the read sets them and runs the chain a new career runs (cc_new, gk_new, df_new, gm_new): live values in step.
# Refusals (MO_RC, nothing applied = the program's defaults): 1 no file, 2 a length that is not 12 + len (or len > MAX),
# 3 another magic, 4 version 0 or newer than VER, 5 a bad FNV, 6 a record past the body. A known id with another n, or
# a value out of range (CC's words / GI's / GM's first > 1), skips that record only; a DP step >= its row's count = the
# row's default. Unknown ids are skipped by their n.
# Write: mo_draw (OPTIONS' onDraw, every frame of OPTIONS): the file the session copies make; when its FNV differs from MO_LH
# (the last file read / written / synced), MO_LH = it and swe_save_atomic (a write error is not retried every frame).
# mo_sync (chained after gm_load by mo_gml): MO_LH = the loaded career's file - a load alone writes nothing (the career wins for the
# session; the file keeps the user's choice until an option is changed).
IDS = {1: 'DF', 2: 'CC', 3: 'GI', 4: 'GM', 5: 'DP'}
LABELS = {}
RC = {0: 'ok', 1: 'no file', 2: 'length', 3: 'magic', 4: 'version', 5: 'fnv', 6: 'record'}


def on():
    import gameplay
    return os.environ.get('MODOPT', '1') != '0' and gameplay.on() and gameplay.roles()


def dpn():
    import difficulty
    return len(difficulty.DP_ROWS)


def lens(n_dp=None):
    return {1: 1, 2: 4, 3: 2, 4: 5, 5: dpn() if n_dp is None else n_dp}


def fnv(b):
    h = 2166136261
    for x in b:
        h = ((h ^ x) * 16777619) & 0xFFFFFFFF
    return h


def body(v, n_dp=None):
    """v = {'DF': bytes(1), 'CC': bytes(4), 'GI': bytes(2), 'GM': bytes(5), 'DP': bytes(n_dp)} -> the records, id order"""
    ln = lens(n_dp)
    out = b''
    for i in sorted(IDS):
        x = bytes(v[IDS[i]])
        assert len(x) == ln[i], (IDS[i], len(x))
        out += bytes((i, len(x))) + x
    return out


def pack(v, n_dp=None, ver=VER, raw_body=None):
    """the file's bytes (raw_body: a crafted body as it is)"""
    b = body(v, n_dp) if raw_body is None else raw_body
    h = MAGIC + struct.pack('<HH', ver, len(b)) + b
    return h + struct.pack('<I', fnv(h))


def check(f, nofnv=False):
    """0 = a good file, else modopt.c's MO_RC code"""
    if f is None:
        return 1
    n = len(f)
    if n < 12:
        return 2
    ln = struct.unpack_from('<H', f, 6)[0]
    if ln > MAX or n != 12 + ln:
        return 2
    if f[:4] != MAGIC:
        return 3
    ver = struct.unpack_from('<H', f, 4)[0]
    if ver == 0 or ver > VER:
        return 4
    if not nofnv and fnv(f[:8 + ln]) != struct.unpack_from('<I', f, 8 + ln)[0]:
        return 5
    at = 0
    while at < ln:
        if at + 2 > ln or at + 2 + f[9 + at] > ln:
            return 6
        at += 2 + f[9 + at]
    return 0


def _rec_ok(i, x):
    if i == 2:
        a, b = struct.unpack('<HH', x)
        return a <= 1 and b <= 1
    if i in (3, 4):
        return struct.unpack_from('<H', x)[0] <= 1
    return True


def parse(f, start, dp_n, dp_def, nofnv=False):
    """modopt.c mo_read on file bytes f (None = no file) from the session state `start` (body() keys): (rc, applied
    id mask, the state after it)"""
    st = {k: bytearray(v) for k, v in start.items()}
    rc = check(f, nofnv)
    applied = 0
    if f is not None and len(f) > 12 + MAX:
        rc = 2
    if rc == 0:
        ln = struct.unpack_from('<H', f, 6)[0]
        ls = lens(len(dp_n))
        at = 8
        while at < 8 + ln:
            i, n = f[at], f[at + 1]
            x = f[at + 2:at + 2 + n]
            at += 2 + n
            if i not in IDS or n != ls[i] or not _rec_ok(i, x):
                continue
            if i == 5:
                st['DP'] = bytearray(v if v < dp_n[k] else dp_def[k] for k, v in enumerate(x))
            else:
                st[IDS[i]] = bytearray(x)
            applied |= 1 << i
    return rc, applied, {k: bytes(v) for k, v in st.items()}


ASM = r"""
mo_boot:                                ; joyfix's boot `call ReadSetupDat` (Initialization, once): MODOPT.DAT, then on
    pushad
    call mo_read
    popad
    jmp BOOTPREV
mo_draw:                                ; the OPTIONS menu's onDraw (every frame): a changed option -> MODOPT.DAT
    pushad
    mov dl, 1
    call mo_p2
    popad
    ret
mo_gml:                                 ; gm_load's after-load slot (engine: pushad around): gm_load first, then mo_sync
    call GMLOAD
    jmp short mo_sync
mo_sync:                                ; after gm_load: the loaded career's options are no change
    xor edx, edx
mo_p2:                                  ; MO_LH = the FNV of the file the session copies make; dl = 1: written when changed
    sub esp, FILE + 1
    mov edi, esp
    call mo_mk
    cmp eax, [MO_LH]
    je .x
    mov [MO_LH], eax
    test dl, dl
    jz .x
    mov eax, esp
    push FILE
    push eax
    push MO_NAME
    call SWE_SAVE
    add esp, 12
.x: add esp, FILE + 1
    ret

mo_mk:                                  ; edi = the file from the session copies (DP_K: its low bytes); eax = its FNV
    cld
    push edi
    mov eax, 'MOPT'
    stosd
    mov eax, VER | BODY << 16
    stosd
    xor ebx, ebx
.r: lea eax, [ebx + 1]
    stosb
    movzx ecx, byte [MO_LEN + ebx]
    mov al, cl
    stosb
    mov esi, [MO_SRC + ebx * 4]
.c: movsb
    cmp bl, 4
    jne .s
    inc esi
.s: loop .c
    inc ebx
    cmp bl, 5
    jb .r
    pop esi
    push 8 + BODY
    pop ecx
    call mo_fnv
    stosd
    ret

mo_fnv:                                 ; eax = FNV-1a 32 of esi[0 .. ecx) (ecx > 0); esi past them
    mov eax, 2166136261
.l: xor al, [esi]
    inc esi
    imul eax, eax, 16777619
    loop .l
    ret

mo_read:                                ; MODOPT.DAT -> the session copies -> the live values (a new career's chain)
    sub esp, BUF
    mov esi, MO_NAME
    push esi
    call SWE_RECOVER
    push esi
    call SWE_FOPEN_R
    pop ecx
    pop ecx
    push 1                              ; (edi = MO_RC's code)
    pop edi
    test eax, eax
    js .x
    xchg ebx, eax
    mov eax, esp
    push BUF
    push eax
    push ebx
    call SWE_FREAD
    add esp, 8                          ; (the handle stays: swe_fclose's argument)
    xchg esi, eax                       ; esi = the bytes read (< 0: an error)
    call SWE_FCLOSE
    pop ecx
    inc edi                             ; 2
    movzx edx, word [esp + 6]           ; the body's length
    cmp edx, MAX
    ja .x
    lea eax, [edx + 12]
    cmp esi, eax
    jne .x
    inc edi                             ; 3
    cmp dword [esp], 'MOPT'
    jne .x
    inc edi                             ; 4
    cmp word [esp + 4], VER             ; (VER 1: version 0 or newer refused)
    jne .x
    inc edi                             ; 5
    mov esi, esp
    lea ecx, [edx + 8]
    call mo_fnv
FNVCHK
    lea esi, [esp + 8]
    add edx, esi                        ; edx = the body's end
    xor ebp, ebp
    push esi
    call mo_walk
    pop esi
    jc .x6
    inc ebp
    call mo_walk
    test edi, edi
    jz .x0
    call CCNEW                          ; (the order engine.after_new calls them: the live values from the copies)
    call GKNEW
    call DFNEW
    call GMNEW
.x0:xor edi, edi
    jmp .x
.x6:push 6
    pop edi
.x: mov eax, edi
    mov [MO_RC], al
    add esp, BUF
    xor edx, edx
    jmp mo_p2

mo_walk:                                ; esi = the body, edx = its end, ebp = apply: CF = 1 a record past the end, else
    xor edi, edi                        ;  edi = the applied ids' mask (bit id)
.r: cmp esi, edx
    jae .ok
    movzx ecx, byte [esi + 1]           ; (at + 2 + n > the end covers at + 2 > the end: n is a byte read
    lea eax, [esi + ecx + 2]            ;  inside the buffer either way)
    cmp eax, edx
    ja .bad
    test ebp, ebp
    jz .nx
    pushad
    movzx ebx, byte [esi]
    dec ebx
    cmp ebx, 4
    ja .sk
    cmp cl, [MO_LEN + ebx]
    jne .sk
    lodsw
    movzx edx, byte [MO_W + ebx]
    mov eax, esi
.w: dec edx                             ; (CC's words, GI's, GM's first: 0 / 1)
    js .cp
    cmp word [eax], 1
    ja .sk
    inc eax
    inc eax
    jmp .w
.cp:mov edi, [MO_SRC + ebx * 4]
    xor edx, edx
.c: lodsb
    cmp bl, 4
    jne .b
    cmp al, [DP_N + edx]                ; (a DP step past its row = the row's default)
    jb .d
    mov al, [DP_DEF + edx * 2]
.d: stosb
    inc edi
    jmp .k
.b: stosb
.k: inc edx
    loop .c
    inc ebx
    bts [esp], ebx                      ; (pushad's edi = the mask)
.sk:popad
.nx:lea esi, [esi + ecx + 2]
    jmp .r
.bad:stc
.ok:ret

MO_SRC: dd DF_SH, CC_SH, GI_SH, GM_SH, DP_K
MO_LEN: db 1, 4, 2, 5, DPN
MO_W:   db 0, 2, 1, 1, 0
MO_NAME:db 'MODOPT.DAT', 0
MO_RC:  db 0FFh                         ; (the harness reads it: 0FFh = mo_read not run, else modopt.RC)
MO_LH:  dd 0                            ; (the FNV of the last file read / written / synced)
"""
FNVCHK = """    cmp eax, [esi]
    jne .x
"""


def asm(nofnv=False):
    """ASM with its constants (nofnv: the red twin - the FNV compare taken out)"""
    n = dpn()
    body_ = 5 * 2 + 1 + 4 + 2 + 5 + n
    src = ASM.replace('FNVCHK\n', '' if nofnv else FNVCHK)
    consts = dict(DPN=n, BODY=body_, FILE=12 + body_, BUF=12 + MAX + 1, MAX=MAX, VER=VER)
    return src, consts


def patch(p, lang):
    """ASM in SETPIECE after the set pieces' code (MC 29/11) + the boot / OPTIONS onDraw hooks; returns the end (None: off)."""
    if not on():
        return None
    import controls
    import cpucards
    import difficulty
    import engine
    import gameplay
    import gkinj
    import nasmcave
    import swefile
    import swreg
    assert swefile.LABELS, 'modopt: MODOPT.DAT needs the file layer (swe.SWEFILE)'
    import setpieces
    at = (setpieces.LABELS['SP_USED'] + 3) & ~3        # (MC 29/11 ruling A: SETPIECE, after the set pieces' code)
    lim = swreg.SETPIECE_END
    assert not any(p.get(4, at, lim - at)), 'modopt: SETPIECE band not free after the set pieces code'
    vj = controls.LAST['sym_vj']                       # (joyfix's boot `call ReadSetupDat` -> ct_boot today)
    prev = p.call_target(1, vj)
    assert prev == (1, controls.LAST['lab']['ct_boot']), ('modopt: the boot call is not ct_boot (SLOW?)', prev)
    hdr = controls.menu_header(p, controls.locate(p)['OMBD'][1])
    assert struct.unpack_from('<I', bytes(p.get(2, hdr + 8, 4)))[0] == 0, 'modopt: the OPTIONS menu onDraw is not free'
    import trailer
    assert engine.CALL_AT.get('gm_load') == (4, gameplay.LABELS['gm_load']), 'modopt: gm_load is not gameplay\'s'
    assert ('call', 'gm_load') in [(k, n) for k, n, _ in trailer.INFO.get('late', [])], \
        'modopt: gm_load is not a late after-load slot (mo_gml would not be bound)'
    df = difficulty.LABELS
    src, consts = asm()
    sym = {k: (0, v) for k, v in consts.items()}
    sym.update(DF_SH=(4, df['DF_SH']), DP_K=(4, df['DP_K']), DP_N=(4, df['DP_N']), DP_DEF=(4, df['DP_DEF']),
               CC_SH=(3, cpucards.LABELS['CC_SH']), GI_SH=(3, gkinj.LABELS['GI_SH']), GM_SH=(4, gameplay.LABELS['GM_SH']),
               CCNEW=engine.CALL_AT['cc_new'], GKNEW=engine.CALL_AT['gk_new'], DFNEW=engine.CALL_AT['df_new'],
               GMNEW=engine.CALL_AT['gm_new'], BOOTPREV=prev, GMLOAD=engine.CALL_AT['gm_load'],
               SWE_RECOVER=swefile.LABELS['swe_recover'][:2], SWE_FOPEN_R=swefile.LABELS['swe_fopen_r'][:2],
               SWE_FREAD=swefile.LABELS['swe_fread'][:2], SWE_FCLOSE=swefile.LABELS['swe_fclose'][:2],
               SWE_SAVE=swefile.LABELS['swe_save_atomic'][:2])
    code, fix, rel = nasmcave.assemble_obj(src, at, sym, 4)
    lab = nasmcave.labels(src, at, {k: v for k, v in sym.items()})
    end = at + len(code)
    left = lim - end
    assert left >= max(FLOOR, swreg.SETPIECE_MIN), ('modopt: SETPIECE band floor (256 B free, MC 29/11)', left)
    p.put(4, at, code)
    for o, t_obj, t_off in fix:
        p.add_ptr(4, at + o, t_obj, t_off)
    for o, t_obj, t_off in rel:
        p.add_rel(4, at + o, t_obj, t_off)
    p.branch(1, vj, 0xE8, 4, lab['mo_boot'], n=5)
    p.put(2, hdr + 8, struct.pack('<I', lab['mo_draw']))
    p.add_ptr(2, hdr + 8, 4, lab['mo_draw'])
    engine.CALL_AT['gm_load'] = (4, lab['mo_gml'])     # (gameplay's late slot, bound by trailer.late: mo_gml calls its gm_load)
    LABELS.clear()
    LABELS.update(lab)
    LABELS.update(AT=at, END=end, LEFT=left)
    print(f'exe: MODOPT.DAT (4.3): obj4+{at:#x}..{end:#x} in SETPIECE ({end - at} B, {left} B left of SETPIECE, floor {FLOOR}); boot '
          f'obj1+{vj:#x} -> mo_boot (then {prev}), OPTIONS onDraw obj2+{hdr + 8:#x} -> mo_draw')
    return end
