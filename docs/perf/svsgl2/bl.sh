#!/bin/sh
# SVSGL2 (AER-8983): Beelink captures (dev vs fix) + DSP3j one-display run, dev and fix.
# Bench mode and restore from DSP3j's bl_up/bl_force/bl_down (docs/perf/dsp3j/). Holds the bench lock.
D=$HOME/bench-scratch/aer8983
A=$HOME/bench-scratch/aer8845
M=/data/makerplane-data
PY=$HOME/pyefis-venv/bin/python
exec 9>/tmp/pyefis-bench.lock
flock -w 900 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
[ -f $HOME/.bench-session ] && { echo "HOLD PRESENT:"; cat $HOME/.bench-session; exit 9; }
cat $HOME/.bench-claim
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
mkdir -p $D; cd $D
for v in dev:11523f04 fix:43cc72d2; do
  n=${v%%:*}; sha=${v#*:}
  [ -d $n ] || git clone -q --reference $HOME/src/pyEfis https://github.com/billmallard/pyEfis.git $n
  git -C $n fetch -q origin dev aer-8983/svsgl2-orphan-overlay-vbos
  git -C $n checkout -q --detach $sha; echo "$n $(git -C $n rev-parse --short HEAD)"
done
df -h / | tail -1

printf 'AER-8983 SVSGL2 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on, until 2026-12-26T12:00Z. Restore: sh ~/bench-scratch/aer8983/bl-down.sh\n' > $HOME/.bench-session
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit $A/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
systemctl --user is-active ddb-x
sh $A/bl_force.sh

# captures
export DISPLAY=:0 QT_QPA_PLATFORM=xcb
cat > $D/capwrap.py <<'PY'
import os, runpy, sys
pin = os.environ.get("PIN_FLASH")
if pin:
    from pyefis.instruments.ai import svs_traffic
    svs_traffic.flash_on = (lambda now: True) if pin == "on" else (lambda now: False)
sys.argv = ["tools/svs_capture.py"] + sys.argv[1:]
runpy.run_path("tools/svs_capture.py", run_name="__main__")
PY
rm -rf $D/cap; mkdir -p $D/cap
for var in plain tfc-on tfc-off; do
  case $var in plain) extra=""; pin="";; tfc-on) extra="--traffic svs"; pin=on;; tfc-off) extra="--traffic svs"; pin=off;; esac
  for run in dev-a fix-a dev-b fix-b; do
    tree=${run%-*}; cd $D/$tree
    PIN_FLASH=$pin PYTHONPATH=$D/$tree/src $PY $D/capwrap.py --offscreen \
      --lat 34.4275 --lon -119.8546 --alt 500 --heading 87 --range 8 \
      --tiles $M/terrain/tiles --water $M/water/current/water.sqlite \
      --nasr $M/navdata/current/airports.sqlite --dof $M/obstacles/current/obstacles.sqlite \
      --highways $M/highways/current/highways.sqlite $extra \
      --out $D/cap/$var-$run.png > $D/cap/$var-$run.log 2>&1
    echo "$var $run rc=$? $(sha256sum $D/cap/$var-$run.png | cut -c1-16)"
  done
done

run() {  # run <label> <tree>
  label=$1 tree=$2
  export REPO=$D/$tree PY SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
  export EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-8983\"}"
  d=$D/runs/beelink-$label; rm -rf "$d"
  echo "$(date -Is) start $label ($tree $(git -C $REPO rev-parse --short HEAD))"
  sh $REPO/tools/dual_display_bench.sh "$d" "beelink-$label" -- DDB_CONFIG=$A/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-2
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
}
run dev-r1 dev
run fix-r1 fix

sh $D/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
cat $HOME/.bench-claim
echo "$(date -Is) ALLDONE"
