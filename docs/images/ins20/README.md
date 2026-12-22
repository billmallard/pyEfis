# INS20 evidence: the static `draw` cache and the split cost (AER-8691, pyEfis#942)

The measure, the caps and the timing are in `docs/instrument_art_spec.md` sections 7.1 and 8.
Everything here is numbers; there are no images.

## Files

| File | What |
|---|---|
| `at_cap_shapes.py` | Builds the at-cap candidates: INS19's costliest shapes per unit, each scaled to sit just under a cap. `frame_*` files put them in the value-bound run (between two pointers), `static_*` files below it |
| `time_split.py` | Times files through the widget at 480 and 800 px, live and failed: the whole list painted every frame (as before INS20), a frame from the caches, and a frame after the static cache is dropped |
| `pi5_candidates.jsonl` | `time_split.py` on the Pi 5: three corpus files and the at-cap candidates, run with the per-frame cap at 8, 16 and 32 to pick it |
| `pi5_corpus.jsonl` | `time_split.py` on the Pi 5 for every valid corpus file as committed, `valid/drawing_cost_limits.yaml` (all three caps) among them |

## Regenerate

The Pi 5 timing (pyEfis's venv, Qt 6.8.2), from a scratch copy of `src`, `tests/mock_db`,
`tests/__init__.py`, the files and `time_split.py`, under the bench lock. pyEfis kept running on
the box; the load average was under 0.5 before and after each run:

```bash
for cap in 8 16 32; do REPO=. python3 docs/images/ins20/at_cap_shapes.py atcap$cap $cap; done   # on the PC
export QT_QPA_PLATFORM=offscreen PYTHONPATH=src:.                                             # on the Pi, in the copy
flock -w 900 /tmp/pyefis-bench.lock ~/pyEfis/.venv/bin/python time_split.py FILE...
```

`pi5_candidates.jsonl` names the size-10 and size-20 text files `_cap8` and `_cap32` for the
runs at those caps; the rest are at 16 and 144. The cost in each row is `drawing_cost` as
committed.
