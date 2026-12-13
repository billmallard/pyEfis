# What an SVS in an unselected tab costs (BRF30, AER-7823, pyEfis #811)

Measured 2026-12-11 on both benches with `tools/bench_hidden_tab_cost.py`. Each
row was run twice, each run in a fresh process. Where the two runs differ, the
cell shows both values. Raw results: `beelink.jsonl`, `pi.jsonl`.

## Result

A hidden SVS costs almost no CPU and no GPU time. Qt paints nothing in a
hidden tab. The widget's 30 Hz frame clock keeps ticking, but it returns early
(`ai_widget.py` `_frame_tick`, `if not self.isVisible()`). What a hidden SVS
keeps is memory. Once its tab has been shown, it holds its GL terrain buffers:

| | Beelink (Intel N150, i915) | Pi 5 (V3D, 8 GB) |
|---|---|---|
| GPU memory per hidden SVS, after its tab was shown | +82-112 MB | +77-88 MB |
| CPU per hidden SVS | under 1% of a core | about 0.1% of a core |
| GPU time per hidden SVS, nothing else on show | 0 | 0 |
| GPU time added to an SVS on show by 2 hidden SVS | +1.6 points (27.7% to 29.3%) | +3.5 points (52.2% to 55.8%) |
| Pi CMA pool (`CmaFree`) | n/a | unchanged at 248176 kB in every run |

**Is the retained GL memory material? No.** Two hidden SVS tabs hold about
170 MB of GPU memory. On the Pi that comes from ordinary system RAM (V3D
allocates from shmem), against about 6.5 GB available. The scarce resource on
the Pi is the CMA pool, the one that blacked out the SVS in AER-2002, and it
did not move in any run. So under the definition of done, teardown on hide is
not warranted. The tab_section docs now state a one-SVS-per-tab_section
guideline instead (`docs/screenbuilder.md`, `docs/wiki/Widgets-System.md`).

## Measurements

The SVS area was 1024x600 on both boxes. The Beelink ran in an X11 window
beside the live display. Every counter here is per process, or per DRM client
of this process, so the live display is not in them. On the Pi, eglfs needs
DRM master, so pyEfis was stopped under the bench lock for the run and
restarted afterwards (it came back `active`, `NRestarts=0`).

CPU is the process's utime+stime over the 60 s window, as a percent of one
core. GPU busy is the summed `drm-engine-*` time of this process's DRM client
over the same window. GPU memory is `drm-total-*` from the same fdinfo.

Beelink (Intel N150, kernel 7.0, i915, xcb):

| Configuration | CPU % of one core | GPU busy % | GPU memory MB | Process RSS MB |
|---|---|---|---|---|
| 0 SVS (baseline) | 0.80-0.82 | 0.0 | 4 | 133 |
| 1 hidden, never shown | 1.67-1.68 | 0.0 | 23 | 160 |
| 2 hidden, never shown | 2.37-2.42 | 0.0 | 23 | 163 |
| 1 hidden, shown then left | 1.68 | 0.0 | 116 | 709 |
| 2 hidden, shown then left | 1.80 | 0.0 | 198-202 | 766 |
| 1 SVS on show (reference) | 40.17-40.37 | 27.7 | 108 | 703-713 |
| 1 on show + 2 hidden, shown then left | 40.45-40.85 | 29.2-29.3 | 278 | 902-918 |

Pi 5 (8 GB, kernel 6.18, V3D 7.1, eglfs):

| Configuration | CPU % of one core | GPU busy % | GPU memory MB | Process RSS MB |
|---|---|---|---|---|
| 0 SVS (baseline) | 0.17-0.18 | 0.0 | 27 | 148-150 |
| 1 hidden, never shown | 0.30-0.32 | 0.0 | 27 | 166 |
| 2 hidden, never shown | 0.38 | 0.0 | 27 | 168 |
| 1 hidden, shown then left | 0.30 | 0.0 | 116 | 713 |
| 2 hidden, shown then left | 0.32-0.33 | 0.0 | 192-193 | 724 |
| 1 SVS on show (reference) | 29.85-29.90 | 52.2-52.3 | 116 | 755 |
| 1 on show + 2 hidden, shown then left | 30.75-30.77 | 55.8 | 269 | 792-839 |

In every run, every SVS widget's frame timer was active and fired at 30.2-30.3
ticks/s, hidden or not (`svs_widgets` in the raw files). Every SVS that had
been shown reported `drew_terrain`.

Reading the tables:

- **"Never shown" is not the realistic case.** A tab the pilot has never opened
  has no GL buffers yet. The rows that matter are "shown then left".
- **Process RSS** jumps by about 560 MB with the first SVS that draws. That is
  the CPU-side terrain cache and the overlay data. It is shared, so a second SVS
  adds only 10-60 MB. A panel with one SVS on show already pays it, and
  teardown of the GL buffers would not return it.
- **A hidden SVS adds a little GPU time to the one on show** (third row of the
  result table). It is consistent across both runs and both boxes. The cause is
  not established here. One candidate is GPU cache pressure from the extra
  resident buffers. It is small next to the SVS's own cost.
- **Never-shown SVS tabs cost more CPU on the Beelink than shown ones** (2.4% vs
  1.8% for two). The difference is under one point and was not investigated.

Not measured: a `moving_map` in a hidden tab. It draws with QPainter and holds
no GL buffers, and its `_frame_tick` also returns early when hidden
(`map/__init__.py`), so the GL question does not arise.

## Reproduce

Configuration: `svs.json`, the Beelink's live `managed.yaml` SVS options plus
`svs_nasr_db_path`, with the `/data/makerplane-data` layers present on both
benches. The pose is KSBA, heading 87, 2500 ft. The mock FIX feed flies a
half-standard-rate climbing turn at 120 kt, written at 10 Hz.

```sh
# one configuration (Beelink; on the Pi add --fullscreen with
# QT_QPA_PLATFORM=eglfs and pyefis.service stopped)
PYTHONPATH=$PWD/src python tools/bench_hidden_tab_cost.py \
    --svs-config docs/aer-7823-evidence/svs.json \
    --warmup 20 --measure 60 --hidden 2 --visit 15 --label h2v --out run.jsonl
```

The matrix, per rep: `--hidden 0`; `--hidden 1`; `--hidden 2`;
`--hidden 1 --visit 15`; `--hidden 2 --visit 15`; `--hidden 0 --visible-svs`;
`--hidden 2 --visit 15 --visible-svs`.
