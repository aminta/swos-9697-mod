"""POSITION TRAITS: trhead's per-exe cache (MC 26/11 via Regia: trhead.find read setpieces.FOUND by id(p) and
difficulty.SYMS, the last patch run's - in one process building two languages a freed patch object's id comes back for
the next language's, and SYMS is the previous exe's). trhead now keeps setpieces' sites + difficulty's A6_ per patch
object (weakref.WeakKeyDictionary, filled by trhead.patch right after setpieces' pass on that object) and otherwise finds
them on the exe itself.

Two languages in one process (the original IT and EN exes; their obj1 / obj2 differ):
- green: each exe's DIST0 / DIST1 / HK / TOP_O = a fresh trhead.find on that exe, through the patch-run path
  (SP_SITES filled as trhead.patch does) and through the plain path;
- stale state planted as a reused id would leave it (setpieces.FOUND[id(EN)] = IT's sites, difficulty.SYMS A6_ = IT's):
  trhead.find(EN) still = EN's (DIST0 must hold);
- red twin: the old lookup (setpieces.FOUND.get(id(p)) or find) returns IT's sites for EN - the case the old code had;
- the cache holds no dead exe (weak keys)."""
import gc
import os
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
ORIG = os.path.join(TOOLS, '..', 'orig')


def test_trhead_cache_two_languages():
    import difficulty as df
    import lepatch
    import setpieces as sp
    import trhead
    exe = {lang: os.path.join(ORIG, f'{name}.EXE') for lang, name in (('it', 'ITALIAN'), ('en', 'ENGLISH'))}
    keep_found, keep_syms, keep_sites = dict(sp.FOUND), dict(df.SYMS), dict(trhead.SP_SITES)
    try:
        sp.FOUND.clear()
        trhead.SP_SITES.clear()
        df.SYMS.pop('A6_', None)
        fresh, sites, a6 = {}, {}, {}
        for lang, f in exe.items():                     # (the plain path: nothing cached)
            o = lepatch.LEPatch(f)
            out, c = trhead.find(o)
            fresh[lang] = dict(out, **c)
            sites[lang], a6[lang] = sp.find(o), df.find(o)[1]['A6_']
        assert fresh['it']['DIST0'] != fresh['en']['DIST0'] and sites['it'] != sites['en'], \
            ('the two languages must differ for the case to mean anything', fresh)
        for lang, f in exe.items():                     # (the patch-run path, one process, IT then EN)
            p = lepatch.LEPatch(f)
            sp.FOUND.clear()
            sp.FOUND[id(p)] = sp.find(p)                # (setpieces._sym)
            trhead.SP_SITES[p] = {'sp': sp.FOUND[id(p)], 'a6': a6[lang]}   # (trhead.patch)
            out, c = trhead.find(p)
            assert dict(out, **c) == fresh[lang], (lang, 'patch path', dict(out, **c), fresh[lang])
            del p
        gc.collect()
        assert len(trhead.SP_SITES) == 0, ('the cache keeps a dead exe', len(trhead.SP_SITES))
        q = lepatch.LEPatch(exe['en'])                  # (a reused id's leftovers: IT's sites under EN's id, IT's A6_)
        sp.FOUND.clear()
        sp.FOUND[id(q)] = sites['it']
        df.SYMS['A6_'] = a6['it']
        out, c = trhead.find(q)
        assert dict(out, **c) == fresh['en'], ('stale IT state leaked into EN', dict(out, **c), fresh['en'])
        old = sp.FOUND.get(id(q)) or sp.find(q)         # (red twin: the lookup before the fix)
        assert old == sites['it'] != sites['en'], 'red twin: the old id(p) lookup must return the other language\'s sites'
        return True, (f"IT DIST0 {fresh['it']['DIST0']:#x} / EN {fresh['en']['DIST0']:#x}: patch path = plain path per "
                      f"language in one process; EN with IT's leftovers (FOUND by id, SYMS A6_) still EN's; red twin: the "
                      f"old id lookup gives IT's sites; no dead exe cached")
    finally:
        sp.FOUND.clear()
        sp.FOUND.update(keep_found)
        df.SYMS.clear()
        df.SYMS.update(keep_syms)
        trhead.SP_SITES.clear()
        trhead.SP_SITES.update(keep_sites)
