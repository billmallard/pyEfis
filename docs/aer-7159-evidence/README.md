# DCLTR4 evidence (AER-7159, billmallard/pyEfis#693)

Rendered on the Beelink bench (`~/bench-scratch/aer-7159`, offscreen, the
real `MovingMap`, real layer workers and the installed makerplane-data packs,
mock FIX database; the live display was not touched). 800x480, KSBA,
track 250, 20 NM, fixes and airways on.

- `panel_closed.png` -- level 0, the LAYERS key at the bottom left.
- `panel_open.png` -- level 0, the panel open, every toggle on (filled).
- `panel_mixed.png` -- level 1 (hides roads and rivers), ROADS turned off:
  AIRPORTS..AIRWAYS filled (on), ROADS an outline (off), RIVERS dimmed with
  DCLTR (on, hidden by the level).

The bench has no rivers pack installed (`rivers/current/rivers.sqlite` is
missing), so no river lines draw; the RIVERS toggle is unaffected.

Regenerate (branch checkout, on a box with the data and fonts):

    QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \
        docs/aer-7159-evidence/render_layer_panel.py --out out/

Guardrail (no change at level 0 with every toggle on), on dev `3625d7d0`
and the branch, with `layer_panel` and `layer_keys` unset:

    QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \
        tools/render_map_style_evidence.py --lat 34.4262 --lon -119.8404 \
        --track 250 --range 20 --fixes --airways --styles standard --out guard/

Both wrote `map_standard.png` with sha256
`d0ce1e5cba7f6bc8944d243fa719975837098708b1fab4ce9641e16a36794ed7`.
