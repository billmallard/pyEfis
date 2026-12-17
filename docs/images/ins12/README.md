# INS12 evidence images

For `docs/instrument_art_spec.md` section 11 (AER-8331). Both images were made by the
throwaway prototype on the unmerged branch `aer-8331/ins12-prototype-evidence`, commit
`ad9aee56`, directory `ins12_prototype/`. Its README has the exact commands.

| File | What |
|---|---|
| `faces_before_after.png` | Five faces, one per row: the source SVG in headless Chromium, the converted art painted by QPainter, and the converted art written as SVG nodes and shown in headless Chromium. 300 px each, on `#707070` |
| `asi_composed.png` | The Mysid ASI: the source; converted art (needle, Vne radial and painted arcs removed) under a version 1 pointer, bands and readout at 120 kt and at 40 kt; the same failed. 400 px each, on black |

Rendered in the agent sandbox with Qt 6 offscreen (`QT_QPA_PLATFORM=offscreen`) and Chromium
headless shell 1234, both with DejaVu Sans as the only font, so every face's font is
substituted on both sides.

The faces come from Wikimedia Commons; these renders are derived from them:
- Mysid, CC BY-SA 3.0, `File:Airspeed_indicator.svg`;
- Badseed, public domain, `File:Altimeter.svg`;
- Marek Cel and Commons contributors, CC BY-SA 4.0, `File:Airspeed_Indicator_mk.svg`;
- Bsayusd, public domain, `File:3-Pointer_Altimeter.svg`;
- Marek Cel, CC BY-SA 3.0, `File:Altimeter_marekcel.svg`.

The images derived from the CC BY-SA faces are shared under the same licence.
