# MESATILE1: Mesa with upstream fa7779c9 on the Pi 5 -- measured, and it buys nothing on today's dev

Backlog item MESATILE1, [pyEfis#1136](https://github.com/billmallard/pyEfis/issues/1136), board AER-9470, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Follows COMPOSE1 (`docs/perf/compose1`). Measured
2026-12-30 on the Pi 5 bench, `dev` at `d8668f03` (GLFIN1 merged), with FRAME1's harness and method.

## The answer

The packaged Mesa (`25.0.7-2+rpt4`) was rebuilt with the one upstream commit, `fa7779c9` ("broadcom/common: always
inline the tiling helpers"). The build is correct and really inlined. **It does not move the compose row or SVS/s.**

| Pi 5, `dev` `d8668f03` | stock 25.0.7-2+rpt4 | our build, no change (control) | our build + fa7779c9 |
|---|---|---|---|
| **One display:** SVS /s, two repeats | 21.2-21.6 | 21.2-21.7 | 21.3-21.4 |
| **One display:** compose row (`compose_swap:EFIS`), ms/s | 187.1 (180.2-194.0) | 178.6 (173.5-183.7) | 185.1 (180.1-190.1) |
| of it on CPU, ms/s | **119.9** | **119.8** | **119.8** |
| ms per compose | 8.82 | 8.47 | 8.82 |
| **Two displays** (plus the six-pack): SVS /s | 13.5 | 13.5 | 13.6 |
| **Two displays:** compose row, ms/s (all CPU) | 77.6 (76.5-78.7) | 79.3 (77.4-81.2) | 73.9 (72.0-75.8) |
| ms per compose | 5.87 | 6.02 | 5.61 |
| Texel round trip (`texcheck.py`) | exact | exact | exact, byte-identical to stock |
| `svs_capture` frame, twice each | `9ed91e12...` | - | `9ed91e12...` (identical) |

- **One display: no change.** The compose's CPU time is 119.8-119.9 ms/s under all three libraries. COMPOSE1 predicted
  12-21 ms/s less.
- **Two displays: at most 4 ms/s** (0.26 ms a compose), with the repeats 72.0-75.8 against 76.5-78.7. SVS/s does not
  move.
- **Nothing drawn changes:** every texel uploaded reads back exactly, under each library. The offscreen SVS frame
  is byte-identical. The live grabs look the same (image below).
- **Recommendation: do not put the patched driver on the bench, or on anything else.** The bench was left on the stock
  driver, as it was. `pin.sh` installs or removes the build in one command if Bill wants it anyway.

![Live grabs of the main window on HDMI-A-2, stock Mesa (top) and fa7779c9 (bottom), half size](https://raw.githubusercontent.com/billmallard/pyEfis/9e915cb133670a188c4e63883f512459046e0da3/docs/images/aer-9470/live-grab-stock-vs-tile.png)

*Live `grim` grabs of the running EFIS, grab 6 of 12 in each grab run, stock above and fa7779c9 below (scaled to
half size). The traffic target, heading and map differ because the feed moves; nothing else does.*

## Why COMPOSE1's estimate did not hold

`perf record` on the GUI thread, 20 s inside the measured window at 1999 Hz, DWARF call graphs (COMPOSE1's
`perf.sh` and `fold.py`, runs `pi5-perf-1win-*`). The compose is everything under `QPlatformBackingStore::rhiFlush`.

| | stock | ctl | tile |
|---|---|---|---|
| On-CPU samples, GUI thread | 34,482 | 35,093 | 35,358 |
| The compose | 4,896 (14.2%) | 5,016 (14.3%) | 4,702 (13.3%) |
| Texture upload (`v3d_texture_subdata`) | 2,608 (53% of the compose) | 2,659 (53%) | 2,508 (53%) |
| of it, the tiling loop | 2,592 | 2,644 | 2,495 |
| Hottest frame in the tiling | `v3d_move_pixels_general_percpp` 2,364, `v3d_get_uif_no_xor_pixel_offset` 211 | the same, 2,402 and 236 | **`v3d_store_tiled_image` 2,492** (the helpers are inlined into it) |
| Whole-image copy (`QImage::detach`) | 1,937 (40%) | 2,027 (40%) | 1,852 (39%) |

- **The new code ran, and it costs the same.** Under tile the two out-of-line helpers are gone from every stack and
  the samples land in `v3d_store_tiled_image`, but the loop takes 2,495 samples against 2,592 (stock) and 2,644 (ctl).
  The differences are within run-to-run noise. perf slows the run (18-21 SVS/s in these three runs, `tables-pi5.md`,
  rows `perf-*`; not rate measurements), and slows our two unstripped builds more than stock. Per compose, ctl
  against tile, both ours: 7.1 against 6.9 tiling samples. The attributed runs above, without perf, are the
  measurement: 119.8 ms/s of compose CPU for both.
- **The function-call overhead upstream removed is not what limits our upload.** About 3.1 ms of each compose goes to
  tiling 1.5-2.3 Mpx (6-9 MB), roughly 2-3 GB/s. Upstream's 5804 -> 12227 MB/s is a 256x256 image (256 KB). Our source is the
  9.2 MB window image that `QImage::detach` has just copied, larger than the Cortex-A76's caches. **Most likely the loop
  waits on memory** (reading the source, writing the GPU buffer), so removing instructions saves nothing. That is an
  inference from the profile; no memory counters were read.
- **COMPOSE1's estimate assumed upstream's 2.1x would carry over to our upload size.** It does not, so its 12-21 ms/s
  was never there to win. Since COMPOSE1, dev has also moved: GLFIN1 lifted one display from 15 to 21 SVS/s, and the
  compose row now includes 60-70 ms/s off CPU (the upload waiting for the GPU, as COMPOSE1 and GLFIN1 predicted). That
  does not change the conclusion: the CPU part is unchanged by the commit.

## Is the build right?

- **Source.** `mesa_25.0.7-2+rpt4.dsc` and its two tarballs from `archive.raspberrypi.com/debian/pool/main/m/mesa/`,
  sha256 matching the `.dsc`. The `.dsc` is signed by a Raspberry Pi developer key that is not in the bench's
  keyrings, so the signature was not checked (see Risk). `dpkg-source -x` applied the package's 11 patches.
- **Configuration.** The package's own `debian/rules override_dh_auto_configure`, with the package's build flags, in a
  trixie chroot on `/data` (`chroot-setup.sh`): nothing was installed on the bench's root filesystem except the
  `debootstrap` package. Only the `libgallium-25.0.7-2+rpt4.so` target was built; that one file holds the V3D driver.
- **The commit.** `fa7779c9.patch` (from gitlab.freedesktop.org, sha256 `9f7ee810...`; fetched, not
  committed here) applies to 25.0.7 with every hunk at offset -1, no
  fuzz. The patched tiling object (`common_v3d_tiling.c.o`) has **39,232 bytes** of text; upstream's message gives
  3.9 KB before and 39 KB after, so the inlining happened. Restoring the commit's source after the first fault build
  and rebuilding gives a byte-identical library (`cmp`).
- **Which library each process ran.** Every probe process's `/proc/<pid>/maps` (`runs/*/libgallium.txt`) and every
  texcheck run name the library it mapped: `/usr/lib/...` for stock, `src/out/ctl` or `src/out/tile` for ours.
  `LD_LIBRARY_PATH` chose it per process; the installed driver was not touched during the matrix.
- **The control.** "ctl" is our own build of the same source with no change. It matches stock within run-to-run
  noise in every row, so our build is a fair stand-in for the package, and any difference between ctl and tile is the
  commit's.

## Does it change anything drawn?

**The texel round trip** (`texcheck.py`). Seeded random texels uploaded with `glTexImage2D`, then
`glTexSubImage2D` at odd offsets (Qt's backing-store call), drawn 1:1 into a framebuffer, read back and compared
byte for byte. Sizes cover the layouts Mesa picks (4x4 and 8x8 small, 16x64, 61x37, 256x256, the main window's
1920x1200 with the 1248x1200 AI box and the 652x618 flight-plan box, the second display's 1920x1080), at 4 bytes a
texel and at 1 (the glyph cache's).

| Library | Result | Read-back bytes |
|---|---|---|
| stock (twice) | all exact | identical to each other |
| ctl | all exact | identical to stock |
| tile (twice) | all exact | identical to stock |
| **mut** (positive control: one texel per utile misplaced, per-pixel path) | **fails**: 61x37, 1920x1200 (the ragged flight-plan box), 64x64 at 1 byte | - |
| **mut2** (positive control: one utile in four misplaced, the aligned path fa7779c9 changes) | **fails**: 25% of every window-sized upload (374,400 of 1248x1200) | - |

Both controls fail, so the check sees a fault in either tiling path. Neither control touches the 256x256 and 512x512
cases or the small ones (other layouts, or the XOR variant of UIF), so for those the check's sensitivity is not
shown; the window-sized uploads, which are the ones that matter here, are covered.

**The offscreen SVS frame.** `tools/svs_capture.py --offscreen` (KSBA, 500 ft, heading 087), stock and tile, twice
each: all four PNGs byte-identical, `9ed91e12...`, the same hash GLFIN1 recorded on this bench.

**Live grabs.** Twelve `grim` grabs of HDMI-A-2 during each measured window (`runs/pi5-grab-1win-*`), one pair in
`docs/images/aer-9470/`. No tear, no garbage, no missing texture.

## The bench's Mesa, and the one-command pin

- **The bench runs** `mesa-libgallium 25.0.7-2+rpt4` (`/usr/lib/aarch64-linux-gnu/libgallium-25.0.7-2+rpt4.so`, sha256
  `2ce1ced8...`), as before this item. It was **not** left on the patched build.
- **The repository's candidate is `26.2.2-1~bpo13+0~rpt1`**, which does not contain `fa7779c9`. The bench is not held
  at 25.0.7; nothing in this item changed that.
- **`pin.sh on`** diverts the packaged file aside with `dpkg-divert`, installs `src/out/tile`'s library in its place,
  holds the six Mesa packages and restarts pyEfis. **`pin.sh off` undoes all of it in one command** and checks the
  package with `dpkg --verify`. Both take the bench lock.
  Tested once each way on 2026-12-30 (`pin.log`): `on` installed the build (sha256 `1eea161d...`) and pyEfis came up
  on it; `off` restored the packaged file (`2ce1ced8...`), `dpkg --verify` passed, no hold or diversion remained, and
  pyEfis came back `active` with `NRestarts=0`.

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, PyQt 6.9.0, Mesa 25.0.7-2+rpt4 (V3D 7.1.10.2), kernel 6.18.29. Main window on
  HDMI-A-2 (1920x1200), DSP3j's `main-1920x1200` config; the second display is the six-pack on HDMI-A-1 at 1920x1080 in
  the same process (GLFIN1's `six`). The 36-key feed at 20 Hz, 30 s warm-up, 90 s measured.
- **The matrix** (`pi.sh`): plain runs (`1win`, `six`) for the rates, `DDB_ATTRIB=1` runs (`attrib-*`) for the compose
  row, each under stock, ctl and tile, interleaved, two repeats. Then the grab runs and the captures. One lock
  window, 14:49-15:52 CST.
- **Thermals.** The SoC was at 60 C when the matrix started and 74-77 C at every later run start; `get_throttled` read
  `0xe0000` throughout (throttling has occurred since boot, none at the time). The variants were interleaved, so any
  drift falls on all three.
- **texcheck ran between runs** (`tex-between-runs.sh`): each one starts when a run ends, in the 5 s gap and the next
  run's 30 s warm-up, never in a measured window. The first texcheck pass (`tex-v1/`) is void: a PyOpenGL argument
  error after the first case, under every library.
- **mut2** was built during the two grab runs (whose rates are not compared) and checked before the lock was
  released (`mut2.sh`).

## Reproduce

```sh
# Pi 5. D holds dev/ (origin/dev), m/ (this directory) and src/.
cd $D/src
P=http://archive.raspberrypi.com/debian/pool/main/m/mesa
for f in mesa_25.0.7-2+rpt4.dsc mesa_25.0.7.orig.tar.xz mesa_25.0.7.orig.tar.xz.asc mesa_25.0.7-2+rpt4.debian.tar.xz; do
  curl -sfO "$P/$f"; done
curl -sfL https://gitlab.freedesktop.org/mesa/mesa/-/commit/fa7779c9.patch -o fa7779c9.patch
echo "9f7ee8102d73bd1795faf5daf194df7ca134f0ff1a1a443f698dbed874406346  fa7779c9.patch" | sha256sum -c
cd $D
sh m/chroot-setup.sh                 # once: the trixie build chroot on /data
setsid nohup sh m/go.sh > go.log 2>&1 < /dev/null &   # build under the lock, then the matrix
sh m/pi.sh perf-                     # the profile pair alone
python3 docs/perf/frame1/make_tables.py runs > tables-pi5.md
python3 docs/perf/mesatile1/perf_split.py runs > perf-split.txt
```

`raw-pi5.tgz`: `runs/` (every run; `perf.folded` in place of `perf.data`), `tex/`, `tex-v1/` (void), `cap/` (logs),
`build.log`, `mut2.log`, `pi.log`, `pi2.log`, `go.log`, `tex2.log`, `pin.log`.

## Benches: every change, and the restore

- **Contamination of another run, 2026-12-30 09:47-10:04 CST.** I started the chroot setup and then the Mesa compile
  **outside the bench lock** while AER-9468's matrix held it. The compile ran on all four cores 10:00-10:04 and was
  then paused (SIGSTOP) until it could run under the lock. The overlap and the six affected run labels are on
  AER-9468. Every later step ran under `/tmp/pyefis-bench.lock`.
- **Installed on the bench:** `debootstrap` (apt). Left installed.
- **`pin.sh` cycle** (16:55-17:00 CST, under the lock): on, then off. The bench ended on the packaged file.
- **Left on `/data`:** `/data/bench-scratch/aer9470/` (8.1 GB: the chroot, the build tree and the four
  libraries). `pin.sh on` needs `src/out/tile`; delete the directory once nobody wants that.
- **Changed and restored by `pi.sh`:** `pyefis.service` stopped, two labwc window rules added; after each pass the
  rules were removed, the service restarted (`active`, `NRestarts=0`) and `~/.bench-session` removed. The live checkout
  and config were not touched.
