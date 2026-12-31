#!/bin/sh
# QUICK1 (AER-9542, pyEfis#1180): the Pi matrix (tools/quick1/pi.sh) on the
# Beelink, FRAME1's bench mode as RENDER1 ran it (tools/render1/frame1-bl.sh:
# DSP3j's config variants built from the committed base tree, a transient X
# on :0, the empty HDMI-2 forced on at 1920x1200, the second window on HDMI-1).
# The runtime is the bench venv's PyQt 6.8.0 / Qt 6.8.1 (PyPI), which carries
# Qt Quick. Waits for an idle sim bench and an empty hold.
#
#   printf 'cd %s; sh pyEfis/tools/quick1/bl.sh > bl.log 2>&1\n' "$PWD" > go.sh; setsid nohup sh go.sh ...
set -u
filter=${1:-.}
D=$HOME/bench-scratch/aer9542
REPO=$D/pyEfis
A=$D/a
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
echo "$(date -Is) lock held, sim bench idle; rev $(git -C $REPO rev-parse --short HEAD)"
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9542 QUICK1 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restore: sh %s/docs/perf/frame1/bl-down.sh\n' "$REPO" > $HOME/.bench-session
rm -rf $A/base $A/cfg; mkdir -p $A/base
tar xzf $REPO/docs/perf/dsp3j/base-config-pi5-20261224.tgz -C $A/base
python3 $REPO/docs/perf/dsp3j/build_config.py $A/base/config $A/cfg > $A/build_config.log 2>&1 || { echo "CONFIG BUILD FAILED"; sh $REPO/docs/perf/frame1/bl-down.sh; exit 3; }
printf '#!/bin/sh\nxset s off -dpms s noblank 2>/dev/null\nxsetroot -solid black 2>/dev/null\nexec sleep 86400\n' > $A/xhold.sh
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit /bin/sh $A/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
(export DISPLAY=:0
 echo on | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null; sleep 2
 xrandr --newmode ddb1920x1200 154.00 1920 1968 2000 2080 1200 1203 1209 1235 +hsync -vsync 2>&1
 xrandr --addmode HDMI-2 ddb1920x1200 2>&1
 xrandr --output HDMI-2 --mode ddb1920x1200 --right-of HDMI-1 2>&1; sleep 2
 xrandr | grep -E " connected|\*") > $D/force.log 2>&1
export REPO PY SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb QSG_RENDER_LOOP=threaded"
one="DDB_CONFIG=$A/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-2"
two="$one DDB_SECOND=SIXPACK DDB_SECOND_OUTPUT=HDMI-1 DDB_SECOND_GEOM=1920x1080"
AT="DDB_ATTRIB=1"
matrix() {
cat <<LIST
twoq-r1|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick
twoqf-r1|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick QUICK1_TRIGGER=frameanimation
six-r1|CONTENT=SIXPACK|$two
twow-r1|CONTENT=SIXPACK|$two DDB_SECOND_ONLY=HSI,Airspeed
six-r2|CONTENT=SIXPACK|$two
twow-r2|CONTENT=SIXPACK|$two DDB_SECOND_ONLY=HSI,Airspeed
twoq-r2|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick
twoqf-r2|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick QUICK1_TRIGGER=frameanimation
attrib-six|CONTENT=SIXPACK|$two $AT
attrib-twow|CONTENT=SIXPACK|$two DDB_SECOND_ONLY=HSI,Airspeed $AT
attrib-twoq|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick $AT
attrib-twoqf|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick QUICK1_TRIGGER=frameanimation $AT
LIST
}
matrix | grep -E "^($filter)" | while IFS='|' read -r label renv penv; do
  d=$D/runs/beelink-$label
  rm -rf "$d"
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9542\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "beelink-${label%-r[0-9]}" -- $penv
  idle || echo "WARNING: sim bench not idle at end of $label"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
sh $REPO/docs/perf/frame1/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
