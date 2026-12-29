# AER-9370 / CHARTLBL1 evidence: install picker Charts rows

Rendered on the Pi 5 bench (10.110.10.199), 2026-12-29, by the pyEfis venv
(`~/pyEfis/.venv/bin/python`), offscreen at 1024x600, from the live catalog
the bench's updater returned (`~/pyefis-data-venv/bin/pyefis-data catalog --json`,
four chart packs: charts-alaska, charts-us-central, charts-us-east, charts-us-west,
each `name: "VFR Charts"`). The live display was not touched.

- `picker_dev.png` -- `origin/dev`: four rows all reading "VFR Charts".
- `picker_branch.png` -- this branch: Alaska, US Central, US East, US West.

Commands (on the Pi, `br/` and `dev/` are `git archive ... src` extracts):

    ~/pyefis-data-venv/bin/pyefis-data catalog --json > /tmp/aer9370_cat.json
    QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD/br/src  ~/pyEfis/.venv/bin/python cap.py picker_branch.png
    QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD/dev/src ~/pyEfis/.venv/bin/python cap.py picker_dev.png
