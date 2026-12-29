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
| `range_nm` | Range (NM) | `10` | 1 to 500 | distance the map shows from ownship to the top edge, or to the compass arc in ND mode, when the screen opens; the pilot can change it in flight |
| `range_key` | Range control key | empty | FIX key | optional FIX key, normally MAPRANGE, that carries the range in NM at runtime: the map publishes its range there, snaps a written range to the nearest rung of the range ladder, and the range buttons step along the ladder. Empty = the range is fixed |
| `range_ladder` | Range ladder | `2,5,10,20,40,80,160` |  | the ranges in NM the range buttons, the zoom rail and the knob's outer ring step through, as a comma list from closest to farthest |
| `zoom_rail` | Zoom rail | off | on / off | a one-finger range control under the range readout: a vertical rail with one detent per range ladder rung, zoom in at the top. Tap +/- to step one rung, tap the rail to jump to a rung, or drag the thumb. It claims every touch in a strip 20 mm wide |
| `zoom_rail_side` | Zoom rail side | `left` | `left`, `right` | the map edge the zoom rail sits on; pick the side away from the pilot's other controls |
| `orientation` | Orientation | `track_up` | `track_up`, `north_up` | track_up turns the map so the aircraft's track points up; north_up keeps north up and turns the ownship symbol instead |
| `orientation_key` | Orientation control key | empty | FIX key | optional FIX key that switches the orientation at runtime: 0 = track_up, 1 = north_up. Empty = the orientation is fixed |
| `nd_mode` | ND mode | `off` | `off`, `expanded`, `ctr` | off = the plain moving map. expanded = a navigation display: a track-up compass arc at the range, ownship low on the screen, corner data blocks and a vertical deviation scale at the right edge. ctr = the same with a full compass rose and ownship in the centre. While on, it places ownship itself and draws track up, unless the orientation control key says north up |
| `nd_mode_key` | ND mode control key | empty | FIX key | optional FIX key that switches the ND mode at runtime: 0 = off, 1 = expanded, 2 = ctr. Empty = the mode is fixed |
| `declutter` | Declutter level | `0` | `0`, `1`, `2`, `3`, `4` | how much the map hides to show the route more clearly. 0 = the map as configured; 1 hides roads, rivers and the VFR charts; 2 also airways; 3 also waypoints; 4 also navaids, airspace, airports with their flight-category dots, and the glide ring. The route, traffic, terrain, radar and range rings stay. A layer that is off stays off at every level |
| `declutter_key` | Declutter control key | empty | FIX key | optional FIX key that sets the declutter level at runtime, 0 to 4; a value outside that is clamped. Empty = the level is fixed |
| `declutter_levels` | Declutter table override | empty |  | moves a layer to another declutter level, as a comma list of layer:level, for example 'airports:2,roads:2'; level 0 = never hidden. The route, traffic and terrain cannot be moved |
| `layer_panel` | Layer panel | off | on / off | puts a LAYERS key at the bottom left of the map. It opens one-tap toggles for airports, airspace, waypoints, navaids, airways, roads, rivers, glide and traffic: filled = on, outline = off, dimmed with DCLTR = on but hidden by the declutter level. Traffic off shows TFC OFF and still draws alerted targets |
| `layer_keys` | Layer control key prefix | empty |  | optional FIX key prefix that carries each toggle layer's on/off at runtime, so a button, another screen or a restart shares it. MAP binds MAPAIRPORTS, MAPAIRSPACE, MAPFIXES, MAPNAVAIDS, MAPAIRWAYS, MAPROADS, MAPRIVERS, MAPGLIDE and MAPTRAFFIC. Empty = each layer switch stays local to this map |
| `touch_gestures` | Touch gestures | on | on / off | on: pinch to zoom, two-finger drag to pan and twist to rotate; a tap selects what is under it, and a double-tap or the CTR chip re-centres. A mouse wheel and drag do the same on a desktop. Off: the map ignores touch and mouse input |
| `gesture_timeout` | Gesture auto-revert (s) | `30` | 0 to 600 | seconds after the pilot pans or rotates the map before it re-centres on ownship in the configured orientation. 0 = it stays where it was left until a double-tap or the CTR chip |
| `gesture_frame_rate` | Gesture frame rate (Hz) | `30` | 10 to 60 | how often the map redraws while a finger is moving it; lower it if a pinch stutters on a slow display. The normal rate applies the rest of the time |
| `pinch_rotate_threshold_deg` | Pinch rotate threshold (deg) | `15` | 0 to 90 | how far two fingers must twist before a pinch rotates the map; below it a pinch only zooms, so finger wobble does not turn the map |
| `pinch_pan_threshold_px` | Pinch pan threshold (px) | `20` | 0 to 200 | how far the middle of two fingers must move before a pinch pans the map; below it a pinch only zooms |
| `ownship_position` | Ownship position (%) | `50` | 0 to 100 | how far up the map the ownship symbol sits, in percent from the bottom: 50 = centred, 30 shows more of what is ahead. ND mode sets its own |
| `symbol_color` | Ownship colour | `#ffff00` | colour | colour of the top-down ownship symbol at the centre of the map |
| `map_style` | Map style | `standard` | `standard`, `nav_only`, `vfr` | standard = the terrain map. nav_only = no terrain relief, whatever the terrain layer says, and the navigation layers redrawn for a plain black background; water is drawn flat if the water switch is on. vfr = the standard map with the VFR chart under it, if the VFR charts layer is on and a chart pack is installed; otherwise standard |
| `map_style_key` | Map style control key | empty | FIX key | optional FIX key, normally MAPSTYLE, that switches the style at runtime: 0 = standard, 1 = nav_only, 2 = vfr. The STYLE button cycles it and the map redraws at once. Empty = the style is fixed |
| `layer_water` | Layer: water (nav_only) | on | on / off | in the nav_only style, lakes and coastline as a flat dark-blue fill. In the standard style water is part of the terrain image and this switch does nothing |
| `layer_range_rings` | Layer: range rings | on | on / off | rings around ownship at set fractions of the range, half and full by default, so distances can be read off the map |
| `range_ring_fractions` | Range ring fractions | `0.5,1` |  | where the rings sit, as a comma list of fractions of the range (1 = the top edge): 0.5,1 = half and full range; 0.25,0.5,0.75,1 = four even rings. Values outside 0 to 2 are ignored |
| `range_ring_labels` | Range ring labels | on | on / off | prints each ring's distance on the ring. The range readout at the top left shows the range either way |
| `range_ring_label_angle` | Range ring label position (deg) | `0` | 0 to 359, step 1 | where the labels sit on each ring, clockwise from straight up on the screen: 0 = top, 90 = right, 180 = bottom, 270 = left. Move them off a data block |
| `range_ring_color` | Range ring colour | `#ffffff` | colour | colour of the range rings and their distance labels |
| `range_ring_opacity` | Range ring opacity (%) | `55` | 0 to 100, step 1 | how solid the rings and their labels are: 0 = invisible, 100 = solid |
| `range_ring_width` | Range ring width (px) | `0` | 0 to 10, step 0.5 | line width of the rings; 0 = sized to the map, 0.2% of its width and at least 1 px |
| `range_ring_label_size` | Range ring label size (px) | `0` | 0 to 48, step 1 | text height of the ring labels; 0 = sized to the map, 2.5% of its width and at least 8 px |
| `layer_terrain` | Layer: terrain | on | on / off | shaded terrain relief coloured by elevation, like a sectional chart. Needs the terrain tile path |
| `tile_path` | Terrain tile path | empty |  | the folder of terrain elevation tiles on the device, the same one synthetic vision reads. Empty: the terrain layer and caution mode have nothing to draw |
| `layer_charts` | Layer: VFR charts | off | on / off | allows the vfr map style: FAA sectional and terminal area charts under every other layer, ownship on top; the terminal chart is used where one exists at close range. The chart shows only in the vfr style, which the STYLE button and the LAYERS panel's VFR charts row switch. Off: both skip vfr |
| `charts_max_nm` | VFR charts: max range (NM) | `40` | 0 to 320, step 5 | the charts are hidden when the map range is above this, where they are too small to read |
| `charts_path` | VFR charts path | empty |  | where the VFR charts packs are installed on the device: one pack file, a folder of them, or an extracted pack. Use the charts folder under the data root (/data/makerplane-data/charts), which covers every installed region; the Data Status page shows it under the VFR Charts row |
| `charts_cache_mb` | VFR charts: tile cache (MB) | `32` | 4 to 512, step 4 | memory kept for chart tiles already decoded, about 0.4 MB each; raise it if charts redraw slowly while panning on a device with memory to spare |
| `layer_roads` | Layer: roads | on | on / off | roads from the highways pack, more of them as you zoom in: interstates out to the roads range, trunk roads at 40 NM and in, primary at 20 NM, secondary at 5 NM |
| `roads_max_nm` | Roads: max range (NM) | `80` | 0 to 320, step 5 | roads are hidden when the map range is above this; interstates alone draw from 40 NM out to it. The closer-in road classes do not move |
| `highway_db_path` | Roads db path | empty |  | the roads database from the highways pack on the device, the same one synthetic vision reads. Empty: no roads are drawn |
| `road_color` | Road colour | `#c0c0c0` | colour | colour of the road lines; the smaller road classes draw thinner and slightly transparent |
| `road_casing_color` | Road casing colour | `#5a5a5a` | colour | outline drawn under a road once the map is zoomed in far enough to draw it at its true width, a few NM and in |
| `layer_rivers` | Layer: rivers | on | on / off | rivers and waterways as lines from the rivers pack: major rivers when zoomed out, canals and streams added close in |
| `rivers_max_nm` | Rivers: max range (NM) | `60` | 0 to 320, step 5 | rivers are hidden when the map range is above this; major rivers alone draw from 25 NM out to it. The closer-in classes do not move |
| `river_db_path` | Rivers db path | empty |  | the rivers database from the rivers pack on the device. Empty: no rivers are drawn |
| `river_color` | River colour | `#4a6d8c` | colour | colour of the river lines; smaller waterways draw thinner and slightly transparent |
| `layer_airports` | Layer: airports | on | on / off | airport symbols in the sectional chart's style, with ident labels close in; fewer as you zoom out. Needs the airport database |
| `airports_max_nm` | Airports: max range (NM) | `80` | 0 to 320, step 5 | every airport is drawn when the map range is at or below this; above it only airports with a long hard runway draw, out to the far range |
| `airports_far_max_nm` | Airports: far range (NM) | `250` | 0 to 320, step 5 | from the max range out to this range, airports with a long hard runway still draw, without idents; at or below the max range, no airport draws past it |
| `airports_far_min_rwy_ft` | Airports: far runway length (ft) | `5000` | 0 to 15000, step 100 | the shortest hard runway an airport needs to stay on the map past the max range |
| `airports_ident_max_nm` | Airports: ident range (NM) | `40` | 0 to 320, step 5 | airport idents are printed when the map range is at or below this; symbols alone above it |
| `nasr_db_path` | Airport db path | empty |  | the airport database from the navigation data pack on the device, the same one synthetic vision reads. Empty: no airports are drawn |
| `airport_provider_dir` | Airport provider packs dir | empty |  | a folder of extra airport packs, for example Canada's, drawn with the main airport database; every pack in it is found automatically |
| `layer_airspace` | Layer: airspace | on | on / off | Class B, C and D and special-use outlines in the sectional chart's styles: B solid blue, C solid magenta, D dashed blue, special use a hatched border, with floor and ceiling labels close in. Needs the airspace database |
| `airspace_max_nm` | Airspace: max range (NM) | `160` | 0 to 320, step 5 | no airspace is drawn when the map range is above this |
| `airspace_d_max_nm` | Airspace: Class D range (NM) | `80` | 0 to 320, step 5 | Class D is drawn when the map range is at or below this; B, C and special use out to the max range |
| `airspace_label_max_nm` | Airspace: label range (NM) | `40` | 0 to 320, step 5 | floor and ceiling labels are printed when the map range is at or below this; outlines alone above it |
| `airspace_db_path` | Airspace db path | empty |  | the airspace database from the airspace pack on the device. Empty or unreadable: the airspace layer draws nothing |
| `layer_navaids` | Layer: navaids | on | on / off | VOR and NDB symbols with their ident and, close in, their frequency. Needs the navaid database |
| `navaids_max_nm` | Navaids: max range (NM) | `160` | 0 to 320, step 5 | navaid symbols are hidden when the map range is above this |
| `navaids_freq_max_nm` | Navaids: frequency range (NM) | `40` | 0 to 320, step 5 | navaid frequencies are printed beside the ident when the map range is at or below this; ident alone above it |
| `layer_fixes` | Layer: waypoints | off | on / off | named waypoints as open triangles, close in only; see the waypoints range. Needs the navaid database |
| `fixes_max_nm` | Waypoints: max range (NM) | `20` | 0 to 320, step 5 | waypoints are hidden when the map range is above this; at most 400 are drawn at any range |
| `layer_airways` | Layer: airways | off | on / off | victor airways and T-routes as lines with their idents. Needs the navaid or procedures database |
| `airways_max_nm` | Airways: max range (NM) | `160` | 0 to 320, step 5 | airway lines are hidden when the map range is above this |
| `airways_label_max_nm` | Airways: ident range (NM) | `80` | 0 to 320, step 5 | airway idents are printed when the map range is at or below this; lines alone above it |
| `procedures_db_path` | Procedures db path | empty |  | the procedures database on the device, the same one the flight plan uses. With it the airways layer draws the airways a flight plan routes on; without it, the airways in the navaid database |
| `navaid_db_path` | Navaid db path | empty |  | the navaid database from the navaids pack on the device: VORs, NDBs, waypoints and airways. Empty: those layers draw nothing |
| `layer_flight_plan` | Layer: flight plan | on | on / off | the active route: flown, active and next legs, waypoint symbols, a direct-to line, and the extended final course while the plan waits at the missed approach point. It needs no database |
| `flight_plan_max_nm` | Flight plan: symbol range (NM) | `160` | 0 to 320, step 5 | route waypoint symbols are hidden when the map range is above this; the legs always draw |
| `flight_plan_ident_max_nm` | Flight plan: ident range (NM) | `80` | 0 to 320, step 5 | route waypoint idents are printed when the map range is at or below this; symbols alone above it |
| `layer_glide` | Layer: glide ring | off | on / off | the engine-out glide reach estimate from the gateway's glide plugin: an outline around ownship labelled as an estimate (WIND HELD while the wind is held from before a turn), or a short reason when there is no ring (NO WIND, NO TERRAIN, NO DATA). Reachable airports are marked. The GLIDE button and the layer panel toggle it; declutter level 4 hides it |
| `layer_traffic` | Layer: traffic | on | on / off | ADS-B traffic: relative altitude (needs PALT), a trend arrow, alerted targets flashing yellow, degraded targets drawn open and stale ones grey; TFC FAIL when a working receiver stops. Off: the map shows TFC OFF and still draws alerted targets. Declutter never hides it |
| `layer_nexrad` | Layer: radar | off | on / off | whether the map opens with NEXRAD radar on: green, yellow, red and magenta from 20 dBZ, with a legend giving the oldest data's time. Needs a weather source on the gateway: FIS-B from an ADS-B receiver, or the internet |
| `nexrad_key` | Radar control key | empty | FIX key | optional FIX key, normally MAPRADAR, that carries the radar's on/off at runtime: the RADAR button toggles it, the map follows a write, and the RADAR key on the map publishes there. Empty = the radar stays local to this map |
| `nexrad_control` | Radar toggle on the map | off | on / off | puts a RADAR key at the bottom right of the map: tap the legend to turn the radar off, RADAR OFF to turn it on again |
| `nexrad_refresh_s` | Radar refresh (s) | `15` | 1 to 600 | how often the map asks the gateway for new radar; with no answer for three periods the radar is taken off and the legend says NOT UPDATED |
| `layer_flight_category` | Layer: flight category | off | on / off | whether the map opens with METAR flight category dots on the airports: VFR green, MVFR blue, IFR red, LIFR magenta, with a legend; no current METAR, no dot. Needs a weather source on the gateway: FIS-B from an ADS-B receiver, or the internet |
| `flight_category_key` | Flight category control key | empty | FIX key | optional FIX key, normally MAPMETAR, that carries the flight category dots' on/off at runtime: the METAR button toggles it and the map follows a write. Empty = fixed |
| `flight_category_refresh_s` | Flight category refresh (s) | `30` | 1 to 600 | how often the map asks the gateway for new flight categories; with no answer for three periods the dots are taken off and the legend says NOT UPDATED |
| `terrain_mode` | Terrain mode | `relief` | `relief`, `caution` | relief = terrain coloured by elevation only. caution = the same relief with terrain close below the aircraft painted amber and red by clearance, and terrain above it magenta, as synthetic vision does. Caution needs TALT, the GPS height; without it the map shows relief and TERR UNAVAIL |
| `terrain_palette` | Terrain hazard palette | `clearance` | `clearance`, `subdued`, `high_contrast` | the colour scheme for the caution mode's clearance colours, the same schemes synthetic vision offers |
| `clearance_green_ft` | Caution clearance (ft) | `1000` | 0 to 10000 | caution mode: terrain less than this far below the aircraft turns amber. The default matches synthetic vision |
| `clearance_yellow_ft` | Warning clearance (ft) | `500` | 0 to 10000 | caution mode: terrain less than this far below the aircraft turns red. The default matches synthetic vision |
| `water_db_path` | Water db path | empty |  | the water database from the water pack on the device, the same one synthetic vision reads. With it, lakes and coastline are drawn into the terrain with crisp edges |
| `water_max_vertices` | Water vertex cap | `512` | 16 to 1024, step 16 | the most points one lake or coastline keeps when it is drawn: higher shows more shoreline detail, lower redraws faster on a slow device |
| `water_raster` | Water raster path | `numpy` | `numpy`, `qt` | how water is filled into the terrain image: numpy is the fast fill and the default; qt is the older, slower fill, kept for comparison |
| `water_polygon_max_nm` | Water polygon cutover (NM) | `20` | 0 to 320, step 5 | above this map range, water comes from the terrain pack's own coarser water mask instead of the crisp lake and coastline outlines, which is faster; packs without a mask always draw the outlines |
| `map_perf_log` | Perf: log summary | off | on / off | writes a summary of drawing times and frame counts to the log every 2 seconds, to diagnose a slow map on a bench. Leave it off in the aircraft |
| `map_perf_overlay` | Perf: overlay chip | off | on / off | draws a small chip of drawing-time figures on the map, to diagnose a slow map on a bench. Leave it off in the aircraft |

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
| `xplane_import` | X-Plane importer | off | on / off | take an edit made in X-Plane's flight plan into the route (fix-gateway crossfill with XFILL 2): rebuilt from this page's navdata and committed, or refused by name. Turn it on for one display only |
| `columns` | Columns | `DTK,DIS,CUM` |  | comma-separated FPL page data columns, in order; choices DTK, DIS, CUM, ETE, ETA |
| `keypad` | On-screen keypad | on | on / off | show the gloved-finger on-screen keypad on the Entry/Direct To Waypoint pages and any text/lat-lon prompt |
| `keyboard` | Physical keyboard | off | on / off | let a physical keyboard drive an open ident-entry surface (Entry page, Direct To page's Waypoint tab, or a text/lat-lon prompt) while it is open |
| `default_page` | Default page | `fpl` | `fpl`, `entry` | page shown when the instrument first paints |
| `hmi_group` | HMI group | empty |  | optional name so 'flightplan page'/'flightplan direct to' HMI actions can target this instrument; blank = every flight_plan instrument on the screen |
| `active_color` | Active leg colour | `#ff00ff` | colour | colour of the active (TO) leg's row |
| `future_color` | Future leg colour | `#ffffff` | colour | colour of upcoming (not yet flown) legs |
| `past_color` | Past leg colour | `#808080` | colour | colour of already-flown legs |
| `row_height_mm` | List row height (mm) | `14` | 6 to 30, step 0.5 | physical height of one flight-plan row on the glass. Geometry, not text size: it sets the row pitch, the type icon and the row font. A taller pane shows MORE legs at this height rather than fewer, larger ones. Needs screenDiagonalInches to be correct for the device. |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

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
