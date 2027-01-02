#!/bin/sh
# QUICK6 (AER-9706, pyEfis#1235): tools/quick6/probe.py on the Pi 5, on the
# runtime the Pi ships (Debian trixie's PyQt 6.9 / Qt 6.8.2), with Debian's Qt
# Quick packages unpacked, not installed, under $D/root and made importable by
# the PyQt6 overlay $D/py (docs/perf/quick6/README.md, "Reproduce").
# Under the bench lock: pyefis.service stopped; every case under labwc
# (Wayland), then with labwc stopped every case under eglfs (which needs DRM
# master); labwc and pyefis.service restored. The live input case drives the
# USB mouse and keyboard nodes (tools/quick6/inject.py wheel-key).
#
#   (setsid nohup sh pi.sh > pi.log 2>&1 < /dev/null &)
#   CASES="gl-node gl-underlay gl-fbo" NOLIVE=1 sh pi.sh    # a subset
set -u
D=${D:-/data/bench-scratch/aer9706}
REPO=$D/pyEfis
R=$D/runs/$(date +%Y%m%dT%H%M%S)
PY=$HOME/pyEfis/.venv/bin/python
mkdir -p $R
exec 9>/tmp/pyefis-bench.lock
end=$(( $(date +%s) + ${WAIT_SECS:-21600} ))
while :; do
  left=$(( end - $(date +%s) ))
  [ $left -gt 0 ] && flock -w $left 9 || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  [ ! -s $HOME/.bench-session ] && break
  flock -u 9; sleep 60
done
echo "$(date -Is) lock held; rev $(git -C $REPO rev-parse --short HEAD)"
echo "live checkout $(git -C $HOME/pyEfis rev-parse --short HEAD)"
printf 'AER-9706 QUICK6 (AVIONICS): pyefis.service stopped, and labwc stopped for the eglfs half, for Qt Quick capability probes (about 5 min). Restore: systemctl --user start labwc.service; systemctl --user start pyefis.service\n' > $HOME/.bench-session
systemctl --user stop pyefis.service; sleep 3
BASE="PYTHONPATH=$D/py LD_LIBRARY_PATH=$D/root/usr/lib/aarch64-linux-gnu QML_IMPORT_PATH=$D/root/usr/lib/aarch64-linux-gnu/qt6/qml QUICK6_TMP=$D/tmp QUICK6_FONT_DIR=$HOME/pyEfis/src/pyefis/fonts"
WL="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
# eglfs_kms's default device is card0, the V3D render node's card, which has
# no display ("no screens available"): name the display card as pyEfis's own
# ~/eglfs_hdmi.json does, with both HDMI outputs on.
printf '{ "device": "/dev/dri/by-path/platform-axi:gpu-card", "outputs": [ { "name": "HDMI1" }, { "name": "HDMI2" } ] }\n' > $D/eglfs_two.json
EG="QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_KMS_CONFIG=$D/eglfs_two.json"
run() {  # label env... case
  label=$1; shift
  echo "== $label"
  env $BASE "$@" timeout 60 $PY $REPO/tools/quick6/probe.py $CASE $R/png-$label > $R/$label.jsonl 2> $R/$label.err
  echo "rc=$?" >> $R/$label.err
  tail -1 $R/$label.jsonl
}
live() {  # label env...
  label=$1; shift
  rm -f $D/tmp/ready
  python3 $REPO/tools/quick6/inject.py park > $R/$label.park 2>&1
  (sleep 2; i=0; while [ ! -f $D/tmp/ready ] && [ $i -lt 100 ]; do sleep 0.2; i=$((i+1)); done
   sleep 0.5; python3 $REPO/tools/quick6/inject.py wheel-key > $R/$label.inject 2>&1) &
  CASE=input run $label "$@" QUICK6_LIVE_SECS=8 QUICK6_READY=$D/tmp/ready QUICK6_LIVE_EXPECT=wheel,key
  wait
}
mkdir -p $D/tmp
platform() {  # tag env...
  tag=$1; shift
  for c in ${CASES:-gl-node gl-underlay gl-fbo effects text builder windows}; do
    CASE=$c run $tag-$c "$@"
  done
  CASE=gl-node run $tag-gl-node-basic "$@" QSG_RENDER_LOOP=basic
  CASE=gl-fbo run $tag-gl-fbo-basic "$@" QSG_RENDER_LOOP=basic
  [ -n "${NOLIVE:-}" ] || live $tag-input-live "$@"
}
platform labwc $WL
systemctl --user stop labwc.service; sleep 3
echo "labwc $(systemctl --user is-active labwc.service)"
platform eglfs $EG
CASE=windows run eglfs-windows-pyefis-kms QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_KMS_CONFIG=$HOME/eglfs_hdmi.json
systemctl --user start labwc.service; sleep 5
systemctl --user start pyefis.service; sleep 40
echo "restored: $(systemctl --user is-active labwc.service pyefis.service | tr '\n' ' ') NRestarts=$(systemctl --user show -p NRestarts --value pyefis.service)"
echo "live checkout $(git -C $HOME/pyEfis rev-parse --short HEAD)"
rm -f $HOME/.bench-session
echo "$(date -Is) DONE $R"
