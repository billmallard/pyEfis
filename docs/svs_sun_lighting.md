# SVS terrain lit by the real sun: spike finding (SVSSUN1)

Backlog item SVSSUN1, pyEfis #871, board AER-8174. Low priority, a spike: it
decides whether real-sun lighting is worth an option, not whether to make it
the default.

## Decision

Bill, 2026-12-15 (AER-8174): accepted the recommendation below. No build
item follows; the `sun_lighting` option stays off and unused.

## Recommendation

**Do not build real-sun lighting as a pilot option.** On the four preview
scenes it costs more than it gives:

- **It darkens the whole scene, not just the shadow sides.** Flat ground is
  lit by the sine of the sun's elevation. Under the fixed light it gets 88% of
  full brightness. With a winter sun at 10 deg it gets 46%, and at dusk (2 deg)
  37%. Measured ground luminance falls 35-55% at morning, late afternoon and
  dusk on every scene, and 11-42% even at noon in December.
- **Looking into a low sun flattens the relief.** Mountains and approach
  at the morning render (sun ahead of the nose) have less luminance
  spread than under the fixed light (std 13.5 vs 14.2, 15.4 vs 16.4). The
  slopes you can see face away from the sun and all sit at the ambient floor.
  This is the condition NASA's flight trials tied to ridge/valley inversion
  (below).
- **The terrain-awareness colours hold, because of an existing floor.** The
  amber/red/magenta bands cover exactly the same pixels under every light, and
  their luminance drops only 1-14%, because `hazard_light()` never lights a
  hazard band below `HAZARD_LIGHT_FLOOR` (SVSSHADE1). What shrinks is the
  brightness gap between them and the safe terrain around them: on the
  coastal scene the ground is 38 luma levels brighter than the bands under the
  fixed light, 5 brighter in the morning, and 5 darker at dusk. Hue still
  separates them.
- **The gain is real but narrow.** With the sun behind or beside the view
  (noon, late afternoon), relief in the mountains reads more strongly than
  under the fixed light (approach std 26.0 at noon vs 16.4), and the shadow
  side matches the window.

If Bill wants the window match anyway, the build item I would propose is
narrower: **take the sun's azimuth only, keep the light's elevation pinned
high, and leave the overall exposure where it is today.** Shadows would fall
on the same side as outside, with no darkening at low sun and no low-angle
illusion. That variant is **not rendered or tested here**; it would be the
build item's first step to prove it. My recommendation is to not file it
unless that window match matters to him.

## What certified and research SVS do

- **FAA AC 20-167A** (EVS/SVS/CVS airworthiness, 12/6/16), para 2.2.3.3, lists
  "Color, shading, shadowing, and texturing" among terrain presentation
  factors and states "This AC does not establish criteria for these items."
  Its flight-test appendices (D, E) list "Representative sun angles" as a test
  condition. That is about the outside sun's effect on a sensor or HUD image,
  not a rendered light.
- **AC 25-11B** (10/07/14), Appendix C, C.80 defines shading as a coding and
  blending method, including for SVS, and sets no light-direction criterion.
  **AC 23.1311-1C**, the **AIM** (2026-07-09) and **FAA-H-8083-15B** were
  searched for SVS terrain shading or light source and say nothing about it.
- **NASA** (Bailey, Parrish, Kramer, Harrah, Arthur, *Technical Challenges in
  the Development of a NASA Synthetic Vision System Concept*, NATO RTO, 2002):
  an evaluation pilot reported "an occasional inversion illusion ... they would
  interpret a valley as a ridge, and a ridge as a valley." Raising the
  renderer's light source from 45 deg to 67 deg "seemed to eliminate the
  problem", and "for mountainous terrain, 67 degrees seemed to be a good
  compromise between providing some relief shading while allowing enough light
  to clearly distinguish ridges." Real sun at 2-30 deg in winter sits below
  both of those angles.
- **Gulfstream / Honeywell SV-PFD**: Flight Global describes "a day-time
  computer-generated view of terrain ahead lit in synthetic midday sun"
  (*Vision in Vogue: Synthetic vision systems the new norm*). That is a fixed,
  high, synthetic light.
- I found no published source saying a certified SVS lights terrain from the
  real sun position. Garmin's SVT pilot's guides were not searched for this
  spike.

## What was built (spike branch)

- `src/pyefis/instruments/ai/sun_position.py`: solar azimuth and elevation
  from UTC and position. It uses the Meeus (*Astronomical Algorithms*, 2nd ed.)
  chapter 25 low-precision solar coordinates and the chapter 12 sidereal time,
  the NOAA Solar Calculator's algorithm. No new dependency.
  `tests/instruments/ai/test_sun_position.py` pins it to Meeus examples 7.a,
  12.a and 25.a and to the NREL SPA worked example (NREL/TP-560-34302:
  azimuth 194.340 deg, unrefracted elevation 39.872 deg; ours 194.340 and
  39.872).
- `svs_gl.py`: the vertex shader's constant `normalize(vec3(-1, 1, 2))` is now
  `normalize(u_sun_dir)`. The renderer uploads `(-1, 1, 2)` unless the new SVS
  option `sun_lighting` is true (default false). When it is true it uploads
  the real sun direction, falling back to the fixed light when the sun is down.
  `sun_time_utc` pins the clock (ISO 8601) for captures.
- `tools/svs_capture.py --sun-utc <ISO8601>` turns it on for one capture.
- **Default unchanged, byte for byte.** With the option off the terrain
  program compiles `dev`'s exact vertex shader text
  (`svs_gl.terrain_vert_body(False)`); only with it on is the fixed light line
  swapped for `normalize(u_sun_dir)`. On the Beelink after merging SVSNIGHT1,
  this branch (`c8a91c0`) and `dev` (`b00bb3c`) render the coastal pose to the
  same PNG with the day palette (sha256 `a580621a...4561d`) and with the night
  palette at dimmer 30 (`6914787a...27fa`). Two runtime routes failed this
  check by one pixel at one level, deterministically: uploading the fixed
  vector through a uniform, and selecting between uniform and literal on a
  flag.
- **With the night palette or the dimmer.** The two compose:
  `sun_lighting` sets only the light's direction, and the scene palette and
  dimmer (SVSNIGHT1) set its strength. Alert terrain keeps the day strength
  from the sun's direction. With the sun down, the direction falls back to the
  fixed light.

  ![night palette at dimmer 30, sun lighting off vs sun at noon](images/aer-8174/night_sun_coastal.png)

Not covered: the CPU tiers, the moving map's hillshade and the configurator's
JS twin of the shader still use their own fixed light; the `clearance`
shading mode (no hazard light floor there) was not rendered; the sun is
geometric, without refraction or terrain-cast shadows; night is out of scope
(SVSNIGHT1).

## Renders

All four preview poses (`tools/export_svs_preview_patch.py` SCENES), terrain
only, 800x600 offscreen on the Beelink, at commit `b0a77d6`. The date is
2026-12-15, the low-sun season. Times are picked by sun elevation, not clock:
morning is the sun rising through 10 deg, noon is the highest sun, late
afternoon is the sun setting through 10 deg, and dusk is 2 deg. Commands,
times and the sheet script are in `docs/images/aer-8174/`.

Each sheet, left to right: fixed light, morning, noon, late afternoon, dusk.

![coastal](images/aer-8174/sheet_coastal.png)
![mountains](images/aer-8174/sheet_mountains.png)
![approach](images/aer-8174/sheet_approach.png)
![final](images/aer-8174/sheet_final.png)

## Measurements

Made by `docs/images/aer-8174/compose.py` on the full-size frames. "Ground"
is the lower half of the frame minus sky, water and hazard-band pixels.
"Hazard" is amber, red and magenta pixels. Luma is Rec. 709, 0-255.

| scene | light | UTC | ground luma | lower-half luma std | hazard px | hazard luma |
|---|---|---|---|---|---|---|
| coastal | fixed | - | 105.8 | 11.9 | 24161 | 68.1 |
| coastal | morning | 2026-12-15T16:01:25Z | 67.8 | 13.0 | 24161 | 62.7 |
| coastal | noon | 2026-12-15T19:54:25Z | 93.8 | 14.3 | 24161 | 67.6 |
| coastal | afternoon | 2026-12-15T23:48:25Z | 66.3 | 14.1 | 24161 | 62.7 |
| coastal | dusk | 2026-12-16T00:35:25Z | 57.9 | 14.5 | 24161 | 62.7 |
| mountains | fixed | - | 122.9 | 14.2 | 3541 | 75.0 |
| mountains | morning | 2026-12-15T15:29:24Z | 56.7 | 13.5 | 3541 | 67.5 |
| mountains | noon | 2026-12-15T19:02:24Z | 70.9 | 17.1 | 3541 | 67.5 |
| mountains | afternoon | 2026-12-15T22:37:24Z | 68.5 | 18.3 | 3541 | 67.3 |
| mountains | dusk | 2026-12-15T23:28:24Z | 65.2 | 16.7 | 3541 | 67.2 |
| approach | fixed | - | 113.6 | 16.4 | 26985 | 58.8 |
| approach | morning | 2026-12-15T15:27:55Z | 59.6 | 15.4 | 26985 | 50.7 |
| approach | noon | 2026-12-15T19:06:55Z | 82.4 | 26.0 | 26985 | 51.9 |
| approach | afternoon | 2026-12-15T22:46:55Z | 74.2 | 22.9 | 26985 | 50.9 |
| approach | dusk | 2026-12-15T23:36:55Z | 68.1 | 20.1 | 26985 | 50.7 |
| final | fixed | - | 105.9 | 10.4 | 10512 | 82.3 |
| final | morning | 2026-12-15T16:01:29Z | 58.2 | 9.7 | 10431 | 77.6 |
| final | noon | 2026-12-15T19:54:29Z | 85.4 | 9.4 | 10489 | 80.4 |
| final | afternoon | 2026-12-15T23:48:29Z | 58.4 | 10.1 | 10431 | 77.8 |
| final | dusk | 2026-12-16T00:35:29Z | 48.3 | 10.8 | 10431 | 77.6 |

The final scene's hazard count moves by up to 81 pixels. The band rule reads
clearance only, never light, so this is the colour classifier: darker pixels
at band edges crossing its thresholds. Not checked pixel by pixel.
