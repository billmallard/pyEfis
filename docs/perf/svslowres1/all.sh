#!/bin/sh
# SVSLOWRES1 (AER-9540): eq.sh, exp.sh and looks.sh under one hold of the
# bench lock, so the batch queues once behind other runs.
# AS RUN on an earlier local revision of this branch (see exp.sh).
set -u
D=${D:-/data/bench-scratch/aer9540}
H=$D/pyEfis/docs/perf/svslowres1
exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
export BENCH_LOCK_HELD=1 D
PY=$HOME/pyEfis/.venv/bin/python ENVV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)" \
  sh $H/eq.sh > $D/eq.log 2>&1
sh $H/exp.sh > $D/exp.log 2>&1
sh $H/looks.sh > $D/looks.log 2>&1
echo "$(date -Is) ALLDONE"
