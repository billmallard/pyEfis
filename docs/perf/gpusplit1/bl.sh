#!/bin/sh
# GPUSPLIT1 (AER-9463, pyEfis#1161): the same split on the Beelink, FRAME1's
# bench mode (docs/perf/frame1/bl.sh, as GLFIN1 builds it: pyefis.service
# stopped, a transient X on :0, HDMI-2 forced on at 1920x1200, the second
# display on HDMI-1). The Beelink has no per-job GPU trace here, so its split
# is by difference only, from the DRM fdinfo counters (pyEfis's own, and the
# X server's through the root sampler). Waits for an idle sim bench and no
# hold, takes the lock, and restores the kiosk at the end.
#
#   printf 'cd %s; sh bl.sh [label-regex] > bl.log 2>&1\n' "$PWD" > go.sh
#   setsid nohup sh go.sh > /dev/null 2>&1 < /dev/null &
set -u
filter=${1:-.}
D=$HOME/bench-scratch/aer9463
REPO=$D/pyEfis
A=$D/a                                 # xhold.sh and cfg/, made below
PY=$HOME/pyefis-venv/bin/python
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
echo "$(date -Is) lock held, sim bench idle"
live_before=$(git -C $HOME/src/pyEfis rev-parse HEAD); echo "live checkout $live_before"
printf 'AER-9463 GPUSPLIT1 (AVIONICS): pyefis.service stopped, X on :0 held by ddb-x.service, HDMI-2 forced on. Restore: sh %s/docs/perf/frame1/bl-down.sh\n' "$REPO" > $HOME/.bench-session
rm -rf $A; mkdir -p $A/base
tar xzf $REPO/docs/perf/dsp3j/base-config-pi5-20261224.tgz -C $A/base
python3 $REPO/docs/perf/dsp3j/build_config.py $A/base/config $A/cfg > $A/build_config.log 2>&1 || { echo "CONFIG BUILD FAILED"; sh $REPO/docs/perf/frame1/bl-down.sh; exit 3; }
cp -a $A/cfg/main-1920x1200 $A/cfg/main-1600x1000
sed -i 's/^  screenWidth: 1920$/  screenWidth: 1600/; s/^  screenHeight: 1200$/  screenHeight: 1000/' \
  $A/cfg/main-1600x1000/main/default.yaml
grep -n "^  screen\(Width\|Height\)" $A/cfg/main-1600x1000/main/default.yaml $A/cfg/main-1280x800/main/default.yaml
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
export PY SERVER=Xorg REPO DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
P="DDB_PATCH=$REPO/docs/perf/gpusplit1/switches.py"
c() { echo "DDB_CONFIG=$A/cfg/$1/default.yaml DDB_MAIN_OUTPUT=HDMI-2 $P"; }
one=$(c main-1920x1200)
mid=$(c main-1600x1000)
small=$(c main-1280x800)
six="$one DDB_SECOND=SIXPACK DDB_SECOND_OUTPUT=HDMI-1 DDB_SECOND_GEOM=1920x1080"
S="WARM=25 SECS=10"
matrix() {
cat <<LIST
smoke-base|$S|$one
smoke-off-svs-aiover|$S|$one GPUSPLIT_OFF=svs,aiover
base-r1||$one
off-svs-r1||$one GPUSPLIT_OFF=svs
off-terrain-r1||$one GPUSPLIT_OFF=terrain
off-svsover-r1||$one GPUSPLIT_OFF=svsover
off-aiover-r1||$one GPUSPLIT_OFF=aiover
off-svs-aiover-r1||$one GPUSPLIT_OFF=svs,aiover
msaa1-r1||$one GPUSPLIT_MSAA=1
six-r1|CONTENT=SIXPACK|$six
size1600-r1||$mid
size1280-r1||$small
base-r2||$one
off-svs-r2||$one GPUSPLIT_OFF=svs
off-terrain-r2||$one GPUSPLIT_OFF=terrain
off-svsover-r2||$one GPUSPLIT_OFF=svsover
off-aiover-r2||$one GPUSPLIT_OFF=aiover
off-svs-aiover-r2||$one GPUSPLIT_OFF=svs,aiover
msaa1-r2||$one GPUSPLIT_MSAA=1
six-r2|CONTENT=SIXPACK|$six
size1600-r2||$mid
size1280-r2||$small
LIST
}
echo "rev $(git -C $REPO rev-parse --short HEAD)"
rm -f $D/smoke-failed
matrix | while IFS='|' read -r label renv penv; do
  echo "$label" | grep -qE "^($filter)" || continue
  case $label in smoke-*) ;; *) [ -f $D/smoke-failed ] && { echo "$(date -Is) SMOKE FAILED, matrix skipped"; break; } ;; esac
  d=$D/runs/beelink-$label
  rm -rf "$d"
  idle || echo "WARNING: sim bench not idle at start of $label"
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"beelink\", \"issue\": \"AER-9463\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "beelink-${label%-r[0-9]}" -- $penv
  idle || echo "WARNING: sim bench not idle at end of $label"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) $(grep -h 'GPUSPLIT1' $d/journal1.txt | head -2 | tr '\n' ' ')"
  case $label in smoke-*)
    if ! tail -1 $d/run.log | grep -q "RESULT ok" || grep -q Traceback $d/journal1.txt; then
      echo "SMOKE FAIL $label"; grep -h -A12 Traceback $d/journal1.txt | head -40; touch $D/smoke-failed
    fi ;;
  esac
  sleep 5
done
sh $REPO/docs/perf/frame1/bl-down.sh
echo "live checkout after $(git -C $HOME/src/pyEfis rev-parse HEAD) (before $live_before)"
echo "$(date -Is) ALLDONE"
