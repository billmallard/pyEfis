# Described Instruments

A described instrument is an instrument you write yourself, as one YAML file
that says what to draw and which FIX keys to read. You upload the file in the
configurator, place the instrument on a screen like any other, and the device
receives the file with your panel. pyEFIS draws it. There is no Python to
write and no pyEFIS release to wait for: a new look reaches the glass with the
next pull.

![The worked example, a round oil pressure dial, on the Beelink bench. Left to right: live (62 psi), bad, past the key's high warning limit (95 psi), failed, old](../images/described/device_states.png)

The file only draws. It cannot write a key, take a touch or a knob turn, or
load anything from outside itself, and it cannot choose when to show red or
amber: those come from the key's own limits. The rules are checked before the
file is accepted, in the configurator and again on the device, and a file that
breaks one is refused whole, never drawn in part.

On this page:

- [The worked example, section by section](#the-worked-example-section-by-section)
- [The safety rules](#the-safety-rules)
- [Upload, preview and deliver](#upload-preview-and-deliver)
- [When a file is refused](#when-a-file-is-refused)
- [Writing your own](#writing-your-own)
- [Licensing your file](#licensing-your-file)

The full grammar, with every field and rule, is the
[instrument description specification](https://github.com/billmallard/pyEfis/blob/dev/docs/instrument_description_spec.md).
Working examples are in
[`conformance/instrument_description/valid/`](https://github.com/billmallard/pyEfis/tree/dev/conformance/instrument_description/valid).

## The worked example, section by section

[`oil_pressure_dial.yaml`](https://github.com/billmallard/pyEfis/blob/dev/conformance/instrument_description/valid/oil_pressure_dial.yaml)
is a vintage round oil pressure dial. It is the picture at the top of this
page, and it is a good file to start from.

### The header

```yaml
format: makerplane.instrument/1
type: user.oil_press_dial
label: Oil pressure (round dial)
category: engine
family: scale_gauge
author: Example Builder
```

| Field | Required | Means |
|---|---|---|
| `format` | yes | Exactly `makerplane.instrument/1`. Any other version is refused. |
| `type` | yes | The name screens use, `user.` and then lower-case letters, digits and `_`, starting with a letter, at most 48 characters. |
| `label` | yes | The name in the configurator's palette, at most 48 characters. |
| `category` | no | The palette group on the device. The configurator lists every uploaded file under **described**. |
| `family` | yes | `scale_gauge`, the only family so far. The family owns how failed, old and bad data look. |
| `author`, `license` | no | Literal text. See [Licensing your file](#licensing-your-file). |

### Options

```yaml
options:
  - {name: dbkey, kind: fixkey, default: OILP1, label: Oil pressure key}
  - {name: show_readout, kind: boolean, default: true, label: Digital readout}
  - {name: show_bands, kind: boolean, default: true, label: Limit arcs}
  - {name: face_color, kind: color, default: surface.base, token: surface.base, label: Face}
  - {name: marking_color, kind: color, default: ink.primary, token: ink.primary, label: Markings}
```

Options are what the builder sets in the configurator's **Properties** panel
for each instance. Each needs a `name`, a `kind` and a `default`, and may
carry a `label` (what the panel calls it). There are three kinds:

| Kind | Default | Used for |
|---|---|---|
| `fixkey` | a FIX key name, such as `OILP1` | The keys the instrument reads. This is the only way a file names a key, and only as a default: the builder can bind another key. |
| `boolean` | `true` or `false` | A switch for `visible_if`, to show or hide an element. |
| `color` | a colour token or `#rrggbb` | A colour the builder can change. `token` names the theme token it follows. |

At most 32 options. An option may not be called `font_family` or
`font_percent` (every instrument already has those), `touch_edit`, or start
with `encoder_` (those would make it an input).

### Inputs

```yaml
inputs:
  value: {option: dbkey}
```

One entry per value the drawing reads, 1 to 8 of them. Each names a `fixkey`
option, so every key the instrument reads is one the builder can see and
rebind.

### Canvas

```yaml
canvas: {width: 200, height: 200}
```

The file's own coordinate space, each side up to 2000. Every position and
size in the file is in these units. On the screen the canvas is scaled
uniformly to fit the instrument's span and centred in it, so a 200 by 200
dial in a tall span stays round.

### Scale

```yaml
scale:
  input: value
  range: {from: aux.Min, to: aux.Max}
  angle: {start: -135, sweep: 270}
  clamp: true
```

The scale maps a value to a place on the drawing.

- `input` is the input the scale, its bands and its ticks follow.
- `range` is the value at each end. Each end is a number, or `aux.Min` /
  `aux.Max`: the key's own range in fix-gateway (its `Min` and `Max` aux
  values, or the database's `min` and `max` when it has none). With
  `aux.Min` and `aux.Max` the dial cannot disagree with the gateway.
- `angle` makes a round scale: `start` and `sweep` in degrees clockwise from
  12 o'clock, about `center` (default: the canvas centre). Here the scale
  runs from 7:30 round to 4:30.
- `axis: {x1, y1, x2, y2}` makes a bar instead, `from` at the first point and
  `to` at the second. A scale has `angle` or `axis`, not both.
- `clamp: true` pins a value past either end at the end stop.

The mapping is a straight line from `from` to `to`. Many steam airspeed
faces are printed with uneven spacing, so a straight line puts the pointer
beside the painted numbers. `points` makes the scale follow the face instead:

```yaml
scale:
  input: value
  range: {from: 40, to: 240}
  angle: {start: 25.14, sweep: 307.86}
  clamp: true
  points: [[40, 0], [60, 0.07393], [80, 0.17349], [100, 0.28178], ...]
```

- Each point is `[value, position]`. The position is a fraction of the
  scale: 0 at `start` (or the axis's first point), 1 at `start + sweep` (or
  the second point). For a round face, measure each numeral's angle and
  write `(angle - start) / sweep`.
- The mapping is a straight line between neighbouring points. Bands, ticks,
  labels, the pointer and the fill bar all follow it.
- 2 to 32 points. Values and positions must both go up, and each position
  is between 0 and 1.
- Past the first or last point the end segment carries on, unless `clamp`
  pins the value to the range first.
- `range` still sets the ends of the bands and ticks and where `clamp` stops.
  Let it match the printed scale.

If either end of the range is missing, or both are equal, the instrument
draws no bands, ticks, labels, pointer or fill bar; a readout still shows.

### Draw

`draw` is a list of 1 to 256 elements, drawn back to front. Each element is
one primitive. The oil dial uses these, in order:

```yaml
- circle: {cx: 100, cy: 100, r: 97, fill: face_color, stroke: line.border, width: 2}
```

The face. Static shapes take literal numbers only.

```yaml
- bands: {r: 86, width: 9, visible_if: show_bands}
```

The limit arcs. The file gives only where they go (`r`) and how thick
(`width`). Where each arc starts and stops, and its colour, come from the
key's `lowAlarm`, `lowWarn`, `highWarn` and `highAlarm` limits: red beyond
an alarm limit, amber between alarm and warning, green between the warning
limits. A limit the key does not carry draws no arc, and a key with none draws
no bands. `visible_if: show_bands` hides them when the builder clears **Limit
arcs**.

```yaml
- ticks: {r: 94, every: 10, length: 7, width: 1.5, stroke: marking_color}
- ticks: {r: 94, every: 50, length: 14, width: 3, stroke: marking_color}
- tick_labels: {r: 64, every: 50, font: DejaVu Sans Condensed, size: 15, fill: marking_color}
```

Graduations every `every` value units across the range, ends included. A
tick runs from `r` inward by `length`. Labels are centred at radius `r` and
printed with `decimals` places (default 0).

```yaml
- text: {x: 100, y: 136, text: OIL PSI, font: DejaVu Sans Condensed, size: 12, fill: ink.secondary, anchor: middle, role: label}
```

A caption. `y` is the baseline, `anchor` is `start`, `middle` or `end`.
`role: label` marks it as the instrument's caption, which turns red when the
key annunciates.

```yaml
- pointer:
    pivot: {x: 100, y: 100}
    shape: [[-3.5, 14], [0, -82], [3.5, 14]]
    fill: marking_color
- circle: {cx: 100, cy: 100, r: 7, fill: line.border}
```

The needle, as a polygon in its own frame: pivot at the origin, pointing at
12 o'clock. It is rotated to the value's angle and moved to `pivot`. The
small circle after it is the hub, drawn on top.

```yaml
- readout: {x: 100, y: 172, mask: "000", font: DejaVu Sans Condensed, size: 20, fill: band, anchor: middle, visible_if: show_readout}
```

The digital value. `mask` is the digit mask (`000` is three digits, zero
padded; `00.0` is one decimal). `fill: band` is the family's value colour:
white normally, amber past a warning limit, red past an alarm limit.

The full list of primitives:

| Primitive | Required fields | Others | Notes |
|---|---|---|---|
| `circle` | `cx`, `cy`, `r` | `fill`, `stroke`, `width` | |
| `rect` | `x`, `y`, `w`, `h` | `rx`, `fill`, `stroke`, `width` | |
| `line` | `x1`, `y1`, `x2`, `y2`, `stroke` | `width`, `dash` | |
| `polyline` | `points`, `stroke` | `width`, `dash` | 2 to 64 points |
| `polygon` | `points` | `fill`, `stroke`, `width` | 3 to 64 points |
| `arc` | `cx`, `cy`, `r`, `start`, `sweep`, `stroke` | `width`, `dash` | angles as in `scale.angle` |
| `curve` | `d` | `fill`, `stroke`, `width`, `dash`, `cap`, `join`, `fill_rule` | a path; see [Curves](#curves) |
| `text` | `x`, `y`, `text`, `size` | `font`, `fill`, `anchor`, `weight`, `box`, `role` | `box: true` frames it; `weight` is `normal` or `bold` |
| `group` | `draw` | `translate`, `rotate` | at most 4 deep |
| `bands` | `width` | `r` or `offset` | the limit arcs or bars |
| `ticks` | `every`, `length`, `stroke` | `r` or `offset`, `width` | |
| `tick_labels` | `every`, `size` | `r` or `offset`, `decimals`, `font`, `fill` | |
| `pointer` | `shape` | `pivot`, `input`, `fill`, `stroke`, `width` | follows the value |
| `fill_bar` | `width` | `input`, `fill` | follows the value; bar scales only |
| `readout` | `x`, `y`, `mask`, `size` | `input`, `decimals`, `font`, `fill`, `anchor` | follows the value |

- On a round scale, `bands`, `ticks` and `tick_labels` take `r` and a
  `pointer` needs `pivot`. On a bar they take `offset`, the distance from the
  axis (positive is below a left-to-right axis), and the pointer slides along
  it. The wrong one is refused.
- `pointer`, `fill_bar` and `readout` follow the scale's input unless they
  name another `input`.
- Any element may carry `visible_if: <boolean option>`.
- `font` is one of `DejaVu Sans Condensed`, `DejaVu Sans`, `DejaVu Sans Mono`,
  `B612`, `Inter`, `Roboto` or `Open Sans`. Without it, the instrument's
  **Font family** applies.

A colour (`fill`, `stroke`) is a colour token (`ink.primary`, `line.border`,
`surface.base`; see [Colours](Customizing-Beyond-the-Configurator#colours)),
the name of one of the file's `color` options, a literal `#rrggbb`, or `band`
on a `pointer`, `fill_bar` or `readout`.

### Curves

```yaml
- curve: {d: "M 15 70 C 5 40 25 10 50 10 C 75 10 95 40 85 70", stroke: ink.secondary, width: 2}
```

`d` is path data in a fixed form. It starts with `M x y`, then any of
`M x y`, `L x y`, `Q x1 y1 x y`, `C x1 y1 x2 y2 x y` and `Z`. Commands are
capital letters with absolute coordinates, separated by single spaces. Each
number has at most five digits before the point and two after. Anything
else, such as lower-case commands, commas, `H`, `V` or `A`, is refused.

- `cap` is `butt` (the default), `round` or `square`. `join` is `miter` (the
  default), `round` or `bevel`. `fill_rule` is `nonzero` (the default) or
  `evenodd`.
- A curve may be used in `draw`, `on_fail` and `art`. `M` and `L` are one
  point, `Q` two and `C` three. A curve has at most 4096 points, and the file
  at most 16384.

### on_fail

```yaml
on_fail:
  - text: {x: 100, y: 66, text: "OFF", font: DejaVu Sans Condensed, size: 18, fill: state.warning, anchor: middle, box: true}
```

Up to 32 static elements drawn only when an input is failed or old, on top of
the family's own fail look. Here it adds the red boxed `OFF` flag an
instrument of this vintage showed on a dead source. Because this layer only
appears on failure, it may use any colour, red included. `"OFF"` is quoted:
unquoted, YAML reads `OFF`, `ON`, `YES` and `NO` as true or false, and the
file is refused.

### Art

The oil dial has no `art`. `art` is an optional static picture drawn beneath
everything in `draw`, such as a face, a bezel or printed numerals. pyEFIS draws
it once for each size of the instrument and reuses it every frame.

```yaml
art:
  visible_if: show_art
  gradients:
    bezel: {radial: [100, 100, 98], stops: [[0, "#3a3a3a"], [0.85, "#202020"], [1, "#7a7a7a"]]}
  draw:
    - circle: {cx: 100, cy: 100, r: 98, fill: gradient.bezel}
    - text: {x: 100, y: 75, text: OIL PSI, size: 14, fill: "#ffffff", anchor: middle, weight: bold}
```

- `draw` is 1 to 1024 elements, back to front. They do not count towards the
  256. They may be `curve`, `circle`, `rect`, `line`, `polyline`, `polygon`,
  `arc` and `text`. There is no `group` and nothing that follows a value.
- Art colours are literal: `#rrggbb`, or `#rrggbbaa` where the last two digits
  are the opacity. They are never a token or an option, so a theme never
  recolours the art. Red and amber are refused here too, gradient stops
  included. A `text` in art needs a `fill`.
- `fill` and `stroke` on a `curve`, `circle`, `rect` or `polygon` may be
  `gradient.<name>`, one of `gradients`.
- `gradients` holds at most 32. Each has `linear: [x1, y1, x2, y2]` or
  `radial: [cx, cy, r]`, and 2 to 16 `stops`. A stop is `[offset, colour]`,
  with offsets from 0 to 1 in ascending order. An optional
  `matrix: [a, b, c, d, e, f]` maps the gradient onto the canvas, as in SVG.
- `visible_if` on `art` hides the whole picture. Art elements take no
  `visible_if` of their own.
- `source` (`name`, `sha256`, `converter`) records where the art came from.
  pyEFIS never reads it.
- A file with `art` may be up to 256 KiB.

A full example is
[`art_face.yaml`](https://github.com/billmallard/pyEfis/blob/dev/conformance/instrument_description/valid/art_face.yaml).

## The safety rules

A described instrument goes on a panel someone flies behind, written by
someone who is not a pyEFIS developer. The rules make sure the worst a bad
file can do is look wrong on the ground, in the configurator, where you can
see it.

| Rule | What it means for your file | Why |
|---|---|---|
| **Draw only** | No field takes an expression or a calculation. Numbers are numbers, strings are literal, and `visible_if` names a boolean option, nothing more. | A file that can compute can be wrong in ways nobody can see from reading it. Anything that needs computing belongs in fix-gateway as a FIX key. |
| **Never writes a key** | There is no action, event, button, knob or write vocabulary at all. | The instrument cannot change the aircraft's data, only show it. |
| **Reads only declared keys** | Every input reads a `fixkey` option, and every `input` names a declared input. | Every key it reads is visible to the builder in the Properties panel, and can be rebound. |
| **Nothing from outside** | No URL, include, image or font file. | The file is the whole instrument; it never fetches anything on the device. |
| **Bounded size** | At most 64 KiB (256 KiB with `art`), 256 elements in `draw` and `on_fail` together, 64 points per shape, 32 characters per text, 4 levels of group, and no YAML aliases. A curve has at most 4096 points, and the file at most 16384. The drawing cost is at most 16 for the part of `draw` and `on_fail` drawn every frame, 144 for the rest of them, and 256 for `art` (see [Drawing cost](#drawing-cost)). On the glass, at most 128 ticks or labels per element and 4096 drawing operations. | A file cannot slow the display down. |
| **Red and amber come from the key** | Outside `on_fail`, red and amber are refused: the `state.warning` and `state.caution` tokens, a colour option defaulting to them, and any literal from red through orange to amber, browns included. Yellow (`#ffff00`), magenta and pale pink are allowed. | On the glass red and amber mean "this value is past its limit". Only the key's limits, set in the [aircraft parameters](Designing-Your-Panel#aircraft-parameters), may say that: through `bands`, and through `fill: band`. |
| **The fail look is the family's** | No field addresses failed, old or bad data. `on_fail` may only add static elements. | A failed sensor must look failed on every gauge, the same way, whoever wrote it. |
| **Text is text** | Text is at most 32 characters with no `<`, `>`, `&` or control characters. | It is drawn as written, never interpreted as markup. |
| **Versioned and named** | `format` must be `makerplane.instrument/1` and `family` a known one. `type` must start with `user.`, and the part after it may not match a type pyEFIS ships, in any case. | A file written for a later version is refused, never half-understood. A file can never replace a shipped instrument. |

The colour rule holds on the glass too. If a builder sets a colour option to
red or amber in the configurator, or a theme makes a token red or amber, the
device uses the file's default or the token's built-in value instead. The option
case is logged.

### Drawing cost

The check adds up what each element costs to draw, without drawing it. Of
`draw` and `on_fail`, taken in paint order, the elements from the first
`pointer`, `fill_bar` or `readout` to the last one are drawn every frame. The
elements before and after that run are drawn once and kept, and drawn again
only when the size, options, theme, or an input's failed, old, annunciate or
aux values change. The check refuses the file under B5 when the every-frame
run costs more than 16, the kept elements more than 144, or `art` more than
256. Long outlines, wide strokes, dashes, dense paths and text all cost more.
So keep static marks such as ticks, labels and bands out of the run: put them
before the first value-bound element or after the last.

- Every element counts, whether `visible_if` shows it or not.
- `ticks` and `tick_labels` count each mark. With a range of `aux.Min` and
  `aux.Max` the check cannot know the range, so each of those elements counts
  as 128 marks. A literal range costs only the marks it draws.

The refusal gives the cost:

    my_dial.yaml: REFUSED B5 draw: drawing cost 20.4 canvas sides each frame (from the first value-bound element to the last), at most 16
    my_dial.yaml: REFUSED B5 draw: drawing cost 150.2 canvas sides once per cache key (draw and on_fail outside the value-bound run), at most 144

What the family draws in each state, whatever the file says:

| State | The instrument shows |
|---|---|
| live | The value, its pointer and readout in their declared colours, `band` coloured by the key's limits. |
| bad | The last value kept, with the pointer and readout in amber. |
| failed or old | No pointer and no fill bar; the readout's place shows a red `XXX`; the bands dimmed; the `on_fail` layer drawn. A key missing from the database counts as failed. |
| annunciate | The readout and any `role: label` text in red, unless the value is failed or old. |

The picture at the top of this page shows these states on the device.

What the rules cannot catch is a correct file configured wrong: a dial
captioned for oil pressure bound to oil temperature, or painted numbers that
disagree with the range. Check your instrument against a known value before
you fly it.

## Upload, preview and deliver

### Upload

In the configurator's Panel Editor ([Designing Your Panel](Designing-Your-Panel)),
press **Add instrument file...** at the top of the palette and pick your
`.yaml` file. It is checked against the rules above at once. A valid file
appears in the palette under **described**, drawn by the same evaluator the
device uses.

![The palette with two uploaded files under described: the manifold pressure dial below and the oil pressure dial](../images/described/configurator_palette.png)

### Place and preview

Drag it onto a screen and size it like any instrument. The **Properties**
panel lists the file's own options under their labels, after the common
**Font family** and **Font size**. **Preview as** shows the instrument
**Live**, **Bad**, **Old** or **Failed** against a sample key (62 on a range
of 0 to 100, limits 10, 25, 80 and 95). The device draws your key's real
range and limits.

![Properties of the oil dial: its key, Digital readout, Limit arcs, Face and Markings options, and Preview as](../images/described/configurator_properties.png)

![The oil dial in the editor, previewed live, bad, old and failed](../images/described/configurator_preview_states.png)

### Save and pull

**Save** sends the file with the design. The server checks it again and
refuses the save if it breaks a rule. The file is stored with that version of
the panel, so it is there when you open the design again. If the design uses
a `user.` type whose file is not loaded on the page, the save is refused:
`Not saved: no description file for <type>. Add the file with "Add instrument file...", or remove the instrument.`

On the device, `pyefis-data config-pull` (or the pull at boot) installs the
panel as usual ([Setting Up a Device](Setting-Up-a-Device#5-pull-your-panel)).
Each described instrument the panel uses is written to
`instruments/managed_<type>.yaml` in `~/makerplane/pyefis/config`, and pyEFIS
restarts and loads it. A `managed_*.yaml` the panel no longer uses is
removed. The files are backed up and rolled back with the rest of the panel.
How the file travels is on the makerplane-data wiki,
[Pairing and Config Delivery](https://github.com/billmallard/makerplane-data/wiki/Pairing-and-Config-Delivery).

### Without the configurator

pyEFIS reads every `*.yaml` in the `instruments/` folder of its configuration
directory once at start-up, before it builds any screen. You can copy a file
there by hand: give it a name that does not start with `managed_`, and
config-pull will never touch it. A screen places it by its type:

```yaml
- type: user.oil_press_dial
  row: 10
  column: 0
  span: {rows: 30, columns: 30}
  options:
    dbkey: OILP2          # an option the description declares
```

Each option the file declares is set from the screen's `options:`, with the
file's `default` when the screen leaves it out. More on screen files is in
[Customizing Beyond the Configurator](Customizing-Beyond-the-Configurator#screen-files).

### Check a file on your own machine

From a pyEFIS checkout:

```bash
python -m pyefis.editor.instrument_description my_dial.yaml
```

It prints `my_dial.yaml: OK` and exits 0, or prints each refusal and exits 1:

```
map_dial.yaml: REFUSED B6 draw[5].text.fill: #ff3300 is red or amber; outside on_fail, red and amber come only from the key's limits (bands, or fill: band)
```

The check that your type does not shadow a shipped one needs PyQt6. Without
it, export the editor schema first and pass it in:

```bash
python -m pyefis.editor.schema -o schema.json
python -m pyefis.editor.instrument_description --shipped-types-from schema.json my_dial.yaml
```

To see the drawing the device will make, render it offscreen:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python tools/render_description.py my_dial.yaml \
    --value 24 --flags live --aux Min=10,Max=35,highWarn=29,highAlarm=30 -o live.png
```

`--flags` is `live`, `old`, `bad`, `fail` or `annunciate`; `--aux` sets the
key's range and limits; `--span` sets the size (default `300x300`);
`--option name=value` sets an instance option.

## When a file is refused

Every refusal names one rule and the place in the file. In the configurator
it appears under **Add instrument file...**, and the file is not added:

![A file refused on upload: a literal orange caption, refused under B6](../images/described/configurator_refused.png)

The rule ids in the message are the specification's: `S1` for a malformed
file (a missing field, a wrong type, `r` on a bar), and `B1` to `B9` for the
safety rules above, in the order of that table.

On the device a refused file is never drawn in part. The instrument shows
`INVALID INSTRUMENT` in a grey dashed box with its type and the rule it broke,
the log names every refusal, and the rest of the screen loads normally:

![The INVALID INSTRUMENT placeholder for a file refused under B6](../images/described/invalid_placeholder.png)

The same placeholder appears when:

- a screen names a `user.` type that no file provides;
- the file's `type` does not start with `user.` (it is then registered as
  `user.` plus the file name), or names a type pyEFIS ships;
- two files declare the same type (both are refused);
- the description cannot be drawn at run time.

## Writing your own

Start from the oil dial and change one section at a time, checking the file
as you go. This manifold pressure dial is the oil dial reworked:

![The manifold pressure dial rendered by pyEFIS. Left to right: 24 inHg, 29.5 inHg (past the high warning limit), bad, failed. Key limits Min 10, Max 35, highWarn 29, highAlarm 30](../images/described/map_dial_states.png)

```yaml
format: makerplane.instrument/1
type: user.map_dial
label: Manifold pressure (round dial)
category: engine
family: scale_gauge
author: Your Name
license: CC0-1.0

options:
  - {name: dbkey, kind: fixkey, default: MAP1, label: Manifold pressure key}
  - {name: show_bands, kind: boolean, default: true, label: Limit arcs}

inputs:
  map: {option: dbkey}

canvas: {width: 200, height: 200}

scale:
  input: map
  range: {from: 10, to: 35}
  angle: {start: -120, sweep: 240}
  clamp: true

draw:
  - circle: {cx: 100, cy: 100, r: 97, fill: surface.base, stroke: line.border, width: 2}
  - bands: {r: 86, width: 8, visible_if: show_bands}
  - ticks: {r: 94, every: 1, length: 6, width: 1.5, stroke: ink.primary}
  - ticks: {r: 94, every: 5, length: 14, width: 3, stroke: ink.primary}
  - tick_labels: {r: 66, every: 5, size: 16, fill: ink.primary}
  - text: {x: 100, y: 130, text: MAP, size: 13, fill: ink.secondary, anchor: middle, role: label}
  - text: {x: 100, y: 146, text: IN HG, size: 10, fill: ink.muted, anchor: middle}
  - pointer:
      pivot: {x: 100, y: 100}
      shape: [[-4, 12], [0, -84], [4, 12]]
      fill: ink.primary
  - circle: {cx: 100, cy: 100, r: 7, fill: line.border}
  - readout: {x: 100, y: 178, mask: "00.0", decimals: 1, size: 20, fill: band, anchor: middle}
```

What changed, and why:

- **The key.** `MAP1` is the default; the builder can bind another.
- **A fixed range.** `range: {from: 10, to: 35}` uses literal numbers, so the
  dial always shows 10 to 35 inHg whatever the key's own range. The bands
  still come from the key's limits, clipped to this range. Use `aux.Min` and
  `aux.Max` instead when you want the dial to follow the gateway.
- **The sweep.** 240 degrees, from 8 o'clock to 4 o'clock.
- **Graduations** every 1 inHg, major every 5, labelled every 5.
- **One decimal.** The readout mask `00.0` with `decimals: 1`.
- **No colour options** and no `on_fail`: the family's fail look (red `XXX`,
  no pointer, dimmed arcs) is enough for this dial.

Other ideas, and what to reach for:

- **CHT or EGT dial.** The same shape on `CHTMAX1` or `EGTMAX1` (the hottest
  cylinder), or on one cylinder's key, such as `CHT11`.
- **Several needles on one dial.** Up to 8 inputs. Give each extra `pointer`
  and `readout` its own `input`; the bands and ticks follow the scale's
  input. Use a different shape or colour per needle (not red or amber).
  `on_fail` appears when any input fails.
- **A bar.** Replace `angle` with `axis: {x1, y1, x2, y2}`, use `offset`
  instead of `r`, and add a `fill_bar`. The example
  [`horizontal_bar.yaml`](https://github.com/billmallard/pyEfis/blob/dev/conformance/instrument_description/valid/horizontal_bar.yaml)
  is a fuel quantity bar.
- **A framed readout.** `text` with `box: true` draws a frame round it in the
  text's colour.

**The families.** Version 1 has one family, `scale_gauge`: one value scale,
round (`angle`) or straight (`axis`), with bands, ticks, labels, pointers,
fill bars, readouts and static shapes around it. Every instrument above is
built from that. Tapes, lamp panels and other families are not in version 1;
a file naming one is refused.

## Licensing your file

The file is yours. `license` is an optional field for an SPDX licence
identifier, such as `CC0-1.0`, `CC-BY-4.0` or `MIT` (letters, digits, `.`,
`+` and `-`, at most 48 characters), and `author` is for your name. pyEFIS and
the configurator do not read either field when drawing. They are there so
that a file you share carries its terms with it. If you publish a file for
others to use, name a licence; without one, others have no clear right to
copy it.

The examples in the pyEFIS repository have no `license` field: they are part
of pyEFIS and carry the repository's licence.
