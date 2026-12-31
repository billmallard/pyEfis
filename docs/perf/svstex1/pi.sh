#!/bin/sh
# SVSTEX1 (AER-9538): the ground texture read from a lattice texture against
# dev's per-pixel hash, on the Pi 5 at 1920x1200. GPUSPLIT1's method and trace
# (docs/perf/gpusplit1: 30 s warm-up, 90 s measured, the 20 Hz feed, V3D job
# trace), dev and this branch interleaved, three repeats, with the texture off
# (GPUSPLIT1's notex lever, on dev) as the floor. Then parked live grabs of
# both trees and exact offscreen captures of both at fixed poses.
#
#   printf 'cd %s; sh pi.sh [label-regex] > pi.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
#   sh pi.sh down      # the restore alone
#
# D holds dev/ (pyEfis dev) and pyEfis/ (this branch) and writes runs/.
# Round 1 (labels to cap-tex) ran pyEfis/ at ebfe32cf, the lattice texture.
# Round 2 (r4-r6) adds lat/, a worktree at ebfe32cf, beside pyEfis/ with the
# faded octaves' reads skipped:  sh pi.sh '(smoke-tex|dev-r[4-6]|lat-|skip-|caps)'
# TREES lists the trees the caps step renders.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9538}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
TILES=${TILES:-/data/makerplane-data/terrain/tiles}
RUNS=${RUNS:-$D/runs}
PY=$HOME/pyEfis/.venv/bin/python
R=$HOME/.config/labwc/rc.xml
G=$D/pyEfis/docs/perf/gpusplit1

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
  sudo -n ls /sys/kernel/tracing/instances/
  rm -f $HOME/.bench-session
}

exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
if [ "$filter" = down ]; then down; exit 0; fi
printf 'AER-9538 SVSTEX1 (AVIONICS): pyefis.service stopped for the SVSTEX1 matrix; labwc window rule DDB-MAIN in ~/.config/labwc/rc.xml. Restore: sh %s/pyEfis/docs/perf/svstex1/pi.sh down\n' "$D" > $HOME/.bench-session

rules add
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
for t in ${TREES:-dev pyEfis}; do echo "tree $t $(git -C $D/$t rev-parse --short HEAD) $(git -C $D/$t log -1 --format=%s | head -c 70)"; done

export PY SERVER=labwc
export WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 DDB_PATCH=$G/switches.py"
T="GPUTRACE=1"
K="GPUTRACE=1 FEED_KEYS=parked WARM=40 SECS=20"
S="GPUTRACE=1 WARM=25 SECS=10"
# label | tree | runner env | probe env
matrix() {
cat <<LIST
smoke-dev|dev|$S|$one
smoke-tex|pyEfis|$S|$one
dev-r1|dev|$T|$one
tex-r1|pyEfis|$T|$one
notex-r1|dev|$T|$one GPUSPLIT_LEVER=notex
dev-r2|dev|$T|$one
tex-r2|pyEfis|$T|$one
notex-r2|dev|$T|$one GPUSPLIT_LEVER=notex
dev-r3|dev|$T|$one
tex-r3|pyEfis|$T|$one
notex-r3|dev|$T|$one GPUSPLIT_LEVER=notex
cap-dev|dev|$K|$one
cap-tex|pyEfis|$K|$one
dev-r4|dev|$T|$one
lat-r4|lat|$T|$one
skip-r4|pyEfis|$T|$one
dev-r5|dev|$T|$one
lat-r5|lat|$T|$one
skip-r5|pyEfis|$T|$one
dev-r6|dev|$T|$one
lat-r6|lat|$T|$one
skip-r6|pyEfis|$T|$one
LIST
}
grabs() {  # live-output grabs during a parked capture run
  sleep 50
  i=0; while [ $i -lt 3 ]; do i=$((i+1)); grim -o HDMI-A-2 "$1/grab$i.png"; sleep 3; done
}
rm -f $D/smoke-failed
matrix | while IFS='|' read -r label tree renv penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  case $label in smoke-*) ;; *) [ -f $D/smoke-failed ] && { echo "$(date -Is) SMOKE FAILED, matrix skipped"; break; } ;; esac
  d=$RUNS/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label $(vcgencmd get_throttled) $(vcgencmd measure_temp)"
  case $label in cap-*) mkdir -p "$d"; grabs "$d" & ;; esac
  # shellcheck disable=SC2086
  env REPO=$D/$tree $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9538\", \"tree\": \"$tree\"}" \
    sh $D/$tree/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) gpu=$(cat $d/gputrace.log 2>/dev/null)"
  case $label in smoke-*)
    if ! tail -1 $d/run.log | grep -q "RESULT ok" || grep -q Traceback $d/journal1.txt || [ ! -s $d/gputrace.txt.json ]; then
      echo "SMOKE FAIL $label"; grep -h -A12 Traceback $d/journal1.txt | head -40; touch $D/smoke-failed
    fi ;;
  esac
  sleep 5
done

# Exact frames: svs_capture offscreen on the V3D, both trees, each pose twice
# (a render-equality claim needs the base repeated).
if echo caps | grep -qE "^($filter)"; then
  mkdir -p $RUNS/caps
  while read -r pose args; do
    for t in ${TREES:-dev pyEfis}; do for k in 1 2; do
      env $DISPLAY_ENV PYTHONPATH=$D/$t/src timeout 120 $PY $D/$t/tools/svs_capture.py --offscreen \
        --tiles $TILES --width 1248 --height 1200 --terrain-only $args \
        --out $RUNS/caps/$pose-$t-$k.png > $RUNS/caps/$pose-$t-$k.log 2>&1
      echo "$(date -Is) cap $pose $t $k rc=$? $(sha256sum $RUNS/caps/$pose-$t-$k.png 2>/dev/null | cut -c1-16)"
    done; done
  done <<POSES
hills --lat 34.45 --lon -119.75 --alt 2500 --heading 20 --pitch -3
coast --lat 34.43 --lon -119.84 --alt 4500 --heading 270 --pitch -2
valley --lat 34.60 --lon -120.15 --alt 1600 --heading 100 --pitch -4
POSES
fi

down
echo "$(date -Is) ALLDONE"
