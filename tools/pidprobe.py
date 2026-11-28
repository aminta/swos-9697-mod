"""4.3 CPU market, player identity (internal/handoff/mercato-pid.md §2): a measurement probe on the real exe, registered
into swostest by register() (swostest.py: the import line only). No exe change: Python memory reads, code breakpoints
(CORE=normal) and test-only pokes of the running game.

The claim under test (§2):
1. no routine moves whole 38-byte player records within a squad: line-up swaps, sorts and training only change the
   order arrays (team header +60 place -> slot, careerTeam's currentMatchPlayers, playerPositions, the squad order
   trainingMatchSavedPlayers) and the shirt numbers (+2);
2. slots are only overwritten or reused, and only by the routines of the §2 table.

Scenario pid_probe: a World 2026-27 career at PIDPROBE_CLUB (ATALANTA: B team ATALANTA U23, 16 + 9 players) on
PIDPROBE_BUILD (default c/PIDPROBE/SWOS: the 4.1.1 release recipe of this worktree + HOSTTEST_SYMS=1). At EVERY pause
(Session.send wrapped) a snapshot:
- careerTeam's 32 records + the order arrays (header +60, currentMatchPlayers, trainingMatchSavedPlayers,
  playerPositions, shirt numbers, careerNumPlayers);
- the team cache (selTeamsPtr / g_numSelectedTeams: 684-B records, keyed by team word);
- currentTeam (the play-match menu's working copy, keyed by its word);
- the CPU squads' change list careerForeignMarketPlayers (dw team, db ordinal, db ext, the 38-B player; the last entry
  of a (team, ordinal) wins, as cseg_243BD / cseg_5353F / cseg_8C64C apply it): one virtual squad per team word.
Identity of a slot = (byte 0 nationality, bytes 3..24 name); '*ERR*' (cseg_52EA6's mark) = cleared. Between two
snapshots each squad's slot changes are classified: PERMUTATION (an identity of the squad moved to another slot of it,
gone from the old one: a whole-record move = the claim FAILS), DUPCOPY (copied to another slot, still in the old
one), OVERWRITE (an identity the squad did not have), CLEARED (empty / *ERR*); order arrays: ORDER rows (expected).
Each change is attributed to the breakpoints hit since the previous pause (the §2 table's routines + the change list's
other appliers, cseg_5353F / cseg_8C64C, and AddTrialPlayer); a change-list entry also carries the routines of the
interval that appended it ('via list').

Driven (forced, harness.md §4): line-up swaps on the squad screen (+ the tactics editor opened); B-team call-ups (SQ. B:
one match + the season); two sales (poked third-party offers, accepted: a record slot to a cached rival, an XTRA slot to
a club outside the cache); two purchases (home market poked: a cached rival's record player = the replacement path, a
cached club's XTRA player); a trial (CheckPlayersLeavingComing's `cmp D0, 25; jnb` made to fall through once: a poke
of the running code, put back at the first filler hit); a job offer (newJobOffers poked, CONSIDERA, ACCETTA at the
season end); the season played (advance: the minimal line-up fixer's swaps), CONTINUA CARRIERA, the next season saved.
Output: <run>/probe.tsv (pause, screen, team, slot, kind, old, new, routines), <run>/probe_summary.txt.
Env: PIDPROBE_BUILD, PIDPROBE_CLUB / _PATH, PIDPROBE_JOB (club name; '' = no job change), PIDPROBE_NO243=1 (no
breakpoint on cseg_243BD: GetTeamPointer's applier, called at every cache-miss load), PIDPROBE_TMO (s, default 10800).
"""
import json
import os
import re
import struct
import sys

T = None
PL = 38
REC = 684
HITMAX = int(os.environ.get('PIDPROBE_HITMAX', 12))   # hits of one breakpoint in one interval before it is suspended
DSEG = 0xBFEB6                     # IT exe: obj2 offset = the disassembly's dseg_ number - DSEG (careerTeam D710C -> 17256)

# The §2 table (mercato-pid.md): cseg labels (obj1 offset = label - 0x101AC; cseg_243BD by its pattern) and mod labels.
TABLE = {
    'cseg_56379': 'purchase', 'cseg_56615': 'replacement', 'cseg_56129': 'sale', 'cseg_52EA6': 'removal',
    'cseg_52956': 'filler', 'cseg_64B80': 'filler / trial', 'cseg_64A65': 'new-club reserves', 'cseg_52588': 'fillers',
    'cseg_5A6A1': 'job change (write-back)', 'cseg_5DB56': 'club load (career / job)',
    'AddCareerPoolPlayer': 'change list append', 'cseg_243BD': 'change list applier (load)',
    'xtra.xtra_load': 'XTRA slots 16..', 'xleft.xl_sold': 'XL on a purchase', 'xleft.xl_rm': 'XL on a removal',
    'xleft.xl_job': 'XL at a job change', 'cpurefill.cr_sold': 'CPU refill after a purchase', 'bteam.bt_add': 'B call-up',
    'bteam.bt_back': 'B return', 'ripool.ri_after': 'off-file pool identity swap',
}
EXTRA = {'cseg_5353F': 'change list applier over the cache (not in the table)',
         'cseg_8C64C': 'change list applier over the cache (not in the table)',
         'AddTrialPlayer': 'trial (falls through into cseg_64B80)'}
MODOBJ = {'xtra': 1, 'ripool': 1, 'xleft': 3, 'cpurefill': 3, 'bteam': 3}
MODHEAD = {'xtra.xtra_load': b'\x66\xc7\x05', 'xleft.xl_sold': b'\x60', 'bteam.bt_add': b'\x60\xe8', 'bteam.bt_back': b'\x60', 'cpurefill.cr_sold': b'\x60',
           'ripool.ri_after': b'\x60'}     # (first bytes: the object of each module checked on the build)


def p32(x):
    return struct.pack('<I', x)


def sites(exe, bps=True):
    """Every address the probe needs, from the build (obj1 / obj2 / obj3 offsets) and its ITALIAN.syms.json.
    bps=False: the snapshot addresses only (no breakpoints, no syms: any release build - pid_order_ops)."""
    sys.path.insert(0, os.path.join(T.ROOT, 'tools'))
    import lepatch
    import sacups
    import xtra
    from le import LE
    p = lepatch.LEPatch(os.path.join(exe, 'ITALIAN.EXE'))
    e1 = p.le.obj_bytes(1)
    o1 = LE(open(os.path.join(T.MAIN, 'orig', 'ITALIAN.EXE'), 'rb').read()).obj_bytes(1)
    _, cnp, ct, cmp, sel = xtra.sites(p)
    assert ct == 0xD710C - DSEG, f'careerTeam {ct:#x}: not the IT layout (DSEG)'
    rg = sacups.regs(o1)
    v = {'ct': ct, 'cnp': cnp, 'cmp': cmp, 'sel': sel, 'D0': rg['D7'] - 28, 'D1': rg['D7'] - 24, 'A0': rg['A0'],
         'nfm2': 0xD6E02 - DSEG, 'cfmp': 0xDBB34 - DSEG, 'ppos': 0xD8B44 - DSEG, 'cur': 0xD8638 - DSEG,
         'curnum': 0xD8B66 - DSEG, 'selp': 0xE0928 - DSEG, 'nsel': 0xE093B - DSEG}
    assert o1.count(b'\x66\xa1' + p32(v['nsel'])) > 10 and o1.count(b'\xa1' + p32(v['selp'])) > 10
    a = re.search(rb'\xc7\x05(.{4})(.{4})\x66\xa1(.{4})\x66\xa3.{4}\x66\x83\x2d.{4}\x01\x8b\x35\1.{0,40}?\xcc\xeb\xfe',
                  e1, re.S)                     # cseg_639F9's lookup (squad_order_xtra): the squad order
    v['tmsp'] = struct.unpack('<I', a.group(2))[0]
    assert struct.unpack('<I', a.group(3))[0] == cnp
    if not bps:
        v['bps'] = {}
        return v
    r = {}
    for k in TABLE.keys() | EXTRA.keys():
        if k.startswith('cseg_') and k != 'cseg_243BD':
            off = int(k[5:], 16) - 0x101AC
            assert o1[off - 1] in (0xC3, 0xFE, 0x00), f'{k}: obj1+{off:#x} not after a ret / jmp'
            r[k] = (1, off)
    m = list(re.finditer(rb'\x66\x83\x3d\x98\x01\x02\x00\x04\x0f\x85....\x66\xa1' + re.escape(p32(v['nfm2'])) +
                         rb'\x66\xa3' + re.escape(p32(rg['D7'])), o1, re.S))
    r['cseg_243BD'] = (1, next(x.start() for x in m if o1[x.start() - 1] == 0xFE))   # (the other: FillForeign...)
    match = b'\x8b\x35' + p32(rg['A0'] + 24) + b'\x8a\x46\x02'   # the three appliers: the breakpoint on their
    for k in ('cseg_243BD', 'cseg_5353F', 'cseg_8C64C'):          # 'team ids match' block (mov esi, [A6]; mov al,
        at = o1.find(match, r[k][1], r[k][1] + 0x200)               # [esi + 2]: an entry applied), not the entry:
        assert at > 0, k                                            # GetTeamPointer calls cseg_243BD at every
        r[k] = (1, at)                                              # cache-miss load (the B squad's rows each frame)
    m = [x.start() for x in re.finditer(re.escape(b'\x66\xa1' + p32(v['nfm2']) + b'\x66\xa3' + p32(rg['D7'])) +
                                        rb'\x66\xa1' + re.escape(p32(rg['D7'])) + rb'\x66\xbb\x2a\x00', o1)
         if o1[x.start() - 1] == 0xC3]
    assert len(m) == 1, m
    r['AddCareerPoolPlayer'] = (1, m[0])
    m = [x.start() for x in re.finditer(rb'\xe8....\x66\xa1' + re.escape(p32(v['D0'])) + rb'\x66\xbb\x0b\x00\x66\xf7\xe3',
                                        o1, re.S)]
    assert len(m) == 1, m
    r['AddTrialPlayer'] = (1, m[0])
    m = list(re.finditer(rb'\x66\x83\x3d' + re.escape(p32(cnp)) + rb'\x1e\x73.\xe8....\x66\x83\x3d.{4}\x19(\x73.)',
                         e1, re.S))            # CheckPlayersLeavingComing: cmp careerNumPlayers, 30; jnb; call Rand;
    assert len(m) == 1, m                       # cmp D0, 25; jnb @@no_trial_player
    v['trial'] = (m[0].start(1), m[0].group(1))
    syms = json.load(open(os.path.join(exe, 'ITALIAN.syms.json')))
    for k in TABLE:
        if '.' in k:
            mod, lab = k.split('.')
            obj = MODOBJ[mod]
            off = syms[mod][lab][1]
            head = MODHEAD.get(k)
            if head:
                got = bytes(p.get(obj, off, len(head)))
                assert got == head, f'{k}: obj{obj}+{off:#x} starts {got.hex()}, not {head.hex()}'
            r[k] = (obj, off)
    v['bps'] = r
    return v


def ident(rec):
    """(nationality, name) of a 38-B record; None = empty; ('ERR', name) = cseg_52EA6's *ERR* mark."""
    nm = bytes(rec[3:25]).split(b'\0')[0]
    if not nm:
        return None
    nm = nm.decode('latin-1')
    if nm.startswith('*ERR*'):
        return ('ERR', nm)
    return (rec[0], nm)


def show(i):
    return '-' if i is None else i[1] if i[0] == 'ERR' else f'{i[1]} ({i[0]})'


class Probe:
    def __init__(self, s, exe, bps=True):
        self.s, self.v = s, sites(exe, bps)
        self.n, self.prev, self.since, self.rows = 0, None, [], []
        self.hits, self.marks, self.lorigin = {}, [], {}
        self.events = []                       # (pause, action, team, slot, kind, old, new, routines, via)
        self.action = 'start'
        self.trial = None
        self.ordern = 0

    # ------------------------------------------------------------------ breakpoints
    def arm(self):
        r = self.s.result
        self.lins, self.off = {}, set()
        for name, (obj, off) in sorted(self.v['bps'].items()):
            if name == 'cseg_243BD' and os.environ.get('PIDPROBE_NO243'):
                continue
            lin = r.lin((obj, off))
            self.lins[name] = lin
            self.s.bp(lin, lambda rr, name=name: self.hit(rr, name))
        orig = self.s.send

        def send(keys):
            res = orig(keys)
            if res.outcome == 'dump':
                self.snap()
            return res
        self.s.send = send
        self.snap()

    def hit(self, r, name):
        try:
            d0, d1 = struct.unpack('<HH', bytes(r.obj2(self.v['D0'], 2)) + bytes(r.obj2(self.v['D1'], 2)))
        except Exception:
            d0 = d1 = -1
        self.since.append(name)
        self.hits[name] = self.hits.get(name, 0) + 1
        self.s.log.append(f'[pid] hit {name} D0 {d0:#x} D1 {d1:#x} (pause {self.n})')
        if name in ('cseg_64B80', 'AddTrialPlayer') and self.trial:
            self.trial_hit = True
        if self.since.count(name) >= HITMAX:     # (a breakpoint in a loop - an applier redrawn every frame: each hit
            self.s.bps.pop(self.lins[name], None)   # costs a pause's dump. Off until the next pause, logged)
            self.off.add(name)
            self.s.log.append(f'[pid] {name}: {HITMAX} hits in one interval, off until the next pause')

    # ------------------------------------------------------------------ snapshots
    def read(self):
        r, v = self.s.result, self.v
        ct = bytes(r.obj2(v['ct'], 1292))
        sq = {}
        cw = struct.unpack_from('<H', ct)[0]
        sq[('CT', 0)] = (cw, [ident(ct[76 + PL * i:76 + PL * (i + 1)]) for i in range(32)],
                    [ct[76 + PL * i:76 + PL * (i + 1)] for i in range(32)])
        n = struct.unpack('<H', bytes(r.obj2(v['nsel'], 2)))[0]
        ptr = struct.unpack('<I', bytes(r.obj2(v['selp'], 4)))[0]
        if 0 < n <= 200 and 0x1000 < ptr < T.MEMSIZE - n * REC:
            blob = r.read(ptr, n * REC)
            for k in range(n):
                t = blob[k * REC:(k + 1) * REC]
                w = struct.unpack_from('<H', t)[0]
                if ('C', w) not in sq:
                    sq[('C', w)] = (w, [ident(t[76 + PL * i:76 + PL * (i + 1)]) for i in range(16)],
                                    [t[76 + PL * i:76 + PL * (i + 1)] for i in range(16)])
        cur = bytes(r.obj2(v['cur'], REC))
        w = struct.unpack_from('<H', cur)[0]
        if w:
            sq[('cur', w)] = (w, [ident(cur[76 + PL * i:76 + PL * (i + 1)]) for i in range(16)],
                              [cur[76 + PL * i:76 + PL * (i + 1)] for i in range(16)])
        nl = min(struct.unpack('<H', bytes(r.obj2(v['nfm2'], 2)))[0], 352)
        lb = bytes(r.obj2(v['cfmp'], nl * 42)) if nl else b''
        lst = []
        for k in range(nl):
            e = lb[42 * k:42 * (k + 1)]
            w, o = struct.unpack_from('<HB', e)
            lst.append((w, o, ident(e[4:42])))
            key = ('L', w)
            if key not in sq:
                sq[key] = (w, {}, {})
            sq[key][1][o] = ident(e[4:42])
            sq[key][2][o] = e[4:42]
        cnp = struct.unpack('<H', bytes(r.obj2(v['cnp'], 2)))[0]
        orders = {'hdr+60': ct[60:76], 'currentMatchPlayers': bytes(r.obj2(v['cmp'], 32)),
                  'squadOrder(tmsp)': bytes(r.obj2(v['tmsp'], 32)), 'playerPositions': bytes(r.obj2(v['ppos'], 32)),
                  'shirtNumbers': bytes(ct[76 + PL * i + 2] for i in range(32)), 'careerNumPlayers': struct.pack('<H', cnp)}
        return {'sq': sq, 'list': lst, 'orders': orders, 'cnp': cnp, 'nsel': n}

    def snap(self):
        try:
            scr = self.s.screen()
            title = ' | '.join(scr.texts()[:2])[:60]
        except Exception as x:                  # (a pause without a menu: the match)
            title = f'? {x}'[:40]
        cur = self.read()
        self.n += 1
        if self.prev is not None:
            self.diff(self.prev, cur, title)
        self.prev = cur
        self.since = []
        for name in sorted(self.off):            # (the throttled breakpoints back)
            self.s.bp(self.lins[name], lambda rr, name=name: self.hit(rr, name))
        if self.off:
            self.live(f'  throttled: {sorted(self.off)}')
        self.off = set()
        k0 = getattr(self, 'logn', 0)            # (live: the session log's new lines, cut, and this pause's screen)
        self.logn = len(self.s.log)
        self.live('\n'.join(['  ' + str(x)[:160] for x in self.s.log[k0:] if not str(x).startswith('BPLIST')] +
                            [f'# {self.n} {title}']))
        if self.trial and getattr(self, 'trial_hit', False):   # the forced trial done: the jnb back
            at, b = self.trial
            self.s.poke(self.s.result.base1 + at, b)
            self.s.log.append(f'[pid] trial jnb restored at obj1+{at:#x}')
            self.trial, self.trial_hit = None, False

    def label(self, k):
        if k[0] == 'CT':
            return f'CT:{self.prev["sq"][k][0]:04x}' if self.prev else 'CT'
        return f'{k[0]}:{k[1]:04x}'

    def diff(self, a, b, title):
        routines = sorted(set(self.since))
        rs = ','.join(f'{x}x{self.since.count(x)}' if self.since.count(x) > 1 else x for x in routines)
        for k in range(len(b['list'])):        # change-list entries appended (or rewritten) in this interval
            if k >= len(a['list']) or a['list'][k] != b['list'][k]:
                self.lorigin[k] = (self.n, rs)
        where = {}                              # identity -> [(squad, slot)] before
        for key, (w, ids, _) in a['sq'].items():
            if key[0] == 'L':
                continue
            for i, x in (ids.items() if isinstance(ids, dict) else enumerate(ids)):
                if x is not None and x[0] != 'ERR':
                    where.setdefault(x, []).append((key, i))
        for key in list(b['sq']) + [k for k in a['sq'] if k[0] == 'L' and k not in b['sq']]:
            if key not in a['sq'] and key[0] != 'L':
                continue                        # (a team new in the cache: no slot history; a list team: all new)
            wa, old, rold = a['sq'].get(key) or (key[1], {}, {})
            wb, new, rnew = b['sq'].get(key) or (key[1], {}, {})
            if wa != wb:                        # (careerTeam: another club now - a job change)
                self.row(title, f'{self.label(key)}->{wb:04x}', '-', 'CLUB', f'{wa:04x}', f'{wb:04x}', rs, '')
            slots = sorted(set(old) | set(new)) if isinstance(old, dict) else range(len(new))
            pos = {}
            for i in slots:
                x = old.get(i) if isinstance(old, dict) else old[i]
                if x is not None and x[0] != 'ERR':
                    pos.setdefault(x, []).append(i)
            for i in slots:
                x = old.get(i) if isinstance(old, dict) else old[i]
                y = new.get(i) if isinstance(new, dict) else new[i]
                if x == y:
                    continue
                via = ''
                if y is None or y[0] == 'ERR':
                    kind = 'LISTDROP' if key[0] == 'L' and y is None else 'CLEARED'
                elif y in pos and any(j != i for j in pos[y]):
                    js = [j for j in pos[y] if j != i]
                    still = any((new.get(j) if isinstance(new, dict) else new[j]) == y for j in js)
                    kind = 'DUPCOPY' if still else 'PERMUTATION'
                    same = [(j, bytes(rold[j][3:]) == bytes((rnew.get(i) if isinstance(rnew, dict) else rnew[i])[3:]))
                            for j in js]
                    via = f'from slot(s) {js}, record bytes 3.. equal {same}'
                else:
                    kind = 'OVERWRITE'
                    src = [f'{self.label(q)}#{j}' for q, j in where.get(y, []) if q != key]
                    if src:
                        via = 'copy of ' + ','.join(src[:3])
                if key[0] in ('C', 'cur') and y is not None and y[0] != 'ERR':   # a change-list entry for that slot?
                    for k in range(len(b['list']) - 1, -1, -1):
                        lw, lo, li = b['list'][k]
                        if lw == key[1] and lo == i:
                            if li == y:
                                o = self.lorigin.get(k)
                                via = (via + '; ' if via else '') + f'via list #{k}' + (f' (appended at pause {o[0]} by {o[1] or "?"})' if o else ' (before the probe)')
                            break
                self.row(title, self.label(key), i, kind, show(x), show(y), rs, via)
        for nm, x in b['orders'].items():
            if a['orders'][nm] != x:
                self.ordern += 1
                self.row(title, 'CT', nm, 'ORDER', a['orders'][nm].hex(), x.hex(), rs, '')
        ka, kb = {k for k in a['sq'] if k[0] == 'C'}, {k for k in b['sq'] if k[0] == 'C'}
        if ka != kb:
            self.row(title, 'cache', '-', 'CACHE', f'{len(ka)} teams', f'{len(kb)} teams (+{len(kb - ka)} -{len(ka - kb)})',
                     rs, '')

    def row(self, title, team, slot, kind, old, new, rs, via):
        self.rows.append((self.n, self.action, title, team, slot, kind, old, new, rs, via))
        if True:                                # (live: the session log is written only at the end)
            self.live(f'{self.n}\t{self.action}\t{team}\t{slot}\t{kind}\t{old}\t{new}\t{rs}\t{via}')
        if kind in ('PERMUTATION', 'DUPCOPY'):
            self.s.log.append(f'[pid] !!! {kind} pause {self.n} {team} slot {slot}: {old} -> {new} ({via}) [{rs}]')

    def mark(self, action):
        self.action = action
        self.marks.append((self.n, action))
        self.s.log.append(f'[pid] action {action} from pause {self.n}')
        self.live(f'== {action} (pause {self.n})')

    def live(self, line):
        with open(os.path.join(self.s.run, 'pid_live.log'), 'a') as f:
            f.write(line + '\n')

    # ------------------------------------------------------------------ report
    def write(self, run):
        with open(os.path.join(run, 'probe.tsv'), 'w') as f:
            f.write('pause\taction\tscreen\tteam\tslot\tkind\told\tnew\troutines\tvia\n')
            for x in self.rows:
                f.write('\t'.join(str(c).replace('\t', ' ') for c in x) + '\n')
        slot_ev = [x for x in self.rows if x[5] in ('OVERWRITE', 'CLEARED', 'PERMUTATION', 'DUPCOPY')]
        perm = [x for x in slot_ev if x[5] in ('PERMUTATION', 'DUPCOPY')]
        intable = set(TABLE)
        bad, unattr, outside = [], [], {}
        for x in slot_ev:
            names = {q.split('x')[0] if re.search(r'x\d+$', q) else q for q in x[8].split(',') if q}
            names |= {q.split('x')[0] if re.search(r'x\d+$', q) else q
                      for m in re.finditer(r'by ([^)]*)\)', x[9]) for q in m.group(1).split(',') if q and q != '?'}
            if not names:
                unattr.append(x)
            elif not names & intable:
                bad.append(x)
                for q in names:
                    outside[q] = outside.get(q, 0) + 1
        fired = sorted(self.hits)
        never = sorted(k for k in TABLE if k not in self.hits)
        if os.environ.get('PIDPROBE_NO243'):
            never = [k for k in never if k != 'cseg_243BD']
        per = {}
        for x in slot_ev:
            per.setdefault(x[1], {}).setdefault((x[3].split(':')[0], x[5]), 0)
            per[x[1]][(x[3].split(':')[0], x[5])] += 1
        lines = [f'pauses {self.n}; slot events {len(slot_ev)}; order-array changes {self.ordern}',
                 f'NO WHOLE-RECORD MOVES: {"PASS" if not perm else "FAIL"} ({len(perm)} PERMUTATION / DUPCOPY)',
                 f'EVERY SLOT WRITE IN THE TABLE: {"PASS" if not bad and not unattr else "FAIL"} '
                 f'({len(bad)} outside the table, {len(unattr)} with no routine hit)',
                 'routines hit: ' + ', '.join(f'{k} {self.hits[k]}' for k in fired),
                 'table routines never hit (not exercised): ' + (', '.join(never) or '-'),
                 'routines outside the table that wrote: ' + (', '.join(f'{k} ({v})' for k, v in sorted(outside.items())) or '-'),
                 'actions (from pause): ' + ', '.join(f'{a}@{n}' for n, a in self.marks)]
        for act, d in per.items():
            lines.append(f'  {act}: ' + ', '.join(f'{t} {k} {c}' for (t, k), c in sorted(d.items())))
        for x in perm[:20]:
            lines.append('  PERM ' + ' | '.join(str(c) for c in x))
        for x in (bad + unattr)[:30]:
            lines.append('  OUT ' + ' | '.join(str(c) for c in x))
        open(os.path.join(run, 'probe_summary.txt'), 'w').write('\n'.join(lines) + '\n')
        return not perm, not bad and not unattr, lines


# ---------------------------------------------------------------------- driving

def to_menu(s):
    for _ in range(10):
        if 'PROSS. PARTITA' in s.screen().texts() or ('TRASFERIMENTI' in s.screen().texts() and
                                                       'PARTITA' in s.screen().texts()):
            return True
        T.press(s, s.screen(), 'CONTINUA', 3) or T.press(s, s.screen(), 'ESCI', 3) or s.send('fire dump:2')
    return False


def swaps(s, P, info):
    P.mark('lineup swaps')
    if not T.sq_open(s):
        info.append(f'swaps: no squad screen {s.screen()}')
        return
    def rows():                                 # (the squad rows by y: row_entries' widths, else SquadAfterDrawCommon's)
        scr = s.screen()
        q = T.row_entries(scr)
        if len(q) < 16:
            q = sorted(T.sq_rows(s), key=lambda i: scr.geom[i][1])
        return q
    q = rows()
    s.log.append(f'[pid] squad rows {len(q)}: ' + ' '.join(f'{i}:{s.screen().geom[i]}' for i in q[:3]))
    done = []
    for a, b in ((2, 7), (4, 12), (0, 11), (9, 14)):
        if b < len(q) and T.swap_rows(s, rows(), a, b):
            done.append((a + 1, b + 1))
    info.append(f'swaps (rows) {done} of {len(q)} rows')
    P.mark('tactics editor')
    if T.press(s, s.screen(), 'MOD. TATTICA', 3) is not None:
        s.send('fire dump:3')                   # (the choose-tactics list: the first tactic)
        q = rows()
        if len(q) > 7 and T.swap_rows(s, q, 1, 6):
            info.append('tactics editor: rows 2 <-> 7')
        for _ in range(4):
            if 'MOD. TATTICA' in s.screen().texts():
                break
            T.press(s, s.screen(), 'ESCI', 3) or s.send('escape dump:2')
    for _ in range(4):
        if 'SQ. B' in s.screen().texts():
            break
        if T.press(s, s.screen(), 'SQUADRA', 2) is None:
            break


def bcall(s, P, info):
    """SQ. B on the squad screen (bteam_ui's flow): row 1 for one match, then row 3 for the season."""
    for kind, down in (('SOLO PROSSIMA PARTITA', 0), ('PER LA STAGIONE', 2)):
        P.mark(f'B call-up {kind}')
        if 'SQ. B' not in s.screen().texts() and not T.sq_open(s):
            info.append(f'B: no squad screen {s.screen()}')
            return
        if T.press(s, s.screen(), 'SQ. B', 3) is None:
            info.append(f'B: SQ. B not reachable {s.screen()}')
            return
        for _ in range(down):
            s.send('down dump:0.5')
        s.send('fire dump:3')
        scr = s.screen()
        if scr.find(kind, exact=True) is None:
            info.append(f'B {kind}: no call-up page {scr}'[:200])
            T.press(s, scr, 'ESCI', 3)
            continue
        T.press(s, scr, kind, 2)
        info.append(f'B {kind}: {[t for t in s.screen().texts() if "CONVOCAT" in t or "NON" in t][:2]}')
        T.press(s, s.screen(), 'ESCI', 3)


def sale(s, P, v, buyer, slot, info, tag):
    """xfersweep's way: a third-party offer poked into the offer table, TRASFERIMENTI > VISUAL. OFFERTE > ACCETTA."""
    P.mark(f'sale {tag}')
    to_menu(s)
    from le import LE
    le = LE(open(os.path.join(P.exe, 'ITALIAN.EXE'), 'rb').read())
    d1 = le.obj_bytes(1)
    t1 = {f[1]: f[4] for f in le.fixups() if f[0] == 1 and f[3] == 2}
    m = re.search(rb'\xc6\x46\x0d\x00\x66\x83\x05(.{4})\x01', d1, re.S)
    nof = t1[m.start(1)]
    c = list(re.finditer(rb'\xc7\x05(.{4})(.{4})\xa1.{4}\x01\x05\1', d1[m.start() - 600:m.start()], re.S))
    rec = t1[m.start() - 600 + c[-1].start(2)]
    nm = ident(bytes(s.result.obj2(v['ct'] + 76 + PL * slot, PL)))
    s.poke(s.result.base2 + rec, struct.pack('<HBBBBHHHBB', buyer, slot, 0xFF, 0xFF, 0xFF, 1300, 0, 0, 10, 0))
    s.poke(s.result.base2 + nof, struct.pack('<H', 1))
    s.send('dump:0.5')
    for st in ('TRASFERIMENTI', 'VISUAL. OFFERTE', 2):
        T.walk(s, st, 3)
    sc = s.screen()
    i = sc.find('ACCETTA OFFERTA', exact=True)
    if i is None:
        info.append(f'sale {tag}: no ACCETTA OFFERTA {sc}'[:200])
    else:
        for k in (sc.path(i) or []):
            s.send(k + ' dump:0.5')
        s.send('fire dump:4')
    to_menu(s)
    cnp = struct.unpack('<H', bytes(s.result.obj2(v['cnp'], 2)))[0]
    info.append(f'sale {tag}: slot {slot} {show(nm)} to {buyer:#06x}, squad now {cnp}')


def purchase(s, P, v, seller, idx, info, tag):
    """The home market poked with (seller, idx), the bank poked to 500 M, xtra_buy_first (raise until accepted)."""
    P.mark(f'purchase {tag}')
    to_menu(s)
    sys.path.insert(0, os.path.join(T.ROOT, 'tools'))
    import finance
    import lepatch
    nbo = finance.find(lepatch.LEPatch(os.path.join(T.MAIN, 'orig', 'ITALIAN.EXE')))['NEWBAL'][1]
    s.poke(s.result.base2 + nbo, struct.pack('<i', 500000000))
    nh, hm = T.home_market_sites()
    s.poke(s.result.base2 + hm, struct.pack('<HBB', seller, idx, 0))
    s.poke(s.result.base2 + nh, struct.pack('<H', 1))
    n0 = struct.unpack('<H', bytes(s.result.obj2(v['cnp'], 2)))[0]
    try:
        ans = T.xtra_buy_first(s)
    except Exception as x:
        ans = [f'error {x}']
    to_menu(s)
    n1 = struct.unpack('<H', bytes(s.result.obj2(v['cnp'], 2)))[0]
    info.append(f'purchase {tag}: ({seller:#06x}, {idx}) squad {n0} -> {n1}; {[t for t in ans if "LIETO" in t or "OFFERT" in t][:1]}')


def job_offer(s, P, exe, jword, info):
    """newJobOffers poked (xleft_job's way), VISUAL. COMPETIZ. + ESCI (CheckJobOffers), OFFERTE LAVORO > CONSIDERA."""
    P.mark('job offer (CONSIDERA)')
    to_menu(s)
    num, offers = T.job_offer_sites(exe)
    s.poke(s.result.base2 + offers, struct.pack('<H', jword) + b'\xff' + bytes(17) + struct.pack('<I', 500000) + bytes(2))
    s.poke(s.result.base2 + num, struct.pack('<H', 1))
    T.walk(s, s.screen().find('VISUAL. COMPETIZ.', exact=True), 3)
    T.press(s, s.screen(), 'ESCI', 3)
    to_menu(s)
    i = next((e[0] for e in s.screen().entries if e[1] and 'LAVORO' in e[1] and not e[2] and not e[3]), None)
    if i is None:
        info.append(f'job: no OFFERTE LAVORO {s.screen().texts()[:12]}')
        return False
    T.walk(s, i, 3)
    letter = s.screen()
    if letter.find('CONSIDERA', exact=True) is None:
        rows = [j for j, g in enumerate(letter.geom) if g[0] == 8 and g[2] == 304 and not letter.entries[j][2]
                and not letter.entries[j][3]]
        if rows:
            T.walk(s, rows[0], 3)
    ok = T.press(s, s.screen(), 'CONSIDERA', 3) is not None
    to_menu(s)
    info.append(f'job offer {jword:#06x}: CONSIDERA {ok}')
    return ok


def accept_job(s, P, club, info):
    """Season-end menu: OFFERTE LAVORO > the club's row > ACCETTA (xleft_job_next's way)."""
    P.mark('job accepted (season end)')
    if T.press(s, s.screen(), 'OFFERTE LAVORO', 3) is None:
        info.append(f'job: season end without OFFERTE LAVORO {s.screen().texts()[:12]}')
        return
    scr = s.screen()
    row = next((e[0] for e in scr.entries if e[1] and club in e[1] and not e[2] and not e[3]), None)
    rows = [j for j, g in enumerate(scr.geom) if g[0] == 8 and g[2] == 304 and not scr.entries[j][2]
            and not scr.entries[j][3]]
    if row is None and not rows:
        info.append(f'job: no offer of {club} {scr.texts()[:10]}')
        T.press(s, scr, 'ESCI', 3)
        return
    tgt = next((j for j in rows if row is not None and abs(scr.geom[j][1] - scr.geom[row][1]) <= 4), rows[-1] if rows else row)
    T.walk(s, tgt, 3)
    ok = T.press(s, s.screen(), 'ACCETTA', 3) is not None
    info.append(f'job {club}: ACCETTA {ok}')


def probe_run(tag):
    exe = os.environ.get('PIDPROBE_BUILD') or os.path.join(T.MAIN, 'c', 'PIDPROBE', 'SWOS')
    if not os.path.exists(os.path.join(exe, 'ITALIAN.syms.json')):
        return False, f'{exe}: no ITALIAN.syms.json (a HOSTTEST_SYMS=1 build)'
    os.environ['CORE'] = 'normal'               # (code breakpoints)
    me = os.environ.get('PIDPROBE_CLUB', 'ATALANTA')
    path = os.environ.get('PIDPROBE_PATH', f'CARRIERA,SCEGLI SQUADRA,CARR. STORICHE,MONDO 2026-27,EUROPA,ITALIA,SERIE A,{me}').split(',')
    job = os.environ.get('PIDPROBE_JOB', 'INTER')
    info, errs = [], []
    v0 = T.bteam_vars(exe)
    with T.Session(tag, exe, {}, 'dump:2', int(os.environ.get('PIDPROBE_TMO', 10800))) as s:
        s.wait()
        P = Probe(s, exe)
        P.exe = exe
        P.arm()
        P.mark('new career')
        if not T.pick_career(s, path):
            return False, 'new career: ' + str(s.screen().texts()[:8])
        s.send('fire dump:3')
        to_menu(s)
        v = P.v
        r = s.result
        selw = struct.unpack('<H', bytes(r.obj2(v['sel'], 2)))[0]
        cache = [k[1] for k in P.prev['sq'] if k[0] == 'C']
        info.append(f'{me} {selw:#06x}, squad {P.prev["cnp"]}, cache {len(cache)} teams, B {v0["rows"].get(selw, ("?",))[0]}')
        rivals = [w for w in cache if (w & 0xFF) == (selw & 0xFF) and w != selw]
        jb = T.xtra_club_block(exe, job) if job else None
        jword = jb[0] if jb else None
        rivals = [w for w in rivals if w != jword]
        outside = None
        for c in ('CELLE VARAZZE', 'HAMRUN SPARTANS', 'AUCKLAND CITY', 'ST. MIRREN'):
            b = T.xtra_club_block(exe, c)
            if b and b[0] not in cache:
                outside = b[0]
                break
        info.append(f'rivals {[hex(w) for w in rivals[:4]]}, outside buyer {outside and hex(outside)}, job {job} {jword and hex(jword)}')
        swaps(s, P, info)
        bcall(s, P, info)
        to_menu(s)
        order = list(bytes(s.result.obj2(v['tmsp'], 32)))[:struct.unpack('<H', bytes(s.result.obj2(v['cnp'], 2)))[0]]
        if len(rivals) >= 3:
            sale(s, P, v, rivals[0], 9, info, 'record slot 9 -> cached rival')
            if outside is not None:
                xs = next((k for k in order if 16 <= k < 25), 18)
                sale(s, P, v, outside, xs, info, f'XTRA slot {xs} -> club outside the cache')
            purchase(s, P, v, rivals[1], 4, info, 'cached rival record player (idx 4)')
            xb = None                            # a cached club with an XTRA block: its first extra (idx 16)
            for w in rivals[2:]:
                f, o = w & 0xFF, w >> 8
                xf = os.path.join(exe, 'DATA', 'XTW5.%03d' % f)
                if os.path.exists(xf):
                    sys.path.insert(0, os.path.join(T.ROOT, 'tools'))
                    import xtra
                    if any(x[3] for x in xtra.read(open(xf, 'rb').read()).get(o, [])):
                        xb = w
                        break
            if xb is not None:
                purchase(s, P, v, xb, 16, info, f'XTRA player (idx 16) of {xb:#06x}')
        else:
            errs.append(f'too few cached rivals {rivals}')
        P.mark('trial forced (next match day)')
        at, b = v['trial']
        s.poke(s.result.base1 + at, b'\x90\x90')
        P.trial = (at, b)
        if jword:
            job_offer(s, P, exe, jword, info)
        P.mark('season 1')
        s.poke(s.result.base2 + T.nosack_off(os.path.join(exe, 'ITALIAN.EXE')), b'\x01\x00')
        ok, msg = T.advance(s, T.season_over, 2500)
        info.append(f'season: {msg}')
        if not ok:
            errs.append(f'season: {msg}')
        else:
            P.mark('season end')
            for _ in range(8):
                if s.screen().find('FINISCI STAGIONE', exact=True) is not None:
                    T.press(s, s.screen(), 'FINISCI STAGIONE', wait=3)
                texts = s.screen().texts()
                if not ('MOD. TATTICA' in texts and 'AVVERSARI' in texts):
                    break
                T.advance(s, lambda scr: T.season_over(scr) and 'MOD. TATTICA' not in scr.texts(), 200)
            for _ in range(3):
                if s.screen().find('CONTINUA', exact=True) is None or s.screen().find('OFFERTE LAVORO') is not None:
                    break
                T.press(s, s.screen(), 'CONTINUA')
            if jword:
                accept_job(s, P, job, info)
            P.mark('CONTINUA CARRIERA -> season 2')
            nxt = T.next_season_save(s, 'PIDN')
            info.append(f'next season: {nxt}')
            if not str(nxt).endswith('.CAR'):
                errs.append(f'next season: {nxt}')
            elif s.result.outcome == 'dump':
                P.mark('season 2, first match day')
                s.send('dump:1')
                T.walk(s, 'CONTINUA CARRIERA', 3) if s.screen().find('CONTINUA CARRIERA', exact=True) is not None else None
                to_menu(s)
                T.advance(s, lambda scr: getattr(P, 'n', 0) and 'RISULTATO' in ' '.join(scr.texts()), 80)
        info.append(f'trial forced: {"done" if P.trial is None else "NOT hit"}')
        run = s.run
    good1, good2, lines = P.write(run)
    s.log.append('\n'.join(lines))
    open(os.path.join(run, 'session.log'), 'a').write('\n'.join(lines) + '\n')
    return (good1 and not errs), '; '.join(errs + lines[:6] + info)


def order_ops():
    """backlog-43 row 18 (4.3 gate, MC 13/11; mercato-pid.md §2 'not exercised' on 13/11): the tactics editor, the
    squad screens' bench window + a swap past row 11, and the match (the game's own line-up / substitution reorder -
    there is no sort control on these screens) move only the order arrays, never whole 38-byte records. bench_world
    (BENCH_SQUAD=2: SQUADRA window + swap row 17 at window 5 <-> row 11, the pre-match screen the same, the tactics
    editor the same, the first match played) on PIDORDER_BUILD (default the suite's release dir), with a Probe without
    breakpoints (any release build) snapshotting careerTeam, the team cache, currentTeam and the change list at every
    pause. PASS = bench_world PASS + 0 PERMUTATION / DUPCOPY + an order-array change in each of the three screens.
    PIDORDER_RED=1 (the red twin): two careerTeam records swapped by a poke after the SQUADRA screen -> PERMUTATION."""
    exe = os.environ.get('PIDORDER_BUILD') or T.foreign_exe()
    if not exe:
        return True, 'SKIP: no release SWOS dir (PIDORDER_BUILD, or SWOSTEST_BUILD / W8485_BUILD)'
    exe = T.ui_dir(exe)
    hold = {}
    Base = T.Session

    class PS(Base):                             # (bench_world's own Session, with the probe on every dump)
        def __enter__(self):
            s = Base.__enter__(self)
            hold['P'] = Probe(s, exe, bps=False)
            hold['s'] = s
            return s

        def _tick(self, res):
            P = hold.get('P')
            if P is not None and res.outcome == 'dump':
                try:
                    P.snap()
                except Exception as x:          # (a dump without the game's memory up: before the menu)
                    self.log.append(f'[pid] snap skipped: {x}')
            return res

        def wait(self):
            return self._tick(Base.wait(self))

        def send(self, keys):
            return self._tick(Base.send(self, keys))
    orig_bs, orig_bt = T.bench_squad, T.bench_tactics
    seen = {}

    def bs(s, scr, *a, tag='squad', **k):
        P = hold['P']
        P.mark(f'{tag} window + swap past row 11')
        n0 = P.ordern
        out = orig_bs(s, scr, *a, tag=tag, **k)
        seen[tag] = P.ordern - n0
        if tag == 'squadra' and os.environ.get('PIDORDER_RED'):   # (red twin: a whole-record move, by hand)
            r = s.result
            ct = P.v['ct'] + 76
            a3, a5 = bytes(r.obj2(ct + 3 * PL, PL)), bytes(r.obj2(ct + 5 * PL, PL))
            s.poke(r.base2 + ct + 3 * PL, a5)
            s.poke(r.base2 + ct + 5 * PL, a3)
            s.log.append('[pid] RED: careerTeam slots 3 <-> 5 swapped by a poke')
        P.mark('after ' + tag)
        return out
    T.bench_squad = bs
    keep = {x: os.environ.get(x) for x in ('BENCH_BUILD', 'BENCH_SQUAD')}
    os.environ.update(BENCH_BUILD=exe, BENCH_SQUAD='2')
    T.Session = PS
    try:
        ok, msg = T.bench_world()
    finally:
        T.Session, T.bench_squad, T.bench_tactics = Base, orig_bs, orig_bt
        for x, y in keep.items():
            if y is None:
                os.environ.pop(x, None)
            else:
                os.environ[x] = y
    P = hold.get('P')
    if P is None:
        return False, f'no probe (no session): {msg}'
    good1, _, lines = P.write(P.s.run)
    errs = []
    if not good1:
        errs.append('WHOLE-RECORD MOVE: ' + lines[1] + ' ' + ' / '.join(x for x in lines if x.startswith('  PERM'))[:300])
    for tag in ('squadra', 'squad', 'tactics'):
        if not seen.get(tag):
            errs.append(f'{tag}: no order-array change seen ({seen.get(tag, "not reached")})')
    played = 'squad screen: GIOCA PARTITA' in msg or 'kick-off named:used' in msg
    if not played:
        errs.append('the match was not played: ' + msg[:300])
    other = [] if ok else ['bench_world\'s own checks (not this gate: bench_world / its owners): ' + msg[:300]]
    return not errs, '; '.join(errs + [f'order changes per screen {seen}', lines[0], lines[1]] + other)


def register(mod):
    global T
    T = mod
    sc = mod.scenario

    @sc
    def pid_probe():
        """4.3 pid (mercato-pid.md §2): a World 2026-27 career season at ATALANTA (PIDPROBE_BUILD, CORE=normal, the
        §2 table's routines as breakpoints): line-up swaps, tactics, B-team call-ups (one match + season), 2 sales, 2
        purchases, a forced trial, a job change, the season end; every pause's careerTeam / team cache / change list
        diffed per slot (probe.tsv). PASS = no whole-record move (PERMUTATION / DUPCOPY); the summary lists slot writes
        outside the table and the table's routines never hit"""
        return probe_run('pid_probe')

    @sc
    @mod.probe.red_twin(env={'PIDORDER_RED': '1'}, why='two careerTeam records swapped by a poke = a whole-record move',
                        expect=r'WHOLE-RECORD MOVE')
    def pid_order_ops():
        """backlog-43 row 18 (4.3 gate): tactics editor, bench window + swaps past row 11 on the squad screens and the
        match move only the order arrays (pidprobe classifier, no breakpoints, release build); red twin = a poked
        record swap"""
        return order_ops()
