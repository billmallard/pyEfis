#!/bin/sh
# SVSGL1 (AER-8918): one 1-window 1920x1200 DSP3j run. run.sh <label> [probe env...]
D=$HOME/bench-scratch/aer8918
label=$1; shift
export REPO=$D/pyEfis PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
export EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-8918\"}"
d=$D/runs/pi5-$label
rm -rf "$d"
echo "$(date -Is) start $label"
sh $REPO/tools/dual_display_bench.sh "$d" "pi5-$label" -- DDB_CONFIG=$D/cfg/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2 "$@"
echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
