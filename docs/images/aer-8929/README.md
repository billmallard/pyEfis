# NDHB1 bench strips: the ND selected-heading bug (AER-8929, pyEfis#711)

Real `MovingMap`, real layer workers, the Beelink bench's own data packs
(`/data/makerplane-data`) and fonts (B612, as on its live map), the mock FIX
database seeded per scene, rendered offscreen by
`tools/render_nd_evidence.py`. These are offscreen renders from scratch
trees under `~/bench-scratch/aer-8929/` on the Beelink (2026-12-25), not a
photo of the glass: nothing touched the bench's display or its checkout.

Pose: the G11a pose (34.380 N 120.000 W, `TRACKM` 072, 10 NM, toward KSBA).

| Scene (strip order, left to right) | `HEADBUG` | Expected |
|---|---|---|
| `approach` | 085 | cyan bug 13 deg right of the top |
| `hdgold` | 085, old | the same bug grey |
| `hdgfail` | 085, failed | no bug |
| `hdgaft` | 160 | 88 deg right: no bug on the EXPANDED arc, on the CTR rose |

- `hw_*` -- 800x480, the 7-inch EFIS panel; `panel_*` -- 650x1000, the
  bench's map panel.
- `*_strip.png` -- the four full frames side by side.
- `*_bug_x3.png` -- `approach`, `hdgold`, `hdgfail` cropped 120x60 px round
  the bug and enlarged 3x, nearest-neighbour.

`nd_mode` off renders from the branch and from `dev` (`4ffbdada`) were
byte-identical at both sizes (`cmp` in `render.sh`).

## Commands

```sh
# sandbox: trees from git archive (src tools tests/mock_db tests/__init__.py)
#   branch = 44e7b71b, dev = 4ffbdada (+ the branch's render_nd_evidence.py)
ssh pyefis@10.110.10.241 'flock -w 300 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer-8929/render.sh'
# then, in the sandbox, PIL pastes the four frames per size/mode into a strip
# and crops/enlarges the bug (box centred on the cyan pixels of `approach`).
```
