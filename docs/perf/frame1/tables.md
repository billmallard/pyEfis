# FRAME1 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`.

## Frame rates

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| pi5-1win | 4 | 15.3-15.6 | 15.3-15.6 (Airspeed_Tape) | - | 94-95 | 0.98 | 66-69 | 28.9-29.4 (18.1-19.1 / 2.2 / 8.0-8.6) |
| pi5-map | 2 | 9.2 | 9.2 (Airspeed_Tape) | 8.0-8.1 (MovingMap) | 147-150 | 0.96 | 71 | 31.1-31.2 (21.8-22.2 / 2.4 / 6.6-6.8) |
| pi5-nocoal-1win | 2 | 13.3 | 13.3 (Airspeed_Tape) | - | 112-114 | 0.91 | 72 | 29.8 (19.6 / 2.4 / 7.8) |
| pi5-six | 2 | 10.6-10.7 | 10.6-10.7 (Airspeed_Tape) | 10.6-10.7 (AI) | 128 | 0.98 | 76-77 | 30.3-30.6 (21.5-21.9 / 2.3-2.6 / 6.1-6.5) |
| beelink-1win | 2 | 30.1 | 28.7 (Airspeed_Tape) | - | 48 | 0.86-0.87 | 78 | 13.3-13.5 (10.3-10.4 / 1.4 / 1.6) |
| beelink-six | 2 | 20.0-20.5 | 19.9-20.2 (Airspeed_Tape) | 17.8-18.3 (Altimeter) | 63-65 | 0.98 | 87 | 15.1-15.3 (12.0-12.2 / 1.4 / 1.7) |
| pi5-attrib-1win | 2 | 15.1 | 15.1 (Airspeed_Tape) | - | 99 | 0.98 | 68 | 29.6-29.8 (19.1-19.2 / 2.3 / 8.2) |
| pi5-attrib-map | 2 | 9.2 | 9.2 (Airspeed_Tape) | 8.1-8.2 (MovingMap) | 146 | 0.96-0.97 | 71 | 30.6-30.7 (21.5-21.7 / 2.4 / 6.5-6.8) |
| pi5-attrib-six | 2 | 10.6 | 10.6 (Airspeed_Tape) | 10.5 (TurnCoordinator) | 127-129 | 0.97 | 76-77 | 30.3 (21.1-21.5 / 2.3 / 6.5-6.8) |
| beelink-attrib-1win | 2 | 30.1 | 28.9 (Airspeed_Tape) | - | 50 | 0.87 | 80 | 13.6-14.0 (10.4-10.7 / 1.4 / 1.7) |
| beelink-attrib-six | 2 | 19.9 | 19.7 (Airspeed_Tape) | 17.8 (Altimeter) | 65 | 0.97 | 87 | 15.3 (12.2 / 1.4 / 1.8) |

## pi5-attrib-1win: GUI-thread time by cost

Busy 978 ms/s, SVS 15.05 frames/s, so 65.0 ms of GUI-thread time per SVS frame. Keys sum to 977.5 ms/s; unexplained 0.0 ms/s. GUI CPU 685 ms/s, of it 18.0 ms/s outside any event. Idle 22 ms/s. FIX drains 15.0/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 262.0 (261.1-262.9) | 26.8% | 17.41 | 84.0 | 177.9 | 30.0 | 8.74 | Qt |
| 2 | paint: MovingMap | 156.5 (156.4-156.7) | 16.0% | 10.40 | 128.2 | 28.3 | 9.9 | 15.84 | ours |
| 3 | paint: AI | 105.9 (103.1-108.7) | 10.8% | 7.03 | 49.2 | 56.7 | 15.1 | 7.03 | ours |
| 4 | paint: HSI | 84.4 (83.6-85.2) | 8.6% | 5.61 | 55.6 | 28.8 | 15.1 | 5.61 | ours |
| 5 | GL compose + swap, window EFIS | 68.6 (67.8-69.3) | 7.0% | 4.56 | 68.6 | -0.0 | 15.1 | 4.56 | Qt + driver |
| 6 | SVS GL draw (paint_frame) | 60.9 (60.9) | 6.2% | 4.05 | 56.8 | 4.1 | 15.1 | 4.05 | ours |
| 7 | FIX value updates (FIXCOAL1 drain, slots run inside) | 49.4 (48.5-50.2) | 5.1% | 3.28 | 47.9 | 1.5 | 15.0 | 3.28 | ours |
| 8 | paint: Altimeter_Tape | 33.3 (33.2-33.4) | 3.4% | 2.21 | 30.6 | 2.7 | 15.1 | 2.21 | ours |
| 9 | paint: Airspeed_Tape | 23.2 (23.2) | 2.4% | 1.54 | 21.5 | 1.7 | 15.1 | 1.54 | ours |
| 10 | paint: Alt_Trend_Tape | 20.6 (20.5-20.7) | 2.1% | 1.37 | 18.3 | 2.3 | 15.1 | 1.37 | ours |
| 11 | paint: NumericalDisplay | 19.6 (19.5-19.8) | 2.0% | 1.30 | 16.9 | 2.7 | 30.1 | 0.65 | ours |
| 12 | paint: FlightPlan | 18.4 (18.1-18.8) | 1.9% | 1.22 | 17.7 | 0.7 | 5.5 | 3.38 | ours |
| 13 | queued calls (signals across threads) | 17.9 (17.3-18.6) | 1.8% | 1.19 | 17.5 | 0.5 | 630.2 | 0.03 | ours |
| 14 | paint: NumericalScrollDisplay | 15.1 (15.1) | 1.5% | 1.00 | 14.6 | 0.5 | 30.1 | 0.50 | ours |
| 15 | AI frame step (pose sample, SVS camera) | 12.0 (12.0) | 1.2% | 0.80 | 11.9 | 0.1 | 15.0 | 0.80 | ours |
| 16 | paint: DescribedInstrument | 10.6 (10.6-10.7) | 1.1% | 0.71 | 10.1 | 0.6 | 15.1 | 0.71 | ours |
| 17 | timers | 8.8 (8.7-8.9) | 0.9% | 0.59 | 8.0 | 0.8 | 254.3 | 0.03 | ours |
| 18 | paint: AltSelBox | 8.0 (8.0) | 0.8% | 0.53 | 7.8 | 0.2 | 15.1 | 0.53 | ours |
| 19 | paint: Screen | 1.4 (1.4) | 0.1% | 0.09 | 0.8 | 0.6 | 20.5 | 0.07 | ours |
| 20 | probe's own timers | 0.6 (0.6) | 0.1% | 0.04 | 0.6 | 0.0 | 15.2 | 0.04 | probe |

### pi5-attrib-1win: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 9.9 | 15.84 | 0.0 | 0% | 15.0 |
| AI | 15.1 | 7.03 | 0.0 | 0% | 15.0 |
| HSI | 15.1 | 5.61 | 0.0 | 0% | 15.0 |
| Altimeter_Tape | 15.1 | 2.21 | 0.0 | 0% | 15.0 |
| Airspeed_Tape | 15.1 | 1.54 | 0.0 | 0% | 15.0 |
| Alt_Trend_Tape | 15.1 | 1.37 | 0.0 | 0% | 15.0 |
| NumericalDisplay | 30.1 | 0.65 | 0.0 | 0% | 15.0 |
| FlightPlan | 5.5 | 3.38 | 0.0 | 0% | 15.0 |
| NumericalScrollDisplay | 30.1 | 0.50 | 0.0 | 0% | 15.0 |
| DescribedInstrument | 15.1 | 0.71 | 0.0 | 0% | 15.0 |
| AltSelBox | 15.1 | 0.53 | 0.0 | 0% | 15.0 |
| Screen | 20.5 | 0.07 | 0.0 | 0% | 15.0 |

## pi5-attrib-map: GUI-thread time by cost

Busy 964 ms/s, SVS 9.26 frames/s, so 104.1 ms of GUI-thread time per SVS frame. Keys sum to 963.8 ms/s; unexplained 0.0 ms/s. GUI CPU 712 ms/s, of it 23.8 ms/s outside any event. Idle 36 ms/s. FIX drains 9.3/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: MovingMap | 403.9 (402.2-405.6) | 41.9% | 43.62 | 286.5 | 117.4 | 16.2 | 24.86 | ours |
| 2 | window flush outside paint and swap, window EFIS | 132.4 (129.9-135.0) | 13.7% | 14.30 | 57.7 | 74.8 | 18.5 | 7.15 | Qt |
| 3 | paint: AI | 73.8 (71.1-76.5) | 7.7% | 7.97 | 30.9 | 42.9 | 9.3 | 7.97 | ours |
| 4 | paint: HSI | 51.7 (51.4-52.0) | 5.4% | 5.58 | 34.0 | 17.7 | 9.3 | 5.58 | ours |
| 5 | FIX value updates (FIXCOAL1 drain, slots run inside) | 45.6 (44.6-46.5) | 4.7% | 4.92 | 41.8 | 3.8 | 9.3 | 4.91 | ours |
| 6 | GL compose + swap, window EFIS | 44.5 (44.0-45.0) | 4.6% | 4.81 | 44.5 | 0.1 | 9.3 | 4.81 | Qt + driver |
| 7 | SVS GL draw (paint_frame) | 37.4 (36.7-38.0) | 3.9% | 4.03 | 34.5 | 2.9 | 9.3 | 4.03 | ours |
| 8 | window flush outside paint and swap, window SECOND | 28.9 (28.4-29.4) | 3.0% | 3.12 | 26.7 | 2.2 | 8.1 | 3.56 | Qt |
| 9 | paint: Altimeter_Tape | 20.7 (20.7) | 2.2% | 2.24 | 19.1 | 1.6 | 9.3 | 2.24 | ours |
| 10 | queued calls (signals across threads) | 20.7 (20.4-21.1) | 2.1% | 2.24 | 19.2 | 1.5 | 771.2 | 0.03 | ours |
| 11 | paint: FlightPlan | 19.2 (18.6-19.8) | 2.0% | 2.08 | 18.1 | 1.1 | 5.4 | 3.53 | ours |
| 12 | paint: Airspeed_Tape | 14.8 (14.8) | 1.5% | 1.60 | 13.7 | 1.1 | 9.3 | 1.60 | ours |
| 13 | paint: Alt_Trend_Tape | 12.7 (12.7) | 1.3% | 1.37 | 11.3 | 1.4 | 9.3 | 1.37 | ours |
| 14 | timers | 12.5 (12.4-12.5) | 1.3% | 1.35 | 9.1 | 3.3 | 193.7 | 0.06 | ours |
| 15 | paint: NumericalDisplay | 12.3 (12.2) | 1.3% | 1.32 | 10.5 | 1.7 | 18.5 | 0.66 | ours |
| 16 | paint: NumericalScrollDisplay | 9.4 (9.4) | 1.0% | 1.01 | 9.1 | 0.3 | 18.5 | 0.51 | ours |
| 17 | AI frame step (pose sample, SVS camera) | 8.5 (8.5) | 0.9% | 0.92 | 8.4 | 0.2 | 9.3 | 0.92 | ours |
| 18 | paint: DescribedInstrument | 6.8 (6.8) | 0.7% | 0.73 | 6.5 | 0.3 | 9.3 | 0.73 | ours |
| 19 | paint: AltSelBox | 5.1 (5.1) | 0.5% | 0.56 | 5.0 | 0.1 | 9.3 | 0.56 | ours |
| 20 | paint: Screen | 1.5 (1.3-1.6) | 0.2% | 0.16 | 0.9 | 0.6 | 22.8 | 0.06 | ours |
| 21 | probe's own timers | 0.9 (0.9) | 0.1% | 0.10 | 0.7 | 0.2 | 9.4 | 0.10 | probe |

### pi5-attrib-map: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 16.2 | 24.86 | 0.0 | 0% | 9.3 |
| AI | 9.3 | 7.97 | 0.0 | 0% | 9.3 |
| HSI | 9.3 | 5.58 | 0.0 | 0% | 9.3 |
| Altimeter_Tape | 9.3 | 2.24 | 0.0 | 0% | 9.3 |
| FlightPlan | 5.4 | 3.53 | 0.0 | 0% | 9.3 |
| Airspeed_Tape | 9.3 | 1.60 | 0.0 | 0% | 9.3 |
| Alt_Trend_Tape | 9.3 | 1.37 | 0.0 | 0% | 9.3 |
| NumericalDisplay | 18.5 | 0.66 | 0.0 | 0% | 9.3 |
| NumericalScrollDisplay | 18.5 | 0.51 | 0.0 | 0% | 9.3 |
| DescribedInstrument | 9.3 | 0.73 | 0.0 | 0% | 9.3 |
| AltSelBox | 9.3 | 0.56 | 0.0 | 0% | 9.3 |
| Screen | 22.8 | 0.06 | 0.0 | 0% | 9.3 |

## pi5-attrib-six: GUI-thread time by cost

Busy 972 ms/s, SVS 10.57 frames/s, so 91.9 ms of GUI-thread time per SVS frame. Keys sum to 972.1 ms/s; unexplained 0.0 ms/s. GUI CPU 765 ms/s, of it 21.4 ms/s outside any event. Idle 28 ms/s. FIX drains 12.0/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 150.2 (146.4-154.0) | 15.4% | 14.20 | 63.5 | 86.7 | 21.1 | 7.11 | Qt |
| 2 | paint: MovingMap | 144.5 (141.2-147.9) | 14.9% | 13.67 | 118.1 | 26.4 | 9.3 | 15.61 | ours |
| 3 | paint: AI | 115.4 (113.6-117.3) | 11.9% | 10.92 | 64.1 | 51.3 | 21.1 | 5.46 | ours |
| 4 | paint: HSI | 113.7 (112.6-114.9) | 11.7% | 10.75 | 72.9 | 40.8 | 21.1 | 5.38 | ours |
| 5 | window flush outside paint and swap, window SECOND | 64.6 (64.4-64.7) | 6.6% | 6.11 | 59.5 | 5.1 | 10.6 | 6.11 | Qt |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 56.4 (56.0-56.7) | 5.8% | 5.33 | 53.7 | 2.6 | 21.2 | 2.66 | ours |
| 7 | GL compose + swap, window EFIS | 49.4 (49.0-49.8) | 5.1% | 4.68 | 49.4 | 0.0 | 10.6 | 4.68 | Qt + driver |
| 8 | SVS GL draw (paint_frame) | 42.6 (41.8-43.4) | 4.4% | 4.03 | 39.5 | 3.1 | 10.6 | 4.03 | ours |
| 9 | paint: Airspeed | 27.5 (27.0-28.1) | 2.8% | 2.61 | 27.6 | -0.1 | 10.6 | 2.61 | ours |
| 10 | paint: Altimeter_Tape | 23.6 (23.6) | 2.4% | 2.23 | 21.6 | 2.0 | 10.6 | 2.23 | ours |
| 11 | paint: FlightPlan | 18.6 (18.1-19.0) | 1.9% | 1.76 | 17.5 | 1.0 | 5.3 | 3.47 | ours |
| 12 | queued calls (signals across threads) | 18.5 (18.3-18.7) | 1.9% | 1.75 | 17.9 | 0.6 | 676.7 | 0.03 | ours |
| 13 | paint: Altimeter | 18.3 (18.2-18.4) | 1.9% | 1.73 | 18.2 | 0.1 | 10.6 | 1.73 | ours |
| 14 | paint: Airspeed_Tape | 16.6 (16.5-16.7) | 1.7% | 1.57 | 15.4 | 1.2 | 10.6 | 1.57 | ours |
| 15 | paint: Alt_Trend_Tape | 14.5 (14.4-14.6) | 1.5% | 1.37 | 12.9 | 1.6 | 10.6 | 1.37 | ours |
| 16 | AI frame step (pose sample, SVS camera) | 14.2 (14.2) | 1.5% | 1.35 | 14.2 | 0.1 | 21.2 | 0.67 | ours |
| 17 | paint: NumericalDisplay | 13.9 (13.8-14.0) | 1.4% | 1.31 | 11.8 | 2.1 | 21.1 | 0.66 | ours |
| 18 | paint: VSI_Dial | 12.8 (12.8) | 1.3% | 1.22 | 12.9 | -0.0 | 10.6 | 1.22 | ours |
| 19 | timers | 12.1 (12.0-12.2) | 1.2% | 1.14 | 10.1 | 2.0 | 219.1 | 0.06 | ours |
| 20 | paint: NumericalScrollDisplay | 10.6 (10.6) | 1.1% | 1.00 | 10.3 | 0.3 | 21.1 | 0.50 | ours |
| 21 | paint: TurnCoordinator | 10.5 (10.5) | 1.1% | 0.99 | 10.4 | 0.1 | 10.6 | 0.99 | ours |
| 22 | paint: DescribedInstrument | 7.6 (7.5-7.7) | 0.8% | 0.72 | 7.2 | 0.4 | 10.6 | 0.72 | ours |
| 23 | paint: AltSelBox | 5.7 (5.7) | 0.6% | 0.54 | 5.5 | 0.2 | 10.6 | 0.54 | ours |
| 24 | paint: CASMarker | 4.9 (4.9-5.0) | 0.5% | 0.47 | 4.8 | 0.1 | 10.6 | 0.47 | ours |
| 25 | paint: HeadingDisplay | 2.3 (2.3) | 0.2% | 0.21 | 2.1 | 0.2 | 10.6 | 0.21 | ours |
| 26 | paint: Screen | 1.9 (1.8) | 0.2% | 0.18 | 1.2 | 0.6 | 26.5 | 0.07 | ours |
| 27 | probe's own timers | 0.8 (0.8-0.9) | 0.1% | 0.08 | 0.7 | 0.1 | 10.7 | 0.08 | probe |

### pi5-attrib-six: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 9.3 | 15.61 | 0.0 | 0% | 12.0 |
| AI | 21.1 | 5.46 | 0.0 | 0% | 12.0 |
| HSI | 21.1 | 5.38 | 0.0 | 0% | 12.0 |
| Airspeed | 10.6 | 2.61 | 0.0 | 0% | 12.0 |
| Altimeter_Tape | 10.6 | 2.23 | 0.0 | 0% | 12.0 |
| FlightPlan | 5.3 | 3.47 | 0.0 | 0% | 12.0 |
| Altimeter | 10.6 | 1.73 | 0.0 | 0% | 12.0 |
| Airspeed_Tape | 10.6 | 1.57 | 0.0 | 0% | 12.0 |
| Alt_Trend_Tape | 10.6 | 1.37 | 0.0 | 0% | 12.0 |
| NumericalDisplay | 21.1 | 0.66 | 0.0 | 0% | 12.0 |
| VSI_Dial | 10.6 | 1.22 | 0.0 | 0% | 12.0 |
| NumericalScrollDisplay | 21.1 | 0.50 | 0.0 | 0% | 12.0 |
| TurnCoordinator | 10.6 | 0.99 | 0.0 | 0% | 12.0 |
| DescribedInstrument | 10.6 | 0.72 | 0.0 | 0% | 12.0 |
| AltSelBox | 10.6 | 0.54 | 0.0 | 0% | 12.0 |
| CASMarker | 10.6 | 0.47 | 0.0 | 0% | 12.0 |
| HeadingDisplay | 10.6 | 0.21 | 0.0 | 0% | 12.0 |
| Screen | 26.5 | 0.07 | 0.0 | 0% | 12.0 |

## beelink-attrib-1win: GUI-thread time by cost

Busy 871 ms/s, SVS 30.10 frames/s, so 28.9 ms of GUI-thread time per SVS frame. Keys sum to 870.5 ms/s; unexplained 0.0 ms/s. GUI CPU 795 ms/s, of it 19.9 ms/s outside any event. Idle 129 ms/s. FIX drains 20.8/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: MovingMap | 147.0 (145.9-148.2) | 16.9% | 4.88 | 122.1 | 24.9 | 10.0 | 14.71 | ours |
| 2 | paint: HSI | 116.7 (116.6-116.8) | 13.4% | 3.88 | 84.9 | 31.8 | 28.9 | 4.03 | ours |
| 3 | window flush outside paint and swap, window EFIS | 115.2 (114.3-116.0) | 13.2% | 3.83 | 103.7 | 11.5 | 55.7 | 2.07 | Qt |
| 4 | SVS GL draw (paint_frame) | 84.3 (83.8-84.9) | 9.7% | 2.80 | 79.9 | 4.4 | 30.1 | 2.80 | ours |
| 5 | GL compose + swap, window EFIS | 78.5 (78.4-78.6) | 9.0% | 2.61 | 74.5 | 4.1 | 30.1 | 2.61 | Qt + driver |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 56.4 (56.0-56.8) | 6.5% | 1.87 | 55.4 | 1.0 | 30.1 | 1.87 | ours |
| 7 | paint: AI | 54.5 (54.3-54.7) | 6.3% | 1.81 | 54.2 | 0.2 | 30.1 | 1.81 | ours |
| 8 | paint: Altimeter_Tape | 32.1 (31.9-32.3) | 3.7% | 1.07 | 29.2 | 2.9 | 28.9 | 1.11 | ours |
| 9 | paint: Airspeed_Tape | 27.1 (27.0-27.3) | 3.1% | 0.90 | 24.3 | 2.9 | 28.9 | 0.94 | ours |
| 10 | paint: Alt_Trend_Tape | 27.1 (27.0-27.2) | 3.1% | 0.90 | 24.5 | 2.6 | 28.9 | 0.94 | ours |
| 11 | paint: NumericalDisplay | 24.6 (24.2-25.1) | 2.8% | 0.82 | 19.3 | 5.3 | 57.9 | 0.43 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 19.7 (19.5-19.8) | 2.3% | 0.65 | 19.6 | 0.1 | 30.1 | 0.65 | ours |
| 13 | paint: FlightPlan | 18.1 (17.7-18.4) | 2.1% | 0.60 | 17.2 | 0.8 | 5.7 | 3.17 | ours |
| 14 | paint: NumericalScrollDisplay | 16.5 (16.3-16.6) | 1.9% | 0.55 | 16.0 | 0.5 | 57.9 | 0.28 | ours |
| 15 | queued calls (signals across threads) | 14.2 (13.7-14.8) | 1.6% | 0.47 | 13.0 | 1.2 | 543.4 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 13.4 (13.4) | 1.5% | 0.45 | 13.2 | 0.2 | 28.9 | 0.46 | ours |
| 17 | timers | 12.5 (12.3-12.6) | 1.4% | 0.41 | 12.4 | 0.1 | 400.0 | 0.03 | ours |
| 18 | paint: AltSelBox | 10.2 (10.2) | 1.2% | 0.34 | 9.4 | 0.8 | 28.9 | 0.35 | ours |
| 19 | probe's own timers | 1.1 (1.1) | 0.1% | 0.04 | 1.1 | -0.0 | 36.3 | 0.03 | probe |
| 20 | paint: Screen | 1.0 (1.0) | 0.1% | 0.03 | 1.1 | -0.1 | 34.6 | 0.03 | ours |

### beelink-attrib-1win: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 10.0 | 14.71 | 0.0 | 0% | 20.8 |
| HSI | 28.9 | 4.03 | 8.2 | 28% | 20.8 |
| AI | 30.1 | 1.81 | 9.3 | 31% | 20.8 |
| Altimeter_Tape | 28.9 | 1.11 | 8.2 | 28% | 20.8 |
| Airspeed_Tape | 28.9 | 0.94 | 8.2 | 28% | 20.8 |
| Alt_Trend_Tape | 28.9 | 0.94 | 8.2 | 28% | 20.8 |
| NumericalDisplay | 57.9 | 0.43 | 16.4 | 28% | 20.8 |
| FlightPlan | 5.7 | 3.17 | 0.0 | 0% | 20.8 |
| NumericalScrollDisplay | 57.9 | 0.28 | 16.4 | 28% | 20.8 |
| DescribedInstrument | 28.9 | 0.46 | 8.2 | 28% | 20.8 |
| AltSelBox | 28.9 | 0.35 | 8.2 | 28% | 20.8 |
| Screen | 34.6 | 0.03 | 8.2 | 24% | 20.8 |

## beelink-attrib-six: GUI-thread time by cost

Busy 974 ms/s, SVS 19.90 frames/s, so 48.9 ms of GUI-thread time per SVS frame. Keys sum to 974.0 ms/s; unexplained 0.0 ms/s. GUI CPU 869 ms/s, of it 19.3 ms/s outside any event. Idle 26 ms/s. FIX drains 21.0/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 173.2 (173.0-173.4) | 17.8% | 8.70 | 117.7 | 55.4 | 38.4 | 4.51 | ours |
| 2 | paint: MovingMap | 141.0 (140.4-141.6) | 14.5% | 7.09 | 118.1 | 22.9 | 9.9 | 14.22 | ours |
| 3 | paint: AI | 91.2 (91.2) | 9.4% | 4.58 | 81.9 | 9.2 | 38.4 | 2.38 | ours |
| 4 | window flush outside paint and swap, window EFIS | 79.7 (79.6-79.8) | 8.2% | 4.00 | 70.9 | 8.8 | 37.7 | 2.11 | Qt |
| 5 | FIX value updates (FIXCOAL1 drain, slots run inside) | 65.4 (63.7-67.2) | 6.7% | 3.29 | 63.4 | 2.0 | 39.8 | 1.64 | ours |
| 6 | SVS GL draw (paint_frame) | 59.2 (59.0-59.3) | 6.1% | 2.97 | 55.0 | 4.2 | 19.9 | 2.97 | ours |
| 7 | GL compose + swap, window EFIS | 52.5 (52.1-52.9) | 5.4% | 2.64 | 51.4 | 1.1 | 19.9 | 2.64 | Qt + driver |
| 8 | paint: Airspeed | 42.5 (42.3-42.8) | 4.4% | 2.14 | 42.6 | -0.1 | 18.6 | 2.28 | ours |
| 9 | window flush outside paint and swap, window SECOND | 38.2 (37.7-38.7) | 3.9% | 1.92 | 30.8 | 7.5 | 19.3 | 1.98 | Qt |
| 10 | paint: Altimeter | 25.0 (25.0) | 2.6% | 1.26 | 24.8 | 0.2 | 17.8 | 1.41 | ours |
| 11 | paint: Altimeter_Tape | 21.8 (21.8) | 2.2% | 1.10 | 19.8 | 2.0 | 19.8 | 1.10 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.6 (21.4-21.7) | 2.2% | 1.08 | 21.2 | 0.3 | 39.8 | 0.54 | ours |
| 13 | paint: FlightPlan | 19.3 (19.2-19.4) | 2.0% | 0.97 | 18.8 | 0.5 | 6.2 | 3.10 | ours |
| 14 | paint: Alt_Trend_Tape | 18.7 (18.6) | 1.9% | 0.94 | 16.8 | 1.9 | 19.8 | 0.94 | ours |
| 15 | paint: Airspeed_Tape | 18.1 (18.1) | 1.9% | 0.91 | 16.5 | 1.6 | 19.8 | 0.91 | ours |
| 16 | paint: NumericalDisplay | 16.5 (16.2-16.7) | 1.7% | 0.83 | 13.4 | 3.0 | 39.5 | 0.42 | ours |
| 17 | queued calls (signals across threads) | 15.3 (15.0-15.6) | 1.6% | 0.77 | 14.2 | 1.1 | 602.5 | 0.03 | ours |
| 18 | timers | 14.7 (14.7) | 1.5% | 0.74 | 12.9 | 1.8 | 320.4 | 0.05 | ours |
| 19 | paint: NumericalScrollDisplay | 11.7 (11.6-11.9) | 1.2% | 0.59 | 11.2 | 0.5 | 39.5 | 0.30 | ours |
| 20 | paint: VSI_Dial | 10.4 (10.3) | 1.1% | 0.52 | 10.4 | 0.0 | 17.8 | 0.58 | ours |
| 21 | paint: DescribedInstrument | 9.2 (9.1) | 0.9% | 0.46 | 9.1 | 0.1 | 19.8 | 0.46 | ours |
| 22 | paint: TurnCoordinator | 8.2 (8.1-8.4) | 0.8% | 0.41 | 8.2 | 0.0 | 17.8 | 0.46 | ours |
| 23 | paint: CASMarker | 8.0 (8.0) | 0.8% | 0.40 | 8.0 | 0.0 | 18.6 | 0.43 | ours |
| 24 | paint: AltSelBox | 6.7 (6.7) | 0.7% | 0.34 | 6.4 | 0.3 | 19.8 | 0.34 | ours |
| 25 | paint: HeadingDisplay | 3.2 (3.2) | 0.3% | 0.16 | 3.0 | 0.2 | 17.8 | 0.18 | ours |
| 26 | paint: Screen | 1.3 (1.3) | 0.1% | 0.07 | 1.4 | -0.1 | 45.3 | 0.03 | ours |
| 27 | probe's own timers | 1.0 (1.0) | 0.1% | 0.05 | 0.9 | 0.1 | 20.1 | 0.05 | probe |

### beelink-attrib-six: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 38.4 | 4.51 | 0.9 | 2% | 21.0 |
| MovingMap | 9.9 | 14.22 | 0.0 | 0% | 21.0 |
| AI | 38.4 | 2.38 | 1.2 | 3% | 21.0 |
| Airspeed | 18.6 | 2.28 | 0.4 | 2% | 21.0 |
| Altimeter | 17.8 | 1.41 | 0.0 | 0% | 21.0 |
| Altimeter_Tape | 19.8 | 1.10 | 0.9 | 4% | 21.0 |
| FlightPlan | 6.2 | 3.10 | 0.0 | 0% | 21.0 |
| Alt_Trend_Tape | 19.8 | 0.94 | 0.9 | 4% | 21.0 |
| Airspeed_Tape | 19.8 | 0.91 | 0.9 | 4% | 21.0 |
| NumericalDisplay | 39.5 | 0.42 | 1.7 | 4% | 21.0 |
| NumericalScrollDisplay | 39.5 | 0.30 | 1.7 | 4% | 21.0 |
| VSI_Dial | 17.8 | 0.58 | 0.0 | 0% | 21.0 |
| DescribedInstrument | 19.8 | 0.46 | 0.9 | 4% | 21.0 |
| TurnCoordinator | 17.8 | 0.46 | 0.0 | 0% | 21.0 |
| CASMarker | 18.6 | 0.43 | 0.4 | 2% | 21.0 |
| AltSelBox | 19.8 | 0.34 | 0.9 | 4% | 21.0 |
| HeadingDisplay | 17.8 | 0.18 | 0.0 | 0% | 21.0 |
| Screen | 45.3 | 0.03 | 1.4 | 3% | 21.0 |

## Driver messages

In-process (the stderr reader; it can see the GUI thread a little after the block, so read the call site from gdb below):

**pi5-drv-1win**: 180 driver messages logged by the probe (119 in the measured window); 180 `Blocking on` lines in the journal. By kind: block:bo map 180

| Kind | Open key (innermost) | Innermost Python frame | Count |
|---|---|---|---|
| block:bo map | flush:EFIS | main.py:632:main | 121 |
| block:bo map | paint:AI | main.py:632:main | 37 |
| block:bo map | paint:Altimeter_Tape/frame | main.py:632:main | 16 |
| block:bo map | paint:AI | ai_widget.py:1724:_draw_horizon_heading | 5 |
| block:bo map | paint:AI | ai_widget.py:1956:_paint_overlays | 1 |

**pi5-drv-map**: 148 driver messages logged by the probe (99 in the measured window); 148 `Blocking on` lines in the journal. By kind: block:bo map 148

| Kind | Open key (innermost) | Innermost Python frame | Count |
|---|---|---|---|
| block:bo map | flush:EFIS | main.py:632:main | 98 |
| block:bo map | paint:AI | main.py:632:main | 24 |
| block:bo map | paint:Altimeter_Tape/frame | main.py:632:main | 16 |
| block:bo map | paint:AI | ai_widget.py:1724:_draw_horizon_heading | 9 |
| block:bo map | paint:AI | ai_widget.py:1956:_paint_overlays | 1 |

**pi5-drv-six**: 162 driver messages logged by the probe (106 in the measured window); 162 `Blocking on` lines in the journal. By kind: block:bo map 162

| Kind | Open key (innermost) | Innermost Python frame | Count |
|---|---|---|---|
| block:bo map | flush:EFIS | main.py:632:main | 101 |
| block:bo map | paint:AI | main.py:632:main | 39 |
| block:bo map | paint:Altimeter_Tape/frame | main.py:632:main | 15 |
| block:bo map | paint:AI | ai_widget.py:1724:_draw_horizon_heading | 6 |
| block:bo map | paint:AI | gui.py:1074:initialize | 1 |

**beelink-drv-1win**: 0 driver messages logged by the probe (0 in the measured window); 0 `Blocking on` lines in the journal. By kind: none

Native stack at each block (gdb):

**pi5-gdb-1win**: 153 of the run's 201 `Blocking on` messages caught under gdb (gdb attaches when the measured window opens; the rest printed before).

| Block | Innermost Qt frames | Reached through | Count |
|---|---|---|---|
| resource BO for bo map | `QOpenGLTextureGlyphCache::fillTexture < QTextureGlyphCache::fillInPendingGlyphs < QOpenGL2PaintEngineEx::drawTextItem` | a QGraphicsView viewport's paintEvent | 153 |

**pi5-gdb-six**: 120 of the run's 160 `Blocking on` messages caught under gdb (gdb attaches when the measured window opens; the rest printed before).

| Block | Innermost Qt frames | Reached through | Count |
|---|---|---|---|
| resource BO for bo map | `QOpenGLTextureGlyphCache::fillTexture < QTextureGlyphCache::fillInPendingGlyphs < QOpenGL2PaintEngineEx::drawTextItem` | a QGraphicsView viewport's paintEvent | 120 |


## What the GUI thread sleeps in

**pi5-wait-1win**: sampled sleep by kernel wait function, ms/s. Scheduler (schedstat, exact): on CPU 671 ms/s, runnable but waiting for a CPU 4.0 ms/s, asleep 325 ms/s.

| Kernel wait function | ms/s (sampled) |
|---|---|
| `drm_syncobj_array_wait_timeout.constprop.0` | 272.7 |
| `0` | 13.8 |
| `futex_do_wait` | 3.6 |

**pi5-wait-six**: sampled sleep by kernel wait function, ms/s.

| Kernel wait function | ms/s (sampled) |
|---|---|
| `drm_syncobj_array_wait_timeout.constprop.0` | 125.0 |
| `0` | 18.2 |
| `futex_do_wait` | 7.7 |


## Where the GUI thread is (gdb samples)

**pi5-pmp-1win**: 108 native backtraces of the GUI thread (each attach stops the process; shares, not rates).

| Innermost frames | Samples | Share |
|---|---|---|
| `QWidget::event < QApplicationPrivate::notify_helper < QCoreApplication::notifyInternal2 < QWidgetPrivate::sendPaintEvent` | 11 | 10% |
| `ioctl < ioctl < drmIoctl < QOpenGLTextureGlyphCache::fillTexture` | 10 | 9% |
| `QTimer::timeout < QObject::event < QApplicationPrivate::notify_helper < QCoreApplication::notifyInternal2` | 10 | 9% |
| `QWidget::event < QFrame::event < QCoreApplicationPrivate::sendThroughObjectEventFilters < QApplicationPrivate::notify_helper` | 8 | 7% |
| `ioctl < ioctl < drmIoctl < drmSyncobjWait` | 8 | 7% |
| `QCoreApplication::notifyInternal2 < QWidgetPrivate::sendPaintEvent < QWidgetPrivate::drawWidget < QWidgetPrivate::paintSiblingsRecursive` | 7 | 6% |
| `QGraphicsView::paintEvent < QWidget::event < QFrame::event < QCoreApplicationPrivate::sendThroughObjectEventFilters` | 5 | 5% |
| `QCoreApplicationPrivate::sendThroughApplicationEventFilters < QApplicationPrivate::notify_helper < QCoreApplication::notifyInternal2 < QCoreApplicationPrivate::sendPostedEvents` | 4 | 4% |
| `QSemaphore::acquire < QPainter::drawImage < QWidget::event < QFrame::event` | 4 | 4% |
| `QTextEngine::shapeTextWithHarfbuzzNG < QTextEngine::shapeText < QTextLine::layout_helper < QPainter::drawText` | 3 | 3% |
| `QRhi::endFrame < QPlatformBackingStore::rhiFlush < QWidgetRepaintManager::flush < QWidgetRepaintManager::flush` | 2 | 2% |
| `QRasterPaintEngine::fillRect < QPainter::fillRect < QWidgetPrivate::paintBackground < QWidgetPrivate::drawWidget` | 2 | 2% |
| `QCoreApplication::notifyInternal2 < QTimerInfoList::activateTimers < QEventDispatcherGlib::processEvents < QEventLoop::exec` | 2 | 2% |
| `QFusionStyle::drawPrimitive < QFusionStyle::drawControl < QFrame::drawFrame < QFrame::paintEvent` | 2 | 2% |
| `QRasterPaintEngine::drawImage < QWidget::event < QFrame::event < QCoreApplicationPrivate::sendThroughObjectEventFilters` | 2 | 2% |
| `QSemaphore::acquire < QRasterPaintEngine::fill < QPaintEngineEx::draw < QPaintEngineEx::drawRoundedRect` | 1 | 1% |
| `QPalette::brush < QPalette::brush < QFusionStyle::drawPrimitive < QWidgetPrivate::paintBackground` | 1 | 1% |
| `QTransform::rotate < QPainter::rotate < QWidget::event < QFrame::event` | 1 | 1% |
| `QOpenGL2PaintEngineEx::drawImage < QPainter::drawImage < QWidget::event < QFrame::event` | 1 | 1% |
| `QtWaylandClient::QWaylandWindow::waylandScreen < QtWaylandClient::QWaylandWindow::waylandScreen < QtWaylandClient::QWaylandWindow::scale < QtWaylandClient::QWaylandShmBackingStore::recreateBackBufferIfNeeded` | 1 | 1% |

