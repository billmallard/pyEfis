#!/bin/sh
# Phase C, loop guard: a second freeze kill within 15 min. Expect the next start
# to come up disarmed, showing FREEZE MONITOR OFF, and never to arm. Then open the
# system menu from the bus (SYSMENU) to show the re-arm button.
set -u
. ~/bench-scratch/aer7482/common.sh
OUT=$B/C_loop; rm -rf $OUT; mkdir -p $OUT
T0=$(date '+%Y-%m-%d %H:%M:%S')
cat ~/.local/state/pyefis/frame_monitor.json > $OUT/state_before.json
feed 280
for i in $(seq 1 120); do plog "-70s" | grep -q "frame supervisor: armed" && break; sleep 1; done
echo "ARMED $(now)" >> $OUT/log.txt
P0=$(mainpid)
gui_hang 20
for i in $(seq 1 100); do grep -q HANG_START $OUT/gdb.log 2>/dev/null && break; sleep 0.1; done
grep HANG_START $OUT/gdb.log >> $OUT/log.txt
for i in $(seq 1 240); do
  d=$(drm); p=$(mainpid)
  case "$d" in *"plane=python"*) [ "$p" != "$P0" ] && [ "$p" != "0" ] && break ;; esac
  sleep 0.25
done
echo "BACK $(now) pid=$(mainpid) restarts=$(restarts)" >> $OUT/log.txt
cat ~/.local/state/pyefis/frame_monitor.json > $OUT/state_after.json
sleep 14; grab C1_disarmed_15s
sleep 50; grab C2_disarmed_65s
pgrep -af frame_supervisor.py >> $OUT/log.txt
$PY $B/fixio.py w SYSMENU 1 >> $OUT/log.txt; sleep 0.5; $PY $B/fixio.py w SYSMENU 0 >> $OUT/log.txt
sleep 2; grab C3_menu
kill $(cat $OUT/feed.pid) 2>/dev/null
plog "$T0" | grep -E "frame (supervisor|monitor)|system menu" > $OUT/journal.txt
echo DONE
