#!/bin/sh
# FRAME1 (AER-9297, pyEfis#1077): the Pi 5 attribution matrix, DSP3j's method
# (30 s warm-up, 90 s measured, the full 20 Hz feed, interleaved repeats).
# Takes the bench lock for the whole matrix, stops pyefis.service, adds the
# DDB-MAIN/DDB-SECOND labwc window rules, and restores all of it at the end.
#
#   setsid nohup sh pi.sh [label-regex] > pi.log 2>&1 < /dev/null &
#
# D holds pyEfis/ (a clone of this branch on dev) and runs/. CFG is DSP3j's
# config variants (docs/perf/dsp3j/build_config.py over the Pi's live config of
# 2026-12-24), the same tree SVSGL1 and SVSGL2 measured.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9297}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
exec 9>/tmp/pyefis-bench.lock
flock -w 900 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
printf 'AER-9297 FRAME1 (AVIONICS): pyefis.service stopped for the FRAME1 matrix; labwc DDB window rules in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9297). Restore: sh %s/pyEfis/docs/perf/frame1/pi-down.sh\n' "$D" > $HOME/.bench-session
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
diff $R.pre-aer9297 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service

export REPO=$D/pyEfis PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
# Control: FIXCOAL1 off (the same config plus "FixCoalesce: false" in main/managed.yaml)
nocoal="DDB_CONFIG=$D/cfg/main-1920x1200-nocoal/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
two() { echo "$one DDB_SECOND=$1 DDB_SECOND_OUTPUT=HDMI-A-1 DDB_SECOND_GEOM=1920x1080"; }
A="DDB_ATTRIB=1"
V="DDB_ATTRIB=1 V3D_DEBUG=perf"
# label | runner env | probe env
matrix() {
cat <<LIST
1win-r1||$one
attrib-1win-r1||$one $A
six-r1|CONTENT=SIXPACK|$(two SIXPACK)
attrib-six-r1|CONTENT=SIXPACK|$(two SIXPACK) $A
drv-1win||$one $V
drv-six|CONTENT=SIXPACK|$(two SIXPACK) $V
1win-r2||$one
attrib-1win-r2||$one $A
six-r2|CONTENT=SIXPACK|$(two SIXPACK)
attrib-six-r2|CONTENT=SIXPACK|$(two SIXPACK) $A
map-r1|CONTENT=MOVING_MAP|$(two MOVING_MAP)
attrib-map-r1|CONTENT=MOVING_MAP|$(two MOVING_MAP) $A
map-r2|CONTENT=MOVING_MAP|$(two MOVING_MAP)
attrib-map-r2|CONTENT=MOVING_MAP|$(two MOVING_MAP) $A
drv-map|CONTENT=MOVING_MAP|$(two MOVING_MAP) $V
gdb-1win||$one $V
gdb-six|CONTENT=SIXPACK|$(two SIXPACK) $V
1win-r3||$one
nocoal-1win-r1||$nocoal
1win-r4||$one
nocoal-1win-r2||$nocoal
wait-1win||$one $A DDB_WAITS=1
wait-six|CONTENT=SIXPACK|$(two SIXPACK) $A DDB_WAITS=1
pmp-1win||$one
LIST
}
echo "rev $(git -C $REPO rev-parse --short HEAD) $(git -C $REPO log -1 --format=%s | head -c 70)"
matrix | grep -E "^($filter)" | while IFS='|' read -r label renv penv; do
  d=$D/runs/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label"
  case $label in
    gdb-*) sh $REPO/docs/perf/frame1/gdbstack.sh "$d" 100 & ;;
    pmp-*) sh $REPO/docs/perf/frame1/pmp.sh "$d" 400 & ;;
  esac
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9297\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) blocks=$(grep -c 'Blocking on' $d/journal1.txt 2>/dev/null)"
  sleep 5
done
sh $REPO/docs/perf/frame1/pi-down.sh
echo "$(date -Is) ALLDONE"
