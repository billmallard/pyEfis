# QUICK1 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`. Repeats as min-max.

## pi5: the three second windows

| Second window | Runs | SVS /s | 2nd window frames /s | HSI /s | Airspeed /s | Slowest of the 2nd window /s | GUI busy | GUI CPU % | V3D/GPU render % | Process CPU % | Temp C | Throttled samples | System CPU % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today: six-pack, widgets | 2 | 13.7-13.8 | 13.7-13.8 | 13.7 | 13.7-13.8 | 13.7 (TurnCoordinator) | 0.98 | 88 | 63-64 | 116 | 79.6-79.8 | 21%-26% | 37 |
| control: HSI + airspeed dial, widgets | 2 | 18.0 | 17.4 | 17.4 | 17.3-17.4 | 17.3-17.4 (Airspeed) | 0.97 | 87 | 81 | 116 | 80.0 | 28%-35% | 36 |
| QUICK1: HSI + airspeed dial, Qt Quick (drain in the polish pass) | 2 | 20.2-20.3 | 17.5-17.6 | 17.5-17.6 | 17.5-17.6 | 17.5-17.6 (HSI) | 0.98 | 82-83 | 97-98 | 105-108 | 79.3-80.2 | 21%-32% | 34 |
| QUICK1: HSI + airspeed dial, Qt Quick (drain on afterAnimating) | 2 | 19.5-19.9 | 16.1-16.8 | 17.6-17.9 | 17.6-17.9 | 17.6-17.9 (Airspeed) | 0.98 | 80-82 | 97 | 104-106 | 79.1-79.6 | 8%-18% | 32-33 |

## beelink: the three second windows

| Second window | Runs | SVS /s | 2nd window frames /s | HSI /s | Airspeed /s | Slowest of the 2nd window /s | GUI busy | GUI CPU % | V3D/GPU render % | Process CPU % | Temp C | Throttled samples | System CPU % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today: six-pack, widgets | 2 | 21.8-22.0 | 20.7 | 19.4-19.8 | 19.4-19.6 | 17.9-18.2 (Altimeter) | 0.97 | 85-86 | 39 | 115-116 | 65.3-65.9 | 0% | 37-38 |
| control: HSI + airspeed dial, widgets | 2 | 28.6-28.8 | 19.8-20.0 | 19.8-19.9 | 19.0-19.2 | 19.0-19.2 (Airspeed) | 0.94 | 82-83 | 40-41 | 110-111 | 65.5-66.1 | 0% | 35-36 |
| QUICK1: HSI + airspeed dial, Qt Quick (drain in the polish pass) | 2 | 30.0-30.1 | 18.1-18.4 | 18.1-18.4 | 18.0-18.2 | 18.0-18.2 (Airspeed) | 0.84-0.85 | 76-77 | 36 | 101 | 60.1-65.3 | 0% | 33 |
| QUICK1: HSI + airspeed dial, Qt Quick (drain on afterAnimating) | 2 | 30.1 | 17.1-18.7 | 17.2-18.7 | 16.7-18.4 | 16.7-18.4 (Airspeed) | 0.85-0.86 | 78 | 35-37 | 102-103 | 63.9-65.5 | 0% | 33 |

## The second window's GUI-thread cost (attribution runs)

| Bench | Second window | ms/s | of it | per instrument update (ms) |
|---|---|---|---|---|
| pi5 | today: six-pack, widgets | 319.2 | flushes incl. paints | 23.68 |
| pi5 | QUICK1: HSI + airspeed dial, Qt Quick (drain in the polish pass) | 17.2 | quick:view HSI 10.5, polish/sync 4.3, quick:view Airspeed 1.4, quick:frame 1.0 | 1.00 |
| pi5 | QUICK1: HSI + airspeed dial, Qt Quick (drain on afterAnimating) | 32.6 | polish/sync 19.0, quick:view HSI 10.7, quick:view Airspeed 1.5, quick:frame 1.4 | 1.88 |
| pi5 | control: HSI + airspeed dial, widgets | 154.6 | flushes incl. paints | 9.34 |
| beelink | today: six-pack, widgets | 271.6 | flushes incl. paints | 15.30 |
| beelink | QUICK1: HSI + airspeed dial, Qt Quick (drain in the polish pass) | 14.6 | quick:view HSI 8.4, polish/sync 4.2, quick:view Airspeed 1.0, quick:frame 1.0 | 0.84 |
| beelink | QUICK1: HSI + airspeed dial, Qt Quick (drain on afterAnimating) | 17.4 | quick:view HSI 9.2, polish/sync 6.0, quick:frame 1.1, quick:view Airspeed 1.1 | 1.03 |
| beelink | control: HSI + airspeed dial, widgets | 138.1 | flushes incl. paints | 7.04 |

## FRAME1's frame-rate table, every run

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| pi5-attrib-six | 1 | 13.5 | 13.5 (Airspeed_Tape) | 13.5 (TurnCoordinator) | 96 | 0.97 | 88 | 19.4 (13.5 / 2.9 / 2.9) |
| pi5-attrib-twoq | 1 | 19.9 | 19.8 (Airspeed_Tape) | 17.3 (Airspeed) | 67 | 0.97 | 85 | 21.9 (14.0 / 4.5 / 3.4) |
| pi5-attrib-twoqa | 1 | 19.6 | 19.4 (Airspeed_Tape) | 17.3 (Airspeed) | 69 | 0.97 | 83 | 22.2 (14.0 / 4.9 / 3.2) |
| pi5-attrib-twow | 1 | 17.5 | 17.4 (Airspeed_Tape) | 16.6 (Airspeed) | 76 | 0.96 | 87 | 20.1 (13.8 / 3.0 / 3.3) |
| pi5-six | 2 | 13.7 | 13.7 (Airspeed_Tape) | 13.7 (TurnCoordinator) | 94-96 | 0.98 | 88 | 19.3-19.5 (13.5 / 3.0 / 2.8) |
| pi5-twoq | 2 | 20.2-20.3 | 20.0-20.2 (Airspeed_Tape) | 17.5-17.6 (HSI) | 63-65 | 0.98 | 82-83 | 22.0 (13.3-13.8 / 5.1-5.7 / 3.1) |
| pi5-twoqa | 2 | 19.5-19.9 | 19.3-19.7 (Airspeed_Tape) | 17.6-17.9 (Airspeed) | 65-69 | 0.98 | 80-82 | 22.3-22.5 (13.4-14.0 / 5.5-5.9 / 3.0) |
| pi5-twow | 2 | 18.0 | 18.0 (Airspeed_Tape) | 17.3 (Airspeed) | 74 | 0.97 | 87 | 19.6-19.7 (13.6 / 2.9-3.0 / 3.1) |
| beelink-attrib-six | 1 | 21.4 | 21.1 (Airspeed_Tape) | 17.8 (Altimeter) | 65 | 0.97 | 86 | 14.5 (11.3 / 1.4 / 1.8) |
| beelink-attrib-twoq | 1 | 30.0 | 27.6 (Airspeed_Tape) | 17.4 (Airspeed) | 49 | 0.86 | 79 | 14.1 (10.7 / 1.4 / 1.9) |
| beelink-attrib-twoqa | 1 | 30.0 | 27.8 (Airspeed_Tape) | 16.9 (Airspeed) | 48 | 0.86 | 79 | 13.8 (10.4 / 1.4 / 1.9) |
| beelink-attrib-twow | 1 | 28.0 | 26.6 (Airspeed_Tape) | 19.6 (Airspeed) | 55 | 0.94 | 83 | 13.6 (10.4 / 1.4 / 1.8) |
| beelink-six | 2 | 21.8-22.0 | 21.5-21.7 (Airspeed_Tape) | 17.9-18.2 (Altimeter) | 64 | 0.97 | 85 | 14.2-14.4 (11.1-11.3 / 1.4 / 1.7) |
| beelink-twoq | 2 | 30.0-30.1 | 26.6-26.8 (Airspeed_Tape) | 18.0-18.2 (Airspeed) | 48-49 | 0.84-0.85 | 76 | 13.5-13.7 (10.4-10.5 / 1.4 / 1.8) |
| beelink-twoqa | 2 | 30.1 | 27.2-27.4 (Airspeed_Tape) | 16.7-18.4 (Airspeed) | 47-49 | 0.85-0.86 | 78 | 13.5-13.9 (10.3-10.6 / 1.4 / 1.8) |
| beelink-twow | 2 | 28.6-28.8 | 27.1-27.4 (Airspeed_Tape) | 19.0-19.2 (Airspeed) | 52-53 | 0.94 | 82 | 13.8 (10.5 / 1.5 / 1.8) |

## pi5-attrib-six: GUI-thread time by cost

Busy 968 ms/s, SVS 13.54 frames/s, so 71.5 ms of GUI-thread time per SVS frame. Keys sum to 968.5 ms/s; unexplained 0.0 ms/s. GUI CPU 883 ms/s, of it 23.8 ms/s outside any event. Idle 32 ms/s. FIX drains 15.8/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 139.0 (139.0) | 14.4% | 10.27 | 81.1 | 57.9 | 27.0 | 5.14 | ours |
| 2 | paint: AI | 94.2 (94.2) | 9.7% | 6.96 | 86.1 | 8.1 | 27.0 | 3.49 | ours |
| 3 | window flush outside paint and swap, window SECOND | 90.8 (90.8) | 9.4% | 6.71 | 83.2 | 7.7 | 13.5 | 6.71 | Qt |
| 4 | window flush outside paint and swap, window EFIS | 90.5 (90.5) | 9.3% | 6.68 | 84.1 | 6.4 | 27.0 | 3.36 | Qt |
| 5 | GL compose + swap, window EFIS | 79.0 (79.0) | 8.2% | 5.83 | 79.0 | -0.1 | 13.5 | 5.83 | Qt + driver |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 74.4 (74.4) | 7.7% | 5.50 | 70.3 | 4.1 | 27.1 | 2.75 | ours |
| 7 | paint: MovingMap | 57.8 (57.8) | 6.0% | 4.27 | 48.3 | 9.5 | 9.8 | 5.90 | ours |
| 8 | SVS GL draw (paint_frame) | 50.1 (50.1) | 5.2% | 3.70 | 47.2 | 2.9 | 13.5 | 3.70 | ours |
| 9 | paint: Airspeed | 38.1 (38.1) | 3.9% | 2.81 | 38.2 | -0.1 | 13.5 | 2.82 | ours |
| 10 | paint: Altimeter_Tape | 28.1 (28.1) | 2.9% | 2.08 | 26.2 | 2.0 | 13.5 | 2.08 | ours |
| 11 | paint: Altimeter | 25.4 (25.4) | 2.6% | 1.88 | 25.1 | 0.3 | 13.5 | 1.88 | ours |
| 12 | paint: Airspeed_Tape | 19.5 (19.5) | 2.0% | 1.44 | 18.1 | 1.4 | 13.5 | 1.44 | ours |
| 13 | paint: FlightPlan | 18.5 (18.5) | 1.9% | 1.37 | 18.1 | 0.5 | 5.6 | 3.33 | ours |
| 14 | queued calls (signals across threads) | 18.5 (18.5) | 1.9% | 1.36 | 17.9 | 0.5 | 672.1 | 0.03 | ours |
| 15 | paint: Alt_Trend_Tape | 18.4 (18.4) | 1.9% | 1.36 | 16.4 | 2.0 | 13.5 | 1.36 | ours |
| 16 | AI frame step (pose sample, SVS camera) | 18.3 (18.3) | 1.9% | 1.35 | 18.3 | 0.0 | 27.1 | 0.68 | ours |
| 17 | paint: VSI_Dial | 18.2 (18.2) | 1.9% | 1.34 | 18.2 | 0.0 | 13.5 | 1.35 | ours |
| 18 | paint: NumericalDisplay | 16.6 (16.6) | 1.7% | 1.23 | 14.7 | 1.9 | 27.1 | 0.61 | ours |
| 19 | timers | 15.3 (15.3) | 1.6% | 1.13 | 12.6 | 2.7 | 250.1 | 0.06 | ours |
| 20 | paint: TurnCoordinator | 15.1 (15.1) | 1.6% | 1.12 | 14.9 | 0.3 | 13.5 | 1.12 | ours |
| 21 | paint: NumericalScrollDisplay | 12.8 (12.8) | 1.3% | 0.95 | 12.6 | 0.3 | 27.1 | 0.47 | ours |
| 22 | paint: DescribedInstrument | 9.3 (9.3) | 1.0% | 0.69 | 9.0 | 0.2 | 13.5 | 0.69 | ours |
| 23 | paint: CASMarker | 7.2 (7.2) | 0.7% | 0.53 | 6.9 | 0.3 | 13.5 | 0.53 | ours |
| 24 | paint: AltSelBox | 6.6 (6.6) | 0.7% | 0.49 | 6.4 | 0.2 | 13.5 | 0.49 | ours |
| 25 | paint: HeadingDisplay | 3.5 (3.5) | 0.4% | 0.26 | 3.0 | 0.5 | 13.5 | 0.26 | ours |
| 26 | paint: Screen | 1.7 (1.7) | 0.2% | 0.12 | 1.4 | 0.2 | 32.6 | 0.05 | ours |
| 27 | probe's own timers | 0.8 (0.8) | 0.1% | 0.06 | 0.7 | 0.1 | 13.6 | 0.06 | probe |

### pi5-attrib-six: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 27.0 | 5.14 | 0.0 | 0% | 15.8 |
| AI | 27.0 | 3.49 | 0.0 | 0% | 15.8 |
| MovingMap | 9.8 | 5.90 | 0.0 | 0% | 15.8 |
| Airspeed | 13.5 | 2.82 | 0.0 | 0% | 15.8 |
| Altimeter_Tape | 13.5 | 2.08 | 0.0 | 0% | 15.8 |
| Altimeter | 13.5 | 1.88 | 0.0 | 0% | 15.8 |
| Airspeed_Tape | 13.5 | 1.44 | 0.0 | 0% | 15.8 |
| FlightPlan | 5.6 | 3.33 | 0.0 | 0% | 15.8 |
| Alt_Trend_Tape | 13.5 | 1.36 | 0.0 | 0% | 15.8 |
| VSI_Dial | 13.5 | 1.35 | 0.0 | 0% | 15.8 |
| NumericalDisplay | 27.1 | 0.61 | 0.0 | 0% | 15.8 |
| TurnCoordinator | 13.5 | 1.12 | 0.0 | 0% | 15.8 |
| NumericalScrollDisplay | 27.1 | 0.47 | 0.0 | 0% | 15.8 |
| DescribedInstrument | 13.5 | 0.69 | 0.0 | 0% | 15.8 |
| CASMarker | 13.5 | 0.53 | 0.0 | 0% | 15.8 |
| AltSelBox | 13.5 | 0.49 | 0.0 | 0% | 15.8 |
| HeadingDisplay | 13.5 | 0.26 | 0.0 | 0% | 15.8 |
| Screen | 32.6 | 0.05 | 0.0 | 0% | 15.8 |

## pi5-attrib-twoq: GUI-thread time by cost

Busy 968 ms/s, SVS 19.93 frames/s, so 48.6 ms of GUI-thread time per SVS frame. Keys sum to 968.0 ms/s; unexplained 0.0 ms/s. GUI CPU 848 ms/s, of it 26.4 ms/s outside any event. Idle 32 ms/s. FIX drains 19.4/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 172.1 (172.1) | 17.8% | 8.63 | 115.1 | 57.0 | 19.9 | 8.63 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 146.8 (146.8) | 15.2% | 7.37 | 136.2 | 10.6 | 38.0 | 3.87 | Qt |
| 3 | paint: HSI | 103.8 (103.8) | 10.7% | 5.21 | 65.4 | 38.5 | 19.8 | 5.24 | ours |
| 4 | SVS GL draw (paint_frame) | 80.6 (80.6) | 8.3% | 4.04 | 73.5 | 7.0 | 19.9 | 4.04 | ours |
| 5 | paint: AI | 75.8 (75.8) | 7.8% | 3.80 | 74.1 | 1.8 | 19.9 | 3.80 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 66.7 (66.7) | 6.9% | 3.35 | 64.3 | 2.4 | 37.3 | 1.79 | ours |
| 7 | paint: MovingMap | 64.3 (64.3) | 6.6% | 3.23 | 53.4 | 10.9 | 9.9 | 6.47 | ours |
| 8 | paint: Altimeter_Tape | 37.1 (37.1) | 3.8% | 1.86 | 34.0 | 3.0 | 19.8 | 1.87 | ours |
| 9 | paint: Airspeed_Tape | 30.7 (30.7) | 3.2% | 1.54 | 28.2 | 2.4 | 19.8 | 1.55 | ours |
| 10 | paint: Alt_Trend_Tape | 29.0 (29.0) | 3.0% | 1.45 | 25.9 | 3.1 | 19.8 | 1.46 | ours |
| 11 | paint: NumericalDisplay | 25.3 (25.3) | 2.6% | 1.27 | 22.1 | 3.2 | 39.7 | 0.64 | ours |
| 12 | queued calls (signals across threads) | 21.8 (21.8) | 2.3% | 1.10 | 21.3 | 0.5 | 715.2 | 0.03 | ours |
| 13 | paint: FlightPlan | 21.3 (21.3) | 2.2% | 1.07 | 20.6 | 0.7 | 5.5 | 3.86 | ours |
| 14 | paint: NumericalScrollDisplay | 19.2 (19.2) | 2.0% | 0.96 | 18.7 | 0.5 | 39.7 | 0.48 | ours |
| 15 | AI frame step (pose sample, SVS camera) | 17.3 (17.3) | 1.8% | 0.87 | 17.3 | 0.0 | 19.9 | 0.87 | ours |
| 16 | paint: DescribedInstrument | 14.5 (14.5) | 1.5% | 0.73 | 14.0 | 0.5 | 19.8 | 0.73 | ours |
| 17 | timers | 11.4 (11.4) | 1.2% | 0.57 | 10.6 | 0.8 | 320.9 | 0.04 | ours |
| 18 | Qt Quick view: read the controller, set changed properties, HSI | 10.5 (10.5) | 1.1% | 0.53 | 10.6 | -0.0 | 17.4 | 0.60 | ours |
| 19 | paint: AltSelBox | 10.0 (10.0) | 1.0% | 0.50 | 9.8 | 0.2 | 19.8 | 0.50 | ours |
| 20 | Qt Quick window: polish and sync (GUI thread waits on the render thread) | 4.3 (4.3) | 0.4% | 0.21 | 1.7 | 2.6 | 17.4 | 0.24 | Qt |
| 21 | Qt Quick view: read the controller, set changed properties, Airspeed | 1.4 (1.4) | 0.1% | 0.07 | 1.5 | -0.0 | 17.4 | 0.08 | ours |
| 22 | paint: Screen | 1.2 (1.2) | 0.1% | 0.06 | 0.9 | 0.3 | 25.3 | 0.05 | ours |
| 23 | other Qt events | 1.0 (1.0) | 0.1% | 0.05 | 1.0 | -0.0 | 44.2 | 0.02 | Qt |
| 24 | Qt Quick window: frame start, the drain point (the FIX drain is its own row) | 1.0 (1.0) | 0.1% | 0.05 | 0.9 | 0.1 | 17.4 | 0.06 | ours |
| 25 | probe's own timers | 0.8 (0.8) | 0.1% | 0.04 | 0.7 | 0.1 | 20.0 | 0.04 | probe |

### pi5-attrib-twoq: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 19.8 | 5.24 | 1.7 | 8% | 19.4 |
| AI | 19.9 | 3.80 | 1.8 | 9% | 19.4 |
| MovingMap | 9.9 | 6.47 | 0.0 | 0% | 19.4 |
| Altimeter_Tape | 19.8 | 1.87 | 1.7 | 8% | 19.4 |
| Airspeed_Tape | 19.8 | 1.55 | 1.7 | 8% | 19.4 |
| Alt_Trend_Tape | 19.8 | 1.46 | 1.7 | 8% | 19.4 |
| NumericalDisplay | 39.7 | 0.64 | 3.3 | 8% | 19.4 |
| FlightPlan | 5.5 | 3.86 | 0.0 | 0% | 19.4 |
| NumericalScrollDisplay | 39.7 | 0.48 | 3.3 | 8% | 19.4 |
| DescribedInstrument | 19.8 | 0.73 | 1.7 | 8% | 19.4 |
| AltSelBox | 19.8 | 0.50 | 1.7 | 8% | 19.4 |
| Screen | 25.3 | 0.05 | 1.7 | 7% | 19.4 |

## pi5-attrib-twoqa: GUI-thread time by cost

Busy 967 ms/s, SVS 19.64 frames/s, so 49.2 ms of GUI-thread time per SVS frame. Keys sum to 966.8 ms/s; unexplained 0.0 ms/s. GUI CPU 828 ms/s, of it 27.4 ms/s outside any event. Idle 33 ms/s. FIX drains 19.8/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 181.2 (181.2) | 18.7% | 9.22 | 111.8 | 69.4 | 19.6 | 9.23 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 137.1 (137.1) | 14.2% | 6.98 | 127.3 | 9.8 | 36.8 | 3.73 | Qt |
| 3 | paint: HSI | 100.4 (100.4) | 10.4% | 5.11 | 63.1 | 37.3 | 19.4 | 5.18 | ours |
| 4 | SVS GL draw (paint_frame) | 76.7 (76.7) | 7.9% | 3.91 | 70.3 | 6.4 | 19.6 | 3.91 | ours |
| 5 | paint: AI | 73.0 (73.0) | 7.5% | 3.72 | 71.7 | 1.3 | 19.6 | 3.72 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 66.7 (66.7) | 6.9% | 3.40 | 64.7 | 2.0 | 37.5 | 1.78 | ours |
| 7 | paint: MovingMap | 64.8 (64.8) | 6.7% | 3.30 | 54.2 | 10.5 | 9.9 | 6.54 | ours |
| 8 | paint: Altimeter_Tape | 35.3 (35.3) | 3.7% | 1.80 | 32.6 | 2.8 | 19.4 | 1.82 | ours |
| 9 | paint: Airspeed_Tape | 29.2 (29.2) | 3.0% | 1.49 | 27.1 | 2.0 | 19.4 | 1.51 | ours |
| 10 | paint: Alt_Trend_Tape | 29.1 (29.1) | 3.0% | 1.48 | 26.1 | 3.0 | 19.4 | 1.50 | ours |
| 11 | paint: NumericalDisplay | 23.9 (23.9) | 2.5% | 1.22 | 21.1 | 2.8 | 38.8 | 0.62 | ours |
| 12 | queued calls (signals across threads) | 21.4 (21.4) | 2.2% | 1.09 | 21.3 | 0.2 | 717.3 | 0.03 | ours |
| 13 | paint: FlightPlan | 21.2 (21.2) | 2.2% | 1.08 | 20.5 | 0.6 | 5.6 | 3.81 | ours |
| 14 | Qt Quick window: polish and sync (GUI thread waits on the render thread) | 19.0 (19.0) | 2.0% | 0.97 | 2.5 | 16.5 | 24.4 | 0.78 | Qt |
| 15 | paint: NumericalScrollDisplay | 18.3 (18.3) | 1.9% | 0.93 | 18.0 | 0.3 | 38.8 | 0.47 | ours |
| 16 | AI frame step (pose sample, SVS camera) | 17.7 (17.7) | 1.8% | 0.90 | 17.7 | 0.0 | 19.6 | 0.90 | ours |
| 17 | paint: DescribedInstrument | 14.5 (14.5) | 1.5% | 0.74 | 13.9 | 0.6 | 19.4 | 0.75 | ours |
| 18 | timers | 11.4 (11.4) | 1.2% | 0.58 | 10.7 | 0.7 | 328.7 | 0.03 | ours |
| 19 | Qt Quick view: read the controller, set changed properties, HSI | 10.7 (10.7) | 1.1% | 0.55 | 10.8 | -0.1 | 17.8 | 0.60 | ours |
| 20 | paint: AltSelBox | 9.6 (9.6) | 1.0% | 0.49 | 9.4 | 0.2 | 19.4 | 0.49 | ours |
| 21 | Qt Quick view: read the controller, set changed properties, Airspeed | 1.5 (1.5) | 0.2% | 0.07 | 1.5 | -0.0 | 17.8 | 0.08 | ours |
| 22 | Qt Quick window: frame start, the drain point (the FIX drain is its own row) | 1.4 (1.4) | 0.1% | 0.07 | 1.3 | 0.1 | 24.4 | 0.06 | ours |
| 23 | paint: Screen | 1.1 (1.1) | 0.1% | 0.06 | 0.8 | 0.3 | 24.9 | 0.05 | ours |
| 24 | other Qt events | 0.9 (0.9) | 0.1% | 0.05 | 1.0 | -0.1 | 44.7 | 0.02 | Qt |
| 25 | probe's own timers | 0.8 (0.8) | 0.1% | 0.04 | 0.8 | 0.0 | 19.7 | 0.04 | probe |

### pi5-attrib-twoqa: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 19.4 | 5.18 | 1.4 | 7% | 19.8 |
| AI | 19.6 | 3.72 | 1.7 | 8% | 19.8 |
| MovingMap | 9.9 | 6.54 | 0.0 | 0% | 19.8 |
| Altimeter_Tape | 19.4 | 1.82 | 1.4 | 7% | 19.8 |
| Airspeed_Tape | 19.4 | 1.51 | 1.4 | 7% | 19.8 |
| Alt_Trend_Tape | 19.4 | 1.50 | 1.4 | 7% | 19.8 |
| NumericalDisplay | 38.8 | 0.62 | 2.8 | 7% | 19.8 |
| FlightPlan | 5.6 | 3.81 | 0.0 | 0% | 19.8 |
| NumericalScrollDisplay | 38.8 | 0.47 | 2.8 | 7% | 19.8 |
| DescribedInstrument | 19.4 | 0.75 | 1.4 | 7% | 19.8 |
| AltSelBox | 19.4 | 0.49 | 1.4 | 7% | 19.8 |
| Screen | 24.9 | 0.05 | 1.4 | 6% | 19.8 |

## pi5-attrib-twow: GUI-thread time by cost

Busy 962 ms/s, SVS 17.46 frames/s, so 55.1 ms of GUI-thread time per SVS frame. Keys sum to 962.3 ms/s; unexplained 0.0 ms/s. GUI CPU 870 ms/s, of it 27.7 ms/s outside any event. Idle 38 ms/s. FIX drains 17.0/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 174.1 (174.1) | 18.1% | 9.97 | 104.3 | 69.7 | 34.0 | 5.11 | ours |
| 2 | window flush outside paint and swap, window EFIS | 129.9 (129.9) | 13.5% | 7.44 | 121.3 | 8.6 | 34.3 | 3.79 | Qt |
| 3 | GL compose + swap, window EFIS | 101.6 (101.6) | 10.6% | 5.82 | 101.6 | 0.0 | 17.5 | 5.82 | Qt + driver |
| 4 | paint: AI | 70.4 (70.4) | 7.3% | 4.03 | 63.9 | 6.5 | 17.5 | 4.03 | ours |
| 5 | SVS GL draw (paint_frame) | 67.1 (67.1) | 7.0% | 3.84 | 62.5 | 4.6 | 17.5 | 3.84 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 65.0 (65.0) | 6.8% | 3.72 | 61.9 | 3.1 | 17.5 | 3.72 | ours |
| 7 | paint: MovingMap | 61.2 (61.2) | 6.4% | 3.51 | 51.4 | 9.9 | 9.8 | 6.22 | ours |
| 8 | paint: Airspeed | 42.5 (42.5) | 4.4% | 2.44 | 42.7 | -0.1 | 16.6 | 2.57 | ours |
| 9 | paint: Altimeter_Tape | 36.9 (36.9) | 3.8% | 2.11 | 34.3 | 2.6 | 17.4 | 2.11 | ours |
| 10 | paint: Airspeed_Tape | 26.4 (26.4) | 2.7% | 1.51 | 24.4 | 2.0 | 17.4 | 1.51 | ours |
| 11 | window flush outside paint and swap, window SECOND | 24.8 (24.8) | 2.6% | 1.42 | 22.7 | 2.1 | 16.6 | 1.50 | Qt |
| 12 | paint: Alt_Trend_Tape | 24.3 (24.3) | 2.5% | 1.39 | 21.8 | 2.5 | 17.4 | 1.39 | ours |
| 13 | paint: NumericalDisplay | 22.1 (22.1) | 2.3% | 1.27 | 19.6 | 2.5 | 34.9 | 0.63 | ours |
| 14 | queued calls (signals across threads) | 21.3 (21.3) | 2.2% | 1.22 | 19.9 | 1.4 | 676.0 | 0.03 | ours |
| 15 | paint: FlightPlan | 20.4 (20.4) | 2.1% | 1.17 | 19.9 | 0.5 | 5.7 | 3.56 | ours |
| 16 | paint: NumericalScrollDisplay | 17.2 (17.2) | 1.8% | 0.98 | 16.8 | 0.4 | 34.9 | 0.49 | ours |
| 17 | timers | 16.8 (16.8) | 1.7% | 0.96 | 14.2 | 2.5 | 294.0 | 0.06 | ours |
| 18 | AI frame step (pose sample, SVS camera) | 16.6 (16.6) | 1.7% | 0.95 | 16.4 | 0.2 | 17.5 | 0.95 | ours |
| 19 | paint: DescribedInstrument | 11.9 (11.9) | 1.2% | 0.68 | 11.6 | 0.3 | 17.4 | 0.68 | ours |
| 20 | paint: AltSelBox | 8.9 (8.9) | 0.9% | 0.51 | 8.7 | 0.2 | 17.4 | 0.51 | ours |
| 21 | paint: Screen | 1.5 (1.5) | 0.2% | 0.09 | 1.3 | 0.2 | 39.8 | 0.04 | ours |
| 22 | probe's own timers | 1.0 (1.0) | 0.1% | 0.06 | 0.8 | 0.2 | 17.6 | 0.06 | probe |

### pi5-attrib-twow: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 34.0 | 5.11 | 0.5 | 1% | 17.0 |
| AI | 17.5 | 4.03 | 0.5 | 3% | 17.0 |
| MovingMap | 9.8 | 6.22 | 0.0 | 0% | 17.0 |
| Airspeed | 16.6 | 2.57 | 0.0 | 0% | 17.0 |
| Altimeter_Tape | 17.4 | 2.11 | 0.5 | 3% | 17.0 |
| Airspeed_Tape | 17.4 | 1.51 | 0.5 | 3% | 17.0 |
| Alt_Trend_Tape | 17.4 | 1.39 | 0.5 | 3% | 17.0 |
| NumericalDisplay | 34.9 | 0.63 | 1.0 | 3% | 17.0 |
| FlightPlan | 5.7 | 3.56 | 0.0 | 0% | 17.0 |
| NumericalScrollDisplay | 34.9 | 0.49 | 1.0 | 3% | 17.0 |
| DescribedInstrument | 17.4 | 0.68 | 0.5 | 3% | 17.0 |
| AltSelBox | 17.4 | 0.51 | 0.5 | 3% | 17.0 |
| Screen | 39.8 | 0.04 | 0.5 | 1% | 17.0 |

## beelink-attrib-six: GUI-thread time by cost

Busy 967 ms/s, SVS 21.42 frames/s, so 45.1 ms of GUI-thread time per SVS frame. Keys sum to 966.8 ms/s; unexplained 0.0 ms/s. GUI CPU 857 ms/s, of it 21.6 ms/s outside any event. Idle 33 ms/s. FIX drains 21.9/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 141.9 (141.9) | 14.7% | 6.62 | 86.2 | 55.6 | 40.3 | 3.52 | ours |
| 2 | paint: MovingMap | 120.9 (120.9) | 12.5% | 5.64 | 96.9 | 24.0 | 10.0 | 12.10 | ours |
| 3 | paint: AI | 99.5 (99.5) | 10.3% | 4.65 | 89.4 | 10.2 | 40.2 | 2.47 | ours |
| 4 | window flush outside paint and swap, window EFIS | 83.3 (83.3) | 8.6% | 3.89 | 74.8 | 8.4 | 39.5 | 2.11 | Qt |
| 5 | SVS GL draw (paint_frame) | 72.6 (72.6) | 7.5% | 3.39 | 67.3 | 5.2 | 21.4 | 3.39 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 61.6 (61.6) | 6.4% | 2.87 | 59.6 | 2.0 | 42.8 | 1.44 | ours |
| 7 | GL compose + swap, window EFIS | 56.2 (56.2) | 5.8% | 2.62 | 54.9 | 1.2 | 21.4 | 2.62 | Qt + driver |
| 8 | paint: Airspeed | 43.5 (43.5) | 4.5% | 2.03 | 43.6 | -0.0 | 19.1 | 2.28 | ours |
| 9 | window flush outside paint and swap, window SECOND | 42.7 (42.7) | 4.4% | 1.99 | 32.5 | 10.2 | 20.2 | 2.12 | Qt |
| 10 | paint: Altimeter | 25.3 (25.3) | 2.6% | 1.18 | 25.2 | 0.1 | 17.8 | 1.43 | ours |
| 11 | paint: Altimeter_Tape | 22.7 (22.7) | 2.4% | 1.06 | 20.9 | 1.9 | 21.1 | 1.08 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 22.5 (22.5) | 2.3% | 1.05 | 22.2 | 0.3 | 42.8 | 0.53 | ours |
| 13 | paint: FlightPlan | 20.3 (20.3) | 2.1% | 0.95 | 19.6 | 0.6 | 6.8 | 2.99 | ours |
| 14 | queued calls (signals across threads) | 20.0 (20.0) | 2.1% | 0.93 | 18.2 | 1.8 | 674.3 | 0.03 | ours |
| 15 | paint: Airspeed_Tape | 19.3 (19.3) | 2.0% | 0.90 | 17.6 | 1.7 | 21.1 | 0.91 | ours |
| 16 | paint: Alt_Trend_Tape | 19.0 (19.0) | 2.0% | 0.89 | 17.4 | 1.6 | 21.1 | 0.90 | ours |
| 17 | paint: NumericalDisplay | 16.9 (16.9) | 1.7% | 0.79 | 14.1 | 2.8 | 42.3 | 0.40 | ours |
| 18 | timers | 16.6 (16.6) | 1.7% | 0.77 | 14.2 | 2.4 | 333.9 | 0.05 | ours |
| 19 | paint: NumericalScrollDisplay | 12.1 (12.1) | 1.2% | 0.56 | 11.7 | 0.3 | 42.3 | 0.29 | ours |
| 20 | paint: VSI_Dial | 10.4 (10.4) | 1.1% | 0.49 | 10.4 | 0.0 | 17.8 | 0.58 | ours |
| 21 | paint: DescribedInstrument | 9.8 (9.8) | 1.0% | 0.46 | 9.7 | 0.1 | 21.1 | 0.46 | ours |
| 22 | paint: TurnCoordinator | 8.6 (8.6) | 0.9% | 0.40 | 8.5 | 0.0 | 17.8 | 0.48 | ours |
| 23 | paint: CASMarker | 8.2 (8.2) | 0.8% | 0.38 | 8.2 | -0.0 | 19.1 | 0.43 | ours |
| 24 | paint: AltSelBox | 7.1 (7.1) | 0.7% | 0.33 | 6.8 | 0.3 | 21.1 | 0.34 | ours |
| 25 | paint: HeadingDisplay | 3.2 (3.2) | 0.3% | 0.15 | 3.0 | 0.2 | 17.8 | 0.18 | ours |
| 26 | paint: Screen | 1.4 (1.4) | 0.1% | 0.07 | 1.5 | -0.1 | 48.1 | 0.03 | ours |
| 27 | probe's own timers | 1.0 (1.0) | 0.1% | 0.05 | 0.9 | 0.1 | 21.8 | 0.05 | probe |

### beelink-attrib-six: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 40.3 | 3.52 | 1.5 | 4% | 21.9 |
| MovingMap | 10.0 | 12.10 | 0.0 | 0% | 21.9 |
| AI | 40.2 | 2.47 | 1.9 | 5% | 21.9 |
| Airspeed | 19.1 | 2.28 | 0.6 | 3% | 21.9 |
| Altimeter | 17.8 | 1.43 | 0.0 | 0% | 21.9 |
| Altimeter_Tape | 21.1 | 1.08 | 1.5 | 7% | 21.9 |
| FlightPlan | 6.8 | 2.99 | 0.0 | 0% | 21.9 |
| Airspeed_Tape | 21.1 | 0.91 | 1.5 | 7% | 21.9 |
| Alt_Trend_Tape | 21.1 | 0.90 | 1.5 | 7% | 21.9 |
| NumericalDisplay | 42.3 | 0.40 | 3.0 | 7% | 21.9 |
| NumericalScrollDisplay | 42.3 | 0.29 | 3.0 | 7% | 21.9 |
| VSI_Dial | 17.8 | 0.58 | 0.0 | 0% | 21.9 |
| DescribedInstrument | 21.1 | 0.46 | 1.5 | 7% | 21.9 |
| TurnCoordinator | 17.8 | 0.48 | 0.0 | 0% | 21.9 |
| CASMarker | 19.1 | 0.43 | 0.6 | 3% | 21.9 |
| AltSelBox | 21.1 | 0.34 | 1.5 | 7% | 21.9 |
| HeadingDisplay | 17.8 | 0.18 | 0.0 | 0% | 21.9 |
| Screen | 48.1 | 0.03 | 2.2 | 5% | 21.9 |

## beelink-attrib-twoq: GUI-thread time by cost

Busy 862 ms/s, SVS 30.02 frames/s, so 28.7 ms of GUI-thread time per SVS frame. Keys sum to 862.4 ms/s; unexplained 0.0 ms/s. GUI CPU 790 ms/s, of it 26.6 ms/s outside any event. Idle 138 ms/s. FIX drains 21.8/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: MovingMap | 124.2 (124.2) | 14.4% | 4.14 | 99.0 | 25.2 | 10.0 | 12.43 | ours |
| 2 | window flush outside paint and swap, window EFIS | 115.6 (115.6) | 13.4% | 3.85 | 104.1 | 11.5 | 51.9 | 2.23 | Qt |
| 3 | SVS GL draw (paint_frame) | 103.2 (103.2) | 12.0% | 3.44 | 96.6 | 6.6 | 30.0 | 3.44 | ours |
| 4 | paint: HSI | 88.4 (88.4) | 10.2% | 2.94 | 57.3 | 31.1 | 27.6 | 3.21 | ours |
| 5 | GL compose + swap, window EFIS | 74.7 (74.7) | 8.7% | 2.49 | 72.3 | 2.4 | 30.0 | 2.49 | Qt + driver |
| 6 | paint: AI | 59.5 (59.5) | 6.9% | 1.98 | 59.2 | 0.3 | 30.0 | 1.98 | ours |
| 7 | FIX value updates (FIXCOAL1 drain, slots run inside) | 58.7 (58.7) | 6.8% | 1.96 | 57.2 | 1.5 | 49.0 | 1.20 | ours |
| 8 | paint: Altimeter_Tape | 30.4 (30.4) | 3.5% | 1.01 | 27.4 | 3.0 | 27.6 | 1.10 | ours |
| 9 | paint: Airspeed_Tape | 26.1 (26.1) | 3.0% | 0.87 | 23.2 | 2.9 | 27.6 | 0.95 | ours |
| 10 | paint: Alt_Trend_Tape | 25.4 (25.4) | 2.9% | 0.85 | 23.2 | 2.3 | 27.6 | 0.92 | ours |
| 11 | paint: NumericalDisplay | 23.6 (23.6) | 2.7% | 0.79 | 18.6 | 5.0 | 55.1 | 0.43 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.9 (21.9) | 2.5% | 0.73 | 21.7 | 0.1 | 30.0 | 0.73 | ours |
| 13 | queued calls (signals across threads) | 19.9 (19.9) | 2.3% | 0.66 | 18.3 | 1.6 | 674.7 | 0.03 | ours |
| 14 | paint: FlightPlan | 18.4 (18.4) | 2.1% | 0.61 | 17.5 | 0.9 | 5.8 | 3.16 | ours |
| 15 | paint: NumericalScrollDisplay | 15.9 (15.9) | 1.8% | 0.53 | 15.4 | 0.5 | 55.1 | 0.29 | ours |
| 16 | timers | 15.4 (15.4) | 1.8% | 0.51 | 14.7 | 0.7 | 458.1 | 0.03 | ours |
| 17 | paint: DescribedInstrument | 12.9 (12.9) | 1.5% | 0.43 | 12.7 | 0.2 | 27.6 | 0.47 | ours |
| 18 | paint: AltSelBox | 9.8 (9.8) | 1.1% | 0.33 | 9.0 | 0.8 | 27.6 | 0.36 | ours |
| 19 | Qt Quick view: read the controller, set changed properties, HSI | 8.4 (8.4) | 1.0% | 0.28 | 8.4 | -0.0 | 19.0 | 0.44 | ours |
| 20 | Qt Quick window: polish and sync (GUI thread waits on the render thread) | 4.2 (4.2) | 0.5% | 0.14 | 1.9 | 2.4 | 19.0 | 0.22 | Qt |
| 21 | probe's own timers | 1.4 (1.4) | 0.2% | 0.05 | 1.3 | 0.1 | 39.4 | 0.03 | probe |
| 22 | other Qt events | 1.3 (1.3) | 0.2% | 0.04 | 1.2 | 0.1 | 45.7 | 0.03 | Qt |
| 23 | paint: Screen | 1.1 (1.1) | 0.1% | 0.04 | 1.1 | -0.0 | 33.4 | 0.03 | ours |
| 24 | Qt Quick view: read the controller, set changed properties, Airspeed | 1.0 (1.0) | 0.1% | 0.03 | 1.0 | -0.0 | 19.0 | 0.05 | ours |
| 25 | Qt Quick window: frame start, the drain point (the FIX drain is its own row) | 1.0 (1.0) | 0.1% | 0.03 | 0.9 | 0.1 | 19.0 | 0.05 | ours |

### beelink-attrib-twoq: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 10.0 | 12.43 | 0.0 | 0% | 21.8 |
| HSI | 27.6 | 3.21 | 6.8 | 25% | 21.8 |
| AI | 30.0 | 1.98 | 8.9 | 30% | 21.8 |
| Altimeter_Tape | 27.6 | 1.10 | 6.8 | 25% | 21.8 |
| Airspeed_Tape | 27.6 | 0.95 | 6.8 | 25% | 21.8 |
| Alt_Trend_Tape | 27.6 | 0.92 | 6.8 | 25% | 21.8 |
| NumericalDisplay | 55.1 | 0.43 | 13.5 | 25% | 21.8 |
| FlightPlan | 5.8 | 3.16 | 0.0 | 0% | 21.8 |
| NumericalScrollDisplay | 55.1 | 0.29 | 13.5 | 25% | 21.8 |
| DescribedInstrument | 27.6 | 0.47 | 6.8 | 25% | 21.8 |
| AltSelBox | 27.6 | 0.36 | 6.8 | 25% | 21.8 |
| Screen | 33.4 | 0.03 | 6.8 | 20% | 21.8 |

## beelink-attrib-twoqa: GUI-thread time by cost

Busy 864 ms/s, SVS 29.99 frames/s, so 28.8 ms of GUI-thread time per SVS frame. Keys sum to 864.4 ms/s; unexplained 0.0 ms/s. GUI CPU 793 ms/s, of it 27.3 ms/s outside any event. Idle 136 ms/s. FIX drains 22.7/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: MovingMap | 120.4 (120.4) | 13.9% | 4.01 | 96.3 | 24.1 | 10.0 | 12.05 | ours |
| 2 | window flush outside paint and swap, window EFIS | 117.7 (117.7) | 13.6% | 3.92 | 107.6 | 10.1 | 52.8 | 2.23 | Qt |
| 3 | SVS GL draw (paint_frame) | 102.9 (102.9) | 11.9% | 3.43 | 94.7 | 8.1 | 30.0 | 3.43 | ours |
| 4 | paint: HSI | 87.4 (87.4) | 10.1% | 2.91 | 57.0 | 30.4 | 27.8 | 3.15 | ours |
| 5 | GL compose + swap, window EFIS | 75.2 (75.2) | 8.7% | 2.51 | 73.4 | 1.8 | 30.0 | 2.51 | Qt + driver |
| 6 | paint: AI | 59.5 (59.5) | 6.9% | 1.98 | 59.1 | 0.4 | 30.0 | 1.98 | ours |
| 7 | FIX value updates (FIXCOAL1 drain, slots run inside) | 58.4 (58.4) | 6.8% | 1.95 | 56.7 | 1.7 | 51.4 | 1.14 | ours |
| 8 | paint: Altimeter_Tape | 30.7 (30.7) | 3.5% | 1.02 | 27.7 | 3.0 | 27.8 | 1.11 | ours |
| 9 | paint: Airspeed_Tape | 26.2 (26.2) | 3.0% | 0.87 | 23.4 | 2.8 | 27.8 | 0.94 | ours |
| 10 | paint: Alt_Trend_Tape | 25.6 (25.6) | 3.0% | 0.85 | 23.1 | 2.5 | 27.8 | 0.92 | ours |
| 11 | paint: NumericalDisplay | 23.5 (23.5) | 2.7% | 0.78 | 18.6 | 4.9 | 55.5 | 0.42 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 22.0 (22.0) | 2.5% | 0.73 | 21.9 | 0.1 | 30.0 | 0.73 | ours |
| 13 | queued calls (signals across threads) | 21.4 (21.4) | 2.5% | 0.71 | 18.9 | 2.5 | 690.1 | 0.03 | ours |
| 14 | paint: FlightPlan | 17.9 (17.9) | 2.1% | 0.60 | 17.6 | 0.4 | 6.0 | 3.01 | ours |
| 15 | paint: NumericalScrollDisplay | 16.1 (16.1) | 1.9% | 0.54 | 15.5 | 0.6 | 55.5 | 0.29 | ours |
| 16 | timers | 16.0 (16.0) | 1.8% | 0.53 | 15.0 | 1.0 | 464.6 | 0.03 | ours |
| 17 | paint: DescribedInstrument | 12.9 (12.9) | 1.5% | 0.43 | 12.8 | 0.1 | 27.8 | 0.46 | ours |
| 18 | paint: AltSelBox | 9.6 (9.6) | 1.1% | 0.32 | 9.0 | 0.6 | 27.8 | 0.35 | ours |
| 19 | Qt Quick view: read the controller, set changed properties, HSI | 9.2 (9.2) | 1.1% | 0.31 | 9.2 | -0.0 | 21.4 | 0.43 | ours |
| 20 | Qt Quick window: polish and sync (GUI thread waits on the render thread) | 6.0 (6.0) | 0.7% | 0.20 | 2.8 | 3.2 | 29.7 | 0.20 | Qt |
| 21 | other Qt events | 1.4 (1.4) | 0.2% | 0.05 | 1.3 | 0.1 | 48.1 | 0.03 | Qt |
| 22 | probe's own timers | 1.3 (1.3) | 0.1% | 0.04 | 1.3 | -0.0 | 38.7 | 0.03 | probe |
| 23 | Qt Quick window: frame start, the drain point (the FIX drain is its own row) | 1.1 (1.1) | 0.1% | 0.04 | 1.1 | 0.1 | 29.7 | 0.04 | ours |
| 24 | Qt Quick view: read the controller, set changed properties, Airspeed | 1.1 (1.1) | 0.1% | 0.04 | 1.1 | -0.0 | 21.4 | 0.05 | ours |
| 25 | paint: Screen | 1.0 (1.0) | 0.1% | 0.03 | 1.1 | -0.1 | 33.7 | 0.03 | ours |

### beelink-attrib-twoqa: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 10.0 | 12.05 | 0.0 | 0% | 22.7 |
| HSI | 27.8 | 3.15 | 7.0 | 25% | 22.7 |
| AI | 30.0 | 1.98 | 9.0 | 30% | 22.7 |
| Altimeter_Tape | 27.8 | 1.11 | 7.0 | 25% | 22.7 |
| Airspeed_Tape | 27.8 | 0.94 | 7.0 | 25% | 22.7 |
| Alt_Trend_Tape | 27.8 | 0.92 | 7.0 | 25% | 22.7 |
| NumericalDisplay | 55.5 | 0.42 | 13.9 | 25% | 22.7 |
| FlightPlan | 6.0 | 3.01 | 0.0 | 0% | 22.7 |
| NumericalScrollDisplay | 55.5 | 0.29 | 13.9 | 25% | 22.7 |
| DescribedInstrument | 27.8 | 0.46 | 7.0 | 25% | 22.7 |
| AltSelBox | 27.8 | 0.35 | 7.0 | 25% | 22.7 |
| Screen | 33.7 | 0.03 | 7.0 | 21% | 22.7 |

## beelink-attrib-twow: GUI-thread time by cost

Busy 937 ms/s, SVS 27.97 frames/s, so 33.5 ms of GUI-thread time per SVS frame. Keys sum to 936.8 ms/s; unexplained 0.0 ms/s. GUI CPU 833 ms/s, of it 23.0 ms/s outside any event. Idle 63 ms/s. FIX drains 21.4/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 159.9 (159.9) | 17.1% | 5.72 | 98.4 | 61.5 | 47.1 | 3.39 | ours |
| 2 | paint: MovingMap | 119.0 (119.0) | 12.7% | 4.26 | 95.8 | 23.3 | 9.9 | 11.96 | ours |
| 3 | window flush outside paint and swap, window EFIS | 106.1 (106.1) | 11.3% | 3.79 | 95.7 | 10.5 | 50.0 | 2.12 | Qt |
| 4 | SVS GL draw (paint_frame) | 89.2 (89.2) | 9.5% | 3.19 | 83.9 | 5.3 | 28.0 | 3.19 | ours |
| 5 | GL compose + swap, window EFIS | 71.5 (71.5) | 7.6% | 2.56 | 68.9 | 2.6 | 28.0 | 2.56 | Qt + driver |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 59.4 (59.4) | 6.3% | 2.12 | 58.0 | 1.4 | 28.0 | 2.12 | ours |
| 7 | paint: AI | 55.6 (55.6) | 5.9% | 1.99 | 55.2 | 0.4 | 28.0 | 1.99 | ours |
| 8 | paint: Airspeed | 43.8 (43.8) | 4.7% | 1.57 | 43.8 | -0.1 | 19.6 | 2.23 | ours |
| 9 | paint: Altimeter_Tape | 28.9 (28.9) | 3.1% | 1.03 | 26.3 | 2.6 | 26.6 | 1.08 | ours |
| 10 | paint: Airspeed_Tape | 24.3 (24.3) | 2.6% | 0.87 | 22.0 | 2.3 | 26.6 | 0.91 | ours |
| 11 | paint: Alt_Trend_Tape | 23.9 (23.9) | 2.6% | 0.86 | 21.9 | 2.0 | 26.6 | 0.90 | ours |
| 12 | paint: NumericalDisplay | 22.3 (22.3) | 2.4% | 0.80 | 17.9 | 4.5 | 53.3 | 0.42 | ours |
| 13 | AI frame step (pose sample, SVS camera) | 20.4 (20.4) | 2.2% | 0.73 | 20.1 | 0.2 | 28.0 | 0.73 | ours |
| 14 | queued calls (signals across threads) | 20.1 (20.1) | 2.1% | 0.72 | 17.8 | 2.3 | 635.2 | 0.03 | ours |
| 15 | paint: FlightPlan | 19.6 (19.6) | 2.1% | 0.70 | 18.8 | 0.8 | 6.4 | 3.07 | ours |
| 16 | window flush outside paint and swap, window SECOND | 17.1 (17.1) | 1.8% | 0.61 | 12.9 | 4.1 | 20.5 | 0.83 | Qt |
| 17 | timers | 15.8 (15.8) | 1.7% | 0.57 | 14.2 | 1.6 | 392.4 | 0.04 | ours |
| 18 | paint: NumericalScrollDisplay | 15.8 (15.8) | 1.7% | 0.56 | 14.7 | 1.1 | 53.3 | 0.30 | ours |
| 19 | paint: DescribedInstrument | 12.2 (12.2) | 1.3% | 0.44 | 12.1 | 0.2 | 26.6 | 0.46 | ours |
| 20 | paint: AltSelBox | 9.1 (9.1) | 1.0% | 0.32 | 8.6 | 0.5 | 26.6 | 0.34 | ours |
| 21 | paint: Screen | 1.3 (1.3) | 0.1% | 0.05 | 1.4 | -0.1 | 53.5 | 0.02 | ours |
| 22 | probe's own timers | 1.1 (1.1) | 0.1% | 0.04 | 1.1 | 0.0 | 29.9 | 0.04 | probe |

### beelink-attrib-twow: widgets and views

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 47.1 | 3.39 | 5.4 | 11% | 21.4 |
| MovingMap | 9.9 | 11.96 | 0.0 | 0% | 21.4 |
| AI | 28.0 | 1.99 | 6.6 | 24% | 21.4 |
| Airspeed | 19.6 | 2.23 | 0.0 | 0% | 21.4 |
| Altimeter_Tape | 26.6 | 1.08 | 5.4 | 20% | 21.4 |
| Airspeed_Tape | 26.6 | 0.91 | 5.4 | 20% | 21.4 |
| Alt_Trend_Tape | 26.6 | 0.90 | 5.4 | 20% | 21.4 |
| NumericalDisplay | 53.3 | 0.42 | 10.8 | 20% | 21.4 |
| FlightPlan | 6.4 | 3.07 | 0.0 | 0% | 21.4 |
| NumericalScrollDisplay | 53.3 | 0.30 | 10.8 | 20% | 21.4 |
| DescribedInstrument | 26.6 | 0.46 | 5.4 | 20% | 21.4 |
| AltSelBox | 26.6 | 0.34 | 5.4 | 20% | 21.4 |
| Screen | 53.5 | 0.02 | 5.4 | 10% | 21.4 |

## The Qt Quick window's own counts

Fresh: frames that carried a changed property. Wakes: frame requests posted by the first FIX change after a frame.
Started: frames whose start ran the drain (the view pass). Swaps: every frame the render thread presented.

| Run | Started /s | Swaps /s | Fresh frames /s | Wakes /s |
|---|---|---|---|---|
| pi5-attrib-twoq | 17.41 | 17.41 | 17.30 | 17.41 |
| pi5-attrib-twoqa | 24.37 | 24.37 | 15.79 | 17.82 |
| pi5-twoq-r1 | 17.74 | 17.74 | 17.60 | 17.74 |
| pi5-twoq-r2 | 17.57 | 17.57 | 17.51 | 17.56 |
| pi5-twoqa-r1 | 24.09 | 24.09 | 16.14 | 17.86 |
| pi5-twoqa-r2 | 23.53 | 23.53 | 16.79 | 18.27 |
| beelink-attrib-twoq | 18.97 | 18.97 | 17.51 | 18.97 |
| beelink-attrib-twoqa | 29.71 | 29.71 | 17.25 | 21.39 |
| beelink-twoq-r1 | 20.48 | 20.49 | 18.45 | 20.48 |
| beelink-twoq-r2 | 20.04 | 20.03 | 18.14 | 20.04 |
| beelink-twoqa-r1 | 31.07 | 31.08 | 17.13 | 21.84 |
| beelink-twoqa-r2 | 32.14 | 32.15 | 18.69 | 22.47 |
