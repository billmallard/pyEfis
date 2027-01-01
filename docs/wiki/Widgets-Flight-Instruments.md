# Flight Instruments

Airspeed, altitude, vertical speed, heading, the HSI, the turn coordinator and
wind. The tapes and the HSI each have a page on how they read and fly, linked
under their headings; this page is the full option list, with the older dials
too. Each table is generated from pyEFIS's instrument registry; see
[Widget Reference](Widget-Reference#how-to-read-these-pages).

| `type:` | What it is |
|---|---|
| `airspeed_tape` | Scrolling airspeed tape with V-speed bands and a trend arrow. |
| `airspeed_dial` | Round airspeed dial. |
| `airspeed_box` | Airspeed readout switching TAS / GS / IAS (hidden). |
| `airspeed_trend_tape` | Standalone airspeed-trend bar. |
| `altimeter_tape` | Scrolling altitude tape with selected altitude and altimeter setting. |
| `altimeter_dial` | Round altimeter. |
| `altimeter_trend_tape` | Vertical-speed scale for beside the altitude tape. |
| `vsi_dial` | Round vertical-speed dial. |
| `vsi_pfd` | Compact vertical-speed strip. |
| `horizontal_situation_indicator` | The HSI. |
| `heading_tape` | Scrolling heading tape. |
| `heading_display` | Boxed digital heading (hidden). |
| `turn_coordinator` | Rate-of-turn and slip. |
| `wind_display` | Head/tail and cross wind components. |

The altitude tape's altimeter-setting and selected-altitude boxes, the
airspeed tape's selected-airspeed box, and the selected-VS box on
`altimeter_trend_tape` and `vsi_pfd` can be selected with the knob; give the
instrument an `encoder_order`. The HSI's HDG and CRS take the
knob after a touch, but are not on the knob walk. The other flight
instruments are not on the knob.

---

## `airspeed_tape`

<!-- generated:airspeed_tape -->

**Airspeed Tape** · palette category `airspeed`

How it reads and flies: [Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed).

FIX keys it reads by default: `IAS`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `edge_fade` | Fade tape edges | off | on / off | alpha-fade the top and bottom of the scrolling scale into the background (SVS shows through) |
| `show_tas` | Show TAS box | on | on / off | show the true-airspeed readout box (from TAS) |
| `show_trend` | Show trend arrow | on | on / off | show the acceleration trend vector along the tape |
| `trend_lookahead` | Trend look-ahead (s) | `6` |  | seconds ahead the trend vector projects current accel |
| `ias_bug` | IASSEL bug and box | on | on / off | a target box at the top of the tape, shown whenever the IASSEL key exists, and the IASSEL bug, shown while the autopilot reports IAS active or armed |
| `ias_bug_color` | IASSEL bug color | `#00ffff` | colour | colour of the IASSEL bug and the target box value |
| `touch_edit` | Touch to set IASSEL | on | on / off | touch the IASSEL box, then turn the knob to set the autopilot's target airspeed: inner ring 1 kt, outer ring 10 kt, push syncs to the current airspeed. Works in any autopilot mode while the box is shown |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

Values it reads from the FIX item, set in fix-gateway (the aircraft parameters), not on the panel:

| Value | From | Meaning |
|---|---|---|
| `Vs` | aux | Stall, clean (Vs) (kt) |
| `Vs0` | aux | Stall, landing (Vs0) (kt) |
| `Vno` | aux | Max cruise (Vno) (kt) |
| `Vne` | aux | Never-exceed (Vne) (kt) |
| `Vfe` | aux | Flaps-extended (Vfe) (kt) |

<!-- /generated -->

The green band starts at Vs, or at Vs0 when Vs is not set.

## `airspeed_dial`

A round airspeed dial, 0 to 140 kt, with its arcs drawn from the same V-speeds
as the tape. A red `XXX` and no needle when failed or old; the needle and
scale markings turn amber when bad, and the arcs keep their colours.

![Airspeed dial](../images/airspeed_dial.png)

<!-- generated:airspeed_dial -->

**Airspeed Dial** · palette category `airspeed`

FIX keys it reads by default: `IAS`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `bg_opacity` | Background opacity (%) | `100` | 0 to 100, step 1 | how solid the instrument's background is: 100 is solid, 0 is clear, so the synthetic vision or map behind it shows through. Lower it on an instrument laid over another view |

Values it reads from the FIX item, set in fix-gateway (the aircraft parameters), not on the panel:

| Value | From | Meaning |
|---|---|---|
| `Vs` | aux | Stall, clean (Vs) (kt) |
| `Vs0` | aux | Stall, landing (Vs0) (kt) |
| `Vno` | aux | Max cruise (Vno) (kt) |
| `Vne` | aux | Never-exceed (Vne) (kt) |
| `Vfe` | aux | Flaps-extended (Vfe) (kt) |

<!-- /generated -->

## `airspeed_box`

A readout that shows TAS, GS or IAS. The **Set airspeed mode** action steps
through them (empty argument) or picks one (`0` TAS, `1` GS, `2` IAS). `XXX`
when failed or old, blank when bad. In TAS mode it reads `---` while `IAS` is old or
failed. Replaced in the palette by `value_text`.

<!-- generated:airspeed_box -->

**Airspeed Box** · palette category `airspeed` · hidden from the palette, still loads in existing panels

FIX keys it reads by default: `IAS`, `GS`, `TAS`.

No options in the configurator beyond the ones every instrument takes.

<!-- /generated -->

## `airspeed_trend_tape`

A white bar that grows up from the centre line while IAS is increasing and
down while it is decreasing. Its length is the IAS rate of change over the
last 3 seconds, and it reaches the top or bottom edge at 5 kt/s. The bar is
not drawn while `IAS` is flagged bad, failed or old. Before
[#403](https://github.com/billmallard/pyEfis/issues/403) was fixed the widget
read no FIX key and the bar never moved.

<!-- generated:airspeed_trend_tape -->

**Airspeed Trend Tape** · palette category `airspeed`

FIX keys it reads by default: `IAS`.

No options in the configurator beyond the ones every instrument takes.

<!-- /generated -->

---

## `altimeter_tape`

<!-- generated:altimeter_tape -->

**Altimeter Tape** · palette category `altitude`

How it reads and flies: [Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed).

FIX keys it reads by default: `ALT`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `edge_fade` | Fade tape edges | off | on / off | alpha-fade the top and bottom of the scrolling scale into the background (SVS shows through) |
| `dbkey` | FIX key | `ALT` | FIX key | FIX key driving the tape (default ALT) |
| `maxalt` | Max altitude | `50000` |  | top of the tape's altitude range (ft) |
| `majorDiv` | Major division | `200` |  | altitude between labelled tape ticks (ft) |
| `minorDiv` | Minor division | `100` |  | altitude between the small tape ticks (ft) |
| `total_decimals` | Total digits | `5` |  | number of digits in the altitude readout |
| `font_mask` | Font mask | `00000` |  | widest string the readout reserves space for (sizing) |
| `round_to` | Round readout to | `0` |  | round the readout to this increment (0 = none) |
| `numeric_box` | Show numeric box | on | on / off | show the boxed numeric altitude over the tape |
| `font_scale` | Scale-number font scale | `1` |  | multiplier on the tape scale-number font size |
| `show_baro` | Baro setting box | on | on / off | touch-selectable altimeter setting box at the bottom of the tape (on for an ALT tape unless the screen has its own BARO readout; off for a VS tape) |
| `altsel_box` | Selected-altitude box | on | on / off | touch-settable ALTSEL box at the top of the tape (on for an ALT tape, off for a VS tape) |
| `alt_bug_enabled` | Altitude bug | on | on / off | draw the selected-altitude bug on the scale (follows the box unless set) |
| `alt_bug_color` | Altitude bug color | `#00ffff` | colour | colour of the selected-altitude box text and bug |
| `alt_bug_alert_color` | Altitude alert color | `#ffb000` | colour | box text and bug colour while fix-gateway flags an altitude deviation (the key's annunciate flag) |
| `alt_bug_dbkey` | Selected-altitude key | `ALTSEL` | FIX key | FIX key holding the selected altitude (default ALTSEL) |
| `altsel_capture_color` | Altitude capture color | `#00ff00` | colour | selected-altitude box border while the autopilot captures it (APALTCAP) |
| `vs_bug` | VSSEL bug | off | on / off | on a VS tape, the VSSEL bug while the autopilot reports VS active (on for a VS tape, off for an ALT tape) |
| `vs_bug_color` | VSSEL bug color | `#00ffff` | colour | colour of the VSSEL bug |
| `vs_bug_dbkey` | Selected-VS key | `VSSEL` | FIX key | FIX key holding the selected vertical speed (default VSSEL) |
| `altitude` | Altitude in ft/m (Units button switches) | off | on / off | ticked: the readout starts in feet (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, feet, and does not switch |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

With `altitude: true` the **Units** button switches it between ft and m. The
same type draws a vertical-speed tape when its `dbkey` is `VS`; the trend
arrow, altimeter setting and selected-altitude box are then off unless set,
and the `VSSEL` bug is on unless set. On an `ALT` tape the `VSSEL` bug is off
unless set.

## `altimeter_dial`

A round three-pointer altimeter. A red `XXX` and no pointers when failed or
old; the pointers and markings turn amber when bad.

![Altimeter dial](../images/altimeter_dial.png)

<!-- generated:altimeter_dial -->

**Altimeter Dial** · palette category `altitude`

FIX keys it reads by default: `ALT`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `bg_opacity` | Background opacity (%) | `100` | 0 to 100, step 1 | how solid the instrument's background is: 100 is solid, 0 is clear, so the synthetic vision or map behind it shows through. Lower it on an instrument laid over another view |
| `altitude` | Altitude in ft/m (Units button switches) | off | on / off | ticked: the readout starts in feet (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, feet, and does not switch |

<!-- /generated -->

## `altimeter_trend_tape`

<!-- generated:altimeter_trend_tape -->

**Altimeter Trend Tape** · palette category `altitude`

How it reads and flies: [Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed).

FIX keys it reads by default: `VS`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `maxvs` | Range (ft/min) | `2500` | 500 to 10000, step 100 | full scale, plus and minus; pick to suit the airplane's climb/descent performance (AC 23.1311-1C 8.11) |
| `minorDiv` | Tick interval (ft/min) | `100` | 25 to 1000, step 25 | minor tick mark every N ft/min |
| `numberedDiv` | Numbered interval (ft/min) | `200` | 50 to 2000, step 50 | numbered graduation every N ft/min (labels print in hundreds: 2400 ft/min prints as 24) |
| `bg_color` | Background | `#000000` | colour | tape face colour |
| `bg_opacity` | Background opacity (%) | `100` | 0 to 100, step 1 | how solid the instrument's background is: 100 is solid, 0 is clear, so the synthetic vision or map behind it shows through. Lower it on an instrument laid over another view |
| `vs_box` | VSSEL box | on | on / off | a box at the top of the tape showing the autopilot's selected vertical speed (dashes when not set); turn off on a narrow layout |
| `touch_edit` | Touch to set VSSEL | on | on / off | touch the VSSEL box, then turn the knob to set the autopilot's target vertical speed: inner ring 100 fpm, outer ring 500 fpm, push syncs to the current vertical speed |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

---

## `vsi_dial`

A round vertical-speed dial. The needle sweeps 170 degrees each way for 2,000
ft/min. `XXX` and no needle when failed or old; a grey needle when bad.

![VSI dial](../images/vsi_dial.png)

<!-- generated:vsi_dial -->

**VSI Dial** · palette category `vertical_speed`

FIX keys it reads by default: `VS`.

No options in the configurator beyond the ones every instrument takes.

Values it reads from the FIX item, set in fix-gateway (the aircraft parameters), not on the panel:

| Value | From | Meaning |
|---|---|---|
| `Min` | min | Range minimum (ft/min) |
| `Max` | max | Range maximum (ft/min) |

<!-- /generated -->

## `vsi_pfd`

A narrow strip with a dot that rides up and down with the rate, on a scale that
spreads out the low rates. A box at the top shows the selected vertical speed
(`VSSEL`) and can be touched to set it. When `VS` is bad the dot turns amber
inside an amber frame; when it is old or failed a red X across the scale
replaces it, and the box stays. While
the autopilot reports VS as the active vertical mode, a `VSSEL` bug sits on
the left edge; see
[Autopilot targets](Airspeed-Altitude-and-Vertical-Speed#autopilot-targets).

![VSI PFD](../images/vsi_pfd.png)

<!-- generated:vsi_pfd -->

**VSI (PFD)** · palette category `vertical_speed`

FIX keys it reads by default: `VS`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `vs_bug` | VSSEL bug | on | on / off | the VSSEL bug on the scale while the autopilot reports VS active |
| `vs_bug_color` | VSSEL bug color | `#00ffff` | colour | colour of the VSSEL bug and the target box value |
| `vs_box` | VSSEL box | on | on / off | a box at the top of the tape showing the autopilot's selected vertical speed (dashes when not set); turn off on a narrow layout |
| `touch_edit` | Touch to set VSSEL | on | on / off | touch the VSSEL box, then turn the knob to set the autopilot's target vertical speed: inner ring 100 fpm, outer ring 500 fpm, push syncs to the current vertical speed |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

---

## `horizontal_situation_indicator`

<!-- generated:horizontal_situation_indicator -->

**Horizontal Situation Indicator (HSI)** · palette category `navigation`

How it reads and flies: [The HSI](The-HSI).

FIX keys it reads by default: `COURSE`, `CDI`, `GSI`, `HEAD`, `BRG1`, `BRG2`, `BRG1SRC`, `BRG2SRC`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `cdi_enabled` | CDI | on | on / off | draws the course pointer and the deviation bar that shows how far you are off the selected course, with its NAV flag; turn it off for a heading-only compass |
| `gsi_enabled` | Glideslope | on | on / off | draws the vertical scale and diamond on the right of the rose when the source has a glideslope or glidepath, with its GS flag; turn it off on a panel with no vertical guidance source |
| `fg_color` | Foreground | `#ffffff` | colour | colour of the compass rose, its ticks and numerals, the lubber line, the aircraft symbol and the readout text |
| `bg_color` | Background | `#000000` | colour | fill colour of the round compass face; the corners outside the rose are never filled |
| `bg_opacity` | Background opacity (%) | `100` | 0 to 100, step 1 | how solid the instrument's background is: 100 is solid, 0 is clear, so the synthetic vision or map behind it shows through. Lower it on an instrument laid over another view |
| `needle_color` | Needle color | `#ffff00` | colour | colour of the glideslope diamond when the nav-source colour is off or no source is known; the deviation bar always takes the course pointer colour |
| `needle_width` | Needle width | `3` | 1 to 10, step 1 | line width of the course pointer, the deviation bar and the bearing pointers; anything under 2 px draws as 2 px. Thinner suits a small HSI |
| `course_color` | Course pointer color | `#ff00ff` | colour | colour of the course pointer and deviation bar on a GPS source, and on every source when the nav-source colour is off |
| `source_auto_color` | Source auto-color | on | on / off | colours the course pointer, deviation bar, glideslope diamond and source tab by the nav source the pilot selected (NAVSRC): magenta for GPS, green for a VOR or localizer. Off: always the course pointer colour |
| `vloc_color` | VOR/LOC color | `#00ff00` | colour | colour of the course pointer, deviation bar and source tab when a VOR or localizer receiver is the nav source |
| `source_label_enabled` | Source label | on | on / off | shows which nav source the HSI is following (GPS, VLOC1, VOR2, LOC1 and so on): a tab on the readout panel, or plain text in a corner on the other layouts. Tapping it steps to the next source |
| `heading_bug_enabled` | Heading bug | off | on / off | draws a bug on the rose at the selected heading (HEADBUG), greyed when that value is stale. Turn it on once an autopilot or this display publishes a selected heading |
| `heading_bug_color` | Heading bug color | `#00ffff` | colour | colour of the selected-heading bug on the rose; a stale selected heading draws it grey whatever this is |
| `touch_edit` | Touch to set HDG / CRS | on | on / off | touch the HDG or CRS readout, then turn the knob to set it: HDG sets HEADBUG, CRS sets NAV1CRS or NAV2CRS for the selected VLOC source. On GPS, CRS is editable only while the flight plan is in OBS: it sets the OBS course, and push syncs it to the bearing to the waypoint. Inner ring 1 deg, outer ring 10 deg; push syncs HDG to the heading or centres the CDI on CRS |
| `track_indicator_enabled` | Track diamond | on | on / off | draws a diamond on the rose at the GPS ground track (TRACKM), so the gap from the lubber line shows the wind correction; it hides itself without a live track |
| `track_color` | Track diamond color | `#ff00ff` | colour | colour of the GPS ground-track diamond on the rose |
| `track_min_speed` | Track min speed (kt) | `5` | 0 to 50, step 1 | hides the track diamond below this groundspeed, where a GPS track wanders; raise it if the diamond swings while taxiing |
| `turn_rate_enabled` | Turn-rate trend | on | on / off | draws an arc from the lubber line to the heading you will reach in 6 s at the present rate of turn (ROT), with marks at half and standard rate; hidden while that rate is missing or invalid |
| `turn_rate_color` | Turn-rate trend color | `#ff00ff` | colour | colour of the turn-rate trend arc and its rate marks |
| `center_symbol` | Center symbol | `aircraft` | `aircraft`, `none` | the fixed symbol at the centre of the rose: aircraft is a small aircraft outline, none leaves the centre clear (for a face over the moving map) |
| `readout_layout` | Readout layout | `top_panel` | `top_panel`, `corners`, `split`, `inside`, `none` | where the heading, selected-heading and course readouts go. top_panel: one HDG \| MAG \| CRS panel above the rose, with the source and BRG tabs. corners: HDG and CRS boxes in the top corners. split: the heading above the rose, course and selected heading in the bottom corners. inside: every readout inside the rose, for a round face. none: no readouts |
| `numeral_scale` | Numeral size | `1.5` | 0.5 to 3, step 0.1 | size of the heading numbers and N, E, S, W on the rose, against the tick-label size (1.5 = standard); raise it on a large HSI read from far away |
| `depth_rings` | Depth rings | off | on / off | draws two faint rings inside the rose; a styling cue only, they mark no distance |
| `shadow_enabled` | Drop shadow | off | on / off | draws a soft dark glow around the rose and under the readout panel so the HSI stands off a busy map or terrain behind it |
| `bearing1_enabled` | Bearing pointer 1 | off | on / off | makes the single-bar bearing pointer (BRG1) available. It points at its one source, VOR1 or the ADF (Bearing pointer 1 source). It starts Off; the BRG tab steps NONE, BRG 1, BRG 2, BOTH, skipping a pointer on the CDI's own source |
| `bearing1_source` | Bearing pointer 1 source | `vor1` | `vor1`, `adf1` | what the single-bar pointer points at, fixed for this installation: VOR1 (NAV1), or ADF1 for an aircraft with an ADF. An ADF pointer's readout shows ADF, the tuned frequency and the NDB ident from the navaid database; ANT mode shows ANT and no needle |
| `bearing2_enabled` | Bearing pointer 2 | off | on / off | makes the double-bar bearing pointer (BRG2) available. It points at its one source, VOR2 or the ADF (Bearing pointer 2 source). It starts Off; the BRG tab steps NONE, BRG 1, BRG 2, BOTH, skipping a pointer on the CDI's own source |
| `bearing2_source` | Bearing pointer 2 source | `vor2` | `vor2`, `adf1` | what the double-bar pointer points at, fixed for this installation: VOR2 (NAV2), or ADF1 -- the usual choice for a panel with one NAV and one ADF |
| `bearing_color` | Bearing pointer color | `#00ffff` | colour | colour of both bearing needles, their labels and the BRG tab, whatever the source (source colour is the CDI's) |
| `navaid_db_path` | Navaid db path | empty |  | the navaid database from the navaids pack on the device, for the ident of the NDB an ADF pointer is tuned to: the nearest NDB on that frequency within 75 NM. Empty: the ADF readout shows no ident |

<!-- /generated -->

The HSI needs fix-gateway's `compute` plugin to route the selected nav source
into the keys it draws; see [The HSI](The-HSI#feeding-it).

## `heading_tape`

A scrolling compass tape, cardinal letters in cyan and numbers in white. A red
boxed `XXX` when failed or old; greyed with an amber `HDG` box when bad.

![Heading tape](../images/heading_tape.png)

<!-- generated:heading_tape -->

**Heading Tape** · palette category `navigation`

FIX keys it reads by default: `HEAD`.

No options in the configurator beyond the ones every instrument takes.

<!-- /generated -->

## `heading_display`

A boxed heading, three digits and a degree sign (`003°`; north reads `360°`).
Blank when bad, `XXX` when failed or old. Replaced in the palette by `value_text` with a `HDG` prefix.

![Heading display](../images/heading_display.png)

<!-- generated:heading_display -->

**Heading Display** · palette category `navigation` · hidden from the palette, still loads in existing panels

FIX keys it reads by default: `HEAD`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `fg_color` | Foreground | `#ffffff` | colour | heading-text colour |
| `bg_color` | Background | `#000000` | colour | background-box fill colour |
| `bg_opacity` | Background opacity (%) | `100` | 0 to 100, step 1 | how solid the instrument's background is: 100 is solid, 0 is clear, so the synthetic vision or map behind it shows through. Lower it on an instrument laid over another view |

<!-- /generated -->

---

## `turn_coordinator`

A small aircraft banks with the rate of turn (`ROT`, held to +/-5) over a
slip/skid ball driven by `ALAT`. The ball turns amber near the end of its
travel. Each element shows `XXX` if its key has failed or is old, and greys if
it is bad.

![Turn coordinator](../images/turn_coordinator.png)

<!-- generated:turn_coordinator -->

**Turn Coordinator** · palette category `attitude`

FIX keys it reads by default: `ROT`, `ALAT`.

No options in the configurator beyond the ones every instrument takes.

<!-- /generated -->

The ball's gain and smoothing are screen settings, not instrument options:
`alat_multiplier` and `alat_filter_depth` at the screen level.

---

## `wind_display`

![Wind display: 12 kt headwind, 8 kt crosswind from the left](../images/wind_display.png)

<!-- generated:wind_display -->

**Wind Display** · palette category `wind`

How it reads and flies: [The Panel at a Glance](The-Panel-at-a-Glance#wind).

FIX keys it reads by default: `HWIND`, `XWIND`.

No options in the configurator beyond the ones every instrument takes.

<!-- /generated -->

| Row | Positive | Negative |
|---|---|---|
| Top, from `HWIND` | `HW`, headwind | `TW`, tailwind |
| Bottom, from `XWIND` | `RX`, from the right | `LX`, from the left |

Values are whole knots without a sign. The label changes only past +/-0.5 kt, so
noise around zero does not flicker it. An orange `X` means bad or old; a grey `---`
means failed or not published. To make it optional, give the entry
`disabled: WIND_DISPLAY` and set that preference.
