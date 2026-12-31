# pyEfis Requirements

This document defines requirements for pyEfis display features. Requirements here
represent intended behavior for the pyEfis EFIS display system and are tracked
separately from upstream MakerPlane development.

## Requirement IDs

Format: `EFIS-<AREA>-<NNN>`

---

### True Airspeed Display

- **EFIS-TAS-001:** The PFD shall display True Airspeed (TAS) as a numeric value with a `TAS` label.
- **EFIS-TAS-002:** TAS shall be sourced from the FIX database key `TAS`; if unavailable the display shall show dashes and not blank the field silently.
- **EFIS-TAS-003:** TAS shall be displayed in the same unit system as IAS (knots by default, configurable).
- **EFIS-TAS-004:** TAS display shall be positioned near the airspeed tape so the relationship between IAS and TAS is visually clear without occluding primary IAS readout.
- **EFIS-TAS-005:** TAS display shall be independently enable/disable-able via the preferences system without code changes.

---

### Airspeed Trend

- **EFIS-TREND-001:** The airspeed tape shall include a trend indicator showing predicted airspeed at a configurable look-ahead time (default 6 seconds).
- **EFIS-TREND-002:** The trend indicator shall be rendered as an arrow or line extending from the current airspeed bug along the tape axis, in the direction of acceleration or deceleration.
- **EFIS-TREND-003:** Trend magnitude shall be computed from the rate of change of IAS, smoothed over a configurable averaging window (default 3 seconds) to suppress sensor noise.
- **EFIS-TREND-004:** The trend indicator shall not be displayed when the computed rate of change is below a configurable noise floor threshold.
- **EFIS-TREND-005:** The trend look-ahead time, averaging window, and noise floor shall be configurable via the preferences system.
- **EFIS-TREND-006:** Trend indicator shall be independently enable/disable-able via the preferences system.

---

### Synthetic Vision System (SVS)

- **EFIS-SVS-001:** The attitude indicator background shall support an optional Synthetic Vision System (SVS) mode that replaces the solid sky/ground gradient with a 3D terrain representation.
- **EFIS-SVS-002:** SVS shall use aircraft position (latitude, longitude, altitude) from the FIX database to determine terrain viewpoint. The altitude is the geometric MSL height `TALT`, not the baro-corrected `ALT` (AI-SVS-002).
- **EFIS-SVS-003:** SVS shall use aircraft attitude (pitch, roll, heading) from the FIX database to orient the terrain view.
- **EFIS-SVS-004:** The standard terrain data source shall be NASA SRTMGL3 V003 (3 arc-second / 90 m resolution), distributed as 1°×1° HGT tiles (big-endian signed 16-bit integers, 1201×1201 samples). The full global dataset (14,297 land tiles, ~13.6 GB) fits on a 32 GB microSD card. Higher-resolution sources (e.g., USGS 1/3 arc-second for the US) may be substituted via the terrain provider interface without code changes.
- **EFIS-SVS-005:** SVS terrain rendering shall apply colour coding to distinguish terrain clearance zones relative to current aircraft altitude: green ≥ 1000 ft clearance, yellow 500–999 ft, red < 500 ft, magenta at or above aircraft altitude. Thresholds shall be configurable.
- **EFIS-SVS-006:** When SVS terrain data is unavailable or outside the loaded tile area, the display shall fall back to the standard sky/ground gradient without error annunciation.
- **EFIS-SVS-007:** SVS rendering shall not degrade the PFD attitude indicator update rate below 20 Hz on the reference hardware platform: an Intel N150 computer (the Beelink Mini S13, 12 GB LPDDR5 build; `docs/svs_hardware_options.md`) drawing the main PFD at 1920x1200, alone or with a second display. The rate is the attitude indicator's frames per second (the SVS and the AI symbology are drawn in one pass), measured by the FRAME1 method (`docs/perf/frame1`). Other computers are not covered by this requirement; on them the user confirms the rate before enabling SVS (EFIS-SVS-008), and `docs/svs_hardware_options.md` lists the measured results.
- **EFIS-SVS-008:** SVS shall be independently enable/disable-able via screen YAML config (`svs: enabled: false`). Default is **disabled**; users explicitly enable it after verifying their hardware meets performance requirements. The standard AI shall remain fully functional when SVS is disabled.
- **EFIS-SVS-009:** The SVS implementation shall define a terrain data provider interface so alternative terrain backends can be substituted without changes to the rendering layer.
- **EFIS-SVS-010:** SVS shall include configurable display of terrain-referenced obstacles (towers, buildings) when an obstacle database is provided via the data management tool.
- **EFIS-SVS-011:** SVS shall render terrain on the GPU through a single OpenGL renderer (`renderer: opengl`, the default and only tier; any OpenGL ES 3.1 GPU). There is no CPU rendering tier. The legacy tier names (`cpu_sparse`, `cpu_dense`, `cpu_ultra`, `polar`) shall still be accepted in config for compatibility, logged as deprecated, and ignored. If the OpenGL renderer cannot initialise or fails while drawing, SVS shall disable itself for the rest of the session and the AI shall annunciate `SVS UNAVAIL` while continuing to show the standard sky/ground display.
- **EFIS-SVS-012:** SVS lookahead range shall be configurable in nautical miles (`range_nm`, default 30). Terrain data shall be loaded for a radius of `range_nm` around the current aircraft position; tiles outside this radius shall be unloaded to bound memory use.
- **EFIS-SVS-013:** SVS configuration shall follow this schema in the screen YAML:
  ```yaml
  svs:
    enabled: false
    renderer: opengl         # only tier (EFIS-SVS-011)
    range_nm: 30
    tile_path: /media/terrain/srtm3
    obstacle_path: /media/terrain/obstacles
    clearance_green_ft: 1000
    clearance_yellow_ft: 500
    clearance_red_ft: 0
  ```
- **EFIS-SVS-014:** The SVS position computation shall reuse the same `pixelsPerDeg` coordinate frame established by the FPM feature: terrain grid points are projected into the AI viewport using pitch/roll transforms identical to the FPM symbol, ensuring SVS terrain and FPM are geometrically consistent.
- **EFIS-SVS-015:** SVS is recommended for display sizes of 7 inches or larger; on displays smaller than 7 inches the terrain detail is resolution-limited and the feature may be disabled by default in the relevant screen YAML layouts.

---

### Wind Components Display

- **EFIS-WIND-001:** The PFD shall display headwind/tailwind and crosswind components in the upper-left area of the display, just below the auto-pilot status text and adjacent to the airspeed tape, without overlapping the trim cluster.
- **EFIS-WIND-002:** Headwind component shall be sourced from FIX database key `HWIND`; positive values indicate headwind, negative values indicate tailwind.
- **EFIS-WIND-003:** Crosswind component shall be sourced from FIX database key `XWIND`; positive values indicate wind from the right, negative values indicate wind from the left.
- **EFIS-WIND-004:** `HWIND` and `XWIND` shall be computed by fix-gateway from `WINDSPD` and `WINDDIR` via the `wind_components` compute function.
- **EFIS-WIND-005:** `WINDSPD` and `WINDDIR` shall be computed by fix-gateway from GPS inputs `GS`, `TRACK`, `TAS`, and `HEAD` via the `wind_triangle` compute function (GPS wind triangle baseline).
- **EFIS-WIND-006:** External sources (ADS-B wind, dedicated sensors) may override `WINDSPD` and `WINDDIR` directly; the display and component calculation are decoupled from the wind source.
- **EFIS-WIND-007:** Each component row shall encode direction by switching its two-character label rather than rendering an arrow symbol: `HW`/`TW` for headwind/tailwind, `RX`/`LX` for crosswind from right/left. Magnitude is always shown as an unsigned integer in knots.
- **EFIS-WIND-008:** Sign determination shall apply a ±0.5 kt deadband: values within the deadband round to zero and use the positive-side label (`HW`, `RX`) to suppress label flicker from sensor noise around zero.
- **EFIS-WIND-009:** State shall be communicated by colour and content:
  - **Healthy** — white label and value (e.g., `HW 12`).
  - **Bad** (data flagged unreliable) — amber label and an amber `X` in place of the value, hiding the suspect number while flagging the condition.
  - **Stale** (data flagged old: the source stopped updating) — drawn as Bad (INS5, AER-6588).
  - **Failed** (data unavailable) — dim grey label and `---` in place of the value; the label reverts to the positive-side default (`HW`, `RX`) since sign cannot be trusted.
- **EFIS-WIND-010:** The wind display shall be independently enable/disable-able via the `WIND_DISPLAY` preference key (default disabled), paralleling the existing `TRIM_CONTROLS` pattern. Disabling it shall not raise errors when `HWIND`/`XWIND` are absent from the FIX database.
- **EFIS-WIND-011:** When the wind display is enabled but `HWIND`/`XWIND` are not defined in the FIX database (e.g., gateway has not deployed the `wind_components` compute function), the widget shall display the failed state and shall not raise exceptions.
- **EFIS-WIND-012:** Wind display is supplemental information; it shall use a font size comparable to the label text rather than a primary-instrument-sized readout.

---

### Flight Path Marker (FPM)

The Flight Path Marker (also known as the velocity vector or flight path vector) shows where the aircraft's center of gravity is actually moving through space, as distinct from where the nose is pointed. This provides immediate intuitive feedback on energy state, angle of attack margin, and departure from desired flight path — particularly valuable in IMC, turbulence, and unusual attitudes.

Two computation methods are defined. GPS-based FPM (implemented first) uses GPS ground speed and track versus magnetic heading to derive flight path angle and drift. Aerodynamic FPM (future) uses True Airspeed and inertial vertical speed for an air-mass-referenced indication; the architecture shall accommodate both without redesign.

- **EFIS-FPM-001:** The attitude indicator shall display a Flight Path Marker (FPM) symbol showing the aircraft's actual flight path direction within the AI coordinate frame.
- **EFIS-FPM-002:** The FPM symbol shall be a circle with two short horizontal stub wings extending left and right, and a short vertical stem extending upward — consistent with conventional EFIS FPM symbology (Garmin, Honeywell style).
- **EFIS-FPM-003 (GPS FPM):** FPM vertical position shall be computed as flight path angle γ = arctan(VS / GS), where VS is in ft/min and GS is in ft/min (GS_knots × 101.269). Positive γ displaces the marker above the horizon; negative below.
- **EFIS-FPM-004 (GPS FPM):** FPM horizontal position shall be computed as drift angle = TRACK − HEAD, normalised to ±180°. Positive drift (wind from left, crabbing right) displaces the marker right of center.
- **EFIS-FPM-005:** FPM position shall use the same pixels-per-degree scale as the AI pitch ladder (`pixelsPerDeg`) so the marker reads directly against the pitch graduation marks.
- **EFIS-FPM-006:** The FPM marker shall be positioned within the rolled AI coordinate frame (it moves with the horizon line as the aircraft banks) but the symbol itself shall remain upright (wings horizontal in display space at all bank angles).
- **EFIS-FPM-007:** The FPM shall be clamped to the visible AI area; it shall not be drawn outside the widget boundary.
- **EFIS-FPM-008:** FIX database keys required for GPS FPM: `VS` (ft/min), `GS` (knots), `TRACK` (degrees magnetic), `HEAD` (degrees magnetic). When any required key carries a fail flag, the FPM shall not be drawn.
- **EFIS-FPM-009:** The FPM shall be independently enable/disable-able via the AI instrument options in the screen YAML (`show_fpm: true/false`, default true).
- **EFIS-FPM-010:** The implementation shall define a clear separation between the FPM position computation and the symbol drawing so that a future aerodynamic FPM variant (using `TAS` and inertial `VS`) can be substituted by changing the computation method only, without altering the drawing code.
- **EFIS-FPM-011:** When GPS FPM data is valid, the FPM symbol shall be rendered in lime green. When data quality is degraded (bad flag set on any input) but not failed, the symbol shall be rendered in amber to indicate reduced confidence.

---

### Selected Altitude (Altitude Alerting)

The selected altitude is FIX key `ALTSEL` (int, ft, -1000 to 60000). fix-gateway ships it in `config/database/gcu.yaml`, so a gateway update delivers it with no hand edit (fix-gateway #90). This works when fixgw starts without `--config-file`. An install started with `--config-file` skips the config update, and that includes fix-gateway's shipped systemd unit (fix-gateway #92). Before #90 it lived in the user's `custom.yaml` and older installs had to add it by hand. A copy left in `custom.yaml` still loads, and it overrides the shipped definition. It mirrors CAN-FIX parameter 461 "Selected Altitude", and fix-gateway sends it on 461 (0x1CD) with its annunciate flag. The original text spelled it `ALT_SEL`, a key that never existed (corrected 2026-10-26, pyEfis #310).

- **EFIS-ALTSEL-001:** The altimeter tape shall display a selected (target) altitude bug at the tape position corresponding to the selected altitude value, drawn in the pilot-selected colour (cyan, `docs/instrument_bugs_design.md`). *(Implemented, pyEfis #310: a notched bug on the tick edge of the tape.)*
- **EFIS-ALTSEL-002:** Selected altitude shall be sourced from FIX database key `ALTSEL`; if the key is absent or has no valid value (failed), no bug shall be drawn and the readout shall show dashes. *(Implemented, pyEfis #310.)*
- **EFIS-ALTSEL-003:** The selected altitude value shall be displayed numerically for unambiguous readout. *(Implemented, pyEfis #310: the selected-altitude box at the top of the tape.)*
- **EFIS-ALTSEL-004:** When the bug is outside the visible tape range, a clipped indicator shall appear at the appropriate tape edge to indicate direction to the selected altitude. *(Implemented, pyEfis #310: the bug pegs half-visible at the edge.)*
- **EFIS-ALTSEL-005:** fix-gateway shall compute altitude deviation as `ALT - ALTSEL` and set the `ALTSEL` annunciate flag when the absolute deviation exceeds a configurable threshold (default ±200 ft). The alert arms on capture: it arms once `ALT` has come within the threshold of `ALTSEL`, and a new `ALTSEL` value disarms it until that value is captured. A climb or descent to a newly selected altitude is therefore not an alert; leaving a captured altitude is (Bill, AER-4328, 2026-10-31). *(Implemented, fix-gateway #90: a deviation item in the annunciate plugin. Once set, the flag holds until the deviation is back under threshold minus a 20 ft deadband. An old, bad or failed `ALT` or `ALTSEL` clears it.)*
- **EFIS-ALTSEL-006:** When the annunciate flag is active, the altitude bug shall change colour to amber/red to provide a continuous visual deviation alert; the alert shall clear automatically when the aircraft returns within the threshold band. *(Implemented, pyEfis #362: `BugBinding` reads the `ALTSEL` annunciate flag set by fix-gateway #90. The selected-altitude box and the bug turn `alt_bug_alert_color`, amber `#ffb000` by default, and clear when the gateway clears the flag. pyEfis does not compute the deviation.)*
- **EFIS-ALTSEL-007:** *(Reversed 2026-10-25, Bill; pyEfis #310 supersedes #7.)* The EFIS is a writer of `ALTSEL`. The selected-altitude box at the top of the altimeter tape is touch-selectable. Once it has focus, the inner knob steps 100 ft and the outer knob steps 1000 ft. A push syncs the value to the current altitude, rounded to the nearest 100 ft. Every step is clamped to the `ALTSEL` min/max and written to the bus immediately. The original requirement made the EFIS read-only for selected altitude.
- **EFIS-ALTSEL-008:** `ALTSEL` shall be settable by any connected FIX client, including the EFIS (007), an autopilot controller panel or ground-configuration tool; the architecture shall not assume a specific input device. *(Met, fix-gateway #90: `ALTSEL` is an ordinary FIX key that any FIX client may write. fix-gateway sends it on CAN-FIX 461 but does not read 461, so a controller that only talks CAN-FIX cannot set it yet.)*
- **EFIS-ALTSEL-009:** The alerting threshold shall be configurable in fix-gateway config without code changes (default 200 ft). *(Implemented, fix-gateway #90: `threshold` and `deadband` on the `ALTSEL` item in `config/connections/annunciate.yaml`.)*
- **EFIS-ALTSEL-010:** The altitude deviation alert shall be computed and annunciated in fix-gateway so the logic is available to all connected displays and clients, not only the EFIS. *(Implemented, fix-gateway #90: the flag is set in the gateway on `ALTSEL` itself, so every FIX client and the CAN-FIX 461 frame carry it.)*

---

### Autopilot Mode Annunciation (AFC4)

The autopilot state is FIX keys written by the autopilot source only (fix-gateway
`database/autopilot.yaml`, AFC1). The display shows that state and never a button press
(makerplane brief `autopilot_control_head_plan.md` section 3). Detailed requirements with
FAA page cites: [`ap_annunciator_widget_spec.md`](ap_annunciator_widget_spec.md) section 4.

- **EFIS-AP-001:** The PFD shall show the autopilot's mode annunciation strip across the top of the attitude display: AP and YD engagement first, then the active lateral and vertical modes in green, the armed modes in white in their own places, and the active vertical target where the contract names it, including the altitude ALT hold is holding (`APALTREF`), which is not the preselect (`ALTSEL`). This is the "auto-pilot status text" space EFIS-WIND-001 reserves. *(Implemented, AFC4: `ap_annunciator`.)*
- **EFIS-AP-002:** A change of active mode, including altitude capture, shall be boxed and flash for a brief period (10 s by default). *(Implemented, AFC4.)*
- **EFIS-AP-003:** An autopilot disconnect (`APDISC`) shall show a red, flashing `AP` until the pilot acknowledges it; the latch is the autopilot source's. *(Visual implemented, AFC4; the aural part waits for audio.)*
- **EFIS-AP-004:** When the autopilot state keys go old, bad or failed, the strip and every cue the state gates (the `IASSEL` and `VSSEL` bugs, the `IASSEL` box's active look, the `ALTSEL` capture look) shall be removed, and the strip shall show `NO AP DATA`. *(Implemented, AFC4.)*
- **EFIS-AP-005:** The `IASSEL` box on the airspeed tape shall be shown whenever `IASSEL` exists, as the `ALTSEL` box is, and be touch and knob editable like it in any autopilot mode or none: 1 kt inner, 10 kt outer, push to sync to the current airspeed. *(Implemented, AFC4; Bill, AER-5808; shown and editable outside IAS, APTGT1.)*

---


## Notes

- Requirements marked as EFIS-SVS are architectural scope definitions; full SVS implementation requires terrain data pipeline design as a prerequisite.
- All configurable parameters shall follow the existing pyEfis preferences YAML pattern.
- FIX database key dependencies (TAS, IAS, pitch, roll, heading, lat, lon, alt) shall be validated at startup with graceful degradation when keys are absent.
