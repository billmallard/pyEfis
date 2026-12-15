#!/bin/sh
# AER-7460 glass pass on the Beelink kiosk. Run under:
#   flock -w 900 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer7460/glass.sh <step> [args]
# Touches only the pyEfis live screen config (backed up, restored with cmp)
# and ~/.bench-claim (backed up, restored); never fix-gateway or its config.
set -u
CFG=$HOME/makerplane/pyefis/config/screens/managed.yaml
OUT=$HOME/bench-scratch/aer7460/glass
mkdir -p $OUT
export DISPLAY="${DISPLAY:-:0}"
case "$1" in
setup)
  cp -n $CFG $OUT/managed.yaml.orig; cp -n $HOME/.bench-claim $OUT/bench-claim.orig
  python3 - <<'PY'
import os
p = os.path.expanduser("~/makerplane/pyefis/config/screens/managed.yaml")
s = open(p).read()
a = "          layer_flight_category: true\n"
assert s.count(a) == 1, s.count(a)
s = s.replace(a, a + "          layer_keys: MAP\n          map_style_key: MAPSTYLE\n"
              "          nexrad_key: MAPRADAR\n          flight_category_key: MAPMETAR\n")
open(p, "w").write(s)
PY
  grep -n "layer_keys\|map_style_key\|nexrad_key\|flight_category_key" $CFG
  ;;
grab)
  geom=$(xdotool getdisplaygeometry </dev/null); sw=${geom% *}; sh_=${geom#* }
  ffmpeg -nostdin -loglevel error -y -f x11grab -draw_mouse 0 -video_size "${sw}x${sh_}" \
      -i "$DISPLAY" -frames:v 1 "$OUT/$2.png" </dev/null && echo "grabbed $2 ${sw}x${sh_} $(date -u +%FT%TZ) pyEfis=$(git -C ~/src/pyEfis rev-parse --short HEAD)"
  ;;
write|read)
  python3 - "$@" <<'PY'
import socket, sys
op, key = sys.argv[1], sys.argv[2]
s = socket.create_connection(("127.0.0.1", 3490), 10); s.settimeout(10)
msg = "@w%s;%s\n" % (key, sys.argv[3]) if op == "write" else "@r%s\n" % key
s.sendall(msg.encode()); buf = b""
while True:
    while b"\n" not in buf:
        buf += s.recv(4096)
    line, _, buf = buf.partition(b"\n")
    if line.decode().startswith(("@w" if op == "write" else "@r") + key):
        print(line.decode()); break
PY
  ;;
tap)
  xdotool mousemove "$2" "$3" click 1 </dev/null && echo "tapped $2,$3"
  ;;
restore)
  cp $OUT/managed.yaml.orig $CFG && cmp $CFG $OUT/managed.yaml.orig && echo config-restored
  cp $OUT/bench-claim.orig $HOME/.bench-claim && cmp $HOME/.bench-claim $OUT/bench-claim.orig && echo claim-restored
  ;;
esac
echo RC=$?
