#!/bin/sh
# AER-8332 (BRF16): the two disconnect cells on the Pi 5's own glass (eglfs,
# V3D), grabbed from the live scanout with kmsgrab.
#
# Run on the Pi after `bench-deploy.sh --ref aer-8332/brf16-disc-by-cause
# --bench pi5` (pyEfis on this branch, fix-gateway on dev with APDISCSRC) and
# with the strip added to the live default screen (see README.md). No
# autopilot source runs on the Pi, so this script is the source: it writes the
# AFC1 state keys and APDISCSRC over netfix (127.0.0.1:3490) twice a second, so
# they stay fresh, and holds each state long enough to grab it:
#
#   engaged   AP and YD on, HDG/GPS, VS +500/ALT
#   pilot     APENG False, APDISC True, APDISCSRC PILOT  (the amber AP)
#   auto      APENG False, APDISC True, APDISCSRC AUTO   (the red AP)
#
# Eight frames 0.25 s apart per state cover both blink phases. When it ends
# the keys go stale, so the strip shows NO AP DATA until pyEfis restarts:
# restore the screen file and the bench afterwards (README.md).
set -u
D=${D:-$HOME/bench-scratch/aer8332-pi}
mkdir -p "$D"
PY=python3

feed() {  # feed <seconds> KEY=VALUE ...
    $PY - "$@" <<'PY'
import socket, sys, time
dur = float(sys.argv[1])
pairs = [a.split("=", 1) for a in sys.argv[2:]]
s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
f = s.makefile("rwb")
t0 = time.time()
while time.time() - t0 < dur:
    for k, v in pairs:
        f.write(("@w%s;%s\n" % (k, v)).encode())
    f.flush()
    time.sleep(0.5)
PY
}

grab() {  # grab <name>: eight frames of the live scanout, 0.25 s apart
    for i in 1 2 3 4 5 6 7 8; do
        for fmt in bgr0 rgb565le; do
            sudo -n ffmpeg -loglevel error -y -device /dev/dri/card1 -f kmsgrab -i - \
                -frames:v 1 -vf "hwdownload,format=$fmt" "$D/$1_$i.png" 2>/dev/null && break
        done
        sleep 0.25
    done
    echo "$(date -u +%FT%TZ) grabbed $1"
}

# Bools as 1/0. On a disconnect the cause is written before APDISC, the
# order the source uses (fix-gateway APDISC1: APDISC commits the pair).
ENGAGED="APENG=1 YDENG=1 APLAT=HDG APLATARM=GPS APVERT=VS APVERTARM=ALT APALTCAP=0 VSSEL=500 APDISCSRC= APDISC=0"
DISC="APENG=0 YDENG=1 APLAT= APLATARM= APVERT= APVERTARM= APALTCAP=0 VSSEL=500"

echo "$(date -u +%FT%TZ) pyEfis $(git -C ~/pyEfis rev-parse --short HEAD) fix-gateway $(git -C ~/fix-gateway rev-parse --short HEAD)"
feed 4 $ENGAGED
feed 7 $ENGAGED & sleep 1; grab engaged; wait
feed 2 $DISC APDISCSRC=PILOT APDISC=1
feed 7 $DISC APDISCSRC=PILOT APDISC=1 & sleep 1; grab pilot; wait
feed 3 $ENGAGED
feed 2 $DISC APDISCSRC=AUTO APDISC=1
feed 7 $DISC APDISCSRC=AUTO APDISC=1 & sleep 1; grab auto; wait
feed 3 $DISC APDISC=0 APDISCSRC=
echo "$(date -u +%FT%TZ) done"
