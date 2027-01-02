# LEGDRAW1: the active leg on the map, KHKY ILS RWY 24 via BZM (AER-9726)

Backlog item LEGDRAW1 (pyEfis#1229). The same three moments as PTURN2's bench
picture (`docs/evidence/pturn2/bench_map.png`), dev above, this branch below.

![Map tab at the three PTURN2 moments, dev above, LEGDRAW1 below](bench_map.png)

- **Outbound from TAWBA on 061.** Unchanged. The engine's FROM point there is TAWBA
  itself, so dev's extra line had no length.
- **In the left 180.** Dev draws a straight magenta line from the turn to TAWBA beside
  the turn. This branch draws the turn only.
- **On the final, 241.** Dev draws magenta from the engine's course anchor, 50 NM out
  on 061, in to TAWBA, off the map to the northeast. This branch draws it from the
  turn's intercept, near INKEH.

## How it was made

The engine keys are from the flight itself. PTURN2's coupled X-Plane flight
(`docs/evidence/pturn2/coupled/f1`) logged the bus at 5 Hz, but not `FPLFRLAT`/
`FPLFRLON`. `replay.py` feeds that flight's logged positions, in order, through
fix-gateway's own flight-plan engine (`dev` `fda4d67e`). It uses the plan the page
loaded through RW24, with the same Direct-To BZM. At each moment it asserts the
engine's `FPLACTLEG`, `FPLPHASE` and `WPDIS` against the bus row logged there, and
writes `moments.json`.

```sh
python3 replay.py <fix-gateway tree> > moments.json
```

The pictures are the Beelink's served PFD (`screens/managed.yaml`, Map tab, copied
read-only from the live config) at 1920 x 1080, drawn by two scratch pyEfis trees
(dev `de31e0a5`, and `b70ca17c` on the first branch of this work,
`aer-9726/legdraw1-active-leg-lines`; this branch's code differs from it only in
taking the course-anchor leg set from `vocab.py`). They ran offscreen on the Beelink against
a private fix-gateway (netfix only, port 3700, the bench's database definitions),
which `feed.py` fed with each moment's route block, engine keys and position.
`run.sh` does all of it under the bench lock. The kiosk, its gateway and the live
config were not touched.

```sh
scp feed.py wrap.py moments.json run.sh pyefis@<beelink>:bench-scratch/aer9726/
ssh pyefis@<beelink> 'cd ~/bench-scratch/aer9726 && flock -w 900 /tmp/pyefis-bench.lock sh run.sh .'
```

`bench_map.png` is the Map panel (x 1250-1920, y 0-1050) of the six grabs, at 1:1,
quantized to 256 colours. `wrap.py` is GOMISS4's (`docs/images/gomiss4`).

What differs from the bench's glass:

- **No synthetic vision, offscreen.** The attitude panel on the left is not part of
  the picture.
- **No X-Plane, no FIS-B.** The aircraft stands still at each moment, and the weather
  legends say there is no receiver.
- **The plan stops at RW24.** The missed legs are not loaded, so the white missed
  approach lines of the PTURN2 picture are not drawn.
