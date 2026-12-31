#!/bin/sh
# SVSLOWRES1 (AER-9540): abba.sh then perfdbg.sh under one hold of the lock.
set -u
D=${D:-/data/bench-scratch/aer9540}
H=$D/pyEfis/docs/perf/svslowres1
exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
export BENCH_LOCK_HELD=1 D
sh $H/abba.sh > $D/abba.log 2>&1
sh $H/perfdbg.sh > $D/perfdbg.log 2>&1
echo "$(date -Is) ALLDONE"
