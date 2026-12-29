#!/bin/sh
# MAPPAINT2 (AER-9374, pyEfis#1094): FRAME1's one-display run on the Beelink,
# per tree, in FRAME1's bench mode (pyefis.service stopped, a transient X on
# :0, HDMI-2 forced on at 1920x1200). Holds the bench lock; refuses a hold or
# a busy sim bench, and restores everything at the end (FRAME1's bl-down.sh).
#
#   setsid nohup sh bl.sh "<label>=<tree> ..." [extra probe env] > bl.log 2>&1 < /dev/null &
#
# Labels, trees and GRABS as in pi.sh.
set -u
runs=$1; shift
D=${D:-$HOME/bench-scratch/aer9374}
A=$HOME/bench-scratch/aer8845          # DSP3j's xhold.sh, bl_force.sh and cfg/
PY=$HOME/pyefis-venv/bin/python
# Idle: no flight, X-Plane off, and no flight queued that may start: a queued
# flight blocked until the flying window counts as idle until 21:00 Central,
# two hours before that window opens.
idle() { curl -s -m 10 http://10.110.10.167:8770/health | TZ=America/Chicago python3 -c "
import json, sys, time
j = json.load(sys.stdin)
q = j.get('queue') or []
waiting = all('flying window' in str(i.get('blocked') or '') for i in q) and time.localtime().tm_hour < 21
sys.exit(0 if j.get('flying') is None and not j.get('xplane_running') and (not q or waiting) else 1)"; }
exec 9>/tmp/pyefis-bench.lock
flock -w ${LOCK_WAIT:-900} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
[ -s $HOME/.bench-session ] && { echo "HOLD PRESENT:"; cat $HOME/.bench-session; exit 9; }
idle || { echo "SIM BENCH BUSY"; exit 10; }
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9374 MAPPAINT2 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restore: sh %s/base/docs/perf/frame1/bl-down.sh\n' "$D" > $HOME/.bench-session
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit $A/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
systemctl --user is-active ddb-x
sh $A/bl_force.sh > $D/force.log 2>&1; tail -3 $D/force.log
export PY SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
one="DDB_CONFIG=$A/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-2"
for run in $runs; do
  label=${run%%=*} tree=${run#*=}
  d=$D/runs/beelink-$label
  case $label in
    lay*) penv="$one DDB_ATTRIB=1 DDB_MAP_LAYERS=1" ;;
    att*) penv="$one DDB_ATTRIB=1" ;;
    why*) penv="$one DDB_PATCH=$D/why_patch.py MP2_WHY_OUT=$d/why.json" ;;
    *) penv="$one" ;;
  esac
  rm -rf "$d"
  export REPO=$D/$tree
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label tree $tree rev $(git -C $REPO rev-parse --short HEAD)"
  # shellcheck disable=SC2086
  env EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9374\", \"tree\": \"$tree\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "beelink-$label" -- $penv "$@"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
mkdir -p $D/grabs
for tree in ${GRABS:-}; do
  for mode in fresh hold; do
    o=$D/grabs/$tree-$mode; rm -rf "$o"
    if [ $mode = fresh ]; then extra="--at 0,5,12.5,20,40"; else extra="--at 0,2,4,6,8 --seq --hold"; fi
    # shellcheck disable=SC2086
    QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$tree/src timeout 600 "$PY" $D/$tree/docs/perf/mappaint2/mapbench.py \
      --data /data/makerplane-data --grab "$o" $extra > "$o.log" 2>&1
    echo "$(date -Is) grabs $tree $mode: $(tail -c 300 "$o.log")"
  done
done
sh $D/base/docs/perf/frame1/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
