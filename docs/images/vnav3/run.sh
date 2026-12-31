#!/bin/sh
# run.sh SCENE: feed the private gateway, run the scratch pyEfis offscreen,
# grab its main window after BOOT seconds.
K=$(dirname "$0"); SCENE=$1; BOOT=${BOOT:-30}
export INVOCATION_ID=vnav3-grab  # BCFG: the scratch config dir
python3 $K/feed.py $SCENE > $K/feed_$SCENE.txt 2>&1 &
FEED=$!
sleep 2
timeout $((BOOT + 60)) python3 $K/wrap.py $K/pfd_$SCENE.png $BOOT --config-file $BCFG/default.yaml > $K/efis_$SCENE.txt 2>&1
grep GRAB $K/efis_$SCENE.txt
kill $FEED 2>/dev/null
