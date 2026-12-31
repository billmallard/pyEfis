#!/bin/sh
# SVSLOWRES1 (AER-9540): time.sh, then single-sample looks (looks2.sh), under
# one hold of the bench lock.
# AS RUN on the same earlier revision as exp.sh (time.sh, and looks.sh as looks2.sh with LOOK_SAMP1).
set -u
D=${D:-/data/bench-scratch/aer9540}
H=$D/pyEfis/docs/perf/svslowres1
exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
export BENCH_LOCK_HELD=1 D
sh $H/time.sh > $D/time.log 2>&1
LOOK_BASE= LOOK_SCALES= LOOK_SAMP1="85 70" sh $H/looks.sh > $D/looks2.log 2>&1
echo "$(date -Is) ALLDONE"
