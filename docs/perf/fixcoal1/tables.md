| Config | Runs | Main SVS /s | Main air data /s | 2nd display /s | Gap p95 ms | GUI busy | GUI CPU % | GPU % | Main frame ms (paint / swap / other) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| beelink-br-1win-20hz | 1 | 30.2 | 28.3 | - | 48 | 0.86 | 79 | 41 | 13.9 (10.6 / 1.5 / 1.8) | floor |
| beelink-br-1win-50hz | 4 | 29.4-30.1 | 28.9-29.4 | - | 47-52 | 0.89-0.95 | 79-84 | 44-45 | 12.1-13.8 (9.1-10.4 / 1.3-1.4 / 1.8-2.0) | target |
| beelink-br-nosvs-engine-50hz | 2 | 0.0 | - | - | 30-31 | 0.43-0.57 | 38-51 | 0 | 14.3-15.3 (11.8-12.0 / 0.0 / 2.6-3.3) | fail |
| beelink-dev-1win-20hz | 1 | 29.8 | 26.8 | - | 48 | 0.87 | 85 | 48 | 14.4 (10.8 / 1.8 / 1.7) | floor |
| beelink-dev-1win-50hz | 4 | 15.2-20.1 | 15.2-19.8 | - | 67-88 | 0.76-0.78 | 88-88 | 32-36 | 13.4-16.0 (10.4-12.9 / 1.4-1.4 / 1.6-1.7) | floor |
| beelink-dev-nosvs-engine-50hz | 1 | 0.0 | - | - | 19 | 0.69 | 68 | 0 | 7.0 (6.2 / 0.0 / 0.9) | fail |
