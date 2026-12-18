#!/bin/sh
# AER-8362: drive the trend tape's VSSEL box by touch, knob and the Tessera VS SEL key.
F=~/pyefis-venv/bin/fixgwc
O=~/bench-scratch/aer8362
export DISPLAY=:0
r() { echo "$1 $($F --execute "read VSSEL" 2>&1 | tail -1)"; }
w() { $F --execute "write $1 $2" >/dev/null 2>&1; }
g() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 $O/$1.png; }
step() { w $1 $2; sleep 0.3; w $1 0; sleep 0.7; }
# start from a known target
w VSSEL 500; sleep 1; r start; g t0
# touch the box
xdotool mousemove 1153 153 click 1; sleep 1.5; g t1_touched
step ENC3 2; r after_inner_plus2; g t2_inner
step ENC4 -1; r after_outer_minus1; g t3_outer
w BTN3 true; sleep 0.3; w BTN3 false; sleep 1; r after_push_vs_failed; g t4_push
# release: touch elsewhere on the attitude area, then wait out the timeout
xdotool mousemove 600 700 click 1; sleep 11; g t5_released
step ENC3 1; r knob_after_release
# Tessera VS SEL: the key pyEfis binds to focus VSSEL
w TSBTN142 true; sleep 0.3; w TSBTN142 false; sleep 1.5; g k1_tessera
step ENC3 -3; r after_tessera_inner_minus3; g k2_inner
step ENC4 1; r after_tessera_outer_plus1; g k3_outer
xdotool mousemove 600 700 click 1; sleep 1
w VSSEL 0; sleep 1; r restored
