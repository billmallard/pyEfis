#!/bin/sh
# session.sh start|stop: sim_follow hooks for the AER-9391 external-controller
# session. X-Plane is paused in the hold the whole time (nothing flies); each
# trim dataref is set by DREF, then a frame and the keys are taken.
D=$HOME/bench-scratch/aer9391; cd $D
PY=$HOME/pyefis-venv/bin/python
E=sim/cockpit2/controls/elevator_trim; A=sim/cockpit2/controls/aileron_trim; Y=sim/cockpit2/controls/rudder_trim
case "$1" in
start)
  # sim_follow fires as soon as the session is "flying" (X-Plane may still be
  # booting): wait for the hold and for X-Plane's trim to reach the bus.
  n=0
  until curl -sf -m 10 http://10.110.10.167:8770/health | grep -q '"phase": *"holding"' \
        && $PY keys.py | grep -q 'TRIMP;[^;]*;00000'; do
    n=$((n+1)); [ $n -gt 120 ] && { echo "$(date -u +%T) never reached the hold"; exit 1; }
    sleep 5
  done
  echo "$(date -u +%T) holding, trim live"
  sh setup.sh; sh run.sh start; sleep 35
  grep -m1 "aural: off" pyefis.log
  sh grab.sh 00-start
  for v in 0.5 -0.5; do $PY xp.py dref $E $v; sleep 1.5; sh grab.sh 1-pitch$v; done
  $PY xp.py dref $E 0
  for v in 0.5 -0.5; do $PY xp.py dref $A $v; sleep 1.5; sh grab.sh 2-roll$v; done
  $PY xp.py dref $A 0
  for v in 0.5 -0.5; do $PY xp.py dref $Y $v; sleep 1.5; sh grab.sh 3-yaw$v; done
  $PY xp.py dref $Y 0
  $PY xp.py dref $E 0.3; $PY xp.py dref $A -0.2; $PY xp.py dref $Y 0.7; sleep 1.5; sh grab.sh 4-mixed
  $PY xp.py dref $E 0; $PY xp.py dref $A 0; $PY xp.py dref $Y 0; sleep 1.5; sh grab.sh 5-end
  sh run.sh stop
  grep -i -E "traceback|error" pyefis.log | head -5
  tar czf shots.tgz shots pyefis.log;;
stop)
  sh run.sh stop 2>/dev/null; true;;
esac
