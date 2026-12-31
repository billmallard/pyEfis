#!/bin/sh
# SVSMSAA1 (AER-9539): the terrain drawn without MSAA under symbology that
# keeps the AI's 4x MSAA, against dev and against MSAA off. GPUSPLIT1's method
# and harness (docs/perf/gpusplit1/pi.sh, from which this is cut down): every
# run with the V3D job trace, switches exec'd through DDB_PATCH.
#
#   printf 'cd %s; sh pi.sh [label-regex] > pi.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
#   sh pi.sh down      # the restore alone
#
# D holds pyEfis/ (this branch) and writes runs/ and cfg/. CFG is DSP3j's
# config variants, the tree FRAME1 and GLFIN1 measured.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9539}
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
printf 'AER-9539 SVSMSAA1 (AVIONICS): pyefis.service stopped for the SVSMSAA1 matrix; labwc window rules DDB-* in ~/.config/labwc/rc.xml. Restore: sh %s/pyEfis/docs/perf/svsmsaa1/pi.sh down\n' "$D" > $HOME/.bench-session

rules add
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
echo "rev $(git -C $REPO rev-parse --short HEAD) $(git -C $REPO log -1 --format=%s | head -c 70)"

export PY SERVER=labwc REPO
export WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
P="DDB_PATCH=$REPO/docs/perf/svsmsaa1/switches.py"
c() { echo "DDB_CONFIG=$1/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 $P"; }
one=$(c $CFG/main-1920x1200)
T="GPUTRACE=1"
K="GPUTRACE=1 FEED_KEYS=parked WARM=40 SECS=20"
# label | runner env | probe env
S="GPUTRACE=1 WARM=25 SECS=10"
matrix() {
cat <<LIST
smoke-split|$S|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=1.0
smoke-split-fxaa|$S|$one GPUSPLIT_LEVER=lowres,fxaa GPUSPLIT_SCALE=1.0
base-r1|$T|$one
split-r1|$T|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=1.0
split-fxaa-r1|$T|$one GPUSPLIT_LEVER=lowres,fxaa GPUSPLIT_SCALE=1.0
msaa1-r1|$T|$one GPUSPLIT_MSAA=1
base-r2|$T|$one
split-r2|$T|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=1.0
split-fxaa-r2|$T|$one GPUSPLIT_LEVER=lowres,fxaa GPUSPLIT_SCALE=1.0
msaa1-r2|$T|$one GPUSPLIT_MSAA=1
cap-base|$K|$one
cap-split|$K|$one GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=1.0
cap-split-fxaa|$K|$one GPUSPLIT_LEVER=lowres,fxaa GPUSPLIT_SCALE=1.0
cap-msaa1|$K|$one GPUSPLIT_MSAA=1
x-base-aiover-r1|$T|$one GPUSPLIT_OFF=aiover
x-split-aiover-r1|$T|$one GPUSPLIT_OFF=aiover GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=1.0
x-msaa1-aiover-r1|$T|$one GPUSPLIT_OFF=aiover GPUSPLIT_MSAA=1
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
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9539\"}" \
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
