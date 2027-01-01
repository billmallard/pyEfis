#!/bin/sh
# MAPFPLREQ1 (AER-9471, pyEfis#1135), after MAPPAINT2's bl.sh: FRAME1's one-display run on the Beelink,
# per tree, in FRAME1's bench mode (pyefis.service stopped, a transient X on
# :0, HDMI-2 forced on at 1920x1200). Holds the bench lock; refuses a hold or
# a busy sim bench, and restores everything on exit, also when it dies
# (FRAME1's bl-down.sh, from a trap). Builds DSP3j's configs from the
# committed base tree and writes the X hold itself, as FRAME2's
# tools/frame2_bench.sh does: nothing outside $D is needed.
#
#   setsid nohup sh bl.sh "<label>=<tree> ..." [extra probe env] > bl.log 2>&1 < /dev/null &
#
# Labels, trees and GRABS as in pi.sh.
set -u
runs=$1; shift
D=${D:-$HOME/bench-scratch/aer9471}
PY=$HOME/pyefis-venv/bin/python
# Idle: no flight, X-Plane off, and no flight queued that may start: a queued
# flight blocked until the flying window counts as idle until 21:00 Central,
# two hours before that window opens.
idle() { curl -s -m 10 http://10.110.10.167:8770/health | TZ=America/Chicago python3 -c "
import json, sys, time
j = json.load(sys.stdin)
q = j.get('queue') or []
waiting = all('flying window' in str(i.get('blocked') or '') for i in q) and time.localtime().tm_hour < 21
sys.exit(0 if j.get('flying') is None and not j.get('xplane_running') and (not q or waiting) else 1)"; }
exec 9>/tmp/pyefis-bench.lock
flock -w ${LOCK_WAIT:-900} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
[ -s $HOME/.bench-session ] && { echo "HOLD PRESENT:"; cat $HOME/.bench-session; exit 9; }
idle || { echo "SIM BENCH BUSY"; exit 10; }
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
# DSP3j's config variants over the committed base tree (the Pi's live config
# of 2026-12-24), the tree FRAME1 measured.
rm -rf "$D/cfgbase" "$D/cfg"; mkdir -p "$D/cfgbase"
tar xzf "$D/base/docs/perf/dsp3j/base-config-pi5-20261224.tgz" -C "$D/cfgbase"
python3 "$D/base/docs/perf/dsp3j/build_config.py" "$D/cfgbase/config" "$D/cfg" > "$D/build_config.log" 2>&1 \
  || { echo "CONFIG BUILD FAILED"; cat "$D/build_config.log"; exit 3; }
restore() {
  sh $D/base/docs/perf/frame1/bl-down.sh
  echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
}
trap 'restore; trap - EXIT; exit' EXIT INT TERM HUP
printf 'AER-9471 MAPFPLREQ1 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restores itself on exit; if it died: sh %s/base/docs/perf/frame1/bl-down.sh\n' "$D" > $HOME/.bench-session
systemctl --user stop pyefis.service; sleep 3
# A transient X on :0 that runs nothing, and the empty HDMI-2 forced on at the
# Pi's 1920x1200 (DSP3j answer 4).
cat > "$D/xhold.sh" <<'XH'
#!/bin/sh
xset s off -dpms s noblank 2>/dev/null
xsetroot -solid black 2>/dev/null
exec sleep 86400
XH
systemd-run --user --quiet --unit=ddb-x xinit /bin/sh "$D/xhold.sh" -- :0 vt1 -nolisten tcp
sleep 4
echo "ddb-x $(systemctl --user is-active ddb-x)"
[ "$(systemctl --user is-active ddb-x)" = active ] || { echo "NO X"; exit 4; }
(export DISPLAY=:0
 echo on | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null; sleep 2
 xrandr --newmode ddb1920x1200 154.00 1920 1968 2000 2080 1200 1203 1209 1235 +hsync -vsync 2>&1
 xrandr --addmode HDMI-2 ddb1920x1200 2>&1
 xrandr --output HDMI-2 --mode ddb1920x1200 --right-of HDMI-1 2>&1; sleep 2
 xrandr | grep -E " connected|\*") > "$D/force.log" 2>&1
tail -3 "$D/force.log"
grep -q "HDMI-2 connected" "$D/force.log" || { echo "HDMI-2 NOT FORCED"; exit 4; }
export PY SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
one="DDB_CONFIG=$D/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-2"
# The gateway's map control keys and plan state: the config binds ND mode, orientation and
# range to them, and another writer can change them mid-batch.
mapkeys() { python3 - <<'PY'
import socket, time
s = socket.create_connection(("127.0.0.1", 3490), 3)
for k in ("MAPNDMODE", "MAPORIENT", "MAPRANGE", "FPLSTATE", "FPLAPR", "FPLACTLEG", "FPLCOUNT"):
    s.sendall(("@r%s\n" % k).encode())
time.sleep(0.5)
s.settimeout(0.5)
out = b""
try:
    while True:
        d = s.recv(65536)
        if not d:
            break
        out += d
except OSError:
    pass
print(" ".join(sorted(set(l[2:] for l in out.decode(errors="replace").splitlines() if l.startswith("@r")))))
PY
}
for run in $runs; do
  label=${run%%=*} tree=${run#*=}
  d=$D/runs/beelink-$label
  case $label in
    lay*) penv="$one DDB_ATTRIB=1 DDB_MAP_LAYERS=1" ;;
    att*) penv="$one DDB_ATTRIB=1" ;;
    why*) penv="$one DDB_PATCH=$D/base/docs/perf/mapfplreq1/key_patch.py MP2_WHY_OUT=$d/why.json MP2_KEYS_OUT=$d/keys.json" ;;
    *) penv="$one" ;;
  esac
  rm -rf "$d"
  export REPO=$D/$tree
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label tree $tree rev $(git -C $REPO rev-parse --short HEAD) keys $(mapkeys)"
  # shellcheck disable=SC2086
  env EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9471\", \"tree\": \"$tree\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "beelink-$label" -- $penv "$@"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) keys $(mapkeys)"
  sleep 5
done
mkdir -p $D/grabs
for tree in ${GRABS:-}; do
  for mode in fresh hold; do
    o=$D/grabs/$tree-$mode; rm -rf "$o"
    if [ $mode = fresh ]; then extra="--at 0,5,12.5,20,40"; else extra="--at 0,2,4,6,8 --seq --hold"; fi
    # shellcheck disable=SC2086
    QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$tree/src timeout 600 "$PY" $D/$tree/docs/perf/mappaint2/mapbench.py \
      --data /data/makerplane-data --grab "$o" $extra > "$o.log" 2>&1
    echo "$(date -Is) grabs $tree $mode: $(tail -c 300 "$o.log")"
  done
done
echo "$(date -Is) ALLDONE"
