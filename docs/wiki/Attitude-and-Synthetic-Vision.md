# Attitude and Synthetic Vision

The attitude display fills the background of the panel. It shows pitch, bank
and slip over a synthetic view of the terrain ahead, drawn from the aircraft's
position and the device's terrain data. The instrument type is `virtual_vfr`
with synthetic vision (SVS) turned on. The same attitude symbology without
terrain is `atitude_indicator`.

> pyEFIS is not certified. Do not use it as the sole source of attitude
> information in instrument meteorological conditions. Fly with independent
> standby attitude, airspeed and altitude instruments: ones that share no
> sensor, computer, software, power source or display with pyEFIS.

![The bench banked in the WINCH hold over the sea at about 3,990 ft and 95 kt: pitch ladder and bank scale tilted, the aircraft symbol, the mode strip reading GPS and ALT 4000, and the coastline in elevation colours beyond the water](../images/attitude/bench_turn_over_water.png)

## Reading it

| Element | What it shows |
|---|---|
| **Aircraft symbol** | Fixed. On the bench panel it is the `garmin` style: a yellow two-tone bat wing with a short bar each side at horizon level. |
| **Horizon line** | White, drawn over the terrain at zero pitch. |
| **Pitch ladder** | Lines every few degrees, numbered every **Numbered division** (5° on the bench panel, 10° by default). Lines more than the **Pitch label range** from your pitch fade out. |
| **Bank scale** | An arc with marks at 10, 20, 30, 45 and 60 degrees, a fixed white datum at the top and a pointer that turns with the aircraft. Both turn amber past the **Excessive-bank caution** setting, 60° of bank by default, so a 45° or 50° steep turn does not light it. |
| **Bank bug** | Optional. A cyan arrow outside the bank scale at the target bank you set, on both sides, with a cyan band 5° either side of it over the scale. Hold the turn with the white pointer inside the band. Set it by touching the bank scale and turning the knob; 0 is off. Hidden past 65° of bank with the other de-clutter. See [below](#bank-bug). |
| **Standard-rate marks** | Two small diamonds on the arc at the bank for a standard-rate turn (3° per second) at your true airspeed, capped at **Max indicated bank** (25°). See [Flying training turns](#flying-training-turns). |
| **Slip/skid indicator** | The ball just under the bank pointer. It moves sideways with `ALAT` and turns amber at 0.25 g and beyond, but not while `ALAT` is old, bad or failed. |
| **Flight path marker** | A green circle with wings: where the aircraft is actually going, from GPS track, groundspeed and vertical speed. See [below](#flight-path-marker). |
| **Horizon heading marks** | Optional compass ticks along the horizon line, with labels: `N`, `E`, `S`, `W`, or the heading in tens (`33` is 330). |
| **Recovery chevrons** | Three amber chevrons pointing back to the horizon at an unusual attitude. |
| **Flight director** | Magenta command bars with a black outline, while the flight director is on. Fly the aircraft symbol into them. See [below](#flight-director). |
| **Pitch-limit indicator** | Two short bars, three ticks on each, either side of the aircraft symbol, at the pitch where `AOA` would reach the stall-warning AOA (the `Warn` aux of `AOA`). It appears once that margin is 8° or less, amber while there is margin left and red at or past it. It stays on at an unusual attitude, and is hidden while `AOA` is old, bad or failed or has no `Warn`. |

### At an unusual attitude

Beyond 30° nose up, 20° nose down, or 65° of bank, or with the horizon off the
screen, the display declutters. The flight path marker, the flight director,
the standard-rate marks, the bank bug and the horizon heading marks go, leaving
what you need to recover.

### Bank bug

The bank bug holds a steep or standard-rate turn to a target bank. Touch the
bank scale: a cyan focus ring and a `BANK` readout appear under the slip ball.
Each knob detent moves the target 5°, from off up to 60° (or the
**Excessive-bank caution** setting, if that is lower). Push the knob, or wait
for the timeout, and the edit ends with the value kept.

A cyan arrow then marks the target outside the scale on both sides, so the
second turn of a steep-turn pair is already set. A cyan band covers the scale
from 5° under to 5° over the target (**Bank bug tolerance**). The scale turns
under the fixed white pointer as you bank: with the pointer inside the band,
you are within tolerance. If the band is off to one side, roll toward it.

The value is the FIX key `BANKBUG`, so every display on the bus shows the same
bug. If the gateway does not define `BANKBUG`, there is no bug and touching the
scale does nothing.

### Flying training turns

The attitude display has a cue for each of the turns you practise for a
checkride. In each case, put the white pointer on the cue and hold it there.

| Turn | Cue | Standard |
|---|---|---|
| Standard rate | The two diamonds on the bank arc | 3° per second |
| Private steep turn | Bank bug at 45 | 45° ±5°, altitude ±100 ft, airspeed ±10 kt, roll out on the entry heading ±10° (Private Pilot ACS, Area V Task A) |
| Commercial steep turn | Bank bug at 50 | 50° ±5°, with the same altitude, airspeed and heading tolerances (Commercial Pilot ACS, Area V Task A) |
| Steep spiral | Bank bug at 60 | Do not exceed 60° (Commercial Pilot ACS, Area V Task B) |
| Chandelle, lazy eight | Bank bug at 30 | About 30°. The ACS states no bank tolerance |

**Standard rate.** The diamonds sit at the bank for a 3° per second turn at
your true airspeed (`TAS`): about 14° at 90 kt and 18° at 120 kt. They follow
airspeed until that bank reaches **Max indicated bank** (25° by default), and
then stay at 25°. Standard rate needs 25° at about 170 KTAS. Above that the
diamonds give the bank to fly, not standard rate, and your turn is slower than
3° per second. This is deliberate. AIM 5-3-8 has you turn at 3° per second,
30° of bank, or 25° of bank with a flight director, whichever needs the least
bank. Like the bank bug, the diamonds are removed past 65° of bank with the
other de-clutter.

**Steep turns.** Set the bank bug to the target before you roll in. The arrow
and band are on both sides, so a left turn followed by a right turn needs no
second setting. With the default **Bank bug tolerance** of 5°, the band is the
ACS bank tolerance: the pointer inside the band is within standard. Two other
references help with the rest of the task:

- **Heading.** Push the HDG knob at entry to sync the heading bug to your
  heading, and roll out on it. See [Setting heading and course](The-HSI#setting-heading-and-course).
- **Altitude.** Set the selected altitude (`ALTSEL`) to your entry altitude.
  It marks the altitude to hold ±100 ft on the tape. See [Selected altitude](Airspeed-Altitude-and-Vertical-Speed#selected-altitude).

**Excessive-bank caution.** The bank scale and pointer turn amber past the
**Excessive-bank caution** setting, 60° by default. A 45° or 50° steep turn
does not light it, and a steep spiral at 60° stays just under it. If your
aircraft is limited to less bank, set the caution lower in the configurator.
The bank bug then cannot be set above it.

### Flight path marker

The marker sits where the aircraft is going, not where it points. Vertically,
it uses the flight path angle: `VPATH` while it is current (not old, bad or
failed), otherwise vertical speed against groundspeed. Sideways, it shows
drift: track against heading.

- It hides below 30 kt groundspeed, when the track is meaningless.
- It hides when `VS`, `GS`, `TRACK` or `HEAD` has failed or is missing.
- It turns amber when one of them is flagged bad.

### Flight director

When an autopilot or flight director publishes a command (see
[Autopilot](Autopilot)), the display draws it in magenta with a black outline.
The colour is fixed. The cue sits above or below the aircraft symbol by the
pitch error (`FDPITCH` against your pitch) and shows the bank error (`FDROLL`
against your bank). Fly the symbol into the cue.

- **Single cue** (`fd_style: single_cue`, the default): a chevron that banks
  by the bank error. On the command it sits just above the aircraft symbol,
  which is drawn over it.
- **Cross pointer** (`cross_pointer`): a horizontal pitch bar that moves up
  and down, and a vertical roll bar that moves sideways. The roll bar is at
  full deflection at 30° of bank error.
- `off` draws no flight director. Any other value is read as `single_cue`.

It is drawn only while `FDENG` is on, `FDENG`, `FDPITCH` and `FDROLL` are all
current (not old, bad or failed), and `PITCH` and `ROLL` are valid. It goes at
an unusual attitude with the other declutter.

## Synthetic vision

The terrain ahead is drawn in the moving map's elevation colours, from green at
sea level to white at 14,000 ft, with a hazard colour only where it comes close
to you.

![The bench on the RNAV 30 approach to KSMX at about 1,750 ft: the low ground ahead in elevation greens, and the hills in the foreground in the caution colour, here the subdued palette's dark olive. Airport flags for SMX and L52 stand on the horizon](../images/attitude/bench_terrain_clearance.png)

| Colour | Terrain is |
|---|---|
| **Elevation colours** | At least the **Safe clearance** below you (1,000 ft by default). |
| **Amber** | Between the **Caution clearance** (500 ft) and the safe clearance below you. |
| **Red** | Less than the caution clearance below you. |
| **Magenta** | At or above your altitude. |
| **Blue** | Water. |

With **Terrain shading** (`svs_terrain_shading`) set to `clearance`, all terrain
is coloured by its clearance instead, with terrain clear by the safe clearance
drawn green. With **Safe-band gradient** on, it shades from olive to deep green
over the next 2,500 ft, so rising ground warms before it turns amber.

The bench panel in these pictures uses the `subdued` palette, so its caution
band is a dark olive rather than the stock amber.

**At night**, set **Scene palette** (`svs_scene_palette`) to `night`. The sky
goes dark, and the terrain, water, roads, runways and airport flags are drawn
darker. The terrain keeps the same elevation colours relative to each other.
The **panel dimmer** dims the scene further: at 100 the scene is at its full
level, and at 0 it is at a fifth of that. With no `DIM` key, or `DIM` old,
bad or failed, the scene stays at its full level. The amber, red and magenta terrain,
the obstacles and the traffic keep their full colour in either palette and at
any dimmer setting, so they stand out more as the rest of the scene dims.

![The same scene by day (top) and night (bottom), with the dimmer at 100, 50 and 10 from left to right. The magenta and amber ridge does not change](../images/svsnight1/pi5/sheet.png)

**Near an airport** the bands relax for the runway environment. Within 5 nm of
an airport, terrain lower than 400 ft above the nearest airport's field
elevation gets no amber or red band, so a normal approach does not paint the whole pattern
red. Terrain higher than that keeps its amber and red, and magenta always
shows.

![The bench on short final to runway 30 at KSMX at about 990 ft: within 5 nm of the field the low terrain gets no hazard band and keeps its elevation green, and the runway is drawn to true size, its numbers and threshold bars in the foreground. Flags for L52 and SBP stand on the horizon](../images/attitude/bench_final_runway.png)

**What else is drawn**, each from its own navdata pack:

- **Water**: lakes, rivers and coastline, in blue.
- **Roads**: motorways and trunk roads as grey ribbons to scale, out to 20 nm.
  Beyond 8 nm only motorways show. Roads hidden behind a ridge are not drawn.
- **Obstacles**: charted towers and buildings at least 200 ft tall, out to
  15 nm. White or red by their lighting, grey if unlit, magenta if the top is
  at or above your altitude. Ones hidden behind terrain are dimmed.
- **Runways**: true size from the threshold positions and width. Within 3 nm
  they get their painted markings and numbers.
- **PAPI**: lit at its published glide path angle, where the airports pack
  lists one.
- **Airport flags**: a yellow flag on a pole with the identifier (a leading `K`
  is dropped: `SMX`). A flag behind terrain is dimmed.
- **Traffic**: ADS-B targets out to 10 nm, where the aircraft would be seen,
  with the moving map's symbols: white, yellow and flashing for an alert, an
  open outline when the position is degraded, grey and dashed when the
  reports have stopped. An alert flashes between filled and outline every
  half second. The arrowhead points along the target's track relative to
  your heading; with no usable track the symbol is a diamond. Inside 2 nm
  the symbol grows, to twice its size at 1 nm. The tag is its altitude
  relative to yours in hundreds of feet (`+05`), with an arrow when it
  climbs or descends at 500 fpm or more. The tag sits above the symbol for
  traffic above you and below it otherwise. A target is never hidden by
  terrain. With no relative altitude the tag reads `--` and the target is
  drawn at your level. Targets behind you are not drawn, and a target whose
  reports have stopped is gone no later than 12 s after its last report. Display only: no
  advisories. The synthetic vision has no receiver-failure indication: no
  traffic drawn does not mean no traffic. Only the moving map shows
  `TFC FAIL`. Traffic from the internet (fix-gateway's `tfcnet` plugin)
  is labelled `TFC (NET)` at the bottom left of the attitude indicator,
  and `NO NET TFC` in amber once that source has failed.

Distance haze fades far terrain into the horizon. The haze distance grows with
altitude, from the **Haze distance** (40 nm by default) upwards. Close in, a
faint ground texture and a 300 m grid draped on the terrain give a sense of
slope and closure. Both fade out within a few miles.

**Synthetic vision is terrain awareness, not terrain clearance.** It draws only
what its data holds, in the arc ahead.

## When data is missing

| You see | It means |
|---|---|
| A grey sky and dark grey ground | An attitude input (`PITCH`, `ROLL`, `ALAT` or `TAS`) is bad. Terrain still draws over the ground. |
| A dark grey display with a red **XXX** | An attitude input has failed or is old (stopped updating), including one already failed or old, or not in the database, when the screen is built. The XXX stays level and centred. |
| An amber **SVS UNAVAIL** and no terrain | Synthetic vision is on, but `LAT`, `LONG` or the GPS altitude `TALT` is old, bad, failed or missing, `MAGVAR` is bad or failed, or the graphics could not start. |
| An amber **SVS HGT**, terrain still drawn | The GPS altitude put the view more than 30 ft under the terrain or the runway drawn there. The view is lifted to 5 ft above that surface, so the picture's height is not the input's. Check the height source. The message clears once the error is back under 25 ft. Below 30 ft the view is lifted without a message. |
| No terrain and no message | No terrain tiles were found at the **Terrain tile path**. |

![SVS UNAVAIL on the bench with the position aged out: no terrain, and the map shows NO POS. The sky and ground are grey because the attitude inputs had aged out too, and the airspeed, altitude and vertical-speed tapes show a red X for the same reason](../images/aer4243_svs_no_pos/2_after_lat_old.png)

If the graphics fail once at start-up, or three times while drawing, synthetic
vision stays off until pyEFIS restarts.

## Customizing

### In the configurator

Select the attitude display in the Panel Editor; its options are in
**Properties**. The editor preview shows a stylised backdrop (**Preview
scene**); only the device draws real terrain. Defaults are shown, with the
bench panel's value where it differs.

**Attitude**

| Option | Default | Bench | What it does |
|---|---|---|---|
| Aircraft symbol (`aircraft_symbol`) | `classic` | `garmin` | `classic` split bars and a dot; `garmin` bat wing with horizon bars; `brackets` L-brackets and a dot; `none` hides it. |
| Symbol colour (`symbol_color`) | `#ffff00` | | |
| Symbol scale (`symbol_scale`) | 1.0 | 0.6 | 0.3 to 3. |
| Horizon position (`horizon_position`) | 50 | 68 | Percent up the screen for level flight. Raise it to give the lower part of the screen to other instruments, such as the HSI. |
| Flight-path marker (`show_fpm`) | on | | |
| Pitch field of view (`pitchDegreesShown`) | 30 with synthetic vision; 50 on the attitude display alone | 40 | Degrees of pitch from the top of the widget to the bottom. Above 30 the terrain is drawn flatter than it is; see [Pitch field of view and the terrain](#pitch-field-of-view-and-the-terrain). |
| Numbered division (`numberedDiv`) | 10 | 5 | Degrees between numbered ladder lines. |
| Pitch label range (`visiblePitchAngle`) | half the pitch field of view: 15 with synthetic vision, 25 alone | 8 | Ladder lines further than this from your pitch fade out. |
| Pitch ladder opacity (`pitchOpacity`) | 0.6 | | 0 to 1. |
| Ladder stops below bank arc (`pitch_ladder_avoid_bank`) | off | on | Keeps the ladder out of the slip indicator. |
| Flight director style (`fd_style`) | `single_cue` | | `single_cue`, `cross_pointer` or `off`. See [Flight director](#flight-director). |
| Bank scale position (`bank_position`) | 50 | 63 | Percent up the screen for the bank arc's centre. |
| Bank scale radius (`bank_radius`) | 33.3 | 25 | Percent of the height. |
| Standard-rate bank markers (`drawBankMarkers`) | on | | The two standard-rate diamonds; see [Flying training turns](#flying-training-turns). |
| Max indicated bank (`bankAngleMaximum`) | 25 | | Cap for the standard-rate marks. |
| Excessive-bank caution (`excessiveBankDeg`) | 60 | | The bank scale turns amber past this. Set it per aircraft, above the steepest turn you fly on purpose. |
| Bank bug tolerance (`bankBugTolerance`) | 5 | | Half-width of the band around the bank bug. |
| Touch to set bank bug (`touch_edit`) | on | | Off makes the bank scale ignore touches. |
| Horizon heading marks (`horizon_heading_marks`) | off | on | |
| Heading label interval (`horizon_heading_label_interval`) | 20 | 30 | |

The full list, including the tick sizes and opacities, is on
[Attitude & SVS](Widgets-Attitude-and-SVS).

**Synthetic vision**

| Option | Default | Bench | What it does |
|---|---|---|---|
| Synthetic vision enabled (`svs_enabled`) | off | on | Off shows the plain sky/ground attitude. |
| Terrain tile path (`svs_tile_path`) | | `/data/makerplane-data/terrain/tiles` | Where the terrain pack is installed. |
| Obstacle / Water / Highway DB path | | the installed packs | Optional; leave one empty to drop that layer. |
| Range (`svs_range_nm`) | 50 nm | | How far ahead terrain is drawn. |
| Auto range by altitude (`svs_auto_range`) | on | | |
| Min auto range (`svs_min_range_nm`) | 8 nm | | |
| Safe clearance (`svs_clearance_green_ft`) | 1000 | 2500 | Amber below this clearance; green at and above it with `clearance` shading. |
| Caution clearance (`svs_clearance_yellow_ft`) | 500 | 1500 | Amber above this; red below. |
| Terrain palette (`svs_palette`) | `clearance` | | The clearance-band colours: `clearance` (the stock scheme), `subdued` or `high_contrast`. |
| Terrain shading (`svs_terrain_shading`) | `relief` | | `relief`: the map's elevation colours with amber, red and magenta only where clearance is low. `clearance`: every patch coloured by its clearance. |
| Scene palette (`svs_scene_palette`) | `day` | `night` after dark | `night`: a dark sky, and darker terrain, water, roads, runways and airport flags. The amber, red and magenta terrain, obstacles and traffic do not change. |
| Scene follows panel dimmer (`svs_follow_dimmer`) | on | | The panel dimmer (`DIM`) also dims the sky and the scene: full at 100, a fifth at 0. The alert colours stay at full brightness. |
| Safe-band gradient (`svs_safe_gradient`) | on | | Applies only with `clearance` shading. |
| Terrain grid (`svs_terrain_grid`) | 0.35 | | 0 turns the grid off. |
| Terrain texture (`svs_terrain_texture`) | 0.35 | | 0 turns the texture off. |
| Earth curvature (`svs_earth_curvature`) | on | off | Drops distant terrain below the horizon as the earth does. |
| Distance haze (`svs_haze`) | on | | |
| Haze distance (`svs_haze_distance_nm`) | 40 nm | 32 nm | |
| PAPI lights (`svs_papi`) | on | | |
| Traffic (`svs_traffic`) | on | | ADS-B targets in the scene; see Traffic above. |
| Traffic range (`svs_traffic_range_nm`) | 10 nm | | Farther targets are left to the map. |
| Road colour, casing and width options (`svs_road_*`) | | | The road ribbons' look. |

Terrain is always drawn filled; there is no wireframe mode
([#395](https://github.com/billmallard/pyEfis/issues/395)).

The configurator does not offer the airport proximity rule. It is set in
the screen file's `svs:` block: `airport_proximity_nm` (5, and 0 turns it off)
and `airport_gate_agl_ft` (400). That block also takes `obstacle_min_agl_ft`
(200) and `detail_distance_nm` (3, the runway-marking range).

### Pitch field of view and the terrain

**Pitch field of view** (`pitchDegreesShown`) is how many degrees of pitch fit
in the widget's height, top to bottom. The synthetic-vision view
(`virtual_vfr`) defaults to 30, where its 10-degree ladder lines are a third
of the height apart. The attitude display alone (`atitude_indicator`) has no
terrain and defaults to 50, where they are a fifth apart.
With the horizon raised by **Horizon position**, the part of that span above
the horizon shrinks: at a horizon position of 68, 32% of it is above the
horizon, so 16 degrees at 50 and 9.6 degrees at 30.

The terrain follows the ladder up and down, so it stays on the ladder's degree
marks. Across the screen it does not: its horizontal scale is fixed at the one
a setting of 30 gives. So this setting changes how tall the terrain is drawn,
but not how wide.

| Pitch field of view | Terrain height, against its true shape |
|---|---|
| 30 (synthetic-vision default) | 100%: true shape |
| 40 | 75% |
| 50 (attitude-display default) | 60% |
| 60 | 50% |

The rule is 30 divided by the setting. Above 30, hills, ridges and valleys look
flatter than they are, though their height against the ladder is still right.
Below 30 they look taller than they are: 120% at 25.

So the choice is between terrain at its true shape and more pitch on the
screen. A setting of 30 draws the terrain true; 50 keeps the nose on the screen
through a steeper climb or dive, at the price of flatter terrain.

The setting also decides the pitch at which the horizon line leaves the glass,
and the unusual-attitude cue comes on there. With synthetic vision on:

| Pitch field of view | Horizon position | Horizon leaves the glass |
|---|---|---|
| 30 | 68 | 9.5 degrees nose down, 19.6 nose up |
| 30 | 50 (centred) | 14.7 degrees either way |
| 50 | 68 | 15.6 degrees nose down, 30.7 nose up |
| 50 | 50 (centred) | 23.6 degrees either way |

A raised horizon brings the nose-down figure in; lowering **Horizon position**
moves it back out.

**How wide the view is** depends only on the widget's width and height, never
on this setting:

    view width (degrees) = 2 x atan( width / (3.82 x height) )

| Widget, pixels | View width |
|---|---|
| 800 x 480 | 47 degrees |
| 1248 x 1080 | 34 degrees |
| 1920 x 1080 | 50 degrees |

A rough figure without a calculator: 30 x width / height, which reads a degree
or so high on these shapes. To widen the view, make the widget wider for its
height. Terrain outside that width, to the sides or behind, is not drawn.

### In YAML

The configurator writes `svs_` options flat; pyEFIS strips the prefix and
merges them over any `svs:` block, so a flat option wins. Trimmed from the bench
panel:

```yaml
- type: virtual_vfr
  row: 0
  column: 0
  span: {rows: 110, columns: 130}
  options:
    horizon_position: 68
    aircraft_symbol: garmin
    symbol_scale: 0.6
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

Runways, PAPI and airport flags need the airports pack (`nasr_db_path`), and
extra airport packs (for example Canada) are found under `airport_provider_dir`.
Both are also editor options (`svs_nasr_db_path`, `svs_airport_provider_dir`),
and the moving map has options with the same two names. Each instrument
reads its own, so set them on both for a pack to draw on both. The
data paths are where `pyefis-data` installs each pack; see
[Setting Up a Device](Setting-Up-a-Device#6-install-navigation-data), and
[Moving Map](Moving-Map#in-yaml) for every pack's path under the data root.

### Feeding it

| Key | Used for |
|---|---|
| `PITCH`, `ROLL` | Attitude |
| `ALAT` | Slip/skid; also one of the four attitude inputs whose flags grey the sky |
| `TAS` | Standard-rate marks; also one of the four attitude inputs |
| `LAT`, `LONG`, `TALT` | Where the terrain is drawn from |
| `HEAD`, `MAGVAR` | Which way the terrain faces, and the horizon heading marks |
| `VS`, `GS`, `TRACK`, `VPATH` | Flight path marker |
| `AOA` and its `Warn` aux | Pitch-limit indicator |
| `BANKBUG` | Bank bug (written when you set it) |
| `FDENG`, `FDPITCH`, `FDROLL` | Flight director |

See [FIX Database Keys](FIX-Database-Keys).

## See also

- [The Panel at a Glance](The-Panel-at-a-Glance)
- [Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed)
- [Attitude & SVS](Widgets-Attitude-and-SVS): every option
