"""4.3 REGISTRO (Enzo; MC 28/11 F2): the season record's slot-3 line keeps the result of its OWN contest. The game
re-reads that line from whatever is in slot 3 at every refresh (cseg_39392 block 3: REGISTRO GESTIONE, the season end),
so after gplay reloads slot 3 with a ko of its own (NZ's title after the OFC CL's final) the OCL line showed the NZ
result. gplay: site A (gp_install's KO_SLOT 3 .free path) runs block 3 once more on the contest leaving slot 3, the
game's emulated registers D0..A6 and LOOKUP's flags put back; gp_rg3 (block 3's `call LOOKUP`, chained before finals97's
rec_g3) keeps +59h while [D8CAA+12] is one of our kos (gp_sack's test, rebuilt by gp_sync after a load) or 0 (gp_sack
clears it at the season end, only when it held one of ours).
A release dir (HOSTTEST_REL, default the newest c/REL43*; its 8 exes):
- block 3's call -> gp_rg3, whose way on is finals97's rec_g3 (`call LOOKUP; cmp word [IDX], 0`), in all 8;
- Unicorn, block 3 run from its start on a hand-made record (+22h != 0) in each exe: [D8CAA+12] = ko[0].con / ko[1].con
  / 0 -> back to the caller, esp balanced, +59h unchanged, CUR as the game leaves it; another contest -> rec_g3 reached
  (the game's recompute); +22h = 0 -> neither (block 3's own skip);
- red twins (ITALIAN): gp_rg3's je / jz nopped -> ko[0] recomputes; its `pop eax` nopped -> esp unbalanced.
Memory diff (HOSTTEST_RG3_FIX, default internal/hosttest/fixtures/rg3_oclnz: snapshots of a real career at gp_install's
entry, the OCL final played and NZ's ko built for slot 3): site A's sequence run alone (from its `cmp word [GAMETYPE], 4`
to the ct_s3out call) -> the only bytes changed outside the stack are the season record's +59h (SKIP without it)."""
import glob
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(HERE, '..'))

EXES = ('SWOS/ITALIAN.EXE', 'SWOS/ENGLISH.EXE', 'SWOS/FRENCH.EXE', 'SWOS/GERMAN.EXE',
        'gog/ITALIAN.EXE', 'gog/ENGLISH.EXE', 'gog/FRENCH.EXE', 'gog/GERMAN.EXE')
B1, B2, B3, B4 = 0x100000, 0x400000, 0xD00000, 0xE00000
SENT, STACK = 0x1E10010, 0x1EF0000
LOOKUP_HEAD = b'\x66\xc7\x05'


def _rel():
    r = os.environ.get('HOSTTEST_REL')
    if r:   # the runner pins c/RELxx/SWOS (fixroot.release_dir); the exes' dirs are found from c/RELxx
        r = r.rstrip(os.sep)
        return os.path.dirname(r) if os.path.basename(r) == 'SWOS' else r
    c = os.path.join(os.path.expanduser('~'), 'swos-mod', 'c')
    d = sorted(glob.glob(os.path.join(c, 'REL43*')), key=os.path.getmtime)
    return d[-1] if d else os.path.join(c, 'REL43')


def _sites(img1):
    """block 3 (gplay._rg3_site's pattern on the relocated image) -> dict(blk, call, rg3, next, rec, cur, d8, lkf)"""
    import re
    pat = re.compile(rb'\x8b\x35(.{4})\x8b\x46\x22\x0b\xc0\x74(.)\xc7\x05(.{4}).{4}\x66\xa1.{4}\x66\xa3.{4}'
                     rb'\xff\x35\3\xe8(.{4})\x8f\x05\3\xa1(.{4})', re.S)
    m = list(pat.finditer(img1))
    if len(m) != 1:
        return None
    m = m[0]
    call = m.start(4) - 1
    rg3 = call + 5 + struct.unpack('<i', m.group(4))[0]
    u = lambda g: struct.unpack('<I', m.group(g))[0]
    return dict(blk=m.start(), call=call, rg3=rg3, rec=u(1), cur=u(3), d8=u(5) - 12, skip=m.start(2) + 1 + m.group(2)[0])


def _rg3_parse(img1, at):
    """gp_rg3's code: mov eax, [D8CAA+12] / test / jz / cmp eax, KO0 / je / cmp eax, KO1 / je / jmp NEXT / pop eax /
    pop [A6] / ret -> (ko0, ko1, next, offsets of the three jumps and of `pop eax`), or None"""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    ins = list(Cs(CS_ARCH_X86, CS_MODE_32).disasm(img1[at:at + 64], B1 + at))
    seq = [i.mnemonic for i in ins[:12]]
    if seq[:11] != ['mov', 'test', 'je', 'cmp', 'je', 'cmp', 'je', 'jmp', 'pop', 'pop', 'ret']:
        return None
    return dict(ko0=int(ins[3].op_str.split(', ')[1], 16), ko1=int(ins[5].op_str.split(', ')[1], 16),
                next=int(ins[7].op_str, 16) - B1, jumps=[ins[k].address - B1 for k in (2, 4, 6)],
                jsize=[ins[k].size for k in (2, 4, 6)], popeax=ins[8].address - B1)


def _uc(img):
    import emu
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import UC_X86_REG_GDTR, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS
    uc = Uc(UC_ARCH_X86, UC_MODE_32)
    uc.mem_map(0, 0x2000000)
    uc.mem_map(emu.GDT_AT, 0x100000)
    gdt = bytearray(8 * 64)
    gdt[emu.CODE_SEL:emu.CODE_SEL + 8] = emu._desc(0, 0xFFFFF, 0x9A)
    gdt[emu.DATA_SEL:emu.DATA_SEL + 8] = emu._desc(0, 0xFFFFF, 0x92)
    uc.mem_write(emu.GDT_AT, bytes(gdt))
    uc.reg_write(UC_X86_REG_GDTR, (0, emu.GDT_AT, len(gdt) - 1, 0))
    for r in (UC_X86_REG_SS, UC_X86_REG_DS, UC_X86_REG_ES):
        uc.reg_write(r, emu.DATA_SEL)
    uc.reg_write(UC_X86_REG_CS, emu.CODE_SEL)
    for base, im in zip((B1, B2, B3, B4), img):
        if im:
            uc.mem_write(base, bytes(im))
    return uc


def _block3(img, s, p, d8, line=1):
    """block 3 from its start: REC -> a record with +22h = line, [D8CAA+12] = d8 -> (outcome, esp ok, +59h same, CUR)"""
    from unicorn import UC_HOOK_CODE, UcError
    from unicorn.x86_const import UC_X86_REG_ESP
    uc = _uc(img)
    rec = 0x1E20000
    uc.mem_write(rec, bytes(0x6A))
    uc.mem_write(rec + 0x22, struct.pack('<I', line))
    uc.mem_write(rec + 0x59, b'\x5a')
    uc.mem_write(s['rec'], struct.pack('<I', rec))
    uc.mem_write(s['d8'] + 12, struct.pack('<I', d8))
    seen = []

    def code(u, a, sz, data):
        seen.append(a)
        u.emu_stop()
    for a in (B1 + p['next'], SENT):
        uc.hook_add(UC_HOOK_CODE, code, begin=a, end=a)
    uc.mem_write(STACK, struct.pack('<I', SENT))
    uc.reg_write(UC_X86_REG_ESP, STACK)
    try:
        uc.emu_start(B1 + s['blk'], SENT, count=400)
    except UcError as e:
        return f'error {e}', False, False, None
    from unicorn.x86_const import UC_X86_REG_EIP
    eip = uc.reg_read(UC_X86_REG_EIP)                   # (emu_start's `until` stops before SENT: no hook there)
    out = 'recompute' if B1 + p['next'] in seen else 'ret' if eip == SENT else 'none'
    esp = uc.reg_read(UC_X86_REG_ESP)
    return (out, esp == STACK + 4 if out == 'ret' else True, bytes(uc.mem_read(rec + 0x59, 1)) == b'\x5a',
            struct.unpack('<I', uc.mem_read(s['cur'], 4))[0])


def _cases(img, s, p):
    other = s['d8'] - 0x1000                            # (any game contest: not ours, not 0)
    want = [(p['ko0'], 1, 'ret'), (p['ko1'], 1, 'ret'), (0, 1, 'ret'), (other, 1, 'recompute'), (p['ko0'], 0, 'skip')]
    bad = []
    for d8, line, w in want:
        out, bal, same, cur = _block3(img, s, p, d8, line)
        if line == 0:                                   # (+22h = 0: block 3's own skip, gp_rg3 never reached;
            ok = out == 'ret' and bal and same and cur == 0   # CUR untouched, still 0)
        else:
            ok = out == w and bal and (same if w == 'ret' else True)
        if not ok:
            bad.append(f'D8CAA+12 {d8:#x} line {line}: {out}, esp {bal}, +59h kept {same} (want {w})')
    return bad


def _memdiff(fix):
    """site A's sequence alone on each gp_install snapshot (the game's stack replaced by Machine's, outside the 32 MB):
    -> [(k, week, esp back, changed addresses as 'rec+0x..' or hex)]"""
    import re
    import emu
    from unicorn.x86_const import UC_X86_REG_ESP
    ks = sorted(int(os.path.basename(j)[:-5]) for j in glob.glob(os.path.join(fix, '*.json'))
                if os.path.basename(j)[:-5].isdigit())
    res = []
    for k in ks:
        meta = json.load(open(os.path.join(fix, f'{k}.json')))
        if meta['label'] != 'gplay.gp_install':
            continue
        m = emu.Machine(fix, k)
        b1, b2 = meta['base1'], meta['base2']
        idx = struct.unpack('<H', m.uc.mem_read(b2 + 0x16C9A, 2))[0]     # (the current season: its record 0x6A B)
        rec = b2 + 0x17768 + 0x6A * idx
        at = re.search(rb'\x66\x83\x3d(.{4})\x04\x75(.)\x60\x06\x1e\x07\xfc\xff\x35(.{4})\x83\xec\x3c',
                       bytes(m.uc.mem_read(b1, 0x200000)), re.S)
        if not at:
            return None, f'{k}: site A not found in the run exe'
        m.uc.reg_write(UC_X86_REG_ESP, emu.STACK_TOP)
        before = bytes(m.uc.mem_read(0, emu.MEMSIZE))
        m.uc.emu_start(b1 + at.start(), b1 + at.end(2) + at.group(2)[0], count=2_000_000)
        after = bytes(m.uc.mem_read(0, emu.MEMSIZE))
        ch = [a for pg in range(0, emu.MEMSIZE, 4096) if before[pg:pg + 4096] != after[pg:pg + 4096]
              for a in range(pg, pg + 4096) if before[a] != after[a]]
        res.append((k, meta['week'], m.uc.reg_read(UC_X86_REG_ESP) == emu.STACK_TOP,
                    [f'rec+{a - rec:#x}' if rec <= a < rec + 0x6A else hex(a) for a in ch]))
    return (res, None) if res else (None, 'no gp_install snapshots')


def test_gp_rg3():
    try:
        import capstone  # noqa: F401
        import unicorn  # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn / capstone (run through tools/hosttest/run.py: the venv)'
    import emu
    rel = _rel()
    if not all(os.path.isfile(os.path.join(rel, e)) for e in EXES):
        return True, f'SKIP: no release dir with 8 exes at {rel} (HOSTTEST_REL)'
    errs, info, it = [], [], None
    for e in EXES:
        img1, img2, le = emu.relocate(os.path.join(rel, e), B1, B2, B3, B4)
        img = (img1, img2, le.img3, le.img4)
        s = _sites(img1)
        if s is None:
            errs.append(f'{e}: block 3 not found once')
            continue
        p = _rg3_parse(img1, s['rg3'])
        if p is None:
            if e == EXES[0]:
                return True, f'SKIP: {os.path.basename(rel)} has no gp_rg3 (a build before the REGISTRO fix)'
            errs.append(f'{e}: block 3 call -> {s["rg3"]:#x}, not gp_rg3')
            continue
        nxt = img1[p['next']:p['next'] + 5]
        lk = p['next'] + 5 + struct.unpack('<i', nxt[1:])[0] if nxt[:1] == b'\xe8' else None
        if lk is None or img1[lk:lk + 3] != LOOKUP_HEAD or img1[p['next'] + 5:p['next'] + 7] != b'\x66\x83':
            errs.append(f'{e}: gp_rg3 goes on to {p["next"]:#x}, not rec_g3 (call LOOKUP; cmp word [IDX], 0)')
            continue
        errs += [f'{e}: {x}' for x in _cases(img, s, p)]
        if e == EXES[0]:
            it = (img, s, p)
    if it:                                              # red twins, ITALIAN
        img, s, p = it
        for k, (j, n) in enumerate(zip(p['jumps'], p['jsize'])):
            i1 = bytearray(img[0])
            i1[j:j + n] = b'\x90' * n
            d8 = (0, p['ko0'], p['ko1'])[k]
            out = _block3((bytes(i1),) + img[1:], s, p, d8)[0]
            if out != 'recompute':
                errs.append(f'red twin: jump {k} nopped, D8CAA+12 {d8:#x} -> {out} (want recompute: the twin proves nothing)')
        i1 = bytearray(img[0])
        i1[p['popeax']] = 0x90
        out, bal, _, _ = _block3((bytes(i1),) + img[1:], s, p, p['ko0'])
        if out == 'ret' and bal:
            errs.append('red twin: `pop eax` nopped and still balanced (the twin proves nothing)')
        info.append('red twins: each jump nopped -> recompute, `pop eax` nopped -> unbalanced')
    fix = os.environ.get('HOSTTEST_RG3_FIX') or os.path.join(os.path.expanduser('~'), 'swos-mod', 'internal', 'hosttest',
                                                              'fixtures', 'rg3_oclnz')
    if os.path.isdir(fix):
        res, why = _memdiff(fix)
        if res is None:
            errs.append(f'memory diff: {why}')
        else:
            for k, wk, bal, ch in res:
                if not bal:
                    errs.append(f'memory diff, snapshot {k}: esp not back')
                if [c for c in ch if c != 'rec+0x59']:
                    errs.append(f'memory diff, snapshot {k} (week {wk}): changed {ch[:8]} (want only the record\'s +59h)')
            info.append(f'memory diff on {len(res)} real snapshot(s): only the record\'s +59h changes '
                        f'({sum(1 for *_, c in res if c)} of them), esp back')
    else:
        info.append(f'memory diff SKIP: no fixture {fix}')
    if errs:
        return False, '; '.join(errs[:6])
    return True, (f'{os.path.basename(rel)}: block 3 -> gp_rg3 -> rec_g3 in 8/8; Unicorn: ko[0] / ko[1] / 0 keep +59h '
                  f'(esp balanced), another contest recomputes, +22h 0 skips; ' + '; '.join(info))


if __name__ == '__main__':
    print(test_gp_rg3())
