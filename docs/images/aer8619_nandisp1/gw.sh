#!/bin/sh
# NANDISP1 bench: a private fix-gateway (pre-NANKEY1, netfix only, port 3591).
D=$HOME/bench-scratch/aer8619
PY=$HOME/pyefis-venv/bin/python
cd $D || exit 1
[ -f gw.pid ] && kill $(cat gw.pid) 2>/dev/null; sleep 1
rm -rf gwcfg && cp -r fgw/src/fixgw/config gwcfg
$PY - <<'PYEOF'
import os, yaml
for p in ('gwcfg/preferences.yaml', 'gwcfg/preferences.yaml.custom'):
    if not os.path.exists(p):
        continue
    d = yaml.safe_load(open(p)) or {}
    if 'enabled' in d:
        for k in d['enabled']:
            d['enabled'][k] = (k == 'NETFIX')
    yaml.safe_dump(d, open(p, 'w'))
n = 'gwcfg/connections/netfix.yaml'
s = open(n).read().replace('port: 3490', 'port: 3591')
open(n, 'w').write(s)
PYEOF
env -u INVOCATION_ID PYTHONPATH=$D/fgw/src setsid $PY -c "import sys; from fixgw.server import main; sys.argv=['fixgw','--config-file','$D/gwcfg/default.yaml']; sys.exit(main())" > gw.log 2>&1 < /dev/null &
echo $! > gw.pid
sleep 6
grep -n "3591" gwcfg/connections/netfix.yaml
ss -ltnp 2>/dev/null | grep 3591 || echo "NOT LISTENING"; tail -5 gw.log
