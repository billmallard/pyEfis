#!/bin/sh
# SVSGL2 (AER-8983): DSP3j one-display A/B on the Pi, dev vs fix, plus V3D_DEBUG=perf
# trace runs. Recipe from docs/perf/svsgl1/ (AER-8918). Holds the bench lock throughout.
D=/data/bench-scratch/aer8983
CFG=$HOME/bench-scratch/aer8918/cfg/main-1920x1200/default.yaml
exec 9>/tmp/pyefis-bench.lock
flock -w 900 9 || { echo "LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held"
printf 'AER-8983 SVSGL2 (AVIONICS): pyefis.service stopped for a DSP3j A/B; labwc DDB-MAIN window rule in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer8983), until 2026-12-25T23:59Z. Restore: sh /data/bench-scratch/aer8983/ab-down.sh\n' > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer8983 ] || cp -p $R $R.pre-aer8983
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = '    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
diff $R.pre-aer8983 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service

run() {  # run <label> <tree> [probe env...]
  label=$1 tree=$2; shift 2
  export REPO=$D/$tree PY=$HOME/pyEfis/.venv/bin/python SERVER=labwc
  export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
  export EXTRA_META="{\"bench\": \"pi5\", \"issue\": \"AER-8983\"}"
  d=$D/runs/pi5-$label
  rm -rf "$d"
  echo "$(date -Is) start $label ($tree $(git -C $REPO rev-parse --short HEAD))"
  sh $REPO/tools/dual_display_bench.sh "$d" "pi5-$label" -- DDB_CONFIG=$CFG DDB_MAIN_OUTPUT=HDMI-A-2 "$@"
  echo "$(date -Is) done $label: $(tail -1 $d/run.log)"
}
P=$D/dev/docs/perf/svsgl1/svsgl_patch.py
run diag-dev-perf dev DDB_PATCH=$P SVSGL_DIAG=1 V3D_DEBUG=perf
run diag-fix-perf fix DDB_PATCH=$P SVSGL_DIAG=1 V3D_DEBUG=perf
for p in 1 2; do
  run dev-r$p dev
  run fix-r$p fix
done

cp -p $R.pre-aer8983 $R && rm $R.pre-aer8983
grep -c DDB $R
kill -HUP $(pgrep -x labwc)
systemctl --user list-units --no-legend 'ddb-*' | head
systemctl --user start pyefis.service; sleep 40
systemctl --user is-active pyefis.service labwc.service; systemctl --user show -p NRestarts --value pyefis.service
journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -i -E "frame (monitor|supervisor)|Traceback" | head -4
rm -f $HOME/.bench-session
echo "$(date -Is) ALLDONE"
