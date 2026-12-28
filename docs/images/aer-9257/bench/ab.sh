#!/bin/sh
# SVSFOV2 bench A/B: Bill's live panel copied three times, the virtual_vfr
# pitch options removed, then pitchDegreesShown left unset / set to 30 / set
# to 50. Each copy is shown on the glass in turn by a scratch kiosk; one
# x11grab frame each. The live config tree is only read. Run under
#   flock -w 900 /tmp/pyefis-bench.lock sh ab.sh
set -u
D=$HOME/bench-scratch/aer9257
cd $D
for V in unset 30 50; do
  C=$D/cfg-$V; rm -rf $C; cp -r $HOME/makerplane/pyefis/config $C
  # The live PFD is whatever SCREEN_PFD in preferences.yaml.custom names
  # (screens/managed.yaml on this bench), not managed_PFD.yaml.
  S=$(sed -n 's/^ *SCREEN_PFD: *//p' $C/preferences.yaml.custom)
  $HOME/pyefis-venv/bin/python - $C/$S $V <<'PY'
import sys
path, v = sys.argv[1], sys.argv[2]
out, in_vfr = [], False
for line in open(path):
    if line.startswith("  - type:"):
        in_vfr = line.strip() == "- type: virtual_vfr"
    if in_vfr and line.strip().split(":")[0] in ("pitchDegreesShown",
                                                   "visiblePitchAngle"):
        continue
    out.append(line)
    if in_vfr and v != "unset" and line.strip().startswith("horizon_position:"):
        out.append(f"      pitchDegreesShown: {v}\n")
open(path, "w").write("".join(out))
PY
  sed -i 's/^  screenFullSize: True/  screenFullSize: True\n  AuralEnabled: false/' $C/main/default.yaml
  echo "== $V ($S)"; grep -n -E "pitchDegreesShown|visiblePitchAngle|horizon_position" $C/$S
  grep -n AuralEnabled $C/main/default.yaml
done
systemctl --user stop pyefis.service
$HOME/pyefis-venv/bin/python feed.py 400 &
FP=$!
for V in unset 30 50; do
  systemd-run --user --quiet --collect --unit=aer9257-kiosk \
    /usr/bin/xinit $D/kiosk.sh $D/cfg-$V -- :0 vt1 -nolisten tcp
  sleep 60
  DISPLAY=:0 ffmpeg -loglevel error -f x11grab -video_size 1920x1080 -i :0 \
    -frames:v 1 -y $D/pfd-$V.png && echo "grabbed pfd-$V.png"
  systemctl --user stop aer9257-kiosk
  sleep 5
done
kill $FP
systemctl --user start pyefis.service
sleep 20
systemctl --user is-active pyefis.service
