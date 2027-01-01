#!/bin/sh
# GLFIN1 (AER-9375, pyEfis#1093): the Beelink before/after, FRAME1's bench mode
# (docs/perf/frame1/bl.sh: pyefis.service stopped, a transient X on :0, HDMI-2
# forced on at 1920x1200, the second display on HDMI-1). The Beelink's Intel
# GL_VENDOR already takes Qt's glFlush and main()'s V3D switch does nothing
# there, so this shows the change costs nothing. Waits for an idle sim bench
# and no hold, takes the lock, and restores the kiosk at the end.
#
#   printf 'cd %s; sh bl.sh [label-regex] > bl.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
set -u
filter=${1:-.}
D=$HOME/bench-scratch/aer9375
DEV=$D/dev FIX=$D/fix
A=$D/a                                 # xhold.sh and cfg/, made below
PY=$HOME/pyefis-venv/bin/python
idle() { curl -s -m 10 http://10.110.10.167:8770/health | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('queue') and not j.get('xplane_running') else 1)"; }
free() { [ ! -s $HOME/.bench-session ] && idle; }
end=$(( $(date +%s) + ${WAIT_SECS:-21600} ))
exec 9>/tmp/pyefis-bench.lock
while :; do
  if free && flock -w 60 9; then
    free && break
    flock -u 9
  fi
  [ $(date +%s) -lt $end ] || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  sleep 120
done
echo "$(date -Is) lock held, sim bench idle"
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9375 GLFIN1 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restore: sh %s/docs/perf/frame1/bl-down.sh\n' "$FIX" > $HOME/.bench-session
# DSP3j's config variants over the committed base tree, as FRAME2 builds them
# (tools/frame2_bench.sh), and a transient X that runs nothing.
rm -rf $A; mkdir -p $A/base
tar xzf $FIX/docs/perf/dsp3j/base-config-pi5-20261224.tgz -C $A/base
python3 $FIX/docs/perf/dsp3j/build_config.py $A/base/config $A/cfg > $A/build_config.log 2>&1 || { echo "CONFIG BUILD FAILED"; exit 3; }
printf '#!/bin/sh\nxset s off -dpms s noblank 2>/dev/null\nxsetroot -solid black 2>/dev/null\nexec sleep 86400\n' > $A/xhold.sh
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit /bin/sh $A/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
systemctl --user is-active ddb-x
# The empty HDMI-2 forced on at the Pi's 1920x1200.
(export DISPLAY=:0
 echo on | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null; sleep 2
 xrandr --newmode ddb1920x1200 154.00 1920 1968 2000 2080 1200 1203 1209 1235 +hsync -vsync 2>&1
 xrandr --addmode HDMI-2 ddb1920x1200 2>&1
 xrandr --output HDMI-2 --mode ddb1920x1200 --right-of HDMI-1 2>&1; sleep 2
 xrandr | grep -E " connected|\*") > $D/force.log 2>&1
tail -3 $D/force.log
export PY SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
one="DDB_CONFIG=$A/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-2"
two() { echo "$one DDB_SECOND=$1 DDB_SECOND_OUTPUT=HDMI-1 DDB_SECOND_GEOM=1920x1080"; }
matrix() {
cat <<LIST
1win-dev-r1|$DEV||$one
1win-fix-r1|$FIX||$one
six-dev-r1|$DEV|CONTENT=SIXPACK|$(two SIXPACK)
six-fix-r1|$FIX|CONTENT=SIXPACK|$(two SIXPACK)
1win-dev-r2|$DEV||$one
1win-fix-r2|$FIX||$one
six-dev-r2|$DEV|CONTENT=SIXPACK|$(two SIXPACK)
six-fix-r2|$FIX|CONTENT=SIXPACK|$(two SIXPACK)
LIST
}
for r in $DEV $FIX; do echo "rev $r $(git -C $r rev-parse --short HEAD)"; done
matrix | while IFS='|' read -r label repo renv penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  d=$D/runs/beelink-$label
  rm -rf "$d"
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $renv REPO=$repo EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9375\"}" \
    sh $repo/tools/dual_display_bench.sh "$d" "beelink-${label%-r[0-9]}" -- $penv
  idle || echo "WARNING: sim bench not idle at end of $label"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
# Render equality: svs_capture's offscreen frame from each tree, twice.
mkdir -p $D/cap
M=/data/makerplane-data
for v in dev-a fix-a dev-b fix-b; do
  case $v in dev-*) r=$DEV ;; *) r=$FIX ;; esac
  (cd $r && DISPLAY=:0 PYTHONPATH=src $PY tools/svs_capture.py --offscreen --lat 34.4275 --lon -119.8546 \
    --alt 500 --heading 87 --range 8 --tiles $M/terrain/tiles --water $M/water/current/water.sqlite \
    --nasr $M/navdata/current/airports.sqlite --dof $M/obstacles/current/obstacles.sqlite \
    --highways $M/highways/current/highways.sqlite --out $D/cap/$v.png > $D/cap/$v.log 2>&1)
  echo "cap $v rc=$? $(sha256sum $D/cap/$v.png | cut -c1-16)"
done
sh $FIX/docs/perf/frame1/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
