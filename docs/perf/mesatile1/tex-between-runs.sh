#!/bin/sh
# Run texcheck once per variant, each right after a matrix run ends, so it
# lands in the 5 s gap and the next run's 30 s warm-up, never a measured window.
D=/data/bench-scratch/aer9470
export QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)
mkdir -p $D/tex
n=$(grep -c " done " $D/pi.log)
for v in stock ctl tile mut stock-b tile-b; do
  while [ $(grep -c " done " $D/pi.log) -le $n ]; do sleep 1; done
  n=$(grep -c " done " $D/pi.log)
  b=${v%-b}; [ $b = stock ] && e= || e=LD_LIBRARY_PATH=$D/src/out/$b
  t0=$(date -Is)
  env $e $HOME/pyEfis/.venv/bin/python $D/m/texcheck.py > $D/tex/$v.txt 2>&1
  rc=$?
  echo "$t0 -> $(date -Is) tex $v rc=$rc $(tail -1 $D/tex/$v.txt) | $(grep mapped $D/tex/$v.txt)"
done
