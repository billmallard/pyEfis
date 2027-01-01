#!/bin/sh
# SVSLOWRES1 (AER-9540): does the default (1.0) cost the GUI thread anything?
# dev and the branch's default, interleaved ABBA three times, untraced, with
# a cool-down before each run so the soft temperature limit does not pick a
# side, and the SVS draw timed on both (scale.py SVSLOWRES_TIME).
set -u
D=${D:-/data/bench-scratch/aer9540}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
BR=$D/pyEfis; DEV=$D/dev; RUNS=${RUNS:-$D/runs-abba}
PY=$HOME/pyEfis/.venv/bin/python
. $BR/docs/perf/svslowres1/common.sh
if [ -z "${BENCH_LOCK_HELD:-}" ]; then
  exec 9>/tmp/pyefis-bench.lock
  echo "$(date -Is) waiting for the bench lock"
  flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
fi
echo "$(date -Is) lock held"
bench_up
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 DDB_PATCH=$BR/docs/perf/svslowres1/scale.py SVSLOWRES_TIME=1"
n=0
for side in dev br br dev dev br br dev dev br br dev; do
  n=$((n+1))
  [ $side = dev ] && repo=$DEV || repo=$BR
  label=abba-$side-$n
  d=$RUNS/pi5-$label; rm -rf "$d"; mkdir -p "$d"
  while [ "$(vcgencmd measure_temp | tr -dc '0-9.' | cut -d. -f1)" -gt 70 ]; do sleep 10; done
  echo "$(date -Is) start $label $(vcgencmd get_throttled) $(vcgencmd measure_temp)"
  # shellcheck disable=SC2086
  env WARM=30 SECS=60 REPO=$repo EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9540\"}" \
    sh $repo/tools/dual_display_bench.sh "$d" "pi5-abba-$side" -- $one
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) $(grep -h 'SVSLOWRES1 time' $d/journal1.txt | tail -1 | grep -o 'draw=[0-9.]*')"
done
bench_down
echo "$(date -Is) ALLDONE"
