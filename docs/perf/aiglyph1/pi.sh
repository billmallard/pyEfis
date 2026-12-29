#!/bin/sh
# AIGLYPH1 (AER-9373, pyEfis#1095): before/after on the Pi 5, FRAME1's method.
#   setsid nohup sh pi.sh [label-regex] > pi.log 2>&1 < /dev/null &
# D holds dev/ (the base) and fix/ (this branch). Takes the bench lock for the
# whole run, stops pyefis.service, adds FRAME1's DDB labwc window rules, and
# restores all of it at the end (pi-down.sh).
#  1. Frames: docs/perf/aiglyph1/capture.py at fixed poses, level and banked,
#     each tree twice (symbology only, and two with terrain).
#  2. FRAME1 runs, dev and fix interleaved: attrib (the AI paint row),
#     drv (V3D_DEBUG=perf: driver messages in the measured window), gdb
#     (native stack at each block), and plain rate runs.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9373}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
PFX=${PFX:-}   # run-label prefix: round 2 (the label warm-up) used PFX=v2-
here=$D/fix/docs/perf/aiglyph1
exec 9>/tmp/pyefis-bench.lock
flock -w 7200 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
printf 'AER-9373 AIGLYPH1 (AVIONICS): pyefis.service stopped for the AIGLYPH1 before/after; labwc DDB window rules in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9373). Restore: sh %s/pi-down.sh\n' "$here" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9373 ] || cp -p $R $R.pre-aer9373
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
for t in dev fix; do echo "$t $(git -C $D/$t rev-parse --short HEAD) $(git -C $D/$t log -1 --format=%s | head -c 70)"; done

# 1. Frames. heading pitch roll; "t" = with terrain (KSBA), else symbology only.
# On the Pi's aarch64, dev's old rotate-back left the label matrix off identity
# at rolls 28 (m22 1+ulp), -20.7 (m11 1+2ulp), -17.4 (1+2ulp), -29.9 (1-ulp):
# the cases that used a second glyph cache. The other rolls stayed identity.
if echo frames | grep -qE "^($filter)"; then
  for t in dev fix; do for rep in 1 2; do
    while read -r name hd pt rl mode; do
      out=$D/frames/$PFX$t-r$rep/$name.png; mkdir -p "$(dirname "$out")"
      extra="--symbology-only"
      [ "$mode" = t ] && extra="--tiles /data/makerplane-data/terrain/tiles --range 15"
      # shellcheck disable=SC2086
      env $DISPLAY_ENV PYTHONPATH=$D/$t/src timeout 120 $PY $here/capture.py --offscreen \
        --width 1024 --height 600 --lat 34.4275 --lon -119.8546 --alt 3000 \
        --heading $hd --pitch $pt --roll $rl $extra --out "$out" > "$out.log" 2>&1
      echo "$(date -Is) frame $t r$rep $name rc=$? $(sha256sum "$out" 2>/dev/null | cut -c1-16)"
    done <<POSES
level-087 87 3 0 s
bank-087-r15 87 3 15 s
bank-087-l22 87 3 -22.5 s
bank-213-r7 213.4 -2 7.3 s
bank-213-l13 213.4 -2 -12.9 s
bank-311-r28 311 5 28 s
ulp-087-l21 87 3 -20.7 s
ulp-213-l17 213.4 -2 -17.4 s
ulp-311-l30 311 5 -29.9 s
terrain-level-087 87 3 0 t
terrain-bank-087-r15 87 3 15 t
POSES
  done; done
fi

# 2. FRAME1 runs.
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
A="DDB_ATTRIB=1"
V="DDB_ATTRIB=1 V3D_DEBUG=perf"
matrix() {
cat <<LIST
dev-attrib-r1|dev|$one $A
fix-attrib-r1|fix|$one $A
dev-drv|dev|$one $V
fix-drv|fix|$one $V
fix-attrib-r2|fix|$one $A
dev-attrib-r2|dev|$one $A
fix-gdb|fix|$one $V
dev-gdb|dev|$one $V
dev-1win|dev|$one
fix-1win|fix|$one
LIST
}
matrix | grep -E "^($filter)" | while IFS='|' read -r label tree penv; do
  d=$D/runs/pi5-$PFX$label
  rm -rf "$d"
  echo "$(date -Is) start $label"
  case $label in
    *-gdb) sh $D/fix/docs/perf/frame1/gdbstack.sh "$d" 100 & ;;
  esac
  # shellcheck disable=SC2086
  env REPO=$D/$tree EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9373\", \"tree\": \"$tree\"}" \
    sh $D/$tree/tools/dual_display_bench.sh "$d" "pi5-$PFX$label" -- $penv
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) blocks=$(grep -c 'Blocking on' $d/journal1.txt 2>/dev/null) gdb=$(grep -c '=== block' $d/gdb.txt 2>/dev/null)"
  sleep 5
done
sh $here/pi-down.sh
echo "$(date -Is) ALLDONE"
