#!/bin/sh
# Phase A, BEFORE (dev, no freeze monitor): block only pyEfis's GUI thread for
# 15 s while the synthetic feed keeps the bus moving. Expect: the glass freezes
# with good flags, the process stays up, systemd never restarts it.
set -u
. ~/bench-scratch/aer7482/common.sh
OUT=$B/A_before; rm -rf $OUT; mkdir -p $OUT
echo "pyEfis $(git -C ~/pyEfis rev-parse --short HEAD) $(git -C ~/pyEfis rev-parse --abbrev-ref HEAD)" > $OUT/log.txt
feed 75
sleep 15
grab A0_live
grab A0b_live
echo "threads_before $(threads)" >> $OUT/log.txt
gui_hang 15
# wait for gdb to actually start the hang
for i in $(seq 1 100); do grep -q HANG_START $OUT/gdb.log 2>/dev/null && break; sleep 0.2; done
grep HANG_START $OUT/gdb.log >> $OUT/log.txt
sleep 1; grab A1_hang_1s
sleep 2; grab A3_hang_3s
echo "threads_mid $(threads)" >> $OUT/log.txt
sleep 3; grab A6_hang_6s
sleep 4; grab A10_hang_10s
echo "threads_late $(threads)" >> $OUT/log.txt
wait $(cat $OUT/gdb.pid) 2>/dev/null
echo "HANG_END $(now)" >> $OUT/log.txt
sleep 3; grab A_after_3s
kill $(cat $OUT/feed.pid) 2>/dev/null
cat $OUT/gdb.log >> $OUT/log.txt
journalctl --user -u pyefis.service --since "-3min" --no-pager | tail -20 > $OUT/journal.txt
echo DONE
