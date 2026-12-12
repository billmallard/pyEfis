# BRF21: user waypoint by VOR radials (AER-7926)

Offscreen grabs of the flight-plan instrument at 800x480, the user-waypoint
creator on the Entry page's User tab. Navaids pack: VTU (15E) and RZS (14E),
real NASR rows, the same fixture the widget tests use
(`_radial_widget` in `tests/instruments/flight_plan/test_flight_plan.py`).

- `1-ref-vor.png`: the new REF VOR step after COMMENT, with VTU typed.
- `2-do-not-cross.png`: VTU 360 and RZS 270 refused; the field reopens with
  the reason on its own line above the keypad.
- `3-created.png`: VTU 360 crossing RZS 090 saved as XING, listed on the
  User tab.

Regenerate:

    LD_LIBRARY_PATH=<qt libs> QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. \
        FONT_DIR=<dir of DejaVu .ttf> python3 -m pytest \
        docs/images/brf21/render_brf21.py --no-cov -p no:cacheprovider -q
