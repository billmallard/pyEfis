#!/bin/sh
# Radios need a live (not old) frequency to step from; with X-Plane off, keep
# COMSTDFREQ1 / NAV1STDFREQ fresh from a feeder for the length of the drags.
set -u
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
T="python3 /tmp/touchadj1_touch.py"
O=/tmp/touchadj1_run4; mkdir -p $O; LOG=$O/log.txt; : > $LOG
python3 - <<'PY' &
import socket, time
s = socket.create_connection(("127.0.0.1", 3490))
end = time.time() + 14
while time.time() < end:
    s.sendall(b"@wCOMSTDFREQ1;121.5\n@wNAV1STDFREQ;110.5\n")
    time.sleep(0.2)
PY
FEED=$!
sleep 1
$T tap 1485 14; sleep 1.2
$T read COMSTDFREQ1 NAV1STDFREQ >> $LOG
echo "== COM1 STBY" >> $LOG
$T tap 1374 229; sleep 0.6
$T dragshot 1374 229 0 -50 $O/16_com1stby_drag.png; sleep 1.0
$T read COMSTDFREQSET1 >> $LOG; $T tap 850 1050; sleep 0.6
echo "== NAV1 STBY" >> $LOG
$T tap 1329 575; sleep 0.6
$T dragshot 1329 575 0 -50 $O/17_nav1stby_drag.png; sleep 1.0
$T read NAV1STDFREQSET >> $LOG; $T tap 850 1050; sleep 0.6
wait $FEED
$T tap 1282 14; sleep 0.6
