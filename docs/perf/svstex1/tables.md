### Round 1

| Run | SVS/s | GPU busy ms/s (union) | GPU ms/frame | GPU MHz | Temp C | Throttle flag |
|---|---|---|---|---|---|---|
| pi5-dev-r1 | 21.2 | 979 | 46.23 | 960.0 | 80.1 | 1.0 |
| pi5-dev-r2 | 21.1 | 981 | 46.36 | 950.0 | 83.3 | 1.0 |
| pi5-dev-r3 | 21.1 | 978 | 46.44 | 950.0 | 83.2 | 1.0 |
| pi5-notex-r1 | 22.6 | 803 | 35.55 | 960.0 | 82.4 | 1.0 |
| pi5-notex-r2 | 22.7 | 807 | 35.55 | 960.0 | 82.5 | 1.0 |
| pi5-notex-r3 | 23.0 | 817 | 35.51 | 960.0 | 82.5 | 1.0 |
| pi5-tex-r1 | 22.2 | 875 | 39.34 | 960.0 | 82.3 | 1.0 |
| pi5-tex-r2 | 22.1 | 867 | 39.23 | 955.0 | 83.0 | 1.0 |
| pi5-tex-r3 | 22.3 | 880 | 39.45 | 960.0 | 83.3 | 1.0 |

| Configuration | Repeats | SVS/s | GPU ms/frame (range) | Saving against dev |
|---|---|---|---|---|
| dev (hashed noise) | 3 | 21.1 | 46.3 (46.2-46.4) | - |
| lattice texture (`ebfe32cf`) | 3 | 22.2 | 39.3 (39.2-39.5) | 7.0 |
| texture off (`terrain_texture: 0`, on dev) | 3 | 22.8 | 35.5 (35.5-35.5) | 10.8 |

### Round 2

| Run | SVS/s | GPU busy ms/s (union) | GPU ms/frame | GPU MHz | Temp C | Throttle flag |
|---|---|---|---|---|---|---|
| pi5-dev-r4 | 21.4 | 984 | 45.89 | 960.0 | 81.6 | 1.0 |
| pi5-dev-r5 | 21.1 | 981 | 46.61 | 945.0 | 83.5 | 1.0 |
| pi5-dev-r6 | 20.9 | 975 | 46.62 | 940.0 | 83.4 | 1.0 |
| pi5-lat-r4 | 22.6 | 885 | 39.17 | 955.0 | 82.8 | 1.0 |
| pi5-lat-r5 | 21.9 | 859 | 39.15 | 955.0 | 83.0 | 1.0 |
| pi5-lat-r6 | 22.2 | 876 | 39.50 | 950.0 | 83.0 | 1.0 |
| pi5-skip-r4 | 22.7 | 918 | 40.39 | 960.0 | 83.2 | 1.0 |
| pi5-skip-r5 | 22.8 | 923 | 40.45 | 955.0 | 83.1 | 1.0 |
| pi5-skip-r6 | 22.6 | 910 | 40.29 | 955.0 | 83.1 | 1.0 |

| Configuration | Repeats | SVS/s | GPU ms/frame (range) | Saving against dev |
|---|---|---|---|---|
| dev (hashed noise) | 3 | 21.1 | 46.4 (45.9-46.6) | - |
| lattice texture (`ebfe32cf`) | 3 | 22.2 | 39.3 (39.1-39.5) | 7.1 |
| lattice texture, faded octaves' reads skipped (`95f31a8d`) | 3 | 22.7 | 40.4 (40.3-40.5) | 6.0 |
