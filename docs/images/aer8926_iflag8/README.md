# IFLAG8 navigation text flag looks (AER-8926, pyEfis #707)

Evidence for the IFLAG8 change: `nav_status`, the `flight_plan` header and list, and the
moving map's ND waypoint block each draw their keys' flags. Grey on old or bad, a red
`XXX` on fail, `--:--` for an ETE the engine marks bad (ground speed under 30 kt).

- `iflag8_states.png`: normal / old / bad / fail for the three, cut to the part IFLAG8
  changes, each row's scale in its label (nearest-neighbour).
- `moving_map_nd.png`: the whole IFLAG1-style sheet for the moving map in ND mode, the
  states forced on the ND block's keys (FPLSTATE, FPLPHASE, WPNAME, WPDIS, WPETE).
  `moving_map_nd_summary.json` is its summary. It is not in the inventory's
  `summary.json`: that row stays the position render (INS5). The ETA is now + WPETE, so
  two renders a second apart differ in that line (`normal2` is not 0 here).
- The re-rendered inventory sheets are `../aer6952_iflag/flight_plan.png` and
  `../aer6952_iflag/nav_status.png`.

## How they were made

On a Linux sandbox, offscreen Qt, at pyEfis `3bd42d04` (this branch, code committed, tree
clean). DejaVu came from matplotlib's bundled fonts.

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src:$PWD"
export IFLAG_FONT_DIR=/path/to/dejavu
python tools/render_flag_states.py --out /tmp/iflag --types nav_status flight_plan
python tools/render_flag_states.py --out /tmp/iflag --sheets /tmp/iflag/sheets --types nav_status flight_plan
python tools/render_flag_states.py --nd --out /tmp/iflag_nd --types moving_map
python tools/render_flag_states.py --out /tmp/iflag_nd --sheets /tmp/iflag_nd/sheets
python docs/images/aer8926_iflag8/compose.py /tmp/iflag /tmp/iflag_nd docs/images/aer8926_iflag8/iflag8_states.png
```

`compose.py` needs the DejaVu fonts loaded the same way (run it with `IFLAG_FONT_DIR` set,
through `render_flag_states._load_fonts_from_env`, as the sandbox had no system fonts).
