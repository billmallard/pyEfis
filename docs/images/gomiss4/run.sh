#!/bin/sh
# run.sh SCENE: feed the private gateway, run the scratch pyEfis offscreen,
# grab its main window after BOOT seconds.
D=$(dirname "$0")/..
SCENE=$1; BOOT=${BOOT:-30}
. $D/env.sh; export INVOCATION_ID=gomiss4-grab
python3 $D/cap/feed.py $SCENE > $D/cap/feed_$SCENE.log 2>&1 &
FEED=$!
sleep 2
timeout $((BOOT + 40)) python3 $D/cap/wrap.py $D/cap/$SCENE.png $BOOT --config-file $D/bcfg/default.yaml > $D/cap/efis_$SCENE.log 2>&1
grep GRAB $D/cap/efis_$SCENE.log
kill $FEED 2>/dev/null
