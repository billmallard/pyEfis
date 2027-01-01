#!/bin/sh
# KEYLATE1 (AER-8209) bench run on the Beelink. Usage: run.sh <variant>
#
# <variant> names a pyEfis src tree under $D/<variant>/src (dev, branch).
# A private fix-gateway (the bench's own install, a copy of its live config,
# port 3591, only NETFIX/SYSTEM/COMPUTE/ANNUNCIATE on) starts with c: 4. A
# scratch pyEfis (offscreen, 1920x1080) is built on a copy of the bench's live
# panel (screens/managed.yaml: CHT11-16, EGT11-16) against it. A feeder writes
# every cylinder's CHT and EGT twice a second. Then the gateway restarts with
# c: 6, and again with c: 4. A SIGUSR1 grab after each step. The live bench
# (pyefis.service, fixgw.service, their configs) is not touched.
set -u
V=$1
D=$HOME/bench-scratch/aer8209
PY=$HOME/pyefis-venv/bin/python
OUT=$D/out; mkdir -p $OUT
G=$D/fgw-cfg; P=$D/pyefis-cfg

gateway() {  # gateway <cylinders>
  sed -i "s/^  c: .*/  c: $1/" $G/preferences.yaml.custom
  # The profile's aircraft.ini sets cylinder 5 and 6 limits; a 4-cylinder
  # gateway refuses to start on them, so they go with c: 4.
  [ -f $G/init_data/aircraft.ini.c6 ] || \
    cp $G/init_data/aircraft.ini $G/init_data/aircraft.ini.c6
  if [ $1 = 4 ]; then
    grep -v -E "^(CHT|EGT)1[56]" $G/init_data/aircraft.ini.c6 \
      > $G/init_data/aircraft.ini
  else
    cp $G/init_data/aircraft.ini.c6 $G/init_data/aircraft.ini
  fi
  (cd $D; env -u INVOCATION_ID $HOME/pyefis-venv/bin/fixgw \
      --config-file $G/default.yaml >> $OUT/$V-fixgw.log 2>&1 &
   echo $! > $D/fgw.pid)
  for i in $(seq 1 60); do
    $PY -c "import socket; socket.create_connection(('127.0.0.1', 3591), 1)" \
      2>/dev/null && return 0
    sleep 0.5
  done
  echo "gateway did not open 3591"; return 1
}

grab() {  # grab <name>
  rm -f /tmp/pyefis_screenshot.png
  kill -USR1 $(cat $D/pyefis.pid); sleep 4
  cp /tmp/pyefis_screenshot.png $OUT/$V-$1.png && echo "saved $V-$1.png"
}

rm -f $OUT/$V-*.log
gateway 4 || exit 1

$PY - > $OUT/$V-feeder.log 2>&1 <<'PY' &
import socket, time
end = time.time() + 150
while time.time() < end:
    try:
        s = socket.create_connection(("127.0.0.1", 3591), 1)
        while time.time() < end:
            # In flight, so pyEfis boots the PFD, not the nav-data page.
            s.sendall(b"IAS;120\nGS;120\n")
            for c in range(1, 7):
                s.sendall(f"CHT1{c};{140 + 8 * c}\nEGT1{c};{600 + 20 * c}\n"
                          .encode())
            time.sleep(0.5)
    except OSError:
        time.sleep(0.5)
PY
echo $! > $D/feeder.pid

(cd $D; QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$V/src $PY -m pyefis.main \
    --config-file $P/default.yaml > $OUT/$V-pyefis.log 2>&1 &
 echo $! > $D/pyefis.pid)
sleep 35
grab 1-gateway-c4

kill $(cat $D/fgw.pid); sleep 3
gateway 6 || exit 1
sleep 20
grab 2-gateway-c6

kill $(cat $D/fgw.pid); sleep 3
gateway 4 || exit 1
sleep 20
grab 3-gateway-c4-again

kill $(cat $D/pyefis.pid) $(cat $D/feeder.pid) $(cat $D/fgw.pid) 2>/dev/null
sleep 3
grep -E "CHT1[56]|EGT1[56]|Traceback|Error" $OUT/$V-pyefis.log | head -20
