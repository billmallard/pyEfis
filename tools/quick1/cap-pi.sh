#!/bin/sh
# QUICK1 (AER-9542): tools/quick1/capture.py on the Pi 5's live compositor, so
# the Qt Quick picture is the V3D's (GL ES), under the bench lock. The live
# pyefis.service keeps running; the capture window opens over it for about
# ten seconds. Same runtime as pi.sh (Debian's packages, unpacked).
#
#   setsid nohup sh cap-pi.sh > cap-pi.log 2>&1 < /dev/null &
set -u
D=${D:-/data/bench-scratch/aer9542}
REPO=$D/pyEfis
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
printf 'AER-9542 QUICK1 (AVIONICS): a capture window over the live display for a few seconds. Restore: nothing to restore; rm this file if it outlives %s\n' "$(date -Is)" > $HOME/.bench-session
cd $REPO
# Twice: greyscale text (the spike's setting) and Qt's subpixel default.
for aa in gray subpixel; do
  rm -rf $D/cap-$aa
  env QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) \
    QT_WAYLAND_DISABLE_WINDOWDECORATION=1 QSG_RENDER_LOOP=threaded QSG_DISTANCEFIELD_ANTIALIASING=$aa \
    PYTHONPATH=$D/py:$REPO:$REPO/src LD_LIBRARY_PATH=$D/root/usr/lib/aarch64-linux-gnu \
    QML_IMPORT_PATH=$D/root/usr/lib/aarch64-linux-gnu/qt6/qml \
    timeout 180 $HOME/pyEfis/.venv/bin/python tools/quick1/capture.py $D/cap-$aa
  echo "capture $aa rc=$?"
done
rm -f $HOME/.bench-session
systemctl --user is-active pyefis.service; systemctl --user show -p NRestarts --value pyefis.service
echo "$(date -Is) DONE"
