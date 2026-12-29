"""5.0 cavg0.py (MC 6409): the replacement player's mean (cseg_567B5) with no player of the sold man's position among the club's 16.

    CAVG_EXE=<built exe, cavg0 linked> CAVG_TWIN=<the same game without it> python3 tools/hosttest/tests/test_cavg0.py     (DATA/ beside CAVG_EXE)

Unicorn over the routine itself (its entry to the clamp of mean / 3), GetPlayerAtIndex answered from the real team files:
- EVERY reserve of the world whose position none of his club's 16 has: the twin divides by 0 (red), the patched exe gives min(price / 3, 15);
- EVERY one of the 16 of every club: patched == twin, the pseudo registers D0..D7 and A0 byte for byte (a normal purchase is the same)."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..')
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(TOOLS, 'cpumarket'))
import emu                                                      # noqa: E402
import prevslot                                                 # noqa: E402
from unicorn import Uc, UcError, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_INTR  # noqa: E402
from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EIP      # noqa: E402

B1, B2, B3, B4 = 0x100000, 0x400000, 0xA00000, 0xC00000
REC, STACK, HALT = 0x1800000, 0x1900000, 0x1A00000


class Routine:
    def __init__(self, exe):
        self.exe = exe
        d1, d2, le = emu.relocate(exe, B1, B2, B3, B4)
        o1 = bytes(le.obj_bytes(1))
        end = [x for x in re.finditer(rb'\x66\x83\x3D....\x0F\x76\x09\x66\xC7\x05....\x0F\x00', o1, re.S)
               if o1[x.start() - 0x50:x.start()].count(b'\x66\xBB\x03\x00\x66\xF7\xF3') == 1]
        assert len(end) == 2, ('the two clamps', [hex(x.start()) for x in end])
        self.stop = B1 + end[0].end()
        st = [x for x in re.finditer(rb'\x66\xA1....\x66\xA3....\x66\xA1....\x66\x39\x05....\x74\x09\x66\xC7\x05....\x10\x00', o1[:end[0].start()], re.S)]
        assert st and end[0].start() - st[-1].start() < 0x180, 'the entry'
        a = st[-1].start()
        self.entry = B1 + a
        u32 = lambda o: struct.unpack_from('<I', d1, o)[0]
        self.num, self.d1, self.sel, self.d5 = u32(a + 2), u32(a + 8), u32(a + 14), u32(a + 21)
        call = o1.index(b'\xE8', a + 0x60)
        self.get = B1 + call + 5 + struct.unpack_from('<i', d1, call + 1)[0]
        self.a0 = u32(o1.index(b'\x8B\x35', call) + 2)
        self.a3 = u32(o1.index(b'\x8B\x35', a + 0x30) + 2)
        self.regs = self.d1 - 4                                 # (D0, D1 .. D7, A0..: 4 B each from D0)
        mu = self.mu = Uc(UC_ARCH_X86, UC_MODE_32)
        for base, img in ((B1, d1), (B2, d2), (B3, le.img3), (B4, le.img4)):
            if img is not None:
                mu.mem_map(base, (len(img) + 0x1FFFF) & ~0xFFFF)
                mu.mem_write(base, img)
        for base in (REC, STACK, HALT):
            mu.mem_map(base, 0x10000)
        mu.hook_add(UC_HOOK_CODE, self.answer, None, self.get, self.get)
        self.fault = None
        mu.hook_add(UC_HOOK_INTR, self.intr)

    def intr(self, mu, n, user):
        self.fault = mu.reg_read(UC_X86_REG_EIP)               # (the divide error: 0 or, with no handler, the double fault 8)
        mu.emu_stop()

    def answer(self, mu, addr, size, user):
        j = struct.unpack('<H', mu.mem_read(self.d1, 2))[0]
        assert j < 16, j
        mu.mem_write(self.a0, struct.pack('<I', REC + 38 * j - 0x4C + 0x100))
        esp = mu.reg_read(UC_X86_REG_ESP)
        mu.reg_write(UC_X86_REG_ESP, esp + 4)
        mu.reg_write(UC_X86_REG_EIP, struct.unpack('<I', mu.mem_read(esp, 4))[0])

    def run(self, sixteen, man):
        mu = self.mu
        mu.mem_write(REC + 0x100, b''.join(sixteen))
        mu.mem_write(REC + 0x800, man)
        mu.mem_write(self.regs, bytes(0x40))
        mu.mem_write(self.sel, struct.pack('<H', 1))
        mu.mem_write(self.d5, struct.pack('<H', 2))             # (a CPU club)
        mu.mem_write(self.a3, struct.pack('<I', REC + 0x800 - 0x4C))
        mu.reg_write(UC_X86_REG_ESP, STACK + 0x8000)
        self.fault = None
        mu.emu_start(self.entry, self.stop, count=20000)
        eip = mu.reg_read(UC_X86_REG_EIP)
        if eip != self.stop and bytes(mu.mem_read(eip, 3)) == b'\x66\xF7\x35':  # (stopped on the `div word [count]`: the divide error)
            self.fault = eip
        if self.fault:
            return None
        assert mu.reg_read(UC_X86_REG_EIP) == self.stop, (hex(mu.reg_read(UC_X86_REG_EIP)), self.fault, self.exe, man[3:26])
        return bytes(mu.mem_read(self.regs, 0x40))


def main():
    exe, twin = os.environ['CAVG_EXE'], os.environ['CAVG_TWIN']
    data = os.environ.get('CAVG_DATA') or os.path.join(os.path.dirname(exe), 'DATA')
    new, old = Routine(exe), Routine(twin)
    d2 = new.regs + 8                                           # D2: mean / 3, clamped
    reds = same = 0
    clubs = set()
    for f, b in prevslot.team_files(data).items():
        xp = os.path.join(data, f'XTW5.{f:03d}')
        x = open(xp, 'rb').read() if os.path.exists(xp) else None
        for o in range((len(b) - 2) // 684):
            r = b[2 + o * 684:2 + (o + 1) * 684]
            sixteen = [r[76 + 38 * j:114 + 38 * j] for j in range(16)]
            for man in sixteen:
                p, q = new.run(sixteen, man), old.run(sixteen, man)
                assert p is not None and p == q, ('a normal purchase differs', f, o, man[3:26])
                same += 1
            if x is None or o >= (x[0] << 8 | x[1]):
                continue
            have = {s[26] >> 5 for s in sixteen}
            for j in range(x[2]):
                man = x[3 + (o * x[2] + j) * 38:3 + (o * x[2] + j + 1) * 38]
                if not man[3] or man[26] >> 5 in have:
                    continue
                assert old.run(sixteen, man) is None and old.fault - B1 in range(old.stop - B1 - 0x80, old.stop - B1), ('the twin does not divide by 0', f, o, man[3:26], old.fault)
                p = new.run(sixteen, man)
                assert p is not None, ('the patched routine still divides by 0', f, o, man[3:26])
                got, want = struct.unpack_from('<H', p, d2 - new.regs)[0], min(man[32] // 3, 15)
                assert got == want, ('the quality', man[3:26], got, want)
                reds += 1
                clubs.add((f, o))
    assert reds and same, (reds, same)
    print(f'PASS cavg0: {reds} reserves in {len(clubs)} clubs (twin: divide by 0; patched: min(price / 3, 15)); {same} purchases among the 16 identical')
    return 0


if __name__ == '__main__':
    sys.exit(main())
