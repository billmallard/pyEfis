#!/bin/sh
# PROCSEL1 (AER-9464): render the PROC page just opened with an approach loaded,
# on the Beelink, from branch aer-9464/procsel1, against the bench's installed packs.
set -eu
D=$HOME/bench-scratch/aer9464
[ -d $D/pyEfis ] || { mkdir -p $D; git clone -q --depth 1 -b aer-9464/procsel1 https://github.com/billmallard/pyEfis.git $D/pyEfis; }
cd $D/pyEfis
git log -1 --format='HEAD %H'
rm -f docs/images/procsel1/bench_*.png
PROCSEL1_PACKS=/data/makerplane-data PROCSEL1_OUT=bench_beelink_proc_opened.png \
QT_QPA_PLATFORM=offscreen PYTHONPATH=$D/pyEfis/src:$D/pyEfis \
timeout 300 nice -n 10 $HOME/pyefis-venv/bin/python -m pytest \
    tests/instruments/flight_plan/render_procsel1_evidence.py -o addopts="" -q -p no:cacheprovider -W ignore 2>&1 | tail -3
ls -la docs/images/procsel1/bench_beelink_proc_opened.png
sqlite3 /data/makerplane-data/procedures/current/procedures.sqlite "select distinct cycle from procedures limit 3" 2>/dev/null || true
hostname; date -u
