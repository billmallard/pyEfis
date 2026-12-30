# FRAME1 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`.

## Frame rates

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| pi5-1win-dev | 2 | 15.2-15.3 | 15.2-15.3 (Airspeed_Tape) | - | 98 | 0.98-0.99 | 67 | 29.5-29.7 (18.9-19.1 / 2.3 / 8.2) |
| pi5-1win-fix | 2 | 18.5-19.3 | 18.5-19.2 (Airspeed_Tape) | - | 93-98 | 0.98 | 81 | 24.1-24.9 (18.3-19.2 / 2.8-3.1 / 2.7-2.8) |
| pi5-grab-1win-dev | 1 | 14.9 | 14.9 (Airspeed_Tape) | - | 100 | 0.98 | 69 | 30.1 (20.1 / 2.3 / 7.7) |
| pi5-grab-1win-fix | 1 | 18.2 | 18.2 (Airspeed_Tape) | - | 96 | 0.98 | 82 | 25.3 (19.5 / 3.0 / 2.8) |
| pi5-six-dev | 2 | 10.5-10.6 | 10.5-10.6 (Airspeed_Tape) | 10.5-10.6 (AI) | 129 | 0.98 | 76 | 30.5-31.0 (21.8-22.1 / 2.5 / 6.3-6.5) |
| pi5-six-fix | 2 | 11.3-11.4 | 11.3-11.4 (Airspeed_Tape) | 11.3-11.4 (AI) | 129-131 | 0.98 | 83 | 26.9-27.3 (21.3-21.8 / 2.6-2.9 / 2.7-2.8) |
| pi5-attrib-1win-dev | 2 | 15.0-15.3 | 15.0-15.3 (Airspeed_Tape) | - | 96-100 | 0.98 | 68-69 | 29.4-29.9 (18.7-19.8 / 2.3 / 7.7-8.3) |
| pi5-attrib-1win-fix | 2 | 18.2-18.6 | 18.2-18.6 (Airspeed_Tape) | - | 94-97 | 0.97-0.98 | 83 | 24.5-25.0 (18.6-19.2 / 2.9-3.0 / 2.9) |

## pi5-attrib-1win-dev: GUI-thread time by cost

Busy 980 ms/s, SVS 15.16 frames/s, so 64.6 ms of GUI-thread time per SVS frame. Keys sum to 979.5 ms/s; unexplained 0.0 ms/s. GUI CPU 685 ms/s, of it 16.9 ms/s outside any event. Idle 20 ms/s. FIX drains 15.2/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 257.0 (245.8-268.2) | 26.2% | 16.95 | 84.7 | 172.3 | 30.3 | 8.49 | Qt |
| 2 | paint: MovingMap | 164.9 (160.2-169.7) | 16.8% | 10.88 | 129.8 | 35.2 | 9.9 | 16.64 | ours |
| 3 | paint: AI | 107.9 (106.6-109.2) | 11.0% | 7.11 | 50.0 | 57.8 | 15.2 | 7.11 | ours |
| 4 | paint: HSI | 86.0 (85.8-86.2) | 8.8% | 5.67 | 56.8 | 29.2 | 15.2 | 5.67 | ours |
| 5 | GL compose + swap, window EFIS | 70.3 (68.1-72.4) | 7.2% | 4.63 | 70.2 | 0.1 | 15.2 | 4.63 | Qt + driver |
| 6 | SVS GL draw (paint_frame) | 55.7 (53.0-58.3) | 5.7% | 3.67 | 52.6 | 3.0 | 15.2 | 3.67 | ours |
| 7 | FIX value updates (FIXCOAL1 drain, slots run inside) | 49.8 (49.7-49.8) | 5.1% | 3.28 | 48.2 | 1.5 | 15.2 | 3.28 | ours |
| 8 | paint: Altimeter_Tape | 33.7 (33.6-33.8) | 3.4% | 2.22 | 31.0 | 2.6 | 15.2 | 2.22 | ours |
| 9 | paint: Airspeed_Tape | 23.3 (23.2-23.5) | 2.4% | 1.54 | 21.7 | 1.6 | 15.2 | 1.54 | ours |
| 10 | paint: Alt_Trend_Tape | 20.6 (20.6) | 2.1% | 1.36 | 18.4 | 2.2 | 15.2 | 1.36 | ours |
| 11 | paint: NumericalDisplay | 19.9 (19.6-20.2) | 2.0% | 1.31 | 17.3 | 2.7 | 30.3 | 0.66 | ours |
| 12 | paint: FlightPlan | 18.2 (17.6-18.8) | 1.9% | 1.20 | 17.4 | 0.8 | 5.4 | 3.36 | ours |
| 13 | queued calls (signals across threads) | 15.2 (12.9-17.4) | 1.6% | 1.00 | 15.2 | -0.0 | 567.3 | 0.03 | ours |
| 14 | paint: NumericalScrollDisplay | 15.2 (15.1-15.2) | 1.5% | 1.00 | 14.8 | 0.4 | 30.3 | 0.50 | ours |
| 15 | AI frame step (pose sample, SVS camera) | 12.0 (11.9-12.1) | 1.2% | 0.79 | 11.9 | 0.1 | 15.2 | 0.80 | ours |
| 16 | paint: DescribedInstrument | 10.8 (10.7-10.8) | 1.1% | 0.71 | 10.2 | 0.6 | 15.2 | 0.71 | ours |
| 17 | timers | 8.8 (8.6-8.9) | 0.9% | 0.58 | 8.1 | 0.7 | 255.3 | 0.03 | ours |
| 18 | paint: AltSelBox | 8.1 (8.0) | 0.8% | 0.53 | 7.9 | 0.2 | 15.2 | 0.53 | ours |
| 19 | paint: Screen | 1.4 (1.2-1.7) | 0.1% | 0.09 | 0.8 | 0.6 | 20.6 | 0.07 | ours |
| 20 | probe's own timers | 0.6 (0.5) | 0.1% | 0.04 | 0.6 | 0.0 | 15.3 | 0.04 | probe |

### pi5-attrib-1win-dev: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 9.9 | 16.64 | 0.0 | 0% | 15.2 |
| AI | 15.2 | 7.11 | 0.0 | 0% | 15.2 |
| HSI | 15.2 | 5.67 | 0.0 | 0% | 15.2 |
| Altimeter_Tape | 15.2 | 2.22 | 0.0 | 0% | 15.2 |
| Airspeed_Tape | 15.2 | 1.54 | 0.0 | 0% | 15.2 |
| Alt_Trend_Tape | 15.2 | 1.36 | 0.0 | 0% | 15.2 |
| NumericalDisplay | 30.3 | 0.66 | 0.0 | 0% | 15.2 |
| FlightPlan | 5.4 | 3.36 | 0.0 | 0% | 15.2 |
| NumericalScrollDisplay | 30.3 | 0.50 | 0.0 | 0% | 15.2 |
| DescribedInstrument | 15.2 | 0.71 | 0.0 | 0% | 15.2 |
| AltSelBox | 15.2 | 0.53 | 0.0 | 0% | 15.2 |
| Screen | 20.6 | 0.07 | 0.0 | 0% | 15.2 |

## pi5-attrib-1win-fix: GUI-thread time by cost

Busy 976 ms/s, SVS 18.40 frames/s, so 53.0 ms of GUI-thread time per SVS frame. Keys sum to 976.1 ms/s; unexplained 0.0 ms/s. GUI CPU 825 ms/s, of it 19.2 ms/s outside any event. Idle 24 ms/s. FIX drains 17.1/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: MovingMap | 166.6 (164.6-168.7) | 17.1% | 9.06 | 130.3 | 36.4 | 9.9 | 16.88 | ours |
| 2 | paint: AI | 125.6 (124.6-126.6) | 12.9% | 6.83 | 64.9 | 60.8 | 18.4 | 6.83 | ours |
| 3 | window flush outside paint and swap, window EFIS | 120.5 (119.3-121.6) | 12.3% | 6.55 | 108.9 | 11.6 | 35.4 | 3.41 | Qt |
| 4 | GL compose + swap, window EFIS | 104.9 (101.1-108.7) | 10.7% | 5.70 | 100.9 | 4.1 | 18.4 | 5.70 | Qt + driver |
| 5 | paint: HSI | 103.5 (102.5-104.5) | 10.6% | 5.62 | 68.8 | 34.7 | 18.4 | 5.63 | ours |
| 6 | SVS GL draw (paint_frame) | 73.7 (71.1-76.2) | 7.5% | 4.00 | 68.8 | 4.9 | 18.4 | 4.00 | ours |
| 7 | FIX value updates (FIXCOAL1 drain, slots run inside) | 59.5 (58.9-60.1) | 6.1% | 3.23 | 57.4 | 2.1 | 18.4 | 3.23 | ours |
| 8 | paint: Altimeter_Tape | 38.5 (38.2-38.8) | 3.9% | 2.09 | 35.3 | 3.3 | 18.4 | 2.10 | ours |
| 9 | paint: Airspeed_Tape | 29.1 (28.7-29.5) | 3.0% | 1.58 | 27.0 | 2.1 | 18.4 | 1.58 | ours |
| 10 | paint: Alt_Trend_Tape | 25.5 (25.1-26.0) | 2.6% | 1.39 | 22.7 | 2.8 | 18.4 | 1.39 | ours |
| 11 | paint: NumericalDisplay | 24.0 (23.4-24.6) | 2.5% | 1.31 | 20.9 | 3.2 | 36.8 | 0.65 | ours |
| 12 | paint: FlightPlan | 18.5 (18.3-18.8) | 1.9% | 1.01 | 17.8 | 0.7 | 5.6 | 3.33 | ours |
| 13 | paint: NumericalScrollDisplay | 18.4 (18.1-18.7) | 1.9% | 1.00 | 17.8 | 0.6 | 36.8 | 0.50 | ours |
| 14 | queued calls (signals across threads) | 17.1 (14.8-19.4) | 1.8% | 0.93 | 16.7 | 0.4 | 609.9 | 0.03 | ours |
| 15 | AI frame step (pose sample, SVS camera) | 15.6 (15.5) | 1.6% | 0.85 | 15.4 | 0.1 | 18.4 | 0.85 | ours |
| 16 | paint: DescribedInstrument | 13.0 (12.9-13.1) | 1.3% | 0.71 | 12.4 | 0.6 | 18.4 | 0.71 | ours |
| 17 | timers | 9.9 (9.4-10.4) | 1.0% | 0.54 | 9.1 | 0.8 | 285.3 | 0.03 | ours |
| 18 | paint: AltSelBox | 9.8 (9.6-9.9) | 1.0% | 0.53 | 9.5 | 0.2 | 18.4 | 0.53 | ours |
| 19 | paint: Screen | 1.4 (1.4) | 0.1% | 0.08 | 0.9 | 0.5 | 23.9 | 0.06 | ours |
| 20 | probe's own timers | 0.7 (0.7) | 0.1% | 0.04 | 0.7 | 0.1 | 18.5 | 0.04 | probe |

### pi5-attrib-1win-fix: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| MovingMap | 9.9 | 16.88 | 0.0 | 0% | 17.1 |
| AI | 18.4 | 6.83 | 1.3 | 7% | 17.1 |
| HSI | 18.4 | 5.63 | 1.3 | 7% | 17.1 |
| Altimeter_Tape | 18.4 | 2.10 | 1.3 | 7% | 17.1 |
| Airspeed_Tape | 18.4 | 1.58 | 1.3 | 7% | 17.1 |
| Alt_Trend_Tape | 18.4 | 1.39 | 1.3 | 7% | 17.1 |
| NumericalDisplay | 36.8 | 0.65 | 2.6 | 7% | 17.1 |
| FlightPlan | 5.6 | 3.33 | 0.0 | 0% | 17.1 |
| NumericalScrollDisplay | 36.8 | 0.50 | 2.6 | 7% | 17.1 |
| DescribedInstrument | 18.4 | 0.71 | 1.3 | 7% | 17.1 |
| AltSelBox | 18.4 | 0.53 | 1.3 | 7% | 17.1 |
| Screen | 23.9 | 0.06 | 1.3 | 5% | 17.1 |
