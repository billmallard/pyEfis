# CERT12d: the freeze-monitor margin with the SVS rendering, bench Pi 5

Measured 2026-12-07 on the Pi 5 hardware bench (`pyefis`, 10.110.10.199, eglfs, 1920x1200),
follow-up to pyEfis#765. pyEfis `dev` at `9e545c76` (the #765
merge), deployed with `bench-deploy.sh --bench pi5`. The monitor ran as shipped: 3 s threshold,
30 s grace, armed under systemd. The method is the one in `../cert12d_freeze_monitor/README.md`
(margin, safeguard 6). The figure is the supervisor's own record of the longest gap between
GUI-thread kicks (`~/.local/state/pyefis/frame_monitor_stats.json`), so it includes up to one
250 ms kick period.

## Why the #765 run had no SVS

The #765 run showed `SVS UNAVAIL` with tiles present. The cause was the feed, not the bench. The
SVS needs `TALT` since SVSALT1 and does not fall back to `ALT`, and CERT20b's `soak_feed.py` writes
only `ALT`. `tools/svs_feed.py` here is that feed plus `TALT` (equal to `ALT`) and a low approach.

![first switches](first_switches.png)

Left to right, top to bottom: boot onto MAP_CTL_TEST after the cold start; the first switch to
PFD; the first switch to PFD_AI_ONLY; back to MAP_CTL_TEST. All four draw terrain (1000 ft orbit
about KSBA, so the Santa Ynez range is red), and none shows `SVS UNAVAIL`.

![approach](approach.png)

The #74 conditions: KSBA RWY 07 on a 3 degree path, then a 200 ft pass over the runway and on east
over Goleta. Left to right, top to bottom: PFD_AI_ONLY at 1.5 NM, 540 ft; PFD_AI_ONLY on the low
pass, 210 ft; MAP_CTL_TEST at 0.25 NM, 130 ft; PFD on the low pass, 210 ft.

## Results

`NRestarts` stayed 0 and the kill list stayed empty (`{"kills": [], "latched": false}`) through
every phase. Nothing tripped.

| Activity | Longest gap | Source |
|---|---|---|
| Cold start (page cache dropped, pyEfis restarted), boot onto MAP_CTL_TEST, through grace | under 0.3 s (no gap over 0.3 s recorded before arming) | `raw/P1_cold/` |
| First switch to **PFD** after the cold start, armed | **1.340 s** | `raw/P1_cold/stats_after_pfd.json` |
| First switch to **PFD_AI_ONLY** after the cold start, armed | **1.013 s** | `raw/P1_cold/stats_after_ai.json` |
| Every screen twice, round 1: first visits to **RADIO** and **EMS** (no SVS on either) | **1.304 s**, **1.188 s** | `raw/P2_screens/stats_end.json` |
| Every screen twice: every SVS-screen visit after its first | 0.36 s or less | as above |
| KSBA RWY 07 approach and low pass on PFD_AI_ONLY | 0.324 s (3 NM out, 1020 ft) | `raw/P3_PFD_AI_ONLY/` |
| Same on MAP_CTL_TEST | 0.326 s (1.4 NM out, 510 ft) | `raw/P3_MAP_CTL_TEST/` |
| Same on PFD | under 0.326 s (not in the top ten) | `raw/P3_PFD/` |
| A/B: warm restart (page cache kept), same first visits | PFD 1.269 s, PFD_AI_ONLY 1.095 s, RADIO 1.292 s, EMS 1.221 s | `raw/P4_warm/stats_end.json` |

Gap times in the stats files are boot-clock seconds, the same clock as `actions.txt`
(`/proc/uptime`). A gap is stamped at the kick that ends it.

**The worst normal stall was 1.340 s, the first switch to PFD. That is over the 1 s target and
1.66 s under the 3 s threshold.** The project owner kept the 3 s threshold on these numbers (2026-12-08); bringing each screen's first build under 1 s is a follow-up. Four screens cross 1 s, each on its first visit only. The A/B run
puts all four over 1 s after a warm restart too, so cold disk does not cause them. The cost is the
first build of each screen.

**Not explained here.** RADIO and EMS have no SVS. In the #765 run (SVS unavailable) their first
visits were 0.800 s and 0.703 s, and the first PFD visit was 0.865 s. With the SVS working they
were 1.19 to 1.34 s. This run does not show why a screen without SVS builds slower. Two
candidates are the SVS screens' renderers and collectors loading the SoC while the menu runs, and
the `TALT` feed waking widgets that were idle before. Neither was profiled.

## Regenerate

From a host holding the Pi key (`PI5_SSH_KEY`). Each phase holds `/tmp/pyefis-bench.lock`, and
the phase scripts use `evin.py`, `fixio.py` and `grab.sh` from `../cert12d_freeze_monitor/tools/`:

```sh
bench-deploy.sh --bench pi5 --owner <you> --issue <board id>  # dev with #765
scp tools/* ../cert12d_freeze_monitor/tools/{evin.py,fixio.py,grab.sh} \
    wpballard@10.110.10.199:bench-scratch/aer7495/
ssh ... 'flock -w 300 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer7495/phase1_cold.sh'
ssh ... 'flock -w 300 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer7495/phase2_screens.sh'
for s in PFD_AI_ONLY MAP_CTL_TEST PFD; do
  ssh ... "flock -w 300 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer7495/phase3_approach.sh $s"
done
ssh ... 'flock -w 300 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer7495/phase4_warm.sh'
```

Phases 1 to 3 ran in one pyEfis process, so the first visits fall in phases 1 and 2. Phase 1
drops the page cache with `sudo -n`. That stands in for a power cycle, which this run did not do.
The menu coordinates are for this panel's 1920x1200 layout.
