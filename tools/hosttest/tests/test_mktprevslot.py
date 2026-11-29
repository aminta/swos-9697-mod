"""4.3 R, the Gueye fix (MC + Regia 29/11, scope v2): mktload.c mkt_prevslot_in remaps a 4.2 .CAR's CPU squads'
change list (careerForeignMarketPlayers, 42-B entries) through DATA\\PREVSLOT.W5 (cpumarket/prevslot.py) at load,
on sm_run_blob's Unicorn host (the loader image as the exe links it, DOS + DPMI stand-ins).

- test_prevslot_tally: Tally's VILLARREAL entries (BARI.CAR: places 7 BUCHANAN, 13 VANDEPUTTE, 9 MORENO, 9 BRUNORI on
  4.2's slots) over a PREVSLOT built from the 4.2 / 4.3 Villarreal records: 7 -> 7, 9 -> 2 (MIKAUTADZE's 4.3 slot),
  13 dropped (SALIBA left: place FF); an entry of an unlisted club untouched; a place >= 16 (xleft's) untouched;
  a club gone: FF; a moved club (file 190's shift): its new team word. mkt_ps_log = remapped / dropped / unlisted;
  MKT0.ageing bit 7 set; the DPMI block freed. Matches prevslot.remap (the oracle).
- test_prevslot_once: bit 7 already set, or on != 0 (a 4.3 career): rc 5; another world (a non-W5 .CAR without MKT0:
  on 0, bit 7 clear): rc 4 (MC 29/11). Nothing changed, no file read.
- test_prevslot_badfile: no PREVSLOT.W5 / a wrong FNV / a short file: nothing changed, rc 2, bit 7 clear (a later load
  with the file remaps), the block freed. No DPMI memory: rc 1.
- test_prevslot_empty: no entries: bit 7 set, no file read.
- the dup draw (MC 29/11 (b), in test_prevslot_tally): entry BUCHANAN remapped to place 7 while BUCHANAN is a real
  player of the club in this data -> a POOL05.DAT player of the leaving player's class, not in the record, not in
  careerTeam; the same on a second load; no such class left: any class. Red twin: no POOL05.DAT -> BUCHANAN kept, rc 3.
Red twin (test_prevslot_tally's): without the remap the 4.2 places overwrite 4.3's slot 9 / 13 players (asserted on
the entries as they were)."""
import os
import pathlib
import struct
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
import prevslot as P  # noqa: E402
import sm_run_blob as B  # noqa: E402

ROOTS = ['mkt_prevslot_in', 'mkt_ps_log', 'mkt_item']
LIST = 0x00300000                                       # (the change list's stand-in, in DATA_AT's free tail)
CT = 0x00310000                                         # (careerTeam's stand-in)
_IMG = []
VILLA = 0x0267                                          # TMW5.103 club 2
OLD42 = ['LUIZ JUNIOR', 'SANTIAGO MOURINO', 'CARLOS ROMERO', 'RENATO VEIGA', 'PAU NAVARRO', 'ILIAS AKHOMACH',
         'ALBERTO MOLEIRO', 'PAPE GUEYE', 'CARLOS MACIA', 'GEORGES MIKAUTADZE', 'TANI OLUWASEYI', 'PETER GULACSI',
         'LOGAN COSTA', 'NATHAN SALIBA', 'AYOZE PEREZ', 'ALEX FREEMAN']
NEW43 = ['PETER GULACSI', 'AYOZE PEREZ', 'GEORGES MIKAUTADZE', 'RENATO VEIGA', 'SANTIAGO MOURINO', 'ALEX FREEMAN',
         'PAU NAVARRO', 'PAPE GUEYE', 'ALBERTO MOLEIRO', 'SANTI COMESANA', 'TAJON BUCHANAN', 'SERGI CARDONA',
         'TANI OLUWASEYI', 'LUIZ JUNIOR', 'CARLOS MACIA', 'LOGAN COSTA']


def _pl(name, nat=1, cls=2):
    p = bytearray(38)
    p[0] = nat
    p[3:3 + len(name)] = name.encode()
    p[26] = (0, 2, 5, 7)[cls] << 5             # (position bits 5-7: keeper 0, defender 1-3, midfielder 4-6, forward 7)
    return bytes(p)


def _rec(word, club, names):
    r = bytearray(684)
    struct.pack_into('<H', r, 0, word)
    r[5:5 + len(club)] = club.encode()
    for j, n in enumerate(names):
        r[76 + 38 * j:76 + 38 * j + 38] = _pl(n)
    return bytes(r)


def _pool(players):
    """POOL05.DAT: 58-B records (u16 team, u8 ordinal, 17-B team name, the 38-B player)"""
    return b''.join(struct.pack('<HB', 0x00BE, k) + b'POOL'.ljust(17, b'\0') + p for k, p in enumerate(players))


def _data(tmp, recs):
    """TMW5.nnn files from {(file, ordinal): (club, names)} in dir tmp"""
    os.makedirs(tmp, exist_ok=True)
    files = {}
    for (f, o), (club, names) in sorted(recs.items()):
        files.setdefault(f, []).append(_rec(o << 8 | f, club, names))
    for f, rs in files.items():
        open(os.path.join(tmp, f'TMW5.{f}'), 'wb').write(struct.pack('>H', len(rs)) + b''.join(rs))


def _table():
    tmp_path = pathlib.Path(tempfile.mkdtemp(prefix='prevslot'))
    other = ['P%02d' % j for j in range(16)]
    prev = {(103, 0): ('ELCHE', other), (103, 1): ('GONE FC', other), (103, 2): ('VILLARREAL', OLD42),
            (190, 0): ('POOL A', other), (190, 1): ('POOL B', other[::-1])}
    cur = {(103, 0): ('ELCHE', other), (103, 1): ('NEW FC', other), (103, 2): ('VILLARREAL', NEW43),
           (190, 0): ('POOL NEW', other), (190, 1): ('POOL A', other), (190, 2): ('POOL B', other[::-1])}
    _data(str(tmp_path / 'prev'), prev)
    _data(str(tmp_path / 'cur'), cur)
    ps, rep = P.build(str(tmp_path / 'prev'), str(tmp_path / 'cur'))
    files = {'PREVSLOT.W5': ps}
    for f in os.listdir(tmp_path / 'cur'):
        files[f] = open(tmp_path / 'cur' / f, 'rb').read()
    return ps, rep, files


class _H:
    def __init__(self, files=None):
        if not _IMG:
            _IMG.append(B.loader_image((), B.ROOTS + ROOTS))
        self.h = B.Host(B.market_bin(), _IMG[0])
        self.s = _IMG[0][1]
        for k, v in (files or {}).items():
            self.h.dos_files['DATA\\' + k] = bytes(v)

    def item(self, on=0, ageing=0):
        self.h.uc.mem_write(self.s['mkt_item'], struct.pack('<IBBBB', 1, 0, on, ageing, 0))

    def ageing(self):
        return self.h.rd(self.s['mkt_item'] + 6, 1)[0]

    def put(self, lst):
        b = b''.join(struct.pack('<HBB', t, pl, 0) + _pl(n) for t, pl, n in lst)
        self.h.uc.mem_write(LIST, b)

    def get(self, n):
        b = self.h.rd(LIST, 42 * n)
        return [(struct.unpack_from('<H', b, 42 * i)[0], b[42 * i + 2], b[42 * i + 7:42 * i + 30].split(b'\0')[0].decode())
                for i in range(n)]

    def run(self, lst, world=5, ct=()):
        self.put(lst)
        self.h.uc.mem_write(CT, _rec(0x0170, 'BARI', ct))
        self.h.call(self.s['mkt_prevslot_in'], world, len(lst), LIST, CT)
        return self.get(len(lst)), list(struct.unpack('<6H', self.h.rd(self.s['mkt_ps_log'], 12)))


TALLY = [(VILLA, 7, 'TAJON BUCHANAN'), (VILLA, 13, 'JARI VANDEPUTTE'), (VILLA, 9, 'GERARD MORENO'),
         (VILLA, 9, 'MATTEO BRUNORI')]


def test_prevslot_tally():
    ps, rep, files = _table()
    t = P.read(ps)
    assert set(t) == {VILLA, 0x0167, 0x00BE, 0x01BE}, sorted(map(hex, t))    # (ELCHE unchanged: not listed)
    lst = TALLY + [(0x0067, 3, 'ELCHE ENTRY'), (VILLA, 0xFF, 'XLEFT ENTRY'), (0x0167, 4, 'GONE CLUB'),
                   (0x00BE, 5, 'POOL A ENTRY'), (0x01BE, 6, 'POOL B ENTRY')]
    want, drop = P.remap([(a, b, 0, n) for a, b, n in lst if b < 16], t)
    # the pool: Buchanan's draw (place 7, Gueye a midfielder) - the only free midfielder is POOL MID OK; the others are
    # in Villarreal's record, in careerTeam, or of another class
    pool = [_pl('LOGAN COSTA'), _pl('BARI MAN'), _pl('POOL KEEPER', cls=0), _pl('POOL MID OK'), _pl('POOL FWD', cls=3)]
    for red in (False, True):
        h = _H(dict(files, **({} if red else {'POOL05.DAT': _pool(pool)})))
        h.item(on=0, ageing=1)
        got, log = h.run(lst, ct=['BARI MAN'])
        assert got[0] == ((VILLA, 7, 'TAJON BUCHANAN') if red else (VILLA, 7, 'POOL MID OK')), got[0]
        assert got[1:4] == [(VILLA, 0xFF, 'JARI VANDEPUTTE'), (VILLA, 2, 'GERARD MORENO'), (VILLA, 2, 'MATTEO BRUNORI')], got
        assert got[4:] == [(0x0067, 3, 'ELCHE ENTRY'), (VILLA, 0xFF, 'XLEFT ENTRY'), (0x0167, 0xFF, 'GONE CLUB'),
                           (0x01BE, 5, 'POOL A ENTRY'), (0x02BE, 6, 'POOL B ENTRY')], got
        assert [(a, b) for a, b, _ in got if b < 16] == [(a, b) for a, b, _, _ in want]  # (C == prevslot.remap)
        assert log == [5, 2, 1, 0, 0 if red else 1, 3 if red else 0], (red, log)   # (remapped, dropped, unlisted, cap, drawn, rc)
        assert h.ageing() == 0x81 and h.h.dpmi_allocs == 1 and h.h.dpmi_frees == 1
    # the same load again = the same draw; no midfielder left: any class
    h = _H(dict(files, **{'POOL05.DAT': _pool(pool)}))
    h.item()
    assert h.run(lst, ct=['BARI MAN'])[0][0] == (VILLA, 7, 'POOL MID OK')
    h = _H(dict(files, **{'POOL05.DAT': _pool(pool[:3] + pool[4:])}))
    h.item()
    g = h.run(lst, ct=['BARI MAN'])[0][0]
    assert g in ((VILLA, 7, 'POOL KEEPER'), (VILLA, 7, 'POOL FWD')), g
    # red twin: the 4.2 places as they were would write over 4.3's slot 9 (SANTI COMESANA) and 13 (LUIZ JUNIOR)
    assert NEW43[9] == 'SANTI COMESANA' and NEW43[13] == 'LUIZ JUNIOR' and [b for _, b, _ in TALLY] == [7, 13, 9, 9]


def test_prevslot_once():
    ps, _, files = _table()
    for on, ageing, world in ((0, 0x80, 5), (1, 0x80, 5), (2, 0, 5), (1, 0, 5), (0, 0, 1)):
        h = _H(files)
        h.item(on=on, ageing=ageing)
        got, log = h.run(TALLY, world)
        want = [0] * 5 + [5 if world == 5 else 4]           # (rc 5: a career on this data; 4: not World 2026-27 - MC 29/11)
        assert got == TALLY and log == want and h.ageing() == ageing and h.h.dpmi_allocs == 0, (on, ageing, world, log)


def test_prevslot_badfile():
    ps, _, _ = _table()
    bad = bytearray(ps)
    bad[-1] ^= 1
    for files in ({}, {'PREVSLOT.W5': bytes(bad)}, {'PREVSLOT.W5': ps[:-20]}, {'PREVSLOT.W5': b'PSLT'}):
        h = _H(files)
        h.item()
        got, log = h.run(TALLY)
        assert got == TALLY and log == [0, 0, 0, 0, 0, 2] and h.ageing() == 0 and h.h.dpmi_frees == h.h.dpmi_allocs == 1, files.keys()
    h = _H({'PREVSLOT.W5': ps})
    h.h.dpmi_fail = True
    h.item()
    got, log = h.run(TALLY)
    assert got == TALLY and log == [0, 0, 0, 0, 0, 1] and h.ageing() == 0


def test_prevslot_empty():
    h = _H({})
    h.item()
    got, log = h.run([])
    assert log == [0] * 6 and h.ageing() == 0x80 and h.h.dpmi_allocs == 0


def test_prevslot_order():
    """(c)'s order pin (MC 29/11): mkt_load_car's (c) reads mkt_ps_log[5], so R (mkt_prevslot, engine.after_load) must
    run before it (mkt_loaded, engine.after_process) at every load. Structural: mkthook.prepare registers them so, and
    the trailer's load_trailer runs the after_load callbacks (;EN_AFTER) before its `jmp PROCESS`, which trailer.patch
    turns into `call PROCESS` + the after_process callbacks. Host, in that order: a 4.3 career with MKT0 on 0 (bit 7
    set: rc 5) stays on 0 (rc 3); an old .CAR (on 0, bit 7 clear, no change list: rc 0) waits (rc 2, on 2, the forced
    seed). Red twin, (c) first: the ps_log a previous old .CAR left (rc 0) flips the 4.3 career to on 2"""
    import inspect
    import mkthook
    import trailer
    src = inspect.getsource(mkthook.prepare)
    assert "engine.after_load('mkt_prevslot')" in src and "engine.after_process('mkt_loaded')" in src, \
        'mkthook.prepare: R not an after_load / mkt_loaded not an after_process callback'
    lt = trailer.ASM[trailer.ASM.index('load_trailer:'):trailer.ASM.index('lib_merge:')]
    assert lt.index(';EN_AFTER') < lt.index('    call set_mark\n    popad\n    jmp PROCESS'), 'load_trailer: EN_AFTER after PROCESS'
    tsrc = inspect.getsource(trailer.patch)
    assert "f'    call set_mark\\n    popad\\n    call {tail}\\n'" in tsrc, 'trailer.patch: after_process no longer after PROCESS'
    img = B.loader_image((), B.ROOTS + ROOTS)
    s = img[1]
    seed = 0x5EED0C0C

    def load(h, on, ageing):
        h.uc.mem_write(s['mkt_item'], struct.pack('<IBBBB', 0, 0, on, ageing, 0))
        r = h.call(s['mkt_load_car'], h.put_str(b'OLD.CAR'), 5, CT)
        return r, struct.unpack('<IBBBB', h.rd(s['mkt_item'], 8))

    def prev(h):
        h.uc.mem_write(CT, _rec(0x0170, 'BARI', ()))
        h.call(s['mkt_prevslot_in'], 5, 0, LIST, CT)
        return struct.unpack('<6H', h.rd(s['mkt_ps_log'], 12))[5]

    h = B.Host(B.market_bin(), img)
    h.uc.mem_write(s['mkt_seed_force'], struct.pack('<I', seed))
    h.uc.mem_write(s['mkt_item'], struct.pack('<IBBBB', 0, 0, 0, 0x80, 0))
    rc43 = prev(h)
    g43 = load(h, 0, 0x80)
    h.uc.mem_write(s['mkt_item'], struct.pack('<IBBBB', 0, 0, 0, 0, 0))
    rcold = prev(h)
    gold = load(h, 0, h.rd(s['mkt_item'] + 6, 1)[0])
    assert rc43 == 5 and g43[0] == 3 and g43[1][2] == 0, ('a 4.3 on-0 career, R then (c)', rc43, g43)
    assert rcold == 0 and gold[0] == 2 and gold[1][:3] == (seed, 0, 2), ('an old .CAR, R then (c)', rcold, gold)
    red = load(h, 0, 0x80)                      # (red twin: (c) before R - mkt_ps_log still the old .CAR's)
    assert red[1][2] == 2, ('red twin ((c) first) does not flip the 4.3 career', red)
    return True, (f'prepare: R after_load, mkt_loaded after_process; load_trailer: EN_AFTER before PROCESS; R then (c): '
                  f'4.3 on-0 rc {rc43} -> load rc {g43[0]} on {g43[1][2]}, old .CAR rc {rcold} -> load rc {gold[0]} on '
                  f'{gold[1][2]} seed {gold[1][0]:#x}; red twin ((c) first): the 4.3 career flipped to on {red[1][2]}')
