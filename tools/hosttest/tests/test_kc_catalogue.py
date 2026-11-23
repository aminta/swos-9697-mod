"""KC50 K1 (kccat.py): the catalogue tooling's rules, on synthetic rows (no sources needed).
- every fixed code 0..10 is its own family (a G1 save writes codes 0..10 only, k0.md §11);
- navy -> blue, sky blue -> light blue, dark green -> green, dark red -> maroon (hue, not plain distance:
  plain redmean sends navy to purple);
- source rules (Panchina 23/11): official kinds need a source_url; wikipedia_infobox rows are never centres;
  'sample' rows count only with --sample; a bad hex / role is refused;
- a colour within the merge radius of a fixed code is absorbed; two near shades make one new code.
Red twins: the plain-redmean family (navy -> purple) and an official row without a URL taken as a centre."""
import csv, io, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import kccat
from kccal import RGB6, redmean2

COLS = 'world,file,ordinal,club,role,hex,source_url,source_kind,note'.split(',')


def _csv(rows):
    f = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, newline='')
    w = csv.writer(f)
    w.writerow(COLS)
    for club, role, hx, url, kind in rows:
        w.writerow(['w2627', '', '', club, role, hx, url, kind, ''])
    f.close()
    return f.name


def test_kc_catalogue():
    bad = []
    if [kccat.family(c) for c in RGB6] != list(range(11)):
        bad.append('fixed codes are not their own family')
    want = {'082859': 5, '10A1D6': 7, '008948': 8, '6A0F1E': 6, 'E00010': 4, '5A2D82': 10}
    for hx, f in want.items():
        if kccat.family(kccat.to6(hx)) != f:
            bad.append(f'family {hx} = {kccat.family(kccat.to6(hx))}, want {f}')
    # red twin: the plain distance family sends navy to purple, which the hue rule must not
    navy = kccat.to6('082859')
    if min(range(11), key=lambda i: redmean2(navy, RGB6[i])) == kccat.family(navy):
        bad.append('red twin: plain redmean agrees with the hue family on navy (twin lost its teeth)')
    p = _csv([('A', 'shirt', '082859', 'https://club.example/brand', 'brand_guide'),
              ('B', 'shirt', '0A2A5C', 'https://club.example/b', 'club_site'),
              ('C', 'shirt', 'FFFFFF', 'https://club.example/c', 'kit_maker'),
              ('D', 'shirt', '082859', '', 'club_site'),
              ('E', 'shirt', '123456', 'https://en.wikipedia.org/x', 'wikipedia_infobox'),
              ('F', 'shirt', '00FF00', '', 'sample'),
              ('G', 'cap', '00FF00', 'https://x', 'club_site'),
              ('H', 'shirt', 'XYZ123', 'https://x', 'club_site')])
    try:
        cen, der, ref = kccat.read([p], sample=False)
        if [r[0] for r in cen] != ['A', 'B', 'C'] or [r[0] for r in der] != ['E']:
            bad.append(f'centres {[r[0] for r in cen]} derived {[r[0] for r in der]}')
        if sorted(r[0] for r in ref) != ['D', 'F', 'G', 'H']:
            bad.append(f'refused {sorted(r[0] for r in ref)}')
        cen2, _, _ = kccat.read([p], sample=True)
        if 'F' not in [r[0] for r in cen2]:
            bad.append('--sample did not take the sample row')
        absorbed, kept, dropped = kccat.cluster([r[2] for r in cen], RGB6, kccat.T2_SHIRTS // 4, 38)
        if absorbed.get(1) != 1 or len(kept) != 1 or kept[0][1] != 2 or dropped:
            bad.append(f'cluster: absorbed {absorbed} kept {[(k[0], k[1]) for k in kept]} dropped {len(dropped)}')
        _, kept1, dropped1 = kccat.cluster([r[2] for r in cen] + [kccat.to6('EEBA40')], RGB6, kccat.T2_SHIRTS // 4, 1)
        if len(kept1) != 1 or len(dropped1) != 1:
            bad.append('cap --n 1 did not drop the lighter cluster')
    finally:
        os.unlink(p)
    if bad:
        return False, '; '.join(bad)
    return True, ('fixed codes = own family; hue families (navy/sky/dark green/maroon/red/purple); source kinds: '
                  '3 official centres, 1 derived, 4 refused, --sample; absorb + merge + cap; 2 red twins')
