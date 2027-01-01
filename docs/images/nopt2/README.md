# NOPT2: change the answer until the fix is reached (pyEfis #1092)

Offscreen renders of the FPL page at 649 x 993, the size `test_hold_editor.py`
uses, on the KTYS RNAV (GPS) RWY 23L plan as it loads (`_ktys_r23l`), with
the engine keys set by hand (FPLSTATE 2 = DIRECT, FPLACTLEG 1 = GOODL).

- `1_asked_direct_to_goodl.png` -- Direct-To GOODL, not yet answered: NOPT1's
  question, unchanged.
- `2_after_cleared_straight_in.png` -- after Cleared Straight In: the row reads
  `GOODL IAF` and the strip stays up, `STRAIGHT IN AT GOODL`, with
  Fly the Course Reversal.
- `3_changed_to_fly_the_course_reversal.png` -- after pressing it: the row
  reads `GOODL IAF HOLD` again and the strip reads `HOLD AT GOODL`, with
  Cleared Straight In.
- `4_circuit_begun.png` -- FPLPHASE `HOLD`: the strip is gone.
- `5_procedure_turn_after_fly.png` -- the same plan with GOODL coded as a
  procedure turn (`PI`), after Fly the Course Reversal: `PROCEDURE TURN AT GOODL`.

The plan name `T`, `LOI` and `DTK 360` are the test fixture's (no RAIM, no
engine course), not part of this change.

Made with this file, saved as
`tests/instruments/flight_plan/test_zz_render_nopt2.py` (not committed), and

```
LD_LIBRARY_PATH=<qt runtime libs> QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. \
  python3 -m pytest tests/instruments/flight_plan/test_zz_render_nopt2.py -o addopts=""
```

```python
import os
from PyQt6.QtGui import QFontDatabase
from tests.instruments.flight_plan.test_hold_editor import page  # noqa: F401
from tests.instruments.flight_plan import test_hold_editor as t

FONTS = "/paperclip/.local/lib/python3.13/site-packages/matplotlib/mpl-data/fonts/ttf"
OUT = os.environ.get("NOPT2_OUT", "docs/images/nopt2")


def test_render(page):
    for f in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        QFontDatabase.addApplicationFont(os.path.join(FONTS, f))
    page.font_family = "DejaVu Sans"
    goodl, *_ = t._ktys_loaded(page)
    t._at(page, 2, 1)
    page.grab().save(os.path.join(OUT, "1_asked_direct_to_goodl.png"))
    page._cleared_straight_in_active()
    t._at(page, 2, 1)
    page.grab().save(os.path.join(OUT, "2_after_cleared_straight_in.png"))
    page._fly_course_reversal()
    t._at(page, 2, 1)
    page.grab().save(os.path.join(OUT, "3_changed_to_fly_the_course_reversal.png"))
    t._at(page, 2, 1, "HOLD")
    page.grab().save(os.path.join(OUT, "4_circuit_begun.png"))
    page._plan.segments[0].legs[0] = goodl.copy(pt="PI", crs=53.0, dst=10.0)
    page._commit()
    t._at(page, 2, 1)
    page._fly_course_reversal()
    page.grab().save(os.path.join(OUT, "5_procedure_turn_after_fly.png"))
```
