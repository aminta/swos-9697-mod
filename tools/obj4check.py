"""obj4 release-shape checker (MC 15/11, for the 4.2 rc freeze: obj1-room.md "Release order rule"). Read-only.

    python3 tools/obj4check.py c/RELxx [--allow NAME,...]     check the 8 exes of a release dir (SWOS/ + gog/)
    python3 tools/obj4check.py --grep [REF ...]               literal obj4 addresses in tools/ (worktree or git refs)
    python3 tools/obj4check.py --static [REF ...]             patch.py OBJ4_PAGES lines that floor: END page-aligned

On every exe (obj4 = the engine object; its file pages = OBJ4_PAGES of that build, read from the LE object table):
 (a) no all-zero obj4 file page: each one is listed with the bands it lies in ('no band' = a hole); a page that a
     build.log extent of that exe overlaps (a linked item's live zero state, e.g. 'engine item ST ... obj4+A..B') is
     used (MC 15/11: info, not --allow - a page with no linked thing still FAILs); an extent equal to a band's whole
     AT..END (a reservation printed in the log) does not count;
 (b) every release band that is linked (bytes in the exe or an extent in build.log) lies wholly below
     OBJ4_PAGES * 0x1000 and, if it is an obj4-map band (obj1-room.md's '## obj4 map' table), keeps its floor
     free: END - the band's used end >= FLOOR (256 B; 128 B for the bands the obj4
     map gives 128: DIFF2, SPX). The used end = max(the last non-zero byte in the band, the end of every extent
     the build's log gives inside it for that exe - 'obj4+0xA..0xB', 'obj4+0xA (N B') - so zero-filled tables that the
     log reports count as used; a band holding other bands (SLOW: NAMEFIT, TRIAL, BOX) owns up to the first of them.
     Older bands (REG, CONTI4, NAMEFIT, BOX...) get their free bytes listed as info;
 (c) a test-only band ('(test)' in its map row) and a 4.3 reservation ('(4.3)') have no byte in a release exe -
     except swreg.MKT_RELEASE (43-mktbin-rb, MC 16/11) in a build that links the market (build.log, market_linked):
     those are release bands there, (b) with the 256 B floor.
Band classes come from the obj4 map only (MC 15/11): never inferred from what a build linked.
Bands come from tools/swreg.py: every NAME_AT with a NAME_END (or NAME_SIZE), whatever the branch defines; bands named
in the obj4 map but absent from this swreg are listed as 'not in swreg' (info). --allow NAME: a zero page inside that
band is reported but not counted (an intentional zero block MC has ruled on).

--grep: hex literals 0xC000..BSS_AT on a line with an obj4 context (obj4, OBJ4, put(4 / get(4 / target(4, add_ptr(..., 4,
'4, 0x'), in tools/**/*.py / *.c / *.asm, swreg.py itself excluded; each with the swreg symbol of the same value when there
is one. Comment-only lines are listed apart (--grep-code: code lines only)."""
import os
import re
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

PAGE = 0x1000
FLOOR = 256
FLOOR_128 = {'DIFF2', 'SPX'}                        # obj1-room.md obj4 map: '>= 128 B left' (SETPIECE 256 since MC 15/11)
MAP_DEFAULT = os.path.join(os.path.dirname(TOOLS), 'internal', 'handoff', 'obj1-room.md')
# (MC 15/11: a band's class comes from the obj4 map alone - obj1-room.md, MC's file - never from what a build linked)
_MAP = {'path': MAP_DEFAULT, 'rows': None, 'temp': None}
# [TEMP-MKT MC 22/11] (MC ruling 22/11): a map row carrying this marker (COS4) lets a 4.3-line build have the zero pages
# obj4+0x26000..0x2D000 (MKT's reservations, unlinked) and that band's bytes although it is tagged (4.3). The allowance
# expires by itself: the marker still in the map once MKT is linked (bytes in an MKT band) or on a 4.3 rc build (the
# build.log's version line 'MOD 4.3... RCnn') is a FAIL (d). When MKT links, the band is a normal linked one, the marker goes.
TEMP_MKT = '[TEMP-MKT'
TEMP_MKT_PAGES = (0x26000, 0x2D000)
TEMP_MKT_BANDS = ('MKTHOOK', 'MKTLOAD', 'MKTAGE')


def read_marked(text):
    """[band] of the obj4 map rows carrying the [TEMP-MKT ...] marker (anywhere in the row)."""
    out, on = [], False
    for ln in text.splitlines():
        if ln.startswith('## '):
            on = 'obj4 map' in ln
            continue
        if on and ln.startswith('|') and TEMP_MKT in ln:
            words = re.findall(r'\b[A-Z][A-Z0-9_]+\b', ln.split('|')[1])
            if words:
                out.append(words[0])
    return out


def read_map(text, names=None):
    """[(name, class)] in the obj4 map table's order (section '## obj4 map'); class 'release' / 'test' ('(test)' in the
    band cell) / '4.3' ('(4.3)'). names: the swreg band names (a row's band = the first of its upper-case words that
    is one; else its first upper-case word)."""
    out, on = [], False
    for ln in text.splitlines():
        if ln.startswith('## '):
            on = 'obj4 map' in ln
            continue
        if not on or not ln.startswith('|') or ln.startswith('|---') or ln.lower().startswith('| band'):
            continue
        c0 = ln.split('|')[1]
        words = re.findall(r'\b[A-Z][A-Z0-9_]+\b', c0)
        if not words:
            continue
        nm = next((w for w in words if names and w in names), words[0])
        out.append((nm, 'test' if '(test)' in c0 else '4.3' if '(4.3)' in c0 else 'release'))
    return out


def set_map(path=None, text=None):
    """Use another map (a path, or its text - the host tests' synthetic maps); None, None = obj1-room.md again."""
    _MAP['path'], _MAP['rows'] = path or MAP_DEFAULT, (read_map(text) if text is not None else None)
    _MAP['temp'] = read_marked(text) if text is not None else None


def map_rows():
    if _MAP['rows'] is None:
        if not os.path.exists(_MAP['path']):
            raise SystemExit(f'obj4check: the obj4 map {_MAP["path"]} is missing (band classes come from it only)')
        _MAP['rows'] = read_map(open(_MAP['path']).read())
    return _MAP['rows']


def map_marked():
    if _MAP['temp'] is None:
        map_rows()
        _MAP['temp'] = read_marked(open(_MAP['path']).read())
    return _MAP['temp']


def temp_mkt(o4, bl, version=''):
    """-> (allowed bands, allowed page range or None, fail or None) for one exe under the [TEMP-MKT] marker."""
    marked = map_marked()
    if not marked:
        return (), None, None
    mkt = [n for n, a, e in bl if n in TEMP_MKT_BANDS and a < len(o4) and any(o4[a:min(e, len(o4))])]
    rc = re.search(r'\bMOD 4\.3\S*\s+RC\d*\b', version or '')
    if mkt or rc:
        why = f'MKT linked ({", ".join(mkt)})' if mkt else f'a 4.3 rc build ({rc.group(0)})'
        return (), None, f'(d) [TEMP-MKT] marker still in the obj4 map ({", ".join(marked)}) on {why}: remove it (MC 22/11)'
    return tuple(marked), TEMP_MKT_PAGES, None


def map_bands():
    return [n for n, c in map_rows()]


EXES = [f'{d}/{e}.EXE' for d in ('SWOS', 'gog') for e in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN')]


def bands(mod=None):
    """[(name, at, end)] sorted by address, from swreg's NAME_AT + NAME_END / NAME_SIZE pairs."""
    if mod is None:
        import swreg as mod
    g = vars(mod)
    out = []
    for k, v in g.items():
        if k.endswith('_AT') and isinstance(v, int):
            n = k[:-3]
            e = g.get(n + '_END')
            if not isinstance(e, int) and isinstance(g.get(n + '_SIZE'), int):
                e = v + g[n + '_SIZE']
            if isinstance(e, int) and e > v:
                out.append((n, v, e))
    if isinstance(g.get('REG_AT'), int) and isinstance(g.get('OBJ4_END'), int):
        out = [b for b in out if b[0] != 'REG'] + [('REG', g['REG_AT'], g['OBJ4_END'])]
    return sorted(out, key=lambda b: (b[1], b[2]))


def kind(name, linked43=()):
    """linked43: the 4.3 bands this build links as release bands (MC 16/11, 43-mktbin-rb only: swreg.MKT_RELEASE in a
    build whose log shows the market linked - market_linked)"""
    c = dict(map_rows()).get(name, 'release')        # (bands outside the map: release, as REG / SLOW / T3)
    if c == '4.3' and name in linked43:
        return 'release'
    return {'test': 'test-only', '4.3': 'unlinked (4.3)'}.get(c, 'release')


def log_extents(log_text):
    """{exe relative path: [(start, end)]} of the obj4 extents in a release build.log (a section ends at 'OK <path>')."""
    out, cur = {}, []
    rng = re.compile(r'obj4\+0x([0-9a-fA-F]+)\s*\.\.\s*(?:obj4\+)?0x([0-9a-fA-F]+)\b(?! zero)')   # ('... zero': a
    # parked band the build zero-fills, e.g. 'match speed PARKED: obj4+0xc000..0xc400 zero')
    siz = re.compile(r'obj4\+0x([0-9a-fA-F]+) \((\d+) B')
    for ln in log_text.splitlines():
        m = re.match(r'OK (.*/(SWOS|gog)/[A-Z]+\.EXE)$', ln.strip())
        if m:
            out[m.group(1).split('/')[-2] + '/' + m.group(1).split('/')[-1]] = cur
            cur = []
            continue
        for a, b in rng.findall(ln):
            cur.append((int(a, 16), int(b, 16)))
        for a, n in siz.findall(ln):
            cur.append((int(a, 16), int(a, 16) + int(n)))
    return out


ITEM = re.compile(r'engine item [A-Z0-9_]+ .*?obj4\+0x([0-9a-fA-F]+)\s*\.\.\s*(?:obj4\+)?0x([0-9a-fA-F]+)\b')


def log_items(log_text):
    """{exe relative path: {(start, end)}} of the linked engine items a build.log reports ('exe: engine item ST (...)
    obj4+A..B', patch.py) - sections as log_extents."""
    out, cur = {}, set()
    for ln in log_text.splitlines():
        m = re.match(r'OK (.*/(SWOS|gog)/[A-Z]+\.EXE)$', ln.strip())
        if m:
            out[m.group(1).split('/')[-2] + '/' + m.group(1).split('/')[-1]] = cur
            cur = set()
            continue
        for a, b in ITEM.findall(ln):
            cur.add((int(a, 16), int(b, 16)))
    return out


def market_linked(log_text):
    """A release build.log that links the CPU market (4.3): the .CAR trailer line lists its load callback mkt_loaded
    (mkthook.place, only with mkthook.on())"""
    return bool(re.search(r'after load / new:[^;]*\bmkt_loaded\b', log_text))


def release_on_linked(log_text):
    """(MC 24/11) the 4.3 bands of modver.RELEASE_ON (DBED, STARS, DBSC: default ON in the release recipe) that this
    build.log shows linked (each switch's link line): they count as release bands, as MKT_RELEASE with the market."""
    try:
        import modver
    except ImportError:
        return ()
    on = getattr(modver, 'RELEASE_ON', ())
    return tuple(modver.RELEASE_ON_BAND[v] for v in on if re.search(modver.RELEASE_ON_LOG[v], log_text))


def check_obj4(o4, bl, extents=(), allow=(), items=(), temp=((), None), linked43=()):
    """o4: obj4's file bytes; bl: bands(); extents: [(start, end)] of the log; items: the log's 'engine item' extents
    (log_items: live items, counted even when one spans a whole band, e.g. ST). -> (fails, infos, rows):
    rows = [(name, kind, at, end, used_end or None, free or None)]."""
    fails, infos, rows = [], [], []
    size = len(o4)
    for p in range(size // PAGE):
        if any(o4[p * PAGE:(p + 1) * PAGE]):
            continue
        whole = {(a, e) for n, a, e in bl}     # (MC 15/11: a log line printing a whole band's reservation is no
        live = [(x, y) for x, y in extents      #  live item - it never makes an empty band page 'used' - unless
                if x < (p + 1) * PAGE and y > p * PAGE and ((x, y) not in whole or (x, y) in items)]  # it is an item
        if live:                                # (MC 15/11: a page holding a linked item the log reports - ST's zero
            infos.append(f'zero page obj4+{p * PAGE:#x} used by a logged extent '   # live state - is used)
                         + ', '.join(f'{x:#x}..{y:#x}' for x, y in live))
            continue
        inb = [n for n, a, e in bl if a < (p + 1) * PAGE and e > p * PAGE]
        msg = f'zero page obj4+{p * PAGE:#x} ({", ".join(inb) if inb else "no band"})'
        if temp[1] and temp[1][0] <= p * PAGE <= temp[1][1]:
            infos.append(msg + ' [TEMP-MKT allowed, MC 22/11]')
        elif inb and all(n in allow for n in inb):
            infos.append(msg + ' [allowed]')
        else:
            fails.append('(a) ' + msg)
    for n, a, e0 in bl:
        k = kind(n, linked43)
        inner = [a2 for n2, a2, e2 in bl if n2 != n and a < a2 and e2 <= e0]
        e = min(inner) if inner else e0         # (a band holding others - SLOW's page 13 - owns up to the first one:
        nz = [i for i in range(a, min(e, size)) if o4[i]] if a < size else []
        ext = [y for x, y in extents if a <= x < e]
        used = None
        if nz or ext:
            used = max(([nz[-1] + 1] if nz else []) + [min(y, e) for y in ext])
        free = (e - used) if used is not None else None
        rows.append((n, k, a, e, used, free))
        if k != 'release':
            if nz and n in temp[0]:
                infos.append(f'(c) {k} band {n} {a:#x}..{e:#x}: {len(nz)} B linked [TEMP-MKT allowed, MC 22/11]')
            elif nz:
                fails.append(f'(c) {k} band {n} {a:#x}..{e:#x} has bytes in a release exe '
                             f'({len(nz)} non-zero, {nz[0]:#x}..{nz[-1]:#x})')
            continue
        if used is None:
            continue                                # (not linked in this build)
        if used > size:                         # (MC 17/11: the file ends at the highest LINKED byte, so a band's free
            fails.append(f'(b) band {n} {a:#x}..{e:#x} used to {used:#x}, past the file pages ({size:#x})')   # tail
        elif e > size:                          # past the file pages is the norm - only its used part must be inside)
            infos.append(f'(b) band {n} {a:#x}..{e:#x}: file pages end at {size:#x} (its free tail in the vsize)')
        fl = 128 if n in FLOOR_128 else FLOOR
        if free < fl and n not in map_bands():
            infos.append(f'(b) band {n} {a:#x}..{e:#x}: {free} B free (not an obj4-map band: no floor, info)')
        elif free < fl:
            fails.append(f'(b) band {n} {a:#x}..{e:#x}: {free} B free, floor {fl} B (used to {used:#x})')
    return fails, infos, rows


def check_release(rel, mod=None, allow=()):
    """-> (ok, report text) for the 8 exes of release dir rel."""
    import le
    bl = bands(mod)
    logp = os.path.join(rel, 'build.log')
    lt = open(logp, errors='replace').read() if os.path.exists(logp) else ''
    ext, its = log_extents(lt), log_items(lt)
    vm = re.search(r"main menu version line '([^']*)'", lt)
    if mod is None:
        import swreg as mod
    l43 = tuple(getattr(mod, 'MKT_RELEASE', ())) if market_linked(lt) else ()
    l43 += release_on_linked(lt)
    out, bad = [], 0
    names = {b[0] for b in bl}
    miss = [n for n in map_bands() if n not in names]
    out.append(f'obj4check {rel}: {len(bl)} bands from swreg; obj4 map bands not in this swreg: {", ".join(miss) or "none"}')
    out.append('obj4 map classes: test-only ' + (', '.join(n for n, c in map_rows() if c == 'test') or 'none')
               + '; 4.3 ' + (', '.join(n for n, c in map_rows() if c == '4.3') or 'none') + f' ({_MAP["path"]})'
               + (f'; linked as release bands (the market / RELEASE_ON in this build): {", ".join(l43)}' if l43 else ''))
    first_rows = None
    for x in EXES:
        p = os.path.join(rel, x)
        if not os.path.exists(p):
            out.append(f'{x}: missing')
            bad += 1
            continue
        L = le.LE(p)
        o4 = L.obj_bytes(4)
        tb, tp, tf = temp_mkt(o4, bl, vm.group(1) if vm else '')
        f, i, rows = check_obj4(o4, bl, ext.get(x, []), allow, its.get(x, ()), (tb, tp), l43)
        if tf:
            f = [tf] + f
        bad += bool(f)
        out.append(f'{x}: OBJ4_PAGES {L.obj(4).npages:#x} (file {len(o4):#x}), {"FAIL" if f else "OK"}'
                   + (f' - {len(f)} finding(s)' if f else '') + ('' if x in ext else ' (no build.log section)'))
        out += ['  ' + s for s in f + i]
        if first_rows is None:
            first_rows = (x, rows)
    if first_rows:
        out.append(f'bands ({first_rows[0]}; used end = last byte / log extent):')
        for n, k, a, e, u, fr in first_rows[1]:
            out.append(f'  {n:<10} {k:<15} {a:#07x}..{e:#07x} '
                       + ('not linked' if u is None else f'used to {u:#07x}, {fr} B free'))
    return bad == 0, '\n'.join(out)


GREP_CTX = re.compile(r"obj4|OBJ4|(?:put|get|target|obj_bytes)\(\s*4\b|add_ptr\([^)]*,\s*4\s*,|\b4,\s*0x")
HEX = re.compile(r'\b0x([0-9A-Fa-f]{4,5})\b')


def split_code(f, text):
    """[(lineno, code part, comment part)] of a source file: Python '#' comments and docstrings, C / asm '//' '/* */' ';'
    comments go to the comment part."""
    out, doc, cblk = [], None, False
    py = f.endswith('.py')
    for i, ln in enumerate(text.splitlines(), 1):
        code, com = ln, ''
        if py:
            if doc:
                k = ln.find(doc)
                if k < 0:
                    out.append((i, '', ln))
                    continue
                code, com, doc = ln[k + 3:], ln[:k + 3], None
            m = re.search(r'("""|\'\'\')', code)
            if m and code[:m.start()].strip() in ('', 'r', 'f') or (m and code[:m.start()].rstrip().endswith(('=', '(', ','))):
                q = m.group(1)
                rest = code[m.end():]
                if q in rest:
                    com += code[m.start():m.end() + rest.index(q) + 3]
                    code = code[:m.start()] + rest[rest.index(q) + 3:]
                else:
                    com += code[m.start():]
                    code, doc = code[:m.start()], q
            k = code.find('#')
            if k >= 0:
                code, com = code[:k], com + code[k:]
        else:
            if cblk:
                k = ln.find('*/')
                if k < 0:
                    out.append((i, '', ln))
                    continue
                code, com, cblk = ln[k + 2:], ln[:k + 2], False
            k = code.find('/*')
            if k >= 0 and '*/' not in code[k:]:
                code, com, cblk = code[:k], com + code[k:], True
            com += ' '.join(re.findall(r'/\*.*?\*/', code))
            code = re.sub(r'/\*.*?\*/', '', code)
            for c in ('//', ';') if f.endswith('.asm') else ('//',):
                k = code.find(c)
                if k >= 0:
                    code, com = code[:k], com + code[k:]
        out.append((i, code, com))
    return out


def grep_files(files, mod=None):
    """files: {name: text} -> [(file, lineno, literal, swreg symbol or '', is_comment)]: hex 0xC000..BSS_AT on a line
    with an obj4 context (the context may sit in the line's comment: 'obj4+0x...' notes)."""
    vals = {}
    if mod is None:
        import swreg as mod
    for k, v in vars(mod).items():
        if k.isupper() and isinstance(v, int):
            vals.setdefault(v, []).append(k)
    out = []
    for f, t in files.items():
        if os.path.basename(f.split(':')[-1]) in ('swreg.py', 'obj4check.py'):
            continue
        for n, code, com in split_code(f, t):
            if not GREP_CTX.search(code + com):
                continue
            for part, is_com in ((code, False), (com, True)):
                for h in HEX.findall(part):
                    v = int(h, 16)
                    if 0xC000 <= v < getattr(mod, 'BSS_AT', 0x40000):    # (MC 24/11: the band map runs to BSS_AT 0x41000)
                        out.append((f, n, '0x' + h, '/'.join(vals.get(v, [])), is_com))
    return out


ASSIGN = re.compile(r'\s*(?:[A-Z][A-Z0-9_, ]*=|#define\s)')


def grep_assign(files):
    """files: {name: text}. Page-region constants (0x80-aligned since GAMEPLAY | PRACTICE at 0x18A80, MC 15/11; 0xC000..BSS_AT) assigned at top level
    (NAME = 0x... / #define) in a module that names obj4 - a band address kept outside swreg is one of these; obj2 / obj3
    constants of such modules show up too (check by hand). -> [(file, lineno, literal, swreg symbol or '')]."""
    import swreg
    vals = {}
    for k, v in vars(swreg).items():
        if k.isupper() and isinstance(v, int):
            vals.setdefault(v, []).append(k)
    out = []
    for f, t in files.items():
        if os.path.basename(f.split(':')[-1]) in ('swreg.py', 'obj4check.py') or not re.search(r'obj4|OBJ4|text_obj=4', t):
            continue
        for i, ln in enumerate(t.splitlines(), 1):
            if ASSIGN.match(ln):
                for h in HEX.findall(re.split(r'#(?!define)|//', ln)[0]):
                    v = int(h, 16)
                    if 0xC000 <= v < swreg.BSS_AT and v % 0x80 == 0:
                        out.append((f, i, '0x' + h, '/'.join(vals.get(v, []))))
    return out


def source_files(refs=(), root=None):
    """{name: text} of tools/*.py / *.c / *.asm in the worktree (refs empty) or at each git ref ('ref:path')."""
    root = root or os.path.dirname(TOOLS)
    out = {}
    for ref in refs or [None]:
        if ref is None:
            import glob
            for p in sorted(sum((glob.glob(os.path.join(root, 'tools', '**', e), recursive=True)
                                 for e in ('*.py', '*.c', '*.asm')), [])):
                out[os.path.relpath(p, root)] = open(p, errors='replace').read()
            continue
        ls = subprocess.run(['git', '-C', root, 'ls-tree', '-r', '--name-only', ref, 'tools/'], capture_output=True,
                            text=True).stdout.split()
        for p in ls:
            if p.endswith(('.py', '.c', '.asm')):
                out[f'{ref}:{p}'] = subprocess.run(['git', '-C', root, 'show', f'{ref}:{p}'], capture_output=True,
                                                   text=True, errors='replace').stdout
    return out


def grep_source(refs=(), root=None):
    return grep_files(source_files(refs, root))


def ref_text(path, ref=None, root=None):
    """tools/<path> of the worktree, or at git ref."""
    root = root or os.path.dirname(TOOLS)
    if ref is None:
        p = os.path.join(root, 'tools', path)
        return open(p, errors='replace').read() if os.path.exists(p) else None
    r = subprocess.run(['git', '-C', root, 'show', f'{ref}:tools/{path}'], capture_output=True, text=True, errors='replace')
    return r.stdout if r.returncode == 0 else None


def swreg_ns(text):
    """swreg's constants from its source (exec'd alone: it imports nothing at module level but struct)."""
    ns = {}
    exec(compile(text, 'swreg.py', 'exec'), ns)
    return ns


BAD_STATIC = ('FLOOR', 'NOT ALIGNED', 'unresolved')


def static_pages(ref=None, root=None):
    """MC 15/11 + 24/11: every OBJ4_PAGES line of tools/patch.py is in CEILING form: (X + 0xFFF) // 0x1000,
    -(-X // 0x1000), X // 0x1000 + 1 (the page holding X), or module.page_end() // 0x1000 where page_end itself
    returns (... + 0xFFF) & ~0xFFF. A plain floor X // 0x1000 is refused even when X is page-aligned today (MC 24/11:
    SP_METER's floor was latent until STYLE moved its end off a page; 43-style). X = swreg.NAME, module.page_end() or a
    module constant, evaluated with swreg for the report. -> [(lineno, expr, value or None, status)], status
    'rounds up' / 'FLOOR' / 'NOT ALIGNED' (a floor on an unaligned X) / 'unresolved'; BAD = the last three."""
    src = ref_text('patch.py', ref, root)
    sw = swreg_ns(ref_text('swreg.py', ref, root))
    out = []
    for n, ln in enumerate(src.splitlines(), 1):
        code = ln.split('#')[0]
        if 'OBJ4_PAGES' not in code or '0x1000' not in code or '=' not in code:
            continue
        m = re.search(r'max\(\s*swe\.OBJ4_(?:PAGES|BASE)\s*,\s*(.*)\)\s*$', code.strip())
        if not m:
            continue
        e = m.group(1).strip()
        if re.search(r'\+\s*0xFFF|-\(-|//\s*0x1000\s*\+\s*1', e, re.I):
            out.append((n, e, None, 'rounds up'))
            continue
        mm = re.fullmatch(r'(.+?)\s*//\s*0x1000', e)
        x = mm.group(1).strip() if mm else None
        if x and x.startswith('(') and x.endswith(')'):
            x = x[1:-1].strip()
        val, rounded = None, False
        try:
            if x and re.fullmatch(r'swreg\.\w+', x):
                val = sw[x.split('.')[1]]
            elif x and re.fullmatch(r'\w+\.page_end\(\)', x):
                mod = x.split('.')[0]
                ms = ref_text(mod + '.py', ref, root) or ''
                fm = re.search(r'def page_end\(\):.*?return (.+?)(?:\s*#.*)?\n', ms, re.S)
                val = eval(fm.group(1), {'swreg': type('S', (), sw)}) if fm else None
                rounded = bool(fm) and bool(re.search(r'\+\s*0xFFF\)\s*&\s*~\s*0xFFF', fm.group(1), re.I))
            elif x and re.fullmatch(r'\w+\.[A-Z_][A-Z0-9_]*', x):          # (a module constant: spmeter.SPM_END)
                mod, k = x.split('.')
                ms = ref_text(mod + '.py', ref, root) or ''
                fm = re.search(r'^' + k + r'\s*=\s*([^#\n]+)', ms, re.M)
                val = eval(fm.group(1), {'swreg': type('S', (), sw)}) if fm else None
        except Exception:
            val = None
        st = ('unresolved' if val is None else 'NOT ALIGNED' if val % 0x1000 else 'rounds up' if rounded
              else 'FLOOR')
        out.append((n, e, val, st))
    return out


def main(argv):
    if argv and argv[0] in ('--grep', '--grep-code'):
        hits = grep_source(argv[1:])
        code = [h for h in hits if not h[4]]
        com = [h for h in hits if h[4]]
        print(f'obj4check --grep: {len(code)} code line hits, {len(com)} comment hits (read-only)')
        for f, n, lit, sym, _ in code:
            print(f'{f}:{n}: {lit}' + (f'  = swreg.{sym}' if sym else ''))
        asg = grep_assign(source_files(argv[1:]))
        print(f'-- page-region constants assigned in modules that name obj4 ({len(asg)}; obj2 / obj3 ones too: by hand):')
        for f, n, lit, sym in asg:
            print(f'{f}:{n}: {lit}' + (f'  = swreg.{sym}' if sym else ''))
        if argv[0] == '--grep':
            print('-- comments:')
            for f, n, lit, sym, _ in com:
                print(f'{f}:{n}: {lit}' + (f'  = swreg.{sym}' if sym else ''))
        return 0
    if argv and argv[0] == '--static':
        bad = 0
        for ref in argv[1:] or [None]:
            rows = static_pages(ref)
            print(f'obj4check --static {ref or "(worktree)"}: tools/patch.py OBJ4_PAGES lines (ceiling form only)')
            for n, e, v, st in rows:
                bad += st in BAD_STATIC
                print(f'  patch.py:{n}: {e}' + (f' = {v:#x}' if v is not None else '') + f'  {st}')
        print('obj4check --static:', 'PASS' if not bad else f'FAIL ({bad})')
        return 1 if bad else 0
    if not argv:
        print(__doc__)
        return 2
    allow = []
    if '--allow' in argv:
        allow = argv[argv.index('--allow') + 1].split(',')
    ok, rep = check_release(argv[0], allow=allow)
    print(rep)
    print('obj4check:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
