# Simulator runs on the test-evidence page (BRF31)

The Simulator runs section of the published test-evidence page, rendered by
`tools/verification_report.py page --sim` from fix-gateway's simulated-flight
record.

- `sim_runs.png`: the record fix-gateway's gate wrote when it flew every
  committed profile and recording with the BRF31 change (fix-gateway
  `50f8c7ca93`). The page names `381225239b`, the dev commit that change sat on,
  because the record was written before the change was committed. All 21
  flights pass; the first flight's checks are expanded.
- `sim_runs_one_failing.png`: the same record with one check of
  `fp8-ksmx-rnav30-missed` edited by hand to fail, so the failing row and its
  first failure are visible. Synthetic: no flight failed.

The section was cut out of `index.html` (header and the Simulator runs
section only) before the screenshot, and one `<details>` was opened.

Regenerate:

```bash
# fix-gateway checkout
PYTHONPATH=src python -m tests.sim.profile_gate --record sim_flights.json \
  --repo billmallard/fix-gateway --sha "$(git rev-parse HEAD)" --ref dev \
  --run-url https://github.com/billmallard/fix-gateway/actions/runs/0
# pyEfis checkout
python tools/verification_report.py page --sim ../fix-gateway/sim_flights.json \
  --safety docs/safety --out site
chrome-headless-shell --no-sandbox --hide-scrollbars --window-size=1150,1600 \
  --screenshot=sim_runs.png file://$PWD/site/index.html
```

The run link in these captures points at a placeholder run id (0); in CI it is
the fix-gateway run that flew the profiles.
