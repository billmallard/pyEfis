#!/bin/sh
# GPUSPLIT1 (AER-9463, pyEfis#1161): where the Pi 5's GPU time goes. FRAME1's
# method (docs/perf/frame1: 30 s warm-up, 90 s measured, the full 20 Hz feed,
# DSP3j's config variants), every run with the V3D job trace (GPUTRACE=1) and
# one part switched off or one lever on (switches.py, through DDB_PATCH).
# Takes the bench lock for all of it, stops pyefis.service, adds the DDB
# labwc window rules, and removes them and restarts the service at the end.
#
#   printf 'cd %s; sh pi.sh [label-regex] > pi.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
#   sh pi.sh down      # the restore alone
#
# D holds pyEfis/ (this branch) and writes runs/ and cfg/. CFG is DSP3j's
# config variants, the tree FRAME1 and GLFIN1 measured.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9463}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
REPO=$D/pyEfis
RUNS=${RUNS:-$D/runs}
PY=$HOME/pyEfis/.venv/bin/python
R=$HOME/.config/labwc/rc.xml

rules() {  # rules add|remove: only the lines this script added
  $PY - "$R" "$1" "$D/rules-added" <<'PY'
import os, sys
p, how, mark = sys.argv[1:]
want = {"DDB-MAIN": "HDMI-A-2", "DDB-SECOND": "HDMI-A-1"}
s = open(p).read()
line = '    <windowRule title="%s"><action name="MoveToOutput" output="%s"/></windowRule>\n'
if how == "add":
    added = [t for t in want if 'title="%s"' % t not in s]
    s = s.replace("  </windowRules>", "".join(line % (t, want[t]) for t in added) + "  </windowRules>")
    open(mark, "w").write("\n".join(added))
else:
    added = open(mark).read().split() if os.path.exists(mark) else []
    for t in added:
        s = s.replace(line % (t, want[t]), "")
    if os.path.exists(mark):
        os.remove(mark)
open(p, "w").write(s)
print("rules %s: %s" % (how, added))
PY
  kill -HUP $(pgrep -x labwc)
}

down() {
  rules remove
  systemctl --user start pyefis.service; sleep 40
  systemctl --user is-active pyefis.service labwc.service
  systemctl --user show -p NRestarts --value pyefis.service
  journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -E "Traceback" | head -4
  sudo -n ls /sys/kernel/tracing/instances/
  rm -f $HOME/.bench-session
}

exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
if [ "$filter" = down ]; then down; exit 0; fi
printf 'AER-9463 GPUSPLIT1 (AVIONICS): pyefis.service stopped for the GPUSPLIT1 matrix; labwc window rules DDB-* in ~/.config/labwc/rc.xml. Restore: sh %s/pyEfis/docs/perf/gpusplit1/pi.sh down\n' "$D" > $HOME/.bench-session

# The in-between size: DSP3j's 1920x1200 tree with the main window at 1600x1000.
if [ ! -d $D/cfg/main-1600x1000 ]; then
  mkdir -p $D/cfg
  cp -a $CFG/main-1920x1200 $D/cfg/main-1600x1000
  sed -i 's/^  screenWidth: 1920$/  screenWidth: 1600/; s/^  screenHeight: 1200$/  screenHeight: 1000/' \
    $D/cfg/main-1600x1000/main/default.yaml
fi
grep -n "^  screen\(Width\|Height\)" $D/cfg/main-1600x1000/main/default.yaml

rules add
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
echo "rev $(git -C $REPO rev-parse --short HEAD) $(git -C $REPO log -1 --format=%s | head -c 70)"

export PY SERVER=labwc REPO
export WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
P="DDB_PATCH=$REPO/docs/perf/gpusplit1/switches.py"
c() { echo "DDB_CONFIG=$1/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 $P"; }
one=$(c $CFG/main-1920x1200)
mid=$(c $D/cfg/main-1600x1000)
small=$(c $CFG/main-1280x800)
six="$one DDB_SECOND=SIXPACK DDB_SECOND_OUTPUT=HDMI-A-1 DDB_SECOND_GEOM=1920x1080"
T="GPUTRACE=1"
K="GPUTRACE=1 FEED_KEYS=parked WARM=40 SECS=20"
# label | runner env | probe env
S="GPUTRACE=1 WARM=25 SECS=10"
matrix() {
cat <<LIST
smoke-base|$S|$one
smoke-off-svs|$S|$one GPUSPLIT_OFF=svs
smoke-off-terrain|$S|$one GPUSPLIT_OFF=terrain
smoke-off-svsover|$S|$one GPUSPLIT_OFF=svsover
smoke-off-water-roads-runways|$S|$one GPUSPLIT_OFF=water,roads,runways
smoke-off-aiover|$S|$one GPUSPLIT_OFF=aiover
smoke-msaa1|$S|$one GPUSPLIT_MSAA=1
smoke-lowres50|$S|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.5
smoke-flat|$S|$one GPUSPLIT_LEVER=flat
smoke-occlude|$S|$one GPUSPLIT_LEVER=occlude
smoke-size1600|$S|$mid
base-r1|$T|$one
off-svs-r1|$T|$one GPUSPLIT_OFF=svs
off-terrain-r1|$T|$one GPUSPLIT_OFF=terrain
off-svsover-r1|$T|$one GPUSPLIT_OFF=svsover
off-water-r1|$T|$one GPUSPLIT_OFF=water
off-roads-r1|$T|$one GPUSPLIT_OFF=roads
off-runways-r1|$T|$one GPUSPLIT_OFF=runways
off-aiover-r1|$T|$one GPUSPLIT_OFF=aiover
off-svs-aiover-r1|$T|$one GPUSPLIT_OFF=svs,aiover
msaa1-r1|$T|$one GPUSPLIT_MSAA=1
six-r1|$T CONTENT=SIXPACK|$six
size1600-r1|$T|$mid
size1280-r1|$T|$small
size1600-off-svs-r1|$T|$mid GPUSPLIT_OFF=svs
size1280-off-svs-r1|$T|$small GPUSPLIT_OFF=svs
lever-lowres50-r1|$T|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.5
lever-lowres70-r1|$T|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.7
lever-flat-r1|$T|$one GPUSPLIT_LEVER=flat
lever-occlude-r1|$T|$one GPUSPLIT_LEVER=occlude
lever-msaa1-lowres70-r1|$T|$one GPUSPLIT_MSAA=1 GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.7
base-r2|$T|$one
off-svs-r2|$T|$one GPUSPLIT_OFF=svs
off-terrain-r2|$T|$one GPUSPLIT_OFF=terrain
off-aiover-r2|$T|$one GPUSPLIT_OFF=aiover
off-svs-aiover-r2|$T|$one GPUSPLIT_OFF=svs,aiover
msaa1-r2|$T|$one GPUSPLIT_MSAA=1
six-r2|$T CONTENT=SIXPACK|$six
size1600-r2|$T|$mid
size1280-r2|$T|$small
lever-lowres50-r2|$T|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.5
lever-lowres70-r2|$T|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.7
lever-flat-r2|$T|$one GPUSPLIT_LEVER=flat
lever-occlude-r2|$T|$one GPUSPLIT_LEVER=occlude
notrace-base-r1||$one
cap-base|$K|$one
cap-msaa1|$K|$one GPUSPLIT_MSAA=1
cap-lowres50|$K|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.5
cap-lowres70|$K|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.7
cap-msaa1-lowres70|$K|$one GPUSPLIT_MSAA=1 GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=0.7
cap-flat|$K|$one GPUSPLIT_LEVER=flat
cap-occlude|$K|$one GPUSPLIT_LEVER=occlude
base-r3|$T|$one
lever-notex-r1|$T|$one GPUSPLIT_LEVER=notex
lever-nogrid-r1|$T|$one GPUSPLIT_LEVER=nogrid
lever-notex-nogrid-r1|$T|$one GPUSPLIT_LEVER=notex,nogrid
lever-all-r1|$T|$one GPUSPLIT_MSAA=1 GPUSPLIT_LEVER=lowres,notex,nogrid GPUSPLIT_SCALE=0.7
base-r4|$T|$one
lever-notex-r2|$T|$one GPUSPLIT_LEVER=notex
lever-nogrid-r2|$T|$one GPUSPLIT_LEVER=nogrid
lever-notex-nogrid-r2|$T|$one GPUSPLIT_LEVER=notex,nogrid
lever-all-r2|$T|$one GPUSPLIT_MSAA=1 GPUSPLIT_LEVER=lowres,notex,nogrid GPUSPLIT_SCALE=0.7
six-all-r1|$T CONTENT=SIXPACK|$six GPUSPLIT_MSAA=1 GPUSPLIT_LEVER=lowres,notex,nogrid GPUSPLIT_SCALE=0.7
cap-notex-nogrid|$K|$one GPUSPLIT_LEVER=notex,nogrid
cap-all|$K|$one GPUSPLIT_MSAA=1 GPUSPLIT_LEVER=lowres,notex,nogrid GPUSPLIT_SCALE=0.7
LIST
}
grabs() {  # live-output grabs during a parked capture run
  sleep 50
  i=0; while [ $i -lt 3 ]; do i=$((i+1)); grim -o HDMI-A-2 "$1/grab$i.png"; sleep 3; done
}
rm -f $D/smoke-failed
matrix | while IFS='|' read -r label renv penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  case $label in smoke-*) ;; *) [ -f $D/smoke-failed ] && { echo "$(date -Is) SMOKE FAILED, matrix skipped"; break; } ;; esac
  d=$RUNS/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label $(vcgencmd get_throttled) $(vcgencmd measure_temp)"
  case $label in cap-*) mkdir -p "$d"; grabs "$d" & ;; esac
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9463\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) $(grep -h 'GPUSPLIT1' $d/journal1.txt | head -3 | tr '\n' ' ') gpu=$(cat $d/gputrace.log 2>/dev/null)"
  case $label in smoke-*)
    if ! tail -1 $d/run.log | grep -q "RESULT ok" || grep -q Traceback $d/journal1.txt || [ ! -s $d/gputrace.txt.json ]; then
      echo "SMOKE FAIL $label"; grep -h -A12 Traceback $d/journal1.txt | head -40; touch $D/smoke-failed
    fi ;;
  esac
  sleep 5
done

down
echo "$(date -Is) ALLDONE"
