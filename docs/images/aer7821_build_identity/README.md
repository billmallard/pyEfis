# BRF15 (AER-7821): build identity on the About screen

Offscreen renders of the About screen at 800x480, made from this branch with
stand-in gateway keys and a stand-in `status.json`:

- `about_known.png`: every source answers. The gateway publishes
  `GATEWAY_BUILD`, and the updater writes an `updater` block into `status.json`.
- `about_partial.png`: today's fix-gateway and pyefis-data, which publish
  neither. The gateway line keeps its version and says "build unknown", and the
  pyefis-data line says "unknown".

The pyEfis line is read live from the checkout the render ran in.

Regenerate from the repository root (DejaVu Sans stands in for DejaVu Sans
Condensed when only fonts-dejavu-core is installed):

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src \
  python3 docs/images/aer7821_build_identity/render_about.py \
  docs/images/aer7821_build_identity/about_known.png known
QT_QPA_PLATFORM=offscreen PYTHONPATH=src \
  python3 docs/images/aer7821_build_identity/render_about.py \
  docs/images/aer7821_build_identity/about_partial.png partial
```
