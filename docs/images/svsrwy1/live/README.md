# SVSRWY1 live check: the camera stays over the ground off the pavement

The project owner flew the staged branch (fadc3bc8) in X-Plane on the Beelink.
When he rolled off the side of Aspen 15, the terrain went above the aircraft.
The runway planes draw the shoulder cell at the runway's height, but the camera
floor was measured from the DEM. From 0f26c4f5 the floor reads the drawn
level-0 mesh.

These frames are the live pyEfis on both benches at 0f26c4f5, staged with
`bench-deploy.sh --ref`. Each frame is the PFD, cropped from the whole screen.
`offside.py` wrote the position, attitude and speed keys to the bus through
netfix, about ten times a second for 8 s per point, then grabbed the screen:
`grim` on the Pi 5, `ffmpeg -f x11grab` on the Beelink. The keys were TALT,
ALT, LAT, LONG, HEAD, TRACK, PITCH, ROLL, ALAT, TAS, IAS, GS, VS and MAGVAR.
X-Plane was not running.

Each point was held 2.4 ft under the DEM, which is where X-Plane's ground sat at
Aspen 15, 49 %. The offsets are feet right (+) or left (-) of the centreline,
facing the runway's direction.

| File | Bench | Points |
|---|---|---|
| `pi5_aspen15_49pct.png` | Pi 5 (V3D, point-sampled heightmap) | Aspen 15, 49 % along: -150, -61, 0, +61, +150 ft |
| `pi5_telluride09.png` | Pi 5 | Telluride 09, 25 / 49 / 75 %: -150, -61, +61, +150 ft |
| `beelink_aspen_telluride.png` | Beelink (Intel, linear filtering) | Aspen as above; Telluride 09, 49 %: -61, +61 ft |

In every frame the ground is below the horizon, the sky above it, and the
runway on the side it should be.

The driver printed these values for each point. The drawn ground is level 0 of
the mesh, linear and nearest fetch. The old floor is the DEM plus 5 ft:

| Point | DEM, ft | Drawn ground, ft | Old floor vs drawn, ft | New floor vs drawn, ft |
|---|---|---|---|---|
| Aspen 15 49 %, +61 (the project owner's spot) | 7751.7 | 7757.5 | -0.9 | +5.0 |
| Aspen 15 49 %, -150 | 7750.0 | 7757.5 | -2.5 | +5.0 |
| Telluride 09 49 %, -150 | 9027.8 | 9053.6 | -20.8 | +5.0 |
| Telluride 09 75 %, +150 | 9051.1 | 9061.8 | -5.7 | +5.0 |

The full output of every point is in `driver_output.txt`.

What this is not: a flight in X-Plane. The bench service flies only
autopilot-coupled approaches and aborts on the ground, so it cannot roll an
aircraft off a runway. The positions here go through the same bus keys
X-Plane writes. The X-Plane roll-off is on the staged Beelink for the project
owner.

    python offside.py --tree <pyEfis checkout> --ident ASE --rwy 15 \
        --frac 0.49 --offsets=-150,-61,0,61,150 --grab grim --out DIR
