# HSIPAINT1: the HSI's paint cost, turning and straight

Backlog item HSIPAINT1, [pyEfis#1096](https://github.com/billmallard/pyEfis/issues/1096), board AER-9372, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-29. "dev" is this branch's base,
`cc9c658a`; "branch" is its head. The bench trees were checked file by file against both (git blob ids of
`instruments/hsi/__init__.py` and `instruments/helpers/__init__.py`).

## Result: ms per HSI paint, mean of 6 runs of 300 paints

The HSI at the Pi 5 panel's size (432 x 425 px), offscreen. "Turning" advances the heading 0.67 degrees a frame
(10 deg/s at 15 frames/s), so the rotated-rose cache misses on every frame. "Rose" is the rotated-rose lookup (on a
miss, the rotation itself); "rest" is everything else in the paint. "CPU" is the process's CPU time per frame, which
also counts Qt's raster thread pool.

| Bench | Flight | dev paint | branch paint | Change | dev rose / rest | branch rose / rest | dev CPU | branch CPU |
|---|---|---|---|---|---|---|---|---|
| Pi 5 | straight | 2.97 | 1.97 | -34% | 0.02 / 2.95 | 0.01 / 1.96 | 3.87 | 2.56 |
| Pi 5 | turning | 4.92 | 4.06 | -18% | 1.71 / 3.21 | 1.72 / 2.34 | 7.71 | 6.56 |
| Beelink | straight | 2.35 | 1.38 | -41% | 0.01 / 2.34 | 0.01 / 1.37 | 2.75 | 1.68 |
| Beelink | turning | 3.93 | 2.92 | -26% | 1.36 / 2.57 | 1.34 / 1.58 | 5.60 | 4.52 |

All in ms. The runs do not overlap: on every row the slowest branch run is faster than the fastest dev run (per-run
numbers in `raw-*/run.log` and the JSON files).

## Pixel identity

`bench_hsi_paint.py --hashes` hashes the composed HSI at every 0.25 degree, in both readout layouts: 2880 frames.
Both benches: `HASHES IDENTICAL (2880 frames)`, dev against branch (last lines of each `run.log`).

## What changed, and what did not

- `helpers.darken_to_contrast` is memoised. It ran about 70 Python contrast-ratio calls on every paint to colour the
  source and bearing tab labels.
- The rotated rose, the overlay and the readout shadow are widget-sized and mostly transparent. Each 1:1 blit now
  copies only the box that holds drawn pixels. A blit that would scale still draws the whole image.
- **The rotation itself is unchanged (the "rose" column).** Every clip of the rotated draw tried changed pixels:
  clipping to the disc's square changed about 40 px a heading, clipping to the ring about 300 px (up to 23/255), and
  dropping only the empty rows 408 px over 1440 headings. Qt's bilinear fetch and its coverage spans depend on the
  clip. A background pre-render does not help either: PyQt holds the GIL through `drawImage`.

## Reproduce

`hsibench.sh D PY [simcheck]` runs dev and branch interleaved (2 rounds x 3 repeats) under `/tmp/pyefis-bench.lock`,
then the hash pass, with `D/dev` and `D/branch` holding the two trees. It stops no service and writes no checkout.

    setsid nohup sh hsibench.sh D PY [simcheck] > D/run.log 2>&1 < /dev/null &

One run by hand:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 tools/bench_hsi_paint.py --repeats 3 --json out.json
    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 tools/bench_hsi_paint.py --hashes hashes.txt
