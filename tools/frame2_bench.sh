#!/bin/sh
# FRAME2 (pyEfis#1078): run the whole FRAME2 scene set on one bench, then
# turn the runs into ledger entries. One command per bench:
#
#   setsid nohup sh tools/frame2_bench.sh pi5|beelink [scene-regex] > frame2.log 2>&1 < /dev/null &
#
# Run from a scratch clone of the commit to measure (never the bench's live
# checkout). Takes the bench lock for the whole run and refuses a bench hold
# (~/.bench-session) or, on the Beelink, a busy sim bench. Stops
# pyefis.service, sets the displays up as DSP3j and FRAME1 did, and restores
# all of it on exit, also when the run dies (trap). Writes, under $D:
#   cfg/            DSP3j's config variants, built from the committed base tree
#   runs/           one directory per scene and repeat (dual_display_bench.sh)
#   pins.json       config, packs and software the runs used
#   entries.jsonl   one ledger entry per scene (tools/frame2.py entries)
#
# Environment: D (default ~/bench-scratch/frame2-<date>), PY (the bench's
# pyEfis venv python), REPEATS (default 2), WAIT_H (hours to wait for a busy
# bench, default 0), MEASURED_REV (the commit the
# entries name; default HEAD. Allowed only when its src/ tree is HEAD's, so a
# branch that adds tools can measure the dev commit it sits on).
set -u
bench=${1:?usage: frame2_bench.sh pi5|beelink [scene-regex]}
filter=${2:-.}
REPO=$(cd "$(dirname "$0")/.." && pwd)
stamp=$(date -u +%Y%m%dT%H%MZ)
D=${D:-$HOME/bench-scratch/frame2-$stamp}
REPEATS=${REPEATS:-2}
LIVE_PI=$HOME/pyEfis LIVE_BL=$HOME/src/pyEfis
case $bench in
  pi5) PY=${PY:-$HOME/pyEfis/.venv/bin/python} LIVE=$LIVE_PI ;;
  beelink) PY=${PY:-$HOME/pyefis-venv/bin/python} LIVE=$LIVE_BL ;;
  *) echo "unknown bench $bench"; exit 2 ;;
esac
mkdir -p "$D/runs"
rev=$(git -C "$REPO" rev-parse "${MEASURED_REV:-HEAD}") || exit 2
src_tree=$(git -C "$REPO" rev-parse HEAD:src)
[ "$(git -C "$REPO" rev-parse "$rev:src")" = "$src_tree" ] || { echo "MEASURED_REV $rev: its src/ is not HEAD's"; exit 2; }
git -C "$REPO" diff --quiet HEAD -- src || { echo "UNCOMMITTED CHANGES under src/"; exit 2; }
idle_sim() { curl -s -m 10 http://10.110.10.167:8770/health | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('queue') and not j.get('xplane_running') else 1)"; }

# WAIT_H: wait up to this many hours for a bench hold to clear (and, on the
# Beelink, the sim bench to go idle) before taking the lock. 0 = refuse now.
until=$(( $(date +%s) + ${WAIT_H:-0} * 3600 ))
while [ -s "$HOME/.bench-session" ] || { [ "$bench" = beelink ] && ! idle_sim; }; do
  [ "$(date +%s)" -lt "$until" ] || break
  sleep 120
done
exec 9>>/tmp/pyefis-bench.lock
flock -w 900 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held, rev $(git -C "$REPO" rev-parse HEAD)"
[ -s "$HOME/.bench-session" ] && { echo "HOLD PRESENT:"; cat "$HOME/.bench-session"; exit 9; }
if [ "$bench" = beelink ]; then idle_sim || { echo "SIM BENCH BUSY"; exit 10; }; fi
live_before=$(git -C "$LIVE" rev-parse HEAD)
echo "live checkout $live_before"

R=$HOME/.config/labwc/rc.xml
restore() {
  echo "$(date -Is) restore"
  if [ "$bench" = pi5 ]; then
    [ -f "$R.pre-frame2" ] && cp -p "$R.pre-frame2" "$R" && rm "$R.pre-frame2"
    echo "DDB rules left: $(grep -c DDB "$R")"
    kill -HUP "$(pgrep -x labwc)"
  else
    systemctl --user stop frame2-x 2>/dev/null; sleep 3
    systemctl --user reset-failed frame2-x 2>/dev/null
    echo detect | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null
    echo "HDMI-A-2 $(cat /sys/class/drm/card1-HDMI-A-2/status)"
  fi
  systemctl --user list-units --no-legend 'ddb-*' | head
  systemctl --user start pyefis.service; sleep 40
  echo "pyefis.service $(systemctl --user is-active pyefis.service) NRestarts=$(systemctl --user show -p NRestarts --value pyefis.service)"
  echo "live checkout after $(git -C "$LIVE" rev-parse HEAD) (before $live_before)"
  rm -f "$HOME/.bench-session"
  echo "$(date -Is) restored"
}
trap 'restore; trap - EXIT; exit' EXIT INT TERM HUP
printf 'FRAME2 (QA, pyEfis#1078): pyefis.service stopped for the weekly whole-frame run, %s. Restores itself on exit; if it died, see tools/frame2_bench.sh restore().\n' "$D" > "$HOME/.bench-session"

# Config: DSP3j's variants over the committed base tree (the Pi's live config
# of 2026-12-24), identical on both benches.
base=$REPO/docs/perf/dsp3j/base-config-pi5-20261224.tgz
rm -rf "$D/base" "$D/cfg"; mkdir -p "$D/base"
tar xzf "$base" -C "$D/base"
python3 "$REPO/docs/perf/dsp3j/build_config.py" "$D/base/config" "$D/cfg" > "$D/build_config.log" 2>&1 || { echo "CONFIG BUILD FAILED"; cat "$D/build_config.log"; exit 3; }

systemctl --user stop pyefis.service; sleep 3
if [ "$bench" = pi5 ]; then
  [ -f "$R.pre-frame2" ] || cp -p "$R" "$R.pre-frame2"
  python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = ('    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
         '    <windowRule title="DDB-SECOND"><action name="MoveToOutput" output="HDMI-A-1"/></windowRule>\n')
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
  kill -HUP "$(pgrep -x labwc)"
  export SERVER=labwc
  export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
else
  # A transient X on :0 that runs nothing, and the empty HDMI-2 forced on at
  # the Pi's 1920x1200 (DSP3j answer 4).
  cat > "$D/xhold.sh" <<'XH'
#!/bin/sh
xset s off -dpms s noblank 2>/dev/null
xsetroot -solid black 2>/dev/null
exec sleep 86400
XH
  systemd-run --user --quiet --unit=frame2-x xinit /bin/sh "$D/xhold.sh" -- :0 vt1 -nolisten tcp
  sleep 4
  echo "frame2-x $(systemctl --user is-active frame2-x)"
  (export DISPLAY=:0
   echo on | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null; sleep 2
   xrandr --newmode ddb1920x1200 154.00 1920 1968 2000 2080 1200 1203 1209 1235 +hsync -vsync 2>&1
   xrandr --addmode HDMI-2 ddb1920x1200 2>&1
   xrandr --output HDMI-2 --mode ddb1920x1200 --right-of HDMI-1 2>&1; sleep 2
   xrandr | grep -E " connected|\*") > "$D/force.log" 2>&1
  tail -3 "$D/force.log"
  export SERVER=Xorg DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"
fi
export REPO PY

# Pins: what the runs read, so two weeks compare the same thing.
mesa=$(dpkg-query -W -f '${Version}' libgl1-mesa-dri 2>/dev/null)
qt=$("$PY" -c "from PyQt6.QtCore import QT_VERSION_STR as q, PYQT_VERSION_STR as p; print(q, p)" 2>/dev/null)
sw=$(printf '{"kernel": "%s", "mesa": "%s", "qt_pyqt": "%s", "python": "%s"}' \
  "$(uname -r)" "$mesa" "$qt" "$("$PY" -c 'import platform; print(platform.python_version())')")
python3 "$REPO/tools/frame2.py" pins "$D/cfg" --base-tgz "$base" --software "$sw" --src-tree "$src_tree" > "$D/pins.json"
echo "pins $(cat "$D/pins.json" | head -c 300)"

python3 "$REPO/tools/frame2.py" matrix "$bench" "$D/cfg" --repeats "$REPEATS" --filter "$filter" > "$D/matrix.txt"
while IFS='|' read -r label renv penv; do
  d=$D/runs/$bench-$label
  rm -rf "$d"
  # A sim session owns the Beelink while it flies (processes/sim_bench.md):
  # give it the bench rather than measure under it.
  if [ "$bench" = beelink ] && ! idle_sim; then echo "SIM BENCH TOOK OVER before $label: stopping"; exit 11; fi
  echo "$(date -Is) start $label"
  # shellcheck disable=SC2086
  env $renv EXTRA_META="{\"bench\": \"$bench\", \"issue\": \"FRAME2\"}" \
    sh "$REPO/tools/dual_display_bench.sh" "$d" "$bench-$label" -- $penv < /dev/null
  echo "$(date -Is) done $label: $(tail -1 "$d/run.log") blocks=$(grep -c 'Blocking on' "$d"/journal*.txt 2>/dev/null | awk -F: '{s+=$NF} END {print s}')"
  sleep 5
done < "$D/matrix.txt"

if [ "$bench" = beelink ] && ! idle_sim; then echo "SIM BENCH TOOK OVER during the last scene: stopping"; exit 11; fi
python3 "$REPO/tools/frame2.py" entries "$D"/runs/* --pins "$D/pins.json" --date "$(date -u +%Y-%m-%d)" --rev "$rev" \
  > "$D/entries.jsonl" 2> "$D/entries.err" && echo "entries $(wc -l < "$D/entries.jsonl")" || { echo "ENTRIES FAILED"; cat "$D/entries.err"; }
echo "$(date -Is) ALLDONE $D"
