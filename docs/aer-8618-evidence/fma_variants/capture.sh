#!/bin/sh
# Capture each prototype ATT face live beside the main pyEfis (X-Plane flying).
D=$HOME/bench-scratch/aer8618; R=$D/repo_proto; L=$D/live_fma; V=$R/docs/aer-8618-evidence/fma_variants
rm -rf $L; mkdir -p $L $D/cfg/screens/round
for k in ${VARIANTS:-A B C}; do cp $V/att_$k.yaml $D/cfg/screens/round/; cp $V/round_att_$k.yaml $D/cfg/; done
export DISPLAY=:0 QT_QPA_PLATFORM=xcb PYTHONPATH=$R/src
PY=$HOME/pyefis-venv/bin/python
for k in ${VARIANTS:-A B C}; do
  $PY -c "import sys; from pyefis.main import main; sys.argv[0]='pyefis'; main()" \
      --config-file $D/cfg/round_att_$k.yaml -geometry 480x480+1440+0 > $L/round_att_$k.log 2>&1 &
  P=$!; echo "$(date -u +%H:%M:%SZ) $k pid $P" >> $L/run.log
  sleep 40
  for i in 1 2 3; do ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 $L/${k}_$i.png; sleep 4; done
  kill -TERM $P; sleep 4; kill -9 $P 2>/dev/null
done
echo "$(date -u +%H:%M:%SZ) done" >> $L/run.log
