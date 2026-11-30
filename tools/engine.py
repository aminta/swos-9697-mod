"""The season-end engine for world byte 0 (the original 1996-97 world: 4.0) - knockout play-offs / play-outs (gplay),
parallel groups (pgroups) and mid-season splits (split) declared by the build's own code instead of career packs.

The career worlds' tables come from their packs (mkseason.gplay_tables / parallel_tables / splits). World 0 has no
pack: the 4.0 code registers its tables here BEFORE patch.patch_exe (patch_exe sizes its pages from them), e.g. in
patch_teams or at import:

    import engine
    engine.gplay('ita', ko_playoffs, ndiv=7)            # pack.json ko_playoffs shape (gplay.py docstring)
    engine.pgroups(levels, clubs)                       # [(first division, [group sizes])] over the whole chain,
                                                        # [(global, base division, [area per level of groups])]
    engine.split(team_file, division, clubs, spec)      # mkseason.splits()' spec shape (split.py)

and, once it has built the league struct (its obj1 offset known), before gplay.patch runs:

    engine.LEAGUE_AT['ita'] = obj1 offset of Italy's league struct (or (obj, offset): e.g. (2, off) in obj2)

State to keep with the career (any world): engine.save_item(name, size) + ITEM_AT[name] = (obj, offset) during
patch_exe; trailer.py writes the items as one chained block 'EN' after its main block.

World 0 runs in careers of the original world (world byte 0) and in Season mode (one division, one year: gameType 3;
split and gplay look up world 0 there). Moves of several divisions keep cseg_9487A's checks (pgroups.BALANCE).
"""
LEAGUE_AT = {}          # key -> obj1 offset, or (obj, offset), of a world-0 league struct (set by the 4.0 code
                        # during patch_exe; the game's own league structs are in obj2)
GPLAY = []              # (key, ko_playoffs, ndiv)
PGROUPS = []            # (levels, clubs)
SPLITS = []             # (team file, division, clubs, spec)
RESERVES = []           # (nd, low, [(global, base division)], [pool globals, first order])
SAVE_ITEMS = {}         # name -> (size, clear): state saved in the .CAR's engine block 'EN' (trailer.py)
WORLD_ONLY = set()      # 4.0.1: items a world-0 career never uses: neither counted nor saved in its 'EN' block
ITEM_AT = {}            # name -> (obj, offset) of its bytes, set by the owning module during patch_exe
AFTER_LOAD = []         # names of routines called after a career load (after_load)
CALL_AT = {}            # name -> (obj, offset) of the routine


def clear():
    LEAGUE_AT.clear()
    RETIRED.clear()
    GROW.clear()
    del BEFORE_SAVE[:]
    del GPLAY[:], PGROUPS[:], SPLITS[:], RESERVES[:]
    ITEM_AT.clear()
    CALL_AT.clear()
    del LATE[:]


RETIRED = {}            # engine P: name -> size of a load-only item (an older build's, its state now elsewhere)
GROW = set()            # engine P: items whose saved length may be shorter (an older version of the item)
BEFORE_SAVE = []        # engine P: routines called at the start of a career save (save_trailer)


def save_item(name, size, clear=True, world_only=False, grow=False):
    """Save `size` bytes with the career, in the engine block 'EN' after the trailer's main block (any world, world 0
    too). The owner sets ITEM_AT[name] = (obj, offset) before trailer.patch runs, or later (then
    trailer.late() binds it, at the end of patch_exe). clear: a save without the item (an
    older save, or one from before the item existed) zeroes it at load; False = leave it as the load left it (e.g. a
    big world's bigtables bytes, also kept in its own area). The id in the save is a hash of the name: an item
    another build does not know is skipped."""
    assert 0 < size < 0x8000 and SAVE_ITEMS.get(name, (size, clear)) == (size, clear), (name, size)
    SAVE_ITEMS[name] = (size, clear)
    if grow:                            # (engine P: a save of an older, shorter version loads its bytes and zeroes the
        GROW.add(name)                  # rest; another length of a plain item is not this build's item: skipped)
    if world_only:                      # (4.0.1: trailer.py writes it only for a career world's career; a world-0
        WORLD_ONLY.add(name)            # save without it loads it zeroed, as an older save)


def retire_item(name, size, clear=True):
    """Engine P: an item older builds saved and this one no longer writes (its state moved into the engine's 'SWC1'):
    a load still reads it, by its id and size, to ITEM_AT[name] (its old place), or, with no ITEM_AT, to its slot in
    swe.c's import buffer SWE_IMP (engine P 3: swe.imports()); it is zeroed when the save has none (clear). swe_st_load
    imports it into an SWC1 section on a save from before P (SWC1_LOADED 0). Its room in the save is free."""
    assert name not in SAVE_ITEMS and RETIRED.get(name, size) == size, name
    RETIRED[name] = (size, clear)


def before_save(name):
    """Engine P: call CALL_AT[name] (pushad / popad around it, no arguments) when a career is saved, before the
    trailer's blocks are written (e.g. swe.c filling the 'SWC1' header)."""
    if name not in BEFORE_SAVE:
        BEFORE_SAVE.append(name)


def before_saves():
    return [(n, CALL_AT.get(n)) for n in BEFORE_SAVE]


def after_stage(name):
    """A routine called (pushad / popad, D0..A6 saved) right after the last league day of a split stage whose spec
    says then: name (not in the season-end simulation of a league): e.g. the 4.0 session's Argentine knockout build.
    The owner sets CALL_AT[name] = (obj, offset) before patch_exe ends (split.late binds it)."""
    import split
    if name not in split.CALLBACKS:
        split.CALLBACKS.append(name)


def after_load(name):
    """Call CALL_AT[name] (pushad / popad around it, no arguments) after a career load, once the engine block's items
    are read or cleared (an older save): to rebuild derived state, e.g. contest pointers. The owner sets CALL_AT[name]
    = (obj, offset) of its routine before trailer.patch runs."""
    if name not in AFTER_LOAD:
        AFTER_LOAD.append(name)


AFTER_PROCESS = []      # 4.0: callbacks after ProcessCareerFile (it rebuilds the contests' pointers D8CAA from the league
                        # records: gplay's gp_sync must come after it, or slot 4's knockout reads 'SPAREGGI' after a load)


def after_process(name):
    """Call CALL_AT[name] (pushfd / pushad around it) after ProcessCareerFile, at the end of a career load."""
    if name not in AFTER_PROCESS:
        AFTER_PROCESS.append(name)


AFTER_NEW = []          # 4.0.6: callbacks after a new career's defaults (trailer new_career_defaults: the items zeroed)


def after_new(name):
    """Call CALL_AT[name] (pushad / popad around it) when a new career starts, after its engine items are zeroed: e.g.
    a session setting kept in a saved item (cpucards: the OPTIONS row, not reset by a new career)."""
    if name not in AFTER_NEW:
        AFTER_NEW.append(name)


def after_news():
    return [(n, CALL_AT.get(n)) for n in AFTER_NEW]


AFTER_SEASON = []       # 4.3: callbacks at a career's season start (InitializeNewSeason, after its cups: sacups' DONE)
LATE = []               # (kind, name, obj1 offset of a dword): bound by trailer.late() like the trailer's own


def after_season(name):
    """Call CALL_AT[name] (pushfd / pushad / popad / popfd around it, no arguments) at the end of InitializeNewSeason's
    cup set-up (sacups: the common DONE of init_sa, its .found and euro_found: every season start, a new career's first
    too, seasonPlaying already the new season's). Registered before sacups.patch runs (patch.py: mkthook.prepare);
    none registered = sacups' bytes as before. CALL_AT may come later (bound by trailer.late)."""
    if name not in AFTER_SEASON:
        AFTER_SEASON.append(name)


def after_seasons():
    return [(n, CALL_AT.get(n)) for n in AFTER_SEASON]


def bind(p, name, at):
    """CALL_AT[name] = at (obj, offset), and every LATE dword of `name` pointed there (its fixup retargeted): the owner
    calls it when it links the routine after the caller's table was emitted (mkthook's mktload half, after sacups)"""
    import struct
    CALL_AT[name] = at
    for e in [e for e in LATE if e[1] == name]:
        p.retarget(1, e[2], at[0], at[1])
        p.put(1, e[2], struct.pack('<I', at[1]))
        LATE.remove(e)


def after_processes():
    return [(n, CALL_AT.get(n)) for n in AFTER_PROCESS]


def after_loads():
    """[(name, (obj, offset) or None: set later, trailer.late)] in registration order (trailer.patch)."""
    return [(n, CALL_AT.get(n)) for n in AFTER_LOAD]


def item_id(name):
    import zlib
    return zlib.crc32(name.encode()) & 0xFFFF


def save_items(retired=False):
    """[(name, id, size, clear, (obj, offset) or None: set later, trailer.late)] in name order (trailer.patch); ids
    unique. retired: the load-only items after them (engine P: trailer.py reads them, never writes them)."""
    out = [(n, item_id(n), sz, cl, ITEM_AT.get(n))     # (the world-only items last: a world-0 career writes the
           for n, (sz, cl) in sorted(SAVE_ITEMS.items(), key=lambda kv: (kv[0] in WORLD_ONLY, kv[0]))]   # first ones)
    if retired:
        out += [(n, item_id(n), sz, cl, ITEM_AT.get(n)) for n, (sz, cl) in sorted(RETIRED.items())]
    assert len({i for _, i, _, _, _ in out}) == len(out), 'engine.save_item: two names with one id'
    return out


def gplay(key, ko_playoffs, ndiv):
    import gplay as g
    g.compile_spec(ko_playoffs, ndiv)           # validates now (ValueError)
    GPLAY.append((key, ko_playoffs, ndiv))


def pgroups(levels, clubs):
    PGROUPS.append((levels, clubs))


def split(team_file, division, clubs, spec):
    SPLITS.append((team_file, division, clubs, spec))


def reserve(nd, low, clubs, pool):
    """A reserve below the lowest level (gplay.c rs_season): nd = the division out of the league (the number of
    divisions), low = the lowest level's first division, clubs = every league club (global, base division; the pool's
    with base nd), pool = the reserve's globals in the order they come back (the first season's promoted first)."""
    RESERVES.append((nd, low, clubs, pool))


def reserve_tables():
    return [(0, nd, low, clubs, pool) for nd, low, clubs, pool in RESERVES]


def gplay_tables():
    """gplay.patch rows: (world 0, ('w0', key), spec bytes); the league struct comes from LEAGUE_AT[key]."""
    import gplay as g
    return [(0, ('w0', key), g.compile_spec(pos, ndiv)) for key, pos, ndiv in GPLAY]


def parallel_tables():
    return [(0, levels, clubs) for levels, clubs in PGROUPS]


def split_tables():
    return [(0, f, d, n, spec) for f, d, n, spec in SPLITS]
