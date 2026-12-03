# AER-7013 (ADF2) sim-bench hooks for sim_follow.py.  sh session.sh start|stop
# A second, read-only follower on ADF3's HGT session (AER-7014): ADF3 tunes and
# switches the sim's ADF; this run only watches.
# start: gateway.py (fix-gateway dev: database, xplane with the ADF adapter on
#        udp_in 49033, compute, netfix 127.0.0.1:3492) and hsi_watch.py (this
#        pyEfis branch's HSI, offscreen, on that bus), detached. The bench's own
#        fixgw, config, checkouts and pyEfis are not touched; nothing restarts.
# stop:  ask both to stop, then kill them.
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
    setsid sh -c "echo \$\$ > '$D/watch.pid'; exec env QT_QPA_PLATFORM=offscreen $PY '$D/hsi_watch.py' '$D/pyefis' '$D/out' --navaids '$NAVAIDS' --max-s 1750" \
        > "$D/watch.out" 2>&1 < /dev/null &
    sleep 2
    say "start: gateway pid $(cat "$D/gateway.pid") fix-gateway $(cat "$D/fgw/HEAD_SHA"); watch pid $(cat "$D/watch.pid") pyEfis $(cat "$D/pyefis/HEAD_SHA")"
    ;;
stop)
    touch "$D/out/STOP"
    for p in watch gateway; do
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
    say "stop: $(ls "$D"/out/hsi_*.png 2>/dev/null | wc -l) grabs, $(wc -l < "$D/out/hsi.csv" 2>/dev/null) hsi rows"
    ;;
esac
