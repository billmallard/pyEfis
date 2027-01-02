# Moving Map — specification

Status: IMPLEMENTED, experimental (spec dated 2026-07-05). The
`moving_map` instrument (`src/pyefis/instruments/map/`, screen type
`moving_map`) is on `dev` with phases A-D of section 10 shipped:
terrain, airports, navaids, roads, rivers and flight-plan layers;
phase E (controls polish) is still open. The rest of this document is
the original design spec and is kept for its rationale. Companion specs:
`svs_rendering.md` (rendering lessons), pyAvMap `docs/MFD-Assessment`
(prior art; see section 2), makerplane-data
`docs/canfix_configurator.md` (provider-model precedent).

## 1. What this is

A top-down **moving map instrument** for pyEfis: a widget placed and
sized like any other through the configurator, showing ownship over
terrain with toggleable information layers — terrain relief, airports
with FAA sectional symbology, navaids/waypoints/airways, and an open
**layer-provider model** so future sources (ADS-B weather/traffic via
Stratux, lightning, airspace, range rings, flight plan) plug in
without touching the core.

It is "much more than an instrument", but architecturally it IS one:
registered in `screenbuilder_factory`, options in the editor schema,
a twin preview in the configurator, FIX-database position/track
driving it. Everything we learned shipping the SVS applies.

## 2. Relationship to pyAvMap (decided direction)

pyAvMap is the dormant PyQt5 raster moving map. The MFD assessment
verdict was "scoped yes — port to PyQt6 + screenbuilder instrument".
This spec **supersedes the port**: we build a new, vector-first
pyEfis-native widget that reuses pyEfis's own data backends (the SVS
collectors' sqlite/HGT stack) rather than pyAvMap's chart-raster
pipeline. Rationale: the data, caching, and perf lessons already live
in this repo; a raster **sectional-chart layer** remains attractive
later and slots in as one more provider (section 6), which is where
pyAvMap's tile logic can be mined if wanted.

## 3. Widget architecture

- **Class**: `pyefis/instruments/map/__init__.py`, `MovingMap(QWidget)`
  (plain QWidget + QPainter; no QGraphicsScene — the map repaints as a
  whole on pan/zoom, and layer pixmap caching does the heavy lifting;
  no GL requirement, so it renders offscreen for CI/screenshots and
  runs on GL-less panels).
- **FIX inputs**: LAT/LONG (position), TRACK (orientation: the layers
  project true lat/lon about true north, so track-up turns by true track
  and the ownship arrow points along it; TRACKM only on a gateway without
  TRACK), TRACKM (the ND TRK box; the ND rose is labelled magnetic by
  MAGVAR), GS
  (ground speed for the track vector), TALT (GPS/EKF MSL height:
  caution mode's terrain-relative coloring, later TAWS layer; never the
  baro-corrected ALT, MAPALT1). Standard fail/old/bad handling: stale position
  greys the ownship + annunciates; the map does NOT freeze silently.
  "Stale" is any of old, bad or fail (`_stale`, INS5): `LAT`/`LONG`
  grey the ownship and add `NO POS` to the chip; `TRACKM`, or `TRACK`
  where the gateway has it, greys the TRK box and the ownship (it points
  along the track); `GS` greys the TRK box alone, as the HSI drops its
  track diamond on it (the track comes from the same GPS fix; NDTRK1,
  #715), and a gateway without `GS` greys nothing; `TALT`, or a gateway
  without it, drops caution
  mode's bands to relief and adds `TERR UNAVAIL` to the chip.
- **Projection**: local azimuthal-equidistant about the screen
  center — x = (lon-lon0)·M·cos(lat0), y = (lat-lat0)·M, the same
  small-area flat-earth math the SVS uses (`M_PER_DEG_LAT`, shared
  helper). Error is negligible below ~250 NM range. One
  `MapTransform` object (center, range_nm, rotation, widget size)
  owns ALL world->screen math; every layer receives it. No layer does
  its own projection arithmetic (the `_project_point` lesson).
- **Orientation modes**: `north_up` and `track_up` (option +
  runtime-togglable). Track-up rotates the transform, not the layers.
  Below 5 kt `GS` the track is noise, so `TRACK` and `TRACKM` latch: the
  rotation, the TRK box and the ownship arrow hold the last track from
  above 5 kt and follow again above it (MAPTRK1, #700; Garmin GTN 725/750
  Pilot's Guide 190-01007-03 Rev. Q, p. 9-2). A `GS` that is missing,
  old, bad or failed latches nothing.
- **Range**: `range_nm` option (default 10), stepped through a
  configurable ladder (2/5/10/20/40/80/160) by HMI actions.
- **Ownship**: fixed at a configurable screen anchor
  (`ownship_position`, percent up from bottom, default 50; 30 gives
  the classic look-ahead offset). Aircraft symbol reuses the AI's
  `aircraft_symbol`/`symbol_color`/`symbol_scale` style vocabulary,
  drawn top-down.

## 4. Layer-provider model (the core design)

```python
class MapLayer:                    # pyefis/instruments/map/layers/base.py
    id: str                        # "terrain", "airports", ...
    label: str                     # button/menu text
    z: int                         # paint order (terrain lowest)
    default_on: bool
    def configure(self, config): ...        # per-layer options dict
    def collect(self, view):  ...           # ASYNC: gather/derive data for
                                            # the view window (worker thread)
    def paint(self, painter, xform): ...    # SYNC: draw cached results
    def on_toggle(self, on): ...            # free/acquire resources
    def hit(self, xform, x, y, tol_px): ... # FP10: [(dist_px, Waypoint)]
                                            # painted within tol_px; default []
```

- **Registry**: `LAYER_REGISTRY` dict + entry-point-style registration
  so out-of-tree layers can be added (the engine/airport provider
  precedent). The widget instantiates layers named in its config,
  ordered by `z`.
- **Threading contract (SVS issue #74 lessons, non-negotiable)**:
  `collect()` runs on worker threads serialised by ONE shared
  collect slot; results are immutable snapshots swapped in for
  `paint()`. Per-feature work in collect() must be vectorised numpy /
  sqlite — no Python per-element loops on the GIL during cruise.
  `paint()` only blits pixmaps and draws pre-transformed primitives.
- **Caching**: each layer caches keyed on (tile/window, range bucket,
  data edition). Terrain caches rendered QImages per tile+zoom;
  vector layers cache query results per window and re-project each
  frame (cheap) or cache pixmaps when static in world space.
- **Real-time toggles**: HMI actions (see 7) flip `layer.enabled` and
  repaint; toggling never reloads data that is still cached.

## 5. v1 layers (Bill's list)

### 5.1 Terrain (z=0, default on)
- Source: the GLO-30/SRTM HGT tree already on the Pi
  (`/data/makerplane-data/terrain/tiles`) through the existing
  `TileCache` — same tiles as the SVS, zero new data.
- Render: hypsometric relief — numpy hillshade (NW light) + the
  sectional-style elevation palette, downsampled per zoom via the
  Track-1c mip pyramid (`TileCache.get_mip` — already built and
  cached; the map is its second consumer). Rendered per-tile to
  QImage on the worker, LRU-cached; repaint = blit + rotate.
- Option `terrain_mode`: `relief` (absolute hypsometric) or
  `caution`: the relief with the SVS hazard bands over it, by one rule
  shared with the SVS (`ai/terrain_shading.py`, SVSSHADE2): magenta
  above ownship, red under `clearance_yellow_ft` (500 ft), amber under
  `clearance_green_ft` (1,000 ft), colours from `terrain_palette`, and
  the airport-proximity collapse (within 5 NM, terrain below field
  elevation + 400 ft gets no band). Clearance is measured from `TALT`,
  the GPS/EKF MSL height, never from indicated `ALT`, which moves with
  the baro setting (MAPALT1, AER-6591; Bill's ruling, the same as the
  SVS's SVSALT1). A `TALT` that is missing, old, bad or failed makes
  caution mode unavailable: the relief is drawn without bands and the
  status chip reads `TERR UNAVAIL`. There is no `ALT` fallback.

### 5.2 Airports (z=30, default on)
- Source: NASR `airports.sqlite` via the existing airport_db
  (multi-provider merge included — Canada shows up for free).
- **FAA sectional symbology** (Aeronautical Chart Users' Guide):
  - towered = blue, non-towered = magenta (tower data: NASR TWR file
    — add to the airports pack build; until then all magenta like a
    chart without tower info, annunciated in docs);
  - hard-surface runways 1500-8069 ft: circle with runway-orientation
    tick(s) inside, drawn from the real runway geometry we already
    carry; >8069 ft: runway outline symbol (no circle); unpaved:
    plain circle; seaplane/heli: reserved symbols later.
  - **True-size runways (RWY1, AER-4631):** per airport, once the
    longest surveyed runway (threshold to threshold) is longer on
    screen than that airport's symbol is wide (the ring, or the bare
    >8069 ft strips), the symbol is replaced by every runway at true
    size and position: one polygon per runway from the `runway_ends`
    threshold pair, offset by half the published width (2 px minimum).
    Hard surfaces (ASPH/CONC/PEM, the paved-only rule) fill white;
    turf/gravel/dirt draw hollow; water draws a dashed outline. Edges
    keep the airport colour. Runway numbers sit just short of each
    threshold, upright to a pilot landing on that end, once the runway
    is five font heights long; a number that would overprint the ident
    or another number (close parallels) is skipped. Displaced
    thresholds draw as a bar across the runway when it is wide enough.
    The ident moves to just below the runways. An airport with no
    surveyed runway end keeps its symbol. Runways only: taxiways and
    ramps are CAP-207.
  - services (fuel) tick marks around the circle: data-gated, later.
  - Labels: ident, declutter by zoom (full name off; ident-only
    under 40 NM; above 80 NM only airports with a hard runway of at
    least 5,000 ft, as symbols without idents, out to 250 NM; nothing
    beyond that except selected). All four are screen options,
    `airports_ident_max_nm`, `airports_max_nm`, `airports_far_max_nm` and
    `airports_far_min_rwy_ft` (5.11; the far band is DCLTR7).
- Decluttering is per-zoom and deterministic (grid-bucket keep-top-N
  by runway length) so the picture is stable frame to frame.

### 5.3 Navaids / waypoints / airways (z=40/45, default: navaids on,
airways off)
- **New data**: NASR NAV (VOR/NDB/DME), FIX (named fixes), AWY
  (victor/T-route segments) files -> a new `navdata` pack member
  (`navaids.sqlite`: navaids, fixes, airway segments with from/to
  fix geometry). Built in makerplane-data by the proven cyclical
  pipeline (28-day AIRAC, staged-next included). This is the one new
  data workstream v1 needs; it is already on the makerplane-data
  roadmap ("navaids/fixes = quick win").
- Symbols: sectional-standard — VOR compass rose hexagon, VORTAC /
  VOR-DME variants, NDB stippled disc, fixes as open triangles;
  airways as light blue lines with ident boxes at midpoints.
- CIFP remains GPL-deferred; NASR covers all three feature classes
  for US. (Procedure geometry = future layer, not v1.)
- Airways source (BRF26, pyEfis #807): with `procedures_db_path` set
  to a usable procedures pack, the airways layer draws the CIFP
  `airway_legs` consecutive-leg pairs (`AirwayGraph.segments()`), the
  same rows routing expands, read once into arrays on the first
  collect (the pack has no spatial index) and cut to segments whose
  bounding box meets the query box. Otherwise it draws NASR
  `awy_segments` as before. NASR's segments skip some airway points
  (no point at the Wichita VORTAC, ICT, so V77 draws TEROY to FLOSS
  straight past it; LAX is missing from the start of V210), which
  CIFP restores. The published `procedures-conus` pack has no Alaska,
  Hawaii or oceanic airways.

### 5.4 Flight plan (z=45, default on, FP6, billmallard/pyEfis#184)

- **No database, no worker** — pure `paint()` like `RangeRingsLayer`
  (5.5): the whole route block, active-leg state and direct-to point
  already live on the FIX bus via the FP4 `flightplan.fixbridge.FixBridge`
  read-back (`read_route`/`read_engine`/`read_direct_to`). With no FP1
  keys published, the layer paints nothing and never raises (the
  construct-never-raises convention, `CLAUDE.md`).
- Legs between consecutive route slots: past (before the active leg)
  gray `#808080` 2 px, the active leg magenta `#ff00ff` 3 px drawn from
  `FPLFRLAT/LON` (the direct-to activation point when it differs from
  the previous slot) to the TO waypoint (`WPLAT/WPLON`), next/future
  legs white 2 px. Off-route direct-to (`FPLSTATE`=DIRECT,
  `FPLACTLEG`=0) draws every plan leg gray plus a separate magenta line
  from the activation point to `DTO*`. Great-circle legs are drawn as
  straight screen segments — no subdivision: at a leg near the edge of
  the 160 NM range the chord-vs-geodesic pixel error stays under 0.5 px
  through an 80 NM leg and only crosses 1 px past ~110 NM (verified
  numerically against `MapTransform.to_screen`).
- Waypoint symbols reuse the 5.2/5.3 glyph vocabulary (circle/hexagon/
  stippled-disc/triangle) colored by route status rather than navdata
  source; the current TO waypoint (or the DTO point, off-route) is
  ringed magenta. Ident labels take the role (`FAF`/`MAP`/`IAF`/`MAHP`)
  as a suffix when set. One symbol and one label per place (G59,
  pyEfis #375, Bill 2026-11-07): where the airport, navaid or fix layer
  already drew the waypoint this frame (same ident, within 60 m), that
  layer keeps its symbol and label and the route adds only the TO ring
  and the role suffix, on its own line under the ident. User and lat/lon
  points, and any waypoint no database layer is showing (layer off,
  outside its range gate, decluttered), draw in full. While suspended at the MAP with LNAV armed
  (`FPLSTATE`=SUSP, `FPLAPR`=LNAV), a dashed magenta line extends the
  final course past the MAP so the pilot still sees where it leads —
  the exact length is a look call, not a navigation guarantee.
- Route segments (RS4, pyEfis #307): each airway segment in the `FPLS*`
  table is labelled with its ident, bold, along its first leg on the
  airway (entry fix to the next fix, not the direct leg into the entry
  fix), rotated to the leg and kept upright, in that leg's status colour.
  It is skipped when the leg is too short on screen to hold it. The legs
  still ahead in the active segment (`FPLACTSEG`, by the engine's rule
  that a leg belongs to its TO slot's segment) draw 3 px in their own
  colour. `FPLACTSEG` 0 or absent, or a table row that disagrees with the
  slots' `FPLfSGI`, changes nothing. The fixes and legs are unchanged.
- Procedure legs (PA8, pyEfis #239): each leg draws as the path the
  engine flies, from `FPLfPT` and its leg fields
  (`pyefis.flightplan.leg_paths`): `RF`/`AF` as a real arc around
  `FPLfCTRLAT`/`CTRLON`; a `DF` with a coded turn (`FPLfTURN`) as a turn
  in that direction from the previous leg's course, then direct (never
  the short way when the data says otherwise, so the map and the needle
  agree); `CF`/`CA` along the coded course; holds as the racetrack at the
  fix (coded inbound course, turn direction and leg length); `PI` as the
  45/180 shape out to the engine's outbound point. Turn and racetrack
  radii are a standard-rate turn at 120 kt, a chart-like constant rather
  than live groundspeed. The missed approach segment (segment kind
  `missed`) is dashed and vector legs (`VA`/`VM`/`VI`/`FM`) are a dotted
  3 NM "to be vectored" stub; a `CA`/vector point gets no waypoint symbol.
  A `VI` in the missed segment followed by a `CF` is the heading the engine
  flies to join that course (MISSHDG2, billmallard/pyEfis#1219): drawn
  dash-dot, which says it is approximate, from where the leg before it ends
  to where the heading meets the course in still air, and the `CF` is drawn
  from there. The wind moves the real join; the engine turns where the
  track meets the course. Where still air meets it past the fix, or never,
  it stays the stub, and once the engine says the active heading will not
  meet its course (`FPLPHASE` `VECTORS`) it is the stub again.
  Altitude constraints of procedure legs (`FPLfALT`, not an airway's MEA)
  label the fix under its ident in chart notation: a bar under the number
  for at-or-above, over it for at-or-below, both for "at", a window as
  ceiling over floor. The geometry is built in `collect()` (on the GUI
  thread, between frames, only when `FPLSEQ`, `FPLLDSEQ` or `MAGVAR`
  changes) as lon/lat polylines and painted through one affine transform
  taken from `MapTransform`, so a frame does no per-vertex work.
- Hold entry (HOLDENT2, AER-6016): the hold on fix-gateway's
  `FPLHOLDSLOT` carries the entry on `FPLHOLDENT`, drawn with its
  racetrack in the hold leg's colour (`leg_paths.hold_entry_pattern`):
  a parallel flies one minute along the outbound course from the fix and
  turns back over the holding side to the fix; a teardrop flies one minute
  30 deg off the outbound course toward the holding side and turns in the
  hold's direction to the fix; a direct entry draws nothing extra. The
  entry leg is the engine's own (its ENTRY phase, checked against
  `_hold_geometry` in the tests); the turn back is a standard-rate turn
  at 120 kt, since the engine steers the inbound course there and leaves
  the turn to the pilot. Dashed while `FPLHOLDCOMMIT` is false (a
  prediction), solid once it is true. The entry's name sits above the
  fix symbol (`PARALLEL`/`TEARDROP`/`DIRECT`, `PAR`/`TDP`/`DIR` when the
  word is wider than 18% of the map), with the waypoint labels. Built in
  `collect()` when the three keys or the route change. The layer never
  picks an entry: no key, an empty one, slot 0 or a slot that is not a
  hold draws the racetrack alone. Line style and label are proposed
  defaults awaiting Bill's look.
- A rejected route draws nothing (procedures brief guardrail 1). After a
  rejected commit the slots still hold the refused route; fix-gateway's
  `FPLLDSEQ` is the `FPLSEQ` of the route the engine actually loaded. When
  the two differ, no leg, fix or label of the slots is drawn -- only the
  active leg, from the engine's `FPLFRLAT`/`LON` -> `WPLAT`/`LON`. A
  gateway without `FPLLDSEQ` draws the slots as before.
- Declutter: labels (waypoint and airway) off above 80 NM (symbols stay), nothing draws
  above 160 NM except the legs.
- Prop `layer_flight_plan` (default on); the `LiveBind` runtime toggle
  rides #96 when it lands (layer toggles are GUI-thread-only today).

### 5.5 Range rings (z=20, default on)

Concentric half/full-range rings with distance labels — the
provider-model proof (section 4): trivial by design, ships v1.

### 5.6 Map style: nav-data-only (`map_style: nav_only`, G12, billmallard/pyEfis#135)

`map_style` selects a presentation, not a layer. `standard` (the
default) is the terrain map above, and renders byte-identical to the
map before this option existed. `nav_only` is a nav-data map on a plain
background, the substrate for the Navigation Display mode (#134):

- **Terrain relief off**, whatever `layer_terrain` and `terrain_mode`
  say. Those two keep their meaning under `standard`.
- **Water stays, on its own switch.** `layer_water` (default on) draws
  lakes and coastline as a flat fill. It uses the same sources as the
  relief render (tile void and sea level, the pack's `.wmask`, the
  water-pack polygons under `water_polygon_max_nm`) with land left
  transparent, so the coastline matches the terrain map exactly. With
  no terrain pack configured, the water-pack polygons alone draw. Under
  `nav_only` the terrain layer IS this water renderer, so
  `set_layer("terrain")` toggles water.
- **Every other layer keeps its own `layer_<id>` switch.** Rivers and
  roads are geographic reference, not relief, so the preset leaves them
  to their keys.
- **Palette.** The background is black, the panel's own darkest state:
  sunlight reflection sets the floor either way, and black gives every
  symbol the full luminance range. Each retained layer was recoloured
  where it under- or over-contrasted against black. Symbols are at
  least 3:1 against both the background and the water fill, labels at
  least 4.5:1. Range rings and roads are recessive reference lines, at
  least 3:1 against the background only. `road_color` and `river_color`
  swap to the style's default only when left at the standard default;
  an explicit colour still wins. Both tables live in
  `instruments/map/layers/__init__.py`. Airspace (5.14) added its keys
  to both. The computed ratios are a bound; the
  device check is the glass.
- **On a key (MAPCTL2, #755).** `map_style_key` (default empty) binds the
  style to a FIX key holding its index in `map_layers.MAP_STYLES`, normally
  `MAPSTYLE` (0 standard, 1 nav only, 2 VFR, 5.15; fix-gateway MAPCTL1,
  persisted). A
  write sets `map_style` on the FIX thread, a plain attribute; the style
  is part of the frame clock's pose, and the next paint restyles the built
  layers (`MapLayer.restyle`: the terrain layer's relief or flat water,
  the road and river colours) with no screen reload. The terrain layer
  then follows `layer_water` under nav only and `layer_terrain` under
  standard, as at build. The STYLE button (5.13) cycles the key. Startup as
  for the layer keys (5.12).

### 5.7 Navigation Display mode (`nd_mode`, G11a/G11b, billmallard/pyEfis#134)

`nd_mode` selects the transport-category ND idiom, built to the spec on
#134 (issuecomment-5552767516) as amended by Bill's G11 rulings
(2026-11-07). `off` (the default) is the map above, pixel-identical to
the map before this option existed. `expanded` is EXPANDED MAP; `ctr`
is CTR MAP (G11b, below). The configurator twin is G11b's makerplane-data
half; until it lands the configurator draws the plain map for an ND
screen.

- **Geometry.** Track-up whatever `orientation` says (the setting is
  kept for when the ND is switched off), unless `orientation_key` is bound
  and says north up (MAPORIENT2, MAP-CTL-005). Ownship at `h * 0.82`, the HSI
  arc's `own_y`, overriding `ownship_position`. The selected range ends
  on a compass arc centred on ownship (`MapTransform.range_px`), not at
  the top edge, so a feature on the arc is exactly `range_nm` away. On a
  landscape panel the arc reaches up to the TRK box at the top and spans
  the HSI's +/-60 deg. On a tall or narrow panel that radius would leave
  a sliver of arc running through the top corner blocks, so the radius
  shrinks until the arc spans +/-40 deg, and its ends always stay clear
  of the deviation scale. 5 deg ticks, numerals every 30 deg in tens. A
  TRK box (`TRACKM`, MAG) sits over the arc apex with the lubber
  triangle under it.
- **Selected-heading bug** (NDHB1, billmallard/pyEfis#711). A notched
  bug outside the arc or rose at `HEADBUG`, measured from the magnetic
  bearing at the top of the rose (so `HEADBUG` minus the magnetic track,
  track up). On the EXPANDED arc it is drawn only while it lies inside
  the arc's sector, as the HSI's arc view drew it before HSIO1 removed
  that view; the CTR rose always has it. Quality as the HSI's bug
  (HSI-FAIL-001, INS5): cyan (the HSI's `heading_bug_color` default),
  grey on `old` or `bad`, removed on `fail`, on a NaN or inf value, or
  with no `HEADBUG` key. Pinned in `tests/instruments/test_map_nd.py`
  (`test_heading_bug_*`).
- **Data blocks**, only fields the 737 material lists and the bus
  carries. Top left: `GS`, `TAS`, wind `WINDDIR`/`WINDSPD` and a wind
  arrow, below the range chip. Top right: the active waypoint per the
  engine rules posted on #134 (FP7): `WPNAME` magenta, ETA = now (UTC) +
  `WPETE` as `HHMM.Mz`, `WPDIS`; drawn only while `FPLSTATE` != 0,
  blank on `VECTORS`, red `XXX` on `fail`, grey on `bad`/`old`. Bottom
  left: the enabled map options (ARPT / WPT / STA), cyan. Not drawn,
  for want of a source: VOR1/VOR2 frequency and DME, the FMC source,
  RNP/ANP, WXR.
- **Vertical deviation scale**, screen-fixed at the right edge, centred
  vertically: a white fixed scale (ticks at +/-0.5 and +/-1 of full
  scale) and a magenta diamond at `GSI` (normalised +/-1, pegged
  beyond), up for positive `GSI` like the HSI's needle. Gated exactly as
  the HSI gates its glideslope: hidden at `GSV` < 0.5, shown on `GSI`'s
  own quality when `GSV` is absent, and whenever the scale is up and
  `GSI` is `old`/`bad`/`fail`, the pointer hidden and the red GS flag
  shown (the pointer never goes without the flag, pyEfis #489). No
  digital readout and no RNP band:
  the 737's are in feet and `GSI` is not.
- **CTR MAP** (`ctr`, G11b). The same symbol set framed as a closed
  compass rose with ownship at the panel centre, per the spec's section
  5 ("a closed compass rose instead of an arc, no other confirmed
  differences"). The rose is at the selected range, like the arc. Its
  radius is the largest that keeps the TRK box over its top inside the
  panel, its bottom one text height above the bottom edge and its sides
  inside the arc's reach (clear of the deviation scale). Data blocks,
  TRK box and deviation scale are EXPANDED's, unchanged.
- **No lateral deviation scale** (ruling 1: neither the 737 nor Garmin
  AXIS draws one on the map). **737 colours on the new elements only**
  (ruling 2): layers and ownship keep their palette.
- **Mode key.** `nd_mode_key` names a FIX key that switches the mode at
  runtime (0 = off, 1 = expanded, 2 = ctr), the `orientation_key` precedent: the
  config default seeds the key, then the key drives the mode, and the
  widget never writes it again. fix-gateway defines it as `MAPNDMODE`
  (a `custom.yaml` stand-in beside `MAPORIENT`, max = the mode count);
  the widget does not mint it. `map-controls-test.yaml` binds it to an
  ND button.

### 5.8 Traffic (z=50, default on, P3b, billmallard/pyEfis#53)

ADS-B traffic from the FIX `TFCk*` block that fix-gateway's traffic writer
fills from GDL90 (`layers/traffic.py`). The contract is
`docs/fix_dynamic_list_spec.md` section 5; nothing here adds to it.

- Reads a slot only on its `TFCkTGT` write, keys state by the `TGT`
  identity, and discovers the block size from the bus (`TFC1TGT`, `TFC2TGT`,
  ... until a key is missing). No block on the bus: the layer is inert.
- Symbol: an arrowhead along the target's track (true; a magnetic heading is
  converted with `MAGVAR`), a diamond when the track is unknown (`TTYP = 0`,
  or a magnetic heading with no `MAGVAR`).
- Style (GDL90 G§3.5.1.1, G§3.5.1.6): normal = filled white; traffic alert
  (`TFCkALRT = 1`) = yellow, flashing filled/open at 1 Hz, drawn on top;
  degraded (NIC or NACp 4 or lower) = open outline; stale (`TFCkTGT` `old`)
  = grey dashed outline, dropped by the display 12 s after it went stale if
  the writer never evicts it; `TFCkTGT` `fail` = not drawn.
- Data tag: relative altitude `TFCkALT - PALT` in hundreds of feet (`+05`
  above the symbol, `-12` below), `--` when `TFCkALT` is `bad` or `PALT` is
  absent / `old` / `bad` / `fail`. A trend arrow at +-500 fpm; none when
  `TFCkVS` is `bad`.
- `TFC FAIL` chip, bottom left (beside the LAYERS key when the map draws
  one, drawn over every layer), when `TFCCOUNT` is `fail` (receiver failed)
  or `old` (writer stopped) after it has been seen live. Never live since
  pyEfis started = no receiver fitted, no chip (the gateway's default
  database carries the block either way); a receiver that never comes up
  at all is therefore silent.
- Internet traffic (TFCNET3, billmallard/pyEfis#966): while `TFCSRC` is 2
  (fix-gateway's `tfcnet` plugin writes the block) a legend box at the
  bottom right, stacked above the METAR and RADAR legends (`legend_floor`)
  and in their style, says `TFC (NET)`; once the source has failed it adds
  `NO NET TFC` above that line, in the radar's alert colour, in place of
  the `TFC FAIL` chip (Bill, 2026-12-23: "more like the RADAR and METAR
  label boxes in the bottom right corner of the map"). The tag comes from
  `pyefis.weather_client.SOURCE_TAGS`, as `METAR (NET)` and `RADAR (NET)`
  do. `TFCSRC` absent (an older gateway), 0 or 1 = no legend. With traffic
  off the box shows only a failure (MAP-DCL-007). The status chip never
  names the source. Internet targets are drawn exactly as a receiver's:
  nothing is hidden or limited
  (`tests/instruments/test_traffic_source_label.py`).
- No geometric ownship filter (Bill's F6 ruling): a target on top of ownship
  is drawn.
- Not yet: absolute-altitude mode, air/ground and emitter-category symbols,
  the audible alert, `TFCDROP` display, call-sign labels, hit-test.
- Prop `layer_traffic` (default on).
- The pilot's toggle (MAPCTL3, billmallard/pyEfis#756): traffic is a
  pilot-toggle layer (5.12), bound to `MAPTRAFFIC` through `layer_keys`
  and toggled by the TRAFFIC button (5.13), and it stays
  `declutter_essential`: only the toggle turns it off, never a level
  (MAP-DCL-001). While it is off the status chip says `TFC OFF`
  (MAP-DCL-006), and `paint_off` still draws every alerted target, flashing
  as with the layer on, and the `TFC FAIL` chip, since a failed source can
  raise no alert (MAP-DCL-007). The flash timer runs while an alert is up,
  on or off.

### 5.9 FIS-B NEXRAD radar (`nexrad`, WXD4, #656)

The radar mosaic from the gateway's `@xnexrad` box request (fix-gateway WXD3), drawn
between the roads (z 10) and the range rings (z 20) as a north-up window image on a worker,
blitted by `paint()` like the roads layer. Green, yellow, red and magenta from 20 dBZ; a
legend at the bottom right names the dBZ bands and the oldest drawn block's time, and says
echoes may be older than shown. Old blocks are never drawn; the gateway owns the age. While
it is on, ownship carries a dark ring outside its arrow so it stands out on the radar. The
full requirement set, WX-RADAR-001 to -014, is in [`weather_radar_spec.md`](weather_radar_spec.md).

**The source label (WXNET2, #735).** The gateway names the source of every weather reply
(fix-gateway WXNET1): FIS-B from a `stratux` plugin, or the internet from its `wx_online`
plugin, one per installation. FIS-B is not labelled, so the legend reads as it always did.
Any other source is named on the legend's RADAR line, `RADAR (NET) DDHHMMZ` for the
internet, so the pilot can tell an internet picture from an uplinked one; it is labelled,
never locked out (WX-RADAR-014). Its lost banner is its own, `NO NET WX: last fetch
DDHHMMZ`, never `NO FIS-B`. A source the display does not know is shown as sent.

- Props `layer_nexrad` (default **off**), `nexrad_control` (the pilot's RADAR toggle on
  the map, default off), `nexrad_refresh_s` (default 15).
- `nexrad_key` (default empty) binds the layer to a bool FIX key, normally `MAPRADAR`
  (fix-gateway MAPCTL1, persisted; MAPCTL2, #755). A write turns the layer on or off
  through its `on_toggle` on the FIX thread, which wakes its worker, so the first reply is
  asked for at once. The RADAR key on the map writes the same key through `set_layer`, so
  the glass, the RADAR button (5.13) and a control head agree. Unbound, the radar stays
  local to the map. No database: it needs a fix-gateway with `@xnexrad` and a `stratux`
  plugin with `fisb: true`, and says so in the legend when either is missing.
- `MapLayer.paint_overlay(p, x, targets)`, new with this layer, draws screen-space parts
  over every layer on each frame whether or not the layer is enabled (the legend, the
  toggle key) and registers tap targets.

### 5.9a METAR flight category on airports (`flight_category`, WXD6, #657)

The gateway's station list (`@xstations`, fix-gateway WXD5): every station with a current
METAR and the flight category the gateway computed from it per AIM 7-1-7 a. The reply has no
position, so the layer (z 31, one above the airports) puts a dot on the upper-right edge of
each airport symbol the airports layer drew this frame, matched by ident: VFR green, MVFR
blue, IFR red, LIFR magenta, each inside a dark ring. No current METAR, or a category the
gateway could not decide, is no dot, never VFR. A legend at the bottom right, above the radar
legend when the radar is on, names the colours. A source other than FIS-B is named once on
the legend's key, `METAR (NET)`, never on each dot (WX-CAT-011). The full requirement set,
WX-CAT-001 to -011,
is in [`weather_category_spec.md`](weather_category_spec.md).

- Props `layer_flight_category` (default **off**), `flight_category_refresh_s` (default 30).
- `flight_category_key` (default empty) binds the layer to a bool FIX key, normally
  `MAPMETAR` (fix-gateway MAPCTL1, persisted; MAPCTL2, #755), applied through `on_toggle`
  as the radar's is. The METAR button (5.13) toggles it; the map has no toggle of its own.
- `layers.mark_airport(x, ident, anchor, r)` is how the airports layer records each symbol
  it draws on the frame's transform (`x.drawn_airports`); `x.legend_floor` is the top of the
  lowest bottom-right legend drawn so far this frame, reset by `paintEvent`.

### 5.10 Declutter (DCLTR1, CAP-217, billmallard/pyEfis#684)

Four levels below the configured map (1 to 4) thin the picture without
touching any layer's own switch or range gates. Each layer class declares
`declutter_level`, the lowest level that hides it (0 = never hidden); the
table is cumulative. Airways and fixes are separate steps, airways first
(DCLTR3, Bill 2026-12-03).

| Level | Hides | Layers |
|---|---|---|
| 0 | nothing: the map as configured | -- |
| 1 | land data | `roads`, `rivers`, `charts` (5.15) |
| 2 | + airways | `airways` |
| 3 | + fixes | `fixes` |
| 4 | + everything but the route and threats | `navaids`, `airports`, `flight_category` (the dots go with their airports), `airspace` (5.14), `glide` (5.16, with the airports it marks) |
| never | -- | `flight_plan`, `traffic`, `terrain` (relief, water, caution), `nexrad`, `range_rings` |

Never hidden by a level is not never off. The pilot may turn traffic off
with its own toggle (MAPCTL3, 5.8 and 5.12; Bill, 2026-12-05: pilots expect
it, and ForeFlight and Garmin both offer it). The route and terrain have no
toggle.

- `declutter` (0-4, default 0) is the level; a value outside 0-4 is clamped.
  `declutter_key` optionally binds it to a FIX key (`enum`), the
  `nd_mode_key` precedent: the binding sets a plain attribute on the FIX
  thread and the frame clock repaints. The key is `MAPDCLTR` (int 0-4,
  persisted by fix-gateway, DCLTR2; max 4 from billmallard/fix-gateway#375).
  The binding declares the key's initial, 0 (BRF3, billmallard/pyEfis#784):
  a key at 0 is seeded from the screen's `declutter`, and a key holding any
  other level (a restore, or another head) wins and the map adopts it
  (`tests/instruments/test_map_declutter.py::test_brf3_a_restored_level_beats_the_screen_default`).
  Known wrong case, as for the layer keys: a restored 0, on a screen whose
  `declutter` is not 0, is overwritten by the screen.
- The glass control (DCLTR3, billmallard/pyEfis#690):
  `buttons/map-declutter.yaml` (`TSBTN{id}50`) runs `change value wrap:
  MAPDCLTR, 1, 5`, 0 to 4 and back to 0; the span is explicit, so the
  cycle does not follow a later max (before BRF38 the default span, max -
  min = 4, would never have reached 4). The stock data
  binding runs the same command on that key on every screen, so the Tessera
  map page's DECLUTTER key, which pulses `TSBTN150`, steps it too. On a
  fix-gateway without slot 50 the binding is skipped. `MAP_CTL_TEST`
  (`screens/map-controls-test.yaml`), the shipped screen whose map follows
  `MAPRANGE`, sets `declutter_key: MAPDCLTR` and places the button.
- The status chip ends with `DCLTR -n` while the level is not 0 (MAP-DCL-003).
  It goes after `NO POS`, `TERR UNAVAIL` and `TFC OFF` (MAP-DCL-006), so a
  chip clipped by a narrow map loses the readback before a caution or the
  traffic state.
- `declutter_levels` (`roads:2,airports:2`, or a YAML mapping) moves a
  layer in the table for one screen.
- `MovingMap.layer_visible(layer)` is the one rule: the layer is on AND the
  level does not hide it. `_paint_layers`, the settle check and
  `hit_test` use it, so a hidden layer is neither drawn, waited on, nor
  tappable; its render cache is kept. The ND option list follows it too.
- `declutter_step(n)` is the HMI hook: step by *n*, wrapping 0-4.
- `nexrad` (5.9) is weather, a threat, so it is never hidden, as the G3X
  keeps NEXRAD at every level (CAP-217 section 3). Its legend and RADAR key
  (`paint_overlay`) are not layer paint and are untouched by declutter.

| ID | Requirement | Verified by |
|---|---|---|
| **MAP-DCL-001** | The route (`flight_plan`), `traffic` and `terrain` (relief, water and the terrain caution) are never hidden by declutter, at any level, and a `declutter_levels` override cannot move them (`declutter_essential`). The pilot may turn traffic off with its own toggle (MAPCTL3); the route and terrain have none. | `tests/instruments/test_map_declutter.py::test_map_dcl_001_route_traffic_terrain_never_hidden`, `tests/instruments/test_map_traffic_toggle.py::test_declutter_still_never_hides_traffic`, `::test_a_maptraffic_write_turns_traffic_off_and_on`, `::test_a_tap_on_the_traffic_toggle_publishes_maptraffic`, `tests/instruments/test_map_layer_toggles.py::test_panel_offers_the_nine_layers_and_no_route_or_terrain` |
| **MAP-DCL-002** | Declutter never enables a layer: a layer that is off stays off at every level, and declutter never writes `layer.enabled`. | `tests/instruments/test_map_declutter.py::test_map_dcl_002_declutter_never_enables_a_layer` |
| **MAP-DCL-003** | While the declutter level is not 0, the status chip shows `DCLTR -n` (n the level), whether the level came from the screen, the glass button or another head on the key; at level 0 it shows nothing. | `tests/instruments/test_map_declutter.py::test_map_dcl_003_a_nonzero_level_is_on_the_chip`, `::test_map_dcl_003_chip_follows_the_key` |
| **MAP-DCL-006** | While traffic is off, the status chip shows `TFC OFF`, whether it was turned off by the layer panel, the TRAFFIC button, another head or a restore on `MAPTRAFFIC`, or the screen's `layer_traffic`; with traffic on it shows nothing. `TFC OFF` goes before `DCLTR -n`. | `tests/instruments/test_map_traffic_toggle.py::test_map_dcl_006_tfc_off_on_the_chip_while_traffic_is_off`, `::test_map_dcl_006_a_screen_with_traffic_off_says_so`, `::test_map_dcl_006_tfc_off_goes_before_dcltr`, `::test_map_dcl_006_the_chip_is_painted` |
| **MAP-DCL-007** | With traffic off, a target in alert (`TFCkALRT = 1`) is still drawn, as it would be with traffic on and flashing, including an alert raised after traffic was turned off; other targets are not drawn; `TFC FAIL` is still shown. A declutter level never draws a hidden layer this way. | `tests/instruments/test_map_traffic_toggle.py::test_map_dcl_007_an_alerted_target_draws_with_traffic_off`, `::test_map_dcl_007_a_new_alert_draws_with_traffic_off`, `::test_map_dcl_007_the_alert_flashes_with_traffic_off`, `::test_map_dcl_007_off_only_an_alert_keeps_the_flash_running`, `::test_map_dcl_007_tfc_fail_shows_with_traffic_off`, `::test_map_dcl_007_declutter_never_reaches_paint_off` |

### 5.11 Range gates (DCLTR5, CAP-217, billmallard/pyEfis#691)

Each layer stops drawing, or drops its labels, above a range. Every one of
those gates is a `moving_map` option, so a screen and the configurator can
move it; the defaults are the constants the code used before, so a screen
that sets none of them draws exactly as it did. All are numbers in NM,
minimum 0 (0 = that part never draws), compared with the selected range
(`range_nm`). Each layer reads its own in `configure()` through
`layers.range_gate()`.

| Option | Default | Layer | Above it |
|---|---|---|---|
| `airports_max_nm` | 80 | `airports` | only the far band (below) |
| `airports_far_max_nm` | 250 | `airports` | no airport symbols |
| `airports_ident_max_nm` | 40 | `airports` | symbols without idents |
| `navaids_max_nm` | 160 | `navaids` | no navaid symbols |
| `navaids_freq_max_nm` | 40 | `navaids` | idents without frequencies |
| `fixes_max_nm` | 20 | `fixes` | no fixes (at most 400 drawn at any range) |
| `airways_max_nm` | 160 | `airways` | no airway lines |
| `airways_label_max_nm` | 80 | `airways` | lines without idents |
| `flight_plan_max_nm` | 160 | `flight_plan` | legs only, no waypoint symbols |
| `flight_plan_ident_max_nm` | 80 | `flight_plan` | symbols without idents |
| `roads_max_nm` | 80 | `roads` | no roads |
| `rivers_max_nm` | 60 | `rivers` | no rivers |
| `airspace_max_nm` | 160 | `airspace` | no airspace (5.14) |
| `airspace_d_max_nm` | 80 | `airspace` | no Class D |
| `airspace_label_max_nm` | 40 | `airspace` | outlines without floor/ceiling labels |

- `roads_max_nm` and `rivers_max_nm` move only the outer edge of the last
  LOD band (motorways, major rivers); the inner class bands do not move. A
  value inside an inner band hides the layer above it and leaves the bands
  below it as they were.
- The airports grid declutter (two longest-runway fields per cell) and the
  water polygon cutover (`water_polygon_max_nm`) are not range gates
  in this sense and are unchanged.
- The airports far band (DCLTR7, billmallard/pyEfis#694): between
  `airports_max_nm` and `airports_far_max_nm` the layer keeps only
  airports with a hard runway (ASPH/CONC/PEM, the paved-only rule) at
  least `airports_far_min_rwy_ft` long (default 5,000 ft; not a range,
  minimum 0), as symbols without idents, whatever `airports_ident_max_nm`
  says. The grid declutter still applies after that filter. A far max at
  or below `airports_max_nm` switches the band off, which is the old
  80 NM cut-off. At or below `airports_max_nm` nothing changes. Verified
  by `tests/instruments/test_map_airports_far_band.py`.
- Hit-test (FP10) uses the same gates as paint, so a gate moved here moves
  what can be tapped too.
- Verified by `tests/instruments/test_map_range_gates.py`.

### 5.12 Layer toggles (DCLTR4, CAP-217, billmallard/pyEfis#693)

One-tap toggles beside the declutter levels, ForeFlight's quick-filter
pattern. A layer class that sets `pilot_toggle` gets one: `airports`,
`airspace` (AIRSP4, second in the panel, 5.14), `fixes` (shown as
WAYPOINTS), `navaids`, `airways`, `roads`, `rivers`, `glide` (GLIDE5,
5.16), and `traffic` (MAPCTL3), then `charts` (CHARTSTYLE1, 5.15) last,
where the map can draw a chart. The chart's key is the VFR style: it has no
layer key of its own.
The route and terrain never get a toggle (MAP-DCL-001), and the radar keeps
its own RADAR key (5.9). Traffic is the one essential layer with a toggle:
a level never hides it, its toggle can, and then `TFC OFF` and its alerts
still show (5.8, MAP-DCL-006, MAP-DCL-007).

- `layer_panel` (default false) puts a LAYERS key at the bottom left of the
  map. A tap opens a panel above it, one touch-sized key per toggle layer,
  in as many columns as the height needs. A tap on a key toggles the layer
  through `set_layer`; a tap on the map outside the panel closes it and
  places no pointer. The LAYERS key steps aside while a pointer banner
  holds the bottom of the map, and opening the panel drops a pointer.
- Each key reads at a glance: **filled** blue when the layer is on,
  **outline** when it is off, **dimmed** with a `DCLTR` tag when it is on
  but the declutter level hides it (`layer_hidden_by_declutter`).
- `layer_keys` (default empty) names a FIX key prefix: `MAP` binds each
  toggle layer to `MAP` + its id in capitals (`MAPAIRPORTS` ... `MAPRIVERS`,
  fix-gateway DCLTR8; `MAPTRAFFIC`, MAPCTL1, initial on; `MAPAIRSPACE`,
  AIRSP4, initial on; `MAPGLIDE`, GLIDE2, initial off), the bool keys the
  gateway persists. A toggle
  publishes there, as `range_nm` does to `range_key`. A key write sets
  `layer.enabled` on the FIX thread, a plain attribute with no Qt call and
  no `on_toggle`; the enabled set is part of the frame clock's pose, so the
  next tick repaints. Empty keeps each `layer_<id>` option local to the map.
- Startup (control bindings section 11 decision 3, register 7.8 DL1): a
  key still at its gateway initial (the layer's `default_on`) is seeded
  from the screen's `layer_<id>`; a key holding anything else was restored
  or set by another head, and the map adopts it. Known wrong case: a
  restored value equal to the initial, on a screen whose `layer_<id>`
  differs, is overwritten by the screen.
- The toggle and the level stay separate: a level never writes
  `layer.enabled` or a layer key (MAP-DCL-002).
- The stock buttons (5.13) toggle the same keys, for a panel or a control
  head; the Tessera map page that pulses them is TESS9.

| ID | Requirement | Verified by |
|---|---|---|
| **MAP-DCL-004** | A tap on a layer's toggle turns it on or off, and the toggle shows on, off, or on but hidden by the level. | `tests/instruments/test_map_layer_toggles.py::test_a_tap_toggles_the_layer_and_publishes_it`, `::test_a_layer_on_but_hidden_by_the_level_reads_as_such` |
| **MAP-DCL-005** | A layer key value written before the map binds (a restore) wins over the screen default, so the pilot's toggles survive a restart. | `tests/instruments/test_map_layer_toggles.py::test_a_restored_value_survives_the_first_paint`, `::test_the_state_survives_a_restart` |

MAP-DCL-002 is also verified through the panel by
`tests/instruments/test_map_layer_toggles.py::test_a_level_never_turns_a_layer_on`.

### 5.13 Map control buttons (MAPCTL2, CAP-217, billmallard/pyEfis#755)

One stock button file per map toggle, so a control head reaches every
toggle the glass has. A head pulses the button's `TSBTN{id}NN` slot; the
panel's data binding on that slot runs the button's command on any screen,
so pyEfis stays the one writer of the map keys. Until BINDPANEL1 that
binding was stock (`databindings/stock.yaml`); it now rides with the panel:
config-pull writes it into the panel layer (`databindings/managed.yaml`)
for each key the panel's maps follow, so a panel without a map carries
none. A hand-made panel copies the entries listed in the wiki's "The map
page's keys" into `databindings/default.yaml`; without them the button
still acts while it shows. Each button writes only its key, never a layer, and shows the key's
state (green on, grey off; STYLE shows STD, NAV or VFR, ORIENT TRK UP or N UP,
ND the mode set: ND OFF, ND ARC or ND CTR).
A map follows a key only if its screen binds it (`layer_keys: MAP`,
`map_style_key`, `nexrad_key`, `flight_category_key`, `orientation_key`,
`nd_mode_key`); the shipped map screens (`FLIGHTPLAN`, `MAP_CTL_TEST`) bind
all six.

| Slot | Button file | Key | Command |
|---|---|---|---|
| 53 | `map-airports.yaml` | `MAPAIRPORTS` | toggle |
| 54 | `map-waypoints.yaml` | `MAPFIXES` | toggle |
| 55 | `map-navaids.yaml` | `MAPNAVAIDS` | toggle |
| 56 | `map-airways.yaml` | `MAPAIRWAYS` | toggle |
| 57 | `map-roads.yaml` | `MAPROADS` | toggle |
| 58 | `map-rivers.yaml` | `MAPRIVERS` | toggle |
| 59 | `map-style.yaml` | `MAPSTYLE` | cycle STD, NAV, VFR (CHARTSTYLE1); a map with no chart steps over VFR |
| 60 | `map-radar.yaml` | `MAPRADAR` | toggle |
| 61 | `map-metar.yaml` | `MAPMETAR` | toggle |
| 62 | `map-traffic.yaml` (MAPCTL3) | `MAPTRAFFIC` | toggle |
| 63 | `map-airspace.yaml` (AIRSP5) | `MAPAIRSPACE` | toggle |
| 66 | `map-orientation.yaml` (MAPORIENT1) | `MAPORIENT` | cycle TRK UP, N UP |
| 67 | `map-nd.yaml` (TESSND1, NDNUP1) | `MAPNDMODE` | cycle off, arc (`expanded`), centred (`ctr`); off, centred while `MAPORIENT` is 1 (north up) |
| 68 | `map-glide.yaml` (GLIDE5) | `MAPGLIDE` | toggle |

The slots need a fix-gateway with 63 touchscreen buttons a node (66 for
the orientation, 67 for the ND, 68 for GLIDE); on an older one each binding on a missing
slot is skipped with a log line, and the rest load. A map that binds
`MAPORIENT` or `MAPNDMODE` after a head set it adopts the key; one that
binds while the key is still at its initial (0: track up, ND off) seeds it
from its own `orientation` or `nd_mode`. 64 and 65 are the NAV standby
focus keys.

| ID | Requirement | Verified by |
|---|---|---|
| **MAP-CTL-001** | A write to a bound `MAPSTYLE`, `MAPRADAR` or `MAPMETAR` drives the map's style or layer, with no Qt call on the FIX thread and no screen reload; a value restored before the map binds wins over the screen. | `tests/instruments/test_map_control_keys.py::test_a_style_write_restyles_the_map_without_a_reload`, `::test_a_style_write_off_the_gui_thread_makes_no_qt_call`, `::test_a_weather_key_drives_its_layer_and_wakes_its_worker`, `::test_a_restored_style_wins_over_the_screen` |
| **MAP-CTL-002** | The RADAR key on the map writes `MAPRADAR`, so the glass and a head agree. | `tests/instruments/test_map_control_keys.py::test_the_radar_key_on_the_map_writes_mapradar` |
| **MAP-CTL-003** | Each map button, pressed on the glass or pulsed by a head, writes only its own key. | `tests/hmi/test_panel_bindings.py::test_each_map_pulse_toggles_only_its_key`, `::test_each_map_button_file_writes_only_its_key` |
| **MAP-CTL-004** | A head's ORIENT press steps `MAPORIENT` track up, north up, track up on any screen, and a map that binds the key after it was set takes the key's orientation rather than seeding its own over it. | `tests/hmi/test_panel_bindings.py::test_orientation_pulse_steps_track_up_and_north_up`, `tests/instruments/test_live_binding.py::test_a_map_binding_late_adopts_north_up_set_by_a_head` |
| **MAP-CTL-005** | On a map whose `orientation_key` is bound, north up over an EXPANDED ND draws the CTR rose and the map north up, and track up restores EXPANDED; a CTR ND turns north up the same way, and with the ND off north up is the plain map. The rose's lubber moves round to the track. The configured mode (`nd_mode`, `nd_mode_key`'s value) is never rewritten, and a map with no `orientation_key` keeps the ND track up (MAPORIENT2). | `tests/instruments/test_map_nd.py::test_north_up_over_expanded_draws_the_ctr_rose_north_up`, `::test_north_up_over_ctr_turns_the_rose_north_up`, `::test_north_up_with_the_nd_off_is_the_plain_map`, `::test_unbound_map_keeps_the_nd_track_up`, `::test_north_up_rose_numerals_and_lubber` |
| **MAP-CTL-006** | A head's ND press steps `MAPNDMODE` off, arc, centred, off on any screen; the glass ND button reads the mode the key holds; and a map that binds the key after it was set takes the key's mode rather than seeding its own over it. | `tests/hmi/test_panel_bindings.py::test_nd_pulse_steps_off_arc_and_centred`, `::test_nd_button_names_the_mode_set`, `tests/instruments/test_live_binding.py::test_a_map_binding_late_adopts_an_nd_mode_set_by_a_head` |
| **MAP-CTL-007** | While `MAPORIENT` is 1 (north up), a head's ND press or a touch on the glass ND button steps `MAPNDMODE` off, centred, off, skipping the arc, which a north-up map draws as the centred rose (MAP-CTL-005); from a held arc it goes to centred. An arc held across a flip either way is never rewritten. The glass button reads ND ARC in grey (`#6e7681`) while the arc is held in north up, and in its own cyan otherwise (NDNUP1). | `tests/hmi/test_panel_bindings.py::test_nd_pulse_skips_the_arc_in_north_up`, `::test_nd_pulse_keeps_a_held_arc_across_an_orientation_flip`, `::test_nd_button_touch_cycles_by_orientation`, `::test_nd_button_greys_a_held_arc_in_north_up`, `tests/hmi/test_functions.py::test_changeValueWrap_skip_while` |

### 5.14 Airspace (`airspace`, z=15, default on, AIRSP4, CAP-204, billmallard/pyEfis#757)

Class B, C and D and special-use airspace, outlines only, in the sectional
chart's styles (FAA Aeronautical Chart User's Guide). Not in this layer:
NOTAM and TFR airspace, Class A and E, and any filtering by the aircraft's
altitude.

- **Source.** The `airspace` pack: makerplane-data's `airspace-conus`, built
  from FAA CIFP section U (`packtools/build/airspace_cifp.py`; the openAIP
  builder writes the same `airspaces` table). `airspace_db_path` names the
  file. On the device that is `/data/makerplane-data/airspace/current/airspace.sqlite`
  once the updater installs the kind (it does not yet, see below); empty or
  unreadable, the layer draws nothing.
- **Reader** (`instruments/map/airspace_db.py`, `AirspaceDB`). A PACKRD1
  reader: construction never raises, and a missing, truncated or wrong-kind
  pack (`pack_meta.kind` not `airspace`) is refused at open with one log
  line. The geometry is read once, on the layer's worker, the first time it
  is needed; window queries after that are numpy over the sector boxes. One
  row is one sector, and Class B and C airspace is several sectors of one
  designation. Zero-height sectors (`properties_json.zero_height`, the
  CIFP's hole markers) are dropped: they mark a hole, not airspace. Class A,
  E, F and G rows are not drawn.
- **Styles.** Class B solid blue, Class C solid magenta, Class D dashed
  blue. Prohibited, restricted, warning and danger areas get a blue hatched
  band inside the outline; MOAs, alert areas and the CIFP's "unspecified"
  type (SFRAs, flight-free zones) a magenta one. Under every outline is a
  dark casing 1 px each side, so a line reads over relief and over water
  (each standard colour is at least 6:1 against its casing; the nav-only
  colours are at least 3:1 against black and the water fill, as 5.6 asks).
  Paint order, bottom first: magenta special use, blue special use, D, C, B.
- **Range bands.** Nothing above `airspace_max_nm` (160, the ladder top);
  Class D only at or below `airspace_d_max_nm` (80, the airports' range);
  floor and ceiling labels only at or below `airspace_label_max_nm` (40,
  the airports' ident range). All three are 5.11 range gates.
- **Labels**, as the chart prints them. Class B and C: the ceiling over the
  floor in hundreds of feet MSL, with a bar between (`100` over `SFC`).
  Class D: the ceiling alone in a dashed box. Special use: the name over
  `ceiling/floor`. A ceiling written one foot under a hundred, the source's
  "up to but not including", reads with a minus (`2999` is `-30`); a height
  above ground is in feet with `AGL`; `UNL`, `FL180`. One label per
  airspace and distinct floor and ceiling, from its largest sector. The
  worker offers each label several places: on a few lines of latitude cut to
  the window, the middle of the widest stretch inside the sector and off the
  lower-floor sectors of the same airspace (the CIFP draws a Class B shelf
  as a full disk under its inner sectors). Among stretches nearly as wide as
  the widest, a line a third of the way in comes before the middle one, which
  runs through a surface area's airport, where the airport symbol and
  ownship would cover the label. Paint takes the first place where the label
  is wholly on screen and overlaps no label already placed, Class B first;
  at most 40. Labels are upright in screen space.
- **Threading and caching.** The roads layer's contract: a JobWorkerLayer
  worker renders a north-up window image (outlines and bands) and finds the
  label anchors; paint rotate-blits the image and blits each label from a
  small image built once per label text. The window key carries the style's
  colours and the range bands, so a restyle or a band crossing rebuilds it.
- **Toggle and declutter.** `pilot_toggle`, second in the layer panel; bound
  through `layer_keys` to `MAPAIRSPACE` (fix-gateway AIRSP4: bool, initial
  on, persisted). Declutter level 4 hides it, with the navaids and airports:
  airspace is awareness of where you may not go, so it outlasts the
  airways and fixes, but it is not a threat the way weather and traffic are.
- **Not yet.** The updater (`pyefis_data`) has no install path for the
  airspace kind, so a device gets the pack only by hand until makerplane-data
  adds one; and the ACC-001 device probe that ends the pack gate's
  "no reader" exemption is AIRSP4b (makerplane-data#306). The Tessera
  AIRSPACE key is AIRSP5.

| ID | Requirement | Verified by |
|---|---|---|
| **MAP-ASP-001** | The reader opens a good airspace pack, and refuses a missing, truncated, wrong-kind or tableless one at open without raising; with no usable pack the layer draws nothing, posts no work and never holds the settle. | `tests/instruments/test_map_airspace_db.py::test_a_good_pack_is_ready`, `::test_a_missing_file_is_not_ready_and_is_not_created`, `::test_a_truncated_pack_is_refused`, `::test_a_pack_of_another_kind_is_refused`, `::test_a_pack_without_the_table_is_refused`, `tests/instruments/test_map_airspace_layer.py::test_without_a_pack_the_layer_draws_nothing` |
| **MAP-ASP-002** | Class B draws solid blue, Class C solid magenta, Class D dashed blue; prohibited, restricted, warning and danger areas a blue hatched band inside the outline, other special use a magenta one; a zero-height hole marker draws nothing; nav-only uses its own palette. | `tests/instruments/test_map_airspace_layer.py::test_class_b_is_solid_blue`, `::test_class_c_is_solid_magenta`, `::test_class_d_is_dashed_blue`, `::test_special_use_has_a_hatched_band_inside_its_outline`, `::test_a_zero_height_hole_is_not_drawn`, `::test_nav_only_uses_its_own_palette`, `tests/instruments/test_map_airspace_db.py::test_category` |
| **MAP-ASP-003** | Nothing draws above `airspace_max_nm`, Class D only at or below `airspace_d_max_nm`, labels only at or below `airspace_label_max_nm`; each option moves its gate. | `tests/instruments/test_map_airspace_layer.py::test_default_range_bands`, `::test_range_band_options_move_the_gates`, `::test_class_d_is_not_drawn_past_its_band`, `::test_nothing_past_the_max_range`, `::test_no_labels_past_the_label_range` |
| **MAP-ASP-004** | Labels read as the chart prints them (ceiling over floor in hundreds MSL, `SFC`, a minus for "up to but not including", `AGL` in feet, `UNL`), sit inside their sector, off the lower-floor sectors of the same airspace and off a surface area's airport, are wholly on screen when any of their places is, stay upright on a rotated map, and never overlap. | `tests/instruments/test_map_airspace_db.py::test_limit_text`, `::test_label_point_is_inside_an_arc_shelf`, `::test_label_point_avoids_the_lower_floor_sectors_of_its_airspace`, `::test_a_surface_areas_label_is_off_its_airport`, `tests/instruments/test_map_airspace_layer.py::test_labels_read_as_the_chart_prints_them`, `::test_the_shelf_label_sits_on_the_shelf`, `::test_labels_are_painted_upright_and_an_overlap_is_dropped`, `::test_a_label_takes_its_next_place_when_the_first_is_off_screen`, `::test_a_big_sectors_label_places_are_cut_to_the_window` |
| **MAP-ASP-005** | The layer is second in the layer panel; a tap toggles it and publishes `MAPAIRSPACE`; a `MAPAIRSPACE` write turns it off and on with no Qt call on the FIX thread; a restored off wins over the screen; declutter level 4 hides it and never writes `enabled`. | `tests/instruments/test_map_airspace_layer.py::test_airspace_is_second_in_the_layer_panel`, `::test_a_tap_on_the_airspace_toggle_publishes_mapairspace`, `::test_a_mapairspace_write_turns_the_layer_off_and_on`, `::test_a_mapairspace_write_off_the_gui_thread_makes_no_qt_call`, `::test_a_restored_airspace_off_wins_over_the_screen`, `::test_declutter_level_4_hides_airspace` |
| **MAP-ASP-006** | The palette tables carry the airspace keys in both styles, and each nav-only airspace colour is at least 3:1 against black and the water fill. | `tests/instruments/test_map_nav_only.py::test_palette_tables_have_the_same_keys`, `tests/instruments/test_map_airspace_layer.py::test_nav_only_colours_clear_3_to_1_on_black_and_water`, `::test_each_standard_outline_clears_6_to_1_on_its_casing` |
| **MAP-ASP-007** | With the published pack, the worker render at 160 NM is within 600 ms and the paint p95 with labels at 40 NM within 15 ms (section 9), at Los Angeles, Washington and the Nellis ranges; label text is drawn once per label and blitted after that. | `tests/perf/test_map_airspace_budget.py` (the timed rows need `PYEFIS_AIRSPACE_PACK`; without it they skip) |

### 5.15 VFR charts (`charts`, z=1, default off, SECT7, CAP-206, billmallard/pyEfis#819)

The FAA Sectional and TAC rasters from makerplane-data's charts pack (SECT4,
makerplane-data `docs/charts.md`), drawn over the terrain relief and under every
other layer, with ownship on top: Bill reopened guardrail 5 for the FAA VFR
raster charts on 2026-12-10 (AER-7676), because they carry the FAA's own
georeferencing. The layer has no projection code: its window is the terrain's
(`layers.window_grid`) and it is blitted the terrain's way
(`paint_window_images`). The tiles are already on the map's lat/lon grid, so the
worker's job is a nearest gather.

- **Reader** (`map/chart_tiles.py`): a `.pack` zip, a directory of them, an
  extracted pack, or `<pack id>/current/`; only `current` is read. Tiles are
  640 px spanning 2^-k degrees, Sectional k=0-2, TAC k=3.
- **Level:** the one whose pitch (174, 87, 43.5, 21.7 m) is nearest the window's
  metres per pixel, the way terrain picks a mip. At k=3 the Sectional's k=2 is
  drawn first and the TAC over it, so the Sectional shows where no TAC covers or
  a TAC masks an inset.
- **Cache:** palette indices (0.4 MB a tile), LRU under `charts_cache_mb`. An
  RGBA seam tile is reduced to its own colours on decode. PNGs decode with Qt.
- Props `layer_charts` (default **off**), `charts_path`, `charts_max_nm`
  (default 40: a chart read at k=0 is a picture, SECT1 brief 2.2),
  `charts_cache_mb` (default 32). The chart is the VFR map style
  (CHARTSTYLE1, below): `layer_charts` allows the style, the style turns the
  chart on. Declutter level 1 hides it with the other land data (5.10).
- **Data Status:** the chart packs collapse to one "VFR Charts" row, as terrain's
  regions do, with the FAA caution from the charts' metadata under it.

| ID | Requirement | Verified by |
|---|---|---|
| **MAP-CHT-001** | A tile pixel is drawn at its own latitude and longitude (row 0 north, nearest by floor, the builder's pixel-centre sampling), and adjacent tiles meet without a gap. | `tests/instruments/test_map_chart_tiles.py::test_a_pixel_is_drawn_at_its_own_latitude_and_longitude`, `::test_adjacent_tiles_meet_without_a_gap`, `::test_member_names_match_the_builder_layout` |
| **MAP-CHT-002** | The level is the nearest pitch; at k=3 the TAC draws over the Sectional and its transparent pixels show the Sectional; coarse levels are read at their own level. | `tests/instruments/test_map_chart_tiles.py::test_level_is_the_nearest_pitch`, `::test_tac_draws_over_the_sectional_and_shows_it_through_masks`, `::test_coarse_levels_are_read_at_their_own_level`, `tests/instruments/test_map_charts_layer.py::test_window_level_follows_range` |
| **MAP-CHT-003** | The cache holds palette indices under its byte cap, least recently used out first; PNG-8 and RGBA tiles both decode to indices; a tile that does not decode is skipped and not read again. | `tests/instruments/test_map_chart_tiles.py::test_cache_holds_indices_under_its_byte_cap`, `::test_png8_decodes_to_its_indices_and_palette`, `::test_rgba_tile_reduces_to_its_own_colours`, `::test_a_tile_that_does_not_decode_is_skipped_and_remembered` |
| **MAP-CHT-004** | Every install form is read, only `current`; a missing, broken or wrong-kind pack is refused without raising and the layer draws nothing. | `tests/instruments/test_map_chart_tiles.py::test_every_install_form_is_read`, `::test_only_current_is_read`, `::test_missing_or_wrong_kind_is_not_ready`, `tests/instruments/test_map_charts_layer.py::test_layer_without_a_pack_draws_nothing` |
| **MAP-CHT-005** | The layer is off by default, sits between terrain and rivers, takes its screen options, and draws nothing above `charts_max_nm`. | `tests/instruments/test_map_charts_layer.py::test_layer_is_registered_off_by_default_between_terrain_and_rivers`, `::test_screen_options_reach_the_layer`, `::test_layer_hides_above_its_range_gate`, `::test_layer_renders_the_window_from_the_tiles` |
| **MAP-CHT-006** | Chart packs show as one "VFR Charts" row with the FAA caution painted whole under it. | `tests/instruments/test_data_status.py::test_one_charts_pack_is_the_vfr_charts_row_with_the_caution`, `::test_charts_regions_collapse_like_terrain`, `::test_the_caution_is_painted_whole_under_the_row` |

Bench evidence (Pi 5, GuiProbe A/B beside the SVS, airport symbols against the
chart at 2 to 40 NM): `docs/images/aer-8474/`.

#### The VFR style (CHARTSTYLE1, billmallard/pyEfis#1101)

A third `map_style`, `vfr`, `MAPSTYLE` 2 (fix-gateway CHARTSTYLE1): the
standard map with the chart on. The STYLE key steps STD, NAV, VFR, STD, on the
glass and from a head, and reads VFR (5.13). The chart is a row in the LAYERS
panel, last (5.12). Settled here, with the reasons:

- **The chart is on exactly in VFR; STD and NAV never draw it.** One fact,
  one key: the row switches the style (on is VFR, off is the style the map
  had before VFR, standard if none), so the panel shows what STYLE set and
  STYLE never says VFR with the chart off. A `MAPCHARTS` layer key beside
  `MAPSTYLE` would hold the same fact twice, with two writers to keep in step.
  STD is the relief the opaque chart covers, and NAV is a plain black
  background the chart contradicts.
- **In VFR every one of our layers keeps its own switch;** the style turns
  none off. The chart prints airports, navaids and airspace, but ours are what
  a tap selects (the map pointer, 7.1, and the flight plan) and what carries
  live state (the METAR dots, the route, traffic, the glide ring); the print
  is a picture. A pilot drops a duplicate with its own key or DCLTR. A style
  that turned layers off would write their keys too, and move head lamps that
  nobody pressed.
- **Above `charts_max_nm` (40 NM) VFR is the standard map:** the chart draws
  nothing there, so the relief under it shows with every layer as set, and
  STYLE still reads VFR. Zooming back in brings the chart back without a
  press. A chart at k=0 is a picture (SECT1 brief 2.2), and a blank map would
  be worse than the standard one. The range is not the pilot's style choice.
- **A map that cannot draw a chart skips VFR:** `layer_charts` off, or no
  chart pack opened. It offers no row, a configured `map_style: vfr` builds
  as standard, and a `MAPSTYLE` write of 2 lands on standard and is written
  back, so STYLE reads STD (on the head too, after one key update).
- Declutter is unchanged: level 1 hides the chart in VFR too, and the row
  then reads on but hidden (`DCLTR`).
- Known wrong cases: two maps on one `MAPSTYLE`, one without a chart: that one
  steps the key off VFR for both. A map binds its keys on its first paint, so
  one never shown does not step over VFR until it is.
- Known residual: in terrain `caution` mode the opaque chart covers the
  caution bands, as it did under `layer_charts` before this style.

| ID | Requirement | Verified by |
|---|---|---|
| **MAP-CHT-007** | `MAP_STYLES` is standard, nav only, VFR, and VFR takes the standard palette; the chart draws exactly in VFR, written on the key from any thread with no Qt call; a restored VFR wins over the screen. | `tests/instruments/test_map_vfr_style.py::test_vfr_is_the_third_style_on_the_standard_palette`, `::test_the_chart_draws_exactly_in_the_vfr_style`, `::test_a_style_write_off_the_gui_thread_makes_no_qt_call`, `::test_a_restored_vfr_wins_over_the_screen` |
| **MAP-CHT-008** | A map with no chart pack, or with `layer_charts` off, steps over VFR: a write of 2 lands on standard and writes 0 back, a configured or restored VFR is standard, and the STYLE press steps STD, NAV, STD; with a pack it keeps VFR. | `tests/instruments/test_map_vfr_style.py::test_a_map_with_no_chart_pack_steps_over_vfr`, `::test_a_map_with_layer_charts_off_steps_over_vfr`, `::test_the_style_button_skips_vfr_on_a_map_with_no_chart`, `::test_a_configured_vfr_style_with_no_chart_is_standard`, `::test_a_restored_vfr_on_a_map_with_no_chart_is_written_back`, `::test_a_map_with_a_chart_pack_offers_vfr` |
| **MAP-CHT-009** | The chart is the last LAYERS row, with no key of its own; a tap switches the style to VFR and back to the style before it and publishes `MAPSTYLE`, with or without a style key; the row reads what the style set. | `tests/instruments/test_map_vfr_style.py::test_the_chart_row_is_last_and_has_no_key_of_its_own`, `::test_the_chart_row_switches_the_style_and_publishes_it`, `::test_the_chart_row_works_with_no_style_key`, `::test_the_chart_row_reads_what_the_style_set` |
| **MAP-CHT-010** | The STYLE button steps `MAPSTYLE` 0, 1, 2, 0 and reads STD, NAV, VFR. | `tests/hmi/test_panel_bindings.py::test_style_pulse_cycles_standard_nav_only_and_vfr`, `::test_style_button_names_the_style_set` |

### 5.16 Glide ring (`glide`, z=28, default off, GLIDE5, CAP-505)

The engine-out glide reach from fix-gateway's `glide` plugin (GLIDE3,
GLIDE-WIND), drawn on the map. The design is `docs/glide_guidance.md`
sections 4, 5 and 10; the keys are fix-gateway `database/glide.yaml`
(`doc/glide_keys.md`). The hazard rows are GLD-1 and GLD-2
(`docs/safety/fha_avionics_stack.md`).

- **Keys only.** The layer never computes a reach (roadmap section 9,
  governing rule). `GLDRNG<i>` is drawn at its published distance along true
  bearing `(i - 1) * 10` deg from ownship, as the plugin's great circle
  (`flightplan.geo.destination_point`) projected by the map, and the 36
  points are one closed outline. It is around ownship, not the view centre,
  so a pan moves the view and not the ring.
- **No ring without a valid status and fresh keys.** A ring bit of `GLDSTAT`
  (`0x01` NO PERF to `0x20` NO TERRAIN) set: no ring, and the label is
  `GLIDE` and the bit's name, the first in that order with `+n` for the rest.
  Any `GLD*` key the layer reads `old` (the plugin stopped: they all go old
  within their 3 s `tol`), `GLDSTAT` bad or failed, a radial bad or failed
  under a valid status, or no `GLD*` keys on the bus: no ring, and the label
  is `GLIDE NO DATA`. Never a partial ring, never the last one held over.
- **The label.** Drawn whenever the layer is on and not decluttered, bottom
  left, one box above where the traffic layer's `TFC FAIL` goes, in the
  screen-space overlay over every layer, so no ident or route text covers it. With a ring
  it reads `GLIDE EST`: the ring is never labelled as anything but an
  estimate. `WIND HELD` follows while `GLDSTAT` `0x80` is set, and
  `NO AIRPORTS` while `0x40` is (the ring stands; no airport is marked, and
  the label says why).
- **Reachable airports.** `GLDAPT1` to `GLDAPT<GLDAPTCNT>` (fresh rows only)
  are published on the frame's transform; the airports layer, one z above,
  marks each airport it draws under that ident (the gateway's idents are the
  pack's canonical ones). An airport the airports layer does not draw (range
  gate, declutter, off) gets no mark; the list is GLIDE6.
- **Toggle and declutter.** `pilot_toggle`, before traffic in the layer
  panel, bound through `layer_keys` to `MAPGLIDE` (fix-gateway GLIDE2: bool,
  initial off), and the GLIDE button on slot 68 (5.13). Declutter level 4
  hides it, with the airports it marks.
- **The look is a placeholder.** The colour (`glide_ring`, `glide_casing` in
  both palettes), the solid outline, the label wording and the airport mark (a
  ring around the symbol) wait on Bill's look on the glass. No alert,
  annunciation level or threshold belongs to this layer (GLIDE-ALRT).

| ID | Requirement | Verified by |
|---|---|---|
| **MAP-GLD-001** | With a valid status and fresh keys, the layer draws one closed outline through the 36 `GLDRNG<i>` points, each at its published distance on true bearing `(i - 1) * 10` deg from ownship, north up and track up; it draws under the airports, the route and traffic, and repaints through the frame clock on a key change. | `tests/instruments/test_map_glide.py::test_map_gld_001_drawn_points_are_the_planted_ring`, `::test_map_gld_001_ring_is_centred_on_ownship_not_the_view`, `::test_map_gld_001_a_new_ring_is_drawn_as_written`, `::test_map_gld_001_a_key_change_asks_for_a_frame`, `::test_map_gld_001_glide_draws_under_airports_route_and_traffic`, `::test_ring_points_follow_the_plugins_great_circle` |
| **MAP-GLD-002** | Each ring bit of `GLDSTAT` (`0x01` to `0x20`) leaves no ring and names the bit; any `GLD*` key old, a flagged status, a flagged radial under a valid status, a radial or status that is not a finite number in its contract range, an ownship position that is not finite, or no keys on the bus leaves no ring and reads `NO DATA`; the ring returns when the status clears; the layer reads at most 99 `GLDAPT<j>` rows from any database. | `tests/instruments/test_map_glide.py::test_map_gld_002_each_ring_bit_removes_the_ring_and_says_why`, `::test_map_gld_002_the_status_alone_removes_the_ring`, `::test_map_gld_002_several_bits_name_the_first_and_count_the_rest`, `::test_map_gld_002_the_plugin_stopped`, `::test_map_gld_002_any_one_key_old_removes_the_ring`, `::test_map_gld_002_a_flagged_status_removes_the_ring`, `::test_map_gld_002_a_flagged_radial_under_a_valid_status`, `::test_map_gld_002_no_glide_keys_on_the_bus`, `::test_map_gld_002_a_radial_that_is_not_a_reach_is_never_drawn`, `::test_map_gld_002_a_status_or_count_that_is_not_a_number`, `::test_map_gld_002_no_ring_at_a_position_that_is_not_a_number`, `::test_configure_reads_a_bounded_airport_list_from_any_database`, `tests/safety/test_nan_sweep.py` (`moving_map`), `::test_map_gld_002_the_ring_comes_back_when_the_status_clears` |
| **MAP-GLD-003** | Whenever the ring is drawn, the label calls it an estimate; the label is drawn over every layer, and only while the layer is. | `tests/instruments/test_map_glide.py::test_map_gld_003_a_valid_ring_is_labelled_an_estimate`, `::test_map_gld_003_the_label_is_drawn_over_every_layer`, `::test_map_gld_007_declutter_level_4_hides_the_ring` |
| **MAP-GLD-004** | `GLDSTAT` `0x80` keeps the ring and the marked airports and puts `WIND HELD` on the label, with the ring on or off screen; clearing the bit clears it; on an invalid ring the reason is shown instead. | `tests/instruments/test_map_glide.py::test_map_gld_004_wind_held_is_marked_and_clears`, `::test_map_gld_004_wind_held_with_the_ring_off_screen`, `::test_map_gld_004_wind_held_is_ignored_on_an_invalid_ring` |
| **MAP-GLD-005** | Each `GLDAPT<j>` up to `GLDAPTCNT` is marked on the airport the airports layer drew under that ident, and no other; an ident not in the pack, an invalid ring, `0x40` NO AIRPORTS (which keeps the ring and says so) or the glide layer not painted marks none. | `tests/instruments/test_map_glide.py::test_map_gld_005_listed_airports_are_marked_by_ident`, `::test_map_gld_005_rows_past_the_count_are_not_marked`, `::test_map_gld_005_an_ident_not_in_the_pack_marks_nothing`, `::test_map_gld_005_no_airports_keeps_the_ring_and_marks_none`, `::test_map_gld_005_an_invalid_ring_marks_no_airport`, `::test_map_gld_005_glide_off_marks_no_airport` |
| **MAP-GLD-006** | The layer starts off (`MAPGLIDE`'s initial) unless the screen turns it on; `layer_keys` binds it to `MAPGLIDE`, a write turns it on and off, a tap on its toggle publishes the new state, and the ring reaches the glass. | `tests/instruments/test_map_glide.py::test_map_gld_006_off_by_default_and_on_by_the_screen`, `::test_map_gld_006_layer_keys_binds_mapglide`, `::test_map_gld_006_the_ring_and_label_reach_the_glass`, `tests/hmi/test_panel_bindings.py::test_each_map_pulse_toggles_only_its_key`, `::test_each_map_button_file_writes_only_its_key` |
| **MAP-GLD-007** | Declutter level 4 hides the layer, lower levels do not, and declutter never changes `enabled`. | `tests/instruments/test_map_glide.py::test_map_gld_007_declutter_level_4_hides_the_ring`, `tests/instruments/test_map_declutter.py::test_each_level_hides_exactly_its_table_rows` |

## 6. Future layers (design targets for the provider seam)

Named now so the interfaces stay honest: `traffic` (shipped as
section 5.8, over FIX keys), `nexrad` (shipped as section 5.9), `flight_category` (shipped as
section 5.9a), `lightning`,
`airspace` (shipped as section 5.14, from FAA CIFP rather than NASR),
`obstacles` (DOF, already on-device), `sectional_raster` (FAA VFR
chart tiles; shipped as section 5.15, `charts`), and graphical editing on the map (FP10:
hit-test a waypoint -> Direct To / Insert). Each is "a provider +
maybe a pack"; none require core changes if sections 4's contract
holds.

## 7. Controls (buttons/encoder — hardware pending)

The map exposes HMI actions only; binding them to physical buttons /
touch / encoder is screen YAML, decided when the controller exists:

- `map:range_up` / `map:range_down` — step the range ladder.
- `map:orient` — toggle north-up / track-up.
- `map:layer:<id>` — toggle a layer (e.g. `map:layer:airports`).
- `map:layers` — cycle a small on-map layer legend/menu (encoder-
  friendly single-button UX, mirrors the existing listbox patterns).
A transient on-map legend chip shows current range + active layers
for 3 s after any action (so button UX works blind of the menu).

### 7.1 Touch: select, map pointer and banner (FP10, billmallard/pyEfis#186)

Graphical flight plan editing, the guide's third way to build a route
(GNX 375 Pilot's Guide 3-14..3-19, 3-46 "MAPWPT"). Drag-to-pan,
two-finger pinch/rotate and the wheel are unchanged; what a **tap** (a
press/release with under 4 px of travel) does has changed.

| Input | Result |
|-------|--------|
| Tap on one painted object (within **12 px**, inclusive) | Map pointer on it + its banner |
| Tap where several objects are within 12 px | Pointer + a stacked chooser listing all of them, nearest first, one row each (at most 6) + CANCEL; a row opens that object's banner |
| Tap on nothing | Pointer on a bare **map point** there + its banner |
| Tap away while a pointer is up | Clears the pointer (does not place a new one) |
| Banner **X** / chooser **CANCEL** | Clears the pointer |
| **Double-tap** | Recenter (pan + rotation re-lock) and clear the pointer |
| Tap the **CTR** chip (top right, shown while panned/rotated) | Recenter |

**Recenter moved off the single tap.** Before FP10 a single tap re-locked
the view; now a single tap selects. Recenter is the double-tap or the CTR
chip — the chip is visible exactly when there is something to recenter,
so it is the soft key. The auto-revert timer (`gesture_timeout`) still
re-locks on its own, and does not clear a pointer.

**Hit-test.** `MapLayer.hit()` (section 4) answers only for what the
layer's last `paint()` would show: the same range gates (by default
airports <=80 NM, navaids <=160 NM, fixes <=20 NM and only when the fixes
layer is on, plan waypoints <=160 NM; all set per screen, 5.11), the same
snapshot, nothing from a disabled layer, and
never a database query. `MovingMap.hit_test()` merges the layers' answers,
nearest first, one entry per `(ident, type)` (an airport the flight plan
also draws is listed once). The flight plan layer's answer is the only way
to tap a user or map waypoint, which no database layer draws.

**Banner** (bottom of the map): ident and type (or `MAP POINT` and its
position), then bearing and distance from present position — magnetic
when the gateway publishes `MAGVAR`, otherwise labelled `°T` — terrain
elevation at the point when the terrain layer has tiles there (none over
water), and a navaid's frequency. Soft keys, touch-sized (36-64 px tall):

- **DIRECT TO** — stages `DTO*` for the object, or `MAPWPT` (`DTOTYPE` 6,
  `map`) at the pointer, and issues `FPLCMD DTO`. A plan waypoint is
  matched to its slot by the engine (Appendix C: ident and position within
  0.001 deg). A toast reports the engine's answer, not the request:
  `DIRECT TO <ident>` on a positive `FPLCMDACK`, `REJECTED: <FPLMSG>` on a
  negative one (e.g. `NO POSITION` with no GPS), nothing until it answers.
- **INSERT** — reads the plan on the bus, inserts the object (or `MAPWPT`)
  before the far end of the plan leg nearest the pointer, and publishes.
  Distance to a leg is clamped to its ends, so a point beyond the
  destination lands before it; extending the plan is the FPL page's Add
  Waypoint. A plan with no leg yet (empty, or one waypoint) is appended
  to. Every `flight_plan` instrument re-reads the plan on `FPLSEQ`.
- **CREATE WPT** — opens the `flight_plan` instrument's user-waypoint form
  (Entry page, User tab) with LAT/LON prefilled from the pointer.
- **INFO** — opens WPT Info for the object or point on the `flight_plan`
  instrument.
- **TUNE ADF** (ADF3, CAP-216) — NDB targets only. Writes the NDB's
  frequency to `ADF1FREQ` (roadmap 9.1's ADF block, kHz) and toasts
  `ADF <ident> <kHz> KHZ`. The receiver tunes from the bus and echoes its own
  active frequency, so the toast reports the request. Offered only when the
  bus has `ADF1FREQ` and the navaid pack's frequency is one an ADF can tune
  exactly (190.0-1799.5 kHz, a 0.5 kHz step; nothing is rounded), and never
  under the demo kiosk.

DIRECT TO and INSERT draw disabled when the flight plan keys are not on the
bus (no gateway `flightplan` plugin); the banner still shows. CREATE WPT
and INFO reach the `flight_plan` instrument through two in-process HMI
signals (`flightplanCreateWaypoint`, `flightplanWptInfo`), which switch its
`tab_section` tab into view — on the bench the Map and Flight Plan are tabs
of one section. There is no screen-YAML verb for them: the payload is a
waypoint or a position, which a button cannot express.

The pointer is geographic: it stays on its point as the aircraft moves and
the view pans, until cleared. Taps need `touch_gestures` on (the same
option that gates drag and pinch).

**Out of FP10, follow-on:** drag-a-leg editing — the guide's temporary
flight plan with Done/Cancel and nine-level Undo (3-17..3-19).

### 7.2 Touch: one-finger zoom rail (G22, billmallard/pyEfis#205)

`zoom_rail: true` draws a vertical range control at the map's left edge
(`zoom_rail_side: right` mirrors it), starting one status-chip height under
the status chip. Pinch stays; the rail is the one-finger path, steadier in
flight than a two-finger gesture. Off by default, so existing screens do
not change.

| Input | Result |
|-------|--------|
| Tap the **+** cap (top) | One rung in (smaller range), stopping at the smallest |
| Tap the **-** cap (bottom) | One rung out, stopping at the largest |
| Tap the track | Jump to the nearest rung |
| Drag on the track | Snaps rung to rung as the finger moves |
| Double-tap a cap | Two steps (never a recenter) |

- **One detent per `range_ladder` rung**, evenly spaced, smallest range at
  the top (up = zoom in). The caps call `range_up` / `range_down` and the
  track sets `range_nm`, so every rail change goes through the single
  range-write path (#202) and lands the range in NM on a bound `range_key`.
  The caps step from the range on screen, so after a free pinch to 13.7 NM,
  + goes to 10 and - to 20, the same as a range button.
- **The thumb follows the range from anywhere.** It sits on a rung's detent,
  and between two detents (log-interpolated) for a free pinch or wheel
  range. A `MAPRANGE` write from outside (a kiosk reset, a second map) lands
  on the nearest rung and moves it on the next frame.
- **Touch zone.** A column `ZOOM_RAIL_TOUCH_MM` (20 mm) wide at the bezel,
  with 20 mm caps, sized from the panel's physical DPI
  (`pyefis.display_metrics`: the configured `screenDiagonalInches`, then
  Qt, then 96 DPI), and clamped to 24 px .. 25% of the map width. The detent
  track is 38% of the map height. Nothing reaches below 75% of the height,
  clear of the pointer banner. On a short pane the track shrinks first; the
  caps keep their full size until the track would be under a third of the
  rail. Every touch that starts inside the zone belongs to the rail: no pan,
  no map pointer, no recenter.
- **Look.** A slim line with a tick per rung, + and - glyphs, and a filled
  disc thumb, all in opaque light grey with a dark halo, full white while
  touched. While a finger is down the range ("20 NM") shows beside the thumb
  in a larger font, and the map previews the new range the way a pinch
  does (scaled image, one render on settle).
- **Open for Bill on the bench:** ticks only vs range labels on the rail,
  the zoom direction, always visible vs fade after N seconds, and default
  on or off for existing screens.
- **Out of scope:** knob parity (CAPABILITIES design rule 1). `range_up` /
  `range_down` exist but no HMI action or `enc_*` hook reaches them yet;
  CAP-1102 owns that.

## 8. Configurator integration (standard pipeline)

- Factory registration + Props: `range_nm`, `orientation`,
  `ownship_position`, `layers` (per-layer default-on booleans:
  `layer_terrain`, `layer_airports`, `layer_navaids`,
  `layer_airways`, `layer_flight_plan`, `layer_traffic`, `layer_nexrad`, `layer_range_rings`,
  `layer_water`), `map_style` (section 5.6),
  `terrain_mode`, symbol options, `db paths` (default to
  /data/makerplane-data locations).
- Range rings (G13, #136): `range_ring_fractions` (comma list of range
  fractions, default `0.5,1`), `range_ring_labels`,
  `range_ring_label_angle` (screen clock degrees, 0 = top),
  `range_ring_color` + `range_ring_opacity` (%), `range_ring_width` and
  `range_ring_label_size` (px, 0 = auto). Colour and opacity style the
  `standard` map only; under `map_style: nav_only` the palette's ring
  greys apply. Defaults draw the original half/full rings; the current range is always in the status chip, never
  only in a ring label.
- Zoom rail (G22, #205): `zoom_rail` (boolean, default off) and
  `zoom_rail_side` (`left` / `right`). The twin draws it (makerplane-data#80,
  G23) at the same position and proportions, thumb on the configured
  `range_nm` rung.
- Editor twin: static top-down preview — a canvas rendering a small
  baked terrain patch (the SVS preview-patch pattern; one scene is
  enough) with sample airport/navaid symbols honoring the layer
  checkboxes. Fidelity rule applies: symbols in the twin ARE the
  widget's symbol code paths, ported once.
- `offscreen_renderable: true` (QPainter-only) — reference PNGs via
  `tools/render_instrument.py`, so the twin gets real renders to
  match, unlike the GL-locked SVS.

## 9. Performance budget (Pi 5, alongside the SVS)

- Target: smooth at 5 Hz map refresh (position interpolation may
  drive up to 10 Hz); the map must never steal the SVS's frame
  budget: collect work rides the SAME shared collect slot the SVS
  collectors use, so the two instruments serialise instead of
  stacking GIL bursts.
- Terrain tile render: <100 ms/tile on the worker, amortised by LRU;
  pan/zoom shows cached tiles immediately, refines async.
- Vector layers: <5 ms paint at 200 features on-screen; declutter
  keeps N bounded.
- Memory: tile cache capped (~150 MB), navaids/airports queries
  windowed by view.

### 9.1 Gesture benchmark harness (MP7) JSON schema

`tools/bench_map_gestures.py` (briefs/map_gesture_perf_plan.md section 4,
pyEfis #98) builds a real `MovingMap` offscreen against the mock FIX db
`conftest.py` uses for the unit tests and drives it through a named
scenario (`pinch_out`, `pinch_in`, `rotate`, `pan`, `ladder`, or `all`),
pumping the Qt event loop at 1 kHz so the widget's own gesture gating
(MP1), worker publication (MP2), frame clock (MP3) and MP6 perf counters
all run as they would live. `pinch_out`/`pinch_in`'s bounds default to the
brief's own 10/160 NM but take `--pinch-lo-nm`/`--pinch-hi-nm` overrides
(AER-1216) to probe ranges past the ladder top without inventing a second
scenario -- the result still conforms to this schema, `params.range_to_nm`
just reads the override. Output is always a JSON **array** (one
element per scenario run, so `--scenario all` and a single `--scenario
pinch_out` share one schema) written to `--out` or stdout; progress/
summary lines go to stderr so stdout stays pipeable. Each element:

```jsonc
{
  "schema_version": 3,
  "timestamp": "2026-09-27T18:04:11.203841+00:00",  // UTC, datetime.now(timezone.utc).isoformat()
  "rev": "b4d3349",            // git short SHA, "" outside a checkout
  "host": "beelinkpyefis",     // socket.gethostname()
  "scenario": "pinch_out",
  "widget": {"w": 650, "h": 1040},
  "lat": 35.8, "lon": -78.8,
  "water_max_vertices": 1024,  // the --water-max-vertices cap in force for this run
  "duration_s": 6.48,          // wall-clock time the scenario itself took
  "params": {"range_from_nm": 10.0, "range_to_nm": 160.0,
             "range_actual_nm": 160.0, "events": 90, "event_hz": 60.0,
             "hold_s": 5.0},   // scenario-specific inputs, for repro;
                              // range_actual_nm is on rotate/pan/ladder too
                              // (v2) -- the widget's range_nm at scenario
                              // end, unchanged by rotate/pan, walked to the
                              // ladder's last rung by ladder
  "counters": {                // MapPerfStats.snapshot() -- every MP6 counter
    "frames_painted": 50,
    "paint_ms": {"p50": 0.7, "p95": 1.0, "max": 5.5, "count": 50},
    "layers": {                // keyed by layer id; a layer with no jobs
      "terrain": {"jobs_requested": 1, "jobs_started": 1,
                  "jobs_published": 1, "jobs_superseded": 0,
                  "last_render_ms": 12.3, "max_render_ms": 12.3}
                              // the 4 job-lifecycle counts are a DELTA
                              // across just this scenario (AER-2207) --
                              // MapPerfStats itself keeps them cumulative
                              // for the widget's whole lifetime, but
                              // run_scenario() subtracts back out its own
                              // one-time construction warm-up render so
                              // it isn't counted as the scenario's own.
                              // last_render_ms/max_render_ms are latest/
                              // max-observed, not counts, so they are not
                              // deltaed.
    },                        // (omitted entirely) never appears here
    "water": {"polygons_before": 0, "vertices_before": 0,
              "polygons_after": 0, "vertices_after": 0,
              "qpointf_count": 0},
    "settle_latency_ms": 97.0, // null if no gesture completed a settle
    "probe": {"p50_ms": 10.7, "p95_ms": 10.8, "max_ms": 11.0,
              "count": 256, "over_count": 0,
              "starved_ms": 3.2, "window_ms": 1503.4, "ticks": 150}
                              // count is RING OCCUPANCY, capped at
                              // RING_SIZE=256 (map/perf.py) -- NOT a
                              // tick count. p50/p95/max_ms are computed
                              // over only this trailing ring, so once it
                              // saturates (~2.6 s at the 10 ms tick
                              // period) they are blind to anything
                              // earlier in a longer run; do not cite
                              // them as run-length evidence (AER-2241,
                              // oracle_gate.md reading rules 3-4).
                              // over_count accumulates for the WHOLE
                              // run -- the only p50/p95/max-family field
                              // it is sound to gate on. ticks (v3,
                              // AER-2240) is the honest tick count,
                              // uncapped. starved_ms/window_ms (v3) are
                              // GuiProbe's own O(1) accumulators --
                              // starved_ms sums max(0, gap_ms -
                              // interval_ms) per tick, window_ms sums
                              // gap_ms itself -- so starved_ms /
                              // window_ms is section 5's "GUI-thread
                              // starved <= 10% of the gesture window"
                              // ratio, exactly. ticks/starved_ms/
                              // window_ms are reported here scoped to
                              // the INTERACTION (gesture-bracket start
                              // to settle complete, or to the last
                              // gesture event if no settle lands), not
                              // the whole scenario -- pinch_out's 5 s
                              // deliberate idle hold after the gesture
                              // would otherwise dilute a real stall by
                              // ~4.3x. p50_ms/p95_ms/max_ms/count/
                              // over_count are unchanged: still
                              // whole-scenario cumulative, per the rule
                              // above.
  },
  "summary": "pinch_out: 6.48s, 50 paints (p50=0.7 p95=1.0 max=5.5 ms), "
             "settle=97ms, gui gap p95=10.8ms max=11.0ms >50ms=0; "
             "terrain req=1 pub=1 superseded=0"
}
```

**v1 -> v2 (AER-2225):** added `timestamp`, `water_max_vertices`, and
`params.range_actual_nm` on `rotate`/`pan`/`ladder`. The nine
`schema_version: 1` lines already committed to `makerplane/perf/
map_gestures.jsonl` are not rewritten; a consumer that reads a v1 line
sees those three fields simply absent, which MP9b's judge treats as a
bound rather than a zero.

**v2 -> v3 (AER-2240):** added `counters.probe.starved_ms`/`window_ms`/
`ticks`, scoped to the interaction window described above. Additive
only, per-metric (AER-2233's comparability ruling), so every existing
v1/v2 field and trend stays intact; a consumer reading a pre-v3 line
sees the three fields simply absent.

`--budget <path>` loads a JSON map of `{scenario: [{"path": "a.b.c",
"max": x} | {"min": x}, ...]}`, evaluates each dotted `path` against that
scenario's `counters` (e.g. `"layers.terrain.jobs_requested"`,
`"settle_latency_ms"`, `"probe.over_count"`), and exits non-zero if any
bound is violated (a `path` absent from a run -- e.g. a layer with no
data configured -- is skipped with a warning, not a failure). **Never
gate on `probe.p95_ms`/`probe.max_ms`** -- they are computed over
`GuiProbe`'s `RING_SIZE=256` trailing ring, which saturates in ~2.6 s at
the 10 ms tick period regardless of how long the scenario ran, so on
anything longer than a few seconds they are blind to a stall that has
already scrolled out of the ring (AER-2241, oracle_gate.md reading
rules 3-4); `probe.over_count` accumulates for the whole run and is the
sound field.
`tests/tools/test_bench_map_gestures.py::test_no_shipped_budget_cites_probe_percentile_bounds`
walks every file under `tools/budgets/` and fails the suite if either
path is cited again. Example budgets file matching the acceptance table
in section 5 of the brief:

```json
{
  "pinch_out": [
    {"path": "layers.terrain.jobs_requested", "max": 1},
    {"path": "layers.terrain.jobs_superseded", "max": 0},
    {"path": "settle_latency_ms", "max": 600},
    {"path": "probe.over_count", "max": 0}
  ]
}
```

`rotate`'s paint-count bound is NOT a `--budget` row: the withdrawn
`{"path": "frames_painted", "max": 90}` (AER-1121) was `30 Hz * 3.0 s`
restated as arithmetic, and a healthy tree paints ~93 in ~2.984 s --
computed from the measured sweep length, not a fixed constant. The live
assertion is
`tests/perf/test_map_gestures.py::test_rotate_sweep_paints_are_bounded_by_the_frame_clock`,
which derives its bound from the clock and the measured sweep duration
instead of hard-coding 90.

### 9.2 Moving-position mode (AER-679) JSON schema

`tools/bench_map_gestures.py --moving-position` (briefs/
map_gesture_perf_plan.md section 5, AER-679) drives LAT/LONG continuously
at `--gs`/`--heading`/`--position-hz` for `--duration` seconds, instead of
running a static `--scenario` -- every gesture scenario above pins LAT/
LONG, a regime AER-677 found the aircraft is never actually in (the SVS
frame gap collapses from ~25 ms to ~699 ms only once real position motion
is driven). One result record, appended to the same JSON array the
gesture scenarios use (`"scenario": "moving_position"`):

```jsonc
{
  "schema_version": 1,
  "rev": "b4d3349", "host": "beelinkpyefis",
  "scenario": "moving_position",
  "target": "both",              // "map" | "svs" | "both"
  "widget": {"w": 650, "h": 1040},
  "lat": 35.8, "lon": -78.8,
  "duration_s": 40.02,
  "params": {"gs_kt": 130.0, "heading_deg": 280.0,
             "position_hz": 20.0, "duration_s": 40.0},
  "counters": {
    "svs": {                     // present when --target is svs|both
      "frame_gap_ms": {"p50": 24.1, "p95": 698.9, "p99": 701.2,
                       "max": 705.0, "count": 799},
      "frame_total_ms": {"p50": 5.9, "p95": 6.8, "p99": 7.4,
                         "max": 9.1, "count": 799},
      "collectors": {           // hit/miss per SVS collector cache
        "water": {"hit": 40, "miss": 759, "hit_rate": 0.05},
        "highways": {"hit": 612, "miss": 187, "hit_rate": 0.766},
        "obstacles": {"hit": 799, "miss": 0, "hit_rate": 1.0},
        "airports": {"hit": 799, "miss": 0, "hit_rate": 1.0}
      }
    },
    "map": {                     // present when --target is map|both;
                                 // every MP6 counter (see 9.1) plus:
      "frame_gap_ms": {"p50": 30.1, "p95": 33.5, "p99": 40.0,
                       "max": 55.2, "count": 799},
      "frames_painted": 799, "paint_ms": {...}, "layers": {...},
      "water": {...}, "settle_latency_ms": null, "probe": {...}
    }
  },
  "summary": "moving_position: 40.0s @ 130 kt hdg 280, 20 Hz -- "
             "svs gap p50=24.1 p95=698.9 p99=701.2 max=705.0 ms (n=799); "
             "map gap p50=30.1 p95=33.5 p99=40.0 max=55.2 ms (n=799)",
  "caveat": "the 20 Hz LAT/LONG bus writer driving this run is itself "
           "Python load, comparable to X-Plane's own update rate but "
           "not present in a pure-pyEfis idle measurement -- read these "
           "numbers as \"pyEfis under motion comparable to X-Plane,\" "
           "not a pure-pyEfis figure (AER-677)."
}
```

`frame_gap_ms`/`frame_total_ms` are the SVS analogue of
`ai/svs.py`'s own `frame.gap_between_svs`/`frame.svs_total` perf-log
lines, captured from OUTSIDE the renderer (that profiler has no public,
non-self-clearing read API -- see `_install_svs_hooks`'s docstring) so no
production code changes were needed. `collectors` distinguishes "renderer
slow" (`frame_total_ms` high) from "renderer starved" (`frame_gap_ms`
high while `frame_total_ms` stays low and collector `miss` counts are
high) -- the exact distinction that diagnosed AER-677. A collector
"miss" means that call started a new background collect-worker thread
(the only event that puts new GIL-held work in flight under this
architecture); anything else -- an exact cache hit, or promoting an
already-finished worker's result -- is a "hit," since both cost ~0 on the
render thread.

**Pass threshold: `svs.frame_gap_ms.p95 <= 50`; `map.probe.over_count <= 0`.**
(AER-1082, narrowing AER-679's original shared bound; SVS provenance
corrected by AER-1086; map bound corrected from `probe.p95_ms` to
`probe.over_count` by AER-2241 -- see below.) `50` is
`PROBE_GAP_WARN_MS` in `map/perf.py` -- the project's own existing
GUI-thread-stall gate (MP6), and `over_count` is how many ticks crossed
it. For SVS,
`frame_gap_ms.p95` IS that gate: SVS redraws on its own frame clock, so
a stalled render thread shows up directly as an inflated paint-to-paint
gap. The bar was originally justified by an AER-677 measurement of
"healthy SVS gap ~25 ms (40 fps)" -- that figure came from the
DEMO-contaminated era (bench demo pattern sweeping ALT continuously
with LAT/LONG pinned, so the widget repainted on its own frame clock
with no position-driven collector load), the same set of numbers
AER-677 itself retired, so it was never a valid baseline for a gate
meant to cover position-driven motion.

AER-1086 re-measured on healthy current `dev` using this harness's own
`--moving-position --target svs` mode (130 kt/280 deg/20 Hz, 41 s): p50
33.0 / p95 34.0 / p99 34.9 / max 35.6 ms, with collector hit rates
>99% and `frame_total_ms` staying ~4.6-5.0 ms (render itself is cheap,
not starved). Note this requires a real GL context -- the `offscreen`
Qt platform cannot create a `QOpenGLWidget` at all (`SVS: OpenGL draw
failed ... no current GL context`); run with `QT_QPA_PLATFORM=xcb` and
`DISPLAY` pointed at the bench's existing X server instead (GLX
tolerates a second concurrent client fine; no need to stop the live
`pyefis.service`). This measurement also settles AER-1086's suspected
"floored at the drive period" mechanism: SVS repaints on its own
free-running 30 fps `QTimer` (`ai/__init__.py`'s `set_frame_rate`,
default 30), not on position change, so the ~33 ms gap tracks that
timer's nominal 33.3 ms period regardless of the 20 Hz position-drive
rate. 50 ms keeps clean margin (~16 ms, ~32%) above this real healthy
baseline and two orders of magnitude below AER-677's ~699 ms
(1.4 fps) reproduced defect.

The map does NOT gate on `frame_gap_ms.p95`. AER-692 found the map's
paint-to-paint gap is dominated by pose-quantization arithmetic, not
render health: at 10 NM half-range on a 1040 px widget one screen pixel
is ~35.6 m, and at 130 kt it takes ~266 ms to move the half-pixel the
pose gate requires before a repaint is even requested, plus up to one
10 Hz frame-clock period on top -- so a correctly-behaving map reads
~205 ms p50 / ~292 ms p95 in that scenario, comfortably over a 50 ms
bound with every layer a structural no-op. A bound that is always red
for defect-free code isn't a gate. `frame_gap_ms` is still reported for
`map` (a recorded observable, useful for eyeballing update cadence) but
nothing budgets on it.

Instead the map is gated on `probe.over_count` -- `MapPerfStats`'s
`GuiProbe`, a QTimer on the GUI thread measuring its own tick-to-tick
wall-clock gap against its 10 ms period (`map/perf.py`). Because it
free-runs independently of paint/pose gating, it is the objective
GIL-starvation detector: any worker (map or SVS) holding the GIL long
enough to matter shows up here regardless of what triggered it, and it
is blind to the quantization effect above. In the AER-692 run that read
205 ms of `frame_gap_ms`, `probe` read p50 9.7 / p95 10.9 / max 13.6 ms
(`over_count` 0) -- confirming that run's ~300 ms map cadence was
arithmetic, not a stall.

**Gate on `over_count`, not `p95_ms`/`max_ms` (AER-2241).** `probe`'s
`p50_ms`/`p95_ms`/`max_ms` are computed over `_Ring(maxlen=RING_SIZE)`,
`RING_SIZE = 256`, while `over_count` increments on every tick since the
probe started. At the 10 ms tick period the ring saturates in ~2.6 s
regardless of run length -- `counters.probe.count` reads exactly 256 on
every recorded moving-position run, confirming it is always full. On
the moving-position scenario's ~41 s duration that trailing window is
only ~6% of the run: a GIL stall anywhere in the earlier ~38 s has
already scrolled out of the ring by the time the run ends, leaving
`p95_ms`/`max_ms` untouched and the gate reads a false pass
(oracle_gate.md reading rules 3-4: `probe.p95_ms`/`probe.max_ms` are
non-citable on any scenario for exactly this reason). `over_count` has
no such window -- it is evidence about the whole run, so it is the only
probe field a budget should gate on. See
`tools/budgets/moving_position.json` for the shipped `--budget` file
encoding both thresholds, and
`tests/tools/test_bench_map_gestures.py::test_no_shipped_budget_cites_probe_percentile_bounds`
for the guard that keeps a `p95_ms`/`max_ms` bound from coming back.

## 10. Phases

- **A — skeleton**: widget + MapTransform + ownship + range rings
  layer + range/orient actions; factory/schema/twin; offscreen
  renders. (The provider model proves out with the trivial layer.)
- **B — terrain**: TileCache + mip hypsometric/hillshade tiles, LRU,
  caution mode.
- **C — airports**: sectional symbols from airport_db + declutter;
  tower data added to the airports pack build (makerplane-data).
- **D — navaids/fixes/airways**: the new navaids.sqlite pack
  (makerplane-data cyclical pipeline) + the two vector layers.
- **E — controls polish**: legend chip, layer menu UX with the real
  controller hardware.
- Each phase ships behind the standard two-repo pipeline (factory ->
  schema -> R2 -> twin) and lands on the Pi for flight eval.

## 11. Decisions (Bill, 2026-07-05)

1. **Split-screen**: expected down the road; since the widget is
   freely placeable/sizable in the configurator, split layouts come
   for free — no special casing, just don't assume full-screen.
2. **Orientation**: configurator property (`orientation`,
   track_up/north_up — pilots fight endlessly; we don't pick sides).
   Boot default track_up.
3. **Pack growth approved** (TWR for tower coloring; more packs
   expected generally).
4. **Range ladder**: configurable property (`range_ladder`, comma
   list; default 2,5,10,20,40,80,160).
5. **Terrain default**: configurator property; default `relief`.

Development branch: `moving-map` (off display-changes).
