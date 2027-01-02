#!/bin/sh
# QUICK2 (AER-9674, pyEfis#1181): tools/quick2/bl.sh's matrix on the Pi 5:
# the main 1920x1200 EFIS alone on HDMI-A-2 (labwc window rule on its title),
# the feed at 20 Hz, 30 s warm-up, 90 s measured, then one capture run per
# configuration (save_screenshot's grab, Qt's screen grab, grim of the
# output; capns-* with the frame supervisor off: save_screenshot's grab stalls
# the Pi's GUI thread for about 3 s, its limit). Every run uses the same runtime: Debian trixie's PyQt 6.9 /
# Qt 6.8.2 plus Debian's Qt Quick packages unpacked (not installed) under
# $D/root, made importable by the PyQt6 overlay $D/py (docs/perf/quick2).
#
#   (setsid nohup sh pi.sh [label-regex] > pi.log 2>&1 < /dev/null &)
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9674}
REPO=$D/pyEfis
A=$D/a
end=$(( $(date +%s) + ${WAIT_SECS:-21600} ))
exec 9>/tmp/pyefis-bench.lock
while :; do
  # Block in the lock's queue as the other runners do; a poll loses to them.
  left=$(( end - $(date +%s) ))
  [ $left -gt 0 ] && flock -w $left 9 || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  [ ! -s $HOME/.bench-session ] && break
  flock -u 9; sleep 60
done
echo "$(date -Is) lock held; rev $(git -C $REPO rev-parse --short HEAD)"
live_before=$(git -C $HOME/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9674 QUICK2 (AVIONICS): pyefis.service stopped for the Qt Quick main-window matrix; labwc DDB window rule in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9674). Restore: sh %s/tools/quick2/pi-down.sh\n' "$REPO" > $HOME/.bench-session
rm -rf $A; mkdir -p $A/base
tar xzf $REPO/docs/perf/dsp3j/base-config-pi5-20261224.tgz -C $A/base
python3 $REPO/docs/perf/dsp3j/build_config.py $A/base/config $A/cfg > $A/build_config.log 2>&1 \
  && python3 $REPO/tools/quick2/cfg.py $A/cfg/main-1920x1200 $A/cfg/main-q2 >> $A/build_config.log 2>&1 \
  || { echo "CONFIG BUILD FAILED"; cat $A/build_config.log; rm -f $HOME/.bench-session; exit 3; }
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9674 ] || cp -p $R $R.pre-aer9674
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = '    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
diff $R.pre-aer9674 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service

export REPO PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
Q="PYTHONPATH=$D/py:$REPO/src LD_LIBRARY_PATH=$D/root/usr/lib/aarch64-linux-gnu QML_IMPORT_PATH=$D/root/usr/lib/aarch64-linux-gnu/qt6/qml QSG_RENDER_LOOP=threaded"
one="DDB_CONFIG=$A/cfg/main-q2/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 $Q"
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
capns-w|$one INVOCATION_ID= DDB_GRAB=40
capns-qw|$one INVOCATION_ID= DDB_MAIN_VIEW=quickwidget DDB_GRAB=40
capns-con|$one INVOCATION_ID= DDB_MAIN_VIEW=container DDB_GRAB=40
LIST
}
cool() {  # FRAME1's runs heated the Pi into its 83 C soft limit: start each under 70 C
  i=0
  while [ $i -lt 30 ]; do
    t=$(vcgencmd measure_temp | tr -dc '0-9.' | cut -d. -f1)
    [ "${t:-0}" -lt 70 ] && break
    sleep 10; i=$((i+1))
  done
  echo "temp $(vcgencmd measure_temp) throttled $(vcgencmd get_throttled)"
}
matrix | grep -E "^($filter)" | while IFS='|' read -r label penv; do
  d=$D/runs/pi5-$label
  rm -rf "$d"
  cool
  echo "$(date -Is) start $label"
  case $label in
    cap*)
      # shellcheck disable=SC2086
      SECS=30 EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9674\"}" \
        sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label}" -- $penv &
      rp=$!
      sleep 50
      WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) grim -o HDMI-A-2 "$d/grim.png" 2>> "$d/grim.log"
      wait $rp ;;
    *)
      # shellcheck disable=SC2086
      EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9674\"}" \
        sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv ;;
  esac
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
sh $REPO/tools/quick2/pi-down.sh
echo "live checkout after $(git -C $HOME/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
