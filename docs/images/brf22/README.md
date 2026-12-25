# BRF22 evidence (pyEfis #803, AER-8966)

EFC on a pilot hold: the Hold editor's optional EFC row, and the strip above
the soft keys while the hold is flown.

## Offscreen, from the unit-test page

The test route (AAA, BBB, CCC; hold at BBB) at the Beelink's Flight Plan pane
size, 649 x 993, with the clock fixed at 1517:26Z. `FPLPHASE` HOLD is set on
the bus by the test, not by an engine. Fonts are matplotlib's DejaVu (the
sandbox has none).

    EVIDENCE_FONT_DIR=<dir of .ttf> QT_QPA_PLATFORM=offscreen PYTHONPATH=src \
        python -m pytest tests/instruments/flight_plan/render_brf22_evidence.py --no-cov -q

| File | What it shows |
|---|---|
| `1_editor_no_efc.png` | The editor as opened: EFC `NONE` |
| `2_efc_keypad.png` | Typing `1530` on the EFC keypad |
| `3_editor_efc_set.png` | EFC `1530Z`, with Clear |
| `4_holding_countdown.png` | Holding at BBB: `EFC 1530Z` and `12:34 LEFT` |
| `5_holding_efc_passed.png` | The same at 1532:10Z: `PASSED 2:10` |

## On the Pi 5 bench (2026-12-25, branch at 62a4147)

`bench_capture.py` (beside this file) run on the Pi against its live
fix-gateway and flight plan engine, as an offscreen widget in a `/tmp` clone,
so the panel's own pyEfis was not restarted. These are grabs of the widget
with the bench's fonts and bus, not photos of the glass. The bench had no
live position source, so the script fed a fixed position (the rig's last
LAT/LONG, GS 90, GPS_FIX_TYPE 3) only while it ran.

    flock -w 120 /tmp/pyefis-bench.lock env QT_QPA_PLATFORM=offscreen \
        PYTHONPATH=/tmp/aer8966/src ~/pyEfis/.venv/bin/python bench_capture.py OUT

It built a hold at present position through the editor, typed an EFC 15
minutes ahead and pressed Insert. The engine flew it: `FPLPHASE` HOLD,
`FPLACTLEG` 2, the active slot `PPOS HM 022 1.5 R`. The script then put the
loaded route back (`KSMX R30 GVO`, 7 slots, `FPLSTATE` 0, `FPLPHASE` empty
once the feed stopped). pyefis and fixgw stayed active with no restarts.

| File | What it shows |
|---|---|
| `bench_1_editor_efc.png` | HOLD AT PPOS with EFC `2226Z` |
| `bench_2_holding.png` | The engine in HOLD on the PPOS hold: `EFC 2226Z` and `14:13 LEFT` |
| `bench_3_holding_5s_later.png` | Five seconds later: `14:08 LEFT` |
