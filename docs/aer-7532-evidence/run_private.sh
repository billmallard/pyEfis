#!/bin/sh
# AER-7532: a private fix-gateway (the MAPCTL3 gateway branch, its shipped
# config, netfix on 127.0.0.1:3499, DEMO on for a live position with its own
# traffic off, XPLANE and STATE_PERSIST off) and the MAPCTL3 evidence script against it.
# Touches neither the kiosk, its checkouts nor its configs: everything lives
# under $B (default ~/bench-scratch/aer7532).
set -u
B=${B:-$HOME/bench-scratch/aer7532}
PY=${PY:-$HOME/pyefis-venv/bin/python}
DATA=${DATA:-/data/makerplane-data}
rm -rf $B/fgw $B/pyefis $B/out; mkdir -p $B/fgw $B/pyefis $B/out
tar -xzf $B/fgw.tgz -C $B/fgw; tar -xzf $B/pyefis.tgz -C $B/pyefis
CFG=$B/fgw/cfg; cp -r $B/fgw/src/fixgw/config $CFG
python3 - "$CFG" <<'PY'
import sys, re
cfg = sys.argv[1]
p = cfg + "/preferences.yaml"; s = open(p).read()
for k, v in (("STATE_PERSIST", "false"), ("DEMO", "true"),
             ("XPLANE", "false"), ("NETFIX", "true")):
    s, n = re.subn(r"(?m)^  %s: \w+$" % k, "  %s: %s" % (k, v), s); assert n == 1, k
open(p, "w").write(s)
p = cfg + "/connections/demo.yaml"; s = open(p).read()
s, n = re.subn(r"(?m)^(\s+)traffic: true$", r"\1traffic: false", s); assert n == 1
open(p, "w").write(s)
p = cfg + "/connections/netfix.yaml"; s = open(p).read()
s, n = re.subn(r"(?m)^(\s+)port: 3490$", r"\1port: 3499", s); assert n == 1
open(p, "w").write(s)
PY
grep -n "^  \(STATE_PERSIST\|DEMO\|XPLANE\):" $CFG/preferences.yaml
for f in $HOME/makerplane/fixgw/config/preferences.yaml $HOME/makerplane/pyefis/config/screens/managed.yaml; do [ -f $f ] && md5sum $f; done
cd $B/fgw
env -u INVOCATION_ID PYTHONPATH=$B/fgw/src $PY -m fixgw.server --config-file $CFG/default.yaml > $B/fgw.log 2>&1 &
GW=$!
sleep 25
python3 -c "import socket;s=socket.create_connection(('127.0.0.1',3499),5);s.sendall(b'@rMAPTRAFFIC\n');print('gateway', s.recv(200))"
cd $B/pyefis
opt=""
for kv in tiles:terrain/tiles nasr:navdata/current/airports.sqlite navaids:navaids/current/navaids.sqlite \
          water:water/current/water.sqlite highways:highways/current/highways.sqlite; do
  [ -e "$DATA/${kv#*:}" ] && opt="$opt --${kv%%:*} $DATA/${kv#*:}"
done
QT_QPA_PLATFORM=offscreen PYTHONPATH=$B/pyefis/src:$B/pyefis $PY -u docs/aer-7532-evidence/bench_traffic.py \
  --fix 127.0.0.1:3499 --out $B/out --size 1000x700 --range 10 $opt
RC=$?
kill $GW; sleep 2; kill -9 $GW 2>/dev/null
for f in $HOME/makerplane/fixgw/config/preferences.yaml $HOME/makerplane/pyefis/config/screens/managed.yaml; do [ -f $f ] && md5sum $f; done
tail -5 $B/fgw.log
echo RC=$RC
