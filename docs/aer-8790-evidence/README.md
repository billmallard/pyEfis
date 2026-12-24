# AER-8790 (TFCNET3) evidence: internet traffic labelled on the Beelink PFD

The PFD screen on the Beelink (simulator bench): SVS attitude indicator on
the left, moving map on the right. Frames are x11grab, 1920x1080.

Traffic data: adsb.fi, https://adsb.fi (personal, non-commercial use). The
frames show adsb.fi open data; no adsb.fi response is committed here.

## Revision 2: the map label as a legend box (current)

Bill rejected the first look on 2026-12-23: "It works, but it makes more
sense to me to have it do something more like the RADAR and METAR label
boxes in the bottom right corner of the map." Captured 2026-12-24 with pyEfis
`aer-8790/tfcnet3-net-traffic-label` @ `373a711c`, fix-gateway `dev` @
`83e72733`.

| File | What it is |
|---|---|
| `tfcnet3_glass_live.png` | The whole screen, internet traffic live (31 to 32 targets on the bus): `TFC (NET)` in a legend box at the map's bottom right, above the METAR and RADAR legends, and at the SVS's bottom left |
| `tfcnet3_glass_failed.png` | The whole screen 25 s after the link went down: the legend adds `NO NET TFC` in amber above `TFC (NET)`; the SVS label reads `NO NET TFC` in amber; every target gone |
| `tfcnet3_map_legend_2x.png` | The map's bottom-right legends, live (left) and failed (right), 2x nearest-neighbour |

The map sat at 48 NM track-up, as the bench had left it; no target was inside
the SVS's forward view at heading 070 (`aim.py` found none 2 to 7 NM out and
fell back).

| Frame | `TFCSRC` | `TFCCOUNT` | occupied slots |
|---|---|---|---|
| live (00:40:33Z) | `2;00000` | `32;00000` | 32 |
| failed (00:41:08Z) | `2;00000` | `0;00010` (fail) | 0 |
| back (00:41:24Z) | `2;00000` | `30;00000` | 30 |

An earlier attempt the same evening caught adsb.fi answering errors (the
relay's 502) through the whole live window, so its "live" frames showed the
failed source. `run_capture.sh` now waits until `TFCCOUNT` reads live before
the live frames.

## Revision 1 (rejected look; SVS part unchanged)

Captured 2026-12-23 at `55c2e85d`. The map's `TFC (NET)` was on the status
chip, and `NO NET TFC` was beside the LAYERS key. The SVS label has not
changed since, so its crop stands:

| File | What it is |
|---|---|
| `tfcnet3_svs_bottom_left_2x.png` | The SVS's bottom left, live (left, a target in view above the label) and failed (right), 2x nearest-neighbour |

That first capture also found a defect, fixed in this PR: the map's failure
box was drawn into the layer image at the bottom left, and the LAYERS key,
drawn later in the same corner, covered it. It hid a receiver's `TFC FAIL`
the same way. `TFC FAIL` now draws over every layer, beside the LAYERS key
(`test_map_failure_box_is_beside_the_layers_key_never_under`, which fails on
`3c0f35ba`). There is no bench frame of a receiver's `TFC FAIL`: the Beelink
has no receiver.

## How the failed state was made

The plugin's `url` pointed at `relay.py` on the Beelink, which passed every
request to adsb.fi unchanged. Touching `down` made the relay answer 503, so
the internet source failed while ownship's position stayed live: the shape
of a lost data link. Stopping the position instead would also fail the SVS
(`SVS UNAVAIL`), which hides the scene and its label.

| File | What it is |
|---|---|
| `run_capture.sh` | The capture, as run under the bench lock |
| `relay.py` | A local relay to adsb.fi that tfcnet's `url` pointed at; a `down` file makes it answer 503 |
| `standin.py` | The parked-ownship stand-in (LAT/LONG/TALT/PALT, attitude, heading) |
| `aim.py` | Picks a heading towards the nearest airborne target, so the SVS's forward view holds one |

## What was changed on the bench, and put back

- fixgw config, for each capture only: `TFCNET_CONFIG` added to
  `default.yaml`, `TFCNET: true` in `preferences.yaml.custom`, and the relay
  `url` in `connections/tfcnet.yaml`. All three were restored from backups
  and checked with `cmp` (`RESTORED-CMP-OK`), and fixgw was restarted on them.
- The relay and the stand-in were stopped at the end of each run.
- pyEfis was returned to `dev` with `bench-deploy.sh --restore` afterwards.

## Reproduce

On the Beelink, as `pyefis`, with the branch staged and these scripts (plus
`dump_block.py` from fix-gateway's `doc/evidence/aer-8760-tfcnet2/`) in
`~/bench-scratch/aer8790`:

```sh
flock -w 900 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8790/run_capture.sh
```
