# RND1a evidence: round 480x480 gauges as a second pyEfis process

Every file here is produced by a script in this directory.

## Offscreen renders (layout and fit)

`offscreen_{att,hsi,eng}_masked.png`, `offscreen_sheet.png`: each round config
loaded the way `pyefis.main` loads it, built at 480x480 on the test mock bus
(every key auto-defined by `tools/render_instrument.py`), then masked to the
inscribed circle. Rendered on the Beelink for its real fonts:

```sh
QT_QPA_PLATFORM=offscreen python docs/aer-8618-evidence/render_round.py OUT round_att.yaml
QT_QPA_PLATFORM=offscreen python docs/aer-8618-evidence/render_round.py OUT round_hsi.yaml
QT_QPA_PLATFORM=offscreen python docs/aer-8618-evidence/render_round.py OUT round_eng.yaml
```

One config per process: a second `gui.initialize` in one process leaves the
first window's widgets behind. The attitude is a GL widget, which an offscreen
grab cannot draw, so the ATT render is blank there; the bench frames show it.
The RPM value reads 100 because the mock bus gives every key a 0-100 range.

## Bench run (Beelink, X11)

`measure.sh` runs as the `sim_follow.py` start hook (`session.sh start`)
during an X-Plane session, from a scratch copy of this branch
(`~/bench-scratch/aer8618/repo`) and a copy of the bench's live config tree
with the round files added (`~/bench-scratch/aer8618/cfg`). It never restarts
or touches the live pyEfis. In order:

1. Waits 120 s for X-Plane data, then samples the main pyEfis and Xorg alone
   for 60 s (`sample.py`: CPU from `/proc/<pid>/stat`, GPU render-engine busy
   time from the i915 DRM fdinfo).
2. Starts the three round gauges through `paint_probe.py` (the `pyefis` entry
   point plus a paint-event counter, one JSON line every 10 s) at
   `-geometry 480x480+1440+0` (ATT), `+1440+600` (HSI) and `+960+600` (ENG).
3. Grabs the X screen with `ffmpeg -f x11grab` 6 s after the start (`boot.png`),
   waits 60 s, samples all five processes for 120 s, then grabs `live_1..3.png`
   10 s apart, reading the bus beside each grab (`bus.log`).
4. Stops the gauges, samples the main display alone for 60 s again, and grabs
   `after.png`.

The round windows sit on top of part of the main display, because the bench
has one monitor. The main pyEfis process itself is not restarted or
reconfigured.

## Results: xplane-bench session 18e966088ac0, 2026-12-22 10:47-11:32Z

Session `fp8-ksmx-rnav30-missed`, flown by the driver. (The first submission,
`0652ec22886b` with the demo9 profile, was refused at load by the driver, so
it never flew.) The bench ran dev `e88d18ae`, the main display its own
configurator panel. The round gauges ran from this branch at `f11cdbee`. Raw
files are in `raw/`. CPU is a percentage of one core (the box has 4). GPU is
render-engine busy time.

| Interval | main pyEfis CPU / GPU | Xorg CPU / GPU | ATT | HSI | ENG |
|---|---|---|---|---|---|
| main alone, 60 s (10:49Z) | 88.1 / 32.7 | 1.8 / 4.5 | | | |
| three gauges, 120 s (10:51Z) | 98.2 / 33.4 | 3.8 / 3.0 | 0.7 / 0.0 (failed, see below) | 31.7 / 0.0 | 14.8 / 0.0 |
| main alone again, 60 s (10:54Z) | 88.6 / 33.6 | 1.9 / 4.8 | | | |
| ATT alone (rerun), 60 s (10:57Z) | 104.4 / 30.7 | 2.2 / 3.8 | 33.5 / 5.0 | | |

Paint rate, from `paint_probe.py`, as the mean of the 10 s intervals:
- **ATT**: 30.3 GL frames/s, which is the AI's frame clock.
- **HSI**: 42 paints/s of the HSI widget.
- **ENG**: 37 `ArcGauge` paints/s across both gauges, and 24 screen paints/s.

HSI and ENG are raster widgets, drawn on the CPU and copied by Xorg, so their
own GPU time is zero.

The main display's CPU moved between 88 and 104% across the four intervals, but
this bench is noisy. Two identical runs differed by 16 points in AER-5669's
measurement. Its GPU share held between 30.7 and 33.6%.

**The first ATT launch never showed live data.** The gateway dropped it 2 s after start:
`fixgw.netfix - Dropping client 127.0.0.1 port 40884: it stopped reading and
its send queue is full (10000 messages)`. The SVS start-up (the 3M-polyline
highway database load) held the process's reader while X-Plane streamed at
30 Hz. pyavtools reconnected, but its reconnect sends only `@l` and never
re-sends the `@s` subscriptions (`pyavtools/fix/client.py`, `ClientThread.run`).
So nothing arrived again, and the link watchdog marked every value failed for
the rest of the run: `bench_att_first_launch_failed.png`. The rerun
(`att_rerun.sh`, same session) was not dropped and drew live. HSI and ENG
were never dropped.

Frames: `bench_full_hsi_eng.png` (three gauges, the ATT failed), `bench_full_att.png`
(the ATT rerun), `bench_{att,hsi,eng}_masked.png` and `bench_sheet.png`. Each
face is cropped at 1:1 from those frames and masked to the 480 px circle.

## HSI readout_layout: inside (Bill, 2026-12-22)

Bill rejected the first HSI face, because its readouts sat outside the circle.
The round HSI now uses `readout_layout: inside`.

- `bench_hsi_inside_masked.png` and `bench_hsi_inside_unmasked.png`: the round
  HSI at head `a352db19`, live beside the main pyEfis in xplane-bench session
  `c670e0adff44` (2026-12-22 23:34Z), cropped 1:1 from an x11grab frame.
  Commands: `hsi_inside_live.sh`; raw output: `raw/hsi_inside_*`. In this
  session X-Plane's navigator had no course, so CRS reads `---` and the NAV
  flag shows. Over 60 s the HSI drew 45-46 paints/s at 29.5% CPU, beside the
  main display at 98.0% CPU and 33.7% GPU.
- `hsi_inside_ab.py`: renders the four existing layouts at two sizes, using
  this branch's HSI module and `dev`'s. All eight image hashes are identical.
