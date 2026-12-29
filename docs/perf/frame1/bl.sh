#!/bin/sh
# FRAME1 (AER-9297, pyEfis#1077): the same matrix on the Beelink, DSP3j's bench
# mode (pyefis.service stopped, a transient X on :0, HDMI-2 forced on at
# 1920x1200 for the main window, the second on HDMI-1). Holds the bench lock;
# refuses a hold or a busy sim bench, and restores everything at the end.
#
#   setsid nohup sh bl.sh [label-regex] > bl.log 2>&1 < /dev/null &
set -u
filter=${1:-.}
D=$HOME/bench-scratch/aer9297
A=$HOME/bench-scratch/aer8845          # DSP3j's xhold.sh, bl_force.sh and cfg/
PY=$HOME/pyefis-venv/bin/python
idle() { curl -s -m 10 http://10.110.10.167:8770/health | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('queue') and not j.get('xplane_running') else 1)"; }
exec 9>/tmp/pyefis-bench.lock
flock -w 900 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
[ -s $HOME/.bench-session ] && { echo "HOLD PRESENT:"; cat $HOME/.bench-session; exit 9; }
idle || { echo "SIM BENCH BUSY"; exit 10; }
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9297 FRAME1 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restore: sh %s/pyEfis/docs/perf/frame1/bl-down.sh\n' "$D" > $HOME/.bench-session
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit $A/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
systemctl --user is-active ddb-x
sh $A/bl_force.sh > $D/force.log 2>&1; tail -3 $D/force.log
export REPO=$D/pyEfis PY SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
one="DDB_CONFIG=$A/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-2"
two() { echo "$one DDB_SECOND=$1 DDB_SECOND_OUTPUT=HDMI-1 DDB_SECOND_GEOM=1920x1080"; }
A1="DDB_ATTRIB=1"
matrix() {
cat <<LIST
1win-r1||$one
attrib-1win-r1||$one $A1
six-r1|CONTENT=SIXPACK|$(two SIXPACK)
attrib-six-r1|CONTENT=SIXPACK|$(two SIXPACK) $A1
drv-1win||$one $A1 INTEL_DEBUG=perf
1win-r2||$one
attrib-1win-r2||$one $A1
six-r2|CONTENT=SIXPACK|$(two SIXPACK)
attrib-six-r2|CONTENT=SIXPACK|$(two SIXPACK) $A1
LIST
}
echo "rev $(git -C $REPO rev-parse --short HEAD)"
matrix | grep -E "^($filter)" | while IFS='|' read -r label renv penv; do
  d=$D/runs/beelink-$label
  rm -rf "$d"
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9297\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "beelink-${label%-r[0-9]}" -- $penv
  idle || echo "WARNING: sim bench not idle at end of $label"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
sh $REPO/docs/perf/frame1/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
