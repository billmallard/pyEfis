# FIXCOAL1: FIX values once per frame, not once per message

Backlog item FIXCOAL1, [pyEfis#995](https://github.com/billmallard/pyEfis/issues/995), board AER-9059.
It follows DSP3j (`docs/perf/dsp3j/README.md`) and FLUSH1 (`docs/perf/flush1/README.md`).
Code: `src/pyefis/fix_coalesce.py`, installed by `main.py` and drained by the AI's frame clock.
Measured on the Beelink on 2026-12-26 with DSP3j's harness and configs.

## What changed

The pinned pyavtools client emits `valueChanged` on its own thread for every message, so each one reached the GUI
thread as a queued call per connected slot. pyEfis now replaces the client's `handle_value` in place. For a float key
it does what the library does (flags, value, clamp, timestamp, output, `valueWrite`), but the `valueChanged` waits.
The GUI thread then emits it once, with the latest value, and the slots run as direct calls.

- **Drained** at each tick of a visible attitude indicator's frame clock, before it samples the pose. A screen or
  window with no ticking clock drains one frame (33 ms) after the last drain.
- **Not held:** quality flags (annunciate, old, bad, fail), aux data, `valueWrite`, bool, int and str keys (button
  presses, counters and messages are events), and every write pyEfis makes itself.
- **Off switch:** `FixCoalesce: false` in the `main` config.

## Results

All rows: Beelink N150, X11, main window 1920x1200 on HDMI-2 (forced on as in DSP3j and FLUSH1), DSP3j's 36 keys,
90 s per run. The feed toggled IAS's fail flag every 2 s (`FLAG_KEY=IAS`, new in this change; see below).
`dev` = d2eca77a. `br` = 617e4f7c (final) or e01cd6bf (before the fallback cadence fix, which touches only
screens with no frame clock).

| Run | Rev | Feed | SVS /s | Air data /s | Gap p95 ms | Queued calls ms/s | Flag: median / max ms | Flag shown in first frame |
|---|---|---|---|---|---|---|---|---|
| dev r1 | d2eca77a | 50 Hz | 15.4 | 15.3 | 88 | 250 | 65 / 187 | 45 of 45 |
| dev r2 | d2eca77a | 50 Hz | 15.2 | 15.2 | 88 | 251 | 61 / 196 | 45 of 45 |
| dev r3 | d2eca77a | 50 Hz | 20.1 | 19.8 | 67 | 231 | 50 / 132 | 45 of 45 |
| dev r4 | d2eca77a | 50 Hz | 19.9 | 19.7 | 67 | 229 | 54 / 94 | 45 of 45 |
| br r1 | e01cd6bf | 50 Hz | 29.6 | 28.9 | 52 | 18 | 50 / 66 | 45 of 45 |
| br r2 | e01cd6bf | 50 Hz | 29.5 | 28.9 | 52 | 21 | 38 / 77 | 45 of 45 |
| **br r3** | **617e4f7c** | 50 Hz | **30.1** | 29.4 | **47** | 17 | 50 / 73 | **45 of 45** |
| **br r4** | **617e4f7c** | 50 Hz | **30.0** | 29.3 | **50** | 18 | 43 / 89 | **45 of 45** |
| dev | d2eca77a | 20 Hz | 29.8 | 26.8 | 48 | 104 | 49 / 66 | 45 of 45 |
| br | e01cd6bf | 20 Hz | 30.2 | 28.3 | 48 | 13 | 44 / 68 | 45 of 45 |

Runs were interleaved dev, br, dev, br. r1-r2 ran 16:25-16:34 UTC, r3-r4 16:49-16:58.

**The gateway changed between batches.** Another session, on Bill's direction and under the bench lock, moved
`~/src/fix-gateway` from `dev` (83b2d47c) to `session/attx1-attitude-seam` (fix-gateway#771, 11a62901) at 16:40Z. At 16:47Z it
switched the autopilot to `attitude`, which restarted fixgw with `MAVLINK` off, `XPLANE_INNER` on, and no SITL or relay.
Each dev/br pair ran on a single setup:

| Batch | Time (UTC) | Gateway |
|---|---|---|
| r1-r2, 20 Hz pair | 16:25-16:39 | `dev`, SITL bench on |
| engine page r1 pair | 16:41-16:46 | attx1 branch, switch `ours` |
| r3-r4, engine page br r2 | 16:49-17:00 | attx1 branch, switch `attitude`, no SITL |

- **Done-when, line by line.** The one-display SVS at 50 Hz is at or over 25/s on both final repeats (30.1, 30.0). The
  gap p95 is under 100 ms on both (47, 50). Every flag change was shown in the first frame after it (45 of 45 on each
  run, none missed).
- **The queued-call time is what fell.** It went from 229-251 to 17-21 ms a second at 50 Hz, and from 104 to 13 at 20 Hz.
- **At 20 Hz nothing is lost.** SVS 30.2 against 29.8, air data 28.3 against 26.8, gap p95 equal.
- **dev was faster in the second batch** (SVS 15 to 20). The gateway change above explains it: the SITL bench stopped
  feeding fixgw. Each pair ran on one gateway: 15.3 against 29.5 before the change, 20.0 against 30.0 after.

### Flag changes

The probe starts a clock on the FIX client thread when IAS's fail flag changes (a direct connection runs there). It
stops the clock at the first main-window frame that repaints an airspeed instrument. "Shown in the first frame" means
no main-window frame was flushed between the change and the one that showed it. Flags are not held by this change,
and their latency fell with the load (dev max 94-196 ms, br 66-89 ms). The milliseconds include the wait for the next
frame clock tick (up to 33 ms, FLUSH1's pacer) and that frame's own paint (about 14 ms).

### A screen with no frame clock

The stock engine page as the main window (no attitude indicator), 50 Hz feed, slowest gauge instance:

| Run | Rev | Main flushes /s | Slowest ArcGauge /s | Slowest VerticalBar /s | Gap p95 ms |
|---|---|---|---|---|---|
| dev | d2eca77a | 90.9 | 45.7 | 45.4 | 19 |
| br | e01cd6bf | 26.1 | 18.2 | 18.2 | 30 |
| **br** | **617e4f7c** | 37.0 | **29.3** | **29.3** | 31 |

The two branch rows ran on different gateways (table above). The final row's control is the dev row from before
16:47Z. The cap is set by the 33 ms drain, not by CPU headroom, so the gateway change should not move it much.
That pair is still not like for like. The first two rows are one pair.

The first fallback armed 33 ms after the first value following a drain. A steady feed then drained every 33 ms plus up
to one feed interval, and the gauges fell to 18/s. 617e4f7c arms for what is left of 33 ms since the last drain, so
the gauges hold about 30/s. That is the display frame rate, under dev's 46/s at this feed and over the 25/s target.
At 20 Hz and below, a gauge cannot change faster than the feed either way.

## Not covered

- **Pi 5 not measured.** Its limit is the SVS GL draw (SVSGL1), so this change is not expected to lift its SVS.
- **Two displays at 50 Hz not measured.** The done-when names the one-display case.
- **The engine page at a 50 Hz feed is now capped at the frame rate** (29/s against dev's 46/s; table above).
- **The SITL autopilot bench** (SITLBENCH1) ran beside fix-gateway until 16:47Z, then stopped (gateway table above).
- **The final engine-page row has a control from a different gateway setup** (see the engine table).
- **A first run attempt is kept but invalid.** `runs-attempt1/`: the new flag timer crashed the probe (`gui.Main`
  shadows `parent()`); fixed in e01cd6bf before any counted run.
- No oracle covers the display frame rate or flag latency.

## Reproduce

On the Beelink, in `~/bench-scratch/aer9059` (scripts in `raw-beelink.tgz`):

```sh
sh setup.sh d2eca77a <branch sha>        # dev and br scratch checkouts, dev given br's harness
systemd-run --user --unit=aer9059-drive sh -c \
  'flock -w 900 /tmp/pyefis-bench.lock sh drive.sh > drive.log 2>&1'
python3 br/tools/dual_display_bench.py summarize runs/*
python3 classes.py runs/*nosvs*
```

`drive.sh` runs the 50 Hz pairs and the 20 Hz check. `drive2.sh` runs the engine page. `drive3.sh` repeats the 50 Hz
pairs and the engine page at the final revision. Each one stops `pyefis.service`, holds X on `:0`, forces HDMI-2 on,
and restores the kiosk on exit. Every restore ended with `pyefis.service` active, `NRestarts=0`, HDMI-A-2 back to
`disconnected` and `~/.bench-session` removed. The bench's own checkout (`~/src/pyEfis`, 7ceab78e) was not touched.
