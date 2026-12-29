# Moving Map

The moving map shows where you are over terrain, water, roads, airports, navaids,
airspace and the flight plan. On the bench panel it fills the **Map** tab of the
right-hand tab column. The instrument type is `moving_map`.

![The bench's Map tab on the KSMX RNAV 30, 10 nm north up: the flown leg grey, the active leg to CIMSO magenta with CIMSO ringed, the legs ahead white with their altitude constraints, the missed approach dashed, airways in blue, roads in grey, and the yellow ownship arrow](../images/map/bench_map_approach.png)

## Reading it

| Element | What it shows |
|---|---|
| **Status chip** (top left) | The range and orientation: `10 NM  NORTH UP` or `10 NM  TRK UP`. `NO POS` is added when the position is stale, `TERR UNAVAIL` when `terrain_mode` is `caution` and there is no usable GPS altitude (`TALT`), `TFC OFF` while the traffic layer is off and `DCLTR -1` to `DCLTR -4` last while a declutter level hides layers. |
| **Ownship** | An arrow pointing along your ground track, yellow by default. It turns grey when the position or the ground track is old, bad or failed. While the radar is on, a dark ring outlines it so it stands out on every radar colour. |
| **Range rings** | Rings at half and full range by default, labelled with their distance in nm. |
| **Terrain** | Shaded relief coloured by elevation, from green at sea level to white at 14,000 ft, lit from the north-west. Water is blue. |
| **Roads** | Grey, wider and bolder for bigger roads. |
| **Rivers** | Thin blue lines. |
| **VFR charts** | The FAA Sectional, with the TAC where one covers the area at close range, over the relief and under everything else. Shown in the VFR map style, at 40 nm and below; above that the map is the standard map. Needs the charts pack (`charts_path`) and `layer_charts`. |
| **Airports** | Magenta. A hard-surface airport is a circle with its runways drawn inside at their real orientation. A field with a runway over 8,069 ft shows the runways alone, and a soft field is a plain circle. Zoomed in far enough, runways draw to true size. |
| **Navaids** | A VOR is a hexagon with a centre dot, an NDB a stippled disc. The label is the ident, with the frequency at 40 nm and below. |
| **Waypoints** | Open triangles with idents, at 20 nm and below, when the layer is on. |
| **Airways** | Blue lines, with each airway's ident at 80 nm and below, when the layer is on. With a procedures pack set, they are the airways the flight plan routes on. |
| **Airspace** | As on the sectional: Class B solid blue, Class C solid magenta, Class D dashed blue, special-use areas with a hatched border inside the line (blue for prohibited, restricted and warning areas, magenta for MOAs and the rest). At 40 nm and below each sector is labelled: Class B and C the ceiling over the floor in hundreds of feet, Class D the ceiling in a dashed box, special use its name over ceiling/floor. Class D shows at 80 nm and below, the rest at 160 nm and below. Needs the airspace pack (`airspace_db_path`). |

Towered and untowered airports look the same today; there is no obstacle
layer on the map, and the airspace layer has no NOTAM or TFR airspace.

### The flight plan

| Drawn as | Means |
|---|---|
| Magenta line | The active leg. The waypoint you are flying to is ringed in magenta. |
| White line | Legs ahead. |
| Grey line | Legs already flown. |
| Dashed line | Missed-approach legs. |
| Dotted line | Vector legs. |
| Racetrack | A hold or procedure turn, drawn as its pattern. |
| Entry at a hold | The parallel or teardrop entry fix-gateway's engine will fly into the next hold, and its name (`PARALLEL`, `TEARDROP` or `DIRECT`, or `PAR`/`TDP`/`DIR` on a small map) above the hold fix, at 80 nm and below. Dashed while it is the engine's prediction, solid once the engine reports it is flying that entry. A direct entry draws nothing but the name. With a gateway that does not publish the entry, the racetrack is drawn alone. |
| Rounded corner | A fly-by turn: the arc fix-gateway's engine will fly at that waypoint. The leg into it ends at the middle of the arc, where the engine moves on to the next leg. A corner stays square where the engine turns no arc, or where a leg next to it is too short or is a hold or vector. |
| Magenta line from where you were | An off-route Direct-To. |
| Dashed magenta line past the runway | The extended final course, 5 nm, while the plan is suspended at the missed approach point. |
| Magenta line through the waypoint, in OBS | GPS OBS: the course you set, through the waypoint you are flying to. It runs 30 nm or 1.5 map ranges each side of the waypoint, whichever is longer. The plan's leg into that waypoint is then drawn white, like the legs ahead. See [Flight Plan](Flight-Plan#the-menu). |

A line longer than 110 nm is drawn along its great circle, through points no
more than 20 nm apart, so it shows the course the engine flies. This applies to
plan legs, hold and procedure-turn patterns, the Direct-To line and the OBS
line.

Waypoint symbols follow their type: hexagon for a VOR, stippled disc for an
NDB, triangle for a fix, circle for an airport, filled diamond for a user
waypoint and filled square for a point made on the map. Labels carry `IAF`,
`FAF`, `MAP` or `MAHP` where the procedure says so, and altitude constraints
are drawn with chart-style bars: a bar above for at-or-below, below for
at-or-above, both for at. Where the airport, navaid or waypoint layer already
shows the place, the plan keeps that layer's symbol and ident and adds only
the ring and the role.

![The bench in the WINCH hold, 10 nm north up: the hold drawn as a magenta racetrack at WINCH, with the coastline, Avila and the airports around San Luis Obispo](../images/map/bench_map_hold.png)

### Traffic

With the traffic layer on (the default) and fix-gateway publishing ADS-B
traffic, each target is drawn at its position:

| Drawn as | Means |
|---|---|
| White arrowhead | A target, pointing along its track. A diamond when its track is not known. |
| Number by the symbol | Relative altitude in hundreds of feet: `+05` is 500 ft above you, `-12` is 1,200 ft below, `00` is level. It sits above the symbol for traffic above you and below it otherwise. `--` when the target's altitude or your pressure altitude (`PALT`) is not available. |
| Arrow to the right | The target is climbing or descending at 500 ft/min or more. |
| Yellow, flashing | An alerted target. |
| Open outline | A target with degraded position accuracy (NIC or NACp of 4 or less). |
| Grey, dashed | A stale target, with no recent report. It goes when fix-gateway drops it, or 12 seconds after its last report at the latest. |

An amber **TFC FAIL** at the bottom left (beside the **LAYERS** key, when the map has one) means the traffic source has failed or
stopped reporting after it was working, so an empty map does not mean an empty
sky. An installation that has never had traffic shows nothing.

Traffic from the internet (fix-gateway's `tfcnet` plugin) is drawn exactly as
receiver traffic is, and labelled: a legend box at the bottom right, above the
METAR and RADAR legends, says **TFC (NET)**. A failed internet source adds
**NO NET TFC** in amber above it, in place of **TFC FAIL**. Internet traffic is late and stops with the data link; it is
never an alert.

You can turn traffic off: the **TRAFFIC** button (`buttons/map-traffic.yaml`),
the Traffic key in the layer panel, or a control head's TRAFFIC key. While it
is off the chip at the top left says **TFC OFF**, and a target in alert is still
drawn, flashing yellow, as is **TFC FAIL**. Turning traffic off removes the
picture, never an alert. Declutter never hides traffic.

### Glide ring

With the glide layer on, the map draws the engine-out glide reach that
fix-gateway's `glide` plugin computes: an outline around your aircraft through
its 36 published radials, one every 10 degrees. It is an estimate, and the
label at the bottom left says so: `GLIDE EST`. The display computes no reach
of its own; it draws what the gateway publishes.

| Label | Meaning |
|---|---|
| `GLIDE EST` | The ring is up. |
| `GLIDE EST  WIND HELD` | The ring and the marked airports use the wind from before a turn or slip, held while the wind cannot be measured. |
| `GLIDE EST  NO AIRPORTS` | The ring is up, but the gateway has no airport data, so no airport is marked. |
| `GLIDE NO PERF`, `NO POSITION`, `NO HEIGHT`, `NO WIND`, `NO AIR DATA`, `NO TERRAIN` | No ring: the input named is missing or stale (`+1`, `+2` when more than one is). |
| `GLIDE NO DATA` | No ring: the gateway is not publishing the glide keys (the plugin is off, stopped, or the gateway is too old). |

Each airport the gateway lists as reachable is marked with a ring around its
symbol, on the airports layer. The layer is off at power-up. Turn it on with
the **GLIDE** button (`buttons/map-glide.yaml`), the Glide key in the layer
panel, or `layer_glide` on the screen; it follows `MAPGLIDE`. Declutter level
4 hides it, with the airports. The look (colour, line, label wording, airport
mark) is not final.

### Weather

Two weather layers come from the fix-gateway the display is connected to, over
the same link as the [weather page](Widgets-Navigation#weather_page). They need
a gateway running a weather source: FIS-B from a `stratux` plugin with
`fisb: true`, or the internet from its `wx_online` plugin. Both are off by
default. A screen turns them on with `layer_nexrad` and
`layer_flight_category`; on a map that binds `nexrad_key` and
`flight_category_key`, the RADAR and METAR buttons switch them.

**Radar.** NEXRAD radar, drawn under every symbol: over the terrain, rivers and roads,
under the range rings, airways, airports, navaids, the route and traffic.
Precipitation from 20 dBZ is green, from 30 yellow, from 40 red and from 50
magenta; below 20 dBZ nothing is drawn. A legend at the bottom right shows the
colours, `RADAR` and the observation time of the oldest block on screen
(`RADAR 300854Z`), and `Echoes may be older than shown`. Only blocks the
gateway marks current are drawn. Declutter never hides the radar.

**Flight category.** A dot on each airport the airports layer draws, from that
station's newest current METAR: VFR green, MVFR blue, IFR red, LIFR magenta,
each inside a dark ring. An airport with no current METAR gets no dot; no dot
never means VFR. A legend reading `METAR` and the four categories sits at the
bottom right, above the radar legend. The dots go with the airports: where the
airports are hidden by range or declutter, so are the dots.

| On a legend | Means |
|---|---|
| `RADAR: waiting for gateway`, `CATEGORIES: waiting for gateway` | No answer yet. |
| `RADAR: no blocks in view` | The gateway answered with no radar for this area. |
| `PARTIAL: zoom in for all` | The gateway cut the radar at its block limit. Only part of the picture is drawn. |
| `NO FIS-B: last uplink DDHHMMZ` | The gateway says FIS-B is not being received. What it still holds is current by its own rule and stays drawn. |
| `NO NET WX: last fetch DDHHMMZ` | The same, for the internet source's fetches. |
| `RADAR NOT UPDATED`, `CATEGORIES NOT UPDATED` | No good answer for three refresh periods (`nexrad_refresh_s`, 15 s, and `flight_category_refresh_s`, 30 s). The radar or the dots are taken off. |
| `NO FIS-B: no receiver on the gateway` | The gateway has no weather source. Nothing is drawn. |
| `NO RADAR: ...`, `NO CATEGORIES: ...` | The gateway is too old for the request, did not answer, sent an answer that could not be read, or refused the request. |

With the internet source the legends read `RADAR (NET)` and `METAR (NET)`.
Neither layer gives a distance, bearing or time to a cell, and neither draws an
alert: radar on the map is for strategic avoidance.

### What hides as you zoom out

| Item | Shown at or below |
|---|---|
| Waypoints | 20 nm |
| VFR charts | 40 nm |
| Airport idents, navaid frequencies, airspace labels | 40 nm |
| Airport symbols, airway labels, flight-plan labels and constraints, Class D airspace | 80 nm |
| Navaids, airways, flight-plan symbols, other airspace | 160 nm |
| Roads | 5 nm for secondary roads up to 80 nm for motorways |

Above 80 nm, airports with a hard runway of at least 5,000 ft still draw, as
symbols without idents, out to 250 nm. Where airports crowd together, the two
with the longest runways in each patch of the map are kept. Every range in this
table is a map option (`airports_max_nm`, `airports_far_max_nm`,
`navaids_max_nm` and so on); see
[the full option list](Widgets-Navigation#moving_map).

### ND mode: EXPANDED MAP

With `nd_mode: expanded` the map is drawn as a navigation display. It is
track up whatever `orientation` says, unless a bound `orientation_key` turns
it north up; then it is drawn as the [CTR MAP](#ctr-map) rose. Ownship sits
82% of the way down, whatever `ownship_position` says. The selected range reaches the compass
arc instead of the top edge.

![ND EXPANDED on the bench's map panel, 10 NM, tracking 072 toward KSBA: the compass arc with the TRK 072 MAG box, GS, TAS and wind top left, KSBA with its ETA and distance top right, ARPT, WPT and STA bottom left, and the vertical deviation scale at the right edge](../images/aer5085_nd_expanded/panel/nd_approach_standard.png)

| Element | What it shows |
|---|---|
| **Compass arc** | At the selected range, ticks every 5°, a numeral every 30° in tens (`6` is 060). Labelled magnetic: the map turns by true track, and the arc is offset by `MAGVAR`, so the bearing under the pointer is the TRK box's. With no `MAGVAR` published the arc reads true. |
| **TRK box** | `TRK`, the magnetic track and `MAG` over the top of the arc, with a pointer under it. Grey when `TRACKM`, or `TRACK` where the gateway publishes it, is old, bad or failed. The box (not the pointer) also greys when `GS` is old, bad or failed, as the HSI drops its track diamond. |
| **Heading bug** | The selected heading (`HEADBUG`), a cyan notched bug just outside the arc, as on the HSI. On the arc it shows only while the selected heading is within the arc's sector; on the CTR MAP rose it always shows. Grey when `HEADBUG` is old or bad; removed when it has failed. |
| **Top left** | `GS` and `TAS`, then the wind as direction°/speed with an arrow pointing the way it blows. |
| **Top right** | The active waypoint in magenta, its ETA in UTC (`HHMM.Mz`, now plus `WPETE`) and its distance in NM. Only while a plan is active (`FPLSTATE` not 0); ETA and distance are left out in the `VECTORS` phase. |
| **Bottom left** | The map layers that are drawn, in cyan: `ARPT` (airports), `WPT` (waypoints), `STA` (navaids), `WXR` (radar). A layer the declutter level hides is not listed. With the layer panel on, the list sits above the LAYERS key. |
| **Vertical deviation scale** | Right edge, from `GSI`, with a magenta diamond pointer. Hidden when `GSV` is published and below 0.5 (no glidepath). When the scale is up and `GSI` is stale, bad or failed, the diamond is removed and a red `GS` flag shows, as on the HSI. This includes an older gateway that publishes no `GSV`. |

A failed value in a data block reads red `XXX`; an old or bad one is grey. A
key fix-gateway does not define is left out.

#### CTR MAP

With `nd_mode: ctr` the map shows the same elements around a full compass rose,
with ownship at the centre of the panel. The rose is at the selected range, so
the range reaches the same distance ahead and behind. It is sized to fit the
panel under the TRK box, clear of the deviation scale.

**North up.** On a map whose `orientation_key` says north up (`MAPORIENT`
1), the ND is drawn north up as this centred rose, in either ND mode. The
rose reads magnetic, and the pointer under the TRK box moves round the rose
to your track. The ND mode is kept, so track up brings the arc back.

![ND CTR MAP on the bench's map panel, 10 NM, tracking 072 toward KSBA: the full compass rose round the centred ownship, with the same TRK box, data blocks and deviation scale as EXPANDED](../images/aer5262_nd_ctr/panel/nd_ctr_approach_standard.png)

## Using it

- **Zoom:** pinch, or the mouse wheel on a desktop. Zoom is continuous between
  the smallest and largest range on the **range ladder**. The RANGE - and +
  buttons step through the ladder's ranges instead. With the map's range on
  the knob (a `focus: MAPRANGE` button), the inner knob zooms smoothly, 1.25x
  a detent and clockwise wider; the outer ring steps the ladder; a push snaps
  to the nearest rung.
- **Range on the knob:** a `focus: MAPRANGE` button (stock
  `buttons/map-range-focus.yaml`, **MAP RNG**) gives the knob to the map. The
  range text in the status chip gets the cyan ring. A touch on the range text
  keeps the knob; a touch anywhere else on the map pans and releases it.
  Touching the map never takes the knob.
- **Pan and rotate:** drag to pan; twist two fingers to rotate. Shift- or
  Ctrl-drag rotates with a mouse.
- **Back to your position:** double-tap, or tap the amber **CTR** chip in the
  top right. The map re-centres by itself 30 seconds after the last gesture.
- **Orientation** is track up or north up. It is set in the configurator, or
  switched by a key bound to the map. Track up puts the true ground track
  (`TRACK`) at the top, so your path over the ground runs straight up the
  screen; the ownship arrow points along the true track in north up. Below
  5 kt `GS` the track is noise, so the map, the ownship arrow and the ND's TRK
  box hold the last track from above 5 kt, and follow again above it. A `GS`
  that is missing, old, bad or failed holds nothing.
- **Map buttons:** one stock button per toggle turns a layer, the style, the
  radar or the METAR dots on and off: `buttons/map-airports.yaml`,
  `map-waypoints`, `map-navaids`, `map-airways`, `map-roads`, `map-rivers`,
  `map-style`, `map-radar`, `map-metar`, `map-traffic`, `map-airspace`,
  `map-orientation`, `map-nd` and `map-glide`.
  Each writes one shared key (`MAPAIRPORTS` ... `MAPRIVERS`, `MAPSTYLE`,
  `MAPRADAR`, `MAPMETAR`, `MAPTRAFFIC`, `MAPAIRSPACE`, `MAPORIENT`,
  `MAPNDMODE`, `MAPGLIDE`). A
  toggle lights green while it is on; the style button reads STD, NAV or VFR, the
  orientation button TRK UP or N UP, the ND button ND OFF, ND ARC or ND CTR.
  In north up the ND button skips the arc, which the map draws as the
  centred rose: off, centred, off, and a held ND ARC reads grey. A
  control head reaches the same toggles by pulsing the button's slot
  (`TSBTN{id}53` to `TSBTN{id}63`, `TSBTN{id}66` for the orientation and
  `TSBTN{id}67` for the ND, which the Tessera map page's ORIENT and ND keys
  pulse, `TSBTN{id}68` for GLIDE), so the head and the glass always
  agree. On every screen, not only while the button shows, if the panel
  binds the slot: a panel from the configurator does, for the keys its maps
  follow; a hand-made panel copies the entries in
  [The map page's keys](Widgets-Text-and-Interactive#the-map-pages-keys). The map follows a key only if it is bound (`layer_keys: MAP`,
  `map_style_key`, `nexrad_key`, `flight_category_key`, `orientation_key`,
  `nd_mode_key`); the stock map screens bind all six. The navigation display follows
  `MAPORIENT` too: north up, it is drawn as the centred rose (see
  [CTR MAP](#ctr-map)).
- **Layer panel:** with `layer_panel` on, a **LAYERS** key at the bottom left
  opens one-tap toggles for airports, airspace, waypoints, navaids, airways,
  roads, rivers, glide and traffic. A filled key is on, an outline is off, and a dimmed key
  tagged `DCLTR` is on but hidden by the declutter level. With
  `layer_keys: MAP` the panel writes the same keys as the map buttons. The
  route and terrain have no toggle; traffic off shows `TFC OFF`. On a map
  with the charts, a last **VFR CHARTS** key is the VFR style: on switches the
  map to VFR, off back to the style it had, and it reads whatever the STYLE
  button set.
- **Radar on the map:** with `nexrad_control` on, a tap on the radar legend
  turns the radar off and leaves a **RADAR OFF** key that turns it back on.

### Tap something

Tap a symbol and the map puts a pointer on it and opens a banner along the
bottom: the ident and type, then the bearing and distance from you, the
terrain elevation and any frequency. Tap where several symbols overlap and you
get a list to choose from; tap open ground and you get a **MAP POINT** at that
position.

![Tap on RZS: the pointer on the VOR, and the banner with RZS VOR, 012° 7.8 NM, ELEV 3596 FT, 114.9 and its five keys (an earlier bench capture, no position)](../images/fp10_map_edit/01_tap_rzs_banner.png)

| Key | What it does |
|---|---|
| **DIRECT TO** | Fly direct to it. A toast says `DIRECT TO <ident>`, or `REJECTED:` and the reason. |
| **INSERT** | Insert it into the flight plan, in the nearest leg. A toast says `INSERTED <ident>`. After the engine refuses a change, the route on the bus is not the one being flown: nothing is inserted, the banner stays, and the toast reads `ROUTE NOT LOADED: SEE FPL`; the [Flight Plan](Flight-Plan) page shows why. Needs an engine that publishes `FPLLDSEQ`. |
| **CREATE WPT** | Make a user waypoint here, on the Flight Plan tab. |
| **INFO** | Open its details on the Flight Plan tab. |
| **TUNE ADF** | NDBs only: tune the ADF to its frequency, written to `ADF1FREQ`. A toast says `ADF <ident> <kHz> KHZ`, the kHz to one decimal. The key shows only when the gateway has `ADF1FREQ` and the frequency is one an ADF can tune (190.0 to 1799.5 kHz, in 0.5 kHz steps). |
| **X** | Close the banner. |

**DIRECT TO** and **INSERT** need fix-gateway's flight-plan engine; without it
they are greyed. **CREATE WPT** and **INFO** bring the Flight Plan tab forward.
See [Flight Plan](Flight-Plan).

## When data is missing

- **`NO POS`** and a grey ownship: `LAT` or `LONG` is old, bad or failed. The
  map stays at the last position it had.
- **`TERR UNAVAIL`** in the status chip: `terrain_mode` is `caution` but the GPS
  altitude `TALT` is old, bad, failed or missing. The hazard bands are not
  drawn; the plain relief stays.
- **A layer is empty:** first look for `DCLTR -n` on the status chip: a
  declutter level hides that layer (DCLTR steps it back to 0). Otherwise its
  navdata pack is not installed, its path is not set, or the pack is
  damaged or the wrong kind. The map does not say which; check
  [Data Status](Data-Status-Updates-and-Notices). A damaged or wrong pack is
  refused when the map starts, with one line in the log:
  `<reader>: refusing <path>: <reason> -- disabled`.
- **No radar or METAR dots:** read the legend; see [Weather](#weather).

## Customizing

### In the configurator

Select the map in the Panel Editor; its options are in **Properties**. The most
used, with defaults and the bench panel's value where it differs:

| Option | Default | Bench | What it does |
|---|---|---|---|
| Range (`range_nm`) | 10 nm | | Distance from the ownship to the top edge at start; to the compass arc in ND mode. |
| Range ladder (`range_ladder`) | `2,5,10,20,40,80,160` | `2,10,50,200,500,2000` | The ranges the buttons step through; also the zoom limits. |
| Range control key (`range_key`) | | | A FIX key that carries the range in NM, normally `MAPRANGE`. The map publishes its range there, and a write lands on its nearest rung. RANGE - and + (`step value`) step this map's ladder. |
| Zoom rail (`zoom_rail`) | off | | A one-finger zoom strip down one edge. |
| Orientation (`orientation`) | `track_up` | `north_up` | |
| Orientation control key (`orientation_key`) | | | A FIX key: 0 track up, 1 north up. |
| ND mode (`nd_mode`) | `off` | | `expanded` draws the [ND EXPANDED MAP](#nd-mode-expanded-map); `ctr` draws [CTR MAP](#ctr-map). |
| ND mode control key (`nd_mode_key`) | | | A FIX key: 0 off, 1 expanded, 2 ctr. |
| Declutter level (`declutter`) | 0 | | 1 hides roads, rivers and the VFR charts, 2 also airways, 3 also fixes, 4 also navaids, airports, airspace, the METAR dots and the glide ring. The route, traffic, terrain and radar always stay; only traffic's own toggle turns it off. |
| Declutter control key (`declutter_key`) | | | A FIX key: the level, 0 to 4, normally `MAPDCLTR`. The DCLTR button (`buttons/map-declutter.yaml`) and the Tessera map page's DECLUTTER key step it 0, 1, 2, 3, 4, 0. At start a level other than 0 already in the key (restored from the last run, or set by another display) wins over `declutter`; a 0 in the key is replaced by `declutter` when that is not 0. |
| Declutter table override (`declutter_levels`) | | | Moves a layer in that table, e.g. `airports:2`. |
| Layer panel (`layer_panel`) | off | | The LAYERS key and its panel of toggles. |
| Layer control key prefix (`layer_keys`) | | | `MAP` binds the toggle layers to `MAPAIRPORTS`, `MAPAIRSPACE`, `MAPFIXES`, `MAPNAVAIDS`, `MAPAIRWAYS`, `MAPROADS`, `MAPRIVERS`, `MAPGLIDE` and `MAPTRAFFIC`. |
| Layer: radar (`layer_nexrad`), Radar control key (`nexrad_key`) | off | | The radar, and the key that carries its on/off, normally `MAPRADAR`. |
| Radar toggle on the map (`nexrad_control`) | off | | The legend and RADAR OFF key turn the radar off and on. |
| Layer: flight category (`layer_flight_category`), Flight category control key (`flight_category_key`) | off | | The METAR dots, and the key that carries their on/off, normally `MAPMETAR`. |
| Touch gestures (`touch_gestures`) | on | | Off ignores every touch and the wheel. |
| Gesture auto-revert (`gesture_timeout`) | 30 s | | 0 stays where you leave it. |
| Ownship position (`ownship_position`) | 50 | | Percent up from the bottom; 30 shows more ahead. |
| Map style (`map_style`) | `standard` | | `nav_only` drops the relief for a black background. `vfr` is the standard map with the VFR chart; a map that cannot draw the chart takes `standard`. |
| Map style control key (`map_style_key`) | | | A FIX key: 0 standard, 1 nav only, 2 VFR, normally `MAPSTYLE`. The STYLE button (`buttons/map-style.yaml`) cycles it, and the map repaints in the new style at once. A map with no chart to draw steps over VFR. |
| Terrain mode (`terrain_mode`) | `relief` | | `caution` lays the synthetic vision's hazard bands over the relief: amber within 1,000 ft below you, red within 500 ft, magenta above you. Near an airport, the runway environment gets no band. The height is the GPS altitude (`TALT`), never the altimeter, so the baro setting does not move the bands. Without a GPS altitude the bands are not drawn: the plain relief stays and the map shows TERR UNAVAIL. |
| Terrain hazard palette (`terrain_palette`) | `clearance` | `subdued`, `high_contrast` | The band colours in `caution` mode, the same schemes as the synthetic vision palette. |
| Caution and warning clearance (`clearance_green_ft`, `clearance_yellow_ft`) | 1,000 ft, 500 ft | | The band thresholds in `caution` mode, the same defaults as the synthetic vision. |
| Layer: terrain / roads / rivers / airports / navaids / airspace / flight plan / traffic / range rings | on | | |
| Layer: glide ring (`layer_glide`) | off | | The engine-out glide reach from fix-gateway's `glide` plugin; see [Glide ring](#glide-ring). |
| Layer: waypoints (`layer_fixes`) | off | on | |
| Layer: airways (`layer_airways`) | off | on | |
| Procedures db path (`procedures_db_path`) | | the installed pack | The airways layer draws the CIFP airways from this pack, the same legs the flight plan inserts and flies. Empty, or a pack that will not open: the NASR airways from the navaid db. The published pack covers the lower 48 only, so with it set the Alaska, Hawaii and oceanic airways are not drawn. |
| Layer: VFR charts (`layer_charts`) | off | | Allows the VFR style, which draws the FAA Sectional and TAC charts. The STYLE button and the layer panel's VFR CHARTS key switch it; with this off, or no charts pack, the STYLE button skips VFR and the panel has no VFR CHARTS key. |
| VFR charts path (`charts_path`), max range (`charts_max_nm`) | , 40 nm | | Where the charts packs are installed: on the device the `charts` directory under the data root (`/data/makerplane-data/charts`), which covers every installed region. The Data Status page shows the path under the VFR Charts row. The max range is the range above which the charts are hidden. |
| Range ring fractions (`range_ring_fractions`) | `0.5,1` | | |
| Terrain tile path, Airport db path, Airport provider packs dir, Navaid db path, Airspace db path (`airspace_db_path`), Roads db path, Water db path | | the installed packs | Where each navdata pack is installed. Extra airport packs (for example Canada) under the provider packs dir draw with the NASR airports, as they do in the synthetic vision. |

Ring colour, width and label position, road and river colours, the water
rendering options and the gesture thresholds are in the same Properties list.

### In YAML

Trimmed from the bench panel:

```yaml
- type: moving_map
  options:
    orientation: north_up
    range_ladder: 2,10,50,200,500,2000
    layer_airways: true
    layer_fixes: true
    terrain_mode: relief
    tile_path: /data/makerplane-data/terrain/tiles
    nasr_db_path: /data/makerplane-data/navdata/current/airports.sqlite
    navaid_db_path: /data/makerplane-data/navaids/current/navaids.sqlite
    water_db_path: /data/makerplane-data/water/current/water.sqlite
    highway_db_path: /data/makerplane-data/highways/current/highways.sqlite
```

Each data option takes the path where `pyefis-data` installs that pack, under
the updater's data root. The root is `~/makerplane-data` unless `root:` in
`~/.makerplane/pyefis/data.yaml` names another; the bench panel above uses
`/data/makerplane-data`. The Data Status page shows the full path under each
installed pack's row.

| Option | Pack | Path under the data root |
|---|---|---|
| `tile_path` | terrain | `terrain/tiles` |
| `nasr_db_path` | airports (navdata) | `navdata/current/airports.sqlite` |
| `airport_provider_dir` | airport provider packs | `airports` |
| `navaid_db_path` | navaids | `navaids/current/navaids.sqlite` |
| `airspace_db_path` | airspace | `airspace/current/airspace.sqlite` |
| `procedures_db_path` | procedures | `procedures/current/procedures.sqlite` |
| `water_db_path` | water | `water/current/water.sqlite` |
| `highway_db_path` | roads | `highways/current/highways.sqlite` |
| `river_db_path` | rivers | `rivers/current/rivers.sqlite` |
| `charts_path` | VFR charts | `charts` |

The airport provider packs and the charts are installed one folder per region;
point the option at the folder named here and every installed region is found.
The obstacle database is a synthetic vision option; see
[Attitude and Synthetic Vision](Attitude-and-Synthetic-Vision#in-yaml).

### Feeding it

The map reads `LAT`, `LONG`, `TRACK`, `TRACKM`, `GS` (to hold the track when
slow), `TALT` (caution mode's height) and `MAGVAR`, and the flight-plan
keys fix-gateway's flight-plan engine publishes. ND mode also reads `TAS`,
`WINDDIR`, `WINDSPD`, `WPDIS`, `WPETE`, `GSI` and `GSV`. The traffic layer
reads fix-gateway's traffic block (`TFCCOUNT`, `TFCSRC` and the `TFCn...` slot keys) and
`PALT`; the fly-by arcs come from `FPLfTA`. The map writes `DTOID`, `DTOLAT`,
`DTOLON`, `DTOTYPE` and `FPLCMD` for a Direct-To, the route block for an
insert, its range in NM to `range_key` when one is set, and its declutter
level and layer toggles to their keys when they are bound. The radar and the
METAR dots are not FIX keys: the map asks the gateway for them over netfix
(`@xnexrad`, `@xstations`). See [FIX Database Keys](FIX-Database-Keys).

## See also

- [Flight Plan](Flight-Plan)
- [The HSI](The-HSI)
- [Flight Plan Engine](https://github.com/billmallard/fix-gateway/wiki/Flight-Plan-Engine) (fix-gateway wiki)
