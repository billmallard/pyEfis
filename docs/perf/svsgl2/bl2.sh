#!/bin/sh
# SVSGL2 (AER-8983): Beelink DSP3j one-display retry, dev, fix, dev, fix, on an idle sim bench.
# Bench mode and restore from DSP3j (docs/perf/dsp3j/). Holds the bench lock.
D=$HOME/bench-scratch/aer8983
A=$HOME/bench-scratch/aer8845
PY=$HOME/pyefis-venv/bin/python
idle() { curl -s -m 10 http://10.110.10.167:8770/health | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('queue') and not j.get('xplane_running') else 1)"; }
exec 9>/tmp/pyefis-bench.lock
flock -w 900 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
[ -s $HOME/.bench-session ] && { echo "HOLD PRESENT:"; cat $HOME/.bench-session; exit 9; }
idle || { echo "SIM BENCH BUSY"; exit 10; }
cat $HOME/.bench-claim
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
for n in dev fix; do echo "$n $(git -C $D/$n rev-parse --short HEAD)"; done
printf 'AER-8983 SVSGL2 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on, until 2026-12-26T14:00Z. Restore: sh ~/bench-scratch/aer8983/bl-down.sh\n' > $HOME/.bench-session
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit $A/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
systemctl --user is-active ddb-x
sh $A/bl_force.sh > $D/force2.log 2>&1; tail -3 $D/force2.log
run() {  # run <label> <tree>
  label=$1 tree=$2
  export REPO=$D/$tree PY SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
  export EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-8983\", \"attempt\": 2}"
  d=$D/runs2/beelink-$label; rm -rf "$d"
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label ($tree $(git -C $REPO rev-parse --short HEAD))"
  sh $REPO/tools/dual_display_bench.sh "$d" "beelink-$label" -- DDB_CONFIG=$A/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-2
  idle || echo "WARNING: sim bench not idle at end of $label"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) / $(grep -E '^probe 1: (active|failed)' $d/run.log)"
}
run dev-r1 dev
run fix-r1 fix
run dev-r2 dev
run fix-r2 fix
sh $D/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
cat $HOME/.bench-claim
echo "$(date -Is) ALLDONE"
