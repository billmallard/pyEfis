#!/bin/sh
# BRF10 (AER-7767): peak RSS of the SVS + map readers, dev vs branch, alternating.
cd ~/bench-scratch/aer-7767
PY=~/pyEfis/.venv/bin/python
T=/data/makerplane-data/terrain/tiles
N=/data/makerplane-data/navdata/current/airports.sqlite
: > results.jsonl
for i in 1 2 3; do
  for tree in dev branch; do
    out=$(QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD/$tree/src $PY rss_probe.py --tiles $T --nasr $N 2>err-$tree-$i.log | tail -n 1)
    echo "{\"tree\": \"$tree\", \"run\": $i, \"result\": ${out:-null}}" >> results.jsonl
  done
done
cat results.jsonl
