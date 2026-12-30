#!/bin/sh
# RENDER1 (AER-9467): today's dev, the whole EFIS, with FRAME1's harness and
# method on the Pi 5 (docs/perf/frame1/pi.sh): DSP3j's main-1920x1200 config,
# the 36-key feed at 20 Hz, 30 s warm-up, 90 s measured; one display and the
# six-pack second display, two plain repeats each, and one attributed run.
# The tree run is this branch's clone: dev plus tools/render1 and the record.
#
#   setsid nohup sh frame1-pi.sh > frame1-pi.log 2>&1 < /dev/null &
set -u
D=${D:-/data/bench-scratch/aer9467}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
R=$D/pyEfis/tools/render1
exec 9>/tmp/pyefis-bench.lock
flock -w ${WAIT_SECS:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held; rev $(git -C $D/pyEfis rev-parse --short HEAD)"
sh $R/pi-up.sh
export REPO=$D/pyEfis PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
two="$one DDB_SECOND=SIXPACK DDB_SECOND_OUTPUT=HDMI-A-1 DDB_SECOND_GEOM=1920x1080"
cat <<LIST | while IFS='|' read -r label renv penv; do
1win-r1||$one
six-r1|CONTENT=SIXPACK|$two
1win-r2||$one
six-r2|CONTENT=SIXPACK|$two
attrib-1win-r1||$one DDB_ATTRIB=1
LIST
  d=$D/frame1/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9467\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-${label%-r[0-9]}" -- $penv
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
  sleep 5
done
sh $R/pi-down.sh
echo "$(date -Is) ALLDONE"
