#!/bin/sh
# FUELC9 capture: a scratch pyEfis (offscreen, 1920x1080) on the stock EMS
# screen against the live fix-gateway; SIGUSR1 grab. Usage: cap.sh <on|off> <feed|nofeed> <out.png>
set -u
D=$HOME/bench-scratch/aer8178
FLAG=$1; FEED=$2; OUT=$3
C=$D/cfg-$FLAG
rm -rf $C; cp -r $D/pyEfis/src/pyefis/config $C
sed -i 's/^  defaultScreen: PFD/  defaultScreen: EMS/; s/^  #screenWidth: 1920/  screenWidth: 1920/; s/^  #screenHeight: 1080/  screenHeight: 1080/; s/^  screenFullSize: True/  screenFullSize: False/; s/^  #AuralEnabled: true/  AuralEnabled: false/' $C/main/default.yaml
grep -n "screenFullSize\|AuralEnabled\|defaultScreen\|^  screenWidth\|^  screenHeight" $C/main/default.yaml
if [ $FLAG = on ]; then V=true; else V=false; fi
printf 'enabled:\n  FUEL_COMPUTER: %s\n' $V > $C/preferences.yaml.custom
rm -f /tmp/pyefis_screenshot.png
cd $D
QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/pyEfis/src $HOME/pyefis-venv/bin/python -m pyefis.main --config-file $C/default.yaml > $D/run-$FLAG-$FEED.log 2>&1 &
P=$!
FP=""
if [ $FEED = feed ]; then
  $HOME/pyefis-venv/bin/python - <<'PY' &
import socket, time
s = socket.create_connection(("127.0.0.1", 3490))
end = time.time() + 45
while time.time() < end:
    s.sendall(b"FUELREMX;38.4\n")
    time.sleep(0.5)
PY
  FP=$!
fi
sleep 30
kill -USR1 $P; sleep 4
cp /tmp/pyefis_screenshot.png $D/$OUT && echo "saved $OUT"
kill $P; [ -n "$FP" ] && kill $FP 2>/dev/null
wait $P 2>/dev/null
tail -5 $D/run-$FLAG-$FEED.log
