#!/bin/sh
# QUICK1 (AER-9542, pyEfis#1180): FRAME1's two-display harness on the Pi 5
# (docs/perf/frame1/pi.sh: DSP3j's main-1920x1200 config, the six-pack on a
# 1920x1080 second display, the 36-key feed at 20 Hz, 30 s warm-up, 90 s
# measured), three second windows:
#   six   today: the six-pack screen in a widget window (FRAME1's run)
#   twow  control: the same widget window with only the HSI and the airspeed
#         dial shown (DDB_SECOND_ONLY)
#   twoqa twoq with the drain on QQuickWindow.afterAnimating (QUICK1_TRIGGER)
#   twoq  QUICK1: the HSI and the airspeed dial as Qt Quick items in a
#         QQuickView, threaded render loop (DDB_SECOND_VIEW=quick)
# Every run uses the same runtime: Debian trixie's PyQt 6.9 / Qt 6.8.2 plus
# Debian's Qt Quick packages unpacked (not installed) under $D/root, made
# importable by the PyQt6 overlay $D/py (tools/quick1/README.md).
#
#   setsid nohup sh pi.sh [label-regex] > pi.log 2>&1 < /dev/null &
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9542}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
REPO=$D/pyEfis
# Waits (up to WAIT_SECS) for the lock AND an empty hold: another run's
# matrix holds both, and may hold the lock between its own runs.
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
printf 'AER-9542 QUICK1 (AVIONICS): pyefis.service stopped for the Qt Quick second-window matrix; labwc DDB window rules in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9542). Restore: sh %s/tools/quick1/pi-down.sh\n' "$REPO" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9542 ] || cp -p $R $R.pre-aer9542
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = ('    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
         '    <windowRule title="DDB-SECOND"><action name="MoveToOutput" output="HDMI-A-1"/></windowRule>\n')
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
diff $R.pre-aer9542 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service

export REPO PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
Q="PYTHONPATH=$D/py:$REPO/src LD_LIBRARY_PATH=$D/root/usr/lib/aarch64-linux-gnu QML_IMPORT_PATH=$D/root/usr/lib/aarch64-linux-gnu/qt6/qml QSG_RENDER_LOOP=threaded"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 $Q"
two="$one DDB_SECOND=SIXPACK DDB_SECOND_OUTPUT=HDMI-A-1 DDB_SECOND_GEOM=1920x1080"
A="DDB_ATTRIB=1"
matrix() {
cat <<LIST
twoq-r1|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick
twoqa-r1|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick QUICK1_TRIGGER=afteranimating
six-r1|CONTENT=SIXPACK|$two
twow-r1|CONTENT=SIXPACK|$two DDB_SECOND_ONLY=HSI,Airspeed
six-r2|CONTENT=SIXPACK|$two
twow-r2|CONTENT=SIXPACK|$two DDB_SECOND_ONLY=HSI,Airspeed
twoq-r2|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick
twoqa-r2|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick QUICK1_TRIGGER=afteranimating
attrib-six|CONTENT=SIXPACK|$two $A
attrib-twow|CONTENT=SIXPACK|$two DDB_SECOND_ONLY=HSI,Airspeed $A
attrib-twoq|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick $A
attrib-twoqa|CONTENT=SIXPACK|$two DDB_SECOND_VIEW=quick QUICK1_TRIGGER=afteranimating $A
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
matrix | grep -E "^($filter)" | while IFS='|' read -r label renv penv; do
  d=$D/runs/pi5-$label
  rm -rf "$d"
  cool
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9542\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
sh $REPO/tools/quick1/pi-down.sh
echo "live checkout after $(git -C $HOME/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
