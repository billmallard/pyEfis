# GLPASS1 grab comparison, pi5

Built by `compare.py`. dev: 12 grabs. Region compared: x 0, y 0, 1248x1200. A pixel counts only where neither run's own grabs move.

| Variant | Grabs | Moving in dev / in variant (px) | Compared px | Differing px | of them > 8 levels | > 32 levels | Clusters |
|---|---|---|---|---|---|---|---|
| gl | 12 | 22599 / 30108 | 1465716 | 9810 | 6141 | 2509 | 17 |
| img | 12 | 22599 / 25936 | 1469293 | 316 | 33 | 0 | 10 |

dev's first grab: `pi5-grab-dev/grab1.png`

## gl against dev

gl's first grab: `pi5-grab-gl/grab1.png`

| Box x, y, w x h | Differing px | Largest difference (of 255) | Crop |
|---|---|---|---|
| 448, 736, 352x432 | 4589 | 238 | pi5-gl-00.png |
| 1008, 352, 192x176 | 1999 | 197 | pi5-gl-01.png |
| 1120, 160, 80x176 | 1053 | 246 | pi5-gl-02.png |
| 144, 64, 128x48 | 708 | 254 | pi5-gl-03.png |
| 1008, 656, 128x64 | 391 | 65 | pi5-gl-04.png |
| 1040, 64, 48x32 | 361 | 255 | pi5-gl-05.png |
| 1008, 544, 192x80 | 236 | 207 | pi5-gl-06.png |
| 528, 960, 128x48 | 217 | 65 | pi5-gl-07.png |
| 192, 368, 80x48 | 192 | 50 | pi5-gl-08.png |
| 1104, 64, 32x48 | 87 | 58 | pi5-gl-09.png |
| 1120, 528, 32x16 | 72 | 179 | pi5-gl-10.png |
| 128, 928, 32x32 | 42 | 133 | pi5-gl-11.png |
| 1008, 64, 16x48 | 40 | 50 | - |
| 144, 416, 32x16 | 22 | 8 | - |
| 1168, 528, 32x16 | 13 | 4 | - |
| 192, 432, 16x16 | 5 | 8 | - |
| 624, 1104, 16x16 | 2 | 8 | - |

## img against dev

img's first grab: `pi5-grab-img/grab1.png`

| Box x, y, w x h | Differing px | Largest difference (of 255) | Crop |
|---|---|---|---|
| 1008, 384, 208x80 | 149 | 9 | pi5-img-00.png |
| 1008, 544, 192x80 | 87 | 9 | pi5-img-01.png |
| 144, 416, 64x32 | 44 | 8 | pi5-img-02.png |
| 1008, 496, 112x32 | 29 | 8 | pi5-img-03.png |
| 832, 464, 32x16 | 2 | 4 | pi5-img-04.png |
| 464, 432, 16x16 | 1 | 8 | pi5-img-05.png |
| 528, 432, 16x16 | 1 | 4 | pi5-img-06.png |
| 672, 432, 16x16 | 1 | 8 | pi5-img-07.png |
| 864, 432, 16x16 | 1 | 16 | pi5-img-08.png |
| 960, 432, 16x16 | 1 | 8 | pi5-img-09.png |

