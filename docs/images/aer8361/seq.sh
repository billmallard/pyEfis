#!/bin/sh
# APTGT1 bench sequence (AER-8361): drive the live PFD, grab each step.
nf() { python3 -c "
import socket,sys,time
s=socket.create_connection(('127.0.0.1',3490)); f=s.makefile('rw')
for a in sys.argv[1:]:
    if a.startswith('@r'):
        f.write(a+'\n'); f.flush(); print(f.readline().strip())
    elif a=='sleep': time.sleep(0.3)
    else:
        f.write(a+'\n'); f.flush()
time.sleep(0.3)
" "$@"; }
grab() { sleep 1.5; DISPLAY=:0 ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 /tmp/aer8361_$1.png; }
nf "IASSEL;90.0" @rIASSEL @rAPVERT @rAPENG
grab 1_set
nf "TSBTN143;True" sleep "TSBTN143;False"
grab 2_focus
# inner knob: one wheel detent over the box (box centre ~ x=203, y=80)
DISPLAY=:0 xdotool mousemove 203 80 click 4
sleep 0.5; nf @rIASSEL
grab 3_knob
DISPLAY=:0 xdotool mousemove 960 560
nf "TSBTN140;True" sleep "TSBTN140;False" "IASSEL;0.0" @rIASSEL
grab 4_restored
