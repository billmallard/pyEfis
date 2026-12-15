#!/bin/sh
# Phase 2: every screen twice through the system menu, monitor armed, orbit at 1000 ft.
set -u
. ~/bench-scratch/aer7495/common.sh
OUT=$B/P2_screens; rm -rf $OUT; mkdir -p $OUT
T0=$(date '+%Y-%m-%d %H:%M:%S')
snap before
feed orbit 330
sleep 3
for r in 1 2; do
  go SIXPACK 1107 67 R$r
  svs_pfd R$r
  svs_ai R$r
  go RADIO 1637 119 R$r
  go EMS 1107 169 R$r
  go EMS2 1637 169 R$r
  svs_map R$r
done
mark end; snap end
echo "pid=$(mainpid) restarts=$(restarts)" >> $OUT/log.txt
kill $(cat $OUT/feed.pid) 2>/dev/null
plog "$T0" | grep -E "frame (supervisor|monitor)|SVSGL|heightmap|Traceback" | cut -c1-220 > $OUT/journal.txt
echo DONE
