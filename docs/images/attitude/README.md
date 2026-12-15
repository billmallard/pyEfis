# Attitude and synthetic vision pictures

For [Attitude and Synthetic Vision](../../wiki/Attitude-and-Synthetic-Vision.md).

| File | Source frame | Crop box | Scale |
|---|---|---|---|
| `bench_turn_over_water.png` | `051828_tick.png` | (0, 0, 1248, 1080) | 1 |
| `bench_terrain_clearance.png` | `050436_chg_FPLACTLEG_WPNAME_RW30.png` | (0, 0, 1248, 1080) | 1 |
| `bench_final_runway.png` | `050639_tick.png` | (0, 0, 1248, 1080) | 1 |

## Where they came from

Every picture is cropped from a full-screen grab of the simulator bench (the
Beelink, X11, 1920 x 1080) during sim-bench session `20d2be0fe03b` on
2026-12-01, 05:00-05:22 UTC. The bench was flying the KSMX RNAV (GPS) RWY 30
with its missed approach and the WINCH hold, on pyEFIS `dev` c12393a7 (the bench
checkout for the whole flight) with its configurator panel
(`screens/managed.yaml`, `svs_palette: subdued`, terrain shading at its
default, `relief`). The grabs were taken by
[`../hsi/bench_flight/docs_flight.py`](../hsi/bench_flight/docs_flight.py), run
with that session id and the sim-bench service URL. Its event log is
[`../hsi/bench_flight/flight4_events.log`](../hsi/bench_flight/flight4_events.log); the source frame names above are the
names it gave each grab.

The grabs used `ffmpeg -f x11grab`. Some of these grabs can show the
previous grab's state, so every caption is read from the picture's own
readouts, never from the logged keys.

## Regenerate

```python
from PIL import Image
im = Image.open(SOURCE_FRAME).convert("RGB").crop(BOX)
im = im.resize((im.width * SCALE, im.height * SCALE), Image.NEAREST)  # SCALE 1 = no resize
im.save(OUT, optimize=True)
```
