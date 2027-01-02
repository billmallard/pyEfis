#!/bin/sh
# run.sh SCENE: feed the private gateway one moment of MISSHDG1's k1 flight,
# run the scratch copy of the Beelink's served config offscreen, and grab its
# main window after BOOT seconds. Environment: CAP (scratch dir holding
# bcfg/config, the copied config), K1 (fix.jsonl.gz), PORT, and the Qt env.
HERE=$(dirname "$0")
SCENE=$1; BOOT=${BOOT:-30}; PORT=${PORT:-3710}
export INVOCATION_ID=misshdg2-grab
python3 $HERE/feed.py "$K1" $SCENE $PORT > $CAP/feed_$SCENE.log 2>&1 &
FEED=$!
sleep 2
timeout $((BOOT + 40)) python3 $HERE/wrap.py $CAP/$SCENE.png $BOOT \
    --config-file $CAP/bcfg/config/default.yaml > $CAP/efis_$SCENE.log 2>&1
grep GRAB $CAP/efis_$SCENE.log
kill $FEED 2>/dev/null
