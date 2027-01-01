#!/usr/bin/env python3
"""Compose the IFLAG8 evidence image from render_flag_states.py renders.

    python docs/images/aer8926_iflag8/compose.py IFLAG_OUT ND_OUT OUT.png

Each row is one instrument, left to right normal / old / bad / fail, cut
to the part IFLAG8 changes and enlarged nearest-neighbour by the factor in
its label (flight_plan 1:1).
"""
import os
import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication

STATES = ("normal", "old", "bad", "fail")
# (label, out dir index, type, crop x, y, w, h in render pixels, scale)
ROWS = (("nav_status (800x60 strip, left half), 2x", 0, "nav_status",
         0, 10, 420, 40, 2),
        ("flight_plan header and list (400x400, top), 1:1", 0, "flight_plan",
         0, 0, 400, 290, 1),
        ("moving map ND waypoint block (400x400, top right), 3x", 1,
         "moving_map", 300, 22, 100, 60, 3))


def main(dirs, out):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    gap, label_h = 8, 24
    width = max(len(STATES) * (r[5] * r[7] + gap) + gap for r in ROWS)
    height = sum(label_h * 2 + r[6] * r[7] + gap for r in ROWS)
    sheet = QImage(width, height, QImage.Format.Format_RGB32)
    sheet.fill(QColor("#3a3f47"))
    p = QPainter(sheet)
    font = QFont("DejaVu Sans")
    font.setPixelSize(15)
    p.setFont(font)
    p.setPen(QColor("#ffffff"))
    y = 0
    for label, d, type_, cx, cy, cw, ch, scale in ROWS:
        p.drawText(QRect(gap, y, width, label_h),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        y += label_h
        for n, state in enumerate(STATES):
            x = gap + n * (cw * scale + gap)
            p.drawText(QRect(x, y, cw * scale, label_h),
                       Qt.AlignmentFlag.AlignCenter, state)
            img = QImage(os.path.join(dirs[d], f"{type_}__{state}.png"))
            img = img.copy(cx, cy, cw, ch).scaled(
                cw * scale, ch * scale,
                transformMode=Qt.TransformationMode.FastTransformation)
            p.drawImage(x, y + label_h, img)
        y += label_h + ch * scale + gap
    p.end()
    sheet.save(out)


if __name__ == "__main__":
    main(sys.argv[1:3], sys.argv[3])
