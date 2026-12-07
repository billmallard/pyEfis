# CERT12d: the freeze monitor on the bench Pi 5

Measured 2026-12-06 on the Pi 5 hardware bench (`pyefis`, 10.110.10.199, eglfs, 1920x1200),
board issue AER-7482, pyEfis#644. Before: `dev` at `6244a495`. After: branch
`aer-7482/frame-liveness-monitor` at `ae583ccf`. The bench was restored to `dev` afterwards
(`38554348`) and the monitor's state files removed.

## How the hang was made

The hang blocks **only pyEfis's GUI thread**. That is the fault in FHA section 3.1.1. A
SIGSTOP would stop the whole process, which is a different fault. `gdb` attaches to the
pyEfis process, takes the GIL on thread 1 (the GUI thread), and runs `time.sleep(N)` there.
`time.sleep` releases the GIL, so every other thread keeps running. The FIX client is one of
them. `raw/A/log.txt` shows the evidence in the per-thread CPU ticks. The main thread holds at
103125 ticks from 3 s to 10 s into the hang, and the other threads keep counting.

Data came from CERT20b's synthetic orbit feed, written into fix-gateway over netfix (it lives in
`../cert20b_hot_soak/tools/soak_feed.py`). Each log line records the gateway's own `ROLL` at
the moment of the grab, so you can see the bus still moving under a frozen glass.

Captures are `ffmpeg -f kmsgrab` reads of the eglfs scanout, run as root (`tools/grab.sh`).
**Trap, found here:** a root process that opens the DRM device while nothing holds DRM master
takes master. One grab in the gap between the kill and the restart did exactly that, and the
restarted pyEfis came up without the display (`master n` in debugfs). The PFD did not come
back until a clean restart. The monitor did not cause this; the grab did. So the gap is logged
from debugfs (`/sys/kernel/debug/dri/1/state` and `clients`), which never opens the device, and
there are no grabs until the new pyEfis holds master again (`tools/phaseB2.sh`).

## Before (`dev`): the glass freezes with valid flags and nothing notices

![before](before_dev.png)

Left to right: live; 3 s into the GUI-thread hang; 10 s into it. The last two frames are
byte-identical (no difference anywhere in the frame). Over the same 10 s the gateway's ROLL
went 12.5, -14.9, 12.8, 4.8 (`raw/A/log.txt`). Airspeed 110, altitude 5500 and the bank all
stay on the glass as valid. The process stays up and systemd's `NRestarts` stays 0. The link
watchdog cannot trip, because it runs on the hung thread. The display recovered when the hang
ended.

## After (the branch): killed 3 s after the last kick, then restarted

![after](after_branch.png)

Left to right: 1 s into the same hang, still frozen; 9.5 s after the kill, the new pyEfis back
with its startup notice; 20 s after the kill.

**The gap between the kill and the new PFD was not photographed.** An earlier version of this
strip had a second panel captioned as the console. It showed a pyEfis PFD instead: the file had
been overwritten by a later grab after a clean restart (Safety and Compliance R4 on #765). The
panel is removed. What the gap looks like rests on debugfs: the output's plane is
`allocated by [fbcon]` from 2.98 s to 10.2 s (`raw/B/timeline.txt`). A screen grab cannot
replace that evidence, because a grab in the gap takes DRM master (see above). The proof needs a
camera photo of the panel during the gap. Earlier in the run, while pyEfis was headless, one
kmsgrab frame did show the tty1 console with its login text. That frame was lost to the same
overwrite.

Timeline (`raw/B/timeline.txt`, `raw/B/journal.txt`):

| t from hang start | event |
|---|---|
| 0.00 s | GUI thread blocked (17:18:36.59) |
| 2.72 s | supervisor: `no frame for 3.00 s: killing pyEfis` (3.00 s after the last kick) |
| 2.98 s | old pid gone; the plane is the console (`[fbcon]`) |
| 6.4 s | new pyEfis holds DRM master (systemd `RestartSec=3`) |
| 10.2 s | new pyEfis owns the plane: the PFD is back, 7.5 s after the kill |
| 40.5 s | re-armed (17:19:17.06), after the 30 s grace from its first paint |

**Per debugfs, the failed look on the Pi is the fbcon console, not black.** It has not been
photographed. pyEfis cannot change it: blanking it is an OS-image setting (the tty1 getty and
fbcon on that output).

Over five runs in the CI-style subprocess test, the supervisor fired at 3.01 to 3.02 s after the
last kick (`tests/test_frame_monitor.py`).

## Loop guard and the cue

A second freeze kill came 68 s after the first (`raw/C/state_after.json`: two kills, the
same boot id). The next start logged `2 freeze restarts in 15 min; coming up disarmed`, latched
the state file, and showed the cue. It was still not armed 65 s later. It does not arm while
latched; the supervisor runs but is never sent `a`.

This capture predates the project owner's 2026-12-07 calls (AER-7491). The cap is now two kills
per boot, not per 15 minutes, so the log line reads `2 freeze restarts this boot`. The cue also
now shows through the grace after the first kill. Those changes are pinned by unit tests only;
this bench run was not repeated.

![cue at 1:1](cue_1to1.png)

The cue at 1:1 on the 1920x1200 panel (crop). Proposed wording `FREEZE MONITOR OFF`, steady
amber, in the slot one row under `LINK MON OFF`. On this panel it overlaps the left half of the
selected-altitude box.

![cue and menu](cue_and_menu.png)

The system menu opened over it (half scale). With the monitor off, the menu offers
`Arm Freeze Monitor`; with it armed or in grace, `Disarm Freeze Monitor`. Clicking `Arm` with
the bench mouse logged `freeze monitor re-armed by the pilot`. It cleared the latch and the kill
list (`{"kills": [], "latched": false}`), and the monitor armed after 30 s of frames.

## Margin (safeguard 6): the longest normal GUI-thread stall

Measured by the monitor's own supervisor. The figure is the largest gap between GUI-thread
kicks, so it includes up to one 250 ms kick period. The monitor was **armed** throughout, so a
stall of 3 s would have killed pyEfis. None did (`NRestarts` 0 for the whole run).

| Activity | Longest gap | Source |
|---|---|---|
| Startup: restart to 75 s (spawn to first kick, first screen, grace) | 0.306 s | `raw/D/stats_startup.json` |
| Map on the PFD: zoomed out 25 notches to its widest (1500 NM), back in, widest again with six drags, three full zoom sweeps | 0.412 s | `raw/D/stats_end.json`, `raw/D/actions.txt` |
| Every screen twice through the system menu (SIXPACK, PFD, PFD_AI_ONLY, RADIO, EMS, EMS2, MAP_CTL_TEST): first visits | **0.865 s** (first PFD), 0.800 (RADIO), 0.703 (EMS), 0.659 (PFD_AI_ONLY) | `raw/E/stats_end.json`, `raw/E/actions.txt` |
| Same, second visits | under 0.412 s (not in the top list) | as above |

**The worst normal stall was 0.865 s, against the 3 s threshold.** That is under Bill's 1 s
target, and leaves 2.1 s of margin.

**Not measured: the SVS.** On this bench the SVS shows `SVS UNAVAIL` on `dev` and on the branch
alike (see `before_dev.png`), even though it is enabled and the KSBA tiles are present. The SVS
terrain load was therefore not part of these numbers. The prior figure on the same Pi is
CERT20b (2026-11-24, SVS rendering): first switches to an SVS screen held gaps of 455-652 ms, and
115-204 ms on later visits. That is also under 1 s. It was not measured with this monitor.

Key `S` (Show Next Screen) did not change screens on this bench (identical frames), so screens
were changed through the system menu instead. Every visit was confirmed by a grab
(`raw/E/log.txt`).

## Regenerate

From a host holding the Pi key (`PI5_SSH_KEY`). Every phase that restarts pyEfis or grabs
holds `/tmp/pyefis-bench.lock`:

```sh
scp tools/* ../cert20b_hot_soak/tools/soak_feed.py wpballard@10.110.10.199:bench-scratch/aer7482/
ssh wpballard@10.110.10.199 'flock -w 600 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer7482/phaseA.sh'   # on dev
bench-deploy.sh --bench pi5 --ref aer-7482/frame-liveness-monitor --owner AVIONICS --issue AER-7482
ssh ... 'rm -f ~/.local/state/pyefis/frame_monitor.json; flock ... phaseB2.sh'   # kill 1
ssh ... 'flock ... phaseC.sh'                                                     # kill 2: loop guard, cue, menu
ssh ... 'flock ... phaseD.sh'                                                     # startup and map margin
ssh ... 'flock ... phaseE.sh'                                                     # screen-change margin
bench-deploy.sh --bench pi5 --restore --owner AVIONICS --issue AER-7482; ssh ... 'rm -rf ~/.local/state/pyefis'
```

`tools/evin.py` drives the bench's real USB keyboard and mouse through their evdev nodes (group
`input`, no root). The menu coordinates in `phaseE.sh` are for this panel's 1920x1200 layout.
