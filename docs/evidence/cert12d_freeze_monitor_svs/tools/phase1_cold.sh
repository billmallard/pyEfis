#!/bin/sh
# Phase 1: cold start (page cache dropped, pyEfis restarted), boot onto
# MAP_CTL_TEST, wait for ARMED, then the first switch to each other SVS screen.
set -u
. ~/bench-scratch/aer7495/common.sh
OUT=$B/P1_cold; rm -rf $OUT; mkdir -p $OUT
T0=$(date '+%Y-%m-%d %H:%M:%S')
feed orbit 420
sleep 3
rm -f ~/.local/state/pyefis/frame_monitor_stats.json
mark "drop page cache + restart"
sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
systemctl --user restart pyefis.service
if wait_armed 150; then mark "ARMED"; else mark "NOT ARMED after 150 s"; fi
snap armed; grab P1_boot_MAP_CTL_TEST
SETTLE=10
svs_pfd P1; snap after_pfd
svs_ai P1; snap after_ai
go SIXPACK 1107 67 P1
svs_map P1; snap end
mark end
echo "pid=$(mainpid) restarts=$(restarts)" >> $OUT/log.txt
cat ~/.local/state/pyefis/frame_monitor.json >> $OUT/log.txt 2>/dev/null
kill $(cat $OUT/feed.pid) 2>/dev/null
plog "$T0" | grep -E "frame (supervisor|monitor)|SVSGL|heightmap|Traceback|SVS" | grep -v "not declared" | cut -c1-220 > $OUT/journal.txt
echo DONE
