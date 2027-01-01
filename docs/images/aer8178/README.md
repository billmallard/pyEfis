# FUELC9 evidence: the FUELREMX readout under the fuel bars (AER-8178)

Captured on the Beelink bench (1920x1080, the glass's resolution) on
2026-12-15, from a scratch checkout of this branch at d82f113 running the
stock EMS screen offscreen against the bench's live fix-gateway. The bench's
own display was not touched: its checkout was staged for another review, and
its live PFD is a Configurator layout that does not use this include.

- `ems_off_nofeed.png`: `FUEL_COMPUTER` off (the shipped default). Unchanged.
- `ems_on_feed.png`: `FUEL_COMPUTER` on, `FUELREMX` written at 38.4 every 0.5 s.
- `ems_on_nofeed.png`: `FUEL_COMPUTER` on, after the writer stopped: the last
  value, greyed by the key's `old` flag (tol 2000 ms).
- `fuel_bars_strip.png`: the fuel-bar corner of the three, left to right;
  `_2x` is the same, nearest-neighbour 2x.

No X-Plane was running, so the other keys read their idle or failed values.

Reproduce (on the bench, from `~/bench-scratch/aer8178` holding a clone of
this branch as `pyEfis/`):

    flock -w 120 /tmp/pyefis-bench.lock sh ./cap.sh off nofeed off_nofeed.png
    flock -w 120 /tmp/pyefis-bench.lock sh ./cap.sh on feed on_feed.png
    flock -w 120 /tmp/pyefis-bench.lock sh ./cap.sh on nofeed on_nofeed.png

`cap.sh` (beside this file) copies the stock config, sets the EMS screen at
1920x1080 with aural alerts off, sets `FUEL_COMPUTER`, optionally writes
`FUELREMX;38.4` to netfix on 127.0.0.1:3490, and grabs with SIGUSR1. The
crops are `(1480, 680, 1920, 1080)` of each frame.
