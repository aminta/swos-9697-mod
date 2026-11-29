"""KC50 §12.5 (b), the m.watch allow-list of step 1 (MC 28/11 ruling 7, with #10's RI_STATE EQUAL): kc_load runs on a
real game state - the fixture internal/hosttest/fixtures/kc50_load_juv (snapshot.py at kc50.kc_load on c/GKC6, a World
2026-27 career save W2627JUV.CAR loaded in DOSBox; RECIPE.json beside it) - in Unicorn with the build's own files
(emu.Machine.dos_files), the real LoadTeamFile and every hook on its chain (careerworld w_tcache / w_tfile / w_ns_stem,
ripool ri_load, s7swap s7_load, dbedx db_ovl under kc_probe). Every write inside obj1..obj4 is recorded; FAIL on a
write outside the allow-list:
  - LoadTeamFile's own state: teamFileBuffer (TFB_SIZE), aDataTeam_nnn and teamFilenameBuffer (its StringCopy pair),
    teamsLoaded, lastLoadedExtNumber, numberOfTeams, sizeOfTeamFile (the game's LoadTeamFile; their addresses read
    from its code, cross-checked with the build's symbols);
  - careerworld WTPHYS; ripool's ORIG / POOL buffers of each pooled file and RI_S7SRC; s7swap S7_LD (16 B);
  - kc_probe (swe DBO_KCPROBE); kc50's own band (KC50_AT..KC50_END: its .data); the engine's C stack (SWE_CSTACK) - only the
    range the load used, the lowest esp seen .. the top (MC 29/11), quoted in the result;
  - the restored kit bytes (kcg1.COLOUR) of careerTeam, the TMD block and the cache records;
and EQUAL before / after (written only to be put back): the pseudo registers D0..A6, SELPTR (LoadFile's push / pop),
ripool's RI_STATE (#10, the pooled identities: step 1 must not touch them).
Step 1 is forced on: KC_FILES all set, DATA/KCOL.DAT = internal/kitcolours50/KCOL-v2.DAT served in memory (the
release DATA has no catalogue and no code >= KC_RESTORE_MIN yet), KC_RC 0FFh (read again).
Cases: 'as saved' (the save's own files: TMW5.102 only, as the career left the cache); 'pooled' (cached club 0 moved
to TMW5.103, a pooled file: ri_load's ORIG copy and ri_apply run inside step 1; cached club 1 moved to TMW5.105, a plain
file, whose in-memory copy holds code 20 in that club's kit byte while the save holds fam[20]: step 1 must restore 20 -
the restore path's writes are on the list. The probe is never on an S7 file: an edited copy would differ from S7_FNV
and s7_load would re-read its ORIG, which no real load does). INT 21h reads (dos_files writes them without the write
hook) are checked against the list by their destination.
Each with a red twin: kc_ltf's call goes through a stub writing one byte in obj2 game data first -> that write must be
the FAIL. Ends: teamsLoaded 0, lastLoadedExtNumber 0FFh, kc_probe 0, KC_NFILE = the distinct files (§12.5 (c))."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
HOME = os.path.expanduser('~')
FIX = os.environ.get('HT_KC50_WATCH_FIX') or os.path.join(HOME, 'swos-mod', 'internal', 'hosttest', 'fixtures',
                                                          'kc50_load_juv')
KCOL = os.path.join(HOME, 'swos-mod', 'internal', 'kitcolours50', 'KCOL-v2.DAT')
POOLED = 103                        # (world 5 ESP: RS5103.DAT, a pooled file)
PLAIN = 105                         # (world 5 FRA: neither pooled nor an S7 file)
CODE = 20                           # (a KCOL-v2 code >= KC_RESTORE_MIN)
GW_N = 256                         # (cstack.h CSTACK_GUARDW)
TEAM = 684


def _machine():
    import emu
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    from le import LE
    m = emu.Machine(FIX)
    build = m.meta['build']
    if not os.path.isdir(build):                   # (taken on the server: the same tree under this home)
        build = os.path.join(HOME, build[build.find('/swos-mod/') + 1:])
    le = LE(open(os.path.join(FIX, 'run.EXE'), 'rb').read())
    soff, toff = next((so, to) for sobj, so, t, tobj, to, *_ in le.fixups() if sobj == 1 and t == 7 and tobj == 4)
    b = {1: m.base1, 2: m.base2, 3: m.base3, 4: struct.unpack('<I', m.read(m.base1 + soff, 4))[0] - toff}
    objs = [(b[i], b[i] + le.obj(i).vsize) for i in (1, 2, 3, 4)]

    def L(mod, lab):
        o, off = m.syms[mod][lab][:2]
        return off if o == 0 and lab.startswith(('RI_PSZ', 'RI_F')) else b[o or 1] + off
    return m, build, b, objs, L, Cs(CS_ARCH_X86, CS_MODE_32)


def _ltf_state(m, md, L):
    """LoadTeamFile's own globals, read from its code (the game's, careerworld's sites in place): the StringCopy pair
    (`mov [A0], aDataTeam_nnn; mov [A1], teamFilenameBuffer; call` then `mov [A0], teamFilenameBuffer; mov [A1],
    teamFileBuffer`), and every absolute write that is not a pseudo register: teamsLoaded (word imm 1),
    lastLoadedExtNumber (byte from al), numberOfTeams (word from ax), sizeOfTeamFile (dword from eax), the 3 digits
    (bytes inside aDataTeam_nnn)."""
    d0, tfb = L('kc50', 'KC_D0R'), L('kc50', 'KC_TFB')
    a0, a1 = d0 + 0x20, d0 + 0x24
    lt = L('kc50', 'KC_LOADTEAM')
    ins = []
    for i in md.disasm(m.read(lt, 0x400), lt):
        ins.append(i)
        if i.mnemonic == 'ret':
            break
    movs = [(i.op_str, i) for i in ins if i.mnemonic == 'mov' and i.op_str.startswith('dword ptr [')]

    def imm(op, at):
        return int(op.split(', ')[1], 16) if op.startswith(f'dword ptr [{at:#x}], 0x') else None
    pairs = [(imm(movs[k][0], a0), imm(movs[k + 1][0], a1)) for k in range(len(movs) - 1)]
    name = [(x, y) for x, y in pairs if x and y and (y, tfb) in pairs]
    assert len(name) == 1, ('kc50 watch: the StringCopy pair aDataTeam_nnn -> teamFilenameBuffer in LoadTeamFile', name)
    adt, tfn = name[0]
    regs = range(d0, d0 + 60)
    w = {}
    for i in ins:
        if i.mnemonic != 'mov' or '], ' not in i.op_str or '[0x' not in i.op_str.split(',')[0]:
            continue
        dst, src = i.op_str.split(', ')
        a = int(dst[dst.index('[') + 1:-1], 16)
        if a in regs:
            continue
        kind = dst.split()[0]
        w.setdefault((kind, src if src in ('al', 'ax', 'eax') else 'imm'), set()).add(a)
    digits = w.pop(('byte', 'al'), set())
    last = {a for a in digits if not adt <= a < adt + 16}
    digits -= last
    st = {'aDataTeam_nnn': (adt, 16), 'teamFilenameBuffer': (tfn, 16), 'teamFileBuffer': (tfb, None)}
    st['teamsLoaded'] = (w.pop(('word', 'imm')).pop(), 2)
    st['lastLoadedExtNumber'] = (last.pop(), 1)
    st['numberOfTeams'] = (w.pop(('word', 'ax')).pop(), 2)
    st['sizeOfTeamFile'] = (w.pop(('dword', 'eax')).pop(), 4)
    assert not last and not w and len(digits) == 3, ('kc50 watch: LoadTeamFile writes not understood', last, w, digits)
    assert st['teamsLoaded'][0] == L('kc50', 'KC_TLOADED') and st['lastLoadedExtNumber'][0] == L('kc50', 'KC_LASTEXT'), \
        'kc50 watch: teamsLoaded / lastLoadedExtNumber read from the code differ from kc50 KC_TLOADED / KC_LASTEXT'
    return st


def _run(pooled, red):
    """-> (stray writes, equal-item differences, facts dict, the red target or None)"""
    import careerworld
    import kcg1
    import kcol
    import ripool
    import swreg
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.x86_const import UC_X86_REG_ESP
    from unicorn.x86_const import UC_X86_REG_EIP
    m, build, b, objs, L, md = _machine()
    st = _ltf_state(m, md, L)
    allow = [(a, a + n) for n_, (a, n) in st.items() if n] + [(st['teamFileBuffer'][0],
                                                               st['teamFileBuffer'][0] + careerworld.TFB_SIZE)]
    allow += [(L('careerworld', 'WTPHYS'), L('careerworld', 'WTPHYS') + 1), (L('ripool', 'RI_S7SRC'), L('ripool', 'RI_S7SRC') + 4),
              (L('s7swap', 'S7_LD'), L('s7swap', 'S7_LD') + 16), (L('swe', 'DBO_KCPROBE'), L('swe', 'DBO_KCPROBE') + 1),
              (b[4] + swreg.KC50_AT, b[4] + swreg.KC50_END)]
    cs_lo = L('swe', 'SWE_CSTACK')                      # (MC 29/11 ruling 1: the C stack's entry is the range the load
    cs_hi = cs_lo + 16384                               #  actually used - the lowest esp seen .. the stack's top; a write
    cs = {'min': cs_hi, 'below': [], 'guard': 0}        #  under that esp (stale stack space) is a stray write; the
    GUARD, GW = 0x4B435453, 256                         #  block's +0..1023 guard is cstack_call's own fill of
    cs_call = L('swe', 'cstack_call') if 'cstack_call' in m.syms['swe'] else L('lrank', 'cstack_call')   # CSTACK_GUARD
    k = 0
    while f'RI_ORIG{k}' in m.syms['ripool']:
        allow.append((L('ripool', f'RI_ORIG{k}'), L('ripool', f'RI_POOL{k}') + L('ripool', f'RI_PSZ{k}')))
        k += 1
    car, sel = L('kc50', 'KC_CAREER'), m.u32(L('kc50', 'KC_SELBASE'))
    ntmd = 0 if m.u16(car + 2) == 0x3157 else 80   # (kc50.c kc_set: the TMD block unless it holds the W1 mark WMARK)
    nsel = min(m.u16(car + 0x173AF), (careerworld.SEL_CAP if sel == L('kc50', 'KC_NEWSEL') else 100))
    recs = [car + 0xDB80] + [car + 2 + i * TEAM for i in range(ntmd)] + [sel + i * TEAM for i in range(nsel)]
    for r in recs:
        allow += [(r + c, r + c + 1) for c in kcg1.COLOUR]
    regs = L('kc50', 'KC_D0R')
    equal = {'D0..A6': (regs, 60), 'SELPTR': (L('careerworld', 'tsym.SELPTR'), 4),
             'RI_STATE': (L('gplay', 'RI_STATE'), ripool.RI_SIZE)}
    before = {n: m.read(a, s) for n, (a, s) in equal.items()}
    allow += [(a, a + s) for a, s in equal.values()]

    kc = open(KCOL, 'rb').read()
    rc, fams = kcol.read_exe(kc)
    assert rc == kcol.OK, ('KCOL-v2', rc)
    fam = fams[CODE - kcol.FIRST]
    m.dos_files(build)
    m.files_written['data/kcol.dat'] = kc
    m.write(L('kc50', 'KC_FILES'), b'\xff' * 32)
    m.write(L('kc50', 'KC_RC'), b'\xff')
    probe = None
    if pooled:                                          # club 0 -> the pooled file, club 1 -> a plain file + the probe
        m.write(sel, bytes((POOLED, 0)))
        probe = sel + TEAM
        m.write(probe, bytes((PLAIN, 0)))
        dn = os.path.join(build, 'DATA')
        tname = f'data/tmw5.{PLAIN:03d}'
        tf = bytearray(open(os.path.join(dn, next(f for f in os.listdir(dn) if f.lower() == tname[5:])), 'rb').read())
        tf[2 + kcg1.COLOUR[0]] = CODE                    # (its record 0, kit byte 0: code 20 in the data)
        m.files_written[tname] = bytes(tf)
        m.write(probe + kcg1.COLOUR[0], bytes((fam,)))   # (the save's byte: neutral fam[20] -> step 1 restores 20)
    reads = []
    h21 = m.on_int[0x21]

    def r21(mm):                                        # (dos_files writes a read with mem_write: no write hook sees it)
        if (mm.reg('eax') >> 8) & 0xFF == 0x3F:
            at = mm.reg('edx')
            ok = h21(mm)
            reads.append((at, mm.reg('eax') & 0xFFFF if not mm.reg('eflags') & 1 else 0))
            return ok
        return h21(mm)
    m.on_int[0x21] = r21
    target = None
    if red:                                             # kc_ltf: pushad; call LoadTeamFile -> the stub first
        target = car + 0x100
        assert not any(lo <= target < hi for lo, hi in allow), 'kc50 watch red: the target is on the allow-list'
        ltf, lt = L('kc50', 'kc_ltf'), L('kc50', 'KC_LOADTEAM')
        assert m.read(ltf, 2) == b'\x60\xe8' and ltf + 6 + struct.unpack('<i', m.read(ltf + 2, 4))[0] == lt
        import emu
        stub = emu.EXTRA + 0x8000
        m.write(stub, b'\xc6\x05' + struct.pack('<I', target) + b'\x5a\xe9'
                + struct.pack('<i', lt - (stub + 12)))
        m.write(ltf + 2, struct.pack('<i', stub - (ltf + 6)))
        m.uc.ctl_remove_cache(ltf, ltf + 8)
    writes = []

    def hk(uc, access, addr, size, value, data):
        if cs_lo <= addr < cs_hi:                       # (the C stack: at or above esp only; push writes esp - 4)
            e = uc.reg_read(UC_X86_REG_ESP)
            if addr < cs_lo + 4 * GW and value == GUARD and cs_call <= uc.reg_read(UC_X86_REG_EIP) < cs_call + 0x80:
                cs['guard'] += 1                        # (cstack.h: the guard armed on each outer call)
                return
            if addr < min(e, cs['min']) - 4:
                cs['below'].append((uc.reg_read(UC_X86_REG_EIP), addr, size))
            return
        if any(lo <= addr < hi for lo, hi in objs) and not any(lo <= addr < hi for lo, hi in allow):
            writes.append((uc.reg_read(UC_X86_REG_EIP), addr, size))

    def ck(uc, addr, size, data):                       # (every instruction: the lowest esp inside the C stack)
        e = uc.reg_read(UC_X86_REG_ESP)
        if cs_lo <= e < cs['min']:
            cs['min'] = e
    m.uc.hook_add(UC_HOOK_MEM_WRITE, hk)
    m.uc.hook_add(UC_HOOK_CODE, ck)
    m.call(L('kc50', 'kc_load'))
    writes += [w for w in cs['below'] if w[1] < cs['min']]   # (under the final lowest esp: never used stack)
    used = (cs['min'], cs_hi) if cs['min'] < cs_hi else None
    for a, n in reads:                                  # (INT 21h reads: their destination is on the list too)
        if used and n and used[0] <= a and a + n <= used[1]:
            continue
        if n and any(lo <= a + n - 1 and a < hi for lo, hi in objs) and not any(lo <= a and a + n <= hi for lo, hi in allow):
            writes.append((0, a, n))
    diff = [n for n, (a, s) in equal.items() if m.read(a, s) != before[n]]
    files = [f for f in m.files_read if f != 'data/kcol.dat']
    facts = {'files': files, 'nfile': m.u16(L('kc50', 'KC_NFILE')), 'tloaded': m.u16(st['teamsLoaded'][0]),
             'lastext': m.u8(st['lastLoadedExtNumber'][0]), 'probe': m.u8(L('swe', 'DBO_KCPROBE')),
             'restored': probe and m.u8(probe + kcg1.COLOUR[0]), 'fam': fam, 'reads': len(reads),
             'orig': pooled and m.read(L('ripool', 'RI_ORIG1'), 2) != b'\0\0',
             'cstack': used and (used[0] - cs_lo, used[1] - cs_lo), 'guard': cs['guard'],
             'guard_ok': m.read(cs_lo, 4 * GW) == struct.pack('<I', GUARD) * GW}
    return [('INT 21h read' if not e else m.where(e) if m.base1 <= e < m.base2 else hex(e), a, s) for e, a, s in writes], diff, facts, target


def test_kc50_watch():
    if not os.path.isfile(os.path.join(FIX, '0.bin')):
        return None, f'no fixture {FIX} (tools/hosttest/snapshot.py: see its RECIPE.json)'
    bad, say = [], []
    for pooled in (False, True):
        name = 'pooled' if pooled else 'as saved'
        stray, diff, f, _ = _run(pooled, False)
        want_files = 3 if pooled else 1
        if stray:
            bad.append(f'{name}: writes outside the allow-list: ' + '; '.join(f'{a:#x} {s} B from {w}' for w, a, s in stray[:6]))
        if diff:
            bad.append(f'{name}: changed {diff} (EQUAL before / after)')
        if (f['nfile'], len(f['files']), f['tloaded'], f['lastext'], f['probe']) != (want_files, want_files, 0, 0xFF, 0):
            bad.append(f'{name}: ends {f}')
        if pooled and f['restored'] != CODE:
            bad.append(f'{name}: the probe byte is {f["restored"]}, not {CODE} restored (fam {f["fam"]})')
        if pooled and not f['orig']:
            bad.append('pooled: ri_load did not copy TMW5.103 into its ORIG buffer')
        rs, _, _, t = _run(pooled, True)                # (red twin)
        if not rs or {a for _, a, _ in rs} != {t}:          # (the stub runs at every LoadTeamFile call)
            bad.append(f'{name} red twin: want exactly the stub write at {t:#x}, got {[(w, hex(a)) for w, a, _ in rs[:4]]}')
        if not f['reads']:
            bad.append(f'{name}: no INT 21h read seen (the read check would be empty)')
        if not f['guard_ok']:
            bad.append(f'{name}: the C stack guard (SWE_CSTACK+0..1023) broken after the load')
        if not f['cstack']:
            bad.append(f'{name}: esp never inside SWE_CSTACK (the C stack entry measured nothing)')
        say.append(f'{name}: {f["files"]} read ({f["reads"]} INT 21h reads checked), 0 writes off the list, C stack used '
                   f'SWE_CSTACK+{f["cstack"][0]:#x}..+{f["cstack"][1]:#x} ({f["cstack"][1] - f["cstack"][0]} B; guard +0..0x3ff '
                   f'armed {f["guard"] // GW_N}x, intact), '
                   f'D0..A6 / SELPTR / RI_STATE equal' + (f', code {CODE} restored' if pooled else ''))
    if bad:
        return False, '; '.join(bad)
    return True, '; '.join(say) + '; red twins: the stub byte is the only FAIL (both)'
