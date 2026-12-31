#!/bin/sh
# SVSLOWRES1 (AER-9540): Mesa's V3D_DEBUG=perf on dev and on 0.7, to name
# any driver-side flush or stall the scaled path adds on the GUI thread.
set -u
D=${D:-/data/bench-scratch/aer9540}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
BR=$D/pyEfis; DEV=$D/dev; RUNS=${RUNS:-$D/runs-perfdbg}
PY=$HOME/pyEfis/.venv/bin/python
. $BR/docs/perf/svslowres1/common.sh
if [ -z "${BENCH_LOCK_HELD:-}" ]; then
  exec 9>/tmp/pyefis-bench.lock
  echo "$(date -Is) waiting for the bench lock"
  flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
fi
echo "$(date -Is) lock held"
bench_up
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 DDB_PATCH=$BR/docs/perf/svslowres1/scale.py V3D_DEBUG=perf"
for row in "dbg-dev|$DEV|$one" "dbg-s70|$BR|$one SVSLOWRES_SCALE=0.7"; do
  label=${row%%|*}; rest=${row#*|}; repo=${rest%%|*}; penv=${rest#*|}
  d=$RUNS/pi5-$label; rm -rf "$d"; mkdir -p "$d"
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env WARM=20 SECS=30 REPO=$repo EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9540\"}" \
    sh $repo/tools/dual_display_bench.sh "$d" "pi5-$label" -- $penv
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  grep -h -i "v3d\|flush\|stall\|block" $d/journal1.txt | sed 's/[0-9]\+/N/g' | sort | uniq -c | sort -rn | head -12
done
bench_down
echo "$(date -Is) ALLDONE"
