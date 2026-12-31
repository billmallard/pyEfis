# SVSMSAA1: the terrain drawn without MSAA under symbology that keeps it, on the Pi 5

Backlog item SVSMSAA1, board AER-9539, epic [pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). A trial
for the optional high-efficiency mode (SVSEFF1). Measured 2026-12-31 on the Pi 5 at 1920x1200 with GPUSPLIT1's
configuration, feed, trace and method (`docs/perf/gpusplit1`), on `dev` `277dc792`. **Nothing under `src/` changes**:
the variants are switches exec'd through the bench probe (`switches.py`), so the default picture is today's by
construction.

## The answer

**On the V3D the split costs more than it saves.** Drawing the terrain into a single-sample target and laying it under
the 4x symbology takes **48.2 ms** of GPU time per frame against dev's **46.2**, and 50.2 ms with an edge filter on the
terrain. MSAA off for the whole AI takes 33.3 ms, but that roughens the symbology and is out of scope.

**Why:** moving the terrain off the 4x surface does save about 10 ms, but it exposes about 11 ms of symbology cost that
today's single pass hides. In one 4x pass the symbology costs nothing measurable (dev with the symbology off: 47.0 ms).
On a 4x pass of its own it costs 11.4 ms: the split's leftover 4x pass takes 19.1 ms with the symbology and 7.7 ms
without it. On a single-sample surface the same symbology costs 1.2 ms.

| Pi 5, 1920x1200, full 20 Hz feed | GPU ms per SVS frame | saves | SVS/s | What the pilot sees |
|---|---|---|---|---|
| dev (4x MSAA over the whole AI), 2 repeats | 46.2 (45.6-46.8) | - | 21.1 | - |
| **the split:** terrain single-sample, symbology 4x, 2 repeats | **48.2** (48.1-48.3) | **-2.0** | 19.8 | stair-stepped coast and terrain silhouettes; symbology as today |
| the split + an edge filter (FXAA) on the terrain, 2 repeats | 50.2 (49.6-50.7) | -4.0 | 19.5 | coast and silhouettes partly smoothed; symbology as today |
| `msaa_samples: 1` (out of scope, for reference), 2 repeats | 33.3 (33.2-33.4) | 12.9 | 24.4 | stair-stepped terrain *and* symbology |
| *Sizing only, the AI's symbology off (one repeat each):* | | | | |
| dev, no symbology | 47.0 | | 20.9 | |
| the split, no symbology | 36.1 | | 26.0 | |
| `msaa_samples: 1`, no symbology | 32.1 | | 26.1 | |

GPUSPLIT1 measured dev at 45.7 ms and `msaa_samples: 1` at 32.6 on the same scene; today's repeats read 46.2 and 33.3.

**Recommendation:** drop the split as a lever for SVSEFF1 as things stand. It would pay only if the symbology were
cheap on a 4x surface: with the symbology off, the split's frame is 36.1 ms, about 10 ms under dev. Why Qt's GL
painter costs 11 ms on a 4x surface and 1 ms on a single-sample one is not taken apart here (below). SVSLOWRES1 (the
SVS drawn smaller and scaled up) uses the same single-sample target, so it carries the same 11 ms in its 4x pass.

## Where the time goes, job by job

With the split on, the terrain's target is a render job of its own, so the kernel trace times each pass directly
(`tables.md`, render-list length tells the target kind apart: 600 B is the AI's 4x surface, 693 B a single-sample
target, 543 B the main window's compose).

| Job, ms per frame (render + bin) | dev | split | split + FXAA | msaa 1 | dev, no symb. | split, no symb. | msaa 1, no symb. |
|---|---|---|---|---|---|---|---|
| AI pass, 4x surface | 39.9 + 5.5 | 19.1 + 1.2 | 21.6 + 1.1 | - | 40.5 + 4.9 | 7.7 + 0.7 | - |
| AI pass, single-sample (the whole AI) | - | - | - | 25.5 + 4.5 | - | - | 25.0 + 3.9 |
| terrain target, single-sample | - | 22.7 + 2.3 | 22.5 + 2.5 | - | - | 22.6 + 2.4 | - |
| main window compose | 5.5 + 0.3 | 4.3 + 0.3 | 4.6 + 0.3 | 3.7 + 0.2 | 5.4 + 0.3 | 4.4 + 0.3 | 3.8 + 0.2 |

(The first four columns average r1 and r2; the "no symbology" columns are one repeat. The union per frame in the
first table is smaller than these sums because the V3D bins one job while it renders another.)

- **The terrain's 4x surcharge is about 10 ms.** The terrain takes 22.6 ms in a single-sample target. On the 4x
  surface it takes about 32.8 ms: dev's 4x pass without symbology (40.5) less what the split leaves in that pass
  without symbology (7.7: background, lay-in, store).
- **The symbology costs 11.4 ms on a 4x pass of its own** (19.1 against 7.7), **nothing measurable when it shares
  the pass with the terrain** (39.9 against 40.5), and 0.5-1.2 ms on a single-sample surface. GPUSPLIT1 saw the same
  "vanishing" cost (its section 2: 11.1 ms without the SVS, 0 with it). The likely reading: per tile, the terrain's
  fragment shading and the symbology's work run in different parts of the GPU and overlap, so a shared pass costs
  about the larger of the two. Split them and the symbology's 4x cost comes back in full. The V3D's performance
  counters would confirm it; they were not read.
- **The edge filter costs 2.5 ms** in the lay-in pass (21.6 against 19.1): nine texture taps on edge pixels, five
  elsewhere.

## The captures

The aircraft held still (parked feed), grim of the live output, grab 3 of each run. grim on the Pi writes RGB565, so
compare the tiles to each other only.

![The AI at half size under each variant](captures/levers-ai.png)

The coast at the horizon, 2x nearest-neighbour:

![The coast at the horizon under each variant, 2x](captures/levers-detail-2x.png)

The bank scale, roll pointer and horizon line, 2x nearest-neighbour:

![The symbology under each variant, 2x](captures/levers-symbology-2x.png)

- **The split behaves as designed:** the symbology is antialiased exactly as on dev; the coast and the terrain's
  silhouettes are stair-stepped, as with MSAA off.
- **The edge filter** smooths the long coast edges part of the way back toward dev; short steps on near-horizontal
  edges stay.
- **MSAA off** roughens the bank ticks, the roll pointer and the horizon line as well.

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, Mesa 25.0.7 (V3D 7.1), kernel 6.18. Main window on HDMI-A-2 at 1920x1200 full
  screen, DSP3j's `main-1920x1200` config tree (the AI is 1248x1200). 30 s warm-up, 90 s measured, the 36-key feed at
  20 Hz, the V3D job trace on every run (`GPUTRACE=1`, `dual_display_bench.py gputrace`). Captures: `FEED_KEYS=parked`,
  40 s warm-up.
- **The split** is GPUSPLIT1's `lowres` sizing switch at `GPUSPLIT_SCALE=1.0`: the SVS's terrain and overlays drawn
  into an RGBA8 texture with a 24/8 depth-stencil renderbuffer, cleared to transparent, then drawn 1:1 into the AI's
  surface with one quad (alpha-blended, so the AI's own sky shows where the SVS drew nothing). Pixel centres map to
  texel centres, so the lay-in itself adds no blur. The symbology then draws on the 4x surface as today.
- **The edge filter** (`fxaa` in `switches.py`) is Lottes' simple FXAA in that lay-in pass: five taps find an edge
  (luma plus half the alpha, so a silhouette against the sky counts whatever the terrain's brightness), four more
  blend along it. Its output is premultiplied and blended so.
- **"GPU ms per SVS frame"** is pyEfis's GPU busy time per second (the union of the bin and render queues) over SVS
  frames per second, as in GPUSPLIT1.
- **The GPU was full in every run** (951-987 ms/s busy) except `msaa 1` (812-814), so the frame rates follow the GPU
  time.
- **Throttle:** the soft temperature flag was set during some runs (72-83 C); the V3D clock read 940-960 MHz
  throughout (`tables.md`).

## What this does not cover

- **One scene:** GPUSPLIT1's Santa Barbara circle at 4,500 ft. A scene with more terrain silhouette would not change
  the result: the cost found is the 4x surface's, not the edges'.
- **Why the symbology costs 11 ms on a 4x surface and about 1 ms on a single-sample one.** It is Qt's GL paint engine
  (paths filled through the stencil buffer, then covered; text from a glyph texture). Which items carry the cost was
  not taken apart. If it could be brought near its single-sample cost, the split would save about 10 ms with the
  symbology's antialiasing kept (the "split, no symbology" run, 36.1 ms, is that ceiling).
- **The Beelink:** its 2x is a real 2x and costs 0.4 ms (GPUSPLIT1), so there is nothing there to save.

## Reproduce

```sh
# Pi: D holds pyEfis/ (dev with this directory). Takes the bench lock, stops
# pyefis.service, adds the DDB labwc rules, restores both at the end.
D=/data/bench-scratch/aer9539
printf 'cd %s; sh pyEfis/docs/perf/svsmsaa1/pi.sh > pi.log 2>&1\n' "$D" > $D/go.sh
setsid nohup sh $D/go.sh > /dev/null 2>&1 < /dev/null &
# tables and captures, from the run directories copied back
python3 docs/perf/svsmsaa1/make_tables.py <runs>/pi5-* --json docs/perf/svsmsaa1/summary.json \
  > docs/perf/svsmsaa1/tables.md
python3 docs/perf/svsmsaa1/crops.py <runs> docs/perf/svsmsaa1/captures
```

`raw-pi5.tgz` holds every run's probe, sampler, journal and per-job GPU summary (the raw kernel traces stayed on the
Pi under `/data/bench-scratch/aer9539/runs`).

## Benches: every change, and the restore

- **Pi 5, 2026-12-31 09:50-10:17 and 11:23-11:30 CST**, under `/tmp/pyefis-bench.lock` with `~/.bench-session` written throughout:
  `pyefis.service` stopped, the two DDB labwc window rules added, a private ftrace instance per traced run. Restored
  at the end: rules removed, `pyefis.service` active with 0 restarts, no ftrace instance left, `~/.bench-session`
  removed. The live checkout (`~/pyEfis`) and config were not touched. Scratch on `/data/bench-scratch/aer9539`.
- The switches are off by default and never ran in the live service.
