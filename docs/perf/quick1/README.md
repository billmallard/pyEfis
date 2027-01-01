# QUICK1: the second display's HSI and airspeed dial as a Qt Quick window

Backlog item QUICK1, [pyEfis#1180](https://github.com/billmallard/pyEfis/issues/1180), board AER-9542, epic
[pyEfis#1179](https://github.com/billmallard/pyEfis/issues/1179). RENDER1's first move
(`docs/perf/render1/README.md`). Measured 2026-12-31 on both benches, under the bench lock, every bench restored.
Spike code: `tools/quick1/` (nothing in `src/` changed). How it is built: `design.md`. The go/no-go line, committed
before the Pi's runs: `criteria.md`. Every number: `tables.md`, built by `make_tables.py` from `raw-pi5.tgz` and
`raw-beelink.tgz`.

## The answer

**GO for QUICK2, with one shortfall that is Bill's call: the Pi's GPU.**

On the Pi 5, the target, with the main 1920x1200 EFIS and a 1920x1080 second display, FRAME1's feed and method:

| Pi 5, second window | SVS /s | Second window's instruments /s | Second window's GUI-thread time | V3D render engine busy (pyEfis + compositor) |
|---|---|---|---|---|
| Today: the six-pack, widgets | 13.7-13.8 | 13.7 | 319 ms/s | 64% + 5% |
| Control: the HSI and airspeed dial only, widgets | 18.0 | 17.3-17.4 | 155 ms/s (9.3 ms an update) | 81% + 6% |
| **QUICK1: the HSI and airspeed dial, Qt Quick** | **20.2-20.3** | **17.5-17.6** | **17 ms/s (1.0 ms an update)** | **97-98% + 0%** |

Two repeats each, interleaved; the GUI-thread time is from one attribution run each. The main window's own paints
are the same in every row.

Against the line in `criteria.md`:

1. **The window's GUI-thread cost falls to a third or less: met.** 17.2 ms/s against 154.6 for the same two
   instruments as widgets, 11%. The Beelink: 14.6 against 138.1, 11%.
2. **No frame rate gets worse: met.** SVS 20.2-20.3 against 18.0 (+12%); the moved instruments 17.5-17.6 against
   17.3-17.4, over the 15 floor.
3. **The GPU does not take back the gain: not met, by 0.5 to 6.5 points.** The V3D's render engine rose from
   81% (pyEfis) plus 6% (labwc compositing the raster window) to 97-98% plus 0%: 10.5 points on the whole GPU,
   16.5 on pyEfis alone, against a line of 10. **Per SVS frame the GPU cost did not change** (87 / 18.0 = 4.8
   points a frame; 98 / 20.25 = 4.8). The rise is the 12% more SVS frames, not the Qt Quick window. The V3D is now
   saturated: the next gain on two displays needs the synthetic vision scene's GPU cost down (#872, GPUSPLIT1), as
   RENDER1 said for one display.
4. **Design finds no difference that changes what the pilot reads: met** (AER-9570, on the PR). One difference
   lowers contrast and is owed before a move: the rose's ticks read about 20% dimmer under Qt Quick (below).

Architecture passed the spike (AER-9571), accepted the drain-point deviation and has no objection to the GPU
shortfall going to Bill. The rule in `criteria.md`: if only 1 or 3 falls short, the call is Bill's. Recommendation: go. The GPU shortfall is
the scene's cost per frame, which Qt Quick did not change, and the GUI thread gave back 137 of 155 ms a second.

**What this means for a whole Qt Quick six-pack.** The other four instruments cost the widget window about 165 ms/s
(319 less 155). In Qt Quick the two moved instruments cost 1.0 ms an update together, 0.6 of it the HSI's view. On
the Pi the GPU caps the SVS at about 20.5 a second (100% / 4.8) whatever the second window costs, so a whole Qt
Quick six-pack would reach about that rate, against 13.7 today. That is a projection from measured rows, not a
measurement.

## The Beelink

| Beelink, second window | SVS /s | Instruments /s | Second window's GUI-thread time | GPU (pyEfis) |
|---|---|---|---|---|
| Today: the six-pack, widgets | 21.8-22.0 | 17.9-18.2 (altimeter) | 272 ms/s | 39% |
| Control: HSI and airspeed dial, widgets | 28.6-28.8 | 19.0-19.2 | 138 ms/s | 40-41% |
| QUICK1: HSI and airspeed dial, Qt Quick | 30.0-30.1 (the SVS clock's cap) | 18.0-18.4 | 15 ms/s | 36% |

- **On the Beelink the stack is not the limit:** dropping four instruments already takes the SVS from 22 to 28.7,
  and the SVS clock caps it at 30.
- **The moved instruments update about 1 a second less often in Qt Quick than as widgets here** (18.0-18.4
  against 19.0-19.2). On the Pi they are level. The cause, measured: a feed tick waits for the Qt Quick window's
  frame, median 24-25 ms and p95 about 58 ms from the FIX message to the drain (the median of each 10 s record's
  p95), so at a 20 Hz feed the slowest ticks merge into the next frame. The widget window repaints straight after
  the attitude indicator's 30 Hz drain. On the Pi the main window's clock runs at 18-20 a second, so the widget
  window loses as many ticks as the Qt Quick one. On the Pi, 24 of the median 31 ms is the wake waiting in the GUI
  thread's queue. `polish()` must run on the GUI thread, so the wait cannot move to another thread; QUICK2's first
  test is posting the wake at high event priority (Architecture, AER-9571).

## What was built, briefly

Full description and the reasons: `design.md`.

- **The controllers are today's classes, unchanged.** The six-pack screen is built from the YAML by the screen builder
  as today; its `HSI` and `Airspeed` instances keep their FIX bindings, options and every rule about what to show. The
  screen is laid out once off screen, then hidden. A view reads one controller and sets its QML item's changed
  properties.
- **Six rules had to be repeated in the views**, because the controllers keep them inline in their paint methods
  (marked `SPLIT:` in `tools/quick1/views.py`). The migration owes each controller those extractions.
- **FIX values drain in the window's own frame, in Qt Quick's polish pass, right before sync, on the GUI thread.**
  Not `beforeSynchronizing`, which the item named: Qt emits it on the render thread, and a drain there would run
  every FIX slot (Python) on the render thread. Not FIXCOAL1's fallback timer.
- **Two drain points were tried and dropped.** `afterAnimating` comes after the polish pass in Qt 6.8's threaded
  loop: every data frame brought a second frame (Pi: 24.4 frames started a second for 17.8 requested), and its
  window cost the Pi's GUI thread 32.6 ms/s against 17.2. A QML `FrameAnimation` tick doubled the frames and the
  instruments fell to 13-15 updates a second (Beelink).
- **Two faults the spike found in itself, fixed before the final runs:** quality flags reach a controller past the
  coalescer, so on a quiet bus a failed key never brought the window a frame (the views now wake on flags, aux data
  and non-float values; `tests/tools/test_quick1.py`); and Qt Quick's text came out with subpixel colour fringes on
  the Pi, where the widgets draw greyscale (now `QSG_DISTANCEFIELD_ANTIALIASING=gray`).

## Captures against dev

Each pinned FIX state is built once, with the six-pack's own YAML entries through the real screen builder and the
in-memory FIX database; dev's widgets and the Qt Quick view are grabbed from the same controllers in the same state
(`tools/quick1/capture.py`). The Qt Quick picture is the bench's own GPU: the Pi 5's V3D (GL ES, Qt 6.8.2), the
Beelink's Intel (GL, Qt 6.8.1). Sheets and the commands: `docs/images/aer-9542/`.

![Pi 5: the HSI in five states, dev's widgets, the Qt Quick view, and the pixels that differ (red), 1:1](https://raw.githubusercontent.com/billmallard/pyEfis/319f30c6a81c29a2426150b4c649df38865a16ef/docs/images/aer-9542/pi5/hsi.png)

![Pi 5: the HSI's readout panel, dev above Qt Quick, 4x nearest-neighbour](https://raw.githubusercontent.com/billmallard/pyEfis/319f30c6a81c29a2426150b4c649df38865a16ef/docs/images/aer-9542/pi5/hsi-readout-zoom.png)

Share of pixels off by more than 24/255, inside each instrument's rectangle:

| State | Pi 5 HSI, greyscale text | Pi 5 HSI, Qt's subpixel default | Pi 5 airspeed dial | Beelink HSI | Beelink airspeed dial |
|---|---|---|---|---|---|
| cruise-gps | 2.63% | 4.05% | 0.10% | 4.22% | 1.58% |
| turn-vloc-gs | 3.11% | 4.27% | 0.11% | 4.41% | 1.58% |
| turn-capped | 3.30% | 4.90% | 0.07% | 4.89% | 1.56% |
| failed | 2.49% | 3.18% | 0.14% | 3.28% | 1.65% |
| suspect | 2.04% | 2.51% | 0.10% | 2.64% | 1.25% |

**Every difference, as far as the images show (not traced in Qt's code):**

1. **Text.** Qt Quick's distance-field glyphs against the raster engine's: edges differ by a pixel, strokes about
   as thick. With Qt's default the Pi drew Qt Quick's text with subpixel colour fringes
   (`pi5/hsi-readout-zoom-subpixel.png`); the spike sets greyscale, which is what the Pi's widgets draw. The
   Beelink's widgets draw subpixel text themselves (its X11 font settings), so there greyscale Qt Quick text is a
   difference of its own, and the airspeed face, baked into an image, is greyscale too (its 1.6%).
2. **The rose's ticks.** Both draw the controller's same 2x bake. dev turns it by the heading rounded to 0.5 degree
   (the #126 cache) with bilinear filtering; Qt Quick turns it by the exact heading and samples it with mipmaps. Tick
   edges differ in every state, and in `turn-capped` (heading 3.2) dev's card sits 0.2 degree off the heading.
   **Design measured more than edges** (AER-9570): in a band at the ticks' radius the mean brightness is the same,
   but the tick cores drop from about 250/255 to 190-215 (p90) and the pixels above 200 fall by 55-75%, in all five
   states on both benches. The scale reads grey beside dev's white. Likely cause, not traced: the mipmapped
   minification of the 2x bake. Owed before a move: sample the bake without mipmaps or bake at 1x, and show the
   tick cores back near 250.
3. **Shape edges.** The heading bug, track diamond, course pointer, TO/FROM, GS diamond, turn-rate arc and the
   airspeed needle are Qt Quick shapes (curve renderer); their antialiased edges differ by a pixel.
4. **The deviation and GS dots** are rounded rectangles, not QPainter ellipses: the same size, edges a pixel apart.
5. **Nothing is missing or added** in any of the five states, failure flags and the suspect (amber) look included.
   What the views do not draw at all is off in the six-pack's config (`design.md`, "What the views do not draw").

## Design's verdict (AER-9570, on PR #1200)

No difference in the five states changes a value the pilot reads. Per difference:

1. Text: no reading change. Keep greyscale, on the Pi and on the Beelink too; subpixel fringes put a colour cue on
   white digits.
2. The rose's ticks: a real loss of contrast on the scale the pilot reads heading against (figures above). Fix it
   before any move off the spike; it does not stop the spike.
3. Shape edges, 4. the dots: no reading change.
5. Nothing missing or added, checked row by row; the failed and suspect looks and the at-rest edit icons match.

## Architecture's review (AER-9571, on PR #1200)

**Pass.** The diff touches no `src/` file, FIX key or writer; each registry name keeps one controller class, built by
the real screen builder. The go/no-go line predates the Pi data. **The drain-point deviation is accepted:** the
RENDER1 requirement named `beforeSynchronizing`, which is render-thread; what it was for is a frame-synced drain on
the GUI thread before sync, which `updatePolish` gives. The stale docstrings it flagged were fixed before this left
draft.

## Owed before a move (QUICK2 and the migration rows)

From the two reviews; none gates this spike:

- **The rose's tick sampling** (Design): no mipmaps, or a 1x bake; tick cores back near 250.
- **Seven extractions, not six** (Architecture QK-1): the airspeed face is a 66-line port of its paint; each
  controller should bake its own static art, as the HSI's rose already is. A view never ports a paint.
- **One named view-state surface per controller** (QK-2): the spike's views read 38 private attributes; the widget
  paint and the view should both read one surface, landed with the extractions.
- **Two frame clocks drain one coalescer** (QK-3): decide N clocks over one pending set or a set per window before a
  second Qt Quick window exists.
- **Wakes** (QK-4): wake only on the controllers' own keys, through their binding lists or a public pyAvTools
  iterator (a cross-repo item), not the database's private item map; try a high-priority wake.

## The runtime and the dependency change

- **Pi 5:** pyEfis's own Debian trixie runtime, PyQt 6.9 / Qt 6.8.2. Qt Quick needs Debian packages that are not
  installed there: `python3-pyqt6.qtquick`, `python3-pyqt6.qtqml`, `qml6-module-qtquick`, `qml6-module-qtqml`,
  `qml6-module-qtqml-workerscript`, `qml6-module-qtquick-shapes`, `libqt6quickshapes6` (all 6.9.0-2 or
  6.8.2+dfsg-7, trixie main). For these runs they were unpacked, not installed, under `/data/bench-scratch/aer9542`
  and put first on the paths (`tools/quick1/pi.sh`); every Pi run, widgets included, used the same environment.
  The Pi's system was not changed.
- **Beelink:** the bench venv's PyPI PyQt 6.8.0 / Qt 6.8.1, which carries Qt Quick.
- **The change a move makes:** those packages in the image, QML files as package data, and a row in makerplane-data
  `docs/LICENSE-AUDIT.md` (Qt Quick and Shapes LGPL-3.0, PyQt6 GPL-3.0 as today). Bill's call.

## Not covered

- **No soak.** Each run is 90 s measured after 30 s of warm-up.
- **No stall injection, no lost GPU context.** QUICK4 owns the frame monitor under Qt Quick.
- **Touch and knob editing of the HSI's readouts** (QUICK2): the views draw the at-rest edit icons, not the focus
  ring, and do not take touches.
- **The other four six-pack instruments** were not moved; their controllers ran hidden in every configuration, so
  their FIX work is counted alike.
- **The V3D split per job** (GPUSPLIT1's tracer) was not run; the GPU figures are fdinfo's render engine, per
  process, as FRAME1 and RENDER1 report it.
- **The Pi ran warm:** 79-80 C, with throttle flags in 8-35% of samples in every configuration alike. The runs were
  interleaved and each started under 70 C.

## Reproduce

```sh
# Pi 5: a clone of this branch at /data/bench-scratch/aer9542/pyEfis, Debian's Qt Quick packages unpacked
#   (design.md, "The runtime"), the PyQt6 overlay at $D/py; then, under the bench lock:
setsid nohup sh tools/quick1/pi.sh > pi.log 2>&1 < /dev/null &
setsid nohup sh tools/quick1/cap-pi.sh > cap-pi.log 2>&1 < /dev/null &
# Beelink: a clone at ~/bench-scratch/aer9542/pyEfis
setsid nohup sh tools/quick1/bl.sh > bl.log 2>&1 < /dev/null &
setsid nohup sh tools/quick1/cap-bl.sh > cap-bl.log 2>&1 < /dev/null &
# tables and capture sheets
python3 docs/perf/quick1/make_tables.py <pi5 runs> <beelink runs> > docs/perf/quick1/tables.md
python3 tools/quick1/sheet.py <capture dir> docs/images/aer-9542/<bench>
```

- `raw-pi5.tgz`: `runs/` (the final matrix, revision `01a9e140`), `pi.log`; the captures' `diffs.json` and logs:
  `cap-gray/` and `cap-subpixel/` (`01a9e140`, the ones above) and `cap-default-subpixel/` (`5095c957`, the first,
  before the greyscale setting).
- `raw-beelink.tgz`: `final/` (the final matrix, `01a9e140`), and the earlier batches in order: `batch1-afteranimating/`
  (`64a842bc`, the first matrix), `ab-frameanimation/`, `flag-wakes/`, `ab-polish/`, `latency/`; the captures'
  `diffs.json`. Full-frame capture PNGs are left out; the sheets are in `docs/images/aer-9542/`.

## Benches: every change, and the restore

- **Pi 5, 2026-12-31, under `/tmp/pyefis-bench.lock`:** the matrix 11:54-12:29 CST, `~/.bench-session` written,
  `pyefis.service` stopped and FRAME1's DDB window rules added to labwc's `rc.xml` (backup first); after it, `rc.xml`
  restored (0 DDB rules), `pyefis.service` active with 0 restarts, the live checkout unchanged
  (`1b98c134` before and after). The captures ran over the live display in their own hold. Debian's packages were
  unpacked under `/data/bench-scratch/aer9542`, nothing installed.
- **Beelink, 2026-12-31 UTC:** five holds, 16:09-16:31, 17:04-17:19, 17:19-17:28, 17:28-17:49 (including the
  captures, over the kiosk), 17:49-18:18; the sim bench's `/health` idle before each; a transient X on `:0` and HDMI-2
  forced on during each matrix; after each, X stopped, the connector back to `detect`, `pyefis.service` active with
  0 restarts, the live checkout unchanged across each hold.
- **No QUICK1 code ran in either live service.**
