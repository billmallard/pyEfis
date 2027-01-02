#!/bin/sh
# QUICK2 (AER-9674, pyEfis#1181): the main window with its HSI in Qt Quick,
# on the Beelink. FRAME1's bench mode as QUICK1 ran it (tools/quick1/bl.sh:
# DSP3j's config built from the committed base tree, a transient X on :0, the
# empty HDMI-2 forced on at 1920x1200), the main window alone on HDMI-2, the
# feed at 20 Hz, 30 s warm-up, 90 s measured. Configurations (DDB_MAIN_VIEW):
#   w     today: the HSI a widget
#   qw    the HSI in a QQuickWidget (GUI-thread render, one compose)
#   qwt   qw with WA_AlwaysStackOnTop
#   con   the HSI in a QQuickView in a window container (render thread)
#   hide  control: the HSI hidden, nothing in its place
# Then one capture run per configuration: save_screenshot's grab, Qt's
# screen grab and scrot of the X screen; cap-menu-* with the system menu
# open (tools/quick2/open_menu.py).
# The runtime is the bench venv's PyQt 6.8.0 / Qt 6.8.1 (PyPI). Waits for an
# idle sim bench and an empty hold.
#
#   printf 'cd %s; sh pyEfis/tools/quick2/bl.sh > bl.log 2>&1\n' "$PWD" > go.sh
#   (setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &)
set -u
filter=${1:-.}
D=$HOME/bench-scratch/aer9674
REPO=$D/pyEfis
A=$D/a
PY=$HOME/pyefis-venv/bin/python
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
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9674 QUICK2 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restore: sh %s/docs/perf/frame1/bl-down.sh\n' "$REPO" > $HOME/.bench-session
rm -rf $A; mkdir -p $A/base
tar xzf $REPO/docs/perf/dsp3j/base-config-pi5-20261224.tgz -C $A/base
python3 $REPO/docs/perf/dsp3j/build_config.py $A/base/config $A/cfg > $A/build_config.log 2>&1 \
  && python3 $REPO/tools/quick2/cfg.py $A/cfg/main-1920x1200 $A/cfg/main-q2 >> $A/build_config.log 2>&1 \
  || { echo "CONFIG BUILD FAILED"; cat $A/build_config.log; sh $REPO/docs/perf/frame1/bl-down.sh; exit 3; }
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
one="DDB_CONFIG=$A/cfg/main-q2/default.yaml DDB_MAIN_OUTPUT=HDMI-2"
AT="DDB_ATTRIB=1"
matrix() {
cat <<LIST
w-r1|$one
qw-r1|$one DDB_MAIN_VIEW=quickwidget
qwt-r1|$one DDB_MAIN_VIEW=quickwidget-top
con-r1|$one DDB_MAIN_VIEW=container
hide-r1|$one DDB_MAIN_VIEW=hide
hide-r2|$one DDB_MAIN_VIEW=hide
con-r2|$one DDB_MAIN_VIEW=container
qwt-r2|$one DDB_MAIN_VIEW=quickwidget-top
qw-r2|$one DDB_MAIN_VIEW=quickwidget
w-r2|$one
attrib-w|$one $AT
attrib-qw|$one DDB_MAIN_VIEW=quickwidget $AT
attrib-qwt|$one DDB_MAIN_VIEW=quickwidget-top $AT
attrib-con|$one DDB_MAIN_VIEW=container $AT
attrib-hide|$one DDB_MAIN_VIEW=hide $AT
cap-w|$one DDB_GRAB=40
cap-qw|$one DDB_MAIN_VIEW=quickwidget DDB_GRAB=40
cap-qwt|$one DDB_MAIN_VIEW=quickwidget-top DDB_GRAB=40
cap-con|$one DDB_MAIN_VIEW=container DDB_GRAB=40
cap-menu-w|$one DDB_PATCH=$REPO/tools/quick2/open_menu.py DDB_GRAB=40
cap-menu-qwt|$one DDB_MAIN_VIEW=quickwidget-top DDB_PATCH=$REPO/tools/quick2/open_menu.py DDB_GRAB=40
cap-menu-con|$one DDB_MAIN_VIEW=container DDB_PATCH=$REPO/tools/quick2/open_menu.py DDB_GRAB=40
LIST
}
matrix | grep -E "^($filter)" | while IFS='|' read -r label penv; do
  d=$D/runs/beelink-$label
  rm -rf "$d"
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label"
  case $label in
    cap-*)
      # shellcheck disable=SC2086
      SECS=30 EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9674\"}" \
        sh $REPO/tools/dual_display_bench.sh "$d" "beelink-${label}" -- $penv &
      rp=$!
      sleep 50
      DISPLAY=:0 scrot -o "$d/scrot.png" 2>> "$d/scrot.log"
      wait $rp ;;
    *)
      # shellcheck disable=SC2086
      EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9674\"}" \
        sh $REPO/tools/dual_display_bench.sh "$d" "beelink-${label%-r[0-9]}" -- $penv ;;
  esac
  idle || echo "WARNING: sim bench not idle at end of $label"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
sh $REPO/docs/perf/frame1/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
