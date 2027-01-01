#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Compose the NDTRK1 strip: the ND's TRK box and lubber, dev left and the
branch right, one row per scene, 3x nearest-neighbour (AER-8964, #715).

    python3 compose.py <out-dev> <out-branch> <dest>
"""
import hashlib
import os
import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication

ROWS = [("good", "all valid"), ("gs_old", "GS old"), ("gs_bad", "GS bad"),
        ("gs_fail", "GS fail"), ("track_fail", "TRACK fail")]
CROP = QRect(320, 0, 160, 48)     # the TRK box and the lubber under it
SCALE = 3
LABEL = 150


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main(dev, branch, dest):
    QApplication.instance() or QApplication(sys.argv[:1])
    good = [os.path.join(d, "map_good.png") for d in (dev, branch)]
    assert _sha(good[0]) == _sha(good[1]), "good frames differ"
    cw, ch = CROP.width() * SCALE, CROP.height() * SCALE
    img = QImage(LABEL + 2 * cw + 30, 40 + len(ROWS) * (ch + 10),
                 QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    p.setPen(QColor(255, 255, 255))
    p.setFont(QFont("DejaVu Sans", 14))
    p.drawText(LABEL, 28, "dev")
    p.drawText(LABEL + cw + 20, 28, "branch")
    for i, (scene, label) in enumerate(ROWS):
        y = 40 + i * (ch + 10)
        p.drawText(QRect(6, y, LABEL - 10, ch),
                   Qt.AlignmentFlag.AlignVCenter, label)
        for j, d in enumerate((dev, branch)):
            src = QImage(os.path.join(d, "map_%s.png" % scene)).copy(CROP)
            p.drawImage(LABEL + j * (cw + 20), y, src.scaled(
                cw, ch, transformMode=Qt.TransformationMode.FastTransformation))
    p.end()
    img.save(os.path.join(dest, "trk_box_strip.png"))
    QImage(os.path.join(branch, "map_gs_fail.png")).save(
        os.path.join(dest, "nd_gs_fail_branch.png"))


if __name__ == "__main__":
    main(*sys.argv[1:4])
