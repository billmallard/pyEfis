# Local strips (sandbox, before the bench runs)

`tools/map_chart_capture.py` on an 1880 x 1000 map (ND EXPANDED track up,
ND CTR north up) at 40.45 N 105.01 W (Fort Collins), track 23, with the
us-west charts pack's tiles for 38-42 N, 103-108 W copied from the Beelink,
and its airspace and airports packs. dev is `origin/dev`; fix is this
branch. Crops are 300 x 200 screen px, enlarged 2x nearest-neighbour by
`strip.py`:

```sh
python3 strip.py track_up 20 940 600 300 200 2 1
python3 strip.py track_up 5 940 700 300 200 2 1
python3 strip.py north_up 40 1100 450 300 200 2 0.25
```

The last argument is screen px per source px (the source crop is the tile
at its own pitch). The white band in the 40 NM strip is the pack's own clear
band north of 40 N (CHARTSEAM1), on dev too. Rendered in the sandbox with
DejaVu fonts, so the map's own labels differ from the bench's.
