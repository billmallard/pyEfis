# DSP3b: pyEfis's own two windows on the Pi 5, under labwc

Backlog item DSP3b, [pyEfis#736](https://github.com/billmallard/pyEfis/issues/736), board AER-8906, 2026-12-25.
This is the build's own two windows (`main.displays`), measured with DSP3j's harness
(`tools/dual_display_bench.py`). Making it faster was not in scope.

![PFD on HDMI-A-2](../../images/aer-8906/pi5-labwc-hdmi-a-2-pfd.png)
![MAP on HDMI-A-1](../../images/aer-8906/pi5-labwc-hdmi-a-1-map.png)

*Both outputs of the Pi 5 under labwc, grabbed mid-run with `grim -o`: the PFD display
(MAP_CTL_TEST, with SVS) on HDMI-A-2 at 1920x1200, and the MFD display (MOVING_MAP) on
HDMI-A-1 at 1920x1080. Each window is placed by pyEfis alone: labwc's `rc.xml` has no
placement rule, only its no-decorations rule.*

## Numbers

Pi 5, labwc 0.9.2, Qt 6.8.2, this branch at 5cd02988. A 20 Hz moving feed of 36 keys
(DSP3j's default). 90 s per run, two runs each, min-max shown.

| Configuration | SVS frames/s | Main air data /s | 2nd display /s (slowest instrument) | 2nd window frames/s | GUI timer gap p95 |
|---|---|---|---|---|---|
| One display, no `displays:` (control) | 10.2-10.5 | 9.7-10.4 | - | - | 301-302 ms |
| Two displays, SIXPACK on the MFD | 7.25-7.26 | 10.5-10.8 | 3.63-3.64 (AI) | 6.7-6.8 | 485-507 ms |
| Two displays, MOVING_MAP on the MFD | 7.5-7.7 | 8.5-9.5 | 3.7-3.9 (map) | 3.7-3.9 | 402-410 ms |

Beside the earlier studies on the same Pi and stack:

| Study | Second window made by | SVS frames/s, two windows | 2nd window | GUI gap p95, two windows |
|---|---|---|---|---|
| DSP3h (AER-8754), 13-key feed | a probe moving a built screen into a new window | 12-13 | 6.8-7.5 window frames/s | 248 ms |
| DSP3j (AER-8845), 36-key feed | the same probe | 6.7-7.6 | six-pack 3.4-3.8; map 3.6-4.4 | 433-536 ms |
| **DSP3b (this), 36-key feed** | **pyEfis, from `main.displays`** | **7.25-7.7** | **six-pack 3.6; map 3.7-3.9; six-pack window 6.7-6.8 frames/s** | **402-507 ms** |

- **pyEfis's own second window costs what DSP3j's probe window cost.** With the same feed
  and harness, every figure falls inside or next to DSP3j's range.
- **DSP3h's higher figures come from its narrower feed.** DSP3j already showed this
  (13 keys against 36) and could not explain all of the gap. This build was run on the
  36-key feed only, for a like-for-like comparison with DSP3j.
- **The Pi stays below DSP3j's pass line with two displays**, as DSP3j found: 15 updates/s
  floor, 5/s for the map, 250 ms for the gap. One display is below it too.
- Second window frames/s is the count DSP3h reported (window repaints). The "slowest
  instrument" column is DSP3j's pass-line measure: one window repaint can carry several
  partial updates, so the window count is higher.
- pyEfis CPU was 79% of one core with one display and 91-95% with two. Its GPU was
  52-54% busy with one and 40-42% with two (`summary-pi5.json`).

## How it was run

- `session.sh` ran on the Pi as a user unit, under `/tmp/pyefis-bench.lock`, with
  `pyefis.service` stopped and a `~/.bench-session` hold. It ran the three configurations
  twice, interleaved, then a 60 s look run with two `grim` grabs 75 s in. Then it restarted
  `pyefis.service`, which came back `active` with `NRestarts=0` and the freeze monitor armed.
- `build_dsp3b.py` builds the configs from DSP3j's base tree
  (`docs/perf/dsp3j/base-config-pi5-20261224.tgz`) through DSP3j's `build_config.py`
  (`main-fs`, full screen). It then adds a `displays:` list naming HDMI-A-2 and HDMI-A-1
  and `display: MFD` on the second screen.
- `title_patch.py` is the run's only patch, passed as `DDB_PATCH`. The probe titles every
  window `DDB-MAIN`; the patch gives each window its pyEfis title back. Nothing in the
  measured code changes.
- `summarize_dsp3b.py` runs DSP3j's `summarize_run` over the records, with the second
  display read from pyEfis's own window `EFIS_MFD`. Its output is `summary-pi5.json`.
- Raw records, journals, samples and the session log: `raw-pi5.tgz`.
