"""4.3 goalslot.py: the name tables' de-duplication (goalslot.least: the code page's room, MC 26/11) matches exactly
the titles the full lists matched - gs_find is a substring search, so a title holding a dropped name holds the name
that made it redundant - and the friendly names (GS_FR) are no supercup / Coppa D name and hold none of them (a
friendly never takes another class); plus the friendly-scorers fix's calendar label (NZ: NATIONAL LGE, Enzo 25/11).
Red twin: a 'least' that drops a needed name (the last one) fails the equality. Host only."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, TOOLS)
import complist  # noqa: E402
import goalslot  # noqa: E402

LANGS = ('it', 'en', 'fr', 'de')


def _find(title, names):                # gs_find: ZF when the title holds one of the strings
    return any(n in title for n in names)


def _full(lang):
    """The names as 4.2 listed them (before least): the supercups' long + short, the Coppa D's."""
    import json
    sc = json.load(open(os.path.join(TOOLS, 'supercups2627.json')))
    s = [x.encode('latin-1') for k, v in sc.items() if not k.startswith('_') for x in (v['names'].get(lang) or v['names']['en'])]
    return s, [x.encode('latin-1') for x in goalslot.CD_NAMES]


def _titles(lang):
    s, cd = _full(lang)
    fr = goalslot.friendly_names(lang)
    pads = (b'', b' ', b'FINALE ', b' 1')
    return {p + x + q for x in s + cd + fr + [b'SERIE A', b'CHAMPIONS L.', b'COPPA ITALIA'] for p in pads for q in pads}


def test_least_same_matches():
    for lang in LANGS:
        s, cd = _full(lang)
        ls, lcd = goalslot.least(s), goalslot.least(cd)
        assert len(ls) <= len(s) and len(lcd) <= len(cd)
        for t in _titles(lang):
            assert _find(t, s) == _find(t, ls), (lang, t)
            assert _find(t, cd) == _find(t, lcd), (lang, t)


def test_least_red_twin():
    """A 'least' that drops a name no other one covers changes a match: the equality above can fail."""
    s, _ = _full('it')
    ls = goalslot.least(s)
    bad = ls[:-1]
    assert any(_find(t, ls) != _find(t, bad) for t in _titles('it'))


def test_friendly_names_apart():
    for lang in LANGS:
        s, cd = _full(lang)
        for f in goalslot.friendly_names(lang):
            assert not _find(f, s + cd), (lang, f)
            assert not any(f in x for x in s + cd), (lang, f)


def test_nz_label():
    for lang in LANGS:
        x = complist.fit_short('NL CHAMPIONSHIP', lang)
        assert x == 'NATIONAL LGE' and complist.px(x) <= complist.CAL_PX and 'CHAMPIONS' not in x
