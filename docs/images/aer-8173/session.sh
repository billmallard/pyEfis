#!/bin/sh
# AER-8173 (MAPORIENT2) bench session on the Beelink. One phase per call,
# run under /tmp/pyefis-bench.lock:  sh s.sh <phase> [tag]
set -u
D=~/bench-scratch/aer8173; B=$D/bak; mkdir -p $B
F=~/makerplane/fixgw/config; P=~/makerplane/pyefis/config
CF=~/src/fix-gateway/src/fixgw/config
export DISPLAY=:0
fix() { python3 - "$@" <<'PY'
import socket, sys, time
s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
for k in sys.argv[1:]:
    s.sendall(k.encode() + b"\n")
time.sleep(0.6)
print(s.recv(65536).decode(errors="replace").strip())
PY
}
grab() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0.0+0,0 -frames:v 1 $D/$1.png && echo "frame $D/$1.png"; }
status() { fix "@xstatus" | python3 -c "
import sys,json
t=sys.stdin.read(); j=json.loads(t[t.index(';')+1:]) if ';' in t else {}
def walk(o,p=''):
    if isinstance(o,dict):
        for k,v in o.items(): walk(v,p+'/'+k)
    else:
        if any(x in p for x in ('Page','page','Accept','accept','Connected','connected')): print(p,'=',o)
walk(j)" 2>&1 | head -12; }
press() { python3 - "$1" <<'PY'
import os, sys
fd = os.open("/dev/tessera", os.O_WRONLY | os.O_NOCTTY)
os.write(fd, ("AD_PRESS %s\n" % sys.argv[1]).encode()); os.close(fd)
PY
}
restart() {
  sudo systemctl restart fixgw.service; sleep 6
  systemctl --user restart pyefis.service; sleep 30
  systemctl is-active fixgw.service; systemctl --user is-active pyefis.service
}
case $1 in
setup)
  [ -e $B/fixgw-tessera.yaml ] || cp -p $F/connections/tessera.yaml $B/fixgw-tessera.yaml
  ls -la $B
  # MAP first on the rail, so AD_PRESS reaches the map page at fixgw start.
  sed -i -e 's#- file: tessera/page.yaml#- file: tessera/MAPSWAP#' -e 's#- file: tessera/map.yaml#- file: tessera/page.yaml#' -e 's#- file: tessera/MAPSWAP#- file: tessera/map.yaml#' $F/connections/tessera.yaml
  grep -n -- "- file:" $F/connections/tessera.yaml | head -3
  grep -n "nd_mode\|orientation" $P/screens/managed.yaml
  ;;
restart) restart ;;
restore)
  cp -p $B/fixgw-tessera.yaml $F/connections/tessera.yaml && cmp $B/fixgw-tessera.yaml $F/connections/tessera.yaml && echo rail restored
  ;;
state) fix "@rMAPORIENT" "@rMAPNDMODE" "@rTSBTN166"; status ;;
press) press 15; sleep 2; fix "@rMAPORIENT"; status ;;
grab) grab ${2:-frame} ;;
*) echo "phase?"; exit 2 ;;
esac
