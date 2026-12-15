#!/bin/sh
# AER-7731 private PSET2 session on the Beelink. Touches nothing live: private
# fixgw on 3497 (the branch's src and shipped config), private Xvfb :47, a
# scratch copy of the pyEfis config, the branch's pyEfis src.
#   ctl.sh setup | gw | app | feed | grab NAME | click X Y | net "LINE" | stop-app | stop-gw | down
D=$HOME/bench-scratch/aer7731
PY=$HOME/pyefis-venv/bin/python
cd $D || exit 2
start() { # name, command
  setsid sh -c "echo \$\$ > $1.pid; exec $2" > $1.log 2>&1 < /dev/null &
}
stop() { [ -f $1.pid ] && kill $(cat $1.pid) 2>/dev/null; sleep 2; [ -f $1.pid ] && kill -9 $(cat $1.pid) 2>/dev/null; rm -f $1.pid; }
case "$1" in
setup)
  rm -rf fgwcfg pcfg cap_*.png STOP *.pid *.log
  cp -a fgwsrc/src/fixgw/config fgwcfg && cp fgw.yaml fgwcfg/aer7731.yaml
  cp -a $HOME/makerplane/pyefis/config pcfg && $PY edit_cfg.py pcfg || exit 3
  start xvfb "Xvfb :47 -screen 0 1920x1080x24 -nolisten tcp +extension GLX" ;;
gw)
  start fgw "env PYTHONPATH=$D/stub:$D/fgwsrc/src $PY -c 'import sys, fixgw; print(\"FIXGW\", fixgw.__file__, flush=True); from fixgw.server import main; sys.exit(main())' --config-file $D/fgwcfg/aer7731.yaml"
  sleep 5; ss -ltn | grep -q ":3497" || { echo "fgw not listening"; tail -20 fgw.log; exit 4; }
  grep FIXGW fgw.log ;;
app)
  start pyefis "env DISPLAY=:47 QT_QPA_PLATFORM=xcb PYTHONPATH=$D/src $PY -c 'import pyefis,sys; print(\"PYEFIS\", pyefis.__file__, flush=True); from pyefis.main import main; sys.exit(main())' --config-file $D/pcfg/default.yaml"
  sleep 25; grep PYEFIS pyefis.log ;;
feed) start feed "$PY $D/feed.py" ;;
grab)
  ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :47 -frames:v 1 cap_$2.png
  echo "$(date -u +%H:%M:%SZ) grab $2 $(test -f cap_$2.png && echo ok)" ;;
click) DISPLAY=:47 xdotool mousemove $2 $3 click 1 mousemove 5 1075; sleep 1 ;;
net) printf '%s\n' "$2" | timeout 3 $PY -c "
import socket,sys,time
s=socket.create_connection(('127.0.0.1',3497)); s.sendall(sys.stdin.read().encode()); time.sleep(1); s.settimeout(1)
try: print(s.recv(4096).decode().strip())
except Exception: pass" ;;
stop-app) stop pyefis ;;
stop-gw) stop fgw ;;
down) touch STOP; for p in pyefis feed fgw xvfb; do stop $p; done ;;
esac
echo RC=0
