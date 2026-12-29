# AIGLYPH1: the AI's heading labels kept refilling Qt's glyph cache on the Pi 5

Backlog item AIGLYPH1, [pyEfis#1095](https://github.com/billmallard/pyEfis/issues/1095), board AER-9373, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). FRAME1 (`docs/perf/frame1/README.md`) found every
V3D `Blocking on resource BO for bo map` inside the AI's paint, in `QOpenGLTextureGlyphCache::fillTexture`.
Measured 2026-12-29 on the Pi 5 with FRAME1's harness and method, `dev` `cc9c658a` against this branch.

## Which text

FRAME1's own gdb stacks name it. 272 of its 273 caught blocks enter through
`QPainter::drawText(QPointF const&, QString const&, int, int)` called from Python on `QOpenGL2PaintEngineEx`. The
remaining one is a pitch-ladder `QGraphicsTextItem::paint`. The AI's only call of that `drawText` overload is the
horizon heading label (`_draw_horizon_heading`, `ai_widget.py:1724` on `dev`). Today's `dev` gdb run repeats it:
146 of 148 blocks through that overload, 2 through the pitch ladder.

## Why it refilled

The label was drawn upright inside the rolled frame by `translate(x, y)` then `rotate(+roll)`, undoing the frame's
`rotate(-roll)`. The product leaves m11 and m22 at 1 plus or minus an ulp or two, which `QTransform` treats as a pure
translate. Qt 6.8.2's GL engine still keys the glyph cache on the matrix's scale:

- `QOpenGL2PaintEngineExPrivate::drawCachedGlyphs` (`src/opengl/qopenglpaintengine.cpp`) builds the cache transform
  as `QTransform::fromScale(|m11|, |m22|)` for a translate-type matrix. `fromScale(1.0000000000000002, ...)` is a
  `TxScale` transform, not `TxNone`.
- `QFontEngine::glyphCache` finds a cache with `qtransform_equals_no_translate` (`src/gui/text/qfontengine.cpp`),
  which compares m11..m22 exactly once either transform is more than a translate.
- `QFontEngine::setGlyphCache` keeps four caches per font engine and GL context and drops the oldest.

On the Pi (aarch64), 206 of 601 rolls between -30 and +30 degrees left the label matrix off identity
(`QTransform` in the Pi's PyQt). The feed rolls continuously, so the labels kept making new cache keys. Each new
cache filled every label glyph into a texture an earlier draw was still reading, and Mesa's V3D waited for it.

## The change

- **Labels draw with a pure translate.** The label's anchor (the tick top on the rolled horizon) is mapped through
  the same rolled transform, and the label is drawn after `resetTransform()` + `translate(anchor)`. The linear part
  is exactly the identity at every roll, so there is one cache key.
- **Every label is warmed once.** With one cache, each label still filled the texture the first time it turned into
  view (round 1 below: 10 blocks a run, 3 s apart at the feed's 10 deg/s and the served screen's 30 deg labels, 2 of
  them inside the measured window). The first draw now puts every label in the cache in a transparent pen, at the
  local point the visible draw uses. Qt keys a cached glyph on that local position, not the translate.
- Tests: `tests/instruments/ai/test_horizon_heading_glyph_cache.py` pins an exact identity linear part at every roll
  from -30 to +30 degrees (fails on `dev`), the labels' device positions against the old rotate-back (< 1e-9 px), and
  the warm-up (once, transparent, covering every later visible draw).

## Results, Pi 5, one 1920x1200 display, full 20 Hz feed

Two rounds, each under one hold of the bench lock. Round 1 (10:24-10:49 CST) interleaves `dev` and the first
commit (translate only). Round 2 (11:51-12:04 CST) runs the branch with the warm-up against round 1's same-day `dev`
runs; three sibling items' matrices ran on the Pi between the rounds. Raw data: `raw-pi5.tgz`.

**Driver blocks** (`V3D_DEBUG=perf`, `Blocking on resource BO for bo map`, the only kind printed):

| Run | Whole run | Measured window (90 s) | gdb, native stacks in its 100 s window |
|---|---|---|---|
| `dev` | 210 | **140** | 148: 146 heading-label `drawText(QPointF, ...)`, 2 pitch-ladder `QGraphicsTextItem` |
| Fix, translate only (round 1) | 10 | 2 | 3: 1 heading label, 2 pitch ladder |
| **Fix, with the warm-up (round 2)** | 11 | **0** | 1: pitch ladder |

- **The DoD's measured window is clean in round 2.** Ten of its 11 messages print within 50 ms of the window's first
  show (`gui.initialize`: the first paint's overlay `drawImage`, `Show` and `Resize` handling), the eleventh 3 s later,
  and measuring starts 26 s after that.
- **The heading labels' blocks are gone.** No gdb stack in round 2 goes through the label's `drawText`.
- **One source remains, outside this item: the pitch ladder.** Its numbers are `QGraphicsTextItem`s that the view
  rotates with bank; `dev` and both fix rounds caught 1-2 of them per 100 s under gdb. Rotated text keys its cache on
  `QVector2D(m11, m12).length()`, which is single precision, so its keys repeat far more often than the labels' did
  (x86: 2 values over 6,001 rolls, 1.0 for 99.3%). It can still print in a measured window; round 2's 90 s window had
  none. Not changed here (the text is drawn rotated, so a fix would change how it is drawn).

**The AI paint row** (attrib runs, exclusive, the SVS draw taken out):

| Run | AI paint ms/s | ms a paint | Of it, CPU | Off CPU | SVS /s (attrib) |
|---|---|---|---|---|---|
| `dev` r1 | 111.1 | 7.25 | 49.9 | 61.2 | 15.3 |
| `dev` r2 | 106.0 | 6.93 | 50.2 | 55.8 | 15.3 |
| Fix, translate only r1 | 53.2 | 3.31 | 52.1 | 1.1 | 16.1 |
| Fix, translate only r2 | 53.2 | 3.28 | 52.2 | 1.0 | 16.2 |
| **Fix, with the warm-up r1** | **50.5** | **3.24** | 50.3 | **0.1** | 15.6 |
| **Fix, with the warm-up r2** | **52.3** | **3.34** | 51.7 | **0.6** | 15.7 |

- **The AI's paint halves: 7.1 to 3.3 ms a paint, and its off-CPU time goes from 56-61 to 0.1-0.6 ms/s.** The CPU
  part is unchanged (50-52 ms/s); what came out is all waiting on the V3D. That matches FRAME1's estimate for this
  row (57 ms/s off CPU, 3.8 ms a frame).
- The AI paint is now 1.8x the Beelink's 1.8 ms (FRAME1), against 3.9x before: the CPU gap FRAME1 measured for our
  other code.

**Frame rate** (plain runs, no probe):

| Run | SVS /s | Frame gap p95 | Main frame ms (paint / swap / other) |
|---|---|---|---|
| `dev` | 15.2 | 98 ms | 29.6 (19.3 / 2.3 / 8.0) |
| Fix, translate only | 16.2 | 74 ms | 27.9 (16.4 / 2.3 / 9.1) |
| **Fix, with the warm-up** | **16.1** | **73 ms** | 27.9 (16.8 / 2.3 / 8.8) |

- **One run each, so read it as a direction, not a size:** about 1 SVS frame/s more and 25 ms off the p95 frame
  gap. FRAME1's repeats spread 15.3-15.6 on `dev`. The time saved moves to the next limit, Qt's `glFinish` (GLFIN1).

## Frames: pixel-identical at fixed poses

![Pi 5 AI frame, heading 87, roll -20.7: dev and fix byte-identical](ulp-087-l21-fix.png)

*Heading 87, pitch 3, roll -20.7 on the Pi, the fix's frame. `dev`'s frame at this pose is byte-identical
(`ulp-087-l21-dev.png`). At this roll `dev`'s label matrix had m11 = 1 + 1 ulp, the case that used a second glyph cache.*

`frames.txt` lists every frame's sha256 (first 16 hex digits): 11 poses, `dev` and fix, two repeats each, in both
rounds (88 frames).

- **87 of 88 match `dev` byte for byte**: level, banked both ways to 28 degrees, the four off-identity rolls, and two
  poses with terrain drawn.
- **The 88th (round 2, fix, `ulp-213-l17`) differs from its own repeat in one pixel**, by 1 in the blue channel, on
  a pitch-ladder digit ("-20"), text this change does not draw. Repeating that pose 10 times per tree (`rep.sh`)
  gives the same two frames from both trees: `dev` 6 of one and 4 of the other, the fix 3 and 7. The pitch ladder's
  rotated text varies by one count from run to run at that pose, on `dev` too. The set of frames each tree produces
  is the same.

## Method

- **Pi 5**, labwc, Qt 6.8.2, PyQt 6.9.0, Mesa 25.0.7. FRAME1's config (`main-1920x1200`, the Pi's live config of
  2026-12-24, heading labels every 30 degrees), 30 s warm-up, 90 s measured, the 36-key feed at 20 Hz. `pi.sh` runs
  the whole matrix under the bench lock, interleaving `dev` and fix.
- **attrib** runs (`DDB_ATTRIB=1`) give the AI paint row: exclusive wall time in the AI's paint with the SVS draw taken
  out, its CPU time, and wall minus CPU (off CPU). **drv** runs add `V3D_DEBUG=perf`; the probe logs each Mesa
  message and whether the measured window was open (`driver.measured_window` in `dual_display_bench.py attrib`).
  **gdb** runs attach FRAME1's `gdb_blocks.py` for 100 s of the measured window and take a native stack at each
  block. **Rate** runs carry no probe.
- **Frames:** `capture.py` is `tools/svs_capture.py --offscreen` with the heading marks on (interval 30, as served),
  1024x600, at fixed poses, each tree twice. The poses include rolls where `dev`'s label matrix was off identity on
  the Pi (28, -20.7, -17.4, -29.9 degrees), the cases that used a second cache; at the other rolls it was exactly
  identity, so those frames check the placement only.

## Reproduce

```sh
# Pi: D holds dev/ (the base) and fix/ (this branch)
D=/data/bench-scratch/aer9373
setsid nohup sh $D/fix/docs/perf/aiglyph1/pi.sh > $D/pi.log 2>&1 < /dev/null &            # round 1
PFX=v2- setsid nohup sh $D/fix/docs/perf/aiglyph1/pi.sh 'frames|fix-' > $D/pi.log 2>&1 < /dev/null &  # round 2
python3 tools/dual_display_bench.py attrib <run dirs> --json attrib.json
python3 tools/dual_display_bench.py summarize <rate run dirs>
```

## Bench

- **Pi 5, 2026-12-29.** Round 1 10:24-10:49 CST and round 2 11:51-12:04 CST, each under one hold of
  `/tmp/pyefis-bench.lock` with `~/.bench-session` written: `pyefis.service` stopped and FRAME1's two labwc window
  rules added (`rc.xml` backed up first). After each round `rc.xml` was restored, `pyefis.service` was active with
  0 restarts and the frame monitor armed, and `~/.bench-session` was removed. The repeats (`rep.sh`, 12:44 CST, under
  the lock) were offscreen captures beside the running service; nothing was stopped.
- The live checkout (`~/pyEfis`) and config were not touched. Scratch was `/data/bench-scratch/aer9373`, deleted at
  the end. Sibling items (COMPOSE1, MAPPAINT2, GLFIN1, AER-9366, AER-9372) held the bench between the holds.
