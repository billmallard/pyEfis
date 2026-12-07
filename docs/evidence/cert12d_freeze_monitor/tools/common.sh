# sourced by the phase scripts
B=~/bench-scratch/aer7482
PY=~/pyEfis/.venv/bin/python
mainpid() { systemctl --user show -p MainPID --value pyefis.service; }
restarts() { systemctl --user show -p NRestarts --value pyefis.service; }
now() { date +%s.%N | cut -c1-14; }
roll() { $PY $B/fixio.py r ROLL 2>&1; }
grab() { # grab NAME -> $OUT/NAME.png and one log line
  t=$(now); sh $B/grab.sh $OUT/$1.png >/dev/null 2>&1 || echo "grab $1 FAILED" >> $OUT/log.txt
  p=$(mainpid); st=$(ps -o stat= -p $p 2>/dev/null | tr -d ' ')
  echo "$1 t=$t pid=$p stat=$st restarts=$(restarts) gw=$(roll)" >> $OUT/log.txt
}
feed() { # feed SECONDS
  $PY $B/soak_feed.py --out $OUT/feed.csv --until $(( $(date +%s) + $1 )) >/dev/null 2>&1 &
  echo $! > $OUT/feed.pid
}
gui_hang() { # gui_hang SECONDS: block ONLY pyEfis's GUI (main) thread; other threads run
  p=$(mainpid)
  sudo -n gdb -p $p -batch -nx -iex 'set auto-solib-add off' \
    -ex 'set confirm off' -ex 'thread 1' \
    -ex 'shell echo HANG_START $(date +%s.%N)' \
    -ex 'call (int)PyGILState_Ensure()' \
    -ex "call (int)PyRun_SimpleString(\"import time; time.sleep($1)\")" \
    -ex 'call (void)PyGILState_Release($1)' -ex detach > $OUT/gdb.log 2>&1 &
  echo $! > $OUT/gdb.pid
}
threads() { # per-thread CPU ticks (utime+stime) of pyEfis, main thread first
  p=$(mainpid)
  for t in /proc/$p/task/*; do
    echo "$(basename $t):$(awk '{print $14+$15}' $t/stat 2>/dev/null)"
  done | tr '\n' ' '
}
plog() { # pyEfis's own stderr lines (the supervisor writes there) since $1
  journalctl _SYSTEMD_USER_UNIT=pyefis.service --since "$1" --no-pager -o short-precise 2>/dev/null
}
wait_armed() { # wait until the supervisor runs and grace has had time (max $1 s)
  for i in $(seq 1 $1); do
    pgrep -f frame_supervisor.py >/dev/null && \
      plog "-2min" | grep -q "frame supervisor: armed" && return 0
    sleep 1
  done
  return 1
}
drm() { # who holds the display, from debugfs (read-only; never opens the DRM device)
  owner=$(sudo -n cat /sys/kernel/debug/dri/1/state 2>/dev/null | awk '/plane\[95\]/{f=1} f&&/allocated by/{print $4; exit}')
  m=$(sudo -n cat /sys/kernel/debug/dri/1/clients 2>/dev/null | awk '$1=="python"{print $2":"$4}' | tr '\n' ',')
  echo "plane=${owner:-none} python_master=${m:-none}"
}
