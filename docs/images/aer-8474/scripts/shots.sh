#!/bin/sh
# shots.sh -- hold ownship and kmsgrab the glass at several ranges (layer on).
B=~/bench-scratch/aer8474; O=$B/out
shot() { # name lat lon trk range
  python3 $B/feed.py hold $2 $3 $4 9500 22 >/dev/null &
  F=$!; sleep 2; python3 $B/rng.py $5 >/dev/null; sleep 14
  sh $B/cap.sh $O/shot_$1.png; wait $F; echo "$1 $(md5sum < $O/shot_$1.png | cut -c1-8)"
}
shot apa_2nm 39.585 -104.845 0 2
shot apa_5nm 39.585 -104.845 0 5
shot den_10nm 39.72 -104.85 0 10
shot den_20nm 39.72 -104.85 0 20
shot den_40nm 39.72 -104.85 0 40
shot apa_5nm_trk37 39.585 -104.845 37 5
