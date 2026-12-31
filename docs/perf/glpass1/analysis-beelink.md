# GLPASS1 analysis

Built by `analyze.py` from `runs`.

## The comparison

SVS/s and GUI busy from the plain runs (each repeat listed). Every ms/s from the attributed runs (mean of the repeats). "Gauges" is the paint rows of Altimeter_Tape, Airspeed_Tape, Alt_Trend_Tape, HSI, DescribedInstrument, NumericalDisplay, NumericalScrollDisplay, AltSelBox; in gl and img they run inside the AI's paint, which is charged only its own exclusive time.

| Row | dev | gl | img |
|---|---|---|---|
| SVS /s, plain runs | 30.3, 30.3 | 30.2, 30.2 | 30.3, 30.3 |
| GUI busy, plain runs | 0.76, 0.77 | 0.79, 0.79 | 0.74, 0.75 |
| GUI CPU %, plain runs | 71, 71 | 75, 75 | 69, 70 |
| SVS /s, attributed runs | 30.3 | 30.1 | 30.3 |
| Compose + swap ms/s | 75.8 | 41.8 | 47.0 |
| Compose + swap CPU ms/s | 73.6 | 41.1 | 42.6 |
| Composes /s | 30.3 | 30.1 | 30.3 |
| ms a compose | 2.50 | 1.39 | 1.55 |
| Window flush outside paint and compose ms/s | 111.9 | 64.0 | 62.2 |
| Gauges' paints ms/s | 235.5 | 290.3 | 201.1 |
| Screen (parent) paint ms/s | 1.0 | 0.5 | 0.5 |
| AI paint ms/s (exclusive; holds the gl/img draw calls) | 59.2 | 115.6 | 132.2 |
| SVS GL draw ms/s | 91.4 | 93.6 | 98.0 |
| Moving map paint ms/s | 62.6 | 61.3 | 63.9 |
| **Compose + gauges + Screen + AI ms/s** | 371.6 | 448.2 | 380.7 |
| Busy ms/s (attributed) | 771 | 807 | 754 |
| GUI CPU ms/s (attributed) | 725 | 772 | 713 |
| **Busy ms per SVS frame** | 25.5 | 26.8 | 24.9 |

## The gauges, per class (attributed runs: ms/s, paints/s)

| Class | dev | gl | img |
|---|---|---|---|
| Altimeter_Tape | 31.5 ms/s, 28.7/s | 41.7 ms/s, 43.9/s | 30.8 ms/s, 43.0/s |
| Airspeed_Tape | 26.6 ms/s, 28.7/s | 33.8 ms/s, 43.9/s | 26.2 ms/s, 41.7/s |
| Alt_Trend_Tape | 26.0 ms/s, 28.7/s | 32.8 ms/s, 43.9/s | 7.2 ms/s, 21.4/s |
| HSI | 88.1 ms/s, 28.7/s | 104.3 ms/s, 43.9/s | 71.1 ms/s, 34.0/s |
| DescribedInstrument | 12.9 ms/s, 28.7/s | 13.9 ms/s, 43.9/s | 10.2 ms/s, 33.6/s |
| NumericalDisplay | 24.0 ms/s, 57.4/s | 27.3 ms/s, 87.9/s | 27.6 ms/s, 84.7/s |
| NumericalScrollDisplay | 16.4 ms/s, 57.4/s | 26.3 ms/s, 60.2/s | 17.4 ms/s, 56.3/s |
| AltSelBox | 10.1 ms/s, 28.7/s | 10.3 ms/s, 43.9/s | 10.5 ms/s, 43.0/s |

## Every compose's uploaded box (comptime runs, 60 s)

| Box | dev: composes, CPU ms each | gl: composes, CPU ms each | img: composes, CPU ms each |
|---|---|---|---|
| AI rect + right column | 862, 2.78 | 826, 2.76 | 870, 2.76 |
| AI rect only | 855, 2.53 | 0, - | 0, - |
| none (no upload) | 98, 0.40 | 986, 0.28 | 944, 0.30 |
| all | 1815, 2.53 (wall 2.66) | 1812, 1.41 (wall 1.47) | 1814, 1.48 (wall 1.61) |

## glpass.py's own counters (whole run, warm-up included)

| Run | Gauges taken over | AI paints | GL-pass draws | Gauge renders | Image redraws / reuses | Forwarded updates | Raster paints swallowed |
|---|---|---|---|---|---|---|---|
| beelink-1win-gl-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3850 | 3810 | 19050 | 0 / 0 | 32496 | 24752 |
| beelink-1win-gl-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3850 | 3817 | 19085 | 0 / 0 | 31833 | 25032 |
| beelink-1win-img-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3857 | 3823 | 19115 | 12870 / 6245 | 31901 | 24850 |
| beelink-1win-img-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3853 | 3813 | 19065 | 12862 / 6203 | 31987 | 25354 |
| beelink-attrib-gl-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3830 | 3793 | 18965 | 0 / 0 | 32049 | 24906 |
| beelink-attrib-gl-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3826 | 3788 | 18940 | 0 / 0 | 32229 | 23786 |
| beelink-attrib-img-r1 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3840 | 3804 | 19020 | 12806 / 6214 | 31757 | 25074 |
| beelink-attrib-img-r2 | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3841 | 3807 | 19035 | 13041 / 5994 | 32450 | 25004 |
| beelink-comptime-gl | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3840 | 3804 | 19020 | 0 / 0 | 32565 | 24262 |
| beelink-comptime-img | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3851 | 3821 | 19105 | 12989 / 6116 | 32228 | 25368 |
| beelink-grab-dev | - | 192 | 0 | 0 | 0 / 0 | 0 | 0 |
| beelink-grab-gl | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3547 | 3533 | 17665 | 0 / 0 | 13919 | 10332 |
| beelink-grab-img | Altimeter_Tape, Airspeed_Tape, HSI, Alt_Trend_Tape, DescribedInstrument | 3272 | 3257 | 16285 | 5503 / 10782 | 12749 | 10052 |

## FRAME1's full tables

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| beelink-1win-dev | 2 | 30.3 | 28.8-29.0 (Airspeed_Tape) | - | 39 | 0.76-0.77 | 71 | 11.8-12.2 (8.8-9.1 / 1.4 / 1.7) |
| beelink-1win-gl | 2 | 30.2 | 44.4 (Airspeed_Tape) | - | 41-42 | 0.79 | 75 | 11.1 (14.5 / 0.7 / -4.1) |
| beelink-1win-img | 2 | 30.3 | 33.7-34.3 (HSI) | - | 41 | 0.74-0.75 | 69-70 | 10.1 (11.8-11.9 / 0.7 / -2.6) |
| beelink-attrib-dev | 2 | 30.2 | 28.7 (Airspeed_Tape) | - | 40-41 | 0.77 | 72 | 11.5-12.1 (8.5-8.9 / 1.3 / 1.7-1.8) |
| beelink-attrib-gl | 2 | 30.1 | 43.6-44.2 (Airspeed_Tape) | - | 43-44 | 0.81 | 77 | 11.4 (14.9 / 0.7 / -4.2) |
| beelink-attrib-img | 2 | 30.2 | 33.8-34.2 (HSI) | - | 41-44 | 0.75-0.76 | 71-72 | 10.2-10.4 (11.9-12.2 / 0.7 / -2.5) |

### attrib-dev: GUI-thread time by cost

Busy 771 ms/s, SVS 30.26 frames/s, so 25.5 ms of GUI-thread time per SVS frame. Keys sum to 771.4 ms/s; unexplained 0.0 ms/s. GUI CPU 725 ms/s, of it 24.4 ms/s outside any event. Idle 229 ms/s. FIX drains 21.3/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 111.9 (111.8-112.0) | 14.5% | 3.70 | 101.9 | 10.0 | 55.6 | 2.01 | Qt |
| 2 | SVS GL draw (paint_frame) | 91.4 (89.2-93.7) | 11.9% | 3.02 | 85.2 | 6.2 | 30.3 | 3.02 | ours |
| 3 | paint: HSI | 88.1 (87.9-88.3) | 11.4% | 2.91 | 58.3 | 29.9 | 28.7 | 3.07 | ours |
| 4 | GL compose + swap, window EFIS | 75.8 (75.4-76.2) | 9.8% | 2.50 | 73.6 | 2.2 | 30.3 | 2.50 | Qt + driver |
| 5 | paint: MovingMap | 62.6 (62.3-62.9) | 8.1% | 2.07 | 60.0 | 2.6 | 10.0 | 6.26 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 60.4 (60.1-60.6) | 7.8% | 2.00 | 59.3 | 1.1 | 30.3 | 2.00 | ours |
| 7 | paint: AI | 59.2 (59.1-59.4) | 7.7% | 1.96 | 58.9 | 0.4 | 30.3 | 1.96 | ours |
| 8 | paint: Altimeter_Tape | 31.5 (31.4-31.6) | 4.1% | 1.04 | 28.2 | 3.3 | 28.7 | 1.10 | ours |
| 9 | paint: Airspeed_Tape | 26.6 (26.6) | 3.5% | 0.88 | 23.6 | 3.0 | 28.7 | 0.93 | ours |
| 10 | paint: Alt_Trend_Tape | 26.0 (25.9) | 3.4% | 0.86 | 23.7 | 2.2 | 28.7 | 0.90 | ours |
| 11 | paint: NumericalDisplay | 24.0 (24.0) | 3.1% | 0.79 | 19.0 | 5.1 | 57.4 | 0.42 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.4 (21.0-21.7) | 2.8% | 0.71 | 21.2 | 0.2 | 30.3 | 0.71 | ours |
| 13 | queued calls (signals across threads) | 18.0 (17.6-18.4) | 2.3% | 0.60 | 15.7 | 2.3 | 602.4 | 0.03 | ours |
| 14 | paint: FlightPlan | 17.9 (17.9) | 2.3% | 0.59 | 17.6 | 0.3 | 5.9 | 3.04 | ours |
| 15 | paint: NumericalScrollDisplay | 16.4 (16.3) | 2.1% | 0.54 | 15.8 | 0.5 | 57.4 | 0.28 | ours |
| 16 | timers | 14.7 (14.5-14.8) | 1.9% | 0.48 | 14.0 | 0.6 | 419.3 | 0.03 | ours |
| 17 | paint: DescribedInstrument | 12.9 (12.8-13.0) | 1.7% | 0.43 | 12.8 | 0.0 | 28.7 | 0.45 | ours |
| 18 | paint: AltSelBox | 10.1 (10.0-10.1) | 1.3% | 0.33 | 9.2 | 0.8 | 28.7 | 0.35 | ours |
| 19 | probe's own timers | 1.2 (1.2) | 0.2% | 0.04 | 1.2 | -0.0 | 42.4 | 0.03 | probe |
| 20 | paint: Screen | 1.0 (0.9) | 0.1% | 0.03 | 1.1 | -0.1 | 34.6 | 0.03 | ours |

### attrib-dev: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| HSI | 28.7 | 3.07 | 7.6 | 26% | 21.3 |
| MovingMap | 10.0 | 6.26 | 0.0 | 0% | 21.3 |
| AI | 30.3 | 1.96 | 9.0 | 30% | 21.3 |
| Altimeter_Tape | 28.7 | 1.10 | 7.6 | 26% | 21.3 |
| Airspeed_Tape | 28.7 | 0.93 | 7.6 | 26% | 21.3 |
| Alt_Trend_Tape | 28.7 | 0.90 | 7.6 | 26% | 21.3 |
| NumericalDisplay | 57.4 | 0.42 | 15.2 | 26% | 21.3 |
| FlightPlan | 5.9 | 3.04 | 0.0 | 0% | 21.3 |
| NumericalScrollDisplay | 57.4 | 0.28 | 15.2 | 26% | 21.3 |
| DescribedInstrument | 28.7 | 0.45 | 7.6 | 26% | 21.3 |
| AltSelBox | 28.7 | 0.35 | 7.6 | 26% | 21.3 |
| Screen | 34.6 | 0.03 | 7.6 | 22% | 21.3 |

### attrib-gl: GUI-thread time by cost

Busy 807 ms/s, SVS 30.11 frames/s, so 26.8 ms of GUI-thread time per SVS frame. Keys sum to 807.2 ms/s; unexplained 0.0 ms/s. GUI CPU 772 ms/s, of it 26.7 ms/s outside any event. Idle 193 ms/s. FIX drains 21.1/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: AI | 115.6 (115.2-116.0) | 14.3% | 3.84 | 113.8 | 1.8 | 30.1 | 3.84 | ours |
| 2 | paint: HSI | 104.3 (104.2-104.5) | 12.9% | 3.46 | 78.7 | 25.6 | 43.9 | 2.37 | ours |
| 3 | SVS GL draw (paint_frame) | 93.6 (92.0-95.3) | 11.6% | 3.11 | 88.1 | 5.5 | 30.1 | 3.11 | ours |
| 4 | window flush outside paint and swap, window EFIS | 64.0 (62.5-65.5) | 7.9% | 2.13 | 57.5 | 6.5 | 59.8 | 1.07 | Qt |
| 5 | FIX value updates (FIXCOAL1 drain, slots run inside) | 63.1 (61.6-64.5) | 7.8% | 2.09 | 62.0 | 1.1 | 30.1 | 2.09 | ours |
| 6 | paint: MovingMap | 61.3 (60.2-62.3) | 7.6% | 2.03 | 58.3 | 3.0 | 10.0 | 6.13 | ours |
| 7 | GL compose + swap, window EFIS | 41.8 (41.7-41.8) | 5.2% | 1.39 | 41.1 | 0.6 | 30.1 | 1.39 | Qt + driver |
| 8 | paint: Altimeter_Tape | 41.7 (41.4-41.9) | 5.2% | 1.38 | 37.9 | 3.8 | 43.9 | 0.95 | ours |
| 9 | paint: Airspeed_Tape | 33.8 (33.7-33.9) | 4.2% | 1.12 | 30.5 | 3.3 | 43.9 | 0.77 | ours |
| 10 | paint: Alt_Trend_Tape | 32.8 (32.5-33.0) | 4.1% | 1.09 | 31.9 | 0.8 | 43.9 | 0.75 | ours |
| 11 | paint: NumericalDisplay | 27.3 (27.1-27.4) | 3.4% | 0.91 | 22.9 | 4.3 | 87.9 | 0.31 | ours |
| 12 | paint: NumericalScrollDisplay | 26.3 (26.2-26.4) | 3.3% | 0.87 | 24.7 | 1.6 | 60.2 | 0.44 | ours |
| 13 | queued calls (signals across threads) | 22.8 (22.5-23.1) | 2.8% | 0.76 | 19.7 | 3.1 | 828.8 | 0.03 | ours |
| 14 | AI frame step (pose sample, SVS camera) | 20.1 (19.9-20.2) | 2.5% | 0.67 | 19.9 | 0.1 | 30.1 | 0.67 | ours |
| 15 | paint: FlightPlan | 16.3 (16.3) | 2.0% | 0.54 | 16.1 | 0.2 | 5.7 | 2.84 | ours |
| 16 | timers | 16.3 (15.9-16.6) | 2.0% | 0.54 | 15.7 | 0.6 | 528.7 | 0.03 | ours |
| 17 | paint: DescribedInstrument | 13.9 (13.8) | 1.7% | 0.46 | 13.8 | 0.1 | 43.9 | 0.32 | ours |
| 18 | paint: AltSelBox | 10.3 (10.2-10.4) | 1.3% | 0.34 | 10.3 | -0.0 | 43.9 | 0.23 | ours |
| 19 | probe's own timers | 1.2 (1.2) | 0.2% | 0.04 | 1.2 | 0.0 | 42.9 | 0.03 | probe |
| 20 | paint: Screen | 0.5 (0.5) | 0.1% | 0.02 | 0.6 | -0.0 | 19.6 | 0.03 | ours |

### attrib-gl: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| AI | 30.1 | 3.84 | 9.0 | 30% | 21.1 |
| HSI | 43.9 | 2.37 | 22.8 | 52% | 21.1 |
| MovingMap | 10.0 | 6.13 | 0.0 | 0% | 21.1 |
| Altimeter_Tape | 43.9 | 0.95 | 22.8 | 52% | 21.1 |
| Airspeed_Tape | 43.9 | 0.77 | 22.8 | 52% | 21.1 |
| Alt_Trend_Tape | 43.9 | 0.75 | 22.8 | 52% | 21.1 |
| NumericalDisplay | 87.9 | 0.31 | 45.6 | 52% | 21.1 |
| NumericalScrollDisplay | 60.2 | 0.44 | 17.9 | 30% | 21.1 |
| FlightPlan | 5.7 | 2.84 | 0.0 | 1% | 21.1 |
| DescribedInstrument | 43.9 | 0.32 | 22.8 | 52% | 21.1 |
| AltSelBox | 43.9 | 0.23 | 22.8 | 52% | 21.1 |
| Screen | 19.6 | 0.03 | 0.7 | 4% | 21.1 |

### attrib-img: GUI-thread time by cost

Busy 754 ms/s, SVS 30.26 frames/s, so 24.9 ms of GUI-thread time per SVS frame. Keys sum to 754.2 ms/s; unexplained 0.0 ms/s. GUI CPU 713 ms/s, of it 29.2 ms/s outside any event. Idle 246 ms/s. FIX drains 21.0/s. Mean of 2 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | paint: AI | 132.2 (131.2-133.2) | 17.5% | 4.37 | 130.7 | 1.5 | 30.3 | 4.37 | ours |
| 2 | SVS GL draw (paint_frame) | 98.0 (95.8-100.3) | 13.0% | 3.24 | 91.7 | 6.3 | 30.3 | 3.24 | ours |
| 3 | paint: HSI | 71.1 (70.2-71.9) | 9.4% | 2.35 | 43.4 | 27.7 | 34.0 | 2.09 | ours |
| 4 | FIX value updates (FIXCOAL1 drain, slots run inside) | 68.2 (68.1-68.2) | 9.0% | 2.25 | 66.8 | 1.4 | 30.3 | 2.25 | ours |
| 5 | paint: MovingMap | 63.9 (62.7-65.0) | 8.5% | 2.11 | 61.0 | 2.8 | 10.0 | 6.39 | ours |
| 6 | window flush outside paint and swap, window EFIS | 62.2 (61.2-63.2) | 8.3% | 2.06 | 56.2 | 6.0 | 60.5 | 1.03 | Qt |
| 7 | GL compose + swap, window EFIS | 47.0 (45.0-48.9) | 6.2% | 1.55 | 42.6 | 4.4 | 30.3 | 1.55 | Qt + driver |
| 8 | paint: Altimeter_Tape | 30.8 (30.5-31.2) | 4.1% | 1.02 | 27.8 | 3.1 | 43.0 | 0.72 | ours |
| 9 | paint: NumericalDisplay | 27.6 (27.1-28.2) | 3.7% | 0.91 | 20.5 | 7.1 | 84.7 | 0.33 | ours |
| 10 | paint: Airspeed_Tape | 26.2 (25.9-26.4) | 3.5% | 0.86 | 23.0 | 3.2 | 41.7 | 0.63 | ours |
| 11 | queued calls (signals across threads) | 23.2 (22.1-24.3) | 3.1% | 0.77 | 20.1 | 3.1 | 821.6 | 0.03 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.3 (21.3) | 2.8% | 0.71 | 21.1 | 0.2 | 30.3 | 0.71 | ours |
| 13 | timers | 17.4 (17.4-17.5) | 2.3% | 0.58 | 17.0 | 0.4 | 554.1 | 0.03 | ours |
| 14 | paint: NumericalScrollDisplay | 17.4 (17.1-17.8) | 2.3% | 0.58 | 16.2 | 1.3 | 56.3 | 0.31 | ours |
| 15 | paint: FlightPlan | 17.4 (17.3-17.6) | 2.3% | 0.58 | 17.2 | 0.3 | 5.9 | 2.97 | ours |
| 16 | paint: AltSelBox | 10.5 (10.4) | 1.4% | 0.35 | 9.6 | 0.8 | 43.0 | 0.24 | ours |
| 17 | paint: DescribedInstrument | 10.2 (10.0-10.4) | 1.3% | 0.34 | 10.1 | 0.1 | 33.6 | 0.30 | ours |
| 18 | paint: Alt_Trend_Tape | 7.2 (7.2-7.3) | 1.0% | 0.24 | 6.8 | 0.4 | 21.4 | 0.34 | ours |
| 19 | probe's own timers | 1.3 (1.3-1.4) | 0.2% | 0.04 | 1.3 | 0.0 | 47.9 | 0.03 | probe |
| 20 | paint: Screen | 0.5 (0.5) | 0.1% | 0.02 | 0.6 | -0.0 | 20.0 | 0.03 | ours |

### attrib-img: widgets

| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint | Share of its paints | FIX drains/s |
|---|---|---|---|---|---|
| AI | 30.3 | 4.37 | 9.2 | 30% | 21.0 |
| HSI | 34.0 | 2.09 | 13.6 | 40% | 21.0 |
| MovingMap | 10.0 | 6.39 | 0.0 | 0% | 21.0 |
| Altimeter_Tape | 43.0 | 0.72 | 22.0 | 51% | 21.0 |
| NumericalDisplay | 84.7 | 0.33 | 42.9 | 51% | 21.0 |
| Airspeed_Tape | 41.7 | 0.63 | 20.9 | 50% | 21.0 |
| NumericalScrollDisplay | 56.3 | 0.31 | 15.0 | 27% | 21.0 |
| FlightPlan | 5.9 | 2.97 | 0.0 | 1% | 21.0 |
| AltSelBox | 43.0 | 0.24 | 22.0 | 51% | 21.0 |
| DescribedInstrument | 33.6 | 0.30 | 13.2 | 39% | 21.0 |
| Alt_Trend_Tape | 21.4 | 0.34 | 6.2 | 29% | 21.0 |
| Screen | 20.0 | 0.03 | 1.2 | 6% | 21.0 |
