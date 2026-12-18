# APTGT2 evidence: the VSSEL box on the PFD VSI

`vssel_box.png`, 2x nearest neighbour. Top row: the real `VSI_PFD` at 64 x 440 px.
Bottom row: the real `Alt_Trend_Tape` (`altimeter_trend_tape`) at 67 x 393 px, its size
on the Beelink PFD at 1920 x 1080. Each panel is on a screen stand-in with a real
`EncoderController`, from the in-memory FIX database. Left to right:

1. VS the active mode, VSSEL +500: green border, value in the bug colour, bug on the scale.
2. ALT hold, VSSEL -700: white border, no bug (the bug keeps its VS-active gate).
3. VSSEL failed: dashes.
4. `focus: VSSEL` (as the Tessera VS SEL key sends): the focus ring.
5. Two inner-knob detents: +700, written to the bus.
6. VS failed: the red X covers the scale (below the header on the trend tape); the box
   stays above it.
7. `vs_box: false`: no box, and the scale (and the trend tape's header) take the full
   height again.

On the top row the magenta dot sits at 0 in every panel: `VSI_PFD` starts its dot at 0 and moves it on
the next VS change, which a static render never sends. That is how dev behaves too.

Regenerate (fonts from a DejaVu directory; without one the labels draw as boxes):

```sh
QT_QPA_PLATFORM=offscreen FONT_DIR=<dir of DejaVu *.ttf> python3 docs/images/aptgt2/render.py
```
