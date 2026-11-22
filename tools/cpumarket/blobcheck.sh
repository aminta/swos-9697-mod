#!/bin/sh
# market-check through MARKET.BIN (MC 13/11 option B, condition 6): the engine's `make market-check` runs, every
# one with sm_run_blob.sh (the blob loaded by the exe's own loader in Unicorn) as the runner: the same goldens, exact.
# sh tools/cpumarket/blobcheck.sh [SCE_DIR [OUT]]   (~3x 2.5 min + the pidmap / undo runs)
set -u
here=$(cd "$(dirname "$0")" && pwd)
sce=${1:-$HOME/sce-wt/market-abi8}   # (the vendored header's ABI 8; ~/sce-wt/market is ABI 9)
out=${2:-${TMPDIR:-/tmp}/blobcheck.$$}
run=$here/sm_run_blob.sh
export SCE_DIR=$sce
cd "$sce"
s=tests/market/sample
x="sh tests/market/expect.sh"          # (MC 15/11: every result line must appear; a missing one or a failing run = FAIL)
w="$s/world.smw $s/tables-calm-s1.smt calm 1 /dev/null /dev/null 1"
fail=0
ok=0
chk() { if "$@"; then ok=$((ok + 1)); else fail=$((fail + 1)); fi; }
chk $x --selftest
chk env SM_RUN_FULLTEST=1 $x 'market:' 'blob market:' sh tests/market/check.sh "$run" $s "$out/market"
chk env SM_RUN_PIDMAP=$s/PIDMAP.W5:$s/PIDMAP-v2.W5 $x 'sm_run: pidmap' 'blob market pidmap' "$run" $w
chk env SM_RUN_SMW_TEST=1 $x 'market smw stream' 'blob market smw stream' "$run" $w
chk env SM_RUN_UNDO_TEST=1 $x 'sm_run: undo test' 'blob market undo test' "$run" $w
chk env SM_RUN_PLAIN=1 $x 'market:' 'blob market (plain):' sh tests/market/check.sh "$run" $s "$out/market-plain"
chk env SM_RUN_FULLTEST=1 SM_RUN_BUDGET=1 $x 'market:' 'blob market (slices of 1):' sh tests/market/check.sh "$run" $s "$out/market-b1"
chk env SM_RUN_BUDGET=7 SM_RUN_LG_BUDGET=50 $x 'market:' 'blob market (slices of 7, legs of 50):' sh tests/market/check.sh "$run" $s "$out/market-b7"
chk env SM_RUN_PLAIN=1 SM_RUN_BUDGET=13 $x 'market:' 'blob market (plain, slices of 13):' sh tests/market/check.sh "$run" $s "$out/market-p13"
echo "blobcheck: $ok / $((ok + fail)) lines ok$( [ $fail -gt 0 ] && echo ", $fail FAILED")"
[ $fail -eq 0 ]
