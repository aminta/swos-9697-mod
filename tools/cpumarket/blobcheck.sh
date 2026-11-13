#!/bin/sh
# market-check through MARKET.BIN (MC 13/11 option B, condition 6): the engine's `make market-check` runs, every
# one with sm_run_blob.sh (the blob loaded by the exe's own loader in Unicorn) as the runner: the same goldens, exact.
# sh tools/cpumarket/blobcheck.sh [SCE_DIR [OUT]]   (~3x 2.5 min + the pidmap / undo runs)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
sce=${1:-$HOME/sce-wt/market}
out=${2:-${TMPDIR:-/tmp}/blobcheck.$$}
run=$here/sm_run_blob.sh
export SCE_DIR=$sce
cd "$sce"
s=tests/market/sample
SM_RUN_FULLTEST=1 sh tests/market/check.sh "$run" $s "$out/market" | tail -1 | sed 's/^market:/blob market:/'
SM_RUN_PIDMAP=$s/PIDMAP.W5:$s/PIDMAP-v2.W5 "$run" $s/world.smw $s/tables-calm-s1.smt calm 1 /dev/null /dev/null 1 2>&1 | grep '^sm_run: pidmap' | sed 's/^sm_run: /blob market /'
SM_RUN_SMW_TEST=1 "$run" $s/world.smw $s/tables-calm-s1.smt calm 1 /dev/null /dev/null 1 2>&1 | grep '^market smw stream' | sed 's/^market /blob market /'
SM_RUN_UNDO_TEST=1 "$run" $s/world.smw $s/tables-calm-s1.smt calm 1 /dev/null /dev/null 1 2>&1 | grep '^sm_run: undo test' | sed 's/^sm_run: /blob market /'
SM_RUN_PLAIN=1 sh tests/market/check.sh "$run" $s "$out/market-plain" | tail -1 | sed 's/^market:/blob market (plain):/'
SM_RUN_FULLTEST=1 SM_RUN_BUDGET=1 sh tests/market/check.sh "$run" $s "$out/market-b1" | tail -1 | sed 's/^market:/blob market (slices of 1):/'
SM_RUN_BUDGET=7 SM_RUN_LG_BUDGET=50 sh tests/market/check.sh "$run" $s "$out/market-b7" | tail -1 | sed 's/^market:/blob market (slices of 7, legs of 50):/'
SM_RUN_PLAIN=1 SM_RUN_BUDGET=13 sh tests/market/check.sh "$run" $s "$out/market-p13" | tail -1 | sed 's/^market:/blob market (plain, slices of 13):/'
