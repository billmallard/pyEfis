#!/bin/sh
# RENDER1 (AER-9467, pyEfis#1145): the Beelink matrix, FRAME1's bench mode
# (pyefis.service stopped, a transient X on :0, the empty HDMI-2 forced on at
# the Pi's 1920x1200 for the main window, the second window on HDMI-1). Waits
# for an idle sim bench and no hold, takes the lock, builds what it needs the
# first time (a PyQt 6.12 venv; the C++ core on Ubuntu's Qt 6.4 headers against
# the pyEfis venv's Qt 6.8 libraries), and restores the kiosk at the end.
# "sys" is pyEfis's own venv (PyQt 6.8.0 / Qt 6.8.1).
#
#   printf 'cd %s; sh bl.sh [variant-regex] [reps] > bl.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
set -u
filter=${1:-.}
reps=${2:-1 2}
D=$HOME/bench-scratch/aer9467
R=$D/pyEfis/tools/render1
SYS=$HOME/pyefis-venv/bin/python
NEW=$D/venv612/bin/python
idle() { curl -s -m 10 http://10.110.10.167:8770/health | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('queue') and not j.get('xplane_running') else 1)"; }
free() { [ ! -s $HOME/.bench-session ] && idle; }
end=$(( $(date +%s) + ${WAIT_SECS:-21600} ))
exec 9>/tmp/pyefis-bench.lock
while :; do
  if free && flock -w 60 9; then
    free && break
    flock -u 9
  fi
  [ $(date +%s) -lt $end ] || { echo "$(date -Is) BENCH NEVER FREE"; exit 10; }
  sleep 120
done
echo "$(date -Is) lock held, sim bench idle; rev $(git -C $D/pyEfis rev-parse --short HEAD)"
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9467 RENDER1 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restore: sh %s/docs/perf/frame1/bl-down.sh\n' "$D/pyEfis" > $HOME/.bench-session
if [ ! -x $NEW ]; then
  python3 -m venv $D/venv612 && $D/venv612/bin/pip install -q "PyQt6==6.12.2" "PyQt6-Qt6==6.12.1" \
    numpy skia-python wgpu rendercanvas > $D/pip.log 2>&1
  # pyEfis's other dependencies (dev-hsi) from its own venv, after the new PyQt
  $SYS -c "import site;print(site.getsitepackages()[0])" > $($NEW -c "import site;print(site.getsitepackages()[0])")/zz-pyefis.pth
fi
$NEW -c "import PyQt6.QtCore as q, skia, wgpu; print('new venv', q.qVersion(), skia.__version__, wgpu.__version__)"
if [ ! -f $R/build/libspike_core.so ]; then
  mkdir -p $D/apt && (cd $D/apt && apt-get download qt6-base-dev > /dev/null 2>&1 && dpkg-deb -x qt6-base-dev_*.deb root)
  QL=$($SYS -c "import PyQt6,os;print(os.path.dirname(PyQt6.__file__)+'/Qt6/lib')")
  sh $R/build.sh $D/apt/root/usr/include/x86_64-linux-gnu/qt6 $QL
fi
A=$D/a
mkdir -p $A
printf '#!/bin/sh\nxset s off -dpms s noblank 2>/dev/null\nxsetroot -solid black 2>/dev/null\nexec sleep 86400\n' > $A/xhold.sh
systemctl --user stop pyefis.service; sleep 3
systemd-run --user --quiet --unit=ddb-x xinit /bin/sh $A/xhold.sh -- :0 vt1 -nolisten tcp
sleep 4
systemctl --user is-active ddb-x
(export DISPLAY=:0
 echo on | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null; sleep 2
 xrandr --newmode ddb1920x1200 154.00 1920 1968 2000 2080 1200 1203 1209 1235 +hsync -vsync 2>&1
 xrandr --addmode HDMI-2 ddb1920x1200 2>&1
 xrandr --output HDMI-2 --mode ddb1920x1200 --right-of HDMI-1 2>&1; sleep 2
 xrandr | grep -E " connected|\*") > $D/force.log 2>&1
tail -3 $D/force.log
export DISPLAY=:0 QT_QPA_PLATFORM=xcb R1_MAIN_OUTPUT=HDMI-2 R1_SECOND_OUTPUT=HDMI-1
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
      idle || echo "WARNING: sim bench not idle at start of $label"
      # shellcheck disable=SC2086
      timeout 120 $py $R/bench.py $a --layout $1 --windows $2 --hz $3 --warm 5 --secs 20 \
        --label $label --json $D/runs/$label.json > $D/runs/$label.log 2>&1
      rc=$?
      echo "$(date -Is) $label rc=$rc $(python3 -c "import json;j=json.load(open('$D/runs/$label.json'));print('fps',j['frames_s_min'],'busy',j['gui_busy_ms_s'],'cpu',j['proc_cpu_cores'])" 2>/dev/null || tail -2 $D/runs/$label.log | tr '\n' ' ' | cut -c1-200)"
      sleep 2
    done
  done
done
mkdir -p $D/cap
variants | grep -E "^($filter)[^|]*[|]" | while IFS='|' read -r v py a; do
  # shellcheck disable=SC2086
  timeout 60 $py $R/bench.py $a --layout one --capture $D/cap/$v.png --at 3.0 > $D/cap/$v.log 2>&1
  echo "$(date -Is) cap $v rc=$?"
done
sh $D/pyEfis/docs/perf/frame1/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
