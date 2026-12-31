#!/bin/sh
# SVSLOWRES1 (AER-9540): the look at each scale on the live Pi output (4x
# MSAA, the served 1920x1200 screen), parked where terrain fills the AI:
# heading 270 along the Santa Ynez ridge, and toward the San Miguel peaks
# west of Telluride. grim grabs HDMI-A-2 three times per run. Same bench
# handling as pi.sh.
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
RIDGE="FEED_ORIGIN=34.4700,-119.5500,4800"
PEAKS="FEED_ORIGIN=37.9300,-107.7600,13500"
K="GPUTRACE=0 FEED_KEYS=parked WARM=40 SECS=20"
matrix() {
for pose in ridge peaks; do
  [ $pose = ridge ] && o=$RIDGE || o=$PEAKS
  [ -n "${LOOK_BASE-1}" ] && echo "look-$pose-dev|$K $o|$DEV|$one"
  [ -n "${LOOK_BASE-1}" ] && echo "look-$pose-s100|$K $o|$BR|$one"
  for s in ${LOOK_SCALES-85 70 50}; do echo "look-$pose-s$s|$K $o|$BR|$one SVSLOWRES_SCALE=0.$s"; done
  for s in ${LOOK_SAMP1-}; do echo "look-$pose-s$s-samp1|$K $o|$BR|$one SVSLOWRES_SCALE=0.$s SVSLOWRES_SAMPLES=1"; done
done
}
grabs() {
  sleep 50
  i=0; while [ $i -lt 3 ]; do i=$((i+1)); grim -o HDMI-A-2 "$1/grab$i.png"; sleep 3; done
}
matrix | while IFS='|' read -r label renv repo penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  d=$RUNS/pi5-$label; rm -rf "$d"; mkdir -p "$d"
  echo "$(date -Is) start $label $(vcgencmd get_throttled) $(vcgencmd measure_temp)"
  grabs "$d" &
  # shellcheck disable=SC2086
  env $renv REPO=$repo EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9540\"}" \
    sh $repo/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) $(grep -h 'SVSLOWRES1' $d/journal1.txt | sort -u | head -4 | tr '\n' ' ')"
  sleep 5
done
bench_down
echo "$(date -Is) ALLDONE"
