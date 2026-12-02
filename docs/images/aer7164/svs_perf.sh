#!/bin/sh
# Interleaved SVS perf-log captures, before/after water cuts, 20 NM.
cd ~/pyEfis
for i in 1 2 3 4 5 6; do for v in before after; do
  for pose in "buzby 35.83 -83.92 320" "yobud 35.91 -84.31 40"; do
    set -- $pose
    QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_KMS_CONFIG=$HOME/eglfs_hdmi.json \
    flock -w 900 /tmp/pyefis-bench.lock .venv/bin/python tools/svs_capture.py --offscreen \
      --lat $2 --lon $3 --alt 4000 --heading $4 --pitch -10 --range 20 \
      --width 1024 --height 600 --tiles /data/makerplane-data/terrain/tiles \
      --water ~/bench-scratch/aer7164/knox_$v.sqlite --timeout 150 --perf-log \
      --out /tmp/aer7164_p.png 2>&1 | grep -E "^  (water|gl_terrain|frame.svs_total)" | sed "s/^/$1 $v /"
  done
done; done
