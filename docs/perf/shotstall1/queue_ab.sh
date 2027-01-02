#!/bin/sh
# AER-9727: wait for the Pi bench (lock free AND no ~/.bench-session), then run run_ab.sh holding the lock.
end=$(( $(date +%s) + 14400 ))
exec 9>/tmp/pyefis-bench.lock
while :; do
  left=$(( end - $(date +%s) ))
  [ $left -gt 0 ] && flock -w $left 9 || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  [ ! -s $HOME/.bench-session ] && break
  flock -u 9; sleep 60
done
echo "$(date -Is) lock held"
sh /data/bench-scratch/aer9727/run_ab.sh
echo "$(date -Is) done rc=$?"
