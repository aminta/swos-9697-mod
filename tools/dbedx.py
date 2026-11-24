"""4.3 DATABASE editor, the exe side (Shaved; dbedit-screen-43.md section 14, dbedit-h3-link.md sections 2-7).

Step 2 of section 14: db_ovl, the load link. tools/dbovl.c (the one copy of the reader / apply core, C == dbedit.py) is
linked into obj4's DBED band (swreg.DBED_AT..DBED_END); its state (DBO_BUF, DBO_N, DBO_MISS, DBO_RAW, DBO_KCPROBE) is
swe.c's .bss (-DDBO_BUF_SZ, swe.py). LoadTeamFile's TEAM.nnn `call SetLoadedTeamsGlobalNumbers` (ripool._load_site) gets
db_ovl_hook, installed LAST: it calls the previous target (ripool's ri_load or the game's routine), then db_ovl.
Step 3 (the loader): db_ovl reads DBEDIT.EDT through swefile.c at the first team read outside a career (DBO_SRC 0 -> 1;
the editor's SAVE sets DBO_SRC 0 again); a career (gameType 4) gets its own copy only (step 3b: the .DBE sidecar).
DBEDIT=1 only (test builds) until the editor ships; a build without it has no byte of this.
"""
import os
import re
import struct

BUF_SZ = 24 + 2048 * 44                 # DBO_BUF: format 3 header + cap 2048 entries (MC 24/11, was 16 + 384 x 44; memsize gate)
DB_ITEM = 6                             # the career's EN item 'DB' (step 3b): u16 n + u32 FNV of the .DBE
FLOOR = 512                             # DBED band: bytes left at link (MC 23/11)
LABELS = {}
ROOTS = ('db_ovl_hook', 'dbo_read', 'dbo_apply_rec', 'db_new', 'db_save', 'db_load')


def on():
    return os.environ.get('DBEDIT') == '1'


def patch(p, swe_labels):
    """db_ovl in DBED + the hook; call after every other module on the LoadTeamFile site (ripool, s7swap). Returns the
    end, or None (DBEDIT off)."""
    if not on():
        return None
    import careerworld
    import cobj
    import mkseason
    import ripool
    import swreg
    at, lim = swreg.DBED_AT, swreg.DBED_END
    assert not any(p.get(4, at, lim - at)), 'dbedx: obj4 DBED band not free'
    call, _, teambuf, _ = ripool._load_site(p)
    assert p.get(1, call, 1) == b'\xe8', 'dbedx: the LoadTeamFile site is not a call'
    d2 = p.le.obj_bytes(2)
    k = d2.find(b'data/team.nnn\0')
    assert k > 0 and d2.find(b'data/team.nnn\0', k + 1) < 0, 'dbedx: data/team.nnn'
    ext = {'DBO_PREV': p.call_target(1, call), 'TEAMBUF': teambuf, 'TEAMNAME': (2, k)}
    for n in ('DBO_BUF', 'DBO_N', 'DBO_MISS', 'DBO_RAW', 'DBO_KCPROBE', 'DBO_SRC', 'DBO_RC', 'DBO_ITEM'):
        ext[n] = swe_labels[n]
    import split
    import swefile
    ext['GAMETYPE'] = split.sites(p)['GAMETYPE']
    for n in ('swe_recover', 'swe_fopen_r', 'swe_fread', 'swe_fclose', 'swe_save_atomic'):   # (the file layer's one copy)
        ext[n] = swefile.LABELS[n]
    import devname                                     # (step 3b: g_selectedFilename, the .CAR saved / loaded; devname.patch
    ext['SELNAME'] = devname.SITES['SELNAME']          #  runs first and rewrites AddExtension)
    flags = ['-Oz', '-fno-zero-initialized-in-bss', '-DDBO_EXE', f'-DDBO_BUF_SZ={BUF_SZ}']
    if 'WTPHYS' in careerworld.LABELS and mkseason.worlds():
        ext['WTPHYS'] = (1, careerworld.LABELS['WTPHYS'])
        flags += ['-DDBO_WTPHYS', f'-DDBO_BASEW={mkseason.ns_base()}']
    import pgroups                                     # step 4: the second pass after ripool's ri_after (pooled worlds)
    ri = 'pg_riafter' in pgroups.LABELS
    roots = ROOTS
    if ri:
        import careerworld
        import gplay
        import trailer
        tabs = [t for t in mkseason.off_pools()]
        site = pgroups.LABELS['pg_riafter']
        assert p.get(1, site, 1) == b'\xe8', 'dbedx: pg_riafter is not a call'
        ext.update(DBO_RIAFTER=p.call_target(1, site), RI_SWAPPED=gplay.LABELS['csyms']['RI_SWAPPED'],
                   NUMSEL=trailer.INFO['NUMSEL'], SELBASEV=(1, trailer.INFO['selbasev']),
                   DBO_SLTW=(careerworld.SITES['slt'][0], careerworld.SITES['slt'][1] + careerworld.WORLD_BYTE))
        flags += [f'-DDBO_RIN={len(tabs)}', '-DDBO_RIF=' + ','.join(str(t[1]) for t in tabs),
                  '-DDBO_RIW=' + ','.join(str(t[0]) for t in tabs)]
        roots = ROOTS + ('db_after_hook',)
    import dbsc
    if dbsc.on():                                      # (4.3 DBSC: the screen's menu reads the main file too)
        roots = roots + ('dbo_load_main', 'dbo_world', 'dbo_guard', 'dbo_fnv', 'dbo_save_rb', 'dbo_entchk')
    obj = cobj.compile_c(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dbovl.c'), flags, sections=True)
    syms, end, bss = cobj.link(p, obj, at, (4, 0), externs=ext, limit=lim, text_obj=4, roots=roots)
    assert bss == 0, ('dbovl.c: no .bss of its own (its state is swe.c\'s)', bss)
    assert lim - end >= FLOOR, ('dbedx: the DBED band floor (512 B free, MC 23/11)', hex(end), hex(lim))
    if p.rel_target(1, call + 1):
        p.remove(1, call + 1)
    p.branch(1, call, 0xE8, *syms['db_ovl_hook'][:2], n=5)
    if ri:                                             # (pg_riafter: a relative call, no fixup)
        p.branch(1, site, 0xE8, *syms['db_after_hook'][:2], n=5)
    import engine
    for n in ('db_new', 'db_save', 'db_load'):
        engine.CALL_AT[n] = syms[n][:2]
    engine.ITEM_AT['DB'] = swe_labels['DBO_ITEM']
    LABELS.clear()
    LABELS.update(syms)
    LABELS['ext'] = ext
    print(f'exe: DATABASE editor db_ovl (4.3, DBEDIT=1): obj4+{at:#x}..{end:#x} ({lim - end} B left in DBED); '
          f'LoadTeamFile obj1+{call:#x} -> db_ovl_hook (after {ext["DBO_PREV"]}); state in swe.c .bss DBO_BUF '
          f'{swe_labels["DBO_BUF"]} ({BUF_SZ} B)' + (f'; base world {mkseason.ns_base()}' if 'WTPHYS' in ext else '')
          + (f'; ri_after obj1+{site:#x} -> db_after_hook ({len(tabs)} pooled files)' if ri else ''))
    return end
