#!/bin/zsh
# tools/hosttest/mkpidprobe43.sh: c/PIDPROBE43, the market host tests' W5 DATA (test_mktbin W5DATA, test_pidmap DATA):
# the release recipe (mkfixtures.sh step 1) of this checkout on world5tm-403c19, HOSTTEST_SYMS=1 (TMW5 + XP5)
set -eu
cd "$(git rev-parse --show-toplevel)"
export PATH=/opt/homebrew/bin:$PATH
M=$HOME/swos-mod; C=$M/c; W=$M/internal/world2526/world5tm-403c19
EU=$(ls -d packs/europe-1984-85/*/ | sed 's|/$||' | sed "s|^|$PWD/|" | paste -sd, -)
export SEASON_PACKS="ddr-1988-89,italia-1947-48,world-cup-1934,$EU,$(grep ' file ' $W.txt | awk -v w=$W '{print w"/"tolower($1)}' | paste -sd, -)"
CLR=($(python3 -c "import sys; sys.path.insert(0, 'tools'); import modver; print(' '.join(getattr(modver, 'BUILD_SWITCHES', modver.TEST_VARS)))") ${(k)parameters[(I)*_FORCE*]})
for v in $CLR; do unset $v; done
export HOSTTEST_SYMS=1
T=$C/PIDPROBE43
rm -rf $T; mkdir -p $T/SWOS/DATA
rsync -a --exclude DATA --exclude ITALIAN.EXE --exclude ENGLISH.EXE --exclude FRENCH.EXE --exclude GERMAN.EXE $C/REL40rc2/SWOS/ $T/SWOS/
cp -p orig/DATA/* $T/SWOS/DATA/
python3 $M/internal/release-tools/bfull.py orig/ITALIAN.EXE $T/SWOS/ITALIAN.EXE it $T/SWOS/DATA > $T/build-it.log 2>&1 || { tail -20 $T/build-it.log; exit 1; }
echo "$(git rev-parse --short HEAD), data ${W:t}, HOSTTEST_SYMS=1 (tools/hosttest/mkpidprobe43.sh $(date +%F))" >> $T/build-it.log
ls $T/SWOS/DATA | grep -c '^TMW5'; ls $T/SWOS/DATA | grep '^XP5'
