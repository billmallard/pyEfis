#!/bin/sh
set -u
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
T="python3 /tmp/touchadj1_touch.py"
O=/tmp/touchadj1_run5; mkdir -p $O; LOG=$O/log.txt; : > $LOG
python3 - <<'PY' &
import socket, time
s = socket.create_connection(("127.0.0.1", 3490))
end = time.time() + 9
while time.time() < end:
    s.sendall(b"@wIAS;100\n@wIASSEL;100\n" if time.time() < end - 8.5 else b"@wIAS;100\n")
    time.sleep(0.2)
PY
FEED=$!
sleep 1.5
$T read IAS IASSEL >> $LOG
$T tap 202 82; sleep 0.6
$T dragshot 202 82 0 -50 $O/04_iassel_drag.png; sleep 0.5
$T read IASSEL >> $LOG
$T tap 850 1050
wait $FEED
