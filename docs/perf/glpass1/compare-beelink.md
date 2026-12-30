# GLPASS1 grab comparison, beelink

Built by `compare.py`. dev: 12 grabs. Region compared: x 0, y 0, 1248x1200. A pixel counts only where neither run's own grabs move.

| Variant | Grabs | Moving in dev / in variant (px) | Compared px | Differing px | of them > 8 levels | > 32 levels | Clusters |
|---|---|---|---|---|---|---|---|
| gl | 12 | 33957 / 37871 | 1449924 | 17849 | 10173 | 5671 | 18 |
| img | 12 | 33957 / 46734 | 1451241 | 820 | 0 | 0 | 17 |

dev's first grab: `beelink-grab-dev/probe1.jsonl.shot0.png`

## gl against dev

gl's first grab: `beelink-grab-gl/probe1.jsonl.shot0.png`

| Box x, y, w x h | Differing px | Largest difference (of 255) | Crop |
|---|---|---|---|
| 448, 736, 352x432 | 8154 | 236 | beelink-gl-00.png |
| 1008, 160, 208x464 | 6988 | 250 | beelink-gl-01.png |
| 1008, 64, 128x48 | 1128 | 255 | beelink-gl-02.png |
| 144, 64, 128x48 | 613 | 255 | beelink-gl-03.png |
| 208, 368, 64x48 | 513 | 109 | beelink-gl-04.png |
| 1008, 656, 128x64 | 399 | 80 | beelink-gl-05.png |
| 592, 944, 112x80 | 289 | 143 | beelink-gl-06.png |
| 608, 1104, 32x32 | 71 | 73 | beelink-gl-07.png |
| 1120, 352, 16x16 | 58 | 197 | beelink-gl-08.png |
| 128, 928, 32x32 | 27 | 152 | beelink-gl-09.png |
| 144, 432, 16x16 | 10 | 1 | beelink-gl-10.png |
| 176, 400, 16x16 | 6 | 1 | beelink-gl-11.png |
| 224, 432, 16x16 | 3 | 1 | - |
| 880, 432, 48x32 | 3 | 1 | - |
| 784, 416, 32x16 | 2 | 2 | - |
| 704, 432, 16x16 | 1 | 1 | - |
| 960, 448, 16x16 | 1 | 1 | - |
| 848, 464, 16x16 | 1 | 1 | - |

## img against dev

img's first grab: `beelink-grab-img/probe1.jsonl.shot0.png`

| Box x, y, w x h | Differing px | Largest difference (of 255) | Crop |
|---|---|---|---|
| 1008, 368, 208x96 | 381 | 1 | beelink-img-00.png |
| 1008, 496, 192x128 | 328 | 1 | beelink-img-01.png |
| 1120, 384, 80x16 | 54 | 1 | beelink-img-02.png |
| 144, 400, 48x48 | 47 | 1 | beelink-img-03.png |
| 1120, 672, 16x48 | 33 | 1 | beelink-img-04.png |
| 208, 400, 64x16 | 18 | 1 | beelink-img-05.png |
| 1104, 496, 32x32 | 7 | 1 | beelink-img-06.png |
| 880, 432, 48x32 | 3 | 1 | beelink-img-07.png |
| 224, 432, 16x16 | 2 | 1 | beelink-img-08.png |
| 960, 432, 16x32 | 2 | 1 | beelink-img-09.png |
| 1136, 544, 16x16 | 2 | 1 | beelink-img-10.png |
| 704, 432, 16x16 | 1 | 1 | beelink-img-11.png |
| 784, 448, 16x16 | 1 | 3 | - |
| 816, 448, 16x16 | 1 | 3 | - |
| 848, 464, 16x16 | 1 | 1 | - |
| 912, 528, 16x16 | 1 | 1 | - |
| 1232, 688, 16x16 | 1 | 1 | - |

