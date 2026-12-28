# Direction boards (AER-9284) -- board only, not for merge

Three candidate house directions (A Float, B Frame, C Slate) shown beside today's look on
four surfaces: the PFD core, one engine cluster, the panel editor and the test evidence
page. The question, the five theme decisions per direction, the trades and the
measurements are on the board page in the workspace
(`makerplane/briefs/design_boards/2026-12-28-house-direction/README.md`).

`board/` holds the tiled images. In each, left to right and top to bottom: today, A, B, C.

| File | What it shows |
|---|---|
| `board/pfd-day.png` | PFD core (tapes, VSI, HSI) over synthetic vision, day palette |
| `board/pfd-night.png` | The same over the night palette |
| `board/readout-detail-2x.png` | The airspeed and altitude readouts, day, 2x nearest-neighbour |
| `board/engine.png` | One engine cluster on the panel ground |
| `board/editor.png` | The live dev panel editor with an HSI selected |
| `board/report.png`, `board/report-results.png` | The live test evidence page, top and results |

## How they were made

- `src/pyefis/instruments/helpers/direction.py`: `PYEFIS_DIRECTION=float|frame|slate`
  picks a direction; unset, every widget draws exactly as `dev`.
- Scenes: `tools/svs_capture.py --offscreen` on the Beelink from this branch, 1280 x 1100,
  `--scene-palette day|night`, lat 39.57 lon -105.0, 9,500 ft, heading 250, pitch 3, roll -8,
  each cropped to rows 230 to 1030.
- PFD and engine: `tools/direction_board.py pfd --scene <frame> --fonts <B612 dir> --out ...`
  and `tools/direction_board.py engine --fonts <B612 dir> --out ...`.
- Web: `DIR=<direction|today> SURFACE=editor|report OUT=<dir> FONTS=<B612 dir> node
  tools/direction_boards/capture_web.mjs` injects `fonts.css`, `tokens-<direction>.css` and
  `<surface>.css` into the live page (the editor opens in scratch mode and saves nothing).

B612 is from github.com/polarsys/b612 (SIL OFL 1.1), registered at render time; nothing
here bundles it (FONT1, #1074, does).
