# MAPGL1 tables

Built by `make_tables.py` from `raw-pi5.tgz` and `raw-beelink.tgz`; gesture tables by `gesture_table.py`.

# Pi 5, question 1 (gateway map keys)

### Rates and the map's cost, per configuration

Repeats as min-max. Map ms/s: every paint key of the map (exclusive, FRAME1's probe), so the prototype's
two children and, in a per-layer run, its named sections are summed. GPU: the share of the time the
process keeps the GPU's render queue busy (FRAME1's sampler). Temp, throttle and CPU MHz: the run's mean
(throttle: the share of samples with any throttle flag).

| Bench | Probe | Variant | Displays | Tree | Runs | Map ms/s | Map paints/s | ms a paint | Compose ms/s | GUI busy ms/s | SVS /s | GPU render % | Second map paints/s | Second window flush + compose ms/s | Temp C | Throttled | CPU MHz |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pi5 | att | nu | 1d | base | 2 | 68.7-69.8 | 9.77-9.91 | 6.93-7.14 | 162.8-168.7 | 972-972 | 18.99-20.00 | 88-94 | - | - | 75.9-83.2 | 1%-90% | 2192-2395 |
| pi5 | att | nu | 2d | base | 2 | 264.4-290.6 | 8.56-9.48 | 13.94-16.95 | 89.0-90.2 | 959-962 | 12.74-14.91 | 62-69 | 8.58-9.48 | 16.3-17.1 | 83.2-83.3 | 93%-94% | 2118-2195 |
| pi5 | att | tu | 1d | base | 2 | 196.7-214.5 | 9.95-9.99 | 19.77-21.47 | 102.9-109.2 | 974-977 | 17.66-19.08 | 81-84 | - | - | 81.3-83.2 | 44%-89% | 2188-2349 |
| pi5 | att | tu | 2d | base | 2 | 452.2-455.8 | 5.70-6.08 | 37.19-39.95 | 63.2-65.0 | 966-967 | 9.69-10.32 | 46-47 | 5.71-6.08 | 21.0-22.3 | 83.2-83.7 | 90%-96% | 2088-2219 |
| pi5 | lay | nu | 1d | base | 1 | 72.1 | 9.83 | 7.33 | 165.1 | 973 | 20.22 | 94 | - | - | 83.0 | 93% | 2186 |
| pi5 | lay | tu | 1d | base | 2 | 222.2-222.8 | 9.85-9.93 | 22.44-22.56 | 93.3-98.6 | 974-975 | 17.00-17.19 | 76-78 | - | - | 83.0-83.1 | 90%-91% | 2197-2199 |
| pi5 | rate | nu | 1d | base | 1 | - | 7.32 | - | - | - | 9.52 | 62 | - | - | 84.9 | 100% | 1768 |
| pi5 | rate | tu | 1d | base | 1 | - | 9.94 | - | - | - | 17.77 | 85 | - | - | 83.5 | 94% | 2119 |

### Per-layer split: pi5 lay nu 1d (tree base)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:overlay nexrad | 8.7 | 9.83 | 0.88 |
| map:layer fixes | 8.5 | 2.61 | 3.27 |
| paint:MovingMap | 7.1 | 9.83 | 0.72 |
| map:overlay flight_category | 5.6 | 9.83 | 0.57 |
| map:layer airways | 5.3 | 2.61 | 2.03 |
| map:layer flight_plan | 4.8 | 2.61 | 1.85 |
| map:perf chip | 4.8 | 9.83 | 0.48 |
| map:layer airspace | 4.0 | 2.61 | 1.54 |
| map:image redraw (fill, blit) | 3.5 | 2.61 | 1.34 |
| map:layer roads | 3.4 | 2.61 | 1.29 |
| map:layer nexrad | 2.6 | 2.61 | 1.01 |
| map:layer range_rings | 2.4 | 2.61 | 0.92 |
| map:layer terrain | 2.3 | 2.61 | 0.90 |
| map:layer traffic | 2.1 | 2.61 | 0.81 |
| map:overlay glide | 1.9 | 9.83 | 0.19 |
| map:overlay traffic | 1.6 | 9.83 | 0.16 |
| map:image reuse (blit) | 1.1 | 7.22 | 0.16 |
| map:layer airports | 1.1 | 2.61 | 0.42 |
| map:layer navaids | 0.9 | 2.61 | 0.36 |

### Per-layer split: pi5 lay tu 1d (tree base)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:layer fixes | 29.7-30.5 | 9.81-9.93 | 3.02-3.07 |
| map:layer airspace | 25.0-25.1 | 9.81-9.93 | 2.52-2.56 |
| map:layer roads | 22.8-22.8 | 9.81-9.93 | 2.29-2.32 |
| map:layer airways | 19.9-20.2 | 9.81-9.93 | 2.01-2.06 |
| map:layer flight_plan | 19.1-19.5 | 9.81-9.93 | 1.95-1.96 |
| map:layer nexrad | 18.4-18.7 | 9.81-9.93 | 1.86-1.91 |
| map:layer terrain | 16.0-16.2 | 9.81-9.93 | 1.61-1.65 |
| map:image redraw (fill, blit) | 12.8-13.4 | 9.81-9.93 | 1.30-1.35 |
| map:layer traffic | 9.0-9.7 | 9.81-9.93 | 0.90-0.99 |
| map:overlay nexrad | 9.3-9.4 | 9.85-9.93 | 0.94-0.95 |
| map:layer range_rings | 8.2-8.2 | 9.81-9.93 | 0.82-0.83 |
| paint:MovingMap | 7.9-8.1 | 9.85-9.93 | 0.81-0.81 |
| map:overlay flight_category | 6.7-6.7 | 9.85-9.93 | 0.68-0.68 |
| map:perf chip | 4.7-4.8 | 9.85-9.93 | 0.48-0.49 |
| map:layer airports | 4.1-4.2 | 9.81-9.93 | 0.41-0.42 |
| map:layer navaids | 2.8-2.8 | 9.81-9.93 | 0.28-0.28 |
| map:overlay traffic | 1.9 | 9.85-9.93 | 0.19-0.19 |
| map:overlay glide | 1.8-1.8 | 9.85-9.93 | 0.18-0.19 |

# Pi 5, questions 2-4 (pinned map keys)

### Rates and the map's cost, per configuration

Repeats as min-max. Map ms/s: every paint key of the map (exclusive, FRAME1's probe), so the prototype's
two children and, in a per-layer run, its named sections are summed. GPU: the share of the time the
process keeps the GPU's render queue busy (FRAME1's sampler). Temp, throttle and CPU MHz: the run's mean
(throttle: the share of samples with any throttle flag).

| Bench | Probe | Variant | Displays | Tree | Runs | Map ms/s | Map paints/s | ms a paint | Compose ms/s | GUI busy ms/s | SVS /s | GPU render % | Second map paints/s | Second window flush + compose ms/s | Temp C | Throttled | CPU MHz |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pi5 | att | nu | 1d | base | 1 | 65.3 | 9.88 | 6.61 | 175.8 | 975 | 21.08 | 95 | - | - | 82.9 | 89% | 2258 |
| pi5 | att | nug | 1d | proto | 1 | 55.4 | 9.89 | 5.61 | 180.5 | 975 | 21.31 | 96 | - | - | 82.8 | 84% | 2256 |
| pi5 | att | tu | 1d | base | 2 | 200.6-202.7 | 9.95-9.97 | 20.12-20.37 | 107.5-112.3 | 974-976 | 18.47-18.70 | 83-83 | - | - | 81.6-82.9 | 57%-87% | 2208-2332 |
| pi5 | att | tu | 2d | base | 2 | 459.2-461.7 | 6.30-6.33 | 36.27-36.64 | 62.3-69.5 | 969-971 | 10.47-10.53 | 47-48 | 6.30-6.33 | 22.8-22.9 | 82.8-82.9 | 85%-88% | 2224-2257 |
| pi5 | att | tug | 1d | proto | 2 | 135.2-136.1 | 9.95-9.98 | 13.59-13.63 | 124.3-130.8 | 976 | 19.81-20.15 | 91-92 | - | - | 78.0-82.9 | 4%-90% | 2216-2386 |
| pi5 | att | tug | 2d | proto | 2 | 367.2-369.2 | 9.65-9.69 | 19.02-19.05 | 69.6-69.7 | 975-975 | 11.64-11.77 | 61-63 | 9.65-9.69 | 99.5-102.4 | 82.4-82.4 | 80%-84% | 2286-2303 |
| pi5 | att | tugt | 1d | proto | 2 | 63.7-65.5 | 9.83-9.91 | 6.48-6.61 | 171.4-175.5 | 975-976 | 20.60-20.90 | 95-96 | - | - | 82.5-82.9 | 82%-90% | 2249-2277 |
| pi5 | att | tugt | 2d | proto | 1 | 177.2 | 9.78 | 9.06 | 94.0 | 971 | 16.05 | 85 | 9.78 | 99.1 | 83.0 | 90% | 2219 |
| pi5 | att | tuv | 1d | base | 1 | 207.2 | 9.96 | 20.81 | 105.9 | 976 | 18.35 | 82 | - | - | 83.0 | 92% | 2221 |
| pi5 | att | tuvgs | 1d | proto | 1 | 131.6 | 9.96 | 13.21 | 125.7 | 976 | 19.90 | 91 | - | - | 82.9 | 88% | 2255 |
| pi5 | lay | tu | 1d | base | 1 | 208.4 | 9.96 | 20.92 | 103.7 | 975 | 18.29 | 82 | - | - | 82.8 | 90% | 2240 |
| pi5 | lay | tug | 1d | proto | 1 | 138.7 | 9.97 | 13.91 | 122.0 | 976 | 19.36 | 89 | - | - | 82.9 | 88% | 2257 |
| pi5 | rate | tu | 1d | base | 1 | - | 9.95 | - | - | - | 18.66 | 85 | - | - | 82.9 | 90% | 2230 |
| pi5 | rate | tug | 1d | proto | 1 | - | 9.97 | - | - | - | 20.12 | 93 | - | - | 83.0 | 88% | 2245 |

### The prototype's GL child (its own counters)

| Bench | Probe | Variant | Displays | Window | GL paints/s | GL paint ms/s | Uploads/s | Upload Mpx/s | ms a paint with an upload | ms a paint without |
|---|---|---|---|---|---|---|---|---|---|---|
| pi5 | att | nug | 1d | EFIS | 2.55 | 2.6 | 0.04 | 0.04 | 7.23 | 0.98 |
| pi5 | att | tug | 1d | EFIS | 9.96-9.96 | 8.7-9.1 | 0.04-0.04 | 0.05-0.05 | 6.42-7.91 | 0.86-0.90 |
| pi5 | att | tug | 2d | EFIS | 9.73-9.82 | 8.1-8.2 | 0.04-0.04 | 0.05-0.05 | 8.95-9.81 | 0.81-0.83 |
| pi5 | att | tug | 2d | SECOND | 9.73-9.81 | 8.5-8.7 | 0.04-0.04 | 0.05-0.05 | 7.19-9.85 | 0.86-0.86 |
| pi5 | att | tugt | 1d | EFIS | 9.82-9.88 | 31.9-33.7 | 2.33-2.35 | 0.87-0.88 | 10.55-11.30 | 1.00-1.04 |
| pi5 | att | tugt | 2d | EFIS | 9.83 | 33.2 | 2.31 | 0.86 | 11.51 | 0.94 |
| pi5 | att | tugt | 2d | SECOND | 9.84 | 61.7 | 2.60 | 5.35 | 21.66 | 0.87 |
| pi5 | att | tuvgs | 1d | EFIS | 9.91 | 10.5 | 0.05 | 0.06 | 8.82 | 1.04 |
| pi5 | lay | tug | 1d | EFIS | 9.97 | 9.9 | 0.04 | 0.05 | 7.53 | 0.97 |
| pi5 | rate | tug | 1d | EFIS | 9.93 | 9.2 | 0.04 | 0.05 | 8.44 | 0.91 |

### Per-layer split: pi5 lay tu 1d (tree base)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:layer fixes | 29.2 | 9.95 | 2.94 |
| map:layer airspace | 24.2 | 9.95 | 2.43 |
| map:layer roads | 22.1 | 9.95 | 2.22 |
| map:layer airways | 19.4 | 9.95 | 1.95 |
| map:layer flight_plan | 18.8 | 9.95 | 1.89 |
| map:layer nexrad | 17.9 | 9.95 | 1.80 |
| map:layer terrain | 15.6 | 9.95 | 1.56 |
| map:image redraw (fill, blit) | 13.2 | 9.95 | 1.33 |
| map:overlay nexrad | 8.9 | 9.96 | 0.90 |
| map:layer range_rings | 8.2 | 9.95 | 0.82 |
| paint:MovingMap | 7.7 | 9.96 | 0.77 |
| map:overlay flight_category | 6.5 | 9.96 | 0.66 |
| map:perf chip | 4.6 | 9.96 | 0.46 |
| map:layer airports | 4.2 | 9.95 | 0.42 |
| map:layer navaids | 2.7 | 9.95 | 0.27 |
| map:overlay traffic | 2.3 | 9.96 | 0.23 |
| map:overlay glide | 1.8 | 9.96 | 0.18 |

### Per-layer split: pi5 lay tug 1d (tree proto)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:layer fixes | 28.7 | 9.97 | 2.88 |
| map:layer airways | 19.0 | 9.97 | 1.91 |
| map:layer flight_plan | 18.7 | 9.97 | 1.87 |
| map:image redraw (fill, blit) | 12.1 | 9.97 | 1.21 |
| map:overlay nexrad | 8.7 | 9.97 | 0.87 |
| map:layer range_rings | 7.8 | 9.97 | 0.78 |
| paint:MapCPUOverlay | 7.2 | 9.97 | 0.72 |
| paint:MapGLBase | 7.0 | 9.97 | 0.70 |
| map:overlay flight_category | 6.6 | 9.97 | 0.67 |
| map:perf chip | 4.7 | 9.97 | 0.47 |
| map:layer airports | 3.8 | 9.97 | 0.39 |
| map:layer airspace | 2.6 | 19.94 | 0.13 |
| map:layer navaids | 2.6 | 9.97 | 0.26 |
| map:overlay traffic | 2.4 | 9.97 | 0.24 |
| map:overlay glide | 1.8 | 9.97 | 0.18 |
| map:layer terrain | 1.6 | 9.97 | 0.17 |
| map:layer nexrad | 1.0 | 9.97 | 0.10 |
| map:layer roads | 0.9 | 9.97 | 0.10 |

# Beelink, question 1 (gateway map keys: nav only, roads and airspace off)

### Rates and the map's cost, per configuration

Repeats as min-max. Map ms/s: every paint key of the map (exclusive, FRAME1's probe), so the prototype's
two children and, in a per-layer run, its named sections are summed. GPU: the share of the time the
process keeps the GPU's render queue busy (FRAME1's sampler). Temp, throttle and CPU MHz: the run's mean
(throttle: the share of samples with any throttle flag).

| Bench | Probe | Variant | Displays | Tree | Runs | Map ms/s | Map paints/s | ms a paint | Compose ms/s | GUI busy ms/s | SVS /s | GPU render % | Second map paints/s | Second window flush + compose ms/s | Temp C | Throttled | CPU MHz |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| beelink | att | nu | 1d | base | 2 | 37.8-38.4 | 9.99-10.00 | 3.78-3.84 | 73.8-75.8 | 735-744 | 30.25-30.29 | 41-44 | - | - | 55.0-63.2 | 0% | 2675-2758 |
| beelink | att | nu | 2d | base | 2 | 168.1-169.9 | 9.99 | 8.41-8.51 | 74.0-75.1 | 858-863 | 29.37-29.40 | 41-42 | 9.99 | 8.3-8.5 | 63.5-65.7 | 0% | 2730-2768 |
| beelink | att | tu | 1d | base | 2 | 95.3-98.4 | 9.97-10.00 | 9.55-9.84 | 77.5-80.7 | 796-805 | 30.25-30.27 | 45-46 | - | - | 59.6-63.6 | 0% | 2550-2613 |
| beelink | att | tu | 2d | base | 2 | 358.4-364.5 | 9.82-9.95 | 18.26-18.32 | 62.4-65.2 | 956-962 | 23.85-24.20 | 37-37 | 9.81-9.95 | 13.4 | 65.9-66.1 | 0% | 2747-2753 |
| beelink | lay | nu | 1d | base | 1 | 40.6 | 10.00 | 4.06 | 75.2 | 745 | 30.28 | 43 | - | - | 62.1 | 0% | 2516 |
| beelink | lay | tu | 1d | base | 2 | 101.3-103.6 | 9.99-10.00 | 10.13-10.37 | 76.7-77.2 | 809-813 | 30.19-30.20 | 42-42 | - | - | 62.3-63.8 | 0% | 2530-2608 |
| beelink | rate | nu | 1d | base | 1 | - | 10.00 | - | - | - | 30.28 | 42 | - | - | 63.3 | 0% | 2789 |
| beelink | rate | tu | 1d | base | 1 | - | 10.00 | - | - | - | 30.29 | 42 | - | - | 63.4 | 0% | 2518 |

### Per-layer split: beelink lay nu 1d (tree base)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:overlay nexrad | 6.6 | 10.00 | 0.66 |
| map:layer fixes | 5.7 | 2.55 | 2.23 |
| map:layer terrain | 5.3 | 2.55 | 2.08 |
| paint:MovingMap | 4.4 | 10.00 | 0.44 |
| map:overlay flight_category | 3.5 | 10.00 | 0.35 |
| map:perf chip | 3.2 | 10.00 | 0.32 |
| map:image redraw (fill, blit) | 1.8 | 2.55 | 0.70 |
| map:layer airways | 1.5 | 2.55 | 0.60 |
| map:layer nexrad | 1.3 | 2.55 | 0.51 |
| map:overlay glide | 1.2 | 10.00 | 0.12 |
| map:layer flight_plan | 1.1 | 2.55 | 0.44 |
| map:layer range_rings | 1.1 | 2.55 | 0.41 |
| map:overlay traffic | 1.0 | 10.00 | 0.10 |
| map:layer navaids | 0.8 | 2.55 | 0.33 |
| map:layer airports | 0.8 | 2.55 | 0.31 |
| map:image reuse (blit) | 0.8 | 7.44 | 0.10 |

### Per-layer split: beelink lay tu 1d (tree base)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:layer fixes | 22.3-22.8 | 9.98-9.99 | 2.24-2.28 |
| map:layer terrain | 18.6-19.1 | 9.98-9.99 | 1.86-1.92 |
| map:layer nexrad | 9.4-9.5 | 9.98-9.99 | 0.94-0.95 |
| map:overlay nexrad | 7.1-7.2 | 9.99-10.00 | 0.71-0.72 |
| map:image redraw (fill, blit) | 6.9-7.0 | 9.98-9.99 | 0.69-0.70 |
| map:layer airways | 6.2-6.3 | 9.98-9.99 | 0.62-0.63 |
| paint:MovingMap | 5.0-5.0 | 9.99-10.00 | 0.50-0.50 |
| map:layer flight_plan | 4.6-4.6 | 9.98-9.99 | 0.46-0.46 |
| map:layer range_rings | 4.0-4.1 | 9.98-9.99 | 0.40-0.41 |
| map:overlay flight_category | 3.8-3.8 | 9.99-10.00 | 0.38-0.38 |
| map:perf chip | 3.4-3.5 | 9.99-10.00 | 0.34-0.35 |
| map:layer airports | 3.2-3.2 | 9.98-9.99 | 0.32-0.32 |
| map:layer navaids | 2.7-2.7 | 9.98-9.99 | 0.27-0.27 |
| map:layer traffic | 0.3-1.9 | 9.98-9.99 | 0.03-0.19 |
| map:overlay traffic | 1.2-1.7 | 9.99-10.00 | 0.12-0.17 |
| map:overlay glide | 1.2 | 9.99-10.00 | 0.12 |
| map:layer flight_category | 0.6-0.6 | 9.98-9.99 | 0.06-0.06 |

# Beelink, questions 2-4 (pinned map keys)

### Rates and the map's cost, per configuration

Repeats as min-max. Map ms/s: every paint key of the map (exclusive, FRAME1's probe), so the prototype's
two children and, in a per-layer run, its named sections are summed. GPU: the share of the time the
process keeps the GPU's render queue busy (FRAME1's sampler). Temp, throttle and CPU MHz: the run's mean
(throttle: the share of samples with any throttle flag).

| Bench | Probe | Variant | Displays | Tree | Runs | Map ms/s | Map paints/s | ms a paint | Compose ms/s | GUI busy ms/s | SVS /s | GPU render % | Second map paints/s | Second window flush + compose ms/s | Temp C | Throttled | CPU MHz |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| beelink | att | nu | 1d | base | 2 | 48.3-50.7 | 9.98-9.99 | 4.83-5.08 | 75.0-75.4 | 759-765 | 30.20-30.21 | 44-44 | - | - | 62.4-62.6 | 0% | 2499-2667 |
| beelink | att | nu | 2d | base | 1 | 245.5 | 9.87 | 12.44 | 64.6 | 878 | 25.20 | 38 | 9.87 | 8.5 | 63.7 | 0% | 2711 |
| beelink | att | nug | 1d | proto | 2 | 39.7-41.9 | 9.99-10.00 | 3.97-4.19 | 75.0-75.8 | 743-770 | 30.23-30.25 | 42-42 | - | - | 61.5-62.8 | 0% | 2500-2659 |
| beelink | att | nug | 2d | proto | 1 | 143.1 | 9.97 | 7.18 | 75.5 | 882 | 29.45 | 41 | 9.97 | 34.7 | 64.9 | 0% | 2899 |
| beelink | att | tu | 1d | base | 2 | 149.8-156.6 | 9.99 | 14.99-15.68 | 77.5-78.6 | 863-876 | 29.84-30.04 | 43-44 | - | - | 63.0-63.4 | 0% | 2534-2562 |
| beelink | att | tu | 2d | base | 2 | 583.1-583.4 | 9.43-9.51 | 30.67-30.92 | 35.0-35.3 | 967-970 | 12.71-12.72 | 25-25 | 9.43-9.51 | 12.7-13.0 | 62.5-64.2 | 0% | 2649-2790 |
| beelink | att | tug | 1d | proto | 2 | 96.9-108.8 | 9.99-10.00 | 9.69-10.89 | 76.0-76.2 | 810-833 | 30.14-30.19 | 42-44 | - | - | 61.3-63.6 | 0% | 2606-2731 |
| beelink | att | tug | 2d | proto | 2 | 277.0-282.0 | 9.96-9.97 | 13.91-14.14 | 66.1-67.4 | 956-963 | 25.06-25.79 | 42-43 | 9.96-9.97 | 48.5-48.7 | 64.6-65.4 | 0% | 2843-2893 |
| beelink | att | tuv | 1d | base | 2 | 144.7-152.5 | 10.00 | 14.47-15.25 | 78.1-78.9 | 861-871 | 30.03-30.15 | 42-43 | - | - | 62.9-63.6 | 0% | 2563-2659 |
| beelink | att | tuvg | 1d | proto | 2 | 99.3-99.5 | 9.98-10.01 | 9.92-9.97 | 76.0-77.2 | 811-811 | 30.16-30.18 | 42-42 | - | - | 63.1-63.3 | 0% | 2600-2621 |
| beelink | att | tuvgs | 1d | proto | 2 | 99.2-101.0 | 9.99 | 9.93-10.11 | 76.1-78.1 | 810-811 | 30.19-30.20 | 40-43 | - | - | 62.4-63.0 | 0% | 2527-2598 |
| beelink | lay | tu | 1d | base | 2 | 149.4-153.0 | 9.99 | 14.95-15.32 | 78.9-81.3 | 863-869 | 30.04-30.15 | 43-46 | - | - | 63.8-63.9 | 0% | 2578-2803 |
| beelink | lay | tug | 1d | proto | 2 | 97.8-101.9 | 9.98-10.01 | 9.77-10.21 | 75.6-76.4 | 802-817 | 30.15-30.24 | 43-43 | - | - | 62.5-63.1 | 0% | 2518-2701 |
| beelink | rate | nu | 1d | base | 2 | - | 9.99-10.00 | - | - | - | 30.22 | 42-44 | - | - | 62.5-63.3 | 0% | 2633-2840 |
| beelink | rate | tu | 1d | base | 2 | - | 9.98-9.99 | - | - | - | 30.08-30.09 | 43-46 | - | - | 62.7-63.5 | 0% | 2594-2648 |
| beelink | rate | tug | 1d | proto | 2 | - | 10.00-10.01 | - | - | - | 30.22-30.23 | 42-43 | - | - | 62.0-62.7 | 0% | 2500-2759 |

### The prototype's GL child (its own counters)

| Bench | Probe | Variant | Displays | Window | GL paints/s | GL paint ms/s | Uploads/s | Upload Mpx/s | ms a paint with an upload | ms a paint without |
|---|---|---|---|---|---|---|---|---|---|---|
| beelink | att | nug | 1d | EFIS | 2.59-2.61 | 1.3-1.3 | 0.04-0.04 | 0.04-0.04 | 2.06-2.39 | 0.46-0.49 |
| beelink | att | nug | 2d | EFIS | 2.55 | 1.3 | 0.04 | 0.04 | 2.30 | 0.48 |
| beelink | att | nug | 2d | SECOND | 4.21 | 2.4 | 0.04 | 0.05 | 1.99 | 0.55 |
| beelink | att | tug | 1d | EFIS | 10.00-10.00 | 4.9-5.0 | 0.04-0.04 | 0.05-0.05 | 2.08-2.32 | 0.48-0.49 |
| beelink | att | tug | 2d | EFIS | 9.92-9.94 | 4.9-5.0 | 0.04-0.04 | 0.05-0.05 | 2.07-3.23 | 0.49-0.49 |
| beelink | att | tug | 2d | SECOND | 9.92-9.98 | 5.7-5.7 | 0.04-0.04 | 0.05-0.05 | 1.58-1.86 | 0.57-0.57 |
| beelink | att | tuvg | 1d | EFIS | 9.97-10.00 | 6.0-6.0 | 0.07-0.07 | 0.07-0.07 | 3.04-3.26 | 0.59-0.60 |
| beelink | att | tuvgs | 1d | EFIS | 9.96-9.99 | 6.2-6.2 | 0.05-0.07 | 0.06-0.07 | 3.09-4.95 | 0.61-0.61 |
| beelink | lay | tug | 1d | EFIS | 9.99-10.01 | 5.4-5.5 | 0.04-0.04 | 0.05-0.05 | 2.34-3.26 | 0.53-0.54 |
| beelink | rate | tug | 1d | EFIS | 9.99-10.00 | 4.9-5.1 | 0.04-0.04 | 0.05-0.05 | 2.26-3.50 | 0.48-0.50 |

### Per-layer split: beelink lay tu 1d (tree base)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:layer airspace | 21.9-23.2 | 9.98-9.99 | 2.19-2.33 |
| map:layer fixes | 21.9-22.1 | 9.98-9.99 | 2.19-2.22 |
| map:layer roads | 19.3-21.0 | 9.98-9.99 | 1.94-2.10 |
| map:layer airways | 17.5-19.3 | 9.98-9.99 | 1.75-1.93 |
| map:layer nexrad | 8.7-9.9 | 9.98-9.99 | 0.88-0.99 |
| map:layer terrain | 7.9-8.5 | 9.98-9.99 | 0.79-0.85 |
| map:image redraw (fill, blit) | 7.3-7.5 | 9.98-9.99 | 0.73-0.75 |
| map:overlay nexrad | 7.3-7.3 | 9.99 | 0.73-0.73 |
| map:layer traffic | 2.3-6.3 | 9.98-9.99 | 0.23-0.63 |
| paint:MovingMap | 5.2-5.3 | 9.99 | 0.52-0.53 |
| map:layer flight_plan | 4.7-4.7 | 9.98-9.99 | 0.47-0.47 |
| map:layer range_rings | 4.2-4.3 | 9.98-9.99 | 0.42-0.43 |
| map:overlay flight_category | 4.0-4.0 | 9.99 | 0.40-0.40 |
| map:layer airports | 3.7-3.8 | 9.98-9.99 | 0.37-0.38 |
| map:perf chip | 3.6-3.6 | 9.99 | 0.36-0.36 |
| map:layer navaids | 2.7-2.8 | 9.98-9.99 | 0.27-0.28 |
| map:overlay traffic | 1.3 | 9.99 | 0.13 |
| map:overlay glide | 1.2 | 9.99 | 0.12 |
| map:layer flight_category | 0.6-0.6 | 9.98-9.99 | 0.06-0.06 |

### Per-layer split: beelink lay tug 1d (tree proto)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| map:layer fixes | 22.5-22.7 | 9.96-10.01 | 2.24-2.27 |
| map:layer airways | 17.3-18.4 | 9.96-10.01 | 1.73-1.84 |
| map:image redraw (fill, blit) | 7.7-7.8 | 9.96-10.01 | 0.77-0.79 |
| map:overlay nexrad | 7.5-7.5 | 9.98-10.01 | 0.75-0.75 |
| paint:MapGLBase | 6.2-6.3 | 9.96-10.01 | 0.62-0.63 |
| paint:MapCPUOverlay | 5.3-5.3 | 9.98-10.01 | 0.53-0.53 |
| map:layer flight_plan | 4.8-4.8 | 9.96-10.01 | 0.47-0.48 |
| map:layer range_rings | 4.1-4.2 | 9.96-10.01 | 0.41-0.42 |
| map:overlay flight_category | 4.0-4.0 | 9.98-10.01 | 0.40-0.41 |
| map:perf chip | 3.8-3.8 | 9.98-10.01 | 0.38-0.38 |
| map:layer airports | 3.6-3.6 | 9.96-10.01 | 0.36-0.36 |
| map:layer traffic | 0.9-3.0 | 9.96-10.01 | 0.09-0.30 |
| map:layer navaids | 2.9-3.0 | 9.96-10.01 | 0.28-0.30 |
| map:layer airspace | 1.9 | 19.93-20.02 | 0.10 |
| map:overlay traffic | 1.3 | 9.98-10.01 | 0.13-0.13 |
| map:overlay glide | 1.3 | 9.98-10.01 | 0.13-0.13 |
| map:layer terrain | 0.8-0.8 | 9.96-10.01 | 0.08-0.08 |
| map:layer flight_category | 0.6-0.6 | 9.96-10.01 | 0.06-0.06 |
| map:layer roads | 0.6-0.6 | 9.96-10.01 | 0.06-0.06 |

# Beelink, turn mode (pinned map keys)

### Rates and the map's cost, per configuration

Repeats as min-max. Map ms/s: every paint key of the map (exclusive, FRAME1's probe), so the prototype's
two children and, in a per-layer run, its named sections are summed. GPU: the share of the time the
process keeps the GPU's render queue busy (FRAME1's sampler). Temp, throttle and CPU MHz: the run's mean
(throttle: the share of samples with any throttle flag).

| Bench | Probe | Variant | Displays | Tree | Runs | Map ms/s | Map paints/s | ms a paint | Compose ms/s | GUI busy ms/s | SVS /s | GPU render % | Second map paints/s | Second window flush + compose ms/s | Temp C | Throttled | CPU MHz |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| beelink | att | tu | 1d | base | 1 | 154.1 | 9.99 | 15.42 | 79.0 | 868 | 29.99 | 41 | - | - | 62.2 | 0% | 2526 |
| beelink | att | tug | 1d | proto | 1 | 104.7 | 9.98 | 10.49 | 75.8 | 826 | 30.14 | 43 | - | - | 61.3 | 0% | 2695 |
| beelink | att | tugt | 1d | proto | 2 | 47.9-48.9 | 9.97-10.00 | 4.80-4.89 | 75.5-75.9 | 768-771 | 30.17-30.22 | 42-42 | - | - | 57.5-61.6 | 0% | 2446-2527 |
| beelink | att | tugt | 2d | proto | 2 | 130.2-130.2 | 9.96-9.97 | 6.53-6.54 | 73.9-74.2 | 879-882 | 29.42-29.59 | 38-39 | 9.96-9.97 | 48.2-48.9 | 63.8-64.4 | 0% | 2752-2861 |
| beelink | att | tuvgst | 1d | proto | 2 | 48.1-49.2 | 9.99-10.00 | 4.81-4.92 | 75.4-76.5 | 767-771 | 30.20-30.24 | 42-43 | - | - | 62.0-62.2 | 0% | 2557-2627 |
| beelink | lay | tugt | 1d | proto | 2 | 50.0-50.4 | 9.99-10.00 | 5.00-5.04 | 75.9-76.7 | 769-776 | 30.21 | 42-43 | - | - | 61.1-61.8 | 0% | 2487-2584 |
| beelink | rate | tugt | 1d | proto | 2 | - | 9.98-10.00 | - | - | - | 30.18-30.19 | 43-43 | - | - | 61.0-61.8 | 0% | 2465-2488 |

### The prototype's GL child (its own counters)

| Bench | Probe | Variant | Displays | Window | GL paints/s | GL paint ms/s | Uploads/s | Upload Mpx/s | ms a paint with an upload | ms a paint without |
|---|---|---|---|---|---|---|---|---|---|---|
| beelink | att | tug | 1d | EFIS | 9.98 | 4.9 | 0.04 | 0.05 | 3.23 | 0.49 |
| beelink | att | tugt | 1d | EFIS | 9.97-10.00 | 23.0-23.8 | 2.35-2.39 | 0.88-0.89 | 8.05-8.51 | 0.53-0.54 |
| beelink | att | tugt | 2d | EFIS | 9.96-9.98 | 22.6-23.0 | 2.35-2.38 | 0.88-0.89 | 7.91-8.18 | 0.54-0.54 |
| beelink | att | tugt | 2d | SECOND | 9.96-9.98 | 44.4-45.0 | 2.62-2.65 | 5.40-5.46 | 15.43-15.48 | 0.62-0.63 |
| beelink | att | tuvgst | 1d | EFIS | 10.00-10.00 | 23.1-24.7 | 2.38-2.40 | 0.90-0.91 | 7.73-8.42 | 0.65-0.66 |
| beelink | lay | tugt | 1d | EFIS | 9.99-10.00 | 23.7-24.3 | 2.39-2.41 | 0.90-0.91 | 8.23-8.41 | 0.59-0.59 |
| beelink | rate | tugt | 1d | EFIS | 9.99-10.00 | 23.0-23.7 | 2.36-2.39 | 0.88-0.89 | 8.17-8.36 | 0.53-0.53 |

### Per-layer split: beelink lay tugt 1d (tree proto)

| Section | ms/s | calls/s | ms a call |
|---|---|---|---|
| paint:MapGLBase | 9.0-9.0 | 9.99-10.00 | 0.90-0.90 |
| map:overlay nexrad | 7.1-7.1 | 9.99-10.00 | 0.71-0.71 |
| map:layer fixes | 5.5-5.5 | 2.37-2.38 | 2.30-2.30 |
| paint:MapCPUOverlay | 5.1-5.2 | 9.99-10.00 | 0.51-0.52 |
| map:layer airways | 4.5-4.6 | 2.37-2.38 | 1.89-1.96 |
| map:overlay flight_category | 3.8-3.8 | 9.99-10.00 | 0.38-0.38 |
| map:perf chip | 3.4-3.4 | 9.99-10.00 | 0.34-0.34 |
| map:layer traffic | 1.2-1.9 | 2.37-2.38 | 0.51-0.82 |
| map:overlay glide | 1.2-1.3 | 9.99-10.00 | 0.12-0.13 |
| map:overlay traffic | 1.2-1.2 | 9.99-10.00 | 0.12-0.12 |
| map:layer flight_plan | 1.1-1.2 | 2.37-2.38 | 0.48-0.49 |
| map:layer range_rings | 1.0 | 2.37-2.38 | 0.43 |
| map:layer airports | 0.9-0.9 | 2.37-2.38 | 0.37-0.38 |
| map:layer airspace | 0.9 | 12.37 | 0.07 |
| map:layer terrain | 0.8-0.8 | 9.99-10.00 | 0.08-0.08 |
| map:layer navaids | 0.7-0.7 | 2.37-2.38 | 0.30-0.30 |
| map:layer roads | 0.6-0.6 | 9.99-10.00 | 0.06-0.06 |
| map:image redraw (fill, blit) | 0.5-0.5 | 9.99-10.00 | 0.05-0.05 |
| map:layer nexrad | 0.5-0.5 | 9.99-10.00 | 0.05-0.05 |

# Gestures, Pi 5

| Gesture | Style | Tree | GUI CPU ms/s | Process CPU ms/s | Map paint ms/s (wall) | Map paint CPU ms/s | Map paints/s | ms a paint | GL child ms/s |
|---|---|---|---|---|---|---|---|---|---|
| pinch | standard | dev | 284-294 | 1321-1478 | 699-757 | 259-267 | 28.6-29.3 | 23.9-26.1 | - |
| pinch | standard | prototype | 299-381 | 370-476 | 225-294 | 214-279 | 30.6-30.7 | 7.3-9.6 | 19-24 |
| pinch | vfr | dev | 288-295 | 1440-1465 | 746-763 | 264-270 | 27.2-29.0 | 26.3-27.4 | - |
| pinch | vfr | prototype | 300-376 | 364-466 | 222-286 | 211-272 | 30.6-30.7 | 7.2-9.3 | 23-29 |
| pinch | vfr | prototype, gl_smooth | 303-377 | 367-466 | 224-286 | 214-272 | 30.6-30.7 | 7.3-9.3 | 23-29 |
| pan | standard | dev | 270-310 | 892-986 | 510-572 | 241-282 | 30.7-31.0 | 16.6-18.4 | - |
| pan | standard | prototype | 259-302 | 286-337 | 177-208 | 172-202 | 31.0 | 5.7-6.7 | 19-23 |
| pan | vfr | dev | 277-296 | 919-950 | 515-553 | 250-268 | 31.0 | 16.6-17.9 | - |
| pan | vfr | prototype | 262-288 | 293-322 | 175-195 | 171-190 | 30.0-31.0 | 5.7-6.5 | 23-26 |
| pan | vfr | prototype, gl_smooth | 264-303 | 295-339 | 178-206 | 173-202 | 31.0 | 5.7-6.7 | 22-26 |
| rotate | standard | dev | 293-301 | 750-767 | 457-463 | 267-274 | 31.0 | 14.7-14.9 | - |
| rotate | standard | prototype | 316-398 | 378-480 | 241-312 | 231-299 | 31.0 | 7.8-10.1 | 18-22 |
| rotate | vfr | dev | 291-309 | 736-763 | 445-465 | 265-282 | 31.0-31.0 | 14.4-15.0 | - |
| rotate | vfr | prototype | 311-396 | 370-476 | 233-301 | 224-289 | 31.0-31.0 | 7.5-9.7 | 20-26 |
| rotate | vfr | prototype, gl_smooth | 312-394 | 372-472 | 236-306 | 226-294 | 31.0 | 7.6-9.9 | 20-24 |

# Gestures, Beelink

| Gesture | Style | Tree | GUI CPU ms/s | Process CPU ms/s | Map paint ms/s (wall) | Map paint CPU ms/s | Map paints/s | ms a paint | GL child ms/s |
|---|---|---|---|---|---|---|---|---|---|
| pinch | standard | dev | 354-406 | 1024-1209 | 606-691 | 325-376 | 30.6-30.6 | 19.8-22.5 | - |
| pinch | standard | prototype | 469-497 | 613-653 | 374-396 | 339-357 | 30.6-30.7 | 12.2-12.9 | 42-47 |
| pinch | vfr | dev | 394-406 | 1259-1267 | 716-724 | 366-376 | 30.6-30.7 | 23.3-23.6 | - |
| pinch | vfr | prototype | 488-498 | 634-653 | 379-387 | 343-349 | 30.6-30.7 | 12.3-12.6 | 54-55 |
| pinch | vfr | prototype, gl_smooth | 465-499 | 608-657 | 359-390 | 322-352 | 30.6-30.7 | 11.7-12.7 | 52-55 |
| pan | standard | dev | 337-352 | 877-932 | 532-564 | 299-313 | 31.0-31.0 | 17.2-18.2 | - |
| pan | standard | prototype | 427-433 | 484-494 | 301-304 | 282-284 | 31.0-31.0 | 9.7-9.8 | 46-48 |
| pan | vfr | dev | 352-370 | 954-983 | 579-592 | 314-332 | 31.0-31.0 | 18.7-19.1 | - |
| pan | vfr | prototype | 430-438 | 482-503 | 296-303 | 277-284 | 31.0-31.0 | 9.5-9.8 | 54-56 |
| pan | vfr | prototype, gl_smooth | 434-439 | 489-506 | 297-302 | 278-282 | 31.0-31.0 | 9.6-9.8 | 55-58 |
| rotate | standard | dev | 404-416 | 1090-1110 | 674-683 | 374-385 | 30.9-31.0 | 21.8-22.1 | - |
| rotate | standard | prototype | 496-510 | 633-651 | 400-412 | 366-377 | 31.0 | 12.9-13.3 | 40-41 |
| rotate | vfr | dev | 383-415 | 982-1095 | 616-680 | 355-384 | 31.0-31.0 | 19.9-22.0 | - |
| rotate | vfr | prototype | 470-501 | 590-642 | 372-397 | 340-362 | 31.0 | 12.0-12.8 | 43-48 |
| rotate | vfr | prototype, gl_smooth | 499-507 | 631-651 | 395-403 | 361-368 | 31.0 | 12.7-13.0 | 48-49 |

The Beelink's first gesture set (`gestures-q2-alaska-charts`) drew its VFR runs on the Alaska charts pack, with no chart under the feed; it is kept in the raw data and not used.
