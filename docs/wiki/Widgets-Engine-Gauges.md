# Engine & Data Gauges

The four general-purpose gauges that show any FIX value against its range and
limits. How they read, the EGT leaning modes and the cylinder groups are on
[Engine Monitoring](Engine-Monitoring); this page is the full option list. Each
table is generated from pyEFIS's instrument registry; see
[Widget Reference](Widget-Reference#how-to-read-these-pages).

| `type:` | Shape | Units shown by default |
|---|---|---|
| `arc_gauge` | An arc with a pointer and a readout. | no |
| `horizontal_bar_gauge` | A horizontal bar and a readout. | yes |
| `vertical_bar_gauge` | A vertical bar and a readout; the cylinder bars. | yes |
| `numeric_display` | A readout only, coloured by the limits. | no |

All four:

- have no FIX key of their own: set `dbkey`;
- take their range from the FIX item's minimum and maximum, and their bands
  from its `lowAlarm`, `lowWarn`, `highWarn` and `highAlarm`, set in fix-gateway
  through the [aircraft parameters](Designing-Your-Panel#aircraft-parameters);
- can be selected with the knob to set their value (below).

---

## `arc_gauge`

![Arc gauge](../images/arc_gauge.png)
![Arc gauge, segmented](../images/arc_gauge_segmented.png)

<!-- generated:arc_gauge -->

**Arc Gauge** · palette category `gauge`

How it reads and flies: [Engine Monitoring](Engine-Monitoring).

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `dbkey` | FIX key | empty | FIX key | FIX-database key whose value this gauge displays |
| `name` | Name | empty |  | label drawn on the gauge (e.g. OIL P, CHT) |
| `decimal_places` | Decimal places | `1` |  | digits after the decimal point in the readout |
| `show_units` | Show units | off | on / off | append the FIX key's engineering units to the readout |
| `segments` | Segments | `0` |  | 0 = solid band; >0 draws a segmented (LED-style) band |
| `name_location` | Name location | `top` | `top`, `right` | where the name label sits relative to the gauge |
| `temperature` | Temperature in °F/°C (Units button switches) | off | on / off | ticked: the readout starts in °F (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, °C, and does not switch |
| `pressure` | Pressure in inHg/hPa (Units button switches) | off | on / off | ticked: the readout starts in inHg (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, inHg, and does not switch |
| `tank` | Tank | unset |  | Bind to a tank from the aircraft page |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |
| `encoder_set_key` | Knob writes key | unset | FIX key | FIX key the knob writes; blank = the key this gauge displays |
| `encoder_multiplier` | Knob step | `1` |  | value change per inner-knob detent |
| `encoder_coarse_multiplier` | Outer ring step factor | `10` |  | the outer ring steps the value by knob step x this |
| `encoder_set_scale` | Knob key scale | `1` |  | the knob writes the value times this, whole for an int key: 1000 sends a MHz frequency to a kHz key |
| `encoder_radio_spacing` | Radio channel spacing | empty |  | 25 or 8.33: the knob tunes a radio's standby live, outer ring 1 MHz wrapping 118-136, inner one channel wrapping in the MHz; it keeps the knob (no timeout). Blank = off |
| `encoder_push_command` | Knob push command key | unset | FIX key | radio tuning: the knob's push writes "<seq> VERB" to this command key, e.g. COMCMD1 |
| `encoder_push_verb` | Knob push command | `SWAP` |  | radio tuning: the command the push sends |
| `encoder_set_real_time` | Write while turning | off | on / off | send each step to the FIX key as the knob turns; a timeout before push still reverts it. Ignored with a digit mask |
| `touch_edit` | Touch to edit | off | on / off | touch the gauge to give it the knob; it then marks focus with a ring and edit icon |
| `encoder_num_mask` | Digit mask | unset |  | set the value one digit at a time, e.g. 000.000 for a radio frequency; push moves to the next digit. Blank = step the whole value |
| `encoder_num_mask_blank_character` | Digit mask blank | ` ` |  | character drawn for the digits not yet set |
| `encoder_num_enforce_multiplier` | Digits follow knob step | off | on / off | digit entry offers only digits that give a multiple of the knob step within the key's range |
| `encoder_num_require_confirm` | Confirm after last digit | off | on / off | after the last digit the value flashes and one more push saves it |
| `encoder_num_8khz_channels` | 8.33 kHz channels | off | on / off | digit entry shows 8.33 kHz channel numbers; use with a knob step of 0.008333333333 |
| `encoder_num_blink_time_on` | Digit blink on (ms) | `300` |  | how long the digit being set shows in each blink |
| `encoder_num_blink_time_off` | Digit blink off (ms) | `100` |  | how long the digit being set is hidden in each blink |

Values it reads from the FIX item, set in fix-gateway (the aircraft parameters), not on the panel:

| Value | From | Meaning |
|---|---|---|
| `Min` | min | Range minimum |
| `Max` | max | Range maximum |
| `lowAlarm` | aux | Low alarm (red) |
| `lowWarn` | aux | Low warning (yellow) |
| `highWarn` | aux | High warning (yellow) |
| `highAlarm` | aux | High alarm (red) |

<!-- /generated -->

---

## `vertical_bar_gauge`

![Vertical bar gauge](../images/vertical_bar_gauge.png)
![Vertical bar gauge, segmented](../images/vertical_bar_gauge_segmented.png)

<!-- generated:vertical_bar_gauge -->

**Vertical Bar Gauge** · palette category `gauge`

How it reads and flies: [Engine Monitoring](Engine-Monitoring).

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `dbkey` | FIX key | empty | FIX key | FIX-database key whose value this gauge displays |
| `name` | Name | empty |  | label drawn on the gauge (e.g. OIL P, CHT) |
| `decimal_places` | Decimal places | `1` |  | digits after the decimal point in the readout |
| `show_units` | Show units | on | on / off | append the FIX key's engineering units to the readout |
| `segments` | Segments | `0` |  | 0 = solid bar; >0 draws a segmented (LED-style) bar |
| `bar_style` | Style | `bar` | `bar`, `trim` | bar: the gauge as before; trim: a trim indicator, a dark scale with a neutral mark at 0, the takeoff band from the key's takeoffLow and takeoffHigh, a pointer beside the scale and a red X when the trim position is failed or old |
| `high_label` | High-end label | empty |  | trim style: the word at the scale's high end (top or right), e.g. UP for pitch trim |
| `low_label` | Low-end label | empty |  | trim style: the word at the scale's low end (bottom or left), e.g. DN for pitch trim |
| `temperature` | Temperature in °F/°C (Units button switches) | off | on / off | ticked: the readout starts in °F (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, °C, and does not switch |
| `temperature_difference` | Temperature difference in °F/°C (Units button switches) | off | on / off | ticked: the readout starts in °F (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, °C, as a difference (a span), and does not switch |
| `pressure` | Pressure in inHg/hPa (Units button switches) | off | on / off | ticked: the readout starts in inHg (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, inHg, and does not switch |
| `tank` | Tank | unset |  | Bind to a tank from the aircraft page |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |
| `encoder_set_key` | Knob writes key | unset | FIX key | FIX key the knob writes; blank = the key this gauge displays |
| `encoder_multiplier` | Knob step | `1` |  | value change per inner-knob detent |
| `encoder_coarse_multiplier` | Outer ring step factor | `10` |  | the outer ring steps the value by knob step x this |
| `encoder_set_scale` | Knob key scale | `1` |  | the knob writes the value times this, whole for an int key: 1000 sends a MHz frequency to a kHz key |
| `encoder_radio_spacing` | Radio channel spacing | empty |  | 25 or 8.33: the knob tunes a radio's standby live, outer ring 1 MHz wrapping 118-136, inner one channel wrapping in the MHz; it keeps the knob (no timeout). Blank = off |
| `encoder_push_command` | Knob push command key | unset | FIX key | radio tuning: the knob's push writes "<seq> VERB" to this command key, e.g. COMCMD1 |
| `encoder_push_verb` | Knob push command | `SWAP` |  | radio tuning: the command the push sends |
| `encoder_set_real_time` | Write while turning | off | on / off | send each step to the FIX key as the knob turns; a timeout before push still reverts it. Ignored with a digit mask |
| `touch_edit` | Touch to edit | off | on / off | touch the gauge to give it the knob; it then marks focus with a ring and edit icon |
| `encoder_num_mask` | Digit mask | unset |  | set the value one digit at a time, e.g. 000.000 for a radio frequency; push moves to the next digit. Blank = step the whole value |
| `encoder_num_mask_blank_character` | Digit mask blank | ` ` |  | character drawn for the digits not yet set |
| `encoder_num_enforce_multiplier` | Digits follow knob step | off | on / off | digit entry offers only digits that give a multiple of the knob step within the key's range |
| `encoder_num_require_confirm` | Confirm after last digit | off | on / off | after the last digit the value flashes and one more push saves it |
| `encoder_num_8khz_channels` | 8.33 kHz channels | off | on / off | digit entry shows 8.33 kHz channel numbers; use with a knob step of 0.008333333333 |
| `encoder_num_blink_time_on` | Digit blink on (ms) | `300` |  | how long the digit being set shows in each blink |
| `encoder_num_blink_time_off` | Digit blink off (ms) | `100` |  | how long the digit being set is hidden in each blink |
| `egt_mode_switching` | EGT mode buttons | off | on / off | respond to the EGT mode buttons (Normalize, Peak, Lean) |

Values it reads from the FIX item, set in fix-gateway (the aircraft parameters), not on the panel:

| Value | From | Meaning |
|---|---|---|
| `Min` | min | Range minimum |
| `Max` | max | Range maximum |
| `lowAlarm` | aux | Low alarm (red) |
| `lowWarn` | aux | Low warning (yellow) |
| `highWarn` | aux | High warning (yellow) |
| `highAlarm` | aux | High alarm (red) |
| `takeoffLow` | aux | Takeoff range low end (trim style) |
| `takeoffHigh` | aux | Takeoff range high end (trim style) |

<!-- /generated -->

Only the vertical bar has the EGT modes and the hottest-cylinder ball.
`egt_mode_switching` is in the table above; set the rest in YAML:

| Option | Default | What it does |
|---|---|---|
| `normalize_range` | unset | The span the bar covers in Normalize. |
| `highlight_key` | unset | A FIX key such as `EGTMAX1`; a ball is drawn while this bar's value equals it. |

See [Engine Monitoring](Engine-Monitoring#leaning-egt-modes).

### Trim style

Both bar gauges draw a trim indicator with `bar_style: trim`, as the stock
trim includes (`includes/trim/*-slider-button-control.yaml`) do for `TRIMP`,
`TRIMR` and `TRIMY`, labelled `UP`/`DN` on pitch and `L`/`R` on roll and yaw.

| Part | How it draws |
|---|---|
| Scale | dark grey, the key's `min` to `max` |
| Neutral | a white mark at 0, drawn only when the scale runs from below 0 to above it |
| Takeoff band | green, from the key's `takeoffLow` to `takeoffHigh`, only when both are set and the range overlaps the scale |
| Pointer | a triangle beside the scale (right of a vertical bar, under a horizontal one), held to the scale's ends |
| Ends | `high_label` at the top or right, `low_label` at the bottom or left |
| Failed, old or not a number | a red X across the scale and no pointer, since a removed value would otherwise point at neutral |

`takeoffLow` and `takeoffHigh` are aircraft data on the key, not panel options;
without them no band is drawn. pyEFIS cannot tell whether a trim sensor is
fitted, so turn off the `PITCH_TRIM`, `ROLL_TRIM` or `YAW_TRIM` preference for
an axis that has none (all three ship `true`).

```yaml
- type: vertical_bar_gauge
  options:
    name: Pitch
    dbkey: TRIMP
    show_value: false
    bar_style: trim
    high_label: UP
    low_label: DN
```

---

## `horizontal_bar_gauge`

![Horizontal bar gauge](../images/horizontal_bar_gauge.png)
![Horizontal bar gauge, segmented](../images/horizontal_bar_gauge_segmented.png)

<!-- generated:horizontal_bar_gauge -->

**Horizontal Bar Gauge** · palette category `gauge`

How it reads and flies: [Engine Monitoring](Engine-Monitoring).

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `dbkey` | FIX key | empty | FIX key | FIX-database key whose value this gauge displays |
| `name` | Name | empty |  | label drawn on the gauge (e.g. OIL P, CHT) |
| `decimal_places` | Decimal places | `1` |  | digits after the decimal point in the readout |
| `show_units` | Show units | on | on / off | append the FIX key's engineering units to the readout |
| `segments` | Segments | `0` |  | 0 = solid bar; >0 draws a segmented (LED-style) bar |
| `bar_style` | Style | `bar` | `bar`, `trim` | bar: the gauge as before; trim: a trim indicator, a dark scale with a neutral mark at 0, the takeoff band from the key's takeoffLow and takeoffHigh, a pointer beside the scale and a red X when the trim position is failed or old |
| `high_label` | High-end label | empty |  | trim style: the word at the scale's high end (top or right), e.g. UP for pitch trim |
| `low_label` | Low-end label | empty |  | trim style: the word at the scale's low end (bottom or left), e.g. DN for pitch trim |
| `temperature` | Temperature in °F/°C (Units button switches) | off | on / off | ticked: the readout starts in °F (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, °C, and does not switch |
| `temperature_difference` | Temperature difference in °F/°C (Units button switches) | off | on / off | ticked: the readout starts in °F (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, °C, as a difference (a span), and does not switch |
| `pressure` | Pressure in inHg/hPa (Units button switches) | off | on / off | ticked: the readout starts in inHg (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, inHg, and does not switch |
| `tank` | Tank | unset |  | Bind to a tank from the aircraft page |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |
| `encoder_set_key` | Knob writes key | unset | FIX key | FIX key the knob writes; blank = the key this gauge displays |
| `encoder_multiplier` | Knob step | `1` |  | value change per inner-knob detent |
| `encoder_coarse_multiplier` | Outer ring step factor | `10` |  | the outer ring steps the value by knob step x this |
| `encoder_set_scale` | Knob key scale | `1` |  | the knob writes the value times this, whole for an int key: 1000 sends a MHz frequency to a kHz key |
| `encoder_radio_spacing` | Radio channel spacing | empty |  | 25 or 8.33: the knob tunes a radio's standby live, outer ring 1 MHz wrapping 118-136, inner one channel wrapping in the MHz; it keeps the knob (no timeout). Blank = off |
| `encoder_push_command` | Knob push command key | unset | FIX key | radio tuning: the knob's push writes "<seq> VERB" to this command key, e.g. COMCMD1 |
| `encoder_push_verb` | Knob push command | `SWAP` |  | radio tuning: the command the push sends |
| `encoder_set_real_time` | Write while turning | off | on / off | send each step to the FIX key as the knob turns; a timeout before push still reverts it. Ignored with a digit mask |
| `touch_edit` | Touch to edit | off | on / off | touch the gauge to give it the knob; it then marks focus with a ring and edit icon |
| `encoder_num_mask` | Digit mask | unset |  | set the value one digit at a time, e.g. 000.000 for a radio frequency; push moves to the next digit. Blank = step the whole value |
| `encoder_num_mask_blank_character` | Digit mask blank | ` ` |  | character drawn for the digits not yet set |
| `encoder_num_enforce_multiplier` | Digits follow knob step | off | on / off | digit entry offers only digits that give a multiple of the knob step within the key's range |
| `encoder_num_require_confirm` | Confirm after last digit | off | on / off | after the last digit the value flashes and one more push saves it |
| `encoder_num_8khz_channels` | 8.33 kHz channels | off | on / off | digit entry shows 8.33 kHz channel numbers; use with a knob step of 0.008333333333 |
| `encoder_num_blink_time_on` | Digit blink on (ms) | `300` |  | how long the digit being set shows in each blink |
| `encoder_num_blink_time_off` | Digit blink off (ms) | `100` |  | how long the digit being set is hidden in each blink |

Values it reads from the FIX item, set in fix-gateway (the aircraft parameters), not on the panel:

| Value | From | Meaning |
|---|---|---|
| `Min` | min | Range minimum |
| `Max` | max | Range maximum |
| `lowAlarm` | aux | Low alarm (red) |
| `lowWarn` | aux | Low warning (yellow) |
| `highWarn` | aux | High warning (yellow) |
| `highAlarm` | aux | High alarm (red) |
| `takeoffLow` | aux | Takeoff range low end (trim style) |
| `takeoffHigh` | aux | Takeoff range high end (trim style) |

<!-- /generated -->

A limit of 0 is drawn like any other value. Only a limit that is not set draws no band.

`bar_style: trim` turns it into a trim indicator; see
[Trim style](Widgets-Engine-Gauges#trim-style).

A fuel tank key (`FUELQ1` to `FUELQ3`) can also carry `redDepth`: the depth, in
gallons, of the unusable-fuel red band (14 CFR 25.1553) below the tank's zero.
The configurator writes it from the tank's capacity and unusable fuel; you do
not set it. When it is above 0, the arc and bar gauges extend their scale that
far below zero, draw the strip red, and mark zero with a thin line that
shows past the pointer. The pointer stops at zero, since the key never reads
below it. A key without it, or with 0, draws no band.

---

## `numeric_display`

![Numeric display](../images/numeric_display.png)

<!-- generated:numeric_display -->

**Numeric Display** · palette category `text`

How it reads and flies: [Engine Monitoring](Engine-Monitoring).

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `dbkey` | FIX key | empty | FIX key | FIX-database key whose value is displayed |
| `decimal_places` | Decimal places | `1` |  | digits after the decimal point in the readout |
| `font_mask` | Font mask | `000` |  | widest string the readout reserves space for (sizing) |
| `show_units` | Show units | off | on / off | append the FIX key's engineering units to the readout |
| `value_format` | Value format | `number` | `number`, `h:mm` | number: the value with its decimal places; h:mm: a key in seconds as hours and whole minutes (ENDUR), minutes cut, never rounded up |
| `temperature` | Temperature in °F/°C (Units button switches) | off | on / off | ticked: the readout starts in °F (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, °C, and does not switch |
| `pressure` | Pressure in inHg/hPa (Units button switches) | off | on / off | ticked: the readout starts in inHg (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, inHg, and does not switch |
| `altitude` | Altitude in ft/m (Units button switches) | off | on / off | ticked: the readout starts in feet (or the unit the preferences units: block names) and the Units button switches it; unticked: it shows the bus units, feet, and does not switch |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |
| `encoder_set_key` | Knob writes key | unset | FIX key | FIX key the knob writes; blank = the key this gauge displays |
| `encoder_multiplier` | Knob step | `1` |  | value change per inner-knob detent |
| `encoder_coarse_multiplier` | Outer ring step factor | `10` |  | the outer ring steps the value by knob step x this |
| `encoder_set_scale` | Knob key scale | `1` |  | the knob writes the value times this, whole for an int key: 1000 sends a MHz frequency to a kHz key |
| `encoder_radio_spacing` | Radio channel spacing | empty |  | 25 or 8.33: the knob tunes a radio's standby live, outer ring 1 MHz wrapping 118-136, inner one channel wrapping in the MHz; it keeps the knob (no timeout). Blank = off |
| `encoder_push_command` | Knob push command key | unset | FIX key | radio tuning: the knob's push writes "<seq> VERB" to this command key, e.g. COMCMD1 |
| `encoder_push_verb` | Knob push command | `SWAP` |  | radio tuning: the command the push sends |
| `encoder_set_real_time` | Write while turning | off | on / off | send each step to the FIX key as the knob turns; a timeout before push still reverts it. Ignored with a digit mask |
| `touch_edit` | Touch to edit | off | on / off | touch the gauge to give it the knob; it then marks focus with a ring and edit icon |
| `encoder_num_mask` | Digit mask | unset |  | set the value one digit at a time, e.g. 000.000 for a radio frequency; push moves to the next digit. Blank = step the whole value |
| `encoder_num_mask_blank_character` | Digit mask blank | ` ` |  | character drawn for the digits not yet set |
| `encoder_num_enforce_multiplier` | Digits follow knob step | off | on / off | digit entry offers only digits that give a multiple of the knob step within the key's range |
| `encoder_num_require_confirm` | Confirm after last digit | off | on / off | after the last digit the value flashes and one more push saves it |
| `encoder_num_8khz_channels` | 8.33 kHz channels | off | on / off | digit entry shows 8.33 kHz channel numbers; use with a knob step of 0.008333333333 |
| `encoder_num_blink_time_on` | Digit blink on (ms) | `300` |  | how long the digit being set shows in each blink |
| `encoder_num_blink_time_off` | Digit blink off (ms) | `100` |  | how long the digit being set is hidden in each blink |

Values it reads from the FIX item, set in fix-gateway (the aircraft parameters), not on the panel:

| Value | From | Meaning |
|---|---|---|
| `Min` | min | Range minimum |
| `Max` | max | Range maximum |
| `lowAlarm` | aux | Low alarm (red) |
| `lowWarn` | aux | Low warning (yellow) |
| `highWarn` | aux | High warning (yellow) |
| `highAlarm` | aux | High alarm (red) |

<!-- /generated -->

It colours the value by the limits like the others, without a band. When it is
selected for editing it shows the cyan ring and knob icon from
[The Panel at a Glance](The-Panel-at-a-Glance#touch-a-value-then-turn-the-knob);
the bar and arc gauges turn orange instead.

---

## Options every gauge takes in YAML

These are read by all four but are not in the configurator's list. pyEFIS
applies them and logs that they are undeclared.

| Option | Default | What it does |
|---|---|---|
| `clipping` | off | Hold the value, and any edit, inside the item's range. |

The unit switches are in each gauge's table above: `temperature` and
`pressure` on all four, `temperature_difference` on the two bars (for a span
such as `EGTSPAN1`: it converts the difference without the 32° offset),
`altitude` on `numeric_display` only. Each works only on the types that list
it.

The knob options (`encoder_order`, `encoder_set_key`, `encoder_multiplier`,
`touch_edit` and the rest) are in the configurator; each gauge's table above
lists them.

Selected and turned, a gauge changes its value; a push keeps it; leaving it
until the knob times out puts the old value back.

---

## Ganged gauges

Prefix a gauge type with `ganged_` to repeat it across groups: this is how the
stock screens build their cylinder rows. `gang_type` is required.
`common_options` apply to every member of a group, and a member's own `options:`
override them.

```yaml
- type: ganged_vertical_bar_gauge
  gang_type: horizontal       # required: horizontal or vertical
  row: 8
  column: 1
  span: {rows: 5, columns: 27}
  groups:
    - name: EGT
      common_options:
        egt_mode_switching: true
        normalize_range: 400
      instruments:
        - {options: {name: "1", dbkey: EGT11, show_units: false}}
        - {options: {name: "2", dbkey: EGT12, show_units: false}}
        - {options: {name: "3", dbkey: EGT13, show_units: false}}
        - {options: {name: "4", dbkey: EGT14, show_units: false}}
```

In the configurator, use the palette's cylinder groups instead. The rules for
groups, gaps and `disabled` are on
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#ganged-instruments).
