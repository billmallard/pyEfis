"""MISSGPS1 (pyEfis#1220): the HSI before and after Fly the missed changes
the needles from the localizer to GPS, with the PROPOSED annunciation: a
white frame on the source tab and ``NEEDLES NOW ON GPS`` under the tab, for ten seconds, no caution and no tone. The HSI is the real widget
at the Pi 5 panel's HSI size (432 x 425 px, as
tools/render_hsi_bearing_evidence.py), `top_panel`, source colours on; the
frame and the words are drawn over the grab by this script, in the tab's
own geometry, so they are a mock-up on the real widget, not production
code.

Writes ``hsi_before.png``, ``hsi_after.png``, ``hsi_after_later.png`` (the
same after the ten seconds) and ``hsi_zoom2x.png`` (the top of all three,
nearest-neighbour 2x).

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/missgps1/render_hsi.py OUTDIR
"""

import os
import sys
import time

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "src"))

from tools import render_instrument as ri  # noqa: E402  (installs the mock FIX db)

import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtCore import QRect, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

HSI_W, HSI_H = 432, 425
WORDS = "NEEDLES NOW\nON GPS"


def _settle(app, n=30):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def _seed(navsrc, navtype, course, cdi):
    for key, val in (("HEAD", 236.0), ("HEADBUG", 241.0), ("COURSE", course),
                     ("NAVSRC", navsrc), ("NAVTYPE", navtype),
                     ("CDI", cdi), ("TOFROM", 1.0), ("GSI", 0.0),
                     ("CDIV", 1.0), ("GSV", 1.0 if navsrc < 2 else 0.0)):
        hi = 3.0 if key in ("NAVSRC", "NAVTYPE", "TOFROM", "CDIV", "GSV") else 359.9
        lo = -1.0 if key in ("CDI", "GSI") else 0.0
        fix.db.define_item(key, key, "float", lo, hi, "deg", 50000, "")
        fix.db.set_value(key, val)
        it = fix.db.get_item(key)
        it.bad = it.fail = it.old = False


def render(app, navsrc, navtype, course, cdi, marked):  # noqa: C901
    from pyefis.instruments.hsi import HSI

    _seed(navsrc, navtype, course, cdi)
    host = QWidget()
    host.setStyleSheet("background: black")
    host.resize(HSI_W, HSI_H)
    h = HSI(host, cdi_enabled=True, gsi_enabled=True,
            font_family="DejaVu Sans Condensed")
    for k, v in dict(bg_opacity=30, heading_bug_enabled=True, needle_width=2,
                     track_indicator_enabled=True, depth_rings=False,
                     shadow_enabled=True, center_symbol="aircraft",
                     source_auto_color=True, readout_layout="top_panel").items():
        setattr(h, k, v)
    h.setGeometry(0, 0, HSI_W, HSI_H)
    host.show()
    _settle(app, 50)
    h.viewport().repaint()
    _settle(app)
    label = h._source_label()
    img = host.grab().toImage()
    rect = h._source_label_rect
    from pyefis.instruments import helpers
    # _side_tab_metrics: th = ph - 2 rr, rr = ph * k, tab_r = min(rr, th / 2).
    k = helpers.READOUT_RADIUS_RATIO
    h_radius = min(rect[3] / (1 - 2 * k) * k, rect[3] / 2.0)
    host.close()
    if marked:
        # The tab's own outline (rounded left corners, the radius the tab
        # uses), offset outward, open on the right where the tab meets the
        # readout panel and stopped short of it. Pen as the FMA's box,
        # max(1, h * 0.06) (autopilot/fma.py).
        x, y, w, hh = rect
        pen = max(1.0, hh * 0.06)
        off = pen + 2.0
        gap = 3.0
        r = h_radius + off
        left, top, bot = x - off, y - off, y + hh + off
        right = x + w - gap
        path = QPainterPath()
        path.moveTo(right, top)
        path.lineTo(left + r, top)
        path.arcTo(left, top, 2 * r, 2 * r, 90, 90)
        path.lineTo(left, bot - r)
        path.arcTo(left, bot - 2 * r, 2 * r, 2 * r, 180, 90)
        path.lineTo(right, bot)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#ffffff"), pen))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        # The words under the tab, left-aligned to the mark.
        f = QFont("DejaVu Sans Condensed")
        f.setPixelSize(int(round(hh * 0.45)))
        p.setFont(f)
        p.drawText(QRectF(left, bot + 3, HSI_W, hh * 1.3), int(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop), WORDS)
        p.end()
    return img, label, rect


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    ri._setup_fix()
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})
    shots = [("hsi_before", 0.0, 2.0, 241.0, 0.0, False),
             ("hsi_after", 2.0, 0.0, 241.0, 0.0, True),
             ("hsi_after_later", 2.0, 0.0, 241.0, 0.0, False)]
    tops = []
    for name, navsrc, navtype, course, cdi, marked in shots:
        img, label, rect = render(app, navsrc, navtype, course, cdi, marked)
        img.save(os.path.join(outdir, name + ".png"))
        print("%s: source tab %r at x=%.1f y=%.1f w=%.1f h=%.1f%s" % (
            name, label, *rect, ", marked" if marked else ""))
        tops.append(img.copy(QRect(0, 0, HSI_W, int(rect[1] + rect[3] * 2.6))))
    z, pad = 2, 8
    sheet = QImage(HSI_W * z, sum(t.height() * z + pad for t in tops),
                   QImage.Format.Format_RGB32)
    sheet.fill(QColor(40, 40, 40))
    p = QPainter(sheet)
    y = 0
    for t in tops:
        p.drawImage(0, y, t.scaled(t.width() * z, t.height() * z,
                                   Qt.AspectRatioMode.IgnoreAspectRatio,
                                   Qt.TransformationMode.FastTransformation))
        y += t.height() * z + pad
    p.end()
    sheet.save(os.path.join(outdir, "hsi_zoom2x.png"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "missgps1_hsi")
