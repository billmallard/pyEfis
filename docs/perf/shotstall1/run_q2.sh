#!/bin/sh
# AER-9727: QUICK2's widget configuration with the 20 Hz feed; two real SIGUSR1 per run.
# Run under the bench lock (queue_q2.sh).
set -u
D=/data/bench-scratch/aer9727
O=$D/q2
CFG=/data/bench-scratch/aer9674/a/cfg/main-q2/default.yaml
[ -s $HOME/.bench-session ] && { echo "BENCH SESSION HELD"; exit 9; }
echo "AER-9727 SHOTSTALL1 (AVIONICS): pyefis.service stopped for a screenshot A/B (ddb-* units, 20 Hz feed); restore: systemctl --user start pyefis.service" > $HOME/.bench-session
live=$(git -C $HOME/pyEfis rev-parse HEAD)
mkdir -p $O
systemctl --user stop pyefis.service; sleep 3
export PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc SECS=60 WARM=30
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
cool() {
  i=0
  while [ $i -lt 30 ]; do
    t=$(vcgencmd measure_temp | tr -dc '0-9.' | cut -d. -f1)
    [ "${t:-0}" -lt 70 ] && break
    sleep 10; i=$((i+1))
  done
  echo "temp $(vcgencmd measure_temp) throttled $(vcgencmd get_throttled)"
}
for r in 1 2 3; do for arm in pyEfis pyEfis-fix; do
  d=$O/$arm-$r; rm -rf $d; cool
  echo "$(date -Is) start $arm-$r rev $(git -C $D/$arm rev-parse --short HEAD) main.py $(git -C $D/$arm hash-object src/pyefis/main.py)"
  REPO=$D/$arm EXTRA_META='{"bench": "pi5", "issue": "AER-9727"}' \
    sh $D/$arm/tools/dual_display_bench.sh $d pi5-q2-w -- DDB_CONFIG=$CFG DDB_MAIN_OUTPUT=HDMI-A-2 &
  rp=$!
  sleep 50
  for k in 1 2; do
    pid=$(pgrep -f "dual_display_bench.py probe" | head -1)
    echo "  $(date +%T) SIGUSR1 $k -> ${pid:-none}"
    [ -n "$pid" ] && kill -USR1 $pid
    sleep 20
  done
  wait $rp
  echo "  $(tail -1 $d/run.log)"
  grep -h "screenshot\|stalled" $d/journal1.txt | sed 's/^/  /'
  echo "  kills: $(cat $d/state1/pyefis/frame_monitor.json 2>/dev/null)"
  sleep 5
done; done
systemctl --user start pyefis.service; sleep 5
echo "live pyefis.service $(systemctl --user is-active pyefis.service) NRestarts=$(systemctl --user show -p NRestarts --value pyefis.service)"
[ "$(git -C $HOME/pyEfis rev-parse HEAD)" = "$live" ] && echo "live checkout unchanged $live"
rm -f $HOME/.bench-session
