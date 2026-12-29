#!/bin/sh
# MAPPAINT2 (AER-9374, pyEfis#1094): FRAME1's one-display run on the Pi 5,
# per tree. Holds the bench lock, stops pyefis.service, adds FRAME1's labwc
# window rules, and restores all of it at the end (FRAME1's pi-down.sh).
#
#   setsid nohup sh pi.sh "<label>=<tree> ..." [extra probe env] > pi.log 2>&1 < /dev/null &
#
# Each <tree> is a pyEfis checkout under $D; each label is run once, in the
# order given, so interleave repeats in the list (dev-a=dev fix-a=fix dev-b=dev ...).
# A label starting "lay" adds DDB_MAP_LAYERS=1 (the per-layer split), "att"
# plain DDB_ATTRIB=1 (FRAME1's row 2), "why" the why_patch.py diagnostic
# (what forces each layer redraw; $D/why_patch.py), anything else no probe
# (rates only).
# CFG is DSP3j's config variants, the tree FRAME1 measured. GRABS="<tree> ..."
# then renders mapbench.py's captures of each tree on this bench's packs and
# fonts (offscreen, under the same lock) into $D/grabs/<tree>-{fresh,hold}.
set -u
runs=$1; shift
D=${D:-/data/bench-scratch/aer9374}
CFG=${CFG:-$HOME/bench-scratch/aer8918/cfg}
exec 9>/tmp/pyefis-bench.lock
flock -w ${LOCK_WAIT:-900} 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
[ -s $HOME/.bench-session ] && { echo "HOLD PRESENT:"; cat $HOME/.bench-session; exit 9; }
printf 'AER-9374 MAPPAINT2 (AVIONICS): pyefis.service stopped for map paint runs; labwc DDB window rules in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9297). Restore: sh %s/dev/docs/perf/frame1/pi-down.sh\n' "$D" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9297 ] || cp -p $R $R.pre-aer9297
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
one="DDB_CONFIG=$CFG/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=HDMI-A-2"
# The gateway's map control keys: the config binds ND mode, orientation and
# range to them, and another writer can change them mid-batch.
mapkeys() { python3 - <<'PY'
import socket, time
s = socket.create_connection(("127.0.0.1", 3490), 3)
for k in ("MAPNDMODE", "MAPORIENT", "MAPRANGE"):
    s.sendall(("@r%s\n" % k).encode())
time.sleep(0.5)
s.settimeout(0.5)
out = b""
try:
    while True:
        d = s.recv(65536)
        if not d:
            break
        out += d
except OSError:
    pass
print(" ".join(sorted(set(l[2:] for l in out.decode(errors="replace").splitlines() if l.startswith("@r")))))
PY
}
for run in $runs; do
  label=${run%%=*} tree=${run#*=}
  d=$D/runs/pi5-$label
  case $label in
    lay*) penv="$one DDB_ATTRIB=1 DDB_MAP_LAYERS=1" ;;
    att*) penv="$one DDB_ATTRIB=1" ;;
    why*) penv="$one DDB_PATCH=$D/why_patch.py MP2_WHY_OUT=$d/why.json" ;;
    *) penv="$one" ;;
  esac
  rm -rf "$d"
  export REPO=$D/$tree
  echo "$(date -Is) start $label tree $tree rev $(git -C $REPO rev-parse --short HEAD) keys $(mapkeys)"
  # shellcheck disable=SC2086
  env EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-9374\", \"tree\": \"$tree\"}" \
    sh $REPO/tools/dual_display_bench.sh "$d" "pi5-$label" -- $penv "$@"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log) keys $(mapkeys)"
  sleep 5
done
mkdir -p $D/grabs
for tree in ${GRABS:-}; do
  for mode in fresh hold; do
    o=$D/grabs/$tree-$mode; rm -rf "$o"
    if [ $mode = fresh ]; then extra="--at 0,5,12.5,20,40"; else extra="--at 0,2,4,6,8 --seq --hold"; fi
    # shellcheck disable=SC2086
    QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$tree/src timeout 600 "$PY" $D/$tree/docs/perf/mappaint2/mapbench.py \
      --data /data/makerplane-data --grab "$o" $extra > "$o.log" 2>&1
    echo "$(date -Is) grabs $tree $mode: $(tail -c 300 "$o.log")"
  done
done
sh $D/base/docs/perf/frame1/pi-down.sh
echo "$(date -Is) ALLDONE"
