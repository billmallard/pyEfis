#!/bin/sh
# The kiosk's Map (1282,15) and Flight Plan (1350,15) tabs, every ~20 s, with
# the bus row at each shot, until DONE/FAILED; back on Map (where the kiosk was) at the end.
D=$1; export DISPLAY=:0; n=0
tap() { xdotool mousemove $1 $2; sleep .2; xdotool mousedown 1; sleep .1; xdotool mouseup 1; }
while [ ! -f $D/DONE ] && [ ! -f $D/FAILED ] && [ $n -lt 80 ]; do n=$((n+1)); i=$(printf %02d $n)
tap 1282 15; sleep 2; scrot -o $D/m$i.png; tail -1 $D/track.jsonl > $D/m$i.json
tap 1350 15; sleep 2; scrot -o $D/f$i.png; tail -1 $D/track.jsonl > $D/f$i.json; sleep 14; done
tap 1282 15
