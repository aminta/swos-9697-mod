"""4.3 historic-pack tactics gate (row 27, Motore; MC 27/11: a tacgate-style check, 2 sample teams per pack, red twin on
today's packs). The expected records come from this tree's pack (mkseason.Pack(...).team_files(): tactics.csv applied); the
exe under test (HISTTAC_BUILD, a built dir with ITALIAN.EXE + DATA, else swostest's build) must hold them:
- its DATA team file: every club's tactic (record byte 24) and lineup (bytes 60..75) = the pack's;
- in game (a CLASSIC SEASON with the human at the first sample club, at the team screen before the first match; a CLASSIC
  TOURNEY all by the computer, at the first round's screen): the 2
  samples' copies in memory (copies(): file / ordinal + name) carry that tactic + lineup, and their XI = tactics.csv's XI rule
  (XI names printed); every other club found in memory too.
Red twin: HISTTAC_BUILD=c/REL42/SWOS (4.2: today's packs, no tactics.csv) -> FAIL (Torino 4-4-2, Mazzola on the bench).
Registered by swostest (register(mod)) or run alone: python3 tools/histtac.py <scenario>."""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
T = None
PACKS = {'italia-1947-48': dict(file=145, path=('STAGIONE', 'STAG. STORICHE', 'ITALIA 1947-48'),
                                samples=('TORINO', 'SALERNITANA')),
         'ddr-1988-89': dict(file=92, path=('STAGIONE', 'STAG. STORICHE', 'DDR 1988-89'),
                             samples=('DYNAMO DRESDEN', 'ST. BRANDENBURG'), cpu=True),
         'world-cup-1934': dict(file=146, path=('COMP. PREDEFINITA', 'TORNEI STORICI', 'COPPA MONDIALE 1934'),
                                samples=('ITALY', 'GERMANY'), tourney=True)}


def expected(pid):
    """[684-byte record] of the pack's file as this tree builds it (tactics.csv applied), in file order"""
    import mkseason
    pk = mkseason.Pack(os.path.join(T.ROOT, 'packs', pid))
    pk.log = lambda m: None
    b = pk.team_files()[PACKS[pid]['file']]
    return [b[2 + 684 * i:2 + 684 * (i + 1)] for i in range(struct.unpack('>H', b[:2])[0])]


def name(r):
    return r[5:22].split(b'\0')[0].decode('latin-1')


def copies(m, w):
    """Offsets of the copies of DATA record w in memory m: its name at +5 with the same file / ordinal bytes (+0, +1). A
    CLASSIC SEASON renumbers the global team word (+2..3, tacgate.game_copies' key) of the clubs it loads, so it is not
    matched; a raw file buffer (the word big-endian) counts as a copy too."""
    name, out = bytes(w[5:22]), []
    k = m.find(name)
    while k >= 0:
        if k >= 5 and m[k - 5] == w[0] and m[k - 4] == w[1]:
            out.append(k - 5)
        k = m.find(name, k + 1)
    return out


def xi_names(r):
    return [bytes(r[76 + 38 * q + 3:76 + 38 * q + 26]).split(b'\0')[0].decode('latin-1') for q in r[60:71]]


def run(pid):
    import mkseason
    import tacgate
    cfg = PACKS[pid]
    want = expected(pid)
    src = os.environ.get('HISTTAC_BUILD') or T.builds()['it']
    errs, info = [], []
    f = os.path.join(src, 'DATA', f"TEAM.{cfg['file']:03d}")
    if not os.path.exists(f):
        return False, f'{f} missing'
    data = open(f, 'rb').read()
    recs = [data[2 + 684 * i:2 + 684 * (i + 1)] for i in range(struct.unpack('>H', data[:2])[0])]
    T.check(len(recs) == len(want), f'DATA TEAM.{cfg["file"]}: {len(recs)} clubs, the pack {len(want)}', errs)
    bad = [name(r) for r, w in zip(recs, want) if r[24] != w[24] or r[60:76] != w[60:76] or xi_names(r) != xi_names(w)]
    T.check(not bad, f'DATA TEAM.{cfg["file"]}: {len(bad)} clubs off the pack (tactic / lineup): {bad[:8]}', errs)   # (by ordinal: the build may rename a club)
    b = T.nop_league_int3('histtac_' + pid[:8], src)
    with T.Session('histtac_' + pid[:12], b, {}, 'dump:2', 400) as s:
        s.wait()
        if cfg.get('tourney'):                  # CLASSIC TOURNEYS: all teams by the computer, the first round's screen
            for t in cfg['path'] + ('TORNEO',):
                if T.press(s, s.screen(), t, 3) is None:
                    return False, '; '.join(errs + [f'{t} not reached ({s.screen().texts()[:6]})'])
        else:
            for t in cfg['path'] + (() if cfg.get('cpu') else (cfg['samples'][0],)):
                if T.press(s, s.screen(), t, 2) is None:
                    return False, '; '.join(errs + [f'{t} not reached ({s.screen().texts()[:6]})'])
            for _ in range(14):                     # the STAGIONE button, right of ABBANDONA
                scr = s.screen()
                if scr.entries[scr.selected][1] == 'STAGIONE':
                    break
                s.send(('right' if scr.entries[scr.selected][1] == 'ABBANDONA' else 'down') + ' dump:0.5')
            s.send('fire dump:3')
            if not cfg.get('cpu') and T.se_to_playmatch(s) is None:
                return False, '; '.join(errs + [f'no team screen ({s.screen().texts()[:6]})'])
        m = s.result.mem
        seen, off = 0, []
        for w in recs:                           # (the DATA records: the game copies their header / names)
            nm = name(w)
            ks = copies(m, w)
            if not ks:
                if nm in cfg['samples']:
                    k = m.find(w[5:22])
                    ctx = bytes(m[k - 6:k + 2]).hex() if k >= 6 else None
                    T.check(False, f'sample {nm}: no copy in memory (name at {k}, bytes before {ctx}, DATA head {bytes(w[:5]).hex()})', errs)
                continue
            seen += 1
            if tacgate.copy_diffs(m, w, ks):
                off.append(nm)
            if nm in cfg['samples']:
                tac = mkseason.TACTICS[w[24]] if w[24] < len(mkseason.TACTICS) else w[24]
                info.append(f'{nm} {tac} XI {", ".join(xi_names(w))} ({len(ks)} copies)')
        T.check(not off, f'{len(off)} clubs in memory off the pack (tactic / lineup): {off[:8]}', errs)
        T.check(seen >= 10, f'only {seen} clubs found in memory', errs)
        info.append(f'{seen} clubs in memory = the pack')
    return (not errs), '; '.join(errs + info)


def register(mod):
    global T
    T = mod

    @mod.scenario
    def histtac_italia():
        """4.3 historic tactics (row 27): CLASSIC SEASON Italy 1947-48 at TORINO - the DATA file and the game's copies of
        TORINO (sistema -> 3-4-3, the XI by league appearances: Mazzola starts) and SALERNITANA (Vianema -> SWEEP) = the
        pack's tactics.csv build; every club in memory too. Red twin: HISTTAC_BUILD=c/REL42/SWOS -> FAIL"""
        return run('italia-1947-48')

    @mod.scenario
    def histtac_ddr():
        """4.3 historic tactics (row 27): CLASSIC SEASON DDR 1988-89 at DYNAMO DRESDEN - DATA + memory copies of DYNAMO
        DRESDEN and ST. BRANDENBURG = the pack's tactics.csv build (the XI = the club's most-used eleven, weltfussball).
        Red twin: HISTTAC_BUILD=c/REL42/SWOS -> FAIL"""
        return run('ddr-1988-89')

    @mod.scenario
    def histtac_wc34():
        """4.3 historic tactics (row 27): CLASSIC TOURNEYS > World Cup 1934, all by the computer, the first round - DATA
        + memory copies of ITALY (metodo, the semi-final eleven) and GERMANY (piramide) = the pack's tactics.csv build.
        Red twin: HISTTAC_BUILD=c/REL42/SWOS -> FAIL"""
        return run('world-cup-1934')


if __name__ == '__main__':
    import swostest
    register(swostest)
