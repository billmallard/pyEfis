"""QUICK6 (AER-9706): one sheet of the probes' own window grabs, 1:1.

    QT_QPA_PLATFORM=offscreen python3 tools/quick6/sheet.py <beelink run> <pi5 run> <out.png>

Rows: the GL probe drawn three ways, the effects probe, the builder probe.
Columns: Beelink X11, Pi labwc, Pi eglfs. Each grab is cropped to the probe's
own layout (eglfs makes every window full screen).
"""

import os
import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

ROWS = [("gl-node", "GL in a QSGRenderNode", 400, 300),
        ("gl-underlay", "GL under every item", 400, 300),
        ("gl-fbo", "GL in a QQuickFramebufferObject", 400, 300),
        ("effects", "MultiEffect, Shapes, gradients, clip, rose text", 600, 300),
        ("builder", "built by name, worker image, PDF page, magnifier", 600, 300)]
COLS = [("Beelink X11", 0, "x11-"), ("Pi 5 labwc", 1, "labwc-"), ("Pi 5 eglfs", 1, "eglfs-")]
PAD, HEAD = 12, 30


def main():
    app = QGuiApplication(sys.argv[:1])
    runs = sys.argv[1:3]
    out = sys.argv[3]
    colw = [max(w for _, _, w, _ in ROWS)] * len(COLS)
    W = PAD + sum(c + PAD for c in colw)
    H = HEAD + sum(h + HEAD for _, _, _, h in ROWS) + PAD
    sheet = QImage(W, H, QImage.Format.Format_RGB32)
    sheet.fill(QColor("#202020"))
    p = QPainter(sheet)
    f = QFont(os.environ.get("SHEET_FAMILY", "DejaVu Sans"))
    f.setPixelSize(16)
    p.setFont(f)
    p.setPen(QColor("white"))
    x = PAD
    for (name, _, _), cw in zip(COLS, colw):
        p.drawText(QRect(x, 4, cw, HEAD - 4), Qt.AlignmentFlag.AlignLeft, name)
        x += cw + PAD
    y = HEAD
    for case, title, w, h in ROWS:
        p.setPen(QColor("#c0c0c0"))
        p.drawText(QRect(PAD, y, W, HEAD - 6), Qt.AlignmentFlag.AlignBottom, title)
        y += HEAD
        x = PAD
        for (_, run, pre), cw in zip(COLS, colw):
            img = QImage(os.path.join(runs[run], "png-" + pre + case, case + ".png"))
            if not img.isNull():
                p.drawImage(x, y, img.copy(0, 0, w, h))
            else:
                p.setPen(QColor("red"))
                p.drawText(QRect(x, y, w, h), Qt.AlignmentFlag.AlignCenter, "no grab")
            x += cw + PAD
        y += h
    p.end()
    sheet.save(out)
    print(out, W, H)
    app.quit()


if __name__ == "__main__":
    main()
