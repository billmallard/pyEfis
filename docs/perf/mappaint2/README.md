# MAPPAINT2: the moving map's paint, by layer, and what came out of it

Backlog item MAPPAINT2, [pyEfis#1094](https://github.com/billmallard/pyEfis/issues/1094), board AER-9374, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-29 on the FRAME1 configuration and
feed (`docs/perf/frame1/`): the main screen's moving map (MAP_CTL_TEST, about 662x545 px of the 1920x1200 screen, north
up, 10 NM, the stock layers plus airways, fixes, radar, METAR and glide), the 36-key feed at 20 Hz. Every table is in
`tables.md`, built by `make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz`.

## What was wrong

**Every map paint redrew every layer.** MAPPAINT1 (AER-5668) taught the map to repaint over a cached layer image when
only the overlay changes, keyed on the pose the frame clock watches. That pose held the ground track even north up,
where the layers are drawn unrotated, and FRAME1's feed turns 10 deg/s. So the key changed on every tick, and the cached
image was never reused: on the Pi, 1275 layer redraws and 0 reuses in 135 s (`why_patch.py`, below). Any turn on a
north-up map did the same.

## The changes, largest first

Each change is its own commit, and each one's pixels are pinned against the path it replaced
(`tests/instruments/test_map_paint_cache.py`). The bench numbers for each are in the step table below.

1. **A north-up turn repaints over the cached layer image** (`b97ca4df`). The clock keys the layer image on the track
   the rotation is built from: the track when track up, 0 north up. Ownship turns by TRACK, so the overlay-only repaint
   keys on it too. No layer reads ownship's track but through the transform's rotation (checked: `x.rot` is the only
   read).
2. **The fixes layer makes its pens and constants once a paint** (`d3c9fa77`). It was the largest layer: most of its time
   was Python per fix (a label pen, a centre point, the triangle's offsets). The per-fix coordinates are the same
   expressions, so the pixels and the drawn-point records the flight-plan layer reads (G59) are unchanged.
3. **A north-up turn repaints only ownship's square** (`29bfbf0d`). Without the ND the overlay key is the track, and
   only ownship's arrow reads it. The clock repaints the square the arrow and its radar halo can reach (and, while the
   perf chip is on, the box its numbers can fill at their widest); the rest of the screen keeps the frame it has.
   The ND, a panned view (the CTR countdown) and anything through `update()` still repaint the whole widget.
4. **Ownship's radar halo is built once per size** (`75aaa326`): a stroke and two boolean path operations every paint
   while the radar was on, for a shape that depends only on the arrow size.
5. **A pose a repaint already drew is not drawn again** (`c1517224`). After change 1, a third of the Pi's remaining
   layer redraws were second draws of one pose: an overlay repaint that landed after a half-pixel step redrew the
   layers there, then the next tick saw the step and asked for the same redraw. A partial repaint (change 3) now always
   draws from the image on screen; only a whole repaint redraws the layers.

Tried and not taken: caching the radar and METAR legend boxes as images. Their rounded rect is translucent, and a cached
image blended over the map differs by one level on 11-29 edge pixels (one image per primitive) or 340-593 (one image),
so it would change the look. Taking the per-layer costs further (airways, flight plan, the blits) means drawing
differently, which is out of scope.

## Results

### Pi 5: the step table (per-layer probe runs, two repeats each)

| Step | Map paint ms/s | ms a paint | Layer redraws/s | SVS /s |
|---|---|---|---|---|
| base: `dev` + the probe | 167.6-176.7 | 16.89-17.83 | 9.91-9.92 | 15.05-15.20 |
| 1. north-up turn reuses the layer image | 85.6-87.7 | 8.66-8.80 | 3.79-3.91 | 15.27-15.49 |
| 2. fixes layer allocations | 85.6-85.7 | 8.62-8.72 | 3.81-3.95 | 15.21-15.36 |
| 3. north-up turn repaints only ownship | 80.3-81.5 | 8.12-8.20 | 3.72-3.81 | 15.51-15.52 |
| 4. radar halo cached | 78.5-79.9 | 7.91-8.07 | 3.80-3.86 | 15.33-15.58 |
| 5. a pose already drawn is not drawn again | **62.1-63.0** | **6.29-6.34** | 2.56-2.59 | 15.39-15.56 |

The map still paints 9.9 times a second (its own clock); what changed is what a paint costs. Fix 1 has a third run
(`lay-fix1-c`) in the second batch, 87.7 ms/s, against 85.6-85.9 in the first: the two batches agree.

**What each step moved, per call** (`tables.md` has every section):

| Step | Where it shows | Before | After |
|---|---|---|---|
| 1 | layer redraws a second | 9.91 | 3.79-3.91 |
| 2 | the fixes layer, ms a redraw | 3.35-3.68 | 2.80-2.83 |
| 3 | the layer image blit on a reused frame, ms | 0.50-0.52 | 0.14-0.15 |
| 4 | the rest of the paint (ownship, status chip), ms | 0.81-0.83 | 0.65 |
| 5 | layer redraws a second | 3.72-3.81 | 2.56-2.59 |

- **Step 2 is real per redraw but small in the total** (about 2 ms/s at 3.8 redraws a second, inside the repeat spread of
  the total).
- **Step 3 saved the blit, not the legends.** The radar and METAR legends are outside the repainted square, but their
  cost barely moved (0.80 to 0.77 ms and 0.60 to 0.49 ms a paint): it is building their text and paths, which Qt does
  before it clips. They are now the largest cost a paint carries (12.5 ms/s together), with the perf chip (4.2 ms/s, a
  dev option this config has on).
- **After step 5 every layer redraw is a real one:** the diagnostic finds 339 in 135 s, every one a half-pixel position
  step or a layer publish, and 945 reuses.

### Pi 5: per layer, base and final

| Section | Base ms/s | Base calls/s | Final ms/s | Final calls/s |
|---|---|---|---|---|
| layer fixes | 34.8 | 9.91 | 7.1 | 2.58 |
| layer airways | 17.6 | 9.91 | 4.5 | 2.58 |
| layer flight_plan | 15.9 | 9.91 | 4.1 | 2.58 |
| layer airspace | 13.7 | 9.91 | 3.5 | 2.58 |
| image redraw (fill, blit) | 11.9 | 9.91 | 3.1 | 2.58 |
| layer roads | 11.5 | 9.91 | 2.9 | 2.58 |
| layer nexrad | 8.9 | 9.91 | 2.3 | 2.58 |
| rest of the paint (ownship, status chip, painter) | 8.7 | 9.91 | 6.3 | 9.90 |
| overlay nexrad (the radar legend) | 8.1 | 9.91 | 7.6 | 9.90 |
| layer terrain | 8.0 | 9.91 | 2.0 | 2.58 |
| layer range_rings | 7.9 | 9.91 | 2.0 | 2.58 |
| overlay flight_category (the METAR legend) | 6.0 | 9.91 | 4.9 | 9.90 |
| layer traffic | 5.0 | 9.91 | 1.9 | 2.58 |
| perf chip | 3.4 | 9.91 | 4.2 | 9.90 |
| layer airports | 3.7 | 9.91 | 0.9 | 2.58 |
| layer navaids | 3.1 | 9.91 | 0.8 | 2.58 |
| overlay traffic | 1.8 | 9.91 | 1.4 | 9.90 |
| overlay glide | 1.7 | 9.91 | 1.7 | 9.90 |
| image reuse (blit) | - | - | 1.0 | 7.33 |
| **Total** | **172.0** | | **62.4** | |

Rows under 0.5 ms/s in both (the rail, the layer panel, the pointer, glide and METAR layer paints) are in `tables.md`.
The perf chip grew 0.8 ms/s, most likely because it now measures its widest possible box each paint (step 3); not
isolated.

### Pi 5: FRAME1's row 2, before and after

Plain `DDB_ATTRIB=1` runs, FRAME1's row 2 as FRAME1 measured it (the map's paint with everything nested in it):

| Tree | Row 2, ms/s | ms a paint | Share of GUI busy | SVS /s | GUI busy ms/s |
|---|---|---|---|---|---|
| base | 160.6-165.5 | 16.15-16.68 | 16.4-16.9% | 15.09-15.27 | 979-981 |
| fix 1 | 88.2-94.5 | 8.90-9.52 | 9.0-9.7% | 15.02-15.17 | 978-979 |
| final | **60.7-60.9** | **6.14-6.16** | **6.2%** | 15.50-15.54 | 978-979 |

FRAME1 read 156.5 ms/s (16.0%) for this row on 2026-12-28; base here reads 160.6-165.5 on today's `dev`.

- **The map's row fell by 100 ms/s; the SVS rate rose by about 0.3 frames/s.** The GUI thread stays busy about 980 ms of
  every second. The time the map gave back went to the rest of the frame: on the Pi the frame is bound by Qt's
  `glFinish` wait in the window flush and the GPU behind it (FRAME1 rows 1 and 5), so a faster map paint does not by
  itself buy SVS frames. That is FRAME1's GLFIN1 and the GPU's own frame time, not this item.

### Beelink: the same steps, a north-up map with the ND

The Beelink's gateway holds `MAPNDMODE` 1 (the Pi's holds 0), and the FRAME1 config binds the map's ND mode to it, so
the Beelink measures the same map **with the ND on**, north up (`MAPORIENT` 1 on both). That is a second case, not a
repeat: step 3 does not apply with the ND (its rose and TRK box read the track), and the ND itself costs 2.3 ms on every
paint. Its gateway also has a flight plan active and network traffic, radar and METAR, which the Pi's does not.

| Step | Runs | Map paint ms/s | ms a paint | Layer redraws/s |
|---|---|---|---|---|
| base | 3 | 126.0-132.2 | 12.60-13.22 | 10.00 |
| 1. north-up turn reuses the layer image | 2 | 104.9-105.5 | 10.50-10.57 | 7.38-7.47 |
| 2. fixes layer allocations | 2 | 99.1-101.0 | 9.91-10.10 | 7.37-7.38 |
| 3. north-up turn repaints only ownship | 3 | 102.3-104.5 | 10.23-10.45 | 7.07-7.52 |
| 4. radar halo cached | 3 | 99.9-104.4 | 10.00-10.46 | 7.24-7.48 |
| 5. a pose already drawn is not drawn again | 3 | **92.9-98.4** | **9.29-9.84** | 6.25-6.37 |

- **Per call, the same moves as on the Pi:** the fixes layer 3.33-3.37 to 2.53-2.62 ms a redraw (step 2), the paint's rest
  0.63-0.66 to 0.48-0.50 ms (step 4). Step 3 changes nothing here, as it should with the ND on.
- **Base read 132.2 in its third run, an hour after 126.0-126.6.** The bench drifted up about 5% over the batch; each
  step's repeats span both batches.
- **Two runs are left out of the tables** (kept in `raw-beelink.tgz`): `MAPNDMODE` read 0 on the gateway during
  `lay-fix4-b` and `lay-final-b` (no ND drawn, 70.3 and 64.7 ms/s), from another writer (fix-gateway was not restarted).
  Both steps were rerun twice with the keys logged before and after every run (`-c`, `-d`), all reading 1.
- **Why the Beelink keeps more redraws:** after step 5, 426 of its 761 redraws in 135 s were asked for by the
  flight-plan layer alone (707 frame requests, 5.2 a second, `why_patch.py`): its drawn engine outputs change on the
  Beelink's active plan as the feed's aircraft circles. Whether each one moves a pixel was not checked; it is the next
  thing to look at on this bench.
- **The traffic layer rose** (2.9 to 4.5 ms/s): it draws the gateway's live network traffic, whose count varies through
  the hour, and no step touches it.

## Captures: identical before and after

`mapbench.py --grab` on each bench, base (`6446933c`) against the branch, the same map on the bench's packs and
fonts; `compare_grabs.py` compares decoded pixels. Every capture records the revision and the map module that drew it.

| Bench | Frames | Pixels | Layer image through the turn (`hold`), base / branch |
|---|---|---|---|
| Pi 5 | 5 fresh (t = 0, 5, 12.5, 20, 40 s) + 5 in one widget through a turn | **all 10 identical** (same PNG bytes) | base redraws every frame (7 to 11), branch reuses it (5 throughout) |
| Beelink | the same 10 | **all 10 identical** (same PNG bytes) | base redraws every frame (9 to 13), branch reuses it (6 throughout) |

- `cap-pi5/compare.md` and `cap-beelink/compare.md` have every frame's sha256, and `*.grabs.json` the revisions and
  modules that drew them. The two PNGs in `cap-pi5/` are the `hold` frame at t = 4 s from each tree: a turn in place,
  where base redrew the layers and the branch drew them from the cached image.
- **The frames of a run differ from each other** (the turn moves ownship), so "identical" is not two blank captures.
- A sandbox run (DejaVu fonts, a regional copy of the packs) gave the same: 10 of 10 identical.

## Method

- **Per-layer split** (`DDB_MAP_LAYERS=1`, new in `tools/dual_display_bench.py`, with `DDB_ATTRIB=1`): every layer's
  paint and overlay, the ND, the rail, the layer panel, the pointer, the perf chip and the layer image's fill and blit
  are named sections inside `paint: MovingMap`, with FRAME1's exclusive wall and CPU accounting. What is left in the
  paint key is ownship, the status chip and the painter's own setup. The sections and the rest sum to the map's paint.
- **FRAME1's row 2** comes from plain `DDB_ATTRIB=1` runs, as FRAME1 measured it, so the split's overhead is not in it.
- **What forced each redraw:** `why_patch.py` (a `DDB_PATCH`) counts the callers of `update()` and `request_frame()` and,
  per layer redraw, which element of the image key changed. Diagnostic runs only; not timed.
- **Runs:** FRAME1's method on each bench (`pi.sh`, `bl.sh`): 30 s warm-up, 90 s measured, the full 20 Hz feed, the
  DSP3j configs FRAME1 used, one tree per run, two repeats interleaved. Each tree is the branch at one commit; `base`
  is `dev` (`cc9c658a`) plus the probe only. DSP3j's scratch copy of the configs is gone from the Beelink, so `bl.sh`
  builds them from the committed base tree, as FRAME2's runner does (`docs/perf/dsp3j/build_config.py`). Both runners
  log the gateway's map control keys before and after each run (added after the Beelink's first batch).
- **Captures** (`mapbench.py --grab`, under the same bench lock, offscreen): the same map widget, size, layers and packs
  on the bench's own data and fonts, the feed written into an in-memory FIX database. `fresh` renders each time in a new
  widget; `hold` is one widget repainted through a turn at a fixed position, so every frame after the first reuses the
  layer image on the branch and redraws it on base. Each capture records the revision and module that drew it.
  `compare_grabs.py` compares decoded pixels. The perf chip is off in a capture: it prints timings.
- **Microbench** (`mapbench.py`): the same map offscreen on the feed through the real frame clock, for iterating
  without a bench; `MB_CPU=1` times GUI-thread CPU on a noisy box. Not used for any number here.

## What this does not cover

- **The feed turns all the time.** FRAME1's feed turns 10 deg/s, so on a north-up map step 1 applies to every tick. In
  straight flight north up the image was already reused between half-pixel steps, and only steps 2, 4 and 5 apply; the
  map's cost there was not measured.
- **Track up, a turn still redraws every layer**, as it must (the layers turn). Steps 2, 4 and 5 apply there; steps 1
  and 3 do not. Not measured track up.
- **The ND** was measured on the Beelink only, north up; step 3 does not apply with it.
- **The two-display case** (FRAME1: two maps, 404 ms/s) was not re-measured. The second display's map is the same
  block, north up, so the same paths apply.
- **The radar and METAR legends are now the largest per-paint cost** (12.5 ms/s on the Pi). Caching them changes edge
  pixels (above); making them cheaper means drawing them differently.
- **The SVS rate on the Pi barely moved** (about +0.3 frames/s): the frame is bound elsewhere (FRAME1 rows 1 and 5).
- **The captures are offscreen renders** of the same widget on each bench's packs and fonts, not photographs of the
  glass. Their FIX database is the feed alone (no flight plan, traffic or glide data); the radar and METAR layers ask the
  bench's gateway, and both answered the same way for base and branch.
