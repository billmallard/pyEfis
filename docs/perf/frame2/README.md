# FRAME2: a weekly whole-frame run on both benches, and a baseline that records cost

Backlog item FRAME2, [pyEfis#1078](https://github.com/billmallard/pyEfis/issues/1078), board AER-9378, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). Depends on FRAME1 ([pyEfis#1077](https://github.com/billmallard/pyEfis/issues/1077)),
whose ranked table chose the scenes. Tools: `tools/frame2.py` and `tools/frame2_bench.sh`, on DSP3j's harness
(`tools/dual_display_bench.py`) and pass line (`docs/perf/dsp3j/README.md`). Tests: `tests/tools/test_frame2.py`.

**The baseline records cost. It is not a ratchet** (Bill, 2026-12-28: "The baseline is not always going to go down.
New functionality we introduce may have a hardware cost. We just need to know what that is.")

## First entries: `dev` `cc9c658a`, 2026-12-30

Measured `dev` `cc9c658a` (`src/` tree `89cb4569`) on both benches, two interleaved repeats per scene, with the
tools at `1df8dd61` (`MEASURED_REV`; nothing on the measuring path has changed since). Beelink 05:48-06:17Z, Pi 5
10:20-10:49Z. Every run read `RESULT ok`. Both benches ran the same config base (`263f42fe`). These are the
first baselines: the store is the comments of AER-9392, and the entries are also in `first-entries.jsonl`.
The FRAME1 fix PRs (AER-9371 to AER-9375) merged after `cc9c658a`, so they are not in this baseline. Their cost is
judged under the declared-cost rule from the first weekly run on.

Worst repeat per scene. Rates are updates a second; the gap is ms.

| Scene | Bench | SVS | Slowest tape/HSI | Second display | Gap p95 | GUI busy | On-CPU share | Driver blocks | Max temp |
|---|---|---|---|---|---|---|---|---|---|
| `pfd-apt` | pi5 | 15.10 | 15.10 | - | 98.4 | 0.99 | 0.68 | 209 | 78.8 C |
| `pfd-noapt` | pi5 | 15.20 | 15.20 | - | 91.7 | 0.99 | 0.59 | 205 | 77.7 C |
| `pfd-six` | pi5 | 10.54 | 10.54 | 10.54 | 129.9 | 0.98 | 0.78 | 162 | 78.8 C |
| `pfd-map` | pi5 | 9.22 | 9.22 | 7.69 | 149.1 | 0.98 | 0.71 | 147 | 79.3 C |
| `pfd-engine` | pi5 | 11.69 | 11.69 | 11.69 | 120.0 | 0.98 | 0.78 | 164 | 78.8 C |
| `pfd-50hz` | pi5 | 14.73 | 14.73 | - | 103.1 | 0.98 | 0.69 | 197 | 81.0 C |
| `pfd-apt` | beelink | 30.15 | 29.26 | - | 46.9 | 0.86 | 0.90 | 0 | 71 C |
| `pfd-noapt` | beelink | 30.28 | 29.15 | - | 41.0 | 0.79 | 0.89 | 0 | 68 C |
| `pfd-six` | beelink | 20.50 | 20.47 | 18.09 | 63.2 | 0.98 | 0.88 | 0 | 73 C |
| `pfd-map` | beelink | 16.91 | 16.88 | 9.90 | 85.9 | 0.98 | 0.74 | 0 | 73 C |
| `pfd-engine` | beelink | 23.12 | 22.93 | 19.22 | 58.5 | 0.98 | 0.90 | 0 | 70 C |
| `pfd-50hz` | beelink | 29.83 | 29.55 | - | 51.7 | 0.94 | 0.88 | 0 | 68 C |

- **No throttle bit was set during any run** (`throttled_any` 0 on both benches). The Pi's sticky flags read
  `0x80000` before the run: the soft temperature limit had been reached at some time since boot, not during these runs.
- On the Pi, every judged instrument on the main display updates at the SVS rate. The GUI thread is the limit there,
  so `main_air` moves with `main_attitude`.
- `pfd-apt` against `pfd-noapt`: the airport cost is inside the threshold on the SVS rate on both benches (Pi 0.1/s,
  Beelink 0.13/s). It shows in the gap p95 (Pi +6.7 ms, Beelink +5.8 ms) and in the on-CPU share on the Pi.

## The scene set

Six scenes, each carrying a different one of FRAME1's ranked costs, so a change to any of them moves at least one
scene. All six run the main display at 1920x1200 on DSP3j's `MAP_CTL_TEST` screen (SVS, moving map, tapes, HSI, tab
section); a second display is 1920x1080.

| Scene | What runs | Feed | What it isolates (FRAME1 rank) |
|---|---|---|---|
| `pfd-apt` | PFD alone, KSBA route: airports in view | 20 Hz, 36 keys | the one-display frame: flush (1), map (2), AI text (3), HSI (4) |
| `pfd-noapt` | PFD alone, the same flight over Wyoming's Red Desert | 20 Hz, 36 keys, `--origin 41.80,-108.40,10500` | airport drawing (runways, labels, glyph-cache text), by difference with `pfd-apt` |
| `pfd-six` | PFD plus six-pack | 20 Hz | the second window's flush and its gauges |
| `pfd-map` | PFD plus moving map | 20 Hz | the moving map's paint, twice (FRAME1's largest own-code cost) |
| `pfd-engine` | PFD plus engine page | 20 Hz | bar and arc gauges on the 23 engine keys |
| `pfd-50hz` | PFD alone, KSBA route | **50 Hz** | the per-key FIX update path under load (headroom) |

- **No airport in view:** the nearest airport in the NASR pack (`airports-conus` 2613) is 47 NM from the
  `pfd-noapt` origin, beyond the SVS's airport range (`range_nm: 30` on `MAP_CTL_TEST`) in every direction for the
  whole run (the feed moves 0.06 degrees in 150 s). Terrain within 30 NM is 6,332-8,671 ft (GLO-30, no voids), so
  10,500 ft flies 2,000-4,000 ft above it, as the KSBA route does at 4,500 ft. The moving map still draws airports
  beyond 30 NM at its own range; "no airport in view" is the SVS's view.
- **Not in the set:** a second display as its own process (DSP3j measured it; it is not how the panels are
  configured), touch latency, the parked feed. Add a scene by adding a row to `SCENES` in `tools/frame2.py`; a new
  scene's first entry is its baseline.

## Pins: two weeks compare the same thing

Every entry carries `pins`. If any pin but `src_tree` differs from the baseline's, the entry **rebaselines and judges nothing**,
and says which pin moved: a figure that moved with a pin is not a code change.

| Pin | What it holds |
|---|---|
| `config_sha256` | the built config tree (`docs/perf/dsp3j/build_config.py` over the committed base, `config_base_sha256`) |
| `feed_sha256` | every line the feed would send over 150 s at the scene's rate and origin |
| `scene` | the second display, feed rate and origin |
| `packs` | `sha256` of every installed data pack (`/data/makerplane-data/installed.json`), except `gnss-*`, which is refreshed nightly and read by no scene |
| `src_tree` | the git tree of `src/` that ran. Recorded, never compared: the code is what is judged |
| `software` | kernel, Mesa, Qt and PyQt, Python |

The tools may be newer than the code they measure: `MEASURED_REV` names the commit the entries record, and the
runner refuses it unless that commit's `src/` tree is the one checked out.

## Method

DSP3j's, unchanged: 30 s warm-up, 90 s measured on the moving feed, **two repeats interleaved** (every scene once,
then every scene again), **judged on the worst repeat**. Driver debug output is on in every run
(`V3D_DEBUG=perf` on the Pi, `INTEL_DEBUG=perf` on the Beelink) so the driver's `Blocking on` lines are counted;
FRAME1's driver runs read the same rates as its runs without it (Pi 15.2 SVS/s with attribution and
driver output, against 15.05-15.1 with attribution alone; Beelink 30.2 against 30.1). The 1 Hz sampler records CPU and GPU clocks, temperature and
throttle bits with every run.

Each entry holds, per repeat and for the worst repeat:

| Field | What it is | Judged |
|---|---|---|
| `main_attitude` | SVS frames/s (DSP3j's attitude line) | yes |
| `main_air` | the slowest of airspeed tape, altimeter tape and HSI, repaints/s | yes |
| `second` | the second display's slowest judged instrument (six-pack, engine) or the map's paints/s | yes |
| `gap_p95_ms` | the GUI timer gap p95 (DSP3j's soft-control line) | yes, lower is better |
| `gui_busy`, `gui_cpu`, `on_cpu_share` | GUI thread busy share, its CPU %, and CPU as a share of busy | recorded |
| `driver_blocks` | `Blocking on` lines over the whole run (start-up included) | recorded |
| `temp_c_max`, `throttled_any` | the sampler's | recorded |

Busy and on-CPU share are recorded, not judged: the Pi's GUI thread is busy 97-98% of the wall clock in every scene,
so busy cannot rank a change there, and a changed share shows in the frame rates first.

## The baseline rule

Per scene and bench the baseline is the last accepted entry. Each new entry is compared with it, metric by metric,
on the worst repeat:

| Measured against the baseline | What happens |
|---|---|
| within the threshold | `unchanged`; the entry is accepted |
| **better** | the baseline moves; the entry names the PR that declared the gain, or `undetermined:` and every PR merged in the range |
| **worse, and a merged PR declared it** | the baseline moves; the entry names the PR |
| **worse, and no merged PR declared it** (or the drop exceeds the declared amount by more than the threshold) | the baseline **holds**, and the judge drafts an issue naming the commit range, the figures and the PRs merged in it |
| a pin changed | rebaseline, nothing judged |
| a probe died | not judged, not accepted |

A held baseline stays until a `frame2-accept` record in the store names the entry and the explanation (the PR that
caused it, now declared, or the fix).

## Declaring a performance cost

A PR that changes a scene's figures says so in its body, one line per scene, bench and metric:

```
Perf-cost: <scene|all> <pi5|beelink|both> <metric> <signed change> -- <why>
```

- `metric`: `main_attitude`, `main_air`, `second` or `gap_p95_ms` (`gap` is accepted).
- `signed change`: in the metric's own unit (updates/s, or ms for the gap), signed as the figure moves. An update
  rate that falls is negative; a gap that grows is positive.
- Example: `Perf-cost: pfd-map pi5 second -1.5 -- the map now draws airspace at every range`.
- A gain may be declared the same way (`Perf-cost: all pi5 main_attitude +3 -- glFlush instead of glFinish`), so the
  ledger names the PR that earned it.
- Several PRs in one week add up. A declaration covers a drop when it is in the same direction and the measured
  drop exceeds it by no more than the threshold.
- Not sure of the size? Run `sh tools/frame2_bench.sh <bench> <scene>` on the branch (below) before merging; the
  judge needs a number, not a guess, and a declaration that is too small still opens an issue.

Nothing fails a PR on a timing figure (scope). The rule is only that the cost is known.

## The detection threshold

A change counts as worse or better when it exceeds, as a share of the baseline figure, **twice the largest
relative repeat-to-repeat difference** measured for that metric on that bench, over every entry in the ledger
(`THRESHOLD_K = 2`; a 1% floor below which the record's two decimals do not resolve). Twice, because the worst of
two repeats is compared with the worst of two other repeats: each side can move by the spread with no change at all.
The threshold is re-derived from the whole ledger every run, so it widens if a week's repeats disagree more, and
the table it rests on is printed every run (`tools/frame2.py spread`).

From the first entries (six scenes, two repeats; `second` has three scenes):

| Bench | Metric | Largest repeat spread | Pairs | Threshold | The weekly run detects a change of |
|---|---|---|---|---|---|
| pi5 | `main_attitude` | 3.3% | 6 | 6.5% | about 1.0 SVS frame/s at 15/s; 0.6/s at 9.2/s (`pfd-map`) |
| pi5 | `main_air` | 3.3% | 6 | 6.5% | the same (it moves with the SVS rate on the Pi) |
| pi5 | `second` | 3.1% | 3 | 6.2% | 0.5 map paints/s; 0.7/s on the six-pack and engine page |
| pi5 | `gap_p95_ms` | 4.4% | 6 | 8.8% | 8-13 ms |
| beelink | `main_attitude` | 2.7% | 6 | 5.5% | about 1.6 SVS frames/s at 30/s; 0.9/s at 16.9/s |
| beelink | `main_air` | 2.7% | 6 | 5.4% | 1.6/s at 29/s; 0.9/s at 16.9/s |
| beelink | `second` | 0.3% | 3 | 1.0% (floor) | 0.1 map paints/s; 0.2/s on the gauges |
| beelink | `gap_p95_ms` | 2.6% | 6 | 5.2% | 2-4.5 ms |

**What the weekly run cannot detect.** It cannot see a change smaller than these thresholds: on the Pi, a feature
that costs half an SVS frame a second passes as `unchanged`. DSP3j saw 1 to 3 updates a second between repeats on
the Pi. The largest difference this time was 0.46/s on the Pi, so the threshold may widen once between-week runs are in the
ledger (below). The Beelink's `second` threshold is the 1% floor. It rests on three pairs that agreed to within
0.3%, and it is the one most likely to widen.

## Commands

```sh
# One command runs the whole set on one bench (scratch clone, not the live checkout; Pi scratch on /data):
WAIT_H=6 MEASURED_REV=<dev sha> D=<scratch>/run sh tools/frame2_bench.sh pi5|beelink [scene-regex]

# Judge against the store (comments of AER-9392, dumped to store.json), on a clone with dev's history:
python3 tools/frame2.py prs <baseline rev> <measured sha> > prs.json
python3 tools/frame2.py judge entries.jsonl --ledger store.json --store-author <QA agent id> \
  --prs prs.json --repo . --out judged.jsonl --emit-store store-post.json
# What a commit range cost, per scene and bench:
python3 tools/frame2.py report <rev from> <rev to> --ledger store.json --store-author <QA agent id>
# The spread and the threshold per bench and metric:
python3 tools/frame2.py spread --ledger store.json --store-author <QA agent id>
```

`frame2_bench.sh` takes `/tmp/pyefis-bench.lock` (append-open, as `bench-deploy.sh` does) for the whole run,
refuses a bench hold (`~/.bench-session`) and, on the Beelink, a sim session in flight or queued
(`processes/sim_bench.md`), and stands down with exit 11 if one starts mid-run. It writes its own
`~/.bench-session`, stops `pyefis.service`, sets the displays up as DSP3j did (Pi: two labwc title rules, `rc.xml`
backed up; Beelink: a transient X on `:0`, the empty HDMI-2 forced on at 1920x1200), and restores all of it on exit
from a trap, printing the service state, restarts and the live checkout's commit before and after.

## The weekly routine

Paperclip routine `608343bd` (QA), Wednesdays 10:00 Central, plus an API trigger for a run on request after a
merge. Each run measures current `dev` on both benches, posts one store comment (a fenced `frame2` block, one judged
entry per scene and bench) to AER-9392, files each drafted issue on the pyEfis project for Elon, and reports the
cost table and the threshold table on its run issue. Only QA's own fenced comments are the store: a record pasted
into anyone else's comment is ignored.

**Dry run of both paths** ([`dry-run.md`](dry-run.md), from `python3 docs/perf/frame2/dry_run.py
docs/perf/frame2/first-entries.jsonl`): the Pi `pfd-map` baseline, with the map's rate 20% lower in an otherwise
identical next entry, judged by the routine's own code. With a merged PR declaring `Perf-cost: pfd-map pi5 second
-1.5`, the baseline moves and the entry names the PR. With no declaration, the baseline holds at `cc9c658a` and an
issue is drafted that names the commit range, the figures and the PRs merged in it. The next entry carries a
different `src_tree`, as every real week does. Against the judge before `src_tree` stopped being a pin, the dry run
exits 1 (`second was not judged (status: rebaseline: pins changed (src_tree))`). The first version of the dry run
copied the baseline's `src_tree`, so it could not see that fault.

### First scheduled run: 2026-12-30, AER-9477

The routine fired on schedule at 2026-12-30 16:00Z (AER-9477). It measured `dev` `d8668f03` (`src/` tree
`4689a96c`) against the `cc9c658a` baselines, with 32 PRs merged in the range and none carrying a `Perf-cost:` line.
- **When it ran:** the Beelink at 19:0x-19:50Z. The Pi waited behind the AVIONICS queue for the lock (exit 7), was
  re-armed once on the same commit, and ran 2026-12-31 10:18-10:47Z.
- **Runs and pins:** every run read `RESULT ok`. Every pin but `src_tree` matched the baselines.
- **The fault it found:** `src_tree` was compared as a pin, so every scene would have rebaselined and judged nothing.
  It was fixed before the entries were posted; a test now covers it.

Result: **no worse figure on either bench, no issue drafted.** Every scene's baseline moved better. No PR declared a
gain, so each gain is recorded `undetermined` over the 32 PRs. The store is AER-9392, comment `7507a127`.

| Scene | Pi 5 SVS/s | Beelink SVS/s | Pi gap p95 ms | Beelink gap p95 ms |
|---|---|---|---|---|
| `pfd-apt` | 15.1 -> 21.4 | 30.1 -> 30.3 | 98.3 -> 60.6 | 46.9 -> 40.2 |
| `pfd-noapt` | 15.2 -> 20.9 | 30.3 -> 30.3 | 91.7 -> 55.2 | 41.0 -> 37.1 |
| `pfd-six` | 10.5 -> 13.8 | 20.5 -> 24.3 | 129.9 -> 93.1 | 63.1 -> 55.8 |
| `pfd-map` | 9.2 -> 16.8 | 16.9 -> 27.9 | 149.1 -> 102.6 | 85.9 -> 50.3 |
| `pfd-engine` | 11.7 -> 16.1 | 23.1 -> 26.6 | 120.0 -> 81.6 | 58.5 -> 52.4 |
| `pfd-50hz` | 14.7 -> 20.7 | 29.8 -> 30.1 | 103.1 -> 65.9 | 51.7 -> 45.5 |

- **The Pi's new baseline is a throttled measurement.** Max temperature was 82.0-84.8 C, and `throttled_any` was set
  on repeat 2 of every scene and on both `pfd-50hz` repeats; no baseline run had it. The throttled and unthrottled
  repeats agree within 2.3% on the SVS rate and 3.6% on the gap, inside the thresholds, so no call moved. The judged
  worst repeat is the throttled one, so a cooler week may read up to about 2% better with no code change.
- **Pi driver blocks** (recorded, not judged) moved a lot. They rose on `pfd-apt` (209 -> 1335), `pfd-noapt`
  (205 -> 2283) and `pfd-50hz` (197 -> 521), and fell on `pfd-six` and `pfd-engine` (162 -> 12) while every rate
  rose. That is a pattern to watch, not a finding.
- **Thresholds after this run** (12 pairs): two on the Beelink widened, as predicted above. `second` went from the
  1% floor to 3.0%, and `gap_p95_ms` from 5.2% to 6.8%. The Pi's are unchanged (6.2-8.8%).
- **Benches:** both were restored with `pyefis.service` active, `NRestarts=0` and each live checkout on the `dev`
  commit it was found on.

<!-- ROUTINE -->

## What this does not cover

- **Week-to-week drift is not measured yet.** The threshold comes from repeats within one session. A slower drift
  between weeks (the Pi's temperature, a background service) would read as a change; the first weeks of the ledger
  will show whether the threshold needs a between-week term, and the threshold table says what it rests on. The
  repeats are interleaved (about 18 minutes apart, not back to back), which makes their spread a better estimate
  than a burst, but it is still a lower bound on the spread between sessions.
- **Many comparisons a week.** Six scenes, four judged metrics, two benches: 48 comparisons. With a threshold set
  from one session's spread, the false-alarm rate is not known yet. An issue the weekly run opens is a measured
  difference to explain, not a verdict that the code regressed: the routine re-reads both repeats, temperatures and
  throttle bits before filing, and names any that differ.
- **Feed-driven gauges cannot exceed the feed rate.** At 20 Hz `main_air` and the six-pack and engine gauges are
  capped near 20/s; a gain above that is invisible (DSP3j). `pfd-50hz` is the headroom scene.
- **Not judged:** GUI busy, on-CPU share, driver blocks, temperature (recorded, and printed in the cost report).
- **Out of scope:** fixes, count budgets in CI, failing a PR on a timing figure, computers other than the two benches.
