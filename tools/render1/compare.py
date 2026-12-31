#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""RENDER1: put every stack's capture beside today's, and measure the difference.

    python3 tools/render1/compare.py <cap dir> <sheet.png> [--scale 2] > diffs.md

The reference is ``sys-widget.png`` (the spike picture through pyEfis's own Qt
widgets). For every other capture: the share of pixels that differ by more
than 24/255 in any channel, the mean absolute difference, and the largest.
dev's real HSI (``sys-dev-hsi.png``) is put on the sheet for scale; it is a
different picture, so its numbers say how far the spike is from the real
instrument, not a fault.
"""

import argparse
import glob
import os
import sys

import numpy as np
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication

ORDER = ["sys-widget", "sys-dev-hsi", "sys-widget-gl", "sys-cxx", "sys-cxx-threads", "new-widget",
         "new-dev-hsi", "new-quick-painted", "new-quick-sg", "new-quick-sg-vk", "new-quick-widget", "new-rhi", "new-rhi-vk",
         "new-skia", "new-wgpu"]


def arr(img):
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    b = img.constBits()
    b.setsize(img.sizeInBytes())
    a = np.frombuffer(bytes(b), dtype=np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)
    return a[:, :img.width(), :3].astype(np.int16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cap")
    ap.add_argument("sheet")
    ap.add_argument("--scale", type=int, default=1)
    ap.add_argument("--cols", type=int, default=4)
    a = ap.parse_args()
    app = QApplication.instance() or QApplication(sys.argv[:1])  # noqa: F841 (kept alive)
    names = [n for n in ORDER if os.path.exists(os.path.join(a.cap, n + ".png"))]
    names += sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(a.cap, "*.png"))
                    if os.path.basename(p)[:-4] not in names)
    imgs = {n: QImage(os.path.join(a.cap, n + ".png")) for n in names}
    ref = arr(imgs["sys-widget"]) if "sys-widget" in imgs else None
    print("| Capture | Differs from sys-widget (px > 24/255) | Mean abs diff | Max |")
    print("|---|---|---|---|")
    for n in names:
        if ref is None or n == "sys-widget":
            continue
        x = arr(imgs[n])
        if x.shape != ref.shape:
            print("| %s | size %s vs %s | - | - |" % (n, x.shape[:2], ref.shape[:2]))
            continue
        d = np.abs(x - ref)
        print("| %s | %.2f%% | %.2f | %d |" % (n, 100.0 * (d.max(axis=2) > 24).mean(), d.mean(), d.max()))
    w, h = 432 * a.scale, 425 * a.scale
    cols = a.cols
    rows = (len(names) + cols - 1) // cols
    lab = 24
    sheet = QImage(cols * w, rows * (h + lab), QImage.Format.Format_RGB32)
    sheet.fill(QColor(40, 40, 40))
    p = QPainter(sheet)
    f = QFont("DejaVu Sans")
    f.setPixelSize(16)
    p.setFont(f)
    for i, n in enumerate(names):
        x, y = (i % cols) * w, (i // cols) * (h + lab)
        p.setPen(QColor(255, 255, 0))
        p.drawText(QRectF(x + 4, y, w - 8, lab), Qt.AlignmentFlag.AlignVCenter, n)
        img = imgs[n]
        if a.scale != 1:
            img = img.scaled(img.width() * a.scale, img.height() * a.scale,
                             transformMode=Qt.TransformationMode.FastTransformation)
        p.drawImage(x, y + lab, img)
    p.end()
    sheet.save(a.sheet)


if __name__ == "__main__":
    main()
