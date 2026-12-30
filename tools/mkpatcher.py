"""Build the release patcher: one self-contained HTML page that turns the user's original files into the mod.

Only differences are shipped. Each patched file is encoded as a list of operations on the user's original:
  COPY  (offset, length) from the original file   -> original game bytes are never included
  INSERT bytes                                      -> only what the mod wrote (code, names, tables, squads)
Copies need a 16-byte match, so inserted runs hold at most short fragments of original bytes.

Encoding (little endian varints): header 'SWD1'; then ops until the end:
  varint (length << 1 | kind)   kind 0 = COPY, 1 = INSERT
  COPY:   zigzag varint (source offset - end of the previous copy)
  INSERT: length raw bytes
The page checks the md5 of every input and of every result, so a wrong or modified original is refused.

Usage: python3 tools/mkpatcher.py   (after `patch.py it|en|fr|de`), writes release/swos-9697-mod-patcher.html
"""
import base64
import hashlib
import json
import os
import re
import struct
import zlib

ROOT = os.path.join(os.path.dirname(__file__), '..')
VERSION = '4.3.1'
BLOCK = 16
FILES = [  # (id, original path, patched path, file name in the game folder)
    ('ITALIAN.EXE', 'orig/ITALIAN.EXE', 'c/SWOS/ITALIAN.EXE', 'ITALIAN.EXE'),
    ('ENGLISH.EXE', 'orig/ENGLISH.EXE', 'c/SWOS/ENGLISH.EXE', 'ENGLISH.EXE'),
    ('FRENCH.EXE', 'orig/FRENCH.EXE', 'c/SWOS/FRENCH.EXE', 'FRENCH.EXE'),
    ('GERMAN.EXE', 'orig/GERMAN.EXE', 'c/SWOS/GERMAN.EXE', 'GERMAN.EXE'),
    ('TEAM.020', 'orig/DATA/TEAM.020', 'c/SWOS/DATA/TEAM.020', 'DATA/TEAM.020'),
    # 2.5: Australia (NSL 1996-97), New Zealand (NSSL 1996-97), USA (MLS 1997): changed original files
    ('TEAM.044', 'orig/DATA/TEAM.044', 'c/SWOS/DATA/TEAM.044', 'DATA/TEAM.044'),
    ('TEAM.062', 'orig/DATA/TEAM.062', 'c/SWOS/DATA/TEAM.062', 'DATA/TEAM.062'),
    ('TEAM.073', 'orig/DATA/TEAM.073', 'c/SWOS/DATA/TEAM.073', 'DATA/TEAM.073'),
    # 4.0: INTER MILAN -> INTER, AC MILAN -> MILAN (patch.rename_clubs): changed original files
    ('EUROCUP.TMD', 'orig/DATA/EUROCUP.TMD', 'c/SWOS/DATA/EUROCUP.TMD', 'DATA/EUROCUP.TMD'),
    ('UEFACUP.TMD', 'orig/DATA/UEFACUP.TMD', 'c/SWOS/DATA/UEFACUP.TMD', 'DATA/UEFACUP.TMD'),
    ('POOLPLYR.DAT', 'orig/DATA/POOLPLYR.DAT', 'c/SWOS/DATA/POOLPLYR.DAT', 'DATA/POOLPLYR.DAT'),
    # 4.0.6: white-haired players (packs/white-hair.csv: byte 25 bit 2) in original team files
    ('TEAM.008', 'orig/DATA/TEAM.008', 'c/SWOS/DATA/TEAM.008', 'DATA/TEAM.008'),
    ('TEAM.080', 'orig/DATA/TEAM.080', 'c/SWOS/DATA/TEAM.080', 'DATA/TEAM.080'),
    # 3.3.0: purple clubs (kit colour 10) in original team files the mod did not change before
    ('TEAM.001', 'orig/DATA/TEAM.001', 'c/SWOS/DATA/TEAM.001', 'DATA/TEAM.001'),
    ('TEAM.002', 'orig/DATA/TEAM.002', 'c/SWOS/DATA/TEAM.002', 'DATA/TEAM.002'),
    ('TEAM.013', 'orig/DATA/TEAM.013', 'c/SWOS/DATA/TEAM.013', 'DATA/TEAM.013'),
    ('TEAM.035', 'orig/DATA/TEAM.035', 'c/SWOS/DATA/TEAM.035', 'DATA/TEAM.035'),
    ('TEAM.047', 'orig/DATA/TEAM.047', 'c/SWOS/DATA/TEAM.047', 'DATA/TEAM.047'),
    ('TEAM.055', 'orig/DATA/TEAM.055', 'c/SWOS/DATA/TEAM.055', 'DATA/TEAM.055'),
    ('TEAM.071', 'orig/DATA/TEAM.071', 'c/SWOS/DATA/TEAM.071', 'DATA/TEAM.071'),
    # 4.3: single 1996-97 players corrected (packs/fixes-9697.tsv, fix9697.py) in original files the mod did not change before
    ('TEAM.018', 'orig/DATA/TEAM.018', 'c/SWOS/DATA/TEAM.018', 'DATA/TEAM.018'),
    ('TEAM.025', 'orig/DATA/TEAM.025', 'c/SWOS/DATA/TEAM.025', 'DATA/TEAM.025'),
    ('TEAM.026', 'orig/DATA/TEAM.026', 'c/SWOS/DATA/TEAM.026', 'DATA/TEAM.026'),
    ('TEAM.033', 'orig/DATA/TEAM.033', 'c/SWOS/DATA/TEAM.033', 'DATA/TEAM.033'),
    ('TEAM.036', 'orig/DATA/TEAM.036', 'c/SWOS/DATA/TEAM.036', 'DATA/TEAM.036'),
    ('TEAM.040', 'orig/DATA/TEAM.040', 'c/SWOS/DATA/TEAM.040', 'DATA/TEAM.040'),
    ('TEAM.041', 'orig/DATA/TEAM.041', 'c/SWOS/DATA/TEAM.041', 'DATA/TEAM.041'),
    ('TEAM.046', 'orig/DATA/TEAM.046', 'c/SWOS/DATA/TEAM.046', 'DATA/TEAM.046'),
    # Roadmap 2 (1.1): new African countries (africa.py), shipped whole (orig None): produced together with TEAM.020
    ('TEAM.052', None, 'c/SWOS/DATA/TEAM.052', 'DATA/TEAM.052'),
    ('TEAM.053', None, 'c/SWOS/DATA/TEAM.053', 'DATA/TEAM.053'),
    ('TEAM.054', None, 'c/SWOS/DATA/TEAM.054', 'DATA/TEAM.054'),
    ('TEAM.056', None, 'c/SWOS/DATA/TEAM.056', 'DATA/TEAM.056'),
    ('TEAM.058', None, 'c/SWOS/DATA/TEAM.058', 'DATA/TEAM.058'),
    ('TEAM.061', None, 'c/SWOS/DATA/TEAM.061', 'DATA/TEAM.061'),
    ('TEAM.063', None, 'c/SWOS/DATA/TEAM.063', 'DATA/TEAM.063'),
    ('TEAM.086', None, 'c/SWOS/DATA/TEAM.086', 'DATA/TEAM.086'),
    ('TEAM.087', None, 'c/SWOS/DATA/TEAM.087', 'DATA/TEAM.087'),
    ('TEAM.088', None, 'c/SWOS/DATA/TEAM.088', 'DATA/TEAM.088'),
    # 2.0: classic tourneys (historic.py): World Cup 1982, Mitropa Cup 1934, FA Cup 1871-72
    ('TEAM.089', None, 'c/SWOS/DATA/TEAM.089', 'DATA/TEAM.089'),
    ('TEAM.090', None, 'c/SWOS/DATA/TEAM.090', 'DATA/TEAM.090'),
    ('TEAM.091', None, 'c/SWOS/DATA/TEAM.091', 'DATA/TEAM.091'),
    ('TEAM.146', None, 'c/SWOS/DATA/TEAM.146', 'DATA/TEAM.146'),   # 3.2: World Cup 1934 (tourney pack)
    # 2.6: DDR 1988-89 (packs/ddr-1988-89, mkseason.py): Oberliga clubs, FDGB-Pokal-only clubs
    ('TEAM.092', None, 'c/SWOS/DATA/TEAM.092', 'DATA/TEAM.092'),
    ('TEAM.093', None, 'c/SWOS/DATA/TEAM.093', 'DATA/TEAM.093'),
    # 2.6: European cups 1988-89 (same pack): foreign clubs of CC, CWC, UEFA
    ('TEAM.094', None, 'c/SWOS/DATA/TEAM.094', 'DATA/TEAM.094'),
    ('TEAM.095', None, 'c/SWOS/DATA/TEAM.095', 'DATA/TEAM.095'),
    ('TEAM.096', None, 'c/SWOS/DATA/TEAM.096', 'DATA/TEAM.096'),
    # 3.0: career world Europe 1984-85 (packs/europe-1984-85, DaniSwos's database): league and cup-only clubs, world table
    ('TEAM.101', None, 'c/SWOS/DATA/TEAM.101', 'DATA/TEAM.101'),
    ('TEAM.102', None, 'c/SWOS/DATA/TEAM.102', 'DATA/TEAM.102'),
    ('TEAM.103', None, 'c/SWOS/DATA/TEAM.103', 'DATA/TEAM.103'),
    ('TEAM.104', None, 'c/SWOS/DATA/TEAM.104', 'DATA/TEAM.104'),
    ('TEAM.105', None, 'c/SWOS/DATA/TEAM.105', 'DATA/TEAM.105'),
    ('TEAM.106', None, 'c/SWOS/DATA/TEAM.106', 'DATA/TEAM.106'),
    ('TEAM.107', None, 'c/SWOS/DATA/TEAM.107', 'DATA/TEAM.107'),
    ('TEAM.108', None, 'c/SWOS/DATA/TEAM.108', 'DATA/TEAM.108'),
    ('TEAM.109', None, 'c/SWOS/DATA/TEAM.109', 'DATA/TEAM.109'),
    ('TEAM.110', None, 'c/SWOS/DATA/TEAM.110', 'DATA/TEAM.110'),
    ('TEAM.111', None, 'c/SWOS/DATA/TEAM.111', 'DATA/TEAM.111'),
    ('TEAM.112', None, 'c/SWOS/DATA/TEAM.112', 'DATA/TEAM.112'),
    ('TEAM.113', None, 'c/SWOS/DATA/TEAM.113', 'DATA/TEAM.113'),
    ('TEAM.114', None, 'c/SWOS/DATA/TEAM.114', 'DATA/TEAM.114'),
    ('TEAM.115', None, 'c/SWOS/DATA/TEAM.115', 'DATA/TEAM.115'),
    ('TEAM.116', None, 'c/SWOS/DATA/TEAM.116', 'DATA/TEAM.116'),
    ('TEAM.117', None, 'c/SWOS/DATA/TEAM.117', 'DATA/TEAM.117'),
    ('TEAM.118', None, 'c/SWOS/DATA/TEAM.118', 'DATA/TEAM.118'),
    ('TEAM.119', None, 'c/SWOS/DATA/TEAM.119', 'DATA/TEAM.119'),
    ('TEAM.120', None, 'c/SWOS/DATA/TEAM.120', 'DATA/TEAM.120'),
    ('TEAM.121', None, 'c/SWOS/DATA/TEAM.121', 'DATA/TEAM.121'),
    ('TEAM.122', None, 'c/SWOS/DATA/TEAM.122', 'DATA/TEAM.122'),
    ('TEAM.123', None, 'c/SWOS/DATA/TEAM.123', 'DATA/TEAM.123'),
    ('TEAM.124', None, 'c/SWOS/DATA/TEAM.124', 'DATA/TEAM.124'),
    ('TEAM.125', None, 'c/SWOS/DATA/TEAM.125', 'DATA/TEAM.125'),
    ('TEAM.126', None, 'c/SWOS/DATA/TEAM.126', 'DATA/TEAM.126'),
    ('TEAM.127', None, 'c/SWOS/DATA/TEAM.127', 'DATA/TEAM.127'),
    ('TEAM.128', None, 'c/SWOS/DATA/TEAM.128', 'DATA/TEAM.128'),
    ('TEAM.129', None, 'c/SWOS/DATA/TEAM.129', 'DATA/TEAM.129'),
    ('TEAM.130', None, 'c/SWOS/DATA/TEAM.130', 'DATA/TEAM.130'),
    ('TEAM.131', None, 'c/SWOS/DATA/TEAM.131', 'DATA/TEAM.131'),
    ('TEAM.132', None, 'c/SWOS/DATA/TEAM.132', 'DATA/TEAM.132'),
    ('TEAM.133', None, 'c/SWOS/DATA/TEAM.133', 'DATA/TEAM.133'),
    ('TEAM.134', None, 'c/SWOS/DATA/TEAM.134', 'DATA/TEAM.134'),
    ('TEAM.135', None, 'c/SWOS/DATA/TEAM.135', 'DATA/TEAM.135'),
    ('TEAM.136', None, 'c/SWOS/DATA/TEAM.136', 'DATA/TEAM.136'),
    ('TEAM.137', None, 'c/SWOS/DATA/TEAM.137', 'DATA/TEAM.137'),
    ('TEAM.138', None, 'c/SWOS/DATA/TEAM.138', 'DATA/TEAM.138'),
    ('TEAM.139', None, 'c/SWOS/DATA/TEAM.139', 'DATA/TEAM.139'),
    ('TEAM.140', None, 'c/SWOS/DATA/TEAM.140', 'DATA/TEAM.140'),
    ('TEAM.141', None, 'c/SWOS/DATA/TEAM.141', 'DATA/TEAM.141'),
    ('TEAM.142', None, 'c/SWOS/DATA/TEAM.142', 'DATA/TEAM.142'),
    ('TEAM.143', None, 'c/SWOS/DATA/TEAM.143', 'DATA/TEAM.143'),
    ('TEAM.144', None, 'c/SWOS/DATA/TEAM.144', 'DATA/TEAM.144'),
    ('TEAM.145', None, 'c/SWOS/DATA/TEAM.145', 'DATA/TEAM.145'),      # Italy 1947-48 (CLASSIC SEASONS)
    ('WORLD04.TMD', None, 'c/SWOS/DATA/WORLD04.TMD', 'DATA/WORLD04.TMD'),
    # 3.1: the national teams of the Europe 1984-85 world (packs/europe-1984-85/national), in place of TEAM.080-085
    ('TEAM.180', None, 'c/SWOS/DATA/TEAM.180', 'DATA/TEAM.180'),
    ('TEAM.181', None, 'c/SWOS/DATA/TEAM.181', 'DATA/TEAM.181'),
    ('TEAM.182', None, 'c/SWOS/DATA/TEAM.182', 'DATA/TEAM.182'),
    ('TEAM.183', None, 'c/SWOS/DATA/TEAM.183', 'DATA/TEAM.183'),
    ('TEAM.184', None, 'c/SWOS/DATA/TEAM.184', 'DATA/TEAM.184'),
    ('TEAM.185', None, 'c/SWOS/DATA/TEAM.185', 'DATA/TEAM.185'),
    # 4.0.6: the long dugouts (dugout.py, benchx block 2): the match pitches' maps, their patterns (the 3rd column's
    # new ones in every BLK: PITCH1-4.BLK were missing until 4.0.6 I8 - a disk with the new maps and the old BLKs
    # drew the tiles past the file's end from RAM, noise on z486), the 16-colour maps
    # 4.1 (41-vandug): the long art under its own names (dugout.long_names), each a delta from the user's own
    # PITCHn / SWCPICHn (the page matches a source by md5: one original feeds two entries); the game's PITCH1-5 stay
    # original (the exe loads the long set only for a bench over 5)
    ('PITCHA.DAT', 'orig/PITCH1.DAT', 'c/SWOS/PITCHA.DAT', 'PITCHA.DAT'),
    ('PITCHB.DAT', 'orig/PITCH2.DAT', 'c/SWOS/PITCHB.DAT', 'PITCHB.DAT'),
    ('PITCHC.DAT', 'orig/PITCH3.DAT', 'c/SWOS/PITCHC.DAT', 'PITCHC.DAT'),
    ('PITCHD.DAT', 'orig/PITCH4.DAT', 'c/SWOS/PITCHD.DAT', 'PITCHD.DAT'),
    ('PITCHE.DAT', 'orig/PITCH5.DAT', 'c/SWOS/PITCHE.DAT', 'PITCHE.DAT'),
    ('PITCHA.BLK', 'orig/PITCH1.BLK', 'c/SWOS/PITCHA.BLK', 'PITCHA.BLK'),
    ('PITCHB.BLK', 'orig/PITCH2.BLK', 'c/SWOS/PITCHB.BLK', 'PITCHB.BLK'),
    ('PITCHC.BLK', 'orig/PITCH3.BLK', 'c/SWOS/PITCHC.BLK', 'PITCHC.BLK'),
    ('PITCHD.BLK', 'orig/PITCH4.BLK', 'c/SWOS/PITCHD.BLK', 'PITCHD.BLK'),
    ('PITCHE.BLK', 'orig/PITCH5.BLK', 'c/SWOS/PITCHE.BLK', 'PITCHE.BLK'),
    ('SWCPICHA.P16', 'orig/SWCPICH1.P16', 'c/SWOS/SWCPICHA.P16', 'SWCPICHA.P16'),
    ('SWCPICHB.P16', 'orig/SWCPICH2.P16', 'c/SWOS/SWCPICHB.P16', 'SWCPICHB.P16'),
    ('SWCPICHC.P16', 'orig/SWCPICH3.P16', 'c/SWOS/SWCPICHC.P16', 'SWCPICHC.P16'),
    ('SWCPICHD.P16', 'orig/SWCPICH4.P16', 'c/SWOS/SWCPICHD.P16', 'SWCPICHD.P16'),
    ('SWCPICHE.P16', 'orig/SWCPICH5.P16', 'c/SWOS/SWCPICHE.P16', 'SWCPICHE.P16'),
    # GOG release (2013): same files, 2 bytes changed in each exe (a national cup's months); TEAM.020 identical.
    # Originals in orig/gog/, built with patch.patch_exe(orig/gog/X, c/gog/X, ...)
    ('ITALIAN.EXE (GOG)', 'orig/gog/ITALIAN.EXE', 'c/gog/ITALIAN.EXE', 'ITALIAN.EXE'),
    ('ENGLISH.EXE (GOG)', 'orig/gog/ENGLISH.EXE', 'c/gog/ENGLISH.EXE', 'ENGLISH.EXE'),
    ('FRENCH.EXE (GOG)', 'orig/gog/FRENCH.EXE', 'c/gog/FRENCH.EXE', 'FRENCH.EXE'),
    ('GERMAN.EXE (GOG)', 'orig/gog/GERMAN.EXE', 'c/gog/GERMAN.EXE', 'GERMAN.EXE'),
    # 2.7: SWOS++ (Zlatko Karakas) on the modded English exe, built by tools/swospp.py from the two ENGLISH.EXE above
    ('ENGLISH.EXE + SWOS++', 'orig/ENGLISH.EXE', 'c/swospp/ENGLISH.EXE', 'ENGLISH.EXE'),
    ('ENGLISH.EXE + SWOS++ (GOG)', 'orig/gog/ENGLISH.EXE', 'c/swospp/gog/ENGLISH.EXE', 'ENGLISH.EXE'),
]
BUILD = os.environ.get('PATCHER_BUILD')   # e.g. c/REL30: built files read from there instead of c/ (c/SWOS -> c/REL30/SWOS)
if BUILD:
    FILES = [(i, o, BUILD + '/' + p[2:] if p.startswith('c/') else p, t) for i, o, p, t in FILES]
SWOSPP_BASE = {'ENGLISH.EXE + SWOS++': 'ENGLISH.EXE', 'ENGLISH.EXE + SWOS++ (GOG)': 'ENGLISH.EXE (GOG)'}
# Career worlds' own files, named by mkseason from the build's packs instead of listed by hand: the team files of a
# world with a namespace of its own (TMWn.nnn, several worlds in one exe), the managed club's extra players (XTRA.nnn /
# XTWn.nnn; 4.3: the off-file pools' extras XP<w><file>.DAT, mkseason.pool_xtra_files), a world's first-season European clubs (WORLDnn.TMD) and foreign-market pool (POOLnn.DAT), the FORMAT
# pages' texts (FMTxx[world].DAT, fmtgame.py). Not a listing of
# the DATA folder: release dirs keep stale test files (WORLD01.TMD, WORLD03.TMD). New files: produced with TEAM.020.


def world_entries(data_dir=None):
    """FILES rows for the per-world files the build writes (mkseason, the release packs or SEASON_PACKS) and the list
    above lacks; each must exist in the build's DATA."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import mkseason
    data_dir = data_dir or os.path.join(ROOT, BUILD or 'c', 'SWOS', 'DATA')
    listed = {t for _, _, _, t in FILES}
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):          # (the packs' build logs)
        import guests                                        # (4.0: the off-file pools RS<w><file>.DAT and the
        names = sorted(set(mkseason.ns_team_files()) | set(mkseason.xtra_files()) | set(mkseason.world_files())
                       | set(mkseason.rs_files()) | set(mkseason.pool_xtra_shipped()) | set(guests.team_files())    # continental cups' guest files)
                       | set(mkseason.nat_today_names()))             # (4.0.6: today's national team names)
        import fmtgame                                       # the FORMAT page's texts (fmtpage.py), per world
        names = sorted(set(names) | set(fmtgame.file_names([e if os.sep in e else os.path.join(mkseason.PACKS, e)
                                                            for e in mkseason.ENABLED])))
        import zones                                         # the league tables' zone colours, per world
        names = sorted(set(names) | set(zones.file_names([e if os.sep in e else os.path.join(mkseason.PACKS, e)
                                                          for e in mkseason.ENABLED])))
        import lpreal                                        # 4.0.5: the real league-phase fixtures (season 1)
        names = sorted(set(names) | set(lpreal.file_names()))
        import lgreal                                        # 4.0.5: the real league calendars (season 1)
        names = sorted(set(names) | set(lgreal.file_names()))
        import bteam                                         # 4.0.6: the B teams' links + birth years (BAGE.nnn)
        names = sorted(set(names) | set(bteam.files()))
    if os.path.exists(os.path.join(data_dir, 'KITFIX.DAT')):   # (4.0.5 kitfix.py: the kits shipped before that the
        names = sorted(set(names) | {'KITFIX.DAT'})          # build's team files changed - the career kit refresh)
    if os.path.exists(os.path.join(data_dir, 'STRMAP41.DAT')):   # (4.2 strmap.py: a 4.1 save's past-season names;
        names = sorted(set(names) | {'STRMAP41.DAT'})              # buildrel.sh writes it once the 4.1 names are pinned)
    if os.path.exists(os.path.join(data_dir, 'KCOL.DAT')):       # (4.3 KC50 kcol.py: the new kit colours' table, codes
        names = sorted(set(names) | {'KCOL.DAT'})                  # 12..; shipped with the team files that use them)
    if os.path.exists(os.path.join(data_dir, 'FRSS.DAT')):       # (4.2 frstr.py: the friendlies' strength tables, every
        names = sorted(set(names) | {'FRSS.DAT'})                  # world; patch_exe writes it, buildrel.sh asserts it)
    mkt = [n for n in ('MARKET.BIN', 'PIDMAP.W5', 'NAMES.W5', 'SMW5.DAT') if os.path.exists(os.path.join(data_dir, n))]
    assert len(mkt) in (0, 4), f'4.3 market DATA files: all four or none, {data_dir} has {mkt}'
    if mkt:                                                       # (MC 20/11: the interim PIDMAP lineage never ships once
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cpumarket'))   # data/pidreg/W5.tsv
        __import__('mktdata').check_lineage(data_dir)            #  exists)
    if mkt:                                                       # (4.3 R, the Gueye fix 29/11: cpumarket/prevslot.py's
        assert os.path.exists(os.path.join(data_dir, 'PREVSLOT.W5')), \
            f'4.3 market DATA without PREVSLOT.W5 (mktdata.py: PREV_DATA = the previous release\'s DATA): {data_dir}'
        mkt.append('PREVSLOT.W5')                                 #  slot map; a market build ships it, the new-file rule)
    names = sorted(set(names) | set(mkt))                          # (4.3 cpumarket/mktdata.py: the CPU market's files,
    #                                                                 a build that links the market; buildrel.sh writes them)
    names = sorted(set(names) | {n for n in os.listdir(data_dir)      # (4.0.6 stadium.py: the stadium names, one
                                 if re.fullmatch(r'STAD(TEAM|TMW\d)\.DAT', n)})   # file per team-file namespace)
    rows = [(n, None, os.path.relpath(os.path.join(data_dir, n), ROOT), 'DATA/' + n) for n in names
            if 'DATA/' + n not in listed]
    missing = [r[0] for r in rows if not os.path.exists(os.path.join(ROOT, r[2]))]
    assert not missing, f'per-world files missing in {data_dir}: {missing}'
    return rows


_k = next(i for i, f in enumerate(FILES) if f[0].endswith('(GOG)'))
FILES[_k:_k] = world_entries()
# 4.2 KEEPKIT.DAT (kits.py, MC 13/11): the player's keeper kits (SELECT KITS > SEMPRE), written by the game in its own
# folder - a user file: the patcher never ships, overwrites or removes it
assert not any(t.upper().rsplit('/', 1)[-1] == 'KEEPKIT.DAT' for _, _, _, t in FILES), 'mkpatcher: KEEPKIT.DAT is the player\'s'


def root_unlisted(build_dir=None):
    """The game folder's files of the build (c/SWOS) that differ from their original in orig/ and no FILES row ships
    (4.0.6: PITCH1-4.BLK grew with the 3rd dugout column, the list kept PITCH5.BLK only)."""
    d = os.path.join(ROOT, build_dir or os.path.join(BUILD or 'c', 'SWOS'))
    listed = {t.upper() for _, _, p, t in FILES if '/' not in t and os.path.normpath(os.path.dirname(os.path.join(ROOT, p))) == os.path.normpath(d)}
    out = []
    for n in sorted(os.listdir(d)):
        o = os.path.join(ROOT, 'orig', n)
        if os.path.isfile(os.path.join(d, n)) and os.path.isfile(o) and n.upper() not in listed and \
                open(o, 'rb').read() != open(os.path.join(d, n), 'rb').read():
            out.append(n)
    return out


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7f
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def zigzag(n):
    return (n << 1) ^ (n >> 63)


def encode(src, dst):
    index = {}
    for i in range(len(src) - BLOCK + 1):
        index.setdefault(src[i:i + BLOCK], []).append(i)
    ops = bytearray(b'SWD1')
    lit = bytearray()
    last = 0
    i = 0
    inserted = 0

    def flush():
        nonlocal inserted
        if lit:
            ops.extend(varint(len(lit) << 1 | 1))
            ops.extend(lit)
            inserted += len(lit)
            lit.clear()

    while i < len(dst):
        best_len, best_at = 0, 0
        for at in index.get(dst[i:i + BLOCK], [])[:64]:
            n = BLOCK
            while i + n < len(dst) and at + n < len(src) and dst[i + n] == src[at + n]:
                n += 1
            if n > best_len:
                best_len, best_at = n, at
                if at == last:
                    break
        if best_len >= BLOCK:
            flush()
            ops.extend(varint(best_len << 1))
            ops.extend(varint(zigzag(best_at - last)))
            last = best_at + best_len
            i += best_len
        else:
            lit.append(dst[i])
            i += 1
    flush()
    return bytes(ops), inserted


def decode(src, ops):
    assert ops[:4] == b'SWD1'
    out = bytearray()
    p, last = 4, 0

    def rd():
        nonlocal p
        n = shift = 0
        while True:
            b = ops[p]
            p += 1
            n |= (b & 0x7f) << shift
            shift += 7
            if not b & 0x80:
                return n
    while p < len(ops):
        v = rd()
        n, kind = v >> 1, v & 1
        if kind:
            out += ops[p:p + n]
            p += n
        else:
            z = rd()
            at = last + ((z >> 1) ^ -(z & 1))
            out += src[at:at + n]
            last = at + n
    return bytes(out)


def pack(ops):
    """4.0: a delta as the page stores it: raw deflate (the page inflates it with DecompressionStream), base64."""
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return base64.b64encode(c.compress(ops) + c.flush()).decode()


def unpack(e):
    """An entry's delta bytes (4.0 pages: 'z' = deflated; older pages: plain)."""
    raw = base64.b64decode(e['delta'])
    return zlib.decompress(raw, -15) if e.get('z') else raw


OLD = os.path.join(ROOT, 'orig', 'old-patchers')       # the patchers published with every release (gh release download)


def old_outputs():
    """{(file id, md5): (bytes, version)} of every modded file the earlier releases produced (their patcher applied to the
    originals), so that a user who keeps the modded game can be upgraded without going back to the originals."""
    import glob
    import re
    found = {}
    for f in sorted(glob.glob(os.path.join(OLD, 'patcher-v*.html'))):
        ver = re.search(r'patcher-v(.*)\.html', f).group(1)
        page = open(f, encoding='utf-8').read()
        table = json.loads(re.search(r'PATCHES\s*=\s*(\[.*?\]);\s*\n', page, re.S).group(1))
        for e in table:
            if 'from' in e or 'via' in e or 'opt' in e:   # upgrade / extra-source entries: their output is also produced from
                continue                                    # the original; 'opt' (joypad set-up, 4.0.1+): not game files
            orig = next((o for fid, o, _, _ in FILES if fid == e['id']), None)
            src = open(os.path.join(ROOT, orig), 'rb').read() if orig else b''
            if e['md5']:
                assert hashlib.md5(src).hexdigest() == e['md5'], (ver, e['id'])
            out = decode(src, unpack(e))
            assert hashlib.md5(out).hexdigest() == e['out_md5'], (ver, e['id'])
            found.setdefault((e['id'], e['out_md5']), (out, ver))
            if e.get('omm') is not None:              # 4.1+: the same exe with the 'Original main menu' byte set
                on = bytearray(out)
                on[e['omm']] = 1
                assert hashlib.md5(on).hexdigest() == e['omm_md5'], (ver, e['id'], 'omm')
                found.setdefault((e['id'], e['omm_md5']), (bytes(on), ver))
    return found


def upgrades(entries):
    """Extra entries: old modded file (recognised by its md5) -> this release's file. Old files identical to the new one
    need nothing (the page says 'already up to date')."""
    cur = {e['id']: e for e in entries}
    extra = []
    olds = sorted(old_outputs().items(), key=lambda kv: (kv[0][0], kv[1][1]))
    # an old modded English exe can also become mod + SWOS++
    olds += [((v, md5), ov) for (fid, md5), ov in olds for v, b in SWOSPP_BASE.items() if b == fid]
    for (fid, md5), (old, ver) in olds:
        e = cur.get(fid)
        if e is None or md5 == e['out_md5'] or any(x['id'] == fid and x['md5'] == md5 for x in entries + extra):
            continue
        dst = open(os.path.join(ROOT, next(p for i, _, p, _ in FILES if i == fid)), 'rb').read()
        ops, inserted = encode(old, dst)
        assert decode(old, ops) == dst
        x = {'id': fid, 'target': e['target'], 'size': len(old), 'md5': md5, 'out_md5': e['out_md5'],
             'out_size': e['out_size'], 'from': ver, 'z': 1}
        orig = next((o for i, o, _, _ in FILES if i == fid), None)
        if orig and e['md5']:               # 4.0: back to the original first (an old mod exe still holds almost every
            src = open(os.path.join(ROOT, orig), 'rb').read()   # original byte: a few KB), then this release's own
            inv, _ = encode(old, src)       # delta from the original (stored once): 'mid' = the original's md5 / size
            assert decode(old, inv) == src and hashlib.md5(src).hexdigest() == e['md5']
            if len(inv) < len(ops):
                ops = inv
                x.update(mid_md5=e['md5'], mid_size=len(src))
        x['delta'] = pack(ops)
        extra.append(x)
        print(f'  upgrade {fid} from {ver}: delta {len(ops)} bytes' + (' (via the original)' if 'mid_md5' in x else ''))
    return extra


def build_swospp():
    """c/swospp/[gog/]ENGLISH.EXE = this release's English exes + SWOS++ (tools/swospp.py)."""
    import swospp
    c = (BUILD or 'c') + '/'
    for src, dst in ((c + 'SWOS/ENGLISH.EXE', c + 'swospp/ENGLISH.EXE'), (c + 'gog/ENGLISH.EXE', c + 'swospp/gog/ENGLISH.EXE')):
        os.makedirs(os.path.dirname(os.path.join(ROOT, dst)), exist_ok=True)
        swospp.install(os.path.join(ROOT, src), os.path.join(ROOT, dst))


def swospp_sources(entries):
    """Extra entries for the SWOS++ variants: from an original game that already has SWOS++ (patchit.com install),
    and from this release's plain English exe (add SWOS++ to an up-to-date game)."""
    import swospp
    cur = {e['id']: e for e in entries}
    extra = []
    for vid, base in SWOSPP_BASE.items():
        e = cur[vid]
        dst = open(os.path.join(ROOT, next(p for i, _, p, _ in FILES if i == vid)), 'rb').read()
        orig = open(os.path.join(ROOT, next(o for i, o, _, _ in FILES if i == base)), 'rb').read()
        plain = open(os.path.join(ROOT, next(p for i, _, p, _ in FILES if i == base)), 'rb').read()
        for src, via in ((swospp.patchit(orig), 'swospp'), (plain, 'mod')):
            if any(x['id'] == vid and x['md5'] == hashlib.md5(src).hexdigest() for x in entries + extra):
                continue
            ops, inserted = encode(src, dst)
            assert decode(src, ops) == dst
            extra.append({'id': vid, 'target': e['target'], 'size': len(src), 'md5': hashlib.md5(src).hexdigest(),
                          'out_md5': e['out_md5'], 'out_size': e['out_size'], 'delta': pack(ops), 'z': 1,
                          'via': via})
            print(f'  {vid} via {via}: delta {len(ops)} bytes')
    return extra


SETUP_FACTORY = [('CD', 'orig/setup-factory/CD.DAT', '7ebf215f2ebba6bcdb9d1d1dc068656dfef8fa87'),     # (sha1: the 105-byte file of the
                 ('GOG', 'orig/setup-factory/GOG.DAT', '63acdb5ee45f3085fadeeb2561fce9982d747f11')]    # CD / of GOG: controls 1, no calibration)
SETUP_CALIBRATED = 'tools/setup_calibrated.dat'      # 4.0.1: embedded; swap = overwrite this file (tools/mksetupdat_placeholder.py: layout)


def setup_entries():
    """4.0.1 joypad (opt-in, 'opt' entries: used only when the page's "I have a joypad" box is ticked): SETUP.DAT as the CD / GOG
    ships it (keyboard only, calibration all 0) -> the calibrated one (made with DOSBox timed=false). Any other SETUP.DAT
    matches no entry, so the page leaves it alone."""
    dst = open(os.path.join(ROOT, SETUP_CALIBRATED), 'rb').read()
    assert len(dst) == 105 and struct.unpack_from('<H', dst, 6)[0] != 1, 'SETUP.DAT: 105 bytes, controls != keyboard only'
    assert struct.unpack_from('<H', dst, 92)[0] != 0, 'SETUP.DAT: g_numLoopsJoy1 = 0 (65536 port reads per frame)'
    out = []
    for kind, path, sha in SETUP_FACTORY:
        src = open(os.path.join(ROOT, path), 'rb').read()
        assert hashlib.sha1(src).hexdigest() == sha and len(src) == 105, path
        ops, _ = encode(src, dst)
        assert decode(src, ops) == dst
        out.append({'id': 'SETUP.DAT', 'target': 'SETUP.DAT', 'size': 105, 'md5': hashlib.md5(src).hexdigest(),
                    'out_md5': hashlib.md5(dst).hexdigest(), 'out_size': 105, 'delta': pack(ops), 'z': 1, 'setup': kind, 'opt': 'joypad'})
        print(f'SETUP.DAT ({kind} factory): delta {len(ops)} bytes')
    # the d-pad mapper of GOG's DOSBox 0.74 (joysticktype=fcs polls hats; mapper-SVN.map binds hat 0 to the joystick-1 axes): written when
    # absent (the whole file, 'full') or when it is GOG's own default (a delta); any other mapper is the user's and is left alone
    dflt = open(os.path.join(ROOT, 'orig/setup-factory/mapper-SVN.default.map'), 'rb').read()
    dpad = open(os.path.join(ROOT, 'tools/mapper-SVN.dpad.map'), 'rb').read()
    assert hashlib.sha1(dflt).hexdigest() == 'eef851420cc756b28738f9c7de11f47d9350d597'
    ops, _ = encode(dflt, dpad)
    assert decode(dflt, ops) == dpad
    out.append({'id': 'mapper-SVN.map', 'target': 'mapper-SVN.map', 'size': len(dflt), 'md5': hashlib.md5(dflt).hexdigest(),
                'out_md5': hashlib.md5(dpad).hexdigest(), 'out_size': len(dpad), 'delta': pack(ops), 'z': 1, 'opt': 'joypad-map',
                'full': base64.b64encode(dpad).decode()})
    print(f'mapper-SVN.map: delta {len(ops)} bytes')
    # 4.0.2 keyboard mode (Marco's 2-axis stick, no hat: the calibrated centre left only up / left in a match): the stick axes, the
    # hat and buttons 0-5 bound to the arrow keys and Ctrl (tools/mapper-SVN.keys.map = GOG's default + those binds) and SETUP.DAT
    # keyboard only (GOG's factory file, embedded: from our calibrated one when no .bak holds it); no calibration, any stick / pad
    keys = open(os.path.join(ROOT, 'tools/mapper-SVN.keys.map'), 'rb').read()
    ops, _ = encode(dflt, keys)
    assert decode(dflt, ops) == keys
    out.append({'id': 'mapper-SVN.map', 'target': 'mapper-SVN.map', 'size': len(dflt), 'md5': hashlib.md5(dflt).hexdigest(),
                'out_md5': hashlib.md5(keys).hexdigest(), 'out_size': len(keys), 'delta': pack(ops), 'z': 1, 'opt': 'joypad-keymap',
                'full': base64.b64encode(keys).decode()})
    gog = open(os.path.join(ROOT, dict((k, p) for k, p, _ in SETUP_FACTORY)['GOG']), 'rb').read()
    out.append({'id': 'SETUP.DAT', 'target': 'SETUP.DAT', 'size': 105, 'md5': hashlib.md5(dst).hexdigest(),
                'out_md5': hashlib.md5(gog).hexdigest(), 'out_size': 105, 'opt': 'joypad-kb', 'full': base64.b64encode(gog).decode()})
    print(f'mapper-SVN.map keyboard mode: delta {len(ops)} bytes')
    return out


def omm_sites(entries):
    """4.1 'Original main menu' (Marco, Davide 06/11: patcher only): every entry whose output is an exe of this release gets
    'omm' = the file offset of mainbtn's mb_omm (the byte after mainbtn.OMM_MARK, 0 in the build) and 'omm_md5' = the
    output's md5 with that byte 1. The page sets it when the box is ticked (and back to 0 when not, on a re-run)."""
    import mainbtn
    sites = {}
    for fid, _, patched, target in FILES:
        if not target.endswith('.EXE'):
            continue
        d = open(os.path.join(ROOT, patched), 'rb').read()
        assert d.count(mainbtn.OMM_MARK) == 1, (fid, 'OMM marker', d.count(mainbtn.OMM_MARK))
        at = d.find(mainbtn.OMM_MARK) + len(mainbtn.OMM_MARK)
        assert d[at] == 0, (fid, 'OMM byte set in the build')
        on = bytearray(d)
        on[at] = 1
        sites[hashlib.md5(d).hexdigest()] = (at, hashlib.md5(on).hexdigest())
        print(f'{fid}: Original main menu byte at {at:#x}')
    for e in entries:
        if e['out_md5'] in sites:
            e['omm'], e['omm_md5'] = sites[e['out_md5']]
    assert sum(e.get('omm') is not None for e in entries) >= len(sites)


def build():
    build_swospp()
    entries = []
    for fid, orig, patched, target in FILES:
        src = open(os.path.join(ROOT, orig), 'rb').read() if orig else b''
        dst = open(os.path.join(ROOT, patched), 'rb').read()
        ops, inserted = encode(src, dst)
        assert decode(src, ops) == dst, fid
        e = {'id': fid, 'target': target, 'size': len(src), 'md5': hashlib.md5(src).hexdigest() if orig else None,
             'out_md5': hashlib.md5(dst).hexdigest(), 'out_size': len(dst), 'delta': pack(ops), 'z': 1}
        if not orig:
            e['with'] = 'TEAM.020'                  # new file: produced when the user's TEAM.020 is recognised
        elif os.path.basename(orig).upper() != os.path.basename(target).upper():
            e['src'] = os.path.basename(orig)       # (4.1 41-vandug) made from a file of another name (PITCH1.DAT ->
                                                    # PITCHA.DAT): the folder install reads it too
        entries.append(e)
        print(f'{fid}: {len(dst)} bytes, delta {len(ops)} bytes ({inserted} inserted)')
    entries += upgrades(entries)
    entries += swospp_sources(entries)
    entries += setup_entries()
    omm_sites(entries)
    sc = [e['target'] for e in entries if 'syms' in e['target'].lower() or e['target'].lower().endswith('.json')]
    assert not sc, f'harness sidecars (HOSTTEST_SYMS *.syms.json) in the patcher: {sc}'   # (4.2 AFC mode, MC 11/11:
    bd = os.path.join(ROOT, BUILD or 'c')                    #  CT_SYMS lives beside the release dir, never in it)
    sj = [os.path.relpath(os.path.join(r, f), bd) for r, _, fs in os.walk(bd) for f in fs if f.endswith('.syms.json')]
    assert not sj or not BUILD, f'a release dir with harness sidecars (*.syms.json): {sj}'
    page = open(os.path.join(ROOT, 'tools', 'patcher_template.html'), encoding='utf-8').read()
    page = page.replace('/*PATCHES*/null', json.dumps(entries)).replace('{{VERSION}}', VERSION)
    out = os.path.join(ROOT, 'release', 'swos-9697-mod-patcher.html')
    open(out, 'w', encoding='utf-8').write(page)
    print(f'{out}: {len(page)} bytes')


if __name__ == '__main__':
    _u = root_unlisted()
    assert not _u, f'changed game-folder files no FILES row ships: {_u}'
    build()
