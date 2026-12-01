# ADF on an HSI bearing pointer (ADF2, AER-7013, pyEfis#629)

Offscreen renders of the HSI at the Pi 5 panel size (432 x 425), with
`bearing2_source: adf1`, pointer 1 on VOR1 and the CDI on GPS. The aircraft
is 15 NM north-west of Hunter Liggett NDB (HGT, 209 kHz), heading 130.

- `sheet_1x.png`: rows are the receiver states (ADF with HGT heard, no
  station at 400 kHz, ANT, OFF), and columns are heading_up, north_up,
  track_up, arc and the `corners` layout.
- `labels_zoom4x.png`: the pointer-2 label of each state at 4x
  nearest-neighbour, so you can see the lighter looked-up ident.

The red NAV flag comes from the mock database: its GPS deviation keys are not
seeded. It is not part of this change.

Every pointer is turned on by real taps on the BRG tab. The script asserts each
state before it saves: BRG2SRC written as 4, the label text, needle drawn or
not, and the ident. The ident comes from the real NASR 2613 navaids pack, which
has four NDBs on 209 kHz (GF, HGT, ITR, ZFP), so the nearest one is the one
being chosen. Fonts: these were rendered with DejaVu Sans standing in for
DejaVu Sans Condensed, which is not installed in the render environment.

Regenerate:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 tools/render_hsi_adf_evidence.py \
        --navaids <makerplane-data>/navaids/2613/navaids.sqlite \
        [--font DejaVuSans.ttf] docs/images/aer-7013
