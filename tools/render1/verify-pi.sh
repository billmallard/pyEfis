#!/bin/sh
# RENDER1 (AER-9467): what reaches the Pi's screen. Each stack runs the one-
# instrument scene for 12 s; at 7 s grim grabs HDMI-A-2. Skia's and wgpu's own
# framebuffer captures on the Pi did not show the picture (Skia black, wgpu
# missing triangles), so this checks the screen itself. grim on the Pi returns
# RGB565: compare the grabs with each other, not with absolute values.
#
#   setsid nohup sh verify-pi.sh > verify-pi.log 2>&1 < /dev/null &
set -u
D=${D:-/data/bench-scratch/aer9467}
R=$D/pyEfis/tools/render1
exec 9>/tmp/pyefis-bench.lock
flock -w ${WAIT_SECS:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held; rev $(git -C $D/pyEfis rev-parse --short HEAD)"
sh $R/pi-up.sh
export QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) \
  QT_WAYLAND_DISABLE_WINDOWDECORATION=1 R1_MAIN_OUTPUT=HDMI-A-2
SYS=$HOME/pyEfis/.venv/bin/python
NEW=$D/venv612/bin/python
mkdir -p $D/verify
cat <<LIST | while IFS='|' read -r v py a; do
sys-widget|$SYS|--backend widget
new-skia|$NEW|--backend skia
new-wgpu|$NEW|--backend wgpu
new-rhi-vk|$NEW|--backend rhi --rhi-api vulkan
new-quick-sg|$NEW|--backend quick-sg
LIST
  # shellcheck disable=SC2086
  R1_WGPU_PRESENT=bitmap timeout 60 $py $R/bench.py $a --layout one --hz 30 --warm 2 --secs 10 \
    --label verify-$v --json $D/verify/$v.json > $D/verify/$v.log 2>&1 &
  sleep 7
  grim -o HDMI-A-2 $D/verify/$v-screen.png
  wait
  echo "$(date -Is) $v rc=$? grab=$(stat -c %s $D/verify/$v-screen.png 2>/dev/null)"
done
sh $R/pi-down.sh
echo "$(date -Is) ALLDONE"
