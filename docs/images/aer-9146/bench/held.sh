#!/bin/sh
# The held half: each trim dataref stepped by DREF, a frame and the keys at each.
D=$HOME/bench-scratch/aer9146; cd $D
PY=$HOME/pyefis-venv/bin/python
E=sim/cockpit2/controls/elevator_trim; A=sim/cockpit2/controls/aileron_trim; Y=sim/cockpit2/controls/rudder_trim
sh grab.sh 10-held-start
for v in 0.2 0.4 0.6; do $PY xp.py dref $E $v; sleep 1.5; sh grab.sh 11-pitch-$v; done
for v in -0.3 -0.6; do $PY xp.py dref $E $v; sleep 1.5; sh grab.sh 12-pitch$v; done
$PY xp.py dref $E 0; sleep 1.5; sh grab.sh 13-pitch-0
$PY xp.py dref $A 0.5; sleep 1.5; sh grab.sh 14-roll-0.5
$PY xp.py dref $A -0.5; sleep 1.5; sh grab.sh 15-roll-minus0.5
$PY xp.py dref $A 0
$PY xp.py dref $Y 0.5; sleep 1.5; sh grab.sh 16-yaw-0.5
$PY xp.py dref $Y -0.5; sleep 1.5; sh grab.sh 17-yaw-minus0.5
$PY xp.py dref $Y 0; sleep 1.5; sh grab.sh 18-held-end
