#!/bin/sh
# Phase E, margin for screen changes: every screen twice through the system
# menu's Screens page (key S does not reach the Pi's keybindings), monitor armed.
set -u
. ~/bench-scratch/aer7482/common.sh
OUT=$B/E_screens; rm -rf $OUT; mkdir -p $OUT
up() { cut -d' ' -f1 /proc/uptime; }
mark() { echo "$(up) $*" >> $OUT/actions.txt; }
T0=$(date '+%Y-%m-%d %H:%M:%S')
cp ~/.local/state/pyefis/frame_monitor_stats.json $OUT/stats_before.json
feed 330
sleep 3
menu() { $PY $B/fixio.py w SYSMENU 1 >/dev/null; sleep 0.3; $PY $B/fixio.py w SYSMENU 0 >/dev/null; sleep 0.8; }
go() { # go NAME X Y : menu -> Screens -> button at (X,Y)
  menu; $PY $B/evin.py slam:tr move:-280,170 click sleep:0.8 slam:tr move:$(( $2 - 1919 )),$3
  mark "show $1"; $PY $B/evin.py click; sleep 6; grab "E_$1_$4"
}
for round in 1 2; do
  go SIXPACK 1107 67 $round
  go PFD 1637 67 $round
  go PFD_AI_ONLY 1107 119 $round
  go RADIO 1637 119 $round
  go EMS 1107 169 $round
  go EMS2 1637 169 $round
  go MAP_CTL_TEST 1107 220 $round
done
mark end
cp ~/.local/state/pyefis/frame_monitor_stats.json $OUT/stats_end.json
echo "pid=$(mainpid) restarts=$(restarts)" >> $OUT/log.txt
kill $(cat $OUT/feed.pid) 2>/dev/null
plog "$T0" | grep -E "frame (supervisor|monitor)|system menu|SVSGL|heightmap" | cut -c1-200 > $OUT/journal.txt
echo DONE
