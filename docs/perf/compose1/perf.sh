#!/bin/sh
# COMPOSE1 (AER-9371): a native profile of the GUI thread of the run in
# <run-dir>: once its measured window opens, wait <delay> s, then record
# <secs> s with perf (DWARF call graphs) into <run-dir>/perf.data. perf
# perturbs the run's rates. Fold it afterwards, outside the bench lock:
#   DEBUGINFOD_URLS=https://debuginfod.debian.net perf script --no-inline \
#     -i <run-dir>/perf.data -F comm,tid,ip,sym,dso | python3 fold.py > <run-dir>/perf.folded
# (without --no-inline, perf's addr2line hung for 10 minutes on Mesa's debug file).
#   perf.sh <run-dir> <delay> <secs>
run=$1 delay=$2 secs=$3
i=0; while [ ! -f "$run/feed.live" ] && [ $i -lt 120 ]; do sleep 1; i=$((i+1)); done
sleep "$delay"
pid=$(pgrep -n -f "dual_display_bench.py probe")
echo "$(date -Is) recording $pid (GUI thread) for $secs s" > "$run/perf.txt"
sudo -n perf record -q -t "$pid" -F 1999 --call-graph dwarf,16384 -o "$run/perf.data" \
  -- sleep "$secs" >> "$run/perf.txt" 2>&1
sudo -n chown "$(id -u):$(id -g)" "$run/perf.data"
echo "$(date -Is) recorded" >> "$run/perf.txt"
