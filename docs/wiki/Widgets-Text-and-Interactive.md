# Text & Interactive

Text readouts, buttons, lists, checklists, annunciator lamps, COM and NAV radios, the transponder, the audio panel and the fuel-load control. Each option table below is
generated from pyEFIS's instrument registry, the same records the
configurator's Properties panel shows; see
[Widget Reference](Widget-Reference#how-to-read-these-pages). The flight plan
page is on [Navigation](Widgets-Navigation#flight_plan).

| `type:` | What it is | Interactive |
|---|---|---|
| `static_text` | A fixed label. | no |
| `value_text` | A plain readout of one FIX key. | no |
| `button` | A pushbutton that shows data, changes with conditions and fires actions. | touch and knob |
| `listbox` | A table of your own lists; selecting a row writes FIX keys. | touch and knob |
| `checklist` | A scrolling challenge-and-response checklist. | knob and buttons |
| `annunciator` | A block of lamps, each following one FIX key. | no |
| `com_radio` | One COM radio: active and standby frequencies, lamps and a flip-flop key. | touch and knob |
| `nav_radio` | One NAV radio: active and standby frequencies, the station ident, a VOR or LOC tag and a flip-flop key. | touch and knob |
| `xpdr` | The transponder's control head: code, mode, reply, IDENT, VFR, a 0-7 keypad, and a special code annunciated. | touch and knob |
| `audio_panel` | The audio panel: seat, intercom mode, mic select, receiver listen, isolation, alerts, AUX and levels, as on the Tessera AUDIO page. | touch |
| `fuel_load` | The fuel computer's load control: the load's status, the last answer, and a panel to set the load. | touch |

For a number that turns yellow or red at its own limits, use
[`numeric_display`](Widgets-Engine-Gauges#numeric_display) instead of
`value_text`.

---

## `static_text`

A label drawn once and never updated: a title, a unit, a caption.

![Static text](../images/static_text.png)

<!-- generated:static_text -->

**Static Text** · palette category `text`

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `text` | Text | `Text` |  | the fixed text to display |
| `alignment` | Alignment | `AlignLeft` | `AlignLeft`, `AlignCenter`, `AlignRight` | horizontal text alignment within the widget |
| `font_mask` | Font mask | empty |  | widest string the text reserves space for (sizing) |

<!-- /generated -->

Two more attributes work from YAML: `font_ghost_mask`, a dim "unlit segment"
string drawn behind the text, and `font_ghost_alpha` (default 50, of 255).

```yaml
- type: static_text
  row: 0
  column: 0
  span: {rows: 10, columns: 40}
  options:
    text: OIL
    alignment: AlignCenter
```

---

## `value_text`

A readout of one FIX key. It follows the key's quality flags: grey when the
value is old, bad or failed, red while it annunciates, and `xxx` when it has
failed. It applies no warning or alarm colours of its own.

![Value text](../images/value_text.png)

<!-- generated:value_text -->

**Value Text** · palette category `text`

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `dbkey` | FIX key | empty | FIX key | FIX-database key whose value is displayed |
| `font_mask` | Font mask | empty |  | widest string the text reserves space for (sizing) |
| `number_format` | Number format | empty |  | Digit mask: blank = as-is; 000 = 089 (rounded, zero-padded); 000.0 = 089.0 (with decimals) |
| `prefix_text` | Prefix text | empty |  | static label drawn before the value (e.g. HDG, CRS) |
| `prefix_font_family` | Prefix font | `Open Sans` | `DejaVu Sans Condensed`, `DejaVu Sans`, `DejaVu Sans Mono`, `B612`, `Inter`, `Roboto`, `Open Sans` | font family for the prefix label |
| `prefix_font_percent` | Prefix font size (%) | `50` | 1 to 100, step 1 | prefix height as a percent of the widget height |
| `prefix_color` | Prefix colour | `#ffffff` | colour | colour of the prefix label |
| `value_color` | Value colour | `#ffffff` | colour | colour of the data value (good/normal state) |
| `border_color` | Border colour | `#ffffff` | colour | colour of the box border |
| `border_width` | Border width (px) | `0` | 0 to 20, step 1 | box border thickness in pixels; 0 = no border |
| `border_opacity` | Border opacity (%) | `100` | 0 to 100, step 1 | box border opacity |
| `bg_color` | Background colour | `#000000` | colour | box background fill colour |
| `bg_opacity` | Background opacity (%) | `0` | 0 to 100, step 1 | box background opacity; 0 = transparent (no fill) |

<!-- /generated -->

With **Prefix text** set, the label is drawn in its own font, size and colour
before the value, so `prefix_text: HDG` with `dbkey: HEAD` reads `HDG 114`.
The optional box (border and background) is drawn at the instrument's bounds;
with both its width and opacity at 0 there is none.

```yaml
- type: value_text
  options:
    dbkey: HEAD
    prefix_text: HDG
    number_format: "000"
```

---

## `button`

A button is an instrument, not the menu. It can show data, change its colour
and label as data changes, and fire actions: switch screens, set FIX values,
change units, step a checklist. On the stock screens, the **EMS** button turns
red when an engine item annunciates and takes you to the EMS screen.

![EMS button, normal](../images/ems-gray.png)
![EMS button, alert](../images/ems-red.png)

With a transparent background a button can sit invisibly over another
instrument, for example trim up and down over a trim bar.

![Trim buttons over a bar gauge](../images/trim-pitch.png)

<!-- generated:button -->

**Button** · palette category `control`

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `text` | Text | empty |  | button label (use \n for two lines) |
| `type` | Type | `simple` | `simple`, `toggle`, `repeat` | simple = click; toggle = on/off state; repeat = auto-repeat while held |
| `dbkey` | FIX key | empty | FIX key | backing touchscreen-button key (TSBTN...); the configurator assigns it automatically |
| `bg_color` | Background colour | `#101418` | colour | button fill colour |
| `fg_color` | Text colour | `#00ffff` | colour | button label colour |
| `transparent` | Transparent background | off | on / off | draw no fill so what is behind the button shows through |
| `hover_show` | Show only on hover | off | on / off | hide the button until the pointer is over it |
| `config` | Config file (legacy) | empty |  | path to an external button YAML; blank = use the fields above |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

### Defining a button

There are two ways, and both take the same fields.

- **Inline**, as the configurator writes it: the fields are the instrument's
  own options. It needs at least a `dbkey`; the configurator assigns one.
- **In a separate file**, as the stock screens do: `config:` names a YAML file
  relative to the configuration directory.

```yaml
- type: button
  row: 70
  column: 75
  span: {rows: 15, columns: 10}
  options:
    config: buttons/trim-up-invisible.yaml
```

Without either, pyEFIS stops with `button needs options: either 'config:' (an
external YAML) or inline fields including 'dbkey:'`.

### Button fields

| Field | Default | Meaning |
|---|---|---|
| `type` | `simple` | `simple`, `toggle` or `repeat`. Anything else is an error. |
| `text` | required | The starting label, usually replaced by a `set text:` action. Use `\n` for two lines. |
| `dbkey` | required | A boolean FIX key tied to the button's state; a physical button can drive it too. `{id}` in the key is replaced with the display's `nodeID`, so one file serves several displays (`TSBTN{id}12` becomes `TSBTN112`). If the gateway does not define the key, the button is drawn but disabled, and the rest of the screen still loads. While the key is old or failed a `toggle` is drawn grey, shows no on/off state and does nothing when pressed; when the flag clears it shows the key's state again. A `simple` or `repeat` button keeps working, so a screen-change button still works with the gateway down. |
| `condition_keys` | none | More FIX keys the conditions watch and can use. |
| `conditions` | none | The `when` / `actions` rules, below. |
| `bg_color`, `fg_color` | see the table above | Starting colours. |
| `transparent` | off | No fill. |
| `hover_show` | off | Clear `HIDEBUTTON` when the pointer is over the button. |
| `repeat_delay`, `repeat_interval` | 300 ms each | Repeat timing, `repeat` buttons only. |

| `type` | Behaviour |
|---|---|
| `simple` | Fires its actions when pressed, or when `dbkey` goes from false to true. |
| `toggle` | On and off; fires on both. The button and `dbkey` stay in step. |
| `repeat` | Like `simple`, but repeats while held. |

A button acts on its `dbkey` only while its screen shows. The stock panel
commands are therefore also data bindings, in `databindings/stock.yaml`: baro
+/-, dimmer +/-, the nine trim buttons, heading bug -/sync/+, CDI source, the
HDG BUG, BARO and MAP RNG focus keys, map range -/+, the autopilot target
focus keys and KNOB FREE, the six flight plan launchers, map DCLTR, the
COM1 and COM2 standby focus keys, the NAV1 and NAV2 standby focus keys
(`buttons/nav1-standby-focus.yaml`, `nav2-standby-focus.yaml`) and the NAV1
and NAV2 course focus keys (`buttons/nav1-crs-focus.yaml`,
`nav2-crs-focus.yaml`). The map
page's keys are not among them; see
[The map page's keys](#the-map-pages-keys). Each
runs its button file's command on that button's key (`TSBTN{id}1` to
`TSBTN{id}11`, `TSBTN{id}27` to `TSBTN{id}33`, `TSBTN{id}36` to
`TSBTN{id}52`, `TSBTN{id}64`, `TSBTN{id}65`, `TSBTN{id}69` and
`TSBTN{id}70`), on every
screen; a launcher's two actions are two bindings on its key, run in file
order. A binding whose key the gateway does not define is skipped, with an
error in the log, and the display still starts: the keys from `TSBTN{id}41`
up need a fix-gateway that defines that many touchscreen buttons a display. A key held true on a repeating command repeats with the button's
`repeat_delay` and `repeat_interval`. So a
panel key or a GPIO button that writes the key works whatever screen is up. A
`simple` or `repeat` button on a bound key leaves the key to the binding, so a
press acts once while the button shows; touching the button still acts, as
before. A `toggle` on a bound key keeps the key: the binding is switched off,
with an error in the log, because a toggle left on would read as a press held
forever. A binding whose key the
gateway does not define, such as `TSBTN{id}61` on a gateway with fewer button
slots, is skipped with an error in the log. A binding's `key` takes
`{id}` as a button's `dbkey` does; `repeat_delay` and `repeat_interval` (ms) on
a binding with a `condition` repeat its action while the condition stays true.

#### The map page's keys

The map's toggles, style, orientation, ND and GLIDE keys (`TSBTN{id}53` to
`TSBTN{id}63` and `TSBTN{id}66` to `TSBTN{id}68`, the Tessera map page's keys)
are not stock bindings. A panel from the configurator carries the ones its
maps follow, in the panel layer (see below), so a panel without a map carries
none. Map range (`TSBTN{id}37` to `TSBTN{id}39`) and DCLTR (`TSBTN{id}50`)
stay in `stock.yaml`.

On a map you lay out by hand, the `buttons/map-*.yaml` buttons still act,
touched or pulsed, while they show (see
[Moving Map](Moving-Map#using-it)). For a control head's or a GPIO button's
pulse to act on every screen, copy the entries your maps follow into your
`databindings/default.yaml` under `items:`. Leave out any whose key no map on
your panel follows: a map follows `MAPAIRPORTS` to `MAPRIVERS`, `MAPTRAFFIC`,
`MAPAIRSPACE` and `MAPGLIDE` through `layer_keys: MAP`, and `MAPSTYLE`,
`MAPRADAR`, `MAPMETAR`, `MAPORIENT` and `MAPNDMODE` through its
`map_style_key`, `nexrad_key`, `flight_category_key`, `orientation_key` and
`nd_mode_key`. These are the configurator's entries:

```yaml
  - key: TSBTN{id}53    # buttons/map-airports.yaml
    condition: True
    action: toggle bit
    args: MAPAIRPORTS
  - key: TSBTN{id}54    # buttons/map-waypoints.yaml
    condition: True
    action: toggle bit
    args: MAPFIXES
  - key: TSBTN{id}55    # buttons/map-navaids.yaml
    condition: True
    action: toggle bit
    args: MAPNAVAIDS
  - key: TSBTN{id}56    # buttons/map-airways.yaml
    condition: True
    action: toggle bit
    args: MAPAIRWAYS
  - key: TSBTN{id}57    # buttons/map-roads.yaml
    condition: True
    action: toggle bit
    args: MAPROADS
  - key: TSBTN{id}58    # buttons/map-rivers.yaml
    condition: True
    action: toggle bit
    args: MAPRIVERS
  - key: TSBTN{id}59    # buttons/map-style.yaml
    condition: True
    action: change value wrap
    args: "MAPSTYLE, 1, 3"
  - key: TSBTN{id}60    # buttons/map-radar.yaml
    condition: True
    action: toggle bit
    args: MAPRADAR
  - key: TSBTN{id}61    # buttons/map-metar.yaml
    condition: True
    action: toggle bit
    args: MAPMETAR
  - key: TSBTN{id}62    # buttons/map-traffic.yaml
    condition: True
    action: toggle bit
    args: MAPTRAFFIC
  - key: TSBTN{id}63    # buttons/map-airspace.yaml
    condition: True
    action: toggle bit
    args: MAPAIRSPACE
  - key: TSBTN{id}66    # buttons/map-orientation.yaml
    condition: True
    action: change value wrap
    args: "MAPORIENT, 1, 2"
  - key: TSBTN{id}67    # buttons/map-nd.yaml
    condition: True
    action: change value wrap
    args: "MAPNDMODE, 1, 3, skip 1 while MAPORIENT 1"
  - key: TSBTN{id}68    # buttons/map-glide.yaml
    condition: True
    action: toggle bit
    args: MAPGLIDE
```

The keys from `TSBTN{id}53` up need a fix-gateway with that many touchscreen
buttons a display, and the map keys themselves; a binding on a key the
gateway lacks is skipped, with an error in the log.

#### Stock bindings, the panel's and your own: three files

The data bindings load from three files, in this order:

- `databindings/stock.yaml` holds the stock bindings. pyEFIS replaces it at
  every upgrade, even if you edited it (an edited copy is kept as
  `stock.yaml.bak`), so new stock bindings always arrive. Do not edit it.
- The panel layer holds the bindings a panel needs that stock does not
  carry. It is the file `DATABINDING_MANAGED` names in the preferences. It
  ships as the empty `databindings/panel_none.yaml`. When `pyefis-data
  config-pull` installs a panel from the configurator, it writes
  `databindings/managed.yaml` and names that file in
  `preferences.yaml.custom`. Its entries replace stock ones on the same key,
  as yours do. A panel's map page keys are here (see
  [The map page's keys](#the-map-pages-keys)). Do not edit either file:
  the next pull rewrites the managed one.
- `databindings/default.yaml` is yours. It ships nearly empty, and an upgrade
  never changes it once you have edited it, apart from the one-time clean-up
  described below.

An entry in your file on a key that `stock.yaml` or the panel layer binds
replaces every entry those files have on that key, so your command runs alone. Keys are compared after `{id}`
is filled in, so on display 1 `TSBTN153` and `TSBTN{id}53` are the same key.
To remove a stock binding, give its key an entry with `action: none`:

```yaml
  - key: TSBTN{id}53
    action: none
```

The log has one INFO line at start-up for each stock binding your file
overrides or removes, such as
`Stock data binding on TSBTN153 overridden by the databindings file`.

**Upgrading an install that had edited `default.yaml`.** Before the split,
`default.yaml` held the stock bindings themselves. On the first start after
the upgrade, pyEFIS removes from it each key whose entries are a copy of
stock's entries on that key, from the current release or any earlier one,
on a key the current `stock.yaml` still binds. A copy of a map page key
stays, since it is then your only binding on that key.
A key where you changed any entry keeps all of its entries (both halves of a
launcher pair, for example), and so do your own keys and the comments. The
old file is saved as `default.yaml.bak`, and the log names the keys removed.
It does this once; `databindings/.stock-layer-migrated` records that it ran,
and your file is never written again. If the file cannot be migrated (it
does not parse, or its list is not a plain `items:` list), nothing is
written, the log says why, and pyEFIS tries again at the next start. If your top-level `default.yaml` was edited and has no
`- include: DATABINDING_STOCK` line under `databindings:`, pyEFIS loads
`stock.yaml` first anyway and logs a warning asking you to add the line.
The same goes for a missing `- include: DATABINDING_MANAGED` line: pyEFIS
loads the panel layer after `stock.yaml` anyway, if it has any entries, and
logs a warning asking you to add the line between the other two.

**Watch the log after an update.** A `simple` or `repeat` button of your own on
a key that a new stock binding now uses leaves the key to that binding (see
above). If you use that key for something else, give it an entry in your file,
or `action: none`.

### Conditions

`conditions:` is an ordered list of rules. Each has a `when:` and `actions:`.
The first rule that matches runs its actions and stops the list, unless it has
`continue: true`.

```yaml
condition_keys: [CHT11, CHT12]
conditions:
  - when: "SCREEN eq 'EMS'"
    actions:
      - set text: PFD
      - set bg color: lightgray
    continue: true
  - when: "CHT11 gt 220 or CHT12 gt 220"
    actions:
      - set bg color: red
```

- A **string** `when:` is a [pycond](https://github.com/axiros/pycond)
  expression: `eq`, `ne`, `gt`, `lt`, `and`, `or`, and `[ ]` for grouping.
- A **boolean** `when:` on a toggle button matches the button's state. On
  other buttons, `true` and `false` both always run.

Conditions are evaluated when the button is shown, when it is pressed, when
`dbkey` changes (unless it is bad, or the button is hidden), and when any
`condition_keys` value, quality flag or aux value changes.

**What a condition can use:**

- `dbkey` and each `condition_keys` key, by name, for its value.
- For `condition_keys` only: `KEY.old`, `KEY.bad`, `KEY.fail`,
  `KEY.annunciate` and `KEY.aux.<name>`.
- `DBKEY`, the button's own state; `CLICKED`, true when a press started the
  evaluation; `SCREEN`, the screen's name; and `PREVIOUS_CONDITION`, the result
  of the last string `when:` in this pass (false at the start).

The same names work as `{NAME}` in `set text:`. The starting `text:` is filled
in before the conditions first run, so the built-ins do not resolve there.

### Actions

Each entry under `actions:` is `action: argument`. Names are not
case-sensitive.

| Action | Argument | What it does |
|---|---|---|
| `show screen` | screen name | Go to that screen. A name the config lacks is logged and ignored. |
| `show screen for` | `type, screen` | Stay on the showing screen if it places an instrument of that `type`, in any tab; otherwise go to `screen`. `flight_plan, FLIGHTPLAN` keeps a panel with its own Flight Plan tab on its screen and sends a layout without one to the stock FLIGHTPLAN screen. |
| `show next screen` / `show previous screen` | any | Step through the screens, wrapping. |
| `set value` | `KEY,value` | Write a FIX value. |
| `change value` | `KEY,delta` | Add to a FIX value, held within its range. |
| `change value wrap` | `KEY,delta[,period[,skip V while OTHER W]]` | Add to a FIX value, wrapping through its range. Without a period the span is max - min + 1, every value of an index key, whose max is its highest value: `MAPSTYLE,1` steps 0, 1, 0. A circular key gives its circle as the period: `HEADBUG,-1,360` goes from 0 to 359. Every shipped binding gives its period, so a value added to the key later does not join the cycle: `buttons/cdi-source.yaml` runs `NAVSRC,1,3`, NAV1, NAV2, GPS, and leaves out GPS2 (3). A stepped key gives its step count: `buttons/map-declutter.yaml` (`TSBTN{id}50`) runs `MAPDCLTR,1,5`, 0 to 4 and back to 0, and so does the stock binding on that key. A fourth part steps over value V while the key OTHER holds W: `buttons/map-nd.yaml` runs `MAPNDMODE, 1, 3, skip 1 while MAPORIENT 1`, off, arc, centred in track up and off, centred in north up; a held V is left as it is until the next step. |
| `sync value` | `DEST,SOURCE` | Copy one FIX value to another: `HEADBUG,HEAD`. |
| `toggle bit` | `KEY` | Invert a boolean FIX value. |
| `focus` | `KEY` | Give the knob to the value on the showing screen that edits `KEY`, as a touch on it would: `HEADBUG` focuses the HSI's HDG readout or the autopilot panel's HDG box, whichever comes first in the screen file. `VSSEL`, `IASSEL` and `ALTSEL` focus the autopilot panel's VS, IAS and ALT SEL boxes the same way, or the selected-VS box of a `vsi_pfd` or `altimeter_trend_tape` and the airspeed tape's selected-airspeed box. A value with touch editing off does not answer. The HSI's CRS answers for the key it edits now (`NAV1CRS` or `NAV2CRS`). If no showing value edits it, the first one on a tab that is not showing brings its tab forward and takes the knob. Nothing happens, and any focus stays, if no value on the screen or its tabs edits it. `BARO` focuses the altimeter tape's baro box, and the tape's ALTSEL box answers for its `alt_bug_dbkey`. `MAPRANGE` gives the knob to a moving map whose `range_key` is `MAPRANGE` (or which has none): the inner knob zooms smoothly, 1.25x a detent and clockwise wider; the outer ring steps the range ladder; a push snaps to the nearest rung. `buttons/map-range-focus.yaml` (`TSBTN{id}39`) runs `focus: MAPRANGE`. `buttons/heading-bug-focus.yaml` (`TSBTN{id}32`) runs `focus: HEADBUG` and `buttons/baro-focus.yaml` (`TSBTN{id}36`) runs `focus: BARO`, and so do the stock bindings on those keys. `buttons/altsel-focus.yaml`, `vs-target-focus.yaml` and `ias-target-focus.yaml` (`TSBTN{id}41` to `TSBTN{id}43`) run `focus: ALTSEL`, `VSSEL` and `IASSEL`. `COMSTDFREQ1` (or `COMSTDFREQSET1`) gives the knob to COM1's standby frequency, on a `com_radio` or on a gauge whose knob tunes it; `buttons/com1-standby-focus.yaml` and `com2-standby-focus.yaml` (`TSBTN{id}51`, `TSBTN{id}52`) run `focus: COMSTDFREQ1` and `COMSTDFREQ2`. `buttons/nav1-standby-focus.yaml` and `nav2-standby-focus.yaml` (`TSBTN{id}64`, `TSBTN{id}65`) run `focus: NAV1STDFREQ` and `NAV2STDFREQ`, which a `nav_radio` answers. `NAV1CRS` and `NAV2CRS` also give the knob to that radio's CRS box on a `nav_radio`; `buttons/nav1-crs-focus.yaml` and `nav2-crs-focus.yaml` (`TSBTN{id}69`, `TSBTN{id}70`) run them. The stock bindings on all these keys do the same. |
| `release focus` | none | The value holding the knob lets go of it, as a touch elsewhere on the glass makes it. Nothing happens when nothing holds focus. A panel page that takes the knob for itself can pulse it as it opens, so a turn there does not also turn a value here. `buttons/release-focus.yaml` (`TSBTN{id}40`) runs it, and so does the stock binding on that key. |
| `step value` | `KEY,steps` | Step the value on the showing screen that edits `KEY` along its own scale, `steps` at a time (negative for down). `MAPRANGE` steps a moving map whose `range_key` is `MAPRANGE` (or which has none) one rung of its own ladder a step, and stops at the ends: on `2,10,50,200` a + from 10 goes to 50. A fixed `change value` cannot do this, since `MAPRANGE` is the range in NM. Nothing happens if no showing value edits the key. `buttons/map-range-down.yaml` (`TSBTN{id}37`) and `buttons/map-range-up.yaml` (`TSBTN{id}38`) run `step value: MAPRANGE, -1` and `MAPRANGE, 1`, and so do the stock bindings on those keys. |
| `set instrument units` | `NAMES:command` | `NAMES` is a comma list of FIX keys, unit groups (`Temperature`, `Pressure`, `Altitude`) or `*`; `command` is `toggle` or a unit name (`Pressure:hPa`). |
| `set egt mode` | `normalize`, `peak`, `lean`, `reset peak` or `normal` | Drive the EGT bars set up for it. See [Engine Monitoring](Engine-Monitoring#leaning-egt-modes). |
| `set airspeed mode` | empty, or `0`, `1`, `2` | Step the `airspeed_box` through TAS, GS, IAS, or pick one (0 TAS, 1 GS, 2 IAS). |
| `checklist next item` / `checklist previous item` / `checklist toggle item` / `checklist next unacked` / `checklist next list` / `checklist previous list` / `checklist reset` | a checklist's `hmi_group`, or empty for all | Drive a checklist. |
| `flightplan page` | `fpl`, `entry`, `dto`, `proc`, `catalog`, `charts` or `menu`, then optionally the `hmi_group` | Open a page of the flight plan: `entry` is the footer's ADD, `menu` opens the FPL page's menu. Only a flight plan on the showing screen answers. It brings its tab forward if it sits in a `tab_section`, then takes the screen's knob, as a touch on it would. The `buttons/fpl-launch-*.yaml` files (`TSBTN{id}44` to `TSBTN{id}49`, the Tessera flight plan keys) run `show screen for: flight_plan, FLIGHTPLAN` and then this, and so do the stock bindings on those keys. |
| `flightplan direct to` | an ident, or empty | Start a Direct-To; empty opens the Direct To page. |
| `activate menu` | menu name | Open a menu. |
| `activate menu item` | number, from 1 | Press a menu item. |
| `set menu focus` | a menu target | Move the menu's focus there. |
| `exit` | any | Quit pyEFIS. |
| `evaluate` | Python expression | Runs it with Python's `eval`. |

`menu encoder` is accepted but does nothing.

Style actions change the button itself:

| Action | Argument | What it does |
|---|---|---|
| `set bg color` / `set fg color` | a colour name or `#rrggbb` | Change a colour. |
| `set text` | text, with `{NAME}` | Change the label. |
| `button` | `disable`, `enable`, `checked`, `unchecked` | Change its state. |

**Anything that is not an HMI action, or an HMI action that fails, falls
through to the style actions.** A misspelt action name, a screen that does not
exist or a bad argument therefore does nothing, silently.

**Avoiding loops.** Do not have a button's actions change its own `dbkey`; use
`button: checked` or `unchecked`. Avoid chains where button A triggers B and B
acts on A. Disabling a button only blocks presses; its conditions and actions
still run, so use `CLICKED` to tell a press from a data change.

---

## `listbox`

A table of your own lists: radio frequencies, waypoints, anything. When the
pilot selects a row, it writes FIX keys. It adds rows to switch lists and to
sort, including by distance from the aircraft.

![Listbox](../images/listbox.png)

<!-- generated:listbox -->

**Listbox** · palette category `list`

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `lists` | Lists | unset |  | selectable lists -- list of {name, file} entries |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

The configurator has no list editor; write the list files by hand. Each entry
in `lists:` has a `name`, shown as the title, and a `file`, relative to the
configuration directory. The screen builder's `replace:` map works in the list
files, so `{radio_id}` style placeholders are filled in as in includes.

```yaml
- type: listbox
  options:
    encoder_order: 28
    lists:
      - name: Favorites
        file: lists/radio/favorites.yaml
      - name: Ohio
        file: lists/radio/ohio.yaml
```

With more than one list, a **Load List** row lets the pilot switch. Every list
should have the same columns: the column layout is taken from the first list.

### The list file

```yaml
display:
  location: true          # offer "Sort by: Nearest" (needs a valid position)
  columns:
    - name: Name
      sort: true          # offer "Sort by: Name"
    - name: Identifier
      sort: true
    - name: Frequency
list:
  - Name: John Glenn Int. Tower
    Identifier: KCMH
    Frequency: 132.700 Mhz
    lat: 39.9969467
    long: -82.8921592
    set:
      COMACTFREQSET{radio_id}: 132700
      COMACTNAMESET{radio_id}: "{Name}"
```

- **`display.columns`:** each column's `name` is both its header and the key
  every row must supply. `sort: true` adds a **Sort by** row for it.
- **`display.location: true`:** adds **Sort by: Nearest**, by distance from
  `LAT`/`LONG`, shown only while the position is valid. Rows without
  `lat`/`long` (or with 0) go last. If the position goes old, bad or failed
  after Nearest is chosen, the list returns to its other order until the
  position is good again, then sorts by nearest once more.
- **`list`:** one map per row.
- **`set:`:** written to the FIX database when the row is selected. `{Column}`
  is replaced with that row's text in a column. Other keys, such as `lat`, are
  not substituted unless they are columns.

Sorting by a column compares the raw values, so numbers sort as numbers. A
touch selects a row with a double-tap.

---

## `checklist`

A scrolling challenge-and-response checklist. It reads no FIX keys, and what
has been acknowledged is kept only until pyEFIS restarts. A missing or
malformed checklist shows `No checklist`.

<!-- generated:checklist -->

**Checklist** · palette category `list`

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `checklists` | Checklists | unset |  | inline checklist set: a list of checklist objects, each {id, title, category, sections\|items} (challenge/response items) |
| `hmi_group` | HMI group | empty |  | optional name so a Button's 'checklist ...' actions can target this checklist; blank = every checklist on the screen |
| `text_color` | Item colour | `#ffffff` | colour | colour of an un-acknowledged item's challenge text |
| `response_color` | Response colour | `#00ffff` | colour | colour of the challenge-response value (the right-hand text) |
| `done_color` | Acknowledged colour | `#00ff00` | colour | colour of an item once it has been acknowledged |
| `current_color` | Current-row colour | `#ffaa00` | colour | highlight colour of the current row while the encoder is controlling the checklist |
| `section_color` | Section colour | `#aaaaaa` | colour | colour of section subheaders and the progress line |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

The checklists are written inline under `checklists:`, as a list or as
`{checklists: [...]}`:

```yaml
- type: checklist
  options:
    hmi_group: main
    checklists:
      - id: before-takeoff
        title: Before Takeoff
        category: normal          # normal, abnormal or emergency
        sections:
          - title: Engine
            items:
              - {text: Mixture, response: RICH}
              - {note: Check mags at 1800 RPM}
```

- `category` colours the header: green for normal, amber for abnormal, red for
  emergency.
- A checklist has `sections` (each with a `title` and `items`) or plain
  `items`.
- An item with `text` (and an optional `response`) can be acknowledged; a
  `note` cannot.

With the knob, turning moves the cursor and a push acknowledges the item and
moves to the next one not yet done. Buttons drive it with the `checklist ...`
actions above.

---

## `annunciator`

<!-- generated:annunciator -->

**Annunciator** · palette category `text`

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `tiles` | Tiles | unset |  | list of lamps: label, key, and at most one of when (a Button-grammar condition), flag (annunciate, old, bad, fail) or enum (value -> text); plus on_text, off_text, level and flash_on_change seconds. Red/amber levels only with flag: annunciate |
| `rows` | Rows | `1` | 1 to 12, step 1 | rows of tiles |
| `cols` | Columns | `0` | 0 to 12, step 1 | columns of tiles; 0 = as many as the tiles need |
| `gap_px` | Tile gap (px) | `4` | 0 to 40, step 1 | space between and around tiles |
| `border_width` | Tile outline (px) | `2` | 1 to 20, step 1 | tile outline thickness; doubled while a change flashes |
| `corner_radius` | Corner radius (px) | `4` | 0 to 40, step 1 | tile corner rounding; 0 = square |
| `bg_color` | Background colour | `#000000` | colour | the block's fill |
| `bg_opacity` | Background opacity (%) | `75` | 0 to 100, step 1 | 0 = transparent (show what's behind), 100 = solid |
| `status_color` | Status colour | `#00ff00` | colour | level status: on, normal |
| `advisory_color` | Advisory colour | `#ffffff` | colour | level advisory |
| `info_color` | Info colour | `#00ffff` | colour | level info |
| `off_color` | Off colour | `#aaaaaa` | colour | a tile that is off |
| `caution_color` | Caution colour | `#ffaa00` | colour | level caution (flag: annunciate only) |
| `warning_color` | Warning colour | `#ff0000` | colour | level warning (flag: annunciate only) |

<!-- /generated -->

A block of lamps laid out in a grid of `rows` by `cols`. Each lamp follows one
FIX key. The instrument only reads: it writes no key and does not respond to
touch. Each entry of `tiles` is one lamp:

| Field | Default | Means |
|---|---|---|
| `key` | required | The FIX key the lamp follows. |
| `label` | the key | The caption. |
| `when` | | Lit while this condition is true, in the [Button grammar](#conditions). |
| `flag` | | Lit while the key's own flag is set: `annunciate`, `old`, `bad` or `fail`. |
| `enum` | | A map of value to text; the lamp is always lit and shows the text for the current value. A value not in the map shows itself. |
| `condition_keys` | none | Other keys a `when` reads. |
| `on_text` | the label | Text while lit. |
| `off_text` | the label | Text while off, drawn dim. |
| `level` | `advisory` | `warning`, `caution`, `status`, `advisory`, `info` or `off`: the colour while lit. |
| `flash_on_change` | `0` | Seconds a change is boxed and flashes; `0` never flashes. |

Give at most one of `when`, `flag` and `enum`. With none, the lamp is lit
while the key's value is true or non-zero.

- `warning` (red) and `caution` (amber) need `flag: annunciate`, so the colour
  comes from fix-gateway's own limit. Any other lamp asking for them is drawn
  at `advisory`, and pyEFIS logs a warning. Lit, they are drawn in reverse
  video.
- A lamp is empty until its keys have once been current, so an aircraft
  without that system shows no permanent caption.
- While any key it reads is old, bad or failed, the lamp shows its label in
  grey with a dashed outline, never its last state. A lamp bound to
  `flag: old`, `bad` or `fail` shows that flag instead.
- An entry with no `key`, more than one binding, an unknown `flag`, or an
  `enum` that is not a map is not drawn, and pyEFIS logs a warning. So is a
  lamp whose key is not in the FIX database. A lamp past the grid is not
  drawn.

```yaml
- type: annunciator
  row: 2
  column: 2
  span: {rows: 8, columns: 60}
  options:
    rows: 1
    tiles:
      - {label: AP, key: APENG}
      - {label: OIL P, key: OILP1, flag: annunciate, level: warning}
      - {label: NAV, key: NAVSRC, enum: {0: VLOC1, 1: VLOC2, 2: GPS, 3: GPS2}}
```

---

## `com_radio`

<!-- generated:com_radio -->

**COM Radio** · palette category `navigation`

FIX keys it reads by default: `COMACTFREQ1`, `COMACTNAME1`, `COMSTDFREQ1`, `COMSTDNAME1`, `COMACTTX1`, `COMACTRX1`, `COMSTDRX1`, `COMRXVOL1`, `COMSQUELCH1`, `COMSTDFREQSET1`, `COMCMD1`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `radio_id` | Radio | `1` | 1 to 9, step 1 | which COM radio: 1 reads COMACTFREQ1, COMSTDFREQ1 and the rest, and tunes through COMSTDFREQSET1 and COMCMD1 |
| `channel_spacing` | Channel spacing | `auto` | `auto`, `25`, `8.33` | the knob's inner step: 25 kHz, or 8.33 kHz through the ICAO channel names; auto follows the panel's 8khz preference (25 kHz while it is off), and 25 or 8.33 overrides it for this radio |
| `show_volume` | Show volume | off | on / off | a row under the frequencies with the radio's RX volume (COMRXVOLd) |
| `show_squelch` | Show squelch | off | on / off | the squelch (COMSQUELCHd) in the same row |
| `touch_edit` | Touch to tune | on | on / off | touch the standby frequency to give it the knob: outer ring 1 MHz, inner one channel, push to flip-flop |
| `active_color` | Active colour | `#ffffff` | colour | the active frequency |
| `standby_color` | Standby colour | `#00ffff` | colour | the standby frequency |
| `lamp_color` | Lamp colour | `#00ff00` | colour | a lit TX or RX lamp, and the outline of an unlit one |
| `label_color` | Label colour | `#aaaaaa` | colour | the COM and STBY labels, the names, and a lamp with no fresh report |
| `caution_color` | Caution colour | `#ffaa00` | colour | a frequency or name the radio reports as bad |
| `warning_color` | Fail colour | `#ff0000` | colour | the XXX that replaces a frequency with no fresh report |
| `key_color` | Key colour | `#101418` | colour | the flip-flop key face |
| `line_color` | Line colour | `#ffffff` | colour | the flip-flop key and the standby box borders |
| `bg_color` | Background | `#000000` | colour | ground behind the radio |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

One COM radio: the active frequency on top (`COM1`, with TX and RX lamps), the
standby frequency under it in a box (`STBY`, with an RX lamp), each with its
name under it, and a flip-flop key on the right. With `show_volume` or
`show_squelch` on, a row along the bottom shows `VOL` and `SQ`. `radio_id`
picks the radio: `2` reads `COMACTFREQ2` and the rest.

**The panel asks, the radio decides.** Every frequency, name and lamp is what
the radio reports. The instrument writes only two keys, both requests:

- `COMSTDFREQSETd` (whole kHz): the standby frequency the knob asks for.
- `COMCMDd`: `"<seq> SWAP"`, from the flip-flop key and from the knob's push.

A press never changes a frequency on the glass by itself; the frequencies swap
when the radio reports the swap.

**Tuning.** Touch the standby frequency (or run the `focus` action on
`COMSTDFREQd`, see [Actions](#actions)) and the knob tunes it live:

- The outer ring steps 1 MHz, wrapping from 136 to 118 and back.
- The inner knob steps one channel, wrapping inside the MHz (122.975 up is
  122.000). With 8.33 kHz spacing it steps through the ICAO channel names
  (118.000, 118.005, 118.010, 118.015, 118.025 and so on).
- A reported standby frequency outside the band (0, for example) is taken as
  the nearer band edge before the step.
- The push is the flip-flop. The knob stays on standby.
- The standby frequency keeps the knob until you touch elsewhere, another
  value takes the knob or the screen changes. There is no timeout.
- While the knob turns, and for 1 second after, the box shows the frequency
  asked for. Then it shows the radio's report again, so a tune the radio
  refused shows as the radio has it. At most one request goes out every
  0.1 s, and the last one always goes.

`channel_spacing` `auto` follows the panel's `8khz` style
([Preferences](Customizing-Beyond-the-Configurator#preferences)): 25 kHz while
it is off. `25` or `8.33` sets this radio whatever the style says. With
`touch_edit` off, or no `COMSTDFREQSETd` in the gateway, the standby frequency
cannot be tuned. With no `COMCMDd`, the flip-flop key is drawn grey and does
nothing.

**When data is missing.** A frequency that is failed, old or not in the
database is replaced by a red `XXX.XXX`; a bad one stays, in amber. A name
that is failed, old or missing is blank; a bad one is amber. A lamp whose key
is failed, old, bad or missing never shows its last state: it is drawn as a
grey dashed outline, neither lit nor dark. X-Plane reports no COM transmit or
receive state, so on the simulator bench the lamps always look like this.

The keys are fix-gateway's COM contract (`database/com_radio.yaml`); see
[FIX Database Keys](FIX-Database-Keys#buttons-controls-and-system).

```yaml
- type: com_radio
  row: 70
  column: 0
  span: {rows: 30, columns: 60}
  options:
    radio_id: 1
    show_volume: true
    encoder_order: 400030
```

---

## `nav_radio`

<!-- generated:nav_radio -->

**NAV Radio** · palette category `navigation`

FIX keys it reads by default: `NAV1FREQ`, `NAV1STDFREQ`, `NAV1ID`, `NAV1TYPE`, `NAV1CRS`, `VOR1BRG`, `NAV1STDFREQSET`, `NAVCMD1`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `radio_id` | Radio | `1` | 1 to 2, step 1 | which NAV radio: 1 reads NAV1FREQ, NAV1STDFREQ, NAV1ID and NAV1TYPE, tunes through NAV1STDFREQSET and NAVCMD1, and sets the course NAV1CRS |
| `touch_edit` | Touch to tune | on | on / off | touch the standby frequency to give it the knob: outer ring 1 MHz, inner one 50 kHz channel, push to flip-flop. Touch CRS to set the course: inner 1 deg, outer 10 deg, push to the bearing to the station |
| `active_color` | Active colour | `#ffffff` | colour | the active frequency |
| `standby_color` | Standby colour | `#00ffff` | colour | the standby frequency |
| `tag_color` | Tag colour | `#00ff00` | colour | the VOR or LOC tag of the tuned station and the course, as the HSI's VOR/LOC source colour |
| `label_color` | Label colour | `#aaaaaa` | colour | the NAV, STBY and CRS labels, the station ident, a tag with no fresh report and a course with none |
| `caution_color` | Caution colour | `#ffaa00` | colour | a frequency, ident or tag the radio reports as bad |
| `warning_color` | Fail colour | `#ff0000` | colour | the XXX that replaces a frequency with no fresh report |
| `key_color` | Key colour | `#101418` | colour | the flip-flop key face |
| `line_color` | Line colour | `#ffffff` | colour | the flip-flop key and the standby and course box borders |
| `bg_color` | Background | `#000000` | colour | ground behind the radio |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

One NAV radio, drawn like [`com_radio`](#com_radio): the active frequency on
top (`NAV1`), the station ident under it, the standby frequency under that in
a box (`STBY`) with the course box (`CRS`) beside it, and a flip-flop key on
the right. In place of the COM lamps,
a tag beside the `NAV1` label shows `VOR` or `LOC` (from `NAV1TYPE`: 1 VOR,
2 LOC, 3 LOC back course). There are no lamps, volume or squelch.
`radio_id: 2` reads `NAV2FREQ` and the rest.

It reads `NAVdFREQ`, `NAVdSTDFREQ`, `NAVdID`, `NAVdTYPE` and `NAVdCRS`, and
writes two requests: `NAVdSTDFREQSET` (whole kHz) from the knob, and
`NAVCMDd` (`"<seq> SWAP"`) from the flip-flop key and the knob's push. As on
the COM radio, the frequencies swap on the glass only when the radio reports
it. It also writes the radio's course, `NAVdCRS`, the setting the HSI's CRS
edit writes for this radio.

**Tuning.** Touch the standby frequency (or run the `focus` action on
`NAVdSTDFREQ`; the stock `buttons/nav1-standby-focus.yaml` and
`nav2-standby-focus.yaml` do) and the knob tunes it live, by the COM radio's
rules on the NAV band:

- The outer ring steps 1 MHz, wrapping from 117 to 108 and back.
- The inner knob steps one 50 kHz channel, wrapping inside the MHz (108.95 up
  is 108.00). The spacing is fixed; there is no `channel_spacing` option.
- A reported standby frequency outside the band (0, for example) is taken as
  the nearer band edge before the step. With no usable report the knob sends
  nothing.
- The push is the flip-flop.

**Course.** The CRS box shows this radio's course, `NAVdCRS`, whatever
source the HSI is on, so you can set or preset it on a radio the HSI is not
showing. When the HSI is on this radio, its CRS and this box always show the
same number. Touch CRS (or run the `focus` action on `NAVdCRS`; the stock
`buttons/nav1-crs-focus.yaml` and `nav2-crs-focus.yaml` do) and the knob sets
it, as on [the HSI](The-HSI#setting-heading-and-course):

- The inner knob steps 1 degree and the outer ring 10, wrapping through 360.
  Every step takes effect as you turn.
- The push sets the course to the bearing to the station (`VORdBRG`), which
  centres the needle with a TO. On a localizer, or with no usable bearing, the
  push just ends the edit. The course stays settable with a localizer tuned.
- Unlike the standby frequency, the course lets go of the knob after the
  knob's timeout, as the HSI's CRS does. Touch STBY to go back to tuning.
- The box shows dashes while `NAVdCRS` is failed, bad or missing, as the
  HSI's CRS does.

**When data is missing.** A failed, old or missing frequency shows a red
`XXX.XX`; a bad one stays, in amber. The ident is blank when failed, old or
missing, and amber when bad. It is also blank while no station is received,
and with a receiver that does not decode the ident. The tag shows only from a
current `NAVdTYPE` of 1 to 3, amber when bad. A 0 shows no tag, and a failed,
old or missing `NAVdTYPE` shows a grey dashed outline, never the last tag.
With no `NAVCMDd` in the gateway the flip-flop key is grey and does nothing.

```yaml
- type: nav_radio
  options:
    radio_id: 1
    encoder_order: 400040
```

---

## `xpdr`

<!-- generated:xpdr -->

**Transponder** · palette category `navigation`

FIX keys it reads by default: `XPDRCODE`, `XPDRMODE`, `XPDRREPLY`, `XPDRIDENT`, `XPDRALT`, `XPDRADSB`, `XPDRFLTID`, `XPDRSPECIAL`, `XPDRCMD`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `touch_edit` | Touch to enter | on | on / off | touch the code for a 0-7 keypad, which sends the code on the fourth digit; the knob then edits it too: outer ring picks a digit, inner changes it, push sends |
| `show_altitude` | Show altitude | on | on / off | the pressure altitude the transponder reports (XPDRALT), labelled PA; blank while it reports none, never the air data altitude |
| `show_adsb` | Show ADS-B | on | on / off | the ADS-B Out lamp (XPDRADSB), dashed while the transponder reports no ADS-B state |
| `show_flight_id` | Show flight ID | on | on / off | the flight ID the transponder reports (XPDRFLTID) |
| `active_color` | Code colour | `#ffffff` | colour | the reported code and mode |
| `edit_color` | Edit colour | `#00ffff` | colour | a code being entered, and a sent code until the transponder reports it |
| `lamp_color` | Lamp colour | `#00ff00` | colour | a lit REPLY or ADS-B lamp, a lit IDENT or mode key, and the outline of an unlit lamp |
| `label_color` | Label colour | `#aaaaaa` | colour | the XPDR label, altitude and flight ID, and a lamp or key with no fresh report |
| `caution_color` | Caution colour | `#ffaa00` | colour | a value the transponder reports as bad, and code 7777 with RESERVED |
| `warning_color` | Warning colour | `#ff0000` | colour | the XXXX that replaces a code with no fresh report, and an emergency code (7500, 7600, 7700) with its word |
| `key_color` | Key colour | `#101418` | colour | the key faces |
| `line_color` | Line colour | `#ffffff` | colour | the key and code box borders |
| `bg_color` | Background | `#000000` | colour | ground behind the transponder |
| `encoder_order` | Knob order | unset | 0 to 999, step 1 | place on the screen's knob walk: turning the knob visits instruments in ascending order, and push gives the highlighted one the knob; blank = not on the walk |

<!-- /generated -->

The control head of a remote transponder, the glass twin of the Tessera XPDR
page. The code is in a box on the left, with the mode the transponder reports
beside it (OFF, STBY, ON, ALT, GND or TEST) and, under the mode, the pressure
altitude it reports (`PA 4500`) and its flight ID. Across the top are the
REPLY and ADS-B Out lamps. Below are IDENT and VFR, then the mode keys STBY,
ON, ALT and OFF; the key of the reported mode is lit, and IDENT is lit while
the IDENT period runs.

Everything shown is the transponder's report, from the `XPDR...` keys
(fix-gateway `doc/transponder_keys.md`). The instrument writes only
`XPDRCMD`, one line per press: `CODE dddd`, `VFR`, `MODE STBY` (and the
rest) and `IDENT`. A key press lights nothing by itself; the lamp follows
when the transponder reports the change.

**Entering a code.** Touch the code and a keypad (0 to 7, CLR and BKSP)
takes the place of the keys. Nothing is sent until the fourth digit; then the
code is sent once, so the transponder never passes through 7500, 7600 or 7700
on the way to a routine code (AIM 4-1-20.e.1). The new code shows in the edit
colour until the transponder reports it, or for 2 s; then the report shows,
so a code the transponder refused shows the old one again. CLR clears the
digits and BKSP removes the last; on an empty entry either closes the keypad.
Ten seconds with no digit, a touch elsewhere, or leaving the screen drops a
code not yet sent.

The knob does the same: touch the code (or run the `focus` action on
`XPDRCODE`) and the outer ring picks a digit, the inner knob changes it 0 to
7, and the push sends the code. With no outer ring the push moves to the next
digit and sends on the last. The knob lets go when the code is sent, or after
10 s with no turn, also when it was pushed and never turned.

**VFR** asks the transponder for its configured VFR code (1200 unless the
installation set another); the instrument never sends 1200 itself.
**IDENT** sends one `IDENT` per press and does not limit presses.

**Special codes.** No code is refused. When the gateway reports the code in a
special series (`XPDRSPECIAL`), the code turns red with `HIJACK` (7500),
`RADIO` (7600-7677) or `EMERG` (7700-7776) under it, or amber with
`RESERVED` (7777, military interceptors only). The instrument does not work
the series out from the code itself.

**When data is missing.** A failed, old or missing code shows a red `XXXX`
and the mode a red `XXX`; a bad one stays, in amber. The lamps, IDENT and the
mode keys never show their last state when their key is not current: they
draw a grey dashed outline. So does the place under the code while
`XPDRSPECIAL` is not current, so a stale code reads neither as an emergency
nor as none. The altitude and flight ID are blank when failed, old or missing, and amber when bad. On the
X-Plane bench nothing writes `XPDRALT` or `XPDRADSB`, so the altitude is blank
and the ADS-B lamp dashed: the altitude shown is only ever the one the
transponder transmits, never the air data altitude (14 CFR 91.217). With no
`XPDRCMD` in the gateway the keys are grey and the code cannot be entered.

```yaml
- type: xpdr
  options:
    encoder_order: 400050
```

---

## `audio_panel`

<!-- generated:audio_panel -->

**Audio Panel** · palette category `control`

FIX keys it reads by default: `AUD1MIC`, `AUD1COM1`, `AUD1COM2`, `AUD1NAV1`, `AUD1NAV2`, `AUD1ADF1`, `AUD1MKR`, `AUD1ALRT`, `AUD1ISO`, `AUD1AUX`, `AUD1VOL`, `AUD1ALRTV`, `AUD1AUXV`, `AUDMODE`, `AUDSQL`, `AUDPATH`, `AUDCMD`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `station` | Seat | `1` | 1 to 8, step 1 | the headset station shown at start: 1 the pilot, 2 the copilot, 3 to 8 the passengers. SEAT steps through the stations the installation has; a seat it lacks shows its last |
| `text_color` | Text colour | `#ffffff` | colour | key names, levels, and DIGITAL or SIM |
| `label_color` | Label colour | `#aaaaaa` | colour | captions, NONE, and a key with no data or no press |
| `lamp_color` | Lamp colour | `#00ff00` | colour | a lit key: the seat hears it, or it is selected |
| `mode_color` | Mode colour | `#4d8dff` | colour | the intercom mode shown on MODE (ISO, CREW or ALL), as the Tessera page's |
| `caution_color` | Caution colour | `#ffaa00` | colour | AUDIO PATH ANALOG, UNKNOWN, PENDING or NO DATA, and a level the gateway flags bad |
| `key_color` | Key colour | `#101418` | colour | the key face |
| `line_color` | Line colour | `#ffffff` | colour | the border of a key that takes a press |
| `bg_color` | Background | `#000000` | colour | ground behind the keys, and the text on a lit key |

<!-- /generated -->

The audio panel on the glass: a second control head beside the Tessera
AUDIO page, with the same keys and the same meanings. A builder with no
Tessera, or with it on the other side of the panel, works the audio panel
here.

| Row | Keys |
|---|---|
| 1 | SEAT, MODE, ISO, ALERTS, AUDIO PATH |
| 2 | MIC 1, COM 1, MIC 2, COM 2, AUX |
| 3 | NAV 1, NAV 2, ADF, MKR |
| 4 | VOLUME with - and +, ALERT LEVEL with - and + |
| 5 | SQUELCH with - and +, AUX LEVEL with - and + |

- **SEAT** shows the headset station the keys act on (PILOT, COPILOT or
  PASSENGER) and steps through the stations the installation has, set in
  the configurator's intercom section, and round. It changes nothing on the
  bus. `station` picks the seat shown at start.
- **MODE** shows the intercom mode (ISO, CREW or ALL) and asks for the next
  one: ISO, CREW, ALL and round. A mode is a preset: it resets every seat's
  receivers and isolation. It takes a press only at seats 1 and 2; at a
  passenger's seat it reads SET BY CREW.
- **ISO, ALERTS, AUX and the receivers** are lamps. Lit (green) means the
  seat has it; the caption says ON or OFF. The crew's ALERTS read ALWAYS ON
  and take no press: the crew always hear the alert tones.
- **MIC 1 and MIC 2** select the radio the seat's push-to-talk keys. A lit
  key pressed again selects none (intercom only). A passenger has no mic
  select: the keys read CREW ONLY.
- **The levels**: VOLUME and AUX LEVEL in dB, SQUELCH in steps, and the
  ALERT LEVEL above the alert floor the installer set. The floor is the
  bottom of its range, so the readout says FLOOR there and FLOOR +n above
  it. Each - or + is one step (2 dB, or one squelch step).
- **AUDIO PATH** is the one audio state the display annunciates. ANALOG
  (the failover relays have dropped), UNKNOWN (a mixer is configured and
  silent) and PENDING (the mixer has not confirmed the routing for 2 s) are
  amber. NONE (no mixer) is grey; DIGITAL and SIM are white.

**The panel asks, the audio plugin decides.** A press writes one request to
`AUDCMD` and nothing else, and a lamp lights only from the state the audio
plugin reports. A refused request (the pilot turning off the COM their mic
selects, for example) changes no lamp. A switch asks for the state it does
not show, ON for a dark key and OFF for a lit one, so this panel, a second
display and a Tessera pressing the same key at once all agree.

**When data is missing.** When the audio plugin stops (`AUDPATH` goes old),
or a key a control reads is old, bad, failed or not in the database, that
control reads NO DATA, greyed with a dashed outline, and a press does
nothing. A level shows `--`. A level reported bad stays, in amber. SEAT
still works. AUDIO PATH itself reads NO DATA in amber.

The keys are fix-gateway's audio panel block (`database/audio_panel.yaml`).

```yaml
- type: audio_panel
  row: 60
  column: 0
  span: {rows: 40, columns: 60}
  options:
    station: 1
```

---

## `fuel_load`

<!-- generated:fuel_load -->

**Fuel Load** · palette category `control`

FIX keys it reads by default: `FUELCMD`, `FUELCMDACK`, `FUELMSG`, `FUELSTAT`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `start_default` | As of start, by default | on | on / off | the panel opens with AS OF START on, so FULL, TABS and SET apply the load as of engine start (@START) and keep the burn since; the gateway refuses it without a tach |

<!-- /generated -->

The fuel-load control for fix-gateway's `fuel` plugin, which counts fuel used
from the fuel flow and subtracts it from a load you set. pyEFIS computes no
fuel figure itself. The tile shows FUEL LOAD, the load's status from
`FUELSTAT`, and the answer to the last request. The status is NO LOAD SET,
LOAD SET, RESTORED: CONFIRM or FLOW GAP (both when both apply). It reads NO
FUEL COMPUTER when `FUELSTAT` is old, bad, failed or missing.

Touch the tile to open the panel over the screen:

- **The command**: FULL, TABS, SET, ADD, TANKS or SAME. The fuel plugin
  decides what each does.
- **Gallons** for SET and ADD, on a keypad: up to five characters. The panel
  checks only that it is a number; the plugin checks the range.
- **AS OF START** applies the load as of engine start and keeps the burn
  since. It applies to FULL, TABS and SET only and is never sent with the
  others. The panel opens with it on unless `start_default` is off. Without
  a tach the plugin refuses it; turn it off.
- **SENDS** shows the line SEND will write.
- **SEND** writes one line to `FUELCMD`. Nothing more is sent until that line
  is answered or 3 s pass.
- **CLOSE**, or 30 s with no touch, closes the panel.

The answer line reads SENT while waiting, then DONE or REFUSED with the
plugin's note or reason (`FUELCMDACK` says which, `FUELMSG` carries the
text), or NO REPLY after 3 s. NO REPLY never means the load was set; a late
answer still replaces it.

The readouts beside it on the EMS2 screen are plain `numeric_display` gauges
on `FUELUSED`, `FUELREM` and `ENDUR`; see
[Engine Monitoring](Engine-Monitoring#fuel-computer). With no fuel keys in the
gateway the tile reads NO FUEL COMPUTER and a touch does nothing. pyEFIS looks
`FUELCMD` up once, when the screen is built.

```yaml
- type: fuel_load
  options:
    start_default: true
```

---

## The knob

`button`, `listbox`, `checklist`, `com_radio`, `nav_radio` and `xpdr` can be reached with the knob; give each an
`encoder_order` to set the order the orange highlight visits them. The stock
configurations number them in blocks by include (for example `100011`).

- A **button** fires when highlighted and pushed. A disabled button is skipped.
- A **listbox** takes the knob when pushed: turning moves the row, pushing
  selects it. It keeps the knob while you use its sort and list rows, and lets
  go when you select a data row.
- A **checklist** keeps the knob until the knob's timeout.
- A **`com_radio`** or **`nav_radio`** takes the knob on its standby
  frequency when pushed, and keeps it with no timeout (see
  [`com_radio`](#com_radio)). A `nav_radio`'s CRS box is reached by touch or
  the `focus` action, and times out (see [`nav_radio`](#nav_radio)).
- An **`xpdr`** takes the knob on its code when pushed, and lets go when the
  code is sent or after 10 s with no digit (see [`xpdr`](#xpdr)).

How the knob is wired is on [Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#the-knob).
