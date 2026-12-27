#!/bin/sh
# MEMSTALL2 (AER-9081): memstall.sh against a checkout with FIXCOAL1, with
# the config tree as an argument so the same revision can run with
# FixCoalesce on and off.  Run under the bench lock, by path, with
# pyefis.service stopped and labwc up (up.sh).
#   memstall2.sh <tag> <feed Hz, 0 = none> <cfg dir> [warm s] [load s] [post s]
set -u
TAG=$1 FEED=$2 CFG=$3 WARM=${4:-60} LOAD=${5:-90} POST=${6:-60}
B=$HOME/bench-scratch/aer9081 REPO=$HOME/bench-scratch/aer9081/pyEfis
PY=$HOME/pyEfis/.venv/bin/python T=$REPO/tools/dual_display_bench.py
D=$B/runs/$TAG
U=memstall-$TAG-$(date +%s)
mkdir -p $D/state
exec > $D/run.log 2>&1
echo "== $TAG feed=$FEED cfg=$CFG warm=$WARM load=$LOAD post=$POST $(date -Is) rev $(git -C $REPO rev-parse --short HEAD)"
vcgencmd measure_temp; vcgencmd get_throttled
systemd-run --user --quiet --unit=$U -p WorkingDirectory=$REPO -p Restart=on-failure -p RestartSec=3 \
  --setenv=DDB_OUT=$D/probe.jsonl --setenv=DDB_FEED_FLAG=$D/feed.live \
  --setenv=XDG_STATE_HOME=$D/state --setenv=PYTHONPATH=$REPO/src \
  --setenv=QT_QPA_PLATFORM=wayland --setenv=WAYLAND_DISPLAY=wayland-0 \
  --setenv=XDG_RUNTIME_DIR=/run/user/$(id -u) --setenv=QT_WAYLAND_DISABLE_WINDOWDECORATION=1 \
  --setenv=DDB_CONFIG=$B/$CFG/default.yaml --setenv=DDB_MAIN_OUTPUT=HDMI-A-2 \
  --setenv=DDB_SECOND=SIXPACK --setenv=DDB_SECOND_OUTPUT=HDMI-A-1 --setenv=DDB_SECOND_GEOM=1920x1080 \
  $PY $T probe
echo "unit $U"
pid() { systemctl --user show $U -p MainPID --value; }
TOT=$((WARM + LOAD + POST))
if [ "$FEED" != 0 ]; then
  timeout $((TOT + 20)) $PY $T feed $TOT --hz $FEED --keys all > $D/feed.log 2>&1 &
fi
python3 $HOME/bench-scratch/aer8915/sampler.py $TOT "dual_display_bench.py probe" > $D/samples.jsonl 2> $D/sampler.err &
SP=$!
sleep $WARM
touch $D/feed.live
echo "pid_before_load $(pid)"
journalctl --user -u $U --no-pager -o cat | grep -E "frame (monitor|supervisor)|supervisor" | tail -5
echo "load_start $(date +%s.%N)"
timeout $((LOAD + 10)) $PY $T membw $LOAD --threads 2 > $D/membw.log 2>&1 &
BW=$!
while kill -0 $BW 2>/dev/null; do
  sleep 3
  p=$(pid); [ "${p:-0}" -gt 0 ] 2>/dev/null || { echo "$(date +%s.%N) no pid"; continue; }
  { echo "=== $(date +%s.%N) pid $p"
    timeout 15 $HOME/pyefis-data-venv/bin/py-spy dump --native --pid $p 2>&1 | awk -v P=$p '/^Thread/{m=($2==P); n=0} m && n<60 {print; n++}'
    printf "wchan %s state %s\n" "$(cat /proc/$p/wchan)" "$(cut -d' ' -f3 /proc/$p/stat)"; } >> $D/stacks.txt
done
echo "load_end $(date +%s.%N)"
wait $SP
rm -f $D/feed.live
echo "pid_after $(pid) NRestarts=$(systemctl --user show $U -p NRestarts --value) $(systemctl --user is-active $U)"
journalctl --user -u $U --no-pager -o short-unix > $D/journal.txt
grep -E "frame (monitor|supervisor)|supervisor|Started|Stopped|Main process|Scheduled restart" $D/journal.txt | tail -20
echo "FixCoalesce in cfg: $(grep FixCoalesce $B/$CFG/main/managed.yaml || echo default)"
cat $D/state/pyefis/frame_monitor.json 2>/dev/null; echo
cat $D/state/pyefis/frame_monitor_stats.json 2>/dev/null; echo
systemctl --user kill --signal=SIGKILL $U 2>/dev/null; sleep 1
systemctl --user stop $U 2>/dev/null; systemctl --user reset-failed $U 2>/dev/null
vcgencmd measure_temp; vcgencmd get_throttled
echo DONE
