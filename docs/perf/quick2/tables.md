# QUICK2 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`. Repeats as min-max.

## pi5: the main window, the HSI drawn each way

| Main window's HSI | Runs | SVS /s | HSI updates /s | Slowest main air data /s | Main window flushes /s | GUI busy | GUI CPU % | GPU render % | Display server GPU % | Process CPU % | Temp C | Throttled samples | System CPU % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today: the HSI a widget | 3 | 21.2-25.0 | 20.9-24.5 | 20.9-24.5 (Airspeed_Tape) | 38.5-44.6 | 0.98 | 89 | 75-89 | 0 | 110-111 | 67.5-78.9 | 0%-1% | 34 |
| QQuickWidget | 3 | 22.3-25.3 | 17.3-19.3 | 17.3-19.3 (HSI) | 39.8-44.7 | 0.98 | 89-90 | 82-94 | 0 | 102-104 | 73.8-79.2 | 0%-2% | 33 |
| QQuickWidget, WA_AlwaysStackOnTop | 2 | 24.5-25.0 | 18.7-19.1 | 18.7-19.1 (HSI) | 43.5-44.4 | 0.98 | 90 | 93 | 0 | 104 | 77.0-78.2 | 0% | 32-33 |
| window container (QQuickView, render thread) | 3 | 19.8-22.4 | 16.7-18.8 | 16.7-18.8 (HSI) | 36.4-41.2 | 0.97-0.98 | 85-86 | 75-84 | 17-19 | 100-102 | 76.0-78.5 | 0% | 32-33 |
| control: HSI hidden, nothing drawn | 2 | 26.0-26.1 | - | 25.2-25.4 (Airspeed_Tape) | 45.5-45.6 | 0.98 | 86-87 | 95-96 | 0 | 100 | 78.0-78.3 | 0% | 32 |

## beelink: the main window, the HSI drawn each way

| Main window's HSI | Runs | SVS /s | HSI updates /s | Slowest main air data /s | Main window flushes /s | GUI busy | GUI CPU % | GPU render % | Display server GPU % | Process CPU % | Temp C | Throttled samples | System CPU % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today: the HSI a widget | 2 | 30.3 | 28.8-29.1 | 28.8-29.1 (Airspeed_Tape) | 55.2-57.3 | 0.73-0.74 | 68 | 40-41 | 3-4 | 85-86 | 59.3-59.9 | 0% | 28-29 |
| QQuickWidget | 2 | 30.3 | 20.3-20.4 | 20.3-20.4 (HSI) | 56.1-57.5 | 0.68-0.69 | 66 | 42 | 4 | 77-78 | 59.8-60.8 | 0% | 26-27 |
| QQuickWidget, WA_AlwaysStackOnTop | 2 | 30.2-30.3 | 20.4 | 20.4 (HSI) | 57.3-57.8 | 0.68 | 65-66 | 41-42 | 4 | 77-78 | 60.2-60.5 | 0% | 26 |
| window container (QQuickView, render thread) | 2 | 30.3 | 20.1-20.2 | 20.1-20.2 (HSI) | 54.0-54.2 | 0.68-0.69 | 65-66 | 39 | 4 | 79 | 60.9-61.5 | 0% | 27 |
| control: HSI hidden, nothing drawn | 2 | 30.3 | - | 28.6-28.9 (Airspeed_Tape) | 56.0-56.8 | 0.65-0.66 | 63-64 | 41 | 4 | 75-76 | 60.1 | 0% | 25-27 |

## GUI-thread time (attribution runs)

The HSI's own keys: its widget paint, or the view pass and the Qt Quick surface's events (a QQuickWidget's render, a container's polish and sync).

| Bench | Main window's HSI | GUI busy ms/s | SVS /s | busy ms per SVS frame | HSI's own keys ms/s | of it | HSI updates /s | ms per HSI update |
|---|---|---|---|---|---|---|---|---|
| pi5 | window container (QQuickView, render thread) | 970 | 22.3 | 43.6 | 23.7 | quick2:view HSI 18.9, event:UpdateRequest 4.7 | 18.7 | 1.26 |
| pi5 | control: HSI hidden, nothing drawn | 970 | 26.1 | 37.2 | 0.0 | - | - | - |
| pi5 | QQuickWidget | 970 | 24.6 | 39.4 | 31.6 | quick2:view HSI 18.1, timer:QQuickWidget 12.5, paint:QQuickWidget 1.0 | 19.1 | 1.65 |
| pi5 | QQuickWidget, WA_AlwaysStackOnTop | 970 | 24.9 | 38.9 | 31.4 | quick2:view HSI 17.7, timer:QQuickWidget 12.7, paint:QQuickWidget 1.0 | 18.9 | 1.66 |
| pi5 | today: the HSI a widget | 970 | 24.1 | 40.3 | 101.0 | paint:HSI 101.0 | 23.6 | 4.28 |
| beelink | window container (QQuickView, render thread) | 680 | 30.3 | 22.5 | 19.5 | quick2:view HSI 15.8, event:UpdateRequest 3.7 | 20.3 | 0.96 |
| beelink | control: HSI hidden, nothing drawn | 660 | 30.3 | 21.8 | 0.0 | - | - | - |
| beelink | QQuickWidget | 690 | 30.3 | 22.8 | 26.6 | quick2:view HSI 15.5, timer:QQuickWidget 10.5, paint:QQuickWidget 0.5 | 20.4 | 1.30 |
| beelink | QQuickWidget, WA_AlwaysStackOnTop | 680 | 30.3 | 22.4 | 26.6 | quick2:view HSI 15.6, timer:QQuickWidget 10.5, paint:QQuickWidget 0.5 | 20.3 | 1.31 |
| beelink | today: the HSI a widget | 730 | 30.3 | 24.1 | 81.2 | paint:HSI 81.2 | 28.8 | 2.82 |

## The views' own counts

Syncs: view passes (after each FIX drain and on flag wakes). Changes: passes that set a property. Frames: the container's QQuickView frames presented.

| Run | Syncs /s | Changes /s | Container frames /s |
|---|---|---|---|
| pi5-attrib-con | 38.2 | 18.7 | 18.3 |
| pi5-attrib-qw | 39.0 | 19.1 | 0.0 |
| pi5-attrib-qwt | 38.7 | 18.9 | 0.0 |
| pi5-cap-con | 37.0 | 18.0 | 17.8 |
| pi5-cap-menu-con | 36.6 | 17.8 | 17.6 |
| pi5-cap-menu-qwt | 38.2 | 18.7 | 0.0 |
| pi5-cap-qw | 38.7 | 19.0 | 0.0 |
| pi5-cap-qwt | 34.9 | 17.1 | 0.0 |
| pi5-capns-con | 33.9 | 16.7 | 16.4 |
| pi5-capns-qw | 35.3 | 17.3 | 0.0 |
| pi5-con-r1 | 37.9 | 18.7 | 18.2 |
| pi5-con-r2 | 38.2 | 18.8 | 18.3 |
| pi5-qw-r1 | 38.5 | 19.1 | 0.0 |
| pi5-qw-r2 | 39.2 | 19.3 | 0.0 |
| pi5-qwt-r1 | 38.5 | 18.7 | 0.0 |
| pi5-qwt-r2 | 39.2 | 19.1 | 0.0 |
| beelink-attrib-con | 42.9 | 20.3 | 20.3 |
| beelink-attrib-qw | 43.3 | 20.4 | 0.0 |
| beelink-attrib-qwt | 43.2 | 20.3 | 0.0 |
| beelink-cap-con | 40.4 | 19.2 | 19.1 |
| beelink-cap-menu-con | 44.6 | 18.8 | 18.8 |
| beelink-cap-menu-qwt | 44.3 | 18.9 | 0.0 |
| beelink-cap-qw | 40.5 | 18.8 | 0.0 |
| beelink-cap-qwt | 39.7 | 18.8 | 0.0 |
| beelink-con-r1 | 43.3 | 20.2 | 20.1 |
| beelink-con-r2 | 43.0 | 20.1 | 20.1 |
| beelink-qw-r1 | 43.6 | 20.4 | 0.0 |
| beelink-qw-r2 | 43.2 | 20.3 | 0.0 |
| beelink-qwt-r1 | 43.0 | 20.4 | 0.0 |
| beelink-qwt-r2 | 43.4 | 20.4 | 0.0 |

## FRAME1's frame-rate table, every run

| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms | GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |
|---|---|---|---|---|---|---|---|---|
| pi5-attrib-con | 1 | 22.3 | 18.7 (HSI) | - | 60 | 0.97 | 87 | 20.0 (11.9 / 5.1 / 3.1) |
| pi5-attrib-hide | 1 | 26.1 | 25.0 (Airspeed_Tape) | - | 54 | 0.97 | 88 | 18.5 (11.3 / 4.4 / 2.9) |
| pi5-attrib-qw | 1 | 24.6 | 19.1 (HSI) | - | 58 | 0.97 | 91 | 18.6 (11.6 / 3.9 / 3.1) |
| pi5-attrib-qwt | 1 | 24.9 | 18.9 (HSI) | - | 58 | 0.97 | 91 | 18.5 (11.6 / 3.9 / 3.0) |
| pi5-attrib-w | 1 | 24.1 | 23.6 (Airspeed_Tape) | - | 59 | 0.97 | 90 | 19.8 (13.6 / 3.1 / 3.1) |
| pi5-capns-con | 1 | 19.8 | 16.7 (HSI) | - | 66 | 0.98 | 86 | 20.6 (12.9 / 4.7 / 3.0) |
| pi5-capns-qw | 1 | 22.3 | 17.3 (HSI) | - | 62 | 0.98 | 89 | 18.7 (11.7 / 4.0 / 3.0) |
| pi5-capns-w | 1 | 21.2 | 20.9 (Airspeed_Tape) | - | 63 | 0.98 | 89 | 20.2 (14.2 / 3.0 / 3.0) |
| pi5-con | 2 | 22.2-22.4 | 18.7-18.8 (HSI) | - | 60-62 | 0.97 | 85 | 20.2 (11.8-12.0 / 5.3-5.5 / 3.0) |
| pi5-hide | 2 | 26.0-26.1 | 25.2-25.4 (Airspeed_Tape) | - | 53 | 0.98 | 86 | 18.9 (11.2-11.4 / 4.7-4.9 / 2.8) |
| pi5-qw | 2 | 25.1-25.3 | 19.1-19.3 (HSI) | - | 55 | 0.98 | 90 | 18.6 (11.3-11.6 / 4.1-4.3 / 2.9) |
| pi5-qwt | 2 | 24.5-25.0 | 18.7-19.1 (HSI) | - | 57-59 | 0.98 | 90 | 18.6-19.0 (11.6-11.8 / 4.1-4.4 / 2.8) |
| pi5-w | 2 | 24.3-25.0 | 23.6-24.5 (Airspeed_Tape) | - | 56-58 | 0.98 | 89 | 19.4-19.8 (13.3-13.6 / 3.2 / 2.9-3.0) |
| beelink-attrib-con | 1 | 30.3 | 20.3 (HSI) | - | 35 | 0.68 | 67 | 9.6 (6.7 / 1.3 / 1.5) |
| beelink-attrib-hide | 1 | 30.3 | 28.9 (Airspeed_Tape) | - | 35 | 0.66 | 64 | 9.3 (6.5 / 1.3 / 1.5) |
| beelink-attrib-qw | 1 | 30.3 | 20.4 (HSI) | - | 35 | 0.69 | 67 | 9.4 (6.5 / 1.3 / 1.6) |
| beelink-attrib-qwt | 1 | 30.3 | 20.3 (HSI) | - | 35 | 0.68 | 67 | 9.4 (6.6 / 1.3 / 1.5) |
| beelink-attrib-w | 1 | 30.3 | 28.8 (Airspeed_Tape) | - | 38 | 0.73 | 69 | 11.4 (8.3 / 1.4 / 1.7) |
| beelink-con | 2 | 30.3 | 20.1-20.2 (HSI) | - | 34 | 0.68 | 65 | 10.0 (7.1 / 1.4 / 1.5) |
| beelink-hide | 2 | 30.3 | 28.6-28.9 (Airspeed_Tape) | - | 34 | 0.65-0.66 | 63 | 9.5 (6.7 / 1.3 / 1.4) |
| beelink-qw | 2 | 30.3 | 20.3 (HSI) | - | 34-35 | 0.68 | 66 | 9.4-9.6 (6.6 / 1.3 / 1.5) |
| beelink-qwt | 2 | 30.2 | 20.4 (HSI) | - | 34 | 0.68 | 65 | 9.2 (6.5 / 1.3 / 1.4) |
| beelink-w | 2 | 30.3 | 28.8-29.1 (Airspeed_Tape) | - | 38 | 0.73-0.74 | 68 | 10.8-11.3 (7.9-8.3 / 1.3 / 1.5) |

## pi5-attrib-con: GUI-thread time by cost

Busy 967 ms/s, SVS 22.27 frames/s, so 43.4 ms of GUI-thread time per SVS frame. Keys sum to 966.8 ms/s; unexplained 0.0 ms/s. GUI CPU 865 ms/s, of it 26.9 ms/s outside any event. Idle 33 ms/s. FIX drains 19.0/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 207.5 (207.5) | 21.5% | 9.32 | 129.0 | 78.5 | 22.3 | 9.32 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 148.7 (148.7) | 15.4% | 6.68 | 139.8 | 8.9 | 41.0 | 3.63 | Qt |
| 3 | SVS GL draw (paint_frame) | 91.3 (91.3) | 9.4% | 4.10 | 84.1 | 7.2 | 22.3 | 4.10 | ours |
| 4 | paint: AI | 88.2 (88.2) | 9.1% | 3.96 | 87.1 | 1.1 | 22.3 | 3.96 | ours |
| 5 | FIX value updates (FIXCOAL1 drain, slots run inside) | 67.8 (67.8) | 7.0% | 3.04 | 65.7 | 2.1 | 22.3 | 3.04 | ours |
| 6 | paint: MovingMap | 65.2 (65.2) | 6.7% | 2.93 | 54.5 | 10.8 | 9.8 | 6.62 | ours |
| 7 | paint: Altimeter_Tape | 44.5 (44.5) | 4.6% | 2.00 | 41.2 | 3.3 | 22.0 | 2.02 | ours |
| 8 | paint: Airspeed_Tape | 38.0 (38.0) | 3.9% | 1.70 | 35.2 | 2.8 | 22.0 | 1.72 | ours |
| 9 | paint: Alt_Trend_Tape | 32.8 (32.8) | 3.4% | 1.47 | 30.3 | 2.6 | 22.0 | 1.49 | ours |
| 10 | paint: NumericalDisplay | 29.8 (29.8) | 3.1% | 1.34 | 26.2 | 3.6 | 44.1 | 0.68 | ours |
| 11 | paint: NumericalScrollDisplay | 23.0 (23.0) | 2.4% | 1.03 | 22.4 | 0.7 | 44.1 | 0.52 | ours |
| 12 | queued calls (signals across threads) | 20.0 (20.0) | 2.1% | 0.90 | 19.2 | 0.9 | 666.2 | 0.03 | ours |
| 13 | AI frame step (pose sample, SVS camera) | 19.6 (19.6) | 2.0% | 0.88 | 19.5 | 0.1 | 22.3 | 0.88 | ours |
| 14 | paint: FlightPlan | 19.6 (19.6) | 2.0% | 0.88 | 19.1 | 0.5 | 5.6 | 3.48 | ours |
| 15 | Qt Quick view: read the controller, set changed properties, HSI | 18.9 (18.9) | 2.0% | 0.85 | 19.1 | -0.1 | 38.2 | 0.50 | ours |
| 16 | paint: DescribedInstrument | 16.8 (16.8) | 1.7% | 0.75 | 16.4 | 0.4 | 22.0 | 0.76 | ours |
| 17 | timers | 13.9 (13.9) | 1.4% | 0.62 | 12.7 | 1.2 | 334.9 | 0.04 | ours |
| 18 | paint: AltSelBox | 12.4 (12.4) | 1.3% | 0.56 | 12.0 | 0.4 | 22.0 | 0.56 | ours |
| 19 | container's QQuickView: polish and sync (GUI thread waits on the render thread) | 4.7 (4.7) | 0.5% | 0.21 | 1.7 | 3.0 | 18.3 | 0.26 | Qt |
| 20 | other Qt events | 1.3 (1.3) | 0.1% | 0.06 | 1.3 | -0.0 | 45.6 | 0.03 | Qt |
| 21 | paint: Screen | 1.0 (1.0) | 0.1% | 0.04 | 0.8 | 0.2 | 27.7 | 0.04 | ours |
| 22 | paint: QWidget | 0.9 (0.9) | 0.1% | 0.04 | 0.6 | 0.3 | 22.0 | 0.04 | ours |
| 23 | probe's own timers | 0.9 (0.9) | 0.1% | 0.04 | 0.8 | 0.1 | 22.4 | 0.04 | probe |

## pi5-attrib-hide: GUI-thread time by cost

Busy 968 ms/s, SVS 26.10 frames/s, so 37.1 ms of GUI-thread time per SVS frame. Keys sum to 967.5 ms/s; unexplained 0.0 ms/s. GUI CPU 879 ms/s, of it 22.8 ms/s outside any event. Idle 32 ms/s. FIX drains 19.6/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 201.2 (201.2) | 20.8% | 7.71 | 135.3 | 65.9 | 26.1 | 7.71 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 155.1 (155.1) | 16.0% | 5.94 | 145.8 | 9.4 | 45.9 | 3.38 | Qt |
| 3 | SVS GL draw (paint_frame) | 100.5 (100.5) | 10.4% | 3.85 | 93.8 | 6.7 | 26.1 | 3.85 | ours |
| 4 | paint: AI | 97.3 (97.3) | 10.1% | 3.73 | 96.1 | 1.3 | 26.1 | 3.73 | ours |
| 5 | paint: MovingMap | 66.6 (66.6) | 6.9% | 2.55 | 55.6 | 11.0 | 9.9 | 6.69 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 66.4 (66.4) | 6.9% | 2.55 | 65.2 | 1.2 | 26.1 | 2.55 | ours |
| 7 | paint: Altimeter_Tape | 47.7 (47.7) | 4.9% | 1.83 | 43.7 | 4.0 | 25.0 | 1.90 | ours |
| 8 | paint: Airspeed_Tape | 39.0 (39.0) | 4.0% | 1.49 | 36.1 | 2.9 | 25.0 | 1.56 | ours |
| 9 | paint: Alt_Trend_Tape | 35.2 (35.2) | 3.6% | 1.35 | 32.4 | 2.8 | 25.0 | 1.41 | ours |
| 10 | paint: NumericalDisplay | 31.0 (31.0) | 3.2% | 1.19 | 27.5 | 3.5 | 50.1 | 0.62 | ours |
| 11 | paint: NumericalScrollDisplay | 23.8 (23.8) | 2.5% | 0.91 | 23.4 | 0.4 | 50.1 | 0.47 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.5 (21.5) | 2.2% | 0.82 | 21.5 | 0.1 | 26.1 | 0.82 | ours |
| 13 | paint: FlightPlan | 19.8 (19.8) | 2.0% | 0.76 | 19.3 | 0.5 | 5.7 | 3.46 | ours |
| 14 | paint: DescribedInstrument | 18.4 (18.4) | 1.9% | 0.70 | 17.9 | 0.4 | 25.0 | 0.73 | ours |
| 15 | queued calls (signals across threads) | 17.4 (17.4) | 1.8% | 0.67 | 17.0 | 0.4 | 635.2 | 0.03 | ours |
| 16 | paint: AltSelBox | 12.7 (12.7) | 1.3% | 0.49 | 12.3 | 0.4 | 25.0 | 0.51 | ours |
| 17 | timers | 11.6 (11.6) | 1.2% | 0.44 | 11.3 | 0.3 | 357.1 | 0.03 | ours |
| 18 | paint: Screen | 1.1 (1.1) | 0.1% | 0.04 | 0.9 | 0.2 | 30.7 | 0.03 | ours |
| 19 | probe's own timers | 0.8 (0.8) | 0.1% | 0.03 | 0.8 | 0.0 | 26.4 | 0.03 | probe |

## pi5-attrib-qw: GUI-thread time by cost

Busy 969 ms/s, SVS 24.63 frames/s, so 39.3 ms of GUI-thread time per SVS frame. Keys sum to 968.8 ms/s; unexplained 0.0 ms/s. GUI CPU 913 ms/s, of it 24.5 ms/s outside any event. Idle 31 ms/s. FIX drains 19.5/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 171.7 (171.7) | 17.7% | 6.97 | 139.7 | 31.9 | 24.6 | 6.97 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 158.7 (158.7) | 16.4% | 6.44 | 149.6 | 9.1 | 43.9 | 3.62 | Qt |
| 3 | SVS GL draw (paint_frame) | 99.2 (99.2) | 10.2% | 4.03 | 91.1 | 8.1 | 24.6 | 4.03 | ours |
| 4 | paint: AI | 93.9 (93.9) | 9.7% | 3.81 | 91.8 | 2.1 | 24.6 | 3.81 | ours |
| 5 | FIX value updates (FIXCOAL1 drain, slots run inside) | 67.0 (67.0) | 6.9% | 2.72 | 65.4 | 1.6 | 24.6 | 2.72 | ours |
| 6 | paint: MovingMap | 66.4 (66.4) | 6.9% | 2.70 | 55.7 | 10.7 | 10.0 | 6.67 | ours |
| 7 | paint: Altimeter_Tape | 47.7 (47.7) | 4.9% | 1.93 | 44.2 | 3.5 | 24.2 | 1.97 | ours |
| 8 | paint: Airspeed_Tape | 38.3 (38.3) | 4.0% | 1.55 | 35.4 | 2.9 | 24.2 | 1.58 | ours |
| 9 | paint: Alt_Trend_Tape | 34.1 (34.1) | 3.5% | 1.38 | 31.3 | 2.8 | 24.2 | 1.41 | ours |
| 10 | paint: NumericalDisplay | 31.2 (31.2) | 3.2% | 1.27 | 27.5 | 3.8 | 48.3 | 0.65 | ours |
| 11 | paint: NumericalScrollDisplay | 23.9 (23.9) | 2.5% | 0.97 | 23.4 | 0.5 | 48.3 | 0.49 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.0 (21.0) | 2.2% | 0.85 | 20.9 | 0.1 | 24.6 | 0.85 | ours |
| 13 | paint: FlightPlan | 19.9 (19.9) | 2.1% | 0.81 | 19.4 | 0.6 | 5.6 | 3.57 | ours |
| 14 | Qt Quick view: read the controller, set changed properties, HSI | 18.1 (18.1) | 1.9% | 0.74 | 18.2 | -0.1 | 39.0 | 0.46 | ours |
| 15 | queued calls (signals across threads) | 17.8 (17.8) | 1.8% | 0.72 | 17.1 | 0.8 | 615.9 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 17.7 (17.7) | 1.8% | 0.72 | 17.4 | 0.3 | 24.2 | 0.73 | ours |
| 17 | timers | 13.1 (13.1) | 1.4% | 0.53 | 12.3 | 0.9 | 341.9 | 0.04 | ours |
| 18 | paint: AltSelBox | 12.6 (12.6) | 1.3% | 0.51 | 12.3 | 0.3 | 24.2 | 0.52 | ours |
| 19 | QQuickWidget: timer:QQuickWidget | 12.5 (12.5) | 1.3% | 0.51 | 12.5 | 0.0 | 16.2 | 0.77 | Qt |
| 20 | other Qt events | 1.1 (1.1) | 0.1% | 0.05 | 1.2 | -0.0 | 46.1 | 0.02 | Qt |
| 21 | paint: Screen | 1.0 (1.0) | 0.1% | 0.04 | 0.8 | 0.1 | 29.7 | 0.03 | ours |
| 22 | QQuickWidget: paint:QQuickWidget | 1.0 (1.0) | 0.1% | 0.04 | 0.7 | 0.3 | 16.2 | 0.06 | Qt |
| 23 | probe's own timers | 0.9 (0.9) | 0.1% | 0.04 | 0.8 | 0.1 | 24.8 | 0.04 | probe |

## pi5-attrib-qwt: GUI-thread time by cost

Busy 968 ms/s, SVS 24.94 frames/s, so 38.8 ms of GUI-thread time per SVS frame. Keys sum to 968.0 ms/s; unexplained 0.0 ms/s. GUI CPU 909 ms/s, of it 25.0 ms/s outside any event. Idle 32 ms/s. FIX drains 19.3/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GL compose + swap, window EFIS | 170.5 (170.5) | 17.6% | 6.84 | 136.8 | 33.7 | 24.9 | 6.84 | Qt + driver |
| 2 | window flush outside paint and swap, window EFIS | 155.5 (155.5) | 16.1% | 6.23 | 145.8 | 9.7 | 44.2 | 3.52 | Qt |
| 3 | SVS GL draw (paint_frame) | 98.9 (98.9) | 10.2% | 3.97 | 91.3 | 7.6 | 24.9 | 3.97 | ours |
| 4 | paint: AI | 95.0 (95.0) | 9.8% | 3.81 | 92.7 | 2.2 | 24.9 | 3.81 | ours |
| 5 | FIX value updates (FIXCOAL1 drain, slots run inside) | 67.1 (67.1) | 6.9% | 2.69 | 65.4 | 1.7 | 24.9 | 2.69 | ours |
| 6 | paint: MovingMap | 65.2 (65.2) | 6.7% | 2.62 | 54.4 | 10.8 | 9.9 | 6.58 | ours |
| 7 | paint: Altimeter_Tape | 47.7 (47.7) | 4.9% | 1.91 | 44.1 | 3.6 | 24.4 | 1.96 | ours |
| 8 | paint: Airspeed_Tape | 39.1 (39.1) | 4.0% | 1.57 | 36.1 | 2.9 | 24.4 | 1.60 | ours |
| 9 | paint: Alt_Trend_Tape | 34.7 (34.7) | 3.6% | 1.39 | 31.9 | 2.8 | 24.4 | 1.42 | ours |
| 10 | paint: NumericalDisplay | 31.5 (31.5) | 3.3% | 1.26 | 27.7 | 3.9 | 48.8 | 0.65 | ours |
| 11 | paint: NumericalScrollDisplay | 24.0 (24.0) | 2.5% | 0.96 | 23.4 | 0.6 | 48.8 | 0.49 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.7 (21.7) | 2.2% | 0.87 | 21.6 | 0.1 | 24.9 | 0.87 | ours |
| 13 | paint: FlightPlan | 20.3 (20.3) | 2.1% | 0.81 | 19.6 | 0.7 | 5.7 | 3.55 | ours |
| 14 | queued calls (signals across threads) | 18.2 (18.2) | 1.9% | 0.73 | 17.2 | 1.0 | 617.5 | 0.03 | ours |
| 15 | paint: DescribedInstrument | 17.8 (17.8) | 1.8% | 0.71 | 17.5 | 0.3 | 24.4 | 0.73 | ours |
| 16 | Qt Quick view: read the controller, set changed properties, HSI | 17.7 (17.7) | 1.8% | 0.71 | 17.8 | -0.1 | 38.7 | 0.46 | ours |
| 17 | timers | 13.6 (13.6) | 1.4% | 0.55 | 12.5 | 1.1 | 344.7 | 0.04 | ours |
| 18 | QQuickWidget: timer:QQuickWidget | 12.7 (12.7) | 1.3% | 0.51 | 12.6 | 0.1 | 16.5 | 0.77 | Qt |
| 19 | paint: AltSelBox | 12.7 (12.7) | 1.3% | 0.51 | 12.4 | 0.3 | 24.4 | 0.52 | ours |
| 20 | other Qt events | 1.2 (1.2) | 0.1% | 0.05 | 1.2 | -0.0 | 46.2 | 0.03 | Qt |
| 21 | paint: Screen | 1.1 (1.1) | 0.1% | 0.04 | 0.9 | 0.2 | 30.1 | 0.04 | ours |
| 22 | QQuickWidget: paint:QQuickWidget | 1.0 (1.0) | 0.1% | 0.04 | 0.6 | 0.4 | 16.5 | 0.06 | Qt |
| 23 | probe's own timers | 1.0 (1.0) | 0.1% | 0.04 | 0.9 | 0.1 | 25.1 | 0.04 | probe |

## pi5-attrib-w: GUI-thread time by cost

Busy 974 ms/s, SVS 24.07 frames/s, so 40.5 ms of GUI-thread time per SVS frame. Keys sum to 974.0 ms/s; unexplained 0.0 ms/s. GUI CPU 897 ms/s, of it 20.5 ms/s outside any event. Idle 26 ms/s. FIX drains 19.4/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 158.0 (158.0) | 16.2% | 6.56 | 146.9 | 11.0 | 43.3 | 3.65 | Qt |
| 2 | GL compose + swap, window EFIS | 133.7 (133.7) | 13.7% | 5.56 | 125.8 | 7.8 | 24.1 | 5.56 | Qt + driver |
| 3 | paint: HSI | 101.8 (101.8) | 10.5% | 4.23 | 61.5 | 40.4 | 23.6 | 4.31 | ours |
| 4 | SVS GL draw (paint_frame) | 93.4 (93.4) | 9.6% | 3.88 | 87.5 | 6.0 | 24.1 | 3.88 | ours |
| 5 | paint: AI | 92.6 (92.6) | 9.5% | 3.85 | 88.1 | 4.4 | 24.1 | 3.85 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 66.2 (66.2) | 6.8% | 2.75 | 64.6 | 1.5 | 24.1 | 2.75 | ours |
| 7 | paint: MovingMap | 61.0 (61.0) | 6.3% | 2.53 | 50.9 | 10.1 | 10.0 | 6.12 | ours |
| 8 | paint: Altimeter_Tape | 47.3 (47.3) | 4.9% | 1.97 | 43.7 | 3.7 | 23.6 | 2.01 | ours |
| 9 | paint: Airspeed_Tape | 36.2 (36.2) | 3.7% | 1.51 | 33.6 | 2.7 | 23.6 | 1.54 | ours |
| 10 | paint: Alt_Trend_Tape | 33.8 (33.8) | 3.5% | 1.40 | 30.1 | 3.6 | 23.6 | 1.43 | ours |
| 11 | paint: NumericalDisplay | 29.8 (29.8) | 3.1% | 1.24 | 26.1 | 3.6 | 47.2 | 0.63 | ours |
| 12 | paint: NumericalScrollDisplay | 23.2 (23.2) | 2.4% | 0.96 | 22.6 | 0.5 | 47.2 | 0.49 | ours |
| 13 | AI frame step (pose sample, SVS camera) | 20.3 (20.3) | 2.1% | 0.84 | 20.2 | 0.1 | 24.1 | 0.84 | ours |
| 14 | paint: FlightPlan | 17.9 (17.9) | 1.8% | 0.74 | 17.7 | 0.2 | 5.7 | 3.12 | ours |
| 15 | queued calls (signals across threads) | 16.6 (16.6) | 1.7% | 0.69 | 16.2 | 0.5 | 607.8 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 16.4 (16.4) | 1.7% | 0.68 | 16.1 | 0.3 | 23.6 | 0.70 | ours |
| 17 | timers | 11.8 (11.8) | 1.2% | 0.49 | 11.1 | 0.7 | 337.6 | 0.04 | ours |
| 18 | paint: AltSelBox | 11.8 (11.8) | 1.2% | 0.49 | 11.5 | 0.3 | 23.6 | 0.50 | ours |
| 19 | paint: Screen | 1.0 (1.0) | 0.1% | 0.04 | 0.8 | 0.2 | 29.3 | 0.04 | ours |
| 20 | probe's own timers | 0.9 (0.9) | 0.1% | 0.04 | 0.8 | 0.1 | 24.3 | 0.04 | probe |

## beelink-attrib-con: GUI-thread time by cost

Busy 682 ms/s, SVS 30.27 frames/s, so 22.5 ms of GUI-thread time per SVS frame. Keys sum to 682.1 ms/s; unexplained 0.0 ms/s. GUI CPU 669 ms/s, of it 30.7 ms/s outside any event. Idle 318 ms/s. FIX drains 21.6/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 102.8 (102.8) | 15.1% | 3.40 | 95.5 | 7.2 | 56.3 | 1.83 | Qt |
| 2 | SVS GL draw (paint_frame) | 99.1 (99.1) | 14.5% | 3.28 | 92.7 | 6.5 | 30.3 | 3.28 | ours |
| 3 | GL compose + swap, window EFIS | 74.9 (74.9) | 11.0% | 2.47 | 74.3 | 0.6 | 30.3 | 2.47 | Qt + driver |
| 4 | FIX value updates (FIXCOAL1 drain, slots run inside) | 62.7 (62.7) | 9.2% | 2.07 | 61.8 | 0.9 | 30.3 | 2.07 | ours |
| 5 | paint: AI | 59.8 (59.8) | 8.8% | 1.98 | 59.5 | 0.3 | 30.3 | 1.98 | ours |
| 6 | paint: MovingMap | 43.0 (43.0) | 6.3% | 1.42 | 36.1 | 6.9 | 10.0 | 4.30 | ours |
| 7 | paint: Altimeter_Tape | 31.9 (31.9) | 4.7% | 1.05 | 28.6 | 3.3 | 28.9 | 1.10 | ours |
| 8 | paint: Airspeed_Tape | 26.8 (26.8) | 3.9% | 0.89 | 23.7 | 3.1 | 28.9 | 0.93 | ours |
| 9 | paint: NumericalDisplay | 25.0 (25.0) | 3.7% | 0.83 | 19.2 | 5.8 | 57.9 | 0.43 | ours |
| 10 | paint: Alt_Trend_Tape | 24.4 (24.4) | 3.6% | 0.81 | 22.3 | 2.1 | 28.9 | 0.84 | ours |
| 11 | AI frame step (pose sample, SVS camera) | 21.9 (21.9) | 3.2% | 0.72 | 21.7 | 0.1 | 30.3 | 0.72 | ours |
| 12 | queued calls (signals across threads) | 19.3 (19.3) | 2.8% | 0.64 | 16.7 | 2.6 | 631.7 | 0.03 | ours |
| 13 | paint: NumericalScrollDisplay | 16.6 (16.6) | 2.4% | 0.55 | 15.9 | 0.7 | 57.9 | 0.29 | ours |
| 14 | timers | 16.0 (16.0) | 2.3% | 0.53 | 15.3 | 0.7 | 463.8 | 0.03 | ours |
| 15 | Qt Quick view: read the controller, set changed properties, HSI | 15.8 (15.8) | 2.3% | 0.52 | 15.8 | -0.1 | 42.9 | 0.37 | ours |
| 16 | paint: DescribedInstrument | 12.4 (12.4) | 1.8% | 0.41 | 12.5 | -0.0 | 28.9 | 0.43 | ours |
| 17 | paint: FlightPlan | 11.5 (11.5) | 1.7% | 0.38 | 11.3 | 0.2 | 5.8 | 1.97 | ours |
| 18 | paint: AltSelBox | 10.4 (10.4) | 1.5% | 0.34 | 9.4 | 0.9 | 28.9 | 0.36 | ours |
| 19 | container's QQuickView: polish and sync (GUI thread waits on the render thread) | 3.7 (3.7) | 0.5% | 0.12 | 1.4 | 2.3 | 20.3 | 0.18 | Qt |
| 20 | probe's own timers | 1.5 (1.5) | 0.2% | 0.05 | 1.6 | -0.0 | 53.2 | 0.03 | probe |
| 21 | other Qt events | 1.4 (1.4) | 0.2% | 0.04 | 1.3 | 0.1 | 46.9 | 0.03 | Qt |
| 22 | paint: Screen | 0.9 (0.9) | 0.1% | 0.03 | 1.0 | -0.1 | 34.8 | 0.02 | ours |

## beelink-attrib-hide: GUI-thread time by cost

Busy 658 ms/s, SVS 30.27 frames/s, so 21.7 ms of GUI-thread time per SVS frame. Keys sum to 657.8 ms/s; unexplained 0.0 ms/s. GUI CPU 643 ms/s, of it 29.1 ms/s outside any event. Idle 342 ms/s. FIX drains 21.6/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 102.5 (102.5) | 15.6% | 3.38 | 94.8 | 7.6 | 57.2 | 1.79 | Qt |
| 2 | SVS GL draw (paint_frame) | 94.4 (94.4) | 14.3% | 3.12 | 88.2 | 6.2 | 30.3 | 3.12 | ours |
| 3 | GL compose + swap, window EFIS | 74.7 (74.7) | 11.4% | 2.47 | 74.0 | 0.7 | 30.3 | 2.47 | Qt + driver |
| 4 | FIX value updates (FIXCOAL1 drain, slots run inside) | 64.3 (64.3) | 9.8% | 2.13 | 63.5 | 0.9 | 30.3 | 2.13 | ours |
| 5 | paint: AI | 58.5 (58.5) | 8.9% | 1.93 | 58.1 | 0.4 | 30.3 | 1.93 | ours |
| 6 | paint: MovingMap | 43.0 (43.0) | 6.5% | 1.42 | 35.8 | 7.2 | 10.0 | 4.29 | ours |
| 7 | paint: Altimeter_Tape | 32.1 (32.1) | 4.9% | 1.06 | 28.5 | 3.6 | 28.9 | 1.11 | ours |
| 8 | paint: Airspeed_Tape | 26.9 (26.9) | 4.1% | 0.89 | 23.6 | 3.3 | 28.9 | 0.93 | ours |
| 9 | paint: NumericalDisplay | 25.3 (25.3) | 3.8% | 0.84 | 19.2 | 6.1 | 57.9 | 0.44 | ours |
| 10 | paint: Alt_Trend_Tape | 24.5 (24.5) | 3.7% | 0.81 | 22.2 | 2.2 | 28.9 | 0.84 | ours |
| 11 | AI frame step (pose sample, SVS camera) | 22.7 (22.7) | 3.4% | 0.75 | 22.6 | 0.1 | 30.3 | 0.75 | ours |
| 12 | queued calls (signals across threads) | 20.4 (20.4) | 3.1% | 0.68 | 17.4 | 3.1 | 639.9 | 0.03 | ours |
| 13 | paint: NumericalScrollDisplay | 16.5 (16.5) | 2.5% | 0.55 | 15.9 | 0.6 | 57.9 | 0.29 | ours |
| 14 | timers | 14.6 (14.6) | 2.2% | 0.48 | 14.4 | 0.2 | 447.8 | 0.03 | ours |
| 15 | paint: DescribedInstrument | 12.6 (12.6) | 1.9% | 0.41 | 12.6 | -0.0 | 28.9 | 0.43 | ours |
| 16 | paint: FlightPlan | 12.0 (12.0) | 1.8% | 0.40 | 11.3 | 0.7 | 5.8 | 2.05 | ours |
| 17 | paint: AltSelBox | 10.3 (10.3) | 1.6% | 0.34 | 9.3 | 1.0 | 28.9 | 0.36 | ours |
| 18 | probe's own timers | 1.5 (1.5) | 0.2% | 0.05 | 1.5 | 0.0 | 55.2 | 0.03 | probe |
| 19 | paint: Screen | 0.8 (0.8) | 0.1% | 0.03 | 1.0 | -0.1 | 34.8 | 0.02 | ours |

## beelink-attrib-qw: GUI-thread time by cost

Busy 686 ms/s, SVS 30.26 frames/s, so 22.7 ms of GUI-thread time per SVS frame. Keys sum to 685.5 ms/s; unexplained 0.0 ms/s. GUI CPU 672 ms/s, of it 29.3 ms/s outside any event. Idle 314 ms/s. FIX drains 21.6/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 106.3 (106.3) | 15.5% | 3.51 | 98.6 | 7.7 | 57.4 | 1.85 | Qt |
| 2 | SVS GL draw (paint_frame) | 96.5 (96.5) | 14.1% | 3.19 | 90.5 | 6.0 | 30.3 | 3.19 | ours |
| 3 | GL compose + swap, window EFIS | 75.4 (75.4) | 11.0% | 2.49 | 75.0 | 0.4 | 30.3 | 2.49 | Qt + driver |
| 4 | FIX value updates (FIXCOAL1 drain, slots run inside) | 61.2 (61.2) | 8.9% | 2.02 | 60.3 | 0.9 | 30.3 | 2.02 | ours |
| 5 | paint: AI | 58.8 (58.8) | 8.6% | 1.94 | 58.4 | 0.4 | 30.3 | 1.94 | ours |
| 6 | paint: MovingMap | 43.4 (43.4) | 6.3% | 1.43 | 36.1 | 7.2 | 10.0 | 4.34 | ours |
| 7 | paint: Altimeter_Tape | 31.6 (31.6) | 4.6% | 1.04 | 28.3 | 3.3 | 29.0 | 1.09 | ours |
| 8 | paint: Airspeed_Tape | 26.8 (26.8) | 3.9% | 0.89 | 23.6 | 3.3 | 29.0 | 0.92 | ours |
| 9 | paint: NumericalDisplay | 25.2 (25.2) | 3.7% | 0.83 | 19.3 | 5.9 | 58.1 | 0.43 | ours |
| 10 | paint: Alt_Trend_Tape | 24.9 (24.9) | 3.6% | 0.82 | 22.4 | 2.4 | 29.0 | 0.86 | ours |
| 11 | AI frame step (pose sample, SVS camera) | 21.7 (21.7) | 3.2% | 0.72 | 21.6 | 0.2 | 30.3 | 0.72 | ours |
| 12 | queued calls (signals across threads) | 18.2 (18.2) | 2.6% | 0.60 | 15.7 | 2.4 | 606.8 | 0.03 | ours |
| 13 | paint: NumericalScrollDisplay | 16.6 (16.6) | 2.4% | 0.55 | 16.0 | 0.6 | 58.1 | 0.29 | ours |
| 14 | Qt Quick view: read the controller, set changed properties, HSI | 15.5 (15.5) | 2.3% | 0.51 | 15.6 | -0.1 | 43.3 | 0.36 | ours |
| 15 | timers | 14.5 (14.5) | 2.1% | 0.48 | 14.1 | 0.3 | 443.4 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 12.6 (12.6) | 1.8% | 0.41 | 12.5 | 0.0 | 29.0 | 0.43 | ours |
| 17 | paint: FlightPlan | 11.3 (11.3) | 1.7% | 0.37 | 11.0 | 0.3 | 5.8 | 1.95 | ours |
| 18 | QQuickWidget: timer:QQuickWidget | 10.5 (10.5) | 1.5% | 0.35 | 10.5 | 0.1 | 20.4 | 0.52 | Qt |
| 19 | paint: AltSelBox | 10.3 (10.3) | 1.5% | 0.34 | 9.4 | 1.0 | 29.0 | 0.36 | ours |
| 20 | probe's own timers | 1.5 (1.5) | 0.2% | 0.05 | 1.5 | 0.0 | 53.1 | 0.03 | probe |
| 21 | other Qt events | 1.3 (1.3) | 0.2% | 0.04 | 1.2 | 0.1 | 47.2 | 0.03 | Qt |
| 22 | paint: Screen | 0.9 (0.9) | 0.1% | 0.03 | 1.0 | -0.1 | 34.9 | 0.03 | ours |
| 23 | QQuickWidget: paint:QQuickWidget | 0.5 (0.5) | 0.1% | 0.02 | 0.5 | 0.1 | 20.4 | 0.03 | Qt |

## beelink-attrib-qwt: GUI-thread time by cost

Busy 685 ms/s, SVS 30.29 frames/s, so 22.6 ms of GUI-thread time per SVS frame. Keys sum to 685.1 ms/s; unexplained 0.0 ms/s. GUI CPU 671 ms/s, of it 29.4 ms/s outside any event. Idle 315 ms/s. FIX drains 21.7/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 102.5 (102.5) | 15.0% | 3.38 | 94.8 | 7.7 | 57.5 | 1.78 | Qt |
| 2 | SVS GL draw (paint_frame) | 98.8 (98.8) | 14.4% | 3.26 | 91.8 | 7.1 | 30.3 | 3.26 | ours |
| 3 | GL compose + swap, window EFIS | 74.9 (74.9) | 10.9% | 2.47 | 74.4 | 0.6 | 30.3 | 2.47 | Qt + driver |
| 4 | FIX value updates (FIXCOAL1 drain, slots run inside) | 61.9 (61.9) | 9.0% | 2.04 | 61.2 | 0.8 | 30.3 | 2.04 | ours |
| 5 | paint: AI | 58.9 (58.9) | 8.6% | 1.94 | 58.6 | 0.3 | 30.3 | 1.94 | ours |
| 6 | paint: MovingMap | 43.0 (43.0) | 6.3% | 1.42 | 36.0 | 7.0 | 10.0 | 4.30 | ours |
| 7 | paint: Altimeter_Tape | 31.4 (31.4) | 4.6% | 1.04 | 28.2 | 3.2 | 28.8 | 1.09 | ours |
| 8 | paint: Airspeed_Tape | 26.7 (26.7) | 3.9% | 0.88 | 23.5 | 3.2 | 28.8 | 0.93 | ours |
| 9 | paint: NumericalDisplay | 25.2 (25.2) | 3.7% | 0.83 | 19.2 | 6.0 | 57.5 | 0.44 | ours |
| 10 | paint: Alt_Trend_Tape | 24.4 (24.4) | 3.6% | 0.80 | 22.0 | 2.3 | 28.8 | 0.85 | ours |
| 11 | AI frame step (pose sample, SVS camera) | 21.6 (21.6) | 3.2% | 0.71 | 21.6 | 0.1 | 30.3 | 0.71 | ours |
| 12 | queued calls (signals across threads) | 18.0 (18.0) | 2.6% | 0.60 | 15.8 | 2.3 | 606.8 | 0.03 | ours |
| 13 | paint: NumericalScrollDisplay | 16.7 (16.7) | 2.4% | 0.55 | 16.1 | 0.6 | 57.5 | 0.29 | ours |
| 14 | timers | 16.1 (16.1) | 2.3% | 0.53 | 14.9 | 1.2 | 443.9 | 0.04 | ours |
| 15 | Qt Quick view: read the controller, set changed properties, HSI | 15.6 (15.6) | 2.3% | 0.52 | 15.7 | -0.1 | 43.2 | 0.36 | ours |
| 16 | paint: DescribedInstrument | 12.5 (12.5) | 1.8% | 0.41 | 12.5 | 0.0 | 28.8 | 0.43 | ours |
| 17 | paint: FlightPlan | 11.6 (11.6) | 1.7% | 0.38 | 11.3 | 0.3 | 5.9 | 1.97 | ours |
| 18 | QQuickWidget: timer:QQuickWidget | 10.5 (10.5) | 1.5% | 0.35 | 10.5 | 0.0 | 20.3 | 0.52 | Qt |
| 19 | paint: AltSelBox | 10.3 (10.3) | 1.5% | 0.34 | 9.3 | 1.0 | 28.8 | 0.36 | ours |
| 20 | probe's own timers | 1.6 (1.6) | 0.2% | 0.05 | 1.6 | 0.1 | 53.4 | 0.03 | probe |
| 21 | other Qt events | 1.4 (1.4) | 0.2% | 0.05 | 1.2 | 0.2 | 46.9 | 0.03 | Qt |
| 22 | paint: Screen | 0.9 (0.9) | 0.1% | 0.03 | 1.0 | -0.1 | 34.7 | 0.03 | ours |
| 23 | QQuickWidget: paint:QQuickWidget | 0.5 (0.5) | 0.1% | 0.02 | 0.4 | 0.1 | 20.3 | 0.03 | Qt |

## beelink-attrib-w: GUI-thread time by cost

Busy 735 ms/s, SVS 30.26 frames/s, so 24.3 ms of GUI-thread time per SVS frame. Keys sum to 734.8 ms/s; unexplained 0.0 ms/s. GUI CPU 687 ms/s, of it 25.3 ms/s outside any event. Idle 265 ms/s. FIX drains 21.1/s. Mean of 1 repeat(s).

| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s | Calls/s | ms/call | Owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | window flush outside paint and swap, window EFIS | 107.5 (107.5) | 14.6% | 3.55 | 99.2 | 8.3 | 54.7 | 1.97 | Qt |
| 2 | SVS GL draw (paint_frame) | 93.5 (93.5) | 12.7% | 3.09 | 87.8 | 5.8 | 30.3 | 3.09 | ours |
| 3 | paint: HSI | 81.8 (81.8) | 11.1% | 2.70 | 50.8 | 31.0 | 28.8 | 2.84 | ours |
| 4 | GL compose + swap, window EFIS | 76.7 (76.7) | 10.4% | 2.54 | 75.6 | 1.1 | 30.3 | 2.54 | Qt + driver |
| 5 | paint: AI | 59.0 (59.0) | 8.0% | 1.95 | 58.7 | 0.3 | 30.3 | 1.95 | ours |
| 6 | FIX value updates (FIXCOAL1 drain, slots run inside) | 58.9 (58.9) | 8.0% | 1.94 | 57.9 | 1.0 | 30.3 | 1.94 | ours |
| 7 | paint: MovingMap | 42.3 (42.3) | 5.8% | 1.40 | 35.7 | 6.6 | 10.0 | 4.23 | ours |
| 8 | paint: Altimeter_Tape | 31.3 (31.3) | 4.3% | 1.03 | 28.0 | 3.2 | 28.8 | 1.09 | ours |
| 9 | paint: Airspeed_Tape | 26.4 (26.4) | 3.6% | 0.87 | 23.2 | 3.2 | 28.8 | 0.92 | ours |
| 10 | paint: Alt_Trend_Tape | 25.7 (25.7) | 3.5% | 0.85 | 23.4 | 2.2 | 28.8 | 0.89 | ours |
| 11 | paint: NumericalDisplay | 24.3 (24.3) | 3.3% | 0.80 | 18.9 | 5.4 | 57.5 | 0.42 | ours |
| 12 | AI frame step (pose sample, SVS camera) | 21.6 (21.6) | 2.9% | 0.71 | 21.5 | 0.1 | 30.3 | 0.71 | ours |
| 13 | queued calls (signals across threads) | 18.2 (18.2) | 2.5% | 0.60 | 15.6 | 2.6 | 588.2 | 0.03 | ours |
| 14 | paint: NumericalScrollDisplay | 16.3 (16.3) | 2.2% | 0.54 | 15.8 | 0.5 | 57.5 | 0.28 | ours |
| 15 | timers | 13.6 (13.6) | 1.9% | 0.45 | 13.3 | 0.4 | 425.6 | 0.03 | ours |
| 16 | paint: DescribedInstrument | 12.9 (12.9) | 1.8% | 0.43 | 12.9 | 0.0 | 28.8 | 0.45 | ours |
| 17 | paint: FlightPlan | 12.1 (12.1) | 1.6% | 0.40 | 11.8 | 0.3 | 5.8 | 2.08 | ours |
| 18 | paint: AltSelBox | 10.1 (10.1) | 1.4% | 0.33 | 9.2 | 1.0 | 28.8 | 0.35 | ours |
| 19 | probe's own timers | 1.4 (1.4) | 0.2% | 0.04 | 1.3 | 0.0 | 44.8 | 0.03 | probe |
| 20 | paint: Screen | 0.9 (0.9) | 0.1% | 0.03 | 1.1 | -0.1 | 34.6 | 0.03 | ours |
