#!/bin/sh
# AIGLYPH1: repeat one off-identity pose 10x per tree (frame determinism check).
D=/data/bench-scratch/aer9373
exec 9>/tmp/pyefis-bench.lock
flock -w 7000 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
mkdir -p $D/frames/rep
for i in 1 2 3 4 5 6 7 8 9 10; do for t in dev fix; do
  o=$D/frames/rep/$t-$i.png
  env QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) PYTHONPATH=$D/$t/src \
    timeout 120 $HOME/pyEfis/.venv/bin/python $D/fix/docs/perf/aiglyph1/capture.py --offscreen --width 1024 --height 600 \
    --lat 34.4275 --lon -119.8546 --alt 3000 --heading 213.4 --pitch -2 --roll -17.4 --symbology-only --out $o > $o.log 2>&1
  echo "$t $i rc=$? $(sha256sum $o | cut -c1-16)"
done; done
echo "$(date -Is) REPDONE"
