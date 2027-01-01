# Customizing Beyond the Configurator

Start in the configurator: it lays out screens, sets every instrument option and
holds the aircraft's numbers ([Designing Your Panel](Designing-Your-Panel)).
This page is for what sits underneath: the YAML files on the device, how they
load, and how to change what the configurator does not reach. Every
instrument's options are in the [Instrument Reference](Widget-Reference).

## The files on the device

pyEFIS reads its configuration from `~/makerplane/pyefis/config/`. On every
start it copies the shipped configuration there:

- A file you have not edited is replaced with the new shipped version.
- A file you have edited is kept, and the new shipped version is written beside
  it as `<file>.dist`, for you to compare.
- `databindings/stock.yaml` is the exception: it is always replaced, so new
  stock bindings always arrive. An edited copy is kept as `stock.yaml.bak`.
  A panel from the configurator adds its own bindings, loaded after stock.
  Your own bindings and overrides go in `databindings/default.yaml`, which
  loads last. An edited `databindings/default.yaml` is rewritten once, to
  drop the copies of stock bindings it still holds; the old file is kept as
  `default.yaml.bak`. See
  [Stock bindings, the panel's and your own](Widgets-Text-and-Interactive#stock-bindings-the-panels-and-your-own-three-files).

Run with `--config-file <path>` to use another file instead; nothing is copied
then, and `preferences.yaml` must sit beside it.

**Log rate limit.** One log line repeated from the same place (same logger,
level, file and line) more than `per interval` times in `interval` seconds is
dropped. After the interval ends, the next log line brings one summary
with it, `suppressed <n> repeats (over <per interval> in <interval> s) of:
<message>`.
The settings sit in the top `default.yaml`:

```yaml
log rate limit:
  per interval: 10
  interval: 1.0
```

These are also the values used when the block is missing. `per interval: 0`
turns the limit off.

| Path | What it holds |
|---|---|
| `default.yaml` | The top of the configuration. Each section is a pointer into the `includes:` map of the preferences. |
| `preferences.yaml` | The shipped preferences: styles, gauge slots, feature flags, includes. |
| `preferences.yaml.custom` | Your changes to the preferences. |
| `main/default.yaml` | Display-wide settings: the FIX-Gateway address (`FixServer`, `FixPort`), the [link watchdog](#the-data) (`FixLinkTimeout`, `FixLinkPingKey`), [value coalescing](#the-data) (`FixCoalesce`), the [freeze monitor](#the-freeze-monitor) (`FrameMonitor`, `FrameMonitorStateFile`), the [alert tones](#alert-tones) (`AuralEnabled`, `AuralDevice`, `AuralVolume`), `nodeID`, `screenFullSize`, `screenColor`, `defaultScreen` and [`displays`](#two-displays-from-one-box). |
| `screens/` | One file per screen, plus `default_list.yaml`, the list of screens to load. |
| `includes/` | Reusable groups of instruments. |
| `buttons/` | Button definitions. |
| `lists/` | Listbox lists. |
| `hmi/`, `keybindings/`, `databindings/`, `outputs/`, `logging/` | Knob inputs, keyboard keys, data bindings, outputs and logging. |
| `instruments/` | Instrument description files (`*.yaml`) for your own `user.*` instrument types; see [Described instruments](#described-instruments). |

## What the configurator owns

`pyefis-data config-pull` installs the panel you designed. It writes only these
files, and replaces them on every pull:

| File | What config-pull puts there |
|---|---|
| `screens/managed.yaml` | A one-screen panel, named after the device's `defaultScreen`. |
| `screens/managed_<name>.yaml`, `screens/managed_list.yaml` | A panel with several screens, and the list of them. |
| `buttons/managed-next*.yaml` | The **SCREEN >** button added to each screen of a multi-screen panel. |
| `databindings/managed.yaml` | The panel's own data bindings, such as the map page's keys its maps follow. See [Stock bindings, the panel's and your own](Widgets-Text-and-Interactive#stock-bindings-the-panels-and-your-own-three-files). |
| `preferences.yaml.custom` | The `includes:` entries that point at the managed screens (`SCREEN_<name>`, and `SCREENS_CONFIG` for several screens) and at the panel's bindings (`DATABINDING_MANAGED`), and the units from the aircraft parameters. It leaves every other key in the file alone. |
| `instruments/managed_<type>.yaml` | The description file of each described instrument the panel uses; a `managed_*.yaml` the panel no longer uses is removed. See [Described Instruments](Described-Instruments). |
| `.panel_prefs.yaml` | Which unit settings config-pull wrote, so it removes only its own. |
| `.panel_backup/` | The previous panel, restored if a new one stops pyEFIS starting. |

The shipped files are never modified. So:

- **Edit the managed screen files only to try something.** The next pull
  replaces them; make lasting changes in the configurator.
- **Your own keys in `preferences.yaml.custom` are safe.** Styles, gauge
  slots, flags and your own includes survive a pull.
- **A one-screen panel keeps the stock screens loaded.** It replaces only the
  default screen. A multi-screen panel replaces the whole screen list.

See [Setting Up a Device](Setting-Up-a-Device#5-pull-your-panel).

## How the configuration loads

1. `preferences.yaml` is read, and `preferences.yaml.custom` is merged over it.
   Nested sections merge key by key; a value or a list in `.custom` replaces
   the shipped one outright.
2. `default.yaml` is read. Its sections are includes: `main: include:
   MAIN_CONFIG`, `screens: include: SCREENS_CONFIG`, and so on.
3. An `include:` is looked up in three places, in order: relative to the file
   that names it, relative to the configuration directory, and as a name in the
   preferences' `includes:` map.

The shipped `includes:` map names every screen (`SCREEN_PFD: screens/pfd.yaml`)
and the screen list (`SCREENS_CONFIG: screens/default_list.yaml`). Point one at
another file in `preferences.yaml.custom`, and every place that uses the name
follows. That is how config-pull swaps in your panel.

**To add a screen of your own:** write `screens/myscreen.yaml`; copy
`screens/default_list.yaml` to a list of your own and add `SCREEN_MYSCREEN` to
it; then, under `includes:` in `preferences.yaml.custom`, add
`SCREEN_MYSCREEN: screens/myscreen.yaml` and point `SCREENS_CONFIG` at your
list. A configurator panel with several screens sets `SCREENS_CONFIG` to its own
list on every pull, so on such a device build the screen in the configurator
instead.

## Screen files

A screen file holds one or more screens by name:

```yaml
MYSCREEN:
  module: pyefis.screens.screenbuilder
  title: My Screen
  include:
    - HMI_ENCODER_BUTTONS          # the knob's FIX keys
  layout:
    rows: 110
    columns: 200
  instruments:
    - type: airspeed_tape
      row: 6
      column: 15
      span: {rows: 60, columns: 12}
```

### The grid

`layout:` divides the screen into `rows` by `columns` cells. Instruments are
placed in cells, not pixels, so a layout scales to any display. The shipped
screens, and the configurator, use 200 columns by 110 rows; the About and Data
Status screens use 100 by 100.

| `layout:` key | What it does |
|---|---|
| `rows`, `columns` | The grid. |
| `draw_grid: true` | Draws the grid over the screen while you lay it out. |
| `margin: {top, bottom, left, right}` | Keeps a band free, in percent. Left and right are a percent of the screen's **height**. Each must be above 0 and below 100. |

![Grid overlay](../images/draw_grid.png)

### Placing an instrument

| Key | What it does |
|---|---|
| `type` | The instrument type. |
| `row`, `column` | The top-left cell, from 0. Fractions are allowed (`column: 130.5`). |
| `span: {rows, columns}` | How many cells it covers; one cell if left out. Instruments that keep an aspect ratio, such as the HSI and the dials, are drawn as large as fits, centred; `ratio:` overrides the ratio. Others fill the span. |
| `move: {shrink, justify}` | Shrinks it by a percent (0 to below 99) inside its span, then pushes it to `top`, `bottom`, `left` or `right`. `justify` works only with `shrink`. |
| `options:` | The instrument's options; see the [Instrument Reference](Widget-Reference). |
| `disabled:` | Leaves it out; see [Feature flags](#feature-flags-enabled). |
| `preferences:` | A gauge slot name (`ARC1`, `BAR15`) whose settings apply; see [Gauge slots](#gauge-slots-gauges). |

Instruments draw in list order, so a later one paints over an earlier one: put
the attitude display first and the tapes and HSI after it.

![Span](../images/span.png) ![Shrink and justify](../images/shrink.png)

### Screen-level keys

| Key | What it does |
|---|---|
| `encoder`, `encoder_button` | The knob's turn and push FIX keys. Both must be set for the knob to work. |
| `encoder_outer` | The outer ring's FIX key, if there is one. |
| `encoder_timeout` | How long a selection lasts with no input, in ms (10000). |
| `alat_multiplier`, `alat_filter_depth` | The turn coordinator's ball gain and smoothing. |
| `dbpath`, `indexpath`, `metadata`, `refresh_period` | Ignored. They carried the data paths of the removed legacy Virtual VFR overlay; `screens/virtualvfr_db.yaml` is now an empty stub kept so an older include still loads. |
| `update_period` | The VSI tape's redraw period, in seconds (0.1). |
| `display`, `also` | Which display the screen shows on, and the other displays it may also show on. See [Two displays from one box](#two-displays-from-one-box). |

The shipped screens take the knob keys from the `HMI_ENCODER_BUTTONS` include
(`ENC3` turn, `BTN3` push, `ENC4` outer ring, 10000 ms).

### `nodeID` and `{id}`

`main/default.yaml` sets `nodeID` (1 by default), one number per display. In
instrument entries and includes, `{id}` is replaced with it. Buttons use this so
each display's touchscreen keys differ: `TSBTN{id}12` is `TSBTN112` on display
1 and `TSBTN212` on display 2.

A box driving two displays itself (see the next section) is one node: both of
its windows share its `nodeID`.

## Two displays from one box

One pyEFIS can drive a monitor on each output of its computer, a window per
output. Add a `displays:` list to `main/default.yaml`, and give each screen the
display it shows on:

```yaml
main:
  screenFullSize: True
  displays:
    - name: LEFT
      output: HDMI-A-1      # the DRM connector name
      defaultScreen: PFD
      inches: 10.1          # optional, the panel's diagonal
    - name: RIGHT
      output: HDMI-A-2
      defaultScreen: MAP
```

```yaml
screens:
  PFD: {display: LEFT, ...}
  MAP: {display: RIGHT, ...}
  EMS: {display: RIGHT, also: [LEFT], ...}
```

- **`output`** is the connector's DRM name, as in `/sys/class/drm` (`HDMI-A-1`,
  `DP-1`). The same connector is `HDMI-1` under X11 and `HDMI1` under eglfs;
  pyEFIS matches all three. With no `output`, a display takes the output at its
  place in the list.
- **Size comes from the output.** Each window fills its own output, and its
  screens take that size. `screenWidth` and `screenHeight` are not used. With
  `screenFullSize: False`, a display's `width` and `height` size its window.
- **`display:`** is a screen's home. A screen with none goes to the first
  display, so a one-display config needs no edit. The data status and About
  screens are always on the first display.
- **`also:`** lists other displays the screen may show on. It is built again
  for each, because a widget can sit in one window only. A screen with
  synthetic vision is refused here (the log says so), since each copy would
  hold its own terrain.
- **Showing a screen by name** shows it on its home display. The next and
  previous screen keys and the system menu work on the first display.
- **The knob** reaches the showing screen on every display whose screen names
  its `encoder` keys. To keep a knob to one display, give the other display's
  screens other encoder keys, or none.
- **eglfs drives one output only** for pyEFIS. With more than one display
  under eglfs, only the first is built, every screen goes to it, and the log
  says why. Run under labwc (Wayland) or X11 for two displays.
- **A display whose output is not connected** is not built either; its screens
  go to the first display, with an error in the log naming the outputs found.
  The first display itself is always built: with its output not found, it
  takes the primary output and the log warns.
- **Both windows share one GUI thread,** so they share its frame budget: a
  second window slows the first. See `docs/perf/dsp3j/` for measured rates.

With no `displays:` list, pyEFIS builds one window on the primary output, as
before.

## Includes

An include is a file whose top level is `instruments:`, built like a screen's
list. Use it as a type:

```yaml
- type: include,RADIO_COMBINED         # a name from the includes: map
  row: 70
  column: 156
  span: {rows: 40, columns: 45}
  replace:
    radio_id: 1
```

- The name is looked up as a path relative to the configuration directory, then
  in the `includes:` map. An unknown name stops the screen loading.
- The include is drawn as if it starts at 0,0; its `row` and `column` move the
  whole group, and its `span` scales it.
- `replace:` fills `{name}` placeholders inside it: `COMACTFREQ{radio_id}`
  becomes `COMACTFREQ1`. Replacements carry into nested includes and into
  listbox list files.
- Includes can nest, through further `type: include,...` entries; not
  recursively.

## Ganged instruments

A `ganged_` prefix repeats a type across groups. The stock screens build their
cylinder rows this way.

```yaml
- type: ganged_vertical_bar_gauge
  gang_type: horizontal               # required: horizontal or vertical
  row: 8
  column: 1
  span: {rows: 5, columns: 27}
  groups:
    - name: Power
      instruments:
        - {options: {name: Volt, dbkey: VOLT, show_units: false}}
        - {options: {name: Amp, dbkey: CURRNT, show_units: false}}
    - name: EGT
      gap: 10                         # space between this group's instruments
      common_options:
        egt_mode_switching: true
        normalize_range: 400
      instruments:
        - {options: {name: "1", dbkey: EGT11}}
        - {options: {name: "2", dbkey: EGT12}}
```

- `gang_type` is required; without it the screen does not load.
- `common_options` apply to every instrument in a group; an instrument's own
  `options` override them.
- `gap` spaces the instruments **within** a group, as a percent of one
  instrument's cell. The space **between** groups is fixed.
- The group `name` is a label for you; pyEFIS does not use it.
- A child hidden with `options: {disabled: ...}` keeps its slot, except in a
  `cylinders:` group past its `cap`, where it simply drops out of the
  hottest-cylinder choice.

A group can carry a `cylinders:` block instead of an `instruments:` list. pyEFIS
then builds one bar per cylinder the FIX database defines, counting
`CHT11`, `CHT12`, ... until one is missing (up to 28). The stock
`includes/bars/vertical/cylinders_CHT.yaml` and `cylinders_EGT.yaml` are built
this way:

```yaml
groups:
  - name: CHT
    cylinders:
      dbkey: CHT1{c}                    # {c} is the cylinder number
      preferences: [BAR15, BAR16, BAR17, BAR18]   # cylinder n uses the n-th
      template: BAR15                   # past the list: this, with its own key
      disabled: CYLINDER_{c}            # used only where the flag exists
      cap: 6
      summary: {dbkey: CHTMAX1, name: MAX}
```

| Key | Means |
|---|---|
| `dbkey` | The key for cylinder `{c}`; also how the count is found. |
| `preferences` | Gauge slots for cylinders 1, 2, ... in order. |
| `template` | The slot a cylinder past the list uses, with its own `dbkey` and a `name` of `{c}`. |
| `name` | Name of a cylinder past the list (default `{c}`). |
| `disabled` | A feature flag per cylinder; ignored for a cylinder whose flag is not in `enabled:`. |
| `cap` | At most this many bars (default 6). Past it the row shows the `cap` hottest cylinders, in cylinder order. |
| `summary` | Options for one more bar after them, shown only past `cap`. |
| `hysteresis` | How much hotter, in the key's units, a hidden cylinder must be to take a shown one's place (default 5). |

A cylinder whose key is failed, bad or old counts as hotter than any good
one, so a lost probe stays in view. If the database defines none of the keys,
one bar is built per `preferences` entry.

## Described instruments

You can add an instrument type of your own without code: a description file
that says what to draw, and from which FIX keys. pyEFIS draws it. Upload the
file in the configurator and it reaches the device with your panel; or copy
it into `instruments/` in the configuration directory by hand, with a name
that does not start with `managed_`. pyEFIS reads every `*.yaml` there once
at start-up, and a screen places the type like any other:

```yaml
- type: user.fuel_bar
  row: 10
  column: 0
  span: {rows: 4, columns: 20}
  options:
    dbkey: FUELQ2          # an option the description declares
```

The format, its safety rules, a worked example, the upload and what a refused
file looks like on the glass are on [Described Instruments](Described-Instruments).

## Preferences

`preferences.yaml` ships the defaults; put your changes in
`preferences.yaml.custom`. Its sections:

### Styles: `style` and `styles`

`style:` turns named styles on and off. It is a map of name to `true`/`false`,
not a list, and every style set to `true` applies together:

```yaml
style:
  basic: true
  segmented: true
  dseg: false
```

The shipped styles are `basic`, `segmented` (LED-like segmented gauges),
`dseg` (a segmented digital font), `ghost` (faint unlit segments, with `dseg`),
`8khz` (8.33 kHz radio channel spacing: digit entry shows 8.33 kHz channels,
the stock COM standby knob steps the ICAO 8.33 kHz channel names, and a
`com_radio` with `channel_spacing: auto` follows it) and `radio_confirm`
(confirm a radio frequency after typing it). The stock ADF head's frequency
uses its own preference entry, `TEXT7`, so `radio_confirm` applies to it but
`8khz` does not.

`styles:` says what each style changes, per gauge family:

```yaml
styles:
  ARC:
    segmented:
      segments: 28
  BAR:
    segmented:
      segments: 28
```

The family is an instrument's `preferences:` slot name with the digits removed:
`BAR15` is in `BAR`. The shipped families are `ARC`, `BAR` and `TEXT`. The
settings are ordinary instrument options.

### Gauge slots: `gauges`

The stock screens place gauges by slot (`preferences: ARC1`) rather than by
key, so you re-purpose one in one place:

```yaml
gauges:
  ARC1:
    name: MAX EGT
    dbkey: EGTMAX1
    temperature: true
  BAR32:
    styles:
      segmented:
        segments: 22      # this slot only
```

**Which setting wins**, lowest first: the screen file's own options, then the
style's family settings, then the slot's settings, then the slot's own style
settings. So a slot's settings override the screen file.

An edited `preferences.yaml` is kept on upgrade, so it lacks any slot added
since you edited it. When an instrument names a slot your file does not have,
pyEFIS uses the shipped slot from this version and logs a warning naming it.
To change that slot, copy it from `preferences.yaml.dist` into your file.
Deleting a slot from your file does not remove it; to clear a shipped slot,
leave it in your file with no settings (`TEXT7:`).

### Feature flags: `enabled`

Flags that turn parts of the stock screens on and off: `CYLINDER_1` to
`CYLINDER_4`, `TRIM_CONTROLS` and `PITCH_TRIM` / `YAW_TRIM` / `ROLL_TRIM`,
`WIND_DISPLAY`, `VSI_BALL`, `VSI_TAPE`, `FUEL_COMPUTER`, and `AUTO_START`
(needed for pyEFIS to stay running when started by systemd).

`FUEL_COMPUTER` is for an installation with an external fuel computer, such as
a Shadin FC-10, whose remaining fix-gateway publishes as `FUELREMX`. Set it
`true` and the stock fuel bars shorten to make room for an `FC REM:` readout of
that key below them. It ships `false`.

An instrument refers to a flag with `disabled:`:

| Where | Effect | `not FLAG` |
|---|---|---|
| `disabled: FLAG` beside `type:` | Not built at all when the flag is false. `true` always leaves it out. | yes |
| `options: {disabled: FLAG}` in a ganged group | Built, then hidden; its slot is kept. | yes |
| `options: {disabled: FLAG}` on any other instrument | Built, then hidden. | yes |

A flag that is not in `enabled:` reads as `false`, so an older
`preferences.yaml` does not stop a newer screen loading.

```yaml
enabled:
  CYLINDER_3: false
  CYLINDER_4: false      # hide cylinders 3 and 4
```

The stock engine screens draw one CHT and one EGT bar per cylinder that
fix-gateway defines (the `c` variable in its `database/variables.yaml`,
shipped as 6). Past six cylinders each row shows its six hottest cylinders, in
cylinder order, plus one more bar: `MAX` (`CHTMAX1`) on the CHT row and `SPAN`
(`EGTSPAN1`) on the EGT row. So for a two-cylinder engine set `c: 2` there; the `CYLINDER_n`
flags only hide one of cylinders 1 to 4.

### Units: `units`

The unit each unit group starts in:

```yaml
units:
  Pressure: hPa
```

The groups are `Temperature` (°F, °C), `Pressure` (inHg, hPa) and `Altitude`
(Ft, M); each starts in the first unless this names the other. Names match in
any case; an unknown one is logged and ignored. config-pull writes
`units.Pressure` from the aircraft's altimeter-setting units. The **Units**
button and the `set instrument units` action switch at runtime.

### Nearest list: `nearest`

The aircraft's minimum runway length, in feet:

```yaml
nearest:
  min_runway_ft: 2500
```

The Direct-To page's nearest-airport list draws an airport whose longest
runway is shorter in grey. It is never hidden: it stays in the list with its
runway length and can still be selected. An airport with no runway length on
file is not dimmed. Unset, or a value that is not a positive number (logged),
dims nothing. config-pull writes it from the aircraft profile's minimum runway.

### Aircraft category: `aircraft`

```yaml
aircraft:
  category: fixed_wing    # or rotorcraft
```

A `fixed_wing` aircraft's Direct-To nearest-airport list leaves heliports off.
The list goes by the airports pack's facility type, not by pad length, so a
pack built before the pack carried that type lists every heliport as before.
Unset, `rotorcraft`, or an unknown value (logged) leaves nothing off.
config-pull writes it from the aircraft profile's category.

### Includes: `includes`

The map of names to files, described [above](#how-the-configuration-loads).

## Colours

A colour option takes a Qt colour name (`green`, `darkRed`), `#rrggbb`,
`#aarrggbb` for transparency, or a **token**:

| Token | Used for |
|---|---|
| `surface.base`, `surface.raised` | The panel ground; readout boxes, plates, buttons. |
| `ink.primary`, `ink.secondary`, `ink.muted` | Data values; labels and prefixes; inactive text. |
| `line.border`, `line.major`, `line.minor`, `line.fine` | Frames; tick weights. |
| `accent` | Interactive, selected, focused. |
| `state.valid`, `state.caution`, `state.warning` | Received or complete; attention; exceeded or failed. |
| `nav.course`, `nav.reference`, `nav.ownship` | Active course and track; bugs and selected values; own-ship symbol. |
| `map.road`, `map.water`, `map.terrain` | Map layers. |

`line.major`, `line.minor`, `line.fine` and `map.terrain` have
no value yet; an option naming one is dropped with a warning and the instrument
keeps its default.

A style can give tokens values in a `colors` block:

```yaml
styles:
  colors:
    basic:
      surface.base: "#000000"
      ink.primary: "#f0f0f0"
```

Tokens are resolved after everything else, so a screen, slot or style setting
can itself be a token. A colour option that nothing sets takes its token's
value from the active styles. `nav.*` and `state.*` mean the same in every
style, so a `colors` block cannot change them. With no `colors` block, every
instrument keeps its own default.

## Fonts

`font_family` and `font_percent` come from the instrument's options, after the
styles and slots have been applied. The configurator offers DejaVu Sans
Condensed (the default), DejaVu Sans, DejaVu Sans Mono, B612, Inter, Roboto and
Open Sans. pyEFIS bundles no fonts; the DejaVu family is on every Raspberry Pi
OS, and the others must be installed on the device. The `dseg` style uses
`DSEG14 Classic`.

Text instruments and gauges also take:

| Option | What it does |
|---|---|
| `font_mask` | A sizing template. The text is sized so this string fits: `"000"` makes room for three digits, so the text never jumps as digits change. |
| `font_ghost_mask` | A dim string drawn behind the text, like unlit LCD segments: `"88.88"` behind `font_mask: "00.00"`. |
| `font_ghost_alpha` | The ghost's opacity, 0 to 255 (50). |
| `units_font_mask`, `name_font_mask`, and their `_ghost_mask` forms | The same for a gauge's units and name. |

![Numeric display with a segmented font and ghosting](../images/numeric_display_segmented_ghosting.png)

## The data

pyEFIS draws what fix-gateway publishes. Every value is a **FIX key** with a
value, a range (min and max), units, quality flags and **aux** values.

- **Aux values** carry each key's limits: a gauge reads `lowAlarm`, `lowWarn`,
  `highWarn` and `highAlarm`; the airspeed key `IAS` carries `Vs`, `Vs0`,
  `Vfe`, `Vno` and `Vne`. To move a redline, change the aux value in
  fix-gateway, or enter it under the configurator's
  [aircraft parameters](Designing-Your-Panel#aircraft-parameters).
- **Quality flags:**

| Flag | Means | Shown as |
|---|---|---|
| old | Not updated within its time limit. | Removed as if failed on the tapes, the attitude, airspeed, heading, VSI and turn instruments and the gauges (red X or `XXX`); other readouts dim it. |
| bad | Present but untrusted. | Dimmed; tape readouts go blank inside an amber frame; a gauge's readout turns amber. |
| fail | The source has failed. | The value is treated as 0; `X`s fill the readout (`xxx` with no mask). |
| annunciate | Attention requested. | Red text. |

Each instrument's page says how it shows them. The keys pyEFIS reads and writes
are on [FIX Database Keys](FIX-Database-Keys).

**Link watchdog.** pyEFIS asks fix-gateway for one input key every 0.5 s (every
half `FixLinkTimeout` when that is under 1 s). If nothing comes back for
`FixLinkTimeout` seconds (2.0), it marks every value failed; when the gateway
answers again, it re-reads every key. Both settings go in `main/default.yaml`:

| Key | Default | What it does |
|---|---|---|
| `FixLinkTimeout` | `2.0` | Seconds of silence before every value is marked failed. `0` turns the watchdog off. |
| `FixLinkPingKey` | the first of `PITCH`, `ROLL`, `ALT`, `IAS` in the database | The key it asks for. Pick an input key pyEFIS never writes. |

If the ping key is not in the database, the watchdog does not run and pyEFIS
logs an error.

Whenever the watchdog is not running (`FixLinkTimeout` set to `0` or below, no
ping key in the database, or a failure to start), pyEFIS shows an amber
**LINK MON OFF** box at the top centre of every screen. It stays until pyEFIS
restarts with the watchdog running. Touches pass through it.

**Values once per frame.** A fast source can send the same key many times
between two frames. pyEFIS hands each instrument only the latest number, once
per display frame (30 a second), instead of every message. Flags, button
presses and text messages are never held. `FixCoalesce: false` in
`main/default.yaml` turns this off, so every message reaches the instruments as
it arrives.

### The freeze monitor

A screen that stops repainting still shows the last values, which look good.
The freeze monitor catches that. Once armed, if pyEFIS draws no frame for
3 seconds, a small helper process kills pyEFIS so that systemd restarts it.
Only pyEFIS is killed.

- It arms after the first frame is painted and then 30 seconds of frames with
  no 3-second gap. A stall during those 30 seconds starts the count again.
- After two freeze kills in one boot, the next start comes up disarmed. It
  stays off until a power cycle or until you re-arm it from the
  [system menu](The-Panel-at-a-Glance#the-system-menu).
- Whenever it is off, every screen shows an amber **FREEZE MONITOR OFF** box
  under the **LINK MON OFF** position. The box also shows while it waits to
  arm again after a freeze restart or a re-arm. Touches pass through it.
- The system menu's **Disarm Freeze Monitor** turns it off at any time, and
  **Arm Freeze Monitor** turns it back on.

Both settings go in `main/default.yaml`:

| Key | Default | What it does |
|---|---|---|
| `FrameMonitor` | `auto` | `auto` arms only when pyEFIS runs under systemd (the `INVOCATION_ID` environment variable is set). `true` arms without that check. `false`, `off` or `no` turns it off. |
| `FrameMonitorStateFile` | `$XDG_STATE_HOME/pyefis/frame_monitor.json`, else `~/.local/state/pyefis/frame_monitor.json` | Where it records the kills of this boot. The longest stalls go in `frame_monitor_stats.json` in the same folder. If the file cannot be written, the monitor stays off. |

With `auto`, a desktop run that is not under systemd has nothing to restart it,
so the monitor stays off and shows **FREEZE MONITOR OFF** all the time.

### Alert tones

pyEFIS plays the crew alert tones on the computer's own audio output: the
headphone jack, HDMI audio, or a USB audio adapter. Feed it into the intercom
or a speaker. There are three alert tones and a power-up chime:

- **Autopilot disconnect**: three falling sweeps, repeating until the
  disconnect is acknowledged (a tap on the autopilot mode strip).
- **Warning**: three quick beeps, repeating until acknowledged.
- **Caution**: a two-note chime every 5 seconds until acknowledged.
- **Power-up chime**: three rising notes, once each time pyEFIS starts. It
  plays on the same output at the same level as the alerts, so it is the
  check that the alerts will be heard. **Listen for the chime at power-up; no
  chime means no alert tones.** It rises where every alert holds or falls, and
  any alert cuts it off (it then plays once the alert is acknowledged).

Advisories have no tone. One tone plays at a time: a warning cuts a caution
off, and a caution waits for every warning to be acknowledged. The disconnect
tone counts as a warning: with both active, the disconnect and warning tones
take turns, the disconnect first. Acknowledging
on any display silences every display, because the tones follow the alert
state fix-gateway publishes (`CASTOP`, `APDISC`). The display's own alerts,
`GATEWAY LINK LOST` and `CAS FAIL`, sound from the display itself.

The tones are not a replacement for the CAS window and marker: with no audio
device, or the device unplugged, pyEFIS logs it and the visual alerts work as
before. It keeps trying the device every 5 seconds. A muted mixer, a pulled
audio cable or an intercom input turned down is not detected by pyEFIS: the
power-up chime is how you find out, so listen for it with your headset on at
every start. A fault after power-up is not detected. A chime heard later in
flight means the audio device has just come back after a fault.

**Check the level when you install it.** The chime normally plays before
engine start, so the daily check proves the audio is connected, not that it is
loud enough over the engine. At installation, and after any change to the
audio wiring or the intercom: run the engine, put your headset on, set the
intercom to its flight setting, restart the display (or pyEFIS), and confirm
the chime is clearly heard over the engine.

**At power-up**, the intercom (or audio panel) and your headset must be
powered and on when the display starts. If the intercom is on the avionics
master and comes on after the display, or you missed the chime, restart the
display to hear it again. If you heard no chime with the intercom on, check
the mixer, the cable and the intercom input before you rely on alert tones.

| Key | Default | What it does |
|---|---|---|
| `AuralEnabled` | `true` | `false` turns the tones, and the power-up chime, off on this display |
| `AuralDevice` | `default` | The ALSA device to play on. `default` follows PipeWire or PulseAudio when they run. `aplay -L` lists the others |
| `AuralVolume` | `0.8` | Tone level, `0.0` to `1.0`, before the system mixer |

The user that runs pyEFIS must be allowed to open the sound device: on a
kiosk install without a desktop session, add it to the `audio` group
(`sudo usermod -aG audio <user>`, then restart pyEFIS). The system mixer must
also be unmuted (`alsamixer`, or `amixer sset Master unmute`). The log line
`aural: playing on ALSA device 'default'` confirms the device opened;
`aural: cannot open ALSA device ...` says why it did not.

### Gauge colours

The four gauges share two palettes, one for good data and one for old, bad or
failed data, and every colour can be set:

| Part | Good | Old, bad or failed | Options |
|---|---|---|---|
| Background | black | black | `bg_good_color`, `bg_bad_color` |
| Normal band | green | dark grey | `safe_good_color`, `safe_bad_color` |
| Warning band | yellow | dark yellow | `warn_good_color`, `warn_bad_color` |
| Alarm band | red | dark red | `alarm_good_color`, `alarm_bad_color` |
| Text | white | grey | `text_good_color`, `text_bad_color` |
| Indicator | white | grey | `pen_good_color`, `pen_bad_color` |
| Highlight | magenta | dark magenta | `highlight_good_color`, `highlight_bad_color` |
| Annunciating text | red | | `text_annunciate_color` |

The readout turns to the warning colour past a warning limit, and the alarm
colour past an alarm limit. A bad value's readout is amber instead, never a
limit colour; an old or failed one reads `xxx` with the indicator at zero.

## The knob

With `encoder` and `encoder_button` set on a screen, a rotary encoder drives
it. Instruments that can be selected, in the order of their `encoder_order`:
gauges, `numeric_display`, `button`, `listbox`, `checklist`, `flight_plan`,
the altitude tape's two boxes, the airspeed tape (while its IAS box is
shown), the attitude displays' bank bug (when `BANKBUG` exists), and
`autopilot_panel`.

- Turning moves an orange highlight between them.
- Pushing selects one. Turning then changes its value or scrolls its list.
- Pushing again keeps the value. Letting the knob time out puts it back.

The stock screens number `encoder_order` in blocks by include: 1000xx for the
side buttons, 2000xx for attitude, trim and dimmer, 4000xx for the radio and
6000xx for the engine screens.

Gauge editing options:

| Option | What it does |
|---|---|
| `encoder_set_key` | Edit a different key from the one shown. |
| `encoder_multiplier` | Step per click (1). |
| `encoder_coarse_multiplier` | Outer-ring step, as a multiple (10). |
| `encoder_set_real_time` | Write each step at once (still put back on timeout). |
| `encoder_num_mask` | Digit-by-digit entry with a mask such as `"000.000"`, for radio tuning. |
| `encoder_set_scale` | The knob writes the value times this (1). `1000` sends a MHz display to a kHz key. |
| `encoder_radio_spacing` | `25` or `8.33`: the knob tunes a radio's standby frequency live, outer ring 1 MHz (wrapping 118 to 136), inner one channel (wrapping inside the MHz). The gauge keeps the knob with no timeout. Blank is off. |
| `encoder_push_command`, `encoder_push_verb` | With radio tuning, the push writes `"<seq> VERB"` to this key (`SWAP` by default), for example `COMCMD1`. |
| `clipping` | Keep the value inside the key's range. |
| `touch_edit` | Allow selecting it by touch too. |

## Demo kiosk

A show-floor panel running the gateway's demo source can be locked so that
visitors can look and touch without changing anything. Add a top-level
`kiosk:` block to the main config file:

```yaml
kiosk:
  enabled: true
  idle_return_s: 60
  defaults:
    NAVSRC: 2        # GPS
    BARO: 29.92
    ALTSEL: 3000
    MAPRANGE: 10     # NM; a map bound to it lands on its nearest rung
```

With the kiosk on:

- The panel follows the demo script's page (`DEMOPAGE`). It goes to that page
  at start and after a gateway reconnect, as well as when the page changes.
  After any touch it stays where the visitor left it for `idle_return_s`
  seconds, then returns to the page the script is on.
- The flight plan page is read-only, and its soft keys are greyed out.
- The map's pointer banner offers only INFO and X. DIRECT TO, INSERT and
  CREATE WPT are hidden.
- The Data Status **Update** button is off.
- No keybindings load, and buttons cannot run `exit` or `evaluate`.

The [system menu](The-Panel-at-a-Glance#the-system-menu) still opens in kiosk
mode.

Map pan and range, screen and tab buttons, the HSI source tab, and baro and
selected-altitude edits still work. While the demo is running, the kiosk puts
the keys under `defaults` back to their configured values each time the demo
route starts over (`DEMOLOOP`), when the demo starts, and on the idle return,
so one visitor's change does not stay for the next. Only `NAVSRC`, `BARO`,
`ALTSEL` and `MAPRANGE` are accepted; any other key is logged and dropped.
Each value must be a number; one that is not is logged and dropped. A key the
gateway's database does not have is skipped, with a warning. Without
`defaults` nothing is reset. The idle-return reset needs `DEMOPAGE` in the
database, because it comes from the page follower. A gateway whose database has no
`DEMOLOOP` (an older `database/demo.yaml`) still gets the reset when the demo
starts and on the idle return, but not at each loop.

The DEMO marking does not need the kiosk. It shows on any panel while the
gateway's demo source is running (`DEMOLIVE`).

## How options reach an instrument

An instrument's options are the screen file's `options:` with its style and
slot settings merged over them, as [above](#gauge-slots-gauges). A few are
handled specially:

- any option whose name contains `dbkey` binds the instrument to that key;
- `encoder_order` puts it in the knob's order;
- `egt_mode_switching: true` on a vertical bar connects the EGT buttons;
- `temperature`, `temperature_difference`, `pressure` and `altitude: true` turn on unit switching, on
  the types whose [reference](Widget-Reference) tables list them;
- `font_percent` as a whole number is read as a percent.

Everything else is set on the instrument as an attribute, converted to the
attribute's type. A few options, such as `layout` on `autopilot_panel`, are
passed to a method of the instrument instead. An option the [Instrument Reference](Widget-Reference) does
not list is still applied, with a warning in the log that it may have no
effect.

## Example: a classic six-pack screen

pyEFIS no longer ships a six-pack screen. Here is the steam-gauge layout as a
screen file to start from: airspeed, attitude and altimeter across the top;
turn coordinator, HSI and VSI across the bottom; a message strip along the
bottom edge.

```yaml
SIXPACK:
  module: pyefis.screens.screenbuilder
  title: Standard Instrument Panel
  include:
    - HMI_ENCODER_BUTTONS
  layout:
    rows: 110
    columns: 200
  instruments:
    - type: airspeed_dial
      row: 0
      column: 0
      span: {rows: 50, columns: 62}
    - type: atitude_indicator
      row: 0
      column: 62
      span: {rows: 50, columns: 62}
    - type: altimeter_dial
      row: 0
      column: 124
      span: {rows: 50, columns: 62}
      options:
        altitude: true
    - type: turn_coordinator
      row: 50
      column: 0
      span: {rows: 50, columns: 62}
    - type: horizontal_situation_indicator
      row: 50
      column: 62
      span: {rows: 50, columns: 62}
      move:
        shrink: 11
        justify: [bottom]
    - type: vsi_dial
      row: 50
      column: 124
      span: {rows: 50, columns: 62}
    - type: value_text
      row: 100
      column: 60
      span: {rows: 10, columns: 140}
      options:
        dbkey: MAVMSG
```

Save it as `screens/sixpack.yaml` and add it as described in
[How the configuration loads](#how-the-configuration-loads).
