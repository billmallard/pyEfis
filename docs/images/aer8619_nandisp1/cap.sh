#!/bin/sh
# NANDISP1 bench capture for one tree ($1 = pye or pye-dev).
D=$HOME/bench-scratch/aer8619
TREE=$1
cd $D || exit 1
shot() {   # $1 = name: SIGUSR1 the offscreen pyEfis, keep the new frame
  P=$(cat efis-$TREE.pid)
  if ! kill -0 $P 2>/dev/null; then echo "$1: PROCESS GONE"; return; fi
  T=$(date +%s); kill -USR1 $P; sleep 4
  M=$(stat -c %Y /tmp/pyefis_screenshot.png 2>/dev/null || echo 0)
  if [ "$M" -ge "$T" ]; then cp /tmp/pyefis_screenshot.png $D/$TREE-$1.png; echo "$1: alive, frame saved"
  else echo "$1: alive, no new frame"; fi
}
rm -f override
sh efis.sh $TREE; sleep 45; shot 1-finite
printf 'IAS=nan\nALT=nan\nHEAD=nan\n' > override; sleep 5; shot 2-nan
sh efis.sh $TREE; sleep 45; shot 3-restart-on-nan
rm -f override; sleep 5; shot 4-finite-again
P=$(cat efis-$TREE.pid); kill $P 2>/dev/null
echo "--- log tail"; grep -n "Error\|Traceback\|Fatal\|Abort" efis-$TREE.log | tail -5
