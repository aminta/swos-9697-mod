// Release check of the patcher's one-click folder mode (4.0): the page's own code in Node with mocked
// FileSystemDirectoryHandles over real folders built from orig/ (CD) and orig/gog/ (GOG).
//   node tools/patcher_dirtest.mjs PAGE.html c/RELxx SCRATCH_DIR [3.3.6,...]
// Per UI language (it, en, fr, de): a CD install, a GOG install (game in a subfolder, DOSBOX beside it), the copy
// from a CD folder, a SWOS++ install (LOADER.BIN present: ENGLISH.EXE = RELxx/swospp), a re-run (nothing written),
// a wrong folder, an install stopped half way (red INCOMPLETE, then a re-run completes it), and an update over each earlier release given (its outputs made by its own published page,
// orig/old-patchers/patcher-v<ver>.html, from the originals). Every written file must equal RELxx's (SWOS/ or gog/
// for the GOG exes, swospp/ for SWOS++), the world's pool / guest files included; MOD_BACKUP\<version> must hold the
// files replaced. 4.0.6 (installCopy): a read-only game folder (Program Files: nothing changed, the new-folder hint), the
// install into a new folder from it (CD and GOG: files, launchers, the original untouched, a re-run), a new folder inside the
// game / not empty / not writable (refused), a new-folder install of the last earlier release updated; an earlier release
// equal to RELxx expects 0 files written. Exit code 1 on any failure. (Node 18+: DecompressionStream.)
import fs from 'fs'; import path from 'path'; import vm from 'vm'; import crypto from 'crypto';
const [page, rel, root, ups = ''] = process.argv.slice(2);
const M = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const md5 = p => crypto.createHash('md5').update(fs.readFileSync(p)).digest('hex');
const stub = () => new Proxy(function () {}, { get: (t, k) => k === Symbol.iterator ? [][Symbol.iterator] : k in t ? t[k] : (t[k] = stub()),
  set: (t, k, v) => (t[k] = v, true), apply: () => stub() });
function load(file, lang) {                                   // a patcher page's script in its own context
  const html = fs.readFileSync(file, 'utf8');
  const js = html.slice(html.lastIndexOf('<script>') + 8, html.lastIndexOf('</script>'));
  const ctx = { document: stub(), localStorage: { getItem: () => null, setItem() {} }, navigator: { language: lang }, window: {},
    atob: s => Buffer.from(s, 'base64').toString('latin1'), Blob, Response, DecompressionStream, TextEncoder, TextDecoder, URL, setTimeout, console };
  ctx.document.querySelectorAll = () => [];
  vm.createContext(ctx);
  vm.runInContext(js + '\n;globalThis.__t = { handle, results, PATCHES, setJoy: typeof setJoy === "function" ? setJoy : null, setOmm: typeof setOmm === "function" ? setOmm : null, ' +
    (js.includes('function installDir') ? 'installDir, copyTree, findGame, setLang, DT' + (js.includes('function installCopy') ? ', installCopy, failMsg' : '') + (js.includes('function filesDir') ? ', filesDir' : '') : 'x: 0') + ' };', ctx);
  if (ctx.__t.setLang) ctx.__t.setLang(lang);
  return ctx.__t;
}
class FH { constructor(p) { this.p = p; this.kind = 'file'; this.name = path.basename(p); }
  async getFile() { const b = fs.readFileSync(this.p); return { name: this.name, arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.length) }; }
  async createWritable() { const p = this.p, ch = [], bad = FAILW.has(this.name);   // 4.3: FAILW = a write that throws (abort counted)
    return { write: async d => { if (bad) throw new Error('write failed'); ch.push(Buffer.from(d)); }, abort: async () => { ABORTS++; },
             close: async () => { if (cut-- > 0) fs.writeFileSync(p, Buffer.concat(ch)); } }; } }
const FAILW = new Set(); let ABORTS = 0;
let cut = Infinity;
function upload(top) {                                       // <input webkitdirectory>'s File list of folder top (files only)
  const out = [], walk = (d, rel) => { for (const n of fs.readdirSync(d).sort()) { const q = path.join(d, n), r = rel + '/' + n;
    if (fs.statSync(q).isDirectory()) walk(q, r);
    else out.push({ name: n, webkitRelativePath: r, arrayBuffer: async () => { const b = fs.readFileSync(q); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); } }); } };
  walk(top, path.basename(top)); return out;
}                                          // writes after the first `cut` are lost (an install stopped half way)
class DH { constructor(p) { this.p = p; this.kind = 'directory'; this.name = path.basename(p); }
  async *entries() { for (const n of fs.readdirSync(this.p)) { const q = path.join(this.p, n); yield [n, fs.statSync(q).isDirectory() ? new DH(q) : new FH(q)]; } }
  async removeEntry(n) { fs.rmSync(path.join(this.p, n), { recursive: true, force: true }); }
  async getDirectoryHandle(n, o = {}) { if (o.create) chromeName(n); const q = path.join(this.p, n); if (!fs.existsSync(q)) { if (!o.create) throw Object.assign(new Error('nf'), { name: 'NotFoundError' }); fs.mkdirSync(q); } return new DH(q); }
  async getFileHandle(n, o = {}) { if (o.create) chromeName(n); const q = path.join(this.p, n); if (!fs.existsSync(q)) { if (!o.create) throw Object.assign(new Error('nf'), { name: 'NotFoundError' }); fs.writeFileSync(q, ''); } return new FH(q); }
  async isSameEntry(h) { return h.kind === this.kind && path.resolve(h.p) === path.resolve(this.p); }
  async resolve(h) { const r = path.relative(this.p, h.p); return r && !r.startsWith('..') && !path.isAbsolute(r) ? r.split(path.sep) : r === '' ? [] : null; } }
const REFUSE = new Set();
function chromeName(n) {                                    // 4.1.2 (Nicola, CD): Chrome's own check on a name to create
  if (REFUSE.has(n) || /\.(scf|url)$/i.test(n) || /\.\{[^}]*\}$/.test(n) || /^ /.test(n) ||   // 4.3 (Ray); REFUSE: a rule the page lacks
      n === '' || n === '.' || n === '..' || /[\\/:*?"<>|\x00-\x1f]/.test(n) || /[. ]$/.test(n) || /\.(lnk|local)$/i.test(n) ||   // (net::
      /^(con|prn|aux|nul|com\d|lpt\d|clock\$)(\..*)?$/i.test(n) || /^(desktop\.ini|thumbs\.db)$/i.test(n))   // IsSafePortablePathComponent)
    throw new TypeError(`Failed to execute 'getFileHandle' on 'FileSystemDirectoryHandle': Name is not allowed. (${n})`);
}
const denied = () => Object.assign(new Error('The request is not allowed'), { name: 'NotAllowedError' });
class ROF extends FH { async createWritable() { throw denied(); } }      // 4.0.6: a folder the browser cannot write (Program Files)
class RO extends DH { async *entries() { for await (const [n, h] of super.entries()) yield [n, h.kind === 'file' ? new ROF(h.p) : new RO(h.p)]; }
  async getDirectoryHandle(n, o = {}) { if (o.create && !fs.existsSync(path.join(this.p, n))) throw denied(); return new RO((await super.getDirectoryHandle(n)).p); }
  async getFileHandle(n, o = {}) { if (o.create && !fs.existsSync(path.join(this.p, n))) throw denied(); return new ROF((await super.getFileHandle(n)).p); } }
const tree = d => { const o = {}; const w = q => { for (const n of fs.readdirSync(q)) { const p = path.join(q, n);
  if (fs.statSync(p).isDirectory()) w(p); else o[path.relative(d, p)] = md5(p); } }; w(d); return JSON.stringify(o); };
function game(dir, gog) {                                    // a game folder from the originals
  fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(path.join(dir, 'DATA'), { recursive: true });
  for (const x of ['ITALIAN.EXE', 'ENGLISH.EXE', 'FRENCH.EXE', 'GERMAN.EXE']) fs.copyFileSync(path.join(M, gog ? 'orig/gog' : 'orig', x), path.join(dir, x));
  for (const x of fs.readdirSync(path.join(M, 'orig/DATA'))) fs.copyFileSync(path.join(M, 'orig/DATA', x), path.join(dir, 'DATA', x));
  for (const x of fs.readdirSync(path.join(M, 'orig')).filter(x => /^(PITCH\d\.(DAT|BLK)|SWCPICH\d\.P16|CHARSET\.DAT)$/.test(x)))   // (4.0.6: the long
                                                                    // dugouts; 4.1 RC3 euro.py: CHARSET.DAT, CHARSEU.DAT's source)
    fs.copyFileSync(path.join(M, 'orig', x), path.join(dir, x));
  if (gog) { fs.mkdirSync(path.join(dir, 'DOSBOX'));                 // GOG's DOSBox confs (contents not read by the page)
    for (const c of ['dosbox_SWOS.conf', 'dosbox_SWOS_single.conf', 'dosbox_SWOS_single_italian.conf', 'dosbox_SWOS_single_french.conf',
                     'dosbox_SWOS_single_german.conf']) fs.writeFileSync(path.join(dir, c), '[autoexec]\r\n'); }
}
let fail = 0;
const ok = (c, m) => { console.log((c ? 'ok   ' : 'FAIL ') + m); if (!c) fail++; };
function check(T, dir, gog, pp, tag) {                       // every target file = the release build's
  let n = 0, bad = [], pool = 0;
  const done = new Set();
  for (const p of T.PATCHES.filter(p => !p.from && !p.via)) {
    if (p.target === 'SETUP.DAT') continue;                   // (4.0.1: the controls file, its own cases below)
    if (done.has(p.target) || p.id.includes('SWOS++') !== (pp && p.target === 'ENGLISH.EXE')) continue;
    if (p.target.endsWith('.EXE') && p.id.includes('(GOG)') !== gog) continue;
    const want = path.join(rel, pp && p.target === 'ENGLISH.EXE' ? 'swospp' + (gog ? '/gog' : '') :
                                p.target.endsWith('.EXE') && gog ? 'gog' : 'SWOS', p.target);
    if (!fs.existsSync(want)) continue;
    done.add(p.target); n++;
    if (/^DATA\/(RS\d|TMW5\.19[1-4])/.test(p.target)) pool++;
    const got = path.join(dir, p.target);
    if (!fs.existsSync(got) || md5(got) !== md5(want)) bad.push(p.target);
  }
  ok(!bad.length, `${tag}: ${n} files = ${rel} (pool / guest files ${pool})${bad.length ? ' DIFFER: ' + bad.slice(0, 5).join(', ') +
     (bad.length > 5 ? ` (+${bad.length - 5})` : '') : ''}`);
  const srcs = [...new Set(T.PATCHES.filter(p => p.src).map(p => p.src))];   // (4.1 41-vandug) sources of files made under
  const moved = srcs.filter(x => fs.existsSync(path.join(M, 'orig', x)) &&       // another name (PITCH1.DAT -> PITCHA.DAT):
    md5(path.join(dir, x)) !== md5(path.join(M, 'orig', x)));                   // read, never written
  if (srcs.length) ok(!moved.length, `${tag}: the ${srcs.length} sources under another name kept as the originals${moved.length ? ' CHANGED: ' + moved.join(', ') : ''}`);
}
const backup = dir => path.join(dir, 'MOD_BACKUP', fs.readdirSync(path.join(dir, 'MOD_BACKUP'))[0]);
for (const lang of ['it', 'en', 'fr', 'de']) {
  const T = load(page, lang), log = [], say = (s, bad) => log.push((bad ? '! ' : '') + s), R = path.join(root, lang);
  for (const [name, gog, sub] of [['cd', false, 'SWOS'], ['gog', true, 'Sensible World of Soccer 96-97']]) {
    const top = path.join(R, name), dir = path.join(top, sub); game(dir, gog);
    const n = await T.installDir(new DH(top), say); ok(n > 0 && !log.at(-1).startsWith('!'), `${lang} ${name}: ${n} written: ${log.at(-1)}`);
    check(T, dir, gog, false, `${lang} ${name}`);
    ok(md5(path.join(backup(dir), 'ITALIAN.EXE')) === md5(path.join(M, gog ? 'orig/gog' : 'orig', 'ITALIAN.EXE')) &&
       md5(path.join(backup(dir), 'DATA/TEAM.020')) === md5(path.join(M, 'orig/DATA/TEAM.020')), `${lang} ${name}: MOD_BACKUP = the originals`);
    if (gog) { const want = { Italiano: 'italian', English: '', Francais: 'french', Deutsch: 'german' }, bad = [];
      for (const [l, c] of Object.entries(want)) {
        const f = path.join(dir, `SWOS Mod - ${l}.bat`), conf = c ? `dosbox_SWOS_single_${c}.conf` : 'dosbox_SWOS_single.conf';
        if (!fs.existsSync(f) || fs.readFileSync(f, 'latin1') !== `@echo off\r\ncd /d "%~dp0DOSBOX"\r\nstart "" DOSBox.exe -conf "..\\dosbox_SWOS.conf" -conf "..\\${conf}" -noconsole -c "exit"\r\n`) bad.push(l); }
      ok(!bad.length && /SWOS Mod - /.test(log.at(-1)), `${lang} gog: 4 language launchers${bad.length ? ' WRONG: ' + bad : ''}: ${log.at(-1).slice(-160)}`);
      fs.unlinkSync(path.join(dir, 'SWOS Mod - Deutsch.bat')); }
    const n2 = await T.installDir(new DH(top), say); ok(n2 === 0, `${lang} ${name} again: ${log.at(-1)}`);
    if (gog) ok(fs.existsSync(path.join(dir, 'SWOS Mod - Deutsch.bat')), `${lang} gog again: a missing launcher is written back`);
    if (!gog) ok(!fs.readdirSync(dir).some(x => x.endsWith('.bat')), `${lang} cd: no launchers`);
  }
  { const top = path.join(R, 'cut'), dir = path.join(top, 'SWOS'); game(dir, false); cut = 40;
    const n = await T.installDir(new DH(top), say); cut = Infinity;
    ok(log.at(-1).startsWith('!'), `${lang} stopped half way: ${n} written: ${log.at(-1).slice(0, 160)}`);
    if (T.failMsg) { const D = T.DT[lang], m = T.failMsg(Object.assign(new Error('disk full'), { name: 'QuotaExceededError' }), D);
      ok(m === D.error('disk full') && m.includes('MOD_BACKUP'), `${lang} stopped half way by an error: the calm message: ${m.slice(0, 90)}`); }
    const n2 = await T.installDir(new DH(top), say); ok(n2 > 0 && !log.at(-1).startsWith('!'), `${lang} stopped half way, run again: ${n2} written: ${log.at(-1).slice(0, 80)}`);
    check(T, dir, false, false, `${lang} stopped half way, run again`);
    ok(md5(path.join(backup(dir), 'ITALIAN.EXE')) === md5(path.join(M, 'orig/ITALIAN.EXE')) &&
       fs.readdirSync(path.join(backup(dir), 'DATA')).every(x => fs.existsSync(path.join(M, 'orig/DATA', x)) &&
                                                              md5(path.join(backup(dir), 'DATA', x)) === md5(path.join(M, 'orig/DATA', x))),
       `${lang} stopped half way, run again: MOD_BACKUP = the originals`); }
  if (T.installCopy) {                                      // 4.0.6: install into a new folder (Program Files, a CD)
    const D = T.DT[lang];
    for (const [name, gog, sub] of [['cd', false, 'SWOS'], ['gog', true, 'Sensible World of Soccer 96-97']]) {
      const stop = path.join(R, 'pf' + name), src = path.join(stop, sub), dst = path.join(R, 'new' + name);
      game(src, gog); fs.rmSync(dst, { recursive: true, force: true }); fs.mkdirSync(dst);
      if (!gog) fs.writeFileSync(path.join(src, 'desktop.ini'), '[.ShellClassInfo]\r\nIconResource=INSTALL.ICO\r\n');   // (the CD's own)
      const before = tree(stop);
      let e1 = null; try { await T.installDir(new RO(stop), say); } catch (e) { e1 = e; }      // the game folder itself: refused
      ok(e1 && T.failMsg(e1, D) === D.nowrite && tree(stop) === before, `${lang} ${name} in a read-only folder: nothing changed, the new-folder hint: ${e1 && T.failMsg(e1, D).slice(0, 70)}`);
      const n = await T.installCopy(new RO(stop), new DH(dst), say);                          // the parent picked: found below
      ok(n > 0 && !log.at(-1).startsWith('!') && log.at(-1).endsWith(D.newplay), `${lang} ${name} into a new folder: ${n} written: ${log.at(-1).slice(-120)}`);
      check(T, dst, gog, false, `${lang} ${name} into a new folder`);
      ok(tree(stop) === before && !fs.existsSync(path.join(dst, 'MOD_BACKUP', 'x')), `${lang} ${name} into a new folder: the original untouched`);
      if (gog) ok(['Italiano', 'English', 'Francais', 'Deutsch'].every(l => fs.existsSync(path.join(dst, `SWOS Mod - ${l}.bat`))), `${lang} gog into a new folder: 4 launchers there`);
      const n2 = await T.installCopy(new RO(stop), new DH(dst), say);
      ok(n2 === 0 && !log.at(-1).startsWith('!') && log.at(-1).includes(D.current) && log.at(-1).endsWith(D.newplay), `${lang} ${name} new folder again: nothing written: ${log.at(-1).slice(0, 80)}`);
      if (T.filesDir) {                                     // 4.1.1: the game read by a folder upload (Chrome: Program Files)
        const up = path.join(R, 'up' + name); fs.rmSync(up, { recursive: true, force: true }); fs.mkdirSync(up);
        if (gog) for (const d of [src, dst]) fs.writeFileSync(path.join(d, 'DOSBOX', 'DOSBox.exe'), 'x');   // (an upload lists files
        const before = tree(stop);                          //  only: a real GOG DOSBOX folder is never empty, the fixture's is)
        const n3 = await T.installCopy(T.filesDir(upload(stop)), new DH(up), say);
        ok(n3 > 0 && !log.at(-1).startsWith('!') && log.at(-1).endsWith(D.newplay), `${lang} ${name} uploaded into a new folder: ${n3} written: ${log.at(-1).slice(-120)}`);
        check(T, up, gog, false, `${lang} ${name} uploaded into a new folder`);
        ok(tree(stop) === before && tree(up) === tree(dst), `${lang} ${name} uploaded: the original untouched, the same files as the picker's new folder`);
        const n4 = await T.installCopy(T.filesDir(upload(stop)), new DH(up), say);
        ok(n4 === 0 && log.at(-1).includes(D.current), `${lang} ${name} uploaded again: nothing written: ${log.at(-1).slice(0, 80)}`); } }
    if (T.installCopy.toString().includes('skip')) {      // 4.1.2: a CD copied raw (every name 'NAME;1'), desktop.ini and a name Chrome refuses
      const stop = path.join(R, 'isocd'), src = path.join(stop, 'SWOS'), dst = path.join(R, 'newiso'), D = T.DT[lang];
      game(src, false); fs.rmSync(dst, { recursive: true, force: true }); fs.mkdirSync(dst);
      const ren = d => { for (const n of fs.readdirSync(d)) { const q = path.join(d, n);
        if (fs.statSync(q).isDirectory()) ren(q); else fs.renameSync(q, q + ';1'); } };
      ren(src); fs.writeFileSync(path.join(src, 'desktop.ini'), 'x'); fs.writeFileSync(path.join(src, 'AUX.TXT'), 'x');
      const n = await T.installCopy(new RO(stop), new DH(dst), say);
      ok(n > 0 && !log.at(-1).startsWith('!') && log.at(-1).endsWith(D.skipped('AUX.TXT') + ' ' + D.newplay) &&
         !fs.readdirSync(dst).some(x => x.includes(';') || /^(desktop\.ini|AUX\.TXT)$/i.test(x)),
         `${lang} a raw CD copy (NAME;1, desktop.ini, AUX.TXT) into a new folder: ${n} written, names without ;1, AUX.TXT listed: ${log.at(-1).slice(-200, -D.newplay.length)}`);
      check(T, dst, false, false, `${lang} a raw CD copy into a new folder`); }
    if (T.installCopy.toString().includes('reqmiss')) {    // 4.3 (Ray, FB): names Chrome refuses at write time ("Name is not allowed")
      const stop = path.join(R, 'raycd'), src = path.join(stop, 'SWOS'), D = T.DT[lang];
      game(src, false);
      const odd = ['GOG.url', 'Play.scf', ' leading.txt', 'Folder.{20D04FE0-3AEA-1069-A2D8-08002B30309D}'];
      for (const x of odd) fs.writeFileSync(path.join(src, x), 'x');
      fs.mkdirSync(path.join(src, 'EXTRA')); fs.writeFileSync(path.join(src, 'EXTRA', 'RAYREF.TXT'), 'x');
      REFUSE.add('RAYREF.TXT');                             // refused only by the browser: the page's chromeName lets it through
      fs.writeFileSync(path.join(src, 'EXTRA', 'RAYWR.TXT'), 'x'); FAILW.add('RAYWR.TXT'); ABORTS = 0;   // a write that throws
      let dst = path.join(R, 'newray'); fs.rmSync(dst, { recursive: true, force: true }); fs.mkdirSync(dst);
      const n = await T.installCopy(new RO(stop), new DH(dst), say), last = log.at(-1);
      ok(n > 0 && !last.startsWith('!') && last.endsWith(D.newplay) && odd.concat(['EXTRA/RAYREF.TXT']).every(x => last.includes(x)) &&
         last.includes('EXTRA/RAYWR.TXT') && ABORTS === 1 &&
         !odd.some(x => fs.existsSync(path.join(dst, x))) && !fs.existsSync(path.join(dst, 'EXTRA', 'RAYREF.TXT')),
         `${lang} refused names (.url .scf .{GUID} leading space, one refused at write time, one write that throws: aborted) into a new folder: ${n} written, aborts ${ABORTS}, all listed: ${last.slice(-260, -D.newplay.length)}`);
      check(T, dst, false, false, `${lang} refused names into a new folder`);
      REFUSE.add('TEAM.020');                               // a game file refused: stop, name it, no mod on half a game
      dst = path.join(R, 'newray2'); fs.rmSync(dst, { recursive: true, force: true }); fs.mkdirSync(dst);
      const n2 = await T.installCopy(new RO(stop), new DH(dst), say);
      ok(n2 === 0 && log.at(-1) === '! ' + D.reqmiss('DATA/TEAM.020') && md5(path.join(src, 'ITALIAN.EXE')) === md5(path.join(M, 'orig/ITALIAN.EXE')),
         `${lang} a game file refused (DATA/TEAM.020): nothing installed, the file named: ${log.at(-1).slice(0, 140)}`);
      REFUSE.clear(); FAILW.clear(); }
    { const stop = path.join(R, 'pfcd'), D = T.DT[lang];
      const n = await T.installCopy(new RO(stop), new DH(path.join(stop, 'SWOS', 'DATA')), say);
      ok(n === 0 && log.at(-1) === '! ' + D.same, `${lang} new folder inside the game folder: refused`);
      const full = path.join(R, 'full'); fs.rmSync(full, { recursive: true, force: true }); fs.mkdirSync(full); fs.writeFileSync(path.join(full, 'notes.txt'), 'x');
      const n2 = await T.installCopy(new RO(stop), new DH(full), say);
      ok(n2 === 0 && log.at(-1) === '! ' + D.notempty && fs.readdirSync(full).length === 1, `${lang} new folder not empty: refused, nothing copied`);
      const ro = path.join(R, 'rodst'); fs.rmSync(ro, { recursive: true, force: true }); fs.mkdirSync(ro);
      const n3 = await T.installCopy(new RO(stop), new RO(ro), say);
      ok(n3 === 0 && log.at(-1) === '! ' + D.dstno && !fs.readdirSync(ro).length, `${lang} new folder not writable: refused, the right message`); }
  } else {
    const src = path.join(R, 'cdsrc'), dst = path.join(R, 'cddst'); game(src, false); fs.rmSync(dst, { recursive: true, force: true }); fs.mkdirSync(dst);
    const g = await T.findGame(new DH(src)); await T.copyTree(g.root, new DH(dst)); const n = await T.installDir(new DH(dst), say);
    ok(n > 0, `${lang} from the CD: ${n} written`); check(T, dst, false, false, `${lang} from the CD`);
    ok(md5(path.join(src, 'ITALIAN.EXE')) === md5(path.join(M, 'orig/ITALIAN.EXE')), `${lang} from the CD: the CD folder untouched`); }
  { const top = path.join(R, 'pp'), dir = path.join(top, 'SWOS'); game(dir, false); fs.writeFileSync(path.join(dir, 'LOADER.BIN'), 'x');
    const n = await T.installDir(new DH(top), say); ok(n > 0, `${lang} SWOS++: ${n} written`); check(T, dir, false, true, `${lang} SWOS++`); }
  if (T.setOmm) {                                            // 4.1 'Original main menu' (Marco): the exes' mb_omm byte
    const exes = (gog, pp) => T.PATCHES.filter(p => !p.from && !p.via && p.omm != null && p.id.includes('(GOG)') === gog &&
                                                    p.id.includes('SWOS++') === pp);
    const onCount = (dir, gog, pp) => exes(gog, pp).filter(p => fs.existsSync(path.join(dir, p.target)) &&
                                                                md5(path.join(dir, p.target)) === p.omm_md5).length;
    for (const [name, gog, sub, pp] of [['ommcd', false, 'SWOS', false], ['ommgog', true, 'Sensible World of Soccer 96-97', false],
                                        ['ommpp', false, 'SWOS', true]]) {
      const top = path.join(R, name), dir = path.join(top, sub); game(dir, gog);
      if (pp) fs.writeFileSync(path.join(dir, 'LOADER.BIN'), 'x');
      const want = 4;                                        // (SWOS++: ENGLISH.EXE its variant, the other 3 the mod's)
      T.setOmm(true); const n = await T.installDir(new DH(top), say);
      const on = onCount(dir, gog, false) + (pp ? onCount(dir, gog, true) : 0);
      ok(n > 0 && on === want, `${lang} ${name}: the option ON from the originals: ${on}/${want} exes with its byte`);
      const n2 = await T.installDir(new DH(top), say); ok(n2 === 0, `${lang} ${name} ON again: nothing written: ${log.at(-1).slice(0, 70)}`);
      T.setOmm(false); const n3 = await T.installDir(new DH(top), say); ok(n3 === 4, `${lang} ${name} OFF: ${n3} written (the 4 exes)`);
      check(T, dir, gog, pp, `${lang} ${name} OFF`);
      T.setOmm(true); const n4 = await T.installDir(new DH(top), say);
      ok(n4 === 4 && onCount(dir, gog, false) + (pp ? onCount(dir, gog, true) : 0) === want, `${lang} ${name} ON once more: ${n4} written`);
      ok(md5(path.join(backup(dir), 'ITALIAN.EXE')) === md5(path.join(M, gog ? 'orig/gog' : 'orig', 'ITALIAN.EXE')),
         `${lang} ${name}: MOD_BACKUP = the originals after the switches`);
      T.setOmm(false);
    }
  }
  { // 4.0.3: the community pack "SWOS 16/17" (GAME + DOSBOX + CD\SWOS9697.ISO): refused, nothing written, the CD hint shown;
    // a synthetic one (CD originals + the pack's exe names, once with a MOD_BACKUP) and, with PACK1617=<folder>, a real one
    const cases = [['synthetic', false], ['synthetic + MOD_BACKUP', true]];
    if (process.env.PACK1617) cases.push(['real (' + path.basename(process.env.PACK1617) + ')', null]);
    for (const [name, bak] of cases) {
      const top = path.join(R, 'pack1617'), dir = path.join(top, 'GAME');
      if (bak === null) { fs.rmSync(top, { recursive: true, force: true }); fs.cpSync(process.env.PACK1617, top, { recursive: true }); }
      else { game(dir, false); fs.mkdirSync(path.join(top, 'DOSBOX')); fs.mkdirSync(path.join(top, 'CD'));
             fs.renameSync(path.join(dir, 'ITALIAN.EXE'), path.join(dir, 'sws_ita.exe'));
             if (bak) { fs.mkdirSync(path.join(dir, 'MOD_BACKUP')); fs.writeFileSync(path.join(dir, 'MOD_BACKUP', 'x'), 'x'); } }
      const before = tree(top), has = fs.existsSync(path.join(dir, 'MOD_BACKUP'));
      for (const pick of [top, dir]) {
        const n = await T.installDir(new DH(pick), say), l = log.at(-1);
        ok(n === 0 && l === '! ' + T.DT[lang].pack(has) && tree(top) === before,
           `${lang} SWOS 16/17 pack, ${name}, ${pick === top ? 'pack folder' : 'GAME folder'}: refused, nothing changed: ${l.slice(2, 70)}`); }
      if (bak === null) {                                    // the drop-files mode: the pack's exes are named, not patched
        T.results.length = 0;
        const fl = ['sws_ita.exe', 'english.exe'].map(x => path.join(dir, x)).filter(p => fs.existsSync(p));
        await T.handle(fl.map(p => ({ name: path.basename(p), arrayBuffer: async () => { const b = fs.readFileSync(p); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); } })));
        ok(fl.length === 2 && T.results.length === 2 && T.results.every(r => r.state === 'bad'), `${lang} SWOS 16/17 pack, dropped exes: not recognised, not patched`); }
      fs.rmSync(top, { recursive: true, force: true }); } }
  { // 4.0.1 joypad. GOG layout (DOSBOX folder + dosbox_SWOS.conf), box 1 (default on): the factory SETUP.DAT -> the calibrated one,
    // dosbox_SWOS.conf: joysticktype=fcs + timed=false (only those two lines), mapper-SVN.map (the d-pad) when absent or GOG's default,
    // a .bak of each file that existed; unticked on a re-run = undone. Own DOSBox (CD folder): box 2 (default off) = SETUP.DAT only.
    const cal = md5(path.join(M, 'tools/setup_calibrated.dat')), fac = k => path.join(M, 'orig/setup-factory', k + '.DAT');
    const dpad = path.join(M, 'tools/mapper-SVN.dpad.map'), dflt = path.join(M, 'orig/setup-factory/mapper-SVN.default.map');
    const conf0 = fs.readFileSync(path.join(M, 'orig/setup-factory/dosbox_SWOS.conf'), 'latin1');
    const same = (a, b) => fs.existsSync(a) && fs.existsSync(b) && md5(a) === md5(b);
    const joyGame = (name, gog, kind, map) => { const top = path.join(R, name), dir = path.join(top, 'SWOS'); game(dir, gog);
      if (kind) fs.copyFileSync(fac(kind), path.join(dir, 'SETUP.DAT'));
      if (gog) fs.writeFileSync(path.join(dir, 'dosbox_SWOS.conf'), conf0, 'latin1');
      if (map) fs.copyFileSync(map, path.join(dir, 'mapper-SVN.map')); return [top, dir]; };
    const J = T.DT[lang].joy, conf1ok = t => t.includes('joysticktype=fcs') && t.includes('timed=false') &&
      t.replace('joysticktype=fcs', 'joysticktype=auto').replace('timed=false', 'timed=true') === conf0;
    for (const [kind, gog] of [['CD', false], ['GOG', true]]) {
      const [top, dir] = joyGame('joy' + kind, gog, kind, null);
      const tickOwn = gog ? [true, false] : [false, true], off = [false, false];
      T.setJoy(...off); const n0 = await T.installDir(new DH(top), say), l0 = log.at(-1);
      ok(n0 > 0 && same(path.join(dir, 'SETUP.DAT'), fac(kind)) && !fs.existsSync(path.join(dir, 'SETUP.DAT.bak')) && !fs.existsSync(path.join(dir, 'mapper-SVN.map')) &&
         !l0.includes('SETUP.DAT') && (!gog || fs.readFileSync(path.join(dir, 'dosbox_SWOS.conf'), 'latin1') === conf0), `${lang} joypad ${kind} unticked, fresh: nothing touched, no joypad line`);
      T.setJoy(...tickOwn); const n = await T.installDir(new DH(top), say), l1 = log.at(-1);
      const conf1 = gog ? fs.readFileSync(path.join(dir, 'dosbox_SWOS.conf'), 'latin1') : '';
      ok(md5(path.join(dir, 'SETUP.DAT')) === cal && same(path.join(dir, 'SETUP.DAT.bak'), fac(kind)) && l1.includes(J.done) && !l1.startsWith('!') &&
         (gog ? conf1ok(conf1) && fs.readFileSync(path.join(dir, 'dosbox_SWOS.conf.bak'), 'latin1') === conf0 && l1.includes(J.conf) &&
                same(path.join(dir, 'mapper-SVN.map'), dpad) && !fs.existsSync(path.join(dir, 'mapper-SVN.map.bak')) && l1.includes(J.map)
              : !fs.existsSync(path.join(dir, 'dosbox_SWOS.conf.bak')) && !fs.existsSync(path.join(dir, 'mapper-SVN.map')) && l1.includes(J.own)),
         `${lang} joypad ${kind} ticked: calibrated + SETUP.DAT.bak = factory, logged${gog ? '; conf fcs + timed=false (only those lines) + .bak; d-pad mapper written (absent before)' : '; nothing else (own DOSBox note)'}`);
      await T.installDir(new DH(top), say);
      ok(md5(path.join(dir, 'SETUP.DAT')) === cal && same(path.join(dir, 'SETUP.DAT.bak'), fac(kind)) && log.at(-1).includes(J.already) &&
         (!gog || same(path.join(dir, 'mapper-SVN.map'), dpad)), `${lang} joypad ${kind} ticked again: kept, .bak kept, "already" logged`);
      T.setJoy(...off); await T.installDir(new DH(top), say); const l3 = log.at(-1);
      ok(same(path.join(dir, 'SETUP.DAT'), fac(kind)) && l3.includes(J.undone) && (!gog || (fs.readFileSync(path.join(dir, 'dosbox_SWOS.conf'), 'latin1') === conf0 && !fs.existsSync(path.join(dir, 'mapper-SVN.map')))),
         `${lang} joypad ${kind} unticked: undone from the .bak files${gog ? ' (the mapper we created is removed)' : ''}, logged`);
      await T.installDir(new DH(top), say);
      ok(same(path.join(dir, 'SETUP.DAT'), fac(kind)) && !log.at(-1).includes(J.undone), `${lang} joypad ${kind} unticked again: untouched`);
    }
    { const [top, dir] = joyGame('joymapdef', true, 'GOG', dflt);       // GOG's own default mapper: the d-pad version replaces it, .bak
      T.setJoy(true, false); await T.installDir(new DH(top), say);
      ok(same(path.join(dir, 'mapper-SVN.map'), dpad) && same(path.join(dir, 'mapper-SVN.map.bak'), dflt), `${lang} joypad GOG default mapper: replaced by the d-pad one, .bak = the default`);
      T.setJoy(false, false); await T.installDir(new DH(top), say);
      ok(same(path.join(dir, 'mapper-SVN.map'), dflt), `${lang} joypad GOG default mapper unticked: the default back`); }
    { const mine = path.join(R, 'mymap.map'); fs.mkdirSync(R, { recursive: true }); fs.writeFileSync(mine, fs.readFileSync(dflt, 'latin1').replace('mod_', 'mod_') + '\r\n# mine\r\n');
      const [top, dir] = joyGame('joymapmine', true, 'GOG', mine);        // the user's own mapper: untouched, logged
      T.setJoy(true, false); await T.installDir(new DH(top), say);
      ok(same(path.join(dir, 'mapper-SVN.map'), mine) && !fs.existsSync(path.join(dir, 'mapper-SVN.map.bak')) && log.at(-1).includes(J.mapkeep) && md5(path.join(dir, 'SETUP.DAT')) === cal,
         `${lang} joypad GOG own mapper: untouched, logged (SETUP.DAT + conf still done)`); }
    { const [top, dir] = joyGame('joycdown', false, 'CD', null);          // a CD folder, box 1 on (GOG's) and box 2 off: nothing (it is not a GOG layout)
      T.setJoy(true, false); await T.installDir(new DH(top), say);
      ok(same(path.join(dir, 'SETUP.DAT'), fac('CD')) && !fs.existsSync(path.join(dir, 'SETUP.DAT.bak')), `${lang} joypad not GOG, only the GOG box ticked: SETUP.DAT untouched`); }
    { // GOG's cloud_saves overlay: its SETUP.DAT shadows the game folder's; same rule there
      for (const [tag, mk] of [['factory', null], ['custom', b => { b[6] = 2; b[100] = 0x39; return b; }]]) {
        const [top, dir] = joyGame('joycloud' + tag, true, 'GOG', null); fs.mkdirSync(path.join(dir, 'cloud_saves'));
        const cs = path.join(dir, 'cloud_saves', 'SETUP.DAT'), b = Buffer.from(fs.readFileSync(fac('GOG'))); fs.writeFileSync(cs, mk ? mk(b) : b);
        const before = fs.readFileSync(cs);
        T.setJoy(true, false); await T.installDir(new DH(top), say); const l1 = log.at(-1);
        if (!mk) ok(md5(cs) === cal && same(path.join(dir, 'cloud_saves', 'SETUP.DAT.bak'), fac('GOG')) && md5(path.join(dir, 'SETUP.DAT')) === cal &&
                    l1.includes(J.cloud), `${lang} joypad cloud_saves ${tag} ticked: both SETUP.DAT calibrated, .bak beside each, logged`);
        else ok(Buffer.compare(fs.readFileSync(cs), before) === 0 && !fs.existsSync(path.join(dir, 'cloud_saves', 'SETUP.DAT.bak')) && md5(path.join(dir, 'SETUP.DAT')) === cal &&
                l1.includes(J.cloud + ' ' + J.custom), `${lang} joypad cloud_saves ${tag} ticked: its SETUP.DAT untouched, logged (the game's own one calibrated)`);
        T.setJoy(false, false); await T.installDir(new DH(top), say);
        ok(Buffer.compare(fs.readFileSync(cs), before) === 0 && same(path.join(dir, 'SETUP.DAT'), fac('GOG')), `${lang} joypad cloud_saves ${tag} unticked: everything back`);
      }
      { const [top, dir] = joyGame('joycloudnone', true, 'GOG', null); fs.mkdirSync(path.join(dir, 'cloud_saves')); T.setJoy(true, false);   // (an empty overlay dir)
        await T.installDir(new DH(top), say); ok(md5(path.join(dir, 'SETUP.DAT')) === cal && !fs.existsSync(path.join(dir, 'cloud_saves', 'SETUP.DAT')), `${lang} joypad cloud_saves empty: nothing created there`); }
    }
    for (const [kind, gog] of [['CD', false], ['GOG', true]]) {          // 4.2 KEEPKIT.DAT (kits.py, MC 13/11): the player's keeper kits, written by the game
      const [top, dir] = joyGame('keepkit' + kind, gog, kind, null);     // in its own folder; the patcher never ships, overwrites, backs up or removes it
      const kk = path.join(dir, 'KEEPKIT.DAT'), mine = Buffer.from('KEEP\x01\x00\x02\x00\x07\x00\x00\x00' + 'user data '.repeat(30), 'latin1');
      fs.writeFileSync(kk, mine);
      const same_ = () => fs.existsSync(kk) && Buffer.compare(fs.readFileSync(kk), mine) === 0 && !fs.existsSync(kk + '.bak');
      for (const [tick, what] of [[[true, true], 'ticked'], [[false, false], 'unticked (undone)'], [[true, true], 'ticked again']]) {
        T.setJoy(...tick); const n = await T.installDir(new DH(top), say);
        ok(!log.at(-1).startsWith('!') && same_() && (what !== 'ticked' || n > 0), `${lang} KEEPKIT.DAT ${kind} install ${what}: the player's file byte for byte, no .bak`);
      }
      await T.installDir(new DH(top), say);
      ok(same_(), `${lang} KEEPKIT.DAT ${kind} re-run: untouched`);
    }
    { const [top, dir] = joyGame('joycustom', true, null, null);
      const mine = Buffer.from(fs.readFileSync(fac('GOG'))); mine[6] = 2; mine[100] = 0x39; fs.writeFileSync(path.join(dir, 'SETUP.DAT'), mine);
      T.setJoy(true, false); const n = await T.installDir(new DH(top), say), l1 = log.at(-1);
      ok(n > 0 && Buffer.compare(fs.readFileSync(path.join(dir, 'SETUP.DAT')), mine) === 0 && !fs.existsSync(path.join(dir, 'SETUP.DAT.bak')) &&
         fs.readFileSync(path.join(dir, 'dosbox_SWOS.conf'), 'latin1') === conf0 && !fs.existsSync(path.join(dir, 'mapper-SVN.map')) && l1.includes(J.custom) && !l1.startsWith('!'),
         `${lang} joypad custom SETUP.DAT ticked: untouched (conf and mapper too), no .bak, logged`);
      T.setJoy(false, false); await T.installDir(new DH(top), say);
      ok(Buffer.compare(fs.readFileSync(path.join(dir, 'SETUP.DAT')), mine) === 0, `${lang} joypad custom SETUP.DAT unticked: untouched`); }
    { const [top, dir] = joyGame('joynone', false, null, null); T.setJoy(false, true);
      const n = await T.installDir(new DH(top), say), l1 = log.at(-1);
      ok(n > 0 && !fs.existsSync(path.join(dir, 'SETUP.DAT')) && !fs.existsSync(path.join(dir, 'SETUP.DAT.bak')) && l1.includes(J.none),
         `${lang} joypad missing SETUP.DAT ticked: nothing created, logged`); }
    { const [top, dir] = joyGame('joyconfonly', true, 'GOG', null); const c = conf0.replace(/\[joystick\][^[]*/, '[joystick]\r\n');   // no joysticktype / timed lines at all
      fs.writeFileSync(path.join(dir, 'dosbox_SWOS.conf'), c, 'latin1'); T.setJoy(true, false); await T.installDir(new DH(top), say);
      const t = fs.readFileSync(path.join(dir, 'dosbox_SWOS.conf'), 'latin1');
      ok(/\[joystick\]\r\njoysticktype=fcs\r\ntimed=false\r\n/.test(t), `${lang} joypad conf without the two lines: inserted in [joystick]`); }
    { // 4.0.2 keyboard mode (box 3, GOG only): SETUP.DAT keyboard only (factory), conf fcs + timed=false, the keyboard-mode mapper;
      // switching modes swaps mapper + SETUP.DAT both ways; unticking undoes it all
      const keys = path.join(M, 'tools/mapper-SVN.keys.map'), calf = path.join(M, 'tools/setup_calibrated.dat');
      const conf = d => fs.readFileSync(path.join(d, 'dosbox_SWOS.conf'), 'latin1'), mapf = d => path.join(d, 'mapper-SVN.map');
      { const [top, dir] = joyGame('joykey', true, 'GOG', null);
        T.setJoy(true, false, true); await T.installDir(new DH(top), say); const l1 = log.at(-1);
        ok(same(path.join(dir, 'SETUP.DAT'), fac('GOG')) && !fs.existsSync(path.join(dir, 'SETUP.DAT.bak')) && conf1ok(conf(dir)) &&
           same(mapf(dir), keys) && !fs.existsSync(mapf(dir) + '.bak') && l1.includes(J.kalready) && l1.includes(J.kmap) && !l1.startsWith('!'),
           `${lang} joypad keyboard mode, fresh GOG: factory SETUP.DAT kept, conf fcs + timed=false, keyboard-mode mapper written, logged`);
        T.setJoy(true, false, false); await T.installDir(new DH(top), say); const l2 = log.at(-1);
        ok(md5(path.join(dir, 'SETUP.DAT')) === cal && same(path.join(dir, 'SETUP.DAT.bak'), fac('GOG')) && same(mapf(dir), dpad) &&
           !fs.existsSync(mapf(dir) + '.bak') && l2.includes(J.done) && l2.includes(J.map), `${lang} joypad keyboard mode -> calibrated mode: SETUP.DAT calibrated, d-pad mapper`);
        T.setJoy(true, false, true); await T.installDir(new DH(top), say); const l3 = log.at(-1);
        ok(same(path.join(dir, 'SETUP.DAT'), fac('GOG')) && same(mapf(dir), keys) && l3.includes(J.kdone) && l3.includes(J.kmap),
           `${lang} joypad calibrated -> keyboard mode: factory SETUP.DAT back from the .bak, keyboard-mode mapper`);
        T.setJoy(true, false, true); await T.installDir(new DH(top), say); const l4 = log.at(-1);
        ok(same(path.join(dir, 'SETUP.DAT'), fac('GOG')) && same(mapf(dir), keys) && l4.includes(J.kalready) && !l4.includes(J.kmap),
           `${lang} joypad keyboard mode again: nothing changed`);
        T.setJoy(false, false, false); await T.installDir(new DH(top), say); const l5 = log.at(-1);
        ok(same(path.join(dir, 'SETUP.DAT'), fac('GOG')) && conf(dir) === conf0 && !fs.existsSync(mapf(dir)) && l5.includes(J.undone),
           `${lang} joypad keyboard mode unticked: conf back, our mapper removed, logged`); }
      { const [top, dir] = joyGame('joykeycal', true, null, dflt); fs.copyFileSync(calf, path.join(dir, 'SETUP.DAT'));   // calibrated, no .bak
        T.setJoy(true, false, true); await T.installDir(new DH(top), say);
        ok(same(path.join(dir, 'SETUP.DAT'), fac('GOG')) && same(mapf(dir), keys) && same(mapf(dir) + '.bak', dflt),
           `${lang} joypad keyboard mode over a calibrated SETUP.DAT without .bak: GOG's factory file, GOG's default mapper -> .bak`);
        T.setJoy(false, false, false); await T.installDir(new DH(top), say);
        ok(same(mapf(dir), dflt) && conf(dir) === conf0, `${lang} joypad keyboard mode unticked: GOG's default mapper back`); }
      { const [top, dir] = joyGame('joykeycloud', true, 'GOG', null); fs.mkdirSync(path.join(dir, 'cloud_saves'));
        const cs = path.join(dir, 'cloud_saves', 'SETUP.DAT'); fs.copyFileSync(calf, cs);
        T.setJoy(true, false, true); await T.installDir(new DH(top), say); const l1 = log.at(-1);
        ok(same(cs, fac('GOG')) && same(path.join(dir, 'SETUP.DAT'), fac('GOG')) && l1.includes(J.cloud + ' ' + J.kdone),
           `${lang} joypad keyboard mode, cloud_saves calibrated: both SETUP.DAT keyboard only, logged`); }
      { const mine = path.join(R, 'mine-k.map'); fs.writeFileSync(mine, 'key_up "key 273"\r\n');
        const [top, dir] = joyGame('joykeymine', true, 'GOG', mine);
        T.setJoy(true, false, true); await T.installDir(new DH(top), say);
        ok(same(mapf(dir), mine) && !fs.existsSync(mapf(dir) + '.bak') && log.at(-1).includes(J.mapkeep), `${lang} joypad keyboard mode, own mapper: untouched, logged`); }
      { const [top, dir] = joyGame('joykeycd', false, 'CD', null);          // a CD folder: keyboard mode is for GOG's DOSBox only
        T.setJoy(true, false, true); await T.installDir(new DH(top), say);
        ok(same(path.join(dir, 'SETUP.DAT'), fac('CD')) && !fs.existsSync(mapf(dir)), `${lang} joypad keyboard mode, CD folder: nothing`); }
      T.setJoy(true, false, false);
    }
    T.setJoy(true, false);
  }
  { const w = path.join(R, 'wrong'); fs.rmSync(w, { recursive: true, force: true }); fs.mkdirSync(w); fs.writeFileSync(path.join(w, 'x.txt'), 'x');
    const n = await T.installDir(new DH(w), say); ok(n === 0 && log.at(-1).startsWith('!'), `${lang} wrong folder: ${log.at(-1)}`); }
  let lastUp = null;
  for (const v of ups.split(',').filter(Boolean)) {          // an install patched by release v (its own page)
    const top = path.join(R, 'up' + v), dir = path.join(top, 'SWOS'); game(dir, false);
    const O = load(path.join(M, 'orig/old-patchers', `patcher-v${v}.html`), 'en');
    const files = [...['ITALIAN.EXE', 'ENGLISH.EXE', 'FRENCH.EXE', 'GERMAN.EXE'].map(x => path.join(dir, x)),
                   ...fs.readdirSync(path.join(dir, 'DATA')).map(x => path.join(dir, 'DATA', x))];
    await O.handle(files.map(f => ({ name: path.basename(f), arrayBuffer: async () => { const b = fs.readFileSync(f); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); } })));
    let w = 0;
    for (const r of O.results) if (r.state === 'ok' && !r.patch.id.includes('SWOS++') && !r.patch.id.includes('(GOG)')) { fs.writeFileSync(path.join(dir, r.patch.target), Buffer.from(r.out)); w++; }
    const old = md5(path.join(dir, 'ITALIAN.EXE')), same = old === md5(path.join(rel, 'SWOS', 'ITALIAN.EXE'));   // (v = this build)
    const n = await T.installDir(new DH(top), say);
    ok(same ? n === 0 : n > 0, `${lang} update over ${v} (${w} files of ${v}): ${n} written${same ? ' (= this build)' : ''}`);
    check(T, dir, false, false, `${lang} update over ${v}`);
    if (!same) { ok(md5(path.join(backup(dir), 'ITALIAN.EXE')) === old, `${lang} update over ${v}: MOD_BACKUP = the ${v} exe`); lastUp = [v, O]; }
  }
  if (T.installCopy && lastUp) {                             // 4.0.6: a new-folder install made by the last earlier release, updated
    const [v, O] = lastUp, nd = path.join(R, 'newup'), src = path.join(R, 'pfsrc'); game(src, false); game(path.join(nd, 'SWOS'), false);
    for (const r of O.results) if (r.state === 'ok' && !r.patch.id.includes('SWOS++') && !r.patch.id.includes('(GOG)')) fs.writeFileSync(path.join(nd, 'SWOS', r.patch.target), Buffer.from(r.out));
    const n3 = await T.installCopy(new RO(src), new DH(nd), say);
    ok(n3 > 0 && log.at(-1).endsWith(T.DT[lang].newplay), `${lang} new folder made by ${v}, updated with the second button: ${n3} written`);
    check(T, path.join(nd, 'SWOS'), false, false, `${lang} new folder made by ${v}, updated`);
  }
}
console.log(fail ? `${fail} FAILED` : 'ALL OK');
process.exit(fail ? 1 : 0);
