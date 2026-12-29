#!/bin/sh
# CHARTSMOOTH1 (AER-9366): dev vs fix, and the fix without the covered-layer
# skip ("noskip") or blitting by nearest pixel ("near"):
# chart layer captures + layer paint timing, terrain relief under.
# usage: run.sh <dir> <python> <charts path> <lat> <lon> <track>
set -u
TREES=${TREES:-dev fix noskip near}
D=$1; PY=$2; CH=$3; LAT=$4; LON=$5; TRK=$6
cd $D
for t in dev fix; do [ -d $t ] || { mkdir $t; tar -C $t -xzf $t.tgz; }; done
mkdir -p out
echo "host $(hostname) $(date -Is) load $(cut -d' ' -f1-3 /proc/loadavg)"
for rep in 1 2; do
for o in track_up north_up; do
  for r in 5 10 20 40; do
    for t in $TREES; do
      tag=$t-$o-$r
      QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$t/src:$D/$t/tests timeout 600 $PY tool.py --charts $CH \
        --tiles /data/makerplane-data/terrain/tiles \
        --lat $LAT --lon $LON --track $TRK --range $r --width 1880 --height 1000 \
        --nd-mode expanded --orientation $o --max-nm 40 --out out/$tag-r$rep.png --paints 60 \
        $( [ $rep = 1 ] && [ $t = fix ] && echo --source out/src-$o-$r.png ) 2>&1 | grep -v -i warn | sed "s/^/rep$rep $tag: /"
    done
  done
done
done
