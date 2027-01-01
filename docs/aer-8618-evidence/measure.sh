#!/bin/sh
# RND1a bench run (sim_follow --on-start hook, detached): the three round
# gauges as second processes beside the live pyEfis while X-Plane flies.
# Writes everything under $D/live. Commands are the evidence README's.
D=$HOME/bench-scratch/aer8618; L=$D/live; mkdir -p $L; cd $D
export DISPLAY=:0 QT_QPA_PLATFORM=xcb PYTHONPATH=$D/repo/src
PY=$HOME/pyefis-venv/bin/python
E=$D/repo/docs/aer-8618-evidence
log() { echo "$(date -u +%H:%M:%SZ) $*" >> $L/run.log; }
bus() { python3 - "$1" <<'PYEOF'
import socket, sys, time
s = socket.create_connection(("127.0.0.1", 3490), 5); s.settimeout(2)
for k in ["PITCH", "ROLL", "HEAD", "IAS", "ALT", "TACH1", "MAP1", "COURSE", "CDI"]:
    s.sendall(("@r" + k + "\n").encode()); time.sleep(0.05)
time.sleep(0.5)
open(sys.argv[1], "a").write(time.strftime("%H:%M:%SZ ", time.gmtime()) +
                             s.recv(8192).decode().replace("\n", " ") + "\n")
PYEOF
}
grab() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 $L/$1.png; bus $L/bus.log; }
MAIN=$(pgrep -f "bin/pyefis$" | head -1); XORG=$(pgrep -x Xorg | head -1)
log "start main=$MAIN xorg=$XORG"; sleep ${WARM:-120}; bus $L/bus.log
log "baseline: main alone"
sudo -n $PY $E/sample.py ${BASE:-60} main=$MAIN xorg=$XORG >> $L/sample.jsonl
set -- att 1440 0 hsi 1440 600 eng 960 600
while [ $# -gt 0 ]; do
  $PY $E/paint_probe.py $L/paint_$1.jsonl --config-file $D/cfg/round_$1.yaml \
      -geometry 480x480+$2+$3 > $L/round_$1.log 2>&1 &
  echo $! > $L/pid_$1; log "round $1 pid $(cat $L/pid_$1) at +$2+$3"; shift 3
done
sleep 6; grab boot
sleep ${SETTLE:-60}; log "with rounds"
sudo -n $PY $E/sample.py ${WITH:-120} main=$MAIN xorg=$XORG att=$(cat $L/pid_att) \
    hsi=$(cat $L/pid_hsi) eng=$(cat $L/pid_eng) >> $L/sample.jsonl
for i in 1 2 3; do grab live_$i; sleep 10; done
for g in att hsi eng; do kill -TERM $(cat $L/pid_$g) 2>/dev/null; done
sleep 5; for g in att hsi eng; do kill -9 $(cat $L/pid_$g) 2>/dev/null; done
log "after: main alone"
sudo -n $PY $E/sample.py ${BASE:-60} main=$MAIN xorg=$XORG >> $L/sample.jsonl
grab after; log "done"; touch $L/MEASURE_DONE
