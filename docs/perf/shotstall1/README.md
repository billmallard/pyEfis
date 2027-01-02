# SHOTSTALL1: the first screenshot's GUI stall (pyEfis#1234, AER-9727)

QUICK2 (`docs/perf/quick2/README.md`, "The screenshot") found that `save_screenshot` stalled the
Pi 5's GUI thread for 2.9-3.0 s under labwc, at the frame supervisor's 3 s limit. The supervisor
killed four of seven QUICK2 capture runs right after the grab.

## Where the time went

It is the first grab in a process, not every grab. It is not the grab's painting, either.

- **First grab 1.79-1.81 s; later grabs 0.05-0.08 s** in the same process (live config, `dev`
  `de31e0a5`, supervisor off). The PNG save costs 0.22-0.24 s every time. QUICK2 took one grab per
  fresh process, so it only ever measured a first grab.
- **One widget took 1.69 s of the 1.8 s.** Grabbing each visible widget on its own, deepest first,
  before the window grab: the first one grabbed (`FlightPlan`, 652x618) took 1.69 s. Its own paint is
  4 ms on a second grab. The other 24 widgets took about 0.1 s together.
- **The time is `resizeEvent`s on screens never shown.** cProfile over that grab: altimeter tapes
  building 5,320 text items (1.3 s), plus AI, airspeed, VSI, HSI, radio, about and data-status
  resizes. None of these widgets is on the screen being shown.
- **Qt does this by design.** Qt defers a widget's first resize event until it is shown. In Qt
  6.8.2 (`qwidget.cpp`), `QWidget::grab` calls `prepareToRender`, which for a visible widget calls
  `window()->sendPendingMoveAndResizeEvents(true, true)`. That recurses over the whole window,
  hidden screens included. So the first grab of anything lays out every never-shown screen in one
  call. Every render path (`grab`, `render`) goes through `prepareToRender`.

## The fix

`main.py`: the SIGUSR1 handler now delivers those pending move and resize events itself before the
grab (`PendingGeometry`, `ScreenshotJob`). It sends them in Qt's order (parent before child, a
parent's children read after its resize), with updates off as Qt does. It works in slices of about
50 ms, one slice per 100 ms handler tick, so the GUI thread gets back to its loop between slices.
The grab and save then happen in one tick and find almost nothing pending.

- The work is the work the grab did before, moved out of one call. No widget sees an event it
  would not have seen.
- The slice cannot split one widget's resize. The largest was 0.45 s (QUICK2 config), so that is
  the floor on the stall.
- The log line now gives the grab+save time and the slices:
  `screenshot save -> /tmp/pyefis_screenshot.png (True) in 0.33 s; 604 pending resizes first, in 12 steps, longest 0.45 s`.
- Unchanged: the eglfs skip (AER-2002), the GL repaint after the grab (AER-6639), the supervisor's
  3 s limit, and `save_screenshot` itself (`tools/dual_display_bench.py` still grabs through it
  directly).

## Results (Pi 5, labwc, 2027-01-02)

Longest GUI-thread stall per boot, as the frame monitor logged it and wrote it to
`frame_monitor_stats.json`. The supervisor was armed in every run, with its state in a scratch
`XDG_STATE_HOME`, so no kill would count against the live unit.

**B. Live config** (`~/makerplane/pyefis/config`, 1920x1200, live fix-gateway link). Two SIGUSR1
per boot, 15 s apart.

| | boots | shots | files written | supervisor kills | longest stall per boot |
|---|---|---|---|---|---|
| `dev` `de31e0a5` | 3 | 6 | 6 | 0 | 2.08, 2.13, 2.15 s |
| fix `38728215` | 5 | 10 | 10 | 0 | 0.51, 0.48, 0.64, 0.54, 0.49 s |

**C. QUICK2's widget config** (`main-q2`, the config of QUICK2's kills) with the 20 Hz feed of all
keys (`tools/dual_display_bench.sh`, `FEED_KEYS=all`). Two SIGUSR1 per run, 20 s apart.

| | runs | shots | files written | supervisor kills | longest stall per run |
|---|---|---|---|---|---|
| `dev` `de31e0a5` | 3 | 6 | 6 | 0 | 2.70, 2.86, 2.88 s |
| fix `38728215` | 3 | 6 | 6 | 0 | 0.85, 0.74, 0.82 s |

With the fix, the first screenshot's grab+save took 0.31-0.33 s and the later ones 0.27-0.30 s. The
pending geometry took 11-12 slices. The supervisor's limit is 3.0 s.

![The fix's screenshot from live-config boot 5, scaled to half size: a real frame (the SVS is white in a Pi grab, as QUICK2 found)](fix-screenshot-half.jpg)

Full lines: `results.txt` (A: the diagnosis records and profile; B and C: every screenshot and
stall line, with kill state per boot).

## Not covered

- **`dev` was not killed in these runs.** Its stalls came within 0.12 s of the limit (2.88 s). The
  kills are QUICK2's, on Qt Quick main views. The "before" here is the stall, not a kill.
- **The live-config runs had no air-data or attitude source.** The Pi bench had none running, so
  most flight instruments showed failed and the bus was mostly static. Run C supplies the moving
  feed.
- **The fix-arm stall is 0.5-0.85 s, not the 0.3 s grab+save.** The largest single widget resize is
  0.45 s, and normal frame work under the feed adds to it. It is no longer near the limit.
- **The Beelink's 2.3 s stall (X11) was not measured here.** Its grab goes through the same Qt path.
- **A screen first shown by the pilot still pays its own layout then,** as it always has. This
  change moves only the screenshot's share of it.
- **Each later screenshot still delivers whatever became pending since** (51 on the QUICK2 config),
  in one slice.

## Reproduce

On the Pi, clone at `/data/bench-scratch/aer9727/pyEfis` (`dev`) and a worktree
`pyEfis-fix` at the fix commit. Check `git hash-object src/pyefis/main.py` against the commit's blob
before running. Each script checks `~/.bench-session` and restores `pyefis.service`.

```sh
# A: diagnosis (diag.py wraps save_screenshot with timers; DIAG_ATTR=1 grabs each widget first)
flock -w 300 /tmp/pyefis-bench.lock sh run_diag.sh
# B: live config, 3 dev + 5 fix boots
(setsid nohup sh queue_ab.sh > ab.out 2>&1 < /dev/null &)
# C: QUICK2 main-q2 + 20 Hz feed, 3 runs per arm
#    (config built by QUICK2 at /data/bench-scratch/aer9674/a/cfg/main-q2, see docs/perf/quick2)
sed 's#run_ab.sh#run_q2.sh#' queue_ab.sh > queue_q2.sh
(setsid nohup sh queue_q2.sh > q2.out 2>&1 < /dev/null &)
```
