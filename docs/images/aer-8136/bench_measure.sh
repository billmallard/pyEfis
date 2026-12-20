#!/bin/sh
# AER-8136 (BTNPERF1) bench measurement on the Beelink. Run by path, one phase
# per call:  sh measure.sh <phase> <tag> [seconds]
#   stock      - stock EMS button files in place (backs up the interim ones)
#   interim    - put the interim (CHT/EGT-less) files back
#   measure    - sample pyEfis CPU every 5 s for [seconds], py-spy 20 s at 50 Hz,
#                and the frame monitor's journal lines since the phase began
#   annun      - lower EGT11's highAlarm below its value, screenshot, restore
set -u
OUT=~/bench-scratch/aer8136
mkdir -p $OUT
CFG=~/makerplane/pyefis/config/buttons
BAK=bak-20261214-230546-cpu
SPY=~/pyefis-venv/bin/py-spy
phase=$1; tag=${2:-x}; secs=${3:-120}

pid() { pgrep -f "pyefis-venv/bin/pyefis$" | head -1; }

fixr() { python3 - "$@" <<'EOF'
import socket, sys, time
s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
for k in sys.argv[1:]:
    s.sendall(k.encode() + b"\n")
time.sleep(0.5)
print(s.recv(8000).decode().strip())
EOF
}

case $phase in
stock)
    for f in screen-ems-pfd.yaml screen-ems2-pfd.yaml; do
        [ -f $CFG/$f.interim-aer8136 ] || cp -p $CFG/$f $CFG/$f.interim-aer8136
        cp -p $CFG/$f.$BAK $CFG/$f
        grep -c "CHT1\|EGT1" $CFG/$f
    done ;;
interim)
    for f in screen-ems-pfd.yaml screen-ems2-pfd.yaml; do
        cp -p $CFG/$f.interim-aer8136 $CFG/$f
        grep -c "CHT1\|EGT1" $CFG/$f
    done ;;
measure)
    start=$(date -u '+%Y-%m-%d %H:%M:%S')
    echo "start $start pid=$(pid) $(git -C ~/src/pyEfis log --oneline -1)"
    fixr "@rEGT11" "@rCHT11" "@rTACH1"
    n=$((secs / 5)); i=0; spied=0
    : > $OUT/$tag.cpu
    while [ $i -lt $n ]; do
        p=$(pid)
        if [ -n "$p" ]; then
            # %CPU over the last 5 s, from /proc ticks
            t0=$(awk '{print $14+$15}' /proc/$p/stat 2>/dev/null); sleep 5
            t1=$(awk '{print $14+$15}' /proc/$p/stat 2>/dev/null)
            if [ -n "$t0" ] && [ -n "$t1" ]; then
                echo "$(date -u +%H:%M:%S) $p $(( (t1 - t0) * 100 / (5 * $(getconf CLK_TCK)) ))" >> $OUT/$tag.cpu
            else
                echo "$(date -u +%H:%M:%S) $p gone" >> $OUT/$tag.cpu
            fi
        else
            echo "$(date -u +%H:%M:%S) - none" >> $OUT/$tag.cpu; sleep 5
        fi
        i=$((i + 1))
        if [ $spied = 0 ] && [ $i -ge 6 ] && [ -n "$(pid)" ]; then
            spied=1
            sudo -n $SPY record --pid $(pid) --duration 20 --rate 50 --format raw \
                --output $OUT/$tag.spy.raw --nonblocking >/dev/null 2>&1 &
        fi
    done
    wait
    echo "cpu samples: $(wc -l < $OUT/$tag.cpu)"
    awk '$3 ~ /^[0-9]+$/ {s+=$3; n++; if ($3>m) m=$3} END {if (n) printf "cpu mean %.0f%% max %d%% over %d samples\n", s/n, m, n}' $OUT/$tag.cpu
    grep -c "gone\|none" $OUT/$tag.cpu | sed 's/^/samples without pyEfis: /'
    journalctl --user -u pyefis --since "$start" --no-pager -o cat 2>/dev/null \
        | grep -i "frame monitor\|frame supervisor\|freeze\|stall" > $OUT/$tag.journal
    journalctl --since "$start" --no-pager -o cat 2>/dev/null \
        | grep -i "frame monitor\|frame supervisor\|freeze" >> $OUT/$tag.journal
    sort -u $OUT/$tag.journal | tail -20
    [ -f $OUT/$tag.spy.raw ] && sudo -n chown $(id -u) $OUT/$tag.spy.raw && \
        awk '{n=$NF; $NF=""; t+=n; if ($0 ~ /setStyleSheet/) ss+=n; if ($0 ~ /processConditions/) pc+=n; if ($0 ~ /dataChanged/ && $0 ~ /button/) dc+=n} END {printf "py-spy samples %d: Button.dataChanged %d, processConditions %d, setStyleSheet %d\n", t, dc, pc, ss}' $OUT/$tag.spy.raw
    ;;
annun)
    orig=$(fixr "@rEGT11.highAlarm" | sed 's/.*;//')
    fixr "@rEGT11"
    v=$(fixr "@rEGT11" | cut -d';' -f2 | cut -d. -f1)
    low=$((v - 50))
    echo "EGT11 highAlarm $orig -> $low"
    fixr "@wEGT11.highAlarm;$low"
    sleep 4
    fixr "@rEGT11"
    p=$(pid); rm -f /tmp/pyefis_screenshot.png
    ps -o args= -p $p
    kill -USR1 $p; sleep 6
    cp /tmp/pyefis_screenshot.png $OUT/$tag-red.png && echo "shot red"
    fixr "@wEGT11.highAlarm;$orig"
    sleep 4
    fixr "@rEGT11.highAlarm" "@rEGT11"
    rm -f /tmp/pyefis_screenshot.png; kill -USR1 $p; sleep 6
    cp /tmp/pyefis_screenshot.png $OUT/$tag-clear.png && echo "shot clear"
    ;;
esac
