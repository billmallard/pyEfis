# The HSI

The horizontal situation indicator (HSI) shows heading, the selected course and
how far you are off it, for whichever nav source you have selected: the GPS
flight plan or a NAV radio. On the bench panel it sits bottom centre, under the
synthetic vision. The instrument type is `horizontal_situation_indicator`.
The card is always heading-up. For a forward compass arc, use the moving map's
[ND EXPANDED MAP](Moving-Map#nd-mode-expanded-map).

![The HSI on a GPS leg, HANNU to WINCH, flying a 1 nm offset right of course: GPS source tab, HDG / MAG / CRS readouts, course pointer at 296 with the deviation bar well left of centre and the TO triangle, magenta track diamond and cyan heading bug on the rim, and the BRG tab with both bearing pointers off](../images/hsi/bench_gps_leg_off_course.png)

![The bench panel on the KSMX RNAV 30, inside the final approach fix at about 2,130 ft, 1.0 nm before ANIBY: synthetic vision with the airspeed and altitude tapes, the HSI bottom centre, the moving map on the right](../images/hsi/bench_panel_approach.png)

The `bench_` pictures on this page come from the simulator bench, flying the
KSMX RNAV (GPS) RWY 30 with its missed approach and hold on pyEFIS's own flight
plan. The rest are the bench panel's HSI rendered from pyEFIS against a running
fix-gateway, for scenes that flight did not fly. The
[README](../images/hsi/README.md) beside them says how each was made.

## Reading it

| Element | What it shows |
|---|---|
| **Source tab** (left of the readouts) | The selected nav source: `GPS` or `GPS2` (magenta) or `VLOC1` / `VLOC2` (green). Tap it to change source. |
| **HDG** (cyan) | The selected heading, the heading bug's value (`HEADBUG`). |
| **MAG** (white) | Your magnetic heading (`HEAD`). A red `XXX` under a red label when the heading is old or failed; blank under an orange label when it is bad. See [When data is missing](#when-data-is-missing). |
| **CRS** (source colour) | The selected course of the selected source (`COURSE`). |
| **Rose** | A compass card that turns so your heading is under the lubber mark at the top. The numerals stay upright as it turns. |
| **Aircraft symbol** | Fixed at the centre of the rose. |
| **Course pointer** | The arrow through the centre, pointing at the selected course. Magenta for GPS, green for a NAV radio. |
| **Deviation bar** | The middle section of the course pointer. It moves sideways to show where the course is: a bar left of centre means the course is to your left. |
| **Deviation dots** | Three white dots each side. The outer dot is full-scale deflection. |
| **TO / FROM triangle** | On the course pointer: pointing towards its head for TO, towards its tail for FROM. Hidden when the source gives neither, for example on a localizer. |
| **Heading bug** (cyan) | On the rim, at the selected heading. |
| **Track diamond** (magenta) | On the rim, at your GPS ground track. Shown at or above `track_min_speed` (20 kt on the bench panel, 5 kt by default). |
| **Turn-rate trend** (magenta arc, white marks) | Just outside the rim, from the lubber mark to the heading you will reach in 6 seconds at your present rate of turn (`ROT`). The short white marks are half rate (9 degrees) and the long ones standard rate (18 degrees), each side. See [Turn rate](#turn-rate). |
| **Bearing pointers** (cyan) | Pointer 1 is a single bar and points at VOR1 (NAV 1); pointer 2 is a double bar and points at VOR2 (NAV 2). Either can point at the ADF instead, fixed for the aircraft by `bearing1_source` / `bearing2_source` (see [ADF](#adf)). GPS is never a bearing pointer: it shows as the course pointer when the source tab selects it. Both are cyan: magenta and green belong to the course pointer. Each is off until you turn it on, and never on the course pointer's own source (an ADF pointer never is: an ADF has no course). |
| **BRG tab** (right of the HDG / MAG / CRS panel) | The left source tab's mirror image, same size. It reads the pointers that are on: `NONE`, `BRG 1`, `BRG 2` or `BOTH`. Tap it to step NONE, BRG 1, BRG 2, BOTH, NONE. It skips a pointer on the course pointer's source: with VLOC1 selected the tab offers only NONE and BRG 2; with VLOC2, NONE and BRG 1. If you switch the source onto a pointer's VOR, that pointer turns off (BOTH becomes the other one). Filled cyan while a needle is on. |
| **Bearing labels** (bottom corners; lower-right of the rose in `inside`) | `1 VOR1` and `2 VOR2`, in cyan, while a pointer is on; an ADF pointer reads `2 ADF 338` and the looked-up NDB ident (see [ADF](#adf)). Without the top panel, an off pointer that can be turned on reads `1 OFF` (a pointer on the course pointer's source shows no label); tapping either label steps the same cycle as the BRG tab. |
| **Glideslope scale** (right of centre) | Shown only when the source has vertical guidance. The diamond is your glidepath. |

## Nav sources

Tap the source tab to cycle **GPS, then VLOC1, then VLOC2**, and back to GPS.
The tap writes `NAVSRC` (`0` NAV1, `1` NAV2, `2` GPS). fix-gateway's
`compute` plugin then routes that source's course, deviation, TO/FROM and
glideslope into the keys the HSI draws (`COURSE`, `CDI`, `TOFROM`, `GSI`,
`GSV`, `CDIV`).

`NAVSRC` `3` is a second GPS. The HSI shows it as `GPS2`, in the GPS colour,
but nothing in pyEFIS selects it: the tap cycles 0 to 2, and a tap on `GPS2`
goes to VLOC1. CRS cannot be edited on `GPS2`, and [GPS OBS](#gps-obs) works
only on `GPS`.

The stock **CDI SRC** button (`buttons/cdi-source.yaml`, `TSBTN{id}33`) steps
`NAVSRC` the same way, NAV1, NAV2, GPS, and never selects `GPS2`. From `GPS2`
it goes to NAV2.

![VOR1 selected, flying TO the station with the course 2 dots to the right; both bearing pointers off, so the green course pointer is the only needle](../images/hsi/vor1_to.png)

- **GPS** is the flight plan. Which navigator supplies it is set by `GPSSRC`:
  `0` is pyEFIS's own flight plan, flown by fix-gateway's flight-plan engine,
  and `1` is an external navigator such as a GNX 375 or X-Plane's GPS. The HSI
  draws either the same way. See
  [Internal plan or external navigator](https://github.com/billmallard/fix-gateway/wiki/Flight-Plan-Engine#internal-plan-or-external-navigator).
- **VLOC1 / VLOC2** are the NAV radios. The tab reads `VOR1` or `LOC1` instead
  only where a source publishes a `NAVTYPE` key. fix-gateway does not define
  one today, so expect `VLOC1` and `VLOC2`.
- **Colour follows the source** (`source_auto_color`, on by default): the
  course pointer, deviation bar, CRS readout and glideslope diamond are
  magenta for GPS and green for a NAV radio.
- **SUPP** (amber) under the source tab or label means the selected NAV radio
  is a supplemental receiver, not a certified one. The gateway says so by
  setting `NAVSUPP` to 1. It never shows on GPS, and it goes with the source
  label when `source_label_enabled` is off.
- With a NAV radio selected, the course is yours to set (below). On GPS it is
  the desired track of the active leg, and CRS cannot be edited, except in
  [GPS OBS](#gps-obs).

![VOR1 selected, outbound: the triangle points to the tail of the course pointer (FROM)](../images/hsi/vor1_from.png)

### ADF

An aircraft with an ADF puts it on a bearing pointer in the panel's
configuration, not with a tap: `bearing2_source: adf1` (the usual panel with
one NAV and one ADF) or `bearing1_source: adf1`. That pointer then points at the
ADF all the time, and the BRG tab steps NONE, BRG 1, BRG 2, BOTH as before.
Turning it on writes `4` (ADF1) to its `BRGnSRC`, so fix-gateway routes
`ADF1BRG` into it.

- The needle is the magnetic bearing to the station, your heading plus the
  receiver's relative bearing (FAA-H-8083-15B ch. 9: MH + RB = MB). On the card
  it sits where a fixed-card ADF needle would.
- The label reads `2 ADF 338`: the source and the tuned frequency in kHz
  (`ADF1FREQ`), so you know what to identify by ear. `---` when the frequency
  is unknown.
- After it, in a dimmer mid cyan, is the ident of the nearest NDB on that
  frequency within 75 NM (the class HH service volume, AIM table 1-1-2),
  looked up from the navaid pack (`navaid_db_path`). It is a lookup, not a
  decode: the receiver does not read the Morse ident, so the label never says
  the station was identified. Listening to it is still yours. No pack, or no
  position: no ident.
- No station heard (`ADF1BRG` bad): the needle goes and the label turns amber
  with an `X`, keeping the frequency.
- ANT mode measures no bearing: the label reads `2 ANT 338`, in cyan, and there
  is no needle.
- The receiver switched off: the label reads `2 ADF OFF`, in cyan, with no
  frequency, no ident and no needle. Off is your selection, not a fault, so it
  does not look like the amber no-station label.

## How far off course: CDI scaling

The deviation bar always reads the same way: the outer dot is full scale. What
full scale means in miles depends on the source.

- **A NAV radio** gives the deviation the receiver measures.
- **GPS from pyEFIS's own flight plan** scales with the phase of flight,
  following RTCA DO-229:

  | Phase | When | Full scale |
  |---|---|---|
  | `ENR` | en route | 2.0 nm |
  | `TERM` | within 30 nm of the departure or destination airport, or with an approach armed | 1.0 nm |
  | `LNAV` | from 2 nm before the final approach fix, tightening over those 2 nm | 1.0 to 0.3 nm |
  | `LNAV` | from the final approach fix to the missed approach point | 0.3 nm |

  The `nav_status` annunciator shows the phase, on panels that have one. To
  hold a tighter scale, use **CDI Scale** in the flight-plan page menu: each
  press steps to the next of 0.3, 1.0, 2.0 and AUTO. A manual scale can only
  tighten the automatic one, never widen it. The rules in full, including loss of integrity, are on
  [Flight Plan Engine: Flight phase and CDI scale](https://github.com/billmallard/fix-gateway/wiki/Flight-Plan-Engine#flight-phase-and-cdi-scale).
- **GPS from an external navigator** gives whatever deviation that navigator
  computes.

The internal flight plan gives lateral guidance only, so on GPS a glideslope
scale appears only when an external navigator publishes a glidepath.

![LOC with glideslope: the course 1 dot left, the glidepath diamond above centre on the scale right of the rose](../images/hsi/loc1_glideslope.png)

## Flying a flight plan

With GPS selected and a plan active, the course pointer is the desired track
of the active leg, and it moves to the next leg as the engine sequences. What
you see on the HSI:

**On a leg.** The course pointer is the leg's course and the triangle shows TO
the waypoint. Bearing pointers never point at GPS, which would only repeat the
course pointer. Turn on BRG 1 or BRG 2 to keep a VOR in view alongside the
plan.

**Fly-by turns.** The engine starts the turn early, so you roll out on the next
leg instead of overshooting it. The turn starts about `R tan(Δ/2)` before the
waypoint, where Δ is the course change and R is a 15 degree bank turn at your
groundspeed. At 120 kt and a 61 degree turn that is about half a mile. From that
point:

1. The course pointer swings towards the next leg's course, and the deviation
   bar measures from the curved path joining the two legs.
2. Halfway round, at the turn's bisector, the engine sequences to the next
   waypoint.
3. You roll out on the next leg with the bar centred.

In these four pictures bearing pointer 1 is on, with VOR1 tuned to GVO, so
it points west at the station throughout and stays clear of the course
pointer.

| Before the turn | In the turn | Sequenced | On the next leg |
|---|---|---|---|
| ![About 2 nm before HENER, course 073, centred; the BRG tab reads BRG1 VOR1 (captured before the one-button tab of HSIBRG4, which reads BRG 1) and the cyan bearing pointer points at GVO](../images/hsi/gps_flyby_1_before_turn.png) | ![In the turn: heading 100, the course already 134](../images/hsi/gps_flyby_2_in_turn.png) | ![Sequenced at the bisector: heading 109, course 134 to VTU](../images/hsi/gps_flyby_3_sequenced.png) | ![Rolled out on 134 to VTU](../images/hsi/gps_flyby_4_on_next_leg.png) |

A waypoint flagged fly-over, or a course change of more than 120 degrees, is not
anticipated. There, the engine sequences abeam the waypoint and the pointer
swings then.

**Holds.** On a published hold the phase reads `HOLD` and the course pointer
follows the racetrack: the outbound course on the outbound leg, then round the
turn to the inbound course. Entries are flown as AIM 5-3-8 describes:
teardrop, parallel or direct, chosen by your track arriving at the fix.

| Past the fix | Entry turn | Outbound | Turning inbound |
|---|---|---|---|
| ![Hold at WINCH: past the fix, still on 300, the course pointer already on the outbound 122](../images/hsi/bench_hold_1_crossing.png) | ![The entry turn: heading 069, course 122](../images/hsi/bench_hold_2_entry_turn.png) | ![Outbound: heading 147 on the outbound course 122](../images/hsi/bench_hold_3_outbound.png) | ![Turning back inbound: the course pointer follows the turn, 077 at heading 086](../images/hsi/bench_hold_4_turn_inbound.png) |

**Suspend.** **SUSP** on the flight-plan page stops sequencing. The HSI keeps
guiding to the current waypoint, and the triangle turns to FROM once you pass
it. **RESUME** picks up the plan again. A suspend in a fly-by turn takes the
course back to the leg you were on. At the missed approach point the engine
suspends on its own, and RESUME flies the missed approach.

| Suspended at the missed approach point | After RESUME |
|---|---|
| ![Past RW30 on the KSMX RNAV 30: the engine has suspended and the triangle reads FROM, course 319](../images/hsi/bench_susp_at_map.png) | ![RESUME: the missed approach, course 319, TO](../images/hsi/bench_resume_missed.png) |

For every leg type, sequencing rule and Direct-To behaviour, see
[Flight Plan Engine](https://github.com/billmallard/fix-gateway/wiki/Flight-Plan-Engine).
Building and editing a plan is under
[`flight_plan`](Widgets-Navigation#flight_plan).

## Setting heading and course

Touch **HDG** or **CRS**, then turn the knob. The inner knob steps 1 degree and
the outer ring 10 degrees.

- **HDG** sets the heading bug, wrapping through 360. Push syncs it to your
  current heading. With heading flagged, push just ends the edit.
- **CRS** sets the course on the selected NAV radio (`NAV1CRS` or `NAV2CRS`).
  Push sets it to the bearing to the station, which centres the bar with a TO
  indication. On a localizer, or with no usable bearing, push just ends the
  edit. On GPS, CRS can be selected only in [GPS OBS](#gps-obs). Each NAV
  radio's own course can also be set on its
  [`nav_radio`](Widgets-Text-and-Interactive#nav_radio), whatever the source;
  the two always show the same number.
- Every step takes effect as you turn. Leaving the knob alone ends the edit and
  keeps the value.
- Changing the nav source ends a CRS edit, so the knob is never left on a radio
  you did not pick. Touching the source tab still cycles the source.

![CRS selected on VLOC1: the focus ring on the CRS cell](../images/hsi/vor1_crs_selected.png)

The knob, the ring and the timeout work the same on every value you can set:
see [Touch a value, then turn the knob](The-Panel-at-a-Glance#touch-a-value-then-turn-the-knob).
On the X-Plane bench, X-Plane also drives `HEADBUG`, `NAV1CRS` and `NAV2CRS`,
so it can overwrite a value you set here.

### GPS OBS

In OBS you choose the course the flight plan guides you on. Turn it on and off
with **OBS** / **OBS Off** in the flight-plan menu
([Flight Plan](Flight-Plan#the-menu)). OBS starts on the current desired track,
so the needle does not move until you turn CRS. While it is on, CRS can be set
on GPS:

- It works only with pyEFIS's own flight plan (`GPSSRC` 0, or no `GPSSRC`),
  while the engine reports OBS (`FPLSTATE` 4).
- The inner knob steps 1 degree and the outer ring 10 degrees. The readout
  follows at once; the course goes to the engine as an `FPLCMD` at most every
  quarter second, and the last value is always sent when the edit ends.
- Push sets the course to the bearing to the active waypoint (`GPSBRG`). With
  no valid bearing, push just ends the edit.
- The edit ends if OBS ends, `GPSSRC` moves to an external navigator, or you
  change the nav source.

## Turn rate

The magenta arc above the rose shows your rate of turn, so you can hold a
standard-rate turn on the HSI without looking at the turn coordinator. It
starts at the lubber mark and ends at the heading you will be on in 6 seconds
if the rate holds.

- **Standard rate** (3 degrees a second, a 2-minute 360): the arc ends on the
  long white mark, 18 degrees from the lubber.
- **Half rate**: the arc ends on the short white mark, 9 degrees out.
- **Wings level**: no arc, only the marks.
- **Faster than 4 degrees a second**: the arc stops at 24 degrees and grows an
  arrowhead. It is no longer a prediction, only "faster than this".

The marks are fixed to the lubber, not the card, so they read the same at any
heading.

![Turn-rate trend at standard rate, left and right, on the rose (top_panel and corners layouts)](../images/hsi/turn_rate_trend.png)

## When data is missing

The HSI never shows a needle it cannot trust.

| Flag (red) | Shown when | What else changes |
|---|---|---|
| `HDG` | the heading is old, failed or bad | The rose numerals, heading bug, track diamond and bearing pointers are hidden. MAG reads a red `XXX` (old or failed) or goes blank under an orange label (bad). |
| `NAV` | the selected source's deviation is old, failed or bad, the radio is receiving no lateral signal (`CDIV` 0), or the course (`COURSE`) is failed or bad | The deviation bar and TO/FROM triangle go. With a failed or bad course the course pointer and deviation dots go too, and the CRS readout shows dashes. |
| `GS` | the source has a glidepath but its deviation is old, failed or bad | The diamond goes. |

- The rose numerals are hidden only while the heading is invalid. A nav fault
  does not take them.
- Treat a `NAV` flag as no guidance, whatever the course pointer shows.
- A bearing pointer whose source is invalid is hidden, and its label turns
  orange with an `X`: `2 VOR2 X`.
- The track diamond hides when the track or the groundspeed (`GS`) is old,
  bad or failed, or you are below the speed gate.
- An old or bad selected heading (`HEADBUG`) draws the bug and the HDG readout
  grey; a failed one, or none at all (the gateway has no `HEADBUG`), removes
  the bug and the readout reads `---°`.
- The turn-rate arc and its marks hide when `ROT` is old, failed or bad, or
  nothing publishes it. No flag is raised: the turn coordinator owns that
  annunciation. A failed heading does not hide the arc, because it hangs off
  the fixed lubber mark, not the card.

| Localizer tuned, no signal | No valid data at all (bench, simulator not running) |
|---|---|
| ![LOC1 with no signal: NAV flag, no deviation bar, no glideslope](../images/hsi/loc1_no_signal.png) | ![The bench HSI with nothing feeding it, over a blank synthetic vision: NAV flag, no numerals, CRS dashed, and the BRG tab with both pointers off](../images/hsi/bench_no_data.png) |

## Customizing

### In the configurator

Select the HSI in the Panel Editor; its options are in the **Properties**
panel on the right ([Designing Your Panel](Designing-Your-Panel)).
These are the options with their defaults. The bench panel's values are in the
last column where it differs.

| Option | Default | Bench panel | What it does |
|---|---|---|---|
| CDI (`cdi_enabled`) | on | | Draw the deviation bar. |
| Glideslope (`gsi_enabled`) | on | | Draw the glideslope scale and diamond. |
| Readout layout (`readout_layout`) | `top_panel` | | `top_panel`: one HDG / MAG / CRS panel above the rose, with the source tab. `corners`: HDG and CRS boxes in the top corners. `split`: MAG above the rose, CRS and HDG in the bottom corners. `inside`: everything inside the rose, for a round face whose corners are hidden: a heading window on the lubber line, HDG and CRS in the upper quadrants, the source label lower-left and the bearing labels lower-right. `none`: no readouts. Without `top_panel` the source label is plain text in the top-left (lower-left of the rose in `inside`). |
| Heading bug (`heading_bug_enabled`) | off | on | Draw the cyan bug at `HEADBUG`. Turn it on once something publishes a selected heading. |
| Heading bug color (`heading_bug_color`) | `#00ffff` | | |
| Touch to set HDG / CRS (`touch_edit`) | on | | The [knob edit](#setting-heading-and-course). |
| Track diamond (`track_indicator_enabled`) | on | | Draw the diamond at `TRACKM`. |
| Track diamond color (`track_color`) | `#ff00ff` | | |
| Track min speed (`track_min_speed`) | 5 kt | 20 kt | Hide the diamond below this groundspeed. |
| Turn-rate trend (`turn_rate_enabled`) | on | | Draw the [turn-rate arc](#turn-rate) and its marks from `ROT`. |
| Turn-rate trend color (`turn_rate_color`) | `#ff00ff` | | |
| Bearing pointer 1 (`bearing1_enabled`) | off | on | Offer pointer 1 (`BRG1`, VOR1) on the BRG tab, and its label. It starts off. |
| Bearing pointer 2 (`bearing2_enabled`) | off | on | Offer pointer 2 (`BRG2`, VOR2) on the BRG tab, and its label. It starts off. |
| Bearing pointer 1 source (`bearing1_source`) | `vor1` | | `vor1`, or `adf1` for an aircraft with an ADF (see [ADF](#adf)). |
| Bearing pointer 2 source (`bearing2_source`) | `vor2` | | `vor2`, or `adf1`, the usual choice for a panel with one NAV and one ADF. |
| Navaid db path (`navaid_db_path`) | empty | | The navaid pack an ADF pointer looks its NDB ident up in. Empty: no ident. |
| Bearing pointer color (`bearing_color`) | `#00ffff` | | Both pointers, their labels and the BRG tab. |
| Source label (`source_label_enabled`) | on | | Show the source tab or label. |
| Source auto-color (`source_auto_color`) | on | | Colour by source. Off: always `course_color`. |
| Course pointer color (`course_color`) | `#ff00ff` | | GPS colour, and the colour when auto-colour is off. |
| VOR/LOC color (`vloc_color`) | `#00ff00` | | NAV radio colour. |
| Needle color (`needle_color`) | `#ffff00` | | Glideslope diamond colour when source auto-color is off. The deviation bar is drawn in the course pointer colour. |
| Needle width (`needle_width`) | 3 px | 2 px | Width of the course pointer, bar and bearing pointers. |
| Center symbol (`center_symbol`) | `aircraft` | | `none` hides the aircraft symbol. |
| Numeral size (`numeral_scale`) | 1.5 | | Rose numeral size, 0.5 to 3.0. |
| Foreground (`fg_color`) | `#ffffff` | | Rose, ticks and text. |
| Background (`bg_color`) | `#000000` | | Rose face fill. |
| Background opacity (`bg_opacity`) | 100 | 30 | Rose face opacity in percent. Lower lets the synthetic vision show through. |
| Depth rings (`depth_rings`) | off | | Faint rings inside the rose. |
| Drop shadow (`shadow_enabled`) | off | on | A soft shadow under the rose and the readout panel. |

The colour options can also follow the panel's colour tokens; see
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#preferences).

### In YAML

The configurator writes these same options into the screen file. By hand:

```yaml
- type: horizontal_situation_indicator
  row: 65
  column: 38
  span: {rows: 41, columns: 55}
  options:
    heading_bug_enabled: true
    track_min_speed: 20
    bearing1_enabled: true
    bearing2_enabled: true
    bg_opacity: 30
    shadow_enabled: true
```

The HSI keeps its aspect ratio, so give it a roughly square cell. A cell that
is too small for its `font_percent` can crowd the source tab: see
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator).

### Feeding it

The HSI needs fix-gateway's `compute` plugin to turn the per-source keys into
the ones it draws. The shipped `connections/compute.yaml` already does this:
`GPSSRC` picks the GPS source, `NAVSRC` picks the source the HSI shows, and
`BRG1SRC` / `BRG2SRC` pick what each bearing pointer points at (the HSI's BRG
tab writes each pointer's own source: VOR1 to `BRG1SRC` and VOR2 to `BRG2SRC`,
or ADF1, `4`, for a pointer set to the ADF; any other value turns that pointer
off on the HSI). A sensor or
radio plugin only has to write the per-source keys:

| To show | Write |
|---|---|
| Heading | `HEAD` (magnetic) |
| Track diamond | `TRACK` (true) and `MAGVAR`; `compute` makes `TRACKM`. `GS` for the speed gate. |
| NAV1 / NAV2 | `NAV1CRS`, `NAV1CDI`, `NAV1TF`, `NAV1DH` (localizer or VOR received), `NAV1GSI`, `NAV1GSF` (glideslope flag), and the same for `NAV2` |
| VOR bearing (pointers, push-to-centre) | `VOR1BRG`, `VOR2BRG` (magnetic, to the station) |
| ADF pointer | `ADF1RB` (relative bearing; `compute` makes `ADF1BRG` from `HEAD`), `ADF1FREQ` (kHz), `ADF1MODE` (0 OFF, 1 ANT, 2 ADF, 3 BFO). `LAT` / `LONG` for the ident lookup. |
| External GPS navigator | `EXTCRS`, `EXTCDI`, `EXTTF`, with `GPSSRC` 1 |
| Selected heading | `HEADBUG` |
| Turn-rate trend | `ROT` (degrees a second, positive for a right turn), from the AHRS |
| SUPP mark | `NAVSUPP` (1 when the selected NAV radio is a supplemental receiver) |
| GPS OBS | `FPLSTATE` (4 is OBS) and `GPSSRC` from fix-gateway; the HSI sends the course as `FPLCMD`, and push syncs to `GPSBRG` |

The internal flight plan writes its own guidance (`FPLCRS`, `FPLCDI`, `FPLTF`)
and the active waypoint (`WPLAT`, `WPLON`), from which `compute` makes the GPS
bearing (`GPSBRG`). The full key list is on [FIX Database Keys](FIX-Database-Keys).

## See also

- [The Panel at a Glance](The-Panel-at-a-Glance): the panel, the tabs and the knob.
- [Flight Instruments](Widgets-Flight-Instruments): the other heading
  instruments, `heading_display` and `heading_tape`.
- [Flight Plan Engine](https://github.com/billmallard/fix-gateway/wiki/Flight-Plan-Engine)
  (fix-gateway wiki): how the guidance the HSI shows is computed.
