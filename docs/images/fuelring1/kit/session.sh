# AER-8789 (FUELRING1) sim-bench hooks for sim_follow.py.  sh session.sh start|stop
# start: fuelclimb.py, detached, aimed at the bench's own X-Plane (the address in
#        the bench gateway's xplane.yaml).  No gateway is started or touched.
# stop:  STOP marker, then end fuelclimb.py.
D=$(cd "$(dirname "$0")" && pwd)
PY=${PY:-python3}
# The bench's address lives in the site overlay (CFGOVL1, AER-8626); the shipped
# xplane.yaml under it says 127.0.0.1.
C=$HOME/makerplane/fixgw/config/connections
XP=${XP:-$(cat "$C/xplane.yaml.custom" "$C/xplane.yaml" 2>/dev/null | sed -n 's/^ *ipaddress: *\([0-9.]*\).*/\1/p' | head -1)}
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$D/session.log"; }
case "$1" in
start)
    rm -f "$D/STOP" "$D/FINISHED"
    [ -n "$XP" ] || { say "start: no X-Plane address"; exit 1; }
    setsid sh -c "echo \$\$ > '$D/fuelclimb.pid'; exec '$PY' '$D/fuelclimb.py' '$D' --xp '$XP'" > "$D/fuelclimb.out" 2>&1 < /dev/null &
    sleep 1
    say "start: fuelclimb.py pid $(cat "$D/fuelclimb.pid"), X-Plane $XP"
    ;;
stop)
    touch "$D/STOP"
    i=0
    while [ $i -lt 20 ] && kill -0 "$(cat "$D/fuelclimb.pid")" 2>/dev/null; do sleep 1; i=$((i + 1)); done
    kill -0 "$(cat "$D/fuelclimb.pid")" 2>/dev/null && kill -TERM "$(cat "$D/fuelclimb.pid")" && say "stop: fuelclimb.py killed"
    say "stop: $(grep -c '' "$D/fuel.jsonl" 2>/dev/null) rows; $(grep ' phase ' "$D/fuelclimb.log" 2>/dev/null | awk '{print $3}' | tr '\n' ' ')"
    ;;
esac
