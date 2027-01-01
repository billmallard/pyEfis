# Instrument description -- `makerplane.instrument/1`

Status: **contract, version 1.** INS8 (AER-6685), from the study
`briefs/instrument_description_study.md` (maos-workspace, INS7). pyEfis evaluates and paints a
description (INS9, AER-6958, sections 7 and 12); the configurator's evaluator is INS10
(makerplane-data). This document, the two schemas and the corpus are what both build to.

A description is one YAML file that draws one instrument. It is **draw-only**: no field takes an
expression, and nothing in it can write a key, take input or fetch a resource. Every rule below
is checked without running the file.

| Part | Where |
|---|---|
| Description schema (JSON Schema 2020-12) | `src/pyefis/editor/instrument_description.schema.json` |
| Display-list schema | `src/pyefis/editor/instrument_display_list.schema.json` |
| Validator and CLI | `src/pyefis/editor/instrument_description.py` |
| Conformance corpus | `conformance/instrument_description/` (`manifest.json` lists every case) |
| Evaluator (Qt-free) and painter | `src/pyefis/instruments/described/evaluate.py`, `paint.py` |
| Loader, widget and placeholder | `src/pyefis/instruments/described/loader.py`, `widget.py` |
| Tests | `tests/editor/test_instrument_description.py`, `tests/instruments/described/` |
| Static art from an SVG face (proposed, INS12; not built) | `docs/instrument_art_spec.md` |

The first valid case is the study's worked example,
`conformance/instrument_description/valid/oil_pressure_dial.yaml`, commented line by line.

## 1. Why the file only draws

Every popular declarative graphics format grew an expression language, and then it was no
longer declarative (study section 3). Draw-only holds only if the schema has no field that
takes an expression. The split follows ARINC 661: fix-gateway is the user application and owns
all logic, the interpreter is the display system and draws, and the description is the
definition file. A fact the drawing needs that an engine computes is a FIX key, never a field
here (the engine-state-on-bus rule).

## 2. The file

Fields at the top level, all closed (`additionalProperties: false` at every level):

| Field | Required | Meaning |
|---|---|---|
| `format` | yes | `makerplane.instrument/1`, exactly (B9) |
| `type` | yes | `user.<name>`, lower case, digits and `_`. The local name may not equal a shipped type's, ignoring case (B9) |
| `label` | yes | the palette label, literal text, at most 48 characters (B8) |
| `category` | no | the palette group, a name |
| `family` | yes | `scale_gauge`, the only family of version 1. The family owns the quality look (section 6) |
| `author`, `license` | no | literal text; `license` an SPDX-style id |
| `options` | no | at most 32 option declarations (below) |
| `inputs` | yes | 1 to 8 named inputs, each `{option: <fixkey option>}` (B3) |
| `canvas` | yes | `{width, height}`, the file's coordinate space, each up to 2000 |
| `scale` | yes | the value mapping (below) |
| `draw` | yes | 1 to 256 elements, back to front |
| `on_fail` | no | up to 32 static elements, drawn in addition to the family's fail look (B7) |

**Options** use the `InstrumentSpec` `Prop` vocabulary, so the configurator builds the
properties panel as it does for a shipped type. Version 1 has three kinds; each needs `name`,
`kind` and `default`, and may carry `label`:

- `fixkey`: a FIX key name (`OILP1`). The only way a file names a key, and only as a default
  the installer can rebind.
- `boolean`: a static switch for `visible_if`.
- `color`: a token or `#rrggbb` default, plus an optional `token` (the theme token it reads,
  as `Prop.token`).

Other `Prop` kinds (number, enum, string, aircraft_ref) are not in version 1; nothing in the
drawing could read them. An option may not be named `font_family` or `font_percent` (the
screen builder's common options, S1), nor `touch_edit` or `encoder_*` (they make the instrument
an input target, B2).

**Scale.** `input` names an input. `range: {from, to}`, each a number or `aux.Min` / `aux.Max`
(the key's own limits from fix-gateway). Exactly one of:
- `angle: {start, sweep, center}` -- a round scale, degrees clockwise from 12 o'clock, about
  `center` (default: the canvas centre);
- `axis: {x1, y1, x2, y2}` -- a bar, `from` at the first point and `to` at the second.

`clamp: true` pins a value past the range at the end stop.

`points` (optional, INS17): 2 to 32 `[value, position]` pairs that make the mapping
piecewise-linear, so it can follow a face printed with uneven spacing (section 7, The mapping).
The position is a **fraction of the scale**: 0 at `start` or the axis's first point, 1 at
`start + sweep` or the second point. Values and positions are both strictly ascending, and each
position is within 0 to 1 (S1). Without `points` the mapping is the straight line over `range`,
exactly as before.
- **Why a fraction and not an angle.** An angle list on a round scale would restate `start`
  and `sweep`, and could disagree with them. With a fraction, `start` and `sweep` keep one
  meaning (the arc the scale is drawn on), and both scale kinds read the points the same way.
  A builder measuring a face writes `(angle - start) / sweep`.

**Elements.** Each element is an object with exactly one key, the primitive's name.

| Primitive | Fields (required in bold) | Notes |
|---|---|---|
| `circle` | **cx, cy, r**, fill, stroke, width | |
| `rect` | **x, y, w, h**, rx, fill, stroke, width | |
| `line` | **x1, y1, x2, y2, stroke**, width, dash | |
| `polyline` | **points, stroke**, width, dash | 2 to 64 points |
| `polygon` | **points**, fill, stroke, width | 3 to 64 points |
| `arc` | **cx, cy, r, start, sweep, stroke**, width, dash | a stroked arc, angles as `scale.angle` |
| `text` | **x, y, text, size**, font, fill, anchor, box, role | `box` draws a frame round it; `role: label` marks the caption the family turns red on annunciate |
| `group` | **draw**, translate, rotate | at most 4 groups deep |
| `bands` | **width**, r or offset | the limit arcs or bars (section 6) |
| `ticks` | **every, length, stroke**, r or offset, width | graduations every `every` value units |
| `tick_labels` | **every, size**, r or offset, decimals, font, fill | |
| `pointer` | **shape**, pivot, input, fill, stroke, width | value-bound |
| `fill_bar` | **width**, input, fill | value-bound, axis scales only |
| `readout` | **x, y, mask, size**, input, decimals, font, fill, anchor | value-bound; `mask` is the `value_text` digit mask |

- On an angle scale, `bands`, `ticks` and `tick_labels` are placed by `r`, the radius about
  the scale's `center`, and a `pointer` needs `pivot`. On an axis scale they are placed by
  `offset`, the perpendicular distance from the axis, and the pointer moves along it. The wrong
  one is refused (S1).
- `pointer`, `fill_bar` and `readout` read `scale.input` unless they name another `input`.
- Any element may carry `visible_if: <boolean option>`: a static option name, nothing else (B1).
- `font` is one of the shipped font families (`DejaVu Sans Condensed`, `DejaVu Sans`,
  `DejaVu Sans Mono`, `B612`, `Inter`, `Roboto`, `Open Sans`). No font files (B4). Absent, the
  instrument's `font_family` applies.
- `text` is a literal string of at most 32 characters, with no `<`, `>`, `&` or control
  characters (B8). Quote `"OFF"`, `"ON"`, `"YES"` and `"NO"`: unquoted, YAML reads them as
  booleans and the file is refused (S1).
- All numbers are literals. A string where a number belongs is refused as an expression (B1).

## 3. Colours

A colour field (`fill`, `stroke`) takes one of:
- a style-contract token (`ink.primary`, `line.border`; `pyefis.screens.color_tokens.TOKENS`);
- the name of one of the file's own `color` options;
- a literal `#rrggbb`;
- `band`, the family's value colour (section 6), on `pointer`, `fill_bar` and `readout` only.

Anything else is refused (B1). **Red and amber are the key's, not the file's** (B6, Bill,
2026-11-26, packet AER-6670). Outside `on_fail`, a colour is refused when it is
`state.warning` or `state.caution`, a colour option whose default or token is one of those, or a
literal in the red-to-amber window: hue at or below 50 degrees or at or above 335, saturation
at least 0.5, value at least 0.35. `#ff0000` and `#ffaa00` are inside, and so are browns and
dark oranges (`#a0522d`, `#cc6600`). `#ffff00` (yellow, hue 60), magenta, pale pink and
near-black red are outside. The `on_fail` layer is drawn only when the key is failed or old, so
it may use any colour.

## 4. The rules

Every refusal names one rule id. A file is valid when it has no refusal.

| Id | Rule | Enforced by | Cases (`invalid/`) |
|---|---|---|---|
| S1 | **Well-formed.** Required fields, types, value sets, one document, UTF-8, no duplicate field, placement that fits the scale kind. A shape check, not a safety rule | schema keywords not attributed elsewhere; `_check_s1`; the parser's duplicate-field check | `s1_*` |
| B1 | **No expressions.** Every string is a literal, a token, a closed source name (`aux.Min`, `aux.Max`) or a declared option of the right kind | the closure (`additionalProperties: false`); `x-rule: B1` keywords; `_check_b1` | `b1_*` |
| B2 | **No command.** No action, event, write or knob vocabulary | the closure, named by `CLOSURE_VOCABULARY["B2"]`; `_check_b2` (knob options) | `b2_*` |
| B3 | **No input but declared keys.** Every input reads a `fixkey` option; every `input` names a declared input | `_check_b3` | `b3_*` |
| B4 | **No external resources.** No URL, include, image or font file | the closure, named by `CLOSURE_VOCABULARY["B4"]`; the font list (`x-rule: B4`) | `b4_*` |
| B5 | **Bounded cost.** At most 64 KiB, 256 elements in all, 64 points per shape, 32 scale points, 32 characters per text, 4 levels of grouping; no YAML aliases. A drawing cost of `draw` and `on_fail` of at most 16 canvas sides each frame for the value-bound run (from the first `pointer`, `readout` or `fill_bar` to the last) and 144 for the rest, which is drawn once per cache key (`docs/instrument_art_spec.md` sections 7.1 and 8). A file with `art` has the art limits of that section 7, its art at most 256 | every `max*` keyword; `_check_b5` and `drawing_cost`; the parser's size and alias checks | `b5_*` |
| B6 | **Red and amber come only from the key** (section 3) | `_check_b6` | `b6_*` |
| B7 | **Quality is not authorable.** No field addresses quality; `on_fail` holds static elements only, so it cannot draw a failed value | the closure, named by `CLOSURE_VOCABULARY["B7"]`; `x-rule: B7` on `on_fail` elements | `b7_*` |
| B8 | **Text is text.** Literal strings, never markup | `x-rule: B8` patterns. Painters must also create text as text: `textContent` in the DOM, never parsed markup | `b8_*` |
| B9 | **Versioned.** Known `format` and `family`; a `user.` type that shadows no shipped type | `x-rule: B9` keywords; `_check_b9` against `screenbuilder_factory.REGISTRY` | `b9_*` |

`x-rule` is a schema annotation the validator reads to name the rule a failing keyword belongs
to. A JSON Schema validator ignores it, so the schema is usable on its own: it accepts exactly
what the validator's schema pass accepts (`test_walker_agrees_with_jsonschema`). An unknown
field is refused under the rule whose vocabulary names it (`on_click` under B2, `url` under
B4, `on_old` under B7) and under B1 otherwise.

**Refuse, do not warn-and-apply.** A half-applied drawing can mislead. The editor refuses an
invalid file on upload, naming the rule. On the device a file that fails validation builds a
placeholder reading `INVALID INSTRUMENT` in its span and logs the refusals, never a partial
drawing (INS9).

What the rules cannot catch is installer configuration: a correct dial with the wrong
caption, or a scale that disagrees with its painted numbers (FHA CFG-2, ANN-1).

## 5. The validator

```bash
python -m pyefis.editor.instrument_description FILE [FILE ...]
python -m pyefis.editor.instrument_description --json FILE
python -m pyefis.editor.instrument_description --shipped-types-from schema.json FILE
```

Exit 0 when every file is valid, 1 when any is refused (each refusal printed as
`REFUSED <rule> <path>: <reason>`), 2 when the check cannot run. B9's shadowing check reads
`REGISTRY`, which imports PyQt6; without it, pass an exported editor `schema.json`
(`python -m pyefis.editor.schema -o schema.json`).

The schema pass is a small walker over the JSON Schema keywords the schema uses, so the device
gains no dependency. It refuses a schema that uses any other keyword
(`check_schema_keywords`), so a constraint added later is never silently skipped. In Python,
`validate_text`, `validate_file` and `validate(doc)` return the refusals; `rules=` runs a
subset, which the tests use.

## 6. The quality look (the family's rule, not the file's)

Bill's ruling, 2026-11-26 (packet AER-6670): described gauges take the IFLAG reference look,
the airspeed and altitude tapes' (Bill, 2026-11-25). The file cannot change any row; it can
only add to fail and old through `on_fail`.

| State | `scale_gauge` draws |
|---|---|
| fail | value-bound elements (`pointer`, `fill_bar`, `readout` digits) are **not drawn**; the readout's place shows `XXX` in `state.warning`; `bands` dimmed; `on_fail` drawn |
| old | as fail |
| bad | last value kept; `readout` and `pointer` drawn in `state.caution`, overriding their declared colour |
| annunciate | `readout`, and `text` with `role: label`, in `state.warning`, unless fail or old |
| never written | waits for IFLAG's bus signal. Until the bus carries it, the display cannot tell, and the value draws as written. When the signal lands: as fail (one interpreter change and one corpus update reach every described gauge) |

The `band` colour, in order: fail or old -- not drawn; annunciate -- `state.warning`; bad --
`state.caution`; past `lowAlarm` or `highAlarm` -- `state.warning`; past `lowWarn` or
`highWarn` -- `state.caution`; otherwise `ink.primary`. These are the comparisons
`AbstractGauge.setColors` makes against the same aux values.

`bands` places one arc or bar per limit region from the key's aux values: `state.warning`
below `lowAlarm` and above `highAlarm`, `state.caution` between alarm and warn, `state.valid`
between `lowWarn` and `highWarn`. A limit the key does not carry draws no region.

The dim is the band colour at alpha `66` (40 percent): `#ff000066`, `#ffaa0066`,
`#00ff0066` (INS9's corpus cases). It is a look the project owner sees on the bench before it
lands (section 10).

Which input decides: `bands` read the scale's input. A value-bound element reads its own
input. `on_fail` is drawn when any input is failed or old. A `role: label` text turns red when
any input annunciates and that input is neither failed nor old. An input missing from the
state is failed.

## 7. Evaluation (INS9 and INS10)

Evaluation is `(description, options, state, span) -> display list`, pure and deterministic,
with no Qt and no DOM. Both evaluators must give the same display list for every corpus case,
each number within 0.01 of the expected (section 9). The pyEfis evaluator,
`src/pyefis/instruments/described/evaluate.py`, is the reference; where this section and it
disagree, that is a defect in one of them.

- **State**, one entry per input:
  `{value, old, bad, fail, annunciate, aux: {Min, Max, lowWarn, lowAlarm, highWarn, highAlarm}}`,
  `value` and each aux a number or null, the flags booleans. pyEfis fills `Min` and `Max` from
  the key's aux values, else from its `min` and `max`, as `AbstractGauge` does.
- **Options**: the file's defaults, overlaid with the instance's options. A boolean option takes
  the instance value only when it is a boolean.
- **Colours** resolve to lower-case `#rrggbb`. A token takes the theme's value
  (`color_tokens.resolve`; the theme cannot change `state.*`). Outside `on_fail`, B6 also holds
  at run time: an instance colour option that is red or amber, or is not a token or `#rrggbb`,
  is replaced by the file's default, and a theme value that makes a token red or amber is
  replaced by the token's built-in value. pyEfis logs the instance cases.
- **Span**: the canvas is scaled uniformly by `s = min(W / cw, H / ch)` and centred, offset
  `((W - cw s) / 2, (H - ch s) / 2)`. Lengths, widths, radii, dashes and text sizes scale by `s`.
- **Rounding**: every coordinate and length is `floor(x * 100 + 0.5) / 100`, with no negative
  zero.
- **Groups**: a group maps its children by `translate`, then `rotate` degrees clockwise about
  that point, inside its parent's frame. A circle stays a circle and an arc adds the rotation
  to its `start`. A rect in a rotated group becomes a 4-point polygon and drops `rx`. Text
  positions rotate; the glyphs stay upright.
- **Angles** are degrees clockwise from 12 o'clock: the point at angle `a`, radius `r` about
  `(cx, cy)` is `(cx + r sin a, cy - r cos a)`.
- **The mapping**: `t = (v - from) / (to - from)`, clamped to `[0, 1]` when `clamp` is true. An
  angle scale gives `start + t * sweep`; an axis gives `P1 + t (P2 - P1)`. With `points`
  `[(v0, f0) ... (vn, fn)]`, `t` is read from the points instead. When `clamp` is true, `v` is
  first pinned to the range `[min(from, to), max(from, to)]`. Then
  `t = fi + (v - vi) (fj - fi) / (vj - vi)` on the segment `(i, j)` that holds `v`: the first
  segment for `v <= v1`, the last for `v > v(n-1)`. Past either end point, the end segment
  carries on. Every scale-bound element (bands, ticks, labels, pointer, fill bar) reads `t`
  through the same mapping. A band on a round scale is still one arc, from the mapped angle of
  its start to the mapped angle of its end. `from` and `to`
  resolve from the scale input's aux; when either is missing, or they are equal, no `bands`,
  `ticks`, `tick_labels`, `pointer` or `fill_bar` is drawn (a `readout` still is).
- **The axis normal** is the axis direction turned 90 degrees clockwise, `(-dy, dx) / |d|`: a
  positive `offset` on a left-to-right axis is below it.
- **Ticks and labels** fall on the multiples of `every` within the range, ends included,
  ascending: `k * every` for `k` from `ceil(lo / every - 1e-9)` to `floor(hi / every + 1e-9)`.
  At most 128 per element, the lowest first. A tick on a round scale runs from `r` inward to
  `r - length`. On an axis it runs from `offset` toward the axis by `length`; at offset 0 it runs
  to the negative side. A label is centred on its placement point, moved down `0.35 size` in the
  element's frame, with `decimals` (default 0).
- **Bands**: one per limit region, ascending: `state.warning` from the range start to
  `lowAlarm`; `state.caution` from `lowAlarm` (or the range start) to `lowWarn`; `state.valid`
  from the innermost low limit present to the innermost high limit present (each defaulting to
  the range end); `state.caution` from `highWarn` to `highAlarm` (or the range end);
  `state.warning` from `highAlarm` to the range end. A key that carries none of the four draws
  no bands. Each region is clipped to the range and dropped when empty. On a round scale a
  band is an `arc` at `r` with stroke `width`; on an axis, a 4-point `polygon` from `offset -
  width / 2` to `offset + width / 2`.
- **Pointer**: the shape is in its own frame, pivot at the origin and pointing at 12 o'clock.
  On a round scale it is rotated clockwise by the value's angle and moved to `pivot`; on an axis
  it is moved to the value's point on the axis, not rotated. A `polygon` op.
- **Fill bar**: a 4-point `polygon` from the range start's point to the value's point, `width`
  across, centred on the axis.
- **Readout**: the value formatted with `decimals` when given, else the mask's digits after the
  point, the integer part zero-padded to the mask's digits before it. A minus sign counts in
  the width (`-05` for `000`). Rounding is JavaScript's `toFixed`: the exact binary value, to
  the nearest, ties away from zero (`62.55` is `62.5`, because the stored value is below the
  tie; `2.5` is `3`). A value that rounds to zero has no sign (where `toFixed` gives `-0.00`, the sign is dropped).
  Fill, in order: `state.warning` on annunciate, `state.caution` on bad, then the element's
  `fill` (`band` included), else `ink.primary`.
- **Text**: `y` is the baseline. A text with no fill is drawn `ink.primary`. A boxed text adds a
  `rect` before it, from an estimated width `0.6 size` per character: `x` is the anchor point
  less that width's share (none, half, all) less `0.2 size`; `y` is the baseline less
  `0.9 size`; the frame is `width + 0.4 size` by `1.2 size`, stroked in the text's colour, width
  1. In a rotated group the frame is a 4-point polygon.
- **Defaults**: no `fill` -- no fill; no `stroke` -- no outline; `width` 1; `anchor` start;
  `decimals` 0. An op with neither fill nor stroke is left out.
- **Bounds at run time** (B5): past 4096 ops the evaluation stops with an error, and pyEfis
  draws the `INVALID INSTRUMENT` placeholder with rule B5, never a partial drawing.

## 8. The display list

`instrument_display_list.schema.json`: `{format: makerplane.display_list/1, width, height,
ops}`. Ops are back to front, each one key of seven: `circle`, `rect`, `line`, `polyline`,
`polygon`, `arc`, `text`. Coordinates are absolute span pixels; colours are lower-case
`#rrggbb` or `#rrggbbaa`; fonts are resolved family names; there are no tokens, options or
conditions. A boxed text is a `rect` and a `text`. `from` (optional) names the element that
produced the op (`draw[3]`, `on_fail[0]`), for diffing. A painter is a switch over the seven
kinds with no logic: QPainter in pyEfis, SVG nodes in the configurator. Instrument art (INS13)
adds an eighth, `curve`, a gradient paint and a text `weight`: `docs/instrument_art_spec.md`
section 4.

## 9. The conformance corpus

`conformance/instrument_description/manifest.json` lists every file:
- `descriptions`: `{file, expect, why}`, `expect` either `valid` or the one rule id the file
  must be refused under. Each invalid file is `valid/minimal.yaml` with one change, and its
  header comment says what changed.
- `display_lists`: samples the display-list schema must accept or refuse.

The tests hold four things: every valid case is accepted; each invalid case is refused under
its rule and no other; every rule has a case; and **removing a rule turns its cases red**.
That last test strips a rule's semantic check, its schema keywords, its closure vocabulary and
its parse checks, then requires every case pinned to it to come out wrong. A case still refused
under the removed rule names a check the test does not know about.

- `cases`: the evaluation cases (INS9), one JSON file each under `cases/`:
  `{format: makerplane.conformance_case/1, description, why, span, font_family, theme, options,
  state, expect}`, `expect` the display list. `tools/described_cases.py --check` regenerates
  them and reports drift; `--write` rewrites them from the pyEfis evaluator, and its diff is
  read like a code change. The geometry is also pinned in closed form, independently of these
  files (`tests/instruments/described/test_evaluate.py`).

INS10's evaluator runs against this corpus on pyEfis `dev`, and pyEfis CI runs the
configurator's evaluator against it, as `test_refusal.py` does today (AER-6212). A new rule
lands in the corpus first, so the side that lags goes red.

## 10. Versioning and open items

`format` carries the major version. An interpreter refuses any other (B9). An additive change
inside version 1 (a new optional field, a new primitive) lands in the schema and the corpus
together. An older interpreter then refuses a file that uses it, under the closure (B1), which is
the safe direction.

Settled by INS9:
- **An installer's colour override** is ignored outside `on_fail` when it is red or amber, and
  logged (section 7, Colours). B6 then holds on the glass, not only in the file.

Settled by INS11:
- **Distribution** (section 12): the configurator stores each file with the design, and
  config-pull writes it into `instruments/` on the device.

Settled by INS17:
- **A printed non-linear scale** (FHA CFG-2) can be matched: `scale.points` (section 2) is an
  additive version 1 field, so an older interpreter refuses a file that uses it under B1
  (`unknown field 'points'`), never draws it linear. The corpus case
  `valid/printed_scale_asi.yaml` carries the measured breakpoints of a printed airspeed face.
  The configurator evaluator's twin is INS18.

Open:
- **The dim** (section 6) and **a gauge with no readout** (on fail it loses its pointer and its
  bands dim, with no `XXX` of its own) are looks the project owner rules on from the bench
  captures.
- **Families beyond `scale_gauge`** (a tape, lamps, readouts): version 2 at the earliest.
- **Static bezel art** is proposed as an additive version 1 change by the INS12 spike: an SVG
  face converted on upload into an `art` block of ordinary elements, with no SVG stored or
  shipped (`docs/instrument_art_spec.md`; build items INS13-INS18). Until those land, this
  document is the contract and a file with `art` is refused under B1.

## 11. Requirements

- **INSD-VAL-001:** The validator accepts every valid case in the corpus.
- **INSD-VAL-002:** The validator refuses every invalid case under the rule its manifest entry names, and under no other.
- **INSD-VAL-003:** Removing any rule's enforcement turns every corpus case pinned to that rule red.
- **INSD-COR-001:** Every corpus file is listed in the manifest, and the study's worked example is the first case.
- **INSD-COR-002:** Every rule id has at least one invalid corpus case.
- **INSD-SCH-001:** Both schemas use only keywords the validator's schema pass implements.
- **INSD-SCH-002:** Where the jsonschema package is installed, both schemas are valid JSON Schema 2020-12 and agree with the schema pass on every corpus file.
- **INSD-DL-001:** The display-list schema accepts and refuses its corpus samples.
- **INSD-CLI-001:** The CLI exits 0 on valid files and 1 on a refused file, naming the rule.
- **INSD-EVAL-001:** The pyEfis evaluator gives every corpus case's display list, each number within 0.01 of the expected, and its output is a valid display list.
- **INSD-EVAL-002:** On fail or old, a described gauge draws no pointer and no fill bar, shows `XXX` in `state.warning` in each readout's place, dims its bands and draws its `on_fail` layer; on bad it keeps the last value with its readout and pointer in `state.caution`.
- **INSD-EVAL-003:** Outside `on_fail`, red and amber reach the glass only from the key: an instance colour option or a theme value that is red or amber is replaced by the file's default or the token's built-in value.
- **INSD-EVAL-004:** Evaluation is bounded: at most 128 ticks or labels per element and 4096 ops; past that the placeholder is drawn, never part of the instrument.
- **INSD-EVAL-005:** With `scale.points`, the mapping is linear between neighbouring breakpoints and every scale-bound element follows it: on the measured airspeed face of `valid/printed_scale_asi.yaml`, the pointer lands within 0.5 degrees of each printed numeral. A file without `points` evaluates as before.
- **INSD-LOAD-001:** A description that fails validation registers its `user.*` type as the `INVALID INSTRUMENT` placeholder and logs every refusal with its rule id; a screen naming a `user.*` type that no file provides gets the same placeholder.
- **INSD-LOAD-002:** A described type is registered only under `user.`: a refused file never takes a shipped type's name, and two files declaring one type are both refused.
- **INSD-RO-001:** The interpreter writes no FIX key.
- **INSD-PAR-001:** A described horizontal bar and `HorizontalBar` on the same key draw the same bar regions and indicator position while the value is live; every difference between them is pinned per state (`docs/instrument_description_parity.md`).

## 12. On the device (INS9)

- **Where the files live.** `<config dir>/instruments/*.yaml`, the config directory pyEfis
  reads (`~/makerplane/pyefis/config` on an installed unit). `gui.initialize` calls
  `instrument_table.load_descriptions` before any screen is built. A folder with no `*.yaml`
  imports nothing, so a panel without descriptions is unchanged, and the interpreter is not in
  the primary-flight core (`docs/safety/core_modules.yaml`).
- **How a file gets there** (INS11). Traced 2026-12-15 on makerplane-data `dev` (`7250a03`).
  The configurator saves each described type's file with the design: `save()` in
  `configurator/public/editor.html` refuses a design whose `user.*` type has no file and sends
  the files with the YAML, and `configurator/src/instrument_descriptions.ts` stores them beside
  the panel and serves them as a top-level `instrument_descriptions:` block,
  `{<type>: {sha256, base64}}`, on the same served config. `pyefis_data/config_pull.py`
  (`_served_descriptions` and `_apply_descriptions`, lines 618-666) checks each entry's hash
  and writes it to `instruments/managed_<type>.yaml`, and removes a `managed_*.yaml` the panel
  no longer serves. A malformed block changes nothing. The files are part of the panel
  snapshot, so a failed install rolls them back with the screens. A file without the
  `managed_` prefix is the builder's: config-pull never touches it, so copying one in by hand
  still works. pyEfis validates every file again on load (Registration, below).
- **Registration.** Each file is validated with B9 checked against the shipped types. A valid
  file becomes an `InstrumentSpec` (its options are the properties, its fixkey defaults the
  default keys) whose builder is `DescribedInstrument`. A refused file, or one of two files
  declaring the same type, registers the placeholder under its `user.*` type, or under
  `user.<file name>` when it names no `user.` type. Every refusal is logged with its rule.
- **On the glass.** `DescribedInstrument` subscribes to each input's key (a missing key is drawn
  failed and logged), evaluates on every paint and paints the list: the art and the static
  elements from cached images, the value-bound run evaluated and painted each frame
  (`docs/instrument_art_spec.md` section 8). It writes no key. An option
  the screen sets is kept with the instance's options, so a file option named like a widget
  method cannot replace it.
- **Preview and check by hand:** `tools/render_description.py FILE --value 55 --flags fail -o
  out.png` runs the same evaluator and painter offscreen.
