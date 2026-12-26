#!/bin/sh
# DSP3b (AER-8906): pyEfis's own two windows (main.displays) on the Pi under
# labwc, measured with DSP3j's harness. Run as a user unit, under the bench lock.
D=$HOME/bench-scratch/aer8906
LOG=$D/session.log
exec >> "$LOG" 2>&1
echo "== session $(date -Is)"
exec 9>/tmp/pyefis-bench.lock
flock -w 900 9 || { echo "LOCK BUSY"; exit 7; }
if [ -f "$HOME/.bench-session" ] && ! grep -q "issue=AER-8906" "$HOME/.bench-session"; then
  echo "HELD BY: $(cat $HOME/.bench-session)"; exit 8
fi
printf 'owner=AVIONICS\nissue=AER-8906\nuntil=%s\nnote=DSP3b: pyefis.service stopped; staged pyEfis aer-8906 from ~/bench-scratch/aer8906 (two windows). rc.xml untouched. Restore: systemctl --user start pyefis.service\n' \
  "$(date -u -d '+75 min' +%Y-%m-%dT%H:%M:%SZ)" > "$HOME/.bench-session"
echo "pyefis before: $(systemctl --user is-active pyefis.service) labwc: $(systemctl --user is-active labwc.service)"
grep -c -i windowrule "$HOME/.config/labwc/rc.xml" | sed 's/^/rc.xml window rules: /'
systemctl --user stop pyefis.service
export REPO=$D/pyEfis PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
echo "rev $(git -C $REPO rev-parse HEAD)"
run() {  # run <label> <variant> <content> [probe env...]
  label=$1 variant=$2 content=$3; shift 3
  d=$D/runs/$label; rm -rf "$d"
  CONTENT=$content EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-8906\", \"variant\": \"$variant\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-$label" -- \
    DDB_CONFIG=$D/cfg/$variant/default.yaml DDB_PATCH=$D/title_patch.py "$@"
  echo "$(date -Is) $label: $(tail -1 $d/run.log)"
}
for r in 1 2; do
  run one-r$r one "" DDB_MAIN_OUTPUT=HDMI-A-2
  run two-sixpack-r$r two-SIXPACK SIXPACK
  run two-map-r$r two-MOVING_MAP MOVING_MAP
done
# The look: two windows, map on the second output, both outputs grabbed mid-run.
( sleep 75; for o in HDMI-A-2 HDMI-A-1; do
    WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) grim -o $o $D/look-$o.png; done
  echo "grabbed $(ls $D/look-*.png | tr '\n' ' ')" ) &
SECS=60 run look two-MOVING_MAP MOVING_MAP
wait
systemctl --user start pyefis.service
sleep 45
echo "pyefis after: $(systemctl --user is-active pyefis.service) NRestarts=$(systemctl --user show -p NRestarts --value pyefis.service)"
journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -i -E "frame (monitor|supervisor)|Traceback" | head -4
rm -f "$HOME/.bench-session"
echo "== done $(date -Is)"
