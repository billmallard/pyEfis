#!/bin/sh
# FRAME1 (AER-9297): attach gdb_blocks.py to the probe of the run in <run-dir>
# once its measured window opens, for <secs> seconds, then detach.
#   gdbstack.sh <run-dir> <secs>
run=$1 secs=$2
here=$(cd "$(dirname "$0")" && pwd)
i=0; while [ ! -f "$run/feed.live" ] && [ $i -lt 120 ]; do sleep 1; i=$((i+1)); done
pid=$(pgrep -n -f "dual_display_bench.py probe")
echo "$(date -Is) attaching to $pid" > "$run/gdb.txt"
sudo -n timeout -s INT "$secs" gdb -q -p "$pid" -batch -x "$here/gdb_blocks.py" \
  -ex continue -ex "info breakpoints" -ex detach -ex quit >> "$run/gdb.txt" 2>&1
echo "$(date -Is) gdb exit $?" >> "$run/gdb.txt"
