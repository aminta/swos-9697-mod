"""MC 5980: the game's team strength (obj1 cseg_8F66C) on the built exe under Unicorn. It counts D0 reserves from
place 11 with no bound: with a bench of 7 / 12 / 15 it read past the 16 places of +3Ch and wrote a price through the
byte found there, into the next team record. benchx bx_strcap caps it at 5. Red twin: the game's own instruction put
back -> a write outside the 684-B record. 0..5 reserves: the same strength either way."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from le import LE                                                       # noqa: E402

EXE = os.environ.get('HT_STRCAP_EXE') or os.path.expanduser('~/swos-mod/c/S-STRCAP/SWOS/ITALIAN.EXE')
FN, SITE = 0x7F4C0, 0x7F4D8
REC, SIZE, STACK, STOP = 0x8000000, 684, 0x9000000, 0x9100000


def run(exe, n, uncapped):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_MEM_WRITE
    from unicorn.x86_const import UC_X86_REG_ESP
    le = LE(open(exe, 'rb').read())
    u = Uc(UC_ARCH_X86, UC_MODE_32)
    base = {o.idx: 0x1000000 * o.idx for o in le.objs}     # (the loader places them; the file's bases overlap)
    for o in le.objs:
        u.mem_map(base[o.idx], (o.vsize + 0xFFF) & ~0xFFF)
        u.mem_write(base[o.idx], le.obj_bytes(o.idx))
    ref = {}
    for f in le.fixups():
        sobj, soff, typ, tobj, toff = f[:5]
        a, t = base[sobj] + soff, base[tobj] + (toff or 0)
        if typ & 0xF == 7:
            u.mem_write(a, struct.pack('<I', t))
        elif typ & 0xF == 8:
            u.mem_write(a, struct.pack('<i', t - (a + 4)))
        if sobj == 1:
            ref[soff] = t
    b1 = base[1]
    d0 = ref[0x7F4D4]
    d6 = d0 + 24                                                    # (D0..D7, then A0)
    a0 = d0 + 32
    if uncapped:
        u.mem_write(b1 + SITE, b'\x66\xa3' + struct.pack('<I', d6))
    u.mem_map(REC, 0x10000)
    u.mem_map(STACK, 0x10000)
    u.mem_map(STOP, 0x1000)
    rec = bytearray(SIZE)
    rec[0x19] = 0                                                   # (controls: not a human's)
    rec[0x3B] = 1
    rec[0x3C:0x4C] = bytes(range(16))
    for i in range(16):
        p = 0x4C + 38 * i
        for k in range(38):                                         # (bytes that read as places: 16.. = the next record)
            rec[p + k] = (16 + i + k) & 0x3F
        rec[p + 26] = (i % 8) << 5 if i else 0                      # (positions; player 0 the goalkeeper)
        rec[p + 27] = 0                                             # (no card, no injury)
        rec[p + 28:p + 33] = bytes((0x77, 0x77, 0x77, 40 + i % 8, 40 + i % 8))     # (skills and price: not 0)
    u.mem_write(REC, bytes(rec))
    u.mem_write(a0, struct.pack('<I', REC))
    u.mem_write(d0, struct.pack('<H', n))
    bad = []

    def w(uc, acc, addr, size, val, user):
        if REC <= addr < REC + 0x10000 and not addr + size <= REC + SIZE:
            bad.append(addr - REC)
    u.hook_add(UC_HOOK_MEM_WRITE, w)
    sp = STACK + 0x8000
    u.mem_write(sp, struct.pack('<I', STOP))
    u.reg_write(UC_X86_REG_ESP, sp)
    u.emu_start(b1 + FN, STOP, count=2000000)
    return struct.unpack('<H', u.mem_read(d0, 2))[0], sorted(set(bad))


def test_strcap():
    if not os.path.isfile(EXE):
        return True, f'SKIP: {EXE} missing (HT_STRCAP_EXE)'
    try:
        import unicorn                                               # noqa: F401
    except ImportError:
        return True, 'SKIP: no unicorn (internal/hosttest/.venv)'
    errs, info = [], []
    for n in (0, 1, 3, 5):
        a, b = run(EXE, n, False), run(EXE, n, True)
        if a != b or a[1]:
            errs.append(f'{n} reserves: capped {a} != the game\'s {b}')
        info.append(f'{n}={a[0]}')
    five = run(EXE, 5, False)[0]
    for n in (7, 12, 15):
        a, b = run(EXE, n, False), run(EXE, n, True)
        info.append(f'{n}: {a[0]} (uncapped {b[0]}, writes outside at {b[1][:4]})')
        if a[1] or a[0] != five:
            errs.append(f'{n} reserves: {a} (want {five}, no write outside)')
        if n >= 7 and not b[1]:
            errs.append(f'{n} reserves, uncapped: no write outside - the twin cannot tell')
    return not errs, '; '.join(errs + info)


if __name__ == '__main__':
    print(*test_strcap())
