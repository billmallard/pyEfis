# WXD2 evidence: the FIS-B weather text page

All frames are the real `WeatherPage` widget, painted offscreen at 800x480.

## Frames from the capture goldens

`1_*` to `9_*` in this directory (sandbox, Qt offscreen) and in `pi5/` (the same
script run on the Pi 5 bench, its own Qt 6.8.2 and fonts). Replies are the goldens in
`tests/instruments/weather/data/`: fix-gateway's own `@xweather` replies, built by its
weather store from fisb-decode's tg30 capture (963 real FIS-B uplinks, 2020-10-30), at
fix-gateway `643591a8`, which sends the `fisb` and `area` fields.
KCVG is the typed station; its PIREPs and winds aloft come from the CVG form.

| Frame | Shows |
|---|---|
| `1_metar_current` | The METAR, its observation time, `current` |
| `2_metar_old_plus80min` | The same METAR 80 minutes on: the gateway says `old`, drawn grey |
| `3_pirep_old_and_current` | A current and an old PIREP from the capture, side by side |
| `4_winds_current_and_future` | Winds aloft for the current and the next for-use period (`future`) |
| `5_notam` | The first of 36 NOTAMs, each with its effective period |
| `6_airsig_stationless_note` | AIR/SIG: the capture's 62 AIRMETs from the reply's `area`, under "All received, not filtered by location" |
| `7_no_fisb_no_store` | The gateway has no FIS-B receiver running |
| `8_not_updated_stale` | No reply for three refresh periods: everything grey, `NOT UPDATED` |
| `9_keypad` | `ENTER`: the station keypad |
| `10_lost_receiver_plus80min` | 80 minutes after the last uplink the gateway says `fisb.receiving` false: `NO FIS-B: last uplink 300900Z`, products still listed |
| `11_tfrs_with_station_notams` | The capture's 4 TFRs from `area` with KCVG's NOTAMs, under the not-filtered note |
| `12_older_gateway_airsig` | A gateway from before the `fisb`/`area` fields: AIR/SIG says not available |
| `13_older_gateway_footer` | The same gateway: `FIS-B reception: not available` in the footer |

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-6957-evidence/render_evidence.py docs/aer-6957-evidence 800x480
```

## The live frame on the Pi 5

`pi5/live_KSBA_800x480.png`: nothing substituted. The page asked the Pi bench's running
fix-gateway (`127.0.0.1:3490`, fix-gateway `27719f3`, a staged branch from before the `fisb`/`area` fields) for KSBA and SBA through
`pyefis.weather_client`. The gateway answered `@xweather;KSBA!005`: no `stratux` plugin
with FIS-B is running on that bench, and the page shows `NO FIS-B` with that reason.

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src ~/pyEfis/.venv/bin/python \
    docs/aer-6957-evidence/render_evidence.py out 800x480 --live 127.0.0.1:3490 KSBA
```

Provenance: run 2026-11-30T01:43:09Z on `pyefis` (Pi 5, Linux 6.18.29+rpt-rpi-2712) from
a scratch copy of this branch (`git archive` of `src/`, `tests/mock_db` and the goldens)
in `~/bench-scratch/aer6957b`, with the bench's own venv. The live display and its checkout
(`~/pyEfis` at `198f1380`, another staged branch) were not touched or restarted: the Pi 5 has no screenshot of the
glass (bench_deploy.md), so these are offscreen renders, not grabs of the panel.
