# WXD6 evidence: METAR flight category on the map's airports

Every frame is the real `MovingMap` widget, painted offscreen at 800x480 on the Pi 5
bench (`pyefis`, Linux 6.18.29+rpt-rpi-2712), with the PR branch staged there by
`bench-deploy.sh --bench pi5 --ref aer-7156/wxd6-flight-category` (checkout at
`11de3d58`), the bench's own venv, GLO-30 terrain (`/data/makerplane-data/terrain/tiles`)
and NASR airport pack (`/data/makerplane-data/navdata/current/airports.sqlite`, cycle 2612,
a pack without the `icao_id` column). The category layer's own worker thread asked for the
station list. The Pi 5 has no screenshot of the glass (bench_deploy.md), so these are
offscreen renders of the widget, not grabs of the panel.

The answers are the golden reply in `tests/instruments/weather/data/
stations_reply_tg30.json.gz`: fix-gateway's own decoder, store and `@xstations` reply over
fisb-decode's tg30 capture (552 stations, METARs of 2020-10-30 around 08:35-08:55 UTC).
544 of the 552 stations match an airport in the Pi's pack. Frames 6 to 9 change one field of
that answer, as the caption says.

| Frame | Shows |
|---|---|
| `1_categories_40nm` | 40 NM track-up over Somerset, PA (2G9): every category. 2G4 is an FAA ident with no ICAO form, matched as K2G4 (LIFR) |
| `2_categories_80nm` | 80 NM: symbols without idents, the dots still on them |
| `3_null_category_no_dot` | 20 NM over Lima, OH: KAOH's METAR is listed with no category (an automated report missing an element), so no dot; its neighbours carry theirs |
| `4_true_size_runways` | 2 NM over Johnstown (KJST, IFR): runways drawn at true size, the dot on their upper-right corner |
| `5_with_radar` | The radar on as well: the category legend stacks above the radar legend; dots over radar cells keep their dark ring |
| `6_no_fisb_last_uplink` | The gateway reports FIS-B not received: `NO FIS-B: last uplink 300900Z`, the dots still drawn |
| `7_not_updated_stale` | No good answer for three refresh periods: no dots, `CATEGORIES NOT UPDATED` and the reason |
| `8_no_fisb_no_store` | The gateway has no FIS-B receiver (`!005`): no dots, the reason |
| `9_older_gateway` | A gateway from before `@xstations` (`!001`): no dots, the reason |
| `10_nd_expanded` | ND EXPANDED: the dots on the arc |
| `live` | Nothing substituted: the Pi's running fix-gateway (`127.0.0.1:3490`, `~/fix-gateway` at `142f57b0`, WXD5 merged) answered `!005`, because the Pi's gateway runs no `stratux` plugin (`STRATUX: false`), so the legend says `NO FIS-B: no receiver on the gateway` |

To regenerate, from the repo root (sandbox or bench):

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7156-evidence/render_evidence.py \
    out 800x480 --nasr /data/makerplane-data/navdata/current/airports.sqlite \
    --tiles /data/makerplane-data/terrain/tiles
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7156-evidence/render_evidence.py \
    out 800x480 --nasr /data/makerplane-data/navdata/current/airports.sqlite \
    --tiles /data/makerplane-data/terrain/tiles --live 127.0.0.1:3490
```

Provenance: run 2026-12-02T16:06:47Z on the Pi 5 from the staged checkout, output under
`~/bench-scratch/aer7156` and deleted afterwards. The Pi was restored to `dev` with
`--restore` after the run. The live display ran the staged branch during the run; no
shipped screen turns the layer on, so it drew nothing new.
