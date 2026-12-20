# Legacy screen pictures

For [Legacy](../../wiki/Legacy.md).

| File | How |
|---|---|
| `screen_ems.png` | [`render_ems.py`](render_ems.py), 2026-11-30, pyEFIS `dev` `83bc8ab` |
| `screen_radio.png` | [`render_radio.py`](render_radio.py), 2026-12-14, pyEFIS `dev` `25db2da` |

`render_ems.py` builds the shipped EMS screen (`src/pyefis/config/screens/ems.yaml`
with the shipped preferences) offscreen at 1280 x 720, with the sample engine
data of `tests/screenshots/generate_screenshots.py`. Two things differ from the
screen on a device:

- The attitude bundle (`includes/ahrs/virtual_vfr.yaml`) needs OpenGL, which
  the offscreen platform does not have, so it is left out and its area is
  black.
- The button bars are left out and the `BUTTONS` flag is off, as for the other
  generated preset screens.

`render_radio.py` builds the shipped Radio screen (`src/pyefis/config/screens/radio.yaml`)
the same way, with the same two differences. The ADF head's mode key is a
button inside the screen rather than a button bar, so it is drawn.

For the EMS, the sample data defines four cylinders (`CHT11`-`CHT14`, `EGT11`-`EGT14`), so
the EGT and CHT groups draw four bars each.

## Regenerate

From the repo root, with fontconfig able to find a DejaVu font directory:

```bash
GENERATE_SCREENSHOTS=1 PYTHONPATH=src QT_QPA_PLATFORM=offscreen \
    python -m pytest docs/images/legacy/render_ems.py docs/images/legacy/render_radio.py --no-cov -q -s
```
