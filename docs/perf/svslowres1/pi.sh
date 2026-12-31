#!/bin/sh
# SVSLOWRES1 (AER-9540): the SVS terrain at reduced resolution, measured on
# the Pi 5 beside dev. GPUSPLIT1's method (docs/perf/gpusplit1: FRAME1's
# feed, DSP3j's 1920x1200 config, the V3D job trace) with dev and this branch
# side by side and the scale set through the renderer's config (scale.py,
# DDB_PATCH). Takes the bench lock for all of it, stops pyefis.service, adds
# the DDB labwc window rules, and removes them and restarts the service at
# the end. The 4x-target runs of the first matrix (superseded) used this
# script at an earlier revision; see README.md.
#
#   printf 'cd %s; sh pyEfis/docs/perf/svslowres1/pi.sh [label-regex] > pi.log 2>&1\n' "$D" > $D/go.sh
#   setsid nohup sh $D/go.sh > /dev/null 2>&1 < /dev/null &
#   sh pi.sh down      # the restore alone
#
# D holds pyEfis/ (this branch) and dev/ (pyEfis dev) and writes runs/.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9540}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
BR=$D/pyEfis
DEV=$D/dev
RUNS=${RUNS:-$D/runs}
PY=$HOME/pyEfis/.venv/bin/python
. $BR/docs/perf/svslowres1/common.sh

if [ -z "${BENCH_LOCK_HELD:-}" ]; then  # final.sh holds it for the batch
  exec 9>/tmp/pyefis-bench.lock
  echo "$(date -Is) waiting for the bench lock"
  flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
fi
echo "$(date -Is) lock held"
if [ "$filter" = down ]; then down; exit 0; fi
bench_up
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 DDB_PATCH=$BR/docs/perf/svslowres1/scale.py"
T="GPUTRACE=1"
K="GPUTRACE=1 FEED_KEYS=parked WARM=40 SECS=20"
S="GPUTRACE=1 WARM=25 SECS=10"
P="WARM=30 SECS=40"
# label | runner env | checkout | probe env
matrix() {
cat <<LIST
smoke-dev|$S|$DEV|$one
smoke-s100|$S|$BR|$one
smoke-s70|$S|$BR|$one SVSLOWRES_SCALE=0.7
dev-r1|$T|$DEV|$one
s100-r1|$T|$BR|$one
s85-r1|$T|$BR|$one SVSLOWRES_SCALE=0.85
s70-r1|$T|$BR|$one SVSLOWRES_SCALE=0.7
s50-r1|$T|$BR|$one SVSLOWRES_SCALE=0.5
dev-r2|$T|$DEV|$one
s100-r2|$T|$BR|$one
s85-r2|$T|$BR|$one SVSLOWRES_SCALE=0.85
s70-r2|$T|$BR|$one SVSLOWRES_SCALE=0.7
s50-r2|$T|$BR|$one SVSLOWRES_SCALE=0.5
notrace-dev-r1||$DEV|$one
notrace-s70-r1||$BR|$one SVSLOWRES_SCALE=0.7
time-s100|$P|$BR|$one SVSLOWRES_TIME=1
time-s70|$P|$BR|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_TIME=1
LIST
}
rm -f $D/smoke-failed
matrix | while IFS='|' read -r label renv repo penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  case $label in smoke-*) ;; *) [ -f $D/smoke-failed ] && { echo "$(date -Is) SMOKE FAILED, matrix skipped"; break; } ;; esac
  d=$RUNS/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label $(vcgencmd get_throttled) $(vcgencmd measure_temp)"
  # shellcheck disable=SC2086
  env $renv REPO=$repo EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9540\"}" \
    sh $repo/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) $(grep -h 'SVSLOWRES1' $d/journal1.txt | grep -v ' time ' | sort -u | head -4 | tr '\n' ' ') gpu=$(cat $d/gputrace.log 2>/dev/null)"
  grep -h "SVSLOWRES1 time" $d/journal1.txt | tail -2
  case $label in smoke-*)
    if ! tail -1 $d/run.log | grep -q "RESULT ok" || grep -q Traceback $d/journal1.txt || { [ -n "$renv" ] && [ ! -s $d/gputrace.txt.json ]; }; then
      echo "SMOKE FAIL $label"; grep -h -A12 Traceback $d/journal1.txt | head -40; touch $D/smoke-failed
    fi
    case $label in smoke-s70) grep -q "SVSLOWRES1 target .* ok=True" $d/journal1.txt \
      || { echo "SMOKE FAIL $label: no scaled target"; touch $D/smoke-failed; } ;; esac ;;
  esac
  sleep 5
done

bench_down
echo "$(date -Is) ALLDONE"
