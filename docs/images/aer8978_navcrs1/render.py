#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""NAVCRS1 evidence: the nav_radio before (dev) and after (this branch), at
the bench panel's size and at the test size, through tools/render_instrument.py
(the real widget, offscreen, the record's preview values: RZS 114.90, standby
110.30, course 090).

    QT_QPA_PLATFORM=offscreen python3 docs/images/aer8978_navcrs1/render.py DEV_CHECKOUT

DEV_CHECKOUT is a checkout of `dev` (a `git worktree add`). Writes
before_after_2x.png here: each row dev | branch, scaled 2x nearest-neighbour.
"""

import os
import subprocess
import sys
import tempfile

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

HERE = os.path.dirname(os.path.abspath(__file__))
BRANCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SIZES = [(574, 150), (320, 200), (240, 150)]
SCALE = 2


def render(checkout, w, h, out):
    env = dict(os.environ, PYTHONPATH=os.path.join(checkout, "src"))
    subprocess.run([sys.executable, os.path.join(checkout, "tools", "render_instrument.py"),
                    "nav_radio", "-o", out, "--width", str(w), "--height", str(h)],
                   env=env, check=True, stdout=subprocess.DEVNULL)
    return QImage(out)


def main(dev):
    app = QApplication([])  # noqa: F841
    tmp = tempfile.mkdtemp()
    rows = []
    for w, h in SIZES:
        rows.append((render(dev, w, h, os.path.join(tmp, "dev_%d.png" % w)),
                     render(BRANCH, w, h, os.path.join(tmp, "new_%d.png" % w))))
    gap = 8
    width = max(a.width() + b.width() for a, b in rows) + 3 * gap
    height = sum(a.height() for a, _ in rows) + (len(rows) + 1) * gap
    sheet = QImage(width, height, QImage.Format.Format_RGB32)
    sheet.fill(QColor("#404040"))
    p = QPainter(sheet)
    y = gap
    for a, b in rows:
        p.drawImage(gap, y, a)
        p.drawImage(2 * gap + a.width(), y, b)
        y += a.height() + gap
    p.end()
    sheet.scaled(width * SCALE, height * SCALE,
                 transformMode=Qt.TransformationMode.FastTransformation).save(
        os.path.join(HERE, "before_after_2x.png"))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
