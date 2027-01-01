#!/bin/sh
# SVSGL1: one run with a py-spy native+idle profile of the probe. spy.sh <label> [probe env...]
D=$HOME/bench-scratch/aer8918
label=$1; shift
( sleep 60
  u=$(systemctl --user list-units --no-legend 'ddb-*' | awk '{print $1}' | head -1)
  pid=$(systemctl --user show -p MainPID --value "$u")
  echo "spy unit $u pid $pid" > $D/runs/spy-$label.log
  sudo -n $HOME/pyefis-data-venv/bin/py-spy record --pid $pid --duration 40 --rate 100 --native --idle --threads \
     --format raw --output $D/runs/spy-$label.raw >> $D/runs/spy-$label.log 2>&1 ) &
sh $D/run.sh spy-$label "$@"
wait
