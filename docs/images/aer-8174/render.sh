#!/bin/sh
set -u
D=$HOME/aer8174-eval
rm -rf $D; git clone -q --depth 1 --branch aer-8174/svssun1-sun-lighting-spike https://github.com/billmallard/pyEfis.git $D || exit 9
cd $D; O=$HOME/aer8174-out; rm -rf $O; mkdir -p $O
DATA=/data/makerplane-data
cap() { # name lat lon alt head out [utc]
  extra=""; [ -n "${7:-}" ] && extra="--sun-utc $7"
  DISPLAY=:0 PYTHONPATH=$D/src timeout 120 $HOME/pyefis-venv/bin/python tools/svs_capture.py --offscreen --terrain-only \
    --lat $2 --lon $3 --alt $4 --heading $5 --range 15 --tiles $DATA/terrain/tiles \
    --water $DATA/water/current/water.sqlite --nasr $DATA/navdata/current/airports.sqlite \
    --timeout 60 --out $O/$6.png $extra >$O/$6.log 2>&1
  echo "$6 rc=$?"
}
while read name lat lon alt head; do
  cap $name $lat $lon $alt $head ${name}_fixed
  grep "^$name " $HOME/aer8174-times.txt | while read n lab utc az el; do
    cap $name $lat $lon $alt $head ${name}_${lab} $utc
  done
done <<SC
coastal 34.4275 -119.8546 2500 0
mountains 39.20 -106.85 12500 150
approach 37.96933 -107.98168 10500 105
final 34.42721 -119.87481 611 89
SC
tar czf $HOME/aer8174-out.tgz -C $HOME aer8174-out
echo DONE
