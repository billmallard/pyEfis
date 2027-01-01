#!/bin/sh
# RENDER1 (AER-9467, pyEfis#1145): the Pi 5 matrix. Every drawing stack draws
# spike.py's picture in four scenes, two interleaved repeats, under the bench
# lock with pyefis.service stopped (pi-up.sh) and restored at the end
# (pi-down.sh). "sys" is pyEfis's own runtime (Debian's PyQt 6.9 / Qt 6.8.2);
# "new" is a scratch venv with PyQt 6.12 / Qt 6.12 from PyPI (Qt Quick, QRhi,
# Skia, wgpu).
#
#   setsid nohup sh pi.sh [variant-regex] [reps] > pi.log 2>&1 < /dev/null &
set -u
filter=${1:-.}
reps=${2:-1 2}
D=${D:-/data/bench-scratch/aer9467}
R=$D/pyEfis/tools/render1
exec 9>/tmp/pyefis-bench.lock
flock -w ${WAIT_SECS:-21600} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held; rev $(git -C $D/pyEfis rev-parse --short HEAD)"
sh $R/pi-up.sh
export QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) \
  QT_WAYLAND_DISABLE_WINDOWDECORATION=1 R1_MAIN_OUTPUT=HDMI-A-2 R1_SECOND_OUTPUT=HDMI-A-1
SYS=$HOME/pyEfis/.venv/bin/python
NEW=$D/venv612/bin/python
variants() {
cat <<LIST
sys-widget|$SYS|--backend widget
sys-widget-gl|$SYS|--backend widget-gl
sys-dev-hsi|$SYS|--backend dev-hsi
sys-cxx|$SYS|--backend cxx
sys-cxx-threads|$SYS|--backend cxx-threads
new-widget|$NEW|--backend widget
new-dev-hsi|$NEW|--backend dev-hsi
new-quick-painted|$NEW|--backend quick-painted
new-quick-sg|$NEW|--backend quick-sg
new-quick-sg-vk|$NEW|--backend quick-sg --rhi-api vulkan
new-quick-widget|$NEW|--backend quick-widget
new-rhi|$NEW|--backend rhi
new-rhi-vk|$NEW|--backend rhi --rhi-api vulkan
new-skia|$NEW|--backend skia
new-wgpu|$NEW|--backend wgpu
LIST
}
mkdir -p $D/runs
for rep in $reps; do
  for scene in "one 1 60" "full 1 30" "full 1 60" "full 2 30"; do
    set -- $scene
    variants | grep -E "^($filter)[^|]*[|]" | while IFS='|' read -r v py a; do
      label=$v-$1-w$2-$3hz-r$rep
      thr0=$(vcgencmd get_throttled 2>/dev/null)
      # shellcheck disable=SC2086
      timeout 120 $py $R/bench.py $a --layout $1 --windows $2 --hz $3 --warm 5 --secs 20 \
        --label $label --json $D/runs/$label.json > $D/runs/$label.log 2>&1
      rc=$?
      echo "$(date -Is) $label rc=$rc $thr0 $(vcgencmd measure_temp 2>/dev/null) $(python3 -c "import json;j=json.load(open('$D/runs/$label.json'));print('fps',j['frames_s_min'],'busy',j['gui_busy_ms_s'],'cpu',j['proc_cpu_cores'])" 2>/dev/null || tail -2 $D/runs/$label.log | tr '\n' ' ' | cut -c1-200)"
      sleep 2
    done
  done
done
# Captures: each stack's frame at t = 3 s, one instrument, and dev's HSI
mkdir -p $D/cap
variants | grep -E "^($filter)[^|]*[|]" | while IFS='|' read -r v py a; do
  # shellcheck disable=SC2086
  timeout 60 $py $R/bench.py $a --layout one --capture $D/cap/$v.png --at 3.0 > $D/cap/$v.log 2>&1
  echo "$(date -Is) cap $v rc=$?"
done
sh $R/pi-down.sh
echo "$(date -Is) ALLDONE"
