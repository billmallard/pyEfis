# ADF2 against a live X-Plane (AER-7013)

Flown 2026-12-01, 05:38-05:49 UTC: sim-bench session `09f2e6299494`, flown for
ADF3 (AER-7014). This run was a second, read-only follower on it. ADF3's
driver did the tuning and switching of the sim's ADF: ADF, BFO, ANT, ADF, a
400 kHz detune, then "Tune ADF" on Hunter Liggett NDB (HGT, 209 kHz) from the
map. It held 209 for 60 s and put the sim back to 210 kHz.

![live grabs](live_sheet.png)

Top row: HGT heard on 209 kHz. Heading-up and arc at 05:39:13, as the aircraft
turns toward the station, then heading-up at 05:40:13 with the needle on the
nose. Bottom row: arc at 05:40:13; 210 kHz with no station heard (ADF1BRG
bad: no needle, amber `X`, frequency kept); and the start, before the receiver
had reported (keys old, heading failed).

## What runs

- `gateway.py`: fix-gateway dev `d9561ff` in one process. It runs the
  database, the xplane plugin (ADF adapter, plus HEAD/LAT/LONG rows, on
  udp_in 49033), compute (`ADF1BRG`, the BRG2 select) and a netfix server on
  127.0.0.1:3492. It is read-only toward the sim: there is no `send:`, no
  `dataref_writes:` and no autopilot, and nothing on its bus writes ADF1FREQ.
  It logs `bus.csv` at 2 Hz.
- `hsi_watch.py`: this branch (`909fc89`), with the HSI offscreen at
  432x425 in heading_up and arc, `bearing2_source: adf1`, and the bench's
  NASR 2613 navaid pack. It turns pointer 2 on with a real tap on the BRG
  tab, which wrote `BRG2SRC = 4` to the private bus. It logs `hsi.csv` at
  1 Hz and grabs each state that holds for 1.5 s, plus a grab every 60 s.
- `session.sh`: the sim_follow hooks. The bench's own fixgw, config,
  checkouts and pyEfis were not touched.

## Results (from `hsi.csv` and `bus.csv`)

| Check | Result |
|---|---|
| Tab press | `BRG 2`, `BRG2SRC = 4.0` on the private bus, in both orientations |
| HGT heard (209 kHz) | 59 rows, label `2 ADF 209` with ident `HGT`, needle drawn. X-Plane's own decoded ident (ADF3's log) was `HGT` |
| Needle vs geometry, steady (05:39:20 on) | `BRG2` = NASR great-circle bearing to HGT minus 12.39 deg (the variation), within 0.43 deg over 107 rows |
| Drawn angle vs `ADF1RB`, steady | median 0.03 deg, max 3.3 deg over 51 rows. Two unsynchronised 1 Hz logs in a turn |
| No station (210 / 400 kHz) | `2 ADF 210 X` / `2 ADF 400 X`, amber, no needle, no ident (534 + 1 rows) |
| ANT | one 1 Hz row, `2 ANT 210`, no needle. ADF3 held ANT for about 1 s, so there is no grab |
| BFO | ADF1MODE 3 for about 1 s, with no station on 210 at that moment: it showed as no-station |
| Before the receiver reported | `2 ADF 190 X` (keys old), no needle |

ANT and BFO each lasted under the watcher's 1.5 s settle, so there is no live
grab of either. ANT with a station is covered by the unit tests, the evidence
renders (`../sheet_1x.png`) and the dry run against a fake X-Plane on the
bench, which grabbed `2 ANT 209 HGT`.
