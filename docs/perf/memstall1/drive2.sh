#!/bin/sh
# MEMSTALL2 (AER-9081): the acceptance runs, then the FixCoalesce-off control,
# each starting at or under 60 C.  Run detached, under the bench lock, by path.
B=$HOME/bench-scratch/aer9081
cool() { while :; do t=$(vcgencmd measure_temp | tr -dc 0-9.); echo "$(date +%T) $t C"
  [ "${t%.*}" -lt 60 ] && break; sleep 30; done; }
sh $B/up2.sh
for r in "e1-r1 20 cfg-on" "e3-r1 5 cfg-on" "e1-r2 20 cfg-on" "e3-r2 5 cfg-on" "c1-off 20 cfg-off" "c3-off 5 cfg-off"; do
  set -- $r; cool; echo "run $1 $(date -Is)"; sh $B/memstall2.sh $1 $2 $3; tail -3 $B/runs/$1/run.log
done
sh $HOME/bench-scratch/aer8915/down.sh
echo ALLDONE $(date -Is)
