"""Render the autopilot panel and mode strip for the Autopilot wiki page.

The widgets are the shipped ones (pyefis.instruments.autopilot), drawn
offscreen against the in-memory FIX database. The keys are defined as
fix-gateway's autopilot.yaml defines them (the tables in
tests/instruments/autopilot/), and the autopilot
reports: AP, FD and YD on, GPS lateral, a VS climb at 500 ft/min with ALT
armed for 6,500 ft.

    GENERATE_SCREENSHOTS=1 PYTHONPATH=src QT_QPA_PLATFORM=offscreen \\
        python -m pytest docs/images/autopilot/render_autopilot.py --no-cov -q -s
"""

import os

import pytest

from pyefis.instruments import autopilot as ap
from pyefis.instruments.autopilot import fma
from tests.instruments.autopilot.test_autopilot_panel import ALL_CAPS, CONTRACT
from tests.screenshots import generate_screenshots as gs

HERE = os.path.dirname(__file__)

# The mode strip also reads APALTREF (autopilot.yaml; tests/instruments/
# autopilot/conftest.py), which the panel does not.
KEYS = dict(CONTRACT, APALTREF=("int", -1000, 60000, 0, 2000))

STATE = {
    "APCAPS": ALL_CAPS,
    "APENG": True, "FDENG": True, "YDENG": True,
    "APLAT": "GPS", "APLATARM": "",
    "APVERT": "VS", "APVERTARM": "ALT",
    "APALTCAP": False, "APALTREF": 6500, "APMSG": "",
    "HEADBUG": 271.0, "VSSEL": 500, "IASSEL": 110.0, "ALTSEL": 6500,
    "HEAD": 271.4, "VS": 480.0, "IAS": 112.6, "ALT": 4130.0,
}


def _seed(fix):
    for key, (dtype, lo, hi, initial, tol) in KEYS.items():
        fix.db.define_item(key, key, dtype, lo, hi, "", tol, "")
        fix.db.set_value(key, initial)
    for key, value in STATE.items():
        fix.db.set_value(key, value)
    for key in set(KEYS) | set(STATE):
        item = fix.db.get_item(key)
        item.old = item.bad = item.fail = False


def _grab(qtbot, widget, size, name):
    widget.resize(*size)
    widget.show()
    qtbot.waitExposed(widget)
    qtbot.wait(300)
    out = os.path.join(HERE, name)
    assert widget.grab().save(out), f"failed to save {out}"
    print(f"wrote {out} {size}")


@pytest.mark.skipif(not gs.GENERATE, reason="set GENERATE_SCREENSHOTS=1 to render")
def test_render_autopilot(fix, qtbot):
    gs._load_fonts()
    _seed(fix)

    panel = ap.AutopilotPanel()
    qtbot.addWidget(panel)
    _grab(qtbot, panel, (600, 260), "autopilot_panel.png")

    strip = fma.ModeAnnunciator()
    qtbot.addWidget(strip)
    _grab(qtbot, strip, (600, 44), "ap_annunciator.png")
