# FRAME1 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`.

## Frame rates

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| beelink-1win-dev | 2 | 30.1-30.2 | 28.7-29.0 (Airspeed_Tape) | - | 46-49 | 0.83-0.88 | 76-80 | 13.0-14.3 (10.0-11.1 / 1.4 / 1.6-1.8) |
| beelink-1win-fix | 2 | 30.1 | 29.0 (Airspeed_Tape) | - | 48 | 0.88 | 80 | 14.5-14.7 (11.3 / 1.5 / 1.8) |
| beelink-six-dev | 2 | 18.6-20.3 | 18.5-20.2 (Airspeed_Tape) | 16.9-18.0 (Altimeter) | 63-71 | 0.96-0.98 | 85-87 | 15.1-15.2 (12.1 / 1.3 / 1.7) |
| beelink-six-fix | 2 | 20.0-21.0 | 19.9-21.0 (Airspeed_Tape) | 18.0-18.7 (Altimeter) | 61-64 | 0.98 | 87 | 14.5-15.3 (11.4-12.2 / 1.4 / 1.7) |
