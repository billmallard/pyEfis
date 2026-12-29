# Navigation

The moving map, the flight plan page, the nav status line and the FIS-B weather page. What each shows
and how a pilot uses it is on its own page, linked under each heading; this
page is the full option list. Each table is generated from pyEFIS's instrument
registry; see [Widget Reference](Widget-Reference#how-to-read-these-pages). The
HSI is on [Flight Instruments](Widgets-Flight-Instruments#horizontal_situation_indicator).

The first three work with fix-gateway's flight-plan engine, which flies the plan; see
[Flight Plan Engine](https://github.com/billmallard/fix-gateway/wiki/Flight-Plan-Engine)
in the fix-gateway wiki.

---

## `moving_map`

<!-- generated:moving_map -->

**Moving Map** · palette category `navigation`

How it reads and flies: [Moving Map](Moving-Map).

FIX keys it reads by default: `LAT`, `LONG`, `TRACKM`, `TRACK`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `range_nm` | Range (NM) | `10` | 1 to 500 | distance from the ownship anchor to the top edge (to the compass arc in ND mode) |
| `range_key` | Range control key | empty | FIX key | optional FIX key that carries the range in NM at runtime (MAPRANGE): the map publishes its range there, lands a write on its nearest rung, and RANGE -/+ ('step value') step its ladder. Empty = fixed range |
| `range_ladder` | Range ladder | `2,5,10,20,40,80,160` |  | comma list of ranges the range buttons step through |
| `zoom_rail` | Zoom rail | off | on / off | one-finger range control under the status chip: a vertical rail with one detent per range ladder rung, zoom in at the top. Tap +/- to step one rung, tap the rail to jump to a rung, or drag the thumb. Its touch zone is 20 mm wide and claims every touch inside it |
| `zoom_rail_side` | Zoom rail side | `left` | `left`, `right` | map edge the zoom rail sits on |
| `orientation` | Orientation | `track_up` | `track_up`, `north_up` | track-up rotates the world; north-up rotates ownship |
| `orientation_key` | Orientation control key | empty | FIX key | optional FIX key that switches orientation at runtime (0=track_up, 1=north_up). Empty = fixed |
| `nd_mode` | ND mode | `off` | `off`, `expanded`, `ctr` | off = the plain moving map; expanded = Navigation Display EXPANDED MAP: track-up compass arc at the selected range, ownship low (82% down), corner data blocks and a vertical deviation scale from GSI/GSV at the right edge; ctr = CTR MAP: the same with a full compass rose and ownship at the centre. Overrides orientation and ownship position while on: the ND is track up, unless a bound orientation_key says north up, when either mode is drawn north up as the CTR rose |
| `nd_mode_key` | ND mode control key | empty | FIX key | optional FIX key that switches the ND mode at runtime (0=off, 1=expanded, 2=ctr). Empty = fixed |
| `declutter` | Declutter level | `0` | `0`, `1`, `2`, `3`, `4` | 0 = the map as configured; 1 hides roads, rivers and the VFR charts; 2 also airways; 3 also fixes; 4 also navaids, airspace and airports, with their flight-category dots. The route, traffic, terrain, radar and range rings stay. A layer that is off stays off at every level |
| `declutter_key` | Declutter control key | empty | FIX key | optional FIX key that sets the declutter level at runtime (0-4; outside that is clamped). Empty = fixed |
| `declutter_levels` | Declutter table override | empty |  | comma list of layer:level moving a layer in the declutter table, e.g. 'airports:2,roads:2'; level 0 = never hidden. The route, traffic and terrain cannot be moved |
| `layer_panel` | Layer panel | off | on / off | a LAYERS key at the bottom left of the map opens a panel of one-tap toggles: airports, airspace, waypoints, navaids, airways, roads, rivers, glide, traffic. Filled = on, outline = off, dimmed with DCLTR = on but hidden by the declutter level. The route and terrain get no toggle; traffic off shows TFC OFF and still draws alerted targets |
| `layer_keys` | Layer control key prefix | empty |  | optional FIX key prefix that carries each toggle layer's on/off at runtime: MAP binds MAPAIRPORTS, MAPAIRSPACE, MAPFIXES, MAPNAVAIDS, MAPAIRWAYS, MAPROADS, MAPRIVERS, MAPGLIDE and MAPTRAFFIC. The map publishes a toggle there, follows a write, and adopts a value restored before it starts. Empty = each layer_<id> option stays local to this map |
| `touch_gestures` | Touch gestures | on | on / off | two-finger pinch=zoom, drag=pan, twist=rotate; mouse wheel zooms and left-drag pans / Shift-drag rotates on desktop; a tap selects (map pointer, Direct To / Insert banner) and a double-tap or the CTR chip re-centres. Off = touch/wheel/drag/tap input ignored |
| `gesture_timeout` | Gesture auto-revert (s) | `30` | 0 to 600 | seconds after a two-finger pan/rotate before the view re-locks to ownship and the configured orientation. 0 = stay where left until a double-tap, the CTR chip or an HMI recenter |
| `gesture_frame_rate` | Gesture frame rate (Hz) | `30` | 10 to 60 | repaint clock rate while a pinch/pan/rotate gesture is live (zoom_by/pan_by/rotate_by mark a frame dirty rather than repainting per event); the normal frame rate applies the rest of the time |
| `pinch_rotate_threshold_deg` | Pinch rotate threshold (deg) | `15` | 0 to 90 | cumulative twist a pinch must reach before it rotates the view; below this a pinch is zoom-only, so a couple of degrees of finger wobble does not nudge orientation |
| `pinch_pan_threshold_px` | Pinch pan threshold (px) | `20` | 0 to 200 | centroid movement (screen px) a pinch must reach before it pans the view; below this a pinch is zoom-only |
| `ownship_position` | Ownship position (%) | `50` | 0 to 100 | ownship anchor, percent up from the bottom (30 = classic look-ahead offset) |
| `symbol_color` | Ownship colour | `#ffff00` | colour | colour of the top-down ownship symbol |
| `map_style` | Map style | `standard` | `standard`, `nav_only`, `vfr` | standard = terrain map; nav_only = terrain relief off (whatever layer_terrain says) and the nav layers repainted for a plain black background. Water follows layer_water, every other layer keeps its own switch; vfr = the standard map with the VFR chart, if layer charts allows it and a chart pack is installed, otherwise standard |
| `map_style_key` | Map style control key | empty | FIX key | optional FIX key that switches the style at runtime (0=standard, 1=nav_only, 2=vfr), normally MAPSTYLE: the STYLE button (buttons/map-style.yaml) cycles it and the map repaints at once. Empty = fixed |
| `layer_water` | Layer: water (nav_only) | on | on / off | under map_style nav_only: lakes and coastline as a flat dark-blue fill, no relief. Under standard, water is part of the terrain image and this switch is not used |
| `layer_range_rings` | Layer: range rings | on | on / off | concentric range rings around ownship with distance labels (half and full range unless range ring fractions says otherwise) |
| `range_ring_fractions` | Range ring fractions | `0.5,1` |  | comma list of ring radii as fractions of the current range (1 = the top edge). 0.5,1 = half and full range (ND convention); 0.25,0.5,0.75,1 = four even rings. Values outside 0-2 are ignored |
| `range_ring_labels` | Range ring labels | on | on / off | print each ring's distance on the ring. The current range stays in the top-left status chip either way |
| `range_ring_label_angle` | Range ring label position (deg) | `0` | 0 to 359, step 1 | where the labels sit on each ring, clockwise from straight up on the screen: 0 = top, 90 = right, 180 = bottom, 270 = left. Move it off a data block |
| `range_ring_color` | Range ring colour | `#ffffff` | colour | ring and ring-label colour |
| `range_ring_opacity` | Range ring opacity (%) | `55` | 0 to 100, step 1 | ring and ring-label opacity |
| `range_ring_width` | Range ring width (px) | `0` | 0 to 10, step 0.5 | ring line width; 0 = auto (0.2% of the map width, at least 1 px) |
| `range_ring_label_size` | Range ring label size (px) | `0` | 0 to 48, step 1 | ring label font pixel size; 0 = auto (2.5% of the map width, at least 8 px) |
| `layer_terrain` | Layer: terrain | on | on / off | hillshaded hypsometric terrain relief |
| `tile_path` | Terrain tile path | empty |  | GLO-30/SRTM HGT tree (the SVS tile_path; on the Pi /data/makerplane-data/terrain/tiles) |
| `layer_charts` | Layer: VFR charts | off | on / off | allows the vfr map style: the FAA Sectional and TAC raster charts under every other layer, ownship on top; the TAC is used where one exists at close range. The chart shows only in the vfr style, which the STYLE button and the layer panel's VFR charts key switch; off, both skip vfr |
| `charts_max_nm` | VFR charts: max range (NM) | `40` | 0 to 320, step 5 | the charts are hidden above this range |
| `charts_path` | VFR charts path | empty |  | the installed charts packs: a .pack file, a directory of them, or an extracted pack. On the device, the charts directory under the data root (/data/makerplane-data/charts), which covers every installed region; the Data Status page shows it under the VFR Charts row |
| `charts_cache_mb` | VFR charts: tile cache (MB) | `32` | 4 to 512, step 4 | decoded chart tiles kept in memory, about 0.4 MB each |
| `layer_roads` | Layer: roads | on | on / off | roads from the highways pack, LOD by range: interstates when zoomed out (<= roads_max_nm), arterials added as you zoom in (trunk <=40 NM, primary <=20 NM, secondary <=5 NM) |
| `roads_max_nm` | Roads: max range (NM) | `80` | 0 to 320, step 5 | roads hidden above this range; interstates alone draw from 40 NM out to it. The closer-in class bands do not move |
| `highway_db_path` | Roads db path | empty |  | highways.sqlite (the SVS highway_db_path; on the Pi /data/makerplane-data/highways/current/highways.sqlite) |
| `road_color` | Road colour | `#c0c0c0` | colour | road line colour (arterial classes draw thinner and slightly transparent) |
| `road_casing_color` | Road casing colour | `#5a5a5a` | colour | outline drawn under a road once zoomed in far enough that it draws at its true width (a few NM and in) |
| `layer_rivers` | Layer: rivers | on | on / off | rivers/waterways as lines from the rivers pack, LOD by range: major rivers when zoomed out, canals and streams added close in |
| `rivers_max_nm` | Rivers: max range (NM) | `60` | 0 to 320, step 5 | rivers hidden above this range; major rivers alone draw from 25 NM out to it. The closer-in class bands do not move |
| `river_db_path` | Rivers db path | empty |  | rivers.sqlite (shares the highways schema; on the Pi /data/makerplane-data/rivers/current/rivers.sqlite) |
| `river_color` | River colour | `#4a6d8c` | colour | waterway line colour (smaller waterways draw thinner and slightly transparent) |
| `layer_airports` | Layer: airports | on | on / off | FAA sectional airport symbols with ident labels (declutters by zoom) |
| `airports_max_nm` | Airports: max range (NM) | `80` | 0 to 320, step 5 | all airport symbols shown at/below this range; above it only long hard runways draw, out to the far range |
| `airports_far_max_nm` | Airports: far range (NM) | `250` | 0 to 320, step 5 | airports with a long hard runway draw as symbols without idents from the max range out to this range; at or below the max range, no airports draw past it |
| `airports_far_min_rwy_ft` | Airports: far runway length (ft) | `5000` | 0 to 15000, step 100 | shortest hard runway an airport needs to draw past the max range |
| `airports_ident_max_nm` | Airports: ident range (NM) | `40` | 0 to 320, step 5 | airport ident labels shown at/below this range; symbols alone above it |
| `nasr_db_path` | Airport db path | empty |  | NASR airports.sqlite (the SVS nasr_db_path; on the Pi /data/makerplane-data/navdata/current/airports.sqlite) |
| `airport_provider_dir` | Airport provider packs dir | empty |  | directory of extra airport packs (for example Canada), found automatically and drawn with the NASR airports (the SVS airport_provider_dir; on the Pi /data/makerplane-data/airports) |
| `layer_airspace` | Layer: airspace | on | on / off | Class B, C and D and special-use outlines from the airspace pack, in the sectional's styles (B solid blue, C solid magenta, D dashed blue, special use a hatched border), with floor/ceiling labels close in. The AIRSPACE button (buttons/map-airspace.yaml) and the layer panel toggle it through layer_keys (MAPAIRSPACE); declutter level 4 hides it |
| `airspace_max_nm` | Airspace: max range (NM) | `160` | 0 to 320, step 5 | no airspace drawn above this range |
| `airspace_d_max_nm` | Airspace: Class D range (NM) | `80` | 0 to 320, step 5 | Class D drawn at/below this range; B, C and special use out to the max range |
| `airspace_label_max_nm` | Airspace: label range (NM) | `40` | 0 to 320, step 5 | floor/ceiling labels shown at/below this range; outlines alone above it |
| `airspace_db_path` | Airspace db path | empty |  | the airspace pack (makerplane-data airspace-conus, FAA CIFP; on the Pi /data/makerplane-data/airspace/current/airspace.sqlite once the updater installs the kind). Empty or unreadable: the layer draws nothing |
| `layer_navaids` | Layer: navaids | on | on / off | VOR/NDB symbols with ident and frequency |
| `navaids_max_nm` | Navaids: max range (NM) | `160` | 0 to 320, step 5 | navaid symbols hidden above this range |
| `navaids_freq_max_nm` | Navaids: frequency range (NM) | `40` | 0 to 320, step 5 | navaid frequencies shown beside the ident at/below this range; ident alone above it |
| `layer_fixes` | Layer: waypoints | off | on / off | named fixes as open triangles (shown at/below fixes_max_nm) |
| `fixes_max_nm` | Waypoints: max range (NM) | `20` | 0 to 320, step 5 | named fixes hidden above this range (at most 400 drawn at any range) |
| `layer_airways` | Layer: airways | off | on / off | victor/T-route segments with idents |
| `airways_max_nm` | Airways: max range (NM) | `160` | 0 to 320, step 5 | airway lines hidden above this range |
| `airways_label_max_nm` | Airways: ident range (NM) | `80` | 0 to 320, step 5 | airway idents shown at/below this range; lines alone above it |
| `procedures_db_path` | Procedures db path | empty |  | procedures.sqlite (on the Pi /data/makerplane-data/procedures/current/procedures.sqlite; the same path as the flight plan's). With it the airways layer draws the CIFP airways the flight plan routes on; empty or unusable: the NASR airways in the navaid db |
| `navaid_db_path` | Navaid db path | empty |  | navaids.sqlite (tools/build_navaid_db.py; on the Pi /data/makerplane-data/navaids/current/navaids.sqlite) |
| `layer_flight_plan` | Layer: flight plan | on | on / off | active route: past/active/future legs, waypoint symbols, direct-to and the suspended-at-MAP extended final course (no database, reads the FIX flight-plan bus) |
| `flight_plan_max_nm` | Flight plan: symbol range (NM) | `160` | 0 to 320, step 5 | waypoint symbols hidden above this range; the legs always draw |
| `flight_plan_ident_max_nm` | Flight plan: ident range (NM) | `80` | 0 to 320, step 5 | waypoint idents shown at/below this range; symbols alone above it |
| `layer_glide` | Layer: glide ring | off | on / off | the engine-out glide reach estimate from fix-gateway's glide plugin (the GLD keys; needs its glide connection): an outline through the 36 published radials around ownship and a label calling it an estimate (WIND HELD while the wind is held from before a turn); with no valid ring, no ring and a short reason (NO WIND, NO TERRAIN, NO DATA, ...). Reachable airports are marked on the airports layer. The GLIDE button (buttons/map-glide.yaml) and the layer panel toggle it through layer_keys (MAPGLIDE); declutter level 4 hides it |
| `layer_traffic` | Layer: traffic | on | on / off | ADS-B traffic from the FIX TFC block: relative altitude (needs PALT), trend arrow, alerted targets flash yellow, degraded targets drawn open, stale ones grey; TFC FAIL when a working receiver stops (no database). Off: the chip shows TFC OFF and alerted targets still draw. The TRAFFIC button (buttons/map-traffic.yaml) and the layer panel toggle it through layer_keys (MAPTRAFFIC); declutter never hides it |
| `layer_nexrad` | Layer: radar | off | on / off | NEXRAD radar from the gateway's @xnexrad request (needs a weather source on the gateway: FIS-B from a stratux plugin with fisb: true, or the internet from its wx_online plugin): green, yellow, red, magenta from 20 dBZ, a legend with the oldest block's time; whether the map starts with it on |
| `nexrad_key` | Radar control key | empty | FIX key | optional FIX key that carries the radar's on/off at runtime, normally MAPRADAR: the RADAR button (buttons/map-radar.yaml) toggles it, the map follows a write, and the RADAR key on the map publishes there. Empty = the radar stays local to this map |
| `nexrad_control` | Radar toggle on the map | off | on / off | a RADAR key at the bottom right: tap the legend to turn the radar off, RADAR OFF to turn it on (pilot declutter) |
| `nexrad_refresh_s` | Radar refresh (s) | `15` |  | how often the map asks the gateway for the radar; with no answer for three periods the radar is taken off and the legend says NOT UPDATED |
| `layer_flight_category` | Layer: flight category | off | on / off | METAR flight category from the gateway's @xstations request (needs a weather source on the gateway: FIS-B from a stratux plugin with fisb: true, or the internet from its wx_online plugin): a dot on each airport drawn, VFR green, MVFR blue, IFR red, LIFR magenta, with a legend; no current METAR, no dot |
| `flight_category_key` | Flight category control key | empty | FIX key | optional FIX key that carries the flight category dots' on/off at runtime, normally MAPMETAR: the METAR button (buttons/map-metar.yaml) toggles it and the map follows a write. Empty = fixed |
| `flight_category_refresh_s` | Flight category refresh (s) | `30` |  | how often the map asks the gateway for the categories; with no answer for three periods the dots are taken off and the legend says NOT UPDATED |
| `terrain_mode` | Terrain mode | `relief` | `relief`, `caution` | relief = sectional-style hypsometric; caution = the same relief with the SVS hazard bands over it: amber and red by clearance below ownship, magenta above. Needs TALT (GPS MSL height); without it, relief and TERR UNAVAIL |
| `terrain_palette` | Terrain hazard palette | `clearance` | `clearance`, `subdued`, `high_contrast` | caution-mode band colours; the same schemes as the SVS palette |
| `clearance_green_ft` | Caution clearance (ft) | `1000` |  | caution mode: amber below this height over terrain (the SVS default) |
| `clearance_yellow_ft` | Warning clearance (ft) | `500` |  | caution mode: red below this height over terrain (the SVS default) |
| `water_db_path` | Water db path | empty |  | water.sqlite (the SVS water_db_path; on the Pi /data/makerplane-data/water/current/water.sqlite). When set, lakes and coastline from the water pack are rasterized into the terrain image |
| `water_max_vertices` | Water vertex cap | `512` | 16 to 1024, step 16 | per-polygon vertex cap for map water rasterization (higher = more coastline/lake detail per rebuild) |
| `water_raster` | Water raster path | `numpy` | `numpy`, `qt` | numpy = vectorised even-odd scanline fill (MP5, default); qt = legacy per-vertex QPointF/QPolygonF/drawPath path, kept for one release of A/B |
| `water_polygon_max_nm` | Water polygon cutover (NM) | `20` | 0 to 320, step 5 | above this range the crisp coastline/lake polygon overlay is skipped in favour of the terrain pack's water-mask channel (one gather, MP10c); packs with no mask at the chosen level always draw polygons |
| `map_perf_log` | Perf: log summary | off | on / off | print a MapPerfStats summary every 2s (frames, paint ms p50/p95/max, per-layer job counts, water counts, settle latency, GUI-thread gap probe) -- mirrors svs_perf_log. Dev/bench diagnostic; off by default |
| `map_perf_overlay` | Perf: overlay chip | off | on / off | draw a small on-screen perf stats chip (dev only) |

<!-- /generated -->

The repaint rate outside gestures is `frame_rate` (10 Hz by default, 1 to 30).
It is not in the configurator's list; set it in YAML.

---

## `flight_plan`

<!-- generated:flight_plan -->

**Flight Plan** · palette category `navigation`

How it reads and flies: [Flight Plan](Flight-Plan).

FIX keys it reads by default: `FPLCOUNT`, `FPLNAME`, `FPLSEQ`, `FPLSTATE`, `FPLACTLEG`, `FPLAPR`, `FPLINTEG`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `flightplan_dir` | Flight plan directory | empty |  | directory for stored routes/user waypoints/recent list (<dir>/routes/*.json, user_waypoints.json, recent.json); blank disables catalog Store and FastFind's Recent/User tabs |
| `nasr_db_path` | Airport db path | empty |  | NASR airports.sqlite for FastFind/nearest airport lookup (same path as the moving map's nasr_db_path) |
| `navaid_db_path` | Navaid db path | empty |  | navaids.sqlite for FastFind/nearest navaid and fix lookup (same path as the moving map's navaid_db_path) |
| `procedures_db_path` | Procedures db path | empty |  | the procedures pack for SID/STAR/approach lookup (on the Pi /data/makerplane-data/procedures/current/procedures.sqlite) |
| `plates_path` | Plates pack path | empty |  | FAA d-TPP plates pack, or a directory holding one or more regional plates packs, for the Charts page (PA12). Blank hides the FPL page's CHARTS key |
| `hold_speed_kt` | Hold speed (kt) | `90` | 40 to 250, step 5 | speed a hold coded in minutes is turned into a distance at when the PROC page loads it (one minute at 90 kt = 1.5 nm); the bus carries no leg time |
| `xplane_import` | X-Plane importer | off | on / off | take an edit made in X-Plane's flight plan into the route (fix-gateway crossfill with XFILL 2, FPLX6): rebuilt from this page's navdata and committed, or refused by name. Turn it on for one display only |
| `columns` | Columns | `DTK,DIS,CUM` |  | comma-separated FPL page data columns, in order; choices DTK, DIS, CUM, ETE, ETA |
| `keypad` | On-screen keypad | on | on / off | show the gloved-finger on-screen keypad on the Entry/Direct To Waypoint pages and any text/lat-lon prompt |
| `keyboard` | Physical keyboard | off | on / off | let a physical keyboard drive an open ident-entry surface (Entry page, Direct To page's Waypoint tab, or a text/lat-lon prompt) while it is open |
| `default_page` | Default page | `fpl` | `fpl`, `entry` | page shown when the instrument first paints |
| `hmi_group` | HMI group | empty |  | optional name so 'flightplan page'/'flightplan direct to' HMI actions can target this instrument; blank = every flight_plan instrument on the screen |
| `active_color` | Active leg colour | `#ff00ff` | colour | colour of the active (TO) leg's row |
| `future_color` | Future leg colour | `#ffffff` | colour | colour of upcoming (not yet flown) legs |
| `past_color` | Past leg colour | `#808080` | colour | colour of already-flown legs |
| `row_height_mm` | List row height (mm) | `14` | 6 to 30, step 0.5 | physical height of one flight-plan row on the glass. Geometry, not text size: it sets the row pitch, the type icon and the row font. A taller pane shows MORE legs at this height rather than fewer, larger ones. Needs screenDiagonalInches to be correct for the device. |
| `encoder_order` | Knob order | unset | step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

Give it an `encoder_order` to put it in the knob's order. Routes, user
waypoints and the recent list are kept under `flightplan_dir`: `routes/*.json`,
`user_waypoints.json` and `recent.json`.

---

## `nav_status`

<!-- generated:nav_status -->

**Nav Status** · palette category `navigation`

How it reads and flies: [Flight Plan](Flight-Plan#the-nav-status-line).

FIX keys it reads by default: `FPLSTATE`, `FPLPHASE`, `WPFROM`, `WPNAME`, `WPNEXT`, `WPDIS`, `WPETE`, `FPLAPRTYPE`, `FPLDBCYC`, `FPLTURN`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `show_distance` | Show distance | on | on / off | distance to the TO waypoint (WPDIS), nm |
| `show_ete` | Show ETE | on | on / off | time to the TO waypoint (WPETE), H:MM; '--:--' below 30 kt ground speed |
| `show_phase` | Show phase | on | on / off | flight phase / CDI scale annunciation (FPLPHASE): ENR, TERM, LNAV, ... green; LOI yellow |
| `show_procedure` | Show procedure | on | on / off | loaded approach type (FPLAPRTYPE) and AIRAC cycle (FPLDBCYC); the cycle and EXPIRED in amber once it has expired |
| `show_turn` | Show turn | on | on / off | TURN L / TURN R while the engine flies the coded turn that opens a DF leg (FPLTURN) |
| `hmi_group` | HMI group | empty |  | hmi_group of the flight_plan instrument a tap opens; blank = every flight_plan instrument |
| `tap_screen` | Tap screen | empty |  | screen to show before opening the FPL page on a tap (the screen holding the flight_plan instrument); blank = stay on this screen |
| `active_color` | Active waypoint colour | `#ff00ff` | colour | colour of the TO waypoint ident (WPNAME) |
| `text_color` | Text colour | `#ffffff` | colour | colour of the FROM/NEXT idents, separators and data |

<!-- /generated -->

---

## `weather_page`

<!-- generated:weather_page -->

**Weather (FIS-B)** · palette category `navigation`

FIX keys it reads by default: `LAT`, `LONG`, `FPLCOUNT`, `FPLSEQ`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `station_source` | Station | `nearest` | `nearest`, `destination`, `typed` | station shown first: the nearest airport, the active flight plan's destination airport, or the typed station below; the pilot can change it on the page |
| `station` | Typed station | empty |  | station identifier used when Station is typed (KSBA) |
| `nasr_db_path` | Airport db path | empty |  | NASR airports.sqlite for the nearest airport (same path as the flight plan's nasr_db_path); blank: NRST shows no station |
| `refresh_s` | Refresh (s) | `30` | 5 to 300, step 5 | how often the page asks the gateway again; the page is drawn old after three periods with no answer |

<!-- /generated -->

One station's FIS-B text weather, as fix-gateway's weather store holds it: METAR
and SPECI, TAF, PIREP, winds aloft, NOTAM and AIRMET/SIGMET/CWA. The page asks
the same fix-gateway the display is connected to (`FixServer`, `FixPort`) for
the station over netfix; the weather itself is not carried in FIX keys. The
gateway needs a FIS-B source running for there to be anything to show. The page
writes no FIX key.

**Header.** `NRST`, `DEST` and `ENTER` choose the station; the selected one is
drawn in cyan. `NRST` is the nearest airport to `LAT`/`LONG` (it needs
`nasr_db_path` and a position that is not old or failed). `DEST` is the last
airport in the active flight plan; in a plan whose only airport is its
departure, that is the departure. With no airport in the plan, `DEST` shows
`NO DESTINATION AIRPORT IN THE PLAN`. `ENTER` opens a keypad: `A` to `Z`, `0` to `9`, `BKSP`, `CLR`,
`CANCEL` and `ENT`, up to five characters. Beside them is the station and, on
the right, `as of` the gateway's time for its answer (DDHHMMZ).

**Tabs.** `METAR`, `TAF`, `PIREP`, `WINDS`, `NOTAM`, `AIR/SIG`, each with the
number of products in it. An `OTHER` tab appears only when the gateway sends a
kind the page does not know; nothing is dropped.

**Body.** Each product's kind, its own time (`obs` for a METAR, `issued`,
`valid ... - ...` or `until ...`) and the state the gateway gave it, then the
text exactly as sent, wrapped to the width. `current` and `future` products
are white; `old` ones, and any state the page does not know, are grey. For a
station the page asks for both forms of its name (`KCVG` and `CVG`), because
FIS-B files METARs, TAFs and NOTAMs under the first and PIREPs and winds aloft
under the second. A three-character FAA ident gets its K form too, digits
included (`06C` gives `K06C`). An empty section reads `No ... received for` the station.

TFRs, AIRMETs, SIGMETs and CWAs carry no station in FIS-B. The gateway sends
every one it holds with each answer, whatever the station, and the page lists
them under `NOTAM` and `AIR/SIG`. They are not filtered by location: the top of
`NOTAM` reads `TFRs: all received, not filtered by location`, and the top of
`AIR/SIG` reads `All received, not filtered by location`. An empty one reads
`No ... received`, without a station. A gateway too old to send them gets
`TFRs: not available from this gateway` under `NOTAM` and `AIRMET, SIGMET and
CWA: not available from this gateway` under `AIR/SIG`, never `none received`.
`UP` and `DN` in the footer, or the mouse wheel, scroll one product at a time.

**When there is nothing to show.**

| On the page | Means |
|---|---|
| `NO FIS-B` and a reason | The gateway has no FIS-B receiver running, is too old to send weather, did not answer, or sent an answer the page could not read. |
| `NO STATION` | The gateway refused the identifier. |
| `NO POSITION`, `NO AIRPORT DATABASE`, `NO AIRPORT NEARBY` | `NRST` could not pick a station. |
| `NO FLIGHT PLAN`, `NO DESTINATION AIRPORT IN THE PLAN` | `DEST` could not pick a station. |
| `NOT UPDATED: last answer ...`, everything grey | No answer for three refresh periods. The footer reads `NOT UPDATED` instead of `FIS-B`. |
| `NO FIS-B: last uplink DDHHMMZ`, in the body and the footer | The gateway answers but says FIS-B is not being received. The products it holds stay listed, each with its own state. `NO FIS-B: no uplink since the gateway started` when it has had none. |
| `FIS-B reception: not available` in the footer | The gateway does not report reception, so the page cannot say whether FIS-B is being received. |

A failed refresh never leaves the previous answer's products on the page. The
page asks the gateway only once it has been shown.

**Weather source.** The gateway runs one weather source: FIS-B from a `stratux`
plugin with `fisb: true`, or the internet from its `wx_online` plugin. The page
names the source it gets. For FIS-B the footer reads `FIS-B` and the header is
the station alone, as before. For the internet the header reads the station
then `NET WX` (`KMEM  NET WX`) and the footer `NET WX`: the reports came over
an internet connection, not the 978 MHz uplink. When the internet source's
fetches are failing, the banner reads `NO NET WX: last fetch DDHHMMZ`, never
`NO FIS-B`, and the products it holds stay listed with their own states. A
source the page does not know is shown by the name the gateway gave it. On the
moving map the same source is named once on each weather legend: `RADAR (NET)`
on the radar's time line and `METAR (NET)` on the flight-category key, never on
each dot.
