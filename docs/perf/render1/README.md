# RENDER1: which drawing stack gives the display room for 30 frames a second

Backlog item RENDER1, [pyEfis#1145](https://github.com/billmallard/pyEfis/issues/1145), board AER-9467, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-30 on both benches, under the bench
lock, with every bench restored. Harness and prototypes: `tools/render1/`. Every number below is in `tables.md`
(the prototypes), `frame1-dev.md` (today's whole EFIS under FRAME1's harness) and `captures.md`, built from
`raw-pi5.tgz` and `raw-beelink.tgz`.

## The answer

Architecture reviewed this record (AER-9500, verdict on pyEfis#1177): the recommendation stands, and the cost of
moving was understated. Its corrections are applied below: the screen builder, the registry, the frame pipeline, the
overlays and the single focus in "What moving costs"; the render-thread risk; the deployed runtime; and QUICK1-5.

**Recommendation: move part.** Move the instruments' drawing to Qt Quick's scene graph, one window at a time, starting
with the second display. Keep Python for the model, the FIX bindings and the screen builder's configuration. In
parallel, cut the GPU cost of the synthetic vision scene. Neither the stack change nor anything else reaches 30 a second
on one Pi display until that cost comes down.

The choice is Bill's. These measurements support it:

1. **Qt Quick's scene graph is the only candidate that takes the drawing off the GUI thread.** On the Pi, six
   instruments at 30 a second cost the GUI thread 1.1 ms a frame, against 17.7 ms for today's widgets. Asked for 60,
   it delivers 58.8 a second with the GUI thread 5% busy. Two windows (twelve instruments) at 30 cost 2.0 ms a frame.
2. **Python is not the expensive part. Qt's raster painting is.** The same QPainter calls compiled into C++ save only
   11% on the Pi. So a compiled core that keeps QPainter, or a Python without its global lock, buys little.
3. **Today's stack carried as far as it goes (QPainter on Qt's GL engine) cuts the GUI thread by a third.** That is not
   enough for two displays at 30 with room to spare.
4. **One Pi display is now GPU-bound, whatever draws the instruments.** Today's `dev` runs one display at 21.8 a second
   with the V3D's render engine 96% busy, and the synthetic vision scene is most of that load. Two displays run at
   13.8 a second with the GPU 63% busy and the GUI thread 98% busy. There the drawing stack is the limit.

| Candidate (variant) | Pi 5: six instruments at 30/s: frames/s, GUI ms/frame | Asked for 60/s | Two windows at 30/s | GUI-thread ceiling /s | Cores in use | Rewrite | One instrument at a time? | Ruling |
|---|---|---|---|---|---|---|---|---|
| Today: raster widgets, Python QPainter (`sys-widget`) | 30.3, 17.7 | 48.2 | **25.6 (misses 30)** | 57 | 0.84 | none | - | the baseline |
| dev's real HSI, six of them (`sys-dev-hsi`) | **22.7**, 43.3 | 22.9 | **11.3** | 23 | 1.56 | none | - | the real instrument costs 1.9-2.4x the spike |
| Today carried furthest: QPainter on the GL engine (`sys-widget-gl`) | 30.3, 11.8 | 58.8 | 30.3 (19.3 ms) | 84 | 0.31 | widget tree, not paint code | per window (GLPASS1) | the "stay" path |
| C++ core through the same QPainter (`sys-cxx`) | 30.3, 15.8 | 51.4 | 27.8 | 63 | 0.78 | all paint code, in C++ | yes | ruled out: 11% for a rewrite |
| C++ core on worker threads (`sys-cxx-threads`) | 30.3, 11.1 | 54.8 | 29.7 | 90 | 1.28 | all paint code, in C++ | yes | ruled out: same gain as the GL engine, 2.5 cores |
| Qt Quick, items painted from Python (`new-quick-painted`) | 30.3, 20.3 | 40.1 | 22.5 | 49 | 0.86 | little | yes | ruled out: no gain, the GUI thread waits |
| **Qt Quick scene graph (`new-quick-sg`; Vulkan `-vk` the same)** | **30.3, 1.1** | **58.8** | **30.3 (2.0 ms)** | **901** | **0.09** | **all paint code, as QML items, plus a screen-builder backend** | **per window; `QQuickWidget` per instrument (next row)** | **recommended** |
| Qt Quick inside the widget tree (`new-quick-widget`) | 30.3, 2.9 | 58.8 | 30.3 (5.7 ms) | 348 | 0.10 | as above | yes | the bridge for a mixed screen |
| One QRhiWidget scene, geometry from Python (`new-rhi`; `-vk` the same) | 30.3, 4.6 | 58.8 | 30.3 (8.7 ms) | 218 | 0.15 | all paint code, plus our own text and shapes | per window | ruled out: we would write a 2D renderer |
| Skia on the GPU (`new-skia`) | 30.3, 3.9 | 58.8 | 30.3 (7.3 ms) | 256 | 0.13 | all paint code, to Skia's API | per window | ruled out: still Python on the GUI thread, PyPI only |
| wgpu (`new-wgpu`) | 30.3, 22.3 | 42.5 | 25.1 | 45 | 1.20 | all paint code, plus text and shapes | per window | ruled out: on the Pi it drops triangles and can only present through a CPU readback |
| Python without its global lock | - | - | - | - | - | - | - | ruled out on paper: no PyQt6 or PySide6 build exists for it |

"GUI ms/frame" is the GUI thread's busy time for each delivered frame, counted as FRAME1 counts it. "Ceiling" is
1000 divided by that figure: the rate the GUI thread alone would allow. The GPU or a render thread may stop it sooner.
"Cores in use" is the process's CPU time over wall time, all threads. Beelink figures are in `tables.md`. They rank the
candidates the same way.

## What was drawn, and how it was measured

**One picture, ten stacks.** `tools/render1/spike.py` is a reduced HSI with the parts that cost on the real one: a
rose card with 72 ticks and 12 labels, cached once and turned every frame; a heading bug; a course pointer with
deviation bar, dots and TO/FROM; the aircraft symbol and lubber line; and five readouts whose text changes every
frame. The heading turns at 10 degrees a second, FRAME1's feed. `bench.py` draws it with each stack.

**dev's real HSI is measured beside it** (`dev-hsi`, through the mock FIX database, as HSIPAINT1 did). On the Pi in
today's stack it costs 1.9 times the spike as one instrument and 2.4 times as six. Read the spike's absolute numbers
as a floor for real instruments, and the ratios between stacks as the result.

**Scenes:**
- one instrument at the Pi panel's HSI size (432x425), asked for 60 a second
- a full 1920x1200 window holding six instruments (3x2 at 640x600), asked for 30 and for 60
- two windows, adding a 1920x1080 second display with six more, asked for 30

A GUI-thread timer runs the clock. Each tick computes every instrument's state, string formatting included, standing
in for the FIX setters, and asks for a frame. The warm-up is 5 s and 20 s are measured, with two interleaved repeats.
The frame rate is the worst repeat, judged by the slowest instrument (DSP3h's rule). Costs are the mean of the
repeats.

**Counters** (`bench.py`):
- GUI-thread busy time: the wall time of every outermost event the GUI thread delivers (`QApplication.notify`).
  This is FRAME1's count, so a paint that waits on the GPU counts as busy.
- Every thread's CPU (`/proc/self/task`).
- The process's DRM engine time (`/proc/self/fdinfo`).
- The compositor's CPU.

**"sys" and "new":** "sys" runs on pyEfis's own runtime: Debian's PyQt 6.9 / Qt 6.8.2 on the Pi, and the venv's
PyQt 6.8.0 / Qt 6.8.2 on the Beelink. "new" runs in a scratch venv with PyQt 6.12.2 / Qt 6.12.1 from PyPI. Qt Quick,
QRhiWidget, Skia and wgpu need it. Today's widgets run on both (`sys-widget`, `new-widget`). The Qt version moves
today's numbers by under 10% (Pi, full window at 30: 17.7 against 17.3 ms a frame). The gaps between stacks are not
version effects.

**Today's whole EFIS under FRAME1's harness** (`tools/render1/frame1-pi.sh`, `frame1-bl.sh`; `frame1-dev.md`). No
earlier record measures `dev` with GLFIN1, AIGLYPH1, MAPPAINT2 and HSIPAINT1 all merged. These runs use the same
config, feed and method as FRAME1, so the "stay" figures below compare directly with FRAME1's tables.

## Today's EFIS, and the frame rate it can reach if we stay

| `dev` d8668f03, FRAME1's harness | SVS /s (two repeats) | GUI busy | GUI ms per frame | V3D render engine busy |
|---|---|---|---|---|
| Pi 5, one display | **21.8-21.9** | 98% | 45.7 | **96%** |
| Pi 5, plus six-pack second display | **13.8** (floor missed) | 98% | 71 | 63% |
| Beelink, one display | 30.2 (the SVS clock's cap) | 78% | 26.0 | 43% |
| Beelink, plus six-pack | 23.4-23.8 | 96-97% | 41 | 39% |

- **The Pi's one display has two limits at the same rate.** The GUI thread allows 21.9 a second at 45.7 ms a frame,
  and the GPU about 22 at 96% busy. Taking either away alone moves nothing.
- **The top Pi rows are now Qt's window composition:** compose and swap 9.0 ms a frame (68 ms/s of it blocked; this
  is the wait GLFIN1 moved there) and the flush 6.8 ms. Then come the HSI (5.1), the SVS draw (3.8), the AI (3.7),
  the FIX drain (3.1) and the map (3.0; MAPPAINT2's gains are in).
- **The expected rate if we stay and finish the open items.** This is a projection from measured rows, not a
  measurement.
  - GLPASS1's direction removes most of the compose and flush (about 10 of 15.8 ms).
  - The GL engine draws the gauges at two thirds of their raster cost (this record: 11.8 against 17.7 ms), which
    saves about 4 of their 13 ms.
  - That leaves about 31 ms a frame on one display: about 32 a second with no room to spare. The two-display frame
    (71 ms) would come to about 45 ms, about 22 a second.
  - The GPU must also fall from about 44 ms to under 33 ms a frame. **Staying does not reach 30 with headroom on two
    displays.**
- **What gets there if we stay:** GLPASS1 and MAPGL2 for the CPU side, and the SVS scene's GPU cost (#872, GPUSPLIT1)
  for the GPU side.

## Findings, candidate by candidate

### Today's stack (Qt widgets, Python QPainter)

- **Raster widgets saturate the Pi's GUI thread at 48 a second for six spike instruments, and two windows miss 30.**
  Qt's raster engine also keeps its thread pool working (0.5 core).
- **The Pi's compositor pays for raster windows.** labwc took 101-327 ms/s of CPU composing the shared-memory buffers
  of a raster window, against 10-16 for every GPU-drawn variant.
- **dev's real HSI is the heavier picture.** Six of them reach 22.7 a second on one window and 11.3 on two.

### Today's stack carried as far as it goes: QPainter on Qt's GL engine

- One `QOpenGLWidget` for the window, with the same Python QPainter code on Qt's GL paint engine (`widget-gl`, the
  direction GLPASS1 tests inside the AI).
- On the Pi it cuts the GUI thread from 17.7 to 11.8 ms a frame and the cores from 0.84 to 0.31. It reaches 58.8 a
  second when asked for 60, and holds 30 on two windows.
- **It does not change who does the work.** Every draw call is still Python on the GUI thread, and every new feature
  still costs frames there. AIGLYPH1 found the GL engine's glyph cache to be a V3D-specific hazard for rotated text;
  this spike's text is upright and was not checked for it.
- The picture differs from the raster one in 2.9% of pixels (antialiasing).

### Qt Quick: painted from Python, or expressed as scene-graph items

- **An instrument painted from Python gains nothing** (`quick-painted`, a `QQuickPaintedItem` per instrument). Qt calls
  `paint()` on the render thread, with the GUI thread blocked until it returns (Qt 6 docs, `QQuickPaintedItem`: "At the
  moment paint() is called, the GUI thread is blocked"). The Python paint also holds the global lock. On the Pi it is
  worse than widgets (20.3 against 17.7 ms a frame, 40 a second asked for 60).
- **The gain needs the drawing expressed as scene-graph items** (`quick-sg`).
  - The QML items used: `Image` for the rose card and sprites, `Rectangle`, and `Text`.
  - Python only sets ten properties per instrument per frame.
  - Qt renders on its own thread, in C++.
  - Pi results: GUI thread 1.1 ms a frame for six instruments; render thread 51 ms/s; GPU 8.5% at 30 a second and
    16.5% at 60; 0.09 cores.
  - The Vulkan back end (`quick-sg-vk`) measures the same.
- **Inside today's widget tree** (`quick-widget`, a `QQuickWidget`), Qt Quick renders on the GUI thread and costs 2.9
  ms a frame for six instruments on the Pi: still a sixth of the widgets' cost. This is how one instrument could move
  at a time.
- **The picture.** It differs from the raster spike in 3.1% of pixels: the sprites are sampled by the GPU and Qt
  Quick's text is rasterised differently. Design would have to see the real instruments.

### QRhiWidget: one GPU scene, geometry built in Python

- One `QRhiWidget` for the window, the whole picture as one textured triangle batch over an atlas built by QPainter.
  The batch is built in Python with numpy and drawn in one call. GL and Vulkan measure the same.
- Pi: 4.6 ms a frame for six instruments, 58.8 a second at 60, 0.15 cores. That is four times better than widgets and
  four times worse than Qt Quick, because Python still builds every vertex every frame.
- **Everything the scene graph does for us, we would write:** text layout, a glyph atlas, antialiased shapes, clipping
  and dirty regions. That is a 2D renderer.
- **PyQt's binding has gaps.** PyQt6 6.12 does not bind `QRhiRenderTarget.renderPassDescriptor()` (`bench.py` works
  around it), and Debian's PyQt6 6.9 has no `QRhiWidget` at all.

### Drawing libraries outside Qt: Skia and wgpu

- **Skia** (`skia-python` 144.1, GPU back end in a `QOpenGLWindow`): Pi 3.9 ms a frame for six, 58.8 at 60. Every draw
  call is still Python on the GUI thread, so cost grows with every feature as it does today. On the Pi it needs an
  explicit EGL interface: its default GL lookup is GLX.
  - Its framebuffer grab came back black on the Pi. The screen itself showed the picture (`grim`, below). The black
    grab is a capture artifact, not a drawing fault.
- **wgpu** (`wgpu-py` 0.33 through `rendercanvas` 3.1, the maintained Qt integration; the same batch as QRhi):
  - On the Pi, rendercanvas refuses to present to a Qt Wayland surface ("Method 'screen' is not supported"). The only
    path is reading every frame back to the CPU into a QImage.
  - On that path the V3D's Vulkan output **drops triangles on screen**: the needles, the readout boxes and part of the
    rose card are missing in a `grim` grab of the live output. The same batch is complete through QRhi on the same GPU
    (GL and Vulkan) and through wgpu on the Beelink. The cause was not investigated.
  - On the Beelink, presenting to the window, it still uses 1.2 cores for one instrument. The GUI thread's CPU (886
    ms/s) is about twice its event time (482). The cause was not separated.

### A compiled drawing core (C++), logic in Python

- `spike_core.cpp` is a line-for-line C++ port of `spike.paint`: the same QPainter calls, in the same order. Python
  calls it through ctypes, which releases the global lock during the call.
- **Through the widget's QPainter** (`cxx`) it saves 11% on the Pi and 6% on the Beelink, with pixels identical to the
  Python version. The paint's cost is Qt's rasterising, not Python.
- **On worker threads** (`cxx-threads`) each instrument renders into its own QImage in parallel, and the GUI thread
  copies the results 1:1. The GUI thread falls to 11.1 ms a frame, but the process uses 1.3 cores at 30 a second and
  2.5 at 60. The Pi gets 54.8 a second when asked for 60.
- **Verdict:** no better than QPainter on the GL engine, with every paint method rewritten in C++ and built for three
  platforms.

### Python without its global lock (on paper)

- CPython 3.13 docs, "C API Extension Support for Free Threading": "The free-threaded build does not currently support
  the Limited C API or the stable ABI." Extensions need separate `t` wheels.
- PyPI, 2026-12-30: PyQt6 6.12.2 and PySide6 6.12.1 ship only `cp310-abi3` (stable-ABI) wheels. So neither imports on
  a free-threaded Python.
- Neither Debian trixie nor Ubuntu 24.04 packages a free-threaded Python (`apt-cache policy python3.13-nogil` on both
  benches).
- **Even with one, the GUI thread keeps the widgets.** Qt allows QPainter on a QImage, QPrinter or QPicture in any
  thread. Widgets are painted on the GUI thread only (Qt 6 docs, "Thread-Support in Qt Modules").
- So the most it could move is rendering instruments into images on worker threads. The `cxx-threads` row measures
  that ceiling with compiled paint code: no better than the GL engine.

## What moving costs

The inputs, from `dev`:
- 47 instrument names in `instrument_table.py`'s `INSTRUMENTS`, over 30 modules.
- `instruments/` holds 93 Python files (56,407 lines, logic included), with 64 paint methods and 719 QPainter draw
  calls.
- The AI and synthetic vision: 11,220 lines (`svs.py` 2,885, `svs_gl.py` 2,564). The map: 11,554. The HSI: 3,407.

| | QPainter on the GL engine (stay) | Qt Quick scene graph (move) |
|---|---|---|
| Paint code | kept; the widget tree over the AI becomes one GL surface (GLPASS1) | every paint method becomes QML items or scene-graph nodes; instrument logic and FIX bindings stay Python and set properties |
| Screen builder | unchanged config; builds into the GL surface | the YAML is unchanged, the code is not: `screens/screenbuilder*.py` (6,164 lines) places QWidgets (`screenbuilder.py:427-428`) and sets every option on the instance (`screenbuilder_options.py:219`, `:257`), and `gui.py` switches screens by showing and hiding QWidgets (`:233-274`). Qt Quick needs a second placement backend under the same YAML, or the builder split into placement and a backend |
| Instrument registry | unchanged | `INSTRUMENTS` maps one name to one class (CERT12c). It stays true only if one Python class per name remains the controller (logic, FIX bindings, the `apply_options` target) and a view is chosen per stack. A second class per migrated instrument would duplicate its logic across 47 names for the whole migration |
| Frame pipeline | unchanged | the FIX drain runs on the AI's frame tick (`ai_widget.py:1265`, FIXCOAL1); other windows drain on an unsynced 30 Hz fallback (`fix_coalesce.py:52`), and `flush_pacer.py` paces a QWidget window's `UpdateRequest` (`:25`, `:89`). A Qt Quick window must drain on its own sync (`beforeSynchronizing`), and the pacer does not apply |
| Overlays and the screenshot | unchanged | `SystemMenu` (`system_menu.py:290`, with its swipe filter) and the keypads in `flight_plan`, `radio/xpdr` and `weather` are QWidgets over the window; a QWidget cannot sit over a `QQuickWindow`, so a whole window in Qt Quick needs Qt Quick versions of each. `save_screenshot` grabs a widget (`main.py:345-356`) |
| Touch and encoder focus | unchanged | Qt Quick items register into the one panel-wide focus (`edit_focus.py:190-192`; DSP3k rests on one focus per process, so a knob never drives two). A second focus model is the case DSP3k ruled out. 337 lines, and the 23 files that use focus |
| Synthetic vision | unchanged | only a whole main window in Qt Quick puts the SVS on a render thread (`QQuickWidget` and a window container render on the GUI thread). There, `svs_gl.py`'s Python would run in the render thread's `render()` concurrently with the GUI thread's Python and the three SVS collector workers (#74): lock contention, not a fixed wait. The default should be no Python on the render thread (risk, below); the alternative is the SVS drawn on the GUI thread into a texture the scene graph shows |
| Moving map | MAPGL2 as drafted | layer images as scene-graph textures (MAPGL2's idea, in Qt Quick); a painted item would gain nothing (above) |
| Configurator preview | unchanged | `render_instrument.py` renders through QPainter offscreen; a Qt Quick instrument renders offscreen through `QQuickRenderControl`/`grabToImage`, which needs GL in CI (today's editor-assets job has none) |
| Picture tests | re-baselined where the GL engine's antialiasing differs | re-baselined; text renders differently |
| One instrument at a time? | per window | yes, inside the widget tree (`QQuickWidget`, on the GUI thread, measured above); a whole window in Qt Quick gets the render thread |

The other candidates rewrite the same 719 draw calls for less (C++, Skia), or for less and our own renderer besides
(QRhi, wgpu).

## Dependencies

| | Licence | Raspberry Pi OS / Debian trixie | Ubuntu 24.04 | Windows (development) | Maintained by |
|---|---|---|---|---|---|
| PyQt6 (today) | GPL-3.0-only or commercial | `python3-pyqt6` 6.9 | 6.6.1 (the bench runs a pip venv) | PyPI wheels | Riverbank Computing |
| Qt Quick (via PyQt6) | Qt Quick LGPL-3.0/GPL; PyQt6 as above | `python3-pyqt6.qtquick` 6.9, `qml6-module-qtquick-shapes` 6.8.2 | `python3-pyqt6.qtquick` 6.6.1 | PyPI | The Qt Company, Riverbank |
| PySide6 (Qt's own binding) | LGPL-3.0 or GPL | `python3-pyside6.qtquick` 6.8.2 | not packaged | PyPI | The Qt Company |
| skia-python 144.1 | BSD-3 (Skia BSD-3) | PyPI only | PyPI only | PyPI | community project (pypi `skia-python`) |
| wgpu-py 0.33 + rendercanvas | BSD-2 (wgpu-native MIT/Apache-2.0) | PyPI only | PyPI only | PyPI | pygfx project |

All of them ran on both benches.

**The deployed runtime was not measured.**
- Every Qt Quick row ran on PyPI PyQt 6.12 / Qt 6.12. The Pi ships Debian's PyQt 6.9 / Qt 6.8.2, and
  `python3-pyqt6.qtquick` is not installed there.
- Debian's 6.9 package (`python3-pyqt6.qtquick_6.9.0-2`, its `QtQuick.pyi` read without installing it) binds
  `QQuickWindow`, `QQuickPaintedItem`, `QQuickFramebufferObject` (GL only), `QSGNode` and `QQuickRenderControl`,
  but **not `QQuickRhiItem`**. PyQt 6.12 does. Debian's 6.9 also lacks `QRhiWidget` (above).
- So a move adds a runtime dependency (Debian's Qt Quick binding, or a pip PyQt 6.12) and QML files as package data.
  A new dependency is Bill's call, and it needs a row in the licence map, makerplane-data `docs/LICENSE-AUDIT.md`.

## Risk to a display a pilot flies behind

- **Driver maturity on the Pi.**
  - Qt Quick on GL ES 3.1 and on Vulkan (V3DV, Mesa 25.0.7) ran every scene with complete pictures and no fault.
  - wgpu on the same Vulkan driver did not (triangles missing).
  - No run was longer than 25 s. **No soak was done**, and none of these stacks has flown.
- **When the GPU or a render thread stalls.**
  - Today, a GPU stall blocks the GUI thread directly (FRAME1: Qt's `glFinish`), and the frame monitor kills pyEfis
    after 3 s without a frame.
  - Under Qt Quick's threaded render loop, a stalled render thread blocks the GUI thread at the next
    synchronisation. The frame monitor's kick is a GUI-thread timer (`frame_monitor.py:156`), so it sees that stall.
    Two gaps remain:
    - The monitor arms only on a QWidget `Paint` event inside the main window (`frame_monitor.py:201`), so a Qt Quick
      main window never arms it.
    - A render thread that is alive but presents nothing is invisible to the kick. That is where `frameSwapped`
      belongs.
  - A second window's render thread stalling freezes the main window at its next sync. Today both windows share one
    GUI thread, so this is no worse than now.
  - **No Python on the render thread, by default.**
    - Some GUI-thread calls block until the render thread finishes a frame: `QQuickWindow.grabWindow` (the screenshot
      path), and expose or resize handling.
    - Made from Python with the global lock held, while the render thread needs Python to finish, such a call
      deadlocks.
    - An exception (an SVS `QQuickRhiItem`, a painted item) has to show that PyQt releases the lock on every blocking
      call it makes.
  - **Not tested here:** stall injection, and recovery after a lost GPU context.
  - QUICK4 (`docs/perf/quick4/README.md`) closed both gaps in the monitor and injected the stall on the Pi, both
    stacks. Under GPU load Qt Quick trips sooner (about 2 s a frame) than widgets (over 3 s a frame).
- **The picture.** Every stack drew the same instrument within 3.3% of pixels except wgpu on the Pi (above) and dev's
  real HSI (a different picture by design). Text rendering differs between stacks. Design's verdict would be needed on
  real instruments, not on this spike.

- **Noted, not measured.** Qt's eglfs_kms backend can drive more than one output with `QQuickWindow`s. The one-output
  limit is a QWidget limit (DSP3a, `gui.py:453-472`). If it holds, it reopens DSP3b's eglfs refusal for Qt Quick
  windows. It feeds DSP3h and decides nothing here.

## Where 15 a second comes from

- **AC 23.1311-1C** (2011-11-17), paragraph 19.0 b: "Update other critical data, such as attitude, heading, or air data
  symbology, at a rate of at least 15 Hz, depending on the airplane." The same paragraph allows 1 Hz for some map
  information, and says a 50-60 Hz refresh removes visible flicker. That refresh is the panel's, not our frame rate.
- **AC 25-11B** (2014-10-07), paragraph 5.9: "Data update rates for information elements used in direct airplane or
  powerplant manual control tasks (such as attitude, engine parameters, etc.) equal to or greater than 15 Hertz have
  been found to be acceptable." Paragraphs 3.2.8 and 3.2.9 ask only that refresh and update rates be "sufficient".
- DSP3j already cites AC 23.1311-1C 19.0 b for the floor.
- **No source was found for 30**, nor for DSP3j's 25. Thirty is Bill's headroom target.
- Searched: AC 23.1311-1C, AC 25-11B, AC 20-175 and AC 23-17C, the copies in the workspace's `reference/faa_text/`.

## Captures

Each prototype's frame at t = 3 s (heading 117, course 070, bug 120), beside dev's real HSI at the same state. Taken
by each stack's own framebuffer grab. The difference table is in `captures.md`.

![Pi 5: every stack's frame of the spike HSI, and dev's real HSI (second tile), 1:1](https://raw.githubusercontent.com/billmallard/pyEfis/d04649b28d241405641a95440fbb7ff60bdfe97a/docs/images/aer-9467/pi5-captures.png)

**What reached the Pi's screen** (`tools/render1/verify-pi.sh`: `grim` grabs of HDMI-A-2 while each stack ran, at
different moments of the turn; RGB565, so compare them only with each other). Left to right: widgets, Skia, wgpu,
QRhi on Vulkan, Qt Quick. Skia draws the picture; wgpu drops the needles, the boxes and part of the card.

![Pi 5 screen grabs: widgets, Skia, wgpu, QRhi-Vulkan, Qt Quick](https://raw.githubusercontent.com/billmallard/pyEfis/d04649b28d241405641a95440fbb7ff60bdfe97a/docs/images/aer-9467/pi5-screen-row.png)

Differences from today's raster spike (`sys-widget`), Pi 5, share of pixels off by more than 24/255:

| Stack | Pixels | Likely cause (from the images, not traced) |
|---|---|---|
| `new-widget`, `sys-cxx`, `sys-cxx-threads` | 0.00% | identical |
| `new-quick-painted` | 0.00% (max 6/255) | rounding of the image upload |
| `sys-widget-gl` | 2.9% | the GL engine's antialiasing of edges and text |
| `new-quick-sg`, `-vk`, `new-quick-widget` | 3.1% | sprites sampled by the GPU; Qt Quick's text rasteriser |
| `new-rhi`, `-vk` | 3.3% | sprites and glyphs sampled from the atlas; no subpixel text positioning |
| `new-skia` | (framebuffer grab black; screen grab above) | Skia's own antialiasing and text |
| `new-wgpu` | 6.0% | triangles missing (above) |
| `sys-dev-hsi` | 15.6% | a different picture: the real HSI's layout, thinner card, source tabs |

The Beelink's sheet is `docs/images/aer-9467/beelink-captures.png`. On the Beelink every stack, Skia and wgpu
included, draws the complete picture.

## Follow-on items (drafted `needs-Bill` in the workspace backlog)

| Item | Size | What |
|---|---|---|
| QUICK1 | M | Go/no-go on the second display: the six-pack window in Qt Quick with the HSI and one dial as QML items. Fixes the controller/view split (one Python class per registry name stays the controller), drains FIX on the window's sync, and runs on the Pi's Debian runtime or names the dependency change. Measured with FRAME1's harness against today's two-display run, with Design's look |
| QUICK2 | M | How Qt Quick and widgets share the main window: `QQuickWidget` per instrument, a window container, or the whole window in Qt Quick, each costed for the overlays, the screenshot and the single focus |
| QUICK3 | M | Only if QUICK2 picks a whole main window in Qt Quick: the SVS on the render thread against the SVS drawn on the GUI thread into a texture (no Python on the render thread) |
| QUICK4 | S | The frame monitor under Qt Quick: arming on a Qt Quick main window, the alive-but-not-presenting render thread (`frameSwapped`), and a stall injected on the Pi. Lands before any Qt Quick window enters a flown config |
| QUICK5 | M | The configurator preview and the picture tests on Qt Quick: its software backend (`QT_QUICK_BACKEND=software`, no GL, but it rasterises differently from the Pi and has no `QQuickRhiItem`) against a software GL |

Not drafted until Bill chooses, because they are the migration itself: the screen builder's Qt Quick backend, the
controller/view split per instrument, and packaging.

The GPU's share is already owned by GPUSPLIT1 and #872. Nothing here replaces GLPASS1 or MAPGL2; both shorten the
road on today's stack, and MAPGL2's texture idea carries over.

## Reproduce

```sh
# Pi 5 (labwc): a clone of this branch under D, a venv612 with PyQt6 6.12 / skia-python / wgpu / rendercanvas
#   (and a .pth to pyEfis's venv for dev-hsi), the C++ core built against Debian's Qt 6.8.2 headers
sh tools/render1/build.sh <qt6 include dir> /usr/lib/aarch64-linux-gnu
setsid nohup sh tools/render1/pi.sh [variant-regex] [reps] > pi.log 2>&1 < /dev/null &
setsid nohup sh tools/render1/frame1-pi.sh > frame1-pi.log 2>&1 < /dev/null &
setsid nohup sh tools/render1/verify-pi.sh > verify-pi.log 2>&1 < /dev/null &
# Beelink: builds its own venv and core the first time, waits for an idle sim bench
printf 'cd %s; sh pyEfis/tools/render1/bl.sh > bl.log 2>&1\n' "$PWD" > go.sh; setsid nohup sh go.sh &
# tables and captures
python3 tools/render1/make_tables.py <pi runs> <beelink runs> > docs/perf/render1/tables.md
python3 tools/render1/compare.py <cap dir> sheet.png > diffs.md
python3 docs/perf/frame1/make_tables.py <frame1 run dirs> > docs/perf/render1/frame1-dev.md
```

- `raw-pi5.tgz`:
  - `runs/` (the record), `cap/`, `verify/` (screen grabs), `frame1/` (today's EFIS)
  - `void-r1/`: Skia before its EGL fix, and `new-dev-hsi` before its venv path
  - `void-wgpu-bitmap/`: kept as the Pi's wgpu rows, the only present path there
  - `wgpu-screen-refused/`
  - the logs
- `raw-beelink.tgz`:
  - `runs/`, `cap/`, `frame1/`
  - `void-wgpu-capped/` (rendercanvas's default 30/s cap) and `void-wgpu-bitmap/` (its default readback present),
    both superseded by `runs/`
  - the logs
- Harness revisions: each record carries `rev` from `1f0c36e5` on. The main matrices ran at `332bcf43` (Beelink)
  and `1f0c36e5` (Pi). Later revisions changed only the variants they rerun: Skia's EGL interface, wgpu's present,
  and `quick-widget`.

## Benches: every change, and the restore

- **Pi 5, 2026-12-30, under `/tmp/pyefis-bench.lock`** (`~/.bench-session` written for each hold):
  - holds: 14:00-14:49 (matrix), 16:19-16:31 (reruns), 16:31-16:44 (FRAME1 anchor), 16:55-16:57 (screen grabs), CST
  - during each hold: `pyefis.service` stopped and FRAME1's DDB window rules added to `rc.xml` (backup first)
  - after each hold: `rc.xml` restored (0 DDB rules left), `pyefis.service` active with 0 restarts and the frame
    monitor armed, the hold removed
  - the live checkout (`~/pyEfis`) and config were not touched; scratch lives on `/data/bench-scratch/aer9467`
  - the Pi had logged past soft-temperature throttling before these runs (`throttled=0xe0000`, past-event bits only);
    its temperature peaked at 81 C in the heaviest runs
- **Beelink, 2026-12-30 UTC**:
  - holds: 17:46-17:47 (a void run: a filter bug ran nothing, restored at once), 18:16-19:10 (matrix), 19:17-19:22
    (wgpu rerun, superseded: readback present), 21:28-21:40 (FRAME1 anchor), 21:40-21:49 (wgpu and `quick-widget`)
  - the sim bench's `/health` was idle before every hold
  - during each hold: `pyefis.service` stopped, a transient X on `:0`, HDMI-2 forced on
  - after each hold: X stopped, the connector back to `detect`, `pyefis.service` active with 0 restarts, the live
    checkout unchanged across each hold
- **The prototypes and probes never ran in either live service.**
