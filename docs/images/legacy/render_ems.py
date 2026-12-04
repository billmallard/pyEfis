"""Render the stock EMS screen for the Legacy wiki page.

The stock EMS carries the GL attitude bundle (virtual_vfr), which does not
start under the offscreen Qt platform. This renders the rest of the screen
from the shipped config, the same way tests/screenshots/generate_screenshots.py
renders the other preset screens, with the attitude bundle left out. Four
cylinders are defined (CHT11-14, EGT11-14), so the EGT and CHT groups draw
four bars each.

    GENERATE_SCREENSHOTS=1 PYTHONPATH=src QT_QPA_PLATFORM=offscreen \\
        python -m pytest docs/images/legacy/render_ems.py --no-cov -q -s
"""

import os
import re

import pytest

from tests.screenshots import gui
from tests.screenshots import generate_screenshots as gs

OUT = os.path.join(os.path.dirname(__file__), "screen_ems.png")
_CYLINDER_KEY = re.compile(r"^(CHT|EGT)1\d+$")


@pytest.mark.qt_no_exception_capture
@pytest.mark.skipif(not gs.GENERATE, reason="set GENERATE_SCREENSHOTS=1 to render")
def test_render_stock_ems(fix, qtbot):
    gs._load_fonts()
    gs._seed_extra(fix)
    gs._auto_define_missing(fix)
    # The cylinder groups count the CHT1c/EGT1c keys that exist; the
    # auto-define wrapper would invent them up to the limit. Leave those
    # undefined past the four that _seed_extra defines.
    wrapped = fix.db.get_item

    def get_item(key):
        if _CYLINDER_KEY.match(str(key)) and not _seeded(key):
            raise KeyError(key)
        return wrapped(key)

    def _seeded(key):
        return int(str(key)[4:]) <= 4

    fix.db.get_item = get_item
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})

    config, prefs = gs._assemble_real_config()
    prefs.setdefault("enabled", {})["BUTTONS"] = False
    screen_cfg = dict(config["screens"]["EMS"])
    screen_cfg["instruments"] = [
        ins for ins in screen_cfg.get("instruments", [])
        if not gs._is_button_chrome(ins)
        and "virtual_vfr" not in str(ins.get("type", ""))
    ]

    W, H = 1280, 720
    test_config = {
        "main": dict(config["main"], screenWidth=W, screenHeight=H),
        "screens": {"TEST": screen_cfg},
    }
    gui.initialize(test_config, gs.REAL_CONFIG, prefs, fullscreen=False)
    screen = gui.mainWindow.scr.object
    screen.resize(W, H)
    qtbot.wait(400)
    assert screen.grab().save(OUT), f"failed to save {OUT}"
    print(f"wrote {OUT} ({W}x{H})")
    gui.mainWindow.close()
