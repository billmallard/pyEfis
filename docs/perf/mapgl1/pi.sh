#!/bin/sh
# MAPGL1 (AER-9468, pyEfis#1142): FRAME1's runs on the Pi 5 with the moving
# map pinned north up or track up, one display or a second map on a second
# display, per tree. Holds the bench lock, stops pyefis.service, adds FRAME1's
# labwc window rules, and restores all of it at the end (FRAME1's pi-down.sh).
#
#   setsid nohup sh pi.sh "<label>=<tree> ..." [extra probe env] > pi.log 2>&1 < /dev/null &
#
# A label is <probe>-<orientation>-<displays>-<repeat>, e.g. att-tu-1d-a:
#   probe        lay (DDB_MAP_LAYERS=1, the per-layer split), att (plain
#                DDB_ATTRIB=1, FRAME1's row 2), rate (no probe)
#   orientation  nu (north up) or tu (track up): orient_cfg.py's variants
#   displays     1d, or 2d (the MOVING_MAP screen on HDMI-A-1 at 1920x1080,
#                FRAME1's "map" row)
# Each <tree> is a pyEfis checkout under $D; each label runs once, in the
# order given, so interleave repeats in the list. The configs are DSP3j's
# main-1920x1200 variant built from the committed base tree (as the Beelink's
# runner does) and then orient_cfg.py (its tags are the orientations here:
# nu, tu, tug, tuvgs, ...). GRABS (below) then renders mapgrab.py captures.
set -u
runs=$1; shift
D=${D:-/data/bench-scratch/aer9468}
exec 9>/tmp/pyefis-bench.lock
flock -w ${LOCK_WAIT:-900} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
[ -s $HOME/.bench-session ] && { echo "HOLD PRESENT:"; cat $HOME/.bench-session; exit 9; }
rm -rf "$D/cfgbase" "$D/cfg" "$D/ocfg"; mkdir -p "$D/cfgbase"
tar xzf "$D/base/docs/perf/dsp3j/base-config-pi5-20261224.tgz" -C "$D/cfgbase"
python3 "$D/base/docs/perf/dsp3j/build_config.py" "$D/cfgbase/config" "$D/cfg" > "$D/build_config.log" 2>&1 \
  && python3 "$D/base/docs/perf/mapgl1/orient_cfg.py" "$D/cfg/main-1920x1200" "$D/ocfg" >> "$D/build_config.log" 2>&1 \
  || { echo "CONFIG BUILD FAILED"; cat "$D/build_config.log"; exit 3; }
printf 'AER-9468 MAPGL1 (AVIONICS): pyefis.service stopped for map paint runs; labwc DDB window rules in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9297). Restore: sh %s/base/docs/perf/frame1/pi-down.sh\n' "$D" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9297 ] || cp -p $R $R.pre-aer9297
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = ('    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
         '    <windowRule title="DDB-SECOND"><action name="MoveToOutput" output="HDMI-A-1"/></windowRule>\n')
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service

export PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
for run in $runs; do
  label=${run%%=*} tree=${run#*=}
  probe=$(echo $label | cut -d- -f1) orient=$(echo $label | cut -d- -f2) disp=$(echo $label | cut -d- -f3)
  d=$D/runs/pi5-$label
  penv="DDB_CONFIG=$D/ocfg/$orient/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
  renv=""
  if [ "$disp" = 2d ]; then
    penv="$penv DDB_SECOND=MOVING_MAP DDB_SECOND_OUTPUT=HDMI-A-1 DDB_SECOND_GEOM=1920x1080"
    renv="CONTENT=MOVING_MAP"
  fi
  case $probe in
    lay) penv="$penv DDB_ATTRIB=1 DDB_MAP_LAYERS=1" ;;
    att) penv="$penv DDB_ATTRIB=1" ;;
  esac
  # The prototype's GL child writes its paint and upload counters here.
  penv="$penv MAPGL_STATS=$d/glstats.jsonl"
  # Cool down first: the Pi reached its 83 C soft limit and throttled from
  # the second run of the first batch on (FRAME1's runs stayed under 81 C).
  n=0
  while [ $(( $(cat /sys/class/thermal/thermal_zone0/temp) / 1000 )) -gt ${COOL_C:-78} ] && [ $n -lt ${COOL_MAX:-300} ]; do
    sleep 10; n=$((n+10))
  done
  echo "$(date -Is) cooled ${n} s to $(( $(cat /sys/class/thermal/thermal_zone0/temp) / 1000 )) C"
  rm -rf "$d"
  export REPO=$D/$tree
  echo "$(date -Is) start $label tree $tree rev $(git -C $REPO rev-parse --short HEAD)"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9468\", \"tree\": \"$tree\", \"orientation\": \"$orient\", \"displays\": \"$disp\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-$label" -- $penv "$@"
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
sh $D/base/docs/perf/frame1/pi-down.sh
echo "$(date -Is) ALLDONE"
