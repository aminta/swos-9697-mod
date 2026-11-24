"""4.3 instcheck grouped names (MC 16/11 (a), Panchina's ok: OBJ1MV room). instcheck.groups now also groups
'STEMnnn.EXT' names (RS5nnn.DAT, XP5nnn.DAT) as 'STEM#.EXT'. On the release recipe of a World 2026-27 data
(HT_INST_WORLD, default internal/world2526/world5tm-h3p; SEASON_PACKS as buildrel.sh, in a subprocess: mkseason reads it
at import), for every world:
- before / after: the names the old groups() (42-int's, copied below) and the new one give are the same list as
  files(w), as a multiset; the old 'STEM.nnn' groups keep their bytes exactly; the data bytes before / after are
  reported;
- the real routine: inst_chk assembled (nasmcave, as instcheck.place) and run in Unicorn with a DOS stand-in (int 21h
  3Dh / 3Eh over a file set): every file present -> it returns, having opened exactly files(w) (the multiset); each
  file missing in turn -> the error box (ERRTEXT = INST_MSG, SHOWMENU called, ERR_OUT reached), for every name."""
import json
import os
import re
import struct
import subprocess
import sys
from collections import Counter

HOME = os.path.expanduser('~')
TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
WORLD = os.environ.get('HT_INST_WORLD') or os.path.join(HOME, 'swos-mod', 'internal', 'world2526', 'world5tm-h3p')

CODE = r'''
import json, sys
sys.path.insert(0, %r)
import instcheck, mkseason, swe
swe.MARKET = True        # (MC 20/11 XP gate: the XP5 names are in a market build's list only - the grouping is tested there)
print('JSON' + json.dumps({str(w): instcheck.files(w) for w in sorted(mkseason.worlds())}))
'''


def old_groups(names):
    """42-int's instcheck.groups (before the '#' form), the reference"""
    out, by = [], {}
    for n in names:
        m = re.fullmatch(r'([A-Z0-9]+\.)(\d{3})', n)
        if m and int(m.group(2)) < 256:
            by.setdefault(m.group(1), []).append(int(m.group(2)))
        else:
            out.append((n, []))
    return [(k, v[i:i + 255]) for k, v in by.items() for i in range(0, len(v), 255)] + out


def enc(gs):
    return {pre: b'DATA\\' + pre.encode() + b'\0' + bytes([len(nums)] + nums) for pre, nums in gs}


B1, B2, B4 = 0x100000, 0x200000, 0x400000
SYMS = {'D7REG': (2, 0x100), 'ERRTEXT': (2, 0x104), 'A6R': (2, 0x108), 'CONTMENU': (2, 0x200),
        'SHOWMENU': (1, 0x10), 'ERR_OUT': (1, 0x20), 'FONT_FLAG_': (0, 0x1E)}
WID = 0x60


def run(code, lab, present):
    """inst_chk with the DOS stand-in: ('ok' | 'error', names opened, ERRTEXT, SHOWMENU calls)"""
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_INTR
    from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EDX, UC_X86_REG_ESP, UC_X86_REG_EFLAGS,
                                   UC_X86_REG_EBX, UC_X86_REG_EIP)
    u = Uc(UC_ARCH_X86, UC_MODE_32)
    u.mem_map(0, 0x800000)
    u.mem_write(B4, code)
    u.mem_write(B2 + 0x100, struct.pack('<H', WID))
    u.mem_write(B2 + 0x200 + 0x1E, b'\x10\x00')
    stop = 0x700000
    sp = 0x600000
    u.mem_write(sp - 8, struct.pack('<II', stop, stop + 0x10))   # (the routine's return; cont_check's frame)
    u.reg_write(UC_X86_REG_ESP, sp - 8)
    st = {'opened': [], 'show': 0, 'end': None}

    def intr(uc, n, _):
        if n != 0x21:
            uc.emu_stop()
            st['end'] = f'int {n:#x}'
            return
        ah = uc.reg_read(UC_X86_REG_EAX) >> 8 & 0xFF
        fl = uc.reg_read(UC_X86_REG_EFLAGS) & ~1
        if ah == 0x3D:
            name = bytes(uc.mem_read(uc.reg_read(UC_X86_REG_EDX), 24)).split(b'\0')[0].decode('latin-1')
            st['opened'].append(name)
            if name in present:
                uc.reg_write(UC_X86_REG_EAX, 5)
            else:
                uc.reg_write(UC_X86_REG_EAX, 2)
                fl |= 1
        elif ah == 0x3E:
            assert uc.reg_read(UC_X86_REG_EBX) == 5, 'close of a handle never opened'
        else:
            st['end'] = f'int 21h ah {ah:#x}'
            uc.emu_stop()
        uc.reg_write(UC_X86_REG_EFLAGS, fl)

    def code_hook(uc, addr, size, _):
        if addr == B1 + 0x10:                   # SHOWMENU: a ret
            st['show'] += 1
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret = struct.unpack('<I', uc.mem_read(esp, 4))[0]
            uc.reg_write(UC_X86_REG_ESP, esp + 4)
            uc.reg_write(UC_X86_REG_EIP, ret)
        elif addr == B1 + 0x20:
            st['end'] = 'error'
            uc.emu_stop()
        elif addr == stop:
            st['end'] = 'ok'
            uc.emu_stop()

    u.hook_add(UC_HOOK_INTR, intr)
    u.hook_add(UC_HOOK_CODE, code_hook)
    u.mem_write(B1 + 0x10, b'\xc3')
    u.mem_write(B1 + 0x20, b'\xc3')
    u.mem_write(stop, b'\xf4')
    u.emu_start(B4 + lab['inst_chk'], 0x7FFFFF, count=5_000_000)
    err = struct.unpack('<I', bytes(u.mem_read(B2 + 0x104, 4)))[0]
    return st['end'], st['opened'], err, st['show']


def test_instcheck():
    if not os.path.isdir(WORLD) or not os.path.exists(WORLD + '.txt'):
        return True, f'SKIP: no {WORLD}'
    sys.path.insert(0, TOOLS)
    import instcheck
    import nasmcave
    env = dict(os.environ)
    root = os.path.join(TOOLS, '..')
    eu = [os.path.join(root, 'packs', 'europe-1984-85', d) for d in sorted(os.listdir(os.path.join(root, 'packs', 'europe-1984-85')))
          if os.path.isdir(os.path.join(root, 'packs', 'europe-1984-85', d))]
    wp = [os.path.join(WORLD, ln.split()[0].lower()) for ln in open(WORLD + '.txt', encoding='utf-8') if ' file ' in ln]
    env['SEASON_PACKS'] = ','.join(['ddr-1988-89', 'italia-1947-48', 'world-cup-1934'] + eu + wp)
    p = subprocess.run([sys.executable, '-c', CODE % TOOLS], env=env, capture_output=True, text=True, cwd=root)
    line = next((x for x in p.stdout.splitlines() if x.startswith('JSON')), None)
    if line is None:
        return False, 'probe failed: ' + (p.stderr or p.stdout)[-300:]
    worlds = {int(k): v for k, v in json.loads(line[4:]).items()}
    errs, info = [], []
    stray = instcheck.groups(['MAP128.DAT', 'AB001.DAT', 'RS5001.DAT', 'RS5002.DAT'])
    if sorted(stray) != sorted([('RS5#.DAT', [1, 2]), ('MAP128.DAT', []), ('AB001.DAT', [])]):
        errs.append(f'only the stems {instcheck.HASH_STEMS} may be grouped as STEM#.EXT: {stray}')
    if 5 not in worlds or not any(n.startswith('XP5') for n in worlds[5]):
        errs.append('world 5 has no XP5 files on this data')
    for w, files in sorted(worlds.items()):
        og, ng = old_groups(files), instcheck.groups(files)
        if Counter(instcheck.expand(og)) != Counter(files):
            errs.append(f'world {w}: the old groups do not expand to files(w)')
        if Counter(instcheck.expand(ng)) != Counter(files):
            errs.append(f'world {w}: the new groups do not expand to files(w): '
                        f'{sorted((Counter(instcheck.expand(ng)) ^ Counter(files)).elements())[:6]}')
        oe, ne = enc(og), enc(ng)
        moved = [k for k in oe if '.' in k and k.endswith('.') and oe[k] != ne.get(k)]
        if moved:
            errs.append(f'world {w}: STEM.nnn groups changed: {moved}')
        hashed = sorted(k for k in ne if '#' in k)
        info.append(f'world {w}: {len(files)} files, data {sum(map(len, oe.values()))} -> {sum(map(len, ne.values()))} B'
                    + (f' ({", ".join(hashed)})' if hashed else ''))
        # the real routine
        orig_files = instcheck.files
        instcheck.files = lambda _w, f=files: f
        try:
            src = instcheck.asm({WID: w}, 'it')
        finally:
            instcheck.files = orig_files
        code, fix, rel = nasmcave.assemble_obj(src, 0, SYMS, 4)
        lab = nasmcave.labels(src, 0, SYMS)
        code = bytearray(code)
        base = {1: B1, 2: B2, 4: B4}
        for o, tobj, toff in fix:
            struct.pack_into('<I', code, o, base[tobj] + toff)
        for o, tobj, toff in rel:
            struct.pack_into('<i', code, o, base[tobj] + toff - (B4 + o + 4))
        full = {'DATA\\' + n for n in files}
        end, opened, err, show = run(bytes(code), lab, full)
        if end != 'ok' or Counter(opened) != Counter('DATA\\' + n for n in files) or show:
            errs.append(f'world {w}, all present: {end}, {len(opened)} opened of {len(files)}, '
                        f'{sorted((Counter(opened) ^ Counter("DATA\\" + n for n in files)).elements())[:4]}')
        bad = []
        for n in sorted(set(files)):
            end, opened, err, show = run(bytes(code), lab, full - {'DATA\\' + n})
            if end != 'error' or err != B4 + lab['INST_MSG'] or show != 1 or opened[-1] != 'DATA\\' + n:
                bad.append((n, end, show, opened[-1:] if opened else None))
        if bad:
            errs.append(f'world {w}: {len(bad)} missing files not reported: {bad[:4]}')
        else:
            info.append(f'world {w}: each of the {len(set(files))} files missing -> the error box')
    return not errs, '; '.join(errs + info)
