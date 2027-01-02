#!/bin/sh
# QUICK4 (AER-9718, pyEfis#1183): the stall injection on the Pi 5 (labwc).
# Under the bench lock with an empty ~/.bench-session; pyefis.service stopped
# for the stand-in runs and left as it was found.
#
# Cases, each a transient user unit with pyefis.service's Restart=always and
# RestartSec=3, so the real supervisor kills it and systemd restarts it:
#   widget-render widget-gpu quick-render quick-gpu   (tools/quick4/stall.py)
#   pyefis-stop   the live pyefis.service (today's widget stack, the real
#                 screens), its process SIGSTOPped once the monitor has armed
# Each grabs both outputs with grim (scale 0.25) from 2 s before the
# injection to 25 s after, and keeps the stand-in log, the monitor's state
# file, the unit's journal and the kernel log.
#
# CASES picks and orders them; ``case:N`` sets the gpu layers (default 4000).
#
#   D=/data/bench-scratch/aer9718 setsid nohup sh pi.sh > pi.log 2>&1 < /dev/null &
set -u
D=${D:-/data/bench-scratch/aer9718}
QD=${QD:-/data/bench-scratch/aer9706}   # QUICK6's unpacked Debian Qt Quick
REPO=$D/pyEfis
OUT=$D/runs
PY=$HOME/pyEfis/.venv/bin/python
export XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0
end=$(( $(date +%s) + ${WAIT_SECS:-14400} ))
exec 9>/tmp/pyefis-bench.lock
while :; do
  left=$(( end - $(date +%s) ))
  [ $left -gt 0 ] && flock -w $left 9 || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  [ ! -s $HOME/.bench-session ] && break
  flock -u 9; sleep 60
done
was=$(systemctl --user is-active pyefis.service)
echo "$(date -Is) lock held; pyefis.service was $was; live $(git -C $HOME/pyEfis rev-parse --short HEAD)"
printf 'AER-9718 QUICK4 (AVIONICS): stall injection, pyefis.service stopped/SIGSTOPped. Restore: systemctl --user reset-failed; systemctl --user %s pyefis.service\n' \
  "$([ "$was" = active ] && echo start || echo stop)" > $HOME/.bench-session
FMS=$HOME/.local/state/pyefis/frame_monitor.json
[ -f $FMS ] && cp -p $FMS $D/frame_monitor.json.before
restore() {
  # The SIGSTOP run records one freeze kill this boot: put the loop guard's
  # record back as found, so the live display is not one kill from latching.
  if [ -f $D/frame_monitor.json.before ]; then cp -p $D/frame_monitor.json.before $FMS; else rm -f $FMS; fi
  for u in $(systemctl --user list-units --plain --no-legend 'q4-*' | cut -d' ' -f1); do
    systemctl --user stop $u 2>/dev/null
  done
  if [ "$was" = active ]; then systemctl --user start pyefis.service; else systemctl --user stop pyefis.service; fi
  sleep 5; echo "$(date -Is) restored: pyefis.service $(systemctl --user is-active pyefis.service)"
  rm -f $HOME/.bench-session
}
trap restore EXIT
systemctl --user stop pyefis.service; sleep 3
mkdir -p $OUT

bt() { cut -d' ' -f1 /proc/uptime; }   # CLOCK_BOOTTIME-ish (uptime), for names

grab() {  # grab DIR SECONDS
  e=$(( $(date +%s) + $2 ))
  while [ $(date +%s) -lt $e ]; do
    grim -s 0.25 -t png "$1/$(python3 -c 'import time;print("%.3f"%time.clock_gettime(time.CLOCK_BOOTTIME))').png" 2>/dev/null
  done
}

for spec in ${CASES:-widget-render widget-gpu quick-render quick-gpu pyefis-stop}; do
  c=${spec%%:*}; layers=4000; [ "$c" != "$spec" ] && layers=${spec#*:}
  [ $c = pyefis-stop ] && continue
  stack=${c%-*}; inj=${c#*-}; [ "$c" != "$spec" ] && c=$c-$layers
  R=$OUT/$c; rm -rf $R; mkdir -p $R/shots
  touch $R/flag
  envs="-E QUICK4_STACK=$stack -E QUICK4_INJECT=$inj -E QUICK4_FLAG=$R/flag -E QUICK4_LOG=$R/events.log -E QUICK4_STATE=$R/fm.json -E QUICK4_LAYERS=$layers"
  envs="$envs -E XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR -E WAYLAND_DISPLAY=$WAYLAND_DISPLAY -E QT_QPA_PLATFORM=wayland -E QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
  if [ $stack = quick ]; then
    envs="$envs -E PYTHONPATH=$QD/py:$REPO/src -E LD_LIBRARY_PATH=$QD/root/usr/lib/aarch64-linux-gnu -E QML_IMPORT_PATH=$QD/root/usr/lib/aarch64-linux-gnu/qt6/qml -E QSG_RENDER_LOOP=threaded"
  else
    envs="$envs -E PYTHONPATH=$REPO/src"
  fi
  since=$(date '+%Y-%m-%d %H:%M:%S')
  echo "$(date -Is) case $c"
  systemd-run --user --unit q4-$c --collect -p Restart=always -p RestartSec=3 -p StartLimitIntervalSec=0 \
    -p WorkingDirectory=$REPO $envs $PY $REPO/tools/quick4/stall.py
  i=0; while [ $i -lt 120 ] && ! grep -q ARMED $R/events.log 2>/dev/null; do sleep 0.5; i=$((i+1)); done
  grab $R/shots 27
  i=0; while [ $i -lt 30 ] && [ $(grep -c FIRST_FRAME $R/events.log) -lt 2 ]; do sleep 1; i=$((i+1)); done
  sleep 3
  systemctl --user stop q4-$c; sleep 2
  sudo -n journalctl _SYSTEMD_USER_UNIT=q4-$c.service --since "$since" -o short-monotonic --no-pager > $R/journal.txt
  sudo -n dmesg -T 2>/dev/null | tail -40 > $R/dmesg.txt
  cp $R/fm.json $R/fm-state.json 2>/dev/null
  echo "$(date -Is) $c done: $(grep -c FIRST_FRAME $R/events.log) first frames, $(ls $R/shots | wc -l) shots"
done

# Today's widget stack, the real pyEfis: SIGSTOP once armed.
case " ${CASES:-pyefis-stop} " in *" pyefis-stop "*) ;; *) exit 0 ;; esac
R=$OUT/pyefis-stop; rm -rf $R; mkdir -p $R/shots
since=$(date '+%Y-%m-%d %H:%M:%S')
systemctl --user reset-failed pyefis.service 2>/dev/null
systemctl --user start pyefis.service
i=0; while [ $i -lt 240 ] && ! sudo -n journalctl _SYSTEMD_USER_UNIT=pyefis.service --since "$since" --no-pager | grep -q "supervisor: armed"; do sleep 1; i=$((i+1)); done
sleep 5
pid=$(systemctl --user show -p MainPID --value pyefis.service)
( sleep 2; python3 -c 'import time;print("%.3f INJECT SIGSTOP"%time.clock_gettime(time.CLOCK_BOOTTIME))' >> $R/events.log; kill -STOP $pid ) &
grab $R/shots 60
wait
sudo -n journalctl _SYSTEMD_USER_UNIT=pyefis.service --since "$since" -o short-monotonic --no-pager > $R/journal.txt
cp $FMS $R/fm-state.json 2>/dev/null
echo "$(date -Is) pyefis-stop done: pid $pid, $(ls $R/shots | wc -l) shots"
