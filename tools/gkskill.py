"""4.3 keeper skills (backlog-43 row 61): the ONE per-keeper test + the editor's seed (MC 22/11).

Engine design: internal/handoff/keeper-skills-43-design.md (Difficoltà); editor: shaved-keeper-editor-43.md.
- A keeper is RATED when any of his 7 skill values (the record's nibbles 1..7, bytes 28..31, value bits 0..2) is
  non-zero; an unrated keeper (all zero) plays by his price, as today. The match and the editor use the same routine
  `gk_rated` (MC 22/11: one function, not two); it is linked once in obj4 (keeper band when the engine is linked, else
  in STARS: `owner()`), the others call it by label (rel32 inside obj4, no fixup record).
- Seed (the editor, a keeper's first skill edit): (price + 3) / 7 in all 7 values, clamped 0..7 - the value the game's
  price path gives him (goalieSkill = (price + 3) / 7), so a seeded keeper plays as by price; key bits kept.

Routines (flat 32-bit):
  gk_rated  esi -> 38-byte player record: ZF = 1 when unrated (all 7 values zero); eax clobbered, nothing else
  gk_seed   esi -> record: an unrated keeper's 7 values = the seed; a rated one unchanged; all registers kept
"""

MASK = (0x07, 0x77, 0x77, 0x77)         # bytes 28..31: the 7 values (28's low nibble = skill 0; its high nibble and
                                        # every bit 3 (key) are not skill values)
RATED_ASM = r"""
gk_rated:                               ; esi -> record: ZF = 1 when all 7 skill values are zero (plays by price)
    mov eax, [esi + 28]
    and eax, 77777707h
    ret
"""
SEED_ASM = r"""
gk_seed:                                ; esi -> record: unrated -> the 7 values = min(7, (price + 3) / 7), keys kept
    pushad
    call gk_rated
    jnz .x
    movzx eax, byte [esi + 32]
    add eax, 3
    mov ecx, 7
    xor edx, edx
    div ecx
    cmp eax, 7
    jbe .c
    mov eax, 7
.c: imul eax, eax, 11111101h            ; the value in the 7 value nibbles (28 low, 29..31 both), 0 elsewhere
    or [esi + 28], eax                  ; (they were all zero: OR = put, the key bits / 28's high nibble kept)
.x: popad
    ret
"""


def rated(rec):
    """the reference of gk_rated (True = rated)"""
    return any(rec[28 + i] & m for i, m in enumerate(MASK))


def data_unrated():
    """(1c, Davide 23/11 = MC's rec) the converters' keeper zeroing ships WITH KEEPERS: on in GKSK=1 builds only (the
    data's keepers play like the original's - all seven values zero - unless a pack declares "keepers": "rated")"""
    import os
    return os.environ.get('GKSK') == '1'


def is_keeper(rec):
    return rec[26] >> 5 == 0


def unrate(rec):
    """a keeper's 7 values (and key bits) zeroed in place; 28's high nibble kept. True when something changed"""
    if not is_keeper(rec) or not any(rec[28:32]) or (rec[28] & 0x0F == 0 and not any(rec[29:32])):
        return False
    rec[28] &= 0xF0
    rec[29:32] = bytes(3)
    return True


def unrate_file(data):
    """a whole team file (2-byte count + 684-byte records): every keeper unrated when data_unrated(), else as it is"""
    if not data_unrated():
        return data
    d = bytearray(data)
    for i in range((len(d) - 2) // 684):
        for j in range(16):
            p = 2 + 684 * i + 76 + 38 * j
            q = d[p:p + 38]
            if unrate(q):
                d[p:p + 38] = q
    return bytes(d)


def seed_value(price):
    return min(7, (price + 3) // 7)


def seed(rec):
    """the reference of gk_seed"""
    rec = bytearray(rec)
    if not rated(rec):
        v = seed_value(rec[32])
        for i, m in enumerate(MASK):
            rec[28 + i] |= (v * 0x11) & m
    return rec


def owner():
    """who links gk_rated: 'engine' when Difficoltà's keeper band is linked, else 'stars' (the editor alone)"""
    try:
        import gkengine                 # (Difficoltà's module, when it exists)
    except ImportError:
        return 'stars'
    return 'engine' if gkengine.on() else 'stars'


def switch(p):
    """((obj, off), bit) of the keeper-skills GAMEPLAY switch (ON = bit set), or None while the engine's switch is not
    linked (the editor's keeper rows then stay white)"""
    if owner() != 'engine':
        return None
    import gkengine
    return gkengine.switch(p)


def rated_label():
    import gkengine
    return gkengine.LABELS['gk_rated']


# the panel's keeper rows, per exe language: 16-byte slots (<= 15 characters + 0), the record's skill order
# (passing = distribution, shooting = kick distance, heading = high balls, tackling = 1v1, ball control = handling,
#  speed = dive, finishing = reflexes); each as long as the game's own longest skill name at most (GESCHWINDIGKEIT)
NAMES = {
    'en': ('DISTRIBUTION', 'KICKING', 'HIGH BALLS', 'ONE ON ONE', 'HANDLING', 'DIVING', 'REFLEXES'),
    'it': ('RILANCIO', 'RINVIO', 'USCITE ALTE', 'UNO CONTRO UNO', 'PRESA', 'TUFFO', 'RIFLESSI'),
    'fr': ('RELANCE', 'DEGAGEMENT', 'JEU AERIEN', 'UN CONTRE UN', 'PRISE DE BALLE', 'PLONGEON', 'REFLEXES'),
    'de': ('ABWURF', 'ABSTOSS', 'HOHE BAELLE', 'EINS GEGEN EINS', 'FANGEN', 'HECHTSPRUNG', 'REFLEXE'),
}
SLOT = 16


def names_asm(lang):
    n = NAMES[lang]
    assert all(len(x) < SLOT and all(c.isupper() or c == ' ' for c in x) for x in n), n
    return 'st_gkn:\n' + ''.join(f"    db '{x}', 0\n    times {SLOT - len(x) - 1} db 0\n" for x in n)
