# SVSGL2: orphan the SVS overlay VBOs (pyEfis#993, AER-8983)

SVSGL1 (`docs/perf/svsgl1/`) found the Pi 5's SVS wait. Each per-frame overlay upload overwrote
a prefix of a shared VBO with `QOpenGLBuffer.write(0, data, n)` (`glBufferSubData`). A draw earlier
in the same frame still reads that VBO, so Mesa's V3D driver submits the frame so far and blocks
until the GPU has finished it. This change ships SVSGL1's probe fix as source. In `svs_gl.py`,
`_draw_overlay_primitive`, `_draw_overlay_cached`, `_draw_text_quads` and
`_draw_text_quads_cached` now upload with `allocate(data, n)` (`glBufferData`, which orphans the
old store). The capacity bookkeeping that chose between the two calls is gone.

## Unit test

`tests/instruments/ai/test_svs_gl_upload.py` swaps in recording stand-ins for `QOpenGLBuffer`,
the VAO, the program and the `gl` module, then runs each upload path for a large, a smaller and
a large array. Dev overwrote a prefix on the smaller array.

- **On dev** (`11523f04`), all four paths fail: `['allocate', 'write', 'write']`.
- **With the fix**, all four pass. Every upload is an `allocate` of the exact ENU bytes, and the
  draw counts are unchanged.
- Two more tests pin that the cached layers still skip the upload when their source array and
  ENU frame are unchanged. These pass on dev and on the fix.

## Render equality (`tools/svs_capture.py`)

KSBA, lined up with runway 7 just short of it, 500 ft, heading 087, range 8 NM. Real terrain,
water, NASR, DOF and highways packs, `--offscreen`, 800x600. Each tree was captured twice, in the
order dev, fix, dev, fix (`cap.sh`).

![Pi 5 capture, identical on dev and fix](cap/pi5-plain.png)

*Pi 5 (V3D), `plain` variant: dev and fix give this same frame, byte for byte.*

| Variant | Pi 5 sha256 (dev x2, fix x2) | Beelink sha256 (dev x2, fix x2) |
|---|---|---|
| `plain`: no traffic | `59b9a09e17525ec4...`, all four identical | `249204d301007d8f...`, all four identical |
| `tfc-on`: `--traffic svs`, alert blink pinned on | `9818b33df2391a52...`, all four identical | `918995e32310d073...`, all four identical |
| `tfc-off`: `--traffic svs`, alert blink pinned off | `4bfd4506ffadb571...`, all four identical | `0e4861521efcd18c...`, all four identical |

- **Pin the blink when you capture traffic.** An alerted target's symbol is filled or hollow by
  `svs_traffic.flash_on(now)`, which reads the wall clock, and `svs_capture.py` does not pin it.
  My first traffic capture "differed" between dev and fix in 254 pixels, all on the amber TA
  symbol. That was the blink phase. The two unpinned hashes equal the pinned-on and pinned-off
  hashes above. `cap.sh` pins it with a small wrapper (`PIN_FLASH`).
- **The variants cover both changed upload paths.** Runway and PAPI geometry and the traffic
  symbols go through `_draw_overlay_primitive`, and the designator and tag text through
  `_draw_text_quads`. Water, highways, obstacles and airport flags go through the cached paths.
- Full sha256s, revisions and platform stamps are in `cap/*.png.json` (Pi) and `cap-beelink/*.png.json`
  (Beelink, Intel `iris`, xcb, captured by `bl.sh` on 2026-12-26 at 10:20Z). The two GPUs render
  differently from each other, as expected. Within each GPU, dev and the fix agree.

## Pi 5: DSP3j one display, dev vs fix

SVSGL1's recipe (`ab.sh`): labwc, one 1920x1200 window (DSP3j `main-1920x1200` config), the DSP3j
feed at 20 Hz, a 30 s warm-up, then 90 s measured. Interleaved, dev first.

| Pi 5, one display | SVS /s | Gap p95 ms | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|
| dev, repeat 1 | 10.1 | 138 | 63 | 41.5 (34.2 / 2.6 / 4.7) |
| dev, repeat 2 | 11.4 | 133 | 66 | 36.5 (27.3 / 2.8 / 6.4) |
| **fix, repeat 1** | **13.7** | 110 | 72 | 29.2 (19.1 / 2.5 / 7.5) |
| **fix, repeat 2** | **13.6** | 111 | 73 | 29.5 (18.9 / 2.9 / 7.6) |

- **The fix's worst repeat is 13.6/s, above SVSGL1's probe figures** (12.8 and 12.0/s). Dev's
  figures (10.1 and 11.4) match SVSGL1's dev runs (10.3 and 10.9).
- **The Pi still fails DSP3j's 15/s floor with one display.** SVSGL1 found the rest of the frame
  outside the SVS (map layer blits, HSI, tapes). This item does not address that.

**Driver trace and in-process timing** (`V3D_DEBUG=perf`, plus SVSGL1's timing patch
`docs/perf/svsgl1/svsgl_patch.py` with `SVSGL_DIAG=1`, one run each, about 135 s):

| Whole run | dev | fix |
|---|---|---|
| `Blocking on resource BO for bo map` (driver) | 1,527 | 186 |
| `SVSGLRenderer.draw` per SVS frame | 20.2 ms | 3.0 ms |
| `QOpenGLBuffer.write` (`glBufferSubData`) | 2,904 calls, 7.7 ms each | 0 calls |
| `QOpenGLBuffer.allocate` (`glBufferData`) | 29 calls, 0.12 ms each | 4,518 calls, 0.015 ms each |

The block count falls as it did on SVSGL1's probe (1,166 to 252). The 186 left over come from
outside `SVSGLRenderer.draw`, which no longer calls `write` at all.

## Beelink: DSP3j one display

`bl2.sh`, 2026-12-26, 12:46-12:56Z: the DSP3j recipe (a transient X server on `:0`, HDMI-2 forced on at
1920x1200, the `main-1920x1200` config, the 20 Hz feed). xplane-bench `/health` showed nothing
flying or queued and X-Plane not running, checked before and after every run. Interleaved, dev first.

| Beelink, one display | SVS /s | Air data /s | Gap p95 ms | GUI CPU % | fixgw CPU % (median) | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|
| dev, repeat 1 | 30.0 | 25.6 | 42 | 79 | 16 | 13.5 (10.2 / 1.8 / 1.6) |
| dev, repeat 2 | 29.8 | 27.7 | 47 | 83 | 16 | 13.9 (10.5 / 1.6 / 1.7) |
| **fix, repeat 1** | **29.8** | 27.0 | 47 | 82 | 16 | 13.7 (10.3 / 1.7 / 1.6) |
| **fix, repeat 2** | **29.9** | 27.4 | 47 | 84 | 16 | 13.8 (10.4 / 1.7 / 1.7) |

- **No regression.** The fix reads 29.8-29.9 SVS/s, against dev's 29.8-30.0 in the same hour and
  DSP3j's 29.9-30.2. The differences are within repeat spread. The Intel `iris` driver never took
  V3D's stall path, so no gain was expected either.
- **The bench was steady across all four runs**: fixgw CPU 16% and system CPU 32-34% in every run.
  The probe ended `active`, with no restarts, in every run.
- `summary-beelink.json` and `raw-beelink.tgz` hold this run.

**An earlier attempt is invalid** (`bl.sh`, 10:20-10:25Z, kept as `raw-beelink-attempt1.tgz`). dev
read 0.5 SVS/s and the fix 20.2, while xplane-bench sessions were flying through the bench gateway.
X-Plane and the 20 Hz feed were writing the same keys, and fixgw CPU was 39% in one run and 14% in
the other. On the sim bench, check `/health` first.

## Reproduce

On the Pi, scratch clones of dev and the fix sit side by side on `/data`, because the SD-card
root had only 569 MB free. Run each script under the bench lock.

```sh
D=/data/bench-scratch/aer8983        # dev/ (11523f04) and fix/ (43cc72d2) clones, these scripts
flock -w 900 /tmp/pyefis-bench.lock sh $D/cap.sh            # 12 captures, prints sha256 prefixes
setsid nohup sh $D/ab.sh > $D/ab.log 2>&1 < /dev/null &     # takes the lock itself; stops and restores pyefis.service
python3 $D/fix/tools/dual_display_bench.py summarize $D/runs/pi5-* --json summary-pi5.json
python3 $D/dev/docs/perf/svsgl1/agg.py $D/runs/pi5-diag-*/probe1.jsonl.svsgl.jsonl
grep -c "Blocking on resource BO" $D/runs/pi5-diag-*/journal1.txt
```

- `ab-down.sh` is the emergency restore if `ab.sh` dies part-way through.
- `raw-pi5.tgz` holds every run directory, and `summary-pi5.json` is the summarize output.
- **The Pi bench:** 2026-12-25, 22:12-22:27 UTC. labwc, Qt 6.8.2, Mesa 25.0.7. `pyefis.service`
  was stopped, and one `DDB-MAIN` window rule was added to `~/.config/labwc/rc.xml`, backed up
  first. Both were restored at 22:27 UTC. The service came back active with no restarts, and the
  frame monitor armed.
