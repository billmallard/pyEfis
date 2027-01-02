# CLAUDE.md

Orientation for Claude sessions in pyEfis. The SVS (synthetic vision) has the most depth here; other areas are in [docs/README.md](docs/README.md).

> **The wiki is generated.** The GitHub wiki is generated from `docs/wiki/` (images from
> `docs/images/`) by `.github/workflows/wiki-sync.yml` on every merge to `dev`. Edit the
> pages here, not in the wiki; direct wiki edits are overwritten. See `docs/wiki-publishing.md`.

## What this is

pyEfis is the **Python EFIS** for the MakerPlane open-source aircraft: a PyQt6 cockpit display that consumes flight data from a `fix-gateway` companion process over TCP.

## Where this repo lives

- Working tree: `d:/Users/wpballard/Documents/github/MAOS/makerplane/pyEfis/`
- Branch model (since 2026-07-08): **`dev`** (active development — work here) → `qa` → `master`, promoted by merge. `origin = billmallard/pyEfis` (the fork). Old feature branches (`display-changes`, `moving-map`, `svs-renderer`, …) are parked history — except **`gpu-required`**, which now serves as the **curated head of upstream PR #274** (rebuilt from `dev` minus fork-only files, then force-pushed; see `../UPSTREAM_LANDING_PLAN.md`). Older docs/memory naming `display-changes` as the active branch are **stale**.
- Upstream: `makerplane/pyEfis` — **do not push or open PRs upstream without explicit authorisation.** Standing instruction.
- Merge strategy is decided per PR (locked 2026-07-18): pyEfis **#274 squash-merges** to one signed commit; fix-gateway **#203 merge-commits**. See the landing plan Phase 0.

## Current upstream contribution (in flight)

- **PR #274** — `billmallard:gpu-required → makerplane/pyEfis:master`, the curated mega-PR (SVS, moving map, editor schema, HSI/nav, instruments). Open, awaiting upstream review (Eric Blevins). Curated = `dev` minus 3 fork-only files (`.github/workflows/editor-assets.yml`, this `CLAUDE.md`, `tools/export_svs_preview_patch.py`). **To update #274: rebuild the curated branch off `dev`, `git rm` those 3, force-push `gpu-required`.** That push updates an upstream PR, so it needs Bill's go-ahead. Plan: `../UPSTREAM_LANDING_PLAN.md`; live status: `../STATE.md`.
- Companion **fix-gateway PRs** (both open): **#203** — X-Plane rewrite + NAVSRC persistence folded in (merge-commit); **#204** — moving-map control keys via the new versioned `database/map.yaml`. #203's `send:` (FIX→X-Plane throttle/mixture) block is DISABLED by default — it commanded the engine closed once it reached X-Plane's real port.
- This CLAUDE.md is committed on `dev` (local/ssh specifics included) and is **excluded from the curated PR branch**, so it never rides upstream.
- A second, broader workspace orientation lives at `../CLAUDE.md` (the `makerplane/` umbrella, versioned in the private `maos-workspace` repo) — covers the whole stack and the cross-repo instrument-widget pipeline; live thread state is `../STATE.md`.

## Running things

The user's machine has Python deps installed in `C:\pylib` rather than the default site-packages, so `PYTHONPATH` must include it.

**Pi 5 test hardware:** `ssh pyefis` (key auth already configured) reaches the
Raspberry Pi 5 test unit. It is Claude's to use freely for on-target testing —
GL validation, perf baselines, harness runs on eglfs.

**Unit tests:**
```bash
PYTHONPATH="C:/pylib;src" python -m pytest tests/instruments/ai/test_svs.py --no-cov -q
```

The full suite runs clean in CI (Linux). On Windows a handful fail environmentally (weston, some path-order tests) — not real; trust CI. `tests/visual_svs_test.py` is a MANUAL harness (it calls `app.exec()` at import) excluded via `addopts --ignore` — never let pytest collect it or the run hangs forever. SVS deps are an extra: `pip install -e .[qt,svs]` (numpy + PyOpenGL).

**Visual harness (no gateway needed; uses mock_db):**
```bash
SVS_LAT=34.4275 SVS_LON=-119.8546 SVS_ALT=500 SVS_HEAD=87 \
SVS_RANGE=8 SVS_AUTO_RANGE=false PYTHONPATH="C:/pylib;src" \
python tests/visual_svs_test.py
```
The other env vars are at the top of the script (`SVS_PITCH`, `SVS_ROLL`, `SVS_NASR_PATH`, `SVS_DOF_PATH`, `SVS_SCREENSHOT`, ...). The harness auto-discovers data files at `pyEfis/nasr/airports.sqlite`, `pyEfis/dof/obstacles.sqlite` if present.

For background launches via the harness (so the user can interact with the window while we continue), use `run_in_background: true` and report the task ID.

## Data dependencies (all gitignored, user-supplied)

| Data | Path | Source | Used by |
|------|------|--------|---------|
| SRTM3 terrain tiles | `D:/EarthData/srtm3/<NSdir>/<tile>.hgt` | NASA SRTM v3 | Terrain elevation sampling |
| FAA NASR CSVs | `pyEfis/nasr/APT_*.csv` + `airports.sqlite` | FAA NASR cycle | Airport / runway data (preferred) |
| FAA DOF | `pyEfis/dof/DOF.CSV` + `obstacles.sqlite` | FAA DOF (56-day cycle) | Obstacles (towers, antennas) |

Build the sqlite files with `tools/build_airport_db.py` and `tools/build_obstacle_db.py`.

**On the Pi (runtime) the data lives under `/data/makerplane-data/`** (installed by the makerplane-data updater), NOT the PC paths above: terrain `terrain/tiles/N##/N##W###.hgt` (**GLO-30**, 3601², big-endian `>i2`); water `water/current/water.sqlite` (`water_polygons` table; vertices `<f8` lat/lon pairs; `kind` = ocean|water). The fix-gateway runtime config is at `~/makerplane/fixgw/config/` and is **not git-managed** — the only un-versioned deployed state.

## Architecture map

The SVS lives in [src/pyefis/instruments/ai/](src/pyefis/instruments/ai/):

- **[svs.py](src/pyefis/instruments/ai/svs.py)** — `SVSRenderer`: config, elevation sampling, and the worker-thread collectors that build overlay geometry (`_build_runway_polygons`, `_build_runway_markings` per FAA AC 150/5340-1L within `detail_distance_nm`, `_build_runway_designator_quads`, `_build_obstacles`, water, highways).
- **[svs_gl.py](src/pyefis/instruments/ai/svs_gl.py)** — `SVSGLRenderer`, the only renderer: a clipmap terrain mesh plus the overlays, drawn in shaders. The CPU tiers and the `polar` fan are deleted, and the `renderer:` key is accepted and ignored. There is no fallback: on GL failure the SVS turns itself off and the AI shows **SVS UNAVAIL**.
- **[terrain_shading.py](src/pyefis/instruments/ai/terrain_shading.py)** — the one terrain colour rule, shared with the moving map: hypsometric base, hazard bands by clearance, and no band near an airport below field elevation plus a gate.
- **[airport_db.py](src/pyefis/instruments/ai/airport_db.py)** — `NASRAirportDB` over the NASR sqlite, merged across provider packs by `make_airport_db(config)`. The `CIFPAirportDB` fallback was retired with the legacy Virtual VFR overlay (VVFR1, AER-5417).
- **[obstacle_db.py](src/pyefis/instruments/ai/obstacle_db.py)** — `ObstacleDB`, sqlite-backed range query for DOF records.
- **[ai/ai_widget.py](src/pyefis/instruments/ai/ai_widget.py)** — the host AI widget (primary-flight core). It imports **no SVS code** (CERT12b, AER-6080): the SVS plugs in through the background-renderer seam, **[background.py](src/pyefis/instruments/ai/background.py)** (`set_svs_config` -> `instrument_table.renderer("svs")(cfg)`, a dotted-path string in `screens/instrument_table.py` -> `AI.set_background_renderer`). The AI hands the renderer a frozen `FramePose` per frame (`AI.frame_pose()` -> `SVSRenderer.paint_frame`), never itself; the renderer supplies its own position interpolator (`make_pose_source` -> `pose.PoseSource`). The core item (`background.make_background_item`) sits at default `z=0.5`, between the sky/land background (z=0) and the pitch ladder (z=1). The heading-tick/FPM horizontal scale lives in core **[projection.py](src/pyefis/instruments/ai/projection.py)**; `camera.py` re-exports it. `tests/instruments/ai/test_background_seam.py` fails if the AI or the seam imports SVS code again.

## Code conventions visible in this code

- **Graceful FIX-key init**: when a FIX-database key the AI needs is missing (e.g. `TRACK` from `fix-gateway`), the constructor logs a warning and leaves the related flag in failed state rather than raising. Pattern in `ai/ai_widget.py` (try/except around `fix.db.get_item`). Apply the same pattern when adding new FIX-key consumers.
- **Construct-never-raises database loaders**: `AirportDB`/`ObstacleDB` accept missing/unreadable files; `.ready` reports the state and queries yield nothing. Mirror this when adding new data backends — never let a missing data file break the renderer.
- **Sentinel for ocean/void**: `_WATER_SENTINEL = -9999.0` marks ocean and void cells in elevation arrays. Don't substitute plain `0.0` for missing-data — coastal interpolation needs the magnitude to detect water.
- **One projection**: `camera.py` builds the view-projection matrix and the shaders apply it to every world-space marker. `camera.project()` is the CPU-side equivalent for checks and tests. Don't reimplement the perspective math.
- **No emojis in code or commit messages.** The user hasn't asked for them.

## Documentation

- [docs/svs_rendering.md](docs/svs_rendering.md) — the GPU pipeline, clipmap mesh, heightmap, config keys, failure policy
- [docs/svs_planning.md](docs/svs_planning.md) — design rationale; original Issue #28 NASR-import plan (now shipped)
- [docs/svs_hardware_options.md](docs/svs_hardware_options.md) — Pi 5 vs N150 vs Compulab vs Onlogic; verdict: an Intel N150 is the reference computer for the main PFD (Pi 5 for smaller or secondary displays), reviewed when the Qt Quick work (#1179) reports

## Configurator SVS preview patches (2026-07-02)

The configurator (makerplane-data) previews virtual_vfr with a REAL terrain
render on a canvas -- its data comes from THIS repo:

- **`tools/export_svs_preview_patch.py`** exports one JSON patch per preview
  scene (two-tier SRTM3 elevation grid: 1/1200 deg within 2.5 NM of the
  camera, 1/300 deg to 15 NM; NASR runway end-pairs; near-airport state and
  field elevation resolved at export time; ocean flood-filled from the patch
  border to the -9999 sentinel). **The SCENES dict in that file is the single
  source of truth for scene poses** -- the Pi fallback captures and the JS
  renderer both key off it. Scenes: coastal (SBA), mountains (Aspen),
  approach (Telluride RWY 9 final), final (1 NM final RWY 7 KSBA, 600 AGL).
- Regenerate + upload:
  `PYTHONPATH="C:/pylib;src" python tools/export_svs_preview_patch.py` then
  `wrangler r2 object put makerplane-configs/assets/editor/svs/<scene>.json ...`
  from makerplane-data/configurator (no CLOUDFLARE_API_TOKEN; see that repo's
  CLAUDE.md). `schema.json` is rebuilt and uploaded by
  `editor-assets.yml` on merge.
- The JS renderer twin (`renderSVS()` in configurator/public/editor.html) is
  a PORT of svs.py/svs_gl.py -- palettes, clearance bands, the elevation-gated
  airport-proximity collapse, SAFE_LOW gradient, alt-scaled exponential haze
  by 3D slant distance, painter's order with no depth test. If you change the
  GL shader's look (svs_gl.py fragment shader constants/logic), THE TWIN MUST
  FOLLOW -- full handoff notes live in
  makerplane-data/configurator/CLAUDE.md ("The SVS data-driven preview").
- Fallback webps are terrain-only GL captures at the exporter poses:
  `SVS_TERRAIN_ONLY=1` + SVS_SCREENGRAB via
  tests/visual_svs_test.py on the Pi (eglfs; stop pyefis first; output is
  1920x1080 regardless of SVS_W/H).

## Open issues

Read them live: `gh issue list -R billmallard/pyEfis --search "SVS in:title"`. Manual test cases carry the `test-case` label.

## Things to remember in the moment

- The user keeps multiple visual-harness windows running in parallel for comparison. We typically close them as `task-notification` events arrive; nothing else action-required.
- Don't run `cmd /c cd` then a git command — `git` already operates on the working tree; the compound triggers a permission prompt on this machine.
- The user values commit-history granularity. Bundled commits are acceptable when files genuinely overlap, but a focused commit per feature is preferred when it can be split cleanly.
- **Log a manual test case for EVERY visual edge case** (label `test-case`; #41 and #43 show the shape). Always record heading + whether the feature is inside the forward fan for the viewport aspect under test (see the HFOV relation below — there is no fixed fan width).
- **SVS rendering facts that masquerade as bugs:** terrain is drawn in a **forward fan set by the AI viewport's aspect ratio, not a fixed angle** — `HFOV_deg = viewport_width * _TERRAIN_HFOV_PITCH_DEG / viewport_height` (`_TERRAIN_HFOV_PITCH_DEG = 30`, `svs_gl.py`, applied to x in `camera.py:85-86` via `pixels_per_deg_h`). **AER-1973 (2026-09-23) decoupled this from `pitchDegreesShown`** (the AI widget's default is 50, kept by `atitude_indicator`; `virtual_vfr` defaults to 30 since SVSFOV2, pyEfis #1061) — `pitchDegreesShown` sets only the pitch ladder's vertical gain today; the terrain HFOV is pinned separately and does NOT change when `pitchDegreesShown` changes. Features behind/beside you aren't drawn (check heading vs bearing-to-feature against that widget's actual HFOV FIRST, not a remembered constant — e.g. ~50° on an 800x480 panel, 51.2° on 1024x600, 40° for `tools/svs_capture.py`'s 800x600 default — these numbers are unchanged by AER-1973 since the pin is still 30). `fov_deg` in the old `POLAR_DEFAULTS` was dead config for the legacy polar/CPU tiers and has been deleted (AER-1478) — the GL path never had an azimuth cull of its own. **No depth test** — overlays paint on top of terrain in painter's order (no z-fighting). Inland water with `elev_ft=NULL` is drawn at the terrain elevation sampled at **vertex 0 only** (`_collect_water_sync`). GLO-30 flattens lakes to their surface (valid, not void).
- **SIGUSR1 screenshot behavior differs by platform (AER-2002, fixed):** `kill -USR1 <pid>` → `/tmp/pyefis_screenshot.png` grabs `gui.mainWindow`. On the **Beelink (X11)** the captured image shows a blank SVS/AI panel (a `QOpenGLWidget`, GL doesn't render into an offscreen grab — expected, not a fault). The live display was not unaffected there either (AER-6639): after the grab, the next repaint of any widget over the AI (a touch on the HDG readout or the baro box) composed the AI black, and on a static bus (X-Plane off) nothing repainted the AI, so it stayed black until restart. `main.save_screenshot()` now calls `update()` on every `QOpenGLWidget` after the grab. Evidence: `docs/images/aer-6639/`. On the **Pi 5 (eglfs)** the same grab used to black out the *live* SVS until restart — root-caused to the Pi's CMA pool sitting at ~0 free in steady state (`CmaTotal 65536 kB`, `CmaFree 16 kB`; corroborated by pre-existing `/tmp/svs_gl_failure.log GL_OUT_OF_MEMORY` entries unrelated to any screenshot), so Qt's internal GL-widget grab path — an FBO operation pyEfis code has no hook into — had no memory headroom and no failure recovery. Fixed by skipping the grab entirely under eglfs (`main.py`, `app.platformName() == "eglfs"`): a SIGUSR1 there now logs and no-ops instead of writing a file. Don't re-enable a Pi screenshot without solving the CMA headroom first. Off eglfs, the FIRST grab in a process used to stall the GUI thread 2-2.9 s on the Pi under labwc (Qt's grab lays out every never-shown screen at once); the handler now delivers that pending geometry in 50 ms slices before grabbing (SHOTSTALL1, `docs/perf/shotstall1`).
- **Diagnose water/terrain from the DATA, not the GUI** (no pyavtools needed): query `/data/makerplane-data/water/current/water.sqlite` directly + ray-cast point-in-polygon for "over mapped water?"; sample GLO-30 raw (`np.fromfile(dtype=">i2").reshape(3601,3601)`, void ≤ -1000). This root-caused both the GSL "missing water" (forward fan — lake was behind) and KEYW (#44) entirely from the data side.
- **A PR that costs frames says so in its body** (FRAME2, pyEfis#1078). The weekly whole-frame run judges every merge against a per-scene baseline that records cost; it is not a ratchet. Declare a known cost with one line per scene: `Perf-cost: <scene|all> <pi5|beelink|both> <metric> <signed change> -- <why>`, for example `Perf-cost: pfd-map pi5 second -1.5 -- the map now draws airspace`. A declared cost moves the baseline and the ledger names the PR; an undeclared one opens an issue against the commit range. Scenes, metrics and units: `docs/perf/frame2/README.md`, "Declaring a performance cost".

## Lessons learned

### SVS performance is collection-bound, not draw-bound (issue #74)
The low-altitude approach stutter was the three **spatial-data collectors** — `obstacles_in_range`, `polylines_in_range` (highways), `polygons_in_range` (water) — running as Python DB scans on async worker threads, **not** the GL drawing (`paintEvent` + the cached overlays are cheap). Each had its own worker with an independent busy check, so when a position key rolled over all three fired together and their **GIL-held** Python bursts stacked into one render-stalling spike (~42% of py-spy samples; any two ~28% was smooth, all three was not). Worst **≤500 ft AGL near populated airports** (most features in range). Fixed by a shared `_collect_slot` lock that serialises the collectors (peak ~42%→~14%, no feature loss) + `_los_masked_batch`, which vectorises the per-vertex terrain LOS (the #73 regression) into one batched `_sample_elevations` call.
- **When SVS stutters, profile the collectors, not the renderer** — don't theorise from the GUI.
- **Any per-feature work on a collect worker must be vectorised numpy** — a Python per-element loop holds the GIL and stalls the 30 FPS render (`_los_masked` per vertex was the trap).
- Issue #74 is the standing low-level perf test case.

### A runway that moves on short final is a position or frame error, measured in metres (#1049)
From 50 ft the runway at the bottom of the glass is about 30 m away: a third of a metre is half a degree, 20 px at 1080 lines. Three faults were found there at once and none showed at altitude: cached overlay buffers scaled by a stale `cos(latitude)` (the runway slid 0.4 m/s in north-south flight and jumped back), runway vertices stored as float32 degrees (a 0.42 m by 0.7 m grid), and a pose that jumped to every position fix (X-Plane's position is float32 too; GDL 90 is 2.4 m).
- **Measure with `tools/svs_approach_probe.py`**, not the glass: `runway` (exact poses, drawn edge against a double-precision projection) separates the renderer from `feed` (the position path at a feed's rate and resolution). `--tree` runs either on another checkout.
- **Never store a position as float32 degrees**, and never put anything that changes with the aircraft's position into a cached buffer. Overlay vertices are anchor-relative with east unscaled; the shader applies the frame's cosine (`docs/svs_rendering.md`, "Overlays: the frame they are drawn in").
- **A fix is not the position.** `PoseSource` closes on each fix over `position_smoothing_s`; a slot the frame clock calls dates its value with `fix_coalesce.value_time()`, not the time it was called.

### Live profiling on the Pi
`~/pyefis-data-venv/bin/py-spy record --pid $(pgrep -f pyEfis.py) --duration 30 --rate 200 --format raw --output /tmp/x.raw --idle` during the descent (needs sudo for ptrace), then aggregate the folded stacks by leaf and by keyword (collectors vs `paintEvent`).

### Deploying code to a bench
Use the workspace's `processes/paperclip/scripts/bench-deploy.sh` (contract: `processes/bench_deploy.md`). It takes the bench lock, checks out `dev` or a branch you name with `--ref`, restarts the services and verifies them; `--bench pi5` selects the Pi, `--check` only reports. Do not scp or patch files into the bench checkout: that leaves a tree nobody can identify. The SVS can take ~90 s to stop on SIGTERM.

### Runtime config lives outside the checkout
pyEfis reads config from `~/makerplane/pyefis/config` (NOT the git tree). Active screen = `main/default.yaml:defaultScreen` resolved through `preferences.yaml.custom` (`SCREEN_*` map) — but the **live** panel is a Configurator/panel-manager override `screens/managed_<SCREEN>.yaml` (see the next lesson), with the SVS layer paths (`water_db_path`/`highway_db_path`/`dof_db_path`) inline. Editing the checkout or a `.dist` does nothing; edit the active tree and restart. **Resolve the file through the `SCREEN_*` map in `preferences.yaml.custom` every time, never by filename:** on 2026-12-19 the Pi's `MAP_CTL_TEST` was served from `screens/managed.yaml` while a stale `managed_MAP_CTL_TEST.yaml` sat beside it (AER-8474). (Same pattern for fix-gateway: `~/makerplane/fixgw/config/preferences.yaml` base + `preferences.yaml.custom` override.)

### A widget option "not working" on the Pi → verify the LIVE config FIRST (cost a full session, 2026-06-29)
`defaultScreen: PFD_AI_ONLY` is NOT served from `screens/managed.yaml`, nor from the `SCREEN_*`-mapped `screens/pfd_ai_only.yaml` (→ `includes/ahrs/svs.yaml`). It comes from a **Configurator/panel-manager override** `screens/managed_PFD_AI_ONLY.yaml` (`.panel_backup/` sibling, flat `svs_*` options, quoted scalars like `horizon_position: '70'`). So to toggle a `virtual_vfr`/AI option (`horizon_heading_marks`, …) for the RUNNING display, edit **`managed_PFD_AI_ONLY.yaml`** — editing managed.yaml / pfd_ai_only.yaml / svs.yaml does nothing. `apply_options` setattrs every YAML option raw, so the fix is purely landing it in the right file (no code change was needed; the widget/editor/schema/docs were all correct).

**Confirm which file is live by PROBING THE WIDGET, not by reading configs:** add a one-shot write of the widget's option state to `/tmp` from a paint/draw method, restart, read it. `enabled=False horizon_position=70` pinned it (70 lived only in the managed file). Debug traps that burned the session: (1) **pyEfis app logging does NOT reach journald** — probe via files (`/tmp` or `~`; no PrivateTmp/ProtectHome on the service). (2) **`AI.paintEvent` fires only after the SVS screen actually paints** (the DataStatus boot screen shows first) — a probe checked 15-30 s post-restart reads as falsely "never called"; wait and recheck. (3) **paintEvent DOES run under the QOpenGLWidget viewport** (the FPM / slip-ball / bank markers prove it) — "GL bypasses paintEvent" was a red herring. First instinct when an option is inert: prove it reached the live widget, THEN suspect code.

### fix-gateway does not arbitrate between plugins
Two plugins writing the same FIX key = last-writer-wins (they fight). `xplane` and `stratux` both write attitude/position — running both gives a flickering mix; enable exactly one source per key. The `quorum` plugin votes between redundant sources; it does not choose between a simulator and a sensor. For the plan see `MAOS-DESIGN/docs/AVIONICS_STACK_ROADMAP.md`.

### Methodology
Don't converge early. The first read on this stutter ("an X-Plane artifact") was wrong; the user was right it was new. Profile + A/B (disable layers, re-fly) before concluding, and treat "it worked before" as data, not noise.
