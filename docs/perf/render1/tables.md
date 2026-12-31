# RENDER1 tables

Built by `tools/render1/make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz` (`runs/`).

### Pi 5: One instrument (432x425), asked for 60/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 58.8 | 130.1 | 2.21 | 452 | 107.5 | 100 (Thread (pooled) 95, WaylandEventThr 5) | 0.21 | - | 43.0 | 2 |
| sys-widget-gl | 6.8.2 | 58.8 | 149.8 | 2.54 | 393 | 156.0 | 4 | 0.16 | 2.6 | 16.4 | 2 |
| sys-dev-hsi | 6.8.2 | 58.8 | 250.1 | 4.25 | 235 | 224.9 | 121 (Thread (pooled) 116, WaylandEventThr 5) | 0.35 | - | 44.4 | 2 |
| sys-cxx | 6.8.2 | 58.8 | 105.9 | 1.80 | 556 | 84.0 | 97 (Thread (pooled) 93) | 0.18 | - | 41.7 | 2 |
| sys-cxx-threads | 6.8.2 | 58.8 | 57.5 | 0.97 | 1026 | 75.2 | 187 (Thread (pooled) 105, python 77) | 0.26 | - | 47.4 | 2 |
| new-widget | 6.12.1 | 58.8 | 156.7 | 2.67 | 375 | 169.2 | 4 | 0.17 | - | 37.2 | 2 |
| new-dev-hsi | 6.12.1 | 58.8 | 250.1 | 4.25 | 235 | 240.6 | 78 (Thread (pooled) 72, WaylandEventThr 6) | 0.32 | - | 44.0 | 2 |
| new-quick-painted | 6.12.1 | 58.8 | 177.3 | 3.01 | 332 | 27.8 | 209 (QSGRenderThread 204, WaylandEventThr 5) | 0.24 | 1.6 | 19.2 | 2 |
| new-quick-sg | 6.12.1 | 58.8 | 21.2 | 0.36 | 2778 | 35.3 | 39 (QSGRenderThread 34) | 0.07 | 1.5 | 17.4 | 2 |
| new-quick-sg-vk | 6.12.1 | 58.8 | 24.8 | 0.42 | 2381 | 35.5 | 40 (QSGRenderThread 37) | 0.08 | 1.1 | 24.9 | 2 |
| new-quick-widget | 6.12.1 | 58.8 | 61.5 | 1.04 | 957 | 78.1 | 5 | 0.08 | 3.1 | 15.9 | 2 |
| new-rhi | 6.12.1 | 58.8 | 75.0 | 1.27 | 784 | 87.8 | 4 | 0.09 | 3.2 | 14.1 | 2 |
| new-rhi-vk | 6.12.1 | 58.8 | 77.7 | 1.32 | 758 | 89.5 | 9 (python 6) | 0.10 | 3.2 | 22.1 | 2 |
| new-skia | 6.12.1 | 58.8 | 81.0 | 1.38 | 725 | 95.9 | 4 | 0.10 | 0.9 | 16.9 | 2 |
| new-wgpu | 6.12.1 | 58.8 | 570.0 | 9.68 | 103 | 930.6 | 275 (python 233, Thread (pooled) 37) | 1.21 | 2.2 | 41.6 | 2 |

### Pi 5: Full window (1920x1200, six instruments), asked for 30/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 30.3 | 536.2 | 17.68 | 57 | 335.1 | 504 (Thread (pooled) 501) | 0.84 | - | 101.2 | 2 |
| sys-widget-gl | 6.8.2 | 30.3 | 358.9 | 11.84 | 84 | 308.5 | 2 | 0.31 | 15.9 | 9.8 | 2 |
| sys-dev-hsi | 6.8.2 | 22.7 | 986.8 | 43.26 | 23 | 600.4 | 962 (Thread (pooled) 958) | 1.56 | - | 176.9 | 2 |
| sys-cxx | 6.8.2 | 30.3 | 478.3 | 15.78 | 63 | 278.4 | 502 (Thread (pooled) 499) | 0.78 | - | 101.2 | 2 |
| sys-cxx-threads | 6.8.2 | 30.3 | 335.3 | 11.06 | 90 | 324.3 | 951 (Thread (pooled) 603, python 346) | 1.28 | - | 105.0 | 2 |
| new-widget | 6.12.1 | 30.3 | 525.0 | 17.32 | 58 | 473.8 | 135 (Thread (pooled) 133) | 0.61 | - | 92.7 | 2 |
| new-dev-hsi | 6.12.1 | 24.7 | 982.0 | 39.72 | 25 | 677.5 | 765 (Thread (pooled) 763) | 1.44 | - | 150.6 | 2 |
| new-quick-painted | 6.12.1 | 30.3 | 613.4 | 20.26 | 49 | 19.1 | 837 (QSGRenderThread 617, Thread (pooled) 217) | 0.86 | 9.5 | 11.8 | 2 |
| new-quick-sg | 6.12.1 | 30.3 | 33.8 | 1.11 | 901 | 38.3 | 53 (QSGRenderThread 51) | 0.09 | 8.5 | 10.8 | 2 |
| new-quick-sg-vk | 6.12.1 | 30.3 | 36.5 | 1.21 | 830 | 38.8 | 42 (QSGRenderThread 40) | 0.08 | 6.5 | 16.1 | 2 |
| new-quick-widget | 6.12.1 | 30.3 | 86.9 | 2.87 | 348 | 98.0 | 2 | 0.10 | 19.2 | 10.6 | 2 |
| new-rhi | 6.12.1 | 30.3 | 138.9 | 4.58 | 218 | 146.6 | 2 | 0.15 | 20.2 | 9.6 | 2 |
| new-rhi-vk | 6.12.1 | 30.3 | 141.1 | 4.65 | 215 | 148.2 | 4 | 0.15 | 18.6 | 14.8 | 2 |
| new-skia | 6.12.1 | 30.3 | 118.4 | 3.91 | 256 | 127.2 | 2 | 0.13 | 9.3 | 10.1 | 2 |
| new-wgpu | 6.12.1 | 30.3 | 676.5 | 22.33 | 45 | 735.8 | 462 (Thread (pooled) 344, python 116) | 1.20 | 12.2 | 110.2 | 2 |

### Pi 5: Full window, asked for 60/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 48.2 | 990.6 | 20.43 | 49 | 693.6 | 709 (Thread (pooled) 703, WaylandEventThr 6) | 1.40 | - | 327.4 | 2 |
| sys-widget-gl | 6.8.2 | 58.8 | 575.5 | 9.79 | 102 | 474.4 | 3 | 0.48 | 30.7 | 16.1 | 2 |
| sys-dev-hsi | 6.8.2 | 22.9 | 992.6 | 43.03 | 23 | 606.4 | 967 (Thread (pooled) 963) | 1.57 | - | 185.4 | 2 |
| sys-cxx | 6.8.2 | 51.4 | 989.4 | 19.21 | 52 | 670.0 | 762 (Thread (pooled) 757, WaylandEventThr 6) | 1.43 | - | 353.6 | 2 |
| sys-cxx-threads | 6.8.2 | 54.8 | 728.1 | 13.24 | 76 | 677.4 | 1870 (Thread (pooled) 1163, python 698) | 2.55 | - | 250.3 | 2 |
| new-widget | 6.12.1 | 49.6 | 990.5 | 19.91 | 50 | 891.4 | 246 (Thread (pooled) 240, WaylandEventThr 6) | 1.14 | - | 187.2 | 2 |
| new-dev-hsi | 6.12.1 | 25.2 | 992.1 | 38.78 | 26 | 684.6 | 769 (Thread (pooled) 766) | 1.45 | - | 158.2 | 2 |
| new-quick-painted | 6.12.1 | 40.1 | 990.0 | 24.66 | 41 | 20.5 | 1182 (QSGRenderThread 872, Thread (pooled) 306) | 1.20 | 14.9 | 22.0 | 2 |
| new-quick-sg | 6.12.1 | 58.8 | 51.0 | 0.86 | 1156 | 60.5 | 95 (QSGRenderThread 90, WaylandEventThr 5) | 0.16 | 16.5 | 19.4 | 2 |
| new-quick-sg-vk | 6.12.1 | 58.9 | 57.5 | 0.98 | 1020 | 64.5 | 75 (QSGRenderThread 70) | 0.14 | 12.6 | 29.2 | 2 |
| new-quick-widget | 6.12.1 | 58.8 | 153.5 | 2.60 | 384 | 172.4 | 4 | 0.18 | 37.2 | 18.7 | 2 |
| new-rhi | 6.12.1 | 58.8 | 245.9 | 4.19 | 239 | 259.0 | 4 | 0.26 | 39.2 | 15.6 | 2 |
| new-rhi-vk | 6.12.1 | 58.8 | 256.2 | 4.36 | 230 | 270.0 | 9 | 0.28 | 36.0 | 24.9 | 2 |
| new-skia | 6.12.1 | 58.8 | 217.2 | 3.69 | 271 | 233.4 | 4 | 0.24 | 18.0 | 18.1 | 2 |
| new-wgpu | 6.12.1 | 42.5 | 741.0 | 17.13 | 58 | 585.6 | 516 (Thread (pooled) 496, python 16) | 1.10 | 17.4 | 147.2 | 2 |

### Pi 5: Two windows (1920x1200 + 1920x1080, twelve instruments), asked for 30/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 25.6 | 993.3 | 38.47 | 26 | 685.8 | 718 (Thread (pooled) 714) | 1.40 | - | 267.5 | 2 |
| sys-widget-gl | 6.8.2 | 30.3 | 586.0 | 19.34 | 52 | 484.9 | 4 | 0.49 | 29.7 | 14.8 | 2 |
| sys-dev-hsi | 6.8.2 | 11.3 | 993.9 | 87.77 | 11 | 575.3 | 1024 (Thread (pooled) 1023) | 1.60 | - | 146.3 | 2 |
| sys-cxx | 6.8.2 | 27.8 | 992.4 | 35.62 | 28 | 651.8 | 786 (Thread (pooled) 782) | 1.44 | - | 290.4 | 2 |
| sys-cxx-threads | 6.8.2 | 29.7 | 719.9 | 24.12 | 41 | 651.6 | 1861 (Thread (pooled) 1146, python 711) | 2.51 | - | 213.4 | 2 |
| new-widget | 6.12.1 | 25.7 | 993.7 | 38.60 | 26 | 927.7 | 160 (Thread (pooled) 157) | 1.09 | - | 183.2 | 2 |
| new-dev-hsi | 6.12.1 | 11.8 | 994.2 | 84.45 | 12 | 666.4 | 799 (Thread (pooled) 799) | 1.47 | - | 120.2 | 2 |
| new-quick-painted | 6.12.1 | 22.5 | 991.5 | 43.73 | 23 | 17.6 | 1319 (QSGRenderThread 1051, Thread (pooled) 264) | 1.34 | 15.4 | 19.4 | 2 |
| new-quick-sg | 6.12.1 | 30.3 | 61.8 | 2.04 | 490 | 68.8 | 113 (QSGRenderThread 108, WaylandEventThr 5) | 0.18 | 16.3 | 17.4 | 2 |
| new-quick-sg-vk | 6.12.1 | 30.3 | 66.5 | 2.19 | 457 | 70.0 | 93 (QSGRenderThread 90) | 0.16 | 12.4 | 27.8 | 2 |
| new-quick-widget | 6.12.1 | 30.3 | 172.5 | 5.70 | 176 | 189.3 | 4 | 0.19 | 36.7 | 16.4 | 2 |
| new-rhi | 6.12.1 | 30.3 | 262.9 | 8.67 | 115 | 274.4 | 4 | 0.28 | 38.1 | 15.2 | 2 |
| new-rhi-vk | 6.12.1 | 30.3 | 264.1 | 8.71 | 115 | 273.1 | 8 | 0.28 | 35.0 | 25.4 | 2 |
| new-skia | 6.12.1 | 30.3 | 221.4 | 7.30 | 137 | 234.9 | 4 | 0.24 | 17.6 | 15.9 | 2 |
| new-wgpu | 6.12.1 | 25.1 | 980.7 | 39.10 | 26 | 759.5 | 587 (Thread (pooled) 560, python 20) | 1.35 | 27.3 | 187.1 | 2 |

### Beelink: One instrument (432x425), asked for 60/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 58.8 | 294.8 | 5.01 | 200 | 193.5 | 217 (Thread (pooled) 213) | 0.41 | - | 27.9 | 2 |
| sys-widget-gl | 6.8.2 | 58.8 | 258.9 | 4.40 | 227 | 275.5 | 4 | 0.28 | 4.5 | 40.5 | 2 |
| sys-dev-hsi | 6.8.2 | 58.8 | 429.8 | 7.30 | 137 | 353.8 | 172 (Thread (pooled) 169) | 0.53 | - | 25.5 | 2 |
| sys-cxx | 6.8.2 | 58.8 | 268.1 | 4.56 | 219 | 163.0 | 227 (Thread (pooled) 224) | 0.39 | - | 30.4 | 2 |
| sys-cxx-threads | 6.8.2 | 58.8 | 86.8 | 1.48 | 676 | 84.7 | 377 (Thread (pooled) 238, python 134) | 0.46 | - | 38.9 | 2 |
| new-widget | 6.12.1 | 58.8 | 321.9 | 5.47 | 183 | 320.4 | 4 | 0.32 | - | 28.1 | 2 |
| new-dev-hsi | 6.12.1 | 58.8 | 436.4 | 7.42 | 135 | 394.9 | 89 (Thread (pooled) 86) | 0.48 | - | 24.9 | 2 |
| new-quick-painted | 6.12.1 | 58.8 | 340.1 | 5.78 | 173 | 38.1 | 414 (QSGRenderThread 412) | 0.45 | 3.4 | 27.9 | 2 |
| new-quick-sg | 6.12.1 | 58.8 | 65.3 | 1.11 | 901 | 86.5 | 87 (QSGRenderThread 83) | 0.17 | 2.5 | 46.2 | 2 |
| new-quick-sg-vk | 6.12.1 | 58.9 | 98.1 | 1.67 | 601 | 86.0 | 98 (QSGRenderThread 78, QXcbEventQueue 8) | 0.18 | 3.2 | 51.6 | 2 |
| new-quick-widget | 6.12.1 | 58.8 | 148.7 | 2.52 | 396 | 181.1 | 4 | 0.19 | 4.7 | 46.0 | 2 |
| new-rhi | 6.12.1 | 58.8 | 184.6 | 3.14 | 318 | 202.1 | 4 | 0.21 | 4.7 | 44.4 | 2 |
| new-rhi-vk | 6.12.1 | 58.8 | 203.2 | 3.46 | 289 | 204.2 | 19 (QXcbEventQueue 8, WSI swapchain q 6) | 0.22 | 5.5 | 47.8 | 2 |
| new-skia | 6.12.1 | 58.8 | 196.7 | 3.34 | 299 | 221.4 | 4 | 0.23 | 2.0 | 42.5 | 2 |
| new-wgpu | 6.12.1 | 58.8 | 482.1 | 8.20 | 122 | 886.2 | 285 (python 282) | 1.17 | 3.0 | 9.0 | 2 |

### Beelink: Full window (1920x1200, six instruments), asked for 30/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 30.3 | 678.6 | 22.40 | 45 | 373.6 | 699 (Thread (pooled) 697) | 1.07 | - | 48.8 | 2 |
| sys-widget-gl | 6.8.2 | 30.3 | 350.2 | 11.57 | 86 | 358.7 | 18 (python:gdrv# 16) | 0.38 | 19.5 | 20.7 | 2 |
| sys-dev-hsi | 6.8.2 | 29.5 | 880.1 | 29.71 | 34 | 496.2 | 827 (Thread (pooled) 827) | 1.32 | - | 34.0 | 2 |
| sys-cxx | 6.8.2 | 30.3 | 639.0 | 21.09 | 47 | 319.5 | 741 (Thread (pooled) 739) | 1.06 | - | 55.5 | 2 |
| sys-cxx-threads | 6.8.2 | 30.3 | 261.6 | 8.63 | 116 | 195.7 | 1308 (Thread (pooled) 881, python 426) | 1.50 | - | 80.0 | 2 |
| new-widget | 6.12.1 | 30.3 | 604.9 | 19.96 | 50 | 508.9 | 170 (Thread (pooled) 169) | 0.68 | - | 35.0 | 2 |
| new-dev-hsi | 6.12.1 | 28.4 | 916.1 | 32.14 | 31 | 601.9 | 566 (Thread (pooled) 566) | 1.17 | - | 31.7 | 2 |
| new-quick-painted | 6.12.1 | 27.1 | 637.0 | 23.44 | 43 | 16.6 | 768 (QSGRenderThread 552, Thread (pooled) 215) | 0.78 | 16.6 | 11.0 | 2 |
| new-quick-sg | 6.12.1 | 30.3 | 76.6 | 2.53 | 396 | 78.9 | 90 (QSGRenderThread 74, python:gdrv# 13) | 0.17 | 11.1 | 23.9 | 2 |
| new-quick-sg-vk | 6.12.1 | 30.3 | 93.5 | 3.08 | 324 | 78.3 | 87 (QSGRenderThread 77) | 0.17 | 12.1 | 26.4 | 2 |
| new-quick-widget | 6.12.1 | 30.3 | 162.2 | 5.34 | 187 | 168.2 | 18 (python:gdrv# 16) | 0.19 | 20.2 | 24.0 | 2 |
| new-rhi | 6.12.1 | 30.3 | 233.1 | 7.70 | 130 | 242.2 | 2 | 0.24 | 20.4 | 21.8 | 2 |
| new-rhi-vk | 6.12.1 | 30.3 | 242.4 | 8.01 | 125 | 244.4 | 9 | 0.25 | 22.2 | 24.2 | 2 |
| new-skia | 6.12.1 | 30.3 | 250.3 | 8.25 | 121 | 256.8 | 11 (python:gdrv# 9) | 0.27 | 7.2 | 22.2 | 2 |
| new-wgpu | 6.12.1 | 30.3 | 487.0 | 16.07 | 62 | 886.2 | 279 (python 279) | 1.17 | 10.9 | 6.0 | 2 |

### Beelink: Full window, asked for 60/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 58.7 | 889.6 | 15.15 | 66 | 464.2 | 954 (Thread (pooled) 953) | 1.42 | - | 67.7 | 2 |
| sys-widget-gl | 6.8.2 | 58.8 | 457.5 | 7.78 | 129 | 469.6 | 24 (python:gdrv# 22) | 0.49 | 37.3 | 22.6 | 2 |
| sys-dev-hsi | 6.8.2 | 41.8 | 946.8 | 22.55 | 44 | 592.0 | 785 (Thread (pooled) 785) | 1.38 | - | 45.3 | 2 |
| sys-cxx | 6.8.2 | 58.6 | 893.2 | 15.23 | 66 | 423.5 | 1068 (Thread (pooled) 1066) | 1.49 | - | 76.6 | 2 |
| sys-cxx-threads | 6.8.2 | 58.6 | 381.3 | 6.50 | 154 | 277.4 | 2183 (Thread (pooled) 1500, python 680) | 2.46 | - | 139.9 | 2 |
| new-widget | 6.12.1 | 58.8 | 817.2 | 13.89 | 72 | 672.5 | 242 (Thread (pooled) 241) | 0.92 | - | 61.5 | 2 |
| new-dev-hsi | 6.12.1 | 34.2 | 952.2 | 27.75 | 36 | 639.5 | 562 (Thread (pooled) 562) | 1.20 | - | 36.6 | 2 |
| new-quick-painted | 6.12.1 | 42.1 | 754.0 | 17.85 | 56 | 19.6 | 920 (QSGRenderThread 662, Thread (pooled) 257) | 0.94 | 23.2 | 13.2 | 2 |
| new-quick-sg | 6.12.1 | 58.8 | 129.5 | 2.21 | 454 | 139.3 | 160 (QSGRenderThread 130, python:gdrv# 26) | 0.30 | 21.4 | 40.5 | 2 |
| new-quick-sg-vk | 6.12.1 | 58.8 | 161.6 | 2.75 | 364 | 139.7 | 157 (QSGRenderThread 137, QXcbEventQueue 8) | 0.30 | 23.4 | 46.6 | 2 |
| new-quick-widget | 6.12.1 | 58.8 | 299.3 | 5.09 | 196 | 310.9 | 33 (python:gdrv# 29) | 0.34 | 39.2 | 43.8 | 2 |
| new-rhi | 6.12.1 | 58.8 | 424.2 | 7.21 | 139 | 438.8 | 3 | 0.44 | 39.2 | 32.8 | 2 |
| new-rhi-vk | 6.12.1 | 58.8 | 433.4 | 7.37 | 136 | 435.8 | 14 (QXcbEventQueue 6) | 0.45 | 42.7 | 35.6 | 2 |
| new-skia | 6.12.1 | 58.8 | 419.5 | 7.13 | 140 | 425.3 | 19 (python:gdrv# 16) | 0.44 | 13.9 | 30.1 | 2 |
| new-wgpu | 6.12.1 | 58.8 | 522.8 | 8.89 | 112 | 892.5 | 259 (python 256) | 1.15 | 21.1 | 10.0 | 2 |

### Beelink: Two windows (1920x1200 + 1920x1080, twelve instruments), asked for 30/s

| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s | other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sys-widget | 6.8.2 | 29.5 | 905.3 | 30.29 | 33 | 466.6 | 900 (Thread (pooled) 899) | 1.37 | - | 67.0 | 2 |
| sys-widget-gl | 6.8.2 | 30.3 | 438.4 | 14.46 | 69 | 446.4 | 23 (python:gdrv# 20) | 0.47 | 37.2 | 23.7 | 2 |
| sys-dev-hsi | 6.8.2 | 15.1 | 995.2 | 65.80 | 15 | 495.4 | 1029 (Thread (pooled) 1029) | 1.52 | - | 32.2 | 2 |
| sys-cxx | 6.8.2 | 30.3 | 905.2 | 29.87 | 33 | 427.4 | 1024 (Thread (pooled) 1023) | 1.45 | - | 76.5 | 2 |
| sys-cxx-threads | 6.8.2 | 30.2 | 452.1 | 14.96 | 67 | 274.8 | 2070 (Thread (pooled) 1390, python 677) | 2.34 | - | 137.0 | 2 |
| new-widget | 6.12.1 | 30.3 | 814.0 | 26.86 | 37 | 695.9 | 145 (Thread (pooled) 143) | 0.84 | - | 60.2 | 2 |
| new-dev-hsi | 6.12.1 | 13.8 | 996.1 | 71.99 | 14 | 625.8 | 655 (Thread (pooled) 655) | 1.28 | - | 28.3 | 2 |
| new-quick-painted | 6.12.1 | 24.1 | 861.7 | 35.66 | 28 | 15.8 | 1025 (QSGRenderThread 815, Thread (pooled) 209) | 1.04 | 25.4 | 16.5 | 2 |
| new-quick-sg | 6.12.1 | 30.3 | 129.2 | 4.27 | 234 | 126.7 | 155 (QSGRenderThread 126, python:gdrv# 24) | 0.28 | 21.6 | 42.8 | 2 |
| new-quick-sg-vk | 6.12.1 | 30.3 | 157.6 | 5.20 | 192 | 127.8 | 158 (QSGRenderThread 136, WSI swapchain q 8) | 0.28 | 22.6 | 46.8 | 2 |
| new-quick-widget | 6.12.1 | 30.3 | 487.8 | 16.10 | 62 | 437.0 | 33 (python:gdrv# 21, QXcbEventQueue 12) | 0.47 | 38.2 | 72.0 | 2 |
| new-rhi | 6.12.1 | 30.3 | 493.9 | 16.30 | 61 | 461.0 | 9 (QXcbEventQueue 9) | 0.47 | 38.8 | 57.5 | 2 |
| new-rhi-vk | 6.12.1 | 30.3 | 383.5 | 12.66 | 79 | 380.5 | 15 (QXcbEventQueue 6) | 0.40 | 38.0 | 35.5 | 2 |
| new-skia | 6.12.1 | 30.3 | 386.9 | 12.76 | 78 | 386.8 | 18 (python:gdrv# 16) | 0.41 | 13.5 | 32.1 | 2 |
| new-wgpu | 6.12.1 | 30.3 | 538.2 | 17.77 | 56 | 865.0 | 268 (python 268) | 1.14 | 20.7 | 10.2 | 2 |

