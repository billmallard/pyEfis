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

- **Track up costs the Pi's map three times north up** on one display: 128-145 ms/s more, 13-14 ms more a paint.
  MAPPAINT2's steps do not make it small; they cannot, since the layers turn on every tick.
- **With a second map, track up takes the frame:** the two maps cost 452-456 ms/s, the second display's map paints
  5.7-6.1 times a second (from 8.6-9.5 north up), and SVS falls to 9.7-10.3 frames a second.
- **One display, the SVS rate barely moves** (17.7-19.1 track up, 19.0-20.0 north up): the frame is bound by the GPU,
  whose render queue this process keeps 81-94% busy.
- **The Pi throttled.** It reached its 83 C soft limit from the second run of this batch on (throttle flags in 44-96%
  of samples, the CPU at 2.1-2.2 GHz of 2.4); FRAME1's runs stayed at or under 81 C. Both orientations ran in the same
  state, alternately, so the comparison stands; the absolute numbers are a hot Pi's. `rate-nu-1d-a` (SVS 9.5/s) is left
  out of the tables: the whole system's CPU was 87% busy through it (37-51% in every other run), from outside this
  run. Later Pi batches cool to 80 C before each run.

### Beelink

The question-1 batch kept each gateway's map keys, and the Beelink's held the nav-only style with roads and airspace
off, so its first numbers are for a lighter map; the question-2 batch's `dev` runs, below, pin the Pi's map on both.

| Map | Displays | Map keys | Map ms/s | ms a paint | SVS /s | Second map paints/s |
|---|---|---|---|---|---|---|
| north up | one | gateway (nav only) | 37.8-38.4 | 3.78-3.84 | 30.25-30.29 | - |
| track up | one | gateway (nav only) | 95.3-98.4 | 9.55-9.84 | 30.25-30.27 | - |
| north up | two | gateway (nav only) | 168.1-169.9 | 8.41-8.51 | 29.37-29.40 | 9.99 |
| track up | two | gateway (nav only) | 358.4-364.5 | 18.26-18.32 | 23.85-24.20 | 9.81-9.95 |
| north up | one | pinned (standard, every layer) | 48.3-50.7 | 4.83-5.08 | 30.20-30.21 | - |
| **track up** | one | pinned | **149.8-156.6** | **14.99-15.68** | 29.84-30.04 | - |
| north up | two | pinned | 245.5 (one run) | 12.44 | 25.20 | 9.87 |
| **track up** | two | pinned | **583.1-583.4** | **30.67-30.92** | **12.71-12.72** | 9.43-9.51 |

- **The Beelink's frame is capped at 30 SVS frames a second** on one display, so track up costs it nothing visible
  there. With a second map it does: 583 ms/s of map paint and SVS at 12.7 frames a second (25.2 north up).
- The second display's map is the whole 1920x1080 window, so it costs more a paint than the main screen's 662x545 map.

### Where a track-up paint goes (Pi 5, one display, per-layer probe)

Every layer redraws on every tick track up. MAPPAINT2's split (`lay-tu-1d`, two runs, ms a paint at 9.9 paints a
second):

| Layer | Kind | Pi 5 ms a paint | Beelink ms a paint (pinned) |
|---|---|---|---|
| fixes | screen-space | 3.02-3.07 | 2.19-2.22 |
| airspace | **window image** (and its labels) | 2.52-2.56 | 2.19-2.33 |
| roads | **window image** | 2.29-2.32 | 1.94-2.10 |
| airways | screen-space | 2.01-2.06 | 1.75-1.93 |
| flight plan | screen-space | 1.95-1.96 | 0.47 |
| radar | **window image** | 1.86-1.91 | 0.88-0.99 |
| terrain | **window image** | 1.61-1.65 | 0.79-0.85 |
| the layer image's fill and blit | - | 1.30-1.35 | 0.73-0.75 |
| traffic | screen-space | 0.90-0.99 | 0.23-0.63 |
| range rings | screen-space | 0.82-0.83 | 0.42-0.43 |
| airports, navaids | screen-space | 0.69-0.70 | 0.64-0.66 |
| the overlay (radar and METAR legends, perf chip, ownship, chip) | per paint | 3.2-3.3 | 2.4 |

**About 9.7 ms of the Pi's 20-ms paint is turning the four window images on the CPU** (airspace, roads, radar,
terrain, plus the image's fill and blit); about 9.5 ms is drawing the screen-space layers again; 3.3 ms is the
overlay. North up, the window blits cost a fraction of this (1.0-1.5 ms each): an unturned blit is close to a copy.

## The prototype

Branch `aer-9468/mapgl1-proto` (`gl.py`, about 150 lines in the map), off by default (`gl_layers: true` turns it
on). The map keeps its layers, its worker-built windows and its frame clock; only the last step changes.

- **The six window-image layers** (terrain, VFR chart, rivers, roads, radar, airspace: every layer under z 20, all
  built north up on worker threads) are drawn by a `QOpenGLWidget` child under the map. Qt's GL paint engine keeps each
  window image as a texture, uploaded once when the worker publishes it, and the painter's transform turns, scales and
  places it on the GPU. Each layer's own `paint` runs unchanged, on a GL painter.
- **Everything else stays on the CPU, unchanged:** the screen-space layers (rings, airways, glide, airports, METAR,
  fixes, navaids, flight plan, traffic) go into a transparent image, and the overlay (ownship, the ND, the chip, the
  legends, the rail, the layer panel, the pointer) is painted over it, in a transparent child widget above the GL one.
  Qt's compose blends that child over the GL texture. Airspace is split: its window to the GPU, its labels to the CPU.
- **Turn mode** (`gl_turn_deg: 5`, `gl_pan_px: 4`, track up only, no ND) goes one step further: the screen-space
  layers' image is a texture in the GL child too, turned and moved by the GPU, and redrawn only every 5 degrees of turn
  or 4 px of motion. Between redraws its labels and symbols turn with the map, up to 2.5 degrees off upright. That is a
  difference in what the pilot sees, measured here so the choice can be made on numbers.
- **Not in the prototype:** the ND (it is drawn in the overlay as before, but turn mode stands down while it is on),
  a texture budget (Qt's GL paint engine caches textures up to its own limit), and any change to what a layer draws.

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
