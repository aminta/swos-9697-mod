"""43-uibuild (Regia 30/11, 17a smoke on REL43g40): SWOSTEST_UI=en/fr/de on a release dir c/RELxx/SWOS (all four exes).
(1) foreign_exe() goes through ui_dir: the foreign / national buy and the sale run the UI language's exe on the -j1 path too
(the server's: they read SWOSTEST_BUILD raw -> 'the exe launched is it'). (2) rel_dir_of finds the release's build.log
from the ui_build copy run -jN passes as SWOSTEST_BUILD (SWOSTEST_BUILD_SRC): world_roundtrip takes its release path
(it fell to the W128B test world). Red twins: the raw dir (old foreign_exe) runs ITALIAN; without SWOSTEST_BUILD_SRC
the copy has no build.log."""
import os
import shutil
import sys
import tempfile

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOLS)

ENV = ('SWOSTEST_BUILD', 'SWOSTEST_BUILD_SRC', 'FOREIGNBUY_BUILD', 'W8485_BUILD')


def test_harness_uibuild():
    import swostest as T
    errs = []
    tmp = tempfile.mkdtemp(prefix='huib')
    keep = (T.UI, T.UI_ORIG, T.WORK, {k: os.environ.get(k) for k in ENV})
    try:
        rel = os.path.join(tmp, 'RELT')
        b = os.path.join(rel, 'SWOS')
        os.makedirs(os.path.join(b, 'DATA'))
        for stem in ('ITALIAN', 'ENGLISH', 'FRENCH', 'GERMAN'):
            open(os.path.join(b, stem + '.EXE'), 'wb').write(b'MZ ' + stem.encode())
        open(os.path.join(b, 'DATA', 'POOL05.DAT'), 'wb').write(b'pool')
        open(os.path.join(rel, 'build.log'), 'w').write('RELT = 0000000\n')
        T.UI, T.UI_ORIG, T.WORK = 'en', 'ENGLISH.EXE', os.path.join(tmp, 'work')
        for k in ENV:
            os.environ.pop(k, None)
        exe = lambda d: open(os.path.join(d, 'ITALIAN.EXE'), 'rb').read()
        # -j1 (server): SWOSTEST_BUILD = the release dir itself
        os.environ['SWOSTEST_BUILD'] = b
        d = T.foreign_exe()
        if not d or exe(d) != b'MZ ENGLISH':
            errs.append(f'-j1: foreign_exe runs {exe(d) if d else None}, not ENGLISH')
        if exe(T.foreign_src()) != b'MZ ITALIAN':
            errs.append('red twin (raw dir) not told apart')
        if T.rel_dir_of(T.foreign_src()) != b:
            errs.append(f'-j1: rel_dir_of {T.rel_dir_of(T.foreign_src())} != {b}')
        # -jN: run_parallel passes the ui copy as SWOSTEST_BUILD, its source as SWOSTEST_BUILD_SRC
        os.environ['SWOSTEST_BUILD'] = d
        if T.rel_dir_of(T.foreign_src()) is not None:
            errs.append('red twin (no SWOSTEST_BUILD_SRC): the copy found a build.log')
        os.environ['SWOSTEST_BUILD_SRC'] = b
        if T.rel_dir_of(T.foreign_src()) != b:
            errs.append(f'-jN: rel_dir_of {T.rel_dir_of(T.foreign_src())} != {b}')
        if exe(T.foreign_exe()) != b'MZ ENGLISH':
            errs.append('-jN: foreign_exe not ENGLISH')
        if T.rel_dir_of(os.path.join(tmp, 'other')) is not None:
            errs.append('rel_dir_of: an unrelated dir took SWOSTEST_BUILD_SRC')
    finally:
        T.UI, T.UI_ORIG, T.WORK = keep[0], keep[1], keep[2]
        for k, v in keep[3].items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)
    return not errs, '; '.join(errs) or ('foreign_exe -> the UI exe on -j1; rel_dir_of finds build.log via SWOSTEST_BUILD_SRC on -jN; red twins caught')


if __name__ == '__main__':
    print(test_harness_uibuild())
