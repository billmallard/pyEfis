# SVSLOWRES1: the SVS terrain at reduced resolution, scaled up under full-resolution symbology

Backlog item SVSLOWRES1, board AER-9540, epic [pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076).
One of the three trials GPUSPLIT1 ([docs/perf/gpusplit1](../gpusplit1/README.md)) proposed. It feeds an optional
high-efficiency mode only (SVSEFF1); nothing here changes the default picture.

Measured 2026-12-31 on the Pi 5, beside `dev` `6778fac2` (SVSTEX1's cheaper ground texture merged), and earlier beside
`dev` `277dc792` (before SVSTEX1). Each table file holds one session, built by `make_tables.py` from the matching raw
archive:

| Session | Tables | Raw archive |
|---|---|---|
| today's dev | `tables.md` | `raw-pi5.tgz` |
| before SVSTEX1 | `tables-before-svstex1.md` | `raw-pi5-before-svstex1.tgz` |
| the first design and the experiments | `tables-first.md` | `raw-pi5-first.tgz` |
| the default-cost check | - | `raw-pi5-abba.tgz` |

> **Held, not merged (Bill, 2026-12-31).** The option is not on `dev`. Its code, tests and docs stay on branch
> [`aer-9540/svslowres1`](https://github.com/billmallard/pyEfis/tree/aer-9540/svslowres1) (`63385d33`); pyEfis#1206 was closed unmerged. Only this record landed. The reason: on
> today's Pi 5 every scaled setting is both softer and about 2 frames a second slower, the N150 is the reference PFD
> computer, and SVSEFF1, the only planned user, is not promoted. **Reopen only if** the GUI thread stops being the
> limit and a measurement shows a real frame-rate gain on a computer we plan to use. The scripts here (`scale.py`
> and the `--render-scale` captures) need that branch checked out.

## The answer

**The default is unchanged.** At `render_scale` 1.0, the default, no target is built.

- **The picture:** byte-identical to dev's on the Pi 5 (V3D), the Beelink (Intel) and Mesa's software renderer.
- **The GPU time:** the same, 39.03 against 39.00 ms per frame.
- **The frame rate:** the same, 22.71 against 22.62 frames a second over six interleaved runs each.

**Below 1, the Pi 5's GPU time falls with the terrain's pixel count. The SVS frame rate falls too, by about 2 frames
a second:**

| Pi 5, one 1920x1200 display, FRAME1's feed, today's dev | GPU ms per SVS frame | Saved | GPU ceiling | SVS frames/s | GPU busy |
|---|---|---|---|---|---|
| dev | 39.0 | - | 25.6/s | 23.3 | 91% |
| this branch, default (1.0) | 39.0 | - | 25.6/s | 22.7 (interleaved: 22.7 against dev's 22.6) | 89% |
| `render_scale: 0.85` | 37.4 | 1.6 (4%) | 26.7/s | 20.8 | 78% |
| `render_scale: 0.7` | 33.3 | 5.7 (15%) | 30.0/s | 21.1 | 70% |
| `render_scale: 0.5` | 28.9 | 10.1 (26%) | 34.6/s | 21.4 | 62% |

- **Why the frame rate falls:** the Pi's GUI thread is 98% busy in every run, so it, not the GPU, sets the SVS rate
  (GPUSPLIT1 found the same). The scaled frame costs the GUI thread more, and the GPU's saving becomes idle time, not
  frames. Section 6 measures that cost; most of it is not explained.
- **Before SVSTEX1** the terrain cost more per pixel, so the savings were larger: 3.1, 8.6 and 14.9 ms of a 46.2 ms
  frame. The frame rate then fell by 0.5 to 1 frame a second.
- **So on today's Pi this is not an efficiency mode in frames.** It frees GPU time that only helps where the GPU, not
  the GUI thread, limits the display. It would turn into frames once the GUI thread is cheaper (FRAME1's
  follow-ons).

**What the pilot sees:** the terrain is a little softer at 0.85, visibly soft at 0.7, and shows small steps on the
hazard-band edges at 0.5. Everything drawn over the terrain stays at full resolution: water, roads, runways and their
markings, airport flags and their idents, obstacles, PAPI, traffic and the AI's symbology (section 4). Whether any
scale looks good enough is Bill's call.

## 1. What was built

`render_scale` (YAML `svs_render_scale`; `svs_lowres.py`, `svs_gl.ScaledTarget`; design notes in
`docs/svs_rendering.md`, all on the held branch at `63385d33`). Below 1, the SVS draws only the terrain mesh into an offscreen
target that fraction of the AI's width and height. It scales the target up (bilinear, premultiplied) into the AI's
surface, then draws every overlay as before.

- **Target reuse:** built on the first scaled frame, rebuilt only when its size changes.
- **Single-sample target:** section 5 says why. Its depth buffer is invalidated after the terrain draw, so the tiled
  V3D never writes it back.
- **Fallback:** a GL stack that cannot build the target logs once and draws at full resolution. The option never
  costs the SVS.
- **Values** are clamped to 0.25 to 1; anything unreadable is 1. There is no editor option; SVSEFF1 owns that.

## 2. The default is unchanged

**The picture.** `tools/svs_capture.py` (with the `--render-scale` flag from the held branch) at two poses, 1248x1200 (the AI's size on the
1920x1200 screen), real terrain, water and NASR packs. The poses are the Santa Barbara coast (34.4275 N, 119.8546 W,
4,500 ft, heading 270) and west of Telluride (37.9538 N, 107.7 W, 11,500 ft, heading 090, pitch -3). Each dev frame
comes from dev's `src` through the same tool (`eq.sh`).

| sha256 (first 16) | dev | branch, no option | branch, 1.0 | 0.85 | 0.7 | 0.5 |
|---|---|---|---|---|---|---|
| Pi 5 V3D, coast | `11b98c39c85ecece` | `11b98c39c85ecece` | `11b98c39c85ecece` | `0d3f0fac...` | `f5001a19...` | `53b944d1...` |
| Pi 5 V3D, mountains | `2a7f07ef83164e30` | `2a7f07ef83164e30` | `2a7f07ef83164e30` | `00e96dd3...` | `21efe417...` | `34315e67...` |
| Beelink Intel, coast | `b061aac8d0d9d905` | `b061aac8d0d9d905` | `b061aac8d0d9d905` | `7a7f9d9f...` | `73109c9f...` | `23a655f4...` |
| Beelink Intel, mountains | `626563dac31fcb56` | `626563dac31fcb56` | `626563dac31fcb56` | `9196a986...` | `2079210d...` | `87d963f3...` |

- Logs: `eq-pi5.txt` and `eq-beelink.txt` (today's dev), plus `eq-pi5-before-svstex1.txt` and
  `eq-beelink-before-svstex1.txt`, where both poses on both GPUs match dev as well.
- llvmpipe (the sandbox), KSBA at 1,500 ft, 800x500: dev, no option and 1.0 all match, before SVSTEX1
  (`8e2a2614...`) and after (`3a357df3...`).

**The GPU time.** The default draws the same two GPU jobs per frame as dev, the same lengths within 0.2 ms. The
traced sessions give 39.03 against 39.00 ms (today's dev), 47.0 against 46.2 and 46.08 against 46.03 (before
SVSTEX1). The 47.0 is the mean of 45.8 and 48.1; the 48.1 run had the GPU clock down to 919 MHz at 83.6 C.

**The frame rate.** In the matrices every default run directly followed a dev run and so ran hotter. It read 0.1 to
0.6 frames a second lower, and the Pi's soft temperature limit (about 80 C) was set in more of its samples. `abba.sh`
interleaves dev and the default ABBA three times. It waits for 70 C before each run and times the SVS draw in both:

| 6 runs each, 60 s measured, today's dev | SVS frames/s | sd | SVS draw, ms per frame |
|---|---|---|---|
| dev | 22.62 | 0.38 | 3.03 |
| this branch, default | 22.71 | 0.22 | 3.02 |

## 3. Where the saving comes from

- **The terrain moves into its own GPU job per frame.** On today's dev the AI pass is one 31.7 ms render job. At 0.7
  it is a 7.3 ms terrain job plus a 19.8 ms AI pass (the overlays, the symbology and the scale-up); the compose job is
  unchanged.
- **The terrain job costs 9.0 ms per megapixel plus 0.7 ms** on today's dev (13.6 plus 0.9 before SVSTEX1). That fit
  uses 0.85, 0.7 and 0.5. Extrapolated to the full AI (1.5 Mpx) it gives 14.2 ms, close to the terrain's share of
  dev's pass: the separate job adds almost nothing of its own.
- **Full-resolution overlays still matched the sizing patch:** GPUSPLIT1's patch drew the overlays small too and
  measured 37.6 ms at 0.7, the same as this branch before SVSTEX1.
- **The V3D's bin/render overlap disappears** (about 50 ms/s on today's dev, 3 ms/s at 0.7). The scaled runs are bound
  by the GUI thread, so the jobs arrive one at a time. The GPU time above is the union of the queues, so it counts
  this.

## 4. The look at each scale

The live Pi output (labwc, the 1920x1200 screen with 4x MSAA, grim), the aircraft parked at heading 270 where terrain
fills the AI. The ridge pose follows the Santa Ynez ridge (34.47 N, 119.55 W, 4,800 ft); the peaks pose is west of
Telluride (37.93 N, 107.76 W, 13,500 ft). The AI's area at half size, then one detail enlarged 3x nearest-neighbour.
These were grabbed before the rebase onto SVSTEX1; SVSTEX1 changes the texture by at most 1 level of 255 (its
record). `looks.sh`, `crops.py`.

![Ridge pose: the AI at half size under each scale](captures/ridge-ai.png)

![Ridge pose, 3x: the ridge line and the hazard-band edges](captures/ridge-detail-3x.png)

![Peaks pose: the AI at half size under each scale](captures/peaks-ai.png)

![Peaks pose, 3x: relief, a road and the TEX flag](captures/peaks-detail-3x.png)

- The flag and its ident, the runway, the pitch ladder and the aircraft symbol are the same at every scale.
- The hazard-band edges are stepped on dev too. The shader draws them, and MSAA never smoothed shader edges. Below 1
  the steps grow and soften.
- grim writes RGB565-quantised pixels: compare the grabs with each other only. The dev and default grabs and the
  scaled grabs come from two sessions an hour apart, at the same poses with the same parked feed. Consecutive grabs of
  one run differ by 10,000-15,000 px (readouts, clocks), so a live grab cannot show equality; section 2 does.

## 5. The first design, and why the target is single-sample

The first build gave the target the AI surface's MSAA (4x on the V3D, resolved before the scale-up). Before SVSTEX1
it saved less: 0.85 cost more than dev (48.3 ms), 0.7 saved 3.5 ms and 0.5 saved 11.7 ms (`tables-first.md`). The
experiments (`exp.sh`, `time.sh`, sizing switches in `scale.py`) priced the parts at 0.7:

| At 0.7, before SVSTEX1 | GPU ms per frame | GUI CPU ms per frame | SVS/s |
|---|---|---|---|
| dev | 46.0 | 38.9 | 21.3 |
| 4x target (first design) | 42.6 | 45.5 | 19.9 |
| **single-sample target** | **37.6** | 44.6 | 20.1 |
| 4x target drawn but never scaled up (no job to wait for) | 41.7 | 46.0 | 19.7 |
| every extra GL call, no framebuffer switch (terrain drawn as on dev) | 48.2 | 41.7 | 20.2 |

- **The 4x target cost 5 of the 8.4 ms.** It barely changed the look: the most visible edges, the hazard bands, come
  from the shader, and the bilinear scale-up softens the silhouettes. So the target is single-sample, and the
  multisample buffers and the resolve are gone. The `samp1` rows measured the path the final code takes.
- **Waiting for the terrain job costs about 0.9 ms** of GPU (4x target with and without the scale-up).

## 6. The GUI thread

| Pi 5, today's dev | SVS/s | GUI CPU | SVS draw on the GUI thread, ms per frame |
|---|---|---|---|
| dev / default | 23.3 / 22.7 | 90% | 2.9 (default) |
| 0.85 | 20.8 | 90% | - |
| 0.7 | 21.1 | 89% | 3.4 |
| 0.5 | 21.4 | 89% | - |

- **The scaled draw itself costs 0.3 to 1.1 ms more per frame** (`time-*` runs, `scale.py SVSLOWRES_TIME`, in three
  sessions). Binding the target, restoring the state and the scale-up take about 0.45 ms; the terrain and overlay
  draws are unchanged.
- **That explains a fraction of the lost frames.** At 23 frames a second with the GUI thread full, losing 2 frames is
  about 4 ms per frame.
- **What it is not:**
  - **The raw GL calls:** PyOpenGL calls on the Pi take 1-13 us each, and the scaled path adds about twenty.
  - **A driver stall:** Mesa's `V3D_DEBUG=perf` prints the same messages on dev and at 0.7 (`perfdbg.sh`).
  - **A new hot spot:** perf on the GUI thread, 20 s each, gives the same profile shape on dev and at 0.7. Qt GUI is
    25-27%, Python 27-28%, Mesa 11-12% and libc 10%.
  - **The ARM clock:** the same, 2,350-2,390 MHz.
- **Not explained here**, then. GPUSPLIT1's sizing patch showed the same, 610 against 530 ms/s of paint. The next
  step would be a per-event GUI-thread trace that separates the AI's paint from the frames' other work.

## What this does not cover

- **The Beelink's frame rate and GPU time** were not measured, only its render equality. On the Beelink the GPU never
  set the rate in GPUSPLIT1's runs.
- **Combinations:** MSAA off (SVSMSAA1), two displays, or the moving map as the second display.
- **One feed and two capture poses.** The measured feed is FRAME1's turning flight off Santa Barbara; a mountain
  scene fills more of the AI with terrain and saves more.
- **Why the frame rate falls by more than the draw's extra time** (section 6).
- **The look is shown, not judged.**

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, Mesa 25.0.7 (V3D 7.1), main window on HDMI-A-2 at 1920x1200.
- **The runner:** GPUSPLIT1's (`tools/dual_display_bench.sh`, the V3D job trace with `GPUTRACE=1`) on DSP3j's
  `main-1920x1200` config. 30 s warm-up, 90 s measured, the 36-key feed at 20 Hz. Each traced configuration ran twice,
  interleaved with dev.
- **The scale reaches the renderer through its own config:** `scale.py`, loaded by `DDB_PATCH`, sets `render_scale`
  before `SVSRenderer` reads it, as a screen's `svs_render_scale` would.
  - Every scaled run's journal records the target it built (`SVSLOWRES1 target (874, 840) ok=True`).
  - The dev runs use dev's checkout and the same patch, which then changes nothing.
- **"GPU ms per SVS frame"** is pyEfis's GPU busy time per second over SVS frames per second. The busy time is the
  union of the bin and render queues, from the kernel's v3d tracepoints.
- **Captures:** `FEED_KEYS=parked` with `FEED_ORIGIN` at each pose, three grim grabs of HDMI-A-2 per run; grab3 is used.

## Benches: every change, and the restore

- **Pi 5, 2026-12-31**, every batch under `/tmp/pyefis-bench.lock` with `~/.bench-session` written:
  - 10:17-10:56 CST, the first matrix.
  - 12:28-13:16, the experiments and the looks.
  - 13:19-14:04, the final code beside `277dc792`.
  - 14:26-14:55, the rebased code beside `6778fac2`.
  - 14:55-15:09, an ABBA run stopped by hand: the timing patch killed the dev probes. It was restored with
    `pi.sh down`, and its runs were discarded.
  - 15:09-15:38, ABBA and `V3D_DEBUG=perf`.
- **What each batch changed and restored:** `pyefis.service` was stopped and the two DDB labwc window rules were added
  (only the lines the script added are removed after). A private ftrace instance ran per traced run. After each batch
  the rules were removed, `pyefis.service` was active with 0 restarts, no ftrace instance was left and
  `~/.bench-session` was removed. The live checkout `~/pyEfis` and its config were not touched. Scratch:
  `/data/bench-scratch/aer9540`.
- **Beelink, 2026-12-31 16:05, 19:19 and 20:28 UTC:** `svs_capture --offscreen` from a scratch clone
  (`~/bench-scratch/aer9540`) under the bench lock, beside the running `pyefis.service`, which was not restarted.
- **The probe patch and switches are off by default and never ran in a live service.**

## Reproduce

```sh
# Pi: D holds pyEfis/ (this branch) and dev/ (pyEfis dev). One hold of the bench lock:
D=/data/bench-scratch/aer9540
cp $D/pyEfis/docs/perf/svslowres1/final.sh $D/final-run.sh   # dash reads a script as it runs
setsid nohup sh $D/final-run.sh > $D/final.log 2>&1 < /dev/null &
sh $D/pyEfis/docs/perf/svslowres1/abba.sh                    # the default-cost check (takes the lock)
sh $D/pyEfis/docs/perf/svslowres1/pi.sh down                 # the restore alone
# Beelink: render equality
D=~/bench-scratch/aer9540 PY=~/pyefis-venv/bin/python ENVV="DISPLAY=:0 QT_QPA_PLATFORM=xcb" \
  EQ_OUT=$D/eq-final sh $D/pyEfis/docs/perf/svslowres1/eq.sh
# tables and captures
python3 docs/perf/svslowres1/make_tables.py <runs> --json docs/perf/svslowres1/summary.json \
  > docs/perf/svslowres1/tables.md
python3 docs/perf/svslowres1/crops.py <runs with the look-* grabs> docs/perf/svslowres1/captures
```

`exp.sh`, `time.sh`, `all.sh` and `batch2.sh` are the experiment scripts as run, on earlier local revisions of this
branch (each run's `meta.json` records it). Their 4x-target rows cannot be repeated on the final code. `batch3.sh`
ran `abba.sh` and `perfdbg.sh`; the today's-dev matrix ran `pi.sh` with the filter
`smoke-s70|dev-r|s100-r|s85-r|s70-r|s50-r|time-`, after `eq.sh`.
