#!/bin/sh
# Round HSI (readout_layout inside) beside the live pyEfis, X-Plane flying.
D=$HOME/bench-scratch/aer8618; L=$D/live_hsi_inside; R=$D/repo_inside
rm -rf $L $R; mkdir -p $L $R; tar xzf $D/head.tgz -C $R
cp $R/src/pyefis/config/screens/round/hsi.yaml $D/cfg/screens/round/hsi.yaml
export DISPLAY=:0 QT_QPA_PLATFORM=xcb PYTHONPATH=$R/src
PY=$HOME/pyefis-venv/bin/python; E=$R/docs/aer-8618-evidence
MAIN=$(pgrep -f "bin/pyefis$" | head -1); XORG=$(pgrep -x Xorg | head -1)
$PY $E/paint_probe.py $L/paint_hsi.jsonl --config-file $D/cfg/round_hsi.yaml \
    -geometry 480x480+1440+0 > $L/round_hsi.log 2>&1 &
P=$!; echo "$(date -u +%H:%M:%SZ) hsi pid $P" >> $L/run.log
sleep 30
sudo -n $PY $E/sample.py 60 main=$MAIN xorg=$XORG hsi=$P >> $L/sample.jsonl
for i in 1 2 3; do ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 $L/live_$i.png; sleep 5; done
kill -TERM $P; sleep 4; kill -9 $P 2>/dev/null
echo "$(date -u +%H:%M:%SZ) done" >> $L/run.log
