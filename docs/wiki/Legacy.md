# Legacy: the stock screens

> **This page describes the original system.** These screens still ship and
> still load, but they are no longer the recommended way to set up a panel.
> Design your panel in the configurator instead
> ([Designing Your Panel](Designing-Your-Panel)); the rest of this manual
> describes that system.

Before the configurator, pyEFIS shipped a fixed set of screens, laid out in YAML
and adapted through the preferences. They are what a device shows until a panel
is pulled, and what stays loaded beside a one-screen configurator panel.

The pictures on this page come from the original documentation and show those
screens with sample data.

## Which stock screens load

`screens/default_list.yaml` lists them, in this order:

| Name | File | What it is |
|---|---|---|
| `DataStatus` | `screens/datastatus.yaml` | The navdata status screen; see [Data Status, Updates and Notices](Data-Status-Updates-and-Notices). Boots on the ground; see that page. |
| `PFD` | `screens/pfd.yaml` | The stock primary flight display. The default boot screen (`defaultScreen: PFD` in `main/default.yaml`). |
| `PFD_AI_ONLY` | `screens/pfd_ai_only.yaml` | The attitude bundle across the full width, with no engine or radio column. |
| `RADIO` | `screens/radio.yaml` | Radio tuning. |
| `EMS` | `screens/ems.yaml` | Engine monitoring beside the attitude bundle. |
| `EMS2` | `screens/ems2.yaml` | A full engine page, no attitude. |
| `FLIGHTPLAN` | `screens/flightplan.yaml` | The moving map and nav status line on the left, the flight plan page on the right. |

pyEFIS also adds the About screen to every configuration. `screens/android.yaml`
ships too, but is not in the list; add `SCREEN_ANDROID` to load it. A
configurator panel replaces `PFD` (one screen) or the whole list (several
screens); see
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#what-the-configurator-owns).

## The attitude bundle

Most stock flight screens share one include, `includes/ahrs/virtual_vfr.yaml`:
the `virtual_vfr` attitude display with the HSI over it, airspeed and altitude
tapes, a vertical-speed indicator (`vsi_pfd` or a VS tape, chosen by the
`VSI_BALL` and `VSI_TAPE` flags), `heading_display`, `wind_display`, readouts
for the altimeter setting, pressure and density altitude, OAT, time, autopilot
status and aircraft ID, trim controls and a dimmer. Most parts are switched by
an `enabled:` flag. Synthetic vision is off in this include; with it off, the
attitude display shows the plain sky/ground attitude.

Every stock screen except Data Status and About carries a CAS marker
(`cas_marker`), near the top on most. It draws nothing until there is an
alert; see [System & Containers](Widgets-System#cas_marker). No stock screen
carries the full CAS window. The stock screens expect fix-gateway's crew
alerting keys: without them, the marker shows a flashing amber `CAUTION`
(`CAS FAIL`) 5 seconds after start.

## The screens

### PFD

The attitude bundle, a column of four engine arcs on the right (RPM, oil,
coolant, volts), the side button bar, and a lower-right panel that alternates
every 3 seconds between a fuel bar strip and an MGL V16 radio display. A `DATA`
flag sits at the top left.

![The stock PFD with sample data: attitude with airspeed and altitude tapes and HSI, the engine arc column, and the fuel strip](../images/screen_pfd.png)

### AI-only PFD

The attitude bundle across the full width, keeping only the `DATA` flag and the
CAS marker. Set
`defaultScreen: PFD_AI_ONLY` to boot it.

![The stock AI-only PFD with sample data](../images/screen_pfd_ai_only.png)

### EMS

The attitude bundle, narrower, with two arc columns and the engine strips along
the bottom: EGT and CHT bars, a fuel strip, a power group, and the EGT mode
buttons ([Engine Monitoring](Engine-Monitoring#leaning-egt-modes)).

![The stock EMS with sample data and four cylinders, one EGT and one CHT bar each. The attitude bundle at the top left is not drawn in this offscreen render](../images/legacy/screen_ems.png)

### EMS2

A full engine page with no attitude: RPM and manifold-pressure arcs, oil bars,
and rows of power, EGT, CHT and fuel bars, with the EGT mode buttons.
Under the bars, a fuel computer strip shows fuel used, remaining and endurance,
with the FUEL LOAD control ([Engine Monitoring](Engine-Monitoring#fuel-computer)).

![The stock EMS2 with sample data](../images/screen_ems2.png)

### Radio

The attitude bundle and the arc columns, with the combined MGL V16 radio panel
(active and standby frequencies, volumes and a frequency list). A second radio
entry is present but `disabled: true`, as an example.

The standby frequency tunes the radio live: touch it, or push the knob on it,
then the outer ring steps 1 MHz and the inner knob one 25 kHz channel (8.33
kHz with the `8khz` style). The knob writes `COMSTDFREQSET1` and the display
shows what the radio reports in `COMSTDFREQ1`; a push asks the radio to swap
(`COMCMD1`). It keeps the knob until you touch elsewhere or change screens.

Under the standby frequency, in `screens/radio.yaml` only (not its portrait or
left-buttons layouts), is an ADF head (`includes/radio/adf1.yaml`): a
mode key on the left and the frequency in kHz on the right. The key shows the
receiver's mode (`ADF1MODE`: `OFF`, `ANT`, `ADF` or `BFO`) and a press asks
for the next of ANT, ADF and BFO, or ADF from OFF (`buttons/adf1-mode.yaml`,
`TSBTN{id}18`). The frequency (`ADF1FREQ`) is set digit by digit, as on the COM
displays, from 190.0 to 1799.5 kHz in 0.5 kHz steps. With the `radio_confirm`
style on, a full entry waits for a confirming push, as on the COM displays;
the `8khz` style does not reach it (its preference is `TEXT7`). The map's
**TUNE ADF** writes the same key.

![The stock Radio screen with sample data, with the ADF head under the standby frequency. The attitude bundle at the top left is not drawn in this offscreen render](../images/legacy/screen_radio.png)

### Flight Plan

The moving map with the nav status line under it, and the flight plan page on
the right half. See [Moving Map](Moving-Map) and [Flight Plan](Flight-Plan).

### Android

The `weston` instrument showing an Android app under waydroid, with an engine
arc column, the side buttons and the fuel/radio panel. Not loaded by default.
See [System & Containers](Widgets-System#weston).

## Moving between the stock screens

Most stock screens carry a side button bar (`BUTTON_GROUP1`; `BUTTON_GROUP2`
for a horizontal bar). It shows while the `BUTTONS` flag is on, as shipped; with it off, the arc column moves into its place. Each button switches
between the PFD and one other screen: on the EMS screen the EMS button reads
`PFD` and goes back.

| Button file | Goes to | FIX key |
|---|---|---|
| `screen-ems-pfd.yaml` | EMS | `TSBTN{id}12` |
| `screen-ems2-pfd.yaml` | EMS2 | `TSBTN{id}20` |
| `screen-radio-pfd.yaml` | Radio | `TSBTN{id}14` |
| `screen-android-pfd.yaml` | Android | `TSBTN{id}19` |
| `screen-map-pfd.yaml` | the map screen | `TSBTN{id}13` |
| `units.yaml` | toggles units; reads **Show Menu** while the buttons are hidden | `TSBTN{id}15` |

The EMS and EMS2 buttons turn red while a CHT or EGT is annunciating. A second
bar, `screen_changing_PFD-EMS-MAP-RADIO-AP-Units.yaml`, offers PFD, EMS, Map,
Radio, Autopilot and Units instead. With a keyboard, `S`, `A` and `P` step
through the screens.

## Layout variants

Most stock screens ship in two more layouts with the same screen name. Select
one by pointing its `SCREEN_*` include at the file in `preferences.yaml.custom`:

- `*-portrait.yaml`: for tall displays (`pfd-portrait.yaml` and so on).
- `*-left-buttons.yaml`: the button bar and columns on the left.

```yaml
includes:
  SCREEN_PFD: screens/pfd-left-buttons.yaml
```

## The legacy Virtual VFR view (removed)

`virtual_vfr` used to draw, with synthetic vision off, airports and runways from
the FAA's CIFP data over the plain sky-and-ground attitude, with data paths from
`screens/virtualvfr_db.yaml`. That view has been removed: synthetic vision
replaces it and needs no CIFP data. The `virtual_vfr` type still works, and
`screens/virtualvfr_db.yaml` stays as an empty file so a screen that still
includes it loads. See [Attitude and Synthetic Vision](Attitude-and-Synthetic-Vision).

## The six-pack

pyEFIS no longer ships a six-pack screen. A configuration that still maps
`SCREEN_SIXPACK` to the removed file fails to load with an error. Build one in
the configurator, or from the example on
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#example-a-classic-six-pack-screen).
