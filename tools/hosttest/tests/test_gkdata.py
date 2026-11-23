"""4.3 KEEPERS data (Davide 23/11, 1c = MC's rec): in GKSK=1 builds the converters' keepers are unrated (all seven
values 0, as the original game's), in the same change that ships the KEEPERS row; GKSK unset = the data as before.
- gkskill.unrate: a keeper's bytes 28..31 values + key bits zeroed, 28's high nibble kept; an outfield player untouched;
- c1c2.level_player (Serie C1/C2, calibrate packs, Mitropa / FA Cup, Africa, NZ): a keeper's values stay 0 whatever the
  step (the price still steps); off = the old stepping (red twin: a step on a zero keeper rates him);
- Pack._keepers: every keeper of a pack unrated; "keepers": "rated" = all rated or the build stops (all or none, MC
  22/11); off = nothing touched;
- unrate_file: a whole team file."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import gkskill
import c1c2
import mkseason


def rec(pos, b28=0x03, rest=(0x56, 0xA4, 0x71), price=20):
    q = bytearray(38)
    q[26] = pos << 5
    q[28] = b28
    q[29:32] = bytes(rest)
    q[32] = price
    return q


def env(on):
    if on:
        os.environ['GKSK'] = '1'
    else:
        os.environ.pop('GKSK', None)


def team(players):
    r = bytearray(684)
    for j, q in enumerate(players):
        r[76 + 38 * j:76 + 38 * (j + 1)] = q
    return r


class FakePack(mkseason.Pack):
    def __init__(self, meta):
        self.meta = meta

    def log(self, s):
        pass


def test_unrate():
    q = rec(0, b28=0x93)
    assert gkskill.unrate(q) and q[28] == 0x90 and q[29:32] == bytes(3) and q[32] == 20
    assert not gkskill.rated(q)
    assert not gkskill.unrate(q)                                 # already unrated: no change
    o = rec(3)
    assert not gkskill.unrate(o) and o == rec(3)                 # outfield: untouched


def test_level_player_keeper():
    for on in (True, False):
        env(on)
        r = bytearray(76) + rec(0, 0, (0, 0, 0), 10)
        c1c2.level_player(r, 76, 2)
        q = r[76:]
        assert q[32] == 14
        assert gkskill.rated(q) == (not on), (on, q.hex())   # (off: the old step rates a zero keeper - the red twin)
        r = bytearray(76) + rec(0)
        c1c2.level_player(r, 76, 1)
        assert gkskill.rated(r[76:]) == (not on)
        r = bytearray(76) + rec(5, 0x02, (0x22, 0x22, 0x22))
        c1c2.level_player(r, 76, 1)
        assert r[76 + 29] == 0x33                               # outfield: stepped either way
    env(False)


def test_pack_keepers():
    gk, out = rec(0), rec(4)
    data = bytes(2) + bytes(team([gk, out] + [rec(4)] * 14))
    env(True)
    o = {1: data}
    FakePack({'id': 't'})._keepers(o)
    t = o[1][2:]
    assert not gkskill.rated(t[76:114]) and t[114:152] == out
    o = {1: data}
    FakePack({'id': 't', 'keepers': 'rated'})._keepers(o)       # all rated: kept
    assert o[1] == data
    mixed = bytes(2) + bytes(team([gk, rec(0, 0, (0, 0, 0))] + [rec(4)] * 14))
    try:
        FakePack({'id': 't', 'keepers': 'rated'})._keepers({1: mixed})
        raise AssertionError('mixed rated / unrated keepers accepted')
    except mkseason.PackError:
        pass
    try:
        FakePack({'id': 't', 'keepers': 'yes'})._keepers({1: data})
        raise AssertionError('"keepers": "yes" accepted')
    except mkseason.PackError:
        pass
    env(False)
    o = {1: data}
    FakePack({'id': 't'})._keepers(o)
    assert o[1] == data                                          # GKSK unset: untouched


def test_unrate_file():
    d = b'\x00\x02' + bytes(team([rec(0)] + [rec(4)] * 15)) + bytes(team([rec(0)] + [rec(6)] * 15))
    env(True)
    u = gkskill.unrate_file(d)
    assert not gkskill.rated(u[2 + 76:2 + 114]) and not gkskill.rated(u[2 + 684 + 76:2 + 684 + 114])
    assert sum(a != b for a, b in zip(u, d)) == 8
    env(False)
    assert gkskill.unrate_file(d) == d


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            f()
            print('PASS', n)
