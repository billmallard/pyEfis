# DATAPATH1 evidence (AER-9368, pyEfis#1100)

The Data Status page with a path line under each pack row.

| File | What it is |
|---|---|
| `beelink_top.png`, `beelink_scrolled_1.png`, `beelink_scrolled_end.png` | The Beelink's live glass (X11, 1920x1080) with branch `aer-9368/datapath1-pack-paths` staged, 2026-12-29. Top of the list, then two on-screen drags. The updater's `data.yaml` there names no `root:`, so the root is its default, `/home/pyefis/makerplane-data` (`/data/makerplane-data` is a symlink to it on that box). |
| `loadcheck_beelink.txt` | Every path the Beelink page shows, opened with the loader its editor field feeds (`loadcheck.py`). All load. |
| `before_pi5_status_offscreen.png`, `after_pi5_status_offscreen.png` | The Pi 5's real `status.json` and root (`/data/makerplane-data`) rendered offscreen in the sandbox at 1920x1080, `dev` then this branch. Not a photo of the Pi's glass. Before: the list ran behind Continue/About/Update. |

## Commands

Beelink, after `bench-deploy.sh --ref aer-9368/datapath1-pack-paths --owner AVIONICS --issue AER-9368`:

```sh
# grab.sh defines grab (ffmpeg x11grab of :0) and menu (SYSMENU rising edge on netfix)
ssh pyefis@10.110.10.241 "$(cat grab.sh); menu; sleep 0.8; xdotool mousemove 1638 70 click 1; sleep 2; grab /tmp/aer9368_ds0.png"
# drag the list up twice
ssh pyefis@10.110.10.241 "$(cat grab.sh); for i in 1 2; do xdotool mousemove 960 860 mousedown 1; for y in 800 700 600 500 460; do sleep 0.1; xdotool mousemove 960 \$y; done; xdotool mouseup 1; sleep 1; grab /tmp/aer9368_ds\$i.png; done"
ssh pyefis@10.110.10.241 'cd /tmp && QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python -' < loadcheck.py
```

Offscreen renders (sandbox, DejaVu fonts from matplotlib):

```sh
python3 render.py pi5_status.json after_pi5_status_offscreen.png 1920 1080 pi5_data.yaml
```
