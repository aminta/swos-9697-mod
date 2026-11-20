"""4.3 the CPU market's obj4 pages (MC 20/11 ruling A): mkthook.check_pages asserts no empty page from MKTHOOK's page up
to the page of obj4's last LINKED byte (LEPatch.hi); the pages past it are trailing and patch.py's trim_tail (the one
trim, after p.save) drops them from the file. Green: MKTAGE half used, its later pages empty -> passes. Red twins: a zero
page planted BELOW the last linked byte (in MKTHOOK, in MKTAGE) -> AssertionError; a market build whose last linked byte
is below MKTAGE -> AssertionError. No exe needed (a stub of LEPatch's get / hi)."""
import os
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)
import mkthook  # noqa: E402
import swe  # noqa: E402
import swreg  # noqa: E402


class _P:
    def __init__(self, hi):
        self.d = bytearray(mkthook.page_end())
        self.hi = {4: hi}
        for a in range(swreg.MKTHOOK_AT, hi, 0x100):        # (every linked page holds bytes)
            self.d[a] = 0x90

    def get(self, objn, off, n):
        assert objn == 4
        return self.d[off:off + n]


def _run(p):
    old = swe.MARKET
    swe.MARKET = True
    env = {k: os.environ.pop(k) for k in list(os.environ) if k.endswith('_FORCE')}
    try:
        mkthook.check_pages(p)
    finally:
        swe.MARKET = old
        os.environ.update(env)


def _fails(p, what):
    try:
        _run(p)
    except AssertionError as e:
        return str(e)
    raise AssertionError(f'check_pages accepted {what}')


def test_mktpages_trailing():
    hi = swreg.MKTAGE_AT + 0x2CB7                           # (the 088157a market build: mkth3 ends at obj4+0x2B0B7)
    trailing = (mkthook.page_end() - (-(-hi // 0x1000)) * 0x1000) // 0x1000
    assert trailing >= 1, 'the case needs a trailing empty page'
    _run(_P(hi))
    p = _P(hi)
    a = swreg.MKTAGE_AT + 0x1000 & ~0xFFF                   # (a whole MKTAGE page below hi)
    p.d[a:a + 0x1000] = bytes(0x1000)
    m1 = _fails(p, 'an empty MKTAGE page below the last linked byte')
    p = _P(hi)
    a = swreg.MKTHOOK_AT + 0x1000 & ~0xFFF
    p.d[a:a + 0x1000] = bytes(0x1000)
    m2 = _fails(p, 'an empty MKTHOOK page')
    m3 = _fails(_P(swreg.MKTLOAD_END - 0x100), 'a market build ending below MKTAGE')
    assert 'below the last linked byte' in m1 and 'below the last linked byte' in m2 and 'below MKTAGE' in m3, (m1, m2, m3)
    return True, f'{trailing} trailing empty page(s) accepted; empty page at obj4+{swreg.MKTAGE_AT + 0x1000 & ~0xFFF:#x} / ' \
                 f'obj4+{swreg.MKTHOOK_AT + 0x1000 & ~0xFFF:#x} below the last byte refused; end below MKTAGE refused'
