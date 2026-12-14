# NDLYR1: the ND option list stacks on the LAYERS key

billmallard/pyEfis#865. Captured on the Beelink bench (X11 kiosk, 1920x1080)
on 2026-12-14, screen `PFD`, Map tab, map in ND EXPANDED with `layer_panel:
true`. All four option layers were on: `MAPAIRPORTS`, `MAPFIXES`,
`MAPNAVAIDS` and `MAPRADAR` read `True` over netfix before each frame.

| File | What it shows |
|------|---------------|
| `before_full.png` | `dev` (4659acab). The list shows ARPT and WPT; STA and WXR are painted under the LAYERS key. |
| `after_full.png` | This branch (a31d43b9). ARPT, WPT, STA, WXR on their panel, directly above the key. |
| `before_corner_4opts.png`, `after_corner_4opts.png` | The bottom-left 420x240 of those frames (x 1250, y 820), scaled 2x nearest-neighbour. |
| `after_corner_2opts.png` | This branch with `MAPNAVAIDS` and `MAPRADAR` written `False` (airports and fixes only, the case in the issue), same crop. Both keys were written back to `True` afterwards. |

## How they were made

```sh
# on the bench, before: dev as deployed; after: staged with
#   bench-deploy.sh --ref aer-8095/ndlyr1-layers-key --owner AVIONICS --issue AER-8095
DISPLAY=:0 ffmpeg -loglevel error -y -f x11grab -i :0 -frames:v 1 after_full.png
# two options: write the keys over netfix (127.0.0.1:3490)
#   @wMAPNAVAIDS;False  @wMAPRADAR;False   ... grab ...   then both back to True
```

The crops: `QImage(f).copy(1250, 820, 420, 240).scaled(840, 480,
transformMode=FastTransformation)`.
