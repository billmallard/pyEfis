#!/bin/sh
# On the Beelink, under the bench lock:
#   flock -w 900 /tmp/pyefis-bench.lock sh run.sh DIR
# DIR holds feed.py, wrap.py, moments.json. Grabs the served PFD (Map tab) for
# each moment from two scratch pyEfis trees, dev and the LEGDRAW1 branch,
# against a private fix-gateway on PORT. The kiosk, its gateway and the live
# config are not touched (the config is copied).
set -u
D=$(cd "$1" && pwd); PORT=3700; PY=$HOME/pyefis-venv/bin/python
BRANCH=aer-9726/legdraw1-active-leg-lines
REPO=https://github.com/billmallard/pyEfis.git
cd "$D"
[ -d dev ] || git clone -q --depth 1 -b dev $REPO dev
[ -d fix ] || git clone -q --depth 1 -b $BRANCH $REPO fix
git -C dev rev-parse HEAD > dev.sha; git -C fix rev-parse HEAD > fix.sha

# The private gateway: the bench's database, netfix on PORT, nothing else.
cat > gw.yaml <<EOF
database file: "$HOME/makerplane/fixgw/config/database.yaml"
auto start: true
initialization files: []
connections:
  netfix:
    load: yes
    module: fixgw.plugins.netfix
    type: server
    host: 127.0.0.1
    port: $PORT
    buffer_size: 1024
    timeout: 1.0
EOF
printf 'includes: {}\n' > preferences.yaml
(cd $HOME/src/fix-gateway && PYTHONPATH=src exec $PY -m fixgw.server --config-file "$D/gw.yaml") > gw.log 2>&1 &
GW=$!
sleep 6

# The served config, copied: private port, 1920x1080 window, aural off.
rm -rf cfg; cp -r $HOME/makerplane/pyefis/config cfg
sed -i "s/^  FixPort: .*/  FixPort: $PORT/; s/^  screenFullSize: True/  screenFullSize: False\n  AuralEnabled: false/; s/^  #screenWidth: 1920/  screenWidth: 1920/; s/^  #screenHeight: 1080/  screenHeight: 1080/" cfg/main/default.yaml
grep -n "FixPort\|screenFullSize\|AuralEnabled\|screenWidth: 1920\|screenHeight: 1080" cfg/main/default.yaml > cfg.check

for scene in outbound in_the_180 inbound; do
  $PY feed.py moments.json $scene $PORT > feed_$scene.log 2>&1 &
  FEED=$!
  sleep 3
  for tree in dev fix; do
    INVOCATION_ID=legdraw1-grab QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$tree/src \
      timeout 120 $PY wrap.py $D/${tree}_$scene.png 45 --config-file $D/cfg/default.yaml \
      > efis_${tree}_$scene.log 2>&1
    grep GRAB efis_${tree}_$scene.log
  done
  kill $FEED
done
kill $GW
touch DONE
