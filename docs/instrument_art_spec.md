# Instrument art -- SVG faces for described instruments

Status: **the format (INS13, pyEfis#916), the pyEfis painter and art cache (INS14,
pyEfis#918), the drawing-cost limit (INS19, pyEfis#932, section 7.1) and the static `draw`
cache with its split cost (INS20, pyEfis#942, sections 7.1 and 8) are built; the converter and
configurator twin are not.** INS12 spike (AER-8331,
pyEfis#908). This document is the contract for the build items in section 12. The version 1 contract for what is built today stays
`docs/instrument_description_spec.md`; nothing here changes how a file without `art` is read.

A described instrument (`user.*`) can draw only circles, rects, lines, polylines, polygons,
arcs and text (spec section 2). Builders who emulate a panel want the face to look like the
real instrument. This adds a static **art layer**: the builder uploads an SVG, a converter
turns it into ordinary description elements, and the device draws those elements under the
live parts. **No SVG is stored, shipped or rendered.** The device never sees markup, and each
side keeps one painter, held to the other by the corpus.

```
face.svg --converter--> art: {draw: [curve, circle, rect, text ...]} in the description
         (configurator upload)
description --evaluator--> display list --painter--> QPainter (pyEfis) / SVG nodes (configurator)
```

## Provenance of instrument art

**Provenance of instrument art (Bill, 2026-12-17).** Art in this repository, whether shipped
faces, examples, test fixtures or doc evidence, comes from one of two sources: our own work,
made for this project and carried under the repository's licence, or a work in the public
domain (including a CC0 dedication). Name the source of each face beside it. Third-party
content under a share-alike licence (CC BY-SA, GPL-family art licences) or a non-commercial
licence is not accepted. Neither are renders, traces or derivatives of such content. A
third-party face may be *measured* and cited in text, as this spec does with its five reference
faces, but its pixels and paths never enter the repo. Expect our own artwork to be the main
source of instrument faces.

Under this rule, the images in section 11 are made from the two public-domain faces only, and
`docs/images/ins12/README.md` names the source of each. The three CC BY-SA faces in section 1
are measurements, cited in text.

## 1. What was measured

Five real faces drawn by other people, from Wikimedia Commons, converted by a throwaway
prototype (section 11). Four were made in Inkscape. None was written for this format.

| Face (author, licence) | Source | Art elements | Largest path (points) | All points | Gradients | Texts (bold) | Converted | Pi 5, uncached paint at 480 px | Pi 5, parse | Red or amber (B6) | Refused |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ASI (Mysid, CC BY-SA 3.0) | 3.7 KB | 21 | 88 | 217 | 0 | 11 (0) | 4.6 KB | 3.0 ms | 26 ms | 1 element: the Vne radial | none |
| Altimeter (Badseed, public domain) | 34.2 KB | 66 | 172 | 373 | 0 | 24 (24) | 9.7 KB | 5.1 ms | 72 ms | 3 elements: two red-orange markers, the ALT badge | none |
| ASI (Marek Cel, CC BY-SA 4.0) | 55.2 KB | 85 | 1053 | 2864 | 4 | 0 (numerals drawn as paths) | 43.4 KB | 10.0 ms | 159 ms | 1 element: the Vne radial | none |
| Three-pointer altimeter (Bsayusd, public domain) | 68.5 KB | 6 | 3198 | 3617 | 0 | 0 (numerals drawn as paths) | 48.5 KB | 16.4 ms | 139 ms | none | none |
| Altimeter (Marek Cel, CC BY-SA 3.0) | 502.5 KB | 435 | 1053 | 10354 | 4 | 0 (numerals drawn as paths) | 159.4 KB | 29.0 ms (35.8 at 800 px) | 627 ms | none | 1 element: a blur `filter` (SVG2) |

- "Points" counts coordinate pairs in path data, after arcs become cubic segments.
- "Converted" is the `art` block as YAML.
- "Paint" is the median of 9 QPainter paints of the art alone into an offscreen image. It ran on
  the Pi 5 bench, with pyEfis's own venv (Qt 6.8.2).
- "Parse" is the validator's three YAML passes, on the same Pi.
- Fidelity and painter parity are in section 11, with the images.

What the numbers decided:
- **Points, not elements, set the cost.** The six-element altimeter costs more to paint than
  the 85-element ASI, because one of its paths holds all its numerals as outlines (3198 points).
- **Uncached, art does not fit a frame.** The largest face takes 29-36 ms to paint on the Pi,
  against a 33 ms frame at 30 fps, and a panel holds several gauges. Cached, the same art is a
  0.4-1.2 ms image blit. So the painter caches the art (section 8).
- **Every face drew its needle as art** (section 6), and **three of five drew red or amber**
  (section 5).
- **24 of 35 converted texts were bold**, all of them on one face. Losing the weight is the
  most visible difference in the images, so `text` gains a `weight` (section 3.4).

## 2. The SVG subset

The converter accepts the subset below and refuses everything else, naming one rule per
refusal. **Refuse, do not warn-and-apply**: what the builder previews is what they drew, or the
upload is refused with the element that stopped it. The B rules are the description's own
(spec section 4). The SVG rules are new, and apply to the SVG input only. Their prefix is one nothing else
holds: A1-A4 are the FHA's assumptions (`docs/safety/fha_avionics_stack.md`) and S1 is the
description's own well-formedness rule.

- **SVG1, the subset.** An element, attribute or CSS feature outside this table.
- **SVG2, compositing the painters do not share.** Effects that need an offscreen layer, or
  that QPainter and browsers composite differently.
- **SVG3, text the format cannot hold.** Text that cannot become a `text` element faithfully.
- **SVG4, paint outside the gradient subset** (section 3.3).

| SVG | Accepted as | Refused (rule) |
|---|---|---|
| `svg` root | `viewBox` becomes the canvas, each side up to 2000. With no `viewBox`, `width` and `height` in px, mm, cm, in or pt (96 per inch). `preserveAspectRatio` default only | percentage sizes; a canvas over 2000 (B5); any `preserveAspectRatio` but `xMidYMid meet` (SVG1) |
| `g` | flattened: its transform and inherited style pass to its children | `opacity` below 1 on a group (SVG2: group opacity needs an offscreen layer) |
| `path` | `curve` (section 3.2). Every command, relative or absolute, including `S`, `T`, `H`, `V` and `A`. Arcs become cubic segments of at most 90 degrees (radial error under 0.03 percent of the radius) | |
| `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon` | `rect` or `circle` when a similarity transform maps them exactly, otherwise `curve` | |
| `text`, `tspan` | one `text` element per run (section 3.4) | rotated or skewed text, per-glyph `x` or `y` lists, `textPath`, a font with no mapping, more than 32 characters, `<`, `>` or `&` (SVG3, B8) |
| `use` | expanded in place when it references an element in the same file (`#id`) | any other reference (B4) |
| `linearGradient`, `radialGradient`, `stop` | gradient paint (section 3.3); `href` chains inside the file are resolved | `spreadMethod` other than `pad`; `objectBoundingBox` units; a radial focal point away from the centre (SVG4) |
| `transform` (`matrix`, `translate`, `scale`, `rotate`, `skewX`, `skewY`) | folded into the coordinates; no transform reaches the output | a stroke under a scale that differs by more than 10 percent between axes (SVG2). Within 10 percent, the width scales by the square root of the determinant |
| presentation attributes, and the `style` attribute's declarations: `fill`, `stroke`, `stroke-width`, `fill-opacity`, `stroke-opacity`, `opacity` on a drawn element, `fill-rule`, `stroke-linecap`, `stroke-linejoin`, `stroke-dasharray`, `font-family`, `font-size`, `font-weight`, `text-anchor`, `display`, `visibility`, `color` | the element's paint. Opacity multiplies into the colour's alpha. `display: none` and `visibility: hidden` drop the element | |
| colours: `#rgb`, `#rrggbb`, `rgb()`, `currentColor`, CSS named colours | `#rrggbb`, or `#rrggbbaa` below full opacity | `hsl()`, system colours (SVG1) |
| `title`, `desc`, `metadata`, and elements and attributes in other namespaces (Inkscape's `sodipodi:*` and `inkscape:*`, RDF) | ignored | |
| a `filter`, `mask`, `clipPath`, `pattern`, `marker` or `symbol` that an element uses | | SVG2 (the same element defined and unused is ignored) |
| `script`, `on*` event attributes, `a` | | B2 |
| `image`, `foreignObject`, `font`, `font-face`, any reference outside the file (`href` to a URL, `url()` other than `#id`) | | B4 |
| `style` elements, `class` attributes, `@import` | | SVG1 (CSS beyond presentation attributes) |
| `animate`, `animateTransform`, `animateMotion`, `set` | | B1 (geometry bound to time is an expression) |
| a DOCTYPE with an internal subset, any `ENTITY` | | B5 (entity expansion is unbounded cost). Checked on the raw text before `DOMParser` sees it, because a browser's XML parser expands internal entities while parsing |
| a source file over 2 MiB | | B5 |

**Text in the art becomes `text` in a shipped font, or the file is refused. It is never outlined
silently.** The converter maps a `font-family` list by its first entry it knows:
- a shipped family (spec section 2) maps to itself;
- `Bitstream Vera Sans` and `Bitstream Vera Sans Mono` map to their successors, DejaVu Sans and
  DejaVu Sans Mono;
- `sans-serif`, `sans`, `Arial`, `Helvetica`, `Liberation Sans`, `Nimbus Sans L`, `FreeSans`
  and `Ubuntu` map to the instrument's `font_family` (the `font` field is left out).

Every substitution is listed in the conversion report. A list with no known entry is refused
(SVG3). Text the author already turned into outlines in their editor stays outlines: that was
their choice, and three of the five faces made it.

## 3. Format additions

All additive inside `makerplane.instrument/1` (section 10).

### 3.1 The `art` block

A new optional top-level field:

| Field | Required | Meaning |
|---|---|---|
| `draw` | yes | 1 to 1024 art elements, back to front: `curve`, `circle`, `rect`, `line`, `polyline`, `polygon`, `arc`, `text` |
| `gradients` | no | named gradient paints, at most 32 (section 3.3) |
| `visible_if` | no | a `boolean` option: the whole layer, as on any element (B1) |
| `source` | no | provenance: `{name, sha256, converter}`. `name` is literal text (B8, at most 64 characters), `sha256` 64 lower-case hex, `converter` the converter's id and version (`makerplane.svg_art/1`). Recorded, never read back |

- **Static.** No `group`, `bands`, `ticks`, `tick_labels`, `pointer`, `fill_bar`, `readout`,
  `input` or `role` in `art`. The closure refuses each: B7 for the value-bound primitives
  (`pointer`, `fill_bar` and `readout`, now in the B7 closure vocabulary, so they read B7 in
  `on_fail` and in `art` alike), B1 otherwise. Art binds to nothing, so a value can never move
  it.
- **No option on an element.** An art element has no `visible_if`; only the layer has one.
- **Art text names its colour.** `fill` is required on an art `text`: a version 1 text with no
  fill is drawn `ink.primary`, which the theme sets, and the art reads no theme.
- **Beneath the live parts.** The evaluator emits every art op before `draw[0]`.
- **Colours** are literals only: `#rrggbb`, `#rrggbbaa` or `gradient.<name>`. There are no tokens
  or colour options, because the art is a picture and a theme must not recolour part of one.
  B6 applies to every literal and every gradient stop (section 5).

### 3.2 The `curve` primitive

`curve: {d, fill, stroke, width, dash, cap, join, fill_rule}`, with `d` required. It is allowed in
`art.draw`, and also in `draw` and `on_fail` as a static primitive, where a `group` maps it like
any other.

- **Why not `path`.** `path` is already a B4 closure word (`CLOSURE_VOCABULARY["B4"]`,
  `instrument_description.py:94`, and its twin `configurator/public/instrument_draw.js:56`), so
  an older interpreter would refuse a `path` element as "no external resources", which
  misreads a valid new file. `curve` is in no vocabulary, so an older interpreter refuses it
  under B1 as an unknown field, and `path` keeps refusing a file-path field under B4.
- `d` is one string in a closed grammar, checked by a schema `pattern` without running
  anything. It is `M x y`, then any of `M x y`, `L x y`, `C x1 y1 x2 y2 x y`, `Q x1 y1 x y`
  and `Z`. Commands are absolute, separated by single spaces, and numbers match
  `-?[0-9]{1,5}(\.[0-9]{1,2})?`. `d` has a `maxLength` of 90112 characters: 4096 points at
  22 characters each at most (two numbers of up to 9 characters, their spaces, and a command
  letter). Both schema engines then bound the match before the validator counts points. On the five measured faces
  the pattern matched all 646 converted paths; the longest `d` was 42461 characters, and no
  path used more than 16.2 characters per point. Every command is a distinct letter, so the pattern is linear to
  match. There is no arc command. The converter writes arcs as cubics, so the painters only
  ever draw polynomial segments, and endpoint-arc handling cannot diverge between QPainter
  and browsers.
- `cap`: `butt` (default), `round` or `square`. `join`: `miter` (default, miter limit 4, as SVG),
  `round` or `bevel`. `fill_rule`: `nonzero` (default) or `evenodd`.
- B1 holds: the string is data in a fixed grammar, never evaluated.

### 3.3 Gradients

Two of the five faces shade their bezels with gradients (Marek Cel's). Both painters support
gradients natively: `QLinearGradient` and `QRadialGradient` with a brush transform, and SVG
`linearGradient` and `radialGradient` with `gradientTransform`. Their parity on those two faces
was within 0.53-0.65 levels mean (section 11). So gradients are in, restricted to what both
painters draw alike:

```yaml
art:
  gradients:
    bezel: {linear: [x1, y1, x2, y2], stops: [[0, "#2b2b2b"], [1, "#7a7a7a"]]}
    glass: {radial: [cx, cy, r], matrix: [a, b, c, d, e, f], stops: [[0, "#ffffff00"], [1, "#ffffff40"]]}
```

- Rules: 2 to 16 stops, offsets ascending in [0, 1] (two equal offsets make a hard edge, as in
  SVG), pad spread only, focal point at the centre. Each stop is `[offset, #rrggbb or #rrggbbaa]`.
- `matrix` is optional. It maps gradient space to canvas space, in SVG's order `[a, b, c, d, e,
  f]` (`x' = a x + c y + e`, `y' = b x + d y + f`), and is how an elliptical radial or a skewed
  linear gradient is carried. With a matrix, the gradient's points and radius are in gradient
  space.
- A gradient is used as `fill` or `stroke` on `curve`, `circle`, `rect` and `polygon` in
  `art.draw`, as `gradient.<name>`. An undeclared name is refused (B1).

### 3.4 Text weight

`text` gains `weight: normal | bold` (default `normal`), in `art.draw`, `draw` and `on_fail`. The
converter writes `bold` for `font-weight` 600 and above or `bold`, and `normal` otherwise.

## 4. Evaluation and the display list

- Art elements map from canvas to span exactly as other elements do (spec section 7, Span),
  and round the same way. A gradient with no `matrix` has its points and radius mapped the same
  way. A gradient with a `matrix` keeps its points and radius in gradient space (rounded to
  0.01), and its `matrix` becomes span transform times `matrix`. The linear entries round to
  0.00001, the translation to 0.01.
- A curve's points map like a polygon's. In the output `d`, each number is written as
  `toFixed(2)` with trailing zeros and a bare point dropped (`12.5`, `3`, `-0.01`). A point that
  maps past 99999.99 px cannot be written in the grammar, so the evaluation stops and the device
  shows its placeholder (B5 at run time), never a partial drawing.
- Art ops come first, in order, each with `from: art[i]`. `art.visible_if` false emits none.
- **The display list** (`makerplane.display_list/1`, additive):
  - a `curve` op `{d, fill, stroke, width, dash, cap, join, fill_rule}`, with `d` in span
    pixels in the same grammar. `cap` and `join` are written, defaults resolved, when the op
    has a stroke, and `fill_rule` when it has a fill;
  - **the bound on the op's `d` is 155648 characters, not 90112** (corrected by INS13's at-cap
    case). Mapping lengthens a number to at most 9 characters, so a point to at most 22, while
    `Z` stays 2. A description `d` of p points and z closings is at least 5 + 6 (p - 1) + 2 z
    characters, and its span form at most 21 + 22 (p - 1) + 2 z; under 90112 characters and
    4096 points that is at most 90128 + 16 x 4095 = 155648;
  - a paint value that may be a gradient object
    `{linear | radial, matrix?, stops: [[offset, #rrggbb or #rrggbbaa]]}` in span pixels;
  - `weight` on `text`, written only when the element sets one, so a file without it
    evaluates byte-identically.
  A painter is still a switch over the op kinds with no logic, now eight.
- Art counts toward the 4096-op evaluation bound (spec section 7, Bounds). 1024 art elements
  plus the 256 `draw` elements cannot reach it, unless ticks fill the rest.

## 5. B6 on art: refused

**The converter refuses red and amber in art, and the validator refuses them in `art.draw`,
under B6, with the same window as spec section 3.** No neutral substitute is offered.

On the five faces this refused 5 elements. Two are Vne radials. Three are decoration: two red-orange
markers (`#cc3300`) and an ALT badge (`#ffcc00`).

Why refuse rather than map to a neutral with a review warning:
- **A Vne radial is exactly what B6 forbids**: red at a value the file chose itself. Repainted
  grey, it is still a limit mark at the file's value, now without its meaning, and the builder
  never decided that. The family's `bands` draw the limits from the key's own aux values. That
  is where a red line belongs, and the refusal message says so.
- **Section 4 already says refuse, do not warn-and-apply.** A recolour is warn-and-apply.
- **The decoration cost is real but small.** The markers and the badge were one recolour each
  in the author's editor. Brass and copper bezels (hue below 50 degrees, saturated) fall inside
  the window too. A builder who wants brass picks a gold above 50 degrees or below 0.5
  saturation. This is the stricter of the two choices ANN1 and INS8 also made.

The message names the element (`id`, else its path in the source), its colour and B6, and says
that limit markings come from the key's `bands`.

## 6. B7 on art, the needle in the art, and the printed scale

**On fail, old, bad and annunciate, the art is drawn unchanged.** That matches every static
element in version 1: the face circle of the worked example is not dimmed on fail either.
- The family's fail look still applies on top: no pointer, `XXX` in `state.warning`, the bands
  dimmed, and `on_fail` drawn.
- Hiding the art was rejected: it removes the face that tells the pilot which instrument
  failed, at the moment that matters.
- Dimming all of it was rejected: it is a new look with no reference in the IFLAG ruling.
- How the failed gauge reads over real art is a look the project owner sees on the bench in the
  painter item (INS14), as he did for the dim.

**Every one of the five faces drew its needle in the art.** A static needle is a fake value: it
never moves, and on fail it stays while the real pointer goes. The format cannot stop it,
because geometry has no meaning. A detector was tried and is not good enough:
- No element id or label named a needle, on any of the five faces.
- A shape test (a long, thin element through the dial's centre) found the needle on 2, possibly
  3, of the 5 faces, and flagged 2 elements that were not needles.

So the check is the preview, not a detector:
- The upload preview (INS15) shows the converted art under the live parts in the **fail** state
  beside the live state.
- A needle left in the art is then the only needle on a failed gauge.
- The conversion report reminds the builder to delete needles, painted limit arcs and any value
  the face prints.

**Art also prints numbers the scale does not place.** In version 1, numerals come from
`tick_labels`, which the same mapping places, so they cannot disagree with the pointer. Art
numerals are just shapes.
- The Mysid ASI's printed scale is not linear: 1.2 degrees per knot from 40 to 60 kt, and 1.75
  from 140 to 160.
- Version 1's linear mapping cannot match it. The best straight line through its 60 and 200
  points puts the pointer at 40 kt about 7 kt low on the printed numerals. The face is CC BY-SA,
  so this is a measurement, with no image (see "Provenance of instrument art").
- Steam airspeed indicators are commonly non-linear, so this is the normal case for the faces
  builders want.
- It is the FHA's installer-configuration class (CFG-2: a scale that disagrees with its painted
  numbers), now much easier to reach. Two mitigations:
  - The preview places the pointer at each printed numeral the builder picks.
  - A piecewise-linear scale (INS17, INS18) lets the mapping follow the face.
- INS17 has landed in the pyEfis evaluator: `scale.points` (description spec section 2).
  The corpus carries this face's breakpoints, measured on its graduations rather than its
  numeral text: 1.14 degrees per knot from 40 to 60 kt, 1.59 from 140 to 160, and 6 kt low at
  40 kt on the straight line through 60 and 200. Over its 40 to 240 kt arc, a straight line
  misses the printed 80 kt graduation by 8.2 degrees. With the points, every numeral is within
  0.5 degrees. The figures above were taken from the numeral text, whose position depends on
  the font. The configurator evaluator does not match these faces until INS18 lands.

## 7. Limits (B5)

From the measured faces in section 1, with headroom of 1.3 to 2.4 times the largest.

| Measure | Largest measured | Limit |
|---|---|---|
| File size, with `art` | 159.4 KB (Marek altimeter, art only) | **256 KiB**. 64 KiB stays for a file without `art` |
| Art elements | 435 | **1024**, not counted in the 256 `draw` elements |
| Points in one path | 3198 | **4096** |
| Points in all paths in the file | 10354 | **16384** |
| Gradients | 4 used | **32**, each 2 to 16 stops |
| SVG source, before conversion | 502.5 KB | **2 MiB** (the converter's input only) |
| Drawing cost of the value-bound run of `draw` and `on_fail` (section 7.1) | 3.2 (`valid/horizontal_bar.yaml`); the worked oil dial 1.6 | **16 canvas sides** each frame |
| Drawing cost of the rest of `draw` and `on_fail` (section 7.1) | 97.8 (the worked oil dial at its worst-case key range) | **144 canvas sides** once per cache key |
| Drawing cost of `art` (section 7.1) | 108.6 (Marek altimeter) | **256 canvas sides**, once per span |

What the limits buy on the Pi 5:
- The parse grew about linearly: 627 ms at 159 KB. At 256 KiB that is about 1 s per file, once,
  at startup.
- The uncached art paint grew with points: 29 ms at 10354. At 16384 points that is about 46 ms
  at 480 px and 57 ms at 800 px, once per span change, because the art is cached.

Both bounded figures were extrapolations from the measured points. INS13's corpus carries a file
at every cap at once (`valid/art_limits.yaml`: 1024 elements, 32 gradients of 16 stops, 16384
points, a `d` of 90112 characters, 262144 bytes), and it measured the parse:
- **The validator takes 1.63 s on the Pi 5 for the at-cap file** (median of 3, pyEfis's venv,
  pure-Python YAML; 0.03 s for the worked example). That is above the 1 s extrapolated, once
  per file at startup. The cost is the three YAML passes over the long `d` strings.
- A file over 64 KiB is read only to find its `art` block: one that turns out not to have
  `art` is refused under B5 exactly as before, with the same message.
- **INS14 timed the paint on the Pi 5** (pyEfis's venv, Qt 6.8.2, offscreen, median of 9;
  `tools/time_described_art.py`, evidence in `docs/images/ins14/`):

  | File | Span | Uncached art paint | First frame (cache miss) | Later frame (cache hit) |
  |---|---|---|---|---|
  | `valid/art_face.yaml` | 480 / 800 | 2.5 / 3.8 ms | 3.1 / 6.3 ms | 0.8 / 1.9 ms |
  | Badseed altimeter (`docs/images/ins14/alt_badseed.yaml`) | 480 / 800 | 3.8 / 6.0 ms | 6.2 / 9.7 ms | 0.8 / 2.0 ms |
  | `valid/art_limits.yaml` (every cap), as INS13 wrote it | 480 / 800 | 1005 / 2260 ms | 1094 / 2350 ms | 0.9 / 2.1 ms |

  INS19 rebuilt `art_limits.yaml` with the same counts in tiny geometry, so it also sits under
  the drawing-cost cap: 107 / 111 ms uncached, 192 / 201 ms first frame, 0.7 / 1.3 ms later.

- **The at-cap file is 22 to 40 times the estimate above** (46 and 57 ms). The estimate scaled
  by points; the cost is set by the area the outlines sweep. The at-cap file's three 4096-point
  curves zig-zag back over one diagonal about 46 times each, and its 1020 small gradient circles
  cost about 0.2 ms each. The five real faces paint in 2-41 ms with the INS14 painter, as in
  section 1.
- **No count limit bounds the cost, in art or in version 1.** A file valid under every limit,
  with one 4096-point art curve of width 100 crossing the canvas, takes 4.4 s to draw once at
  480 px and 7.3 s at 800. A version 1 file with 16 polylines of 64 points at width 100 takes
  2.5 s on every frame at 480 px (`docs/images/ins14/stress.py`). Both pass every count above,
  and pyEfis's freeze monitor kills the process after 3 s without a frame. Section 7.1 bounds it.

### 7.1 Drawing cost (INS19)

B5 also bounds what a file costs to draw, measured from its geometry in canvas units, without
drawing it. Every file valid before INS19 that is not refused by this check reads exactly as
before. Three parts are bounded apart (INS20; INS19 bounded `draw` and `on_fail` as one part
of 144 drawn every frame):

- **The value-bound run**, drawn every frame, at most **16 canvas sides**. Take the elements of
  `draw` then `on_fail` in paint order, groups walked through (a group is not an element here,
  its children are). The run is every element from the first `pointer`, `readout` or
  `fill_bar` to the last, the static ones between them included. A file with none of those
  has an empty run.
- **The rest of `draw` and `on_fail`**, the static elements below and above the run, drawn
  once per cache key (section 8), at most **144**.
- **`art`**, drawn once per span, at most **256**.

The worked oil dial's run is its pointer, its pivot cap and its readout (1.6). Its face, limit
bands, ticks, labels, caption and `OFF` flag (97.8) are static: the pivot cap sits between two
value-bound elements, so it is drawn every frame to keep its place above the pointer.

**What sets the cost.** Measured offscreen with pyEfis's painter in the sandbox
(`docs/images/ins19/`); the Pi 5 was as fast or faster on the shapes timed on both:
- **How many times one path's outline crosses a row, not its total length.** The same 255
  canvas-crossing segments cost 10-45 ms drawn as 255 lines and 340-2330 ms drawn as one path
  (480 px). Qt rasterises each path on its own, and its cost grows with the edges that share a
  row.
- **Orientation, inside one dense path, up to 7x.** Near-horizontal edges are cheap and steep
  ones dear; a group's `rotate` turns one into the other.
- **Dashes.** Each dash is its own piece across the full width. 200 dashed arcs cost 41 s a
  frame.
- **Text above about 64 px a glyph**, which Qt draws as outlines instead of from its glyph
  cache: 32768 size-10 glyphs on a 100-unit canvas cost 0.16 s at 480 px and 7.1 s at 800 px.
- **The key's range is unknown when the file is checked.** Ticks and tick labels on an
  `aux.Min`/`aux.Max` range can draw the evaluator's 128 marks each.

Under the first candidate, outline length plus filled area, the costliest file per unit cost
41 times the cheapest real file at 480 px and 59 times at 800 px. Under the measure below it is
17 and 24 times, and the costliest per unit is a hostile shape, never a real file.

**The measure.** In canvas sides, where a side is the larger of `canvas.width` and
`canvas.height`. Lengths are straight-line (`sqrt(dx*dx + dy*dy)`); a curve's length is its
control polygon, which is never shorter than the curve. A group's `translate` and `rotate` do
not change any length, so groups are walked through. Every element counts, whatever its
`visible_if`.

For each path, with `S` its stroked length (0 with no stroke, or width 0), `F` its filled
outline (0 with no fill), `n` its segments, `w` its stroke width and `e` its extent (the larger
side of its points' bounding box):
- dashes `p = S * k / (2 * sum(max(d_i, 0.01 * w)))` for a dash pattern of `k` entries `d_i`
  (the painter keeps each entry at least a hundredth of the width), else 0;
- outline `O = (2 S + F + 0.3 w n + 2 w p) / side`;
- density `D = min(O / ((e + w) / side), 100)`, or 0 when `e + w` is 0;
- cost `O (1 + 0.03 D) + 0.001 (n + p)`.

A text, readout or tick label costs `0.05 + 0.2 size / side` per character. The paths and
characters each element draws:

| Element | Paths and characters |
|---|---|
| `line` | one path: `S` its length, `n` 1 |
| `polyline` | one path: `S` the sum of its segments, `n` points minus 1 |
| `polygon`, `pointer` | one path, closed: `S` and `F` its perimeter, `n` its points |
| `rect` | one path: `S` and `F` `2 (w + h)`, `n` 4, `e` the larger of `w` and `h` |
| `circle` | one path: `S` and `F` `2 pi r`, `n` 1, `e` `2 r` |
| `arc` | one path: `S` `r |sweep| pi / 180`, `n` 1, `e` `2 r` |
| `curve` | one path over its control polygon: `n` counts L, C, Q and Z; Z closes the subpath; a filled open subpath is closed |
| `text` | its characters; with `box`, one more path: `S` `size (1.2 c + 3.2)` for `c` characters, `n` 4, `w` 1, `e` `size (0.6 c + 0.4)` |
| `readout` | its mask's characters plus one, for a sign |
| `ticks` | one path per mark: `S` `length`, `n` 1, `e` `length` |
| `tick_labels` | per mark, the longest label: the digits of the larger end of a literal range, plus a sign if the range goes below 0, plus `decimals` and a point; 6 characters plus decimals on a key range |
| `bands` | on an angle scale, one path: `S` `r |scale sweep| pi / 180`, `n` 5, `w` its width, `e` `2 r`. On an axis, one filled path: `F` `2 L + 10 width` for an axis of length `L`, `n` 5, `e` the larger of `L` and width |
| `fill_bar` | one filled path: `F` `2 (L + width)`, `n` 4, `e` the larger of `L` and width |

Marks: on a literal range, `min(128, floor(|to - from| / every + 1e-9) + 1)`; on a key range,
128. An element the measure cannot read (a string or boolean where a number belongs, a `d`
outside its grammar) adds nothing: the schema pass refuses it.

The constants (0.3, 0.03, 100, 0.001, 0.05, 0.2) were fitted to 72 files timed in the sandbox
at 800 px, then rounded: the five real faces, the corpus, and the shapes above at both
orientations. They are `COST_*` in `instrument_description.py`; the configurator's twin uses
the same numbers.

**The caps.** From the real files with the headroom above:
- `art`: the five faces cost 24.4 (Mysid ASI), 50.7 (Badseed altimeter as
  `docs/images/ins14/alt_badseed.yaml`), 63.0 (Marek Cel ASI), 75.8 (three-pointer altimeter)
  and 108.6 (Marek Cel altimeter). 256 is 2.4 times the largest.
- The static part: the worked oil dial costs 97.8 at its worst-case key range (128 marks for
  each of its two ticks and its labels); the other valid corpus files cost 0 to 35. 144 is 1.47
  times the oil dial. INS19 set 144 for the whole of `draw` and `on_fail`, so no file valid
  under INS19 is refused for its static part.
- The run: the valid corpus files cost 1.0 to 3.2 (`valid/horizontal_bar.yaml`, two fill bars
  and a readout). The cap is set by time, not by the files: 16 is the largest round figure whose
  costliest shape per unit draws in one frame (33 ms) at 800 px on the Pi 5, with room for the
  image blits (INS20 timing below). It is 5 times the largest real run.

**Timing at the caps, Pi 5, INS19 (one part for all of `draw` and `on_fail`)** (pyEfis's
venv, Qt 6.8.2, offscreen, median of 5, pyEfis running on the same box;
`docs/images/ins19/README.md`). Size-10 text is the costliest shape per unit measured on the Pi
at 800 px:

| File | Span | Art, once per span | Draw and on_fail, each frame |
|---|---|---|---|
| INS19's `valid/drawing_cost_limits.yaml` (143.7 / 255.7) | 480 / 800 | 11 / 520 ms | 6 / 290 ms |
| The other at-cap shapes tried (size-20 text, rotated dense paths, filled stars, gradient circles, 16384-point rings) | 480 / 800 | 12-61 / 24-139 ms | 7-94 / 13-201 ms |
| `valid/oil_pressure_dial.yaml` (99.4), worst-case key range | 480 / 800 | - | 11 / 14 ms |

- **Art at its cap draws once in at most about 0.5 s at 800 px**, well under the 3 s freeze
  monitor.
- **Under INS19, `draw` at its cap was not one frame in the worst case**: 290 ms a frame at
  800 px. The project owner accepted that on 2026-12-20 (pyEfis#932), with INS20 to follow.

**Timing at the caps, Pi 5, INS20 (the split)** (same box and venv, through the widget, median of
7, a new value every frame, the key's range 0 to 100000 so ticks and labels draw 128 marks;
`docs/images/ins20/README.md`):

| File | Span | Before INS20, each frame | Cached frame | Static rebuild (frame after a key change) |
|---|---|---|---|---|
| `valid/drawing_cost_limits.yaml` (run 15.7, static 143.7, art 255.7) | 480 / 800 | 8.1 / 314.6 ms | 1.8 / 25.2 ms | 9.2 / 316.2 ms |
| `valid/oil_pressure_dial.yaml` (run 1.6, static 97.8), live / failed | 800 | 14.4 / 14.7 ms | 2.6 / 2.4 ms | 18.6 / 19.6 ms |
| Size-10 text in the run, at a run cap of 8 / 16 / 32 | 800 | - | 10.3 / 24.3 / 56.6 ms | - |
| Size-20 text in the run, at a run cap of 8 / 16 / 32 | 800 | - | 5.3 / 17.7 / 42.3 ms | - |
| Static parts at 144: size-20 text, rotated stars and dense polylines | 800 | 38-202 ms | 1.2-1.3 ms | 39-204 ms |

- **A file at the run's cap draws in one frame at 800 px: 25.2 ms**, the three-cap file with
  its art and static images blitted. A run cap of 32 would not (56.6 ms); 16 is the cap.
- **A static rebuild at its cap stays well under the 3 s freeze monitor: 316 ms at 800 px.** It
  happens once per cache key: a span, option, theme or limit change, or an input turning
  failed, old or annunciating. With a span change the art is drawn too (520 ms at its cap), so
  the worst first frame is under 0.9 s.
- **Small files pay the blits.** A file that was already cheap costs 0.1-0.5 ms more a frame
  (`valid/minimal.yaml`: 0.5 ms before, 0.6 ms cached, at 800 px). Every valid corpus file draws
  in under 2.6 ms a frame cached, at 800 px (`docs/images/ins20/pi5_corpus.jsonl`).
- Cost per unit still varies: the costliest file tried is 24 times the cheapest real file at
  800 px, and the costliest per unit sets the timing above. A shape costlier per unit than any
  tried would draw slower at the cap; the corpus holds the files that set the caps.

Corpus: `valid/drawing_cost_limits.yaml`, 0.3 under each of the three caps;
`invalid/b5_frame_cost.yaml`, `invalid/b5_static_cost.yaml` and `invalid/b5_art_cost.yaml`, 0.3
past each; and the four INS14 stress files as
`invalid/b5_cost_*.yaml`, each valid under every count limit. All are written by
`tools/described_art_corpus.py`.

## 8. Painting: the art and the static parts are cached

**The pyEfis painter renders the art ops once into an image per span and blits it each frame**
(INS14).
- **Why.** The measured uncached cost (section 1) is a large share of a frame, and the art
  never changes with the value.
- **What invalidates the cache:** span size (in device pixels, so the device pixel ratio too),
  the `art.visible_if` option, the instrument's `font_family` (art text with no `font` uses
  it), and the description itself. Not the theme:
  art colours are literals (section 3.1) and read nothing from it. A value change does not.
- **Memory.** The image costs width x height x 4 bytes: 0.9 MB at 480 px, 2.6 MB at 800 px.
  That is ordinary process memory, not the GPU's CMA pool.
- **Glyph timing.** Text in the cached image is drawn by the same `drawText` call at cache time
  (B8), so caching changes when the glyphs are drawn, not what is drawn.

**The static parts of `draw` and `on_fail` are cached too (INS20).** Each frame draws, back to
front: the art image, the image of the static elements below the value-bound run, the run's
ops, then the image of the static elements above the run (section 7.1 defines the run). Only
the run is evaluated and painted each frame.
- **Why.** Most of a described face is static: the face, the bands, ticks and labels, the
  captions. Cached, the worked oil dial's frame costs 2.6 ms on the Pi 5 at 800 px instead of
  14 ms, and a static part at its cap of 144 draws once instead of every frame.
- **The key is everything the static elements read but the value:** the span in device pixels,
  every instance option, the theme, the instrument's `font_family`, the description, and for
  each input its limits (`aux`), its annunciate flag and whether it is lost (failed or old).
  The bands dim, `on_fail` draws and a `role: label` text turns red from these. A change to any
  of them evaluates and draws the two images again on the next frame; a value change, and the
  bad flag, which colours only the run, do not.
- **Why two images, not one per static stretch.** A static element between two value-bound
  ones (the oil dial's pivot cap, over its pointer) must stay between them, so it is in the run
  and drawn every frame. Keeping the run contiguous bounds the cache at two images whatever
  the file holds, and lets the validator count the run without knowing which elements are
  visible.
- **What is drawn is the same.** The four parts concatenated are the display list evaluated in
  one piece (each element's ops read the inputs, never another element's ops). Composited from
  a transparent image, a pixel where translucent paint or an antialiased edge meets
  transparency rounds by 1 of 255 per channel from the list painted straight through; opaque
  content is exact. Where a file stacks many identical antialiased shapes on the same pixels,
  the straight-through path blends each edge once per shape in 8 bits and the difference grows
  with the stack: the two corpus files that stack by construction differ by up to 5 of 255
  (`valid/max_elements.yaml`, 255 circles on one spot) and 20 of 255 on under 2% of the span
  (`valid/drawing_cost_limits.yaml`, 63 texts on one line). Every valid corpus file is held to
  these bounds in every quality state.
- **Memory.** Two more images of the span at most: 2.6 MB each at 800 px.

The configurator twin may draw the art and the static parts as SVG nodes each time: a browser
composites a static subtree cheaply. Its validator computes the three cost parts.

## 9. Where conversion runs, and its test

**One converter, in the configurator** (Architecture, AER-8343).
- **Where.** `configurator/public/svg_art.js` in makerplane-data runs in the browser when a
  builder uploads an SVG in the Panel Editor (INS15).
- **How it parses.** The raw text is checked for a DOCTYPE internal subset or `ENTITY` first.
  Only then is it parsed with `DOMParser` as XML, which runs no script.
- **What is kept.** Only the converted description is saved; the SVG is discarded.

The configurator is where described files are authored, and config-pull ships them from there
(spec section 12). So conversion has one runtime need. A second converter in Python would
re-implement the whole SVG front end (CSS, transforms, arcs to cubics, named colours, font
mapping), and every future subset rule would land twice. That is the twin cost the
architecture register counts (`briefs/architecture_audit.md` section 4, D4-D5).

**Offline conversion is out of this design.** A builder without the configurator can still
hand-write an `art` block, which is valid on the same terms. If a Python or CLI converter is
wanted later, it is its own `needs-Bill` item that names its user and carries the twin cost.

**The converter's test is a corpus beside it** in makerplane-data: `svg_art` cases under the
configurator's test directory, with a `manifest.json` listing each case. Each case is an `.svg`
input with either its expected `art` block (numbers within 0.01) or the SVG and B rule ids it
must be refused under. The cases cover each subset row of section 2, each refusal, and the two
public-domain measured faces.

**The format keeps one authority.** A converted file, like a hand-written one, then goes
through the pyEfis validator and the evaluation corpus on pyEfis `dev` (spec section 9), which
the configurator's evaluator already runs against. The converter is a convenience in front of
the format, never an authority over it.

## 10. Versioning

**Additive inside version 1, not `makerplane.instrument/2`.** Under spec section 10, an additive
change (a new optional field, a new primitive) lands in the schema and the corpus together,
and keeps `format: makerplane.instrument/1`.
- **Nothing in an existing file changes meaning.** Every file valid today stays valid and draws
  the same.
- **A version 2 would buy no safety.** An older interpreter refuses a file with `art`, `curve`,
  `weight` or `gradient.*` under the closure (B1: unknown field) and draws the
  `INVALID INSTRUMENT` placeholder, never part of the instrument. A `format: .../2` would be
  refused under B9 with the same placeholder, and would force every existing file and corpus
  case to move.
- **What an older device logs.** A file with `art` is refused `B1 (file): unknown field 'art'`
  (positive control on `dev` by Architecture, AER-8343). A `curve` in `draw` is refused
  `B1 draw[n]: unknown field 'curve'`. That is a vaguer line than "unknown format", but not a
  wrong one (section 3.2 explains why the primitive is not called `path`).
- **The skew, stated plainly.** A builder who adds art to a gauge that works today gets the
  `INVALID INSTRUMENT` placeholder **in place of that gauge** on every device running pyEfis
  older than INS13 and INS14. It is the safe direction, never a partial drawing, but the gauge
  is gone from that panel until the device is updated. The configurator names the minimum
  pyEfis release beside an upload that uses art. That is a message, not a rule.
- **Release order.** INS13 and INS14 reach pyEfis `master` before INS15's upload reaches the
  configurator's `main` tier. The configurator deploys per tier (`dev`, `qa`, `main`), and
  config-pull writes a served file to whatever pyEfis the device runs. So the upload must not
  be live for builders before a released pyEfis can draw what it produces.
- **`makerplane.display_list/1` gains the `curve` op, gradient paint and `weight` the same way.**
  The two painters move with their evaluators, in INS14 and INS16.

## 11. Evidence

The prototype is **evidence only and not merged as product**. It is on the unmerged branch
`aer-8331/ins12-prototype-pd`, commit `a35c35a2`, under `ins12_prototype/`:
- `svg2art.py`, the converter;
- `render_art.py`, a QPainter painter and an SVG-node writer;
- `compose.py`, the art under v1 live parts;
- the timing scripts;
- the two public-domain source SVGs, and `fetch_measured.sh`, which fetches the three CC BY-SA
  faces by hash into a gitignored directory for measurement only.

Commands are in `docs/images/ins12/README.md`. The images show the two public-domain faces only
(see "Provenance of instrument art"); the table below keeps the parity numbers measured on all
five.

![Two public-domain faces. Each row: the source SVG in Chromium, the converted art painted by QPainter, the converted art as SVG nodes in Chromium. 300 px each, on grey.](images/ins12/faces_before_after.png)

Rows, top to bottom: Badseed altimeter, three-pointer altimeter (Bsayusd). Columns: source in
Chromium | converted, QPainter | converted, SVG nodes in Chromium.

| Face | Source vs converted (both Chromium): mean level difference, pixels off by more than 32 | Converted: SVG nodes vs QPainter |
|---|---|---|
| Mysid ASI (measured, no image) | 2.36, 2.35 % | 3.70, 2.59 % |
| Badseed altimeter | 2.41, 2.17 % (bold lost: the prototype has no `weight`) | 1.13, 1.00 % |
| Marek Cel ASI (measured, no image) | 0.19, 0.06 % | 0.65, 0.09 % |
| Three-pointer altimeter | 1.46, 1.09 % | 1.29, 0.62 % |
| Marek Cel altimeter (measured, no image) | 0.32, 0.19 % (the refused blur element left out) | 0.53, 0.04 % |

The largest painter differences are in text: QPainter and Chromium rasterise the same glyphs
differently. The sandbox has DejaVu Sans only, so both sides substitute it for every face's
font.

![The Badseed altimeter, left to right: the source; converted art with its needle, printed drum digits, red markers and amber badge removed, under a v1 pointer and readout at 700 ft; the same at 250 ft; the same failed.](images/ins12/alt_composed.png)

The art is a 0-9 hundreds dial, so one revolution of the v1 pointer is 1000 ft. The red markers
and the amber ALT badge are left out as B6 refuses them (section 5). The printed drum digits are
static art that would contradict the value, so a v1 readout takes their place. On fail, the art
stays, the pointer goes and `XXX` shows.

## 12. Build items

Published `needs-Bill` by INTAKE after Architecture's review of this format change (ORG-018),
each with its own Architecture line.

| Id | Issue | What | Est. |
|---|---|---|---|
| INS13 | [pyEfis#916](https://github.com/billmallard/pyEfis/issues/916) | Format: schema, validator, evaluator and evaluation-corpus additions (`art`, `curve`, gradients, `weight`, the B5 art limits, the `d` bound, display-list schema), with cases at each cap | M |
| INS14 | [pyEfis#918](https://github.com/billmallard/pyEfis/issues/918) | Painter: `curve` op, gradient paint, text weight, the art cache; Pi timing at the caps; bench captures of real art in each quality state for the project owner's look | M |
| INS15 | [makerplane-data#420](https://github.com/billmallard/makerplane-data/issues/420) | Converter `svg_art.js` and its corpus, the Panel Editor upload flow (preview live and failed side by side, the conversion report, refusal messages naming rule and element), and the minimum-release message | M |
| INS16 | [makerplane-data#419](https://github.com/billmallard/makerplane-data/issues/419) | Configurator evaluator and SVG painter twin for `art`, `curve`, gradients and `weight` | S |
| INS17 | [pyEfis#917](https://github.com/billmallard/pyEfis/issues/917) | A piecewise-linear scale, so the mapping can follow a printed non-linear face (section 6): schema, validator, evaluator and corpus | M |
| INS18 | [makerplane-data#421](https://github.com/billmallard/makerplane-data/issues/421) | The configurator evaluator twin of INS17 | S |
| INS19 | [pyEfis#932](https://github.com/billmallard/pyEfis/issues/932) | The drawing-cost limit (section 7.1): validator, corpus and the configurator validator twin together | M |
| INS20 | [pyEfis#942](https://github.com/billmallard/pyEfis/issues/942) | The static `draw` cache (section 8) and the split cost (section 7.1): painter, validator, corpus and the configurator validator twin together | M |

Order: INS13 first (corpus first), then INS14 and INS16, then INS15. INS15's upload reaches
the configurator's `main` only after INS13 and INS14 are on pyEfis `master` (section 10).
INS17 and INS18 are separate from art and come last.

## 13. Requirements

- **INSA-SUB-001:** The configurator's converter accepts every case the converter corpus lists as accepted and produces its expected `art` block, each number within 0.01.
- **INSA-SUB-002:** The configurator's converter refuses every case the corpus lists as refused, under the rule ids it names and no other; no SVG is stored or served.
- **INSA-SUB-003:** Text in an SVG becomes `text` in a shipped font or the instrument font, or the file is refused; the converter never outlines text.
- **INSA-FMT-001:** A file with `art` validates under `makerplane.instrument/1`; a file without it is read exactly as before.
- **INSA-FMT-002:** No art element can name an input, a value-bound primitive, a token or an option.
- **INSA-B6-001:** Red or amber in any art colour or gradient stop is refused under B6, by the converter and by the validator.
- **INSA-B7-001:** In every quality state the art is drawn unchanged, beneath the value-bound elements, and the family's fail look applies on top.
- **INSA-B5-001:** The validator refuses art past each limit of section 7, under B5.
- **INSA-B5-002:** The validator refuses, under B5, a file whose value-bound run costs more than 16 canvas sides, whose other `draw` and `on_fail` elements cost more than 144, or whose `art` costs more than 256, by the measure of section 7.1; the configurator's twin computes the same measure.
- **INSA-PAINT-001:** The pyEfis painter draws art from a cache that only span, `art.visible_if`, the instrument's `font_family` and the description invalidate.
- **INSA-PAINT-002:** The pyEfis painter draws the static elements of `draw` and `on_fail` outside the value-bound run from a cache that a value change does not invalidate, and each frame matches the whole display list painted straight through, in every quality state.
