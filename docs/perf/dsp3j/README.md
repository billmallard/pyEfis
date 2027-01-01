# DSP3j: which hardware runs two displays at an adequate frame rate

Pi 5 and Beelink (Intel N150), measured against one pass line on 2026-12-24.
Backlog item DSP3j, [pyEfis#984](https://github.com/billmallard/pyEfis/issues/984), board AER-8845.
Harness: `tools/dual_display_bench.py` (+ `.sh`, `_matrix.sh`), tested in
`tests/tools/test_dual_display_bench.py`. Raw data: `raw-pi5.tgz`, `raw-beelink.tgz`.
Every table: `tables.md`, built from `summary-*.json` by `make_tables.py`.

## The pass line (approved by Bill, 2026-12-24)

Over 90 s on a moving 20 Hz feed. FAA figures are guidance, not a certification claim.

| | Floor (fail below) | Target |
|---|---|---|
| Attitude, heading and air data, either display (AC 23-1311-1C 19.0 b) | 15 updates/s | 25 |
| Moving map on the second display | 5 updates/s | 10 |
| GUI timer gap, p95 (AC 25-11B, soft-control response) | 250 ms | 100 ms |

How each line was read:

- **A display's update rate is the repaint rate of its slowest attitude, heading or air-data instrument**, not its window's frame count. FIX keys arrive one at a time, so a window flushes many partial repaints per feed tick. The Beelink's six-pack window flushed 56 times a second while its attitude indicator repainted 13 times.
- **Main display:** attitude = the SVS's own frames (`SVSRenderer.paint_frame` calls). Air data and heading = the slowest of the airspeed tape, altimeter tape and HSI.
- **Second display:** six-pack = the slowest of AI, airspeed, altimeter, HSI, heading, VSI and turn coordinator. Map = the moving map's paints. Engine page = the slowest changing bar or arc gauge, per instance. **The engine page is judged under the 15 Hz attitude line** (it is the page used to set power).
- **A gauge that repaints only when a FIX value changes cannot exceed the feed rate.** At 20 Hz the 25 target cannot be shown on those gauges. They are marked `floor*` (floor met, target not testable), never `target` and never `fail` on that account. Only the SVS (interpolated on its own 30 Hz clock) and the map can show their targets. The 50 Hz feed run measures capacity beyond that.
- **Each configuration ran twice.** Tables show min-max. A configuration is judged on its worst repeat.
- **Timer gap:** a 10 ms `PreciseTimer` on the GUI thread (the moving map probe's interval). Every gap is kept, so the p95 is exact over the run. With two processes, the worse of the two GUI threads counts.

## The answers

### 1. Can the Pi 5 meet the pass line with two displays?

**No, not as it is, and not with any change measured here.** It also fails with **one** 1920x1200 display.

| Pi 5, labwc, full 20 Hz feed | SVS /s | Main air data /s | 2nd display /s | Gap p95 ms |
|---|---|---|---|---|
| One display 1920x1200 | 9.8-12.6 (0.65x floor) | 9.4-11.7 | - | 244-324 |
| One display 1280x800 | 15.8-19.3 (floor met) | 14.3-14.6 (fail) | - | 186-208 |
| Two displays, six-pack 1920x1080 | 6.7-7.6 (0.45x) | 9.6-10.2 | 3.4-3.8 (0.23x) | 433-536 |
| Best change: one main flush per SVS frame | 7.0-7.3 | 7.0-7.3 | 7.0-7.3 | 174 |
| Best change for the 2nd display: its own process | 3.8-5.1 | 8.2-9.5 | 19.5-19.8 (floor*) | 772-982 |

- **No size meets the floor.** The best two-display result on the Pi is a 1280x800 main display: SVS 11.9-14.3, six-pack 6.0-7.2.
- **Every flush-pacing change moves frames between displays but adds none.** One flush per SVS frame doubles the six-pack (3.6 to 7.1) and cuts the gap p95 from about 480 to 174 ms, but leaves the SVS at 7.
- **The second display as its own process starves the PFD on the Pi.** The six-pack reaches the feed's 20 Hz, but the SVS falls to 3.8-5.1 and the gap p95 rises to 0.8-1.0 s.
- **Touch to first frame:** median 229 ms on the Pi with two displays, worst 368 ms. That worst case is over the 250 ms line.
- **What would be needed** is an architectural change to how the SVS reaches the GPU (answer 3), not tuning. None was tried here.
- **Compared with DSP3h (AER-8754):** DSP3h read SVS 12-13 for two windows on labwc. Here, with DSP3h's own 13-key feed, the SVS reads 7.8-9.9. The probe's timing costs about 10% (`x-timingoff`: 7.9 against 7.6). The rest of the difference is **not explained**. Candidates: DSP3h used a full-screen second window and a different dev commit, and the Pi ran at 75-80 C today. Both studies agree that the Pi fails the floor with two displays.

### 2. How much does second-display resolution matter?

**Less than what the second display shows and how many FIX keys are moving.** Main display 1920x1200, six-pack second display, full feed:

| Second display | Pi 5 SVS | Pi 5 six-pack | Beelink SVS | Beelink six-pack |
|---|---|---|---|---|
| none | 9.8-12.6 | - | 29.9-30.2 | - |
| 1920x1080 | 6.7-7.6 | 3.4-3.8 | 25.8-26.1 | 13.2-13.3 |
| 1280x720 | 8.1-8.2 | 4.1 | 28.0-28.8 | 14.0-14.6 |
| 1024x600 | 7.8-10.9 | 3.9-5.5 | 29.1 | 14.4 |
| 800x480 | 8.7-11.0 | 4.4-5.5 | 29.9-30.4 | 14.8-15.0 |
| 480x480 | 8.5-10.8 | 4.3-5.4 | 29.6-29.7 | 14.6-14.7 |

- **Largest second display that meets the floor, one process, full feed:** none on either bench. The Beelink's 800x480 reaches 15.0 on one repeat and 14.8 on the other, so it fails on the worst repeat.
- **Pi:** going from 1920x1080 to 1024x600 or smaller gains 1-3 SVS frames/s and 1-2 on the six-pack. The Pi's spread between repeats is that large too.
- **Beelink:** 1920x1080 to 800x480 gains 4 SVS frames/s and 1.7 on the six-pack.
- **The main display's size matters more on the Beelink.** With a 1280x800 main display and a 1920x1080 six-pack, the six-pack makes the floor (15.5-15.6) and the SVS holds 30-31. On the Pi the same layout gives 6.0-7.2.
- **Content matters most.** A full-screen moving map on the Beelink's second display halves the main SVS (26 to 16). Main air data falls to 14.1 (fail), and the map draws 7.7 (floor met, target 10 missed). On the Pi: SVS 7.2-8.8, map 3.6-4.4 (fail).
- **The engine page** costs about the same as the six-pack: Beelink 14.6-14.8 (fail by a hair), Pi 6.8-7.0.
- **Feed breadth:** with DSP3h's 13 attitude keys instead of all 36 keys, the Beelink's six-pack at 1920x1080 reaches 15.2-15.4 and meets the floor. The engine keys alone cost it about 2 updates/s.
- **Target (25):** not testable on a feed-driven gauge at a 20 Hz feed (see the pass line). The SVS meets it on the Beelink in every one-process configuration except the map.

### 3. What is the limit?

**On both benches the first limit is our own code. On the Pi, a hardware and driver limit sits right behind it.**

What it is not:

- **Not CPU cores.** System CPU is 25-33% of four cores on both benches. One thread does the work and the other cores are mostly idle.
- **Not GPU saturation.** Pi GPU (V3D, DRM fdinfo engine time) is 40-68% busy, Beelink 17-30%. Clocks held: Pi 2.4 GHz CPU and 960 MHz V3D, no throttle bits in any run except the memory-load runs. Beelink 2.6-2.9 GHz.

What it is:

- **One GUI thread does every widget's painting and every window's flush.** It is inside event processing 90-96% of the wall clock in every configuration. Breakdown, two windows (exclusive ms per s): painting 545-560, window flushes 238-257, FIX value updates (queued calls) about 90, timers 2-18.
- **Readouts flush the window between SVS frames: the "two redraws per SVS frame".** Each FIX key arrives on its own, and the readouts and tapes it touches request their own flush. The main window therefore flushes about twice per SVS frame: Pi 21-30 flushes/s at an SVS of 7-13, Beelink 50-59 at 26-30. Every flush of a window holding a QOpenGLWidget composes and swaps the whole window. The explanation is in the per-class paint counts: `NumericalDisplay` repaints at the window's flush rate (about 59/s on the Beelink with a 20 Hz feed). The redraw is avoidable. With one main flush per SVS frame, the Beelink's single display goes from 0.90 to 0.74 busy, the gap p95 from 95 to 43 ms, and air data from 21 to 26-28. Nothing is lost on the SVS.
- **The per-key update path does not scale.** At a 50 Hz feed of the same 36 keys, the Beelink's SVS falls from 26 to 6 and the Pi's from 7 to 0.7, with an 8-12 s gap p95 on the Pi.
- **On the Pi, the GUI thread waits on the GPU.** It is busy 91-96% of the time but on the CPU only 49-68%, so 30-45% of its busy time is blocked. The diagnostic run (`z-diag`, paint time per widget class) puts the wait in the SVS's GL draw. `SVSRenderer.paint_frame` holds the Pi's GUI thread for 188-255 ms per second, 20-25 ms per SVS frame. On the Beelink the same call costs about 1 ms per second. CPU and GPU take turns instead of overlapping, which is why neither is saturated. Flush pacing cannot remove this: one flush per SVS frame left the Pi's SVS at 7.
- **Memory bandwidth.** Two `numpy` copy threads move 7.4 GB/s on the Pi and 26-30 GB/s on the Beelink.
  - On the Pi, that load on two spare cores **froze pyEfis's GUI thread for 98 s, the whole load window, on both repeats.** The freeze supervisor was still in its start-up grace, so no kill followed. That is by design, but the stall is a finding in its own right.
  - On the Beelink the same load cut the SVS to 4-10. The CPU turbo'd to 3.1 GHz while the iGPU dropped to about 10 MHz: the N150 shares one package power budget between CPU and GPU. So that run measures power sharing as much as bandwidth.
- **Not vsync.** Swap interval 0 changed nothing on the Beelink (25.8 against 25.8). On the Pi it added 1 SVS frame/s, within its repeat spread.

### 4. Does the Beelink pass the same test, and by what margin?

**One display: yes. Two displays as they are: no, by 12% on the six-pack. Two displays with a named change: yes.**

| Beelink N150, X11 (margin = worst repeat / floor) | SVS /s | Main air /s | 2nd display /s | Gap p95 ms | Verdict |
|---|---|---|---|---|---|
| One display 1920x1200 | 29.9-30.2 (2.0x, target) | 20.7-20.9 (1.38x, floor*) | - | 93-95 (target) | **pass** |
| Two displays, six-pack 1920x1080, full feed | 25.8-26.1 (1.72x) | 17.5-17.6 (1.17x) | 13.2-13.3 (**0.88x**) | 104-109 | **fail** |
| Same, DSP3h's 13-key feed | 29.8-29.9 | 18.5-18.9 | 15.2-15.4 (1.01x) | 79 | pass (floor) |
| Second display as its own process | 30.1-30.6 (2.0x) | 19.7-20.9 (1.31x) | 19.7-20.0 (1.31x) | 107-109 | **pass (floor)** |
| One main flush per SVS frame | 22.5-23.0 (1.50x) | 22.3-22.7 | 17.0-17.1 (1.13x) | 61 | pass (floor) |
| Main flushes capped at 30/s | 21.1-21.4 (1.41x) | 21.0-21.3 | 17.5-17.8 (1.17x) | 62-63 | pass (floor) |
| Moving map as the second display | 15.9-16.2 (1.06x) | 14.1-14.2 (**0.94x**) | 7.7 map (1.54x) | 190-193 | **fail** (main air data) |
| Engine page as the second display | 27.3-27.9 | 18.4-18.5 | 14.6-14.8 (**0.97x**) | 98-103 | **fail** |

- **The Beelink's second output was forced on without a monitor.** `echo on` to the HDMI-A-2 connector status and a 1920x1200 mode added with `xrandr`; the pipe ran enabled at 59.95 Hz. Its layout matched the Pi exactly: main 1920x1200, second 1920x1080. No FIELD row is needed to move the monitor.
- **Touch to first frame**, two displays: median 38-78 ms, worst 94 ms.

### 5. Which hardware do we recommend?

| Computer | Displays (main + second) | Floor | Target | Worst margin over floor | Basis |
|---|---|---|---|---|---|
| Pi 5 (8 GB, labwc) | 1920x1200 | **no** | no | SVS 0.65x | measured |
| Pi 5 | 1280x800 | **no** (air data 14.3) | no | air 0.95x | measured |
| Pi 5 | 1920x1200 + any six-pack 480x480 to 1920x1080 | **no** | no | 2nd 0.23-0.29x | measured |
| Pi 5 | any two displays, any change tried | **no** | no | best SVS 0.79x (1280x800 main), 0.58x at 1920x1200 | measured |
| Beelink N150 | 1920x1200 | **yes** | SVS yes; air data not testable at 20 Hz; gap yes | air 1.38x | measured |
| Beelink N150 | 1920x1200 + six-pack 1920x1080, one process | **no** | no | 2nd 0.88x | measured |
| Beelink N150 | 1920x1200 + six-pack 1920x1080, second display as its own process | **yes** | SVS yes; gap no (107-109 ms) | 1.31x | measured |
| Beelink N150 | 1280x800 + six-pack 1920x1080, one process | **yes** | SVS yes | 1.03x | measured |
| Beelink N150 | 1920x1200 + moving map or engine page | **no** | no | 0.94x / 0.97x | measured |
| Beelink N150 | second display as its own process, map or engine page | unknown | unknown | - | **not measured** (inferred likely, untested) |
| N100, N200, N97, other N-series; CM5; Onlogic, Compulab; any discrete GPU | any | untested | untested | - | **untested** |

- **One display:** an N150-class box. The Pi 5 does not meet the floor at 1920x1200 with today's code.
- **Two displays:** an N150-class box, with the second display as its own pyEfis process (or the main display at 1280x800). The Pi 5 is not recommended for two displays.
- **Minimum spec, only as far as measured:** four x86 cores at up to 3.6 GHz, a Gen12 Xe-LP iGPU on Mesa `iris`, and memory moving about 26-30 GB/s in a two-thread copy. The N150 meets the floor for one display with margin and for two only with a change. **Nothing below it was measured, so no lower bound is claimed.** The Pi 5 is below the line. Whether it is the CPU, the GPU driver path or the memory is answered in 3 only as far as the stalls go.

## Method

- **Same code on both benches:** pyEfis source from `dev` 4e8bc155 (the branch only adds tools and docs), run from a scratch checkout on each bench. The benches' own checkouts and configs were untouched.
- **Same config:** the Pi 5's live config tree, copied 2026-12-24 (`base-config-pi5-20261224.tgz`, sha256 `263f42fe...`), turned into one variant per window size by `build_config.py`.
  - Main screen `MAP_CTL_TEST`: SVS, moving map, tapes, HSI, tab section.
  - Second-display screens: `SIXPACK`; `MOVING_MAP` (the main screen's map, alone); `ENGINE` (stock EMS without its attitude include, so no second SVS).
  - Tones off on both benches (the Pi's live config already has them off).
  - Data: each bench's `/data/makerplane-data` (the same terrain tile for the route, N34W120).
- **Feed:** `dual_display_bench.py feed` at 20 Hz over netfix, from 30 s before measuring to the end.
  - Default, 36 keys: attitude, position and air data, plus 23 engine keys so the engine page moves.
  - `FEED_KEYS=attitude`: DSP3h's 13 keys.
  - Route: south-west from KSBA at 120 kt, turning 10 deg/s, rolling plus or minus 20 deg.
- **Benches:**
  - **Pi 5** 8 GB, Cortex-A76 at 2.4 GHz (`ondemand`), V3D 7.1. labwc 0.9.2 (DSP3i's stack). Qt 6.8.2, PyQt 6.9.0, Python 3.13.5. Main window on HDMI-A-2 (Dell 1920x1200), second on HDMI-A-1 (1920x1080). Placed by two window rules matching the windows' titles. Qt's client-side decorations off.
  - **Beelink** "AZW MINI S", Intel N150 (`intel_pstate`/`powersave`), Mesa `iris`. Xorg with its normal no-page-flip setting, no window manager. Qt 6.8.1, PyQt 6.8.0, Python 3.12.3. Main on the forced HDMI-2 at 1920x1200, second on HDMI-1.
- **Windows:** sized, not full screen. A control showed full screen and sized measure the same (Pi 9.2-10.1 against 9.8-12.6; Beelink 29.7-29.9 against 29.9-30.2).
- **Matrix:** 18 configurations, then an extra pass of 9 more (the redraw experiments, the attitude-only feed, the corrected two-process run, touch, full screen and the diagnostic run). Each twice, interleaved by pass. 60 runs per bench, all `RESULT ok`.
- **In-process counting, not py-spy:** every event the GUI thread handles is timed in `QApplication.notify`, keeping exclusive time by event type and receiver class. That accounts for frames, paints per class and instance, GL compose+swap (QOpenGLWidget `aboutToCompose` to `frameSwapped`), the SVS's own frames and every timer gap. A 1 Hz sampler outside the process recorded clocks, temperature, throttle bits, system CPU, the display server's CPU and GPU, and fixgw's CPU.
- **Probe overhead:** about 10% of SVS frames on the Pi and 6% on the Beelink (`x-timingoff`). Absolute numbers are therefore slightly pessimistic. Comparisons within a bench are unaffected.
- **Throwaway changes** are probe switches (`DDB_MAIN_SYNC_SVS`, `DDB_MAIN_CAP_FPS`, `DDB_SECOND_CAP_FPS`, a second process). Nothing in pyEfis changed.
  - The caps swallow a window's update request and re-post it when the interval has passed. A capped window therefore drops some feed ticks: a 15/s cap on the six-pack gave 10-11, not 15.
- **Touch:** a uinput direct-touch device tapped two tabs of the main display's tab section six times per run. Latency runs from the tap's injection to the end of the first flush that repainted the touched widget.
  - The widget under the tap resolved as the tab page (`FlightPlan`), which also repaints on its own. "First changed frame" here is the first flush that repainted that widget, not proof that the tab switched.

## What was not covered

- **Not measured:** a second display as its own process showing the map or the engine page; a Pi 5 at other GPU clocks; any third computer.
- **No photon-level latency** (no camera). Touch latency is injection to buffer swap.
- **The Pi's memory-load runs** have no steady-state records: the GUI thread was stalled for the whole run. Their numbers come from the supervisor's stats and the gap probe.
- **The Pi's first two-process run (`x-2proc`) is invalid and excluded.** Both processes' windows had the same title, so labwc stacked them on one output and the hidden one throttled to 5% busy. `y-2proc` is the corrected run.

## Reproduce

```sh
# on a bench, in a scratch checkout of this branch, pyefis.service stopped, a display server up
python3 docs/perf/dsp3j/build_config.py <base config dir> <cfg out>
BENCH=pi5 MAIN_OUT=HDMI-A-2 SECOND_OUT=HDMI-A-1 CFG=<cfg out> OUT=<runs> \
  REPO=$PWD PY=<pyEfis venv python> SERVER=labwc \
  DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1" \
  flock -w 900 /tmp/pyefis-bench.lock sh tools/dual_display_bench_matrix.sh 2
python3 tools/dual_display_bench.py summarize <runs>/* --json summary.json
python3 docs/perf/dsp3j/make_tables.py summary-pi5.json summary-beelink.json > tables.md
```

On labwc, add `<windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>`, and the same for `DDB-SECOND` on HDMI-A-1, to `rc.xml`. On the Beelink: `DISPLAY_ENV="DISPLAY=:0 QT_QPA_PLATFORM=xcb"`, `SERVER=Xorg`, an X server holding `:0`, and HDMI-2 forced on as in answer 4.

## Benches: every change, and the restore

- **Beelink:**
  - `pyefis.service` was stopped, and a transient `ddb-x` X server held `:0`.
  - HDMI-A-2 was forced `on` with an added 1920x1200 mode.
  - Restored at 18:44Z: X stopped, connector back to `detect` (reads `disconnected`), `pyefis.service` active with no restarts and the freeze monitor armed, `~/.bench-session` removed.
- **Pi:**
  - `pyefis.service` was stopped; labwc stayed up.
  - `~/.config/labwc/rc.xml` gained the two title rules, backed up first.
  - Restored at 18:46Z: `rc.xml` back from its backup, labwc reconfigured, `pyefis.service` active under labwc with no restarts and the monitor armed, `~/.bench-session` removed.
- **Both:** no package was installed or removed. Every probe ran with a scratch `XDG_STATE_HOME`, so the live freeze-monitor state file was never written. Scratch files stay under `~/bench-scratch/aer8845/`.
