#!/bin/sh
# AER-8360 bench check: VS SEL / IAS SEL from a non-autopilot tab.
# usage: run.sh <tag>   (frames land in ~/bench-scratch/aer8360/)
T=$1; O=$HOME/bench-scratch/aer8360; mkdir -p $O
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
NF="python3 $HOME/bench-scratch/aer8360_nf.py"
G=$(xdotool getdisplaygeometry | tr ' ' x)
grab() { ffmpeg -loglevel error -y -f x11grab -video_size $G -i :0 -frames:v 1 $O/$T-$1.png; }
VS0=$($NF @rVSSEL | cut -d';' -f2); IAS0=$($NF @rIASSEL | cut -d';' -f2)
echo "start VSSEL=$VS0 IASSEL=$IAS0 geometry=$G"
grab 0-start
$NF "@wTSBTN142;1" "@wTSBTN142;0" >/dev/null; sleep 1.5
grab 1-vssel-pressed
$NF "@wENC3;1" >/dev/null; sleep 1
echo "after VS SEL + 1 detent: $($NF @rVSSEL)"
grab 2-vssel-turned
$NF "@wTSBTN143;1" "@wTSBTN143;0" >/dev/null; sleep 1.5
$NF "@wENC3;1" >/dev/null; sleep 1
echo "after IAS SEL + 1 detent: $($NF @rIASSEL)"
grab 3-iassel-turned
$NF "@wTSBTN140;1" "@wTSBTN140;0" "@wVSSEL;$VS0" "@wIASSEL;$IAS0" >/dev/null
echo "restored: $($NF @rVSSEL @rIASSEL | tr '\n' ' ')"
