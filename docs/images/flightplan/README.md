# Flight plan pictures

For [Flight Plan](../../wiki/Flight-Plan.md). All are the right-hand tab column
cropped out of a 1920 x 1080 frame of the simulator bench (the Beelink, X11),
box (1248, 0, 1920, 1080).

| File | How |
|---|---|
| `bench_fpl_tab_hold.png` | x11grab frame `051754_hold_fpl_tab_2.png` from sim-bench session `20d2be0fe03b` (2026-12-01, in the WINCH hold, pyEFIS `dev` c12393a7), taken by [`../hsi/bench_flight/docs_flight.py`](../hsi/bench_flight/docs_flight.py) after it touched the Flight Plan tab. Its event log is [`../hsi/bench_flight/flight4_events.log`](../hsi/bench_flight/flight4_events.log). |
| `bench_fpl_susp_map.png` | Ground capture, 2026-11-30 12:0x UTC, no flight: touch the Flight Plan tab. The bench had a plan loaded (VXV-PENCE, suspended at the missed approach point), which was left as found. |
| `bench_add_wpt.png` | Then touch ADD WPT. |
| `bench_direct_to.png` | Then X, then DIRECT TO. |
| `bench_catalog_one_route.png` | Then X, then CATALOG (one stored route on the bench). |
| `bench_fpl_menu.png` | 2026-11-30: from the Flight Plan tab, MENU. Closed with Cancel, then the Map tab touched again. |

The ground captures were taken outside sim-bench flying hours with the bench
lock held. `bench_add_wpt.png`, `bench_direct_to.png` and
`bench_catalog_one_route.png` are from 2026-11-07, on pyEFIS `dev` (the bench
checkout read `5abf28d`; `src/` is identical from `980497e` to `c8d7ede`).
`bench_fpl_susp_map.png` and `bench_fpl_menu.png` are from 2026-11-30, on `dev`
`83bc8ab`; the bench panel names no plates pack, so it has no CHARTS key. Each step was a
touch (`xdotool mousemove X Y click 1`) followed by pyEFIS's own screenshot
(`kill -USR1 <pyefis pid>`, written to `/tmp/pyefis_screenshot.png`). That
grab draws the synthetic-vision area white, which is outside these crops. The
bench was left on the Map tab with its plan as found; each session's final grab
is byte-identical to the one taken before its first touch.

The nav status line on the page is `../nav_status/contact_sheet_3x.png`, a
render with its own README.
