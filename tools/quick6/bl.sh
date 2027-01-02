#!/bin/sh
# QUICK6 (AER-9706, pyEfis#1235): tools/quick6/probe.py on the Beelink, on
# the bench venv's runtime (PyPI PyQt 6.8.0 / Qt 6.8.1). Under the bench lock,
# with the sim bench idle: pyefis.service stopped, a transient X on :0 (FRAME1's
# bench mode), every case on the panel (HDMI-1), the offscreen platform and
# Mesa's software GL for four, the live input case with a
# real two-finger pinch on the Weida touchscreen (tools/quick6/inject.py
# pinch); then HDMI-2 forced on for the two-screen case; the kiosk restored
# (docs/perf/frame1/bl-down.sh).
#
#   (setsid nohup sh bl.sh > bl.log 2>&1 < /dev/null &)
set -u
D=${D:-$HOME/bench-scratch/aer9706}
REPO=$D/pyEfis
R=$D/runs/$(date +%Y%m%dT%H%M%S)
PY=$HOME/pyefis-venv/bin/python
mkdir -p $R $D/tmp
idle() { curl -s -m 10 http://10.110.10.167:8770/health | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('queue') and not j.get('xplane_running') else 1)"; }
free() { [ ! -s $HOME/.bench-session ] && idle; }
end=$(( $(date +%s) + ${WAIT_SECS:-21600} ))
exec 9>/tmp/pyefis-bench.lock
while :; do
  left=$(( end - $(date +%s) ))
  [ $left -gt 0 ] && flock -w $left 9 || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  free && break
  flock -u 9; sleep 60
done
echo "$(date -Is) lock held, sim bench idle; rev $(git -C $REPO rev-parse --short HEAD)"
echo "live checkout $(git -C $HOME/src/pyEfis rev-parse --short HEAD)"
printf 'AER-9706 QUICK6 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on at the end, for Qt Quick capability probes (about 5 min). Restore: sh %s/docs/perf/frame1/bl-down.sh\n' "$REPO" > $HOME/.bench-session
printf '#!/bin/sh\nxset s off -dpms s noblank 2>/dev/null\nxsetroot -solid black 2>/dev/null\nexec sleep 86400\n' > $D/xhold.sh
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit /bin/sh $D/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
BASE="DISPLAY=:0 QT_QPA_PLATFORM=xcb QUICK6_TMP=$D/tmp QUICK6_FONT_DIR=$HOME/src/pyEfis/src/pyefis/fonts"
run() {  # label env...
  label=$1; shift
  echo "== $label"
  env $BASE "$@" timeout 60 $PY $REPO/tools/quick6/probe.py $CASE $R/png-$label > $R/$label.jsonl 2> $R/$label.err
  echo "rc=$?" >> $R/$label.err
  tail -1 $R/$label.jsonl
}
DISPLAY=:0 xrandr | grep -E " connected|\*" > $R/xrandr-before.txt
for c in gl-node gl-underlay gl-fbo effects text builder windows; do
  CASE=$c run x11-$c
done
CASE=gl-node run x11-gl-node-basic QSG_RENDER_LOOP=basic
CASE=gl-fbo run x11-gl-fbo-basic QSG_RENDER_LOOP=basic
for c in gl-node effects builder text; do
  CASE=$c run offscreen-$c QT_QPA_PLATFORM=offscreen
done
# Mesa's software GL (llvmpipe) on the same X server: what a CI runner with
# no GPU runs under Xvfb
for c in gl-node gl-underlay gl-fbo effects; do
  CASE=$c run llvmpipe-$c LIBGL_ALWAYS_SOFTWARE=1
done
rm -f $D/tmp/ready
(i=0; while [ ! -f $D/tmp/ready ] && [ $i -lt 150 ]; do sleep 0.2; i=$((i+1)); done
 sleep 0.5; python3 $REPO/tools/quick6/inject.py pinch $D/tmp/ready > $R/x11-input-live.inject 2>&1) &
CASE=input run x11-input-live QUICK6_LIVE_SECS=6 QUICK6_READY=$D/tmp/ready QUICK6_LIVE_EXPECT=pinch
wait
(export DISPLAY=:0
 echo on | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null; sleep 2
 xrandr --newmode q6_1920x1200 154.00 1920 1968 2000 2080 1200 1203 1209 1235 +hsync -vsync 2>&1
 xrandr --addmode HDMI-2 q6_1920x1200 2>&1
 xrandr --output HDMI-2 --mode q6_1920x1200 --right-of HDMI-1 2>&1; sleep 2
 xrandr | grep -E " connected|\*") > $R/xrandr-two.txt 2>&1
CASE=windows run x11-windows-two
sh $REPO/docs/perf/frame1/bl-down.sh > $R/restore.txt 2>&1
cat $R/restore.txt
echo "live checkout $(git -C $HOME/src/pyEfis rev-parse --short HEAD)"
echo "$(date -Is) DONE $R"
