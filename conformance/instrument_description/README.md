# Conformance corpus -- `makerplane.instrument/1`

The cases both instrument-description evaluators are held to (pyEfis INS9, the
configurator INS10). The contract is `docs/instrument_description_spec.md`; the schemas are
`src/pyefis/editor/instrument_description.schema.json` and
`src/pyefis/editor/instrument_display_list.schema.json`.

- `manifest.json` lists every file and what it must do: `valid`, or the one rule id it must
  be refused under. The tests refuse a file that is not listed.
- `valid/` -- accepted. `oil_pressure_dial.yaml` is the study's worked example and the first
  case. `limits.yaml` and `max_elements.yaml` sit exactly at each bound.
- `invalid/` -- each is `valid/minimal.yaml` with one change, named in its header comment and
  prefixed by its rule id.
- Instrument art (INS13, `docs/instrument_art_spec.md`): `valid/art_face.yaml` and
  `valid/curve_in_draw.yaml` carry evaluation cases; `valid/art_limits.yaml` sits at every art
  limit at once. It and the `invalid/b5_*` files one past each art limit are too large to write
  by hand: `tools/described_art_corpus.py --write` generates them and `--check` (run by the
  tests) holds them to it.
- Drawing cost (INS19 and INS20, `docs/instrument_art_spec.md` section 7.1):
  `valid/drawing_cost_limits.yaml` sits just under the three cost caps (the value-bound run,
  the rest of `draw` and `on_fail`, and `art`); `invalid/b5_frame_cost.yaml`,
  `invalid/b5_static_cost.yaml` and `invalid/b5_art_cost.yaml` are just past them; `invalid/b5_cost_*.yaml` are the four
  INS14 stress files, valid under every count limit. The same tool writes them. A twin must
  compute the measure exactly as section 7.1 defines it: the at-cap and past-cap files are
  0.3 canvas sides from the caps.
- `display_list/` -- samples for the display-list schema.
- `cases/` (INS9) -- a description, options, state and span with the expected display list.

Check a file by hand:

```bash
PYTHONPATH=src python -m pyefis.editor.instrument_description conformance/instrument_description/valid/*.yaml
```

Run the corpus and the mutation check:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python -m pytest tests/editor/test_instrument_description.py --no-cov -q
```

Add a rule's case here before the rule's code: the side that lags goes red.

A format change and its configurator twin land in turn, not together. pyEfis and
makerplane-data each require this check against the other's `dev`, so open the twin in
makerplane-data under **the same branch name** as the pyEfis PR. pyEfis CI reads a
same-named makerplane-data branch on a pull request (`.github/workflows/ci.yml`, "Pick the
configurator twins' ref"), so the pyEfis PR goes green and merges first. The twin then
passes against pyEfis `dev` and merges. Between the two merges, other PRs in either repo
see the mismatch, so merge the twin promptly.
