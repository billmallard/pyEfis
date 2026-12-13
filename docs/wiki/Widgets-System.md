# System & Containers

The navdata status screens, the About screen, the tab section, the embedded
Android panel and crew alerting. Each table is generated from pyEFIS's instrument registry; see
[Widget Reference](Widget-Reference#how-to-read-these-pages).

| `type:` | What it is |
|---|---|
| `tab_section` | Several pages in one area of a screen, with a tab bar. |
| `data_status` | The full-screen navdata status and updater. |
| `data_annunciation` | The small `DATA` flag. |
| `about` | The About screen. |
| `weston` | An Android app (under waydroid) in a screen region. |
| `cas_window` | The crew alerting window: one line per alert. |
| `cas_marker` | The compact crew alerting marker: the highest active level. |

---

## `tab_section`

<!-- generated:tab_section -->

**Tab Section** · palette category `container`

How it reads and flies: [The Panel at a Glance](The-Panel-at-a-Glance#the-tab-column).

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `default_tab` | Default tab | `0` | 0 to ... | tab index shown on screen load/power-up -- always this fixed tab, never the last one selected |
| `tab_position` | Tab bar edge | `top` | `top`, `bottom`, `left`, `right` | which edge of the container the tab bar sits on; left/right also rotate the tab labels |
| `fg_color` | Tab bar foreground | unset | colour | tab label colour; unset inherits the screen's legible default |
| `bg_color` | Tab bar background | unset | colour | tab bar fill colour; unset inherits the screen's legible default |

Holds `tabs:` (Tabs): ordered list of {label, layout, instruments} tab pages; each tab is built as its own nested screen (same layout+instruments shape as a top-level screen) laid out against this container's own box, not the screen's

<!-- /generated -->

Each tab is `{label, layout, instruments}`, laid out against the section's own
box with its own grid. Only touch changes tabs. A tab section cannot hold
another, and the panel always opens on `default_tab`.

Put at most one synthetic vision (`virtual_vfr`) in a tab section. A hidden
tab costs almost no CPU and no GPU time, but an SVS keeps about 80-110 MB of GPU
memory once its tab has been shown. Map tabs hold no GL memory.

```yaml
- type: tab_section
  row: 0
  column: 130.5
  span: {rows: 110, columns: 69}
  options:
    tab_position: top
  tabs:
    - label: Map
      layout: {rows: 110, columns: 200}
      instruments:
        - type: moving_map
          row: 0
          column: 2
          span: {rows: 106, columns: 196}
    - label: Engine
      layout: {rows: 110, columns: 200}
      instruments: []
```

---

## The navigation-data status file

`data_status`, `data_annunciation` and `about` read the file the `pyefis-data`
updater writes, by default `~/.makerplane/pyefis/status.json`. pyEFIS never
writes it. A missing or unreadable file gives an "unavailable" state, never an
error, so the status display cannot stop the panel starting.

The fields pyEFIS uses:

- `ok`: when false or missing, the data is treated as unavailable.
- `generated`: the catalog date, shown as `catalog YYYY-MM-DD`.
- `packs`: one entry per installed pack, with `id`, `name`, `severity`,
  `status` and `detail`; `About` also shows `cycle` and `notice`.

| `severity` | Colour | Means |
|---|---|---|
| `none` | green | Current. |
| `white` | off-white | Expiring soon, or missing. |
| `amber` | amber | Expired, or outside its window. |

The worst pack decides the `DATA` flag.

---

## `data_status`

<!-- generated:data_status -->

**Data Status** · palette category `system` · hidden from the palette, still loads in existing panels

How it reads and flies: [Data Status, Updates and Notices](Data-Status-Updates-and-Notices).

No options in the configurator beyond the ones every instrument takes.

<!-- /generated -->

pyEFIS adds this screen to every configuration that lacks it, and never uses
it as the flight screen: a panel whose default screen is Data Status, or is
not loaded, uses the Continue target or the first other screen instead. It
boots to this screen only on the ground; see
[Data Status, Updates and Notices](Data-Status-Updates-and-Notices). If it
fails to build, it is dropped and pyEFIS boots the flight screen. At start-up Continue is
pointed at the panel's default screen. Its options are set in YAML:

| Option | Default | What it does |
|---|---|---|
| `update_command` | `pyefis-data` | The updater **Update** runs; `~` is expanded. The shipped screen uses `~/.local/bin/pyefis-data`. |
| `continue_screen` | the default screen | Where **Continue** goes. |
| `about_screen` | `About` | Where **About** goes. |
| `status_path` | `~/.makerplane/pyefis/status.json` | The status file. |

The update flow, the notice prompt and the progress screen are described on
[Data Status, Updates and Notices](Data-Status-Updates-and-Notices#updating).
Behind it, **Update** runs the updater's `sources --json`, `catalog --json` and
`update --only <ids> --progress` (with `--source` and `--root` when chosen),
and re-runs with `--accept-notice` when you accept a data notice.

---

## `data_annunciation`

<!-- generated:data_annunciation -->

**Data Annunciation** · palette category `system`

How it reads and flies: [Data Status, Updates and Notices](Data-Status-Updates-and-Notices#the-data-flag).

No options in the configurator beyond the ones every instrument takes.

<!-- /generated -->

Hidden while every pack is current; white or amber otherwise. A touch shows
`target_screen` (`DataStatus` by default). It also takes `status_path`.

```yaml
- type: data_annunciation
  row: 2
  column: 2
  span: {rows: 5, columns: 18}
```

---

## `about`

<!-- generated:about -->

**About / System** · palette category `system` · hidden from the palette, still loads in existing panels

How it reads and flies: [Data Status, Updates and Notices](Data-Status-Updates-and-Notices#the-about-screen).

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `back_screen` | Back screen | `DataStatus` |  | screen the Back button returns to |

<!-- /generated -->

pyEFIS adds the About screen to every configuration that lacks it. It also
takes `status_path` and `ack_path` (the acknowledgment record, by default
`~/.local/state/makerplane/acknowledgments.jsonl`).

---

## `cas_window`

<!-- generated:cas_window -->

**CAS Window** · palette category `system`

FIX keys it reads by default: `CASMSG1`, `CASMSG2`, `CASMSG3`, `CASMSG4`, `CASMSG5`, `CASMSG6`, `CASMSG7`, `CASMSG8`, `CASMSG9`, `CASMSG10`, `CASMSG11`, `CASMSG12`, `CASCNT`, `CASTOP`, `CASSEQ`, `CASACK`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `lines` | Lines | `4` | 1 to 12, step 1 | message lines the window holds; past that the last line is +k, and a touch on it opens the full list |
| `warning_color` | Warning colour | `#ff0000` | colour | warning lines (red; AC 25.1322-1 reserves it) |
| `caution_color` | Caution colour | `#ffaa00` | colour | caution lines (amber; AC 25.1322-1 reserves it) |
| `advisory_color` | Advisory colour | `#ffffff` | colour | advisory lines (white, as G3X and SkyView) |
| `background_color` | Background colour | `#000000` | colour | the fill behind the lines while any is shown |
| `background_opacity` | Background opacity | `0.75` |  | 0 (clear) to 1 (opaque) |
| `status_path` | Updater status file | `~/.makerplane/pyefis/status.json` |  | the updater's status.json, read for CATALOG REFUSED |

<!-- /generated -->

The window shows the crew alerts that fix-gateway's `cas` plugin publishes, one
line per alert, in its level's colour, warnings at the top. A warning or
caution line is drawn in reverse video. A line flashes until it is
acknowledged, then stays steady. The span is divided into `lines` rows. With
more alerts than that, the last row reads `+k`, in the colour of the most
urgent alert it hides. With no alert the window draws nothing, and touches
pass through it to what is underneath.

A touch on the window acknowledges every line it shows, on every display.
With nothing left to acknowledge, a touch opens the full list. A touch on the
`+k` row always opens the full list.

**The full list** opens over the middle of the display. It holds up to 15
lines, plus a `+k NOT LISTED` row for any it cannot hold, and reads
`NO MESSAGES` when there are none. A touch acknowledges; a touch with nothing
to acknowledge closes it, and it closes itself after 20 seconds without a
touch.

**The display's own alerts.** Besides the gateway's list, every window,
marker and list adds these:

| Alert | Level | When |
|---|---|---|
| `GATEWAY LINK LOST` | warning | The [link watchdog](Customizing-Beyond-the-Configurator#the-data) has tripped. |
| `CAS FAIL` | caution | fix-gateway answers, but a `CAS*` key is missing, old, bad or failed, or `CASSEQ` has not been rewritten for 4.5 s. Not raised in the first 5 s after pyEFIS starts. |
| `CATALOG REFUSED` | advisory | The updater's status file has a pack whose status is `CATALOG REFUSED`. |

While `GATEWAY LINK LOST` or `CAS FAIL` shows, and for 2 s after it clears,
only these alerts are shown: the gateway's list is not drawn as current.
These alerts are acknowledged on this display only.

Every window and marker on a display shares one reading, so acknowledging on
one stops the flashing on the others. The first one built sets `status_path`
for the whole display; a different `status_path` on another is logged and
ignored.

If the `CAS*` keys are live and no screen carries a `cas_window` or
`cas_marker`, a white **CAS NOT SHOWN** box appears at the bottom centre of
every screen, and pyEFIS logs an error. A screen with neither, while others
have one, is only logged. Where to place them is an
[installation requirement](Designing-Your-Panel#installation-requirement-crew-alerts-in-your-primary-field-of-view).

```yaml
- type: cas_window
  row: 2
  column: 60
  span: {rows: 16, columns: 60}
  options:
    lines: 4
```

---

## `cas_marker`

<!-- generated:cas_marker -->

**CAS Marker** · palette category `system`

FIX keys it reads by default: `CASMSG1`, `CASMSG2`, `CASMSG3`, `CASMSG4`, `CASMSG5`, `CASMSG6`, `CASMSG7`, `CASMSG8`, `CASMSG9`, `CASMSG10`, `CASMSG11`, `CASMSG12`, `CASCNT`, `CASTOP`, `CASSEQ`, `CASACK`.

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `warning_color` | Warning colour | `#ff0000` | colour | warning lines (red; AC 25.1322-1 reserves it) |
| `caution_color` | Caution colour | `#ffaa00` | colour | caution lines (amber; AC 25.1322-1 reserves it) |
| `advisory_color` | Advisory colour | `#ffffff` | colour | advisory lines (white, as G3X and SkyView) |
| `background_color` | Background colour | `#000000` | colour | the fill behind the lines while any is shown |
| `background_opacity` | Background opacity | `0.75` |  | 0 (clear) to 1 (opaque) |
| `status_path` | Updater status file | `~/.makerplane/pyefis/status.json` |  | the updater's status.json, read for CATALOG REFUSED |

<!-- /generated -->

One tile that reads `WARNING`, `CAUTION` or `ADVISORY` for the highest level
active, in that level's colour. It flashes while any alert is unacknowledged
and is steady once all are. With no alert it draws nothing, and touches pass
through it. A touch opens the full list (see [`cas_window`](#cas_window)),
where the next touch acknowledges. It shows the same alerts as the window,
the display's own included. Every stock screen carries one; see
[Legacy](Legacy).

---

## `weston`

`weston` runs the Weston compositor with its X11 backend and embeds its window
in a screen region, so an Android app running under waydroid can show beside
the instruments. It runs only on Linux with X11.

<!-- generated:weston -->

**Weston** · palette category `system`

| Option | Configurator label | Default | Values | What it does |
|---|---|---|---|---|
| `socket` | Wayland socket | unset |  | weston -S socket name |
| `ini` | weston.ini | unset |  | path (under the config dir) to weston.ini |
| `command` | Command | unset |  | program to launch inside the compositor |
| `args` | Arguments | unset |  | arguments passed to the command |

<!-- /generated -->

```yaml
- type: weston
  row: 0
  column: 0
  span: {rows: 100, columns: 155}
  options:
    socket: pyefis-waydroid-1
    ini: weston.ini
    command: waydroid
    args: [show-full-ui]
```

- `ini` is relative to the main configuration directory; the shipped file is
  `config/weston.ini`.
- The compositor starts full-screen at the region's size in pixels, worked out
  from the span.
- `command` and `args` must be present, but the widget does not start the app;
  start it some other way on the device.
- After starting Weston it looks for the "Weston Compositor" window about 15
  times, 70 ms apart. If it never appears, nothing is embedded.
- Closing the screen stops Weston.
- It reads no FIX keys and is not on the knob.
