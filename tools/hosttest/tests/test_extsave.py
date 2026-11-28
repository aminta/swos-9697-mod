"""4.3 option C, the table bytes of the extension clubs (bigtables.bx_item / loop_bound / area_extent, MC 21/11 I1 / area-isolation twin):
(1) a build without ext packs: no BX item, loop_bound == LIMIT_CLUBS (exe + DATA stay byte-identical, checked by md5 on the real build);
(2) with ext packs: BX = ext_n bytes at NEWT + EXT_BASE (grow, cleared by an older save), loop_bound == limit_all(), NSUM the same number;
(3) area isolation: bt_save's copy of the numbers 2000..LIMIT_CLUBS-1 ends at or below BIGC_AT; the ext numbers are above LIMIT_CLUBS, so BX is the
    only place they are saved. Red twin: bt_save bounded by limit_all() (today's code with the ext numbers simply allowed) writes past BIGC_AT."""
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')))
import bigtables as B  # noqa: E402
import engine  # noqa: E402
import mkseason  # noqa: E402


class FakePack:
    def __init__(self, pid, files):
        self.meta = {'id': pid}
        self.files = {f'k{f}': (f, b) for f, b, _ in files}
        self.count = {f'k{f}': c for f, _, c in files}


class _World:
    def __init__(self, packs):
        self.packs = packs

    def __enter__(self):
        self.old = mkseason.packs
        mkseason.packs = lambda *a, **k: self.packs
        import frnd                                    # (4.3 room flag: room_items also pays MKT0 / FG - off here, these
        import mkthook                                 #  tests are about the extension items BX / UX)
        self.on = (frnd.on, mkthook.on)
        frnd.on = mkthook.on = lambda: False
        self.items = (dict(engine.SAVE_ITEMS), dict(engine.ITEM_AT), set(engine.GROW))
        return self

    def __exit__(self, *e):
        mkseason.packs = self.old
        import frnd
        import mkthook
        frnd.on, mkthook.on = self.on
        engine.SAVE_ITEMS.clear(); engine.SAVE_ITEMS.update(self.items[0])
        engine.ITEM_AT.clear(); engine.ITEM_AT.update(self.items[1])
        engine.GROW.clear(); engine.GROW.update(self.items[2])


EXT = [FakePack('reg', [(220, 2620, 91)]), FakePack('nir2', [(221, 2714, 16)])]
CLASSIC = [FakePack('a', [(144, 192, 156)])]


def test_no_ext():
    with _World(CLASSIC):
        got = B.bx_item(0x1000)
        errs = []
        if got or 'BX' in engine.SAVE_ITEMS:
            errs.append('BX item in a build without ext packs')
        if B.loop_bound() != B.LIMIT_CLUBS:
            errs.append(f'loop_bound {B.loop_bound()}')
    return not errs, '; '.join(errs) or 'no ext packs: no BX, loop bound = LIMIT_CLUBS (today\'s bytes)'


def test_ext_item_and_bound():
    with _World(EXT):
        errs = []
        if not B.bx_item(0x1000):
            errs.append('no BX item')
        n = B.ext_n()
        if engine.SAVE_ITEMS.get('BX') != (n, True) or 'BX' not in engine.GROW:
            errs.append(f"BX {engine.SAVE_ITEMS.get('BX')} grow {'BX' in engine.GROW}")
        if engine.ITEM_AT.get('BX') != (2, 0x1000 + B.EXT_BASE):
            errs.append(f"ITEM_AT {engine.ITEM_AT.get('BX')}")
        if n != 110 or B.loop_bound() != B.limit_all() or B.limit_all() != B.EXT_BASE + 110:
            errs.append(f'ext_n {n} loop_bound {B.loop_bound()} limit_all {B.limit_all()}')
    return not errs, '; '.join(errs) or 'BX = 110 B at NEWT + 2620, grow + clear; loop bound = NSUM = limit_all() = 2730'


def test_area_isolation_and_red_twin():
    first, last, mark = B.area_extent(B.LIMIT_CLUBS)
    errs = []
    if last > mark:
        errs.append(f'classic area copy ends {last:#x} > BIGC mark {mark:#x}')
    with _World(EXT):
        rf, rl, rm = B.area_extent(B.limit_all())                    # red twin: today's bt_save with the ext numbers allowed
        if not rl > rm:
            errs.append(f'twin: area write ends {rl:#x}, not past the BIGC mark {rm:#x} (the twin sees nothing)')
        if B.EXT_BASE < B.LIMIT_CLUBS:
            errs.append('EXT_BASE inside the area range')
    return not errs, '; '.join(errs) or f'area copy ends {last:#x} <= {mark:#x}; the twin (limit_all) would end {rl:#x}, {rl - rm} B past it'


def test_sel_room_grows_by_ext_items():
    """MC 21/11 ruling 3: EN growth is paid by SEL_ROOM, never by the cache: ext_room() = BX + UX with headers, careerworld.set_ext_room grows
    SEL_ROOM and the stage by exactly that (so TC_CAP and the floor are what they are without ext), 0 restores today's values; the room stays
    below the qualifying rounds' area; the items are world-only (a world-0 save does not carry them).
    Run with DBEDIT unset and with DBEDIT=1 whatever the runner's environment (Regia 27/11: a suite started with DBEDIT=1
    read 1448): the DATABASE editor's 'DB' (4 + dbedx.DB_ITEM) is one of bigtables.room_items() too, so DBEDIT=1 adds it to
    both worlds' room - 0 -> 10 without ext, 1438 -> 1448 with."""
    import dbedx
    saved = os.environ.pop('DBEDIT', None)
    errs, out = [], []
    try:
        for db in (False, True):
            if db:
                os.environ['DBEDIT'] = '1'
            ok, m = _sel_room_case(4 + dbedx.DB_ITEM if db else 0)
            out.append(f"DBEDIT {'1' if db else 'unset'}: {m}")
            if not ok:
                errs.append(out[-1])
            os.environ.pop('DBEDIT', None)
    finally:
        os.environ.pop('DBEDIT', None)
        if saved is not None:
            os.environ['DBEDIT'] = saved
    return not errs, '; '.join(errs or out)


def _sel_room_case(db):
    import careerworld as C
    base, stage = C.SEL_ROOM_BASE, 95153 + C.SEL_ROOM_BASE
    errs = []
    with _World(CLASSIC):
        if B.ext_room() != db:
            errs.append(f'ext_room {B.ext_room()} without ext (want {db})')
    with _World(EXT):
        r = B.ext_room()
        if r != 8 + 13 * 110 + db:
            errs.append(f'ext_room {r} (want {8 + 13 * 110 + db})')
        B.bx_item(0x1000)
        if 'BX' not in engine.WORLD_ONLY:
            errs.append('BX not world-only')
        C.set_ext_room(r)
        try:
            if C.SEL_ROOM != base + r or C.STAGE_SIZE != stage + r or C.B_SEL + C.SEL_ROOM > C.B_UQ:
                errs.append(f'SEL_ROOM {C.SEL_ROOM} STAGE {C.STAGE_SIZE}')
            en = sum(4 + sz for n, (sz, _) in engine.SAVE_ITEMS.items() if n == 'BX')
            if en + 4 + 12 * 110 > C.EXT_ROOM[0]:
                errs.append('BX + UX larger than the room')
        finally:
            C.set_ext_room(0)
    if C.SEL_ROOM != base or C.STAGE_SIZE != stage:
        errs.append('set_ext_room(0) did not restore')
    try:
        C.set_ext_room(10 ** 6)
        errs.append('a room past B_UQ was accepted')
    except AssertionError:
        pass
    finally:
        C.set_ext_room(0)
    return not errs, '; '.join(errs) or f'ext_room {db} / {8 + 13 * 110 + db} B: SEL_ROOM / stage grow by it, 0 restores, past B_UQ refused, BX world-only'


def test_ext_file_capacity():
    """countriesTable / competitionsTable / teamsCountryNumbers: one row per file number, so an ext pack's file must be a free one (MC 21/11 item 3).
    The good set passes; each refusal has a twin: file under 101, the team cache 254, a file another pack uses, two ext packs on one file, 256+."""
    base = [FakePack('a', [(144, 192, 156)]), FakePack('guest', [(190, 1900, 20)])]
    nat = [FakePack('nt', [(200, 2409, 30)])]
    good = base + [FakePack('reg', [(220, 2620, 91)]), FakePack('nir2', [(221, 2714, 16)])]
    errs = []
    if B.check_ext_files(good, nat):
        errs.append(f'good set refused {B.check_ext_files(good, nat)}')
    twins = {
        'file 90': base + [FakePack('x', [(90, 2620, 5)])],
        'file 254': base + [FakePack('x', [(254, 2620, 5)])],
        'file 255': base + [FakePack('x', [(255, 2620, 5)])],
        'a classic pack file': base + [FakePack('x', [(144, 2620, 5)])],
        'a national file': base + [FakePack('x', [(200, 2620, 5)])],
        'two ext on one file': base + [FakePack('x', [(220, 2620, 5)]), FakePack('y', [(220, 2700, 5)])],
        '256 clubs': base + [FakePack('x', [(220, 2620, 256)])],
    }
    miss = [n for n, w in twins.items() if not B.check_ext_files(w, nat)]
    if miss:
        errs.append(f'NOT refused: {miss}')
    return not errs, '; '.join(errs) or f'good set passes, {len(twins)} twins refused'


def test_build_refuses_ledger_mismatch():
    """bx_item (the build) refuses an ext assignment that is not the ledger's: a renumbered pack, an unknown pack, a count over the run."""
    errs = []
    for name, packs in {'renumbered': [FakePack('reg', [(220, 2621, 91)])],
                        'unknown pack': [FakePack('zzz', [(220, 2620, 5)])],
                        'count over the run': [FakePack('reg', [(220, 2620, 99)])]}.items():
        with _World(packs):
            try:
                B.bx_item(0x1000)
                errs.append(f'{name}: accepted')
            except AssertionError:
                pass
    with _World(EXT):
        if not B.bx_item(0x1000):
            errs.append('the real ledger rows were refused')
    return not errs, '; '.join(errs) or 'ledger mismatch refused by the build (3 twins), the ledger rows pass'
