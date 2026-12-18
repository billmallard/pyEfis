#  SPDX-License-Identifier: GPL-2.0-or-later
"""Render the APTGT2 evidence sheet offscreen (see README.md beside this file).

Drives the real VSI_PFD (top row, 64 x 440) and Alt_Trend_Tape (bottom row,
67 x 393, its size on the Beelink PFD at 1920 x 1080) from an in-memory FIX
database (tests/mock_db), one panel per state, and writes vssel_box.png here
(2x, nearest neighbour).
"""

import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [os.path.join(ROOT, "src"), ROOT]

import tests.mock_db.client  # noqa: E402
import tests.mock_db.scheduler  # noqa: E402
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler

from PyQt6.QtCore import QRectF, Qt  # noqa: E402
from PyQt6.QtGui import (QColor, QFont, QFontDatabase, QImage,  # noqa: E402
                         QPainter)
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

import pyavtools.fix as fix  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
for ttf in glob.glob(os.path.join(os.environ.get("FONT_DIR", ""), "*.ttf")):
    QFontDatabase.addApplicationFont(ttf)
fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})

from tests.instruments.autopilot.conftest import AFC1_KEYS, INITIAL  # noqa: E402

for key, dtype, lo, hi, tol in AFC1_KEYS:
    fix.db.define_item(key, key, dtype, lo, hi, "", tol, "")
fix.db.define_item("VS", "VS", "float", -10000, 10000, "ft/min", 2000, "")

from pyefis.instruments import vsi  # noqa: E402
from tests.instruments.altimeter.test_altsel import _Host  # noqa: E402

ROWS = [(vsi.VSI_PFD, 64, 440), (vsi.Alt_Trend_Tape, 67, 393)]
W = max(w for _c, w, _h in ROWS)
SCALE = 2


class _Screen(_Host):
    def get_config_item(self, _name):
        return None


def put(key, value=None, old=False, bad=False, fail=False):
    item = fix.db.get_item(key)
    if value is not None:
        item.value = value
    item.old, item.bad, item.fail = old, bad, fail


def reset():
    for key, dtype, *_ in AFC1_KEYS:
        put(key, INITIAL[dtype])
    put("APENG", True)
    put("APVERT", "VS")
    put("VSSEL", 500)
    put("VS", 480.0)


def vs_active():
    """reset() as is: VS the active mode, VSSEL +500."""


def alt_mode():
    put("APVERT", "ALT")
    put("VSSEL", -700)
    put("VS", 0.0)


def unset():
    put("VSSEL", fail=True)
    put("APVERT", "PIT")


def vs_failed():
    put("VS", fail=True)


CASES = [
    ("VS active\n+500", vs_active, None),
    ("ALT hold\n-700 white", alt_mode, None),
    ("VSSEL failed\ndashes", unset, None),
    ("touched\n(focus ring)", vs_active, "focus"),
    ("knob +2 inner\n-> +700", vs_active, "step"),
    ("VS failed\nX, box stays", vs_failed, None),
    ("vs_box: false", vs_active, "off"),
]


def render(setup, action, cls, w_px, h_px):
    reset()
    setup()
    host = _Screen()
    host.setStyleSheet("background: #203040")
    w = cls(host)
    host.instruments[0] = w
    host.resize(w_px, h_px)
    w.resize(w_px, h_px)
    host.show()
    host.encoder_controller.configure_inputs(None)
    app.processEvents()
    if action in ("focus", "step"):
        assert host.encoder_controller.focus_key("VSSEL")
    if action == "step":
        host.encoder_controller.changed(2)
    if action == "off":
        w.vs_box = False
    if hasattr(w, "_redraw_now"):
        w._redraw_now()
    app.processEvents()
    img = host.grab().toImage()
    host.encoder_controller.release_focus()
    host.close()
    return img


def main():
    label_h = 40
    gap = 16
    row_h = [h for _c, _w, h in ROWS]
    sheet = QImage((W + gap) * len(CASES) + gap,
                   label_h + sum(row_h) + gap * len(ROWS),
                   QImage.Format.Format_RGB32)
    sheet.fill(QColor(16, 16, 16))
    p = QPainter(sheet)
    f = QFont("DejaVu Sans")
    f.setPixelSize(9)
    p.setFont(f)
    for i, (text, setup, action) in enumerate(CASES):
        x = gap + i * (W + gap)
        y = label_h
        for cls, w_px, h_px in ROWS:
            p.drawImage(x, y, render(setup, action, cls, w_px, h_px))
            y += h_px + gap
        p.setPen(QColor(Qt.GlobalColor.white))
        p.drawText(QRectF(x - gap / 2, 2, W + gap, label_h - 4),
                   int(Qt.AlignmentFlag.AlignCenter), text)
    p.end()
    sheet = sheet.scaled(sheet.width() * SCALE, sheet.height() * SCALE,
                         Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.FastTransformation)
    out = os.path.join(HERE, "vssel_box.png")
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main()
