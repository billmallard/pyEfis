# IFLAG1 flag-state renders (AER-6952)

Evidence for [`docs/instrument_flag_inventory.md`](../../instrument_flag_inventory.md):
what every instrument type in `screenbuilder_factory.REGISTRY` draws in each FIX quality
state.

- `<type>.png`: one contact sheet per type, 1:1, left to right: **normal** (demo values,
  flags clear), **old**, **bad**, **fail** (each set on every key the instrument reads, after
  the screen is built), **zero, clean** (every key at 0, flags clear: a never-written `tol` 0
  key), **never written** (zero plus old, set before the build: a never-written key whose
  `tol` ran out), **missing key** (the gateway does not define the keys). A cell with orange
  text is an outcome, not a picture: `raises: KeyError(...)` means the constructor raised,
  so the screen is lost.
- `<type>.png.json`: the evidence sidecar (`docs/evidence.md`).
- `summary.json`: per type and state, the render kind and the number of pixels that differ
  from the baseline (normal for the flag states, zero for never written), including the
  `*_boot` variants (the flag set before the build) and a second normal render
  (`normal2`) that proves each render is deterministic.

## How they were made

On a Linux sandbox, offscreen Qt, against pyEfis `dev` `ed62732f` plus the tool commits
on this branch:

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src:$PWD"
# where DejaVu is not at /usr/share/fonts, point the tool at a directory of TTFs:
export IFLAG_FONT_DIR=/path/to/dejavu
python tools/render_flag_states.py --out /tmp/iflag            # about 25 min, 418 renders
python tools/render_flag_states.py --out /tmp/iflag --sheets docs/images/aer6952_iflag
cp /tmp/iflag/summary.json docs/images/aer6952_iflag/
python -m pytest tests/safety/test_instrument_flag_inventory.py --no-cov -q
```

`--types a b c` limits a run to some types (the summary is merged). The full run was split
into three shards by type, merged, and the heading tape re-run after the missing-key state
learned `get_item(key, True)` (its sidecar names that later commit).

**IFLAG5 re-render (AER-7226, 2026-12-03).** The 21 types whose missing-key state raised
were re-rendered with `--types` on that branch (which carries IFLAG6, AER-7227), and their
sheets re-composed. Only the `missing` state was copied into `summary.json`: the other
states' counts are IFLAG1's, so a later fix's boot rows are not mixed in here.

**IFLAG2 re-render (AER-8756, 2026-12-23).** `arc_gauge`, `horizontal_bar_gauge`,
`vertical_bar_gauge`, `numeric_display` and `value_text` were re-rendered in every state with
`--types` on that branch, their sheets re-composed and their `summary.json` entries
replaced: old and never written now draw the fail look, bad keeps the number in amber.
Fonts came from `FONTCONFIG_FILE` pointing at a DejaVu fonts.conf.

**IFLAG7 re-render (AER-8925, 2026-12-25).** `airspeed_box`, `atitude_indicator`,
`heading_display`, `heading_tape`, `turn_coordinator` and `vsi_dial` were re-rendered in
every state with `--types` on that branch, their sheets re-composed and their `summary.json`
entries replaced: old and never written now draw each one's fail look (old, old_boot and
fail counts are equal for all six). Fonts came from `FONTCONFIG_FILE` pointing at a DejaVu
fonts.conf.

**IFLAG8 re-render (AER-8926, 2026-12-25).** `flight_plan` and `nav_status` were re-rendered
in every state flying a plan (`render_flag_states.py` `PLAN_TYPES`: published through the
bridge before the build, none in the zero, never-written and missing states), with
flight_plan's drawn engine outputs added to its forced keys and its ETE column shown, and
nav_status as an 800x60 strip. Their `summary.json` entries were replaced. The moving map's
ND block is in `../aer8926_iflag8/`, outside this summary.

**When to re-run.** After changing how any instrument draws old, bad, fail or a missing
key: re-run the tool for that type, re-compose its sheet, copy `summary.json`, and update
its row. The test reads the committed `summary.json`; it does not render, so it cannot see
a widget change whose author did not re-run the tool.

## What these renders cannot show

- `virtual_vfr` (GL) and `weston` do not render offscreen; `button` is config-driven. Their
  sheets are the labelled placeholders, and their rows come from the code.
- A trend needs a rate: the trend tapes draw no bar from a constant value in any state.
- A flash or a timed alert: the CAS window and marker sit inside their 5 s boot grace, so
  the local `CAS FAIL` is not drawn; their differences are the flash phase.
- The demo pose clamps nothing: the tool redefines the demo keys with real ranges, since
  `render_instrument`'s auto-define is 0..100.
