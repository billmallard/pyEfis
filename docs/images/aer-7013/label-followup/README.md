# ADF label follow-up (AER-7013, Bill's ruling 2026-12-01)

Two changes to the ADF pointer label, after pyEfis #675:

1. The looked-up ident is drawn at alpha 205 instead of 150: a mid cyan
   (or mid amber, when the label is amber) instead of a dark teal. Against
   black, the contrast ratios are about 16.7:1 for the readout, 10.6:1 for the
   new ident and 5.8:1 for the old one.
2. OFF reads `2 ADF OFF` in cyan, with no frequency, no `X`, no ident and no
   needle. No-station stays amber with the frequency and an `X`.

- `labels_zoom4x.png`: the pointer-2 label at 4x nearest-neighbour. The first
  row is the ident at the old alpha 150; then ADF with HGT heard, no station
  (400 kHz), 209 kHz with HGT not heard (the amber ident), ANT and OFF.
- `sheet_1x.png`: the same states at 1x, in the `top_panel` and `corners`
  readout layouts. HSIO1 (#696) removed the arc view and the north_up and
  track_up orientations, so the HSI is the heading-up rose only.

The red NAV flag comes from the mock database's unseeded GPS deviation keys.
Fonts: DejaVu Sans stands in for DejaVu Sans Condensed here.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 tools/render_hsi_adf_evidence.py \
        --navaids <makerplane-data>/navaids/2613/navaids.sqlite \
        [--font DejaVuSans.ttf] docs/images/aer-7013/label-followup

`../sheet_1x.png` and `../labels_zoom4x.png` are the #675 renders from the
earlier version of this tool, with four orientation columns and a corners
column.
