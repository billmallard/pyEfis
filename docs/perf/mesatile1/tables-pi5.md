# FRAME1 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`.

## Frame rates

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| pi5-1win-ctl | 2 | 21.2-21.7 | 20.8-21.4 (Airspeed_Tape) | - | 59-64 | 0.98 | 82-83 | 21.6-22.0 (13.2-14.0 / 5.0-5.5 / 2.9) |
| pi5-1win-stock | 2 | 21.2-21.6 | 21.0-21.4 (Airspeed_Tape) | - | 60-63 | 0.98 | 82-84 | 21.6-21.8 (13.3-13.9 / 4.9-5.4 / 2.9) |
| pi5-1win-tile | 2 | 21.3-21.4 | 21.1-21.2 (Airspeed_Tape) | - | 60-64 | 0.98 | 82-83 | 21.8 (13.5-13.9 / 5.0-5.4 / 3.0) |
| pi5-grab-1win-stock | 1 | 20.2 | 20.0 (Airspeed_Tape) | - | 73 | 0.98 | 83 | 22.7 (15.0 / 4.8 / 3.0) |
| pi5-grab-1win-tile | 1 | 20.2 | 20.1 (Airspeed_Tape) | - | 70 | 0.98 | 85 | 22.6 (15.2 / 4.4 / 3.0) |
| pi5-perf-1win-ctl | 1 | 18.6 | 18.5 (Airspeed_Tape) | - | 81 | 0.98 | 85 | 24.2 (16.2 / 4.6 / 3.4) |
| pi5-perf-1win-stock | 1 | 20.8 | 20.6 (Airspeed_Tape) | - | 65 | 0.98 | 84 | 22.0 (14.2 / 4.8 / 3.0) |
| pi5-perf-1win-tile | 1 | 18.1 | 17.9 (Airspeed_Tape) | - | 88 | 0.98 | 85 | 25.0 (17.2 / 4.3 / 3.5) |
| pi5-six-ctl | 2 | 13.5 | 13.5 (Airspeed_Tape) | 13.5 (TurnCoordinator) | 96-97 | 0.98 | 88 | 19.6-19.7 (13.8-14.0 / 2.8-3.1 / 2.8) |
| pi5-six-stock | 2 | 13.5 | 13.5 (Airspeed_Tape) | 13.5 (TurnCoordinator) | 96 | 0.98 | 88 | 19.6-19.7 (13.9-14.0 / 2.9 / 2.8) |
| pi5-six-tile | 2 | 13.6 | 13.6 (Airspeed_Tape) | 13.6 (TurnCoordinator) | 93-94 | 0.98 | 88 | 19.4 (13.7-13.9 / 2.8 / 2.7-2.8) |
| pi5-attrib-1win-ctl | 2 | 20.9-21.2 | 20.8-21.1 (Airspeed_Tape) | - | 64-67 | 0.97-0.98 | 85 | 21.7-21.8 (13.9-14.3 / 4.4-4.6 / 3.1) |
| pi5-attrib-1win-stock | 2 | 21.1-21.3 | 20.9-21.1 (Airspeed_Tape) | - | 61-65 | 0.98 | 84 | 21.5-21.7 (13.6-14.0 / 4.6-4.8 / 3.1) |
| pi5-attrib-1win-tile | 2 | 20.8-21.1 | 20.7-21.0 (Airspeed_Tape) | - | 65-66 | 0.97-0.98 | 84 | 21.5-21.9 (13.9 / 4.5-4.8 / 3.1) |
| pi5-attrib-six-ctl | 2 | 12.9-13.4 | 12.9-13.4 (Airspeed_Tape) | 12.9-13.4 (AI) | 96-102 | 0.97 | 88 | 19.6-20.5 (13.8-14.4 / 2.9-3.1 / 2.9) |
| pi5-attrib-six-stock | 2 | 13.1-13.3 | 13.1-13.3 (Airspeed_Tape) | 13.1-13.3 (TurnCoordinator) | 97-99 | 0.97 | 88 | 19.8-20.0 (13.9-14.2 / 2.9 / 2.9) |
| pi5-attrib-six-tile | 2 | 13.2 | 13.2 (Airspeed_Tape) | 13.1 (TurnCoordinator) | 98 | 0.97 | 88 | 20.0 (14.2-14.4 / 2.7-2.9 / 2.9) |

## pi5-attrib-1win-ctl: GUI-thread time by cost

Busy 975 ms/s, SVS 21.09 frames/s, so 46.2 ms of GUI-thread time per SVS frame. Keys sum to 974.8 ms/s; unexplained 0.0 ms/s. GUI CPU 852 ms/s, of it 20.6 ms/s outside any event. Idle 25 ms/s. FIX drains 18.7/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 178.6 (173.5-183.7) | 18.3% | 8.47 | 119.8 | 58.7 | 21.1 | 8.47 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 145.5 (144.1-146.8) | 14.9% | 6.90 | 135.5 | 10.0 | 39.6 | 3.67 | Qt |
| 3 | paint: HSI | 108.5 (107.6-109.4) | 11.1% | 5.14 | 68.6 | 39.9 | 21.0 | 5.18 | ours |
| 4 | SVS GL draw (paint_frame) | 85.7 (84.2-87.1) | 8.8% | 4.06 | 79.2 | 6.5 | 21.1 | 4.06 | ours |
| 5 | paint: AI | 80.4 (79.9-80.9) | 8.2% | 3.81 | 79.4 | 1.0 | 21.1 | 3.81 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 65.9 (65.4-66.5) | 6.8% | 3.13 | 64.1 | 1.9 | 21.1 | 3.13 | ours |
| 7 | paint: MovingMap | 65.8 (64.3-67.2) | 6.7% | 3.12 | 55.0 | 10.7 | 9.9 | 6.65 | ours |
| 8 | paint: Altimeter_Tape | 39.3 (39.3) | 4.0% | 1.86 | 36.1 | 3.2 | 21.0 | 1.88 | ours |
| 9 | paint: Airspeed_Tape | 32.2 (32.1-32.2) | 3.3% | 1.52 | 29.9 | 2.3 | 21.0 | 1.53 | ours |
| 10 | paint: Alt_Trend_Tape | 31.0 (31.0) | 3.2% | 1.47 | 27.8 | 3.2 | 21.0 | 1.48 | ours |
| 11 | paint: NumericalDisplay | 26.4 (26.2-26.5) | 2.7% | 1.25 | 23.3 | 3.1 | 41.9 | 0.63 | ours |
| 12 | paint: FlightPlan | 21.2 (20.8-21.6) | 2.2% | 1.01 | 20.8 | 0.5 | 5.6 | 3.78 | ours |
| 13 | paint: NumericalScrollDisplay | 20.2 (20.1-20.2) | 2.1% | 0.96 | 19.8 | 0.4 | 41.9 | 0.48 | ours |
| 14 | AI frame step (pose sample, SVS camera) | 18.2 (18.1-18.3) | 1.9% | 0.86 | 18.1 | 0.1 | 21.1 | 0.86 | ours |
| 15 | queued calls (signals across threads) | 16.6 (15.9-17.2) | 1.7% | 0.78 | 16.1 | 0.4 | 585.2 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 15.5 (15.4-15.6) | 1.6% | 0.73 | 15.2 | 0.3 | 21.0 | 0.74 | ours |
| 17 | timers | 11.5 (11.5) | 1.2% | 0.55 | 10.8 | 0.7 | 315.4 | 0.04 | ours |
| 18 | paint: AltSelBox | 10.3 (10.3) | 1.1% | 0.49 | 10.1 | 0.2 | 21.0 | 0.49 | ours |
| 19 | paint: Screen | 1.0 (1.0) | 0.1% | 0.05 | 0.8 | 0.2 | 26.6 | 0.04 | ours |
| 20 | probe's own timers | 0.8 (0.8) | 0.1% | 0.04 | 0.8 | 0.0 | 21.2 | 0.04 | probe |

### pi5-attrib-1win-ctl: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 21.0 | 5.18 | 2.2 | 11% | 18.7 |
| AI | 21.1 | 3.81 | 2.4 | 11% | 18.7 |
| MovingMap | 9.9 | 6.65 | 0.0 | 0% | 18.7 |
| Altimeter_Tape | 21.0 | 1.88 | 2.2 | 11% | 18.7 |
| Airspeed_Tape | 21.0 | 1.53 | 2.2 | 11% | 18.7 |
| Alt_Trend_Tape | 21.0 | 1.48 | 2.2 | 11% | 18.7 |
| NumericalDisplay | 41.9 | 0.63 | 4.5 | 11% | 18.7 |
| FlightPlan | 5.6 | 3.78 | 0.0 | 0% | 18.7 |
| NumericalScrollDisplay | 41.9 | 0.48 | 4.5 | 11% | 18.7 |
| DescribedInstrument | 21.0 | 0.74 | 2.2 | 11% | 18.7 |
| AltSelBox | 21.0 | 0.49 | 2.2 | 11% | 18.7 |
| Screen | 26.6 | 0.04 | 2.3 | 8% | 18.7 |

## pi5-attrib-1win-stock: GUI-thread time by cost

Busy 976 ms/s, SVS 21.21 frames/s, so 46.0 ms of GUI-thread time per SVS frame. Keys sum to 975.8 ms/s; unexplained 0.0 ms/s. GUI CPU 845 ms/s, of it 20.1 ms/s outside any event. Idle 24 ms/s. FIX drains 19.0/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 187.1 (180.2-194.0) | 19.2% | 8.82 | 119.9 | 67.1 | 21.2 | 8.82 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 145.4 (144.8-146.1) | 14.9% | 6.86 | 135.2 | 10.2 | 40.0 | 3.64 | Qt |
| 3 | paint: HSI | 106.5 (105.9-107.0) | 10.9% | 5.02 | 66.2 | 40.2 | 21.0 | 5.07 | ours |
| 4 | SVS GL draw (paint_frame) | 84.2 (83.4-85.1) | 8.6% | 3.97 | 78.3 | 5.9 | 21.2 | 3.97 | ours |
| 5 | paint: AI | 80.0 (79.6-80.4) | 8.2% | 3.77 | 79.3 | 0.7 | 21.2 | 3.77 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 65.6 (64.3-66.8) | 6.7% | 3.09 | 64.1 | 1.5 | 21.2 | 3.09 | ours |
| 7 | paint: MovingMap | 64.1 (63.1-65.1) | 6.6% | 3.02 | 53.1 | 11.0 | 9.9 | 6.47 | ours |
| 8 | paint: Altimeter_Tape | 38.7 (38.4-39.0) | 4.0% | 1.82 | 35.6 | 3.1 | 21.0 | 1.84 | ours |
| 9 | paint: Airspeed_Tape | 32.0 (31.8-32.1) | 3.3% | 1.51 | 29.6 | 2.4 | 21.0 | 1.52 | ours |
| 10 | paint: Alt_Trend_Tape | 31.4 (31.1-31.6) | 3.2% | 1.48 | 27.9 | 3.4 | 21.0 | 1.49 | ours |
| 11 | paint: NumericalDisplay | 26.6 (26.3-27.0) | 2.7% | 1.26 | 23.5 | 3.1 | 42.0 | 0.63 | ours |
| 12 | paint: FlightPlan | 20.5 (20.2-20.8) | 2.1% | 0.97 | 20.1 | 0.4 | 5.6 | 3.67 | ours |
| 13 | paint: NumericalScrollDisplay | 20.4 (20.1-20.6) | 2.1% | 0.96 | 20.0 | 0.4 | 42.0 | 0.48 | ours |
| 14 | AI frame step (pose sample, SVS camera) | 18.2 (17.9-18.5) | 1.9% | 0.86 | 18.1 | 0.1 | 21.2 | 0.86 | ours |
| 15 | queued calls (signals across threads) | 15.9 (15.5-16.3) | 1.6% | 0.75 | 15.7 | 0.2 | 574.5 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 15.5 (15.5) | 1.6% | 0.73 | 15.2 | 0.3 | 21.0 | 0.74 | ours |
| 17 | timers | 11.4 (11.1-11.7) | 1.2% | 0.54 | 10.7 | 0.7 | 317.2 | 0.04 | ours |
| 18 | paint: AltSelBox | 10.3 (10.1-10.4) | 1.1% | 0.49 | 10.1 | 0.2 | 21.0 | 0.49 | ours |
| 19 | paint: Screen | 1.0 (0.9) | 0.1% | 0.05 | 0.8 | 0.2 | 26.6 | 0.04 | ours |
| 20 | probe's own timers | 0.8 (0.8-0.9) | 0.1% | 0.04 | 0.8 | 0.1 | 21.3 | 0.04 | probe |

### pi5-attrib-1win-stock: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 21.0 | 5.07 | 2.0 | 10% | 19.0 |
| AI | 21.2 | 3.77 | 2.2 | 10% | 19.0 |
| MovingMap | 9.9 | 6.47 | 0.0 | 0% | 19.0 |
| Altimeter_Tape | 21.0 | 1.84 | 2.0 | 10% | 19.0 |
| Airspeed_Tape | 21.0 | 1.52 | 2.0 | 10% | 19.0 |
| Alt_Trend_Tape | 21.0 | 1.49 | 2.0 | 10% | 19.0 |
| NumericalDisplay | 42.0 | 0.63 | 4.0 | 10% | 19.0 |
| FlightPlan | 5.6 | 3.67 | 0.0 | 0% | 19.0 |
| NumericalScrollDisplay | 42.0 | 0.48 | 4.0 | 10% | 19.0 |
| DescribedInstrument | 21.0 | 0.74 | 2.0 | 10% | 19.0 |
| AltSelBox | 21.0 | 0.49 | 2.0 | 10% | 19.0 |
| Screen | 26.6 | 0.04 | 2.0 | 8% | 19.0 |

## pi5-attrib-1win-tile: GUI-thread time by cost

Busy 975 ms/s, SVS 20.98 frames/s, so 46.5 ms of GUI-thread time per SVS frame. Keys sum to 975.3 ms/s; unexplained 0.0 ms/s. GUI CPU 844 ms/s, of it 20.1 ms/s outside any event. Idle 25 ms/s. FIX drains 19.0/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 185.1 (180.1-190.1) | 19.0% | 8.82 | 119.8 | 65.3 | 21.0 | 8.82 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 145.1 (144.4-145.8) | 14.9% | 6.92 | 134.8 | 10.3 | 39.8 | 3.65 | Qt |
| 3 | paint: HSI | 107.2 (107.0-107.4) | 11.0% | 5.11 | 66.9 | 40.3 | 20.8 | 5.15 | ours |
| 4 | SVS GL draw (paint_frame) | 84.2 (83.2-85.2) | 8.6% | 4.01 | 78.2 | 6.0 | 21.0 | 4.01 | ours |
| 5 | paint: AI | 79.7 (79.3-80.2) | 8.2% | 3.80 | 78.1 | 1.6 | 21.0 | 3.80 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 65.6 (64.4-66.7) | 6.7% | 3.13 | 63.8 | 1.7 | 21.0 | 3.13 | ours |
| 7 | paint: MovingMap | 65.2 (65.1-65.4) | 6.7% | 3.11 | 54.2 | 11.0 | 9.9 | 6.62 | ours |
| 8 | paint: Altimeter_Tape | 38.6 (38.5-38.7) | 4.0% | 1.84 | 35.5 | 3.1 | 20.8 | 1.85 | ours |
| 9 | paint: Airspeed_Tape | 31.7 (31.7) | 3.3% | 1.51 | 29.5 | 2.2 | 20.8 | 1.52 | ours |
| 10 | paint: Alt_Trend_Tape | 31.3 (31.1-31.4) | 3.2% | 1.49 | 27.8 | 3.4 | 20.8 | 1.50 | ours |
| 11 | paint: NumericalDisplay | 26.2 (26.1-26.4) | 2.7% | 1.25 | 23.2 | 3.1 | 41.6 | 0.63 | ours |
| 12 | paint: FlightPlan | 21.4 (21.0-21.7) | 2.2% | 1.02 | 20.9 | 0.5 | 5.6 | 3.79 | ours |
| 13 | paint: NumericalScrollDisplay | 20.1 (20.1) | 2.1% | 0.96 | 19.7 | 0.4 | 41.6 | 0.48 | ours |
| 14 | AI frame step (pose sample, SVS camera) | 18.2 (18.1-18.3) | 1.9% | 0.87 | 18.1 | 0.1 | 21.0 | 0.87 | ours |
| 15 | queued calls (signals across threads) | 16.3 (16.0-16.5) | 1.7% | 0.78 | 15.9 | 0.3 | 578.4 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 15.6 (15.5) | 1.6% | 0.74 | 15.2 | 0.4 | 20.8 | 0.75 | ours |
| 17 | timers | 11.7 (11.7) | 1.2% | 0.56 | 10.8 | 0.8 | 315.0 | 0.04 | ours |
| 18 | paint: AltSelBox | 10.2 (10.0-10.3) | 1.0% | 0.48 | 9.9 | 0.2 | 20.8 | 0.49 | ours |
| 19 | paint: Screen | 1.1 (1.0-1.1) | 0.1% | 0.05 | 0.9 | 0.2 | 26.5 | 0.04 | ours |
| 20 | probe's own timers | 0.8 (0.7) | 0.1% | 0.04 | 0.8 | 0.0 | 21.1 | 0.04 | probe |

### pi5-attrib-1win-tile: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 20.8 | 5.15 | 1.8 | 9% | 19.0 |
| AI | 21.0 | 3.80 | 2.0 | 10% | 19.0 |
| MovingMap | 9.9 | 6.62 | 0.0 | 0% | 19.0 |
| Altimeter_Tape | 20.8 | 1.85 | 1.8 | 9% | 19.0 |
| Airspeed_Tape | 20.8 | 1.52 | 1.8 | 9% | 19.0 |
| Alt_Trend_Tape | 20.8 | 1.50 | 1.8 | 9% | 19.0 |
| NumericalDisplay | 41.6 | 0.63 | 3.7 | 9% | 19.0 |
| FlightPlan | 5.6 | 3.79 | 0.0 | 0% | 19.0 |
| NumericalScrollDisplay | 41.6 | 0.48 | 3.7 | 9% | 19.0 |
| DescribedInstrument | 20.8 | 0.75 | 1.8 | 9% | 19.0 |
| AltSelBox | 20.8 | 0.49 | 1.8 | 9% | 19.0 |
| Screen | 26.5 | 0.04 | 1.9 | 7% | 19.0 |

## pi5-attrib-six-ctl: GUI-thread time by cost

Busy 968 ms/s, SVS 13.17 frames/s, so 73.5 ms of GUI-thread time per SVS frame. Keys sum to 968.0 ms/s; unexplained 0.0 ms/s. GUI CPU 883 ms/s, of it 24.4 ms/s outside any event. Idle 32 ms/s. FIX drains 15.2/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 137.9 (134.9-140.9) | 14.2% | 10.47 | 80.9 | 57.0 | 26.3 | 5.24 | ours |
| 2 | paint: AI | 93.6 (92.7-94.5) | 9.7% | 7.11 | 86.3 | 7.3 | 26.3 | 3.56 | ours |
| 3 | window flush outside paint and swap, window EFIS | 89.1 (88.1-90.1) | 9.2% | 6.76 | 82.2 | 6.9 | 26.3 | 3.39 | Qt |
| 4 | window flush outside paint and swap, window SECOND | 88.3 (88.0-88.7) | 9.1% | 6.71 | 80.4 | 7.9 | 13.2 | 6.72 | Qt |
| 5 | GL compose + swap, window EFIS | 79.3 (77.4-81.2) | 8.2% | 6.02 | 79.3 | 0.0 | 13.2 | 6.02 | Qt + driver |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 73.1 (70.9-75.4) | 7.6% | 5.55 | 69.7 | 3.5 | 26.3 | 2.78 | ours |
| 7 | paint: MovingMap | 60.8 (60.0-61.7) | 6.3% | 4.62 | 50.8 | 10.1 | 9.7 | 6.26 | ours |
| 8 | SVS GL draw (paint_frame) | 52.2 (48.8-55.5) | 5.4% | 3.96 | 48.9 | 3.2 | 13.2 | 3.96 | ours |
| 9 | paint: Airspeed | 37.8 (37.1-38.6) | 3.9% | 2.87 | 37.9 | -0.1 | 13.2 | 2.88 | ours |
| 10 | paint: Altimeter_Tape | 27.7 (27.1-28.3) | 2.9% | 2.10 | 25.7 | 2.0 | 13.2 | 2.11 | ours |
| 11 | paint: Altimeter | 25.8 (25.2-26.3) | 2.7% | 1.96 | 25.5 | 0.2 | 13.2 | 1.96 | ours |
| 12 | paint: FlightPlan | 19.9 (19.9) | 2.1% | 1.51 | 19.4 | 0.5 | 5.6 | 3.54 | ours |
| 13 | paint: Airspeed_Tape | 19.4 (19.3-19.5) | 2.0% | 1.47 | 17.9 | 1.5 | 13.2 | 1.48 | ours |
| 14 | queued calls (signals across threads) | 18.8 (17.0-20.6) | 1.9% | 1.43 | 18.1 | 0.6 | 653.4 | 0.03 | ours |
| 15 | paint: Alt_Trend_Tape | 18.5 (18.2-18.8) | 1.9% | 1.40 | 16.4 | 2.1 | 13.2 | 1.40 | ours |
| 16 | AI frame step (pose sample, SVS camera) | 18.4 (18.2-18.6) | 1.9% | 1.40 | 18.3 | 0.1 | 26.3 | 0.70 | ours |
| 17 | paint: VSI_Dial | 18.1 (17.6-18.5) | 1.9% | 1.37 | 18.0 | 0.0 | 13.1 | 1.37 | ours |
| 18 | paint: NumericalDisplay | 17.0 (17.0) | 1.8% | 1.29 | 14.8 | 2.1 | 26.3 | 0.64 | ours |
| 19 | timers | 15.2 (15.0-15.4) | 1.6% | 1.15 | 12.8 | 2.4 | 246.3 | 0.06 | ours |
| 20 | paint: TurnCoordinator | 14.9 (14.8-15.0) | 1.5% | 1.13 | 14.7 | 0.2 | 13.1 | 1.14 | ours |
| 21 | paint: NumericalScrollDisplay | 13.2 (13.1-13.2) | 1.4% | 1.00 | 12.9 | 0.3 | 26.3 | 0.50 | ours |
| 22 | paint: DescribedInstrument | 9.2 (9.1-9.2) | 0.9% | 0.70 | 9.0 | 0.2 | 13.2 | 0.70 | ours |
| 23 | paint: CASMarker | 6.8 (6.8) | 0.7% | 0.52 | 6.7 | 0.2 | 13.2 | 0.52 | ours |
| 24 | paint: AltSelBox | 6.5 (6.5-6.6) | 0.7% | 0.49 | 6.4 | 0.1 | 13.2 | 0.49 | ours |
| 25 | paint: HeadingDisplay | 3.4 (3.4) | 0.4% | 0.26 | 3.0 | 0.4 | 13.1 | 0.26 | ours |
| 26 | paint: Screen | 1.7 (1.6) | 0.2% | 0.13 | 1.4 | 0.3 | 31.9 | 0.05 | ours |
| 27 | probe's own timers | 0.9 (0.8) | 0.1% | 0.07 | 0.8 | 0.1 | 13.2 | 0.07 | probe |

### pi5-attrib-six-ctl: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 26.3 | 5.24 | 0.0 | 0% | 15.2 |
| AI | 26.3 | 3.56 | 0.0 | 0% | 15.2 |
| MovingMap | 9.7 | 6.26 | 0.0 | 0% | 15.2 |
| Airspeed | 13.2 | 2.88 | 0.0 | 0% | 15.2 |
| Altimeter_Tape | 13.2 | 2.11 | 0.0 | 0% | 15.2 |
| Altimeter | 13.2 | 1.96 | 0.0 | 0% | 15.2 |
| FlightPlan | 5.6 | 3.54 | 0.0 | 0% | 15.2 |
| Airspeed_Tape | 13.2 | 1.48 | 0.0 | 0% | 15.2 |
| Alt_Trend_Tape | 13.2 | 1.40 | 0.0 | 0% | 15.2 |
| VSI_Dial | 13.1 | 1.37 | 0.0 | 0% | 15.2 |
| NumericalDisplay | 26.3 | 0.64 | 0.0 | 0% | 15.2 |
| TurnCoordinator | 13.1 | 1.14 | 0.0 | 0% | 15.2 |
| NumericalScrollDisplay | 26.3 | 0.50 | 0.0 | 0% | 15.2 |
| DescribedInstrument | 13.2 | 0.70 | 0.0 | 0% | 15.2 |
| CASMarker | 13.2 | 0.52 | 0.0 | 0% | 15.2 |
| AltSelBox | 13.2 | 0.49 | 0.0 | 0% | 15.2 |
| HeadingDisplay | 13.1 | 0.26 | 0.0 | 0% | 15.2 |
| Screen | 31.9 | 0.05 | 0.0 | 0% | 15.2 |

## pi5-attrib-six-stock: GUI-thread time by cost

Busy 968 ms/s, SVS 13.21 frames/s, so 73.3 ms of GUI-thread time per SVS frame. Keys sum to 968.2 ms/s; unexplained 0.0 ms/s. GUI CPU 884 ms/s, of it 24.1 ms/s outside any event. Idle 32 ms/s. FIX drains 15.1/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 138.9 (137.8-139.9) | 14.3% | 10.51 | 81.3 | 57.5 | 26.4 | 5.26 | ours |
| 2 | paint: AI | 94.3 (93.8-94.8) | 9.7% | 7.14 | 86.8 | 7.5 | 26.4 | 3.57 | ours |
| 3 | window flush outside paint and swap, window SECOND | 89.6 (89.4-89.8) | 9.3% | 6.78 | 81.8 | 7.7 | 13.2 | 6.78 | Qt |
| 4 | window flush outside paint and swap, window EFIS | 89.0 (88.1-90.0) | 9.2% | 6.74 | 82.6 | 6.5 | 26.4 | 3.38 | Qt |
| 5 | GL compose + swap, window EFIS | 77.6 (76.5-78.7) | 8.0% | 5.87 | 77.6 | -0.0 | 13.2 | 5.87 | Qt + driver |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 71.9 (70.1-73.6) | 7.4% | 5.44 | 68.6 | 3.2 | 26.4 | 2.72 | ours |
| 7 | paint: MovingMap | 61.3 (60.1-62.5) | 6.3% | 4.64 | 51.1 | 10.2 | 9.8 | 6.28 | ours |
| 8 | SVS GL draw (paint_frame) | 51.7 (48.8-54.7) | 5.3% | 3.92 | 48.9 | 2.8 | 13.2 | 3.92 | ours |
| 9 | paint: Airspeed | 38.2 (38.2) | 3.9% | 2.89 | 38.3 | -0.1 | 13.2 | 2.89 | ours |
| 10 | paint: Altimeter_Tape | 27.5 (27.1-28.0) | 2.8% | 2.08 | 25.6 | 2.0 | 13.2 | 2.08 | ours |
| 11 | paint: Altimeter | 25.9 (25.5-26.4) | 2.7% | 1.96 | 25.7 | 0.2 | 13.2 | 1.96 | ours |
| 12 | paint: FlightPlan | 19.4 (19.2-19.6) | 2.0% | 1.47 | 18.9 | 0.6 | 5.6 | 3.49 | ours |
| 13 | paint: Airspeed_Tape | 19.3 (19.2-19.4) | 2.0% | 1.46 | 17.9 | 1.4 | 13.2 | 1.46 | ours |
| 14 | queued calls (signals across threads) | 19.2 (17.5-20.9) | 2.0% | 1.45 | 18.1 | 1.1 | 653.5 | 0.03 | ours |
| 15 | paint: Alt_Trend_Tape | 18.6 (18.6-18.7) | 1.9% | 1.41 | 16.5 | 2.1 | 13.2 | 1.41 | ours |
| 16 | AI frame step (pose sample, SVS camera) | 18.4 (18.2-18.6) | 1.9% | 1.39 | 18.4 | 0.0 | 26.4 | 0.69 | ours |
| 17 | paint: VSI_Dial | 18.1 (17.9-18.3) | 1.9% | 1.37 | 18.1 | -0.0 | 13.2 | 1.37 | ours |
| 18 | paint: NumericalDisplay | 16.8 (16.7-17.0) | 1.7% | 1.27 | 14.9 | 2.0 | 26.4 | 0.64 | ours |
| 19 | timers | 15.3 (15.0-15.6) | 1.6% | 1.16 | 12.8 | 2.5 | 247.3 | 0.06 | ours |
| 20 | paint: TurnCoordinator | 15.0 (15.0) | 1.6% | 1.14 | 14.8 | 0.2 | 13.2 | 1.14 | ours |
| 21 | paint: NumericalScrollDisplay | 13.1 (13.0-13.2) | 1.4% | 0.99 | 12.8 | 0.3 | 26.4 | 0.50 | ours |
| 22 | paint: DescribedInstrument | 9.1 (9.1) | 0.9% | 0.69 | 9.0 | 0.1 | 13.2 | 0.69 | ours |
| 23 | paint: CASMarker | 6.8 (6.7-6.9) | 0.7% | 0.52 | 6.6 | 0.2 | 13.2 | 0.52 | ours |
| 24 | paint: AltSelBox | 6.6 (6.5-6.7) | 0.7% | 0.50 | 6.5 | 0.1 | 13.2 | 0.50 | ours |
| 25 | paint: HeadingDisplay | 3.3 (3.3-3.4) | 0.3% | 0.25 | 3.0 | 0.3 | 13.2 | 0.25 | ours |
| 26 | paint: Screen | 1.6 (1.6) | 0.2% | 0.12 | 1.4 | 0.2 | 32.0 | 0.05 | ours |
| 27 | probe's own timers | 0.9 (0.9) | 0.1% | 0.07 | 0.8 | 0.1 | 13.3 | 0.07 | probe |

### pi5-attrib-six-stock: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 26.4 | 5.26 | 0.0 | 0% | 15.1 |
| AI | 26.4 | 3.57 | 0.0 | 0% | 15.1 |
| MovingMap | 9.8 | 6.28 | 0.0 | 0% | 15.1 |
| Airspeed | 13.2 | 2.89 | 0.0 | 0% | 15.1 |
| Altimeter_Tape | 13.2 | 2.08 | 0.0 | 0% | 15.1 |
| Altimeter | 13.2 | 1.96 | 0.0 | 0% | 15.1 |
| FlightPlan | 5.6 | 3.49 | 0.0 | 0% | 15.1 |
| Airspeed_Tape | 13.2 | 1.46 | 0.0 | 0% | 15.1 |
| Alt_Trend_Tape | 13.2 | 1.41 | 0.0 | 0% | 15.1 |
| VSI_Dial | 13.2 | 1.37 | 0.0 | 0% | 15.1 |
| NumericalDisplay | 26.4 | 0.64 | 0.0 | 0% | 15.1 |
| TurnCoordinator | 13.2 | 1.14 | 0.0 | 0% | 15.1 |
| NumericalScrollDisplay | 26.4 | 0.50 | 0.0 | 0% | 15.1 |
| DescribedInstrument | 13.2 | 0.69 | 0.0 | 0% | 15.1 |
| CASMarker | 13.2 | 0.52 | 0.0 | 0% | 15.1 |
| AltSelBox | 13.2 | 0.50 | 0.0 | 0% | 15.1 |
| HeadingDisplay | 13.2 | 0.25 | 0.0 | 0% | 15.1 |
| Screen | 32.0 | 0.05 | 0.0 | 0% | 15.1 |

## pi5-attrib-six-tile: GUI-thread time by cost

Busy 969 ms/s, SVS 13.18 frames/s, so 73.5 ms of GUI-thread time per SVS frame. Keys sum to 968.8 ms/s; unexplained 0.0 ms/s. GUI CPU 883 ms/s, of it 23.8 ms/s outside any event. Idle 31 ms/s. FIX drains 14.9/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 141.5 (140.4-142.5) | 14.6% | 10.73 | 83.9 | 57.6 | 26.3 | 5.37 | ours |
| 2 | paint: AI | 94.6 (93.8-95.5) | 9.8% | 7.18 | 87.2 | 7.4 | 26.3 | 3.59 | ours |
| 3 | window flush outside paint and swap, window EFIS | 89.1 (88.8-89.5) | 9.2% | 6.76 | 82.3 | 6.8 | 26.3 | 3.39 | Qt |
| 4 | window flush outside paint and swap, window SECOND | 87.2 (85.6-88.9) | 9.0% | 6.62 | 79.4 | 7.8 | 13.2 | 6.62 | Qt |
| 5 | GL compose + swap, window EFIS | 73.9 (72.0-75.8) | 7.6% | 5.61 | 73.8 | 0.1 | 13.2 | 5.61 | Qt + driver |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 72.8 (72.8-72.9) | 7.5% | 5.53 | 69.5 | 3.4 | 26.4 | 2.76 | ours |
| 7 | paint: MovingMap | 63.0 (61.2-64.8) | 6.5% | 4.78 | 52.6 | 10.4 | 9.7 | 6.46 | ours |
| 8 | SVS GL draw (paint_frame) | 51.2 (48.9-53.4) | 5.3% | 3.88 | 48.3 | 2.9 | 13.2 | 3.88 | ours |
| 9 | paint: Airspeed | 38.1 (37.7-38.5) | 3.9% | 2.89 | 38.2 | -0.1 | 13.2 | 2.89 | ours |
| 10 | paint: Altimeter_Tape | 28.0 (27.4-28.5) | 2.9% | 2.12 | 26.0 | 2.0 | 13.2 | 2.12 | ours |
| 11 | paint: Altimeter | 26.3 (26.0-26.6) | 2.7% | 2.00 | 26.0 | 0.3 | 13.2 | 2.00 | ours |
| 12 | paint: FlightPlan | 20.0 (20.0) | 2.1% | 1.52 | 19.5 | 0.6 | 5.5 | 3.62 | ours |
| 13 | paint: Airspeed_Tape | 19.4 (19.4) | 2.0% | 1.47 | 18.0 | 1.4 | 13.2 | 1.47 | ours |
| 14 | queued calls (signals across threads) | 18.7 (17.1-20.3) | 1.9% | 1.42 | 18.0 | 0.8 | 647.9 | 0.03 | ours |
| 15 | paint: Alt_Trend_Tape | 18.7 (18.4-19.0) | 1.9% | 1.42 | 16.6 | 2.1 | 13.2 | 1.42 | ours |
| 16 | AI frame step (pose sample, SVS camera) | 18.4 (18.3-18.6) | 1.9% | 1.40 | 18.4 | 0.0 | 26.4 | 0.70 | ours |
| 17 | paint: VSI_Dial | 18.1 (17.9-18.4) | 1.9% | 1.38 | 18.1 | 0.0 | 13.2 | 1.38 | ours |
| 18 | paint: NumericalDisplay | 17.1 (17.0-17.3) | 1.8% | 1.30 | 15.0 | 2.1 | 26.4 | 0.65 | ours |
| 19 | timers | 15.4 (15.3-15.5) | 1.6% | 1.17 | 13.0 | 2.4 | 246.7 | 0.06 | ours |
| 20 | paint: TurnCoordinator | 14.8 (14.7-14.9) | 1.5% | 1.12 | 14.5 | 0.3 | 13.2 | 1.13 | ours |
| 21 | paint: NumericalScrollDisplay | 13.2 (13.1-13.3) | 1.4% | 1.00 | 13.0 | 0.2 | 26.4 | 0.50 | ours |
| 22 | paint: DescribedInstrument | 9.2 (9.2) | 1.0% | 0.70 | 9.0 | 0.2 | 13.2 | 0.70 | ours |
| 23 | paint: CASMarker | 6.9 (6.8-7.0) | 0.7% | 0.52 | 6.7 | 0.2 | 13.2 | 0.52 | ours |
| 24 | paint: AltSelBox | 6.6 (6.6) | 0.7% | 0.50 | 6.5 | 0.1 | 13.2 | 0.50 | ours |
| 25 | paint: HeadingDisplay | 3.4 (3.4) | 0.3% | 0.26 | 3.0 | 0.4 | 13.2 | 0.26 | ours |
| 26 | paint: Screen | 1.6 (1.5-1.6) | 0.2% | 0.12 | 1.3 | 0.3 | 31.9 | 0.05 | ours |
| 27 | probe's own timers | 0.9 (0.9) | 0.1% | 0.07 | 0.8 | 0.1 | 13.3 | 0.07 | probe |

### pi5-attrib-six-tile: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 26.3 | 5.37 | 0.0 | 0% | 14.9 |
| AI | 26.3 | 3.59 | 0.0 | 0% | 14.9 |
| MovingMap | 9.7 | 6.46 | 0.0 | 0% | 14.9 |
| Airspeed | 13.2 | 2.89 | 0.0 | 0% | 14.9 |
| Altimeter_Tape | 13.2 | 2.12 | 0.0 | 0% | 14.9 |
| Altimeter | 13.2 | 2.00 | 0.0 | 0% | 14.9 |
| FlightPlan | 5.5 | 3.62 | 0.0 | 0% | 14.9 |
| Airspeed_Tape | 13.2 | 1.47 | 0.0 | 0% | 14.9 |
| Alt_Trend_Tape | 13.2 | 1.42 | 0.0 | 0% | 14.9 |
| VSI_Dial | 13.2 | 1.38 | 0.0 | 0% | 14.9 |
| NumericalDisplay | 26.4 | 0.65 | 0.0 | 0% | 14.9 |
| TurnCoordinator | 13.2 | 1.13 | 0.0 | 0% | 14.9 |
| NumericalScrollDisplay | 26.4 | 0.50 | 0.0 | 0% | 14.9 |
| DescribedInstrument | 13.2 | 0.70 | 0.0 | 0% | 14.9 |
| CASMarker | 13.2 | 0.52 | 0.0 | 0% | 14.9 |
| AltSelBox | 13.2 | 0.50 | 0.0 | 0% | 14.9 |
| HeadingDisplay | 13.2 | 0.26 | 0.0 | 0% | 14.9 |
| Screen | 31.9 | 0.05 | 0.0 | 0% | 14.9 |
