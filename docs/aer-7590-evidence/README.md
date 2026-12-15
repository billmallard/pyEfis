# AIRSP4 evidence: the airspace layer on the bench glass

## `beelink_kiosk/`: the live kiosk, driven over netfix

x11grab frames of the Beelink's live display (`pyefis@10.110.10.241`, 1920x1080),
cropped to the map tab (x 1258-1920, y 0-1045). Frames `01` to `14` were taken
on 2026-12-08 between 16:27 and 16:30 UTC, with both AIRSP4 branches staged
through `bench-deploy.sh --ref` (`processes/bench_deploy.md`):

- pyEfis `aer-7590/airsp4-airspace-layer` at `88a20434` (frame `00` at
  `7d736b24`, 16:10 UTC, before the two label fixes the glass showed were
  needed);
- fix-gateway `aer-7590/mapairspace-key` at `068691f` (fix-gateway #438), so the
  live gateway served `MAPAIRSPACE` (read back `True` before the first frame).

**The pack** is the published one: `airspace-conus` cycle 2612 from
`https://navdata.aerocommons.org/packs/airspace-conus-2612.pack`, sha256
`0889df1917643e6570e173220a9665614a3cc9deaad89832c32ec0fe95bd3d61` (the live
manifest's value, re-checked on the bench). The updater has no install path
for the airspace kind yet, so it was copied to
`~/bench-scratch/aer7590/airspace-conus-2612.sqlite`.

**The config.** The kiosk's live map (`screens/managed.yaml`, Map tab) got three
options for the run, marked `AER-7590 bench eval, revert`:
`airspace_db_path` (the pack above), `layer_keys: MAP` and
`map_style_key: MAPSTYLE`. Everything else is the bench's own panel, declutter 2
included (so airways, roads and rivers are hidden; airspace is level 4 and
shows). After the run the file was restored from its backup (md5
`955812e64c1b1caa66bb94eef533d22d`, the same as before), and both repos went
back to `dev` with `--restore` and `--restore=fix-gateway`.

**Position.** X-Plane was not flying. `bench_airspace.py` (this folder) is the
only position writer: it holds `LAT`/`LONG` at each scene five times a second
(with `GS` 120, track 360, `TALT` 4,500) over netfix on the bench's gateway, and
writes `MAPRANGE` and `MAPSTYLE`. The map is track up, so north is up.

| Frame | Where | Shows |
|---|---|---|
| `00_klax_before_the_label_fix.png` | KLAX, 10 NM | The first frame, at `7d736b24`: outlines right, but no Class B label, because each label sat at its sector's widest chord, off this narrow map. Fixed in `b078f0b1` (a label takes its first place on screen) |
| `01_klax_class_b_standard.png` | KLAX, 10 NM | The LA Class B in solid blue, its shelves labelled `100/50` and `100/25`; the Class D areas the pack has here (Santa Monica, and two coded under KLAX) dashed blue with boxed ceilings `27` and `25`; the Burbank Class C in magenta at the top, `48/SFC` and `48/30` |
| `02_klax_class_b_nav_only.png` | KLAX, 10 NM | The same under `MAPSTYLE 1`: the nav-only palette on black |
| `03_kbur_class_c_standard.png` | KBUR, 10 NM | The Burbank Class C in magenta: the surface area `48/SFC` (below ownship), the shelves `48/30` and `48/35`; the Whiteman Class D dashed, `-30` boxed. At `b078f0b1` the `48/SFC` label sat on the field, under the airport symbol and ownship; `88a20434` moves a label off the middle chord |
| `04_kbur_class_c_nav_only.png` | KBUR, 10 NM | The same, nav only |
| `05_r2515_restricted_10nm_standard.png` | Inside R-2515, 10 NM | Inside a restricted area there is no border on screen; its label `R-2515 UNL/SFC` and R-2508's say where you are. The Edwards Class D is dashed |
| `06_r2515_restricted_10nm_nav_only.png` | Inside R-2515, 10 NM | The same, nav only |
| `07_r2508_complex_50nm_standard.png` | The R-2508 complex, 50 NM | Restricted areas with the blue hatched band inside the line, MOAs with the magenta one, Class D dashed; no labels past 40 NM |
| `08_r2508_complex_50nm_nav_only.png` | The R-2508 complex, 50 NM | The same, nav only |
| `09_netfix_mapairspace_1_before.png` | KLAX, 10 NM | `MAPAIRSPACE` 1 |
| `10_netfix_mapairspace_0.png` | KLAX, 10 NM | After a netfix write of `MAPAIRSPACE 0` (as a head or a button would): every airspace line and label gone |
| `11_netfix_mapairspace_1_again.png` | KLAX, 10 NM | After `MAPAIRSPACE 1`: back |
| `12_glass_layers_panel_open.png` | KLAX, 10 NM | A tap on LAYERS (xdotool click on the glass at 1328,1003): the panel, AIRSPACE second, on (filled) |
| `13_glass_airspace_tapped_off.png` | KLAX, 10 NM | A tap on AIRSPACE (1388,512): the key is an outline, the airspace is gone, and `MAPAIRSPACE` reads `False` on the gateway |
| `14_glass_airspace_tapped_on.png` | KLAX, 10 NM | A second tap: filled again, the airspace back, `MAPAIRSPACE` reads `True` |

`beelink_kiosk/steps.jsonl` has one line per step: the time, the position, the
range, and `MAPAIRSPACE` and `MAPSTYLE` read back from the gateway after each grab.

Regenerate (the bench key in `$K`, both branches staged with `--ref`, and the
three options in the live map's config):

```sh
scp -i $K docs/aer-7590-evidence/bench_airspace.py pyefis@10.110.10.241:bench-scratch/aer7590/
ssh -i $K pyefis@10.110.10.241 'cd ~/bench-scratch/aer7590 && flock -w 900 /tmp/pyefis-bench.lock \
  ~/pyefis-venv/bin/python bench_airspace.py run1 lax lax@nav bur bur@nav r2515 r2515@nav \
  r2508 r2508@nav lax airspace-off airspace-on'
ssh -i $K pyefis@10.110.10.241 'cd ~/bench-scratch/aer7590 && flock -w 900 /tmp/pyefis-bench.lock \
  ~/pyefis-venv/bin/python bench_airspace.py run1 hold:lax tap:1328,1003 read'
ssh -i $K pyefis@10.110.10.241 'cd ~/bench-scratch/aer7590 && flock -w 900 /tmp/pyefis-bench.lock \
  ~/pyefis-venv/bin/python bench_airspace.py run1 hold:lax tap:1388,512 read tap:1388,512 read'
```

The tap coordinates are where the LAYERS key and the AIRSPACE toggle were on that
panel; read them off a grab before tapping on another.

## Performance (MAP-ASP-007)

`tests/perf/test_map_airspace_budget.py` with `PYEFIS_AIRSPACE_PACK` set to the
same pack, 800x600, standard style. Worker render is the median of three, label
places recomputed each time; paint p95 is over 40 frames after the first.
Section 9's bounds: worker render 600 ms, paint p95 15 ms. `88a20434` changed only
the order a label's places are tried in, after these were measured.

| Host | Worker render at 160 NM (LA / Washington / Nellis) | Paint p95 at 40 NM, labels on (LA / Washington / Nellis) | One-time pack load |
|---|---|---|---|
| Beelink, Intel N150 (pytest, the file above, at `b078f0b1`, 2026-12-08) | 110 / 121 / 134 ms | 4.1 / 3.9 / 3.0 ms | not timed |
| Pi 5 (the same layer calls as a script from a scratch copy at `b078f0b1`, pyEfis running beside it; its venv has no pytest) | 139 / 160 / 176 ms | 3.8 (LA) ms | 167 ms |
| Sandbox (x86 container, offscreen) | 238 / 248 / 330 ms | 4.5 / 3.9 / 3.1 ms | 300-440 ms |

The heaviest window in the pack is the Nellis ranges at 160 NM: about 435
sectors in the query box.
