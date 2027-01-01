#!/bin/sh
# grab.sh <name>: SIGUSR1 the scratch pyEfis, keep its frame as shots/<name>.png,
# and log the three trim keys from netfix at the same moment.
D=$HOME/bench-scratch/aer9391
mkdir -p $D/shots
rm -f /tmp/pyefis_screenshot.png
kill -USR1 "$(cat $D/pyefis.pid)"
i=0; while [ ! -s /tmp/pyefis_screenshot.png ] && [ $i -lt 20 ]; do sleep 0.25; i=$((i+1)); done
sleep 0.5
cp /tmp/pyefis_screenshot.png $D/shots/$1.png
K=$($HOME/pyefis-venv/bin/python $D/keys.py)
echo "$(date -u +%FT%T.%3NZ) $1 $K" | tee -a $D/shots/log.txt
