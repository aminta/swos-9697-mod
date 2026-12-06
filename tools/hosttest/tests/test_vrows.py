"""4.3 VROWS (B50-085, MC 554/558, design internal/handoff/mc-vrows-design-20261202.md V1): gplay.c's VROWS block
(between '---- 4.3 VROWS' and 'u32 GP_SCROW;'), built natively with frnd.c's fr_turns, on synthetic career
calendars and gameListArray contents.
  merge     gp_vrmerge vs a Python model and hand goldens: day 0 (installed friendly 1 at 48 + rows 48..54 -> the real
            48 wins, 50 / 52 / 54 inserted before the league's 56), between friendlies (past weeks dropped), the order
            by week, '?' rows refused (MC 558.6: the refusal is the mechanism's), no template / no slot-4 contest / no
            provider -> no rows, the 14-pair cut, the scrolled list (nothing before its first row), the strip
            (two merges = one: idempotent), every blob field (+0..+21: the template's bytes, then +1 week, +2 len 22,
            +5 games 1, +11 result 0, +12 / +14 teams, +16..+21 zero; A6 = A4 = the blob).
  provider  fr_vrows == frstep.c's plan (k = fr_first + played .. 3: week wk[k], opponent FR_ST +2+2k, home bit k of
            FR_ST +10, the friendly's short name GP_FRNM[1]); not FR_HELD (season / FR_OPEN) or no club -> none; the
            chain (GP_VRNEXT_FR) after it.
  twins     the same checks FAIL on red twins: no '?' refusal, no real-entry dedup, no strip, no past-week drop.
Host build only: the block's pointer-into-u32 spots (gameListArray words, the blob address, GP_S4P) are widened to
uintptr_t by an exact, counted substitution (the game is 32-bit; the arm64 host is not)."""
import ctypes
import os
import re
import struct
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(os.path.join(HERE, '..', '..'))
GPLAY = os.path.join(TOOLS, 'gplay.c')
NPAIR, BL, UNK = 14, 22, 0xFFFF
TWINS = {
    'no_unk': ('if (v->home == VR_UNK || v->away == VR_UNK) { bad++; continue; }', 'if (0) { bad++; continue; }'),
    'no_dedup': ('if (vr_real(S, b, n)) continue;', 'if (0 && vr_real(S, b, n)) continue;'),
    'no_strip': ('if (!vr_of(S, (const u8 *)gla[2 * i]))', 'if (1)'),
    'no_past': ('if (v->week < cur[1]) continue;', 'if (0 && v->week < cur[1]) continue;'),
    'no_frfp': ('for (u32 i = 0; i < 12; i++) h = h * 31 + st[i];', '(void)st;'),
    'no_ltf': ('if (*tl != t0 || *le != l0) { *le = l0; *tl = 0; }', '(void)t0; (void)l0;'),
    'no_inval': ('for (u32 i = 0; i < VR_NT; i++) *(u16 *)S->team[i] = VR_UNK;', ''),
    'rec_any': ('if (!vr_of(S, (const u8 *)a4)) return 0;', ''),
}
TWINS_T = ('no_ltf', 'no_inval', 'rec_any')
STUB = r'''
#include <stdint.h>
#include "frnd.c"
#include "gpsc.h"
#define GP_DATA_SECTION
#define GP_FRND 1
#define VR_PTR uintptr_t
#define VR_HOST 1
u8 VT_CALBUF[8192]; u16 VT_S4CUR;
#define GP_S4CAL (VT_CALBUF + 4)
#define GP_S4CUR VT_S4CUR
u8 *GP_S4P; u16 GP_MGR; u8 GP_SEAS; u32 GP_FRNM[2]; u8 SC_ST[SC_H + 12 * SC_NE];
uintptr_t GP_GLA[2 * 14 + 2];
#include "BLOCK"
VRow VT_ROWS[8]; u32 VT_N, VT_NEXTN;
u32 vt_prov(VRow *out, u32 room) { u32 n = VT_N < room ? VT_N : room; for (u32 i = 0; i < n; i++) out[i] = VT_ROWS[i]; return n; }
u32 vt_next(VRow *out, u32 room) { u32 n = VT_NEXTN < room ? VT_NEXTN : room;
    for (u32 i = 0; i < n; i++) out[i] = (VRow){ (u8)(90 + i), 0, 2, 0, 7, 8, 0 }; return n; }
void vt_mode(int m) {                   /* 0 none, 1 the table provider, 2 fr_vrows (+ the chain if VT_NEXTN) */
    VRS.o2 = 0;                         /* (host: base 0, the offsets = the addresses) */
    VRS.d[VD_GLA] = (uintptr_t)GP_GLA; VRS.d[VD_CAL] = (uintptr_t)GP_S4CAL; VRS.d[VD_CUR] = (uintptr_t)&VT_S4CUR;
    VRS.d[VD_S4P] = (uintptr_t)&GP_S4P; VRS.d[VD_FRST] = (uintptr_t)(SC_ST + SC_H + 12 * FR_E);
    VRS.d[VD_SEAS] = (uintptr_t)&GP_SEAS; VRS.d[VD_MGR] = (uintptr_t)&GP_MGR;
    VRS.d[VD_FRNM] = (uintptr_t)GP_FRNM - (uintptr_t)&VRS;
    VRS.frturns = (u32 (*)(const u8 *, u8 *))fr_turns;
    VRS.vrnext = VT_NEXTN ? vt_next : 0;
    VRS.pvrows = m == 1 ? vt_prov : m == 2 ? fr_vrows : 0;
}
u32 vt_vrn(void) { return VRS.vrn; }
uintptr_t vt_frst(void) { return VRS.d[VD_FRST]; }
void vt_fpz(void) { VRS.fp = 0; }
u32 vt_fr(VRow *out, u32 room) { return fr_vrows(out, room); }
uintptr_t vt_blob0(void) { return (uintptr_t)VRS.blob[0]; }
/* V1b stubs: the team cache (684 B records, the word at +0), GetTeamPointer (VT_POOL: word -> a 684 B record; a call
   loads a 'file': teamsLoaded / lastLoadedExt change), the two LoadTeamFile variables */
u8 VT_CACHE[32][684]; u16 VT_NSEL; u8 *VT_SELP = VT_CACHE[0]; u16 VT_TL = 7; u8 VT_LE = 3;
uintptr_t VT_CX[16];
u8 VT_POOL[6][684]; u16 VT_POOLW[6]; u32 VT_GTPN, VT_NOGTP;
uintptr_t vt_gtp(u32 w) {
    VT_GTPN++; VT_TL = 1; VT_LE = 9;
    if (VT_NOGTP) return 0;
    for (int i = 0; i < 6; i++) if (VT_POOLW[i] == (u16)w) return (uintptr_t)VT_POOL[i];
    return 0;
}
void vt_vrx(int on) {
    VT_CX[VR_CX_SEL] = (uintptr_t)&VT_SELP; VT_CX[VR_CX_NSEL] = (uintptr_t)&VT_NSEL;
    VT_CX[VR_CX_TL] = (uintptr_t)&VT_TL; VT_CX[VR_CX_LE] = (uintptr_t)&VT_LE;
    VRS.x[0] = on ? (uintptr_t)vt_gtp : 0; VRS.x[1] = (uintptr_t)VT_CX;
}
uintptr_t vt_rec(uintptr_t a4, u32 d0) { return gp_vrrec(a4, d0); }
uintptr_t vt_team0(void) { return (uintptr_t)VRS.team[0]; }
'''


class VRow(ctypes.Structure):
    _fields_ = [('week', ctypes.c_uint8), ('state', ctypes.c_uint8), ('owner', ctypes.c_uint8), ('pad', ctypes.c_uint8),
                ('home', ctypes.c_uint16), ('away', ctypes.c_uint16), ('name', ctypes.c_uint32)]


def block(twin=None):
    s = open(GPLAY).read()
    a = s.index('/* ---- 4.3 VROWS')
    b = s.index('\nu32 GP_SCROW;', a)
    blk = s[a:b]
    blk = blk[:blk.rindex('#endif')]    # (the GP_FRND #if opened above the block)
    if twin:
        old, new = TWINS[twin]
        assert blk.count(old) == 1, f'twin {twin}: {old!r} not found once'
        blk = blk.replace(old, new)
    return blk


_LIBS = {}


def lib(twin=None, opt='-O0'):
    key = (twin, opt)
    if key not in _LIBS:
        d = tempfile.mkdtemp(prefix='vrows')
        open(os.path.join(d, 'BLOCK'), 'w').write(block(twin))
        src = os.path.join(d, 'vt.c')
        open(src, 'w').write(STUB)
        so = os.path.join(d, 'vt.dylib')
        r = subprocess.run(['clang', '-shared', opt, '-Wall', '-Werror', '-Wno-unused-function', '-I', TOOLS, '-I', d,
                            '-o', so, src], capture_output=True, text=True)
        assert not r.returncode, r.stderr[:2000]
        L = ctypes.CDLL(so)
        L.vt_fr.restype = ctypes.c_uint32
        L.vt_blob0.restype = ctypes.c_size_t
        L.vt_frst.restype = ctypes.c_size_t
        L.fr_turns.restype = ctypes.c_uint32
        L.vt_rec.restype = ctypes.c_size_t
        L.vt_team0.restype = ctypes.c_size_t
        L.vt_rec.argtypes = (ctypes.c_size_t, ctypes.c_uint32)
        L.vt_vrn.restype = ctypes.c_uint32
        _LIBS[key] = L
    return _LIBS[key]


class Cal:
    """a career calendar: entries (slot, week, games [(home, away)]); entry = slot, week, len, 0, games (+5), games (+6),
    then +10 a 12 B game per game (teams at the game's +2 / +4 - A4 = the entry for a 1-game entry: +12 / +14).
    Count word at -4 (fr_turns / vr_tmpl)."""

    def __init__(self, entries, cur=0):
        body = b''
        self.off = []
        for slot, wk, games in entries:
            self.off.append(len(body))
            e = bytearray(10 + 12 * len(games))
            e[0], e[1] = slot, wk
            struct.pack_into('<H', e, 2, len(e))
            e[5] = e[6] = len(games)
            e[7:10] = b'\x5a\x5b\x5c'     # (template bytes the blob keeps)
            for i, (h, a) in enumerate(games):
                g = 10 + 12 * i
                e[g:g + 2] = b'\x11\x22'
                struct.pack_into('<HH', e, g + 2, h, a)
                e[g + 1 + 10 - 10] = 0x22
                e[g + 6:g + 12] = bytes([0x31 + i, 0x32, 0x33, 0x34, 0x35, 0x36])
                e[11] = 3 if slot == 4 else e[11]   # (a result byte the blob must clear)
            body += bytes(e)
        body += b'\0' * 8
        self.raw = struct.pack('<HH', len(entries), 0) + body
        self.base = None
        self.entries = entries
        self.cur = self.off[cur] if entries else 0

    def put(self, L):
        """into the lib's VT_CALBUF (gplay's GP_S4CAL: a fixed address, VRS's static initializer)"""
        buf = (ctypes.c_uint8 * 8192).in_dll(L, 'VT_CALBUF')
        ctypes.memset(buf, 0, 8192)
        ctypes.memmove(buf, self.raw, len(self.raw))
        self.base = ctypes.addressof(buf) + 4

    def addr(self, i):
        return self.base + self.off[i]


def setup(L, cal, shown, rows=(), mode=1, s4=True, next_n=0, cached=None, pool=(), gtp=True):
    """shown: entry indexes in gameListArray (A6 = A4 = the entry: one-game entries); cached: the team cache's words
    (None = every team of the calendar and the rows); pool: GetTeamPointer's (word, controls, name) records"""
    if cached is None:
        cached = sorted({t for _, _, g in cal.entries for x in g for t in x} | {t for r in rows for t in r[1:]} - {UNK})
    cache = (ctypes.c_uint8 * (32 * 684)).in_dll(L, "VT_CACHE")
    ctypes.memset(cache, 0xEE, 32 * 684)
    for i, w in enumerate(cached):
        struct.pack_into('<H', cache, 684 * i, w)
    ctypes.c_uint16.in_dll(L, 'VT_NSEL').value = len(cached)
    pl = (ctypes.c_uint8 * (6 * 684)).in_dll(L, 'VT_POOL')
    ctypes.memset(pl, 0, 6 * 684)
    for i, (w, ctl, nm) in enumerate(pool):
        rec = bytearray(range(256)) * 2 + bytes(684 - 512)
        struct.pack_into('<H', rec, 0, 0xFFFF)          # (teamFileBuffer's record can read FFFFh at +0)
        rec[4] = ctl
        rec[5:22] = nm.encode().ljust(17, b'\0')
        pl[684 * i:684 * (i + 1)] = rec
    pw = (ctypes.c_uint16 * 6).in_dll(L, 'VT_POOLW')
    for i in range(6):
        pw[i] = pool[i][0] if i < len(pool) else 0xFFFF
    ctypes.c_uint32.in_dll(L, 'VT_GTPN').value = 0
    ctypes.c_uint32.in_dll(L, 'VT_NOGTP').value = 0 if gtp else 1
    ctypes.c_uint16.in_dll(L, 'VT_TL').value = 7
    ctypes.c_uint8.in_dll(L, 'VT_LE').value = 3
    L.vt_fpz()      # (the builder rebuilt the list)
    L.vt_vrx(1)
    cal.put(L)
    ctypes.c_uint16.in_dll(L, 'VT_S4CUR').value = cal.cur
    ctypes.c_size_t.in_dll(L, 'GP_S4P').value = 0x1234 if s4 else 0
    gla = (ctypes.c_size_t * 30).in_dll(L, 'GP_GLA')
    for i in range(30):
        gla[i] = 0
    for j, i in enumerate(shown):
        gla[2 * j] = gla[2 * j + 1] = cal.addr(i)
    tab = (VRow * 8).in_dll(L, 'VT_ROWS')
    for j, r in enumerate(rows):
        tab[j] = VRow(r[0], 0, 1, 0, r[1], r[2], 0x77)
    ctypes.c_uint32.in_dll(L, 'VT_N').value = len(rows)
    ctypes.c_uint32.in_dll(L, 'VT_NEXTN').value = next_n
    L.vt_mode(mode)


def gla(L):
    g = (ctypes.c_size_t * 30).in_dll(L, 'GP_GLA')
    out = []
    for i in range(NPAIR):
        if not g[2 * i]:
            break
        out.append((g[2 * i], g[2 * i + 1]))
    return out


def view(L, cal):
    """the list as (kind, week, home, away): kind 'R' = a calendar entry, 'V' = a blob (A6 = A4 asserted)"""
    b0 = L.vt_blob0()
    res = []
    for a6, a4 in gla(L):
        blob = b0 <= a6 < b0 + 8 * BL
        if blob:
            assert a6 == a4, 'blob pair A6 != A4'
        raw = ctypes.string_at(a6, BL)
        h, a = struct.unpack_from('<HH', raw, 12)
        res.append(('V' if blob else 'R', raw[1], h, a))
    return res


def model(cal, shown, rows, s4=True, prov=True):
    """the V1 rules (design + MC 558): sorted by week (stable), '?' refused, past weeks dropped, the real entry of the
    same slot / week / teams wins, inserted after every week <= its own, nothing before a scrolled list's first row,
    14 pairs at most"""
    lst = [('R', cal.entries[i][1], *cal.entries[i][2][0], cal.entries[i][0]) for i in shown]
    tmpl = any(s == 4 and len(g) == 1 for s, _, g in cal.entries)
    if not (prov and tmpl and s4):
        return [x[:4] for x in lst]
    cur_wk = cal.entries[cal.off.index(cal.cur)][1]
    cur_first = bool(shown) and cal.off[shown[0]] == cal.cur
    for w, h, a in sorted(rows, key=lambda r: r[0]):
        if UNK in (h, a) or w < cur_wk:
            continue
        if any(x[4] == 4 and x[1] == w and x[2] == h and x[3] == a for x in lst):
            continue
        at = 0
        while at < len(lst) and lst[at][1] <= w:
            at += 1
        if at == 0 and lst and not cur_first:
            continue
        if at == len(lst) == NPAIR:
            continue
        lst.insert(at, ('V', w, h, a, 4))
        lst = lst[:NPAIR]
    return [x[:4] for x in lst]


MGR, O1, O2, O3, O4 = 300, 401, 402, 403, 404


def day0():
    """preseason, day 0: the installed friendly 1 (slot 4, 48) is the current entry; the league's MD1 56"""
    ent = [(4, 48, [(MGR, O1)])] + [(0, 56 + 4 * i, [(MGR, 500 + i)]) for i in range(4)]
    return Cal(ent, cur=0)


def check_merge(L):
    """-> (ok, msg): the merge goldens + the model on a case table"""
    c = day0()
    rows = [(48, MGR, O1), (50, O2, MGR), (52, MGR, O3), (54, MGR, O4)]
    setup(L, c, [0, 1, 2, 3, 4], rows)
    L.gp_vrmerge()
    v = view(L, c)
    want = [('R', 48, MGR, O1), ('V', 50, O2, MGR), ('V', 52, MGR, O3), ('V', 54, MGR, O4), ('R', 56, MGR, 500),
            ('R', 60, MGR, 501), ('R', 64, MGR, 502), ('R', 68, MGR, 503)]
    if v != want:
        return False, f'day 0: {v}, want {want}'
    n = L.vt_vrn()
    if n != (3 << 16 | 4 << 8 | 0):
        return False, f'day 0 GP_VRN {n:#x}, want 0x30400'
    tm = ctypes.string_at(c.addr(0), BL)
    for (a6, a4), (kind, w, h, a) in zip(gla(L), v):
        if kind != 'V':
            continue
        b = ctypes.string_at(a6, BL)
        exp = bytearray(tm)
        exp[1] = w
        struct.pack_into('<H', exp, 2, BL)
        exp[5] = 1
        exp[11] = 0
        struct.pack_into('<HH', exp, 12, h, a)
        exp[16:22] = bytes(6)
        if b != bytes(exp):
            return False, f'blob week {w}: {b.hex()}, want {bytes(exp).hex()}'
    L.gp_vrmerge()                      # (idempotent: the strip, then the same rows)
    if view(L, c) != want:
        return False, f'second merge: {view(L, c)}'
    tab = (VRow * 8).in_dll(L, 'VT_ROWS')   # (friendly 3's row gone between two draws, the list left as the last merge
    tab[2] = tab[3]                         # made it: the strip drops the old blobs)
    ctypes.c_uint32.in_dll(L, 'VT_N').value = 3
    L.vt_fpz()   # (a list change the fingerprint must see: the merge runs again)
    L.gp_vrmerge()
    w2 = [x for x in want if x[1] != 52]
    if view(L, c)[:len(w2)] != w2 or any(x[1] == 52 for x in view(L, c)):
        return False, f'rows changed between draws: {view(L, c)}, want {w2}'
    setup(L, c, [0, 1, 2, 3, 4], rows)      # (Mercato 06/12: a merge of 0 rows - no friendly arranged yet - then the
    ctypes.c_uint32.in_dll(L, 'VT_N').value = 0   #  friendlies arranged: FR_ST changes, the game rebuilds the SAME list;
    L.gp_vrmerge()                          #  the fingerprint must see the provider's input, not only the list)
    if any(x[0] == 'V' for x in view(L, c)):
        return False, f'no rows yet: {view(L, c)}'
    ctypes.c_uint32.in_dll(L, 'VT_N').value = 4
    fr = (ctypes.c_uint8 * 12).from_address(L.vt_frst())
    fr[1] ^= 0x08
    L.gp_vrmerge()
    fr[1] ^= 0x08
    if view(L, c) != want:
        return False, f'friendlies arranged after a merge of 0 rows: {view(L, c)}, want {want} (the stale fingerprint)'
    cases = []
    # (name, calendar, shown, rows, s4, mode)
    cases.append(('between friendlies: cur = friendly 2 at 50', Cal([(4, 50, [(O2, MGR)])] + day0().entries[1:], 0),
                  [0, 1, 2, 3, 4], [(50, O2, MGR), (52, MGR, O3), (54, MGR, O4)], True, 1))
    cases.append(('past weeks dropped (rows 44/46 < 48)', day0(), [0, 1, 2], [(44, MGR, 9), (46, MGR, 9), (54, MGR, O4)], True, 1))
    cases.append(('unsorted provider rows', day0(), [0, 1], [(54, MGR, O4), (50, O2, MGR), (52, MGR, O3)], True, 1))
    cases.append(("'?' refused (home / away)", day0(), [0, 1], [(50, UNK, MGR), (52, MGR, UNK), (54, MGR, O4)], True, 1))
    cases.append(('no slot-4 contest', day0(), [0, 1], [(50, O2, MGR)], False, 1))
    cases.append(('no provider', day0(), [0, 1], [(50, O2, MGR)], True, 0))
    cases.append(('no template (no slot-4 entry)', Cal([(0, 48, [(MGR, 9)]), (0, 56, [(MGR, 8)])], 0), [0, 1],
                  [(50, O2, MGR)], True, 1))
    big = Cal([(4, 48, [(MGR, O1)])] + [(0, 49 + i, [(MGR, 600 + i)]) for i in range(16)], 0)
    cases.append(('14-pair cut: inserted early, the last real pair falls off', big, list(range(14)),
                  [(50, O2, MGR), (52, MGR, O3)], True, 1))
    cases.append(('14-pair cut: a row past a full list is cut', big, list(range(14)), [(90, O2, MGR)], True, 1))
    cases.append(('scrolled list (first row 56): 50-54 not shown, 62 inside', day0(), [1, 2, 3],
                  [(50, O2, MGR), (54, MGR, O4), (62, MGR, O3)], True, 1))
    cases.append(('same week, other teams: both', day0(), [0, 1], [(48, MGR, O2)], True, 1))
    cases.append(('two equal rows: the second deduped by the first', day0(), [0, 1], [(50, O2, MGR), (50, O2, MGR)], True, 1))
    for name, cal, shown, rows, s4, mode in cases:
        setup(L, cal, shown, rows, mode=mode, s4=s4)
        L.gp_vrmerge()
        got = view(L, cal)
        want = model(cal, shown, rows, s4=s4, prov=mode == 1)
        if got != want:
            return False, f'{name}: {got}, want {want}'
        L.gp_vrmerge()
        if view(L, cal) != want:
            return False, f'{name}: not idempotent {view(L, cal)}'
        bad = L.vt_vrn() & 0xFF
        if bad != sum(UNK in r[1:] for r in rows) * (mode == 1 and s4 and name != 'no template (no slot-4 entry)'):
            return False, f'{name}: refused count {bad}'
    return True, f'day 0 golden (48 real, 50/52/54 blobs before 56, GP_VRN 0x30400, every blob byte) + {len(cases)} model cases'


def test_vrows_merge():
    for opt in ('-O0', '-Oz'):
        ok, msg = check_merge(lib(None, opt))
        if not ok:
            return False, f'{opt}: {msg}'
    for t in TWINS:
        if t in TWINS_T:
            continue
        if check_merge(lib(t))[0]:
            return False, f'red twin {t} PASSES the merge checks'
    return True, f'-O0 / -Oz: {msg}; red twins {", ".join(t for t in TWINS if t not in TWINS_T)} FAIL'


def check_teams(L):
    """V1b: the opponents not in the team cache get a 22 B record through GetTeamPointer, ltf_undo at once; filled once
    per rebuilt list; gp_vrrec hands it only for a blob row and our club"""
    c = day0()
    rows = [(48, MGR, O1), (50, O2, MGR), (52, MGR, O3), (54, MGR, O4)]
    base = [MGR, O1] + [500 + i for i in range(4)]
    pool = [(O2, 2, 'BRENTFORD'), (O3, 0, 'LILLE'), (O4, 1, 'DORTMUND')]
    setup(L, c, [0, 1, 2, 3, 4], rows, cached=base, pool=pool)
    L.gp_vrmerge()
    v = view(L, c)
    if [x[1] for x in v if x[0] == 'V'] != [50, 52, 54]:
        return False, f'uncached opponents: {v}'
    if ctypes.c_uint32.in_dll(L, 'VT_GTPN').value != 3:
        return False, f'GetTeamPointer calls {ctypes.c_uint32.in_dll(L, "VT_GTPN").value}, want 3'
    if (ctypes.c_uint16.in_dll(L, 'VT_TL').value, ctypes.c_uint8.in_dll(L, 'VT_LE').value) != (0, 3):
        return False, 'ltf_undo: teamsLoaded 0 / lastLoadedExt back'
    t0 = L.vt_team0()
    recs = {}
    for i in range(3):
        r = ctypes.string_at(t0 + 22 * i, 22)
        recs[struct.unpack_from('<H', r)[0]] = (t0 + 22 * i, r)
    for w, ctl, nm in pool:
        if w not in recs or recs[w][1][4] != ctl or recs[w][1][5:22] != nm.encode().ljust(17, b'\0'):
            return False, f'record of {w}: {recs.get(w)}'
    g = gla(L)
    blob50 = g[1][0]
    if L.vt_rec(blob50, O2) != recs[O2][0] or L.vt_rec(blob50, 0x10000 | O2) != recs[O2][0]:
        return False, 'gp_vrrec: a blob row, our club -> the record (D0 low word)'
    if L.vt_rec(blob50, MGR) or L.vt_rec(c.addr(0), O2) or L.vt_rec(blob50, 999):
        return False, 'gp_vrrec: a cached club / a real row / another club -> 0 (the game\'s call)'
    L.gp_vrmerge()                      # (the same list again: no work)
    if ctypes.c_uint32.in_dll(L, 'VT_GTPN').value != 3 or view(L, c) != v:
        return False, 'the same list again: GetTeamPointer called again / list changed'
    pool2 = [(O2, 0, 'NEWNAME'), (O3, 0, 'LILLE'), (O4, 1, 'DORTMUND')]
    setup(L, c, [0, 1, 2, 3, 4], rows, cached=base, pool=pool2)   # (rebuilt: the records again)
    L.gp_vrmerge()
    r = ctypes.string_at(L.vt_rec(gla(L)[1][0], O2) or t0, 22)
    if r[5:12] != b'NEWNAME' or ctypes.c_uint32.in_dll(L, 'VT_GTPN').value != 3:
        return False, f'rebuilt list: records not taken again ({r[5:12]})'
    cases = (('GetTeamPointer gives nothing for LILLE: 52 dropped, refused 1', pool[:1] + pool[2:], True, [50, 54], 1),
             ('no GetTeamPointer: all dropped', pool, False, [], 3),
             ('GetTeamPointer none at all', (), True, [], 3))
    for name, pl, on, want, bad in cases:
        setup(L, c, [0, 1, 2, 3, 4], rows, cached=base, pool=pl)
        L.vt_vrx(int(on))
        L.gp_vrmerge()
        got = [x[1] for x in view(L, c) if x[0] == 'V']
        b = L.vt_vrn() & 0xFF
        if got != want or b != bad:
            return False, f'{name}: rows {got} refused {b}, want {want} / {bad}'
    rows5 = rows + [(55, MGR, 405)]
    setup(L, c, [0, 1, 2, 3, 4], rows5, cached=base, pool=pool + [(405, 0, 'FOURTH')])
    L.gp_vrmerge()
    got = [x[1] for x in view(L, c) if x[0] == 'V']
    if got != [50, 52, 54] or L.vt_vrn() & 0xFF != 1:
        return False, f'a 4th uncached club (3 records): {got}'
    return True, ('3 uncached opponents -> 3 records (+4 controls, +5 name), 3 GetTeamPointer calls, ltf_undo; gp_vrrec only '
                  'blob + our club; the same list: 0 calls; rebuilt: taken again; none / no GTP / a 4th club -> dropped + refused')


def test_vrows_teams():
    for opt in ('-O0', '-Oz'):
        ok, msg = check_teams(lib(None, opt))
        if not ok:
            return False, f'{opt}: {msg}'
    for t in TWINS_T:
        if check_teams(lib(t))[0]:
            return False, f'red twin {t} PASSES the V1b checks'
    return True, f'-O0 / -Oz: {msg}; red twins {", ".join(TWINS_T)} FAIL'


def fr_plan(L, cal, st, mgr):
    """frstep.c's plan (fr_step / fr_row1): k = fr_first + played .. 3 at wk[k]"""
    out = (ctypes.c_uint8 * 4)()
    if not L.fr_turns(ctypes.c_void_p(cal.base), out):
        return []
    wk = list(out)
    k = 0
    while k < 4 and wk[k] == 0xFF:
        k += 1
    res = []
    for k in range(k + (st[1] & 7), 4):
        opp = struct.unpack_from('<H', st, 2 + 2 * k)[0]
        home = st[10] >> k & 1
        res.append((wk[k], mgr if home else opp, opp if home else mgr))
    return res


def test_vrows_provider():
    L = lib()
    seas = 3
    n_ok = 0
    sc = (ctypes.c_uint8 * 204).in_dll(L, 'SC_ST')
    frnm = (ctypes.c_uint32 * 2).in_dll(L, 'GP_FRNM')
    frnm[1] = 0x4242
    out = (VRow * 8)()
    for ent, played, flags, seas_st, mgr, nxt in (
            (day0().entries, 0, 0b0101, seas, MGR, 0),
            (day0().entries, 1, 0b0010, seas, MGR, 0),
            (day0().entries, 3, 0b1111, seas, MGR, 0),
            (day0().entries, 4, 0, seas, MGR, 0),
            ([(4, 48, [(MGR, O1)])] + [(0, 4, [(MGR, 9)])], 0, 0b1, seas, MGR, 0),   # (early league: turns < 0 dropped)
            (day0().entries, 0, 0, seas - 1, MGR, 0),     # (not this season)
            (day0().entries, 0, 0, seas, 0, 0),           # (no club)
            (day0().entries, 2, 0b1000, seas, MGR, 2)):   # (the chain after it)
        cal = Cal(ent, 0)
        st = bytearray(12)
        st[0], st[1] = seas_st, 8 | played
        struct.pack_into('<4H', st, 2, O1, O2, O3, O4)
        st[10] = flags
        base = 12 + 12 * 14
        for i in range(12):
            sc[base + i] = st[i]
        ctypes.c_uint8.in_dll(L, 'GP_SEAS').value = seas
        ctypes.c_uint16.in_dll(L, 'GP_MGR').value = mgr
        cal.put(L)
        ctypes.c_uint32.in_dll(L, 'VT_NEXTN').value = nxt
        L.vt_mode(2)
        n = L.vt_fr(out, 8)
        got = [(out[i].week, out[i].home, out[i].away) for i in range(n)]
        want = fr_plan(L, cal, st, mgr) if seas_st == seas and mgr else []
        want += [(90 + i, 7, 8) for i in range(nxt)]
        if got != want:
            return False, f'played {played} flags {flags:04b} seas {seas_st} mgr {mgr}: {got}, want {want}'
        if any(out[i].name != 0x4242 for i in range(n - nxt)) or any(out[i].owner != 1 for i in range(n - nxt)):
            return False, 'name / owner'
        n_ok += 1
    st[1] = 0                            # (not FR_OPEN)
    sc[base + 1] = 0
    ctypes.c_uint32.in_dll(L, 'VT_NEXTN').value = 0
    L.vt_mode(2)
    if L.vt_fr(out, 8) != 0:
        return False, 'FR_OPEN clear: rows'
    return True, f'{n_ok} states: fr_vrows == frstep.c plan (played 0..4, home bits, early league, other season, no club, ' \
                 'chain), FR_OPEN clear -> none, short name + owner'
