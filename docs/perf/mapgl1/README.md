# MAPGL1: the moving map track up, and its layer images as GPU textures

Backlog item MAPGL1, [pyEfis#1142](https://github.com/billmallard/pyEfis/issues/1142), board AER-9468, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-30 on `dev` (`d8668f03`) with
FRAME1's harness and feed (`tools/dual_display_bench.py`, `docs/perf/frame1/`) and MAPPAINT2's per-layer probe, on
the Pi 5 and the Beelink. The prototype is on branch
[`aer-9468/mapgl1-proto`](https://github.com/billmallard/pyEfis/tree/aer-9468/mapgl1-proto) and is not merged.
Every table: `tables.md`, built by `make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz`.

## The answer

**Recommendation: build part of it.** Move the map's window-image layers to GPU textures (follow-on MAPGL2), filtering
only a turned or scaled window, so the VFR chart turns smoothly. Leave turn mode, which also turns the screen-space
layers' image on the GPU, to Bill and Design as a look decision (follow-on MAPGL3): it is the larger win, but labels
tilt up to 2.5 degrees between redraws. Both items are drafted `needs-Bill` in the workspace backlog.

| Track up, FRAME1's turning feed | Pi 5 `dev` | Pi 5 prototype | Pi 5 turn mode | Beelink `dev` | Beelink prototype | Beelink turn mode |
|---|---|---|---|---|---|---|
| One display: map ms/s | 200.6-202.7 | **135.2-136.1** | **63.7-65.5** | 149.8-156.6 | **96.9-108.8** | **47.9-48.9** |
| One display: ms a paint | 20.1-20.4 | 13.6 | 6.5-6.6 | 15.0-15.7 | 9.7-10.9 | 4.8-4.9 |
| One display: SVS /s | 18.5-18.7 | 19.8-20.2 | 20.6-20.9 | 29.8-30.0 (cap 30) | 30.1-30.2 | 30.2 |
| One display: GPU render share | 83% | 91-92% | 95-96% | 43-44% | 42-44% | 42% |
| Two displays: both maps ms/s | 459.2-461.7 | 367.2-369.2 | 177.2 (one run) | 583.1-583.4 | 277.0-282.0 | 130.2 |
| Two displays: second map paints/s | 6.30-6.33 | **9.65-9.69** | 9.78 | 9.43-9.51 | 9.96-9.97 | 9.96-9.97 |
| Two displays: SVS /s | 10.5 | 11.6-11.8 | **16.1** | 12.7 | **25.1-25.8** | **29.4-29.6** |
| Two displays: second window flush + compose ms/s | 22.8-22.9 | 99.5-102.4 | 99.1 | 12.7-13.0 | 48.5-48.7 | 48.2-48.9 |

- **Question 1: track up costs three times north up**, and with a second map it takes the frame (FRAME1's map row
  was north up). MAPPAINT2's steps do not make it small.
- **The prototype takes a third off a track-up paint on both benches** (the four turned window blits), and lets a
  second display's map paint at its full 10 Hz on the Pi (6.3 today).
- **The Pi's GPU is the limit it runs into.** It already keeps the V3D's render queue 83% busy track up; the prototype
  takes that to 91-96%, and one display's SVS rate gains only 1.1-2.4 frames a second. The GUI thread's freed time
  goes to more frames and composes, not to idle.
- **A map-only window pays for its GL child:** it becomes a GL-composed window, and its flush and compose cost
  77 ms/s more on the Pi and 36 more on the Beelink (COMPOSE1's CPU-tiled upload of the whole window). The main
  window, already composed for the AI, pays nothing new.
- **Uploads are rare:** a window image is uploaded only when a worker publishes a new one, 0.04 times a second on
  this feed (6.4-9.8 ms that paint on the Pi, 2.1-3.5 on the Beelink).
- **Zoom and pan:** the map's paint per frame halves on the Beelink and falls by half to two thirds on the Pi
  (15-27 ms to 6-10), and the process's CPU falls by about half on the Beelink and two thirds on the Pi. A pinch on the Pi holds 30
  frames a second (28.6-29.3 today).
- **The picture:** 4.4-7.7% of pixels differ from `dev`, almost all by a few levels on anti-aliased edges; the larger
  differences are listed under question 3, each with its cause. None adds, removes or moves a feature by more than a pixel; turn mode turns labels.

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

### A track-up turn (FRAME1's feed, one display, pinned map keys)

The table above has the rates. Per paint, MAPPAINT2's split (`lay-tu-1d` against `lay-tug-1d`, ms a paint):

| Section | Pi 5 `dev` | Pi 5 prototype | Beelink `dev` | Beelink prototype |
|---|---|---|---|---|
| airspace (window, and its labels on the CPU) | 2.43 | 0.27 (two calls: GPU window, CPU labels) | 2.19-2.33 | 0.19 (two calls) |
| roads, radar, terrain (windows) | 5.59 | 0.36 | 3.60-3.94 | 0.18-0.19 |
| the GL child's own paint (Qt's GL engine) | - | 0.70 | - | 0.62-0.63 |
| the layer image's fill and blit | 1.33 | 1.21 (now transparent, blended) | 0.73-0.75 | 0.77-0.79 |
| fixes, airways, flight plan, rings, airports, navaids, traffic | 8.33 | 8.14 | 5.94-6.11 | 5.58-5.98 |
| the overlay and the rest of the paint | 3.21 | 3.19 | 2.25-2.27 | 2.35-2.36 |

- **The windows' turn leaves the CPU:** 8.0 ms a paint on the Pi becomes 0.6 plus the GL child's 0.7 (one run
  each on the Pi, two on the Beelink).
- **The screen-space layers do not get cheaper** (the prototype draws them as `dev` does). They are what is left, and
  what turn mode removes: it redraws them 2.3-2.4 times a second instead of 10, uploading the 662x545 image each time
  (10.6-11.3 ms that paint on the Pi, drawing included; 8.1-8.5 on the Beelink).
- **The transparent image's fill and blend cost what the opaque one's did.** A build could drop the fill by drawing
  the screen-space layers straight onto the CPU child.
- **The main window's compose grows with the frame rate** (Pi 107-112 ms/s `dev`, 124-131 prototype, 171-176 turn
  mode; north up `dev` reads 176): the composes are the same work, there are more of them.

### Upload on a rebuild

A window image is uploaded the first time the GL child draws it. On this feed the workers publish one 0.04 times a
second (terrain, roads, airspace and radar windows re-anchor after 15% of their span). The paint carrying an upload
costs the Pi 6.4-9.8 ms against 0.8-1.0 without; the Beelink 2.1-3.5 against 0.5-0.6. A 3,100 px chart window is about
6 ms of CPU tiling on the Pi (COMPOSE1's 0.66 ms a megapixel); it is paid once a window, not once a paint.

### A zoom and a pan (`gesture.py`, the map alone in its window, the aircraft still)

| Gesture, standard style | Pi `dev` | Pi prototype | Beelink `dev` | Beelink prototype |
|---|---|---|---|---|
| pinch: map ms a paint | 23.9-26.1 | **7.3-9.6** | 19.8-22.5 | **12.2-12.9** |
| pinch: map paints/s | 28.6-29.3 | 30.6-30.7 | 30.6 | 30.6-30.7 |
| pinch: process CPU ms/s | 1321-1478 | **370-476** | 1024-1209 | **613-653** |
| pinch: GUI thread CPU ms/s | 284-294 | 299-381 | 354-406 | 469-497 |
| pan: map ms a paint | 16.6-18.4 | 5.7-6.7 | 17.2-18.2 | 9.7-9.8 |
| pan: process CPU ms/s | 892-986 | 286-337 | 877-932 | 484-494 |
| rotate: map ms a paint | 14.7-14.9 | 7.8-10.1 | 21.8-22.1 | 12.9-13.3 |
| rotate: process CPU ms/s | 750-767 | 378-480 | 1090-1110 | 633-651 |

- **`dev`'s map paint waits on Qt's raster thread pool:** its wall time is about twice its CPU time, and the process
  burns 0.9-1.5 s of CPU a second, most of it scaling and turning the window images on other cores. On the GPU that
  work is gone.
- **The GUI thread's CPU rises** by up to about 100 ms/s on both benches: the GL child's paint (18-29 ms/s on the Pi,
  40-58 on the Beelink at 30 paints a second) and the compose of a window that is now GL-composed. In the cockpit the
  map shares the AI's window, which is GL-composed already (above).
- **The screen-space layers still redraw every gesture frame**, as on `dev`. The gestures move the view (range, pan,
  manual rotation), which turn mode does not cover.
- The VFR style gives the same picture (`tables.md`).

## Question 3: the VFR chart, and the picture against `dev`

### The VFR chart turns smoothly, at no CPU cost

| Track up, VFR chart, one display | Map ms/s | ms a paint | SVS /s |
|---|---|---|---|
| Pi 5 `dev` (nearest-pixel turn) | 207.2 | 20.8 | 18.35 |
| Pi 5 prototype, `gl_smooth` (GPU-filtered turn) | **131.6** | 13.2 | 19.90 |
| Beelink `dev` | 144.7-152.5 | 14.5-15.3 | 30.0-30.2 |
| Beelink prototype, nearest | 99.3-99.5 | 9.9-10.0 | 30.2 |
| Beelink prototype, `gl_smooth` | **99.2-101.0** | 9.9-10.1 | 30.2 |
| Beelink turn mode, `gl_smooth` | 48.1-49.2 | 4.8-4.9 | 30.2 |

**Filtering costs nothing measurable:** 99.2-101.0 ms/s against 99.3-99.5 nearest; the GL child's own paint 6.0 against
6.2 ms/s. CHARTSMOOTH1 measured 7-10 ms a paint for the same filter on the Beelink's CPU.

![dev's nearest-pixel turn of the chart, left, against the GPU-filtered turn, right; 4x, nearest neighbour](img-beelink/chart.png)

*Beelink, track up, t = 12.5 s into the feed, enlarged 4x (nearest neighbour). Left `dev`, right the prototype with
`gl_smooth`.*

### The picture against `dev`

`mapgrab.py` on each bench's display server, one batch per bench (`dev`, prototype, prototype with `gl_smooth`, turn
mode), 40 frames each (north up and track up, standard and VFR, fresh and cached), the radar and METAR layers off the
live feed so every tree sees the same "no answer" pictures. Full counts: `raw-*.tgz`, `grabs/cmp-*.md`.

| Prototype against `dev` | Beelink | Pi 5 |
|---|---|---|
| Pixels that differ, standard style | 4.4-4.9% | 6.5-7.7% |
| Largest difference, standard style | 76-92 levels of 255 | 31-92 |
| Pixels over 8 levels, standard style | 373-1,124 | 3,380-4,808 |
| Pixels that differ, VFR style | 4.2-12.0% | 6.0-24.1% |
| Pixels over 8 levels, VFR style | 429-14,896 | 723-39,416 |

![dev, the prototype and turn mode, track up, t = 12.5 s](img-pi5/frames.png)

*Pi 5, track up, standard style, t = 12.5 s, full size: `dev`, the prototype, turn mode.*

![dev, the prototype and turn mode around KSBA's labels, 4x](img-pi5/labels.png)

*The same three around KSBA, enlarged 4x (nearest neighbour).*

**Every difference, by cause:**

1. **Anti-aliased edges inside the window images, 1-8 levels** (most of the differing pixels; grey in
   `img-*/diff.png`): the GPU's bilinear filter and blend round differently from Qt's raster engine on the roads,
   coast and airspace boundaries. Not visible at 1x.
2. **Cell edges in nearest-sampled windows, one pixel, up to 90-215 levels** (radar cells and its no-data hatch,
   water against land, chart text): where a window pixel's edge falls on a screen pixel's centre, the GPU's nearest
   sample takes the neighbour. On an unturned, unscaled VFR chart this happens row by row, so whole rows of the chart
   sit one pixel off (`nu-vfr` fresh frames: up to 24% of pixels on the Pi). A build snaps an unturned 1:1 blit to
   whole pixels, as the raster engine effectively does.
3. **Label text in the CPU layer image, up to about 90 levels on the Pi's glyph edges**: the screen-space layers are
   drawn into a transparent image and blended over the GPU's windows, and glyph edges blended twice round differently
   from glyph edges drawn onto the opaque map (the reason `ScreenImage` keeps text out of its images). The Beelink
   shows it less. A build draws the screen-space layers straight onto the CPU child, with no intermediate image.
4. **`gl_smooth` everywhere changes 58-80% of pixels by up to 73-129 levels**, north up too: every window is filtered,
   relief and chart included. A build filters only a turned or scaled window, which keeps north up as `dev` has it.
5. **Turn mode, track up only:** 2,670-6,956 pixels a frame over 8 levels, at the labels and symbols of the
   screen-space layers, turned up to 2.5 degrees off upright between redraws (north up it equals the prototype).
   This is a change in what the pilot sees, for Design and Bill.

Each frame of a run differs from the others (the feed turns and moves), so identical counts are not blank frames.

## Question 4: a second map on a second display

FRAME1's second display: the MOVING_MAP screen alone, 1920x1080, in the same process (one GUI thread paints both).
Rates in the answer table; north up in `tables.md`.

- **Pi 5:** `dev` cannot keep the second map at its clock track up (6.3 paints a second). The prototype brings it to
  9.7 and the main display's SVS from 10.5 to 11.7; turn mode to 9.8 and 16.1. The second window now composes through
  the GPU: its flush and compose cost 99-102 ms/s against 23, about 10 ms a frame, which takes much of the gain back.
  The GPU's render share goes from 47-48% to 61-63% (85% turn mode).
- **Beelink:** `dev` keeps the second map at about 9.5 a second but SVS falls to 12.7. The prototype restores SVS to
  25.1-25.8 and turn mode to 29.4-29.6; the second window's flush and compose cost 48-49 ms/s against 13.
- **North up, two displays (Beelink, one run each):** `dev` 245.5 ms/s of map paint and SVS 25.2; the prototype 143.1
  and 29.5. The second window's compose cost 34.7 against 8.5.
- **The second window's compose is COMPOSE1's cost moved to a new window**, not new work in the map: Qt uploads that
  window's whole backing store each compose, and Mesa tiles it on the Pi's CPU. COMPOSE1's Mesa fix (`fa7779c9`, not
  released) halves it; a second display whose map is the window's only content could also draw the overlay into the
  GL pass and leave the backing store empty (question 5).

## Question 5: how the map sits in the window

**In the prototype the map is its own `QOpenGLWidget` beside the AI's, with a raster child over it,** and that is the
recommendation for the build.

- **In the main window it adds no compose step:** the window is GL-composed for the AI already, and the map's GL child
  is one more texture in that compose. The main compose row moves with the frame rate, not with the GL child.
- **In a window with no other GL content (a second display's map) it makes the window GL-composed**, which costs
  36-77 ms/s (question 4).
- **One GL pass (the map inside the AI's, or the overlay inside the map's)** would save the second window's backing-store
  upload, but it puts the overlay's text through Qt's GL glyph cache, which is where every V3D stall FRAME1 caught comes
  from (the AI's text), or makes the overlay an uploaded image every frame. Neither is measured here.
- **GLPASS1** (pyEfis#1141, the gauges in the AI's GL pass) has not landed; it was on the Pi today. If it lands with a
  way to draw text in one pass without the glyph-cache stalls, the second-display case is where it pays for the map.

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

- **The prototype is a prototype.** It has no texture budget: Qt's GL paint engine keeps textures in its own cache, with
  its own limit, and a chart window for a 1880x1000 map is about 39 MB, so a pinch that shows two is large against it
  (not measured); no ND path in turn mode, no tests, and
  it was not run in the live service. Turn mode is track up only.
- **The Pi throttled.** It reached its 83 C soft limit in most runs (throttle flags in 4-92% of samples, over 80% in
  most runs; the CPU at 2.2-2.4 GHz), though each run started at or under 80 C. Trees alternated, so the comparisons stand; absolute rates are
  a hot Pi's. FRAME1's Pi stayed at or under 81 C.
- **Repeats:** two per configuration for the headline rows; one for the north-up, VFR-on-the-Pi and turn-mode
  two-display rows (marked "one run"). `rate-` runs (no probe) agree with the probed runs within 0.1-0.3 SVS frames.
- **The feed turns 10 degrees a second for the whole run.** Straight and level track up redraws only on position
  steps (about 2.6 a second, MAPPAINT2), so the gain there is smaller; not measured.
- **The ND** was off in every pinned run; the prototype draws it in the overlay unchanged. Not measured with the ND.
- **The GPU's own time per frame** is not split (SVS against the map's textures); only the process's render share.
- **Captures are widget grabs on each bench's display server**, not photographs of the glass, with the radar and
  METAR layers cut off from the live feed. The Beelink's question-2 captures and VFR gestures used the wrong charts
  pack and live weather; they were redone (`q4`) and the first set is kept, unused, in the raw data.
- **Turn mode's label tilt was measured, not judged.** How it looks in a real turn on the glass is Bill's.

## Benches: every change, and the restore

- **Beelink, 2026-12-30 15:53-19:17 UTC**, four batches under `/tmp/pyefis-bench.lock` (`~/.bench-session` written
  throughout; X-Plane and the sim queue idle at every start): `pyefis.service` stopped, a transient X on `:0`, HDMI-2
  forced on. Each batch restored itself on exit (X stopped, the connector back to `detect`, the service started, the
  hold removed); another run took the lock straight after each restore, so the service reads stopped under that run's
  hold. The live checkout stayed at `d8668f03`. A duplicate of the first batch, started late by a timed-out launch
  command, ran one restore when it was killed while holding the lock; it measured nothing.
- **Pi 5, 2026-12-30 09:50-10:22 and 13:05-14:01 CST**, two batches under the lock: `pyefis.service` stopped, FRAME1's
  two labwc window rules added (`rc.xml` backed up), and after each batch `rc.xml` restored (0 DDB rules left), the
  service active with 0 restarts and its frame monitor armed, the hold removed. The live checkout and config were not
  touched. A first queued question-2 batch was cancelled while still waiting for the lock and replaced by a smaller one.
- **The probes and the prototype never ran in either live service.** Scratch: `/data/bench-scratch/aer9468` (Pi) and
  `~/bench-scratch/aer9468` (Beelink).

## Reproduce

```sh
# On a bench, D holds base/ (this branch) and proto/ (aer-9468/mapgl1-proto):
setsid nohup sh base/docs/perf/mapgl1/pi.sh "att-tu-1d-a=base att-tug-1d-a=proto ..." > pi.log 2>&1 < /dev/null &
GRABS="dev=base gl=proto:--gl gls=proto:--gl,--smooth glt=proto:--gl,--turn" \
GESTURES="dev-std=base gl-std=proto:--gl" sh base/docs/perf/mapgl1/bl.sh "" > bl.log 2>&1
# Tables and pictures:
python3 docs/perf/mapgl1/make_tables.py <runs dir>
python3 docs/perf/mapgl1/gesture_table.py <gestures dir>
python3 docs/perf/mapgl1/compare.py <grabs>/dev <grabs>/gl --diff <out>
python3 docs/perf/mapgl1/crops.py <grabs> docs/perf/mapgl1/img-<bench>
```

`raw-pi5.tgz` and `raw-beelink.tgz`: `runs-q1` (gateway keys), `runs-q2` (pinned keys), `runs-q3` (Beelink turn mode),
`gestures`, each capture set's `grabs.json` and comparison, and the batch logs.
