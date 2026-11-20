"""4.3 XP gate (MC 20/11): the pool XTRA files XP<w><file>.DAT ship only with the CPU market linked (their only reader is
the market's exe code). On the release recipe of a World 2026-27 data (HT_XPGATE_WORLD, default
internal/world2526/world5tm-h3s7rl3-supc - read only; SEASON_PACKS as buildrel.sh, in a subprocess: mkseason reads it at
import), instcheck.files(5) - the names the exe's install check opens:
- MARKET off: exactly 4.2's names (instcheck.files as of 900681f, the 4.2 release code, over the same packs): the RS5nnn
  pool files are there (RS5103 / 5104 / 5106 / 5107 / 5144 / 5162 + the rest), no XP file;
- market linked (swe.MARKET): those + every XP5nnn.DAT of mkseason.pool_xtra_files() (XP5103 .. XP5144), nothing else;
- the '#' stem grouping stays ungated: expand(groups(names)) == names in both;
- red twin: XP forced into a MARKET-off list (pool_xtra_shipped = pool_xtra_files) -> != 4.2's names (the check FAILs)."""
import json
import os
import subprocess
import sys

HOME = os.path.expanduser('~')
TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
WORLD = os.environ.get('HT_XPGATE_WORLD') or os.path.join(HOME, 'swos-mod', 'internal', 'world2526', 'world5tm-h3s7rl3-supc')
REF42 = '900681f'                     # (4.2 code closed: 42-int's last merge, REL42rc1)

CODE = r'''
import json, sys, types
sys.path.insert(0, %r)
import instcheck, mkseason, swe
old = types.ModuleType('instcheck42')
exec(compile(%r, 'instcheck42', 'exec'), old.__dict__)
out = {'old': old.files(5), 'xp': sorted(k for k in mkseason.pool_xtra_files() if k.startswith('XP5'))}
swe.MARKET = False
out['off'] = instcheck.files(5)
swe.MARKET = True
out['on'] = instcheck.files(5)
swe.MARKET = False
mkseason.pool_xtra_shipped = mkseason.pool_xtra_files            # (red twin: XP in a MARKET-off list)
out['twin'] = instcheck.files(5)
out['grp'] = [sorted(instcheck.expand(instcheck.groups(out[k]))) == sorted(out[k]) for k in ('off', 'on')]
print('JSON' + json.dumps(out))
'''


def test_xpgate():
    if not os.path.isdir(WORLD) or not os.path.exists(WORLD + '.txt'):
        return True, f'SKIP: no {WORLD}'
    root = os.path.join(TOOLS, '..')
    src42 = subprocess.run(['git', '-C', root, 'show', f'{REF42}:tools/instcheck.py'], capture_output=True, text=True)
    if src42.returncode:
        return True, f'SKIP: no {REF42} in this checkout'
    env = dict(os.environ)
    os.chdir(root)
    eu = [os.path.join(os.getcwd(), 'packs', 'europe-1984-85', d) for d in sorted(os.listdir(os.path.join('packs', 'europe-1984-85')))
          if os.path.isdir(os.path.join('packs', 'europe-1984-85', d))]
    wp = [os.path.join(WORLD, l.split()[0].lower()) for l in open(WORLD + '.txt', encoding='utf-8') if ' file ' in l]
    env['SEASON_PACKS'] = ','.join(['ddr-1988-89', 'italia-1947-48', 'world-cup-1934'] + eu + wp)
    env.pop('MKT_TEST', None)
    p = subprocess.run([sys.executable, '-c', CODE % (TOOLS, src42.stdout)], env=env, capture_output=True, text=True)
    line = next((x for x in p.stdout.splitlines() if x.startswith('JSON')), None)
    if line is None:
        return False, 'probe failed: ' + (p.stderr or p.stdout)[-400:]
    r = json.loads(line[4:])
    rs = [n for n in r['old'] if n.startswith('RS5')]
    assert {'RS5103.DAT', 'RS5104.DAT', 'RS5106.DAT', 'RS5107.DAT', 'RS5144.DAT', 'RS5162.DAT'} <= set(rs), rs
    assert not any(n.startswith('XP') for n in r['old']), 'the 4.2 list has XP names'
    assert r['xp'] and {'XP5103.DAT', 'XP5144.DAT'} <= set(r['xp']), r['xp']
    assert r['off'] == r['old'], ('MARKET off: instcheck.files(5) != 4.2', sorted(set(r['off']) ^ set(r['old']))[:8])
    assert r['on'] == r['old'] + r['xp'], ('market: != 4.2 + XP', sorted(set(r['on']) ^ set(r['old'] + r['xp']))[:8])
    assert r['grp'] == [True, True], r['grp']
    assert r['twin'] != r['old'] and set(r['twin']) - set(r['old']) == set(r['xp']), 'red twin: XP forced in not caught'
    return True, (f"MARKET off = 4.2's {len(r['old'])} names ({len(rs)} RS5, no XP); market = those + {len(r['xp'])} XP "
                  f"({r['xp'][0]}..{r['xp'][-1]}); '#' grouping round-trips; red twin (XP forced, MARKET off) != 4.2")
