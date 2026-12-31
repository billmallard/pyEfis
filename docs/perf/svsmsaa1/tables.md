
### Pi 5, 1920x1200: every configuration

| Config | Runs | SVS/s | pyEfis GPU ms/s | ms per SVS frame | queue sum ms/s | overlap ms/s | compositor ms/s | GPU MHz | max temp C | throttled |
|---|---|---|---|---|---|---|---|---|---|---|
| pi5-base | 2 | 21.1 (20.6-21.6) | 975.4 (964.4-986.5) | 46.20 (45.61-46.79) | 1076.4 (1060.6-1092.2) | 101.0 (96.2-105.7) | 0.0 | 950 (940-960) | 83.0 | 0 |
| pi5-msaa1 | 2 | 24.4 (24.4-24.4) | 813.2 (812.2-814.1) | 33.30 (33.22-33.39) | 831.6 (828.5-834.8) | 18.4 (16.2-20.7) | 0.0 | 958 (955-960) | 83.2 | 1 |
| pi5-split-fxaa | 2 | 19.5 (19.2-19.8) | 978.9 (974.6-983.2) | 50.16 (49.60-50.73) | 1029.2 (1023.8-1034.7) | 50.4 (49.3-51.5) | 0.0 | 960 | 83.1 | 1 |
| pi5-split | 2 | 19.8 (19.8-19.8) | 954.0 (951.8-956.2) | 48.20 (48.12-48.29) | 995.1 (991.5-998.6) | 41.1 (39.8-42.4) | 0.0 | 960 | 83.0 | 0 |
| pi5-x-base-aiover | 1 | 20.9 | 983.7 | 46.98 | 1078.1 | 94.4 | 0.0 | 960 | 77.5 | 0 |
| pi5-x-msaa1-aiover | 1 | 26.1 | 839.5 | 32.14 | 864.6 | 25.1 | 0.0 | 950 | 83.3 | 1 |
| pi5-x-split-aiover | 1 | 26.0 | 936.5 | 36.07 | 990.5 | 54.0 | 0.0 | 960 | 82.2 | 1 |

### Pi 5, 1920x1200: pyEfis's render jobs by kind (render-list length)

| Config | Kind (RCL bytes) | Jobs/s | Render ms per job | p95 | Bin ms per job | Render ms/s |
|---|---|---|---|---|---|---|
| pi5-base (pi5-base-r1) | 600 | 21.78 | 39.08 | 44.79 | 5.39 | 851.3 |
| pi5-base (pi5-base-r1) | 543 | 21.77 | 5.44 | 7.21 | 0.24 | 118.4 |
| pi5-split (pi5-split-r1) | 693 | 19.91 | 22.74 | 26.32 | 2.33 | 452.6 |
| pi5-split (pi5-split-r1) | 600 | 19.91 | 19.2 | 23.38 | 1.19 | 382.2 |
| pi5-split (pi5-split-r1) | 543 | 19.91 | 4.39 | 6.34 | 0.32 | 87.3 |
| pi5-split-fxaa (pi5-split-fxaa-r1) | 693 | 19.8 | 22.42 | 26.14 | 2.48 | 444.1 |
| pi5-split-fxaa (pi5-split-fxaa-r1) | 600 | 19.81 | 21.42 | 24.75 | 1.04 | 424.5 |
| pi5-split-fxaa (pi5-split-fxaa-r1) | 543 | 19.8 | 4.56 | 5.97 | 0.3 | 90.4 |
| pi5-msaa1 (pi5-msaa1-r1) | 693 | 24.46 | 25.48 | 29.59 | 4.66 | 623.5 |
| pi5-msaa1 (pi5-msaa1-r1) | 543 | 24.46 | 3.76 | 6.44 | 0.22 | 92.0 |
| pi5-x-base-aiover (pi5-x-base-aiover-r1) | 600 | 21.11 | 40.52 | 46.34 | 4.86 | 855.5 |
| pi5-x-base-aiover (pi5-x-base-aiover-r1) | 543 | 21.11 | 5.44 | 7.47 | 0.25 | 114.8 |
| pi5-x-split-aiover (pi5-x-split-aiover-r1) | 693 | 26.05 | 22.6 | 26.36 | 2.39 | 588.8 |
| pi5-x-split-aiover (pi5-x-split-aiover-r1) | 600 | 26.05 | 7.74 | 10.33 | 0.65 | 201.7 |
| pi5-x-split-aiover (pi5-x-split-aiover-r1) | 543 | 26.05 | 4.35 | 5.89 | 0.29 | 113.3 |
| pi5-x-msaa1-aiover (pi5-x-msaa1-aiover-r1) | 693 | 26.26 | 24.97 | 29.28 | 3.93 | 655.6 |
| pi5-x-msaa1-aiover (pi5-x-msaa1-aiover-r1) | 543 | 26.26 | 3.82 | 5.86 | 0.22 | 100.2 |

### Saving against dev

| Config | SVS/s | ms per frame | saves (ms per frame) |
|---|---|---|---|
| pi5-base | 21.1 | 46.20 | - |
| pi5-split | 19.8 | 48.20 | -2.00 |
| pi5-split-fxaa | 19.5 | 50.16 | -3.96 |
| pi5-msaa1 | 24.4 | 33.30 | 12.90 |
| pi5-x-base-aiover | 20.9 | 46.98 | -0.78 |
| pi5-x-split-aiover | 26.0 | 36.07 | 10.13 |
| pi5-x-msaa1-aiover | 26.1 | 32.14 | 14.06 |
