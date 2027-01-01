# INS19 evidence: the drawing-cost limit (AER-8560, pyEfis#932)

The measure, the caps and the timing are in `docs/instrument_art_spec.md` section 7.1.
Everything here is numbers; there are no images.

## Files

| File | What |
|---|---|
| `cost_vs_time.py` | Paints every corpus file, the measured faces and about 50 hostile shapes, layer by layer, at the worst-case key range. The fit and the spreads in section 7.1 come from its output |
| `sandbox_480.jsonl`, `sandbox_800.jsonl` | Its output in the sandbox (x86-64, PyQt6 offscreen), one run per span, nothing else running |
| `one_path_vs_lines.py` | The same 255 canvas-crossing segments as one path and as 255 lines, at seven orientations |
| `at_cap_shapes.py` | Builds the at-cap candidates: the shapes costliest per unit, each scaled to sit just under its cap |
| `time_cap.py` | Times files layer by layer at 480 and 800 px, failed and not |
| `pi5_at_cap.jsonl` | `time_cap.py` on the Pi 5: the at-cap candidates, the oil dial, `art_face.yaml`, the Badseed altimeter, then `valid/drawing_cost_limits.yaml` and the rebuilt `valid/art_limits.yaml` |
| `pi5_widget.md` | `tools/time_described_art.py` on the Pi 5 for the last two: the widget's first frame (art cache miss) and later frames |

The three CC BY-SA faces are measured, never committed (art spec, "Provenance of instrument
art"). `cost_vs_time.py` reads them from the INS12 prototype's `out/` directory when `PROTO`
names it.

## Regenerate

The faces, in a scratch directory outside the repository:

```bash
git clone --depth 1 --branch aer-8331/ins12-prototype-pd https://github.com/billmallard/pyEfis.git proto
cd proto/ins12_prototype && sh fetch_measured.sh && mkdir -p out
for f in src/*.svg measured/*.svg; do python3 svg2art.py "$f" -o out/$(basename "$f" .svg).art.json; done
```

The sandbox timing, one span at a time with nothing else running (two runs in parallel slowed
each by up to 3x):

```bash
export QT_QPA_PLATFORM=offscreen REPO=$PWD PROTO=<scratch>/proto/ins12_prototype
PYTHONPATH=src:. python3 docs/images/ins19/cost_vs_time.py 480 > docs/images/ins19/sandbox_480.jsonl
PYTHONPATH=src:. python3 docs/images/ins19/cost_vs_time.py 800 > docs/images/ins19/sandbox_800.jsonl
QT_QPA_PLATFORM=offscreen python3 docs/images/ins19/one_path_vs_lines.py 480
```

The Pi 5 timing (pyEfis's venv, Qt 6.8.2), from a scratch copy of `src`, `tests/mock_db`,
`tests/__init__.py`, the files and the two scripts, under the bench lock. pyEfis kept running
on the box; the load average was under 0.5 before and after each run:

```bash
REPO=. python3 docs/images/ins19/at_cap_shapes.py atcap            # on the PC
export QT_QPA_PLATFORM=offscreen PYTHONPATH=src:.                     # on the Pi, in the copy
flock -w 900 /tmp/pyefis-bench.lock ~/pyEfis/.venv/bin/python time_cap.py atcap/*.yaml \
    conformance/instrument_description/valid/oil_pressure_dial.yaml \
    conformance/instrument_description/valid/art_face.yaml docs/images/ins14/alt_badseed.yaml
flock -w 900 /tmp/pyefis-bench.lock ~/pyEfis/.venv/bin/python time_cap.py \
    conformance/instrument_description/valid/drawing_cost_limits.yaml \
    conformance/instrument_description/valid/art_limits.yaml
flock -w 900 /tmp/pyefis-bench.lock ~/pyEfis/.venv/bin/python tools/time_described_art.py \
    conformance/instrument_description/valid/drawing_cost_limits.yaml \
    conformance/instrument_description/valid/art_limits.yaml --span 480 800
```

The `cost` in each Pi row is `drawing_cost` as committed: recomputed for every timed file,
it matches to 1e-9. The timings do not depend on the measure.
