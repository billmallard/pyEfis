set -e
C=~/makerplane/pyefis/config/preferences.yaml.custom
S=~/makerplane/pyefis/config/screens/managed.yaml
B=~/bench-scratch
~/pyefis-data-venv/bin/python -c "import pyefis_data,os;print('pyefis_data from', os.path.dirname(pyefis_data.__file__))"
cp -p $C $B/aer7887-pull-prefs.custom.before
cp -p $S $B/aer7887-pull-managed.yaml.bak
tar czf $B/aer7887-pull-config-before.tgz -C ~/makerplane/pyefis config
echo "--- config-pull"
~/.local/bin/pyefis-data config-pull --no-restart 2>&1 | tail -15
echo "--- prefs.custom after pull"; cat $C
echo "--- diff of config tree"; mkdir -p $B/aer7887-before && tar xzf $B/aer7887-pull-config-before.tgz -C $B/aer7887-before
diff -r $B/aer7887-before/config ~/makerplane/pyefis/config | head -40 || true
~/pyefis-venv/bin/python -c "import yaml; d=yaml.safe_load(open('$C')); print('parsed aircraft =', d.get('aircraft'))"
export DISPLAY=:0
nav() {
  systemctl --user restart pyefis.service; sleep 25; systemctl --user is-active pyefis.service
  xdotool mousemove 1351 13 click 1; sleep 4
  xdotool mousemove 1459 1005 click 1; sleep 4
  xdotool mousemove 1806 137 click 1; sleep 1; xdotool mousemove 1250 1075; sleep 4
  ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 $B/aer7887-$1.png && echo "grabbed $1"
  xdotool mousemove 1877 72 click 1; sleep 2; xdotool mousemove 1283 13 click 1; sleep 3
}
sed -i "176s#nasr_db_path: /data/makerplane-data/navdata/current/airports.sqlite#nasr_db_path: /home/pyefis/bench-scratch/aer7887-airports.sqlite#" $S
sed -n 176p $S
nav pulled-fixedwing
grep -n aircraft -A1 $C
cp -p $B/aer7887-pull-managed.yaml.bak $S && cmp $B/aer7887-pull-managed.yaml.bak $S && echo SCREEN-RESTORED-IDENTICAL
systemctl --user restart pyefis.service; sleep 25; systemctl --user is-active pyefis.service
journalctl --user -u pyefis.service --since "-3min" --no-pager | grep -i -E "traceback|config.pull|aircraft" | head
