#!/bin/sh
# QUICK2 (AER-9674): tools/quick2/eglfs_probe.py under eglfs on the Pi 5, in
# its own hold: pyefis.service and labwc stopped (eglfs needs DRM master),
# each way run for 8 s, then labwc and pyefis.service back.
#
#   (setsid nohup sh eglfs-pi.sh > eglfs.log 2>&1 < /dev/null &)
set -u
D=${D:-/data/bench-scratch/aer9674}
REPO=$D/pyEfis
exec 9>/tmp/pyefis-bench.lock
flock -w 3600 9 || { echo "BENCH NEVER FREE"; exit 10; }
[ -s $HOME/.bench-session ] && { echo "HELD: $(cat $HOME/.bench-session)"; exit 11; }
printf 'AER-9674 QUICK2 (AVIONICS): labwc and pyefis.service stopped for an eglfs probe (under a minute). Restore: systemctl --user start labwc.service pyefis.service\n' > $HOME/.bench-session
systemctl --user stop pyefis.service; systemctl --user stop labwc.service; sleep 3
systemctl --user is-active labwc.service pyefis.service
for m in quickwidget container; do
  env QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_KMS_CONFIG=$HOME/eglfs_hdmi.json \
    PYTHONPATH=$D/py LD_LIBRARY_PATH=$D/root/usr/lib/aarch64-linux-gnu \
    QML_IMPORT_PATH=$D/root/usr/lib/aarch64-linux-gnu/qt6/qml \
    timeout 30 $HOME/pyEfis/.venv/bin/python $REPO/tools/quick2/eglfs_probe.py $m
  echo "$m rc=$?"
done
systemctl --user start labwc.service; sleep 5
systemctl --user start pyefis.service; sleep 40
systemctl --user is-active labwc.service pyefis.service; systemctl --user show -p NRestarts --value pyefis.service
rm -f $HOME/.bench-session
echo "$(date -Is) DONE"
