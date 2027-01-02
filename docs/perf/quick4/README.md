# QUICK4: the frame monitor under Qt Quick, and a stall injected on the Pi

Backlog item QUICK4, [pyEfis#1183](https://github.com/billmallard/pyEfis/issues/1183), board AER-9718, epic
[pyEfis#1179](https://github.com/billmallard/pyEfis/issues/1179). RENDER1's record asked for it
(`docs/perf/render1/README.md`, "When the GPU or a render thread stalls"). Measured 2027-01-02 on the Pi 5 (labwc,
V3D), under the bench lock; the bench was restored after each run.

## What changed in the monitor

`src/pyefis/frame_monitor.py` (header, "Qt Quick windows"):

- **A Qt Quick main window arms the monitor.** Its first presented frame (`frameSwapped`) opens the arming gate,
  where a widget window uses its first `Paint` event. Its FREEZE MONITOR OFF cue is drawn as a scene item, with the
  widget cue's text, colour and position.
- **Every watched Qt Quick window must present.** When a tick finds no frame since the last one, the monitor asks
  for one (`QQuickWindow.update()`, which forces a render pass even when nothing changed). While that request has
  gone 0.5 s (`PRESENT_S`) without a frame, the kick is held back. So a render thread that is alive but presents
  nothing is killed like a hung GUI thread. The kill comes at most `PRESENT_S + KICK_S + TIMEOUT_S` = 3.75 s after
  the last presented frame. A window that is hidden or not exposed is not asked.
- **A second window's stalled render thread freezes the main window.** Every Qt Quick window syncs from the one GUI
  thread, so a stall in any of them blocks that thread at its next frame, and the kick stops. Tested
  (`test_a_second_windows_stalled_render_thread_kills_pyefis`).
- **No Python on a render thread.** `frameSwapped` reaches a GUI-thread object through a queued connection. The
  victim records the thread that ran the receiver: `MainThread` only.

Why the monitor asks for a frame, rather than counting frames started against frames presented: Qt skips the render
pass when a sync changed nothing. Measured in the sandbox on the threaded loop, `polish()` with no change presented 0
frames in 1 s, while `update()` presented 10. A display fed identical values (a parked aircraft) would have looked
like a stall.

## The tests

`tests/test_frame_monitor.py`, section "Qt Quick windows". Each runs `tests/frame_monitor_victim.py` with the real
`FrameMonitor` and the real supervisor process, on Qt Quick's threaded render loop (a real render thread; the
software backend under `offscreen`, as in CI).

| Test | Injection | Result |
|---|---|---|
| `test_stalled_render_thread_is_killed_within_3_s` (the definition of done) | block the main window's render thread 30 s | SIGKILL, 3 s after the last kick (under 3 + 1 s slack) |
| `test_a_second_windows_stalled_render_thread_kills_pyefis` | the same, in a second Qt Quick window | SIGKILL within 3 + 1 s |
| `test_a_window_that_presents_nothing_is_killed` | cut the window's `frameSwapped` (both threads run on) | SIGKILL within 3.75 + 1 s |
| `test_a_still_or_hidden_window_is_never_killed` | a window that never changes; a hidden window | alive and armed after 3 timeouts |

Plus injected-clock tests of the arming gate, the held kick, the unexposed window and a second watched window, and a
pixel test of the Qt Quick cue.

**Mutation checks** (run by hand, victim at a 1 s timeout). Each one breaks the protection it names:

- `_presenting()` always returns True: `quick-no-present` ran on (rc 0).
- The probe's `update()` removed: `quick-still` was killed (rc -9). This is the still-screen false trip.
- The `isExposed` gate removed: `quick-hidden` was killed (rc -9).

The render-thread stall is caught without the new code too, because the GUI thread blocks at sync. RENDER1 said so;
the test pins it.

## The bench: both stacks under injection on the Pi 5

`tools/quick4/stall.py` is a stand-in for pyEfis: one full-screen window with a frame counter. It comes in two forms:

- **widget**: a `QOpenGLWidget` painted on the GUI thread, as the SVS is today;
- **quick**: a `QQuickView` on the threaded render loop.

It starts `frame_monitor.start()` as `main.py` does, with the grace cut to 5 s. It runs as a transient user unit
with `pyefis.service`'s `Restart=always` and `RestartSec=3`, so the real supervisor kills it and systemd restarts
it. Two seconds after arming it injects one of two stalls:

- **render**: the render path blocks for 30 s: `paintGL` for the widget stack, the render thread's
  `beforeRendering` for Qt Quick.
- **gpu**: every frame draws N translucent full-window layers, so the V3D spends seconds on each frame.

`pyefis-stop` is the real pyEfis (`pyefis.service`, dev `ac097aa2`, today's widget stack, the live screens). Once it
armed, its process was SIGSTOPped.

Runner: `tools/quick4/pi.sh`. Run 1: `CASES` default. Run 2:
`CASES="quick-gpu:1000 quick-gpu:2000 quick-gpu:3000 widget-gpu:5000"`. Qt Quick comes from QUICK6's unpacked Debian
Qt 6.8.2 (`/data/bench-scratch/aer9706`). Table: `python3 make_tables.py runs` over `raw-pi5.tgz`. Times are
seconds from the injection (CLOCK_BOOTTIME). "Killed" is the supervisor's own record. "Back" is the restarted
process's first presented frame.

| Case | Injection | Frames presented after it (gpu) | Longest kick gap in the stats file (s) | Killed at (s) | Back at (s) |
|---|---|---|---|---|---|
| widget-render | render  |  | 0.50 | 3.00 | 6.42 |
| quick-render | render  |  | 0.50 | 3.00 | 6.48 |
| widget-gpu | gpu 4000 | 36 (counted; no per-frame log in run 1) | 2.84 | none | - |
| widget-gpu-5000 | gpu 5000 | 0 | 0.50 | 2.91 | 6.33 |
| quick-gpu-1000 | gpu 1000 | 89; longest gap 1.31 s | 1.30 | none | - |
| quick-gpu-2000 | gpu 2000 | 46; longest gap 2.61 s | 2.61 | none | - |
| quick-gpu-3000 | gpu 3000 | 2; longest gap 2.00 s | 1.65 | 5.06 | 8.38 |
| quick-gpu | gpu 4000 | 1 (counted; no per-frame log in run 1) | 2.27 | 5.78 | 9.23 |
| pyefis-stop | SIGSTOP  |  | - | 2.76 | 12.8-13.8 (from the grabs) |

No run left a V3D reset or GPU hang in the kernel log (`dmesg.txt` in each run).

### What the pilot sees

Grabs: `grim` of both outputs at scale 0.25, about one every 0.8 s (slower under the GPU load). The strips show the
main output (HDMI-A-2, 1920x1200), each frame labelled with its time from the injection.

**Render stall, widget stack:** the last frame held to +2.6 s, black from +3.4 s, back at +6.7 s with the cue.

![widget render stall](strip-widget-render.png)

**Render stall, Qt Quick:** the same: the frame held to +3.0 s, black from +3.8 s, back at +7.1 s with the Qt Quick
cue.

![Qt Quick render stall](strip-quick-render.png)

**The real pyEfis, SIGSTOP (today's widget stack):** the last frame held to +2.2 s, black from +3.0 s, back between
+12.8 s and +13.8 s with the cue and the startup notice. The bench has no data source, so the flags show failed
throughout. The journal shows the kill at +2.76 s, the new process logging "Starting pyEFIS" at +6.48 s (the 3 s
`RestartSec`), and its frame monitor built at +12.6 s. FHA FMON-1 gives 7.5 s with no PFD on the eglfs Pi; on labwc
today it is about 10 s.

![pyEfis SIGSTOP](strip-pyefis-stop.png)

**GPU load, widget stack at 4000 layers:** a live, slow display, one frame every 2.8 s, never killed. Each frame
lands inside the 3 s.

![widget gpu load](strip-widget-gpu.png)

**GPU load, Qt Quick at 3000 layers:** two slow frames, then killed at +5.1 s.

![Qt Quick gpu load](strip-quick-gpu-3000.png)

## Findings

1. **A render stall looks the same on both stacks.** The frame freezes, the screen goes black 3 s later, and the
   window returns about 3.5 s after that (the stand-in's restart; pyEfis's own boot adds about 7 s). The Qt Quick
   window came back with its FREEZE MONITOR OFF cue, as the widget one does.
2. **Under GPU load, Qt Quick trips sooner than the widget stack.** The widget stack was killed only when a single
   frame passed 3 s (5000 layers). At 4000 layers it ran at 2.8 s a frame and stayed up. Qt Quick ran at 1.3 s a
   frame (2000 layers, gaps to 2.6 s) and stayed up, but at about 2 s a frame (3000 layers) it was killed, with no
   "presented no frame" warning in its journal. So the new present check did not fire; the GUI thread itself was
   blocked for 3 s. The likely cause: under the threaded loop, the GUI thread waits at sync for the render thread,
   which is itself waiting on the GPU for the frame before, so one wait can span more than one GPU frame. This is a
   likely reading, not a measured one.
   - What the pilot would see: a display slowed to about one frame every 2 s is restarted under Qt Quick, and kept
     under widgets.
   - Both stacks treat 3 s without a frame as a freeze. The Qt Quick trip point under a GPU-bound slowdown is lower,
     between 1.3 and 2 s a frame on this load.
3. **The GPU injection did not hang the V3D.** The frames were only slow, and the kernel logged no reset. A true
   GPU hang was not produced. With the render thread blocked behind it, it would look like finding 1.

## Not covered

- A real render thread that runs but presents nothing (a lost swap chain, a frame skipped on every pass) was not
  produced on the Pi. The bench injected stalls only. The CI test cuts `frameSwapped` to stand in for it, and the
  mutation check shows the present check is what catches it.
- No recovery after a lost GPU context.
- No pyEfis screen is in Qt Quick yet, so the Qt Quick row is a stand-in, not pyEfis.
- The grabs are about 0.8 s apart, so the freeze and black intervals read to about that. The kill and restart times
  come from the supervisor's state file and the stand-in's log.
- Only the Pi was measured. The Beelink (X11) was not.

## Files

- `make_tables.py`: the table above, from `raw-pi5.tgz` (`runs/<case>/events.log`, `fm-state.json`,
  `frame_monitor_stats.json`).
- `sheet.py`: the strips. Commands:
  `python3 sheet.py runs/widget-render strip-widget-render.png -2 10` (and the same for `quick-render -2 10`,
  `widget-gpu -2 12`, `quick-gpu-3000 -2 12`, `pyefis-stop -2 17`).
- `raw-pi5.tgz`: every run's log, state, stats, journal and kernel log, plus both runner logs. The grabs themselves
  are not committed, only the strips made from them.
