# FIX Database Keys

pyEFIS draws **FIX keys**, the named values fix-gateway publishes, and writes
some back when the pilot sets something. This page lists the keys the shipped
instruments and configuration read and write. The master list of keys, their
types and their CAN-FIX parameters belongs to fix-gateway and CAN-FIX, not to
pyEFIS; your fix-gateway may define more. How keys, quality flags and aux
values work is on
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#the-data).

## Air data

| Key | Units | Meaning | Read by | Written by |
|---|---|---|---|---|
| `IAS` | kt | Indicated airspeed; carries the V-speed aux values | airspeed tape and dial, `airspeed_box` | |
| `TAS` | kt | True airspeed | the airspeed tape's TAS box, `airspeed_box`, the attitude display (standard-rate marks) | |
| `GS` | kt | Groundspeed | `airspeed_box`, the HSI (track diamond), the flight path marker, the moving map (holds the track below 5 kt; the ND's GS) | |
| `ALT` | ft | Indicated altitude | altitude tape and dial | |
| `VS` | ft/min | Vertical speed | VSI instruments, the flight path marker | |
| `BARO` | inHg | Altimeter setting, always in inHg on the bus | altitude tape | the altitude tape's box, the baro buttons |
| `ALTSEL` | ft | Selected altitude | altitude tape, `autopilot_panel` | the altitude tape's box, the autopilot panel's ALT SEL box |
| `OAT` | °C | Outside air temperature | text readouts on the stock screens; switched by **Units** | |
| `PALT`, `DALT` | ft | Pressure and density altitude | text readouts on the stock screens; `PALT` also the traffic on the map and in synthetic vision | |

**`IAS` aux values:** `Vs`, `Vs0`, `Vno`, `Vne` and `Vfe`. They draw the
airspeed bands; see
[Airspeed, Altitude and Vertical Speed](Airspeed-Altitude-and-Vertical-Speed#airspeed-tape).

## Attitude

| Key | Units | Meaning | Read by |
|---|---|---|---|
| `PITCH` | deg | Pitch | attitude displays |
| `ROLL` | deg | Bank | attitude displays |
| `ALAT` | g | Lateral acceleration (slip) | attitude displays, `turn_coordinator` |
| `ROT` | deg/s | Rate of turn | `turn_coordinator`, the HSI (turn-rate trend) |
| `VPATH` | deg | Flight path angle, used before `VS`/`GS` while it is current (not old, bad or failed) | flight path marker |
| `AOA` | deg | Angle of attack; its `Warn` aux is the stall-warning AOA | the attitude displays' pitch-limit indicator |

## Heading, position and navigation

| Key | Units | Meaning | Read by | Written by |
|---|---|---|---|---|
| `HEAD` | deg | Magnetic heading | HSI, heading instruments, synthetic vision | |
| `MAGVAR` | deg | Magnetic variation | synthetic vision, the moving map, the flight plan page | |
| `MAGMODEL` | | The magnetic model behind `MAGVAR`, `<name> BUILTIN` or `<name> PACK` | the About screen | the gateway |
| `TRACK` | deg | GPS ground track, true | flight path marker, the moving map, the flight plan page's TRK readout (with `MAGVAR`) | |
| `TRACKM` | deg | GPS ground track, magnetic | HSI (track diamond), the moving map, the flight plan page's TRK readout | |
| `LAT`, `LONG` | deg | Position | synthetic vision, the moving map, the flight plan page, listbox Nearest sort | |
| `TALT` | ft | GPS altitude, MSL | synthetic vision (camera height), the moving map's caution mode | |
| `HEADBUG` | deg | Selected heading | HSI, `autopilot_panel` | the HSI's HDG edit, the heading-bug buttons, the autopilot panel's HDG box |
| `NAVSRC` | | Selected nav source: `0` NAV1, `1` NAV2, `2` GPS, `3` GPS2 | HSI | the HSI's source tab |
| `COURSE` | deg | Course of the selected source | HSI | |
| `CDI` | -1 to 1 | Lateral deviation of the selected source | HSI | |
| `CDIV` | | Lateral deviation valid | HSI | |
| `TOFROM` | | TO/FROM of the selected source | HSI | |
| `GSI` | -1 to 1 | Vertical deviation of the selected source | HSI, `virtual_vfr` | |
| `GSV` | | Vertical deviation valid | HSI | |
| `NAVTYPE` | | VOR or LOC, for the source tab; nothing in fix-gateway publishes it today | HSI | |
| `NAVSUPP` | | 1 when the selected NAV radio is a supplemental receiver | HSI (amber `SUPP` mark) | |
| `NAV1CRS`, `NAV2CRS` | deg | Course set on each NAV radio | `nav_radio` (its CRS box) | the HSI's CRS edit, each `nav_radio`'s CRS box |
| `BRG1`, `BRG2` | deg | Bearing pointers 1 and 2 | HSI | |
| `BRG1SRC`, `BRG2SRC` | | What each bearing pointer points at | HSI | the HSI's BRG tab and bearing labels |
| `VOR1BRG`, `VOR2BRG` | deg | Bearing to each VOR | HSI (CRS push) | |
| `ADF1BRG` | deg | Magnetic bearing to the NDB, made by fix-gateway's `compute` from `HEAD` and the receiver's relative bearing `ADF1RB`; routed to a bearing pointer when its `BRGnSRC` is 4 | HSI (ADF pointer) | |
| `ADF1FREQ` | kHz | ADF frequency, 190.0 to 1799.5 in 0.5 kHz steps; the receiver echoes what it is tuned to | HSI (ADF label and NDB ident lookup), the RADIO screen's ADF head | the RADIO screen's ADF head, the map's **TUNE ADF** |
| `ADF1MODE` | | ADF mode: `0` OFF, `1` ANT, `2` ADF, `3` BFO | HSI, the ADF mode key | the ADF mode key (`buttons/adf1-mode.yaml`) |
| `TFCCOUNT`, `TFCnTGT` and the `TFCn` slot fields | | ADS-B traffic targets, from fix-gateway's traffic writer | the moving map's traffic layer, synthetic vision traffic | |
| `TFCSRC` | | What writes the traffic block: `0` nothing, `1` an ADS-B receiver, `2` the internet | the map's `TFC (NET)` legend and `NO NET TFC`, the synthetic vision's traffic legend | |
| `GLDSTAT`, `GLDRNG1` to `GLDRNG36`, `GLDAPTCNT`, `GLDAPTn` | | Engine-out glide reach: status bits, the reach along each 10 degree true radial (nm) and the reachable airports, from fix-gateway's `glide` plugin | the moving map's glide layer | |
| `HWIND`, `XWIND` | kt | Headwind (negative is tailwind), crosswind (positive is from the right) | `wind_display` | |

**Nav-source selection.** `COURSE`, `CDI`, `TOFROM` and `GSI` always carry the
source `NAVSRC` selects. The per-source keys (`NAV1CRS`, `NAV1CDI`, `GPSCRS`
and so on) live in fix-gateway, whose `compute` plugin routes the selected one
into the canonical keys. See [The HSI](The-HSI#nav-sources) and
[The HSI: feeding it](The-HSI#feeding-it). `NAVSRC` is 0 NAV1, 1 NAV2, 2 GPS, 3 GPS2.
The HSI's source tab and the shipped `cdi-source` button both cycle it through
0 to 2 in that order and colour it the same way: green for a NAV source, magenta for GPS.

## Flight plan

The flight-plan engine is fix-gateway's `flightplan` plugin; see
[Flight Plan Engine](https://github.com/billmallard/fix-gateway/wiki/Flight-Plan-Engine).
The flight plan page writes the route and commands to these keys and reads the
engine's guidance back. fix-gateway's key table is the authority; this table is
what pyEFIS touches.

| Key | Units | Meaning | Written by |
|---|---|---|---|
| `FPLfID` / `FPLfLAT` / `FPLfLON` (`f` = 1 to 100) | text / deg / deg | Route slot ident and position | pyEFIS |
| `FPLfTYPE` / `FPLfFLAGS` | | Slot type (0 unknown to 6 map point) / flags (`0x01` fly-over, `0x02` IAF, `0x04` FAF, `0x08` MAP, `0x10` MAHP, `0x20` coded procedure) | pyEFIS |
| `FPLfPT` / `FPLfCRS` / `FPLfDST` | / deg mag / nm | Leg path terminator (`TF` by default) / course / distance or radius | pyEFIS |
| `FPLfALT` / `FPLfSPD` | / kt | Altitude constraint (`"+7000"`; an airway leg's MEA) / speed constraint | pyEFIS |
| `FPLfCTRLAT` / `FPLfCTRLON` / `FPLfTURN` | deg / deg / | Arc centre / turn direction (RF, AF and holds) | pyEFIS |
| `FPLfCRSVAR` | deg, as text | The variation `FPLfCRS` was charted in, positive west (`"6.0"`, `"-15.0"`); `""` for none, when the live `MAGVAR` is used. Written only when the gateway has it | pyEFIS |
| `FPLfSGI` | | The segment row this slot belongs to | pyEFIS |
| `FPLIMPfID` / `FPLIMPfLAT` / `FPLIMPfLON` / `FPLIMPfTYPE`, `FPLIMPCOUNT`, `FPLIMPNAME`, `FPLIMPSEQ` | | A plan uploaded from an EFB, waiting to be accepted; offered while `FPLIMPSEQ` is above 0 and differs from `FPLIMPDONE` | fix-gateway `fpl_exchange` |
| `FPLIMPDONE` | | The `FPLIMPSEQ` the pilot accepted or rejected | pyEFIS |
| `FPLRTE` / `FPLRTESEQ` | | A route string pasted on the gateway's page, waiting to be reviewed; offered while `FPLRTESEQ` is above 0 and differs from `FPLRTEDONE` | fix-gateway `fpl_exchange` |
| `FPLRTEDONE` | | The `FPLRTESEQ` the pilot accepted or rejected | pyEFIS |
| `FPLSfKIND` / `FPLSfID` | | Segment kind (0 waypoint, 1 airway, 2 departure, 3 arrival, 4 approach, 5 missed) / ident (`V27`) | pyEFIS |
| `FPLSfENT` / `FPLSfEXT` / `FPLSfFIRST` / `FPLSfLAST` | | Segment entry and exit idents, first and last slot | pyEFIS |
| `FPLSfPID` / `FPLSfTRN` / `FPLSfRWY` | | A procedure row's coded ident, transition and runway. Written and read only when the gateway has these keys | pyEFIS |
| `FPLSEGCNT`, `FPLCOUNT` | | Segment rows / slots in use | pyEFIS |
| `FPLNAME`, `FPLDBCYC` | | Route name / AIRAC cycle the airways and procedures came from | pyEFIS |
| `FPLAPRTYPE` | | Type of the loaded approach (`RNAV`, `ILS`, `VOR`), empty with none | pyEFIS |
| `FPLSEQ` | | Commit counter, written last; the engine acts when it changes | pyEFIS |
| `DTOID` / `DTOLAT` / `DTOLON` / `DTOTYPE` | | Direct-To target | pyEFIS |
| `FPLCMD` | | `"<seq> VERB [arg]"`: `ACT`, `DTO`, `DTOX`, `SUSP`, `RESUME`, `SCALE`, `OBS <deg>`, `OBS OFF` (OBS from the flight plan menu, and from the HSI's CRS knob in OBS) | pyEFIS |
| `FPLCMDACK` / `FPLMSG` | | Acknowledgement (negative is a rejection) / last message | engine |
| `FPLSTATE` / `FPLACTLEG` | | 0 none, 1 leg, 2 direct, 3 suspended, 4 OBS / slot of the TO waypoint | engine |
| `FPLPHASE` / `FPLAPR` / `FPLINTEG` | | Phase / approach state / integrity | engine |
| `FPLSUSPMAP` | | Suspended at the missed approach point | engine |
| `FPLLDSEQ` | | The `FPLSEQ` of the route the engine has loaded; differs from `FPLSEQ` after a refused commit | engine |
| `FPLHOLDSLOT` / `FPLHOLDENT` / `FPLHOLDCOMMIT` | | Slot of the next hold (0 none) / its entry, `DIRECT`, `TEARDROP`, `PARALLEL` or empty / true once the entry is being flown, false while it is a prediction | engine |
| `XFSTAT` / `XFMSG` | | The X-Plane crossfill's state (0 no link, 1 in step, 2 syncing, 3 partial, 4 differ) / its message, shown in the flight plan page header. Written only where crossfill is set up | fix-gateway `xplane` |
| `XF1ID`... / `XFSEQ` | | X-Plane's plan for the importer: each en-route entry's ident, type, airway and position, the procedures by coded ident, `XFBASE` (the `FPLSEQ` X-Plane's edit was made against), `XFSEQ` last. Read by the display with `xplane_import` on | fix-gateway `xplane` |
| `XFACK` / `XFAMSG` | | The importer's answer: `XFSEQ` once committed, `-XFSEQ` when refused / why it refused, written first | pyEfis (the importer) |
| `CDISCALE` | nm | Full-scale deflection | engine |
| `FPLCRS` / `FPLXTK` / `FPLCDI` / `FPLTF` | deg / nm / -1 to 1 / | Desired track / cross-track / deviation / TO-FROM | engine |
| `FPLFRLAT` / `FPLFRLON` | deg | Where a Direct-To started | engine |
| `WPNAME` / `WPLAT` / `WPLON` | | The TO waypoint | engine |
| `WPFROM` / `WPNEXT` | | FROM and NEXT idents | engine |
| `WPDIS` / `WPETE` | nm / s | Distance and time to the TO waypoint | engine |
| `FPLREMDIS` / `FPLREMETE` | nm / s | Distance and time to the end of the plan | engine |
| `FPLACTSEG` / `FPLSEGREM` | / nm | Segment of the TO slot / distance left in it | engine |
| `FPLALERT` | | Engine alert | engine |
| `FPLfTA` | nm | Fly-by turn anticipation at slot `f`, 0 for no arc; the map draws the turn from it | engine |
| `FPLTURN` | | `L` or `R` while the engine flies the turn coded at the start of a direct-to-fix leg | engine |
| `GPSSRC` | | 0 pyEFIS's plan, 1 an external navigator | fix-gateway configuration |

The `nav_status` line reads `FPLSTATE`, `FPLPHASE`, `WPFROM`, `WPNAME`,
`WPNEXT`, `WPDIS`, `WPETE`, `FPLAPRTYPE`, `FPLDBCYC` and `FPLTURN`. The HSI
reads `FPLSTATE`, `GPSSRC` and `GPSBRG` for GPS OBS; see
[The HSI](The-HSI#gps-obs).

## Autopilot

The autopilot is a fix-gateway source; see [Autopilot](Autopilot). pyEFIS
reads its state and sends it requests.

| Key | Meaning | Read by | Written by |
|---|---|---|---|
| `APENG`, `FDENG`, `YDENG` | Autopilot engaged, flight director on, yaw damper on | `autopilot_panel`; `ap_annunciator` (`APENG`, `YDENG`); the attitude displays' flight director (`FDENG`) | the autopilot |
| `APLAT`, `APVERT` | The active lateral and vertical modes (`HDG`, `GPS`, `ALT`, `VS` and so on) | `autopilot_panel`, `ap_annunciator` | the autopilot |
| `APLATARM`, `APVERTARM` | The armed lateral and vertical modes, a comma list (`GS,ALT`) | `autopilot_panel`, `ap_annunciator` | the autopilot |
| `APALTCAP` | Capturing the selected altitude | `autopilot_panel`, `ap_annunciator`, the altitude tape (ALTSEL box border) | the autopilot |
| `APALTREF` | The altitude ALT hold is holding | `ap_annunciator` | the autopilot |
| `APDISC` | Disconnect alert. A pilot disconnect clears itself after about 5 s; any other is held until acknowledged | `ap_annunciator`; the alert tones (the disconnect tone) | the autopilot |
| `APDISCSRC` | Why the disconnect alert is held: `PILOT`, `AUTO`, or empty when none is. pyEFIS treats empty, missing, old, bad or unknown as `AUTO` | `ap_annunciator` (amber for `PILOT`, red otherwise) | the autopilot |
| `APCAPS` | The modes the autopilot can fly, a comma list | `autopilot_panel` | the autopilot |
| `APMSG` | The autopilot's message | `autopilot_panel` | the autopilot |
| `FDPITCH`, `FDROLL` | Flight director commanded pitch and bank | the attitude displays | the autopilot |
| `APCMD` | A request, one line per press: a sequence number and a key name (`42 HDG`, `43 AP`, `44 LVL` and so on), or `DISC` (`45 DISC`) | `autopilot_panel`, `ap_annunciator` (the sequence number of the last line) | `autopilot_panel` (key presses), `ap_annunciator` (`DISC` to acknowledge a disconnect) |
| `VSSEL` | Selected vertical speed, ft/min | `autopilot_panel`, `ap_annunciator`, `vsi_pfd`, `altimeter_trend_tape`, an altitude tape set to `VS` | the autopilot panel's VS box, the VSI's VS box |
| `IASSEL` | Selected airspeed, kt; 0 is no target | `autopilot_panel`, `ap_annunciator`, the airspeed tape | the autopilot panel's IAS box, the airspeed tape's IAS box |

The airspeed tape, the altitude tape, `altimeter_trend_tape` and `vsi_pfd` also check that `APENG`,
`YDENG`, `APLAT`, `APLATARM`, `APVERT`, `APVERTARM`, `APALTCAP` and `APDISC`
are current before they draw an autopilot cue. `HEADBUG` and `ALTSEL`, which
the panel also sets, are in the tables above.

## Crew alerting

fix-gateway's `cas` plugin decides every crew alert and publishes the sorted
list; pyEFIS draws it in `cas_window` and `cas_marker`
([System & Containers](Widgets-System#cas_window)).

| Key | Meaning | Read by | Written by |
|---|---|---|---|
| `CASMSG1` to `CASMSG12` | One alert each, `LEVEL\|ACK\|ID\|TEXT\|DETAIL` (level 3 warning, 2 caution, 1 advisory; ack 0 or 1), or empty | `cas_window`, `cas_marker` | the `cas` plugin |
| `CASCNT` | Active alerts, including any beyond slot 12 | `cas_window`, `cas_marker` | the `cas` plugin |
| `CASTOP` | Highest unacknowledged level | `cas_window`, `cas_marker`, the alert tones | the `cas` plugin |
| `CASSEQ` | Changes on every list change, written after the slots | `cas_window`, `cas_marker` | the `cas` plugin |
| `CASACK` | The `CASSEQ` a display acknowledged | the `cas` plugin | `cas_window` and the full list, on a touch |

## Engine

Gauges take any key through `dbkey`; the stock screens bind these through
gauge slots (`ARC1`, `BAR15`; see
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#gauge-slots-gauges)):

| Key | Meaning |
|---|---|
| `TACH1` | Engine RPM |
| `MAP1` | Manifold pressure |
| `OILP1` / `OILT1` | Oil pressure / temperature |
| `H2OT1` | Coolant temperature |
| `EGT11` to `EGT1c` | Exhaust gas temperature per cylinder, one per cylinder in fix-gateway's `c` (shipped as 6); `EGTMAX1` is the hottest, `EGTSPAN1` the spread |
| `CHT11` to `CHT1c` | Cylinder head temperature per cylinder (same count); `CHTMAX1` is the hottest |
| `FUELP1` / `FUELF1` | Fuel pressure / flow |
| `FUELQT`, `FUELQ1` to `FUELQ3` | Fuel quantity, total and per tank |
| `FUELREMX` | Fuel remaining reported by an external fuel computer (a Shadin FC-10); shown under the fuel bars with the `FUEL_COMPUTER` flag |
| `FUELUSED`, `FUELREM`, `ENDUR` | Fuel used and remaining (gallons) and endurance (seconds), from fix-gateway's `fuel` plugin; the EMS2 fuel strip shows them |
| `FUELSTAT` | The fuel load's state, bits: 1 load set, 2 restored, 4 flow gap; read by `fuel_load` |
| `FUELCMD`, `FUELCMDACK`, `FUELMSG` | A fuel-load request, `"<seq> VERB [gal] [@START]"`, written by `fuel_load`; the plugin's answer (`seq` accepted, `-seq` refused) and its note or reason |
| `VOLT` / `CURRNT` | Bus voltage / current |
| `THR1` | Throttle |

Each key's range and limits are its aux values (`Min`, `Max`, `lowWarn`,
`lowAlarm`, `highWarn`, `highAlarm`; a fuel tank key can also carry `redDepth`,
its unusable-fuel band); see
[Engine Monitoring](Engine-Monitoring#reading-a-gauge). The EGT buttons write
`EGTBTN1` to `EGTBTN4`.

## Buttons, controls and system

| Key | Meaning | Written by |
|---|---|---|
| `TSBTN{id}<n>` | Touchscreen buttons, one set per display (`TSBTN112` on display 1) | buttons |
| `ENC3`, `ENC4`, `BTN3` | The knob's turn, outer ring and push, as the stock `hmi/encoder_input.yaml` names them | the knob hardware |
| `ENC1` | The menu's encoder | the knob hardware |
| `HIDEBUTTON` | Hides the stock screens' buttons | pyEFIS (button timeout), the **Show Menu** button |
| `SYSMENU` | Opens the [system menu](The-Panel-at-a-Glance#the-system-menu) when it changes from `false` to `true`. A momentary command, like a button: write `true` on the press and `false` on the release. A key held `true` does not reopen the menu once it is closed, and a press while the menu is open does nothing. pyEFIS only reads it. Without `SYSMENU` in the database this route is off, with a warning in the log; the corner swipe still works | a control head or knob binding |
| `DIM` | Display brightness step | the dimmer buttons |
| `PITCHSET` | AHRS pitch offset in degrees, -10 to +10. After a confirm pyEFIS asks the gateway to send the key back | the system menu's **Setup > Pitch Offset** |
| `TRIMP`, `TRIMR`, `TRIMY` | Trim position | the trim buttons |
| `MAPRANGE` | Map range in NM, when a map's `range_key` names it. The map publishes its range, a free one after a pinch, wheel or knob zoom included, and lands a write from elsewhere on its nearest rung. RANGE - and + step the showing map's ladder (`step value`) | the bound map, the RANGE buttons through it, the kiosk reset |
| `MAPORIENT`, `MAPTERRAIN`, `MAPNDMODE` | Map orientation (0 track up, 1 north up), terrain layer and ND mode (0 off, 1 arc, 2 centred), when a panel binds them | map buttons; the orientation and ND buttons and the panel's bindings on them (`TSBTN{id}66`, `TSBTN{id}67`) |
| `MAPDCLTR` | Map declutter level, 0 to 4, when a map's `declutter_key` names it. A restored level other than 0 wins over the screen's `declutter`; a restored 0 is replaced by the screen's `declutter` when that is not 0 | the bound map, the DCLTR button and its stock binding |
| `MAPAIRPORTS`, `MAPAIRSPACE`, `MAPFIXES`, `MAPNAVAIDS`, `MAPAIRWAYS`, `MAPROADS`, `MAPRIVERS`, `MAPTRAFFIC`, `MAPGLIDE` | Each map layer's on/off, when a map's `layer_keys` is `MAP` | the bound map's layer panel, the map toggle buttons and the panel's bindings on them |
| `MAPSTYLE` | Map style, 0 standard, 1 nav only, 2 VFR (the chart), when a map's `map_style_key` names it | the STYLE button and the panel's binding on it, and the map itself: its layer panel's VFR CHARTS key, and the step past VFR on a map with no chart |
| `MAPRADAR`, `MAPMETAR` | The map's radar and METAR dots on/off, when a map's `nexrad_key` and `flight_category_key` name them | the bound map's RADAR key (`MAPRADAR`), the RADAR and METAR buttons and the panel's bindings on them |
| `MAVSTATE`, `MAVMODE`, `MAVMSG`, `MAVADJ`, `MAVWPVALID` | Autopilot state, mode, message, adjustment, waypoint valid | |
| `MAVREQADJ`, `MAVREQTRIM`, `MAVREQGUIDED`, `MAVREQCRUISE` | Autopilot requests | autopilot buttons |
| `COM*{radio_id}` | Radio frequencies, names and status for the MGL radio screens and `com_radio` (`COMACTFREQ1`) | the radio |
| `COMSTDFREQSET{radio_id}` | The standby frequency asked for, whole kHz; the radio tunes and reports it back in `COMSTDFREQ{radio_id}` | `com_radio`, the stock COM standby display's knob |
| `COMCMD{radio_id}` | A request to the radio, `"<seq> SWAP"` | `com_radio`'s flip-flop key and push, the stock COM standby display's push |
| `NAV{radio_id}FREQ`, `NAV{radio_id}STDFREQ`, `NAV{radio_id}ID`, `NAV{radio_id}TYPE` | A NAV radio's active and standby frequency (MHz), the station ident it decoded, and the station type (0 none, 1 VOR, 2 LOC, 3 LOC back course), read by `nav_radio` | the radio |
| `NAV{radio_id}STDFREQSET` | The NAV standby frequency asked for, whole kHz | `nav_radio`'s knob |
| `NAVCMD{radio_id}` | A request to the NAV radio, `"<seq> SWAP"` | `nav_radio`'s flip-flop key and push |
| `NAV{radio_id}CRS`, `VOR{radio_id}BRG` | The radio's course, and the bearing to its station that a push on CRS sets it to | `NAV{radio_id}CRS`: `nav_radio`'s CRS box and the HSI's CRS edit |
| `XPDRCODE`, `XPDRMODE`, `XPDRREPLY`, `XPDRIDENT`, `XPDRALT`, `XPDRADSB`, `XPDRFLTID` | The transponder's code (four digits 0-7), mode (0 OFF, 1 STBY, 2 ON, 3 ALT, 4 GND, 5 TEST), reply light, IDENT period, reported pressure altitude, ADS-B Out state and flight ID, read by `xpdr` | the transponder |
| `XPDRSPECIAL` | The special series the code is in (0 none, 1 7500, 2 7600-7677, 3 7700-7776, 4 7777), which `xpdr` annunciates | fix-gateway's compute |
| `XPDRCMD` | A request to the transponder, `"<seq> CODE dddd"`, `VFR`, `MODE ...` or `IDENT` | `xpdr`'s keypad, knob and keys |
| `AUD{s}MIC`, `AUD{s}COM1`, `AUD{s}COM2`, `AUD{s}NAV1`, `AUD{s}NAV2`, `AUD{s}ADF1`, `AUD{s}MKR`, `AUD{s}ALRT`, `AUD{s}ISO`, `AUD{s}AUX` | Headset station `s`'s mic select (0 none, 1 COM 1, 2 COM 2), what it hears, its isolation and AUX, read by `audio_panel` | the audio plugin |
| `AUD{s}VOL`, `AUD{s}ALRTV`, `AUD{s}AUXV` | Station `s`'s volume and AUX level in dB, and its alert level above the floor | the audio plugin |
| `AUDMODE`, `AUDSQL`, `AUDPATH` | The intercom mode (1 ISO, 2 CREW, 3 ALL), the squelch, and the audio path (0 NONE, 1 DIGITAL, 2 ANALOG, 3 SIM, 4 UNKNOWN, 5 pending) | the audio plugin |
| `AUDCMD` | A request to the audio plugin, `"<seq> VERB args"` (`LISTEN`, `ISO`, `AUX`, `MIC`, `MODE`, `VOLSTEP`, `ALRTSTEP`, `SQLSTEP`, `AUXSTEP`) | `audio_panel` |
| `PYEFIS_VERSION` | pyEFIS's version | pyEFIS |
| `GATEWAY_VERSION`, `ACID`, `TIMEZ`, `TIMEL` | Gateway version, aircraft ID, UTC and local time, shown on the stock screens. `GATEWAY_VERSION` also goes into the About screen and the startup log | |
| `GATEWAY_BUILD` | The gateway's build, for the About screen and the startup log | the gateway |
| `DEMOLIVE` | The gateway's demo source is running. pyEFIS shows the DEMO marking while it is true and current | the demo source |
| `DEMOPAGE` | The page the demo script wants up, `SCREEN` or `SCREEN/TAB`. Followed only in kiosk mode | the demo source |
| `DEMOLOOP` | Changes each time the demo route starts over. In kiosk mode it triggers the visitor reset ([Demo kiosk](Customizing-Beyond-the-Configurator#demo-kiosk)) | the demo source |

## Quality flags

Every key carries `old`, `bad`, `fail` and `annunciate` flags beside its value.
Instruments show them as each page describes. A value of NaN or infinity is
shown as failed, whatever its flags say. Button conditions can test them
as `KEY.old`, `KEY.bad`, `KEY.fail` and `KEY.annunciate`, and read aux values
as `KEY.aux.<name>`; see
[Text & Interactive](Widgets-Text-and-Interactive#conditions).
