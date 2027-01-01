# GLIDE5 bench evidence (AER-8755)

The moving map's glide layer on the Beelink bench (`10.110.10.241`), drawing
what fix-gateway's real `glide` plugin published on 2026-12-23. These are the
bench's own Qt, fonts, terrain tiles and airports pack, rendered offscreen at
1920x1080; they are not a photo of its glass. The bench's own gateway, pyEfis
service and checkouts were not touched.

| File | State | Bus at the grab (`bus.jsonl`) |
|---|---|---|
| `glide_valid.png` | Ring valid | `GLDSTAT` 0, `GLDAPTCNT` 2 (`N39`, `53NR`), `MAPGLIDE` true |
| `glide_held.png` | Ring on the held wind | `GLDSTAT` 128 (`0x80` WIND HELD), same ring and list |
| `glide_invalid.png` | No ring, reason shown | `GLDSTAT` 4 (`0x04` NO HEIGHT), ring and list failed |
| `glide_*_2x.png` | 2x nearest-neighbour crops of the label and the ring | |

The scene: 35.56 N, 82.78 W (west of Asheville), `TALT` 7,500 ft, track 090,
wind 270 at 20 kt, glide ratio 10, arrival height 1,000 ft, turn bank 30 deg,
`IAS.Vg` 70 kt. The ring is shaped by the Blue Ridge terrain in the bench's
GLO-30 tiles. `53NR` is marked; `N39`, the nearest listed airport, is not
drawn by the airports layer at 20 NM (its grid declutter keeps two airports a
cell), so it carries no mark (MAP-GLD-005: only an airport the airports layer
draws is marked). `FREEZE MONITOR OFF` is the expected cue of a pyEfis run
with no supervisor; the bench service has one.

`MAPGLIDE` was turned on the way a control head does it: `feed.py` pulsed
`TSBTN168`, and pyEfis's stock binding (slot 68, `buttons/map-glide.yaml`)
toggled the key. The GLIDE button lit green from the key.

## How to regenerate

On the Beelink, as `pyefis`:

```sh
D=~/bench-scratch/aer8755; mkdir -p $D; cd $D
git clone -q --depth 1 -b aer-8755/glide5-mapglide-writer https://github.com/billmallard/fix-gateway.git fgw
git clone -q --depth 1 -b aer-8755/glide5-glide-ring-layer https://github.com/billmallard/pyEfis.git pyEfis
cp pyEfis/docs/images/aer-8755/{cap.sh,feed.py,setup_cfg.py} .
sh ./cap.sh
```

`cap.sh` writes a private gateway config (`setup_cfg.py`: the stock config,
`NETFIX` on 127.0.0.1:3496 and `GLIDE` on, every other plugin off, the
installed airports pack and terrain tiles), starts that gateway from the
fix-gateway branch, feeds the glide plugin's inputs at 2 Hz (`feed.py`, one
state at a time: valid; held = `WINDSPD`/`WINDDIR` bad with `WINDHELD` true;
invalid = `TALT` failed), starts a scratch pyEfis offscreen on a one-map
screen, and takes a SIGUSR1 grab of each state under the bench lock. Revisions
used: fix-gateway `bacb4724`, pyEfis `77fe18a2`.
