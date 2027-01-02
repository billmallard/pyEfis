#!/bin/sh
# FAFIF1 bench run, on the Beelink:
#   setsid timeout 2400 flock -o -w 300 /tmp/pyefis-bench.lock sh run.sh RUN PYEFIS_TREE
# Keeps the gateway's flight plan state aside and marks the bench held; the
# fly.py airplane starts frozen, load.py loads the approach from PYEFIS_TREE,
# then GO; shots.sh photographs the kiosk's Map and Flight Plan tabs every
# ~20 s. At the end the state file is put back and fixgw restarted.
set -u
D=$(cd "$1" && pwd); TREE=$(cd "$2" && pwd); PY=$HOME/pyefis-venv/bin/python
ST=$HOME/makerplane/fixgw/config/flightplan_state.json; H=$(cd "$(dirname "$0")" && pwd)
say() { echo "$(date -u +%FT%TZ) $*" >> "$D/run.log"; }
cp -p "$ST" "$D/fpl.before.json"; md5sum "$ST" > "$D/fpl.before.md5"
printf 'owner=AVIONICS (FAFIF1 simulated approach)\nissue=AER-9720\nuntil=%s\n' "$(date -u -d '+40 min' +%FT%TZ)" > ~/.bench-session
touch "$D/LOCKED"; say "lock held"
export DISPLAY=:0; scrot -o "$D/kiosk_before.png"
(cd ~/src/fix-gateway && PYTHONPATH=src timeout 1800 $PY "$H/fly.py" "$D" > "$D/fly.log" 2>&1) &
FLY=$!
sleep 4
if timeout 150 $PY "$H/load.py" "$D" "$TREE" > "$D/load.log" 2>&1; then
  say "loaded: $(cat "$D/loaded.json" | tr -d '\n' | cut -c1-300)"
  touch "$D/GO"
  sh "$H/shots.sh" "$D" &
  wait $FLY
else
  say "load failed"; touch "$D/STOP"; wait $FLY
fi
[ -f "$D/DONE" ] || touch "$D/FAILED"
sleep 25
sudo systemctl stop fixgw.service; cp -p "$D/fpl.before.json" "$ST"; md5sum "$ST" > "$D/fpl.restored.md5"
sudo systemctl start fixgw.service
rm -f ~/.bench-session; say "restored: $(cat "$D/fpl.restored.md5")"
sleep 20; scrot -o "$D/kiosk_after.png"; touch "$D/RESTORED"
