#!/bin/sh
# FRAME1 (AER-9297): a poor man's profiler of the GUI thread. Once the run in
# <run-dir> opens its measured window, take <n> native backtraces of the
# probe's main (GUI) thread with gdb, one attach each, into <run-dir>/pmp.txt.
# Each attach stops the process, so the run's rates are not measurements.
#   pmp.sh <run-dir> <n>
run=$1 n=$2
i=0; while [ ! -f "$run/feed.live" ] && [ $i -lt 120 ]; do sleep 1; i=$((i+1)); done
pid=$(pgrep -n -f "dual_display_bench.py probe")
echo "$(date -Is) sampling $pid" > "$run/pmp.txt"
i=0
while [ $i -lt "$n" ] && [ -f "$run/feed.live" ]; do
  i=$((i+1))
  echo "=== sample $i $(date +%s.%N)" >> "$run/pmp.txt"
  sudo -n timeout 20 gdb -q -p "$pid" -batch -ex "set pagination off" \
    -ex "set print frame-arguments none" -ex "thread 1" -ex "bt 45" 2>/dev/null \
    | grep -E "^#" >> "$run/pmp.txt"
  sleep 0.2
done
echo "$(date -Is) done $i samples" >> "$run/pmp.txt"
