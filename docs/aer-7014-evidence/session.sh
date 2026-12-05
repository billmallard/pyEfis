# AER-7014 (ADF3) sim-bench hooks for sim_follow.py.  sh session.sh start|stop
# start: run gateway.py (this fix-gateway branch: database, xplane plugin with
#        the ADF adapter on udp_in 49032, netfix on 127.0.0.1:3491) and
#        drive.py (this pyEfis branch, offscreen, on that bus), detached. The
#        bench's own fixgw, its config, its checkouts and pyEfis are not
#        touched and nothing restarts. Only the sim's ADF1 is driven.
# stop:  ask both to stop (drive.py puts the sim's ADF back), then kill them.
D=$(cd "$(dirname "$0")" && pwd)
PY=$HOME/pyefis-venv/bin/python
NAVAIDS=${NAVAIDS:-$HOME/makerplane-data/navaids/2613/navaids.sqlite}
XP=${XP:-10.110.10.167}
XP_PORT=${XP_PORT:-49000}
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$D/session.log"; }

case "$1" in
start)
    rm -f "$D/out/STOP"
    mkdir -p "$D/out"
    setsid sh -c "echo \$\$ > '$D/gateway.pid'; exec $PY '$D/gateway.py' '$D/fgw' '$D/out' --xp $XP --xp-port $XP_PORT --max-s 1800" \
        > "$D/gateway.out" 2>&1 < /dev/null &
    sleep 4
    setsid sh -c "echo \$\$ > '$D/drive.pid'; exec env QT_QPA_PLATFORM=offscreen $PY '$D/drive.py' '$D/pyefis' '$D/out' --navaids '$NAVAIDS' --xp $XP --xp-port $XP_PORT --max-s 1700" \
        > "$D/drive.out" 2>&1 < /dev/null &
    sleep 2
    say "start: gateway pid $(cat "$D/gateway.pid") fix-gateway $(cat "$D/fgw/HEAD_SHA"); drive pid $(cat "$D/drive.pid") pyEfis $(cat "$D/pyefis/HEAD_SHA")"
    ;;
stop)
    touch "$D/out/STOP"
    for p in drive gateway; do
        i=0
        while [ $i -lt 20 ] && kill -0 "$(cat "$D/$p.pid")" 2>/dev/null; do
            sleep 1; i=$((i + 1))
        done
        if kill -0 "$(cat "$D/$p.pid")" 2>/dev/null; then
            kill -TERM "$(cat "$D/$p.pid")"
            say "stop: $p did not stop in 20 s; killed"
        else
            say "stop: $p stopped by itself"
        fi
    done
    grep -E "ok:|FAILED|results|done" "$D/out/drive.log" | while read -r l; do say "drive: $l"; done
    ;;
esac
