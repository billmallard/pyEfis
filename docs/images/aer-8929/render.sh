#!/bin/sh
# NDHB1 (AER-8929) heading-bug strips: branch EXPANDED + CTR, dev off for the byte check.
cd ~/bench-scratch/aer-8929 || exit 1
PY=~/pyefis-venv/bin/python
SC="approach hdgold hdgfail hdgaft"
for sz in "650 1000 panel" "800 480 hw"; do set -- $sz
  for mode in expanded ctr; do
    (cd branch && QT_QPA_PLATFORM=offscreen nice -n 10 $PY tools/render_nd_evidence.py \
        --width $1 --height $2 --font B612 --mode $mode --scenes $SC --styles standard \
        --out out/$3) || echo "RENDER FAIL $mode $3"
  done
  (cd branch && QT_QPA_PLATFORM=offscreen $PY tools/render_nd_evidence.py --width $1 --height $2 \
      --font B612 --scenes off --styles standard --out out/$3)
  (cd dev && QT_QPA_PLATFORM=offscreen $PY tools/render_nd_evidence.py --width $1 --height $2 \
      --font B612 --scenes off --styles standard --out out/$3)
  cmp dev/out/$3/nd_off_standard.png branch/out/$3/nd_off_standard.png && echo "BYTE-IDENTICAL off $3"
done
ls -R branch/out
