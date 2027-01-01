# Fuel computer on the panel (FUELC4)

Backlog item FUELC4 (pyEfis#814), capability CAP-304. Brief: fix-gateway
`doc/fuel_computer.md`, ratified by Bill on AER-7686 (2026-12-10); the keys
are in fix-gateway `doc/fuel_keys.md`.

fix-gateway's `fuel` plugin integrates the fuel flow on the bus into fuel
used, and subtracts it from a fuel load the pilot sets. pyEfis shows its
outputs and sends the pilot's load. **The display computes no fuel figure.**
Every number on the strip is a key the plugin writes, and the control sends
the pilot's choice and shows the plugin's answer (roadmap section 9,
"Governing rule").

## The strip

`includes/fuel/fuel_computer.yaml`, placed on the stock EMS2 page in the band
under the bars (rows 101-110, columns 82-184):

| Label | Key | Widget |
|---|---|---|
| USED | `FUELUSED`, gal | `numeric_display`, one decimal |
| REM | `FUELREM`, gal | `numeric_display`, one decimal |
| END | `ENDUR`, s | `numeric_display`, `value_format: "h:mm"` |
| FUEL LOAD | `FUELSTAT`, `FUELCMD`, `FUELCMDACK`, `FUELMSG` | `fuel_load` |

`FUELREM` fails until a load is set, and reads bad while `FUELSTAT` carries
RESTORED or GAP. `ENDUR` carries `FUELREM`'s flags and reads bad while the
flow is 0. Each shows in the numeric gauge's existing failed (`XXX.X`,
`XX:XX`) or stale (grey) look; nothing new is drawn for them.

`value_format: "h:mm"` is new on `numeric_display`: the value is read as
seconds and shown as hours and whole minutes. The minutes are cut, never
rounded up, so an endurance never reads longer than the gateway's figure.

The `fuel` plugin ships off. On an install without it the strip reads stale,
and a FUEL LOAD line draws NO REPLY.

## The fuel-load control (`fuel_load`)

The tile shows FUEL LOAD, the load's status from `FUELSTAT` as words (NO LOAD
SET, LOAD SET, RESTORED: CONFIRM, FLOW GAP, or NO FUEL COMPUTER when the key is
stale or absent), and the last line's answer. A touch opens a panel over the
page:

- **A verb:** FULL, TABS, SET, ADD, TANKS, SAME.
- **Gallons** for SET and ADD, on a keypad (five characters, one decimal
  point). The panel checks only that the entry is a number. Whether it is in
  range is the gateway's answer (RANGE, OVER CAPACITY).
- **AS OF START** (`@START`), on FULL, TABS and SET only, the verbs the
  gateway takes it on. It is never sent on another verb, because the gateway
  refuses the whole line (PARSE). The panel opens with it on, the
  `start_default` option (default true). Pressed with every engine stopped,
  `@START` and a plain load agree to within the priming (brief section 3).
  On an install without a tach the gateway refuses it (NO TACH), and the pilot
  turns it off.
- **SENDS** previews the exact line, without its seq.
- **SEND** writes one `FUELCMD` line, `"<seq> VERB [gal] [@START]"`. The seq is
  one past the highest seen on the bus (`FUELCMD` or `FUELCMDACK`), as for
  `FPLCMD`. Nothing more is sent until that line is answered or times out, so
  this panel never loses its own line to netfix's coalescing.
- **The answer:** `FUELCMDACK` = seq shows DONE and `FUELMSG` (for example
  `FULL 48.0 @START`); `-seq` shows REFUSED and the reason (`BURN > LOAD`). No
  answer within 3 s shows NO REPLY, never DONE. A late answer still lands.
- **CLOSE**, or 30 s without a touch, closes the panel.

How RESTORED and GAP look, and whether anything is annunciated, is FUELC-ALRT's
(brief section 8). Here they are words in the ordinary text colour.

## The writer

`pyefis/instruments/fuel_computer` is `FUELCMD`'s one pyEfis writer, declared
in fix-gateway's `writers.yaml` (`pyefis` list). The module reads only
`FUELCMD`, `FUELCMDACK`, `FUELMSG` and `FUELSTAT`; a test holds that list.

Tests: `tests/instruments/fuel_computer/test_fuel_load.py`,
`tests/instruments/gauges/test_numeric.py` (the h:mm format).
Evidence: `docs/aer-8179-evidence/`.
