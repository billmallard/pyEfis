#!/bin/sh
# AER-9727 A/B: run under flock /tmp/pyefis-bench.lock
set -u
D=/data/bench-scratch/aer9727
O=/tmp/aer9727/ab
[ -s $HOME/.bench-session ] && { echo "BENCH SESSION HELD:"; cat $HOME/.bench-session; exit 9; }
echo "AER-9727 SHOTSTALL1 (AVIONICS): pyefis.service stopped for a screenshot A/B (transient units aer9727-*); restore: systemctl --user start pyefis.service" > $HOME/.bench-session
live=$(git -C $HOME/pyEfis rev-parse HEAD)
rm -rf $O; mkdir -p $O
systemctl --user stop pyefis.service; sleep 3
one() {  # $1 arm (tree dir), $2 run index
  n=$1-$2; st=$O/state-$n; mkdir -p $st
  systemctl --user reset-failed aer9727-$n 2>/dev/null
  systemd-run --user --unit=aer9727-$n -p WorkingDirectory=$D/$1 \
    -E QT_QPA_PLATFORM=wayland -E WAYLAND_DISPLAY=wayland-0 -E QT_QPA_EGLFS_KMS_CONFIG=$HOME/eglfs_hdmi.json \
    -E PYTHONPATH=$D/$1/src -E XDG_STATE_HOME=$st \
    sh -c "exec $HOME/pyEfis/.venv/bin/python pyEfis.py > $O/$n.log 2>&1" >/dev/null 2>&1
  sleep 80
  for k in 1 2; do
    pid=$(systemctl --user show -p MainPID --value aer9727-$n)
    [ "$pid" -gt 0 ] 2>/dev/null && kill -USR1 $pid
    sleep 15
  done
  echo "$n active=$(systemctl --user is-active aer9727-$n) result=$(systemctl --user show -p Result --value aer9727-$n)"
  systemctl --user stop aer9727-$n; sleep 3
  cp $st/pyefis/frame_monitor_stats.json $O/$n.stats.json 2>/dev/null
  cp $st/pyefis/frame_monitor.json $O/$n.state.json 2>/dev/null
  ls -la /tmp/pyefis_screenshot.png | sed "s/^/$n /"
}
for i in 1 2 3; do one pyEfis $i; done
for i in 1 2 3 4 5; do one pyEfis-fix $i; done
systemctl --user start pyefis.service; sleep 5
echo "live pyefis.service $(systemctl --user is-active pyefis.service) NRestarts=$(systemctl --user show -p NRestarts --value pyefis.service)"
[ "$(git -C $HOME/pyEfis rev-parse HEAD)" = "$live" ] && echo "live checkout unchanged $live"
rm -f $HOME/.bench-session
