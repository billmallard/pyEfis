# GOMISS5 evidence: Fly the missed also sets ALT SEL

Real `FlightPlan` widget renders (not mock-ups) at the MAP's suspend
(`FPLSTATE` 3, `FPLSUSPMAP` 1), at the page's 649 px width, in DejaVu Sans
Condensed, the page's font. Per case: `*_strip_page.png` is the whole page
before the press and `*_strip_2x.png` its MAP strip, 2x nearest-neighbour;
`*_pressed_page.png` is the page after the press, once the engine has taken
the RESUME, and `*_message_2x.png` its message strip, 2x nearest-neighbour.
The red `LOI` in the header is the synthetic bus (no integrity input), not
part of this change.

| Case | Bus at the press | MAP strip | After the press |
|---|---|---|---|
| `fill` | ALT at the MDA (2120), ALT SEL 2120 | `Fly the missed: right turn, ALT SEL 4600` | ALT SEL 4600; `ALT SEL 4600: the missed approach altitude at BOYVA` |
| `fill_vs_climb` | VS +700 selected, still sinking at 300 fpm | the same | the same |
| `straight` | RNAV 05 with 3000 coded at BUYBA (synthetic), ALT | `Fly the missed: straight ahead, ALT SEL 3000` | ALT SEL 3000 |
| `descending` | GM-11: VS -700 toward ALT SEL = MDA, 150 ft above it | `Fly the missed: right turn to BOYVA` | ALT SEL 2120; `Descending: ALT SEL left at 2120` |
| `above` | GM-4: the pilot set ALT SEL 5000 | `Fly the missed: right turn to BOYVA` | ALT SEL 5000; `ALT SEL left at 5000: above the airplane` |

Measured ink width against the width each strip line is given (the left half
of the strip, 316 px), from the script's output:

```
fill: KTRI RNAV 09, ALT at the MDA: the press sets 4600
  'MAP: STRAIGHT AHEAD 096°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4600': 15 px font, 274 of 316 px fits
  after the press: ALTSEL 4600, message 'ALT SEL 4600: the missed approach altitude at BOYVA'
fill_vs_climb: VS +700 selected, still sinking: the press sets 4600
  'MAP: STRAIGHT AHEAD 096°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4600': 15 px font, 274 of 316 px fits
  after the press: ALTSEL 4600, message 'ALT SEL 4600: the missed approach altitude at BOYVA'
straight: KTRI RNAV 05 (coded 3000 here), ALT: straight ahead
  'MAP: STRAIGHT AHEAD 050°': 19 px font, 246 of 316 px fits
  'Fly the missed: straight ahead, ALT SEL 3000': 15 px font, 307 of 316 px fits
  after the press: ALTSEL 3000, message 'ALT SEL 3000: the missed approach altitude at BUYBA'
descending: GM-11: VS -700 toward ALT SEL = MDA: ALT SEL left
  'MAP: STRAIGHT AHEAD 096°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn to BOYVA': 15 px font, 238 of 316 px fits
  after the press: ALTSEL 2120, message 'Descending: ALT SEL left at 2120'
above: GM-4: the pilot set 5000 above the airplane: left
  'MAP: STRAIGHT AHEAD 096°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn to BOYVA': 15 px font, 238 of 316 px fits
  after the press: ALTSEL 5000, message 'ALT SEL left at 5000: above the airplane'
```

Made with, from the repository root:

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/gomiss5/render.py docs/evidence/gomiss5
```

`docs/images/flightplan/map_strip_altsel_2x.png` (the wiki's picture) is a
copy of `fill_strip_2x.png`. Positions are synthetic; only the procedure
coding and the vertical state on the bus matter here.
