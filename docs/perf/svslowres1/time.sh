#!/bin/sh
# SVSLOWRES1 (AER-9540) follow-up: the SVS draw's GUI-thread time by part
# (scale.py SVSLOWRES_TIME) at full scale, 0.7, and 0.7 calls-only.
# AS RUN on the same earlier revision as exp.sh. pi.sh's time-* rows repeat the timing
# on the final code.
set -u
D=${D:-/data/bench-scratch/aer9540}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
BR=$D/pyEfis; DEV=$D/dev; RUNS=${RUNS:-$D/runs}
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
P="WARM=30 SECS=40"
for row in "time-s100|$one" "time-s70|$one SVSLOWRES_SCALE=0.7" "time-s70-calls|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_EXP=calls" "time-s70-samp1|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_SAMPLES=1"; do
  label=${row%%|*}; penv=${row#*|}
  d=$RUNS/pi5-$label; rm -rf "$d"; mkdir -p "$d"
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $P REPO=$BR EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9540\"}" \
    sh $BR/tools/dual_display_bench.sh "$d" "pi5-$label" -- $penv
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  grep -h "SVSLOWRES1 time" $d/journal1.txt | tail -3
  sleep 5
done
bench_down
echo "$(date -Is) ALLDONE"
