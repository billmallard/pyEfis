# FLUSH1: one main-window flush per attitude frame

Backlog item FLUSH1, [pyEfis#992](https://github.com/billmallard/pyEfis/issues/992), board AER-8908.
It follows DSP3j ([pyEfis#984](https://github.com/billmallard/pyEfis/issues/984), `docs/perf/dsp3j/README.md`).
Code: `src/pyefis/flush_pacer.py`, hooked into `gui.Main` and the AI's frame clock.
Measured on the Beelink on 2026-12-25 with DSP3j's harness and configs.

## What changed

The main window holds its `UpdateRequest` until a visible attitude indicator's frame clock ticks. One flush then carries
the attitude and every readout change since the last flush. Widgets keep their own `update()` calls.

- **Every tick releases the hold**, whether or not the pose changed. A parked aircraft's readouts therefore still flush
  at the clock's rate (30 Hz).
- **A hidden AI releases at once.** A held flush goes out after 200 ms if no tick comes. A window with no visible AI is
  not paced at all.
- **The second window is not paced** (out of scope: DSP3j found that capping it lost frames).

## Results

All rows: Beelink N150, X11, main window 1920x1200 on HDMI-2 (forced on as in DSP3j), 20 Hz feed of 36 keys, 90 s per
run. `dev` = 4ffbdada, `br` = this branch, `ctl` = 730f2014 (the revision DSP3j measured). Ranges are min-max over
repeats.

| Config | Runs | SVS /s | Main air data /s | Six-pack /s | Gap p95 ms |
|---|---|---|---|---|---|
| dev, two displays (six-pack 1920x1080) | 4 | 16.2-17.2 | 13.8-14.4 | 8.1-8.6 (**fail**) | 208-215 |
| ctl (DSP3j's code), two displays | 2 | 16.0-16.3 | 13.8-14.3 | 8.1-8.2 (**fail**) | 213-216 |
| **br, two displays** | 4 | **17.1-17.4** | 17.1-17.4 | **15.2-16.0 (floor)** | **76-77** |
| dev, one display | 2 | 30.6-30.8 | 20.2-20.3 | - | 105-107 |
| **br, one display** | 2 | 29.7-29.8 | **27.1-28.3** | - | **45-50** |

- **Done-when, two displays:** six-pack at or over 15/s on every repeat (worst 15.2, 1.01x the floor). SVS at or over 15
  (worst 17.1). Gap p95 better, not worse (76-77 against 208-215).
- **One display:** air data up from 20 to 27-28/s and the gap p95 halved. The SVS stays at 30.
- **Parked aircraft** (`FEED_KEYS=parked`: attitude, position and TAS held still, air data and engine moving). The AI's
  clock finds no new pose, and the airspeed tape and the numerical readouts repaint at 20.3/s, the feed rate (dev: 21.2).
  Every change therefore shows within one 50 ms feed tick, far inside the 1 s line.
- **Screen with no SVS** (the stock engine page as the main window, no AI). The pacer is inactive and the gauges match
  dev: ArcGauge 139.6 against 139.8 paints/s, VerticalBar 262.5 against 263.3, gap p95 18.6 against 19.1 ms.
- Per-run detail: `tables.md` (harness summary) and `parked-nosvs.txt` (per-class paints/s). Raw data: `raw-beelink.tgz`.

## Not explained, and what this does not cover

- **Today's Beelink is slower with two displays than DSP3j's was.** DSP3j read dev at SVS 26 and six-pack 13.2. Today
  the same code (`ctl`) reads 16 and 8.2, and the one-display rows match DSP3j (SVS 30, air data 20, gap p95 about 100).
  So the bench changed, not the code. Candidates, none tested: the standing SITL autopilot bench (SITLBENCH1) now
  running beside fix-gateway, and the monitor on HDMI-1. Every comparison here was run in the same hour on the same
  bench, so the gain is like for like. The DSP3j probe switch gained six-pack 13.2 to 17.0 yesterday; the pacer gains
  8.2 to 15.2-16.0 today.
- **The margin is thin.** The worst repeat is 15.2 against the 15 floor. A slower day on this bench could fail it.
- **The SVS is not faster with two displays** (16-17 on dev, 17 on the branch). The six-pack's gain comes from the
  main window's flushes it no longer waits behind.
- **Pi 5 not measured.** DSP3j's probe doubled the Pi's six-pack (3.6 to 7.1), still far below the floor. The Pi's limit
  is the SVS's GL draw (SVSGL1).
- **The harness's main-window frame count includes held requests.** The probe counts each `UpdateRequest` in
  `QApplication.notify`, before the pacer's event filter can hold it. On the branch, read the `Screen` paints/s as the
  main window's real flush rate (one display: 33-34 against dev's 50-51).
- **Touch:** a tap's repaint can wait up to one clock tick (33 ms at 30 Hz). Touch latency was not measured here.

## Reproduce

On the Beelink, in `~/bench-scratch/aer8908` (scripts are in `raw-beelink.tgz`):

```sh
sh setup.sh 4ffbdada <branch sha>        # dev and br scratch checkouts, dev given br's harness
systemd-run --user --unit=aer8908-drive sh -c \
  'flock -w 900 /tmp/pyefis-bench.lock sh drive.sh > drive.log 2>&1'
python3 br/tools/dual_display_bench.py summarize runs/*
python3 classes.py runs/*parked* runs/*nosvs*
```

`drive.sh` stops `pyefis.service`, holds X on `:0`, forces HDMI-2 on, runs every configuration, and restores the kiosk on
exit. `drive2.sh` is the control pass (`ctl`, `dev` and `br`, two each). Both restores ended with `pyefis.service`
active, `NRestarts=0`, HDMI-A-2 back to `disconnected` and `~/.bench-session` removed.
