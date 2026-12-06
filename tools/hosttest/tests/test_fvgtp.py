"""4.3 rc2 (MC 601 / 604): frview's fv_gtp - the C side's GetTeamPointer (the COMPETIZ view's friendly opponents, 4.3
VROWS' records) - writes nothing but its result. rc1's fv_gtp kept the addresses of D0R / A0R in esi / edi across
`call GTP`; GetTeamPointer does not keep them (FindTeamInCache / SearchTeamInTmdFile scan with esi = A0, LoadTeamFile
copies), so the two pops after the call wrote the saved D0 / A0 into the team record the scan stopped on - a tmd record
(the career's own team records, saved in the .CAR's W1 block) - and `mov eax, [edi]` could return another club.
Tier B (Unicorn): real snapshots (fixture internal/hosttest/fixtures-motore/fvgtp-<lang>: snapshot.py BUILD
gplay.gp_scgl OUT --team LAZIO, a World 2026-27 career), fv_gtp called for one club of each kind - in the team cache,
in the tmd only, in neither (its team file read: dos_files) - with ebx / esi / edi / ebp set to markers. Checks per
club: the record returned is that club's (its word); ebx / esi / edi / ebp / esp as before (the cdecl callee-saved ones
and the stack), es / ds as before and DF clear (C's string ops after the call); 0 bytes changed in what the save holds or the game runs on - the tmd (128 records), the team cache
(NUMSEL records at selTeamsPtr), careerFileBuffer's fixed part (the .CAR's first 95151 B; the game's D0..A6 memory
registers inside it excepted). Red twin: the same snapshot with the two
push / pop pairs around `call GTP` turned into NOPs (= rc1's fv_gtp) must fail."""
import glob
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(TOOLS, 'hosttest'))
FIXDIR = os.path.expanduser('~/swos-mod/internal/hosttest/fixtures-motore')
TEAM, CAR_FIXED, NTMD = 684, 95151, 128
MARK = dict(ebx=0x11111111, esi=0x22222222, edi=0x33333333, ebp=0x44444444)
FIX = bytes.fromhex('5657') + b'\xe8'                 # push esi; push edi; call GTP
FIX2 = bytes.fromhex('5f5e')                          # pop edi; pop esi


def _gtp(m):
    """fv_gtp's linear address and its fix's offsets (push pair, pop pair) - None when the build has rc1's code"""
    a = m.lin('frview.fv_gtp')
    code = bytes(m.uc.mem_read(a, 0x40))
    i = code.find(FIX)
    if i < 0:
        return a, None
    j = i + 2 + 5
    assert code[j:j + 2] == FIX2, ('fv_gtp: pop edi; pop esi after the call', code.hex())
    return a, (a + i, a + j)


def _clubs(m):
    """(cache word, tmd-only word, file-only word) of the snapshot + the protected ranges"""
    rd = lambda a, n=4: bytes(m.uc.mem_read(a, n))
    u32 = lambda a: struct.unpack('<I', rd(a))[0]
    u16 = lambda a: struct.unpack('<H', rd(a, 2))[0]
    ctx = m.lin('frview.FV_CTX')
    cx = [u32(ctx + 4 * i) for i in range(16)]
    sel, nsel = u32(cx[2]), u16(cx[3])
    cache = [u16(sel + TEAM * i) for i in range(nsel)]
    o1 = rd(m.base1, m.base2 - m.base1)
    w = re.findall(rb'\x69\xf6\xac\x02\x00\x00\x81\xc6(....)', o1, re.S)   # (careerworld w_save_tail: add esi, WTMD)
    assert len(w) == 1, ('WTMD', len(w))
    wt = struct.unpack('<I', w[0])[0]
    tmd = [u16(wt + TEAM * i) for i in range(NTMD)]
    fr = m.lin('frnd.FR_ST')
    opp = [u16(fr + 4 + 2 * i) for i in range(4)]       # (the season's 4 friendly opponents: clubs of other leagues)
    c = next((x for x in cache if x not in tmd), None)
    t = next((x for x in tmd if x and x not in cache), None)
    f = next((x for x in opp if x not in cache and x not in tmd), None)
    cfb = m.lin('gplay.CFB')
    a0r = cx[11]                                        # (the game's D0..D7 / A0..A6 memory registers, D0 = A0 - 32:
    regs = (a0r - 32, a0r + 28)                         #  inside careerFileBuffer's range, written by every call)
    prot = [('tmd', wt, wt + NTMD * TEAM), ('cache', sel, sel + nsel * TEAM),
            ('careerFileBuffer', cfb, regs[0]), ('careerFileBuffer', regs[1], cfb + CAR_FIXED)]
    return (('cache', c), ('tmd', t), ('file', f)), prot


def run(d, k, twin=False):
    """-> (errors, info) for snapshot k of fixture dir d"""
    import emu
    from unicorn import UC_HOOK_MEM_WRITE
    from unicorn.x86_const import UC_X86_REG_EIP
    m0 = emu.Machine(d, k)
    clubs, prot = _clubs(m0)
    errs, info = [], []
    for kind, word in clubs:
        if word is None:
            errs.append(f'snap {k}: no {kind} club in this snapshot')
            continue
        m = emu.Machine(d, k)
        m.dos_files(m.meta['build'])
        a, fix = _gtp(m)
        if twin:
            if fix is None:
                return ['twin: the build has no fix to undo'], info
            for at in fix:
                m.uc.mem_write(at, b'\x90\x90')
        wr = []
        m.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, acc, addr, size, v, dd: wr.append((uc.reg_read(UC_X86_REG_EIP), addr, size)))
        before = [bytes(m.uc.mem_read(lo, hi - lo)) for _, lo, hi in prot]
        from unicorn.x86_const import UC_X86_REG_ES, UC_X86_REG_DS
        seg0 = (m.uc.reg_read(UC_X86_REG_ES), m.uc.reg_read(UC_X86_REG_DS))
        r = m.call(a, word, regs=MARK)
        seg1 = (m.uc.reg_read(UC_X86_REG_ES), m.uc.reg_read(UC_X86_REG_DS))
        if seg1 != seg0 or m.reg('eflags') & 0x400:      # (C after the call: es = ds for string ops, DF clear)
            errs.append(f'{kind} {word:#06x}: es / ds {seg0} -> {seg1}, DF {m.reg("eflags") >> 10 & 1}')
        got = struct.unpack('<H', bytes(m.uc.mem_read(r, 2)))[0] if r else None
        if got != word:
            errs.append(f'{kind} {word:#06x}: record returned {r:#x} holds {got if got is None else hex(got)}')
        regs = {x: m.reg(x) for x in MARK}
        if regs != MARK:
            errs.append(f'{kind} {word:#06x}: registers changed {dict((x, hex(v)) for x, v in regs.items() if v != MARK[x])}')
        if m.reg('esp') != emu.STACK_TOP - 4:           # (the one argument left, the return address popped)
            errs.append(f'{kind} {word:#06x}: esp {m.reg("esp"):#x} after the return (want {emu.STACK_TOP - 4:#x})')
        bad, same = {}, 0
        for (name, lo, hi), b0 in zip(prot, before):    # (bytes CHANGED: the game's file routine pops a variable it
            b1 = bytes(m.uc.mem_read(lo, hi - lo))       #  saved back over itself - a write, not a change)
            if b1 != b0:
                ch = [i for i in range(len(b0)) if b0[i] != b1[i]]
                who = sorted({m.where(e) for e, at, n in wr if any(at <= lo + i < at + n for i in ch[:8])})
                bad.setdefault(name, []).append(f'{len(ch)} B changed at +{ch[0]:#x} by {who[:2]}')
            same += sum(1 for e, at, n in wr if at < hi and at + n > lo)
        for name, hits in bad.items():
            errs.append(f'{kind} {word:#06x}: {name}: {"; ".join(hits)}')
        ok = not bad and got == word and regs == MARK
        info.append(f'{kind} {word:#06x} ' + ('ok' if ok else 'BAD') + (f' ({same} writes of unchanged bytes)' if same and ok else ''))
    return errs, info


def test_fvgtp():
    dirs = [x for x in sorted(glob.glob(os.path.join(FIXDIR, 'fvgtp-*'))) if os.path.exists(os.path.join(x, '0.json'))]
    if not dirs:
        return True, f'SKIP: no fixture {FIXDIR}/fvgtp-<lang> (snapshot.py BUILD gplay.gp_scgl OUT --team LAZIO --max 4)'
    out = []
    for d in dirs:
        ks = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(os.path.join(d, '[0-9]*.json')))
        for k in ks:
            errs, info = run(d, k)
            if errs:
                return False, f'{os.path.basename(d)} snap {k}: ' + '; '.join(errs)
        terrs, tinfo = run(d, ks[0], twin=True)
        if not terrs:
            return False, f'{os.path.basename(d)}: red twin (rc1 fv_gtp) not flagged: {tinfo}'
        out.append(f'{os.path.basename(d)}: {len(ks)} snapshots x {"/".join(i.split()[0] for i in info)} clean; red twin '
                   f'(rc1 fv_gtp): {"; ".join(terrs)[:160]}')
    return True, ' | '.join(out)
