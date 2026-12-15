#!/bin/sh
# Phase D, margin (safeguard 6): the longest normal GUI-thread stall, measured
# by the freeze monitor's own supervisor (gaps between GUI-thread kicks), with
# the monitor ARMED throughout. Startup, every screen twice, the map zoomed out
# to its widest range and panned, then zoomed in and out again.
set -u
. ~/bench-scratch/aer7482/common.sh
OUT=$B/D_margin; rm -rf $OUT; mkdir -p $OUT
up() { cut -d' ' -f1 /proc/uptime; }
mark() { echo "$(up) $*" >> $OUT/actions.txt; }
T0=$(date '+%Y-%m-%d %H:%M:%S')
rm -f ~/.local/state/pyefis/frame_monitor.json
feed 560
mark restart
systemctl --user restart pyefis.service
sleep 75
cp ~/.local/state/pyefis/frame_monitor_stats.json $OUT/stats_startup.json
mark startup-done
plog "$T0" | grep -q "frame supervisor: armed" && echo "ARMED after restart" >> $OUT/log.txt
# every screen, twice
for i in $(seq 1 20); do mark "key S ($i)"; $PY $B/evin.py key:S; sleep 8; done
mark "key P (PFD)"; $PY $B/evin.py key:P; sleep 6
grab D1_pfd
# the map: pointer over it, zoom out to the widest range
mark "map: zoom out x25"
$PY $B/evin.py slam:tr move:-300,280 wheel:-25; sleep 3
grab D2_zoom_a
mark "map: zoom other way x25"
$PY $B/evin.py wheel:25; sleep 3
grab D3_zoom_b
# whichever end is wider, go back to it and pan there
mark "map: widest + pans"
$PY $B/evin.py wheel:-25 sleep:2 drag:-250,0 sleep:1 drag:250,0 sleep:1 drag:0,180 sleep:1 drag:0,-180 sleep:1 drag:-300,150 sleep:1 drag:300,-150
sleep 3; grab D4_widest_panned
mark "map: zoom sweep"
for k in 1 2 3; do $PY $B/evin.py wheel:25 sleep:1 wheel:-25 sleep:1; done
sleep 5
mark end
cp ~/.local/state/pyefis/frame_monitor_stats.json $OUT/stats_end.json
echo "pid=$(mainpid) restarts=$(restarts)" >> $OUT/log.txt
cat ~/.local/state/pyefis/frame_monitor.json >> $OUT/log.txt 2>/dev/null
kill $(cat $OUT/feed.pid) 2>/dev/null
plog "$T0" | grep -E "frame (supervisor|monitor)|SVS|svs|screen" | cut -c1-200 > $OUT/journal.txt
echo DONE
