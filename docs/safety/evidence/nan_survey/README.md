# Evidence: a NaN on a float key

Evidence for `../../nan_float_key_survey.md` (FHA GW-7, O16). Nothing here is certified, approved
or compliant with any standard; it is engineering evidence for Experimental Amateur-Built use.

## pyEfis widgets: `nan_probe.py`

Builds each primary-flight and engine widget against the pyEfis test database (`conftest.py`'s
`fix` fixture), gives its key a finite value, writes NaN with clean flags the way the client stores
`KEY;nan;00000`, and paints it. Each case runs in its own process with a real `QApplication` and no
test harness, so an exception in a slot or a paint reaches PyQt6 as it does on the glass: exit -6
is the process abort.

From a pyEfis checkout at `dev` 19f0319d, with Qt's libraries and fonts available:

    NAN_PROBE_OUT=/tmp/nan QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD/src \
        python3 docs/safety/evidence/nan_survey/nan_probe.py

It prints one line per case (exit status, the last stage reached, the exception) and writes a
`<case>_before.png` and `<case>.png` (after the NaN) per case. One case:
`python3 .../nan_probe.py hsi_head`. The output at 19f0319d (the same as at cdc05d4e, where it was first run, apart from the `numeric_hmm` case, which is new):

    airspeed_tape    exit=-6   last=BUILT    ValueError: cannot convert float NaN to integer
    altimeter_tape   exit=-6   last=BUILT    ValueError: cannot convert float NaN to integer
    hsi_head         exit=-6   last=WROTE    ValueError: cannot convert float NaN to integer
    heading_display  exit=-6   last=WROTE    ValueError: cannot convert float NaN to integer
    wind_hwind       exit=-6   last=WROTE    ValueError: cannot convert float NaN to integer
    numeric_hmm      exit=-6   last=WROTE    ValueError: cannot convert float NaN to integer
    (every other widget case: exit=0, last=PAINTED)
    arc_alarm_then_nan     ... BEFORE #ff0000 AFTER #ffffff VALUE nan   (and the bar and numeric gauges)
    restart_airspeed_tape, restart_altimeter_tape, restart_hsi_head: abort (exit 134 from a shell)

`BUILT` means the widget painted its finite value; `WROTE` that the NaN write returned. An abort
after `BUILT` is in the value slot; after `WROTE`, in the paint.

## The images

- `widgets_before_after.png`: each widget, left with its finite value, right after the NaN. A dark
  red panel is a case whose process aborted. Rendered at 19f0319d.
- `ai_pitch_nan_runs.png`: the attitude indicator, `ai_pitch_nan_then_roll`, two of 8 runs: PITCH
  10 deg, then NaN, then ROLL 30 deg, then PITCH -5 deg, then both 0 after 20 frames. Six of the
  8 runs looked like run 1 at the NaN (sky, no horizon, no ladder), two like run 7 (the last pitch
  held). Qt's handling of a NaN angle is undefined, so the picture varies between runs. Rendered
  at cdc05d4e; `ai_widget.py` is the same at 19f0319d, where one more run gave the sky picture.

## fix-gateway: `fixgw_test_annunciate_nan.py`, `fixgw_test_cas_nan.py`

Two tests for a fix-gateway checkout at `dev` a6b7352f. Copy each into the folder its docstring
names and run it with pytest; all three tests fail on that `dev`:

- a fuel tank in low alarm, then `nan` through `plugin_write`: the alarm is cleared, flags clean;
- a healthy tank, then `nan`: no alarm is raised;
- a NaN `NAVSRC`: the CAS cycle raises `ValueError`, which the plugin's loop catches by skipping
  that cycle's publish.

They are probes of the current behaviour, not proposed tests: the tests for the fix belong to the
fix.
