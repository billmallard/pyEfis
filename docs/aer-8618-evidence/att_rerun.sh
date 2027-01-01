#!/bin/sh
# Second ATT run in the same session: ATT alone beside the live pyEfis.
D=$HOME/bench-scratch/aer8618; L=$D/live_att2; mkdir -p $L; cd $D
export DISPLAY=:0 QT_QPA_PLATFORM=xcb PYTHONPATH=$D/repo/src
PY=$HOME/pyefis-venv/bin/python; E=$D/repo/docs/aer-8618-evidence
MAIN=$(pgrep -f "bin/pyefis$" | head -1); XORG=$(pgrep -x Xorg | head -1)
$PY $E/paint_probe.py $L/paint_att.jsonl --config-file $D/cfg/round_att.yaml \
    -geometry 480x480+1440+0 > $L/round_att.log 2>&1 &
P=$!; echo $P > $L/pid_att; echo "$(date -u +%H:%M:%SZ) att pid $P" >> $L/run.log
sleep 45
sudo -n $PY $E/sample.py 60 main=$MAIN xorg=$XORG att=$P >> $L/sample.jsonl
for i in 1 2 3; do ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 $L/live_$i.png; sleep 5; done
kill -TERM $P; sleep 4; kill -9 $P 2>/dev/null
echo "$(date -u +%H:%M:%SZ) done" >> $L/run.log
