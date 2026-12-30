# DSC2 evidence: descriptor work changes no render

DSC2 (pyEfis#1073) gives every option of the moving map, the synthetic-vision
view and the attitude indicator a group, a tier, a unit, a range and a
builder-facing help. None of that reaches the widget, so a render of each
instrument must be identical before and after.

- `moving_map_before_after.png`, `atitude_indicator_before_after.png`: left
  `origin/dev`, right this branch, `tools/render_instrument.py` with no options.
  The two halves are pixel-identical; so are renders with every attr option set
  to its declared default.
- `virtual_vfr_before_after.png`: the synthetic-vision view does not render
  offscreen (it needs GL), so the tool draws its placeholder on both sides.
  The option diff is the evidence for it.
- `option_diff.txt`: every option's descriptor fields compared between the two
  trees. Only presentation fields and ranges moved.

## Part 2: the HSI

The second DSC2 PR sorts the HSI's 30 options, and gives the shared
background-opacity option (on the HSI and four other instruments) a group,
tier, unit and a builder-facing help.

- `horizontal_situation_indicator_before_after.png`: left `origin/dev`,
  right the branch, `tools/render_instrument.py` with no options. The two
  halves are pixel-identical; so are the airspeed dial, altimeter dial,
  altimeter trend tape and heading display, which share background opacity.
- `option_diff_hsi.txt`: the same field-by-field comparison. Only
  presentation fields moved, and no option gained a range.

## Part 3: the gauge family

The third DSC2 PR sorts the vertical and horizontal bar gauges, the arc gauge
and the numeric display. Most of their options come from shared helpers (the
knob options, the fuel tank, the unit switches), so sorting a helper sorts it
on every gauge at once; the altimeter dial and tape share the altitude unit
switch.

- `gauges_before_after.png`: rows top to bottom vertical bar, horizontal bar,
  arc, numeric display; left `origin/dev`, right the branch,
  `tools/render_instrument.py` with no options. Each pair is pixel-identical;
  so are the altimeter dial and tape. The numeric display overflows the
  tool's square box on both sides.
- `option_diff_gauges.txt`: the field-by-field comparison, with the 27
  options that gained a range listed at the top.

## Part 4: the altimeter tape and the flight plan

- `part4_before_after.png`: top the altimeter tape, bottom the flight plan;
  left `origin/dev`, right the branch, `tools/render_instrument.py` with no
  options. Each pair is pixel-identical.
- `option_diff_part4.txt`: the field-by-field comparison, with the 6 options
  that gained a range listed at the top.

## Part 5: the COM and NAV radios

- `part5_before_after.png`: top the COM radio, bottom the NAV radio; left
  `origin/dev`, right the branch, `tools/render_instrument.py` with no
  options. Each pair is pixel-identical.
- `option_diff_part5.txt`: the field-by-field comparison. Only presentation
  fields moved, and no option gained a range.

## Part 6: the annunciator and the autopilot panel

- `part6_before_after.png`: top the annunciator, bottom the autopilot panel;
  left `origin/dev`, right the branch, `tools/render_instrument.py` with no
  options. Each pair is pixel-identical.
- `option_diff_part6.txt`: the field-by-field comparison. Only presentation
  fields moved, and no option gained a range.

## Part 7: value text and the transponder

- `part7_before_after.png`: top value text, bottom the transponder; left
  `origin/dev`, right the branch, `tools/render_instrument.py` with no
  options. Each pair is pixel-identical. (Value text overflows the tool's
  square box on both sides.)
- `option_diff_part7.txt`: the field-by-field comparison. Only presentation
  fields moved, and no option gained a range.

## Part 8: the audio panel and the nav status line

- `part8_before_after.png`: top the audio panel, bottom the nav status line;
  left `origin/dev`, right the branch, `tools/render_instrument.py` with no
  options. Each pair is pixel-identical. (The nav status line draws its
  no-data look in the tool, on both sides.)
- `option_diff_part8.txt`: the field-by-field comparison. Only presentation
  fields moved, and no option gained a range.

## Part 9: the autopilot mode annunciator and the button

- `part9_before_after.png`: top the autopilot mode annunciator, 720x70,
  seeded with an engaged autopilot and yaw damper (unseeded it draws an
  empty black strip); bottom the button, which the tool draws as its
  placeholder. Left `origin/dev`, right the branch. Each pair is
  pixel-identical. The strip was rendered with:
  `tools/render_instrument.py ap_annunciator --width 720 --height 70 --seed
  '{"APENG":1,"YDENG":1,"APLAT":"HDG","APLATARM":"GPS","APVERT":"VS","APVERTARM":"ALT","VSSEL":500}'`
- `option_diff_part9.txt`: the field-by-field comparison; it is the
  evidence for the button. Only presentation fields moved.

## Part 10: the airspeed tape and the altimeter trend tape

- `part10_before_after.png`: left to right airspeed tape before, after,
  altimeter trend tape before, after; `tools/render_instrument.py` with no
  options against `origin/dev` and the branch. Each pair is pixel-identical.
- `option_diff_part10.txt`: the field-by-field comparison, with the one
  option that gained a range listed at the top.

## Part 11: the CAS window and the CAS marker

- `part11_before_after.png`: top the CAS window; middle and bottom the CAS
  marker in its two flash phases. Left `origin/dev`, right the branch,
  `tools/render_instrument.py` with no options. Each pair is pixel-identical.
  The marker flashes on the clock while its demo message is unacknowledged,
  so a before and an after rendered a moment apart can land in different
  phases; the two pairs shown were each rendered back to back in one phase,
  and each tree drew both phases.
- `option_diff_part11.txt`: the field-by-field comparison. Only presentation
  fields moved, and no option gained a range.

## Part 12: the remaining short lists

- `part12_before_after.png`, at half size: each pair is `origin/dev` then
  the branch, `tools/render_instrument.py` with no options. Row by row:
  about, checklist; fuel load, heading display; listbox, static text; tab
  section, VSI (PFD); weather page, weston. The listbox and weston draw the
  tool's placeholder, so the option diff is their evidence. Every pair is
  pixel-identical except the about page's build line, which reads
  "(modified)" on the branch because it was rendered from an uncommitted
  tree; the differing box is that line alone, (191,37)-(242,46) at full
  size.
- `option_diff_part12.txt`: the field-by-field comparison, with the one
  range change listed at the top.

## Regenerate

From a checkout of this branch, with a second worktree of `origin/dev` at `$DEV`:

```bash
export QT_QPA_PLATFORM=offscreen
for t in moving_map atitude_indicator virtual_vfr horizontal_situation_indicator \
         vertical_bar_gauge horizontal_bar_gauge arc_gauge numeric_display \
         altimeter_tape flight_plan com_radio nav_radio \
         annunciator autopilot_panel value_text xpdr \
         audio_panel nav_status airspeed_tape altimeter_trend_tape \
         cas_window cas_marker; do
  PYTHONPATH=src python3 tools/render_instrument.py $t -o after_$t.png
  (cd $DEV && PYTHONPATH=src python3 tools/render_instrument.py $t -o before_$t.png)
done
```

The option diff dumps each `Prop` of `REGISTRY` from both trees and compares
them field by field:

```python
import json, sys
from pyefis.screens.screenbuilder_factory import REGISTRY
out = {}
for t, spec in sorted(REGISTRY.items()):
    for p in spec.properties:
        out[f"{t}.{p.name}"] = {k: repr(getattr(p, k)) for k in (
            "kind", "default", "enum", "apply", "bindable", "token", "source",
            "multi", "resolves", "label", "help", "minimum", "maximum", "step",
            "group", "tier", "unit", "depends_on", "doc")}
json.dump(out, open(sys.argv[1], "w"), indent=0, sort_keys=True)
```
