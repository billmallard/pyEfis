#!/bin/sh
# GLIDE5 bench capture (AER-8755): a private fix-gateway (port 3496, the
# glide plugin on, its inputs fed by feed.py) and a scratch pyEfis offscreen
# at 1920x1080 on one map screen; three SIGUSR1 grabs: ring valid, ring on
# the held wind (GLDSTAT 0x80), ring invalid (TALT failed, NO HEIGHT).
# Nothing here touches the bench's own gateway, pyEfis or checkouts.
set -u
D=$HOME/bench-scratch/aer8755
PY=$HOME/pyefis-venv/bin/python
cd $D
ss -ltn | grep -q ':3496 ' && { echo "port 3496 busy"; exit 3; }
$PY setup_cfg.py $D || exit 4
rm -f bus.jsonl pulse snap *.png; echo valid > mode
PYTHONPATH=$D/fgw/src $PY -c "import sys; from fixgw.server import main; sys.exit(main())" --config-file $D/gw/default.yaml > gw.log 2>&1 &
G=$!
sleep 8
$PY feed.py $D > feed.log 2>&1 &
F=$!
sleep 4
QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/pyEfis/src $PY -m pyefis.main --config-file $D/pcfg/default.yaml > efis.log 2>&1 &
P=$!
sleep 30
touch pulse; sleep 3
grab() {
  echo "$1" > snap; sleep 2
  flock -w 900 /tmp/pyefis-bench.lock sh -c "rm -f /tmp/pyefis_screenshot.png; kill -USR1 $P; sleep 4; cp /tmp/pyefis_screenshot.png $D/$1.png" 9>&-
  echo "grabbed $1 rc=$?"
}
grab valid
echo held > mode; sleep 4; grab held
echo invalid > mode; sleep 4; grab invalid
echo stop > mode; sleep 2
kill $P $F $G 2>/dev/null; wait 2>/dev/null
ls -la $D/*.png; tail -3 gw.log; grep -i "traceback\|error" efis.log | head -5
