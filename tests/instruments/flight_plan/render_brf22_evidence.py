#  SPDX-License-Identifier: GPL-2.0-or-later
"""Renders docs/images/brf22/*.png (BRF22, pyEfis #803) at the Beelink's
Flight Plan pane size, 649 x 993. Not collected by pytest (no test_ prefix);
run it explicitly:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python -m pytest \\
        tests/instruments/flight_plan/render_brf22_evidence.py --no-cov -q

``EVIDENCE_FONT_DIR`` names a directory of .ttf files to register first,
for a machine with no system fonts.
"""

import datetime
import glob
import os

from PyQt6.QtGui import QFontDatabase

from tests.instruments.flight_plan.test_hold_editor import (  # noqa: F401
    _flying, page)

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "images", "brf22")
UTC = datetime.timezone.utc


def _save(page, name):
    page.grab().save(os.path.join(OUT, name))


def test_render(page):
    for ttf in glob.glob(os.path.join(os.environ.get("EVIDENCE_FONT_DIR", ""), "*.ttf")):
        QFontDatabase.addApplicationFont(ttf)
    os.makedirs(OUT, exist_ok=True)
    now = [datetime.datetime(2026, 12, 25, 15, 17, 26, tzinfo=UTC)]
    page._utc_now = lambda: now[0]
    page._open_hold_editor(1)
    _save(page, "1_editor_no_efc.png")
    page._hold_edit_efc()
    page._modal["value"] = "1530"
    _save(page, "2_efc_keypad.png")
    page._modal_enter()
    _save(page, "3_editor_efc_set.png")
    page._hold_insert()
    page._message = ""
    _flying(page, "HOLD", 3)
    _save(page, "4_holding_countdown.png")
    now[0] = datetime.datetime(2026, 12, 25, 15, 32, 10, tzinfo=UTC)
    _save(page, "5_holding_efc_passed.png")
