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
([pyEfis#995](https://github.com/billmallard/pyEfis/issues/995)), drafted from DSP3j's 50 Hz finding. MEMSTALL2,
drafted in the workspace backlog, makes this Pi case its acceptance test.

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
