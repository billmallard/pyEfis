# Autopilot pictures

For [Autopilot](../../wiki/Autopilot.md).

| File | Size | How |
|---|---|---|
| `autopilot_panel.png` | 600 x 260 | `autopilot_panel`, default options (`layout: full`) |
| `ap_annunciator.png` | 600 x 44 | `ap_annunciator`, default options (`ap_position: left`) |

Both come from [`render_autopilot.py`](render_autopilot.py), 2026-11-30, pyEFIS
`dev` `83bc8ab`. It draws the shipped widgets offscreen against the in-memory
FIX database, with the autopilot keys defined as fix-gateway's `autopilot.yaml`
defines them. The reported state is the `STATE` table in the script: AP, FD and
YD on, `APLAT` GPS, `APVERT` VS with `VSSEL` +500, `APVERTARM` ALT, `ALTSEL` and
`APALTREF` 6500.

The mode strip is drawn on its own, so its 75 % black background shows over the
widget's default grey. On a screen it sits over the attitude display.

## Regenerate

From the repo root, with fontconfig able to find a DejaVu font directory:

```bash
GENERATE_SCREENSHOTS=1 PYTHONPATH=src QT_QPA_PLATFORM=offscreen \
    python -m pytest docs/images/autopilot/render_autopilot.py --no-cov -q -s
```
