# QUICK1 capture sheets (AER-9542)

`pi5/` and `beelink/`: one sheet per instrument (`hsi.png`, `airspeed.png`), one row per pinned FIX state: dev's
widgets, the Qt Quick view, and the pixels differing by more than 24/255 (red over dev). `hsi-*-zoom.png`: the
`turn-vloc-gs` state's readout panel and numerals, nearest-neighbour 4x, dev above Qt Quick.
`pi5/hsi-readout-zoom-subpixel.png`: the same with Qt Quick's default subpixel text.

Made with greyscale text (`QSG_DISTANCEFIELD_ANTIALIASING=gray`, the spike's setting):

```sh
sh tools/quick1/cap-pi.sh      # Pi 5, labwc, V3D GL ES; writes cap-gray/ and cap-subpixel/
sh tools/quick1/cap-bl.sh      # Beelink, X11, Intel GL
python3 tools/quick1/sheet.py <cap-gray dir> docs/images/aer-9542/<bench>
```
