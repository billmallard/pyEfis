# GPUSPLIT1: where the Pi 5's GPU time goes, and whether 30 frames a second fits at 1920x1200

Backlog item GPUSPLIT1, [pyEfis#1161](https://github.com/billmallard/pyEfis/issues/1161), board AER-9463, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-30 on `dev` `d8668f03` (GLFIN1,
AIGLYPH1, MAPPAINT2, HSIPAINT1 and COMPOSE1 merged); this branch adds only the harness probe, the switches and this
record. FRAME1's configuration, feed and method (`docs/perf/frame1`). Every table: `tables.md`, built by
`make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz`. Those hold every run's probe, sampler, journal and per-job
GPU summary (`gputrace.txt.json`); the raw kernel traces are in `raw-pi5-traces.tgz` for three runs (`base-r1`,
`off-svs-r1`, `six-r1`; 2.5 MB each uncompressed). The rest, and the full-frame grabs, stayed on the Pi under
`/data/bench-scratch/aer9463/runs`.

## The answer

**One 1920x1200 display at 30 frames a second is not within reach of the Pi 5's GPU as pyEfis draws today, and only
just within reach with any one lever.** Today's frame takes **45.7 ms of GPU time**; 30/s allows 33.3 ms. The Pi now runs 21.5 SVS frames
a second **because the GPU is full**: pyEfis keeps it busy 981 ms of every second.

**Two levers together bring it within reach with margin.** Each changes the picture a little:

| What it takes | GPU ms per frame | GPU ceiling | What the pilot sees |
|---|---|---|---|
| dev today | 45.7 | 21.9/s | - |
| the terrain's ground texture off (`terrain_texture: 0`, an existing option) | 35.2 | 28.4/s | the terrain loses its fine mottling; facets, colours and haze unchanged |
| 4x MSAA off (`msaa_samples: 1`) | 32.6 | 30.7/s | stair-stepped terrain edges, coast and horizon |
| texture and grid off | 33.8 | 29.6/s | no mottling, no near-field grid lines |
| MSAA off + the SVS drawn at 0.7 scale and scaled up | 25.4 | 39/s | soft terrain, its edges not antialiased |
| **all four: MSAA off, SVS at 0.7, texture and grid off** | **19.5** | **51/s** | the three effects above together |

No single lever reaches 33.3 ms with margin; MSAA off alone reaches 32.6, 0.7 ms inside the budget, on this scene.

**On two displays** (the six-pack on a second 1920x1080 display) the GPU ceiling is about 19-20/s today: the main
display's frame plus 3.3 ms of compositor time for the second window. With all four levers it is 22.7 + 3.1 =
25.8 ms, **a GPU ceiling of 39/s on two displays**.

**The GPU is not the only limit.** The GUI thread is 98% busy in every run here; with the GPU's load cut, the frame
rate rose only to 22-25/s (24.4/s with all four levers; 14.0/s on two displays). 30/s on the Pi needs GUI-thread work too
(FRAME1's follow-ons). At 1600x1000 the whole frame takes 32.9 ms and the Pi reaches 27.6/s; at 1280x800 it holds the
30/s clock with the GPU 64% busy.

## 1. Is 43 ms right on today's dev?

| Pi 5, one 1920x1200 display, full 20 Hz feed | Value | Spread (4 repeats) |
|---|---|---|
| SVS frames per second | 21.5 | 20.9-21.9 |
| pyEfis GPU busy, union of the queues | **981 ms/s** | 974-987 |
| the same as fdinfo counts it (bin + render summed) | 1082 ms/s | 1068-1093 |
| bin and render busy at the same moment (counted twice by the sum) | 100 ms/s | 95-105 |
| **GPU ms per SVS frame (union)** | **45.7** | 45.1-46.5 |
| GPU ms per SVS frame by fdinfo's sum | 50.4 | |
| GPU frame-rate ceiling (1000 / 45.7) | **21.9/s** | |
| The desktop compositor (labwc) | 0 ms/s: the full-screen window is scanned out directly | |
| GPU clock / throttle | 960 MHz; across all measured runs the soft temperature limit was set in 51% of samples (72-85 C) | |

- **How busy time is counted.** The V3D has a bin queue (geometry) and a render queue (pixels), and it bins the next
  job while it renders this one. The kernel's fdinfo gives each queue's busy time; their sum counts those moments twice
  and overstates the GPU's time by 10% here (FRAME1's 67% was that sum). This record times every job from the
  kernel's own v3d tracepoints (start and end of each bin, render and TFU job, `dual_display_bench.py gputrace`), owns
  it to the process that submitted it, and counts the union of the intervals: a moment when any queue is busy counts
  once.
- **43 ms was close, for a different reason.** FRAME1's 43 ms was fdinfo's sum at 15.5/s with the GPU 67% busy. Today
  the GUI thread no longer waits in `glFinish` (GLFIN1), the frame rate is 21.5/s, and the GPU is full: 45.7 ms of
  union time per frame, 50.4 by the sum. **The GPU, not only the GUI thread, now sets the one-display rate:** 1000 /
  45.7 = 21.9/s against 21.5 measured.
- **Two displays:** pyEfis 49.5 ms per frame at 13.6/s, plus labwc's 3.3 ms per frame composing the second window
  (`pi5-six`). The GPU is 71% busy there, so the GUI thread sets that rate; the GPU ceiling for two displays is
  1000 / (45.7 to 49.5 + 3.3) = **19-20/s**. (The pyEfis part is 45.7 when the GPU is full, because bin and render then
  overlap; 49.5 when it is not.)
- **The throttle flag costs under 1%.** The Pi's soft temperature limit (80 C) caps the CPU clock, not the GPU's: the
  V3D read 960 MHz in every trace (the 1 Hz `vcgencmd` sampler dipped to 909-955 MHz in a few runs; `tables.md` has
  each run's). The one base repeat without the flag (r3, 76 C) read 45.1 ms against 45.6-46.5.
- **The trace does not perturb the run:** a run without it read 21.6/s, inside the traced runs' 20.9-21.9.

## 2. Where it goes

Pi 5, 1920x1200, GPU ms per SVS frame. pyEfis submits exactly two GPU jobs a frame (21.6 of each a second in `base-r1`): **the AI's
render pass** (the SVS and every AI symbol, drawn into the AI's 4x MSAA surface, 1248x1200, and resolved as the tiles
are stored) and **the main window's compose** (Qt draws the raster backing store and the AI's texture into the
1920x1200 window). Nothing else in the window touches the GPU: the tapes, HSI, map and text are raster-painted on
the CPU and reach the GPU only as the compose's texture.

| Job | Render ms | Bin ms | Per frame |
|---|---|---|---|
| AI render pass (SVS + symbology, 4x MSAA) | 39.3 | 5.3 | 44.5 |
| Main window compose | 5.4 | 0.2 | 5.6 |
| bin running beside render (counted once) | | | -4.6 |
| **Total (union)** | | | **45.5** (this repeat; 45.7 over four) |

By difference, one part switched off at a time (`switches.py`; two repeats each where shown in `tables.md`):

| Part | Its cost, ms per frame | How it was measured |
|---|---|---|
| **SVS terrain** | **23.5** | terrain mesh not drawn |
| of it: the terrain's fragment shading | 20.8 | the terrain's shader replaced by one flat colour |
| of that: the ground texture's noise | 10.6 | `terrain_texture` 0 (the shader skips its three noise octaves) |
| of that: the world grid | 1.9 | `terrain_grid` 0 |
| of it: geometry (vertex, bin), sky | 2.7 | the rest |
| SVS overlays (water, roads, runways, obstacles, flags, traffic) | 1.2 | all overlays off; water, roads and runways one at a time each read within noise (-0.5 to -1.5) |
| **The whole SVS** | **25.2** | SVS draw off |
| **4x MSAA**, including its resolve | **13.1** | `msaa_samples: 1`; the resolve happens as the AI's tiles are stored, inside the same job, so it cannot be timed apart |
| AI symbology through Qt's GL painter | **0 with the SVS on (-0.7); 11.1 with it off** | AI.terrain_only (ladder, horizon line, every paintEvent overlay hidden) |
| An empty AI pass (4x MSAA surface, background, store) | 6.3 | SVS and symbology both off |
| Main window compose | 3.2 | when nothing else runs beside it (5.6 when the next frame bins beside it) |
| The second window (six-pack, 1920x1080) | 3.3, all in the compositor | pyEfis submits no job for it: it is a raster window, and labwc composes it |
| Desktop compositor, one display | 0 | direct scanout |

**Do the parts add up?** Taken one at a time from the whole frame, SVS 25.2 + symbology -0.7 + what is left with
both off 9.5 (the empty pass 6.3 and the compose 3.2) = 34.0 of 45.7 ms: **11.7 ms is left over**, about the
symbology's cost with the SVS off (11.1). The symbology costs 11 ms of GPU time in a frame without the SVS and nothing
measurable in a frame with it. Removed in the other order, the SVS costs 36.9 ms. Inside the SVS the parts do add up:
terrain 23.5 + overlays 1.2 = 24.7 of 25.2. Why the two do not add is **not explained here**: the V3D's own performance
counters (not read in this study) would show whether the symbology's work hides under the terrain's per tile. What it
means in practice: **making the AI's symbology cheaper buys nothing while the SVS is drawn.**

## 3. How it scales with pixels

Same scene, same 16:10 aspect (so the same field of view: the terrain's horizontal FOV follows the AI's aspect), main
window 1920x1200, 1600x1000 and 1280x800.

![GPU ms per frame against window size: a straight line, 2.2 ms plus 19.0 ms per megapixel](captures/pixel-curve.png)

| Window | Mpx | SVS/s | GPU busy ms/s | ms per frame | of it SVS | of it the rest |
|---|---|---|---|---|---|---|
| 1920x1200 | 2.30 | 21.5 | 981 | 45.7 | 25.2 | 20.6 |
| 1600x1000 | 1.60 | 27.6 | 907 | 32.9 | 18.9 | 14.1 |
| 1280x800 | 1.02 | 29.9 (the 30/s clock) | 641 | 21.5 | 12.8 | 8.7 |

- **Almost all of it follows pixel count:** a straight line, **2.2 ms + 19.0 ms per megapixel** of window (residuals
  under 0.4 ms). The SVS part is 3.1 ms + 9.7 ms/Mpx; everything else is 9.3 ms/Mpx with no fixed part.
- **30/s fits the GPU up to about 1.64 Mpx**, about 1620x1010 at this aspect, as pyEfis draws today.
- The fixed part (geometry, setup) is small, so a smaller window or fewer pixels drawn is the strongest lever there is.

## 4. The levers

Each tried on this branch through `switches.py` (nothing merged), two repeats unless marked. Captures: the aircraft held still
(parked feed), grim of the live output; the detail is the coast at the horizon, 2x nearest-neighbour.

| Lever | GPU ms per frame | Saves | SVS/s | What it does to the picture |
|---|---|---|---|---|
| dev (4 repeats) | 45.7 | - | 21.5 | - |
| `msaa_samples: 1` (2 today, which the V3D grants as 4) | 32.6 | 13.1 | 25.6 | stair-stepped terrain silhouettes, coast and horizon; symbology lines lose antialiasing |
| the SVS at 0.7 scale, scaled up; symbology full size | 37.6 | 8.1 | 21.0 | terrain slightly soft, edges still antialiased by the 4x pass |
| the SVS at 0.5 scale | 30.9 | 14.9 | 21.3 | terrain visibly blocky at the coast and on thin features |
| ground texture off (`terrain_texture: 0`) | 35.2 | 10.6 | 23.1 | the terrain's fine mottling gone; facets, colour bands and haze unchanged |
| world grid off (`terrain_grid: 0`) | 43.9 | 1.9 | 21.6 | the near-field grid lines gone |
| texture and grid off | 33.8 | 12.0 | 22.4 | both |
| MSAA 1 + SVS at 0.7 (one repeat) | 25.4 | 20.4 | 25.2 | soft terrain, stair-stepped edges |
| **MSAA 1 + SVS at 0.7 + texture and grid off** | **19.5** | **26.3** | 24.4 | all of the above |
| the same, with the six-pack second display (one repeat) | 22.7 + 3.1 compositor | | 14.0 | |
| *Sizing only:* flat terrain shader | 24.9 | 20.8 | 24.1 | no shading at all; shows what the shader costs |
| *Sizing only:* no terrain behind the tapes and HSI | 41.4 | 4.3 | 22.7 | **changes the look today**: the tapes and HSI are 30% opaque in this config, so the terrain shows through them |

![The AI at half size under each lever](captures/levers-ai.png)

![The coast at the horizon, 2x nearest-neighbour, under each lever](captures/levers-detail-2x.png)

- **The terrain's fragment shader is the biggest single cost** (20.8 of 45.7 ms). Half of it is the ground
  texture: three octaves of value noise per pixel, in highp, which the existing `terrain_texture` option already
  turns off (10.6 ms). A cheaper texture (one octave, or a small tiling noise texture looked up instead of hashed)
  would keep most of the look for part of that cost; not tried here.
- **`msaa_samples: 2` is 4x on the V3D**, which supports only 4x MSAA: the journal prints `SVS GL surface MSAA samples:
  4`. The default's comment ("2x ... terrain fill cost roughly halves") was written for other GPUs.
- **Hidden pixels:** nothing over the AI is opaque in this config (tapes 30% background, HSI and trend tape
  `bg_opacity: 30`), so there are no hidden pixels to skip. If they were made opaque, skipping the terrain behind them
  would save 4.3 ms. That is a look decision.
- **The frame rate did not follow the GPU savings all the way:** the GUI thread is 98% busy in every run (83% on CPU
  at dev, 88-89% with the levers), so it caps the rate at about 25/s with the GPU's load cut. The reduced-resolution
  lever adds GUI-thread time in this sizing patch (paints 610 ms/s against 530).

## 5. The Beelink

Same code, configs, feed and switches (`bl.sh`). Beelink N150 (Intel graphics, Mesa iris), X11, main window
1920x1200 on a forced HDMI-2. No per-job trace there: GPU time is the fdinfo counters (pyEfis's own; the X server's
through the root sampler). The Intel driver reports one render engine here, so there is no queue overlap to correct.

| Beelink | SVS/s | pyEfis GPU ms/s | ms per frame | X server ms per frame | Part's cost (base minus this) |
|---|---|---|---|---|---|
| dev (2 repeats) | 30.3 | 428 | 14.1 | 1.0 | - |
| SVS off | 30.3 | 259 | 8.6 | 1.5 | 5.6 |
| terrain off | 30.3 | 283 | 9.4 | 1.5 | 4.8 |
| SVS overlays off | 30.3 | 426 | 14.1 | 1.1 | 0.0 |
| AI symbology off | 30.3 | 420 | 13.9 | 1.1 | 0.2 |
| SVS and symbology off | 30.3 | 231 | 7.6 | 1.5 | 6.5 |
| `msaa_samples: 1` (2 is a real 2x here) | 30.3 | 414 | 13.7 | 1.2 | 0.4 |
| six-pack second display | 24.1 | 399 | 16.6 | 1.6 | |
| 1600x1000 | 30.3 | 404 | 13.4 | 0.9 | |
| 1280x800 | 30.3 | 338 | 11.2 | 0.7 | |

- **The Beelink's GPU is never the limit.** It holds the 30/s frame clock in every configuration, with its render
  engine 23-43% busy. FRAME1 found the same on the CPU side: the Beelink runs our code at 30/s with the GUI thread
  87% busy.
- **Its busy time is not work at a fixed clock, so do not divide it into the Pi's.** The Intel GPU lowers its clock
  when lightly loaded: the 1 Hz sampler read means of 76-237 MHz (of 1000 MHz maximum; the samples include idle zeros),
  and lower with fewer pixels to draw. A smaller part therefore runs at a lower clock and takes longer than its work
  alone would, which is why the "rest" (7.6 ms) is large and the sizes barely change the ms. What does compare: the
  Beelink draws the same frame at 30/s with its GPU idle most of the time and well below its top clock, where the Pi's
  GPU is full at 960 MHz and 21.5/s.
- **The same ranking holds:** the terrain is the SVS's cost (4.8 of 5.6 ms), the SVS overlays and the symbology cost
  nothing measurable, and 2x MSAA costs little on the Intel part (0.4 ms, at a lower clock), where 4x costs 13.1 ms on the V3D.

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, Mesa 25.0.7 (V3D 7.1), kernel 6.18.29. Main window on HDMI-A-2 (1920x1200, full
  screen), second on HDMI-A-1 (1920x1080). DSP3j's config variants (`main-1920x1200`, `main-1280x800`, and
  `main-1600x1000` built from the first by `pi.sh`). 30 s warm-up, 90 s measured, the 36-key feed at 20 Hz.
- **The GPU trace** (`GPUTRACE=1` in `dual_display_bench.sh`; `dual_display_bench.py gputrace`, run as root): a
  private ftrace instance with `trace_clock=mono` records the v3d events (`v3d_submit_cl_ioctl`, `v3d_submit_cl`,
  `v3d_bcl_irq`, `v3d_rcl_irq`, TFU, CSD, cache-clean and CPU jobs) while the feed flag exists, then is removed. A job
  runs from its `v3d_submit_cl` (written to the queue; the scheduler runs one job per queue at a time) to its
  interrupt. Its owner is the process whose `v3d_submit_cl_ioctl` carried the same render-list address. Jobs are
  grouped by render-list length: jobs into the same kind of target share it (`kinds` in each run's
  `gputrace.txt.json`). `dual_display_bench.py gpujobs` re-reads a raw trace (over the run's measured window when its `.json` sits beside it; checked: `base-r1` reproduces its summary exactly).
- **GL timer queries were not used.** SVSRWY1 (`docs/images/svsrwy1/README.md`) got none through PyOpenGL on either
  driver, and the kernel trace times every GPU job directly.
- **Switches and levers** (`switches.py`, exec'd by the probe through `DDB_PATCH`; pyEfis itself is unchanged):
  `GPUSPLIT_OFF` (svs, terrain, svsover, water, roads, runways, aiover), `GPUSPLIT_MSAA`, `GPUSPLIT_LEVER` (lowres with
  `GPUSPLIT_SCALE`, flat, occlude, notex, nogrid). The lowres and occlude levers are sizing patches, not designs.
- **"ms per frame"** is pyEfis's GPU busy time per second divided by SVS frames per second. Every SVS frame is one AI
  pass and one compose (21.6/s of each).
- **GPU clock** from the clock framework (`fw-clk-v3d`, the rate the driver asked for, sampled by the trace every 0.25 s) and `vcgencmd measure_clock
  v3d` (1 Hz sampler); throttle bits from `vcgencmd get_throttled` (current-state bits). Every run's are in
  `tables.md`.

## What this does not cover

- **Why the symbology's GPU cost vanishes under the SVS** (section 2). Not explained; the V3D's performance counters
  would be the next step.
- **The parts of the AI pass cannot be split inside one tile pass by trace**; inside the pass every number is by
  difference.
- **One scenario:** FRAME1's feed, 4,500 ft near Santa Barbara, turning a full circle every 36 s, so coast, sea and
  hills pass through the view in turn. A mountain scene fills more of the AI with terrain and probably costs more; an
  ocean-heavy one probably less (not measured).
- **The levers' picture effects are shown, not judged**; how the glass looks is Bill's call.
- **Not measured:** the engine page or the moving map as the second display; a second pyEfis process.

## Lever items drafted (workspace backlog, `needs-Bill`)

| Item | Lever | Measured saving (Pi, 1920x1200) |
|---|---|---|
| SVSTEX1 | a cheaper ground texture in the terrain shader (today's three hashed noise octaves cost 10.6 ms) | up to 10.6 ms |
| SVSMSAA1 | the AI's MSAA on the V3D: 4x today; off, or a cheaper edge treatment for the terrain only | 13.1 ms |
| SVSLOWRES1 | the SVS drawn at reduced resolution and scaled up, the symbology at full resolution | 8.1 ms at 0.7 scale; 20.4 with MSAA off |

Not drafted: the world grid (1.9 ms; not worth a change on its own), and skipping the terrain behind the tapes and HSI
(4.3 ms, but only if those instruments are made opaque, which is a look decision first).

## Reproduce

```sh
# Pi: D holds pyEfis/ (this branch). Takes the bench lock, stops pyefis.service,
# adds the DDB labwc rules, restores both at the end. A smoke phase runs first and
# skips the matrix if any switch fails.
D=/data/bench-scratch/aer9463
printf 'cd %s; sh pyEfis/docs/perf/gpusplit1/pi.sh > pi.log 2>&1\n' "$D" > $D/go.sh
setsid nohup sh $D/go.sh > /dev/null 2>&1 < /dev/null &
# Beelink: waits for an idle sim bench and no hold, then the same matrix by difference
setsid nohup sh ~/bench-scratch/aer9463/pyEfis/docs/perf/gpusplit1/bl.sh > bl.log 2>&1 < /dev/null &
# tables, chart, captures
python3 docs/perf/gpusplit1/make_tables.py <pi runs> <beelink runs> --json docs/perf/gpusplit1/summary.json \
  > docs/perf/gpusplit1/tables.md
python3 docs/perf/gpusplit1/pixel_chart.py docs/perf/gpusplit1/summary.json docs/perf/gpusplit1/captures/pixel-curve.png
python3 docs/perf/gpusplit1/crops.py <pi runs> docs/perf/gpusplit1/captures   # needs the cap-* grabs from the Pi
```

## Benches: every change, and the restore

- **Pi 5, 2026-12-30 10:22-12:05 CST** (smoke phase and main matrix) **and 15:52-16:19 CST** (the shader levers),
  each under `/tmp/pyefis-bench.lock` with `~/.bench-session` written throughout: `pyefis.service` stopped, two labwc
  window rules added (DDB-MAIN, DDB-SECOND; only the lines this script added are removed after), a private ftrace
  instance per traced run (created and removed by `gputrace`; the global tracer untouched). After each batch: rules
  removed, `pyefis.service` active with 0 restarts, no ftrace instance left, `~/.bench-session` removed. The live
  checkout (`~/pyEfis`) and config were not touched. Scratch on `/data/bench-scratch/aer9463`.
- **Beelink, 2026-12-30 20:37-21:27 UTC** (the sim bench idle and no X-Plane before and after every run): `pyefis.service`
  stopped, a transient X on `:0`, HDMI-2 forced on at 1920x1200. Restored: X stopped, HDMI-2 back to `detect`
  (`disconnected`), `pyefis.service` active with 0 restarts, the live checkout unchanged at `9cb0ed63`.
- **The probes and switches are off by default and never ran in either live service.**
- **Harness revisions.** The runs used local commits of this branch (Pi main matrix `8623791e`, Pi shader levers
  `61c6fba3`, Beelink `b48ac56c`; each run's `meta.json` records it), all on pyEfis `dev` `d8668f03` with no change
  under `src/`. Their `tools/dual_display_bench.py`, `tools/dual_display_bench.sh`, `pi.sh` and `bl.sh` are
  byte-identical to the merged files; `switches.py` differs only in that the Pi main matrix and the Beelink ran it
  before the `notex`/`nogrid` block was added.
