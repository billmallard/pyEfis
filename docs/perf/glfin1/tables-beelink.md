# FRAME1 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`.

## Frame rates

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| beelink-1win-dev | 2 | 6.9-30.1 | 6.8-29.0 (Airspeed_Tape) | - | 49-333 | 0.74-0.88 | 71-80 | 14.3-14.6 (11.1-11.3 / 1.4 / 1.8-1.9) |
| beelink-1win-fix | 2 | 30.1 | 29.0 (Airspeed_Tape) | - | 48 | 0.88 | 80 | 14.5-14.7 (11.3 / 1.5 / 1.8) |
| beelink-six-dev | 2 | 18.6-20.3 | 18.5-20.2 (Airspeed_Tape) | 16.9-18.0 (Altimeter) | 63-71 | 0.96-0.98 | 85-87 | 15.1-15.2 (12.1 / 1.3 / 1.7) |
| beelink-six-fix | 2 | 5.5-20.0 | 5.4-19.9 (Airspeed_Tape) | 3.4-18.0 (Altimeter) | 64-376 | 0.75-0.98 | 72-87 | 13.3-15.3 (10.4-12.2 / 1.1-1.4 / 1.7) |
