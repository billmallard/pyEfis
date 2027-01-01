#!/bin/sh
# QUICK1 (AER-9542): tools/quick1/capture.py on the Beelink's live X display
# (Intel GL), under the bench lock, with an idle sim bench; the kiosk keeps
# running and the capture windows open over it for a few seconds.
#
#   setsid nohup sh cap-bl.sh > cap-bl.log 2>&1 < /dev/null &
set -u
D=$HOME/bench-scratch/aer9542
REPO=$D/pyEfis
idle() { curl -s -m 10 http://10.110.10.167:8770/health | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('queue') and not j.get('xplane_running') else 1)"; }
end=$(( $(date +%s) + ${WAIT_SECS:-21600} ))
exec 9>/tmp/pyefis-bench.lock
while :; do
  left=$(( end - $(date +%s) ))
  [ $left -gt 0 ] && flock -w $left 9 || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  [ ! -s $HOME/.bench-session ] && idle && break
  flock -u 9; sleep 60
done
echo "$(date -Is) lock held; rev $(git -C $REPO rev-parse --short HEAD)"
printf 'AER-9542 QUICK1 (AVIONICS): capture windows over the kiosk for a few seconds. Restore: nothing; rm this file if it outlives %s\n' "$(date -Is)" > $HOME/.bench-session
cd $REPO
for aa in gray subpixel; do
  rm -rf $D/cap-$aa
  env DISPLAY=:0 QT_QPA_PLATFORM=xcb QSG_RENDER_LOOP=threaded QSG_DISTANCEFIELD_ANTIALIASING=$aa \
    PYTHONPATH=$REPO:$REPO/src timeout 180 $HOME/pyefis-venv/bin/python tools/quick1/capture.py $D/cap-$aa
  echo "capture $aa rc=$?"
done
rm -f $HOME/.bench-session
systemctl --user is-active pyefis.service; systemctl --user show -p NRestarts --value pyefis.service
echo "$(date -Is) DONE"
