# SVSTEX1: the same ground texture for 7 ms less of the Pi 5's GPU frame

Backlog item SVSTEX1, board AER-9538, epic [pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). It follows
GPUSPLIT1 (`docs/perf/gpusplit1`, pyEfis#1187), which measured the terrain's ground texture at 10.6 ms of the Pi 5's
45.7 ms GPU frame at 1920x1200. Measured 2026-12-31 against `dev` `277dc792`.

## The answer

**The texture looks the same and costs about a third as much.** The pattern, octaves, weights, fades and amplitude
are unchanged. Only how the shader gets the noise values changed.

| Pi 5, 1920x1200, GPU ms per SVS frame (V3D job trace, union) | Round 1 | Round 2 |
|---|---|---|
| dev (hashed noise) | 46.3 (46.2-46.4) | 46.4 (45.9-46.6) |
| **this branch (lattice texture)** | **39.3 (39.2-39.5)** | **39.3 (39.1-39.5)** |
| texture off (`terrain_texture: 0`), for scale | 35.5 (35.5-35.5) | |
| Saving against dev | **7.0** of the texture's 10.8 | **7.1** |

Three interleaved repeats of each, 90 s measured each. Every run is in `tables.md`.

- **The look on the Pi:** exact offscreen frames of the terrain on the V3D differ from dev by **at most 1 level of
  255 in any pixel**, in 3-7% of pixels, at all three poses below. Nothing differs by 2 or more.
- **The whole live screen:** dev and the branch differ by less than dev differs from itself 6 s later. The differences
  are the clock and the readouts, plus about 40 isolated terrain pixels, one level apart in the screen's RGB565.
- **The frame rate** rose from 21.1 to 22.2 per second. The GUI thread caps it near there (GPUSPLIT1, section 4).
- **The other boxes:** llvmpipe matches the Pi (at most 1 level everywhere). The Beelink's Intel GPU differs by 2 or
  more levels in 0.01-0.06% of pixels: a few soft spots where Intel's compiler had computed dev's hash differently from
  the V3D. Those spots now show the Pi's values. Intel's dev pattern already differed from the Pi's at the same points.

## What changed

The shader made value noise by hashing the four lattice corners around each pixel, in each of three octaves:
twelve hashes per pixel, each about 20 float operations (llvmpipe's IR), in highp. Now:

- `noise_lattice()` computes the same hash once on the CPU, for every point of the 512-cell period. The shader's
  `mod(p, 512.0)` already repeated the pattern there.
- That lattice is uploaded once as a 512x512 `GL_R8` texture (256 KB), with linear filtering and REPEAT wrap.
- `vnoise` reads it once per octave, at `(floor(p) + smoothstep(fract(p)) + 0.5) / 512`. The bilinear filter there
  computes the same smoothstep blend of the four corners as before. Three texture reads replace twelve hashes.

**Bit-identical lattice.** Mesa's shader compiler does not evaluate the hash in the order the GLSL is written. With
`p3 = (a, b, a)` it factors the dot product as `(a + c)(a + b) + a(b + c)`, with `c = 33.33` (read from llvmpipe's IR
dump). `noise_lattice()` evaluates in that order. Read back from the GPUs running dev's hash (`hashprobe.py` in
`raw-pi5.tgz`), the lattice equals the V3D's and llvmpipe's at all 262,144 points. In the order the GLSL is written
it differed at 72 points. The Beelink's Intel GPU differs from the V3D at 52 points. The unit test pins the V3D
read-back's hash.

**What is left of the 1-level difference:** the R8 texture rounds each hash value to 1/255, and the GPU's filter
weights have finite precision. A 1-level change in 3-7% of pixels is within that.

### Tried and not kept: skipping a faded octave's read

Where an octave's Nyquist fade is exactly zero, its term adds nothing, so its read can be skipped with identical
frames (byte-identical on llvmpipe and on the V3D). On the V3D it cost more than it saved: **40.4 ms** against 39.3
(round 2, `95f31a8d`). The branches cost more than the skipped reads. `6df84b87` takes it back out.

### Not tried

- `mediump`: across the 2-degree patch the coordinates reach about 1,500 cells in the coarsest octave and 14,000 in
  the finest, past the 2,048 where mediump stops holding whole cells.
- Fewer octaves, or a single pre-summed texture: both change the look, which this item rules out. The octave ratios
  (3.1, 9.7) do not tile into one texture.

## Pictures

Exact offscreen frames on the Pi 5's V3D (`svs_capture.py --offscreen --terrain-only`, 1248x1200, the AI's size on
the 1920x1200 screen), terrain only. Left dev, right this branch, half size:

![Hills near Santa Barbara, 2,500 ft: dev and the lattice texture side by side](captures/hills-side.png)

![Valley north of Santa Ynez, 1,600 ft](captures/valley-side.png)

![Coast west of Goleta, 4,500 ft](captures/coast-side.png)

Each pose's worst spot, 4x nearest-neighbour. The third panel marks every pixel that differs: grey by 1 level, white
by more (none on the Pi):

![Hills, worst spot, 4x](captures/hills-worst-4x.png)

![Valley, worst spot, 4x](captures/valley-worst-4x.png)

![Coast, worst spot, 4x](captures/coast-worst-4x.png)

The live screen (grim of HDMI-A-2, parked feed, half size), dev then this branch:

![Live screen, dev](captures/live-dev.png)

![Live screen, lattice texture](captures/live-tex.png)

| Frame | Pixels | Differ | By 1 level | By more | Max |
|---|---|---|---|---|---|
| Pi 5 V3D, hills | 1,497,600 | 6.98% | 104,527 | 0 | 1 |
| Pi 5 V3D, coast | 1,497,600 | 2.98% | 44,608 | 0 | 1 |
| Pi 5 V3D, valley | 1,497,600 | 6.40% | 95,875 | 0 | 1 |
| llvmpipe, hills / coast / valley | 1,497,600 | 6.70 / 2.90 / 6.66% | all | 0 | 1 |
| Beelink Intel, hills | 1,497,600 | 4.54% | 67,101 | 935 (0.062%) | 30 |
| Beelink Intel, coast | 1,497,600 | 1.80% | 26,894 | 131 (0.009%) | 9 |
| Beelink Intel, valley | 1,497,600 | 4.67% | 69,505 | 505 (0.034%) | 16 |

Every tree rendered each pose twice with identical hashes, on every GPU.

## The configurator twin

`renderSVS()` in makerplane-data's `configurator/public/editor.html` approximates the texture with one octave of its
own sin hash on the SRTM sample lattice. It never computed the shader's hash. The shader's pattern is unchanged, so
the twin needs no change, and it matches the shader exactly as well as before.

## Method

- **Pi 5** 8 GB, labwc, Qt 6.8.2, Mesa 25.0.7 (V3D 7.1), main window on HDMI-A-2 at 1920x1200. GPUSPLIT1's harness
  unchanged: DSP3j's `main-1920x1200` config, the 20 Hz feed, 30 s warm-up, 90 s measured, the V3D kernel job trace
  (`GPUTRACE=1`), union of the queues per frame. `pi.sh` runs both rounds. The texture-off runs use GPUSPLIT1's
  `notex` switch on dev.
- **Round 1** (10:55-11:23 CST): dev, the branch at `ebfe32cf` and texture-off, interleaved, three repeats, then
  parked live grabs and the offscreen captures. **Round 2** (11:31-11:54 CST): dev, `ebfe32cf` (as `lat`) and
  `95f31a8d` (as `skip`), interleaved, three repeats, then the captures of all three trees.
- **Thermals:** the soft temperature flag was set in every run, as in GPUSPLIT1, at 80-83 C. The GPU read 950-960 MHz
  throughout. Dev, branch and texture-off were interleaved, so they share that state.
- **Captures:** `svs_capture.py --offscreen --terrain-only`, each pose twice per tree; `crops.py` makes the images and
  the difference counts. Poses: hills `34.45 -119.75 2500 ft hdg 20 pitch -3`; coast `34.43 -119.84 4500 ft hdg 270
  pitch -2`; valley `34.60 -120.15 1600 ft hdg 100 pitch -4`. Pi and Beelink use the GLO-30 tiles of
  `/data/makerplane-data`; llvmpipe in the sandbox used SRTM3, so its frames differ from theirs in terrain.

## What this does not cover

- **One flight scenario for the timing:** GPUSPLIT1's feed near Santa Barbara. More ground on screen costs both
  textures more. The saving is per pixel of textured ground, so it should scale with ground, not shrink.
- **Bill's eye.** These are measurements of the frame. Whether the glass looks the same to him is his call, from these
  captures or the bench.
- **The Beelink's GPU time** was not measured. GPUSPLIT1 found its GPU is never the limit.

## Reproduce

```sh
# Pi: D holds dev/ (pyEfis dev), pyEfis/ (this branch) and, for round 2, lat/ (a worktree at ebfe32cf)
D=/data/bench-scratch/aer9538
printf 'cd %s; sh pyEfis/docs/perf/svstex1/pi.sh "(smoke|dev-r[1-3]|tex-|notex-|cap-|caps)" > pi.log 2>&1\n' "$D" > $D/go.sh
setsid nohup sh $D/go.sh > /dev/null 2>&1 < /dev/null &
# round 2
TREES="dev lat pyEfis" sh pyEfis/docs/perf/svstex1/pi.sh "(smoke-tex|dev-r[4-6]|lat-|skip-|caps)"
# tables and pictures
python3 docs/perf/svstex1/tables.py <round 1 runs> <round 2 runs> > docs/perf/svstex1/tables.md
python3 docs/perf/svstex1/crops.py <runs>/caps docs/perf/svstex1/captures
```

`raw-pi5.tgz` holds both rounds' probe, sampler, journal and per-job GPU summary for every run, the capture logs, and
the three GPUs' read-back lattices with `hashprobe.py`.

## Benches: every change, and the restore

- **Pi 5**, 10:17-11:54 CST, under `/tmp/pyefis-bench.lock`, with `~/.bench-session` written for each round:
  `pyefis.service` stopped, labwc window rule `DDB-MAIN` added. Both restored after each round: rule removed,
  `pyefis.service` active with 0 restarts, no ftrace instance left, `~/.bench-session` removed. The hash probe ran
  once under the lock beside the live display. The live checkout and config were not touched. Scratch on
  `/data/bench-scratch/aer9538`.
- **Beelink**: the hash probe and `svs_capture --offscreen` beside the live kiosk, under the bench lock; nothing
  restarted. Scratch in `~/bench-scratch/aer9538`.
