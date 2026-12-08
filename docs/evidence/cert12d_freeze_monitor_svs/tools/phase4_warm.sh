#!/bin/sh
# Phase 4 (A/B for phase 1): warm restart (page cache kept), then the same
# first visits: PFD, PFD_AI_ONLY, RADIO, EMS. Separates cold-cache cost from
# the per-screen build cost.
set -u
. ~/bench-scratch/aer7495/common.sh
OUT=$B/P4_warm; rm -rf $OUT; mkdir -p $OUT
T0=$(date '+%Y-%m-%d %H:%M:%S')
feed orbit 300
sleep 3
rm -f ~/.local/state/pyefis/frame_monitor_stats.json
mark "restart (warm)"
systemctl --user restart pyefis.service
if wait_armed 150; then mark "ARMED"; else mark "NOT ARMED after 150 s"; fi
snap armed; SETTLE=10
svs_pfd W; svs_ai W
go RADIO 1637 119 W; go EMS 1107 169 W
mark end; snap end
echo "pid=$(mainpid) restarts=$(restarts)" >> $OUT/log.txt
cat ~/.local/state/pyefis/frame_monitor.json >> $OUT/log.txt 2>/dev/null
kill $(cat $OUT/feed.pid) 2>/dev/null
plog "$T0" | grep -E "frame (supervisor|monitor)|SVSGL|heightmap|Traceback" | cut -c1-220 > $OUT/journal.txt
echo DONE
