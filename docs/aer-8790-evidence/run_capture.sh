#!/bin/sh
# Under the bench lock (AER-8790, TFCNET3): TFCNET on through a local relay to
# adsb.fi, fixgw and pyEfis restarted, ownship parked over KSBA at 3000 ft
# heading 070.  Frames: live internet traffic, then the relay down (the
# source fails, position still live), then the relay back.  Every config
# edit is put back from its backup and checked with cmp.
set -u
D=$HOME/bench-scratch/aer8790; C=$HOME/makerplane/fixgw/config
cd $D; rm -f $D/down
for f in default.yaml preferences.yaml.custom connections/tfcnet.yaml; do
  cp -p $C/$f $D/$(basename $f).bak; done
python3 - <<'PY'
import os
C = os.path.expanduser("~/makerplane/fixgw/config")
p = C + "/default.yaml"; s = open(p).read()
assert "  - TFCNET_CONFIG\n" not in s
s = s.replace("  - GUIDANCE_CONFIG\n", "  - GUIDANCE_CONFIG\n  - TFCNET_CONFIG\n", 1); open(p, "w").write(s)
p = C + "/preferences.yaml.custom"; s = open(p).read()
s = s.replace("enabled:\n", "enabled:\n  TFCNET: true  # AER-8790 bench capture, reverted in the same session\n", 1); open(p, "w").write(s)
p = C + "/connections/tfcnet.yaml"; s = open(p).read()
assert '\n  url: ""\n' in s
s = s.replace('\n  url: ""\n', '\n  url: "http://127.0.0.1:8790/api/v3/lat/{lat:.4f}/lon/{lon:.4f}/dist/{nm}"\n', 1); open(p, "w").write(s)
PY
grep -n "TFCNET\|8790" $C/default.yaml $C/preferences.yaml.custom $C/connections/tfcnet.yaml
python3 $D/relay.py 8790 > $D/relay.log 2>&1 & echo $! > $D/relay.pid
sudo -n systemctl restart fixgw.service; sleep 4
HDG=$(python3 $D/aim.py 34.4262 -119.8415 2>>$D/aim.log || echo 70); echo "heading $HDG" > $D/aim.txt
python3 $D/standin.py 34.4262 -119.8415 3000 $HDG 280 > $D/standin.log 2>&1 & echo $! > $D/standin.pid
systemctl --user restart pyefis.service
grab() { DISPLAY=:0 ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0.0+0,0 -frames:v 1 $D/$1.png; python3 $D/dump_block.py > $D/block_$1.txt 2>&1; }
# live frames only once the bus shows the source working (an upstream 5xx
# at start fails the source for a while, which is the wrong frame)
sleep 20; i=0
while [ $i -lt 30 ] && ! python3 $D/dump_block.py | grep -q "^TFCCOUNT [1-9][0-9]*;00000"; do sleep 3; i=$((i+1)); done
sleep 15; grab live1
sleep 10; grab live2
touch $D/down; sleep 15; grab fail1
sleep 10; grab fail2
rm -f $D/down; sleep 15; grab back
kill $(cat $D/standin.pid) $(cat $D/relay.pid) 2>/dev/null
journalctl -u fixgw.service --since "-4 min" --no-pager | grep -i -E "tfcnet|traffic" > $D/fixgw_tfcnet.log
cp -p $D/default.yaml.bak $C/default.yaml; cp -p $D/preferences.yaml.custom.bak $C/preferences.yaml.custom; cp -p $D/tfcnet.yaml.bak $C/connections/tfcnet.yaml
cmp $D/default.yaml.bak $C/default.yaml && cmp $D/preferences.yaml.custom.bak $C/preferences.yaml.custom && cmp $D/tfcnet.yaml.bak $C/connections/tfcnet.yaml && echo RESTORED-CMP-OK
sudo -n systemctl restart fixgw.service; sleep 3; systemctl is-active fixgw.service
git -C ~/src/pyEfis log -1 --format="pyEfis %H %D" > $D/heads.txt
git -C ~/src/fix-gateway log -1 --format="fix-gateway %H %D" >> $D/heads.txt
