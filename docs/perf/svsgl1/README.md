# SVSGL1: the wait in the SVS GL draw on the Pi 5 (pyEfis#993, AER-8918)

DSP3j (AER-8845, `docs/perf/dsp3j/`) timed `SVSRenderer.paint_frame` on the GUI thread at
188-255 ms per second on the Pi 5, 20-25 ms per SVS frame, against about 1 ms per second on the
Beelink. This run finds that wait, tries one fix on a probe patch, and measures it.

## Answer

**The wait is `glBufferSubData` into a vertex buffer that a draw earlier in the same frame
still reads.** The SVS draws its per-frame overlays (runways, PAPI, airport flags, designator
text) through one shared VBO each (`_overlay_vbo`, `_text_vbo`). For each primitive it overwrites
that buffer in place with `QOpenGLBuffer.write(0, data, n)`, then draws. On Mesa's V3D driver,
that write submits the frame's render job so far and then blocks the CPU until the GPU has
finished it. This happens once per overlay primitive, several times a frame.

| Pi 5, one 1920x1200 display, DSP3j feed | SVS /s | Air data /s | Gap p95 ms | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|
| dev, repeat 1 | 10.3 | 9.8 | 296 | 58 | 32.5 (22.3 / 3.6 / 6.7) |
| dev, repeat 2 | 10.9 | 10.5 | 281 | 59 | 31.1 (19.8 / 3.5 / 7.7) |
| orphan the buffer, repeat 1 | 12.8 | 10.7 | 248 | 62 | 27.7 (13.9 / 3.4 / 10.4) |
| orphan the buffer, repeat 2 | 12.0 | 12.2 | 269 | 65 | 27.1 (14.1 / 3.5 / 9.4) |

- **The fix:** write each per-frame overlay upload with `allocate()` (`glBufferData`, a fresh
  buffer) instead of `write()` (`glBufferSubData` into a busy one).
- **The SVS draw falls from 17.5 to 2.8 ms a frame** (184 to 35 ms per second on the GUI thread).
- **The SVS frame rate rises by 1.1 to 2.5 frames a second (about 17%), worst repeat 10.3 to 12.0.**
  That is less than the draw time saved suggests: the Pi still fails the 15/s floor with one display.
  The rest of the frame is now the limit (below).
- **It is worth shipping.** It is a few lines in `svs_gl.py`, and it removes the only SVS-side
  wait found. The follow-up is SVSGL2 in the workspace BACKLOG.

## The trace

**Driver trace.** `V3D_DEBUG=perf` makes Mesa's V3D driver print each time the CPU blocks on a
buffer the GPU is still using. On dev, over one run (about 135 s, 1,269 SVS frames), it printed
`Blocking on resource BO for bo map` 1,166 times. With the fix it printed it 252 times. Those 252
come from outside the SVS draw, because the SVS's own uploads no longer write in place (next point).

**In-process timing** (`svsgl_patch.py`, `SVSGL_DIAG=1`): every stage of `SVSGLRenderer.draw`, every
`QOpenGLBuffer.write`/`allocate`, and the GL calls that can block, timed on the GUI thread.

| Whole run, per SVS frame | dev | fix |
|---|---|---|
| `SVSGLRenderer.draw` | 17.5 ms | 2.8 ms |
| of which `QOpenGLBuffer.write` (`glBufferSubData`) | 14.5 ms (1,985 calls, **9.2 ms per call**) | 0 calls |
| `QOpenGLBuffer.allocate` (`glBufferData`) | 0.18 ms per call | 0.016 ms per call |
| `glDrawArrays` + `glDrawElements` | about 1 ms | under 1 ms |

- **Writes are 83% of the SVS draw on dev.** Nearly all of them come from
  `_draw_overlay_primitive` (runway, PAPI and traffic geometry) and `_draw_text_quads`
  (designator text): 10 to 35 writes a second, depending on how many airports are in view.
- **The cost follows the scene.** In the 10 s windows with no airport in view the dev SVS draw was
  already about 2.5 ms a frame (30 ms per second). With airports in view it rose to 24-47 ms a frame. This is
  why DSP3j's per-second figure moved between runs.
- **The draw calls themselves are cheap.** So is the GL state save and restore, at about 0.6 ms a frame.

**The driver path** (Mesa 25.0.7, the Pi's `mesa-libgallium 25.0.7-2+rpt4`,
`src/gallium/drivers/v3d/v3d_resource.c`):

- `v3d_resource_transfer_map` upgrades a write to "discard the whole buffer" only when the write
  covers the whole buffer.
- Our writes cover a prefix: `write(0, data, n)` with `n` below the capacity the buffer grew to.
  So the write is a plain synchronized write. `v3d_map_usage_prep` then calls
  `v3d_flush_jobs_reading_resource(..., V3D_FLUSH_ALWAYS)`, which submits the frame's render job
  so far.
- `v3d_bo_map` then waits on the buffer (`v3d_bo_wait(..., "bo map")` in `v3d_bufmgr.c`). That
  wait is the printed message, and it lasts until the GPU has rendered the frame up to that draw.
- `glBufferData` takes the discard path, which allocates a new buffer and never waits.
- On a tiled GPU, the mid-frame submit also makes the GPU store and reload the tile buffers. This
  is why the CPU and GPU took turns in DSP3j (GUI thread 91-96% busy, 49-68% on CPU).

The same code cost the Beelink (Intel `iris`) about 1 ms per second in DSP3j, so its driver
evidently does not stall on this pattern. That is inferred from DSP3j's numbers; it was not traced
on the Beelink.

## What still limits the Pi, with the fix

- **With the fix, the GUI thread is still 91% busy and 62-65% on CPU,** and the main frame is
  still 27-28 ms. The SVS draw is now about 3 ms of that.
- **A py-spy profile (native stacks, idle samples kept) of the fixed build** got 107 GUI-thread
  samples before it lost the process, so treat it as an indication only.
  - 81% of the samples were in widget `paintEvent`s other than the SVS: the moving map's layer
    blits, the HSI and the tapes.
  - The off-CPU samples were libc waits under Python frames (probably GIL hand-offs with the
    map's five worker threads) and `QSemaphore::acquire` under QImage blits
    (`map/layers/__init__.py` `blit_window_image`, the HSI `_rotated_rose_image`).
- **None of that is in the SVS GL path,** so it is out of this item's scope. FLUSH1 (pyEfis#992)
  and FIXCOAL1 (pyEfis#995) address how often those widgets repaint.
- **The 252 remaining driver blocks** were not attributed. They are outside `SVSGLRenderer.draw`,
  most likely in Qt's own paint engine (glyph-cache or vertex uploads) or the QOpenGLWidget compose.

## Not covered

- **The fix ran as a probe patch, not as source.** `SVSGL_FIX=1` turns every `write(0, ...)` on
  the SVS's buffers into `allocate(...)`. That also covers the cached-layer uploads, which write
  only when their data changes.
- **No render-equality check.** `glBufferData` with the same bytes draws the same thing. The
  shipping item still has to show it with `tools/svs_capture.py` on both bench GPUs.
- **The Beelink was not re-measured.** Its driver does not take this path, so no change is
  expected. The shipping item checks for a regression.
- **Two displays were not re-measured with the fix.** One display was the scope.
- **The py-spy sample is small** (above).

## Reproduce

Run on the Pi, in a scratch checkout of `dev` (this run: `4ffbdada`). The DSP3j config
variants come from `docs/perf/dsp3j/build_config.py`, copied to `~/bench-scratch/aer8918/cfg`.
The scripts are in this directory.

```sh
D=~/bench-scratch/aer8918            # holds pyEfis/ (dev), cfg/, and the scripts here
flock -w 900 /tmp/pyefis-bench.lock sh $D/up.sh      # pyefis.service stopped, DDB-MAIN rule on HDMI-A-2
# trace runs (driver messages land in runs/<label>/journal1.txt; timing in probe1.jsonl.svsgl.jsonl)
flock -w 900 /tmp/pyefis-bench.lock sh $D/run.sh diag-base-perf DDB_PATCH=$D/svsgl_patch.py SVSGL_DIAG=1 V3D_DEBUG=perf
flock -w 900 /tmp/pyefis-bench.lock sh $D/run.sh diag-fix-perf DDB_PATCH=$D/svsgl_patch.py SVSGL_DIAG=1 SVSGL_FIX=1 V3D_DEBUG=perf
# the measured A/B, interleaved, no tracing
for p in 1 2; do
  flock -w 900 /tmp/pyefis-bench.lock sh $D/run.sh base-r$p
  flock -w 900 /tmp/pyefis-bench.lock sh $D/run.sh fix-r$p DDB_PATCH=$D/svsgl_patch.py SVSGL_FIX=1
done
flock -w 900 /tmp/pyefis-bench.lock sh $D/spy.sh fix DDB_PATCH=$D/svsgl_patch.py SVSGL_FIX=1   # py-spy, needs sudo
python3 $D/pyEfis/tools/dual_display_bench.py summarize $D/runs/pi5-* --json summary-pi5.json
python3 agg.py $D/runs/pi5-diag-*/probe1.jsonl.svsgl.jsonl
flock -w 900 /tmp/pyefis-bench.lock sh $D/down.sh    # restore
```

- `raw-pi5.tgz` holds every run directory: probe records, sampler, journal with the driver
  messages, and the py-spy raw profile.
- `summary-pi5.json` is the summarize output.
- **The Pi bench:** 2026-12-25, 15:52-16:13 UTC. labwc, Qt 6.8.2, Mesa 25.0.7.
  `pyefis.service` was stopped, and one window rule (`DDB-MAIN`) was added to
  `~/.config/labwc/rc.xml`, backed up first. Both were restored at 16:13 UTC, and the service
  came back active with no restarts and the frame monitor armed.
