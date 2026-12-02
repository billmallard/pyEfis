#!/bin/sh
# stack.sh up | down | grab <name> | set <KEY> <value> <flags aobf> | read <KEY>
S=$HOME/bench-scratch/aer6958; cd $S
case "$1" in
up)
  setsid -f Xvfb :93 -screen 0 1280x720x24 -nolisten tcp >xvfb.out 2>&1 </dev/null; sleep 2
  setsid -f ~/pyefis-venv/bin/fixgw --config-file $S/fcfg/default.yaml >fixgw.out 2>&1 </dev/null
  sleep 5
  DISPLAY=:93 QT_QPA_PLATFORM=xcb PYTHONPATH=$S/pyEfis/src setsid -f ~/pyefis-venv/bin/python -c "import sys,pyefis; print(pyefis.__file__, flush=True); sys.argv=['pyefis','--config-file','$S/pcfg/default.yaml']; from pyefis.main import main; main()" >pyefis.out 2>&1 </dev/null
  echo "up $(date -u +%T)";;
down)
  for pat in "[p]yefis','--config-file','$S" "[f]ixgw --config-file $S" "[X]vfb :93"; do
    for pid in $(ps -eo pid,args | grep -F -- "$(echo "$pat" | tr -d '[]')" | grep -v -F "grep" | grep -v "stack.sh" | awk '{print $1}'); do kill $pid; done
  done; sleep 2; ps -eo pid,args | grep -F "aer6958" | grep -v -F grep | grep -v stack.sh || echo down;;
grab)
  ffmpeg -loglevel error -y -f x11grab -video_size 1280x720 -i :93 -frames:v 1 $S/$2.png && ls -la $S/$2.png;;
set)
  ~/pyefis-venv/bin/python - "$2" "$3" "$4" <<'PY'
import socket, sys, time
k, v, f = sys.argv[1:4]
s = socket.create_connection(("127.0.0.1", 3493), 3)
s.sendall(f"{k};{v};{f}\n".encode()); time.sleep(0.3)
s.sendall(f"@r{k}\n".encode()); time.sleep(0.5)
s.settimeout(1)
try: print(s.recv(4096).decode().strip())
except Exception as e: print("no reply", e)
PY
;;
esac
