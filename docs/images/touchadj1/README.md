# TOUCHADJ1 bench evidence (AER-9579, pyEfis #1192)

A finger drag on the value that holds edit focus. Bill chose drag over on-screen pads on
2026-12-31. The prototype clips of both are at commit `91408855`, under this directory.

## How it was driven

Bench: the Beelink simulator bench on 2026-12-31. The branch was staged with
`bench-deploy.sh --ref` at `4db36a54` and run on the live PFD screen. X-Plane was off.

Input is a **real touchscreen contact**, not a mouse. `touch.py` writes multitouch
(protocol B) events into the panel's own evdev node, the Weida CoolTouch at
`/dev/input/by-id/usb-Weida_Hi-Tech_CoolTouchR_System-event-if00`. X's libinput reads that node
as it reads the glass (`Xorg.0.log`: "type: TOUCHSCREEN"), so pyEfis gets what a finger
delivers. The panel is 477 x 268 mm at 1920 x 1080, so 4.0 px/mm: one step is 16 px of travel.

**The encoder keys are silent.** `ENC3`, `ENC4` and `BTN3` read `0`, `0` and `False` before
and after every run (`bench/run_*.txt`). Values were read over netfix on 127.0.0.1:3490 and
written back afterwards.

## Results

| Value | Run | Before -> after | Evidence |
|---|---|---|---|
| HSI HDG (heading bug) | `run.sh` | 0 -> 6 (up 100 px) -> 3 (down 50 px) | `bench/01_hdg_drag.png` |
| Selected altitude (tape) | `run.sh` | 3000 -> 7000 sideways (outer, 4 x 1000) -> 7200 up (inner) | `bench/02_altsel_outer.png` |
| A swipe across the unfocused ALT SEL | `run.sh` | 7200 -> 7200 (unchanged) | `bench/run_pfd.txt` |
| Selected VS (VSI) | `run.sh` | 0 -> 300 | `bench/03_vssel_drag.png` |
| Altimeter setting | `run.sh` | 29.92 -> 29.94 | `bench/05_baro_drag.png` |
| IAS bug (airspeed tape), IAS fed live | `run_ias_tape.sh` | 100 -> 103 | `bench/04_iassel_drag.png` |
| Autopilot HDG, VS, ALT SEL boxes | `run2.sh` | HEADBUG 9 -> 12, VSSEL 300 -> 600, ALTSEL 7200 -> 7500 | `bench/12_*`, `13_*`, `14_*` |
| Autopilot IAS box | `run2.sh` | IASSEL 0 -> 4 by touch, then -> 6 by two wheel notches (same path) | `bench/21_ias_box.png` |
| NAV1 CRS (Radio tab) | `run2.sh` | 0 -> 3 | `bench/15_nav1crs_drag.png` |
| COM1 standby, fed live | `run_radios.sh` | request `COMSTDFREQSET1` 121.575 from 121.500 (3 x 25 kHz) | `bench/16_com1stby_drag.png` |
| NAV1 standby, fed live | `run_radios.sh` | request `NAV1STDFREQSET` 110.650 from 110.50 (3 x 50 kHz) | `bench/17_nav1stby_drag.png` |

**A held finger pushes nothing** (`run_hold.sh`, at `5352d57a`, after the Safety and Compliance ruling that
the hold may push only a digit entry). On the focused baro at 29.94, a 1.5 s hold left it at 29.94, where the
push would have set standard (`bench/07_baro_after_hold.png`). Holds on ALT SEL and HDG also wrote nothing.
With X-Plane off, though, `ALT` and `HEAD` are invalid, and a sync from an invalid value writes nothing anyway.
So for those two the evidence is the unit tests (`test_a_held_finger_never_syncs_altsel`,
`test_a_held_finger_never_syncs_hdg_or_crs`), not the bench. The first runs, at `4db36a54`, predate the
ruling: in them a baro hold did set standard.

`bench/touch_sheet.png` puts the frames side by side (`bench/sheet.py`).

**Fed live:** with X-Plane off, the radios' frequencies and `IAS` go old within seconds.
Every instrument refuses to step from an old or unavailable value (NANDISP1), with the knob
and the mouse wheel too. The check: two wheel notches on the focused NAV1 standby and on the
tape's IAS box changed nothing. So those runs keep the source key fresh from a feeder for the
length of the drag (`run_radios.sh`, `run_ias_tape.sh`).

## Not exercised on the bench, and why

- **The bank bug.** The bench panel's attitude indicator has `touch_edit` off, so the bank
  scale takes no focus there. A real `AI` is dragged through the filter in
  `tests/instruments/ai/test_bank_bug.py::test_finger_drag_on_the_focused_scale_steps_the_bug`
  (three 5 degree steps).
- **The map range.** Its range text takes focus from the panel key (`focus: MAPRANGE`), never
  from a touch, and its RANGE - / + buttons already set it by touch. Once the key has focused
  it, a drag on the text works through the touch-event path, which the map receives
  (`test_touch_events_drag_like_the_mouse`).
- **The transponder code** opts out (`touch_adjust = False`). Its touch path is its own
  keypad, and a touch on the focused code closes the entry.
- **The flight-plan page** opts out. Its list scroll, taps and plate drag win.
- **A `numeric_display` with digit entry** is not on the bench panel. The confirm-by-touch
  case is `test_hold_still_is_the_push_and_confirms_by_touch_alone`.
- **The Pi 5 (eglfs).** No touchscreen is attached there, so this is untested on eglfs.

## Commands

```sh
B=pyefis@10.110.10.241
scp touch.py $B:/tmp/touchadj1_touch.py
for s in run.sh run2.sh run_radios.sh run_ias_tape.sh run_hold.sh; do scp $s $B:/tmp/touchadj1_$s; done
ssh $B 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run.sh /tmp/touchadj1_run'
ssh $B 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run2.sh /tmp/touchadj1_run2'
ssh $B 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run_radios.sh'
ssh $B 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run_ias_tape.sh'
ssh $B 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run_hold.sh'
```

`run_radios.sh` and `run_ias_tape.sh` write under `/tmp/touchadj1_run4` and `_run5`.
