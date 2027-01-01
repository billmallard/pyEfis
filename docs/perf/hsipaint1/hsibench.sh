#!/bin/sh
# HSIPAINT1 (AER-9372, pyEfis#1096): HSI paint ms, dev against the branch,
# interleaved, under the bench lock. Stops no service, writes no checkout.
#   setsid nohup sh hsibench.sh D PY [simcheck] > D/run.log 2>&1 < /dev/null &
set -u
D=$1; PY=$2; SIM=${3:-}
idle() { [ -z "$SIM" ] && return 0; curl -s -m 10 http://10.110.10.167:8770/health | $PY -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('xplane_running') else 1)"; }
deadline=$(( $(date +%s) + 6*3600 ))
while :; do
  [ $(date +%s) -gt $deadline ] && { echo "$(date -Is) GAVE UP"; exit 3; }
  exec 9>/tmp/pyefis-bench.lock
  if flock -w 600 9; then
    if idle; then break; fi
    flock -u 9; echo "$(date -Is) sim bench busy, waiting"; sleep 120
  else
    echo "$(date -Is) lock busy, waiting"
  fi
done
echo "$(date -Is) lock held; load $(cut -d' ' -f1-3 /proc/loadavg)"
for round in 1 2; do
  for t in dev branch; do
    echo "== $t round $round $(date -Is)"
    (cd $D/$t && QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$t/src timeout 600 $PY tools/bench_hsi_paint.py --repeats 3 --json $D/$t-r$round.json 2>&1 | grep -v Fontconfig)
  done
done
for t in dev branch; do
  (cd $D/$t && QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/$t/src timeout 900 $PY tools/bench_hsi_paint.py --hashes $D/$t-hashes.txt 2>/dev/null)
done
cmp -s $D/dev-hashes.txt $D/branch-hashes.txt && echo "HASHES IDENTICAL ($(wc -l < $D/dev-hashes.txt) frames)" || echo "HASHES DIFFER: $(diff $D/dev-hashes.txt $D/branch-hashes.txt | grep -c '^<')"
echo "$(date -Is) ALLDONE"
