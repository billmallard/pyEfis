#!/bin/sh
# GLFIN1 (AER-9375, pyEfis#1093): the Pi 5 before/after matrix, FRAME1's method
# (docs/perf/frame1: 30 s warm-up, 90 s measured, the full 20 Hz feed,
# interleaved repeats), plus the compose sync check and the render-equality
# captures. Takes the bench lock for all of it, stops pyefis.service, adds its
# labwc window rules, and removes them and restarts the service at the end.
#
#   printf 'cd %s; sh pi.sh [phase-regex] > pi.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
#
# D holds dev/ (origin/dev) and fix/ (this branch) clones and writes runs/,
# sync/ and cap/. CFG is DSP3j's config variants, the tree FRAME1 measured.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9375}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
DEV=$D/dev FIX=$D/fix
PY=$HOME/pyEfis/.venv/bin/python
exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
printf 'AER-9375 GLFIN1 (AVIONICS): pyefis.service stopped for the GLFIN1 matrix; labwc window rules GLFIN1-SYNC/DDB-* in ~/.config/labwc/rc.xml. Restore: sh %s/fix/docs/perf/glfin1/pi.sh down\n' "$D" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml

rules() {  # rules add|remove: only the lines this script added
  $PY - "$R" "$1" "$D/rules-added" <<'PY'
import os, sys
p, how, mark = sys.argv[1:]
want = {"DDB-MAIN": "HDMI-A-2", "DDB-SECOND": "HDMI-A-1", "GLFIN1-SYNC": "HDMI-A-2"}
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
  journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -E "GLFIN1|Traceback" | head -4
  rm -f $HOME/.bench-session
}
if [ "$filter" = down ]; then down; exit 0; fi

rules add
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
export QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1
for r in $DEV $FIX; do echo "rev $r $(git -C $r rev-parse --short HEAD) $(git -C $r log -1 --format=%s | head -c 70)"; done

# 1. The compose sync check (tools/gl_compose_sync_check.py). dev: Qt's
# glFinish; fix: --vendor-sync (the switch main() makes). Controls: --lag 1
# must read stale on every grab, --drop 3 partial on some.
SC=$FIX/tools/gl_compose_sync_check.py
sync1() {  # label quads grabs run-args...
  label=$1 q=$2 n=$3; shift 3
  mkdir -p $D/sync
  $PY $SC run --secs 900 --quads $q "$@" > $D/sync/$label.run.log 2>&1 &
  rp=$!
  sleep 10
  $PY $SC check --grabs $n --quads $q --output HDMI-A-2 > $D/sync/$label.json
  kill -INT $rp 2>/dev/null; kill $rp 2>/dev/null; wait $rp 2>/dev/null
  echo "$(date -Is) sync $label: $(head -c 300 $D/sync/$label.json)"
  sleep 2
}
if echo sync | grep -qE "^($filter)"; then
  sync1 finish-q60 60 300
  sync1 flush-q60 60 300 --vendor-sync
  sync1 finish-q200 200 300
  sync1 flush-q200 200 300 --vendor-sync
  sync1 control-lag 60 60 --vendor-sync --lag 1
  sync1 control-drop 60 120 --vendor-sync --drop 3
fi

# 2. FRAME1's matrix, dev and fix interleaved. 1win = one 1920x1200 display;
# six = plus the six-pack on the 1920x1080 second display.
export PY SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
two() { echo "$one DDB_SECOND=$1 DDB_SECOND_OUTPUT=HDMI-A-1 DDB_SECOND_GEOM=1920x1080"; }
A="DDB_ATTRIB=1"
matrix() {
cat <<LIST
1win-dev-r1|$DEV||$one
1win-fix-r1|$FIX||$one
attrib-1win-dev-r1|$DEV||$one $A
attrib-1win-fix-r1|$FIX||$one $A
six-dev-r1|$DEV|CONTENT=SIXPACK|$(two SIXPACK)
six-fix-r1|$FIX|CONTENT=SIXPACK|$(two SIXPACK)
1win-dev-r2|$DEV||$one
1win-fix-r2|$FIX||$one
attrib-1win-dev-r2|$DEV||$one $A
attrib-1win-fix-r2|$FIX||$one $A
six-dev-r2|$DEV|CONTENT=SIXPACK|$(two SIXPACK)
six-fix-r2|$FIX|CONTENT=SIXPACK|$(two SIXPACK)
grab-1win-dev|$DEV||$one
grab-1win-fix|$FIX||$one
LIST
}
grabs() {  # live-window grabs of HDMI-A-2 through the measured window
  sleep 45
  i=0; while [ $i -lt 12 ]; do i=$((i+1)); grim -o HDMI-A-2 "$1/grab$i.png"; sleep 5; done
}
matrix | while IFS='|' read -r label repo renv penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  d=$D/runs/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label"
  case $label in grab-*) mkdir -p "$d"; grabs "$d" & ;; esac
  # shellcheck disable=SC2086
  env $renv REPO=$repo EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9375\"}" \
    sh $repo/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) glfin1=$(grep -c 'force_gl_vendor overridden' $d/journal1.txt 2>/dev/null)"
  sleep 5
done

# 3. Render equality: svs_capture's offscreen frame with and without the
# vendor switch, twice each (svs_capture does not run main(), so the switch
# is set in its environment the way main() sets it).
if echo cap | grep -qE "^($filter)"; then
  mkdir -p $D/cap
  M=/data/makerplane-data
  for v in finish-a flush-a finish-b flush-b; do
    case $v in flush-*) fv="force_gl_vendor=Broadcom (synced like Intel, pyEfis GLFIN1)" ;; *) fv="GLFIN1_NONE=1" ;; esac
    (cd $FIX && env "$fv" PYTHONPATH=src $PY tools/svs_capture.py --offscreen --lat 34.4275 --lon -119.8546 \
      --alt 500 --heading 87 --range 8 --tiles $M/terrain/tiles --water $M/water/current/water.sqlite \
      --nasr $M/navdata/current/airports.sqlite --dof $M/obstacles/current/obstacles.sqlite \
      --highways $M/highways/current/highways.sqlite --out $D/cap/$v.png > $D/cap/$v.log 2>&1)
    echo "cap $v rc=$? $(sha256sum $D/cap/$v.png | cut -c1-16) $(grep -c 'force_gl_vendor overridden' $D/cap/$v.log)"
  done
fi

down
echo "$(date -Is) ALLDONE"
