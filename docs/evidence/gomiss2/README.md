# GOMISS2 evidence: the strip at the missed approach point

Real `FlightPlan` widget renders (not mock-ups), suspended at the MAP
(`FPLSTATE` 3, `FPLSUSPMAP` 1), at the page's 649 px width, in DejaVu Sans
Condensed, the page's font. `*_page.png` is the whole page at 1x;
`*_strip_2x.png` is the strip, 2x nearest-neighbour.

| Case | Strip |
|---|---|
| `ktri09_right` | `MAP: STRAIGHT AHEAD 096°` / `Fly the missed: right turn to BOYVA` |
| `ktri05_straight` | `MAP: STRAIGHT AHEAD 050°` / `Fly the missed: straight to BUYBA` |
| `left_turn` | `MAP: STRAIGHT AHEAD 096°` / `Fly the missed: left turn to ZEBBA` (synthetic fix) |
| `pilot_susp` | the pilot's own SUSP: header badge `SUSP`, no strip |

Measured ink width against the width each line is given (the left half of the
strip, 316 px), from the script's output:

```
ktri09_right: badge 'MAP'
  'MAP: STRAIGHT AHEAD 096°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn to BOYVA': 15 px font, 238 of 316 px fits
ktri05_straight: badge 'MAP'
  'MAP: STRAIGHT AHEAD 050°': 19 px font, 246 of 316 px fits
  'Fly the missed: straight to BUYBA': 15 px font, 226 of 316 px fits
left_turn: badge 'MAP'
  'MAP: STRAIGHT AHEAD 096°': 19 px font, 246 of 316 px fits
  'Fly the missed: left turn to ZEBBA': 15 px font, 228 of 316 px fits
pilot_susp: badge 'SUSP'
```

Made with, from the repository root:

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/gomiss2/render.py docs/evidence/gomiss2
```

Positions are synthetic; only the procedure coding (a climb to 2,000 ft, then
a DF leg with or without a coded turn) matters to the strip.
