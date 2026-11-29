"""4.3 KC50 K2, the exe side's link (Shaved; kitcolours50-k0.md §11.2 / §12.2, MC 23/11): tools/kc50.c (+ its core
kc50g1.c) at obj4 swreg.KC50_AT..KC50_END (one band, no fixups but its externs).

- 'KC' (6 B: careerTeam's 8 colour codes, 6 bits each) is a SECTION of the engine's SWC1 item (swe.c swc1_find /
  swc1_add; 10 B of SWC1's 12 B section room), not an engine item of its own: MC 28/11, KC50 costs 0 B in obj1's world
  cave (no EN entry, no callback glue) and 0 B of SEL_ROOM. kc_save is chained on swe_st_save's engine.before_save
  slot (kc_bsave: CALL_AT['swe_st_save'] -> it, it calls swe_st_save first).
- careerworld w_save_tail's `jmp WRITEFILE` (label w_write) -> kc_write: the write buffer's colour bytes -> their
  family (KCOL.DAT); the plain path (live careerFileBuffer) restores after WriteFile.
- kc_load: trailer's LOAD_TAIL dword (careerworld w_load_tail, which ends in ProcessCareerFile) -> kc_ltail
  (w_load_tail, then kc_load; a fixup retarget, 0 B in obj1; not an after_process slot: tcache checks tc_clamp's own):
  step 2, 'KC' -> careerTeam and its cached copies. Step 1 (data
  colours from the team files) after MC's §12.5 ruling.
Build switch KC50=1 (unset: nothing linked, the exe byte for byte as before). Needs a career world build (w_save_tail).
"""
import os
import struct

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kc50.c')
ITEM, ITEM_SIZE = 'KC', 6
FLOOR = 512                     # (MC 23/11: the band keeps 512 B free at link)
LABELS = {}
ROOTS = ['kc_save', 'kc_load', 'kc_bsave', 'kc_ltail', 'kc_write', 'KC_ITEM', 'KC_FAM', 'KC_NCAT', 'KC_RC', 'KC_EV',
         'KC_PLAIN', 'KC_NCH', 'KC_LOST', 'KC_NFILE', 'KC_FILES']


def on():
    return os.environ.get('KC50') == '1'


def need_dbedit():
    """KC50 requires DBEDIT (MC 29/11): step 1 writes db_ovl's DBO_KCPROBE (swe.LABELS, dbedx.py: DBEDIT=1), so KC50=1
    alone would die later with a bare KeyError. Checked in prepare() (before any build work) and patch().
    test_kc50_dbedit + its red twin."""
    import dbedx
    assert dbedx.on(), 'KC50 requires DBEDIT: build KC50=1 with DBEDIT=1 (step 1 uses db_ovl DBO_KCPROBE, MC 29/11)'


def prepare():
    """patch.py, before obj4 is sized and before trailer.patch: the band's pages and the file layer (no engine item,
    no callback of its own: patch() chains two existing slots)"""
    if not on():
        return
    need_dbedit()
    import swe
    import swreg
    swe.SWEFILE = True
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.KC50_END // 0x1000))


def loadteamfile(p, d0, teamsloaded):
    """obj1 offset of the game's LoadTeamFile: its 15 pushes of the pseudo registers D0..A6 (push dword [Dn],
    FF 35) then `mov ax, [teamsLoaded]` (66 A1) - the only function that starts so (ref/swos.asm LoadTeamFile)."""
    import re
    d1 = p.le.obj_bytes(1)
    pro = b''.join(b'\xff\x35' + struct.pack('<I', d0 + 4 * k) for k in range(15)) + b'\x66\xa1' + \
        struct.pack('<I', teamsloaded)
    m = [x.start() for x in re.finditer(re.escape(pro), d1)]
    assert len(m) == 1, ('kc50: LoadTeamFile not found once', len(m))
    assert bytes(p.get(1, m[0], len(pro))) == pro, 'kc50: LoadTeamFile\'s start is patched'
    return m[0]


FILES_WARN = 10                 # (MC 28/11) more team files to read at a load than this: a warning, MC gets the number


def files_bitmap(data_dir):
    """KC_FILES (MC 28/11): the team file numbers whose records hold a kit byte kcg1.needs_restore() (>= RESTORE_MIN),
    over every NAME.nnn team file of the build's DATA (big-endian count + 684-B records; other .nnn files skipped) -
    namespaces share the number (TEAM.105 / TMW5.105: one bit, a superset). -> (32 bytes, sorted numbers)"""
    import glob
    import re
    import kcg1
    bits = bytearray(32)
    for f in glob.glob(os.path.join(data_dir, '*.*')):
        m = re.fullmatch(r'[A-Z0-9]+\.(\d{3})', os.path.basename(f).upper())
        if not m or int(m.group(1)) > 255:
            continue
        b = open(f, 'rb').read()
        n = struct.unpack_from('>H', b, 0)[0] if len(b) >= 2 else -1
        if len(b) != 2 + kcg1.TEAM * n:
            continue
        if any(kcg1.needs_restore(b[2 + k * kcg1.TEAM + i]) for k in range(n) for i in kcg1.COLOUR):
            x = int(m.group(1))
            bits[x >> 3] |= 1 << (x & 7)
    return bytes(bits), [x for x in range(256) if bits[x >> 3] >> (x & 7) & 1]


def floor(lim, end):
    """the KC50 band floor (MC 23/11: 512 B free at link). KC50_NOFLOOR=1 (MC 28/11: test builds only) drops it only
    with a MODVER_TAG (a test / beta build); a release build (no MODVER_TAG) with it is refused here, and the release
    recipe clears it anyway (modver.BUILD_SWITCHES). test_kc50_nofloor + its red twin."""
    nofloor = os.environ.get('KC50_NOFLOOR') == '1'
    assert not nofloor or os.environ.get('MODVER_TAG'), 'KC50_NOFLOOR: test builds only (MC 28/11; no MODVER_TAG = a release)'
    assert lim - end >= (0 if nofloor else FLOOR), ('kc50: the KC50 band floor (512 B free, MC 23/11)', hex(end), hex(lim))


def patch(p, data_dir):
    """links kc50.c in KC50 (after careerworld, trailer and swefile); KC_FILES from data_dir (the DATA beside the exe,
    written before the exe: patch.py / bfull.py); returns its end, or None (KC50 off)"""
    if not on():
        return None
    need_dbedit()
    import careerworld
    import cobj
    import engine
    import swefile
    import swreg
    import trailer
    at, lim = swreg.KC50_AT, swreg.KC50_END
    assert p.le.obj(4).npages * 0x1000 >= lim, 'kc50: obj4 pages (patch.py)'
    assert not any(p.get(4, at, lim - at)), 'kc50: obj4 KC50 band not free'
    tails, ts = careerworld.LABELS.get('tails') or {}, careerworld.LABELS.get('tsym') or {}
    assert 'w_write' in tails, 'kc50: no careerworld w_save_tail (KC50 needs a career world build)'
    ww = tails['w_write']
    assert p.get(1, ww, 1) == b'\xe9', 'kc50: w_write is not a jmp rel32'
    import swe
    late = {n for kind, n, _ in trailer.INFO.get('late', []) if kind == 'call'}
    assert 'swe_st_save' in late and 'swe_st_save' in engine.CALL_AT, 'kc50: swe_st_save is not a late-bound slot'
    assert 'tails' in trailer.INFO, 'kc50: no trailer LOAD_TAIL (careerworld tails)'
    load_dd = trailer.INFO['tails'][1]
    ext = {'KC_CAREER': ts['CAREER'], 'KC_STAGE': ts['STAGE'], 'KC_A1R': ts['A1R'], 'KC_D1R': ts['D1R'],
           'KC_SELBASE': (1, trailer.INFO['selbasev']),
           'KC_WRITEFILE': p.call_target(1, ww), 'KC_SWSAVE': engine.CALL_AT['swe_st_save'],
           'KC_LTAIL': (1, tails['w_load_tail']) if 'w_load_tail' in tails else None, 'KC_NEWSEL': ts['NEWSEL'],
           'swc1_find': swe.LABELS['swc1_find'][:2], 'swc1_add': swe.LABELS['swc1_add'][:2]}
    for n in ('swe_fopen_r', 'swe_fread', 'swe_fclose'):
        ext[n] = swefile.LABELS[n]
    assert ext['KC_LTAIL'], 'kc50: careerworld w_load_tail not in its LABELS'
    import kcg1
    import ripool                               # step 1 (§12.5): LoadTeamFile per distinct file
    _, _, tfb, r = ripool._load_site(p)
    s = careerworld.SITES
    d0 = r['D7'] - 28
    ext.update({'KC_D0R': (2, d0), 'KC_LOADTEAM': (1, loadteamfile(p, d0, s['teamsloaded'])), 'KC_TFB': tfb,
                'KC_TLOADED': (2, s['teamsloaded']), 'KC_LASTEXT': s['lastext'],
                'DBO_KCPROBE': swe.LABELS['DBO_KCPROBE'][:2]})
    obj = cobj.compile_c(SRC, ['-Oz', '-fno-zero-initialized-in-bss', '-I' + os.path.dirname(SRC),
                               f'-DKC_SELCAP={careerworld.SEL_CAP}u', f'-DKC_RESTORE_MIN={kcg1.RESTORE_MIN}u']
                          + (['-DKC50_TIME'] if os.environ.get('KC50_TIME') == '1' else []), sections=True)
    syms, end, bss = cobj.link(p, obj, at, (4, 0), externs=ext, limit=lim, text_obj=4,
                               roots=ROOTS + (['KC_TICKS'] if os.environ.get('KC50_TIME') == '1' else []))
    assert bss == 0, ('kc50.c: no .bss (its state is .data in the band)', bss)
    floor(lim, end)
    assert os.path.isdir(data_dir), ('kc50: no DATA beside the exe for KC_FILES', data_dir)
    fb, fl = files_bitmap(data_dir)
    assert bytes(p.get(4, syms['KC_FILES'][1], 32)) == b'\x01' + bytes(31), 'kc50: KC_FILES not at its link image'
    p.put(4, syms['KC_FILES'][1], fb)
    print(f'exe: KC_FILES {len(fl)} files (team files with a kit code >= {kcg1.RESTORE_MIN}: step 1 reads only these)'
          + (f' {fl}' if fl else '') + (f' - WARNING: more than {FILES_WARN} (MC 28/11: tell MC before the rc)'
                                         if len(fl) > FILES_WARN else ''))
    p.branch(1, ww, 0xE9, *syms['kc_write'][:2], n=5)
    engine.CALL_AT['swe_st_save'] = syms['kc_bsave'][:2]
    p.retarget(1, load_dd, *syms['kc_ltail'][:2])
    LABELS.clear()
    LABELS.update(syms)
    LABELS['ext'] = ext
    print(f'exe: KC50 kit colours K2 (KC50=1): obj4+{at:#x}..{end:#x} ({end - at} B, {lim - end} B left in KC50); '
          f'w_save_tail obj1+{ww:#x} -> kc_write (then {ext["KC_WRITEFILE"]}); \'{ITEM}\' = SWC1 section ({ITEM_SIZE} B, 0 B '
          f'in obj1); before_save swe_st_save -> kc_bsave; LOAD_TAIL -> kc_ltail (kc_load: step 1 LoadTeamFile obj1+{ext["KC_LOADTEAM"][1]:#x} + step 2)')
    return end
