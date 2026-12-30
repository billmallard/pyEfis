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

- **Runs:** FRAME1's method on each bench (`pi.sh`, `bl.sh`, both holding `/tmp/pyefis-bench.lock`): 30 s warm-up,
  90 s measured, the 36-key feed at 20 Hz (turning 10 degrees a second, rolling), DSP3j's `main-1920x1200` config
  built from the committed base tree. `att-` runs carry FRAME1's attribution probe (`DDB_ATTRIB=1`), `lay-` runs
  MAPPAINT2's per-layer split as well, `rate-` runs no probe. Labels are `<probe>-<variant>-<displays>-<repeat>`.
- **The trees:** `base` is the record branch, `dev` (`d8668f03`) plus `docs/perf/mapgl1/` only; `proto` is the
  prototype branch, the same `dev` plus the prototype and a probe change that counts the map's real paints
  (`paint_map`) whichever child draws them.
- **Variants** (`orient_cfg.py`): `nu` north up, `tu` track up; `v` the VFR chart style (the us-west charts pack);
  `g` the prototype (`gl_layers: true`); `s` the GPU filters every window image (`gl_smooth: true`); `t` turn mode.
  The question-1 batch kept the gateway's map keys; every later batch pins them all (the map's style, layers, range,
  orientation and ND), because the two gateways hold different values (the Beelink's held the nav-only style with
  roads and airspace off).
- **The map's cost** is every paint key of the map, exclusive: `paint:MovingMap` on `dev`; `paint:MapCPUOverlay` and
  `paint:MapGLBase` on the prototype; plus, in a `lay-` run, the named sections taken out of them. The GL child's
  paint holds Qt's GL paint engine work and any texture upload; the GPU's own time is in the render share.
- **Uploads** come from the prototype's own counters (`MAPGL_STATS`): a window image the GL child had not drawn before
  is a texture upload in that paint.
- **Captures** (`mapgrab.py`, `compare.py`): the MAPPAINT2 map widget (662x545, 10 NM, the same layers and packs) on
  each bench's display server, north up and track up, the standard and VFR styles, five times in FRAME1's feed, each
  frame a fresh settled widget, and the same five in one widget (the frame clock's cached path). `compare.py` counts
  the pixels that differ from `dev` and by how much.
- **Gestures** (`gesture.py`): a pinch (10 to 40 NM and back, 90 events at 60 Hz), a pan (3 s at 60 Hz) and a manual
  rotate (3 s, 180 degrees) through the map's own entry points and gesture phase, on a still aircraft, in a window of
  their own. Measured over each gesture: the map's paint (wall and CPU), the GL child's paint, and the GUI thread's
  CPU a second, which holds the window's compose.

## What this does not cover

<!-- NOTCOVERED -->

## Benches: every change, and the restore

<!-- BENCHES -->
