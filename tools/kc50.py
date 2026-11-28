"""4.3 KC50 K2, the exe side's link (Shaved; kitcolours50-k0.md §11.2 / §12.2, MC 23/11): tools/kc50.c (+ its core
kc50g1.c) at obj4 swreg.KC50_AT..KC50_END (one band, no fixups but its externs).

- save item 'KC' (6 B: careerTeam's 8 colour codes, 6 bits each; paid by SEL_ROOM, bigtables.room_items), packed by
  kc_save (engine.before_save); its presence at load = trailer EN_FOUND + its index (KC_FOUND).
- careerworld w_save_tail's `jmp WRITEFILE` (label w_write) -> kc_write: the write buffer's colour bytes -> their
  family (KCOL.DAT); the plain path (live careerFileBuffer) restores after WriteFile.
- kc_load (engine.after_process): step 2, 'KC' -> careerTeam and its cached copies. Step 1 (data colours from the
  team files) after MC's §12.5 ruling.
Build switch KC50=1 (unset: nothing linked, the exe byte for byte as before). Needs a career world build (w_save_tail).
"""
import os

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kc50.c')
ITEM, ITEM_SIZE = 'KC', 6
FLOOR = 512                     # (MC 23/11: the band keeps 512 B free at link)
LABELS = {}
ROOTS = ['kc_save', 'kc_load', 'kc_write', 'KC_ITEM', 'KC_FAM', 'KC_NCAT', 'KC_RC', 'KC_EV', 'KC_PLAIN', 'KC_NCH',
         'KC_LOST']


def on():
    return os.environ.get('KC50') == '1'


def prepare():
    """patch.py, before obj4 is sized and before trailer.patch: the band's pages, the file layer, the item and the
    callbacks (bound by patch(): trailer.late)"""
    if not on():
        return
    import engine
    import swe
    import swreg
    swe.SWEFILE = True
    swe.OBJ4_PAGES = max(swe.OBJ4_PAGES, -(-swreg.KC50_END // 0x1000))
    engine.save_item(ITEM, ITEM_SIZE)
    engine.before_save('kc_save')
    engine.after_process('kc_load')


def floor(lim, end):
    """the KC50 band floor (MC 23/11: 512 B free at link). KC50_NOFLOOR=1 (MC 28/11: test builds only) drops it only
    with a MODVER_TAG (a test / beta build); a release build (no MODVER_TAG) with it is refused here, and the release
    recipe clears it anyway (modver.BUILD_SWITCHES). test_kc50_nofloor + its red twin."""
    nofloor = os.environ.get('KC50_NOFLOOR') == '1'
    assert not nofloor or os.environ.get('MODVER_TAG'), 'KC50_NOFLOOR: test builds only (MC 28/11; no MODVER_TAG = a release)'
    assert lim - end >= (0 if nofloor else FLOOR), ('kc50: the KC50 band floor (512 B free, MC 23/11)', hex(end), hex(lim))


def patch(p):
    """links kc50.c in KC50 (after careerworld, trailer and swefile); returns its end, or None (KC50 off)"""
    if not on():
        return None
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
    names = [n for n, _, _ in trailer.INFO['EN']]
    assert ITEM in names, 'kc50: the KC item is not in the EN block (prepare before trailer.patch)'
    ext = {'KC_CAREER': ts['CAREER'], 'KC_STAGE': ts['STAGE'], 'KC_A1R': ts['A1R'], 'KC_D1R': ts['D1R'],
           'KC_SELBASE': (1, trailer.INFO['selbasev']),
           'KC_FOUND': (1, trailer.INFO['en_found'] + names.index(ITEM)),
           'KC_WRITEFILE': p.call_target(1, ww)}
    for n in ('swe_fopen_r', 'swe_fread', 'swe_fclose'):
        ext[n] = swefile.LABELS[n]
    obj = cobj.compile_c(SRC, ['-Oz', '-fno-zero-initialized-in-bss', '-I' + os.path.dirname(SRC)], sections=True)
    syms, end, bss = cobj.link(p, obj, at, (4, 0), externs=ext, limit=lim, text_obj=4, roots=ROOTS)
    assert bss == 0, ('kc50.c: no .bss (its state is .data in the band)', bss)
    floor(lim, end)
    p.branch(1, ww, 0xE9, *syms['kc_write'][:2], n=5)
    for n in ('kc_save', 'kc_load'):
        engine.CALL_AT[n] = syms[n][:2]
    engine.ITEM_AT[ITEM] = syms['KC_ITEM'][:2]
    LABELS.clear()
    LABELS.update(syms)
    LABELS['ext'] = ext
    print(f'exe: KC50 kit colours K2 (KC50=1): obj4+{at:#x}..{end:#x} ({end - at} B, {lim - end} B left in KC50); '
          f'w_save_tail obj1+{ww:#x} -> kc_write (then {ext["KC_WRITEFILE"]}); save item {ITEM} ({ITEM_SIZE} B, '
          f'EN #{names.index(ITEM)}); after_process kc_load (step 2; step 1 after MC §12.5)')
    return end
