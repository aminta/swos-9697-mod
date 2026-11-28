"""Team cache, gate H3 (teamcache-fable-design.md 1.2 / 1.3 / 3): the capacity and the insert sites.
- TC_CAP x 684 + main block + 'EN' block <= SEL_ROOM for every build flavour: every `exe: .CAR trailer` line of the
  release's build.log (4 CD + 4 GOG + SWOS++) and of the host-test fixture root's logs; the 'FP' flavour (fixture port,
  fpad.SAVE_SIZE) also by arithmetic on top of the release's blocks. Design: TC_CAP = min(SEL_CAP, (SEL_ROOM - main -
  EN) // 684), computed per build by trailer.py (team cache 1a, 03ee3a8+) and logged as `exe: big cache save room: X B
  left at TC_CAP N teams (main M, EN E)`; it never drops below tcache.TC_FLOOR 159 (TC_FLOOR_FP 155 with 'FP' or 'CB'): the
  cap only grows across versions (MC 16/11).
- the game's 6 insert sites (design 1.3's table): in ref/swos.asm by text and in the exes by bytes (`add word
  [g_numSelectedTeams], 1` with its copy-count `mov word [D0], 341` within 0x60 B: before, after for cseg_3283C)."""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))
import careerworld  # noqa: E402
import tcache  # noqa: E402
import tcaudit as T  # noqa: E402
import tc_rel  # noqa: E402

REF = os.path.join(os.path.expanduser('~'), 'swos-mod', 'ref', 'swos.asm')
TRAILER = re.compile(r"exe: \.CAR trailer \w\w \((\d+) B(?: \+ engine block EN (\d+) B: ([^;)]*))?")
CAPLINE = re.compile(r'exe: big cache save room: (-?\d+) B left at TC_CAP (\d+) teams \(main (\d+), EN (\d+)\)')
TEAM = 684


def rel_logs():
    """the release dir's build.log, + the swospp dir's only when built from the same source (tc_rel.same_build): its log
    repeats the CD / GOG lines, so an older swospp dir (REL43tw1, before room21) would feed a stale TC_CAP line"""
    rel, _, _, sd = tc_rel.release()
    return [os.path.join(d, 'build.log') for d in ([rel] + ([sd] if sd and sd != rel and tc_rel.same_build(rel, sd) else [])) if d]


def flavours():
    """{(main, EN, has FP): [where]} from the build logs"""
    import fixroot
    logs = rel_logs()
    r = fixroot.root()
    if r != fixroot.LEGACY:
        logs += sorted(glob.glob(os.path.join(r, '*', 'build.log')) + glob.glob(os.path.join(r, '*.log')))
    out = {}
    for f in logs:
        if not os.path.exists(f):
            continue
        for m in TRAILER.finditer(open(f, errors='replace').read()):
            items = [x.strip() for x in (m[3] or '').split(',')]
            out.setdefault((int(m[1]), int(m[2] or 0), 'FP' in items or 'CB' in items, ext_for(items)), []).append(
                os.path.relpath(f, tc_rel.C))           # (rc4: CB = a release item, floor 155)
    return out


def ext_for(items):
    """4.3 option C: the 'EN' bytes the build's SEL_ROOM grew by (careerworld.set_ext_room(bigtables.ext_room())): 'DB'
    (DBEDIT builds) 4 + dbedx.DB_ITEM, 'MKT0' 4 + 8, 'FG' 4 + 4 (4.3 room flag); None with 'BX' / 'UX' (their size is the ext packs' club count, not in the log)"""
    import dbedx
    import frnd
    import mkthook
    if 'BX' in items or 'UX' in items:
        return None
    paid = {'DB': dbedx.DB_ITEM, mkthook.ITEM: mkthook.MKT_SIZE, 'FG': frnd.FG_SIZE}   # (bigtables.room_items, 4.3 room flag)
    return sum(4 + sz for n, sz in paid.items() if n in items)


def room_for(ext):
    """the build's SEL_ROOM: careerworld's base + the extension items' bytes (option C, MC 21/11 ruling 3)"""
    return careerworld.SEL_ROOM_BASE + ext


def cap_for(main, en, ext=0):
    """trailer.py's TC_CAP for these blocks (team cache 1a)"""
    return min(careerworld.SEL_CAP, (room_for(ext) - main - en) // TEAM)


def floor_for(fp):
    return tcache.TC_FLOOR_FP if fp else tcache.TC_FLOOR


def logged():
    """{(main, EN): {TC_CAP logged}} from the same logs as flavours()"""
    import fixroot
    logs = rel_logs()
    r = fixroot.root()
    if r != fixroot.LEGACY:
        logs += sorted(glob.glob(os.path.join(r, '*', 'build.log')) + glob.glob(os.path.join(r, '*.log')))
    out = {}
    for f in logs:
        if os.path.exists(f):
            for m in CAPLINE.finditer(open(f, errors='replace').read()):
                out.setdefault((int(m[3]), int(m[4])), set()).add((int(m[2]), int(m[1])))     # (TC_CAP, B left)
                WHERE.setdefault((int(m[3]), int(m[4]), int(m[2]), int(m[1])), set()).add(os.path.relpath(f, tc_rel.C))
    return out


WHERE = {}                                              # (main, EN, TC_CAP, left) -> the logs that said it


def test_tc_cap_arith():
    assert (careerworld.SEL_CAP, careerworld.SEL_ROOM_BASE) == (160, 160 * TEAM + 0x4280)
    assert (tcache.TC_FLOOR, tcache.TC_FLOOR_FP) == (159, 155), (tcache.TC_FLOOR, tcache.TC_FLOOR_FP)
    assert careerworld.B_SEL + careerworld.SEL_ROOM <= careerworld.B_STAGE
    assert careerworld.B_SEL + careerworld.SEL_ROOM <= careerworld.B_UQ                  # (43-globals a27cfec: the cache + its trailer room end below the qualifying rounds' area; the stage moved ABOVE the obj2 tail)
    assert careerworld.STAGE_SIZE == T.FIXED + careerworld.SEL_ROOM                      # the stage holds a whole file
    assert careerworld.SEL_ROOM == careerworld.SEL_ROOM_BASE + careerworld.EXT_ROOM[0]
    assert careerworld.B_STAGE >= careerworld.B_UQ                                       # and sits above every other tail consumer (patch.py asserts the tail ends below it)
    assert careerworld.SAVE_SIZE == 2 + careerworld.SEL_CAP * TEAM                       # the season-end parking
    fl = flavours()
    if not fl:
        return True, 'SKIP: no build.log with a .CAR trailer line (release dir / fixture root)'
    import fpad
    errs, msg = [], []
    for (main, en, fp, ext), where in sorted(fl.items(), key=lambda kv: (kv[0][:3], kv[0][3] is None, kv[0][3] or 0)):
        if ext is None:
            msg.append(f"main {main} + EN {en}: BX / UX (ext packs) - room not in the log, test_tc_cap_const checks its TC_CAP line")
            continue
        cap = cap_for(main, en, ext)
        left = room_for(ext) - cap * TEAM - main - en
        msg.append(f"main {main} + EN {en}{' (FP)' if fp else ''}{f' (SEL_ROOM +{ext})' if ext else ''}: TC_CAP {cap}, "
                   f"{left} B left ({len(where)} exes)")
        if left < 0 or cap < floor_for(fp):
            errs.append(f'{where[0]}: TC_CAP {cap} (main {main} + EN {en}) below TC_FLOOR {floor_for(fp)} or no room')
        if not fp:                                  # the same build with the fixture port's item: >= 155
            en_fp = en + 4 + fpad.SAVE_SIZE
            cfp = cap_for(main, en_fp, ext)
            if cfp < tcache.TC_FLOOR_FP:
                errs.append(f'{where[0]} + FP ({fpad.SAVE_SIZE} B): TC_CAP {cfp} < TC_FLOOR_FP {tcache.TC_FLOOR_FP}')
            msg[-1] += f'; + FP: TC_CAP {cfp}, {room_for(ext) - cfp * TEAM - main - en_fp} B left'
    assert not errs, '; '.join(errs)
    return True, ' | '.join(msg)


def test_tc_cap_const():
    """the TC_CAP each build logged = the formula on its blocks, >= the floor"""
    lg = logged()
    if not lg:
        return True, 'SKIP: no build.log with a TC_CAP line (a build from before team cache 1a)'
    errs = []
    exts = {}
    for (main, en, _, ext) in flavours():
        exts.setdefault((main, en), set()).add(ext)
    for (main, en), caps in lg.items():
        ex = exts.get((main, en), {0})
        if ex == {None}:                                # BX / UX: the room from the line itself (cap + left + blocks)
            ex = {c * TEAM + left + main + en - careerworld.SEL_ROOM_BASE for c, left in caps}
        if len(ex) != 1 or min(ex) < 0:
            errs.append(f'main {main} + EN {en}: SEL_ROOM growth {sorted(map(str, ex))} (one value expected)')
            continue
        ext = ex.pop()
        want = cap_for(main, en, ext)
        left = room_for(ext) - want * TEAM - main - en
        if caps != {(want, left)} or want < tcache.TC_FLOOR_FP:
            errs.append(f'main {main} + EN {en}{f" (SEL_ROOM +{ext})" if ext else ""}: logged {sorted(caps)} (TC_CAP, B left), '
                        f'formula ({want}, {left}) - from ' + ', '.join(sorted(set().union(*(WHERE.get((main, en) + c, set()) for c in caps)))))
    assert not errs, '; '.join(errs)
    return True, 'TC_CAP ' + ', '.join(f'{sorted(c)} (main {m} + EN {e})' for (m, e), c in sorted(lg.items()))


# design 1.3: (procedure, ref line of the add, where its copy-count mov is)
SITES = [('cseg_323DE', 38734, 'before'), ('cseg_3252E', 38905, 'before'), ('cseg_3283C', 39013, 'after'),
         ('cseg_32E15', 39403, 'before'), ('cseg_32E15', 39461, 'before'), ('AddTeamToBuffer', 65419, 'before')]


def test_tc_sites_asm():
    if not os.path.exists(REF):
        return True, 'SKIP: ref/swos.asm missing'
    lines = open(REF, errors='replace').read().split('\n')
    adds = [k + 1 for k, x in enumerate(lines) if re.match(r'(add|inc)\s+(word ptr )?g_numSelectedTeams\b', x)]
    assert adds == [n for _, n, _ in SITES], ('the inserts of g_numSelectedTeams', adds)
    mov = re.compile(r'mov\s+word ptr D0, (155h|341)\b')
    for proc, n, where in SITES:
        p = next(k for k in range(n - 1, 0, -1) if re.match(r'\w+ proc near', lines[k]))
        assert lines[p].split()[0] == proc, (n, lines[p][:40])
        rng = range(n, n + 4) if where == 'after' else range(n - 40, n - 1)
        assert any(mov.match(lines[k]) for k in rng), f'{proc} line {n}: no copy-count mov {where}'
        other = range(n - 6, n - 1) if where == 'after' else range(n, n + 4)
        assert not any(mov.match(lines[k]) for k in other), f'{proc} line {n}: the mov is not only {where}'
    # every other writer of the count is a reset / a fixed value (design 1.3: no check there)
    w = [(k + 1, x.split(';')[0].strip()) for k, x in enumerate(lines) if re.match(r'mov\s+(word ptr )?g_numSelectedTeams\b', x)]
    vals = sorted({x.split(',')[1].strip() for _, x in w})
    assert vals == ['0', '1', 'ax'], vals
    assert [k for k, x in w if x.endswith('ax')] == [34355], 'RestoreSelectedTeams: the one count from a parked word'
    assert sorted(k for k, x in w if x.endswith(', 1')) == [81132, 126794]
    return True, f'6 insert sites + RestoreSelectedTeams (34355) + {len(w) - 1} resets'


def test_tc_sites_exe():
    """the 6 insert sites: the game's bytes in orig/; in every tcache build (release, SWOS++) ALL 6 hooked (MC 17/11) -
    the 5 copy-count movs -> `call tc_chk_n` + 4 nops (the add kept), cseg_3283C's add -> `call tc_chk_add` + 3 nops
    (its mov 8 B after kept); an exe with some sites hooked and others not = FAIL"""
    rel, exes, spp, _ = tc_rel.release()
    orig = tc_rel.originals()
    paths = orig + exes + spp
    if not paths:
        return True, 'SKIP: no exes (orig/, c/REL42*)'
    from le import LE
    want = [-63, -63, 8, -73, -73, -70]             # the mov's distance from the add, in code order (every language)
    nhook = 0
    for p in paths:
        L = T.exe_layout(LE(p))
        s, d1, fx = T.insert_sites(L), L['d1'], L['fx']
        name = os.path.relpath(p, tc_rel.C)
        if all(d is not None for _, d in s):        # the game's form
            assert p not in exes + spp or not tcache_on(p), (name, 'a tcache build with the 6 sites unhooked')
            assert len(s) == 6 and [d for _, d in s] == want, (name, [(hex(a), d) for a, d in s])
            assert all(d1[a:a + 3] == b'\x66\x83\x05' and d1[a + d:a + d + 3] == b'\x66\xc7\x05' for a, d in s)
            continue
        assert p not in orig, (name, 'orig/ with a hooked site')
        wn = [w for w in want if w != 8]            # the 5 'n' sites: add kept, its mov hooked
        assert len(s) == 5 and all(d is None for _, d in s), (name, 'not all 6 hooked', [(hex(a), d) for a, d in s])
        movs = [a + w for (a, _), w in zip(s, wn)]
        tn = {fx.get((1, m + 1)) for m in movs}
        assert all(d1[m] == 0xE8 and d1[m + 5:m + 9] == b'\x90' * 4 for m in movs) and len(tn) == 1 and None not in tn, \
            (name, 'tc_chk_n sites', [(hex(m), d1[m:m + 9].hex()) for m in movs], tn)
        add = [j - 8 for j in range(movs[1], movs[2]) if d1[j:j + 3] == b'\x66\xc7\x05' and fx.get((1, j + 3)) == (2, L['d0'])
               and d1[j + 7:j + 9] == b'\x55\x01' and d1[j - 8] == 0xE8 and d1[j - 3:j] == b'\x90' * 3]
        assert len(add) == 1, (name, 'cseg_3283C: hooked add (call + 3 nops, its mov 8 B after) between sites 2 and 4', add)
        ta = fx.get((1, add[0] + 1))
        assert ta and ta[0] == next(iter(tn))[0] and ta != next(iter(tn)), (name, 'tc_chk_add target', ta, tn)
        nhook += 1
    return True, (f'6 sites: the game\'s bytes in {len(orig)} original exes, all 6 hooked (5 tc_chk_n + tc_chk_add) in '
                  f'{nhook} exes ({len(exes)} release + {len(spp)} SWOS++)')


def tcache_on(p):
    """the nearest build.log above the exe says the team cache is bound (`exe: team cache bound (tcache)`)"""
    d = os.path.dirname(p)
    for _ in range(3):
        log = os.path.join(d, 'build.log')
        if os.path.exists(log):
            return 'team cache bound (tcache)' in open(log, errors='replace').read()
        d = os.path.dirname(d)
    return False
