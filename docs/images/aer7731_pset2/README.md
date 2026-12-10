# PSET2 bench evidence: the pitch offset from the system menu (AER-7731, pyEfis#761)

Captured on the Beelink, 2026-12-10, 16:29-16:33 UTC, in a **private session**. Nothing
live was touched: the bench's own pyEfis and fix-gateway kept running.

- **Gateway:** fix-gateway#486 (`aer-7731/pset2-pyefis-writer` at `3f26fd6c`), its shipped
  database, netfix on 127.0.0.1:3497, `state_persist` holding `PITCHSET`, and the real
  `rpi_bno055` plugin.
- **Sensor:** neither bench has a BNO055, so `kit/stub/Adafruit_BNO055/BNO055.py` stands in for
  the driver with a sensor held level. The plugin's own code adds the offset, so the pitch the
  PFD shows is exactly the `PITCHSET` the plugin applies. The BNO055 hardware itself was not
  exercised.
- **Display:** this branch's pyEfis on a private Xvfb (`:47`, 1920x1080, `+extension GLX`),
  with a scratch copy of the bench's served config pointed at port 3497. Air data comes from
  `kit/feed.py`, which writes no attitude key and never `PITCHSET`.
- **Input:** the menu was opened with a `SYSMENU` rising edge on the private netfix, and
  driven with `xdotool` clicks on `:47`.

Full frames are scaled from 1920x1080 to 1280x720. Menu crops are 1:1.

| File | What it shows |
|---|---|
| `01_before_pfd.png` | Before: `PITCHSET` 0.0, pitch 0 on the level sensor |
| `02_menu_top_level.png` | The top level: Data Status, About, Screens, Setup, Close. No pitch control |
| `03_setup_page.png` | Setup, one level down: Pitch Offset |
| `04_pitch_page_zero.png` | The page shows the offset when it is zero, and the bound. Confirm is disabled |
| `05_adjusted_not_sent.png` | 50 steps of +0.1 deg: New +5.0 deg, "Not set until Confirm". The gateway read `@rPITCHSET;0.0` and `@rPITCH;0.0` here |
| `06_discarded_by_tap_outside.png` | A tap outside the card, then reopened: the +5.0 is gone and the gateway still holds 0.0. pyEfis logged `pitch offset: unconfirmed +5.0 deg discarded` |
| `07_confirmed_read_back.png` | +5.0 stepped again and confirmed: "Gateway now holds +5.0 deg", read back from the gateway |
| `08_confirmed_pfd.png` | The whole screen after Confirm: 5 deg nose-up on the level sensor. The gateway read `@rPITCHSET;5.0;00000` and `@rPITCH;5.0;00000` |
| `12_attitude_before_after.png` | The attitude indicator, 1:1, before (left) and after Confirm (right, dimmed by the menu) |
| `09_after_pyefis_and_gateway_restart.png` | Both processes stopped (port 3497 closed) and started again. The gateway read `@rPITCHSET;5.0` and `@rPITCH;5.0` before pyEfis came up. The page and the PFD show +5.0 |
| `10_failed_key_unavailable.png` | `PITCHSET` written with the fail flag on the private gateway: the open page goes unavailable and every control is disabled. `rpi_bno055` logged `PITCHSET is old, bad or failed; pitch offset not applied`, and `@rPITCH` read 0.0 |
| `11_setup_entry_unavailable.png` | Back on Setup with the key failed: "Pitch Offset unavailable", disabled |

pyEfis logged these lines at the confirm:

```
pitch offset: +5.0 deg confirmed (was +0.0); reading back
pitch offset: the gateway holds +5.0 deg
```

and the private gateway's `persist_state.json` held `{"PITCHSET": 5.0}`.

## Found on the way

`rpi_bno055` had not started on any install since the plugin base gained its `loop_body()`
template. The gateway logged `Problem Starting Plugin: bno055 - fixgw.plugins.rpi_bno055:
override run() or loop_body()`. fix-gateway#486 fixes this for `rpi_bno055`. Five other
`rpi_*` plugins make the same call and still do not start.

## Regenerate

`kit/ctl.sh` is the session. Copy this branch's `src`, fix-gateway#486's tree as `fgwsrc/`, and
`kit/*` to `~/bench-scratch/aer7731` on the Beelink, then run:

```
ctl.sh setup; ctl.sh gw; ctl.sh feed; ctl.sh app
ctl.sh net "SYSMENU;1;0000"; ctl.sh net "SYSMENU;0;0000"
ctl.sh click 1640 224        # Setup
ctl.sh click 1640 69         # Pitch Offset
DISPLAY=:47 xdotool mousemove 1772 160 click --repeat 50 --delay 150 1   # +0.1 x 50
ctl.sh click 1640 213        # Confirm
ctl.sh grab NAME             # any step
ctl.sh stop-app; ctl.sh stop-gw; ctl.sh gw; ctl.sh app                  # the restart
ctl.sh net "PITCHSET;5.0;0010"                                         # fail flag (abfs order)
ctl.sh down
```

The click coordinates are for the 1920x1080 private display at the bench's 3.8 px/mm.
