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

RESULTS_PLACEHOLDER

## Captures: identical before and after

CAPTURES_PLACEHOLDER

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
  is `dev` (`cc9c658a`) plus the probe only.
- **Captures** (`mapbench.py --grab`, under the same bench lock, offscreen): the same map widget, size, layers and packs
  on the bench's own data and fonts, the feed written into an in-memory FIX database. `fresh` renders each time in a new
  widget; `hold` is one widget repainted through a turn at a fixed position, so every frame after the first reuses the
  layer image on the branch and redraws it on base. Each capture records the revision and module that drew it.
  `compare_grabs.py` compares decoded pixels. The perf chip is off in a capture: it prints timings.
- **Microbench** (`mapbench.py`): the same map offscreen on the feed through the real frame clock, for iterating
  without a bench; `MB_CPU=1` times GUI-thread CPU on a noisy box. Not used for any number here.

## What this does not cover

COVERAGE_PLACEHOLDER
