"""The release exes the team-cache gates read (test_tc_fixups, test_tc_cap): TC_REL=dir if set; else the c/REL43* / REL42*
that holds the 4 CD and the 4 GOG exes, the one built from this checkout's HEAD first (its SRC_STAMP.json sha), then the
newest (mtime) - c/REL43int no longer wins by name (Regia 28/11: a stale REL43int from 23/11 fed a pre-room21 log), + its
swospp/ exes, or the newest REL4x's that has them. stamp(d) / same_build(a, b): the SRC_STAMP sha, so a gate reads another
dir's build.log only when it is the same source (the swospp dir's log carries its CD / GOG lines too)."""
import glob
import json
import os
import subprocess

C = os.path.join(os.path.expanduser('~'), 'swos-mod', 'c')
ORIG = os.path.join(os.path.expanduser('~'), 'swos-mod', 'orig')
LANGS = ('ITALIAN.EXE', 'ENGLISH.EXE', 'FRENCH.EXE', 'GERMAN.EXE')


def release():
    """-> (dir, [exe paths: 4 CD, 4 GOG], [SWOS++ exe paths], swospp dir) or (None, [], [], None)"""
    if os.environ.get('TC_REL'):
        dirs = [os.environ['TC_REL']]
    else:
        dirs = sorted(glob.glob(os.path.join(C, 'REL43*')) + glob.glob(os.path.join(C, 'REL42*')), key=os.path.getmtime, reverse=True)
        head = _head()
        dirs = [d for d in dirs if head and stamp(d) == head] + [d for d in dirs if not (head and stamp(d) == head)]
    full = lambda d: [os.path.join(d, s, f) for s in ('SWOS', 'gog') for f in LANGS]
    rel = next((d for d in dirs if all(os.path.exists(p) for p in full(d))), None)
    if rel is None:
        return None, [], [], None
    spp = lambda d: sorted(glob.glob(os.path.join(d, 'swospp', '*.EXE')) + glob.glob(os.path.join(d, 'swospp', 'gog', '*.EXE')))
    sd = next((d for d in [rel] + dirs if spp(d)), None)
    return rel, full(rel), spp(sd) if sd else [], sd


def _head():
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        return subprocess.run(['git', '-C', here, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() or None
    except Exception:
        return None


def stamp(d):
    """the git sha d was built from (buildrel.sh's SRC_STAMP.json), None without one"""
    try:
        return json.load(open(os.path.join(d, 'SRC_STAMP.json'))).get('sha')
    except Exception:
        return None


def same_build(a, b):
    return a == b or (stamp(a) is not None and stamp(a) == stamp(b))


def originals():
    return [p for p in (os.path.join(ORIG, f) for f in LANGS) if os.path.exists(p)]
