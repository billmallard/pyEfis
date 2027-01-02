#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK2 (AER-9674): capture sheets from the cap-* runs.

    python3 tools/quick2/sheet.py <runs dir> beelink|pi5 <out dir>

hsi.png: per way, the HSI's rectangle (plus a margin) from the screen (scrot
of the X screen on the Beelink, grim of HDMI-A-2 on the Pi) beside the same
rectangle from save_screenshot's grab (QWidget.grab of the main window), 1:1.
menu.png: per way, the whole main window with the system menu open, from the
screen, at half size.
"""
import os
import sys

from PyQt6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter
from PyQt6.QtCore import Qt

HSI = (411, 742, 425, 425)      # the main screen's HSI in the 1920x1200 window
PAD = 20
NAMES = {"w": "widgets (today)", "qw": "QQuickWidget", "qwt": "QQuickWidget, AlwaysStackOnTop",
         "con": "window container"}


def screen_image(d, bench):
    """The main window's pixels as the display showed them."""
    if bench == "beelink":
        img = QImage(os.path.join(d, "scrot.png"))
        return img.copy(1920, 0, 1920, 1200)   # the main window is on HDMI-2, right of HDMI-1
    return QImage(os.path.join(d, "grim.png"))


def _font(px):
    f = QFont(QFontDatabase.applicationFontFamilies(0)[0] if QFontDatabase.applicationFontFamilies(0)
              else "DejaVu Sans")
    f.setPixelSize(px)
    return f


def sheet(cells, heads, labels, cw, ch, out):
    img = QImage(len(heads) * (cw + 10) + 10, len(cells) * (ch + 30) + 30, QImage.Format.Format_RGB32)
    img.fill(QColor("#202020"))
    p = QPainter(img)
    p.setPen(QColor("white"))
    p.setFont(_font(16))
    for j, h in enumerate(heads):
        p.drawText(10 + j * (cw + 10), 20, h)
    for i, row in enumerate(cells):
        y = 30 + i * (ch + 30)
        for j, c in enumerate(row):
            x = 10 + j * (cw + 10)
            if c is not None and not c.isNull():
                p.drawImage(x, y, c)
            else:
                p.fillRect(x, y, cw, ch, QColor("#400000"))
                p.drawText(x + 10, y + 40, "no image")
        p.fillRect(10, y, len(labels[i]) * 9 + 12, 22, QColor(0, 0, 0, 180))
        p.drawText(14, y + 16, labels[i])
    p.end()
    img.save(out)


def main(runs, bench, out):
    os.makedirs(out, exist_ok=True)
    x, y, w, h = HSI
    cells, labels = [], []
    for m in ("w", "qw", "qwt", "con"):
        # The Pi's frame supervisor killed two cap-* runs just after the
        # grab (the screen then shows no pyEfis): the capns-* reruns, with it
        # off, are used where they exist (tools/quick2/pi.sh).
        d = os.path.join(runs, "%s-capns-%s" % (bench, m))
        if not os.path.isdir(d):
            d = os.path.join(runs, "%s-cap-%s" % (bench, m))
        if not os.path.isdir(d):
            continue
        scr = screen_image(d, bench)
        grab = QImage(os.path.join(d, "grab-widget.png"))
        r = (x - PAD, y - PAD, w + 2 * PAD, h + 2 * PAD)
        cells.append([scr.copy(*r), grab.copy(*r)])
        labels.append(NAMES[m])
    sheet(cells, ["on the screen", "save_screenshot (QWidget.grab)"], labels,
          w + 2 * PAD, h + 2 * PAD, os.path.join(out, "hsi.png"))
    cells, labels = [], []
    for m in ("w", "qwt", "con"):
        d = os.path.join(runs, "%s-cap-menu-%s" % (bench, m))
        if not os.path.isdir(d):
            continue
        scr = screen_image(d, bench)
        cells.append([scr.scaled(960, 600, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)])
        labels.append(NAMES[m] + ", system menu open")
    if cells:
        sheet(cells, ["on the screen, half size"], labels, 960, 600, os.path.join(out, "menu.png"))


if __name__ == "__main__":
    app = QGuiApplication(sys.argv[:1])
    font = os.environ.get("SHEET_FONT")
    if font:
        QFontDatabase.addApplicationFont(font)
    main(*sys.argv[1:4])
