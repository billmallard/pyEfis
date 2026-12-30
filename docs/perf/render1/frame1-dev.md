# FRAME1 harness on today's dev (d8668f03 + this branch's tools)


## Frame rates

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| pi5-1win | 2 | 21.8-21.9 | 21.6 (Airspeed_Tape) | - | 58-59 | 0.98 | 81 | 21.4 (13.0 / 5.5 / 2.9) |
| pi5-six | 2 | 13.8 | 13.8 (Airspeed_Tape) | 13.8 (TurnCoordinator) | 92-94 | 0.98 | 88 | 19.0-19.2 (13.3-13.6 / 2.8 / 2.8) |
| pi5-attrib-1win | 1 | 21.4 | 21.2 (Airspeed_Tape) | - | 62 | 0.98 | 84 | 21.4 (13.5 / 4.8 / 3.1) |

## pi5-attrib-1win: GUI-thread time by cost

Busy 976 ms/s, SVS 21.35 frames/s, so 45.7 ms of GUI-thread time per SVS frame. Keys sum to 975.7 ms/s; unexplained 0.0 ms/s. GUI CPU 844 ms/s, of it 20.0 ms/s outside any event. Idle 24 ms/s. FIX drains 19.1/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 192.8 (192.8) | 19.8% | 9.03 | 124.5 | 68.3 | 21.4 | 9.03 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 144.1 (144.1) | 14.8% | 6.75 | 134.4 | 9.8 | 40.4 | 3.57 | Qt |
| 3 | paint: HSI | 109.3 (109.3) | 11.2% | 5.12 | 68.7 | 40.6 | 21.2 | 5.15 | ours |
| 4 | SVS GL draw (paint_frame) | 81.4 (81.4) | 8.3% | 3.81 | 76.1 | 5.4 | 21.4 | 3.81 | ours |
| 5 | paint: AI | 78.4 (78.4) | 8.0% | 3.67 | 77.7 | 0.7 | 21.4 | 3.67 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 66.0 (66.0) | 6.8% | 3.09 | 64.1 | 2.0 | 21.4 | 3.09 | ours |
| 7 | paint: MovingMap | 64.1 (64.1) | 6.6% | 3.00 | 53.2 | 10.9 | 9.8 | 6.50 | ours |
| 8 | paint: Altimeter_Tape | 37.8 (37.8) | 3.9% | 1.77 | 35.0 | 2.8 | 21.2 | 1.78 | ours |
| 9 | paint: Airspeed_Tape | 31.8 (31.8) | 3.3% | 1.49 | 29.5 | 2.3 | 21.2 | 1.50 | ours |
| 10 | paint: Alt_Trend_Tape | 31.1 (31.1) | 3.2% | 1.45 | 27.7 | 3.4 | 21.2 | 1.46 | ours |
| 11 | paint: NumericalDisplay | 25.3 (25.3) | 2.6% | 1.19 | 22.6 | 2.7 | 42.4 | 0.60 | ours |
| 12 | paint: FlightPlan | 20.6 (20.6) | 2.1% | 0.97 | 20.1 | 0.5 | 5.5 | 3.73 | ours |
| 13 | paint: NumericalScrollDisplay | 19.5 (19.5) | 2.0% | 0.91 | 19.3 | 0.2 | 42.4 | 0.46 | ours |
| 14 | AI frame step (pose sample, SVS camera) | 18.2 (18.2) | 1.9% | 0.85 | 18.1 | 0.1 | 21.4 | 0.85 | ours |
| 15 | queued calls (signals across threads) | 15.9 (15.9) | 1.6% | 0.75 | 15.7 | 0.2 | 575.9 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 15.4 (15.4) | 1.6% | 0.72 | 15.1 | 0.4 | 21.2 | 0.73 | ours |
| 17 | timers | 11.5 (11.5) | 1.2% | 0.54 | 10.6 | 0.8 | 319.2 | 0.04 | ours |
| 18 | paint: AltSelBox | 10.1 (10.1) | 1.0% | 0.47 | 9.8 | 0.3 | 21.2 | 0.48 | ours |
| 19 | paint: Screen | 1.1 (1.1) | 0.1% | 0.05 | 0.8 | 0.2 | 26.8 | 0.04 | ours |
| 20 | probe's own timers | 0.8 (0.8) | 0.1% | 0.04 | 0.8 | 0.0 | 21.4 | 0.04 | probe |

### pi5-attrib-1win: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 21.2 | 5.15 | 2.1 | 10% | 19.1 |
| AI | 21.4 | 3.67 | 2.2 | 10% | 19.1 |
| MovingMap | 9.8 | 6.50 | 0.0 | 0% | 19.1 |
| Altimeter_Tape | 21.2 | 1.78 | 2.1 | 10% | 19.1 |
| Airspeed_Tape | 21.2 | 1.50 | 2.1 | 10% | 19.1 |
| Alt_Trend_Tape | 21.2 | 1.46 | 2.1 | 10% | 19.1 |
| NumericalDisplay | 42.4 | 0.60 | 4.2 | 10% | 19.1 |
| FlightPlan | 5.5 | 3.73 | 0.0 | 0% | 19.1 |
| NumericalScrollDisplay | 42.4 | 0.46 | 4.2 | 10% | 19.1 |
| DescribedInstrument | 21.2 | 0.73 | 2.1 | 10% | 19.1 |
| AltSelBox | 21.2 | 0.48 | 2.1 | 10% | 19.1 |
| Screen | 26.8 | 0.04 | 2.1 | 8% | 19.1 |


## Frame rates

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| beelink-1win | 2 | 30.2 | 28.5-29.0 (Airspeed_Tape) | - | 41-42 | 0.78 | 72 | 11.8 (8.8 / 1.3 / 1.6) |
| beelink-six | 2 | 23.4-23.8 | 23.1-23.3 (Airspeed_Tape) | 18.8-19.0 (TurnCoordinator) | 57 | 0.96-0.97 | 87 | 12.8 (9.7 / 1.4 / 1.7) |
| beelink-attrib-1win | 1 | 30.2 | 28.7 (Airspeed_Tape) | - | 42 | 0.79 | 74 | 11.8 (8.8 / 1.3 / 1.7) |

## beelink-attrib-1win: GUI-thread time by cost

Busy 786 ms/s, SVS 30.24 frames/s, so 26.0 ms of GUI-thread time per SVS frame. Keys sum to 786.3 ms/s; unexplained 0.0 ms/s. GUI CPU 738 ms/s, of it 24.1 ms/s outside any event. Idle 214 ms/s. FIX drains 21.4/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 113.0 (113.0) | 14.4% | 3.74 | 102.7 | 10.3 | 57.0 | 1.98 | Qt |
| 2 | SVS GL draw (paint_frame) | 100.8 (100.8) | 12.8% | 3.33 | 94.3 | 6.5 | 30.2 | 3.33 | ours |
| 3 | paint: HSI | 89.3 (89.3) | 11.4% | 2.95 | 58.7 | 30.6 | 28.7 | 3.11 | ours |
| 4 | GL compose + swap, window EFIS | 75.2 (75.2) | 9.6% | 2.49 | 74.0 | 1.2 | 30.2 | 2.49 | Qt + driver |
| 5 | paint: MovingMap | 64.9 (64.9) | 8.3% | 2.15 | 62.1 | 2.8 | 10.0 | 6.49 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 60.4 (60.4) | 7.7% | 2.00 | 58.9 | 1.5 | 30.2 | 2.00 | ours |
| 7 | paint: AI | 59.7 (59.7) | 7.6% | 1.97 | 59.4 | 0.3 | 30.2 | 1.97 | ours |
| 8 | paint: Altimeter_Tape | 31.8 (31.8) | 4.0% | 1.05 | 28.5 | 3.4 | 28.7 | 1.11 | ours |
| 9 | paint: Airspeed_Tape | 26.7 (26.7) | 3.4% | 0.88 | 23.8 | 2.9 | 28.7 | 0.93 | ours |
| 10 | paint: Alt_Trend_Tape | 25.9 (25.9) | 3.3% | 0.86 | 23.8 | 2.1 | 28.7 | 0.90 | ours |
| 11 | paint: NumericalDisplay | 25.0 (25.0) | 3.2% | 0.83 | 19.2 | 5.8 | 57.4 | 0.44 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 20.7 (20.7) | 2.6% | 0.69 | 20.6 | 0.1 | 30.2 | 0.69 | ours |
| 13 | queued calls (signals across threads) | 18.6 (18.6) | 2.4% | 0.61 | 16.4 | 2.2 | 625.9 | 0.03 | ours |
| 14 | paint: FlightPlan | 17.8 (17.8) | 2.3% | 0.59 | 17.4 | 0.4 | 5.8 | 3.07 | ours |
| 15 | paint: NumericalScrollDisplay | 16.6 (16.6) | 2.1% | 0.55 | 16.0 | 0.7 | 57.4 | 0.29 | ours |
| 16 | timers | 14.0 (14.0) | 1.8% | 0.46 | 13.7 | 0.3 | 416.6 | 0.03 | ours |
| 17 | paint: DescribedInstrument | 12.9 (12.9) | 1.6% | 0.43 | 12.8 | 0.1 | 28.7 | 0.45 | ours |
| 18 | paint: AltSelBox | 10.2 (10.2) | 1.3% | 0.34 | 9.3 | 0.9 | 28.7 | 0.35 | ours |
| 19 | probe's own timers | 1.4 (1.4) | 0.2% | 0.05 | 1.3 | 0.1 | 41.4 | 0.03 | probe |
| 20 | paint: Screen | 0.9 (0.9) | 0.1% | 0.03 | 1.1 | -0.1 | 34.5 | 0.03 | ours |

### beelink-attrib-1win: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 28.7 | 3.11 | 7.4 | 26% | 21.4 |
| MovingMap | 10.0 | 6.49 | 0.0 | 0% | 21.4 |
| AI | 30.2 | 1.97 | 8.8 | 29% | 21.4 |
| Altimeter_Tape | 28.7 | 1.11 | 7.4 | 26% | 21.4 |
| Airspeed_Tape | 28.7 | 0.93 | 7.4 | 26% | 21.4 |
| Alt_Trend_Tape | 28.7 | 0.90 | 7.4 | 26% | 21.4 |
| NumericalDisplay | 57.4 | 0.44 | 14.8 | 26% | 21.4 |
| FlightPlan | 5.8 | 3.07 | 0.0 | 1% | 21.4 |
| NumericalScrollDisplay | 57.4 | 0.29 | 14.8 | 26% | 21.4 |
| DescribedInstrument | 28.7 | 0.45 | 7.4 | 26% | 21.4 |
| AltSelBox | 28.7 | 0.35 | 7.4 | 26% | 21.4 |
| Screen | 34.5 | 0.03 | 7.4 | 21% | 21.4 |
