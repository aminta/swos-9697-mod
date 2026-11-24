#!/bin/sh
# sm_run through MARKET.BIN in Unicorn (sm_run_blob.py), with sm_run's command line: the engine's check.sh runs it as
# its SM_RUN. sh tests/market/check.sh /path/to/sm_run_blob.sh tests/market/sample OUT  (from the engine checkout)
here=$(cd "$(dirname "$0")" && pwd)
py=${HOSTTEST_PY:-$here/../../internal/hosttest/.venv/bin/python}
[ -x "$py" ] || py=$HOME/swos-mod/internal/hosttest/.venv/bin/python
exec "$py" "$here/sm_run_blob.py" "$@"
