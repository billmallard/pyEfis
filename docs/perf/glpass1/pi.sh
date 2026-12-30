#!/bin/sh
# GLPASS1 (AER-9469, pyEfis#1141): the Pi 5 matrix, FRAME1's method
# (docs/perf/frame1: 30 s warm-up, 90 s measured, the full 20 Hz feed,
# interleaved repeats) and COMPOSE1's compose timer. One tree (this branch: dev
# plus docs/perf/glpass1); the prototype is the DDB_PATCH glpass.py, so "dev" is
# the same tree with no patch. Takes the bench lock for all of it, stops
# pyefis.service, adds the DDB-MAIN labwc window rule, and removes it and
# restarts the service at the end.
#
#   printf 'cd %s; sh pi.sh [label-regex] > pi.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
#
# D holds pyEfis/ (a clone of this branch) and writes runs/. CFG is DSP3j's
# config variants, the tree FRAME1, COMPOSE1 and GLFIN1 measured.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9469}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
REPO=$D/pyEfis
HERE=$REPO/docs/perf/glpass1
PY=$HOME/pyEfis/.venv/bin/python
exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
printf 'AER-9469 GLPASS1 (AVIONICS): pyefis.service stopped for the GLPASS1 matrix; labwc window rule DDB-MAIN in ~/.config/labwc/rc.xml. Restore: sh %s/pi.sh down\n' "$HERE" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml

rules() {  # rules add|remove: only the lines this script added
  $PY - "$R" "$1" "$D/rules-added" <<'PY'
import os, sys
p, how, mark = sys.argv[1:]
want = {"DDB-MAIN": "HDMI-A-2"}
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
  rm -f $HOME/.bench-session
}
if [ "$filter" = down ]; then down; exit 0; fi

rules add
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
echo "rev $REPO $(git -C $REPO rev-parse --short HEAD) $(git -C $REPO log -1 --format=%s | head -c 70)"
git -C $REPO status --short | head -5

export PY SERVER=labwc REPO
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
A="DDB_ATTRIB=1"
G="DDB_PATCH=$HERE/glpass.py"
# label | runner env | probe env. dev = no patch; gl and img = the prototype's
# two drawing modes; off = the patch loaded with nothing changed (its overhead).
matrix() {
cat <<LIST
1win-dev-r1||$one
1win-gl-r1||$one $G GLPASS_MODE=gl
1win-img-r1||$one $G GLPASS_MODE=img
attrib-dev-r1||$one $A
attrib-gl-r1||$one $A $G GLPASS_MODE=gl
attrib-img-r1||$one $A $G GLPASS_MODE=img
1win-dev-r2||$one
1win-gl-r2||$one $G GLPASS_MODE=gl
1win-img-r2||$one $G GLPASS_MODE=img
attrib-dev-r2||$one $A
attrib-gl-r2||$one $A $G GLPASS_MODE=gl
attrib-img-r2||$one $A $G GLPASS_MODE=img
1win-off-r1||$one $G GLPASS_MODE=off
comptime-dev||$one DDB_PATCH=$REPO/docs/perf/compose1/comptime.py
comptime-gl||$one $G GLPASS_MODE=gl GLPASS_COMPTIME=1
comptime-img||$one $G GLPASS_MODE=img GLPASS_COMPTIME=1
grab-dev|FEED_KEYS=parked|$one
grab-gl|FEED_KEYS=parked|$one $G GLPASS_MODE=gl
grab-img|FEED_KEYS=parked|$one $G GLPASS_MODE=img
LIST
}
grabs() {  # live-window grabs of HDMI-A-2 through the measured window
  sleep 45
  i=0; while [ $i -lt 12 ]; do i=$((i+1)); grim -o HDMI-A-2 "$1/grab$i.png"; sleep 5; done
}
matrix | while IFS='|' read -r label renv penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  d=$D/runs/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label"
  case $label in grab-*) mkdir -p "$d"; grabs "$d" & ;; esac
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9469\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) glpass=$(head -c 200 $d/probe1.jsonl.glpass.json 2>/dev/null | tr -d '\n ')"
  sleep 5
done

down
echo "$(date -Is) ALLDONE"
