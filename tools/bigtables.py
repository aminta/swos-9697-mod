"""Global team numbers up to LIMIT - 1 (World 5.0: about 1840 clubs, more than the game's 2000 numbers allow).

The game keeps a byte per global team number in someLeaguesTable (the club's league / division delta, inside the
.CAR fixed part) and its mirror leaguesTableCopy (not saved), 2000 bytes each; currentTeam follows the first one, so a
club numbered 2000+ wrote over live career state. In a build whose career worlds need more (bigtables.needed()):
- both tables move to LIMIT-byte copies in obj2 (retarget(): the 5 code references to someLeaguesTable and the 6
  `mov [Ax], offset leaguesTableCopy` move; UnpackMenu's 4 references stay: there `offset leaguesTableCopy` is only
  the end of the menu buffer g_currentMenu); the 4 loops over them (InitCareer's clear, cseg_8CC0A / cseg_8CC4E's
  copies, cseg_9487A's sum check: `mov word [D0], 1999`) run over LIMIT bytes;
- world 0 (4.0: euro97 / counts97 / seriec files above 2000) turns it on too (needed()); its bytes 2000..LIMIT-1 go
  into the .CAR's engine block 'EN' (engine.save_item 'BT_EXT', trailer.py), in a big world's save as well;
- the .CAR keeps its layout: the old 2000 bytes in the fixed part are written from the new table before a save
  (bt_save, in front of trailer's save_trailer) and read back after a load (bt_load, after w_loadcopy's copy of the
  fixed part from its stage, before it reads the world byte); bytes 2000..LIMIT-1 go to the 80-record area of the
  fixed part (tmdFileBuffer + ext_off(): under the BIGC mark, after the W1 block, the UEFA coefficients, uefaq's and
  dplay's states) when the career's world
  is big (careerworld.w_big), else they are cleared. Old saves load unchanged (their numbers are < 2000).
The mod's own code finds both tables through the retargeted fixups (careerworld.sites, worldpool, benchnum: p.target)
or through sacups.TABLES (moved()); globals 1730..1849 stay reserved (career marks, world byte).
"""
import re
import struct

LIMIT_CLUBS = 2409              # global numbers 0..2408: what the 80-record area of a big world's save holds (W1 block,
                                # UEFA coefficients for LIMIT clubs, uefaq's state, dplay's state, these LIMIT - 2000 bytes):
                                # the SAVED range - bt_save / bt_load, the sum-check loops, uefacoef's NG, the club files' globals
LIMIT = LIMIT_CLUBS             # (the name every pre-5.0 user knows: always the clubs' saved range - see limit_all())
LIMIT_ALL_MAX = 4096            # the per-global C arrays (gplay.c pg_pend 4096 bits, ctgame.c CG_TAB 4096 B) hold this many numbers
# 5.0 (MC 15/11, D2 = G1'): the national teams' globals are 2409..2619 (211 NTs), above the club range, in the IN-MEMORY tables
# only (nothing about them is saved): LIMIT_ALL = 2620 in a build with the 211-NT data (a NationalPack with explicit bases >=
# LIMIT_CLUBS), else LIMIT_CLUBS: every 4.x build stays byte-identical.


def nt_files(nats=None):
    """[(physical file, base, count)] of the national packs' files numbered from LIMIT_CLUBS up (the 5.0 NT data), in file order
    (nats: the NationalPacks, default the build's own - the host tests pass fixtures)."""
    import mkseason
    out = []
    for pk in (mkseason.nationals() if nats is None else nats):
        for key, (f, base) in sorted(pk.files.items(), key=lambda kv: kv[1][0]):
            if base >= LIMIT_CLUBS:
                out.append((f, base, pk.count.get(key, 0)))
    return out


EXT_BASE = 2620                 # 4.3 (MC 21/11, option C): the extension range for NEW clubs, above the NT globals 2409..2619; saved in the
EXT_N_CAP = 256                 # trailer's BX / UX items (not in the 80-record area). Explicit bases per pack + tools/extledger.json (never renumbered).


def ext_files(packs=None):
    """[(physical file, base, count, pack id)] of the club packs' files numbered from EXT_BASE up (4.3 extension clubs), in file order
    (packs: the Packs, default the build's own - the host tests pass fixtures)."""
    import mkseason
    out = []
    for pk in (mkseason.packs() if packs is None else packs):
        for key, (f, base) in sorted(pk.files.items(), key=lambda kv: kv[1][0]):
            if base >= EXT_BASE:
                out.append((f, base, pk.count.get(key, 0), pk.meta.get('id')))
    return out


EXT_FILE_RANGE = (101, 253)     # the team files an extension pack may take: 0..100 are the original game's TEAM.0nn, 254 is the team cache's name, 255 reserved


def check_ext_files(packs=None, nats=None):
    """MC 21/11 (audit C / G, before any ext pack data merges): countriesTable / competitionsTable / teamsCountryNumbers have one row per FILE
    number (256 rows, the file number is the index), so the capacity of a world is its FREE file numbers. Every extension file must be
    in EXT_FILE_RANGE, unique among the ext files, and not the file of any other pack or national pack of the build. Returns [errors]."""
    import mkseason
    pks = mkseason.packs() if packs is None else packs
    nts = mkseason.nationals() if nats is None else nats
    ex = ext_files(pks)
    errs = []
    seen = {}
    other = {f: pk.meta.get('id') for pk in pks for key, (f, b) in pk.files.items() if b < EXT_BASE}
    for pk in nts:
        for key, (f, b) in pk.files.items():
            other.setdefault(f, 'national pack')
    for f, base, cnt, pid in ex:
        if not EXT_FILE_RANGE[0] <= f <= EXT_FILE_RANGE[1]:
            errs.append(f'ext pack {pid}: file {f} outside {EXT_FILE_RANGE} (0..100 original game, 254 team cache, 255 reserved, countriesTable has 256 rows)')
        if f in other:
            errs.append(f'ext pack {pid}: file {f} is also {other[f]}\'s')
        if f in seen:
            errs.append(f'ext packs {seen[f]} and {pid} share file {f}')
        seen[f] = pid
        if cnt > 255:
            errs.append(f'ext pack {pid}: {cnt} clubs in file {f} (ordinals <= 255)')
    return errs


def ext_n(packs=None):
    """The extension range's used size: highest ext global + 1 - EXT_BASE (0 without extension clubs)."""
    ex = ext_files(packs)
    return max([b + c for _, b, c, _ in ex] + [EXT_BASE]) - EXT_BASE


def tail_sizes(nats=None):
    """The in-memory tables claimed in the obj2 tail (obj2tail): [] unless the 211-NT data is in the build (then both tables, the
    LIMIT_ALL + 4 bytes each; a 4.x build keeps them in the area's pages, byte-identical)."""
    nall = limit_all(nats)
    return [] if nall == LIMIT_CLUBS else [nall + 4, nall + 4]


def limit_all(nats=None):
    """The in-memory tables' size: LIMIT_CLUBS, or just past the highest NT global when the 5.0 NT data is in the build."""
    nt = nt_files(nats)
    top = max([b + c for _, b, c in nt] + [LIMIT_CLUBS])
    ex = ext_files()
    if ex:                                      # (4.3: the extension clubs sit above the NT range)
        top = max(top, EXT_BASE + ext_n())
    assert top <= LIMIT_ALL_MAX, f'LIMIT_ALL {top} > {LIMIT_ALL_MAX}: the per-global C arrays (gplay.c pg_pend, ctgame.c CG_TAB) are too small'
    return top


def loop_bound():
    """The 4 table loops' and NSUM's one bound (cseg_9487A traps unless leaguesTableCopy sums to 0 over the loop's bytes, the balance
    byte absorbs it over NSUM bytes: the two MUST be the same number). LIMIT_CLUBS, or limit_all() when extension clubs exist
    (4.3 option C: their deltas live in NEWT[EXT_BASE..]); builds without them keep today's bytes."""
    return limit_all() if ext_files() else LIMIT_CLUBS


def room_items():
    """MC 23/11 (KC50 ruling): every 4.3 save item is paid by SEL_ROOM from this ONE list: [(name, item size)] - the
    extension items BX (n) + UX (12 n) with ext packs, the DATABASE editor's 'DB' (6: n + FNV of the .DBE sidecar,
    DBEDIT=1 builds). trailer.py checks the 'EN' bytes of these names against careerworld.EXT_ROOM."""
    n = ext_n() if ext_files() else 0
    items = [('BX', n), ('UX', 12 * n)] if n else []
    import dbedx
    if dbedx.on():
        items.append(('DB', dbedx.DB_ITEM))
    import mkthook                              # 4.3 room flag (27/11): the CPU market's MKT0 (World 2026-27 careers) and the
    if mkthook.on():                            # friendlies' scores FG were saved out of the cache's room (21 -> 1 B at TC_CAP
        items.append((mkthook.ITEM, mkthook.MKT_SIZE))   # 155); paid here as MC 23/11 rules. FG: registered by patch.py in a
    import frnd                                 # build with worlds and the gplay play-offs; listed with worlds (a gplay-less
    import mkseason                             # world build pays 8 B it does not use: trailer allows over-payment only)
    if frnd.on() and mkseason.worlds():
        items.append(('FG', frnd.FG_SIZE))
    import kc50                                 # 4.3 KC50 (KC50=1): 'KC', the career club's 8 kit colour codes
    if kc50.on():                               # (kitcolours50-k0.md §11, MC 23/11: 10 B = header 4 + 6)
        items.append((kc50.ITEM, kc50.ITEM_SIZE))
    return items


LEDGER_ROW = r'^\| ([A-Z][A-Z0-9_:]*) \|([^|]*)\|([^|]*)\|([^|]*)\|'   # (save-ledger.md's item table: name, size, owner, version)
LEDGER_VER = r'^(\d+\.\d+(?:\.[0-9a-z]+)?)(?:$|[ (])'               # (the version cell: one version, then a space / '(' / the end)


def ledger_versions(ledger):
    """{name: version} of save-ledger.md's item rows, and the rows whose version cell does not parse as ONE version
    (Nazionali 27/11: a '4.2.1/4.3' cell would hide a 4.3 item from unpaid_43)"""
    import re
    ver, bad = {}, []
    for m in re.finditer(LEDGER_ROW, ledger, re.M):
        v = re.match(LEDGER_VER, m.group(4).strip())
        if v:
            ver[m.group(1)] = v.group(1)
        else:
            bad.append(f'{m.group(1)}: version cell {m.group(4).strip()[:40]!r}')
    return ver, bad


def unpaid_43(saved, ledger):
    """4.3 room rule (MC 23/11): the names in `saved` (the 'EN' items of a build) whose save-ledger row says version 4.3
    and that room_items() does not pay - each one eats the big cache's room. ledger: save-ledger.md's text. A row whose
    version cell does not parse is returned too (as 'NAME: version cell ...')."""
    ver, bad = ledger_versions(ledger)
    paid = {n for n, _ in room_items()}
    return bad + sorted(n for n in saved if ver.get(n, '').split('.')[:2] == ['4', '3'] and n not in paid)


OVERPAY = ('FG',)                               # (listed by room_items in a build that may not save it: a gplay-less world build)


def room_check(saved, ext_room):
    """the paid room against what the build saves (Nazionali 27/11): saved = [(name, size)] of the 'EN' items; ext_room =
    careerworld.EXT_ROOM. -> an error string, or None. The paid items' bytes <= ext_room <= those + the listed items not
    saved, and those may only be OVERPAY's (an over-grown SEL_ROOM would silently eat the cache's room)."""
    names = {n for n, _ in saved}
    listed = room_items()
    ext_en = sum(4 + sz for n, sz in saved if n in {x for x, _ in listed})
    extra = [(n, sz) for n, sz in listed if n not in names]
    over = sum(4 + sz for _, sz in extra)
    if [n for n, _ in extra if n not in OVERPAY]:
        return f'room_items lists {[n for n, _ in extra]} the build does not save (only {OVERPAY} may be over-paid)'
    if not ext_en <= ext_room <= ext_en + over:
        return f"paid room {ext_room} B, saved paid items {ext_en} B (+ {over} B over-paid {[n for n, _ in extra]})"
    return None


def ext_room():
    """The 'EN' bytes room_items() add to the save (each + its 4-B header); 0 without them (today's builds)."""
    return sum(4 + sz for _, sz in room_items())


def bx_item(new_t):
    """4.3 option C: the extension clubs' table bytes NEWT[EXT_BASE..+ext_n) are the engine item 'BX' ('EN', trailer.py): written from / read
    into NEWT by trailer.items_in right after w_loadcopy (so before anything reads the table: MC I-B10), never into the 80-record area.
    grow: a later pack at a higher ledger base lengthens it; a shorter (older) save loads its bytes and zeroes the rest."""
    if not ext_files():
        return False
    errs = check_ext_files()
    import extledger                            # the build's assignment == tools/extledger.json (a missing row, a changed base, an overlap...)
    errs += extledger.check([(pid, base, cnt) for _, base, cnt, pid in ext_files()])
    assert not errs, errs
    import engine
    engine.save_item('BX', ext_n(), clear=True, grow=True, world_only=True)
    engine.ITEM_AT['BX'] = (2, new_t + EXT_BASE)
    return True


def area_extent(top):
    """The 80-record area bytes bt_save writes for the table numbers 2000..top-1: (first, one past the last) offsets in tmdFileBuffer.
    It must stay under careerworld's BIGC mark: numbers past LIMIT_CLUBS would overwrite it, dplay's save and the log."""
    import careerworld
    first = ext_off()
    return first, first + (top - 2000), careerworld.BIGC_AT


def ext_off():
    """tmdFileBuffer + ext_off(): table[2000..LIMIT) in a big world's save, right under careerworld's BIGC mark."""
    import careerworld
    return (careerworld.BIGC_AT - (LIMIT_CLUBS - 2000)) & ~3
ON = [False]
LABELS = {}                    # (HOSTTEST_SYMS: the tables' obj2 offsets and LIMIT_ALL, patch.hosttest_syms; the exe itself unchanged)
MOVED = {}                      # old obj2 offset -> new obj2 offset (someLeaguesTable, leaguesTableCopy)
SITES = {}


def world_maxg(n):
    """The highest global number + 1 of world n's team files (packs and national pack)."""
    import globnum
    import mkseason
    out = 0
    for pk in mkseason.packs() + mkseason.nationals():
        if pk.world == n:
            for key, (f, base) in pk.files.items():
                out = max([out] + [lo + k for lo, k in globnum.runs_of(pk, f)] if pk.count.get(key, 0) else [out])
    return out


def world0_bases():
    """Global bases of world 0's own team files (4.0: counts97, euro97, seriec with SERIEC=1, brstates96; none elsewhere)."""
    import importlib
    out = []
    for name in ('counts97', 'euro97', 'seriec', 'brstates96'):   # (4.0 packages 3, 5, 2, 6)
        try:
            m = importlib.import_module(name)
        except ImportError:                     # (a branch without the 4.0 modules: world-2025-26)
            continue
        if name == 'seriec':
            out += list(m.BASES_40.values()) if m.ON else []
        else:
            out += list(m.BASES.values())
    return out


def needed():
    """A career world, or world 0 (4.0's moved files), numbers clubs 2000+."""
    import mkseason
    return any(world_maxg(n) > 2000 for n in mkseason.worlds()) or any(b >= 2000 for b in world0_bases())


def moved(off):
    return MOVED.get(off, off)


def _find(p):
    import sacups
    d1 = p.le.obj_bytes(1)
    r = sacups.regs(d1)
    a0, d0 = r['A0'], r['D7'] - 28
    pk = lambda x: re.escape(struct.pack('<I', x))
    m = [x for x in re.finditer(rb'\xc7\x05' + pk(a0) + rb'(.{4})\x66\xc7\x05' + pk(d0) + rb'\xcf\x07', d1, re.S)]
    assert len(m) == 1, len(m)
    table = p.target(1, m[0].start(1))
    def tg(off):
        try:
            return p.target(1, off)
        except AssertionError:                  # (no fixup there: not an address)
            return None
    m = [x for x in re.finditer(rb'\xc7\x05' + pk(a0) + rb'.{4}\xc7\x05' + pk(a0 + 4) + rb'(.{4})', d1, re.S)
         if tg(x.start() + 6) == table]
    copy = {p.target(1, x.start(1)) for x in m}
    assert len(copy) == 1, copy
    return d1, a0, d0, table, copy.pop()


def retarget(p, area, tail0=None):
    """Early in patch_exe (before every user of the tables): new tables in obj2 (area), fixups and loops moved. tail0: the obj2 tail's
    start - with the 211-NT data (limit_all() > LIMIT_CLUBS) the tables are claims at its first bytes (obj2tail), not area pages."""
    import obj2tail
    d1, a0, d0, table, copy = _find(p)
    nall = limit_all()                          # (5.0: the NT globals above the clubs' range are zero entries of the tables; the loops
    if nall > LIMIT_CLUBS:                      # below stay over LIMIT_CLUBS: nothing writes the NT bytes, they stay 0)
        assert tail0 is not None, 'bigtables.retarget: the obj2 tail start is needed for the NT tables'
        obj2tail.claim('bigtables.someLeaguesTable', nall + 4)
        obj2tail.claim('bigtables.leaguesTableCopy', nall + 4)
        obj2tail.check()
        new_t = obj2tail.where('bigtables.someLeaguesTable', tail0)
        new_c = obj2tail.where('bigtables.leaguesTableCopy', tail0)
    else:
        new_t = (area.add(bytes(nall + 4)) + 3) & ~3
        new_c = (area.add(bytes(nall + 4)) + 3) & ~3
    fx = [f for f in p.le.fixups() if f[0] == 1 and f[3] == 2 and f[4] in (table[1], copy[1])]
    regs = [struct.pack('<I', a0 + 4 * k) for k in range(4)]        # A0..A3
    nt = nc = 0
    for f in fx:
        src = f[1]
        if f[4] == table[1]:
            p.retarget(1, src, 2, new_t)
            nt += 1
        elif d1[src - 6:src - 4] == b'\xc7\x05' and d1[src - 4:src] in regs:   # mov [Ax], offset leaguesTableCopy
            p.retarget(1, src, 2, new_c)
            nc += 1
    assert nt == 5 and nc == 6, (nt, nc)
    loops = [m.start() + 7 for m in re.finditer(rb'\x66\xc7\x05' + re.escape(struct.pack('<I', d0)) + rb'\xcf\x07', d1)]
    loops = [k for k in loops if any(abs(f[1] - k) < 24 for f in fx)]
    assert len(loops) == 4, [hex(k) for k in loops]
    MOVED.update({table[1]: new_t, copy[1]: new_c})
    LABELS.update(SOME=(2, new_t), COPY=(2, new_c), LIMIT_ALL=(0, nall), LIMIT_CLUBS=(0, LIMIT_CLUBS))
    import engine                               # world 0 (not a big world): numbers 2000+ in the .CAR engine block;
    engine.save_item('BT_EXT', LIMIT - 2000, clear=False)   # a big world keeps them in its 80-record area too, and
    engine.ITEM_AT['BT_EXT'] = (2, new_t + 2000)            # bt_load already set them (no 'EN': left as loaded)
    bx_item(new_t)
    SITES.update(old=table, new=(2, new_t), newcopy=(2, new_c), loops=loops)   # (the loops' 1999 -> LIMIT - 1 in
                                                # hooks(): careerworld / worldpool / benchnum find the tables by them)
    print(f'exe: global numbers up to {LIMIT_CLUBS - 1} (tables {nall}): someLeaguesTable obj2+{table[1]:#x} -> +{new_t:#x}, '
          f'leaguesTableCopy obj2+{copy[1]:#x} -> +{new_c:#x}, {len(loops)} loops of {LIMIT}')


ASM = '''
bt_save:                                ; in front of save_trailer: the fixed part's 2000 bytes from the new table,
    pushad                              ; numbers 2000+ into the 80-record area (a big world's career)
    mov esi, NEWT
    mov edi, OLDT
    mov ecx, 2000
    call bt_copy
    call W_BIG
    jz .r
    mov esi, NEWT + 2000
    mov edi, EXT
    mov ecx, LIMIT - 2000
    call bt_copy
.r:
    popad
    jmp [BT_SAVE_NEXT]

bt_load:                                ; replaces w_loadcopy's first `call w_copy` (the fixed part out of its stage):
    call W_COPY                         ; then the new table from the save, before anything reads the world byte
    pushad
    mov esi, OLDT
    mov edi, NEWT
    mov ecx, 2000
    call bt_copy
    call W_BIG
    jz .z
    mov esi, EXT
    mov edi, NEWT + 2000
    mov ecx, LIMIT - 2000
    call bt_copy
    jmp .r
.z:
    mov edi, NEWT + 2000                ; no numbers 2000+ in this career
    mov ecx, LIMIT - 2000
.c:
    mov byte [edi], 0
    inc edi
    dec ecx
    jnz .c
.r:
    popad
    ret

bt_copy:                                ; ecx bytes esi -> edi (no string instructions: ES may differ from DS)
    mov al, [esi]
    mov [edi], al
    inc esi
    inc edi
    dec ecx
    jnz bt_copy
    ret
align 4
BT_SAVE_NEXT: dd 0
'''


def hooks(p, at):
    """Late in patch_exe (after trailer, careerworld.patch_tails): bt_save in front of the save chain, bt_load in
    w_loadcopy. Returns the cave end."""
    import nasmcave
    import careerworld
    import trailer
    d1 = p.le.obj_bytes(1)
    import sacups
    r = sacups.regs(d1)
    A1 = re.escape(struct.pack('<I', r['A1']))
    D1 = re.escape(struct.pack('<I', r['D7'] - 24))
    career = trailer.INFO['CAREER'][1]
    m = [x for x in re.finditer(rb'\xc7\x05' + A1 + re.escape(struct.pack('<I', career)) + rb'\xa1' + A1 +
                                rb'\x29\x05' + D1 + rb'\xe8', d1, re.S)]
    assert len(m) == 1, len(m)
    save_call = m[0].end() - 1
    nxt = save_call + 5 + struct.unpack('<i', bytes(p.get(1, save_call + 1, 4)))[0]
    lc = p.target(1, trailer.INFO['loadcopy'])[1]              # w_loadcopy (careerworld.patch_tails)
    cur = bytes(p.get(1, lc, 0x100))
    w_copy = careerworld.LABELS['w_copy']                      # its first call to w_copy (stage -> fixed part; 4.2 team
    k = next(k for k in range(len(cur) - 5) if cur[k] == 0xE8  # cache 1b: after the stage checks, which call nothing)
             and lc + k + 5 + struct.unpack_from('<i', cur, k + 1)[0] == w_copy)
    tmd = careerworld.LABELS['sites']['tmd']
    sym = {'NEWT': SITES['new'], 'OLDT': SITES['old'], 'EXT': (2, tmd + ext_off()), 'LIMIT': (0, LIMIT),
           'W_BIG': (1, careerworld.LABELS['w_big']), 'W_COPY': (1, w_copy)}
    code, fix = nasmcave.assemble(ASM, at, sym)
    lab = nasmcave.labels(ASM, at, sym)
    p.put(1, at, code)
    for off, tobj, toff in fix:
        p.add_ptr(1, at + off, tobj, toff)
    p.add_ptr(1, lab['BT_SAVE_NEXT'], 1, nxt)
    for lp in SITES['loops']:
        assert bytes(p.get(1, lp, 2)) == b'\xcf\x07'
        p.put(1, lp, struct.pack('<H', loop_bound() - 1))
    p.put(1, save_call + 1, struct.pack('<i', lab['bt_save'] - (save_call + 5)))
    p.put(1, lc + k + 1, struct.pack('<i', lab['bt_load'] - (lc + k + 5)))
    print(f'exe: global numbers: save obj1+{save_call:#x} -> bt_save -> obj1+{nxt:#x}; w_loadcopy obj1+{lc + k:#x} '
          f'-> bt_load; numbers 2000+ at tmdFileBuffer+{ext_off():#x} ({LIMIT - 2000} B)')
    return (at + len(code) + 3) & ~3
