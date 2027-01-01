# GLFIN1: the Pi 5 no longer waits for the GPU before every compose

Backlog item GLFIN1, [pyEfis#1093](https://github.com/billmallard/pyEfis/issues/1093), board AER-9375, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Measured 2026-12-29 (Pi matrix) and 2026-12-30
(Pi compose sync check, Beelink) with FRAME1's harness (`tools/dual_display_bench.py`, `docs/perf/frame1`). Both
trees were measured at the same base: dev = `cc9c658a`, fix = this branch on `cc9c658a`.

## What changed

`main()` sets Mesa's driconf option `force_gl_vendor` to `Broadcom (synced like Intel, pyEfis GLFIN1)` before the
QApplication exists, and only when a DRM device is driven by `v3d` (`/sys/class/drm/*/device/driver`). Qt 6.8's
`QOpenGLExtensions::flushShared()`, which runs before every compose of a repainted QOpenGLWidget, calls `glFlush` for a
`GL_VENDOR` containing "Intel" and `glFinish` for "Broadcom". `GL_RENDERER` still reads `V3D 7.1.10.2`.
`PYEFIS_GL_FINISH=1`, or a `force_gl_vendor` already in the environment, leaves it alone. Other GPUs are untouched:
the Beelink's Intel already took the `glFlush` path.

**Why a flush is enough on the V3D.** The Pi's kernel (rpi-6.18.y, `drivers/gpu/drm/v3d`): both of Qt's contexts
submit on one DRM fd, and each V3D queue's scheduler runs one job at a time (`v3d_sched.c`, `credit_limit = 1`), in
submission order. Once `glFlush` has submitted the widget's render job, the window's compose draw that samples its
texture runs after it. The compose sync check below tests that on real grabs.

**Other readers of `GL_VENDOR`.** In Qt 6.8.2: an exact-match `"Intel"` shader workaround for desktop compatibility
profiles (the Pi runs GL ES), the program-binary cache key and log strings. Nothing in pyEfis reads it.

## Pi 5, one 1920x1200 display: the flush row before and after

FRAME1's attributed run (`DDB_ATTRIB=1`), mean of two repeats, GUI-thread time per second (`tables-pi5.md`).

| Row | dev ms/s | dev off CPU | fix ms/s | fix off CPU | dev ms per SVS frame | fix ms per SVS frame |
|---|---|---|---|---|---|---|
| Main window flush, outside paint and compose | 257.0 | **172.3** | 120.5 | **11.6** | 16.95 | 6.55 |
| GL compose + swap of the main window | 70.3 | 0.1 | 104.9 | 4.1 | 4.63 | 5.70 |
| AI paint (glyph-cache waits, out of scope here) | 107.9 | 57.8 | 125.6 | 60.8 | 7.11 | 6.83 |
| **Busy (all rows)** | 979.5 | | 976.1 | | 64.6 | 53.0 |

- **The flush row's wait is gone:** 172 ms/s off CPU becomes 12. Per SVS frame the flush costs 6.6 ms, from 17.0.
- **A little of the wait moved into the compose, as COMPOSE1 predicted** (AER-9371: the texture upload may now block
  on a draw still in flight): 4.1 ms/s off CPU, 0.22 ms per compose. Per call the compose costs 1.1 ms more, mostly
  CPU.
- **The GUI thread is still busy 98% of the time**, now 81-83% on CPU (from 67-69%). It is CPU-bound: the next ms come
  from the map (9.1 ms/frame), the AI and HSI paints, and the compose's texture upload (COMPOSE1).

## SVS frames per second, before and after

Plain runs, worst of two repeats (all repeats in `tables-pi5.md` and the Beelink table below).

| Bench | Content | dev SVS/s | fix SVS/s | Change |
|---|---|---|---|---|
| Pi 5 | one display | 15.2 | **18.5** | +22% |
| Pi 5 | plus six-pack on a 1920x1080 second display | 10.5 | **11.3** | +8% |
| Beelink | one display | 30.1 | 30.1 | none |
| Beelink | plus six-pack second display | 18.6 | 20.0 | none (dev's repeats span 18.6-20.3) |

- **Pi, one display:** the 15/s floor is met with 3.5/s to spare (FRAME1: 0.3). The 25/s target is not met.
- **Pi, two displays:** the 15/s floor is still not met (11.3); the second window's paints and flush dominate there.
- **Beelink:** no change, as expected. Its Intel `GL_VENDOR` already took Qt's `glFlush`, and `main()` sets
  nothing there (no `v3d` device; no override line in any Beelink journal).
- **Two Beelink repeats were contaminated and rerun** (the originals are kept in `runs-contaminated/` of the raw
  data): `1win-dev-r2` read 6.9/s and `six-fix-r1` 5.5/s. They ran back to back, 13:42-13:47Z, while the sim bench
  reported busy (a flight for another issue was starting), and in exactly those two runs the Beelink's fix-gateway used
  46-48% CPU against 17-22% in every other run, most likely X-Plane traffic reaching its bus (not proven). One hit dev
  and one hit fix. The reruns (14:01-14:06Z, sim bench idle throughout) read 30.2 and 21.0, inside their siblings'
  range; the table uses them.

## No stale or torn frame

**The compose sync check** (`tools/gl_compose_sync_check.py`, on the Pi under labwc, `grim` grabs of the output). One
full-screen window: a QOpenGLWidget half and a raster half that carry the same frame number every frame, the GL half
under 60 or 200 full-screen additive quads of GPU work. A grab is good when both halves show the same frame and the GL
half is one colour with all its quads.

| Run | Sync | GPU load | Grabs | Good | Torn | Stale | Partial |
|---|---|---|---|---|---|---|---|
| finish-q60 | Qt's glFinish (dev) | 60 quads | 300 | 300 | 0 | 0 | 0 |
| flush-q60 | glFlush (this change) | 60 quads | 300 | 300 | 0 | 0 | 0 |
| finish-q200 | glFinish | 200 quads | 300 | 300 | 0 | 0 | 0 |
| flush-q200 | glFlush | 200 quads | 300 | 300 | 0 | 0 | 0 |
| control-lag (must read stale) | glFlush, raster half one frame ahead | 60 | 60 | 0 | 0 | **60** | 0 |
| control-drop (must read partial) | glFlush, no quads every 3rd frame | 60 | 120 | 26 | 0 | 0 | **94** |

- Both controls fail as they must, so the checker sees each fault on real grabs.
- **The first sync run (`sync-v1/` in the raw data) is void:** it read every grab "partial", controls included.
  `grim` returns a 16-bit (RGB565) capture on the Pi (60 red reads 57 in both halves), and the checker compared red with
  an absolute value. The checker now carries the frame number in steps of 8 and judges each half against the other.

**Live-window grabs.** Twelve `grim` grabs of the running EFIS on each tree, during the measured window (`runs/pi5-grab-*`,
PNGs not in the tarball). None shows a tear or a split. The AI's overlays are drawn into the same GL texture as the
terrain, so a stale AI would show only against the raster tapes; the sync check is the measured proof of that.

**Render equality.** `tools/svs_capture.py --offscreen` (KSBA, 500 ft, heading 087), twice with and twice without the
vendor switch: on the Pi all four PNGs are byte-identical (`9ed91e12...`). The Beelink (`dev` and `fix` trees, twice
each): all four byte-identical (`ec5f112a...`).

## Reproduce

```sh
# Pi 5 (labwc): dev/ and fix/ clones under D, DSP3j's cfg variants under CFG
sh docs/perf/glfin1/pi.sh            # sync check, the matrix, captures; restores itself
sh docs/perf/glfin1/pi.sh sync       # the sync check alone
# Beelink: waits for an idle sim bench, builds its own X holder and config
sh docs/perf/glfin1/bl.sh
python3 docs/perf/frame1/make_tables.py <runs dir> > tables-pi5.md
```

- `raw-pi5.tgz`: `runs/` (the matrix), `sync/` (the record), `sync-v1/` (the void first run), `cap/` (logs and
  sidecars), `pi-matrix.log`, `pi-sync.log`. `raw-beelink.tgz`: `runs/`, `runs-contaminated/`, `cap/`, `bl-4-main.log`, `bl-5-rerun.log`.
- Images (`docs/images/aer-9375/`): one live grab per tree on the Pi, and the Pi's svs_capture frame.
