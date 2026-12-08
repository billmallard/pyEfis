# sourced by the phase scripts
B=~/bench-scratch/aer7495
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
feed() { # feed MODE SECONDS: svs_feed.py (writes TALT, so the SVS draws)
  $PY $B/svs_feed.py --mode $1 --until $(( $(date +%s) + $2 )) >$OUT/feed.err 2>&1 &
  echo $! > $OUT/feed.pid
}
up() { cut -d' ' -f1 /proc/uptime; }
mark() { echo "$(up) $*" >> $OUT/actions.txt; }
snap() { cp ~/.local/state/pyefis/frame_monitor_stats.json $OUT/stats_$1.json 2>/dev/null || echo "no stats file at $1" >> $OUT/log.txt; }
menu() { $PY $B/fixio.py w SYSMENU 1 >/dev/null; sleep 0.3; $PY $B/fixio.py w SYSMENU 0 >/dev/null; sleep 0.8; }
go() { # go NAME X Y TAG : system menu -> Screens -> the screen's button (phaseE's 1920x1200 layout)
  menu; $PY $B/evin.py slam:tr move:-280,170 click sleep:0.8 slam:tr move:$(( $2 - 1919 )),$3
  mark "show $1"; $PY $B/evin.py click; sleep ${SETTLE:-8}; grab "$4_$1"
}
svs_pfd() { go PFD 1637 67 $1; }
svs_ai() { go PFD_AI_ONLY 1107 119 $1; }
svs_map() { go MAP_CTL_TEST 1107 220 $1; }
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
    pgrep -f "frame_supervisor.py --pid $(mainpid)" >/dev/null && \
      plog "$T0" | grep -q "frame supervisor: armed" && return 0
    sleep 1
  done
  return 1
}
drm() { # who holds the display, from debugfs (read-only; never opens the DRM device)
  owner=$(sudo -n cat /sys/kernel/debug/dri/1/state 2>/dev/null | awk '/plane\[95\]/{f=1} f&&/allocated by/{print $4; exit}')
  m=$(sudo -n cat /sys/kernel/debug/dri/1/clients 2>/dev/null | awk '$1=="python"{print $2":"$4}' | tr '\n' ',')
  echo "plane=${owner:-none} python_master=${m:-none}"
}
