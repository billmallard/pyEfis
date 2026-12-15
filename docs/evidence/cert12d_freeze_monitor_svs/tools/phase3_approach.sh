#!/bin/sh
# Phase 3: KSBA RWY 07 approach and 200 ft low pass (#74 conditions) on one
# SVS screen: phase3_approach.sh PFD|PFD_AI_ONLY|MAP_CTL_TEST
set -u
. ~/bench-scratch/aer7495/common.sh
SCR=$1
OUT=$B/P3_$SCR; rm -rf $OUT; mkdir -p $OUT
T0=$(date '+%Y-%m-%d %H:%M:%S')
snap before
# park on the screen first, with a position near the start of the final
feed orbit 25; SETTLE=6
case $SCR in PFD) svs_pfd A;; PFD_AI_ONLY) svs_ai A;; MAP_CTL_TEST) svs_map A;; esac
sleep 8; kill $(cat $OUT/feed.pid) 2>/dev/null
mark "approach start"
feed approach 420
for t in 60 180 230 260 300 340; do   # 6 NM out .. 50 ft at threshold (240 s) .. low pass
  while [ $(( $(date +%s) - $(stat -c %Y $OUT/feed.pid) )) -lt $t ]; do sleep 1; done
  grab "A_${t}s"
done
while kill -0 $(cat $OUT/feed.pid) 2>/dev/null; do sleep 2; done
mark end; snap end
echo "pid=$(mainpid) restarts=$(restarts)" >> $OUT/log.txt
plog "$T0" | grep -E "frame (supervisor|monitor)|SVSGL|heightmap|Traceback" | cut -c1-220 > $OUT/journal.txt
echo DONE
