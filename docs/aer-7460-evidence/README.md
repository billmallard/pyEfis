# MAPCTL2 evidence: the map follows MAPSTYLE, MAPRADAR and MAPMETAR

## `beelink_private_gateway/`: a netfix client drives the map

Offscreen paints of the real `MovingMap` at 1000x700, made on the Beelink
(`pyefis@10.110.10.241`) on 2026-12-06 with its fonts and its installed data packs
(terrain, airports, navaids, water, highways). Nothing on the kiosk was touched:
`run_private.sh` runs everything under `~/bench-scratch/aer7460`, and prints the md5 of
the kiosk's two active configs and its checkout SHAs before and after (unchanged), and
`pyefis` and `fixgw` still active at the end.

- **The gateway:** a private fix-gateway from `dev` at `ab29d087` (it has MAPCTL1's
  keys, fix-gateway #418), on its shipped config with netfix on `127.0.0.1:3499`, DEMO
  on (the KSBA demo flight gives a live position and route), WX_ONLINE on (live
  internet radar and METARs, so the legends read `(NET)`), STATE_PERSIST off.
- **pyEfis:** this branch. Its own FIX client (`pyavtools.fix`) connects to that
  gateway, and the map carries the four bindings the shipped map screens now carry:
  `layer_keys: MAP`, `map_style_key: MAPSTYLE`, `nexrad_key: MAPRADAR`,
  `flight_category_key: MAPMETAR`.
- **The writes:** a second, raw netfix client on its own socket writes each key
  (`@wMAPSTYLE;1` and so on), as a control head or a test client would.
  `bench_keys.py` then waits for the map to follow and saves a frame. The RADAR key
  the map draws is tapped through the widget's own tap handler (`_on_tap` at the key's
  centre), and `MAPRADAR` is read back over the raw client.

| Frame | After the write | Shows |
|---|---|---|
| `1_standard.png` | `MAPSTYLE 0`, `MAPRADAR 0`, `MAPMETAR 0` | The standard terrain map, `RADAR OFF` key at the bottom right |
| `2_nav_only.png` | `MAPSTYLE 1` | Nav only: relief off, black land, flat water, the nav palette. Same widget, no reload |
| `3_radar_on.png` | `MAPSTYLE 0`, then `MAPRADAR 1` | Standard again, the radar on: `RADAR (NET) 061635Z` legend, live echoes |
| `4_radar_and_metar_on.png` | `MAPMETAR 1` | METAR flight category dots on the airports, `METAR (NET)` key above the radar legend |
| `5_radar_tapped_off.png` | a tap on the radar legend | The radar off, and `MAPRADAR` reads `False` on the gateway |

`checks.json` holds all 17 checks, all passing. They include each of the six layer
keys (`MAPAIRPORTS` ... `MAPRIVERS`), written once each: every write moved its own
layer and no other.

Regenerate (from a checkout with this branch, the bench key in `$K`):

```sh
git archive --format=tar.gz -o pyefis.tgz HEAD src tools tests/mock_db tests/__init__.py docs/aer-7460-evidence
git -C <fix-gateway> archive --format=tar.gz -o fgw.tgz origin/dev src
ssh -i $K pyefis@10.110.10.241 'mkdir -p ~/bench-scratch/aer7460'
scp -i $K fgw.tgz pyefis.tgz docs/aer-7460-evidence/run_private.sh pyefis@10.110.10.241:bench-scratch/aer7460/
ssh -i $K pyefis@10.110.10.241 'sh ~/bench-scratch/aer7460/run_private.sh'
```

These are widget paints, not kiosk grabs. The kiosk pass (the branch staged, the keys
bound in the live screen, the RADAR key tapped on the glass) follows once the bench is
free.
