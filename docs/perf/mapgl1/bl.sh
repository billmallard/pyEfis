#!/bin/sh
# MAPGL1 (AER-9468, pyEfis#1142): FRAME1's runs on the Beelink with the moving
# map pinned north up or track up, one display or two, per tree, in FRAME1's
# bench mode (pyefis.service stopped, a transient X on :0, HDMI-2 forced on at
# 1920x1200; the second display on HDMI-1 at 1920x1080). Holds the bench lock;
# refuses a hold or a busy sim bench, and restores everything on exit, also
# when it dies (FRAME1's bl-down.sh, from a trap). Builds DSP3j's configs from
# the committed base tree, then orient_cfg.py.
#
#   setsid nohup sh bl.sh "<label>=<tree> ..." [extra probe env] > bl.log 2>&1 < /dev/null &
#
# Labels, trees and GRABS as in pi.sh.
set -u
runs=$1; shift
D=${D:-$HOME/bench-scratch/aer9468}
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
rm -rf "$D/cfgbase" "$D/cfg" "$D/ocfg"; mkdir -p "$D/cfgbase"
tar xzf "$D/base/docs/perf/dsp3j/base-config-pi5-20261224.tgz" -C "$D/cfgbase"
python3 "$D/base/docs/perf/dsp3j/build_config.py" "$D/cfgbase/config" "$D/cfg" > "$D/build_config.log" 2>&1 \
  && python3 "$D/base/docs/perf/mapgl1/orient_cfg.py" "$D/cfg/main-1920x1200" "$D/ocfg" >> "$D/build_config.log" 2>&1 \
  || { echo "CONFIG BUILD FAILED"; cat "$D/build_config.log"; exit 3; }
restore() {
  sh $D/base/docs/perf/frame1/bl-down.sh
  echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
}
trap 'restore; trap - EXIT; exit' EXIT INT TERM HUP
printf 'AER-9468 MAPGL1 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restores itself on exit; if it died: sh %s/base/docs/perf/frame1/bl-down.sh\n' "$D" > $HOME/.bench-session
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
for run in $runs; do
  label=${run%%=*} tree=${run#*=}
  probe=$(echo $label | cut -d- -f1) orient=$(echo $label | cut -d- -f2) disp=$(echo $label | cut -d- -f3)
  d=$D/runs/beelink-$label
  penv="DDB_CONFIG=$D/ocfg/$orient/default.yaml DDB_MAIN_OUTPUT=HDMI-2"
  renv=""
  if [ "$disp" = 2d ]; then
    penv="$penv DDB_SECOND=MOVING_MAP DDB_SECOND_OUTPUT=HDMI-1 DDB_SECOND_GEOM=1920x1080"
    renv="CONTENT=MOVING_MAP"
  fi
  case $probe in
    lay) penv="$penv DDB_ATTRIB=1 DDB_MAP_LAYERS=1" ;;
    att) penv="$penv DDB_ATTRIB=1" ;;
  esac
  # The prototype's GL child writes its paint and upload counters here.
  penv="$penv MAPGL_STATS=$d/glstats.jsonl"
  rm -rf "$d"
  export REPO=$D/$tree
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label tree $tree rev $(git -C $REPO rev-parse --short HEAD)"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9468\", \"tree\": \"$tree\", \"orientation\": \"$orient\", \"displays\": \"$disp\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "beelink-$label" -- $penv "$@"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
mkdir -p $D/grabs
# GRABS="<name>=<tree>[:<mapgrab flag>,...] ...", e.g. "dev=base gl=proto:--gl".
# On the bench's display server, not offscreen: the GL child needs a context.
for g in ${GRABS:-}; do
  name=${g%%=*} spec=${g#*=}; tree=${spec%%:*} flags=""
  [ "$tree" != "$spec" ] && flags=$(echo "${spec#*:}" | tr , " ")
  o=$D/grabs/$name; rm -rf "$o"
  # shellcheck disable=SC2086
  env $DISPLAY_ENV PYTHONPATH=$D/$tree/src timeout 1500 "$PY" $D/$tree/docs/perf/mapgl1/mapgrab.py \
    --data /data/makerplane-data --out "$o" $flags > "$o.log" 2>&1
  rc=$?
  echo "$(date -Is) grabs $name ($tree $flags): rc $rc, $(grep -c '^[nt]u-' "$o.log") sets"
done
# GESTURES="<name>=<tree>[:<gesture.py flag>,...] ...": pinch, pan and rotate
# costs (gesture.py), also on the display server.
mkdir -p $D/gestures
for g in ${GESTURES:-}; do
  name=${g%%=*} spec=${g#*=}; tree=${spec%%:*} flags=""
  [ "$tree" != "$spec" ] && flags=$(echo "${spec#*:}" | tr , " ")
  o=$D/gestures/$name
  # shellcheck disable=SC2086
  env $DISPLAY_ENV PYTHONPATH=$D/$tree/src timeout 900 "$PY" $D/$tree/docs/perf/mapgl1/gesture.py \
    --data /data/makerplane-data --out "$o.json" $flags > "$o.log" 2>&1
  rc=$?
  echo "$(date -Is) gestures $name ($tree $flags): rc $rc, $(grep -c '^{' "$o.log") runs"
done
echo "$(date -Is) ALLDONE"
