# MAPCTL3 evidence: the pilot's traffic toggle

## `beelink_private_gateway/`: a netfix client drives the map

Offscreen paints of the real `MovingMap` at 1000x700, made on the Beelink
(`pyefis@10.110.10.241`) on 2026-12-07 with its fonts and its installed data packs
(terrain, airports, navaids, water, highways). Nothing on the kiosk was touched:
`run_private.sh` runs everything under `~/bench-scratch/aer7532`, and prints the md5 of
the kiosk's two active configs before and after (unchanged). Its checkout SHAs
(pyEfis `9e545c76`, fix-gateway `604f420`) and `pyefis`/`fixgw` both active were read
before and after the run.

- **The gateway:** a private fix-gateway from `aer-7532/mapctl3-traffic-writer` at
  `3bcb6b5b` (fix-gateway #433), on its shipped config with netfix on `127.0.0.1:3499`.
  DEMO is on for a live position (the KSBA demo flight and its route), with the demo's
  own traffic off, so the evidence script is the only traffic writer. XPLANE and
  STATE_PERSIST are off. X-Plane was not flying on the bench that day (the live bus had
  `LAT` and `LONG` old).
- **pyEfis:** this branch. Its own FIX client (`pyavtools.fix`) connects to that
  gateway. The map has `layer_keys: MAP`, which the shipped map screens carry, and
  `layer_panel`.
- **The traffic:** a raw netfix client writes four targets around ownship once a second
  into TFC slots 1-4: every field first and `TFCkTGT` last, as the gateway's traffic
  writer does. TFC1 is 3 NM north, TFC2 4 NM west, TFC3 5 NM south, and ALERT 2 NM east
  and 300 ft above, with `TFC4ALRT = 1`. The alert is forced; nothing on the bus
  computes one.
- **The toggle:** a second raw client writes `MAPTRAFFIC`, as the TRAFFIC button or a
  head would. The panel's Traffic key is tapped through the widget's own tap handler
  (`_on_tap` at the key's centre), and `MAPTRAFFIC` is read back over the raw client.

| Frame | After | Shows |
|---|---|---|
| `1_traffic_on.png` | `MAPTRAFFIC 1` | Three white targets and the yellow ALERT target; the chip reads `10 NM  NORTH UP` |
| `2_traffic_off_alert_still_drawn.png` | `MAPTRAFFIC 0` | `TFC OFF` on the chip; the three quiet targets gone; the ALERT target still drawn (MAP-DCL-007) |
| `3_traffic_off_no_alert.png` | `TFC4ALRT 0` | Traffic off and no alert: no target drawn |
| `4_traffic_on_again.png` | `MAPTRAFFIC 1` | All four targets back, white; no `TFC OFF` |
| `5_declutter_4_traffic_kept.png` | `declutter 4` | Traffic still drawn at the top declutter level (MAP-DCL-001) |
| `6_panel_traffic_on.png` | a tap on LAYERS | The layer panel, with TRAFFIC on (filled) last |
| `7_panel_traffic_off.png` | a tap on TRAFFIC | TRAFFIC off (outline), `TFC OFF`, and `MAPTRAFFIC` reads `False` on the gateway |

`checks.json` holds all 17 checks, all passing. Each target's fill is read at its centre
on the frame's own transform: white is a quiet target and yellow `(255, 210, 0)` the
alert, and a map colour means the target was not drawn.

Regenerate (from a checkout with this branch, the bench key in `$K`):

```sh
tar -czf pyefis.tgz src tools tests/mock_db tests/__init__.py docs/aer-7532-evidence
git -C <fix-gateway> archive --format=tar.gz -o fgw.tgz <the MAPCTL3 gateway commit> src
ssh -i $K pyefis@10.110.10.241 'mkdir -p ~/bench-scratch/aer7532'
scp -i $K fgw.tgz pyefis.tgz docs/aer-7532-evidence/run_private.sh pyefis@10.110.10.241:bench-scratch/aer7532/
ssh -i $K pyefis@10.110.10.241 'sh ~/bench-scratch/aer7532/run_private.sh'
```

The same script runs off the bench (`B=<dir> PY=python3 DATA=<packs dir>`), without the
data packs if none are given.

These are widget paints, not kiosk grabs. The kiosk with X-Plane flying, and the Tessera
head's TRAFFIC key, are a later pass: the head's key follows TESS9's map page.
