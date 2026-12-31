# SVSLOWRES1: the SVS terrain at reduced resolution, scaled up under full-resolution symbology

Backlog item SVSLOWRES1, board AER-9540, epic [pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076).
One of the three trials GPUSPLIT1 ([docs/perf/gpusplit1](../gpusplit1/README.md)) proposed. It feeds an optional
high-efficiency mode only (SVSEFF1); nothing here changes the default picture. Measured 2026-12-31 on the Pi 5,
beside `dev` `277dc792`. Tables: `tables.md` (the final code) and `tables-first.md` (the first design and the
experiments), built by `make_tables.py` from `raw-pi5-final.tgz` and `raw-pi5-first.tgz`.

## The answer

**The default is unchanged.** At `render_scale` 1.0 (the default) no target is built, and the frame is byte-identical to
dev's on the Pi 5 (V3D), the Beelink (Intel) and Mesa's software renderer.

**Below 1, the Pi 5's GPU time falls with the terrain's pixel count**:

| Pi 5, one 1920x1200 display, FRAME1's feed | GPU ms per SVS frame | Saved | GPU ceiling | SVS frames/s | GPU busy |
|---|---|---|---|---|---|
| dev | 46.2 | - | 21.6/s | 21.2 | 98% |
| this branch, default (1.0) | 47.0 (45.8-48.1) | - | - | 20.8 | 98% |
| `render_scale: 0.85` | 43.1 | 3.1 (7%) | 23.2/s | 20.2 | 87% |
| `render_scale: 0.7` | 37.6 | 8.6 (19%) | 26.6/s | 20.5 | 77% |
| `render_scale: 0.5` | 31.3 | 14.9 (32%) | 31.9/s | 20.7 | 65% |

**The frame rate did not rise; it fell by 0.5 to 1 frame a second.** The Pi's GUI thread is 98% busy in every run, so it,
not the GPU, sets the SVS rate here (as GPUSPLIT1 found). The scaled frame costs the GUI thread a little more, and the
GPU's saving becomes headroom, not frames. It would turn into frames once the GUI thread is cheaper (FRAME1's
follow-ons), or wherever the GPU, not the GUI thread, is what limits the display.

**What the pilot sees:** the terrain is softer at 0.85, visibly soft at 0.7, and shows small steps on the hazard-band
edges at 0.5. Everything drawn over the terrain stays at full resolution. That covers water, roads, runways and their
markings, airport flags and their idents, obstacles, PAPI, traffic and the AI's symbology. Whether any scale looks good
enough is Bill's call (section 4).

## 1. What was built

`render_scale` (YAML `svs_render_scale`; `svs_lowres.py`, `svs_gl.ScaledTarget`; design notes in
[docs/svs_rendering.md](../../svs_rendering.md)). Below 1, the SVS draws only the terrain mesh into an offscreen
target that fraction of the AI's width and height. It scales the target up (bilinear, premultiplied) into the AI's
surface, then draws every overlay as before.

- **Target reuse:** built on the first scaled frame, rebuilt only when its size changes.
- **Single-sample target:** section 5 says why.
- **Its depth buffer is invalidated after the terrain draw**, so the tiled V3D never writes it back.
- **Fallback:** a GL stack that cannot build the target logs once and draws at full resolution. The option never
  costs the SVS.
- **Values** are clamped to 0.25 to 1; anything unreadable is 1. There is no editor option yet; SVSEFF1 owns that.

## 2. The default picture is unchanged

`tools/svs_capture.py` (new `--render-scale` flag) at two poses, 1248x1200 (the AI's size on the 1920x1200 screen),
real terrain, water and NASR packs. The poses are the Santa Barbara coast (34.4275 N, 119.8546 W, 4,500 ft, heading
270) and west of Telluride (37.9538 N, 107.7 W, 11,500 ft, heading 090, pitch -3). Each dev frame comes from dev's
`src` through the same tool. `eq.sh`, `eq-pi5.log`, `eq-beelink.log`.

| sha256 (first 16) | dev | branch, no option | branch, 1.0 | 0.85 | 0.7 | 0.5 |
|---|---|---|---|---|---|---|
| Pi 5 V3D, coast | `91d24a635b12e3ac` | `91d24a635b12e3ac` | `91d24a635b12e3ac` | `c37bc854...` | `2bed8ab0...` | `1d784234...` |
| Pi 5 V3D, mountains | `83110f4ec56336cf` | `83110f4ec56336cf` | `83110f4ec56336cf` | `2cf4fde2...` | `f8d45d31...` | `05b87548...` |
| Beelink Intel, coast | `f7264df9ec3d30e5` | `f7264df9ec3d30e5` | `f7264df9ec3d30e5` | `48cfe40a...` | `c93ae774...` | `8e2aca4b...` |
| Beelink Intel, mountains | `6df45a4d6f461c40` | `6df45a4d6f461c40` | `6df45a4d6f461c40` | `be67e33b...` | `91d6749c...` | `d2ac1e9d...` |

- llvmpipe (the sandbox), KSBA at 1,500 ft, 800x500: dev, no option and 1.0 all `8e2a2614aae3f17a`.
- **The cost of the default** is nil within run-to-run spread. The final session gave dev 46.2 ms (45.9-46.5) against
  47.0 (45.8-48.1); the 48.1 run had the GPU clock dropping to 919 MHz at 83.6 C. The first session, on the same
  default path, gave 46.03 against 46.08, at 21.3 against 21.2 frames a second. The default's GPU jobs are the same
  two jobs per frame as dev's, the same lengths within 0.15 ms (`tables.md`, render jobs by kind).

## 3. Where the saving comes from

- **The terrain moves into its own GPU job per frame.** On dev the AI pass is one 39.2 ms render job. At 0.7 it is
  a 10.9 ms terrain job plus a 20.8 ms AI pass (the overlays, the symbology and the scale-up), and the compose job is
  unchanged.
- **The terrain job costs 13.6 ms per megapixel plus 0.9 ms** (fit to 0.85, 0.7 and 0.5). Extrapolated to the full AI
  (1.5 Mpx) that is 21.2 ms, close to what the terrain costs inside dev's pass. The separate job adds almost nothing
  of its own.
- **Overlays stayed at full resolution and still matched the sizing patch:** GPUSPLIT1's patch, which drew the
  overlays small too, measured 37.6 ms at 0.7, the same as this branch.
- **The V3D no longer overlaps binning with rendering** (102 ms/s on dev, 6 ms/s at 0.7). The scaled runs are bound
  by the GUI thread, so jobs arrive one at a time. The GPU time per frame above is the union of the queues, so it
  already counts this.

## 4. The look at each scale

The live Pi output (labwc, the 1920x1200 screen with 4x MSAA, grim), the aircraft parked at heading 270 where terrain
fills the AI. The ridge pose is along the Santa Ynez ridge (34.47 N, 119.55 W, 4,800 ft); the peaks pose is west of
Telluride (37.93 N, 107.76 W, 13,500 ft). The AI's area at half size, then one detail enlarged 3x nearest-neighbour.
`looks.sh`, `crops.py`.

![Ridge pose: the AI at half size under each scale](captures/ridge-ai.png)

![Ridge pose, 3x: the ridge line and the hazard-band edges](captures/ridge-detail-3x.png)

![Peaks pose: the AI at half size under each scale](captures/peaks-ai.png)

![Peaks pose, 3x: relief, a road and the TEX flag](captures/peaks-detail-3x.png)

- The flag and its ident, the runway, the pitch ladder and the aircraft symbol are the same at every scale.
- The hazard-band edges are stepped on dev too. The shader draws them, and MSAA never smoothed shader edges. Below 1
  the steps grow and soften.
- grim writes RGB565-quantised pixels: compare the grabs with each other only. The dev and default grabs and the scaled
  grabs come from two sessions an hour apart, the same poses and the same parked feed. Consecutive grabs of one run
  differ by 10,000-15,000 px (readouts, clocks), so a live grab cannot show equality; section 2 does.

## 5. The first design, and why the target is single-sample

The first build gave the target the AI surface's MSAA (4x on the V3D, resolved before the scale-up). It saved less:
0.85 cost more than dev (48.3 ms), 0.7 saved 3.5 ms and 0.5 saved 11.7 ms (`tables-first.md`). The experiments
(`exp.sh`, `time.sh`, sizing switches in `scale.py`) priced the parts at 0.7:

| At 0.7 (first session) | GPU ms per frame | GUI CPU ms per frame | SVS/s |
|---|---|---|---|
| dev | 46.0 | 38.9 | 21.3 |
| 4x target (first design) | 42.6 | 45.5 | 19.9 |
| **single-sample target** | **37.6** | 44.6 | 20.1 |
| 4x target drawn but never scaled up (no job to wait for) | 41.7 | 46.0 | 19.7 |
| every extra GL call, no framebuffer switch (terrain drawn as on dev) | 48.2 | 41.7 | 20.2 |

- **The 4x target cost 5 of the 8.6 ms.** It barely changed the look: the most visible edges, the hazard bands, come
  from the shader, and the bilinear scale-up softens the silhouettes. So the target is single-sample, and the
  multisample buffers and the resolve went. The final code's single-sample path is the one the `samp1` rows measured.
- **Waiting for the terrain job costs about 0.9 ms** of GPU (4x target with and without the scale-up).

## 6. The GUI thread

| Pi 5, final code | SVS/s | GUI CPU | SVS draw on the GUI thread, ms per frame |
|---|---|---|---|
| dev / default | 21.2 / 20.8 | 83% | 3.5 (default) |
| 0.85 | 20.2 | 91% | - |
| 0.7 | 20.5 | 90% | 3.9 |
| 0.5 | 20.7 | 89% | - |

- **The scaled draw itself costs 0.3 to 1.1 ms more per frame** (`time-*` runs, `scale.py SVSLOWRES_TIME`). Binding
  the target, restoring the state and the scale-up take about 0.45 ms. The terrain and overlay draws are unchanged.
- **The GUI thread's CPU share rises 5-7 points.** Its profile has the same shape (perf on the GUI thread, 20 s each:
  Qt GUI 25-27%, Python 27-28%, Mesa 11-12%, libc 10%). No new hot spot, and the ARM clock is the same (2,350-2,385 MHz).
- **Every scaled run loses 0.5 to 1 frame a second.** The 0.3-1.1 ms of extra draw time accounts for part of that.
  The rest is not explained here: run-to-run spread in paint time is about 20 ms/s, larger than the effect being
  chased. GPUSPLIT1's sizing patch showed the same, 610 against 530 ms/s of paint.
- **The raw GL calls are not the cost:** PyOpenGL calls on the Pi take 1-13 us each, and the scaled path adds about
  twenty.

## What this does not cover

- **The Beelink's frame rate and GPU time** were not measured: only its render equality. On the Beelink the GPU never
  set the rate in GPUSPLIT1's runs.
- **Combinations:** with MSAA off (SVSMSAA1) or a cheaper ground texture (SVSTEX1) on the final code; two displays;
  the moving map as the second display.
- **One feed and two capture poses.** The measured feed is FRAME1's turning flight off Santa Barbara; a mountain
  scene fills more of the AI with terrain and saves more.
- **Why the frame rate falls by more than the draw's extra time** (section 6).
- **The look is shown, not judged.**

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, Mesa 25.0.7 (V3D 7.1), main window on HDMI-A-2 at 1920x1200. GPUSPLIT1's runner
  (`tools/dual_display_bench.sh`, the V3D job trace, `GPUTRACE=1`), DSP3j's `main-1920x1200` config: 30 s warm-up,
  90 s measured, the 36-key feed at 20 Hz. Each traced configuration ran twice, interleaved with dev.
- **The scale reaches the renderer through its own config** (`scale.py`, `DDB_PATCH`, sets `render_scale` before
  `SVSRenderer` reads it), as a screen's `svs_render_scale` would. Every scaled run's journal records the target it
  built (`SVSLOWRES1 target (874, 840) ok=True`). The dev runs use dev's checkout and the same patch, which then
  changes nothing.
- **"GPU ms per SVS frame"** is pyEfis's GPU busy time per second (union of the bin and render queues, from the
  kernel's v3d tracepoints) over SVS frames per second.
- **Captures:** `FEED_KEYS=parked` with `FEED_ORIGIN` at each pose, three grim grabs of HDMI-A-2 per run, grab3 used.

## Benches: every change, and the restore

- **Pi 5, 2026-12-31**, all under `/tmp/pyefis-bench.lock` with `~/.bench-session` written: the first matrix
  10:17-10:56 CST, the experiments and looks 12:28-13:16, the final batch 13:19-14:04. In each batch `pyefis.service`
  was stopped and the two DDB labwc window rules were added (only the lines the script added are removed after). A
  private ftrace instance ran per traced run. After each batch: rules removed, `pyefis.service` active with 0
  restarts, no ftrace instance left, `~/.bench-session` removed. The live checkout `~/pyEfis` and its config were not
  touched. Scratch: `/data/bench-scratch/aer9540`.
- **Beelink, 2026-12-31 16:05 and 19:19 UTC:** `svs_capture --offscreen` from a scratch clone
  (`~/bench-scratch/aer9540`) under the bench lock, beside the running `pyefis.service`, which was not restarted.
- **The probe patch and switches are off by default and never ran in a live service.**

## Reproduce

```sh
# Pi: D holds pyEfis/ (this branch) and dev/ (pyEfis dev). One hold of the bench lock:
D=/data/bench-scratch/aer9540
cp $D/pyEfis/docs/perf/svslowres1/final.sh $D/final-run.sh   # dash reads a script as it runs
setsid nohup sh $D/final-run.sh > $D/final.log 2>&1 < /dev/null &
sh $D/pyEfis/docs/perf/svslowres1/pi.sh down                 # the restore alone
# Beelink: render equality
D=~/bench-scratch/aer9540 PY=~/pyefis-venv/bin/python ENVV="DISPLAY=:0 QT_QPA_PLATFORM=xcb" \
  EQ_OUT=$D/eq-final sh $D/pyEfis/docs/perf/svslowres1/eq.sh
# tables and captures
python3 docs/perf/svslowres1/make_tables.py <runs-final> --json docs/perf/svslowres1/summary-final.json \
  > docs/perf/svslowres1/tables.md
python3 docs/perf/svslowres1/crops.py <runs with the look-* grabs> docs/perf/svslowres1/captures
```

`exp.sh`, `time.sh`, `all.sh` and `batch2.sh` are the experiment scripts as run, on earlier local revisions of this
branch (each run's `meta.json` records it). Their 4x-target rows cannot be repeated on the final code.
