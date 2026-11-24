"""4.3 pool XTRA (backlog-43 (c), MC 13/11 option c; Panchina): mkseason.pool_xtra_files() - the off-file pools' players past
slot 15 as XP<world><league file>.DAT (named like the pool's RS<world><league file>.DAT), in the XTRA format ('>HB' clubs,
extra, then extra x 38 B per club).

On the release recipe of a World 2026-27 data (HT_POOL_WORLD, default internal/world2526/world5tm-403c19; SEASON_PACKS as
internal/release-tools/buildrel.sh, run in a subprocess: mkseason reads it at import), for every pool pack:
- an XP file for it, the name = its RS file's with XP in front of the club count; no two packs share a name (the pool
  file number alone is 253 in every pack);
- the block's club count = the RS file's records, ordinal k = RS record k; 'extra' <= xtra.MAX_EXTRA;
- every block's players = the players.csv rows of that pool club past the 16th, in order (name, byte for byte the
  record mkseason built for the club's extras: the same _xtra_cap result the league clubs use), none generated;
- the totals: 881 players on 403c19 (the registry's count of pool players with no record), a file of 38 B x extra per club;
- team_files() still pops the pool's XTRA out of xtra (no XTW5.<pool file> next to the league's own): a league's XTRA file is
  never overwritten by a pool's."""
import json
import os
import subprocess
import sys

HOME = os.path.expanduser('~')
TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
WORLD = os.environ.get('HT_POOL_WORLD') or os.path.join(HOME, 'swos-mod', 'internal', 'world2526', 'world5tm-403c19')

CODE = r'''
import json, os, struct, sys
sys.path.insert(0, %r)
import mkseason, xtra
out = {'rs': {k: struct.unpack('>H', v[:2])[0] for k, v in mkseason.rs_files().items()}, 'xp': {}, 'xtw': sorted(mkseason.xtra_files()), 'pools': []}
for k, v in mkseason.pool_xtra_files().items():
    out['xp'][k] = {'k': struct.unpack('>H', v[:2])[0], 'e': v[2], 'size': len(v),
                    'players': {str(i): [p[3:25].split(b'\0')[0].decode('latin-1') for p in pl] for i, pl in xtra.read(v).items()}}
for pk in mkseason.packs():
    if getattr(pk, 'pool_key', None) and pk.world is not None:
        pk.team_files()
        out['pools'].append({'rs': 'RS%%d%%03d.DAT' %% (pk.world, pk.pool_file), 'file': pk.files['pool'][0],
                             'clubs': {str(i): [r['name'] for r in pk.prows[key][16:]] for i, key in enumerate(pk.pool_clubs)}})
print('JSON' + json.dumps(out))
'''


def test_poolxtra():
    if not os.path.isdir(WORLD) or not os.path.exists(WORLD + '.txt'):
        return True, f'SKIP: no {WORLD}'
    env = dict(os.environ)
    os.chdir(os.path.join(TOOLS, '..'))
    eu = [os.path.join(os.getcwd(), 'packs', 'europe-1984-85', d) for d in sorted(os.listdir(os.path.join('packs', 'europe-1984-85')))
          if os.path.isdir(os.path.join('packs', 'europe-1984-85', d))]
    wp = [os.path.join(WORLD, l.split()[0].lower()) for l in open(WORLD + '.txt', encoding='utf-8') if ' file ' in l]
    env['SEASON_PACKS'] = ','.join(['ddr-1988-89', 'italia-1947-48', 'world-cup-1934'] + eu + wp)
    p = subprocess.run([sys.executable, '-c', CODE % TOOLS], env=env, capture_output=True, text=True)
    line = next((x for x in p.stdout.splitlines() if x.startswith('JSON')), None)
    if line is None:
        return False, 'probe failed: ' + (p.stderr or p.stdout)[-300:]
    r = json.loads(line[4:])
    errs, tot = [], 0
    if not r['pools']:
        errs.append('no pool packs')
    for pl in r['pools']:
        name = 'XP' + pl['rs'][2:]
        x = r['xp'].get(name)
        if pl['rs'] not in r['rs']:
            errs.append(f"{pl['rs']}: not in rs_files")
            continue
        if x is None:
            errs.append(f'{name}: missing')
            continue
        if x['k'] != r['rs'][pl['rs']] or not 1 <= x['e'] <= 14 or x['size'] != 3 + x['k'] * x['e'] * 38:
            errs.append(f"{name}: clubs {x['k']} (RS {r['rs'][pl['rs']]}), extra {x['e']}, {x['size']} B")
        for i, want in pl['clubs'].items():
            got = x['players'].get(i, [])
            if got != want:
                errs.append(f"{name}: club {i} {got[:3]} != players.csv rows past 16 {want[:3]}")
                break
            tot += len(got)
    if len(r['xp']) != len(r['pools']):
        errs.append(f"{len(r['xp'])} XP files for {len(r['pools'])} pools")
    clash = [k for k in r['xtw'] if any(k == f"XTW{pl['rs'][2]}.{pl['file']:03d}" for pl in r['pools'])]
    if clash:
        errs.append(f'the pool file number named an XTW file: {clash}')
    if os.path.basename(WORLD) == 'world5tm-403c19' and tot != 881:
        errs.append(f'{tot} pool extras, the registry counted 881')
    return not errs, '; '.join(errs[:4]) or f"{len(r['pools'])} pool packs: XP files = RS + XTRA format, {tot} extras = players.csv rows past 16, no name clash"
