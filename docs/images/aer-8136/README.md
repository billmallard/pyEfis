# AER-8136 (BTNPERF1, pyEfis#875) bench evidence

Beelink bench (10.110.10.241, X11), 2026-12-15 07:16-07:54 UTC. X-Plane's
SR22 was flying xplane-bench sessions `bc0add33005c` and then AER-8133's
`a541bfca3018`, and fix-gateway published live CHT11-14 and EGT11-14.

| Phase | pyEfis | Button files | CPU mean / max | Longest GUI stall | Button code in py-spy |
|---|---|---|---|---|---|
| before | `dev` 05c28f0f | stock | 104% / 106% | 24.30 s | 639 of 849 (75%) |
| after, min 1-8 | branch e5ebc371 | stock | 108% / 136% | 1.48 s (startup) | 0 of 941 |
| after, min 9-18 | branch e5ebc371 | stock | 98% / 130% | none above 1.45 s | 1 of 911 |
| after, RADIO screen | branch e5ebc371 | stock | 105% / 119% | 1.67 s (startup) | 0 of 717 |
| reference | `dev` b71e5033 | interim (CHT/EGT removed) | 94% / 116% | 1.46 s (startup) | 7 of 821 |

CPU is the pyEfis process over 5 s windows. It can pass 100% because the
map and SVS collectors run on worker threads. Before the fix, the GUI thread was
pinned in `Button.setStyle`, so the panel rendered almost nothing. Stalls are
the frame monitor's "GUI thread stalled ... (longest so far)" journal lines.
Every startup shows one stall of about 1.5 s before the monitor arms.

The freeze supervisor killed nothing on the branch from 07:22 to 07:47. pyEfis
did restart at 07:29:23, 07:44:57 and 07:47:16: each time, another bench run
did `sudo systemctl restart fixgw`, and the journal shows the stop and the
restart. The longest uninterrupted run on the branch was 07:29:23-07:44:57
(15.5 min). The last supervisor kill on the box is the 2026-12-14 incident
(pid 458206).

`ems-button-clear-vs-red.png`: the RADIO screen's right column, at 1:1.
On the left, no alarm: EMS and EMS2 are grey. On the right, EGT11's
`highAlarm` aux is set to 335 (below its 384 value) over netfix, and both are
red. Restoring 800 returns them to grey. Both are SIGUSR1 grabs.

`pyspy-summary.txt`: `py-spy record --rate 50 --duration 20 --format raw`
for each phase, aggregated by whether a stack passes through
`instruments/button/__init__.py`.

## Reproduce

`bench_measure.sh` is the script that ran on the bench (`sh bench_measure.sh <phase> <tag> [seconds]`):

```sh
flock -w 300 /tmp/pyefis-bench.lock sh -c 'sh bench_measure.sh stock && systemctl --user restart pyefis.service'
sh bench_measure.sh measure before 180
bench-deploy.sh --ref aer-8136/btnperf1 --owner AVIONICS --issue AER-8136
sh bench_measure.sh measure after1 480; sh bench_measure.sh measure after2 560
sh bench_measure.sh annun radio      # on the RADIO screen
sh bench_measure.sh interim; bench-deploy.sh --restore --owner AVIONICS --issue AER-8136
sh bench_measure.sh measure interim 240
```
