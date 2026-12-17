# FUELT2d evidence: the FUELQt.redDepth red band (AER-8269)

Offscreen renders of the three gauge types on a 0-39 gal tank (Min 0, Max 39),
with the builder's `lowWarn` 10 and `lowAlarm` 5 where named. Each sheet is
drawn at 2x, nearest-neighbour, on the kiosk's black background.

With a band, each gauge also draws a thin mark at zero in the pointer's
colour (Bill on pyEfis#905, AER-8278). On the bars it runs past both ends
of the pointer; on the arc it runs radially past both edges of the band,
and past the needle's tip. So it still shows when the tank reads empty.

| Sheet | Columns, left to right |
|---|---|
| `sheet_vbar.png` | vertical bar with the stock fuel-tank options: today (no band), band 4 at 20 gal, band 4 at 0 gal, band 4 with no limits |
| `sheet_hbar.png` | horizontal bar, same four cases |
| `sheet_arc.png` | arc gauge, same four cases |

Regenerate from the repo root:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. \
    python3 docs/aer-8269-evidence/render_evidence.py OUT --sheets
```

## No band draws the same as dev

Without `--sheets` the script writes nine no-band renders (three gauges x
today's key without the aux, `redDepth` 0, and no limits). Run it once with
`PYTHONPATH` on a `dev` checkout's `src` and once on this branch, then
`cmp` each pair. At pyEfis `dev` `fcab95d4`, and again with the zero mark at `dev`
`a9e00d24`, all nine were byte-identical.
