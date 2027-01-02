#!/bin/sh
# AER-9727 diagnosis: run under flock /tmp/pyefis-bench.lock
set -u
D=/data/bench-scratch/aer9727
[ -s $HOME/.bench-session ] && { echo "BENCH SESSION HELD:"; cat $HOME/.bench-session; exit 9; }
echo "AER-9727 SHOTSTALL1 (AVIONICS): pyefis.service stopped for screenshot timing; restore: systemctl --user start pyefis.service" > $HOME/.bench-session
live=$(git -C $HOME/pyEfis rev-parse HEAD)
systemctl --user stop pyefis.service; sleep 2
mkdir -p /tmp/aer9727
one() {  # $1 label, $2 DIAG_ATTR, $3 shots
  cd $D/pyEfis
  env QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) \
      QT_QPA_EGLFS_KMS_CONFIG=$HOME/eglfs_hdmi.json PYTHONPATH=$D/pyEfis/src DIAG_ATTR=$2 \
      DIAG_OUT=/tmp/aer9727/$1.jsonl setsid $HOME/pyEfis/.venv/bin/python $D/diag.py > /tmp/aer9727/$1.log 2>&1 < /dev/null &
  pid=$!
  sleep 60
  i=0; while [ $i -lt $3 ]; do kill -USR1 $pid; sleep 15; i=$((i+1)); done
  kill $pid; sleep 5; kill -9 $pid 2>/dev/null; sleep 2
}
one plain 0 2
one attr 1 1
systemctl --user start pyefis.service; sleep 5
systemctl --user is-active pyefis.service
[ "$(git -C $HOME/pyEfis rev-parse HEAD)" = "$live" ] && echo "live checkout unchanged $live"
rm -f $HOME/.bench-session
cat /tmp/aer9727/*.jsonl
