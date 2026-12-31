# AER-9470 (MESATILE1) images

- `live-grab-stock-vs-tile.png`: `grab6.png` of `runs/pi5-grab-1win-stock` (top) and `runs/pi5-grab-1win-tile`
  (bottom) from `docs/perf/mesatile1/pi.sh`: `grim -o HDMI-A-2` on the Pi 5, 70 s into each run (45 s, then five
  grabs 5 s apart). Stacked with a 20 px white gap and scaled to half size (bilinear):

```python
from PIL import Image
a, b = Image.open("stock-grab6.png"), Image.open("tile-grab6.png")
w, h = a.size
s = Image.new("RGB", (w, h * 2 + 20), (255, 255, 255)); s.paste(a, (0, 0)); s.paste(b, (0, h + 20))
s.resize((w // 2, (h * 2 + 20) // 2)).save("live-grab-stock-vs-tile.png")
```

`grim` on the Pi returns RGB565-depth colour, so compare the two halves with each other, not with absolute values.
