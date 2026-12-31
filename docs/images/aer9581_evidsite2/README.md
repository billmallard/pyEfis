# EVIDSITE2: the attitude display before and after AI-ANN-001 acts

The two pictures on the test-evidence site's walkthrough page (`ai-ann-001.html`), which
follows AI-ANN-001 from its FAA source to the display. Both are 320x320, 1:1, drawn by
the real `atitude_indicator` widget, offscreen, over the in-memory mock FIX database,
through the IFLAG1 tool (`docs/images/aer6952_iflag/README.md`).

- `before.png`: the demo pose, every flag clear.
- `after.png`: the same pose with `PITCH` alone marked failed after the screen is built,
  as a source that fails in flight. ALAT and TAS stay valid. The attitude is removed
  and the red XXX takes its place, level and centred.

Each image has a sidecar (`<image>.json`, `docs/evidence.md`) naming the commit that
drew it. A second render of `before.png` was byte-identical to the first, so the
render is deterministic.

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src:$PWD"
# Fonts: a fontconfig file listing a directory of DejaVu Sans TTFs, in
# FONTCONFIG_FILE, and the same directory in IFLAG_FONT_DIR.
D=docs/images/aer9581_evidsite2
python tools/render_flag_states.py --out x --one atitude_indicator normal $D/before.png
python tools/render_flag_states.py --keys PITCH --out x --one atitude_indicator fail $D/after.png
python tools/evidence_sidecar.py $D/before.png --commit <sha> \
    --run "local: tools/render_flag_states.py --one atitude_indicator normal" \
    --device "Linux container, Qt offscreen, DejaVu Sans fonts"
python tools/evidence_sidecar.py $D/after.png --commit <sha> \
    --run "local: tools/render_flag_states.py --one atitude_indicator fail --keys PITCH" \
    --device "Linux container, Qt offscreen, DejaVu Sans fonts"
```

`tests/tools/test_verification_report.py` fails if either image or its sidecar goes
missing or stops matching.
