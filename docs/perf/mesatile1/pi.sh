#!/bin/sh
# MESATILE1 (AER-9470, pyEfis#1136): the Pi 5 before/after matrix for Mesa
# with upstream fa7779c9, FRAME1's method (docs/perf/frame1: 30 s warm-up,
# 90 s measured, the full 20 Hz feed, interleaved repeats), plus the texel
# round trip (texcheck.py), the render-equality captures and live grabs.
#
# Three Mesa variants, chosen per process with LD_LIBRARY_PATH, so the bench's
# installed driver is never touched by this script:
#   stock  the installed 25.0.7-2+rpt4
#   ctl    our build of the same source, no change (build.sh out/ctl)
#   tile   our build plus fa7779c9 (out/tile)
# (texcheck also runs out/mut, the deliberate fault, which must fail.)
#
#   printf 'cd %s; sh m/pi.sh [phase-regex] > pi.log 2>&1\n' "$D" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
#
# D holds dev/ (origin/dev) and src/out/ (build.sh); writes runs/, tex/, cap/.
# CFG is DSP3j's config variants, the tree FRAME1 measured.
set -u
filter=${1:-.}
D=${D:-/data/bench-scratch/aer9470}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
DEV=$D/dev HERE=$(cd "$(dirname "$0")" && pwd)
PY=$HOME/pyEfis/.venv/bin/python
lib() { [ "$1" = stock ] || echo "LD_LIBRARY_PATH=$D/src/out/$1"; }
exec 9>/tmp/pyefis-bench.lock
echo "$(date -Is) waiting for the bench lock"
flock -w ${LOCK_WAIT:-14400} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
printf 'AER-9470 MESATILE1 (AVIONICS): pyefis.service stopped for the MESATILE1 matrix; labwc window rules DDB-* in ~/.config/labwc/rc.xml. Restore: sh %s/pi.sh down\n' "$HERE" > $HOME/.bench-session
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
  rm -f $HOME/.bench-session
}
if [ "$filter" = down ]; then down; exit 0; fi

rules add
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
export QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1
echo "rev $DEV $(git -C $DEV rev-parse --short HEAD) $(git -C $DEV log -1 --format=%s | head -c 70)"
sha256sum $D/src/out/*/*.so /usr/lib/aarch64-linux-gnu/libgallium-*.so

# 1. The texel round trip, every variant; mut must fail.
if echo tex | grep -qE "^($filter)"; then
  mkdir -p $D/tex
  for v in stock ctl tile mut stock-b tile-b; do
    # shellcheck disable=SC2046
    env $(lib ${v%-b}) $PY $HERE/texcheck.py > $D/tex/$v.txt 2>&1
    echo "tex $v rc=$? $(tail -1 $D/tex/$v.txt) | $(grep GL_VERSION $D/tex/$v.txt | sed 's/.*GL_VERSION //')"
  done
fi

# 2. FRAME1's matrix, the three variants interleaved. 1win = one 1920x1200
# display; six = plus the six-pack on the 1920x1080 second display.
export PY SERVER=labwc REPO=$DEV
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
two="$one DDB_SECOND=SIXPACK DDB_SECOND_OUTPUT=HDMI-A-1 DDB_SECOND_GEOM=1920x1080"
A="DDB_ATTRIB=1"
matrix() {
  for r in 1 2; do
    for c in 1win attrib-1win six attrib-six; do
      for v in stock ctl tile; do
        case $c in 1win|attrib-1win) p=$one ;; *) p=$two ;; esac
        case $c in attrib-*) p="$p $A" ;; esac
        case $c in *six) e=CONTENT=SIXPACK ;; *) e= ;; esac
        echo "$c-$v-r$r|$v|$e|$p"
      done
    done
  done
  for v in stock tile; do echo "grab-1win-$v|$v||$one"; done
  # perf-*: COMPOSE1's GUI-thread profile; not rate runs. Run alone: pi.sh perf-
  for v in stock ctl tile; do echo "perf-1win-$v|$v||$one"; done
}
maps() {  # which libgallium each probe process mapped
  sleep 40
  for p in $(pgrep -f "dual_display_bench.py probe"); do
    echo "pid $p: $(grep -o '/[^ ]*libgallium[^ ]*' /proc/$p/maps | sort -u | tr '\n' ' ')"
  done > "$1/libgallium.txt"
}
grabs() {  # live-window grabs of HDMI-A-2 through the measured window
  sleep 45
  i=0; while [ $i -lt 12 ]; do i=$((i+1)); grim -o HDMI-A-2 "$1/grab$i.png"; sleep 5; done
}
therm() { echo "$(vcgencmd get_throttled | cut -d= -f2) $(vcgencmd measure_temp | cut -d= -f2)"; }
# The build runs all four cores just before this: let the SoC cool first.
i=0; while [ $i -lt 90 ] && [ "$(vcgencmd measure_temp | tr -dc '0-9.' | cut -d. -f1)" -ge 62 ]; do i=$((i+1)); sleep 10; done
echo "$(date -Is) cooled for $((i * 10)) s: $(therm)"
matrix | while IFS='|' read -r label v renv penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  d=$D/runs/pi5-$label
  rm -rf "$d"; mkdir -p "$d"
  echo "$(date -Is) start $label throttled/temp $(therm)"
  maps "$d" &
  case $label in grab-*) grabs "$d" & ;; perf-*) sh $DEV/docs/perf/compose1/perf.sh "$d" 20 20 & ;; esac
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9470\", \"mesa\": \"$v\"}" \
    sh $DEV/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv $(lib $v)
  wait
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) | $(cut -c1-200 $d/libgallium.txt | tr '\n' ';')"
  sleep 5
done

# Fold the profiles inside the lock: perf script loads every core for minutes.
for d in $D/runs/pi5-perf-*; do
  [ -f $d/perf.data ] && echo "$(basename $d)" | grep -qE "^pi5-($filter)" || continue
  DEBUGINFOD_URLS=https://debuginfod.debian.net perf script --no-inline -i $d/perf.data \
    -F comm,tid,ip,sym,dso 2> $d/perf-script.err | $PY $DEV/docs/perf/compose1/fold.py > $d/perf.folded
  echo "$(date -Is) folded $(basename $d): $(wc -l < $d/perf.folded) stacks"
done

# 3. Render equality: svs_capture's offscreen frame, stock and tile, twice each.
if echo cap | grep -qE "^($filter)"; then
  mkdir -p $D/cap
  M=/data/makerplane-data
  for v in stock-a tile-a stock-b tile-b; do
    # shellcheck disable=SC2046
    (cd $DEV && env $(lib ${v%-?}) PYTHONPATH=src $PY tools/svs_capture.py --offscreen --lat 34.4275 --lon -119.8546 \
      --alt 500 --heading 87 --range 8 --tiles $M/terrain/tiles --water $M/water/current/water.sqlite \
      --nasr $M/navdata/current/airports.sqlite --dof $M/obstacles/current/obstacles.sqlite \
      --highways $M/highways/current/highways.sqlite --out $D/cap/$v.png > $D/cap/$v.log 2>&1)
    echo "cap $v rc=$? $(sha256sum $D/cap/$v.png | cut -c1-16)"
  done
fi

down
echo "$(date -Is) ALLDONE"
