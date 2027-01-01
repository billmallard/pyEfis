#!/bin/sh
# SVSLOWRES1 (AER-9540): svs_capture frames, dev beside the branch, on this
# bench's GPU. Default and render_scale 1.0 must equal dev byte for byte;
# 0.85/0.7/0.5 are the look. Runs under the bench lock.
set -u
D=${D:?}; PY=${PY:?}; ENVV=${ENVV:-}
TILES=/data/makerplane-data/terrain/tiles
NASR=/data/makerplane-data/navdata/current/airports.sqlite
WATER=/data/makerplane-data/water/current/water.sqlite
OUT=${EQ_OUT:-$D/eq}; mkdir -p $OUT
if [ -z "${BENCH_LOCK_HELD:-}" ]; then  # all.sh holds it for the batch
  exec 9>/tmp/pyefis-bench.lock
  echo "$(date -Is) waiting for the bench lock"
  flock -w ${LOCK_WAIT:-7200} 9 || { echo "LOCK TIMEOUT"; exit 7; }
fi
echo "$(date -Is) lock held; dev $(git -C $D/dev rev-parse --short HEAD) branch $(git -C $D/pyEfis rev-parse --short HEAD)"
cap() {  # cap <tree> <name> <pose args> [extra]
  t=$1; n=$2; shift 2
  ( cd $D/$t && env $ENVV PYTHONPATH=src timeout 300 $PY $D/pyEfis/tools/svs_capture.py --offscreen \
      --tiles $TILES --nasr $NASR --water $WATER --width 1248 --height 1200 "$@" --out $OUT/$n.png ) \
      > $OUT/$n.log 2>&1
  echo "$n rc=$? $(sha256sum $OUT/$n.png 2>/dev/null | cut -c1-16)"
}
# Santa Barbara coast (FRAME1's area) and Telluride's mountains.
P1="--lat 34.4275 --lon -119.8546 --alt 4500 --heading 270 --range 20"
P2="--lat 37.9538 --lon -107.7 --alt 11500 --heading 90 --pitch -3 --range 20"
for p in 1 2; do
  eval P=\$P$p
  cap dev p$p-dev $P
  cap pyEfis p$p-br $P
  cap pyEfis p$p-br-s100 $P --render-scale 1.0
  for s in 0.85 0.7 0.5; do cap pyEfis p$p-br-s${s#0.} $P --render-scale $s; done
done
echo "$(date -Is) ALLDONE"
