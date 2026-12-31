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
| `aircraft_symbol` | Aircraft symbol | `classic` | `classic`, `garmin`, `brackets`, `none` | the fixed symbol pitch and bank are read against: classic = split wing bars and a centre dot; garmin = two-tone wings sloping down and out from the centre, with short bars on the horizon; brackets = two L-shaped brackets; none = no symbol, for a view used only as a background |
| `symbol_color` | Symbol colour | `#ffff00` | colour | colour of the fixed aircraft reference symbol in the middle of the display |
| `symbol_scale` | Symbol scale | `1` | 0.3 to 3, step 0.05 | makes the aircraft reference symbol larger or smaller, wingspan and proportions together (1 = standard) |
| `horizon_position` | Horizon position (% up) | `50` | 40 to 80, step 1 | how far up the screen the horizon sits in level flight, in percent from the bottom: 50 = centred, about 67 = two-thirds up, which leaves more ground below for an HSI. Everything on the display moves up together |
| `preview_scene` | Preview scene (editor) | `mountains` | `mountains`, `approach`, `final` | which sample terrain the editor shows behind the instrument while you lay out the panel. The device always draws the real terrain |
| `show_fpm` | Flight-path marker | on | on / off | a circle with wings where the aircraft is actually going, from GPS track and groundspeed and vertical speed; needs VS, GS, TRACK and HEAD |
| `pitchDegreesShown` | Pitch field of view (deg) | `30` | 10 to 90 | how many degrees of pitch fit between the top and bottom of the view: 30 is the default with synthetic vision, 50 on the plain attitude indicator. Terrain is drawn true to shape at 30; above 30 it keeps its width and loses height (75% at 40, 60% at 50) |
| `minorDiv` | Minor division (deg) | `1` | 1 to 90 | degrees of pitch between the shortest pitch ladder marks |
| `majorDiv` | Major division (deg) | `5` | 1 to 90 | degrees of pitch between the longer, unnumbered pitch ladder lines |
| `numberedDiv` | Numbered division (deg) | `10` | 1 to 90 | degrees of pitch between the pitch ladder lines that carry a number |
| `visiblePitchAngle` | Pitch label range (deg) | `15` | 1 to 90 | pitch ladder lines more than this many degrees from the current pitch are hidden; by default half the pitch field of view |
| `pitchOpacity` | Pitch ladder opacity | `0.6` | 0 to 1 | how solid the pitch ladder is drawn over the sky and terrain: 0 = invisible, 1 = solid |
| `bankOpacity` | Bank display opacity | `1` | 0 to 1 | how solid the bank scale, roll pointer, standard-rate marks and slip ball are drawn: 0 = hidden, 1 = solid |
| `horizonOpacity` | Horizon line opacity | `1` | 0 to 1 | how solid the white zero-pitch horizon line is drawn: 0 = hidden, 1 = solid |
| `tick_autoscale` | Auto-scale tick widths to font | on | on / off | on: the pitch ladder marks and bank scale ticks are sized from the text size. Off: they take the tick widths and bank tick size set below |
| `minorDivWidth` | Minor tick width (px) | `10` | 0 to 500 | length of the shortest pitch ladder marks, used only when auto-scale is off |
| `majorDivWidth` | Major tick width (px) | `40` | 0 to 500 | length of the unnumbered pitch ladder lines, used only when auto-scale is off |
| `numberedDivWidth` | Numbered tick width (px) | `50` | 0 to 500 | length of the numbered pitch ladder lines, used only when auto-scale is off |
| `drawBankMarkers` | Standard-rate bank markers | on | on / off | two open diamonds on the bank scale at the bank for a standard-rate turn at the current true airspeed; hidden at an unusual attitude |
| `bankAngleMaximum` | Max indicated bank (deg) | `25` | 0 to 90 | the most bank the standard-rate marks ever show, however fast the aircraft: at 25 they stop moving at about 170 knots true |
| `excessiveBankDeg` | Excessive-bank caution (deg) | `60` | 30 to 65, step 1 | the bank scale and pointer turn amber past this bank; set it above the steepest turn this aircraft is flown in on purpose (60 clears the 45 and 50 deg steep turns) |
| `bankBugTolerance` | Bank bug tolerance (+/- deg) | `5` | 1 to 10, step 1 | half-width of the cyan band around the target-bank bug; the ACS steep turns are flown to +/-5 |
| `touch_edit` | Touch to set bank bug | on | on / off | touch the bank scale, then turn the knob to set the target-bank bug in 5 deg steps, from off up to 60 or the excessive-bank caution if lower; push or the timeout ends the edit |
| `bankMarkSize` | Bank tick size (px) | `10` | 1 to 100 | size of the bank scale ticks and pointers, used only when auto-scale is off |
| `bank_position` | Bank scale position (%) | `50` | 0 to 100 | height of the bank scale's centre, in percent up from the bottom (50 = centred, the classic look); the pointer and slip ball move with it |
| `bank_radius` | Bank scale radius (% height) | `33.333` | 10 to 60, step 0.1 | radius of the bank scale as a percent of the instrument's height (33.3 = the classic third); a radius set in pixels in a hand-written screen file wins over it |
| `fd_style` | Flight director style | `single_cue` | `single_cue`, `cross_pointer`, `off` | single_cue: a magenta command chevron the aircraft symbol flies into; cross_pointer: separate pitch and roll bars; off: no flight director. Drawn only while the autopilot's flight director is on and its commands are current |
| `pitch_ladder_avoid_bank` | Ladder stops below bank arc | off | on / off | on: the pitch ladder reaches up inside the bank scale but stops short of the slip ball, so the two never overlap |
| `horizon_heading_marks` | Horizon heading marks | off | on / off | draws compass heading ticks and numbers along the horizon line, so a heading can be read against the terrain |
| `horizon_heading_interval` | Heading tick interval (deg) | `10` | 1 to 45, step 1 | degrees of heading between the ticks on the horizon line |
| `horizon_heading_label_interval` | Heading label interval (deg) | `20` | 5 to 90, step 5 | degrees of heading between the numbers on the horizon line |
| `horizon_heading_tick_length` | Heading tick length (px) | `5` | 1 to 30, step 1 | how far the heading ticks reach above the horizon line |
| `horizon_heading_color` | Heading mark colour | `#ffffff` | colour | colour of the heading ticks and numbers on the horizon line |
| `svs_enabled` | Synthetic vision enabled | off | on / off | draws terrain, water, runways, obstacles and traffic behind the attitude display; drawn on the device only, not in the editor preview. Off shows the plain sky and ground |
| `svs_tile_path` | Terrain tile path | empty |  | the folder of terrain elevation tiles on the device, the same one the moving map reads. Synthetic vision needs it to draw anything |
| `svs_range_nm` | Range (NM) | `50` | 1 to 200 | how far ahead terrain is drawn; with auto range on, this is the farthest it reaches; drawn on the device only, not in the editor preview |
| `svs_auto_range` | Auto range by altitude | on | on / off | on: terrain is drawn out to the visible horizon for the height above the ground, between the min auto range and the range. Off: always to the range; drawn on the device only, not in the editor preview |
| `svs_min_range_nm` | Min auto range (NM) | `8` | 0 to 200 | the shortest distance auto range draws terrain to, however low the aircraft; drawn on the device only, not in the editor preview |
| `svs_palette` | Terrain palette | `clearance` | `clearance`, `subdued`, `high_contrast` | the colour scheme for terrain close below or above the aircraft: clearance is the standard set, subdued is darker, high_contrast is brighter; drawn on the device only, not in the editor preview |
| `svs_terrain_shading` | Terrain shading | `relief` | `relief`, `clearance` | relief = terrain coloured by elevation, like the moving map, with amber, red and magenta only where clearance is low; clearance = all terrain coloured by its clearance below the aircraft; drawn on the device only, not in the editor preview |
| `svs_scene_palette` | Scene palette | `day` | `day`, `night` | night = a dark sky and darker terrain, water and roads for night flying; the terrain alert colours do not change |
| `svs_follow_dimmer` | Scene follows panel dimmer | on | on / off | the panel dimmer (DIM) also dims the sky, terrain, water and roads; the terrain alert colours stay at full brightness |
| `svs_clearance_green_ft` | Safe clearance (ft) | `1000` | 0 to 10000 | terrain less than this far below the aircraft turns amber; at or above it, it is green under clearance shading; drawn on the device only, not in the editor preview |
| `svs_clearance_yellow_ft` | Caution clearance (ft) | `500` | 0 to 10000 | terrain less than this far below the aircraft turns red instead of amber; drawn on the device only, not in the editor preview |
| `svs_terrain_grid` | Terrain grid | `0.35` | 0 to 1 | strength of a grid laid on the ground near the aircraft, fading out by about 2 NM, that shows slope and closure: 0 = off, 1 = strongest; drawn on the device only, not in the editor preview |
| `svs_terrain_texture` | Terrain texture | `0.35` | 0 to 1 | strength of a fine surface texture on nearby terrain, fading out by about 4 NM, that shows motion over flat ground: 0 = off, 1 = strongest; drawn on the device only, not in the editor preview |
| `svs_safe_gradient` | Safe-band gradient | on | on / off | under clearance shading, green terrain warms toward tan as it nears the amber clearance, so rising ground shows before it turns amber; drawn on the device only, not in the editor preview |
| `svs_earth_curvature` | Earth curvature | on | on / off | drops distant terrain for the curve of the earth, about 2,100 ft at 50 NM, so far ridges sit at their true height against the horizon; drawn on the device only, not in the editor preview |
| `svs_haze` | Distance haze | on | on / off | fades distant terrain and water toward a pale horizon tone, which helps judge distance; drawn on the device only, not in the editor preview |
| `svs_haze_distance_nm` | Haze distance (NM) | `40` | 1 to 200 | how far away the haze is fully thick; a shorter distance gives a hazier scene; drawn on the device only, not in the editor preview |
| `svs_nasr_db_path` | Airport db path | empty |  | the airport database on the device, the same one the moving map reads: runways, PAPI lights and airport flags. Empty: no runways are drawn |
| `svs_airport_provider_dir` | Airport provider packs dir | empty |  | a folder of extra airport packs, for example Canada's, the same one the moving map reads; every pack in it is found automatically |
| `svs_dof_db_path` | Obstacle DB path | empty |  | the obstacle database on the device: towers and other charted obstacles drawn as poles. Empty: no obstacles |
| `svs_water_db_path` | Water DB path | empty |  | the water database on the device, the same one the moving map reads: lakes and coastline drawn on the terrain. Empty: no water outlines |
| `svs_highway_db_path` | Highway DB path | empty |  | the roads database on the device, the same one the moving map reads. Empty: no roads are drawn |
| `svs_road_color` | Road colour | `#535353` | colour | fill colour of the roads drawn on the terrain; drawn on the device only, not in the editor preview |
| `svs_road_casing_color` | Road casing colour | `#4a4a4a` | colour | the darker edge drawn along each side of a road; drawn on the device only, not in the editor preview |
| `svs_road_casing_m` | Road casing width (m) | `2.5` | 0 to 20 | how much wider than the road its darker edge is, on each side; drawn on the device only, not in the editor preview |
| `svs_road_min_px` | Road minimum width (px) | `1.5` | 0.5 to 10, step 0.1 | the narrowest a distant road is drawn on the screen, so it does not vanish; drawn on the device only, not in the editor preview |
| `svs_road_subdivide_m` | Road subdivide length (m) | `150` | 20 to 1000 | nearby road pieces longer than this are split so the road follows rolling terrain; shorter is smoother and costs more drawing; drawn on the device only, not in the editor preview |
| `svs_road_subdivide_nm` | Road subdivide range (NM) | `4` | 0 to 20 | how close to the aircraft roads are split to follow the terrain; farther roads are drawn straight; drawn on the device only, not in the editor preview |
| `svs_road_lift_ft` | Road lift (ft) | `2` | 0 to 50 | how far above the terrain surface roads are drawn, so the ground does not cover them; drawn on the device only, not in the editor preview |
| `svs_road_max_vertices` | Road vertex cap | `400000` | 10000 to 1000000 | a limit on how much road is drawn at once; past it the smallest distant roads are dropped first. Lower it if the scene stutters over a city; drawn on the device only, not in the editor preview |
| `svs_papi` | PAPI lights | on | on / off | draws a runway's PAPI lights at their published glide path angle and side, only where the airport database says one is installed; drawn on the device only, not in the editor preview |
| `svs_traffic` | Traffic | on | on / off | draws ADS-B traffic in the scene with the moving map's symbols, relative altitude and climb or descent arrow; terrain never hides it; drawn on the device only, not in the editor preview |
| `svs_traffic_range_nm` | Traffic range (NM) | `10` | 1 to 50 | traffic farther than this is left to the moving map; drawn on the device only, not in the editor preview |
| `svs_perf_log` | Perf: log summary | off | on / off | writes a summary of drawing times to the log every 2 seconds, to diagnose a slow scene on a bench. Leave it off in the aircraft |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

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
| `render_scale` | `1.0` | Draws the terrain at this fraction of the AI's width and height and scales it up, 0.25 to 1. Water, roads, runways, obstacles, flags, traffic, every label and the symbology stay at full resolution; the terrain looks softer. It saves GPU time, but on a Pi 5 today the frame rate falls slightly, because the GUI thread, not the GPU, sets it. |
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
| `aircraft_symbol` | Aircraft symbol | `classic` | `classic`, `garmin`, `brackets`, `none` | the fixed symbol pitch and bank are read against: classic = split wing bars and a centre dot; garmin = two-tone wings sloping down and out from the centre, with short bars on the horizon; brackets = two L-shaped brackets; none = no symbol, for a view used only as a background |
| `symbol_color` | Symbol colour | `#ffff00` | colour | colour of the fixed aircraft reference symbol in the middle of the display |
| `symbol_scale` | Symbol scale | `1` | 0.3 to 3, step 0.05 | makes the aircraft reference symbol larger or smaller, wingspan and proportions together (1 = standard) |
| `show_fpm` | Flight-path marker | on | on / off | a circle with wings where the aircraft is actually going, from GPS track and groundspeed and vertical speed; needs VS, GS, TRACK and HEAD |
| `pitchDegreesShown` | Pitch field of view (deg) | `50` | 10 to 90 | how many degrees of pitch fit between the top and bottom of the view: 30 is the default with synthetic vision, 50 on the plain attitude indicator. Terrain is drawn true to shape at 30; above 30 it keeps its width and loses height (75% at 40, 60% at 50) |
| `minorDiv` | Minor division (deg) | `1` | 1 to 90 | degrees of pitch between the shortest pitch ladder marks |
| `majorDiv` | Major division (deg) | `5` | 1 to 90 | degrees of pitch between the longer, unnumbered pitch ladder lines |
| `numberedDiv` | Numbered division (deg) | `10` | 1 to 90 | degrees of pitch between the pitch ladder lines that carry a number |
| `visiblePitchAngle` | Pitch label range (deg) | `25` | 1 to 90 | pitch ladder lines more than this many degrees from the current pitch are hidden; by default half the pitch field of view |
| `pitchOpacity` | Pitch ladder opacity | `0.6` | 0 to 1 | how solid the pitch ladder is drawn over the sky and terrain: 0 = invisible, 1 = solid |
| `bankOpacity` | Bank display opacity | `1` | 0 to 1 | how solid the bank scale, roll pointer, standard-rate marks and slip ball are drawn: 0 = hidden, 1 = solid |
| `horizonOpacity` | Horizon line opacity | `1` | 0 to 1 | how solid the white zero-pitch horizon line is drawn: 0 = hidden, 1 = solid |
| `tick_autoscale` | Auto-scale tick widths to font | on | on / off | on: the pitch ladder marks and bank scale ticks are sized from the text size. Off: they take the tick widths and bank tick size set below |
| `minorDivWidth` | Minor tick width (px) | `10` | 0 to 500 | length of the shortest pitch ladder marks, used only when auto-scale is off |
| `majorDivWidth` | Major tick width (px) | `40` | 0 to 500 | length of the unnumbered pitch ladder lines, used only when auto-scale is off |
| `numberedDivWidth` | Numbered tick width (px) | `50` | 0 to 500 | length of the numbered pitch ladder lines, used only when auto-scale is off |
| `drawBankMarkers` | Standard-rate bank markers | on | on / off | two open diamonds on the bank scale at the bank for a standard-rate turn at the current true airspeed; hidden at an unusual attitude |
| `bankAngleMaximum` | Max indicated bank (deg) | `25` | 0 to 90 | the most bank the standard-rate marks ever show, however fast the aircraft: at 25 they stop moving at about 170 knots true |
| `excessiveBankDeg` | Excessive-bank caution (deg) | `60` | 30 to 65, step 1 | the bank scale and pointer turn amber past this bank; set it above the steepest turn this aircraft is flown in on purpose (60 clears the 45 and 50 deg steep turns) |
| `bankBugTolerance` | Bank bug tolerance (+/- deg) | `5` | 1 to 10, step 1 | half-width of the cyan band around the target-bank bug; the ACS steep turns are flown to +/-5 |
| `touch_edit` | Touch to set bank bug | on | on / off | touch the bank scale, then turn the knob to set the target-bank bug in 5 deg steps, from off up to 60 or the excessive-bank caution if lower; push or the timeout ends the edit |
| `bankMarkSize` | Bank tick size (px) | `10` | 1 to 100 | size of the bank scale ticks and pointers, used only when auto-scale is off |
| `bank_position` | Bank scale position (%) | `50` | 0 to 100 | height of the bank scale's centre, in percent up from the bottom (50 = centred, the classic look); the pointer and slip ball move with it |
| `bank_radius` | Bank scale radius (% height) | `33.333` | 10 to 60, step 0.1 | radius of the bank scale as a percent of the instrument's height (33.3 = the classic third); a radius set in pixels in a hand-written screen file wins over it |
| `fd_style` | Flight director style | `single_cue` | `single_cue`, `cross_pointer`, `off` | single_cue: a magenta command chevron the aircraft symbol flies into; cross_pointer: separate pitch and roll bars; off: no flight director. Drawn only while the autopilot's flight director is on and its commands are current |
| `pitch_ladder_avoid_bank` | Ladder stops below bank arc | off | on / off | on: the pitch ladder reaches up inside the bank scale but stops short of the slip ball, so the two never overlap |
| `horizon_heading_marks` | Horizon heading marks | off | on / off | draws compass heading ticks and numbers along the horizon line, so a heading can be read against the terrain |
| `horizon_heading_interval` | Heading tick interval (deg) | `10` | 1 to 45, step 1 | degrees of heading between the ticks on the horizon line |
| `horizon_heading_label_interval` | Heading label interval (deg) | `20` | 5 to 90, step 5 | degrees of heading between the numbers on the horizon line |
| `horizon_heading_tick_length` | Heading tick length (px) | `5` | 1 to 30, step 1 | how far the heading ticks reach above the horizon line |
| `horizon_heading_color` | Heading mark colour | `#ffffff` | colour | colour of the heading ticks and numbers on the horizon line |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

It draws terrain only if a nested `svs:` block with `enabled: true` is in its
options; the flat `svs_` options are read by `virtual_vfr` only.
