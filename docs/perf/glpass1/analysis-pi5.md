# GLPASS1 analysis

Built by `analyze.py` from `runs`.

## The comparison

SVS/s and GUI busy from the plain runs (each repeat listed). Every ms/s from the attributed runs (mean of the repeats). "Gauges" is the paint rows of Altimeter_Tape, Airspeed_Tape, Alt_Trend_Tape, HSI, DescribedInstrument, NumericalDisplay, NumericalScrollDisplay, AltSelBox; in gl and img they run inside the AI's paint, which is charged only its own exclusive time.

| Row | dev | gl | img | off |
|---|---|---|---|---|
| SVS /s, plain runs | 21.0, 21.2 | 19.1, 19.1 | 21.1, 21.2 | 21.5 |
| GUI busy, plain runs | 0.98, 0.98 | 0.98, 0.98 | 0.98, 0.97 | 0.98 |
| GUI CPU %, plain runs | 85, 84 | 89, 89 | 81, 82 | 83 |
| SVS /s, attributed runs | 21.2 | 19.0 | 20.9 | - |
| Compose + swap ms/s | 184.6 | 85.6 | 163.6 | - |
| Compose + swap CPU ms/s | 123.7 | 78.4 | 82.9 | - |
| Composes /s | 21.2 | 19.0 | 20.9 | - |
| ms a compose | 8.69 | 4.52 | 7.84 | - |
| Window flush outside paint and compose ms/s | 144.5 | 97.6 | 93.2 | - |
| Gauges' paints ms/s | 278.6 | 363.5 | 237.5 | - |
| Screen (parent) paint ms/s | 1.1 | 0.7 | 0.7 | - |
| AI paint ms/s (exclusive; holds the gl/img draw calls) | 78.5 | 132.3 | 165.8 | - |
| SVS GL draw ms/s | 89.4 | 77.3 | 90.9 | - |
| Moving map paint ms/s | 64.8 | 68.2 | 66.6 | - |
| **Compose + gauges + Screen + AI ms/s** | 542.8 | 582.1 | 567.5 | - |
| Busy ms/s (attributed) | 975 | 970 | 969 | - |
| GUI CPU ms/s (attributed) | 848 | 891 | 831 | - |
| **Busy ms per SVS frame** | 45.9 | 51.2 | 46.4 | - |

## The gauges, per class (attributed runs: ms/s, paints/s)

| Class | dev | gl | img | off |
|---|---|---|---|---|
| Altimeter_Tape | 38.1 ms/s, 21.1/s | 40.5 ms/s, 32.0/s | 32.5 ms/s, 33.8/s | - |
| Airspeed_Tape | 31.7 ms/s, 21.1/s | 35.0 ms/s, 32.0/s | 28.1 ms/s, 33.6/s | - |
| Alt_Trend_Tape | 30.6 ms/s, 21.1/s | 58.3 ms/s, 32.0/s | 10.5 ms/s, 20.7/s | - |
| HSI | 107.7 ms/s, 21.1/s | 140.9 ms/s, 32.0/s | 96.1 ms/s, 31.9/s | - |
| DescribedInstrument | 15.2 ms/s, 21.1/s | 16.5 ms/s, 32.0/s | 13.9 ms/s, 31.9/s | - |
| NumericalDisplay | 25.7 ms/s, 42.2/s | 30.6 ms/s, 63.9/s | 27.5 ms/s, 67.5/s | - |
| NumericalScrollDisplay | 19.7 ms/s, 42.2/s | 28.7 ms/s, 37.9/s | 19.3 ms/s, 41.2/s | - |
| AltSelBox | 10.0 ms/s, 21.1/s | 12.9 ms/s, 32.0/s | 9.4 ms/s, 33.8/s | - |

## Every compose's uploaded box (comptime runs, 60 s)

| Box | dev: composes, CPU ms each | gl: composes, CPU ms each | img: composes, CPU ms each |
|---|---|---|---|
| AI rect + right column | 772, 5.86 | 786, 5.77 | 776, 5.98 |
| AI rect only | 496, 5.43 | 0, - | 0, - |
| none (no upload) | 23, 0.40 | 367, 0.53 | 503, 0.48 |
| all | 1291, 5.60 (wall 8.33) | 1153, 4.10 (wall 4.62) | 1279, 3.82 (wall 8.22) |

## glpass.py's own counters (whole run, warm-up included)

| Run | Gauges taken over | AI paints | GL-pass draws | Gauge renders | Image redraws / reuses | Forwarded updates | Raster paints swallowed |
|---|---|---|---|---|---|---|---|
| pi5-1win-gl-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2369 | 2346 | 11730 | 0 / 0 | 28464 | 22316 |
| pi5-1win-gl-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2373 | 2351 | 11755 | 0 / 0 | 28133 | 22456 |
| pi5-1win-img-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2659 | 2640 | 13200 | 10886 / 2314 | 30538 | 22512 |
| pi5-1win-img-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2661 | 2638 | 13190 | 10838 / 2352 | 30269 | 22904 |
| pi5-1win-off-r1 | - | 2777 | 0 | 0 | 0 / 0 | 0 | 0 |
| pi5-attrib-gl-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2356 | 2339 | 11695 | 0 / 0 | 28415 | 22470 |
| pi5-attrib-gl-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2331 | 2313 | 11565 | 0 / 0 | 28012 | 22554 |
| pi5-attrib-img-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2611 | 2594 | 12970 | 10687 / 2283 | 29912 | 22750 |
| pi5-attrib-img-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2633 | 2614 | 13070 | 10770 / 2300 | 30220 | 23100 |
| pi5-comptime-gl | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2369 | 2345 | 11725 | 0 / 0 | 28353 | 22876 |
| pi5-comptime-img | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2643 | 2621 | 13105 | 10756 / 2349 | 30096 | 22540 |
| pi5-grab-gl | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 2992 | 2983 | 14915 | 0 / 0 | 13496 | 9842 |
| pi5-grab-img | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3169 | 3161 | 15805 | 5623 / 10182 | 13886 | 9814 |

## FRAME1's full tables

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| pi5-1win-dev | 2 | 21.0-21.2 | 20.9-21.0 (Airspeed_Tape) | - | 63-66 | 0.98 | 84-85 | 21.8-22.0 (14.1-14.2 / 4.4-4.7 / 3.0-3.4) |
| pi5-1win-gl | 2 | 19.1 | 31.9-32.1 (Airspeed_Tape) | - | 73 | 0.98 | 89 | 23.1 (28.9-29.0 / 2.3 / -8.2) |
| pi5-1win-img | 2 | 21.1 | 31.7 (HSI) | - | 65 | 0.97-0.98 | 81 | 20.9 (20.6-20.8 / 4.2-4.5 / -4.2) |
| pi5-1win-off | 1 | 21.5 | 21.2 (Airspeed_Tape) | - | 61 | 0.98 | 83 | 21.7 (13.7 / 5.0 / 3.0) |
| pi5-attrib-dev | 2 | 21.2-21.3 | 21.0-21.2 (Airspeed_Tape) | - | 63 | 0.97 | 85 | 21.4-21.7 (13.8 / 4.4-4.8 / 3.1) |
| pi5-attrib-gl | 2 | 18.8-19.1 | 32.0 (Airspeed_Tape) | - | 72-75 | 0.97 | 89 | 23.0-23.3 (28.6-28.9 / 2.3 / -8.0) |
| pi5-attrib-img | 2 | 20.7-21.0 | 31.6-32.1 (HSI) | - | 66-69 | 0.97 | 83 | 20.9-21.2 (20.8-21.1 / 4.1 / -4.0) |

### attrib-dev: GUI-thread time by cost

Busy 975 ms/s, SVS 21.25 frames/s, so 45.9 ms of GUI-thread time per SVS frame. Keys sum to 974.6 ms/s; unexplained 0.0 ms/s. GUI CPU 848 ms/s, of it 20.5 ms/s outside any event. Idle 25 ms/s. FIX drains 19.1/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 184.6 (177.6-191.5) | 18.9% | 8.69 | 123.7 | 60.9 | 21.2 | 8.69 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 144.5 (143.9-145.0) | 14.8% | 6.80 | 134.4 | 10.1 | 40.0 | 3.61 | Qt |
| 3 | paint: HSI | 107.7 (105.8-109.5) | 11.0% | 5.07 | 67.0 | 40.6 | 21.1 | 5.10 | ours |
| 4 | SVS GL draw (paint_frame) | 89.4 (89.1-89.7) | 9.2% | 4.21 | 83.1 | 6.3 | 21.2 | 4.21 | ours |
| 5 | paint: AI | 78.5 (78.4-78.6) | 8.1% | 3.69 | 76.9 | 1.6 | 21.2 | 3.69 | ours |
| 6 | paint: MovingMap | 64.8 (63.7-65.9) | 6.6% | 3.05 | 54.1 | 10.7 | 9.9 | 6.55 | ours |
| 7 | FIX value updates (FIXCOAL1 drain, slots run inside) | 64.5 (63.7-65.4) | 6.6% | 3.04 | 62.9 | 1.6 | 21.2 | 3.04 | ours |
| 8 | paint: Altimeter_Tape | 38.1 (37.6-38.5) | 3.9% | 1.79 | 35.1 | 3.0 | 21.1 | 1.80 | ours |
| 9 | paint: Airspeed_Tape | 31.7 (31.7) | 3.3% | 1.49 | 29.3 | 2.4 | 21.1 | 1.50 | ours |
| 10 | paint: Alt_Trend_Tape | 30.6 (30.3-31.0) | 3.1% | 1.44 | 27.2 | 3.4 | 21.1 | 1.45 | ours |
| 11 | paint: NumericalDisplay | 25.7 (25.7) | 2.6% | 1.21 | 22.8 | 3.0 | 42.2 | 0.61 | ours |
| 12 | paint: FlightPlan | 20.4 (19.8-21.0) | 2.1% | 0.96 | 19.9 | 0.5 | 5.5 | 3.69 | ours |
| 13 | paint: NumericalScrollDisplay | 19.7 (19.5-19.8) | 2.0% | 0.93 | 19.3 | 0.4 | 42.2 | 0.47 | ours |
| 14 | AI frame step (pose sample, SVS camera) | 18.0 (17.9-18.2) | 1.9% | 0.85 | 18.0 | 0.1 | 21.2 | 0.85 | ours |
| 15 | queued calls (signals across threads) | 17.6 (17.4-17.9) | 1.8% | 0.83 | 17.2 | 0.5 | 615.7 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 15.2 (15.1-15.3) | 1.6% | 0.71 | 14.8 | 0.4 | 21.1 | 0.72 | ours |
| 17 | timers | 11.6 (11.2-11.9) | 1.2% | 0.54 | 10.6 | 1.0 | 317.3 | 0.04 | ours |
| 18 | paint: AltSelBox | 10.0 (10.0) | 1.0% | 0.47 | 9.7 | 0.2 | 21.1 | 0.47 | ours |
| 19 | paint: Screen | 1.1 (1.0-1.1) | 0.1% | 0.05 | 0.8 | 0.2 | 26.6 | 0.04 | ours |
| 20 | probe's own timers | 0.7 (0.7) | 0.1% | 0.03 | 0.7 | 0.0 | 21.3 | 0.03 | probe |

### attrib-dev: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 21.1 | 5.10 | 2.0 | 10% | 19.1 |
| AI | 21.2 | 3.69 | 2.2 | 10% | 19.1 |
| MovingMap | 9.9 | 6.55 | 0.0 | 0% | 19.1 |
| Altimeter_Tape | 21.1 | 1.80 | 2.0 | 10% | 19.1 |
| Airspeed_Tape | 21.1 | 1.50 | 2.0 | 10% | 19.1 |
| Alt_Trend_Tape | 21.1 | 1.45 | 2.0 | 10% | 19.1 |
| NumericalDisplay | 42.2 | 0.61 | 4.1 | 10% | 19.1 |
| FlightPlan | 5.5 | 3.69 | 0.0 | 0% | 19.1 |
| NumericalScrollDisplay | 42.2 | 0.47 | 4.1 | 10% | 19.1 |
| DescribedInstrument | 21.1 | 0.72 | 2.0 | 10% | 19.1 |
| AltSelBox | 21.1 | 0.47 | 2.0 | 10% | 19.1 |
| Screen | 26.6 | 0.04 | 2.0 | 8% | 19.1 |

### attrib-gl: GUI-thread time by cost

Busy 970 ms/s, SVS 18.95 frames/s, so 51.2 ms of GUI-thread time per SVS frame. Keys sum to 970.4 ms/s; unexplained 0.0 ms/s. GUI CPU 891 ms/s, of it 23.9 ms/s outside any event. Idle 30 ms/s. FIX drains 17.8/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: HSI | 140.9 (139.5-142.2) | 14.5% | 7.43 | 98.2 | 42.7 | 32.0 | 4.41 | ours |
| 2 | paint: AI | 132.3 (132.1-132.5) | 13.6% | 6.98 | 129.6 | 2.7 | 19.0 | 6.98 | ours |
| 3 | window flush outside paint and swap, window EFIS | 97.6 (97.3-98.0) | 10.1% | 5.15 | 90.3 | 7.3 | 36.6 | 2.66 | Qt |
| 4 | GL compose + swap, window EFIS | 85.6 (84.8-86.4) | 8.8% | 4.52 | 78.4 | 7.2 | 19.0 | 4.52 | Qt + driver |
| 5 | SVS GL draw (paint_frame) | 77.3 (77.0-77.5) | 8.0% | 4.08 | 71.9 | 5.4 | 19.0 | 4.08 | ours |
| 6 | paint: MovingMap | 68.2 (67.3-69.1) | 7.0% | 3.60 | 56.9 | 11.3 | 9.9 | 6.87 | ours |
| 7 | FIX value updates (FIXCOAL1 drain, slots run inside) | 68.1 (67.7-68.6) | 7.0% | 3.60 | 65.5 | 2.7 | 18.9 | 3.60 | ours |
| 8 | paint: Alt_Trend_Tape | 58.3 (57.5-59.2) | 6.0% | 3.08 | 49.8 | 8.6 | 32.0 | 1.82 | ours |
| 9 | paint: Altimeter_Tape | 40.5 (40.3-40.8) | 4.2% | 2.14 | 38.3 | 2.2 | 32.0 | 1.27 | ours |
| 10 | paint: Airspeed_Tape | 35.0 (34.9-35.1) | 3.6% | 1.85 | 32.5 | 2.5 | 32.0 | 1.09 | ours |
| 11 | paint: NumericalDisplay | 30.6 (30.5-30.8) | 3.2% | 1.62 | 26.7 | 4.0 | 63.9 | 0.48 | ours |
| 12 | paint: NumericalScrollDisplay | 28.7 (28.6-28.9) | 3.0% | 1.52 | 27.4 | 1.3 | 37.9 | 0.76 | ours |
| 13 | queued calls (signals across threads) | 24.3 (24.3) | 2.5% | 1.28 | 22.8 | 1.5 | 810.1 | 0.03 | ours |
| 14 | paint: FlightPlan | 21.2 (21.0-21.4) | 2.2% | 1.12 | 20.7 | 0.5 | 5.6 | 3.77 | ours |
| 15 | paint: DescribedInstrument | 16.5 (16.1-16.9) | 1.7% | 0.87 | 14.4 | 2.1 | 32.0 | 0.52 | ours |
| 16 | AI frame step (pose sample, SVS camera) | 15.9 (15.8-16.0) | 1.6% | 0.84 | 15.8 | 0.1 | 18.9 | 0.84 | ours |
| 17 | timers | 14.5 (14.4-14.6) | 1.5% | 0.76 | 13.4 | 1.1 | 378.3 | 0.04 | ours |
| 18 | paint: AltSelBox | 12.9 (12.8) | 1.3% | 0.68 | 12.9 | -0.1 | 32.0 | 0.40 | ours |
| 19 | probe's own timers | 0.8 (0.8) | 0.1% | 0.04 | 0.7 | 0.0 | 19.1 | 0.04 | probe |
| 20 | paint: Screen | 0.7 (0.7) | 0.1% | 0.04 | 0.6 | 0.1 | 18.6 | 0.04 | ours |

### attrib-gl: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 32.0 | 4.41 | 14.2 | 44% | 17.8 |
| AI | 19.0 | 6.98 | 1.1 | 6% | 17.8 |
| MovingMap | 9.9 | 6.87 | 0.0 | 0% | 17.8 |
| Alt_Trend_Tape | 32.0 | 1.82 | 14.2 | 44% | 17.8 |
| Altimeter_Tape | 32.0 | 1.27 | 14.2 | 44% | 17.8 |
| Airspeed_Tape | 32.0 | 1.09 | 14.2 | 44% | 17.8 |
| NumericalDisplay | 63.9 | 0.48 | 28.3 | 44% | 17.8 |
| NumericalScrollDisplay | 37.9 | 0.76 | 2.3 | 6% | 17.8 |
| FlightPlan | 5.6 | 3.77 | 0.0 | 0% | 17.8 |
| DescribedInstrument | 32.0 | 0.52 | 14.2 | 44% | 17.8 |
| AltSelBox | 32.0 | 0.40 | 14.2 | 44% | 17.8 |
| Screen | 18.6 | 0.04 | 0.1 | 0% | 17.8 |

### attrib-img: GUI-thread time by cost

Busy 969 ms/s, SVS 20.86 frames/s, so 46.4 ms of GUI-thread time per SVS frame. Keys sum to 968.7 ms/s; unexplained 0.0 ms/s. GUI CPU 831 ms/s, of it 24.9 ms/s outside any event. Idle 31 ms/s. FIX drains 18.9/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: AI | 165.8 (164.4-167.1) | 17.1% | 7.95 | 162.2 | 3.6 | 20.9 | 7.95 | ours |
| 2 | GL compose + swap, window EFIS | 163.6 (162.2-164.9) | 16.9% | 7.84 | 82.9 | 80.7 | 20.9 | 7.84 | Qt + driver |
| 3 | paint: HSI | 96.1 (96.0-96.2) | 9.9% | 4.61 | 59.5 | 36.6 | 31.9 | 3.02 | ours |
| 4 | window flush outside paint and swap, window EFIS | 93.2 (92.5-94.0) | 9.6% | 4.47 | 86.3 | 7.0 | 40.0 | 2.33 | Qt |
| 5 | SVS GL draw (paint_frame) | 90.9 (89.2-92.7) | 9.4% | 4.36 | 83.7 | 7.2 | 20.9 | 4.36 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 70.7 (70.7-70.8) | 7.3% | 3.39 | 68.5 | 2.3 | 20.9 | 3.39 | ours |
| 7 | paint: MovingMap | 66.6 (66.1-67.0) | 6.9% | 3.19 | 55.9 | 10.7 | 9.9 | 6.73 | ours |
| 8 | paint: Altimeter_Tape | 32.5 (32.4-32.6) | 3.4% | 1.56 | 30.0 | 2.5 | 33.8 | 0.96 | ours |
| 9 | paint: Airspeed_Tape | 28.1 (28.1) | 2.9% | 1.35 | 25.5 | 2.6 | 33.6 | 0.84 | ours |
| 10 | paint: NumericalDisplay | 27.5 (27.3-27.7) | 2.8% | 1.32 | 22.7 | 4.8 | 67.5 | 0.41 | ours |
| 11 | queued calls (signals across threads) | 23.9 (23.1-24.7) | 2.5% | 1.15 | 23.1 | 0.8 | 840.1 | 0.03 | ours |
| 12 | paint: FlightPlan | 21.7 (21.5-22.0) | 2.2% | 1.04 | 21.3 | 0.4 | 5.7 | 3.81 | ours |
| 13 | paint: NumericalScrollDisplay | 19.3 (19.2-19.4) | 2.0% | 0.93 | 18.5 | 0.8 | 41.2 | 0.47 | ours |
| 14 | AI frame step (pose sample, SVS camera) | 18.3 (18.2-18.4) | 1.9% | 0.88 | 18.2 | 0.1 | 20.8 | 0.88 | ours |
| 15 | timers | 14.6 (14.5-14.8) | 1.5% | 0.70 | 13.9 | 0.8 | 411.2 | 0.04 | ours |
| 16 | paint: DescribedInstrument | 13.9 (13.8) | 1.4% | 0.67 | 13.4 | 0.5 | 31.9 | 0.44 | ours |
| 17 | paint: Alt_Trend_Tape | 10.5 (10.3-10.8) | 1.1% | 0.51 | 10.0 | 0.5 | 20.7 | 0.51 | ours |
| 18 | paint: AltSelBox | 9.4 (9.4) | 1.0% | 0.45 | 9.3 | 0.1 | 33.8 | 0.28 | ours |
| 19 | probe's own timers | 0.7 (0.7) | 0.1% | 0.03 | 0.7 | 0.0 | 20.9 | 0.03 | probe |
| 20 | paint: Screen | 0.7 (0.7) | 0.1% | 0.03 | 0.6 | 0.1 | 18.9 | 0.04 | ours |

### attrib-img: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| AI | 20.9 | 7.95 | 2.0 | 9% | 18.9 |
| HSI | 31.9 | 3.02 | 13.0 | 41% | 18.9 |
| MovingMap | 9.9 | 6.73 | 0.0 | 0% | 18.9 |
| Altimeter_Tape | 33.8 | 0.96 | 14.9 | 44% | 18.9 |
| Airspeed_Tape | 33.6 | 0.84 | 14.7 | 44% | 18.9 |
| NumericalDisplay | 67.5 | 0.41 | 29.7 | 44% | 18.9 |
| FlightPlan | 5.7 | 3.81 | 0.0 | 0% | 18.9 |
| NumericalScrollDisplay | 41.2 | 0.47 | 3.4 | 8% | 18.9 |
| DescribedInstrument | 31.9 | 0.44 | 13.0 | 41% | 18.9 |
| Alt_Trend_Tape | 20.7 | 0.51 | 5.6 | 27% | 18.9 |
| AltSelBox | 33.8 | 0.28 | 14.9 | 44% | 18.9 |
| Screen | 18.9 | 0.04 | 0.1 | 1% | 18.9 |
