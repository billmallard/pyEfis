#!/bin/sh
# COMPOSE1 (AER-9371, pyEfis#1097): the main window's GL compose and swap on
# the Pi 5, measured with FRAME1's harness and method (30 s warm-up, 90 s
# measured, the full 20 Hz feed, interleaved repeats). Takes the bench lock for
# the whole matrix, stops pyefis.service, adds the DDB-MAIN labwc window rule,
# and restores all of it at the end (pi-down.sh).
#
#   setsid nohup sh pi.sh [label-regex] > pi.log 2>&1 < /dev/null &
#
# D holds pyEfis/ (a clone of this branch) and runs/. CFG is DSP3j's config
# variants, the tree FRAME1 measured.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9371}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
HERE=$D/pyEfis/docs/perf/compose1
exec 9>/tmp/pyefis-bench.lock
flock -w 3600 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
printf 'AER-9371 COMPOSE1 (AVIONICS): pyefis.service stopped for the COMPOSE1 matrix; labwc DDB window rules in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9371). Restore: sh %s/pi-down.sh\n' "$HERE" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9371 ] || cp -p $R $R.pre-aer9371
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = ('    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
         '    <windowRule title="DDB-SECOND"><action name="MoveToOutput" output="HDMI-A-1"/></windowRule>\n')
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
diff $R.pre-aer9371 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service

export REPO=$D/pyEfis PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
A="DDB_ATTRIB=1"
# Qt's own log of every compose: "Composing and flushing <region> ..."
L="QT_LOGGING_RULES=qt.qpa.backingstore.debug=true"
# Experiments: a DDB_PATCH file from this directory (see the README).
P() { echo "DDB_PATCH=$HERE/$1.py"; }
# label | runner env | probe env
matrix() {
cat <<LIST
1win-r1||$one
attrib-1win-r1||$one $A
region-1win||$one $L
perf-1win||$one
1win-r2||$one
attrib-1win-r2||$one $A
LIST
[ -f "$HERE/matrix-extra.txt" ] && sed "s#@ONE@#$one#; s#@A@#$A#; s#@HERE@#$HERE#g" "$HERE/matrix-extra.txt"
}
echo "rev $(git -C $REPO rev-parse --short HEAD) $(git -C $REPO log -1 --format=%s | head -c 70)"
matrix | grep -E "^($filter)" | while IFS='|' read -r label renv penv; do
  d=$D/runs/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label"
  case $label in
    perf-*) sh $HERE/perf.sh "$d" 20 20 & ;;
  esac
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9371\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
sh $HERE/pi-down.sh
echo "$(date -Is) ALLDONE"
