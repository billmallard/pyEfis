#!/bin/sh
# CRSVAR3 (AER-9721), PTURN2's hold.sh (AER-9686), MISSHDG1's bench_hold.sh with the kiosk's screens: on the
# Beelink, under the bench lock for the whole flight.
#   setsid nohup flock -w 420 /tmp/pyefis-bench.lock sh hold.sh RUN_DIR &
# - keeps the bench gateway's flight plan state aside (RUN/fpl.before.json);
# - marks the bench held in ~/.bench-session, if nothing else held it;
# - from GO, every ~16 s: taps the kiosk's Map tab, scrot, then Radio, then
#   Flight Plan (RUN/kiosk/m_*.png, r_*.png, f_*.png, with the bus row at
#   each in *.json);
# - at DONE, FAILED or STOP, or 3,000 s after the lock: the kiosk back on its
#   Flight Plan tab (where it was), fixgw stopped, the state file put back,
#   fixgw started, ~/.bench-session removed if it was ours. RUN/RESTORED.
set -u
RUN=$(cd "${1:?run dir}" && pwd)
ST=$HOME/makerplane/fixgw/config/flightplan_state.json
export DISPLAY=:0
say() { echo "$(date -u +%FT%TZ) $*" >> "$RUN/hold.log"; }
tap() { xdotool mousemove "$1" "$2"; sleep .2; xdotool mousedown 1; sleep .1; xdotool mouseup 1; }
ended() { [ -f "$RUN/DONE" ] || [ -f "$RUN/FAILED" ] || [ -f "$RUN/STOP" ]; }
say "lock held"
if [ -f "$ST" ]; then cp -p "$ST" "$RUN/fpl.before.json"; md5sum "$ST" > "$RUN/fpl.before.md5"; else : > "$RUN/fpl.before.none"; fi
OURS=""
if [ ! -f "$HOME/.bench-session" ]; then
  printf 'owner=AVIONICS (xplane-bench coupled flight)\nissue=AER-9721\nuntil=%s\n' "$(date -u -d '+60 min' +%FT%TZ)" > "$HOME/.bench-session"
  OURS=1
fi
scrot -o "$RUN/kiosk_before.png"
touch "$RUN/LOCKED"
T0=$(date +%s)
mkdir -p "$RUN/kiosk"
n=0
while ! ended; do
  [ $(( $(date +%s) - T0 )) -gt 3000 ] && { say "deadline: stopping"; touch "$RUN/STOP"; break; }
  if [ -f "$RUN/GO" ]; then
    n=$((n+1)); i=$(printf %03d $n)
    tap 1282 15; sleep 2; scrot -o "$RUN/kiosk/m_$i.png"; tail -1 "$RUN/fix.jsonl" > "$RUN/kiosk/m_$i.json" 2>/dev/null
    tap 1485 15; sleep 2; scrot -o "$RUN/kiosk/r_$i.png"; tail -1 "$RUN/fix.jsonl" > "$RUN/kiosk/r_$i.json" 2>/dev/null
    tap 1350 15; sleep 2; scrot -o "$RUN/kiosk/f_$i.png"; tail -1 "$RUN/fix.jsonl" > "$RUN/kiosk/f_$i.json" 2>/dev/null
    sleep 7
  else
    sleep 2
  fi
done
say "flight ended: $(ls "$RUN" | tr '\n' ' ')"
tap 1350 15
sleep 3
sudo systemctl stop fixgw.service
if [ -f "$RUN/fpl.before.json" ]; then cp -p "$RUN/fpl.before.json" "$ST"; else rm -f "$ST"; fi
md5sum "$ST" > "$RUN/fpl.restored.md5" 2>/dev/null
sudo systemctl start fixgw.service
i=0
until python3 -c "import socket; socket.create_connection(('127.0.0.1', 3490), 2).close()" 2>/dev/null; do
  i=$((i+1)); [ $i -gt 90 ] && { say "netfix did not answer after the restore"; break; }; sleep 1
done
say "fixgw up with the bench's own plan: $(cat "$RUN/fpl.restored.md5")"
[ -n "$OURS" ] && rm -f "$HOME/.bench-session"
sleep 20
tap 1350 15
sleep 2
scrot -o "$RUN/kiosk_after.png"
touch "$RUN/RESTORED"
