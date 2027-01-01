# CASCLIP1 (AER-8846): the CAS window clipping a line's detail

Frames of the CAS window at the Beelink managed screen's CAS-tab pane size
(662 x 665 px, `lines: 5`, `font_percent: 1`, from
`~/makerplane/pyefis/config/screens/managed.yaml` on the bench; the pane
measured off fix-gateway `doc/evidence/aer-8623-fgcmon/xplane/xp1/frames/miscompare.png`),
rendered on the Beelink with its own fonts and Python venv, 2026-12-24.
The Beelink has no condensed face, so "DejaVu Sans Condensed" falls back to
DejaVu Sans Bold there, as on its live glass.

These are renders of the widget alone, not grabs of the composed screen. The
bench gateway's CAS plugin rewrites the list every second, so the FGCMON lines
cannot be planted on the live screen without tripping the monitors. The pane
holds nothing but the window, so the frame is what the tab shows below its tab
bar. Lines are drawn acknowledged (steady), so each frame is one flash phase.

| File | Tree |
|---|---|
| `before-*.png` | `dev` at 4e8bc155 |
| `after-*.png` | this branch: the line and its detail on one line (what the PR ships) |
| `twoline-*.png` | this branch with `Message.line` joining text and detail with `\n` instead of two spaces: the detail on a second line (the alternative look, not shipped) |
| `compare-<scene>.png` | the three side by side |

Scenes: `miscompare` (AP MISCOMPARE + HANDS ON THE CONTROLS, warning),
`limit` (AP LIMIT + HANDS ON THE CONTROLS, warning), `mistrack` (AP MISTRACK,
caution, no detail), `all3` (the three together, one text size for the block).

## Commands

Three source trees side by side in one directory (`before/src`, `after/src`,
`twoline/src`), with `render.py`, `run.sh` and `montage.py` from here:

```sh
git archive 4e8bc155 src | tar -x -C before
cp -r src after/ ; cp -r src twoline/
sed -i 's/"{}  {}".format(self.text, self.detail)/"{}\\n{}".format(self.text, self.detail)/' \
    twoline/src/pyefis/instruments/cas/model.py
mkdir out && ./run.sh        # on the Beelink: ~/pyefis-venv/bin/python, offscreen
```
