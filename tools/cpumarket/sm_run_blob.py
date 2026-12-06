#!/usr/bin/env python3
"""sm_run through MARKET.BIN, in Unicorn (MC 13/11 option B, condition 6): the engine's market-check, run on the blob
as the exe loads it.

    internal/hosttest/.venv/bin/python tools/cpumarket/sm_run_blob.py <sm_run's arguments>

- the exe's own loader: tools/mkthook.c's mkt_load + tools/swefile.c (the engine's file layer), linked by cobj.link
  as patch.py links them, reads MARKET.BIN through int 21h (a DOS of this file's own: reads, and the writes NAME.MKT's save makes) into the market
  alloc and returns the entry table;
- the driver: the engine's tests/market/sm_run.c, unchanged, built for the i486 by blobhost/sm_run_blob.c, which sends
  every sm_* / swc_* call through that table (it links nothing of the market: ld.lld would fail);
- its libc (blobhost/shim.c): files, printf / scanf, getenv, exit as int 0x80 hypercalls served here.
So `sh tests/market/check.sh "$PWD/tools/cpumarket/sm_run_blob.sh" ...` is market-check through the blob: the same
goldens, byte for byte.

Environment: SCE_DIR (the engine checkout, default ~/sce-wt/market), MKT_BIN (a MARKET.BIN; default: built from
SCE_DIR by mkmarketbin.py into the cache), plus sm_run's own SM_RUN_* variables (passed through getenv)."""
import os
import re
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)

SCE = os.path.expanduser(os.environ.get('SCE_DIR', '~/sce-wt/market-v43m'))   # (the vendored header's engine,
#   MARKET_SHA fa4fc5c = ABI 12, NAME.MKT format 6's host tail (4.3 xlist, MC 28/11; was 8ab788b in ~/sce-wt/market-v43l): a
#   detached worktree pinned there, so the blob never follows the moving market branch)
CACHE = os.path.expanduser(os.environ.get('MKT_CACHE', '~/swos-mod/internal/swostest/mktbin'))

LOADER_AT, DATA_AT, ALLOC_AT = 0x00100000, 0x00200000, 0x00400000
ALLOC_CAP = 0x00400000
ALLOC2_AT, ALLOC2_CAP = 0x00800000, 0x00800000   # (a second block, as DOS/4GW gives: A3's scratch beside the market's, 29/11)
DRIVER_AT = 0x01000000
HEAP_AT, HEAP_END = 0x02000000, 0x0E000000
STR_AT, STACK_AT, RET = 0x0E000000, 0x0F000000, 0x0FFF0000
MEM_END = 0x10000000

DRIVER_FLAGS = ['-target', 'i686-unknown-none-elf', '-march=i486', '-ffreestanding', '-fno-pic', '-fno-pie', '-O1',
                '-fno-stack-protector', '-mno-sse', '-mno-mmx', '-fno-builtin', '-fno-asynchronous-unwind-tables',
                '-nostdlibinc', f'-DBH_HEAP={HEAP_AT:#x}u', f'-DBH_HEAP_END={HEAP_END:#x}u']

MKT_ERR = {0: 'ok', -1: 'MKT_E_OPEN', -2: 'MKT_E_SHORT', -3: 'MKT_E_HEAD', -4: 'MKT_E_ABI', -5: 'MKT_E_ROOM',
           -6: 'MKT_E_LONG', -7: 'MKT_E_FNV', -8: 'MKT_E_REL', -9: 'MKT_E_TABLE', -16: 'MKT_E_ALLOC', -17: 'MKT_E_SMW',
           -18: 'MKT_E_SRC', -19: 'MKT_E_INIT', -20: 'MKT_E_PID', -21: 'MKT_E_NOMKT', -22: 'MKT_E_MKT',
           -23: 'MKT_E_PAIR', -24: 'MKT_E_LEG'}


def _key(srcs):
    """the cache key: the sources' CONTENTS (15/11: keyed by mtimes, a checkout of another engine commit with newer
    file times reused a stale driver - the blob runner then ran the old sm_run.c); 12 hex digits in the file name, so
    runs on different engine checkouts never overwrite each other's build"""
    import hashlib
    h = hashlib.sha1()
    for s in srcs:
        h.update(os.path.basename(s).encode() + b'\0' + open(s, 'rb').read() + b'\0')
    return h.hexdigest()[:12]


def driver_elf():
    """blobhost's sm_run, linked at DRIVER_AT (cached by its sources' contents)"""
    bh = os.path.join(HERE, 'blobhost')
    srcs = [os.path.join(bh, f) for f in ('sm_run_blob.c', 'shim.c')] + \
        [os.path.join(bh, 'include', f) for f in os.listdir(os.path.join(bh, 'include'))] + \
        [os.path.join(SCE, 'tests/market/sm_run.c'), os.path.join(SCE, 'market/swosmarket.h'),
         os.path.join(SCE, 'market/sm_rules.h'), os.path.join(SCE, 'format/swc_format.h'), __file__]
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, f'sm_run_blob-{_key(srcs)}.elf')
    if not os.path.exists(out):
        inc = ['-I' + os.path.join(bh, 'include'), '-I' + os.path.join(SCE, 'market'), '-I' + os.path.join(SCE, 'format'),
               '-I' + os.path.join(SCE, 'tests/market')]
        objs = []
        for src in ('sm_run_blob.c', 'shim.c'):
            o = os.path.join(CACHE, src[:-2] + f'.{os.getpid()}.o')
            subprocess.run(['clang', *DRIVER_FLAGS, *inc, '-c', os.path.join(bh, src), '-o', o], check=True)
            objs.append(o)
        tmp = out + f'.{os.getpid()}'
        subprocess.run(['ld.lld', '-m', 'elf_i386', '-static', '-nostdlib', '--no-undefined', f'--image-base={DRIVER_AT:#x}',
                        '-e', 'main', '-o', tmp, *objs], check=True)
        for o in objs:
            os.remove(o)
        os.replace(tmp, out)
    return open(out, 'rb').read()


def market_bin():
    if os.environ.get('MKT_BIN'):
        return os.environ['MKT_BIN']
    import mkmarketbin
    os.makedirs(CACHE, exist_ok=True)
    objs = mkmarketbin.objects(SCE)
    out = os.path.join(CACHE, f'MARKET-{_key(objs + [os.path.join(HERE, "mkmarketbin.py")])}.BIN')
    if not os.path.exists(out):
        tmp = os.path.join(CACHE, f'MARKET-tmp{os.getpid()}.BIN')
        mkmarketbin.write(objs, tmp)
        os.replace(tmp, out)
        os.replace(os.path.splitext(tmp)[0] + '.syms.json', os.path.splitext(out)[0] + '.syms.json')
    return out


class _Rec:
    class le:
        page_size = 0x100000

    def __init__(self):
        self.mem, self.ptrs, self.rels = {}, [], []

    def put(self, objn, off, data):
        for i, b in enumerate(data):
            self.mem[off + i] = b

    def add_ptr(self, objn, off, tobj, toff):
        self.ptrs.append((off, toff))

    def add_rel(self, objn, off, tobj, toff):
        self.rels.append((objn, off, tobj, toff))


ROOTS = ['mkt_load', 'mkt_start', 'mkt_home', 'mkt_hptr', 'mkt_stop', 'mkt_records', 'mkt_ctx', 'mkt_err', 'mkt_handle', 'mkt_line',
         'mkt_new_in', 'mkt_save_car', 'mkt_item', 'mkt_profile', 'mkt_seed_force',
         'mkt_load_car', 'mkt_restart_in', 'mkt_from_mkt', 'mkt_from', 'mkt_load_rc', 'mkt_load_fnv', 'mkt_boxes', 'mkt_mk', 'mkt_wbuf',
         'mkt_car_hash', 'mkt_car_mem', 'mkt_wait', 'mkt_waits', 'mkt_waitp', 'mkt_rowseen', 'mkt_frame', 'mkt_names', 'mkt_h3_team',
         'mkt_sweep', 'mkt_h3_sweep', 'mkt_sw_rec', 'mkt_sw_n', 'mkt_sw_ct', 'mkt_sweep_one',
         'mkt_job_begin', 'mkt_job_end', 'mkt_job', 'mkt_job_team', 'mkt_buy', 'mkt_buy_end', 'mkt_sale', 'mkt_callup',
         'mkt_sale_pick', 'mkt_deal', 'mkt_leg', 'mkt_h3_xtra', 'mkt_h3_xjob', 'mkt_h3_xwage', 'mkt_age']
HOST_ONLY = ('mkt_sw_rec', 'mkt_sw_n', 'mkt_sw_ct', 'mkt_sweep_one')   # (mkth3.c without MKT_SITES: the host cache + switch)


MKT_SWEEP_EXT = {'MKT_SELP': 0xF900, 'MKT_NSEL': 0xF904, 'MKT_CURN': 0xF906, 'MKT_CURT': 0xF910,
                 'MKT_WTMD': 0x40000, 'MKT_CFB': 0xF508,   # (A2: the W1 records past the image - 128 x 684 B -, their count)   # (to 0xFBBC)
                 'MKT_SEL': 0xFBC0, 'MKT_JOB_PREV': 0xF340, 'MKT_5DB56': 0xF360,   # (h1 / H3-job's game symbols)
                 'MKT_GETPLAYER': 0xF380, 'MKT_SOLD_PREV': 0xF390, 'MKT_SALE_PREV': 0xF3A0, 'MKT_RM_PREV': 0xF3B0,
                 'MKT_REGS': 0xF3C0,            # (the BUY / SALE hooks': stand-ins + the pseudo registers, 60 B)
                 'MKT_DEALS_PREV': 0xF400, 'MKT_DEALB_PREV': 0xF410, 'MKT_OFFER': 0xF420, 'MKT_MAIN': 0xF424,
                 'MKT_XTB_BODY': 0xF430, 'MKT_XCACHE': 0x10000,     # (xt_block's rest; xtra's XTRA block cache, 4 x 536 B:
                 'MKT_XLR_PREV': 0xF440, 'MKT_XBLOCK': 0x10880, 'MKT_XCOUNT': 0x10AA0,
                 'MKT_XWR_PREV': 0xF450, 'MKT_XTEAM': 0x10AA2,
                 'MKT_NF_PREV': 0xF460, 'MKT_PX_PREV': 0xF480,
                 'MKT_DRAWITEM': 0xF4A0, 'MKT_PMINIT': 0xF4B0, 'MKT_SADC': 0xF4C0, 'MKT_DRAWMENU': 0xF4D0,
                 'MKT_CURMENU': 0x11000,
                 # (item 1 / 7a's game symbols: the moves counters + AddCareerPoolPlayer, test_mktmoves' stand-ins)
                 'MKT_NFM2': 0xF4E0, 'MKT_NEWN': 0xF4E2, 'MKT_JOBS': 0xF4E4, 'MKT_LLEXT': 0xF4E6, 'MKT_PLX': 0xF4E8,
                 'MKT_SLX': 0xF4EA, 'MKT_PLY': 0xF4EC, 'MKT_SLY': 0xF4EE, 'MKT_GMW': 0xF4F0, 'MKT_D2': 0xF3C8,
                 'MKT_ACPPB_PREV': 0x13000, 'MKT_ACPPS_PREV': 0x13000, 'MKT_PL_BODY': 0x13200,
                 'MKT_SL_BODY': 0x13240, 'MKT_CFMP': 0x14000,
                 'MKT_SEASONP': 0x16000,      # (seasonPlaying: mkt_season, engine.after_season, 30/11)
                 # (4.3 player windows: the career calendar + its current entry, clubMessagesTable, cseg_5B3B5)
                 'MKT_CAL': 0x14800, 'MKT_CALCUR': 0xF4F2, 'MKT_CLUBMSG': 0x14C00, 'MKT_OFFP_PREV': 0x13280,
                 'MKT_BUYRET': 0x132C0, 'MKT_TTN': 0xF4F6,
                 # (item 3 / 7d xlist: the .CAR list, careerNumPlayers, playerSelected; the code stand-ins, test_mktxl)
                 'MKT_XLN0': 0xF4F8, 'MKT_XLT0': 0xF4FA, 'MKT_CNP': 0xF504, 'MKT_PS': 0xF506,
                 'MKT_TMINIT': 0x13300, 'MKT_CHKN_PREV': 0x13310, 'MKT_OFFW_PREV': 0x13320, 'MKT_FAE_PREV': 0x13330,
                 'MKT_MDIR_PREV': 0x13340, 'MKT_CIPS': 0x13350}  # (the age on screen: namefit's nf_mk, cseg_247C8 stand-ins)   # (the job's XTRA block: xl_read's
                                                # stand-in, xtra's xblock 14 x 38 B and xcount, past the XTRA cache)
                                                # past the image, zero memory = no cached block)
                                                # (the deal's direction, MC 21/11: the two deals + offerAmount / 17A6CE)
TMPL_AT = 0xFC00                        # (mkth3.c's mkt_tmpl, the exe's skill tables: the test writes them here)


def loader_image(defines=(), roots=ROOTS, externs=None):
    """mkthook.c (+ the file layer) linked at LOADER_AT as the exe links them: (bytes, {symbol: address}); externs =
    {name: image offset} (the game's symbols the hooks use, placed in the image's unused tail by the test)"""
    import cobj
    src = os.path.join(CACHE, f'mkthook_host.{os.getpid()}.c')
    os.makedirs(CACHE, exist_ok=True)
    open(src, 'w').write('#define SWEFILE_IMPL\n#include "%s/swefile.h"\n#include "%s/mkthook.c"\n#include "%s/mktload.c"\n'
                         '#include "%s/mkth3.c"\n' % (TOOLS, TOOLS, TOOLS, TOOLS))   # (the load half and h3 too: one
    #                                                                  image here, three bands in the exe)
    import swreg                                # (the host tail's tag registry -DMKT_HT_* + XL_MIN, as mkthook.patch)
    try:
        obj = cobj.compile_c(src, flags=['-I' + TOOLS, *defines, *swreg.mkt_flags()], sections=True)
    finally:
        os.remove(src)
    p = _Rec()
    externs = dict({'mkt_tmpl': TMPL_AT}, **(externs or {}))
    sites = '-DMKT_SITES' in defines
    if sites:                                   # (the exe's flavour: the sweep reads the game's cache, MKT_SWEEP_EXT
        roots = [r for r in roots if r not in HOST_ONLY]   #  by default: an empty cache, currentTeamNumber -1)
        externs = dict(MKT_SWEEP_EXT, **externs)
    syms, end, bss = cobj.link(p, obj, 0, (1, 0x10000), externs={k: (1, v) for k, v in externs.items()},
                               roots=roots)
    assert not p.rels and end <= TMPL_AT, (p.rels, hex(end))
    img = bytearray(0x10000 + bss + 16)
    for off, b in p.mem.items():
        img[off] = b
    for off, toff in p.ptrs:
        struct.pack_into('<I', img, off, LOADER_AT + toff)
    if sites and externs['MKT_CURN'] + 2 <= len(img):   # (a test on the game's own memory sets it there itself)
        struct.pack_into('<H', img, externs['MKT_CURN'], 0xFFFF)
    if 'mkt_from' in syms and 'mkt_from_mkt' in syms:   # (season 0's reader: the pointer mkthook.load_patch writes)
        struct.pack_into('<I', img, syms['mkt_from'][1], LOADER_AT + syms['mkt_from_mkt'][1])
    if 'mkt_waitp' in syms and 'mkt_wait' in syms:     # (the wait line's pointer, as load_patch writes it)
        struct.pack_into('<I', img, syms['mkt_waitp'][1], LOADER_AT + syms['mkt_wait'][1])
    return bytes(img), {k: LOADER_AT + v[1] for k, v in syms.items()}, end


def _elf_load(uc, elf):
    """PT_LOAD segments into memory (all inside [DRIVER_AT, HEAP_AT)); returns {symbol: address}"""
    phoff, = struct.unpack_from('<I', elf, 28)
    phentsize, phnum = struct.unpack_from('<HH', elf, 42)
    for i in range(phnum):
        typ, off, vaddr, _, filesz, memsz, _, _ = struct.unpack_from('<8I', elf, phoff + i * phentsize)
        if typ == 1:
            assert DRIVER_AT <= vaddr and vaddr + memsz <= HEAP_AT, ('driver segment outside its range', hex(vaddr))
            uc.mem_write(vaddr, elf[off:off + filesz] + bytes(memsz - filesz))
    shoff, = struct.unpack_from('<I', elf, 32)
    shentsize, shnum = struct.unpack_from('<HH', elf, 46)
    secs = [struct.unpack_from('<10I', elf, shoff + i * shentsize) for i in range(shnum)]
    syms = {}
    for s in secs:
        if s[1] == 2:                                   # SHT_SYMTAB
            strtab = secs[s[6]]
            for k in range(s[5] // 16):
                name, value, size, info, other, shndx = struct.unpack_from('<IIIBBH', elf, s[4] + 16 * k)
                a = strtab[4] + name
                syms[elf[a:elf.index(b'\0', a)].decode()] = value
    return syms


class Exit(Exception):
    pass


class Host:
    """the Unicorn machine: loader + MARKET.BIN + the driver; DOS (int 21h: files in dos_files, writes too) and the hypercalls (int 0x80)"""

    def __init__(self, blob_path=None, loader=None):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_INTR, UC_HOOK_MEM_INVALID
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0, MEM_END)
        self.uc.hook_add(UC_HOOK_INTR, self._intr)
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self._bad)
        img, self.lsyms, _ = loader or loader_image()
        self.uc.mem_write(LOADER_AT, img)
        self.dos_files = {}
        self.read_max = {}                  # {DOS name: the most bytes one read returns}
        self.disk_left = None               # (writes: the bytes the disk still takes, None = no limit: a short write)
        self.dos_log = []                   # (the writing calls: (op, name[, name2]))
        self.dh = {}
        self.files = {1: sys.stdout.buffer, 2: sys.stderr.buffer}
        self.next_h = 3
        self.env = {}
        self.str_at = STR_AT
        self.code = None
        self.blob_path = blob_path
        self.dpmi_blocks, self.dpmi_allocs, self.dpmi_frees, self.dpmi_fail = {}, 0, 0, False

    @property
    def dpmi_block(self):
        """None: no DPMI block held (every 0501h freed); else the first held block's size"""
        return next(iter(self.dpmi_blocks.values()))[1] if self.dpmi_blocks else None

    # --- registers / memory ---------------------------------------------------------------------------------------
    def reg(self, r, v=None):
        from unicorn import x86_const as X
        rid = getattr(X, 'UC_X86_REG_' + r.upper())
        if v is None:
            return self.uc.reg_read(rid)
        self.uc.reg_write(rid, v & 0xFFFFFFFF)

    def rd(self, a, n):
        return bytes(self.uc.mem_read(a, n))

    def u32(self, a):
        return struct.unpack('<I', self.rd(a, 4))[0]

    def cstr(self, a):
        out = bytearray()
        while True:
            b = self.rd(a, 64)
            z = b.find(b'\0')
            if z >= 0:
                return bytes(out + b[:z])
            out += b
            a += 64

    def put_str(self, b):
        a = self.str_at
        self.uc.mem_write(a, b + b'\0')
        self.str_at = (a + len(b) + 4) & ~3
        assert self.str_at < STACK_AT, 'string area full'
        return a

    def call(self, fn, *args):
        """cdecl fn(args) to its return: eax (signed)"""
        sp = STACK_AT + 0xF0000
        self.uc.mem_write(sp, struct.pack(f'<{1 + len(args)}I', RET, *(a & 0xFFFFFFFF for a in args)))
        self.reg('esp', sp)
        try:
            self.uc.emu_start(fn, RET)
        except Exit:
            pass
        if self.code is not None:
            return self.code
        return struct.unpack('<i', struct.pack('<I', self.reg('eax')))[0]

    def _bad(self, uc, access, addr, size, value, _):
        print(f'sm_run_blob: invalid memory access at {addr:#x} (eip {self.reg("eip"):#x})', file=sys.stderr)
        return False

    # --- the loader -----------------------------------------------------------------------------------------------
    def load(self, name='MARKET.BIN', data=None, cap=ALLOC_CAP):
        """the exe's mkt_load on `data` (default: blob_path's bytes) served as DOS file `name`: (code, abi address)"""
        self.dos_files[name.upper()] = open(self.blob_path, 'rb').read() if data is None else bytes(data)
        nm = self.put_str(name.encode())
        out = self.put_str(bytes(8))
        r = self.call(self.lsyms['mkt_load'], nm, ALLOC_AT, cap, out, out + 4)
        return r, self.u32(out), self.u32(out + 4)

    def start(self, files, key=0xFFFFFFFF, seed=1, profile=1, season=1):
        """the exe's mkt_start with DATA\\{name: bytes} served: (code, MktCtx address or 0); key = the human's club in
        SMW5's club map (file code | ordinal << 16; default none)"""
        for k, v in files.items():
            self.dos_files['DATA\\' + k.upper()] = bytes(v)
        r = self.call(self.lsyms['mkt_start'], key, seed, profile, season)
        return r, self.u32(self.lsyms['mkt_ctx'])

    # --- interrupts -----------------------------------------------------------------------------------------------
    def _intr(self, uc, intno, _):
        if intno == 0x21:
            return self._dos()
        if intno == 0x31:
            return self._dpmi()
        if intno == 0x80:
            return self._hc()
        raise AssertionError(f'int {intno:#x} at {self.reg("eip"):#x}')

    def _ret(self, v, err=False):
        self.reg('eax', v)
        fl = self.reg('eflags')
        self.reg('eflags', fl | 1 if err else fl & ~1)

    def _dpmi(self):
        """DOS/4GW's 0501h / 0502h: up to two blocks - the first at ALLOC_AT (handle 1234h:5678h), a second one held
        with it at ALLOC2_AT (handle 1235h:5679h; A3's scratch beside the market's block, 29/11); a third: refused"""
        ax = self.reg('eax') & 0xFFFF
        if ax == 0x0501:
            size = (self.reg('ebx') & 0xFFFF) << 16 | self.reg('ecx') & 0xFFFF
            k = next((k for k in (0, 1) if k not in self.dpmi_blocks), None)
            if k is None or size > (ALLOC_CAP, ALLOC2_CAP)[k] or self.dpmi_fail:
                return self._ret(0x8013, True)
            at = (ALLOC_AT, ALLOC2_AT)[k]
            self.dpmi_blocks[k] = (at, size)
            self.dpmi_allocs += 1
            self.uc.mem_write(at, b'\xEE' * size)            # (the game's old bytes: nothing may rely on zeroes)
            self.reg('ebx', at >> 16)
            self.reg('ecx', at & 0xFFFF)
            self.reg('esi', 0x1234 + k)
            self.reg('edi', 0x5678 + k)
            return self._ret(self.reg('eax'))
        if ax == 0x0502:
            k = (self.reg('esi') & 0xFFFF) - 0x1234
            ok = k in self.dpmi_blocks and (self.reg('edi') & 0xFFFF) == 0x5678 + k
            if ok:
                del self.dpmi_blocks[k]
            self.dpmi_frees += ok
            return self._ret(self.reg('eax'), not ok)
        raise AssertionError(f'int 31h ax {ax:#x}')

    def _dos(self):
        """int 21h: 3Dh open (read), 3Ch create, 3Fh read, 40h write (disk_left: a short write), 3Eh close, 41h delete,
        56h rename (onto an existing name: access denied, as DOS)"""
        ax, bx, cx, dx = (self.reg(r) for r in ('eax', 'ebx', 'ecx', 'edx'))
        ah = ax >> 8 & 0xFF
        if ah in (0x3C, 0x3D, 0x41, 0x56):
            nm = self.cstr(dx).decode('latin-1').upper()
        if ah == 0x3D or ah == 0x3C:
            if ah == 0x3C:
                self.dos_files[nm] = bytearray()
                self.dos_log.append(('create', nm))
            elif nm not in self.dos_files:
                return self._ret(2, True)
            h = 5
            while h in self.dh:
                h += 1
            self.dh[h] = [nm, 0]
            return self._ret(h)
        if ah == 0x41:
            if nm not in self.dos_files:
                return self._ret(2, True)
            del self.dos_files[nm]
            self.dos_log.append(('delete', nm))
            return self._ret(0)
        if ah == 0x56:
            to = self.cstr(self.reg('edi')).decode('latin-1').upper()
            if nm not in self.dos_files:
                return self._ret(2, True)
            if to in self.dos_files:
                return self._ret(5, True)
            self.dos_files[to] = self.dos_files.pop(nm)
            self.dos_log.append(('rename', nm, to))
            return self._ret(0)
        if ah in (0x3E, 0x3F, 0x40):
            f = self.dh.get(bx & 0xFFFF)
            if not f:
                return self._ret(6, True)
            if ah == 0x3E:
                del self.dh[bx & 0xFFFF]
                return self._ret(0)
            if ah == 0x40:
                n = cx if self.disk_left is None else min(cx, self.disk_left)
                b = self.dos_files[f[0]]
                if not isinstance(b, bytearray):
                    b = self.dos_files[f[0]] = bytearray(b)
                b[f[1]:f[1] + n] = self.rd(dx, n)
                f[1] += n
                if self.disk_left is not None:
                    self.disk_left -= n
                return self._ret(n)
            d = self.dos_files[f[0]][f[1]:f[1] + min(cx, self.read_max.get(f[0], cx))]   # (short DOS reads)
            if d:
                self.uc.mem_write(dx, bytes(d))
            f[1] += len(d)
            return self._ret(len(d))
        raise AssertionError(f'int 21h ah {ah:#x}')

    def _hc(self):
        n, a = self.reg('eax'), self.reg('edx')
        arg = lambda k: self.u32(a + 4 * k)            # noqa: E731
        r = 0
        if n == 1:                                      # exit
            self.code = struct.unpack('<i', self.rd(a, 4))[0]
            self.uc.emu_stop()
            return
        elif n == 2:                                    # fopen
            name, mode = self.cstr(arg(0)).decode(), self.cstr(arg(1)).decode()
            try:
                f = open(name, mode if 'b' in mode else mode + 'b')
            except OSError:
                r = 0
            else:
                r = self.next_h
                self.files[r] = f
                self.next_h += 1
        elif n == 3:                                    # fclose
            f = self.files.pop(arg(0), None)
            if f is not None and arg(0) > 2:
                f.close()
        elif n == 4:                                    # fread
            p, sz, cnt, f = (arg(k) for k in range(4))
            d = self.files[f].read(sz * cnt)
            if d:
                self.uc.mem_write(p, d)
            r = len(d) // sz if sz else 0
        elif n == 5:                                    # fwrite
            p, sz, cnt, f = (arg(k) for k in range(4))
            self.files[f].write(self.rd(p, sz * cnt) if sz * cnt else b'')
            r = cnt
        elif n == 6:                                    # fseek
            f, off, wh = arg(0), struct.unpack('<i', self.rd(a + 4, 4))[0], arg(2)
            self.files[f].seek(off, wh)
        elif n == 7:                                    # ftell
            r = self.files[arg(0)].tell()
        elif n == 8:                                    # fgets
            b, cap, f = arg(0), arg(1), arg(2)
            line = self.files[f].readline(cap - 1)
            if line:
                self.uc.mem_write(b, line + b'\0')
                r = b
        elif n == 9:                                    # vfprintf
            s = self._format(self.cstr(arg(1)), arg(2))
            self.files[arg(0)].write(s)
            if arg(0) <= 2:
                self.files[arg(0)].flush()
            r = len(s)
        elif n == 10:                                   # vsnprintf
            b, cap = arg(0), arg(1)
            s = self._format(self.cstr(arg(2)), arg(3))
            if cap:
                self.uc.mem_write(b, s[:cap - 1] + b'\0')
            r = len(s)
        elif n == 11:                                   # vsscanf
            r = self._scan(self.cstr(arg(0)), self.cstr(arg(1)), arg(2))
        elif n == 12:                                   # getenv
            name = self.cstr(a).decode()
            v = os.environ.get(name)
            if v is not None:
                if name not in self.env:
                    self.env[name] = self.put_str(v.encode())
                r = self.env[name]
        elif n == 13:                                   # clock (microseconds)
            r = int(time.process_time() * 1e6)
        else:
            raise AssertionError(f'hypercall {n}')
        self.reg('eax', r)

    FMT = re.compile(rb'%([-+ #0]*)(\d+)?(?:\.(\d+))?(hh|h|ll|l|z|j|t)?([diouxXcspfgeE%])')

    def _format(self, fmt, ap):
        out, i = bytearray(), 0
        while i < len(fmt):
            if fmt[i] != 0x25:
                out.append(fmt[i])
                i += 1
                continue
            m = self.FMT.match(fmt, i)
            assert m, ('printf format', fmt[i:i + 8])
            i = m.end()
            flags, width, prec, ln, cv = m.groups()
            cv = cv.decode()
            if cv == '%':
                out += b'%'
                continue
            spec = '%' + flags.decode() + (width or b'').decode() + ('.' + prec.decode() if prec is not None else '')
            if cv in 'feEg':
                v = struct.unpack('<d', self.rd(ap, 8))[0]
                ap += 8
            elif ln == b'll':
                v = struct.unpack('<Q', self.rd(ap, 8))[0]
                ap += 8
                if cv in 'di':
                    v = v - (1 << 64) if v >> 63 else v
            else:
                v = self.u32(ap)
                ap += 4
                if cv in 'di':
                    v = v - (1 << 32) if v >> 31 else v
                if ln == b'h':
                    v = v & 0xFFFF if cv not in 'di' else ((v & 0xFFFF) ^ 0x8000) - 0x8000
            if cv == 's':
                out += (spec + 's').encode() % self.cstr(v)
            elif cv == 'c':
                out += (spec + 'c').encode() % bytes([v & 0xFF])
            elif cv == 'p':
                out += b'0x%x' % v
            else:
                out += (spec + ('d' if cv in 'iu' else cv)).encode() % v
        return bytes(out)

    def _scan(self, s, fmt, ap):
        i = j = n = 0
        ws = b' \t\n\r\v\f'
        while j < len(fmt):
            c = fmt[j:j + 1]
            if c in (b' ', b'\t', b'\n'):
                while i < len(s) and s[i:i + 1] in ws:
                    i += 1
                j += 1
                continue
            if c != b'%':
                if i >= len(s):
                    return n if n else -1
                if s[i:i + 1] != c:
                    return n
                i += 1
                j += 1
                continue
            m = re.compile(rb'%(hh|h|ll|l)?([duixsc])').match(fmt, j)
            assert m, ('scanf format', fmt[j:j + 6])
            j = m.end()
            ln, cv = m.group(1), m.group(2)
            if cv != b'c':
                while i < len(s) and s[i:i + 1] in ws:
                    i += 1
            if i >= len(s):
                return n if n else -1
            ptr = self.u32(ap)
            ap += 4
            if cv == b's':
                k = i
                while k < len(s) and s[k:k + 1] not in ws:
                    k += 1
                self.uc.mem_write(ptr, s[i:k] + b'\0')
                i = k
            elif cv == b'c':
                self.uc.mem_write(ptr, s[i:i + 1])
                i += 1
            else:
                mm = re.compile(rb'[-+]?0[xX][0-9a-fA-F]+|[-+]?[0-9a-fA-F]+' if cv == b'x' else rb'[-+]?[0-9]+').match(s, i)
                if not mm:
                    return n
                v = int(mm.group(0), 16 if cv == b'x' else 10)
                i = mm.end()
                size = 2 if ln == b'h' else 1 if ln == b'hh' else 8 if ln == b'll' else 4
                self.uc.mem_write(ptr, (v & ((1 << 8 * size) - 1)).to_bytes(size, 'little'))
            n += 1
        return n

    # --- the driver -----------------------------------------------------------------------------------------------
    def run_driver(self, argv, abi):
        dsyms = _elf_load(self.uc, driver_elf())
        self.uc.mem_write(dsyms['sm_abi_p'], struct.pack('<I', abi))
        ptrs = [self.put_str(a.encode()) for a in argv]
        av = self.put_str(struct.pack(f'<{len(ptrs) + 1}I', *ptrs, 0))
        r = self.call(dsyms['main'], len(argv), av)
        for h, f in list(self.files.items()):
            if h > 2:
                f.close()
        sys.stdout.flush()
        return r


def main(argv):
    h = Host(market_bin())
    r, abi, used = h.load()
    if r:
        print(f'sm_run_blob: mkt_load: {MKT_ERR.get(r, r)}', file=sys.stderr)
        return 3
    if os.environ.get('SM_RUN_BLOB_INFO'):
        print(f'sm_run_blob: MARKET.BIN loaded at {ALLOC_AT:#x} ({used} B), table at {abi:#x}', file=sys.stderr)
    return h.run_driver(['sm_run'] + argv, abi)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
