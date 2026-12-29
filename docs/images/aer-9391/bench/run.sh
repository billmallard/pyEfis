#!/bin/sh
# start|stop the scratch pyEfis
D=$HOME/bench-scratch/aer9391
case "$1" in
start)
  cd $D
  setsid sh -c "echo \$\$ > $D/pyefis.pid; QT_QPA_PLATFORM=offscreen PYTHONPATH=$HOME/src/pyEfis/src exec $HOME/pyefis-venv/bin/python -m pyefis.main --config-file $D/cfg/default.yaml" > $D/pyefis.log 2>&1 < /dev/null &
  sleep 1; echo "pid $(cat $D/pyefis.pid)";;
stop)
  kill "$(cat $D/pyefis.pid)" 2>/dev/null; echo stopped;;
esac
