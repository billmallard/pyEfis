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

These are widget paints, not kiosk grabs; `beelink_glass/` below is the kiosk.

## `beelink_glass/`: the kiosk

X11 grabs (`ffmpeg -f x11grab`, 1920x1080) of the Beelink kiosk on 2026-12-06,
23:05-23:07Z. `*_map.png` is the map panel cut from the same frame.

- **pyEfis:** this branch at `5e518a91`, staged with
  `bench-deploy.sh --ref aer-7460/mapctl2-map-keys --owner AVIONICS --issue AER-7460`.
- **The gateway:** the bench's own fixgw, neither restarted nor edited. Its fix-gateway
  checkout was staged for AER-7458 at `97c8d5c` (which has MAPCTL1's keys) and was left
  alone, as agreed on that issue. WX_ONLINE stayed off and X-Plane was not flying, so
  the radar and METAR legends say `NO FIS-B: no receiver on the gateway`, and the map
  says `NO POS`. `beelink_private_gateway/` above shows the live data path.
- **The live screen** (`screens/managed.yaml`, the Map tab) was given `layer_keys: MAP`,
  `map_style_key: MAPSTYLE`, `nexrad_key: MAPRADAR` and `flight_category_key: MAPMETAR`
  for the run. It already carries `layer_nexrad`, `nexrad_control`,
  `layer_flight_category` and `declutter: 2`.
- **The writes** came from a netfix client on the bench (`glass.sh write`, `@wKEY;value`
  to `127.0.0.1:3490`). The taps are real X clicks on the kiosk (`glass.sh tap`, xdotool).

| Frame | After | Shows |
|---|---|---|
| `1_standard` | `MAPSTYLE 0`, `MAPRADAR 0`, `MAPMETAR 0` | The standard map, `RADAR OFF` key |
| `2_nav_only` | `MAPSTYLE 1` | Nav only: black land, flat water, the nav palette; no restart |
| `3_radar_on` | `MAPSTYLE 0`, `MAPRADAR 1` | The radar legend |
| `4_radar_and_metar_on` | `MAPMETAR 1` | The METAR legend above it |
| `5_radar_tapped_off` | a click on the radar legend | Radar off; MAPRADAR read `True` before and `False` after |
| `6_radar_tapped_on` | a click on `RADAR OFF` | Radar on; MAPRADAR read `True` |
| `7_MAPAIRPORTS_0`, `7_MAPFIXES_0`, `7_MAPNAVAIDS_0` | that key 0 | The layer gone (2563, 5113 and 2094 map pixels differ from frame 6) |
| `8_panel_before`, `8_panel_three_off`, `8_panel_compare` | `MAPAIRWAYS`, `MAPROADS`, `MAPRIVERS` 0 | `declutter: 2` already hides those three, so the map itself does not change; the LAYERS panel shows each go from on but hidden by DCLTR to off |

Every key was written back to the value it held before. Then `glass.sh restore` put the
live screen and `~/.bench-claim` back (both checked with `cmp`), and
`bench-deploy.sh --restore=pyEfis` returned pyEfis to `dev` (`b2810d21`) and restarted it.
fix-gateway stayed on `97c8d5c` throughout.
