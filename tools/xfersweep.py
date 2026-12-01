"""python3 tools/xfersweep.py BUILD WORLD TEAMPATH BUYER ACTION: new career, a poked third-party offer, ACTION; bank / squad
names / order before, after, and after a save + reload. Prints a DEAL and a RELOAD line (world_transfer_* scenarios parse
them). LIST_ROW=n: our player listed on the transfer market first (his offer follows), as in a sale.

Other languages (SWOSTEST_UI en / fr / de; MC 30/11, 17a): every menu step names its Italian label and Screen maps the
drawn one through swostest_lang.json. A label that file lacks is taken from the game's own screens, by entry INDEX (the
menus are the same structures in every language exe): SCREENLOG=<file> writes one JSON line per step (target and its
n-th time, entry index, entry count, drawn texts) - an IT run gives the reference; LANGPAIR_REF=<that file> in another language's run
picks, for a target not on screen, the reference's entry at the same (target, n-th) step when the entry counts agree, and prints
'PAIR <drawn> = <Italian>' for swostest_lang.json. Without LANGPAIR_REF a missing label still fails (walk's message)."""
import json, os, re, struct, sys, shutil
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # (this checkout)
exe, world, team, buyer, action = sys.argv[1:6]
sys.path.insert(0, W + '/tools'); os.chdir(W); sys.argv = ['x']
import swostest as T, lepatch, xtra
from le import LE
le = LE(open(os.path.join(exe, 'ITALIAN.EXE'), 'rb').read()); d1 = le.obj_bytes(1)
t1 = {f[1]: f[4] for f in le.fixups() if f[0] == 1 and f[3] == 2}
m = re.search(rb'\xc6\x46\x0d\x00\x66\x83\x05(.{4})\x01', d1, re.S); nof = t1[m.start(1)]
c = list(re.finditer(rb'\xc7\x05(.{4})(.{4})\xa1.{4}\x01\x05\1', d1[m.start() - 600:m.start()], re.S)); rec = t1[m.start() - 600 + c[-1].start(2)]
a = re.search(rb'\xc7\x05(.{4})(.{4})\x66\xa1(.{4})\x66\xa3.{4}\x66\x83\x2d.{4}\x01\x8b\x35\1.{0,40}?\xcc\xeb\xfe', d1, re.S)
tmsp, cnp = struct.unpack('<I', a.group(2))[0], struct.unpack('<I', a.group(3))[0]
ct = xtra.sites(lepatch.LEPatch(os.path.join(exe, 'ITALIAN.EXE')))[2]
LOG = os.environ.get('SCREENLOG')
REF = {(r['target'], r['nth']): r for r in map(json.loads, open(os.environ['LANGPAIR_REF']))} \
    if os.environ.get('LANGPAIR_REF') else None
SEEN = {}                                       # target -> times asked (a step = (target, its n-th time): loops that
                                                #  run a different number of times in two runs do not shift the rest)
BANK = ('BANCA', 'BANK', 'BANQUE', 'KONTO')      # (the bank line's first word, drawn: dynamic text, not in swostest_lang)


def resolve(s, target):
    """target for this step: as asked when on screen (or a row number); else the reference run's entry index"""
    k = SEEN[target] = SEEN.get(target, -1) + 1
    sc = s.screen()
    i = target if isinstance(target, int) else sc.find(target, exact=True)
    if i is None and isinstance(target, str):
        i = sc.find(target)
    if LOG:
        open(LOG, 'a').write(json.dumps({'nth': k, 'target': target, 'i': i, 'n': sc.n, 'raw': sc.raw_texts}) + '\n')
    if i is not None or not REF:
        return target
    ref = REF.get((target, k))
    if ref and ref['n'] == sc.n and ref['i'] is not None and ref['i'] < len(sc.raw_texts):
        print('PAIR', json.dumps(sc.raw_texts[ref['i']]), '=', json.dumps(target), flush=True)
        return ref['i']
    print('NOPAIR', json.dumps(target), k, 'ref entries', (ref or {}).get('n'), 'here', sc.n, flush=True)
    return target


def W(s, target, w=3):
    return T.walk(s, resolve(s, target), w)


def P(s, target):
    return T.press(s, s.screen(), resolve(s, target))


LBL = {'accept': 'ACCETTA OFFERTA', 'reject': 'RIFIUTA OFFERTA', 'more': "CHIEDI DI PIU'", 'consider': 'CONSIDERA'}
def squad(s):
    n = struct.unpack('<H', s.result.obj2(cnp, 2))[0]; o = list(s.result.obj2(tmsp, 32))[:n]
    blk = s.result.obj2(ct + 76, 32 * 38)
    names = [blk[38 * k + 3:38 * k + 26].split(b'\0')[0].decode('latin1') for k in o if k < 32]
    return n, o, names
def blk_name(s, k):
    b = s.result.obj2(ct + 76 + 38 * k, 38)
    return b[3:26].split(b'\0')[0].decode('latin1')
def bank(s):
    W(s, 'TRASFERIMENTI'); scr = s.screen(); b = next((x for x in scr.texts() if x.startswith(BANK)), None)
    if b is None:   # 4.1 RC3 euro: World 2026-27's money has the euro sign 9Ch, a byte Screen drops the whole text for
        b = next((r.replace(b'\x9c', b'EUR').decode('latin-1') for r in scr.raw if r.startswith(tuple(x.encode() for x in BANK))), '?')
    W(s, 'ESCI'); return re.sub(r'^(BANCA|BANK|BANQUE|KONTO)\S*', 'BANCA', b)   # (one word for xfer_sweep's regex)
def pick(s, label):
    sc = s.screen(); i = resolve(s, label); i = sc.find(i, exact=True) if isinstance(i, str) else i
    for k in (sc.path(i) or []): s.send(k + ' dump:0.5')
    return s.send('fire dump:4')
res = {}
run = None
with T.Session('sweep2', exe, {}, 'dump:2', 600) as s:
    run = s.box.run
    s.wait()
    for t in ['CARRIERA', 'SCEGLI SQUADRA', 'CARR. STORICHE', world] + team.split(','):
        if all(P(s, x) is None for x in t.split('|')): print('RESULT MISSING', t); raise SystemExit
    s.send('fire dump:3')
    n0, o0, names0 = squad(s); b0 = bank(s)
    byidx0 = {k: blk_name(s, k) for k in o0 if k < 32}
    pl = 5
    if os.environ.get('LIST_ROW'):                       # our player on the transfer list first, then his offer
        W(s, 'TRASFERIMENTI'); W(s, 'AGG. GIOCATORE AL CALCIOMERC.')
        W(s, int(os.environ['LIST_ROW']))
        for _ in range(3):
            if 'VISUALIZZA MONDO' in s.screen().texts(): break
            W(s, 'ESCI')
        nl = struct.unpack('<H', s.result.obj2(0x17064, 2))[0]; lst = list(struct.unpack('<5H', s.result.obj2(0x17066, 10)))
        print('LISTED', nl, [hex(x) for x in lst], flush=True)
        if nl: pl = lst[0] & 0xFF
    s.poke(s.result.base2 + rec, struct.pack('<HBBBBHHHBB', int(buyer, 0), pl, 0xFF, 0xFF, 0xFF, 1300, 0, 0, 10, 0))
    s.poke(s.result.base2 + nof, struct.pack('<H', 1)); s.send('dump:0.5')
    for st in ('TRASFERIMENTI', 'VISUAL. OFFERTE', 2): W(s, st)
    # the sold player = the offer record's player byte: his name in the squad block read before the deal (the offer screen
    # shows a short form of it, which never matched names0: the old 'sold ?')
    sold = byidx0.get(pl, '?') if not os.environ.get('XFER_SOLD_TWIN') else '?'   # (red twin: the name not read)
    r = pick(s, LBL[action])
    if r.outcome == 'dump' and action == 'more' and 'OFFERTA TERZE PARTI' in s.screen().texts():
        r = pick(s, 'ACCETTA OFFERTA')
    if r.outcome != 'dump':
        print('RESULT TRAP', s.result); raise SystemExit
    for _ in range(4):                                  # back to the career menu
        if 'VISUALIZZA MONDO' in s.screen().texts(): break
        P(s, 'ESCI') or s.send('fire dump:2')
    n1, o1, names1 = squad(s); b1 = bank(s)
    W(s, 'ESCI')                                        # career menu -> main menu -> SALVA CARRIERA
    W(s, 'SALVA CARRIERA', 2); s.send(T.name_entry('SWP') + ' dump:3')
    saved = os.path.join(run, 'SWOS', 'SWP.CAR')
print('LISTED_AFTER', struct.unpack('<H', open(saved,'rb').read()[:0] or b'\0\0')[0] if False else '', end=''); print('DEAL', action, 'sold', sold, 'fee', 1300, 'players', n0, '->', n1, 'bank', b0, '->', b1, 'gone', sold not in names1,
      'new', sorted(set(names1) - set(names0)), 'removed', sorted(set(names0) - set(names1)), 'names0', names0, 'order_ok', len(set(o1)) == n1, flush=True)
if os.path.exists(saved):
    with T.Session('sweep2_reload', exe, T.car_pair('W84A', saved), 'dump:2', 300) as s:   # (+ SWP.MKT: 4.3)
        s.wait(); s.send(T.LOAD1 + ' dump:3')
        n2, o2, names2 = squad(s); b2 = bank(s)
    print('RELOAD players', n2, 'same_names', names2 == names1, 'bank', b2, 'order_ok', len(set(o2)) == n2, flush=True)
else:
    print('RELOAD no save', os.listdir(os.path.join(run, 'SWOS'))[:5])
