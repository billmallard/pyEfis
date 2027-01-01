#!/bin/sh
# sim_follow hooks for RND1a: start launches measure.sh detached; stop
# kills anything of ours still running. Never touches the live pyEfis.
D=$HOME/bench-scratch/aer8618
case "$1" in
  start) setsid sh $D/repo/docs/aer-8618-evidence/measure.sh > $D/measure.out 2>&1 < /dev/null & ;;
  stop)  for f in $D/live/pid_*; do [ -f "$f" ] && kill -9 $(cat $f) 2>/dev/null; done
         pkill -f "aer8618/repo/docs/aer-8618-evidence/measure.sh" 2>/dev/null; true ;;
esac
