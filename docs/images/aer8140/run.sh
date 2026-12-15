#!/bin/sh
# AER-8140 bench walk: from the PFD with the Map tab showing, pulse each
# Tessera flight plan launcher key over the FIX bus, grab, turn the knob, grab.
export DISPLAY=:0
FX=~/pyefis-venv/bin/fixgwc
D=~/bench-scratch/aer8140
grab() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 "$D/$1.png"; }
w() { $FX --execute "write $1 $2" >/dev/null 2>&1; }
for n in 44 45 46 47 48 49; do
  xdotool mousemove 1283 13 click 1; sleep 3
  grab "k${n}-0before"
  w TSBTN1$n 1; sleep 0.3; w TSBTN1$n 0; sleep 3
  grab "k${n}-1after"
  w ENC3 1; sleep 0.3; w ENC3 0; sleep 0.3; w ENC3 1; sleep 0.3; w ENC3 0; sleep 3
  grab "k${n}-2knob"
done
xdotool mousemove 1283 13 click 1; sleep 2
grab final
echo done
