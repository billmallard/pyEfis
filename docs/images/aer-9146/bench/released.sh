#!/bin/sh
# The released half: X-Plane's own trim commands, a frame before and after each.
D=$HOME/bench-scratch/aer9146; cd $D
PY=$HOME/pyefis-venv/bin/python
C=sim/flight_controls
sh grab.sh 20-released-start
$PY xp.py cmnd $C/pitch_trim_up 8; sh grab.sh 21-after-pitch-trim-up
$PY xp.py cmnd $C/pitch_trim_down 8; sh grab.sh 22-after-pitch-trim-down
$PY xp.py cmnd $C/aileron_trim_right 5; sh grab.sh 23-after-aileron-trim-right
$PY xp.py cmnd $C/rudder_trim_left 5; sh grab.sh 24-after-rudder-trim-left
