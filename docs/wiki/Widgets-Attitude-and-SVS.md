# Attitude & SVS

The attitude display, with or without synthetic vision. What it shows and how
to read it is on [Attitude and Synthetic Vision](Attitude-and-Synthetic-Vision);
this page is the full option list and the data the terrain needs. Each table
is generated from pyEFIS's instrument registry; see
[Widget Reference](Widget-Reference#how-to-read-these-pages).

| `type:` | What it is |
|---|---|
| `virtual_vfr` | The attitude display with synthetic-vision terrain, as a configurator panel uses it. |
| `atitude_indicator` | The attitude display alone. |

The type name `atitude_indicator` is spelt with one `t`, and must be written
that way.

---

## `virtual_vfr`

<!-- generated:virtual_vfr -->

**Virtual VFR / Synthetic Vision** · palette category `attitude`

How it reads and flies: [Attitude and Synthetic Vision](Attitude-and-Synthetic-Vision).

FIX keys it reads by default: `PITCH`, `LAT`, `LONG`, `TALT`, `ROLL`, `ALAT`, `TAS`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `aircraft_symbol` | Aircraft symbol | `classic` | `classic`, `garmin`, `brackets`, `none` | classic split-wing bars + dot; garmin G3X-style two-tone bat wing + horizon barbs; brackets GRT-style L-brackets; none hides the symbol (SVS-as-background) (g1000/gi275 remain accepted in YAML for back-compat) |
| `symbol_color` | Symbol colour | `#ffff00` | colour | colour of the fixed aircraft reference symbol |
| `symbol_scale` | Symbol scale | `1` | 0.3 to 3, step 0.05 | multiplies the reference symbol size -- wingspan and proportions together (1 = standard) |
| `horizon_position` | Horizon position (% up) | `50` | 40 to 80, step 1 | 50 = centred (default); ~67 = two-thirds up the screen |
| `preview_scene` | Preview scene (editor) | `mountains` | `mountains`, `approach`, `final` | which stylised backdrop the editor twin shows (preview only; the device renders real terrain) |
| `show_fpm` | Flight-path marker | on | on / off | GPS flight-path marker (needs VS/GS/TRACK/HEAD) |
| `pitchDegreesShown` | Pitch field of view (deg) | `30` |  | total vertical pitch span shown (30 is the default on the synthetic-vision view, 50 on the Attitude Indicator). Terrain is drawn true to shape at 30; above 30 it keeps its width and loses height (75% at 40, 60% at 50). The terrain's view width comes from the widget's width and height, not from this setting |
| `minorDiv` | Minor division (deg) | `1` |  | pitch interval between the smallest ladder ticks |
| `majorDiv` | Major division (deg) | `5` |  | pitch interval between the longer ladder ticks |
| `numberedDiv` | Numbered division (deg) | `10` |  | pitch interval at which ladder lines get a number |
| `visiblePitchAngle` | Pitch label range (deg) | `15` |  | ladder marks fade out beyond this from current pitch |
| `pitchOpacity` | Pitch ladder opacity | `0.6` | 0 to 1 | pitch-ladder opacity (0 = invisible, 1 = solid) |
| `bankOpacity` | Bank display opacity | `1` | 0 to 1 | bank scale, roll pointer, standard-rate diamonds and slip/skid ball together (0 = hidden, 1 = solid) |
| `horizonOpacity` | Horizon line opacity | `1` | 0 to 1 | the white zero-pitch reference line (0 = hidden, 1 = solid) |
| `tick_autoscale` | Auto-scale tick widths to font | on | on / off | off = use the explicit tick-width / bank-size pixels below |
| `minorDivWidth` | Minor tick width (px) | `10` |  | length of the minor pitch ticks (auto-scale off) |
| `majorDivWidth` | Major tick width (px) | `40` |  | length of the major pitch ticks (auto-scale off) |
| `numberedDivWidth` | Numbered tick width (px) | `50` |  | length of the numbered pitch ticks (auto-scale off) |
| `drawBankMarkers` | Standard-rate bank markers | on | on / off | show the bank-angle tick arc across the top |
| `bankAngleMaximum` | Max indicated bank (deg) | `25` |  | largest bank angle marked on the bank arc |
| `excessiveBankDeg` | Excessive-bank caution (deg) | `60` | 30 to 65, step 1 | the bank scale and pointer turn amber past this bank; set it above the steepest turn this aircraft is flown in on purpose (60 clears the 45 and 50 deg steep turns) |
| `bankBugTolerance` | Bank bug tolerance (+/- deg) | `5` | 1 to 10, step 1 | half-width of the cyan band around the target-bank bug (BANKBUG); the ACS steep turns are flown to +/-5 |
| `touch_edit` | Touch to set bank bug | on | on / off | touch the bank scale, then turn the knob to set the target-bank bug (BANKBUG) in 5 deg steps, from off up to 60 or the excessive-bank caution if lower; push or the timeout ends the edit |
| `bankMarkSize` | Bank tick size (px) | `10` |  | length of the bank-arc ticks (auto-scale off) |
| `bank_position` | Bank scale position (%) | `50` | 0 to 100 | vertical position of the bank-arc centre, percent up from the bottom (50 = centred, the classic look); the whole cluster incl. pointer and slip ball moves with it |
| `bank_radius` | Bank scale radius (% height) | `33.333` | 10 to 60, step 0.1 | radius of the bank arc as a percent of widget height (33.3 = the classic height/3); an explicit bankAngleRadius px in YAML overrides it |
| `fd_style` | Flight director style | `single_cue` | `single_cue`, `cross_pointer`, `off` | single_cue: a magenta command chevron the aircraft symbol flies into; cross_pointer: separate pitch and roll bars; off: no flight director. Drawn only while FDENG is on and FDPITCH/FDROLL are current |
| `pitch_ladder_avoid_bank` | Ladder stops below bank arc | off | on / off | G1000-style declutter: the ladder climbs into the bank arch but stops below the slip/skid ball |
| `horizon_heading_marks` | Horizon heading marks | off | on / off | tick marks + labels for compass heading along the horizon |
| `horizon_heading_interval` | Heading tick interval (deg) | `10` | 1 to 45, step 1 | degrees of heading between the horizon ticks |
| `horizon_heading_label_interval` | Heading label interval (deg) | `20` | 5 to 90, step 5 | degrees of heading between the numeric labels |
| `horizon_heading_tick_length` | Heading tick length (px) | `5` | 1 to 30, step 1 | length of the horizon heading ticks (px) |
| `horizon_heading_color` | Heading mark colour | `#ffffff` | colour | colour of the horizon heading ticks and labels |
| `svs_enabled` | Synthetic vision enabled | off | on / off | master on/off (rendered on the device; not shown in the editor preview). Off shows the plain sky/ground attitude view |
| `svs_tile_path` | Terrain tile path | empty |  | SRTM3 HGT tile directory on the device |
| `svs_range_nm` | Range (NM) | `50` |  | (rendered on the device; not shown in the editor preview) |
| `svs_auto_range` | Auto range by altitude | on | on / off | (rendered on the device; not shown in the editor preview) |
| `svs_min_range_nm` | Min auto range (NM) | `8` |  | (rendered on the device; not shown in the editor preview) |
| `svs_palette` | Terrain palette | `clearance` | `clearance`, `subdued`, `high_contrast` | clearance-band colour scheme (rendered on the device; not shown in the editor preview) |
| `svs_terrain_shading` | Terrain shading | `relief` | `relief`, `clearance` | relief = the moving map's elevation colours, with amber, red and magenta only where clearance is low; clearance = every patch coloured by its clearance (rendered on the device; not shown in the editor preview) |
| `svs_scene_palette` | Scene palette | `day` | `day`, `night` | night = a dark sky and darker terrain, water and roads for night flying; the terrain alert colours do not change |
| `svs_follow_dimmer` | Scene follows panel dimmer | on | on / off | the panel dimmer (DIM) also dims the sky, terrain, water and roads; the terrain alert colours stay at full brightness |
| `svs_clearance_green_ft` | Safe clearance (ft) | `1000` |  | amber below this height over terrain (green at/above it under clearance shading) |
| `svs_clearance_yellow_ft` | Caution clearance (ft) | `500` |  | amber above this; red below |
| `svs_terrain_grid` | Terrain grid | `0.35` | 0 to 1 | (rendered on the device; not shown in the editor preview) |
| `svs_terrain_texture` | Terrain texture | `0.35` | 0 to 1 | (rendered on the device; not shown in the editor preview) |
| `svs_safe_gradient` | Safe-band gradient | on | on / off | (rendered on the device; not shown in the editor preview) |
| `svs_earth_curvature` | Earth curvature | on | on / off | (rendered on the device; not shown in the editor preview) |
| `svs_haze` | Distance haze | on | on / off | (rendered on the device; not shown in the editor preview) |
| `svs_haze_distance_nm` | Haze distance (NM) | `40` |  | (rendered on the device; not shown in the editor preview) |
| `svs_nasr_db_path` | Airport db path | empty |  | NASR airports.sqlite on the device: runways, PAPI and airport flags (the moving map's nasr_db_path) |
| `svs_airport_provider_dir` | Airport provider packs dir | empty |  | directory of extra airport packs, found automatically (the moving map's airport_provider_dir) |
| `svs_dof_db_path` | Obstacle DB path | empty |  | FAA DOF database on the device (optional) |
| `svs_water_db_path` | Water DB path | empty |  | water-polygon database on the device (optional) |
| `svs_highway_db_path` | Highway DB path | empty |  | highway database on the device (optional) |
| `svs_road_color` | Road colour | `#535353` | colour | ribbon fill colour (rendered on the device; not shown in the editor preview) |
| `svs_road_casing_color` | Road casing colour | `#4a4a4a` | colour | darker outline drawn under the fill (rendered on the device; not shown in the editor preview) |
| `svs_road_casing_m` | Road casing width (m) | `2.5` | 0 to 20 | casing half-width add-on over the class width (rendered on the device; not shown in the editor preview) |
| `svs_road_min_px` | Road minimum width (px) | `1.5` | 0.5 to 10, step 0.1 | screen-space floor so distant ribbons never drop below this many pixels wide (rendered on the device; not shown in the editor preview) |
| `svs_road_subdivide_m` | Road subdivide length (m) | `150` | 20 to 1000 | segments longer than this, within subdivide range, are split so the ribbon follows rolling terrain (rendered on the device; not shown in the editor preview) |
| `svs_road_subdivide_nm` | Road subdivide range (NM) | `4` | 0 to 20 | subdivision only applies this close to the aircraft (rendered on the device; not shown in the editor preview) |
| `svs_road_lift_ft` | Road lift (ft) | `2` | 0 to 50 | height above sampled terrain the ribbon is drawn at (rendered on the device; not shown in the editor preview) |
| `svs_road_max_vertices` | Road vertex cap | `400000` | 10000 to 1000000 | hard cap on extruded vertices per array (casing/fill each); over the cap, far-tier ramps are dropped first, then far-tier trunks (rendered on the device; not shown in the editor preview) |
| `svs_papi` | PAPI lights | on | on / off | draw the installed PAPI at its published glide path angle and side, from the NASR airports pack (only where one is installed) (rendered on the device; not shown in the editor preview) |
| `svs_traffic` | Traffic | on | on / off | draw ADS-B traffic from the TFC block in the scene, with the moving map's symbols, relative-altitude tag and climb/descent arrow; never hidden by terrain (rendered on the device; not shown in the editor preview) |
| `svs_traffic_range_nm` | Traffic range (NM) | `10` | 1 to 50 | targets farther than this are left to the map (rendered on the device; not shown in the editor preview) |
| `svs_perf_log` | Perf: log summary | off | on / off | print an SVS per-frame profiler summary every 2s (collector/draw timings) to the log -- mirrors map_perf_log. Dev/bench diagnostic; off by default (rendered on the device; not shown in the editor preview) |
| `encoder_order` | Knob order | unset | step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

Synthetic vision draws only with **Synthetic vision enabled** on. With it off,
the instrument shows the plain sky/ground attitude. (The legacy CIFP Virtual
VFR overlay it used to fall back to has been removed.)

### Pitch field of view and the terrain

`pitchDegreesShown` sets the degrees of pitch from the top of the widget to
the bottom. It defaults to 30 here and to 50 on `atitude_indicator`, and
`visiblePitchAngle` defaults to half of it. The terrain takes its vertical scale from it, so the terrain stays
on the ladder's degree marks, but its horizontal scale is fixed at the one a
setting of 30 gives. So at 30 the terrain is drawn at its true shape, and above
30 it keeps its width and loses height:

| `pitchDegreesShown` | Terrain height, against its true shape |
|---|---|
| 30 (`virtual_vfr` default) | 100% |
| 40 | 75% |
| 50 (`atitude_indicator` default) | 60% |
| 60 | 50% |

The width of the terrain view comes from the widget's shape, not from this
option: `2 x atan(width / (3.82 x height))` degrees, so 47 degrees for an
800 x 480 widget and 34 degrees for 1248 x 1080. At 30 the horizon line
leaves the glass, and the unusual-attitude cue comes on, at 9.5 degrees nose
down and 19.6 nose up with the horizon 68% up, or 14.7 degrees either way
centred (15.6 and 30.7, and 23.6, at 50). More on the trade:
[Pitch field of view and the terrain](Attitude-and-Synthetic-Vision#pitch-field-of-view-and-the-terrain).

### How the terrain options reach the renderer

The configurator writes the terrain options flat, each with an `svs_` prefix.
pyEFIS strips the prefix and lays them over any nested `svs:` block, so a flat
option wins over the same key in `svs:`. Some renderer keys are not in the
configurator's list and can only be set in the `svs:` block:

| `svs:` key | Default | What it does |
|---|---|---|
| `paved_only` | `true` | Draw only paved runways. |
| `airport_proximity_nm` | `5` | Within this distance of an airport, low terrain gets no amber or red band; 0 turns this off. |
| `airport_gate_agl_ft` | `400` | How far above field elevation that rule reaches. |
| `obstacle_min_agl_ft` | `200` | Shortest obstacle drawn. |
| `detail_distance_nm` | `3` | Runways closer than this get their markings. |
| `papi_range_nm` | `5` | How far away a PAPI is drawn. |
| `road_widths_m` | see below | Road width per road class, in metres per carriageway. |
| `water_max_vertices` | the pack's default | Vertex cap per water polygon. |
| `heightmap_max_px` | `4096` | Largest terrain texture. |
| `msaa_samples` | `2` | Anti-aliasing samples. |
| `frame_rate` | `30` | Terrain frame rate, 5 to 60. |

`road_widths_m` defaults: motorway 16, trunk 13, primary 11, secondary 8, motorway
and trunk links 7, primary and secondary links 6; any other class 7. Override
any subset, for example `road_widths_m: {motorway: 18}`. A dual carriageway is
two ways, each drawn at its own width.

Any data path that is missing or unreadable drops that layer; the rest still
draws.

### PAPI

A PAPI is drawn only where the airports pack lists one (`P2L`, `P2R`, `P4L` or
`P4R`) with a published glide path angle; pyEFIS never assumes 3 degrees. The
row sits on its published side, abeam the 1,000 ft aiming point, 50 ft outside
the runway edge. The boxes are set as FAA AC 150/5340-30 describes: a 4-box row
at the published angle +30', +10', -10' and -30' from the runway outward, a
2-box row at +/-15'. It shows within the PAPI's +/-10 degree azimuth coverage,
within `papi_range_nm`, ahead of the nose and not behind terrain. VASI and
other systems are not drawn. The PAPI does not write `GSI`.

### Example

The bench panel's attitude display, trimmed:

```yaml
- type: virtual_vfr
  row: 0
  column: 0
  span: {rows: 110, columns: 130}
  options:
    aircraft_symbol: garmin
    horizon_position: 68
    svs_enabled: true
    svs_clearance_green_ft: 2500
    svs_clearance_yellow_ft: 1500
    svs_tile_path: /data/makerplane-data/terrain/tiles
    svs_water_db_path: /data/makerplane-data/water/current/water.sqlite
    svs_highway_db_path: /data/makerplane-data/highways/current/highways.sqlite
    svs_dof_db_path: /data/makerplane-data/obstacles/current/obstacles.sqlite
    svs:
      nasr_db_path: /data/makerplane-data/navdata/current/airports.sqlite
      airport_provider_dir: /data/makerplane-data/airports
```

Terrain is always drawn filled; the old **Fill terrain** option was removed because no wireframe
mode exists ([#395](https://github.com/billmallard/pyEfis/issues/395)). A saved
screen that still carries `svs_terrain_fill` loads normally and the key is
ignored.

### FIX keys

| Key | Used for |
|---|---|
| `PITCH`, `ROLL` | Attitude (pitch held to +/-90, roll to +/-180). |
| `ALAT` | The slip indicator (held to +/-0.3 g). |
| `TAS` | The standard-rate marks. |
| `LAT`, `LONG`, `TALT` | Where the terrain is drawn from; `TALT` is the GPS altitude, never the altimeter, so the baro setting does not move the terrain. Old, bad, failed or missing: no terrain, and `SVS UNAVAIL`. |
| `HEAD`, `MAGVAR` | Which way the terrain faces, and the horizon heading marks. A bad or failed `MAGVAR` removes the terrain and shows `SVS UNAVAIL`; an old one is still used. |
| `VS`, `GS`, `TRACK`, `VPATH` | The flight path marker. `VPATH` is used only while it is current; otherwise the angle comes from `VS` against `GS`. |
| `AOA` and its `Warn` aux | The pitch-limit indicator, drawn `Warn` minus `AOA` degrees above the aircraft symbol when that is 8 or less. Old, bad, failed, missing, or no `Warn`: not drawn. |
| `FDENG`, `FDPITCH`, `FDROLL` | The [flight director](Attitude-and-Synthetic-Vision#flight-director), drawn only while `FDENG` is on and all three are current. |

Any of `PITCH`, `ROLL`, `ALAT` or `TAS` bad turns the sky grey; any failed or
old shows a dark grey display with a red `XXX`.

---

## `atitude_indicator`

The same attitude symbology on a square face, without terrain.

![Attitude indicator](../images/atitude_indicator.png)

<!-- generated:atitude_indicator -->

**Attitude Indicator** · palette category `attitude`

How it reads and flies: [Attitude and Synthetic Vision](Attitude-and-Synthetic-Vision).

FIX keys it reads by default: `PITCH`, `ROLL`, `ALAT`, `TAS`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `aircraft_symbol` | Aircraft symbol | `classic` | `classic`, `garmin`, `brackets`, `none` | classic split-wing bars + dot; garmin G3X-style two-tone bat wing + horizon barbs; brackets GRT-style L-brackets; none hides the symbol (SVS-as-background) (g1000/gi275 remain accepted in YAML for back-compat) |
| `symbol_color` | Symbol colour | `#ffff00` | colour | colour of the fixed aircraft reference symbol |
| `symbol_scale` | Symbol scale | `1` | 0.3 to 3, step 0.05 | multiplies the reference symbol size -- wingspan and proportions together (1 = standard) |
| `show_fpm` | Flight-path marker | on | on / off | GPS flight-path marker (needs VS/GS/TRACK/HEAD) |
| `pitchDegreesShown` | Pitch field of view (deg) | `50` |  | total vertical pitch span shown (30 is the default on the synthetic-vision view, 50 on the Attitude Indicator). Terrain is drawn true to shape at 30; above 30 it keeps its width and loses height (75% at 40, 60% at 50). The terrain's view width comes from the widget's width and height, not from this setting |
| `minorDiv` | Minor division (deg) | `1` |  | pitch interval between the smallest ladder ticks |
| `majorDiv` | Major division (deg) | `5` |  | pitch interval between the longer ladder ticks |
| `numberedDiv` | Numbered division (deg) | `10` |  | pitch interval at which ladder lines get a number |
| `visiblePitchAngle` | Pitch label range (deg) | `25` |  | ladder marks fade out beyond this from current pitch |
| `pitchOpacity` | Pitch ladder opacity | `0.6` | 0 to 1 | pitch-ladder opacity (0 = invisible, 1 = solid) |
| `bankOpacity` | Bank display opacity | `1` | 0 to 1 | bank scale, roll pointer, standard-rate diamonds and slip/skid ball together (0 = hidden, 1 = solid) |
| `horizonOpacity` | Horizon line opacity | `1` | 0 to 1 | the white zero-pitch reference line (0 = hidden, 1 = solid) |
| `tick_autoscale` | Auto-scale tick widths to font | on | on / off | off = use the explicit tick-width / bank-size pixels below |
| `minorDivWidth` | Minor tick width (px) | `10` |  | length of the minor pitch ticks (auto-scale off) |
| `majorDivWidth` | Major tick width (px) | `40` |  | length of the major pitch ticks (auto-scale off) |
| `numberedDivWidth` | Numbered tick width (px) | `50` |  | length of the numbered pitch ticks (auto-scale off) |
| `drawBankMarkers` | Standard-rate bank markers | on | on / off | show the bank-angle tick arc across the top |
| `bankAngleMaximum` | Max indicated bank (deg) | `25` |  | largest bank angle marked on the bank arc |
| `excessiveBankDeg` | Excessive-bank caution (deg) | `60` | 30 to 65, step 1 | the bank scale and pointer turn amber past this bank; set it above the steepest turn this aircraft is flown in on purpose (60 clears the 45 and 50 deg steep turns) |
| `bankBugTolerance` | Bank bug tolerance (+/- deg) | `5` | 1 to 10, step 1 | half-width of the cyan band around the target-bank bug (BANKBUG); the ACS steep turns are flown to +/-5 |
| `touch_edit` | Touch to set bank bug | on | on / off | touch the bank scale, then turn the knob to set the target-bank bug (BANKBUG) in 5 deg steps, from off up to 60 or the excessive-bank caution if lower; push or the timeout ends the edit |
| `bankMarkSize` | Bank tick size (px) | `10` |  | length of the bank-arc ticks (auto-scale off) |
| `bank_position` | Bank scale position (%) | `50` | 0 to 100 | vertical position of the bank-arc centre, percent up from the bottom (50 = centred, the classic look); the whole cluster incl. pointer and slip ball moves with it |
| `bank_radius` | Bank scale radius (% height) | `33.333` | 10 to 60, step 0.1 | radius of the bank arc as a percent of widget height (33.3 = the classic height/3); an explicit bankAngleRadius px in YAML overrides it |
| `fd_style` | Flight director style | `single_cue` | `single_cue`, `cross_pointer`, `off` | single_cue: a magenta command chevron the aircraft symbol flies into; cross_pointer: separate pitch and roll bars; off: no flight director. Drawn only while FDENG is on and FDPITCH/FDROLL are current |
| `pitch_ladder_avoid_bank` | Ladder stops below bank arc | off | on / off | G1000-style declutter: the ladder climbs into the bank arch but stops below the slip/skid ball |
| `horizon_heading_marks` | Horizon heading marks | off | on / off | tick marks + labels for compass heading along the horizon |
| `horizon_heading_interval` | Heading tick interval (deg) | `10` | 1 to 45, step 1 | degrees of heading between the horizon ticks |
| `horizon_heading_label_interval` | Heading label interval (deg) | `20` | 5 to 90, step 5 | degrees of heading between the numeric labels |
| `horizon_heading_tick_length` | Heading tick length (px) | `5` | 1 to 30, step 1 | length of the horizon heading ticks (px) |
| `horizon_heading_color` | Heading mark colour | `#ffffff` | colour | colour of the horizon heading ticks and labels |
| `encoder_order` | Knob order | unset | step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

It draws terrain only if a nested `svs:` block with `enabled: true` is in its
options; the flat `svs_` options are read by `virtual_vfr` only.
