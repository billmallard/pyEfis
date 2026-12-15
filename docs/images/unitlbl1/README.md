# UNITLBL1 evidence (pyEfis#876)

`cht_props_before.png` and `cht_props_after.png`: a CHT vertical bar gauge
(`dbkey: CHT11`) selected in the configurator editor, properties panel from
the FIX key field down to the pressure switch, rendered at 2x. Before is the
schema built from `dev`, after is the schema built from this branch. The
editor page is makerplane-data `configurator/public/editor.html` at its `dev`
tip (7250a03); fonts are the sandbox's DejaVu fallback, not the deployed font.

Regenerate:

```
PYTHONPATH=src python3 -m pyefis.editor.schema -o /tmp/schema_after.json
git stash push src && PYTHONPATH=src python3 -m pyefis.editor.schema -o /tmp/schema_before.json; git stash pop
for v in before after; do
  PW=/path/to/playwright-core CHROME=/path/to/chrome-headless-shell \
  PUBLIC=/path/to/makerplane-data/configurator/public SCHEMA=/tmp/schema_$v.json \
  node docs/images/unitlbl1/capture.mjs docs/images/unitlbl1/cht_props_$v.png
done
```
