# GLPASS1: drawing the gauges in the AI's own GL pass does not pay on the Pi 5

Backlog item GLPASS1, [pyEfis#1141](https://github.com/billmallard/pyEfis/issues/1141), board AER-9469, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-30 with FRAME1's harness
(`tools/dual_display_bench.py`) and COMPOSE1's compose timer (`docs/perf/compose1/comptime.py`), on `dev` at
`d8668f03` (GLFIN1 merged) plus this directory only (bench clones at `65d0603c`). Every number below is in
`analysis-pi5.md`, `analysis-beelink.md`, `compare-pi5.md` and `compare-beelink.md`, which `analyze.py` and
`compare.py` build from `raw-pi5.tgz` and `raw-beelink.tgz`.

## The answer

**Leave it.** Moving the gauges over the AI into its GL pass removes the "AI rectangle only" uploads, as intended.
It cannot remove the 60% of composes in which the moving map or flight-plan page repaints too, because Qt then
adds the AI's rectangle to the upload anyway. What the move saves in the compose, the gauges spend again in the GL
pass.

| Pi 5, one 1920x1200 display | dev | `gl` (QPainter on the GL widget) | `img` (one image per gauge) |
|---|---|---|---|
| SVS /s, plain runs | **21.0, 21.2** | **19.1, 19.1** (-9%) | **21.1, 21.2** (same) |
| Compose + swap, ms/s (CPU ms/s) | 184.6 (123.7) | 85.6 (78.4) | 163.6 (82.9) |
| Window flush outside paint and compose, ms/s | 144.5 | 97.6 | 93.2 |
| Gauges' own paints, ms/s | 278.6 | 363.5 | 237.5 |
| AI paint, ms/s (in `gl`/`img` it holds the gauge draws) | 78.5 | 132.3 | 165.8 |
| **Compose + gauges + Screen + AI, ms/s** | **542.8** | **582.1** | **567.5** |
| GUI thread busy / CPU, ms/s | 975 / 848 | 970 / 891 | 969 / 831 |
| **Busy ms per SVS frame** | **45.9** | **51.2** | **46.4** |

| Beelink, one 1920x1200 display | dev | `gl` | `img` |
|---|---|---|---|
| SVS /s, plain runs (the AI's 30/s clock) | 30.3, 30.3 | 30.2, 30.2 | 30.3, 30.3 |
| Compose + swap, ms/s (ms a compose) | 75.8 (2.50) | 41.8 (1.39) | 47.0 (1.55) |
| Gauges' paints + AI paint, ms/s | 294.7 | 405.9 | 333.3 |
| GUI thread busy, plain runs | 0.76, 0.77 | 0.79, 0.79 | 0.74, 0.75 |
| **Busy ms per SVS frame** | **25.5** | **26.8** (worse) | **24.9** |

- **The Pi's compose row halves in `gl` (184.6 to 85.6 ms/s), but the whole frame gets 12% dearer (45.9 to 51.2
  ms) and SVS/s falls 9%.** Qt's GL paint engine draws the tapes, HSI and readouts more slowly than its raster
  engine does: the gauges' rows rise by 85 ms/s and the AI's by 54.
- **`img` is a wash on the Pi (46.4 against 45.9 ms per frame, SVS/s equal).** Painting each gauge into its own
  image is cheaper than dev's raster paint (237.5 against 278.6 ms/s). Uploading the changed images as textures adds
  87 ms/s to the AI's paint. That cancels the 41 ms/s of compose CPU and the 51 ms/s of flush it saves.
- **The Beelink meets "no worse" in `img` (24.9 against 25.5 ms per frame) and misses it in `gl` (26.8).** Its SVS
  rate is held at 30/s by the AI's frame clock in every variant.
- **Where `gl`'s extra time goes was not split further.** It shows up in the gauges' own paint rows (HSI 107.7 to
  140.9 ms/s, trend tape 30.6 to 58.3) and in the AI's row. No driver-message (`V3D_DEBUG=perf`) or gdb run was made,
  so whether glyph-cache refills (AIGLYPH1) are part of it is not known. It is not needed for the answer: `img`,
  which draws all text with the raster engine, also does not win.

## Why the box stays: the map and the flight-plan page

COMPOSE1's per-compose timer, 60 s each run, every compose's uploaded box (`analysis-pi5.md`):

| Box | dev composes (CPU ms each) | `gl` | `img` |
|---|---|---|---|
| AI rectangle + right column (2.29 Mpx) | 772 (5.86) | 786 (5.77) | 776 (5.98) |
| AI rectangle only (1.50 Mpx) | **496** (5.43) | **0** | **0** |
| None: no upload, no copy | 23 (0.40) | **367** (0.53) | **503** (0.48) |

- **The prototype does what it set out to do.** Every "AI rectangle only" compose becomes a compose with no upload
  and no whole-window copy, at 0.5 ms instead of 5.4.
- **60% of composes are untouched.** Qt 6.8.2's `QWidgetRepaintManager::paintAndFlush`
  (`src/widgets/kernel/qwidgetrepaintmanager.cpp`) adds every dirty render-to-texture widget's full geometry to the
  repaint whenever anything else in the window is dirty. The moving map (its own 10 Hz clock) and the flight-plan
  tab page are raster widgets beside the AI. When either repaints in the AI's flush, the AI's 1248x1200 rectangle
  goes back into the box. The Beelink shows the same split (`analysis-beelink.md`: 862 / 855 / 98 in dev; 826 / 0 / 986 in `gl`).
- **What it would take to reach the 92%:** the right column off the raster path too. Even then the ceiling on the
  Pi is about 71 ms/s of compose CPU (776 composes from 5.98 to 0.48 ms in `img`'s run), 3.4 ms of a 46.4 ms frame:
  **about 7%, roughly 21.1 to 22.8 SVS/s.** That assumes the gauges cost what they cost in `img`, and it needs the
  map and flight-plan page drawn in GL. Drawing the map in GL is MAPGL1's question (AER-9468), and the moving map's own
  drawing is outside this item.

## Is the picture the same?

Twelve grabs of the live main window per variant on each bench, 5 s apart, on a parked feed (attitude and position
held; air data and engine still moving). Pi: `grim` of HDMI-A-2 under labwc (RGB565, so 8-level steps). Beelink:
the X server's copy of the main window's screen, taken in-process. Only the AI's rectangle (0,0 1248x1200) is
compared, the only area the prototype changes. A pixel counts only where neither run's own 12 grabs move.
The right column is left out: its live radar and traffic differ between any two runs, and the prototype does not draw it.

| Bench | Variant | Compared px | Differing | > 8 levels | > 32 levels | Largest |
|---|---|---|---|---|---|---|
| Pi 5 | `img` | 1,469,293 | 316 | 33 | 0 | 16 (two RGB565 steps) |
| Pi 5 | `gl` | 1,465,716 | 9,810 | 6,141 | 2,509 | 255 |
| Beelink | `img` | 1,451,241 | 820 | 0 | 0 | 3 |
| Beelink | `gl` | 1,449,924 | 17,849 | 10,173 | 5,671 | 255 |

**Every difference listed** (box, size, largest difference, crop) is in `compare-pi5.md` and
`compare-beelink.md`; the crops (dev above, variant below, 4x nearest-neighbour) are in `docs/images/aer-9469/`.

- **`img` matches dev.** On the Beelink no pixel moves by more than 3 of 255. On the Pi the largest is one or two RGB565
  quantisation steps, along the altimeter and airspeed readout edges.
- **`gl` differs only at the edges of text and thin strokes.** The HSI card's numerals and ticks, the readouts'
  digits and borders, the tape numerals and the selected-altitude and selected-airspeed boxes. Each is a one-pixel
  shift of an antialiased edge or a slightly heavier stroke: Qt's GL engine rasterises glyphs and lines differently
  from its raster engine, under the AI's 2x multisampling. A value that dev drew in one pixel column lands one
  column over, which is why a few edge pixels read 255. At 1x the crops cannot be told apart by eye
  (`pi5-gl-00.png` HSI, `pi5-gl-01.png` altimeter readout, `pi5-gl-02.png` trend tape). No colour, symbol, value
  or position changes.
- **No Design verdict was taken.** The recommendation builds neither mode, and the one mode a later build would
  start from (`img`) draws the same pixels as dev. If `gl` were ever proposed, its edge rendering is the thing for
  Design to judge.

## What a real build would touch

From reading the code (the prototype changes none of it):

- **The screen builder.** Every instrument is a flat sibling of the AI under one `Screen` widget, stacked in YAML
  order (`screenbuilder.py:278-301`), placed by grid geometry (`screenbuilder_layout.py`). Nothing records that one
  instrument sits over another, so a build needs a pass after `grid_layout()` that hands an AI the widgets over it,
  re-run on resize.
- **Updates Qt makes from C++.** The prototype forwards each gauge's Python `update()`/`repaint()` to the AI. It
  also had to quiet `QGraphicsView` transform and scroll calls, because the HSI rotates its view every frame and Qt
  then marks the viewport dirty in C++. Before that fix the HSI's viewport alone kept the AI's rectangle in every
  upload. One path is still open: `AltSelBox` connects a binding straight to Qt's `update` slot (`altsel.py:146`).
  A build needs an interception point in the instruments (a shared base class), not per-widget patching.
- **Touch and encoder focus need nothing.** The gauges stay visible widgets, and hit tests use their geometry
  (`screenbuilder_encoder.py:474-488`). The focus ring is drawn by each instrument in its own paint
  (`edit_focus.draw_edit_marks`), so it would arrive with the AI's next frame rather than at once.
- **The map and flight-plan page** decide the gain (above).
- **Window-wide overlays** (startup banner, link-monitor cue, CAS, system menu) are children of the main window,
  not siblings of the AI, and the prototype does not cover them.
- **A second display.** The six-pack has no widget over its AI (`screens/sixpack.yaml` in DSP3j's config), so
  nothing changes there.
- **A parked aircraft would repaint the terrain for a blinking gauge.** In the GL pass every gauge update is an AI
  repaint, the SVS draw included. On the 20 Hz feed the AI repaints every frame anyway, so this costs nothing in the
  numbers above. On a still bus it would.

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, PyQt 6.9.0, Mesa 25.0.7 (V3D 7.1). **Beelink** N150, X11 (transient X on `:0`,
  HDMI-2 forced on at 1920x1200), Mesa iris. DSP3j's `main-1920x1200` config, the 36-key feed at 20 Hz, 30 s
  warm-up, 90 s measured, labels interleaved (`pi.sh`, `bl.sh`).
- **One tree per bench.** `dev` is that tree with no patch. `gl` and `img` add `DDB_PATCH=glpass.py`. The prototype is a
  throwaway patch for the harness and changes nothing in the instruments. `1win-off-r1` loads the patch with nothing
  changed: 21.5 SVS/s against dev's 21.0-21.2, so the patch costs nothing.
- **Rates** from plain runs (two repeats). **Rows** from FRAME1's attributed runs (`DDB_ATTRIB=1`, two repeats, mean).
  In `gl` and `img` the gauges' paints run nested inside the AI's paint and are charged to the gauges. The probe
  also counts each raster paint the patch swallows (about 13/s, one per map compose), which is why the gauges' paint
  counts read higher than the AI's.
- **What the prototype does:** at the end of `AI.paintEvent`, each widget stacked above the AI and overlapping it
  (altimeter, airspeed and trend tapes, HSI, the oil-pressure dial, with their children) is drawn with
  `QWidget.render` onto the AI's viewport (`gl`), or into its own `QImage` when it asked for an update and then
  drawn as an image (`img`). Its `update()`/`repaint()` and its views' transform and scroll calls are forwarded to the
  AI's viewport. A raster paint Qt still starts on it is swallowed by an event filter, and the store's region under
  it was already cleared. Qt's painting log (`QT_LOGGING_RULES=qt.widgets.painting.info=true`, sandbox) then lists
  only the moving map as dirty.
- **The Pi ran hot.** All three variants hit the soft temperature limit (81-83 C mean, throttled in 13-92% of
  measured seconds), as FRAME1's and GLFIN1's runs did. Mean CPU clock per run is in `pi5-clock.txt`: 2271-2387 MHz.
  The dev runs sat at the low end (attributed: 2290-2296 MHz against 2359-2383 for `gl` and `img`). That favours the
  prototype by up to 3.5%, and it still does not win.

## Reproduce

```sh
# Pi 5: D holds pyEfis/ (this branch). Takes the bench lock, restores the bench.
sh pyEfis/docs/perf/glpass1/pi.sh            # or a label regex
# Beelink: waits for an idle sim bench and no hold, builds its own X holder and config, restores the kiosk.
sh pyEfis/docs/perf/glpass1/bl.sh
python3 docs/perf/glpass1/analyze.py <runs dir> > analysis-<bench>.md
python3 docs/perf/glpass1/compare.py <runs dir> <pi5|beelink> docs/images/aer-9469 > compare-<bench>.md
```

`raw-pi5.tgz` and `raw-beelink.tgz` hold `runs/` (every run directory, grabs left out) and the runner logs.
`docs/images/aer-9469/` holds every crop `compare.py` wrote and the first live grab of each variant per bench.

## Benches: every change, and the restore

- **Pi 5, 2026-12-30, 12:23-13:09 CST, under `/tmp/pyefis-bench.lock`.** `~/.bench-session` was written, `pyefis.service`
  stopped and one labwc window rule (`DDB-MAIN`) added. At the end the rule was removed, `pyefis.service` and labwc were
  active with 0 restarts, and `~/.bench-session` was removed. The live checkout and config were not touched.
- **Beelink, 2026-12-30, 19:52-20:36 UTC, under the lock, with the sim bench idle throughout** (no idle warning in
  `bl.log`). The kiosk was stopped, a transient X ran on `:0` and HDMI-2 was forced on. `bl-down.sh` restored it:
  HDMI-2 back to `detect`, `pyefis.service` active with 0 restarts, `~/.bench-session` removed. The live checkout was
  `d8668f03` before and after.

## Not asked again unless

- **The right column leaves the raster path** (the map in GL, MAPGL1, and the flight-plan page with it). Then the
  remaining 60% of composes can skip their upload, worth about 7% of a Pi frame with `img`-style gauges (above).
- **Qt's GL paint engine gets much faster on V3D**, so that `gl` draws the gauges as cheaply as the raster engine.
- **MESATILE1 lands.** A faster tiling upload shrinks both what this saves and what `img` spends, so re-measure
  `img` then.
