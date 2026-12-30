#!/bin/sh
# MESATILE1 (AER-9470): the unattended sequence on the Pi 5. The Mesa build
# runs only while this script holds the bench lock (it loads all four cores,
# which would move anyone else's perf numbers), then pi.sh queues for the lock
# again for the matrix. Writes $D/go.log; $D/GO-DONE marks the end.
#
#   setsid nohup sh m/go.sh > go.log 2>&1 < /dev/null &
#
# A build already started and paused (SIGSTOP) is resumed (SIGCONT) rather than
# restarted; otherwise build.sh starts from the source.
set -u
D=${D:-/data/bench-scratch/aer9470}
HERE=$(cd "$(dirname "$0")" && pwd)
cd $D
rm -f GO-DONE
(
  echo "$(date -Is) build: waiting for the bench lock"
  flock -w ${LOCK_WAIT:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
  echo "$(date -Is) build: lock held"
  printf 'AER-9470 MESATILE1 (AVIONICS): Mesa build in a chroot on /data, all 4 cores; pyefis.service untouched. Done when %s/build.log ends BUILD-DONE.\n' "$D" > $HOME/.bench-session
  pg=$(pgrep -f "sh m/build[.]sh" | head -1)
  if [ -n "$pg" ]; then
    # ninja puts each compile in a process group of its own: resume the
    # whole session build.sh was started in.
    sid=$(ps -o sid= -p $pg | tr -d ' ')
    echo "resuming paused build, session $sid"
    sudo kill -CONT $(ps -eo pid=,sid= | awk -v s=$sid '$2 == s {print $1}')
    while kill -0 $pg 2> /dev/null; do sleep 20; done
  else
    sh $HERE/build.sh > build.log 2>&1
  fi
  tail -12 build.log
  rm -f $HOME/.bench-session
  grep -q BUILD-DONE build.log || { echo "BUILD FAILED"; exit 1; }
  echo "$(date -Is) build: lock released"
) 9>/tmp/pyefis-bench.lock || { touch GO-DONE; exit 1; }
sh $HERE/pi.sh > pi.log 2>&1
tail -3 pi.log
touch GO-DONE
echo "$(date -Is) GO-DONE"
