#!/bin/sh
# MEMSTALL1 (AER-8915): two-thread memory load against the LIVE pyefis.service
# with the freeze supervisor armed.  Run under the bench lock, by path.
# usage: run.sh <tag> <load seconds> [threads]
TAG=$1 LOAD=${2:-60} THR=${3:-2}
D=~/bench-scratch/aer8915/$TAG
mkdir -p $D
ST=~/.local/state/pyefis
cp $ST/frame_monitor.json $D/frame_monitor.before.json
cp $ST/frame_monitor_stats.json $D/frame_monitor_stats.before.json
date -Is > $D/start
pid() { systemctl --user show pyefis.service -p MainPID --value; }
echo "pid0 $(pid) nrestarts0 $(systemctl --user show pyefis.service -p NRestarts --value)" > $D/meta
PRE=20 POST=60
python3 ~/bench-scratch/aer8915/sampler.py $((PRE + LOAD + POST)) > $D/samples.jsonl 2> $D/sampler.err &
SP=$!
sleep $PRE
echo "load_start $(date +%s.%N)" >> $D/meta
cd ~/pyEfis
timeout $((LOAD + 10)) .venv/bin/python tools/dual_display_bench.py membw $LOAD --threads $THR > $D/membw.log 2>&1 &
BW=$!
# native stacks of pyEfis's main thread every 4 s during the load
i=0
while kill -0 $BW 2>/dev/null; do
  sleep 4
  p=$(pid)
  [ "$p" -gt 0 ] 2>/dev/null || continue
  { echo "=== $(date +%s.%N) pid $p"; timeout 15 ~/pyefis-data-venv/bin/py-spy dump --native --pid $p 2>&1 | awk '/^Thread/{n=0; m=($2=="'$p'")} m && n<40 {print; n++}'; } >> $D/stacks.txt
  i=$((i+1))
done
echo "load_end $(date +%s.%N)" >> $D/meta
wait $SP
echo "pid1 $(pid) nrestarts1 $(systemctl --user show pyefis.service -p NRestarts --value) active $(systemctl --user is-active pyefis.service)" >> $D/meta
cp $ST/frame_monitor.json $D/frame_monitor.after.json
cp $ST/frame_monitor_stats.json $D/frame_monitor_stats.after.json 2>/dev/null
journalctl --user --since "$(cat $D/start)" --no-pager > $D/journal.txt 2>&1
journalctl --since "$(cat $D/start)" --no-pager -k > $D/kernel.txt 2>&1
vcgencmd get_throttled >> $D/meta 2>&1
echo DONE
