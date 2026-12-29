# COMPOSE1: the Pi 5's main-window compose, and why pyEfis cannot shrink it

Backlog item COMPOSE1, [pyEfis#1097](https://github.com/billmallard/pyEfis/issues/1097), board AER-9371, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-29 on `dev` (`cc9c658a`) with
FRAME1's harness (`tools/dual_display_bench.py`) and method. GLFIN1 (#1093) had not landed, so this is measured on
`dev` as it stood. Every number below is in `analysis.txt`, which `analyze.py` builds from `raw-pi5.tgz`.

## The answer

| | Pi 5, one 1920x1200 display |
|---|---|
| The compose row (`compose_swap:EFIS`), two repeats | **69.2 and 74.8 ms/s**, 4.57 and 4.95 ms a compose, 0.0-0.1 ms/s off CPU (FRAME1: 68.6, 4.6) |
| SVS /s, two repeats (no probe) | 15.3-15.6 (FRAME1: 15.3-15.6) |
| Where its CPU goes | **56% Mesa's texture upload** (`v3d_texture_subdata`, CPU tiling), **36% Qt's copy of the whole window image** (`QImage::detach`), 3.5% swap, 3% other, 1% draws |
| How much is uploaded | the dirty region's bounding box: 0.65 of the window on 26% of composes, 0.99-1.00 on 73%, nothing on 1% |
| What a smaller box buys | 0.66 ms per megapixel; the most pyEfis could remove is 0.8 Mpx, so **0.5 ms a compose**, and only by paying for a second compose |
| Fix in pyEfis | **none found.** Nothing was changed, so there is no after-run and no capture to compare |
| Fixes outside pyEfis | Mesa `fa7779c9` (unreleased) doubles the tiling's speed on the Pi 5; Qt `78b521d694` (unreleased) copies only the box, which buys us almost nothing |

The definition of done asks for the compose row and SVS/s before and after, and a capture of the live window. No
change in our code moves the row, so this record has the before only. The Mesa route is drafted as a separate
item for Bill (below).

## Where the compose's CPU goes

`perf record` on the GUI thread only, 20 s inside the measured window at 1999 Hz, DWARF call graphs (`perf.sh`,
`fold.py`). The compose is everything under `QPlatformBackingStore::rhiFlush`: 2914 of 28846 on-CPU samples (10.1%,
against FRAME1's 7.0% share of wall time; perf's own stack copies slow the run).

| Phase | Share of the compose | Native frames |
|---|---|---|
| Texture upload | 55.9% | `QRhi::endFrame` -> `_mesa_TexSubImage2D` -> `v3d_texture_subdata` -> `v3d_move_pixels_general_percpp` (+ `v3d_get_uif_no_xor_pixel_offset`) |
| Whole-image copy | 36.2% | `QBackingStoreDefaultCompositor::toTexture` -> `QImage::detach` -> `QImage::copy` -> libc memcpy |
| Swap | 3.5% | `QWaylandGLContext::swapBuffers` -> `eglSwapBuffers` |
| Other | 3.2% | frame begin and end, clears, GL state |
| Draws | 1.3% | the two textured quads (the AI's texture, then the backing store over it) |

Symbols: Qt and Python from Debian's debuginfod; Mesa from the matching `mesa-libgallium-dbgsym` .deb
(`25.0.7-2+rpt4`, build ID `d727d62c...`), unpacked into perf's build-ID cache without installing it.

**Both big costs are memory passes over the whole window, on the CPU, every compose.**

- **The copy.** Qt 6.8.2's `toTexture` (`src/gui/painting/qbackingstoredefaultcompositor.cpp`) calls
  `image.detach()` on the backing-store image before every upload. That image is always shared
  (`QWaylandShmBackingStore::toImage()` returns a copy of the shm buffer's QImage), so the detach copies all
  1920x1200x4 bytes, 9.2 MB, whatever the dirty region. Qt's `dev` branch fixed it on 2026-11-01 (`78b521d694`,
  "copy only the dirty part for upload"); it is in no release Debian ships.
- **The upload.** Qt uploads `dirtyRegion.boundingRect()` in one `glTexSubImage2D`. Mesa's V3D driver stores a
  sampled texture in the GPU's UIF tiling and converts into it on the CPU, 4x4 pixels at a time, through a
  function pointer per tile. Upstream Mesa inlined that loop on 2026-11-05 (`fa7779c9`, "broadcom/common: always
  inline the tiling helpers"); its own figures for this case on a Pi 5 are 5804 -> 12227 MB/s (UIF, 4 bytes a
  pixel, store). It is on Mesa's `main` and in no release tag yet.

## Why the box is the whole window

Qt logged the region of each of 2039 composes (`QT_LOGGING_RULES=qt.qpa.backingstore.debug=true`, run
`region-1win`):

| Bounding box, share of the window | Composes | What it is |
|---|---|---|
| 0.00 | 20 | only the AI changed: no upload |
| 0.65 | 522 | `(0,0 1248x1200)`: the AI's rectangle |
| 0.99-1.00 | 1497 | the AI's rectangle plus the right column (`1910x1200` and the like) |

`geom.py` (run `geom-1win`) put every painted widget on the window:

| Widget | Rectangle | Paints/s |
|---|---|---|
| AI (its `QOpenGLWidget` viewport) | 0,0 1248x1200 | 15.0 |
| HSI, airspeed, altimeter and trend tapes, their readouts, `DescribedInstrument` | all inside the AI's rectangle | 15.0 |
| MovingMap | 1248,0 662x545 | 9.8 |
| FlightPlan (tab page) | 1255,577 652x618 | 5.8 |

**Qt adds the AI's whole rectangle to the repaint whenever any other widget is dirty.**
`QWidgetRepaintManager::sync` (`src/widgets/kernel/qwidgetrepaintmanager.cpp`, Qt 6.8.2) keeps a dirty
render-to-texture widget out of the raster repaint only when nothing else is dirty. Otherwise it adds that
widget's full geometry to `dirty` and `toClean`, and the backing store under the AI is repainted and uploaded. Every
gauge sits inside that rectangle and changes every frame, so the 1248x1200 box is fixed. The map and the flight
plan page widen it to the full window whenever they paint with it.

## What a smaller region would buy, measured

`comptime.py` (run `comptime-1win`) timed each of 915 composes (`aboutToCompose` to `frameSwapped`, wall and thread
CPU) and caught the region Qt logged inside it:

| Box | Composes | CPU a compose, median / mean |
|---|---|---|
| 1.50 Mpx (the AI's rectangle) | 199 | 4.11 / 4.28 ms |
| 2.29 Mpx (plus the right column) | 716 | 4.56 / 4.80 ms |

Least squares: **CPU ms a compose = 3.29 + 0.66 x box Mpx.** The slope agrees with the upload alone: Mesa's
5.8 GB/s at 4 bytes a pixel is 0.69 ms per Mpx. The intercept holds the whole-window copy, which does not depend on
the box.

## What Qt allows, tried

| Lever | Result |
|---|---|
| **Smaller dirty regions** | The box cannot get below the AI's 1.50 Mpx while any gauge is dirty (above). Keeping the map and flight plan out of the AI's flush would save at most 0.5 ms (0.66 x 0.79 Mpx), and only by giving them a compose of their own, which costs at least the 3.3 ms fixed part. Net loss, so not built. Throttling the gauges would change what the pilot sees, so it is out of scope. |
| **The backing-store texture upload** | Qt 6.8.2 has no API or environment switch for the upload: one `glTexSubImage2D` of the box from client memory, into an RGBA8 texture whose tiling Mesa chooses. Nothing in Mesa's V3D driver turns the tiling off for a sampled texture, and a buffer-object upload, which Mesa could do on the GPU, is not on Qt's path. |
| **The whole-image copy** | Inside Qt's compositor, with no setting around it. Removed upstream (`78b521d694`). With our box at 0.65-1.0 of the window, copying only the box would save about 0.15 ms a compose on average. |
| **Swap** | 3.5% of the compose (about 0.16 ms). Nothing to win. |
| **Taking the AI out of the window's compose** (a native child window for its GL) | Not tried: the tapes and HSI sit on top of the AI, and a native child window would cover them. That changes what is drawn. |

**So the compose is Qt's and Mesa's, not ours.** The one lever with a real gain is Mesa's tiling. If its 2.1x
holds for our upload, the compose loses about 0.8 ms (from the slope) to 1.4 ms (from the profile share) per
frame, 12 to 21 ms/s at 15 SVS/s. That is an estimate from Mesa's own benchmark; it was not run here.

## Follow-up drafted (workspace backlog)

| Item | What | Status |
|---|---|---|
| MESATILE1 | Run a Mesa with `fa7779c9` on the Pi: wait for Raspberry Pi to package a release that has it, or build the packaged 25.0.7 with that one commit and pin it on the bench, then measure this row before and after | needs-Bill: it changes the platform's graphics driver |

- **For GLFIN1:** today the upload never waits on the GPU, because Qt's `glFinish` in `flushShared` has already
  drained it. Without that `glFinish`, the upload writes a texture the previous compose's draw may still be reading,
  so a wait could move into this row. Noted on GLFIN1's board issue.
- **For AIGLYPH1:** the AI's glyph-cache fills reach the same `v3d_texture_subdata` (FRAME1), so MESATILE1 would
  speed those too.

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, PyQt 6.9.0, Python 3.13.5, Mesa 25.0.7-2+rpt4 (V3D 7.1), kernel 6.18.29. Main
  window on HDMI-A-2 (1920x1200), DSP3j's `main-1920x1200` config, the 36-key feed at 20 Hz, 30 s warm-up, 90 s
  measured.
- **Rates:** `1win-r1`, `1win-r2` (no probe). **The compose row:** `attrib-1win-r1`, `-r2` (`DDB_ATTRIB=1`).
- **Diagnostics** (each perturbs the rate a little; none is a rate measurement): `perf-1win` (`perf.sh`),
  `region-1win` (Qt's backing-store log), `geom-1win` (`geom.py`), `comptime-1win` (`comptime.py`). The two patches are
  `DDB_PATCH` files: they read widget state and Qt's log and change nothing drawn.

## Reproduce

```sh
# Pi: D holds pyEfis/ (this branch). Runs the matrix under /tmp/pyefis-bench.lock and restores the bench.
D=/data/bench-scratch/aer9371
setsid nohup sh $D/pyEfis/docs/perf/compose1/pi.sh '<label regex>' > $D/pi.log 2>&1 < /dev/null &
# Labels: 1win, attrib-1win, region-1win, perf-1win (pi.sh); geom-1win, comptime-1win (matrix-extra.txt).
# perf-1win: fold perf.data afterwards, outside the lock (the command is in perf.sh).
python3 docs/perf/compose1/analyze.py <runs dir> > docs/perf/compose1/analysis.txt
```

`raw-pi5.tgz` holds `runs/` (every run directory, `perf.folded` in place of the 483 MB `perf.data`) and the three
matrix logs.

## Benches: every change, and the restore

- **Pi 5, 2026-12-29, two batches under `/tmp/pyefis-bench.lock`:** 10:00-10:24 and 12:07-12:13 CST
  (`~/.bench-session` written for each). `pyefis.service` stopped and two labwc window rules added (`rc.xml` backed
  up first). After each batch, `rc.xml` restored, `pyefis.service` active and its frame monitor armed,
  `~/.bench-session` removed. The live checkout and config were not touched. A first try at the second batch timed
  out on the lock (exit 7, three other runs ahead of it) and was relaunched.
- **`linux-perf` installed with apt** (09:51). **It also installed the 6.18.50 kernel and copied it into
  `/boot/firmware`**, which would have changed the bench's kernel at the next reboot. The boot files were put back
  to 6.18.29 by hand, doing what the package hook does: `kernel_2712.img`, `kernel8.img`, both initramfs, the dtbs
  and overlays, each checked with `cmp` against the 6.18.29 files. The 6.18.50 packages are still installed, so the
  next kernel package operation will copy 6.18.50 in again. Whether the bench takes 6.18.50 is Bill's call. `perf`
  is left installed.
- **Mesa's debug file** (63 MB) is left in `~/.debug/.build-id/d7/` for later profiles; nothing was installed for it.
- **The probes are off by default and never ran in the live service.**
