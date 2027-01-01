"""Renders the FUELQt.redDepth red band on the bar and arc gauges (FUELT2d,
AER-8269), and the same gauges with no band for the A/B against dev.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. \
        python3 docs/aer-8269-evidence/render_evidence.py OUT_DIR [--sheets]

Each case is a 0-39 gal tank (FUELQ1, Min 0, Max 39) drawn offscreen at the
size below. Cases named nb_* carry no band and are the ones compared
byte-for-byte against dev; --sheets also writes the labelled 2x sheets used
in the PR body.
"""

import os
import sys

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication(sys.argv)

# The in-memory FIX db, as the test suite's conftest.py patches it.
import tests.mock_db.client  # noqa: E402
import tests.mock_db.scheduler  # noqa: E402
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
import pyavtools.fix as fix  # noqa: E402
from pyefis.instruments import gauges  # noqa: E402

AUX_NEW = "Min,Max,lowWarn,lowAlarm,redDepth"
AUX_OLD = "Min,Max,lowWarn,lowAlarm"

# The stock fuel tank bar options
# (includes/bars/vertical/fuel_info_...yaml common_options).
STOCK_BAR = dict(show_units=True, small_font_percent=0.060,
                 big_font_percent=0.085, bar_width_percent=0.5,
                 line_width_percent=0.7, text_gap=8, decimal_places=1)

KINDS = {
    "vbar": (gauges.VerticalBar, (90, 320), STOCK_BAR),
    "hbar": (gauges.HorizontalBar, (260, 130), dict(decimal_places=1)),
    "arc": (gauges.ArcGauge, (260, 130), dict(decimal_places=1)),
}

# name: (aux list, redDepth, lowWarn, lowAlarm, value, caption)
CASES = {
    "nb_limits_20": (AUX_OLD, None, 10, 5, 20.0, "today, 20 gal"),
    "nb_zero_20": (AUX_NEW, 0, 10, 5, 20.0, "redDepth 0, 20 gal"),
    "nb_plain_20": (AUX_OLD, None, None, None, 20.0, "no limits, 20 gal"),
    "band_limits_20": (AUX_NEW, 4, 10, 5, 20.0, "band 4, 20 gal"),
    "band_limits_0": (AUX_NEW, 4, 10, 5, 0.0, "band 4, 0 gal"),
    "band_plain_20": (AUX_NEW, 4, None, None, 20.0, "band 4, no limits"),
}

_n = [0]


def render(kind, case):
    cls, size, opts = KINDS[kind]
    aux, depth, warn, alarm, value, _ = CASES[case]
    _n[0] += 1
    key = "FUELQ%d" % _n[0]
    fix.db.define_item(key, "Fuel Quantity Tank", "float", 0, 200, "gal",
                       50000, aux)
    item = fix.db.get_item(key)
    item.set_aux_value("Min", 0)
    item.set_aux_value("Max", 39)
    if warn is not None:
        item.set_aux_value("lowWarn", warn)
    if alarm is not None:
        item.set_aux_value("lowAlarm", alarm)
    if depth is not None:
        item.set_aux_value("redDepth", depth)
    item.bad = item.fail = item.old = False
    fix.db.set_value(key, value)
    w = cls()
    for k, v in opts.items():
        setattr(w, k, v)
    w.name = "Tank 1"
    w.setDbkey(key)
    w.setupGauge()
    w.resize(*size)
    w.resizeEvent(None)
    img = QImage(w.size(), QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.black)
    # On the black kiosk screen: the gauge without the offscreen style's
    # grey window background.
    w.render(img, flags=QWidget.RenderFlag.DrawChildren)
    return img


def sheet(kind, cases, path, scale=2):
    imgs = [render(kind, c) for c in cases]
    w, h = imgs[0].width() * scale, imgs[0].height() * scale
    gap, cap = 16, 28
    out = QImage(len(imgs) * (w + gap) + gap, h + cap + gap,
                 QImage.Format.Format_ARGB32)
    out.fill(QColor(40, 40, 40))
    p = QPainter(out)
    f = QFont("DejaVu Sans")
    f.setPixelSize(15)
    p.setFont(f)
    p.setPen(QColor("white"))
    for i, (img, c) in enumerate(zip(imgs, cases)):
        x = gap + i * (w + gap)
        p.drawText(QRectF(x, 4, w, cap), Qt.AlignmentFlag.AlignCenter,
                   CASES[c][5])
        p.drawImage(x, cap, img.scaled(
            w, h, transformMode=Qt.TransformationMode.FastTransformation))
    p.end()
    out.save(path)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    for kind in KINDS:
        for case in CASES:
            if case.startswith("nb_"):
                render(kind, case).save(os.path.join(out, f"{kind}_{case}.png"))
    if "--sheets" in sys.argv:
        for kind in KINDS:
            sheet(kind, ["nb_limits_20", "band_limits_20", "band_limits_0",
                         "band_plain_20"],
                  os.path.join(out, f"sheet_{kind}.png"))


if __name__ == "__main__":
    main()
