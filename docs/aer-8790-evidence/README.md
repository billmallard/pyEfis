# AER-8790 (TFCNET3) evidence: internet traffic labelled on the Beelink PFD

Captured 2026-12-23 on the Beelink (simulator bench), PFD screen (SVS
attitude indicator on the left, moving map on the right): pyEfis
`aer-8790/tfcnet3-net-traffic-label` @ `55c2e85d`, staged with
`bench-deploy.sh --ref`, and fix-gateway `dev` @ `96165edf` (TFCNET2's
`tfcnet` plugin). Frames are x11grab, 1920x1080.

Traffic data: adsb.fi, https://adsb.fi (personal, non-commercial use). The
frames show adsb.fi open data; no adsb.fi response is committed here.

| File | What it is |
|---|---|
| `tfcnet3_glass_live.png` | The whole screen, internet traffic live: `TFC (NET)` on the map's status chip and at the SVS's bottom left, with a target in the SVS scene at its left edge (`-28`, descending) |
| `tfcnet3_glass_failed.png` | The whole screen 25 s after the link went down: `NO NET TFC` on the map beside the LAYERS key and, amber, at the SVS's bottom left; every target gone |
| `tfcnet3_map_chip_2x.png` | The map's status chip, live (left) and failed (right), 2x nearest-neighbour |
| `tfcnet3_map_bottom_left_2x.png` | The map's bottom left, live (left) and failed (right), 2x nearest-neighbour |
| `tfcnet3_svs_bottom_left_2x.png` | The SVS's bottom left, live (left) and failed (right), 2x nearest-neighbour |
| `run_capture.sh` | The capture, as run under the bench lock |
| `relay.py` | A local relay to adsb.fi that tfcnet's `url` pointed at; a `down` file makes it answer 503 |
| `standin.py` | The parked-ownship stand-in (LAT/LONG/TALT/PALT, attitude, heading) |
| `aim.py` | Picks a heading towards the nearest airborne target, so the SVS's forward view holds one |

## What the bus said at each frame

The TFC block read back over netfix (`value;aobfs` flags):

| Frame | `TFCSRC` | `TFCCOUNT` | occupied slots |
|---|---|---|---|
| live (22:09:26Z) | `2;00000` | `31;00000` | 31 |
| failed (22:10:02Z) | `2;00000` | `0;00010` (fail) | 0 |
| back (22:10:17Z) | `2;00000` | `30;00000` | 30 |

fix-gateway's journal over the same run: `poll of custom failed (HTTP 503)`,
then `no successful traffic poll for 8 s; traffic source failed`.

## How the failed state was made

The plugin's `url` pointed at `relay.py` on the Beelink, which passed every
request to adsb.fi unchanged. Touching `down` made the relay answer 503, so
the internet source failed while ownship's position stayed live: the shape
of a lost data link. Stopping the position instead would also fail the SVS
(`SVS UNAVAIL`), which hides the scene and its label.

## The first capture found a defect, fixed in this PR

At `3c0f35ba` the map's failure box did not show: it was drawn into the map's
layer image at the bottom left, and the LAYERS key, drawn later in the same
corner, covered it. That hid `TFC FAIL` the same way, before this change.
`55c2e85d` draws the box over every layer, beside the LAYERS key.
`tests/instruments/test_traffic_source_label.py::test_map_failure_box_is_beside_the_layers_key_never_under`
fails on `3c0f35ba` (the box intersects the key) and passes now.

## What was changed on the bench, and put back

- fixgw config, for the capture only: `TFCNET_CONFIG` added to
  `default.yaml`, `TFCNET: true` in `preferences.yaml.custom`, and the relay
  `url` in `connections/tfcnet.yaml`. All three were restored from backups
  and checked with `cmp` (`RESTORED-CMP-OK`), and fixgw was restarted on them.
- The relay and the stand-in were stopped at the end of the run.
- pyEfis stays staged on the branch for review; `bench-deploy.sh --restore`
  returns it to `dev`.

## Reproduce

On the Beelink, as `pyefis`, with the branch staged and these four scripts
in `~/bench-scratch/aer8790`:

```sh
flock -w 900 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8790/run_capture.sh
```
