#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK1 (AER-9542): capture.py's output as one sheet per instrument.

    python3 tools/quick1/sheet.py <capture dir> <out dir> [--zoom 4]

Per instrument, one row per state: dev's widget, the Qt Quick view, and the
pixels that differ by more than 24/255 (red over dev). With --zoom, also a
nearest-neighbour enlargement of the HSI's readout panel and numerals, dev
above Qt Quick.
"""
import argparse
import json
import os
import sys

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication

LABEL_H = 22


def label(p, x, y, w, text):
    p.setPen(QColor("white"))
    f = QFont("DejaVu Sans")
    f.setPixelSize(14)
    p.setFont(f)
    p.drawText(QRectF(x, y, w, LABEL_H), int(Qt.AlignmentFlag.AlignCenter), text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cap")
    ap.add_argument("out")
    ap.add_argument("--zoom", type=int, default=4)
    a = ap.parse_args()
    app = QApplication.instance() or QApplication(sys.argv[:1])  # noqa: F841
    os.makedirs(a.out, exist_ok=True)
    meta = json.load(open(os.path.join(a.cap, "diffs.json")))
    states = list(meta["states"])
    for inst, (x, y, w, h) in meta["rects"].items():
        sheet = QImage(w * 3, (h + LABEL_H) * len(states) + LABEL_H, QImage.Format.Format_RGB32)
        sheet.fill(QColor("#303030"))
        p = QPainter(sheet)
        for i, kind in enumerate(("dev (widgets)", "QUICK1 (Qt Quick)", "differs > 24/255")):
            label(p, i * w, 0, w, kind)
        for r, st in enumerate(states):
            top = LABEL_H + r * (h + LABEL_H)
            d = meta["states"][st][inst]
            label(p, 0, top, w * 3, "%s: %.2f%% of pixels differ" % (st, d["px_off_pct"]))
            for i, k in enumerate(("dev", "quick", "diff")):
                p.drawImage(i * w, top + LABEL_H, QImage(os.path.join(a.cap, "%s-%s.png" % (st, k))).copy(x, y, w, h))
        p.end()
        sheet.save(os.path.join(a.out, "%s.png" % inst.lower()))
    if a.zoom and "HSI" in meta["rects"]:
        x, y, w, h = meta["rects"]["HSI"]
        z = a.zoom
        for name, (cx, cy, cw, ch) in {"hsi-readout-zoom": (150, 5, 230, 55),
                                       "hsi-numerals-zoom": (150, 90, 150, 120)}.items():
            st = "turn-vloc-gs" if "turn-vloc-gs" in states else states[0]
            ims = [QImage(os.path.join(a.cap, "%s-%s.png" % (st, k))).copy(x + cx, y + cy, cw, ch)
                   .scaled(cw * z, ch * z, Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.FastTransformation) for k in ("dev", "quick")]
            o = QImage(cw * z, (ch * z + LABEL_H) * 2, QImage.Format.Format_RGB32)
            o.fill(QColor("#303030"))
            p = QPainter(o)
            for i, (im, t) in enumerate(zip(ims, ("dev (widgets), %dx" % z, "QUICK1 (Qt Quick), %dx" % z))):
                label(p, 0, i * (ch * z + LABEL_H), cw * z, t)
                p.drawImage(0, i * (ch * z + LABEL_H) + LABEL_H, im)
            p.end()
            o.save(os.path.join(a.out, name + ".png"))


if __name__ == "__main__":
    main()
