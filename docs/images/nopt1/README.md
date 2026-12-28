# NOPT1: the course reversal question (pyEfis #1055)

Offscreen renders of the FPL page at 649 x 993, the size `test_hold_editor.py`
uses, on the KTYS RNAV (GPS) RWY 23L plan as it loads (`_ktys_r23l`), with
the engine keys set by hand (FPLSTATE 2 = DIRECT, FPLACTLEG 1 = GOODL).

- `1_asked_direct_to_goodl.png` -- Direct-To GOODL, the course reversal (`HF`)
  not yet begun: the banner above the soft keys.
- `2_after_cleared_straight_in.png` -- after Cleared Straight In: the row reads
  `GOODL IAF`, the banner is gone.
- `3_after_fly_the_course_reversal.png` -- after Fly the Course Reversal: the
  row still reads `GOODL IAF HOLD`, the banner is gone.

The plan name `T`, `LOI` and `DTK 360` are the test fixture's (no RAIM, no
engine course), not part of this change.

Made with this file, saved as
`tests/instruments/flight_plan/test_zz_render_nopt1.py` (not committed), and

```
LD_LIBRARY_PATH=<qt runtime libs> QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. \
  python3 -m pytest tests/instruments/flight_plan/test_zz_render_nopt1.py -o addopts=""
```

```python
import os
from PyQt6.QtGui import QFontDatabase
from tests.instruments.flight_plan.test_hold_editor import page  # noqa: F401
from tests.instruments.flight_plan import test_hold_editor as t

FONTS = "/paperclip/.local/lib/python3.13/site-packages/matplotlib/mpl-data/fonts/ttf"
OUT = os.environ.get("NOPT1_OUT", "docs/images/nopt1")


def test_render(page):
    for f in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        QFontDatabase.addApplicationFont(os.path.join(FONTS, f))
    page.font_family = "DejaVu Sans"
    t._ktys_loaded(page)
    t._at(page, 2, 1)
    page.grab().save(os.path.join(OUT, "1_asked_direct_to_goodl.png"))
    page._cleared_straight_in_active()
    t._at(page, 2, 1)
    page.grab().save(os.path.join(OUT, "2_after_cleared_straight_in.png"))
    page._plan, *_ = t._ktys_r23l()
    page._commit()
    t._at(page, 2, 1)
    page._fly_course_reversal()
    page.grab().save(os.path.join(OUT, "3_after_fly_the_course_reversal.png"))
```
