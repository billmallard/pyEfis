#!/bin/sh
# Phase B (rerun), AFTER: GUI-thread-only hang with the monitor armed. No grab
# from the hang until the new pyEfis holds DRM master again (a root kmsgrab
# opened in that gap takes master and leaves the restarted pyEfis headless).
set -u
. ~/bench-scratch/aer7482/common.sh
OUT=$B/B_after; rm -rf $OUT; mkdir -p $OUT
T0=$(date '+%Y-%m-%d %H:%M:%S')
echo "pyEfis $(git -C ~/pyEfis rev-parse --short HEAD) $(git -C ~/pyEfis rev-parse --abbrev-ref HEAD)" > $OUT/log.txt
feed 240
if wait_armed 120; then echo "ARMED $(now)" >> $OUT/log.txt; else echo "NOT ARMED" >> $OUT/log.txt; fi
sleep 3
grab B0_live
echo "B0 $(drm)" >> $OUT/log.txt
P0=$(mainpid); R0=$(restarts)
gui_hang 20
for i in $(seq 1 100); do grep -q HANG_START $OUT/gdb.log 2>/dev/null && break; sleep 0.1; done
grep HANG_START $OUT/gdb.log >> $OUT/log.txt
sleep 1; grab B1_hang_1s
# from here to master regained: debugfs only
i=0; back=0
while [ $i -lt 240 ]; do
  d=$(drm); p=$(mainpid)
  echo "t=$(now) pid=$p restarts=$(restarts) $d" >> $OUT/timeline.txt
  case "$d" in *"plane=python"*) [ "$p" != "$P0" ] && [ "$p" != "0" ] && { back=1; break; } ;; esac
  sleep 0.25; i=$((i+1))
done
echo "BACK=$back $(now)" >> $OUT/log.txt
sleep 2; grab B2_back
sleep 10; grab B3_back_12s
wait_armed 90 && echo "REARMED $(now)" >> $OUT/log.txt
grab B4_rearmed
echo "pid $P0 -> $(mainpid), restarts $R0 -> $(restarts)" >> $OUT/log.txt
kill $(cat $OUT/feed.pid) 2>/dev/null
plog "$T0" | grep -E "frame (supervisor|monitor)" > $OUT/journal.txt
cp ~/.local/state/pyefis/frame_monitor*.json $OUT/ 2>/dev/null
echo DONE
