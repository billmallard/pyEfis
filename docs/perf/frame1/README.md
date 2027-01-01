# FRAME1: where the Pi 5's frame goes, per widget and per driver wait

Backlog item FRAME1, [pyEfis#1077](https://github.com/billmallard/pyEfis/issues/1077), board AER-9297, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-28 on `dev` (`b55cb9f0`; the branch
adds only the harness and this record). Harness: `tools/dual_display_bench.py` with the new `DDB_ATTRIB` probe.
Every table: `tables.md`, built by `make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz`.

## The ranked table: Pi 5, one 1920x1200 display, full 20 Hz feed

GUI-thread time per second, exclusive (nested work is charged once, to the innermost cost). The rows add up to the
measured busy time; nothing is left unexplained (0.0 ms/s). Mean of two repeats; `tables.md` has both.

| Rank | Cost | ms/s | Share of the frame | ms per SVS frame | Of it, off CPU | Owner |
|---|---|---|---|---|---|---|
| 1 | Main window flush, outside paint and compose: **Qt waits for the GPU (`glFinish`) before every compose** | 262.0 | 26.8% | 17.4 | 177.9 | Qt (vendor list) + GPU |
| 2 | Moving map paint (its own 10 Hz clock) | 156.5 | 16.0% | 10.4 | 28.3 | ours |
| 3 | AI paint, the SVS draw taken out (overlays, ladder, text) | 105.9 | 10.8% | 7.0 | 56.7 | ours + driver |
| 4 | HSI paint | 84.4 | 8.6% | 5.6 | 28.8 | ours |
| 5 | GL compose + swap of the main window | 68.6 | 7.0% | 4.6 | 0.0 | Qt + driver |
| 6 | SVS GL draw (`SVSRenderer.paint_frame`; out of scope, #872) | 60.9 | 6.2% | 4.0 | 4.1 | ours |
| 7 | FIX value updates (FIXCOAL1 drain; widget setters run inside) | 49.4 | 5.1% | 3.3 | 1.5 | ours |
| 8 | Tapes: altimeter 33.3, airspeed 23.2, altitude trend 20.6 | 77.1 | 7.9% | 5.1 | 6.7 | ours |
| 9 | Numerical readouts (`NumericalDisplay`, `NumericalScrollDisplay`) | 34.7 | 3.5% | 2.3 | 3.2 | ours |
| 10 | Flight plan tab page | 18.4 | 1.9% | 1.2 | 0.7 | ours |
| 11 | Queued calls (signals across threads, 630/s) | 17.9 | 1.8% | 1.2 | 0.5 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 12.0 | 1.2% | 0.8 | 0.1 | ours |
| 13 | Other paints (`DescribedInstrument`, `AltSelBox`, `Screen`) | 20.0 | 2.0% | 1.3 | 1.4 | ours |
| 14 | Timers (254/s) | 8.8 | 0.9% | 0.6 | 0.8 | ours |
| 15 | The probe's own timers | 0.6 | 0.1% | 0.0 | 0.0 | probe |
| | **Busy (sum of the rows)** | **977.5** | | **65.0** | **312** | |
| | Not inside any event: CPU 18.0 ms/s (the event loop itself), the rest idle | 22.5 | | | | Qt |

- **Read "ms per SVS frame" as the budget.** The GUI thread is busy 978 ms of every second, so the SVS rate is set by
  how much of this table one frame carries.
- **The flush row is per SVS frame, not per flush.** The probe counts 30 `UpdateRequest`s a second because FLUSH1's
  pacer holds every second one (`docs/perf/flush1/README.md`); a held request costs almost nothing. One real flush
  costs about 17 ms, 12 of them waiting for the GPU.
- **"Off CPU" is wall minus the thread's own CPU time** inside that row. The scheduler (schedstat) puts 325 ms/s of
  the GUI thread asleep and only 4 ms/s runnable but waiting for a CPU, so off-CPU time here is sleep, not a busy box.

## How many ms a frame must come out

| Goal | Now (worst repeat) | Budget per SVS frame | Must come out per frame | Rows that would supply it |
|---|---|---|---|---|
| **Floor, one display** (15/s) | **15.3/s, met** (all four repeats 15.3-15.6) | 66.7 ms | **none: 1.4 ms to spare** | - |
| Target, one display (25/s) | 15.3/s | 40.0 ms | 25.3 ms | the flush's GPU wait (11.8), the map (10.4), the AI's glyph waits (3.8) |
| **Floor, two displays** (six-pack 1920x1080) | 10.6/s | 66.7 ms | **27.6 ms** | the flush's GPU wait (8.2), the map (13.7), the AI and HSI waits (8.7), the second window's flush (6.1) |

- **The one-display floor is met now, by 2%.** SVSGL2 read 13.6-13.7 on 2026-12-26. The difference is FIXCOAL1
  (#1040), which merged after SVSGL2 measured: with `FixCoalesce: false` on today's `dev` the Pi reads 13.3/s on both
  repeats (queued-call time 105 ms/s against 17). That margin is thin; a slower scene or one more widget loses it.
- **The GPU is a second limit behind the GUI thread.** The pyEfis process keeps the V3D busy 67% of the time at
  15.5 SVS/s, about 43 ms of GPU time per frame. Taking the GUI thread's wait out lets the CPU and GPU overlap, but
  25/s needs the GPU's own frame under 40 ms too. This study did not split the GPU time (the SVS scene is #872).
- **The map rows count once a map paint.** The moving map paints on its own 10 Hz clock, so its 156 ms/s does not
  shrink when the SVS rate falls. Spread over 15 SVS frames it is 10.4 ms each.

## Two displays (main 1920x1200 plus a 1920x1080 second display)

| Pi 5 | SVS /s | Second display /s | Busy | Top rows (ms/s) |
|---|---|---|---|---|
| One display | 15.3-15.6 | - | 978 | flush 262, map 157, AI 106, HSI 84 |
| Six-pack second | 10.6-10.7 (fail) | 10.6-10.7 (fail) | 972 | flush 150, map 145, AI 115 (both AIs), HSI 114 (both), second flush 65 |
| Moving map second | 9.2 (fail) | 8.0-8.1 map (floor 5 met) | 964 | **map 404 (both maps), 42%**, flush 132, AI 74 |

- **The second window adds its own flush (65 ms/s) and its gauges, and the main window's flush gets cheaper** (fewer
  SVS frames means fewer GPU waits). The six-pack's AI and HSI paint at the same 10.6/s as everything else: one thread
  paints both windows.
- **A second moving map is the most expensive content:** two maps cost 404 ms/s, 25 ms a paint at 16 paints/s.
- **On two displays the AI and HSI rows hold both instances**, the main display's and the six-pack's: the probe keys
  by class, not by window. Splitting them is not done here.

## The V3D driver blocks: all one call site

`V3D_DEBUG=perf` still prints `Blocking on resource BO for bo map` 180-201 times a run on one display (SVSGL2: 186).

**Every block caught has the same native stack.** gdb broke on Mesa's message (`gdbstack.sh`, `gdb_blocks.py`) and took
the GUI thread's backtrace: 153 of 153 blocks on one display and 120 of 120 on two, inside

```
QPainter::drawText -> QOpenGL2PaintEngineEx::drawTextItem -> QTextureGlyphCache::fillInPendingGlyphs
  -> QOpenGLTextureGlyphCache::fillTexture -> (Mesa V3D) bo map wait
```

every one reached through a QGraphicsView viewport's paint (the view's `paintEvent`, from Python) on a GL paint engine. The only
QGraphicsView with a GL viewport is the AI. So **each block is the AI's overlay text filling Qt's glyph-cache texture
while a draw earlier in the frame still reads it**: SVSGL1's pattern (a sub-write into a busy buffer), now in Qt's
glyph cache, not in our SVS.

- **Unattributed: 48 of 201 (one display) and 40 of 160 (two).** Those printed before gdb attached (start-up and the
  30 s warm-up), not in its window. Nothing in the window escaped it.
- **Which text:** the probe's in-process stack named `ai_widget.py:1724` (`_draw_horizon_heading`, the heading
  labels on the horizon) on 5-9 blocks a run. Those labels are drawn rotated by the bank angle, and the feed rolls
  through ±20 degrees continuously. That they are the main source is likely, not proven: the other in-process reads
  came too late to see the Python frame (next point).
- **The in-process reader names the wrong key for most blocks.** It reads the GUI thread's stack from another
  thread, and by the time it runs the GUI thread has often left the paint (two thirds read "flush"). Trust gdb, which
  stops the thread at the block.
- **The Beelink prints no driver message** with Mesa iris's `INTEL_DEBUG=perf` over a whole run.
- **A gdb poor man's profiler** (`pmp.sh`, 108 samples) puts 9% of the GUI thread's wall time in that glyph-fill
  ioctl.

## The blocked time: where the GUI thread sleeps

Of 978 ms/s busy, 312 are off CPU (one display). Attributed:

| Where | Off CPU ms/s | What it is | How we know |
|---|---|---|---|
| Main window flush | 178 | Qt's `glFinish` before composing the QOpenGLWidget | kernel wait `drm_syncobj_array_wait_timeout` (sampled); gdb samples `drmSyncobjWait` under `QWidgetPrivate::sendComposeStatus`; Qt source below |
| AI paint | 57 | glyph-cache texture fills waiting on the V3D | every gdb-caught driver block; 9% of profiler samples |
| HSI paint | 29 | Qt's raster engine waiting on its thread pool | profiler: `QSemaphore::acquire` under `QPainter::drawImage` |
| Moving map paint | 28 | not attributed | - |
| Everything else | 20 | not attributed, under 3 ms/s per row | - |

**Qt chooses `glFinish` because of the GPU's vendor string.** Qt 6.8.2's `QOpenGLWidgetPrivate::beginCompose`
(`src/openglwidgets/qopenglwidget.cpp:806-816`) calls `QOpenGLExtensions::flushShared()` after every repaint of a
QOpenGLWidget, before it emits `aboutToCompose`. `flushShared` (`src/gui/opengl/qopenglfunctions.cpp:5076-5102`) calls
`glFlush` only when `GL_VENDOR` contains "Apple", "ATI", "Intel" or "NVIDIA", and `glFinish` for any other vendor. The
Pi's V3D is not on the list, so the GUI thread waits for the GPU to finish the SVS frame on every flush. The Beelink's
Intel driver takes the `glFlush` path, and its flush costs 3.8 ms per frame with 11.5 ms/s off CPU against the Pi's
17.4 ms and 178.

- **Why every flush sits inside a QGraphicsScene queued call:** Qt's `QGraphicsScenePrivate::_q_processDirtyItems`
  ends by sending the window's posted `UpdateRequest` synchronously (`qgraphicsscene.cpp:484`,
  `qgraphicsview_p.h:156-162`). Expected, not a fault.
- **The sampled kernel waits are a kind, not an amount.** The sampler (`DDB_WAITS`) needs the GIL to read the open
  key, so it samples more often while the GUI thread is in C code. Its totals over-read the flush. The amounts in the
  table are the probe's exact wall-minus-CPU per row.

## The Beelink: our code's cost against the Pi's driver cost

Same code, configs and feed (`bl.sh`). Beelink N150, X11, one display: SVS 30.1/s, busy 871 ms/s, 28.9 ms per frame.

| Cost | Pi 5 ms per call | Beelink ms per call | Pi / Beelink | Reading |
|---|---|---|---|---|
| Main window flush (per SVS frame) | 17.4 | 3.8 | 4.6x | Qt's `glFinish` on V3D (above) |
| AI paint (SVS draw out) | 7.0 | 1.8 | 3.9x | GL paint engine on V3D, glyph-cache waits |
| GL compose + swap | 4.6 | 2.6 | 1.7x | |
| SVS GL draw | 4.0 | 2.8 | 1.4x | |
| FIX drain (per drain) | 3.3 | 1.9 | 1.8x | CPU (Cortex-A76 against N150) |
| HSI paint | 5.6 | 4.0 | 1.4x | |
| Moving map paint | 15.8 | 14.7 | 1.1x | CPU-bound Python and raster work |
| Altimeter tape paint | 2.2 | 1.1 | 2.0x | |

- **Our code's own cost is roughly 1.1-2x the Beelink's per call.** That is the CPU gap. **The flush and the AI paint
  are 4-5x**, and that excess is the V3D path: Qt's `glFinish` and the glyph-cache waits.
- **The moving map costs the same on both** (15 ms a paint). It is the largest cost of our own code on both benches.
- **Two displays on the Beelink:** SVS 19.9-20.5, six-pack 17.8-18.3 (floor met), busy 974. HSI paint is the top row
  (173 ms/s, 55 off CPU: two HSIs, each waiting on Qt's raster thread pool).

## Per widget: paints against data

`tables.md` lists paints/s, ms per paint and the paints with no FIX drain since the widget's previous paint.

- **Pi: no widget repaints more often than its data changes.** At 15 SVS frames/s each frame drains new FIX values
  (15.0 drains/s), and each widget paints once per frame. Two readout classes paint 30/s because each has two
  instances.
- **Beelink: about 27% of the tape, HSI and readout paints carry no new data.** The AI's clock runs 30 frames/s and
  the feed 20 Hz (20.8 drains/s), and those widgets repaint on every frame (29/s), about 8 paints/s each with nothing
  new. The likely reason is that they overlap the AI, so its repaint takes theirs along; that was not tested. On the
  Beelink it is about 32 ms/s in the HSI alone. It costs the Pi nothing today, and would once the Pi runs faster than the feed.

## Two corrections to earlier records

- **DSP3j's per-event times mixed threads.** `QApplication.notify` runs for events in every thread with an event loop
  (13 a second here, from threads other than the GUI thread), and the probe's nesting stacks were the GUI thread's. Another thread's push
  or pop could land in them. FRAME1 found a key stuck at the bottom of the stack this way and now times only GUI-thread
  events; every record checks its stack from the probe's own timer (`stack_at_flush`: 0 leaks in 231 records
  after the fix). The rates (SVS/s, paints/s) never depended on it. Earlier busy and per-class times could be off by
  the overlap; the Beelink's guarded runs matched its unguarded ones within repeat spread.
- **SVSGL1 and SVSGL2 called the remaining blocks "outside the SVS draw", most likely in Qt's glyph cache or the
  compose.** They are all in the glyph cache, from the AI's own overlay text.

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, PyQt 6.9.0, Python 3.13.5, Mesa 25.0.7 (V3D 7.1). Main window on HDMI-A-2 (1920x1200),
  second on HDMI-A-1 (1920x1080). **Beelink** N150, X11 (transient X on `:0`, HDMI-2 forced on at 1920x1200), Mesa iris.
- **DSP3j's method:** 30 s warm-up, 90 s measured, the 36-key feed at 20 Hz, DSP3j's config variants (the Pi's live
  config of 2026-12-24), two repeats, worst repeat judged. Frame rates come from runs with no attribution; attribution
  from `DDB_ATTRIB=1` runs; driver, gdb, sampler and profiler runs are diagnostic only (they perturb the rates).
- **The attribution probe** (`DDB_ATTRIB=1`, off by default): in `QApplication.notify`, every GUI-thread event gets
  exclusive wall time (`perf_counter_ns`) and exclusive thread CPU time (`thread_time_ns`) under one key. Paint keys are
  the widget class (a viewport is charged to its view; a view's frame paint is kept apart as `<class>/frame`). Named
  sections are taken out of the event they run in: the SVS draw, the FIX drain, the AI frame step and the GL
  compose+swap (`aboutToCompose` to `frameSwapped`). Paints with no FIX drain since that widget's previous paint are
  counted.
- **Probe overhead:** attributed runs read 15.05-15.1 SVS/s against 15.3-15.6 without (about 2-3%); on the Beelink no
  measurable difference (30.1 both).
- **Driver attribution:** with `V3D_DEBUG=perf`, stderr goes through a pipe, and each Mesa message is logged with the
  GUI thread's open keys and its Python stack (`faulthandler`, read from the pipe's thread). gdb runs break on libc's
  `__fprintf_chk` and take a native backtrace at each `Blocking on` message.
- **Blocked time:** wall minus CPU per row (exact). The sleep total and the run-queue wait come from the thread's
  schedstat (exact); the kind of wait from sampled `wchan`; native stacks from a gdb poor man's profiler.

## What this does not cover

- **No fix was tried** (scope). The fixes are drafted in the workspace backlog (below).
- **The GPU's own frame time is not split** (SVS scene, compose, glyphs). The SVS scene is #872.
- **The moving map's 28 ms/s off CPU and 20 ms/s of small rows' off-CPU time are not attributed.**
- **Which AI text fills the glyph cache** is likely the bank-rotated heading labels, not proven (above).
- **The scenario matters.** The feed turns at 10 degrees a second and rolls continuously, so the HSI's rotated-rose
  cache (0.5 degree steps) misses every frame and the rotated labels keep changing. Straight-and-level flight costs
  less in those rows.
- **Not measured:** the engine page as the second display; a second pyEfis process (DSP3k's scope).
- **The Pi's runs span five harness revisions of this branch**, all on the same pyEfis source (`dev` `b55cb9f0`): the
  rate runs `10281a27`, `902b3f2b` and `6e5f86b2` (the FIXCOAL1 control pair and its two interleaved 1win runs), every
  attributed, driver, gdb and profiler run `cfd01dbf`, the schedstat sampler run `9fb37737`. They differ only in the
  probe. Each run's `meta.json` records its revision.

## Fix items drafted (workspace backlog, largest first)

| Item | Removes row | ms/s now |
|---|---|---|
| GLFIN1: the Pi's flush waits for the GPU in Qt's `glFinish` | 1 | 262 (178 waiting) |
| MAPPAINT2: the moving map's paint, 15 ms each at 10/s | 2 | 157 |
| AIGLYPH1: the AI's overlay text refills the glyph cache (every V3D block) | 3 | 106 (57 waiting) |
| HSIPAINT1: the HSI's rose redraw and Qt's thread-pool wait | 4 | 84 |
| COMPOSE1: the main window's GL compose + swap on the Pi | 5 | 69 |

## Reproduce

```sh
# Pi: D holds pyEfis/ (this branch), and cfg/main-1920x1200-nocoal for the FIXCOAL1-off control
#     (DSP3j's main-1920x1200 variant plus "FixCoalesce: false" in main/managed.yaml).
# On labwc the script adds DDB-MAIN/DDB-SECOND window rules and restores rc.xml and pyefis.service at the end.
D=/data/bench-scratch/aer9297
setsid nohup sh $D/pyEfis/docs/perf/frame1/pi.sh '<label regex>' > $D/pi.log 2>&1 < /dev/null &
# Beelink: checks xplane-bench /health and ~/.bench-session first, then the same matrix
setsid nohup sh ~/bench-scratch/aer9297/pyEfis/docs/perf/frame1/bl.sh '<label regex>' > bl.log 2>&1 < /dev/null &
# tables
python3 docs/perf/frame1/make_tables.py <pi runs dir> <beelink runs dir> > docs/perf/frame1/tables.md
python3 tools/dual_display_bench.py attrib <run dirs> --json attrib.json
```

- `pi.sh` labels: `1win`, `six`, `map` (rates), `attrib-*` (attribution), `drv-*` (`V3D_DEBUG=perf`), `gdb-*`
  (native stacks at each block), `wait-*` (`DDB_WAITS=1`), `pmp-1win` (gdb profiler), `nocoal-1win` (FIXCOAL1 off).
- `raw-pi5.tgz`: `runs/` (the record), `runs-v1/` (attributed runs before the thread fix, and the first sampler run),
  `runs-attempt1/` (the driver and gdb runs that crashed or caught nothing, kept for the record), the matrix logs.
  `raw-beelink.tgz`: `runs/`, `runs-v1/`, the trials.

## Benches: every change, and the restore

- **Pi 5, 2026-12-28 16:23-18:07 CST** (four batches under `/tmp/pyefis-bench.lock`, `~/.bench-session` written
  throughout): `pyefis.service` stopped and two labwc window rules added (`rc.xml` backed up first). After each batch,
  `rc.xml` restored, `pyefis.service` active with 0 restarts and the frame monitor armed, `~/.bench-session` removed.
  The live checkout (`~/pyEfis`) and config were not touched. Scratch on `/data/bench-scratch/aer9297`, deleted at
  the end. Another run (AER-9299) warm-rebooted the Pi from 15:50 to 16:15 CST and reported done at 16:20, three
  minutes before the first measured run here.
- **Beelink, 2026-12-28 21:57-23:31 UTC** (outside the sim bench's flying window; `/health` idle before and after
  every run): `pyefis.service` stopped, a transient X on `:0`, HDMI-2 forced on. Restored after each batch: X stopped,
  the connector back to `detect`, `pyefis.service` active with 0 restarts, the live checkout unchanged at `b55cb9f0`.
- **The probes are off by default and never ran in either live service.**
