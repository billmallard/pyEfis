set -e
C=~/makerplane/pyefis/config/preferences.yaml.custom
S=~/makerplane/pyefis/config/screens/managed.yaml
B=~/bench-scratch
cp -p $C $B/aer7887-prefs.custom.bak
cp -p $S $B/aer7887-managed.yaml.bak
export DISPLAY=:0
nav() {  # Flight Plan tab, DIRECT TO, NRST APT, grab, then back to the Map tab
  systemctl --user restart pyefis.service; sleep 25; systemctl --user is-active pyefis.service
  xdotool mousemove 1351 13 click 1; sleep 4
  xdotool mousemove 1459 1005 click 1; sleep 4
  xdotool mousemove 1806 137 click 1; sleep 1; xdotool mousemove 1250 1075; sleep 4
  ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 $B/aer7887-$1.png && echo "grabbed $1"
  xdotool mousemove 1877 72 click 1; sleep 2; xdotool mousemove 1283 13 click 1; sleep 3
}
# 1. the pack with site_type, no category served
sed -i "176s#nasr_db_path: /data/makerplane-data/navdata/current/airports.sqlite#nasr_db_path: /home/pyefis/bench-scratch/aer7887-airports.sqlite#" $S
sed -n 176p $S
nav nocat
# 2. fixed_wing served
printf '\n# AER-7887 bench evidence (temporary, AVIONICS): restore from ~/bench-scratch/aer7887-prefs.custom.bak\naircraft:\n  category: fixed_wing\n' >> $C
~/pyefis-venv/bin/python -c "import yaml; d=yaml.safe_load(open('$C')); print('parsed aircraft =', d.get('aircraft'))"
nav fixedwing
# 3. fixed_wing with the bench's own pack (built before site_type)
cp -p $B/aer7887-managed.yaml.bak $S
nav fixedwing-oldpack
# restore
cp -p $B/aer7887-prefs.custom.bak $C && cmp $B/aer7887-prefs.custom.bak $C && echo PREFS-RESTORED-IDENTICAL
cmp $B/aer7887-managed.yaml.bak $S && echo SCREEN-RESTORED-IDENTICAL
systemctl --user restart pyefis.service; sleep 25; systemctl --user is-active pyefis.service
journalctl --user -u pyefis.service --since "-6min" --no-pager | grep -i -E "traceback|aircraft.category|nearest" | head
