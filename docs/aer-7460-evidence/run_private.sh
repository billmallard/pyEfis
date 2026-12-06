#!/bin/sh
# AER-7460: a private fix-gateway (fix-gateway dev, its shipped config, netfix
# on 127.0.0.1:3499, DEMO + WX_ONLINE on, STATE_PERSIST off) and the MAPCTL2
# evidence script against it. Touches neither the kiosk, its checkouts nor
# its configs: everything lives under ~/bench-scratch/aer7460.
set -u
B=$HOME/bench-scratch/aer7460
rm -rf $B/fgw $B/pyefis $B/out; mkdir -p $B/fgw $B/pyefis $B/out
tar -xzf $B/fgw.tgz -C $B/fgw; tar -xzf $B/pyefis.tgz -C $B/pyefis
CFG=$B/fgw/cfg; cp -r $B/fgw/src/fixgw/config $CFG
python3 - "$CFG" <<'PY'
import sys, re
cfg = sys.argv[1]
p = cfg + "/preferences.yaml"; s = open(p).read()
for k, v in (("WX_ONLINE", "true"), ("STATE_PERSIST", "false"), ("DEMO", "true"),
             ("XPLANE", "false"), ("NETFIX", "true")):
    s, n = re.subn(r"(?m)^  %s: \w+$" % k, "  %s: %s" % (k, v), s); assert n == 1, k
open(p, "w").write(s)
p = cfg + "/connections/netfix.yaml"; s = open(p).read()
s, n = re.subn(r"(?m)^(\s+)port: 3490$", r"\1port: 3499", s); assert n == 1
open(p, "w").write(s)
PY
grep -n "^  \(WX_ONLINE\|STATE_PERSIST\|DEMO\|XPLANE\):" $CFG/preferences.yaml
grep -n "port:" $CFG/connections/netfix.yaml
md5sum ~/makerplane/fixgw/config/preferences.yaml ~/makerplane/pyefis/config/screens/managed.yaml
echo "kiosk checkouts: pyEfis $(git -C ~/src/pyEfis rev-parse --short HEAD) fix-gateway $(git -C ~/src/fix-gateway rev-parse --short HEAD)"
cd $B/fgw
env -u INVOCATION_ID PYTHONPATH=$B/fgw/src ~/pyefis-venv/bin/python -m fixgw.server --config-file $CFG/default.yaml > $B/fgw.log 2>&1 &
GW=$!
sleep 25
python3 -c "import socket;s=socket.create_connection(('127.0.0.1',3499),5);s.sendall(b'@rMAPSTYLE\n');print('gateway', s.recv(200))"
echo "wx_online fetch wait"; sleep 40
cd $B/pyefis
QT_QPA_PLATFORM=offscreen PYTHONPATH=$B/pyefis/src:$B/pyefis ~/pyefis-venv/bin/python -u docs/aer-7460-evidence/bench_keys.py \
  --fix 127.0.0.1:3499 --out $B/out --size 1000x700 --range 50 \
  --tiles /data/makerplane-data/terrain/tiles \
  --nasr /data/makerplane-data/navdata/current/airports.sqlite \
  --navaids /data/makerplane-data/navaids/current/navaids.sqlite \
  --water /data/makerplane-data/water/current/water.sqlite \
  --highways /data/makerplane-data/highways/current/highways.sqlite
RC=$?
kill $GW; sleep 2; kill -9 $GW 2>/dev/null
md5sum ~/makerplane/fixgw/config/preferences.yaml ~/makerplane/pyefis/config/screens/managed.yaml
echo "kiosk: pyefis $(systemctl --user is-active pyefis.service 2>/dev/null || systemctl is-active pyefis) fixgw $(systemctl is-active fixgw)"
tail -5 $B/fgw.log
echo RC=$RC
