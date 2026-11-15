"""4.3 takers engine (A) re-base (MC 26/11, option 1: b700c63): tk_fill uses a team's session entry (the TIRATORI
page) whoever controls it, so a coach-only ALLENA club (playerNumber 0, the CPU plays its matches) gets its picks.
Host twin of tk_fill, REF = 43-int (65d2639's engine, 905 B) vs NEW (906 B), Unicorn (diff_structural's machine):

  internal/hosttest/.venv/bin/python tools/hosttest/tk_fill_twin.py REF_BUILD NEW_BUILD [--trials N] [--out NAME]

Both builds with HOSTTEST_SYMS=1 (ITALIAN.syms.json 'takers'). Every trial: a random machine (every register and
memory byte), esi -> a TeamGeneralInfo, ecx = obj2's base, ebp = TKB, both sides free; tk_fill run to its `ret`.
Modes:
  - 'CPU, no entry'        (playerNumber = playerCoachNumber = 0, no session entry for its file): EQUAL
  - 'human, no entry'      (a player or player-coach team, no entry): EQUAL
  - 'human, entry'         (its entry's picks): EQUAL
  - 'random'               (the words and the session table random; trials where a CPU team has an entry left out
                            and counted): EQUAL
  - 'coach-only, entry'    (a CPU-controlled team WITH an entry - the changed case): NEW's 9 picks = the entry's,
                            REF's = AUTOMATICO, so every trial differs (control)
Equal = every register, ESP, EAX (the side), every memory byte either wrote (the TAKERS band included: the labels
are at the same offsets in both). Writes internal/swostest/outcome-gate/NAME.md."""
import argparse
import json
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, HERE)

from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EFLAGS, UC_X86_REG_ESI, UC_X86_REG_ECX, UC_X86_REG_EBP

import diff_structural as ds
import swreg
import takers
from tk_structural import game_syms

B2, B4 = ds.B2, ds.B4
TAK = (swreg.TAKERS_AT, swreg.TAKERS_END)
MODES = ('CPU, no entry', 'human, no entry', 'human, entry', 'random', 'coach-only, entry')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref')
    ap.add_argument('new')
    ap.add_argument('--trials', type=int, default=400)
    ap.add_argument('--out', default='43tk-fill-twin')
    a = ap.parse_args()
    labs = []
    for b in (a.ref, a.new):
        sj = json.load(open(os.path.join(b, 'ITALIAN.syms.json')))
        labs.append({k: v[1] for k, v in sj['takers'].items()})
    for k in ('TKB', 'TK_SES', 'TK_SIDE', 'TK_TAB', 'tk_fill'):
        assert labs[0][k] == labs[1][k], ('labels differ', k, hex(labs[0][k]), hex(labs[1][k]))
    lab = labs[1]
    _, c = game_syms(os.path.join(HERE, '..', '..', 'orig', 'ITALIAN.EXE'))
    imgs = [ds.images(os.path.join(b, 'ITALIAN.EXE')) for b in (a.ref, a.new)]
    sizes = [imgs[i][4][TAK[0]:TAK[1]].rstrip(b'\0') for i in (0, 1)]
    TGI, TF, R = ds.SCR + 0x30000, ds.SCR + 0x31000, B4 + TAK[1] - 16

    def setup(m, mode, r):
        top = r.random() < 0.5
        ig = B2 + c['TOPIG_O'] if top else ds.SCR + 0x32000
        m.w32(TGI + 0x0A, ig)
        m.w32(B2 + c['GT1_O'] + (0 if top else 4), TF)
        tid = r.randrange(0, 0xFFFE)
        m.w16(TF + 2, tid)
        m.w32(B4 + lab['TK_SIDE'], 0)
        m.w32(B4 + lab['TK_SIDE'] + 4, 0)
        ns = takers.TK_NS
        ent = r.randrange(ns)
        picks = [r.randrange(0, 17) for _ in range(9)]
        for i in range(ns):
            if mode == 'random':
                w = tid + 1 if r.random() < 0.3 else r.randrange(0, 0x10000)
            else:
                w = 0 if (mode.endswith('no entry') or i != ent) else tid + 1
                if w == 0 and r.random() < 0.5:
                    w = (tid + 2 + r.randrange(0xFFF0)) & 0xFFFF or 1   # (other clubs' entries)
                    w = w if w != tid + 1 else 1
            m.w16(B4 + lab['TK_SES'] + 11 * i, w)
            for k in range(9):
                m.w8(B4 + lab['TK_SES'] + 11 * i + 2 + k, picks[k] if w == tid + 1 else r.randrange(256))
        if mode == 'random':
            pn, cn = r.choice((0, 0, r.randrange(1, 3))), r.choice((0, 0, r.randrange(1, 3)))
        elif mode in ('CPU, no entry', 'coach-only, entry'):
            pn = cn = 0
        else:
            pn, cn = r.choice(((1, 0), (2, 0), (0, 1), (0, 2), (1, 1)))
        m.w16(TGI + 4, pn)
        m.w16(TGI + 6, cn)
        ids = [struct.unpack('<H', bytes(m.read(B4 + lab['TK_SES'] + 11 * i, 2)))[0] for i in range(ns)]
        hit = tid + 1 in ids and (tid + 1) & 0xFFFF != 0
        first = ids.index(tid + 1) if hit else None
        want = [x - 1 & 0xFF for x in bytes(m.read(B4 + lab['TK_SES'] + 11 * first + 2, 9))] if hit else None
        return (pn | cn) == 0 and hit, want

    def run(img, seed, mode):
        r = random.Random(seed)
        regs = {nm: ds.rval(r) for nm, _ in ds.GPR}
        fl = 0x202 | (r.getrandbits(12) & ds.FLAGS)
        m = ds.Mach(img, seed)
        for nm, rg in ds.GPR:
            m.uc.reg_write(rg, regs[nm])
        m.uc.reg_write(UC_X86_REG_ESI, TGI)
        m.uc.reg_write(UC_X86_REG_ECX, B2)
        m.uc.reg_write(UC_X86_REG_EBP, B4 + lab['TKB'])
        m.uc.reg_write(UC_X86_REG_EFLAGS, fl)
        m.uc.reg_write(UC_X86_REG_ESP, ds.STACK)
        m.read(ds.STACK - 0x100, 0x200)
        m.w32(ds.STACK, R)
        changed, want = setup(m, mode, random.Random(seed + 's'))
        m.writes.clear()
        log, err = ds.run(m, B4 + lab['tk_fill'], R, ((B4 + TAK[0], B4 + TAK[1]),))
        return m, log, err, changed, want

    table, notes = {}, []
    for mode in MODES:
        bad = skipped = 0
        first = None
        for t in range(a.trials):
            seed = f'{mode}:{t}'
            mr, lr, er, ch, want = run(imgs[0], seed, mode)
            mn, ln_, en, _, _ = run(imgs[1], seed, mode)
            d = []
            if er or en:
                d.append(f'run: REF {er} / NEW {en}')
            sa, sb = ds.state(mr), ds.state(mn)
            for q in sa:
                if q != 'flags' and sa[q] != sb[q]:
                    d.append(f'{q} {sa[q]:#x} / {sb[q]:#x}')
            if lr != ln_:
                d.append('calls out differ')
            esp = min(sa['esp'], sb['esp'])
            for adr in sorted(mr.writes | mn.writes):
                if ds.STACK - 0x1000 <= adr < esp:
                    continue
                if mr.read(adr, 1) != mn.read(adr, 1):
                    d.append(f'mem {adr:#x}')
                    break
            if mode == 'coach-only, entry':
                got = list(mn.read(B4 + lab['TK_TAB'] + 9 * sb['eax'], 9)) if sb['eax'] in (0, 1) else None
                if not (ch and d and got == want):
                    bad += 1
                    first = first or [f'changed {ch}', f'NEW picks {got} want {want}'] + d[:2]
            elif mode == 'random' and ch:
                skipped += 1
            elif d:
                bad += 1
                first = first or d[:3]
        table[mode] = (bad, first, skipped)
        print(mode, bad, skipped, flush=True)
    ok = all(table[m][0] == 0 for m in MODES)
    L = [f'# 43 takers engine (A) re-base: tk_fill twin, {a.out}', '', f'REF `{a.ref}` (engine {len(sizes[0])} B)  ',
         f'NEW `{a.new}` (engine {len(sizes[1])} B)', '', '| mode | trials | failing | note |', '|---|---|---|---|']
    for mode in MODES:
        bad, first, sk = table[mode]
        note = ('every trial: NEW = the entry\'s picks, REF differs (AUTOMATICO)' if mode == 'coach-only, entry' else
                f'byte-identical ({sk} CPU-with-entry trials left out: the changed case)' if mode == 'random' else
                'byte-identical')
        L.append(f'| {mode} | {a.trials} | {bad} | {note}{" - first: " + "; ".join(map(str, first)) if first else ""} |')
    L += ['', f'Verdict: **{"PASS" if ok else "FAIL"}**', '']
    d = os.path.expanduser('~/swos-mod/internal/swostest/outcome-gate')
    open(os.path.join(d, a.out + '.md'), 'w').write('\n'.join(L))
    print('\n'.join(L))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
