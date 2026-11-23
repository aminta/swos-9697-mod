"""4.2.1 (Regia / MC 23/11, groups-redraw-2: 'AMPEONES / GIORN. 1' on a friendly's row of a career saved by another
build): after a career load gp_fixload_c (phase 0) gives the one-tie contests ko_one builds their names from THIS exe -
K_CUPD (GP_CDNM), K_SC (the supercup entry + 20), K_FR (GP_FRNM, the friendly's label) and K_PORT (GP_PNAMES: fpad's
installed fixture); K_GF has f->pi = its group's, so its names are the group's spec names (nm[3 * pi]); a kind with no
source in this exe keeps the saved bytes and sets its GP_FXEV bit (never guessed). gplay.c built natively (as
test_frdraw, GP_PORT=1 GP_FRND=1). The cross-language case: a contest saved by the IT exe (IT offsets) loaded by the
EN exe (EN sources) gets the EN offsets, and the other way round; a dead / other-season contest stays byte-identical.
Red twin: GP_FRNM_TWIN=1 (the scenario's twin) keeps K_FR / K_PORT as saved - the bug."""
import ctypes
import os
import re
import subprocess
import tempfile

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FLAGS = ['-DGP_S7=0', '-DSS_NB=1', '-DGP_FORCE=0', '-DGP_SPST=0', '-DGP_SPGRP=0', '-DGP_SPPRE=0', '-DGP_SPMAGIC=0',
         '-DGP_PORT=1', '-DGP_FRND=1', '-DGP_DATA_SECTION=']
DRIVER = r'''
#include <string.h>
static u8 PN[8];
static const u8 *t_pnames(void) { return PN; }
static u32 NM[3 * 8];
/* one contest in ko[i]: kind, pi, season ok, the saved 8 name bytes; the exe's sources (frnm, pnames, nm); out: con names,
   ko[1 - i] untouched check, GP_FXEV */
u32 t_load(u32 i, u32 kind, u32 pi, u32 live, const u8 *saved, const u8 *src, u8 *out, u8 *other_same) {
    memset(&GP_ST, 0, sizeof GP_ST);
    GP_SEAS = 7; GP_FXEV = 0;
    struct gp_ko *k = &GP_ST.ko[i], *o = &GP_ST.ko[1 - i];
    k->magic = MAGIC; k->season = live ? 7 : 6; k->kind = kind; k->pi = pi; k->slot = 4; k->cid = 0xFE;
    u8 *c = k->con; c[5] = 11; memcpy(c + 16, saved, 8);
    o->magic = MAGIC; o->season = 6; o->kind = kind; o->pi = pi; o->con[5] = 11; memcpy(o->con + 16, saved, 8);
    u8 before[sizeof *o]; memcpy(before, o, sizeof *o);
    memcpy(GP_FRNM, src, 8); memcpy(PN, src, 8);
    GP_PNAMES = t_pnames;
    for (int j = 0; j < 8; j++) { NM[3 * j] = ((const u32 *)src)[0]; NM[3 * j + 1] = ((const u32 *)src)[1]; }
    gp_fixload_c(pi == 0xFF ? 0 : NM, 0, 0, 0, 0);
    memcpy(out, c + 16, 8);
    *other_same = !memcmp(before, o, sizeof *o);
    return GP_FXEV;
}
u32 t_k(u32 w) { return w == 0 ? K_FR : w == 1 ? K_PORT : w == 2 ? K_GF : w == 3 ? K_SC : K_CUPD; }
'''
IT = bytes.fromhex('b9530c00b9530c00')     # (the IT exe's AMICHEVOLE, as Shaved's save)
EN = bytes.fromhex('01540c0001540c00')     # (the EN exe's FRIENDLY: another offset)


def _lib(d, text, tag):
    text = text.replace('__attribute__((section(".data")))', '')
    open(os.path.join(d, f'gplay_{tag}.c'), 'w').write(text)
    src = os.path.join(d, f'g{tag}.c')
    open(src, 'w').write(f'#include <stdint.h>\n#include "gplay_{tag}.c"\n' + DRIVER)
    lib = os.path.join(d, f'g{tag}.dylib')
    cmd = ['cc', '-shared', '-fPIC', '-O1', '-w', '-I', TOOLS, '-I', d] + FLAGS + ['-o', lib, src]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        und = sorted(set(re.findall(r'"_(\w+)", referenced from', r.stderr)))
        if not und:
            raise RuntimeError(r.stderr[-600:])
        stub = os.path.join(d, f'stub{tag}.c')
        open(stub, 'w').write(''.join(f'unsigned char {n}[65536];\n' for n in und))
        r = subprocess.run(cmd + [stub], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-600:])
    L = ctypes.CDLL(lib)
    L.t_load.restype = ctypes.c_uint32
    L.t_load.argtypes = [ctypes.c_uint32] * 4 + [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
    L.t_k.restype = ctypes.c_uint32
    return L


def _run(L, i, kind, pi, live, saved, src):
    out, same = ctypes.create_string_buffer(8), ctypes.create_string_buffer(1)
    ev = L.t_load(i, kind, pi, live, saved, src, out, same)
    return out.raw, same.raw[0], ev


def test_fixload_names():
    text = open(os.path.join(TOOLS, 'gplay.c')).read()
    with tempfile.TemporaryDirectory() as d:
        new = _lib(d, text, 'new')
        twin = _lib(d, '#define GP_FRNM_TWIN 1\n' + text, 'twin')
        kfr, kport, kgf = new.t_k(0), new.t_k(1), new.t_k(2)
        bad, n = [], 0
        for name, kind, pi in (('K_FR', kfr, 0xFF), ('K_PORT', kport, 0xFF), ('K_GF', kgf, 3)):
            for saved, src, way in ((IT, EN, 'IT->EN'), (EN, IT, 'EN->IT')):
                out, same, ev = _run(new, 0, kind, pi, 1, saved, src)
                n += 1
                if out != src or ev:
                    bad.append(f'{name} {way}: names {out.hex()} (want {src.hex()}) event {ev:x}')
                if not same:
                    bad.append(f'{name} {way}: the other (dead) contest changed')
                out, same, ev = _run(new, 0, kind, pi, 0, saved, src)   # (another season's contest: untouched)
                if out != saved:
                    bad.append(f'{name} {way}: a contest of another season rewritten')
                tw, _, tev = _run(twin, 0, kind, pi, 1, saved, src)
                if kind != kgf and (tw != saved or not tev >> kind & 1):
                    bad.append(f'{name} {way}: the red twin should keep the saved names with an event ({tw.hex()}, {tev:x})')
        # K_PORT in ko[1] (fpad installs ko[0] only): no source -> kept, event
        out, _, ev = _run(new, 1, kport, 0xFF, 1, IT, EN)
        if out != IT or not ev >> kport & 1:
            bad.append(f'K_PORT in ko[1]: {out.hex()} event {ev:x} (want kept + event)')
        # K_GF with no names table (nm 0): kept, event
        out, _, ev = _run(new, 0, kgf, 0xFF, 1, IT, EN)
        if out != IT or not ev >> kgf & 1:
            bad.append(f'K_GF without its group\'s spec: {out.hex()} event {ev:x} (want kept + event)')
    if bad:
        return False, '; '.join(bad)
    return True, (f'K_FR / K_PORT / K_GF names from this exe in {n} IT<->EN loads; other-season and dead contests '
                  f'byte-identical; K_PORT in ko[1] / K_GF without a spec kept with their event; red twin (GP_FRNM_TWIN) keeps K_FR / K_PORT')
