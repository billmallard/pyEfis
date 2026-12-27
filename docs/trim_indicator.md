# The trim indicator (TRIMIND1)

pyEfis#1019. The vertical and horizontal bar gauges draw a trim indicator with
`bar_style: trim`. It reads where the trim is from `TRIMP`, `TRIMR` and
`TRIMY`, which fix-gateway rules a measured position (TRIMSRC1, fix-gateway
`doc/trim_keys.md`): percent of the travel from neutral to the stop on that
side, -100 to 100, positive nose up, right wing down and nose right. No new key.

## What it draws

| Part | How |
|---|---|
| Scale | dark grey (`helpers.TRIM_SCALE_COLOR`), the key's `min` to `max` |
| Neutral | a white mark at 0, across the scale and out on the side away from the pointer |
| Pointer | a white triangle beside the scale (right of a vertical one, under a horizontal one), its tip at the value, held to the scale's ends |
| Takeoff band | green, from the key's `takeoffLow` to `takeoffHigh` aux, only when both are set and overlap the scale |
| Ends | `high_label` at the top (or right), `low_label` at the bottom (or left) |
| Failed or old | a red X across the scale and **no pointer**: the gauge removes a failed or old value as 0, and a pointer at 0 would read neutral (IFLAG2's removal, the tapes' red X from CERT1a) |
| Bad | the pointer stays, in the suspect grey, as on the other gauges |
| Key not defined | the failed look (IFLAG5) |

The direction matches the airplane: nose-up trim moves the pitch pointer up,
toward `UP`. `AP TRIM` (APTRIM1) names the same direction.

## Where the takeoff range comes from

The takeoff range is aircraft data, so it rides the key as aux, like the
V-speeds on `IAS`, not as a panel option. fix-gateway declares `takeoffLow`
and `takeoffHigh` on the three trim keys; the configurator writes them from
the aircraft profile into `aircraft.ini`. Unset (the shipped state) draws no band.

## Using it

The stock trim includes (`includes/trim/*-slider-button-control.yaml`) use
it, with `UP`/`DN` on pitch and `L`/`R` on roll and yaw. Each axis is shown
only where the screen places it: the stock `svs.yaml` and `virtual_vfr.yaml`
gate them with the `PITCH_TRIM`, `ROLL_TRIM` and `YAW_TRIM` preferences.

**Turn off every axis that has no trim sensor** (`PITCH_TRIM`, `ROLL_TRIM`,
`YAW_TRIM`; the stock preferences turn all three on). pyEfis cannot tell
whether a sensor is fitted. Without one, what the axis shows depends on the
gateway. A fix-gateway whose trim keys do not name their `sources` reports a
key nothing writes as valid at 0, so the indicator draws a pointer at neutral
that measures nothing. With `sources` (fix-gateway#795), the key reads old and
the indicator draws its red X. Neither is a trim reading.

In a panel of your own:

```yaml
- type: vertical_bar_gauge
  row: 70
  column: 2
  span: {rows: 30, columns: 9}
  options:
    name: TRIM
    dbkey: TRIMP
    bar_style: trim
    high_label: UP
    low_label: DN
    show_value: false
    show_units: false
```

`bar_style: bar` (the default) is the gauge as before; the labels and the
takeoff aux change nothing in it. Tests: `tests/instruments/gauges/test_trim_style.py`.
