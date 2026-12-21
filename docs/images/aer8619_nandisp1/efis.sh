#!/bin/sh
# NANDISP1 bench: pyEfis offscreen from a scratch tree ($1 = pye or pye-dev),
# on a copy of the served config pointed at the private gateway.
D=$HOME/bench-scratch/aer8619
PY=$HOME/pyefis-venv/bin/python
TREE=$1
cd $D || exit 1
[ -f efis-$TREE.pid ] && kill $(cat efis-$TREE.pid) 2>/dev/null; sleep 1
rm -rf cfg-$TREE && cp -r $HOME/makerplane/pyefis/config cfg-$TREE
$PY - "$D/cfg-$TREE" <<'PYEOF'
import re, sys
p = sys.argv[1] + '/main/default.yaml'
s = open(p).read()
s = s.replace('FixPort: 3490', 'FixPort: 3591')
s = s.replace('screenFullSize: True', 'screenFullSize: False')
s = re.sub(r'#\s*screenWidth:.*', 'screenWidth: 1920', s)
s = re.sub(r'#\s*screenHeight:.*', 'screenHeight: 1080', s)
s = s.replace('AuralEnabled: true', 'AuralEnabled: false').replace('AuralEnabled: True', 'AuralEnabled: false')
open(p, 'w').write(s)
PYEOF
grep -n "FixPort\|screenFullSize\|screenWidth\|screenHeight\|Aural" cfg-$TREE/main/default.yaml
QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$TREE/src setsid $PY -m pyefis.main --config-file $D/cfg-$TREE/default.yaml > efis-$TREE.log 2>&1 < /dev/null &
echo $! > efis-$TREE.pid
echo "pid $(cat efis-$TREE.pid)"
