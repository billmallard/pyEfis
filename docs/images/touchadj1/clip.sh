#!/bin/sh
# TOUCHADJ1 bench clips (AER-9579). Runs ON the Beelink, with the branch
# staged by bench-deploy.sh --ref, inside the bench lock:
#   scp clip.sh pyefis@10.110.10.241:/tmp/ &&
#   ssh pyefis@10.110.10.241 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/clip.sh drag'
# Phases: drag | pads | frame. Input is xdotool on X11 (a left-button drag is
# what a finger on the touchscreen delivers once Qt synthesises the mouse
# events). The encoder keys are never written. Output: /tmp/touchadj1_<phase>.mp4
set -eu
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
PHASE=${1:-drag}
OUT=/tmp/touchadj1_$PHASE.mp4
X=xdotool

rec_start() {
    ffmpeg -loglevel error -y -f x11grab -framerate 20 -video_size 1920x1080 \
        -i :0 -c:v libx264 -preset ultrafast -pix_fmt yuv420p "$OUT" &
    REC=$!
    sleep 1
}
rec_stop() {
    sleep 1
    kill -INT $REC
    wait $REC || true
}
# drag from (x,y) by (dx,dy) px in n moves, 25 ms apart
drag() {
    x=$1; y=$2; dx=$3; dy=$4; n=$5
    $X mousemove $x $y mousedown 1
    i=1
    while [ $i -le $n ]; do
        $X mousemove $((x + dx * i / n)) $((y + dy * i / n))
        sleep 0.025
        i=$((i + 1))
    done
}
away() { $X mousemove 850 1050 click 1; sleep 0.8; }

case $PHASE in
frame)
    $X mousemove 1065 630 click 1
    sleep 1.2
    ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 \
        -frames:v 1 /tmp/touchadj1_frame.png
    away
    ;;
drag)
    rec_start
    # Heading bug: first touch takes focus only, then drag up 6 steps
    # (4 mm = 16 px a step on this 477 mm wide panel), back down 9.
    $X mousemove 567 677 click 1; sleep 1.0
    drag 567 677 0 -100 40; sleep 0.6
    drag 567 577 0 145 50; $X mouseup 1; sleep 1.0
    away
    # A swipe across an UNFOCUSED value changes nothing (it only focuses).
    drag 1065 77 0 -60 20; $X mouseup 1; sleep 1.0
    # Selected altitude, now focused: sideways = outer ring (coarse), then
    # up = inner (fine).
    drag 1065 77 70 0 30; $X mouseup 1; sleep 0.8
    drag 1065 77 0 -40 20; $X mouseup 1; sleep 1.0
    away
    rec_stop
    ;;
pads)
    : "${PADS:?set PADS='upx upy downx downy oupx oupy pushx pushy'}"
    set -- $PADS
    rec_start
    $X mousemove 1065 630 click 1; sleep 1.2
    $X mousemove $1 $2 click 1; sleep 0.4
    $X click 1; sleep 0.4
    $X click 1; sleep 0.8
    $X mousemove $3 $4 click 1; sleep 0.8
    # hold + : press, then fixed-rate repeat
    $X mousemove $1 $2 mousedown 1; sleep 1.6; $X mouseup 1; sleep 0.8
    $X mousemove $5 $6 click 1; sleep 0.8
    # PUSH: the knob push ends the edit
    $X mousemove $7 $8 click 1; sleep 1.2
    rec_stop
    ;;
esac
