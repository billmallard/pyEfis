#!/bin/sh
# SVSLOWRES1 (AER-9540) follow-up: where the GUI thread's extra time goes
# (perf on the probe's GUI thread, dev beside 0.7) and what the target's
# MSAA costs (target forced to 1 sample). Same bench handling as pi.sh.
# AS RUN on an earlier local revision of this branch (each run's meta.json
# records it), when the target still followed the AI surface's MSAA
# (4x on the Pi) and scale.py had SVSLOWRES_SAMPLES to force 1 sample. The
# final code's target is always single-sample and the switch is gone, so the
# samp1 rows equal the plain scaled rows of pi.sh there.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9540}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
BR=$D/pyEfis; DEV=$D/dev; RUNS=${RUNS:-$D/runs}
PY=$HOME/pyEfis/.venv/bin/python
. $BR/docs/perf/svslowres1/common.sh
if [ -z "${BENCH_LOCK_HELD:-}" ]; then  # all.sh holds it for the batch
  exec 9>/tmp/pyefis-bench.lock
  echo "$(date -Is) waiting for the bench lock"
  flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
fi
echo "$(date -Is) lock held"
bench_up
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 DDB_PATCH=$BR/docs/perf/svslowres1/scale.py"
T="GPUTRACE=1"
P="WARM=30 SECS=40"
matrix() {
cat <<LIST
prof-dev|$P|$DEV|$one
prof-s70|$P|$BR|$one SVSLOWRES_SCALE=0.7
prof-s70-calls|$P|$BR|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_EXP=calls
s70-nocomp-r1|$T|$BR|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_EXP=nocomp
s70-calls-r1|$T|$BR|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_EXP=calls
s70-samp1-r1|$T|$BR|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_SAMPLES=1
s85-samp1-r1|$T|$BR|$one SVSLOWRES_SCALE=0.85 SVSLOWRES_SAMPLES=1
s70-samp1-r2|$T|$BR|$one SVSLOWRES_SCALE=0.7 SVSLOWRES_SAMPLES=1
s85-samp1-r2|$T|$BR|$one SVSLOWRES_SCALE=0.85 SVSLOWRES_SAMPLES=1
LIST
}
prof() {  # perf on the probe's GUI (main) thread, 20 s inside the measured window
  sleep 45
  pid=$(pgrep -f "dual_display_bench.py probe" | head -1)
  sudo -n perf record -q -F 499 -g -t "$pid" -o "$1/perf.data" -- sleep 20 > "$1/perf.log" 2>&1
  sudo -n perf report -i "$1/perf.data" --stdio --no-children --sort dso > "$1/perf-dso.txt" 2>/dev/null
  sudo -n perf report -i "$1/perf.data" --stdio --no-children --sort dso,sym -g none \
    --percent-limit 0.3 > "$1/perf-sym.txt" 2>/dev/null
  sudo -n rm -f "$1/perf.data"
}
matrix | while IFS='|' read -r label renv repo penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  d=$RUNS/pi5-$label; rm -rf "$d"; mkdir -p "$d"
  echo "$(date -Is) start $label $(vcgencmd get_throttled) $(vcgencmd measure_temp)"
  case $label in prof-*) prof "$d" & ;; esac
  # shellcheck disable=SC2086
  env $renv REPO=$repo EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9540\"}" \
    sh $repo/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) $(grep -h 'SVSLOWRES1' $d/journal1.txt | sort -u | head -5 | tr '\n' ' ') gpu=$(cat $d/gputrace.log 2>/dev/null)"
  sleep 5
done
bench_down
echo "$(date -Is) ALLDONE"
