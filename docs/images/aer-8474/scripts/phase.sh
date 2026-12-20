#!/bin/sh
# phase.sh on|off -- set the live map's chart layer, restart pyEfis, fly the
# A/B route over Denver with range steps, and save the GuiProbe log lines.
set -u
M=$1; B=~/bench-scratch/aer8474; SCR=~/makerplane/pyefis/config/screens/managed.yaml
[ -f $SCR.bak-aer8474 ] || cp -p $SCR $SCR.bak-aer8474
cp -p $SCR.bak-aer8474 $SCR
python3 $B/editscreen.py $SCR $M
systemctl --user restart pyefis.service
# hold ownship at the route start while it boots, so the first paint is there
python3 $B/feed.py hold 39.50 -105.00 45 9500 100 >/dev/null
T0=$(date '+%Y-%m-%d %H:%M:%S')
python3 $B/rng.py 5 >/dev/null
( python3 $B/feed.py fly 39.50 -105.00 45 130 9500 150 > $B/out/fly_$M.txt ) &
F=$!
sleep 30; python3 $B/rng.py 10 >/dev/null
sleep 30; python3 $B/rng.py 20 >/dev/null
sleep 30; python3 $B/rng.py 2 >/dev/null
sleep 30; python3 $B/rng.py 40 >/dev/null
wait $F
T1=$(date '+%Y-%m-%d %H:%M:%S')
sudo -n journalctl _SYSTEMD_USER_UNIT=pyefis.service --since "$T0" --until "$T1" --no-pager > $B/out/journal_$M.txt
echo "$M $T0 -> $T1"; systemctl --user is-active pyefis.service
systemctl --user show pyefis.service -p NRestarts
grep -c "Map perf" $B/out/journal_$M.txt
grep -i -c "traceback\|error" $B/out/journal_$M.txt
