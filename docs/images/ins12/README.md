# INS12 evidence images

For `docs/instrument_art_spec.md` section 11 (AER-8331). Both images were made by the
throwaway prototype on the unmerged branch `aer-8331/ins12-prototype-pd`, commit `a35c35a2`,
directory `ins12_prototype/`. Its README has the exact commands.

## Sources

Under the spec's "Provenance of instrument art" rule (Bill, 2026-12-17), every image here is
made from a public-domain face only. Each image and the faces it shows:

| File | What | Source of each face |
|---|---|---|
| `faces_before_after.png` | Two faces, one per row: the source SVG in headless Chromium, the converted art painted by QPainter, and the converted art written as SVG nodes and shown in headless Chromium. 300 px each, on `#707070` | Row 1: Badseed, `File:Altimeter.svg`, Wikimedia Commons, public domain. Row 2: Bsayusd, `File:3-Pointer_Altimeter.svg`, Wikimedia Commons, public domain |
| `alt_composed.png` | The Badseed altimeter: the source; converted art (needle, printed drum digits, red markers and amber badge removed) under a version 1 pointer and readout at 700 ft and at 250 ft; the same failed. 400 px each, on `#707070` | Badseed, `File:Altimeter.svg`, Wikimedia Commons, public domain. The pointer, hub and readout are pyEfis's own version 1 painter |

Pages: https://commons.wikimedia.org/wiki/File:Altimeter.svg and
https://commons.wikimedia.org/wiki/File:3-Pointer_Altimeter.svg.

The spec also cites three CC BY-SA faces (Mysid, `File:Airspeed_indicator.svg`; Marek Cel and
Commons contributors, `File:Airspeed_Indicator_mk.svg`; Marek Cel, `File:Altimeter_marekcel.svg`).
They were measured only. No image of them, and none of their paths, is in this repository.

## How they were made

Rendered in the agent sandbox with Qt 6 offscreen (`QT_QPA_PLATFORM=offscreen`) and Chromium
headless shell 1234, both with DejaVu Sans as the only font, so every face's font is
substituted on both sides. The two rows of `faces_before_after.png` are pixel-identical to the
same rows of the five-face image they replace.
