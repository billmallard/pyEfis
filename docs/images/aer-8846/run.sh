#!/bin/sh
# Run on the Beelink from ~/bench-scratch/aer8846: three trees, four scenes.
set -e
cd "$(dirname "$0")"
PY=~/pyefis-venv/bin/python
MIS='3|1|APMISCMP|AP MISCOMPARE|HANDS ON THE CONTROLS'
LIM='3|1|APLIMIT|AP LIMIT|HANDS ON THE CONTROLS'
TRK='2|1|APMISTRK|AP MISTRACK|'
for tree in before after twoline; do
  export QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD/$tree/src
  $PY render.py out/$tree-miscompare.png "$MIS"
  $PY render.py out/$tree-limit.png "$LIM"
  $PY render.py out/$tree-mistrack.png "$TRK"
  $PY render.py out/$tree-all3.png "$MIS" "$LIM" "$TRK"
done
fc-match "DejaVu Sans Condensed:bold" > out/font.txt
QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python montage.py
