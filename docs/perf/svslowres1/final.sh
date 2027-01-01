#!/bin/sh
# SVSLOWRES1 (AER-9540): the final code on the Pi under one hold of the
# bench lock: eq.sh (render equality), pi.sh (the matrix, timing) and
# looks.sh (the scaled looks; dev and default were grabbed earlier).
set -u
D=${D:-/data/bench-scratch/aer9540}
H=$D/pyEfis/docs/perf/svslowres1
exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
export BENCH_LOCK_HELD=1 D RUNS=$D/runs-final EQ_OUT=$D/eq-final
PY=$HOME/pyEfis/.venv/bin/python ENVV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)" \
  sh $H/eq.sh > $D/eq-final.log 2>&1
sh $H/pi.sh > $D/pi-final.log 2>&1
LOOK_BASE= LOOK_SCALES="85 70 50" sh $H/looks.sh > $D/looks-final.log 2>&1
echo "$(date -Is) ALLDONE"
