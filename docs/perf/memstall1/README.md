# MEMSTALL1: what froze the Pi 5's GUI thread under a memory-heavy neighbour

Backlog item MEMSTALL1, [pyEfis#994](https://github.com/billmallard/pyEfis/issues/994), board AER-8915.
Measured on the Pi 5 bench on 2026-12-25, from DSP3j's `x-membw2` finding ([docs/perf/dsp3j](../dsp3j/README.md)).
Raw data: `raw-pi5.tgz` (sha256 `d9e3ea0466ac5ae9...`). Scripts: this directory.

## The answers

### 1. What does the GUI thread wait on?

**Nothing in the kernel, in practice.** It is not blocked: it is on the CPU, working through a backlog of queued FIX value
updates. Under the memory load each update costs 5 to 9 times what it costs unloaded. The updates keep arriving at the
feed rate and are never merged, so the backlog outgrows the thread. The thread's timers, including the freeze monitor's
250 ms kick, do not run until the backlog drains.

| Over the load window, 20 Hz feed (E1) | Before the load | During the load |
|---|---|---|
| GUI thread state, 10 Hz samples | R 63%, S 37% | **R 86%**, S 8% |
| GUI thread in `dma_fence_default_wait` (GPU fence) | 19% of samples | **0%** |
| GUI thread CPU | 65% of a core | 60% of a core |
| V3D busy, pyEfis | 39% | **0.6%** |
| Queued FIX calls (`MetaCall:QObject`), GUI ms/s | 94-120 | **447-504** |
| Painting, GUI ms/s | 436-632 | **54-76** |
| CMA free | 251,648 kB | 251,648 kB (unchanged) |
| `pgmigrate_*`, `compact_*`, `cma_alloc_*`, `allocstall_*`, `pgmajfault` | - | **no change** |

- **Not CMA, not page migration, not the GPU.** The counters the issue named did not move, and V3D went idle.
- **The ordinary GPU wait went away.** Before the load, the thread spent a fifth of its samples in the V3D fence wait
  (SVSGL1's wait). During the stall it drew nothing, so there was no fence to wait on.
- **Native stacks** (py-spy `--native`, 27 samples during E1's load) show the main thread inside the probe's
  `QApplication.notify` running FIX value slots: `Airspeed.setAirspeed`, `VSI.setVs`, the gauges' `setValue` and
  `setColors`. No sample shows `drmIoctl` or a GL call. Qt's own frames are unsymbolised, so `sendPostedEvents` is not
  named in the stacks; that part is read from the event accounting above.
- **DSP3j's run says the same thing.** Its 98 s stall started when the load started and ended about 8 s after the load
  stopped. Over that window queued FIX calls took 402-412 ms/s, painting 43-47 ms/s and V3D 2-3%.

### 2. It needs the FIX stream: dose response, same load

Two `numpy` copy threads (6.8-8.2 GB/s), the DSP3j main 1920x1200 + six-pack 1920x1080 configuration, labwc, freeze
supervisor armed:

| Run | Feed (36 keys) | Supervisor kill | Longest gap after the restart (in grace) | Longest gap, no restart |
|---|---|---|---|---|
| E2 | none | **no** | - | 0.43 s |
| E3 | 5 Hz | **yes, at 3.03 s** | 9.3 s | - |
| E1 | 20 Hz | **yes, at 3.04 s** | 43.5 s, then 26.1 s | - |
| DSP3j `x-membw2`, two repeats | 20 Hz | not armed (in grace) | - | 98.0 s, 98.3 s |
| a1: the Pi's live `pyefis.service` | none (idle bus) | no | - | 0.37 s |

- **E2 is a weak control and says so.** With no feed the SVS stands still, so the GUI thread is only about 9% busy.
  The load still made the same work 3.8 times slower (busy 9.5% to 36%), but nothing piled up.
- **The same mechanism without any memory load:** DSP3j's 50 Hz feed run, also on the Pi, reached 11-13 s gaps.
  Memory load is one way to push the per-key update path past the thread's capacity, and a faster feed is another.
- **A bare QtCore reproduction** (`qstarve.py`, on the Beelink) shows the shape. A thread posts queued signals into a slot
  that costs 1 ms of GIL-free time. At 0.9x capacity the 250 ms timer keeps time. At 1.1x its gaps grow
  1.2, 1.7, 2.4, 3.3 s, and at 1.5x they grow 0.6, 1.0, 2.7, 7.2 s, until the stream stops and the backlog drains.
  A run with `QT_NO_GLIB=1` gave the same shape (4.7 s at 1.5x), though the dispatcher class it used was not
  confirmed, so glib's idle-priority timers are not ruled in or out. When the slot holds the GIL instead,
  the producer is throttled and nothing piles up, so the pile-up needs the slot's time to be partly GIL-free, as Qt
  painting and GL are.

### 3. The armed supervisor: does it kill at 3 s, and does pyEfis come back?

**It kills at 3 s. pyEfis comes back, frozen, until the load ends.**

- **E1 (20 Hz):** the kill came 3.04 s after the load started (`last_gap_s 3.039`), and systemd restarted the unit
  (`NRestarts=1`). The new process started up under the load, which made start-up slow: about 18 s, much of it in
  `load_include_config` (YAML). It entered its start-up grace and then stalled for 43.5 s and 26.1 s.
  Stalls inside grace do not kill, by design, so the second process lived. It came back to normal 5-10 s after the
  load ended (SVS 6-9/s, gaps under 0.7 s) and ran clean for the remaining minute.
- **E3 (5 Hz):** the same sequence. The kill came at 3.03 s, there was one restart, and the gaps in grace reached 2.0-9.3 s.
  Normal again within 10 s of the load ending.
- **What the pilot would see:** a frozen PFD for 3 s, then a dark screen, then a PFD that draws its first frames and
  freezes again for up to tens of seconds while the cause persists. The FREEZE MONITOR OFF cue is meant to show during
  the grace after a freeze restart, but a GUI thread that cannot run its timers cannot repaint it either.
  The loop guard (two kills per boot) was not reached in any run, because a stall inside grace never kills.
- **The Beelink is not clear of this either.** DSP3j's Beelink `x-membw2` runs had longest gaps of 2.6 s and 4.8 s.
  An armed supervisor would have killed the 4.8 s one. Not re-run here.

### 4. Is there a boot-image fix?

**No.** The CMA pool is 256 MB with 246 MB free, and it did not move. There is no allocation, migration or compaction
pressure to tune. The kernel command line already interleaves memory across banks (`numa=fake=8
numa_policy=interleave`). Nothing here is a single boot-image setting, so PIBOOT1's one-change rule is not invoked.

## The fix

The backlog is the per-key, per-connection queued call. Every FIX message from the client thread posts one call
for each connected slot, and calls are never merged. A thread that falls behind therefore keeps every stale value and
processes it in order. Coalescing, so that each widget applies only the latest value once per frame, bounds the work at
the frame rate whatever the feed rate or the CPU's speed. That is FIXCOAL1
([pyEfis#995](https://github.com/billmallard/pyEfis/issues/995)), drafted from DSP3j's 50 Hz finding. MEMSTALL2
([pyEfis#1022](https://github.com/billmallard/pyEfis/issues/1022)) made this Pi case its acceptance test. It passed:
see the next section.

## MEMSTALL2: the same load after FIXCOAL1

Backlog item MEMSTALL2, [pyEfis#1022](https://github.com/billmallard/pyEfis/issues/1022), board AER-9081.
Measured on the Pi 5 on 2026-12-26, 19:01-19:34Z, against `dev` at 4b52c561 (FIXCOAL1's merge, pyEfis#1040).
Raw data: `raw-pi5-memstall2.tgz` (sha256 `a87b9fb12f844...`). Scripts: `memstall2.sh`, `drive2.sh`, `up2.sh`,
`summarize2.py`.

**With FIXCOAL1 on, neither feed rate caused a supervisor kill, and every longest gap was under 1.5 s.** The control,
the same revision with `FixCoalesce: false`, still killed at 3.04 s at 20 Hz.

| Run | Feed | FixCoalesce | Supervisor kill | Restarts | Longest gap (freeze monitor) | Queued FIX calls under load, ms/s |
|---|---|---|---|---|---|---|
| E1 r1 | 20 Hz | on | **no** | 0 | **1.499 s** | 89 |
| E1 r2 | 20 Hz | on | **no** | 0 | **1.333 s** | 67 |
| E3 r1 | 5 Hz | on | **no** | 0 | **1.080 s** | 46 |
| E3 r2 | 5 Hz | on | **no** | 0 | **0.933 s** | 59 |
| C1 | 20 Hz | off | **yes, at 3.04 s** | 1 | 57.0 s (in grace, after the restart) | 510 |
| C3 | 5 Hz | off | no | 0 | 1.792 s | 200 |

- **Done-when, line by line.** No supervisor kill in E1 or E3, on two repeats each. The longest gap was under 1.5 s on
  all four runs: 1.499, 1.333, 1.080 and 0.933 s.
- **E1 r1 has no margin.** Its 1.499 s is 1 ms under the line. Read the 20 Hz result as "at the line", not "well under".
- **The 20 Hz control still fails today.** C1 is the MEMSTALL1 failure again: a kill at 3.04 s, then 57 s frozen
  inside the restart's grace. Only the config switch differs from E1, so FIXCOAL1 is what removed the kill.
- **The 5 Hz control did not fail today.** C3 reached 1.79 s with no kill, where MEMSTALL1's E3 was killed at 3.03 s.
  At 5 Hz the uncoalesced case sits near the 3 s line, so the E3 runs alone do not prove the fix at 5 Hz. They do show
  shorter gaps than C3 (0.93-1.08 s against 1.79 s) and a quarter of its queued-call time.
- **The longest gap is the freeze monitor's own** (`frame_monitor_stats.json`, the gap it measures against its 3 s
  line). The probe's 10 ms GUI timer agrees to 0.05 s on every coalesced run.

### What is left: each frame costs 7-8 times more

The backlog is gone. The GUI thread is still busy, but now with painting.

| Steady load window (from 12 s in) | E1 before | E1 under load | E3 before | E3 under load |
|---|---|---|---|---|
| GUI thread busy | 0.99-1.00 | 0.87-0.91 | 0.98-1.00 | 0.92-0.93 |
| Paint + UpdateRequest, ms/s | 897-907 | 737-796 | 952-954 | 815-826 |
| Queued FIX calls, ms/s | 22-28 | 71-95 | 16-18 | 43-64 |
| SVS frames /s | 10.6-10.7 | **1.2-1.3** | 15.0 | **1.8-1.9** |
| 10 ms GUI timer ticks per 10 s | 106-107 | 12-13 | 150 | 18-19 |

- **The gap is one frame long.** The thread spends about the same time painting, but a frame takes about 0.5-0.7 s
  under the load instead of 65-95 ms (GUI busy time over SVS frames). The timer runs between frames, so the gap tracks the frame time. It does not
  grow over the load window, as a backlog's would. Gaps returned to under 0.2 s once the load stopped.
- **What the pilot would see:** a PFD that keeps drawing but at 1-2 frames a second while the neighbour runs, then back
  to normal. No dark screen, and no frozen restart.
- **Where the frame time goes is not pinned here.** Native stacks during E1 r1's load (28 dumps) show the attitude
  indicator's paint, image copies and two `drmIoctl`. The 10 Hz thread samples under the load show it runnable
  (`R`) in 77-85% of them but on the CPU for only 47-63% of a core, as in MEMSTALL1. The GPU fence wait is not among
  the top four states under load. A runnable thread that gets less than a core would fit CPU paint slowed by the
  shared memory bus, or a wait for a core. Kernel scheduling delay (`schedstat`) was not sampled, so the two are not
  told apart. SVSGL1's GPU wait stays out of scope.
- **No next item is drafted.** The scope asked for one only if a gap still reached 3 s. None reached 1.5 s.

### Conditions

- **Same load and configuration as MEMSTALL1:** two `numpy` copy threads, the DSP3j 1920x1200 main + six-pack
  configuration (a copy of `aer8845/cfg/main-1920x1200`), 36 keys, labwc, a restarting unit with the supervisor armed,
  and a scratch `XDG_STATE_HOME` per run. 60 s warm-up, 90 s load, 60 s after.
- **The code under test** was a fresh scratch checkout at 4b52c561, `~/bench-scratch/aer9081/pyEfis`. The control's
  config differs only by `FixCoalesce: false` appended to `main/managed.yaml`. Its probe's queued-call time (510 ms/s
  under load, against 67-89 for E1) confirms the switch took.
- **Heat:** each run started at or under 60 C (`drive2.sh` waits) and ended at 75.7-80.1 C. Under 2% of the 10 Hz
  frequency samples were below 2.4 GHz in any run.
- **CMA free was 11 MB today, against 246 MB on 2026-12-25.** The pool did not move during any run (11,296-11,440 kB),
  as in MEMSTALL1.
- **Runs were not interleaved.** All four acceptance runs went first, then the two controls.

### Bench changes and the restore

- **Pi:** `pyefis.service` was stopped from 19:01Z to about 19:33Z. `rc.xml` had the two DSP3j title rules over that
  span, from a backup. `~/.bench-session` named AER-9081.
- **Restored at 19:34Z** by `down.sh`: `rc.xml` from its backup with no rules left, `pyefis.service` active with
  `NRestarts=0`, the live `frame_monitor.json` unchanged (`kills: []`), and `~/.bench-session` removed.
  The bench's own checkout (`~/pyEfis`, c44c7c21) was not touched.

### Reproduce

```sh
# on the Pi: ~/bench-scratch/aer9081/{pyEfis at 4b52c561, cfg-on, cfg-off, memstall2.sh, up2.sh, drive2.sh};
# memstall1's sampler.py and down.sh in ~/bench-scratch/aer8915
systemd-run --user --unit=aer9081-drive sh -c \
  'flock -w 900 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer9081/drive2.sh > ~/bench-scratch/aer9081/drive.log 2>&1'
python3 summarize2.py runs/*     # kills, restarts, longest gaps, queued-call time and SVS rate by phase
python3 analyze.py runs/e1-r1    # GUI thread state, V3D, CMA and vmstat by phase
```

## Method

- **Bench:** Pi 5 8 GB, Cortex-A76 at 2.4 GHz, V3D 7.1, kernel 6.18.29+rpt-rpi-2712, labwc, Qt 6.8.2, PyQt 6.9.0,
  Python 3.13.5. It started at 55-60 C before every loaded run (`throttled=0xe0000` is sticky since boot) and reached
  65-75 C by each run's end.
- **Code:** the DSP3j scratch checkout (pyEfis `66348eae`, which is `dev` plus the DSP3j harness), its config variants
  (`cfg/main-1920x1200`) and its harness probe. Nothing in pyEfis changed.
- **Each run (`memstall.sh`):** the probe under `systemd-run --user -p Restart=on-failure -p RestartSec=3`, so the
  freeze monitor arms (`auto` arms under systemd) and a kill is restarted, as `pyefis.service` does. The live
  service was stopped for E1-E3, with a scratch `XDG_STATE_HOME` so the live loop-guard state was never written.
  - Warm-up of 60 s, so that the monitor's 30 s grace had passed, then 90 s of load (`dual_display_bench.py membw 90
    --threads 2`) and 60 s after.
  - The feed was `dual_display_bench.py feed --hz N --keys all`, the 36 keys DSP3j used.
- **Probes, all without root:**
  - `sampler.py` at 10 Hz: per-thread state, `wchan`, syscall, CPU, `/proc/vmstat`, CMA, and V3D engine time from DRM
    fdinfo.
  - `py-spy dump --native` of the main thread every 3 s during the load.
  - The DSP3j probe's in-process event accounting.
  - The supervisor's kill record and stats file.
- **a1** ran the same two-thread load against the live `pyefis.service` with its live config and an idle bus, before
  E1-E3 (`run.sh`).
- **Not measured:**
  - **Kernel stacks:** `/proc/<pid>/stack` needs root, and the bench account has no passwordless sudo. `wchan` and the
    thread state stand in for them.
  - **Symbolised Qt frames.**
  - **A Beelink rerun.**
  - **Repeats of E1-E3:** each ran once. DSP3j's two repeats of the unarmed case agree to 0.3 s.

## Reproduce

```sh
# on the Pi, the DSP3j scratch checkout at ~/bench-scratch/aer8845, these files in ~/bench-scratch/aer8915
flock -w 60 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8915/up.sh      # stops pyefis.service, adds window rules
flock -w 60 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8915/memstall.sh e1-feed 20
flock -w 60 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8915/memstall.sh e2-nofeed 0
flock -w 60 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8915/memstall.sh e3-feed5 5
flock -w 60 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8915/down.sh    # restores
python3 analyze.py <run dir>       # per-thread CPU and state, V3D, CMA and vmstat deltas by phase
# the bare Qt case, any box with PyQt6:
python qstarve.py 1500 1 10 sleep  # rate/s, slot ms, seconds, slot cost GIL-free
```

Let the Pi cool under 60 C between loaded runs. (E1 ran as `memstall.sh e1-feed 1` with an earlier copy of the script
that took `1` to mean a 20 Hz feed.)

## Bench changes and the restore

- **Pi:** `pyefis.service` was stopped from about 16:18Z to 16:33Z. `~/.config/labwc/rc.xml` gained the two DSP3j title
  rules, and the file was backed up first.
- **Restored at 16:34Z:** `rc.xml` back from its backup with no rules left, labwc reconfigured, and `pyefis.service`
  active with `NRestarts=0`. The live `frame_monitor.json` was unchanged (`kills: []`), and `~/.bench-session` was removed.
- **Scratch:** files stay under `~/bench-scratch/aer8915/`.
- **Beelink:** `qstarve.py` ran as a plain process with no display, for about 2 minutes. Nothing on the bench changed.
