# QUICK2: how Qt Quick and widgets share the main window

Backlog item QUICK2, [pyEfis#1181](https://github.com/billmallard/pyEfis/issues/1181), board AER-9674, epic
[pyEfis#1179](https://github.com/billmallard/pyEfis/issues/1179). Follows QUICK1 (`docs/perf/quick1/README.md`), which
put a whole second window in Qt Quick. Measured 2027-01-01/02 on both benches, under the bench lock, every bench
restored. Spike code: `tools/quick2/` (nothing in `src/` changed). Every number: `tables.md`, built by
`make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz`. Capture sheets: `docs/images/aer-9674/`.

## The answer

**Recommendation: move no main-window instrument to Qt Quick yet, and never through a window container.**

1. **A window container is ruled out.** Under eglfs it aborts pyEfis on start. On the Beelink (X11) it is opaque,
   so the HSI's translucent face over the SVS becomes a black square. It draws over the system menu's scrim. It is
   missing from `save_screenshot`. On the Pi it makes labwc composite the window: the V3D takes 19 more points
   and the SVS falls from 24.3-25.0 to 22.2-22.4 a second. Its input arrives at a `QWindow`, which
   `edit_focus`'s knob filter passes by.
2. **A plain `QQuickWidget` loses the translucency on both benches.** The HSI over the SVS is a black square.
   This is the limitation Qt documents: a `QQuickWidget` cannot show the widgets under it.
3. **A `QQuickWidget` with `WA_AlwaysStackOnTop` is the only way that keeps the look.** It is also in the
   screenshot, runs under eglfs, and keeps the one focus model. Its cost: it draws above every widget. With the
   system menu open, the menu's scrim dims the whole window to 0.53 of its brightness, and the HSI stays at 1.00.
   Any overlay over the main window needs a rule before this way ships.
4. **The whole main window in Qt Quick is not built.** It needs the attitude indicator, the SVS, the map, the tab
   pages and every overlay in Qt Quick first (costed below).
5. **Moving a main-window instrument gains no frame rate on the Pi today.** The Pi's main window is bound by
   the GPU. Hiding the HSI altogether, the floor any way could reach, lifts the SVS only from 24.3-25.0 to
   26.0-26.1 a second. The stack-on-top `QQuickWidget` cuts the HSI's GUI-thread time by two thirds
   (101 ms/s to 31). The SVS stays at 24.5-25.0, and the V3D rises from 88-89% to 93%. On the Beelink the SVS
   is at its 30 cap in every configuration, and the GUI thread gains 50 ms/s.

So the migration's frame-rate gain is on the second display, QUICK1's whole Qt Quick window. The main window's
next gain needs the SVS's GPU cost per frame down (GPUSPLIT1, #872), as QUICK1 found for two displays. When a main-window
instrument moves after that, use a stack-on-top `QQuickWidget` and land the overlay rule first.

## The main window, the HSI drawn each way

The main 1920x1200 EFIS (DSP3j's config) alone, FRAME1's feed at 20 Hz, 30 s of warm-up and 90 s measured, two
repeats each, interleaved. The GUI-thread rows come from one attribution run each. Only the main screen's HSI
moves. It is the one main-screen instrument with a Qt Quick view (QUICK1's `HsiView`, unchanged). Its bearing
pointers and rose shadow are off in every configuration, widgets included, because the view does not draw them
yet (`tools/quick2/cfg.py`).

| Pi 5 | SVS /s | HSI's own GUI-thread time | GUI busy | V3D (pyEfis + labwc) |
|---|---|---|---|---|
| Today: the HSI a widget | 24.3-25.0 | 101 ms/s (4.3 ms a paint) | 0.98 | 88-89% + 0% |
| `QQuickWidget` | 25.1-25.3 | 32 ms/s (1.7 ms an update) | 0.98 | 94% + 0% |
| `QQuickWidget`, `WA_AlwaysStackOnTop` | 24.5-25.0 | 31 ms/s (1.7 ms) | 0.98 | 93% + 0% |
| Window container | **22.2-22.4** | 24 ms/s (1.3 ms) | 0.97 | 84% + **19%** |
| Control: HSI hidden | 26.0-26.1 | 0 | 0.98 | 95-96% + 0% |

| Beelink | SVS /s | HSI's own GUI-thread time | GUI busy | GPU (pyEfis + Xorg) |
|---|---|---|---|---|
| Today: the HSI a widget | 30.3 (the SVS clock's cap) | 81 ms/s (2.8 ms a paint) | 0.73-0.74 | 40-41% + 3-4% |
| `QQuickWidget` | 30.3 | 27 ms/s (1.3 ms) | 0.68-0.69 | 42% + 4% |
| `QQuickWidget`, `WA_AlwaysStackOnTop` | 30.2-30.3 | 27 ms/s (1.3 ms) | 0.68 | 41-42% + 4% |
| Window container | 30.3 | 20 ms/s (1.0 ms) | 0.68-0.69 | 39% + 4% |
| Control: HSI hidden | 30.3 | 0 | 0.65-0.66 | 41% + 4% |

- **The HSI's own time** is its widget paint, or the Qt Quick view pass plus the surface's own events. For a
  `QQuickWidget` that is its render on the GUI thread (`timer:QQuickWidget`, 12.5 ms/s on the Pi). For the
  container it is the polish and sync of its `QQuickView`; the render is on Qt Quick's render thread.
- **The Pi's GUI busy does not move (0.97-0.98 in every row).** That window is already bound by the GPU: the time the HSI
  gives back is spent waiting elsewhere. The attribution's largest keys are the window flush (158 ms/s) and GL
  compose and swap (134 ms/s). A GPU-bound window gains nothing from a cheaper paint.
- **The HSI updates as often under each way.** The widget paints 23.6 a second on the Pi, and 4.3 of those
  carry no new FIX data: they repaint because the attitude indicator under it repainted. With data, that is
  19.3 against 18.7-19.3 for the Qt Quick views. On the Beelink it is 20.9 against 20.1-20.4. The feed runs at
  20 Hz.
- **The view pass costs more here than in QUICK1** (18 ms/s against 10.5 on the Pi). It syncs after every FIX
  drain, 38-39 a second; about half of those set a property. QUICK1 synced once per frame of its own window.
- **Building a Qt Quick surface stalls the GUI thread once**, for 0.6-0.9 s while the QML loads, on both benches.
  pyEfis would have to build it before the frame monitor arms.
- **The runs were warm and clean.** The Pi ran at 67-79 C with throttle flags in 0-2% of samples, and whole-system
  CPU was 32-34% in every row. The Beelink was not throttled.

## What each way costs

| | Window container | `QQuickWidget` | `QQuickWidget`, `WA_AlwaysStackOnTop` | Whole window in Qt Quick |
|---|---|---|---|---|
| Translucency over the SVS | Beelink: opaque (black square). Pi, labwc: translucent, and it spills past the window's edge | opaque on both benches | kept on both benches | would be kept |
| Overlays (`SystemMenu`, the keypads) | drawn under it (measured: HSI undimmed under the menu's scrim) | drawn over it | drawn under it (measured, same) | every overlay rewritten in Qt Quick |
| `save_screenshot` | missing from the grab | in the grab | in the grab | needs `QQuickWindow.grabWindow` |
| eglfs (`pyefis-eglfs.service`) | **aborts**: "EGLFS: OpenGL windows cannot be mixed with others." | runs | runs (the same surface) | one window: runs |
| Pi GPU | labwc composites: +19 points, SVS -11% | +5 points | +4 points | not measured |
| One focus (`edit_focus`) | input reaches a `QQuickWindow`; the knob filter ignores it (test) | a widget: forward the mouse to the controller (tested); the wheel knob works (test) | the same | every item registers from QML; the filter must take `QQuickWindow` events |
| Screen builder | places it as a widget; a native child window sits above its siblings | places it as a widget | the same | a second placement backend (RENDER1) |
| Configurator preview | missing from the preview's grab: a second render path | in the grab under the offscreen platform, drawn by Qt Quick's software renderer | the same | a `QQuickWindow` rendered offscreen |

The details behind each cell:

- **Overlays.** `SystemMenu` is a child widget that covers the window with a dimming scrim (`system_menu.py:300`).
  Measured on the Beelink, in a band over the HSI's rose (p99 brightness):
  - widgets: dimmed with the menu open, 254 to 134 (0.53);
  - stack-on-top and the container: not dimmed, 255 to 255 (1.00);
  - the SVS beside the HSI: dimmed to 0.53 in every way.

  The menu's card sits top right and does not overlap the HSI here, but an overlay that did would be hidden behind
  it. The keypads of `flight_plan`, `radio/xpdr` and `weather` paint inside their own widgets, so they matter only
  when that instrument moves. One rule is untested: while any overlay is up, hide the Qt Quick surfaces and let the
  hidden controllers paint. The controllers are intact, so this is possible. The Pi's stack-on-top and container
  menu captures were lost (below); this finding rests on the Beelink.
- **The screenshot.** The grab itself stalls the GUI thread under every way, widgets included: 2.3 s on the
  Beelink, and on the Pi 2.98-3.00 s with widgets and 2.92-2.95 s with Qt Quick, measured with the frame
  supervisor off. That is at the Pi's 3 s supervisor limit.
  - With the supervisor on, it killed four of seven Pi capture runs right after their grab.
  - All four were Qt Quick ways: the plain `QQuickWidget`, the container, and stack-on-top and the container with
    the menu open.
  - Both widget runs (2.98 and 2.67 s) and one stack-on-top run (2.93 s) survived.

  With the stalls this close, seven runs cannot say whether Qt Quick adds to the grab's stall. The stall itself
  is not new: it is a defect of `save_screenshot` on the Pi under labwc today (follow-up below). The
  supervisor-off reruns (`capns-*`) supplied the Pi's grabs.
- **Focus.** `edit_focus`'s application filter acts on wheel, middle-button and touch-drag events only at a widget
  (`edit_focus.py:229`). A `QQuickWidget` is a widget. The spike forwards its mouse events to the hidden controller
  (`tools/quick2/main_view.py`, `Forwarder`), so the HSI's own touch rules and its `edit_focus` claim run
  unchanged, with no second focus model. `tests/tools/test_quick2.py` shows that the wheel turns the knob over
  the `QQuickWidget` and that the same filter returns False for a `QQuickWindow`, the container's target. Owed
  either way:
  - the view redraws the focus ring only when it syncs. A focus change with no FIX traffic needs a wake from the
    controller, whose `update()` is skipped while it is hidden (QUICK1's QK-2 and QK-4);
  - the surface must refuse keyboard focus (`Qt.FocusPolicy.NoFocus`; not set in the spike). Key bindings reach
    `gui.Main.keyPressEvent` by propagation.
- **Screen builder.** Both widget ways are placed as the builder places any instrument. A hidden widget gets no
  resize events until it is shown (Qt defers them), and the HSI builds its scene in `resizeEvent`. A hidden
  controller therefore would not rebuild on a relayout. The migration owes each controller a geometry hook that
  works while it is hidden, and the surface must follow the controller's geometry (`move_resize_inst`). The
  registry keeps one controller class per name, with the view chosen per stack, as QUICK1 found.
- **Configurator preview.** `render_instrument.py` renders a screen offscreen and grabs it. In the spike's
  offscreen smoke run, a `QQuickWidget` came out in that grab, drawn by Qt Quick's software back end, because
  the offscreen platform has no GL. The preview then needs no new path, but its pixels come from a different
  renderer than the glass. The editor-assets job would need Qt Quick (PyPI's PyQt6 has it). A container's
  content is not in the grab.
- **The whole window in Qt Quick** (RENDER1's costing, still current):
  - the SVS would run `svs_gl.py`'s Python on the render thread, or draw on the GUI thread into a texture the
    scene graph shows;
  - the map's layers become scene-graph textures (MAPGL2's idea); a painted item gains nothing;
  - `SystemMenu`, the keypads and every other overlay become Qt Quick items;
  - `gui.py`'s screen switching and the screen builder need a Qt Quick backend.

  It is the only way that puts the SVS on a render thread. On the Pi, though, the GPU, not the GUI thread, limits
  the main window.

## The captures

Each row: the HSI's rectangle on the screen (scrot of the X screen, grim of the Pi's output), beside the same
rectangle from `save_screenshot`'s grab, 1:1. The grab's SVS is blank. On X11 that is expected (`CLAUDE.md`,
AER-2002); on the Pi the grab shows it white.

![Beelink: the HSI over the SVS on screen and in save_screenshot, widgets, QQuickWidget, QQuickWidget stack-on-top, window container, 1:1](https://raw.githubusercontent.com/billmallard/pyEfis/0550e1ffb7922f9a50cc2ffa3ce7d9a2eaab4fa0/docs/images/aer-9674/beelink/hsi.png)

![Pi 5: the same four ways, 1:1](https://raw.githubusercontent.com/billmallard/pyEfis/0550e1ffb7922f9a50cc2ffa3ce7d9a2eaab4fa0/docs/images/aer-9674/pi5/hsi.png)

![Beelink: the main window with the system menu open, widgets, stack-on-top and container, half size](https://raw.githubusercontent.com/billmallard/pyEfis/0550e1ffb7922f9a50cc2ffa3ce7d9a2eaab4fa0/docs/images/aer-9674/beelink/menu.png)

## What was built

- **`tools/quick2/main_view.py`.** The main screen's HSI stays in its place in the screen, hidden. QUICK1's view
  reads it, and a surface is put at its geometry:
  - a `QQuickWidget` (optionally stack-on-top) as a sibling in the same screen widget;
  - or a `QQuickView` in `createWindowContainer`.

  The view syncs right after each FIX drain (the attitude indicator's frame tick, FIXCOAL1), and on quality flags
  and non-float values, which pass the coalescer. Mouse events on the surface go to the controller.
- **`tools/dual_display_bench.py`:** `DDB_MAIN_VIEW` selects the way, and `DDB_GRAB` saves the main window as
  `save_screenshot` does.
- **The rest of `tools/quick2/`:**
  - `bl.sh` and `pi.sh`: the matrices and captures;
  - `open_menu.py`: opens the system menu in a capture;
  - `eglfs_probe.py` and `eglfs-pi.sh`: each way in miniature under eglfs;
  - `sheet.py`: the capture sheets.
- **`tests/tools/test_quick2.py`:** placement, view sync after a drain, touch forwarding, the hide control, the
  container's parts, and the `edit_focus` filter's behaviour at each surface.

## Not covered

- **One instrument, the HSI, moved.** A panel of several stack-on-top `QQuickWidget`s was not measured. Each
  renders on the GUI thread (12.5 ms/s for the HSI on the Pi), and each is its own texture to compose.
- **The Pi's main window came up 1920x1080 on its 1920x1200 output** (the grab is 1080 tall). The HSI's bottom
  edge is clipped in every configuration alike. FRAME1's harness places the window; the cause was not traced.
- **The overlay rule** (hide the surfaces while an overlay is up) is a proposal, untested.
- **The Pi's menu captures for stack-on-top and the container were lost** to the frame supervisor, killed at
  the grab; the Beelink's measure the overlay finding.
- **The rose's dimmer ticks** (QUICK1, Design) are still owed; the view here is QUICK1's, unchanged.
- **No soak, no stall injection, no lost GPU context.**

## Follow-up found

`save_screenshot` on the Pi under labwc stalls the GUI thread for 2.9-3.0 s, at the frame supervisor's 3 s limit.
A SIGUSR1 screenshot there can get pyEfis killed for a restart. It happened in four of seven capture runs here,
and widgets alone stalled 2.98 s. Drafted for the backlog.
Fixed by SHOTSTALL1 (pyEfis#1234, `docs/perf/shotstall1`): the stall was the first grab laying out every
never-shown screen at once.

## Benches: every change, and the restore

- **Pi 5, 2027-01-01 CST, under `/tmp/pyefis-bench.lock`:**
  - 18:16-19:02, the matrix and captures. `~/.bench-session` was written, `pyefis.service` stopped, and a
    DDB-MAIN window rule added to labwc's `rc.xml` (backup first).
  - 19:02-19:07, the menu captures.
  - 19:07-19:08, the eglfs probe, with labwc and `pyefis.service` stopped.
  - 19:08-19:13, the supervisor-off captures.
  - After each hold: `rc.xml` restored (0 DDB rules), labwc and `pyefis.service` active with 0 restarts, the live
    checkout unchanged (`426226b5` before and after).
  - Debian's Qt Quick packages were unpacked under `/data/bench-scratch/aer9674`, nothing installed.
- **Beelink, 2027-01-02 UTC:**
  - two holds, 00:16-00:59 (the matrix and captures) and 01:00-01:05 (the menu captures);
  - the sim bench's `/health` idle before each;
  - a transient X on `:0` and HDMI-2 forced on;
  - after each: X stopped, the connector back to `detect`, `pyefis.service` active with 0 restarts, the live
    checkout unchanged (`3b56de7c`).
- **No QUICK2 code ran in either live service.**

## Reproduce

```sh
# Pi 5: a clone of this branch at /data/bench-scratch/aer9674/pyEfis, Debian's Qt Quick packages
#   (QUICK1's list plus libqt6quickwidgets6, qml6-module-qtquick-window, qml6-module-qtqml-models)
#   unpacked under $D/root, the PyQt6 overlay at $D/py; then, one ssh per launch:
(setsid nohup sh tools/quick2/pi.sh > pi.log 2>&1 < /dev/null &)          # matrix + captures
(setsid nohup sh tools/quick2/pi.sh cap-menu > pi-menu.log 2>&1 < /dev/null &)
(setsid nohup sh tools/quick2/pi.sh capns > pi-ns.log 2>&1 < /dev/null &)
(setsid nohup sh tools/quick2/eglfs-pi.sh > eglfs.log 2>&1 < /dev/null &)
# Beelink: a clone at ~/bench-scratch/aer9674/pyEfis
sh tools/quick2/bl.sh; sh tools/quick2/bl.sh cap-menu
# tables and sheets
python3 docs/perf/quick2/make_tables.py <pi5 runs> <beelink runs> > docs/perf/quick2/tables.md
SHEET_FONT=<DejaVuSans.ttf> QT_QPA_PLATFORM=offscreen python3 tools/quick2/sheet.py <runs> beelink|pi5 docs/images/aer-9674/<bench>
```

`raw-*.tgz` hold every run directory (probe records, sampler, meta, logs), without PNGs and journals.
Revision measured: `b30144dd` (the matrices); the capture-only runs at `44e5bc19` and `1769ea5c` (they add capture
labels only).
