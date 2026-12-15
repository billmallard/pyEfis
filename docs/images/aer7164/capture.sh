#!/bin/sh
# usage: cap.sh NAME LAT LON ALT HDG PITCH RANGE
cd ~/pyEfis
for v in before after; do
  QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_KMS_CONFIG=$HOME/eglfs_hdmi.json \
  flock -w 900 /tmp/pyefis-bench.lock .venv/bin/python tools/svs_capture.py --offscreen \
    --lat $2 --lon $3 --alt $4 --heading $5 --pitch $6 --range $7 \
    --width 1024 --height 600 --tiles /data/makerplane-data/terrain/tiles \
    --water ~/bench-scratch/aer7164/knox_$v.sqlite --timeout 150 \
    --out ~/bench-scratch/aer7164/out/$1_$v.png > ~/bench-scratch/aer7164/out/$1_$v.log 2>&1
  echo "$1 $v RC=$?"
done
