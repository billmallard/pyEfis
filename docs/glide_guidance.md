# Engine-out glide guidance: glide ring, reachable airports, best-glide bug (design brief)

Status: **PROPOSAL**, written 2026-12-10. Backlog item GLIDE1 (pyEfis#777, board
AER-7737), capability CAP-505. Nothing here is decided. This document contains
no code, adds no key to fix-gateway's `database/*.yaml`, and chooses no alert,
threshold, colour or default value. The key block in section 2 waits on
Architecture and Bill, and the decisions in section 11 are Bill's.

Revised 2026-12-13 (AER-7991) for Architecture's review, AER-7990
(`Architecture: changes`, 9 items, D1 reader: yes). The changes are in
sections 1.2, 2, 3, 5 and 10, each marked "(Architecture, item N)".

**Ratified 2026-12-14 (AER-7991).** Bill accepted D1 to D4 in section 11 as
recommended: the fix-gateway `glide` plugin, the `IAS.Vg` slot, no default
arrival height, and no ring without a wind source. The section 2 block is
ready for roadmap section 9.1; no key is minted until GLIDE2.

Context: maos-workspace `makerplane/briefs/aircraft_performance_profile.md`
sections 1, 4 and 5 (the performance-profile spike, AER-7622). PERF1
(makerplane-data#332) stores the numbers this feature needs. This brief does not
wait for it.

Sources read on 2026-12-10: pyEfis `dev` 1906be28, fix-gateway `dev` f36ac5a,
maos-workspace bc3524a, MAOS-DESIGN bab7f15, and the FAA corpus in
maos-workspace `reference/faa_text/`.

## What the pilot gets

The engine quits at 6,500 ft MSL over terrain at about 1,000 ft. The aircraft's
profile says best glide is 105 KIAS and the glide ratio is 10:1. The wind is
20 kt from the west, and the builder has set the arrival height to 1,000 ft above
the field. Two airports are nearby:

| Airport | Where | Field | Nearest page today | Glide list (this brief) |
|---|---|---|---|---|
| KBBB | 6.5 nm west, upwind | 1,200 ft | listed **first** | **not listed**: arrives about 500 ft above the field, under the 1,000 ft set |
| KAAA | 8.0 nm east, downwind | 900 ft | listed second | listed: arrives about 1,470 ft above the field |

On the map, the glide ring reaches about 8.7 nm downwind and 6.1 nm upwind,
against 7.4 nm in still air. On the airspeed tape, a bug sits at 105 KIAS.
(Arithmetic: best glide at a 5,000 ft density altitude is 113 kt true. Downwind
the groundspeed is 133 kt, so the aircraft covers 11.8 ft over the ground for
each foot of height it loses; upwind 93 kt gives 8.2 ft. The turn is left out
here for clarity. Section 1 includes it.)

The nearest-airport page sorts by distance and does not know about the wind or
the height. The glide list answers the question the pilot actually has: which
fields can I still reach?

What competitors ship: Garmin's glide range ring shows "how far the aircraft can
glide before reaching 1000' AGL", shaped by "altitude, winds, turning factors,
and terrain" (Garmin AXIS Pilot's Guide, [G1] in the spike brief). Dynon's
Emergency Glide needs the best-glide speed in setup [D1]. Both need two numbers
per aircraft, which no sensor can supply.

## What exists today

| Piece | Where | State |
|---|---|---|
| Position, track | `LAT`, `LONG`, `TRACK` (fix-gateway `database/ahrs.yaml:14`, `:23`, `:221`) | On the bus. |
| Geometric height | `TALT`, "True Altitude", ft (`ahrs.yaml:99`) | MSL from the GNSS source: gpsd `altMSL`, MAVLink `GLOBAL_POSITION_INT.alt`, the navigator adapter. gpsd and the navigator adapter flag it `bad` below a 3-D fix; MAVLink carries fix type and vertical accuracy beside it; the X-Plane sim sets no flag (`database/writers.yaml`, `TALT` row). |
| Indicated altitude | `ALT` (`ahrs.yaml:81`) | Barometric, at the pilot's `BARO` setting. |
| Density altitude | `DALT` (`ahrs.yaml:108`) | Compute stage `altDensity` (`plugins/compute.py:158`). |
| Wind | `WINDSPD`, kt, and `WINDDIR`, **magnetic**, from (`ahrs.yaml:1141`, `:1150`), `tol` 20000 | Compute stage `windTriangle` from `GS`, `TRACKM`, `TAS` and `HEAD` (`compute.py:961`). Fixed on `dev` by WIND1 (CAP-113). Without air data (`TAS`, `HEAD`) there is no wind. |
| Best-glide speed | none | `IAS` carries `aux: [Min,Max,V1,V2,Vne,Vfe,Vmc,Va,Vno,Vs,Vs0,Vx,Vy,Vgnd]` (`ahrs.yaml:43`). There is **no best-glide slot**. |
| Glide ratio | none | Stored by PERF1 (makerplane-data#332, in progress) as `meta.performance`. Not delivered to the device yet. |
| Airports | pyEfis `flightplan/waypoints.py` | Each airport has `elev_ft` (`:106`) and its longest runway (`runway_len_ft`, `:131`). `nearest()` (`:663`) returns them sorted by distance. The pack is the installed navdata airports pack, plus any provider airport packs. |
| Terrain | pyEfis map `TerrainLayer`, SVS | Sampled in the display process (`instruments/map/__init__.py:1490`). GLO-30 tiles in the installed terrain pack. |
| Pack content in the gateway | one reader | "The gateway reads no navdata" (fix-gateway `plugins/fpl_exchange/__init__.py:14`). The gateway already reads one pack: MAGVAR2 reads the magmodel pack through a private data-root helper (`plugins/compute.py:979-1001`, `_data_root`/`_pack_path`). The architecture audit counted a navdata reader in fix-gateway as a new cost (maos-workspace `makerplane/briefs/architecture_audit.md` section 2.2). |
| A best-glide or glide-reach computation | nowhere | No key, plugin or widget computes reach. The airspeed tape draws no `Vx`/`Vy` marks today. It draws arcs from `Vs0`, `Vs`, `Vfe`, `Vno`, `Vne` and the `IASSEL` bug (`instruments/airspeed/__init__.py:71`, `:318`). |

## 1. How reach is computed, and where it runs

### 1.1 The computation

**Recommendation: compute reach on each of a fixed set of radials, marching
outward in steps. Use the configured glide ratio, the current wind, true
airspeed at best glide, and the terrain under each step. Stop where the glide
path reaches the arrival height above the ground.** Reasons follow the steps.

1. **Height.** Start at `TALT`, the geometric MSL height. Do not use `ALT`.
   Terrain and field elevations are MSL. A wrong `BARO` setting moves `ALT` by
   about 1,000 ft per inch, and cold air moves it further, so a ring built on
   `ALT` would be wrong by the altimeter's error in the direction the pilot
   cannot see. GLO-30 heights are on the EGM2008 geoid, and a GNSS receiver's
   MSL is usually on EGM96. The two differ by a few feet, which is far below the
   other errors here.
2. **Air mass.** At each step's height, true airspeed at best glide is
   `TAS_g = Vg / sqrt(sigma)`. Sigma is the density ratio at that height, taken
   from `DALT` and adjusted along the descent at the standard lapse. `Vg` is
   treated as calibrated airspeed. The POH gives KIAS, and the difference at
   best glide is small. The build row states the difference it accepts.
3. **Wind.** The groundspeed along bearing `theta` is the along-track wind
   component plus `sqrt(TAS_g^2 - crosswind^2)`. `WINDDIR` is magnetic, so it is
   converted with `MAGVAR` before any true-bearing arithmetic. If the crosswind
   is at least `TAS_g`, that radial has no reach.
4. **Glide ratio over the ground.** `L/D * GS(theta) / TAS_g`. FAA-H-8083-3C
   p. 3-21 defines the glide ratio as "the distance the airplane travels in
   relation to the altitude it loses". P. 3-23 says that "with a tailwind, the
   airplane glides farther because of the higher groundspeed". This is that
   sentence, as arithmetic.
5. **The turn.** First the aircraft turns from its current track to `theta`.
   The altitude lost in that turn comes from the turn's duration at a
   configured bank and the higher sink rate in the turn. At L/D max, induced
   drag equals parasite drag, so at load factor `n` drag rises by
   `(1 + n^2) / 2`. Garmin names "turning factors" [G1]. The bank angle is a
   configuration value. This brief proposes no number for it.
6. **Terrain.** March along the great circle in fixed steps and sample terrain
   at each one. The radial ends at the first step where the path's height
   above the terrain falls to the **arrival height**. That is the Garmin ring
   definition, with the builder's arrival height in place of Garmin's fixed
   1,000 ft. A ridge cuts the radial short, and the ground beyond a ridge is not
   counted.
7. **Airports.** An airport is reachable when two things hold: the path along
   its great circle, after the turn, never falls below the arrival height above
   the terrain on the way, and it reaches the field at least the arrival height
   above `elev_ft`. The engine publishes the arrival height itself (section 2),
   so the display shows the margin and does not recompute it.

**One arrival height, not two.** The ring and the airport test use the same
number. Near a field the terrain is the field, so the two tests agree there.
FAA-H-8083-3C p. 9-28 frames the goal of a power-off approach as arriving "at
the normal key position at a normal traffic pattern altitude for the selected
landing area". Whether the builder's number should be pattern altitude, 1,000 ft
or something else is Bill's call (section 11, D3). No default is proposed here.

**What the model leaves out, stated so the FHA row can carry it.** Wind changes
with height during the descent, and the model uses the current wind for the
whole glide. Weight is left out: FAA-H-8083-3C p. 3-23 says weight does not
change the glide angle "provided the pilot uses the proper airspeed", but a
fixed `Vg` is the proper airspeed only at one weight. Sideslip is left out: the
wind triangle reads a slip as wind. Configuration is assumed clean, as PERF1
stores it ("clean, gear and flaps up"), and FAA-H-8083-3C p. 3-23 notes that
drag from flaps, gear and cowl flaps "reduces the distance traveled". A
windmilling or stopped propeller is whatever the POH figure assumed.

**Rate and cost.** 36 radials (section 2) each marched to at most the still-air
reach. At 12,500 ft above the ground and 12:1, that is 25 nm, about 100 steps at
a quarter of a nanomile, or 3,600 terrain samples a cycle. Vectorised, that is
one batched elevation lookup per cycle at 1 Hz. The airport test reuses the
same marched profile on the airport's bearing, plus one short march per
airport inside the ring's largest radius.

### 1.2 Where it runs

**Recommendation: a new fix-gateway plugin, `glide`. It reads the airport table
and the terrain tiles from the installed makerplane-data packs, read-only, and
publishes every result as a key.** Reasons:

- **The governing rule puts it there.** MAOS-DESIGN roadmap section 9: "When no
  engine computes the fact yet, add it to the engine or compute stage that owns
  the data, in fix-gateway, first." "Can I reach KAAA, and with how much to
  spare?" is a fact about the aircraft, not presentation.
- **Every consumer is on the bus.** The map, a reachable-airport page, a second
  head, the gateway's own crew-alerting plugin (`cas`) for any future alert
  (section 7), and the autopilot follow-on (section 6) all read the same keys.
  If a display computed reach, each of them would need its own copy, and the
  copies would drift.
- **It survives a display failure.** The plugin **ships leader-only**: every
  node computes and only the quorum leader publishes. This is `compute`'s
  `require_leader` as the code defaults it, not as `compute` ships: the stock
  `compute.yaml` turns it off for all 29 functions that set it
  (`compute.py:1376-1377`). `glide` takes no such switch off in its stock
  config, because without it a two-gateway quorum gives every `GLD*` key two
  writers (Architecture, item 9). The computation holds no state, so a leader
  handover needs nothing carried over. On a two-display panel, losing the head
  that computed reach would otherwise lose it on both.
- **It keeps the terrain march out of the display process.** pyEfis#74 showed
  that Python work on the display's worker threads stalls the render through
  the GIL. A 1 Hz batched sample is small, but the gateway is a separate
  process, so it cannot stall the display at all.

**What it costs, plainly.** The gateway gets its first run-time navdata and
terrain readers. It is the gateway's **second** pack-content reader, not its
first: MAGVAR2 already reads the magmodel pack (Architecture, item 1). The audit
counted a navdata reader as a cost when it chose pyEfis for route strings
(`architecture_audit.md` 2.2, Route B). That choice turned on structure, though:
a route expanded in the gateway would lose its airway and procedure segments.
Here nothing structural is lost. The readers need one query on the airports
table (identifier, position, elevation, longest runway) and a tile sampler.

- **One pack locator.** GLIDE3 extracts compute's private `_data_root` and
  `_pack_path` (`plugins/compute.py:979-1001`) into a shared `fixgw` module, and
  both MAGVAR2 and `glide` read through it. No pack path is hard-coded in the
  plugin.
- **Ready means queryable.** Both readers follow the stack's rule that a
  database loader never fails on construction, and add the half that pyEfis's
  airport reader misses: it checks 1 of the 3 tables it queries
  (`instruments/ai/airport_db.py:112`), so an airports-only pack reports ready
  and then raises on every query. The gateway reader checks every table it
  queries and the pack's `pack_meta` kind (makerplane-data
  `packtools/packmeta.py:89-96`). A failed check or a failed query sets
  `GLDSTAT` NO AIRPORTS (`0x40`) and never raises out of the plugin loop
  (Architecture, item 2).
- **Tiles as a read-only memmap.** The tile sampler maps each GLO-30 tile as a
  read-only big-endian `>i2` memmap. It does not decode a tile to float32 the
  way the SVS does (`instruments/ai/svs.py:217`, `:327-332`): that is 52 MB a
  tile, and the up-to-4 tiles a 25 nm ring touches would cost about 208 MB in a
  second process. A memmap shares the page cache pyEfis already fills
  (Architecture, item 4).
- **Geometry in `fixgw/geo.py`.** It already has bearing, distance and
  destination point (`geo.py:63`, `:68`, `:132`, `:157`), all scalar. GLIDE3
  adds a vectorised destination point there, not inside the plugin; 3,600
  scalar calls a second would hold the GIL (pyEfis#74) (Architecture, item 8).
- **One airport answer in two repos.** fix-gateway CI cannot import pyEfis's
  `nearest()`, so the conformance test is a golden file: a fixture pack, then
  identifier, elevation and longest runway for each airport, asserted by a test
  in each repo against that repo's reader. The gateway reads the same airport
  packs as `nearest()`, provider packs included (today provider airports reach
  1 of 4 consumers). `GLDAPT<j>` carries the pack identifier that pyEfis's
  `WaypointIndex` keys on (NASR `ARPT_ID`), so a tap on the list resolves as a
  Direct-To target (Architecture, item 5).

The packs must also be installed where the gateway runs. On today's single-box
benches they are. A future headless hub would need the terrain and navdata packs
too.

**Considered and not recommended:**

- **A pyEfis engine module (not a widget) that writes the keys.** One repo, no
  new reader, and the data is already open there. But the rule names fix-gateway
  as the home. Two heads would be two writers unless one head is chosen by
  config, and losing that head loses the function on both. This is the fallback
  if Architecture refuses the gateway readers (section 11, D1).
- **Each widget computes what it draws.** This is a reconstruction in each
  consumer, and the rule forbids it outside an approved stopgap. Not proposed,
  even as a stopgap, because nothing downstream is built yet, so nothing is
  waiting on one.

## 2. Proposed keys (a roadmap section 9.1 block)

The block below is written to be pasted into MAOS-DESIGN
`docs/AVIONICS_STACK_ROADMAP.md` section 9.1 once it is ratified. No key in it
exists yet, and this item mints none.

---

**Engine-out glide reach**: *proposed* 2026-12-10 (GLIDE1, AER-7737, pyEfis
`docs/glide_guidance.md`; CAP-505). The reach of an unpowered glide at best-glide
speed from the present position, height, wind and terrain. Every output comes
from one fix-gateway plugin, `glide`. The best-glide speed is a new `IAS` aux
slot. The glide ratio and the arrival height are plugin configuration (section
3), not keys.

| Key | Meaning | Writer / derivation |
|---|---|---|
| `IAS.Vg` | Best-glide indicated airspeed, kt, an aux slot on `IAS` next to `Vy` | Init data: `aircraft.ini` (`IAS.Vg = <kt>`), delivered from PERF1 by config-pull (section 3). Like every other `IAS` aux, it has no live writer. |
| `GLDSTAT` | Status bitfield, `int`. `0x01` NO PERF (glide ratio, arrival height or `IAS.Vg` unset), `0x02` NO POSITION (`LAT`, `LONG` or `TRACK` not fresh), `0x04` NO HEIGHT (`TALT` not fresh), `0x08` NO WIND (`WINDSPD` or `WINDDIR` not fresh), `0x10` NO AIR DATA (`DALT` or `MAGVAR` not fresh), `0x20` NO TERRAIN (a needed tile is missing), `0x40` NO AIRPORTS (the airport pack is missing, fails its table or `pack_meta` check, or a query fails), `0x80` WIND HELD (the ring and list use WIND2's held wind from before a turn; added by GLIDE-WIND, fix-gateway#638). The ring is valid only while bits `0x01` to `0x20` are all clear; `0x80` does not invalidate it. | `glide` plugin. Rewritten every second, `tol` 3000. |
| `GLDRNG<i>` | Reach along a radial, `float`, nm, `i` = 1..36 (a literal, not a variable), on **true** bearing `(i - 1) * 10` deg | `glide` plugin. `fail` while the ring is not valid (`GLDSTAT`). Rewritten every second, `tol` 3000. |
| `GLDAPTCNT` | Number of reachable airports listed, `int`, `0..j` | `glide` plugin. `fail` while the ring is not valid or `0x40` is set. |
| `GLDAPT<j>` | Reachable airport identifier, `str`, nearest first; `j` = 1..5 | `glide` plugin. Rows past `GLDAPTCNT` are `fail`. |
| `GLDAPTBRG<j>` | Bearing to it, **magnetic**, bearing-TO, `float`, `0.0-359.9` | `glide` plugin |
| `GLDAPTDIS<j>` | Distance to it, `float`, nm | `glide` plugin |
| `GLDAPTARR<j>` | Height on arrival above its field elevation, `float`, ft | `glide` plugin |
| `GLDAPTRWY<j>` | Its longest runway, `int`, ft | `glide` plugin, from the same airport table pyEfis's `nearest()` reads |
| `MAPGLIDE` | Map layer toggle for the glide ring | The panel, under the map-layer-toggle block ("Map layer toggles", 9.1), as for `MAPAIRPORTS` |

**Proposed frozen decisions:** (a) Every key has exactly one writer: the `glide`
plugin, except `IAS.Vg` (init data) and `MAPGLIDE` (the panel). The display reads
the keys and never re-derives reach (section 9, governing rule). (b) The ring
radials are indexed by **true** bearing, because the map draws in true and a
magnetic index would rotate with `MAGVAR`. Airport bearings are magnetic and
bearing-TO, like every bearing on the rose (decision (a) of the bearing-pointer
block). (c) Height is `TALT`, never `ALT` (section 1.1). (d) The ring is published
only when every input is fresh. There is no partial ring, no still-air ring when
the wind is unknown, and no last good ring held over (section 5). Amended by
Bill's ruling of 2026-12-20 (GLIDE-WIND, fix-gateway#638), which supersedes the
no-ring-in-a-turn reading: no still-air ring; in a turn the ring uses WIND2's
held wind and `GLDSTAT` `0x80` says so. (e) The list
is reachable airports only, nearest first. The engine does not filter on runway
length; the display dims short runways (NRSTRWY1's rule: dim, never hide). (f)
No alert, threshold, colour or default value belongs to this block.

---

**Recommendation:** ratify the block as named. **Reasons:** a status bitfield
lets the display say *why* there is no ring, and pilots read that differently
from a missing ring. Thirty-six radials at 10 deg give the shape terrain and wind
produce, without a dynamic list: like `TFC<k>` for traffic, a fixed indexed block
is the established answer for a list. Five airports is what a pilot can compare
at a glance in an emergency, and the build row can change the count before
minting. The list is ordered nearest first, not by arrival margin, because the
error in the reach estimate grows with distance (wind aloft, weight). So the
nearest reachable field is the one the estimate is most sure of, and its margin
is shown beside it.

**The radial count is fixed at 36, not a variable** (Architecture, item 7).
If it were a builder-set variable, a builder who set 72 would move every
`GLDRNG<i>` to a different bearing under every consumer. Thirty-six is minted as
a literal range. The airport count `j` is a variable, because changing it only
lengthens or shortens the list. Its letter is the minting row's to pick (`r` is
already the encoders', `variables.yaml`).

## 3. How PERF1's numbers reach the device

PERF1 stores `meta.performance`: best-glide speed, glide ratio, reserve minutes,
minimum runway length and descent rate. Every field is optional, and it delivers
nothing (makerplane-data#332). The spike brief's section 5 sets out the split.
This brief takes it as follows.

- **Best-glide speed: the `IAS.Vg` aux slot, through `aircraft.ini`.**
  Recommended, because it is a speed on the tape of the same kind as `Vy`. The
  bug and the computation read one value, and it rides the delivery path that
  already carries the V-speeds (ACINI1: config-pull installs `aircraft.ini`
  after dry-running it through fix-gateway's loader). The slot is a FIX contract
  change, so it is Architecture's to review and Bill's to approve (D2).
- **`IAS.Vg` needs a release order** (Architecture, item 6). A gateway older
  than GLIDE2 raises on an unknown aux (fix-gateway `database.py:193-197`).
  Config-pull's dry run counts that line bad and refuses the whole
  `aircraft.ini` (makerplane-data `pyefis_data/config_pull.py:1280-1335`). So a
  device whose gateway lags would get no V-speed update at all, silently.
  GLIDE4 therefore probes the device's gateway for the `Vg` slot and omits
  `IAS.Vg` when it is absent, as config-pull already does for the cylinder
  count (`config_pull.py:1392-1412`). Recommended over a stated order ("GLIDE2
  reaches the device's tier before GLIDE4 ships"), because an order holds only
  while every device updates both packages together.
- **Glide ratio: the `fixgw:` block, into the `glide` plugin's config.**
  Recommended over a key, because nothing on the bus changes it in flight. A
  key would be a value with no live writer and room for a second one. If a
  later item lets the pilot pick a configuration in flight (gear down, prop
  stopped), that is when it becomes a key.
- **Arrival height: the same `fixgw:` block.** It is not a PERF1 field today.
  The delivery row (GLIDE4) adds it to PERF1's section as one more optional
  number, with no default (D3).
- **Reserve (minutes): not read by glide.** It is a fuel figure, consumed by
  the fuel computer's follow-on (FUELC-ALRT, fix-gateway `doc/fuel_computer.md`
  section 8). A glide does not burn fuel.
- **Minimum runway length: not read by the engine.** It is a pyEfis display
  preference (NRSTRWY1). The list carries each airport's longest runway
  (`GLDAPTRWY<j>`) so that the display can dim short ones without a lookup.

Today the `fixgw:` block carries ownship address and intercom settings into
fix-gateway's `preferences.yaml.custom` (makerplane-data
`pyefis_data/config_pull.py:44`, cited from the spike brief, not re-read here).
The delivery row extends it.

## 4. The glass: ring, list and bug

Three changes on the glass, each reading keys only. **How each one looks is
Bill's call.** This brief proposes no colour, line style, symbol or wording.

- **The glide ring on the moving map.** A closed outline through the 36
  `GLDRNG<i>` points, drawn around ownship, behind traffic and the route. It
  is a new map layer with its own `MAPGLIDE` toggle, like the other layers, and
  it is subject to declutter. When `GLDSTAT` says the ring is invalid, the
  layer draws no ring and shows a short reason from the status bits. Never a
  blank map with no explanation. Reachable airports can be marked on the
  airport layer by matching `GLDAPT<j>`.
- **The reachable-airport list.** Identifier, bearing, distance, arrival height
  and longest runway for each `GLDAPT<j>`. It can be a tab on the nearest
  page, a window, or both. One tap makes the airport the Direct-To target
  through the existing flight-plan command channel. The ordering is the
  engine's. Short runways are dimmed under NRSTRWY1's rule. An empty list with a
  valid ring means no field is in reach, which is a fact the pilot needs said
  plainly. How it is said is Bill's call, and whether it is ever an alert goes
  to section 7.
- **The best-glide bug on the airspeed tape** at `IAS.Vg`, distinct from the
  `IASSEL` bug. Absent when the slot is unset. AC 90-89C (2/14/23) para.
  4.4.1.11 already asks an amateur builder to mark the airspeed indicator, or
  set it "electronically on the MFD", at the "predicted" best glide speed
  before first flight, and para. 2.1.8 puts best glide speed in the flight
  test plan. The bug is that marking, kept in the aircraft's profile.
  FAA-H-8083-25C p. 7-7 records a
  propeller overspeed where the POH best-glide speed was the wrong speed and the
  aircraft landed off-field. FAA-H-8083-3C p. 3-23 ties the proper speed to
  weight. So the bug is a reference, and the POH procedure governs. The label
  should not imply otherwise, and its wording is Bill's.

**Always on, or on demand.** This brief recommends drawing the ring whenever
its layer is on, engine running or not. The ring answers "where could I go if
the engine quit now", and that matters before it quits: AIM 7-6-7.b asks the
pilot crossing mountains to keep "sufficient altitude ... to permit gliding to
a safe landing in the event of engine failure". Showing it automatically on a detected
engine failure is an alert, so it belongs to section 7.

**Annunciate, never lock out.** Nothing here inhibits any control, mode or page.
The feature only adds information.

## 5. When an input is missing or stale

**Recommendation: no ring and no list unless every input is fresh, with the
reason published. Never a guessed ring, and never the last good one held over.**
A ring is read as a boundary. A ring drawn from a guess is worse than none,
because the pilot will turn toward it.

| Input | Missing or stale (`old`, `bad`, `fail`, or never written) | Ring | List | Bug |
|---|---|---|---|---|
| Glide ratio or arrival height unset | `GLDSTAT` NO PERF | none | none | as `IAS.Vg` |
| `IAS.Vg` unset | NO PERF (TAS at best glide needs it) | none | none | none |
| `LAT`, `LONG`, `TRACK` | NO POSITION | none | none | shown |
| `TALT` (e.g. below a 3-D fix) | NO HEIGHT. There is no fallback to `ALT`: a baro height on a terrain datum is a guess with an unseen error | none | none | shown |
| `WINDSPD`, `WINDDIR` | NO WIND. No still-air ring: it overstates reach upwind by exactly the wind's effect. Exception, in a turn: bad but not `old` or `fail`, with `WINDHELD` fresh and true, is WIND2's held wind from before the turn; the ring and the list use it and `GLDSTAT` `0x80` WIND HELD is set (Bill, 2026-12-20, superseding this row's no-ring-in-a-turn rule; GLIDE-WIND, fix-gateway#638). No age cap (Bill, 2026-12-22) | none, or held | none, or held | shown |
| `DALT`, `MAGVAR` | NO AIR DATA | none | none | shown |
| A terrain tile on any needed radial or path | NO TERRAIN. The whole ring goes, not one radial | none | none | shown |
| Airport table | NO AIRPORTS | shown | none | shown |
| The `glide` plugin stops | Every `GLD*` key goes `old` within its 3 s `tol` | none | none | shown |

Two cases need the build row's care:

- **Open water.** A tile can be absent because it is open ocean or because it
  is outside the installed region. The plugin must treat the first as height 0
  and the second as unknown (NO TERRAIN). Without that distinction, a coastal
  flight loses the ring exactly where a ditching decision needs it. **The device
  does not carry that record today** (Architecture, item 3). GLO-30 ships no
  tile for open ocean. On the device, `.regions.json` maps region to edition and
  `.region_tiles.json` maps region to tile paths (makerplane-data
  `pyefis_data/core.py:870-892`); no region footprint or ocean list is
  installed. The footprint exists only at build time (`packtools/regions.py`).
  A makerplane-data row, GLIDE-OCEAN (section 10), installs it. Until it lands,
  every absent tile is NO TERRAIN, never height 0, so the ring is lost over
  open water.
- **No air data at all.** On an install with GPS but no `TAS` or `HEAD`, the
  wind is never computed, so this design never draws a ring. Offering a
  labelled still-air ring there is a real option, but it is a guess the pilot
  must be told is one. It is Bill's call (D4), and this brief recommends
  against it for v1.

## 6. Autopilot coupling: left out, as a named follow-on

**GLIDE-AP, under CAP-501.** Garmin's Smart Glide also flies the autopilot to
the airport (the spike brief's section 4, from search summaries), and Dynon's
Emergency Glide needs a two-axis autopilot [D1]. It is left out of this item for three reasons:

- **No GA autopilot of ours can fly it.** CAP-501 is PARTIAL with no GA
  autopilot box integrated, and CAP-502 is ABSENT: no source implements an
  airspeed-hold mode, and pitch-for-speed at `Vg` is what a coupled glide flies.
- **It needs a trigger,** a detected engine failure or a pilot command. A
  detected failure is an alert, and its threshold belongs to section 7.
- **It is a mode on the request channel** (`APCMD`), which has its own two-head
  arbitration item (AFC9). A glide mode added before that settles would
  inherit the crossing-request fault.

The follow-on would add a glide request to `APCMD`, steering to `GLDAPT1` (or the
pilot's choice) at `IAS.Vg`. This brief's keys already carry everything it would
read.

## 7. Alerts and thresholds: none proposed

This brief proposes no alert, annunciation level, threshold or colour. Each is
routed to one named follow-on:

**GLIDE-ALRT.** A run of maos-workspace `makerplane/processes/instrument_verification.md`
for the glide ring, the list and the bug. Stage 0 scopes the widgets, and stage
1 grounds them in the FAA corpus. It decides, with Bill: whether "no field in
reach" is annunciated, and at what level; whether a detected engine failure
brings the ring, list and bug forward on its own; and how the `GLDSTAT` reasons
read. AC 23.1311-1C governs the presentation: annunciation in section 18 and
colour in section 22, as the fuel brief routes them (fix-gateway
`doc/fuel_computer.md` section 8).

## 8. Hazard: draft FHA rows

Drafted for pyEfis `docs/safety/fha_avionics_stack.md`, section 3.2, in its
format. They land with the first glass row (GLIDE5), and did: the FHA's rows cite
the map layer's MAP-GLD-001 to MAP-GLD-007 (`docs/moving_map_spec.md` section 5.16)
in place of "none yet". Severity is left **TBD** for
Safety and Compliance, as the FHA does for every function it has not graded.
The candidate given for GLD-2 is this brief's, not a grading.

| ID | Function | Mode | Sev. | Mechanism | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| GLD-1 | Engine-out glide reach (ring, reachable-airport list; planned: GLIDE2 to GLIDE7, not built) | L | TBD (Min expected: the pilot still has the nearest page, the chart and the view outside) | Any input missing or stale, the `glide` plugin down, a pack missing: the ring and list are removed and the reason is shown (`GLDSTAT`) | none yet: to be specified in GLIDE3 and GLIDE5 (no ring without every input fresh; reason always shown) | Not built |
| GLD-2 | Engine-out glide reach | M | TBD (candidate Haz: a pilot who turns toward a field the ring says is in reach, and lands short, off-airport, at low height) | The ring or list **overstates reach** with no warning: (a) a glide ratio or best-glide speed entered too high, or a POH figure for a configuration not flown (gear, flaps, cowl flaps, prop windmilling or stopped; FAA-H-8083-3C p. 3-23); (b) wind aloft differing from the wind at the starting height; (c) a slip read as wind by the wind triangle (`compute.py:961`); (d) the aircraft heavier than the weight `Vg` was published for (p. 3-23); (e) a terrain void or registration error along a path, or a field elevation error; (f) the published speed not being the best speed, as in FAA-H-8083-25C p. 7-7's propeller overspeed; (g) a `TALT` error with valid flags; (h) sinking air, which the model does not see: AIM 7-6-7.a warns of "severe updrafts and downdrafts" near abrupt terrain; (i) on an E-AB before flight test, a "predicted" best glide speed (AC 90-89C para. 4.4.1.11) and a guessed ratio; (j) the wind held from before a turn or slip (`GLDSTAT` `0x80` WIND HELD) differs from the wind now. Wind changes more with height lost than with time, so the error is largest in a descending orbit or spiral and through the friction layer, the lowest few thousand feet (AC 00-6B paras 7.3-7.4). It also carries the residual the wind triangle had as the gate closed. The mark says the wind is old, not by how much or in which direction: reach is overstated on the radials where the held wind gives more tailwind than the present wind, usually downwind. The hold also lasts as long as a gate input (`ROLL`, `ALAT`) is old, bad or failed, in wings-level flight, with no age cap (Bill, 2026-12-22) | none yet. To specify: `TALT` never `ALT` (frozen decision (c)); no partial or still-air ring (frozen decision (d)); the configured inputs validated at entry (PERF1's PUT validation); a sim-bench comparison of predicted against flown reach (GLIDE3). For (j): the ring uses a bad wind only when `WINDSPD`/`WINDDIR` are bad but not old or failed and `WINDHELD` is fresh and true; the phantom turn wind with nothing held, and a failed wind, stay NO WIND; a failed input drops the held wind (fix-gateway#656, tests in `tests/plugins/glide/test_plugin.py` and `tests/plugins/compute/test_wind_triangle_shipped_config.py`). Every consumer that draws the ring or the list renders `0x80` (GLIDE5, and any later consumer) | Not built. No margin is applied for (b) to (d); whether one should be is a threshold for GLIDE-ALRT. The display must not label the ring as anything but an estimate; the wording is Bill's. (j) is a marked error only once the glass draws `0x80`; until GLIDE5 no consumer reads `GLDSTAT`. No limit on height lost since the hold (Bill, 2026-12-22); the descending-orbit re-fly decides whether one goes back to him (a limit is warranted if any radial's held-vs-live difference at roll-out exceeds arrival height x glide ratio). A height limit would need WIND2 to publish the height at the hold. At roll-out the ring and list can step when `0x80` clears (input to GLIDE6) |

## 9. FAA material this brief touches, and what was searched

| Source (edition) | Where | Used for |
|---|---|---|
| FAA-H-8083-3C, Airplane Flying Handbook (2021) | p. 3-21 (PDF p. 82) | Glide ratio defined (section 1.1, step 4) |
| FAA-H-8083-3C | p. 3-22 (PDF p. 83) | Best glide airspeed: "the greatest forward distance for a given loss of altitude in still air", at L/D max (sections 1.1, 4) |
| FAA-H-8083-3C | p. 3-23 (PDF p. 84) | Weight changes the proper speed, not the angle; drag items shorten the glide; a tailwind lengthens it (sections 1.1, 4, 8) |
| FAA-H-8083-3C | p. 9-28 (PDF p. 199) | A power-off approach arrives at the key position at normal pattern altitude (section 1.1, arrival height) |
| FAA-H-8083-3C | p. 11-13 | Night engine failure: "establish the best glide configuration and airspeed. Turn the airplane towards an airport" (the purpose of the list) |
| FAA-H-8083-25C, Pilot's Handbook of Aeronautical Knowledge | p. 7-7 (PDF p. 167) | Propeller overspeed: the published best glide speed was not the right speed (sections 4, 8) |
| AC 90-89C (2/14/23), Amateur-Built Aircraft and Ultralight Flight Testing Handbook | para. 2.1.8 (PDF p. 15); para. 4.4.1.11 (PDF p. 63) | Best glide speed is a flight-test item; the airspeed indicator is marked at the "predicted" best glide speed, electronically on an MFD if fitted (sections 4, 8) |
| AIM (2026-07-09) | 7-6-7.a, b | Keep altitude to glide to a safe landing over mountains; downdrafts near abrupt terrain (sections 4, 8) |
| AC 23.1311-1C (11/17/2011) | sections 18, 22 | Annunciation and colour, routed to GLIDE-ALRT (section 7) |
| AC 23.1309-1E | Appendix 1 | The FHA's severity scale (section 8); no row names a glide or forced-landing function |

**Page citations corrected from the item's text.** The backlog item cites the
handbook's p. 3-21 for both glide ratio and best glide, and the PHAK's p. 7-6.
In the corpus, the page markers put the glide ratio on 3-21, best glide on
3-22, and the propeller-overspeed case on 7-7, which follows the "7-6" marker
(`faa-h-8083-25c.txt`, PDF page 167). The pages above are the corpus's.

**No criterion for a glide-reach display was found.** A search of
`reference/faa_text/` (the AIM of 2026-07-09; ACs 00-6B, 20-115D, 20-138D Chg 2,
20-175, 20-27G, 23.1309-1E, 23.1311-1C, 25-11B, 90-105A and 90-89C; 14 CFR vols.
1 and 2, 2025; FAA-H-8083-2A, -3C, -15B, -16B and -25C; Orders 7130.3A and
8260.3G; the Chart User's Guide; the MOSAIC final rule) for "glide", "best
glide" and "forced landing" found the passages above and nothing that sets a
requirement on a display of glide reach. Most "glide" hits elsewhere are
glideslope and glider text. The 14 CFR "best glide" hits are rotorcraft
autorotation data (parts 27 and 29). The AIM's forced-landing hits are
ditching and mountain-flying advice. FAA-H-8083-2A's hits are risk-management
examples. The vendor behaviour (Garmin,
Dynon) is cited from the spike brief's sources, not from the FAA.

This brief makes no certification claim and implies none. Glide reach is
supplemental information on an experimental installation.

## 10. The build, as rows

Each row is one repo and one PR, in dependency order. None starts before
Architecture and Bill ratify the section 2 block.

| Row | Size | Repo | What | Depends on |
|---|---|---|---|---|
| GLIDE2 | S | fix-gateway | Mint the section 2 keys: `Vg` in `IAS`'s aux list, a new `database/glide.yaml` in the stock include with the two new variables, `MAPGLIDE` beside the other map toggles. Add `writers.yaml` rows, each with `no_writer` naming the row that adds its writer (GLIDE3 for `GLD*`, GLIDE5 for `MAPGLIDE`). Add `doc/glide_keys.md`. A test that the keys load and the writer check passes. | Ratification |
| GLIDE-OCEAN | S | makerplane-data | Install each terrain region's footprint (or its ocean-tile list) on the device beside `.regions.json`, from the build-time `packtools/regions.py`, so a reader can tell an ocean tile from a tile outside the region. Owner AVIONICS-DATA. | Ratification |
| GLIDE3 | M | fix-gateway | The `glide` plugin: extract compute's `_data_root`/`_pack_path` into a shared `fixgw` module and read packs through it (MAGVAR2 moves onto it); read-only airport and terrain readers that never fail on construction and report ready only when every queried table and the `pack_meta` kind check out; tiles as read-only `>i2` memmaps; a vectorised destination point in `fixgw/geo.py`; the march of section 1.1; `GLDSTAT`; leader-only publishing, shipped so; off by default in the stock config. Tests: a headwind radial shorter and a tailwind radial longer than still air, by the closed-form ratio; a ridge ends a radial at the ridge; an airport behind a ridge is not listed though its arrival height would pass; each row of section 5's table empties the ring and sets its bit; an airports-only pack gives NO AIRPORTS and the plugin stays alive; an ocean tile is height 0 and a tile outside the installed region sets NO TERRAIN; the plugin stopped, the keys go `old` in 3 s; the golden-file conformance test (section 1.2), with its twin in pyEfis. Sim-bench evidence: an engine-off glide in X-Plane, the ring's radial along the flown track against the point where the aircraft reached the arrival height. | GLIDE2; GLIDE-OCEAN for the ocean test (without it, every absent tile is NO TERRAIN) |
| GLIDE4 | S | makerplane-data | Deliver PERF1's numbers: best glide to `aircraft_ini` as `IAS.Vg`, omitted when a probe finds the device's gateway lacks the `Vg` slot (section 3); glide ratio and a new optional arrival-height field (added to PERF1's section, no default) into the `fixgw:` block for the `glide` plugin. The config-pull dry run passes on a profile with and without them, and against a gateway without the slot. Owner AVIONICS-DATA. | PERF1, GLIDE2 |
| GLIDE5 | M | pyEfis | The glide ring map layer and its `MAPGLIDE` toggle, the reason text from `GLDSTAT`, reachable airports marked on the airport layer. It reads keys only. It lands GLD-1 and GLD-2 in the FHA with requirement IDs. Bench screenshots in the PR for Bill's look on the glass. | GLIDE3 |
| GLIDE6 | S | pyEfis | The reachable-airport list (identifier, bearing, distance, arrival height, longest runway), with Direct-To by tap through the existing command channel and short runways dimmed per NRSTRWY1. Reads keys only. Bench screenshots for Bill's look. | GLIDE3 |
| GLIDE7 | S | pyEfis | The best-glide bug on the airspeed tape at `IAS.Vg`, absent when unset. Bench screenshots for Bill's look. | GLIDE2 |

Architecture lines:

- GLIDE2. `Architecture:` adds one `IAS` aux slot, a key block in a new
  database file (one new variable, for `j`; the 36 radials are a literal range)
  and one map toggle under the existing toggle block. It adds no
  bus format. A ring and a list as fixed indexed blocks follow the `TFC<k>`
  precedent. Every row is minted with `no_writer` naming the row that adds its
  writer, as FUELC2 does.
- GLIDE-OCEAN. `Architecture:` adds one installed record to the terrain pack's
  on-device manifest; no new channel.
- GLIDE3. `Architecture:` a stateless gateway plugin that publishes from the
  quorum leader and ships that way. **It is the first run-time reader of
  navdata and terrain in fix-gateway, and its second pack-content reader** after
  MAGVAR2, the cost the architecture audit's section 2.2 counted (ruled
  acceptable, AER-7990). The readers are read-only and narrow (one airports
  query, one tile sampler), read through one shared pack locator, and a
  golden-file fixture holds them to pyEfis's. It reads `LAT`,
  `LONG`, `TRACK`, `TALT`, `DALT`, `MAGVAR`, `WINDSPD`, `WINDDIR` and
  `IAS.Vg`, and writes only `GLD*`.
- GLIDE4. `Architecture:` extends the served config's `aircraft_ini` and
  `fixgw:` channels with no new channel, as ACINI1 and the intercom did.
- GLIDE5. `Architecture:` a map layer reading `GLD*` under section 9's
  governing rule, with no display-side computation of reach. `MAPGLIDE` follows
  the map-layer-toggle block.
- GLIDE6. `Architecture:` reads `GLD*` only and writes nothing new; Direct-To
  reuses the flight-plan command channel.
- GLIDE7. `Architecture:` reads one aux slot, as the tape reads `Vs0` today.

Named follow-ons, not drafted here:

- **GLIDE-ALRT.** The `instrument_verification.md` run of section 7.
- **GLIDE-AP** (CAP-501). Coupling the autopilot to the glide target
  (section 6).
- **GLIDE-WT.** A weight-adjusted best-glide speed, once the bus carries
  weight (FAA-H-8083-3C p. 3-23).
- **GLIDE-CFG.** A pilot-selected configuration in flight (gear down, prop
  stopped) with its own glide ratio, which would turn the ratio into a key
  (section 3).

## 11. Decisions for Bill

**Ruled 2026-12-14 (AER-7991): all four as recommended below.**

- **D1: where reach is computed.** I recommend a fix-gateway `glide` plugin
  reading the airport and terrain packs. That follows the rule that engines
  publish state, keeps the function alive when one display dies, and serves the
  future alert and autopilot rows from the bus. The cost is the gateway's
  first navdata reader. Architecture accepted that reader (AER-7990), so the
  fallback, a pyEfis engine module on one configured head, is not needed.
- **D2: the `IAS.Vg` aux slot.** I recommend adding it. Best glide is a speed
  on the tape like `Vy`, and the V-speed delivery path already exists.
- **D3: the arrival height.** One builder-set number serves both the ring and
  the list. Garmin uses 1,000 ft above the ground [G1], and the AFH's power-off
  approach aims at pattern altitude over the field. I propose no default: the
  ring stays off (NO PERF) until the builder sets it. Whether to ship a default,
  and what it is, is your call.
- **D4: no air data, no ring.** I recommend that an install with no wind source
  shows no ring rather than a labelled still-air ring, because still air
  overstates reach upwind with nothing on the glass to show it.
- **What D2 costs a device whose gateway is older** is covered: GLIDE4 omits
  `IAS.Vg` until the gateway has the slot (section 3), so its other V-speeds
  still update.
- **The look of the ring, the list and the bug** is yours at each glass row
  (GLIDE5 to GLIDE7). Any alert is yours through GLIDE-ALRT.
