# MAPGL1: the moving map track up, and its layer images as GPU textures

Backlog item MAPGL1, [pyEfis#1142](https://github.com/billmallard/pyEfis/issues/1142), board AER-9468, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-30 on `dev` (`d8668f03`) with
FRAME1's harness and feed (`tools/dual_display_bench.py`, `docs/perf/frame1/`) and MAPPAINT2's per-layer probe, on
the Pi 5 and the Beelink. The prototype is on branch
[`aer-9468/mapgl1-proto`](https://github.com/billmallard/pyEfis/tree/aer-9468/mapgl1-proto) and is not merged.
Every table: `tables.md`, built by `make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz`.

<!-- RECOMMENDATION -->

## Question 1: what the map costs today track up, in a turn

FRAME1's feed turns 10 degrees a second the whole run, so a track-up map turns on every tick of its 10 Hz clock. North
up, MAPPAINT2's cached layer image is reused through the turn; track up, the layers turn, so every tick redraws them.

### Pi 5, the map as the Pi's gateway sets it (standard style, every layer on)

| Map | Displays | Map ms/s | ms a paint | Map paints/s | SVS /s | Second map paints/s |
|---|---|---|---|---|---|---|
| north up | one | 68.7-69.8 | 6.93-7.14 | 9.77-9.91 | 18.99-20.00 | - |
| **track up** | one | **196.7-214.5** | **19.77-21.47** | 9.95-9.99 | 17.66-19.08 | - |
| north up | two (second: a moving map, 1920x1080) | 264.4-290.6 | 13.94-16.95 | 8.56-9.48 | 12.74-14.91 | 8.58-9.48 |
| **track up** | two | **452.2-455.8** | **37.19-39.95** | 5.70-6.08 | **9.69-10.32** | **5.71-6.08** |

<!-- Q1-PI-NOTES -->

### Beelink

<!-- Q1-BEELINK -->

### Where a track-up paint goes (Pi 5, one display, per-layer probe)

<!-- Q1-LAYERS -->

## The prototype

<!-- PROTO -->

## Question 2: a turn, a zoom and a pan with the layer images as textures

<!-- Q2 -->

## Question 3: the VFR chart, and the picture against `dev`

<!-- Q3 -->

## Question 4: a second map on a second display

<!-- Q4 -->

## Question 5: how the map sits in the window

<!-- Q5 -->

## Method

<!-- METHOD -->

## What this does not cover

<!-- NOTCOVERED -->

## Benches: every change, and the restore

<!-- BENCHES -->
