#!/bin/sh
# AER-7289 bench: WX_ONLINE on, radar + category layers on the Map tab, then a
# WX tab; SIGUSR1 grabs. Run under: flock -w 900 /tmp/pyefis-bench.lock sh glass.sh <step>
set -u
CFG=$HOME/makerplane/pyefis/config/screens/managed.yaml
FGW=$HOME/makerplane/fixgw/config/preferences.yaml
OUT=$HOME/bench-scratch/aer7289
mkdir -p $OUT
grab() {
  export DISPLAY="${DISPLAY:-:0}"
  geom=$(xdotool getdisplaygeometry </dev/null); sw=${geom% *}; sh_=${geom#* }
  ffmpeg -nostdin -loglevel error -y -f x11grab -draw_mouse 0 -video_size "${sw}x${sh_}" \
      -i "$DISPLAY" -frames:v 1 "$OUT/$1.png" </dev/null && echo "grabbed $1 ${sw}x${sh_} $(date -u +%FT%TZ) pyEfis=$(git -C ~/src/pyEfis rev-parse --short HEAD)"
}
restart_pyefis() {
  systemctl --user restart pyefis.service
  sleep "${1:-60}"
  echo "pyefis $(systemctl --user is-active pyefis.service) NRestarts=$(systemctl --user show -p NRestarts --value pyefis.service)"
}
case "$1" in
setup)
  cp -n $CFG $OUT/managed.yaml.orig; cp -n $FGW $OUT/fgw-preferences.yaml.orig
  sed -i 's/^  WX_ONLINE: false$/  WX_ONLINE: true/' $FGW
  grep -n "^  WX_ONLINE:" $FGW
  sudo -n systemctl restart fixgw; sleep 20
  echo "fixgw $(systemctl is-active fixgw)"
  python3 - <<'PY'
import re, os
p = os.path.expanduser("~/makerplane/pyefis/config/screens/managed.yaml")
s = open(p).read()
a = "          range_key: MAPRANGE\n"
assert s.count(a) == 1
s = s.replace(a, a + "          layer_nexrad: true\n          nexrad_control: true\n          layer_flight_category: true\n")
open(p, "w").write(s)
PY
  restart_pyefis 75
  ;;
map)  grab "$2" ;;
wxtab)
  python3 - <<'PY'
import os
p = os.path.expanduser("~/makerplane/pyefis/config/screens/managed.yaml")
s = open(p).read()
a = "    - label: Flight Plan\n"
assert s.count(a) == 1
tab = ("    - label: WX\n      layout:\n        rows: 110\n        columns: 200\n"
       "      instruments:\n      - type: weather_page\n        row: 1\n        column: 2\n"
       "        span:\n          rows: 105\n          columns: 196\n        options:\n"
       "          station_source: typed\n          station: KSBA\n          refresh_s: 15\n")
s = s.replace(a, tab + a)
s = s.replace("      default_tab: 0\n", "      default_tab: 1\n", 1)
open(p, "w").write(s)
PY
  restart_pyefis 75
  ;;
restore)
  cp $OUT/managed.yaml.orig $CFG; cp $OUT/fgw-preferences.yaml.orig $FGW
  grep -n "^  WX_ONLINE:" $FGW
  sudo -n systemctl restart fixgw; sleep 15
  echo "fixgw $(systemctl is-active fixgw)"
  cmp $CFG $OUT/managed.yaml.orig && cmp $FGW $OUT/fgw-preferences.yaml.orig && echo configs-restored
  ;;
query)
  python3 - <<'PY'
import socket, time, json
s = socket.create_connection(("127.0.0.1", 3490), 10); s.settimeout(20)
for q in ("@xweather;KSBA", "@xstations", "@xnexrad;30.0000,-125.0000,40.0000,-110.0000"):
    s.sendall((q + "\n").encode()); buf = b""
    while not buf.endswith(b"\n"):
        buf += s.recv(1 << 20)
    head, _, js = buf.decode().partition(";{")
    try:
        r = json.loads("{" + js.rsplit(";", 0)[0]) if js else None
    except Exception:
        r = None
    print(q, (buf[:120] if r is None else {k: r.get(k) for k in ("source", "fisb", "internet")}))
PY
  ;;
esac
echo RC=$?
