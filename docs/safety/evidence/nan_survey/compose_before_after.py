"""Compose the NANDISP1 evidence sheet from two runs of nan_probe.py.

One row per probe case: the widget with its finite value, the same widget
after the NaN on the ``before`` tree, and after the NaN on the ``after``
tree. A case whose process aborted wrote no "after" image; its cell is a
dark red panel reading "process aborted".

Usage, from a pyEfis checkout:
    python3 compose_before_after.py BEFORE_DIR AFTER_DIR OUT.png
"""
import os
import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication

CASES = ("airspeed_tape", "altimeter_tape", "hsi_head", "heading_display",
         "wind_hwind", "numeric_hmm", "ai_pitch", "ai_roll", "dg_tape",
         "hsi_cdi", "hsi_gsi", "vsi_pfd", "tc_alat", "value_display")
CELL = 200
LABEL_W = 150
HEAD_H = 26
COLUMNS = ("finite value", "dev: NaN", "this branch: NaN")


def main(before, after, out):
    app = QApplication.instance() or QApplication([])  # noqa: F841
    sheet = QImage(LABEL_W + len(COLUMNS) * (CELL + 6) + 6,
                   HEAD_H + len(CASES) * (CELL + 6) + 6,
                   QImage.Format.Format_RGB32)
    sheet.fill(QColor("#3a3f47"))
    p = QPainter(sheet)
    font = QFont("DejaVu Sans")
    font.setPixelSize(14)
    p.setFont(font)
    p.setPen(QColor("#ffffff"))
    for col, label in enumerate(COLUMNS):
        p.drawText(QRect(LABEL_W + col * (CELL + 6), 0, CELL, HEAD_H),
                   Qt.AlignmentFlag.AlignCenter, label)
    for row, case in enumerate(CASES):
        y = HEAD_H + row * (CELL + 6)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRect(6, y, LABEL_W - 12, CELL),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   case)
        paths = (os.path.join(after, case + "_before.png"),
                 os.path.join(before, case + ".png"),
                 os.path.join(after, case + ".png"))
        for col, path in enumerate(paths):
            cell = QRect(LABEL_W + col * (CELL + 6), y, CELL, CELL)
            if os.path.exists(path):
                img = QImage(path).scaled(
                    CELL, CELL, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
                p.fillRect(cell, QColor("#000000"))
                p.drawImage(cell.x() + (CELL - img.width()) // 2,
                            cell.y() + (CELL - img.height()) // 2, img)
            else:
                p.fillRect(cell, QColor("#5a0000"))
                p.setPen(QColor("#ffffff"))
                p.drawText(cell, Qt.AlignmentFlag.AlignCenter,
                           "process aborted")
    p.end()
    sheet.save(out)


if __name__ == "__main__":
    main(*sys.argv[1:4])
